/* file: js/brand-search.patch.js */
(function () {
  "use strict";

  const CONFIGS = [
    {
      key: "panel",
      tableSelector: "#panelTable",
      fieldName: "panel_brand",
      module: () => window.STEP4?.modules?.panel
    },
    {
      key: "inverter",
      tableSelector: "#invertersTable",
      fieldName: "inv_brand",
      module: () => window.STEP4?.modules?.inverter
    },
    {
      key: "battery",
      tableSelector: "#batteriesTable",
      fieldName: "bat_brand",
      module: () => window.STEP4?.modules?.battery
    }
  ];

  function qs(selector, root = document) {
    return root.querySelector(selector);
  }

  function qsa(selector, root = document) {
    return Array.from(root.querySelectorAll(selector));
  }

  function norm(value) {
    return String(value ?? "").trim();
  }

  function searchNorm(value) {
    return norm(value)
      .toLowerCase()
      .replace(/[\u200c\u200f]/g, "")
      .replace(/\s+/g, " ");
  }

  function getInput(row, fieldName) {
    return qs(`[data-id="${fieldName}"]`, row);
  }

  function getList(row, fieldName) {
    return qs(`[data-list="${fieldName}"]`, row);
  }

  function getCombo(row, fieldName) {
    return getInput(row, fieldName)?.closest(".combo") || null;
  }

  function getPortal(key) {
    return window.STEP4?.portals?.[key] || null;
  }

  function setWritable(input) {
    if (!input) return;
    input.readOnly = false;
    input.removeAttribute("readonly");
    input.setAttribute("autocomplete", "off");
    input.setAttribute("spellcheck", "false");
    input.style.caretColor = "";
    input.style.cursor = "text";
    input.style.userSelect = "text";
    input.setAttribute("dir", "ltr");
    input.style.direction = "ltr";
    input.style.textAlign = "left";
    input.style.unicodeBidi = "plaintext";
  }

  function getValuesFromList(list) {
    if (!list) return [];
    return qsa(".comboItem", list)
      .map(item => norm(item.dataset.value || item.textContent))
      .filter(Boolean);
  }

  function ensureSourceValues(list) {
    if (!list) return [];
    if (!Array.isArray(list.__brandSourceValues)) {
      list.__brandSourceValues = [];
    }
    return list.__brandSourceValues;
  }

  function rebuildSourceValues(list) {
    if (!list) return [];
    list.__brandSourceValues = getValuesFromList(list);
    return list.__brandSourceValues;
  }

  function filterValues(values, keyword) {
    const q = searchNorm(keyword);
    if (!q) return values.slice();
    return values.filter(value => searchNorm(value).includes(q));
  }

  function renderItemsIntoList(list, values) {
    if (!list) return;

    list.innerHTML = "";
    values.forEach(value => {
      const item = document.createElement("div");
      item.className = "comboItem";
      item.dataset.value = value;
      item.textContent = value;
      item.setAttribute("dir", "ltr");
      item.style.direction = "ltr";
      item.style.textAlign = "left";
      item.style.unicodeBidi = "plaintext";
      list.appendChild(item);
    });
  }

  function syncPortalFromList(key, list, row, fieldName) {
    const portal = getPortal(key);
    if (!portal || portal.style.display === "none") return;

    const values = getValuesFromList(list);
    portal.innerHTML = "";

    values.forEach((value, index) => {
      const item = document.createElement("div");
      item.className = "comboItem";
      item.dataset.value = value;
      item.dataset.index = String(index);
      item.textContent = value;
      item.style.padding = "14px 16px";
      item.style.cursor = "pointer";
      item.style.borderBottom = "1px solid rgba(0,0,0,.06)";
      item.style.whiteSpace = "nowrap";
      item.style.overflow = "hidden";
      item.style.textOverflow = "ellipsis";
      item.setAttribute("dir", "ltr");
      item.style.direction = "ltr";
      item.style.textAlign = "left";
      item.style.unicodeBidi = "plaintext";

      item.addEventListener("mousedown", event => {
        event.preventDefault();
        event.stopPropagation();
      });

      item.addEventListener("click", event => {
        event.preventDefault();
        event.stopPropagation();

        const input = getInput(row, fieldName);
        if (!input) return;

        input.value = value;
        portal.style.display = "none";
        portal.innerHTML = "";
        input.dispatchEvent(new Event("change", { bubbles: true }));
      });

      portal.appendChild(item);
    });
  }

  function openCombo(cfg, row) {
    const mod = cfg.module?.();
    if (!mod) return;
    if (typeof mod.openCombo === "function") {
      mod.openCombo(row, cfg.fieldName);
    }
  }

  function closeCombo(cfg) {
    const mod = cfg.module?.();
    if (!mod) return;
    if (typeof mod.closeCombos === "function") {
      mod.closeCombos();
    }
  }

  function enforceWritable(cfg, row) {
    const input = getInput(row, cfg.fieldName);
    if (!input) return;
    setWritable(input);
  }

  function refilter(cfg, row) {
    const input = getInput(row, cfg.fieldName);
    const list = getList(row, cfg.fieldName);
    if (!input || !list) return;

    const source = ensureSourceValues(list);
    const filtered = filterValues(source, input.value);
    renderItemsIntoList(list, filtered);
    syncPortalFromList(cfg.key, list, row, cfg.fieldName);
  }

  function activatePortalItem(cfg, step) {
    const portal = getPortal(cfg.key);
    if (!portal || portal.style.display === "none") return false;

    const items = qsa(".comboItem", portal);
    if (!items.length) return false;

    let index = items.findIndex(item => item.classList.contains("is-active"));
    if (index < 0) index = 0;
    else index = Math.max(0, Math.min(items.length - 1, index + step));

    items.forEach(item => {
      item.classList.remove("is-active");
      item.style.background = "#fff";
    });

    items[index].classList.add("is-active");
    items[index].style.background = "rgba(16,185,129,.10)";
    items[index].scrollIntoView({ block: "nearest" });
    return true;
  }

  function chooseActivePortalItem(cfg, row) {
    const portal = getPortal(cfg.key);
    const input = getInput(row, cfg.fieldName);
    if (!portal || !input) return false;

    const active = qs(".comboItem.is-active", portal) || qs(".comboItem", portal);
    if (!active) return false;

    input.value = norm(active.dataset.value || active.textContent);
    closeCombo(cfg);
    input.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  }

  function chooseFirstFiltered(cfg, row) {
    const list = getList(row, cfg.fieldName);
    const input = getInput(row, cfg.fieldName);
    if (!list || !input) return false;

    const first = qs(".comboItem", list);
    if (!first) return false;

    input.value = norm(first.dataset.value || first.textContent);
    closeCombo(cfg);
    input.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  }

  function bindRow(cfg, row) {
    const input = getInput(row, cfg.fieldName);
    const combo = getCombo(row, cfg.fieldName);
    const list = getList(row, cfg.fieldName);

    if (!input || !combo || !list || input.dataset.brandSearchBound === "1") return;
    input.dataset.brandSearchBound = "1";

    const refreshCache = () => {
      requestAnimationFrame(() => {
        enforceWritable(cfg, row);
        rebuildSourceValues(list);
      });
    };

    const openAndFilter = () => {
      enforceWritable(cfg, row);
      rebuildSourceValues(list);
      openCombo(cfg, row);
      enforceWritable(cfg, row);
      refilter(cfg, row);
    };

    input.addEventListener("mousedown", event => {
      event.stopImmediatePropagation();
    }, true);

    input.addEventListener("click", event => {
      event.stopImmediatePropagation();
    }, true);

    input.addEventListener("focus", () => {
      openAndFilter();
      setTimeout(() => {
        enforceWritable(cfg, row);
      }, 0);
    });

    input.addEventListener("input", () => {
      enforceWritable(cfg, row);
      openCombo(cfg, row);
      enforceWritable(cfg, row);
      refilter(cfg, row);
    });

    input.addEventListener("keydown", event => {
      if (event.key === "ArrowDown") {
        event.preventDefault();
        if (!activatePortalItem(cfg, 1)) {
          openAndFilter();
        }
        return;
      }

      if (event.key === "ArrowUp") {
        event.preventDefault();
        activatePortalItem(cfg, -1);
        return;
      }

      if (event.key === "Enter") {
        event.preventDefault();
        if (!chooseActivePortalItem(cfg, row)) {
          chooseFirstFiltered(cfg, row);
        }
        return;
      }

      if (event.key === "Escape") {
        event.preventDefault();
        closeCombo(cfg);
      }
    });

    input.addEventListener("blur", () => {
      setTimeout(() => {
        const current = norm(input.value);
        const source = ensureSourceValues(list);

        if (current) {
          const exact = source.find(v => searchNorm(v) === searchNorm(current));
          if (exact) {
            if (exact !== current) {
              input.value = exact;
            }
          }
        }

        refreshCache();
      }, 120);
    });

    input.addEventListener("change", refreshCache);

    const listObserver = new MutationObserver(() => {
      enforceWritable(cfg, row);
      rebuildSourceValues(list);
      refilter(cfg, row);
    });

    listObserver.observe(list, { childList: true, subtree: false });

    refreshCache();
    enforceWritable(cfg, row);
  }

  function bindModule(cfg) {
    const tbody = qs(`${cfg.tableSelector} tbody`);
    if (!tbody) return;

    qsa("tr", tbody).forEach(row => bindRow(cfg, row));

    if (tbody.dataset.brandSearchObserved === "1") return;
    tbody.dataset.brandSearchObserved = "1";

    const observer = new MutationObserver(() => {
      qsa("tr", tbody).forEach(row => bindRow(cfg, row));
    });

    observer.observe(tbody, { childList: true, subtree: true });
  }

  function init() {
    CONFIGS.forEach(bindModule);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init, { once: true });
  } else {
    init();
  }

  window.enableBrandTypeSearch = init;
})();