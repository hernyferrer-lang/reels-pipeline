/**
 * render.mjs — HTML -> MP4 (frames deterministas en paralelo via Playwright + ffmpeg)
 * Uso:
 *   node render.mjs --preview [tiempos] [tag]   -> PNGs de control en preview/
 *   node render.mjs --full [--workers=4]        -> out/reel-001.mp4 (30fps, 60s + audio final_mix.wav)
 *   node render.mjs --full --silent             -> out/reel-001-silent.mp4 (sin audio)
 */
import { chromium } from 'playwright';
import { spawn } from 'child_process';
import { readFileSync, writeFileSync, mkdirSync, existsSync } from 'fs';
import os from 'os';
import path from 'path';
import { fileURLToPath } from 'url';

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const W = 1080;
const H = 1920;

const args = process.argv.slice(2);
const mode = args.includes('--full') ? '--full' : '--preview';
const silentOnly = args.includes('--silent');
const workersArg = args.find((a) => a.startsWith('--workers='));
const WORKERS = Math.max(
  1,
  Math.min(8, workersArg ? Number(workersArg.split('=')[1]) : Math.min(4, Math.max(2, Math.floor(os.cpus().length / 2))))
);

const timelineStr = readFileSync(path.join(ROOT, 'timeline.json'), 'utf8');
const timelineObj = JSON.parse(timelineStr);
const FPS = timelineObj.fps || 30;
const DUR = timelineObj.duration || 60;
const FRAMES = Math.round(FPS * DUR);

const tpl = readFileSync(path.join(ROOT, 'template', 'reel.html'), 'utf8');
const html = tpl.replace('__TIMELINE__', timelineStr);
mkdirSync(path.join(ROOT, '.build'), { recursive: true });
const builtHtml = path.join(ROOT, '.build', 'index.html');
writeFileSync(builtHtml, html);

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
} else {
  mkdirSync(path.join(ROOT, 'out'), { recursive: true });
  const audioPath = path.join(ROOT, 'assets', 'audio', 'final_mix.wav');
  const hasAudio = !silentOnly && existsSync(audioPath);
  const outPath = path.join(ROOT, 'out', hasAudio ? 'reel-001.mp4' : 'reel-001-silent.mp4');

  const ffArgs = [
    '-y', '-v', 'error',
    '-f', 'image2pipe', '-vcodec', 'mjpeg', '-framerate', String(FPS), '-i', '-',
  ];
  if (hasAudio) {
    ffArgs.push('-i', audioPath, '-map', '0:v', '-map', '1:a');
  }
  ffArgs.push(
    '-c:v', 'libx264', '-preset', 'medium', '-crf', '17',
    '-pix_fmt', 'yuv420p', '-r', String(FPS),
  );
  if (hasAudio) {
    ffArgs.push('-c:a', 'aac', '-b:a', '192k', '-t', String(DUR));
  }
  ffArgs.push('-movflags', '+faststart', outPath);

  const ff = spawn('ffmpeg', ffArgs, { stdio: ['pipe', 'inherit', 'inherit'] });
  const ffDone = new Promise((resolve, reject) => {
    ff.on('error', reject);
    ff.on('close', (code) => (code === 0 ? resolve() : reject(new Error(`ffmpeg exited with code ${code}`))));
  });

  console.log(`Renderizando ${FRAMES} frames (${DUR}s @ ${FPS}fps) con ${WORKERS} workers -> ${path.basename(outPath)}...`);
  const pages = await Promise.all(Array.from({ length: WORKERS }, () => openReadyPage()));

  const t0 = Date.now();
  for (let base = 0; base < FRAMES; base += WORKERS) {
    const count = Math.min(WORKERS, FRAMES - base);
    const bufs = await Promise.all(
      Array.from({ length: count }, async (_, wi) => {
        const f = base + wi;
        const page = pages[wi];
        await page.evaluate((tt) => window.__seek(tt), f / FPS);
        return page.screenshot({ type: 'jpeg', quality: 92 });
      })
    );
    for (const buf of bufs) {
      await writeWithBackpressure(ff.stdin, buf);
    }
    const done = base + count;
    if (done === FRAMES || done % 300 < WORKERS) {
      const el = (Date.now() - t0) / 1000;
      const fpsEff = done / Math.max(0.01, el);
      const eta = (FRAMES - done) / Math.max(0.1, fpsEff);
      console.log(`frame ${done}/${FRAMES} — ${el.toFixed(1)}s (${fpsEff.toFixed(1)} fps), ETA ${eta.toFixed(0)}s`);
    }
  }

  ff.stdin.end();
  await ffDone;
  console.log(`${hasAudio ? 'FINAL VIDEO' : 'SILENT VIDEO'} OK — ${((Date.now() - t0) / 1000).toFixed(1)}s -> ${outPath}`);
}

await browser.close();
