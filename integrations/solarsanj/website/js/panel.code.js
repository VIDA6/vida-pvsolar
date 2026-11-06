/* =========================================================
file: js/panel.code.js
========================================================= */
(function () {
  "use strict";

  if (window.STEP4?.modules?.panel) {
    return;
  }

  window.STEP4 = window.STEP4 || {};
  STEP4.modules = STEP4.modules || {};
  STEP4.db = STEP4.db || {};
  STEP4.perf = STEP4.perf || {};
  STEP4.templates = STEP4.templates || {};
  STEP4.state = STEP4.state || {};
  STEP4.rules = STEP4.rules || {};
  STEP4.portals = STEP4.portals || {};

  STEP4.perf.panelCache = STEP4.perf.panelCache instanceof Map ? STEP4.perf.panelCache : new Map();
  STEP4.perf.lastApplied = STEP4.perf.lastApplied || {};
  STEP4.perf.silent = !!STEP4.perf.silent;
  STEP4.perf.contextKey = STEP4.perf.contextKey || "";

  STEP4.state.status = STEP4.state.status || {};
  STEP4.state.status.panel = STEP4.state.status.panel || "idle";
  STEP4.state.status.layout = STEP4.state.status.layout || "idle";

  STEP4.state.modes = STEP4.state.modes || {};
  STEP4.state.modes.panel = STEP4.state.modes.panel || "auto";

  STEP4.state.locks = STEP4.state.locks || {};
  STEP4.state.locks.panel = !!STEP4.state.locks.panel;

  STEP4.rules.panel = STEP4.rules.panel || {};

  const PANEL_SEARCHABLE_FIELDS = new Set(["Panelbrand"]);

  const DEFAULT_CONFIG = {
    tableSelector: "#panelTable",
    storeKey: "panel_rows",
    dbUrl: "data/panels.json",
    portalClass: "panel-combo-portal",
    comboMinWidth: 240,
    comboFields: [
      "Panelbrand",
      "panel_series",
      "panel_model",
      "panel_power",
      "panel_technology",
      "panel_structure"
    ],
    panelFields: {
      panel_segment: ["segment", "Segment"],
      panel_efficiency_pct: ["efficiency_pct", "efficiency", "Efficiency_pct", "Efficiency"],
      panel_vmp_v: ["vmp_v", "Vmp_V", "vmp", "Vmp"],
      panel_imp_a: ["imp_a", "Imp_A", "imp", "Imp"],
      panel_voc_v: ["voc_v", "Voc_V", "voc", "Voc"],
      panel_isc_a: ["isc_a", "Isc_A", "isc", "Isc"],
      panel_temp_coeff_p_pct: ["temp_coeff_p_pct", "TempCoeffP_pct", "tempCoeffP_pct"],
      panel_dimensions_length_mm: ["length_mm", "Length_mm", "dimensions_length_mm"],
      panel_dimensions_width_mm: ["width_mm", "Width_mm", "dimensions_width_mm"],
      panel_dimensions_thickness_mm: ["thickness_mm", "Thickness_mm", "dimensions_thickness_mm"],
      panel_weight_kg: ["weight_kg", "Weight_kg"],
      panel_cell_type: ["cell_type", "CellType", "cellType"],
      panel_warranty_product_years: ["warranty_product_years", "WarrantyProduct_years"],
      panel_warranty_performance_years: ["warranty_performance_years", "WarrantyPerformance_years"],
      panel_frame_color: ["frame_color", "FrameColor"],
      panel_connector_type: ["connector_type", "ConnectorType"],
      panel_fire_rating: ["fire_rating", "FireRating"],
      panel_max_system_voltage: ["max_system_voltage", "MaxSystemVoltage", "maxSystemVoltage"],
      panel_operating_temp_min_c: ["operating_temp_min_c", "OperatingTempMin_C"],
      panel_operating_temp_max_c: ["operating_temp_max_c", "OperatingTempMax_C"],
      panel_NOCT_c: ["NOCT_c", "NOCT", "noct_c", "noct"],
      panel_pmax_at_noct_w: ["pmax_at_noct_w", "PmaxAtNOCT_W"],
      panel_cells_configuration: ["cells_configuration", "CellsConfiguration", "cell_count", "cells"]
    },
    rules: {
      oversizeFactor: 1.15,
      defaultLossFactor: 0.78,
      preferredOversizeHeadroomW: 120,
      edgePenalty: 3000,
      warningPenalty: 1000,
      countPenalty: 20,
      areaPenalty: 8,
      orientationPenalty: 150,
      minCount: 1,
      gridGapM: 0.03,
      batteryChargeEfficiency: 0.92,
      batteryRoundTripEfficiency: 0.90,
      inverterEfficiency: 0.92,
      monthlyPshFallback: 5
    },
    messages: {
      validationTitle: "وضعیت انتخاب پنل",
      invalidPanelData: "اطلاعات پنل برای محاسبه کامل نیست.",
      noInstallArea: "ابعاد ناحیه نصب وارد نشده است.",
      noPanelSelection: "هنوز پنلی انتخاب نشده است.",
      panelAreaTooHigh: "مساحت موردنیاز پنل‌ها بیشتر از فضای نصب است.",
      partialFit: "فقط بخشی از پنل‌های موردنیاز در ناحیه‌ها جا می‌گیرند.",
      rowBad: "❌ نامناسب",
      rowWarn: "⚠️ هشدار",
      rowGood: "✅ مناسب",
      fallbackNote: "مناسب"
    },
    suggestionLabels: ["کم‌تعداد", "متعادل", "بیشترین سازگاری"]
  };

  async function loadPanelConfig() {
    if (STEP4.db.panelModuleConfig) {
      return STEP4.db.panelModuleConfig;
    }

    try {
      const res = await fetch("data/panel.code.json", { cache: "no-store" });
      if (!res.ok) {
        throw new Error("panel.code.json load failed");
      }

      const json = await res.json();
      STEP4.db.panelModuleConfig = {
        ...DEFAULT_CONFIG,
        ...(json || {}),
        rules: {
          ...DEFAULT_CONFIG.rules,
          ...((json && json.rules) || {})
        },
        panelFields: {
          ...DEFAULT_CONFIG.panelFields,
          ...((json && json.panelFields) || {})
        },
        messages: {
          ...DEFAULT_CONFIG.messages,
          ...((json && json.messages) || {})
        },
        suggestionLabels:
          Array.isArray(json?.suggestionLabels) && json.suggestionLabels.length
            ? json.suggestionLabels
            : DEFAULT_CONFIG.suggestionLabels,
        comboFields:
          Array.isArray(json?.comboFields) && json.comboFields.length
            ? json.comboFields
            : DEFAULT_CONFIG.comboFields
      };
    } catch (error) {
      console.warn("panel config fallback:", error);
      STEP4.db.panelModuleConfig = { ...DEFAULT_CONFIG };
    }

    return STEP4.db.panelModuleConfig;
  }

  const PanelModule = {
    key: "panel",
    tableSelector: DEFAULT_CONFIG.tableSelector,
    storeKey: DEFAULT_CONFIG.storeKey,
    dbUrl: DEFAULT_CONFIG.dbUrl,
    portalClass: DEFAULT_CONFIG.portalClass,
    comboMinWidth: DEFAULT_CONFIG.comboMinWidth,
    comboFields: [...DEFAULT_CONFIG.comboFields],
    panelFields: { ...DEFAULT_CONFIG.panelFields },
    messages: { ...DEFAULT_CONFIG.messages },
    suggestionLabels: [...DEFAULT_CONFIG.suggestionLabels],
    manualOverride: false,
    isPicking: false,
    portalActiveIndex: -1,

    msg(key, fallback = "") {
      return this.messages?.[key] || fallback;
    },

    input(row, name) {
      return s4Qs(`[data-id="${name}"]`, row);
    },

    field(row, name) {
      return s4Qs(`[data-field="${name}"]`, row);
    },

    list(row, name) {
      return s4Qs(`[data-list="${name}"]`, row);
    },

    combo(row, name) {
      return this.input(row, name)?.closest(".combo") || null;
    },

    tbody() {
      return s4Qs(`${this.tableSelector} tbody`);
    },

    rows() {
      return s4Qsa(`${this.tableSelector} tbody tr`);
    },

    firstRow() {
      return s4Qs(`${this.tableSelector} tbody tr`);
    },

    isSearchableField(name) {
      return PANEL_SEARCHABLE_FIELDS.has(name);
    },

    normalizeValue(value) {
      if (value === undefined || value === null) return "";
      return String(value).trim();
    },

    normalizeSearch(value) {
      return this.normalizeValue(value)
        .toLowerCase()
        .replace(/\s+/g, " ")
        .replace(/[\u200c\u200f]/g, "");
    },

    uniqueValues(values) {
      return s4Unique(
        (Array.isArray(values) ? values : [])
          .map(value => this.normalizeValue(value))
          .filter(Boolean)
      );
    },

    val(obj, ...keys) {
      for (const key of keys) {
        if (obj?.[key] !== undefined && obj?.[key] !== null && obj?.[key] !== "") {
          return obj[key];
        }
      }
      return "";
    },

    brand(panel) {
      return this.val(panel, "Panelbrand", "brand", "Brand", "manufacturer");
    },

    series(panel) {
      return this.val(panel, "series", "Series", "panel_series");
    },

    model(panel) {
      return this.val(panel, "model", "Model", "panel_model");
    },

    powerW(panel) {
      return s4Num(this.val(panel, "power_w", "powerW", "Power_W", "pmax_w", "Pmax_W"));
    },

    technology(panel) {
      return this.val(panel, "technology", "Technology", "panel_technology");
    },

    structure(panel) {
      return this.val(panel, "structure", "Structure", "panel_structure");
    },

    vmp(panel) {
      return s4Num(this.val(panel, "vmp_v", "Vmp_V", "vmp", "Vmp"));
    },

    imp(panel) {
      return s4Num(this.val(panel, "imp_a", "Imp_A", "imp", "Imp"));
    },

    voc(panel) {
      return s4Num(this.val(panel, "voc_v", "Voc_V", "voc", "Voc"));
    },

    isc(panel) {
      return s4Num(this.val(panel, "isc_a", "Isc_A", "isc", "Isc"));
    },

    efficiency(panel) {
      return s4Num(this.val(panel, "efficiency_pct", "efficiency", "Efficiency_pct", "Efficiency"));
    },

    lengthMm(panel) {
      return s4Num(this.val(panel, "length_mm", "Length_mm", "dimensions_length_mm"));
    },

    widthMm(panel) {
      return s4Num(this.val(panel, "width_mm", "Width_mm", "dimensions_width_mm"));
    },

    areaM2(panel) {
      const lengthM = this.lengthMm(panel) / 1000;
      const widthM = this.widthMm(panel) / 1000;

      if (lengthM > 0 && widthM > 0) {
        return lengthM * widthM;
      }

      const power = this.powerW(panel);
      const eff = this.efficiency(panel);
      if (power > 0 && eff > 0) {
        return power / (1000 * (eff / 100));
      }

      return 0;
    },

    identity(panel) {
      return [
        this.brand(panel),
        this.series(panel),
        this.model(panel),
        this.powerW(panel)
      ].join("|");
    },

    cacheKey(panel) {
      return [this.identity(panel), STEP4.perf.contextKey || ""].join("|");
    },

    safeSessionJson(key) {
      try {
        return JSON.parse(sessionStorage.getItem(key) || "null");
      } catch (_) {
        return null;
      }
    },

    textFromId(id) {
      const el = document.getElementById(id);
      return el ? String(el.textContent || "").trim() : "";
    },

    normalizeMonthKey(value) {
      const raw = String(value || "").trim().toLowerCase();
      if (!raw) return "";

      const flat = raw
        .replace(/\s+/g, "")
        .replace(/‌/g, "")
        .replace(/-/g, "")
        .replace(/_/g, "");

      const map = {
        farvardin: ["farvardin", "فروردین", "1", "01"],
        ordibehesht: ["ordibehesht", "اردیبهشت", "2", "02"],
        khordad: ["khordad", "خرداد", "3", "03"],
        tir: ["tir", "تیر", "4", "04"],
        mordad: ["mordad", "مرداد", "5", "05"],
        shahrivar: ["shahrivar", "شهریور", "6", "06"],
        mehr: ["mehr", "مهر", "7", "07"],
        aban: ["aban", "آبان", "8", "08"],
        azar: ["azar", "آذر", "9", "09"],
        dey: ["dey", "دی", "10"],
        bahman: ["bahman", "بهمن", "11"],
        esfand: ["esfand", "اسفند", "12"]
      };

      for (const [key, aliases] of Object.entries(map)) {
        if (aliases.some(alias => flat === String(alias).toLowerCase())) {
          return key;
        }
      }

      if (flat.includes("فرورد")) return "farvardin";
      if (flat.includes("اردی")) return "ordibehesht";
      if (flat.includes("خرد")) return "khordad";
      if (flat === "تیر" || flat.includes("tir")) return "tir";
      if (flat.includes("مرد")) return "mordad";
      if (flat.includes("شهری")) return "shahrivar";
      if (flat.includes("مهر")) return "mehr";
      if (flat.includes("آبا") || flat.includes("aban")) return "aban";
      if (flat.includes("آذر") || flat.includes("azar")) return "azar";
      if (flat === "دی" || flat.includes("dey")) return "dey";
      if (flat.includes("بهم")) return "bahman";
      if (flat.includes("اسف")) return "esfand";

      return "";
    },

    selectedMonthKey() {
      const step2 = this.safeSessionJson("solar_calc_step2") || {};
      const step4 = this.safeSessionJson("solar_calc_step4") || {};
      const climate = window.step4Climate || {};

      const rawMonth =
        STEP4.state?.selectedMonth ||
        STEP4.state?.month ||
        step4?.selectedMonth ||
        step4?.month ||
        climate?.selectedMonth ||
        climate?.month ||
        step2?.selectedMonth ||
        step2?.month ||
        step2?.bill_month ||
        step2?.usage_month ||
        this.textFromId("selectedMonth") ||
        this.textFromId("sumMonth") ||
        "";

      return this.normalizeMonthKey(rawMonth);
    },

    monthlyPshValue(monthKey) {
      const monthToId = {
        farvardin: "sumJan",
        ordibehesht: "sumFeb",
        khordad: "sumMar",
        tir: "sumApr",
        mordad: "sumMay",
        shahrivar: "sumJun",
        mehr: "sumJul",
        aban: "sumAug",
        azar: "sumSep",
        dey: "sumOct",
        bahman: "sumNov",
        esfand: "sumDec"
      };

      const id = monthToId[monthKey];
      return id ? s4Num(this.textFromId(id)) : 0;
    },

    annualPSH() {
      return (
        s4Num(window.step4Climate?.annualPSH) ||
        s4Num(window.step4Climate?.pshAnnual) ||
        s4Num(this.textFromId("sumPSH")) ||
        s4Num(STEP4.state?.annualPSH) ||
        s4Num(DEFAULT_CONFIG.rules.monthlyPshFallback)
      );
    },

    selectedMonthPSH() {
      const monthKey = this.selectedMonthKey();
      const monthly = this.monthlyPshValue(monthKey);

      if (monthly > 0) {
        return monthly;
      }

      return this.annualPSH();
    },

    inferSystemType() {
      const step2 = this.safeSessionJson("solar_calc_step2") || {};
      const raw =
        step2?.system_type ||
        step2?.systemType ||
        STEP4.state?.systemType ||
        this.textFromId("system_type") ||
        "";

      const value = String(raw || "").trim().toLowerCase();
      const flat = value.replace(/\s+/g, "").replace(/‌/g, "").replace(/-/g, "");

      if (
        flat.includes("ongrid") ||
        flat.includes("gridtie") ||
        flat.includes("متصلبهشبکه") ||
        flat.includes("ongrid")
      ) {
        return "on-grid";
      }

      if (
        flat.includes("offgrid") ||
        flat.includes("standalone") ||
        flat.includes("مستقل") ||
        flat.includes("آفگرید")
      ) {
        return "off-grid";
      }

      if (
        flat.includes("hybrid") ||
        flat.includes("هیبرید") ||
        flat.includes("هایبرید")
      ) {
        return "hybrid";
      }

      const hasNightLoad = this.energySummary().nightEnergyWh > 0;
      return hasNightLoad ? "hybrid" : "on-grid";
    },

    energySummary() {
      const step3Session = this.safeSessionJson("solar_calc_step3_summary") || {};
      const step3Global = window.step3Summary || {};

      const src = {
        ...step3Session,
        ...step3Global
      };

      return {
        dayEnergyWh:
          s4Num(src.dayEnergy) ||
          s4Num(src.totalDayWh) ||
          s4Num(src.day_wh) ||
          0,
        nightEnergyWh:
          s4Num(src.nightEnergy) ||
          s4Num(src.totalNightWh) ||
          s4Num(src.night_wh) ||
          0,
        peakW:
          s4Num(src.peakW) ||
          0
      };
    },

    batteryChargeEfficiency() {
      return Math.max(
        0.5,
        Math.min(
          1,
          s4Num(
            STEP4.rules.panel?.batteryChargeEfficiency,
            STEP4.rules.battery?.batteryChargeEfficiency,
            DEFAULT_CONFIG.rules.batteryChargeEfficiency
          )
        )
      );
    },

    batteryRoundTripEfficiency() {
      return Math.max(
        0.5,
        Math.min(
          1,
          s4Num(
            STEP4.rules.panel?.batteryRoundTripEfficiency,
            STEP4.rules.battery?.roundTripEfficiency,
            STEP4.rules.battery?.batteryRoundTripEfficiency,
            DEFAULT_CONFIG.rules.batteryRoundTripEfficiency
          )
        )
      );
    },

    inverterEfficiency() {
      return Math.max(
        0.5,
        Math.min(
          1,
          s4Num(
            STEP4.rules.panel?.inverterEfficiency,
            STEP4.rules.battery?.inverterEfficiency,
            DEFAULT_CONFIG.rules.inverterEfficiency
          )
        )
      );
    },
    energyPlan() {
      const engine = STEP4.designEngine || window.designEngine;

      if (!engine?.calculate) {
        throw new Error("DesignEngine قبل از panel.code.js بارگذاری نشده است.");
      }

      const design = engine.calculate();

      return {
        systemType: design.project.systemType,
        dayEnergyWh: design.project.load.dayWh,
        nightEnergyWh: design.project.load.nightWh,
        batteryChargeWhNeeded: design.energy.batteryLossWh,
        arrayEnergyWh: design.energy.sourceEquivalentWh,
        psh: design.energy.psh,
        lossFactor: design.energy.performanceRatio,
        oversizeFactor: design.energy.designMargin,
        inverterEff: design.rules.battery.inverterEfficiency,
        batteryChargeEff: 1,
        batteryRoundTripEff: design.rules.battery.roundTripEfficiency,
        requiredPvPowerW: design.pv.requiredDcW,
        engineDesign: design
      };
    },

    ensurePortal() {
      if (STEP4.portals?.panel && document.body.contains(STEP4.portals.panel)) {
        return STEP4.portals.panel;
      }

      const portal = document.createElement("div");
      portal.className = this.portalClass || "panel-combo-portal";
      portal.style.position = "fixed";
      portal.style.zIndex = "2147483647";
      portal.style.display = "none";
      portal.style.minWidth = `${this.comboMinWidth || 240}px`;
      portal.style.maxHeight = "320px";
      portal.style.overflowY = "auto";
      portal.style.overflowX = "hidden";
      portal.style.background = "#fff";
      portal.style.border = "1px solid rgba(0,0,0,.12)";
      portal.style.borderRadius = "14px";
      portal.style.boxShadow = "0 18px 40px rgba(0,0,0,.18)";
      portal.style.direction = "rtl";

      document.body.appendChild(portal);
      STEP4.portals.panel = portal;
      return portal;
    },

    positionPortal(combo, portal) {
      if (!combo || !portal) return;

      const rect = combo.getBoundingClientRect();
      const viewportWidth = window.innerWidth || document.documentElement.clientWidth;
      const viewportHeight = window.innerHeight || document.documentElement.clientHeight;

      const width = Math.max(rect.width, this.comboMinWidth || 240);
      portal.style.width = `${width}px`;

      const estimatedHeight = Math.min(320, Math.max(56, portal.scrollHeight || 200));
      const spaceBelow = viewportHeight - rect.bottom;
      const openUp = spaceBelow < Math.min(estimatedHeight, 220) && rect.top > estimatedHeight;

      let left = rect.left;
      if ((left + width) > (viewportWidth - 8)) {
        left = Math.max(8, viewportWidth - width - 8);
      }

      portal.style.left = `${left}px`;
      portal.style.top = openUp
        ? `${Math.max(8, rect.top - estimatedHeight - 6)}px`
        : `${Math.min(viewportHeight - 8, rect.bottom + 6)}px`;
    },

    notifyPreview(force = false) {
      window.panelPreviewRefreshFromState?.(force);
    },

    resetRow(row) {
      s4Qsa("input", row).forEach(input => {
        input.value = input.type === "number" ? "0" : "";
      });

      s4Qsa("[data-field]", row).forEach(el => {
        el.textContent = "--";
      });

      s4Qsa(".list", row).forEach(el => {
        el.innerHTML = "";
        el.style.display = "none";
      });

      s4Qsa(".combo", row).forEach(el => {
        el.classList.remove("open");
      });

      row.dataset.panelTotalPowerW = "0";
      row.dataset.panelRequiredAreaM2 = "0";
      row.dataset.dcAcRatio = "0";
      row.dataset.layoutKnown = "0";
      row.dataset.totalPanels = "0";
      row.dataset.panelOrientation = "auto";
      row.dataset.panelLayoutJson = "";
      row.dataset.systemType = "";
      row.dataset.designPsh = "0";
      row.dataset.designArrayEnergyWh = "0";
      row.dataset.designBatteryChargeWh = "0";
      delete row.dataset.panelManual;
    },

    markManual(row, value = true) {
      if (!row) return;
      row.dataset.panelManual = value ? "1" : "0";
      if (value) this.manualOverride = true;
    },

    ensureSearchableInputState(row, name) {
      if (!this.isSearchableField(name)) return;

      const input = this.input(row, name);
      if (!input) return;

      input.readOnly = false;
      input.removeAttribute("readonly");
      input.setAttribute("autocomplete", "off");
      input.setAttribute("spellcheck", "false");
      input.style.caretColor = "";
      input.style.cursor = "text";
      input.style.userSelect = "text";
    },

    getComboSourceValues(row, name) {
      const list = this.list(row, name);
      if (!list) return [];
      if (Array.isArray(list.__allValues)) return list.__allValues.slice();

      const values = [...list.children]
        .map(item => this.normalizeValue(item.dataset.value || item.textContent))
        .filter(Boolean);

      list.__allValues = values.slice();
      return values;
    },

    filterSearchableCombo(row, name, keyword) {
      if (!this.isSearchableField(name)) return;

      const list = this.list(row, name);
      if (!list) return;

      const allValues = this.getComboSourceValues(row, name);
      const query = this.normalizeSearch(keyword);

      const filtered = !query
        ? allValues
        : allValues.filter(value => this.normalizeSearch(value).includes(query));

      this.setComboItems(row, name, filtered, { cacheSource: false });

      const combo = this.combo(row, name);
      if (combo?.classList.contains("open")) {
        this.renderPortalItems(row, name);
      }
    },

    clearPortalHighlight() {
      const portal = STEP4.portals?.panel;
      if (!portal) return;

      [...portal.children].forEach(item => {
        item.classList.remove("is-active");
        item.style.background = "#fff";
      });
    },

    highlightPortalItem(index) {
      const portal = STEP4.portals?.panel;
      if (!portal) return;

      const items = [...portal.children].filter(item => item.classList.contains("comboItem"));
      if (!items.length) {
        this.portalActiveIndex = -1;
        return;
      }

      const safeIndex = Math.max(0, Math.min(index, items.length - 1));
      this.clearPortalHighlight();

      const active = items[safeIndex];
      if (!active) {
        this.portalActiveIndex = -1;
        return;
      }

      active.classList.add("is-active");
      active.style.background = "rgba(16,185,129,.10)";
      active.scrollIntoView({ block: "nearest" });
      this.portalActiveIndex = safeIndex;
    },

    movePortalHighlight(step = 1) {
      const portal = STEP4.portals?.panel;
      if (!portal || portal.style.display === "none") return false;

      const items = [...portal.children].filter(item => item.classList.contains("comboItem"));
      if (!items.length) return false;

      const current = typeof this.portalActiveIndex === "number" ? this.portalActiveIndex : -1;
      const next = current < 0
        ? (step > 0 ? 0 : items.length - 1)
        : Math.max(0, Math.min(items.length - 1, current + step));

      this.highlightPortalItem(next);
      return true;
    },

    selectHighlightedOrFirst(row, name) {
      const portal = STEP4.portals?.panel;
      const input = this.input(row, name);
      if (!portal || !input) return false;

      const items = [...portal.children].filter(item => item.classList.contains("comboItem"));
      if (!items.length) return false;

      const index = this.portalActiveIndex >= 0 ? this.portalActiveIndex : 0;
      const item = items[index] || items[0];
      if (!item) return false;

      this.isPicking = false;
      this.markManual(row, true);
      s4SetValue(input, item.dataset.value || item.textContent || "");
      this.closeCombos();
      input.dispatchEvent(new Event("change", { bubbles: true }));
      return true;
    },

    async loadDb() {
      if (Array.isArray(STEP4.db.panels) && STEP4.db.panels.length) {
        return;
      }

      const res = await fetch(this.dbUrl, { cache: "no-store" });
      if (!res.ok) {
        throw new Error("panels.json load failed");
      }

      const data = await res.json();
      STEP4.db.panels = Array.isArray(data) ? data : [];
    },

    saveRows() {
      const rows = this.rows().map(row => ({
        count: this.input(row, "panel_count")?.value || "0",
        Ns: this.input(row, "panel_Ns")?.value || "0",
        Np: this.input(row, "panel_Np")?.value || "0",
        brand: this.input(row, "Panelbrand")?.value || "",
        series: this.input(row, "panel_series")?.value || "",
        model: this.input(row, "panel_model")?.value || "",
        power: this.input(row, "panel_power")?.value || "",
        technology: this.input(row, "panel_technology")?.value || "",
        structure: this.input(row, "panel_structure")?.value || "",
        manual: row.dataset.panelManual === "1"
      }));

      s4Save(this.storeKey, rows);
    },

    loadRows() {
      return s4LoadArray(this.storeKey);
    },

    clearDetails(row) {
      Object.keys(this.panelFields).forEach(key => {
        s4SetText(this.field(row, key), "--");
      });

      s4SetText(this.field(row, "panel_status"), "--");
      row.dataset.panelTotalPowerW = "0";
      row.dataset.panelRequiredAreaM2 = "0";
      row.dataset.dcAcRatio = "0";
      row.dataset.layoutKnown = "0";
      row.dataset.totalPanels = "0";
      row.dataset.panelOrientation = "auto";
      row.dataset.panelLayoutJson = "";
      row.dataset.systemType = "";
      row.dataset.designPsh = "0";
      row.dataset.designArrayEnergyWh = "0";
      row.dataset.designBatteryChargeWh = "0";
    },

    fillDetails(row, panel) {
      Object.entries(this.panelFields).forEach(([ui, keys]) => {
        const el = this.field(row, ui);
        if (!el) return;

        const values = Array.isArray(keys) ? keys : [keys];
        const value = this.val(panel, ...values);
        el.textContent = value !== "" ? value : "--";
      });
    },

    setComboItems(row, name, values, options = {}) {
      const list = this.list(row, name);
      if (!list) return;

      const items = this.uniqueValues(values);
      list.innerHTML = "";

      if (options.cacheSource !== false) {
        list.__allValues = items.slice();
      }

      items.forEach(value => {
        const item = document.createElement("div");
        item.className = "comboItem";
        item.dataset.value = value;
        item.textContent = value;
        list.appendChild(item);
      });
    },

    populateInitialRowCombos(row) {
      const db = STEP4.db.panels || [];
      this.setComboItems(row, "Panelbrand", db.map(item => this.brand(item)));
      this.setComboItems(row, "panel_series", db.map(item => this.series(item)));
      this.setComboItems(row, "panel_model", db.map(item => this.model(item)));
      this.setComboItems(row, "panel_power", db.map(item => this.powerW(item)));
      this.setComboItems(row, "panel_technology", db.map(item => this.technology(item)));
      this.setComboItems(row, "panel_structure", db.map(item => this.structure(item)));
    },

    getFilteredPanels(row) {
      const brand = this.input(row, "Panelbrand")?.value || "";
      const series = this.input(row, "panel_series")?.value || "";
      const model = this.input(row, "panel_model")?.value || "";
      const power = this.input(row, "panel_power")?.value || "";
      const technology = this.input(row, "panel_technology")?.value || "";

      const byBrand = STEP4.db.panels.filter(item => !brand || this.brand(item) === brand);
      const bySeries = byBrand.filter(item => !series || this.series(item) === series);
      const byModel = bySeries.filter(item => !model || this.model(item) === model);
      const byPower = byModel.filter(item => !power || String(this.powerW(item)) === String(power));
      const byTechnology = byPower.filter(item => !technology || this.technology(item) === technology);

      return {
        byBrand,
        bySeries,
        byModel,
        byPower,
        byTechnology
      };
    },

    populateDependentCombos(row) {
      const filtered = this.getFilteredPanels(row);

      this.setComboItems(row, "Panelbrand", STEP4.db.panels.map(item => this.brand(item)));
      this.setComboItems(row, "panel_series", filtered.byBrand.map(item => this.series(item)));
      this.setComboItems(row, "panel_model", filtered.bySeries.map(item => this.model(item)));
      this.setComboItems(row, "panel_power", filtered.byModel.map(item => this.powerW(item)));
      this.setComboItems(row, "panel_technology", filtered.byPower.map(item => this.technology(item)));
      this.setComboItems(row, "panel_structure", filtered.byTechnology.map(item => this.structure(item)));
    },

    getListValues(row, name) {
      const list = this.list(row, name);
      if (!list) return [];
      return [...list.children]
        .map(item => this.normalizeValue(item.dataset.value || item.textContent))
        .filter(Boolean);
    },

    autofillTrailingFields(row) {
      const fields = [
        "Panelbrand",
        "panel_series",
        "panel_model",
        "panel_power",
        "panel_technology",
        "panel_structure"
      ];

      let changed = false;
      let safety = 0;

      while (safety < 12) {
        safety += 1;
        this.populateDependentCombos(row);

        let localChanged = false;

        fields.forEach(name => {
          const input = this.input(row, name);
          if (!input || input.value) return;

          const values = this.getListValues(row, name);
          if (values.length === 1) {
            s4SetValue(input, values[0]);
            changed = true;
            localChanged = true;
          }
        });

        if (!localChanged) break;
      }

      const panel = this.find(row);
      if (panel) {
        this.apply(row, panel);
        return { changed, matched: true, panel };
      }

      this.saveRows();
      this.notifyPreview(false);
      return { changed: false, matched: false, panel: null };
    },

    handleCascadeChange(row, fieldsToReset = [], options = {}) {
      const skipAutofill = !!options.skipAutofill;

      this.markManual(row, true);

      fieldsToReset.forEach(name => {
        const input = this.input(row, name);
        if (input) s4SetValue(input, "");
      });

      this.clearDetails(row);
      this.populateDependentCombos(row);

      if (!skipAutofill) {
        const auto = this.autofillTrailingFields(row);
        if (auto?.matched) {
          return;
        }

        const panel = this.find(row);
        if (panel) {
          this.apply(row, panel);
          return;
        }
      }

      this.saveRows();
      this.notifyPreview(true);
    },

    renderPortalItems(row, name) {
      const portal = this.ensurePortal();
      const list = this.list(row, name);
      const combo = this.combo(row, name);

      if (!portal || !list || !combo) return false;

      const items = [...list.children];
      if (!items.length) {
        portal.innerHTML = "";
        portal.classList.remove("show");
        portal.style.display = "none";
        this.portalActiveIndex = -1;
        return false;
      }

      portal.innerHTML = "";
      this.portalActiveIndex = -1;

      items.forEach((node, index) => {
        const item = document.createElement("div");
        item.className = "comboItem";
        item.dataset.value = node.dataset.value || node.textContent || "";
        item.textContent = node.textContent || "";

        item.addEventListener("mouseenter", () => {
          this.highlightPortalItem(index);
        });

        item.addEventListener("mousedown", event => {
          event.preventDefault();
          event.stopPropagation();
        });

        item.addEventListener("click", event => {
          event.preventDefault();
          event.stopPropagation();

          const input = this.input(row, name);
          if (!input) return;

          this.isPicking = false;
          this.markManual(row, true);
          s4SetValue(input, item.dataset.value);
          this.closeCombos();
          input.dispatchEvent(new Event("change", { bubbles: true }));
        });

        portal.appendChild(item);
      });

      this.positionPortal(combo, portal);
      portal.style.display = "block";
      portal.classList.add("show");
      this.highlightPortalItem(0);
      return true;
    },

    closeCombos() {
      s4Qsa(`${this.tableSelector} .combo.open`).forEach(combo => {
        combo.classList.remove("open");
      });

      s4Qsa(`${this.tableSelector} .list`).forEach(list => {
        list.style.display = "none";
      });

      const portal = STEP4.portals?.panel;
      if (portal) {
        portal.classList.remove("show");
        portal.style.display = "none";
        portal.innerHTML = "";
      }

      this.portalActiveIndex = -1;
      this.isPicking = false;
    },

    openPortalCombo(row, name) {
      const combo = this.combo(row, name);
      const list = this.list(row, name);

      if (!combo || !list || !list.children.length) {
        return false;
      }

      this.closeCombos();
      combo.classList.add("open");
      return this.renderPortalItems(row, name);
    },

    openCombo(row, name) {
      const input = this.input(row, name);
      const combo = this.combo(row, name);
      const list = this.list(row, name);

      if (!input || !combo || !list) return;

      this.isPicking = true;
      this.markManual(row, true);
      this.populateDependentCombos(row);

      if (this.isSearchableField(name)) {
        this.ensureSearchableInputState(row, name);
        this.filterSearchableCombo(row, name, input.value);
      }

      if (!list.children.length) {
        if (!this.isSearchableField(name)) {
          this.autofillTrailingFields(row);
        }
        this.closeCombos();
        return;
      }

      if (combo.classList.contains("open")) {
        this.positionPortal(combo, this.ensurePortal());
        return;
      }

      STEP4.modules.inverter?.closeCombos?.();
      STEP4.modules.battery?.closeCombos?.();
      this.openPortalCombo(row, name);
    },

    setupCombo(row, name) {
      const input = this.input(row, name);
      const combo = this.combo(row, name);
      const arrow = combo?.querySelector(".arrow");
      const clear = combo?.querySelector(".clear");

      if (!input || !combo || combo.dataset[`bound_${name}`] === "1") return;
      combo.dataset[`bound_${name}`] = "1";

      const searchable = this.isSearchableField(name);

      if (searchable) {
        this.ensureSearchableInputState(row, name);

        input.addEventListener("focus", event => {
          event.stopPropagation();
          this.openCombo(row, name);
        });

        input.addEventListener("click", event => {
          event.stopPropagation();
          this.openCombo(row, name);
        });

        input.addEventListener("input", () => {
          this.ensureSearchableInputState(row, name);
          this.openCombo(row, name);
          this.filterSearchableCombo(row, name, input.value);
        });

        input.addEventListener("keydown", event => {
          if (event.key === "ArrowDown") {
            event.preventDefault();
            this.movePortalHighlight(1);
            return;
          }

          if (event.key === "ArrowUp") {
            event.preventDefault();
            this.movePortalHighlight(-1);
            return;
          }

          if (event.key === "Enter") {
            event.preventDefault();
            this.selectHighlightedOrFirst(row, name);
            return;
          }

          if (event.key === "Escape") {
            event.preventDefault();
            this.closeCombos();
          }
        });

        input.addEventListener("blur", () => {
          setTimeout(() => {
            this.ensureSearchableInputState(row, name);
          }, 0);
        });
      } else {
        const openHandler = event => {
          event.preventDefault();
          event.stopPropagation();
          this.openCombo(row, name);
        };

        input.addEventListener("mousedown", openHandler);
        input.addEventListener("click", openHandler);
        input.addEventListener("focus", () => this.openCombo(row, name));
      }

      arrow?.addEventListener("mousedown", event => {
        event.preventDefault();
        event.stopPropagation();
        this.openCombo(row, name);
      });

      arrow?.addEventListener("click", event => {
        event.preventDefault();
        event.stopPropagation();
        this.openCombo(row, name);
      });

      clear?.addEventListener("mousedown", event => {
        event.preventDefault();
        event.stopPropagation();

        this.markManual(row, true);
        s4SetValue(input, "");
        this.closeCombos();

        input.dispatchEvent(new CustomEvent("panel-clear", {
          bubbles: true,
          detail: { field: name }
        }));
      });
    },

    find(row) {
      const brand = this.input(row, "Panelbrand")?.value || "";
      const series = this.input(row, "panel_series")?.value || "";
      const model = this.input(row, "panel_model")?.value || "";
      const power = this.input(row, "panel_power")?.value || "";
      const technology = this.input(row, "panel_technology")?.value || "";
      const structure = this.input(row, "panel_structure")?.value || "";

      return STEP4.db.panels.find(item =>
        (!brand || this.brand(item) === brand) &&
        (!series || this.series(item) === series) &&
        (!model || this.model(item) === model) &&
        (!power || String(this.powerW(item)) === String(power)) &&
        (!technology || this.technology(item) === technology) &&
        (!structure || this.structure(item) === structure)
      ) || null;
    },

    roofAreaM2() {
      const roof = typeof window.step4RoofInputs === "function"
        ? window.step4RoofInputs()
        : { areaM2: 0 };
      return Math.max(0, s4Num(roof?.areaM2));
    },

    zoneLayoutsForPanel(panel, appliedOptions = null) {
      const zones = STEP4.modules.zones?.getEnabled?.() || [];
      const previewOptions =
        appliedOptions ||
        STEP4.modules.panel?.previewOptions?.() ||
        STEP4.state?.panel?.previewApplied ||
        { orientation: "auto", layoutMode: "auto" };

      const panelLengthM = this.lengthMm(panel) / 1000;
      const panelWidthM = this.widthMm(panel) / 1000;
      const gridGap = s4Num(STEP4.rules.panel?.gridGapM, DEFAULT_CONFIG.rules.gridGapM);

      const result = {
        known: false,
        totalMaxPanels: 0,
        orientation: "auto",
        zoneLayouts: []
      };

      if (!(panelLengthM > 0 && panelWidthM > 0)) {
        return result;
      }

      const longSide = Math.max(panelLengthM, panelWidthM);
      const shortSide = Math.min(panelLengthM, panelWidthM);
      const requestedOrientation = previewOptions?.orientation || "auto";

      const orientations = requestedOrientation === "Portrait" || requestedOrientation === "Landscape"
        ? [requestedOrientation]
        : ["Portrait", "Landscape"];

      let bestLayout = null;

      zones.forEach((zone, zoneIndex) => {
        const lengthM = Math.max(0, s4Num(zone.lengthM));
        const widthM = Math.max(0, s4Num(zone.widthM));
        const edge = Math.max(0, s4Num(zone.edgeMarginM));
        const walkway = Math.max(0, s4Num(zone.walkwayM));
        const rowSpacingM = Math.max(0, s4Num(zone.rowSpacingM, gridGap));

        if (!(lengthM > 0 && widthM > 0)) {
          result.zoneLayouts.push({
            zoneId: zone.id || `zone_${zoneIndex}`,
            zoneName: zone.name || `ناحیه ${zoneIndex + 1}`,
            zone,
            placed: 0,
            cols: 0,
            rows: 0,
            usedRows: 0,
            panelLengthM,
            panelWidthM,
            orientation: requestedOrientation === "auto" ? "Portrait" : requestedOrientation
          });
          return;
        }

        const usableW = Math.max(0, lengthM - (edge * 2));
        const usableD = Math.max(0, widthM - (edge * 2) - walkway);

        let zoneBest = null;

        orientations.forEach(orientation => {
          const panelW = orientation === "Portrait" ? shortSide : longSide;
          const panelD = orientation === "Portrait" ? longSide : shortSide;
          const gapY = Math.max(gridGap, rowSpacingM);

          const cols = panelW > 0
            ? Math.max(0, Math.floor((usableW + gridGap) / (panelW + gridGap)))
            : 0;

          const rows = panelD > 0
            ? Math.max(0, Math.floor((usableD + gapY) / (panelD + gapY)))
            : 0;

          const capacity = Math.max(0, cols * rows);

          const candidate = {
            zoneId: zone.id || `zone_${zoneIndex}`,
            zoneName: zone.name || `ناحیه ${zoneIndex + 1}`,
            zone,
            placed: capacity,
            cols,
            rows,
            usedRows: rows,
            panelLengthM,
            panelWidthM,
            orientation,
            widthPerPanelM: panelW,
            depthPerPanelM: panelD
          };

          if (!zoneBest || candidate.placed > zoneBest.placed) {
            zoneBest = candidate;
          }
        });

        result.zoneLayouts.push(zoneBest || {
          zoneId: zone.id || `zone_${zoneIndex}`,
          zoneName: zone.name || `ناحیه ${zoneIndex + 1}`,
          zone,
          placed: 0,
          cols: 0,
          rows: 0,
          usedRows: 0,
          panelLengthM,
          panelWidthM,
          orientation: "Portrait"
        });
      });

      const totalPortrait = result.zoneLayouts
        .filter(item => item.orientation === "Portrait")
        .reduce((sum, item) => sum + s4Num(item.placed), 0);

      const totalLandscape = result.zoneLayouts
        .filter(item => item.orientation === "Landscape")
        .reduce((sum, item) => sum + s4Num(item.placed), 0);

      bestLayout = requestedOrientation === "Portrait" || requestedOrientation === "Landscape"
        ? requestedOrientation
        : (totalLandscape > totalPortrait ? "Landscape" : "Portrait");

      result.zoneLayouts = result.zoneLayouts.map(zoneLayout => {
        if (requestedOrientation !== "auto") return zoneLayout;

        const zone = zoneLayout.zone || {};
        const usableW = Math.max(0, s4Num(zone.lengthM) - (s4Num(zone.edgeMarginM) * 2));
        const usableD = Math.max(0, s4Num(zone.widthM) - (s4Num(zone.edgeMarginM) * 2) - s4Num(zone.walkwayM));
        const rowSpacingM = Math.max(gridGap, s4Num(zone.rowSpacingM, gridGap));
        const orientation = bestLayout;
        const panelW = orientation === "Portrait" ? shortSide : longSide;
        const panelD = orientation === "Portrait" ? longSide : shortSide;
        const cols = panelW > 0 ? Math.max(0, Math.floor((usableW + gridGap) / (panelW + gridGap))) : 0;
        const rows = panelD > 0 ? Math.max(0, Math.floor((usableD + rowSpacingM) / (panelD + rowSpacingM))) : 0;

        return {
          ...zoneLayout,
          orientation,
          cols,
          rows,
          usedRows: rows,
          placed: Math.max(0, cols * rows)
        };
      });

      result.totalMaxPanels = result.zoneLayouts.reduce((sum, item) => sum + s4Num(item.placed), 0);
      result.known = result.totalMaxPanels > 0 || result.zoneLayouts.some(item => s4Num(item.zone?.lengthM) > 0 && s4Num(item.zone?.widthM) > 0);
      result.orientation = bestLayout;

      return result;
    },
    requiredPvPowerW() {
      const engine = STEP4.designEngine || window.designEngine;

      if (!engine?.calculate) {
        return 0;
      }

      return s4Num(engine.calculate()?.pv?.requiredDcW, 0);
    },
    calculate(row, panel) {
      const selectedPanel = panel || this.find(row);
      const engine = STEP4.designEngine || window.designEngine;
      const design = engine?.calculate?.();
      const requiredPowerW = s4Num(design?.pv?.requiredDcW, 0);
      const roofArea = this.roofAreaM2();

      if (!selectedPanel || !design) {
        return {
          known: false,
          requiredPowerW,
          totalPanels: 0,
          totalPowerW: 0,
          requiredAreaM2: 0,
          orientation: "auto",
          Ns: 0,
          Np: 0,
          design: design || null,
          layout: {
            known: false,
            totalMaxPanels: 0,
            orientation: "auto",
            zoneLayouts: []
          }
        };
      }

      const powerW = this.powerW(selectedPanel);
      const areaM2 = this.areaM2(selectedPanel);

      if (!(powerW > 0 && areaM2 > 0)) {
        return {
          known: false,
          requiredPowerW,
          totalPanels: 0,
          totalPowerW: 0,
          requiredAreaM2: 0,
          orientation: "auto",
          Ns: 0,
          Np: 0,
          design: this.energyPlan(),
          engineDesign: design,
          layout: {
            known: false,
            totalMaxPanels: 0,
            orientation: "auto",
            zoneLayouts: []
          }
        };
      }

      const layout = this.zoneLayoutsForPanel(selectedPanel);
      const totalMaxPanels = Math.max(0, s4Num(layout.totalMaxPanels, 0));
      const evaluation = engine.evaluatePanel(selectedPanel, design, {
        maxInstallablePanels: totalMaxPanels
      });

      const totalPanels = Math.max(
        s4Num(STEP4.rules.panel?.minCount, DEFAULT_CONFIG.rules.minCount),
        s4Num(evaluation.requiredCount, 0)
      );

      const inverterRow = STEP4.modules.inverter?.firstRow?.() ||
        document.querySelector("#invertersTable tbody tr");

      const mpptMin = s4Num(
        STEP4.modules.inverter?.field?.(inverterRow, "inv_MPPT_Vmin")?.textContent
      );
      const mpptMax = s4Num(
        STEP4.modules.inverter?.field?.(inverterRow, "inv_MPPT_Vmax")?.textContent
      );
      const maxDcV = s4Num(
        STEP4.modules.inverter?.field?.(inverterRow, "inv_Max_Dc_V")?.textContent
      );
      const maxMpptCurrent = s4Num(
        STEP4.modules.inverter?.field?.(inverterRow, "inv_Max_MPPT_Current_A")?.textContent
      );
      const stringsPerMppt = Math.max(
        1,
        s4Num(
          STEP4.modules.inverter?.field?.(inverterRow, "inv_Strings_per_MPPT")?.textContent,
          1
        )
      );
      const numMppt = Math.max(
        1,
        s4Num(
          STEP4.modules.inverter?.field?.(inverterRow, "inv_Num_MPPT")?.textContent,
          1
        )
      );

      const voc = this.voc(selectedPanel);
      const vmp = this.vmp(selectedPanel);
      const imp = this.imp(selectedPanel);

      let bestNs = totalPanels > 0 ? totalPanels : 0;
      let bestNp = totalPanels > 0 ? 1 : 0;
      let bestScore = Number.MAX_SAFE_INTEGER;

      if (totalPanels > 0) {
        for (let ns = 1; ns <= totalPanels; ns += 1) {
          if (totalPanels % ns !== 0) {
            continue;
          }

          const np = totalPanels / ns;
          const stringVoc = ns * voc;
          const stringVmp = ns * vmp;
          const stringsPerTracker = Math.ceil(np / numMppt);
          const trackerCurrent = stringsPerTracker * imp;

          let penalty = 0;

          if (maxDcV > 0 && stringVoc > maxDcV) {
            penalty += 1000000;
          }
          if (mpptMin > 0 && stringVmp < mpptMin) {
            penalty += 100000;
          }
          if (mpptMax > 0 && stringVmp > mpptMax) {
            penalty += 100000;
          }
          if (maxMpptCurrent > 0 && trackerCurrent > maxMpptCurrent) {
            penalty += 100000;
          }
          if (stringsPerTracker > stringsPerMppt) {
            penalty += 100000;
          }

          penalty += Math.abs(ns - Math.sqrt(totalPanels)) * 10;
          penalty += np;

          if (penalty < bestScore) {
            bestScore = penalty;
            bestNs = ns;
            bestNp = np;
          }
        }
      }

      const selectedInverterPowerW =
        s4Num(STEP4.modules.inverter?.input?.(inverterRow, "inv_power")?.value) *
        Math.max(
          1,
          s4Num(STEP4.modules.inverter?.input?.(inverterRow, "inv_count")?.value, 1)
        );

      return {
        known: true,
        panel: selectedPanel,
        requiredPowerW,
        totalPanels,
        totalPowerW: totalPanels * powerW,
        requiredAreaM2: totalPanels * areaM2,
        roofAreaM2: roofArea,
        orientation: layout.orientation || "auto",
        Ns: bestNs,
        Np: bestNp,
        design,
        engineDesign: design,
        engineEvaluation: evaluation,
        dcAcRatio:
          selectedInverterPowerW > 0
            ? (totalPanels * powerW) / selectedInverterPowerW
            : 0,
        layout: {
          ...layout,
          totalMaxPanels,
          installablePanels: evaluation.installableCount,
          deficitPanels: evaluation.deficitCount
        }
      };
    },

    validate(calc) {
      const errors = [];
      const warnings = [];

      if (!calc || !calc.panel || !calc.known) {
        errors.push(this.msg("invalidPanelData", DEFAULT_CONFIG.messages.invalidPanelData));
        return { errors, warnings };
      }

      const zones = STEP4.modules.zones?.getEnabled?.() || [];
      const hasArea = zones.some(zone => s4Num(zone.lengthM) > 0 && s4Num(zone.widthM) > 0);

      if (!hasArea) {
        warnings.push(this.msg("noInstallArea", DEFAULT_CONFIG.messages.noInstallArea));
      }

      if (calc.layout?.known && calc.layout.totalMaxPanels > 0 && calc.totalPanels > calc.layout.totalMaxPanels) {
        errors.push(`${this.msg("partialFit", DEFAULT_CONFIG.messages.partialFit)} (${calc.layout.totalMaxPanels} / ${calc.totalPanels})`);
      }

      if (calc.roofAreaM2 > 0 && calc.requiredAreaM2 > calc.roofAreaM2) {
        warnings.push(`${this.msg("panelAreaTooHigh", DEFAULT_CONFIG.messages.panelAreaTooHigh)} (${calc.requiredAreaM2.toFixed(2)} / ${calc.roofAreaM2.toFixed(2)} m²)`);
      }

      if (calc.totalPanels <= 0) {
        errors.push(this.msg("invalidPanelData", DEFAULT_CONFIG.messages.invalidPanelData));
      }

      return { errors, warnings };
    },

    score(panel) {
      if (!panel) return Number.MAX_SAFE_INTEGER;

      window.step4RefreshContextKey?.();

      const key = this.cacheKey(panel);
      if (STEP4.perf.panelCache.has(key)) {
        return STEP4.perf.panelCache.get(key);
      }

      const calc = this.calculate(null, panel);
      const validation = this.validate(calc);

      let score = 0;
      score += validation.errors.length * s4Num(STEP4.rules.panel?.edgePenalty, DEFAULT_CONFIG.rules.edgePenalty);
      score += validation.warnings.length * s4Num(STEP4.rules.panel?.warningPenalty, DEFAULT_CONFIG.rules.warningPenalty);
      score += calc.totalPanels * s4Num(STEP4.rules.panel?.countPenalty, DEFAULT_CONFIG.rules.countPenalty);
      score += calc.requiredAreaM2 * s4Num(STEP4.rules.panel?.areaPenalty, DEFAULT_CONFIG.rules.areaPenalty);
      score += Math.abs(calc.totalPowerW - calc.requiredPowerW) / 10;

      if (calc.orientation === "Landscape") {
        score += s4Num(STEP4.rules.panel?.orientationPenalty, DEFAULT_CONFIG.rules.orientationPenalty) / 2;
      }

      STEP4.perf.panelCache.set(key, score);
      return score;
    },

    suggestions(limit = 3) {
      const items = (STEP4.db.panels || [])
        .filter(panel => this.powerW(panel) > 0 && this.areaM2(panel) > 0)
        .map(panel => ({
          panel,
          calc: this.calculate(null, panel),
          score: this.score(panel)
        }))
        .filter(item => item.calc?.known)
        .map(item => ({
          ...item,
          validation: this.validate(item.calc)
        }))
        .sort((a, b) => a.score - b.score);

      if (!items.length) return [];

      const leastCount = [...items].sort((a, b) => a.calc.totalPanels - b.calc.totalPanels)[0];
      const balanced = items[0];
      const compatible = [...items].sort((a, b) => {
        const errorDiff = a.validation.errors.length - b.validation.errors.length;
        if (errorDiff !== 0) return errorDiff;
        const warningDiff = a.validation.warnings.length - b.validation.warnings.length;
        if (warningDiff !== 0) return warningDiff;
        return a.score - b.score;
      })[0];

      return s4UniqueBy(
        [leastCount, balanced, compatible, ...items],
        item => this.identity(item.panel),
        limit
      );
    },

    bestSuggestion() {
      return this.suggestions(1)[0]?.panel || null;
    },

    renderSuggestions() {
      const body = document.getElementById("smartPanelBody");
      if (!body) return;

      const labels = this.suggestionLabels || DEFAULT_CONFIG.suggestionLabels;
      const items = this.suggestions(3);

      body.innerHTML = "";

      if (!items.length) {
        const tr = document.createElement("tr");
        tr.innerHTML = `<td colspan="11" class="smart-empty-cell">پیشنهادی برای نمایش وجود ندارد.</td>`;
        body.appendChild(tr);
        return;
      }

      items.forEach((item, index) => {
        const { panel, calc, validation } = item;

        const statusClass = validation.errors.length
          ? "is-bad"
          : validation.warnings.length
            ? "is-warn"
            : "is-good";

        const statusText = validation.errors.length
          ? this.msg("rowBad", DEFAULT_CONFIG.messages.rowBad)
          : validation.warnings.length
            ? this.msg("rowWarn", DEFAULT_CONFIG.messages.rowWarn)
            : this.msg("rowGood", DEFAULT_CONFIG.messages.rowGood);

        const noteText =
          validation.errors[0] ||
          validation.warnings[0] ||
          labels[index] ||
          this.msg("fallbackNote", DEFAULT_CONFIG.messages.fallbackNote);

        const tr = document.createElement("tr");
        tr.className = `smart-row ${statusClass}`;
        tr.innerHTML = `
          <td><span class="smart-badge ${statusClass}">${statusText}</span></td>
          <td>${labels[index] || "--"}</td>
          <td>${this.structure(panel) || "--"}</td>
          <td>${this.technology(panel) || "--"}</td>
          <td>${[this.brand(panel), this.series(panel), this.model(panel)].filter(Boolean).join(" / ") || "--"}</td>
          <td>${this.powerW(panel) || "--"}</td>
          <td>${calc?.Ns ?? "--"}</td>
          <td>${calc?.Np ?? "--"}</td>
          <td>${calc?.totalPanels ?? "--"}</td>
          <td>${calc?.orientation === "Landscape" ? "افقی" : calc?.orientation === "Portrait" ? "عمودی" : "خودکار"}</td>
          <td class="smart-note-cell">${noteText}</td>
        `;

        tr.addEventListener("click", () => {
          const row = this.firstRow();
          if (!row) return;
          this.markManual(row, true);
          this.apply(row, panel);
        });

        body.appendChild(tr);
      });
    },

    renderValidation(row, calc) {
      const result = calc ? this.validate(calc) : { errors: [], warnings: [] };

      STEP4.state.status.panel = s4StatusFrom(result.errors, result.warnings);
      STEP4.state.status.layout = calc?.layout?.known
        ? s4StatusFrom(
            calc.totalPanels > s4Num(calc.layout?.totalMaxPanels) && s4Num(calc.layout?.totalMaxPanels) > 0 ? ["fit"] : [],
            []
          )
        : (result.warnings.length ? "warn" : "idle");

      s4SetText(this.field(row, "panel_status"), s4StatusLabel(STEP4.state.status.panel));

      if (typeof window.step4RenderMessage === "function") {
        window.step4RenderMessage(
          "panelValidationBox",
          "#panel-section .scrollX",
          this.msg("validationTitle", DEFAULT_CONFIG.messages.validationTitle),
          result
        );
      }

      window.step4RenderStatusBar?.();
    },

    applyRowData(row, calc) {
      if (!row || !calc) return;

      s4SetValue(this.input(row, "panel_count"), calc.totalPanels);
      s4SetValue(this.input(row, "panel_Ns"), calc.Ns);
      s4SetValue(this.input(row, "panel_Np"), calc.Np);

      row.dataset.panelTotalPowerW = String(calc.totalPowerW || 0);
      row.dataset.panelRequiredAreaM2 = String(calc.requiredAreaM2 || 0);
      row.dataset.dcAcRatio = String(calc.dcAcRatio || 0);
      row.dataset.layoutKnown = calc.layout?.known ? "1" : "0";
      row.dataset.totalPanels = String(calc.totalPanels || 0);
      row.dataset.panelOrientation = String(calc.orientation || "auto");
      row.dataset.panelLayoutJson = JSON.stringify(calc.layout || {});
      row.dataset.systemType = String(calc.engineDesign?.project?.systemType || "");
      row.dataset.designPsh = String(calc.engineDesign?.project?.psh || 0);
      row.dataset.designArrayEnergyWh = String(calc.engineDesign?.energy?.sourceEquivalentWh || 0);
      row.dataset.designBatteryChargeWh = String(calc.engineDesign?.energy?.batteryLossWh || 0);
    },

    apply(row, panel) {
      if (!row || !panel) return;

      STEP4.perf.silent = true;
      try {
        s4SetValue(this.input(row, "Panelbrand"), this.brand(panel));
        s4SetValue(this.input(row, "panel_series"), this.series(panel));
        s4SetValue(this.input(row, "panel_model"), this.model(panel));
        s4SetValue(this.input(row, "panel_power"), this.powerW(panel));
        s4SetValue(this.input(row, "panel_technology"), this.technology(panel));
        s4SetValue(this.input(row, "panel_structure"), this.structure(panel));

        this.populateDependentCombos(row);
        this.fillDetails(row, panel);

        const calc = this.calculate(row, panel);
        this.applyRowData(row, calc);
        this.renderValidation(row, calc);
        this.saveRows();
      } finally {
        STEP4.perf.silent = false;
      }

      STEP4.perf.lastApplied.panel = this.identity(panel);
      this.notifyPreview(true);
    },

    recalcRow(row) {
      const panel = this.find(row);

      if (!panel) {
        this.clearDetails(row);
        this.renderValidation(row, null);
        this.saveRows();
        this.notifyPreview(true);
        return;
      }

      this.fillDetails(row, panel);
      const calc = this.calculate(row, panel);
      this.applyRowData(row, calc);
      this.renderValidation(row, calc);
      this.saveRows();
      this.notifyPreview(true);
    },

    refreshSuggestion() {
      if ((window.step4Mode?.("panel") || "auto") !== "auto") return;
      if (window.step4Locked?.("panel")) return;
      if (this.isPicking) return;

      const row = this.firstRow();
      if (!row) return;
      if (row.dataset.panelManual === "1" || this.manualOverride) return;

      const panel = this.bestSuggestion();
      if (panel) this.apply(row, panel);
    },

    restoreRow(row, data) {
      if (!data) return false;

      if (data.manual) {
        row.dataset.panelManual = "1";
        this.manualOverride = true;
      }

      const panel = STEP4.db.panels.find(item =>
        (!data.brand || this.brand(item) === data.brand) &&
        (!data.series || this.series(item) === data.series) &&
        (!data.model || this.model(item) === data.model) &&
        (!data.power || String(this.powerW(item)) === String(data.power)) &&
        (!data.technology || this.technology(item) === data.technology) &&
        (!data.structure || this.structure(item) === data.structure)
      );

      if (!panel) {
        s4SetValue(this.input(row, "panel_count"), data.count || "0");
        s4SetValue(this.input(row, "panel_Ns"), data.Ns || "0");
        s4SetValue(this.input(row, "panel_Np"), data.Np || "0");
        s4SetValue(this.input(row, "Panelbrand"), data.brand || "");
        s4SetValue(this.input(row, "panel_series"), data.series || "");
        s4SetValue(this.input(row, "panel_model"), data.model || "");
        s4SetValue(this.input(row, "panel_power"), data.power || "");
        s4SetValue(this.input(row, "panel_technology"), data.technology || "");
        s4SetValue(this.input(row, "panel_structure"), data.structure || "");
        this.populateDependentCombos(row);
        this.autofillTrailingFields(row);
        this.notifyPreview(false);
        return false;
      }

      this.apply(row, panel);
      return true;
    },

    addRow(data = null) {
      const tbody = this.tbody();
      if (!tbody || !STEP4.templates.panel) return;

      const row = STEP4.templates.panel.cloneNode(true);
      this.resetRow(row);

      tbody.appendChild(row);
      this.setupRow(row);
      this.populateInitialRowCombos(row);

      if (data) {
        this.restoreRow(row, data);
      } else if (tbody.children.length === 1 && !this.manualOverride) {
        this.refreshSuggestion();
      }

      this.saveRows();
      this.notifyPreview(true);
    },

    setupRow(row) {
      if (!row || row.dataset.panelBound === "1") return;
      row.dataset.panelBound = "1";

      this.comboFields.forEach(name => this.setupCombo(row, name));

      row.querySelector(".btnAddRow")?.addEventListener("click", () => {
        this.addRow();
      });

      row.querySelector(".btnDeleteRow")?.addEventListener("click", () => {
        if (this.rows().length <= 1) return;
        row.remove();
        this.saveRows();
        window.step4DebouncedSync?.("panel-delete");
        this.notifyPreview(true);
      });

      this.input(row, "Panelbrand")?.addEventListener("change", () => {
        this.handleCascadeChange(row, [
          "panel_series",
          "panel_model",
          "panel_power",
          "panel_technology",
          "panel_structure"
        ]);
      });

      this.input(row, "panel_series")?.addEventListener("change", () => {
        this.handleCascadeChange(row, [
          "panel_model",
          "panel_power",
          "panel_technology",
          "panel_structure"
        ]);
      });

      this.input(row, "panel_model")?.addEventListener("change", () => {
        this.handleCascadeChange(row, [
          "panel_power",
          "panel_technology",
          "panel_structure"
        ]);
      });

      this.input(row, "panel_power")?.addEventListener("change", () => {
        this.handleCascadeChange(row, [
          "panel_technology",
          "panel_structure"
        ]);
      });

      this.input(row, "panel_technology")?.addEventListener("change", () => {
        this.handleCascadeChange(row, [
          "panel_structure"
        ]);
      });

      this.input(row, "panel_structure")?.addEventListener("change", () => {
        this.markManual(row, true);

        const panel = this.find(row);
        if (panel) {
          this.apply(row, panel);
          return;
        }

        this.clearDetails(row);
        this.saveRows();
        this.notifyPreview(true);
      });

      row.addEventListener("panel-clear", event => {
        const field = event.detail?.field || "";

        if (field === "Panelbrand") {
          this.handleCascadeChange(row, [
            "Panelbrand",
            "panel_series",
            "panel_model",
            "panel_power",
            "panel_technology",
            "panel_structure"
          ], { skipAutofill: true });
          return;
        }

        if (field === "panel_series") {
          this.handleCascadeChange(row, [
            "panel_series",
            "panel_model",
            "panel_power",
            "panel_technology",
            "panel_structure"
          ], { skipAutofill: true });
          return;
        }

        if (field === "panel_model") {
          this.handleCascadeChange(row, [
            "panel_model",
            "panel_power",
            "panel_technology",
            "panel_structure"
          ], { skipAutofill: true });
          return;
        }

        if (field === "panel_power") {
          this.handleCascadeChange(row, [
            "panel_power",
            "panel_technology",
            "panel_structure"
          ], { skipAutofill: true });
          return;
        }

        if (field === "panel_technology") {
          this.handleCascadeChange(row, [
            "panel_technology",
            "panel_structure"
          ], { skipAutofill: true });
          return;
        }

        if (field === "panel_structure") {
          this.handleCascadeChange(row, [
            "panel_structure"
          ], { skipAutofill: true });
        }
      });

      ["panel_count", "panel_Ns", "panel_Np"].forEach(name => {
        this.input(row, name)?.addEventListener("input", () => {
          this.markManual(row, true);
          this.saveRows();

          if ((window.step4Mode?.("panel") || "auto") === "manual") {
            window.step4DebouncedSync?.(`panel-${name}`);
          }

          this.notifyPreview(false);
        });
      });
    },

    bindForeignSync() {
      if (this._foreignSyncBound) return;
      this._foreignSyncBound = true;

      const syncNow = () => {
        if (STEP4.perf.silent || this.isPicking) return;
        this.sync();
      };

      const inverterTable = document.getElementById("invertersTable");
      if (inverterTable) {
        inverterTable.addEventListener("input", syncNow);
        inverterTable.addEventListener("change", syncNow);
      }

      const zonesBody = document.getElementById("installZonesBody");
      if (zonesBody) {
        zonesBody.addEventListener("input", syncNow);
        zonesBody.addEventListener("change", syncNow);
      }
    },

    bindGlobalComboClose() {
      if (this._globalComboCloseBound) return;
      this._globalComboCloseBound = true;

      document.addEventListener("mousedown", event => {
        const target = event.target;

        if (
          target?.closest?.(`${this.tableSelector} .combo`) ||
          target?.closest?.(`.${this.portalClass}`) ||
          target?.closest?.(".comboItem")
        ) {
          return;
        }

        this.closeCombos();
      });

      const reposition = () => {
        const openCombo = s4Qs(`${this.tableSelector} .combo.open`);
        const portal = STEP4.portals?.panel;
        if (openCombo && portal && portal.style.display !== "none") {
          this.positionPortal(openCombo, portal);
          return;
        }
        this.closeCombos();
      };

      window.addEventListener("resize", reposition);
      window.addEventListener("scroll", reposition, true);
    },

    async init() {
      const cfg = await loadPanelConfig();

      this.tableSelector = cfg.tableSelector || DEFAULT_CONFIG.tableSelector;
      this.storeKey = cfg.storeKey || DEFAULT_CONFIG.storeKey;
      this.dbUrl = cfg.dbUrl || DEFAULT_CONFIG.dbUrl;
      this.portalClass = cfg.portalClass || DEFAULT_CONFIG.portalClass;
      this.comboMinWidth = cfg.comboMinWidth || DEFAULT_CONFIG.comboMinWidth;
      this.comboFields = Array.isArray(cfg.comboFields) && cfg.comboFields.length ? cfg.comboFields : [...DEFAULT_CONFIG.comboFields];
      this.panelFields = cfg.panelFields || { ...DEFAULT_CONFIG.panelFields };
      this.messages = cfg.messages || { ...DEFAULT_CONFIG.messages };
      this.suggestionLabels = Array.isArray(cfg.suggestionLabels) && cfg.suggestionLabels.length ? cfg.suggestionLabels : [...DEFAULT_CONFIG.suggestionLabels];

      STEP4.rules.panel = {
        ...STEP4.rules.panel,
        ...(cfg.rules || {})
      };

      await this.loadDb();

      const tbody = this.tbody();
      if (!tbody) return;

      const firstRow = s4Qs("tr", tbody);
      if (!firstRow) return;

      STEP4.templates.panel = firstRow.cloneNode(true);
      tbody.innerHTML = "";

      const savedRows = this.loadRows();
      if (savedRows.length) {
        savedRows.forEach(data => {
          const row = STEP4.templates.panel.cloneNode(true);
          this.resetRow(row);
          tbody.appendChild(row);
          this.setupRow(row);
          this.populateInitialRowCombos(row);
          this.restoreRow(row, data);
        });
      } else {
        this.addRow();
      }

      this.bindGlobalComboClose();
      this.bindForeignSync();
      this.renderSuggestions();
      this.saveRows();
      this.notifyPreview(true);
    },

    sync() {
      const row = this.firstRow();
      if (!row || this.isPicking) return;

      if ((window.step4Mode?.("panel") || "auto") === "auto" && !window.step4Locked?.("panel")) {
        if (row.dataset.panelManual !== "1" && !this.manualOverride) {
          const best = this.bestSuggestion();
          if (best) {
            this.apply(row, best);
          } else {
            this.recalcRow(row);
          }
        } else {
          this.recalcRow(row);
        }
      } else {
        this.recalcRow(row);
      }

      this.renderSuggestions();
      this.saveRows();
      this.notifyPreview(true);
    }
  };

  STEP4.modules.panel = PanelModule;

  Object.defineProperty(window, "PANEL_FIELDS", {
    configurable: true,
    get() {
      return PanelModule.panelFields;
    }
  });

  window.panelInput = PanelModule.input.bind(PanelModule);
  window.panelField = PanelModule.field.bind(PanelModule);
  window.panelList = PanelModule.list.bind(PanelModule);
  window.panelVal = PanelModule.val.bind(PanelModule);
  window.panelBrand = PanelModule.brand.bind(PanelModule);
  window.panelSeries = PanelModule.series.bind(PanelModule);
  window.panelModel = PanelModule.model.bind(PanelModule);
  window.panelPowerW = PanelModule.powerW.bind(PanelModule);
  window.panelTechnology = PanelModule.technology.bind(PanelModule);
  window.panelStructure = PanelModule.structure.bind(PanelModule);
  window.panelFind = PanelModule.find.bind(PanelModule);
  window.panelApply = PanelModule.apply.bind(PanelModule);
  window.panelSaveRows = PanelModule.saveRows.bind(PanelModule);
  window.panelLoadRows = PanelModule.loadRows.bind(PanelModule);
  window.panelAddRow = PanelModule.addRow.bind(PanelModule);
  window.panelInit = PanelModule.init.bind(PanelModule);
  window.panelCalculate = PanelModule.calculate.bind(PanelModule);
  window.panelSuggestions = PanelModule.suggestions.bind(PanelModule);
  window.panelRenderSuggestions = PanelModule.renderSuggestions.bind(PanelModule);
  window.panelRenderValidation = PanelModule.renderValidation.bind(PanelModule);
  window.panelSync = PanelModule.sync.bind(PanelModule);
  window.panelRequiredPvPowerW = PanelModule.requiredPvPowerW.bind(PanelModule);
})();