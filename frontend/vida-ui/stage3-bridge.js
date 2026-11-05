// Receives a user-initiated stage-3 transfer from https://solarsanj.ir.
// The calculator page is not in this repository. VIDA cannot read its
// localStorage. Project data, keys, and tokens stay out of the URL.
export const STAGE3_ORIGIN = 'https://solarsanj.ir';
export const STAGE3_STORAGE_KEY = 'vidaStage3Transfer';

export function stage3PayloadFromMessage(origin, data) {
  if (origin !== STAGE3_ORIGIN) return null;
  if (!data || data.type !== 'vida-stage3-transfer' || !data.payload || typeof data.payload !== 'object') return null;
  const payload = data.payload;
  return {
    data_version: typeof payload.data_version === 'string' ? payload.data_version : null,
    summary: payload.summary && typeof payload.summary === 'object' ? payload.summary : null,
    items: Array.isArray(payload.items) ? payload.items : null,
  };
}

export function rememberStage3Transfer(storage, origin, data) {
  const payload = stage3PayloadFromMessage(origin, data);
  if (!payload || !payload.summary) return false;
  storage.setItem(STAGE3_STORAGE_KEY, JSON.stringify(payload));
  return true;
}

export async function flushStage3Transfer(api) {
  let raw = '';
  try {
    raw = sessionStorage.getItem(STAGE3_STORAGE_KEY) || '';
  } catch {
    return null;
  }
  if (!raw) return null;
  let payload = null;
  try {
    payload = JSON.parse(raw);
  } catch {
    sessionStorage.removeItem(STAGE3_STORAGE_KEY);
    return null;
  }
  try {
    let conversationId = sessionStorage.getItem('vidaConversationId') || '';
    if (!conversationId) {
      const created = await api('/panel/api/conversations', {
        method: 'POST',
        mutate: true,
        body: {title: 'سولارسنج مرحله ۳'},
      });
      conversationId = created.id;
      sessionStorage.setItem('vidaConversationId', conversationId);
    }
    const result = await api('/panel/api/solarsanj/stage3', {
      method: 'POST',
      mutate: true,
      body: {...payload, conversation_id: conversationId},
    });
    sessionStorage.removeItem(STAGE3_STORAGE_KEY);
    return result;
  } catch (error) {
    if (error && error.status && error.status !== 401) sessionStorage.removeItem(STAGE3_STORAGE_KEY);
    throw error;
  }
}
