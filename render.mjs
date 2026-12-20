/**
 * render.mjs — HTML -> MP4 (frames deterministas via Playwright + ffmpeg)
 *   node render.mjs --preview        -> PNGs de control en preview/
 *   node render.mjs --full           -> out/reel-001-silent.mp4 (30fps, 60s)
 */
import { chromium } from 'playwright';
import { spawn } from 'child_process';
import { readFileSync, writeFileSync, mkdirSync } from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const FPS = 30, W = 1080, H = 1920, FRAMES = FPS * 60;

const mode = process.argv[2] || '--preview';

const timeline = readFileSync(path.join(ROOT, 'timeline.json'), 'utf8');
const tpl = readFileSync(path.join(ROOT, 'template', 'reel.html'), 'utf8');
const html = tpl.replace('__TIMELINE__', timeline);
mkdirSync(path.join(ROOT, '.build'), { recursive: true });
writeFileSync(path.join(ROOT, '.build', 'index.html'), html);

const browser = await chromium.launch({ args: ['--hide-scrollbars', '--force-device-scale-factor=1'] });
const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
const url = 'file:///' + path.join(ROOT, '.build', 'index.html').replace(/\\/g, '/');
await page.goto(url);
await page.evaluate(() => document.fonts.ready);
await page.waitForFunction('window.__READY === true', null, { timeout: 15000 });

if (mode === '--preview') {
  const times = (process.argv[3] ||
    '1.5,4.5,6,8.2,10,13,16.65,17.6,19,24.5,26.5,29,32,35,38.4,41.9,43,44.75,46,48,50,53,56.5,58.5,59.4'
  ).split(',').map(Number);
  const tag = process.argv[4] ? process.argv[4] + '_' : '';
  mkdirSync(path.join(ROOT, 'preview'), { recursive: true });
  for (const t of times) {
    await page.evaluate((tt) => window.__seek(tt), t);
    await page.screenshot({ path: path.join(ROOT, 'preview', `${tag}t${String(t).replace('.', '_')}.png`) });
    console.log('preview t=' + t);
  }
  console.log('PREVIEW OK —', times.length, 'frames');
} else {
  const outPath = path.join(ROOT, 'out', 'reel-001-silent.mp4');
  const ff = spawn('ffmpeg', [
    '-y', '-v', 'error',
    '-f', 'image2pipe', '-framerate', String(FPS), '-i', '-',
    '-c:v', 'libx264', '-preset', 'medium', '-crf', '17',
    '-pix_fmt', 'yuv420p', '-r', String(FPS), '-movflags', '+faststart',
    outPath,
  ], { stdio: ['pipe', 'inherit', 'inherit'] });

  const t0 = Date.now();
  for (let f = 0; f < FRAMES; f++) {
    await page.evaluate((tt) => window.__seek(tt), f / FPS);
    const buf = await page.screenshot({ type: 'jpeg', quality: 92 });
    ff.stdin.write(buf);
    if (f % 300 === 0) {
      const el = (Date.now() - t0) / 1000;
      console.log(`frame ${f}/${FRAMES} — ${el.toFixed(0)}s transcurridas, ETA ${((el / (f + 1)) * (FRAMES - f)).toFixed(0)}s`);
    }
  }
  ff.stdin.end();
  await new Promise((res) => ff.on('close', res));
  console.log(`SILENT VIDEO OK — ${((Date.now() - t0) / 1000).toFixed(0)}s`);
}

await browser.close();
