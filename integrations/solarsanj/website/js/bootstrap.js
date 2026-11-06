(function () {
  "use strict";

  window.STEP4 = window.STEP4 || {};
  STEP4.app = STEP4.app || {};
  STEP4.modules = STEP4.modules || {};
  STEP4.perf = STEP4.perf || {};

  function getStep(key) {
    try {
      return JSON.parse(sessionStorage.getItem(key)) || {};
    } catch (error) {
      console.error("sessionStorage parse error:", key, error);
      return {};
    }
  }

  function readStorage(key) {
    try {
      const sessionValue = sessionStorage.getItem(key);
      if (sessionValue) {
        return JSON.parse(sessionValue);
      }

      const localValue = localStorage.getItem(key);
      if (localValue) {
        return JSON.parse(localValue);
      }

      return null;
    } catch (error) {
      console.error("storage read error:", key, error);
      return null;
    }
  }

  function setText(id, value, suffix = "") {
    const el = document.getElementById(id);
    if (!el) {
      return;
    }

    if (value === undefined || value === null || value === "" || Number.isNaN(value)) {
      el.textContent = "—";
      return;
    }

    el.textContent = `${value}${suffix}`;
  }

  window.getStep = window.getStep || getStep;

  window.step1 = window.step1 || getStep("solar_calc_step1");
  window.step2 = window.step2 || getStep("solar_calc_step2");

  const baseStep3Summary =
    readStorage("solar_calc_step3_summary_backup") ||
    readStorage("solar_calc_step3_summary") ||
    getStep("solar_calc_step3_summary_backup") ||
    getStep("solar_calc_step3_summary") ||
    {};

  window.step3Summary = {
    ...baseStep3Summary,
    dayWh:
      Number(baseStep3Summary.dayWh) ||
      Number(baseStep3Summary.day_wh) ||
      Number(baseStep3Summary.dayEnergyWh) ||
      (Number(baseStep3Summary.dayWatts || 0) * Number(baseStep3Summary.productionDayHours || 0)),
    nightWh:
      Number(baseStep3Summary.nightWh) ||
      Number(baseStep3Summary.night_wh) ||
      Number(baseStep3Summary.nightEnergyWh) ||
      (Number(baseStep3Summary.nightWatts || 0) * Number(baseStep3Summary.productionNightHours || 0)),
    totalWh:
      Number(baseStep3Summary.totalWh) ||
      Number(baseStep3Summary.sumWh) ||
      (
        (Number(baseStep3Summary.dayWh) ||
          Number(baseStep3Summary.day_wh) ||
          Number(baseStep3Summary.dayEnergyWh) ||
          (Number(baseStep3Summary.dayWatts || 0) * Number(baseStep3Summary.productionDayHours || 0))) +
        (Number(baseStep3Summary.nightWh) ||
          Number(baseStep3Summary.night_wh) ||
          Number(baseStep3Summary.nightEnergyWh) ||
          (Number(baseStep3Summary.nightWatts || 0) * Number(baseStep3Summary.productionNightHours || 0)))
      ),
    peakW:
      Number(baseStep3Summary.peakW) ||
      Number(window.step2?.demand_watts || 0) ||
      0
  };

  window.PANEL_CATALOG = window.PANEL_CATALOG || [];
  window.INVERTER_CATALOG = window.INVERTER_CATALOG || [];
  window.BATTERY_CATALOG = window.BATTERY_CATALOG || [];
  window.PROVINCE_DB = window.PROVINCE_DB || [];

  window.loadCatalogs = window.loadCatalogs || async function loadCatalogs() {
    const [panels, inverters, batteries, climate] = await Promise.all([
      fetch("data/panels.json").then(r => r.json()),
      fetch("data/inverters.json").then(r => r.json()),
      fetch("data/batteries.json").then(r => r.json()),
      fetch("data/climate.json").then(r => r.json())
    ]);

    window.PANEL_CATALOG = Array.isArray(panels) ? panels : [];
    window.INVERTER_CATALOG = Array.isArray(inverters) ? inverters : [];
    window.BATTERY_CATALOG = Array.isArray(batteries) ? batteries : [];
    window.PROVINCE_DB = Array.isArray(climate) ? climate : [];
  };

  window.loadStep4Summary = window.loadStep4Summary || function loadStep4Summary() {
    const step1 = window.step1 || {};
    const step2 = window.step2 || {};
    const summary = window.step3Summary || {};

    setText("area", step1.area);
    setText("install_location", step1.install_location);
    setText("roof_slope", step1.roof_slope, "°");

    setText("system_type", step2.system_type);
    setText("service_phase", step2.service_phase);
    setText("demand_watts", step2.demand_watts, " W");
    setText("emergency", step2.emergency);
    setText("emergency_text", step2.emergency_text);
    setText("total_kwh", step2.total_kwh, " kWh");

    const dayWatts = Number(summary.dayWatts || 0);
    const nightWatts = Number(summary.nightWatts || 0);
    const dayHours = Number(summary.productionDayHours || 0);
    const nightHours = Number(summary.productionNightHours || 0);
    const peakW = Number(summary.peakW || 0);
    const sumW = dayWatts + nightWatts;

    setText("peakW", peakW, " W");
    setText("dayWatts", dayWatts, " W");
    setText("nightWatts", nightWatts, " W");
    setText("dayHours", dayHours, " h");
    setText("nightHours", nightHours, " h");
    setText("sumW", sumW, " W");
  };

  window.renderClimateTable = window.renderClimateTable || function renderClimateTable() {
    const step1 = window.step1 || {};
    const province = step1?.province || "—";
    const city = step1?.city || "—";
    const lat = step1?.lat || "—";
    const lon = step1?.lng || "—";

    setText("sumProvince", province);
    setText("sumCounty", city);
    setText("sumLat", lat);
    setText("sumLon", lon);

    const row = (window.PROVINCE_DB || []).find(
      item => String(item.Province).trim() === String(province).trim()
    );

    if (!row) {
      window.CLIMATE_PSH = 5;
      window.CLIMATE_MIN_TEMP = -10;
      return;
    }

    window.CLIMATE_PSH = Number(row.PSH) || 5;
    window.CLIMATE_MIN_TEMP = Number(row.tmin) || -10;

    setText("sumPSH", row.PSH);
    setText("sumTmin", row.tmin);

    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"].forEach(month => {
      setText(`sum${month}`, row[month]);
    });
  };

  window.buildPhaseAllocation = window.buildPhaseAllocation || function buildPhaseAllocation(singleList, threeList) {
    const L1 = [];
    const L2 = [];
    const L3 = [];
    let s1 = 0;
    let s2 = 0;
    let s3 = 0;

    for (const device of threeList || []) {
      const watts = (device.watts || 0) * (device.qty || 1);
      const perPhase = watts / 3;
      L1.push(device);
      L2.push(device);
      L3.push(device);
      s1 += perPhase;
      s2 += perPhase;
      s3 += perPhase;
    }

    const sorted = [...(singleList || [])].sort(
      (a, b) => ((b.watts || 0) * (b.qty || 1)) - ((a.watts || 0) * (a.qty || 1))
    );

    for (const device of sorted) {
      const watts = (device.watts || 0) * (device.qty || 1);

      if (s1 <= s2 && s1 <= s3) {
        L1.push(device);
        s1 += watts;
      } else if (s2 <= s1 && s2 <= s3) {
        L2.push(device);
        s2 += watts;
      } else {
        L3.push(device);
        s3 += watts;
      }
    }

    return {
      L1: { items: L1, sumW: s1 },
      L2: { items: L2, sumW: s2 },
      L3: { items: L3, sumW: s3 }
    };
  };

  window.optimizePhaseAllocation = window.optimizePhaseAllocation || function optimizePhaseAllocation(singleList, threeList, iterations = 300) {
    let best = window.buildPhaseAllocation(singleList, threeList);
    let bestImbalance =
      Math.max(best.L1.sumW, best.L2.sumW, best.L3.sumW) -
      Math.min(best.L1.sumW, best.L2.sumW, best.L3.sumW);

    const baseSingle = [...(singleList || [])];

    for (let i = 0; i < iterations; i += 1) {
      const shuffled = [...baseSingle].sort(() => Math.random() - 0.5);
      const trial = window.buildPhaseAllocation(shuffled, threeList);
      const imbalance =
        Math.max(trial.L1.sumW, trial.L2.sumW, trial.L3.sumW) -
        Math.min(trial.L1.sumW, trial.L2.sumW, trial.L3.sumW);

      if (imbalance < bestImbalance) {
        best = trial;
        bestImbalance = imbalance;
      }
    }

    return best;
  };

  window.computePhaseBalanceInputs = window.computePhaseBalanceInputs || function computePhaseBalanceInputs(allocation, pf = 0.95) {
    const voltage = 230;
    const amps = watts => watts / (voltage * pf);

    return {
      L1: { watts: allocation.L1.sumW, amps: amps(allocation.L1.sumW) },
      L2: { watts: allocation.L2.sumW, amps: amps(allocation.L2.sumW) },
      L3: { watts: allocation.L3.sumW, amps: amps(allocation.L3.sumW) }
    };
  };

  window.colorForPercent = window.colorForPercent || function colorForPercent(percent) {
    if (percent < 40) return "#4caf50";
    if (percent < 70) return "#fbc02d";
    if (percent < 90) return "#fb8c00";
    return "#e53935";
  };

  window.renderPhaseTable = window.renderPhaseTable || function renderPhaseTable() {
    const output = getStep("solar_calc_step3_output");
    if (!output) {
      return;
    }

    let phaseInputs = output.phaseInputs;
    if (!phaseInputs) {
      const allocation = window.buildPhaseAllocation(output.singlePhase || [], output.threePhase || []);
      phaseInputs = window.computePhaseBalanceInputs(allocation);
    }

    const L1 = Number(phaseInputs?.L1?.watts || 0);
    const L2 = Number(phaseInputs?.L2?.watts || 0);
    const L3 = Number(phaseInputs?.L3?.watts || 0);
    const total = L1 + L2 + L3 || 1;

    const p1 = ((L1 / total) * 100).toFixed(1);
    const p2 = ((L2 / total) * 100).toFixed(1);
    const p3 = ((L3 / total) * 100).toFixed(1);

    const p1Text = document.querySelector("#phL1_p .pTxt");
    const p2Text = document.querySelector("#phL2_p .pTxt");
    const p3Text = document.querySelector("#phL3_p .pTxt");

    if (p1Text) p1Text.textContent = `${p1}%`;
    if (p2Text) p2Text.textContent = `${p2}%`;
    if (p3Text) p3Text.textContent = `${p3}%`;

    const bar1 = document.getElementById("barL1");
    const bar2 = document.getElementById("barL2");
    const bar3 = document.getElementById("barL3");

    if (bar1) {
      bar1.style.width = `${p1}%`;
      bar1.style.background = window.colorForPercent(Number(p1));
    }
    if (bar2) {
      bar2.style.width = `${p2}%`;
      bar2.style.background = window.colorForPercent(Number(p2));
    }
    if (bar3) {
      bar3.style.width = `${p3}%`;
      bar3.style.background = window.colorForPercent(Number(p3));
    }

    setText("phL1_w", L1.toFixed(0));
    setText("phL2_w", L2.toFixed(0));
    setText("phL3_w", L3.toFixed(0));

    setText("phL1_i", Number(phaseInputs?.L1?.amps || 0).toFixed(2));
    setText("phL2_i", Number(phaseInputs?.L2?.amps || 0).toFixed(2));
    setText("phL3_i", Number(phaseInputs?.L3?.amps || 0).toFixed(2));

    const delta = Math.max(L1, L2, L3) - Math.min(L1, L2, L3);
    const warn = document.getElementById("phaseImbalanceTxt");

    if (warn) {
      warn.textContent = `Δ ${delta.toFixed(0)} W`;

      if (delta < 200) {
        warn.style.color = "#4caf50";
      } else if (delta < 800) {
        warn.style.color = "#fbc02d";
      } else {
        warn.style.color = "#e53935";
      }
    }
  };

  window.calcSumPhase = window.calcSumPhase || function calcSumPhase(list) {
    let sum = 0;

    for (const device of list || []) {
      const watts = (device.watts || 0) * (device.qty || 1);
      sum += device.threePhase ? watts / 3 : watts;
    }

    return sum;
  };

  window.enablePhaseDragDrop = window.enablePhaseDragDrop || function enablePhaseDragDrop() {
    const rows = [
      { id: "rowL1", phase: "L1" },
      { id: "rowL2", phase: "L2" },
      { id: "rowL3", phase: "L3" }
    ];

    rows.forEach(item => {
      const el = document.getElementById(item.id);
      if (!el || el.dataset.phaseDnDBound === "1") {
        return;
      }

      el.dataset.phaseDnDBound = "1";
      el.draggable = true;

      el.addEventListener("dragstart", event => {
        event.dataTransfer.setData("phase", item.phase);
      });

      el.addEventListener("dragover", event => {
        event.preventDefault();
      });

      el.addEventListener("drop", event => {
        event.preventDefault();

        const from = event.dataTransfer.getData("phase");
        const to = item.phase;

        if (!from || from === to) {
          return;
        }

        const output = getStep("solar_calc_step3_output");
        if (!output || !output.allocation) {
          return;
        }

        const allocation = output.allocation;
        allocation[to].items.push(...allocation[from].items.filter(x => !x.threePhase));
        allocation[from].items = allocation[from].items.filter(x => x.threePhase);

        allocation[from].sumW = window.calcSumPhase(allocation[from].items);
        allocation[to].sumW = window.calcSumPhase(allocation[to].items);

        const phaseInputs = window.computePhaseBalanceInputs(allocation);
        const nextOutput = JSON.parse(JSON.stringify(output));
        nextOutput.allocation = allocation;
        nextOutput.phaseInputs = phaseInputs;

        sessionStorage.setItem("solar_calc_step3_output", JSON.stringify(nextOutput));
        window.renderPhaseTable();
      });
    });

    const autoButton = document.getElementById("btnAutoBalance");
    if (autoButton && autoButton.dataset.boundAutoBalance !== "1") {
      autoButton.dataset.boundAutoBalance = "1";

      autoButton.addEventListener("click", () => {
        const output = getStep("solar_calc_step3_output");
        if (!output) {
          return;
        }

        const single = output.singlePhase || [];
        const three = output.threePhase || [];
        const allocation = window.optimizePhaseAllocation(single, three, 350);
        const phaseInputs = window.computePhaseBalanceInputs(allocation);

        const nextOutput = JSON.parse(JSON.stringify(output));
        nextOutput.allocation = allocation;
        nextOutput.phaseInputs = phaseInputs;

        sessionStorage.setItem("solar_calc_step3_output", JSON.stringify(nextOutput));
        window.renderPhaseTable();
      });
    }
  };
})();