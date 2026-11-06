/* file: js/batt.code.js */
(function () {
  "use strict";

  if (window.STEP4?.modules?.battery) return;

  window.STEP4 = window.STEP4 || {};
  STEP4.modules = STEP4.modules || {};
  STEP4.db = STEP4.db || {};
  STEP4.perf = STEP4.perf || {};
  STEP4.templates = STEP4.templates || {};
  STEP4.state = STEP4.state || {};
  STEP4.rules = STEP4.rules || {};
  STEP4.portals = STEP4.portals || {};
  STEP4.state.status = STEP4.state.status || {};
  STEP4.state.modes = STEP4.state.modes || {};
  STEP4.state.locks = STEP4.state.locks || {};

  STEP4.db.batteries = Array.isArray(STEP4.db.batteries) ? STEP4.db.batteries : [];
  STEP4.perf.batteryCache = STEP4.perf.batteryCache instanceof Map ? STEP4.perf.batteryCache : new Map();
  STEP4.perf.lastApplied = STEP4.perf.lastApplied || {};
  STEP4.perf.silent = !!STEP4.perf.silent;
  STEP4.perf.contextKey = STEP4.perf.contextKey || "";

  STEP4.state.status.battery = STEP4.state.status.battery || "idle";
  STEP4.state.modes.battery = STEP4.state.modes.battery || "auto";
  STEP4.state.locks.battery = !!STEP4.state.locks.battery;

  STEP4.state.battery = STEP4.state.battery || {
    userTouched: false,
    openCombo: null,
    suppressAutoFill: false,
    manualOverride: false,
    isPicking: false,
    lastInverterKey: ""
  };

  STEP4.rules.battery = {
    backupSafetyFactor: 1.2,
    inverterEfficiency: 0.92,
    usableFallback: 0.8,
    voltageTolerance: 0.08,
    maxCRate: 1,
    preferredCRate: 0.5,
    chargeSafetyFactor: 1.15,
    dischargeSafetyFactor: 1.15,
    minCount: 1,
    errorPenalty: 10000000,
    warningPenalty: 100000,
    countPenalty: 10000,
    oversizePenalty: 1200,
    cRatePenalty: 1200,
    voltageMismatchPenalty: 300000,
    parallelPenalty: 25000,
    seriesPenalty: 4000,
    ...((STEP4.rules.battery && typeof STEP4.rules.battery === "object") ? STEP4.rules.battery : {})
  };

  const FILTER_FIELDS = [
    "bat_brand",
    "bat_model",
    "bat_chemistry",
    "bat_voltage_class",
    "bat_nominalVoltage_V",
    "bat_capacity_Ah"
  ];

  const BATTERY_SEARCHABLE_FIELDS = new Set(["bat_brand"]);

  const DETAIL_FIELDS = {
    bat_capacity_kWh: ["capacity_kWh", "capacityKWh", "Capacity_kWh"],
    bat_usableCapacity_kWh: ["usableCapacity_kWh", "usable_capacity_kWh", "UsableCapacity_kWh"],
    bat_CycleLife: ["CycleLife", "cycleLife", "cycle_life"],
    bat_cycleLife_50DoD: ["cycleLife_50DoD", "CycleLife_50DoD", "cycle_life_50DoD"],
    bat_MaxChargeCurrent_A: ["MaxChargeCurrent_A", "maxChargeCurrent_A", "max_charge_current_a"],
    bat_MaxDischargeCurrent_A: ["MaxDischargeCurrent_A", "maxDischargeCurrent_A", "max_discharge_current_a"],
    bat_Scalable: ["Scalable", "scalable"],
    bat_MaxParallelUnits: ["MaxParallelUnits", "maxParallelUnits", "max_parallel_units"],
    bat_Communication: ["Communication", "communication"],
    bat_designLife_years: ["designLife_years", "design_life_years"],
    bat_cooling: ["cooling", "Cooling"],
    bat_application: ["application", "Application"]
  };

  const LTR_FIELDS = new Set(FILTER_FIELDS);
  const PORTAL_MAX_HEIGHT = 320;
  const PORTAL_EDGE_GAP = 8;
  const PORTAL_COMBO_GAP = 6;

  function batteryInput(row, name) {
    return s4Qs(`[data-id="${name}"]`, row);
  }

  function batteryField(row, name) {
    return s4Qs(`[data-field="${name}"]`, row);
  }

  function batteryList(row, name) {
    return s4Qs(`[data-list="${name}"]`, row);
  }

  function cleanText(value) {
    return String(value ?? "").trim();
  }

  function lowerText(value) {
    return cleanText(value).toLowerCase();
  }

  function safeSessionJson(key) {
    try {
      return JSON.parse(sessionStorage.getItem(key) || "null");
    } catch (_) {
      return null;
    }
  }

  function isLtrField(name) {
    return LTR_FIELDS.has(name);
  }

  function batteryIsSearchableField(name) {
    return BATTERY_SEARCHABLE_FIELDS.has(name);
  }

  function applyDirection(el, direction) {
    if (!el) return;
    el.setAttribute("dir", direction);
    el.style.direction = direction;
    el.style.textAlign = direction === "ltr" ? "left" : "right";
    el.style.unicodeBidi = "plaintext";
    el.style.writingMode = "horizontal-tb";
  }

  function applyFieldDirection(row, name) {
    const input = batteryInput(row, name);
    const list = batteryList(row, name);
    const combo = input?.closest(".combo");
    const arrow = combo?.querySelector(".arrow");
    const clear = combo?.querySelector(".clear");
    const direction = isLtrField(name) ? "ltr" : "rtl";

    applyDirection(input, direction);
    applyDirection(list, direction);
    applyDirection(combo, direction);

    if (input) {
      if (batteryIsSearchableField(name)) {
        input.readOnly = false;
        input.removeAttribute("readonly");
        input.setAttribute("autocomplete", "off");
        input.setAttribute("spellcheck", "false");
        input.style.caretColor = "";
        input.style.cursor = "text";
        input.style.userSelect = "text";
      } else {
        input.readOnly = true;
        input.setAttribute("autocomplete", "off");
        input.setAttribute("spellcheck", "false");
        input.style.caretColor = "transparent";
        input.style.cursor = "pointer";
        input.style.userSelect = "none";
      }
    }

    if (arrow) {
      arrow.style.direction = "ltr";
      arrow.style.unicodeBidi = "isolate";
      arrow.style.writingMode = "horizontal-tb";
    }

    if (clear) {
      clear.style.direction = "ltr";
      clear.style.unicodeBidi = "isolate";
      clear.style.writingMode = "horizontal-tb";
    }
  }

  function applyRowDirections(row) {
    if (!row) return;
    FILTER_FIELDS.forEach(name => applyFieldDirection(row, name));
  }

  function batteryEnsureSearchableInputState(row, name) {
    if (!batteryIsSearchableField(name)) return;

    const input = batteryInput(row, name);
    if (!input) return;

    input.readOnly = false;
    input.removeAttribute("readonly");
    input.setAttribute("autocomplete", "off");
    input.setAttribute("spellcheck", "false");
    input.style.caretColor = "";
    input.style.cursor = "text";
    input.style.userSelect = "text";
  }

  function batteryNormalizeSearch(value) {
    return cleanText(value)
      .toLowerCase()
      .replace(/\s+/g, " ")
      .replace(/[\u200c\u200f]/g, "");
  }

  function batteryGetComboSourceValues(row, name) {
    const list = batteryList(row, name);
    if (!list) return [];

    if (Array.isArray(list.__allValues)) {
      return list.__allValues.slice();
    }

    const values = [...list.children]
      .map(item => cleanText(item.dataset.value || item.textContent))
      .filter(Boolean);

    list.__allValues = values.slice();
    return values;
  }

  function batteryFilterSearchableCombo(row, name, keyword) {
    if (!batteryIsSearchableField(name)) return;

    const list = batteryList(row, name);
    if (!list) return;

    const allValues = batteryGetComboSourceValues(row, name);
    const query = batteryNormalizeSearch(keyword);

    const filtered = !query
      ? allValues
      : allValues.filter(value => batteryNormalizeSearch(value).includes(query));

    batterySetComboItems(row, name, filtered, { cacheSource: false });

    const combo = batteryInput(row, name)?.closest(".combo");
    if (combo?.classList.contains("open")) {
      renderPortalItems(row, name);
    }
  }

  function batteryRule(name, fallback) {
    return s4Num(STEP4?.rules?.battery?.[name], fallback);
  }

  function batteryVal(obj, ...keys) {
    for (const key of keys) {
      if (obj?.[key] !== undefined && obj?.[key] !== null && obj?.[key] !== "") {
        return obj[key];
      }
    }
    return "";
  }

  function batteryBrand(battery) {
    return cleanText(batteryVal(battery, "BatteryBrand", "brand", "Brand"));
  }

  function batteryModel(battery) {
    return cleanText(batteryVal(battery, "model", "Model", "bat_model"));
  }

  function batteryChemistry(battery) {
    return cleanText(batteryVal(battery, "chemistry", "Chemistry", "bat_chemistry"));
  }

  function batteryVoltageClass(battery) {
    return cleanText(batteryVal(battery, "VoltageClass", "voltage_class", "voltageClass", "bat_voltage_class"));
  }

  function batteryNominalV(battery) {
    return s4Num(
      batteryVal(
        battery,
        "nominalVoltage_V",
        "nominal_voltage_v",
        "NominalVoltage_V",
        "voltage_V",
        "Voltage_V"
      )
    );
  }

  function batteryCapacityAh(battery) {
    return s4Num(batteryVal(battery, "capacity_Ah", "capacityAh", "Capacity_Ah", "Ah"));
  }

  function batteryCapacityKwh(battery) {
    return s4Num(batteryVal(battery, "capacity_kWh", "capacityKWh", "Capacity_kWh", "energy_kWh"));
  }

  function batteryUsableKwh(battery) {
    return s4Num(batteryVal(battery, "usableCapacity_kWh", "usable_capacity_kWh", "UsableCapacity_kWh"));
  }

  function batteryMaxChargeA(battery) {
    return s4Num(batteryVal(battery, "MaxChargeCurrent_A", "maxChargeCurrent_A", "max_charge_current_a"));
  }

  function batteryMaxDischargeA(battery) {
    return s4Num(batteryVal(battery, "MaxDischargeCurrent_A", "maxDischargeCurrent_A", "max_charge_current_a", "max_discharge_current_a"));
  }

  function batteryScalable(battery) {
    return (
      battery?.Scalable === true ||
      ["true", "yes", "بله", "1"].includes(
        String(batteryVal(battery, "Scalable", "scalable")).toLowerCase()
      )
    );
  }

  function batteryMaxParallelUnits(battery) {
    const numeric = s4Num(batteryVal(battery, "MaxParallelUnits", "maxParallelUnits", "max_parallel_units"));
    return numeric > 0 ? numeric : 1;
  }

  function batteryUnitEnergyKwh(battery) {
    return batteryCapacityKwh(battery) || ((batteryNominalV(battery) * batteryCapacityAh(battery)) / 1000);
  }

  function batteryUnitUsableKwh(battery) {
    return batteryUsableKwh(battery) || (batteryUnitEnergyKwh(battery) * batteryRule("usableFallback", 0.8));
  }

  function batteryIdentity(battery) {
    return [
      batteryBrand(battery),
      batteryModel(battery),
      batteryNominalV(battery),
      batteryCapacityAh(battery)
    ].join("|");
  }

  function batteryCacheKey(battery) {
    return [batteryIdentity(battery), STEP4.perf.contextKey || ""].join("|");
  }

  async function batteryLoadDb() {
    if (STEP4.db.batteries.length) return;
    const res = await fetch("data/batteries.json", { cache: "no-store" });
    if (!res.ok) throw new Error("batteries.json load failed");
    const data = await res.json();
    STEP4.db.batteries = Array.isArray(data) ? data : [];
  }

  function inverterModule() {
    return STEP4.modules?.inverter || null;
  }

  function batteryInverterInfo() {
    const mod = inverterModule();
    const row = s4Qs("#invertersTable tbody tr");
    const inv = row && typeof mod?.find === "function" ? mod.find(row) : null;

    const type = inv && typeof window.inverterType === "function"
      ? window.inverterType(inv)
      : cleanText(row ? mod?.input?.(row, "inv_type")?.value : "");

    const phase = inv && typeof window.inverterPhase === "function"
      ? window.inverterPhase(inv)
      : cleanText(row ? mod?.input?.(row, "inv_phase")?.value : "");

    const powerW = row ? s4Num(mod?.input?.(row, "inv_power")?.value) : 0;
    const count = Math.max(1, row ? s4Num(mod?.input?.(row, "inv_count")?.value, 1) : 1);

    const batteryNominalV = row ? s4Num(mod?.field?.(row, "inv_Battery_Nominal_V")?.textContent) : 0;
    const batteryMinV = row ? s4Num(mod?.field?.(row, "inv_Battery_Vmin")?.textContent) : 0;
    const batteryMaxV = row ? s4Num(mod?.field?.(row, "inv_Battery_Vmax")?.textContent) : 0;
    const maxChargeA = row ? s4Num(mod?.field?.(row, "inv_Max_Charge_A")?.textContent) : 0;
    const maxDischargeA = row ? s4Num(mod?.field?.(row, "inv_Max_Discharge_A")?.textContent) : 0;

    const step2 = safeSessionJson("solar_calc_step2") || {};
    const step4 = safeSessionJson("solar_calc_step4") || {};

    const backupRaw =
      step2?.emergency_electricity ??
      step2?.emergencyElectricity ??
      step4?.emergency_electricity ??
      step4?.emergencyElectricity ??
      "";
    const backupEnabled = ["true", "1", "بله", "yes", "on"].includes(lowerText(backupRaw));

    return {
      exists: !!inv || powerW > 0,
      inv,
      row,
      type: cleanText(type),
      phase: cleanText(phase),
      powerW,
      count,
      totalPowerW: powerW * count,
      batteryNominalV,
      batteryMinV,
      batteryMaxV,
      maxChargeA,
      maxDischargeA,
      backupEnabled
    };
  }

  function batteryShouldShowByInverter() {
    const info = batteryInverterInfo();
    if (!info.exists) return true;
    if (info.type === "hybrid" || info.type === "off_grid") return true;
    if (info.type === "on_grid") return true;
    return true;
  }

  function batteryInverterContextKey() {
    const info = batteryInverterInfo();
    return [
      info.type || "",
      info.phase || "",
      info.batteryNominalV || 0,
      info.batteryMinV || 0,
      info.batteryMaxV || 0,
      info.maxChargeA || 0,
      info.maxDischargeA || 0,
      info.totalPowerW || 0,
      info.backupEnabled ? 1 : 0
    ].join("|");
  }

  function batteryVoltageCompatibleWithInverter(battery, info) {
    if (!info?.exists) return true;
    if (!info.type) return true;

    const nominalV = batteryNominalV(battery);
    if (!nominalV) return false;

    if (info.type === "hybrid" || info.type === "off_grid") {
      if (info.batteryNominalV > 0) {
        const tol = info.batteryNominalV * batteryRule("voltageTolerance", 0.08);
        if (Math.abs(nominalV - info.batteryNominalV) > tol) return false;
      }

      if (info.batteryMinV > 0 && nominalV < info.batteryMinV) return false;
      if (info.batteryMaxV > 0 && nominalV > info.batteryMaxV) return false;
    }

    return true;
  }

  function batteryScopedDb() {
    const info = batteryInverterInfo();

    if (!batteryShouldShowByInverter()) {
      return [];
    }

    return STEP4.db.batteries.filter(battery => {
      if (batteryNominalV(battery) <= 0 || batteryCapacityAh(battery) <= 0) return false;
      return batteryVoltageCompatibleWithInverter(battery, info);
    });
  }

  function batteryMatchesFilters(battery, filters = {}) {
    return (
      (!filters.brand || batteryBrand(battery) === filters.brand) &&
      (!filters.model || batteryModel(battery) === filters.model) &&
      (!filters.chemistry || batteryChemistry(battery) === filters.chemistry) &&
      (!filters.voltageClass || batteryVoltageClass(battery) === filters.voltageClass) &&
      (!filters.nominalVoltage || String(batteryNominalV(battery)) === String(filters.nominalVoltage)) &&
      (!filters.capacityAh || String(batteryCapacityAh(battery)) === String(filters.capacityAh))
    );
  }

  function batteryFind(row) {
    const filters = {
      brand: cleanText(batteryInput(row, "bat_brand")?.value),
      model: cleanText(batteryInput(row, "bat_model")?.value),
      chemistry: cleanText(batteryInput(row, "bat_chemistry")?.value),
      voltageClass: cleanText(batteryInput(row, "bat_voltage_class")?.value),
      nominalVoltage: cleanText(batteryInput(row, "bat_nominalVoltage_V")?.value),
      capacityAh: cleanText(batteryInput(row, "bat_capacity_Ah")?.value)
    };

    return batteryScopedDb().find(item => batteryMatchesFilters(item, filters)) || null;
  }

  function batteryGetFilteredSets(row) {
    const source = batteryScopedDb();

    const brand = batteryInput(row, "bat_brand")?.value || "";
    const model = batteryInput(row, "bat_model")?.value || "";
    const chemistry = batteryInput(row, "bat_chemistry")?.value || "";
    const voltageClass = batteryInput(row, "bat_voltage_class")?.value || "";
    const nominalVoltage = batteryInput(row, "bat_nominalVoltage_V")?.value || "";
    const capacityAh = batteryInput(row, "bat_capacity_Ah")?.value || "";

    const byBrand = source.filter(item => !brand || batteryBrand(item) === brand);
    const byModel = byBrand.filter(item => !model || batteryModel(item) === model);
    const byChemistry = byModel.filter(item => !chemistry || batteryChemistry(item) === chemistry);
    const byVoltageClass = byChemistry.filter(item => !voltageClass || batteryVoltageClass(item) === voltageClass);
    const byNominalVoltage = byVoltageClass.filter(item => !nominalVoltage || String(batteryNominalV(item)) === String(nominalVoltage));
    const byCapacityAh = byNominalVoltage.filter(item => !capacityAh || String(batteryCapacityAh(item)) === String(capacityAh));

    return {
      byBrand,
      byModel,
      byChemistry,
      byVoltageClass,
      byNominalVoltage,
      byCapacityAh
    };
  }

  function batterySetComboItems(row, name, values, options = {}) {
    const list = batteryList(row, name);
    if (!list) return;

    const direction = isLtrField(name) ? "ltr" : "rtl";
    const items = s4Unique(values.filter(v => cleanText(v) !== "").map(v => cleanText(v)));

    list.innerHTML = "";
    applyFieldDirection(row, name);

    if (options.cacheSource !== false) {
      list.__allValues = items.slice();
    }

    items.forEach(value => {
      const item = document.createElement("div");
      item.className = "comboItem";
      item.dataset.value = String(value);
      item.textContent = String(value);
      applyDirection(item, direction);
      list.appendChild(item);
    });
  }

  function batteryPopulateInitialRowCombos(row) {
    const db = batteryScopedDb();
    batterySetComboItems(row, "bat_brand", db.map(item => batteryBrand(item)));
    batterySetComboItems(row, "bat_model", db.map(item => batteryModel(item)));
    batterySetComboItems(row, "bat_chemistry", db.map(item => batteryChemistry(item)));
    batterySetComboItems(row, "bat_voltage_class", db.map(item => batteryVoltageClass(item)));
    batterySetComboItems(row, "bat_nominalVoltage_V", db.map(item => batteryNominalV(item)));
    batterySetComboItems(row, "bat_capacity_Ah", db.map(item => batteryCapacityAh(item)));
  }

  function batteryPopulateDependentCombos(row) {
    const filtered = batteryGetFilteredSets(row);
    const base = batteryScopedDb();

    batterySetComboItems(row, "bat_brand", base.map(item => batteryBrand(item)));
    batterySetComboItems(row, "bat_model", filtered.byBrand.map(item => batteryModel(item)));
    batterySetComboItems(row, "bat_chemistry", filtered.byModel.map(item => batteryChemistry(item)));
    batterySetComboItems(row, "bat_voltage_class", filtered.byChemistry.map(item => batteryVoltageClass(item)));
    batterySetComboItems(row, "bat_nominalVoltage_V", filtered.byVoltageClass.map(item => batteryNominalV(item)));
    batterySetComboItems(row, "bat_capacity_Ah", filtered.byNominalVoltage.map(item => batteryCapacityAh(item)));
  }

  function batteryGetListValues(row, name) {
    const list = batteryList(row, name);
    if (!list) return [];
    return [...list.children]
      .map(item => cleanText(item.dataset.value || item.textContent))
      .filter(Boolean);
  }

  function batteryClearDetails(row) {
    Object.keys(DETAIL_FIELDS).forEach(key => {
      s4SetText(batteryField(row, key), "--");
    });
    s4SetText(batteryField(row, "bat_status"), "--");
  }

  function batteryFillDetails(row, battery) {
    Object.entries(DETAIL_FIELDS).forEach(([ui, keys]) => {
      const el = batteryField(row, ui);
      if (!el) return;

      if (ui === "bat_Scalable") {
        el.textContent = batteryScalable(battery) ? "بله" : "خیر";
        return;
      }

      const arr = Array.isArray(keys) ? keys : [keys];
      el.textContent = batteryVal(battery, ...arr) || "--";
    });
  }
  function batteryNightDemandKwh() {
    const engine =
      STEP4.designEngine ||
      window.designEngine;

    const design =
      engine?.calculate?.();

    return (
      s4Num(
        design?.battery
          ?.requiredUsableDcWh,
        0
      ) / 1000
    );
  }
  function batteryCalculateBank(battery) {
    const engine =
      STEP4.designEngine ||
      window.designEngine;

    const design =
      engine?.calculate?.();

    if (
      !battery ||
      !design ||
      !design.battery?.enabled
    ) {
      return null;
    }

    const info =
      batteryInverterInfo();

    const nominalV =
      batteryNominalV(
        battery
      );

    const capacityAh =
      batteryCapacityAh(
        battery
      );

    const unitEnergyKwh =
      batteryUnitEnergyKwh(
        battery
      );

    const unitUsableKwh =
      batteryUnitUsableKwh(
        battery
      );

    if (
      !(
        nominalV > 0 &&
        capacityAh > 0 &&
        unitEnergyKwh > 0 &&
        unitUsableKwh > 0
      )
    ) {
      return null;
    }

    const targetVoltage =
      info.batteryNominalV > 0
        ? info.batteryNominalV
        : nominalV;

    const series =
      Math.max(
        1,
        Math.round(
          targetVoltage /
          nominalV
        )
      );

    const bankVoltage =
      series *
      nominalV;

    const usablePerStringKwh =
      unitUsableKwh *
      series;

    const requiredUsableKwh =
      Math.max(
        0,
        s4Num(
          design.battery
            .requiredUsableDcWh,
          0
        ) / 1000
      );

    const requiredParallel =
      Math.max(
        1,
        Math.ceil(
          requiredUsableKwh /
          Math.max(
            0.001,
            usablePerStringKwh
          )
        )
      );

    let parallel =
      requiredParallel;

    let limitedByParallel =
      false;

    if (
      !batteryScalable(
        battery
      ) &&
      parallel > 1
    ) {
      parallel = 1;
      limitedByParallel =
        true;
    }

    const maxParallel =
      batteryMaxParallelUnits(
        battery
      );

    if (
      parallel >
      maxParallel
    ) {
      parallel =
        maxParallel;

      limitedByParallel =
        true;
    }

    const totalCount =
      Math.max(
        batteryRule(
          "minCount",
          1
        ),
        series *
          parallel
      );

    const totalCapacityAh =
      capacityAh *
      parallel;

    const totalEnergyKwh =
      unitEnergyKwh *
      totalCount;

    const totalUsableKwh =
      unitUsableKwh *
      totalCount;

    const requiredDcPowerW =
      Math.max(
        0,
        s4Num(
          design.battery
            .requiredDcPowerW,
          0
        )
      );

    const requiredDischargeA =
      bankVoltage > 0
        ? requiredDcPowerW /
          bankVoltage
        : 0;

    const maxChargeA =
      batteryMaxChargeA(
        battery
      ) *
      parallel;

    const maxDischargeA =
      batteryMaxDischargeA(
        battery
      ) *
      parallel;

    const cRate =
      totalCapacityAh > 0
        ? requiredDischargeA /
          totalCapacityAh
        : 0;

    const voltageMismatch =
      info.batteryNominalV > 0
        ? Math.abs(
            bankVoltage -
            info.batteryNominalV
          )
        : 0;

    return {
      battery,
      inverter: info,
      design,
      demandKwh:
        requiredUsableKwh,
      requiredUsableKwh,
      requiredNominalKwh:
        s4Num(
          design.battery
            .requiredNominalDcWh,
          0
        ) / 1000,
      requiredDcPowerW,
      backupAcWh:
        s4Num(
          design.battery
            .backupAcWh,
          0
        ),
      backupPeakW:
        s4Num(
          design.battery
            .backupPeakW,
          0
        ),
      autonomyHours:
        s4Num(
          design.battery
            .autonomyHours,
          0
        ),
      series,
      parallel,
      requiredParallel,
      bankVoltage,
      totalCount,
      totalCapacityAh,
      totalEnergyKwh,
      totalUsableKwh,
      maxChargeA,
      maxDischargeA,
      requiredDischargeA,
      cRate,
      limitedByParallel,
      voltageMismatch,
      candidateScore:
        (
          voltageMismatch *
          batteryRule(
            "seriesPenalty",
            4000
          )
        ) +
        (
          limitedByParallel
            ? batteryRule(
                "parallelPenalty",
                25000
              )
            : 0
        ) +
        Math.abs(
          totalUsableKwh -
          requiredUsableKwh
        ) *
          1000 +
        totalCount *
          10
    };
  }

  function batteryValidateCalc(calc) {
    const errors = [];
    const warnings = [];

    if (!calc) {
      errors.push("اطلاعات باتری برای محاسبه کامل نیست.");
      return { errors, warnings };
    }

    const inv = calc.inverter;
    const demandKwh = calc.demandKwh || 0;

    if (demandKwh > 0 && calc.totalUsableKwh < demandKwh) {
      errors.push(`ظرفیت قابل استفاده باتری کمتر از نیاز بکاپ محاسبه‌شده است. (${calc.totalUsableKwh.toFixed(2)}kWh / ${demandKwh.toFixed(2)}kWh)`);
    }

    if ((inv.type === "hybrid" || inv.type === "off_grid") && inv.batteryNominalV > 0) {
      const tol = inv.batteryNominalV * batteryRule("voltageTolerance", 0.08);
      if (Math.abs(calc.bankVoltage - inv.batteryNominalV) > tol) {
        errors.push(`ولتاژ بانک باتری با ولتاژ نامی اینورتر سازگار نیست. (${calc.bankVoltage}V / ${inv.batteryNominalV}V)`);
      }
    }

    if ((inv.type === "hybrid" || inv.type === "off_grid") && inv.batteryMinV > 0 && calc.bankVoltage < inv.batteryMinV) {
      errors.push(`ولتاژ بانک باتری کمتر از حداقل باتری اینورتر است. (${calc.bankVoltage}V / ${inv.batteryMinV}V)`);
    }

    if ((inv.type === "hybrid" || inv.type === "off_grid") && inv.batteryMaxV > 0 && calc.bankVoltage > inv.batteryMaxV) {
      errors.push(`ولتاژ بانک باتری بیشتر از حداکثر باتری اینورتر است. (${calc.bankVoltage}V / ${inv.batteryMaxV}V)`);
    }

    if (inv.maxChargeA > 0 && calc.maxChargeA > 0 && (inv.maxChargeA * inv.count) > (calc.maxChargeA * batteryRule("chargeSafetyFactor", 1.15))) {
      errors.push(`جریان شارژ اینورتر از تحمل باتری بیشتر است. (${inv.maxChargeA * inv.count}A / ${calc.maxChargeA}A)`);
    }

    if (inv.maxDischargeA > 0 && calc.maxDischargeA > 0 && (inv.maxDischargeA * inv.count) > (calc.maxDischargeA * batteryRule("dischargeSafetyFactor", 1.15))) {
      errors.push(`جریان دشارژ اینورتر از تحمل باتری بیشتر است. (${inv.maxDischargeA * inv.count}A / ${calc.maxDischargeA}A)`);
    }

    if (
      calc.requiredDischargeA > 0 &&
      calc.maxDischargeA > 0 &&
      calc.requiredDischargeA > calc.maxDischargeA
    ) {
      errors.push(
        `جریان دشارژ لازم برای بکاپ (${calc.requiredDischargeA.toFixed(1)}A) از توان باتری (${calc.maxDischargeA.toFixed(1)}A) بیشتر است.`
      );
    }

    if (calc.cRate > batteryRule("maxCRate", 1)) {
      errors.push(`C-rate تقریبی زیاد است. ${calc.cRate.toFixed(2)}C`);
    } else if (calc.cRate > batteryRule("preferredCRate", 0.5)) {
      warnings.push(`C-rate تقریبی بالاست؛ برای عمر بهتر کمتر باشد. ${calc.cRate.toFixed(2)}C`);
    }

    if (calc.limitedByParallel) {
      warnings.push("تعداد موازی موردنیاز از محدودیت این مدل بیشتر است.");
    }

    if (!inv.exists) {
      warnings.push("اینورتر هنوز انتخاب نشده؛ سازگاری کامل باتری بررسی نشد.");
    }

    return { errors, warnings };
  }

  function batteryScore(battery) {
    const key = batteryCacheKey(battery);
    if (STEP4.perf.batteryCache.has(key)) {
      return STEP4.perf.batteryCache.get(key);
    }

    const calc = batteryCalculateBank(battery);
    const validation = batteryValidateCalc(calc);

    let score = Number.MAX_SAFE_INTEGER;

    if (calc) {
      score =
        (validation.errors.length * batteryRule("errorPenalty", 10000000)) +
        (validation.warnings.length * batteryRule("warningPenalty", 100000)) +
        (calc.totalCount * batteryRule("countPenalty", 10000)) +
        (Math.abs(calc.totalUsableKwh - (calc.demandKwh || 0)) * batteryRule("oversizePenalty", 1200)) +
        (Math.abs(calc.cRate - batteryRule("preferredCRate", 0.5)) * batteryRule("cRatePenalty", 1200)) +
        (calc.voltageMismatch * batteryRule("voltageMismatchPenalty", 300000)) +
        (calc.limitedByParallel ? batteryRule("parallelPenalty", 25000) : 0);
    }

    STEP4.perf.batteryCache.set(key, score);
    return score;
  }

  function batterySuggestions(limit = 3) {
    if (!batteryShouldShowByInverter()) return [];

    const items = batteryScopedDb()
      .map(battery => {
        const calc = batteryCalculateBank(battery);
        const validation = batteryValidateCalc(calc);
        return {
          battery,
          calc,
          validation,
          score: batteryScore(battery)
        };
      })
      .filter(item => item.calc)
      .sort((a, b) => a.score - b.score);

    if (!items.length) return [];

    const valid = items.filter(item => item.validation.errors.length === 0);
    const pool = valid.length ? valid : items;

    const leastCount = [...pool].sort((a, b) => (a.calc.totalCount || 999999) - (b.calc.totalCount || 999999))[0];
    const balanced = pool[0];
    const compatible = [...pool].sort((a, b) => {
      const warningDiff = a.validation.warnings.length - b.validation.warnings.length;
      if (warningDiff !== 0) return warningDiff;
      return a.score - b.score;
    })[0];

    return s4UniqueBy([leastCount, balanced, compatible, ...pool], item => batteryIdentity(item.battery), limit);
  }

  function batteryBestSuggestion() {
    return batterySuggestions(1)[0]?.battery || null;
  }

  function batteryApplyRowData(row, calc) {
    if (!row || !calc) return;
    s4SetValue(batteryInput(row, "bat_count"), calc.totalCount || 1);
  }

  function batteryRenderValidation(row, calc) {
    const result = calc ? batteryValidateCalc(calc) : { errors: [], warnings: [] };

    STEP4.state.status.battery = s4StatusFrom(result.errors, result.warnings);
    s4SetText(batteryField(row, "bat_status"), s4StatusLabel(STEP4.state.status.battery));

    if (typeof window.step4RenderMessage === "function") {
      window.step4RenderMessage(
        "batteryValidationBox",
        "#battery-section .scrollX",
        "وضعیت انتخاب باتری",
        result
      );
    } else {
      const box = s4EnsureBox("batteryValidationBox", "#battery-section .scrollX");
      if (!box) return;

      if (!result.errors.length && !result.warnings.length) {
        box.style.display = "none";
      } else {
        box.className = result.errors.length ? "msg err" : "msg warn";
        box.style.display = "block";
        box.innerHTML = `
          <h3>وضعیت انتخاب باتری</h3>
          <ul>${[...result.errors, ...result.warnings].map(x => `<li>${x}</li>`).join("")}</ul>
        `;
      }
    }

    window.step4RenderStatusBar?.();
  }

  function batteryApply(row, battery) {
    if (!row || !battery) return;

    STEP4.perf.silent = true;
    try {
      s4SetValue(batteryInput(row, "bat_brand"), batteryBrand(battery));
      s4SetValue(batteryInput(row, "bat_model"), batteryModel(battery));
      s4SetValue(batteryInput(row, "bat_chemistry"), batteryChemistry(battery));
      s4SetValue(batteryInput(row, "bat_voltage_class"), batteryVoltageClass(battery));
      s4SetValue(batteryInput(row, "bat_nominalVoltage_V"), batteryNominalV(battery));
      s4SetValue(batteryInput(row, "bat_capacity_Ah"), batteryCapacityAh(battery));

      const calc = batteryCalculateBank(battery);
      batteryPopulateDependentCombos(row);
      batteryFillDetails(row, battery);
      batteryApplyRowData(row, calc);
      batteryRenderValidation(row, calc);
      batterySaveRows();
      batteryRenderSuggestions();
    } finally {
      STEP4.perf.silent = false;
    }

    STEP4.perf.lastApplied.battery = batteryIdentity(battery);
  }

  function batteryAutofillTrailingFields(row) {
    const fields = [
      "bat_brand",
      "bat_model",
      "bat_chemistry",
      "bat_voltage_class",
      "bat_nominalVoltage_V",
      "bat_capacity_Ah"
    ];

    let changed = false;
    let safety = 0;

    while (safety < 12) {
      safety += 1;
      batteryPopulateDependentCombos(row);

      let localChanged = false;

      fields.forEach(name => {
        const input = batteryInput(row, name);
        if (!input || input.value) return;

        const values = batteryGetListValues(row, name);
        if (values.length === 1) {
          s4SetValue(input, values[0]);
          changed = true;
          localChanged = true;
        }
      });

      if (!localChanged) break;
    }

    const battery = batteryFind(row);
    if (battery) {
      batteryApply(row, battery);
      return { changed, matched: true, battery };
    }

    batterySaveRows();
    batteryRenderSuggestions();
    return { changed, matched: false, battery: null };
  }

  function batteryHandleCascadeChange(row, fieldsToReset = [], options = {}) {
    const skipAutofill = !!options.skipAutofill;
    batteryMarkManual(row, true);

    fieldsToReset.forEach(name => {
      const input = batteryInput(row, name);
      if (input) s4SetValue(input, "");
    });

    batteryClearDetails(row);
    batteryPopulateDependentCombos(row);

    if (!skipAutofill) {
      const auto = batteryAutofillTrailingFields(row);
      if (auto?.matched) return;

      const battery = batteryFind(row);
      if (battery) {
        batteryApply(row, battery);
        return;
      }
    }

    batterySaveRows();
    batteryRenderSuggestions();
  }

  function currentOpenComboState() {
    return STEP4.state.battery.openCombo || null;
  }

  function setOpenComboState(next) {
    STEP4.state.battery.openCombo = next || null;
  }

  function ensureBatteryPortal() {
    if (STEP4.portals.battery && document.body.contains(STEP4.portals.battery)) {
      return STEP4.portals.battery;
    }

    const portal = document.createElement("div");
    portal.className = "battery-combo-portal";
    portal.style.position = "fixed";
    portal.style.top = "0";
    portal.style.left = "0";
    portal.style.display = "none";
    portal.style.zIndex = "2147483647";
    portal.style.pointerEvents = "auto";
    portal.style.background = "#fff";
    portal.style.border = "1px solid rgba(0,0,0,.08)";
    portal.style.borderRadius = "18px";
    portal.style.boxShadow = "0 18px 40px rgba(0,0,0,.16)";
    portal.style.padding = "0";
    portal.style.margin = "0";
    portal.style.isolation = "isolate";
    portal.style.overscrollBehavior = "contain";
    portal.style.webkitOverflowScrolling = "touch";
    portal.style.overflowX = "hidden";
    portal.style.overflowY = "auto";
    portal.style.maxHeight = `${PORTAL_MAX_HEIGHT}px`;
    portal.style.scrollbarWidth = "thin";

    document.body.appendChild(portal);
    STEP4.portals.battery = portal;
    return portal;
  }

  function closeBatteryCombo() {
    s4Qsa("#batteriesTable .combo.open").forEach(combo => {
      combo.classList.remove("open");
    });

    s4Qsa("#batteriesTable .list").forEach(list => {
      list.style.display = "none";
    });

    const portal = STEP4.portals.battery;
    if (portal) {
      portal.style.display = "none";
      portal.innerHTML = "";
      portal.scrollTop = 0;
    }

    STEP4.state.battery.openCombo = null;
    STEP4.state.battery.isPicking = false;
  }

  function clearPortalSelectionStyles() {
    const portal = STEP4.portals.battery;
    if (!portal) return;
    portal.querySelectorAll(".comboItem").forEach(item => {
      item.style.background = "#fff";
    });
  }

  function highlightPortalItemByIndex(index) {
    const portal = STEP4.portals.battery;
    if (!portal) return;

    const items = Array.from(portal.querySelectorAll(".comboItem"));
    if (!items.length) return;

    clearPortalSelectionStyles();
    const safeIndex = Math.max(0, Math.min(index, items.length - 1));
    const active = items[safeIndex];
    active.style.background = "rgba(16,185,129,.10)";
    active.scrollIntoView({ block: "nearest" });
  }

  function positionPortalForCombo(combo) {
    const portal = ensureBatteryPortal();
    const rect = combo.getBoundingClientRect();
    const viewportW = window.innerWidth || document.documentElement.clientWidth || 0;
    const viewportH = window.innerHeight || document.documentElement.clientHeight || 0;

    const width = Math.max(220, Math.ceil(rect.width));
    portal.style.width = `${width}px`;
    portal.style.minWidth = `${width}px`;
    portal.style.maxWidth = `${width}px`;
    portal.style.maxHeight = `${PORTAL_MAX_HEIGHT}px`;
    portal.style.display = "block";

    const measuredHeight = Math.min(portal.scrollHeight || PORTAL_MAX_HEIGHT, PORTAL_MAX_HEIGHT);
    const spaceBelow = viewportH - rect.bottom;
    const spaceAbove = rect.top;
    const openUp = spaceBelow < measuredHeight && spaceAbove > spaceBelow;

    let top = openUp
      ? rect.top - measuredHeight - PORTAL_COMBO_GAP
      : rect.bottom + PORTAL_COMBO_GAP;

    let left = rect.left;

    if (left + width > viewportW - PORTAL_EDGE_GAP) {
      left = Math.max(PORTAL_EDGE_GAP, viewportW - width - PORTAL_EDGE_GAP);
    }

    if (top < PORTAL_EDGE_GAP) top = PORTAL_EDGE_GAP;
    if (top + measuredHeight > viewportH - PORTAL_EDGE_GAP) {
      top = Math.max(PORTAL_EDGE_GAP, viewportH - measuredHeight - PORTAL_EDGE_GAP);
    }

    portal.style.top = `${Math.round(top)}px`;
    portal.style.left = `${Math.round(left)}px`;
  }

  function renderPortalItems(row, name) {
    const portal = ensureBatteryPortal();
    const list = batteryList(row, name);
    const combo = batteryInput(row, name)?.closest(".combo");

    if (!portal || !list || !combo) return false;

    const items = [...list.children];
    if (!items.length) {
      portal.innerHTML = "";
      portal.style.display = "none";
      return false;
    }

    portal.innerHTML = "";

    items.forEach((node, index) => {
      const item = document.createElement("div");
      item.className = "comboItem";
      item.dataset.value = node.dataset.value || node.textContent || "";
      item.dataset.index = String(index);
      item.textContent = node.textContent || "";
      item.style.padding = "14px 16px";
      item.style.cursor = "pointer";
      item.style.borderBottom = "1px solid rgba(0,0,0,.06)";
      item.style.whiteSpace = "nowrap";
      item.style.overflow = "hidden";
      item.style.textOverflow = "ellipsis";

      item.addEventListener("mousedown", event => {
        event.preventDefault();
        event.stopPropagation();
      });

      item.addEventListener("mouseenter", () => {
        const state = currentOpenComboState();
        if (state) state.highlightedIndex = index;
        highlightPortalItemByIndex(index);
      });

      item.addEventListener("click", event => {
        event.preventDefault();
        event.stopPropagation();

        const input = batteryInput(row, name);
        if (!input) return;

        STEP4.state.battery.isPicking = false;
        batteryMarkManual(row, true);
        s4SetValue(input, item.dataset.value);
        closeBatteryCombo();
        input.dispatchEvent(new Event("change", { bubbles: true }));
      });

      portal.appendChild(item);
    });

    positionPortalForCombo(combo);
    portal.style.display = "block";
    return true;
  }

  function refreshOpenBatteryCombo() {
    const state = currentOpenComboState();
    if (!state?.row?.isConnected) {
      closeBatteryCombo();
      return;
    }

    const combo = batteryInput(state.row, state.name)?.closest(".combo");
    if (!combo) {
      closeBatteryCombo();
      return;
    }

    renderPortalItems(state.row, state.name);
    positionPortalForCombo(combo);
  }

  function selectHighlightedPortalItem() {
    const state = currentOpenComboState();
    const portal = STEP4.portals.battery;
    if (!state || !portal) return false;

    const items = Array.from(portal.querySelectorAll(".comboItem"));
    if (!items.length) return false;

    const index =
      typeof state.highlightedIndex === "number" && state.highlightedIndex >= 0
        ? Math.min(state.highlightedIndex, items.length - 1)
        : 0;

    items[index].click();
    return true;
  }

  function moveHighlightedPortalItem(step) {
    const state = currentOpenComboState();
    const portal = STEP4.portals.battery;
    if (!state || !portal) return false;

    const items = Array.from(portal.querySelectorAll(".comboItem"));
    if (!items.length) return false;

    const current =
      typeof state.highlightedIndex === "number" && state.highlightedIndex >= 0
        ? state.highlightedIndex
        : 0;

    const next = Math.max(0, Math.min(items.length - 1, current + step));
    state.highlightedIndex = next;
    highlightPortalItemByIndex(next);
    return true;
  }

  function openBatteryCombo(row, name) {
    const input = batteryInput(row, name);
    const combo = input?.closest(".combo");
    const list = batteryList(row, name);

    if (!input || !combo || !list) return;

    STEP4.state.battery.isPicking = true;
    batteryMarkManual(row, true);
    batteryPopulateDependentCombos(row);

    if (batteryIsSearchableField(name)) {
      batteryEnsureSearchableInputState(row, name);
      batteryFilterSearchableCombo(row, name, input.value);
    }

    if (!list.children.length) {
      if (!batteryIsSearchableField(name)) {
        batteryAutofillTrailingFields(row);
      }
      closeBatteryCombo();
      return;
    }

    if (combo.classList.contains("open")) {
      positionPortalForCombo(combo);
      return;
    }

    window.panelCloseCombos?.();
    window.inverterCloseCombos?.();
    closeBatteryCombo();

    combo.classList.add("open");
    setOpenComboState({ row, name, highlightedIndex: 0 });
    renderPortalItems(row, name);
  }

  function batterySetupCombo(row, name) {
    const input = batteryInput(row, name);
    const combo = input?.closest(".combo");
    const arrow = combo?.querySelector(".arrow");
    const clear = combo?.querySelector(".clear");

    if (!input || !combo || combo.dataset[`bound_${name}`] === "1") return;
    combo.dataset[`bound_${name}`] = "1";

    applyFieldDirection(row, name);

    const searchable = batteryIsSearchableField(name);

    if (searchable) {
      batteryEnsureSearchableInputState(row, name);

      input.addEventListener("focus", event => {
        event.stopPropagation();
        openBatteryCombo(row, name);
      });

      input.addEventListener("click", event => {
        event.stopPropagation();
        openBatteryCombo(row, name);
      });

      input.addEventListener("input", () => {
        batteryEnsureSearchableInputState(row, name);
        openBatteryCombo(row, name);
        batteryFilterSearchableCombo(row, name, input.value);
      });

      input.addEventListener("keydown", event => {
        if (event.key === "ArrowDown") {
          event.preventDefault();
          moveHighlightedPortalItem(1);
          return;
        }

        if (event.key === "ArrowUp") {
          event.preventDefault();
          moveHighlightedPortalItem(-1);
          return;
        }

        if (event.key === "Enter") {
          event.preventDefault();
          selectHighlightedPortalItem();
          return;
        }

        if (event.key === "Escape") {
          event.preventDefault();
          closeBatteryCombo();
        }
      });

      input.addEventListener("blur", () => {
        setTimeout(() => {
          batteryEnsureSearchableInputState(row, name);
        }, 0);
      });
    } else {
      const openHandler = event => {
        event.preventDefault();
        event.stopPropagation();
        openBatteryCombo(row, name);
      };

      input.addEventListener("mousedown", openHandler);
      input.addEventListener("click", openHandler);
      input.addEventListener("focus", () => openBatteryCombo(row, name));
      arrow?.addEventListener("mousedown", openHandler);
      arrow?.addEventListener("click", openHandler);
    }

    if (searchable) {
      arrow?.addEventListener("mousedown", event => {
        event.preventDefault();
        event.stopPropagation();
        openBatteryCombo(row, name);
      });

      arrow?.addEventListener("click", event => {
        event.preventDefault();
        event.stopPropagation();
        openBatteryCombo(row, name);
      });
    }

    clear?.addEventListener("mousedown", event => {
      event.preventDefault();
      event.stopPropagation();

      batteryMarkManual(row, true);
      s4SetValue(input, "");
      closeBatteryCombo();

      input.dispatchEvent(new CustomEvent("battery-clear", {
        bubbles: true,
        detail: { field: name }
      }));
    });
  }

  function batterySetupRow(row) {
    if (!row || row.dataset.batteryBound === "1") return;
    row.dataset.batteryBound = "1";

    FILTER_FIELDS.forEach(name => batterySetupCombo(row, name));
    applyRowDirections(row);

    row.querySelector(".btnAddRow")?.addEventListener("click", () => {
      batteryAddRow();
    });

    row.querySelector(".btnDeleteRow")?.addEventListener("click", () => {
      if (s4Qsa("#batteriesTable tbody tr").length <= 1) return;
      row.remove();
      batterySaveRows();
      window.step4DebouncedSync?.("bat-delete");
      batteryRenderSuggestions();
    });

    batteryInput(row, "bat_brand")?.addEventListener("change", () => {
      batteryHandleCascadeChange(row, ["bat_model", "bat_chemistry", "bat_voltage_class", "bat_nominalVoltage_V", "bat_capacity_Ah"]);
    });

    batteryInput(row, "bat_model")?.addEventListener("change", () => {
      batteryHandleCascadeChange(row, ["bat_chemistry", "bat_voltage_class", "bat_nominalVoltage_V", "bat_capacity_Ah"]);
    });

    batteryInput(row, "bat_chemistry")?.addEventListener("change", () => {
      batteryHandleCascadeChange(row, ["bat_voltage_class", "bat_nominalVoltage_V", "bat_capacity_Ah"]);
    });

    batteryInput(row, "bat_voltage_class")?.addEventListener("change", () => {
      batteryHandleCascadeChange(row, ["bat_nominalVoltage_V", "bat_capacity_Ah"]);
    });

    batteryInput(row, "bat_nominalVoltage_V")?.addEventListener("change", () => {
      batteryHandleCascadeChange(row, ["bat_capacity_Ah"]);
    });

    batteryInput(row, "bat_capacity_Ah")?.addEventListener("change", () => {
      batteryMarkManual(row, true);

      const battery = batteryFind(row);
      if (battery) {
        batteryApply(row, battery);
        return;
      }

      batteryClearDetails(row);
      batterySaveRows();
      batteryRenderSuggestions();
    });

    row.addEventListener("battery-clear", event => {
      const field = event.detail?.field || "";

      if (field === "bat_brand") {
        batteryHandleCascadeChange(row, ["bat_brand", "bat_model", "bat_chemistry", "bat_voltage_class", "bat_nominalVoltage_V", "bat_capacity_Ah"], { skipAutofill: true });
        return;
      }
      if (field === "bat_model") {
        batteryHandleCascadeChange(row, ["bat_model", "bat_chemistry", "bat_voltage_class", "bat_nominalVoltage_V", "bat_capacity_Ah"], { skipAutofill: true });
        return;
      }
      if (field === "bat_chemistry") {
        batteryHandleCascadeChange(row, ["bat_chemistry", "bat_voltage_class", "bat_nominalVoltage_V", "bat_capacity_Ah"], { skipAutofill: true });
        return;
      }
      if (field === "bat_voltage_class") {
        batteryHandleCascadeChange(row, ["bat_voltage_class", "bat_nominalVoltage_V", "bat_capacity_Ah"], { skipAutofill: true });
        return;
      }
      if (field === "bat_nominalVoltage_V") {
        batteryHandleCascadeChange(row, ["bat_nominalVoltage_V", "bat_capacity_Ah"], { skipAutofill: true });
        return;
      }
      if (field === "bat_capacity_Ah") {
        batteryHandleCascadeChange(row, ["bat_capacity_Ah"], { skipAutofill: true });
      }
    });

    batteryInput(row, "bat_count")?.addEventListener("input", () => {
      batteryMarkManual(row, true);
      batterySaveRows();

      if ((window.step4Mode?.("battery") || "auto") === "manual") {
        window.step4DebouncedSync?.("bat-count");
      }
    });
  }

  function batteryRenderSuggestions() {
    const body = document.getElementById("smartBatteryBody");
    if (!body) return;

    body.innerHTML = "";

    if (!batteryShouldShowByInverter()) {
      body.innerHTML = `<tr><td colspan="12" class="smart-empty-cell">برای شرایط فعلی نمایش باتری لازم نیست.</td></tr>`;
      return;
    }

    const inv = batteryInverterInfo();
    const items = batterySuggestions(3);

    if (!items.length) {
      const msg = inv.type === "on_grid"
        ? "برای این اینورتر on_grid باتری می‌تواند انتخاب شود، اما گزینه سازگار پیدا نشد."
        : "برای اینورتر فعلی گزینه سازگار پیدا نشد.";
      body.innerHTML = `<tr><td colspan="12" class="smart-empty-cell">${msg}</td></tr>`;
      return;
    }

    items.forEach((item, index) => {
      const battery = item.battery;
      const calc = item.calc;
      const validation = item.validation;

      const unitKwh = batteryUnitEnergyKwh(battery);
      const totalKwh = calc?.totalEnergyKwh || 0;
      const usableKwh = calc?.totalUsableKwh || 0;

      const statusText = validation.errors.length
        ? "❌ نامناسب"
        : validation.warnings.length
          ? "⚠️ هشدار"
          : "✅ مناسب";

      const noteText =
        validation.errors[0] ||
        validation.warnings[0] ||
        (index === 0 ? "کم‌تعداد" : index === 1 ? "متعادل" : "بیشترین سازگاری");

      const tr = document.createElement("tr");
      tr.className = validation.errors.length
        ? "row-bad"
        : validation.warnings.length
          ? "row-warn"
          : "row-good";

      tr.innerHTML = `
        <td>${statusText}</td>
        <td>${[batteryBrand(battery), batteryModel(battery)].filter(Boolean).join(" / ") || "--"}</td>
        <td>${batteryChemistry(battery) || "--"}</td>
        <td>${batteryNominalV(battery) || "--"}</td>
        <td>${unitKwh ? unitKwh.toFixed(2) : "--"}</td>
        <td>${calc?.series ?? "--"}</td>
        <td>${calc?.parallel ?? "--"}</td>
        <td>${calc?.totalCount ?? "--"}</td>
        <td>${totalKwh ? totalKwh.toFixed(2) : "--"}</td>
        <td>${usableKwh ? usableKwh.toFixed(2) : "--"}</td>
        <td>${inv.batteryNominalV > 0 ? (Math.abs((calc?.bankVoltage || 0) - inv.batteryNominalV) <= (inv.batteryNominalV * batteryRule("voltageTolerance", 0.08)) ? "✅ سازگار" : "❌ ناسازگار") : "—"}</td>
        <td>${noteText}</td>
      `;

      tr.addEventListener("click", () => {
        const row = s4Qs("#batteriesTable tbody tr");
        if (!row) return;
        batteryMarkManual(row, true);
        batteryApply(row, battery);
      });

      body.appendChild(tr);
    });
  }

  function batterySaveRows() {
    const rows = s4Qsa("#batteriesTable tbody tr").map(row => ({
      count: batteryInput(row, "bat_count")?.value || "0",
      brand: batteryInput(row, "bat_brand")?.value || "",
      model: batteryInput(row, "bat_model")?.value || "",
      chemistry: batteryInput(row, "bat_chemistry")?.value || "",
      voltageClass: batteryInput(row, "bat_voltage_class")?.value || "",
      nominalVoltage: batteryInput(row, "bat_nominalVoltage_V")?.value || "",
      capacityAh: batteryInput(row, "bat_capacity_Ah")?.value || "",
      manual: row.dataset.batteryManual === "1"
    }));

    s4Save("battery_rows", rows);
  }

  function batteryLoadRows() {
    return s4LoadArray("battery_rows");
  }

  function batteryReloadByInverter() {
    const rows = s4Qsa("#batteriesTable tbody tr");

    rows.forEach(row => {
      batteryResetRow(row);
      batteryPopulateInitialRowCombos(row);
      applyRowDirections(row);
    });

    STEP4.state.battery.manualOverride = false;
    STEP4.state.battery.userTouched = false;
    STEP4.state.battery.suppressAutoFill = false;
    STEP4.perf.batteryCache.clear();

    batterySaveRows();
    batteryRenderSuggestions();
    batteryRefreshSuggestion();
  }

  function batteryRefreshSuggestion() {
    if ((window.step4Mode?.("battery") || "auto") !== "auto") return;
    if (window.step4Locked?.("battery")) return;
    if (STEP4.state.battery.isPicking) return;
    if (!batteryShouldShowByInverter()) return;

    const row = s4Qs("#batteriesTable tbody tr");
    if (!row) return;
    if (row.dataset.batteryManual === "1" || STEP4.state.battery.manualOverride) return;
    if (STEP4.state.battery.userTouched) return;
    if (STEP4.state.battery.suppressAutoFill) return;

    const battery = batteryBestSuggestion();
    if (battery) {
      batteryApply(row, battery);
      return;
    }

    batteryPopulateInitialRowCombos(row);
    batteryClearDetails(row);
    batteryRenderValidation(row, null);
    batteryRenderSuggestions();
  }

  function batteryInverterChanged() {
    const nextKey = batteryInverterContextKey();
    if (nextKey === STEP4.state.battery.lastInverterKey) return;
    STEP4.state.battery.lastInverterKey = nextKey;
    batteryReloadByInverter();
  }

  function batteryWatchInverterContext() {
    const table = document.getElementById("invertersTable");
    if (table) {
      table.addEventListener("input", batteryInverterChanged);
      table.addEventListener("change", batteryInverterChanged);
    }

    window.addEventListener("step4:inverter-changed", batteryInverterChanged);
    setInterval(batteryInverterChanged, 700);
  }

  function batteryMarkManual(row, value = true) {
    if (!row) return;
    row.dataset.batteryManual = value ? "1" : "0";
    STEP4.state.battery.manualOverride = !!value;
    if (value) STEP4.state.battery.userTouched = true;
  }

  function batteryResetRow(row) {
    if (!row) return;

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

    delete row.dataset.batteryManual;
  }

  function batteryAddRow(data = null) {
    const tbody = s4Qs("#batteriesTable tbody");
    if (!tbody || !STEP4.templates.battery) return;

    const row = STEP4.templates.battery.cloneNode(true);
    batteryResetRow(row);

    tbody.appendChild(row);
    batterySetupRow(row);
    batteryPopulateInitialRowCombos(row);
    applyRowDirections(row);

    if (data) {
      s4SetValue(batteryInput(row, "bat_count"), data.count || "0");
      s4SetValue(batteryInput(row, "bat_brand"), data.brand || "");
      s4SetValue(batteryInput(row, "bat_model"), data.model || "");
      s4SetValue(batteryInput(row, "bat_chemistry"), data.chemistry || "");
      s4SetValue(batteryInput(row, "bat_voltage_class"), data.voltageClass || "");
      s4SetValue(batteryInput(row, "bat_nominalVoltage_V"), data.nominalVoltage || "");
      s4SetValue(batteryInput(row, "bat_capacity_Ah"), data.capacityAh || "");

      if (data.manual) {
        row.dataset.batteryManual = "1";
        STEP4.state.battery.manualOverride = true;
      }

      batteryPopulateDependentCombos(row);

      const battery = batteryFind(row);
      if (battery) {
        batteryApply(row, battery);
      } else {
        batteryClearDetails(row);
      }
    } else if (tbody.children.length === 1 && !STEP4.state.battery.manualOverride) {
      batteryRefreshSuggestion();
    }

    batterySaveRows();
    batteryRenderSuggestions();
  }

  function bindBatteryComboGlobalsOnce() {
    if (document.documentElement.dataset.boundBatteryComboGlobals === "1") return;
    document.documentElement.dataset.boundBatteryComboGlobals = "1";

    let rafId = 0;
    const scheduleRefresh = () => {
      if (rafId) cancelAnimationFrame(rafId);
      rafId = requestAnimationFrame(() => {
        rafId = 0;
        refreshOpenBatteryCombo();
      });
    };

    document.addEventListener("mousedown", event => {
      if (
        event.target.closest("#batteriesTable .combo") ||
        event.target.closest(".battery-combo-portal") ||
        event.target.closest(".comboItem")
      ) {
        return;
      }
      closeBatteryCombo();
    });

    document.addEventListener("keydown", event => {
      const state = currentOpenComboState();
      if (!state) return;

      if (event.key === "Escape") {
        event.preventDefault();
        closeBatteryCombo();
        return;
      }
      if (event.key === "ArrowDown") {
        event.preventDefault();
        moveHighlightedPortalItem(1);
        return;
      }
      if (event.key === "ArrowUp") {
        event.preventDefault();
        moveHighlightedPortalItem(-1);
        return;
      }
      if (event.key === "Enter") {
        event.preventDefault();
        selectHighlightedPortalItem();
      }
    });

    window.addEventListener("resize", scheduleRefresh, { passive: true });
    window.addEventListener("scroll", scheduleRefresh, true);
  }

  async function batteryInit() {
    await batteryLoadDb();

    const tbody = s4Qs("#batteriesTable tbody");
    if (!tbody) return;

    const firstRow = s4Qs("tr", tbody);
    if (!firstRow) return;

    STEP4.templates.battery = firstRow.cloneNode(true);
    tbody.innerHTML = "";

    STEP4.state.battery.lastInverterKey = batteryInverterContextKey();

    const saved = batteryLoadRows();
    if (saved.length) {
      saved.forEach(data => batteryAddRow(data));
    } else {
      batteryAddRow();
    }

    ensureBatteryPortal();
    bindBatteryComboGlobalsOnce();
    batteryWatchInverterContext();
    batteryRenderSuggestions();
    batterySaveRows();
  }

  function batterySync() {
    const row = s4Qs("#batteriesTable tbody tr");
    if (!row || STEP4.state.battery.isPicking) return;

    const currentKey = batteryInverterContextKey();
    if (currentKey !== STEP4.state.battery.lastInverterKey) {
      STEP4.state.battery.lastInverterKey = currentKey;
      batteryReloadByInverter();
      return;
    }

    if (!batteryShouldShowByInverter()) {
      batteryClearDetails(row);
      batteryRenderSuggestions();
      batterySaveRows();
      return;
    }

    if ((window.step4Mode?.("battery") || "auto") === "auto" && !window.step4Locked?.("battery")) {
      if (row.dataset.batteryManual !== "1" && !STEP4.state.battery.manualOverride) {
        const best = batteryBestSuggestion();
        if (best) {
          batteryApply(row, best);
        } else {
          batteryRenderValidation(row, batteryFind(row) ? batteryCalculateBank(batteryFind(row)) : null);
        }
      } else {
        const selected = batteryFind(row);
        batteryRenderValidation(row, selected ? batteryCalculateBank(selected) : null);
      }
    } else {
      const selected = batteryFind(row);
      batteryRenderValidation(row, selected ? batteryCalculateBank(selected) : null);
    }

    batteryRenderSuggestions();
    batterySaveRows();
  }

  const BatteryModule = {
    key: "battery",
    input: batteryInput,
    field: batteryField,
    list: batteryList,
    loadDb: batteryLoadDb,
    find: batteryFind,
    apply: batteryApply,
    saveRows: batterySaveRows,
    loadRows: batteryLoadRows,
    addRow: batteryAddRow,
    init: batteryInit,
    sync: batterySync,
    calculateBank: batteryCalculateBank,
    validate: batteryValidateCalc,
    score: batteryScore,
    suggestions: batterySuggestions,
    bestSuggestion: batteryBestSuggestion,
    renderSuggestions: batteryRenderSuggestions,
    renderValidation: batteryRenderValidation,
    reloadByInverter: batteryReloadByInverter,
    closeCombos: closeBatteryCombo
  };

  STEP4.modules.battery = BatteryModule;

  window.BATTERY_FIELDS = DETAIL_FIELDS;
  window.batteryInput = batteryInput;
  window.batteryField = batteryField;
  window.batteryList = batteryList;
  window.batteryVal = batteryVal;
  window.batteryBrand = batteryBrand;
  window.batteryModel = batteryModel;
  window.batteryChemistry = batteryChemistry;
  window.batteryVoltageClass = batteryVoltageClass;
  window.batteryNominalV = batteryNominalV;
  window.batteryCapacityAh = batteryCapacityAh;
  window.batteryCapacityKwh = batteryCapacityKwh;
  window.batteryUsableKwh = batteryUsableKwh;
  window.batteryMaxChargeA = batteryMaxChargeA;
  window.batteryMaxDischargeA = batteryMaxDischargeA;
  window.batteryScalable = batteryScalable;
  window.batteryFind = batteryFind;
  window.batteryApply = batteryApply;
  window.batterySaveRows = batterySaveRows;
  window.batteryLoadRows = batteryLoadRows;
  window.batteryAddRow = batteryAddRow;
  window.batteryInit = batteryInit;
  window.batteryCalculateBank = batteryCalculateBank;
  window.batteryValidate = batteryValidateCalc;
  window.batterySuggestions = batterySuggestions;
  window.batteryRenderSuggestions = batteryRenderSuggestions;
  window.batteryRenderValidation = batteryRenderValidation;
  window.batterySync = batterySync;
  window.batteryCloseCombos = closeBatteryCombo;
})();