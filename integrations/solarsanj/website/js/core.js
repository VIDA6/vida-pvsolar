/* file: js/core.js */
(function () {
  "use strict";

  window.STEP4 = window.STEP4 || {};

  let STEP4_CORE_CONFIG = {
    layout: {
      defaultEdgeMarginM: 0.25,
      defaultRowSpacingM: 0.05,
      defaultWalkwayM: 0
    },
    messages: {}
  };

  async function loadStep4CoreConfig() {
    if (STEP4.db?.coreConfig) {
      return STEP4.db.coreConfig;
    }

    try {
      const res = await fetch("data/core.json", { cache: "no-store" });
      if (!res.ok) {
        throw new Error("core.json load failed");
      }

      const data = await res.json();
      STEP4.db = STEP4.db || {};
      STEP4.db.coreConfig = data || {};
      return STEP4.db.coreConfig;
    } catch (error) {
      console.warn("core.json fallback used.", error);
      STEP4.db = STEP4.db || {};
      STEP4.db.coreConfig = STEP4.db.coreConfig || {};
      return STEP4.db.coreConfig;
    }
  }

  function s4Msg(key, fallback = "") {
    return STEP4_CORE_CONFIG?.messages?.[key] || fallback;
  }

  function s4Num(value, fallback = 0) {
    const n = Number(String(value ?? "").replace(/[^\d.-]/g, ""));
    return Number.isFinite(n) ? n : fallback;
  }

  function s4Text(value, fallback = "") {
    const v = String(value ?? "").trim();
    return v || fallback;
  }

  function s4JsonParse(value, fallback) {
    try {
      const parsed = JSON.parse(value);
      return parsed ?? fallback;
    } catch {
      return fallback;
    }
  }

  function s4Qs(selector, root = document) {
    return root?.querySelector?.(selector) || null;
  }

  function s4Qsa(selector, root = document) {
    return [...(root?.querySelectorAll?.(selector) || [])];
  }

  function s4SetText(el, value = "--") {
    if (el) {
      el.textContent = value ?? "--";
    }
  }

  function s4SetValue(el, value = "") {
    if (el) {
      el.value = value ?? "";
    }
  }

  function s4Unique(values) {
    return [...new Set((values || []).filter(v => v !== undefined && v !== null && v !== ""))];
  }

  function s4UniqueBy(items, getKey, limit = Infinity) {
    const out = [];
    const seen = new Set();

    for (const item of items || []) {
      if (!item) continue;
      const key = getKey(item);
      if (seen.has(key)) continue;
      seen.add(key);
      out.push(item);
      if (out.length >= limit) break;
    }

    return out;
  }

  function s4Save(key, value) {
    sessionStorage.setItem(key, JSON.stringify(value));
  }

  function s4LoadObject(key, fallback = {}) {
    const parsed = s4JsonParse(sessionStorage.getItem(key) || "null", fallback);
    return parsed && typeof parsed === "object" && !Array.isArray(parsed) ? parsed : fallback;
  }

  function s4LoadArray(key) {
    const parsed = s4JsonParse(sessionStorage.getItem(key) || "[]", []);
    return Array.isArray(parsed) ? parsed : [];
  }

  function s4Debounce(fn, delay = 140) {
    let timer = null;
    return function debounced(...args) {
      clearTimeout(timer);
      timer = setTimeout(() => fn(...args), delay);
    };
  }

  function s4EnsureBox(id, parentSelector, className = "msg") {
    let el = document.getElementById(id);
    if (el) return el;

    const parent = document.querySelector(parentSelector);
    if (!parent) return null;

    el = document.createElement("div");
    el.id = id;
    el.className = className;
    parent.appendChild(el);
    return el;
  }

  function s4EnsurePortal(className) {
    let portal = document.querySelector(`.${className}`);
    if (portal) return portal;

    portal = document.createElement("div");
    portal.className = className;
    document.body.appendChild(portal);
    return portal;
  }

  function s4StatusFrom(errors = [], warnings = []) {
    if (errors.length) return "bad";
    if (warnings.length) return "warn";
    return "good";
  }

  function s4StatusLabel(status) {
    if (status === "good") return s4Msg("statusGood", "✅ مناسب");
    if (status === "warn") return s4Msg("statusWarn", "⚠️ هشدار");
    if (status === "bad") return s4Msg("statusBad", "❌ نامناسب");
    return s4Msg("statusIdle", "—");
  }

  function s4CmpOpen({ combo, list, portal, minWidth = 220, onPick }) {
    if (!combo || !list || !portal || !list.children.length) return;

    const rect = combo.getBoundingClientRect();
    portal.innerHTML = list.innerHTML;
    portal.style.position = "fixed";
    portal.style.width = `${Math.max(rect.width, minWidth)}px`;
    portal.style.top = `${rect.bottom + 8}px`;
    portal.style.left = `${rect.left}px`;
    portal.style.zIndex = "2147483647";
    portal.classList.add("show");
    combo.classList.add("open");

    s4Qsa(".comboItem", portal).forEach(item => {
      item.addEventListener("mousedown", event => {
        event.preventDefault();
        onPick?.(item.dataset.value || item.textContent || "");
      });
    });
  }

  function s4Tooltip(title, text) {
    return `<span class="s4-tip" title="${String(text).replace(/"/g, "&quot;")}">${title}</span>`;
  }

  function s4Identity(parts) {
    return parts.map(v => String(v ?? "")).join("|");
  }

  function s4SafeClearMap(value) {
    if (value && typeof value.clear === "function") {
      value.clear();
    }
  }

  STEP4.state = STEP4.state || {
    scenario: "normal",
    modes: { panel: "auto", inverter: "auto", battery: "auto" },
    locks: { panel: false, inverter: false, battery: false },
    status: { panel: "idle", inverter: "idle", battery: "idle", layout: "idle", final: "idle" }
  };

  STEP4.perf = STEP4.perf || {};
  STEP4.perf.syncLock = !!STEP4.perf.syncLock;
  STEP4.perf.silent = !!STEP4.perf.silent;
  STEP4.perf.contextKey = STEP4.perf.contextKey || "";
  STEP4.perf.panelCache = STEP4.perf.panelCache instanceof Map ? STEP4.perf.panelCache : new Map();
  STEP4.perf.inverterCache = STEP4.perf.inverterCache instanceof Map ? STEP4.perf.inverterCache : new Map();
  STEP4.perf.batteryCache = STEP4.perf.batteryCache instanceof Map ? STEP4.perf.batteryCache : new Map();
  STEP4.perf.lastApplied = STEP4.perf.lastApplied || { panel: "", inverter: "", battery: "" };

  STEP4.db = STEP4.db || {
    panels: [],
    inverters: [],
    batteries: []
  };

  STEP4.templates = STEP4.templates || {
    panel: null,
    inverter: null,
    battery: null
  };

  STEP4.portals = STEP4.portals || {
    panel: null,
    inverter: null,
    battery: null
  };

  STEP4.rules = STEP4.rules || {};
  STEP4.rules.layout = STEP4.rules.layout || {
    defaultEdgeMarginM: 0.25,
    defaultRowSpacingM: 0.05,
    defaultWalkwayM: 0
  };

  STEP4.modules = STEP4.modules || {};

  function step4SaveState() {
    s4Save("step4_state", STEP4.state);
  }

  function step4LoadState() {
    const saved = s4LoadObject("step4_state", {});
    STEP4.state.scenario = saved.scenario || "normal";
    STEP4.state.modes = {
      panel: saved?.modes?.panel === "manual" ? "manual" : "auto",
      inverter: saved?.modes?.inverter === "manual" ? "manual" : "auto",
      battery: saved?.modes?.battery === "manual" ? "manual" : "auto"
    };
    STEP4.state.locks = {
      panel: !!saved?.locks?.panel,
      inverter: !!saved?.locks?.inverter,
      battery: !!saved?.locks?.battery
    };
    STEP4.state.status = {
      panel: saved?.status?.panel || "idle",
      inverter: saved?.status?.inverter || "idle",
      battery: saved?.status?.battery || "idle",
      layout: saved?.status?.layout || "idle",
      final: saved?.status?.final || "idle"
    };
  }

  function step4Mode(key) {
    return STEP4.state.modes[key] || "auto";
  }

  function step4Locked(key) {
    return !!STEP4.state.locks[key];
  }

  function step4SaveRoofInputs() {
    s4Save("roof_inputs", {
      roof_length_m: document.getElementById("roof_length_m")?.value || "",
      roof_width_m: document.getElementById("roof_width_m")?.value || "",
      install_edge_margin_m: document.getElementById("install_edge_margin_m")?.value || "",
      install_service_walkway_m: document.getElementById("install_service_walkway_m")?.value || "",
      install_row_spacing_m: document.getElementById("install_row_spacing_m")?.value || ""
    });
  }

  function step4LoadRoofInputs() {
    return s4LoadObject("roof_inputs", {});
  }

  function step4RoofInputs() {
    const saved = step4LoadRoofInputs();

    const lengthM = s4Num(saved.roof_length_m || document.getElementById("roof_length_m")?.value);
    const widthM = s4Num(saved.roof_width_m || document.getElementById("roof_width_m")?.value);
    const edgeMarginM = Math.max(
      0,
      s4Num(
        saved.install_edge_margin_m || document.getElementById("install_edge_margin_m")?.value,
        STEP4.rules.layout.defaultEdgeMarginM
      )
    );
    const walkwayM = Math.max(
      0,
      s4Num(
        saved.install_service_walkway_m || document.getElementById("install_service_walkway_m")?.value,
        STEP4.rules.layout.defaultWalkwayM
      )
    );
    const rowSpacingM = Math.max(
      0,
      s4Num(
        saved.install_row_spacing_m || document.getElementById("install_row_spacing_m")?.value,
        STEP4.rules.layout.defaultRowSpacingM
      )
    );

    const areaM2 =
      (lengthM > 0 && widthM > 0 ? lengthM * widthM : 0) ||
      s4Num(window.step1?.area) ||
      s4Num(document.getElementById("area")?.textContent);

    return { lengthM, widthM, edgeMarginM, walkwayM, rowSpacingM, areaM2 };
  }

  function step4UpdateAreaPreview() {
    const areaEl = document.getElementById("area");
    const { lengthM, widthM } = step4RoofInputs();

    if (areaEl) {
      areaEl.textContent = lengthM > 0 && widthM > 0
        ? (lengthM * widthM).toFixed(2)
        : "—";
    }
  }

  function step4RefreshContextKey() {
    STEP4.perf = STEP4.perf || {};
    STEP4.perf.panelCache = STEP4.perf.panelCache instanceof Map ? STEP4.perf.panelCache : new Map();
    STEP4.perf.inverterCache = STEP4.perf.inverterCache instanceof Map ? STEP4.perf.inverterCache : new Map();
    STEP4.perf.batteryCache = STEP4.perf.batteryCache instanceof Map ? STEP4.perf.batteryCache : new Map();

    const key = JSON.stringify({
      scenario: STEP4.state?.scenario || "normal",
      roof: step4RoofInputs(),
      zones: STEP4.modules.zones?.getEnabled?.() || [],
      panelRows: STEP4.modules.panel?.loadRows?.() || [],
      inverterRows: STEP4.modules.inverter?.loadRows?.() || [],
      batteryRows: STEP4.modules.battery?.loadRows?.() || [],
      peakW: typeof window.inverterPeakW === "function" ? window.inverterPeakW() : 0,
      climate: {
        psh: s4Num(window.CLIMATE_PSH, 5),
        minTemp: s4Num(window.CLIMATE_MIN_TEMP, -10)
      }
    });

    if (STEP4.perf.contextKey === key) {
      return;
    }

    STEP4.perf.contextKey = key;
    s4SafeClearMap(STEP4.perf.panelCache);
    s4SafeClearMap(STEP4.perf.inverterCache);
    s4SafeClearMap(STEP4.perf.batteryCache);
  }

  function step4RenderStatusBar() {
    const el = document.getElementById("step4StatusBar");
    if (!el) return;

    el.innerHTML = `
      <div class="step4-status-chip ${STEP4.state.status.panel}">پنل: ${s4StatusLabel(STEP4.state.status.panel)}</div>
      <div class="step4-status-chip ${STEP4.state.status.inverter}">اینورتر: ${s4StatusLabel(STEP4.state.status.inverter)}</div>
      <div class="step4-status-chip ${STEP4.state.status.battery}">باتری: ${s4StatusLabel(STEP4.state.status.battery)}</div>
      <div class="step4-status-chip ${STEP4.state.status.layout}">چیدمان: ${s4StatusLabel(STEP4.state.status.layout)}</div>
      <div class="step4-status-chip ${STEP4.state.status.final}">نهایی: ${s4StatusLabel(STEP4.state.status.final)}</div>
    `;
  }

  function step4RenderFinalSummary() {
    if (typeof window.step4RenderFinalSummaryLegacy === "function") {
      window.step4RenderFinalSummaryLegacy();
      return;
    }

    const box = document.getElementById("finalDesignSummaryBody");
    if (!box) return;

    const pRow = s4Qs("#panelTable tbody tr");
    const iRow = s4Qs("#invertersTable tbody tr");

    const panelPowerW = s4Num(pRow?.dataset?.panelTotalPowerW);
    const panelAreaM2 = s4Num(pRow?.dataset?.panelRequiredAreaM2);
    const dcAcRatio = s4Num(pRow?.dataset?.dcAcRatio);

    const acPowerW =
      s4Num(STEP4.modules.inverter?.input?.(iRow, "inv_power")?.value) *
      Math.max(1, s4Num(STEP4.modules.inverter?.input?.(iRow, "inv_count")?.value, 1));

    const finalStatus = [
      STEP4.state.status.panel,
      STEP4.state.status.inverter,
      STEP4.state.status.battery,
      STEP4.state.status.layout
    ].includes("bad")
      ? "bad"
      : [
          STEP4.state.status.panel,
          STEP4.state.status.inverter,
          STEP4.state.status.battery,
          STEP4.state.status.layout
        ].includes("warn")
        ? "warn"
        : "good";

    STEP4.state.status.final = finalStatus;

    box.innerHTML = `
      <div class="final-summary-grid">
        <div><strong>${s4Msg("finalDcPower", "توان DC")}:</strong> ${panelPowerW ? `${panelPowerW.toFixed(0)} W` : "--"}</div>
        <div><strong>${s4Msg("finalAcPower", "توان AC")}:</strong> ${acPowerW ? `${acPowerW.toFixed(0)} W` : "--"}</div>
        <div><strong>${s4Tooltip(s4Msg("finalDcAcRatio", "نسبت DC/AC"), "نسبت کل توان DC پنل‌ها به توان AC اینورتر")}</strong>: ${dcAcRatio ? dcAcRatio.toFixed(2) : "--"}</div>
        <div><strong>${s4Msg("finalRequiredArea", "مساحت موردنیاز")}:</strong> ${panelAreaM2 ? `${panelAreaM2.toFixed(2)} m²` : "--"}</div>
        <div><strong>${s4Msg("finalStatus", "وضعیت نهایی")}:</strong> ${s4StatusLabel(finalStatus)}</div>
      </div>
    `;

    step4RenderStatusBar();
  }

  function step4RenderMessage(boxId, parentSelector, title, result) {
    const box = s4EnsureBox(boxId, parentSelector);
    if (!box) return;

    if (!result.errors.length && !result.warnings.length) {
      box.style.display = "none";
      return;
    }

    box.className = result.errors.length ? "msg err" : "msg warn";
    box.style.display = "block";
    box.innerHTML = `
      <h3>${title}</h3>
      <ul>${[...result.errors, ...result.warnings].map(x => `<li>${x}</li>`).join("")}</ul>
    `;
  }

  function step4CloneTemplate(tbody, key) {
    const firstRow = s4Qs("tr", tbody);
    if (!firstRow) return null;
    STEP4.templates[key] = firstRow.cloneNode(true);
    tbody.innerHTML = "";
    return STEP4.templates[key];
  }

  function step4ResetTemplateRow(row) {
    s4Qsa("input", row).forEach(input => {
      input.value = input.type === "number" ? "0" : "";
    });

    s4Qsa("[data-field]", row).forEach(el => {
      el.textContent = "--";
    });

    s4Qsa(".list", row).forEach(el => {
      el.innerHTML = "";
    });
  }

  async function step4CoreInit() {
    STEP4_CORE_CONFIG = await loadStep4CoreConfig();
    STEP4.rules.layout = {
      ...STEP4.rules.layout,
      ...(STEP4_CORE_CONFIG.layout || {})
    };
    step4LoadState();
    step4RenderStatusBar();
    step4UpdateAreaPreview();
  }

  window.s4Num = window.s4Num || s4Num;
  window.s4Text = window.s4Text || s4Text;
  window.s4JsonParse = window.s4JsonParse || s4JsonParse;
  window.s4Qs = window.s4Qs || s4Qs;
  window.s4Qsa = window.s4Qsa || s4Qsa;
  window.s4SetText = window.s4SetText || s4SetText;
  window.s4SetValue = window.s4SetValue || s4SetValue;
  window.s4Unique = window.s4Unique || s4Unique;
  window.s4UniqueBy = window.s4UniqueBy || s4UniqueBy;
  window.s4Save = window.s4Save || s4Save;
  window.s4LoadObject = window.s4LoadObject || s4LoadObject;
  window.s4LoadArray = window.s4LoadArray || s4LoadArray;
  window.s4Debounce = window.s4Debounce || s4Debounce;
  window.s4EnsureBox = window.s4EnsureBox || s4EnsureBox;
  window.s4EnsurePortal = window.s4EnsurePortal || s4EnsurePortal;
  window.s4StatusFrom = window.s4StatusFrom || s4StatusFrom;
  window.s4StatusLabel = window.s4StatusLabel || s4StatusLabel;
  window.s4CmpOpen = window.s4CmpOpen || s4CmpOpen;
  window.s4Tooltip = window.s4Tooltip || s4Tooltip;
  window.s4Identity = window.s4Identity || s4Identity;

  window.step4SaveState = window.step4SaveState || step4SaveState;
  window.step4LoadState = window.step4LoadState || step4LoadState;
  window.step4Mode = window.step4Mode || step4Mode;
  window.step4Locked = window.step4Locked || step4Locked;
  window.step4SaveRoofInputs = window.step4SaveRoofInputs || step4SaveRoofInputs;
  window.step4LoadRoofInputs = window.step4LoadRoofInputs || step4LoadRoofInputs;
  window.step4RoofInputs = window.step4RoofInputs || step4RoofInputs;
  window.step4UpdateAreaPreview = window.step4UpdateAreaPreview || step4UpdateAreaPreview;
  window.step4RefreshContextKey = window.step4RefreshContextKey || step4RefreshContextKey;
  window.step4RenderStatusBar = window.step4RenderStatusBar || step4RenderStatusBar;
  window.step4RenderFinalSummary = window.step4RenderFinalSummary || step4RenderFinalSummary;
  window.step4RenderMessage = window.step4RenderMessage || step4RenderMessage;
  window.step4CloneTemplate = window.step4CloneTemplate || step4CloneTemplate;
  window.step4ResetTemplateRow = window.step4ResetTemplateRow || step4ResetTemplateRow;
  window.step4CoreInit = window.step4CoreInit || step4CoreInit;
})();