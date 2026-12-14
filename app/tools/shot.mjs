// Screenshot a page of the app once it says it is ready (<html data-state="ready">).
// node app/tools/shot.mjs <url> <out.png> [width] [height] [timeoutSec]
// EVAL='js' runs in the page once it is ready (scroll, click…), SETTLE=ms waits before the shot.
// Uses headless Chromium on the GPU (ANGLE/OpenGL) through the DevTools protocol.
import { spawn } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const [url, out, w = '1600', h = '900', limit = '120'] = process.argv.slice(2);
if (!url || !out) { console.error('usage: shot.mjs <url> <out.png> [w] [h] [timeout]'); process.exit(2); }
const profile = mkdtempSync(join(tmpdir(), 'shot-'));
const port = 9300 + Math.floor(Math.random() * 500);
const chrome = spawn(process.env.CHROMIUM || 'chromium', [
  '--headless=new', '--use-angle=gl', '--ignore-gpu-blocklist', `--user-data-dir=${profile}`,
  '--no-first-run', '--no-default-browser-check', `--remote-debugging-port=${port}`,
  `--window-size=${w},${h}`, 'about:blank',
], { stdio: 'ignore' });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const done = (code) => { chrome.kill(); setTimeout(() => { try { rmSync(profile, { recursive: true, force: true }); } catch {} process.exit(code); }, 300); };

let target;
for (let i = 0; i < 100 && !target; i++) {
  await sleep(100);
  try { target = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find((t) => t.type === 'page'); } catch {}
}
if (!target) { console.error('no chromium'); done(1); }
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener('open', r));
let id = 0;
const pending = new Map();
ws.addEventListener('message', (e) => {
  const m = JSON.parse(e.data);
  if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') console.error('console:', m.params.args.map((a) => a.value ?? a.description).join(' '));
  if (m.method === 'Runtime.exceptionThrown') console.error('exception:', m.params.exceptionDetails.exception?.description);
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
});
const send = (method, params = {}) => new Promise((r) => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
await send('Runtime.enable');
await send('Emulation.setDeviceMetricsOverride', { width: +w, height: +h, deviceScaleFactor: 1, mobile: false });
await send('Page.navigate', { url });
const t0 = Date.now();
let state = '';
while (Date.now() - t0 < +limit * 1000) {
  await sleep(250);
  state = (await send('Runtime.evaluate', { expression: 'document.documentElement.dataset.state', returnByValue: true })).result?.result?.value || '';
  if (/^(ready|error)/.test(state)) break;
}
if (process.env.EVAL && state === 'ready') {
  const r = await send('Runtime.evaluate', { expression: process.env.EVAL, awaitPromise: true, replMode: true, returnByValue: true });
  if (r.result?.exceptionDetails) console.error('eval:', r.result.exceptionDetails.exception?.description);
  else if (r.result?.result?.value !== undefined) console.log('eval:', JSON.stringify(r.result.result.value));
}
await sleep(+(process.env.SETTLE || 800));
const shot = await send('Page.captureScreenshot', { format: 'png' });
writeFileSync(out, Buffer.from(shot.result.data, 'base64'));
console.log(state, `${((Date.now() - t0) / 1000).toFixed(1)}s`);
done(state === 'ready' ? 0 : 1);
