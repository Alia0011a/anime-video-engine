// Usage: node scripts/render.mjs [draft|final]
// Renders a 10 s test video: Three.js (headless Chrome) -> PNG frames -> FFmpeg -> MP4
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import puppeteer from 'puppeteer-core';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const PRESETS = {
  draft: { w: 540, h: 960, fps: 12 },
  final: { w: 1080, h: 1920, fps: 24 },
};
const DURATION = 10; // seconds

const preset = process.argv[2] || 'draft';
const cfg = PRESETS[preset];
if (!cfg) {
  console.error(`Unknown preset "${preset}". Use: ${Object.keys(PRESETS).join(' | ')}`);
  process.exit(1);
}
const frames = DURATION * cfg.fps;
const outDir = path.join(ROOT, 'output');
const framesDir = path.join(outDir, 'frames');
fs.rmSync(outDir, { recursive: true, force: true });
fs.mkdirSync(framesDir, { recursive: true });

// Tiny static file server so the page can load /src and /node_modules
const MIME = {
  '.html': 'text/html',
  '.js': 'text/javascript',
  '.mjs': 'text/javascript',
  '.json': 'application/json',
  '.glb': 'model/gltf-binary',
};
const server = http.createServer((req, res) => {
  const urlPath = decodeURIComponent(new URL(req.url, 'http://x').pathname);
  const file = path.join(ROOT, urlPath === '/' ? 'src/index.html' : urlPath);
  if (!file.startsWith(ROOT + path.sep)) {
    res.writeHead(403).end();
    return;
  }
  fs.readFile(file, (err, data) => {
    if (err) {
      res.writeHead(404).end();
      return;
    }
    res.writeHead(200, {
      'Content-Type': MIME[path.extname(file)] || 'application/octet-stream',
    });
    res.end(data);
  });
});
await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
const port = server.address().port;

const executablePath = process.env.CHROME_PATH || '/usr/bin/google-chrome';
console.log(`Preset: ${preset} ${cfg.w}x${cfg.h} @ ${cfg.fps} fps, ${frames} frames`);
console.log(`Chrome: ${executablePath}`);

const browser = await puppeteer.launch({
  executablePath,
  headless: true,
  args: [
    '--no-sandbox',
    '--disable-dev-shm-usage',
    '--hide-scrollbars',
    '--ignore-gpu-blocklist',
    '--use-gl=angle',
    '--use-angle=swiftshader',
    '--enable-unsafe-swiftshader',
  ],
});

let failed = false;
try {
  const page = await browser.newPage();
  page.on('console', (m) => console.log('[page]', m.text()));
  page.on('pageerror', (e) => console.error('[page error]', e.message));
  await page.setViewport({ width: cfg.w, height: cfg.h, deviceScaleFactor: 1 });
  await page.goto(`http://127.0.0.1:${port}/src/index.html?w=${cfg.w}&h=${cfg.h}`);
  await page.waitForFunction('window.__ready === true || !!window.__error', {
    timeout: 60000,
  });
  const pageError = await page.evaluate(() => window.__error || null);
  if (pageError) throw new Error(`Page failed to start:\n${pageError}`);

  const renderStart = Date.now();
  for (let i = 0; i < frames; i++) {
    await page.evaluate((t) => window.renderFrame(t), i / cfg.fps);
    const name = `f_${String(i + 1).padStart(5, '0')}.png`;
    await page.screenshot({ path: path.join(framesDir, name), type: 'png' });
    if (i === 0 || (i + 1) % 20 === 0 || i + 1 === frames) {
      const s = ((Date.now() - renderStart) / 1000).toFixed(1);
      console.log(`frame ${i + 1}/${frames} (${s}s elapsed)`);
    }
  }
  const renderSeconds = (Date.now() - renderStart) / 1000;

  const mp4 = path.join(outDir, `test_${preset}.mp4`);
  const encodeStart = Date.now();
  const ff = spawnSync(
    'ffmpeg',
    [
      '-y', '-loglevel', 'error',
      '-framerate', String(cfg.fps),
      '-i', path.join(framesDir, 'f_%05d.png'),
      '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18',
      '-movflags', '+faststart',
      mp4,
    ],
    { stdio: 'inherit' }
  );
  if (ff.status !== 0) throw new Error('FFmpeg failed');
  const encodeSeconds = (Date.now() - encodeStart) / 1000;

  const timing = {
    preset,
    width: cfg.w,
    height: cfg.h,
    fps: cfg.fps,
    frames,
    renderSeconds: Number(renderSeconds.toFixed(1)),
    secondsPerFrame: Number((renderSeconds / frames).toFixed(3)),
    encodeSeconds: Number(encodeSeconds.toFixed(1)),
    mp4Bytes: fs.statSync(mp4).size,
  };
  fs.writeFileSync(path.join(outDir, 'timing.json'), JSON.stringify(timing, null, 2));
  console.log('Timing:', JSON.stringify(timing));
  fs.rmSync(framesDir, { recursive: true, force: true }); // keep output small
} catch (e) {
  failed = true;
  console.error(e.message);
} finally {
  await browser.close();
  server.close();
}
process.exit(failed ? 1 : 0);
