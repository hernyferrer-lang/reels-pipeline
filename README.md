# reels-pipeline — pipeline HTML motion graphics → MP4 ($0)

Pipeline **100 % gratuita y apta para monetización** para producir Reels /
TikTok / Shorts verticales (1080×1920 @30fps) a partir de animación HTML:

```
guion (guiones/PLANTILLA.md) → edge-tts (voz) + sfx.py (SFX) + mix.py (mezcla)
      → template/scenes/s0N.html + style-base.css  (una escena = un archivo)
      → build.mjs (valida ventanas y ensambla .build/index.html)
      → render.mjs (Playwright → frames → ffmpeg) → out/scenes/*.mp4 → concat → out/reel-001.mp4
```

- **Sin créditos ni IA de video**: todo es HTML/CSS/SVG + ffmpeg.
- **Determinista**: `window.__seek(t)` permite renderizar frame a frame y
  previsualizar tiempos exactos (`--preview`).
- **Modular por escenas**: cada escena se edita, se renderiza (~25–60 s) y se
  aprueba por separado; el `--full` concatena por partición frame-exacta.
- **QA por probes**: `debug.mjs` / `probe2.mjs` / `qa.py` leen estilos computados
  (verdad de tierra) en vez de "mirar" frames.

## Reels Studio (app local)

```bash
node server.mjs          # abre http://127.0.0.1:4173 (cero dependencias, solo Node)
```

UI local para operar el pipeline sin tocar la terminal:

- **Preview instantáneo** en el navegador (seek + audio sincronizado, sin renderizar).
- **Galería de escenas** con estado de salidas (MP4/clip) y ventana exacta.
- **Export**: MP4 por escena, clip publicable con audio, o reel completo,
  con barra de progreso y log en vivo (también detecta renders lanzados por terminal).
- **Descargas** con un clic (el MP4 final se publica como *Release* de GitHub, no va en Git).
- Atajos: `espacio` play/pausa · `←→` ±1 s · `1`–`9` saltar a escena.

Smoke test de la UI: `node smoke-test.mjs` (headless, verifica sin errores JS).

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
node build.mjs                 # valida scenes.json contra el timeline y ensambla .build/index.html
node render.mjs --preview      # PNGs de control en preview/
node render.mjs --scene s3     # → out/scenes/s3.mp4 (solo esa escena, ~25–60 s)
node render.mjs --clip s3      # → out/clips/s3.mp4  (escena + audio de su ventana, fades)
node render.mjs --full         # → out/reel-001.mp4 (por segmentos + concat + mux audio)
python qa.py                   # verifica duración, silencio 59–60 s, sync voz↔subtítulos y layout
```

## Estructura

| Archivo | Qué es |
|---|---|
| `scenes.json` | Ventanas de escena (start/end/fade) — `build.mjs` valida el encadenamiento |
| `template/style-base.css` | Variables, tipografía, grano, viñeta, subtítulos (estilo fijo) |
| `template/scenes/s0N.html` | Markup + `function sN(t)` de cada escena |
| `template/reel.html` | Shell: capas globales, jumpscares, subtítulos, `__seek` maestro |
| `build.mjs` | Ensambla `.build/index.html` + valida ventanas/frames |
| `render.mjs` | `--preview` / `--scene` / `--clip` / `--full` (Playwright + ffmpeg) |
| `server.mjs` + `app/` | Reels Studio local (preview instantáneo + export) |
| `guiones/PLANTILLA.md` | Paso 0: desglose de escenas para aprobar antes de animar |
| `probe2.mjs` · `qa.py` · `smoke-test.mjs` | QA de subtítulos/layout, del MP4 y de la UI |

## Nueva historia (flujo)

1. Desglose con `guiones/PLANTILLA.md` → aprobación.
2. `tts.py` + `mix.py` → audio y cues.
3. Crear `template/scenes/s0N.html` + entrada en `scenes.json` → `node build.mjs`.
4. `node render.mjs --scene s0N` → revisar → siguiente escena.
5. `node render.mjs --full` + `python qa.py` → publicar.

## Licencias

Todo apto para uso comercial sin atribución: fuentes OFL (Google Fonts),
música Pixabay Content License, edge-tts (MIT), SFX sintetizados con numpy.
Detalle completo en [LICENSES.md](LICENSES.md).
