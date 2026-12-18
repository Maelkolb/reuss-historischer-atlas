from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from shapely.geometry import Point, mapping, shape
from shapely.ops import unary_union
from shapely.prepared import prep

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from spatial_analytics import (
    ATLAS_BBOX,
    FUSS_TO_M,
    MORGEN_TO_HA,
    REUSS_BBOX,
    build_geotransect,
    compute_correlations,
    compute_territorial_matrix,
    polygon_area_km2,
    round_coords,
    validate_geojson_fc,
)

ROOT = SCRIPT_DIR.parent
GEO_DIR = ROOT / "geo"
NATURE_DIR = ROOT / "data" / "domains" / "nature_landuse"
SOCIETY_DIR = ROOT / "data" / "domains" / "society_history"
DATA_DIR = ROOT / "data"
SITE_DATA_DIR = ROOT / "site" / "data"
SITE_GEOJSON_DIR = SITE_DATA_DIR / "geojson"

EDITION_DIR = Path(r"C:\Users\totom\Projects\reuss-edition\data")
EDITION_BASE_URL = "https://maelkolb.github.io/Thuringia-digital-edition"

POINT_LAYER_NAMES = [
    "elevation_peaks",
    "climate_stations",
    "flora_fauna",
    "crops_estates",
    "livestock_ponds",
    "mining_hammers",
    "industry_mills",
    "institutions_monuments",
    "wuestungen_sagen",
    "historical_events",
]

PLATES = [
    {
        "id": "nature_geology",
        "num": "I",
        "de": "Naturraum, Relief & Geognosie",
        "en": "Physical Landscape, Relief & Geology",
        "basemap": "atlas",
        "polygon_layer": "geology_1870",
        "corridors": ["rivers"],
        "points": ["elevation_peaks", "climate_stations"],
        "note_de": "Brückners geognostische Hauptformationen vom Elsterthal-Zechstein bis zum Frankenwälder Kulm-Thonschiefer mit gemessenen Höhenpunkten und Klimastationen.",
        "note_en": "Brückner's 1870 geognostic formations from the Elster valley Zechstein to the Franconian Forest slate belt, with measured heights and climate stations.",
    },
    {
        "id": "hydrology_ecology",
        "num": "II",
        "de": "Gewässer, Forstreviere, Flora & Fauna",
        "en": "Waters, Forest Districts, Flora & Fauna",
        "basemap": "atlas",
        "polygon_layer": "forests_1870",
        "corridors": ["rivers"],
        "points": ["flora_fauna", "livestock_ponds"],
        "note_de": "Elster-Saale-Wasserscheide, Flößereigewässer, Flussperlmuschel-Bäche, Plothener Teichplatte, 26 fürstliche Forstreviere sowie Flora und historische Wildtierbelege.",
        "note_en": "Elster–Saale watershed divide, timber-floating streams, pearl-mussel brooks, Plothen fishponds, 26 princely forest districts, and flora and historical wildlife records.",
    },
    {
        "id": "landuse_agriculture",
        "num": "III",
        "de": "Landnutzung, Bodengüte & Ackerbau",
        "en": "Land Use, Soil Quality & Agriculture",
        "basemap": "atlas",
        "polygon_layer": "landuse_soil",
        "corridors": ["rivers"],
        "points": ["crops_estates", "livestock_ponds"],
        "note_de": "Flur- und Bodengütezonen vom fruchtbaren Geraer Elsterlehm über die Schleizer Teichplatte bis zum oberländischen Gebirgsackerbau und Flachsland.",
        "note_en": "Village Flur land-use and soil-fertility zones from the fertile Gera loam across the Schleiz pond plateau to upland slate arable and flax country.",
    },
    {
        "id": "territory_administration",
        "num": "IV",
        "de": "Territorien, Exklaven & Justizämter 1870",
        "en": "Territories, Exclaves & Judicial Districts 1870",
        "basemap": "atlas",
        "polygon_layer": "territories_1870",
        "corridors": ["rivers", "transport"],
        "points": ["institutions_monuments"],
        "note_de": "Historische Territorialgliederung 1870 aus Gera-Hauptland, Exklave Lichtenberg, Pflege Reichenfels-Hohenleuben, Schleiz und Lobenstein-Ebersdorf.",
        "note_en": "1870 historical territorial division across Gera, the Lichtenberg exclave, Pflege Reichenfels–Hohenleuben, Schleiz, and Lobenstein–Ebersdorf.",
    },
    {
        "id": "demography_settlement",
        "num": "V",
        "de": "Bevölkerungswachstum 1647–1867 & Parochien",
        "en": "Demographic Growth 1647–1867 & Parishes",
        "basemap": "atlas",
        "polygon_layer": "pop_growth_1647_1867",
        "corridors": ["rivers"],
        "points": ["wuestungen_sagen"],
        "note_de": "220 Jahre Bevölkerungsentwicklung seit der Landestheilung 1647 bis zur Volkszählung 1867 auf rekonstruierten historischen Dorf-Fluren.",
        "note_en": "220 years of population change from the 1647 partition to the 1867 census mapped onto reconstructed 1870 village Fluren.",
    },
    {
        "id": "toponymy_dialect",
        "num": "VI",
        "de": "Ortsnamen-Schichten, Mundart & Hausformen",
        "en": "Toponymic Layers, Dialect & House Forms",
        "basemap": "atlas",
        "polygon_layer": "dialect_zones_1870",
        "corridors": ["isoglosses"],
        "points": ["wuestungen_sagen"],
        "note_de": "Brückners Sprach- und Hausformengrenzen zwischen Osterländisch, Vogtländisch und Fränkisch sowie slawische und deutsche Siedlungsnamen-Schichten.",
        "note_en": "Brückner's dialect and vernacular architecture zones across Osterländisch, Vogtländisch, and Franconian, paired with Slavic and German place-name layers.",
    },
    {
        "id": "mining_industry",
        "num": "VII",
        "de": "Bergbau, Eisenhämmer, Gewerbe & Verkehr 1870",
        "en": "Mining, Iron Hammers, Industry & Transport 1870",
        "basemap": "atlas",
        "polygon_layer": "justizaemter_1870",
        "corridors": ["rivers", "transport"],
        "points": ["mining_hammers", "industry_mills"],
        "note_de": "Oberländischer Eisen-, Schiefer- und Alaunbergbau, 22 Eisenhämmer, Saline Heinrichshall, Textil- und Mühlengewerbe sowie Eisenbahnen und Chausseen 1870.",
        "note_en": "Upland iron, slate, and alum mining, 22 iron hammers, Heinrichshall saltworks, textile and watermill industries, and 1870 railways and highroads.",
    },
    {
        "id": "history_chronicle",
        "num": "VIII",
        "de": "Landesgeschichte, Besiedlung & Ereignisse 999–1870",
        "en": "Territorial History, Settlement & Events 999–1870",
        "basemap": "atlas",
        "polygon_layer": "colonization_year",
        "corridors": ["rivers"],
        "points": ["historical_events", "institutions_monuments"],
        "note_de": "Ersterwähnungs-Horizonte mittelalterlicher Besiedlung, Burgen, Klöster, Kriegszüge (1429–1806), Stadtbrände und territoriale Umbrüche 999–1870.",
        "note_en": "First-mention horizons of medieval colonization alongside castles, monasteries, wars (1429–1806), town fires, and territorial milestones 999–1870.",
    },
]

KIND_EN_MAP = {
    "Stadt": "Town",
    "Residenzstadt": "Ducal Residence Town",
    "Marktflecken": "Market Town",
    "Flecken": "Market Town",
    "Dorf": "Village",
    "Pfarrdorf": "Parish Village",
    "Kirchdorf": "Church Village",
    "Amtsdorf": "District Village",
    "Kammergut": "Princely Estate",
    "Rittergut": "Manorial Estate",
    "Vorwerk": "Outlying Estate",
    "Weiler": "Hamlet",
    "Wüstung": "Deserted Village",
    "Schloss": "Castle",
    "Kloster": "Monastery",
    "Landestheil": "Territory",
}

VALID_PAGE_SLUGS: set[str] = set()


def load_json(path: Path) -> Any:
    if not path.exists():
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_valid_page_slugs() -> set[str]:
    slugs: set[str] = set()
    pages_dir = EDITION_DIR / "pages"
    if pages_dir.exists():
        for fp in pages_dir.glob("*.json"):
            try:
                d = json.load(open(fp, "r", encoding="utf-8"))
                if d.get("slug"):
                    slugs.add(str(d["slug"]))
            except Exception:
                continue
    return slugs


def normalize_page(raw: Any) -> str | None:
    if raw is None:
        return None
    if isinstance(raw, list):
        for item in raw:
            res = normalize_page(item)
            if res:
                return res
        return None
    if isinstance(raw, dict):
        return normalize_page(raw.get("page") or raw.get("slug") or raw.get("start_page"))
    s = str(raw).strip()
    if not s:
        return None
    m_url = re.search(r"/seite/([A-Za-z0-9_-]+)\.html", s)
    if m_url:
        s = m_url.group(1)
    s = re.sub(r"^(?:S\.|p\.|pp\.|Seite)\s*", "", s, flags=re.IGNORECASE).strip()
    s = re.split(r"[,;\s–—-]+", s)[0].strip()
    if re.fullmatch(r"0+\d+", s):
        s = str(int(s))
    if VALID_PAGE_SLUGS:
        if s in VALID_PAGE_SLUGS:
            return s
        if s.upper() in VALID_PAGE_SLUGS:
            return s.upper()
        if s.lower() in VALID_PAGE_SLUGS:
            return s.lower()
        return None
    return s if re.fullmatch(r"[A-Za-z0-9_-]+", s) else None


def make_edition_url(raw_page: Any) -> tuple[str | None, str | None]:
    slug = normalize_page(raw_page)
    if not slug:
        return None, None
    return slug, f"{EDITION_BASE_URL}/seite/{slug}.html"


def slugify_id(text: str) -> str:
    s = text.strip().lower()
    for k, v in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss"), ("é", "e"), ("è", "e")):
        s = s.replace(k, v)
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def trim_quote(text: Any, max_len: int = 280) -> str:
    if not text:
        return ""
    s = re.sub(r"\s+", " ", str(text)).strip()
    if len(s) <= max_len:
        return s
    cut = s[:max_len].rsplit(" ", 1)[0].rstrip(",;:")
    return cut + " …"


def load_edition_gazetteer() -> dict[str, dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    gaz_dir = EDITION_DIR / "gazetteer"
    if not gaz_dir.exists():
        return by_id
    for fp in sorted(gaz_dir.glob("G*.json")):
        data = load_json(fp)
        if not data:
            continue
        entries = data.get("entries") or data.get("places") or (data if isinstance(data, list) else [])
        for entry in entries:
            if isinstance(entry, dict) and entry.get("id"):
                by_id[str(entry["id"])] = entry
    return by_id


def build_place_lookup(places: dict[str, dict[str, Any]], extra_aliases: dict[str, Any] | None = None) -> dict[str, str]:
    lookup: dict[str, str] = {}
    # Priority order: 1) Flur-bearing living settlements, 2) other non-natural settlements, 3) natural landmarks (Berg/Fluss)
    def _priority(item: tuple[str, dict[str, Any]]) -> int:
        pid, pl = item
        if pl.get("has_flur"):
            return 0
        if not pid.startswith("nat-") and pl.get("kind") not in ("Berg", "Fluss", "Gewässer"):
            return 1
        return 2

    for pid, pl in sorted(places.items(), key=_priority):
        lookup.setdefault(pid.lower(), pid)
        lookup.setdefault(slugify_id(pid), pid)
        nm = pl.get("name")
        if nm:
            lookup.setdefault(str(nm).lower(), pid)
            lookup.setdefault(slugify_id(str(nm)), pid)
    if extra_aliases:
        for k, v in extra_aliases.items():
            cand = v[0] if isinstance(v, list) and v else v
            if isinstance(cand, str) and cand in places:
                lookup.setdefault(str(k).lower(), cand)
                lookup.setdefault(slugify_id(str(k)), cand)
    return lookup


def resolve_place_id(raw_id: Any, raw_name: Any, lookup: dict[str, str]) -> str | None:
    for cand in (raw_id, raw_name):
        if not cand:
            continue
        s = str(cand).strip()
        if s.lower() in lookup:
            return lookup[s.lower()]
        sl = slugify_id(s)
        if sl in lookup:
            return lookup[sl]
    return None


def add_quote(place: dict[str, Any], domain: str, quote_text: Any, raw_page: Any, max_quotes: int = 8) -> None:
    if not quote_text or not str(quote_text).strip():
        return
    quotes = place.setdefault("quotes", [])
    if len(quotes) >= max_quotes:
        return
    txt = trim_quote(quote_text, 260)
    slug, url = make_edition_url(raw_page)
    if not slug:
        slug, url = make_edition_url(place.get("gazetteer_page"))
    if not slug or not url:
        return
    key = (slug, txt[:70].lower())
    for existing in quotes:
        if (existing.get("page"), str(existing.get("text", ""))[:70].lower()) == key:
            return
    quotes.append({"domain": domain, "page": slug, "text": txt, "url": url})


def make_point_feature(
    *,
    layer: str,
    idx: int,
    item: dict[str, Any],
    places: dict[str, dict[str, Any]],
    lookup: dict[str, str],
    default_subtype: str = "",
) -> dict[str, Any] | None:
    pid = resolve_place_id(
        item.get("place_id") or item.get("parent_place_id") or item.get("slug"),
        item.get("place_name") or item.get("place") or item.get("locality"),
        lookup,
    )
    pl = places.get(pid) if pid else None

    lat = item.get("lat")
    lon = item.get("lon")
    if (lat is None or lon is None) and pl and pl.get("lat") is not None and pl.get("lon") is not None:
        lat, lon = pl["lat"], pl["lon"]
    if lat is None or lon is None:
        return None
    try:
        lat_f = round(float(lat), 5)
        lon_f = round(float(lon), 5)
    except Exception:
        return None
    if math.isnan(lat_f) or math.isnan(lon_f):
        return None
    if not (ATLAS_BBOX[0] <= lat_f <= ATLAS_BBOX[2] and ATLAS_BBOX[1] <= lon_f <= ATLAS_BBOX[3]):
        return None

    name_de = (
        item.get("name_de")
        or item.get("title_de")
        or item.get("label_de")
        or item.get("name")
        or item.get("station")
        or item.get("species")
        or (pl.get("name") if pl else None)
        or f"{layer}-{idx}"
    )
    name_en = (
        item.get("name_en")
        or item.get("title_en")
        or item.get("label_en")
        or name_de
    )
    subtype = str(item.get("subtype") or item.get("subcategory") or item.get("category") or item.get("kind") or item.get("type") or default_subtype or layer)
    subtype_de = str(item.get("subtype_de") or item.get("category_de") or item.get("group_de") or item.get("type_de") or subtype)
    subtype_en = str(item.get("subtype_en") or item.get("category_en") or item.get("group_en") or item.get("type_en") or subtype_de)

    status_raw = str(item.get("status_1870") or item.get("status") or item.get("state") or "active_1870").lower()
    if any(w in status_raw for w in ("extinct", "extirp", "ausgerottet", "erloschen")):
        status = "extinct"
    elif any(w in status_raw for w in ("abandon", "declin", "wuest", "wüst", "eingegangen", "ehemal", "ruin")):
        status = "abandoned_historic"
    elif layer == "historical_events" or "event" in status_raw:
        status = "historic_event"
    else:
        status = "active_1870"

    year = item.get("year") or item.get("year_ref") or item.get("year_from") or item.get("start_year") or item.get("first_mention_year")
    if year is not None:
        m_yr = re.search(r"\d{3,4}", str(year))
        year = int(m_yr.group(0)) if m_yr else None
    year_end = item.get("year_end") or item.get("end_year") or item.get("year_to")
    if year_end is not None:
        m_ye = re.search(r"\d{3,4}", str(year_end))
        year_end = int(m_ye.group(0)) if m_ye else None

    raw_page = item.get("page") or item.get("primary_page") or item.get("pages") or item.get("edition_url") or (pl.get("gazetteer_page") if pl else None)
    slug, url = make_edition_url(raw_page)
    if not slug:
        fallback_pages = {
            "elevation_peaks": "11",
            "climate_stations": "53",
            "flora_fauna": "70",
            "crops_estates": "213",
            "livestock_ponds": "224",
            "mining_hammers": "242",
            "industry_mills": "252",
            "institutions_monuments": "289",
            "wuestungen_sagen": "407",
            "historical_events": "311",
        }
        slug, url = make_edition_url(fallback_pages.get(layer, "1"))

    value = item.get("value")
    unit = item.get("unit") or ""
    metric_value = item.get("metric_value")
    metric_unit = item.get("metric_unit") or ""

    if value is None and item.get("height_fuss") is not None:
        value = round(float(item["height_fuss"]), 1)
        unit = "preuß. Fuß"
        metric_value = round(float(item.get("height_m") or value * FUSS_TO_M), 1)
        metric_unit = "m"
    elif value is None and item.get("elevation_fuss") is not None:
        value = round(float(item["elevation_fuss"]), 1)
        unit = "preuß. Fuß"
        metric_value = round(float(item.get("elevation_m") or value * FUSS_TO_M), 1)
        metric_unit = "m"
    elif value is None and item.get("total_morgen") is not None:
        value = round(float(item["total_morgen"]), 1)
        unit = "Morgen"
        metric_value = round(float(item.get("total_ha") or value * MORGEN_TO_HA), 1)
        metric_unit = "ha"
    elif value is None and item.get("annual_mean_r") is not None:
        value = round(float(item["annual_mean_r"]), 2)
        unit = "°R"
        metric_value = round(float(item.get("annual_mean_c") or value * 1.25), 2)
        metric_unit = "°C"

    landestheil = item.get("landestheil") or (pl.get("landestheil") if pl else "") or ""
    if landestheil == "Unterland":
        landestheil = "Gera"

    summary_de = trim_quote(
        item.get("summary_de")
        or item.get("detail_de")
        or item.get("description_de")
        or item.get("note_de")
        or item.get("notes")
        or "",
        240,
    )
    summary_en = trim_quote(
        item.get("summary_en")
        or item.get("detail_en")
        or item.get("description_en")
        or item.get("note_en")
        or summary_de,
        240,
    )
    quote = trim_quote(item.get("quote") or item.get("verbatim") or "", 240)
    precision = item.get("coord_precision") or item.get("precision") or ("exact_settlement" if pl else "exact_landmark")

    fid = str(item.get("id") or f"{layer}_{idx:04d}")
    return {
        "id": fid,
        "layer": layer,
        "name_de": str(name_de),
        "name_en": str(name_en),
        "subtype": subtype,
        "subtype_de": subtype_de,
        "subtype_en": subtype_en,
        "lat": lat_f,
        "lon": lon_f,
        "place_id": pid,
        "place_name": pl["name"] if pl else str(item.get("place_name") or item.get("locality") or ""),
        "landestheil": landestheil,
        "status": status,
        "year": year,
        "year_end": year_end,
        "value": value,
        "unit": unit,
        "metric_value": metric_value,
        "metric_unit": metric_unit,
        "summary_de": summary_de,
        "summary_en": summary_en,
        "quote": quote,
        "page": slug,
        "edition_url": url,
        "coord_precision": precision,
    }


def _enrich_aggregated_polygons(
    fc: dict[str, Any],
    key_field: str,
    places: dict[str, dict[str, Any]],
    fluren_fc: dict[str, Any],
    mode: str,
) -> dict[str, Any]:
    flur_props = [f.get("properties") or {} for f in fluren_fc.get("features", [])]
    flur_by_pid = {fp["place_id"]: fp for fp in flur_props if fp.get("place_id")}
    enriched_feats = []

    for feat in fc.get("features", []):
        props = dict(feat.get("properties") or {})
        geom = shape(feat["geometry"])
        area_km2 = round(float(props.get("area_km2") or polygon_area_km2(geom)), 2)
        if area_km2 <= 0:
            area_km2 = round(polygon_area_km2(geom), 2)
        props["area_km2"] = area_km2

        members: list[dict[str, Any]] = []
        if isinstance(props.get("place_ids"), list) and props["place_ids"]:
            members = [flur_by_pid[p] for p in props["place_ids"] if p in flur_by_pid]

        if not members and mode in ("territories", "justizaemter", "parochien"):
            val = props.get(key_field) or props.get("name_de") or props.get("name")
            if mode == "territories" and props.get("exclave_group"):
                members = [fp for fp in flur_props if fp.get("exclave_group") == props.get("exclave_group")]
            if not members and val:
                members = [
                    fp
                    for fp in flur_props
                    if fp.get(key_field) == val
                    or fp.get(f"{key_field}_1870") == val
                    or fp.get(key_field.replace("_1870", "")) == val
                ]
        if not members:
            pgeom = prep(geom)
            for pid, fp in flur_by_pid.items():
                pl = places.get(pid)
                if pl and pl.get("lat") is not None and pl.get("lon") is not None:
                    if pgeom.contains(Point(float(pl["lon"]), float(pl["lat"]))):
                        members.append(fp)

        if members:
            elevs = [float(m["elevation_m"]) for m in members if m.get("elevation_m") is not None]
            pop67 = sum(int(m["inhabitants_1867"]) for m in members if m.get("inhabitants_1867"))
            pop47 = sum(int(m["pop_1647"]) for m in members if m.get("pop_1647"))
            houses = sum(int(m["houses_1867"]) for m in members if m.get("houses_1867"))
            mills = sum(int(m["mills_count"]) for m in members if m.get("mills_count"))
            mining_n = sum(1 for m in members if m.get("has_mining"))
            industry_n = sum(1 for m in members if m.get("has_industry"))
            churches_n = sum(1 for m in members if m.get("has_church"))
            schools_n = sum(1 for m in members if m.get("has_school"))
            mentions = [int(m["first_mention_year"]) for m in members if m.get("first_mention_year")]
            geols = Counter(m["geology_unit"] for m in members if m.get("geology_unit"))
            dials = Counter(m["dialect_zone"] for m in members if m.get("dialect_zone"))
            lus = Counter(m["landuse_class"] for m in members if m.get("landuse_class"))
            topos = Counter(m["toponym_layer"] for m in members if m.get("toponym_layer"))

            props["villages_count"] = len(members)
            props["inhabitants_1867"] = pop67
            props["pop_1647"] = pop47 or None
            props["houses_1867"] = houses
            props["pop_density_km2"] = round(pop67 / area_km2, 1) if area_km2 > 0 and pop67 > 0 else None
            props["mean_elev_m"] = round(sum(elevs) / len(elevs), 1) if elevs else None
            props["min_elev_m"] = round(min(elevs), 1) if elevs else None
            props["max_elev_m"] = round(max(elevs), 1) if elevs else None
            props["mills_count"] = mills
            props["mining_places"] = mining_n
            props["industry_places"] = industry_n
            props["churches_count"] = churches_n
            props["schools_count"] = schools_n
            props["earliest_mention_year"] = min(mentions) if mentions else None
            props["dominant_geology"] = geols.most_common(1)[0][0] if geols else props.get("dominant_geology", "")
            props["dominant_dialect"] = dials.most_common(1)[0][0] if dials else props.get("dominant_dialect", "")
            props["dominant_landuse"] = lus.most_common(1)[0][0] if lus else props.get("dominant_landuse", "")
            props["slavic_count"] = int(topos["slavic"])
            props["german_clearing_count"] = int(topos["german_clearing"])
            props["member_place_ids"] = [m["place_id"] for m in members if m.get("place_id")]

        # Ensure dominant_species alias for symbology.js forestCategory
        if mode == "forests" and not props.get("dominant_species"):
            props["dominant_species"] = props.get("dominant_species_de") or ""
        if props.get("quote"):
            props["quote"] = trim_quote(props["quote"], 320)

        raw_page = props.get("primary_page") or props.get("quote_page") or props.get("source_page") or props.get("page") or props.get("pages") or props.get("edition_url")
        if not raw_page:
            defaults = {"territories": "407", "justizaemter": "273", "parochien": "289", "geology": "24", "forests": "236", "dialect": "138"}
            raw_page = defaults.get(mode, "1")
        slug, url = make_edition_url(raw_page)
        if slug and url:
            props["page"] = slug
            props["edition_url"] = url

        enriched_feats.append({"type": "Feature", "properties": props, "geometry": feat["geometry"]})
    return {"type": "FeatureCollection", "features": enriched_feats}


def compile_atlas(preview_mode: bool = False) -> dict[str, Any]:
    global VALID_PAGE_SLUGS
    VALID_PAGE_SLUGS = load_valid_page_slugs()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SITE_DATA_DIR.mkdir(parents=True, exist_ok=True)
    SITE_GEOJSON_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Load geo/ foundation
    raw_places_geo = load_json(GEO_DIR / "places_1870.json")
    raw_fluren = load_json(GEO_DIR / "fluren_1870.geojson")
    raw_territories = load_json(GEO_DIR / "territories_1870.geojson")
    raw_justizaemter = load_json(GEO_DIR / "justizaemter_1870.geojson")
    raw_parochien = load_json(GEO_DIR / "parochien_1870.geojson")
    raw_relief = load_json(GEO_DIR / "relief_contours.geojson")
    raw_rivers = load_json(GEO_DIR / "rivers.geojson")
    raw_ponds = load_json(GEO_DIR / "ponds.geojson")
    raw_watershed = load_json(GEO_DIR / "watershed_divide.geojson")
    raw_neighbours = load_json(GEO_DIR / "neighbours.json") or {}
    raw_transect = load_json(GEO_DIR / "transect_base.json")

    if not raw_fluren or not raw_places_geo:
        raise FileNotFoundError("geo/places_1870.json and geo/fluren_1870.geojson are required.")

    # 2. Load specialist domain datasets
    nature_geology = None if preview_mode else load_json(NATURE_DIR / "geology_1870.geojson")
    nature_forests = None if preview_mode else load_json(NATURE_DIR / "forests_1870.geojson")
    nature_landuse = None if preview_mode else load_json(NATURE_DIR / "landuse_agriculture_by_place.json")
    nature_ecology = None if preview_mode else load_json(NATURE_DIR / "nature_ecology_features.json")

    society_demo = None if preview_mode else load_json(SOCIETY_DIR / "demography_settlement_by_place.json")
    society_wuestungen = None if preview_mode else load_json(SOCIETY_DIR / "wuestungen.json")
    society_dialects = None if preview_mode else load_json(SOCIETY_DIR / "culture_dialect_zones.geojson")
    society_isoglosses = None if preview_mode else load_json(SOCIETY_DIR / "dialect_isoglosses.geojson")
    society_culture = None if preview_mode else load_json(SOCIETY_DIR / "culture_features.json")
    society_economy = None if preview_mode else load_json(SOCIETY_DIR / "economy_mining_transport.json")
    society_transport = None if preview_mode else load_json(SOCIETY_DIR / "transport_1870.geojson")
    society_events = None if preview_mode else load_json(SOCIETY_DIR / "history_timeline_events.json")

    edition_gaz = load_edition_gazetteer()

    # 3. Build canonical `places` dictionary from geo/places_1870.json
    places: dict[str, dict[str, Any]] = {}
    geo_places_list = raw_places_geo.get("places", []) if isinstance(raw_places_geo, dict) else raw_places_geo
    extra_aliases = raw_places_geo.get("alias_index", {}) if isinstance(raw_places_geo, dict) else {}

    for rec in geo_places_list:
        if not isinstance(rec, dict):
            continue
        if rec.get("is_district_overview") or rec.get("lat") is None or rec.get("lon") is None:
            continue
        if rec.get("in_principality") is False:
            continue
        pid = str(rec.get("id") or "")
        if not pid:
            continue
        gaz = edition_gaz.get(pid) or {}
        name = str(rec.get("name") or gaz.get("name") or pid)
        kind = str(rec.get("kind") or gaz.get("type") or "Dorf")
        is_wuestung = bool(rec.get("wuestung") or kind == "Wüstung")

        elev_m = rec.get("elevation_m")
        elev_fuss = rec.get("elevation_fuss")
        if elev_fuss is None and isinstance(gaz.get("elevation"), dict) and gaz["elevation"].get("value") is not None:
            try:
                elev_fuss = round(float(gaz["elevation"]["value"]), 1)
            except Exception:
                pass
        if elev_m is None and elev_fuss is not None:
            elev_m = round(float(elev_fuss) * FUSS_TO_M, 1)
        elif elev_m is not None:
            elev_m = round(float(elev_m), 1)
            if elev_fuss is None:
                elev_fuss = round(elev_m / FUSS_TO_M, 1)

        gaz_page = rec.get("gazetteer_page") or (gaz.get("start", {}).get("page") if isinstance(gaz.get("start"), dict) else None)
        slug_pg, ed_url = make_edition_url(gaz_page)
        if not slug_pg:
            lt_tmp = str(rec.get("landestheil") or "Gera")
            slug_pg, ed_url = make_edition_url("570" if "Schleiz" in lt_tmp else "706" if "Lobenstein" in lt_tmp else "407")

        pop67 = rec.get("inhabitants_1867") or gaz.get("inhabitants")
        houses67 = rec.get("houses_1867") or gaz.get("houses")

        places[pid] = {
            "id": pid,
            "name": name,
            "lat": round(float(rec["lat"]), 5),
            "lon": round(float(rec["lon"]), 5),
            "coord_source": rec.get("coord_source") or "verified_gazetteer",
            "coord_precision": rec.get("coord_precision") or "exact_settlement",
            "landestheil": str(rec.get("landestheil") or ""),
            "exclave_group": str(rec.get("exclave_group") or ""),
            "justizamt": str(rec.get("justizamt_1870") or ""),
            "parochie": str(rec.get("parochie_1870") or ""),
            "ephorie": str(rec.get("ephorie_1870") or ""),
            "has_flur": bool(rec.get("has_flur")),
            "kind": kind,
            "kind_en": str(rec.get("kind_en") or KIND_EN_MAP.get(kind, kind)),
            "wuestung": is_wuestung,
            "is_territory_summary": False,
            "elevation_fuss": elev_fuss,
            "elevation_m": elev_m,
            "first_mention_year": int(rec["first_mention_year"]) if rec.get("first_mention_year") else None,
            "toponym_layer": "other",
            "toponym_note": "",
            "settlement_form": str(gaz.get("type_verbatim") or kind),
            "dialect_zone": "",
            "dialect_id": "",
            "geology_unit": "",
            "geology_id": "",
            "pop_series": {"1647": None, "1794": None, "1833": None, "1867": int(pop67) if pop67 else None},
            "pop_growth_pct": None,
            "houses_1867": int(houses67) if houses67 else None,
            "families_1867": None,
            "landuse": {
                "flur_morgen": None,
                "flur_ha": None,
                "dominant_use": "",
                "landuse_class": "",
                "soil_quality": "",
                "forest_share_pct": None,
                "arable_crops": [],
                "livestock": {},
            },
            "economy": {
                "mining": [],
                "industry": [],
                "mills": 0,
                "estates": [],
            },
            "society": {
                "church": kind in ("Stadt", "Residenzstadt", "Pfarrdorf", "Kirchdorf", "Marktflecken"),
                "school": kind in ("Stadt", "Residenzstadt", "Pfarrdorf", "Marktflecken"),
                "customs_sagen": [],
                "health": [],
            },
            "nature": {
                "waters": [],
                "flora": [],
                "fauna": [],
                "climate": [],
            },
            "events": [],
            "quotes": [],
            "summary_de": trim_quote(gaz.get("summary_de") or "", 240),
            "summary_en": trim_quote(gaz.get("summary_en") or "", 240),
            "gazetteer_page": slug_pg,
            "edition_url": ed_url,
            "geonames": rec.get("geonames"),
            "wikidata": rec.get("wikidata"),
        }

    lookup = build_place_lookup(places, extra_aliases)

    # 4. Validate core geometry layers
    validation_layers: list[dict[str, Any]] = []
    fluren_fc, rep = validate_geojson_fc(raw_fluren, "fluren_1870", bbox=REUSS_BBOX)
    validation_layers.append(rep)
    territories_fc, rep = validate_geojson_fc(raw_territories, "territories_1870", bbox=REUSS_BBOX)
    validation_layers.append(rep)
    justizaemter_fc, rep = validate_geojson_fc(raw_justizaemter, "justizaemter_1870", bbox=REUSS_BBOX)
    validation_layers.append(rep)
    parochien_fc, rep = validate_geojson_fc(raw_parochien, "parochien_1870", bbox=REUSS_BBOX)
    validation_layers.append(rep)

    geology_fc, rep = validate_geojson_fc(nature_geology, "geology_1870", bbox=ATLAS_BBOX)
    validation_layers.append(rep)
    forests_fc, rep = validate_geojson_fc(nature_forests, "forests_1870", bbox=ATLAS_BBOX)
    validation_layers.append(rep)
    dialects_fc, rep = validate_geojson_fc(society_dialects, "dialect_zones_1870", bbox=ATLAS_BBOX)
    validation_layers.append(rep)

    relief_fc, rep = validate_geojson_fc(raw_relief, "relief_contours", bbox=ATLAS_BBOX, decimals=4)
    validation_layers.append(rep)
    rivers_fc, rep = validate_geojson_fc(raw_rivers, "rivers", bbox=ATLAS_BBOX, decimals=5)
    validation_layers.append(rep)
    ponds_fc, rep = validate_geojson_fc(raw_ponds, "ponds", bbox=ATLAS_BBOX, decimals=5)
    validation_layers.append(rep)
    watershed_fc, rep = validate_geojson_fc(raw_watershed, "watershed_divide", bbox=ATLAS_BBOX, decimals=5)
    validation_layers.append(rep)
    transport_fc, rep = validate_geojson_fc(society_transport, "transport_1870", bbox=ATLAS_BBOX, decimals=5)
    validation_layers.append(rep)
    isoglosses_fc, rep = validate_geojson_fc(society_isoglosses, "dialect_isoglosses", bbox=ATLAS_BBOX, decimals=5)
    validation_layers.append(rep)

    # Sync fluren baseline attributes onto places
    for feat in fluren_fc["features"]:
        props = feat["properties"]
        pid = resolve_place_id(props.get("place_id"), props.get("name"), lookup)
        if pid and pid in places:
            props["place_id"] = pid
            pl = places[pid]
            if pl["elevation_m"] is None and props.get("elevation_m") is not None:
                pl["elevation_m"] = round(float(props["elevation_m"]), 1)
                pl["elevation_fuss"] = round(pl["elevation_m"] / FUSS_TO_M, 1)
            if not pl["justizamt"] and props.get("justizamt_1870"):
                pl["justizamt"] = str(props["justizamt_1870"])
            if not pl["parochie"] and props.get("parochie_1870"):
                pl["parochie"] = str(props["parochie_1870"])
            if not pl["exclave_group"] and props.get("exclave_group"):
                pl["exclave_group"] = str(props["exclave_group"])

    point_layers: dict[str, list[dict[str, Any]]] = {name: [] for name in POINT_LAYER_NAMES}
    regional_records: list[dict[str, Any]] = []

    def _add_regional(domain: str, title_de: str, title_en: str, scope: str, summary_de: str, quote: str, page: Any) -> None:
        slug, url = make_edition_url(page)
        if not slug:
            slug, url = make_edition_url("1")
        regional_records.append(
            {
                "domain": domain,
                "topic": title_de,
                "title_de": title_de,
                "title_en": title_en,
                "scope": scope,
                "summary": trim_quote(summary_de, 260),
                "summary_de": trim_quote(summary_de, 260),
                "summary_en": trim_quote(summary_de, 260),
                "quote": trim_quote(quote, 260),
                "page": slug,
                "edition_url": url,
            }
        )

    # 5. Fuse Nature & Land Use (from @nature-landuse)
    if nature_landuse and isinstance(nature_landuse, dict):
        lu_places = nature_landuse.get("places") or {}
        for raw_pid, rec in lu_places.items():
            pid = resolve_place_id(raw_pid, rec.get("name"), lookup)
            if not pid or pid not in places:
                continue
            pl = places[pid]
            lu = pl["landuse"]
            if rec.get("elevation_m") is not None and pl["elevation_m"] is None:
                pl["elevation_m"] = round(float(rec["elevation_m"]), 1)
            if rec.get("elevation_fuss") is not None and pl["elevation_fuss"] is None:
                pl["elevation_fuss"] = round(float(rec["elevation_fuss"]), 1)
            if rec.get("flur_morgen") is not None:
                lu["flur_morgen"] = round(float(rec["flur_morgen"]), 1)
                lu["flur_ha"] = round(float(rec.get("flur_ha") or lu["flur_morgen"] * MORGEN_TO_HA), 1)
            if rec.get("landuse_class"):
                lu["landuse_class"] = str(rec["landuse_class"])
            if rec.get("landuse_class_de"):
                lu["dominant_use"] = str(rec["landuse_class_de"])
            if rec.get("soil_quality_de"):
                lu["soil_quality"] = str(rec["soil_quality_de"])
            if rec.get("crops_mentioned"):
                lu["arable_crops"] = [str(c) for c in rec["crops_mentioned"] if c]
            if rec.get("ponds_count") is not None:
                lu["ponds_count"] = int(rec["ponds_count"])

            lstock = rec.get("livestock_1867") or {}
            if isinstance(lstock, dict) and lstock:
                clean_ls = {}
                for k in ("horses", "cattle", "sheep", "pigs", "goats", "beehives"):
                    if lstock.get(k) is not None:
                        clean_ls[k] = int(lstock[k])
                tot = lstock.get("total_quadrupeds")
                if tot is None:
                    tot = sum(clean_ls.get(k, 0) for k in ("horses", "cattle", "sheep", "pigs", "goats"))
                if tot:
                    clean_ls["total"] = int(tot)
                lu["livestock"] = clean_ls

            if rec.get("mills_count") is not None:
                pl["economy"]["mills"] = max(int(pl["economy"]["mills"]), int(rec["mills_count"]))

            for est in rec.get("estates") or []:
                if isinstance(est, dict) and est.get("name"):
                    lbl = f"{est['name']} ({est.get('type_de', 'Gut')})"
                    if lbl not in pl["economy"]["estates"]:
                        pl["economy"]["estates"].append(lbl)

            if rec.get("quote") or rec.get("soil_quote"):
                add_quote(pl, "landuse", rec.get("quote") or rec.get("soil_quote"), rec.get("primary_page") or rec.get("pages"))

            # Emit livestock/ponds point for significant pond clusters or large livestock centres
            pc = rec.get("ponds_count") or 0
            tot_q = (lu["livestock"] or {}).get("total") or 0
            if pc >= 12:
                pf = make_point_feature(
                    layer="livestock_ponds",
                    idx=len(point_layers["livestock_ponds"]),
                    item={
                        "id": f"ponds_{pid}",
                        "place_id": pid,
                        "name_de": f"Teichflur {pl['name']} ({pc} Teiche)",
                        "name_en": f"{pl['name']} Fishponds ({pc} ponds)",
                        "subtype": "fishponds",
                        "subtype_de": "Teichwirtschaft",
                        "subtype_en": "Fishpond Farming",
                        "value": pc,
                        "unit": "Teiche",
                        "summary_de": f"{pc} Teiche in der Flur {pl['name']}" + (f"; Viehbestand 1867: {tot_q} Stück" if tot_q else ""),
                        "summary_en": f"{pc} ponds in {pl['name']} Flur" + (f"; 1867 livestock: {tot_q} head" if tot_q else ""),
                        "quote": rec.get("quote") or "",
                        "page": rec.get("primary_page") or pl["gazetteer_page"],
                    },
                    places=places,
                    lookup=lookup,
                )
                if pf:
                    point_layers["livestock_ponds"].append(pf)
            elif tot_q >= 500:
                pf = make_point_feature(
                    layer="livestock_ponds",
                    idx=len(point_layers["livestock_ponds"]),
                    item={
                        "id": f"livestock_{pid}",
                        "place_id": pid,
                        "name_de": f"Viehbestand {pl['name']} ({tot_q} Stück, 1867)",
                        "name_en": f"{pl['name']} Livestock ({tot_q} head, 1867)",
                        "subtype": "livestock_census",
                        "subtype_de": "Viehzählung 1867",
                        "subtype_en": "1867 Livestock Census",
                        "value": tot_q,
                        "unit": "Stück",
                        "summary_de": f"Rinder: {lstock.get('cattle', 0)}, Schafe: {lstock.get('sheep', 0)}, Schweine: {lstock.get('pigs', 0)}, Pferde: {lstock.get('horses', 0)}",
                        "summary_en": f"Cattle: {lstock.get('cattle', 0)}, sheep: {lstock.get('sheep', 0)}, pigs: {lstock.get('pigs', 0)}, horses: {lstock.get('horses', 0)}",
                        "page": lstock.get("page") or rec.get("primary_page") or pl["gazetteer_page"],
                    },
                    places=places,
                    lookup=lookup,
                )
                if pf:
                    point_layers["livestock_ponds"].append(pf)

        # Kammer- & Rittergüter (1854 table) -> crops_estates
        for est in nature_landuse.get("kammer_rittergueter_1854") or []:
            if not isinstance(est, dict):
                continue
            morg = est.get("total_morgen")
            ha = est.get("total_ha")
            pf = make_point_feature(
                layer="crops_estates",
                idx=len(point_layers["crops_estates"]),
                item={
                    "id": f"gut_{len(point_layers['crops_estates']):03d}_{est.get('place_id') or 'x'}",
                    "place_id": est.get("place_id"),
                    "place_name": est.get("name"),
                    "landestheil": est.get("landestheil"),
                    "name_de": f"{est.get('type_de', 'Gut')} {est.get('name')}",
                    "name_en": f"{est.get('type_en', 'Estate')} {est.get('name')}",
                    "subtype": "kammergut" if "Kammer" in str(est.get("type_de")) else "rittergut",
                    "subtype_de": est.get("type_de", "Gut"),
                    "subtype_en": est.get("type_en", "Estate"),
                    "total_morgen": morg,
                    "total_ha": ha,
                    "summary_de": f"{est.get('type_de', 'Gut')}: {morg} Morgen ({ha} ha)" + (f", Feld {est.get('feld_morgen')} M., Wiese {est.get('wiese_morgen')} M." if est.get("feld_morgen") else ""),
                    "summary_en": f"{est.get('type_en', 'Estate')}: {morg} Morgen ({ha} ha)",
                    "quote": est.get("acquired_note") or "",
                    "page": est.get("page") or "218",
                },
                places=places,
                lookup=lookup,
            )
            if pf:
                point_layers["crops_estates"].append(pf)

        # Cattle markets & agricultural specialties -> livestock_ponds / crops_estates
        for spec in nature_landuse.get("cattle_markets_and_specialties") or []:
            if not isinstance(spec, dict):
                continue
            pids = spec.get("place_ids") or ([spec["place_id"]] if spec.get("place_id") else [])
            target_l = "crops_estates" if any(w in str(spec.get("id", "")).lower() for w in ("wein", "obst", "flachs", "hopfen", "crop")) else "livestock_ponds"
            for spid in pids:
                pf = make_point_feature(
                    layer=target_l,
                    idx=len(point_layers[target_l]),
                    item={
                        "id": f"spec_{spec.get('id')}_{spid}",
                        "place_id": spid,
                        "name_de": spec.get("title_de") or spec.get("name_de"),
                        "name_en": spec.get("title_en") or spec.get("name_en"),
                        "subtype": "cattle_market" if target_l == "livestock_ponds" else "special_crop",
                        "subtype_de": "Viehmarkt / Spezialität" if target_l == "livestock_ponds" else "Sonderkultur",
                        "subtype_en": "Cattle Market / Speciality" if target_l == "livestock_ponds" else "Specialised Crop",
                        "summary_de": spec.get("summary_de") or spec.get("quote") or "",
                        "summary_en": spec.get("summary_en") or spec.get("title_en") or "",
                        "quote": spec.get("quote") or "",
                        "page": spec.get("page") or "232",
                    },
                    places=places,
                    lookup=lookup,
                )
                if pf:
                    point_layers[target_l].append(pf)
            if not pids:
                _add_regional("landuse", str(spec.get("title_de") or "Landwirtschaft"), str(spec.get("title_en") or "Agriculture"), "Fürstenthum Reuß j. L.", str(spec.get("quote") or ""), str(spec.get("quote") or ""), spec.get("page") or "213")

        # Landestheil summary -> regional records
        lt_sum = nature_landuse.get("landestheil_summary") or {}
        if isinstance(lt_sum, dict):
            for k, v in lt_sum.items():
                if isinstance(v, dict):
                    q = v.get("quote") or v.get("note_de") or v.get("summary_de") or ""
                    pg = v.get("page") or v.get("pages") or "213"
                    if q:
                        _add_regional("landuse", f"Landwirtschaft: {k}", f"Agriculture: {k}", str(v.get("scope") or "Gesamtgebiet"), str(q), str(q), pg)

    if nature_ecology and isinstance(nature_ecology, dict):
        # Elevation peaks & landmarks (257 geolocated!)
        eb = nature_ecology.get("elevation_benchmarks") or {}
        for item in eb.get("peaks_and_landmarks") or []:
            pf = make_point_feature(
                layer="elevation_peaks",
                idx=len(point_layers["elevation_peaks"]),
                item={
                    **item,
                    "id": f"peak_{item.get('nr') or len(point_layers['elevation_peaks'])}",
                    "name_de": item.get("short_name") or item.get("name"),
                    "name_en": item.get("short_name") or item.get("name"),
                    "subtype": item.get("category") or "elevation_benchmark",
                    "summary_de": f"{item.get('height_fuss')} preuß. Fuß ({item.get('height_m')} m ü. NN), {item.get('category', '')}",
                    "summary_en": f"{item.get('height_fuss')} Prussian ft ({item.get('height_m')} m a.s.l.)",
                },
                places=places,
                lookup=lookup,
            )
            if pf:
                point_layers["elevation_peaks"].append(pf)

        # Climate stations (all 9 stations, resolving foreign border reference station Ziegenrück via verified geo/places_1870.json)
        foreign_by_name = {
            slugify_id(str(fb.get("name") or "")): fb
            for fb in (raw_places_geo.get("foreign_border_places") or [])
            if isinstance(fb, dict) and fb.get("lat") is not None and fb.get("lon") is not None
        }
        cp = nature_ecology.get("climate_and_phenology") or {}
        for st in cp.get("stations") or []:
            st_copy = dict(st)
            if st_copy.get("lat") is None or st_copy.get("lon") is None:
                fb = foreign_by_name.get(slugify_id(str(st_copy.get("station") or "")))
                if fb:
                    st_copy["lat"] = fb["lat"]
                    st_copy["lon"] = fb["lon"]
                    st_copy["coord_precision"] = "exact_landmark"
                    st_copy["landestheil"] = f"{fb.get('state_1870', 'Ausland')} (Vergleichsstation)"
            parts_de = []
            if st_copy.get("annual_mean_c") is not None:
                parts_de.append(f"Jahresmittel {st_copy.get('annual_mean_r')} °R ({st_copy.get('annual_mean_c')} °C)")
            if st_copy.get("summer_mean_c") is not None and st_copy.get("winter_mean_c") is not None:
                parts_de.append(f"Sommer {st_copy.get('summer_mean_c')} °C, Winter {st_copy.get('winter_mean_c')} °C")
            if st_copy.get("period"):
                parts_de.append(f"Reihe {st_copy['period']}")
            if st_copy.get("observer"):
                parts_de.append(f"Beob.: {st_copy['observer']}")
            pf = make_point_feature(
                layer="climate_stations",
                idx=len(point_layers["climate_stations"]),
                item={
                    **st_copy,
                    "id": f"clim_{slugify_id(str(st_copy.get('station') or len(point_layers['climate_stations'])))}",
                    "name_de": f"Klimastation {st_copy.get('station')}",
                    "name_en": f"Climate Station {st_copy.get('station')}",
                    "subtype": "climate_station",
                    "subtype_de": "Meteorologische Station",
                    "subtype_en": "Meteorological Station",
                    "summary_de": "; ".join(parts_de),
                    "summary_en": "; ".join(parts_de),
                    "page": st_copy.get("page") or "56",
                },
                places=places,
                lookup=lookup,
            )
            if pf:
                point_layers["climate_stations"].append(pf)
                if pf["place_id"] and pf["place_id"] in places:
                    places[pf["place_id"]]["nature"]["climate"].append(pf["summary_de"])
                    add_quote(places[pf["place_id"]], "climate", st.get("quote"), pf["page"])

        for lag in cp.get("harvest_and_thermal_lags") or []:
            if isinstance(lag, dict):
                _add_regional("climate", str(lag.get("title_de") or "Phänologie & Erntezeiten"), str(lag.get("title_en") or "Phenology & Harvest Lags"), "Unterland vs. Oberland", str(lag.get("summary_de") or lag.get("quote") or ""), str(lag.get("quote") or ""), lag.get("page") or "65")

        # Flora, veteran trees, wildlife extirpations & mineral springs
        ff = nature_ecology.get("flora_and_fauna") or {}
        for item in ff.get("rare_flora_localities") or []:
            pf = make_point_feature(
                layer="flora_fauna",
                idx=len(point_layers["flora_fauna"]),
                item={
                    **item,
                    "id": f"flora_{len(point_layers['flora_fauna']):04d}",
                    "name_de": f"{item.get('species')} ({item.get('locality') or item.get('place_id') or ''})".strip(),
                    "name_en": f"{item.get('species')} ({item.get('locality') or item.get('place_id') or ''})".strip(),
                    "subtype": "flora",
                    "subtype_de": item.get("group_de") or "Seltene Flora",
                    "subtype_en": item.get("group_en") or "Rare Flora",
                    "summary_de": f"{item.get('species')} — {item.get('locality_printed') or item.get('locality') or ''} ({item.get('region_list', '')})",
                    "summary_en": f"{item.get('species')} at {item.get('locality') or ''}",
                },
                places=places,
                lookup=lookup,
            )
            if pf:
                point_layers["flora_fauna"].append(pf)
                if pf["place_id"] and pf["place_id"] in places and len(places[pf["place_id"]]["nature"]["flora"]) < 10:
                    sp = str(item.get("species") or pf["name_de"])
                    if sp not in places[pf["place_id"]]["nature"]["flora"]:
                        places[pf["place_id"]]["nature"]["flora"].append(sp)

        for item in ff.get("veteran_trees") or []:
            pf = make_point_feature(
                layer="flora_fauna",
                idx=len(point_layers["flora_fauna"]),
                item={**item, "id": f"tree_{len(point_layers['flora_fauna']):04d}", "subtype": "veteran_tree", "subtype_de": "Naturdenkmal / Altbaum", "subtype_en": "Veteran Tree"},
                places=places,
                lookup=lookup,
            )
            if pf:
                point_layers["flora_fauna"].append(pf)

        for item in ff.get("historical_wildlife_extirpations_and_changes") or []:
            pf = make_point_feature(
                layer="flora_fauna",
                idx=len(point_layers["flora_fauna"]),
                item={
                    **item,
                    "id": f"fauna_{len(point_layers['flora_fauna']):04d}",
                    "subtype": "wildlife_extirpation",
                    "subtype_de": f"Fauna ({item.get('taxon_de', 'Wildtier')})",
                    "subtype_en": f"Historical Fauna ({item.get('taxon_de', 'Wildlife')})",
                    "summary_de": item.get("quote") or item.get("label_de") or "",
                    "summary_en": item.get("label_en") or item.get("label_de") or "",
                },
                places=places,
                lookup=lookup,
            )
            if pf:
                point_layers["flora_fauna"].append(pf)
                if pf["place_id"] and pf["place_id"] in places:
                    places[pf["place_id"]]["nature"]["fauna"].append(pf["name_de"])
                    add_quote(places[pf["place_id"]], "nature", pf["quote"], pf["page"])
            else:
                _add_regional("fauna", str(item.get("label_de") or "Historische Fauna"), str(item.get("label_en") or "Historical Fauna"), str(item.get("locality") or "Gesamtgebiet"), str(item.get("quote") or ""), str(item.get("quote") or ""), item.get("page") or "84")

        # Hydrology enrichment on rivers_fc + springs + floods
        hydro = nature_ecology.get("hydrology") or {}
        river_by_key: dict[str, dict[str, Any]] = {}
        for mr in hydro.get("main_rivers") or []:
            if isinstance(mr, dict):
                for k in (mr.get("river_id"), mr.get("name_de"), mr.get("name_en")):
                    if k:
                        river_by_key[slugify_id(str(k))] = mr
        for rfeat in rivers_fc["features"]:
            rp = rfeat["properties"]
            matched = river_by_key.get(slugify_id(str(rp.get("id") or ""))) or river_by_key.get(slugify_id(str(rp.get("name") or "")))
            if matched:
                rp["name_de"] = matched.get("name_de") or rp.get("name")
                rp["name_en"] = matched.get("name_en") or rp.get("name")
                rp["floesse"] = bool(matched.get("floesserei") or rp.get("floesse"))
                if matched.get("floesserei_timber"):
                    rp["floesse_timber"] = matched["floesserei_timber"]
                if matched.get("perlmuschel") is not None:
                    rp["perlmuschel"] = bool(matched["perlmuschel"])
                if matched.get("fall_m") is not None:
                    rp["fall_m"] = matched["fall_m"]
                if matched.get("tributary_count") is not None:
                    rp["tributary_count"] = matched["tributary_count"]
                if matched.get("quote"):
                    rp["quote"] = trim_quote(matched["quote"], 280)
                slug, url = make_edition_url(matched.get("page") or rp.get("source_page") or "41")
                if slug and url:
                    rp["page"] = slug
                    rp["edition_url"] = url
            else:
                slug, url = make_edition_url(rp.get("source_page") or "41")
                if slug and url:
                    rp["page"] = slug
                    rp["edition_url"] = url
                if rp.get("quote_de") and not rp.get("quote"):
                    rp["quote"] = trim_quote(rp["quote_de"], 260)

        for sp in hydro.get("mineral_springs_and_spas") or []:
            pf = make_point_feature(
                layer="flora_fauna",
                idx=len(point_layers["flora_fauna"]),
                item={**sp, "subtype": "mineral_spring", "subtype_de": "Heilquelle / Mineralbad", "subtype_en": "Mineral Spring / Spa"},
                places=places,
                lookup=lookup,
            )
            if pf:
                point_layers["flora_fauna"].append(pf)

        for fl in hydro.get("historical_floods") or []:
            pf = make_point_feature(
                layer="historical_events",
                idx=len(point_layers["historical_events"]),
                item={**fl, "id": f"flood_{len(point_layers['historical_events']):04d}", "subtype": "flood", "subtype_de": "Hochwasser / Flut", "subtype_en": "Historical Flood"},
                places=places,
                lookup=lookup,
            )
            if pf:
                point_layers["historical_events"].append(pf)

    # 6. Fuse Society, Demography, Culture, Economy & History (from @society-history)
    if society_demo and isinstance(society_demo, dict):
        for raw_pid, rec in (society_demo.get("places") or {}).items():
            pid = resolve_place_id(raw_pid, rec.get("name"), lookup)
            if not pid or pid not in places:
                continue
            pl = places[pid]
            raw_ps = rec.get("pop_series") or {}
            if isinstance(raw_ps, dict) and raw_ps:
                merged_ps: dict[str, int | None] = {}
                for yr, val in raw_ps.items():
                    if val is not None:
                        try:
                            merged_ps[str(yr)] = int(val)
                        except Exception:
                            pass
                # Map circa-1800 (1784/1803) to preserve exact year keys AND ensure sparkline sees 1794 if present
                if "1867" not in merged_ps and rec.get("inhabitants_1867") is not None:
                    merged_ps["1867"] = int(rec["inhabitants_1867"])
                pl["pop_series"] = merged_ps
            if rec.get("houses_1867") is not None:
                pl["houses_1867"] = int(rec["houses_1867"])
            if rec.get("families_1867") is not None:
                pl["families_1867"] = int(rec["families_1867"])
            if rec.get("pop_growth_1647_1867_pct") is not None:
                pl["pop_growth_pct"] = round(float(rec["pop_growth_1647_1867_pct"]), 1)
            if rec.get("first_mention_year") is not None:
                pl["first_mention_year"] = int(rec["first_mention_year"])
            if rec.get("toponym_layer"):
                pl["toponym_layer"] = str(rec["toponym_layer"])
            if rec.get("toponym_etymology_de"):
                pl["toponym_note"] = str(rec["toponym_etymology_de"])
            if rec.get("settlement_form"):
                pl["settlement_form"] = str(rec["settlement_form"])
            if rec.get("parish"):
                pl["society"]["church"] = True
            if rec.get("school"):
                pl["society"]["school"] = True
            if rec.get("toponym_quote"):
                add_quote(pl, "demography", rec["toponym_quote"], rec.get("toponym_page") or rec.get("gazetteer_page"))
            if rec.get("quote"):
                add_quote(pl, "demography", rec["quote"], rec.get("gazetteer_page"))

    if society_wuestungen and isinstance(society_wuestungen, dict):
        for w in society_wuestungen.get("wuestungen") or []:
            pf = make_point_feature(
                layer="wuestungen_sagen",
                idx=len(point_layers["wuestungen_sagen"]),
                item={
                    **w,
                    "id": f"wuest_{w.get('id') or len(point_layers['wuestungen_sagen'])}",
                    "place_id": w.get("parent_place_id") or w.get("id"),
                    "place_name": w.get("parent_place_name") or w.get("name"),
                    "name_de": f"Wüstung {w.get('name')}",
                    "name_en": f"Deserted Village {w.get('name')}",
                    "subtype": "wuestung",
                    "subtype_de": "Wüstung",
                    "subtype_en": "Deserted Village",
                    "status": "abandoned_historic",
                    "summary_de": f"{w.get('location_verbatim') or ''}; {w.get('abandonment_era') or ''}".strip("; "),
                    "summary_en": f"Deserted medieval settlement ({w.get('abandonment_era') or 'historic'})",
                },
                places=places,
                lookup=lookup,
            )
            if pf:
                point_layers["wuestungen_sagen"].append(pf)
                if pf["place_id"] and pf["place_id"] in places:
                    places[pf["place_id"]]["society"]["customs_sagen"].append(pf["name_de"])
                    add_quote(places[pf["place_id"]], "wuestung", pf["quote"], pf["page"])

    if society_culture and isinstance(society_culture, dict):
        for cf in society_culture.get("features") or []:
            cat = str(cf.get("category") or "").lower()
            if cat in ("folklore_legend", "dialect_specimen", "customs_dress"):
                target_layer = "wuestungen_sagen"
            else:
                target_layer = "institutions_monuments"
            pf = make_point_feature(
                layer=target_layer,
                idx=len(point_layers[target_layer]),
                item=cf,
                places=places,
                lookup=lookup,
                default_subtype=cat or "culture",
            )
            if pf:
                point_layers[target_layer].append(pf)
                pid = pf["place_id"]
                if pid and pid in places:
                    soc = places[pid]["society"]
                    if cat in ("church_parish", "monastery_convent"):
                        soc["church"] = True
                    elif cat == "health_epidemic" and len(soc["health"]) < 6:
                        soc["health"].append(pf["name_de"])
                    elif cat == "folklore_legend" and len(soc["customs_sagen"]) < 6:
                        soc["customs_sagen"].append(pf["name_de"])
                    add_quote(places[pid], "society", pf["quote"], pf["page"])
            else:
                _add_regional("culture", str(cf.get("title_de") or "Volkskultur"), str(cf.get("title_en") or "Folk Culture"), str(cf.get("landestheil") or "Gesamtgebiet"), str(cf.get("detail_de") or cf.get("quote") or ""), str(cf.get("quote") or ""), cf.get("page") or "155")

    if society_economy and isinstance(society_economy, dict):
        for m in society_economy.get("mining_quarries_hammers") or []:
            pf = make_point_feature(
                layer="mining_hammers",
                idx=len(point_layers["mining_hammers"]),
                item=m,
                places=places,
                lookup=lookup,
                default_subtype=str(m.get("kind") or "mining"),
            )
            if pf:
                point_layers["mining_hammers"].append(pf)
                if pf["place_id"] and pf["place_id"] in places:
                    places[pf["place_id"]]["economy"]["mining"].append(pf["name_de"])
                    add_quote(places[pf["place_id"]], "mining", pf["quote"], pf["page"])

        for ic in society_economy.get("industrial_centers") or []:
            pf = make_point_feature(
                layer="industry_mills",
                idx=len(point_layers["industry_mills"]),
                item={**ic, "subtype": ic.get("branch") or "industrial_center", "subtype_de": "Industriezentrum", "subtype_en": "Industrial Centre"},
                places=places,
                lookup=lookup,
            )
            if pf:
                point_layers["industry_mills"].append(pf)
                if pf["place_id"] and pf["place_id"] in places:
                    places[pf["place_id"]]["economy"]["industry"].append(pf["name_de"])
                    add_quote(places[pf["place_id"]], "industry", pf["quote"], pf["page"])

        for raw_pid, mw in (society_economy.get("mills_and_weavers_by_place") or {}).items():
            pid = resolve_place_id(raw_pid, mw.get("name"), lookup)
            mc = int(mw.get("mills_count") or 0)
            wc = int(mw.get("weavers_count") or 0)
            facs = [str(x) for x in (mw.get("industrial_facilities") or []) if x]
            if pid and pid in places:
                pl = places[pid]
                pl["economy"]["mills"] = max(int(pl["economy"]["mills"]), mc)
                for fc_name in facs:
                    if fc_name not in pl["economy"]["industry"]:
                        pl["economy"]["industry"].append(fc_name)
                if wc > 0:
                    wlbl = f"Weberei ({wc} Weber)"
                    if wlbl not in pl["economy"]["industry"]:
                        pl["economy"]["industry"].append(wlbl)
            if mc >= 1 or wc >= 5 or facs:
                parts = []
                if mc:
                    parts.append(f"{mc} Mühlen")
                if wc:
                    parts.append(f"{wc} Weber")
                if facs:
                    parts.append(", ".join(facs[:4]))
                pf = make_point_feature(
                    layer="industry_mills",
                    idx=len(point_layers["industry_mills"]),
                    item={
                        "id": f"mills_{pid or raw_pid}",
                        "place_id": pid or raw_pid,
                        "place_name": mw.get("name"),
                        "lat": mw.get("lat"),
                        "lon": mw.get("lon"),
                        "landestheil": mw.get("landestheil"),
                        "name_de": f"{mw.get('name')}: {', '.join(parts[:2])}",
                        "name_en": f"{mw.get('name')}: {', '.join(parts[:2])}",
                        "subtype": "water_mills" if mc else "weavers_craft",
                        "subtype_de": "Mühlen & Gewerbe" if mc else "Hausweberei",
                        "subtype_en": "Water Mills & Craft" if mc else "Cottage Weaving",
                        "value": mc or wc,
                        "unit": "Mühlen" if mc else "Weber",
                        "summary_de": "; ".join(parts),
                        "summary_en": "; ".join(parts),
                        "page": mw.get("page") or "252",
                    },
                    places=places,
                    lookup=lookup,
                )
                if pf:
                    point_layers["industry_mills"].append(pf)

    if society_events and isinstance(society_events, dict):
        for ev in society_events.get("events") or []:
            cat = str(ev.get("category") or "other").lower()
            is_mon = cat in ("castle_monument", "archaeology")
            target_layer = "institutions_monuments" if is_mon else "historical_events"
            pf = make_point_feature(
                layer=target_layer,
                idx=len(point_layers[target_layer]),
                item=ev,
                places=places,
                lookup=lookup,
                default_subtype=cat,
            )
            if pf:
                point_layers[target_layer].append(pf)
                if pf["place_id"] and pf["place_id"] in places:
                    places[pf["place_id"]]["events"].append(
                        {
                            "year": pf["year"],
                            "category": cat,
                            "summary_de": pf["summary_de"] or pf["name_de"],
                            "summary_en": pf["summary_en"] or pf["name_en"],
                            "page": pf["page"],
                            "url": pf["edition_url"],
                            "edition_url": pf["edition_url"],
                        }
                    )
                    if ev.get("highlight") and pf["quote"]:
                        add_quote(places[pf["place_id"]], "history", pf["quote"], pf["page"])
            elif ev.get("highlight") or cat in ("territorial_dynastic", "war_battle"):
                _add_regional("history", str(ev.get("title_de") or "Landesgeschichte"), str(ev.get("title_en") or "Territorial History"), str(ev.get("place_name") or "Fürstenthum Reuß j. L."), str(ev.get("summary_de") or ""), str(ev.get("quote") or ""), ev.get("page") or "311")

    # 7. Spatial join: assign geology_1870 & dialect_zones_1870 to every place
    geo_indexed = [(prep(shape(f["geometry"])), shape(f["geometry"]), f["properties"]) for f in geology_fc["features"]]
    dial_indexed = [(prep(shape(f["geometry"])), shape(f["geometry"]), f["properties"]) for f in dialects_fc["features"]]

    def _spatial_lookup(lon: float, lat: float, indexed: list[tuple[Any, Any, dict[str, Any]]]) -> dict[str, Any] | None:
        pt = Point(lon, lat)
        for pg, _g, pr in indexed:
            if pg.contains(pt) or pg.covers(pt):
                return pr
        best_d = 0.05
        best_pr = None
        for _pg, g, pr in indexed:
            d = g.distance(pt)
            if d < best_d:
                best_d = d
                best_pr = pr
        return best_pr

    for pid, pl in places.items():
        g_pr = _spatial_lookup(pl["lon"], pl["lat"], geo_indexed)
        if g_pr:
            pl["geology_id"] = str(g_pr.get("unit_id") or "")
            pl["geology_unit"] = str(g_pr.get("name_de") or "")
        d_pr = _spatial_lookup(pl["lon"], pl["lat"], dial_indexed)
        if d_pr:
            pl["dialect_id"] = str(d_pr.get("zone_id") or "")
            pl["dialect_zone"] = str(d_pr.get("name_de") or "")

        ps = pl["pop_series"]
        if pl["pop_growth_pct"] is None and ps.get("1647") and ps.get("1867") and ps["1647"] > 0:
            pl["pop_growth_pct"] = round((ps["1867"] - ps["1647"]) * 100.0 / ps["1647"], 1)

        if pl["events"]:
            seen_ev = set()
            uniq_ev = []
            for ev in sorted(pl["events"], key=lambda x: (x.get("year") or 9999)):
                ek = (ev.get("year"), str(ev.get("summary_de", ""))[:55])
                if ek not in seen_ev:
                    seen_ev.add(ek)
                    uniq_ev.append(ev)
            pl["events"] = uniq_ev[:24]

    # Count per-place wuestungen
    wuest_by_place: Counter[str] = Counter()
    for it in point_layers["wuestungen_sagen"]:
        if it.get("place_id") and it.get("subtype") == "wuestung":
            wuest_by_place[it["place_id"]] += 1

    # 8. Enrich EVERY individual village Flur polygon in fluren_1870.geojson
    enriched_fluren_feats: list[dict[str, Any]] = []
    for feat in fluren_fc["features"]:
        props = dict(feat["properties"])
        geom = shape(feat["geometry"])
        area_km2 = round(float(props.get("area_km2") or polygon_area_km2(geom)), 2)
        if area_km2 <= 0:
            area_km2 = round(polygon_area_km2(geom), 2)

        pid = props.get("place_id")
        pl = places.get(pid) if pid else None
        if pl:
            ps = pl["pop_series"]
            lu = pl["landuse"]
            econ = pl["economy"]
            soc = pl["society"]
            pop67 = ps.get("1867")
            pop_c1800 = ps.get("1794") or ps.get("1784") or ps.get("1803")
            density = round(pop67 / area_km2, 1) if pop67 and area_km2 > 0 else None
            lstock_total = (lu.get("livestock") or {}).get("total")

            props.update(
                {
                    "place_id": pid,
                    "name": pl["name"],
                    "kind": pl["kind"],
                    "elevation_m": pl["elevation_m"],
                    "elevation_fuss": pl["elevation_fuss"],
                    "landestheil": pl["landestheil"],
                    "exclave_group": pl["exclave_group"],
                    "justizamt_1870": pl["justizamt"],
                    "parochie_1870": pl["parochie"],
                    "area_km2": area_km2,
                    "inhabitants_1867": pop67,
                    "pop_1647": ps.get("1647"),
                    "pop_1794": pop_c1800,
                    "pop_1833": ps.get("1833"),
                    "pop_growth_pct": pl["pop_growth_pct"],
                    "pop_density_km2": density,
                    "houses_1867": pl["houses_1867"],
                    "first_mention_year": pl["first_mention_year"],
                    "toponym_layer": pl["toponym_layer"],
                    "settlement_form": pl["settlement_form"],
                    "geology_id": pl["geology_id"],
                    "geology_unit": pl["geology_unit"],
                    "dialect_id": pl["dialect_id"],
                    "dialect_zone": pl["dialect_zone"],
                    "landuse_class": lu.get("landuse_class") or "",
                    "flur_morgen": lu.get("flur_morgen"),
                    "soil_quality": lu.get("soil_quality") or "",
                    "livestock_total": lstock_total,
                    "has_mining": bool(econ.get("mining")),
                    "has_industry": bool(econ.get("industry")),
                    "mills_count": int(econ.get("mills") or 0),
                    "has_church": bool(soc.get("church")),
                    "has_school": bool(soc.get("school")),
                    "wuestung_count": int(wuest_by_place.get(pid, 0)),
                    "events_count": len(pl["events"]),
                    "quotes_count": len(pl["quotes"]),
                    "gazetteer_page": pl["gazetteer_page"],
                    "edition_url": pl["edition_url"],
                }
            )
            pl["area_km2"] = area_km2
            pl["pop_density_km2"] = density
        enriched_fluren_feats.append({"type": "Feature", "properties": props, "geometry": feat["geometry"]})
    fluren_fc = {"type": "FeatureCollection", "features": enriched_fluren_feats}

    # 9. Enrich aggregated polygon layers
    territories_fc = _enrich_aggregated_polygons(territories_fc, "landestheil", places, fluren_fc, "territories")
    justizaemter_fc = _enrich_aggregated_polygons(justizaemter_fc, "justizamt_1870", places, fluren_fc, "justizaemter")
    parochien_fc = _enrich_aggregated_polygons(parochien_fc, "parochie_1870", places, fluren_fc, "parochien")
    geology_fc = _enrich_aggregated_polygons(geology_fc, "unit_id", places, fluren_fc, "geology")
    forests_fc = _enrich_aggregated_polygons(forests_fc, "revier_id", places, fluren_fc, "forests")
    dialects_fc = _enrich_aggregated_polygons(dialects_fc, "zone_id", places, fluren_fc, "dialect")

    polygons = {
        "fluren_1870": fluren_fc,
        "territories_1870": territories_fc,
        "justizaemter_1870": justizaemter_fc,
        "parochien_1870": parochien_fc,
        "geology_1870": geology_fc,
        "forests_1870": forests_fc,
        "dialect_zones_1870": dialects_fc,
    }

    # 10. Geospatial Cross-Content Analytics
    transect = build_geotransect(raw_transect, polygons, places)
    correlations = compute_correlations(places, fluren_fc)
    territorial_matrix = compute_territorial_matrix(places, fluren_fc, point_layers, forests_fc)

    # Apply Brückner's exact printed Part II 1867 Landestheil census totals (pp. 412, 573, 708)
    BRUECKNER_1867_LANDESTHEIL = {
        "Gera": {"pop_1867": 38147, "page": "412", "note": "Brückner 1870 S. 412 (gedruckte Landestheil-Summe; Einzelort-Addition inkl. Doppelzählung kleiner Nebenorte: {raw})"},
        "Schleiz": {"pop_1867": 27368, "page": "573", "note": "Brückner 1870 S. 573 (exakt identisch mit Einzelort-Summe: {raw})"},
        "Lobenstein-Ebersdorf": {"pop_1867": 22359, "page": "708", "note": "Brückner 1870 S. 708 (gedruckte Landestheil-Summe; Einzelort-Addition inkl. kleiner Nebenorte: {raw})"},
    }
    for row in territorial_matrix.get("by_landestheil", []):
        lt_name = row.get("name")
        if lt_name in BRUECKNER_1867_LANDESTHEIL:
            spec = BRUECKNER_1867_LANDESTHEIL[lt_name]
            raw_sum = row.get("pop_1867")
            exact_pop = spec["pop_1867"]
            row["pop_1867_village_sum"] = raw_sum
            row["pop_1867"] = exact_pop
            row["inhabitants_1867"] = exact_pop
            row["pop_1867_page"] = spec["page"]
            row["pop_1867_note"] = spec["note"].format(raw=raw_sum)
            if row.get("area_km2") and float(row["area_km2"]) > 0:
                row["pop_density_km2"] = round(exact_pop / float(row["area_km2"]), 1)

    # Curated outer-territory label anchors for 1870 neighbouring states (clear of Reuß towns/polygons)
    NEIGHBOUR_PLACEMENT = {
        "sachsen_altenburg": ("Sachsen-Altenburg", "Duchy of Saxe-Altenburg", 50.900, 12.285),
        "sachsen_weimar": ("Sachsen-Weimar", "Grand Duchy of Saxe-Weimar", 50.740, 11.680),
        "preussen": ("Preußen (Prov. Sachsen)", "Prussia (Prov. Saxony)", 51.045, 12.060),
        "schwarzburg_rudolstadt": ("Schwarzburg-Rudolstadt", "Schwarzburg-Rudolstadt", 50.600, 11.380),
        "sachsen_meiningen": ("Sachsen-Meiningen", "Saxe-Meiningen", 50.455, 11.310),
        "reuss_aeltere_linie": ("Reuß ä. L.", "Reuss Elder Line", 50.640, 12.210),
        "koenigreich_sachsen": ("Königreich Sachsen", "Kingdom of Saxony", 50.490, 12.150),
        "koenigreich_bayern": ("Königreich Bayern", "Kingdom of Bavaria", 50.305, 11.740),
    }
    neighbours_clean = []
    states_list = raw_neighbours.get("states", []) if isinstance(raw_neighbours, dict) else raw_neighbours
    for st in states_list:
        if isinstance(st, dict) and st.get("lat") is not None and st.get("lon") is not None:
            sid = str(st.get("id") or "")
            if sid in NEIGHBOUR_PLACEMENT:
                lbl_de, lbl_en, nlat, nlon = NEIGHBOUR_PLACEMENT[sid]
            else:
                lbl_de = st.get("short") or st.get("name_de") or st.get("name")
                lbl_en = st.get("name_en") or lbl_de
                nlat, nlon = float(st["lat"]), float(st["lon"])
            neighbours_clean.append(
                {
                    "id": sid,
                    "name": lbl_de,
                    "name_de": lbl_de,
                    "name_en": lbl_en,
                    "lat": round(nlat, 4),
                    "lon": round(nlon, 4),
                }
            )

    # 11. Counts & cited pages
    cited_pages: set[str] = set()
    for pl in places.values():
        if pl.get("gazetteer_page"):
            cited_pages.add(str(pl["gazetteer_page"]))
        for q in pl.get("quotes") or []:
            if q.get("page"):
                cited_pages.add(str(q["page"]))
        for ev in pl.get("events") or []:
            if ev.get("page"):
                cited_pages.add(str(ev["page"]))
    for items in point_layers.values():
        for it in items:
            if it.get("page"):
                cited_pages.add(str(it["page"]))
    for fc in polygons.values():
        for f in fc["features"]:
            pg = (f.get("properties") or {}).get("page")
            if pg:
                cited_pages.add(str(pg))
    for rr in regional_records:
        if rr.get("page"):
            cited_pages.add(str(rr["page"]))

    thematic_total = sum(len(v) for v in point_layers.values())
    wuestungen_count = sum(1 for it in point_layers["wuestungen_sagen"] if it.get("subtype") == "wuestung")

    bundle = {
        "meta": {
            "title_de": "Historischer Raum- und Themenatlas Reuß j. L. (1870)",
            "title_en": "Historical Spatial Atlas of Reuss Younger Line (1870)",
            "edition_base_url": EDITION_BASE_URL,
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "mode": "preview" if preview_mode else "full",
            "bounds": [[50.34, 11.42], [50.99, 12.18]],
            "counts": {
                "villages_fluren": len(fluren_fc["features"]),
                "places_total": len(places),
                "territories": len(territories_fc["features"]),
                "justizaemter": len(justizaemter_fc["features"]),
                "parochien": len(parochien_fc["features"]),
                "forstreviere": len(forests_fc["features"]),
                "geology_zones": len(geology_fc["features"]),
                "dialect_zones": len(dialects_fc["features"]),
                "thematic_features": thematic_total,
                "historical_events": len(point_layers["historical_events"]),
                "wuestungen": wuestungen_count,
                "cited_pages": len(cited_pages),
                "point_layers": {k: len(v) for k, v in point_layers.items()},
            },
        },
        "plates": PLATES,
        "polygons": polygons,
        "basemap": {
            "relief": relief_fc,
            "rivers": rivers_fc,
            "ponds": ponds_fc,
            "watershed": watershed_fc,
            "transport_1870": transport_fc,
            "dialect_isoglosses": isoglosses_fc,
            "neighbours": neighbours_clean,
        },
        "point_layers": point_layers,
        "places": places,
        "analytics": {
            "transect": transect,
            "correlations": correlations,
            "territorial_matrix": territorial_matrix,
            "regional_records": regional_records[:120],
        },
    }

    # 12. Export all 10 downloadable GeoJSON files into site/data/geojson/
    rivers_watershed_feats = []
    for f in rivers_fc["features"]:
        p = dict(f["properties"])
        p["feature_type"] = "river"
        rivers_watershed_feats.append({"type": "Feature", "properties": p, "geometry": f["geometry"]})
    for f in watershed_fc["features"]:
        p = dict(f["properties"])
        p["feature_type"] = "watershed_divide"
        rivers_watershed_feats.append({"type": "Feature", "properties": p, "geometry": f["geometry"]})
    for f in ponds_fc["features"]:
        p = dict(f["properties"])
        p["feature_type"] = "pond"
        rivers_watershed_feats.append({"type": "Feature", "properties": p, "geometry": f["geometry"]})
    rivers_watershed_fc = {"type": "FeatureCollection", "features": rivers_watershed_feats}

    thematic_point_feats = []
    for lname, items in point_layers.items():
        for it in items:
            props = {k: v for k, v in it.items() if k not in ("lat", "lon")}
            thematic_point_feats.append(
                {
                    "type": "Feature",
                    "properties": props,
                    "geometry": {"type": "Point", "coordinates": [it["lon"], it["lat"]]},
                }
            )
    thematic_points_fc = {"type": "FeatureCollection", "features": thematic_point_feats}

    geojson_exports = {
        "fluren_1870.geojson": fluren_fc,
        "territories_1870.geojson": territories_fc,
        "justizaemter_1870.geojson": justizaemter_fc,
        "parochien_1870.geojson": parochien_fc,
        "geology_1870.geojson": geology_fc,
        "forests_1870.geojson": forests_fc,
        "dialect_zones_1870.geojson": dialects_fc,
        "rivers_watershed.geojson": rivers_watershed_fc,
        "transport_1870.geojson": transport_fc,
        "thematic_points.geojson": thematic_points_fc,
    }

    export_sizes: dict[str, int] = {}
    for fname, fc_obj in geojson_exports.items():
        out_path = SITE_GEOJSON_DIR / fname
        out_path.write_text(json.dumps(fc_obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        export_sizes[fname] = out_path.stat().st_size

    # 13. Write data/atlas_bundle.json and site/data/atlas_bundle.js
    bundle_json_str = json.dumps(bundle, ensure_ascii=False, separators=(",", ":"))
    bundle_json_path = DATA_DIR / "atlas_bundle.json"
    bundle_json_path.write_text(bundle_json_str, encoding="utf-8")

    bundle_js_str = f"window.REUSS_ATLAS={bundle_json_str};\n"
    bundle_js_path = SITE_DATA_DIR / "atlas_bundle.js"
    bundle_js_path.write_text(bundle_js_str, encoding="utf-8")
    if preview_mode:
        (SITE_DATA_DIR / "atlas_bundle_preview.js").write_text(bundle_js_str, encoding="utf-8")

    # 14. Strict automated integrity validation
    broken_place_refs: list[dict[str, str]] = []
    invalid_urls: list[str] = []
    out_of_bounds_points: list[str] = []
    url_pattern = re.compile(r"^https://maelkolb\.github\.io/Thuringia-digital-edition/seite/([A-Za-z0-9_-]+)\.html$")

    def _check_url(u: Any) -> None:
        if not u:
            return
        m = url_pattern.match(str(u))
        if not m or (VALID_PAGE_SLUGS and m.group(1) not in VALID_PAGE_SLUGS):
            invalid_urls.append(str(u))

    for f in fluren_fc["features"]:
        pid = f["properties"].get("place_id")
        if pid and pid not in places:
            broken_place_refs.append({"source": "fluren_1870", "place_id": str(pid)})
        _check_url(f["properties"].get("edition_url"))

    for pid, pl in places.items():
        _check_url(pl.get("edition_url"))
        for q in pl.get("quotes") or []:
            _check_url(q.get("url"))
        for ev in pl.get("events") or []:
            _check_url(ev.get("edition_url"))
        lat, lon = pl.get("lat"), pl.get("lon")
        if lat is None or lon is None or not (REUSS_BBOX[0] <= lat <= REUSS_BBOX[2] and REUSS_BBOX[1] <= lon <= REUSS_BBOX[3]):
            out_of_bounds_points.append(f"place:{pid}({lat},{lon})")

    for lname, items in point_layers.items():
        for it in items:
            if it.get("place_id") and it["place_id"] not in places:
                broken_place_refs.append({"source": f"point_layers.{lname}", "place_id": str(it["place_id"])})
            _check_url(it.get("edition_url"))
            if not (ATLAS_BBOX[0] <= it["lat"] <= ATLAS_BBOX[2] and ATLAS_BBOX[1] <= it["lon"] <= ATLAS_BBOX[3]):
                out_of_bounds_points.append(f"{lname}:{it['id']}({it['lat']},{it['lon']})")

    for corr in correlations:
        for pt in corr.get("points", []):
            if pt.get("place_id") and pt["place_id"] not in places:
                broken_place_refs.append({"source": f"correlations.{corr['id']}", "place_id": str(pt["place_id"])})

    for pt in transect.get("points", []):
        if pt.get("nearest_place_id") and pt["nearest_place_id"] not in places:
            broken_place_refs.append({"source": "transect", "place_id": str(pt["nearest_place_id"])})

    for rr in bundle["analytics"]["regional_records"]:
        _check_url(rr.get("edition_url"))

    total_invalid_geom = sum(r["invalid_after_fix"] for r in validation_layers)
    bundle_mb = round(bundle_js_path.stat().st_size / (1024 * 1024), 3)

    validation_report = {
        "generated_at": bundle["meta"]["generated_at"],
        "mode": bundle["meta"]["mode"],
        "status": "PASS"
        if (
            total_invalid_geom == 0
            and len(broken_place_refs) == 0
            and len(invalid_urls) == 0
            and len(out_of_bounds_points) == 0
            and bundle_mb < 6.0
        )
        else "WARN",
        "checks": {
            "invalid_geometries_after_fix": total_invalid_geom,
            "broken_place_id_refs": len(broken_place_refs),
            "invalid_edition_urls": len(invalid_urls),
            "out_of_bounds_coords": len(out_of_bounds_points),
            "bundle_json_mb": round(bundle_json_path.stat().st_size / (1024 * 1024), 3),
            "bundle_js_mb": bundle_mb,
            "bundle_under_6mb": bundle_mb < 6.0,
        },
        "counts": bundle["meta"]["counts"],
        "geometry_layers": validation_layers,
        "geojson_exports_bytes": export_sizes,
        "correlations_summary": [
            {
                "id": c["id"],
                "n": c["n"],
                "r": c["r"],
                "rho": c["rho"],
                "p_value": c["p_value"],
                "slope": c["slope"],
                "intercept": c["intercept"],
                "group_stats": c.get("group_stats"),
            }
            for c in correlations
        ],
        "broken_place_refs_sample": broken_place_refs[:20],
        "invalid_urls_sample": invalid_urls[:20],
        "out_of_bounds_sample": out_of_bounds_points[:20],
    }

    (DATA_DIR / "validation_report.json").write_text(
        json.dumps(validation_report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return validation_report


def main() -> None:
    parser = argparse.ArgumentParser(description="Compile Reuss 1870 Historical GIS Atlas bundle and analytics.")
    parser.add_argument("--preview", action="store_true", help="Compile preview bundle from geo/ only.")
    args = parser.parse_args()
    report = compile_atlas(preview_mode=args.preview)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["status"] != "PASS":
        sys.exit(2)


if __name__ == "__main__":
    main()
