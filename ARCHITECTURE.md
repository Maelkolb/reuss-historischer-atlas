# Reuss 1870 Historical GIS Atlas (Opus Magnum) — Shared Architecture & Data Contract

## Core Principle
Reconstruct the **1870 historical space of the Principality of Reuß jüngerer Linie** directly from Georg Brückner's *Volks- und Landeskunde des Fürstenthums Reuß j. L.* (Gera: Köhler 1870; verified digital edition at `C:\Users\totom\Projects\reuss-edition`, live at `https://maelkolb.github.io/Thuringia-digital-edition`).

- **NO `fons` pipeline**: All data is compiled directly by specialist research and geospatial scripts from the verified digital edition (`data/pages/*.json`, `data/text/sections/*.txt`, `data/gazetteer/G1..G6.json`, `data/entities/registry.json`, `data/analyses/*.json`, `data/analyses/_archive/*.json`, `data/analyses/_shared/*.json`).
- **Historical Space, NOT Modern Polygons**: Every territorial, administrative, ecclesiastical, geological, forest, land-use, and dialect polygon reflects **1870 historical membership and geography** (Landestheile, Exclaves, 1870 Justizämter, 1870 Parochien, individual historical village Fluren bounded against 1870 foreign neighbour settlements, Brückner's geognostic strata, historical Forstreviere, and Brückner's dialect zones).
- **Zero Fabricated Coordinates or Numbers**: Every coordinate, polygon vertex provenance, population count, acreage, elevation, and historical date must cite its verified source and Brückner 1870 page(s). Every citation links directly to `https://maelkolb.github.io/Thuringia-digital-edition/seite/<page>.html`.
- **No GUI Windows**: Always set `MPLBACKEND=Agg` before any matplotlib import.
- **No Overwriting v1**: `C:\Users\totom\Projects\reuss-gis-atlas` stays untouched. Everything lives in `C:\Users\totom\Projects\reuss-historischer-atlas`.

## Directory & File Ownership

| Worker | Owned Directories / Files |
|---|---|
| `historical-geographer` | `geo/`, `scripts/build_historical_space.py` |
| `nature-landuse-researcher` | `data/domains/nature_landuse/`, `scripts/extract_nature_landuse.py` |
| `society-history-researcher` | `data/domains/society_history/`, `scripts/extract_society_history.py` |
| `spatial-synthesizer` | `scripts/compile_atlas.py`, `scripts/spatial_analytics.py`, `data/atlas_bundle.json`, `data/validation_report.json`, `site/data/` |
| `cartography-ui-architect` | `DESIGN.md`, `site/index.html`, `site/css/`, `site/js/`, `site/vendor/`, `site/.nojekyll`, `scripts/build_site.py` |
| `opus-qa-publisher` | `README.md`, `LICENSE`, `tools/qa_verify.mjs`, git repo & GitHub Pages deployment |

## Canonical Historical IDs & Precision Standard

- Every Reuß j. L. settlement uses its canonical slug from `reuss-edition/data/gazetteer/G1..G6.json` (e.g. `gera`, `schleiz`, `lobenstein`, `ebersdorf`, `hirschberg`, `saalburg`, `tanna`, `wurzbach`, `hohenleuben`, `koestritz`, `langenwetzendorf`, `triebes`, `plothen`, etc.).
- Historical units:
  - Elevation: `1 preuß. Decimalfuß = 0.3766242 m` (Brückner p. 11 fn.)
  - Temperature: `°C = °R * 1.25`
  - Area: preserve exact Brückner unit (`Morgen`, `Acker`, `□Meilen`) alongside metric conversion where unambiguous (`1 preuß. Morgen = 0.255322 ha`, `1 geogr. □Meile = 55.0629 km²`).
- Coordinate precision tags: `exact_settlement`, `exact_landmark`, `water_reach`, `historic_flur`, `parish_area`, `justizamt_area`, `landestheil_area`, `territory_wide`.

## Compiled Atlas Data Contract (`data/atlas_bundle.json` and `site/data/atlas_bundle.js` -> `window.REUSS_ATLAS`)

```json
{
  "meta": {
    "title_de": "Historischer Raum- und Themenatlas Reuß j. L. (1870)",
    "title_en": "Historical Spatial Atlas of Reuss Younger Line (1870)",
    "edition_base_url": "https://maelkolb.github.io/Thuringia-digital-edition",
    "generated_at": "ISO-8601",
    "bounds": [[50.34, 11.42], [50.99, 12.18]],
    "counts": {
      "villages_fluren": 0,
      "justizaemter": 0,
      "parochien": 0,
      "forstreviere": 0,
      "geology_zones": 0,
      "dialect_zones": 0,
      "thematic_features": 0,
      "historical_events": 0,
      "wuestungen": 0,
      "cited_pages": 0
    }
  },
  "plates": [
    {
      "id": "nature_geology",
      "num": "I",
      "de": "Naturraum, Relief & Geognosie",
      "en": "Physical Landscape, Relief & Geology",
      "basemap": "atlas",
      "polygon_layer": "geology_1870",
      "corridors": ["rivers", "watershed"],
      "points": ["elevation_peaks", "climate_stations"],
      "note_de": "...",
      "note_en": "..."
    }
  ],
  "polygons": {
    "fluren_1870": "FeatureCollection (individual 1870 village Flur polygons with full cross-domain attributes!)",
    "territories_1870": "FeatureCollection (Landestheile + named exclaves dissolved from fluren_1870)",
    "justizaemter_1870": "FeatureCollection (1870 judicial districts dissolved from fluren_1870)",
    "parochien_1870": "FeatureCollection (1870 church parishes dissolved from fluren_1870)",
    "geology_1870": "FeatureCollection (Brückner Ch. I.5 geognostic formations)",
    "forests_1870": "FeatureCollection (Brückner Ch. I.8 / III.4 Forstreviere & woodland complexes)",
    "dialect_zones_1870": "FeatureCollection (Brückner Ch. II.3 dialect & vernacular house-type zones)"
  },
  "basemap": {
    "relief": "FeatureCollection (DEM hypsometric bands 150-800m, 50.15-51.15 N, 10.95-12.65 E)",
    "rivers": "FeatureCollection (named rivers/brooks with rank, floesse, perlmuschel, mills, quotes)",
    "ponds": "FeatureCollection (Plothener Teiche & Oberland ponds)",
    "watershed": "FeatureCollection (Elster-Saale watershed divide)",
    "transport_1870": "FeatureCollection (1859/1865/1871 railways + 1870 Chausseen)",
    "dialect_isoglosses": "FeatureCollection (historical Osterländisch / Vogtländisch / Fränkisch isogloss lines)",
    "neighbours": [{"name": "Sachsen-Weimar", "lat": 50.76, "lon": 11.72}]
  },
  "point_layers": {
    "elevation_peaks": [],
    "climate_stations": [],
    "flora_fauna": [],
    "crops_estates": [],
    "livestock_ponds": [],
    "mining_hammers": [],
    "industry_mills": [],
    "institutions_monuments": [],
    "wuestungen_sagen": [],
    "historical_events": []
  },
  "places": {
    "<place_id>": {
      "id": "gera",
      "name": "Gera",
      "lat": 50.88029,
      "lon": 12.08187,
      "landestheil": "Gera",
      "exclave_group": "Gera-Hauptland",
      "justizamt": "Gera",
      "parochie": "Gera",
      "kind": "Stadt",
      "kind_en": "Town",
      "elevation_fuss": 518,
      "elevation_m": 195,
      "first_mention_year": 995,
      "toponym_layer": "slavic|german_old|german_clearing|other",
      "settlement_form": "...",
      "dialect_zone": "Osterländisch",
      "geology_unit": "Elsterthal-Alluvium / Zechstein",
      "pop_series": {"1647": 0, "1794": 0, "1834": 0, "1867": 16323},
      "pop_growth_pct": 0.0,
      "houses_1867": 1087,
      "landuse": {"flur_morgen": null, "dominant_use": "...", "soil_quality": "...", "forest_share_pct": null, "arable_crops": [], "livestock": {}},
      "economy": {"mining": [], "industry": [], "mills": 0, "estates": []},
      "society": {"church": true, "school": true, "customs_sagen": [], "health": []},
      "nature": {"waters": [], "flora": [], "fauna": [], "climate": []},
      "events": [],
      "quotes": [{"domain": "landuse", "page": "416", "text": "...", "url": "..."}],
      "gazetteer_page": "416",
      "edition_url": "https://maelkolb.github.io/Thuringia-digital-edition/seite/416.html",
      "geonames": 2921232
    }
  },
  "analytics": {
    "transect": {
      "title_de": "Nord–Süd-Profil: Elsterthal bis Frankenwald (ca. 80 km)",
      "title_en": "North–South Transect: Elster Valley to Franconian Forest (~80 km)",
      "points": [{"km": 0.0, "lat": 50.95, "lon": 12.00, "elev_m": 190, "landestheil": "Gera", "geology": "Zechstein", "dialect": "Osterländisch", "landuse": "Ackerbau/Obst", "nearest_place_id": "caaschwitz", "label": "Caaschwitz"}]
    },
    "correlations": [
      {
        "id": "elev_vs_first_mention",
        "x_label_de": "Höhenlage (m ü. NN)", "x_label_en": "Elevation (m a.s.l.)",
        "y_label_de": "Ersterwähnung (Jahr)", "y_label_en": "First Mention (Year)",
        "r": 0.0, "n": 0,
        "points": [{"place_id": "gera", "name": "Gera", "landestheil": "Gera", "x": 195, "y": 995}]
      }
    ],
    "territorial_matrix": {
      "by_landestheil": [],
      "by_justizamt": []
    },
    "regional_records": []
  }
}
```
