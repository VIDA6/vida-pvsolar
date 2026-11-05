import {api} from './api-client.js';
import {logout} from './auth-api.js';
import {flushStage3Transfer} from './stage3-bridge.js';
import {conversationIdForSend, releaseInvalidConversation} from './conversation-state.js';

const state = {
  collapsed: window.innerWidth < 801,
  conversations: [],
  messages: [],
  activeId: sessionStorage.getItem('vidaConversationId') || '',
  createdId: '',
  listReady: false,
  draft: '',
  pendingId: '',
  pendingText: '',
  busy: false,
  error: null,
  llm: null,
  booted: false,
  loaded: false,
  focusComposer: false,
};

let context = null;
let root = null;
let composing = false;

const SUGGESTIONS = [
  ['Design a 50 kW solar PV system.', 'یک سامانه خورشیدی ۵۰ کیلوواتی طراحی کن.'],
  ['Size a battery for 40 kWh and 8 hours of autonomy.', 'ظرفیت باتری ۴۰ کیلووات‌ساعت با ۸ ساعت خوداتکایی را حساب کن.'],
  ['Estimate annual yield for a 100 kWp array.', 'تولید سالانه یک سامانه ۱۰۰ کیلووات‌پیک را برآورد کن.'],
  ['What is the difference between monocrystalline and polycrystalline modules?', 'تفاوت پنل مونوکریستال و پلی‌کریستال چیست؟'],
];

function textOf(pair) {
  return context.lang() === 'fa' ? pair[1] : pair[0];
}

function rememberConversation(id) {
  state.activeId = id || '';
  if (state.activeId) sessionStorage.setItem('vidaConversationId', state.activeId);
  else sessionStorage.removeItem('vidaConversationId');
}

function usableConversationId() {
  return conversationIdForSend({
    storedId: state.activeId,
    conversations: state.conversations,
    listReady: state.listReady,
    createdId: state.createdId,
  });
}

function forgetStoredConversation() {
  rememberConversation('');
  state.createdId = '';
  state.messages = [];
}

function forgetConversation() {
  forgetStoredConversation();
  state.pendingId = '';
  state.pendingText = '';
}

function turnIdFor(text) {
  if (state.pendingId && state.pendingText === text) return state.pendingId;
  const id = (crypto.randomUUID && crypto.randomUUID()) || `turn-${Date.now()}`;
  state.pendingId = id;
  state.pendingText = text;
  return id;
}

function renderMarkdown(source) {
  const esc = context.esc;
  const escaped = esc(String(source || '').replace(/\r\n/g, '\n'));
  const fences = [];
  let text = escaped.replace(/```([^\n`]*)\n([\s\S]*?)```/g, (_, lang, code) => {
    fences.push(`<pre class="vida-code" dir="ltr" tabindex="0"><code>${code}</code></pre>`);
    return `@@FENCE${fences.length - 1}@@`;
  });
  text = text.replace(/`([^`\n]+)`/g, '<code dir="ltr">$1</code>');
  text = text.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  const lines = text.split('\n');
  const html = [];
  let index = 0;
  while (index < lines.length) {
    const line = lines[index];
    if (!line.trim()) {
      index += 1;
      continue;
    }
    if (/^\|.+\|$/.test(line.trim()) && index + 1 < lines.length && /^\|?\s*:?-{3,}/.test(lines[index + 1])) {
      const rows = [];
      while (index < lines.length && lines[index].includes('|')) {
        rows.push(lines[index]);
        index += 1;
      }
      const cells = (row) => row.split('|').slice(1, -1).map((cell) => cell.trim());
      const head = cells(rows[0]);
      const body = rows.slice(2).map(cells);
      html.push(`<div class="table-scroll"><table><thead><tr>${head.map((cell) => `<th>${cell}</th>`).join('')}</tr></thead><tbody>${
        body.map((row) => `<tr>${row.map((cell) => `<td>${cell}</td>`).join('')}</tr>`).join('')
      }</tbody></table></div>`);
      continue;
    }
    if (/^\s*[-*]\s+/.test(line)) {
      const items = [];
      while (index < lines.length && /^\s*[-*]\s+/.test(lines[index])) {
        items.push(lines[index].replace(/^\s*[-*]\s+/, ''));
        index += 1;
      }
      html.push(`<ul>${items.map((item) => `<li>${item}</li>`).join('')}</ul>`);
      continue;
    }
    const paragraph = [line];
    index += 1;
    while (index < lines.length && lines[index].trim() && !/^\s*[-*]\s+/.test(lines[index]) && !/^\|.+\|$/.test(lines[index].trim())) {
      paragraph.push(lines[index]);
      index += 1;
    }
    html.push(`<p dir="auto">${paragraph.join('<br>')}</p>`);
  }
  return html.join('').replace(/@@FENCE(\d+)@@/g, (_, number) => fences[Number(number)] || '');
}

function resultTable(meta) {
  const rows = Array.isArray(meta && meta.tables) ? meta.tables : [];
  if (!rows.length) return '';
  const esc = context.esc;
  const t = context.t;
  return `<div class="table-scroll"><table><thead><tr><th>${t('Parameter', 'پارامتر')}</th><th>${t('Value', 'مقدار')}</th></tr></thead><tbody>${
    rows.map((row) => `<tr><td dir="auto">${esc(row.parameter)}</td><td dir="ltr">${esc(row.value)}</td></tr>`).join('')
  }</tbody></table></div>`;
}

function resultChart(meta) {
  const chart = meta && meta.charts;
  if (!chart || !Array.isArray(chart.points) || chart.points.length < 2) return '';
  const esc = context.esc;
  const max = Math.max(...chart.points.map((point) => Number(point.value) || 0), 1);
  return `<div class="chart" role="img" aria-label="${esc(chart.title || 'chart')}">${chart.points.map((point) => {
    const height = Math.max(8, Math.round((Number(point.value) / max) * 100));
    return `<div class="bar" style="height:${height}%" title="${esc(point.label)}: ${esc(point.value)}"><label>${esc(point.label)}</label></div>`;
  }).join('')}</div>`;
}

function inputList(meta) {
  const inputs = meta && meta.collected_inputs;
  if (!inputs || typeof inputs !== 'object') return '';
  const entries = Object.entries(inputs).filter(([, value]) => value !== null && value !== '');
  if (!entries.length) return '';
  const esc = context.esc;
  const t = context.t;
  return `<details class="vida-inputs" open><summary>${t('Inputs used', 'ورودی‌های مؤثر')}</summary><dl>${
    entries.map(([key, value]) => `<dt dir="ltr">${esc(key)}</dt><dd dir="ltr">${esc(typeof value === 'object' ? JSON.stringify(value) : value)}</dd>`).join('')
  }</dl></details>`;
}

function badge(meta, role) {
  if (role !== 'assistant') return '';
  const t = context.t;
  const mode = meta && meta.mode;
  const status = meta && meta.result_status;
  let label = meta && meta.llm_used
    ? t('Conversational reply', 'پاسخ گفتگویی')
    : t('Conversational reply, no language model', 'پاسخ گفتگویی، بدون مدل زبانی');
  if (mode === 'clarification') label = t('Inputs required before a tool runs', 'پیش از اجرای ابزار ورودی لازم است');
  if (mode === 'engineering_result') {
    label = status
      ? t(`VIDA engine result: ${status}`, `نتیجه موتور ویدا: ${status}`)
      : t('VIDA engine result', 'نتیجه موتور ویدا');
  }
  return `<span class="vida-badge">${label}</span>`;
}

function messageView(message, index) {
  const esc = context.esc;
  const t = context.t;
  const meta = message.meta || {};
  if (message.role === 'user') {
    return `<article class="message user" dir="auto"><p class="plain">${esc(message.content)}</p></article>`;
  }
  const report = meta.analysis_id
    ? `<p><a href="/panel/api/analyses/${esc(meta.analysis_id)}/report">${t('Download the saved report', 'دریافت گزارش ذخیره‌شده')}</a></p>`
    : '';
  return `<article class="message assistant" dir="auto">
    <div class="answer-head"><img class="mini-logo" src="/assets/vida-logo.png" alt=""><b>VIDA</b>${badge(meta, 'assistant')}
      <button type="button" data-vida="copy" data-index="${index}" aria-label="${t('Copy reply', 'کپی پاسخ')}">${t('Copy', 'کپی')}</button>
    </div>
    <div class="vida-md">${renderMarkdown(message.content)}</div>
    ${inputList(meta)}
    ${resultTable(meta)}
    ${resultChart(meta)}
    ${report}
  </article>`;
}

function errorView() {
  if (!state.error) return '';
  const t = context.t;
  const code = state.error.code || '';
  const actionable = code === 'SUBSCRIPTION_REQUIRED' || code === 'QUOTA_EXHAUSTED';
  const guidance = code === 'QUOTA_EXHAUSTED'
    ? t('The tool quota for this period is finished. A chat without a tool run does not use that quota.', 'سهمیه اجرای ابزار در این دوره تمام شده است. گفتگوی بدون اجرای ابزار از این سهمیه کم نمی‌کند.')
    : code === 'SUBSCRIPTION_REQUIRED'
      ? t('An active subscription is required before a connected tool can run.', 'برای اجرای ابزار متصل، اشتراک فعال لازم است.')
      : code === 'TURN_IN_PROGRESS'
        ? t('The same request is still processing. Retry uses the same attempt and does not start a second one.', 'همان درخواست هنوز در حال پردازش است. تلاش مجدد همان شناسه را ادامه می‌دهد.')
        : code === 'LLM_TIMEOUT'
          ? t('The language model timed out. No tool ran and this is not a model answer.', 'مهلت مدل تمام شد. ابزاری اجرا نشد و این پاسخ مدل نیست.')
          : code === 'LLM_AUTH_REJECTED'
            ? t('The provider rejected the server API key. The key is not shown. This is not a model answer.', 'ارائه‌دهنده کلید سرور را نپذیرفت. کلید نشان داده نمی‌شود و این پاسخ مدل نیست.')
            : code === 'LLM_MODEL_NOT_FOUND'
              ? t('The configured model is not available on this provider account. This is not a model answer.', 'مدل تنظیم‌شده برای این حساب در دسترس نیست و این پاسخ مدل نیست.')
              : code === 'LLM_ACCOUNT_QUOTA'
                ? t('The provider account has no remaining credit. This is not a VIDA tool-quota charge.', 'اعتبار حساب ارائه‌دهنده تمام شده است. این کسر سهمیه ابزار ویدا نیست.')
                : code === 'LLM_RATE_LIMITED'
                  ? t('The provider is rate-limiting requests. Retry the same attempt shortly.', 'ارائه‌دهنده درخواست‌ها را محدود کرده است. کمی بعد همان تلاش را تکرار کنید.')
                  : code === 'LLM_RESPONSE_INVALID'
                    ? t('The model response could not be processed. No tool ran and quota was not charged. Retry sends this same attempt again.', 'پاسخ مدل قابل پردازش نبود. ابزاری اجرا نشد و سهمیه کم نشد. تلاش مجدد همین شناسه را دوباره می‌فرستد.')
                    : code === 'LLM_RESPONSE_REFUSED'
                      ? t('The model refused to answer. That refusal is not a calculation. Retry sends this same attempt again.', 'مدل از دادن پاسخ خودداری کرد. این خودداری نتیجه محاسبه نیست. تلاش مجدد همین شناسه را دوباره می‌فرستد.')
                      : code === 'LLM_RESPONSE_INCOMPLETE'
                        ? t('The model response was incomplete and could not be processed. No tool ran. Retry sends this same attempt again.', 'پاسخ مدل ناقص بود و قابل پردازش نیست. ابزاری اجرا نشد. تلاش مجدد همین شناسه را دوباره می‌فرستد.')
                        : code === 'LLM_PROVIDER_ERROR' || code === 'LLM_TRANSPORT_ERROR' || code === 'LLM_REQUEST_REJECTED' || code === 'LLM_ACCESS_DENIED' || code === 'LLM_PROVIDER_UNAVAILABLE' || code === 'LLM_NO_OUTPUT'
                          ? t('The language model did not answer. The message above is the provider error, not a calculated result. Retry runs this same attempt again.', 'مدل پاسخ نداد. متن بالا خطای ارائه‌دهنده است، نه نتیجه محاسبه. تلاش مجدد همین شناسه را دوباره اجرا می‌کند.')
                          : code === 'LLM_NOT_CONFIGURED'
                      ? t('No language model is connected. A fixed catalog reply is not a live model answer.', 'مدل زبانی متصل نیست. فهرست ثابت، پاسخ مدل زنده نیست.')
                      : code === 'CONVERSATION_NOT_FOUND'
                        ? t('That saved conversation is not in this account. The stored id was cleared. Retry sends this draft in a new conversation for you and does not open someone else’s chat.', 'این گفتگو در این حساب نیست. شناسهٔ ذخیره‌شده پاک شد. تلاش مجدد همین متن را در گفتگوی جدید همین حساب می‌فرستد و گفتگوی شخص دیگری را باز نمی‌کند.')
                        : t('The message stayed in the composer. Retry uses the same attempt.', 'پیام در کادر ماند. تلاش مجدد همان شناسه را به کار می‌برد.');
  return `<div class="vida-alert" role="alert">
    <p>${context.esc(state.error.message || t('The request failed.', 'درخواست انجام نشد.'))}</p>
    <p>${guidance}</p>
    <button type="button" data-vida="retry">${t('Retry', 'تلاش مجدد')}</button>
    ${actionable ? `<button type="button" data-route="pricing">${t('View plans', 'مشاهده پلن‌ها')}</button>` : ''}
  </div>`;
}

function transcript() {
  const t = context.t;
  if (!state.loaded) return `<p class="muted">${t('Loading conversations…', 'در حال بارگذاری گفتگوها…')}</p>`;
  if (!state.messages.length) {
    return `<div class="welcome">
      <img src="/assets/vida-logo.png" alt="">
      <h1>${t('VIDA AI', 'هوش مصنوعی ویدا')}</h1>
      <p>${t('Ask an engineering question, or start one of the connected calculations. Missing inputs are requested before a tool runs.', 'سؤال مهندسی بپرسید یا یکی از محاسبات متصل را شروع کنید. اگر ورودی کم باشد، پیش از اجرای ابزار پرسیده می‌شود.')}</p>
      <p>${t('Connected tools: system sizing, string layout, battery, yield, financial model, and cable voltage drop.', 'ابزارهای متصل: اندازه‌گذاری سامانه، آرایش رشته، باتری، برآورد تولید، مدل مالی و افت ولتاژ کابل.')}</p>
      <div class="vida-suggestions">${SUGGESTIONS.map((pair, index) => `<button type="button" data-vida="suggest" data-index="${index}">${context.esc(textOf(pair))}</button>`).join('')}</div>
    </div>`;
  }
  return state.messages.map(messageView).join('');
}

function modelNote() {
  const t = context.t;
  if (!state.llm) return '';
  if (state.llm.enabled) {
    const model = state.llm.model ? ` (${state.llm.model})` : '';
    return t(`Server language model is connected${model}.`, `مدل زبانی سرور متصل است${model}.`);
  }
  return t(
    'No server language model is connected. General replies use VIDA’s deterministic orchestrator. Numbers come only from a real tool run.',
    'مدل زبانی روی سرور متصل نیست. پاسخ عمومی از منطق قطعی ویدا می‌آید و عدد قطعی فقط پس از اجرای واقعی ابزار ساخته می‌شود.',
  );
}

function shell() {
  const t = context.t;
  const conversations = state.conversations.map((item) => {
    const selected = item.id === state.activeId ? ' selected' : '';
    return `<button type="button" class="recent${selected}" data-vida="open" data-id="${context.esc(item.id)}" aria-current="${item.id === state.activeId ? 'true' : 'false'}">${context.esc(item.title || t('Conversation', 'گفتگو'))}</button>`;
  }).join('') || `<p class="muted">${t('No saved conversations yet.', 'هنوز گفتگویی ذخیره نشده است.')}</p>`;
  return `<div class="chat-app ${state.collapsed ? 'collapsed' : ''}">
    <aside class="sidebar" id="vida-conversations">
      ${context.brand()}
      <button type="button" class="newchat" data-vida="new">${t('New chat', 'گفتگوی جدید')}</button>
      <div class="side-label">${t('CONVERSATIONS', 'گفتگوها')}</div>
      <div class="vida-history">${conversations}</div>
    </aside>
    <section class="chat-main">
      <div class="chat-top">
        <button type="button" data-vida="sidebar" aria-controls="vida-conversations" aria-expanded="${state.collapsed ? 'false' : 'true'}" aria-label="${t('Conversations', 'گفتگوها')}">☰</button>
        <div class="title">VIDA AI</div>
        <div>
          <button type="button" data-action="language" aria-label="${t('Change language', 'تغییر زبان')}">${t('فا', 'EN')}</button>
          <button type="button" data-action="theme" aria-label="${t('Toggle theme', 'تغییر زمینه')}">${t('Theme', 'زمینه')}</button>
          <button type="button" data-vida="logout">${t('Sign out', 'خروج')}</button>
        </div>
      </div>
      <div class="vida-log" role="log" aria-live="polite" aria-busy="${state.busy ? 'true' : 'false'}">${transcript()}</div>
      <div class="composer-area">
        <p class="vida-status" role="status">${state.busy ? t('VIDA is reading the message. A complete tool request runs once.', 'ویدا در حال خواندن پیام است. درخواست کامل ابزار یک‌بار اجرا می‌شود.') : context.esc(state.error ? '' : modelNote())}</p>
        <form id="vida-composer-form">
          <div class="composer">
            <label class="sr-only" for="vida-composer">${t('Message', 'پیام')}</label>
            <textarea id="vida-composer" class="vida-input" rows="1" dir="auto" autocomplete="off" placeholder="${t('Write a message', 'پیام بنویسید')}"></textarea>
            <div class="composer-tools">
              <span class="fineprint" dir="auto">${t('Enter sends. Shift+Enter adds a line.', 'با Enter پیام ارسال می‌شود. با Shift+Enter خط جدید اضافه می‌شود.')}</span>
              <button type="submit" class="primary" ${state.busy ? 'disabled' : ''} aria-label="${t('Send message', 'ارسال پیام')}">${t('Send', 'ارسال')}</button>
            </div>
          </div>
        </form>
        ${errorView()}
      </div>
    </section>
  </div>`;
}

function resizeComposer(field) {
  if (!field) return;
  field.style.height = 'auto';
  field.style.height = `${Math.min(field.scrollHeight, 180)}px`;
}

function bind() {
  const form = root.querySelector('#vida-composer-form');
  const field = root.querySelector('#vida-composer');
  if (field) {
    field.value = state.draft;
    resizeComposer(field);
    field.addEventListener('input', () => {
      state.draft = field.value;
      resizeComposer(field);
    });
    field.addEventListener('compositionstart', () => { composing = true; });
    field.addEventListener('compositionend', () => { composing = false; });
    field.addEventListener('keydown', (event) => {
      if (event.key !== 'Enter' || event.shiftKey || event.isComposing || composing || event.keyCode === 229) return;
      event.preventDefault();
      submit();
    });
    if (state.focusComposer) field.focus();
  }
  form?.addEventListener('submit', (event) => {
    event.preventDefault();
    submit();
  });
  root.querySelector('.vida-log')?.scrollTo(0, root.querySelector('.vida-log').scrollHeight);
}

function paint() {
  if (!root || !context) return;
  root.innerHTML = shell();
  bind();
}

async function boot() {
  try {
    const [status, list] = await Promise.all([
      api('/panel/api/status'),
      api('/panel/api/conversations'),
    ]);
    state.llm = status.llm || null;
    state.conversations = (list && list.conversations) || [];
    state.listReady = true;
    if (usableConversationId() !== state.activeId) forgetStoredConversation();
    const transferred = await flushStage3Transfer(api);
    if (transferred && transferred.conversation_id) {
      rememberConversation(transferred.conversation_id);
      state.createdId = transferred.conversation_id;
      try {
        await openConversation(transferred.conversation_id, false);
        await refreshList();
      } catch (error) {
        if (!releaseInvalidConversation(error.code)) throw error;
        forgetStoredConversation();
      }
    } else if (state.activeId) {
      try {
        await openConversation(state.activeId, false);
      } catch (error) {
        if (!releaseInvalidConversation(error.code)) throw error;
        forgetStoredConversation();
      }
    }
  } catch (error) {
    state.error = error;
  } finally {
    state.loaded = true;
    paint();
  }
}

async function openConversation(id, collapse = true) {
  const data = await api(`/panel/api/conversations/${id}`);
  rememberConversation(data.id);
  state.messages = data.messages || [];
  state.error = null;
  if (collapse && window.innerWidth < 801) state.collapsed = true;
}

async function refreshList() {
  const list = await api('/panel/api/conversations');
  state.conversations = (list && list.conversations) || [];
}

async function submit(preset) {
  if (state.busy) return;
  const text = (preset !== undefined ? preset : state.draft).trim();
  if (!text) {
    context.toast(context.t('Write a message first.', 'ابتدا پیامی بنویسید.'));
    return;
  }
  if (preset !== undefined) state.draft = text;
  const turnId = turnIdFor(text);
  state.busy = true;
  state.error = null;
  state.focusComposer = false;
  paint();
  try {
    if (!usableConversationId()) {
      if (state.activeId) forgetStoredConversation();
      const created = await api('/panel/api/conversations', {
        method: 'POST',
        mutate: true,
        body: {title: text.slice(0, 80)},
      });
      if (!created || !created.id) {
        const missing = new Error('Conversation was not created.');
        missing.code = 'CONVERSATION_NOT_FOUND';
        throw missing;
      }
      rememberConversation(created.id);
      state.createdId = created.id;
    }
    const data = await api('/panel/api/chat', {
      method: 'POST',
      mutate: true,
      body: {
        content: text,
        conversation_id: state.activeId,
        client_turn_id: turnId,
        language: context.lang(),
      },
    });
    state.messages = (data.conversation && data.conversation.messages) || state.messages;
    state.draft = '';
    state.pendingId = '';
    state.pendingText = '';
    state.error = null;
    await refreshList();
  } catch (error) {
    state.error = error;
    if (releaseInvalidConversation(error.code)) forgetConversation();
    if (error.status === 401) context.go('login');
  } finally {
    state.busy = false;
    state.focusComposer = true;
    paint();
  }
}

function onClick(event) {
  const button = event.target.closest('[data-vida]');
  if (!button || !root.contains(button)) return;
  const action = button.dataset.vida;
  if (action === 'sidebar') {
    state.collapsed = !state.collapsed;
    paint();
  } else if (action === 'new') {
    forgetConversation();
    state.error = null;
    state.focusComposer = true;
    if (window.innerWidth < 801) state.collapsed = true;
    paint();
  } else if (action === 'open') {
    openConversation(button.dataset.id).then(paint).catch((error) => {
      if (releaseInvalidConversation(error.code)) forgetConversation();
      state.error = error;
      paint();
    });
  } else if (action === 'suggest') {
    submit(textOf(SUGGESTIONS[Number(button.dataset.index)]));
  } else if (action === 'retry') {
    submit();
  } else if (action === 'logout') {
    logout().finally(() => {
      forgetConversation();
      state.error = null;
      context.go('login');
    });
  } else if (action === 'copy') {
    const value = state.messages[Number(button.dataset.index)]?.content || '';
    navigator.clipboard?.writeText(value).then(
      () => context.toast(context.t('Reply copied.', 'پاسخ کپی شد.')),
      () => context.toast(context.t('Copy is unavailable in this browser.', 'کپی در این مرورگر در دسترس نیست.')),
    );
  }
}

export function mountVidaChat(next) {
  context = next;
  root = document.getElementById('vida-chat-root');
  if (!root) return;
  if (window.innerWidth < 801) state.collapsed = true;
  if (!window.__vidaChatResize) {
    window.__vidaChatResize = true;
    let wide = window.innerWidth >= 801;
    window.addEventListener('resize', () => {
      const stillWide = window.innerWidth >= 801;
      if (wide && !stillWide) {
        state.collapsed = true;
        paint();
      }
      wide = stillWide;
    });
  }
  if (root.dataset.bound !== '1') {
    root.dataset.bound = '1';
    root.addEventListener('click', onClick);
  }
  window.__vidaChatPrefill = (text) => {
    state.draft = text || '';
    state.focusComposer = true;
    paint();
  };
  window.__vidaChatRetry = () => submit();
  window.__vidaChatCollapse = (mode) => {
    if (mode === 'toggle') state.collapsed = !state.collapsed;
    else if (!state.collapsed) state.collapsed = true;
    else return;
    paint();
  };
  paint();
  if (!state.booted) {
    state.booted = true;
    boot();
  }
}
