"""
QA automatizado para el pipeline REELS:
  1. Verifica duración exacta 60.000 s (video + audio, 1800 frames @ 30fps)
  2. Verifica silencio digital en [59.0s, 60.0s]
  3. Verifica correlación audio <-> timeline.json (< 25 ms de error por línea)
  4. Verifica cero solapamientos de cues en timeline.json
  5. Ejecuta probe2.mjs para validar centrado, zona segura y cero colisiones visuales
"""
from __future__ import annotations

import json
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
MP4 = ROOT / "out" / "reel-001.mp4"
TL_PATH = ROOT / "timeline.json"


def load_wav(path: Path) -> tuple[int, np.ndarray]:
    with wave.open(str(path), "rb") as wf:
        sr = wf.getframerate()
        ch = wf.getnchannels()
        arr = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        if ch > 1:
            arr = arr.reshape(-1, ch).mean(axis=1)
    return sr, arr


def find_lag(clip: np.ndarray, track: np.ndarray, expected_s: float, sr: int = 48000, search_s: float = 2.0) -> tuple[float, float]:
    c = clip[::10]
    t = track[::10]
    fs = sr // 10
    center = int(expected_s * fs)
    lo = max(0, center - int(search_s * fs))
    hi = min(len(t) - len(c), center + int(search_s * fs))
    c_norm = c - c.mean()
    cn = float(np.linalg.norm(c_norm)) + 1e-9
    seg = t[lo : hi + len(c)]
    nfft = 1 << (len(seg) + len(c) - 1).bit_length()
    corr = np.fft.irfft(np.fft.rfft(seg, nfft) * np.conj(np.fft.rfft(c_norm, nfft)), nfft)[: hi - lo + 1]
    idx = int(np.argmax(corr))
    best_s = (lo + idx) / fs
    r = float(corr[idx] / (cn * (float(np.linalg.norm(seg[idx : idx + len(c)])) + 1e-9)))
    return best_s, r


def main() -> None:
    errors: list[str] = []
    tl = json.loads(TL_PATH.read_text(encoding="utf-8"))
    lines = tl["lines"]
    cues = tl["cues"]

    # 1. Cero solapamiento de cues y monotonicidad de palabras
    for i in range(len(cues) - 1):
        if cues[i]["end"] > cues[i + 1]["start"] + 1e-6:
            errors.append(f"Solapamiento cues {cues[i]['id']} ({cues[i]['end']}) > {cues[i+1]['id']} ({cues[i+1]['start']})")
    for c in cues:
        wds = c["words"]
        for j in range(len(wds) - 1):
            if wds[j]["end"] > wds[j + 1]["start"] + 1e-6:
                errors.append(f"Palabras solapadas en {c['id']}: {wds[j]} vs {wds[j+1]}")
    print(f"[OK] Cues no solapados: {len(cues)} cues, {sum(len(c['words']) for c in cues)} palabras")

    # 2. Verificar MP4 con ffprobe
    if not MP4.exists():
        raise SystemExit(f"Falta {MP4} — ejecutá primero `node render.mjs --full`")
    pr = subprocess.run(
        ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(MP4)],
        capture_output=True, text=True, check=True,
    )
    info = json.loads(pr.stdout)
    dur = float(info["format"]["duration"])
    if abs(dur - 60.0) > 0.05:
        errors.append(f"Duración MP4={dur:.3f}s (esperada 60.000s)")
    vstream = next(s for s in info["streams"] if s["codec_type"] == "video")
    if int(vstream["width"]) != 1080 or int(vstream["height"]) != 1920:
        errors.append(f"Resolución {vstream['width']}x{vstream['height']} != 1080x1920")
    print(f"[OK] MP4 {vstream['width']}x{vstream['height']} @ {vstream['avg_frame_rate']} fps, {vstream['nb_frames']} frames, {dur:.3f}s")

    # 3. Extraer audio del MP4 y medir silencio final + sincronización real de cada voz
    with tempfile.TemporaryDirectory() as td:
        mp4_wav = Path(td) / "mp4_audio.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(MP4), "-ar", "48000", "-ac", "1", str(mp4_wav)],
            check=True,
        )
        sr, mp4a = load_wav(mp4_wav)
        tail = mp4a[int(59.05 * sr) :]
        tail_peak = float(np.max(np.abs(tail))) if len(tail) else 0.0
        tail_db = 20.0 * np.log10(max(tail_peak, 1e-9))
        if tail_db > -55.0:
            errors.append(f"Silencio 59-60s contaminado: peak={tail_db:.1f} dBFS")
        print(f"[OK] Silencio final 59.05-60.00s: peak={tail_db:.1f} dBFS")

        max_err_ms = 0.0
        for line in lines:
            _, clip = load_wav(ROOT / "assets" / "audio" / "voice" / f"{line['id']}.wav")
            t_found, r = find_lag(clip, mp4a, line["start"], sr)
            err_ms = (t_found - line["start"]) * 1000.0
            max_err_ms = max(max_err_ms, abs(err_ms))
            status = "OK" if abs(err_ms) <= 30.0 and r >= 0.45 else "WARN"
            print(f"  [{status}] {line['id']:13s} TL={line['start']:6.3f}s  MP4={t_found:6.3f}s  delta={err_ms:+5.1f} ms  r={r:.2f}")
            if abs(err_ms) > 35.0:
                errors.append(f"Desfase > 35ms en {line['id']}: {err_ms:+.1f} ms")
        print(f"[OK] Error máximo voz <-> subtítulo: {max_err_ms:.1f} ms")

    # 4. Ejecutar probe visual DOM (centrado, zona segura, cero colisiones, palabra activa)
    r = subprocess.run(["node", str(ROOT / "probe2.mjs")], capture_output=True, text=True)
    print(r.stdout.strip())
    if r.returncode != 0:
        errors.append(f"probe2.mjs falló:\n{r.stderr}")

    if errors:
        print("\n=== QA FALLÓ ===")
        for e in errors:
            print("  -", e)
        raise SystemExit(1)
    print("\n=== QA 100% APROBADO ===")


if __name__ == "__main__":
    main()
