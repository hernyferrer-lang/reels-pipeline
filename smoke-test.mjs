/* smoke-test.mjs — verifica la UI del Reels Studio en headless */
import { chromium } from 'playwright';

const BASE = 'http://127.0.0.1:4173';
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1600, height: 1000 } });
const errors = [];
page.on('pageerror', (e) => errors.push('pageerror: ' + e.message));
page.on('console', (m) => { if (m.type() === 'error') errors.push('console: ' + m.text()); });

await page.goto(BASE, { waitUntil: 'networkidle' });
await page.waitForTimeout(1500);

// 1. badge de build
const badge = await page.textContent('#buildBadge');
console.log('badge:', badge.trim());

// 2. tarjetas de escena
const cards = await page.locator('.sceneCard').count();
console.log('sceneCards:', cards);

// 3. iframe listo
const ready = await page.evaluate(() => document.getElementById('preview').contentWindow.__READY === true);
console.log('preview __READY:', ready);

// 4. reproducir 1s y verificar que el tiempo avanza
await page.click('#btnPlay');
await page.waitForTimeout(1200);
const t1 = await page.evaluate(() => Number(document.getElementById('scrub').value));
await page.click('#btnPlay');
console.log('tiempo tras 1.2s de play:', t1.toFixed(2), t1 > 0.8 ? 'OK' : 'FALLA');

// 5. salto a escena con tecla 4
await page.keyboard.press('4');
await page.waitForTimeout(300);
const now = await page.textContent('#nowPlaying');
const t2 = await page.evaluate(() => Number(document.getElementById('scrub').value));
console.log('tecla 4 ->', now.trim().slice(0, 40), '| t =', t2.toFixed(2), t2 > 27 && t2 < 41 ? 'OK' : 'FALLA');

// 6. seek manual
await page.evaluate(() => {
  const s = document.getElementById('scrub');
  s.value = 44.75;
  s.dispatchEvent(new Event('input'));
});
await page.waitForTimeout(300);
const t3 = await page.evaluate(() => Number(document.getElementById('scrub').value));
const jsVisible = await page.evaluate(() => {
  const w = document.getElementById('preview').contentWindow;
  return w.getComputedStyle(w.document.getElementById('face2')).opacity;
});
console.log('seek 44.75 -> t =', t3.toFixed(2), '| opacidad jumpscare2 =', jsVisible, Number(jsVisible) > 0.9 ? 'OK' : 'FALLA');

// 7. render por API desde la UI (lanzar y cancelar de inmediato no: solo lanzar y leer progreso)
const launched = await page.evaluate(async () => {
  const r = await fetch('/api/render', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ mode: 'scene', id: 's6' }) });
  return await r.json();
});
console.log('render lanzado:', launched.job ? `job #${launched.job.id} ${launched.job.label}` : 'FALLA ' + JSON.stringify(launched));
await page.waitForTimeout(9000);
const st = await page.evaluate(async () => (await fetch('/api/state')).json());
const job = st.jobs[0];
console.log('progreso:', `${job.done}/${job.total}`, 'status=' + job.status, 'log=' + (job.log[job.log.length - 1] || '').slice(0, 60));

// captura de la UI
await page.screenshot({ path: 'preview/studio-ui.png' });
console.log('captura: preview/studio-ui.png');

// errores de JS
console.log(errors.length ? 'ERRORES JS:\n' + errors.join('\n') : 'SIN ERRORES JS');

await browser.close();
process.exit(errors.length ? 1 : 0);
