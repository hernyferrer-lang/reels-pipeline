"""
Mezcla final de audio: voz + música + SFX -> final_mix.wav (60.000s exactos)
Reglas: música de terror 0-25.5, piano entra 22.8 y SE CORTE a 49.23
("la música se detiene completamente"), dron tenue hasta 59.0,
59.0-60.0 SILENCIO ABSOLUTO.
"""
import json
import subprocess
from pathlib import Path

ROOT = Path(r"C:\Users\lbapt\reels")
A = ROOT / "assets" / "audio"
MUSIC = A / "music"
SFX = A / "sfx"

tl = {x["id"]: x for x in json.loads((ROOT / "timeline.json").read_text(encoding="utf-8"))}

HORROR = MUSIC / "cand" / "audio_74464e8f01.mp3"   # Horror Soundscape (183.6s)
PIANO = MUSIC / "cand" / "audio_05fe2402ec.mp3"     # Sad Piano (190s)
OUT = A / "final_mix.wav"

# anclas
knock_t = 7.85
slam_t = tl["s2_marcos"]["end"] + 0.05          # 16.35
st1_t = tl["s2_marcos"]["end"] + 0.30           # 16.60 jumpscare #1
breath_t = 17.40
click_t = tl["s4_sofia_rec"]["start"] - 0.35     # 30.65
st2_t = tl["s5_criatura"]["start"] - 2.70        # 44.60 jumpscare #2
piano_in = 22.80
piano_cut = 49.23
drone_t = piano_cut
cry1_t = tl["s6_marcos"]["end"] + 0.05           # tras "¿qué te hicieron?"
cry2_t = tl["s6_sofia"]["end"] + 0.20            # tras "tengo miedo de mí"


def ms(t: int) -> int:
    return int(round(t * 1000))


inputs = [
    str(A / "voice_mix.wav"),      # 0
    str(HORROR),                   # 1
    str(PIANO),                    # 2
    str(SFX / "knocks.wav"),       # 3
    str(SFX / "slam.wav"),         # 4
    str(SFX / "stinger1.wav"),     # 5
    str(SFX / "breath_chase.wav"), # 6
    str(SFX / "click.wav"),        # 7
    str(SFX / "stinger2.wav"),     # 8
    str(SFX / "drone.wav"),        # 9
    str(SFX / "breath_cry.wav"),   # 10
    str(SFX / "breath_cry.wav"),   # 11
]
cmd = ["ffmpeg", "-y", "-v", "error"]
for i in inputs:
    cmd += ["-i", i]

fc = f"""
[1:a]volume=0.42,afade=t=in:st=0:d=1.2,afade=t=out:st=22.5:d=3.0,atrim=end=26,aformat=sample_rates=48000:channel_layouts=mono[h];
[2:a]volume=0.50,afade=t=in:st={piano_in}:d=2.6,afade=t=out:st={piano_cut - 0.3}:d=0.3,atrim=end={piano_cut},aformat=sample_rates=48000:channel_layouts=mono[p];
[3:a]volume=0.9,adelay={ms(knock_t)}|{ms(knock_t)},aformat=sample_rates=48000:channel_layouts=mono[k];
[4:a]volume=0.95,adelay={ms(slam_t)}|{ms(slam_t)},aformat=sample_rates=48000:channel_layouts=mono[sl];
[5:a]volume=0.9,adelay={ms(st1_t)}|{ms(st1_t)},aformat=sample_rates=48000:channel_layouts=mono[s1];
[6:a]volume=0.4,adelay={ms(breath_t)}|{ms(breath_t)},aformat=sample_rates=48000:channel_layouts=mono[br];
[7:a]volume=0.8,adelay={ms(click_t)}|{ms(click_t)},aformat=sample_rates=48000:channel_layouts=mono[ck];
[8:a]volume=1.0,adelay={ms(st2_t)}|{ms(st2_t)},aformat=sample_rates=48000:channel_layouts=mono[s2x];
[9:a]volume=0.34,adelay={ms(drone_t)}|{ms(drone_t)},afade=t=out:st=58.3:d=0.7,atrim=end=59.0,aformat=sample_rates=48000:channel_layouts=mono[dr];
[10:a]volume=0.42,adelay={ms(cry1_t)}|{ms(cry1_t)},aformat=sample_rates=48000:channel_layouts=mono[c1];
[11:a]volume=0.40,adelay={ms(cry2_t)}|{ms(cry2_t)},aformat=sample_rates=48000:channel_layouts=mono[c2];
[0:a]aformat=sample_rates=48000:channel_layouts=mono[v];
[v][h][p][k][sl][s1][br][ck][s2x][dr][c1][c2]amix=inputs=12:normalize=0:dropout_transition=0,
alimiter=limit=0.95:level=false,
loudnorm=I=-14:TP=-1.2:LRA=11,
apad=whole_dur=60,
aformat=sample_rates=48000:channel_layouts=stereo[out]
""".strip().replace("\n", "")

cmd += ["-filter_complex", fc, "-map", "[out]", "-c:a", "pcm_s16le", str(OUT)]
r = subprocess.run(cmd, capture_output=True, text=True)
if r.returncode != 0:
    raise SystemExit(f"ffmpeg falló:\n{r.stderr[-2000:]}")

out = subprocess.run(["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", str(OUT)],
                     capture_output=True, text=True)
d = float(json.loads(out.stdout)["format"]["duration"])
print(f"final_mix.wav OK — {d:.3f}s (meta: 60.000)")
