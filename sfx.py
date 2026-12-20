"""
SFX sintetizados desde cero (numpy) para «Papá, ya no tengo miedo».
Cero dependencias de terceros: todo generado matemáticamente.
Salida: assets/audio/sfx/*.wav (48 kHz mono 16-bit)
"""
from __future__ import annotations

import json
import wave
from pathlib import Path

import numpy as np

SR = 48000
ROOT = Path(__file__).resolve().parent
SFX = ROOT / "assets" / "audio" / "sfx"
SFX.mkdir(parents=True, exist_ok=True)

data = json.loads((ROOT / "timeline.json").read_text(encoding="utf-8"))
anchors = data["anchors"]
rng = np.random.default_rng(19)


def save(name: str, sig: np.ndarray, peak: float = 0.9) -> None:
    sig = np.asarray(sig, dtype=np.float64)
    # Suavizar bordes 3 ms para evitar clicks
    edge = min(int(0.003 * SR), len(sig) // 4)
    if edge > 0:
        sig = sig.copy()
        sig[:edge] *= np.linspace(0.0, 1.0, edge)
        sig[-edge:] *= np.linspace(1.0, 0.0, edge)
    m = float(np.max(np.abs(sig))) or 1.0
    sig = sig / m * peak
    pcm = (np.clip(sig, -1.0, 1.0) * 32767.0).astype(np.int16)
    with wave.open(str(SFX / f"{name}.wav"), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())
    print(f"{name:14s}.wav  {len(sig)/SR:.2f}s")


def bandpass(x: np.ndarray, lo: float, hi: float, slope: float = 1.0) -> np.ndarray:
    X = np.fft.rfft(x)
    fr = np.fft.rfftfreq(len(x), 1.0 / SR)
    # Ventana suave en frecuencia para evitar ringing metálico
    lo_w = np.clip((fr - lo * 0.7) / max(1.0, lo * 0.3), 0.0, 1.0) ** slope
    hi_w = np.clip((hi * 1.3 - fr) / max(1.0, hi * 0.3), 0.0, 1.0) ** slope
    return np.fft.irfft(X * lo_w * hi_w, len(x))


def reverb(sig: np.ndarray, taps=((0.057, 0.32), (0.093, 0.19), (0.147, 0.11))) -> np.ndarray:
    out = sig.copy()
    for d, g in taps:
        di = int(d * SR)
        if di < len(sig):
            tail = np.zeros_like(sig)
            tail[di:] = sig[:-di] * g
            out += tail
    return out


# ---------- 1. STINGER JUMPSCARE #1 (golpe brutal) ----------
n = int(1.3 * SR)
t = np.arange(n) / SR
noise = rng.standard_normal(n)
f = np.exp(np.linspace(np.log(2600), np.log(65), n))
sweep = np.sin(2 * np.pi * np.cumsum(f) / SR)
sub = np.sin(2 * np.pi * 55 * t)
sig = 0.85 * sweep * np.exp(-t * 2.5) + 0.55 * bandpass(noise, 180, 5000) * np.exp(-t * 9) + 1.0 * sub * np.exp(-t * 2.6)
sig = np.tanh(sig * 1.7)
save("stinger1", reverb(sig))

# ---------- 2. STINGER/CHILLIDO JUMPSCARE #2 (más grande) ----------
n = int(2.4 * SR)
t = np.arange(n) / SR
noise = rng.standard_normal(n)
fsc = np.concatenate([
    np.linspace(820, 2350, int(0.45 * SR)),
    np.linspace(2350, 1050, n - int(0.45 * SR)),
])
vib = 1 + 0.13 * np.sin(2 * np.pi * 7.5 * t)
screech = np.tanh(np.sin(2 * np.pi * np.cumsum(fsc * vib) / SR) * 2.1)
f2 = np.exp(np.linspace(np.log(2900), np.log(58), n))
sweep = np.sin(2 * np.pi * np.cumsum(f2) / SR)
sub = np.sin(2 * np.pi * 48 * t)
sig = (
    0.85 * screech * np.exp(-t * 1.65)
    + 0.70 * sweep * np.exp(-t * 2.0)
    + 0.45 * bandpass(noise, 200, 5500) * np.exp(-t * 6.2)
    + 1.0 * sub * np.exp(-t * 1.8)
)
sig = np.tanh(sig * 1.85)
save("stinger2", reverb(sig, taps=((0.061, 0.38), (0.101, 0.24), (0.163, 0.14))))

# ---------- 3. GOLPES EN LA PUERTA (3 golpes desesperados) ----------
knock_len = int(1.05 * SR)
knocks = np.zeros(knock_len)
for i, at in enumerate((0.0, 0.24, 0.48)):
    n = int(0.22 * SR)
    t = np.arange(n) / SR
    thud = np.sin(2 * np.pi * (96 - 28 * t) * t) * np.exp(-t * 22)
    wood = np.sin(2 * np.pi * 210 * t) * np.exp(-t * 38) * 0.35
    click = bandpass(rng.standard_normal(n) * np.exp(-t * 55), 500, 3200)
    k = 0.9 * thud + wood + 0.42 * click
    off = int(at * SR)
    knocks[off : off + n] += k * (1.0 - 0.12 * i)
save("knocks", knocks)

# ---------- 4. PORTAZO ----------
n = int(0.85 * SR)
t = np.arange(n) / SR
noise = rng.standard_normal(n)
slam = (
    0.85 * bandpass(noise, 80, 1800) * np.exp(-t * 8.5)
    + 1.0 * np.sin(2 * np.pi * 66 * t) * np.exp(-t * 4.8)
    + 0.45 * np.sin(2 * np.pi * 155 * t) * np.exp(-t * 9.5)
    + 0.28 * bandpass(noise, 1800, 5200) * np.exp(-t * 20)
)
save("slam", reverb(np.tanh(slam * 1.45), taps=((0.045, 0.22), (0.085, 0.12))))

# ---------- 5. RESPIRACIÓN AGITADA (persecución — orgánica y cálida) ----------
n = int(4.1 * SR)
t = np.arange(n) / SR
noise = rng.standard_normal(n)
air_lo = bandpass(noise, 240, 820, slope=1.5)
air_mid = bandpass(noise, 850, 1550, slope=1.5) * 0.40
breath_src = air_lo + air_mid
env = np.zeros(n)
phase = 0.0
for step_idx in range(5):
    period = 0.80 + 0.04 * (step_idx % 2)
    inh, exh = 0.28, 0.40
    i0, i1 = int(phase * SR), min(n, int((phase + inh) * SR))
    if i1 > i0:
        u = np.linspace(0, 1, i1 - i0)
        env[i0:i1] = np.sin(np.pi * u) ** 1.3 * 0.65
    j0, j1 = int((phase + inh + 0.04) * SR), min(n, int((phase + inh + 0.04 + exh) * SR))
    if j1 > j0:
        u = np.linspace(0, 1, j1 - j0)
        env[j0:j1] = (u ** 0.5) * ((1 - u) ** 1.6) * 2.4
    phase += period
fade_end = np.minimum(1.0, (n / SR - t) / 0.6)
save("breath_chase", breath_src * env * fade_end, peak=0.65)

# ---------- 6. CLIC DEL GRABADOR ----------
n = int(0.22 * SR)
t = np.arange(n) / SR
click = bandpass(rng.standard_normal(n), 1100, 5500) * np.exp(-t * 48)
beep = np.sin(2 * np.pi * 1720 * t) * np.exp(-t * 16) * 0.30
save("click", click + beep)

# ---------- 7. CAÍDA DEL ARMA (metal sordo sobre piso, escena 6) ----------
n = int(0.65 * SR)
t = np.arange(n) / SR
gun = np.zeros(n)
for hit_t, gain in ((0.0, 1.0), (0.14, 0.42), (0.24, 0.18)):
    m = int(0.25 * SR)
    tt = np.arange(m) / SR
    thud = np.sin(2 * np.pi * 115 * tt) * np.exp(-tt * 28) * 0.75
    clank = (
        np.sin(2 * np.pi * 920 * tt) * np.exp(-tt * 34) * 0.45
        + np.sin(2 * np.pi * 1640 * tt) * np.exp(-tt * 45) * 0.28
        + bandpass(rng.standard_normal(m), 900, 4200) * np.exp(-tt * 50) * 0.35
    )
    off = int(hit_t * SR)
    end = min(n, off + m)
    gun[off:end] += (thud + clank)[: end - off] * gain
save("gun_drop", reverb(gun, taps=((0.04, 0.22), (0.08, 0.11))), peak=0.72)

# ---------- 8. DRON DE TENSIÓN (escena 6, hasta el silencio final) ----------
n = int(10.5 * SR)
t = np.arange(n) / SR
drone = (
    np.sin(2 * np.pi * 55 * t)
    + 0.65 * np.sin(2 * np.pi * 56.6 * t)
    + 0.40 * np.sin(2 * np.pi * 82.5 * t)
    + 0.18 * np.sin(2 * np.pi * 110 * t)
)
lfo = 0.78 + 0.22 * np.sin(2 * np.pi * 0.16 * t)
fade = np.minimum(1.0, t / 0.5) * np.minimum(1.0, (n / SR - t) / 1.2)
save("drone", drone * lfo * fade * 0.5, peak=0.5)

# ---------- 9. EXHALACIÓN / SOLLOZO CONTENIDO (suave, sin siseo de radio) ----------
n = int(1.15 * SR)
t = np.arange(n) / SR
noise = rng.standard_normal(n)
# Solo bandas bajas/medias cálidas (220-780 Hz) + leve formante vocal para sonar a aliento real y no a estática
warm = bandpass(noise, 210, 720, slope=2.0) + 0.25 * bandpass(noise, 720, 1250, slope=2.0)
env = np.where(t < 0.28, np.maximum(0.0, np.sin(np.pi * t / 0.56)) ** 1.4, np.exp(-(t - 0.28) * 3.8))
trem = 1.0 + 0.28 * np.sin(2 * np.pi * 5.8 * t) * (t > 0.25)
save("breath_cry", reverb(warm * env * trem, taps=((0.05, 0.20),)), peak=0.45)

print("\nAnclas SFX (desde timeline.json):")
for k in ("knocks", "slam", "jumpscare1", "breath_chase", "click", "jumpscare2", "piano_cut", "drone_start", "cry1", "cry2"):
    print(f"  {k:14s} {anchors[k]:.3f}s")
