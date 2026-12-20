import { chromium } from 'playwright';
import { readFileSync, writeFileSync, mkdirSync } from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const timelineStr = readFileSync(path.join(ROOT, 'timeline.json'), 'utf8');
const tl = JSON.parse(timelineStr);
const tpl = readFileSync(path.join(ROOT, 'template', 'reel.html'), 'utf8');
mkdirSync(path.join(ROOT, '.build'), { recursive: true });
mkdirSync(path.join(ROOT, 'preview'), { recursive: true });
writeFileSync(path.join(ROOT, '.build', 'index.html'), tpl.replace('__TIMELINE__', timelineStr));

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1080, height: 1920 } });
await page.goto('file:///' + path.join(ROOT, '.build', 'index.html').replace(/\\/g, '/'));
await page.evaluate(() => document.fonts.ready);
await page.waitForFunction('window.__READY === true');

async function probe(t, extra) {
  const info = await page.evaluate(({ tt, extra }) => {
    window.__seek(tt);
    const g = (id) => document.getElementById(id);
    const opOf = (id) => (g(id) ? getComputedStyle(g(id)).opacity : 'N/A');
    const out = {
      flashOp: opOf('flash'),
      face1Op: opOf('face1'),
      face2Op: opOf('face2'),
      subOp: opOf('sub0'),
      subTxt: g('sub0').textContent.slice(0, 40),
      activeWord: [...g('sub0').querySelectorAll('.w.active')].map((el) => el.textContent).join(' '),
    };
    if (extra) {
      out.doorInterior = opOf('doorInterior');
      out.doorLeaf = g('doorLeaf').style.transform || '(none)';
      out.k2a = opOf('k2a');
      out.k2b = opOf('k2b');
      out.m2arm = g('m2arm').style.transform || '(none)';
    }
    return out;
  }, { tt: t, extra });
  console.log(t, JSON.stringify(info));
}

const an = tl.anchors;
await probe(an.door_open + 0.1, true);
await probe(an.slam + 0.05, true);
await probe(an.jumpscare1 + 0.05, false);
await probe(an.jumpscare2 + 0.10, false);

await browser.close();
console.log('done');
