/* =========================================================
file: js/panel.preview.controls.js
========================================================= */
(function () {
  "use strict";

  if (window.STEP4?.state?.panel?._previewBooted) {
    return;
  }

  window.STEP4 = window.STEP4 || {};
  STEP4.modules = STEP4.modules || {};
  STEP4.state = STEP4.state || {};
  STEP4.perf = STEP4.perf || {};
  STEP4.db = STEP4.db || {};

  STEP4.state.panel = STEP4.state.panel || {};
  STEP4.state.panel._previewBooted = true;
  STEP4.state.panel.previewApplied = STEP4.state.panel.previewApplied || {
    orientation: "auto",
    layoutMode: "auto",
    planeRotationDeg: 0
  };

  STEP4.state.panel.previewEditor = STEP4.state.panel.previewEditor || {
    items: [],
    selectedId: "",
    signature: "",
    userEdited: false,
    drag: {
      active: false,
      pointerId: null,
      itemId: "",
      startClientX: 0,
      startClientY: 0,
      moved: false
    }
  };

  STEP4.perf.previewTimer = STEP4.perf.previewTimer || null;
  STEP4.perf.previewRaf = STEP4.perf.previewRaf || 0;

  const PREVIEW = {
    storageKey: "step4_panel_preview_editor_v2",
    debugStorageKey: "step4_panel_preview_debug_hitbox",
    gridStepM: 0.05,
    dragThresholdPx: 3,
    defaultViewW: 1500,
    defaultViewH: 920,
    defaultDelayMs: 10,
    defaultTiltDeg: 30,
    southEdgeHeightM: 0.9,
    panelGapX: 0.03,
    panelGapY: 0.03,
    zoneGapY: 2.0,
    metaTop: 138,
    padding: 28
  };

  function num(value, fallback = 0) {
    if (typeof window.s4Num === "function") {
      return window.s4Num(value, fallback);
    }
    const n = Number(String(value ?? "").replace(/[^\d.-]/g, ""));
    return Number.isFinite(n) ? n : fallback;
  }

  function clamp(value, min, max) {
    return Math.min(max, Math.max(min, value));
  }

  function roundStep(value, step) {
    const safe = Math.max(0.0001, step || 0.05);
    return Math.round(value / safe) * safe;
  }

  function uid(prefix = "pv") {
    return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
  }

  function degToRad(deg) {
    return (deg * Math.PI) / 180;
  }

  function normalizeDeg(deg) {
    return (((num(deg, 0) % 360) + 360) % 360);
  }

  function rotate2D(x, y, deg) {
    const r = degToRad(deg);
    const c = Math.cos(r);
    const s = Math.sin(r);
    return {
      x: (x * c) - (y * s),
      y: (x * s) + (y * c)
    };
  }

  function isoProject(x, y, z, originX, originY, sx, sy, sz) {
    return {
      x: originX + ((x - y) * sx),
      y: originY + ((x + y) * sy) - (z * sz)
    };
  }

  function screenDeltaToWorld(deltaX, deltaY, sx, sy, fitScale) {
    const safeSx = Math.max(0.0001, sx * fitScale);
    const safeSy = Math.max(0.0001, sy * fitScale);
    return {
      dxWorld: (deltaX / (2 * safeSx)) + (deltaY / (2 * safeSy)),
      dyWorld: (deltaY / (2 * safeSy)) - (deltaX / (2 * safeSx))
    };
  }

  function normalizePreviewState(raw) {
    const orientation = raw?.orientation;
    const layoutMode = raw?.layoutMode;
    const allowedLayoutModes = new Set([
      "auto",
      "single-row",
      "double-row",
      "single-column",
      "double-column"
    ]);

    return {
      orientation:
        orientation === "Portrait" || orientation === "Landscape"
          ? orientation
          : "auto",
      layoutMode: allowedLayoutModes.has(layoutMode) ? layoutMode : "auto",
      planeRotationDeg: normalizeDeg(raw?.planeRotationDeg || 0)
    };
  }

  function cfgMessage(key, fallback) {
    const cfg = STEP4.db?.panelModuleConfig || {};
    return cfg?.messages?.[key] || fallback;
  }

  function getPreviewConfig() {
    const cfg = STEP4.db?.panelModuleConfig || {};
    return cfg.preview || {};
  }

  function getPanelModule() {
    return STEP4.modules?.panel || null;
  }

  function getEditorState() {
    return STEP4.state.panel.previewEditor;
  }

  function getAppliedOptions() {
    STEP4.state.panel.previewApplied = normalizePreviewState(STEP4.state.panel.previewApplied);
    return STEP4.state.panel.previewApplied;
  }

  function setAppliedOptions(next) {
    STEP4.state.panel.previewApplied = normalizePreviewState(next);
  }

  function isDebugHitboxEnabled() {
    try {
      return localStorage.getItem(PREVIEW.debugStorageKey) === "1";
    } catch {
      return false;
    }
  }

  function setDebugHitboxEnabled(value) {
    try {
      localStorage.setItem(PREVIEW.debugStorageKey, value ? "1" : "0");
    } catch {}
  }

  function orientationLabel(value) {
    if (value === "Portrait") return "عمودی";
    if (value === "Landscape") return "افقی";
    return "خودکار";
  }

  function layoutModeLabel(value) {
    if (value === "single-row") return "تک‌ردیفه";
    if (value === "double-row") return "دو‌ردیفه";
    if (value === "single-column") return "تک‌ستونه";
    if (value === "double-column") return "دو‌ستونه";
    return "خودکار";
  }

  function planeRotationLabel(value) {
    return `${Math.round(normalizeDeg(value))}°`;
  }

  function readDraftOptions() {
    const orientationEl = document.getElementById("panel_preview_orientation");
    const layoutModeEl = document.getElementById("panel_preview_layout_mode");
    const planeRotationEl = document.getElementById("panel_preview_plane_rotation");
    const applied = getAppliedOptions();

    return normalizePreviewState({
      orientation: orientationEl?.value || applied.orientation,
      layoutMode: layoutModeEl?.value || applied.layoutMode,
      planeRotationDeg: planeRotationEl?.value ?? applied.planeRotationDeg
    });
  }

  function syncInputsFromAppliedState() {
    const applied = getAppliedOptions();
    const orientationEl = document.getElementById("panel_preview_orientation");
    const layoutModeEl = document.getElementById("panel_preview_layout_mode");
    const planeRotationEl = document.getElementById("panel_preview_plane_rotation");

    if (orientationEl) orientationEl.value = applied.orientation;
    if (layoutModeEl) layoutModeEl.value = applied.layoutMode;
    if (planeRotationEl) planeRotationEl.value = String(applied.planeRotationDeg);
  }

  function line(p1, p2, stroke, width = 1, dash = "") {
    return `
      <line
        x1="${p1.x.toFixed(1)}"
        y1="${p1.y.toFixed(1)}"
        x2="${p2.x.toFixed(1)}"
        y2="${p2.y.toFixed(1)}"
        stroke="${stroke}"
        stroke-width="${width}"
        ${dash ? `stroke-dasharray="${dash}"` : ""}
      />
    `;
  }

  function polygon(points, attrs) {
    const d = points.map(point => `${point.x.toFixed(1)},${point.y.toFixed(1)}`).join(" ");
    return `<polygon points="${d}" ${attrs}></polygon>`;
  }

  function quad(points, fill, stroke, opacity = 1, strokeWidth = 1) {
    const d = points.map(point => `${point.x.toFixed(1)},${point.y.toFixed(1)}`).join(" ");
    return `
      <polygon
        points="${d}"
        fill="${fill}"
        stroke="${stroke}"
        stroke-width="${strokeWidth}"
        opacity="${opacity}"
      />
    `;
  }

  function text(x, y, value, size = 12, weight = 700, fill = "#24364a", anchor = "start") {
    return `
      <text
        x="${x.toFixed(1)}"
        y="${y.toFixed(1)}"
        font-size="${size}"
        font-weight="${weight}"
        fill="${fill}"
        text-anchor="${anchor}"
      >${value}</text>
    `;
  }

  function createBoundsTracker() {
    return {
      minX: Infinity,
      minY: Infinity,
      maxX: -Infinity,
      maxY: -Infinity,
      add(point) {
        this.minX = Math.min(this.minX, point.x);
        this.minY = Math.min(this.minY, point.y);
        this.maxX = Math.max(this.maxX, point.x);
        this.maxY = Math.max(this.maxY, point.y);
      }
    };
  }

  function renderAxes(env, bounds) {
    const base = isoProject(0, 0, 0, env.originX, env.originY, env.sx, env.sy, env.sz);
    const south = isoProject(0, 7, 0, env.originX, env.originY, env.sx, env.sy, env.sz);
    const east = isoProject(7, 0, 0, env.originX, env.originY, env.sx, env.sy, env.sz);
    const up = isoProject(0, 0, 4, env.originX, env.originY, env.sx, env.sy, env.sz);

    [base, south, east, up].forEach(point => bounds.add(point));

    return `
      ${line(base, south, "#1d9bf0", 2.4)}
      ${line(base, east, "#ff4d6d", 2.4)}
      ${line(base, up, "#16a34a", 2.4)}
      ${text(south.x - 24, south.y + 14, "جنوب", 11, 900, "#1d9bf0")}
      ${text(east.x + 10, east.y + 4, "شرق", 11, 900, "#ff4d6d")}
      ${text(up.x - 12, up.y - 10, "ارتفاع", 11, 900, "#16a34a")}
    `;
  }

  function prioritizeZones(zoneLayouts) {
    return [...(zoneLayouts || [])].sort((a, b) => {
      const aId = String(a?.zone?.id || a?.zoneId || "");
      const bId = String(b?.zone?.id || b?.zoneId || "");
      const aPrimary = aId === "zone_main" ? 1 : 0;
      const bPrimary = bId === "zone_main" ? 1 : 0;
      if (aPrimary !== bPrimary) return bPrimary - aPrimary;

      const aPlaced = num(a?.placed, 0);
      const bPlaced = num(b?.placed, 0);
      if (aPlaced !== bPlaced) return bPlaced - aPlaced;

      return 0;
    });
  }

  function getForcedOrientation(zoneLayout, appliedOrientation, calcOrientation) {
    if (appliedOrientation === "Portrait" || appliedOrientation === "Landscape") return appliedOrientation;
    if (zoneLayout?.orientation === "Portrait" || zoneLayout?.orientation === "Landscape") return zoneLayout.orientation;
    if (calcOrientation === "Portrait" || calcOrientation === "Landscape") return calcOrientation;
    return "Portrait";
  }

  function getZoneTiltDeg(zoneLayout) {
    const raw =
      zoneLayout?.zone?.panelTiltDeg ??
      zoneLayout?.zone?.paneld ??
      zoneLayout?.zone?.panelD ??
      zoneLayout?.zone?.tiltDeg ??
      zoneLayout?.zone?.tilt ??
      PREVIEW.defaultTiltDeg;

    return clamp(num(raw, PREVIEW.defaultTiltDeg), 0, 85);
  }

  function getPanelSizeForOrientation(zoneLayout, forcedOrientation) {
    const a = Math.max(0, num(zoneLayout?.panelLengthM));
    const b = Math.max(0, num(zoneLayout?.panelWidthM));

    if (!(a > 0 && b > 0)) {
      return { widthM: 0, depthM: 0 };
    }

    const longSide = Math.max(a, b);
    const shortSide = Math.min(a, b);

    return forcedOrientation === "Portrait"
      ? { widthM: shortSide, depthM: longSide }
      : { widthM: longSide, depthM: shortSide };
  }

  function getZoneUsableRect(zoneLayout) {
    const zone = zoneLayout?.zone || {};
    const lengthM = Math.max(0, num(zone.lengthM));
    const widthM = Math.max(0, num(zone.widthM));
    const edge = Math.max(0, num(zone.edgeMarginM));
    const walkway = Math.max(0, num(zone.walkwayM));

    return {
      xMin: edge,
      xMax: Math.max(edge, lengthM - edge),
      yMin: edge,
      yMax: Math.max(edge, widthM - edge - walkway),
      lengthM,
      widthM,
      edge,
      walkway
    };
  }

  function getZonePlaneRotationDeg(zoneLayout, appliedOptions) {
    const zone = zoneLayout?.zone || {};
    const zoneDeg =
      zone.planeRotationDeg ??
      zone.zoneRotationDeg ??
      zone.surfaceAzimuthDeg ??
      zone.azimuthDeg;

    if (zoneDeg !== undefined && zoneDeg !== null && String(zoneDeg).trim() !== "") {
      return normalizeDeg(zoneDeg);
    }

    return normalizeDeg(appliedOptions?.planeRotationDeg || 0);
  }

  function localToWorldPoint(zoneEnv, localX, localY, z) {
    const rotated = rotate2D(localX, localY, zoneEnv.planeRotationDeg);
    return isoProject(
      zoneEnv.baseX + rotated.x,
      zoneEnv.baseY + rotated.y,
      z,
      zoneEnv.originX,
      zoneEnv.originY,
      zoneEnv.sx,
      zoneEnv.sy,
      zoneEnv.sz
    );
  }

  function clampItemToZone(item, zoneLayout) {
    if (!item || !zoneLayout) return item;

    const usable = getZoneUsableRect(zoneLayout);
    const halfW = item.widthM / 2;
    const halfD = item.depthM / 2;

    item.x = clamp(item.x, usable.xMin + halfW, usable.xMax - halfW);
    item.y = clamp(item.y, usable.yMin + halfD, usable.yMax - halfD);
    item.x = roundStep(item.x, PREVIEW.gridStepM);
    item.y = roundStep(item.y, PREVIEW.gridStepM);

    return item;
  }

  function createLayoutSignature(calc, panel, applied) {
    const zones = calc?.layout?.zoneLayouts || [];
    const zoneSig = zones.map(zone => {
      const z = zone.zone || {};
      return [
        zone.zoneId || "",
        num(z.lengthM),
        num(z.widthM),
        num(z.edgeMarginM),
        num(z.walkwayM),
        num(z.rowSpacingM),
        num(z.panelTiltDeg ?? z.paneld ?? PREVIEW.defaultTiltDeg),
        num(zone.placed),
        num(zone.cols),
        num(zone.rows),
        num(zone.usedRows),
        zone.orientation || "",
        num(zone.panelLengthM),
        num(zone.panelWidthM)
      ].join(":");
    }).join("|");

    return [
      panel?.Panelbrand || "",
      panel?.series || "",
      panel?.model || "",
      panel?.power_w || "",
      num(calc?.totalPanels),
      calc?.layout?.orientation || "",
      applied.orientation || "",
      applied.layoutMode || "",
      normalizeDeg(applied.planeRotationDeg || 0),
      zoneSig
    ].join("~");
  }

  function getZoneMap(calc) {
    const map = new Map();
    (calc?.layout?.zoneLayouts || []).forEach(zone => {
      map.set(zone.zoneId || zone.zoneName || uid("zone"), zone);
    });
    return map;
  }

  function getSelectedItem() {
    const editor = getEditorState();
    return editor.items.find(item => item.id === editor.selectedId) || null;
  }

  function setSelectedItem(id) {
    getEditorState().selectedId = id || "";
  }

  function clearSelectedItem() {
    getEditorState().selectedId = "";
  }

  function serializeEditorState() {
    const editor = getEditorState();
    return {
      signature: editor.signature || "",
      selectedId: editor.selectedId || "",
      userEdited: !!editor.userEdited,
      items: (editor.items || []).map(item => ({
        id: String(item.id || uid("pv")),
        zoneId: String(item.zoneId || ""),
        orientation: item.orientation === "Landscape" ? "Landscape" : "Portrait",
        widthM: num(item.widthM, 0),
        depthM: num(item.depthM, 0),
        tiltDeg: clamp(num(item.tiltDeg, PREVIEW.defaultTiltDeg), 0, 85),
        angleDeg: normalizeDeg(item.angleDeg || 0),
        x: num(item.x, 0),
        y: num(item.y, 0)
      }))
    };
  }

  function saveEditorSnapshot() {
    try {
      localStorage.setItem(PREVIEW.storageKey, JSON.stringify(serializeEditorState()));
    } catch (error) {
      console.warn("panel preview save failed:", error);
    }
  }

  function loadEditorSnapshot() {
    try {
      const raw = localStorage.getItem(PREVIEW.storageKey);
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      if (!parsed || !Array.isArray(parsed.items)) return null;
      return parsed;
    } catch (error) {
      console.warn("panel preview load failed:", error);
      return null;
    }
  }

  function clearEditorSnapshot() {
    try {
      localStorage.removeItem(PREVIEW.storageKey);
    } catch (error) {
      console.warn("panel preview clear failed:", error);
    }
  }

  function markEditorEdited() {
    const editor = getEditorState();
    editor.userEdited = true;
    saveEditorSnapshot();
  }

  function getGridShape(zoneLayout, placed, applied, forcedOrientation) {
    const usable = getZoneUsableRect(zoneLayout);
    const size = getPanelSizeForOrientation(zoneLayout, forcedOrientation);
    const gapX = PREVIEW.panelGapX;
    const gapY = Math.max(PREVIEW.panelGapY, num(zoneLayout?.zone?.rowSpacingM, PREVIEW.panelGapY));

    const usableW = Math.max(0, usable.xMax - usable.xMin);
    const usableD = Math.max(0, usable.yMax - usable.yMin);

    const maxCols = size.widthM > 0
      ? Math.max(1, Math.floor((usableW + gapX) / Math.max(0.001, size.widthM + gapX)))
      : 1;

    const maxRows = size.depthM > 0
      ? Math.max(1, Math.floor((usableD + gapY) / Math.max(0.001, size.depthM + gapY)))
      : 1;

    let best = null;

    for (let rows = 1; rows <= maxRows; rows += 1) {
      for (let cols = 1; cols <= maxCols; cols += 1) {
        const capacity = rows * cols;
        if (capacity < placed) continue;

        if (applied.layoutMode === "single-row" && rows !== 1) continue;
        if (applied.layoutMode === "double-row" && rows > 2) continue;
        if (applied.layoutMode === "single-column" && cols !== 1) continue;
        if (applied.layoutMode === "double-column" && cols > 2) continue;

        const waste = capacity - placed;
        const balancePenalty = Math.abs(cols - rows);
        const score = (waste * 1000) + balancePenalty;

        if (!best || score < best.score) {
          best = { cols, rows, gapX, gapY, score };
        }
      }
    }

    if (!best) {
      const cols = Math.min(maxCols, Math.max(1, Math.ceil(Math.sqrt(placed))));
      const rows = Math.min(maxRows, Math.ceil(placed / Math.max(1, cols)));
      best = { cols, rows, gapX, gapY, score: 0 };
    }

    return {
      cols: Math.max(1, best.cols),
      rows: Math.max(1, best.rows),
      gapX,
      gapY,
      visiblePlaced: Math.min(placed, Math.max(1, best.cols * best.rows)),
      size,
      usable
    };
  }

  function getRenderedCountByZone(calc) {
    const counts = new Map();
    let remaining = Math.max(0, num(calc?.totalPanels, 0));
    const zoneLayouts = prioritizeZones(calc?.layout?.zoneLayouts || []);

    zoneLayouts.forEach(zoneLayout => {
      const zoneId = zoneLayout.zoneId || zoneLayout.zoneName || uid("zone");
      const zoneCapacity = Math.max(0, num(zoneLayout?.placed, 0));
      const rendered = Math.min(zoneCapacity, remaining);
      counts.set(zoneId, rendered);
      remaining -= rendered;
    });

    return counts;
  }

  function seedItemsFromCalc(calc) {
    const applied = getAppliedOptions();
    const items = [];
    const zoneLayouts = prioritizeZones(calc?.layout?.zoneLayouts || []);
    let remaining = Math.max(0, num(calc?.totalPanels, 0));

    zoneLayouts.forEach(zoneLayout => {
      if (remaining <= 0) return;

      const zoneCapacity = Math.max(0, num(zoneLayout?.placed, 0));
      const placed = Math.min(zoneCapacity, remaining);
      if (!placed) return;

      const forcedOrientation = getForcedOrientation(
        zoneLayout,
        applied.orientation,
        calc?.layout?.orientation || "auto"
      );

      const grid = getGridShape(zoneLayout, placed, applied, forcedOrientation);
      const size = grid.size;
      const usable = grid.usable;

      if (!(size.widthM > 0 && size.depthM > 0)) return;

      const gridW = (grid.cols * size.widthM) + ((grid.cols - 1) * grid.gapX);
      const gridD = (grid.rows * size.depthM) + ((grid.rows - 1) * grid.gapY);

      const startX = usable.xMax - Math.max(0, ((usable.xMax - usable.xMin) - gridW) / 2) - (size.widthM / 2);
      const startY = usable.yMin + Math.max(0, ((usable.yMax - usable.yMin) - gridD) / 2) + (size.depthM / 2);

      for (let i = 0; i < placed; i += 1) {
        const rowIndex = Math.floor(i / grid.cols);
        const colIndex = i % grid.cols;

        items.push({
          id: uid("pv"),
          zoneId: zoneLayout.zoneId,
          orientation: forcedOrientation,
          widthM: size.widthM,
          depthM: size.depthM,
          tiltDeg: getZoneTiltDeg(zoneLayout),
          angleDeg: 0,
          x: roundStep(startX - (colIndex * (size.widthM + grid.gapX)), PREVIEW.gridStepM),
          y: roundStep(startY + (rowIndex * (size.depthM + grid.gapY)), PREVIEW.gridStepM)
        });
      }

      remaining -= placed;
    });

    return items;
  }

  function restoreEditorSnapshotIfPossible(calc, panel, signature) {
    const snapshot = loadEditorSnapshot();
    if (!snapshot) return false;
    if (String(snapshot.signature || "") !== String(signature)) return false;

    const zoneMap = getZoneMap(calc);
    const items = [];

    snapshot.items.forEach(item => {
      const zoneLayout = zoneMap.get(item.zoneId);
      if (!zoneLayout) return;

      const restored = {
        id: String(item.id || uid("pv")),
        zoneId: String(item.zoneId || ""),
        orientation: item.orientation === "Landscape" ? "Landscape" : "Portrait",
        widthM: Math.max(0, num(item.widthM, 0)),
        depthM: Math.max(0, num(item.depthM, 0)),
        tiltDeg: clamp(num(item.tiltDeg, PREVIEW.defaultTiltDeg), 0, 85),
        angleDeg: normalizeDeg(item.angleDeg || 0),
        x: num(item.x, 0),
        y: num(item.y, 0)
      };

      clampItemToZone(restored, zoneLayout);
      items.push(restored);
    });

    if (!items.length && Math.max(0, num(calc?.totalPanels, 0)) > 0) {
      return false;
    }

    const editor = getEditorState();
    editor.items = items;
    editor.selectedId = items.some(item => item.id === snapshot.selectedId)
      ? snapshot.selectedId
      : (items[0]?.id || "");
    editor.signature = signature;
    editor.userEdited = !!snapshot.userEdited;
    saveEditorSnapshot();
    return true;
  }

  function syncEditorWithCalc(calc, panel) {
    const applied = getAppliedOptions();
    const signature = createLayoutSignature(calc, panel, applied);
    const editor = getEditorState();

    const needsHardRebuild =
      !Array.isArray(editor.items) ||
      editor.signature !== signature;

    if (!needsHardRebuild) {
      return;
    }

    if (restoreEditorSnapshotIfPossible(calc, panel, signature)) {
      return;
    }

    editor.items = seedItemsFromCalc(calc);
    editor.selectedId = editor.items[0]?.id || "";
    editor.signature = signature;
    editor.userEdited = false;
    saveEditorSnapshot();
  }

  function addPanelFromSelection(calc) {
    const editor = getEditorState();
    const zoneMap = getZoneMap(calc);
    const selected = getSelectedItem();

    const baseZone =
      (selected && zoneMap.get(selected.zoneId)) ||
      prioritizeZones(calc?.layout?.zoneLayouts || [])[0];

    if (!baseZone) return;

    const applied = getAppliedOptions();
    const forcedOrientation = selected?.orientation || getForcedOrientation(
      baseZone,
      applied.orientation,
      calc?.layout?.orientation || "auto"
    );

    const size = getPanelSizeForOrientation(baseZone, forcedOrientation);
    const usable = getZoneUsableRect(baseZone);

    const item = {
      id: uid("pv"),
      zoneId: baseZone.zoneId,
      orientation: forcedOrientation,
      widthM: size.widthM,
      depthM: size.depthM,
      tiltDeg: getZoneTiltDeg(baseZone),
      angleDeg: selected?.angleDeg || 0,
      x: selected?.x || (usable.xMax - (size.widthM / 2)),
      y: selected?.y || (usable.yMin + (size.depthM / 2))
    };

    clampItemToZone(item, baseZone);
    editor.items.push(item);
    editor.selectedId = item.id;
    markEditorEdited();
  }

  function deleteSelectedPanel() {
    const editor = getEditorState();
    if (!editor.selectedId) return;

    editor.items = editor.items.filter(item => item.id !== editor.selectedId);
    editor.selectedId = editor.items[0]?.id || "";
    markEditorEdited();
  }

  function rotateSelectedPanel(deltaDeg) {
    const selected = getSelectedItem();
    if (!selected) return;
    selected.angleDeg = normalizeDeg((selected.angleDeg || 0) + deltaDeg);
    markEditorEdited();
  }

  function rotatePlane(deltaDeg, calc, panel) {
    setAppliedOptions({
      ...getAppliedOptions(),
      planeRotationDeg: normalizeDeg(getAppliedOptions().planeRotationDeg + deltaDeg)
    });
    syncInputsFromAppliedState();
    renderPreview(calc, panel);
  }

  function resetEditorFromCalc(calc, panel) {
    const editor = getEditorState();
    editor.items = seedItemsFromCalc(calc);
    editor.selectedId = editor.items[0]?.id || "";
    editor.signature = createLayoutSignature(calc, panel, getAppliedOptions());
    editor.userEdited = false;
    saveEditorSnapshot();
  }

  function renderPanel3D(item, zoneEnv, bounds, selected) {
    const project = (x, y, z) => {
      const point = localToWorldPoint(zoneEnv, x, y, z);
      bounds.add(point);
      return point;
    };

    const debugHitbox = isDebugHitboxEnabled();
    const widthHalf = item.widthM / 2;
    const depthHalf = item.depthM / 2;
    const tiltDeg = clamp(num(item.tiltDeg, PREVIEW.defaultTiltDeg), 0, 85);
    const azimuthDeg = num(item.angleDeg, 0);

    const widthDir = rotate2D(1, 0, azimuthDeg);
    const depthDir = rotate2D(0, -1, azimuthDeg);

    const rise = Math.tan(degToRad(tiltDeg)) * item.depthM;
    const southHeight = PREVIEW.southEdgeHeightM;
    const northHeight = southHeight + rise;
    const center = { x: item.x, y: item.y };

    const southCenter = {
      x: center.x - (depthDir.x * depthHalf),
      y: center.y - (depthDir.y * depthHalf)
    };

    const northCenter = {
      x: center.x + (depthDir.x * depthHalf),
      y: center.y + (depthDir.y * depthHalf)
    };

    const southLeft = {
      x: southCenter.x - (widthDir.x * widthHalf),
      y: southCenter.y - (widthDir.y * widthHalf)
    };

    const southRight = {
      x: southCenter.x + (widthDir.x * widthHalf),
      y: southCenter.y + (widthDir.y * widthHalf)
    };

    const northLeft = {
      x: northCenter.x - (widthDir.x * widthHalf),
      y: northCenter.y - (widthDir.y * widthHalf)
    };

    const northRight = {
      x: northCenter.x + (widthDir.x * widthHalf),
      y: northCenter.y + (widthDir.y * widthHalf)
    };

    const bSL = project(southLeft.x, southLeft.y, 0);
    const bSR = project(southRight.x, southRight.y, 0);
    const bNL = project(northLeft.x, northLeft.y, 0);
    const bNR = project(northRight.x, northRight.y, 0);

    const tSL = project(southLeft.x, southLeft.y, southHeight);
    const tSR = project(southRight.x, southRight.y, southHeight);
    const tNL = project(northLeft.x, northLeft.y, northHeight);
    const tNR = project(northRight.x, northRight.y, northHeight);

    const shadowLift = 0.02;
    const shSL = project(southLeft.x + 0.12, southLeft.y + 0.12, shadowLift);
    const shSR = project(southRight.x + 0.12, southRight.y + 0.12, shadowLift);
    const shNR = project(northRight.x + 0.12, northRight.y + 0.12, shadowLift);
    const shNL = project(northLeft.x + 0.12, northLeft.y + 0.12, shadowLift);

    let svg = "";

    svg += quad(
      [shSL, shSR, shNR, shNL],
      selected ? "rgba(35,60,110,.10)" : "rgba(35,60,110,.08)",
      "transparent",
      1,
      0
    );

    svg += quad(
      [bSL, bSR, tSR, tSL],
      selected ? "rgba(125,145,170,.34)" : "rgba(125,145,170,.24)",
      selected ? "rgba(73,95,125,.95)" : "rgba(73,95,125,.72)",
      1,
      selected ? 1.4 : 1
    );

    svg += quad(
      [bSR, bNR, tNR, tSR],
      selected ? "rgba(108,128,152,.26)" : "rgba(108,128,152,.18)",
      selected ? "rgba(73,95,125,.95)" : "rgba(73,95,125,.66)",
      1,
      selected ? 1.35 : 0.95
    );

    svg += quad(
      [tSL, tSR, tNR, tNL],
      selected ? "rgba(126,176,255,.98)" : "rgba(198,221,255,.98)",
      selected ? "rgba(0,80,255,1)" : "rgba(56,113,255,.95)",
      1,
      selected ? 2.1 : 1.25
    );

    svg += line(bSL, tSL, "rgba(86,103,119,.96)", selected ? 1.7 : 1.05);
    svg += line(bSR, tSR, "rgba(86,103,119,.96)", selected ? 1.7 : 1.05);
    svg += line(bNL, tNL, "rgba(86,103,119,.96)", selected ? 1.5 : 0.95);
    svg += line(bNR, tNR, "rgba(86,103,119,.96)", selected ? 1.5 : 0.95);

    const cells = item.orientation === "Portrait"
      ? { cols: 6, rows: 12 }
      : { cols: 12, rows: 6 };

    for (let gx = 1; gx < cells.cols; gx += 1) {
      const ratio = gx / cells.cols;
      const southPoint = {
        x: southLeft.x + ((southRight.x - southLeft.x) * ratio),
        y: southLeft.y + ((southRight.y - southLeft.y) * ratio)
      };
      const northPoint = {
        x: northLeft.x + ((northRight.x - northLeft.x) * ratio),
        y: northLeft.y + ((northRight.y - northLeft.y) * ratio)
      };

      svg += line(
        project(southPoint.x, southPoint.y, southHeight),
        project(northPoint.x, northPoint.y, northHeight),
        selected ? "rgba(255,255,255,.92)" : "rgba(255,255,255,.80)",
        selected ? 0.95 : 0.65
      );
    }

    for (let gy = 1; gy < cells.rows; gy += 1) {
      const ratio = gy / cells.rows;
      const leftPoint = {
        x: southLeft.x + ((northLeft.x - southLeft.x) * ratio),
        y: southLeft.y + ((northLeft.y - southLeft.y) * ratio)
      };
      const rightPoint = {
        x: southRight.x + ((northRight.x - southRight.x) * ratio),
        y: southRight.y + ((northRight.y - southRight.y) * ratio)
      };
      const z = southHeight + ((northHeight - southHeight) * ratio);

      svg += line(
        project(leftPoint.x, leftPoint.y, z),
        project(rightPoint.x, rightPoint.y, z),
        selected ? "rgba(255,255,255,.92)" : "rgba(255,255,255,.80)",
        selected ? 0.95 : 0.65
      );
    }

    svg += polygon(
      [tSL, tSR, tNR, tNL],
      `
        class="preview-panel-hit"
        data-panel-id="${item.id}"
        fill="${debugHitbox ? "rgba(255,0,0,.14)" : "rgba(0,0,0,0.001)"}"
        stroke="${selected ? "rgba(11,92,255,.85)" : (debugHitbox ? "rgba(255,0,0,.55)" : "rgba(0,0,0,0.001)")}"
        stroke-width="${selected ? "3" : "18"}"
        pointer-events="all"
        style="cursor:grab"
      `
    );

    if (selected) {
      const c = project(center.x, center.y, ((southHeight + northHeight) / 2));
      svg += `
        <circle
          cx="${c.x.toFixed(1)}"
          cy="${c.y.toFixed(1)}"
          r="5"
          fill="#0b5cff"
          stroke="#fff"
          stroke-width="2"
          pointer-events="none"
        />
      `;
    }

    return svg;
  }

  function renderZoneBase(zoneLayout, zoneEnv, bounds, renderedCount = 0) {
    const project = (x, y, z) => {
      const point = localToWorldPoint(zoneEnv, x, y, z);
      bounds.add(point);
      return point;
    };

    const zone = zoneLayout.zone || {};
    const zoneLength = Math.max(1, num(zone.lengthM));
    const zoneWidth = Math.max(1, num(zone.widthM));
    const walkway = Math.max(0, num(zone.walkwayM));

    const zoneNW = project(0, 0, 0);
    const zoneNE = project(zoneLength, 0, 0);
    const zoneSE = project(zoneLength, zoneWidth, 0);
    const zoneSW = project(0, zoneWidth, 0);

    let svg = "";
    svg += quad(
      [zoneNW, zoneNE, zoneSE, zoneSW],
      "rgba(188,214,210,.28)",
      "rgba(112,129,152,.85)",
      1,
      1.3
    );

    const usable = getZoneUsableRect(zoneLayout);
    const usableNW = project(usable.xMin, usable.yMin, 0);
    const usableNE = project(usable.xMax, usable.yMin, 0);
    const usableSE = project(usable.xMax, usable.yMax, 0);
    const usableSW = project(usable.xMin, usable.yMax, 0);

    svg += quad(
      [usableNW, usableNE, usableSE, usableSW],
      "rgba(34,197,94,.03)",
      "rgba(34,197,94,.65)",
      1,
      1
    );

    svg += line(usableNW, usableNE, "rgba(34,197,94,.8)", 1, "7 6");
    svg += line(usableNE, usableSE, "rgba(34,197,94,.8)", 1, "7 6");
    svg += line(usableSE, usableSW, "rgba(34,197,94,.8)", 1, "7 6");
    svg += line(usableSW, usableNW, "rgba(34,197,94,.8)", 1, "7 6");

    if (walkway > 0) {
      const wNW = project(usable.xMin, usable.yMax, 0);
      const wNE = project(usable.xMax, usable.yMax, 0);
      const wSE = project(usable.xMax, usable.yMax + walkway, 0);
      const wSW = project(usable.xMin, usable.yMax + walkway, 0);

      svg += quad(
        [wNW, wNE, wSE, wSW],
        "rgba(245,158,11,.10)",
        "rgba(245,158,11,.85)",
        1,
        1
      );
    }

    const labelPoint = project(0, -0.7, 0);
    const tiltDeg = getZoneTiltDeg(zoneLayout);

    svg += text(
      labelPoint.x,
      labelPoint.y - 4,
      zone.name || zoneLayout.zoneName || "ناحیه اصلی",
      14,
      900,
      "#1c2430"
    );

    svg += text(
      labelPoint.x,
      labelPoint.y + 16,
      `${zoneLength.toFixed(1)}m × ${zoneWidth.toFixed(1)}m | ${tiltDeg.toFixed(0)}° | چیدمان ${num(renderedCount, 0)} / ظرفیت ${num(zoneLayout.placed, 0)} عدد`,
      11,
      700,
      "#5a6677"
    );

    return svg;
  }

  function buildEditorToolbar() {
    const count = getEditorState().items.length;
    const applied = getAppliedOptions();
    const selected = getSelectedItem();
    const debug = isDebugHitboxEnabled();

    return `
      <div class="panel-preview-toolbar" style="display:flex;gap:.5rem;flex-wrap:wrap;align-items:center;margin-bottom:.8rem">
        <button type="button" class="secondary" data-preview-action="add">+ افزودن پنل</button>
        <button type="button" class="secondary" data-preview-action="delete" ${selected ? "" : "disabled"}>حذف پنل</button>
        <button type="button" class="secondary" data-preview-action="rotate-left" ${selected ? "" : "disabled"}>15°- پنل</button>
        <button type="button" class="secondary" data-preview-action="rotate-right" ${selected ? "" : "disabled"}>15°+ پنل</button>
        <button type="button" class="secondary" data-preview-action="plane-left">15°- صفحه</button>
        <button type="button" class="secondary" data-preview-action="plane-right">15°+ صفحه</button>
        <button type="button" class="secondary" data-preview-action="debug">${debug ? "خاموش‌کردن محدوده کلیک" : "نمایش محدوده کلیک"}</button>
        <button type="button" class="secondary" data-preview-action="reset">ریست</button>
        <span class="tag ok">تعداد پنل: ${count}</span>
        <span class="tag warn">چرخش صفحه: ${planeRotationLabel(applied.planeRotationDeg)}</span>
        
      </div>
    `;
  }

  function getCurrentWorldMetrics() {
    const world = document.getElementById("panelPreviewWorld");
    if (!world) return null;

    return {
      fitScale: num(world.dataset.fitScale, 1),
      sx: num(world.dataset.sx, 1),
      sy: num(world.dataset.sy, 1)
    };
  }

  function clearPreview() {
    const body = document.getElementById("panelLayoutPreviewBody");
    if (!body) return;
    body.innerHTML = `<div class="muted">${cfgMessage("previewEmpty", "چیدمانی برای نمایش وجود ندارد.")}</div>`;
  }

  function getCurrentCalcAndPanel() {
    const panelModule = getPanelModule();
    const row = panelModule?.firstRow?.();
    const panel = row ? panelModule?.find?.(row) : null;
    const calc = row && panel ? panelModule?.calculate?.(row, panel) : null;
    return { calc, panel };
  }

  function refreshPreviewFromPanelState(force = false) {
    const current = getCurrentCalcAndPanel();
    if (!current.calc || !current.panel) {
      if (force) clearPreview();
      return;
    }
    renderPreview(current.calc, current.panel);
  }

  function onPanelPointerDown(event) {
    const hit = event.currentTarget;
    const itemId = hit.getAttribute("data-panel-id");
    if (!itemId) return;

    const drag = getEditorState().drag;
    drag.active = true;
    drag.pointerId = event.pointerId;
    drag.itemId = itemId;
    drag.startClientX = event.clientX;
    drag.startClientY = event.clientY;
    drag.moved = false;

    setSelectedItem(itemId);
    saveEditorSnapshot();

    hit.style.cursor = "grabbing";
    hit.setPointerCapture?.(event.pointerId);

    event.preventDefault();
    event.stopPropagation();

    const current = getCurrentCalcAndPanel();
    if (current.calc && current.panel) {
      renderPreview(current.calc, current.panel);
    }
  }

  function schedulePreviewRender(calc, panel) {
    if (STEP4.perf.previewRaf) {
      cancelAnimationFrame(STEP4.perf.previewRaf);
    }

    STEP4.perf.previewRaf = requestAnimationFrame(() => {
      STEP4.perf.previewRaf = 0;
      renderPreview(calc, panel);
    });
  }

  function onGlobalPointerMove(event) {
    const drag = getEditorState().drag;
    if (!drag.active || drag.pointerId !== event.pointerId || !drag.itemId) return;

    const item = getEditorState().items.find(entry => entry.id === drag.itemId);
    if (!item) return;

    const metrics = getCurrentWorldMetrics();
    const current = getCurrentCalcAndPanel();
    if (!metrics || !current.calc || !current.panel) return;

    const zoneLayout = (current.calc.layout?.zoneLayouts || []).find(zone => zone.zoneId === item.zoneId);
    if (!zoneLayout) return;

    const applied = getAppliedOptions();
    const planeRotationDeg = getZonePlaneRotationDeg(zoneLayout, applied);

    const dx = event.clientX - drag.startClientX;
    const dy = event.clientY - drag.startClientY;

    if (!drag.moved) {
      const dist = Math.hypot(dx, dy);
      if (dist < PREVIEW.dragThresholdPx) return;
      drag.moved = true;
    }

    const deltaWorld = screenDeltaToWorld(dx, dy, metrics.sx, metrics.sy, metrics.fitScale);
    const deltaLocal = rotate2D(deltaWorld.dxWorld, deltaWorld.dyWorld, -planeRotationDeg);

    drag.startClientX = event.clientX;
    drag.startClientY = event.clientY;

    item.x += deltaLocal.x;
    item.y += deltaLocal.y;

    clampItemToZone(item, zoneLayout);
    markEditorEdited();

    schedulePreviewRender(current.calc, current.panel);
    event.preventDefault();
  }

  function endDrag(pointerId) {
    const drag = getEditorState().drag;
    if (!drag.active || drag.pointerId !== pointerId) return;

    drag.active = false;
    drag.pointerId = null;
    drag.itemId = "";
    drag.moved = false;
    document.body.style.cursor = "";
  }

  function onGlobalPointerUp(event) {
    endDrag(event.pointerId);
  }

  function onPreviewBackgroundPointerDown(event) {
    const target = event.target;
    if (target?.closest?.(".preview-panel-hit")) return;

    clearSelectedItem();
    saveEditorSnapshot();

    const current = getCurrentCalcAndPanel();
    if (current.calc && current.panel) {
      renderPreview(current.calc, current.panel);
    }
  }

  function onPreviewKeyDown(event) {
    const current = getCurrentCalcAndPanel();
    if (!current.calc || !current.panel) return;

    const selected = getSelectedItem();
    if (!selected && event.key !== "Escape") return;

    if (event.key === "Delete" || event.key === "Backspace") {
      event.preventDefault();
      deleteSelectedPanel();
      renderPreview(current.calc, current.panel);
      return;
    }

    if (event.key === "q" || event.key === "Q") {
      event.preventDefault();
      rotateSelectedPanel(-15);
      renderPreview(current.calc, current.panel);
      return;
    }

    if (event.key === "e" || event.key === "E") {
      event.preventDefault();
      rotateSelectedPanel(15);
      renderPreview(current.calc, current.panel);
      return;
    }

    if (event.key === "Escape") {
      event.preventDefault();
      clearSelectedItem();
      saveEditorSnapshot();
      renderPreview(current.calc, current.panel);
    }
  }

  function bindGlobalDragHandlersOnce() {
    if (document.documentElement.dataset.boundPanelPreviewGlobalDrag === "1") return;

    document.documentElement.dataset.boundPanelPreviewGlobalDrag = "1";
    document.addEventListener("pointermove", onGlobalPointerMove, { passive: false });
    document.addEventListener("pointerup", onGlobalPointerUp);
    document.addEventListener("pointercancel", onGlobalPointerUp);
    document.addEventListener("keydown", onPreviewKeyDown);
  }

  function bindEditorActions(calc, panel) {
    const body = document.getElementById("panelLayoutPreviewBody");
    if (!body) return;

    body.querySelectorAll("[data-preview-action]").forEach(button => {
      if (button.dataset.boundPreviewAction === "1") return;
      button.dataset.boundPreviewAction = "1";

      button.addEventListener("click", () => {
        const action = button.getAttribute("data-preview-action");

        if (action === "add") {
          addPanelFromSelection(calc);
          renderPreview(calc, panel);
          return;
        }

        if (action === "delete") {
          deleteSelectedPanel();
          renderPreview(calc, panel);
          return;
        }

        if (action === "rotate-left") {
          rotateSelectedPanel(-15);
          renderPreview(calc, panel);
          return;
        }

        if (action === "rotate-right") {
          rotateSelectedPanel(15);
          renderPreview(calc, panel);
          return;
        }

        if (action === "plane-left") {
          rotatePlane(-15, calc, panel);
          return;
        }

        if (action === "plane-right") {
          rotatePlane(15, calc, panel);
          return;
        }

        if (action === "debug") {
          setDebugHitboxEnabled(!isDebugHitboxEnabled());
          renderPreview(calc, panel);
          return;
        }

        if (action === "reset") {
          resetEditorFromCalc(calc, panel);
          renderPreview(calc, panel);
        }
      });
    });

    body.querySelectorAll(".preview-panel-hit").forEach(hit => {
      if (hit.dataset.boundPreviewHit === "1") return;
      hit.dataset.boundPreviewHit = "1";
      hit.addEventListener("pointerdown", onPanelPointerDown);
    });

    const svg = body.querySelector("#panelPreviewSvg");
    if (svg && svg.dataset.boundPreviewBg !== "1") {
      svg.dataset.boundPreviewBg = "1";
      svg.addEventListener("pointerdown", onPreviewBackgroundPointerDown);
      svg.setAttribute("tabindex", "0");
    }
  }

  function renderPreview(calc, panel) {
    const body = document.getElementById("panelLayoutPreviewBody");
    if (!body) return;

    clearTimeout(STEP4.perf.previewTimer);

    STEP4.perf.previewTimer = setTimeout(() => {
      if (!calc || !panel || !calc.layout?.known) {
        body.innerHTML = `<div class="muted">${cfgMessage("previewNeedZones", "برای نمایش چیدمان، ابعاد واقعی ناحیه نصب را وارد کنید.")}</div>`;
        return;
      }

      const zoneLayouts = prioritizeZones(calc.layout.zoneLayouts || []);
      if (!zoneLayouts.length) {
        body.innerHTML = `<div class="muted">${cfgMessage("previewEmpty", "چیدمانی برای نمایش وجود ندارد.")}</div>`;
        return;
      }

      syncEditorWithCalc(calc, panel);

      const previewCfg = getPreviewConfig();
      const viewW = previewCfg.viewW || PREVIEW.defaultViewW;
      const viewH = previewCfg.viewH || PREVIEW.defaultViewH;
      const applied = getAppliedOptions();
      const editor = getEditorState();
      const renderedCountMap = getRenderedCountByZone(calc);

      const totalZoneWidth = Math.max(10, ...zoneLayouts.map(zone => Math.max(1, num(zone.zone.lengthM))));
      const totalZoneDepth =
        zoneLayouts.reduce((sum, zone) => sum + Math.max(1, num(zone.zone.widthM)), 0) +
        ((zoneLayouts.length - 1) * PREVIEW.zoneGapY);

      const sx = Math.min(46, (viewW - 240) / Math.max(12, totalZoneWidth + totalZoneDepth));
      const sy = sx * 0.52;
      const sz = sx * 0.95;

      const originX = 320;
      const originY = 500;

      let baseY = 0;
      let shownOrientation = applied.orientation;
      let allSvg = "";
      const allBounds = createBoundsTracker();
      const zoneRenderMap = new Map();

      allSvg += renderAxes({ originX, originY, sx, sy, sz }, allBounds);

      zoneLayouts.forEach((zone, index) => {
        const zoneId = zone.zoneId || zone.zoneName || `zone_${index}`;
        const renderedOrientation = getForcedOrientation(
          zone,
          applied.orientation,
          calc.layout?.orientation || "auto"
        );

        if (index === 0) {
          shownOrientation = renderedOrientation;
        }

        const zoneEnv = {
          originX,
          originY,
          sx,
          sy,
          sz,
          baseX: 0,
          baseY,
          planeRotationDeg: getZonePlaneRotationDeg(zone, applied)
        };

        zoneRenderMap.set(zoneId, { zoneLayout: zone, zoneEnv });
        allSvg += renderZoneBase(zone, zoneEnv, allBounds, renderedCountMap.get(zoneId) || 0);
        baseY += Math.max(1, num(zone.zone.widthM)) + PREVIEW.zoneGapY;
      });

      editor.items.forEach(item => {
        const zoneEntry = zoneRenderMap.get(item.zoneId);
        if (!zoneEntry) return;
        const selected = item.id === editor.selectedId;
        allSvg += renderPanel3D(item, zoneEntry.zoneEnv, allBounds, selected);
      });

      if (!Number.isFinite(allBounds.minX)) {
        body.innerHTML = `<div class="muted">${cfgMessage("previewEmpty", "چیدمانی برای نمایش وجود ندارد.")}</div>`;
        return;
      }

      const meta = `
        <div class="panel-layout-meta">
          جهت پنل: <strong>${orientationLabel(shownOrientation)}</strong>
          <span class="sep">|</span>
          چیدمان کل: <strong>${num(calc.totalPanels)}</strong>
          <span class="sep">|</span>
          پنل نمایش‌داده‌شده: <strong>${editor.items.length}</strong>
          <span class="sep">|</span>
          حداکثر قابل چیدمان: <strong>${num(calc.layout.totalMaxPanels)}</strong>
          <span class="sep">|</span>
          نوع نمایش: <strong>${layoutModeLabel(applied.layoutMode)}</strong>
          <span class="sep">|</span>
          چرخش صفحه: <strong>${planeRotationLabel(applied.planeRotationDeg)}</strong>
          
        </div>
      `;

      const toolbar = buildEditorToolbar();
      const rawWidth = Math.max(1, allBounds.maxX - allBounds.minX);
      const rawHeight = Math.max(1, allBounds.maxY - allBounds.minY);

      const fitScale = Math.min(
        (viewW - (PREVIEW.padding * 2)) / rawWidth,
        (viewH - PREVIEW.metaTop - PREVIEW.padding) / rawHeight,
        1
      );

      const tx = PREVIEW.padding - (allBounds.minX * fitScale);
      const ty = PREVIEW.metaTop - (allBounds.minY * fitScale);

      body.innerHTML = `
        ${toolbar}
        ${meta}
        <svg
          id="panelPreviewSvg"
          viewBox="0 0 ${viewW} ${viewH}"
          class="panel-layout-svg"
          style="width:100%;height:auto;touch-action:none;user-select:none;outline:none"
        >
          <g
            id="panelPreviewWorld"
            data-fit-scale="${fitScale.toFixed(6)}"
            data-sx="${sx.toFixed(6)}"
            data-sy="${sy.toFixed(6)}"
            transform="translate(${tx.toFixed(1)} ${ty.toFixed(1)}) scale(${fitScale.toFixed(4)})"
          >
            ${allSvg}
          </g>
        </svg>
      `;

      bindEditorActions(calc, panel);
      saveEditorSnapshot();
    }, getPreviewConfig().delayMs || PREVIEW.defaultDelayMs);
  }

  function applyPreviewOptions() {
    const panelModule = getPanelModule();
    if (!panelModule) return;

    setAppliedOptions(readDraftOptions());
    syncInputsFromAppliedState();

    const row = typeof panelModule.firstRow === "function"
      ? panelModule.firstRow()
      : document.querySelector("#panelTable tbody tr");

    if (!row) {
      clearPreview();
      return;
    }

    if (typeof panelModule.recalcRow === "function") {
      panelModule.recalcRow(row);
    }

    if (typeof panelModule.saveRows === "function") {
      panelModule.saveRows();
    }

    if (typeof window.step4RenderFinalSummary === "function") {
      window.step4RenderFinalSummary();
    }

    refreshPreviewFromPanelState(true);
  }

  function bindPreviewControls() {
    const applyBtn = document.getElementById("panel_preview_apply_btn");
    if (applyBtn && applyBtn.dataset.boundPanelPreviewApply !== "1") {
      applyBtn.dataset.boundPanelPreviewApply = "1";
      applyBtn.addEventListener("click", applyPreviewOptions);
    }

    const planeRotationEl = document.getElementById("panel_preview_plane_rotation");
    if (planeRotationEl && planeRotationEl.dataset.boundPlaneRotation !== "1") {
      planeRotationEl.dataset.boundPlaneRotation = "1";
      planeRotationEl.addEventListener("change", applyPreviewOptions);
    }

    const orientationEl = document.getElementById("panel_preview_orientation");
    if (orientationEl && orientationEl.dataset.boundPreviewOrientation !== "1") {
      orientationEl.dataset.boundPreviewOrientation = "1";
      orientationEl.addEventListener("change", applyPreviewOptions);
    }

    const layoutModeEl = document.getElementById("panel_preview_layout_mode");
    if (layoutModeEl && layoutModeEl.dataset.boundPreviewLayoutMode !== "1") {
      layoutModeEl.dataset.boundPreviewLayoutMode = "1";
      layoutModeEl.addEventListener("change", applyPreviewOptions);
    }
  }

  function bindLiveRefresh() {
    const bind = (el, key) => {
      if (!el || el.dataset[key] === "1") return;
      el.dataset[key] = "1";
      el.addEventListener("input", () => refreshPreviewFromPanelState(false));
      el.addEventListener("change", () => refreshPreviewFromPanelState(false));
    };

    bind(document.getElementById("panelTable"), "boundPanelPreviewLive");
    bind(document.getElementById("installZonesBody"), "boundPanelPreviewZones");
    bind(document.getElementById("invertersTable"), "boundPanelPreviewInv");
  }

  function patchPanelModule() {
    const panelModule = getPanelModule();
    if (!panelModule || panelModule._previewModulePatched) return;

    panelModule._previewModulePatched = true;
    panelModule.readPreviewDraft = readDraftOptions;
    panelModule.previewOptions = getAppliedOptions;
    panelModule.applyPreviewOptions = applyPreviewOptions;
    panelModule.renderPreview = renderPreview;
    panelModule.refreshPreviewFromState = refreshPreviewFromPanelState;
    panelModule.initPreviewControls = function initPreviewControls() {
      syncInputsFromAppliedState();
      bindPreviewControls();
      bindLiveRefresh();
      refreshPreviewFromPanelState(false);
    };

    const wrap = (name, afterForce = true) => {
      const original = typeof panelModule[name] === "function" ? panelModule[name].bind(panelModule) : null;
      if (!original || panelModule[`_preview_${name}_wrapped`]) return;

      panelModule[`_preview_${name}_wrapped`] = true;
      panelModule[name] = function (...args) {
        const result = original(...args);
        refreshPreviewFromPanelState(afterForce);
        return result;
      };
    };

    if (typeof panelModule.init === "function" && !panelModule._preview_init_wrapped) {
      const originalInit = panelModule.init.bind(panelModule);
      panelModule._preview_init_wrapped = true;
      panelModule.init = async function (...args) {
        const result = await originalInit(...args);
        this.initPreviewControls?.();
        refreshPreviewFromPanelState(true);
        return result;
      };
    }

    wrap("apply", true);
    wrap("recalcRow", true);
    wrap("sync", true);
    wrap("addRow", true);
  }

  function bootPreviewModule() {
    setAppliedOptions(getAppliedOptions());
    syncInputsFromAppliedState();
    bindPreviewControls();
    bindGlobalDragHandlersOnce();
    bindLiveRefresh();
    patchPanelModule();

    setTimeout(() => {
      refreshPreviewFromPanelState(false);
    }, 0);
  }

  window.panelPreviewRender = renderPreview;
  window.panelPreviewRefreshFromState = refreshPreviewFromPanelState;
  window.panelPreviewClearSavedState = clearEditorSnapshot;
  window.panelPreviewSetDebugHitbox = function (value) {
    setDebugHitboxEnabled(!!value);
    refreshPreviewFromPanelState(true);
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bootPreviewModule, { once: true });
  } else {
    bootPreviewModule();
  }
})();