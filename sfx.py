"""
SFX sintetizados desde cero (numpy) para «Papá, ya no tengo miedo».
Cero dependencias de terceros: todo generado matemáticamente.
Salida: assets/audio/sfx/*.wav (48kHz mono 16-bit)
"""
import json
import wave
from pathlib import Path

import numpy as np

SR = 48000
ROOT = Path(r"C:\Users\lbapt\reels")
SFX = ROOT / "assets" / "audio" / "sfx"
SFX.mkdir(parents=True, exist_ok=True)

tl = {item["id"]: item for item in json.loads((ROOT / "timeline.json").read_text(encoding="utf-8"))}
rng = np.random.default_rng(19)


def save(name: str, sig: np.ndarray, peak: float = 0.9):
    sig = np.asarray(sig, dtype=np.float64)
    m = np.max(np.abs(sig)) or 1.0
    sig = sig / m * peak
    data = (sig * 32767).astype(np.int16)
    with wave.open(str(SFX / f"{name}.wav"), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(data.tobytes())
    print(f"{name}.wav {len(sig)/SR:.2f}s")


def bandpass(x, lo, hi):
    X = np.fft.rfft(x)
    fr = np.fft.rfftfreq(len(x), 1 / SR)
    X[(fr < lo) | (fr > hi)] = 0
    return np.fft.irfft(X, len(x))


def reverb(sig, taps=((0.057, 0.34), (0.093, 0.21), (0.147, 0.12))):
    out = sig.copy()
    for d, g in taps:
        di = int(d * SR)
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
sig = 0.85 * sweep * np.exp(-t * 2.4) + 0.6 * noise * np.exp(-t * 9) + 1.0 * sub * np.exp(-t * 2.6)
sig = np.tanh(sig * 1.7)
save("stinger1", reverb(sig))

# ---------- 2. STINGER/CHILLIDO JUMPSCARE #2 (más grande) ----------
n = int(2.4 * SR)
t = np.arange(n) / SR
noise = rng.standard_normal(n)
# chillido: barrido hacia arriba con vibrato
fsc = np.concatenate([
    np.linspace(850, 2400, int(0.45 * SR)),
    np.linspace(2400, 1100, n - int(0.45 * SR)),
])
vib = 1 + 0.14 * np.sin(2 * np.pi * 7.5 * t[:n])
screech = np.sin(2 * np.pi * np.cumsum(fsc * vib) / SR)
screech = np.tanh(screech * 2.2)  # distorsión áspera
f2 = np.exp(np.linspace(np.log(3000), np.log(60), n))
sweep = np.sin(2 * np.pi * np.cumsum(f2) / SR)
sub = np.sin(2 * np.pi * 48 * t)
sig = (0.9 * screech * np.exp(-t * 1.6)
       + 0.7 * sweep * np.exp(-t * 2.0)
       + 0.5 * noise * np.exp(-t * 6)
       + 1.0 * sub * np.exp(-t * 1.8))
sig = np.tanh(sig * 1.9)
save("stinger2", reverb(sig, taps=((0.061, 0.4), (0.101, 0.26), (0.163, 0.15))))

# ---------- 3. GOLPES EN LA PUERTA (3 golpes) ----------
knock_len = int(1.15 * SR)
knocks = np.zeros(knock_len)
for i, at in enumerate((0.0, 0.26, 0.52)):
    n = int(0.22 * SR)
    t = np.arange(n) / SR
    thud = np.sin(2 * np.pi * (95 - 30 * t) * t) * np.exp(-t * 22)
    click = rng.standard_normal(n) * np.exp(-t * 55)
    click = bandpass(click, 500, 3500)
    k = 0.9 * thud + 0.45 * click
    off = int(at * SR)
    knocks[off:off + n] += k * (1.0 - 0.15 * i)
save("knocks", knocks)

# ---------- 4. PORTAZO ----------
n = int(0.9 * SR)
t = np.arange(n) / SR
noise = rng.standard_normal(n)
slam = (0.9 * noise * np.exp(-t * 8)
        + 1.0 * np.sin(2 * np.pi * 68 * t) * np.exp(-t * 4.5)
        + 0.5 * np.sin(2 * np.pi * 160 * t) * np.exp(-t * 9)
        + 0.3 * bandpass(noise, 2000, 7000) * np.exp(-t * 18))
save("slam", np.tanh(slam * 1.4))

# ---------- 5. RESPIRACIÓN AGITADA (persecución) ----------
n = int(4.4 * SR)
noise = rng.standard_normal(n)
bp = bandpass(noise, 380, 2600)
t = np.arange(n) / SR
period, inh, exh = 0.9, 0.34, 0.46
env = np.zeros(n)
phase = 0.0
while phase < period * 5:
    i0, i1 = int(phase * SR), int((phase + inh) * SR)
    env[i0:i1] = np.linspace(0, 1, i1 - i0) ** 0.6
    j0, j1 = int((phase + inh) * SR), int((phase + inh + exh) * SR)
    env[j0:j1] = np.linspace(1, 0, j1 - j0) ** 1.4
    phase += period
breath = bp * env * (0.7 + 0.3 * np.sin(2 * np.pi * 1.1 * t))
save("breath_chase", breath)

# ---------- 6. CLIC DEL GRABADOR ----------
n = int(0.22 * SR)
t = np.arange(n) / SR
click = bandpass(rng.standard_normal(n), 1200, 6000) * np.exp(-t * 45)
beep = np.sin(2 * np.pi * 1750 * t) * np.exp(-t * 14) * 0.35
save("click", click + beep)

# ---------- 7. DRON DE TENSIÓN (escena 6, hasta el silencio final) ----------
n = int(10.2 * SR)
t = np.arange(n) / SR
drone = (np.sin(2 * np.pi * 55 * t)
         + 0.7 * np.sin(2 * np.pi * 56.8 * t)
         + 0.45 * np.sin(2 * np.pi * 82.5 * t)
         + 0.2 * np.sin(2 * np.pi * 110 * t))
lfo = 0.75 + 0.25 * np.sin(2 * np.pi * 0.16 * t)
fade = np.minimum(1, t / 0.6) * np.minimum(1, (n / SR - t) / 1.4)
save("drone", drone * lfo * fade * 0.5, peak=0.5)

# ---------- 8. RESPIRACIÓN QUEBRADA (llanto, escena 6) ----------
n = int(1.4 * SR)
t = np.arange(n) / SR
bp = bandpass(rng.standard_normal(n), 420, 2400)
env = np.where(t < 0.35, (t / 0.35) ** 0.7, np.exp(-(t - 0.35) * 3.2))
trem = 1 + 0.45 * np.sin(2 * np.pi * 6.5 * t) * (t > 0.35)
save("breath_cry", bp * env * trem)

print("\nAnclas SFX (segundos):")
print(f"  knocks       7.85   (antes de padre {tl['s2_padre']['start']})")
print(f"  slam         {tl['s2_marcos']['end'] + 0.05:.2f}")
print(f"  stinger1     {tl['s2_marcos']['end'] + 0.30:.2f}  -> jumpscare #1")
print(f"  breath_chase 17.40")
print(f"  click        {tl['s4_sofia_rec']['start'] - 0.35:.2f}")
print(f"  stinger2     {tl['s5_criatura']['start'] - 2.70:.2f}  -> jumpscare #2")
print(f"  drone        {tl['s5_criatura']['end'] + 0.40:.2f} -> 59.0 (silencio total)")
