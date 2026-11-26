import {renderLoads,renderViews,mountProjectViews} from './project-views.js';
import {api, csrfToken} from './api-client.js';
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
  webSearch: null,
  files: null,
  file: null,
  uploading: false,
  uploadingImage: false,
  query: '',
  projectQuery: '',
  projects: [],
  projectId: '',
  project: null,
  record: null,
  analyses: [],
  loads: null,
  views: null,
  mapOpen: false,
  mapZoom: 18,
  panelCollapsed: window.innerWidth < 1100,
  activity: '',
  booted: false,
  loaded: false,
  focusComposer: false,
};

let context = null;
let root = null;
let composing = false;
let projectGeneration = 0;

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
  text = text.replace(/\$\$([^$]+)\$\$/g, '<div class="math" dir="ltr">$1</div>');
  text = text.replace(/(^|[^$])\$([^$\n]+)\$/g, '$1<span class="math" dir="ltr">$2</span>');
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

const DONE = {
  search: ['Search finished', 'جست‌وجو انجام شد'],
  file: ['File reading finished', 'خواندن فایل انجام شد'],
  calc: ['Calculation finished', 'محاسبه انجام شد'],
  project_update: ['Load correction saved', 'اصلاح بار ثبت شد'],
  catalog: ['Catalog search finished', 'جست‌وجوی کاتالوگ انجام شد'],
  read: ['Source reading finished', 'خواندن منبع انجام شد'],
};

function activityList(meta) {
  const items = (meta && meta.activities) || [];
  if (!items.length) return '';
  const t = context.t;
  return `<ul class="vida-activities">${items.map((item) => {
    const pair = item === 'calc' && meta.result_status === 'NOT_CHECKED' ? ['Checks incomplete', 'بررسی‌ها کامل نشده‌اند'] : DONE[item];
    return `<li>${pair ? t(pair[0], pair[1]) : context.esc(item)}</li>`;
  }).join('')}</ul>`;
}

function sourceList(meta) {
  const t = context.t;
  const esc = context.esc;
  const web = ((meta && meta.web_sources) || []).filter((item) => item && /^https:\/\//.test(item.url || ''));
  const docs = ((meta && meta.sources) || []).filter((item) => item && item.source);
  const file = meta && meta.file;
  const parts = [];
  if (web.length) {
    parts.push(`<div><b>${t('Web sources', 'منابع وب')}</b><ul>${web.map((item) => `<li><a dir="ltr" href="${esc(item.url)}">${esc(item.title || item.url)}</a></li>`).join('')}</ul></div>`);
  }
  if (docs.length) {
    parts.push(`<div><b>${t('VIDA references', 'مراجع ویدا')}</b><ul>${docs.map((item) => `<li dir="ltr">${esc(item.source)}@${esc(item.version || '')} ${esc(item.title || '')}</li>`).join('')}</ul></div>`);
  }
  if (file && file.filename) {
    const warnings = (file.warnings || []).slice(0, 4).map((item) => esc(item)).join(' ');
    parts.push(`<p>${t('File', 'فایل')}: ${esc(file.filename)} (${esc(file.status || '')}) ${warnings}</p>`);
  }
  return parts.length ? `<div class="vida-sources">${parts.join('')}</div>` : '';
}

function inputList(meta) {
  const inputs = meta && meta.collected_inputs;
  if (!inputs || typeof inputs !== 'object') return '';
  const entries = Object.entries(inputs).filter(([, value]) => value !== null && value !== '');
  if (!entries.length) return '';
  const esc = context.esc;
  const t = context.t;
  return `<details class="vida-inputs"><summary>${t('Inputs used', 'ورودی‌های مؤثر')}</summary><dl>${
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
  if (mode === 'reference_result') label = t('Catalog or source lookup', 'مراجعه به کاتالوگ یا منبع');
  if (mode === 'workflow_result' || mode === 'workflow_plan') label = t('Engineering workflow', 'گردش‌کار مهندسی');
  if (mode === 'engineering_result') {
    label = status
      ? t(`VIDA engine result: ${shownStatus(status)}`, `نتیجه موتور ویدا: ${shownStatus(status)}`)
      : t('VIDA engine result', 'نتیجه موتور ویدا');
  }
  return `<span class="vida-badge">${label}</span>`;
}

const RESULT_COPY = {
  required_discharge_power_kw: ['Required discharge power', 'توان دشارژ موردنیاز؛ تأییدنشده', 'kW'],
  usable_energy_requirement_kwh: ['Required usable energy', 'انرژی قابل‌استفادهٔ موردنیاز', 'kWh'],
  nominal_energy_requirement_kwh: ['Required nominal energy', 'ظرفیت نامی موردنیاز', 'kWh'],
  installed_nominal_energy_kwh: ['Installed nominal energy', 'ظرفیت نامی نصب‌شده', 'kWh'],
  approximate_module_quantity: ['Preliminary module count', 'تعداد مقدماتی ماژول باتری', ''],
  available_continuous_power_kw: ['Available continuous power', 'توان پیوستهٔ قابل تأمین', 'kW'],
  required_dc_kwp: ['Required DC power', 'توان DC موردنیاز', 'kWp'],
  nominal_dc_kwp: ['Nominal DC power', 'توان نامی DC', 'kWp'],
  module_count: ['Module count', 'تعداد ماژول', ''],
  peak_load_kw: ['Peak load', 'بار پیک', 'kW'],
  required_daily_energy_kwh: ['Daily energy', 'انرژی روزانه', 'kWh'],
  annual_energy_kwh: ['Annual energy', 'انرژی سالانه', 'kWh'],
  voltage_drop_v: ['Voltage drop', 'افت ولتاژ', 'V'],
  voltage_drop_fraction: ['Voltage-drop fraction', 'کسری افت ولتاژ', ''],
  power_loss_w: ['Power loss', 'تلفات توان', 'W'],
  status: ['Engine status', 'وضعیت موتور', ''],
};

function resultCard(meta) {
  if (meta && (meta.mode === 'workflow_result' || meta.mode === 'workflow_plan') && meta.workflow) {
    const t = context.t;
    const esc = context.esc;
    const flow = meta.workflow;
    const steps = Array.isArray(flow.steps) ? flow.steps.slice(0, 3) : [];
    const results = steps.map((step, index) => `<section class="vida-workflow-step">
      <b>${esc(index + 1)}. ${esc(step.title || step.tool)}</b>
      ${step.status ? `<span class="vida-badge">${esc(shownStatus(step.status))}</span>` : ''}
      ${step.analysis_id ? `${resultCard({...step, mode: 'engineering_result'})}<p><a href="/panel/api/analyses/${esc(step.analysis_id)}/report">${t('Saved report for this step', 'گزارش ذخیره‌شدهٔ این مرحله')}</a></p>` : `<p>${t('Planned; not executed.', 'برنامه‌ریزی‌شده؛ اجرا نشده است.')}</p>`}
    </section>`).join('');
    return `<section class="vida-card"><b>${t('Workflow', 'گردش‌کار')}</b>${results}
      <details><summary>${t('Execution limits and provenance', 'سقف اجرا و مبنای انتقال داده')}</summary>
      <pre class="vida-code" dir="ltr">${esc(JSON.stringify({limits: flow.limits, elapsed_seconds: flow.elapsed_seconds,
        external_cost_usd: flow.external_cost_usd, provider_calls: flow.provider_calls, cost_scope: flow.cost_scope,
        quota_units_charged: flow.quota_units_charged,
        steps: steps.map(step => ({id: step.id, inputs: step.collected_inputs || step.inputs, sources: step.input_sources}))}, null, 2))}</pre></details></section>`;
  }
  if (!meta || meta.mode !== 'engineering_result') return resultTable(meta);
  const t = context.t;
  const esc = context.esc;
  const rows = Array.isArray(meta.tables) ? meta.tables : [];
  const body = rows.map((row) => {
    const known = RESULT_COPY[row.parameter];
    const label = known ? t(known[0], known[1]) : row.parameter;
    const unit = known ? known[2] : '';
    const value = `${row.value}${unit ? ` ${unit}` : ''}`;
    return `<div class="project-fact"><span>${esc(label)}</span><b dir="ltr">${esc(value)}</b></div>`;
  }).join('');
  const assumptions = (meta.assumptions || []).slice(0, 4).map((item) => `<li>${esc(item)}</li>`).join('');
  const limitations = (meta.limitations || []).slice(0, 4).map((item) => `<li>${esc(item)}</li>`).join('');
  const raw = rows.map((row) => `<div class="project-fact"><span dir="ltr">${esc(row.parameter)}</span><b dir="ltr">${esc(row.value)}</b></div>`).join('');
  return `<section class="vida-card">
    <b>${t('Engineering result', 'نتیجه مهندسی')}</b>
    ${body || `<p>${t('The engine returned no scalar result.', 'موتور مقدار عددی برنگرداند.')}</p>`}
    <details><summary>${t('Technical details and limitations', 'جزئیات فنی، فرض‌ها و محدودیت‌ها')}</summary>
      ${assumptions ? `<p>${t('Assumptions', 'فرض‌ها')}</p><ul>${assumptions}</ul>` : ''}
      ${limitations ? `<p>${t('Limitations', 'محدودیت‌ها')}</p><ul>${limitations}</ul>` : ''}
      ${raw}
    </details>
  </section>`;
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
    ${activityList(meta)}
    ${sourceList(meta)}
    ${inputList(meta)}
    ${resultCard(meta)}
    ${resultChart(meta)}
    ${report}
  </article>`;
}

function errorView() {
  if (!state.error) return '';
  const t = context.t;
  const code = state.error.code || '';
  const actionable = false;
  const transferPending = Boolean(sessionStorage.getItem('vidaStage3Transfer'));
  const guidance = transferPending
    ? t('Your SolarSanj project has not been imported yet. Retry resends the same transfer without creating a duplicate project.', 'پروژهٔ سولارسنج هنوز بارگذاری نشده است. تلاش مجدد همین انتقال را دوباره می‌فرستد و پروژهٔ تکراری ایجاد نمی‌کند.')
    : code === 'QUOTA_EXHAUSTED'
    ? t('VIDA is free. Refresh the page and retry this request.', 'ویدا رایگان است. صفحه را تازه کنید و همین درخواست را دوباره بفرستید.')
    : code === 'SUBSCRIPTION_REQUIRED'
      ? t('VIDA is free. Refresh the page and retry this request.', 'ویدا رایگان است. صفحه را تازه کنید و همین درخواست را دوباره بفرستید.')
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
  const pendingText = state.busy ? (state.pendingText || state.draft).trim() : '';
  const pending = pendingText
    ? messageView({role: 'user', content: pendingText, meta: {}}, -1)
    : '';
  if (!state.messages.length && !pending) {
    return `<div class="welcome">
      <img src="/assets/vida-logo.png" alt="">
      <h1>${t('VIDA AI', 'هوش مصنوعی ویدا')}</h1>
      <p>${t('Ask an engineering question, or start one of the connected calculations. Missing inputs are requested before a tool runs.', 'سؤال مهندسی بپرسید یا یکی از محاسبات متصل را شروع کنید. اگر ورودی کم باشد، پیش از اجرای ابزار پرسیده می‌شود.')}</p>
      <p>${t('Connected calculations: system sizing, string layout, battery, yield, financial model, and cable voltage drop. The equipment catalog is a lookup, not a calculation.', 'محاسبات متصل: اندازه‌گذاری سامانه، آرایش رشته، باتری، برآورد تولید، مدل مالی و افت ولتاژ کابل. کاتالوگ تجهیزات مراجعه است، نه محاسبه.')}</p>
      <p>${fileNote()}</p>
      <div class="vida-suggestions">${SUGGESTIONS.map((pair, index) => `<button type="button" data-vida="suggest" data-index="${index}">${context.esc(textOf(pair))}</button>`).join('')}</div>
    </div>`;
  }
  return state.messages.map(messageView).join('') + pending;
}

function fileNote() {
  const t = context.t;
  if (state.files && state.files.image_text) {
    return t('PDF, text, CSV, Excel, and image text can be read on this server.', 'خواندن PDF، متن، CSV، Excel و متن تصویر روی این سرور فعال است.');
  }
  return t(
    'PDF, text, CSV, and Excel can be attached. Image text is not read on this server.',
    'PDF، متن، CSV و Excel را می‌توان پیوست کرد. متن تصویر روی این سرور خوانده نمی‌شود.',
  );
}

function modelNote() {
  const t = context.t;
  const web = state.webSearch
    ? (state.webSearch.enabled
      ? t(' Web search is on.', ' جست‌وجوی وب فعال است.')
      : t(
        ` ${state.webSearch.message_en || 'Web search is off.'}`,
        ` ${state.webSearch.message_fa || 'جست‌وجوی وب خاموش است.'}`,
      ))
    : '';
  if (state.llm && state.llm.enabled) {
    const model = state.llm.model ? ` (${state.llm.model})` : '';
    return t(`Server language model is connected${model}.`, `مدل زبانی سرور متصل است${model}.`) + web;
  }
  const offline = t(
    'No server language model is connected. General replies use VIDA’s deterministic orchestrator. Numbers come only from a real tool run.',
    'مدل زبانی روی سرور متصل نیست. پاسخ عمومی از منطق قطعی ویدا می‌آید و عدد قطعی فقط پس از اجرای واقعی ابزار ساخته می‌شود.',
  );
  return state.llm || state.webSearch ? offline + web : '';
}

function factValue(section, key) {
  const facts = (state.record && state.record.facts) || [];
  return facts.find((item) => item.section === section && item.key === key) || null;
}

const MOUNT_COPY = {
  roof: ['Roof', 'بام'],
  ground: ['Ground', 'زمینی'],
  unknown: ['Unknown', 'نامشخص'],
};

const STATUS_COPY = {
  NOT_CHECKED: ['Not checked', 'بررسی نشده'],
  PASS: ['Passed', 'قبول'],
  FAIL: ['Failed', 'رد'],
  WARNING: ['Warning', 'هشدار'],
  CALCULATED: ['Calculated', 'محاسبه‌شده'],
  NOT_VERIFIED: ['Not verified', 'تأیید نشده'],
};

function shownFact(section, key, value) {
  if (section === 'system' && key === 'mount' && MOUNT_COPY[value]) return context.t(MOUNT_COPY[value][0], MOUNT_COPY[value][1]);
  return value;
}

function shownStatus(status) {
  const pair = STATUS_COPY[status];
  return pair ? context.t(pair[0], pair[1]) : status;
}

function solarSanjDetails(project) {
  const snapshot = project?.external_snapshot;
  if (snapshot?.source !== 'solarsanj.calculator1-3.browser' || !snapshot.stages) return '';
  const esc = context.esc, t = context.t, stages = snapshot.stages;
  const labels = {
    fullname:['Name','نام'], phone:['Phone','تلفن'], email:['Email','ایمیل'], country:['Country','کشور'], city:['City','شهر'],
    usage:['Use','کاربری'], install_location:['Installation','محل نصب'], roof_slope:['Roof slope','شیب بام'], area:['Area (m²)','مساحت (مترمربع)'],
    lat:['Latitude','عرض جغرافیایی'], lng:['Longitude','طول جغرافیایی'], description:['Description','توضیحات'],
    grid_possible:['Grid available','امکان شبکه'], service_phase:['Phase','فاز'], system_type:['System','نوع سیستم'],
    demand_watts:['Demand (W)','دیماند (وات)'], sell_to_grid:['Grid sale','فروش به شبکه'], emergency:['Backup','برق اضطراری'],
    emergency_text:['Essential loads','بار ضروری'], total_kwh:['Bill energy (kWh; period unspecified)','مصرف قبض (کیلووات‌ساعت؛ دوره نامشخص)'], bill_name:['Bill filename only','فقط نام فایل قبض']
  };
  const section = (step, title) => `<h4>${esc(title)}</h4><dl>${Object.entries(step || {}).filter(([key])=>labels[key]).map(([key,value])=>`<dt>${esc(t(...labels[key]))}</dt><dd dir="auto">${esc(String(value))}</dd>`).join('')}</dl>`;
  const load = stages.step3 || {};
  return `<details class="solarsanj-import-details"><summary>${t('Imported SolarSanj stages 1–3','اطلاعات دریافتی مراحل ۱ تا ۳ سولارسنج')}</summary>
    <p class="muted">${t('User-provided input; engineering checks have not run.','ورودی ارسالی کاربر؛ بررسی مهندسی هنوز انجام نشده است.')}</p>
    ${section(stages.step1,t('Step 1: Site','مرحلهٔ ۱: محل پروژه'))}${section(stages.step2,t('Step 2: System','مرحلهٔ ۲: نوع سیستم'))}
    <h4>${t('Step 3: Loads','مرحلهٔ ۳: بارها')}</h4><p dir="auto">${esc(String(load.summary?.totalWh ?? ''))} Wh/day · ${esc(String(load.summary?.peakW ?? ''))} W</p>
    </details>`;
}

function projectPanel() {
  const t = context.t;
  const esc = context.esc;
  if (!state.project) {
    return `<aside class="project-panel" id="vida-project-panel">
      <h2>${t('Project', 'پروژه')}</h2>
      <p class="muted">${t('This conversation is not linked to a project.', 'این گفتگو به پروژه‌ای وصل نیست.')}</p>
      <p class="muted">${t('A map and a 3D view are not connected to this workspace.', 'نقشه و نمای سه‌بعدی به این محیط وصل نیست.')}</p>
    </aside>`;
  }
  const project = state.project;
  const rows = [
    ['site', 'note', t('Site', 'محل')],
    ['system', 'mount', t('Mounting', 'نوع نصب')],
    ['system', 'installation', t('Installation site', 'محل نصب')],
    ['loads', 'peak_load_kw', t('Peak load', 'بار پیک')],
    ['loads', 'required_daily_energy_kwh', t('Daily energy', 'انرژی روزانه')],
    ['assumptions', 'note', t('Assumptions', 'فرض‌ها')],
    ['constraints', 'note', t('Constraints', 'محدودیت‌ها')],
  ];
  const facts = rows.map(([section, key, label]) => {
    let found = factValue(section, key);
    if (section === 'loads' && state.loads?.profile_modified) {
      if (key === 'peak_load_kw') return `<div class="project-fact"><span>${esc(label)}</span><b>${t('Recalculation required; exact schedule missing', 'نیازمند محاسبهٔ مجدد؛ زمان‌بندی دقیق مشخص نیست')}</b></div>`;
      if (key === 'required_daily_energy_kwh') found = {value: state.loads.totals.daily_energy_kwh ?? '—', unit:'kWh/day'};
    }
    const value = found ? `${shownFact(section, key, found.value)}${found.unit ? ` ${found.unit}` : ''}` : t('Not recorded', 'ثبت نشده');
    return `<div class="project-fact"><span>${esc(label)}</span><b dir="ltr">${esc(value)}</b></div>`;
  }).join('');
  const missing = rows.filter(([section, key]) => !factValue(section, key)).map(([, , label]) => esc(label));
  const files = [];
  const seenFiles = new Set();
  state.messages.forEach((message) => {
    const file = message.meta && message.meta.file;
    if (!file || !file.filename || seenFiles.has(file.filename)) return;
    seenFiles.add(file.filename);
    files.push(`<li>${esc(file.filename)} <span dir="ltr">${esc(file.status || '')}</span></li>`);
  });
  const analyses = state.analyses.filter((item) => item.project_id === project.id || item.conversation_id === state.activeId);
  const analysisList = analyses.slice(0, 8).map((item) => `<li><a href="/panel/api/analyses/${esc(item.id)}/report">${esc(item.tool_title || item.tool_key)}</a> <span>${esc(shownStatus(item.status || ''))}</span>${item.needs_recalculation ? ` · ${t('needs recalculation', 'نیازمند محاسبهٔ مجدد')}` : ''}</li>`).join('');
  return `<aside class="project-panel" id="vida-project-panel">
    <h2>${esc(project.name || t('Project', 'پروژه'))}</h2>
    <p class="muted">${esc(project.location_note || t('No location note.', 'یادداشت محل ثبت نشده است.'))}</p>
    ${facts}
    ${renderLoads(state.loads,context)}
    ${solarSanjDetails(project)}
    <p>${t('Missing', 'ناقص')}: ${missing.length ? missing.join('، ') : t('none of the shown fields', 'هیچ‌کدام از این فیلدها')}</p>
    <h3>${t('Files in this conversation', 'فایل‌های همین گفتگو')}</h3>
    ${files.length ? `<ul>${files.join('')}</ul>` : `<p class="muted">${t('No file is attached to this conversation.', 'فایلی به این گفتگو وصل نیست.')}</p>`}
    <h3>${t('Analyses and reports', 'تحلیل‌ها و گزارش‌ها')}</h3>
    ${analysisList ? `<ul>${analysisList}</ul>` : `<p class="muted">${t('No saved analysis for this project.', 'تحلیل ذخیره‌شده‌ای برای این پروژه نیست.')}</p>`}
    ${renderViews(state.views,{...context,projectId:project.id,mapOpen:state.mapOpen,zoom:state.mapZoom})}
  </aside>`;
}

function shell() {
  const t = context.t;
  const conversations = state.conversations.map((item) => {
    const selected = item.id === state.activeId ? ' selected' : '';
    const title = context.esc(item.title || t('Conversation', 'گفتگو'));
    return `<div class="recent-row${selected}">
      <button type="button" class="recent${selected}" data-vida="open" data-id="${context.esc(item.id)}" aria-current="${item.id === state.activeId ? 'true' : 'false'}">${title}</button>
      <button type="button" data-vida="rename" data-id="${context.esc(item.id)}">${t('Rename', 'تغییر نام')}</button>
      <button type="button" data-vida="delete" data-id="${context.esc(item.id)}">${t('Delete', 'حذف')}</button>
    </div>`;
  }).join('') || `<p class="muted">${t('No saved conversations yet.', 'هنوز گفتگویی ذخیره نشده است.')}</p>`;
  const projectQuery = state.projectQuery.trim();
  const projects = state.projects.filter((item) => !projectQuery || String(item.name || '').includes(projectQuery)).map((item) => {
    const selected = item.id === state.projectId ? ' selected' : '';
    return `<div class="recent-row${selected}">
      <button type="button" class="recent${selected}" data-vida="project" data-id="${context.esc(item.id)}">${context.esc(item.name || t('Project', 'پروژه'))}</button>
      <button type="button" data-vida="rename-project" data-id="${context.esc(item.id)}">${t('Rename', 'تغییر نام')}</button>
      <button type="button" data-vida="archive-project" data-id="${context.esc(item.id)}">${t('Archive', 'بایگانی')}</button>
    </div>`;
  }).join('') || `<p class="muted">${t('No project yet.', 'هنوز پروژه‌ای نیست.')}</p>`;
  const classes = `chat-app${state.collapsed ? ' collapsed' : ''}${state.panelCollapsed ? ' panel-collapsed' : ''}`;
  return `<div class="${classes}">
    <aside class="sidebar" id="vida-conversations">
      ${context.brand()}
      <button type="button" class="newchat" data-vida="new">${t('New chat', 'گفتگوی جدید')}</button>
      <form id="vida-search-form">
        <label class="sr-only" for="vida-search">${t('Search conversations', 'جست‌وجوی گفتگوها')}</label>
        <input id="vida-search" value="${context.esc(state.query)}" placeholder="${t('Search conversations', 'جست‌وجوی گفتگوها')}">
      </form>
      <div class="side-label">${t('CONVERSATIONS', 'گفتگوها')}</div>
      <div class="vida-history">${conversations}</div>
      <div class="side-label">${t('PROJECTS', 'پروژه‌ها')}</div>
      <form id="vida-project-search-form">
        <label class="sr-only" for="vida-project-search">${t('Search projects', 'جست‌وجوی پروژه‌ها')}</label>
        <input id="vida-project-search" value="${context.esc(state.projectQuery)}" placeholder="${t('Search projects', 'جست‌وجوی پروژه‌ها')}">
      </form>
      <div class="vida-history">${projects}</div>
      <form id="vida-project-create">
        <label class="sr-only" for="vida-project-name">${t('New project name', 'نام پروژهٔ جدید')}</label>
        <input id="vida-project-name" placeholder="${t('New project name', 'نام پروژهٔ جدید')}">
        <button type="submit">${t('Create project', 'ساخت پروژه')}</button>
      </form>
    </aside>
    <section class="chat-main">
      <div class="chat-top">
        <button type="button" data-vida="sidebar" aria-controls="vida-conversations" aria-expanded="${state.collapsed ? 'false' : 'true'}" aria-label="${t('Conversations', 'گفتگوها')}">☰</button>
        <div class="title">VIDA AI</div>
        <div>
          <button type="button" data-vida="panel" aria-controls="vida-project-panel" aria-expanded="${state.panelCollapsed ? 'false' : 'true'}">${t('Project', 'پروژه')}</button>
          <button type="button" data-action="language" aria-label="${t('Change language', 'تغییر زبان')}">${t('فا', 'EN')}</button>
          <button type="button" data-action="theme" aria-label="${t('Toggle theme', 'تغییر زمینه')}">${t('Theme', 'زمینه')}</button>
          <button type="button" data-vida="logout">${t('Sign out', 'خروج')}</button>
        </div>
      </div>
      <div class="vida-log" role="log" aria-live="polite" aria-busy="${state.busy ? 'true' : 'false'}"><div class="vida-thread">${transcript()}</div></div>
      <div class="composer-area">
        <p class="vida-status" role="status">${state.busy ? context.esc(state.activity || t('VIDA is reading the message. A complete tool request runs once.', 'ویدا در حال خواندن پیام است. درخواست کامل ابزار یک‌بار اجرا می‌شود.')) : context.esc(state.error ? '' : modelNote())}</p>
        <form id="vida-composer-form">
          <div class="composer">
            <label class="sr-only" for="vida-composer">${t('Message', 'پیام')}</label>
            <textarea id="vida-composer" class="vida-input" rows="1" dir="auto" autocomplete="off" placeholder="${t('Write a message', 'پیام بنویسید')}"></textarea>
            <div class="composer-tools">
              <input id="vida-file" type="file" hidden accept=".pdf,.txt,.md,.csv,.xlsx,.png,.jpg,.jpeg,.webp">
              <button type="button" data-vida="file" ${state.busy ? 'disabled' : ''}>${t('Attach file', 'پیوست فایل')}</button>
              ${state.uploading ? `<span class="fineprint" role="status">${state.uploadingImage ? t('Reading the image', 'در حال خواندن تصویر') : t('Reading the file', 'در حال خواندن فایل')}</span>` : ''}
              ${state.file ? `<span class="fineprint" role="status">${context.esc(state.file.filename)} · ${fileSize(state.file.size_bytes)} · ${state.file.status === 'UNREAD' ? t('This part could not be read', 'خواندن این بخش ممکن نشد') : t('Text extracted', 'متن استخراج شد')}${state.file.requires_confirmation ? t(' · Confirm OCR numbers before calculation', ' · اعداد OCR پیش از محاسبه تأیید شوند') : ''} <button type="button" data-vida="clear-file">${t('Remove', 'برداشتن')}</button></span>` : ''}
              <span class="fineprint" dir="auto">${t('Enter sends. Shift+Enter adds a line.', 'با Enter پیام ارسال می‌شود. با Shift+Enter خط جدید اضافه می‌شود.')}</span>
              <button type="submit" class="primary" ${state.busy ? 'disabled' : ''} aria-label="${t('Send message', 'ارسال پیام')}">${t('Send', 'ارسال')}</button>
            </div>
          </div>
        </form>
        ${errorView()}
      </div>
    </section>
    ${projectPanel()}
  </div>`;
}

function fileSize(bytes) {
  const size = Number(bytes) || 0;
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} kB`;
  return `${(size / (1024 * 1024)).toFixed(1)} MB`;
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
  root.querySelector('#vida-search-form')?.addEventListener('submit', (event) => {
    event.preventDefault();
    state.query = root.querySelector('#vida-search')?.value || '';
    refreshList().then(paint).catch((error) => {
      state.error = error;
      paint();
    });
  });
  root.querySelector('#vida-project-search-form')?.addEventListener('submit', (event) => {
    event.preventDefault();
    state.projectQuery = root.querySelector('#vida-project-search')?.value || '';
    paint();
  });
  root.querySelector('#vida-project-create')?.addEventListener('submit', (event) => {
    event.preventDefault();
    const name = root.querySelector('#vida-project-name')?.value.trim();
    if (!name) return;
    api('/panel/api/projects', {method: 'POST', mutate: true, body: {name}}).then((project) => {
      state.projectId = project.id;
      state.project = project;
      state.record = {facts: []};
      state.panelCollapsed = false;
      return refreshProjects();
    }).then(paint).catch((error) => {
      state.error = error;
      paint();
    });
  });
  root.querySelector('#vida-file')?.addEventListener('change', (event) => {
    const selected = event.target.files && event.target.files[0];
    if (!selected) return;
    uploadFile(selected).catch((error) => {
      state.error = error;
      paint();
    });
  });
  root.querySelector('#vida-layout-file')?.addEventListener('change',async event=>{
    const file=event.target.files?.[0],id=state.projectId;
    if(!file||!id)return;
    try {
      if(file.size>1000000)throw new Error('فایل جانمایی بیش از حد بزرگ است.');
      const body=JSON.parse(await file.text());
      const view=await api(`/panel/api/projects/${encodeURIComponent(id)}/views/layout`,{method:'POST',mutate:true,body});
      if(id===state.projectId){state.views=view;state.error=null;paint();}
    } catch(error){if(id===state.projectId){state.error=error;paint();}}
  });
  root.querySelector('.vida-log')?.scrollTo(0, root.querySelector('.vida-log').scrollHeight);
}

function paint() {
  if (!root || !context) return;
  root.innerHTML = shell();
  bind();
  mountProjectViews(root,state.views,state.mapZoom);
}

async function refreshProjects() {
  const list = await api('/panel/api/projects');
  state.projects = (list && list.projects) || [];
}

async function refreshAnalyses() {
  const list = await api('/panel/api/analyses');
  state.analyses = (list && list.analyses) || [];
}

async function showProject(id) {
  const generation=++projectGeneration;
  if(!id){state.projectId='';state.project=null;state.record=null;state.loads=null;state.views=null;return;}
  const [project,record,loads,views]=await Promise.all([
    api(`/panel/api/projects/${encodeURIComponent(id)}`),
    api(`/panel/api/projects/${encodeURIComponent(id)}/record`),
    api(`/panel/api/projects/${encodeURIComponent(id)}/loads?limit=50`),
    api(`/panel/api/projects/${encodeURIComponent(id)}/views`),
  ]);
  if(generation!==projectGeneration)return;
  state.projectId=id;state.project=project;state.record=record;state.loads=loads;state.views=views;state.mapOpen=Boolean(views?.site);state.mapZoom=18;
  if(views?.site && !views.geometry){
    api(`/panel/api/projects/${encodeURIComponent(id)}/views/roof-preview`).then(preview=>{
      if(generation===projectGeneration && state.views===views){views.preview=preview;paint();}
    }).catch(()=>{});
  }
}

async function boot() {
  try {
    const [status, list] = await Promise.all([
      api('/panel/api/status'),
      api('/panel/api/conversations'),
      refreshProjects().catch(() => null),
      refreshAnalyses().catch(() => null),
    ]);
    state.llm = status.llm || null;
    state.webSearch = status.web_search || null;
    state.files = status.files || null;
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
        await refreshProjects();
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
  if (data.project_id) await showProject(data.project_id);
  else {
    state.projectId = '';
    state.project = null;
    state.record = null;
  }
}

async function refreshList() {
  const q = state.query.trim() ? `?q=${encodeURIComponent(state.query.trim())}` : '';
  const list = await api(`/panel/api/conversations${q}`);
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
  state.pendingText = text;
  state.busy = true;
  state.activity = '';
  state.error = null;
  state.focusComposer = false;
  paint();
  try {
    if (!usableConversationId()) {
      if (state.activeId) forgetStoredConversation();
      const created = await api('/panel/api/conversations', {
        method: 'POST',
        mutate: true,
        body: {title: text.slice(0, 80), project_id: state.projectId || null},
      });
      if (!created || !created.id) {
        const missing = new Error('Conversation was not created.');
        missing.code = 'CONVERSATION_NOT_FOUND';
        throw missing;
      }
      rememberConversation(created.id);
      state.createdId = created.id;
    }
    const data = await postChat({
      content: text,
      conversation_id: state.activeId,
      client_turn_id: turnId,
      language: context.lang(),
      file_id: state.file ? state.file.id : undefined,
    });
    state.messages = (data.conversation && data.conversation.messages) || state.messages;
    if (data.conversation && data.conversation.project_id) state.projectId = data.conversation.project_id;
    await refreshAnalyses().catch(() => null);
    if (state.projectId) await showProject(state.projectId).catch(() => null);
    state.draft = '';
    state.file = null;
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
    state.activity = '';
    state.focusComposer = true;
    paint();
  }
}

async function postChat(body) {
  const headers = {
    'X-VIDA-Panel': '1',
    'Content-Type': 'application/json',
    Accept: 'text/event-stream',
  };
  const csrf = csrfToken();
  if (csrf) headers['X-CSRF-Token'] = csrf;
  const response = await fetch('/panel/api/chat', {
    method: 'POST',
    credentials: 'include',
    headers,
    body: JSON.stringify(body),
  });
  const type = response.headers.get('content-type') || '';
  if (!type.includes('text/event-stream')) {
    const data = await response.json();
    if (!response.ok) {
      const error = new Error((data && data.message) || `HTTP ${response.status}`);
      error.status = response.status;
      error.code = data && data.code;
      throw error;
    }
    return data;
  }
  const reader = response.body ? response.body.getReader() : null;
  if (!response.ok || !reader) {
    const error = new Error(`HTTP ${response.status}`);
    error.status = response.status;
    throw error;
  }
  const decoder = new TextDecoder();
  let buffer = '';
  let result = null;
  while (true) {
    const step = await reader.read();
    if (step.done) break;
    buffer += decoder.decode(step.value, {stream: true});
    const chunks = buffer.split('\n\n');
    buffer = chunks.pop() || '';
    for (const chunk of chunks) {
      const lines = chunk.split('\n');
      const eventLine = lines.find((line) => line.startsWith('event: '));
      const dataLine = lines.filter((line) => line.startsWith('data: ')).map((line) => line.slice(6)).join('\n');
      const event = eventLine ? eventLine.slice(7).trim() : 'message';
      const payload = dataLine ? JSON.parse(dataLine) : null;
      if (event === 'activity' && payload) {
        state.activity = context.lang() === 'fa' ? payload.label_fa : payload.label_en;
        const status = root.querySelector('.vida-status');
        if (status) status.textContent = state.activity;
      } else if (event === 'error') {
        const error = new Error((payload && payload.message) || context.t('The request failed.', 'درخواست انجام نشد.'));
        error.status = payload && payload.status;
        error.code = payload && payload.code;
        throw error;
      } else if (event === 'result') {
        result = payload;
      }
    }
  }
  if (!result) {
    const error = new Error(context.t('The request failed.', 'درخواست انجام نشد.'));
    error.code = 'CHAT_FAILED';
    throw error;
  }
  return result;
}

async function uploadFile(file) {
  state.uploading = true;
  state.uploadingImage = file.type.startsWith('image/');
  state.error = null;
  paint();
  const body = new FormData();
  body.append('file', file);
  const headers = {'X-VIDA-Panel': '1'};
  const csrf = csrfToken();
  if (csrf) headers['X-CSRF-Token'] = csrf;
  const response = await fetch('/panel/api/files', {
    method: 'POST',
    credentials: 'include',
    headers,
    body,
  });
  const data = await response.json();
  if (!response.ok) {
    state.uploading = false;
    const error = new Error((data && data.message) || `HTTP ${response.status}`);
    error.status = response.status;
    error.code = data && data.code;
    throw error;
  }
  state.file = data;
  state.uploading = false;
  state.error = null;
  paint();
}

function onClick(event) {
  const button = event.target.closest('[data-vida]');
  if (!button || !root.contains(button)) return;
  const action = button.dataset.vida;
  if (action === 'sidebar') {
    state.collapsed = !state.collapsed;
    paint();
  } else if (action === 'panel') {
    state.panelCollapsed = !state.panelCollapsed;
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
    if (sessionStorage.getItem('vidaStage3Transfer')) { state.error = null; boot(); }
    else submit();
  } else if (action === 'logout') {
    logout().finally(() => {
      forgetConversation();
      state.error = null;
      context.go('login');
    });
  } else if (action === 'file') {
    root.querySelector('#vida-file')?.click();
  } else if (action === 'clear-file') {
    const current = state.file;
    state.file = null;
    paint();
    if (current && current.id) {
      api(`/panel/api/files/${encodeURIComponent(current.id)}`, {method: 'DELETE', mutate: true}).catch(() => {
        state.file = current;
        state.error = {message: context.t('The attachment stayed. Remove it again.', 'پیوست حذف نشد. دوباره بردارید.')};
        paint();
      });
    }
  } else if (action === 'rename') {
    const title = window.prompt(context.t('Conversation name', 'نام گفتگو'), '');
    if (!title || !title.trim()) return;
    api(`/panel/api/conversations/${encodeURIComponent(button.dataset.id)}`, {
      method: 'PATCH',
      mutate: true,
      body: {title: title.trim()},
    }).then(() => refreshList()).then(paint).catch((error) => {
      state.error = error;
      paint();
    });
  } else if (action === 'delete') {
    const confirmed = window.confirm(context.t(
      'Delete this conversation? The project and its saved calculations stay.',
      'این گفتگو حذف شود؟ پروژه و محاسبه‌های ذخیره‌شده می‌مانند.',
    ));
    if (!confirmed) return;
    const id = button.dataset.id;
    api(`/panel/api/conversations/${encodeURIComponent(id)}`, {method: 'DELETE', mutate: true}).then(() => {
      if (id === state.activeId) forgetConversation();
      return refreshList();
    }).then(paint).catch((error) => {
      state.error = error;
      paint();
    });
  } else if (action === 'project') {
    showProject(button.dataset.id).then(() => {
      state.panelCollapsed = false;
      paint();
    }).catch((error) => {
      state.error = error;
      paint();
    });
  } else if (action === 'loads-page') {
    const id=state.projectId;
    api(`/panel/api/projects/${encodeURIComponent(id)}/loads?offset=${Number(button.dataset.offset)}&limit=50`).then(data=>{if(id===state.projectId){state.loads=data;paint();}}).catch(error=>{state.error=error;paint();});
  } else if (action === 'project-map' || action === 'map-in' || action === 'map-out') {
    state.mapOpen=true;
    if(action==='map-in')state.mapZoom=Math.min(20,state.mapZoom+1);
    if(action==='map-out')state.mapZoom=Math.max(3,state.mapZoom-1);
    paint();
  } else if (action === 'rename-project') {
    const title = window.prompt(context.t('Project name', 'نام پروژه'), '');
    if (!title || !title.trim()) return;
    api(`/panel/api/projects/${encodeURIComponent(button.dataset.id)}`, {
      method: 'PATCH',
      mutate: true,
      body: {name: title.trim()},
    }).then((project) => {
      if (project.id === state.projectId) state.project = project;
      return refreshProjects();
    }).then(paint).catch((error) => {
      state.error = error;
      paint();
    });
  } else if (action === 'archive-project') {
    const confirmed = window.confirm(context.t(
      'Archive this project? Saved calculations stay.',
      'این پروژه بایگانی شود؟ محاسبه‌های ذخیره‌شده می‌مانند.',
    ));
    if (!confirmed) return;
    api(`/panel/api/projects/${encodeURIComponent(button.dataset.id)}`, {
      method: 'PATCH',
      mutate: true,
      body: {archived: true},
    }).then(() => {
      if (button.dataset.id === state.projectId) {
        state.projectId = '';
        state.project = null;
        state.record = null;
      }
      return refreshProjects();
    }).then(paint).catch((error) => {
      state.error = error;
      paint();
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
    let roomy = window.innerWidth >= 1100;
    window.addEventListener('resize', () => {
      const stillWide = window.innerWidth >= 801;
      const stillRoomy = window.innerWidth >= 1100;
      let changed = false;
      if (wide && !stillWide) {
        state.collapsed = true;
        changed = true;
      }
      if (roomy && !stillRoomy) {
        state.panelCollapsed = true;
        changed = true;
      }
      wide = stillWide;
      roomy = stillRoomy;
      if (changed) paint();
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
