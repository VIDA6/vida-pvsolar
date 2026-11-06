(function () {
  "use strict";

  function readJsonStorage(sessionKey, localKey) {
    try {
      const s = sessionStorage.getItem(sessionKey);
      if (s) return JSON.parse(s);
    } catch (_) {}

    try {
      const l = localStorage.getItem(localKey);
      if (l) return JSON.parse(l);
    } catch (_) {}

    return {};
  }

  function readArrayStorage(sessionKey, localKey) {
    const value = readJsonStorage(sessionKey, localKey);
    return Array.isArray(value) ? value : [];
  }

  function step4Toast(message) {
    if (window.UIUtils?.toast) {
      window.UIUtils.toast(message);
      return;
    }
    alert(message);
  }

  function getText(id) {
    return String(document.getElementById(id)?.textContent || "").trim();
  }

  function getInputValue(row, name) {
    return row?.querySelector(`[data-id="${name}"]`)?.value ?? "";
  }

  function getFieldValue(row, name) {
    return row?.querySelector(`[data-field="${name}"]`)?.textContent?.trim() ?? "";
  }

  function readStep1Data() {
    const candidates = [
      ["solar_calc_step1", "solar_calc_step1"],
      ["step1", "step1"],
      ["calculator_step1", "calculator_step1"],
      ["solar_step1", "solar_step1"]
    ];

    for (const [sessionKey, localKey] of candidates) {
      const data = readJsonStorage(sessionKey, localKey);
      if (data && Object.keys(data).length) {
        return data;
      }
    }

    return {};
  }

  function readStep2Data() {
    return readJsonStorage("solar_calc_step2", "solar_calc_step2");
  }

  function readStep3Summary() {
    return readJsonStorage("solar_calc_step3_summary", "solar_calc_step3_summary_backup");
  }

  function readStep4Data() {
    return readJsonStorage("solar_calc_step4", "solar_calc_step4");
  }

  function collectPanelRows() {
    return Array.from(document.querySelectorAll("#panelTable tbody tr")).map((row) => ({
      count: getInputValue(row, "panel_count"),
      ns: getInputValue(row, "panel_Ns"),
      np: getInputValue(row, "panel_Np"),
      brand: getInputValue(row, "Panelbrand"),
      series: getInputValue(row, "panel_series"),
      model: getInputValue(row, "panel_model"),
      powerW: getInputValue(row, "panel_power"),
      technology: getInputValue(row, "panel_technology"),
      structure: getInputValue(row, "panel_structure"),
      status: getFieldValue(row, "panel_status")
    }));
  }

  function collectInverterRows() {
    return Array.from(document.querySelectorAll("#invertersTable tbody tr")).map((row) => ({
      count: getInputValue(row, "inv_count"),
      brand: getInputValue(row, "inv_brand"),
      series: getInputValue(row, "inv_series"),
      model: getInputValue(row, "inv_model"),
      powerW: getInputValue(row, "inv_power"),
      type: getInputValue(row, "inv_type"),
      phase: getInputValue(row, "inv_phase"),
      batteryNominalV: getFieldValue(row, "inv_Battery_Nominal_V"),
      batteryVmin: getFieldValue(row, "inv_Battery_Vmin"),
      batteryVmax: getFieldValue(row, "inv_Battery_Vmax"),
      maxChargeA: getFieldValue(row, "inv_Max_Charge_A"),
      maxDischargeA: getFieldValue(row, "inv_Max_Discharge_A"),
      status: getFieldValue(row, "inv_status")
    }));
  }

  function collectBatteryRows() {
    return Array.from(document.querySelectorAll("#batteriesTable tbody tr")).map((row) => ({
      count: getInputValue(row, "bat_count"),
      brand: getInputValue(row, "bat_brand"),
      model: getInputValue(row, "bat_model"),
      chemistry: getInputValue(row, "bat_chemistry"),
      voltageClass: getInputValue(row, "bat_voltage_class"),
      nominalVoltageV: getInputValue(row, "bat_nominalVoltage_V"),
      capacityAh: getInputValue(row, "bat_capacity_Ah"),
      capacityKwh: getFieldValue(row, "bat_capacity_kWh"),
      usableCapacityKwh: getFieldValue(row, "bat_usableCapacity_kWh"),
      status: getFieldValue(row, "bat_status")
    }));
  }

  function collectStep4Summary() {
    return {
      systemType: getText("sum_system_type"),
      servicePhase: getText("sum_system_phase_unit"),
      totalPowerW: getText("sum_total_power"),
      totalHoursH: getText("sum_total_hours"),
      dailyEnergyKwh: getText("sum_daily_energy"),
      systemKwp: getText("sum_system_kwp"),
      dcVoltageV: getText("sum_dc_voltage"),
      peakPowerW: getText("sum_peak_power"),
      totalCurrentA: getText("sum_total_current"),
      diversityFactor: getText("sum_diversity_factor"),
      deviceCount: getText("sum_device_count"),
      phaseImbalancePct: getText("sum_phase_imbalance"),
      criticalPhase: getText("sum_critical_phase"),
      panelChoice: getText("sum_panel_choice"),
      inverterChoice: getText("sum_inverter_choice"),
      batteryChoice: getText("sum_battery_choice")
    };
  }

  async function ensureHtml2Canvas() {
    if (window.html2canvas) return window.html2canvas;

    await new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "https://cdn.jsdelivr.net/npm/html2canvas@1.4.1/dist/html2canvas.min.js";
      script.onload = resolve;
      script.onerror = () => reject(new Error("لود html2canvas ناموفق بود"));
      document.head.appendChild(script);
    });

    if (!window.html2canvas) {
      throw new Error("کتابخانه html2canvas در دسترس نیست");
    }

    return window.html2canvas;
  }

  function getCaptureRoot() {
    return (
      document.getElementById("step4") ||
      document.querySelector("main") ||
      document.body
    );
  }

  async function captureStep4Images() {
    const html2canvas = await ensureHtml2Canvas();
    const source = getCaptureRoot();

    const canvas = await html2canvas(source, {
      backgroundColor: "#ffffff",
      scale: 2,
      useCORS: true,
      allowTaint: false,
      logging: false,
      scrollX: 0,
      scrollY: -window.scrollY,
      windowWidth: document.documentElement.scrollWidth,
      windowHeight: document.documentElement.scrollHeight
    });

    const maxSliceHeight = 2200;
    const images = [];
    let offsetY = 0;
    let index = 1;

    while (offsetY < canvas.height) {
      const sliceHeight = Math.min(maxSliceHeight, canvas.height - offsetY);
      const partCanvas = document.createElement("canvas");
      partCanvas.width = canvas.width;
      partCanvas.height = sliceHeight;

      const ctx = partCanvas.getContext("2d");
      ctx.drawImage(
        canvas,
        0,
        offsetY,
        canvas.width,
        sliceHeight,
        0,
        0,
        canvas.width,
        sliceHeight
      );

      images.push({
        filename: `step4-${String(index).padStart(2, "0")}.jpg`,
        mime: "image/jpeg",
        dataUrl: partCanvas.toDataURL("image/jpeg", 0.92)
      });

      offsetY += sliceHeight;
      index += 1;
    }

    return images;
  }

  function buildStep4Payload(images) {
    const step1 = readStep1Data();
    const step2 = readStep2Data();
    const step3Summary = readStep3Summary();
    const step4 = readStep4Data();

    return {
      step1,
      step2,
      step3Summary,
      step4,
      step4Summary: collectStep4Summary(),
      step4Tables: {
        panels: collectPanelRows(),
        inverters: collectInverterRows(),
        batteries: collectBatteryRows()
      },
      images,
      sentAt: new Date().toISOString()
    };
  }

  async function sendStep4MailPayload() {
    const images = await captureStep4Images();
    const payload = buildStep4Payload(images);

    const response = await fetch("/api/step4-mail.php", {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify(payload)
    });

    let json = {};
    try {
      json = await response.json();
    } catch (_) {}

    if (!response.ok || !json?.ok) {
      throw new Error(json?.message || "ارسال ایمیل مرحله ۴ ناموفق بود");
    }

    return json;
  }

  document.addEventListener("DOMContentLoaded", function () {
    const btnFinish = document.getElementById("btnFinish");
    if (!btnFinish) return;

    if (btnFinish.dataset.boundStep4Finish === "1") return;
    btnFinish.dataset.boundStep4Finish = "1";

    btnFinish.addEventListener("click", async function (event) {
      event.preventDefault();
      event.stopPropagation();
      event.stopImmediatePropagation();

      btnFinish.disabled = true;
      const oldText = btnFinish.textContent;
      btnFinish.textContent = "در حال ارسال...";

      try {
        if (typeof window.renderSummaryTableExact === "function") {
          window.renderSummaryTableExact();
        }

        await sendStep4MailPayload();
      } catch (error) {
        console.error(error);
        step4Toast(error?.message || "ارسال ایمیل مرحله ۴ ناموفق بود");
      } finally {
        window.location.href = "thanks.html";
      }

      btnFinish.disabled = false;
      btnFinish.textContent = oldText;
    }, true);
  });
})();