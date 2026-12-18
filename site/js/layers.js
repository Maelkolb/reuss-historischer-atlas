window.REUSS_LAYERS = (() => {
  const S = window.REUSS_SYMBOLOGY;
  const I = window.REUSS_I18N;

  let map = null;
  let bundle = null;
  let onSelectEntity = null;

  let corridorGroups = {
    rivers: null,
    transport: null,
    isoglosses: null
  };
  let labelsGroup = null;
  let pointsGroup = null;
  let transectMarker = null;

  let activeCorridors = new Set(["rivers"]);
  let activePointLayers = new Set(["elevation_peaks", "climate_stations"]);
  let yearRange = [999, 1870];
  let layerStats = {};

  function init(leafletMap, atlasBundle, handlers) {
    map = leafletMap;
    bundle = atlasBundle;
    onSelectEntity = handlers.onSelectEntity;

    labelsGroup = L.layerGroup().addTo(map);
    pointsGroup = L.layerGroup().addTo(map);

    buildCorridors();
    buildCartographicLabels();
    map.on("zoomend", () => {
      buildCartographicLabels();
      renderPoints();
    });
  }

  function buildCorridors() {
    Object.values(corridorGroups).forEach((g) => {
      if (g && map.hasLayer(g)) map.removeLayer(g);
    });

    const dark = S.isDark();
    const waterColor = dark ? "#85acd0" : "#284c70";
    const waterWash = dark ? "#4c6c87" : "#6c8ea8";

    const riversGrp = L.layerGroup();
    const bm = bundle.basemap || {};

    if (bm.ponds && Array.isArray(bm.ponds.features)) {
      L.geoJSON(bm.ponds, {
        pane: "pane-corridors",
        style: {
          fillColor: waterColor,
          fillOpacity: dark ? 0.55 : 0.48,
          color: waterColor,
          weight: 0.9,
          opacity: 0.85
        },
        onEachFeature: (f, layer) => {
          const name = (f.properties && (I.pick(f.properties, "name") || f.properties.name)) || "Teich";
          layer.bindTooltip(`<div class="tt-title">${esc(name)}</div>`, { className: "atlas-tooltip", sticky: true });
        }
      }).addTo(riversGrp);
    }

    if (bm.rivers && Array.isArray(bm.rivers.features)) {
      L.geoJSON(bm.rivers, {
        pane: "pane-corridors",
        style: (f) => {
          const p = f.properties || {};
          const rank = Number(p.rank || p.order || 2);
          const isFloesse = Boolean(p.floesse || p.floesse_timber || p.timber_floating);
          const isPearl = Boolean(p.perlmuschel || p.pearl_mussel);
          return {
            color: isPearl ? (dark ? "#9ec4e8" : "#1c5a8a") : (rank === 1 ? waterColor : waterWash),
            weight: rank === 1 ? 2.6 : (isFloesse ? 2.1 : 1.45),
            opacity: rank === 1 ? 0.95 : 0.84,
            dashArray: isFloesse && rank > 1 ? "6 3" : null
          };
        },
        onEachFeature: (f, layer) => {
          const p = f.properties || {};
          const name = I.pick(p, "name") || p.name || "Gewässer";
          const tags = [];
          if (p.floesse || p.timber_floating) tags.push(I.t("fact_floesse"));
          if (p.perlmuschel || p.pearl_mussel) tags.push(I.t("fact_perlmuschel"));
          if (p.mills) tags.push(`${p.mills} ${I.t("fact_mills")}`);
          layer.bindTooltip(
            `<div class="tt-title">${esc(name)}</div>${tags.length ? `<div class="tt-accent">${esc(tags.join(", "))}</div>` : ""}`,
            { className: "atlas-tooltip", sticky: true }
          );
          layer.on("click", (ev) => {
            L.DomEvent.stopPropagation(ev);
            if (onSelectEntity) onSelectEntity({ type: "river", id: String(p.id || name), feature: f });
          });
        }
      }).addTo(riversGrp);
    }

    if (bm.watershed && Array.isArray(bm.watershed.features)) {
      L.geoJSON(bm.watershed, {
        pane: "pane-corridors",
        style: {
          color: dark ? "#c99f77" : "#7c4c34",
          weight: 1.7,
          opacity: 0.86,
          dashArray: "7 5 2 5"
        },
        onEachFeature: (f, layer) => {
          const p = f.properties || {};
          const name = I.pick(p, "name") || p.name || I.t("watershed_line");
          layer.bindTooltip(`<div class="tt-title">${esc(name)}</div>`, { className: "atlas-tooltip", sticky: true });
        }
      }).addTo(riversGrp);
    }

    const transportGrp = L.layerGroup();
    if (bm.transport_1870 && Array.isArray(bm.transport_1870.features)) {
      L.geoJSON(bm.transport_1870, {
        pane: "pane-corridors",
        style: (f) => {
          const p = f.properties || {};
          const kind = String(p.kind || p.type || p.mode || "").toLowerCase();
          const isRail = kind.includes("rail") || kind.includes("bahn");
          return {
            color: isRail ? (dark ? "#e5decb" : "#25231f") : (dark ? "#c4966e" : "#7a4e32"),
            weight: isRail ? 2.4 : 1.7,
            opacity: 0.9,
            dashArray: isRail ? "8 4" : null
          };
        },
        onEachFeature: (f, layer) => {
          const p = f.properties || {};
          const name = I.pick(p, "name") || p.name || "Verkehrsweg";
          const yr = p.year || p.opened_year ? ` (${p.year || p.opened_year})` : "";
          layer.bindTooltip(`<div class="tt-title">${esc(name + yr)}</div>`, { className: "atlas-tooltip", sticky: true });
          layer.on("click", (ev) => {
            L.DomEvent.stopPropagation(ev);
            if (onSelectEntity) onSelectEntity({ type: "transport", id: String(p.id || name), feature: f });
          });
        }
      }).addTo(transportGrp);
    }

    const isoglossGrp = L.layerGroup();
    if (bm.dialect_isoglosses && Array.isArray(bm.dialect_isoglosses.features)) {
      L.geoJSON(bm.dialect_isoglosses, {
        pane: "pane-corridors",
        style: {
          color: dark ? "#d88a82" : "#8f3b3e",
          weight: 2.1,
          opacity: 0.92,
          dashArray: "5 4"
        },
        onEachFeature: (f, layer) => {
          const p = f.properties || {};
          const name = I.pick(p, "name") || p.name || I.t("entity_isogloss");
          layer.bindTooltip(`<div class="tt-title">${esc(name)}</div>`, { className: "atlas-tooltip", sticky: true });
          layer.on("click", (ev) => {
            L.DomEvent.stopPropagation(ev);
            if (onSelectEntity) onSelectEntity({ type: "isogloss", id: String(p.id || name), feature: f });
          });
        }
      }).addTo(isoglossGrp);
    }

    corridorGroups = {
      rivers: riversGrp,
      transport: transportGrp,
      isoglosses: isoglossGrp
    };
    syncCorridors();
  }

  function syncCorridors() {
    for (const [id, grp] of Object.entries(corridorGroups)) {
      if (!grp) continue;
      if (activeCorridors.has(id)) {
        if (!map.hasLayer(grp)) grp.addTo(map);
      } else if (map.hasLayer(grp)) {
        map.removeLayer(grp);
      }
    }
  }

  function setCorridors(list) {
    activeCorridors = new Set(list || []);
    syncCorridors();
    buildCartographicLabels();
  }

  function toggleCorridor(id, enabled) {
    if (enabled) activeCorridors.add(id);
    else activeCorridors.delete(id);
    syncCorridors();
    buildCartographicLabels();
  }

  function buildCartographicLabels() {
    if (!labelsGroup || !bundle) return;
    labelsGroup.clearLayers();
    const zoom = map.getZoom();
    const bm = bundle.basemap || {};

    const nbList = Array.isArray(bm.neighbours)
      ? bm.neighbours
      : (bm.neighbours && Array.isArray(bm.neighbours.states) ? bm.neighbours.states : []);

    for (const nb of nbList) {
      const lat = nb.lat ?? nb.label_lat;
      const lon = nb.lon ?? nb.label_lon;
      const name = nb.name_de || nb.name;
      if (lat == null || lon == null || !name) continue;
      L.marker([lat, lon], {
        pane: "pane-neighbours",
        interactive: false,
        icon: L.divIcon({
          className: "map-label-neighbour",
          html: esc(name),
          iconSize: null
        })
      }).addTo(labelsGroup);
    }

    const terrFc = bundle.polygons && bundle.polygons.territories_1870;
    if (zoom <= 10 && terrFc && Array.isArray(terrFc.features)) {
      const shortNames = {
        "Gera-Hauptland": "Gera",
        "Gera-Exklave-Lichtenberg": "Exkl. Lichtenberg",
        "Pflege-Reichenfels-Hohenleuben": "Pflege Reichenfels",
        "Schleiz-Hauptland": "Schleiz",
        "Lobenstein-Ebersdorf-Oberland": "Lobenstein-Ebersdorf"
      };
      for (const f of terrFc.features) {
        const p = f.properties || {};
        if (p.label_lat == null || p.label_lon == null) continue;
        const raw = p.exclave_group || p.landestheil || p.name_de;
        const lbl = shortNames[raw] || raw;
        if (!lbl) continue;
        L.marker([p.label_lat, p.label_lon], {
          pane: "pane-labels",
          interactive: false,
          icon: L.divIcon({
            className: "map-label-territory",
            html: esc(lbl),
            iconSize: null
          })
        }).addTo(labelsGroup);
      }
    }

    if (activeCorridors.has("rivers") && bm.rivers && Array.isArray(bm.rivers.features)) {
      for (const f of bm.rivers.features) {
        const p = f.properties || {};
        const rank = Number(p.rank || p.order || 2);
        if (rank > 1 && zoom < 11) continue;
        const pt = midpointOfGeometry(f.geometry);
        if (!pt) continue;
        const name = I.pick(p, "name") || p.name;
        if (!name) continue;
        L.marker(pt, {
          pane: "pane-labels",
          interactive: false,
          icon: L.divIcon({
            className: "map-label-water",
            html: esc(name),
            iconSize: null
          })
        }).addTo(labelsGroup);
      }
    }

    if (activeCorridors.has("isoglosses") && bm.dialect_isoglosses && Array.isArray(bm.dialect_isoglosses.features)) {
      for (const f of bm.dialect_isoglosses.features) {
        const p = f.properties || {};
        const pt = midpointOfGeometry(f.geometry);
        const name = I.pick(p, "name") || p.name;
        if (!pt || !name) continue;
        L.marker(pt, {
          pane: "pane-labels",
          interactive: false,
          icon: L.divIcon({
            className: "map-label-isogloss",
            html: esc(name),
            iconSize: null
          })
        }).addTo(labelsGroup);
      }
    }

    const places = bundle.places || {};
    const towns = Object.values(places).filter((pl) => {
      if (pl.lat == null || pl.lon == null) return false;
      const kind = String(pl.kind || "").toLowerCase();
      if (kind.includes("stadt") || kind.includes("flecken")) return true;
      const pop = (pl.pop_series && pl.pop_series["1867"]) || pl.inhabitants_1867 || 0;
      if (zoom >= 11 && pop >= 450) return true;
      if (zoom >= 12 && pop >= 180) return true;
      return false;
    });

    for (const pl of towns) {
      L.marker([pl.lat, pl.lon], {
        pane: "pane-labels",
        interactive: false,
        icon: L.divIcon({
          className: "map-label-town",
          html: esc(pl.name),
          iconSize: null,
          iconAnchor: [-6, 12]
        })
      }).addTo(labelsGroup);
    }
  }

  function midpointOfGeometry(geom) {
    if (!geom || !geom.coordinates) return null;
    if (geom.type === "LineString" && geom.coordinates.length) {
      const mid = geom.coordinates[Math.floor(geom.coordinates.length / 2)];
      return [mid[1], mid[0]];
    }
    if (geom.type === "MultiLineString" && geom.coordinates.length) {
      const longest = geom.coordinates.reduce((a, b) => (b.length > a.length ? b : a), geom.coordinates[0]);
      if (!longest || !longest.length) return null;
      const mid = longest[Math.floor(longest.length / 2)];
      return [mid[1], mid[0]];
    }
    return null;
  }

  function recordYear(rec) {
    const y = rec.year ?? rec.year_start ?? rec.date_year ?? rec.first_mention_year;
    if (y === null || y === undefined || y === "") return null;
    const n = parseInt(String(y), 10);
    return Number.isNaN(n) ? null : n;
  }

  function passesTimeline(rec) {
    if (yearRange[0] <= 999 && yearRange[1] >= 1870) return true;
    const y = recordYear(rec);
    if (y === null) return true;
    return y >= yearRange[0] && y <= yearRange[1];
  }

  function resolveCoords(rec) {
    if (rec.lat != null && rec.lon != null) return [Number(rec.lat), Number(rec.lon)];
    const pl = rec.place_id && bundle.places && bundle.places[rec.place_id];
    if (pl && pl.lat != null && pl.lon != null) return [Number(pl.lat), Number(pl.lon)];
    return null;
  }

  function renderPoints() {
    if (!pointsGroup || !bundle) return;
    pointsGroup.clearLayers();
    layerStats = {};

    const zoom = map.getZoom();
    const overviewMode = zoom < 11;
    const allLayers = bundle.point_layers || {};
    const byCoordKey = new Map();

    for (const def of S.POINT_LAYERS) {
      const rawList = Array.isArray(allLayers[def.id]) ? allLayers[def.id] : [];
      const filtered = rawList.filter(passesTimeline);
      let mapped = 0;

      const geocoded = [];
      for (const rec of filtered) {
        const coords = resolveCoords(rec);
        if (!coords) continue;
        mapped += 1;
        if (activePointLayers.has(def.id)) geocoded.push({ rec, coords });
      }
      layerStats[def.id] = { total: filtered.length, mapped };

      if (!activePointLayers.has(def.id) || !geocoded.length) continue;

      if (overviewMode && geocoded.length > 26) {
        const cellDeg = def.id === "elevation_peaks" ? 0.085 : 0.062;
        const cells = new Map();
        for (const item of geocoded) {
          const cx = Math.floor(item.coords[0] / cellDeg);
          const cy = Math.floor(item.coords[1] / cellDeg);
          const ck = `${cx},${cy}`;
          if (!cells.has(ck)) cells.set(ck, []);
          cells.get(ck).push(item);
        }
        for (const items of cells.values()) {
          items.sort((a, b) => pointPriority(b.rec, def.id) - pointPriority(a.rec, def.id));
          const lead = items[0];
          const key = lead.rec.place_id || `${lead.coords[0].toFixed(4)},${lead.coords[1].toFixed(4)}`;
          if (!byCoordKey.has(key)) {
            byCoordKey.set(key, { coords: lead.coords, placeId: lead.rec.place_id || null, groups: new Map() });
          }
          const bucket = byCoordKey.get(key);
          if (!bucket.groups.has(def.id)) bucket.groups.set(def.id, []);
          for (const it of items) bucket.groups.get(def.id).push(it.rec);
        }
      } else {
        for (const { rec, coords } of geocoded) {
          const key = rec.place_id || `${coords[0].toFixed(4)},${coords[1].toFixed(4)}`;
          if (!byCoordKey.has(key)) {
            byCoordKey.set(key, { coords, placeId: rec.place_id || null, groups: new Map() });
          }
          const bucket = byCoordKey.get(key);
          if (!bucket.groups.has(def.id)) bucket.groups.set(def.id, []);
          bucket.groups.get(def.id).push(rec);
        }
      }
    }

    for (const bucket of byCoordKey.values()) {
      const entries = Array.from(bucket.groups.entries());
      const k = entries.length;
      if (k > 1) {
        L.marker(bucket.coords, {
          interactive: false,
          icon: L.divIcon({
            className: "point-marker-wrap",
            html: '<div class="point-anchor-dot"></div>',
            iconSize: [4, 4],
            iconAnchor: [2, 2]
          })
        }).addTo(pointsGroup);
      }

      entries.forEach(([layerId, recs], idx) => {
        const count = recs.length;
        const baseSz = layerId === "elevation_peaks" ? 9 : 11;
        const size = Math.round(Math.min(overviewMode ? 17 : 22, Math.max(10, baseSz + Math.sqrt(count) * (overviewMode ? 1.8 : 2.8))));
        const allHistoric = recs.every((r) => {
          const st = String(r.status || "").toLowerCase();
          return st.includes("abandoned") || st.includes("extinct") || st.includes("declining") || st.includes("historic");
        });

        let dx = 0;
        let dy = 0;
        if (k > 1) {
          const angle = (2 * Math.PI * idx) / k - Math.PI / 2;
          const radius = k <= 3 ? 9 : 12;
          dx = Math.round(Math.cos(angle) * radius);
          dy = Math.round(Math.sin(angle) * radius);
        }

        const svg = S.pointGlyphSvg(layerId, size, { hollow: allHistoric });
        const marker = L.marker(bucket.coords, {
          zIndexOffset: 500 - size * 10,
          icon: L.divIcon({
            className: "point-marker-wrap",
            html: svg,
            iconSize: [size, size],
            iconAnchor: [Math.round(size / 2) - dx, Math.round(size / 2) - dy]
          })
        });

        const pl = bucket.placeId && bundle.places && bundle.places[bucket.placeId];
        const title = (pl && pl.name) || I.pick(recs[0], "name") || recs[0].title || recs[0].name || I.t(`pt_${layerId}`);
        const preview = recs.slice(0, 3).map((r) => {
          const yr = recordYear(r);
          const lbl = I.pick(r, "title") || I.pick(r, "label") || r.title || r.name || r.category || "";
          return yr ? `${yr}: ${lbl}` : lbl;
        }).filter(Boolean);

        marker.bindTooltip(
          `<div class="tt-title">${esc(title)}</div>` +
          `<div class="tt-accent">${esc(I.t(`pt_${layerId}`))} (${I.fmtInt(count)})</div>` +
          preview.map((l) => `<div class="tt-line">${esc(truncate(l, 74))}</div>`).join(""),
          { className: "atlas-tooltip", direction: "top", offset: [dx, dy - 8] }
        );

        marker.on("click", (ev) => {
          L.DomEvent.stopPropagation(ev);
          if (!onSelectEntity) return;
          if (bucket.placeId && bundle.places && bundle.places[bucket.placeId]) {
            onSelectEntity({ type: "place", id: bucket.placeId, focusLayer: layerId, records: recs });
          } else {
            onSelectEntity({ type: "point", id: `${layerId}:${idx}`, layerId, records: recs, title });
          }
        });

        marker.addTo(pointsGroup);
      });
    }
  }

  function pointPriority(rec, layerId) {
    if (layerId === "elevation_peaks") {
      return Number(rec.metric_value ?? rec.elevation_m ?? rec.value ?? 0);
    }
    const pl = rec.place_id && bundle.places && bundle.places[rec.place_id];
    let score = 0;
    if (pl) {
      const kind = String(pl.kind || "").toLowerCase();
      if (kind.includes("stadt")) score += 50000;
      else if (kind.includes("flecken")) score += 20000;
      score += Number((pl.pop_series && pl.pop_series["1867"]) || 0);
    }
    return score;
  }

  function setPointLayers(list) {
    activePointLayers = new Set(list || []);
    renderPoints();
  }

  function togglePointLayer(id, enabled) {
    if (enabled) activePointLayers.add(id);
    else activePointLayers.delete(id);
    renderPoints();
  }

  function setYearRange(minY, maxY) {
    yearRange = [Number(minY), Number(maxY)];
    renderPoints();
  }

  function showTransectPoint(pt) {
    if (!map || !pt || pt.lat == null || pt.lon == null) return;
    const html = `<svg viewBox="0 0 22 22" width="22" height="22"><circle cx="11" cy="11" r="8" fill="none" stroke="${S.isDark() ? "#d9a473" : "#743d25"}" stroke-width="2"/><circle cx="11" cy="11" r="3" fill="${S.isDark() ? "#e5decb" : "#25231f"}"/></svg>`;
    if (!transectMarker) {
      transectMarker = L.marker([pt.lat, pt.lon], {
        interactive: false,
        zIndexOffset: 900,
        icon: L.divIcon({ className: "point-marker-wrap", html, iconSize: [22, 22], iconAnchor: [11, 11] })
      }).addTo(map);
    } else {
      transectMarker.setLatLng([pt.lat, pt.lon]);
      if (!map.hasLayer(transectMarker)) transectMarker.addTo(map);
    }
  }

  function hideTransectPoint() {
    if (transectMarker && map && map.hasLayer(transectMarker)) {
      map.removeLayer(transectMarker);
    }
  }

  function refreshTheme() {
    buildCorridors();
    buildCartographicLabels();
    renderPoints();
  }

  function esc(s) {
    return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function truncate(s, max) {
    return s.length > max ? `${s.slice(0, max - 1)}…` : s;
  }

  return {
    init,
    setCorridors,
    toggleCorridor,
    setPointLayers,
    togglePointLayer,
    setYearRange,
    renderPoints,
    refreshTheme,
    showTransectPoint,
    hideTransectPoint,
    getActiveCorridors: () => Array.from(activeCorridors),
    getActivePointLayers: () => Array.from(activePointLayers),
    getLayerStats: () => layerStats
  };
})();
