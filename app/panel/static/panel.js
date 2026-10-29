const state = {
  user: null,
  csrf: "",
  status: null,
  tools: [],
  projects: [],
  conversations: [],
  analyses: [],
  conversation: null,
  analysis: null,
  projectId: "",
  toolKey: "",
  draft: sessionStorage.getItem("vida-draft") || "",
  mode: localStorage.getItem("vida-mode") || "conversation",
  page: "chat",
  id: "",
  busy: false,
  error: "",
  notice: "",
  more: localStorage.getItem("vida-more") === "1",
  modal: null,
  query: "",
  tableSort: { key: "category", dir: 1 },
  tableQuery: "",
  inputs: {},
  scenarioA: "",
  scenarioB: "",
  mobileDock: false,
};

const FIELDS = {
  en: {
    required_daily_energy_kwh: "Daily energy", required_annual_energy_kwh: "Annual energy", peak_load_kw: "Peak load",
    module_power_w: "Module power", available_area_m2: "Area", module_area_m2: "Module area", target_dc_ac_ratio: "DC/AC ratio",
    specific_yield_kwh_per_kwp: "Specific yield", reserve_fraction: "Reserve", voc_v: "Voc", vmp_v: "Vmp", isc_a: "Isc", imp_a: "Imp",
    power_w: "Power", max_dc_voltage_v: "Max DC voltage", mppt_min_voltage_v: "MPPT min", mppt_max_voltage_v: "MPPT max",
    max_input_current_a: "Max current", ac_nominal_power_kw: "AC power", minimum_cell_temperature_c: "Min cell temperature",
    maximum_cell_temperature_c: "Max cell temperature", modules_per_string: "Modules per string", parallel_strings: "Parallel strings",
    required_energy_kwh: "Energy", peak_power_kw: "Peak power", autonomy_hours: "Autonomy", usable_dod: "Usable DoD",
    discharge_efficiency: "Discharge efficiency", battery_module_energy_kwh: "Module energy", battery_module_voltage_v: "Module voltage",
    nominal_system_voltage_v: "System voltage", module_max_continuous_power_kw: "Continuous power", max_c_rate: "C-rate",
    installed_dc_kwp: "Installed DC", annual_specific_yield_kwh_per_kwp: "Annual specific yield", degradation_fraction: "Degradation",
    operating_year: "Operating year", capex: "Capex", annual_opex: "Annual opex", annual_generation_kwh: "Annual generation",
    electricity_value_per_kwh: "Energy value", currency: "Currency", revenue_escalation_fraction: "Revenue growth",
    opex_escalation_fraction: "Opex growth", discount_rate: "Discount rate", project_life_years: "Project life",
    replacement_cost: "Replacement cost", replacement_year: "Replacement year", tax_fraction: "Tax", residual_value: "Residual value",
    cable_id: "Cable id", one_way_length_m: "Length", section_mm2: "Section", resistivity_ohm_mm2_per_m: "Resistivity",
    resistance_temperature_coefficient_per_c: "Temperature coefficient", conductor_temperature_c: "Conductor temperature",
    reference_temperature_c: "Reference temperature", current_a: "Current", voltage_v: "Voltage", circuit: "Circuit",
    operating_hours: "Operating hours", allowable_voltage_drop_fraction: "Drop limit", source: "Source",
  },
  fa: {
    required_daily_energy_kwh: "انرژی روزانه", required_annual_energy_kwh: "انرژی سالانه", peak_load_kw: "بار پیک",
    module_power_w: "توان ماژول", available_area_m2: "مساحت", module_area_m2: "مساحت ماژول", target_dc_ac_ratio: "نسبت DC/AC",
    specific_yield_kwh_per_kwp: "بازده ویژه", reserve_fraction: "ذخیره", required_energy_kwh: "انرژی", peak_power_kw: "توان پیک",
    autonomy_hours: "خوداتکایی", installed_dc_kwp: "توان DC", capex: "سرمایه", annual_opex: "بهره‌برداری",
    annual_generation_kwh: "تولید سالانه", electricity_value_per_kwh: "ارزش انرژی", currency: "واحد",
    cable_id: "شناسه کابل", one_way_length_m: "طول", current_a: "جریان", voltage_v: "ولتاژ", circuit: "مدار", source: "منبع",
  },
};

const METRICS = [
  ["module_count", "modules", ""],
  ["required_dc_kwp", "dcPower", "kWp"],
  ["nominal_dc_kwp", "nominalDc", "kWp"],
  ["annual_energy_kwh", "annualEnergy", "kWh"],
  ["npv", "npv", ""],
  ["irr", "irrMetric", ""],
  ["simple_payback_years", "payback", "yr"],
  ["lcoe_per_kwh", "lcoe", ""],
  ["voltage_drop_v", "voltageDrop", "V"],
  ["voltage_drop_fraction", "dropFraction", ""],
  ["power_loss_w", "powerLoss", "W"],
];

const TOOL_COPY = {
  system_sizing: "toolSystem",
  string_sizing: "toolString",
  bess_sizing: "toolBess",
  yield_estimate: "toolYield",
  financial_model: "toolFinance",
  cable_calculation: "toolCable",
};

const QUICK = [
  ["qPv", "tool", "system_sizing"],
  ["qBess", "tool", "bess_sizing"],
  ["qExergy", "planned", "exergy"],
  ["qFinance", "tool", "financial_model"],
  ["qDocs", "research", ""],
  ["qReport", "report", ""],
];

const landing = document.querySelector("#landing");
const appEl = document.querySelector("#app");
const stage = document.querySelector("#stage");
const nav = document.querySelector("#nav");
const dock = document.querySelector("#dock");
const title = document.querySelector("#title");
const activity = document.querySelector("#activity");
const modal = document.querySelector("#modal");
const modalTitle = document.querySelector("#modal-title");
const modalBody = document.querySelector("#modal-body");

function t(key) { return window.VIDA_I18N.t(key); }
function paintLangSwitch() {
  const label = window.VIDA_I18N.id === "fa" ? "EN" : "فا";
  document.querySelectorAll("[data-action='lang']").forEach((button) => { button.textContent = label; });
}
function locale() { return window.VIDA_I18N.locale(); }

function el(tag, props = {}, children = []) {
  const node = document.createElement(tag);
  Object.entries(props).forEach(([key, value]) => {
    if (key === "class") node.className = value;
    else if (value !== null && value !== undefined) node.setAttribute(key, value);
  });
  children.forEach((child) => node.append(child instanceof Node ? child : document.createTextNode(String(child))));
  return node;
}

function formatNumber(value) {
  if (typeof value !== "number" || !Number.isFinite(value)) return String(value);
  return new Intl.NumberFormat(locale(), { maximumFractionDigits: 4 }).format(value);
}

function formatWhen(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat(locale(), { dateStyle: "medium", timeStyle: "short" }).format(date);
}

function norm(value) {
  return String(value || "").toLowerCase().replace(/ي/g, "ی").replace(/ك/g, "ک").replace(/\s+/g, " ").trim();
}

function errText(error) {
  const code = typeof error === "string" ? error : error && error.code;
  if (!code) return t("error");
  const key = "err_" + code;
  const value = t(key);
  return value === key ? t("error") : value;
}

function toolName(key) { return TOOL_COPY[key] ? t(TOOL_COPY[key]) : key; }

function fieldLabel(field) {
  const lang = window.VIDA_I18N.id === "fa" ? "fa" : "en";
  const label = (FIELDS[lang] && FIELDS[lang][field.name]) || FIELDS.en[field.name] || field.name;
  return label + (field.required ? " *" : "");
}

function applyTheme(theme) {
  if (theme === "light" || theme === "dark") document.documentElement.dataset.theme = theme;
  else document.documentElement.dataset.theme = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function syncMotion() {
  const force = localStorage.getItem("vida-motion") === "reduce";
  const os = matchMedia("(prefers-reduced-motion: reduce)").matches;
  document.documentElement.classList.toggle("reduce-motion", force || os);
}

async function api(path, options = {}) {
  const headers = { "X-VIDA-Panel": "1", ...(options.headers || {}) };
  if (options.body) {
    headers["Content-Type"] = "application/json";
    if (state.csrf) headers["X-CSRF-Token"] = state.csrf;
  }
  const response = await fetch(path, {
    method: options.method || "GET",
    headers,
    body: options.body ? JSON.stringify(options.body) : undefined,
  });
  const text = await response.text();
  const data = text ? JSON.parse(text) : {};
  if (!response.ok) throw Object.assign(new Error(data.code || "error"), { code: data.code, status: response.status });
  return data;
}

function go(page, id) {
  location.hash = "#/" + page + (id ? "/" + id : "");
}

function parseRoute() {
  const raw = (location.hash || "#/chat").replace(/^#\/?/, "");
  const [page, id] = raw.split("/");
  return { page: page || "chat", id: id || "" };
}

function resultBody(analysis) {
  const result = analysis && analysis.result;
  if (!result || typeof result !== "object") return {};
  return result.result && typeof result.result === "object" ? result.result : result;
}

function engine(analysis) {
  return (analysis && analysis.result) || {};
}

function metricCards(analysis) {
  const body = resultBody(analysis);
  const cards = METRICS.filter(([key]) => typeof body[key] === "number" || (typeof body[key] === "string" && body[key] !== ""));
  const wrap = el("div", { class: "metrics" });
  if (!cards.length) {
    wrap.append(el("p", { class: "muted" }, [t("noData")]));
    return wrap;
  }
  cards.forEach(([key, label, unit]) => {
    wrap.append(el("article", { class: "metric" }, [
      el("span", {}, [t(label)]),
      el("b", { class: "num" }, [formatNumber(body[key])]),
      unit ? el("small", { class: "ltr" }, [unit]) : el("small", {}, [t("calculated")]),
    ]));
  });
  return wrap;
}

function drawChart(chart, toolKey) {
  const width = 640;
  const height = 220;
  const values = chart.points.map((point) => point.value);
  const min = Math.min(...values, 0);
  const max = Math.max(...values, 1);
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  svg.setAttribute("role", "img");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
  path.setAttribute("points", chart.points.map((point, index) => {
    const x = 24 + (index * (width - 48)) / Math.max(chart.points.length - 1, 1);
    const y = 20 + ((max - point.value) / (max - min || 1)) * (height - 40);
    return `${x},${y}`;
  }).join(" "));
  path.setAttribute("fill", "none");
  path.setAttribute("stroke", "#19D3E6");
  path.setAttribute("stroke-width", "3");
  svg.append(path);
  const label = toolKey === "financial_model" ? t("cashFlow") : toolKey === "yield_estimate" ? t("monthlyEnergy") : chart.title;
  return el("div", {}, [el("strong", {}, [label]), svg]);
}

function renderMarkdown(text) {
  const root = el("div", { class: "md" });
  let pre = null;
  String(text || "").split("\n").forEach((line) => {
    if (line.startsWith("```")) {
      if (pre) { root.append(pre); pre = null; }
      else pre = el("pre", { class: "eq", dir: "ltr" });
      return;
    }
    if (pre) { pre.append(line + "\n"); return; }
    if (line.startsWith("# ")) root.append(el("h2", {}, [line.slice(2)]));
    else if (line.startsWith("## ")) root.append(el("h3", {}, [line.slice(3)]));
    else if (line.startsWith("- ")) root.append(el("p", {}, [line.slice(2)]));
    else if (line.trim()) root.append(el("p", {}, [line]));
  });
  if (pre) root.append(pre);
  return root;
}

function readInputs(root) {
  const inputs = {};
  root.querySelectorAll("[data-field]").forEach((input) => {
    if (input.value !== "") inputs[input.getAttribute("data-field")] = input.type === "number" ? Number(input.value) : input.value;
  });
  return inputs;
}

function fieldGrid(tool) {
  const grid = el("div", { class: "form-grid", id: "fields" });
  if (!tool) return grid;
  tool.fields.forEach((field) => {
    const name = field.group ? field.group + "." + field.name : field.name;
    const input = field.type === "select"
      ? el("select", { "data-field": name })
      : el("input", { "data-field": name, type: field.type === "number" ? "number" : "text", step: "any" });
    if (field.type === "select") field.options.forEach((option) => input.append(el("option", { value: option }, [option])));
    if (state.inputs[name] != null && state.inputs[name] !== "") input.value = state.inputs[name];
    grid.append(el("label", {}, [fieldLabel(field), input]));
  });
  return grid;
}

function setActivity(text) {
  activity.textContent = text || "";
}

function layout() {
  const dockOn = state.page === "chat" && state.mode === "engineering" && !!state.analysis && (window.innerWidth > 980 || state.mobileDock);
  appEl.classList.toggle("dock-open", dockOn);
  appEl.classList.toggle("nav-collapsed", localStorage.getItem("vida-nav") === "collapsed" && window.innerWidth > 980);
}

async function boot() {
  const pack = await fetch("/panel/assets/locales.json").then((response) => response.json());
  let lang = localStorage.getItem("vida-lang") || window.VIDA_I18N.detect();
  if (!pack[lang]) lang = "en";
  localStorage.setItem("vida-lang", lang);
  window.VIDA_I18N.init(pack, lang);
  syncMotion();
  applyTheme(localStorage.getItem("vida-theme") || "dark");
  state.status = await api("/panel/api/status");
  try {
    const session = await api("/panel/api/session");
    state.user = session.user;
    state.csrf = session.csrf_token;
    applyTheme(session.user.theme || "dark");
    if (session.user.ui_language && pack[session.user.ui_language]) {
      window.VIDA_I18N.set(session.user.ui_language);
      localStorage.setItem("vida-lang", session.user.ui_language);
      localStorage.setItem("vida-lang-explicit", "1");
    }
  } catch (error) {
    state.user = null;
  }
  const params = new URLSearchParams(location.search);
  if (params.get("notice")) state.notice = errText(params.get("notice"));
  route();
}

function route() {
  const appPath = location.pathname.startsWith("/panel/app");
  if (!appPath) {
    landing.classList.remove("hidden");
    appEl.classList.add("hidden");
    window.VIDA_I18N.apply(landing);
    paintLangSwitch();
    return;
  }
  landing.classList.add("hidden");
  appEl.classList.remove("hidden");
  const next = parseRoute();
  state.page = next.page;
  state.id = next.id;
  show().catch((error) => {
    stage.replaceChildren(el("p", { class: "activity" }, [errText(error)]));
  });
}

async function show() {
  if (!state.user && state.page !== "login") state.page = "login";
  if (state.user && state.page === "login") state.page = localStorage.getItem("vida-home") || "chat";
  layout();
  paintNav();
  setActivity(state.notice || state.error);
  title.textContent = t(pageTitle(state.page));
  stage.replaceChildren();
  document.querySelector("#stage-actions").replaceChildren(...stageActions());
  paintLangSwitch();
  if (state.page === "login") return loginPage();
  if (state.page === "chat") return chatPage();
  if (state.page === "dashboard") return dashboardPage();
  if (state.page === "projects") return projectsPage();
  if (state.page === "project") return projectPage();
  if (state.page === "canvas") return canvasPage();
  if (state.page === "workflow") return workflowPage();
  if (state.page === "scenarios") return scenarioPage();
  if (state.page === "reports") return reportsPage();
  if (state.page === "tools") return toolsPage();
  if (state.page === "research") return researchPage();
  if (state.page === "plans") return plansPage();
  if (state.page === "settings") return settingsPage();
  if (state.page === "admin") return adminPage();
  go("chat");
}

function pageTitle(page) {
  return {
    login: "login", chat: "navChat", dashboard: "navDash", projects: "navProjects", project: "navProjects",
    canvas: "navCanvas", workflow: "navWorkflow", scenarios: "navScenarios", reports: "navReports",
    tools: "navTools", research: "modeResearch", plans: "navPlans", settings: "navSettings", admin: "navAdmin",
  }[page] || "brand";
}

function paintNav() {
  nav.replaceChildren();
  nav.append(el("a", { class: "brand", href: "/panel", "aria-label": "VIDA AI" }, [
    el("img", { class: "logo-mark", src: "/panel/assets/vida-logo.png", alt: "" }),
  ]));
  if (!state.user) return;
  const add = (page, key) => {
    const button = el("button", { class: "nav-item", type: "button", "data-action": "nav", "data-page": page }, [
      el("span", { class: "label" }, [t(key)]),
    ]);
    if (page === state.page) button.setAttribute("aria-current", "page");
    nav.append(button);
  };
  nav.append(el("button", { class: "btn", type: "button", "data-action": "new-chat" }, [el("span", { class: "label" }, [t("navNew")])]));
  nav.append(el("button", { class: "nav-item", type: "button", "data-action": "palette" }, [el("span", { class: "label" }, [t("navSearch")])]));
  add("chat", "navChat");
  const recent = el("div", { class: "recent" });
  state.conversations.slice(0, 6).forEach((item) => {
    const button = el("button", { class: "list-btn", type: "button", "data-action": "open-chat", "data-id": item.id }, [item.title]);
    recent.append(button);
  });
  nav.append(recent);
  add("dashboard", "navDash");
  add("projects", "navProjects");
  add("canvas", "navCanvas");
  const more = el("button", { class: "nav-item", type: "button", "data-action": "more" }, [el("span", { class: "label" }, [t(state.more ? "collapse" : "navMore")])]);
  nav.append(more);
  if (state.more || ["workflow", "scenarios", "reports", "tools"].includes(state.page)) {
    add("workflow", "navWorkflow");
    add("scenarios", "navScenarios");
    add("reports", "navReports");
    add("tools", "navTools");
  }
  add("plans", "navPlans");
  add("settings", "navSettings");
  if (state.user.role === "admin") add("admin", "navAdmin");
  nav.append(el("button", { class: "nav-item", type: "button", "data-action": "collapse" }, [el("span", { class: "label" }, [t("collapse")])]));
  nav.append(el("p", { class: "muted label" }, [state.user.display_name]));
}

function stageActions() {
  const langBtn = el("button", { class: "btn-ghost", type: "button", "data-action": "lang" }, [t("lang")]);
  const themeBtn = el("button", { class: "btn-ghost", type: "button", "data-action": "theme" }, [t("theme")]);
  if (!state.user || state.page === "login") return [langBtn, themeBtn];
  return [
    el("div", { class: "modes" }, ["conversation", "engineering", "research", "project", "report"].map((mode) => {
      const key = "mode" + mode[0].toUpperCase() + mode.slice(1);
      const button = el("button", { class: "btn-ghost", type: "button", "data-action": "mode", "data-mode": mode }, [t(key)]);
      if (state.mode === mode) button.setAttribute("aria-pressed", "true");
      return button;
    })),
    langBtn,
    themeBtn,
  ];
}

function loginPage() {
  title.textContent = t("login");
  const email = el("input", { type: "email", id: "email", autocomplete: "username" });
  const code = el("input", { id: "code", inputmode: "numeric", maxlength: "6", autocomplete: "one-time-code" });
  stage.append(el("div", { class: "split" }, [
    el("div", { class: "split-copy" }, [
      el("img", { class: "hero-logo", src: "/panel/assets/vida-logo.png", alt: "" }),
      el("h2", {}, [t("splitTitle")]),
      el("p", { class: "muted" }, [t("splitBody")]),
    ]),
    el("form", { class: "card stack", id: "login-form" }, [
      el("h2", {}, [t("login")]),
      el("label", {}, [t("email"), email]),
      el("button", { class: "btn", type: "button", "data-action": "send-code" }, [t("sendCode")]),
      el("label", {}, [t("code"), code]),
      el("button", { class: "btn", type: "button", "data-action": "verify-code" }, [t("continueBtn")]),
      state.status.google_login
        ? el("a", { class: "btn", href: "/panel/api/auth/google/start" }, [t("google")])
        : el("p", { class: "muted" }, [t("googleOff")]),
    ]),
  ]));
}

async function ensureLists() {
  if (!state.tools.length) state.tools = (await api("/panel/api/engineering/tools")).tools;
  const [projects, conversations, analyses] = await Promise.all([
    api("/panel/api/projects"),
    api("/panel/api/conversations"),
    api("/panel/api/analyses"),
  ]);
  state.projects = projects.projects;
  state.conversations = conversations.conversations;
  state.analyses = analyses.analyses;
}

async function chatPage() {
  await ensureLists();
  paintNav();
  const shell = el("div", { class: "chat-shell" });
  if (!state.conversation && !state.conversations.length) shell.append(welcome());
  else if (!state.conversation) shell.append(welcome());
  const thread = el("div", { class: "thread", id: "thread" });
  if (state.conversation) paintThread(thread);
  if (state.busy) thread.append(el("div", { class: "skeleton" }));
  shell.append(thread);
  shell.append(composer());
  stage.append(shell);
  paintDock();
  const box = stage.querySelector("#draft");
  if (box && document.activeElement !== box) box.value = state.draft;
}

function welcome() {
  const box = el("div", { class: "welcome" }, [
    el("img", { class: "logo-mark", src: "/panel/assets/vida-logo.png", alt: "" }),
    el("h2", {}, [t("hello")]),
    el("p", { class: "muted" }, [t("helloSub")]),
  ]);
  const quick = el("div", { class: "quick" });
  QUICK.forEach(([key, kind, tool]) => {
    quick.append(el("button", { type: "button", "data-action": "quick", "data-kind": kind, "data-tool": tool }, [
      t(key),
      el("small", {}, [kind === "planned" || kind === "research" ? t("planned") : t("available")]),
    ]));
  });
  box.append(quick);
  return box;
}

function paintThread(thread) {
  (state.conversation.messages || []).forEach((message) => {
    const text = message.content === "NO_LANGUAGE_MODEL" ? t("noModel") : message.content;
    const bubble = el("div", { class: "bubble " + message.role, dir: "auto" }, [text]);
    if (message.role === "assistant") {
      const actions = el("div", { class: "actions" });
      actions.append(el("button", { class: "btn-ghost", type: "button", "data-action": "copy", "data-text": text }, [t("copy")]));
      if (message.analysis_id) {
        actions.append(el("button", { class: "btn-ghost", type: "button", "data-action": "open-analysis", "data-id": message.analysis_id }, [t("openCanvas")]));
        actions.append(el("a", { class: "btn-ghost", href: "/panel/api/analyses/" + message.analysis_id + "/report" }, [t("download")]));
      }
      bubble.append(actions);
    } else {
      bubble.append(el("div", { class: "actions" }, [
        el("button", { class: "btn-ghost", type: "button", "data-action": "edit", "data-text": message.content }, [t("edit")]),
      ]));
    }
    thread.append(bubble);
  });
}

function composer() {
  const project = el("select", { id: "project" });
  project.append(el("option", { value: "" }, [t("noProject")]));
  state.projects.forEach((item) => project.append(el("option", { value: item.id }, [item.name])));
  project.value = state.projectId;
  const tool = el("select", { id: "tool" });
  tool.append(el("option", { value: "" }, [t("noTool")]));
  state.tools.forEach((item) => tool.append(el("option", { value: item.key }, [toolName(item.key)])));
  tool.value = state.toolKey;
  const selected = state.tools.find((item) => item.key === state.toolKey);
  const draft = el("textarea", { id: "draft", dir: "auto", lang: "", spellcheck: "false", placeholder: t("placeholder") });
  draft.value = state.draft;
  const attach = el("button", { class: "btn-ghost", type: "button", "aria-disabled": "true", disabled: "true" }, [t("attachPlanned")]);
  return el("form", { class: "composer", id: "composer" }, [
    el("div", { class: "row" }, [project, tool, attach]),
    fieldGrid(selected),
    draft,
    el("div", { class: "row spread" }, [
      el("span", { class: "muted" }, [t("keyboardHint")]),
      el("button", { class: "btn", type: "submit" }, [state.busy ? t("loading") : t("send")]),
    ]),
  ]);
}

function paintDock() {
  dock.replaceChildren();
  if (!(state.page === "chat" && state.mode === "engineering" && state.analysis)) return;
  dock.append(el("div", { class: "resize", "data-action": "resize", role: "separator" }));
  dock.append(canvasView(state.analysis));
}

function canvasView(analysis) {
  const tabs = canvasTabs(analysis);
  const current = tabs.includes(state.canvasTab) ? state.canvasTab : tabs[0];
  state.canvasTab = current;
  const bar = el("div", { class: "modes" });
  tabs.forEach((tab) => {
    const button = el("button", { class: "btn-ghost", type: "button", "data-action": "tab", "data-tab": tab }, [t(tab)]);
    if (tab === current) button.setAttribute("aria-pressed", "true");
    bar.append(button);
  });
  const body = el("div", { id: "canvas-body" });
  body.append(canvasPane(analysis, current));
  return el("div", { class: "stack" }, [el("h2", {}, [toolName(analysis.tool_key)]), bar, body]);
}

function canvasTabs(analysis) {
  const pack = engine(analysis);
  const tabs = [];
  if (METRICS.some(([key]) => typeof resultBody(analysis)[key] === "number")) tabs.push("overview");
  if (analysis.inputs && Object.keys(analysis.inputs).length) tabs.push("inputs");
  if (pack.assumptions && pack.assumptions.length) tabs.push("assumptions");
  if ((pack.equations && pack.equations.length) || (pack.checks && pack.checks.length)) tabs.push("calculations");
  if (analysis.chart) tabs.push("charts");
  tabs.push("trace");
  tabs.push("report");
  return tabs;
}

function canvasPane(analysis, tab) {
  const pack = engine(analysis);
  if (tab === "overview") return metricCards(analysis);
  if (tab === "inputs") return definitionList(flattenInputs(analysis.inputs), t("userValue"));
  if (tab === "assumptions") return textList(pack.assumptions, t("engineText"));
  if (tab === "calculations") {
    const wrap = el("div", { class: "stack" });
    if (pack.equations && pack.equations.length) wrap.append(el("pre", { class: "eq", dir: "ltr" }, [pack.equations.join("\n")]));
    if (pack.checks) wrap.append(checksTable(pack.checks));
    return wrap;
  }
  if (tab === "charts") return analysis.chart ? drawChart(analysis.chart, analysis.tool_key) : el("p", { class: "muted" }, [t("noChart")]);
  if (tab === "report") {
    const wrap = el("div", {}, [
      el("p", { class: "muted" }, [t("reportHint")]),
      renderMarkdown(analysis.report_markdown || analysis.summary || ""),
      el("div", { class: "row" }, [
        el("a", { class: "btn", href: "/panel/api/analyses/" + analysis.id + "/report" }, [t("exportMd")]),
        el("button", { class: "btn-ghost", type: "button", disabled: "true" }, [t("noPdf")]),
      ]),
    ]);
    return wrap;
  }
  return el("div", { class: "stack" }, [
    el("p", {}, [t("calculated") + " · " + (pack.status || "—")]),
    el("p", {}, [t("timestamp") + ": " + formatWhen(analysis.created_at)]),
    el("p", { class: "ltr" }, [t("model") + ": " + analysis.tool_key]),
    el("p", { class: "muted" }, [t("traceHint")]),
    textList(pack.limitations || [], t("limitation")),
  ]);
}

function flattenInputs(inputs, prefix) {
  const rows = [];
  Object.entries(inputs || {}).forEach(([key, value]) => {
    const name = prefix ? prefix + "." + key : key;
    if (value && typeof value === "object") rows.push(...flattenInputs(value, name));
    else rows.push([name, value]);
  });
  return rows;
}

function definitionList(rows, caption) {
  const wrap = el("div", { class: "stack" }, [el("p", { class: "muted" }, [caption])]);
  rows.forEach(([key, value]) => wrap.append(el("p", {}, [el("span", { class: "muted" }, [key + ": "]), el("span", { class: "num" }, [typeof value === "number" ? formatNumber(value) : String(value)])])));
  return wrap;
}

function textList(items, caption) {
  const wrap = el("div", { class: "stack" }, [el("p", { class: "muted" }, [caption])]);
  (items || []).forEach((item) => wrap.append(el("p", { dir: "auto" }, [String(item)])));
  if (!items || !items.length) wrap.append(el("p", { class: "muted" }, [t("empty")]));
  return wrap;
}

function checksTable(checks) {
  const query = norm(state.tableQuery);
  let rows = checks.filter((item) => !query || norm(JSON.stringify(item)).includes(query));
  const key = state.tableSort.key;
  rows = rows.slice().sort((a, b) => String(a[key] || "").localeCompare(String(b[key] || "")) * state.tableSort.dir);
  const table = el("table");
  const head = el("tr");
  ["category", "status", "reason", "source"].forEach((column) => {
    head.append(el("th", { "data-action": "sort", "data-key": column }, [column]));
  });
  table.append(head);
  rows.forEach((item) => table.append(el("tr", {}, [
    el("td", {}, [item.category || ""]),
    el("td", {}, [item.status || ""]),
    el("td", { dir: "auto" }, [item.reason || ""]),
    el("td", {}, [item.source || ""]),
  ])));
  return el("div", { class: "stack" }, [
    el("input", { id: "table-query", placeholder: t("filter"), value: state.tableQuery }),
    table,
    el("button", { class: "btn-ghost", type: "button", "data-action": "csv" }, [t("csv")]),
    el("p", { class: "muted" }, [t("noExcel")]),
  ]);
}

async function loadAnalysis(id) {
  state.analysis = await api("/panel/api/analyses/" + id);
  return state.analysis;
}

async function dashboardPage() {
  const data = await api("/panel/api/dashboard");
  await ensureLists();
  const sub = data.subscription;
  stage.append(el("section", { class: "card stack" }, [
    el("h2", {}, [t("dashLead")]),
    el("a", { class: "btn", href: "#/chat" }, [t("startEngineering")]),
  ]));
  stage.append(el("div", { class: "metrics" }, [
    stat(t("subscription"), sub.plan_key === "admin" ? t("adminRole") : (sub.plan_name_fa ? planLabel(sub) : t("none"))),
    stat(t("quota"), sub.unlimited ? t("unlimited") : (sub.quota_used + " / " + sub.quota_limit)),
    stat(t("endDate"), sub.lifetime ? t("noExpiry") : formatWhen(sub.expires_at)),
  ]));
  if (!sub.active && state.user.role !== "admin") stage.append(el("p", { class: "activity" }, [t("subExpired")]));
  stage.append(listCard(t("navProjects"), data.recent_projects, (item) => item.name, "projects"));
  stage.append(listCard(t("recentChats"), state.conversations.slice(0, 4), (item) => item.title, "chat"));
  stage.append(el("p", { class: "muted" }, [t("toolsReady") + ": " + state.tools.length]));
}

function stat(label, value) {
  return el("article", { class: "metric" }, [el("span", {}, [label]), el("b", {}, [value])]);
}

function planLabel(sub) {
  const names = { monthly: t("monthly"), annual: t("annual"), lifetime: t("lifetime"), admin: t("adminRole") };
  return names[sub.plan_key] || sub.plan_name_fa || t("none");
}

function listCard(heading, items, label) {
  const list = el("div", { class: "stack" });
  (items || []).forEach((item) => list.append(el("div", {}, [label(item)])));
  if (!items || !items.length) list.append(el("p", { class: "muted" }, [t("empty")]));
  return el("section", { class: "card" }, [el("h2", {}, [heading]), list]);
}

async function projectsPage() {
  await ensureLists();
  const search = el("input", { id: "project-search", placeholder: t("searchProjects") });
  const name = el("input", { id: "project-name" });
  const note = el("textarea", { id: "project-note" });
  stage.append(el("form", { class: "card stack", id: "project-form" }, [
    el("h2", {}, [t("newProject")]),
    el("label", {}, [t("name"), name]),
    el("label", {}, [t("note"), note]),
    el("button", { class: "btn", type: "submit" }, [t("save")]),
  ]));
  stage.append(search);
  const list = el("div", { class: "stack", id: "project-list" });
  paintProjects(list, "");
  stage.append(list);
}

function paintProjects(list, query) {
  list.replaceChildren();
  state.projects.filter((item) => !query || norm(item.name).includes(norm(query))).forEach((project) => {
    list.append(el("article", { class: "card row spread" }, [
      el("button", { class: "list-btn", type: "button", "data-action": "nav", "data-page": "project", "data-id": project.id }, [project.name]),
      el("button", { class: "btn-danger", type: "button", "data-action": "archive", "data-id": project.id }, [t("archive")]),
    ]));
  });
  if (!state.projects.length) list.append(el("p", { class: "muted" }, [t("noProjects")]));
}

async function projectPage() {
  const project = await api("/panel/api/projects/" + state.id);
  await ensureLists();
  const name = el("input", { id: "rename", value: project.name });
  const linked = state.conversations.filter((item) => item.project_id === project.id);
  const analyses = state.analyses.filter((item) => item.project_id === project.id);
  stage.append(el("section", { class: "card stack" }, [
    el("h2", {}, [project.name]),
    project.description ? el("p", {}, [project.description]) : el("p", { class: "muted" }, [t("empty")]),
    el("label", {}, [t("rename"), name]),
    el("div", { class: "row" }, [
      el("button", { class: "btn", type: "button", "data-action": "rename", "data-id": project.id }, [t("save")]),
      el("button", { class: "btn", type: "button", "data-action": "use-project", "data-id": project.id }, [t("linkHint")]),
    ]),
  ]));
  stage.append(listCard(t("conversations"), linked, (item) => item.title));
  stage.append(listCard(t("analyses"), analyses, (item) => toolName(item.tool_key) + " · " + formatWhen(item.created_at)));
  stage.append(el("p", { class: "muted" }, [t("activityEmpty")]));
}

async function canvasPage() {
  await ensureLists();
  if (!state.analyses.length) {
    stage.append(el("p", { class: "muted" }, [t("noAnalyses")]));
    return;
  }
  const id = state.id || state.analysis && state.analysis.id || state.analyses[0].id;
  const analysis = await loadAnalysis(id);
  stage.append(canvasView(analysis));
}

async function workflowPage() {
  await ensureLists();
  stage.append(el("p", { class: "muted" }, [t("workflowHint")]));
  if (!state.analyses.length) {
    stage.append(el("p", {}, [t("workflowEmpty")]));
    return;
  }
  const select = el("select", { id: "workflow-id" });
  state.analyses.forEach((item) => select.append(el("option", { value: item.id }, [toolName(item.tool_key) + " · " + formatWhen(item.created_at)])));
  if (state.id) select.value = state.id;
  stage.append(select);
  const analysis = await loadAnalysis(select.value);
  stage.append(workflowNodes(analysis));
}

function workflowNodes(analysis) {
  const pack = engine(analysis);
  const status = pack.status || "NOT_CHECKED";
  const nodes = [
    [t("nodeInputs"), "ok", Object.keys(analysis.inputs || {}).length + ""],
    [t("nodeValidation"), status === "FAIL" ? "bad" : status === "PASS" ? "ok" : "wait", status],
    [t("nodeModel"), "ok", analysis.tool_key],
    [t("nodeResult"), "ok", t("calculated")],
    [t("nodeReport"), "ok", t("exportMd")],
  ];
  const wrap = el("div", { class: "nodes card" });
  nodes.forEach(([name, kind, detail]) => {
    wrap.append(el("div", { class: "node " + kind }, [el("i"), el("div", {}, [el("strong", {}, [name]), el("div", { class: "muted ltr" }, [detail])])]));
  });
  return wrap;
}

async function scenarioPage() {
  await ensureLists();
  stage.append(el("p", { class: "muted" }, [t("scenarioHint")]));
  if (state.analyses.length < 2) {
    stage.append(el("p", {}, [t("pickLeft")]));
    return;
  }
  const left = el("select", { id: "scenario-a" });
  const right = el("select", { id: "scenario-b" });
  state.analyses.forEach((item) => {
    const label = toolName(item.tool_key) + " · " + formatWhen(item.created_at);
    left.append(el("option", { value: item.id }, [label]));
    right.append(el("option", { value: item.id }, [label]));
  });
  left.value = state.scenarioA || state.analyses[0].id;
  right.value = state.scenarioB || state.analyses[1].id;
  stage.append(el("div", { class: "form-grid" }, [left, right]));
  stage.append(el("button", { class: "btn", type: "button", "data-action": "compare" }, [t("compare")]));
  const host = el("div", { id: "compare-host" });
  stage.append(host);
  if (state.scenarioA && state.scenarioB) await paintCompare(host);
}

async function paintCompare(host) {
  const a = await api("/panel/api/analyses/" + (state.scenarioA));
  const b = await api("/panel/api/analyses/" + (state.scenarioB));
  host.replaceChildren();
  if (a.tool_key !== b.tool_key) {
    host.append(el("p", {}, [t("sameTool")]));
    return;
  }
  const left = resultBody(a);
  const right = resultBody(b);
  const table = el("table");
  table.append(el("tr", {}, [t("delta"), "A", "B"].map((item) => el("th", {}, [item]))));
  METRICS.forEach(([key, label]) => {
    if (typeof left[key] !== "number" || typeof right[key] !== "number") return;
    const diff = right[key] - left[key];
    const mark = diff === 0 ? t("equal") : diff > 0 ? t("higher") : t("lower");
    table.append(el("tr", {}, [
      el("td", {}, [t(label)]),
      el("td", { class: "num" }, [formatNumber(left[key])]),
      el("td", { class: "num " + (diff > 0 ? "diff-up" : diff < 0 ? "diff-down" : "") }, [formatNumber(right[key]) + " · " + mark]),
    ]));
  });
  host.append(table);
}

async function reportsPage() {
  await ensureLists();
  stage.append(el("p", { class: "muted" }, [t("reportHint")]));
  if (!state.analyses.length) {
    stage.append(el("p", {}, [t("reportEmpty")]));
    return;
  }
  const select = el("select", { id: "report-id" });
  state.analyses.forEach((item) => select.append(el("option", { value: item.id }, [toolName(item.tool_key)])));
  stage.append(select);
  const analysis = await loadAnalysis(select.value);
  stage.append(canvasPane(analysis, "report"));
}

function researchPage() {
  stage.append(el("section", { class: "card stack" }, [
    el("h2", {}, [t("modeResearch")]),
    el("span", { class: "badge wait" }, [t("planned")]),
    el("p", {}, [t("docsName")]),
    el("p", { class: "muted" }, [t("researchHint")]),
  ]));
}

async function toolsPage() {
  await ensureLists();
  const blocks = [
    ["librarySolar", ["system_sizing", "string_sizing", "yield_estimate", "bess_sizing"]],
    ["libraryEcon", ["financial_model", "cable_calculation"]],
    ["librarySystems", []],
    ["libraryResearch", []],
    ["libraryIntegrations", []],
  ];
  blocks.forEach(([titleKey, keys]) => {
    const card = el("section", { class: "card stack" }, [el("h2", {}, [t(titleKey)])]);
    keys.forEach((key) => card.append(toolRow(toolName(key), "available", key)));
    if (titleKey === "librarySystems") card.append(toolRow(t("exergyName"), "planned"));
    if (titleKey === "libraryResearch") card.append(toolRow(t("docsName"), "planned"));
    if (titleKey === "libraryIntegrations") card.append(toolRow("SolarSanj", state.status.connector_pull ? "available" : "planned"));
    stage.append(card);
  });
  const connector = await api("/panel/api/connectors/solarsanj");
  if ((connector.requests && connector.requests.length) || (connector.grants && connector.grants.length)) {
    const box = el("section", { class: "card stack" }, [el("h2", {}, [t("connector")])]);
    connector.requests.forEach((item) => {
      const row = el("div", { class: "row" }, [item.external_project_id + " · " + item.status]);
      if (item.status === "pending" && state.projects.length) {
        const select = el("select", { id: "grant-" + item.id });
        state.projects.forEach((project) => select.append(el("option", { value: project.id }, [project.name])));
        row.append(select, el("button", { class: "btn", type: "button", "data-action": "approve", "data-id": item.id }, [t("approve")]));
      }
      box.append(row);
    });
    connector.grants.filter((grant) => grant.status === "active").forEach((grant) => {
      box.append(el("button", { class: "btn-danger", type: "button", "data-action": "revoke", "data-id": grant.id }, [t("revoke")]));
    });
    stage.append(box);
  }
}

function toolRow(label, status, key) {
  const row = el("div", { class: "row spread" }, [
    el("strong", {}, [label]),
    el("span", { class: "badge " + (status === "available" ? "ok" : "wait") }, [t(status)]),
  ]);
  if (key) row.append(el("button", { class: "btn-ghost", type: "button", "data-action": "quick", "data-kind": "tool", "data-tool": key }, [t("run")]));
  return row;
}

async function plansPage() {
  const data = await api("/panel/api/plans");
  const sub = await api("/panel/api/subscription");
  stage.append(el("div", { class: "metrics" }, [
    stat(t("activePlan"), planLabel(sub)),
    stat(t("renewal"), sub.lifetime ? t("noExpiry") : formatWhen(sub.expires_at)),
    stat(t("quota"), sub.unlimited ? t("unlimited") : String(sub.quota_used + " / " + sub.quota_limit)),
  ]));
  const cards = el("div", { class: "grid-3" });
  data.plans.forEach((plan) => {
    const irr = plan.price_irr ? formatNumber(plan.price_irr) + " " + t("irr") : "—";
    cards.append(el("article", { class: "card price" }, [
      el("h2", {}, [planName(plan)]),
      el("p", { class: "euro" }, ["€" + plan.price_eur]),
      el("p", { class: "muted" }, [plan.duration_days ? String(plan.duration_days) : t("noExpiry")]),
      el("p", {}, [irr]),
      plan.key === "lifetime" ? el("p", { class: "muted" }, [t("lifetimeNote")]) : el("span"),
    ]));
  });
  stage.append(cards);
  stage.append(el("p", { class: "muted" }, [t("priceNote")]));
  const planSelect = el("select", { id: "pay-plan" });
  data.plans.forEach((plan) => planSelect.append(el("option", { value: plan.key }, [planName(plan)])));
  const gateway = el("select", { id: "pay-gateway" });
  gateway.append(el("option", { value: "zarinpal" }, [t("zarinpal") + " · " + t("irr")]));
  gateway.append(el("option", { value: "yekpay" }, [t("yekpay") + " · EUR"]));
  const billing = el("div", { class: "form-grid hidden", id: "billing" });
  [["first_name", "billingFirst"], ["last_name", "billingLast"], ["mobile", "billingMobile"], ["address", "billingAddress"], ["postal_code", "billingPostal"], ["country", "billingCountry"], ["city", "billingCity"]].forEach(([field, key]) => {
    billing.append(el("label", {}, [t(key), el("input", { "data-bill": field })]));
  });
  const button = el("button", { class: "btn", type: "button", id: "pay-button", "data-action": "pay" }, [t("payNow")]);
  const note = el("p", { class: "muted", id: "pay-note" });
  stage.append(el("section", { class: "card stack" }, [
    el("label", {}, [t("navPlans"), planSelect]),
    el("label", {}, [t("gateway"), gateway]),
    note, billing, button,
  ]));
  const refresh = () => {
    const current = data.payments.gateways[gateway.value];
    button.disabled = !current.checkout_enabled;
    note.textContent = current.checkout_enabled ? t("on") : t("liveOff");
    billing.classList.toggle("hidden", gateway.value !== "yekpay");
  };
  gateway.addEventListener("change", refresh);
  refresh();
  stage.append(el("h2", {}, [t("history")]));
  const txs = await api("/panel/api/transactions");
  if (!txs.transactions.length) stage.append(el("p", { class: "muted" }, [t("empty")]));
  else {
    const table = el("table");
    txs.transactions.forEach((item) => table.append(el("tr", {}, [
      el("td", {}, [item.gateway]), el("td", {}, [item.status]), el("td", { class: "num" }, [item.amount_minor + " " + item.currency]), el("td", {}, [formatWhen(item.created_at)]),
    ])));
    stage.append(table);
  }
}

function planName(plan) { return window.VIDA_I18N.id === "fa" ? plan.name_fa : plan.name; }

async function settingsPage() {
  const name = el("input", { id: "display-name", value: state.user.display_name });
  const theme = el("select", { id: "theme" });
  ["system", "light", "dark"].forEach((item) => theme.append(el("option", { value: item }, [t(item)])));
  theme.value = state.user.theme || "system";
  const motion = el("select", { id: "motion" });
  motion.append(el("option", { value: "system" }, [t("followSystem")]));
  motion.append(el("option", { value: "reduce" }, [t("reduce")]));
  motion.value = localStorage.getItem("vida-motion") === "reduce" ? "reduce" : "system";
  const home = el("select", { id: "home" });
  home.append(el("option", { value: "chat" }, [t("homeChat")]));
  home.append(el("option", { value: "dashboard" }, [t("homeDash")]));
  home.value = localStorage.getItem("vida-home") || "chat";
  stage.append(el("form", { class: "card stack", id: "settings-form" }, [
    el("p", {}, [state.user.email]),
    el("p", {}, [t("role") + ": " + (state.user.role === "admin" ? t("adminRole") : t("member"))]),
    el("p", {}, [t("googleState") + ": " + (state.user.google_connected ? t("connectedState") : t("disconnected"))]),
    el("label", {}, [t("name"), name]),
    el("label", {}, [t("theme"), theme]),
    el("label", {}, [t("reducedMotion"), motion]),
    el("label", {}, [t("defaultHome"), home]),
    el("p", { class: "muted" }, [t("unitsNote")]),
    el("button", { class: "btn", type: "submit" }, [t("save")]),
    el("button", { class: "btn-ghost", type: "button", "data-action": "logout" }, [t("logout")]),
  ]));
}

async function adminPage() {
  if (state.user.role !== "admin") { go("chat"); return; }
  const overview = await api("/panel/api/admin/overview");
  stage.append(el("div", { class: "metrics" }, [
    stat(t("users"), overview.users), stat(t("subscription"), overview.active_subscriptions), stat(t("runs"), overview.engineering_runs),
  ]));
  const services = overview.services || {};
  stage.append(el("p", { class: "muted" }, [
    "Email " + (services.email_login ? t("on") : t("off")) + " · Google " + (services.google_login ? t("on") : t("off")),
  ]));
  const users = await api("/panel/api/admin/users");
  const userBox = el("section", { class: "card stack" }, [el("h2", {}, [t("users")])]);
  users.users.forEach((user) => {
    const grant = el("select", { id: "grant-" + user.id });
    ["monthly", "annual", "lifetime"].forEach((plan) => grant.append(el("option", { value: plan }, [t(plan)])));
    userBox.append(el("div", { class: "row" }, [
      el("span", {}, [user.email]),
      grant,
      el("button", { class: "btn", type: "button", "data-action": "trial", "data-id": user.id }, [t("trial")]),
      el("button", { class: "btn-ghost", type: "button", "data-action": "toggle-user", "data-id": user.id, "data-disabled": user.disabled ? "1" : "0" }, [user.disabled ? t("enable") : t("disable")]),
    ]));
  });
  stage.append(userBox);
  const plans = await api("/panel/api/plans");
  const planBox = el("section", { class: "card stack" }, [el("h2", {}, [t("price")])]);
  plans.plans.forEach((plan) => {
    planBox.append(el("div", { class: "form-grid" }, [
      el("strong", {}, [planName(plan)]),
      el("input", { id: "irr-" + plan.key, type: "number", value: plan.price_irr || "", placeholder: t("irr") }),
      el("input", { id: "quota-" + plan.key, type: "number", value: plan.quota_limit }),
      el("button", { class: "btn", type: "button", "data-action": "save-plan", "data-plan": plan.key }, [t("save")]),
    ]));
  });
  stage.append(planBox);
  const subs = await api("/panel/api/admin/subscriptions");
  const subBox = el("section", { class: "card stack" }, [el("h2", {}, [t("subscription")])]);
  subs.subscriptions.forEach((item) => {
    subBox.append(el("div", { class: "row" }, [
      el("span", {}, [item.email + " · " + item.status]),
      el("input", { id: "days-" + item.id, type: "number", value: "30" }),
      el("button", { class: "btn-ghost", type: "button", "data-action": "extend", "data-id": item.id }, [t("extend")]),
      el("button", { class: "btn-danger", type: "button", "data-action": "cancel-sub", "data-id": item.id }, [t("cancel")]),
    ]));
  });
  stage.append(subBox);
}

function openModal(titleText, body) {
  state.modal = document.activeElement;
  modalTitle.textContent = titleText;
  modalBody.replaceChildren(body);
  modal.classList.remove("hidden");
  const focus = modalBody.querySelector("input, button");
  if (focus) focus.focus();
}

function closeModal() {
  modal.classList.add("hidden");
  modalBody.replaceChildren();
  if (state.modal && state.modal.focus) state.modal.focus();
  state.modal = null;
}

function openLanguage() {
  const search = el("input", { id: "lang-search", placeholder: t("searchLang") });
  const list = el("div", { class: "lang-list", id: "lang-list", role: "listbox" });
  const paint = () => {
    const query = norm(search.value);
    list.replaceChildren();
    window.VIDA_I18N.REGISTRY.filter((item) => !query || norm(item.native).includes(query) || norm(item.id).includes(query)).forEach((item) => {
      const button = el("button", { type: "button", role: "option", "data-action": "pick-lang", "data-lang": item.id }, [item.native]);
      if (item.id === window.VIDA_I18N.id) button.setAttribute("aria-selected", "true");
      list.append(button);
    });
  };
  search.addEventListener("input", paint);
  paint();
  openModal(t("lang"), el("div", {}, [search, list]));
}

function openPalette() {
  const search = el("input", { id: "palette-search", placeholder: t("command") });
  const list = el("div", { class: "cmd-list", id: "cmd-list" });
  const paint = () => {
    const query = norm(search.value);
    const items = paletteItems().filter((item) => !query || norm(item.label).includes(query));
    list.replaceChildren();
    if (!items.length) list.append(el("p", { class: "muted" }, [t("noMatch")]));
    items.slice(0, 12).forEach((item, index) => {
      const button = el("button", { type: "button", "data-action": "command", "data-index": String(index) }, [item.label]);
      if (index === 0) button.setAttribute("aria-selected", "true");
      button._run = item.run;
      list.append(button);
    });
  };
  search.addEventListener("input", paint);
  paint();
  openModal(t("command"), el("div", {}, [search, list]));
}

function paletteItems() {
  const items = [
    { label: t("navNew"), run: () => newChat() },
    { label: t("navChat"), run: () => go("chat") },
    { label: t("navProjects"), run: () => go("projects") },
    { label: t("navCanvas"), run: () => go("canvas") },
    { label: t("navWorkflow"), run: () => go("workflow") },
    { label: t("navScenarios"), run: () => go("scenarios") },
    { label: t("navReports"), run: () => go("reports") },
    { label: t("navTools"), run: () => go("tools") },
    { label: t("navPlans"), run: () => go("plans") },
    { label: t("navSettings"), run: () => go("settings") },
  ];
  if (state.user && state.user.role === "admin") items.push({ label: t("navAdmin"), run: () => go("admin") });
  state.projects.forEach((item) => items.push({ label: item.name, run: () => go("project", item.id) }));
  state.conversations.forEach((item) => items.push({ label: item.title, run: () => openChat(item.id) }));
  state.analyses.forEach((item) => items.push({ label: toolName(item.tool_key), run: () => go("canvas", item.id) }));
  return state.user ? items : [{ label: t("login"), run: () => go("login") }];
}

async function chooseLanguage(lang) {
  localStorage.setItem("vida-lang", lang);
  localStorage.setItem("vida-lang-explicit", "1");
  window.VIDA_I18N.set(lang);
  closeModal();
  if (state.user) {
    const result = await api("/panel/api/account", { method: "PATCH", body: { ui_language: lang } });
    state.user = result.user;
  }
  route();
}

async function newChat() {
  state.conversation = null;
  state.analysis = null;
  state.mode = "conversation";
  closeModal();
  go("chat");
}

async function openChat(id) {
  state.conversation = await api("/panel/api/conversations/" + id);
  state.projectId = state.conversation.project_id || state.projectId;
  closeModal();
  if (state.page !== "chat") go("chat");
  else show();
}

async function sendMessage(event) {
  if (event) event.preventDefault();
  if (state.busy) return;
  const content = state.draft.trim();
  if (!content && !state.toolKey) return;
  state.busy = true;
  state.error = "";
  setActivity(t("loading"));
  try {
    if (!state.conversation) {
      const created = await api("/panel/api/conversations", { method: "POST", body: { title: (content || t("navNew")).split("\n")[0].slice(0, 80), project_id: state.projectId || null } });
      state.conversation = created;
    }
    if (state.toolKey) {
      const analysis = await api("/panel/api/conversations/" + state.conversation.id + "/messages", {
        method: "POST",
        body: { content: content || t("run"), tool: state.toolKey, inputs: readInputs(stage), project_id: state.projectId || null },
      });
      state.analysis = analysis;
      state.mode = "engineering";
      state.mobileDock = true;
      localStorage.setItem("vida-mode", "engineering");
    } else {
      state.conversation = await api("/panel/api/conversations/" + state.conversation.id + "/messages", {
        method: "POST",
        body: { content },
      });
    }
    state.draft = "";
    sessionStorage.removeItem("vida-draft");
    state.conversations = (await api("/panel/api/conversations")).conversations;
    if (state.toolKey) state.conversation = await api("/panel/api/conversations/" + state.conversation.id);
  } catch (error) {
    state.error = errText(error);
    if (error.code === "SUBSCRIPTION_REQUIRED") state.error = t("err_SUBSCRIPTION_REQUIRED");
  } finally {
    state.busy = false;
    show();
  }
}

document.addEventListener("click", async (event) => {
  const node = event.target.closest("[data-action]");
  if (!node) return;
  const action = node.dataset.action;
  if (action === "lang") return chooseLanguage(window.VIDA_I18N.id === "fa" ? "en" : "fa");
  if (action === "close-modal") return closeModal();
  if (action === "pick-lang") return chooseLanguage(node.dataset.lang);
  if (action === "palette") return openPalette();
  if (action === "menu") return nav.classList.toggle("open");
  if (action === "nav") {
    nav.classList.remove("open");
    return go(node.dataset.page, node.dataset.id || "");
  }
  if (action === "new-chat") return newChat();
  if (action === "open-chat") return openChat(node.dataset.id);
  if (action === "more") {
    state.more = !state.more;
    localStorage.setItem("vida-more", state.more ? "1" : "0");
    return paintNav();
  }
  if (action === "collapse") {
    const next = localStorage.getItem("vida-nav") === "collapsed" ? "open" : "collapsed";
    localStorage.setItem("vida-nav", next);
    layout();
    return;
  }
  if (action === "theme") {
    const next = document.documentElement.dataset.theme === "light" ? "dark" : "light";
    applyTheme(next);
    localStorage.setItem("vida-theme", next);
    if (state.user) {
      const result = await api("/panel/api/account", { method: "PATCH", body: { theme: next } });
      state.user = result.user;
    }
    return;
  }
  if (action === "mode") {
    state.mode = node.dataset.mode;
    localStorage.setItem("vida-mode", state.mode);
    if (state.mode === "project") return go("projects");
    if (state.mode === "report") return go("reports");
    if (state.mode === "research") return go("research");
    if (state.mode === "engineering") {
      state.mobileDock = true;
      if (state.page !== "chat") return go("canvas");
    }
    layout();
    return show();
  }
  if (action === "quick") {
    if (node.dataset.kind === "planned") return go("tools");
    if (node.dataset.kind === "research") return go("tools");
    if (node.dataset.kind === "report") return go("reports");
    state.toolKey = node.dataset.tool;
    state.mode = "conversation";
    if (state.page !== "chat") return go("chat");
    return show();
  }
  if (action === "tab") {
    state.canvasTab = node.dataset.tab;
    return paintDock() || show();
  }
  if (action === "copy") {
    const text = node.dataset.text || "";
    try { await navigator.clipboard.writeText(text); } catch (error) { /* clipboard may be blocked */ }
    setActivity(t("copied"));
    return;
  }
  if (action === "edit") {
    state.draft = node.dataset.text || "";
    sessionStorage.setItem("vida-draft", state.draft);
    const box = document.querySelector("#draft");
    if (box) box.value = state.draft;
    if (box) box.focus();
    return;
  }
  if (action === "open-analysis") {
    await loadAnalysis(node.dataset.id);
    state.mode = "engineering";
    state.mobileDock = true;
    if (state.page === "chat") { layout(); paintDock(); return; }
    return go("canvas", node.dataset.id);
  }
  if (action === "send-code") {
    try {
      await api("/panel/api/auth/email/request", { method: "POST", body: { email: document.querySelector("#email").value } });
      setActivity(t("codeSent"));
    } catch (error) { setActivity(errText(error)); }
    return;
  }
  if (action === "verify-code") {
    try {
      const result = await api("/panel/api/auth/email/verify", { method: "POST", body: { email: document.querySelector("#email").value, code: document.querySelector("#code").value } });
      state.user = result.user;
      state.csrf = result.csrf_token;
      applyTheme(result.user.theme);
      go(localStorage.getItem("vida-home") || "chat");
    } catch (error) { setActivity(errText(error)); }
    return;
  }
  if (action === "logout") {
    try { await api("/panel/api/auth/logout", { method: "POST", body: {} }); } catch (error) { /* already signed out */ }
    state.user = null;
    state.csrf = "";
    location.href = "/panel/app#/login";
    location.reload();
    return;
  }
  if (action === "archive") {
    openModal(t("archive"), el("div", { class: "stack" }, [
      el("p", {}, [t("confirmArchive")]),
      el("button", { class: "btn-danger", type: "button", "data-action": "archive-yes", "data-id": node.dataset.id }, [t("yesArchive")]),
    ]));
    return;
  }
  if (action === "archive-yes") {
    await api("/panel/api/projects/" + node.dataset.id, { method: "PATCH", body: { archived: true } });
    closeModal();
    setActivity(t("archiveDone"));
    return show();
  }
  if (action === "rename") {
    const value = document.querySelector("#rename").value;
    await api("/panel/api/projects/" + node.dataset.id, { method: "PATCH", body: { name: value } });
    return show();
  }
  if (action === "use-project") {
    state.projectId = node.dataset.id;
    return go("chat");
  }
  if (action === "compare") {
    state.scenarioA = document.querySelector("#scenario-a").value;
    state.scenarioB = document.querySelector("#scenario-b").value;
    return paintCompare(document.querySelector("#compare-host"));
  }
  if (action === "csv") return exportChecks();
  if (action === "sort") {
    state.tableSort = { key: node.dataset.key, dir: state.tableSort.key === node.dataset.key ? -state.tableSort.dir : 1 };
    return show();
  }
  if (action === "pay") return startPayment();
  if (action === "approve") {
    const select = document.querySelector("#grant-" + node.dataset.id);
    await api("/panel/api/connectors/solarsanj/" + node.dataset.id + "/approve", { method: "POST", body: { project_id: select.value } });
    return show();
  }
  if (action === "revoke") {
    await api("/panel/api/connectors/solarsanj/grants/" + node.dataset.id + "/revoke", { method: "POST", body: {} });
    return show();
  }
  if (action === "trial") {
    const plan = document.querySelector("#grant-" + node.dataset.id).value;
    await api("/panel/api/admin/subscriptions/grant", { method: "POST", body: { user_id: node.dataset.id, plan } });
    return show();
  }
  if (action === "toggle-user") {
    const off = node.dataset.disabled === "1";
    await api("/panel/api/admin/users/" + node.dataset.id + (off ? "/enable" : "/disable"), { method: "POST", body: {} });
    return show();
  }
  if (action === "save-plan") {
    const key = node.dataset.plan;
    const price = document.querySelector("#irr-" + key).value;
    const body = { quota_limit: Number(document.querySelector("#quota-" + key).value) };
    if (price !== "") body.price_irr = Number(price);
    await api("/panel/api/admin/plans/" + key, { method: "PUT", body });
    return show();
  }
  if (action === "extend") {
    await api("/panel/api/admin/subscriptions/" + node.dataset.id + "/extend", { method: "POST", body: { days: Number(document.querySelector("#days-" + node.dataset.id).value) } });
    return show();
  }
  if (action === "cancel-sub") {
    await api("/panel/api/admin/subscriptions/" + node.dataset.id + "/cancel", { method: "POST", body: {} });
    return show();
  }
  if (action === "command") {
    if (node._run) node._run();
  }
});

document.addEventListener("submit", async (event) => {
  if (event.target.id === "composer") return sendMessage(event);
  if (event.target.id === "project-form") {
    event.preventDefault();
    await api("/panel/api/projects", { method: "POST", body: { name: document.querySelector("#project-name").value, description: document.querySelector("#project-note").value, location_note: "" } });
    return show();
  }
  if (event.target.id === "settings-form") {
    event.preventDefault();
    const theme = document.querySelector("#theme").value;
    const result = await api("/panel/api/account", { method: "PATCH", body: { display_name: document.querySelector("#display-name").value, theme } });
    state.user = result.user;
    applyTheme(theme);
    localStorage.setItem("vida-motion", document.querySelector("#motion").value === "reduce" ? "reduce" : "system");
    localStorage.setItem("vida-home", document.querySelector("#home").value);
    syncMotion();
    setActivity(t("saved"));
    return show();
  }
});

document.addEventListener("input", (event) => {
  if (event.target.id === "draft") {
    state.draft = event.target.value;
    sessionStorage.setItem("vida-draft", state.draft);
  }
  if (event.target.matches && event.target.matches("[data-field]")) state.inputs[event.target.getAttribute("data-field")] = event.target.value;
  if (event.target.id === "project-search") paintProjects(document.querySelector("#project-list"), event.target.value);
  if (event.target.id === "table-query") state.tableQuery = event.target.value;
});

document.addEventListener("change", (event) => {
  if (event.target.id === "project") state.projectId = event.target.value;
  if (event.target.id === "tool") { state.toolKey = event.target.value; show(); }
  if (event.target.id === "workflow-id") go("workflow", event.target.value);
  if (event.target.id === "report-id") { state.id = event.target.value; show(); }
});

document.addEventListener("keydown", (event) => {
  const meta = event.ctrlKey || event.metaKey;
  if (meta && event.key.toLowerCase() === "k") {
    event.preventDefault();
    if (state.user) openPalette();
  }
  if (event.key === "Escape" && !modal.classList.contains("hidden")) closeModal();
  if (event.target.id === "draft" && event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    sendMessage();
  }
});

function exportChecks() {
  const checks = engine(state.analysis).checks || [];
  const lines = [["category", "status", "reason", "source"].join(",")];
  checks.forEach((item) => {
    lines.push([item.category, item.status, item.reason, item.source].map((cell) => `"${String(cell || "").replaceAll('"', '""')}"`).join(","));
  });
  const blob = new Blob([lines.join("\n")], { type: "text/csv" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = "vida-checks.csv";
  link.click();
}

async function startPayment() {
  const gateway = document.querySelector("#pay-gateway").value;
  const payload = { plan: document.querySelector("#pay-plan").value, gateway, idempotency_key: crypto.randomUUID() };
  if (gateway === "yekpay") {
    payload.billing = {};
    document.querySelectorAll("[data-bill]").forEach((input) => { payload.billing[input.getAttribute("data-bill")] = input.value; });
  }
  try {
    const result = await api("/panel/api/payments/checkout", { method: "POST", body: payload });
    if (result.redirect_url) location.href = result.redirect_url;
  } catch (error) { setActivity(errText(error)); }
}

let resizing = false;
document.addEventListener("pointerdown", (event) => {
  if (!event.target.closest("[data-action='resize']")) return;
  resizing = true;
});
document.addEventListener("pointerup", () => { resizing = false; });
document.addEventListener("pointermove", (event) => {
  if (!resizing) return;
  const width = document.documentElement.dir === "rtl" ? event.clientX : window.innerWidth - event.clientX;
  document.documentElement.style.setProperty("--dock-w", Math.min(640, Math.max(280, width)) + "px");
  appEl.classList.add("dock-open");
});

window.addEventListener("hashchange", route);
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
  if ((state.user && state.user.theme === "system") || !state.user) applyTheme((state.user && state.user.theme) || "system");
});
boot();
