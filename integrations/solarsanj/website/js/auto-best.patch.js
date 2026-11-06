/* =========================================================
file: js/auto-best.patch.js
after: inv.code.js, batt.code.js
========================================================= */
(function () {
  "use strict";

  window.STEP4 = window.STEP4 || {};
  STEP4.modules = STEP4.modules || {};
  STEP4.state = STEP4.state || {};
  STEP4.perf = STEP4.perf || {};
  STEP4.autoBest = STEP4.autoBest || {};

  if (STEP4.autoBest._installed) return;
  STEP4.autoBest._installed = true;

  function num(value, fallback = 0) {
    if (typeof window.s4Num === "function") {
      return window.s4Num(value, fallback);
    }

    const n = Number(value);
    return Number.isFinite(n) ? n : fallback;
  }

  function isFn(value) {
    return typeof value === "function";
  }

  function safeCall(fn, ctx, ...args) {
    if (!isFn(fn)) return undefined;

    try {
      return fn.apply(ctx || null, args);
    } catch (error) {
      console.error("AUTO BEST PATCH ERROR:", error);
      return undefined;
    }
  }

  function uniqBy(list, getKey, limit = Infinity) {
    const out = [];
    const seen = new Set();

    for (const item of Array.isArray(list) ? list : []) {
      if (!item) continue;

      const key = getKey(item);
      if (seen.has(key)) continue;

      seen.add(key);
      out.push(item);

      if (out.length >= limit) break;
    }

    return out;
  }

  function statusRank(validation) {
    const errors = validation?.errors?.length || 0;
    const warnings = validation?.warnings?.length || 0;

    if (errors === 0 && warnings === 0) return 0;
    if (errors === 0) return 1;
    return 2;
  }

  function firstRow(selector) {
    return document.querySelector(`${selector} tbody tr`);
  }

  function step4Mode(name, fallback = "auto") {
    return isFn(window.step4Mode)
      ? window.step4Mode(name)
      : STEP4.state?.modes?.[name] || fallback;
  }

  function step4Locked(name) {
    return isFn(window.step4Locked)
      ? !!window.step4Locked(name)
      : !!STEP4.state?.locks?.[name];
  }

  function getInverterModule() {
    return STEP4.modules?.inverter || null;
  }

  function getBatteryModule() {
    return STEP4.modules?.battery || null;
  }

  function currentInverterRow() {
    return firstRow("#invertersTable");
  }

  function currentBatteryRow() {
    const mod = getBatteryModule();

    if (mod && isFn(mod.firstRow)) {
      return safeCall(mod.firstRow, mod) || firstRow("#batteriesTable");
    }

    return firstRow("#batteriesTable");
  }

  function getBatteryNominalV(mod, battery) {
    if (!battery) return 0;

    if (mod && isFn(mod.nominalV)) {
      return num(safeCall(mod.nominalV, mod, battery), 0);
    }

    return num(
      battery?.nominalV ??
      battery?.nominal_v ??
      battery?.NominalV ??
      battery?.nominalVoltage ??
      battery?.NominalVoltage ??
      battery?.Voltage_V ??
      battery?.Voltage ??
      battery?.voltage ??
      battery?.batteryVoltage ??
      battery?.vnom,
      0
    );
  }

  function getBatteryCapacityAh(mod, battery) {
    if (!battery) return 0;

    if (mod && isFn(mod.capacityAh)) {
      return num(safeCall(mod.capacityAh, mod, battery), 0);
    }

    return num(
      battery?.capacityAh ??
      battery?.capacity_ah ??
      battery?.Capacity_Ah ??
      battery?.CapacityAh ??
      battery?.Ah ??
      battery?.ah,
      0
    );
  }

  function getBatteryIdentity(mod, battery) {
    if (mod && isFn(mod.identity)) {
      return safeCall(mod.identity, mod, battery);
    }

    return [
      battery?.Brand || "",
      battery?.Series || "",
      battery?.Model || "",
      getBatteryNominalV(mod, battery),
      getBatteryCapacityAh(mod, battery)
    ].join("|");
  }

  function rankInverterItem(item) {
    const validation = item?.validation || { errors: [], warnings: [] };
    const metrics = item?.metrics || {};
    const rules = STEP4.rules?.inverter || {};

    const requiredW = num(metrics.requiredW, 0);
    const totalAcW = num(metrics.totalAcW, 0);
    const dcAcRatio = num(metrics.dcAcRatio, 0);
    const ideal = num(rules.dcAcIdeal, 1.05);
    const count = Math.max(1, num(metrics.count, 1));

    return {
      status: statusRank(validation),
      errors: validation.errors.length,
      warnings: validation.warnings.length,
      powerGap: Math.abs(totalAcW - requiredW),
      ratioGap: Math.abs(dcAcRatio - ideal),
      count
    };
  }

  function compareInverterItems(a, b) {
    const ra = rankInverterItem(a);
    const rb = rankInverterItem(b);

    if (ra.status !== rb.status) return ra.status - rb.status;
    if (ra.errors !== rb.errors) return ra.errors - rb.errors;
    if (ra.warnings !== rb.warnings) return ra.warnings - rb.warnings;
    if (ra.powerGap !== rb.powerGap) return ra.powerGap - rb.powerGap;
    if (ra.ratioGap !== rb.ratioGap) return ra.ratioGap - rb.ratioGap;
    if (ra.count !== rb.count) return ra.count - rb.count;

    return num(a?.score, Number.MAX_SAFE_INTEGER) - num(b?.score, Number.MAX_SAFE_INTEGER);
  }

  function rankBatteryItem(item) {
    const validation = item?.validation || { errors: [], warnings: [] };
    const calc = item?.calc || {};
    const rules = STEP4.rules?.battery || {};

    const usable = num(calc.totalUsableKwh, 0);
    const need = num(calc?.demand?.requiredKwh, 0);
    const usableGap = Math.abs(usable - need);

    const cRate = num(calc.cRate, 0);
    const preferredCRate = num(rules.preferredCRate, 0.5);

    const count = Math.max(1, num(calc.totalCount, 1));
    const voltageGap = Math.abs(
      num(calc.bankVoltage, 0) - num(calc?.inverter?.batteryNominalV, 0)
    );

    return {
      status: statusRank(validation),
      errors: validation.errors.length,
      warnings: validation.warnings.length,
      usableGap,
      voltageGap,
      cRateGap: Math.abs(cRate - preferredCRate),
      count
    };
  }

  function compareBatteryItems(a, b) {
    const ra = rankBatteryItem(a);
    const rb = rankBatteryItem(b);

    if (ra.status !== rb.status) return ra.status - rb.status;
    if (ra.errors !== rb.errors) return ra.errors - rb.errors;
    if (ra.warnings !== rb.warnings) return ra.warnings - rb.warnings;
    if (ra.usableGap !== rb.usableGap) return ra.usableGap - rb.usableGap;
    if (ra.voltageGap !== rb.voltageGap) return ra.voltageGap - rb.voltageGap;
    if (ra.cRateGap !== rb.cRateGap) return ra.cRateGap - rb.cRateGap;
    if (ra.count !== rb.count) return ra.count - rb.count;

    return num(a?.score, Number.MAX_SAFE_INTEGER) - num(b?.score, Number.MAX_SAFE_INTEGER);
  }

  function buildInverterSuggestions(mod, limit = 3) {
    let list = [...(STEP4.db?.inverters || [])];

    const type = safeCall(window.inverterSystemType, window);
    const phase = safeCall(window.inverterSystemPhase, window);

    if (type) {
      list = list.filter(inv => String(inv?.Type || "") === String(type));
    }

    if (phase) {
      list = list.filter(inv => String(inv?.Phase || "") === String(phase));
    }

    const items = list
      .filter(inv => num(inv?.Power_W, 0) > 0)
      .map(inv => {
        const validation = safeCall(window.inverterValidate, window, inv) || {
          errors: [],
          warnings: [],
          metrics: {}
        };

        return {
          inv,
          validation,
          metrics: validation.metrics || {},
          score: safeCall(window.inverterScore, window, inv) || Number.MAX_SAFE_INTEGER
        };
      })
      .sort(compareInverterItems);

    if (!items.length) return [];

    const perfect = items.find(item =>
      (item.validation?.errors?.length || 0) === 0 &&
      (item.validation?.warnings?.length || 0) === 0
    );

    const warnOnly = items.find(item =>
      (item.validation?.errors?.length || 0) === 0 &&
      (item.validation?.warnings?.length || 0) > 0
    );

    const leastCount = [...items].sort((a, b) =>
      num(a?.metrics?.count, 999999) - num(b?.metrics?.count, 999999)
    )[0];

    return uniqBy(
      [perfect, warnOnly, leastCount, ...items],
      item => [
        item?.inv?.Brand || "",
        item?.inv?.Series || "",
        item?.inv?.Model || "",
        item?.inv?.Power_W || "",
        item?.inv?.Type || "",
        item?.inv?.Phase || ""
      ].join("|"),
      Math.max(1, limit)
    );
  }

  function buildBatterySuggestions(mod, limit = 3) {
    const items = [...(STEP4.db?.batteries || [])]
      .filter(battery => {
        const nominalV = getBatteryNominalV(mod, battery);
        const capacityAh = getBatteryCapacityAh(mod, battery);
        return nominalV > 0 && capacityAh > 0;
      })
      .map(battery => {
        const calc = isFn(mod?.calculateBank)
          ? safeCall(mod.calculateBank, mod, battery)
          : null;

        const validation =
          calc && isFn(mod?.validate)
            ? safeCall(mod.validate, mod, calc) || { errors: [], warnings: [] }
            : { errors: ["missing-calc"], warnings: [] };

        const score = isFn(mod?.score)
          ? safeCall(mod.score, mod, battery)
          : Number.MAX_SAFE_INTEGER;

        return {
          battery,
          calc,
          validation,
          score: num(score, Number.MAX_SAFE_INTEGER)
        };
      })
      .filter(item => item.calc)
      .sort(compareBatteryItems);

    if (!items.length) return [];

    const perfect = items.find(item =>
      (item.validation?.errors?.length || 0) === 0 &&
      (item.validation?.warnings?.length || 0) === 0
    );

    const warnOnly = items.find(item =>
      (item.validation?.errors?.length || 0) === 0 &&
      (item.validation?.warnings?.length || 0) > 0
    );

    const leastCount = [...items].sort((a, b) =>
      num(a?.calc?.totalCount, 999999) - num(b?.calc?.totalCount, 999999)
    )[0];

    return uniqBy(
      [perfect, warnOnly, leastCount, ...items],
      item => getBatteryIdentity(mod, item.battery),
      Math.max(1, limit)
    );
  }

  function patchInverterModule() {
    const mod = getInverterModule();
    if (!mod || mod._autoBestPatched) return;

    mod._autoBestPatched = true;
    mod.rankSuggestionItem = rankInverterItem;
    mod.compareSuggestionItems = compareInverterItems;

    mod.suggestions = function suggestions(limit = 3) {
      return buildInverterSuggestions(this, limit);
    };

    mod.bestSuggestion = function bestSuggestion() {
      return this.suggestions(1)[0]?.inv || null;
    };

    mod.refreshSuggestion = function refreshSuggestion() {
      const row = currentInverterRow();
      if (!row) return;

      if (step4Mode("inverter") !== "auto" || step4Locked("inverter")) return;
      if (STEP4.state?.inverter?.userTouched) return;

      const currentInv = safeCall(window.inverterFind, window, row);
      const currentValidation = currentInv
        ? safeCall(window.inverterValidate, window, currentInv) || { errors: [], warnings: [] }
        : { errors: ["missing"], warnings: [] };

      const bestInv = this.bestSuggestion();

      if (!bestInv) {
        safeCall(window.inverterRenderSuggestions, window);
        return;
      }

      if (!currentInv || statusRank(currentValidation) > 0) {
        safeCall(window.inverterApply, window, row, bestInv);
        return;
      }

      const bestValidation =
        safeCall(window.inverterValidate, window, bestInv) || { errors: [], warnings: [] };

      if (statusRank(bestValidation) < statusRank(currentValidation)) {
        safeCall(window.inverterApply, window, row, bestInv);
      } else {
        safeCall(window.inverterRenderValidation, window, row, currentInv);
        safeCall(window.inverterRenderSuggestions, window);
      }
    };

    mod.sync = function sync(reason) {
      const row = currentInverterRow();
      if (!row) return;

      if (
        step4Mode("inverter") === "auto" &&
        !step4Locked("inverter") &&
        !STEP4.state?.inverter?.userTouched
      ) {
        this.refreshSuggestion();
      } else {
        const inv = safeCall(window.inverterFind, window, row);

        if (inv) {
          safeCall(window.inverterRenderValidation, window, row, inv);
        } else {
          safeCall(window.inverterRenderValidation, window, row, null);
        }

        safeCall(window.inverterRenderSuggestions, window);
      }
    };
  }

  function patchBatteryModule() {
    const mod = getBatteryModule();
    if (!mod || mod._autoBestPatched) return;

    mod._autoBestPatched = true;
    mod.rankSuggestionItem = rankBatteryItem;
    mod.compareSuggestionItems = compareBatteryItems;

    mod.suggestions = function suggestions(limit = 3) {
      return buildBatterySuggestions(this, limit);
    };

    mod.bestSuggestion = function bestSuggestion() {
      return this.suggestions(1)[0]?.battery || null;
    };

    mod.refreshSuggestion = function refreshSuggestion() {
      const row = currentBatteryRow();
      if (!row) return;

      if (step4Mode("battery") !== "auto" || step4Locked("battery")) return;
      if (this.isPicking) return;
      if (row.dataset.batteryManual === "1" || this.manualOverride) return;

      const currentBattery = isFn(this.find) ? safeCall(this.find, this, row) : null;
      const currentCalc =
        currentBattery && isFn(this.calculateBank)
          ? safeCall(this.calculateBank, this, currentBattery)
          : null;

      const currentValidation =
        currentCalc && isFn(this.validate)
          ? safeCall(this.validate, this, currentCalc) || { errors: [], warnings: [] }
          : { errors: ["missing"], warnings: [] };

      const bestBattery = this.bestSuggestion();

      if (!bestBattery) {
        if (isFn(this.renderValidation)) {
          safeCall(this.renderValidation, this, row, currentCalc || null);
        }
        if (isFn(this.renderSuggestions)) {
          safeCall(this.renderSuggestions, this);
        }
        return;
      }

      if (!currentBattery || statusRank(currentValidation) > 0) {
        if (isFn(this.apply)) safeCall(this.apply, this, row, bestBattery);
        return;
      }

      const bestCalc = isFn(this.calculateBank)
        ? safeCall(this.calculateBank, this, bestBattery)
        : null;

      const bestValidation =
        bestCalc && isFn(this.validate)
          ? safeCall(this.validate, this, bestCalc) || { errors: [], warnings: [] }
          : { errors: ["missing"], warnings: [] };

      if (statusRank(bestValidation) < statusRank(currentValidation)) {
        if (isFn(this.apply)) safeCall(this.apply, this, row, bestBattery);
      } else {
        if (isFn(this.renderValidation)) safeCall(this.renderValidation, this, row, currentCalc);
        if (isFn(this.renderSuggestions)) safeCall(this.renderSuggestions, this);
      }
    };

    mod.sync = function sync(reason) {
      const row = currentBatteryRow();
      if (!row) return;

      if (
        step4Mode("battery") === "auto" &&
        !step4Locked("battery") &&
        !this.isPicking &&
        row.dataset.batteryManual !== "1" &&
        !this.manualOverride
      ) {
        this.refreshSuggestion();
      } else {
        const battery = isFn(this.find) ? safeCall(this.find, this, row) : null;

        const calc =
          battery && isFn(this.calculateBank)
            ? safeCall(this.calculateBank, this, battery)
            : null;

        if (isFn(this.renderValidation)) {
          safeCall(this.renderValidation, this, row, calc);
        }

        if (isFn(this.renderSuggestions)) {
          safeCall(this.renderSuggestions, this);
        }
      }
    };
  }

  function boot() {
    patchInverterModule();
    patchBatteryModule();

    const inverter = getInverterModule();
    const battery = getBatteryModule();

    if (inverter && isFn(inverter.sync)) {
      safeCall(inverter.sync, inverter, "auto-best-patch");
    }

    if (battery && isFn(battery.sync)) {
      safeCall(battery.sync, battery, "auto-best-patch");
    }
  }

  STEP4.autoBest.boot = boot;

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot, { once: true });
  } else {
    boot();
  }
})();