
(function () {
  "use strict";

  function n(value, fallback = 0) {
    const raw = String(value ?? "")
      .replace(/,/g, "")
      .replace(/[^\d.\-]/g, "")
      .trim();
    const x = Number(raw);
    return Number.isFinite(x) ? x : fallback;
  }

  function t(value, fallback = "-") {
    const s = String(value ?? "").trim();
    return s ? s : fallback;
  }

  function el(id) {
    return document.getElementById(id);
  }

  function setText(id, value, fallback = "-") {
    const node = el(id);
    if (!node) return;
    node.textContent = t(value, fallback);
  }

  function setNum(id, value, digits = 0, fallback = "۰") {
    const node = el(id);
    if (!node) return;
    const x = n(value, NaN);
    node.textContent = Number.isFinite(x) ? x.toFixed(digits) : fallback;
  }

  function setNote(id, value, fallback = "-") {
    const node = el(id);
    if (!node) return;
    node.textContent = t(value, fallback);
  }

  function safeJson(key, fallback = {}) {
    try {
      const parsed = JSON.parse(sessionStorage.getItem(key) || "null");
      return parsed && typeof parsed === "object" ? parsed : fallback;
    } catch (_) {
      return fallback;
    }
  }

  function safeArray(key) {
    try {
      const parsed = JSON.parse(sessionStorage.getItem(key) || "[]");
      return Array.isArray(parsed) ? parsed : [];
    } catch (_) {
      return [];
    }
  }

  function rowInput(row, name) {
    return row?.querySelector(`[data-id="${name}"]`)?.value ?? "";
  }

  function rowField(row, name) {
    return row?.querySelector(`[data-field="${name}"]`)?.textContent ?? "";
  }

  function rows(selector) {
    return Array.from(document.querySelectorAll(selector));
  }

  function getStep2() {
    return safeJson("solar_calc_step2");
  }

  function getStep3Output() {
    return safeJson("solar_calc_step3_output");
  }

  function computePhaseImbalanceFromLoads(l1, l2, l3) {
    const avg = (l1 + l2 + l3) / 3;
    const maxVal = Math.max(l1, l2, l3);

    if (avg <= 0) return 0;
    return ((maxVal - avg) / avg) * 100;
  }

  function getCriticalPhaseFromLoads(l1, l2, l3) {
    const list = [
      { name: "L1", value: l1 },
      { name: "L2", value: l2 },
      { name: "L3", value: l3 }
    ].sort((a, b) => b.value - a.value);

    return list[0].value > 0 ? list[0].name : "-";
  }

  function getStep3() {
    const summary = safeJson("solar_calc_step3_summary");
    const output = getStep3Output();

    const l1 = n(output?.phaseInputs?.L1?.watts, NaN);
    const l2 = n(output?.phaseInputs?.L2?.watts, NaN);
    const l3 = n(output?.phaseInputs?.L3?.watts, NaN);

    const phase1W = Number.isFinite(l1) ? l1 : n(summary.phase1W ?? summary.l1W, 0);
    const phase2W = Number.isFinite(l2) ? l2 : n(summary.phase2W ?? summary.l2W, 0);
    const phase3W = Number.isFinite(l3) ? l3 : n(summary.phase3W ?? summary.l3W, 0);

    const computedImbalance = computePhaseImbalanceFromLoads(phase1W, phase2W, phase3W);
    const computedCriticalPhase = getCriticalPhaseFromLoads(phase1W, phase2W, phase3W);

    return {
      ...summary,
      ...output,
      ...(window.step3Summary || {}),
      phase1W,
      phase2W,
      phase3W,
      l1W: phase1W,
      l2W: phase2W,
      l3W: phase3W,
      phaseImbalance:
        n(
          summary.phaseImbalance ??
          summary.phase_imbalance ??
          summary.phaseImbalancePct,
          NaN
        ) || computedImbalance,
      phaseImbalancePct:
        n(
          summary.phaseImbalancePct ??
          summary.phaseImbalance ??
          summary.phase_imbalance,
          NaN
        ) || computedImbalance,
      criticalPhase:
        t(summary.criticalPhase, "") !== "-"
          ? t(summary.criticalPhase, "-")
          : computedCriticalPhase
    };
  }

  function normalizeSystemType(raw) {
    const v = String(raw ?? "")
      .trim()
      .toLowerCase()
      .replace(/\s+/g, "")
      .replace(/_/g, "")
      .replace(/-/g, "");

    if (!v) return "-";
    if (v.includes("offgrid") || v.includes("آف") || v.includes("مستقل") || v.includes("منفصل")) return "off_grid";
    if (v.includes("ongrid") || v.includes("gridtie") || v.includes("آنگرید") || v.includes("متصل")) return "on_grid";
    if (v.includes("hybrid") || v.includes("هیبرید") || v.includes("هایبرید")) return "hybrid";
    return raw;
  }

  function normalizeServicePhase(raw) {
    const value = String(raw ?? "").trim().toLowerCase();
    if (value.includes("3") || value.includes("سه") || value.includes("three")) return "سه‌فاز";
    if (value.includes("1") || value.includes("تک") || value.includes("single")) return "تک‌فاز";
    return "-";
  }

  function getSystemType() {
    const step2 = getStep2();
    return normalizeSystemType(
      step2.system_type ||
      step2.systemType ||
      el("system_type")?.textContent ||
      "-"
    );
  }

  function getServicePhase() {
    const step2 = getStep2();
    return normalizeServicePhase(
      step2.service_phase ||
      step2.servicePhase ||
      el("service_phase")?.textContent ||
      "-"
    );
  }

  function getStep3ItemsCount() {
    const step3Items = safeArray("solar_calc_step3_items");
    if (step3Items.length) return step3Items.length;

    const step3Output = getStep3Output();
    if (Array.isArray(step3Output?.items) && step3Output.items.length) return step3Output.items.length;

    return Array.isArray(window.items) ? window.items.length : 0;
  }

  function getDeviceStats() {
    const step3 = getStep3();

    const totalPowerW =
      n(el("sumW")?.textContent, 0) ||
      n(step3.sumW || step3.totalPowerW || step3.total_power || step3.connectedLoadW, 0);

    const dayHours =
      n(el("dayHours")?.textContent, 0) ||
      n(step3.dayHours || step3.day_hours, 0);

    const nightHours =
      n(el("nightHours")?.textContent, 0) ||
      n(step3.nightHours || step3.night_hours, 0);

    const dailyEnergyWh =
      n(el("sumWh")?.textContent, 0) ||
      n(step3.sumWh || step3.dailyWh || step3.totalDailyWh || step3.dailyEnergyWh, 0);

    const deviceCount = getStep3ItemsCount();

    return {
      totalPowerW,
      dayHours,
      nightHours,
      totalHours: dayHours + nightHours,
      dailyEnergyWh,
      deviceCount
    };
  }

  function getPhaseLoads() {
    const step3 = getStep3();
    const out = getStep3Output();

    const l1 =
      n(out?.phaseInputs?.L1?.watts, 0) ||
      n(step3.phase1W || step3.l1W || step3.L1 || step3.phaseL1, 0) ||
      n(el("phaseL1W")?.textContent, 0) ||
      n(el("l1_power")?.textContent, 0);

    const l2 =
      n(out?.phaseInputs?.L2?.watts, 0) ||
      n(step3.phase2W || step3.l2W || step3.L2 || step3.phaseL2, 0) ||
      n(el("phaseL2W")?.textContent, 0) ||
      n(el("l2_power")?.textContent, 0);

    const l3 =
      n(out?.phaseInputs?.L3?.watts, 0) ||
      n(step3.phase3W || step3.l3W || step3.L3 || step3.phaseL3, 0) ||
      n(el("phaseL3W")?.textContent, 0) ||
      n(el("l3_power")?.textContent, 0);

    return { l1, l2, l3 };
  }

  function getPhaseImbalance(servicePhase) {
    const step3 = getStep3();
    const direct = n(
      step3.phaseImbalance ||
      step3.phase_imbalance ||
      step3.phaseImbalancePct,
      NaN
    );

    if (Number.isFinite(direct)) return direct;
    if (servicePhase !== "سه‌فاز") return 0;

    const { l1, l2, l3 } = getPhaseLoads();
    return computePhaseImbalanceFromLoads(l1, l2, l3);
  }

  function getCriticalPhase(servicePhase) {
    if (servicePhase !== "سه‌فاز") return "-";

    const step3 = getStep3();
    const direct = t(step3.criticalPhase, "-");
    if (direct !== "-") return direct;

    const { l1, l2, l3 } = getPhaseLoads();
    return getCriticalPhaseFromLoads(l1, l2, l3);
  }

  function getPeakStats(servicePhase) {
    const step3 = getStep3();

    return {
      peakPowerW: n(step3.peakW || step3.peak_power || step3.peakPowerW || el("peakW")?.textContent, 0),
      diversityFactor: n(step3.diversityFactor || step3.diversity_factor || step3.coincidenceFactor, 0),
      phaseImbalance: getPhaseImbalance(servicePhase),
      criticalPhase: getCriticalPhase(servicePhase)
    };
  }

  function getPanelSummary() {
    const panelRows = rows("#panelTable tbody tr");

    if (!panelRows.length) {
      return {
        choice: "-",
        count: 0,
        ns: 0,
        np: 0,
        powerW: 0,
        label: "-",
        totalPowerW: 0
      };
    }

    let totalCount = 0;
    let totalPowerW = 0;
    let firstNs = 0;
    let firstNp = 0;
    let firstPowerW = 0;
    let firstLabel = "-";
    const parts = [];

    panelRows.forEach((row, index) => {
      const countRaw = n(rowInput(row, "panel_count"), 0);
      const ns = n(rowInput(row, "panel_Ns"), 0);
      const np = n(rowInput(row, "panel_Np"), 0);
      const brand = t(rowInput(row, "Panelbrand"), "");
      const series = t(rowInput(row, "panel_series"), "");
      const model = t(rowInput(row, "panel_model"), "");
      const powerW = n(rowInput(row, "panel_power"), 0);

      const count = countRaw || (ns > 0 && np > 0 ? ns * np : 0);
      const label = [brand, series, model].filter(Boolean).join(" / ");

      if (label) {
        parts.push(
          `${count > 0 ? count : 1} × ${powerW > 0 ? `${powerW} W ` : ""}${label}`.replace(/\s+/g, " ").trim()
        );
      }

      totalCount += count;
      totalPowerW += count * powerW;

      if (index === 0) {
        firstNs = ns;
        firstNp = np;
        firstPowerW = powerW;
        firstLabel = label || "-";
      }
    });

    return {
      choice: parts.length ? parts.join(" | ") : "-",
      count: totalCount,
      ns: firstNs,
      np: firstNp,
      powerW: firstPowerW,
      label: firstLabel,
      totalPowerW
    };
  }

  function getInverterSummary() {
    const inverterRows = rows("#invertersTable tbody tr");

    if (!inverterRows.length) {
      return {
        choice: "-",
        count: 0,
        powerW: 0,
        label: "-",
        type: "-",
        phase: "-",
        dcVoltage: 0,
        totalPowerW: 0
      };
    }

    let totalCount = 0;
    let totalPowerW = 0;
    let dcVoltage = 0;
    let firstLabel = "-";
    let firstType = "-";
    let firstPhase = "-";
    let firstPowerW = 0;
    const parts = [];

    inverterRows.forEach((row, index) => {
      const count = n(rowInput(row, "inv_count"), 0) || 1;
      const brand = t(rowInput(row, "inv_brand"), "");
      const series = t(rowInput(row, "inv_series"), "");
      const model = t(rowInput(row, "inv_model"), "");
      const powerW = n(rowInput(row, "inv_power"), 0);
      const type = t(rowInput(row, "inv_type"), "");
      const phase = t(rowInput(row, "inv_phase"), "");
      const label = [brand, series, model].filter(Boolean).join(" / ");

      if (label) {
        parts.push(
          `${count} × ${label}${powerW > 0 ? ` ${powerW} W` : ""}${type ? ` ${type}` : ""}`
        );
      }

      totalCount += count;
      totalPowerW += count * powerW;

      const rowDcVoltage =
        n(rowField(row, "inv_Battery_Nominal_V"), 0) ||
        n(rowField(row, "inv_Battery_Vmin"), 0);

      if (!dcVoltage && rowDcVoltage > 0) {
        dcVoltage = rowDcVoltage;
      }

      if (index === 0) {
        firstLabel = label || "-";
        firstType = type || "-";
        firstPhase = phase || "-";
        firstPowerW = powerW || 0;
      }
    });

    return {
      choice: parts.length ? parts.join(" | ") : "-",
      count: totalCount,
      powerW: firstPowerW,
      label: firstLabel,
      type: firstType,
      phase: firstPhase,
      dcVoltage,
      totalPowerW
    };
  }

  function getBatterySummary() {
    const batteryRows = rows("#batteriesTable tbody tr");

    if (!batteryRows.length) {
      return {
        choice: "-",
        count: 0,
        label: "-",
        chemistry: "-",
        nominalV: 0,
        capacityAh: 0
      };
    }

    let totalCount = 0;
    let firstLabel = "-";
    let firstChemistry = "-";
    let firstNominalV = 0;
    let firstCapacityAh = 0;
    const parts = [];

    batteryRows.forEach((row, index) => {
      const count = n(rowInput(row, "bat_count"), 0) || 1;
      const brand = t(rowInput(row, "bat_brand"), "");
      const model = t(rowInput(row, "bat_model"), "");
      const chemistry = t(rowInput(row, "bat_chemistry"), "");
      const nominalV = n(rowInput(row, "bat_nominalVoltage_V"), 0);
      const capacityAh = n(rowInput(row, "bat_capacity_Ah"), 0);

      const label = [brand, model].filter(Boolean).join(" / ");
      const meta = [
        chemistry,
        nominalV > 0 ? `${nominalV} V` : "",
        capacityAh > 0 ? `${capacityAh} Ah` : ""
      ].filter(Boolean).join(" - ");

      if (label) {
        parts.push(`${count} × ${label}${meta ? ` (${meta})` : ""}`);
      }

      totalCount += count;

      if (index === 0) {
        firstLabel = label || "-";
        firstChemistry = chemistry || "-";
        firstNominalV = nominalV || 0;
        firstCapacityAh = capacityAh || 0;
      }
    });

    return {
      choice: parts.length ? parts.join(" | ") : "-",
      count: totalCount,
      label: firstLabel,
      chemistry: firstChemistry,
      nominalV: firstNominalV,
      capacityAh: firstCapacityAh
    };
  }

  function getDcVoltage(inverter, battery) {
    if (battery.nominalV > 0) return battery.nominalV;
    if (inverter.dcVoltage > 0) return inverter.dcVoltage;

    const step2 = getStep2();
    return n(step2.dc_voltage || step2.dcVoltage || step2.system_dc_voltage, 0);
  }

  function getTotalCurrent(totalPowerW, dcVoltage, servicePhase, systemType) {
    const step2 = getStep2();

    const acVoltage =
      n(step2.ac_voltage || step2.acVoltage || step2.grid_voltage || step2.gridVoltage, 0) ||
      230;

    const powerFactor =
      n(step2.power_factor || step2.powerFactor, 1) || 1;

    if (!(totalPowerW > 0)) {
      return { value: 0, formula: "-", mode: "none" };
    }

    if (systemType === "off_grid" || systemType === "hybrid") {
      if (dcVoltage > 0) {
        return {
          value: totalPowerW / dcVoltage,
          formula: `I = P / V = ${totalPowerW.toFixed(0)} / ${dcVoltage.toFixed(0)}`,
          mode: "dc"
        };
      }
      return { value: 0, formula: "ولتاژ DC موجود نیست", mode: "dc" };
    }

    if (servicePhase === "سه‌فاز") {
      return {
        value: totalPowerW / (Math.sqrt(3) * acVoltage * powerFactor),
        formula: `I = P / (√3 × V × PF) = ${totalPowerW.toFixed(0)} / (1.732 × ${acVoltage} × ${powerFactor})`,
        mode: "ac_3p"
      };
    }

    return {
      value: totalPowerW / (acVoltage * powerFactor),
      formula: `I = P / (V × PF) = ${totalPowerW.toFixed(0)} / (${acVoltage} × ${powerFactor})`,
      mode: "ac_1p"
    };
  }

  function buildNotes(data) {
    const {
      systemType,
      servicePhase,
      deviceStats,
      peakStats,
      panel,
      inverter,
      battery,
      dcVoltage,
      totalCurrentInfo,
      phaseImbalance,
      criticalPhase
    } = data;

    return {
      systemType:
        systemType !== "-"
          ? `${systemType} با ورودی ${servicePhase}`
          : "نوع سیستم از مرحله قبل خوانده شده است.",

      totalPower:
        deviceStats.totalPowerW > 0
          ? "این مقدار از فیلد «توان کل (W)» خوانده شده است."
          : "از بارهای ثبت‌شده محاسبه شده است.",

      totalHours:
        (deviceStats.dayHours > 0 || deviceStats.nightHours > 0)
          ? `از جمع ساعات مصرف روز و شب به دست آمده است: ${deviceStats.dayHours.toFixed(0)} + ${deviceStats.nightHours.toFixed(0)}`
          : "از ساعات مصرف دستگاه‌ها به دست آمده است.",

      dailyEnergy:
        deviceStats.dailyEnergyWh > 0
          ? `از کارت «انرژی کل (Wh)» خوانده شده است: ${deviceStats.dailyEnergyWh.toFixed(0)} Wh`
          : "از مجموع مصرف روزانه محاسبه شده است.",

      systemKwp:
        panel.totalPowerW > 0
          ? `از تعداد پنل در توان واحد پنل به دست آمده است: ${panel.count} × ${panel.powerW} W`
          : "از مجموع توان پنل‌ها پر می‌شود.",

      dcVoltage:
        battery.nominalV > 0
          ? `از ولتاژ نامی باتری انتخابی گرفته شده است: ${battery.nominalV}V`
          : inverter.dcVoltage > 0
            ? `از ولتاژ باتری/سیستم اینورتر گرفته شده است: ${inverter.dcVoltage}V`
            : "از تنظیمات سیستم DC خوانده شده است.",

      peakPower:
        peakStats.peakPowerW > 0
          ? `مبنای اصلی انتخاب اینورتر = ${peakStats.peakPowerW.toFixed(0)}W`
          : "مبنای انتخاب اینورتر",

      totalCurrent:
        totalCurrentInfo.value > 0
          ? `از فرمول ${totalCurrentInfo.formula} محاسبه شده است.`
          : "بر اساس نوع سیستم و فاز محاسبه می‌شود.",

      diversityFactor:
        peakStats.diversityFactor > 0
          ? `ضریب همزمانی فعلی = ${peakStats.diversityFactor.toFixed(2)}`
          : "0 تا 1",

      deviceCount:
        deviceStats.deviceCount > 0
          ? `این مقدار مستقیم از خروجی مرحله 3 خوانده شده است: ${deviceStats.deviceCount}`
          : "تعداد کل آیتم‌ها از مرحله 3 خوانده می‌شود.",

      phaseImbalance:
        servicePhase === "سه‌فاز"
          ? (phaseImbalance > 0
              ? `از بار فازهای سه‌فاز/خروجی مرحله 3 محاسبه شده است: ${phaseImbalance.toFixed(2)}٪`
              : "از مرحله 3 یا جدول فازها خوانده می‌شود.")
          : "برای سیستم تک‌فاز عملاً معنادار نیست.",

      criticalPhase:
        servicePhase === "سه‌فاز"
          ? (criticalPhase !== "-" ? `از جدول فازها گرفته شده و بیشترین بار روی ${criticalPhase} است.` : "از جدول فازها خوانده می‌شود.")
          : "در تک‌فاز فقط یک فاز فعال است.",

      panelChoice:
        panel.choice !== "-"
          ? `از جدول پنل‌ها خوانده شده است. تعداد کل = ${panel.count}، چیدمان رشته = Ns:${panel.ns} / Np:${panel.np}`
          : "از جدول پنل‌ها خوانده می‌شود.",

      inverterChoice:
        inverter.choice !== "-"
          ? `از جدول اینورترها خوانده شده است. تعداد کل = ${inverter.count}، نوع = ${inverter.type}، فاز = ${inverter.phase}`
          : "از جدول اینورترها خوانده می‌شود.",

      batteryChoice:
        battery.choice !== "-"
          ? `از جدول باتری‌ها خوانده شده است. تعداد کل = ${battery.count}، شیمی = ${battery.chemistry}، ولتاژ = ${battery.nominalV || 0}V`
          : "از جدول باتری‌ها خوانده می‌شود."
    };
  }

  function renderSummaryTableExact() {
    const systemType = getSystemType();
    const servicePhase = getServicePhase();
    const deviceStats = getDeviceStats();
    const panel = getPanelSummary();
    const inverter = getInverterSummary();
    const battery = getBatterySummary();
    const dcVoltage = getDcVoltage(inverter, battery);
    const totalCurrentInfo = getTotalCurrent(
      deviceStats.totalPowerW,
      dcVoltage,
      servicePhase,
      systemType
    );
    const peakStats = getPeakStats(servicePhase);
    const phaseImbalance = peakStats.phaseImbalance;
    const criticalPhase = peakStats.criticalPhase;

    setText("sum_system_type", systemType);
    setText("sum_system_phase_unit", servicePhase);

    setNum("sum_total_power", deviceStats.totalPowerW, 0, "۰");
    setNum("sum_total_hours", deviceStats.totalHours, 2, "۰.۰۰");
    setNum("sum_daily_energy", deviceStats.dailyEnergyWh / 1000, 3, "۰.۰۰۰");
    setNum("sum_system_kwp", panel.totalPowerW / 1000, 3, "۰.۰۰۰");
    setNum("sum_dc_voltage", dcVoltage, 0, "۰");
    setNum("sum_peak_power", peakStats.peakPowerW, 0, "۰");
    setNum("sum_total_current", totalCurrentInfo.value, 3, "۰.۰۰۰");
    setNum("sum_diversity_factor", peakStats.diversityFactor, 2, "۰.۰۰");
    setNum("sum_device_count", deviceStats.deviceCount, 0, "۰");
    setNum("sum_phase_imbalance", phaseImbalance, 2, "۰.۰۰");
    setText("sum_critical_phase", criticalPhase);

    setText("sum_panel_choice", panel.choice);
    setText("sum_inverter_choice", inverter.choice);
    setText("sum_battery_choice", battery.choice);

    const notes = buildNotes({
      systemType,
      servicePhase,
      deviceStats,
      peakStats,
      panel,
      inverter,
      battery,
      dcVoltage,
      totalCurrentInfo,
      phaseImbalance,
      criticalPhase
    });

    setNote("sum_system_type_note", notes.systemType);
    setNote("sum_total_power_note", notes.totalPower);
    setNote("sum_total_hours_note", notes.totalHours);
    setNote("sum_daily_energy_note", notes.dailyEnergy);
    setNote("sum_system_kwp_note", notes.systemKwp);
    setNote("sum_dc_voltage_note", notes.dcVoltage);
    setNote("sum_peak_power_note", notes.peakPower);
    setNote("sum_total_current_note", notes.totalCurrent);
    setNote("sum_diversity_factor_note", notes.diversityFactor);
    setNote("sum_device_count_note", notes.deviceCount);
    setNote("sum_phase_imbalance_note", notes.phaseImbalance);
    setNote("sum_critical_phase_note", notes.criticalPhase);
    setNote("sum_panel_choice_note", notes.panelChoice);
    setNote("sum_inverter_choice_note", notes.inverterChoice);
    setNote("sum_battery_choice_note", notes.batteryChoice);

    const hint = el("summaryHint");
    if (hint) {
      const now = new Date();
      hint.textContent = `به‌روزرسانی خودکار • ${now.getHours().toString().padStart(2, "0")}:${now.getMinutes().toString().padStart(2, "0")}`;
    }
  }

  function bindSummaryExactAutoRefresh() {
    [
      "#panelTable",
      "#invertersTable",
      "#batteriesTable",
      "#loadsTable",
      "#devicesTable",
      "#appliancesTable",
      "#tableDevices"
    ].forEach((selector) => {
      const node = document.querySelector(selector);
      if (!node) return;
      node.addEventListener("input", renderSummaryTableExact);
      node.addEventListener("change", renderSummaryTableExact);
    });

    [
      "#panelTable tbody",
      "#invertersTable tbody",
      "#batteriesTable tbody"
    ].forEach((selector) => {
      const node = document.querySelector(selector);
      if (!node || typeof MutationObserver === "undefined") return;

      const observer = new MutationObserver(() => {
        renderSummaryTableExact();
      });

      observer.observe(node, {
        childList: true,
        subtree: true,
        characterData: true,
        attributes: true
      });
    });

    window.addEventListener("step4:panel-changed", renderSummaryTableExact);
    window.addEventListener("step4:inverter-changed", renderSummaryTableExact);
    window.addEventListener("step4:battery-changed", renderSummaryTableExact);

    setInterval(renderSummaryTableExact, 1000);
  }

  document.addEventListener("DOMContentLoaded", () => {
    renderSummaryTableExact();
    bindSummaryExactAutoRefresh();
    window.renderSummaryTableExact = renderSummaryTableExact;
  });
})();