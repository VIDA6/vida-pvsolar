const state = { user: null, csrf: "", status: null, tools: [] };
const nav = [
  ["dashboard", "داشبورد"],
  ["chat", "گفت‌وگو"],
  ["projects", "پروژه‌ها"],
  ["analysis", "تحلیل مهندسی"],
  ["plans", "اشتراک‌ها"],
  ["pay", "پرداخت"],
  ["transactions", "تراکنش‌ها"],
  ["settings", "تنظیمات"],
];

const landing = document.querySelector("#landing");
const shell = document.querySelector("#shell");
const view = document.querySelector("#view");
const title = document.querySelector("#title");
const notice = document.querySelector("#notice");

function el(tag, props = {}, children = []) {
  const node = document.createElement(tag);
  Object.entries(props).forEach(([key, value]) => {
    if (key === "class") node.className = value;
    else if (key.startsWith("on") && typeof value === "function") node.addEventListener(key.slice(2), value);
    else if (value !== null && value !== undefined) node.setAttribute(key, value);
  });
  children.forEach((child) => node.append(child instanceof Node ? child : document.createTextNode(String(child))));
  return node;
}

function route() {
  const hash = (location.hash || "#/").replace(/^#\/?/, "");
  const page = hash.split("?")[0] || (location.pathname.startsWith("/panel/app") ? "dashboard" : "");
  const app = location.pathname.startsWith("/panel/app");
  if (!app && !page) {
    landing.classList.remove("hidden");
    shell.classList.add("hidden");
    return;
  }
  landing.classList.add("hidden");
  shell.classList.remove("hidden");
  show(page || "dashboard");
}

async function api(path, options = {}) {
  const headers = { "X-VIDA-Panel": "1", ...(options.headers || {}) };
  if (options.body) {
    headers["Content-Type"] = "application/json";
    if (state.csrf) headers["X-CSRF-Token"] = state.csrf;
  }
  const response = await fetch(path, { method: options.method || "GET", headers, body: options.body ? JSON.stringify(options.body) : undefined });
  const text = await response.text();
  const data = text ? JSON.parse(text) : {};
  if (!response.ok) throw Object.assign(new Error(data.message || "خطا"), { code: data.code, status: response.status });
  return data;
}

async function boot() {
  state.status = await api("/panel/api/status");
  try {
    const session = await api("/panel/api/session");
    state.user = session.user;
    state.csrf = session.csrf_token;
    applyTheme(session.user.theme);
  } catch (error) {
    state.user = null;
  }
  const params = new URLSearchParams(location.search);
  if (params.get("notice")) {
    notice.textContent = params.get("notice");
    notice.classList.remove("hidden");
  }
  route();
}

function applyTheme(theme) {
  if (!theme || theme === "system") document.documentElement.removeAttribute("data-theme");
  else document.documentElement.dataset.theme = theme;
}

function paintNav(current) {
  const items = state.user && state.user.role === "admin" ? nav.concat([["admin", "مدیریت"]]) : nav;
  const host = document.querySelector("#nav");
  host.replaceChildren();
  items.forEach(([key, label]) => {
    const button = el("button", { type: "button", onclick: () => { location.hash = "#/" + key; document.querySelector("#sidebar").classList.remove("open"); } }, [label]);
    if (key === current) button.setAttribute("aria-current", "page");
    host.append(button);
  });
  const side = document.querySelector("#side-user");
  side.textContent = state.user ? state.user.display_name + " · " + state.user.email : "وارد نشده‌اید";
}

async function show(page) {
  try {
    notice.classList.add("hidden");
    const params = new URLSearchParams(location.search);
    if (params.get("notice")) {
      notice.textContent = params.get("notice");
      notice.classList.remove("hidden");
    }
    if (!state.user && page !== "login") page = "login";
    paintNav(page);
    view.replaceChildren();
    const titles = { login: "ورود و ثبت‌نام", dashboard: "داشبورد", chat: "گفت‌وگو با VIDA", projects: "پروژه‌ها", analysis: "تحلیل مهندسی", plans: "اشتراک‌ها", pay: "پرداخت", transactions: "تراکنش‌ها", settings: "تنظیمات حساب", admin: "پنل مدیریت" };
    title.textContent = titles[page] || "VIDA AI";
    if (page === "login") return loginPage();
    if (page === "dashboard") return dashboardPage();
    if (page === "chat") return chatPage();
    if (page === "projects") return projectsPage();
    if (page === "analysis") return analysisPage();
    if (page === "plans" || page === "pay") return plansPage(page);
    if (page === "transactions") return txPage();
    if (page === "settings") return settingsPage();
    if (page === "admin") return adminPage();
  } catch (error) {
    view.replaceChildren(el("p", { class: "notice" }, [error.message || "بارگذاری این صفحه انجام نشد."]));
  }
}

function loginPage() {
  const email = el("input", { type: "email", required: "true", autocomplete: "username" });
  const code = el("input", { inputmode: "numeric", maxlength: "6", autocomplete: "one-time-code" });
  const box = el("div", { class: "card stack" }, [
    el("h2", {}, ["ورود با ایمیل"]),
    el("p", { class: "muted" }, [state.status.email_login ? "کد شش‌رقمی با زمان انقضا و محدودیت تلاش ارسال می‌شود." : "ارسال ایمیل هنوز پیکربندی نشده و این روش غیرفعال است."]),
    el("label", {}, ["ایمیل", email]),
    el("button", { class: "btn", type: "button", onclick: requestCode }, ["دریافت کد"]),
    el("label", {}, ["کد تأیید", code]),
    el("button", { class: "btn", type: "button", onclick: verifyCode }, ["ورود یا ساخت حساب"]),
  ]);
  view.append(box);
  if (state.status.google_login) view.append(el("a", { class: "btn", href: "/panel/api/auth/google/start" }, ["ورود با گوگل"]));
  else view.append(el("p", { class: "notice" }, ["ورود با گوگل تا تنظیم شناسه کلاینت غیرفعال است. اتصال حساب فقط با شناسه گوگل انجام می‌شود، نه صرفاً با یکسان بودن ایمیل."]));

  async function requestCode() {
    try { await api("/panel/api/auth/email/request", { method: "POST", body: { email: email.value } }); notice.textContent = "اگر ارسال فعال باشد کد فرستاده شد."; notice.classList.remove("hidden"); }
    catch (error) { notice.textContent = error.message; notice.classList.remove("hidden"); }
  }
  async function verifyCode() {
    try {
      const result = await api("/panel/api/auth/email/verify", { method: "POST", body: { email: email.value, code: code.value } });
      state.user = result.user; state.csrf = result.csrf_token; location.hash = "#/dashboard";
    } catch (error) { notice.textContent = error.message; notice.classList.remove("hidden"); }
  }
}

async function dashboardPage() {
  const data = await api("/panel/api/dashboard");
  const sub = data.subscription;
  view.append(el("div", { class: "stats" }, [
    stat("کاربر", data.user.display_name),
    stat("ایمیل", data.user.email),
    stat("اشتراک", sub.plan_name_fa || "بدون اشتراک"),
  ]));
  view.append(el("div", { class: "grid-2" }, [
    el("section", { class: "card" }, [
      el("h2", {}, ["وضعیت اشتراک"]),
      el("p", {}, [`شروع: ${sub.activated_at || "—"}`]),
      el("p", {}, [`پایان: ${sub.lifetime ? "مادام‌العمر" : (sub.expires_at || "—")}`]),
      el("p", {}, [`سهمیه: ${sub.unlimited ? "نامحدود" : (sub.quota_used + " از " + sub.quota_limit)}`]),
      el("p", { class: "muted" }, [sub.fair_use_note || ""]),
    ]),
    el("section", { class: "card stack" }, [
      el("h2", {}, ["اقدام‌ها"]),
      el("a", { class: "btn", href: "#/projects" }, ["پروژه جدید"]),
      el("a", { class: "btn", href: "#/chat" }, ["شروع گفت‌وگو با VIDA"]),
    ]),
  ]));
  view.append(sectionList("پروژه‌های اخیر", data.recent_projects, (item) => item.name));
  view.append(sectionList("تاریخچه تحلیل‌ها", data.recent_analyses, (item) => item.tool_title + " · " + (item.status || "")));
  view.append(sectionList("پرداخت‌ها", data.recent_payments, (item) => item.gateway + " · " + item.status + " · " + item.settlement_mode));
  view.append(el("p", { class: "muted" }, [`تعداد پروژه‌ها: ${data.project_count}`]));
}

function stat(label, value) { return el("article", { class: "stat" }, [el("span", { class: "muted" }, [label]), el("strong", {}, [value])]); }
function sectionList(heading, items, label) {
  const list = el("div", { class: "stack" });
  (items || []).forEach((item) => list.append(el("div", {}, [label(item)])));
  if (!items || !items.length) list.append(el("p", { class: "muted" }, ["موردی ثبت نشده است."]));
  return el("section", { class: "card" }, [el("h2", {}, [heading]), list]);
}

async function projectsPage() {
  const data = await api("/panel/api/projects");
  const name = el("input", { required: "true" });
  const description = el("textarea");
  const location = el("input");
  view.append(el("form", { class: "card stack", onsubmit: create }, [
    el("h2", {}, ["پروژه جدید"]),
    el("label", {}, ["نام", name]),
    el("label", {}, ["توضیح", description]),
    el("label", {}, ["یادداشت مکان", location]),
    el("button", { class: "btn", type: "submit" }, ["ذخیره پروژه"]),
  ]));
  const list = el("div", { class: "stack" });
  data.projects.forEach((project) => {
    const rename = el("input", { value: project.name });
    list.append(el("article", { class: "card stack" }, [
      el("strong", {}, [project.name]),
      el("p", { class: "muted" }, [project.description || "بدون توضیح"]),
      el("label", {}, ["ویرایش نام", rename]),
      el("button", { class: "btn-ghost", type: "button", onclick: () => save(project.id, rename.value) }, ["ذخیره ویرایش"]),
      el("a", { href: "#/chat" }, ["انتخاب برای گفت‌وگو"]),
    ]));
  });
  view.append(list);
  const connector = await api("/panel/api/connectors/solarsanj");
  const box = el("section", { class: "card stack" }, [el("h2", {}, ["اتصال آینده سولارسنج"])]);
  box.append(el("p", { class: "muted" }, [connector.pull_enabled ? "خواندن از سرویس سولارسنج پیکربندی شده است." : "خواندن مستقیم از پایگاه سولارسنج انجام نمی‌شود و تا تنظیم نشانی HTTPS غیرفعال است."]));
  connector.requests.forEach((item) => {
    const select = el("select");
    data.projects.forEach((project) => select.append(el("option", { value: project.id }, [project.name])));
    const row = el("div", { class: "row" }, [el("span", {}, [item.external_project_id + " · " + item.status])]);
    if (item.status === "pending" && data.projects.length) row.append(el("button", { class: "btn", type: "button", onclick: () => approve(item.id, select.value) }, ["تأیید دسترسی"]), select);
    box.append(row);
  });
  connector.grants.filter((grant) => grant.status === "active").forEach((grant) => {
    box.append(el("button", { class: "btn-danger", type: "button", onclick: () => revoke(grant.id) }, ["لغو اتصال"]));
  });
  view.append(box);

  async function create(event) {
    event.preventDefault();
    await api("/panel/api/projects", { method: "POST", body: { name: name.value, description: description.value, location_note: location.value } });
    show("projects");
  }
  async function save(id, value) {
    await api("/panel/api/projects/" + id, { method: "PATCH", body: { name: value } });
    show("projects");
  }
  async function approve(id, projectId) {
    await api("/panel/api/connectors/solarsanj/" + id + "/approve", { method: "POST", body: { project_id: projectId } });
    show("projects");
  }
  async function revoke(id) {
    await api("/panel/api/connectors/solarsanj/grants/" + id + "/revoke", { method: "POST", body: {} });
    show("projects");
  }
}

async function chatPage() {
  if (!state.tools.length) state.tools = (await api("/panel/api/engineering/tools")).tools;
  const conversations = await api("/panel/api/conversations");
  const projects = await api("/panel/api/projects");
  let current = conversations.conversations[0];
  const list = el("div", { class: "card stack" });
  const thread = el("div", { class: "thread" });
  const titleInput = el("input", { placeholder: "عنوان گفت‌وگوی جدید" });
  list.append(el("div", { class: "row" }, [titleInput, el("button", { class: "btn", type: "button", onclick: create }, ["جدید"])]));
  const projectSelect = el("select");
  projectSelect.append(el("option", { value: "" }, ["بدون پروژه"]));
  projects.projects.forEach((project) => projectSelect.append(el("option", { value: project.id }, [project.name])));
  const toolSelect = el("select");
  toolSelect.append(el("option", { value: "" }, ["فقط راهنما، بدون محاسبه"]));
  state.tools.forEach((tool) => toolSelect.append(el("option", { value: tool.key }, [tool.title])));
  const fields = el("div", { class: "form-grid" });
  const message = el("textarea", { placeholder: "پرسش مهندسی" });
  const resultBox = el("div", { class: "stack" });
  conversations.conversations.forEach((item) => list.append(conversationButton(item)));
  view.append(el("div", { class: "chat" }, [
    list,
    el("section", { class: "card stack" }, [thread, projectSelect, toolSelect, fields, message, el("button", { class: "btn", type: "button", onclick: send }, ["ارسال"]), resultBox]),
  ]));
  toolSelect.addEventListener("change", renderFields);
  if (current) open(current.id);

  function conversationButton(item) {
    return el("button", { class: "list-btn", type: "button", onclick: () => open(item.id) }, [item.title]);
  }
  function renderFields() {
    fields.replaceChildren();
    const tool = state.tools.find((item) => item.key === toolSelect.value);
    if (!tool) return;
    tool.fields.forEach((field) => {
      const input = field.type === "select"
        ? el("select", { name: field.group ? field.group + "." + field.name : field.name })
        : el("input", { name: field.group ? field.group + "." + field.name : field.name, type: field.type === "number" ? "number" : "text", step: "any" });
      if (field.type === "select") field.options.forEach((option) => input.append(el("option", { value: option }, [option])));
      fields.append(el("label", {}, [field.label + (field.required ? " *" : ""), input]));
    });
  }
  async function create() {
    const created = await api("/panel/api/conversations", { method: "POST", body: { title: titleInput.value || "گفت‌وگوی جدید", project_id: projectSelect.value || null } });
    current = created;
    open(created.id);
    list.append(conversationButton(created));
  }
  async function open(id) {
    current = await api("/panel/api/conversations/" + id);
    thread.replaceChildren(...current.messages.map((item) => el("div", { class: "bubble " + item.role }, [item.content])));
    if (current.project_id) projectSelect.value = current.project_id;
  }
  async function send() {
    if (!current) await create();
    const inputs = {};
    fields.querySelectorAll("input, select").forEach((input) => { if (input.value !== "") inputs[input.name] = input.type === "number" ? Number(input.value) : input.value; });
    const payload = { content: message.value || "اجرای ابزار", project_id: projectSelect.value || null };
    if (toolSelect.value) { payload.tool = toolSelect.value; payload.inputs = inputs; }
    const result = await api("/panel/api/conversations/" + current.id + "/messages", { method: "POST", body: payload });
    if (payload.tool) renderResult(result); else { current = result; thread.replaceChildren(...current.messages.map((item) => el("div", { class: "bubble " + item.role }, [item.content]))); }
    message.value = "";
  }
  function renderResult(analysis) {
    thread.append(el("div", { class: "bubble user" }, [message.value || analysis.tool_title]));
    thread.append(el("div", { class: "bubble assistant" }, [analysis.summary]));
    resultBox.replaceChildren(el("h3", {}, ["نتیجه محاسبات"]));
    const table = el("table");
    Object.entries(analysis.result.result || analysis.result).forEach(([key, value]) => {
      if (value && typeof value === "object") return;
      table.append(el("tr", {}, [el("th", {}, [key]), el("td", {}, [String(value)])]));
    });
    resultBox.append(table);
    if (analysis.chart) resultBox.append(drawChart(analysis.chart));
    resultBox.append(el("a", { href: "/panel/api/analyses/" + analysis.id + "/report" }, ["خروجی گزارش"]));
    const again = el("button", { class: "btn-ghost", type: "button", onclick: () => refill(analysis) }, ["ادامه همین تحلیل"]);
    resultBox.append(again);
  }
  function refill(analysis) {
    toolSelect.value = analysis.tool_key;
    renderFields();
    Object.entries(analysis.inputs || {}).forEach(([key, value]) => {
      if (value && typeof value === "object") {
        Object.entries(value).forEach(([child, inner]) => { const input = fields.querySelector(`[name="${key}.${child}"]`); if (input) input.value = inner; });
      } else { const input = fields.querySelector(`[name="${key}"]`); if (input) input.value = value; }
    });
  }
}

function drawChart(chart) {
  const width = 640;
  const height = 220;
  const values = chart.points.map((point) => point.value);
  const min = Math.min(...values, 0);
  const max = Math.max(...values, 1);
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  svg.setAttribute("class", "chart");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
  const points = chart.points.map((point, index) => {
    const x = 24 + (index * (width - 48)) / Math.max(chart.points.length - 1, 1);
    const y = 20 + ((max - point.value) / (max - min || 1)) * (height - 40);
    return `${x},${y}`;
  }).join(" ");
  path.setAttribute("points", points);
  path.setAttribute("fill", "none");
  path.setAttribute("stroke", "#c46b2f");
  path.setAttribute("stroke-width", "3");
  svg.append(path);
  return el("div", {}, [el("strong", {}, [chart.title]), svg]);
}

async function analysisPage() {
  if (!state.tools.length) state.tools = (await api("/panel/api/engineering/tools")).tools;
  const projects = await api("/panel/api/projects");
  const toolSelect = el("select");
  state.tools.forEach((tool) => toolSelect.append(el("option", { value: tool.key }, [tool.title])));
  const projectSelect = el("select");
  projectSelect.append(el("option", { value: "" }, ["بدون پروژه"]));
  projects.projects.forEach((project) => projectSelect.append(el("option", { value: project.id }, [project.name])));
  const fields = el("div", { class: "form-grid" });
  const output = el("div", { class: "card stack" });
  view.append(el("section", { class: "card stack" }, [
    el("p", { class: "muted" }, ["فقط موتورهای متصل‌شده نمایش داده می‌شوند. بدون اشتراک فعال، اجرای ابزار پولی رد می‌شود. مدیر از سهمیه معاف است."]),
    toolSelect, projectSelect, fields,
    el("button", { class: "btn", type: "button", onclick: run }, ["اجرای تحلیل و ذخیره"]),
  ]), output);
  toolSelect.addEventListener("change", renderFields);
  renderFields();
  let historyNode = sectionList("تحلیل‌های ذخیره‌شده", (await api("/panel/api/analyses")).analyses, (item) => item.tool_title + " · " + item.status + " · " + item.created_at);
  view.append(historyNode);

  function renderFields() {
    fields.replaceChildren();
    const tool = state.tools.find((item) => item.key === toolSelect.value);
    tool.fields.forEach((field) => {
      const name = field.group ? field.group + "." + field.name : field.name;
      const input = field.type === "select" ? el("select", { name }) : el("input", { name, type: field.type === "number" ? "number" : "text", step: "any" });
      if (field.type === "select") field.options.forEach((option) => input.append(el("option", { value: option }, [option])));
      fields.append(el("label", {}, [field.label, input]));
    });
  }
  async function run() {
    const inputs = {};
    fields.querySelectorAll("input, select").forEach((input) => { if (input.value !== "") inputs[input.name] = input.type === "number" ? Number(input.value) : input.value; });
    try {
      const analysis = await api("/panel/api/engineering/run", { method: "POST", body: { tool: toolSelect.value, inputs, project_id: projectSelect.value || null } });
      output.replaceChildren(el("p", {}, [analysis.summary]));
      if (analysis.chart) output.append(drawChart(analysis.chart));
      output.append(el("a", { href: "/panel/api/analyses/" + analysis.id + "/report" }, ["دانلود گزارش"]));
      const fresh = sectionList("تحلیل‌های ذخیره‌شده", (await api("/panel/api/analyses")).analyses, (item) => item.tool_title + " · " + item.status + " · " + item.created_at);
      historyNode.replaceWith(fresh);
      historyNode = fresh;
    } catch (error) {
      output.replaceChildren(el("p", {}, [error.message]));
    }
  }
}

async function plansPage(page) {
  const data = await api("/panel/api/plans");
  data.plans.forEach((plan) => {
    const irr = plan.price_irr ? plan.price_irr.toLocaleString("fa-IR") + " ریال" : "قیمت ریالی هنوز توسط مدیر تعیین نشده است";
    view.append(el("article", { class: "card" }, [
      el("h2", {}, [plan.name_fa]),
      el("p", {}, ["€" + plan.price_eur]),
      el("p", {}, [plan.duration_days ? plan.duration_days + " روز" : "مادام‌العمر"]),
      el("p", { class: "muted" }, [plan.fair_use_note]),
      el("p", {}, ["قیمت ریالی: " + irr]),
      el("p", {}, ["سهمیه: " + plan.quota_limit]),
    ]));
  });
  const pay = data.payments;
  const planSelect = el("select");
  data.plans.forEach((plan) => planSelect.append(el("option", { value: plan.key }, [plan.name_fa])));
  const billing = el("div", { class: "form-grid hidden" });
  const billingFields = {};
  ["first_name", "last_name", "mobile", "address", "postal_code", "country", "city"].forEach((name) => {
    const input = el("input", { name });
    billingFields[name] = input;
    billing.append(el("label", {}, [name, input]));
  });
  const gateway = el("select");
  gateway.append(el("option", { value: "zarinpal" }, ["زرین‌پال، ریال"]));
  gateway.append(el("option", { value: "yekpay" }, ["یک‌پی، یورو"]));
  gateway.addEventListener("change", () => billing.classList.toggle("hidden", gateway.value !== "yekpay"));
  const payButton = el("button", { class: "btn", type: "button", onclick: startPayment }, ["ادامه پرداخت"]);
  const selectedGateway = () => pay.gateways[gateway.value];
  function refreshPayButton() {
    payButton.disabled = !selectedGateway().checkout_enabled;
  }
  gateway.addEventListener("change", refreshPayButton);
  refreshPayButton();
  view.append(el("section", { class: "card stack" }, [
    el("h2", {}, ["درگاه‌ها"]),
    el("p", {}, ["زرین‌پال: " + pay.gateways.zarinpal.reason_fa]),
    el("p", {}, ["یک‌پی: " + pay.gateways.yekpay.reason_fa]),
    el("label", {}, ["اشتراک", planSelect]),
    el("label", {}, ["درگاه", gateway]),
    billing,
    payButton,
  ]));
  if (page === "pay") view.append(el("p", { class: "muted" }, ["تا وقتی اطلاعات معتبر درگاه ثبت نشود، هیچ پرداختی به‌عنوان پرداخت واقعی ذخیره نمی‌شود و اشتراک فعال نمی‌گردد."]));

  async function startPayment() {
    const payload = {
      plan: planSelect.value,
      gateway: gateway.value,
      idempotency_key: crypto.randomUUID(),
    };
    if (gateway.value === "yekpay") {
      payload.billing = {};
      Object.entries(billingFields).forEach(([key, input]) => { payload.billing[key] = input.value; });
    }
    try {
      const result = await api("/panel/api/payments/checkout", { method: "POST", body: payload });
      if (result.redirect_url) location.href = result.redirect_url;
    } catch (error) {
      notice.textContent = error.message;
      notice.classList.remove("hidden");
    }
  }
}

async function txPage() {
  const data = await api("/panel/api/transactions");
  const table = el("table", {}, [el("tr", {}, ["درگاه", "وضعیت", "نوع تسویه", "مبلغ", "زمان"].map((item) => el("th", {}, [item])))]);
  data.transactions.forEach((item) => table.append(el("tr", {}, [
    el("td", {}, [item.gateway]), el("td", {}, [item.status]), el("td", {}, [item.settlement_mode]),
    el("td", {}, [item.amount_minor + " " + item.currency]), el("td", {}, [item.created_at]),
  ])));
  if (!data.transactions.length) view.append(el("p", { class: "muted" }, ["تراکنشی ثبت نشده است."]));
  view.append(el("div", { class: "card" }, [table]));
}

async function settingsPage() {
  const name = el("input", { value: state.user.display_name });
  const theme = el("select");
  ["system", "light", "dark"].forEach((item) => theme.append(el("option", { value: item }, [item === "system" ? "هماهنگ با دستگاه" : item === "light" ? "روشن" : "تیره"])));
  theme.value = state.user.theme;
  view.append(el("form", { class: "card stack", onsubmit: save }, [
    el("p", {}, ["ایمیل: " + state.user.email]),
    el("p", {}, ["نقش سمت سرور: " + (state.user.role === "admin" ? "مدیر" : "کاربر")]),
    el("p", {}, ["گوگل: " + (state.user.google_connected ? "متصل با شناسه گوگل" : "متصل نیست")]),
    el("label", {}, ["نام", name]),
    el("label", {}, ["حالت نمایش", theme]),
    el("button", { class: "btn", type: "submit" }, ["ذخیره تنظیمات"]),
  ]));
  async function save(event) {
    event.preventDefault();
    const result = await api("/panel/api/account", { method: "PATCH", body: { display_name: name.value, theme: theme.value } });
    state.user = result.user; applyTheme(result.user.theme); show("settings");
  }
}

async function adminPage() {
  const overview = await api("/panel/api/admin/overview");
  view.append(el("div", { class: "stats" }, [
    stat("کاربران", overview.users), stat("اشتراک فعال", overview.active_subscriptions), stat("اجرای VIDA", overview.engineering_runs),
  ]));
  const users = await api("/panel/api/admin/users");
  const userBox = el("section", { class: "card stack" }, [el("h2", {}, ["کاربران"])]);
  users.users.forEach((user) => {
    const grantPlan = el("select");
    ["monthly", "annual", "lifetime"].forEach((plan) => grantPlan.append(el("option", { value: plan }, [plan])));
    userBox.append(el("div", { class: "row" }, [
      el("span", {}, [user.email + (user.disabled ? " · غیرفعال" : "")]),
      grantPlan,
      el("button", { class: "btn", type: "button", onclick: () => grant(user.id, grantPlan.value) }, ["اشتراک آزمایشی"]),
      el("button", { class: "btn-ghost", type: "button", onclick: () => toggle(user) }, [user.disabled ? "فعال‌سازی" : "غیرفعال‌سازی"]),
    ]));
  });
  view.append(userBox);
  const plans = await api("/panel/api/plans");
  const planBox = el("section", { class: "card stack" }, [el("h2", {}, ["قیمت ریالی و سهمیه"])]);
  plans.plans.forEach((plan) => {
    const price = el("input", { type: "number", value: plan.price_irr || "", placeholder: "ریال" });
    const quota = el("input", { type: "number", value: plan.quota_limit });
    planBox.append(el("div", { class: "form-grid" }, [
      el("strong", {}, [plan.name_fa]),
      price, quota,
      el("button", { class: "btn", type: "button", onclick: () => savePlan(plan.key, price.value, quota.value) }, ["ذخیره"]),
    ]));
  });
  view.append(planBox);
  const subs = await api("/panel/api/admin/subscriptions");
  const subBox = el("section", { class: "card stack" }, [el("h2", {}, ["اشتراک‌ها"])]);
  subs.subscriptions.forEach((item) => {
    const days = el("input", { type: "number", value: "30" });
    subBox.append(el("div", { class: "row" }, [
      el("span", {}, [item.email + " · " + item.plan_key + " · " + item.status]),
      days,
      el("button", { class: "btn-ghost", type: "button", onclick: () => extend(item.id, days.value) }, ["تمدید"]),
      el("button", { class: "btn-danger", type: "button", onclick: () => cancel(item.id) }, ["لغو"]),
    ]));
  });
  view.append(subBox);
  const txs = await api("/panel/api/admin/transactions");
  view.append(sectionList("تراکنش‌ها", txs.transactions, (item) => item.status + " · " + item.settlement_mode + " · " + item.gateway));
  const events = await api("/panel/api/admin/security-events");
  view.append(sectionList("رویدادهای امنیتی", events.events, (item) => item.event + " · " + item.outcome));
  view.append(el("section", { class: "card" }, [el("h2", {}, ["وضعیت سرویس‌ها"]), el("pre", {}, [JSON.stringify(overview.services, null, 2)])]));

  async function grant(userId, plan) { await api("/panel/api/admin/subscriptions/grant", { method: "POST", body: { user_id: userId, plan } }); show("admin"); }
  async function toggle(user) {
    await api("/panel/api/admin/users/" + user.id + (user.disabled ? "/enable" : "/disable"), { method: "POST", body: {} });
    show("admin");
  }
  async function savePlan(key, price, quota) {
    const body = { quota_limit: Number(quota) };
    if (price !== "") body.price_irr = Number(price);
    await api("/panel/api/admin/plans/" + key, { method: "PUT", body });
    show("admin");
  }
  async function extend(id, days) { await api("/panel/api/admin/subscriptions/" + id + "/extend", { method: "POST", body: { days: Number(days) } }); show("admin"); }
  async function cancel(id) { await api("/panel/api/admin/subscriptions/" + id + "/cancel", { method: "POST", body: {} }); show("admin"); }
}

document.querySelector("#menu-toggle").addEventListener("click", () => document.querySelector("#sidebar").classList.toggle("open"));
document.querySelector("#logout").addEventListener("click", async () => {
  try { await api("/panel/api/auth/logout", { method: "POST", body: {} }); } catch (error) { /* session already gone */ }
  state.user = null; state.csrf = ""; location.href = "/panel/app#/login"; location.reload();
});
document.querySelector("#theme-toggle").addEventListener("click", async () => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  applyTheme(next);
  if (state.user) {
    const result = await api("/panel/api/account", { method: "PATCH", body: { theme: next } });
    state.user = result.user;
  }
});
window.addEventListener("hashchange", route);
boot();
