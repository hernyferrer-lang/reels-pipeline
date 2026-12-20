import { chromium } from 'playwright';

const browser = await chromium.launch({ headless: true });
const page = await browser.newPage();

page.on('request', (req) => {
  const u = req.url();
  if (/pixabay/i.test(u) && /\.(mp3|wav|ogg)(\?|$)/.test(u)) console.log('NET-AUDIO:', u);
});

const url = 'https://pixabay.com/music/horror-scene-horror-soundscape-641063/';
await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 30000 });
await page.waitForTimeout(4000);

console.log('TITLE:', await page.title());
console.log('AUDIO TAGS:', await page.evaluate(() =>
  [...document.querySelectorAll('audio')].map(a => a.src || a.querySelector('source')?.src || '(no src)')));
console.log('BUTTONS:', await page.evaluate(() =>
  [...document.querySelectorAll('button')].slice(0, 20).map(b =>
    ((b.getAttribute('aria-label') || '') + '|' + (b.className || '')).slice(0, 60))));
console.log('RESOURCES mp3:', await page.evaluate(() =>
  performance.getEntriesByType('resource').map(r => r.name).filter(n => /mp3|audio/i.test(n)).slice(0, 10)));
const html = await page.content();
const matches = html.match(/https?:\/\/cdn\.pixabay\.com\/audio\/[^"'\s\\]+/g) || [];
console.log('HTML MATCHES:', [...new Set(matches)].slice(0, 10));

await browser.close();
