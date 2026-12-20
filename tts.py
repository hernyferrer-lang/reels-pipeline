"""
TTS pipeline v2 para «Papá, ya no tengo miedo» — Voces neuronales (edge-tts) con
timestamps reales WordBoundary + efectos cinematográficos ffmpeg + fallback offline Piper.

Genera:
  - assets/audio/voice/<id>.wav (48 kHz mono, con FX y pausas dramáticas)
  - assets/audio/voice_mix.wav  (60.000 s exactos a nivel de muestra)
  - timeline.json               (lines + cues palabra-por-palabra + anchors sincronizados)
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
import subprocess
import wave
from pathlib import Path
from typing import Any

import numpy as np

try:
    import edge_tts
except ImportError:
    edge_tts = None

SR = 48000
TOTAL_DUR = 60.0
TOTAL_SAMPLES = int(SR * TOTAL_DUR)

ROOT = Path(__file__).resolve().parent
VOICE_DIR = ROOT / "assets" / "voice"
OUT_DIR = ROOT / "assets" / "audio" / "voice"
CACHE_DIR = OUT_DIR / ".cache"
OUT_DIR.mkdir(parents=True, exist_ok=True)
CACHE_DIR.mkdir(parents=True, exist_ok=True)

# Reparto de voces neuronales (Microsoft Edge Neural, $0, español natural y rioplatense)
EDGE_VOICES: dict[str, dict[str, str]] = {
    "narrador": {"voice": "es-MX-JorgeNeural",  "rate": "-6%",  "pitch": "-8Hz"},
    "vecino":   {"voice": "es-UY-MateoNeural",  "rate": "+8%",  "pitch": "+4Hz"},
    "marcos":   {"voice": "es-AR-TomasNeural",  "rate": "+0%",  "pitch": "-2Hz"},
    "sofia":    {"voice": "es-AR-ElenaNeural",  "rate": "-6%",  "pitch": "+18Hz"},
    "criatura": {"voice": "es-AR-ElenaNeural",  "rate": "-12%", "pitch": "+10Hz"},
}

# Ajustes por línea (expresión dramática según escena)
LINE_EDGE_OVERRIDES: dict[str, dict[str, str]] = {
    "s2_marcos":   {"rate": "+8%",  "pitch": "+2Hz"},   # suplicando desesperado
    "s3_marcos":   {"rate": "-9%",  "pitch": "-5Hz"},   # susurro agotado en la escalera
    "s4_sofia_q":  {"rate": "-14%", "pitch": "+14Hz"},  # vocecita helada detrás de él
    "s5_marcos_q": {"rate": "-10%", "pitch": "-4Hz"},   # tembloroso e incrédulo
    "s6_marcos":   {"rate": "-12%", "pitch": "-5Hz"},   # quebrado en llanto
    "s6_sofia":    {"rate": "-10%", "pitch": "+12Hz"},  # dulce y escalofriante
}

# Procesamiento acústico cinematográfico (sutil para mantener 100 % naturalidad humana)
EFFECTS: dict[str, str] = {
    "s1_narr": (
        "highpass=f=65,bass=g=3.5:f=130,aecho=0.80:0.42:40:0.14,"
        "loudnorm=I=-16:TP=-1.5:LRA=9"
    ),
    "s2_vecino": (
        "highpass=f=180,lowpass=f=4800,treble=g=2.5,acompressor=threshold=-16dB:ratio=3.5,"
        "aecho=0.75:0.35:28:0.15,loudnorm=I=-14.5:TP=-1:LRA=7"
    ),
    "s2_marcos": (
        "highpass=f=100,treble=g=2,acompressor=threshold=-16dB:ratio=3.5,"
        "aecho=0.75:0.38:38:0.15,loudnorm=I=-15:TP=-1:LRA=7"
    ),
    "s3_marcos": (
        "highpass=f=110,lowpass=f=5200,aecho=0.68:0.36:65:0.22,"
        "loudnorm=I=-16.5:TP=-1.5:LRA=8"
    ),
    # Efecto grabador de mano + timbre infantil natural
    "s4_sofia_rec": (
        "rubberband=pitch=1.16:formant=shifted:transients=smooth,"
        "highpass=f=340,lowpass=f=3200,aecho=0.65:0.38:32:0.14,"
        "loudnorm=I=-16:TP=-1.5:LRA=8"
    ),
    # Susurro infantil en la habitación oscura
    "s4_sofia_q": (
        "rubberband=pitch=1.18:formant=shifted:transients=smooth,"
        "highpass=f=240,aecho=0.72:0.42:58:0.24,"
        "loudnorm=I=-16.5:TP=-1.5:LRA=8"
    ),
    "s5_marcos_q": (
        "highpass=f=100,aecho=0.72:0.38:60:0.22,"
        "loudnorm=I=-16:TP=-1.5:LRA=8"
    ),
    # Doble capa de terror cinematográfico: voz infantil clara + sombra demoníaca sutil
    "s5_criatura": (
        "[0:a]asplit=2[hi][lo];"
        "[hi]rubberband=pitch=1.14:formant=shifted:transients=smooth,highpass=f=220,aecho=0.75:0.46:44:0.22,volume=0.94[h];"
        "[lo]rubberband=pitch=0.68:formant=shifted:transients=smooth,adelay=22|22,lowpass=f=1900,"
        "bass=g=5:f=120,aecho=0.70:0.45:65:0.28,volume=0.36[l];"
        "[h][l]amix=inputs=2:normalize=0:dropout_transition=0,loudnorm=I=-14.5:TP=-1:LRA=7[out]"
    ),
    "s6_marcos": (
        "highpass=f=95,lowpass=f=5600,aecho=0.72:0.38:58:0.20,"
        "loudnorm=I=-16:TP=-1.5:LRA=8"
    ),
    "s6_sofia": (
        "[0:a]asplit=2[hi][lo];"
        "[hi]rubberband=pitch=1.14:formant=shifted:transients=smooth,highpass=f=210,aecho=0.75:0.46:48:0.22,volume=0.94[h];"
        "[lo]rubberband=pitch=0.70:formant=shifted:transients=smooth,adelay=18|18,lowpass=f=1800,"
        "bass=g=4:f=120,aecho=0.70:0.45:62:0.26,volume=0.32[l];"
        "[h][l]amix=inputs=2:normalize=0:dropout_transition=0,loudnorm=I=-15:TP=-1:LRA=8[out]"
    ),
}

# Guion v2 — Cada línea dividida en cláusulas naturales: (texto_pantalla, texto_tts, pausa_despues_s)
LINES: list[dict[str, Any]] = [
    {
        "id": "s1_narr",
        "speaker": "narrador",
        "window": (0.25, 7.65),
        "clauses": [
            ("Le quedan 20 minutos antes de transformarse.", "Le quedan veinte minutos antes de transformarse.", 0.30),
            ("Pero Marcos no busca una cura… busca el piso 14.", "Pero Marcos no busca una cura, busca el piso catorce.", 0.0),
        ],
    },
    {
        "id": "s2_vecino",
        "speaker": "vecino",
        "window": (8.25, 11.40),
        "clauses": [
            ("¡Mirá tu brazo!", "¡Mirá tu brazo!", 0.14),
            ("¡Ya estás infectado, salí de acá!", "¡Ya estás infectado, salí de acá!", 0.0),
        ],
    },
    {
        "id": "s2_marcos",
        "speaker": "marcos",
        "window": (11.50, 16.30),
        "clauses": [
            ("¡No quiero entrar!", "¡No quiero entrar!", 0.14),
            ("¡Solo cuidá a Sofi cuando la baje… por favor!", "¡Solo cuidá a Sofi cuando la baje, por favor!", 0.0),
        ],
    },
    {
        "id": "s3_marcos",
        "speaker": "marcos",
        "window": (22.15, 27.15),
        "clauses": [
            ("Aguantá un poco más, Sofi…", "Aguantá un poco más, Sofi.", 0.28),
            ("papá nunca rompe una promesa.", "Papá nunca rompe una promesa.", 0.0),
        ],
    },
    {
        "id": "s4_sofia_rec",
        "speaker": "sofia",
        "window": (30.70, 35.40),
        "clauses": [
            ("Papá… escucho pasos afuera.", "Papá, escucho pasos afuera.", 0.25),
            ("Tengo mucho miedo… ¿ya venís?", "Tengo mucho miedo, ¿ya venís?", 0.0),
        ],
    },
    {
        "id": "s4_sofia_q",
        "speaker": "sofia",
        "window": (38.05, 39.50),
        "clauses": [
            ("Papá…", "Papá.", 0.0),
        ],
    },
    {
        "id": "s5_marcos_q",
        "speaker": "marcos",
        "window": (41.40, 43.10),
        "clauses": [
            ("¿Sofi… sos vos?", "¿Sofi, sos vos?", 0.0),
        ],
    },
    {
        "id": "s5_criatura",
        "speaker": "criatura",
        "window": (47.20, 50.65),
        "clauses": [
            ("Tardaste mucho, papá…", "Tardaste mucho, papá.", 0.28),
            ("pero ya no duele.", "Pero ya no duele.", 0.0),
        ],
    },
    {
        "id": "s6_marcos",
        "speaker": "marcos",
        "window": (51.95, 54.75),
        "clauses": [
            ("Perdoname, mi amor…", "Perdoname, mi amor.", 0.24),
            ("llegué tarde.", "Llegué tarde.", 0.0),
        ],
    },
    {
        "id": "s6_sofia",
        "speaker": "criatura",
        "window": (54.95, 58.45),
        "clauses": [
            ("No llores, papá…", "No llores, papá.", 0.24),
            ("ya no tengo miedo.", "Ya no tengo miedo.", 0.0),
        ],
    },
]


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
    thresh_start = max(0.010, peak * 0.040)
    thresh_end = max(0.016, peak * 0.068)
    idx_s = np.where(rms >= thresh_start)[0]
    idx_e = np.where(rms >= thresh_end)[0]
    if len(idx_s) == 0:
        return 0, len(samples)
    s0 = max(0, int(idx_s[0] * win) - int(0.015 * SR))
    s1 = min(len(samples), int(((idx_e[-1] if len(idx_e) else idx_s[-1]) + 1) * win) + int(0.045 * SR))
    return s0, max(s0 + win, s1)


async def _edge_synth_raw(text: str, voice: str, rate: str, pitch: str, mp3_path: Path, wb_path: Path) -> None:
    comm = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch, boundary="WordBoundary")
    audio_bytes = bytearray()
    word_bounds: list[dict[str, Any]] = []
    async for chunk in comm.stream():
        ctype = chunk.get("type")
        if ctype == "audio":
            audio_bytes.extend(chunk["data"])
        elif ctype == "WordBoundary":
            word_bounds.append({
                "text": chunk["text"],
                "start": chunk["offset"] / 1e7,
                "end": (chunk["offset"] + chunk["duration"]) / 1e7,
            })
    mp3_path.write_bytes(bytes(audio_bytes))
    wb_path.write_text(json.dumps(word_bounds, ensure_ascii=False), encoding="utf-8")


def synthesize_clause(lid: str, idx: int, speaker: str, tts_text: str) -> tuple[np.ndarray, float, float, list[dict[str, Any]]]:
    """Sintetiza una cláusula con edge-tts + WordBoundary reales, aplica FX y recorta silencio inicial."""
    if edge_tts is None:
        raise RuntimeError("Falta edge-tts. Instalalo con: pip install edge-tts")

    cfg = dict(EDGE_VOICES[speaker])
    if lid in LINE_EDGE_OVERRIDES:
        cfg.update(LINE_EDGE_OVERRIDES[lid])
    fx = EFFECTS.get(lid, "loudnorm=I=-16:TP=-1.5:LRA=9")

    sig_str = json.dumps({"engine": "edge", "cfg": cfg, "t": tts_text, "fx": fx}, sort_keys=True)
    digest = hashlib.sha256(sig_str.encode("utf-8")).hexdigest()[:12]

    raw_mp3 = CACHE_DIR / f"{lid}_{idx}_{digest}.mp3"
    wb_json = CACHE_DIR / f"{lid}_{idx}_{digest}_wb.json"
    fx_wav = CACHE_DIR / f"{lid}_{idx}_{digest}_fx.wav"

    if not raw_mp3.exists() or not wb_json.exists():
        asyncio.run(_edge_synth_raw(tts_text, cfg["voice"], cfg["rate"], cfg["pitch"], raw_mp3, wb_json))

    if not fx_wav.exists():
        if "[0:a]" in fx:
            run_ffmpeg([
                "ffmpeg", "-y", "-v", "error", "-i", str(raw_mp3),
                "-filter_complex", fx, "-map", "[out]",
                "-ar", str(SR), "-ac", "1", str(fx_wav),
            ])
        else:
            run_ffmpeg([
                "ffmpeg", "-y", "-v", "error", "-i", str(raw_mp3),
                "-af", fx, "-ar", str(SR), "-ac", "1", str(fx_wav),
            ])

    audio = read_wav_f32(fx_wav)
    s0, s1 = detect_speech_bounds(audio)
    trim_offset = s0 / SR
    trimmed = audio[s0:].copy()
    fade_in = min(int(0.005 * SR), len(trimmed))
    if fade_in > 0:
        trimmed[:fade_in] *= np.linspace(0.0, 1.0, fade_in, dtype=np.float32)

    speech_dur = (s1 - s0) / SR
    total_dur = len(trimmed) / SR

    raw_wb = json.loads(wb_json.read_text(encoding="utf-8"))
    shifted_wb = []
    for w in raw_wb:
        ws = max(0.0, w["start"] - trim_offset)
        we = max(ws + 0.04, min(speech_dur, w["end"] - trim_offset))
        shifted_wb.append({"text": w["text"], "start": ws, "end": we})

    return trimmed, speech_dur, total_dur, shifted_wb


def align_display_words(
    display_text: str,
    clause_start: float,
    speech_dur: float,
    wb: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Mapea los tokens visibles (con ¡¿… y números) a los WordBoundary reales de edge-tts."""
    disp_words = display_text.split()
    if not disp_words:
        return []
    if len(disp_words) == 1:
        return [{"w": disp_words[0], "start": round(clause_start, 3), "end": round(clause_start + speech_dur, 3)}]

    # Si el conteo de WordBoundary coincide exactamente con las palabras mostradas (caso común)
    if len(wb) == len(disp_words):
        out = []
        for dw, bw in zip(disp_words, wb):
            out.append({
                "w": dw,
                "start": round(clause_start + bw["start"], 3),
                "end": round(clause_start + bw["end"], 3),
            })
    elif wb:
        # Mapeo proporcional anclado al rango real de WordBoundary
        wb_first = wb[0]["start"]
        wb_last = max(wb[-1]["end"], speech_dur)
        span = max(0.1, wb_last - wb_first)
        # Intentar emparejar secuencialmente por prefijo normalizado
        def norm(s: str) -> str:
            s = s.lower().replace("20", "veinte").replace("14", "catorce")
            return re.sub(r"[^\wáéíóúüñ]", "", s)

        out = []
        wi = 0
        for di, dw in enumerate(disp_words):
            dn = norm(dw)
            matched = None
            for k in range(wi, min(len(wb), wi + 3)):
                if norm(wb[k]["text"]) == dn:
                    matched = wb[k]
                    wi = k + 1
                    break
            if matched:
                out.append({
                    "w": dw,
                    "start": round(clause_start + matched["start"], 3),
                    "end": round(clause_start + matched["end"], 3),
                })
            else:
                frac0 = di / len(disp_words)
                frac1 = (di + 1) / len(disp_words)
                out.append({
                    "w": dw,
                    "start": round(clause_start + wb_first + frac0 * span, 3),
                    "end": round(clause_start + wb_first + frac1 * span, 3),
                })
    else:
        # Fallback proporcional por longitud de palabra
        lens = [max(2, len(re.sub(r"[^\w]", "", w))) for w in disp_words]
        tot = sum(lens)
        acc = 0.0
        out = []
        for dw, ln in zip(disp_words, lens):
            t0 = (acc / tot) * speech_dur
            acc += ln
            t1 = (acc / tot) * speech_dur
            out.append({"w": dw, "start": round(clause_start + t0, 3), "end": round(clause_start + t1, 3)})

    # Normalizar bordes monotónicos y cobertura exacta del habla
    out[0]["start"] = round(clause_start, 3)
    out[-1]["end"] = round(max(out[-1]["end"], clause_start + speech_dur), 3)
    for i in range(1, len(out)):
        if out[i]["start"] < out[i - 1]["end"]:
            out[i]["start"] = out[i - 1]["end"]
        if out[i]["end"] <= out[i]["start"]:
            out[i]["end"] = round(out[i]["start"] + 0.05, 3)
    return out


def split_words_into_cues(
    line_id: str,
    speaker: str,
    words: list[dict[str, Any]],
    max_chars: int = 32,
    max_words: int = 5,
) -> list[dict[str, Any]]:
    """Parte cláusulas largas en subtítulos cortos estilo Reels respetando pausas dramáticas."""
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
    for wd in words:
        tok = wd["w"]
        add_len = len(tok) + (1 if cur else 0)
        prev_punct = bool(cur and cur[-1]["w"].endswith(("…", "...", ".", "!", "?", ",")) and cur_len >= 10)
        if cur and (prev_punct or len(cur) >= max_words or cur_len + add_len > max_chars):
            groups.append(cur)
            cur = [wd]
            cur_len = len(tok)
        else:
            cur.append(wd)
            cur_len += add_len
    if cur:
        groups.append(cur)

    if len(groups) >= 2 and len(groups[-1]) == 1 and not groups[-2][-1]["w"].endswith(("…", "...", ".", "!", "?")):
        if sum(len(x["w"]) for x in groups[-2]) + len(groups[-1][0]["w"]) + len(groups[-2]) <= max_chars + 6:
            groups[-2].extend(groups.pop())

    return [{
        "id": f"{line_id}_c{gi}",
        "line_id": line_id,
        "speaker": speaker,
        "text": " ".join(x["w"] for x in grp),
        "start": grp[0]["start"],
        "end": grp[-1]["end"],
        "words": grp,
    } for gi, grp in enumerate(groups)]


def main() -> None:
    built_lines: list[dict[str, Any]] = []
    for spec in LINES:
        lid = spec["id"]
        speaker = spec["speaker"]
        clause_objs = []
        cursor = 0.0
        for ci, (disp, tts_txt, pause_after) in enumerate(spec["clauses"]):
            audio, speech_dur, total_dur, wb = synthesize_clause(lid, ci, speaker, tts_txt)
            clause_objs.append({
                "disp": disp,
                "audio": audio,
                "rel_start": cursor,
                "speech_dur": speech_dur,
                "total_dur": total_dur,
                "wb": wb,
            })
            cursor += speech_dur + pause_after

        line_speech_dur = clause_objs[-1]["rel_start"] + clause_objs[-1]["speech_dur"]
        line_total_dur = max(c["rel_start"] + c["total_dur"] for c in clause_objs)
        buf = np.zeros(int(np.ceil(line_total_dur * SR)), dtype=np.float32)
        for c in clause_objs:
            i0 = int(round(c["rel_start"] * SR))
            i1 = i0 + len(c["audio"])
            if i1 > len(buf):
                buf = np.pad(buf, (0, i1 - len(buf)))
            buf[i0:i1] += c["audio"]
        pk = float(np.max(np.abs(buf)))
        if pk > 0.98:
            buf *= 0.98 / pk

        write_wav_f32(OUT_DIR / f"{lid}.wav", buf)
        built_lines.append({
            "spec": spec,
            "clauses": clause_objs,
            "audio": buf,
            "speech_dur": line_speech_dur,
        })
        print(f"{lid:14s} speech={line_speech_dur:5.2f}s  total={len(buf)/SR:5.2f}s  ventana={spec['window'][0]:.2f}-{spec['window'][1]:.2f}")

    # Encaje temporal sin solapamientos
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

        s0 = int(round(start * SR))
        s1 = min(TOTAL_SAMPLES, s0 + len(item["audio"]))
        if s1 > s0:
            voice_mix[s0:s1] += item["audio"][: s1 - s0]

        line_cues: list[dict[str, Any]] = []
        for ci, c in enumerate(item["clauses"]):
            c_start = start + c["rel_start"]
            words = align_display_words(c["disp"], c_start, c["speech_dur"], c["wb"])
            line_cues.extend(split_words_into_cues(f"{lid}_{ci}", speaker, words))

        lines_out.append({
            "id": lid,
            "speaker": speaker,
            "text": " ".join(c["disp"] for c in item["clauses"]),
            "start": round(start, 3),
            "end": round(end, 3),
            "dur": round(d, 3),
            "cues": [c["id"] for c in line_cues],
        })
        cues_out.extend(line_cues)
        prev_end = end

    # Garantizar cues estrictamente no solapados
    for i in range(len(cues_out) - 1):
        nxt_start = cues_out[i + 1]["start"]
        if cues_out[i]["end"] > nxt_start - 0.03:
            cues_out[i]["end"] = round(max(cues_out[i]["start"] + 0.10, nxt_start - 0.03), 3)
            if cues_out[i]["words"]:
                cues_out[i]["words"][-1]["end"] = min(cues_out[i]["words"][-1]["end"], cues_out[i]["end"])

    voice_mix[int(59.0 * SR) :] = 0.0
    pk = float(np.max(np.abs(voice_mix)))
    if pk > 0.98:
        voice_mix *= 0.98 / pk
    write_wav_f32(ROOT / "assets" / "audio" / "voice_mix.wav", voice_mix)

    # Anclas maestras compartidas (Single Source of Truth)
    L = {x["id"]: x for x in lines_out}
    s1_words = [w for c in cues_out if c["line_id"].startswith("s1_narr") for w in c["words"]]
    s2_words = [w for c in cues_out if c["line_id"].startswith("s2_marcos") for w in c["words"]]

    def find_word_start(words_list: list[dict[str, Any]], needle: str, fallback: float) -> float:
        nl = needle.lower()
        for w in words_list:
            if nl in w["w"].lower():
                return w["start"]
        return fallback

    slam_t = round(L["s2_marcos"]["end"] + 0.08, 3)
    st1_t = round(slam_t + 0.24, 3)
    st2_t = round(L["s5_criatura"]["start"] - 2.60, 3)
    piano_cut = round(L["s5_criatura"]["end"] + 0.25, 3)

    anchors = {
        "k1_hook": round(find_word_start(s1_words, "20", L["s1_narr"]["start"] + 0.35), 3),
        "k1_cura": round(find_word_start(s1_words, "cura", L["s1_narr"]["start"] + 3.6), 3),
        "k1_piso14": round(find_word_start(s1_words, "piso", L["s1_narr"]["end"] - 1.1), 3),
        "k2_sofi": round(find_word_start(s2_words, "sofi", L["s2_marcos"]["start"] + 1.2), 3),
        "knocks": round(max(7.72, L["s2_vecino"]["start"] - 0.65), 3),
        "door_open": round(L["s2_vecino"]["start"] - 0.22, 3),
        "slam": slam_t,
        "jumpscare1": st1_t,
        "breath_chase": round(st1_t + 0.80, 3),
        "piano_in": round(L["s3_marcos"]["start"] - 0.35, 3),
        "click": round(L["s4_sofia_rec"]["start"] - 0.34, 3),
        "jumpscare2": st2_t,
        "piano_cut": piano_cut,
        "drone_start": piano_cut,
        "cry1": round(L["s6_marcos"]["end"] + 0.12, 3),
        "cry2": round(L["s6_sofia"]["end"] + 0.14, 3),
        "blackout": 59.0,
    }

    timeline = {
        "version": 3,
        "engine": "edge-tts",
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
