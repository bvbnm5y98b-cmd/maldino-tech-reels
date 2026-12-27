#!/usr/bin/env node
/**
 * Zero-dependency headless Chrome CDP renderer for Maldino Tech Reels.
 * Works on local Linux/macOS machines and GitHub Actions Ubuntu runners.
 *
 * Flags:
 *   --html <file>        HTML template path (default: index.html)
 *   --topic-file <file>  Optional JSON topic injected as window.__TOPIC (for template.html)
 *   --audio <file>       WAV audio path (default: audio/soundtrack.wav)
 *   --out <file>         Output MP4 path (default: maldino_tech_abs.mp4)
 *   --duration <sec>     Video duration in seconds (default: 56)
 *   --preview            Render preview PNGs into ./previews/ instead of full MP4
 */
import { execSync, spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

const args = process.argv.slice(2);
const getArg = (name, fallback = '') => {
  const i = args.indexOf(name);
  return i !== -1 && args[i + 1] ? args[i + 1] : fallback;
};

const WORK_DIR = process.cwd();
const htmlRel = getArg('--html', 'index.html');
const HTML_PATH = path.resolve(WORK_DIR, htmlRel);
const HTML_URL = `file://${HTML_PATH}?capture=1`;
const TOPIC_FILE = getArg('--topic-file', '');
const AUDIO_PATH = path.resolve(WORK_DIR, getArg('--audio', 'audio/soundtrack.wav'));
const OUT_MP4 = path.resolve(WORK_DIR, getArg('--out', 'maldino_tech_abs.mp4'));
const PREVIEW_DIR = path.resolve(WORK_DIR, 'previews');

let topicData = null;
if (TOPIC_FILE && fs.existsSync(TOPIC_FILE)) {
  topicData = JSON.parse(fs.readFileSync(TOPIC_FILE, 'utf8'));
}

const FPS = 30;
const DURATION = Number(getArg('--duration', topicData?.duration || 56));
const TOTAL_FRAMES = Math.round(FPS * DURATION);
const IS_PREVIEW = args.includes('--preview');
const PORT = 9222 + Math.floor(Math.random() * 500);

function findChrome() {
  const candidates = [
    process.env.CHROME_PATH,
    '/usr/bin/google-chrome',
    '/usr/bin/chromium',
    '/usr/bin/chromium-browser',
  ].filter(Boolean);
  for (const c of candidates) {
    if (fs.existsSync(c)) return c;
  }
  try {
    return execSync('which google-chrome chromium chromium-browser', { stdio: ['ignore', 'pipe', 'ignore'] })
      .toString()
      .trim()
      .split('\n')[0];
  } catch {
    throw new Error('Could not find Chrome/Chromium binary. Install google-chrome or set CHROME_PATH.');
  }
}

const sleep = ms => new Promise(r => setTimeout(r, ms));

async function waitForEndpoint(url, timeoutMs = 15000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    try {
      const res = await fetch(url);
      if (res.ok) return await res.json();
    } catch {}
    await sleep(150);
  }
  throw new Error(`Timed out waiting for Chrome DevTools endpoint: ${url}`);
}

class CDP {
  constructor(wsUrl) {
    this.ws = new WebSocket(wsUrl);
    this.nextId = 1;
    this.pending = new Map();
    this.ready = new Promise((resolve, reject) => {
      this.ws.addEventListener('open', resolve, { once: true });
      this.ws.addEventListener('error', reject, { once: true });
    });
    this.ws.addEventListener('message', ev => {
      const msg = JSON.parse(ev.data);
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) reject(new Error(JSON.stringify(msg.error)));
        else resolve(msg.result);
      }
    });
  }
  async send(method, params = {}) {
    await this.ready;
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  close() {
    try { this.ws.close(); } catch {}
  }
}

async function evalJS(cdp, expression) {
  const res = await cdp.send('Runtime.evaluate', {
    expression,
    returnByValue: true,
    awaitPromise: true,
  });
  if (res.exceptionDetails) {
    throw new Error(`JS error: ${JSON.stringify(res.exceptionDetails)}`);
  }
  return res.result?.value;
}

async function writeChunk(stream, buf) {
  if (!stream.write(buf)) {
    await new Promise(resolve => stream.once('drain', resolve));
  }
}

async function main() {
  const chromeBin = findChrome();
  fs.mkdirSync(path.dirname(OUT_MP4), { recursive: true });

  const chrome = spawn(
    chromeBin,
    [
      '--headless=new',
      '--no-sandbox',
      '--disable-setuid-sandbox',
      '--disable-dev-shm-usage',
      '--disable-gpu-sandbox',
      '--window-size=1080,1920',
      `--remote-debugging-port=${PORT}`,
      '--allow-file-access-from-files',
      'about:blank',
    ],
    { stdio: ['ignore', 'ignore', 'pipe'] }
  );

  let cdp;
  try {
    const targets = await waitForEndpoint(`http://127.0.0.1:${PORT}/json/list`);
    const page = targets.find(t => t.type === 'page') || targets[0];
    cdp = new CDP(page.webSocketDebuggerUrl);

    await cdp.send('Page.enable');
    await cdp.send('Emulation.setDeviceMetricsOverride', {
      width: 1080,
      height: 1920,
      deviceScaleFactor: 1,
      mobile: false,
    });
    await cdp.send('Page.navigate', { url: HTML_URL });

    let ready = false;
    for (let i = 0; i < 60; i++) {
      try {
        ready = await evalJS(cdp, 'Boolean(window.__READY)');
        if (ready) break;
      } catch {}
      await sleep(150);
    }
    if (!ready) throw new Error('Motion graphic engine did not become ready in time.');

    if (topicData) {
      await evalJS(cdp, `if (window.setTopic) window.setTopic(${JSON.stringify(topicData)});`);
    }

    if (IS_PREVIEW) {
      fs.mkdirSync(PREVIEW_DIR, { recursive: true });
      const shots = [0.06, 0.22, 0.40, 0.56, 0.71, 0.84, 0.95].map((f, i) => [
        +(f * DURATION).toFixed(2),
        `tpl_${topicData?.id || 'main'}_s${i + 1}.png`,
      ]);
      for (const [sec, name] of shots) {
        const dataUrl = await evalJS(cdp, `window.setFrame(${sec}); window.getCanvasDataUrl('image/png');`);
        fs.writeFileSync(path.join(PREVIEW_DIR, name), Buffer.from(dataUrl.split(',')[1], 'base64'));
        console.log(`Saved preview ${name} (t=${sec}s)`);
      }
      return;
    }

    console.log(`Rendering ${TOTAL_FRAMES} frames (${DURATION}s @ ${FPS}fps) from ${htmlRel} -> ${OUT_MP4}`);
    const tStart = Date.now();

    const ff = spawn(
      'ffmpeg',
      [
        '-y',
        '-f', 'image2pipe',
        '-vcodec', 'mjpeg',
        '-framerate', String(FPS),
        '-i', '-',
        '-i', AUDIO_PATH,
        '-map', '0:v:0',
        '-map', '1:a:0',
        '-c:v', 'libx264',
        '-preset', 'medium',
        '-crf', '18',
        '-pix_fmt', 'yuv420p',
        '-c:a', 'aac',
        '-b:a', '192k',
        '-shortest',
        '-movflags', '+faststart',
        OUT_MP4,
      ],
      { stdio: ['pipe', 'ignore', 'pipe'] }
    );

    let ffErr = '';
    ff.stderr.on('data', d => { ffErr += d.toString(); });
    const ffDone = new Promise((resolve, reject) => {
      ff.on('close', code => {
        if (code === 0) resolve();
        else reject(new Error(`ffmpeg exited with ${code}:\n${ffErr.slice(-800)}`));
      });
    });

    for (let i = 0; i < TOTAL_FRAMES; i++) {
      const t = i / FPS;
      const dataUrl = await evalJS(cdp, `window.setFrame(${t.toFixed(5)}); window.getCanvasDataUrl('image/jpeg', 0.96);`);
      await writeChunk(ff.stdin, Buffer.from(dataUrl.slice(dataUrl.indexOf(',') + 1), 'base64'));
      if ((i + 1) % 150 === 0 || i === TOTAL_FRAMES - 1) {
        const elapsed = (Date.now() - tStart) / 1000;
        const fps = (i + 1) / elapsed;
        const eta = (TOTAL_FRAMES - i - 1) / Math.max(0.1, fps);
        console.log(`Progress: ${i + 1}/${TOTAL_FRAMES} (${(((i + 1) / TOTAL_FRAMES) * 100).toFixed(1)}%) | ${fps.toFixed(1)} fps | ETA ${eta.toFixed(0)}s`);
      }
    }

    ff.stdin.end();
    await ffDone;
    const totalSec = ((Date.now() - tStart) / 1000).toFixed(1);
    const sizeMB = (fs.statSync(OUT_MP4).size / 1024 / 1024).toFixed(2);
    console.log(`DONE! ${OUT_MP4} (${sizeMB} MB) rendered in ${totalSec}s`);
  } finally {
    if (cdp) cdp.close();
    chrome.kill('SIGKILL');
  }
}

main().catch(err => {
  console.error(err);
  process.exit(1);
});
