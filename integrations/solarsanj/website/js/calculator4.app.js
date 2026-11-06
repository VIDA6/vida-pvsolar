/* =========================================================
file: js/calculator4.app.js
========================================================= */
(function () {
  "use strict";

  if (window.STEP4_APP_BOOTED) {
    return;
  }
  window.STEP4_APP_BOOTED = true;

  window.STEP4 = window.STEP4 || {};
  STEP4.app = STEP4.app || {};
  STEP4.modules = STEP4.modules || {};
  STEP4.perf = STEP4.perf || {};
  STEP4.state = STEP4.state || {};
  STEP4.db = STEP4.db || {};
  STEP4.rules = STEP4.rules || {};

  STEP4.perf.syncLock = !!STEP4.perf.syncLock;
  STEP4.perf.appInitStarted = !!STEP4.perf.appInitStarted;
  STEP4.perf.appInitDone = !!STEP4.perf.appInitDone;

  if (typeof window.s4Debounce !== "function") {
    window.s4Debounce = function s4Debounce(fn, wait) {
      let timer = null;

      return function debounced() {
        const ctx = this;
        const args = arguments;
        clearTimeout(timer);
        timer = setTimeout(function () {
          fn.apply(ctx, args);
        }, Number(wait) || 0);
      };
    };
  }

  if (typeof window.s4Num !== "function") {
    window.s4Num = function s4Num(value, fallback) {
      const parsed = Number(value);
      if (Number.isFinite(parsed)) return parsed;

      const fb = Number(fallback);
      return Number.isFinite(fb) ? fb : 0;
    };
  }

  function safeCall(fn) {
    try {
      if (typeof fn !== "function") return undefined;
      return fn.apply(null, Array.prototype.slice.call(arguments, 1));
    } catch (error) {
      console.error("STEP4 SAFE CALL ERROR:", error);
      return undefined;
    }
  }

  async function safeCallAsync(fn) {
    try {
      if (typeof fn !== "function") return undefined;
      return await fn.apply(null, Array.prototype.slice.call(arguments, 1));
    } catch (error) {
      console.error("STEP4 SAFE ASYNC CALL ERROR:", error);
      return undefined;
    }
  }

  function hasValue(value) {
    return value !== undefined && value !== null && String(value).trim() !== "";
  }

  function ensureRuleDefaults() {
    STEP4.rules = STEP4.rules || {};

    STEP4.rules.layout = {
      defaultEdgeMarginM: 0.25,
      defaultRowSpacingM: 0.05,
      defaultWalkwayM: 0,
      defaultPanelTiltDeg: 30,
      ...(STEP4.rules.layout || {})
    };

    STEP4.rules.panel = {
      pvLossFactor: 0.82,
      batteryChargeEfficiency: 0.9,
      designMargin: 1.15,
      defaultMinTempC: -10,
      defaultVocTempCoeffPct: 0.35,
      maxDcVoltageFallback: 600,
      mpptMaxVoltageFallback: 600,
      mpptMinVoltageFallback: 0,
      mpptCurrentSafety: 0.9,
      idealDcAcRatio: 1.05,
      minDcAcRatio: 0.85,
      maxDcAcRatio: 1.15,
      panelAreaSpacingFactor: 1,
      minPanels: 1,
      maxExtraParallel: 8,
      errorPenalty: 100000000,
      warningPenalty: 100000,
      countPenalty: 75,
      areaPenalty: 500000,
      dcAcPenalty: 25000,
      energyPenalty: 1,
      layoutPenalty: 400000,
      ...(STEP4.rules.panel || {})
    };

    STEP4.rules.inverter = {
      loadSafetyFactor: 1.25,
      dcAcMin: 0.85,
      dcAcIdeal: 1.05,
      dcAcMax: 1.15,
      mpptCurrentSafety: 0.9,
      maxOversizeRatio: 1.6,
      defaultMinTempC: -10,
      defaultVocTempCoeffPct: 0.35,
      batteryVoltageTolerance: 0.08,
      batteryChargeSafety: 1.15,
      batteryDischargeSafety: 1.15,
      maxBatteryCRate: 1,
      errorPenalty: 10000000,
      warningPenalty: 50000,
      countPenalty: 1000,
      powerPenalty: 1,
      ratioPenalty: 12000,
      crossPanelBonus: 250000,
      ...(STEP4.rules.inverter || {})
    };

    STEP4.rules.battery = {
      defaultRoundTripEfficiency: 0.9,
      defaultDod: 0.8,
      defaultAutonomyHours: 4,
      hybridAutonomyHours: 4,
      offGridAutonomyHours: 8,
      backupSafetyFactor: 1.2,
      inverterEfficiency: 0.92,
      lowSunDefaultHours: 2,
      autonomyDefaultHours: 0,
      voltageTolerance: 0.08,
      maxParallelPenalty: 3000,
      countPenalty: 200,
      energyPenalty: 1200,
      warnPenalty: 50000,
      errorPenalty: 10000000,
      ...(STEP4.rules.battery || {})
    };

    STEP4.rules.design = {
      storageStrategy: "",
      ...(STEP4.rules.design || {})
    };
  }

  function readStorageObject(key) {
    try {
      const sessionValue = sessionStorage.getItem(key);
      if (sessionValue) return JSON.parse(sessionValue);

      const localValue = localStorage.getItem(key);
      if (localValue) return JSON.parse(localValue);
    } catch (error) {
      console.error("STEP4 STORAGE READ ERROR:", key, error);
    }

    return {};
  }

  function getStep1Data() {
    return window.step1 || readStorageObject("solar_calc_step1") || {};
  }

  function normalizeNumberText(value) {
    return String(value ?? "").replace(/,/g, ".").trim();
  }

  function parseRoofNumber(value, fallback = 0) {
    const parsed = Number(normalizeNumberText(value));
    return Number.isFinite(parsed) ? parsed : fallback;
  }

  function step4LoadRoofInputs() {
    return readStorageObject("solar_calc_step4_roof_inputs");
  }

  function step4SaveRoofInputs() {
    const ids = [
      "roof_length_m",
      "roof_width_m",
      "install_edge_margin_m",
      "install_service_walkway_m",
      "install_row_spacing_m"
    ];

    const data = {};
    ids.forEach(function (id) {
      data[id] = document.getElementById(id)?.value || "";
    });

    try {
      sessionStorage.setItem("solar_calc_step4_roof_inputs", JSON.stringify(data));
    } catch (_) {}

    try {
      localStorage.setItem("solar_calc_step4_roof_inputs", JSON.stringify(data));
    } catch (_) {}

    return data;
  }

  function step4RoofInputs() {
    const saved = step4LoadRoofInputs();
    const lengthM = parseRoofNumber(document.getElementById("roof_length_m")?.value || saved.roof_length_m || 0, 0);
    const widthM = parseRoofNumber(document.getElementById("roof_width_m")?.value || saved.roof_width_m || 0, 0);
    const edgeMarginM = parseRoofNumber(
      document.getElementById("install_edge_margin_m")?.value || saved.install_edge_margin_m || STEP4.rules.layout.defaultEdgeMarginM,
      STEP4.rules.layout.defaultEdgeMarginM
    );
    const walkwayM = parseRoofNumber(
      document.getElementById("install_service_walkway_m")?.value || saved.install_service_walkway_m || STEP4.rules.layout.defaultWalkwayM,
      STEP4.rules.layout.defaultWalkwayM
    );
    const rowSpacingM = parseRoofNumber(
      document.getElementById("install_row_spacing_m")?.value || saved.install_row_spacing_m || STEP4.rules.layout.defaultRowSpacingM,
      STEP4.rules.layout.defaultRowSpacingM
    );

    return {
      lengthM,
      widthM,
      edgeMarginM,
      walkwayM,
      rowSpacingM,
      areaM2: lengthM > 0 && widthM > 0 ? lengthM * widthM : 0
    };
  }

  function step4UpdateAreaFallback() {
    const areaEl = document.getElementById("area");
    if (!areaEl) return;

    const roof = step4RoofInputs();
    areaEl.textContent = roof.areaM2 > 0 ? roof.areaM2.toFixed(2) : "—";
  }

  function step4UpdateAreaSafe() {
    if (typeof window.step4UpdateAreaPreview === "function") {
      safeCall(window.step4UpdateAreaPreview);
      return;
    }

    step4UpdateAreaFallback();
  }

  function step4InitRoofInputsFixed() {
    const roofLengthEl = document.getElementById("roof_length_m");
    const roofWidthEl = document.getElementById("roof_width_m");

    if (!roofLengthEl || !roofWidthEl) {
      return;
    }

    const savedRoof = step4LoadRoofInputs();
    const step1Data = getStep1Data();

    const step1Length =
      s4Num(step1Data?.roof_length_m, 0) ||
      s4Num(step1Data?.roof_length, 0) ||
      s4Num(step1Data?.length_m, 0) ||
      0;

    const step1Width =
      s4Num(step1Data?.roof_width_m, 0) ||
      s4Num(step1Data?.roof_width, 0) ||
      s4Num(step1Data?.width_m, 0) ||
      0;

    if (!hasValue(roofLengthEl.value)) {
      roofLengthEl.value = hasValue(savedRoof?.roof_length_m)
        ? String(savedRoof.roof_length_m)
        : (step1Length > 0 ? String(step1Length) : "");
    }

    if (!hasValue(roofWidthEl.value)) {
      roofWidthEl.value = hasValue(savedRoof?.roof_width_m)
        ? String(savedRoof.roof_width_m)
        : (step1Width > 0 ? String(step1Width) : "");
    }

    const edgeEl = document.getElementById("install_edge_margin_m");
    const walkwayEl = document.getElementById("install_service_walkway_m");
    const spacingEl = document.getElementById("install_row_spacing_m");

    if (edgeEl && !hasValue(edgeEl.value)) {
      edgeEl.value = hasValue(savedRoof?.install_edge_margin_m)
        ? String(savedRoof.install_edge_margin_m)
        : String(STEP4.rules.layout.defaultEdgeMarginM);
    }

    if (walkwayEl && !hasValue(walkwayEl.value)) {
      walkwayEl.value = hasValue(savedRoof?.install_service_walkway_m)
        ? String(savedRoof.install_service_walkway_m)
        : String(STEP4.rules.layout.defaultWalkwayM);
    }

    if (spacingEl && !hasValue(spacingEl.value)) {
      spacingEl.value = hasValue(savedRoof?.install_row_spacing_m)
        ? String(savedRoof.install_row_spacing_m)
        : String(STEP4.rules.layout.defaultRowSpacingM);
    }

    step4SaveRoofInputs();
    step4UpdateAreaSafe();
  }

  function step4RefreshContextKey() {
    const step1 = window.step1 || {};
    const step2 = window.step2 || {};
    const step3 = window.step3Summary || {};
    const roof = step4RoofInputs();

    STEP4.perf.contextKey = [
      step1?.province || "",
      step1?.city || "",
      step2?.system_type || "",
      step2?.service_phase || "",
      s4Num(step2?.demand_watts, 0),
      s4Num(step3?.peakW, 0),
      s4Num(step3?.totalWh, step3?.sumWh),
      roof.lengthM,
      roof.widthM,
      roof.edgeMarginM,
      roof.walkwayM,
      roof.rowSpacingM
    ].join("|");

    return STEP4.perf.contextKey;
  }

  function safeSaveState() {
    safeCall(window.step4SaveState);
  }

  function safeLoadState() {
    safeCall(window.step4LoadState);
  }

  function safeRenderSummary() {
    safeCall(window.step4RenderFinalSummary);
  }

  function safeRenderStatusBar() {
    safeCall(window.step4RenderStatusBar);
  }

  function safeRenderPhase() {
    if (typeof window.refreshPhaseTable === "function") {
      safeCall(window.refreshPhaseTable);
      return;
    }

    if (typeof window.renderPhaseTable === "function") {
      safeCall(window.renderPhaseTable);
    }
  }

  function getModule(name) {
    return STEP4.modules?.[name] || null;
  }

  async function initModule(name) {
    const mod = getModule(name);
    if (!mod || typeof mod.init !== "function") {
      return;
    }

    if (mod._appInitDone) {
      return;
    }

    mod._appInitDone = true;
    await safeCallAsync(mod.init.bind(mod));
  }

  function syncModule(name, reason) {
    const mod = getModule(name);
    if (!mod || typeof mod.sync !== "function") {
      return;
    }

    safeCall(mod.sync.bind(mod), reason);
  }

  function step4SyncZones(options) {
    const zones = getModule("zones");
    if (!zones) return;

    if (typeof zones.sync === "function") {
      safeCall(
        zones.sync.bind(zones),
        {
          fromRoof: !!options?.fromRoof,
          render: options?.render !== false
        }
      );
      return;
    }

    if (typeof zones.init === "function" && !zones._fallbackInitDone) {
      zones._fallbackInitDone = true;
      safeCall(zones.init.bind(zones));
    }
  }

  function runStableSyncPipeline(reason) {
  ensureRuleDefaults();

  step4SaveRoofInputs();
  step4UpdateAreaSafe();
  step4SyncZones({ fromRoof: true, render: true });
  step4RefreshContextKey();

  if (typeof window.step4CalculateDesign === "function") {
    STEP4.state.design = window.step4CalculateDesign();
  }

  syncModule("panel", `${reason}:panel-pass-1`);
  syncModule("inverter", `${reason}:inverter-pass-1`);
  syncModule("battery", `${reason}:battery-pass-1`);
  syncModule("panel", `${reason}:panel-pass-2`);
  syncModule("inverter", `${reason}:inverter-pass-2`);
  syncModule("battery", `${reason}:battery-pass-2`);

  safeSaveState();
  safeRenderSummary();
  safeRenderStatusBar();
  safeRenderPhase();
}

function step4BindRoofInputsFixed() {
  const ids = [
    "roof_length_m",
    "roof_width_m",
    "install_edge_margin_m",
    "install_service_walkway_m",
    "install_row_spacing_m"
  ];

  ids.forEach(function (id) {
    const el = document.getElementById(id);

    if (!el || el.dataset.step4Bound === "1") {
      return;
    }

    el.dataset.step4Bound = "1";

    const handleInput = function () {
      step4UpdateAreaSafe();

      if (typeof STEP4.app.debouncedSync === "function") {
        STEP4.app.debouncedSync(`roof-input:${id}`);
      }
    };

    const handleChange = function () {
      STEP4.app.sync(`roof-change:${id}`);
    };

    el.addEventListener("input", handleInput);
    el.addEventListener("change", handleChange);
  });
}

  function bindGlobalButtons() {
    const backBtn = document.getElementById("btnBack");
    const calcBtn = document.getElementById("btnCalc");

    if (backBtn && backBtn.dataset.boundStep4Back !== "1") {
      backBtn.dataset.boundStep4Back = "1";
      backBtn.addEventListener("click", function () {
        window.location.href = "calculator3.html";
      });
    }

    if (calcBtn && calcBtn.dataset.boundStep4Calc !== "1") {
      calcBtn.dataset.boundStep4Calc = "1";
      calcBtn.addEventListener("click", function () {
        STEP4.app.sync("btn-calc");
      });
    }
  }

  STEP4.app.sync = function sync(reason) {
    if (STEP4.perf.syncLock) {
      return;
    }

    STEP4.perf.syncLock = true;

    try {
      runStableSyncPipeline(reason || "manual");

      if (typeof window.refreshPhaseTable === "function") {
        window.refreshPhaseTable();
      } else if (typeof window.renderPhaseTable === "function") {
        window.renderPhaseTable();
      }
    } catch (error) {
      console.error("STEP4 SYNC ERROR:", reason || "manual", error);
    } finally {
      STEP4.perf.syncLock = false;
    }
  };

  STEP4.app.debouncedSync = window.s4Debounce(function debouncedSync(reason) {
    STEP4.app.sync(reason);
  }, 450);

  STEP4.app.init = async function init() {
    if (STEP4.perf.appInitStarted) {
      return;
    }

    STEP4.perf.appInitStarted = true;

    try {
      ensureRuleDefaults();

      safeLoadState();

      window.step4LoadRoofInputs = window.step4LoadRoofInputs || step4LoadRoofInputs;
      window.step4SaveRoofInputs = window.step4SaveRoofInputs || step4SaveRoofInputs;
      window.step4RoofInputs = window.step4RoofInputs || step4RoofInputs;
      window.step4RefreshContextKey = window.step4RefreshContextKey || step4RefreshContextKey;

      step4InitRoofInputsFixed();
      step4BindRoofInputsFixed();
      bindGlobalButtons();

      await initModule("zones");
      ensureRuleDefaults();

      await initModule("panel");
      ensureRuleDefaults();

      await initModule("inverter");
      ensureRuleDefaults();

      await initModule("battery");
      ensureRuleDefaults();

      STEP4.app.sync("initial");
      STEP4.perf.appInitDone = true;
    } catch (error) {
      console.error("STEP4 INIT ERROR:", error);
    }
  };

  window.step4DebouncedSync = STEP4.app.debouncedSync;
  window.step4SyncApp = STEP4.app.sync.bind(STEP4.app);
  window.step4InitApp = STEP4.app.init.bind(STEP4.app);
  window.step4LoadRoofInputs = window.step4LoadRoofInputs || step4LoadRoofInputs;
  window.step4SaveRoofInputs = window.step4SaveRoofInputs || step4SaveRoofInputs;
  window.step4RoofInputs = window.step4RoofInputs || step4RoofInputs;
  window.step4RefreshContextKey = window.step4RefreshContextKey || step4RefreshContextKey;

  async function bootStep4App() {
    try {
      ensureRuleDefaults();

      if (typeof window.loadCatalogs === "function") {
        await safeCallAsync(window.loadCatalogs);
      }

      safeCall(window.loadStep4Summary);
      safeCall(window.renderClimateTable);
      safeRenderPhase();

      await STEP4.app.init();
    } catch (error) {
      console.error("STEP4 BOOT ERROR:", error);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bootStep4App, { once: true });
  } else {
    bootStep4App();
  }
})();