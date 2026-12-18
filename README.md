# Reuss 1870 Historical GIS Atlas

Live atlas: https://maelkolb.github.io/reuss-historischer-atlas/

Source digital edition: https://maelkolb.github.io/Thuringia-digital-edition/

An interactive historical GIS and thematic atlas of the Principality of Reuss Younger Line (*Fürstenthum Reuß jüngerer Linie*), compiled directly from Georg Brückner's *Volks- und Landeskunde des Fürstenthums Reuß j. L.* (Gera: Köhler, 1870; 856 pages). Plotted features, polygons, and statistical tables link back to Brückner's text and the matching printed page in the Thuringia Digital Edition.

All datasets in this repository were compiled directly from the digital edition files (`reuss-edition`: page JSONs, section transcripts, Part II gazetteer entries, entity registry, and thematic analyses) by deterministic Python scripts. The pipeline does not use `fons` or automated LLM statement extraction; every coordinate, area, elevation, census figure, and historical date comes from verified edition records or referenced spatial sources.

## Reconstructing 1870 historical space

Modern German municipal and district borders do not match the territorial geography of 1870, when Reuss Younger Line consisted of three separated districts with enclaves and exclaves surrounded by eight neighbouring states. The spatial backbone in `geo/` reconstructs the 1870 geography from individual historical village lands (*Fluren*) rather than adapting contemporary administrative boundaries.

All 177 landed settlement *Fluren* attested in Brückner's Part II gazetteer were tessellated against a belt of 1870 foreign neighbour settlements drawn from OpenStreetMap and clipped cleanly at external borders. The resulting 177 village polygons cover 859.2 km², within 3.6% of Brückner's published area of 829.2 km² (15.06 geographical square miles). Every higher-order historical polygon layer is dissolved directly from those 177 *Fluren* so boundaries align without gaps or overlaps:

- Five territorial units and exclaves: Gera Hauptland (with the Sachsen-Altenburg enclave of Röpsen preserved as an interior hole), the Gera exclave of Lichtenberg, Otticha, Pohlen, and Kleinfalke, Schleiz Hauptland, Pflege Reichenfels / Amt Hohenleuben, and Lobenstein-Ebersdorf.
- Eight 1870 judicial districts (*Justizämter*): Gera I (Stadtamt), Gera II (Landamt), Hohenleuben, Schleiz I, Schleiz II, Lobenstein I, Lobenstein II, and Hirschberg.
- Seventy historical church parishes (*Parochien*) reconstructed from Part II ecclesiastical affiliations.
- Eight geognostic formations from Brückner Chapter I.5: Cambrian and Silurian clay and roofing slate, Devonian diabase and limestone, Culm greywacke and slate, Rotliegend, Zechstein, Buntsandstein, the Miocene lignite basin around Aga and Seeligenstädt, and White Elster valley alluvium.
- Twenty-six forest districts (*Forstreviere*) from Chapters I.8 and III.4.
- Three dialect and vernacular house-form zones from Chapter II.3 (Osterländisch, Vogtländisch, and Fränkisch-Oberländisch), accompanied by four dialect isogloss lines.

The offline cartographic basemap pairs these historical layers with seven hypsometric elevation bands derived from Terrarium DEM tiles (from under 250 m to over 700 m), 19 named rivers and brooks, 84 pond polygons across the Plothener Teiche plateau, the Elster–Saale watershed divide, 13 railway and *Chaussee* corridors as of 1870, and eight neighbouring-state labels. When online, readers can toggle BKG TopPlusOpen Grey tiles beneath the 1870 layers with an opacity slider to compare historical territories against modern topography.

## Thematic coverage and geospatial findings

The compiled bundle (`data/atlas_bundle.json`, 4.3 MB) unifies 269 places, 2,455 thematic point records across ten layers (257 elevation peaks, 9 climate stations, 158 flora and fauna records, 78 crop and estate entries, 118 livestock and pond records, 51 mining and iron-hammer sites, 145 mills and industries, 381 institutions and monuments, 147 *Wüstungen* and folklore records covering 41 deserted villages, and 1,111 dated historical events from 999 to 1870), and 393 distinct cited pages in Brückner's book. The interface arranges these into eight curated atlas plates (*Tafeln I–VIII*), eleven polygon and choropleth modes, three corridor overlays, a 999–1870 timeline filter, a cross-linked entity dossier with census sparklines and verbatim quotes, and a collapsible geospatial analysis dock.

Three spatial patterns stand out in the compiled analytics:

1. Elevation and toponymic stratification (n = 179 settlements; Pearson r = +0.343, Spearman rho = +0.356, p = 2.58 × 10⁻⁶). Slavic place names (*-itz*, *-schütz*, *-a*) cluster in the lowlands at a mean elevation of 341.9 m (median 282 m, n = 81). Old German names (*-dorf*, *-bach*, *-berg*) average 419.1 m (median 430 m, n = 89). Upland clearing names (*-grün*, *-reuth*, *-rode*) sit highest at 522.0 m (median 555 m, n = 9), a 180 m mean shift from valley to ridge.
2. Relief and 1867 population density (n = 176 *Fluren*; Spearman rho = -0.262, r = -0.143, p = 0.058). Density drops steadily across the 86.7 km North–South geotransect (160 DEM points from 175 m at Caaschwitz to 695 m near Titschendorf): Gera recorded 38,147 inhabitants in Brückner's 1867 census (p. 412; mean elevation 254 m, 162.6 inhabitants/km², +354.9% growth since 1647), Schleiz recorded 27,368 inhabitants (p. 573; 464 m, 91.5/km², +197.3%), and Lobenstein-Ebersdorf recorded 22,359 inhabitants (p. 708; 547 m, 68.7/km², +245.4%).
3. Elevation and livestock intensity (n = 172 *Fluren*; r = -0.318, rho = -0.230, p = 2.18 × 10⁻⁵). Livestock per 100 inhabitants is highest in lowland manorial villages with large Merino sheep flocks and lowest in upland slate-quarrying and weaving settlements.

## Repository layout

| Path | Contents |
|---|---|
| `geo/` | Reconstructed 1870 historical polygons (`fluren_1870`, `territories_1870`, `justizaemter_1870`, `parochien_1870`), offline DEM relief contours, hydrography, railways, and cached reference extracts |
| `data/domains/nature_landuse/` | Geology and *Forstreviere* polygons, ecological features, and place-level land use and agriculture tables |
| `data/domains/society_history/` | Dialect zones, isoglosses, 1870 transport corridors, demography, economy, *Wüstungen*, and dated historical events |
| `data/` | Compiled `atlas_bundle.json` and integrity checks in `validation_report.json` |
| `scripts/` | Python scripts for historical space reconstruction, domain compilation, spatial analytics, bundle synthesis, and site build verification |
| `site/` | Static bilingual (DE/EN) Web GIS application with vendored Leaflet 1.9.4 and local woff2 fonts, `data/atlas_bundle.js`, and ten downloadable GeoJSON exports in `site/data/geojson/` |
| `tools/` | Zero-dependency headless Edge CDP verification suite (`qa_verify.mjs`) |
| `ARCHITECTURE.md`, `DESIGN.md` | Shared data contract and cartographic design specification |

## Running locally and verifying the build

The static site has no external CDN dependencies and opens directly from disk via `site/index.html` (`site/data/atlas_bundle.js` registers `window.REUSS_ATLAS` so `file://` avoids CORS restrictions). To validate the site bundle and serve it locally at `http://127.0.0.1:8765/`:

```bash
python scripts/build_site.py
python -m http.server 8765 --directory site
```

To run the automated headless Microsoft Edge verification suite (checks HTTP localhost and `file://` offline mode, 1400 px light and dark themes, 390 px mobile layout, TopPlusOpen tile overlay, geotransect and scatter docks, dossier cross-links, DE/EN switching, URL hash deep-linking, census accuracy, and zero console or layout errors):

```bash
node tools/qa_verify.mjs
```

To rebuild the full spatial and thematic pipeline from a local checkout of `reuss-edition` (requires Python 3.12+ with `shapely` and `numpy`):

```bash
python scripts/build_historical_space.py
python scripts/extract_nature_landuse.py
python scripts/extract_society_history.py
python scripts/compile_atlas.py
python scripts/build_site.py
```

## Licences and attributions

Source code and build scripts in this repository are released under the MIT Licence. The reconstructed 1870 historical spatial layers, domain datasets, compiled atlas bundle, and downloadable GeoJSON exports are released under the Creative Commons Attribution 4.0 International Licence (CC BY 4.0).

Source text: Georg Brückner, *Volks- und Landeskunde des Fürstenthums Reuß j. L.* (Gera: Köhler, 1870), public domain, digitised by the Bayerische Staatsbibliothek (BSB München) and transcribed in the Thuringia Digital Edition (CC BY 4.0). Geographic and basemap attributions include OpenStreetMap contributors (ODbL 1.0), BKG TopPlusOpen (`dl-de/by-2-0`), Mapzen / AWS Terrarium elevation tiles (public domain), GeoNames (CC BY 4.0), and Wikidata (CC0). Vendored software and fonts in `site/vendor/` comprise Leaflet 1.9.4 (BSD-2-Clause) and Source Serif 4, Source Sans 3, and IBM Plex Mono (SIL Open Font Licence 1.1). See `LICENSE` for full terms.
