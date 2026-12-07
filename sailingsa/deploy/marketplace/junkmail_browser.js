/* One Chrome session that can pass the Junk Mail Cloudflare check. */
const { spawn } = require('child_process');
const http = require('http');
const fs = require('fs');
const os = require('os');
const path = require('path');
const net = require('net');

function freeDisplay() {
  for (let n = 110; n < 160; n++) {
    if (!fs.existsSync('/tmp/.X11-unix/X' + n)) return ':' + n;
  }
  throw new Error('no free Xvfb display');
}

const display = freeDisplay();
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'jm-browser-'));
let xvfb = null;
let chrome = null;

function sleep(ms) { return new Promise((r) => setTimeout(r, ms)); }
function freePort() {
  return new Promise((resolve, reject) => {
    const s = net.createServer();
    s.once('error', reject);
    s.listen(0, '127.0.0.1', () => {
      const p = s.address().port;
      s.close(() => resolve(p));
    });
  });
}
function get(port, pth) {
  return new Promise((resolve, reject) => {
    http.get({ host: '127.0.0.1', port, path: pth }, (res) => {
      let d = '';
      res.on('data', (c) => { d += c; });
      res.on('end', () => resolve(d));
    }).on('error', reject);
  });
}
function shutdown(code) {
  try { if (chrome) chrome.kill('SIGKILL'); } catch (_) {}
  try { if (xvfb) xvfb.kill('SIGKILL'); } catch (_) {}
  try { fs.rmSync(profile, { recursive: true, force: true }); } catch (_) {}
  process.exit(code);
}
process.on('SIGTERM', () => shutdown(0));
process.on('SIGINT', () => shutdown(0));

(async () => {
  const port = await freePort();
  xvfb = spawn('Xvfb', [display, '-screen', '0', '1366x900x24', '-ac'], { stdio: 'ignore' });
  await sleep(300);
  chrome = spawn('google-chrome', [
    '--no-sandbox', '--disable-dev-shm-usage', '--no-first-run', '--disable-extensions', '--disable-crash-reporter',
    '--user-data-dir=' + profile,
    '--remote-debugging-port=' + port,
    '--window-size=1366,900',
    'about:blank',
  ], { env: { ...process.env, DISPLAY: display, HOME: profile, XDG_CONFIG_HOME: profile + '/config', XDG_CACHE_HOME: profile + '/cache' }, stdio: 'ignore' });
  let version = null;
  for (let i = 0; i < 40; i++) {
    try { version = JSON.parse(await get(port, '/json/version')); break; } catch (_) { await sleep(250); }
  }
  if (!version) throw new Error('chrome did not open a debugger');
  const list = JSON.parse(await get(port, '/json/list'));
  const page = list.find((t) => t.type === 'page');
  if (!page) throw new Error('chrome has no page');
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  let seq = 0;
  const pending = new Map();
  ws.addEventListener('message', (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg); pending.delete(msg.id); }
  });
  const send = (method, params = {}) => new Promise((resolve) => {
    const id = ++seq;
    pending.set(id, resolve);
    ws.send(JSON.stringify({ id, method, params }));
  });
  await new Promise((r) => ws.addEventListener('open', r));
  await send('Page.enable');
  async function load(url) {
    await send('Page.navigate', { url });
    let info = { title: '', text: 0 };
    for (let i = 0; i < 70; i++) {
      await sleep(800);
      const r = await send('Runtime.evaluate', {
        expression: `(()=>{const title=document.title||''; const text=document.body?document.body.innerText.length:0; const cards=document.querySelectorAll('a.card-image-link').length; const product=!!document.querySelector('script[type="application/ld+json"]'); return JSON.stringify({title,text,cards,product});})()`,
        returnByValue: true,
      });
      info = JSON.parse(r.result?.result?.value || '{}');
      if (info.title && !/just a moment/i.test(info.title) && (info.cards >= 5 || (info.product && info.text > 800) || info.text > 2200)) break;
    }
    if (!info.title || /just a moment/i.test(info.title) || !(info.cards >= 5 || (info.product && info.text > 800) || info.text > 2200)) {
      return { url, error: 'Junk Mail page did not finish loading ' + JSON.stringify(info) };
    }
    const body = await send('Runtime.evaluate', { expression: 'document.documentElement.outerHTML', returnByValue: true });
    const href = await send('Runtime.evaluate', { expression: 'location.href', returnByValue: true });
    return { url, final: href.result?.result?.value || url, html: body.result?.result?.value || '' };
  }
  const readline = require('readline');
  const rl = readline.createInterface({ input: process.stdin });
  for await (const line of rl) {
    const url = String(line || '').trim();
    if (!url) continue;
    let msg;
    try { msg = await load(url); }
    catch (e) { msg = { url, error: String(e.message || e) }; }
    process.stdout.write(JSON.stringify(msg) + '\n');
  }
  shutdown(0);
})().catch((e) => {
  process.stderr.write(String(e && e.stack || e) + '\n');
  shutdown(1);
});
