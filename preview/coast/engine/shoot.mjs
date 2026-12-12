// Shoot a frame from the three.js engine build in headless Chrome and save a PNG.
// Usage: node shoot.mjs "<query string>" <out.png> [width] [height]
// Waits for window.__READY__ (set by viewer.html after N rendered frames), then captures.
import { spawn } from 'node:child_process';
import { writeFileSync } from 'node:fs';

const [qs, out, wArg, hArg] = process.argv.slice(2);
const W = parseInt(wArg || '1400', 10), H = parseInt(hArg || '800', 10);
const PORT = 9222 + Math.floor(Math.random() * 400);
const URL = `http://127.0.0.1:8123/engine/viewer.html?${qs}&w=${W}&h=${H}`;

const chrome = spawn('google-chrome', [
  '--headless=new', '--no-sandbox', '--enable-unsafe-swiftshader',
  '--disable-dev-shm-usage', '--hide-scrollbars',
  `--remote-debugging-port=${PORT}`, `--window-size=${W},${H}`, 'about:blank',
], { stdio: ['ignore', 'ignore', 'pipe'] });
let chromeErr = '';
chrome.stderr.on('data', (d) => { chromeErr += d.toString(); });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function targets() {
  const r = await fetch(`http://127.0.0.1:${PORT}/json/list`);
  return r.json();
}

async function main() {
  let list = null;
  for (let i = 0; i < 60; i++) {
    try { list = await targets(); if (list.length) break; } catch { /* not up yet */ }
    await sleep(250);
  }
  if (!list) throw new Error('chrome devtools never came up');
  const page = list.find((t) => t.type === 'page');
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  let id = 0; const pending = new Map();
  ws.addEventListener('message', (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
    if (m.method === 'Runtime.consoleAPICalled') {
      const txt = (m.params.args || []).map((a) => a.value ?? a.description ?? '').join(' ');
      console.log('PAGE:', txt);
    }
  });
  await new Promise((r) => ws.addEventListener('open', r));
  const send = (method, params = {}) => new Promise((res) => {
    const mid = ++id; pending.set(mid, res);
    ws.send(JSON.stringify({ id: mid, method, params }));
  });

  await send('Runtime.enable');
  await send('Page.enable');
  await send('Emulation.setDeviceMetricsOverride', { width: W, height: H, deviceScaleFactor: 1, mobile: false });
  await send('Page.navigate', { url: URL });

  let ready = false, last = '';
  for (let i = 0; i < 400; i++) {           // up to ~200 s
    await sleep(500);
    const r = await send('Runtime.evaluate', {
      expression: 'JSON.stringify({r: !!window.__READY__, t: document.title})',
      returnByValue: true,
    });
    const v = r?.result?.result?.value;
    if (v && v !== last) { last = v; console.log('STATE:', v); }
    if (v && v.includes('"r":true')) { ready = true; break; }
    if (v && v.includes('LOAD ERROR')) throw new Error('page reported a load error');
  }
  if (!ready) throw new Error('page never became ready');
  await sleep(400);
  const shot = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false });
  const data = shot?.result?.data;
  if (!data) throw new Error('no screenshot data');
  writeFileSync(out, Buffer.from(data, 'base64'));
  console.log('WROTE', out, Buffer.from(data, 'base64').length, 'bytes');
  ws.close();
}

main().then(() => { chrome.kill('SIGKILL'); process.exit(0); })
  .catch((e) => { console.log('FAIL', e.message); console.log(chromeErr.split('\n').filter(l => !l.includes('dbus')).slice(-6).join('\n')); chrome.kill('SIGKILL'); process.exit(1); });
