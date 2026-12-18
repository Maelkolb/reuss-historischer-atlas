window.REUSS_I18N = (() => {
  const STRINGS = {
    de: {
      skip_to_map: "Zur Karte springen",
      toggle_rail: "Kartensteuerung umschalten",
      brand_title: "Reuß j. L. 1870",
      brand_sub: "Historischer Handatlas",
      basemap_group: "Kartenbasis",
      base_atlas: "Historische Karte",
      base_atlas_short: "Karte 1870",
      base_geology: "Geognostik",
      base_topplus: "TopPlusOpen",
      overlay_opacity: "Deckkraft 1870",
      search_label: "Ort, Amt, Parochie oder Forst suchen",
      search_placeholder: "Ort, Amt, Parochie, Forst…",
      btn_analytics: "Analyse",
      toggle_lang: "Sprache wechseln",
      toggle_theme: "Farbschema wechseln",
      sec_plates: "Tafeln I–VIII",
      sec_polygons: "Flächen & Choroplethen",
      sec_corridors: "Korridore & Grenzen",
      sec_points: "Thematische Punkte",
      clear_points: "Leeren",
      sec_timeline: "Zeitraum",
      year_from: "Von Jahr",
      year_to: "Bis Jahr",
      reset_years: "Gesamter Zeitraum",
      map_aria: "Interaktive historische Karte des Fürstenthums Reuß jüngerer Linie 1870",
      map_controls: "Kartennavigation",
      zoom_in: "Vergrößern",
      zoom_out: "Verkleinern",
      zoom_reset: "Gesamtansicht",
      toggle_legend: "Legende umschalten",
      close_inspector: "Dossier schließen",
      close_dock: "Analyse schließen",
      dock_transect: "Nord–Süd-Profil",
      dock_corr: "Raumkorrelation",
      dock_compare: "Gebietsvergleich",
      dock_export: "Methodik & Export",
      poly_none: "Keine Themenfläche",
      poly_territories_1870: "Landestheile & Exklaven (1870)",
      poly_justizaemter_1870: "Justizämter (1870)",
      poly_parochien_1870: "Parochien / Kirchspiele (1870)",
      poly_geology_1870: "Geognostische Formationen",
      poly_forests_1870: "Forstreviere & Waldungen (1870)",
      poly_landuse_soil: "Landnutzung & Bodengüte",
      poly_pop_density_1867: "Bevölkerungsdichte 1867",
      poly_pop_growth_1647_1867: "Bevölkerungswachstum 1647–1867",
      poly_colonization_year: "Besiedlung & Ersterwähnung",
      poly_toponym_layer: "Ortsnamen-Schichten",
      poly_dialect_zones_1870: "Mundart- & Hausformenzonen",
      corr_rivers: "Gewässer, Wasserscheide & Flößerei",
      corr_transport: "Chausseen & Eisenbahnen (1870)",
      corr_isoglosses: "Mundart-Isoglossen",
      pt_elevation_peaks: "Höhenpunkte & Berge",
      pt_climate_stations: "Klimastationen & Phänologie",
      pt_flora_fauna: "Flora & Fauna",
      pt_crops_estates: "Ackerbau, Obst & Güter",
      pt_livestock_ponds: "Viehzucht & Teichwirtschaft",
      pt_mining_hammers: "Bergbau, Schiefer & Hämmer",
      pt_industry_mills: "Gewerbe, Fabriken & Mühlen",
      pt_institutions_monuments: "Kirchen, Schulen & Burgen",
      pt_wuestungen_sagen: "Wüstungen & Sagen",
      pt_historical_events: "Historische Ereignisse",
      legend_default: "Kartenzeichen",
      legend_corridors: "Korridore",
      legend_points: "Thematische Punkte",
      legend_relief: "Höhenschichten (m ü. NN)",
      legend_no_data: "Keine Angabe",
      legend_abandoned: "Gestrichelter Rand: historisch / erloschen",
      legend_wuestung: "† Wüstung (aufgegebener Ort)",
      entity_place: "Ortsflur 1870",
      entity_territory: "Landestheil 1870",
      entity_justizamt: "Justizamt 1870",
      entity_parochie: "Parochie 1870",
      entity_geology: "Geognostische Einheit",
      entity_forest: "Forstrevier 1870",
      entity_dialect: "Mundartzone 1870",
      entity_river: "Gewässer",
      entity_transport: "Verkehrsweg 1870",
      entity_isogloss: "Mundart-Isoglosse",
      entity_point: "Thematischer Beleg",
      tab_all: "Übersicht",
      tab_nature: "Natur",
      tab_landuse: "Landnutzung",
      tab_economy: "Wirtschaft",
      tab_society: "Gesellschaft",
      tab_history: "Geschichte",
      fact_elevation: "Höhenlage",
      fact_pop_1867: "Einwohner 1867",
      fact_houses_1867: "Wohnhäuser 1867",
      fact_growth: "Wachstum 1647–1867",
      fact_first_mention: "Ersterwähnung",
      fact_toponym: "Ortsnamenschicht",
      fact_landestheil: "Landestheil",
      fact_justizamt: "Justizamt 1870",
      fact_parochie: "Parochie 1870",
      fact_geology: "Geognosie",
      fact_dialect: "Mundart",
      fact_landuse: "Landnutzung",
      fact_soil: "Bodengüte",
      fact_flur_area: "Flurfläche",
      fact_density: "Dichte 1867",
      fact_villages: "Orte / Fluren",
      fact_dominant_trees: "Holzarten",
      fact_ownership: "Eigentum",
      fact_floesse: "Flößerei",
      fact_perlmuschel: "Flussperlmuschel",
      fact_mills: "Mühlen",
      fact_rocks: "Gesteine",
      fact_minerals: "Bodenschätze",
      fact_house_form: "Hausform",
      pop_series_title: "Bevölkerungsentwicklung",
      quotes_title: "Quellenbelege bei Brückner (1870)",
      edition_page: "Brückner S.",
      open_edition: "Edition S.",
      open_place: "Ortsdossier öffnen",
      member_places: "Zugehörige Orte (1870)",
      no_quotes: "Keine wörtlichen Zitate für diese Auswahl.",
      transect_hint: "Maus über das Profil bewegen, um die Position auf der Karte zu verfolgen; Klick öffnet den nächsten Ort.",
      corr_r: "Pearson r",
      corr_rho: "Spearman ρ",
      corr_n: "Stichprobe n",
      corr_slope: "Steigung",
      corr_hover_hint: "Punkt überfahren markiert die Ortsflur auf der Karte; Klick öffnet das Dossier.",
      compare_landestheile: "Landestheile",
      compare_justizaemter: "Justizämter",
      col_unit: "Gebiet",
      col_places: "Orte",
      col_elev: "Ø Höhe (m)",
      col_pop: "Einw. 1867",
      col_growth: "Wachstum %",
      col_density: "Einw./km²",
      col_forest: "Wald / Natur",
      col_economy: "Bergbau / Gew.",
      col_inst: "Kirchen / Sch.",
      method_title: "Historische Raumrekonstruktion",
      method_p1: "Alle Flächen (Ortsfluren, Justizämter, Parochien, Landestheile und Exklaven) bilden die historische Zugehörigkeit von 1870 nach Georg Brückner (Gera 1870) ab, nicht heutige Kreisgrenzen.",
      method_p2: "Jede Ortsflur wird durch gewichtete Voronoi-Abgrenzung gegen historische Nachbarorte rekonstruiert und nahtlos zu Parochien, Justizämtern und Landestheilen vereinigt. Höhenangaben bewahren preuß. Decimalfuß (1 Fuß = 0,3766 m).",
      regional_title: "Überörtliche & landesweite Belege",
      export_title: "GeoJSON- & Datenexport",
      download_bundle: "Vollständiges Atlas-Paket (JSON)",
      search_empty: "Keine Treffer",
      toponym_slavic: "Slawisch (-itz, -schütz, -a)",
      toponym_german_old: "Altdeutsch (-dorf, -bach, -berg)",
      toponym_german_clearing: "Rodung (-reuth, -grün, -rode)",
      toponym_other: "Sonstige / gemischt",
      lu_fertile_arable_valley: "Fruchtbares Acker- und Elsterthal",
      lu_mixed_arable_meadow: "Gemischter Acker- und Wiesenbau",
      lu_upland_pasture_flax: "Hochflächen-Weide und Flachsbau",
      lu_pond_plateau_mixed: "Teichplatte und Wechselwirtschaft",
      lu_forest_slate_upland: "Schiefergebirgs- und Waldflur",
      forest_conifer: "Fichte / Tanne",
      forest_pine: "Kiefer",
      forest_broadleaf: "Laub- / Mischwald",
      rail_line: "Eisenbahn (1859–1871)",
      chaussee_line: "Chaussee / Poststraße 1870",
      watershed_line: "Elster–Saale-Wasserscheide",
      floesse_line: "Flößerei-Gewässer",
      perlmuschel_line: "Perlmuschel-Vorkommen",
      units_inhabitants: "Einw.",
      units_houses: "Häuser",
      units_morgen: "Morgen",
      units_km2: "Einw./km²",
      units_fuss: "preuß. Fuß"
    },
    en: {
      skip_to_map: "Skip to map",
      toggle_rail: "Toggle map controls",
      brand_title: "Reuss j. L. 1870",
      brand_sub: "Historical Spatial Atlas",
      basemap_group: "Base plate",
      base_atlas: "Historical map",
      base_atlas_short: "Map 1870",
      base_geology: "Geology 1870",
      base_topplus: "TopPlusOpen",
      overlay_opacity: "1870 opacity",
      search_label: "Search settlement, district, parish, or forest",
      search_placeholder: "Place, district, parish, forest…",
      btn_analytics: "Analysis",
      toggle_lang: "Switch language",
      toggle_theme: "Switch colour scheme",
      sec_plates: "Plates I–VIII",
      sec_polygons: "Polygons & Choropleths",
      sec_corridors: "Corridors & Boundaries",
      sec_points: "Thematic Points",
      clear_points: "Clear",
      sec_timeline: "Time span",
      year_from: "From year",
      year_to: "To year",
      reset_years: "Full span",
      map_aria: "Interactive historical map of the Principality of Reuss Younger Line 1870",
      map_controls: "Map navigation",
      zoom_in: "Zoom in",
      zoom_out: "Zoom out",
      zoom_reset: "Reset view",
      toggle_legend: "Toggle legend",
      close_inspector: "Close dossier",
      close_dock: "Close analysis dock",
      dock_transect: "North–South Transect",
      dock_corr: "Spatial Correlation",
      dock_compare: "Territorial Comparison",
      dock_export: "Methodology & Export",
      poly_none: "No thematic polygons",
      poly_territories_1870: "Territories & Exclaves (1870)",
      poly_justizaemter_1870: "Judicial Districts (1870)",
      poly_parochien_1870: "Parishes / Kirchspiele (1870)",
      poly_geology_1870: "Geognostic Formations",
      poly_forests_1870: "Forest Districts & Woods (1870)",
      poly_landuse_soil: "Land Use & Soil Quality",
      poly_pop_density_1867: "Population Density 1867",
      poly_pop_growth_1647_1867: "Population Growth 1647–1867",
      poly_colonization_year: "Colonisation & First Mention",
      poly_toponym_layer: "Place-Name Layers",
      poly_dialect_zones_1870: "Dialect & House-Form Zones",
      corr_rivers: "Waters, Watershed & Timber Floating",
      corr_transport: "Highroads & Railways (1870)",
      corr_isoglosses: "Dialect Isoglosses",
      pt_elevation_peaks: "Peaks & Elevations",
      pt_climate_stations: "Climate & Phenology",
      pt_flora_fauna: "Flora & Fauna",
      pt_crops_estates: "Arable Crops & Estates",
      pt_livestock_ponds: "Livestock & Fishponds",
      pt_mining_hammers: "Mining, Slate & Hammer Mills",
      pt_industry_mills: "Industry, Textiles & Water Mills",
      pt_institutions_monuments: "Churches, Schools & Castles",
      pt_wuestungen_sagen: "Deserted Villages & Legends",
      pt_historical_events: "Historical Events",
      legend_default: "Map key",
      legend_corridors: "Corridors",
      legend_points: "Thematic points",
      legend_relief: "Hypsometric relief (m a.s.l.)",
      legend_no_data: "No data",
      legend_abandoned: "Dashed outline: historic / extinct",
      legend_wuestung: "† Deserted medieval village (Wüstung)",
      entity_place: "Village Flur 1870",
      entity_territory: "Territory 1870",
      entity_justizamt: "Judicial District 1870",
      entity_parochie: "Parish 1870",
      entity_geology: "Geognostic Formation",
      entity_forest: "Forest District 1870",
      entity_dialect: "Dialect Zone 1870",
      entity_river: "Watercourse",
      entity_transport: "Transport Corridor 1870",
      entity_isogloss: "Dialect Isogloss",
      entity_point: "Thematic Record",
      tab_all: "Overview",
      tab_nature: "Nature",
      tab_landuse: "Land Use",
      tab_economy: "Economy",
      tab_society: "Society",
      tab_history: "History",
      fact_elevation: "Elevation",
      fact_pop_1867: "Population 1867",
      fact_houses_1867: "Houses 1867",
      fact_growth: "Growth 1647–1867",
      fact_first_mention: "First mention",
      fact_toponym: "Toponym layer",
      fact_landestheil: "Territory",
      fact_justizamt: "Judicial district",
      fact_parochie: "Parish 1870",
      fact_geology: "Geology",
      fact_dialect: "Dialect zone",
      fact_landuse: "Land use",
      fact_soil: "Soil quality",
      fact_flur_area: "Flur area",
      fact_density: "Density 1867",
      fact_villages: "Settlements / Fluren",
      fact_dominant_trees: "Dominant timber",
      fact_ownership: "Ownership",
      fact_floesse: "Timber floating",
      fact_perlmuschel: "Pearl mussels",
      fact_mills: "Water mills",
      fact_rocks: "Lithology",
      fact_minerals: "Mineral resources",
      fact_house_form: "House form",
      pop_series_title: "Population trajectory",
      quotes_title: "Verbatim citations from Brückner (1870)",
      edition_page: "Brückner p.",
      open_edition: "Edition p.",
      open_place: "Open settlement dossier",
      member_places: "Member settlements (1870)",
      no_quotes: "No verbatim citations for this selection.",
      transect_hint: "Move across the profile to track position on the map; click to open the nearest settlement.",
      corr_r: "Pearson r",
      corr_rho: "Spearman ρ",
      corr_n: "Sample n",
      corr_slope: "Slope",
      corr_hover_hint: "Hover a dot to highlight its 1870 village Flur on the map; click to open its dossier.",
      compare_landestheile: "Territories",
      compare_justizaemter: "Judicial districts",
      col_unit: "Unit",
      col_places: "Places",
      col_elev: "Mean elev. (m)",
      col_pop: "Pop. 1867",
      col_growth: "Growth %",
      col_density: "Pop./km²",
      col_forest: "Forest / Nature",
      col_economy: "Mining / Ind.",
      col_inst: "Churches / Sch.",
      method_title: "Historical Spatial Reconstruction",
      method_p1: "Every polygon (village Fluren, judicial districts, parishes, territories and exclaves) reflects 1870 historical membership from Georg Brückner (Gera 1870), never modern administrative borders.",
      method_p2: "Each historic Flur is reconstructed via Voronoi tessellation bounded against 1870 neighbouring settlements and dissolved cleanly into parishes, Justizämter and Landestheile. Elevations retain Prussian decimal feet (1 foot = 0.3766 m).",
      regional_title: "Territory-wide & Regional Statements",
      export_title: "GeoJSON & Data Export",
      download_bundle: "Complete Atlas Bundle (JSON)",
      search_empty: "No matches",
      toponym_slavic: "Slavic (-itz, -schütz, -a)",
      toponym_german_old: "Old German (-dorf, -bach, -berg)",
      toponym_german_clearing: "Upland clearing (-reuth, -grün, -rode)",
      toponym_other: "Other / mixed",
      lu_fertile_arable_valley: "Fertile valley arable & orchards",
      lu_mixed_arable_meadow: "Mixed arable & meadowland",
      lu_upland_pasture_flax: "Upland pasture & flax",
      lu_pond_plateau_mixed: "Pond plateau & mixed farming",
      lu_forest_slate_upland: "Slate upland & woodland",
      forest_conifer: "Spruce / Fir",
      forest_pine: "Scots Pine",
      forest_broadleaf: "Broadleaf / Mixed",
      rail_line: "Railway (1859–1871)",
      chaussee_line: "Highroad / Chaussee 1870",
      watershed_line: "Elster–Saale watershed divide",
      floesse_line: "Timber-floating reach",
      perlmuschel_line: "Freshwater pearl mussel reach",
      units_inhabitants: "inh.",
      units_houses: "houses",
      units_morgen: "Morgen",
      units_km2: "inh./km²",
      units_fuss: "Pruss. ft"
    }
  };

  let lang = "de";

  function getLang() {
    return lang;
  }

  function setLang(next) {
    lang = next === "en" ? "en" : "de";
    document.documentElement.lang = lang;
    applyDom();
  }

  function t(key) {
    return (STRINGS[lang] && STRINGS[lang][key]) || STRINGS.de[key] || key;
  }

  function pick(obj, baseKey) {
    if (!obj) return "";
    const k = `${baseKey}_${lang}`;
    if (obj[k] !== undefined && obj[k] !== null && obj[k] !== "") return obj[k];
    const alt = `${baseKey}_${lang === "de" ? "en" : "de"}`;
    if (obj[alt] !== undefined && obj[alt] !== null && obj[alt] !== "") return obj[alt];
    return obj[baseKey] || "";
  }

  function fmtInt(n) {
    if (n === null || n === undefined || Number.isNaN(Number(n))) return "–";
    return new Intl.NumberFormat(lang === "de" ? "de-DE" : "en-GB", { maximumFractionDigits: 0 }).format(Number(n));
  }

  function fmtDec(n, digits = 1) {
    if (n === null || n === undefined || Number.isNaN(Number(n))) return "–";
    return new Intl.NumberFormat(lang === "de" ? "de-DE" : "en-GB", {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits
    }).format(Number(n));
  }

  function fmtPct(n) {
    if (n === null || n === undefined || Number.isNaN(Number(n))) return "–";
    const num = Number(n);
    const sign = num > 0 ? "+" : "";
    return `${sign}${fmtDec(num, 0)} %`;
  }

  function fmtElevation(fuss, meters) {
    const m = meters !== null && meters !== undefined
      ? Math.round(Number(meters))
      : (fuss !== null && fuss !== undefined ? Math.round(Number(fuss) * 0.3766242) : null);
    if (fuss !== null && fuss !== undefined && m !== null) {
      return `${fmtInt(fuss)} ${t("units_fuss")} (${fmtInt(m)} m)`;
    }
    if (m !== null) return `${fmtInt(m)} m`;
    return "–";
  }

  function applyDom() {
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      el.textContent = t(el.dataset.i18n);
    });
    document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
      el.setAttribute("placeholder", t(el.dataset.i18nPlaceholder));
    });
    document.querySelectorAll("[data-i18n-aria]").forEach((el) => {
      el.setAttribute("aria-label", t(el.dataset.i18nAria));
    });
    const btnLang = document.getElementById("btn-lang");
    if (btnLang) btnLang.textContent = lang === "de" ? "EN" : "DE";
  }

  return { getLang, setLang, t, pick, fmtInt, fmtDec, fmtPct, fmtElevation, applyDom };
})();
