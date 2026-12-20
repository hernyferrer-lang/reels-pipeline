"""
Orquestador único del pipeline REELS:
  python build.py                  -> tts + sfx + mix + render full MP4 + qa
  python build.py --audio-only     -> tts + sfx + mix
  python build.py --preview        -> tts + sfx + mix + PNGs de control + probe2
  python build.py --workers 6      -> elige workers de Chromium para render.mjs
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def step(label: str, cmd: list[str]) -> None:
    print(f"\n==> {label}")
    t0 = time.perf_counter()
    r = subprocess.run(cmd, cwd=str(ROOT))
    if r.returncode != 0:
        raise SystemExit(f"Falló paso '{label}' (exit {r.returncode})")
    print(f"    [{label}] completado en {time.perf_counter() - t0:.1f}s")


def main() -> None:
    ap = argparse.ArgumentParser(description="Build completo del pipeline REELS")
    ap.add_argument("--audio-only", action="store_true", help="Solo genera TTS, SFX y mezcla final")
    ap.add_argument("--preview", action="store_true", help="Genera audio + frames PNG de control + probes")
    ap.add_argument("--skip-audio", action="store_true", help="Salta TTS/SFX/mix y solo renderiza + QA")
    ap.add_argument("--workers", type=int, default=4, help="Cantidad de páginas Chromium en paralelo")
    args = ap.parse_args()

    t_start = time.perf_counter()
    py = sys.executable

    if not args.skip_audio:
        step("1/5 TTS + alineación palabra-por-palabra", [py, "tts.py"])
        step("2/5 SFX sintéticos", [py, "sfx.py"])
        step("3/5 Mezcla final (ducking + loudnorm 2-pass)", [py, "mix.py"])

    if args.audio_only:
        print(f"\nAudio listo en {time.perf_counter() - t_start:.1f}s")
        return

    if args.preview:
        step("4/5 Preview PNGs", ["node", "render.mjs", "--preview"])
        step("5/5 Probes visuales", ["node", "probe2.mjs"])
    else:
        step("4/5 Render MP4 paralelo + mux audio", ["node", "render.mjs", "--full", f"--workers={args.workers}"])
        step("5/5 QA automatizado", [py, "qa.py"])

    print(f"\nPIPELINE COMPLETO OK en {time.perf_counter() - t_start:.1f}s")


if __name__ == "__main__":
    main()
