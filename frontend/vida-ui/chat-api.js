import {api, isSignedIn} from './api-client.js';

let activeConversationId = sessionStorage.getItem('vidaConversationId') || '';

export function currentConversationId() {
  return activeConversationId;
}

export function clearConversation() {
  activeConversationId = '';
  sessionStorage.removeItem('vidaConversationId');
}

function mapToolSelection(value, t) {
  if (!value || value === t('Auto tool', 'انتخاب خودکار')) return null;
  if (value === 'Solar PV') return 'system_sizing';
  if (value === 'BESS') return 'bess_sizing';
  if (value === t('Economics', 'اقتصاد')) return 'financial_model';
  return null;
}

export async function sendChatMessage(text, {toolLabel, language, t} = {}) {
  if (!isSignedIn()) {
    const error = new Error('AUTH_REQUIRED');
    error.code = 'AUTH_REQUIRED';
    throw error;
  }
  const preferred = mapToolSelection(toolLabel, t || ((en) => en));
  activeConversationId = sessionStorage.getItem('vidaConversationId') || '';
  const payload = {
    content: text,
    conversation_id: activeConversationId || null,
    title: text.slice(0, 80),
    language: language || null,
    tool: preferred,
  };
  let data;
  try {
    data = await api('/panel/api/chat', {method: 'POST', mutate: true, body: payload});
  } catch (error) {
    if (error && error.code === 'CONVERSATION_NOT_FOUND') clearConversation();
    throw error;
  }
  const conversation = data.conversation || data;
  if (conversation && conversation.id) {
    activeConversationId = conversation.id;
    sessionStorage.setItem('vidaConversationId', activeConversationId);
  }
  return data;
}

export async function listConversations() {
  return api('/panel/api/conversations');
}

export async function listTools() {
  return api('/panel/api/engineering/tools');
}

export function renderOrchestrationHtml(orchestration, {t, esc}) {
  if (!orchestration) return '';
  const message = esc(orchestration.assistant_message || '');
  const paragraphs = message.split('\n').filter(Boolean).map((line) => `<p>${line}</p>`).join('');
  let extras = '';
  if (Array.isArray(orchestration.tables) && orchestration.tables.length) {
    extras += `<div class="table-scroll"><table><thead><tr><th>${t('Parameter', 'پارامتر')}</th><th>${t('Value', 'مقدار')}</th></tr></thead><tbody>${
      orchestration.tables.map((row) => `<tr><td>${esc(row.parameter)}</td><td>${esc(row.value)}</td></tr>`).join('')
    }</tbody></table></div>`;
  }
  if (orchestration.charts && Array.isArray(orchestration.charts.points)) {
    const max = Math.max(...orchestration.charts.points.map((p) => Number(p.value) || 0), 1);
    extras += `<div class="chart" role="img">${orchestration.charts.points.map((p) => {
      const height = Math.max(8, Math.round((Number(p.value) / max) * 100));
      return `<div class="bar" style="height:${height}%" title="${esc(p.label)}: ${esc(p.value)}"><label>${esc(p.label)}</label></div>`;
    }).join('')}</div>`;
  }
  if (orchestration.needs_clarification) {
    return `<div class="answer-head"><img class="mini-logo" src="/assets/vida-logo.png" alt=""> <b>VIDA AI</b></div>${paragraphs}${extras}`;
  }
  if (orchestration.mode === 'engineering_result') {
    return `<div class="answer-head"><img class="mini-logo" src="/assets/vida-logo.png" alt=""> <b>VIDA AI</b><span class="demo-tag">${t('Live engineering result', 'نتیجه مهندسی واقعی')}</span></div>${paragraphs}${extras}`;
  }
  return `<div class="answer-head"><img class="mini-logo" src="/assets/vida-logo.png" alt=""> <b>VIDA AI</b></div>${paragraphs}${extras}`;
}
