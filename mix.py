"""
Mezcla final de audio: voz + música (con ducking automático) + SFX -> final_mix.wav (60.000 s exactos).
Reglas:
  - Música de terror en escenas 1–3, piano melancólico entra antes de s3_marcos y SE CORTA tras s5_criatura.
  - Sidechain ducking suave en la música cuando hablan los personajes para máxima inteligibilidad.
  - Normalización 2-pass lineal a -14 LUFS / -1.2 dBTP (preserva dinámica de jumpscares).
  - Silencio digital absoluto (0.0000) de 59.000 s a 60.000 s.
"""
from __future__ import annotations

import json
import re
import subprocess
import wave
from pathlib import Path

import numpy as np

SR = 48000
TOTAL_DUR = 60.0
ROOT = Path(__file__).resolve().parent
A = ROOT / "assets" / "audio"
MUSIC = A / "music"
SFX = A / "sfx"

tl_data = json.loads((ROOT / "timeline.json").read_text(encoding="utf-8"))
an = tl_data["anchors"]

HORROR = MUSIC / "cand" / "audio_74464e8f01.mp3"   # Horror Soundscape (Pixabay)
PIANO = MUSIC / "cand" / "audio_05fe2402ec.mp3"     # Sad Piano (Pixabay)
RAW_MIX = A / "_raw_mix.wav"
OUT = A / "final_mix.wav"

knock_t = float(an["knocks"])
slam_t = float(an["slam"])
st1_t = float(an["jumpscare1"])
breath_t = float(an["breath_chase"])
piano_in = float(an["piano_in"])
click_t = float(an["click"])
st2_t = float(an["jumpscare2"])
piano_cut = float(an["piano_cut"])
drone_t = float(an["drone_start"])
gun_t = 51.68
cry1_t = float(an["cry1"])
cry2_t = float(an["cry2"])
blackout_t = float(an.get("blackout", 59.0))


def ms(t: float) -> int:
    return max(0, int(round(t * 1000.0)))


def run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"ffmpeg falló:\n{r.stderr[-2000:]}")
    return r


def main() -> None:
    inputs = [
        str(A / "voice_mix.wav"),       # 0
        str(HORROR),                    # 1
        str(PIANO),                     # 2
        str(SFX / "knocks.wav"),        # 3
        str(SFX / "slam.wav"),          # 4
        str(SFX / "stinger1.wav"),      # 5
        str(SFX / "breath_chase.wav"),  # 6
        str(SFX / "click.wav"),         # 7
        str(SFX / "stinger2.wav"),      # 8
        str(SFX / "drone.wav"),         # 9
        str(SFX / "breath_cry.wav"),    # 10
        str(SFX / "breath_cry.wav"),    # 11
        str(SFX / "gun_drop.wav"),      # 12
    ]

    cmd = ["ffmpeg", "-y", "-v", "error"]
    for inp in inputs:
        cmd += ["-i", inp]

    horror_out = max(piano_in - 0.5, 20.0)
    # 1. Mezcla base con sidechain ducking sobre el bus de música (h + p)
    fc = f"""
[0:a]aformat=sample_rates={SR}:channel_layouts=mono,asplit=2[v][v_sc];
[1:a]volume=0.40,afade=t=in:st=0:d=1.0,afade=t=out:st={horror_out:.3f}:d=2.8,atrim=end={horror_out + 3.0:.3f},aformat=sample_rates={SR}:channel_layouts=mono[h];
[2:a]volume=0.48,afade=t=in:st={piano_in:.3f}:d=2.4,afade=t=out:st={piano_cut - 0.22:.3f}:d=0.22,atrim=end={piano_cut:.3f},aformat=sample_rates={SR}:channel_layouts=mono[p];
[h][p]amix=inputs=2:normalize=0:dropout_transition=0,apad=whole_dur=60[mus_raw];
[mus_raw][v_sc]sidechaincompress=threshold=0.025:ratio=3.2:attack=25:release=260:makeup=1[mus];
[3:a]volume=0.88,adelay={ms(knock_t)}|{ms(knock_t)},aformat=sample_rates={SR}:channel_layouts=mono[k];
[4:a]volume=0.92,adelay={ms(slam_t)}|{ms(slam_t)},aformat=sample_rates={SR}:channel_layouts=mono[sl];
[5:a]volume=0.88,adelay={ms(st1_t)}|{ms(st1_t)},aformat=sample_rates={SR}:channel_layouts=mono[s1];
[6:a]volume=0.34,adelay={ms(breath_t)}|{ms(breath_t)},aformat=sample_rates={SR}:channel_layouts=mono[br];
[7:a]volume=0.78,adelay={ms(click_t)}|{ms(click_t)},aformat=sample_rates={SR}:channel_layouts=mono[ck];
[8:a]volume=0.96,adelay={ms(st2_t)}|{ms(st2_t)},aformat=sample_rates={SR}:channel_layouts=mono[s2x];
[9:a]volume=0.32,adelay={ms(drone_t)}|{ms(drone_t)},afade=t=out:st={blackout_t - 0.70:.3f}:d=0.65,atrim=end={blackout_t:.3f},aformat=sample_rates={SR}:channel_layouts=mono[dr];
[10:a]volume=0.26,adelay={ms(cry1_t)}|{ms(cry1_t)},aformat=sample_rates={SR}:channel_layouts=mono[c1];
[11:a]volume=0.24,adelay={ms(cry2_t)}|{ms(cry2_t)},aformat=sample_rates={SR}:channel_layouts=mono[c2];
[12:a]volume=0.58,adelay={ms(gun_t)}|{ms(gun_t)},aformat=sample_rates={SR}:channel_layouts=mono[gn];
[v][mus][k][sl][s1][br][ck][s2x][dr][c1][c2][gn]amix=inputs=12:normalize=0:dropout_transition=0,
alimiter=limit=0.95:level=false,
afade=t=out:st={blackout_t - 0.14:.3f}:d=0.14,
atrim=end={blackout_t:.3f},
apad=whole_dur={TOTAL_DUR:.3f},
aformat=sample_rates={SR}:channel_layouts=stereo[out]
""".strip().replace("\n", "")

    cmd += ["-filter_complex", fc, "-map", "[out]", "-c:a", "pcm_s16le", str(RAW_MIX)]
    run(cmd)

    # 2. Loudnorm 2-pass lineal (-14 LUFS, -1.2 dBTP) para cero bombeo y cero desfase
    p1 = subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(RAW_MIX),
            "-af", "loudnorm=I=-14:TP=-1.2:LRA=11:print_format=json",
            "-f", "null", "-",
        ],
        capture_output=True, text=True,
    )
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", p1.stderr, re.S)
    if not m:
        raise SystemExit(f"No se pudo leer loudnorm pass 1:\n{p1.stderr[-1500:]}")
    stats = json.loads(m.group(0))

    ln2 = (
        f"loudnorm=I=-14:TP=-1.2:LRA=11:linear=true:"
        f"measured_I={stats['input_i']}:measured_LRA={stats['input_lra']}:"
        f"measured_TP={stats['input_tp']}:measured_thresh={stats['input_thresh']}:"
        f"offset={stats['target_offset']},"
        f"aformat=sample_rates={SR}:channel_layouts=stereo"
    )
    run(["ffmpeg", "-y", "-v", "error", "-i", str(RAW_MIX), "-af", ln2, "-c:a", "pcm_s16le", str(OUT)])
    RAW_MIX.unlink(missing_ok=True)

    # 3. Garantizar silencio digital absoluto (0.0000) en [blackout_t, 60.000s] y duración exacta 60.000s
    with wave.open(str(OUT), "rb") as wf:
        ch = wf.getnchannels()
        sr = wf.getframerate()
        arr = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).reshape(-1, ch).copy()

    target_frames = int(round(TOTAL_DUR * sr))
    if len(arr) < target_frames:
        arr = np.pad(arr, ((0, target_frames - len(arr)), (0, 0)))
    else:
        arr = arr[:target_frames]

    cut_idx = int(round(blackout_t * sr))
    fade_len = int(round(0.06 * sr))
    if cut_idx > fade_len:
        ramp = np.linspace(1.0, 0.0, fade_len, dtype=np.float32)[:, None]
        arr[cut_idx - fade_len : cut_idx] = (arr[cut_idx - fade_len : cut_idx] * ramp).astype(np.int16)
    arr[cut_idx:] = 0

    with wave.open(str(OUT), "wb") as wf:
        wf.setnchannels(ch)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(arr.tobytes())

    tail_peak = int(np.max(np.abs(arr[cut_idx:])))
    print(f"final_mix.wav OK — {len(arr)/sr:.3f}s (meta: 60.000) | LUFS in={stats['input_i']} | silencio 59-60s peak={tail_peak}")


if __name__ == "__main__":
    main()
