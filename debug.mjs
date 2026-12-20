import { chromium } from 'playwright';
import { readFileSync, writeFileSync } from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const timeline = readFileSync(path.join(ROOT, 'timeline.json'), 'utf8');
const tpl = readFileSync(path.join(ROOT, 'template', 'reel.html'), 'utf8');
writeFileSync(path.join(ROOT, '.build', 'index.html'), tpl.replace('__TIMELINE__', timeline));

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1080, height: 1920 } });
await page.goto('file:///' + path.join(ROOT, '.build', 'index.html').replace(/\\/g, '/'));
await page.waitForFunction('window.__READY === true');

async function probe(t, extra) {
  const info = await page.evaluate(({ tt, extra }) => {
    window.__seek(tt);
    const out = {
      flashOp: getComputedStyle(document.getElementById('flash')).opacity,
      flashBg: getComputedStyle(document.getElementById('flash')).backgroundColor,
      face1Op: getComputedStyle(document.getElementById('face1')).opacity,
      face2Op: getComputedStyle(document.getElementById('face2')).opacity,
      subOp: getComputedStyle(document.getElementById('sub0')).opacity,
      subTxt: document.getElementById('sub0').textContent.slice(0, 30),
    };
    if (extra) {
      out.doorInterior = getComputedStyle(document.getElementById('doorInterior')).opacity;
      out.doorLeaf = document.getElementById('doorLeaf').style.transform || '(none)';
      out.k2a = getComputedStyle(document.getElementById('k2a')).opacity;
      out.k2b = getComputedStyle(document.getElementById('k2b')).opacity;
      out.k5b = getComputedStyle(document.getElementById('k5b')).opacity;
      out.m2arm = document.getElementById('m2arm').style.transform || '(none)';
    }
    return out;
  }, { tt: t, extra });
  console.log(t, JSON.stringify(info));
}

await probe(8.2, true);
await probe(16.62, false);
await probe(16.65, false);
await probe(16.75, false);
await probe(44.65, false);

// screenshots de verificación
await page.evaluate(() => window.__seek(8.2));
await page.screenshot({ path: path.join(ROOT, 'preview', 'dbg_8_2.png') });
await page.evaluate(() => window.__seek(16.65));
await page.screenshot({ path: path.join(ROOT, 'preview', 'dbg_16_65.png') });

await browser.close();
console.log('done');
