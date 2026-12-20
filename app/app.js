/* Reels Studio — lógica de preview instantáneo + export (sin dependencias) */

const $ = (id) => document.getElementById(id);
const fmt = (t) => {
  t = Math.max(0, t);
  const m = Math.floor(t / 60), s = Math.floor(t % 60), cs = Math.floor((t % 1) * 100);
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}.${String(cs).padStart(2, '0')}`;
};
const fmtSize = (b) => (b > 1e6 ? (b / 1e6).toFixed(1) + ' MB' : Math.round(b / 1e3) + ' KB');

let state = null;
let t = 0;
let playing = false;
let loopScene = true;
let muted = false;
let currentId = null;
let lastFrameTs = 0;
let jobBusy = false;

const iframe = $('preview');
const voice = $('voice');

/* ================= estado ================= */

async function fetchState() {
  try {
    const r = await fetch('/api/state', { cache: 'no-store' });
    state = await r.json();
  } catch (e) {
    $('buildBadge').textContent = 'sin servidor';
    return;
  }
  renderBadge();
  renderScenes();
  renderJob();
  renderDownloads();
}

function renderBadge() {
  const b = $('buildBadge');
  if (state.project.buildError) {
    b.textContent = 'BUILD CON ERRORES';
    b.className = 'badge err';
    $('buildError').hidden = false;
    $('buildError').textContent = state.project.buildError;
  } else {
    b.textContent = `build OK · ${state.project.frames.length} frames · ${state.project.duration}s`;
    b.className = 'badge ok';
    $('buildError').hidden = true;
  }
}

function sceneMeta(id) {
  const i = state.project.scenes.findIndex((s) => s.id === id);
  return i >= 0 ? { ...state.project.scenes[i], ...state.project.frames[i], index: i } : null;
}

function renderScenes() {
  const list = $('sceneList');
  $('sceneCount').textContent = `(${state.project.scenes.length})`;
  list.innerHTML = '';
  for (const f of state.project.frames) {
    const sc = state.project.scenes.find((s) => s.id === f.id) || {};
    const out = state.outputs[f.id] || {};
    const card = document.createElement('div');
    card.className = 'sceneCard' + (f.id === currentId ? ' active' : '');
    card.innerHTML = `
      <div class="row1">
        <span class="num">${f.id.toUpperCase()}</span>
        <span class="title">${f.title || ''}</span>
        <span class="win">${f.t0.toFixed(2)}–${f.t1.toFixed(2)} s</span>
      </div>
      <div class="win muted">${(f.f1 - f.f0)} frames · ${(f.t1 - f.t0).toFixed(2)} s</div>
      <div class="tags">
        <span class="tag ${out.scene ? 'on' : ''}">${out.scene ? '✓ MP4' : 'MP4 –'}</span>
        <span class="tag ${out.clip ? 'on' : ''}">${out.clip ? '✓ clip' : 'clip –'}</span>
        ${sc.fade ? `<span class="tag">fade ${sc.fade}s</span>` : ''}
      </div>
      <div class="actions">
        <button class="btn mini" data-act="view">▶ Ver</button>
        <button class="btn mini" data-act="scene" ${jobBusy ? 'disabled' : ''}>🎬 MP4</button>
        <button class="btn mini" data-act="clip" ${jobBusy ? 'disabled' : ''}>📦 Clip</button>
        ${out.scene ? `<a class="btn mini" href="/download/scene/${f.id}">⬇</a>` : ''}
        ${out.clip ? `<a class="btn mini" href="/download/clip/${f.id}">⬇</a>` : ''}
      </div>`;
    card.addEventListener('click', (e) => {
      const act = e.target.dataset && e.target.dataset.act;
      if (e.target.tagName === 'A') return; // descarga directa
      if (act === 'scene') return requestRender('scene', f.id);
      if (act === 'clip') return requestRender('clip', f.id);
      selectScene(f.id, act !== 'view' /* solo salta si no es el botón Ver? sí salta siempre */);
      if (act === 'view') seek(f.t0 + 0.01);
    });
    list.appendChild(card);
  }
}

function renderJob() {
  const box = $('jobBox');
  const log = $('jobLog');
  const job = state.jobs && state.jobs[0];
  const running = state.running != null ? state.jobs.find((j) => j.id === state.running) : null;
  jobBusy = !!running;
  document.querySelectorAll('.actions .btn').forEach((b) => {
    if (b.dataset.act === 'scene' || b.dataset.act === 'clip') b.disabled = jobBusy;
  });
  $('btnFull').disabled = jobBusy;
  $('btnBuild').disabled = jobBusy;

  if (!job) { box.innerHTML = '<span class="muted">Sin renders en cola.</span>'; log.hidden = true; return; }
  const pct = job.total ? Math.round((100 * job.done) / job.total) : 0;
  const st = job.status === 'running' ? '⏳ en curso'
    : job.status === 'done' ? '<span class="jobDone">✓ terminado</span>'
    : job.status === 'cancelled' ? '⏹ cancelado'
    : '<span class="jobErr">✗ error</span>';
  box.innerHTML = `
    <div class="jobTitle">${job.label} ${st}</div>
    <div class="bar"><i style="width:${job.status === 'done' ? 100 : pct}%"></i></div>
    <div class="jobMeta">
      <span>${job.total ? `${job.done}/${job.total} frames (${pct}%)` : 'iniciando…'}</span>
      <span>${job.eta != null && job.status === 'running' ? `ETA ${job.eta}s` : ''}${job.fps ? ` · ${job.fps} fps` : ''}</span>
    </div>`;
  if (job.log && job.log.length) {
    log.hidden = false;
    log.textContent = job.log.slice(-14).join('\n');
    log.scrollTop = log.scrollHeight;
  }
}

function renderDownloads() {
  const box = $('downloads');
  const parts = [];
  if (state.outputs.__full) {
    parts.push(`<a href="/download/full">🎞 reel-001.mp4 <span class="sz">${fmtSize(state.outputs.__full.size)}</span></a>`);
  }
  for (const f of state.project.frames) {
    const o = state.outputs[f.id] || {};
    if (o.scene) parts.push(`<a href="/download/scene/${f.id}">🎬 ${f.id}.mp4 (escena) <span class="sz">${fmtSize(o.scene.size)}</span></a>`);
    if (o.clip) parts.push(`<a href="/download/clip/${f.id}">📦 ${f.id}.mp4 (clip+audio) <span class="sz">${fmtSize(o.clip.size)}</span></a>`);
  }
  box.innerHTML = parts.length ? parts.join('') : 'Aún no hay renders. Pulsa una escena o «Render completo».';
}

/* ================= preview ================= */

function fitStage() {
  const wrap = $('stageWrap');
  const k = Math.min(wrap.clientWidth / 1080, wrap.clientHeight / 1920) || 0.2;
  const inner = $('stageInner');
  inner.style.width = 1080 * k + 'px';
  inner.style.height = 1920 * k + 'px';
  iframe.style.transform = `scale(${k})`;
}

function win() { return iframe.contentWindow; }

function seek(to) {
  t = Math.max(0, Math.min((state ? state.project.duration : 60) - 0.01, to));
  const w = win();
  if (w && typeof w.__seek === 'function') w.__seek(t);
  $('scrub').value = t;
  $('timeLabel').textContent = `${fmt(t)} / ${fmt(state ? state.project.duration : 60)}`;
  // audio: al hacer seek manual siempre se alinea
  try { if (Math.abs(voice.currentTime - t) > 0.05) voice.currentTime = t; } catch {}
  highlightScene();
}

function selectScene(id, jump) {
  currentId = id;
  const m = sceneMeta(id);
  if (m) $('nowPlaying').innerHTML = `${id.toUpperCase()} — ${m.title} <span class="muted">(${m.t0.toFixed(2)}–${m.t1.toFixed(2)} s)</span>`;
  if (jump && m) seek(m.t0 + 0.01);
  renderScenes();
}

function highlightScene() {
  const m = state && state.project.frames.find((f) => t >= f.t0 && t < f.t1);
  if (m && m.id !== currentId) {
    currentId = m.id;
    const sc = state.project.scenes.find((s) => s.id === m.id) || {};
    $('nowPlaying').innerHTML = `${m.id.toUpperCase()} — ${m.title || sc.title || ''} <span class="muted">(${m.t0.toFixed(2)}–${m.t1.toFixed(2)} s)</span>`;
    document.querySelectorAll('.sceneCard').forEach((c, i) => c.classList.toggle('active', state.project.frames[i] && state.project.frames[i].id === currentId));
  }
}

function loopTick(ts) {
  requestAnimationFrame(loopTick);
  if (!state) return;
  if (playing) {
    const dt = lastFrameTs ? Math.min(0.25, (ts - lastFrameTs) / 1000) : 0;
    lastFrameTs = ts;
    let next = t + dt;
    if (loopScene && currentId) {
      const m = sceneMeta(currentId);
      if (m && next >= m.t1) next = m.t0 + 0.01;
    }
    if (next >= state.project.duration) { next = 0; }
    seek(next);
    // audio
    if (!muted) {
      if (voice.paused) voice.play().catch(() => {});
      if (Math.abs(voice.currentTime - t) > 0.18) { try { voice.currentTime = t; } catch {} }
    } else if (!voice.paused) voice.pause();
  } else {
    lastFrameTs = 0;
    if (!voice.paused) voice.pause();
  }
}

function setPlaying(v) {
  playing = v;
  $('btnPlay').textContent = v ? '⏸' : '▶';
  if (v && !muted) voice.play().catch(() => {});
  if (!v) voice.pause();
}

/* ================= export ================= */

async function requestRender(mode, id) {
  const r = await fetch('/api/render', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ mode, id }),
  });
  const data = await r.json();
  if (!r.ok) {
    alert(data.error || 'Error al lanzar el render');
    return;
  }
  await fetchState();
}

/* ================= eventos ================= */

$('btnPlay').addEventListener('click', () => setPlaying(!playing));
$('scrub').addEventListener('input', (e) => { setPlaying(false); seek(Number(e.target.value)); });
$('btnLoop').addEventListener('click', (e) => {
  loopScene = !loopScene;
  e.target.classList.toggle('off', !loopScene);
});
$('btnMute').addEventListener('click', (e) => {
  muted = !muted;
  e.target.classList.toggle('off', muted);
  e.target.textContent = muted ? '🔇 audio' : '🔊 audio';
  if (muted) voice.pause();
});
$('btnFull').addEventListener('click', () => requestRender('full'));
$('btnBuild').addEventListener('click', async () => {
  const r = await fetch('/api/build', { method: 'POST' });
  const d = await r.json();
  if (d.ok) {
    iframe.src = '/preview/?v=' + Date.now();
    await waitReady();
    seek(t);
  }
  await fetchState();
});

document.addEventListener('keydown', (e) => {
  if (e.target.tagName === 'INPUT') return;
  if (e.code === 'Space') { e.preventDefault(); setPlaying(!playing); }
  else if (e.key === 'ArrowRight') seek(t + (e.shiftKey ? 0.1 : 1));
  else if (e.key === 'ArrowLeft') seek(t - (e.shiftKey ? 0.1 : 1));
  else if (/^[1-9]$/.test(e.key)) {
    const f = state && state.project.frames[Number(e.key) - 1];
    if (f) { selectScene(f.id, true); }
  }
});

function waitReady() {
  return new Promise((resolve) => {
    const iv = setInterval(() => {
      try {
        if (win() && win().__READY) { clearInterval(iv); resolve(); }
      } catch {}
    }, 120);
    setTimeout(() => { clearInterval(iv); resolve(); }, 8000);
  });
}

/* ================= init ================= */

new ResizeObserver(fitStage).observe($('stageWrap'));
window.addEventListener('resize', fitStage);

(async function init() {
  fitStage();
  await waitReady();
  await fetchState();
  if (state && state.project.frames.length) selectScene(state.project.frames[0].id, false);
  seek(0);
  requestAnimationFrame(loopTick);
  setInterval(fetchState, 1500); // refresca salidas aunque corras renders por terminal
})();
