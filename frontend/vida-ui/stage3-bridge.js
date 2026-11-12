// User-initiated, nonce-bound transfer from SolarSanj. No project data in URLs.
export const STAGE3_ORIGIN = 'https://solarsanj.ir';
export const STAGE3_ORIGINS = new Set([STAGE3_ORIGIN, 'https://www.solarsanj.ir']);
export const STAGE3_STORAGE_KEY = 'vidaStage3Transfer';
export const TRANSFER_SCHEMA = 'solarsanj.project.v1';
export const TRANSFER_TTL = 10 * 60 * 1000;
const MAX_BYTES = 100000;
let flushing = null;

export function stage3PayloadFromMessage(origin, data) {
  if (!STAGE3_ORIGINS.has(origin) || !data || data.type !== 'vida-stage3-transfer') return null;
  const p = data.payload;
  if (!p || p.schema !== TRANSFER_SCHEMA || !/^[a-f0-9]{32}$/.test(p.transfer_id || '')) return null;
  if (!p.step1 || !p.step2 || !p.step3?.summary || !Array.isArray(p.step3.items)) return null;
  const payload = {schema: p.schema, transfer_id: p.transfer_id, step1: p.step1, step2: p.step2, step3: p.step3};
  try { if (new TextEncoder().encode(JSON.stringify(payload)).length > MAX_BYTES) return null; }
  catch { return null; }
  return payload;
}

// Kept as a pure validator/storage helper; the receiver below checks source+nonce first.
export function rememberStage3Transfer(storage, origin, data, now = Date.now()) {
  const payload = stage3PayloadFromMessage(origin, data);
  if (!payload) return false;
  storage.setItem(STAGE3_STORAGE_KEY, JSON.stringify({payload, expires_at: now + TRANSFER_TTL, account_id: null}));
  return true;
}

export function installStage3Receiver(win, {onReceived = () => {}, onError = () => {}} = {}) {
  const match = /^#solarsanj-transfer=([a-f0-9]{32})$/.exec(win.location.hash);
  if (!match || !win.opener) return () => {};
  const nonce = match[1], opener = win.opener;
  // Only the random handshake nonce was present. Remove it before any login redirect.
  win.history.replaceState(null, '', win.location.pathname + win.location.search);
  let attempts = 0, timer;
  const cleanup = () => { win.clearInterval(timer); win.removeEventListener('message', receive); };
  function receive(event) {
    if (event.source !== opener || !STAGE3_ORIGINS.has(event.origin) || event.data?.nonce !== nonce) return;
    try {
      if (!rememberStage3Transfer(win.sessionStorage, event.origin, event.data)) return;
      opener.postMessage({type: 'vida-stage3-received', nonce}, event.origin);
      cleanup();
      win.opener = null;
      onReceived();
    } catch {
      cleanup();
      onError('اطلاعات پروژه در این مرورگر ذخیره نشد؛ دسترسی به ذخیره‌سازی مرورگر را بررسی و انتقال را دوباره شروع کنید.');
    }
  }
  const ready = () => {
    for (const origin of STAGE3_ORIGINS) opener.postMessage({type: 'vida-stage3-ready', nonce}, origin);
    if (++attempts >= 60) { cleanup(); win.opener = null; onError('اطلاعات سولارسنج دریافت نشد؛ از مرحلهٔ ۳ دوباره انتقال را شروع کنید.'); }
  };
  win.addEventListener('message', receive);
  timer = win.setInterval(ready, 500);
  ready();
  return cleanup;
}

export async function flushStage3Transfer(api, storage = sessionStorage, now = Date.now()) {
  if (flushing) return flushing;
  flushing = (async () => {
    let pending;
    try { const raw = storage.getItem(STAGE3_STORAGE_KEY); if (!raw) return null; pending = JSON.parse(raw); }
    catch { storage.removeItem(STAGE3_STORAGE_KEY); return null; }
    if (!pending?.payload || !Number.isFinite(pending.expires_at) || pending.expires_at <= now) {
      storage.removeItem(STAGE3_STORAGE_KEY);
      throw Object.assign(new Error('مهلت انتقال پروژه تمام شد؛ از مرحلهٔ ۳ سولارسنج دوباره شروع کنید.'), {code: 'SOLARSANJ_TRANSFER_EXPIRED'});
    }
    // Bind to the verified current account, never a user id supplied by SolarSanj.
    const session = await api('/panel/api/session');
    const id = session?.user?.id;
    if (!id) throw Object.assign(new Error('برای دریافت پروژه وارد حساب شوید.'), {status: 401});
    if (pending.account_id && pending.account_id !== id) {
      storage.removeItem(STAGE3_STORAGE_KEY);
      throw Object.assign(new Error('حساب دریافت‌کننده تغییر کرده است؛ انتقال را از سولارسنج دوباره شروع کنید.'), {code: 'SOLARSANJ_ACCOUNT_CHANGED'});
    }
    pending.account_id = id;
    storage.setItem(STAGE3_STORAGE_KEY, JSON.stringify(pending));
    const result = await api('/panel/api/solarsanj/project-transfer', {
      method: 'POST', mutate: true, body: {...pending.payload, account_id: id},
    });
    if (!result?.conversation_id || !result?.project_id) throw new Error('پاسخ دریافت پروژه کامل نبود؛ دوباره تلاش کنید.');
    storage.removeItem(STAGE3_STORAGE_KEY);
    return result;
  })();
  try { return await flushing; }
  finally { flushing = null; }
}
