(() => {
  const I = window.REUSS_I18N;
  const S = window.REUSS_SYMBOLOGY;
  const P = window.REUSS_POLYGONS;
  const Lyr = window.REUSS_LAYERS;
  const Insp = window.REUSS_INSPECTOR;
  const Dock = window.REUSS_DOCK;

  let bundle = null;
  let map = null;
  let defaultBounds = [[50.34, 11.42], [50.99, 12.18]];
  let searchIndex = [];

  const state = {
    plate: null,
    base: "atlas",
    opacity: 75,
    poly: "territories_1870",
    corridors: ["rivers"],
    points: ["elevation_peaks", "climate_stations"],
    yearMin: 999,
    yearMax: 1870,
    entity: null,
    dock: null,
    corr: null
  };

  async function loadBundle() {
    if (window.REUSS_ATLAS) return window.REUSS_ATLAS;
    const res = await fetch("data/atlas_bundle.json");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
  }

  async function bootstrap() {
    try {
      bundle = await loadBundle();
    } catch (err) {
      document.getElementById("map").innerHTML = `<div style="padding:24px;font-family:var(--serif)">Atlas-Daten konnten nicht geladen werden (${String(err)}).</div>`;
      return;
    }

    if (bundle.meta && Array.isArray(bundle.meta.bounds)) {
      defaultBounds = bundle.meta.bounds;
    }

    initTheme();
    I.setLang("de");
    initMap();

    P.init(map, bundle, { onSelectEntity: handleSelectEntity });
    Lyr.init(map, bundle, { onSelectEntity: handleSelectEntity });
    Insp.init(bundle, { onNavigateEntity: handleNavigateEntity });
    Dock.init(bundle, {
      onSelectPlace: (placeId, zoomTo) => handleNavigateEntity({ type: "place", id: placeId, zoomTo }),
      onSelectEntity: (sel) => handleNavigateEntity(sel),
      onCorrChange: (cid) => { state.corr = cid; writeHash(); },
      onResize: () => setTimeout(() => map.invalidateSize(), 60)
    });

    buildSearchIndex();
    buildRailControls();
    bindTopbarControls();
    bindKeyboard();

    const parsed = readHash();
    if (parsed.hasHash) {
      applyParsedState(parsed);
    } else if (Array.isArray(bundle.plates) && bundle.plates.length) {
      applyPlate(bundle.plates[0].id, false);
    } else {
      syncAllViews(false);
    }

    window.addEventListener("hashchange", () => {
      const next = readHash();
      if (next.hasHash) applyParsedState(next);
    });

    if (window.innerWidth <= 960) {
      document.getElementById("btn-rail-toggle").setAttribute("aria-expanded", "false");
    }
    if (window.innerWidth < 720) {
      const plate = document.getElementById("legend-plate");
      if (plate) plate.classList.add("is-collapsed");
      const legBtn = document.getElementById("btn-legend-toggle");
      if (legBtn) legBtn.setAttribute("aria-expanded", "false");
    }
  }

  function initTheme() {
    const saved = safeStorageGet("reuss_atlas_theme");
    if (saved === "dark" || saved === "light") {
      document.documentElement.setAttribute("data-theme", saved);
    }
    if (window.matchMedia) {
      window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
        if (!document.documentElement.getAttribute("data-theme") && map) {
          P.refreshTheme();
          Lyr.refreshTheme();
          renderLegend();
          Insp.rerender();
          if (Dock.isOpen()) Dock.render();
        }
      });
    }
  }

  function safeStorageGet(k) {
    try { return localStorage.getItem(k); } catch { return null; }
  }

  function safeStorageSet(k, v) {
    try { localStorage.setItem(k, v); } catch { }
  }

  function initMap() {
    map = L.map("map", {
      zoomControl: false,
      minZoom: 8,
      maxZoom: 16,
      preferCanvas: true,
      maxBounds: [[49.95, 10.65], [51.35, 12.95]],
      maxBoundsViscosity: 0.7
    });

    map.fitBounds(defaultBounds, { padding: [18, 18] });
    L.control.scale({ metric: true, imperial: false, position: "bottomright" }).addTo(map);

    const coordEl = document.getElementById("coord-readout");
    map.on("mousemove", (ev) => {
      if (coordEl) {
        coordEl.textContent = `${ev.latlng.lat.toFixed(4)}° N  ${ev.latlng.lng.toFixed(4)}° E`;
      }
    });

    map.on("click", () => {
      P.clearHighlight();
      Insp.close();
      state.entity = null;
      writeHash();
    });
  }

  function buildRailControls() {
    const counts = (bundle.meta && bundle.meta.counts) || {};
    const cEl = document.getElementById("rail-corpus-count");
    if (cEl && counts.villages_fluren) {
      cEl.textContent = `${I.fmtInt(counts.villages_fluren)} Fluren`;
    }

    const platesEl = document.getElementById("plates-list");
    const plates = Array.isArray(bundle.plates) ? bundle.plates : [];
    platesEl.innerHTML = plates.map((pl) => `
      <button type="button" class="plate-btn" data-plate-id="${esc(pl.id)}" role="option" aria-selected="false">
        <span class="plate-num">${esc(pl.num || "")}</span>
        <span>${esc(I.getLang() === "en" ? (pl.en || pl.de) : (pl.de || pl.en))}</span>
      </button>
    `).join("");

    platesEl.querySelectorAll(".plate-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        applyPlate(btn.dataset.plateId, true);
        closeMobileRail();
      });
    });

    const polyEl = document.getElementById("polygon-modes");
    polyEl.innerHTML = S.POLYGON_MODES.map((m) => `
      <label class="mode-row" data-poly-row="${esc(m.id)}">
        <input type="radio" name="poly-mode" value="${esc(m.id)}">
        <span class="mode-swatch" style="background:${m.swatch}"></span>
        <span class="mode-label">${esc(I.t(m.i18n))}</span>
      </label>
    `).join("");

    polyEl.querySelectorAll("input[name='poly-mode']").forEach((inp) => {
      inp.addEventListener("change", () => {
        state.plate = null;
        state.poly = inp.value;
        P.setMode(state.poly);
        syncRailState();
        renderLegend();
        writeHash();
      });
    });

    const corrEl = document.getElementById("corridor-list");
    corrEl.innerHTML = S.CORRIDOR_LAYERS.map((c) => `
      <label class="check-row" data-corr-row="${esc(c.id)}">
        <input type="checkbox" value="${esc(c.id)}">
        <span class="legend-line" style="border-top-color:${c.color}"></span>
        <span class="check-label">${esc(I.t(c.i18n))}</span>
      </label>
    `).join("");

    corrEl.querySelectorAll("input[type='checkbox']").forEach((inp) => {
      inp.addEventListener("change", () => {
        state.plate = null;
        Lyr.toggleCorridor(inp.value, inp.checked);
        state.corridors = Lyr.getActiveCorridors();
        syncRailState();
        renderLegend();
        writeHash();
      });
    });

    const ptsEl = document.getElementById("point-layers-list");
    ptsEl.innerHTML = S.POINT_LAYERS.map((l) => `
      <label class="check-row" data-pt-row="${esc(l.id)}">
        <input type="checkbox" value="${esc(l.id)}">
        <span class="layer-glyph">${S.pointGlyphSvg(l.id, 15)}</span>
        <span class="check-label">${esc(I.t(l.i18n))}</span>
        <span class="row-count" data-pt-count="${esc(l.id)}"></span>
      </label>
    `).join("");

    ptsEl.querySelectorAll("input[type='checkbox']").forEach((inp) => {
      inp.addEventListener("change", () => {
        state.plate = null;
        Lyr.togglePointLayer(inp.value, inp.checked);
        state.points = Lyr.getActivePointLayers();
        syncRailState();
        renderLegend();
        writeHash();
      });
    });
  }

  function bindTopbarControls() {
    document.querySelectorAll("[data-basemap]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.base = btn.dataset.basemap;
        P.setBasemap(state.base);
        syncBasemapControls();
        renderLegend();
        writeHash();
      });
    });

    const opSlider = document.getElementById("overlay-opacity");
    const opVal = document.getElementById("overlay-opacity-val");
    opSlider.addEventListener("input", () => {
      state.opacity = Number(opSlider.value);
      opVal.textContent = `${state.opacity} %`;
      P.setOverlayOpacity(state.opacity);
      writeHash();
    });

    document.getElementById("btn-rail-toggle").addEventListener("click", () => {
      const ws = document.getElementById("workspace");
      const bd = document.getElementById("rail-backdrop");
      if (window.innerWidth <= 960) {
        const open = ws.classList.toggle("is-rail-open");
        bd.hidden = !open;
        document.getElementById("btn-rail-toggle").setAttribute("aria-expanded", String(open));
      } else {
        const collapsed = ws.classList.toggle("is-rail-collapsed");
        document.getElementById("btn-rail-toggle").setAttribute("aria-expanded", String(!collapsed));
        setTimeout(() => map.invalidateSize(), 180);
      }
    });

    document.getElementById("rail-backdrop").addEventListener("click", closeMobileRail);

    document.getElementById("btn-zoom-in").addEventListener("click", () => map.zoomIn());
    document.getElementById("btn-zoom-out").addEventListener("click", () => map.zoomOut());
    document.getElementById("btn-zoom-reset").addEventListener("click", () => {
      map.fitBounds(defaultBounds, { padding: [18, 18] });
    });

    document.getElementById("btn-legend-toggle").addEventListener("click", () => {
      const plate = document.getElementById("legend-plate");
      const collapsed = plate.classList.toggle("is-collapsed");
      document.getElementById("btn-legend-toggle").setAttribute("aria-expanded", String(!collapsed));
    });

    document.getElementById("btn-inspector-close").addEventListener("click", () => {
      P.clearHighlight();
      Insp.close();
      state.entity = null;
      writeHash();
    });

    document.getElementById("btn-dock-toggle").addEventListener("click", () => {
      if (Dock.isOpen()) {
        Dock.close();
        state.dock = null;
      } else {
        Dock.open(state.dock || "transect");
        state.dock = Dock.getTab();
      }
      writeHash();
    });

    document.getElementById("btn-dock-close").addEventListener("click", () => {
      Dock.close();
      state.dock = null;
      writeHash();
    });

    document.querySelectorAll(".dock-tab").forEach((tab) => {
      tab.addEventListener("click", () => {
        Dock.setTab(tab.dataset.dock);
        state.dock = tab.dataset.dock;
        writeHash();
      });
    });

    document.getElementById("btn-clear-points").addEventListener("click", () => {
      state.plate = null;
      state.points = [];
      Lyr.setPointLayers([]);
      syncRailState();
      renderLegend();
      writeHash();
    });

    const yMin = document.getElementById("year-min");
    const yMax = document.getElementById("year-max");
    const syncYears = () => {
      let a = Number(yMin.value);
      let b = Number(yMax.value);
      if (a > b) [a, b] = [b, a];
      state.yearMin = a;
      state.yearMax = b;
      document.getElementById("timeline-readout").textContent = `${a}–${b}`;
      Lyr.setYearRange(a, b);
      updatePointCounts();
      renderLegend();
      writeHash();
    };
    yMin.addEventListener("input", syncYears);
    yMax.addEventListener("input", syncYears);

    document.getElementById("btn-reset-years").addEventListener("click", () => {
      yMin.value = "999";
      yMax.value = "1870";
      syncYears();
    });

    document.getElementById("btn-lang").addEventListener("click", () => {
      I.setLang(I.getLang() === "de" ? "en" : "de");
      buildRailControls();
      syncRailState();
      renderLegend();
      Insp.rerender();
      if (Dock.isOpen()) Dock.render();
    });

    document.getElementById("btn-theme").addEventListener("click", () => {
      const next = S.isDark() ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      safeStorageSet("reuss_atlas_theme", next);
      P.refreshTheme();
      Lyr.refreshTheme();
      renderLegend();
      Insp.rerender();
      if (Dock.isOpen()) Dock.render();
    });

    bindSearch();
  }

  function closeMobileRail() {
    const ws = document.getElementById("workspace");
    if (ws.classList.contains("is-rail-open")) {
      ws.classList.remove("is-rail-open");
      document.getElementById("rail-backdrop").hidden = true;
      document.getElementById("btn-rail-toggle").setAttribute("aria-expanded", "false");
    }
  }

  function buildSearchIndex() {
    searchIndex = [];
    for (const pl of Object.values(bundle.places || {})) {
      searchIndex.push({
        type: "place",
        id: pl.id,
        name: pl.name,
        meta: [pl.landestheil, pl.justizamt].filter(Boolean).join(" / "),
        hay: `${pl.name} ${pl.landestheil || ""} ${pl.justizamt || ""} ${pl.parochie || ""}`.toLowerCase()
      });
    }
    const addPoly = (key, type, labelKey) => {
      const fc = bundle.polygons && bundle.polygons[key];
      if (!fc || !Array.isArray(fc.features)) return;
      for (const f of fc.features) {
        const p = f.properties || {};
        const name = p.name_de || p.name || p.justizamt_1870 || p.parochie_1870 || p.unit_id || p.id;
        if (!name) continue;
        searchIndex.push({
          type,
          id: String(p.unit_id || p.id || name),
          name: String(name),
          meta: I.t(labelKey),
          hay: `${name} ${p.name_en || ""} ${p.landestheil || ""}`.toLowerCase()
        });
      }
    };
    addPoly("justizaemter_1870", "justizamt", "entity_justizamt");
    addPoly("parochien_1870", "parochie", "entity_parochie");
    addPoly("forests_1870", "forest", "entity_forest");
    addPoly("geology_1870", "geology", "entity_geology");
  }

  function bindSearch() {
    const input = document.getElementById("atlas-search");
    const box = document.getElementById("search-results");

    input.addEventListener("input", () => {
      const q = input.value.trim().toLowerCase();
      if (!q) {
        box.hidden = true;
        box.innerHTML = "";
        return;
      }
      const hits = searchIndex
        .filter((item) => item.hay.includes(q))
        .sort((a, b) => Number(b.name.toLowerCase().startsWith(q)) - Number(a.name.toLowerCase().startsWith(q)))
        .slice(0, 10);

      if (!hits.length) {
        box.innerHTML = `<div class="search-item"><span class="search-item-meta">${esc(I.t("search_empty"))}</span></div>`;
        box.hidden = false;
        return;
      }

      box.innerHTML = hits.map((h) => `
        <button type="button" class="search-item" data-s-type="${esc(h.type)}" data-s-id="${esc(h.id)}">
          <span class="search-item-name">${esc(h.name)}</span>
          <span class="search-item-meta">${esc(h.meta)}</span>
        </button>
      `).join("");
      box.hidden = false;

      box.querySelectorAll("[data-s-type]").forEach((btn) => {
        btn.addEventListener("click", () => {
          box.hidden = true;
          input.value = "";
          handleNavigateEntity({ type: btn.dataset.sType, id: btn.dataset.sId, zoomTo: true });
        });
      });
    });

    document.addEventListener("click", (ev) => {
      if (!ev.target.closest(".search-wrap")) box.hidden = true;
    });
  }

  function bindKeyboard() {
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape") {
        const box = document.getElementById("search-results");
        if (!box.hidden) {
          box.hidden = true;
          return;
        }
        if (Insp.getSelection()) {
          P.clearHighlight();
          Insp.close();
          state.entity = null;
          writeHash();
        }
      } else if (ev.key === "/" && !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) {
        ev.preventDefault();
        document.getElementById("atlas-search").focus();
      }
    });
  }

  function applyPlate(plateId, pushHash = true) {
    const plates = Array.isArray(bundle.plates) ? bundle.plates : [];
    const pl = plates.find((x) => x.id === plateId);
    if (!pl) return;
    state.plate = pl.id;
    state.base = pl.basemap || "atlas";
    state.poly = pl.polygon_layer || "territories_1870";
    state.corridors = Array.isArray(pl.corridors) ? [...pl.corridors] : ["rivers"];
    state.points = Array.isArray(pl.points) ? [...pl.points] : [];
    syncAllViews(pushHash);
  }

  function syncAllViews(pushHash = true) {
    P.setBasemap(state.base);
    P.setOverlayOpacity(state.opacity);
    P.setMode(state.poly);
    Lyr.setCorridors(state.corridors);
    Lyr.setYearRange(state.yearMin, state.yearMax);
    Lyr.setPointLayers(state.points);

    syncBasemapControls();
    syncRailState();
    renderLegend();
    if (pushHash) writeHash();
  }

  function syncBasemapControls() {
    document.querySelectorAll("[data-basemap]").forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.basemap === state.base);
    });
    const opWrap = document.getElementById("opacity-wrap");
    if (opWrap) opWrap.hidden = state.base !== "topplus";
    const opSlider = document.getElementById("overlay-opacity");
    const opVal = document.getElementById("overlay-opacity-val");
    if (opSlider) opSlider.value = String(state.opacity);
    if (opVal) opVal.textContent = `${state.opacity} %`;
  }

  function syncRailState() {
    const plates = Array.isArray(bundle.plates) ? bundle.plates : [];
    document.querySelectorAll(".plate-btn").forEach((btn) => {
      const on = btn.dataset.plateId === state.plate;
      btn.classList.toggle("is-active", on);
      btn.setAttribute("aria-selected", String(on));
    });
    const noteEl = document.getElementById("plate-note");
    const activePlate = plates.find((p) => p.id === state.plate);
    const noteText = activePlate ? I.pick(activePlate, "note") : "";
    if (noteEl) {
      noteEl.textContent = noteText;
      noteEl.hidden = !noteText;
    }

    document.querySelectorAll("#polygon-modes input[name='poly-mode']").forEach((inp) => {
      inp.checked = inp.value === state.poly;
      inp.closest(".mode-row").classList.toggle("is-active", inp.checked);
    });

    const corrSet = new Set(state.corridors);
    document.querySelectorAll("#corridor-list input[type='checkbox']").forEach((inp) => {
      inp.checked = corrSet.has(inp.value);
      inp.closest(".check-row").classList.toggle("is-active", inp.checked);
    });

    const ptSet = new Set(state.points);
    document.querySelectorAll("#point-layers-list input[type='checkbox']").forEach((inp) => {
      inp.checked = ptSet.has(inp.value);
      inp.closest(".check-row").classList.toggle("is-active", inp.checked);
    });

    updatePointCounts();
  }

  function updatePointCounts() {
    const stats = Lyr.getLayerStats();
    for (const [id, st] of Object.entries(stats)) {
      const el = document.querySelector(`[data-pt-count="${id}"]`);
      if (el) {
        el.textContent = st.mapped === st.total ? I.fmtInt(st.mapped) : `${I.fmtInt(st.mapped)}/${I.fmtInt(st.total)}`;
      }
    }
  }

  function handleSelectEntity(sel) {
    if (!sel) return;
    if (sel.type === "place") {
      P.highlightPlace(sel.id, false);
    } else if (["territory", "justizamt", "parochie", "geology", "forest", "dialect"].includes(sel.type)) {
      P.highlightEntity(sel.type, sel.id, false);
    }
    Insp.open(sel);
    state.entity = `${sel.type}:${sel.id}`;
    writeHash();
  }

  function handleNavigateEntity(sel) {
    if (!sel) return;
    if (sel.type === "place") {
      const found = P.highlightPlace(sel.id, Boolean(sel.zoomTo));
      const pl = bundle.places && bundle.places[sel.id];
      if (!found && pl && pl.lat != null && pl.lon != null && sel.zoomTo) {
        map.setView([pl.lat, pl.lon], 13);
      }
      Insp.open({ type: "place", id: sel.id });
    } else {
      const feat = P.highlightEntity(sel.type, sel.id, Boolean(sel.zoomTo));
      Insp.open({ type: sel.type, id: sel.id, feature: feat });
    }
    state.entity = `${sel.type}:${sel.id}`;
    writeHash();
  }

  function renderLegend() {
    const titleEl = document.getElementById("legend-title");
    const bodyEl = document.getElementById("legend-body");
    const modeDef = S.POLYGON_MODES.find((m) => m.id === state.poly);
    titleEl.textContent = modeDef && state.poly !== "none" ? I.t(modeDef.i18n) : I.t("legend_default");

    const blocks = [];

    if (state.poly === "territories_1870") {
      blocks.push(swatchGroup([
        [S.TERRITORY_COLORS.gera.fill, "Gera (Unterland)"],
        [S.TERRITORY_COLORS.lichtenberg.fill, "Exklave Lichtenberg"],
        [S.TERRITORY_COLORS.reichenfels.fill, "Pflege Reichenfels"],
        [S.TERRITORY_COLORS.schleiz.fill, "Schleiz (Wisentaland)"],
        [S.TERRITORY_COLORS.lobenstein.fill, "Lobenstein-Ebersdorf"]
      ]));
    } else if (state.poly === "justizaemter_1870") {
      const jaFc = bundle.polygons && bundle.polygons.justizaemter_1870;
      if (jaFc && Array.isArray(jaFc.features) && jaFc.features.length) {
        blocks.push(swatchGroup(jaFc.features.map((f) => {
          const p = f.properties || {};
          const lbl = p.justizamt_1870 || p.name_de || p.name || p.id;
          return [S.justizamtStyle(lbl).fill, lbl];
        })));
      } else {
        blocks.push(swatchGroup(S.JUSTIZAMT_PALETTE.slice(0, 6).map((j) => [j.fill, j.label])));
      }
    } else if (state.poly === "geology_1870") {
      const gFc = bundle.polygons && bundle.polygons.geology_1870;
      if (gFc && Array.isArray(gFc.features) && gFc.features.length) {
        blocks.push(swatchGroup(gFc.features.map((f) => {
          const p = f.properties || {};
          const cat = S.geologyCategory(p);
          const lbl = I.pick(p, "name") || (I.getLang() === "en" ? cat.en : cat.de);
          return [cat.color, lbl];
        })));
      } else {
        blocks.push(swatchGroup(S.GEOLOGY_CATS.map((g) => [g.color, I.getLang() === "en" ? g.en : g.de])));
      }
    } else if (state.poly === "forests_1870") {
      blocks.push(swatchGroup([
        ["#3d684a", I.t("forest_conifer")],
        ["#708c54", I.t("forest_pine")],
        ["#92a762", I.t("forest_broadleaf")]
      ]));
    } else if (state.poly === "landuse_soil") {
      blocks.push(swatchGroup(S.LANDUSE_CATS.map((c) => [c.color, I.t(c.i18n)])));
    } else if (state.poly === "toponym_layer") {
      blocks.push(swatchGroup(S.TOPONYM_CATS.map((c) => [c.color, I.t(c.i18n)])));
    } else if (state.poly === "dialect_zones_1870") {
      blocks.push(swatchGroup(S.DIALECT_CATS.map((c) => [c.color, I.getLang() === "en" ? c.en : c.de])));
    } else if (state.poly === "pop_density_1867") {
      blocks.push(rampGroup(S.SEQ_DENSITY.colors, ["< 40", "75", "130", "250", "500+ " + I.t("units_km2")]));
    } else if (state.poly === "pop_growth_1647_1867") {
      blocks.push(rampGroup(S.DIV_GROWTH.colors, ["< 0 %", "+50 %", "+120 %", "+220 %", "+350 %"]));
    } else if (state.poly === "colonization_year") {
      blocks.push(rampGroup(S.SEQ_COLONIZATION.colors, ["< 1150", "1250", "1350", "1450", "1550+"]));
    } else if (state.poly === "none" && state.base === "atlas") {
      const pal = S.isDark() ? S.RELIEF_BANDS.dark : S.RELIEF_BANDS.light;
      blocks.push(`<div class="legend-subhead">${esc(I.t("legend_relief"))}</div>` + rampGroup(pal, ["< 300", "400", "500", "600", "700+"]));
    }

    if (state.corridors.length) {
      const cRows = [];
      if (state.corridors.includes("rivers")) {
        cRows.push(`<div class="legend-row"><span class="legend-line" style="border-top-color:var(--water)"></span><span>${esc(I.t("entity_river"))}</span></div>`);
        cRows.push(`<div class="legend-row"><span class="legend-line is-dashed" style="border-top-color:#7c4c34"></span><span>${esc(I.t("watershed_line"))}</span></div>`);
      }
      if (state.corridors.includes("transport")) {
        cRows.push(`<div class="legend-row"><span class="legend-line is-dashed" style="border-top-color:var(--ink)"></span><span>${esc(I.t("rail_line"))}</span></div>`);
        cRows.push(`<div class="legend-row"><span class="legend-line" style="border-top-color:#7a4e32"></span><span>${esc(I.t("chaussee_line"))}</span></div>`);
      }
      if (state.corridors.includes("isoglosses")) {
        cRows.push(`<div class="legend-row"><span class="legend-line is-dashed" style="border-top-color:#8f3b3e"></span><span>${esc(I.t("corr_isoglosses"))}</span></div>`);
      }
      blocks.push(`<div class="legend-group"><div class="legend-subhead">${esc(I.t("legend_corridors"))}</div>${cRows.join("")}</div>`);
    }

    if (state.points.length) {
      const stats = Lyr.getLayerStats();
      const pRows = state.points.map((id) => {
        const st = stats[id] || { mapped: 0, total: 0 };
        const cnt = st.mapped === st.total ? I.fmtInt(st.mapped) : `${I.fmtInt(st.mapped)}/${I.fmtInt(st.total)}`;
        return `<div class="legend-row"><span class="layer-glyph">${S.pointGlyphSvg(id, 13)}</span><span>${esc(I.t(`pt_${id}`))}</span><span class="legend-row-val">${cnt}</span></div>`;
      }).join("");
      blocks.push(`<div class="legend-group"><div class="legend-subhead">${esc(I.t("legend_points"))}</div>${pRows}</div>`);
    }

    bodyEl.innerHTML = blocks.join("");
  }

  function swatchGroup(items) {
    return `<div class="legend-group">${items.map(([color, label]) => `<div class="legend-row"><span class="legend-swatch" style="background:${color}"></span><span>${esc(label)}</span></div>`).join("")}</div>`;
  }

  function rampGroup(colors, ticks) {
    return `
      <div class="legend-ramp">
        <div class="legend-ramp-bar">${colors.map((c) => `<span style="background:${c}"></span>`).join("")}</div>
        <div class="legend-ramp-ticks">${ticks.map((tk) => `<span>${esc(tk)}</span>`).join("")}</div>
      </div>
    `;
  }

  function readHash() {
    const raw = (location.hash || "").replace(/^#/, "");
    if (!raw) return { hasHash: false };
    const params = new URLSearchParams(raw);
    return { hasHash: true, params };
  }

  function applyParsedState(parsed) {
    const p = parsed.params;
    state.plate = null;
    state.base = "atlas";
    state.opacity = 75;
    state.yearMin = 999;
    state.yearMax = 1870;
    state.entity = null;
    state.dock = null;
    state.corr = null;

    if (p.get("plate")) {
      applyPlate(p.get("plate"), false);
    }
    if (p.get("base")) state.base = p.get("base");
    if (p.get("opacity")) state.opacity = Number(p.get("opacity")) || 75;
    if (p.get("poly")) state.poly = p.get("poly");
    if (p.has("corridors")) state.corridors = p.get("corridors") ? p.get("corridors").split(",").filter(Boolean) : [];
    if (p.has("points")) state.points = p.get("points") ? p.get("points").split(",").filter(Boolean) : [];
    if (p.get("year")) {
      const m = p.get("year").match(/^(\d+)-(\d+)$/);
      if (m) {
        state.yearMin = Number(m[1]);
        state.yearMax = Number(m[2]);
      }
    }
    document.getElementById("year-min").value = String(state.yearMin);
    document.getElementById("year-max").value = String(state.yearMax);
    document.getElementById("timeline-readout").textContent = `${state.yearMin}–${state.yearMax}`;
    syncAllViews(false);

    if (p.get("corr")) {
      state.corr = p.get("corr");
      Dock.setCorrId(state.corr);
    }
    if (p.get("dock")) {
      state.dock = p.get("dock");
      Dock.open(state.dock);
    } else if (Dock.isOpen()) {
      Dock.close();
    }
    if (p.get("place")) {
      handleNavigateEntity({ type: "place", id: p.get("place"), zoomTo: true });
    } else if (p.get("entity")) {
      const idx = p.get("entity").indexOf(":");
      if (idx > 0) {
        handleNavigateEntity({
          type: p.get("entity").slice(0, idx),
          id: p.get("entity").slice(idx + 1),
          zoomTo: true
        });
      }
    } else {
      P.clearHighlight();
      Insp.close();
      setTimeout(() => {
        map.invalidateSize();
        map.fitBounds(defaultBounds, { padding: [14, 14] });
      }, 90);
    }
  }

  function writeHash() {
    const p = new URLSearchParams();
    if (state.plate) p.set("plate", state.plate);
    if (state.base !== "atlas") p.set("base", state.base);
    if (state.base === "topplus" && state.opacity !== 75) p.set("opacity", String(state.opacity));
    p.set("poly", state.poly);
    p.set("corridors", state.corridors.join(","));
    p.set("points", state.points.join(","));
    if (state.yearMin > 999 || state.yearMax < 1870) p.set("year", `${state.yearMin}-${state.yearMax}`);
    if (state.entity) {
      if (state.entity.startsWith("place:")) p.set("place", state.entity.slice(6));
      else p.set("entity", state.entity);
    }
    if (state.dock) p.set("dock", state.dock);
    if (state.corr && state.dock === "corr") p.set("corr", state.corr);
    const next = `#${p.toString()}`;
    if (location.hash !== next) {
      history.replaceState(null, "", next);
    }
  }

  function esc(s) {
    return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  document.addEventListener("DOMContentLoaded", bootstrap);
})();
