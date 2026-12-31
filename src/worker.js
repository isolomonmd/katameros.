// Katameros with the Fathers: prayer-reminder push service.
// Static files are served from ./public; this Worker handles /api/push/* and a cron
// (every 5 minutes) that sends Web Push notifications at each subscriber's chosen hours.
import { DurableObject } from 'cloudflare:workers';

const REM = {
  readings: { time: '07:00', title: '📖 Today\'s readings', body: 'The Katameros readings, the Synaxarium and the words of the Fathers are ready.', url: '/#today' },
  prime:    { time: '06:00', title: '🕯 Prime · 6:00 AM', body: 'The Resurrection of Christ, the true Light. Tap to pray or listen.', url: '/?hour=prime#agpeya' },
  terce:    { time: '09:00', title: '🕯 Terce · 9:00 AM', body: 'Christ before Pilate, His Ascension and the descent of the Holy Spirit. Tap to pray or listen.', url: '/?hour=terce#agpeya' },
  sext:     { time: '12:00', title: '🕯 Sext · 12:00 PM', body: 'The Crucifixion of our Lord. Tap to pray or listen.', url: '/?hour=sext#agpeya' },
  none:     { time: '15:00', title: '🕯 None · 3:00 PM', body: 'The death of Christ on the Cross. Tap to pray or listen.', url: '/?hour=none#agpeya' },
  vespers:  { time: '18:00', title: '🕯 Vespers · 6:00 PM', body: 'The taking down of Christ\'s body from the Cross. Tap to pray or listen.', url: '/?hour=vespers#agpeya' },
  compline: { time: '21:00', title: '🕯 Compline · 9:00 PM', body: 'The burial of Christ and the Last Judgment. Tap to pray or listen.', url: '/?hour=compline#agpeya' },
  veil:     { time: '22:00', title: '🕯 The Veil · 10:00 PM', body: 'Repentance and self-examination before sleep. Tap to pray or listen.', url: '/?hour=veil#agpeya' },
  midnight: { time: '00:00', title: '🕯 Midnight · 12:00 AM', body: 'Watching for the Lord\'s coming, like the wise virgins. Tap to pray or listen.', url: '/?hour=midnight#agpeya' },
};

// ---------- small helpers ----------
const te = new TextEncoder();
const b64u = buf => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const unb64u = s => { s = s.replace(/-/g, '+').replace(/_/g, '/'); while (s.length % 4) s += '='; return Uint8Array.from(atob(s), c => c.charCodeAt(0)); };
const cat = (...a) => { const n = a.reduce((x, y) => x + y.length, 0), o = new Uint8Array(n); let p = 0; for (const x of a) { o.set(x, p); p += x.length; } return o; };
const json = (o, s = 200) => new Response(JSON.stringify(o), { status: s, headers: { 'content-type': 'application/json', 'cache-control': 'no-store' } });
async function hkdf(salt, ikm, info, len) {
  const k = await crypto.subtle.importKey('raw', ikm, 'HKDF', false, ['deriveBits']);
  return new Uint8Array(await crypto.subtle.deriveBits({ name: 'HKDF', hash: 'SHA-256', salt, info }, k, len * 8));
}

// RFC 8291 (aes128gcm) payload encryption.
export async function encryptPayload(sub, text) {
  const uaPub = unb64u(sub.keys.p256dh), auth = unb64u(sub.keys.auth);
  const eph = await crypto.subtle.generateKey({ name: 'ECDH', namedCurve: 'P-256' }, true, ['deriveBits']);
  const asPub = new Uint8Array(await crypto.subtle.exportKey('raw', eph.publicKey));
  const uaKey = await crypto.subtle.importKey('raw', uaPub, { name: 'ECDH', namedCurve: 'P-256' }, false, []);
  const shared = new Uint8Array(await crypto.subtle.deriveBits({ name: 'ECDH', public: uaKey }, eph.privateKey, 256));
  const ikm = await hkdf(auth, shared, cat(te.encode('WebPush: info\0'), uaPub, asPub), 32);
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const cek = await hkdf(salt, ikm, te.encode('Content-Encoding: aes128gcm\0'), 16);
  const nonce = await hkdf(salt, ikm, te.encode('Content-Encoding: nonce\0'), 12);
  const key = await crypto.subtle.importKey('raw', cek, 'AES-GCM', false, ['encrypt']);
  const ct = new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv: nonce }, key, cat(te.encode(text), new Uint8Array([2]))));
  const rs = new Uint8Array([0, 0, 16, 0]); // record size 4096
  return cat(salt, rs, new Uint8Array([asPub.length]), asPub, ct);
}

async function vapidHeader(endpoint, vapid) {
  const aud = new URL(endpoint).origin;
  const h = b64u(te.encode(JSON.stringify({ typ: 'JWT', alg: 'ES256' })));
  const p = b64u(te.encode(JSON.stringify({ aud, exp: Math.floor(Date.now() / 1000) + 12 * 3600, sub: 'mailto:isolomonmd@users.noreply.github.com' })));
  const key = await crypto.subtle.importKey('jwk', vapid.priv, { name: 'ECDSA', namedCurve: 'P-256' }, false, ['sign']);
  const sig = await crypto.subtle.sign({ name: 'ECDSA', hash: 'SHA-256' }, key, te.encode(`${h}.${p}`));
  return `vapid t=${h}.${p}.${b64u(sig)}, k=${vapid.pub}`;
}

let LAST = null;
async function sendPush(sub, msg, vapid) {
  const body = await encryptPayload(sub, JSON.stringify(msg));
  const r = await fetch(sub.endpoint, {
    method: 'POST', body,
    headers: { 'Content-Encoding': 'aes128gcm', 'Content-Type': 'application/octet-stream', TTL: '3600', Urgency: 'high', Authorization: await vapidHeader(sub.endpoint, vapid) },
  });
  LAST = { status: r.status, host: new URL(sub.endpoint).host, at: new Date().toISOString(), info: r.ok ? '' : (await r.text()).slice(0, 300) };
  return r.status;
}

function localParts(tz, d = new Date()) {
  let f;
  try { f = new Intl.DateTimeFormat('en-CA', { timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }); }
  catch (e) { f = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Chicago', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }); }
  const o = Object.fromEntries(f.formatToParts(d).map(x => [x.type, x.value]));
  return { date: `${o.year}-${o.month}-${o.day}`, mins: (+o.hour % 24) * 60 + +o.minute };
}
const toMins = t => { const [h, m] = t.split(':').map(Number); return h * 60 + m; };

// ---------- storage (one Durable Object holds all subscriptions) ----------
export class Reminders extends DurableObject {
  async vapid() {
    let v = await this.ctx.storage.get('vapid');
    if (!v) {
      const k = await crypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, true, ['sign', 'verify']);
      v = { priv: await crypto.subtle.exportKey('jwk', k.privateKey), pub: b64u(await crypto.subtle.exportKey('raw', k.publicKey)) };
      await this.ctx.storage.put('vapid', v);
    }
    return v;
  }
  async idFor(endpoint) { return 's:' + b64u(await crypto.subtle.digest('SHA-256', te.encode(endpoint))).slice(0, 32); }
  async subscribe(sub, prefs) {
    const kinds = (prefs.kinds || []).filter(k => REM[k]);
    const id = await this.idFor(sub.endpoint), old = await this.ctx.storage.get(id);
    await this.ctx.storage.put(id, { sub, kinds, tz: String(prefs.tz || 'America/Chicago').slice(0, 60), sent: old ? old.sent : {}, since: old ? old.since : Date.now() });
    return { ok: true, kinds };
  }
  async renew(sub, old) {
    let prev = null;
    if (old && old.endpoint) { const oid = await this.idFor(old.endpoint); prev = await this.ctx.storage.get(oid); if (prev) await this.ctx.storage.delete(oid); }
    const kinds = prev ? prev.kinds : Object.keys(REM).filter(k => k !== 'midnight');
    return this.subscribe(sub, { kinds, tz: prev ? prev.tz : 'America/Chicago' });
  }
  async unsubscribe(endpoint) { await this.ctx.storage.delete(await this.idFor(endpoint)); return { ok: true }; }
  async status(endpoint) { const s = await this.ctx.storage.get(await this.idFor(endpoint)); return s ? { on: true, kinds: s.kinds } : { on: false }; }
  async log(kind) { if (LAST) { const l = (await this.ctx.storage.get('log')) || []; l.unshift({ kind, ...LAST }); await this.ctx.storage.put('log', l.slice(0, 20)); LAST = null; } }
  async debug() {
    const all = await this.ctx.storage.list({ prefix: 's:' });
    return { subscribers: [...all.values()].map(s => ({ host: new URL(s.sub.endpoint).host, kinds: s.kinds, tz: s.tz, sent: s.sent })), log: (await this.ctx.storage.get('log')) || [], lastTick: await this.ctx.storage.get('lastTick') };
  }
  async test(endpoint) {
    const id = await this.idFor(endpoint), s = await this.ctx.storage.get(id);
    if (!s) { LAST = { status: 0, host: new URL(endpoint).host, at: new Date().toISOString(), info: 'test asked, but this phone is not on the list' }; await this.log('test'); return { ok: false, error: 'not subscribed' }; }
    const st = await sendPush(s.sub, { title: '🕯 Katameros reminders are on', body: 'This is how your prayer reminders will look. Tap to open the Agpeya.', url: '/#agpeya', tag: 'katameros-test' }, await this.vapid()).catch(e => { LAST = { status: 0, host: new URL(endpoint).host, at: new Date().toISOString(), info: 'error: ' + (e && e.stack || e) }; return 0; });
    await this.log('test');
    if (st === 404 || st === 410) await this.ctx.storage.delete(id);
    return { ok: st >= 200 && st < 300, status: st };
  }
  async tick() {
    await this.ctx.storage.put('lastTick', new Date().toISOString());
    const vapid = await this.vapid(), all = await this.ctx.storage.list({ prefix: 's:' });
    let sent = 0;
    for (const [id, s] of all) {
      const now = localParts(s.tz);
      let changed = false;
      for (const k of s.kinds) {
        const due = toMins(REM[k].time), late = (now.mins - due + 1440) % 1440;
        if (late > 20) continue;                  // only within 20 minutes after the hour
        if (s.sent[k] === now.date) continue;     // once a day
        const st = await sendPush(s.sub, { title: REM[k].title, body: REM[k].body, url: REM[k].url, tag: 'katameros-' + (k === 'readings' ? 'readings' : 'agpeya') }, vapid).catch(e => { LAST = { status: 0, host: new URL(s.sub.endpoint).host, at: new Date().toISOString(), info: 'error: ' + (e && e.stack || e) }; return 0; });
        await this.log(k);
        if (st === 404 || st === 410) { await this.ctx.storage.delete(id); changed = false; break; }
        if (st >= 200 && st < 300) { s.sent[k] = now.date; changed = true; sent++; }
      }
      if (changed) await this.ctx.storage.put(id, s);
    }
    return sent;
  }
}

const stub = env => env.REMINDERS.get(env.REMINDERS.idFromName('main'));

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (!url.pathname.startsWith('/api/push/')) return env.ASSETS.fetch(req);
    const s = stub(env), what = url.pathname.slice('/api/push/'.length);
    try {
      if (what === 'key' && req.method === 'GET') return json({ key: (await s.vapid()).pub });
      if (what === 'debug' && req.method === 'GET') return json(await s.debug());
      if (req.method !== 'POST') return json({ error: 'method' }, 405);
      const b = await req.json();
      if (!b || !b.subscription || typeof b.subscription.endpoint !== 'string' || !/^https:\/\//.test(b.subscription.endpoint) || !b.subscription.keys) return json({ error: 'bad subscription' }, 400);
      if (what === 'subscribe') return json(await s.subscribe(b.subscription, b.prefs || {}));
      if (what === 'renew') return json(await s.renew(b.subscription, b.old));
      if (what === 'unsubscribe') return json(await s.unsubscribe(b.subscription.endpoint));
      if (what === 'status') return json(await s.status(b.subscription.endpoint));
      if (what === 'test') return json(await s.test(b.subscription.endpoint));
      return json({ error: 'not found' }, 404);
    } catch (e) { return json({ error: String(e && e.message || e) }, 500); }
  },
  async scheduled(evt, env, ctx) { ctx.waitUntil(stub(env).tick()); },
};
