/* =========================================================
file: js/battery.on-grid.patch.js
after: batt.code.js
========================================================= */
(function () {
  "use strict";

  window.STEP4 = window.STEP4 || {};
  STEP4.modules = STEP4.modules || {};
  STEP4.state = STEP4.state || {};
  STEP4.rules = STEP4.rules || {};

  function num(value, fallback = 0) {
    if (typeof window.s4Num === "function") {
      return window.s4Num(value, fallback);
    }
    const n = Number(value);
    return Number.isFinite(n) ? n : fallback;
  }

  function text(value) {
    return String(value ?? "").trim().toLowerCase();
  }

  function systemType() {
    const raw =
      (typeof window.step2 !== "undefined"
        ? (
            window.step2?.system_type ||
            window.step2?.systemType ||
            window.step2?.type
          )
        : "") ||
      document.getElementById("system_type")?.textContent ||
      "";

    const v = text(raw);

    if (v.includes("off") || v.includes("آف")) return "off_grid";
    if (v.includes("hybrid") || v.includes("هیبرید")) return "hybrid";
    if (v.includes("on") || v.includes("آن") || v.includes("متصل")) return "on_grid";
    return "";
  }

  function step3Energy() {
    const s = window.step3Summary || {};

    const dayWh =
      num(s.dayWh) ||
      num(s.day_wh) ||
      num(s.dayEnergyWh) ||
      (num(s.dayWatts) * num(s.productionDayHours));

    const nightWh =
      num(s.nightWh) ||
      num(s.night_wh) ||
      num(s.nightEnergyWh) ||
      (num(s.nightWatts) * num(s.productionNightHours));

    const totalWh =
      num(s.totalWh) ||
      num(s.sumWh) ||
      (dayWh + nightWh);

    return { dayWh, nightWh, totalWh };
  }

  function backupEnabled() {
    const s2 = window.step2 || {};
    const raw =
      s2?.backup_enabled ??
      s2?.has_backup ??
      s2?.emergency_power ??
      s2?.backup_mode ??
      document.getElementById("backup_enabled")?.textContent ??
      document.getElementById("emergency_power")?.textContent ??
      "";

    const v = text(raw);

    return (
      raw === true ||
      v === "1" ||
      v === "true" ||
      v === "yes" ||
      v === "بله" ||
      v === "فعال"
    );
  }

  function userForcedBattery() {
    return !!STEP4.state?.battery?.userTouched;
  }

  function batteryIsRequired() {
    const type = systemType();
    const energy = step3Energy();
    const backup = backupEnabled();

    if (type === "off_grid" || type === "hybrid") {
      return true;
    }

    if (backup) {
      return true;
    }

    if (energy.nightWh > 0) {
      return true;
    }

    if (userForcedBattery()) {
      return true;
    }

    if (type === "on_grid") {
      return false;
    }

    return energy.nightWh > 0;
  }

  function batteryNotRequiredMessage() {
    return "در این سناریو باتری لازم نیست؛ سیستم on-grid است و مصرف شب/برق اضطراری تعریف نشده است.";
  }

  function clearBatteryRow(mod, row) {
    if (!mod || !row) return;

    if (typeof mod.clearDetails === "function") {
      mod.clearDetails(row);
    }

    [
      "bat_brand",
      "bat_model",
      "bat_chemistry",
      "bat_voltage_class",
      "bat_nominalVoltage_V",
      "bat_count"
    ].forEach(name => {
      const input = typeof mod.input === "function" ? mod.input(row, name) : null;
      if (input) {
        input.value = name === "bat_count" ? "0" : "";
      }
    });

    if (row.dataset) {
      row.dataset.batteryNotRequired = "1";
    }
  }

  function renderBatteryNotRequired(mod, row) {
    if (!mod || !row) return;

    const field = typeof mod.field === "function" ? mod.field(row, "bat_status") : null;
    if (field) {
      field.textContent = "نیازی نیست";
    }

    const box = typeof window.s4EnsureBox === "function"
      ? window.s4EnsureBox("batteryValidationBox", "#battery-section .scrollX, #batteries-section .scrollX")
      : null;

    if (box) {
      box.className = "msg ok";
      box.style.display = "block";
      box.dir = "rtl";
      box.style.textAlign = "right";
      box.innerHTML = `
        <h3>وضعیت انتخاب باتری</h3>
        <ul><li>${batteryNotRequiredMessage()}</li></ul>
      `;
    }

    if (STEP4.state?.status) {
      STEP4.state.status.battery = "good";
    }

    if (typeof window.step4RenderStatusBar === "function") {
      window.step4RenderStatusBar();
    }
  }

  function patchBatteryModule() {
    const mod = STEP4.modules?.battery;
    if (!mod || mod._onGridBatteryPatched) return;
    mod._onGridBatteryPatched = true;

    mod.isRequired = batteryIsRequired;

    const originalSuggestions = typeof mod.suggestions === "function"
      ? mod.suggestions.bind(mod)
      : null;

    if (originalSuggestions) {
      mod.suggestions = function patchedSuggestions(limit = 3) {
        if (!batteryIsRequired()) {
          return [];
        }
        return originalSuggestions(limit);
      };
    }

    const originalBestSuggestion = typeof mod.bestSuggestion === "function"
      ? mod.bestSuggestion.bind(mod)
      : null;

    mod.bestSuggestion = function patchedBestSuggestion() {
      if (!batteryIsRequired()) {
        return null;
      }
      return originalBestSuggestion ? originalBestSuggestion() : null;
    };

    const originalRenderSuggestions = typeof mod.renderSuggestions === "function"
      ? mod.renderSuggestions.bind(mod)
      : null;

    mod.renderSuggestions = function patchedRenderSuggestions() {
      const body = document.getElementById("smartbatBody");
      if (!batteryIsRequired()) {
        if (body) {
          body.innerHTML = `
            <tr class="row-good">
              <td>✅ لازم نیست</td>
              <td colspan="20">${batteryNotRequiredMessage()}</td>
            </tr>
          `;
        }
        return;
      }

      if (originalRenderSuggestions) {
        originalRenderSuggestions();
      }
    };

    const originalRefreshSuggestion = typeof mod.refreshSuggestion === "function"
      ? mod.refreshSuggestion.bind(mod)
      : null;

    mod.refreshSuggestion = function patchedRefreshSuggestion() {
      const row = typeof mod.firstRow === "function"
        ? mod.firstRow()
        : document.querySelector("#batteriesTable tbody tr");

      if (!row) return;

      const mode = typeof window.step4Mode === "function"
        ? window.step4Mode("battery")
        : (STEP4.state?.modes?.battery || "auto");

      const locked = typeof window.step4Locked === "function"
        ? !!window.step4Locked("battery")
        : !!STEP4.state?.locks?.battery;

      if (mode !== "auto" || locked) {
        return;
      }

      if (!batteryIsRequired()) {
        clearBatteryRow(mod, row);
        renderBatteryNotRequired(mod, row);
        if (typeof mod.saveRows === "function") {
          mod.saveRows();
        }
        mod.renderSuggestions?.();
        return;
      }

      if (originalRefreshSuggestion) {
        originalRefreshSuggestion();
      }
    };

    const originalSync = typeof mod.sync === "function"
      ? mod.sync.bind(mod)
      : null;

    mod.sync = function patchedSync(reason) {
      const row = typeof mod.firstRow === "function"
        ? mod.firstRow()
        : document.querySelector("#batteriesTable tbody tr");

      if (!row) return;

      if (!batteryIsRequired()) {
        clearBatteryRow(mod, row);
        renderBatteryNotRequired(mod, row);
        if (typeof mod.saveRows === "function") {
          mod.saveRows();
        }
        mod.renderSuggestions?.();
        return;
      }

      if (originalSync) {
        originalSync(reason);
      }
    };
  }

  function boot() {
    patchBatteryModule();
    STEP4.modules?.battery?.sync?.("battery-on-grid-patch");
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot, { once: true });
  } else {
    boot();
  }
})();