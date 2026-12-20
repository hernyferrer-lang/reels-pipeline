"""
TTS pipeline para «Papá, ya no tengo miedo» — Piper local + efectos ffmpeg.
Genera: assets/audio/voice/<id>.wav (con efectos ya aplicados) + timeline.json
"""
import json
import subprocess
import wave
from pathlib import Path

from piper import PiperVoice, SynthesisConfig

ROOT = Path(r"C:\Users\lbapt\reels")
VOICE_DIR = ROOT / "assets" / "voice"
OUT_DIR = ROOT / "assets" / "audio" / "voice"
OUT_DIR.mkdir(parents=True, exist_ok=True)

VOICES = {
    "narrador": (VOICE_DIR / "es_MX-claude-high.onnx", dict(length_scale=1.06, noise_scale=0.60, noise_w_scale=0.8)),
    "marcos":   (VOICE_DIR / "es_MX-ald-medium.onnx",   dict(length_scale=1.02, noise_scale=0.70, noise_w_scale=0.9)),
    "padre":    (VOICE_DIR / "es_MX-claude-high.onnx",  dict(length_scale=0.97, noise_scale=0.90, noise_w_scale=1.0)),
    "sofia":    (VOICE_DIR / "es_AR-daniela-high.onnx", dict(length_scale=1.05, noise_scale=0.55, noise_w_scale=0.7)),
    "criatura": (VOICE_DIR / "es_AR-daniela-high.onnx", dict(length_scale=1.10, noise_scale=0.66, noise_w_scale=0.8)),
}

# Efectos ffmpeg por línea (aplicados tras sintetizar). {in} -> {out}
EFFECTS = {
    "s1_narr":    "bass=g=3.5:f=160,aecho=0.7:0.5:55:0.22,loudnorm=I=-16:TP=-1.5:LRA=11",
    "s2_padre":   "rubberband=pitch=1.10:transients=crisp,treble=g=4,acompressor=threshold=-14dB:ratio=4,loudnorm=I=-14:TP=-1:LRA=7",
    "s2_marcos":  "treble=g=2,acompressor=threshold=-15dB:ratio=4,loudnorm=I=-15:TP=-1:LRA=7",
    "s3_marcos":  "aecho=0.55:0.35:70:0.25,volume=-2.5dB,loudnorm=I=-17:TP=-1.5:LRA=9",  # susurro con reverb de escalera
    "s4_sofia_rec": "highpass=f=340,lowpass=f=3300,aecho=0.6:0.4:40:0.18,volume=1dB,loudnorm=I=-17:TP=-2:LRA=9",  # grabador
    "s4_sofia_q": "rubberband=pitch=1.30:transients=smooth,highpass=f=300,loudnorm=I=-16:TP=-1.5:LRA=8",
    "s5_marcos_q": "aecho=0.5:0.3:60:0.2,loudnorm=I=-16:TP=-1.5:LRA=8",
    "s5_criatura": "rubberband=pitch=0.72:transients=crisp,acrusher=level_in=1:level_out=1:bits=6:mode=log:aa=1,aecho=0.8:0.6:55:0.35,bass=g=6:f=120,loudnorm=I=-14:TP=-1:LRA=7",
    "s6_marcos":  "aecho=0.55:0.35:65:0.25,treble=g=1,loudnorm=I=-16:TP=-1.5:LRA=9",
    "s6_sofia":   "rubberband=pitch=0.78:transients=smooth,acrusher=level_in=1:level_out=1:bits=6:mode=log:aa=1,aecho=0.75:0.55:50:0.3,bass=g=5:f=130,loudnorm=I=-15:TP=-1:LRA=8",
}

# id, locutor, texto, ventana preferida (inicio, fin) en segundos
LINES = [
    ("s1_narr",     "narrador", "El mundo terminó hace 19 días. Y Marcos solo tenía una razón para seguir vivo… su hija.", (0.30, 7.90)),
    ("s2_padre",    "padre",    "¡Está mordido! ¡Nos va a matar a todos!", (8.60, 11.50)),
    ("s2_marcos",   "marcos",   "¡Tengo una hija en el piso 14! ¡Por favor, necesito encontrarla!", (11.70, 16.30)),
    ("s3_marcos",   "marcos",   "Aguantá, mi amor… papá va a buscarte. Te lo prometí.", (23.00, 27.00)),
    ("s4_sofia_rec", "sofia",   "Papá… tengo miedo. ¿Cuándo vas a venir?", (31.00, 35.80)),
    ("s4_sofia_q",  "sofia",    "¿Papá…?", (38.20, 39.60)),
    ("s5_marcos_q", "marcos",   "¿Sofi…?", (41.60, 43.00)),
    ("s5_criatura", "criatura", "Papá… encontraste a Sofi", (47.30, 50.60)),
    ("s6_marcos",   "marcos",   "Mi niña… ¿qué te hicieron…?", (52.20, 54.70)),
    ("s6_sofia",    "criatura", "Papá… no me sueltes. Tengo miedo de mí", (55.00, 58.30)),
]


def dur(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", str(path)],
        capture_output=True, text=True,
    )
    return float(json.loads(out.stdout)["format"]["duration"])


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg falló:\n{r.stderr[-1500:]}")


def main():
    cache = {}
    for lid, speaker, text, window in LINES:
        model, kw = VOICES[speaker]
        raw = OUT_DIR / f"{lid}_raw.wav"
        if not raw.exists():
            voice = PiperVoice.load(str(model))
            cfg = SynthesisConfig(**kw)
            with wave.open(str(raw), "wb") as wf:
                voice.synthesize_wav(text, wf, syn_config=cfg)
        final = OUT_DIR / f"{lid}.wav"
        fx = EFFECTS.get(lid, "loudnorm=I=-16:TP=-1.5:LRA=11")
        run(["ffmpeg", "-y", "-v", "error", "-i", str(raw), "-af", fx,
             "-ar", "48000", "-ac", "1", str(final)])
        d = dur(final)
        cache[lid] = d
        print(f"{lid:15s} {d:6.2f}s  ventana={window[0]:.2f}-{window[1]:.2f}")

    # Encaje: respeta orden, arranca en el inicio preferido, y si se pasa del fin,
    # comprime los gaps hacia atrás sin pasar del fin de ventana.
    timeline = []
    prev_end = 0.0
    for lid, speaker, text, (w0, w1) in LINES:
        d = cache[lid]
        start = max(w0, prev_end + 0.15)
        if start + d > w1:
            start = max(prev_end + 0.10, w1 - d)  # lo más tarde posible sin pasarse
            if start < prev_end + 0.05:
                print(f"  ! {lid} NO cabe en su ventana ({d:.2f}s > {w1 - prev_end:.2f}s)")
                start = prev_end + 0.05
        end = start + d
        timeline.append(dict(id=lid, speaker=speaker, text=text,
                             start=round(start, 3), end=round(end, 3), dur=round(d, 3)))
        prev_end = end

    total_end = timeline[-1]["end"]
    print(f"\nÚltima línea termina en {total_end:.2f}s (debe ser < 58.5)")

    (ROOT / "timeline.json").write_text(
        json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8")

    # Mezcla de voz: adelay por línea sobre un silencio de 60s
    inputs, filters, mixes = [], [], []
    for i, item in enumerate(timeline):
        ms = int(round(item["start"] * 1000))
        inputs += ["-i", str(OUT_DIR / f"{item['id']}.wav")]
        filters.append(f"[{i}:a]adelay={ms}|{ms}[v{i}]")
        mixes.append(f"[v{i}]")
    fc = ";".join(filters) + ";" + "".join(mixes) + f"amix=inputs={len(mixes)}:normalize=0:dropout_transition=0,apad=whole_dur=60,aformat=sample_rates=48000:channel_layouts=mono[out]"
    run(["ffmpeg", "-y", "-v", "error"] + inputs + ["-filter_complex", fc, "-map", "[out]",
         str(ROOT / "assets" / "audio" / "voice_mix.wav")])
    print("voice_mix.wav OK,", round(dur(ROOT / "assets" / "audio" / "voice_mix.wav"), 3), "s")


if __name__ == "__main__":
    main()
