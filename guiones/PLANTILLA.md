# PLANTILLA — Desglose de historias para Reels (Paso 0)

Esta plantilla es el **paso 0 de tu flujo**: desglose → aprobación → animar escena por escena.
Nada se programa hasta que el desglose esté aprobado.

## Reglas de la casa (no negociables)

1. **Escenas de 5–8 s** — nunca generar la historia entera de una sola.
2. **Un solo estilo fijo** para todo el reel: mismas variables (`template/style-base.css`),
   misma tipografía (Anton / Oswald / Caveat / SpecialElite), misma paleta, mismo grano/viñeta.
3. **Duraciones exactas** en `scenes.json` (suma exacta de la duración total, p. ej. 60.000 s).
4. **Zona segura TikTok/Reels**: nada crítico en los 250 px superiores ni en los 380 px inferiores;
   subtítulos siempre en `#subs` (top 1465 px).
5. **Máx. 3–4 elementos animados por escena** (imagen + 1 luz/niebla + 1 tipografía + partículas).
6. **Sin librerías externas ni audio externo**: HTML/CSS/JS puro; el audio sale de
   `assets/audio/final_mix.wav` (mezcla local).
7. **Plan A puro**: silueta, tipografía cinética, niebla, grano, parpadeo, flash, shake, SVG.
   Nada de hiperrealismo 3D ni video generativo.

## Estructura del desglose (lo que se aprueba)

```markdown
# <Título> — desglose v1
Duración total: 60.000 s · 30 fps · 1080x1920 · 6 escenas

| #  | Escena              | Ventana        | Dur   | Qué pasa (1 línea)              | Elementos (máx 4)              |
|----|---------------------|----------------|-------|---------------------------------|--------------------------------|
| s1 | Veinte minutos      | 0.00–7.55      | 7.55  | Pasillo en cuarentena, aviso    | img + luz roja + niebla + k1   |
| s2 | El refugio cerrado  | 7.55–15.56     | 8.01  | Golpes, puerta, jumpscare 1     | img + wipe + k2                |
| …  | …                   | …              | …     | …                               | …                              |

Subtítulos: cues de timeline.json (edge-tts WordBoundary)
Anclajes clave: knock=7.72, js1=15.08, js2=44.60, blackout=59.00
```

Campos por escena (al aprobar):

- **id** (`s7`…): identificador estable, nunca se reutiliza.
- **start/end**: ventana global exacta (encadena con la anterior; `build.mjs` valida).
- **beat**: qué ocurre dramáticamente en una línea.
- **voz**: quién habla y con qué voz (Jorge=narrador, Mateo=vecino, Tomas=marcos, Elena=sofía/criatura).
- **elementos**: imagen de base (`assets/img/…`) + hasta 3 capas animadas.
- **ancla**: timestamp del `timeline.json` al que se engancha la tipografía cinética.

## Cómo se anima una vez aprobada

1. Crear `template/scenes/s0N.html` con el contrato:
   - markup: `<div class="scene" id="sN">…</div>`
   - script: `function sN(t) { $('sN').style.opacity = sceneVis(t, START, END, fade); … }`
   - usar solo los helpers del shell: `$ op tr S seg lerp smooth rnd kinetic moveParticles`
   - tiempo **global** `t` (0–60); la escena se oculta sola con `sceneVis`.
2. Agregar la entrada en `scenes.json` (start/end/fade — `node build.mjs` valida el encadenamiento).
3. `node build.mjs` → `node render.mjs --scene s0N` → revisar MP4 del segmento.
4. QA: `node probe2.mjs` + `node render.mjs --preview "t1,t2" tag` y comparar.
5. `node render.mjs --full` + `python qa.py` antes de publicar.

## Checklist de aprobación

- [ ] Suma de ventanas = duración total exacta (frame-exacto: `round(t*30)`)
- [ ] Cada escena 5–8 s y con ≤ 4 elementos animados
- [ ] Tipografía dentro de zona segura, 0 colisiones con subtítulos
- [ ] Jumpscares sin subtítulo (ventanas de `subs()`)
- [ ] Todo activo dentro de su ventana (sin fugas a escenas vecinas)
