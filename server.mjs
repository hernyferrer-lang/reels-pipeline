/**
 * server.mjs — servidor local del Reels Studio (cero dependencias).
 *   node server.mjs [--port=4173] [--no-open]
 *
 * Sirve la app (app/), el preview compilado (.build/index.html), assets y descargas,
 * y expone la API de build/render usada por los botones de la UI.
 */
import http from 'http';
import { spawn, execFile } from 'child_process';
import { createReadStream, existsSync, statSync } from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import { buildIndex, sceneFrames } from './build.mjs';

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const args = process.argv.slice(2);
const PORT = Number((args.find((a) => a.startsWith('--port=')) || '--port=4173').split('=')[1]);
const OPEN = !args.includes('--no-open');

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.webp': 'image/webp',
  '.svg': 'image/svg+xml',
  '.wav': 'audio/wav',
  '.mp3': 'audio/mpeg',
  '.mp4': 'video/mp4',
  '.ttf': 'font/ttf',
  '.woff2': 'font/woff2',
  '.md': 'text/plain; charset=utf-8',
  '.txt': 'text/plain; charset=utf-8',
};

/* ---------------- estado del proyecto ---------------- */

let project = null; // { scenes, frames, fps, duration, buildError }

function refreshProject() {
  try {
    const { scenesCfg, fps, duration } = buildIndex();
    const frames = sceneFrames(scenesCfg, fps);
    project = { scenes: scenesCfg.scenes, frames, fps, duration, buildError: null };
  } catch (e) {
    project = { scenes: [], frames: [], fps: 30, duration: 60, buildError: String(e.message || e) };
  }
  return project;
}

function outputs() {
  const stat = (p) => (existsSync(p) ? { size: statSync(p).size, mtime: statSync(p).mtimeMs } : null);
  const out = {};
  for (const s of project.scenes) {
    out[s.id] = {
      scene: stat(path.join(ROOT, 'out', 'scenes', `${s.id}.mp4`)),
      clip: stat(path.join(ROOT, 'out', 'clips', `${s.id}.mp4`)),
    };
  }
  out.__full = stat(path.join(ROOT, 'out', 'reel-001.mp4'));
  return out;
}

/* ---------------- jobs de render ---------------- */

let jobId = 0;
const jobs = new Map();
let running = null; // job activo (solo 1 render a la vez)

function startRender(mode, id) {
  if (running && running.status === 'running') {
    const err = new Error(`Ya hay un render en curso (${running.label})`);
    err.code = 409;
    throw err;
  }
  const flag = mode === 'full' ? '--full' : mode === 'clip' ? '--clip' : '--scene';
  const cliArgs = mode === 'full' ? [flag] : [flag, id];
  const job = {
    id: ++jobId,
    mode,
    target: id || 'reel-001',
    label: mode === 'full' ? 'Render completo' : `${mode === 'clip' ? 'Clip' : 'Escena'} ${id}`,
    status: 'running',
    started: Date.now(),
    log: [],
    done: 0,
    total: 0,
    eta: null,
    fps: null,
  };
  jobs.set(job.id, job);
  running = job;

  const child = spawn(process.execPath, ['render.mjs', ...cliArgs], { cwd: ROOT });
  job.pid = child.pid;
  const onLine = (line) => {
    if (!line) return;
    job.log.push(line);
    if (job.log.length > 400) job.log.splice(0, job.log.length - 400);
    let m = line.match(/frame (\d+)\/(\d+).*ETA (\d+)s/);
    if (m) {
      job.done = Number(m[1]);
      job.total = Number(m[2]);
      job.eta = Number(m[3]);
      const fpsM = line.match(/\(([0-9.]+) fps\)/);
      if (fpsM) job.fps = Number(fpsM[1]);
    }
    m = line.match(/frames \[(\d+), (\d+)\)/); // total temprano, antes del primer progreso
    if (m && !job.total) job.total = Number(m[2]) - Number(m[1]);
    m = line.match(/^(SCENE|CLIP|FINAL VIDEO|SILENT VIDEO) OK/);
    if (m) job.status = 'done';
  };
  let buf = '';
  child.stdout.on('data', (d) => {
    buf += d.toString();
    const lines = buf.split(/\r?\n/);
    buf = lines.pop();
    lines.forEach(onLine);
  });
  child.stderr.on('data', (d) => {
    d.toString().split(/\r?\n/).forEach((l) => l && job.log.push('[err] ' + l));
  });
  child.on('close', (code) => {
    if (job.status === 'cancelled') {
      job.log.push('[info] render cancelado por el usuario');
    } else if (job.status !== 'done') {
      job.status = code === 0 ? 'done' : 'error';
      if (code !== 0) job.log.push(`[err] render.mjs salió con código ${code}`);
    }
    job.finished = Date.now();
    if (running && running.id === job.id) running = null;
  });
  return job;
}

/* ---------------- helpers HTTP ---------------- */

function sendJSON(res, code, obj) {
  const body = JSON.stringify(obj);
  res.writeHead(code, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
  res.end(body);
}

function serveFile(req, res, filePath, { download = false } = {}) {
  if (!existsSync(filePath) || !statSync(filePath).isFile()) {
    res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
    res.end('404 — no existe: ' + path.relative(ROOT, filePath));
    return;
  }
  const st = statSync(filePath);
  const type = MIME[path.extname(filePath).toLowerCase()] || 'application/octet-stream';
  const headers = {
    'Content-Type': type,
    'Content-Length': st.size,
    'Accept-Ranges': 'bytes',
    'Cache-Control': 'no-store',
  };
  if (download) headers['Content-Disposition'] = `attachment; filename="${path.basename(filePath)}"`;

  const range = req.headers.range;
  if (range) {
    const m = /bytes=(\d*)-(\d*)/.exec(range);
    if (m) {
      const start = m[1] ? Number(m[1]) : 0;
      const end = m[2] ? Number(m[2]) : st.size - 1;
      if (start >= st.size || end >= st.size || start > end) {
        res.writeHead(416, { 'Content-Range': `bytes */${st.size}` });
        res.end();
        return;
      }
      res.writeHead(206, {
        ...headers,
        'Content-Range': `bytes ${start}-${end}/${st.size}`,
        'Content-Length': end - start + 1,
      });
      createReadStream(filePath, { start, end }).pipe(res);
      return;
    }
  }
  res.writeHead(200, headers);
  createReadStream(filePath).pipe(res);
}

const safeJoin = (base, rel) => {
  const p = path.normalize(path.join(base, rel));
  return p.startsWith(path.normalize(base)) ? p : null;
};

/* ---------------- rutas ---------------- */

const server = http.createServer((req, res) => {
  const url = new URL(req.url, `http://127.0.0.1:${PORT}`);
  const p = decodeURIComponent(url.pathname);

  try {
    // --- API ---
    if (p === '/api/state') {
      return sendJSON(res, 200, {
        project,
        outputs: outputs(),
        jobs: [...jobs.values()].slice(-10).reverse(),
        running: running ? running.id : null,
      });
    }
    if (p === '/api/build' && req.method === 'POST') {
      refreshProject();
      return sendJSON(res, project.buildError ? 500 : 200, { ok: !project.buildError, error: project.buildError, project });
    }
    if (p === '/api/render' && req.method === 'POST') {
      let body = '';
      req.on('data', (c) => (body += c));
      req.on('end', () => {
        try {
          const { mode, id } = JSON.parse(body || '{}');
          if (!['scene', 'clip', 'full'].includes(mode)) throw new Error('mode inválido');
          if (project.buildError) throw new Error('Build inválido: ' + project.buildError);
          if (mode !== 'full' && !project.scenes.some((s) => s.id === id)) throw new Error(`Escena "${id}" no existe`);
          const job = startRender(mode, id);
          sendJSON(res, 200, { job });
        } catch (e) {
          sendJSON(res, e.code === 409 ? 409 : 400, { error: String(e.message || e) });
        }
      });
      return;
    }
    if (p.startsWith('/api/jobs/') && req.method === 'POST' && p.endsWith('/cancel')) {
      const id = Number(p.split('/')[3]);
      const job = jobs.get(id);
      if (!job) return sendJSON(res, 404, { error: 'job no existe' });
      if (running && running.id === id && job.pid) {
        // mata el árbol render.mjs + ffmpeg + chromium
        if (process.platform === 'win32') execFile('taskkill', ['/pid', String(job.pid), '/T', '/F'], () => {});
        else try { process.kill(-job.pid, 'SIGTERM'); } catch {}
        job.status = 'cancelled';
        running = null;
      }
      return sendJSON(res, 200, { job });
    }

    // --- preview compilado ---
    if (p === '/preview') {
      res.writeHead(302, { Location: '/preview/' });
      return res.end();
    }
    if (p === '/preview/' || p === '/preview/index.html') {
      return serveFile(req, res, path.join(ROOT, '.build', 'index.html'));
    }

    // --- descargas ---
    let m = p.match(/^\/download\/(scene|clip)\/(s\d+)$/);
    if (m) return serveFile(req, res, path.join(ROOT, 'out', m[1] === 'scene' ? 'scenes' : 'clips', `${m[2]}.mp4`), { download: true });
    if (p === '/download/full') return serveFile(req, res, path.join(ROOT, 'out', 'reel-001.mp4'), { download: true });

    // --- estáticos ---
    const roots = [
      [/^\/assets\//, path.join(ROOT, 'assets')],
      [/^\/guiones\//, path.join(ROOT, 'guiones')],
      [/^\/out\//, path.join(ROOT, 'out')],
      [/^\//, path.join(ROOT, 'app')],
    ];
    const rel = p === '/' ? 'index.html' : p.replace(/^\//, '');
    for (const [re, base] of roots) {
      if (re.test(p)) {
        const file = safeJoin(base, rel.replace(/^assets\/|^guiones\/|^out\//, ''));
        if (file && existsSync(file)) return serveFile(req, res, file);
        if (base === path.join(ROOT, 'app')) break; // el resto de rutas raíz -> 404
      }
    }
    res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
    res.end('404 — ' + p);
  } catch (e) {
    sendJSON(res, 500, { error: String(e.stack || e) });
  }
});

/* ---------------- arranque ---------------- */

refreshProject();
if (project.buildError) console.warn('⚠ Build con errores:\n' + project.buildError);
else console.log(`BUILD OK — ${project.frames.length} frames, ${project.duration}s @ ${project.fps}fps`);

server.listen(PORT, '127.0.0.1', () => {
  const base = `http://127.0.0.1:${PORT}`;
  console.log(`Reels Studio en ${base}`);
  if (OPEN) {
    const cmd = process.platform === 'win32' ? 'cmd' : 'open';
    const cli = process.platform === 'win32' ? ['/c', 'start', '', base] : [base];
    spawn(cmd, cli, { detached: true, stdio: 'ignore' }).unref();
  }
});
