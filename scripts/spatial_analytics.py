from __future__ import annotations

import math
from collections import Counter, defaultdict
from typing import Any

import numpy as np
from scipy import stats
from shapely.geometry import Point, mapping, shape
from shapely.ops import unary_union
from shapely.prepared import prep
from shapely.validation import make_valid

FUSS_TO_M = 0.3766242
MORGEN_TO_HA = 0.255322
SQMEILE_TO_KM2 = 55.0629

REUSS_BBOX = (50.30, 11.35, 51.05, 12.25)
ATLAS_BBOX = (50.05, 10.85, 51.25, 12.75)

LANDESTHEIL_ORDER = ["Gera", "Schleiz", "Lobenstein-Ebersdorf"]
JUSTIZAMT_ORDER = [
    "Gera I (Stadtamt)",
    "Gera II (Landamt)",
    "Hohenleuben",
    "Schleiz I",
    "Schleiz II",
    "Hirschberg",
    "Lobenstein I",
    "Lobenstein II",
]

TOPONYM_RANK = {
    "slavic": 1,
    "german_old": 2,
    "german_clearing": 3,
}

TOPONYM_LABELS = {
    "slavic": ("Slawisch (-itz, -schütz, -a)", "Slavic (-itz, -schütz, -a)"),
    "german_old": ("Altdeutsch (-dorf, -bach, -berg)", "Old German (-dorf, -bach, -berg)"),
    "german_clearing": ("Rodungsnamen (-grün, -reuth, -rode)", "Clearing (-grün, -reuth, -rode)"),
    "other": ("Sonstige / unbestimmt", "Other / undetermined"),
}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0088
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def round_coords(obj: Any, decimals: int = 5) -> Any:
    if isinstance(obj, float):
        return round(obj, decimals)
    if isinstance(obj, list):
        return [round_coords(item, decimals) for item in obj]
    if isinstance(obj, tuple):
        return [round_coords(item, decimals) for item in obj]
    if isinstance(obj, dict):
        if "coordinates" in obj and "type" in obj:
            out = dict(obj)
            out["coordinates"] = round_coords(obj["coordinates"], decimals)
            return out
        return obj
    return obj


def polygon_area_km2(geom: Any) -> float:
    if geom is None or geom.is_empty:
        return 0.0
    try:
        centroid = geom.centroid
        lat_rad = math.radians(centroid.y)
        km_per_deg_lat = 111.13295
        km_per_deg_lon = 111.31949 * math.cos(lat_rad)
        return float(geom.area) * km_per_deg_lat * km_per_deg_lon
    except Exception:
        return 0.0


def _extract_compatible_geom(geom: Any, orig_type: str) -> Any:
    if geom.is_empty:
        return geom
    if orig_type in ("Polygon", "MultiPolygon"):
        if geom.geom_type in ("Polygon", "MultiPolygon"):
            return geom
        if geom.geom_type == "GeometryCollection":
            polys = [g for g in geom.geoms if g.geom_type in ("Polygon", "MultiPolygon") and not g.is_empty]
            return unary_union(polys) if polys else geom
    if orig_type in ("LineString", "MultiLineString"):
        if geom.geom_type in ("LineString", "MultiLineString"):
            return geom
        if geom.geom_type == "GeometryCollection":
            lines = [g for g in geom.geoms if g.geom_type in ("LineString", "MultiLineString") and not g.is_empty]
            return unary_union(lines) if lines else geom
    return geom


def validate_geojson_fc(
    fc: dict[str, Any] | None,
    name: str,
    bbox: tuple[float, float, float, float] = ATLAS_BBOX,
    decimals: int = 5,
    auto_fix: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    if not fc or not isinstance(fc, dict):
        empty = {"type": "FeatureCollection", "features": []}
        return empty, {
            "layer": name,
            "feature_count": 0,
            "invalid_before_fix": 0,
            "invalid_after_fix": 0,
            "repaired": 0,
            "out_of_bounds": 0,
            "empty_dropped": 0,
        }

    lat_min, lon_min, lat_max, lon_max = bbox
    clean_features: list[dict[str, Any]] = []
    invalid_before = 0
    invalid_after = 0
    repaired = 0
    out_of_bounds = 0
    empty_dropped = 0

    for idx, feat in enumerate(fc.get("features", [])):
        if not isinstance(feat, dict):
            empty_dropped += 1
            continue
        geom_raw = feat.get("geometry")
        if not geom_raw or not isinstance(geom_raw, dict):
            empty_dropped += 1
            continue
        try:
            geom = shape(geom_raw)
        except Exception:
            invalid_before += 1
            invalid_after += 1
            continue

        if geom.is_empty:
            empty_dropped += 1
            continue

        orig_type = geom.geom_type
        if not geom.is_valid:
            invalid_before += 1
            if auto_fix:
                fixed = make_valid(geom)
                fixed = _extract_compatible_geom(fixed, orig_type)
                if not fixed.is_empty and fixed.is_valid:
                    geom = fixed
                    repaired += 1
                else:
                    invalid_after += 1
            else:
                invalid_after += 1

        minx, miny, maxx, maxy = geom.bounds
        if miny < lat_min or maxy > lat_max or minx < lon_min or maxx > lon_max:
            out_of_bounds += 1

        rounded_geom = round_coords(mapping(geom), decimals=decimals)
        try:
            re_geom = shape(rounded_geom)
            if not re_geom.is_valid and auto_fix:
                re_geom = _extract_compatible_geom(make_valid(re_geom), orig_type)
                rounded_geom = round_coords(mapping(re_geom), decimals=decimals)
                re_geom = shape(rounded_geom)
            if not re_geom.is_valid:
                invalid_after += 1
        except Exception:
            invalid_after += 1

        props = dict(feat.get("properties") or {})
        clean_feat: dict[str, Any] = {
            "type": "Feature",
            "properties": props,
            "geometry": rounded_geom,
        }
        if "id" in feat and feat["id"] is not None:
            clean_feat["id"] = feat["id"]
        clean_features.append(clean_feat)

    clean_fc = {"type": "FeatureCollection", "features": clean_features}
    report = {
        "layer": name,
        "feature_count": len(clean_features),
        "invalid_before_fix": invalid_before,
        "invalid_after_fix": invalid_after,
        "repaired": repaired,
        "out_of_bounds": out_of_bounds,
        "empty_dropped": empty_dropped,
    }
    return clean_fc, report


def _index_polygons(fc: dict[str, Any] | None) -> list[tuple[Any, Any, dict[str, Any]]]:
    indexed = []
    if not fc:
        return indexed
    for feat in fc.get("features", []):
        geom_raw = feat.get("geometry")
        if not geom_raw:
            continue
        try:
            g = shape(geom_raw)
            if g.is_empty:
                continue
            indexed.append((prep(g), g, feat.get("properties") or {}))
        except Exception:
            continue
    return indexed


def _find_containing_props(
    pt: Point, indexed: list[tuple[Any, Any, dict[str, Any]]], fallback_nearest_deg: float = 0.0
) -> dict[str, Any] | None:
    for p_geom, _g, props in indexed:
        if p_geom.contains(pt) or p_geom.covers(pt):
            return props
    if fallback_nearest_deg > 0 and indexed:
        best_d = fallback_nearest_deg
        best_props = None
        for _p, g, props in indexed:
            d = g.distance(pt)
            if d < best_d:
                best_d = d
                best_props = props
        return best_props
    return None


def _parse_transect_points(transect_base: Any) -> list[dict[str, Any]]:
    if not transect_base:
        return []
    if isinstance(transect_base, list):
        return transect_base
    if isinstance(transect_base, dict):
        for key in ("points", "samples", "profile", "data"):
            if isinstance(transect_base.get(key), list):
                return transect_base[key]
        if transect_base.get("type") == "FeatureCollection":
            pts = []
            for f in transect_base.get("features", []):
                g = f.get("geometry") or {}
                p = dict(f.get("properties") or {})
                if g.get("type") == "Point" and len(g.get("coordinates", [])) >= 2:
                    p.setdefault("lon", g["coordinates"][0])
                    p.setdefault("lat", g["coordinates"][1])
                    pts.append(p)
            return pts
    return []


ANCHOR_LANDMARK_IDS = [
    "caaschwitz",
    "koestritz",
    "gera",
    "langenwetzendorf",
    "hohenleuben",
    "triebes",
    "oettersdorf",
    "schleiz",
    "saalburg",
    "ebersdorf",
    "lobenstein",
    "wurzbach",
    "titschendorf",
    "hirschberg",
]


def build_geotransect(
    transect_base: Any,
    polygons: dict[str, dict[str, Any]],
    places: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    raw_points = _parse_transect_points(transect_base)
    if not raw_points:
        return {
            "title_de": "Nord–Süd-Profil: Elsterthal bis Frankenwald (ca. 80 km)",
            "title_en": "North–South Transect: Elster Valley to Franconian Forest (~80 km)",
            "length_km": 0.0,
            "min_elev_m": None,
            "max_elev_m": None,
            "points": [],
            "geology_segments": [],
            "dialect_segments": [],
        }

    geo_idx = _index_polygons(polygons.get("geology_1870"))
    terr_idx = _index_polygons(polygons.get("territories_1870"))
    ja_idx = _index_polygons(polygons.get("justizaemter_1870"))
    dial_idx = _index_polygons(polygons.get("dialect_zones_1870"))
    for_idx = _index_polygons(polygons.get("forests_1870"))
    flur_idx = _index_polygons(polygons.get("fluren_1870"))

    place_coords = [
        (pid, p)
        for pid, p in places.items()
        if p.get("lat") is not None and p.get("lon") is not None and not p.get("is_territory_summary")
    ]

    points_out: list[dict[str, Any]] = []
    cum_km = 0.0
    prev_lat: float | None = None
    prev_lon: float | None = None

    for idx, raw in enumerate(raw_points):
        lat = raw.get("lat")
        lon = raw.get("lon")
        if lat is None or lon is None:
            continue
        lat = float(lat)
        lon = float(lon)
        if raw.get("km") is not None:
            km = float(raw["km"])
        elif raw.get("dist_km") is not None:
            km = float(raw["dist_km"])
        elif raw.get("distance_km") is not None:
            km = float(raw["distance_km"])
        else:
            if prev_lat is not None and prev_lon is not None:
                cum_km += haversine_km(prev_lat, prev_lon, lat, lon)
            km = cum_km
        prev_lat, prev_lon = lat, lon

        elev_m = raw.get("elev_m")
        if elev_m is None:
            elev_m = raw.get("elevation_m", raw.get("dem_m", raw.get("z")))
        elev_m_val = round(float(elev_m), 1) if elev_m is not None else None
        elev_fuss_val = round(elev_m_val / FUSS_TO_M) if elev_m_val is not None else None

        pt = Point(lon, lat)
        flur_p = _find_containing_props(pt, flur_idx, fallback_nearest_deg=0.0)
        terr_p = _find_containing_props(pt, terr_idx, fallback_nearest_deg=0.0)
        ja_p = _find_containing_props(pt, ja_idx, fallback_nearest_deg=0.0)
        geo_p = _find_containing_props(pt, geo_idx, fallback_nearest_deg=0.025)
        dial_p = _find_containing_props(pt, dial_idx, fallback_nearest_deg=0.025)
        for_p = _find_containing_props(pt, for_idx, fallback_nearest_deg=0.0)

        nearest_pid = flur_p.get("place_id") if flur_p else None
        nearest_name = flur_p.get("name") if flur_p else None
        nearest_dist = 0.0 if flur_p else 999.0

        if place_coords:
            best_pid = nearest_pid
            best_name = nearest_name
            best_d = 999.0
            for pid, pl in place_coords:
                d = haversine_km(lat, lon, float(pl["lat"]), float(pl["lon"]))
                if d < best_d:
                    best_d = d
                    best_pid = pid
                    best_name = pl.get("name", pid)
            if not nearest_pid or best_d < 3.5:
                nearest_pid = best_pid
                nearest_name = best_name
                nearest_dist = round(best_d, 2)
            else:
                pl_obj = places.get(nearest_pid)
                if pl_obj and pl_obj.get("lat") is not None:
                    nearest_dist = round(haversine_km(lat, lon, float(pl_obj["lat"]), float(pl_obj["lon"])), 2)

        nearest_place = places.get(nearest_pid) if nearest_pid else None
        landestheil = (
            (terr_p.get("landestheil") if terr_p else None)
            or (flur_p.get("landestheil") if flur_p else None)
            or "Ausland (Zwischengebiet)"
        )
        exclave_group = (
            (terr_p.get("exclave_group") if terr_p else None)
            or (flur_p.get("exclave_group") if flur_p else None)
            or ""
        )
        justizamt = (
            (ja_p.get("justizamt_1870") or ja_p.get("name") if ja_p else None)
            or (flur_p.get("justizamt_1870") if flur_p else None)
            or ""
        )
        geology_id = (
            (geo_p.get("unit_id") or geo_p.get("id") if geo_p else None)
            or (flur_p.get("geology_id") if flur_p else None)
            or (nearest_place.get("geology_id") if nearest_place else None)
            or ""
        )
        geology = (
            (geo_p.get("name_de") or geo_p.get("name") if geo_p else None)
            or (flur_p.get("geology_unit") if flur_p else None)
            or (nearest_place.get("geology_unit") if nearest_place else None)
            or ""
        )
        dialect_id = (
            (dial_p.get("zone_id") or dial_p.get("id") if dial_p else None)
            or (flur_p.get("dialect_id") if flur_p else None)
            or ""
        )
        dialect = (
            (dial_p.get("name_de") or dial_p.get("name") if dial_p else None)
            or (flur_p.get("dialect_zone") if flur_p else None)
            or (nearest_place.get("dialect_zone") if nearest_place else None)
            or ""
        )
        forest = (for_p.get("name_de") or for_p.get("name") or for_p.get("revier")) if for_p else ""
        landuse = (
            (flur_p.get("landuse_class") if flur_p else None)
            or (nearest_place.get("landuse", {}).get("dominant_use") if nearest_place else None)
            or ""
        )
        crops_list = (nearest_place.get("landuse", {}).get("arable_crops") if nearest_place else None) or []
        crops = ", ".join(crops_list[:3]) if isinstance(crops_list, list) else str(crops_list or "")

        points_out.append(
            {
                "km": round(km, 2),
                "lat": round(lat, 5),
                "lon": round(lon, 5),
                "elev_m": elev_m_val,
                "elev_fuss": elev_fuss_val,
                "in_reuss": bool(terr_p or flur_p),
                "landestheil": landestheil,
                "exclave_group": exclave_group,
                "justizamt": justizamt,
                "geology_id": geology_id,
                "geology": geology,
                "dialect_id": dialect_id,
                "dialect": dialect,
                "forest": forest,
                "landuse": landuse,
                "crops": crops,
                "nearest_place_id": nearest_pid,
                "nearest_place_name": nearest_name,
                "nearest_dist_km": nearest_dist,
                "label": raw.get("label") or "",
            }
        )

    # Assign clean landmark labels at closest approach for major anchor towns if not already labelled
    used_kms: list[float] = [p["km"] for p in points_out if p.get("label")]
    for anchor_id in ANCHOR_LANDMARK_IDS:
        pl = places.get(anchor_id)
        if not pl or pl.get("lat") is None or pl.get("lon") is None:
            continue
        best_i = None
        best_d = 6.0
        for i, pt_rec in enumerate(points_out):
            d = haversine_km(pt_rec["lat"], pt_rec["lon"], float(pl["lat"]), float(pl["lon"]))
            if d < best_d:
                best_d = d
                best_i = i
        if best_i is not None:
            km_cand = points_out[best_i]["km"]
            if all(abs(km_cand - uk) >= 4.2 for uk in used_kms):
                points_out[best_i]["label"] = pl["name"]
                points_out[best_i]["nearest_place_id"] = anchor_id
                points_out[best_i]["nearest_place_name"] = pl["name"]
                used_kms.append(km_cand)

    # Compress contiguous segments for geology and dialect ribbons
    def _compress_segments(field: str, id_field: str) -> list[dict[str, Any]]:
        segs: list[dict[str, Any]] = []
        for p in points_out:
            val = p.get(field) or ""
            vid = p.get(id_field) or val
            if not segs or segs[-1]["label"] != val:
                segs.append({"id": vid, "label": val, "km_start": p["km"], "km_end": p["km"]})
            else:
                segs[-1]["km_end"] = p["km"]
        return segs

    elevs = [p["elev_m"] for p in points_out if p["elev_m"] is not None]
    return {
        "title_de": "Nord–Süd-Profil: Elsterthal bis Frankenwald (ca. 80 km)",
        "title_en": "North–South Transect: Elster Valley to Franconian Forest (~80 km)",
        "length_km": round(points_out[-1]["km"], 1) if points_out else 0.0,
        "min_elev_m": min(elevs) if elevs else None,
        "max_elev_m": max(elevs) if elevs else None,
        "points": points_out,
        "geology_segments": _compress_segments("geology", "geology_id"),
        "dialect_segments": _compress_segments("dialect", "dialect_id"),
    }


def _stat_summary(xs: list[float], ys: list[float]) -> dict[str, Any]:
    n = len(xs)
    if n < 3 or len(set(xs)) < 2 or len(set(ys)) < 2:
        return {
            "n": n,
            "r": None,
            "p_value": None,
            "rho": None,
            "p_spearman": None,
            "slope": None,
            "intercept": None,
            "r_squared": None,
        }
    x_arr = np.asarray(xs, dtype=float)
    y_arr = np.asarray(ys, dtype=float)
    r, p_r = stats.pearsonr(x_arr, y_arr)
    rho, p_rho = stats.spearmanr(x_arr, y_arr)
    lr = stats.linregress(x_arr, y_arr)
    return {
        "n": n,
        "r": round(float(r), 4),
        "p_value": float(f"{p_r:.4g}"),
        "rho": round(float(rho), 4),
        "p_spearman": float(f"{p_rho:.4g}"),
        "slope": round(float(lr.slope), 6),
        "intercept": round(float(lr.intercept), 4),
        "r_squared": round(float(r * r), 4),
    }


def compute_correlations(
    places: dict[str, dict[str, Any]],
    fluren_fc: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    flur_by_pid: dict[str, dict[str, Any]] = {}
    if fluren_fc:
        for feat in fluren_fc.get("features", []):
            props = feat.get("properties") or {}
            pid = props.get("place_id")
            if pid:
                flur_by_pid[pid] = props

    # Candidate living settlements with verified elevation
    settlements: list[dict[str, Any]] = []
    for pid, pl in places.items():
        if pl.get("is_territory_summary") or pl.get("wuestung") or pid.startswith("nat-"):
            continue
        if pl.get("kind") in ("Landestheil", "Wüstung", "Berg", "Fluss", "Gewässer", "Schloss", "Kloster"):
            continue
        flur_p = flur_by_pid.get(pid, {})
        elev = pl.get("elevation_m")
        if elev is None:
            elev = flur_p.get("elevation_m")
        if elev is None:
            continue
        settlements.append({"pid": pid, "pl": pl, "flur": flur_p, "elev": float(elev)})

    correlations: list[dict[str, Any]] = []

    # 1. Elevation vs First Documentary Mention Year
    pts_mention = []
    for s in settlements:
        yr = s["pl"].get("first_mention_year") or s["flur"].get("first_mention_year")
        if yr is not None and 800 <= int(yr) <= 1870:
            pts_mention.append(
                {
                    "place_id": s["pid"],
                    "name": s["pl"]["name"],
                    "landestheil": s["pl"].get("landestheil", ""),
                    "x": round(s["elev"], 1),
                    "y": int(yr),
                    "toponym_layer": s["pl"].get("toponym_layer") or "",
                }
            )
    st_m = _stat_summary([p["x"] for p in pts_mention], [p["y"] for p in pts_mention])
    correlations.append(
        {
            "id": "elev_vs_first_mention",
            "title_de": "Höhenlage × Ersterwähnung (Besiedlungsgang)",
            "title_en": "Elevation × First Mention (Colonization Gradient)",
            "x_label_de": "Höhenlage (m ü. NN)",
            "x_label_en": "Elevation (m a.s.l.)",
            "y_label_de": "Ersterwähnung (Jahr)",
            "y_label_en": "First Mention (Year)",
            "note_de": "Prüft den mittelalterlichen Landesausbau von den fruchtbaren Tälern ins Gebirge.",
            "note_en": "Tests medieval upland colonization from fertile lowland valleys into the slate highlands.",
            **st_m,
            "points": pts_mention,
        }
    )

    # 2. Elevation vs 1867 Population (and density)
    pts_pop = []
    pts_dens = []
    for s in settlements:
        pop67 = (s["pl"].get("pop_series") or {}).get("1867")
        if pop67 is None:
            pop67 = s["flur"].get("inhabitants_1867")
        if pop67 is not None and float(pop67) > 0:
            pts_pop.append(
                {
                    "place_id": s["pid"],
                    "name": s["pl"]["name"],
                    "landestheil": s["pl"].get("landestheil", ""),
                    "x": round(s["elev"], 1),
                    "y": int(pop67),
                    "kind": s["pl"].get("kind", ""),
                }
            )
        dens = s["flur"].get("pop_density_km2")
        if dens is not None and float(dens) > 0:
            pts_dens.append(
                {
                    "place_id": s["pid"],
                    "name": s["pl"]["name"],
                    "landestheil": s["pl"].get("landestheil", ""),
                    "x": round(s["elev"], 1),
                    "y": round(float(dens), 1),
                    "inhabitants_1867": int(pop67) if pop67 else None,
                }
            )

    st_p = _stat_summary([p["x"] for p in pts_pop], [p["y"] for p in pts_pop])
    correlations.append(
        {
            "id": "elev_vs_pop_1867",
            "title_de": "Höhenlage × Einwohnerzahl 1867",
            "title_en": "Elevation × 1867 Population",
            "x_label_de": "Höhenlage (m ü. NN)",
            "x_label_en": "Elevation (m a.s.l.)",
            "y_label_de": "Einwohner 1867",
            "y_label_en": "Inhabitants (1867)",
            "note_de": "Ortsgrößenverteilung im Höhenprofil vom Elsterthal (Gera) bis zum Frankenwald.",
            "note_en": "Settlement population size across the elevation gradient from the Elster valley to the Franconian Forest.",
            **st_p,
            "points": pts_pop,
        }
    )

    st_d = _stat_summary([p["x"] for p in pts_dens], [p["y"] for p in pts_dens])
    correlations.append(
        {
            "id": "elev_vs_pop_density",
            "title_de": "Höhenlage × Bevölkerungsdichte 1867",
            "title_en": "Elevation × 1867 Population Density",
            "x_label_de": "Höhenlage (m ü. NN)",
            "x_label_en": "Elevation (m a.s.l.)",
            "y_label_de": "Dichte (Einw./km² Flur)",
            "y_label_en": "Density (Inhab./km² Flur)",
            "note_de": "Bezieht die Volkszählung 1867 auf die rekonstruierte historische Dorf-Flurfläche.",
            "note_en": "Relates 1867 census totals to reconstructed 1870 historical village Flur area.",
            **st_d,
            "points": pts_dens,
        }
    )

    # 3. Elevation vs 1647–1867 Population Growth (%)
    pts_growth = []
    for s in settlements:
        gr = s["pl"].get("pop_growth_pct")
        if gr is None:
            gr = s["flur"].get("pop_growth_pct")
        if gr is not None:
            pts_growth.append(
                {
                    "place_id": s["pid"],
                    "name": s["pl"]["name"],
                    "landestheil": s["pl"].get("landestheil", ""),
                    "x": round(s["elev"], 1),
                    "y": round(float(gr), 1),
                    "pop_1647": (s["pl"].get("pop_series") or {}).get("1647"),
                    "pop_1867": (s["pl"].get("pop_series") or {}).get("1867"),
                }
            )
    st_g = _stat_summary([p["x"] for p in pts_growth], [p["y"] for p in pts_growth])
    correlations.append(
        {
            "id": "elev_vs_pop_growth",
            "title_de": "Höhenlage × Bevölkerungswachstum 1647–1867",
            "title_en": "Elevation × 1647–1867 Population Growth",
            "x_label_de": "Höhenlage (m ü. NN)",
            "x_label_en": "Elevation (m a.s.l.)",
            "y_label_de": "Wachstum 1647–1867 (%)",
            "y_label_en": "Growth 1647–1867 (%)",
            "note_de": "Vergleicht die 220-jährige Bevölkerungsdynamik seit der Landestheilung 1647 nach Höhenstufe.",
            "note_en": "Compares 220-year demographic expansion since the 1647 territorial partition across elevation zones.",
            **st_g,
            "points": pts_growth,
        }
    )

    # 4. Elevation vs Toponymic Settlement Layer (Slavic vs German Old vs German Clearing)
    pts_topo = []
    topo_groups: dict[str, list[float]] = defaultdict(list)
    for s in settlements:
        tl = s["pl"].get("toponym_layer") or s["flur"].get("toponym_layer")
        if tl in TOPONYM_RANK:
            topo_groups[tl].append(s["elev"])
            pts_topo.append(
                {
                    "place_id": s["pid"],
                    "name": s["pl"]["name"],
                    "landestheil": s["pl"].get("landestheil", ""),
                    "x": round(s["elev"], 1),
                    "y": TOPONYM_RANK[tl],
                    "group": tl,
                    "group_de": TOPONYM_LABELS[tl][0],
                    "group_en": TOPONYM_LABELS[tl][1],
                }
            )
    st_t = _stat_summary([p["x"] for p in pts_topo], [p["y"] for p in pts_topo])
    group_stats = []
    for key in ("slavic", "german_old", "german_clearing"):
        vals = topo_groups.get(key, [])
        group_stats.append(
            {
                "id": key,
                "rank": TOPONYM_RANK[key],
                "label_de": TOPONYM_LABELS[key][0],
                "label_en": TOPONYM_LABELS[key][1],
                "count": len(vals),
                "mean_elev_m": round(float(np.mean(vals)), 1) if vals else None,
                "median_elev_m": round(float(np.median(vals)), 1) if vals else None,
                "min_elev_m": round(float(min(vals)), 1) if vals else None,
                "max_elev_m": round(float(max(vals)), 1) if vals else None,
            }
        )
    kw_p = None
    non_empty = [topo_groups[k] for k in ("slavic", "german_old", "german_clearing") if len(topo_groups[k]) >= 2]
    if len(non_empty) >= 2:
        try:
            _h, kw_pval = stats.kruskal(*non_empty)
            kw_p = float(f"{kw_pval:.4g}")
        except Exception:
            kw_p = None

    correlations.append(
        {
            "id": "elev_vs_toponym",
            "title_de": "Höhenlage × Ortsnamen-Schicht (Slawisch / Deutsch / Rodung)",
            "title_en": "Elevation × Toponymic Layer (Slavic / Old German / Clearing)",
            "x_label_de": "Höhenlage (m ü. NN)",
            "x_label_en": "Elevation (m a.s.l.)",
            "y_label_de": "Namensschicht (1 Slaw. · 2 Altdt. · 3 Rodung)".replace(" · ", " / "),
            "y_label_en": "Toponym Layer (1 Slavic / 2 Old German / 3 Clearing)",
            "note_de": "Testet die Höhenstufung slawischer Altsiedlungen gegenüber mittelalterlichen Rodungsdörfern (-grün, -reuth).",
            "note_en": "Tests elevation stratification of Slavic lowland settlements versus medieval clearing villages (-grün, -reuth).",
            **st_t,
            "kruskal_p": kw_p,
            "group_stats": group_stats,
            "points": pts_topo,
        }
    )

    # 5. Elevation vs Livestock / Industry Profile
    pts_lstock = []
    for s in settlements:
        lstock = s["flur"].get("livestock_total")
        pop67 = (s["pl"].get("pop_series") or {}).get("1867") or s["flur"].get("inhabitants_1867")
        if lstock is not None and float(lstock) > 0 and pop67 and float(pop67) > 0:
            per_100 = round(float(lstock) * 100.0 / float(pop67), 1)
            pts_lstock.append(
                {
                    "place_id": s["pid"],
                    "name": s["pl"]["name"],
                    "landestheil": s["pl"].get("landestheil", ""),
                    "x": round(s["elev"], 1),
                    "y": per_100,
                    "livestock_total": int(lstock),
                    "has_mining": bool(s["flur"].get("has_mining")),
                    "has_industry": bool(s["flur"].get("has_industry")),
                }
            )
    if len(pts_lstock) >= 3:
        st_l = _stat_summary([p["x"] for p in pts_lstock], [p["y"] for p in pts_lstock])
        correlations.append(
            {
                "id": "elev_vs_livestock",
                "title_de": "Höhenlage × Viehbestand je 100 Einwohner (1867)",
                "title_en": "Elevation × Livestock per 100 Inhabitants (1867)",
                "x_label_de": "Höhenlage (m ü. NN)",
                "x_label_en": "Elevation (m a.s.l.)",
                "y_label_de": "Viehbestand je 100 Einw.",
                "y_label_en": "Livestock per 100 Inhab.",
                "note_de": "Unterländische Guts- und Schäfereidörfer (Merinoschafe, z. B. Bieblach) erreichen teils höhere Viehdichten je 100 Einw. als gewerbliche Schiefer- und Weberorte des Frankenwaldes.",
                "note_en": "Lowland manor and Merino-sheep villages (e.g. Bieblach) often exceed upland slate-quarry and weaving villages in livestock per 100 inhabitants.",
                **st_l,
                "points": pts_lstock,
            }
        )
    else:
        # Fallback using combined economy activity index (mining + industry + mills) if livestock per village not yet loaded
        pts_econ = []
        for s in settlements:
            econ = s["pl"].get("economy") or {}
            score = (
                len(econ.get("mining") or [])
                + len(econ.get("industry") or [])
                + int(econ.get("mills") or 0)
            )
            if score > 0:
                pts_econ.append(
                    {
                        "place_id": s["pid"],
                        "name": s["pl"]["name"],
                        "landestheil": s["pl"].get("landestheil", ""),
                        "x": round(s["elev"], 1),
                        "y": score,
                    }
                )
        st_e = _stat_summary([p["x"] for p in pts_econ], [p["y"] for p in pts_econ])
        correlations.append(
            {
                "id": "elev_vs_economy",
                "title_de": "Höhenlage × Bergbau-, Mühlen- & Gewerbedichte",
                "title_en": "Elevation × Mining, Mills & Industry Profile",
                "x_label_de": "Höhenlage (m ü. NN)",
                "x_label_en": "Elevation (m a.s.l.)",
                "y_label_de": "Wirtschaftsbelege (Bergbau/Mühlen/Gewerbe)",
                "y_label_en": "Economic Features (Mining/Mills/Industry)",
                "note_de": "Verteilung von Bergbau, Hammerwerken, Mühlen und Fabriken im Höhenprofil.",
                "note_en": "Distribution of mining, hammer mills, water mills, and manufactures across elevation.",
                **st_e,
                "points": pts_econ,
            }
        )

    return correlations


def compute_territorial_matrix(
    places: dict[str, dict[str, Any]],
    fluren_fc: dict[str, Any] | None,
    point_layers: dict[str, list[dict[str, Any]]],
    forests_fc: dict[str, Any] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    flur_by_pid: dict[str, dict[str, Any]] = {}
    if fluren_fc:
        for feat in fluren_fc.get("features", []):
            props = feat.get("properties") or {}
            if props.get("place_id"):
                flur_by_pid[props["place_id"]] = props

    # Map forest area/count to landestheil and justizamt
    forest_by_lt: dict[str, dict[str, float]] = defaultdict(lambda: {"count": 0, "ha": 0.0})
    if forests_fc:
        for feat in forests_fc.get("features", []):
            props = feat.get("properties") or {}
            lt = props.get("landestheil") or ""
            ha = props.get("area_ha")
            if ha is None and props.get("area_morgen") is not None:
                ha = float(props["area_morgen"]) * MORGEN_TO_HA
            if ha is None and props.get("area_km2") is not None:
                ha = float(props["area_km2"]) * 100.0
            if lt:
                forest_by_lt[lt]["count"] += 1
                forest_by_lt[lt]["ha"] += float(ha or 0.0)

    def _aggregate_group(group_key: str, ordered_names: list[str]) -> list[dict[str, Any]]:
        buckets: dict[str, list[tuple[str, dict[str, Any], dict[str, Any]]]] = defaultdict(list)
        for pid, pl in places.items():
            if pl.get("is_territory_summary") or pl.get("wuestung"):
                continue
            if pl.get("kind") in ("Landestheil", "Wüstung", "Berg", "Fluss", "Gewässer"):
                continue
            flur_p = flur_by_pid.get(pid, {})
            val = pl.get(group_key) or flur_p.get(group_key) or flur_p.get(f"{group_key}_1870")
            if not val:
                continue
            buckets[str(val)].append((pid, pl, flur_p))

        # Order known keys first, then alphabetical remainder
        keys = [k for k in ordered_names if k in buckets] + sorted(k for k in buckets if k not in ordered_names)

        # Count point layers per group
        layer_counts: dict[str, Counter[str]] = defaultdict(Counter)
        for lname, items in point_layers.items():
            for item in items:
                gval = None
                pid = item.get("place_id")
                if pid and pid in places:
                    gval = places[pid].get(group_key)
                if not gval and group_key == "landestheil":
                    gval = item.get("landestheil")
                if gval:
                    layer_counts[str(gval)][lname] += 1

        rows: list[dict[str, Any]] = []
        for gname in keys:
            members = buckets[gname]
            elevs = []
            area_km2 = 0.0
            pop_1647 = 0
            pop_1794 = 0
            pop_1834 = 0
            pop_1867 = 0
            pop_1647_matched = 0
            pop_1867_matched = 0
            houses_1867 = 0
            flur_morgen = 0.0
            livestock_total = 0
            cattle_total = 0
            sheep_total = 0
            horses_total = 0
            mills_total = 0
            mining_places = 0
            industry_places = 0
            churches = 0
            schools = 0
            mention_years = []
            topo_counts: Counter[str] = Counter()
            geo_counts: Counter[str] = Counter()
            dial_counts: Counter[str] = Counter()
            lu_counts: Counter[str] = Counter()
            events_total = 0
            wuestungen_total = 0
            parishes_set: set[str] = set()

            for pid, pl, fp in members:
                ev = pl.get("elevation_m") if pl.get("elevation_m") is not None else fp.get("elevation_m")
                if ev is not None:
                    elevs.append(float(ev))
                if fp.get("area_km2"):
                    area_km2 += float(fp["area_km2"])
                ps = pl.get("pop_series") or {}
                p67 = ps.get("1867") if ps.get("1867") is not None else fp.get("inhabitants_1867")
                p47 = ps.get("1647") if ps.get("1647") is not None else fp.get("pop_1647")
                p94 = ps.get("1794") if ps.get("1794") is not None else fp.get("pop_1794")
                p34 = ps.get("1834") if ps.get("1834") is not None else fp.get("pop_1834")
                if p47:
                    pop_1647 += int(p47)
                if p94:
                    pop_1794 += int(p94)
                if p34:
                    pop_1834 += int(p34)
                if p67:
                    pop_1867 += int(p67)
                if p47 and p67 and int(p47) > 0:
                    pop_1647_matched += int(p47)
                    pop_1867_matched += int(p67)
                h67 = pl.get("houses_1867") if pl.get("houses_1867") is not None else fp.get("houses_1867")
                if h67:
                    houses_1867 += int(h67)

                lu = pl.get("landuse") or {}
                fm = lu.get("flur_morgen") if lu.get("flur_morgen") is not None else fp.get("flur_morgen")
                if fm:
                    flur_morgen += float(fm)
                if fp.get("landuse_class"):
                    lu_counts[str(fp["landuse_class"])] += 1

                ls = lu.get("livestock") or {}
                ltot = fp.get("livestock_total") or ls.get("total")
                if ltot:
                    livestock_total += int(ltot)
                cattle_total += int(ls.get("cattle") or ls.get("rinder") or 0)
                sheep_total += int(ls.get("sheep") or ls.get("schafe") or 0)
                horses_total += int(ls.get("horses") or ls.get("pferde") or 0)

                econ = pl.get("economy") or {}
                mills_total += int(fp.get("mills_count") or econ.get("mills") or 0)
                if fp.get("has_mining") or econ.get("mining"):
                    mining_places += 1
                if fp.get("has_industry") or econ.get("industry"):
                    industry_places += 1

                soc = pl.get("society") or {}
                if fp.get("has_church") or soc.get("church"):
                    churches += 1
                if fp.get("has_school") or soc.get("school"):
                    schools += 1

                my = pl.get("first_mention_year") or fp.get("first_mention_year")
                if my:
                    mention_years.append(int(my))
                tl = pl.get("toponym_layer") or fp.get("toponym_layer")
                if tl:
                    topo_counts[str(tl)] += 1
                gu = pl.get("geology_unit") or fp.get("geology_unit")
                if gu:
                    geo_counts[str(gu)] += 1
                dz = pl.get("dialect_zone") or fp.get("dialect_zone")
                if dz:
                    dial_counts[str(dz)] += 1
                par = pl.get("parochie") or fp.get("parochie_1870")
                if par:
                    parishes_set.add(str(par))

                events_total += int(fp.get("events_count") or len(pl.get("events") or []))
                wuestungen_total += int(fp.get("wuestung_count") or 0)

            growth_pct = (
                round((pop_1867_matched - pop_1647_matched) * 100.0 / pop_1647_matched, 1)
                if pop_1647_matched > 0
                else None
            )
            density = round(pop_1867 / area_km2, 1) if area_km2 > 0 and pop_1867 > 0 else None
            topo_known = sum(topo_counts[k] for k in ("slavic", "german_old", "german_clearing"))
            slavic_pct = round(topo_counts["slavic"] * 100.0 / topo_known, 1) if topo_known > 0 else None
            clearing_pct = round(topo_counts["german_clearing"] * 100.0 / topo_known, 1) if topo_known > 0 else None

            lc = layer_counts.get(gname, Counter())
            mining_total = max(mining_places, int(lc.get("mining_hammers", 0)))
            industry_total = max(industry_places, int(lc.get("industry_mills", 0)))
            mean_elev = round(float(np.mean(elevs)), 1) if elevs else None
            rows.append(
                {
                    "id": gname.lower().replace(" ", "-"),
                    "name": gname,
                    "places_count": len(members),
                    "villages_count": len(members),
                    "parishes_count": len(parishes_set),
                    "area_km2": round(area_km2, 2),
                    "mean_elevation_m": mean_elev,
                    "mean_elev_m": mean_elev,
                    "min_elev_m": round(float(min(elevs)), 1) if elevs else None,
                    "max_elev_m": round(float(max(elevs)), 1) if elevs else None,
                    "dominant_geology": geo_counts.most_common(1)[0][0] if geo_counts else "",
                    "dominant_dialect": dial_counts.most_common(1)[0][0] if dial_counts else "",
                    "dominant_landuse": lu_counts.most_common(1)[0][0] if lu_counts else "",
                    "forest_tracts": int(forest_by_lt[gname]["count"]) if group_key == "landestheil" else 0,
                    "forest_area_ha": round(forest_by_lt[gname]["ha"], 1) if group_key == "landestheil" else None,
                    "flur_morgen": round(flur_morgen, 1) if flur_morgen > 0 else None,
                    "pop_1647": pop_1647 or None,
                    "pop_1794": pop_1794 or None,
                    "pop_1834": pop_1834 or None,
                    "pop_1867": pop_1867,
                    "inhabitants_1867": pop_1867,
                    "pop_growth_pct": growth_pct,
                    "pop_density_km2": density,
                    "houses_1867": houses_1867,
                    "livestock_total": livestock_total or None,
                    "cattle_total": cattle_total or None,
                    "sheep_total": sheep_total or None,
                    "horses_total": horses_total or None,
                    "mining_count": mining_total,
                    "mining_sites": mining_total,
                    "industry_count": industry_total,
                    "industry_sites": industry_total,
                    "economy_count": mining_total + industry_total,
                    "mills_total": mills_total,
                    "churches_count": churches,
                    "schools_count": schools,
                    "institutions_count": churches + schools,
                    "earliest_mention_year": min(mention_years) if mention_years else None,
                    "median_mention_year": int(np.median(mention_years)) if mention_years else None,
                    "slavic_count": int(topo_counts["slavic"]),
                    "german_old_count": int(topo_counts["german_old"]),
                    "german_clearing_count": int(topo_counts["german_clearing"]),
                    "slavic_share_pct": slavic_pct,
                    "clearing_share_pct": clearing_pct,
                    "wuestungen_count": max(wuestungen_total, int(lc.get("wuestungen_sagen", 0))),
                    "events_count": max(events_total, int(lc.get("historical_events", 0))),
                }
            )
        return rows

    return {
        "by_landestheil": _aggregate_group("landestheil", LANDESTHEIL_ORDER),
        "by_justizamt": _aggregate_group("justizamt", JUSTIZAMT_ORDER),
    }
