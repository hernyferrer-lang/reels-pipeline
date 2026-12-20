"""
TTS pipeline para «Papá, ya no tengo miedo» — Piper local + efectos ffmpeg + alineación exacta.
Genera:
  - assets/audio/voice/<id>.wav (48 kHz mono, con FX y pausas exactas)
  - assets/audio/voice_mix.wav  (60.000 s exactos a nivel de muestra)
  - timeline.json               (lines + cues palabra-por-palabra + anchors sincronizados)
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import wave
from pathlib import Path
from typing import Any

import numpy as np
from piper import PiperVoice, SynthesisConfig

SR = 48000
TOTAL_DUR = 60.0
TOTAL_SAMPLES = int(SR * TOTAL_DUR)

ROOT = Path(__file__).resolve().parent
VOICE_DIR = ROOT / "assets" / "voice"
OUT_DIR = ROOT / "assets" / "audio" / "voice"
CACHE_DIR = OUT_DIR / ".cache"
OUT_DIR.mkdir(parents=True, exist_ok=True)
CACHE_DIR.mkdir(parents=True, exist_ok=True)

# Modelos locales (100 % offline, licencias abiertas)
# - es_MX-ald-medium: voz masculina limpia (Narrador grave, Marcos natural, Padre agudo/tenso)
# - es_AR-daniela-high: voz femenina clara (Sofía infantil, Criatura doble capa infantil + demoníaca)
VOICES: dict[str, tuple[Path, dict[str, float]]] = {
    "narrador": (VOICE_DIR / "es_MX-ald-medium.onnx",   dict(length_scale=1.08, noise_scale=0.52, noise_w_scale=0.72)),
    "marcos":   (VOICE_DIR / "es_MX-ald-medium.onnx",   dict(length_scale=1.03, noise_scale=0.62, noise_w_scale=0.80)),
    "padre":    (VOICE_DIR / "es_MX-ald-medium.onnx",   dict(length_scale=0.93, noise_scale=0.72, noise_w_scale=0.88)),
    "sofia":    (VOICE_DIR / "es_AR-daniela-high.onnx", dict(length_scale=1.07, noise_scale=0.55, noise_w_scale=0.70)),
    "criatura": (VOICE_DIR / "es_AR-daniela-high.onnx", dict(length_scale=1.14, noise_scale=0.58, noise_w_scale=0.75)),
}

# Filtros ffmpeg por línea. Si contiene "[0:a]" se usa -filter_complex (map [out]); si no, -af.
EFFECTS: dict[str, str] = {
    "s1_narr": (
        "rubberband=pitch=0.90:formant=shifted:transients=smooth,"
        "bass=g=4:f=145,aecho=0.75:0.45:42:0.16,"
        "loudnorm=I=-16:TP=-1.5:LRA=9"
    ),
    "s2_padre": (
        "rubberband=pitch=1.08:formant=shifted:transients=crisp,"
        "highpass=f=180,treble=g=3,acompressor=threshold=-16dB:ratio=4,"
        "loudnorm=I=-14:TP=-1:LRA=7"
    ),
    "s2_marcos": (
        "treble=g=2,acompressor=threshold=-15dB:ratio=4,"
        "loudnorm=I=-15:TP=-1:LRA=7"
    ),
    "s3_marcos": (
        "aecho=0.58:0.35:62:0.22,highpass=f=100,volume=-1.5dB,"
        "loudnorm=I=-16:TP=-1.5:LRA=8"
    ),
    "s4_sofia_rec": (
        "rubberband=pitch=1.24:formant=shifted:transients=smooth,"
        "highpass=f=320,lowpass=f=3400,aecho=0.6:0.4:35:0.16,"
        "loudnorm=I=-16:TP=-1.5:LRA=8"
    ),
    "s4_sofia_q": (
        "rubberband=pitch=1.25:formant=shifted:transients=smooth,"
        "highpass=f=260,aecho=0.65:0.4:55:0.22,"
        "loudnorm=I=-16:TP=-1.5:LRA=8"
    ),
    "s5_marcos_q": (
        "aecho=0.55:0.35:58:0.20,"
        "loudnorm=I=-16:TP=-1.5:LRA=8"
    ),
    # Doble capa: niña fría e inquietante + sombra sub-armónica demoníaca
    "s5_criatura": (
        "[0:a]asplit=2[hi][lo];"
        "[hi]rubberband=pitch=1.18:formant=shifted:transients=smooth,highpass=f=220,aecho=0.7:0.5:42:0.24,volume=0.92[h];"
        "[lo]rubberband=pitch=0.66:formant=shifted:transients=crisp,adelay=18|18,lowpass=f=2400,"
        "acrusher=level_in=1:level_out=1:bits=7:mode=log:aa=1,bass=g=5:f=120,volume=0.46[l];"
        "[h][l]amix=inputs=2:normalize=0:dropout_transition=0,loudnorm=I=-14:TP=-1:LRA=7[out]"
    ),
    "s6_marcos": (
        "aecho=0.55:0.35:60:0.22,treble=g=1,"
        "loudnorm=I=-16:TP=-1.5:LRA=8"
    ),
    "s6_sofia": (
        "[0:a]asplit=2[hi][lo];"
        "[hi]rubberband=pitch=1.16:formant=shifted:transients=smooth,highpass=f=200,aecho=0.7:0.5:45:0.24,volume=0.92[h];"
        "[lo]rubberband=pitch=0.68:formant=shifted:transients=smooth,adelay=16|16,lowpass=f=2200,"
        "acrusher=level_in=1:level_out=1:bits=7:mode=log:aa=1,bass=g=4.5:f=120,volume=0.42[l];"
        "[h][l]amix=inputs=2:normalize=0:dropout_transition=0,loudnorm=I=-15:TP=-1:LRA=8[out]"
    ),
}

# Cada línea tiene cláusulas naturales: (texto_subtitulo, texto_tts, pausa_despues_s)
# Separar texto_subtitulo y texto_tts garantiza ortografía perfecta en pantalla y pronunciación limpia en Piper.
LINES: list[dict[str, Any]] = [
    {
        "id": "s1_narr",
        "speaker": "narrador",
        "window": (0.30, 7.65),
        "clauses": [
            ("El mundo terminó hace 19 días.", "El mundo terminó hace diecinueve días.", 0.28),
            ("Y Marcos solo tenía una razón para seguir vivo… su hija.", "Y Marcos solo tenía una razón para seguir vivo, su hija.", 0.0),
        ],
    },
    {
        "id": "s2_padre",
        "speaker": "padre",
        "window": (8.30, 11.15),
        "clauses": [
            ("¡Está mordido!", "¡Está mordido!", 0.12),
            ("¡Nos va a matar a todos!", "¡Nos va a matar a todos!", 0.0),
        ],
    },
    {
        "id": "s2_marcos",
        "speaker": "marcos",
        "window": (11.25, 16.30),
        "clauses": [
            ("¡Tengo una hija en el piso 14!", "¡Tengo una hija en el piso catorce!", 0.14),
            ("¡Por favor, necesito encontrarla!", "¡Por favor, necesito encontrarla!", 0.0),
        ],
    },
    {
        "id": "s3_marcos",
        "speaker": "marcos",
        "window": (22.30, 27.15),
        "clauses": [
            ("Aguantá, mi amor…", "Aguanta, mi amor.", 0.26),
            ("papá va a buscarte.", "Papá va a buscarte.", 0.24),
            ("Te lo prometí.", "Te lo prometí.", 0.0),
        ],
    },
    {
        "id": "s4_sofia_rec",
        "speaker": "sofia",
        "window": (30.85, 35.40),
        "clauses": [
            ("Papá… tengo miedo.", "Papá, tengo miedo.", 0.30),
            ("¿Cuándo vas a venir?", "¿Cuándo vas a venir?", 0.0),
        ],
    },
    {
        "id": "s4_sofia_q",
        "speaker": "sofia",
        "window": (38.10, 39.60),
        "clauses": [
            ("¿Papá…?", "¿Papá?", 0.0),
        ],
    },
    {
        "id": "s5_marcos_q",
        "speaker": "marcos",
        "window": (41.55, 43.00),
        "clauses": [
            ("¿Sofi…?", "¿Soffi?", 0.0),
        ],
    },
    {
        "id": "s5_criatura",
        "speaker": "criatura",
        "window": (47.25, 50.45),
        "clauses": [
            ("Papá…", "Papá.", 0.28),
            ("encontraste a Sofi.", "Encontraste a Sofi.", 0.0),
        ],
    },
    {
        "id": "s6_marcos",
        "speaker": "marcos",
        "window": (52.05, 54.65),
        "clauses": [
            ("Mi niña…", "Mi niña.", 0.22),
            ("¿qué te hicieron…?", "¿Qué te hicieron?", 0.0),
        ],
    },
    {
        "id": "s6_sofia",
        "speaker": "criatura",
        "window": (54.95, 58.35),
        "clauses": [
            ("Papá… no me sueltes.", "Papá, no me sueltes.", 0.28),
            ("Tengo miedo de mí.", "Tengo miedo de mí.", 0.0),
        ],
    },
]

_VOICE_CACHE: dict[Path, PiperVoice] = {}


def get_voice(model_path: Path) -> PiperVoice:
    if model_path not in _VOICE_CACHE:
        _VOICE_CACHE[model_path] = PiperVoice.load(str(model_path))
    return _VOICE_CACHE[model_path]


def run_ffmpeg(cmd: list[str]) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg falló:\n{r.stderr[-1800:]}")


def read_wav_f32(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        assert wf.getframerate() == SR, f"Expected {SR}Hz, got {wf.getframerate()}"
        ch = wf.getnchannels()
        data = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        if ch > 1:
            data = data.reshape(-1, ch).mean(axis=1)
        return data


def write_wav_f32(path: Path, samples: np.ndarray) -> None:
    clipped = np.clip(samples, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


def detect_speech_bounds(samples: np.ndarray) -> tuple[int, int]:
    """Devuelve (first_sample, last_sample) de habla activa real mediante envolvente RMS (10 ms)."""
    win = int(SR * 0.010)
    n_win = len(samples) // win
    if n_win == 0:
        return 0, len(samples)
    frames = samples[: n_win * win].reshape(n_win, win)
    rms = np.sqrt(np.mean(frames * frames, axis=1))
    peak = float(np.max(rms)) if len(rms) else 0.0
    if peak < 1e-5:
        return 0, len(samples)
    # Umbral de ataque/fin de habla (ignora cola tenue de reverb para el subtítulo)
    thresh_start = max(0.012, peak * 0.045)
    thresh_end = max(0.018, peak * 0.075)
    idx_s = np.where(rms >= thresh_start)[0]
    idx_e = np.where(rms >= thresh_end)[0]
    if len(idx_s) == 0:
        return 0, len(samples)
    s0 = max(0, int(idx_s[0] * win) - int(0.015 * SR))
    s1 = min(len(samples), int(((idx_e[-1] if len(idx_e) else idx_s[-1]) + 1) * win) + int(0.045 * SR))
    return s0, max(s0 + win, s1)


def synthesize_clause(lid: str, idx: int, speaker: str, tts_text: str) -> tuple[np.ndarray, float, float]:
    """Sintetiza una cláusula, aplica FX, recorta silencio inicial y devuelve (audio, speech_dur, total_dur)."""
    model_path, kw = VOICES[speaker]
    fx = EFFECTS.get(lid, "loudnorm=I=-16:TP=-1.5:LRA=9")
    sig_str = json.dumps({"m": model_path.name, "kw": kw, "t": tts_text, "fx": fx}, sort_keys=True)
    digest = hashlib.sha256(sig_str.encode("utf-8")).hexdigest()[:12]

    raw_wav = CACHE_DIR / f"{lid}_{idx}_{digest}_raw.wav"
    fx_wav = CACHE_DIR / f"{lid}_{idx}_{digest}_fx.wav"

    if not raw_wav.exists():
        voice = get_voice(model_path)
        cfg = SynthesisConfig(**kw)
        with wave.open(str(raw_wav), "wb") as wf:
            voice.synthesize_wav(tts_text, wf, syn_config=cfg)

    if not fx_wav.exists():
        if "[0:a]" in fx:
            run_ffmpeg([
                "ffmpeg", "-y", "-v", "error", "-i", str(raw_wav),
                "-filter_complex", fx, "-map", "[out]",
                "-ar", str(SR), "-ac", "1", str(fx_wav),
            ])
        else:
            run_ffmpeg([
                "ffmpeg", "-y", "-v", "error", "-i", str(raw_wav),
                "-af", fx, "-ar", str(SR), "-ac", "1", str(fx_wav),
            ])

    audio = read_wav_f32(fx_wav)
    s0, s1 = detect_speech_bounds(audio)
    # Recorta el silencio muerto inicial para que el audio arranque clavado en t=0 de la cláusula
    trimmed = audio[s0:]
    # Suaviza los primeros 5 ms para evitar clicks
    fade_in = min(int(0.005 * SR), len(trimmed))
    if fade_in > 0:
        trimmed = trimmed.copy()
        trimmed[:fade_in] *= np.linspace(0.0, 1.0, fade_in, dtype=np.float32)
    speech_dur = (s1 - s0) / SR
    total_dur = len(trimmed) / SR
    return trimmed, speech_dur, total_dur


_VOWELS = set("aeiouáéíóúüɑɛɪɔʊəæɐøœy")


def word_phoneme_weight(voice: PiperVoice, word: str) -> tuple[float, float]:
    """Estima peso fonético de una palabra usando IPA real de Piper + pausa de puntuación final."""
    # Mapeo de números frecuentes para peso realista
    norm = word.replace("19", "diecinueve").replace("14", "catorce")
    clean = re.sub(r"[^\wáéíóúüñÁÉÍÓÚÜÑ]", "", norm)
    if not clean:
        return 0.5, 0.0
    try:
        sents = voice.phonemize(clean)
        phs = [p for s in sents for p in s]
    except Exception:
        phs = list(clean.lower())
    w = 0.0
    for p in phs:
        if p in ("ˈ", "ˌ"):
            w += 0.25
        elif p in _VOWELS:
            w += 1.35
        elif p.strip():
            w += 0.72
    w = max(1.2, w)
    # Pausa tras puntuación interna/final
    pause = 0.0
    if word.endswith("…") or word.endswith("..."):
        pause = 2.6
    elif word.endswith((",", ";", ":")):
        pause = 1.6
    elif word.endswith((".", "!", "?")):
        pause = 1.0
    return w, pause


def snap_to_valley(samples: np.ndarray, approx_t: float, search_win: float = 0.22) -> float:
    """Ajusta un corte interno (coma/puntos suspensivos) al mínimo real de energía RMS en el audio."""
    win = int(SR * 0.015)
    lo = max(0, int((approx_t - search_win) * SR))
    hi = min(len(samples) - win, int((approx_t + search_win) * SR))
    if hi <= lo + win:
        return approx_t
    step = int(SR * 0.005)
    best_t = approx_t
    best_e = float("inf")
    for pos in range(lo, hi, step):
        seg = samples[pos : pos + win]
        e = float(np.sqrt(np.mean(seg * seg)))
        if e < best_e:
            best_e = e
            best_t = (pos + win * 0.5) / SR
    return best_t


def align_words(voice: PiperVoice, display_text: str, clause_audio: np.ndarray, clause_start: float, speech_dur: float) -> list[dict[str, Any]]:
    """Genera timestamps exactos por palabra dentro de [clause_start, clause_start + speech_dur]."""
    raw_words = display_text.split()
    if not raw_words:
        return []
    if len(raw_words) == 1:
        return [{"w": raw_words[0], "start": round(clause_start, 3), "end": round(clause_start + speech_dur, 3)}]

    weights = []
    pauses = []
    for idx, w in enumerate(raw_words):
        pw, pp = word_phoneme_weight(voice, w)
        weights.append(pw)
        pauses.append(pp if idx < len(raw_words) - 1 else 0.0)

    total_units = sum(weights) + sum(pauses)
    out: list[dict[str, Any]] = []
    acc = 0.0
    for idx, w in enumerate(raw_words):
        t0_rel = (acc / total_units) * speech_dur
        acc += weights[idx]
        t1_rel = (acc / total_units) * speech_dur
        acc += pauses[idx]
        # Si hay pausa interna fuerte (…, ,), ajustar el final al valle acústico real
        if pauses[idx] >= 1.5:
            valley = snap_to_valley(clause_audio, (t1_rel + (acc / total_units) * speech_dur) * 0.5)
            # Solo acepta si mantiene orden monotónico
            if t0_rel + 0.08 < valley < speech_dur - 0.12:
                t1_rel = valley
                # Recalibrar el punto de partida de la siguiente palabra
                acc = (valley / speech_dur) * total_units
        out.append({
            "w": w,
            "start": round(clause_start + t0_rel, 3),
            "end": round(clause_start + t1_rel, 3),
        })
    # Asegurar cobertura exacta sin huecos hacia atrás
    out[0]["start"] = round(clause_start, 3)
    out[-1]["end"] = round(clause_start + speech_dur, 3)
    for i in range(1, len(out)):
        if out[i]["start"] < out[i - 1]["end"]:
            out[i]["start"] = out[i - 1]["end"]
        if out[i]["end"] <= out[i]["start"]:
            out[i]["end"] = round(out[i]["start"] + 0.04, 3)
    return out


def split_words_into_cues(
    line_id: str,
    speaker: str,
    words: list[dict[str, Any]],
    max_chars: int = 34,
    max_words: int = 6,
) -> list[dict[str, Any]]:
    """Parte una cláusula larga en cues cortos estilo Reels (≤ 34 chars / ≤ 6 palabras) respetando pausas."""
    # Si la cláusula entera ya es corta (≤ max_chars y ≤ max_words), mantenerla en un solo cue (karaoke palabra a palabra)
    full_clause = " ".join(x["w"] for x in words)
    if len(full_clause) <= max_chars and len(words) <= max_words:
        return [{
            "id": f"{line_id}_c0",
            "line_id": line_id,
            "speaker": speaker,
            "text": full_clause,
            "start": words[0]["start"],
            "end": words[-1]["end"],
            "words": words,
        }]

    groups: list[list[dict[str, Any]]] = []
    cur: list[dict[str, Any]] = []
    cur_len = 0

    for idx, wd in enumerate(words):
        tok = wd["w"]
        add_len = len(tok) + (1 if cur else 0)
        # Fuerza corte tras puntuación dramática interna solo si ya hay texto acumulado
        prev_punct = bool(cur and cur[-1]["w"].endswith(("…", "...", ".", "!", "?")) and cur_len >= 12)
        if cur and (prev_punct or len(cur) >= max_words or cur_len + add_len > max_chars):
            groups.append(cur)
            cur = [wd]
            cur_len = len(tok)
        else:
            cur.append(wd)
            cur_len += add_len
    if cur:
        groups.append(cur)

    # Evitar cue huérfano de 1 palabra corta (excepto si viene tras "…" o puntuación dramática)
    if len(groups) >= 2 and len(groups[-1]) == 1 and not groups[-2][-1]["w"].endswith(("…", "...", ".", "!", "?")):
        if sum(len(x["w"]) for x in groups[-2]) + len(groups[-1][0]["w"]) + len(groups[-2]) <= max_chars + 6:
            groups[-2].extend(groups.pop())

    cues: list[dict[str, Any]] = []
    for gi, grp in enumerate(groups):
        cues.append({
            "id": f"{line_id}_c{gi}",
            "line_id": line_id,
            "speaker": speaker,
            "text": " ".join(x["w"] for x in grp),
            "start": grp[0]["start"],
            "end": grp[-1]["end"],
            "words": grp,
        })
    return cues


def main() -> None:
    # 1. Sintetizar cada cláusula y ensamblar cada línea con sus pausas exactas
    built_lines: list[dict[str, Any]] = []
    for spec in LINES:
        lid = spec["id"]
        speaker = spec["speaker"]
        model_path, _ = VOICES[speaker]
        voice = get_voice(model_path)

        clause_objs = []
        cursor = 0.0
        for ci, (disp, tts_txt, pause_after) in enumerate(spec["clauses"]):
            audio, speech_dur, total_dur = synthesize_clause(lid, ci, speaker, tts_txt)
            clause_objs.append({
                "disp": disp,
                "audio": audio,
                "rel_start": cursor,
                "speech_dur": speech_dur,
                "total_dur": total_dur,
            })
            cursor += speech_dur + pause_after

        # Duración total del WAV de la línea (incluye cola de reverb de la última cláusula)
        line_speech_dur = clause_objs[-1]["rel_start"] + clause_objs[-1]["speech_dur"]
        line_total_dur = max(c["rel_start"] + c["total_dur"] for c in clause_objs)
        buf = np.zeros(int(np.ceil(line_total_dur * SR)), dtype=np.float32)
        for c in clause_objs:
            i0 = int(round(c["rel_start"] * SR))
            i1 = i0 + len(c["audio"])
            if i1 > len(buf):
                buf = np.pad(buf, (0, i1 - len(buf)))
            buf[i0:i1] += c["audio"]
        # Evitar clipping si la reverb solapa levemente la siguiente cláusula
        pk = float(np.max(np.abs(buf)))
        if pk > 0.98:
            buf *= 0.98 / pk

        out_wav = OUT_DIR / f"{lid}.wav"
        write_wav_f32(out_wav, buf)

        built_lines.append({
            "spec": spec,
            "voice": voice,
            "clauses": clause_objs,
            "audio": buf,
            "speech_dur": line_speech_dur,
            "total_dur": len(buf) / SR,
        })
        print(f"{lid:14s} speech={line_speech_dur:5.2f}s  total={len(buf)/SR:5.2f}s  ventana={spec['window'][0]:.2f}-{spec['window'][1]:.2f}")

    # 2. Encaje temporal respetando ventanas y orden sin solapamientos
    lines_out: list[dict[str, Any]] = []
    cues_out: list[dict[str, Any]] = []
    voice_mix = np.zeros(TOTAL_SAMPLES, dtype=np.float32)

    prev_end = 0.0
    for item in built_lines:
        spec = item["spec"]
        lid = spec["id"]
        speaker = spec["speaker"]
        w0, w1 = spec["window"]
        d = item["speech_dur"]

        start = max(w0, prev_end + 0.16)
        if start + d > w1:
            start = max(prev_end + 0.10, w1 - d)
            if start < prev_end + 0.06:
                print(f"  ! {lid} ajustada levemente ({d:.2f}s > {w1 - prev_end:.2f}s)")
                start = prev_end + 0.06
        end = start + d

        # Mezclar audio en voice_mix con precisión de muestra exacta
        s0 = int(round(start * SR))
        s1 = min(TOTAL_SAMPLES, s0 + len(item["audio"]))
        if s1 > s0:
            voice_mix[s0:s1] += item["audio"][: s1 - s0]

        # Generar cues palabra por palabra para esta línea
        line_cues: list[dict[str, Any]] = []
        for ci, c in enumerate(item["clauses"]):
            c_start = start + c["rel_start"]
            words = align_words(item["voice"], c["disp"], c["audio"], c_start, c["speech_dur"])
            sub_cues = split_words_into_cues(f"{lid}_{ci}", speaker, words)
            line_cues.extend(sub_cues)

        full_text = " ".join(c["disp"] for c in item["clauses"])
        lines_out.append({
            "id": lid,
            "speaker": speaker,
            "text": full_text,
            "start": round(start, 3),
            "end": round(end, 3),
            "dur": round(d, 3),
            "cues": [c["id"] for c in line_cues],
        })
        cues_out.extend(line_cues)
        prev_end = end

    # 3. Garantizar cues estrictamente ordenados y sin solapamiento jamás
    for i in range(len(cues_out) - 1):
        nxt_start = cues_out[i + 1]["start"]
        if cues_out[i]["end"] > nxt_start - 0.03:
            cues_out[i]["end"] = round(max(cues_out[i]["start"] + 0.10, nxt_start - 0.03), 3)
            # Ajustar también la última palabra del cue
            if cues_out[i]["words"]:
                cues_out[i]["words"][-1]["end"] = min(cues_out[i]["words"][-1]["end"], cues_out[i]["end"])

    # Silencio garantizado a partir de 59.0s en voice_mix
    voice_mix[int(59.0 * SR) :] = 0.0
    pk = float(np.max(np.abs(voice_mix)))
    if pk > 0.98:
        voice_mix *= 0.98 / pk

    vmix_path = ROOT / "assets" / "audio" / "voice_mix.wav"
    write_wav_f32(vmix_path, voice_mix)

    # 4. Anclas maestras compartidas (Single Source of Truth para sfx.py, mix.py y reel.html)
    L = {x["id"]: x for x in lines_out}
    # Buscar palabras clave de Escena 1 para tipografía cinética clavada a la voz
    s1_words = [w for c in cues_out if c["line_id"].startswith("s1_narr") for w in c["words"]]

    def find_word_start(words_list: list[dict[str, Any]], needle: str, fallback: float) -> float:
        needle_l = needle.lower()
        for w in words_list:
            if needle_l in w["w"].lower():
                return w["start"]
        return fallback

    s2_words = [w for c in cues_out if c["line_id"].startswith("s2_marcos") for w in c["words"]]

    slam_t = round(L["s2_marcos"]["end"] + 0.06, 3)
    st1_t = round(slam_t + 0.24, 3)
    st2_t = round(L["s5_criatura"]["start"] - 2.65, 3)
    piano_cut = round(L["s5_criatura"]["end"] + 0.28, 3)

    anchors = {
        "k1_termino": round(find_word_start(s1_words, "mundo", L["s1_narr"]["start"]), 3),
        "k1_19dias": round(find_word_start(s1_words, "19", L["s1_narr"]["start"] + 1.4), 3),
        "k1_razon": round(find_word_start(s1_words, "razón", L["s1_narr"]["start"] + 3.6), 3),
        "k1_hija": round(find_word_start(s1_words, "hija", L["s1_narr"]["end"] - 0.8), 3),
        "k2_piso14": round(find_word_start(s2_words, "piso", L["s2_marcos"]["start"] + 1.0), 3),
        "knocks": round(max(7.80, L["s2_padre"]["start"] - 0.78), 3),
        "door_open": round(L["s2_padre"]["start"] - 0.24, 3),
        "slam": slam_t,
        "jumpscare1": st1_t,
        "breath_chase": round(st1_t + 0.82, 3),
        "piano_in": round(L["s3_marcos"]["start"] - 0.35, 3),
        "click": round(L["s4_sofia_rec"]["start"] - 0.34, 3),
        "jumpscare2": st2_t,
        "piano_cut": piano_cut,
        "drone_start": piano_cut,
        "cry1": round(L["s6_marcos"]["end"] + 0.10, 3),
        "cry2": round(L["s6_sofia"]["end"] + 0.16, 3),
        "blackout": 59.0,
    }

    timeline = {
        "version": 2,
        "duration": TOTAL_DUR,
        "fps": 30,
        "lines": lines_out,
        "cues": cues_out,
        "anchors": anchors,
    }
    (ROOT / "timeline.json").write_text(json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\nÚltima línea termina en {lines_out[-1]['end']:.3f}s (meta < 58.50s)")
    print(f"Total cues sincronizados: {len(cues_out)}")
    for c in cues_out:
        print(f"  [{c['start']:6.3f} - {c['end']:6.3f}] ({c['speaker']:8s}) {c['text']}")
    print(f"voice_mix.wav OK — {len(voice_mix)/SR:.3f}s")


if __name__ == "__main__":
    main()
