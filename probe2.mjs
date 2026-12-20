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

async function probe(t) {
  const info = await page.evaluate((tt) => {
    window.__seek(tt);
    const g = (id) => document.getElementById(id);
    const cs = (id) => (g(id) ? getComputedStyle(g(id)) : null);
    return {
      subOp: cs('sub0') ? cs('sub0').opacity : 'N/A',
      subTxt: g('sub0').textContent.slice(0, 36),
      k4a: g('k4a') ? cs('k4a').opacity + '@top' + cs('k4a').top : 'N/A',
      k5a: g('k5a') ? cs('k5a').opacity : 'N/A',
      k6a: g('k6a') ? 'STILL EXISTS' : 'removed',
      k5b: g('k5b') ? 'STILL EXISTS' : 'removed',
      flashOp: cs('flash').opacity,
      face1: cs('face1').opacity,
      face2: cs('face2').opacity,
      finalOp: cs('finaltext') ? cs('finaltext').opacity : 'N/A',
      vig: cs('vig').opacity,
      dark: cs('dark').opacity,
      s6: cs('s6').opacity,
    };
  }, t);
  console.log(t, JSON.stringify(info));
}

for (const t of [16.65, 35, 38.4, 48, 53, 56.5, 59.4]) await probe(t);
await browser.close();
console.log('PROBES OK');
