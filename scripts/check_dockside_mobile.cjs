#!/usr/bin/env node
/**
 * Dockside mobile viewport regression check (read-only).
 *
 * Usage:
 *   node scripts/check_dockside_mobile.cjs [https://sailingsa.co.za/]
 *
 * Uses Chrome DevTools Protocol with true mobile device-metric emulation.
 * Chromium's --window-size=390,844 alone is NOT a mobile viewport: Chrome
 * may keep a wider layout viewport while cropping the PNG to 390px.
 * No dependencies, no screenshot uploads, no mutations of the target site.
 */
'use strict';
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');

const target = process.argv[2] || 'https://sailingsa.co.za/';
const chromePath = process.env.CHROME_PATH ||
    ['/opt/chromium/chrome', '/usr/bin/chromium', '/usr/bin/google-chrome']
      .find(p => fs.existsSync(p));
if (!chromePath) { console.error('FAIL: Chromium binary not found. Set CHROME_PATH.'); process.exit(2); }

const sleep = t => new Promise(r => setTimeout(r,t));
const CHROME_ARGS = [
  '--headless=new', '--no-sandbox', '--disable-setuid-sandbox',
  '--disable-gpu', '--disable-dev-shm-usage', '--disable-extensions',
  '--remote-debugging-port=0', '--remote-allow-origins=*',
];

function launchChrome() {
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'dockside-cdp-'));
  const errPath = path.join(profile, 'chrome.err');
  const errFd = fs.openSync(errPath, 'w');
  const browser = spawn(chromePath, CHROME_ARGS.concat([
    '--user-data-dir=' + profile, 'about:blank',
  ]), { stdio: ['ignore', 'ignore', errFd] });
  try { fs.closeSync(errFd); } catch (e) {}
  return { browser, profile, errPath };
}

function chromeStderr(errPath) {
  try {
    return fs.readFileSync(errPath, 'utf8').trim().replace(/\s+/g, ' ').slice(0, 400);
  } catch (e) {
    return '';
  }
}

async function waitForCdp(browser, profile, errPath) {
  let endpoint;
  for (let i = 0; i < 80; i++) {
    if (browser.exitCode != null) {
      throw new Error(
        'Chromium exited ' + browser.exitCode +
        (chromeStderr(errPath) ? ': ' + chromeStderr(errPath) : '')
      );
    }
    try {
      const port = fs.readFileSync(path.join(profile, 'DevToolsActivePort'), 'utf8').split('\n')[0];
      const tabs = await (await fetch('http://127.0.0.1:' + port + '/json')).json();
      endpoint = tabs.find(x => x.type === 'page')?.webSocketDebuggerUrl;
      if (endpoint) return endpoint;
    } catch (e) {}
    await sleep(150);
  }
  throw new Error(
    'Chromium CDP startup failed' +
    (chromeStderr(errPath) ? ': ' + chromeStderr(errPath) : '')
  );
}

let browser;
let profile;
let ws;
let count = 0;
const pending = new Map();
async function rpc(method, params={}) {
  const id = ++count;
  return await new Promise((resolve,reject)=>{
    const timeout=setTimeout(()=>{pending.delete(id);reject(new Error(method+' timed out'));},10000);
    pending.set(id, v=>{clearTimeout(timeout);resolve(v);});
    ws.send(JSON.stringify({id,method,params}));
  });
}
async function run(){
  let lastErr;
  for (let attempt = 1; attempt <= 3; attempt++) {
    const launched = launchChrome();
    browser = launched.browser;
    profile = launched.profile;
    try {
      const endpoint = await waitForCdp(browser, profile, launched.errPath);
      ws = new WebSocket(endpoint);
      await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject; });
      lastErr = null;
      break;
    } catch (e) {
      lastErr = e;
      try { if (browser.exitCode == null) browser.kill('SIGKILL'); } catch (k) {}
      try { fs.rmSync(profile, { recursive: true, force: true, maxRetries: 12, retryDelay: 100 }); } catch (r) {}
      browser = null;
      profile = null;
      ws = null;
      if (attempt < 3) await sleep(400 * attempt);
    }
  }
  if (lastErr) throw lastErr;
  ws.onmessage=e=>{
    const msg=JSON.parse(e.data);
    if(msg.id && pending.has(msg.id)){pending.get(msg.id)(msg);pending.delete(msg.id);}
  };
  let failed=false;
  // Load once and wait for API-fed discussion content. Repeated navigation
  // can trigger request delays and gives false negatives on empty threads.
  await rpc('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
  await rpc('Page.navigate',{url:target});
  let loaded=false;
  for(let attempt=0;attempt<45;attempt++){
    const check=await rpc('Runtime.evaluate',{expression:"document.querySelectorAll('#dockside-landing .dockside-body').length",returnByValue:true});
    if(Number(check.result?.result?.value)>0){loaded=true;break;}
    await sleep(200);
  }
  if(!loaded)throw new Error('Dockside discussion did not load within 9 seconds');
  for(const [width,height] of [[320,740],[360,780],[390,844],[430,932],[844,390]]){
    await rpc('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:true});
    await sleep(350);
    const result=await rpc('Runtime.evaluate',{returnByValue:true,expression:`(()=>{
      const card=document.querySelector('#dockside-landing');
      const r=card?.getBoundingClientRect();
      const nodes=card ? [...card.querySelectorAll('*')].filter(e=>{
        const b=e.getBoundingClientRect(),s=getComputedStyle(e);
        return b.width>0&&b.height>0&&s.visibility!=='hidden'&&b.right>Math.min(innerWidth,r.right)+1;
      }) : [];
      return {
        viewport:innerWidth, documentWidth:document.documentElement.scrollWidth,
        cardExists:!!card, cardRight:r?.right??null,
        textCount:card?.querySelectorAll('.dockside-body').length??0,
        clampedTexts:[...(card?.querySelectorAll('.dockside-body')||[])].filter(e=>{
          const css=getComputedStyle(e),clamp=css.webkitLineClamp;
          return (clamp!=='none'&&clamp!=='unset'&&clamp!=='0') ||
            css.textOverflow==='ellipsis' || e.scrollHeight>e.clientHeight+1;
        }).length,
        newestNav:(()=>{
          const p=document.getElementById('landing-roundup-prev');
          const n=document.getElementById('landing-roundup-next');
          return !!p&&!!n&&p.hidden&&!n.hidden&&!n.disabled&&n.getBoundingClientRect().width>0;
        })(),
        overflowCount:nodes.length,
        overflowing:nodes.slice(0,4).map(n=>n.className)
      };
    })()`});
    const d=result.result?.result?.value;
    const ok=d?.cardExists && d.textCount>0 && d.viewport===width &&
      d.documentWidth<=width && d.cardRight<=width+1 && d.overflowCount===0 &&
      d.clampedTexts===0 && d.newestNav;
    if(!ok) failed=true;
    console.log((ok?'PASS':'FAIL')+' '+width+'x'+height+' '+JSON.stringify(d));
  }
  if(failed)process.exitCode=1;
}
run().catch(e=>{console.error('FAIL:',e.message);process.exitCode=1;})
.finally(async()=>{
  try{ws?.close()}catch(e){}
  if(browser.exitCode===null){
    const exited=new Promise(resolve=>browser.once('exit',resolve));
    browser.kill('SIGTERM');
    await Promise.race([exited,sleep(1500)]);
  }
  try{fs.rmSync(profile,{recursive:true,force:true,maxRetries:12,retryDelay:100});}
  catch(e){console.warn('WARN: browser profile cleanup failed:',e.message);}
});
