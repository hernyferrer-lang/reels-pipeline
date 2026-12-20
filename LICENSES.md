# Licencias y créditos — reels pipeline + «Papá, ya no tengo miedo»

Todos los recursos de este proyecto son **gratuitos y aptos para monetización**
(uso comercial sin regalías). Última revisión: 2026-12-20.

## Fuentes (Google Fonts — SIL Open Font License 1.1)

| Fuente | Uso | Licencia |
|---|---|---|
| Anton | Títulos / tipografía cinética | OFL 1.1 |
| Oswald | Subtítulos y textos de interfaz | OFL 1.1 |
| Caveat | Texto manuscrito (líneas de Sofía) | OFL 1.1 |
| Special Elite | Texto final (efecto máquina de escribir) | OFL 1.1 |

Descargadas de Google Fonts. Los archivos `.ttf` están en `assets/fonts/`.
La OFL permite uso comercial, incrustación y redistribución.

## Música (Pixabay Content License)

| Pista | Uso | Licencia |
|---|---|---|
| `audio_74464e8f01.mp3` — Horror Soundscape (183.6 s) | Cama de terror (escenas 1–5) | Pixabay Content License (uso comercial, sin atribución) |
| `audio_05fe2402ec.mp3` — Sad Piano (190 s) | Piano melancólico (escena 6) | Pixabay Content License (uso comercial, sin atribución) |

Descargadas de pixabay.com/music. La Pixabay Content License permite usar el
contenido en proyectos comerciales y no comerciales, sin atribución, sin
exportarlo a servicios musicales (Spotify, Apple Music…).

> ⚠️ Los 7 archivos de candidatos no usados están en `assets/audio/music/cand/`
> y **no** forman parte del render final; pueden eliminarse.

## Voz (Microsoft Edge Neural TTS — `edge-tts`)

| Personaje | Voz neural | Uso |
|---|---|---|
| Narrador | `es-MX-JorgeNeural` | Narración cinematográfica |
| Vecino | `es-UY-MateoNeural` | Diálogo tenso rioplatense |
| Marcos | `es-AR-TomasNeural` | Protagonista (español argentino) |
| Sofía / Criatura | `es-AR-ElenaNeural` | Voz infantil + doble capa demoníaca |

## Ilustraciones

9 ilustraciones verticales 9:16 (1080×1920) en estilo novela gráfica dark noir (`assets/img/*.jpg`), generadas a medida para este cortometraje y animadas en 2.5D con HTML/CSS/SVG.

## SFX

Todos los efectos de sonido (stingers, golpes, respiración, click, dron) fueron
**generados sintéticamente con numpy** (`sfx.py`) — sin material de terceros,
derechos totales del proyecto.

## Código

- Pipeline HTML → MP4 (Playwright + ffmpeg):MIT (este repositorio).
- Historia/guion original: del autor del proyecto.
- Render frames 1080×1920 @30fps, H.264 + AAC, 60.000 s exactos.

## Checklist de monetización

- [x] Música con licencia de uso comercial (Pixabay)
- [x] Fuentes OFL (Google Fonts)
- [x] Voz TTS sin restricciones de derechos de voz
- [x] SFX sintetizados (0 recursos de terceros)
- [x] Sin música de librería de Instagram/TikTok exportada al MP4
- [x] Sin assets con copyright (imágenes, clips, marcas)
