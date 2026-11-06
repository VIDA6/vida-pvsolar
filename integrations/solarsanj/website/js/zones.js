/* =========================================================
file: js/zones.js
========================================================= */
(function () {
  "use strict";

  if (window.STEP4?.modules?.zones?._zonesPatched === true) {
    return;
  }

  window.STEP4 = window.STEP4 || {};
  STEP4.modules = STEP4.modules || {};
  STEP4.state = STEP4.state || {};
  STEP4.rules = STEP4.rules || {};
  STEP4.perf = STEP4.perf || {};
  STEP4.db = STEP4.db || {};

  STEP4.state.zones = STEP4.state.zones || {};
  STEP4.state.zones.drafts = STEP4.state.zones.drafts || {};

  STEP4.rules.layout = {
    defaultEdgeMarginM: 0.25,
    defaultRowSpacingM: 0.05,
    defaultWalkwayM: 0,
    defaultPanelTiltDeg: 30,
    ...(STEP4.rules.layout || {})
  };

  const NUMERIC_FIELDS = {
    lengthM: {
      step: 0.1,
      min: 0,
      max: Infinity,
      inputmode: "decimal",
      placeholder: "0",
      unit: "m",
      label: "طول"
    },
    widthM: {
      step: 0.1,
      min: 0,
      max: Infinity,
      inputmode: "decimal",
      placeholder: "0",
      unit: "m",
      label: "عرض"
    },
    edgeMarginM: {
      step: 0.05,
      min: 0,
      max: Infinity,
      inputmode: "decimal",
      placeholder: "0.25",
      unit: "m",
      label: "حاشیه لبه"
    },
    rowSpacingM: {
      step: 0.05,
      min: 0,
      max: Infinity,
      inputmode: "decimal",
      placeholder: "0.05",
      unit: "m",
      label: "فاصله ردیف"
    },
    walkwayM: {
      step: 0.05,
      min: 0,
      max: Infinity,
      inputmode: "decimal",
      placeholder: "0",
      unit: "m",
      label: "راهرو سرویس"
    },
    panelTiltDeg: {
      step: 1,
      min: 0,
      max: 90,
      inputmode: "numeric",
      placeholder: "30",
      unit: "°",
      label: "زاویه پنل"
    }
  };

  function safeText(value, fallback = "") {
    if (value === undefined || value === null) return fallback;
    const text = String(value).trim();
    return text || fallback;
  }

  function s4n(value, fallback = 0) {
    return typeof window.s4Num === "function"
      ? window.s4Num(value, fallback)
      : (Number(value) || Number(fallback) || 0);
  }

  function qsa(selector, root = document) {
    return typeof window.s4Qsa === "function"
      ? window.s4Qsa(selector, root)
      : [...(root?.querySelectorAll?.(selector) || [])];
  }

  function zMsg(key, fallback) {
    return (
      STEP4.db?.coreConfig?.messages?.[key] ||
      STEP4.db?.zonesConfig?.messages?.[key] ||
      fallback
    );
  }

  function layoutRule(key, fallback) {
    return s4n(STEP4.rules?.layout?.[key], fallback);
  }

  function hasTypedValue(value) {
    return value !== undefined && value !== null && String(value).trim() !== "";
  }

  function clamp(value, min, max) {
    return Math.min(max, Math.max(min, value));
  }

  function decimalPlaces(step) {
    const text = String(step ?? "");
    return text.includes(".") ? text.split(".")[1].length : 0;
  }

  function formatStepValue(value, step = 1) {
    const safeValue = Number(value);
    if (!Number.isFinite(safeValue)) return "0";
    const places = Math.min(decimalPlaces(step), 6);
    const fixed = safeValue.toFixed(places);
    return fixed.replace(/\.?0+$/, "");
  }

  function normalizeDecimalText(value) {
    let text = String(value ?? "");
    text = text.replace(/,/g, ".");
    text = text.replace(/[^\d.]/g, "");

    const firstDot = text.indexOf(".");
    if (firstDot !== -1) {
      text = text.slice(0, firstDot + 1) + text.slice(firstDot + 1).replace(/\./g, "");
    }

    return text;
  }

  function parseDecimalInput(value, fallback = 0) {
    const normalized = normalizeDecimalText(value);
    if (!normalized || normalized === ".") return Math.max(0, fallback);
    const parsed = Number(normalized);
    return Number.isFinite(parsed) ? Math.max(0, parsed) : Math.max(0, fallback);
  }

  function toInputText(value, fallback = "") {
    if (value === undefined || value === null || value === "") return fallback;
    return String(value);
  }

  function zoneTiltValue(zone, fallback = 30) {
    const raw =
      zone?.panelTiltDeg ??
      zone?.paneld ??
      zone?.panelD ??
      zone?.tiltDeg ??
      zone?.tilt;

    return clamp(s4n(raw, fallback), 0, 90);
  }

  function injectZonesStyles() {
    if (document.getElementById("zones-inline-style")) return;

    const style = document.createElement("style");
    style.id = "zones-inline-style";
    style.textContent = `
      .install-zone-grid{
        display:grid;
        grid-template-columns:repeat(3,minmax(0,1fr));
        gap:16px;
        align-items:end;
      }

      .zone-field{
        min-width:0;
      }

      .zone-field--name{
        grid-column:1 / -1;
      }

      .zone-field label{
        display:block;
        font-size:.9rem;
        font-weight:900;
        color:#045b5b;
        margin:0 0 .45rem 0;
      }

      .zone-text-input{
        width:100%;
        height:58px;
        border:1px solid rgba(0,0,0,.08);
        background:rgba(255,255,255,.86);
        border-radius:20px;
        padding:0 18px;
        font-family:'Tanha',Tahoma,Arial,sans-serif;
        font-size:1rem;
        font-weight:700;
        color:#0b6666;
        outline:none;
        direction:rtl;
        text-align:right;
        box-shadow:
          0 10px 18px rgba(0,0,0,.07),
          inset 0 2px 0 rgba(255,255,255,.9),
          inset 0 -2px 0 rgba(0,0,0,.03);
        transition:border-color .18s ease, box-shadow .18s ease, background-color .18s ease;
      }

      .zone-text-input::placeholder,
      .zone-number-input::placeholder{
        color:rgba(80,120,120,.42);
      }

      .zone-text-input:hover,
      .zone-number-shell:hover{
        border-color:rgba(0,153,153,.25);
      }

      .zone-text-input:focus,
      .zone-number-shell:focus-within{
        border-color:rgba(0,153,153,.48);
        box-shadow:
          0 0 0 4px rgba(0,153,153,.10),
          0 10px 18px rgba(0,0,0,.08),
          inset 0 2px 0 rgba(255,255,255,.92),
          inset 0 -2px 0 rgba(0,0,0,.03);
        background:#fff;
      }

      .zone-stepper-wrap{
        position:relative;
        width:100%;
      }

      .zone-number-shell{
        position:relative;
        width:100%;
        height:58px;
        border:1px solid rgba(0,0,0,.08);
        background:rgba(255,255,255,.86);
        border-radius:20px;
        box-shadow:
          0 10px 18px rgba(0,0,0,.07),
          inset 0 2px 0 rgba(255,255,255,.9),
          inset 0 -2px 0 rgba(0,0,0,.03);
        transition:border-color .18s ease, box-shadow .18s ease, background-color .18s ease;
      }

      .zone-number-input{
        position:absolute;
        inset:0;
        width:100%;
        height:100%;
        border:0;
        background:transparent;
        outline:none;
        direction:ltr;
        text-align:center;
        padding:0 64px 0 118px;
        font-family:'Tanha',Tahoma,Arial,sans-serif;
        font-size:1rem;
        font-weight:800;
        color:#0b6666;
      }

      .zone-unit{
        position:absolute;
        left:52px;
        top:50%;
        transform:translateY(-50%);
        min-width:40px;
        text-align:center;
        font-size:.85rem;
        font-weight:900;
        color:#667;
        background:#eef2f3;
        border:1px solid #dbe3e5;
        border-radius:14px;
        padding:8px 10px;
        line-height:1;
        pointer-events:none;
        z-index:2;
      }

      .zone-step-btn{
        position:absolute;
        top:50%;
        transform:translateY(-50%);
        width:42px;
        height:42px;
        border-radius:14px;
        border:1px solid rgba(0,153,153,.18);
        background:linear-gradient(180deg,rgba(255,255,255,.98),rgba(241,248,248,.96));
        box-shadow:
          0 8px 16px rgba(0,0,0,.08),
          inset 0 1px 0 rgba(255,255,255,.95);
        font-family:'Tanha',Tahoma,Arial,sans-serif;
        font-size:1.35rem;
        font-weight:900;
        line-height:1;
        cursor:pointer;
        display:flex;
        align-items:center;
        justify-content:center;
        z-index:3;
        user-select:none;
      }

      .zone-step-btn:hover{
        border-color:rgba(0,153,153,.34);
        box-shadow:
          0 10px 20px rgba(0,0,0,.10),
          0 4px 10px rgba(0,153,153,.08),
          inset 0 1px 0 rgba(255,255,255,.98);
      }

      .zone-step-btn:active{
        transform:translateY(-50%) scale(.97);
      }

      .zone-step-btn--minus{
        left:8px;
        color:#b45309;
      }

      .zone-step-btn--plus{
        right:8px;
        color:#047857;
      }

      @media (max-width:900px){
        .install-zone-grid{
          grid-template-columns:repeat(2,minmax(0,1fr));
        }

        .zone-field--name{
          grid-column:1 / -1;
        }
      }

      @media (max-width:640px){
        .install-zone-grid{
          grid-template-columns:1fr;
        }

        .zone-field--name{
          grid-column:auto;
        }

        .zone-text-input,
        .zone-number-shell{
          height:54px;
        }

        .zone-number-input{
          padding:0 56px 0 106px;
        }

        .zone-unit{
          left:48px;
          min-width:36px;
          padding:7px 9px;
        }

        .zone-step-btn{
          width:38px;
          height:38px;
          border-radius:12px;
          font-size:1.15rem;
        }
      }
    `;
    document.head.appendChild(style);
  }

  const ZonesModule = {
    key: "zones",
    storeKey: "install_zones",
    draftsStoreKey: "install_zones_drafts",
    bodyId: "installZonesBody",
    addButtonId: "addInstallZoneBtn",
    _zonesPatched: true,

    body() {
      return document.getElementById(this.bodyId);
    },

    addButton() {
      return document.getElementById(this.addButtonId);
    },

    draftKey(zoneId, field) {
      return `${zoneId}::${field}`;
    },

    saveDrafts() {
      if (typeof window.s4Save === "function") {
        window.s4Save(this.draftsStoreKey, STEP4.state.zones.drafts || {});
        return;
      }

      try {
        sessionStorage.setItem(this.draftsStoreKey, JSON.stringify(STEP4.state.zones.drafts || {}));
      } catch (_) {}
    },

    loadDrafts() {
      let drafts = {};

      if (typeof window.s4LoadObject === "function") {
        drafts = window.s4LoadObject(this.draftsStoreKey, {});
      } else {
        try {
          drafts = JSON.parse(sessionStorage.getItem(this.draftsStoreKey) || "{}") || {};
        } catch (_) {
          drafts = {};
        }
      }

      STEP4.state.zones.drafts = drafts && typeof drafts === "object" ? drafts : {};
      return STEP4.state.zones.drafts;
    },

    getDraft(zoneId, field) {
      return STEP4.state.zones.drafts[this.draftKey(zoneId, field)];
    },

    setDraft(zoneId, field, value) {
      STEP4.state.zones.drafts[this.draftKey(zoneId, field)] = String(value ?? "");
      this.saveDrafts();
    },

    clearDraft(zoneId, field) {
      delete STEP4.state.zones.drafts[this.draftKey(zoneId, field)];
      this.saveDrafts();
    },

    clearZoneDrafts(zoneId) {
      const drafts = STEP4.state.zones.drafts || {};
      Object.keys(drafts).forEach(key => {
        if (key.startsWith(`${zoneId}::`)) {
          delete drafts[key];
        }
      });
      this.saveDrafts();
    },

    getRoofValue(id, fallback = 0) {
      const saved =
        typeof window.step4LoadRoofInputs === "function"
          ? window.step4LoadRoofInputs()
          : {};

      const domValue = document.getElementById(id)?.value;
      const savedValue = saved?.[id];

      const raw = hasTypedValue(domValue)
        ? domValue
        : hasTypedValue(savedValue)
          ? savedValue
          : fallback;

      return parseDecimalInput(raw, fallback);
    },

    roofInputs() {
      const lengthM = this.getRoofValue("roof_length_m", 0);
      const widthM = this.getRoofValue("roof_width_m", 0);
      const edgeMarginM = this.getRoofValue(
        "install_edge_margin_m",
        layoutRule("defaultEdgeMarginM", 0.25)
      );
      const walkwayM = this.getRoofValue(
        "install_service_walkway_m",
        layoutRule("defaultWalkwayM", 0)
      );
      const rowSpacingM = this.getRoofValue(
        "install_row_spacing_m",
        layoutRule("defaultRowSpacingM", 0.05)
      );

      return {
        installType: this.installType(),
        lengthM,
        widthM,
        edgeMarginM,
        rowSpacingM,
        walkwayM,
        areaM2: lengthM > 0 && widthM > 0 ? lengthM * widthM : 0
      };
    },

    installType() {
      const raw =
        (typeof window.step1 !== "undefined"
          ? (
              window.step1?.install_place ||
              window.step1?.installation_place ||
              window.step1?.mounting_place ||
              window.step1?.site_type ||
              window.step1?.location_type ||
              window.step1?.place_type ||
              window.step1?.install_location
            )
          : "") ||
        document.getElementById("install_location")?.textContent ||
        "";

      const value = String(raw).toLowerCase();
      return value.includes("زمین") || value.includes("ground") || value.includes("land")
        ? "ground"
        : "roof";
    },

    makeId() {
      return `zone_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
    },

    normalizeName(value, index = 0) {
      const name = safeText(value, "");
      if (name) return name;

      if (index === 0) {
        return this.installType() === "ground"
          ? zMsg("primaryZoneTitleGround", "زمین اصلی")
          : zMsg("primaryZoneTitleRoof", "ناحیه اصلی");
      }

      return `${zMsg("extraZoneName", "ناحیه")} ${index + 1}`;
    },

    defaults(index = 0) {
      const roof = this.roofInputs();
      const tilt = layoutRule("defaultPanelTiltDeg", 30);

      return {
        id: index === 0 ? "zone_main" : this.makeId(),
        name: this.normalizeName("", index),
        lengthM: index === 0 ? roof.lengthM : 0,
        widthM: index === 0 ? roof.widthM : 0,
        edgeMarginM: roof.edgeMarginM,
        rowSpacingM: roof.rowSpacingM,
        walkwayM: roof.walkwayM,
        panelTiltDeg: tilt,
        paneld: tilt,
        enabled: true,
        autoPrimary: index === 0
      };
    },

    normalize(zone, index = 0) {
      const fallback = this.defaults(index);
      const tilt = zoneTiltValue(zone, fallback.panelTiltDeg);

      return {
        id: index === 0 ? "zone_main" : safeText(zone?.id, fallback.id),
        name: this.normalizeName(zone?.name, index),
        lengthM: Math.max(0, s4n(zone?.lengthM, fallback.lengthM)),
        widthM: Math.max(0, s4n(zone?.widthM, fallback.widthM)),
        edgeMarginM: Math.max(0, s4n(zone?.edgeMarginM, fallback.edgeMarginM)),
        rowSpacingM: Math.max(0, s4n(zone?.rowSpacingM, fallback.rowSpacingM)),
        walkwayM: Math.max(0, s4n(zone?.walkwayM, fallback.walkwayM)),
        panelTiltDeg: tilt,
        paneld: tilt,
        enabled: index === 0 ? true : zone?.enabled !== false,
        autoPrimary: index === 0
      };
    },

    save(zones) {
      const normalized = (Array.isArray(zones) ? zones : []).map((zone, index) =>
        this.normalize(zone, index)
      );

      if (typeof window.s4Save === "function") {
        window.s4Save(this.storeKey, normalized);
      } else {
        try {
          sessionStorage.setItem(this.storeKey, JSON.stringify(normalized));
        } catch (_) {}
      }
    },

    load() {
      let saved = [];

      if (typeof window.s4LoadArray === "function") {
        saved = window.s4LoadArray(this.storeKey);
      } else {
        try {
          saved = JSON.parse(sessionStorage.getItem(this.storeKey) || "[]") || [];
        } catch (_) {
          saved = [];
        }
      }

      const zones = saved.length ? saved : [this.defaults(0)];
      return zones.map((zone, index) => this.normalize(zone, index));
    },

    getAll() {
      return this.load();
    },

    getEnabled() {
      return this.load().filter(zone => zone.enabled !== false);
    },

    getPrimary() {
      return this.load()[0] || this.defaults(0);
    },

syncPrimaryZoneFromRoof(options = {}) {
  const force = options.force === true;
  const roof = this.roofInputs();
  const zones = this.load();
  const currentPrimary = zones[0] || this.defaults(0);
  const tilt = zoneTiltValue(currentPrimary, layoutRule("defaultPanelTiltDeg", 30));

  const keepPrimaryLength =
    hasTypedValue(currentPrimary?.lengthM) && Number(currentPrimary.lengthM) > 0;

  const keepPrimaryWidth =
    hasTypedValue(currentPrimary?.widthM) && Number(currentPrimary.widthM) > 0;

  const nextPrimary = {
    ...this.normalize(currentPrimary, 0),
    id: "zone_main",
    name: this.normalizeName(currentPrimary?.name, 0),
    lengthM: force ? roof.lengthM : (keepPrimaryLength ? Number(currentPrimary.lengthM) : roof.lengthM),
    widthM: force ? roof.widthM : (keepPrimaryWidth ? Number(currentPrimary.widthM) : roof.widthM),
    edgeMarginM: hasTypedValue(currentPrimary?.edgeMarginM) ? Number(currentPrimary.edgeMarginM) : roof.edgeMarginM,
    rowSpacingM: hasTypedValue(currentPrimary?.rowSpacingM) ? Number(currentPrimary.rowSpacingM) : roof.rowSpacingM,
    walkwayM: hasTypedValue(currentPrimary?.walkwayM) ? Number(currentPrimary.walkwayM) : roof.walkwayM,
    panelTiltDeg: tilt,
    paneld: tilt,
    enabled: true,
    autoPrimary: true
  };

  const next = zones.length ? [...zones] : [nextPrimary];
  next[0] = nextPrimary;

  for (let i = 1; i < next.length; i += 1) {
    const zone = next[i];
    const zoneTilt = zoneTiltValue(zone, tilt);

    next[i] = this.normalize(
      {
        ...zone,
        edgeMarginM: hasTypedValue(zone?.edgeMarginM) ? zone.edgeMarginM : roof.edgeMarginM,
        rowSpacingM: hasTypedValue(zone?.rowSpacingM) ? zone.rowSpacingM : roof.rowSpacingM,
        walkwayM: hasTypedValue(zone?.walkwayM) ? zone.walkwayM : roof.walkwayM,
        panelTiltDeg: zoneTilt,
        paneld: zoneTilt
      },
      i
    );
  }

  this.save(next);
  return next;
},

    fieldDisplayValue(zone, field) {
      const draft = this.getDraft(zone.id, field);
      if (draft !== undefined) return draft;

      if (field === "panelTiltDeg") {
        return toInputText(zoneTiltValue(zone, 30));
      }

      return toInputText(zone?.[field]);
    },

    numberFieldHtml({ id, field, index, zone }) {
      const meta = NUMERIC_FIELDS[field];
      const value = this.fieldDisplayValue(zone, field);

      return `
        <div class="zone-field">
          <label for="${id}_${index}">${meta.label}</label>

          <div class="zone-input-wrap zone-stepper-wrap">
            <div class="zone-number-shell">
              <button
                type="button"
                class="zone-step-btn zone-step-btn--minus"
                data-zone-step-field="${field}"
                data-zone-step-dir="down"
                aria-label="کم کردن ${meta.label}"
                tabindex="-1"
              >−</button>

              <input
                id="${id}_${index}"
                class="zone-number-input"
                type="text"
                data-zone-field="${field}"
                inputmode="${meta.inputmode}"
                autocomplete="off"
                autocorrect="off"
                autocapitalize="off"
                spellcheck="false"
                dir="ltr"
                placeholder="${meta.placeholder}"
                value="${value}"
              >

              <span class="zone-unit">${meta.unit}</span>

              <button
                type="button"
                class="zone-step-btn zone-step-btn--plus"
                data-zone-step-field="${field}"
                data-zone-step-dir="up"
                aria-label="زیاد کردن ${meta.label}"
                tabindex="-1"
              >+</button>
            </div>
          </div>
        </div>
      `;
    },

    zoneCardHtml(zone, index) {
      const title = index === 0
        ? (
            this.installType() === "ground"
              ? zMsg("primaryZoneTitleGround", "زمین اصلی")
              : zMsg("primaryZoneTitleRoof", "ناحیه اصلی")
          )
        : (zone.name || `${zMsg("extraZoneName", "ناحیه")} ${index + 1}`);

      const subtitle = index === 0
        ? zMsg("primaryZoneSubtitle", "این ناحیه قابل ویرایش است.")
        : zMsg("extraZoneSubtitle", "ناحیه تکمیلی برای چیدمان واقعی پنل");

      return `
        <div class="install-zone-card" data-zone-id="${zone.id}">
          <div class="install-zone-card-head">
            <div class="install-zone-title-wrap">
              <strong class="install-zone-title">${title}</strong>
              <span class="install-zone-subtitle">${subtitle}</span>
            </div>

            <div class="install-zone-actions">
              <label class="zone-enabled">
                <input
                  type="checkbox"
                  data-zone-field="enabled"
                  ${zone.enabled !== false ? "checked" : ""}
                  ${index === 0 ? "disabled" : ""}
                >
                <span>فعال</span>
              </label>

              <button
                type="button"
                data-zone-delete="${index}"
                class="btnDanger"
                aria-label="حذف ناحیه"
                ${index === 0 ? "disabled" : ""}
              >
                حذف
              </button>
            </div>
          </div>

          <div class="install-zone-grid">
            <div class="zone-field zone-field--name">
              <label for="zone_name_${index}">نام ناحیه</label>
              <input
                id="zone_name_${index}"
                class="zone-text-input"
                type="text"
                data-zone-field="name"
                placeholder="مثلاً بام جنوبی"
                value="${zone.name || ""}"
              >
            </div>

            ${this.numberFieldHtml({ id: "zone_length", field: "lengthM", index, zone })}
            ${this.numberFieldHtml({ id: "zone_width", field: "widthM", index, zone })}
            ${this.numberFieldHtml({ id: "zone_edge", field: "edgeMarginM", index, zone })}
            ${this.numberFieldHtml({ id: "zone_row_spacing", field: "rowSpacingM", index, zone })}
            ${this.numberFieldHtml({ id: "zone_walkway", field: "walkwayM", index, zone })}
            ${this.numberFieldHtml({ id: "zone_panel_tilt", field: "panelTiltDeg", index, zone })}
          </div>
        </div>
      `;
    },

    emptyHtml() {
      return `<div class="install-zone-empty">${zMsg("zonesEmpty", "هنوز ناحیه‌ای اضافه نشده است.")}</div>`;
    },

    render() {
      const body = this.body();
      if (!body) return;

      const zones = this.load();
      body.innerHTML = "";

      if (!zones.length) {
        body.innerHTML = this.emptyHtml();
        return;
      }

      zones.forEach((zone, index) => {
        const wrap = document.createElement("div");
        wrap.className = "install-zone-row";
        wrap.dataset.zoneId = zone.id;
        wrap.innerHTML = this.zoneCardHtml(zone, index);
        body.appendChild(wrap);
      });
    },

    collectFromDom() {
      const body = this.body();
      if (!body) return [];

      return qsa(".install-zone-row", body).map((row, index) => {
        const tilt = clamp(
          parseDecimalInput(row.querySelector('[data-zone-field="panelTiltDeg"]')?.value, 30),
          0,
          90
        );

        const zone = {
          id: index === 0 ? "zone_main" : safeText(row.dataset.zoneId, this.makeId()),
          name: row.querySelector('[data-zone-field="name"]')?.value || "",
          lengthM: parseDecimalInput(row.querySelector('[data-zone-field="lengthM"]')?.value, 0),
          widthM: parseDecimalInput(row.querySelector('[data-zone-field="widthM"]')?.value, 0),
          edgeMarginM: parseDecimalInput(row.querySelector('[data-zone-field="edgeMarginM"]')?.value, 0),
          rowSpacingM: parseDecimalInput(row.querySelector('[data-zone-field="rowSpacingM"]')?.value, 0),
          walkwayM: parseDecimalInput(row.querySelector('[data-zone-field="walkwayM"]')?.value, 0),
          panelTiltDeg: tilt,
          paneld: tilt,
          enabled: index === 0 ? true : !!row.querySelector('[data-zone-field="enabled"]')?.checked,
          autoPrimary: index === 0
        };

        return this.normalize(zone, index);
      });
    },

    persistFromDom() {
      const zones = this.collectFromDom();
      this.save(zones);
      this.saveDrafts();
      return zones;
    },

    sanitizeLiveNumberInput(input) {
      if (!(input instanceof HTMLInputElement)) return;

      const field = input.getAttribute("data-zone-field");
      if (!NUMERIC_FIELDS[field]) return;

      const before = input.value;
      const start = input.selectionStart ?? before.length;
      const normalized = normalizeDecimalText(before);

      if (before === normalized) return;

      const leftBefore = before.slice(0, start);
      const leftAfter = normalizeDecimalText(leftBefore);

      input.value = normalized;

      try {
        input.setSelectionRange(leftAfter.length, leftAfter.length);
      } catch (_) {}
    },

    normalizeCommittedNumber(input) {
      if (!(input instanceof HTMLInputElement)) return;

      const row = input.closest(".install-zone-row");
      const zoneId = row?.dataset.zoneId || "";
      const field = input.getAttribute("data-zone-field");
      const meta = NUMERIC_FIELDS[field];
      if (!meta) return;

      if (!hasTypedValue(input.value)) {
        input.value = "";
        this.clearDraft(zoneId, field);
        return;
      }

      const parsed = clamp(parseDecimalInput(input.value, 0), meta.min, meta.max);
      input.value = formatStepValue(parsed, meta.step);
      this.clearDraft(zoneId, field);
    },

    adjustNumberField(input, dir) {
      if (!(input instanceof HTMLInputElement)) return;

      const row = input.closest(".install-zone-row");
      const zoneId = row?.dataset.zoneId || "";
      const field = input.getAttribute("data-zone-field");
      const meta = NUMERIC_FIELDS[field];
      if (!meta) return;

      const current = hasTypedValue(input.value)
        ? parseDecimalInput(input.value, 0)
        : 0;

      const delta = dir === "down" ? -meta.step : meta.step;
      const next = clamp(current + delta, meta.min, meta.max);
      const formatted = formatStepValue(next, meta.step);

      input.value = formatted;
      this.clearDraft(zoneId, field);

      input.dispatchEvent(new Event("input", { bubbles: true }));
      input.dispatchEvent(new Event("change", { bubbles: true }));
      input.focus();

      try {
        const len = input.value.length;
        input.setSelectionRange(len, len);
      } catch (_) {}
    },

    addZone() {
      const current = this.load();
      const primary = this.getPrimary();
      const tilt = zoneTiltValue(primary, layoutRule("defaultPanelTiltDeg", 30));

      current.push(
        this.normalize(
          {
            id: this.makeId(),
            name: `${zMsg("extraZoneName", "ناحیه")} ${current.length + 1}`,
            lengthM: 0,
            widthM: 0,
            edgeMarginM: primary.edgeMarginM,
            rowSpacingM: primary.rowSpacingM,
            walkwayM: primary.walkwayM,
            panelTiltDeg: tilt,
            paneld: tilt,
            enabled: true,
            autoPrimary: false
          },
          current.length
        )
      );

      this.save(current);
      this.render();
      window.step4DebouncedSync?.("zones-add");
    },

    deleteZone(index) {
      if (index <= 0) return;

      const current = this.load();
      const removed = current[index];
      current.splice(index, 1);

      if (removed?.id) {
        this.clearZoneDrafts(removed.id);
      }

      const next = (current.length ? current : [this.defaults(0)]).map((zone, idx) =>
        this.normalize(zone, idx)
      );

      this.save(next);
      this.render();
      window.step4DebouncedSync?.("zones-delete");
    },

    bindToolbar() {
      const btn = this.addButton();
      if (!btn || btn.dataset.boundZonesToolbar === "1") return;

      btn.dataset.boundZonesToolbar = "1";
      btn.addEventListener("click", () => {
        this.addZone();
      });
    },

bindBodyEvents() {
  const body = this.body();
  if (!body || body.dataset.boundZones === "1") return;

  body.dataset.boundZones = "1";

  body.addEventListener("input", event => {
    const target = event.target;
    if (!(target instanceof HTMLInputElement) || !target.closest(".install-zone-row")) return;

    const row = target.closest(".install-zone-row");
    const zoneId = row?.dataset.zoneId || "";
    const field = target.getAttribute("data-zone-field");

    if (NUMERIC_FIELDS[field]) {
      this.sanitizeLiveNumberInput(target);
      this.setDraft(zoneId, field, target.value);
      return;
    }

    if (field === "name") {
      this.persistFromDom();
    }
  });

  body.addEventListener("change", event => {
    const target = event.target;
    if (!(target instanceof Element) || !target.closest(".install-zone-row")) return;

    if (target instanceof HTMLInputElement) {
      const field = target.getAttribute("data-zone-field");

      if (NUMERIC_FIELDS[field]) {
        this.normalizeCommittedNumber(target);
      }
    }

    this.persistFromDom();
    window.step4DebouncedSync?.("zones-change");
  });

  body.addEventListener("focusout", event => {
    const target = event.target;
    if (!(target instanceof HTMLInputElement) || !target.closest(".install-zone-row")) return;

    const field = target.getAttribute("data-zone-field");
    if (!NUMERIC_FIELDS[field]) return;

    this.normalizeCommittedNumber(target);
    this.persistFromDom();
    window.step4DebouncedSync?.("zones-blur");
  });

  body.addEventListener("click", event => {
    const target = event.target;
    if (!(target instanceof Element)) return;

    const deleteBtn = target.closest("[data-zone-delete]");
    if (deleteBtn) {
      const index = typeof window.s4Num === "function"
        ? window.s4Num(deleteBtn.getAttribute("data-zone-delete"), -1)
        : Number(deleteBtn.getAttribute("data-zone-delete") ?? -1);

      if (index >= 0) this.deleteZone(index);
      return;
    }

    const stepBtn = target.closest("[data-zone-step-field]");
    if (stepBtn) {
      event.preventDefault();

      const row = stepBtn.closest(".install-zone-row");
      if (!row) return;

      const field = stepBtn.getAttribute("data-zone-step-field");
      const dir = stepBtn.getAttribute("data-zone-step-dir");
      const input = row.querySelector(`[data-zone-field="${field}"]`);

      this.adjustNumberField(input, dir);
    }
  });
},

bindRoofInputs() {
  const ids = [
    "roof_length_m",
    "roof_width_m",
    "install_edge_margin_m",
    "install_service_walkway_m",
    "install_row_spacing_m"
  ];

  ids.forEach(id => {
    const el = document.getElementById(id);

    if (!el || el.dataset.boundZonesRoof === "1") {
      return;
    }

    el.dataset.boundZonesRoof = "1";

    const handleInput = () => {
      /*
       * هنگام تایپ فقط sync با تأخیر انجام می‌شود.
       * render کامل جدول ناحیه‌ها روی هر کاراکتر اجرا نمی‌شود.
       */
      window.step4DebouncedSync?.(`zones-roof-input-${id}`);
    };

    const handleChange = () => {
      if (typeof window.step4SaveRoofInputs === "function") {
        window.step4SaveRoofInputs();
      }

      this.syncPrimaryZoneFromRoof({ force: true });
      this.render();

      window.step4DebouncedSync?.(`zones-roof-change-${id}`);
    };

    el.addEventListener("input", handleInput);
    el.addEventListener("change", handleChange);
  });
},

   init() {
  this.loadDrafts();

  if (typeof window.step4SaveRoofInputs === "function") {
    window.step4SaveRoofInputs();
  }

  this.syncPrimaryZoneFromRoof({ force: false });
  this.render();
  this.bindToolbar();
  this.bindBodyEvents();
  this.bindRoofInputs();
},

    sync(options = {}) {
      if (typeof window.step4SaveRoofInputs === "function") {
        window.step4SaveRoofInputs();
      }

      if (options.fromRoof === true) {
        this.syncPrimaryZoneFromRoof();
      }

      if (options.render !== false) {
        this.render();
      }

      if (options.notify === true) {
        window.step4DebouncedSync?.("zones-sync");
      }
    }
  };

  STEP4.modules.zones = ZonesModule;

  window.step4LoadInstallZones = ZonesModule.load.bind(ZonesModule);
  window.step4SaveInstallZones = ZonesModule.save.bind(ZonesModule);
  window.step4GetZones = ZonesModule.getEnabled.bind(ZonesModule);
  window.step4RenderZones = ZonesModule.render.bind(ZonesModule);
  window.step4SyncZonesFromPrimary = ZonesModule.syncPrimaryZoneFromRoof.bind(ZonesModule);
  window.step4InitZones = ZonesModule.init.bind(ZonesModule);

  function bootZonesModule() {
    if (document.body?.dataset?.zonesBooted === "1") return;
    document.body.dataset.zonesBooted = "1";
    ZonesModule.init();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bootZonesModule, { once: true });
  } else {
    bootZonesModule();
  }
})();