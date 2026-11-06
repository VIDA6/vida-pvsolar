/* file: js/inv.code.js */
(function () {
  "use strict";

  if (window.STEP4?.modules?.inverter) {
    return;
  }

  const STORAGE_KEY = "inverter_rows";
  const DATABASE_PATH = "data/inverters.json";
  const WATCH_INTERVAL_MS = 700;

  const PORTAL_MAX_HEIGHT = 320;
  const PORTAL_EDGE_GAP = 8;
  const PORTAL_COMBO_GAP = 6;

  const INVERTER_FIELDS = Object.freeze([
    "inv_brand",
    "inv_series",
    "inv_model",
    "inv_power",
    "inv_type",
    "inv_phase"
  ]);



  const DETAIL_FIELD_MAP = Object.freeze({
    inv_MPPT_Vmin: "MPPT_Vmin",
    inv_MPPT_Vmax: "MPPT_Vmax",
    inv_Max_Dc_V: "Max_Dc_V",
    inv_Max_MPPT_Current_A: "Max_MPPT_Current_A",
    inv_Num_MPPT: "Num_MPPT",
    inv_Strings_per_MPPT: "Strings_per_MPPT",
    inv_Recommended_PV_W: "Recommended_PV_W",
    inv_Battery_Nominal_V: "Battery_Nominal_V",
    inv_Battery_Vmin: "Battery_Vmin",
    inv_Battery_Vmax: "Battery_Vmax",
    inv_Max_Charge_A: "Max_Charge_A",
    inv_Max_Discharge_A: "Max_Discharge_A",
    inv_Parallel_Supported: "Parallel_Supported",
    inv_Max_Parallel_Units: "Max_Parallel_Units"
  });

  window.STEP4 = window.STEP4 || {};
  window.STEP4.modules = window.STEP4.modules || {};
  window.STEP4.db = window.STEP4.db || {};
  window.STEP4.state = window.STEP4.state || {};
  window.STEP4.state.status = window.STEP4.state.status || {};
  window.STEP4.state.inverter = window.STEP4.state.inverter || {};
  window.STEP4.templates = window.STEP4.templates || {};
  window.STEP4.portals = window.STEP4.portals || {};

  const state = window.STEP4.state.inverter;

  function qs(selector, root = document) {
    return root?.querySelector(selector) || null;
  }

  function qsa(selector, root = document) {
    return root ? Array.from(root.querySelectorAll(selector)) : [];
  }

  function clean(value) {
    return String(value ?? "").trim();
  }

  function normalizeSearch(value) {
    return clean(value)
      .toLowerCase()
      .replace(/\u200c/g, " ")
      .replace(/\s+/g, " ");
  }

  function numberValue(value, fallback = 0) {
    const normalized = String(value ?? "")
      .replace(/,/g, "")
      .replace(/[^\d.\-]/g, "");

    const parsed = Number(normalized);
    return Number.isFinite(parsed) ? parsed : fallback;
  }

  function unique(values) {
    return [
      ...new Set(
        values
          .map(clean)
          .filter(Boolean)
      )
    ];
  }

  function getJson(key, fallback = null) {
    try {
      const value = sessionStorage.getItem(key);

      if (!value) {
        return fallback;
      }

      return JSON.parse(value) ?? fallback;
    } catch (error) {
      console.warn(`Unable to read sessionStorage key "${key}".`, error);
      return fallback;
    }
  }

  function saveJson(key, value) {
    try {
      sessionStorage.setItem(key, JSON.stringify(value));
    } catch (error) {
      console.warn(`Unable to save sessionStorage key "${key}".`, error);
    }
  }

  function setValue(element, value) {
    if (!element) {
      return;
    }

    element.value = value ?? "";
    element.dispatchEvent(new Event("change", { bubbles: true }));
  }

  function setText(element, value) {
    if (element) {
      element.textContent = value ?? "--";
    }
  }

  function input(row, name) {
    return qs(`[data-id="${name}"]`, row);
  }

  function field(row, name) {
    return qs(`[data-field="${name}"]`, row);
  }

  function list(row, name) {
    return qs(`[data-list="${name}"]`, row);
  }

  function comboRoot(row, name) {
    const inputElement = input(row, name);

    return (
      inputElement?.closest(".combo") ||
      inputElement?.closest(".smartCombo") ||
      inputElement?.parentElement ||
      null
    );
  }

  function normalizeSystemType(rawValue) {
    const value = clean(rawValue)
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
    const value = clean(rawValue)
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

    return clean(rawValue);
  }

  function inverterBrand(inverter) {
    return clean(
      inverter?.Brand ??
      inverter?.brand ??
      inverter?.manufacturer
    );
  }

  function inverterSeries(inverter) {
    return clean(
      inverter?.Series ??
      inverter?.series ??
      inverter?.family
    );
  }

  function inverterModel(inverter) {
    return clean(
      inverter?.Model ??
      inverter?.model ??
      inverter?.name
    );
  }

  function inverterPower(inverter) {
    return numberValue(
      inverter?.Power_W ??
      inverter?.power_w ??
      inverter?.powerW ??
      inverter?.rated_power_w ??
      inverter?.ratedPower ??
      inverter?.power
    );
  }

  function inverterTypeRaw(inverter) {
    return clean(
      inverter?.Type ??
      inverter?.type ??
      inverter?.systemType ??
      inverter?.system_type ??
      inverter?.category ??
      inverter?.mode
    );
  }

  function inverterTypeKey(inverter) {
    return normalizeSystemType(inverterTypeRaw(inverter));
  }

  function inverterPhase(inverter) {
    return normalizePhase(
      inverter?.Phase ??
      inverter?.phase ??
      inverter?.service_phase
    );
  }

  function readStep2State() {
    return (
      getJson("solar_calc_step2", null) ||
      getJson("step2", null) ||
      getJson("calculator_step2", null) ||
      {}
    );
  }

  function systemType() {
    const step2State = readStep2State();

    const rawValue =
      window.step2?.system_type ??
      window.step2?.systemType ??
      step2State.system_type ??
      step2State.systemType ??
      step2State.type ??
      document.getElementById("system_type")?.value ??
      document.getElementById("system_type")?.textContent ??
      document.querySelector("[data-system-type]")?.dataset.systemType ??
      "";

    return normalizeSystemType(rawValue);
  }

  function systemPhase() {
    const step2State = readStep2State();

    const rawValue =
      window.step2?.service_phase ??
      window.step2?.servicePhase ??
      step2State.service_phase ??
      step2State.servicePhase ??
      step2State.phase ??
      document.getElementById("service_phase")?.value ??
      document.getElementById("service_phase")?.textContent ??
      document.querySelector("[data-service-phase]")?.dataset.servicePhase ??
      "";

    return normalizePhase(rawValue);
  }

  function extractDatabaseRows(json) {
    if (Array.isArray(json)) {
      return json;
    }

    if (Array.isArray(json?.inverters)) {
      return json.inverters;
    }

    if (Array.isArray(json?.data)) {
      return json.data;
    }

    if (Array.isArray(json?.items)) {
      return json.items;
    }

    return [];
  }

  async function loadDb(forceReload = false) {
    if (
      !forceReload &&
      Array.isArray(window.STEP4.db.inverters) &&
      window.STEP4.db.inverters.length
    ) {
      return window.STEP4.db.inverters;
    }

    const response = await fetch(DATABASE_PATH, {
      cache: "no-store"
    });

    if (!response.ok) {
      throw new Error(
        `خطا در بارگذاری ${DATABASE_PATH} — کد ${response.status}`
      );
    }

    const json = await response.json();
    const rows = extractDatabaseRows(json);

    if (!rows.length) {
      throw new Error(
        "فایل inverters.json خالی است یا ساختار آرایه‌ای معتبری ندارد."
      );
    }

    window.STEP4.db.inverters = rows;

    console.info(
      `[Inverter] ${rows.length} records loaded from ${DATABASE_PATH}.`
    );

    return rows;
  }

  function scopedDb() {
    const selectedSystemType = systemType();
    const selectedSystemPhase = systemPhase();
    const database = window.STEP4.db.inverters || [];

    const strictMatches = database.filter((inverter) => {
      const type = inverterTypeKey(inverter);
      const phase = inverterPhase(inverter);
      const power = inverterPower(inverter);

      if (power <= 0) {
        return false;
      }

      if (selectedSystemType && type && type !== selectedSystemType) {
        return false;
      }

      if (
        selectedSystemPhase &&
        phase &&
        phase !== selectedSystemPhase
      ) {
        return false;
      }

      return true;
    });

    /*
     * داده‌های قدیمی ممکن است Type یا Phase کامل نداشته باشند.
     * در صورت نبود نتیجه، رکوردهای دارای توان معتبر نمایش داده می‌شوند.
     */
    if (!strictMatches.length) {
      return database.filter((inverter) => inverterPower(inverter) > 0);
    }

    return strictMatches;
  }

  function currentFilters(row) {
    return {
      brand: clean(input(row, "inv_brand")?.value),
      series: clean(input(row, "inv_series")?.value),
      model: clean(input(row, "inv_model")?.value),
      power: clean(input(row, "inv_power")?.value),
      type: clean(input(row, "inv_type")?.value),
      phase: clean(input(row, "inv_phase")?.value)
    };
  }

  function matchesValue(actualValue, filterValue) {
    if (!clean(filterValue)) {
      return true;
    }

    return normalizeSearch(actualValue) === normalizeSearch(filterValue);
  }

  function filteredDb(row) {
    const filters = currentFilters(row);

    return scopedDb().filter((inverter) => {
      if (!matchesValue(inverterBrand(inverter), filters.brand)) {
        return false;
      }

      if (!matchesValue(inverterSeries(inverter), filters.series)) {
        return false;
      }

      if (!matchesValue(inverterModel(inverter), filters.model)) {
        return false;
      }

      if (
        filters.power &&
        numberValue(filters.power) !== inverterPower(inverter)
      ) {
        return false;
      }

      if (!matchesValue(inverterTypeRaw(inverter), filters.type)) {
        return false;
      }

      if (!matchesValue(inverterPhase(inverter), filters.phase)) {
        return false;
      }

      return true;
    });
  }

  function currentOpenComboState() {
      return state.openCombo || null;
    }

  function setOpenComboState(nextState) {
      state.openCombo = nextState || null;
    }

  function ensureInverterPortal() {
      const existingPortal = window.STEP4.portals.inverter;

      if (existingPortal && document.body.contains(existingPortal)) {
        return existingPortal;
      }

      const portal = document.createElement("div");

      portal.className = "inverter-combo-portal";
      portal.setAttribute("role", "listbox");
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
      portal.style.direction = "rtl";
      portal.style.isolation = "isolate";
      portal.style.overscrollBehavior = "contain";
      portal.style.webkitOverflowScrolling = "touch";
      portal.style.overflowX = "hidden";
      portal.style.overflowY = "auto";
      portal.style.maxHeight = `${PORTAL_MAX_HEIGHT}px`;
      portal.style.scrollbarWidth = "thin";

      document.body.appendChild(portal);
      window.STEP4.portals.inverter = portal;

      return portal;
    }

  function clearPortalSelectionStyles() {
      const portal = window.STEP4.portals.inverter;

      if (!portal) {
        return;
      }

      qsa(".comboItem", portal).forEach((item) => {
        item.classList.remove("is-active");
        item.setAttribute("aria-selected", "false");
      });
    }

  function highlightPortalItemByIndex(index) {
      const portal = window.STEP4.portals.inverter;

      if (!portal) {
        return false;
      }

      const items = qsa(
        ".comboItem:not(.comboItem--empty)",
        portal
      );

      if (!items.length) {
        return false;
      }

      const safeIndex = Math.max(
        0,
        Math.min(index, items.length - 1)
      );

      clearPortalSelectionStyles();

      const activeItem = items[safeIndex];
      activeItem.classList.add("is-active");
      activeItem.setAttribute("aria-selected", "true");
      activeItem.scrollIntoView({ block: "nearest" });

      const openState = currentOpenComboState();

      if (openState) {
        openState.highlightedIndex = safeIndex;
      }

      return true;
    }

  function positionInverterPortal(root) {
      if (!root?.isConnected) {
        return;
      }

      const portal = ensureInverterPortal();
      const rect = root.getBoundingClientRect();
      const viewportWidth =
        window.innerWidth ||
        document.documentElement.clientWidth ||
        0;
      const viewportHeight =
        window.innerHeight ||
        document.documentElement.clientHeight ||
        0;

      if (
        rect.width <= 0 ||
        rect.height <= 0 ||
        rect.bottom < 0 ||
        rect.top > viewportHeight
      ) {
        portal.style.display = "none";
        return;
      }

      const width = Math.max(220, Math.ceil(rect.width));

      portal.style.width = `${width}px`;
      portal.style.minWidth = `${width}px`;
      portal.style.maxWidth = `${width}px`;
      portal.style.maxHeight = `${PORTAL_MAX_HEIGHT}px`;
      portal.style.display = "block";

      const measuredHeight = Math.min(
        portal.scrollHeight || PORTAL_MAX_HEIGHT,
        PORTAL_MAX_HEIGHT
      );

      const spaceBelow = viewportHeight - rect.bottom;
      const spaceAbove = rect.top;
      const openUp =
        spaceBelow < measuredHeight &&
        spaceAbove > spaceBelow;

      let top = openUp
        ? rect.top - measuredHeight - PORTAL_COMBO_GAP
        : rect.bottom + PORTAL_COMBO_GAP;

      let left = rect.left;

      if (left + width > viewportWidth - PORTAL_EDGE_GAP) {
        left = Math.max(
          PORTAL_EDGE_GAP,
          viewportWidth - width - PORTAL_EDGE_GAP
        );
      }

      if (left < PORTAL_EDGE_GAP) {
        left = PORTAL_EDGE_GAP;
      }

      if (top < PORTAL_EDGE_GAP) {
        top = PORTAL_EDGE_GAP;
      }

      if (
        top + measuredHeight >
        viewportHeight - PORTAL_EDGE_GAP
      ) {
        top = Math.max(
          PORTAL_EDGE_GAP,
          viewportHeight - measuredHeight - PORTAL_EDGE_GAP
        );
      }

      portal.style.top = `${Math.round(top)}px`;
      portal.style.left = `${Math.round(left)}px`;
    }

  function selectComboValue(row, name, selectedValue) {
      const inputElement = input(row, name);

      if (!inputElement) {
        return;
      }

      inputElement.value = clean(selectedValue);
      clearFollowingFields(row, name);
      closeCombos();
      populateCombos(row);

      const selectedInverter = findSelected(row);

      if (selectedInverter) {
        applyInverter(row, selectedInverter);
        return;
      }

      clearDetails(row);
      saveRows();
      renderSuggestions();
      notifySelectionChanged();
    }

  function renderPortalItems(row, name) {
      const optionsList = list(row, name);
      const root = comboRoot(row, name);
      const portal = ensureInverterPortal();

      if (!optionsList || !root || !portal) {
        return false;
      }

      const sourceItems = qsa(".comboItem", optionsList);

      portal.innerHTML = "";

      if (!sourceItems.length) {
        portal.style.display = "none";
        return false;
      }

      sourceItems.forEach((sourceItem, index) => {
        const item = document.createElement("div");
        const isEmpty =
          sourceItem.classList.contains("comboItem--empty");

        item.className = isEmpty
          ? "comboItem comboItem--empty"
          : "comboItem";

        item.textContent = sourceItem.textContent || "";
        item.dataset.value = clean(
          sourceItem.dataset.value || sourceItem.textContent
        );
        item.dataset.index = String(index);
        item.setAttribute(
          "role",
          isEmpty ? "presentation" : "option"
        );

        item.style.padding = "14px 16px";
        item.style.borderBottom =
          "1px solid rgba(0,0,0,.06)";
        item.style.whiteSpace = "nowrap";
        item.style.overflow = "hidden";
        item.style.textOverflow = "ellipsis";
        item.style.background = "#fff";
        item.style.cursor = isEmpty ? "default" : "pointer";

        item.addEventListener("mousedown", (event) => {
          event.preventDefault();
          event.stopPropagation();
        });

        if (!isEmpty) {
          item.addEventListener("mouseenter", () => {
            highlightPortalItemByIndex(
              numberValue(item.dataset.index, 0)
            );
          });

          item.addEventListener("click", (event) => {
            event.preventDefault();
            event.stopPropagation();

            selectComboValue(
              row,
              name,
              item.dataset.value || item.textContent
            );
          });
        }

        portal.appendChild(item);
      });

      positionInverterPortal(root);

      const selectableItems = qsa(
        ".comboItem:not(.comboItem--empty)",
        portal
      );

      if (selectableItems.length) {
        highlightPortalItemByIndex(0);
      }

      return true;
    }

  function refreshOpenCombo() {
      const openState = currentOpenComboState();

      if (
        !openState?.row?.isConnected ||
        !openState?.root?.isConnected
      ) {
        closeCombos();
        return;
      }

      populateCombos(openState.row);
      renderPortalItems(openState.row, openState.name);
      positionInverterPortal(openState.root);
    }

  function moveHighlightedPortalItem(step) {
      const openState = currentOpenComboState();
      const portal = window.STEP4.portals.inverter;

      if (!openState || !portal) {
        return false;
      }

      const items = qsa(
        ".comboItem:not(.comboItem--empty)",
        portal
      );

      if (!items.length) {
        return false;
      }

      const currentIndex = Number.isInteger(
        openState.highlightedIndex
      )
        ? openState.highlightedIndex
        : 0;

      const nextIndex = Math.max(
        0,
        Math.min(
          items.length - 1,
          currentIndex + step
        )
      );

      return highlightPortalItemByIndex(nextIndex);
    }

  function selectHighlightedPortalItem() {
      const openState = currentOpenComboState();
      const portal = window.STEP4.portals.inverter;

      if (!openState || !portal) {
        return false;
      }

      const items = qsa(
        ".comboItem:not(.comboItem--empty)",
        portal
      );

      if (!items.length) {
        return false;
      }

      const selectedIndex = Math.max(
        0,
        Math.min(
          Number.isInteger(openState.highlightedIndex)
            ? openState.highlightedIndex
            : 0,
          items.length - 1
        )
      );

      items[selectedIndex].click();
      return true;
    }

  function closeCombo(row, name) {
    const openState = currentOpenComboState();

    if (
      openState &&
      row &&
      name &&
      (openState.row !== row || openState.name !== name)
    ) {
      return;
    }

    closeCombos();
  }

  function closeCombos(exceptRoot = null) {
    qsa("#invertersTable .combo.open, #invertersTable .smartCombo.open")
      .forEach((root) => {
        if (exceptRoot && root === exceptRoot) {
          return;
        }

        root.classList.remove("open");
        root.setAttribute("aria-expanded", "false");
      });

    qsa("#invertersTable [data-list]").forEach((optionsList) => {
      optionsList.classList.remove("open");
      optionsList.hidden = true;
    });

    const openState = currentOpenComboState();

    if (exceptRoot && openState?.root === exceptRoot) {
      return;
    }

    const portal = window.STEP4.portals.inverter;

    if (portal) {
      portal.style.display = "none";
      portal.innerHTML = "";
      portal.scrollTop = 0;
    }

    setOpenComboState(null);
  }

  function openCombo(row, name) {
    const root = comboRoot(row, name);
    const optionsList = list(row, name);

    if (!root || !optionsList) {
      return;
    }

    populateCombos(row);

    closeCombos(root);

    root.classList.add("open");
    root.setAttribute("aria-expanded", "true");
    optionsList.hidden = true;

    setOpenComboState({
      row,
      name,
      root,
      highlightedIndex: 0
    });

    if (!renderPortalItems(row, name)) {
      closeCombos();
    }
  }

  function renderComboItems(row, name, values) {
    const optionsList = list(row, name);

    if (!optionsList) {
      return;
    }

    const uniqueValues = unique(values);

    optionsList.innerHTML = "";

    if (!uniqueValues.length) {
      const emptyItem = document.createElement("div");
      emptyItem.className = "comboItem comboItem--empty";
      emptyItem.textContent = "گزینه‌ای موجود نیست";
      optionsList.appendChild(emptyItem);
      return;
    }

    uniqueValues.forEach((value) => {
      const item = document.createElement("div");

      item.className = "comboItem";
      item.dataset.value = value;
      item.textContent = value;
      item.setAttribute("role", "option");
      item.tabIndex = 0;

      optionsList.appendChild(item);
    });

    const openState = currentOpenComboState();

    if (
      openState?.row === row &&
      openState?.name === name
    ) {
      renderPortalItems(row, name);
    }
  }

  function populateCombos(row) {
    if (!row) {
      return;
    }

    const database = scopedDb();
    const filters = currentFilters(row);

    const byBrand = database.filter((inverter) =>
      !filters.brand ||
      matchesValue(inverterBrand(inverter), filters.brand)
    );

    const bySeries = byBrand.filter((inverter) =>
      !filters.series ||
      matchesValue(inverterSeries(inverter), filters.series)
    );

    const byModel = bySeries.filter((inverter) =>
      !filters.model ||
      matchesValue(inverterModel(inverter), filters.model)
    );

    const byPower = byModel.filter((inverter) =>
      !filters.power ||
      inverterPower(inverter) === numberValue(filters.power)
    );

    const byType = byPower.filter((inverter) =>
      !filters.type ||
      matchesValue(inverterTypeRaw(inverter), filters.type)
    );

    renderComboItems(
      row,
      "inv_brand",
      database.map(inverterBrand)
    );

    renderComboItems(
      row,
      "inv_series",
      byBrand.map(inverterSeries)
    );

    renderComboItems(
      row,
      "inv_model",
      bySeries.map(inverterModel)
    );

    renderComboItems(
      row,
      "inv_power",
      byModel.map((inverter) => String(inverterPower(inverter)))
    );

    renderComboItems(
      row,
      "inv_type",
      byPower.map(inverterTypeRaw)
    );

    renderComboItems(
      row,
      "inv_phase",
      byType.map(inverterPhase)
    );
  }

  function clearFollowingFields(row, selectedFieldName) {
    const selectedIndex = INVERTER_FIELDS.indexOf(selectedFieldName);

    if (selectedIndex < 0) {
      return;
    }

    INVERTER_FIELDS
      .slice(selectedIndex + 1)
      .forEach((fieldName) => {
        const element = input(row, fieldName);

        if (element) {
          element.value = "";
        }
      });
  }

  function findSelected(row) {
    if (!row) {
      return null;
    }

    const filters = currentFilters(row);
    const matches = filteredDb(row);

    const exactMatch = matches.find((inverter) => {
      return (
        matchesValue(inverterBrand(inverter), filters.brand) &&
        matchesValue(inverterSeries(inverter), filters.series) &&
        matchesValue(inverterModel(inverter), filters.model) &&
        (!filters.power ||
          inverterPower(inverter) === numberValue(filters.power)) &&
        matchesValue(inverterTypeRaw(inverter), filters.type) &&
        matchesValue(inverterPhase(inverter), filters.phase)
      );
    });

    return exactMatch || (matches.length === 1 ? matches[0] : null);
  }

  function clearDetails(row) {
    qsa("[data-field]", row).forEach((element) => {
      element.textContent = "--";
    });

    setText(field(row, "inv_status"), "انتخاب نشده");
  }

  function fillDetails(row, inverter) {
    Object.entries(DETAIL_FIELD_MAP).forEach(
      ([uiFieldName, databaseFieldName]) => {
        setText(
          field(row, uiFieldName),
          inverter?.[databaseFieldName] ?? "--"
        );
      }
    );

    setText(field(row, "inv_status"), "سازگار");
  }

  function applyInverter(row, inverter) {
    if (!row || !inverter) {
      return;
    }

    const countInput = input(row, "inv_count");

    if (countInput && !clean(countInput.value)) {
      countInput.value = "1";
    }

    setValue(input(row, "inv_brand"), inverterBrand(inverter));
    setValue(input(row, "inv_series"), inverterSeries(inverter));
    setValue(input(row, "inv_model"), inverterModel(inverter));
    setValue(input(row, "inv_power"), inverterPower(inverter));
    setValue(input(row, "inv_type"), inverterTypeRaw(inverter));
    setValue(input(row, "inv_phase"), inverterPhase(inverter));

    fillDetails(row, inverter);
    populateCombos(row);
    saveRows();
    renderSuggestions();
    notifySelectionChanged();
  }

  function notifySelectionChanged() {
    window.dispatchEvent(
      new CustomEvent("step4:inverter-changed", {
        detail: {
          rows: loadRows(),
          selected: getSelectedInverters()
        }
      })
    );

    if (typeof window.batterySync === "function") {
      window.batterySync();
    }

    if (typeof window.batteryRefreshSuggestion === "function") {
      window.batteryRefreshSuggestion();
    }

    if (typeof window.STEP4?.modules?.battery?.sync === "function") {
      window.STEP4.modules.battery.sync();
    }
  }

  function getSelectedInverters() {
    const tableBody = qs("#invertersTable tbody");

    if (!tableBody) {
      return [];
    }

    return qsa("tr", tableBody)
      .map((row) => {
        const inverter = findSelected(row);

        if (!inverter) {
          return null;
        }

        return {
          inverter,
          count: Math.max(
            1,
            numberValue(input(row, "inv_count")?.value, 1)
          )
        };
      })
      .filter(Boolean);
  }

  function designSnapshot() {
    const engine =
      window.STEP4?.designEngine ||
      window.designEngine;

    if (!engine?.calculate) {
      return null;
    }

    return engine.calculate();
  }

  function inverterParallelSupported(inverter) {
    const value = clean(
      inverter?.Parallel_Supported ??
      inverter?.parallel_supported ??
      inverter?.parallelSupported
    ).toLowerCase();

    return (
      value === "true" ||
      value === "1" ||
      value === "yes" ||
      value === "بله"
    );
  }

  function inverterMaxParallelUnits(inverter) {
    return Math.max(
      1,
      numberValue(
        inverter?.Max_Parallel_Units ??
        inverter?.max_parallel_units ??
        inverter?.maxParallelUnits,
        1
      )
    );
  }

  function selectedPanelContext() {
    const module =
      window.STEP4?.modules?.panel;

    const row =
      module?.firstRow?.() ||
      qs("#panelsTable tbody tr");

    const panel =
      module?.find?.(row) ||
      null;

    const calc =
      panel
        ? module?.calculate?.(row, panel)
        : null;

    return {
      panel,
      calc,
      powerW:
        panel
          ? numberValue(
              module?.powerW?.(panel),
              0
            )
          : 0,
      voc:
        panel
          ? numberValue(
              module?.voc?.(panel),
              0
            )
          : 0,
      vmp:
        panel
          ? numberValue(
              module?.vmp?.(panel),
              0
            )
          : 0,
      imp:
        panel
          ? numberValue(
              module?.imp?.(panel),
              0
            )
          : 0
    };
  }

  function candidateStringPlan(
    inverter,
    panelContext,
    totalPanelCount,
    inverterCount = 1
  ) {
    const safeInverterCount = Math.max(1, numberValue(inverterCount, 1));
    const panelCount = Math.max(
      0,
      Math.ceil(numberValue(totalPanelCount, 0) / safeInverterCount)
    );
    if (
      !panelContext?.panel ||
      !(panelCount > 0)
    ) {
      return {
        known: false,
        feasible: true,
        ns: 0,
        np: 0,
        errors: [],
        warnings: []
      };
    }

    const voc =
      panelContext.voc;

    const vmp =
      panelContext.vmp;

    const imp =
      panelContext.imp;

    const minTempC = numberValue(
      window.STEP4?.rules?.inverter?.defaultMinTempC,
      -10
    );
    const vocTempCoeffPct = Math.abs(
      numberValue(
        window.STEP4?.rules?.inverter?.defaultVocTempCoeffPct,
        0.35
      )
    );
    const coldVoc =
      voc *
      (1 + (vocTempCoeffPct / 100) * Math.max(0, 25 - minTempC));

    if (
      !(voc > 0) ||
      !(vmp > 0) ||
      !(imp > 0)
    ) {
      return {
        known: false,
        feasible: true,
        ns: 0,
        np: 0,
        errors: [],
        warnings: [
          "اطلاعات Voc/Vmp/Imp پنل برای بررسی MPPT کامل نیست."
        ]
      };
    }

    const mpptMin =
      numberValue(
        inverter?.MPPT_Vmin,
        0
      );

    const mpptMax =
      numberValue(
        inverter?.MPPT_Vmax,
        0
      );

    const maxDcV =
      numberValue(
        inverter?.Max_Dc_V,
        0
      );

    const maxMpptCurrent =
      numberValue(
        inverter?.Max_MPPT_Current_A,
        0
      );

    const numMppt =
      Math.max(
        1,
        numberValue(
          inverter?.Num_MPPT,
          1
        )
      );

    const stringsPerMppt =
      Math.max(
        1,
        numberValue(
          inverter?.Strings_per_MPPT,
          1
        )
      );

    let best = null;

    for (
      let ns = 1;
      ns <= panelCount;
      ns += 1
    ) {
      if (
        panelCount % ns !== 0
      ) {
        continue;
      }

      const np =
        panelCount / ns;

      const stringVoc =
        ns * coldVoc;

      const stringVmp =
        ns * vmp;

      const stringsPerTracker =
        Math.ceil(
          np / numMppt
        );

      const trackerCurrent =
        stringsPerTracker *
        imp;

      const mpptCurrentSafety = Math.min(
        1,
        Math.max(
          0.5,
          numberValue(
            window.STEP4?.rules?.inverter?.mpptCurrentSafety,
            0.9
          )
        )
      );

      const safeMpptCurrentLimit =
        maxMpptCurrent > 0
          ? maxMpptCurrent * mpptCurrentSafety
          : 0;

      const errors = [];
      const warnings = [];

      if (
        maxDcV > 0 &&
        stringVoc > maxDcV
      ) {
        errors.push(
          `Voc استرینگ ${stringVoc.toFixed(1)}V از Max DC بیشتر است.`
        );
      }

      if (
        mpptMin > 0 &&
        stringVmp < mpptMin
      ) {
        errors.push(
          `Vmp استرینگ ${stringVmp.toFixed(1)}V کمتر از MPPT Min است.`
        );
      }

      if (
        mpptMax > 0 &&
        stringVmp > mpptMax
      ) {
        errors.push(
          `Vmp استرینگ ${stringVmp.toFixed(1)}V بیشتر از MPPT Max است.`
        );
      }

      if (
        safeMpptCurrentLimit > 0 &&
        trackerCurrent >
          safeMpptCurrentLimit
      ) {
        errors.push(
          `جریان هر MPPT حدود ${trackerCurrent.toFixed(1)}A و بیشتر از حد طراحی ${safeMpptCurrentLimit.toFixed(1)}A است.`
        );
      }

      if (
        stringsPerTracker >
        stringsPerMppt
      ) {
        errors.push(
          "تعداد استرینگ موردنیاز از ظرفیت MPPT اینورتر بیشتر است."
        );
      }

      const score =
        errors.length *
          1000000 +
        Math.abs(
          stringVmp -
          (
            mpptMin > 0 &&
            mpptMax > 0
              ? (
                  mpptMin +
                  mpptMax
                ) / 2
              : stringVmp
          )
        ) +
        np * 10;

      if (
        !best ||
        score < best.score
      ) {
        best = {
          known: true,
          feasible:
            errors.length === 0,
          ns,
          np,
          stringVoc,
          stringVmp,
          stringsPerTracker,
          trackerCurrent,
          errors,
          warnings,
          score
        };
      }
    }

    if (
      best &&
      numberValue(totalPanelCount, 0) % safeInverterCount !== 0
    ) {
      best.warnings.push(
        `تعداد پنل‌ها بین ${safeInverterCount} اینورتر نامساوی توزیع می‌شود؛ بیشترین سهم هر دستگاه ${panelCount} پنل است.`
      );
    }

    if (best) {
      best.totalPanelCount = numberValue(totalPanelCount, 0);
      best.panelsPerInverter = panelCount;
      best.inverterCount = safeInverterCount;
    }

    return (
      best || {
        known: true,
        feasible: false,
        ns: 0,
        np: 0,
        errors: [
          "چیدمان استرینگ صحیح برای تعداد پنل فعلی پیدا نشد."
        ],
        warnings: []
      }
    );
  }

  function inverterValidate(
    inverter,
    design = designSnapshot()
  ) {
    if (
      !inverter ||
      !design
    ) {
      return {
        valid: false,
        count: 0,
        totalPowerW: 0,
        dcAcRatio: 0,
        stringPlan: null,
        errors: [
          "اطلاعات طراحی یا اینورتر کامل نیست."
        ],
        warnings: []
      };
    }

    const engine =
      window.STEP4?.designEngine ||
      window.designEngine;

    const unitPowerW =
      inverterPower(
        inverter
      );

    const requiredAcW =
      Math.max(
        0,
        numberValue(
          design?.inverter
            ?.requiredAcW,
          0
        )
      );

    const count =
      unitPowerW > 0
        ? Math.max(
            1,
            Math.ceil(
              requiredAcW /
              unitPowerW
            )
          )
        : 0;

    const errors = [];
    const warnings = [];

    if (
      count > 1 &&
      design.project.systemType !== "on_grid" &&
      !inverterParallelSupported(
        inverter
      )
    ) {
      errors.push(
        "برای تأمین توان پروژه چند اینورتر لازم است ولی این مدل Parallel را پشتیبانی نمی‌کند."
      );
    }

    if (
      count >
      inverterMaxParallelUnits(
        inverter
      )
    ) {
      errors.push(
        "تعداد اینورتر موردنیاز از Max Parallel Units بیشتر است."
      );
    }

    const base =
      engine?.evaluateInverter?.(
        inverter,
        design,
        { count }
      ) || {
        valid: false,
        totalPowerW:
          unitPowerW * count,
        dcAcRatio: 0,
        errors: [
          "DesignEngine.evaluateInverter در دسترس نیست."
        ],
        warnings: []
      };

    errors.push(
      ...(base.errors || [])
    );

    warnings.push(
      ...(base.warnings || [])
    );

    const recommendedPvW =
      numberValue(
        inverter?.Recommended_PV_W,
        0
      ) * count;

    if (
      recommendedPvW > 0 &&
      design.pv.requiredDcW >
        recommendedPvW
    ) {
      warnings.push(
        `توان DC طراحی ${Math.ceil(
          design.pv.requiredDcW
        )}W از Recommended PV این مدل ${Math.ceil(
          recommendedPvW
        )}W بیشتر است.`
      );
    }

    const panelContext =
      selectedPanelContext();

    const panelCount =
      Math.max(
        0,
        numberValue(
          panelContext?.calc
            ?.totalPanels,
          0
        )
      );

    const stringPlan =
      candidateStringPlan(
        inverter,
        panelContext,
        panelCount,
        count
      );

    errors.push(
      ...(stringPlan.errors || [])
    );

    warnings.push(
      ...(stringPlan.warnings || [])
    );

    if (
      design.battery.enabled &&
      (
        design.project.systemType ===
          "hybrid" ||
        design.project.systemType ===
          "off_grid"
      )
    ) {
      const batteryNominalV =
        numberValue(
          inverter?.Battery_Nominal_V,
          0
        );

      const maxDischargeA =
        numberValue(
          inverter?.Max_Discharge_A,
          0
        ) * count;

      const requiredDcPowerW =
        numberValue(
          design.battery
            .requiredDcPowerW,
          0
        );

      if (
        batteryNominalV > 0 &&
        maxDischargeA > 0 &&
        requiredDcPowerW > 0
      ) {
        const availableDcPowerW =
          batteryNominalV *
          maxDischargeA;

        if (
          availableDcPowerW <
          requiredDcPowerW
        ) {
          errors.push(
            `توان دشارژ سمت باتری اینورتر (${Math.round(
              availableDcPowerW
            )}W) کمتر از نیاز بکاپ (${Math.round(
              requiredDcPowerW
            )}W) است.`
          );
        }
      }
    }

    const totalPowerW =
      base.totalPowerW ||
      unitPowerW * count;

    const dcAcRatio =
      base.dcAcRatio || 0;

    return {
      valid:
        errors.length === 0,
      count,
      unitPowerW,
      totalPowerW,
      dcAcRatio,
      stringPlan,
      metrics: {
        count,
        unitPowerW,
        totalPowerW,
        dcAcRatio,
        ns:
          stringPlan?.ns || 0,
        np:
          stringPlan?.np || 0
      },
      errors,
      warnings
    };
  }


  function inverterRenderValidation(
    row,
    inverter
  ) {
    if (!row) {
      return {
        errors: [],
        warnings: []
      };
    }

    if (!inverter) {
      clearDetails(row);
      return {
        errors: [
          "اینورتر انتخاب نشده است."
        ],
        warnings: []
      };
    }

    const result =
      inverterValidate(
        inverter
      );

    fillDetails(
      row,
      inverter
    );

    setText(
      field(
        row,
        "inv_status"
      ),
      result.errors.length
        ? "نامناسب"
        : result.warnings.length
          ? "نیازمند بررسی"
          : "سازگار"
    );

    if (
      window.STEP4?.state
        ?.status
    ) {
      window.STEP4.state
        .status.inverter =
        result.errors.length
          ? "bad"
          : result.warnings.length
            ? "warn"
            : "good";
    }

    if (
      typeof window.step4RenderMessage ===
      "function"
    ) {
      window.step4RenderMessage(
        "inverterValidationBox",
        "#inverter-section .scrollX",
        "وضعیت انتخاب اینورتر",
        result
      );
    }

    window.step4RenderStatusBar?.();

    return result;
  }

  function inverterScore(
    inverter,
    design = designSnapshot()
  ) {
    const validation =
      inverterValidate(
        inverter,
        design
      );

    if (
      !validation.count
    ) {
      return Number.MAX_SAFE_INTEGER;
    }

    const recommendedAcW =
      numberValue(
        design?.inverter
          ?.recommendedAcW,
        0
      );

    return (
      validation.errors.length *
        10000000 +
      validation.warnings.length *
        100000 +
      validation.count *
        10000 +
      Math.abs(
        validation.totalPowerW -
        recommendedAcW
      ) +
      (
        design?.project?.systemType === "on_grid"
          ? Math.abs(
              validation.dcAcRatio -
              numberValue(
                design?.inverter?.dcAcIdeal,
                1
              )
            ) * 1000
          : 0
      )
    );
  }

  function inverterSuggestions(
    limit = 3
  ) {
    const design = designSnapshot();

    if (!design) {
      return [];
    }

    const items = scopedDb()
      .filter((inverter) => inverterPower(inverter) > 0)
      .map((inverter) => {
        const validation = inverterValidate(inverter, design);

        return {
          inverter,
          validation,
          score: inverterScore(inverter, design)
        };
      })
      .sort((first, second) => first.score - second.score);

    const validItems = items.filter(
      (item) => item.validation.errors.length === 0
    );

    const pool = validItems.length ? validItems : items;

    return pool.slice(
      0,
      Math.max(1, limit)
    );
  }

  function bestSuggestion() {
    return (
      inverterSuggestions(1)[0]
        ?.inverter ||
      null
    );
  }

  function getTemplateRow() {
    if (window.STEP4.templates.inverter) {
      return window.STEP4.templates.inverter.cloneNode(true);
    }

    const existingRow = qs("#invertersTable tbody tr");

    if (!existingRow) {
      return null;
    }

    window.STEP4.templates.inverter =
      existingRow.cloneNode(true);

    return existingRow.cloneNode(true);
  }

  function resetRow(row) {
    delete row.dataset.inverterManual;

    qsa("input", row).forEach((element) => {
      if (element.dataset.id === "inv_count") {
        element.value = "1";
      } else {
        element.value = "";
      }
    });

    qsa("[data-list]", row).forEach((element) => {
      element.innerHTML = "";
      element.hidden = true;
      element.classList.remove("open");
    });

    clearDetails(row);
  }

  function restoreRow(row, rowData) {
    if (!rowData || typeof rowData !== "object") {
      return;
    }

    if (rowData.manual) {
      row.dataset.inverterManual = "1";
      state.manualOverride = true;
    }

    setValue(input(row, "inv_count"), rowData.count || 1);
    setValue(input(row, "inv_brand"), rowData.brand);
    setValue(input(row, "inv_series"), rowData.series);
    setValue(input(row, "inv_model"), rowData.model);
    setValue(input(row, "inv_power"), rowData.power);
    setValue(input(row, "inv_type"), rowData.type);
    setValue(input(row, "inv_phase"), rowData.phase);

    populateCombos(row);

    const selected = findSelected(row);

    if (selected) {
      setValue(input(row, "inv_brand"), inverterBrand(selected));
      setValue(input(row, "inv_series"), inverterSeries(selected));
      setValue(input(row, "inv_model"), inverterModel(selected));
      setValue(input(row, "inv_power"), inverterPower(selected));
      setValue(input(row, "inv_type"), inverterTypeRaw(selected));
      setValue(input(row, "inv_phase"), inverterPhase(selected));
      populateCombos(row);
      fillDetails(row, selected);
    } else {
      clearDetails(row);
    }
  }

  function rowData(row) {
    const filters = currentFilters(row);

    return {
      count: Math.max(
        1,
        numberValue(input(row, "inv_count")?.value, 1)
      ),
      brand: filters.brand,
      series: filters.series,
      model: filters.model,
      power: filters.power,
      type: filters.type,
      phase: filters.phase,
      manual: row.dataset.inverterManual === "1"
    };
  }

  function saveRows() {
    const tableBody = qs("#invertersTable tbody");

    if (!tableBody) {
      return [];
    }

    const rows = qsa("tr", tableBody).map(rowData);

    saveJson(STORAGE_KEY, rows);
    window.STEP4.state.inverter.rows = rows;

    return rows;
  }

  function loadRows() {
    const savedRows = getJson(STORAGE_KEY, []);

    return Array.isArray(savedRows) ? savedRows : [];
  }

  function deleteRow(row) {
    const tableBody = row?.parentElement;

    if (!row || !tableBody) {
      return;
    }

    row.remove();

    if (!qs("tr", tableBody)) {
      addRow();
    }

    saveRows();
    renderSuggestions();
    notifySelectionChanged();
  }

  function setupCombo(row, fieldName) {
    const inputElement = input(row, fieldName);
    const optionsList = list(row, fieldName);
    const root = comboRoot(row, fieldName);

    if (!inputElement || !optionsList || !root) {
      return;
    }

    const boundKey = `inverterBound${fieldName}`;

    if (root.dataset[boundKey] === "1") {
      return;
    }

    root.dataset[boundKey] = "1";
    root.setAttribute("aria-expanded", "false");

    const arrow =
      qs(".comboArrow", root) ||
      qs(".arrow", root) ||
      qs("[data-combo-toggle]", root);

    const clearButton =
      qs(".clear", root) ||
      qs("[data-combo-clear]", root);

    const openHandler = (event) => {
      event?.preventDefault();
      event?.stopPropagation();
      openCombo(row, fieldName);
    };

    inputElement.addEventListener("focus", () => {
      openCombo(row, fieldName);
    });

    inputElement.addEventListener("click", (event) => {
      event.stopPropagation();
      openCombo(row, fieldName);
    });

    inputElement.addEventListener("input", () => {
      clearFollowingFields(row, fieldName);
      clearDetails(row);
      populateCombos(row);

      const openState = currentOpenComboState();

      if (
        openState?.row !== row ||
        openState?.name !== fieldName
      ) {
        openCombo(row, fieldName);
      } else {
        renderPortalItems(row, fieldName);
      }

      saveRows();
      renderSuggestions();
    });

    inputElement.addEventListener("keydown", (event) => {
      if (event.key === "ArrowDown") {
        event.preventDefault();

        if (
          currentOpenComboState()?.row !== row ||
          currentOpenComboState()?.name !== fieldName
        ) {
          openCombo(row, fieldName);
        } else {
          moveHighlightedPortalItem(1);
        }

        return;
      }

      if (event.key === "ArrowUp") {
        event.preventDefault();

        if (
          currentOpenComboState()?.row !== row ||
          currentOpenComboState()?.name !== fieldName
        ) {
          openCombo(row, fieldName);
        } else {
          moveHighlightedPortalItem(-1);
        }

        return;
      }

      if (event.key === "Enter") {
        event.preventDefault();

        if (!selectHighlightedPortalItem()) {
          openCombo(row, fieldName);
        }

        return;
      }

      if (event.key === " ") {
        if (!clean(inputElement.value)) {
          event.preventDefault();
          openCombo(row, fieldName);
        }

        return;
      }

      if (event.key === "Escape") {
        event.preventDefault();
        closeCombos();
      }
    });

    arrow?.addEventListener("mousedown", openHandler);
    arrow?.addEventListener("click", openHandler);

    root
      .querySelectorAll(
        "[data-combo-toggle], .comboArrow, .arrow"
      )
      .forEach((toggleButton) => {
        if (
          toggleButton === arrow ||
          toggleButton.dataset.inverterToggleBound === "1"
        ) {
          return;
        }

        toggleButton.dataset.inverterToggleBound = "1";
        toggleButton.addEventListener("mousedown", openHandler);
        toggleButton.addEventListener("click", openHandler);
      });

    clearButton?.addEventListener("mousedown", (event) => {
      event.preventDefault();
      event.stopPropagation();

      inputElement.value = "";
      clearFollowingFields(row, fieldName);
      clearDetails(row);
      closeCombos();
      populateCombos(row);
      saveRows();
      renderSuggestions();
      notifySelectionChanged();
      inputElement.focus();
    });

    optionsList.addEventListener("click", (event) => {
      const option = event.target.closest(".comboItem");

      if (
        !option ||
        option.classList.contains("comboItem--empty")
      ) {
        return;
      }

      selectComboValue(
        row,
        fieldName,
        option.dataset.value || option.textContent
      );
    });
  }

  function setupRow(row, rowData = null) {
    if (!row) {
      return;
    }

    if (row.dataset.inverterRowBound !== "1") {
      row.dataset.inverterRowBound = "1";

      INVERTER_FIELDS.forEach((fieldName) => {
        setupCombo(row, fieldName);
      });

      const countInput = input(row, "inv_count");

      countInput?.addEventListener("input", () => {
        row.dataset.inverterManual = "1";
        state.manualOverride = true;
        saveRows();
        renderSuggestions();
        notifySelectionChanged();
      });

      const addButton =
        qs(".btnAddRow", row) ||
        qs("[data-action='add-inverter']", row) ||
        qs("[data-inverter-add]", row);

      addButton?.addEventListener("click", (event) => {
        event.preventDefault();
        event.stopPropagation();
        addRow();
      });

      const deleteButton =
        qs("[data-action='delete']", row) ||
        qs("[data-action='remove']", row) ||
        qs(".btnDeleteRow", row) ||
        qs(".deleteRow", row) ||
        qs(".removeRow", row) ||
        qs("[data-delete-row]", row);

      deleteButton?.addEventListener("click", (event) => {
        event.preventDefault();
        deleteRow(row);
      });
    }

    populateCombos(row);

    if (rowData) {
      restoreRow(row, rowData);
    } else {
      clearDetails(row);
    }
  }

  function addRow(rowData = null) {
    const tableBody = qs("#invertersTable tbody");

    if (!tableBody) {
      console.error("#invertersTable tbody was not found.");
      return null;
    }

    const row = getTemplateRow();

    if (!row) {
      console.error("Inverter row template was not found.");
      return null;
    }

    resetRow(row);
    tableBody.appendChild(row);
    setupRow(row, rowData);
    saveRows();

    return row;
  }
  function renderSuggestions() {
    const body =
      qs("#smartinvBody");

    if (!body) {
      return;
    }

    const items =
      inverterSuggestions(3);

    body.innerHTML = "";

    if (!items.length) {
      const row =
        document.createElement(
          "tr"
        );

      row.innerHTML = `
        <td colspan="11" class="smart-empty-cell">
          اینورتر سازگار پیدا نشد.
        </td>
      `;

      body.appendChild(row);
      return;
    }

    items.forEach(
      (item) => {
        const inverter =
          item.inverter;

        const validation =
          item.validation;

        const statusClass =
          validation.errors.length
            ? "is-bad"
            : validation.warnings.length
              ? "is-warn"
              : "is-good";

        const statusText =
          validation.errors.length
            ? "نامناسب"
            : validation.warnings.length
              ? "نیازمند بررسی"
              : "سازگار";

        const note =
          validation.errors[0] ||
          validation.warnings[0] ||
          "سازگار با نیاز محاسبه‌شده DesignEngine";

        const stringCapacity =
          validation.stringPlan?.known
            ? `${validation.stringPlan.ns}S × ${validation.stringPlan.np}P`
            : "--";

        const row =
          document.createElement(
            "tr"
          );

        row.className =
          `smart-row ${statusClass}`;

        row.innerHTML = `
          <td><span class="smart-badge ${statusClass}">${escapeHtml(statusText)}</span></td>
          <td>${escapeHtml([
            inverterBrand(inverter),
            inverterSeries(inverter),
            inverterModel(inverter)
          ].filter(Boolean).join(" / "))}</td>
          <td>${escapeHtml(String(inverterPower(inverter)))}</td>
          <td>${escapeHtml(inverterTypeRaw(inverter))}</td>
          <td>${escapeHtml(inverterPhase(inverter))}</td>
          <td>${escapeHtml(String(inverter.Num_MPPT ?? "--"))}</td>
          <td>${escapeHtml(stringCapacity)}</td>
          <td>${escapeHtml(String(validation.count || 1))}</td>
          <td>${escapeHtml(String(Math.round(validation.totalPowerW || 0)))}</td>
          <td>${validation.dcAcRatio > 0 ? escapeHtml(validation.dcAcRatio.toFixed(2)) : "--"}</td>
          <td class="smart-note-cell">${escapeHtml(note)}</td>
        `;

        row.addEventListener(
          "click",
          () => {
            const firstRow =
              qs(
                "#invertersTable tbody tr"
              );

            if (!firstRow) {
              return;
            }

            firstRow.dataset.inverterManual = "1";
            state.manualOverride = true;

            setValue(
              input(firstRow, "inv_count"),
              validation.count || 1
            );

            applyInverter(firstRow, inverter);
          }
        );

        body.appendChild(row);
      }
    );
  }

  function escapeHtml(value) {
    return String(value ?? "").replace(
      /[&<>"']/g,
      (character) => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        "\"": "&quot;",
        "'": "&#039;"
      })[character]
    );
  }

  function refreshSuggestion() {
    renderSuggestions();
  }

  function sync() {
    const tableBody = qs("#invertersTable tbody");

    if (!tableBody) {
      return;
    }

    const firstRow = qs("tr", tableBody);
    const autoMode =
      (window.step4Mode?.("inverter") || "auto") === "auto";
    const locked = !!window.step4Locked?.("inverter");

    if (
      firstRow &&
      autoMode &&
      !locked &&
      firstRow.dataset.inverterManual !== "1" &&
      !state.manualOverride
    ) {
      const item = inverterSuggestions(1)[0];

      if (item?.inverter) {
        setValue(
          input(firstRow, "inv_count"),
          item.validation.count || 1
        );
        applyInverter(firstRow, item.inverter);
      }
    }

    qsa("tr", tableBody).forEach((row) => {
      populateCombos(row);

      const selected = findSelected(row);

      if (selected) {
        const validation = inverterRenderValidation(row, selected);

        if (
          row.dataset.inverterManual !== "1" &&
          validation?.count > 0
        ) {
          setValue(
            input(row, "inv_count"),
            validation.count
          );
        }
      } else {
        clearDetails(row);
      }
    });

    saveRows();
    renderSuggestions();
  }

  function reloadBySystemType() {
    const savedRows = loadRows();
    const tableBody = qs("#invertersTable tbody");

    if (!tableBody) {
      return;
    }

    tableBody.innerHTML = "";

    if (savedRows.length) {
      savedRows.forEach((savedRow) => {
        addRow(savedRow);
      });
    } else {
      addRow();
    }

    sync();
  }

  function bindGlobalActions() {
    const addButtons = [
      "#btnAddInverter",
      "[data-action='add-inverter']",
      "[data-inverter-add]",
      ".addInverterRow",
      ".btnAddRow[data-target='invertersTable']",
      "[data-target='invertersTable'].btnAddRow"
    ];

    addButtons.forEach((selector) => {
      qsa(selector).forEach((button) => {
        if (button.dataset.inverterBound === "1") {
          return;
        }

        button.dataset.inverterBound = "1";

        button.addEventListener("click", (event) => {
          event.preventDefault();
          event.stopPropagation();
          addRow();
        });
      });
    });

    if (document.documentElement.dataset.inverterGlobalBound !== "1") {
      document.documentElement.dataset.inverterGlobalBound = "1";

      document.addEventListener("mousedown", (event) => {
        const portal = window.STEP4.portals.inverter;

        if (
          event.target.closest("#invertersTable .combo") ||
          event.target.closest("#invertersTable .smartCombo") ||
          (portal && portal.contains(event.target))
        ) {
          return;
        }

        closeCombos();
      });

      window.addEventListener(
        "resize",
        () => {
          const openState = currentOpenComboState();

          if (openState?.root?.isConnected) {
            positionInverterPortal(openState.root);
          }
        },
        { passive: true }
      );

      document.addEventListener(
        "scroll",
        () => {
          const openState = currentOpenComboState();

          if (openState?.root?.isConnected) {
            positionInverterPortal(openState.root);
          }
        },
        {
          capture: true,
          passive: true
        }
      );
    }
  }

  function showInitializationError(error) {
    console.error("Inverter initialization error:", error);

    const suggestionBody = qs("#smartinvBody");

    if (suggestionBody) {
      suggestionBody.innerHTML = `
        <tr>
          <td colspan="11" class="smart-empty-cell">
            ${escapeHtml(error.message || "خطا در راه‌اندازی بخش اینورتر")}
          </td>
        </tr>
      `;
    }

    const statusElement =
      document.getElementById("inverterStatus") ||
      document.querySelector("[data-inverter-status]");

    if (statusElement) {
      statusElement.textContent =
        error.message || "خطا در راه‌اندازی بخش اینورتر";
    }
  }

  async function init() {
    if (state.initialized) {
      sync();
      return;
    }

    state.initialized = true;

    try {
      await loadDb();
      ensureInverterPortal();

      const tableBody = qs("#invertersTable tbody");

      if (!tableBody) {
        throw new Error(
          "جدول اینورتر با شناسه invertersTable پیدا نشد."
        );
      }

      const existingRow = qs("tr", tableBody);

      if (
        existingRow &&
        !window.STEP4.templates.inverter
      ) {
        window.STEP4.templates.inverter =
          existingRow.cloneNode(true);
      }

      if (!window.STEP4.templates.inverter) {
        throw new Error(
          "ردیف اولیه جدول اینورتر برای ساخت Template پیدا نشد."
        );
      }

      tableBody.innerHTML = "";

      const savedRows = loadRows();

      if (savedRows.length) {
        savedRows.forEach((savedRow) => {
          addRow(savedRow);
        });
      } else {
        addRow();
      }

      bindGlobalActions();
      renderSuggestions();

      state.lastSystemKey =
        `${systemType()}|${systemPhase()}`;

      if (state.watcher) {
        window.clearInterval(state.watcher);
      }

      state.watcher = window.setInterval(() => {
        const currentSystemKey =
          `${systemType()}|${systemPhase()}`;

        if (
          state.lastSystemKey &&
          state.lastSystemKey !== currentSystemKey
        ) {
          state.lastSystemKey = currentSystemKey;
          reloadBySystemType();
          return;
        }

        state.lastSystemKey = currentSystemKey;
      }, WATCH_INTERVAL_MS);

      if (window.STEP4.modules.inverter) {
        window.STEP4.modules.inverter.initialized = true;
      }

      console.info("[Inverter] Module initialized successfully.");
    } catch (error) {
      state.initialized = false;
      if (window.STEP4.modules.inverter) {
        window.STEP4.modules.inverter.initialized = false;
      }
      showInitializationError(error);
    }
  }

  window.STEP4.modules.inverter = {
    key: "inverter",
    initialized: false,
    init,
    sync,
    reloadBySystemType,
    refreshSuggestion,
    renderSuggestions,
    bestSuggestion,
    suggestions: inverterSuggestions,
    validate: inverterValidate,
    renderValidation: inverterRenderValidation,
    score: inverterScore,
    addRow,
    saveRows,
    loadRows,
    systemType,
    systemPhase,
    find: findSelected,
    apply: applyInverter,
    closeCombos,
    refreshOpenCombo,
    getSelectedInverters,
    loadDb,
    firstRow() {
      return qs("#invertersTable tbody tr");
    },
    input,
    field,
    list
  };

  window.inverterInit = init;
  window.inverterSync = sync;
  window.inverterReloadBySystemType = reloadBySystemType;
  window.inverterRefreshSuggestion = refreshSuggestion;
  window.inverterRenderSuggestions = renderSuggestions;
  window.inverterBestSuggestion = bestSuggestion;
  window.inverterSuggestions = inverterSuggestions;
  window.inverterValidate = inverterValidate;
  window.inverterRenderValidation = inverterRenderValidation;
  window.inverterSystemType = systemType;
  window.inverterSystemPhase = systemPhase;
  window.inverterScore = inverterScore;
  window.inverterAddRow = addRow;
  window.inverterSaveRows = saveRows;
  window.inverterLoadRows = loadRows;
  window.inverterFind = findSelected;
  window.inverterApply = applyInverter;
  window.inverterCloseCombos = closeCombos;
  window.inverterRefreshOpenCombo = refreshOpenCombo;
  window.inverterGetSelected = getSelectedInverters;
  window.inverterInput = input;
  window.inverterField = field;
  window.inverterList = list;

  /* calculator4.app.js owns module initialization order. */
})();
