/* file: js/design.engine.js */
(function () {
  "use strict";

  const STEP4 = (window.STEP4 = window.STEP4 || {});
  STEP4.rules = STEP4.rules || {};
  STEP4.state = STEP4.state || {};
  STEP4.modules = STEP4.modules || {};

  const DEFAULTS = Object.freeze({
    panel: {
      performanceRatio: 0.82,
      designMargin: 1.15
    },
    inverter: {
      loadSafetyFactor: 1.25,
      dcAcMin: 0.85,
      dcAcIdeal: 1.05,
      dcAcMax: 1.15
    },
    battery: {
      roundTripEfficiency: 0.90,
      inverterEfficiency: 0.92,
      depthOfDischarge: 0.80,
      hybridAutonomyHours: 4,
      offGridAutonomyHours: 8,
      backupSafetyFactor: 1.20
    }
  });

  const MONTH_IDS = Object.freeze({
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
  });

  function toNumber(value, fallback = 0) {
    const normalized = String(value ?? "")
      .replace(/,/g, "")
      .replace(/[^\d.\-]/g, "")
      .trim();

    if (!normalized || normalized === "-" || normalized === "." || normalized === "-.") {
      return fallback;
    }

    const parsed = Number(normalized);
    return Number.isFinite(parsed) ? parsed : fallback;
  }

  function toPositive(value, fallback = 0) {
    const parsed = toNumber(value, fallback);
    return parsed > 0 ? parsed : fallback;
  }

  function toText(value) {
    return String(value ?? "").trim();
  }

  function clamp(value, min, max) {
    return Math.min(max, Math.max(min, value));
  }

  function firstPositive(...values) {
    for (const value of values) {
      const parsed = toNumber(value, 0);
      if (parsed > 0) return parsed;
    }
    return 0;
  }

  function firstText(...values) {
    for (const value of values) {
      const parsed = toText(value);
      if (parsed) return parsed;
    }
    return "";
  }

  function safeJson(storage, key) {
    try {
      const raw = storage?.getItem(key);
      return raw ? JSON.parse(raw) : null;
    } catch (error) {
      console.warn(`[DesignEngine] Cannot read "${key}".`, error);
      return null;
    }
  }

  function readStored(key) {
    return safeJson(sessionStorage, key) || safeJson(localStorage, key) || null;
  }

  function domValue(id) {
    const element = document.getElementById(id);
    return firstText(element?.value, element?.textContent);
  }

  function normalizeSystemType(rawValue) {
    const value = toText(rawValue)
      .toLowerCase()
      .replace(/\s+/g, "")
      .replace(/[\u200c_-]/g, "");

    if (
      value.includes("hybrid") ||
      value.includes("هیبرید") ||
      value.includes("هایبرید")
    ) {
      return "hybrid";
    }

    if (
      value.includes("offgrid") ||
      value.includes("standalone") ||
      value.includes("آفگرید") ||
      value.includes("افگرید") ||
      value.includes("مستقل") ||
      value.includes("منفصل")
    ) {
      return "off_grid";
    }

    if (
      value.includes("ongrid") ||
      value.includes("gridtie") ||
      value.includes("متصل") ||
      value.includes("شبکه")
    ) {
      return "on_grid";
    }

    return "";
  }

  function normalizePhase(rawValue) {
    const value = toText(rawValue)
      .toLowerCase()
      .replace(/\s+/g, "")
      .replace(/\u200c/g, "");

    if (
      value.includes("سه") ||
      value === "3" ||
      value.includes("3p") ||
      value.includes("three")
    ) {
      return "3P";
    }

    if (
      value.includes("تک") ||
      value === "1" ||
      value.includes("1p") ||
      value.includes("single")
    ) {
      return "1P";
    }

    return toText(rawValue);
  }

  function normalizeMonth(rawValue) {
    const value = toText(rawValue)
      .toLowerCase()
      .replace(/\s+/g, "")
      .replace(/\u200c/g, "");

    if (value.includes("farvardin") || value.includes("فرورد")) return "farvardin";
    if (value.includes("ordibehesht") || value.includes("اردی")) return "ordibehesht";
    if (value.includes("khordad") || value.includes("خرد")) return "khordad";
    if (value === "tir" || value === "تیر" || value.includes("tir")) return "tir";
    if (value.includes("mordad") || value.includes("مرد")) return "mordad";
    if (value.includes("shahrivar") || value.includes("شهری")) return "shahrivar";
    if (value.includes("mehr") || value.includes("مهر")) return "mehr";
    if (value.includes("aban") || value.includes("آبا")) return "aban";
    if (value.includes("azar") || value.includes("آذر")) return "azar";
    if (value.includes("dey") || value === "دی") return "dey";
    if (value.includes("bahman") || value.includes("بهم")) return "bahman";
    if (value.includes("esfand") || value.includes("اسف")) return "esfand";
    return "";
  }

  function readRules(overrides = {}) {
    const panel = STEP4.rules.panel || {};
    const inverter = STEP4.rules.inverter || {};
    const battery = STEP4.rules.battery || {};

    return {
      panel: {
        performanceRatio: clamp(
          toNumber(
            overrides.performanceRatio ??
              overrides.pvLossFactor ??
              panel.pvLossFactor ??
              panel.defaultLossFactor,
            DEFAULTS.panel.performanceRatio
          ),
          0.30,
          1
        ),
        designMargin: Math.max(
          1,
          toNumber(
            overrides.designMargin ??
              panel.designMargin ??
              panel.oversizeFactor,
            DEFAULTS.panel.designMargin
          )
        )
      },
      inverter: {
        loadSafetyFactor: Math.max(
          1,
          toNumber(
            overrides.loadSafetyFactor ?? inverter.loadSafetyFactor,
            DEFAULTS.inverter.loadSafetyFactor
          )
        ),
        dcAcMin: toPositive(
          overrides.dcAcMin ?? inverter.dcAcMin ?? inverter.minDcAcRatio,
          DEFAULTS.inverter.dcAcMin
        ),
        dcAcIdeal: toPositive(
          overrides.dcAcIdeal ?? inverter.dcAcIdeal ?? inverter.idealDcAcRatio,
          DEFAULTS.inverter.dcAcIdeal
        ),
        dcAcMax: toPositive(
          overrides.dcAcMax ?? inverter.dcAcMax ?? inverter.maxDcAcRatio,
          DEFAULTS.inverter.dcAcMax
        )
      },
      battery: {
        roundTripEfficiency: clamp(
          toNumber(
            overrides.roundTripEfficiency ??
              battery.defaultRoundTripEfficiency ??
              battery.roundTripEfficiency,
            DEFAULTS.battery.roundTripEfficiency
          ),
          0.50,
          1
        ),
        inverterEfficiency: clamp(
          toNumber(
            overrides.inverterEfficiency ?? battery.inverterEfficiency,
            DEFAULTS.battery.inverterEfficiency
          ),
          0.50,
          1
        ),
        depthOfDischarge: clamp(
          toNumber(
            overrides.depthOfDischarge ??
              overrides.dod ??
              battery.defaultDod ??
              battery.dod,
            DEFAULTS.battery.depthOfDischarge
          ),
          0.10,
          1
        ),
        hybridAutonomyHours: Math.max(
          0,
          toNumber(
            overrides.hybridAutonomyHours ??
              battery.hybridAutonomyHours ??
              battery.defaultAutonomyHours,
            DEFAULTS.battery.hybridAutonomyHours
          )
        ),
        offGridAutonomyHours: Math.max(
          0,
          toNumber(
            overrides.offGridAutonomyHours ??
              battery.offGridAutonomyHours,
            DEFAULTS.battery.offGridAutonomyHours
          )
        ),
        backupSafetyFactor: Math.max(
          1,
          toNumber(
            overrides.backupSafetyFactor ?? battery.backupSafetyFactor,
            DEFAULTS.battery.backupSafetyFactor
          )
        )
      }
    };
  }

  function readStep2() {
    return {
      ...(readStored("solar_calc_step2") || {}),
      ...(readStored("step2") || {}),
      ...(readStored("calculator_step2") || {}),
      ...(window.step2 || {})
    };
  }

  function readStep3() {
    return {
      ...(readStored("solar_calc_step3_output") || {}),
      ...(readStored("solar_calc_step3_summary") || {}),
      ...(window.step3Summary || {})
    };
  }

  function readSelectedMonth(step2) {
    const step4 = readStored("solar_calc_step4") || {};
    const climate = window.step4Climate || {};

    return normalizeMonth(
      firstText(
        STEP4.state.selectedMonth,
        STEP4.state.month,
        step4.selectedMonth,
        step4.month,
        climate.selectedMonth,
        climate.month,
        step2.selectedMonth,
        step2.month,
        step2.bill_month,
        step2.usage_month,
        domValue("selectedMonth"),
        domValue("sumMonth")
      )
    );
  }

  function readPsh(step2, overrides = {}) {
    const explicit = firstPositive(overrides.psh, overrides.peakSunHours);
    if (explicit > 0) return explicit;

    const month = readSelectedMonth(step2);
    const monthId = MONTH_IDS[month];
    const monthlyPsh = monthId ? toNumber(domValue(monthId), 0) : 0;

    if (monthlyPsh > 0) return monthlyPsh;

    return firstPositive(
      window.step4Climate?.annualPSH,
      window.step4Climate?.pshAnnual,
      domValue("sumPSH"),
      STEP4.state.annualPSH,
      5
    );
  }

  function normalizeProfile(profile) {
    return Array.isArray(profile)
      ? profile.map(value => Math.max(0, toNumber(value, 0)))
      : [];
  }

  function readProject(overrides = {}) {
    const step2 = readStep2();
    const step3 = readStep3();

    const dayWh = firstPositive(
      overrides.dayEnergyWh,
      step3.totalDayWh,
      step3.dayEnergyWh,
      step3.dayEnergy,
      step3.day_wh
    );

    const nightWh = firstPositive(
      overrides.nightEnergyWh,
      step3.totalNightWh,
      step3.nightEnergyWh,
      step3.nightEnergy,
      step3.night_wh,
      step3.nightWh
    );

    const explicitDailyWh = firstPositive(
      overrides.dailyEnergyWh,
      step3.totalWh,
      step3.sumWh,
      step3.dailyWh,
      step3.totalDailyWh,
      step3.dailyEnergyWh
    );

    const requestedAutonomyHours = firstPositive(
      overrides.autonomyHours,
      step2.autonomy_hours,
      step2.autonomyHours,
      step2.backup_hours,
      step2.backupHours,
      step3.autonomyHours,
      step3.backupHours,
      STEP4.state.autonomyHours
    );

    const requestedBackupEnergyWh = firstPositive(
      overrides.backupEnergyWh,
      step2.backup_energy_wh,
      step2.backupEnergyWh,
      step3.backupEnergyWh
    );

    const requestedBackupPeakW = firstPositive(
      overrides.backupPeakW,
      step2.backup_peak_w,
      step2.backupPeakW,
      step3.backupPeakW
    );

    return {
      systemType: normalizeSystemType(
        firstText(
          overrides.systemType,
          step2.system_type,
          step2.systemType,
          STEP4.state.systemType,
          domValue("system_type")
        )
      ),
      phase: normalizePhase(
        firstText(
          overrides.phase,
          step2.service_phase,
          step2.servicePhase,
          step2.phase,
          STEP4.state.servicePhase,
          domValue("service_phase")
        )
      ),
      selectedMonth: readSelectedMonth(step2),
      psh: readPsh(step2, overrides),
      requestedAutonomyHours,
      requestedBackupEnergyWh,
      requestedBackupPeakW,
      load: {
        dailyWh: explicitDailyWh > 0 ? explicitDailyWh : dayWh + nightWh,
        dayWh,
        nightWh,
        peakW: firstPositive(
          overrides.peakW,
          step3.peakW,
          step3.peakPowerW,
          step3.peak_power,
          step2.demand_watts,
          step2.demandWatts
        ),
        dayPeakW: firstPositive(overrides.dayPeakW, step3.dayPeakW),
        nightPeakW: firstPositive(overrides.nightPeakW, step3.nightPeakW),
        hourlyProfile: normalizeProfile(
          overrides.hourlyProfile ?? step3.hourlyProfile
        )
      }
    };
  }

  function profileSlotHours(profile) {
    return profile.length ? 24 / profile.length : 0;
  }

  function profileDailyEnergyWh(profile) {
    const slotHours = profileSlotHours(profile);
    return profile.reduce((sum, watts) => sum + (watts * slotHours), 0);
  }

  function worstProfileWindow(profile, hours) {
    const values = normalizeProfile(profile);
    const requestedHours = Math.max(0, toNumber(hours, 0));

    if (!values.length || requestedHours <= 0) {
      return {
        energyWh: 0,
        peakW: 0,
        startIndex: -1,
        slotHours: profileSlotHours(values),
        usedFallback: true
      };
    }

    const slotHours = profileSlotHours(values);
    const dailyEnergyWh = profileDailyEnergyWh(values);
    const fullDays = Math.floor(requestedHours / 24);
    const remainderHours = requestedHours - (fullDays * 24);
    const baseEnergyWh = dailyEnergyWh * fullDays;

    if (remainderHours <= 1e-9) {
      return {
        energyWh: baseEnergyWh,
        peakW: Math.max(...values),
        startIndex: 0,
        slotHours,
        usedFallback: false
      };
    }

    const exactSlots = remainderHours / slotHours;
    const wholeSlots = Math.floor(exactSlots);
    const fractionalSlot = exactSlots - wholeSlots;

    let bestEnergyWh = -1;
    let bestPeakW = 0;
    let bestStartIndex = 0;

    for (let start = 0; start < values.length; start += 1) {
      let energyWh = baseEnergyWh;
      let peakW = 0;

      for (let offset = 0; offset < wholeSlots; offset += 1) {
        const watts = values[(start + offset) % values.length];
        energyWh += watts * slotHours;
        peakW = Math.max(peakW, watts);
      }

      if (fractionalSlot > 1e-9) {
        const watts = values[(start + wholeSlots) % values.length];
        energyWh += watts * slotHours * fractionalSlot;
        peakW = Math.max(peakW, watts);
      }

      if (energyWh > bestEnergyWh) {
        bestEnergyWh = energyWh;
        bestPeakW = peakW;
        bestStartIndex = start;
      }
    }

    return {
      energyWh: Math.max(0, bestEnergyWh),
      peakW: bestPeakW,
      startIndex: bestStartIndex,
      slotHours,
      usedFallback: false
    };
  }

  function resolveStorageStrategy(systemType, overrides = {}) {
    const requested = toText(
      overrides.storageStrategy ?? STEP4.rules.design?.storageStrategy
    ).toLowerCase();

    if (
      requested === "backup_only" ||
      requested === "nightly_shift" ||
      requested === "custom"
    ) {
      return requested;
    }

    return systemType === "off_grid" ? "nightly_shift" : "backup_only";
  }

  function calculateEnergy(project, rules, overrides = {}) {
    const strategy = resolveStorageStrategy(project.systemType, overrides);
    let storedDailyWh = 0;

    if (strategy === "nightly_shift") {
      storedDailyWh = Math.min(project.load.dailyWh, project.load.nightWh);
    } else if (strategy === "custom") {
      storedDailyWh = clamp(
        toNumber(overrides.dailyBatteryThroughputWh, 0),
        0,
        project.load.dailyWh
      );
    }

    const directDailyWh = Math.max(0, project.load.dailyWh - storedDailyWh);
    const sourceEquivalentWh =
      directDailyWh +
      (storedDailyWh > 0
        ? storedDailyWh / rules.battery.roundTripEfficiency
        : 0);

    const requiredPvDcW =
      project.psh > 0 && sourceEquivalentWh > 0
        ? (
            sourceEquivalentWh /
            project.psh /
            rules.panel.performanceRatio
          ) * rules.panel.designMargin
        : 0;

    return {
      strategy,
      dailyLoadWh: project.load.dailyWh,
      directDailyWh,
      storedDailyWh,
      batteryLossWh:
        storedDailyWh > 0
          ? (storedDailyWh / rules.battery.roundTripEfficiency) - storedDailyWh
          : 0,
      sourceEquivalentWh,
      psh: project.psh,
      performanceRatio: rules.panel.performanceRatio,
      designMargin: rules.panel.designMargin,
      requiredPvDcW
    };
  }

  function defaultAutonomyHours(project, rules) {
    if (project.requestedAutonomyHours > 0) {
      return project.requestedAutonomyHours;
    }

    if (project.systemType === "off_grid") {
      return rules.battery.offGridAutonomyHours;
    }

    return rules.battery.hybridAutonomyHours;
  }

  function calculateBattery(project, rules, overrides = {}) {
    const enabled =
      overrides.batteryEnabled === true ||
      project.systemType === "hybrid" ||
      project.systemType === "off_grid";

    if (!enabled) {
      return {
        enabled: false,
        autonomyHours: 0,
        backupAcWh: 0,
        backupPeakW: 0,
        requiredUsableDcWh: 0,
        requiredNominalDcWh: 0,
        requiredDcPowerW: 0,
        usedProfileFallback: false,
        sizingBasis: "none"
      };
    }

    const autonomyHours = Math.max(
      0,
      toNumber(
        overrides.autonomyHours,
        defaultAutonomyHours(project, rules)
      )
    );

    const profileResult = worstProfileWindow(
      project.load.hourlyProfile,
      autonomyHours
    );

    const explicitBackupWh = firstPositive(
      overrides.backupEnergyWh,
      project.requestedBackupEnergyWh
    );

    let backupAcWh = explicitBackupWh;
    let sizingBasis = explicitBackupWh > 0 ? "explicit" : "profile_window";

    if (!(backupAcWh > 0)) {
      backupAcWh = profileResult.energyWh;
    }

    /*
     * Off-grid systems must normally survive the non-solar period.
     * When Step 3 has a real night-energy value, do not size below it.
     */
    if (
      project.systemType === "off_grid" &&
      project.load.nightWh > backupAcWh
    ) {
      backupAcWh = project.load.nightWh;
      sizingBasis = "night_energy";
    }

    if (!(backupAcWh > 0) && project.load.dailyWh > 0) {
      backupAcWh = project.load.dailyWh * (autonomyHours / 24);
      sizingBasis = "daily_average_fallback";
    }

    const backupPeakW = firstPositive(
      overrides.backupPeakW,
      project.requestedBackupPeakW,
      profileResult.peakW,
      project.systemType === "off_grid" ? project.load.peakW : 0,
      project.load.peakW
    );

    const requiredUsableDcWh =
      backupAcWh > 0
        ? (
            backupAcWh /
            rules.battery.inverterEfficiency
          ) * rules.battery.backupSafetyFactor
        : 0;

    const requiredNominalDcWh =
      requiredUsableDcWh > 0
        ? requiredUsableDcWh / rules.battery.depthOfDischarge
        : 0;

    const requiredDcPowerW =
      backupPeakW > 0
        ? (
            backupPeakW /
            rules.battery.inverterEfficiency
          ) * rules.battery.backupSafetyFactor
        : 0;

    return {
      enabled: true,
      autonomyHours,
      backupAcWh,
      backupPeakW,
      requiredUsableDcWh,
      requiredNominalDcWh,
      requiredDcPowerW,
      inverterEfficiency: rules.battery.inverterEfficiency,
      depthOfDischarge: rules.battery.depthOfDischarge,
      backupSafetyFactor: rules.battery.backupSafetyFactor,
      usedProfileFallback: profileResult.usedFallback,
      sizingBasis
    };
  }

  function calculateInverter(project, energy, battery, rules, overrides = {}) {
    const pvDcW = energy.requiredPvDcW;
    const pvAcTargetW = pvDcW > 0 ? pvDcW / rules.inverter.dcAcIdeal : 0;
    const pvAcMinW = pvDcW > 0 ? pvDcW / rules.inverter.dcAcMax : 0;
    const pvAcMaxW = pvDcW > 0 ? pvDcW / rules.inverter.dcAcMin : 0;

    const loadBasedW =
      project.load.peakW > 0
        ? project.load.peakW * rules.inverter.loadSafetyFactor
        : 0;

    const backupRequiredAcW =
      battery.enabled && battery.backupPeakW > 0
        ? battery.backupPeakW * rules.inverter.loadSafetyFactor
        : 0;

    let requiredAcW = 0;
    let recommendedAcW = 0;
    let sizingBasis = "unknown";

    if (project.systemType === "on_grid") {
      requiredAcW = pvAcMinW;
      recommendedAcW = pvAcTargetW;
      sizingBasis = "pv_dc_ac_ratio";
    } else {
      requiredAcW = Math.max(loadBasedW, backupRequiredAcW);
      recommendedAcW = requiredAcW;
      sizingBasis = "peak_load";
    }

    const explicitAcW = toPositive(overrides.requiredInverterAcW, 0);
    if (explicitAcW > 0) {
      requiredAcW = Math.max(requiredAcW, explicitAcW);
      recommendedAcW = Math.max(recommendedAcW, explicitAcW);
      sizingBasis = "explicit_or_load";
    }

    return {
      requiredAcW,
      recommendedAcW,
      sizingBasis,
      loadBasedW,
      backupRequiredAcW,
      pvDcW,
      pvInputRequiredW: pvDcW,
      pvAcTargetW,
      pvAcMinW,
      pvAcMaxW,
      dcAcMin: rules.inverter.dcAcMin,
      dcAcIdeal: rules.inverter.dcAcIdeal,
      dcAcMax: rules.inverter.dcAcMax,
      phase: project.phase,
      systemType: project.systemType
    };
  }

  function calculate(overrides = {}) {
    const rules = readRules(overrides);
    const project = readProject(overrides);
    const energy = calculateEnergy(project, rules, overrides);
    const battery = calculateBattery(project, rules, overrides);
    const inverter = calculateInverter(project, energy, battery, rules, overrides);

    const errors = [];
    const warnings = [];

    if (!project.systemType) {
      errors.push("نوع سیستم مشخص نشده است.");
    }

    if (!(project.load.dailyWh > 0)) {
      errors.push("انرژی مصرف روزانه معتبر نیست.");
    }

    if (!(project.psh > 0)) {
      errors.push("PSH معتبر برای طراحی پنل موجود نیست.");
    }

    if (!(project.load.peakW > 0)) {
      warnings.push("توان پیک معتبر نیست؛ سایز اینورتر ناقص خواهد بود.");
    }

    if (battery.enabled && battery.usedProfileFallback) {
      warnings.push(
        "پروفایل ساعتی کامل موجود نیست؛ بخشی از محاسبه باتری با داده‌های خلاصه انجام شده است."
      );
    }

    const result = {
      version: "2.0.0",
      generatedAt: new Date().toISOString(),
      project,
      rules,
      energy,
      pv: {
        requiredDcW: energy.requiredPvDcW,
        requiredDcKw: energy.requiredPvDcW / 1000
      },
      inverter,
      battery,
      errors,
      warnings,
      valid: errors.length === 0,

      /* Compatibility aliases for existing Step 4 modules/UI. */
      systemType: project.systemType,
      phase: project.phase,
      psh: project.psh,
      arrayEnergyWh: energy.sourceEquivalentWh,
      batteryChargeWhNeeded: energy.batteryLossWh
    };

    STEP4.state.design = result;
    return result;
  }

  function equipmentValue(item, ...keys) {
    for (const key of keys) {
      const value = item?.[key];
      if (value !== undefined && value !== null && toText(value) !== "") {
        return value;
      }
    }
    return null;
  }

  function panelPowerW(panel) {
    return toPositive(
      equipmentValue(
        panel,
        "Power_W",
        "power_w",
        "powerW",
        "Pmax_W",
        "Pmax",
        "power"
      ),
      0
    );
  }

  function inverterPowerW(inverter) {
    return toPositive(
      equipmentValue(
        inverter,
        "Power_W",
        "power_w",
        "rated_power_w",
        "ratedPower",
        "power"
      ),
      0
    );
  }

  function batteryNominalV(battery) {
    return toPositive(
      equipmentValue(
        battery,
        "Nominal_V",
        "Voltage_V",
        "Voltage",
        "battery_voltage",
        "nominal_voltage",
        "nominalVoltage_V"
      ),
      0
    );
  }

  function batteryCapacityAh(battery) {
    return toPositive(
      equipmentValue(
        battery,
        "Capacity_Ah",
        "capacity_ah",
        "capacity_Ah",
        "Ah"
      ),
      0
    );
  }

  function batteryNominalKwh(battery) {
    const direct = toPositive(
      equipmentValue(
        battery,
        "Energy_kWh",
        "Nominal_kWh",
        "Capacity_kWh",
        "energy_kwh",
        "capacity_kwh",
        "capacity_kWh"
      ),
      0
    );

    if (direct > 0) return direct;

    const voltage = batteryNominalV(battery);
    const capacityAh = batteryCapacityAh(battery);

    return voltage > 0 && capacityAh > 0
      ? (voltage * capacityAh) / 1000
      : 0;
  }

  function batteryUsableKwh(battery, design) {
    const direct = toPositive(
      equipmentValue(
        battery,
        "Usable_kWh",
        "Usable_Energy_kWh",
        "usable_kwh",
        "usable_energy_kwh",
        "usableCapacity_kWh"
      ),
      0
    );

    if (direct > 0) return direct;

    return batteryNominalKwh(battery) * design.rules.battery.depthOfDischarge;
  }

  function evaluatePanel(panel, design = calculate(), options = {}) {
    const powerW = panelPowerW(panel);
    const errors = [];
    const warnings = [];

    if (!(powerW > 0)) {
      errors.push("توان نامی پنل معتبر نیست.");
    }

    const requiredCount =
      powerW > 0 && design.pv.requiredDcW > 0
        ? Math.max(1, Math.ceil(design.pv.requiredDcW / powerW))
        : 0;

    const maxInstallablePanels = Math.max(
      0,
      Math.floor(toNumber(options.maxInstallablePanels, 0))
    );

    const installableCount =
      maxInstallablePanels > 0
        ? Math.min(requiredCount, maxInstallablePanels)
        : requiredCount;

    const deficitCount = Math.max(0, requiredCount - installableCount);

    if (deficitCount > 0) {
      errors.push(`فضای نصب برای ${deficitCount} پنل کم است.`);
    }

    return {
      valid: errors.length === 0,
      panel,
      powerW,
      requiredCount,
      installedDcW: requiredCount * powerW,
      installableCount,
      deficitCount,
      errors,
      warnings
    };
  }

  function evaluateInverter(inverter, design = calculate(), options = {}) {
    const powerW = inverterPowerW(inverter);
    const count = Math.max(1, Math.floor(toNumber(options.count, 1)));
    const totalPowerW = powerW * count;
    const errors = [];
    const warnings = [];

    const candidateType = normalizeSystemType(
      equipmentValue(
        inverter,
        "Type",
        "type",
        "systemType",
        "system_type",
        "category",
        "mode"
      )
    );

    const candidatePhase = normalizePhase(
      equipmentValue(inverter, "Phase", "phase", "service_phase")
    );

    if (!(powerW > 0)) {
      errors.push("توان نامی اینورتر معتبر نیست.");
    }

    if (
      candidateType &&
      design.project.systemType &&
      candidateType !== design.project.systemType
    ) {
      errors.push("نوع اینورتر با پروژه سازگار نیست.");
    }

    if (
      candidatePhase &&
      design.project.phase &&
      candidatePhase !== design.project.phase
    ) {
      errors.push("فاز اینورتر با پروژه سازگار نیست.");
    }

    if (totalPowerW > 0 && totalPowerW < design.inverter.requiredAcW) {
      errors.push(
        `توان کل اینورتر کمتر از ${Math.ceil(design.inverter.requiredAcW)} W است.`
      );
    }

    const dcAcRatio =
      totalPowerW > 0
        ? design.pv.requiredDcW / totalPowerW
        : 0;

    /*
     * DC/AC ratio sizes grid-tied AC stages. In hybrid/off-grid designs
     * PV input capability is validated separately against MPPT/DC limits.
     */
    if (design.project.systemType === "on_grid") {
      if (dcAcRatio > design.inverter.dcAcMax) {
        warnings.push("نسبت DC/AC بالاتر از محدوده هدف است.");
      }

      if (dcAcRatio > 0 && dcAcRatio < design.inverter.dcAcMin) {
        warnings.push("نسبت DC/AC پایین‌تر از محدوده هدف است.");
      }
    }

    return {
      valid: errors.length === 0,
      inverter,
      powerW,
      count,
      totalPowerW,
      candidateType,
      candidatePhase,
      dcAcRatio,
      errors,
      warnings
    };
  }

  function evaluateBattery(battery, design = calculate()) {
    if (!design.battery.enabled) {
      return {
        valid: true,
        required: false,
        battery,
        totalCount: 0,
        errors: [],
        warnings: []
      };
    }

    const errors = [];
    const warnings = [];
    const unitUsableKwh = batteryUsableKwh(battery, design);

    if (!(unitUsableKwh > 0)) {
      errors.push("ظرفیت قابل‌استفاده باتری معتبر نیست.");
    }

    const totalCount =
      unitUsableKwh > 0
        ? Math.max(
            1,
            Math.ceil(
              (design.battery.requiredUsableDcWh / 1000) / unitUsableKwh
            )
          )
        : 0;

    return {
      valid: errors.length === 0,
      required: true,
      battery,
      unitUsableKwh,
      totalCount,
      totalUsableKwh: unitUsableKwh * totalCount,
      errors,
      warnings
    };
  }

  function publish(overrides = {}) {
    const design = calculate(overrides);

    window.dispatchEvent(
      new CustomEvent("step4:design-calculated", {
        detail: design
      })
    );

    return design;
  }

  const DesignEngine = {
    version: "2.0.0",
    defaults: DEFAULTS,
    normalizeSystemType,
    normalizePhase,
    readRules,
    readProject,
    worstProfileWindow,
    calculate,
    publish,
    evaluatePanel,
    evaluateInverter,
    evaluateBattery
  };

  STEP4.designEngine = DesignEngine;
  STEP4.modules.designEngine = DesignEngine;

  window.designEngine = DesignEngine;
  window.step4CalculateDesign = publish;
})();
