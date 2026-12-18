window.REUSS_POLYGONS = (() => {
  const S = window.REUSS_SYMBOLOGY;
  const I = window.REUSS_I18N;

  let map = null;
  let bundle = null;
  let onSelectEntity = null;

  let reliefLayer = null;
  let baseGeologyLayer = null;
  let topPlusLayer = null;
  let osmFallbackLayer = null;
  let activePolyLayer = null;
  let territoryOutlineLayer = null;
  let highlightLayer = null;

  let currentBase = "atlas";
  let currentMode = "territories_1870";
  let currentOpacity = 0.75;
  let flurFeatureByPlaceId = new Map();
  let flurLayerByPlaceId = new Map();

  function init(leafletMap, atlasBundle, handlers) {
    map = leafletMap;
    bundle = atlasBundle;
    onSelectEntity = handlers.onSelectEntity;

    ensurePanes();
    buildBasemaps();
    indexFluren();
  }

  function ensurePanes() {
    const panes = [
      ["pane-relief", 210],
      ["pane-base-geology", 220],
      ["pane-neighbours", 290],
      ["pane-polygons", 320],
      ["pane-outlines", 360],
      ["pane-corridors", 420],
      ["pane-highlight", 460],
      ["pane-labels", 520]
    ];
    for (const [name, z] of panes) {
      if (!map.getPane(name)) {
        const p = map.createPane(name);
        p.style.zIndex = String(z);
        if (name === "pane-labels" || name === "pane-outlines" || name === "pane-neighbours") {
          p.style.pointerEvents = "none";
        }
      }
    }
  }

  function indexFluren() {
    flurFeatureByPlaceId.clear();
    const fc = bundle.polygons && bundle.polygons.fluren_1870;
    if (!fc || !Array.isArray(fc.features)) return;
    for (const f of fc.features) {
      const pid = f.properties && (f.properties.place_id || f.properties.id);
      if (pid) flurFeatureByPlaceId.set(String(pid), f);
    }
  }

  function buildBasemaps() {
    if (reliefLayer) map.removeLayer(reliefLayer);
    if (baseGeologyLayer) map.removeLayer(baseGeologyLayer);

    const reliefFc = bundle.basemap && bundle.basemap.relief;
    if (reliefFc && Array.isArray(reliefFc.features) && reliefFc.features.length) {
      reliefLayer = L.geoJSON(reliefFc, {
        pane: "pane-relief",
        interactive: false,
        style: (feature) => {
          const p = feature.properties || {};
          const elev = Number(p.min_m ?? p.elev_min ?? p.elevation_m ?? 200);
          if (elev < 250) {
            return { fill: false, stroke: false, fillOpacity: 0, opacity: 0 };
          }
          return {
            fillColor: S.reliefColor(p),
            fillOpacity: 0.92,
            stroke: false,
            weight: 0,
            opacity: 0
          };
        }
      });
    }

    const geoFc = bundle.polygons && bundle.polygons.geology_1870;
    if (geoFc && Array.isArray(geoFc.features) && geoFc.features.length) {
      baseGeologyLayer = L.geoJSON(geoFc, {
        pane: "pane-base-geology",
        interactive: false,
        style: (feature) => {
          const cat = S.geologyCategory(feature.properties || {});
          return {
            fillColor: cat.color,
            fillOpacity: S.isDark() ? 0.42 : 0.48,
            color: S.isDark() ? "#4d463c" : "#6d6354",
            weight: 0.7,
            opacity: 0.65
          };
        }
      });
    }

    if (!topPlusLayer) {
      let tileErrors = 0;
      topPlusLayer = L.tileLayer(
        "https://sgx.geodatenzentrum.de/wmts_topplus_open/tile/1.0.0/web_grau/default/WEBMERCATOR/{z}/{y}/{x}.png",
        {
          maxZoom: 18,
          attribution: "© BKG TopPlusOpen"
        }
      );
      osmFallbackLayer = L.tileLayer(
        "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
        {
          maxZoom: 18,
          attribution: "© OpenStreetMap"
        }
      );
      topPlusLayer.on("tileerror", () => {
        tileErrors += 1;
        if (tileErrors === 4 && currentBase === "topplus" && map.hasLayer(topPlusLayer)) {
          map.removeLayer(topPlusLayer);
          osmFallbackLayer.addTo(map);
        }
      });
    }

    rebuildTerritoryOutline();
  }

  function rebuildTerritoryOutline() {
    if (territoryOutlineLayer) {
      map.removeLayer(territoryOutlineLayer);
      territoryOutlineLayer = null;
    }
    const fc = bundle.polygons && bundle.polygons.territories_1870;
    if (!fc || !Array.isArray(fc.features) || !fc.features.length) return;
    const dark = S.isDark();
    territoryOutlineLayer = L.geoJSON(fc, {
      pane: "pane-outlines",
      interactive: false,
      style: (feature) => {
        const key = S.territoryKey(feature.properties || {});
        const tc = S.TERRITORY_COLORS[key] || S.TERRITORY_COLORS.gera;
        return {
          fill: false,
          color: dark ? tc.darkStroke : tc.stroke,
          weight: 2.1,
          opacity: 0.92
        };
      }
    }).addTo(map);
  }

  function setBasemap(baseId) {
    currentBase = baseId || "atlas";
    if (reliefLayer && map.hasLayer(reliefLayer)) map.removeLayer(reliefLayer);
    if (baseGeologyLayer && map.hasLayer(baseGeologyLayer)) map.removeLayer(baseGeologyLayer);
    if (topPlusLayer && map.hasLayer(topPlusLayer)) map.removeLayer(topPlusLayer);
    if (osmFallbackLayer && map.hasLayer(osmFallbackLayer)) map.removeLayer(osmFallbackLayer);

    if (currentBase === "atlas") {
      if (reliefLayer) reliefLayer.addTo(map);
    } else if (currentBase === "geology") {
      if (reliefLayer) reliefLayer.addTo(map);
      if (baseGeologyLayer) baseGeologyLayer.addTo(map);
    } else if (currentBase === "topplus") {
      if (topPlusLayer) topPlusLayer.addTo(map);
    }
    updatePolygonOpacity();
  }

  function setOverlayOpacity(pct) {
    currentOpacity = Math.max(0.1, Math.min(1, Number(pct) / 100));
    updatePolygonOpacity();
  }

  function updatePolygonOpacity() {
    if (!activePolyLayer) return;
    const factor = currentBase === "topplus" ? currentOpacity : 1;
    activePolyLayer.eachLayer((layer) => {
      const baseOp = layer._atlasBaseFillOpacity ?? 0.62;
      layer.setStyle({ fillOpacity: baseOp * factor });
    });
  }

  function getPlaceRecord(props) {
    const pid = props.place_id || props.id;
    return (pid && bundle.places && bundle.places[pid]) || null;
  }

  function resolveFlurValue(props, field) {
    if (props[field] !== undefined && props[field] !== null) return props[field];
    const pl = getPlaceRecord(props);
    if (!pl) return null;
    if (field === "inhabitants_1867") return pl.pop_series && pl.pop_series["1867"];
    if (field === "pop_1647") return pl.pop_series && pl.pop_series["1647"];
    if (field === "landuse_class") return pl.landuse && pl.landuse.dominant_use;
    if (field === "soil_quality") return pl.landuse && pl.landuse.soil_quality;
    return pl[field] ?? null;
  }

  function styleForFeature(modeId, feature) {
    const p = feature.properties || {};
    const dark = S.isDark();
    const borderMuted = dark ? "#4a4439" : "#6c6252";
    const factor = currentBase === "topplus" ? currentOpacity : 1;

    let fillColor = dark ? "#2c2822" : "#e3dac7";
    let color = borderMuted;
    let weight = 0.85;
    let baseFill = dark ? 0.56 : 0.64;

    if (modeId === "territories_1870") {
      const tc = S.TERRITORY_COLORS[S.territoryKey(p)] || S.TERRITORY_COLORS.gera;
      fillColor = dark ? tc.darkFill : tc.fill;
      color = dark ? tc.darkStroke : tc.stroke;
      weight = 1.8;
      baseFill = dark ? 0.34 : 0.32;
    } else if (modeId === "justizaemter_1870") {
      const js = S.justizamtStyle(p.justizamt_1870 || p.name_de || p.name || p.id);
      fillColor = js.fill;
      color = dark ? "#d8cebc" : js.stroke;
      weight = 1.45;
      baseFill = dark ? 0.44 : 0.46;
    } else if (modeId === "parochien_1870") {
      fillColor = S.parochieColor(p.parochie_1870 || p.name_de || p.name || p.id);
      color = dark ? "#5b5347" : "#655c4e";
      weight = 1.0;
      baseFill = dark ? 0.46 : 0.50;
    } else if (modeId === "geology_1870") {
      const cat = S.geologyCategory(p);
      fillColor = cat.color;
      color = dark ? "#4e483d" : "#5d5446";
      weight = 1.1;
      baseFill = dark ? 0.54 : 0.60;
    } else if (modeId === "forests_1870") {
      const cat = S.forestCategory(p);
      fillColor = cat.color;
      color = dark ? "#2a4531" : "#2b4d35";
      weight = 1.15;
      baseFill = dark ? 0.64 : 0.68;
    } else if (modeId === "landuse_soil") {
      const cat = S.landuseCategory({
        landuse_class: resolveFlurValue(p, "landuse_class"),
        dominant_use: p.dominant_use
      });
      fillColor = cat.color;
      weight = 0.7;
      baseFill = dark ? 0.60 : 0.66;
    } else if (modeId === "pop_density_1867") {
      const val = resolveFlurValue(p, "pop_density_1867") ?? resolveFlurValue(p, "pop_density_km2");
      fillColor = S.stepColor(val, S.SEQ_DENSITY);
      weight = 0.7;
      baseFill = dark ? 0.68 : 0.74;
    } else if (modeId === "pop_growth_1647_1867") {
      const val = resolveFlurValue(p, "pop_growth_pct");
      fillColor = S.stepColor(val, S.DIV_GROWTH);
      weight = 0.7;
      baseFill = dark ? 0.68 : 0.74;
    } else if (modeId === "colonization_year") {
      const val = resolveFlurValue(p, "first_mention_year");
      fillColor = S.stepColor(val, S.SEQ_COLONIZATION);
      weight = 0.7;
      baseFill = dark ? 0.68 : 0.74;
    } else if (modeId === "toponym_layer") {
      const cat = S.toponymCategory({ toponym_layer: resolveFlurValue(p, "toponym_layer") });
      fillColor = cat.color;
      weight = 0.7;
      baseFill = dark ? 0.60 : 0.66;
    } else if (modeId === "dialect_zones_1870") {
      const cat = S.dialectCategory(p);
      fillColor = cat.color;
      color = dark ? "#4d463c" : "#5b5244";
      weight = 1.3;
      baseFill = dark ? 0.44 : 0.48;
    }

    return {
      fillColor,
      color,
      weight,
      opacity: 0.9,
      fillOpacity: baseFill * factor,
      _baseFill: baseFill
    };
  }

  function tooltipHtml(modeId, feature) {
    const p = feature.properties || {};
    const title = I.pick(p, "name") || p.name || p.justizamt_1870 || p.parochie_1870 || p.unit_id || p.id || "";
    const lines = [];

    if (modeId === "territories_1870" || modeId === "justizaemter_1870" || modeId === "parochien_1870") {
      const vc = p.village_count ?? p.villages_count ?? p.place_count ?? (Array.isArray(p.villages) ? p.villages.length : (Array.isArray(p.places) ? p.places.length : null));
      const pop = p.pop_1867 ?? p.inhabitants_1867 ?? p.total_pop_1867;
      if (vc !== null && vc !== undefined) lines.push(`${I.fmtInt(vc)} ${I.t("fact_villages")}`);
      if (pop !== null && pop !== undefined) lines.push(`${I.fmtInt(pop)} ${I.t("units_inhabitants")} (1867)`);
      if (p.area_km2) lines.push(`${I.fmtDec(p.area_km2, 1)} km²`);
    } else if (modeId === "geology_1870") {
      const rocks = I.pick(p, "rock_types") || p.rock_types;
      const soil = I.pick(p, "soil_fertility") || p.soil_fertility_de;
      if (rocks) lines.push(String(rocks));
      if (soil) lines.push(String(soil));
    } else if (modeId === "forests_1870") {
      const trees = I.pick(p, "dominant_species") || p.dominant_species || p.dominant_trees || p.tree_type;
      const area = p.kammergut_forest_morgen ? `${I.fmtDec(p.kammergut_forest_morgen, 1)} ${I.t("units_morgen")} (${I.fmtDec(p.kammergut_forest_ha, 1)} ha)` : (p.area_km2 ? `${I.fmtDec(p.area_km2, 1)} km²` : "");
      if (trees) lines.push(String(trees));
      if (area) lines.push(String(area));
      if (p.ownership_dominant) lines.push(String(p.ownership_dominant));
    } else if (modeId === "dialect_zones_1870") {
      const hf = I.pick(p, "house_form") || p.house_form;
      if (hf) lines.push(String(hf).slice(0, 96));
    } else {
      const pop = resolveFlurValue(p, "inhabitants_1867");
      const elev = resolveFlurValue(p, "elevation_m");
      const dens = resolveFlurValue(p, "pop_density_km2");
      const growth = resolveFlurValue(p, "pop_growth_pct");
      const fm = resolveFlurValue(p, "first_mention_year");
      const topo = resolveFlurValue(p, "toponym_layer");
      const lu = resolveFlurValue(p, "landuse_class");
      const soil = resolveFlurValue(p, "soil_quality");

      if (modeId === "pop_density_1867") {
        lines.push(`${dens !== null ? I.fmtDec(dens, 1) : "–"} ${I.t("units_km2")}`);
        if (pop) lines.push(`${I.fmtInt(pop)} ${I.t("units_inhabitants")} (1867)`);
      } else if (modeId === "pop_growth_1647_1867") {
        lines.push(`${I.t("fact_growth")}: ${I.fmtPct(growth)}`);
        const p1647 = resolveFlurValue(p, "pop_1647");
        if (p1647 && pop) lines.push(`${I.fmtInt(p1647)} → ${I.fmtInt(pop)} (1647–1867)`);
      } else if (modeId === "colonization_year") {
        lines.push(`${I.t("fact_first_mention")}: ${fm || "–"}`);
        if (elev) lines.push(`${I.fmtInt(elev)} m`);
      } else if (modeId === "toponym_layer") {
        const cat = S.toponymCategory({ toponym_layer: topo });
        lines.push(I.t(cat.i18n));
        if (fm) lines.push(`${I.t("fact_first_mention")}: ${fm}`);
      } else if (modeId === "landuse_soil") {
        const cat = S.landuseCategory({ landuse_class: lu });
        lines.push(I.t(cat.i18n));
        if (soil) lines.push(String(soil));
      } else {
        if (pop) lines.push(`${I.fmtInt(pop)} ${I.t("units_inhabitants")}`);
        if (elev) lines.push(`${I.fmtInt(elev)} m`);
      }
    }

    return `<div class="tt-title">${escapeHtml(title)}</div>` +
      lines.map((l, idx) => `<div class="${idx === 0 ? "tt-accent" : "tt-line"}">${escapeHtml(l)}</div>`).join("");
  }

  function entityTypeForMode(modeId) {
    if (modeId === "territories_1870") return "territory";
    if (modeId === "justizaemter_1870") return "justizamt";
    if (modeId === "parochien_1870") return "parochie";
    if (modeId === "geology_1870") return "geology";
    if (modeId === "forests_1870") return "forest";
    if (modeId === "dialect_zones_1870") return "dialect";
    return "place";
  }

  function setMode(modeId) {
    currentMode = modeId || "territories_1870";
    if (activePolyLayer) {
      map.removeLayer(activePolyLayer);
      activePolyLayer = null;
    }
    flurLayerByPlaceId.clear();

    const modeDef = S.POLYGON_MODES.find((m) => m.id === currentMode);
    if (!modeDef || !modeDef.source) return;
    const fc = bundle.polygons && bundle.polygons[modeDef.source];
    if (!fc || !Array.isArray(fc.features) || !fc.features.length) return;

    const entityType = entityTypeForMode(currentMode);

    activePolyLayer = L.geoJSON(fc, {
      pane: "pane-polygons",
      style: (feature) => styleForFeature(currentMode, feature),
      onEachFeature: (feature, layer) => {
        const st = styleForFeature(currentMode, feature);
        layer._atlasBaseFillOpacity = st._baseFill;
        layer._atlasBaseWeight = st.weight;
        layer._atlasBaseColor = st.color;

        const pid = feature.properties && (feature.properties.place_id || feature.properties.id);
        if (modeDef.source === "fluren_1870" && pid) {
          flurLayerByPlaceId.set(String(pid), layer);
        }

        layer.bindTooltip(() => tooltipHtml(currentMode, feature), {
          className: "atlas-tooltip",
          sticky: true,
          direction: "top",
          offset: [0, -8]
        });

        layer.on("mouseover", () => {
          layer.setStyle({
            weight: Math.max(2.2, (layer._atlasBaseWeight || 1) + 1.1),
            color: S.isDark() ? "#e5decb" : "#25231f"
          });
          if (!L.Browser.ie && !L.Browser.opera && !L.Browser.edge) {
            layer.bringToFront();
          }
        });

        layer.on("mouseout", () => {
          layer.setStyle({
            weight: layer._atlasBaseWeight,
            color: layer._atlasBaseColor
          });
        });

        layer.on("click", (ev) => {
          L.DomEvent.stopPropagation(ev);
          const p = feature.properties || {};
          const id = p.place_id || p.unit_id || p.revier_id || p.zone_id || p.id || p.name_de || p.name;
          if (onSelectEntity) {
            onSelectEntity({ type: entityType, id: String(id), feature, layer });
          }
        });
      }
    }).addTo(map);
  }

  function highlightFeature(geojsonFeature, zoomTo = false) {
    clearHighlight();
    if (!geojsonFeature || !map) return;
    highlightLayer = L.geoJSON(geojsonFeature, {
      pane: "pane-highlight",
      interactive: false,
      style: {
        fillColor: S.isDark() ? "#d9a473" : "#743d25",
        fillOpacity: 0.22,
        color: S.isDark() ? "#e5decb" : "#25231f",
        weight: 2.6,
        opacity: 1
      }
    }).addTo(map);
    if (zoomTo) {
      const b = highlightLayer.getBounds();
      if (b && b.isValid()) {
        map.fitBounds(b.pad(0.28), { maxZoom: 13 });
      }
    }
  }

  function highlightPlace(placeId, zoomTo = false) {
    const f = flurFeatureByPlaceId.get(String(placeId));
    if (f) {
      highlightFeature(f, zoomTo);
      return true;
    }
    return false;
  }

  function findPolygonFeature(type, id) {
    const mapSource = {
      place: "fluren_1870",
      territory: "territories_1870",
      justizamt: "justizaemter_1870",
      parochie: "parochien_1870",
      geology: "geology_1870",
      forest: "forests_1870",
      dialect: "dialect_zones_1870"
    };
    const key = mapSource[type];
    const fc = key && bundle.polygons && bundle.polygons[key];
    if (!fc || !Array.isArray(fc.features)) return null;
    const needle = String(id || "").toLowerCase().trim();
    return fc.features.find((f) => {
      const p = f.properties || {};
      const cands = [p.place_id, p.unit_id, p.revier_id, p.zone_id, p.id, p.name_de, p.name_en, p.name, p.short_de, p.short_en, p.justizamt_1870, p.parochie_1870, p.landestheil, p.exclave_group];
      return cands.some((v) => v && String(v).toLowerCase().trim() === needle);
    }) || fc.features.find((f) => {
      const p = f.properties || {};
      const cands = [p.name_de, p.name, p.short_de, p.justizamt_1870, p.parochie_1870, p.landestheil, p.unit_id, p.revier_id, p.zone_id];
      return cands.some((v) => v && String(v).toLowerCase().includes(needle));
    }) || null;
  }

  function highlightEntity(type, id, zoomTo = false) {
    const f = findPolygonFeature(type, id);
    if (f) {
      highlightFeature(f, zoomTo);
      return f;
    }
    return null;
  }

  function clearHighlight() {
    if (highlightLayer && map) {
      map.removeLayer(highlightLayer);
      highlightLayer = null;
    }
  }

  function refreshTheme() {
    buildBasemaps();
    setBasemap(currentBase);
    setMode(currentMode);
  }

  function escapeHtml(s) {
    return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  return {
    init,
    setBasemap,
    setOverlayOpacity,
    setMode,
    highlightPlace,
    highlightEntity,
    findPolygonFeature,
    clearHighlight,
    refreshTheme,
    getMode: () => currentMode,
    getBasemap: () => currentBase
  };
})();
