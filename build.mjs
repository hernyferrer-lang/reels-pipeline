/**
 * build.mjs — compone .build/index.html a partir de:
 *   template/reel.html (shell) + template/style-base.css + template/scenes/*.html
 *   + timeline.json + scenes.json (ventanas validadas contra los anchors)
 *
 * Uso:  node build.mjs        -> valida y escribe .build/index.html
 * API:  import { buildIndex } from './build.mjs'
 */
import { readFileSync, writeFileSync, mkdirSync, readdirSync } from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const ROOT = path.dirname(fileURLToPath(import.meta.url));

/** Ventanas que el shell calcula a partir de los anchors (¡mantener en sync con reel.html!). */
export function expectedWindows(tl) {
  const an = tl.anchors || {};
  return {
    s1_end: Math.min(7.55, (an.knocks ?? 7.72) - 0.16),
    s2_end: (an.jumpscare1 ?? 15.08) + 0.48,
    s3_end: 27.65,
    s4_end: 40.3,
    s5_end: 51.0,
    s6_end: tl.duration || 60,
  };
}

function validate(scenesCfg, tl) {
  const errs = [];
  const exp = expectedWindows(tl);
  const list = scenesCfg.scenes;
  if (list.length === 0) errs.push('scenes.json sin escenas');

  let prevEnd = 0;
  for (let i = 0; i < list.length; i++) {
    const sc = list[i];
    if (Math.abs(sc.start - prevEnd) > 1e-9) {
      errs.push(`${sc.id}: start=${sc.start} no encadena con el fin de la anterior (${prevEnd})`);
    }
    const key = `${sc.id}_end`;
    if (key in exp && Math.abs(sc.end - exp[key]) > 1e-9) {
      errs.push(`${sc.id}: end=${sc.end} != valor del timeline ${exp[key]} — actualiza scenes.json o el timeline`);
    }
    if (!(sc.fade > 0)) errs.push(`${sc.id}: fade inválido (${sc.fade})`);
    prevEnd = sc.end;
  }
  const dur = tl.duration || 60;
  if (Math.abs(prevEnd - dur) > 1e-9) errs.push(`última escena termina en ${prevEnd}, timeline dura ${dur}`);

  if (errs.length) {
    throw new Error('scenes.json inválido:\n  - ' + errs.join('\n  - '));
  }
}

/** Particiones de render: p_i = start_i - fade_i (p_0 = 0, p_n = duración). */
export function partitions(scenesCfg) {
  const list = scenesCfg.scenes;
  const pts = list.map((sc, i) => (i === 0 ? 0 : sc.start - sc.fade));
  pts.push(list[list.length - 1].end);
  return pts;
}

/** Rango de frames [f0, f1) por escena (frame-exacto). */
export function sceneFrames(scenesCfg, fps) {
  const pts = partitions(scenesCfg);
  return scenesCfg.scenes.map((sc, i) => ({
    id: sc.id,
    title: sc.title,
    f0: Math.round(pts[i] * fps),
    f1: Math.round(pts[i + 1] * fps),
    t0: pts[i],
    t1: pts[i + 1],
  }));
}

export function buildIndex() {
  const timelineStr = readFileSync(path.join(ROOT, 'timeline.json'), 'utf8');
  const tl = JSON.parse(timelineStr);
  const scenesCfg = JSON.parse(readFileSync(path.join(ROOT, 'scenes.json'), 'utf8'));
  validate(scenesCfg, tl);

  // Fragmentos de escena (orden de scenes.json)
  let markup = '';
  let scripts = '';
  let calls = '';
  const scenesDir = path.join(ROOT, 'template', 'scenes');
  const available = new Set(readdirSync(scenesDir));
  for (const sc of scenesCfg.scenes) {
    const file = `${sc.id.replace(/^s/, 's0')}.html`;
    const name = available.has(file) ? file : `${sc.id}.html`;
    if (!available.has(name)) throw new Error(`Falta template/scenes/${file} para la escena ${sc.id}`);
    const frag = readFileSync(path.join(scenesDir, name), 'utf8');
    const blocks = [...frag.matchAll(/<script>([\s\S]*?)<\/script>/g)];
    if (blocks.length !== 1) throw new Error(`${name}: se esperaba exactamente 1 bloque <script>, hay ${blocks.length}`);
    scripts += blocks[0][1].trim() + '\n';
    markup += frag.replace(/<script>[\s\S]*?<\/script>/g, '').trim() + '\n';
    calls += `  ${sc.id}(t);\n`;
  }

  const shell = readFileSync(path.join(ROOT, 'template', 'reel.html'), 'utf8');
  const css = readFileSync(path.join(ROOT, 'template', 'style-base.css'), 'utf8');

  const html = shell
    .replace('__STYLE__', () => css)
    .replace('__TIMELINE__', () => timelineStr)
    .replace('__SCENE_MARKUP__', () => markup)
    .replace('__SCENE_SCRIPTS__', () => scripts)
    .replace('__SCENE_CALLS__', () => calls);

  const leftover = html.match(/__[A-Z_]+__/g);
  if (leftover) throw new Error('Placeholders sin reemplazar: ' + [...new Set(leftover)].join(', '));

  mkdirSync(path.join(ROOT, '.build'), { recursive: true });
  writeFileSync(path.join(ROOT, '.build', 'index.html'), html);
  return { tl, scenesCfg, fps: tl.fps || 30, duration: tl.duration || 60 };
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const { scenesCfg, fps } = buildIndex();
  const fr = sceneFrames(scenesCfg, fps);
  console.log('BUILD OK — .build/index.html');
  for (const s of fr) {
    console.log(`  ${s.id} "${s.title}" frames [${s.f0}, ${s.f1}) (${s.f1 - s.f0}) t=[${s.t0.toFixed(3)}, ${s.t1.toFixed(3)})`);
  }
  const total = fr[fr.length - 1].f1;
  console.log(`  total ${total} frames`);
}
