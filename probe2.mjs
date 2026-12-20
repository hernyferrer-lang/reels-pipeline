import { chromium } from 'playwright';
import { readFileSync, writeFileSync, mkdirSync } from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const timelineStr = readFileSync(path.join(ROOT, 'timeline.json'), 'utf8');
const tl = JSON.parse(timelineStr);
const tpl = readFileSync(path.join(ROOT, 'template', 'reel.html'), 'utf8');
mkdirSync(path.join(ROOT, '.build'), { recursive: true });
writeFileSync(path.join(ROOT, '.build', 'index.html'), tpl.replace('__TIMELINE__', timelineStr));

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1080, height: 1920 } });
await page.goto('file:///' + path.join(ROOT, '.build', 'index.html').replace(/\\/g, '/'));
await page.evaluate(() => document.fonts.ready);
await page.waitForFunction('window.__READY === true');

const failures = [];

for (const cue of tl.cues) {
  const t = Number(((cue.start + cue.end) / 2).toFixed(3));
  const res = await page.evaluate((tt) => {
    window.__seek(tt);
    const sub = document.getElementById('sub0');
    const subCs = getComputedStyle(sub);
    const subRect = sub.getBoundingClientRect();
    const activeWords = [...sub.querySelectorAll('.w.active')].map((el) => el.textContent);

    // Verificar colisiones con cualquier texto cinético visible (.k)
    const collisions = [];
    for (const k of document.querySelectorAll('.k')) {
      const kOp = parseFloat(getComputedStyle(k).opacity);
      if (kOp > 0.05) {
        const r = k.getBoundingClientRect();
        const overlapY = Math.min(subRect.bottom, r.bottom) - Math.max(subRect.top, r.top);
        const overlapX = Math.min(subRect.right, r.right) - Math.max(subRect.left, r.left);
        if (overlapY > 4 && overlapX > 4) {
          collisions.push({ id: k.id, overlapY: Math.round(overlapY) });
        }
      }
    }
    return {
      op: parseFloat(subCs.opacity),
      text: sub.textContent.trim(),
      activeWords,
      left: Math.round(subRect.left),
      right: Math.round(subRect.right),
      top: Math.round(subRect.top),
      bottom: Math.round(subRect.bottom),
      centerX: Math.round((subRect.left + subRect.right) / 2),
      collisions,
    };
  }, t);

  const expectedClean = cue.text.replace(/\s+/g, '');
  const actualClean = res.text.replace(/\s+/g, '');
  if (res.op < 0.85) failures.push(`t=${t} (${cue.id}): subtítulo invisible op=${res.op}`);
  if (actualClean !== expectedClean) failures.push(`t=${t} (${cue.id}): texto "${res.text}" != "${cue.text}"`);
  if (res.activeWords.length === 0) failures.push(`t=${t} (${cue.id}): ninguna palabra resaltada (.active)`);
  if (Math.abs(res.centerX - 540) > 6) failures.push(`t=${t} (${cue.id}): descentrado centerX=${res.centerX}`);
  if (res.left < 50 || res.right > 1030 || res.bottom > 1680) {
    failures.push(`t=${t} (${cue.id}): fuera de zona segura [${res.left},${res.right}] bottom=${res.bottom}`);
  }
  if (res.collisions.length > 0) {
    failures.push(`t=${t} (${cue.id}): colisión con texto cinético ${JSON.stringify(res.collisions)}`);
  }
}

// Probes clave de jumpscares y blackout final
const an = tl.anchors;
for (const [label, t, check] of [
  ['jumpscare1', an.jumpscare1 + 0.08, (s) => s.face1 > 0.8 && s.subOp < 0.05],
  ['jumpscare2', an.jumpscare2 + 0.15, (s) => s.face2 > 0.8 && s.subOp < 0.05],
  ['blackout', 59.45, (s) => s.finalOp > 0.8 && s.dark > 0.9 && s.subOp < 0.05],
]) {
  const s = await page.evaluate((tt) => {
    window.__seek(tt);
    const opOf = (id) => parseFloat(getComputedStyle(document.getElementById(id)).opacity);
    return {
      face1: opOf('face1'),
      face2: opOf('face2'),
      subOp: opOf('sub0'),
      finalOp: opOf('finaltext'),
      dark: opOf('dark'),
    };
  }, t);
  if (!check(s)) failures.push(`Fallo en probe ${label} @ t=${t}: ${JSON.stringify(s)}`);
}

await browser.close();

if (failures.length) {
  console.error('PROBES FALLARON:\n' + failures.map((f) => '  - ' + f).join('\n'));
  process.exit(1);
}
console.log(`PROBES OK — ${tl.cues.length} cues verificados (centrados, palabra activa, 0 colisiones, jumpscares + blackout OK)`);
