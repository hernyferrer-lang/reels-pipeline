# reels-pipeline — pipeline HTML motion graphics → MP4 ($0)

Pipeline **100 % gratuita y apta para monetización** para producir Reels /
TikTok / Shorts verticales (1080×1920 @30fps) a partir de animación HTML:

```
guion → Piper TTS (voz) + sfx.py (SFX) + mix.py (mezcla)
      → template/reel.html (animación determinista)
      → render.mjs (Playwright → frames → ffmpeg) → out/reel-001.mp4
```

- **Sin créditos ni IA de video**: todo es HTML/CSS/SVG + ffmpeg.
- **Determinista**: `window.__seek(t)` permite renderizar frame a frame y
  previsualizar tiempos exactos (`--preview`).
- **QA por probes**: `debug.mjs` / `probe2.mjs` leen estilos computados
  (verdad de tierra) en vez de "mirar" frames.

## Demo incluida

**«Papá, ya no tengo miedo»** — corto de terror 60.000 s, 6 escenas,
2 jumpscares, subtítulos ES sincronizados, silencio absoluto 59.0–60.0 s.
Resultado: `out/reel-001.mp4` (H.264 + AAC, 60.000 s exactos).

## Requisitos

- Node 24 + `npm i playwright` (Chromium: `npx playwright install chromium`)
- ffmpeg en PATH
- Python 3.14 + `pip install edge-tts numpy`

## Voces neuronales (`edge-tts`)

`tts.py` usa voces neuronales en español de `edge-tts` ($0, sin API key) con
timestamps reales `WordBoundary` para sincronizar el karaoke palabra por palabra:

- **Narrador**: `es-MX-JorgeNeural` (grave cinematográfico)
- **Vecino**: `es-UY-MateoNeural` (tenso rioplatense)
- **Marcos**: `es-AR-TomasNeural` (español argentino natural)
- **Sofía / Criatura**: `es-AR-ElenaNeural` (infantil + doble capa demoníaca)

## Uso

Pipeline completo en un solo comando (TTS + SFX + mezcla con ducking + render paralelo + QA):

```bash
python build.py                # genera out/reel-001.mp4 (60.000 s con audio) y ejecuta QA
python build.py --preview      # genera audio + PNGs de control + probes visuales
python build.py --workers 6    # ajusta páginas Chromium en paralelo
```

O paso a paso:

```bash
python tts.py                  # guion → timeline.json (cues + palabras + anclas) + voice_mix.wav
python sfx.py                  # SFX sintéticos (numpy)
python mix.py                  # → assets/audio/final_mix.wav (ducking + loudnorm 2-pass, 60.000 s)
node render.mjs --preview      # PNGs de control en preview/
node render.mjs --full         # → out/reel-001.mp4 (render paralelo + mux audio en 1 pasada)
python qa.py                   # verifica duración, silencio 59–60 s, sync voz↔subtítulos y layout
```

## Licencias

Todo apto para uso comercial sin atribución: fuentes OFL (Google Fonts),
música Pixabay Content License, Piper (MIT), SFX sintetizados con numpy.
Detalle completo en [LICENSES.md](LICENSES.md).
