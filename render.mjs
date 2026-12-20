/**
 * render.mjs — HTML -> MP4 por escenas (Playwright + ffmpeg), determinista y en paralelo.
 * Uso:
 *   node render.mjs --preview [tiempos] [tag]        -> PNGs de control en preview/
 *   node render.mjs --scene <id> [--workers=N]       -> out/scenes/<id>.mp4 (solo video)
 *   node render.mjs --clip <id>  [--workers=N]       -> out/clips/<id>.mp4 (video + audio de su ventana, fades)
 *   node render.mjs --full [--workers=N] [--silent]  -> segmenta por escena, concat y mux -> out/reel-001.mp4
 */
import { chromium } from 'playwright';
import { spawn } from 'child_process';
import { readFileSync, writeFileSync, mkdirSync, existsSync, rmSync } from 'fs';
import os from 'os';
import path from 'path';
import { fileURLToPath } from 'url';
import { buildIndex, sceneFrames } from './build.mjs';

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const W = 1080;
const H = 1920;

const args = process.argv.slice(2);
const mode = args.includes('--full') ? '--full'
  : args.includes('--scene') ? '--scene'
  : args.includes('--clip') ? '--clip'
  : '--preview';
const valueOf = (flag) => { const i = args.indexOf(flag); return i >= 0 && i + 1 < args.length ? args[i + 1] : null; };
const silentOnly = args.includes('--silent');
const workersArg = args.find((a) => a.startsWith('--workers='));
const WORKERS = Math.max(
  1,
  Math.min(8, workersArg ? Number(workersArg.split('=')[1]) : Math.min(4, Math.max(2, Math.floor(os.cpus().length / 2))))
);

const { tl, scenesCfg, fps: FPS, duration: DUR } = buildIndex();
const FRAMES = Math.round(FPS * DUR);
const SEGS = sceneFrames(scenesCfg, FPS);

// Chequeo de partición frame-exacta: cubre [0, FRAMES) sin solapes ni huecos
for (let i = 0; i < SEGS.length; i++) {
  if (SEGS[i].f0 !== (i === 0 ? 0 : SEGS[i - 1].f1)) {
    throw new Error(`Partición inconsistente en ${SEGS[i].id}: f0=${SEGS[i].f0}, anterior f1=${i ? SEGS[i - 1].f1 : 0}`);
  }
}
if (SEGS[SEGS.length - 1].f1 !== FRAMES) {
  throw new Error(`Partición termina en ${SEGS[SEGS.length - 1].f1}, se esperaban ${FRAMES} frames`);
}

const builtHtml = path.join(ROOT, '.build', 'index.html');
const url = 'file:///' + builtHtml.replace(/\\/g, '/');
const browser = await chromium.launch({
  args: ['--hide-scrollbars', '--force-device-scale-factor=1', '--disable-dev-shm-usage'],
});

async function openReadyPage() {
  const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  await page.goto(url);
  await page.evaluate(() => document.fonts.ready);
  await page.waitForFunction('window.__READY === true', null, { timeout: 15000 });
  return page;
}

async function writeWithBackpressure(stream, chunk) {
  if (!stream.write(chunk)) {
    await new Promise((res) => stream.once('drain', res));
  }
}

function runFfmpeg(ffArgs) {
  const ff = spawn('ffmpeg', ffArgs, { stdio: ['pipe', 'inherit', 'inherit'] });
  const done = new Promise((resolve, reject) => {
    ff.on('error', reject);
    ff.on('close', (code) => (code === 0 ? resolve() : reject(new Error(`ffmpeg exited with code ${code}`))));
  });
  return { ff, done };
}

let _pool = null;
async function getPages() {
  if (!_pool) _pool = await Promise.all(Array.from({ length: WORKERS }, () => openReadyPage()));
  return _pool;
}

/** Renderiza los frames [f0, f1) con el pool de workers y los codifica a outPath (solo video). */
async function renderSegment(f0, f1, outPath, label) {
  const { ff, done } = runFfmpeg([
    '-y', '-v', 'error',
    '-f', 'image2pipe', '-vcodec', 'mjpeg', '-framerate', String(FPS), '-i', '-',
    '-c:v', 'libx264', '-preset', 'medium', '-crf', '17',
    '-pix_fmt', 'yuv420p', '-r', String(FPS),
    '-movflags', '+faststart', outPath,
  ]);

  const count = f1 - f0;
  const pages = await getPages();
  const t0 = Date.now();
  for (let base = f0; base < f1; base += WORKERS) {
    const n = Math.min(WORKERS, f1 - base);
    const bufs = await Promise.all(
      Array.from({ length: n }, async (_, wi) => {
        const f = base + wi;
        const page = pages[wi];
        await page.evaluate((tt) => window.__seek(tt), f / FPS);
        return page.screenshot({ type: 'jpeg', quality: 92 });
      })
    );
    for (const buf of bufs) {
      await writeWithBackpressure(ff.stdin, buf);
    }
    const doneFrames = base + n - f0;
    if (doneFrames === count || doneFrames % 300 < WORKERS) {
      const el = (Date.now() - t0) / 1000;
      const fpsEff = doneFrames / Math.max(0.01, el);
      const eta = (count - doneFrames) / Math.max(0.1, fpsEff);
      console.log(`  [${label}] frame ${doneFrames}/${count} — ${el.toFixed(1)}s (${fpsEff.toFixed(1)} fps), ETA ${eta.toFixed(0)}s`);
    }
  }
  ff.stdin.end();
  await done;
  console.log(`  [${label}] OK — ${((Date.now() - t0) / 1000).toFixed(1)}s -> ${path.relative(ROOT, outPath)}`);
}

if (mode === '--preview') {
  const posArgs = args.filter((a) => !a.startsWith('--'));
  const times = (
    posArgs[0] ||
    '1.2,4.2,6.6,9.0,12.2,16.65,18.5,24.8,31.3,38.3,41.9,44.75,48.2,53.2,56.7,59.4'
  )
    .split(',')
    .map(Number);
  const tag = posArgs[1] ? posArgs[1] + '_' : '';
  mkdirSync(path.join(ROOT, 'preview'), { recursive: true });

  const page = await openReadyPage();
  for (const t of times) {
    await page.evaluate((tt) => window.__seek(tt), t);
    await page.screenshot({ path: path.join(ROOT, 'preview', `${tag}t${String(t).replace('.', '_')}.png`) });
    console.log('preview t=' + t);
  }
  console.log('PREVIEW OK —', times.length, 'frames');
} else if (mode === '--scene' || mode === '--clip') {
  const id = valueOf(mode);
  const seg = SEGS.find((s) => s.id === id);
  if (!seg) throw new Error(`Escena "${id}" no existe. Disponibles: ${SEGS.map((s) => s.id).join(', ')}`);
  mkdirSync(path.join(ROOT, 'out', 'scenes'), { recursive: true });
  mkdirSync(path.join(ROOT, 'out', 'clips'), { recursive: true });

  const segPath = path.join(ROOT, 'out', 'scenes', `${id}.mp4`);
  console.log(`Renderizando ${id} "${seg.title}" — frames [${seg.f0}, ${seg.f1}) (${seg.f1 - seg.f0}) con ${WORKERS} workers...`);
  await renderSegment(seg.f0, seg.f1, segPath, id);

  if (mode === '--scene') {
    console.log(`SCENE OK -> ${path.relative(ROOT, segPath)}`);
  } else {
    // Clip publicable: video + audio de la ventana, fade-in del audio y fade-out al final
    const audioPath = path.join(ROOT, 'assets', 'audio', 'final_mix.wav');
    if (!existsSync(audioPath)) throw new Error('Falta assets/audio/final_mix.wav para el clip');
    const len = (seg.f1 - seg.f0) / FPS;
    const fadeOutSt = Math.max(0, len - 0.25);
    const clipPath = path.join(ROOT, 'out', 'clips', `${id}.mp4`);
    const { done } = runFfmpeg([
      '-y', '-v', 'error',
      '-ss', seg.t0.toFixed(4), '-t', len.toFixed(4), '-i', audioPath,
      '-i', segPath,
      '-map', '1:v', '-map', '0:a',
      '-vf', `fade=t=out:st=${fadeOutSt.toFixed(3)}:d=0.25`,
      '-af', 'afade=t=in:d=0.12,afade=t=out:st=' + fadeOutSt.toFixed(3) + ':d=0.25',
      '-c:v', 'libx264', '-preset', 'medium', '-crf', '17', '-pix_fmt', 'yuv420p', '-r', String(FPS),
      '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart',
      clipPath,
    ]);
    await done;
    console.log(`CLIP OK -> ${path.relative(ROOT, clipPath)} (${len.toFixed(2)}s)`);
  }
} else {
  // --full: render por escenas + concat frame-exacto + mux de audio
  mkdirSync(path.join(ROOT, 'out', 'scenes'), { recursive: true });
  const audioPath = path.join(ROOT, 'assets', 'audio', 'final_mix.wav');
  const hasAudio = !silentOnly && existsSync(audioPath);
  const outPath = path.join(ROOT, 'out', hasAudio ? 'reel-001.mp4' : 'reel-001-silent.mp4');

  console.log(`Renderizando ${FRAMES} frames (${DUR}s @ ${FPS}fps) en ${SEGS.length} segmentos con ${WORKERS} workers...`);
  const t0 = Date.now();
  for (const seg of SEGS) {
    const segPath = path.join(ROOT, 'out', 'scenes', `${seg.id}.mp4`);
    await renderSegment(seg.f0, seg.f1, segPath, seg.id);
  }
  console.log(`Segmentos listos en ${((Date.now() - t0) / 1000).toFixed(1)}s — concatenando...`);

  const listPath = path.join(ROOT, '.build', 'concat.txt');
  writeFileSync(listPath, SEGS.map((s) => `file '${path.join(ROOT, 'out', 'scenes', s.id + '.mp4').replace(/\\/g, '/')}'`).join('\n'));

  const ffArgs = ['-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', listPath];
  if (hasAudio) ffArgs.push('-i', audioPath, '-map', '0:v', '-map', '1:a');
  ffArgs.push('-c:v', 'copy');
  if (hasAudio) ffArgs.push('-c:a', 'aac', '-b:a', '192k', '-t', String(DUR));
  ffArgs.push('-movflags', '+faststart', outPath);
  const { done } = runFfmpeg(ffArgs);
  await done;
  console.log(`${hasAudio ? 'FINAL VIDEO' : 'SILENT VIDEO'} OK — ${((Date.now() - t0) / 1000).toFixed(1)}s -> ${path.relative(ROOT, outPath)}`);
}

await browser.close();
