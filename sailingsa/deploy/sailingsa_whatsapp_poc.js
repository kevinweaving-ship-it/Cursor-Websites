'use strict';
/**
 * Live copy: /opt/sailingsa-whatsapp-poc/poc.js (systemd sailingsa-whatsapp-poc.service).
 * LID group ciphertext (RSA mirror class etc.): recoverCiphertextGroup() on empty upserts.
 *
 * Arial WhatsApp alert PoC — Baileys 6.7.24, isolated under /opt/arial-whatsapp-poc/.
 * One outbound function: sendAlert(number, text). No inbound handling, no auto-replies, no contacts, no bulk.
 *
 * Control API (loopback only, bearer token):
 *   GET  /health          -> session state: UP | DEGRADED | DOWN | REAUTH_REQUIRED | CONNECTING
 *   GET  /qr.png          -> current login QR (only while REAUTH_REQUIRED / pairing)
 *   POST /send {number,text} -> sendAlert; returns message id + ack as observed within ACK_WAIT_MS
 *   GET  /events          -> last 200 lifecycle/ack events
 */
const fs = require('fs');
const path = require('path');
const http = require('http');
const pino = require('pino');
const QR = require('qrcode');
const { Boom } = require('@hapi/boom');
const {
  default: makeWASocket, useMultiFileAuthState, DisconnectReason, fetchLatestBaileysVersion,
  fetchLatestWaWebVersion, Browsers, jidNormalizedUser,
} = require('@whiskeysockets/baileys');
const { archiveGroupMessage, archiveDirectMedia, archiveHistoryBatch, listParticipatingGroups } = require('./event_group_archive');
const { prepareWAMessageMedia, generateWAMessageFromContent, proto } = require('@whiskeysockets/baileys');

const ROOT = __dirname;
const STATE_DIR = path.join(ROOT, 'state');
const AUTH_DIR = path.join(STATE_DIR, 'auth');
const HEALTH = path.join(STATE_DIR, 'health.json');
const QR_PNG = path.join(STATE_DIR, 'qr.png');
const EVENTS = path.join(STATE_DIR, 'events.jsonl');
const TOKEN = (process.env.WAPOC_TOKEN || '').trim();
const PORT = Number(process.env.WAPOC_PORT || 8009);
const ACK_WAIT_MS = Number(process.env.WAPOC_ACK_WAIT_MS || 15000);
const DEGRADED_AFTER_MS = 90 * 1000;
const ARIAL_API = process.env.ARIAL_API_URL || 'http://127.0.0.1:8003';
const RECIPIENTS = path.join(STATE_DIR, 'recipients.json'); // whitelist for the single inbound command ("POWER")
const CMD_COOLDOWN_MS = 20000;
const PAIR_NUMBER = (process.env.WAPOC_PAIR_NUMBER || '').replace(/[^0-9]/g, ''); // dedicated Arial number -> pairing-code flow instead of QR

fs.mkdirSync(AUTH_DIR, { recursive: true, mode: 0o700 });
fs.chmodSync(STATE_DIR, 0o700);
const log = pino({ level: process.env.WAPOC_LOG || 'info' }, pino.destination({ dest: path.join(STATE_DIR, 'poc.log'), sync: false }));

const st = {
  state: 'CONNECTING', since: Date.now(), connectedAt: 0, lastDisconnect: null, reconnects: 0,
  qr: null, qrAt: 0, me: null, waVersion: null, versionSource: null, lastEventAt: 0, startedAt: Date.now(),
  pairingCode: null, pairingCodeAt: 0, pairingNumber: PAIR_NUMBER || null,
};
const events = [];
const pendingAcks = new Map(); // msgId -> {resolve, acks:[]}
let sock = null;
let stopping = false;
let reconnectTimer = 0;

function event(kind, data) {
  const e = { t: Date.now(), kind, ...(data || {}) };
  events.push(e); if (events.length > 200) events.shift();
  fs.appendFileSync(EVENTS, JSON.stringify(e) + '\n', { mode: 0o600 });
  log.info(e, kind);
}

function setState(state, extra) {
  if (st.state !== state) { event('state', { from: st.state, to: state, ...(extra || {}) }); st.state = state; st.since = Date.now(); }
  writeHealth();
}

function writeHealth() {
  const h = health();
  fs.writeFileSync(HEALTH + '.tmp', JSON.stringify(h, null, 1), { mode: 0o600 });
  fs.renameSync(HEALTH + '.tmp', HEALTH);
}

function health() {
  const now = Date.now();
  let state = st.state;
  if (state === 'CONNECTING' && now - st.since > DEGRADED_AFTER_MS) state = 'DEGRADED';
  return {
    state, since: st.since, uptimeS: Math.round((now - st.startedAt) / 1000), connectedAt: st.connectedAt,
    me: st.me, reconnects: st.reconnects, lastDisconnect: st.lastDisconnect, waVersion: st.waVersion,
    versionSource: st.versionSource, qrAvailable: !!st.qr, qrAgeS: st.qr ? Math.round((now - st.qrAt) / 1000) : null,
    pairingNumber: st.pairingNumber, pairingCode: st.state === 'REAUTH_REQUIRED' ? st.pairingCode : null,
    pairingCodeAgeS: st.pairingCode ? Math.round((now - st.pairingCodeAt) / 1000) : null,
    rssMb: Math.round(process.memoryUsage().rss / 1048576), pid: process.pid, baileys: require('@whiskeysockets/baileys/package.json').version,
    node: process.version,
  };
}

async function readLiveWaWebVersion() {
  try {
    const res = await fetch('https://web.whatsapp.com/sw.js', {
      headers: {
        'user-agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
        'sec-fetch-site': 'none',
      },
    });
    if (!res.ok) throw new Error('sw.js ' + res.status);
    const text = await res.text();
    const m = text.match(/client_revision\\?":\s*(\d+)/) || text.match(/client_revision":(\d+)/);
    if (!m) throw new Error('no client_revision');
    const rev = Number(m[1]);
    if (!rev) throw new Error('bad revision');
    event('version-live', { revision: rev });
    return [2, 3000, rev];
  } catch (e) {
    event('version-fetch-failed', { source: 'wa-web-sw', error: String(e) });
    return null;
  }
}

async function resolveVersion() {
  // 405 client_too_old: live web.whatsapp.com revision first.
  // fetchLatestBaileysVersion() is a repo constant and currently returns 2.3000.1043857760, which WA rejects.
  const fromSw = await readLiveWaWebVersion();
  if (fromSw) return { version: fromSw, source: 'wa-web-sw' };
  try {
    const r = await fetchLatestWaWebVersion({});
    if (r?.version && r.isLatest) return { version: r.version, source: 'wa-web' };
  } catch (e) { event('version-fetch-failed', { source: 'wa-web', error: String(e) }); }
  try {
    const r = await fetchLatestBaileysVersion();
    if (r?.version) return { version: r.version, source: 'baileys-repo' };
  } catch (e) { event('version-fetch-failed', { source: 'baileys-repo', error: String(e) }); }
  return { version: [2, 3000, 1057597896], source: 'pinned-2026-12-06' };
}

// Sent-message store: WhatsApp asks the sender to re-send when a recipient device cannot decrypt (retry receipt).
// Baileys resolves that through getMessage(); returning undefined leaves the recipient on 'Waiting for this message'.
const SENT_STORE_PATH = path.join(STATE_DIR, 'sent_store.json');
const SENT_KEEP_MS = 72 * 3600 * 1000;
const sentStore = new Map();
try { for (const [k, v] of Object.entries(JSON.parse(fs.readFileSync(SENT_STORE_PATH, 'utf8')))) sentStore.set(k, v); } catch {}
let sentStoreTimer = null;
function rememberSent(sent) {
  try {
    const id = sent?.key?.id; if (!id || !sent.message) return;
    sentStore.set(id, { t: Date.now(), message: sent.message });
    const cut = Date.now() - SENT_KEEP_MS;
    for (const [k, v] of sentStore) if (v.t < cut) sentStore.delete(k);
    if (!sentStoreTimer) sentStoreTimer = setTimeout(() => {
      sentStoreTimer = null;
      try { fs.writeFileSync(SENT_STORE_PATH, JSON.stringify(Object.fromEntries(sentStore)), { mode: 0o600 }); } catch (e) { log.warn({ err: e.message }, 'sent store write'); }
    }, 500);
  } catch (e) { log.warn({ err: e.message }, 'rememberSent'); }
}
async function getStoredMessage(key) {
  const rec = sentStore.get(key?.id);
  event('retry-request', { id: key?.id, to: key?.remoteJid, found: !!rec });
  return rec ? rec.message : undefined;
}

async function connect() {
  if (stopping) return;
  if (reconnectTimer) { clearTimeout(reconnectTimer); reconnectTimer = 0; }
  if (sock) {
    try { sock.ev?.removeAllListeners?.(); } catch (_) {}
    try { sock.end?.(undefined); } catch (_) {}
    try { sock.ws?.close?.(); } catch (_) {}
    sock = null;
  }
  const { state, saveCreds } = await useMultiFileAuthState(AUTH_DIR);
  const v = await resolveVersion();
  st.waVersion = v.version || null; st.versionSource = v.source;
  // QR-linked sessions carry creds.me but Baileys only sets creds.registered in the pairing-code flow; either means "have session".
  const haveSession = !!(state.creds.registered || state.creds.me?.id);
  setState(haveSession ? 'CONNECTING' : 'REAUTH_REQUIRED', { haveSession });

  sock = makeWASocket({
    version: v.version, auth: state, logger: log.child({ mod: 'baileys' }),
    browser: ['Ubuntu', 'Chrome', '20.0.04'], printQRInTerminal: false,
    qrTimeout: PAIR_NUMBER ? 300000 : 60000, // pairing code must outlive the human typing it; default 60 s refs killed the socket mid-pairing
    markOnlineOnConnect: false, syncFullHistory: false, generateHighQualityLinkPreview: false,
    fireInitQueries: false,
    shouldSyncHistoryMessage: () => true, // recent chats only; syncFullHistory stays off
    getMessage: getStoredMessage,
  });

  const saveCredsRaw = saveCreds;
  async function saveCredsSafe() {
    const credsPath = path.join(AUTH_DIR, 'creds.json');
    let prev = Buffer.alloc(0);
    try { prev = fs.readFileSync(credsPath); } catch (_) {}
    await saveCredsRaw();
    try {
      const now = fs.readFileSync(credsPath);
      if ((!now || !now.length) && prev.length) {
        fs.writeFileSync(credsPath, prev, { mode: 0o600 });
        log.warn({ prevBytes: prev.length }, 'refused empty creds.json write; restored previous');
        event('creds-guard', { action: 'restore-empty-write', prevBytes: prev.length });
      }
    } catch (e) { log.warn({ err: e.message }, 'creds-guard'); }
    tightenAuthPerms();
  }
  sock.ev.on('creds.update', async () => { await saveCredsSafe(); });
  onInbound(sock);
  sock.ev.on('messaging-history.set', async (data) => {
    const msgs = data.messages || [];
    let allow = new Set();
    try {
      allow = new Set((JSON.parse(fs.readFileSync(path.join(__dirname, 'state', 'event-whatsapp', 'allow.json'), 'utf8')).jids) || []);
    } catch (_) { /* none */ }
    const wanted = msgs.filter((m) => allow.has(String(m?.key?.remoteJid || '')));
    event('history-set', { n: msgs.length, allowed: wanted.length, isLatest: data.isLatest });
    try {
      const r = await archiveHistoryBatch(sock, wanted.length ? wanted : msgs, log);
      event('history-archived', r);
    } catch (e) { event('history-archive-error', { error: String(e) }); }
    let direct = 0;
    const newest = Date.now() - 8 * 24 * 3600 * 1000;
    for (const m of msgs) {
      const ts = Number(m && m.messageTimestamp || 0);
      const ms = ts ? (ts < 1e12 ? ts * 1000 : ts) : 0;
      if (ms && ms < newest) continue;
      try { if (await archiveDirectMedia(sock, m, log)) direct += 1; } catch (eDir) { event('event-archive-error', { error: String(eDir) }); }
    }
    event('history-direct', { direct, n: msgs.length });
  });


  sock.ev.on('connection.update', async (u) => {
    st.lastEventAt = Date.now();
    if (u.qr && !sock.authState.creds.registered && !st.pairingCode) {
      st.qr = u.qr; st.qrAt = Date.now();
      await QR.toFile(QR_PNG, u.qr, { width: 480, margin: 2, errorCorrectionLevel: 'M' });
      fs.chmodSync(QR_PNG, 0o600);
      event('qr', { file: QR_PNG });
      if (PAIR_NUMBER && !sock.authState.creds.me?.id) {
        try {
          const code = await sock.requestPairingCode(PAIR_NUMBER);
          st.pairingCode = code; st.pairingCodeAt = Date.now();
          const shown = String(code).length === 8 ? String(code).slice(0, 4) + '-' + String(code).slice(4) : String(code);
          fs.writeFileSync(path.join(STATE_DIR, 'pair-code.txt'), shown + '\n', { mode: 0o600 });
          setState('REAUTH_REQUIRED', { pairing: 'code-issued', qr: 'written' });
          event('pairing-code', { number: PAIR_NUMBER.slice(0, 4) + '…', code });
        } catch (e) { event('pairing-code-failed', { error: String(e) }); }
      } else {
        setState('REAUTH_REQUIRED', { qr: 'written' });
      }
    }
    if (u.connection === 'open') {
      st.qr = null; st.pairingCode = null; st.connectedAt = Date.now(); st.me = jidNormalizedUser(sock.user?.id || '') || null;
      try { fs.unlinkSync(QR_PNG); } catch (_) { /* none */ }
      try { fs.unlinkSync(path.join(STATE_DIR, 'pair-code.txt')); } catch (_) { /* none */ }
      st.reconnects = 0;
      setState('UP', { me: st.me });
    }
    if (u.connection === 'close') {
      const err = u.lastDisconnect?.error;
      const code = (err instanceof Boom ? err.output?.statusCode : err?.output?.statusCode) || 0;
      const reason = Object.keys(DisconnectReason).find((k) => DisconnectReason[k] === code) || 'unknown';
      st.lastDisconnect = { at: Date.now(), code, reason, message: err?.message || String(err || '') };
      event('disconnect', st.lastDisconnect);
      st.pairingCode = null; // a new socket gets a new code
      for (const [, p] of pendingAcks) p.resolve({ error: 'disconnected' });
      pendingAcks.clear();
      if (code === DisconnectReason.loggedOut || code === 401) {
        // UNATTENDED SAFE: never wipe/rename auth automatically. Phone may be offline.
        setState('REAUTH_REQUIRED', { reason, hold: true });
        event('auth-hold', { code, reason, message: 'creds preserved; no auto re-pair' });
        writeHealth();
        return;
      }
      if (stopping) return;
      setState('DOWN', { reason });
      st.reconnects += 1;
      if (code === 440 || reason === 'connectionReplaced') {
        setState('DEGRADED', { reason: 'connectionReplaced', hold: true });
        event('conflict-hold', { code, reason, attempt: st.reconnects, message: 'not fighting other linked client' });
        const delay = 30 * 60 * 1000;
        event('reconnect-scheduled', { inMs: delay, attempt: st.reconnects, code, reason });
        if (reconnectTimer) clearTimeout(reconnectTimer);
        reconnectTimer = setTimeout(() => { reconnectTimer = 0; connect(); }, delay);
        writeHealth();
        return;
      }
      let delay = Math.min(60000, 2000 * Math.pow(2, Math.min(5, st.reconnects - 1)));
      event('reconnect-scheduled', { inMs: delay, attempt: st.reconnects, code, reason });
      if (reconnectTimer) clearTimeout(reconnectTimer);
      reconnectTimer = setTimeout(() => { reconnectTimer = 0; connect(); }, delay);
    }
    writeHealth();
  });

  // Delivery receipts for our own messages: status 2=server ack, 3=delivered, 4=read (WAMessageStatus).
  sock.ev.on('messages.update', (ups) => {
    for (const { key, update } of ups) {
      if (!key?.fromMe || update?.status == null) continue;
      const name = { 0: 'ERROR', 1: 'PENDING', 2: 'SERVER_ACK', 3: 'DELIVERY_ACK', 4: 'READ', 5: 'PLAYED' }[update.status] || String(update.status);
      event('ack', { id: key.id, to: key.remoteJid, status: update.status, name });
      const p = pendingAcks.get(key.id);
      if (p) { p.acks.push({ t: Date.now(), status: update.status, name }); if (update.status >= 3) p.resolve({ acks: p.acks }); }
    }
  });
}

// ------------------------------------------------------------------ inbound: one whitelisted keyword only
function whitelist() {
  try {
    const r = JSON.parse(fs.readFileSync(RECIPIENTS, 'utf8'));
    return Object.entries(r).filter(([k]) => k !== 'linked_account').map(([, v]) => String(v).replace(/[^0-9]/g, ''));
  } catch (_) { return []; }
}

function digitsOf(jid) { return String(jid || '').split('@')[0].split(':')[0].replace(/[^0-9]/g, ''); }

function senderNumber(key) {
  // WhatsApp now addresses many chats by LID; check every phone-number field Baileys exposes on the key.
  const cands = [key.remoteJid, key.remoteJidAlt, key.senderPn, key.participantPn, key.participant].map(digitsOf).filter(Boolean);
  const wl = whitelist();
  return cands.find((d) => wl.includes(d)) || null;
}

function getJson(url) {
  return new Promise((resolve, reject) => {
    http.get(url, { timeout: 6000 }, (res) => {
      let raw = ''; res.on('data', (c) => { raw += c; }); res.on('end', () => { try { resolve(JSON.parse(raw)); } catch (e) { reject(e); } });
    }).on('error', reject).on('timeout', function () { this.destroy(new Error('timeout')); });
  });
}

async function powerReply() {
  const when = new Date().toLocaleString('en-GB', { timeZone: 'Africa/Johannesburg', day: '2-digit', month: 'short', year: '2-digit', hour: '2-digit', minute: '2-digit' }).replace(',', ' ·');
  let lines = [`Hansekop ${when}`];
  try {
    const p = await getJson(`${ARIAL_API}/api/arial/tuya/probe?device_id=bf90676b1341ecb34dse39`);
    if (p.deviceOk) {
      const m = {}; for (const r of p.status || []) m[r.code] = r.value;
      lines.push(`POWER ${(m.cur_voltage / 100).toFixed(0)}V`, `AMPS ${(m.cur_current / 1000).toFixed(2)}A`, `WATTS ${(m.cur_power / 100).toFixed(0)} W`);
      if (typeof m.meter_since_restore_kwh === 'number') lines.push(`${m.meter_since_restore_kwh.toFixed(1)} kWh since restore`);
    } else {
      lines.push(`Meter NO LINK (${p.tuyaMsg || 'no fresh reading'})`);
    }
  } catch (e) { lines.push(`Meter unavailable (${e.message})`); }
  try {
    const a = await getJson(`${ARIAL_API}/api/arial/activity`);
    const ac = a && a.power ? a.power.acOk : null;
    lines.push(ac === false ? 'A/C FAILURE (alarm on battery)' : 'Power OK');
  } catch (_) { /* leave out */ }
  lines.push('https://sailingsa.co.za/arial/');
  return lines.join('\n');
}

const lastCmdAt = new Map();
const ALLOW_JSON = path.join(ROOT, 'state', 'event-whatsapp', 'allow.json');
let allowCache = { t: 0, jids: new Set() };
function allowedGroupJids() {
  const now = Date.now();
  if (now - allowCache.t < 15000) return allowCache.jids;
  try {
    const a = JSON.parse(fs.readFileSync(ALLOW_JSON, 'utf8'));
    allowCache = { t: now, jids: new Set(a.jids || []) };
  } catch (_) {
    allowCache.t = now;
  }
  return allowCache.jids;
}

function messageHasBody(m) {
  const inner = m && m.message;
  if (!inner) return false;
  return !!(inner.conversation || inner.extendedTextMessage || inner.imageMessage || inner.videoMessage
    || inner.audioMessage || inner.documentMessage || inner.stickerMessage || inner.ptvMessage
    || inner.documentWithCaptionMessage || inner.ephemeralMessage || inner.viewOnceMessage
    || inner.viewOnceMessageV2 || inner.viewOnceMessageV2Extension);
}

const cipherRecover = new Map();
let recoverLockUntil = 0;
async function recoverCiphertextGroup(sock, m) {
  const jid = String((m && m.key && m.key.remoteJid) || '');
  if (!jid.endsWith('@g.us') || (m.key && m.key.fromMe)) return;
  if (!allowedGroupJids().has(jid)) return;
  if (messageHasBody(m)) return;
  if (typeof sock.requestPlaceholderResend !== 'function') return;
  const id = String((m.key && m.key.id) || '');
  if (!id) return;
  const now = Date.now();
  const prev = cipherRecover.get(id) || { n: 0, last: 0 };
  if (prev.n >= 3 || now - prev.last < 20000) return;
  if (now < recoverLockUntil) return;
  recoverLockUntil = now + 2500;
  cipherRecover.set(id, { n: prev.n + 1, last: now });
  const key = { remoteJid: jid, fromMe: !!(m.key && m.key.fromMe), id };
  if (m.key.participant) key.participant = m.key.participant;
  const ts = Number(m.messageTimestamp || 0);
  const tsMs = ts ? (ts < 1e12 ? ts * 1000 : ts) : now;
  try {
    const resend = await sock.requestPlaceholderResend(key);
    event('placeholder-resend', { id, jid, n: prev.n + 1, resend: String(resend || '') });
  } catch (e) {
    event('placeholder-resend-error', { id, error: String(e.message || e) });
  }
  try {
    const op = await sock.fetchMessageHistory(40, key, tsMs);
    event('cipher-history', { id, jid, op: String(op || '') });
  } catch (e) {
    event('cipher-history-error', { id, error: String(e.message || e) });
  }
}

function onInbound(sock) {
  sock.ev.on('messages.upsert', async ({ messages, type }) => {
    event('upsert', { type: type, n: (messages || []).length, ids: (messages || []).slice(0, 8).map(function (m) { return m && m.key && m.key.id; }).filter(Boolean) });
    for (const m of messages || []) {
      try {
        if (!m?.key) continue;
        let archived = false;
        try { archived = await archiveGroupMessage(sock, m, log); } catch (eArch) { event('event-archive-error', { error: String(eArch) }); }
        try { await archiveDirectMedia(sock, m, log); } catch (eDir) { event('event-archive-error', { error: String(eDir) }); }
        if (!archived) {
          try { await recoverCiphertextGroup(sock, m); } catch (eRec) { event('cipher-recover-error', { error: String(eRec) }); }
        }
        event('inbound-seen', { group: String(m.key.remoteJid || '').endsWith('@g.us'), direct: !String(m.key.remoteJid || '').endsWith('@g.us'), fromMe: !!m.key.fromMe });
        if (m.key.fromMe) continue;
        const text = (m.message?.conversation || m.message?.extendedTextMessage?.text || '').trim();
        if (!/^power$/i.test(text)) continue;
        const from = senderNumber(m.key);
        if (!from) { event('inbound-ignored', { reason: 'not whitelisted', key: { remoteJid: m.key.remoteJid, alt: m.key.remoteJidAlt, pn: m.key.senderPn } }); continue; }
        const now = Date.now();
        if (now - (lastCmdAt.get(from) || 0) < CMD_COOLDOWN_MS) { event('inbound-throttled', { from }); continue; }
        lastCmdAt.set(from, now);
        const reply = await powerReply();
        const sent = await sock.sendMessage(m.key.remoteJid, { text: reply }, { quoted: m });
        rememberSent(sent);
        event('inbound-power-reply', { from, to: m.key.remoteJid, id: sent?.key?.id });
      } catch (e) { event('inbound-error', { error: String(e) }); }
    }
  });
}

function tightenAuthPerms() {
  try {
    fs.chmodSync(AUTH_DIR, 0o700);
    for (const f of fs.readdirSync(AUTH_DIR)) fs.chmodSync(path.join(AUTH_DIR, f), 0o600);
  } catch (_) { /* none */ }
}

function toJid(number) {
  const raw = String(number || '').trim();
  if (raw.endsWith('@g.us')) return raw;
  const digits = raw.replace(/[^0-9]/g, '');
  if (digits.length < 9 || digits.length > 15) throw new Error('number must be E.164 digits, e.g. 27821234567');
  return digits + '@s.whatsapp.net';
}

/** The one function this PoC exists to prove. */
async function sendAlert(number, text) {
  if (!sock || st.state !== 'UP') throw new Error('whatsapp not UP (' + health().state + ')');
  const jid = toJid(number);
  const body = String(text || '').trim();
  if (!body || body.length > 4000) throw new Error('text must be 1..4000 chars');
  const t0 = Date.now();
  const sent = await sock.sendMessage(jid, { text: body });
  rememberSent(sent);
  const id = sent?.key?.id;
  event('sent', { id, to: jid, ms: Date.now() - t0, status: sent?.status });
  const acks = await new Promise((resolve) => {
    const p = { resolve, acks: [] };
    if (sent?.status != null) p.acks.push({ t: Date.now(), status: sent.status, name: 'INITIAL' });
    pendingAcks.set(id, p);
    setTimeout(() => { pendingAcks.delete(id); resolve({ acks: p.acks, timeout: true }); }, ACK_WAIT_MS);
  });
  pendingAcks.delete(id);
  return { ok: true, id, to: jid, sendMs: Date.now() - t0, ...acks };
}

/** Image + caption (event card). Same ack handling as sendAlert. */
async function sendImage(number, caption, imageB64) {
  if (!sock || st.state !== 'UP') throw new Error('whatsapp not UP (' + health().state + ')');
  const rawJid = String(number || '').trim();
  const jid = rawJid.endsWith('@g.us') ? rawJid : toJid(rawJid);
  const cap = String(caption || '').trim();
  const img = Buffer.from(String(imageB64 || ''), 'base64');
  if (img.length < 1000 || img.length > 1500000) throw new Error('image must be 1KB..1.5MB');
  if (cap.length > 1024) throw new Error('caption too long');
  const t0 = Date.now();
  const sent = await sock.sendMessage(jid, { image: img, caption: cap, mimetype: 'image/jpeg' });
  rememberSent(sent);
  const id = sent?.key?.id;
  event('sent-image', { id, to: jid, ms: Date.now() - t0, bytes: img.length, status: sent?.status });
  const acks = await new Promise((resolve) => {
    const p = { resolve, acks: [] };
    if (sent?.status != null) p.acks.push({ t: Date.now(), status: sent.status, name: 'INITIAL' });
    pendingAcks.set(id, p);
    setTimeout(() => { pendingAcks.delete(id); resolve({ acks: p.acks, timeout: true }); }, ACK_WAIT_MS);
  });
  pendingAcks.delete(id);
  return { ok: true, id, to: jid, sendMs: Date.now() - t0, image: true, ...acks };
}

/** Clickable graphic card: a link message whose large preview is our rendered JPEG. Tapping it opens the URL. */
async function sendLinkCard(number, url, title, description, imageB64, thumbB64, text) {
  if (!sock || st.state !== 'UP') throw new Error('whatsapp not UP (' + health().state + ')');
  const jid = toJid(number);
  if (!/^https:\/\//.test(String(url || ''))) throw new Error('url must be https');
  const img = Buffer.from(String(imageB64 || ''), 'base64');
  if (img.length < 1000 || img.length > 1500000) throw new Error('image must be 1KB..1.5MB');
  const t0 = Date.now();
  const { imageMessage } = await prepareWAMessageMedia({ image: img }, { upload: sock.waUploadToServer, mediaTypeOverride: 'thumbnail-link', logger: log.child({ mod: 'card' }) });
  const jpegThumbnail = thumbB64 ? Buffer.from(thumbB64, 'base64') : (imageMessage?.jpegThumbnail ? Buffer.from(imageMessage.jpegThumbnail) : undefined);
  const linkPreview = { 'canonical-url': url, 'matched-text': url, title: String(title || ''), description: String(description || ''), jpegThumbnail, highQualityThumbnail: imageMessage };
  const body = String(text || url); if (!body.includes(url)) throw new Error('text must contain url');
  const sent = await sock.sendMessage(jid, { text: body, linkPreview });
  rememberSent(sent);
  const id = sent?.key?.id;
  event('sent-card', { id, to: jid, ms: Date.now() - t0, bytes: img.length, status: sent?.status });
  const acks = await new Promise((resolve) => {
    const p = { resolve, acks: [] };
    if (sent?.status != null) p.acks.push({ t: Date.now(), status: sent.status, name: 'INITIAL' });
    pendingAcks.set(id, p);
    setTimeout(() => { pendingAcks.delete(id); resolve({ acks: p.acks, timeout: true }); }, ACK_WAIT_MS);
  });
  pendingAcks.delete(id);
  return { ok: true, id, to: jid, sendMs: Date.now() - t0, card: true, ...acks };
}

/** EXPERIMENTAL: one interactive message (image header + body + URL buttons). Rendering depends on the WhatsApp client. */
async function sendInteractive(number, imageB64, title, body, footer, buttons) {
  if (!sock || st.state !== 'UP') throw new Error('whatsapp not UP (' + health().state + ')');
  const jid = toJid(number);
  const img = Buffer.from(String(imageB64 || ''), 'base64');
  if (img.length < 1000 || img.length > 1500000) throw new Error('image must be 1KB..1.5MB');
  if (!Array.isArray(buttons) || !buttons.length || buttons.length > 3) throw new Error('1..3 buttons');
  const t0 = Date.now();
  const media = await prepareWAMessageMedia({ image: img }, { upload: sock.waUploadToServer, logger: log.child({ mod: 'card' }) });
  const IM = proto.Message.InteractiveMessage;
  const interactiveMessage = IM.create({
    header: IM.Header.create({ title: String(title || ''), hasMediaAttachment: true, imageMessage: media.imageMessage }),
    body: IM.Body.create({ text: String(body || '') }),
    footer: IM.Footer.create({ text: String(footer || '') }),
    nativeFlowMessage: IM.NativeFlowMessage.create({
      buttons: buttons.map((b) => ({ name: 'cta_url', buttonParamsJson: JSON.stringify({ display_text: String(b.text || 'Open'), url: String(b.url), merchant_url: String(b.url) }) })),
    }),
  });
  const msg = generateWAMessageFromContent(jid, { viewOnceMessage: { message: { messageContextInfo: { deviceListMetadata: {}, deviceListMetadataVersion: 2 }, interactiveMessage } } }, { userJid: sock.user.id });
  await sock.relayMessage(jid, msg.message, { messageId: msg.key.id });
  const id = msg.key.id;
  event('sent-interactive', { id, to: jid, ms: Date.now() - t0, bytes: img.length });
  const acks = await new Promise((resolve) => {
    const p = { resolve, acks: [] };
    pendingAcks.set(id, p);
    setTimeout(() => { pendingAcks.delete(id); resolve({ acks: p.acks, timeout: true }); }, ACK_WAIT_MS);
  });
  pendingAcks.delete(id);
  return { ok: true, id, to: jid, sendMs: Date.now() - t0, interactive: true, ...acks };
}

// ------------------------------------------------------------------ control API
const server = http.createServer(async (req, res) => {
  const send = (code, obj) => { res.writeHead(code, { 'Content-Type': 'application/json' }); res.end(JSON.stringify(obj)); };
  if (!TOKEN || req.headers.authorization !== 'Bearer ' + TOKEN) return send(401, { ok: false, error: 'unauthorized' });
  const url = new URL(req.url, 'http://x');
  try {
    if (req.method === 'GET' && url.pathname === '/health') return send(200, { ok: true, ...health() });
    if (req.method === 'GET' && url.pathname === '/events') return send(200, { ok: true, events });
    if (req.method === 'GET' && url.pathname === '/pairing-code') return send(st.pairingCode ? 200 : 404, { ok: !!st.pairingCode, code: st.pairingCode, ageS: st.pairingCode ? Math.round((Date.now() - st.pairingCodeAt) / 1000) : null, state: health().state });
    if (req.method === 'GET' && url.pathname === '/qr.png') {
      if (!fs.existsSync(QR_PNG)) return send(404, { ok: false, error: 'no qr pending' });
      res.writeHead(200, { 'Content-Type': 'image/png' }); return res.end(fs.readFileSync(QR_PNG));
    }
    if (req.method === 'POST' && url.pathname === '/send') {
      let raw = ''; for await (const c of req) { raw += c; if (raw.length > 65536) throw new Error('body too large'); }
      const b = JSON.parse(raw || '{}');
      return send(200, await sendAlert(b.number, b.text));
    }
    if (req.method === 'POST' && url.pathname === '/send-link-card') {
      let raw = ''; for await (const c of req) { raw += c; if (raw.length > 2200000) throw new Error('body too large'); }
      const b = JSON.parse(raw || '{}');
      return send(200, await sendLinkCard(b.number, b.url, b.title, b.description, b.image, b.thumb, b.text));
    }
    if (req.method === 'POST' && url.pathname === '/send-interactive') {
      let raw = ''; for await (const c of req) { raw += c; if (raw.length > 2200000) throw new Error('body too large'); }
      const b = JSON.parse(raw || '{}');
      return send(200, await sendInteractive(b.number, b.image, b.title, b.body, b.footer, b.buttons));
    }
    if (req.method === 'POST' && url.pathname === '/send-image') {
      let raw = ''; for await (const c of req) { raw += c; if (raw.length > 2200000) throw new Error('body too large'); }
      const b = JSON.parse(raw || '{}');
      return send(200, await sendImage(b.number, b.caption, b.image));
    }

    if (req.method === 'POST' && url.pathname === '/refresh-groups') {
      if (!sock || st.state !== 'UP') throw new Error('whatsapp not UP');
      const groups = await listParticipatingGroups(sock);
      event('event-groups', { n: (groups || []).length, names: (groups || []).map((g) => g.subject).slice(0, 20), via: 'http' });
      return send(200, { ok: true, n: (groups || []).length, names: (groups || []).map((g) => g.subject) });
    }
    if (req.method === 'POST' && url.pathname === '/fetch-group-history') {
      if (!sock || st.state !== 'UP') throw new Error('whatsapp not UP');
      let raw = ''; for await (const c of req) { raw += c; if (raw.length > 4096) throw new Error('body too large'); }
      const b = JSON.parse(raw || '{}');
      const JID = String(b.jid || '120363412636485119@g.us');
      if (!JID.includes('@g.us')) throw new Error('group jid required');
      const id = String(b.id || '').trim();
      const participant = String(b.participant || '').trim();
      const ts = Number(b.ts || 0);
      const count = Math.min(Math.max(Number(b.count || 80), 1), 200);
      try { await sock.presenceSubscribe(JID); } catch (_) { /* none */ }
      try { await sock.groupMetadata(JID); } catch (_) { /* none */ }
      const key = { remoteJid: JID, fromMe: !!b.fromMe, id: id || String(Date.now()) };
      if (participant) key.participant = participant;
      let op = null, err = null, resend = null;
      try {
        op = await sock.fetchMessageHistory(count, key, ts || Date.now());
      } catch (e) { err = String(e.message || e); }
      if (id && typeof sock.requestPlaceholderResend === 'function') {
        try { resend = await sock.requestPlaceholderResend(key); }
        catch (e2) { resend = String(e2.message || e2); }
      }
      event('fetch-group-history', { jid: JID, key, op, err, resend });
      return send(200, { ok: true, jid: JID, key, op, err, resend });
    }
    if (req.method === 'POST' && url.pathname === '/fetch-midmar-history') {
      if (!sock || st.state !== 'UP') throw new Error('whatsapp not UP');
      const JID = '120363430436374375@g.us';
      const keys = [
        { remoteJid: JID, fromMe: false, id: 'AC4466BD0CBCAF767B27527269A40B99', participant: '228917478711430@lid', ts: 1789822349000 },
        { remoteJid: JID, fromMe: false, id: '3B69135B9E39C4A79BB4', participant: '1451833213130:30@lid', ts: 1789810293000 },
        { remoteJid: JID, fromMe: false, id: 'ACF632DDC2F42A0EA18CD2E831677C20', participant: '6223491539056@lid', ts: 1789809534000 },
      ];
      const requested = [];
      for (const k of keys) {
        const key = { remoteJid: k.remoteJid, fromMe: k.fromMe, id: k.id, participant: k.participant };
        try {
          const id = await sock.fetchMessageHistory(80, key, k.ts);
          requested.push({ id: k.id, op: id || true });
        } catch (e) {
          requested.push({ id: k.id, error: String(e.message || e) });
        }
        try {
          if (typeof sock.requestPlaceholderResend === 'function') {
            await sock.requestPlaceholderResend(key);
          }
        } catch (e2) { requested.push({ id: k.id, resend: String(e2.message || e2) }); }
      }
      event('fetch-midmar-history', { requested });
      return send(200, { ok: true, requested });
    }
    return send(404, { ok: false, error: 'not found' });
  } catch (e) { return send(400, { ok: false, error: e.message || String(e) }); }
});

function shutdown(sig) {
  stopping = true; event('shutdown', { sig });
  try { sock?.end?.(new Error('shutdown ' + sig)); } catch (_) { /* none */ }
  server.close(() => process.exit(0));
  setTimeout(() => process.exit(0), 2000);
}
process.on('SIGTERM', () => shutdown('SIGTERM'));
process.on('SIGINT', () => shutdown('SIGINT'));
process.on('unhandledRejection', (e) => event('unhandledRejection', { error: String(e) }));

server.listen(PORT, '127.0.0.1', () => event('control-listening', { port: PORT }));
setInterval(writeHealth, 10000);
connect().catch((e) => { event('connect-failed', { error: String(e) }); setState('DOWN'); setTimeout(connect, 10000); });
