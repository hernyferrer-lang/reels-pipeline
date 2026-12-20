import { chromium } from 'playwright';
import { writeFileSync } from 'fs';

const tracks = [
  ['horror-soundscape', 'https://pixabay.com/music/horror-scene-horror-soundscape-641063/'],
  ['horror-suspense', 'https://pixabay.com/music/horror-scene-horror-suspense-647168/'],
  ['sad-piano', 'https://pixabay.com/music/solo-piano-sad-piano-627383/'],
  ['sad-story-piano', 'https://pixabay.com/music/modern-classical-our-story-in-the-past-sad-piano-615222/'],
];

const browser = await chromium.launch({ headless: true });
const page = await browser.newPage();
const results = {};
let current = null;

page.on('request', (req) => {
  const u = req.url();
  if (current && /cdn\.pixabay\.com\/audio\/.*\.mp3(\?|$)/.test(u)) {
    results[current].push(u);
  }
});

for (const [name, url] of tracks) {
  results[name] = [];
  current = name;
  try {
    await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 30000 });
    await page.waitForTimeout(2000);
    // try to click play buttons to trigger the preview download
    const buttons = await page.$$('button');
    let clicked = 0;
    for (const b of buttons) {
      if (clicked >= 3) break;
      try {
        const label = ((await b.getAttribute('aria-label')) || '') + ((await b.getAttribute('class')) || '');
        if (/play/i.test(label)) {
          await b.click({ timeout: 800 });
          clicked++;
          await page.waitForTimeout(1200);
        }
      } catch {}
    }
    await page.waitForTimeout(2000);
    console.log(`${name}: ${results[name].length} mp3 request(s), clicked ${clicked}`);
  } catch (e) {
    console.log(`${name}: ERROR ${e.message}`);
  }
}

writeFileSync('music-urls.json', JSON.stringify(results, null, 2));
console.log(JSON.stringify(results, null, 2));
await browser.close();
