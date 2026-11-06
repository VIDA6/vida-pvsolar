/* file: js/panel.hotfix.js */
(function () {
  "use strict";

  window.STEP4 = window.STEP4 || {};
  STEP4.modules = STEP4.modules || {};
  STEP4.perf = STEP4.perf || {};
  STEP4.state = STEP4.state || {};

  function num(v, d = 0) {
    if (typeof window.s4Num === "function") return window.s4Num(v, d);
    const n = Number(v);
    return Number.isFinite(n) ? n : d;
  }

  function qs(sel, root = document) {
    return root.querySelector(sel);
  }

  function qsa(sel, root = document) {
    return Array.from(root.querySelectorAll(sel));
  }

  function setVal(el, value) {
    if (!el) return;
    el.value = value == null ? "" : String(value);
  }

  function uniqueBy(list, keyFn, limit = Infinity) {
    const out = [];
    const seen = new Set();

    for (const item of Array.isArray(list) ? list : []) {
      const key = keyFn(item);
      if (seen.has(key)) continue;
      seen.add(key);
      out.push(item);
      if (out.length >= limit) break;
    }

    return out;
  }

  if (typeof window.s4UniqueBy !== "function") {
    window.s4UniqueBy = uniqueBy;
  }

  function patchPanelModule() {
    const panel = STEP4.modules.panel;
    if (!panel || panel.__hotfixed) return;
    panel.__hotfixed = true;

    const originalInit = typeof panel.init === "function" ? panel.init.bind(panel) : null;
    const originalAddRow = typeof panel.addRow === "function" ? panel.addRow.bind(panel) : null;
    const originalRenderSuggestions =
      typeof panel.renderSuggestions === "function" ? panel.renderSuggestions.bind(panel) : null;

    panel.ensureButtonTypes = function ensureButtonTypes(row) {
      qsa(".btnAddRow, .btnDeleteRow", row || document).forEach(btn => {
        btn.type = "button";
      });
    };

    panel.safeFind = function safeFind(row) {
      const structure = panel.input(row, "panel_structure")?.value || "";
      const technology = panel.input(row, "panel_technology")?.value || "";
      const brand = panel.input(row, "Panelbrand")?.value || "";
      const series = panel.input(row, "panel_series")?.value || "";
      const model = panel.input(row, "panel_model")?.value || "";
      const power = panel.input(row, "panel_power")?.value || "";

      const db = Array.isArray(STEP4.db.panels) ? STEP4.db.panels : [];

      const match = db.find(item => {
        const itemStructure = item?.structure || item?.Structure || item?.panel_structure || "";
        const itemTechnology = item?.technology || item?.Technology || item?.panel_technology || "";

        const okStructure = !structure || String(itemStructure).trim().toLowerCase() === String(structure).trim().toLowerCase();
        const okTechnology = !technology || String(itemTechnology).trim().toLowerCase() === String(technology).trim().toLowerCase();
        const okBrand = !brand || String(item?.Panelbrand || "").trim().toLowerCase() === String(brand).trim().toLowerCase();
        const okSeries = !series || String(item?.series || "").trim().toLowerCase() === String(series).trim().toLowerCase();
        const okModel = !model || String(item?.model || "").trim().toLowerCase() === String(model).trim().toLowerCase();
        const okPower = !power || num(item?.power_w) === num(power);

        return okStructure && okTechnology && okBrand && okSeries && okModel && okPower;
      });

      return match || null;
    };

    panel.find = panel.safeFind;

    panel.renderSuggestions = function safeRenderSuggestions() {
      try {
        if (originalRenderSuggestions) {
          originalRenderSuggestions();
        }
      } catch (error) {
        console.error("panel.renderSuggestions hotfix:", error);
      }
    };

    panel.bindRowButtons = function bindRowButtons(row) {
      if (!row) return;

      panel.ensureButtonTypes(row);

      const addBtn = qs(".btnAddRow", row);
      const delBtn = qs(".btnDeleteRow", row);

      if (addBtn && addBtn.dataset.boundHotfix !== "1") {
        addBtn.dataset.boundHotfix = "1";
        addBtn.addEventListener("click", event => {
          event.preventDefault();
          event.stopPropagation();
          STEP4.state.panel = STEP4.state.panel || {};
          STEP4.state.panel.userTouched = true;
          STEP4.state.panel.autoSuggestedOnce = true;
          originalAddRow?.();
        });
      }

      if (delBtn && delBtn.dataset.boundHotfix !== "1") {
        delBtn.dataset.boundHotfix = "1";
        delBtn.addEventListener("click", event => {
          event.preventDefault();
          event.stopPropagation();
          const rows = typeof panel.rows === "function" ? panel.rows() : [];
          if (rows.length <= 1) return;
          row.remove();
          try {
            panel.saveRows?.();
            panel.renderSuggestions?.();
          } catch (error) {
            console.error("panel delete hotfix:", error);
          }
        });
      }
    };

    panel.rebindAllRows = function rebindAllRows() {
      const rows = typeof panel.rows === "function" ? panel.rows() : [];
      rows.forEach(row => {
        panel.ensureButtonTypes(row);
        panel.bindRowButtons(row);
      });
    };

    panel.addRow = function patchedAddRow(data = null) {
      const out = originalAddRow ? originalAddRow(data) : undefined;
      panel.rebindAllRows();
      return out;
    };

    panel.init = async function patchedInit() {
      let out;
      try {
        out = originalInit ? await originalInit() : undefined;
      } catch (error) {
        console.error("panel.init original failed:", error);
      }

      panel.rebindAllRows();

      const firstRow = typeof panel.firstRow === "function" ? panel.firstRow() : null;
      if (firstRow) {
        try {
          const found = panel.find(firstRow);
          if (found && typeof panel.recalcRow === "function") {
            panel.recalcRow(firstRow);
          }
        } catch (error) {
          console.error("panel first recalc hotfix:", error);
        }
      }

      return out;
    };

    const table = document.getElementById("panelTable");
    if (table && table.dataset.hotfixDelegated !== "1") {
      table.dataset.hotfixDelegated = "1";

      table.addEventListener("click", event => {
        const addBtn = event.target.closest(".btnAddRow");
        const delBtn = event.target.closest(".btnDeleteRow");

        if (addBtn) {
          event.preventDefault();
          event.stopPropagation();
          STEP4.state.panel = STEP4.state.panel || {};
          STEP4.state.panel.userTouched = true;
          STEP4.state.panel.autoSuggestedOnce = true;
          originalAddRow?.();
          panel.rebindAllRows();
          return;
        }

        if (delBtn) {
          event.preventDefault();
          event.stopPropagation();
          const row = delBtn.closest("tr");
          const rows = typeof panel.rows === "function" ? panel.rows() : [];
          if (!row || rows.length <= 1) return;
          row.remove();
          try {
            panel.saveRows?.();
            panel.renderSuggestions?.();
          } catch (error) {
            console.error("panel delegated delete hotfix:", error);
          }
        }
      });
    }

    panel.rebindAllRows();
  }

  function bootHotfix() {
    patchPanelModule();

    const panel = STEP4.modules.panel;
    if (!panel) return;

    const tbody = document.querySelector("#panelTable tbody");
    if (!tbody) return;

    panel.rebindAllRows?.();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bootHotfix);
  } else {
    bootHotfix();
  }

  window.addEventListener("load", bootHotfix);
  setTimeout(bootHotfix, 300);
  setTimeout(bootHotfix, 1000);
})();