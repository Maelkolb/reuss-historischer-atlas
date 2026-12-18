# Reuß j. L. 1870 Historical Spatial Atlas — Design Brief

Subject: an interactive Historical GIS and spatial atlas of the Principality of Reuss Younger Line (*Fürstenthum Reuß jüngerer Linie*), reconstructing the 1870 historical space directly from Georg Brückner's *Volks- und Landeskunde des Fürstenthums Reuß j. L.* (Gera: Köhler 1870, 856 pp.; digital edition at `maelkolb.github.io/Thuringia-digital-edition`).

Audience: historians, historical geographers, regional scholars, ecologists, and readers of the digital edition.

Job: reconstruct and explore 1870 historical territorial, administrative, ecclesiastical, geological, woodland, agricultural, demographic, toponymic, and dialectal polygons — never modern administrative boundaries — alongside historical corridors, thematic point distributions, an 80 km North–South geotransect, bi-directionally linked spatial correlations, and a unified cross-domain entity dossier with verbatim 1870 citations.

## Aesthetic direction

19th-century German *Historischer Handatlas* (*Stieler*, *Perthes*, *Historischer Atlas von Thüringen*) disciplined by `edition-ui` house rules:
- The historical map and Brückner's 1870 text are the subjects; interface chrome stays thin, quiet, and structural.
- Warm rag-paper ground (`--paper`), iron-gall ink (`--ink`), Prussian-blue hydrography (`--water`), muted hypsometric elevation bands, watercolour *Grenzkolorit* washes for 1870 territories, and refined colorblind-safe mineral choropleth ramps.
- Zero decorative clutter: no middot (`·`) separators anywhere, no uppercase eyebrow or kicker labels, no explanatory filler sentences under controls, no hero KPI cards, no rounded card grids, no onboarding popups, no gradient washes.
- Sentence case for UI labels. Tabular lining numerals (`font-variant-numeric: tabular-nums`) for counts, elevations, densities, populations, and years; en dashes (`–`) for ranges.
- Period cartographic typography on the map: water names in italic, *Landestheil* and neighbouring state names in letter-spaced small caps (`font-variant: small-caps`), settlement names in upright roman.

## Colour tokens

| Token | Light | Dark | Role |
|---|---|---|---|
| `--paper` | `#f4efe4` | `#1a1916` | Map canvas ground and primary rag paper |
| `--paper-2` | `#ebe4d5` | `#22201c` | Recessed surfaces, table headers, hover rows |
| `--surface` | `#f9f6ee` | `#201e1a` | Left atlas rail, right dossier drawer, analysis dock, legend plate |
| `--ink` | `#25231f` | `#e5decb` | Primary text, crisp borders, active cartographic outlines |
| `--ink-2` | `#4d473e` | `#bfb6a3` | Secondary metadata, inactive labels |
| `--muted` | `#6e6659` | `#968d7b` | Subtle counts, citations, scale bar, axis ticks |
| `--rule` | `#d8cebc` | `#38342c` | 1 px hairline structural rules |
| `--rule-strong` | `#bcae97` | `#524b40` | Input borders, active edges |
| `--accent` | `#743d25` | `#d9a473` | Edition citations, active underlines, selected polygon focus |
| `--water` | `#284c70` | `#85acd0` | Primary rivers, ponds, hydrographic highlights |
| `--water-wash` | `#8ba5b8` | `#455e74` | Secondary brooks and quiet hydrography |
| `--focus` | `#2a78d6` | `#6aa8f0` | Keyboard focus ring |

### Hypsometric relief bands (Historische Karte 1870)

| Band | Light | Dark |
|---|---|---|
| `< 300 m` | `#f0e9db` | `#1e1c18` |
| `300–400 m` | `#e7decb` | `#24211c` |
| `400–500 m` | `#ddd2bb` | `#2a2620` |
| `500–600 m` | `#d1c4a9` | `#312c24` |
| `600–700 m` | `#c4b495` | `#393228` |
| `700+ m` | `#b5a281` | `#433a2d` |

### Grenzkolorit & thematic polygon ramps

- **Landestheile & Exklaven (1870)**: Gera (`#b86f63`), Gera-Exklave Lichtenberg (`#c7887a`), Pflege Reichenfels / Hohenleuben (`#9c7d9e`), Schleiz (`#b89b49`), Lobenstein-Ebersdorf (`#6f8e5f`).
- **Geognostik (Brückner Ch. I.5)**: Kulm / Thonschiefer (`#848d94`), Devon / Diabas (`#698878`), Zechstein (`#c9ae6b`), Rotliegendes (`#b87362`), Buntsandstein (`#c98c68`), Alluvium (`#d6c7a4`), Kambrium / Phycoden (`#7d738c`).
- **Forstreviere (1870)**: Fichte / Tanne (`#355e43`), Kiefer (`#6f8a52`), Laubwald / Mischwald (`#8fa45e`).
- **Sequential mineral ramps (density, growth, colonization)**: warm parchment-to-ochre-to-sienna-to-umber (colorblind-safe sequential luminance steps) and teal-to-parchment-to-terracotta for diverging demographic growth (`1647–1867`).
- **Toponymic layers**: Slavic (`#5e7699`), Old German (`#b58b46`), Upland clearing `-grün/-reuth` (`#5d8660`), Other (`#998e7c`).
- **Dialect zones**: Osterländisch (`#c28f6b`), Vogtländisch (`#7f9872`), Fränkisch (`#7389a4`).

### Thematic point symbology (10 layers)

Each point layer pairs a mineral pigment with a distinct geometric SVG glyph so stacked layers remain legible without relying on hue alone:
1. `elevation_peaks` (`#785c40`, upward triangle)
2. `climate_stations` (`#3f7391`, concentric ring with dot)
3. `flora_fauna` (`#267d62`, botanical leaf)
4. `crops_estates` (`#a97614`, upright diamond)
5. `livestock_ponds` (`#8c6629`, hexagon)
6. `mining_hammers` (`#474b6e`, rotated square with cross)
7. `industry_mills` (`#ba5429`, cogged disc)
8. `institutions_monuments` (`#2f6499`, architectural cross / shield)
9. `wuestungen_sagen` (`#7c4654`, historical dagger / cross)
10. `historical_events` (`#b3383e`, eight-point star)

Co-located active layers offset radially in screen pixels around a subtle coordinate anchor; historical or abandoned features render hollow with dashed strokes.

## Typography

Self-hosted woff2 fonts in `site/vendor/fonts/` (zero external CDN calls):
- **Source Serif 4** (variable optical size): atlas title, map labels, dossier headings, verbatim 1870 quotes, scholarly notes.
- **Source Sans 3** (variable weight): layer controls, selectors, tabular statistics, legends, chart axes.
- **IBM Plex Mono**: page citations, coordinates, dates, GeoJSON filenames, correlation coefficients.

## Layout & viewport contract

### Desktop (1400 px)

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ Reuß j. L. 1870  [Historisch|Geognostik|TopPlus] [Opacity]  [Search]         │ 46 px
│                                                  [Analyse] [DE/EN] [◑]       │
├──────────────────────┬───────────────────────────────────────────────────────┤
│ Left Atlas Rail      │ Interactive Historical Leaflet GIS                    │
│ (312 px, collapsible)│                                                       │
│ - 8 Tafeln (I–VIII)  │   [+][-][Reset] (top-right)                          │
│ - 11 Polygon Modes   │                       ┌─────────────────────────────┐ │
│ - 3 Corridors        │                       │ Slide-over Entity Dossier   │ │
│ - 10 Point Layers    │  [Dynamic Legend]     │ (410 px, right edge,        │ │
│ - 999–1870 Timeline  │  (bottom-left)        │  cross-linked to polygons)  │ │
│                      │                       └─────────────────────────────┘ │
│                      ├───────────────────────────────────────────────────────┤
│                      │ Collapsible Bottom Geospatial Analysis Dock (260 px)  │
│                      │ [Nord–Süd-Profil | Korrelation | Vergleich | Export]  │
└──────────────────────┴───────────────────────────────────────────────────────┘
```

### Mobile (390 px)

- Single-row 46 px top bar with menu button, compact atlas title, analysis dock toggle, language and theme toggles; zero horizontal overflow.
- Left Atlas Rail slides over (`min(324px, 90vw)`).
- Right Entity Dossier opens as a bottom sheet (`max-height: 76dvh`).
- Bottom Geospatial Analysis Dock expands cleanly above the bottom edge (`max-height: 58dvh`) with touch-friendly tabs and horizontally scrollable tables where needed.

## URL hash deep-link contract

`#plate=<id>&base=atlas|geology|topplus&opacity=<0-100>&poly=<mode>&corridors=<c1,c2>&points=<p1,p2>&entity=<type:id>&place=<id>&year=<min>-<max>&dock=transect|corr|compare|export&corr=<id>&q=<query>`

## Offline & deployment contract

- 100% offline-capable on `file://` and HTTPS GitHub Pages: Leaflet 1.9.4 and all woff2 fonts are vendored locally in `site/vendor/`; data loads via `<script src="data/atlas_bundle.js">` (`window.REUSS_ATLAS`) with `fetch('data/atlas_bundle.json')` fallback.
- `Historische Karte 1870` and `Geognostik 1870` operate completely offline; `TopPlusOpen (Modern)` loads BKG WMTS `web_grau` with graceful OSM fallback and an opacity slider for comparing 1870 historical polygons against modern topography.
- Vanilla ES6+ modules with readable names and near-zero comments.
