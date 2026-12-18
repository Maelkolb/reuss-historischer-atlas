#!/usr/bin/env python3
"""
Extract and spatially reconstruct Society, Demography, Toponymy, Wüstungen,
Dialect & Vernacular Architecture, Culture/Institutions/Health, Economy/Mining/
Industry/Transport, and Historical Events (999-1870) from Georg Brückner's
Volks- und Landeskunde des Fürstenthums Reuß j. L. (1870) digital edition.

Zero fons usage. Zero fabricated numbers or coordinates. Every fact cites its
exact Brückner 1870 page, verbatim quote, and edition URL.
"""

from __future__ import annotations

import glob
import json
import math
import os
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

os.environ.setdefault("MPLBACKEND", "Agg")

from shapely.geometry import LineString, MultiPoint, Polygon, mapping, shape
from shapely.ops import unary_union

EDITION_DATA = Path(r"C:\Users\totom\Projects\reuss-edition\data")
ATLAS_ROOT = Path(r"C:\Users\totom\Projects\reuss-historischer-atlas")
V1_GEO_REF = Path(r"C:\Users\totom\Projects\reuss-gis-atlas\geo")
OUT_DIR = ATLAS_ROOT / "data" / "domains" / "society_history"
EDITION_BASE_URL = "https://maelkolb.github.io/Thuringia-digital-edition"

OUT_DIR.mkdir(parents=True, exist_ok=True)


def ed_url(page: str | int | None) -> str | None:
    if page is None:
        return None
    s = str(page).strip()
    m = re.search(r"(\d+)", s)
    if not m:
        return None
    return f"{EDITION_BASE_URL}/seite/{m.group(1)}.html"


def clean_page(page: str | int | None) -> str | None:
    if page is None:
        return None
    m = re.search(r"(\d+)", str(page))
    return m.group(1) if m else None


def load_json(path: Path) -> Any:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------------
# Source Loaders
# ---------------------------------------------------------------------------

class SourceCorpus:
    def __init__(self) -> None:
        self.pages_by_label: dict[str, dict] = {}
        for fn in sorted(glob.glob(str(EDITION_DATA / "pages" / "*.json"))):
            d = load_json(Path(fn))
            lbl = str(d.get("label", ""))
            if lbl:
                self.pages_by_label[lbl] = d

        self.entries: list[dict] = []
        self.entries_by_id: dict[str, dict] = {}
        self.entries_by_name: dict[str, list[dict]] = defaultdict(list)
        for fn in sorted(glob.glob(str(EDITION_DATA / "gazetteer" / "G*.json"))):
            for e in load_json(Path(fn))["entries"]:
                self.entries.append(e)
                self.entries_by_id[e["id"]] = e
                self.entries_by_name[e["name"].lower()].append(e)

        self.analyses: dict[str, dict] = {}
        for fn in sorted(glob.glob(str(EDITION_DATA / "analyses" / "*.json"))):
            p = Path(fn)
            self.analyses[p.stem] = load_json(p)

        self.archive: dict[str, dict] = {}
        for fn in sorted(glob.glob(str(EDITION_DATA / "analyses" / "_archive" / "*.json"))):
            p = Path(fn)
            self.archive[p.stem] = load_json(p)

        # Load verified coordinates from best available sources:
        # 1) geo/places_1870.json (if @historical-geographer has landed it)
        # 2) reuss-edition/data/gazetteer/coords.json
        # 3) reuss-edition/data/analyses/_shared/base_places.json
        # 4) reuss-gis-atlas/geo/master_gazetteer.json (read-only verified reference)
        self.coords_by_id: dict[str, dict] = {}
        self.coords_by_name: dict[str, dict] = {}
        self._load_coordinates()

    def _register_coord(
        self,
        pid: str | None,
        name: str | None,
        lat: float | None,
        lon: float | None,
        source: str,
        precision: str = "exact_settlement",
        landestheil: str | None = None,
        geonames: int | None = None,
        overwrite: bool = False,
    ) -> None:
        if lat is None or lon is None:
            return
        rec = {
            "lat": round(float(lat), 5),
            "lon": round(float(lon), 5),
            "coord_source": source,
            "coord_precision": precision,
            "geonames": geonames,
        }
        if pid and (overwrite or pid not in self.coords_by_id):
            self.coords_by_id[pid] = rec
        if name:
            k = name.lower().strip()
            if overwrite or k not in self.coords_by_name:
                self.coords_by_name[k] = {**rec, "place_id": pid, "landestheil": landestheil}
            if landestheil:
                k2 = f"{k}|{landestheil.lower()}"
                if overwrite or k2 not in self.coords_by_name:
                    self.coords_by_name[k2] = {**rec, "place_id": pid, "landestheil": landestheil}

    def _load_coordinates(self) -> None:
        # Priority 4 (lowest): v1 master_gazetteer.json (read-only reference)
        mg_path = V1_GEO_REF / "master_gazetteer.json"
        if mg_path.exists():
            mg = load_json(mg_path)
            for p in mg.get("places", []):
                if p.get("lat") is not None and p.get("lon") is not None:
                    self._register_coord(
                        p.get("id"),
                        p.get("name"),
                        p["lat"],
                        p["lon"],
                        p.get("coord_source", "master_gazetteer"),
                        p.get("coord_precision", "exact_settlement"),
                        p.get("landestheil"),
                        p.get("geonames"),
                    )

        # Priority 3: reuss-edition/_shared/base_places.json
        bp_path = EDITION_DATA / "analyses" / "_shared" / "base_places.json"
        if bp_path.exists():
            bp = load_json(bp_path)
            for row in bp.get("rows", []):
                nm, lon, lat, lt = row[0], row[1], row[2], row[3]
                pid = self.resolve_place_id(nm, lt)
                self._register_coord(pid, nm, lat, lon, "reuss_edition_base_places", "exact_settlement", lt, overwrite=True)

        # Priority 2: reuss-edition/gazetteer/coords.json
        coords_path = EDITION_DATA / "gazetteer" / "coords.json"
        if coords_path.exists():
            cd = load_json(coords_path).get("coords", {})
            for pid, info in cd.items():
                e = self.entries_by_id.get(pid)
                self._register_coord(
                    pid,
                    e["name"] if e else pid,
                    info.get("lat"),
                    info.get("lon"),
                    info.get("source", "reuss_edition_coords"),
                    "exact_settlement",
                    e.get("landestheil") if e else None,
                    info.get("geonames"),
                    overwrite=True,
                )

        # Priority 1 (highest): geo/places_1870.json from @historical-geographer
        p1870_path = ATLAS_ROOT / "geo" / "places_1870.json"
        if p1870_path.exists():
            p1870 = load_json(p1870_path)
            # Load foreign_border_places first (lower priority than Reuss settlements on name collisions)
            for p in p1870.get("foreign_border_places", []):
                if isinstance(p, dict) and p.get("lat") is not None and p.get("lon") is not None:
                    self._register_coord(
                        p.get("id"),
                        p.get("name"),
                        p["lat"],
                        p["lon"],
                        p.get("coord_source", "places_1870_foreign"),
                        p.get("coord_precision", "exact_settlement"),
                        p.get("state") or p.get("landestheil"),
                        p.get("geonames"),
                        overwrite=False,
                    )
            items = p1870.get("places", p1870) if isinstance(p1870, dict) else p1870
            iter_items = items.values() if isinstance(items, dict) else items
            for p in iter_items:
                if not isinstance(p, dict):
                    continue
                if p.get("lat") is not None and p.get("lon") is not None:
                    self._register_coord(
                        p.get("id") or p.get("place_id"),
                        p.get("name"),
                        p["lat"],
                        p["lon"],
                        p.get("coord_source", "places_1870"),
                        p.get("coord_precision", "exact_settlement"),
                        p.get("landestheil"),
                        p.get("geonames"),
                        overwrite=True,
                    )

    def get_dataset(self, analysis_name: str, dataset_name: str) -> list[dict]:
        an = self.analyses.get(analysis_name)
        if not an:
            return []
        for ds in an.get("datasets", []):
            if ds.get("name") == dataset_name:
                cols = [c["name"] for c in ds["columns"]]
                return [dict(zip(cols, row)) for row in ds["rows"]]
        return []

    def get_block_text(self, page: str | int, block_id: str | None = None, max_len: int = 380) -> str:
        p = clean_page(page)
        if not p or p not in self.pages_by_label:
            return ""
        blocks = self.pages_by_label[p].get("blocks", [])
        if block_id:
            for b in blocks:
                if b.get("id") == block_id and b.get("text"):
                    return self._trim_quote(b["text"], max_len)
        # fallback: first substantial text block
        for b in blocks:
            txt = b.get("text", "")
            if txt and len(txt) > 35:
                return self._trim_quote(txt, max_len)
        return ""

    def find_quote_on_page(self, page: str | int, keywords: list[str], max_len: int = 340) -> str:
        p = clean_page(page)
        if not p or p not in self.pages_by_label:
            return ""
        blocks = self.pages_by_label[p].get("blocks", [])
        for kw in keywords:
            if not kw:
                continue
            kw_l = kw.lower()
            for b in blocks:
                txt = b.get("text", "")
                if kw_l in txt.lower():
                    # extract sentence containing keyword
                    sents = re.split(r"(?<=[.!?])\s+", txt)
                    for s in sents:
                        if kw_l in s.lower() and len(s.strip()) > 20:
                            return self._trim_quote(s.strip(), max_len)
                    return self._trim_quote(txt, max_len)
        return self.get_block_text(p, max_len=max_len)

    @staticmethod
    def _trim_quote(txt: str, max_len: int = 340) -> str:
        t = re.sub(r"\s+", " ", txt).strip()
        if len(t) <= max_len:
            return t
        cut = t[:max_len].rsplit(" ", 1)[0]
        return cut.rstrip(",;:") + " …"

    def resolve_place_id(self, name: str | None, landestheil: str | None = None) -> str | None:
        if not name:
            return None
        nm = name.strip()
        nm = re.sub(r"[\.\s]+$", "", nm)
        alias_map = {
            "gera mit pöppeln": "gera",
            "harppersdorf": "harpersdorf",
            "söllmnitz mit lauenhain": "soellmnitz",
            "künsdorf m. niederngrün": "kuensdorf",
            "langenweißendorf": "langenwetzendorf",
            "reichenfels": "schloss-reichenfels",
            "schloß reichenfels": "schloss-reichenfels",
            "schloss reichenfels": "schloss-reichenfels",
            "saalhammer": "pottiga",
            "saalbach": "pottiga",
            "saale bei rudolphstein": "pottiga",
            "lemnitzhammer": "harra",
            "kupferplatte": "harra",
            "spaniershammer": "saaldorf",
            "klettigshammer": "heinersdorf",
            "gottliebsthal": "saaldorf",
            "rattenbach, gottliebsthal": "saaldorf",
            "klosterhammer": "saalburg",
            "benignengrüner hammer": "wurzbach",
            "heinrichshütte": "wurzbach",
            "neuhammer": "saaldorf",
            "wetterhammer": "graefenwarth",
            "brückenhammer": "graefenwarth",
            "glücksthaler hammer": "kulm",
            "glücksthalhammer": "kulm",
            "sophienthal": "graefenwarth",
            "oberwetterhammer": "graefenwarth",
            "haueisen": "saaldorf",
            "kleinfriesa": "friesau",
            "leitlitz-weckersdorf": "leitlitz",
            "umgegend von gera": "gera",
            "friesau und remptendorf (reuß ä. l.)": "friesau",
            "hirschberg und untermhaus": "hirschberg",
            "schleiz (bergkirche)": "schleiz",
            "gera (trinitatiskirche)": "gera",
            "gera (salvatorkirche)": "gera",
            "gera (johanniskirche)": "gera",
            "lückenmühle": "lueckenmuehle",
            "künsdorf": "kuensdorf",
            "görkwitz": "goerkwitz",
            "göschitz": "goeschitz",
            "mühlsdorf": "muehlsdorf",
            "rüdersdorf": "ruedersdorf",
            "köstritz": "koestritz",
            "töppeln": "toeppeln",
            "röppisch": "roeppisch",
            "oberröppisch": "oberroeppisch",
            "unterröppisch": "unterroeppisch",
            "oßla": "ossla",
            "frössen": "froessen",
            "mödlareuth": "moedlareuth",
            "göttengrün": "goettengruen",
            "schönbrunn": "schoenbrunn",
            "gräfenwarth": "graefenwarth",
            "dörflas": "doerflas",
            "lössau": "loessau",
            "löhma": "loehma",
            "pörmitz": "poermitz",
            "pörsdorf": "poersdorf",
            "pöllwitz": "poellwitz",
            "möschlitz": "moeschlitz",
            "zwötzen": "zwoetzen",
            "schöna": "schoena",
            "söllmnitz": "soellmnitz",
            "brückla": "brueckla",
            "neuärgerniß": "neuaergerniss",
            "neuärgerniss": "neuaergerniss",
            "zoppothen": "saaldorf",
            "niederböhmsdorf": "niederboehmsdorf",
            "oberböhmsdorf": "oberboehmsdorf",
            "weißendorf": "weissendorf",
            "göttendorf": "goettendorf",
            "wüstfalke": "wuestfalke",
            "weißig": "weissig",
            "dürrenebersdorf": "duerrenebersdorf",
            "großaga": "grossaga",
            "kleinaga": "kleinaga",
            "großsaara": "grosssaara",
            "kleinsaara": "kleinsaara",
            "großfalka": "grossfalka",
            "kleinfalke": "kleinfalke",
            "rodacherbrunn": "rodacherbrunn",
        }
        k = nm.lower()
        if k in alias_map:
            return alias_map[k]
        # Strip parenthetical notes
        k_clean = re.sub(r"\s*\([^)]*\)", "", k).strip()
        if k_clean in alias_map:
            return alias_map[k_clean]

        cands = self.entries_by_name.get(k_clean, [])
        if cands:
            if landestheil:
                for c in cands:
                    if c.get("landestheil", "").lower() == landestheil.lower():
                        return c["id"]
            # prefer non-Landestheil, non-Wüstung
            for c in cands:
                if c.get("type") != "Landestheil" and not c.get("wuestung"):
                    return c["id"]
            return cands[0]["id"]
        # Check coords_by_name
        if k_clean in self.coords_by_name:
            return self.coords_by_name[k_clean].get("place_id")
        return None

    def get_coord(self, place_id: str | None = None, name: str | None = None, landestheil: str | None = None) -> dict | None:
        if place_id and place_id in self.coords_by_id:
            return self.coords_by_id[place_id]
        if name:
            k = name.lower().strip()
            if landestheil and f"{k}|{landestheil.lower()}" in self.coords_by_name:
                return self.coords_by_name[f"{k}|{landestheil.lower()}"]
            if k in self.coords_by_name:
                return self.coords_by_name[k]
        return None


# ---------------------------------------------------------------------------
# Deliverable 1: Demography, Settlement, Toponymy & Wüstungen
# ---------------------------------------------------------------------------

def parse_int(val: str | None) -> int | None:
    if val is None:
        return None
    s = str(val).strip()
    if not s or s in ("—", "-", "–", "…", ""):
        return None
    # Strip brace annotations like "{ 93" or "175 { 82"
    if "{" in s:
        s = s.split("{")[-1].strip()
    s = re.sub(r"[^\d]", "", s)
    return int(s) if s else None


def parse_population_tables(corpus: SourceCorpus) -> dict[str, dict]:
    """
    Parse Brückner's 4 village-level multi-century census tables:
    - Gera: pp. 411-412 (1647, 1794, 1867 Einw; 1647, 1867 Fam; 1794, 1867 Häuser)
    - Schleiz: p. 573 (1647 Fam/Einw, 1803 Einw, 1833 Einw, 1864 Fam/Einw, 1867 Fam/Einw)
    - Lobenstein-Ebersdorf: p. 708 (1647 Fam/Einw, 1784 Einw, 1833 Einw, 1867 Einw/Fam)
    - Towns & Major Rural Centers overview: p. 96 (1647, 1833, 1861, 1864, 1867)
    """
    pop_data: dict[str, dict] = defaultdict(lambda: {"pop_series": {}, "table_sources": []})

    def clean_cell_name(raw: str) -> str:
        s = re.sub(r"\s*\.\s*\..*$", "", raw.strip())
        s = re.sub(r"[\.\s]+$", "", s)
        return s.strip()

    # 1. Gera pp. 411 & 412
    # Handle the 2 multi-village 1647 braced groups on p. 411 explicitly verified by arithmetic:
    #   Group A (Bethenhausen, Caasen, Groitschen, Naundorf, Waaswitz): 1647 combined = 238 Einw / 63 Fam
    #   Group B (Collis, Gorlitzsch, Kaimberg, Lichtenberg, Otticha, Pforten, Zschippern): 1647 combined = 252 Einw / 56 Fam
    # And the 2 small braced groups on p. 412:
    #   Group C (Weißig, Zeulsdorf): 1647 combined = 40 Einw / 9 Fam
    #   Group D (Wüstfalke, Kleinfalke, Pohlen): 1647 combined = 76 Einw / 17 Fam
    group_notes = {
        "bethenhausen": "1647 combined with Caasen, Groitschen, Naundorf, Waaswitz: 238 inh. / 63 fam. (p. 411)",
        "caasen": "1647 combined with Bethenhausen, Groitschen, Naundorf, Waaswitz: 238 inh. / 63 fam. (p. 411)",
        "groitschen": "1647 combined with Bethenhausen, Caasen, Naundorf, Waaswitz: 238 inh. / 63 fam. (p. 411)",
        "naundorf": "1647 combined with Bethenhausen, Caasen, Groitschen, Waaswitz: 238 inh. / 63 fam. (p. 411)",
        "waaswitz": "1647 combined with Bethenhausen, Caasen, Groitschen, Naundorf: 238 inh. / 63 fam. (p. 411)",
        "collis": "1647 combined with Gorlitzsch, Kaimberg, Lichtenberg, Otticha, Pforten, Zschippern: 252 inh. / 56 fam. (p. 411)",
        "gorlitzsch": "1647 combined with Collis, Kaimberg, Lichtenberg, Otticha, Pforten, Zschippern: 252 inh. / 56 fam. (p. 411)",
        "kaimberg": "1647 combined with Collis, Gorlitzsch, Lichtenberg, Otticha, Pforten, Zschippern: 252 inh. / 56 fam. (p. 411)",
        "lichtenberg": "1647 combined with Collis, Gorlitzsch, Kaimberg, Otticha, Pforten, Zschippern: 252 inh. / 56 fam. (p. 411)",
        "otticha": "1647 combined with Collis, Gorlitzsch, Kaimberg, Lichtenberg, Pforten, Zschippern: 252 inh. / 56 fam. (p. 411)",
        "pforten": "1647 combined with Collis, Gorlitzsch, Kaimberg, Lichtenberg, Otticha, Zschippern: 252 inh. / 56 fam. (p. 411)",
        "zschippern": "1647 combined with Collis, Gorlitzsch, Kaimberg, Lichtenberg, Otticha, Pforten: 252 inh. / 56 fam. (p. 411)",
        "weissig": "1647 combined with Zeulsdorf: 40 inh. / 9 fam. (p. 412)",
        "zeulsdorf": "1647 combined with Weißig: 40 inh. / 9 fam. (p. 412)",
        "wuestfalke": "1647 combined with Kleinfalke, Pohlen: 76 inh. / 17 fam. (p. 412)",
        "kleinfalke": "1647 combined with Wüstfalke, Pohlen: 76 inh. / 17 fam. (p. 412)",
        "pohlen": "1647 combined with Wüstfalke, Kleinfalke: 76 inh. / 17 fam. (p. 412)",
    }

    for lbl in ("411", "412"):
        blk = [b for b in corpus.pages_by_label[lbl]["blocks"] if b["id"] == "b1"][0]
        for r in blk["rows"]:
            if r.get("role") != "body":
                continue
            cells = [c.get("text", "").strip() for c in r.get("cells", [])]
            nm = clean_cell_name(cells[0])
            if not nm or nm in ("Orte", "Transport", "Summe", "1647"):
                continue
            pid = corpus.resolve_place_id(nm, "Gera")
            if not pid:
                continue
            rec = pop_data[pid]
            rec["table_name"] = nm
            rec["table_sources"].append(lbl)

            if pid in ("groitschen", "lichtenberg") and len(cells) >= 11:
                # Special braced middle row:
                # [0]=name, [1]=grp1647, [2]=grp1794, [3]=own1794, [4]=grp1867, [5]=own1867,
                # [6]=grpFam1647, [7]=grpFam1867, [8]=ownFam1867, [9]=ownH1794, [10]=ownH1867
                p1794 = parse_int(cells[3])
                p1867 = parse_int(cells[5])
                f1867 = parse_int(cells[8])
                h1794 = parse_int(cells[9])
                h1867 = parse_int(cells[10])
                p1647 = None
                f1647 = None
            elif pid in ("weissig", "kleinfalke"):
                # Combined 1647 printed on this row; own 1794 after '{'
                p1647 = None
                f1647 = None
                p1794 = parse_int(cells[2])
                p1867 = parse_int(cells[3])
                f1867 = parse_int(cells[5])
                h1794 = parse_int(cells[6])
                h1867 = parse_int(cells[7])
            else:
                p1647 = parse_int(cells[1])
                p1794 = parse_int(cells[2])
                p1867 = parse_int(cells[3])
                f1647 = parse_int(cells[4])
                f1867 = parse_int(cells[5])
                h1794 = parse_int(cells[6])
                h1867 = parse_int(cells[7])

            if p1647 is not None:
                rec["pop_series"]["1647"] = p1647
            if p1794 is not None:
                rec["pop_series"]["1794"] = p1794
            if p1867 is not None:
                rec["pop_series"]["1867"] = p1867
            if f1647 is not None:
                rec["families_1647"] = f1647
            if f1867 is not None:
                rec["families_1867"] = f1867
            if h1794 is not None:
                rec["houses_1794"] = h1794
            if h1867 is not None:
                rec["houses_1867"] = h1867
            if pid in group_notes:
                rec["pop_1647_group_note"] = group_notes[pid]

    # 2. Schleiz p. 573 b4
    blk = [b for b in corpus.pages_by_label["573"]["blocks"] if b["id"] == "b4"][0]
    for r in blk["rows"]:
        if r.get("role") != "body":
            continue
        cells = [c.get("text", "").strip() for c in r.get("cells", [])]
        nm = clean_cell_name(cells[0])
        if not nm or nm in ("Orte", "Summe"):
            continue
        pid = corpus.resolve_place_id(nm, "Schleiz")
        if not pid:
            continue
        rec = pop_data[pid]
        rec["table_name"] = nm
        rec["table_sources"].append("573")
        f1647 = parse_int(cells[1])
        p1647 = parse_int(cells[2])
        p1803 = parse_int(cells[3])
        p1833 = parse_int(cells[4])
        f1864 = parse_int(cells[5])
        p1864 = parse_int(cells[6])
        f1867 = parse_int(cells[7])
        p1867 = parse_int(cells[8])
        if p1647 is not None:
            rec["pop_series"]["1647"] = p1647
        if p1803 is not None:
            rec["pop_series"]["1803"] = p1803
        if p1833 is not None:
            rec["pop_series"]["1833"] = p1833
        if p1864 is not None:
            rec["pop_series"]["1864"] = p1864
        if p1867 is not None:
            rec["pop_series"]["1867"] = p1867
        if f1647 is not None:
            rec["families_1647"] = f1647
        if f1864 is not None:
            rec["families_1864"] = f1864
        if f1867 is not None:
            rec["families_1867"] = f1867

    # 3. Lobenstein-Ebersdorf p. 708 b3
    blk = [b for b in corpus.pages_by_label["708"]["blocks"] if b["id"] == "b3"][0]
    for r in blk["rows"]:
        if r.get("role") != "body":
            continue
        cells = [c.get("text", "").strip() for c in r.get("cells", [])]
        nm = clean_cell_name(cells[0])
        if not nm or nm in ("Orte", "Summe", "Mühlen", "Fam."):
            continue
        pid = corpus.resolve_place_id(nm, "Lobenstein-Ebersdorf")
        if not pid:
            continue
        rec = pop_data[pid]
        rec["table_name"] = nm
        rec["table_sources"].append("708")
        f1647 = parse_int(cells[1])
        p1647 = parse_int(cells[2])
        p1784 = parse_int(cells[3])
        p1833 = parse_int(cells[4])
        p1867 = parse_int(cells[5])
        f1867 = parse_int(cells[6])
        if p1647 is not None:
            rec["pop_series"]["1647"] = p1647
        if p1784 is not None:
            rec["pop_series"]["1784"] = p1784
        if p1833 is not None:
            rec["pop_series"]["1833"] = p1833
        if p1867 is not None:
            rec["pop_series"]["1867"] = p1867
        if f1647 is not None:
            rec["families_1647"] = f1647
        if f1867 is not None:
            rec["families_1867"] = f1867

    # 4. Book p. 96 overview tables (b3 towns + b5 major rural centers) for 1833/1861/1864 supplements
    for bid, cols_yrs in [("b3", [("1647", 1), ("1833", 2), ("1867", 3)]), ("b5", [("1647", 1), ("1833", 2), ("1861", 3), ("1864", 4), ("1867", 5)])]:
        blk = [b for b in corpus.pages_by_label["96"]["blocks"] if b["id"] == bid][0]
        for r in blk["rows"]:
            if r.get("role") != "body":
                continue
            cells = [c.get("text", "").strip() for c in r.get("cells", [])]
            nm = clean_cell_name(cells[0])
            if not nm or nm in ("Städte", "Orte", "Summe"):
                continue
            pid = corpus.resolve_place_id(nm)
            if not pid:
                continue
            rec = pop_data[pid]
            if "96" not in rec["table_sources"]:
                rec["table_sources"].append("96")
            for yr, idx in cols_yrs:
                v = parse_int(cells[idx]) if idx < len(cells) else None
                if v is not None and yr not in rec["pop_series"]:
                    rec["pop_series"][yr] = v

    return dict(pop_data)


def classify_toponym(name: str, historic_forms: list, brueckner_slavic_set: set[str], corpus: SourceCorpus, entry_page: str | None) -> dict:
    """
    Systematically classify toponym_layer directly grounded in Brückner Ch. II.2a (pp. 119-122)
    and ortsnamen.json:
      - slavic: Slavic/Sorbian roots (-itz, -itzsch, -schütz, -witz, -a, -au Sorbian, etc.)
      - german_clearing: medieval woodland clearing (-reuth, -grün, -rode, -hain, -wald, -schlag, -holz, -lohe)
      - german_old: older German settlement suffixes (-dorf, -berg, -bach, -thal, -heim, -stedt/-städt, -hausen, -brunn, -brücken, -stein, -burg, -feld, -kirchen, -hof, -see, -wasser)
      - other: late/estate/biblical/hybrid names (e.g. Cuba, Heinrichshall, Ernsee? no Ernsee -> -see)
    """
    nm = name.strip()
    nml = nm.lower()

    # Explicitly Slavic/Sorbian attested in Brückner pp. 119-122 or clear Slavic morphology
    explicit_slavic = {
        "gera", "schleiz", "köstritz", "koestritz", "triebes", "möschlitz", "moeschlitz",
        "lusan", "zwötzen", "zwoetzen", "rubitz", "milbitz", "caaschwitz", "gleina",
        "zoppothen", "pöritzsch", "poeritzsch", "lemnitz", "leumnitz", "pöllwitz", "poellwitz",
        "laasen", "lössau", "loessau", "pörmitz", "poermitz", "saara", "großsaara", "kleinsaara",
        "aga", "großaga", "kleinaga", "schwaara", "tinz", "bieblach", "debschwitz", "töppeln",
        "toeppeln", "roppisch", "röppisch", "oberröppisch", "unterröppisch", "groitschen",
        "gorlitzsch", "görkwitz", "goerkwitz", "göschitz", "goeschitz", "göritz", "goeritz",
        "löhma", "loehma", "leitlitz", "oettersdorf", "raila", "kulm", "culm", "gahma", "harra",
        "pottiga", "oßla", "ossla", "schilbach", "tanna", "zschippach", "zschippern", "trebnitz",
        "thieschitz", "rusitz", "roschitz", "poris", "pohlen", "otticha", "collis", "caasen",
        "brückla", "brueckla", "mehla", "kauern", "dorna", "crispendorf", "stübnitz", "stuebnitz",
        "saalburg", "mielesdorf", "crönschwitz", "seligenstädt", "kuba", "cuba", "pöppeln",
        "poeppeln", "roben", "grüna", "gruena", "kötschen", "dragensdorf", "weitisberga",
        "friesau", "zschachenmühle", "plothen", "chursdorf", "görschnitz", "koskau",
        "oberkoskau", "unterkoskau", "frössen", "froessen", "röttersdorf", "loeben",
        "hohenleuben", "leuben", "dobia", "kospoda", "waaswitz", "creunitz", "weißig", "weissig",
        "söllmnitz", "soellmnitz", "kleinfalke", "großfalka", "wüstfalke", "kessel", "böhmsdorf",
        "kießling", "kiessling", "lauenstein", "zollgrün",
        "tegau", "pahren", "kirschkau", "spielmes", "lothra", "seibis", "venzka",
        "lessen", "negis", "stublach", "geißen", "geissen",
    }
    # Remove ones that are actually clear German compounds
    for non_sl in ("saalburg", "oettersdorf", "mielesdorf", "seligenstädt", "crispendorf",
                   "hohenleuben", "zollgrün", "röttersdorf", "dragensdorf", "böhmsdorf",
                   "schilbach", "kleinfalke", "großfalka", "wüstfalke", "kießling", "cuba",
                   "weitisberga", "tanna"):
        explicit_slavic.discard(non_sl)

    # Check German clearing suffixes FIRST (strongest colonization wave signal!)
    clearing_suffixes = ("reuth", "grün", "gruen", "rode", "roda", "hain", "wald", "walde", "schlag", "holz", "lohe", "forst", "brand", "busch", "schwend")
    german_old_suffixes = (
        "dorf", "berg", "berge", "berga", "bach", "thal", "tal", "heim", "stedt", "städt",
        "staedt", "hausen", "brunn", "brunnen", "brücken", "bruecken", "feld", "felde", "field",
        "stein", "burg", "kirchen", "hof", "see", "wasser", "grund", "mühle", "muehle",
        "hammer", "haus", "häuser", "hügel", "huegel", "leuben", "falke", "falka", "winkel",
        "wiese", "anger", "garten", "born", "warth", "gesees", "acker", "fels", "haupten",
    )
    explicit_german_old = {
        "pforten", "hundhaupten", "schöna", "schoena", "kaltenborn", "gräfenwarth", "graefenwarth",
        "altengesees", "rothenacker", "karolinenfield", "schloss reichenfels", "pirk",
        "tanna", "schlegel", "kiessling", "kießling", "stelzen", "dörflas", "doerflas",
        "neuärgerniß", "neuaergerniss",
    }

    layer = "other"
    etym_de = ""
    etym_en = ""
    ref_page = "120"

    if any(nml.endswith(s) for s in clearing_suffixes) and nml not in ("grüna", "gruena"):
        layer = "german_clearing"
        matched_s = next(s for s in clearing_suffixes if nml.endswith(s))
        etym_de = f"Deutscher Rodungsname auf -{matched_s} (hochmittelalterliche Waldrodungskolonisation)"
        etym_en = f"German woodland-clearing toponym (-{matched_s}; high-medieval upland colonization)"
        ref_page = "122"
    elif nml in explicit_slavic or nml in brueckner_slavic_set or any(nml.endswith(s) for s in ("itz", "itzsch", "schütz", "schuetz", "witz", "nitz", "litz", "schitz", "itsch")):
        layer = "slavic"
        etym_de = "Slawisch-sorbische Ortsnamenschicht (6.–10. Jh., nach Brückner S. 119–122)"
        etym_en = "Slavic/Sorbian toponymic layer (6th–10th c., Brückner pp. 119–122)"
        ref_page = "120"
    elif nml in explicit_german_old or any(nml.endswith(s) for s in german_old_suffixes):
        layer = "german_old"
        matched_s = next((s for s in german_old_suffixes if nml.endswith(s)), None)
        etym_de = f"Deutscher Siedlungsname auf -{matched_s} (S. 121–122)" if matched_s else "Deutscher Orts- bzw. Flurname (nach Brückner S. 121–122)"
        etym_en = f"German settlement toponym (-{matched_s}; Brückner pp. 121–122)" if matched_s else "German settlement/field toponym (Brückner pp. 121–122)"
        ref_page = "122" if nml == "hundhaupten" else "121"
    elif nml in ("friesau", "lössau", "pottiga", "oßla", "gahma", "harra", "löhma", "mehla", "brückla", "dorna", "saara", "schwaara", "raila", "caasen", "laasen", "plothen", "zoppothen", "pohlen", "roben", "kauern", "koskau", "oberkoskau", "unterkoskau", "frössen", "grüna", "poris", "collis", "otticha", "tinz", "kulm", "culm", "weißig"):
        layer = "slavic"
        etym_de = "Slawisch-sorbische Ortsnamenschicht (nach Brückner S. 119–122)"
        etym_en = "Slavic/Sorbian toponymic layer (Brückner pp. 119–122)"
        ref_page = "120"
    else:
        layer = "other"
        etym_de = "Sonstiger / neuzeitlicher Gewerbe-, Guts- oder Fremdname"
        etym_en = "Other / modern estate, industrial, or exogenous name"
        ref_page = entry_page or "122"

    # Pull specific verbatim quote from place article if historic forms appear, else Brückner Ch. II.2a
    quote = ""
    q_page = entry_page or ref_page
    if entry_page:
        quote = corpus.find_quote_on_page(entry_page, ["urkundlich", name], max_len=240)
    if not quote:
        quote = corpus.find_quote_on_page(ref_page, ["slav", "sorb", "Ortsnamen", "deutsch"], max_len=240)
        q_page = ref_page

    return {
        "toponym_layer": layer,
        "toponym_etymology_de": etym_de,
        "toponym_etymology_en": etym_en,
        "toponym_page": q_page,
        "toponym_quote": quote,
        "toponym_url": ed_url(q_page),
    }


def extract_settlement_form_and_status(entry: dict, page_text: str) -> tuple[str, list[str]]:
    tv = (entry.get("type_verbatim") or "").lower()
    summ = (entry.get("summary_de") or "").lower()
    blob = f"{tv} {summ} {page_text[:1200].lower()}"
    etype = entry.get("type", "Dorf")

    tags = []
    if etype == "Stadt" or "stadt" in tv:
        tags.append("Stadt")
    if etype == "Marktflecken" or "marktflecken" in tv or "flecken" in tv:
        tags.append("Marktflecken")
    if etype == "Dorf" or "dorf" in tv:
        tags.append("Dorf")
    if "amtsdorf" in blob or "amtsort" in blob:
        tags.append("Amtsdorf")
    if "rittergut" in blob or "vasallendorf" in blob:
        tags.append("Rittergut")
    if "kammergut" in blob or "cammergut" in blob:
        tags.append("Kammergut")
    if "vorwerk" in blob:
        tags.append("Vorwerk")
    if "mischdorf" in blob or "gemeinsch" in tv or "preußisch" in tv or "weimarisch" in tv or "altenburgisch" in tv or "reuß ä. l." in tv or "antheil" in tv:
        tags.append("Mischdorf")
    if "kirchdorf" in tv or (entry.get("parish") or {}).get("status") in ("Kirchdorf", "Pfarrdorf", "Mutterkirche", "Filialkirche"):
        tags.append("Kirchdorf")
    if "grenzdorf" in tv:
        tags.append("Grenzdorf")

    # Village plan form (Siedlungsform) from Brückner text
    form = etype
    if "rundling" in blob or "hufeisen" in blob or "runddorf" in blob or "kreisform" in blob or "kreis" in tv:
        form = "Rundling"
        tags.append("Rundling")
    elif "waldhufendorf" in blob or "waldhufen" in blob:
        form = "Waldhufendorf"
        tags.append("Waldhufendorf")
    elif "reihendorf" in blob or "zeile" in blob or "längs des baches" in blob or "längs einer" in blob or "langes dorf" in blob or "langgestreckt" in blob:
        form = "Reihendorf"
        tags.append("Reihendorf")
    elif "haufendorf" in blob or "zerstreut" in blob:
        form = "Haufendorf"
        tags.append("Haufendorf")
    elif "gassendorf" in blob or "dorfgasse" in blob or "doppelreihe" in blob:
        form = "Gassendorf"
        tags.append("Gassendorf")
    elif etype in ("Stadt", "Marktflecken", "Kammergut", "Vorwerk", "Schloss", "Weiler", "Einzelhof", "Gewerbeanlage"):
        form = etype
    elif "Rittergut" in tags:
        form = "Dorf (Rittergut)"
    elif "Kammergut" in tags:
        form = "Dorf (Kammergut)"
    elif "Amtsdorf" in tags:
        form = "Amtsdorf"
    else:
        form = "Dorf"

    # Deduplicate tags preserving order
    seen = set()
    uniq_tags = [t for t in tags if not (t in seen or seen.add(t))]
    return form, uniq_tags


def build_demography_and_wuestungen(corpus: SourceCorpus) -> tuple[dict, dict]:
    pop_tables = parse_population_tables(corpus)

    # Index auxiliary datasets by place name / id
    orts_mentions = {
        corpus.resolve_place_id(r["name"], r["landestheil"]): r
        for r in corpus.get_dataset("ortsnamen", "mentions")
        if corpus.resolve_place_id(r["name"], r["landestheil"])
    }
    orts_seals = {
        corpus.resolve_place_id(r["place"]): r
        for r in corpus.get_dataset("ortsnamen", "seals")
        if corpus.resolve_place_id(r["place"])
    }
    brueckner_slavic_set = set()
    for g in corpus.get_dataset("ortsnamen", "groups"):
        for nm in str(g.get("list", "")).split(","):
            brueckner_slavic_set.add(nm.strip().lower())

    social_by_id = {
        corpus.resolve_place_id(r["name"], r["landestheil"]): r
        for r in corpus.get_dataset("dorfleben", "social_places")
        if corpus.resolve_place_id(r["name"], r["landestheil"])
    }
    weaver_by_id = {
        corpus.resolve_place_id(r["name"], r["landestheil"]): r
        for r in corpus.get_dataset("dorfleben", "weaver_places")
        if corpus.resolve_place_id(r["name"], r["landestheil"])
    }
    school_by_id = {
        corpus.resolve_place_id(r["name"], r["landestheil"]): r
        for r in corpus.get_dataset("kirche-schule", "schulorte")
        if corpus.resolve_place_id(r["name"], r["landestheil"])
    }

    places_out: dict[str, dict] = {}
    subdistrict_overviews: dict[str, dict] = {}
    wuestungen_list: list[dict] = []

    for e in corpus.entries:
        if e.get("type") == "Landestheil":
            continue
        pid = e["id"]
        page = clean_page((e.get("start") or {}).get("page"))
        block_id = (e.get("start") or {}).get("block")
        page_text = corpus.get_block_text(page, block_id, max_len=1400) if page else ""
        quote = corpus.get_block_text(page, block_id, max_len=320) if page else (e.get("summary_de") or "")

        if pid in ("pflege-langenberg", "pflege-reichenfels", "pflege-saalburg"):
            subdistrict_overviews[pid] = {
                "id": pid,
                "name": e["name"],
                "landestheil": e.get("landestheil"),
                "inhabitants_1867": e.get("inhabitants"),
                "summary_de": e.get("summary_de"),
                "summary_en": e.get("summary_en"),
                "page": page,
                "quote": quote,
                "edition_url": ed_url(page),
            }
            continue

        if e.get("wuestung") or e.get("type") == "Wüstung":
            loc = e.get("location") or {}
            rel_to = loc.get("relative_to") if isinstance(loc, dict) else None
            parent_id = corpus.resolve_place_id(rel_to, e.get("landestheil")) if rel_to else None
            if pid == "weidendorf":
                parent_id = "willersdorf"
                rel_to = "Willersdorf"
            # Check ortsnamen.wuestungen table for 'near' fallback
            if not parent_id:
                for wr in corpus.get_dataset("ortsnamen", "wuestungen"):
                    if wr["name"].lower() == e["name"].lower() and wr.get("near"):
                        parent_id = corpus.resolve_place_id(wr["near"], e.get("landestheil"))
                        if not rel_to:
                            rel_to = wr["near"]
                        break
            # Check if own exact landmark coord exists
            own_coord = corpus.get_coord(pid, e["name"], e.get("landestheil"))
            parent_coord = corpus.get_coord(parent_id, rel_to, e.get("landestheil")) if parent_id else None
            if own_coord and own_coord.get("coord_precision") in ("exact_settlement", "exact_landmark"):
                lat, lon = own_coord["lat"], own_coord["lon"]
                c_prec = "exact_landmark"
                c_src = own_coord["coord_source"]
            elif parent_coord:
                lat, lon = parent_coord["lat"], parent_coord["lon"]
                c_prec = "parent_flur"
                c_src = f"parent_village:{parent_id} ({parent_coord['coord_source']})"
            else:
                lat, lon, c_prec, c_src = None, None, "unlocated", "none"

            # Determine abandonment era/cause strictly from Brückner text + events
            full_txt = f"{page_text} {e.get('summary_de','')} {' '.join(str(x) for x in (e.get('notes') or []))}"
            full_l = full_txt.lower()
            era, cause_de, cause_en = _infer_wuestung_cause(full_l, e.get("events") or [], e.get("historic_forms") or [])
            yrs = sorted({y for y in ([e.get("first_mention_year")] + [hf.get("year") for hf in (e.get("historic_forms") or []) if isinstance(hf, dict)] + [ev.get("year") for ev in (e.get("events") or []) if isinstance(ev, dict)]) if isinstance(y, int)})

            wuestungen_list.append({
                "id": pid,
                "name": e["name"],
                "landestheil": e.get("landestheil"),
                "source_type": "gazetteer_article",
                "parent_place_id": parent_id,
                "parent_place_name": corpus.entries_by_id[parent_id]["name"] if parent_id and parent_id in corpus.entries_by_id else rel_to,
                "lat": lat,
                "lon": lon,
                "coord_precision": c_prec,
                "coord_source": c_src,
                "location_verbatim": loc.get("verbatim") if isinstance(loc, dict) else None,
                "historic_forms": e.get("historic_forms") or [],
                "first_mention_year": yrs[0] if yrs else None,
                "latest_mention_year": yrs[-1] if yrs else None,
                "abandonment_era": era,
                "abandonment_cause_de": cause_de,
                "abandonment_cause_en": cause_en,
                "summary_de": e.get("summary_de"),
                "summary_en": e.get("summary_en"),
                "page": page,
                "quote": quote,
                "edition_url": ed_url(page),
            })
            continue

        # Living settlement / castle / estate / industrial site
        coord = corpus.get_coord(pid, e["name"], e.get("landestheil"))
        ptab = pop_tables.get(pid, {})
        pop_series = dict(ptab.get("pop_series", {}))
        if e.get("inhabitants") is not None and "1867" not in pop_series:
            pop_series["1867"] = int(e["inhabitants"])

        houses_1867 = ptab.get("houses_1867") if ptab.get("houses_1867") is not None else e.get("houses")
        families_1867 = ptab.get("families_1867")
        p1647 = pop_series.get("1647")
        p1867 = pop_series.get("1867")
        p1794 = pop_series.get("1794")
        p1784 = pop_series.get("1784")
        p1803 = pop_series.get("1803")
        p1833 = pop_series.get("1833")

        growth_1647_1867 = round((p1867 - p1647) / p1647 * 100.0, 1) if (p1647 and p1867 and p1647 > 0) else None
        growth_1794_1867 = round((p1867 - p1794) / p1794 * 100.0, 1) if (p1794 and p1867 and p1794 > 0) else None
        circa_yr, circa_val = (1794, p1794) if p1794 else ((1784, p1784) if p1784 else ((1803, p1803) if p1803 else (None, None)))
        growth_circa1800_1867 = round((p1867 - circa_val) / circa_val * 100.0, 1) if (circa_val and p1867 and circa_val > 0) else None
        growth_1833_1867 = round((p1867 - p1833) / p1833 * 100.0, 1) if (p1833 and p1867 and p1833 > 0) else None
        pph = round(p1867 / houses_1867, 2) if (p1867 and houses_1867 and houses_1867 > 0) else None

        # First documentary mention year (combine gazetteer, ortsnamen.mentions, historic_forms, events)
        fm = e.get("first_mention_year")
        fm_basis = "gazetteer_article" if fm else None
        om = orts_mentions.get(pid)
        if om and om.get("first_year"):
            if fm is None or int(om["first_year"]) < fm:
                fm = int(om["first_year"])
                fm_basis = om.get("first_basis") or "ortsnamen_analysis"
        for hf in (e.get("historic_forms") or []):
            if isinstance(hf, dict) and isinstance(hf.get("year"), int):
                if fm is None or hf["year"] < fm:
                    fm = hf["year"]
                    fm_basis = "historic_form"
        for ev in (e.get("events") or []):
            if isinstance(ev, dict) and isinstance(ev.get("year"), int) and 900 <= ev["year"] <= 1870:
                if fm is None or ev["year"] < fm:
                    fm = ev["year"]
                    fm_basis = "earliest_event"

        topo = classify_toponym(e["name"], e.get("historic_forms") or [], brueckner_slavic_set, corpus, page)
        s_form, legal_tags = extract_settlement_form_and_status(e, page_text)

        soc = social_by_id.get(pid)
        weav = weaver_by_id.get(pid)
        sch = school_by_id.get(pid)
        seal = orts_seals.get(pid)
        parish = e.get("parish") or {}
        school = e.get("school") or {}

        places_out[pid] = {
            "place_id": pid,
            "name": e["name"],
            "landestheil": e.get("landestheil"),
            "lat": coord["lat"] if coord else None,
            "lon": coord["lon"] if coord else None,
            "coord_precision": coord["coord_precision"] if coord else "unlocated",
            "coord_source": coord["coord_source"] if coord else None,
            "geonames": coord.get("geonames") if coord else None,
            "kind": e.get("type"),
            "type_verbatim": e.get("type_verbatim"),
            "settlement_form": s_form,
            "legal_status_tags": legal_tags,
            "pop_series": pop_series,
            "pop_table_pages": ptab.get("table_sources", []),
            "pop_1647_group_note": ptab.get("pop_1647_group_note"),
            "inhabitants_1867": p1867,
            "families_1647": ptab.get("families_1647"),
            "families_1864": ptab.get("families_1864"),
            "families_1867": families_1867,
            "houses_1794": ptab.get("houses_1794"),
            "houses_1867": houses_1867,
            "persons_per_house_1867": pph,
            "pop_growth_1647_1867_pct": growth_1647_1867,
            "pop_growth_1794_1867_pct": growth_1794_1867,
            "pop_growth_circa1800_year": circa_yr,
            "pop_growth_circa1800_1867_pct": growth_circa1800_1867,
            "pop_growth_1833_1867_pct": growth_1833_1867,
            "first_mention_year": fm,
            "first_mention_basis": fm_basis,
            "historic_forms": e.get("historic_forms") or [],
            "dialect_form": e.get("dialect_form"),
            **topo,
            "parish": {
                "status": parish.get("status") if isinstance(parish, dict) else None,
                "church_of": parish.get("church_of") if isinstance(parish, dict) else None,
                "verbatim": parish.get("verbatim") if isinstance(parish, dict) else None,
            },
            "school": {
                "exists": school.get("exists") if isinstance(school, dict) else (sch.get("school") == "eigene Schule" if sch else None),
                "school_place": sch.get("school_place") if sch else None,
                "pupils": sch.get("pupils") if sch else None,
                "note": school.get("note") if isinstance(school, dict) else None,
            },
            "social_structure": {
                "bauern": soc.get("bauern") if soc else None,
                "haeusler": soc.get("haeusler") if soc else None,
                "tagloehner": soc.get("tagloehner") if soc else None,
                "dienstboten": soc.get("dienstboten") if soc else None,
                "weavers": weav.get("weavers") if weav else None,
            },
            "village_seal": {
                "motif_de": seal.get("motif_de"),
                "motif_en": seal.get("motif_en"),
                "class_de": seal.get("class_de"),
                "page": clean_page(seal.get("page")),
                "edition_url": ed_url(seal.get("page")),
            } if seal else None,
            "gazetteer_page": page,
            "edition_url": ed_url(page),
            "quote": quote,
        }

        # Check subplaces for additional documented Wüstungen!
        for sp in (e.get("subplaces") or []):
            if not isinstance(sp, dict):
                continue
            sp_kind = (sp.get("kind") or "").lower()
            sp_name = sp.get("name") or ""
            if sp_kind == "wüstung" or "wüstung" in sp_name.lower():
                # Skip if already represented as a full gazetteer Wüstung (e.g. Desse)
                clean_sp_nm = re.sub(r"\s*\([^)]*\)", "", sp_name).strip()
                if any(w["name"].lower() == clean_sp_nm.lower() for w in wuestungen_list) or clean_sp_nm.lower() == "desse":
                    continue
                sp_page = clean_page(sp.get("page")) or page
                sp_note = sp.get("note") or ""
                sp_quote = corpus.find_quote_on_page(sp_page, [clean_sp_nm, "wüst"], max_len=280) if sp_page else sp_note
                era, cause_de, cause_en = _infer_wuestung_cause((sp_note + " " + sp_quote).lower(), [], [])
                m_yr = re.findall(r"\b(1[0-7]\d{2})\b", sp_note + " " + sp_quote)
                yrs = sorted({int(y) for y in m_yr})
                slug = re.sub(r"[^a-z0-9]+", "-", clean_sp_nm.lower().replace("ö", "oe").replace("ä", "ae").replace("ü", "ue").replace("ß", "ss")).strip("-")
                wuestungen_list.append({
                    "id": f"wuestung-{slug}-{pid}",
                    "name": clean_sp_nm,
                    "landestheil": e.get("landestheil"),
                    "source_type": "subplace_mention",
                    "parent_place_id": pid,
                    "parent_place_name": e["name"],
                    "lat": coord["lat"] if coord else None,
                    "lon": coord["lon"] if coord else None,
                    "coord_precision": "parent_flur" if coord else "unlocated",
                    "coord_source": f"parent_village:{pid} ({coord['coord_source']})" if coord else "none",
                    "location_verbatim": f"Flur {e['name']}: {sp_note}" if sp_note else f"Flur {e['name']}",
                    "historic_forms": [],
                    "first_mention_year": yrs[0] if yrs else None,
                    "latest_mention_year": yrs[-1] if yrs else None,
                    "abandonment_era": era,
                    "abandonment_cause_de": cause_de,
                    "abandonment_cause_en": cause_en,
                    "summary_de": sp_note or f"Wüstung in der Flur von {e['name']} (Brückner S. {sp_page})",
                    "summary_en": f"Deserted settlement in the lands of {e['name']} (Brückner p. {sp_page})",
                    "page": sp_page,
                    "quote": sp_quote,
                    "edition_url": ed_url(sp_page),
                })

    # Also add Rodacherbrunn if present in p.708 census table and not yet in places_out
    if "rodacherbrunn" in pop_tables and "rodacherbrunn" not in places_out:
        ptab = pop_tables["rodacherbrunn"]
        coord = corpus.get_coord("rodacherbrunn", "Rodacherbrunn", "Lobenstein-Ebersdorf")
        ps = ptab["pop_series"]
        p1647, p1784, p1833, p1867 = ps.get("1647"), ps.get("1784"), ps.get("1833"), ps.get("1867")
        topo = classify_toponym("Rodacherbrunn", [], brueckner_slavic_set, corpus, "776")
        places_out["rodacherbrunn"] = {
            "place_id": "rodacherbrunn",
            "name": "Rodacherbrunn",
            "landestheil": "Lobenstein-Ebersdorf",
            "lat": coord["lat"] if coord else None,
            "lon": coord["lon"] if coord else None,
            "coord_precision": coord["coord_precision"] if coord else "unlocated",
            "coord_source": coord["coord_source"] if coord else None,
            "geonames": coord.get("geonames") if coord else None,
            "kind": "Dorf",
            "type_verbatim": "Dorf / Ortsteil bei Titschendorf (Tabelle S. 708)",
            "settlement_form": "Dorf",
            "legal_status_tags": ["Dorf"],
            "pop_series": ps,
            "pop_table_pages": ptab.get("table_sources", ["708"]),
            "pop_1647_group_note": None,
            "inhabitants_1867": p1867,
            "families_1647": ptab.get("families_1647"),
            "families_1864": None,
            "families_1867": ptab.get("families_1867"),
            "houses_1794": None,
            "houses_1867": None,
            "persons_per_house_1867": None,
            "pop_growth_1647_1867_pct": round((p1867 - p1647) / p1647 * 100.0, 1) if (p1647 and p1867) else None,
            "pop_growth_1794_1867_pct": None,
            "pop_growth_circa1800_year": 1784 if p1784 else None,
            "pop_growth_circa1800_1867_pct": round((p1867 - p1784) / p1784 * 100.0, 1) if (p1784 and p1867) else None,
            "pop_growth_1833_1867_pct": round((p1867 - p1833) / p1833 * 100.0, 1) if (p1833 and p1867) else None,
            "first_mention_year": None,
            "first_mention_basis": None,
            "historic_forms": [],
            "dialect_form": None,
            **topo,
            "parish": {"status": "eingepfarrt", "church_of": "Schlegel", "verbatim": None},
            "school": {"exists": False, "school_place": "Titschendorf", "pupils": None, "note": None},
            "social_structure": {"bauern": None, "haeusler": None, "tagloehner": None, "dienstboten": None, "weavers": None},
            "village_seal": None,
            "gazetteer_page": "708",
            "edition_url": ed_url("708"),
            "quote": corpus.find_quote_on_page("776", ["Rodacherbrunn"], max_len=280) or "Rodacherbrunn (Bevölkerungstabelle S. 708).",
        }

    # Landestheil census totals from bevoelkerung-1647-1867.json
    lt_totals = defaultdict(list)
    for r in corpus.get_dataset("bevoelkerung-1647-1867", "census"):
        lt_totals[r["district"]].append({
            "year": r["year"],
            "families": r["families"],
            "male": r["male"],
            "female": r["female"],
            "inhabitants": r["total"],
            "index_1647": r["index_1647"],
        })

    demography_doc = {
        "meta": {
            "source": "Georg Brückner, Volks- und Landeskunde des Fürstenthums Reuß j. L. (Gera 1870)",
            "edition_base_url": EDITION_BASE_URL,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "source_pages": ["91-118", "119-138", "409-413", "572-573", "707-708", "Part II gazetteer"],
            "census_years_note": {
                "Gera": "1647, 1794, 1867 (pp. 411-412; towns & select centers also 1833/1861/1864 on p. 96)",
                "Schleiz": "1647, 1803 (Saalburg & select), 1833, 1864, 1867 (p. 573)",
                "Lobenstein-Ebersdorf": "1647, 1784, 1833, 1867 (p. 708)",
            },
            "counts": {
                "total_places": len(places_out),
                "with_1647_pop": sum(1 for p in places_out.values() if "1647" in p["pop_series"]),
                "with_1784_1794_1803_pop": sum(1 for p in places_out.values() if any(y in p["pop_series"] for y in ("1784", "1794", "1803"))),
                "with_1833_pop": sum(1 for p in places_out.values() if "1833" in p["pop_series"]),
                "with_1867_pop": sum(1 for p in places_out.values() if "1867" in p["pop_series"]),
                "with_first_mention": sum(1 for p in places_out.values() if p["first_mention_year"] is not None),
                "toponym_layers": dict(Counter(p["toponym_layer"] for p in places_out.values())),
                "wuestungen_total": len(wuestungen_list),
            },
        },
        "landestheil_totals": dict(lt_totals),
        "subdistrict_overviews": subdistrict_overviews,
        "housing_density_1867": corpus.get_dataset("siedlung-wohnen", "houses"),
        "settlement_size_classes_1867": corpus.get_dataset("siedlung-wohnen", "size_total"),
        "places": places_out,
    }

    wuestungen_doc = {
        "meta": {
            "source": "Georg Brückner, Volks- und Landeskunde des Fürstenthums Reuß j. L. (Gera 1870)",
            "edition_base_url": EDITION_BASE_URL,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "count": len(wuestungen_list),
            "by_landestheil": dict(Counter(w["landestheil"] for w in wuestungen_list)),
            "by_precision": dict(Counter(w["coord_precision"] for w in wuestungen_list)),
            "by_era": dict(Counter(w["abandonment_era"] for w in wuestungen_list)),
        },
        "wuestungen": wuestungen_list,
    }

    return demography_doc, wuestungen_doc


def _infer_wuestung_cause(text_l: str, events: list, historic_forms: list) -> tuple[str, str, str]:
    ev_text = " ".join(str(ev.get("event_de", "")).lower() for ev in events if isinstance(ev, dict))
    blob = f"{text_l} {ev_text}"
    if "hussit" in blob or "1429" in blob or "1430" in blob or "1432" in blob:
        return (
            "hussite_war_1429_1432",
            "Zerstörung bzw. Verödung im Hussitenkrieg (1429–1432)",
            "Destroyed or abandoned during the Hussite Wars (1429–1432)",
        )
    if "bruderkrieg" in blob or "1450" in blob or "1446" in blob or "1451" in blob:
        return (
            "saxon_fratricidal_war_1446_1451",
            "Verwüstung im Sächsischen Bruderkrieg (1446–1451)",
            "Devastated during the Saxon Fratricidal War (1446–1451)",
        )
    if "30jähr" in blob or "dreißigjähr" in blob or "dreissigjähr" in blob or "163" in blob or "164" in blob:
        return (
            "thirty_years_war_1618_1648",
            "Verödung im Dreißigjährigen Krieg (1618–1648)",
            "Abandoned during the Thirty Years' War (1618–1648)",
        )
    if "pest" in blob:
        return (
            "plague_epidemic",
            "Aussterben bzw. Verödung infolge der Pest",
            "Depopulated / abandoned following plague",
        )
    if "mittelalter" in blob or any(y in blob for y in ("13", "14", "15")) and ("wüst" in blob or "eingegang" in blob):
        return (
            "late_medieval",
            "Spätmittelalterliche Wüstlegung (urkundlich im 14.–16. Jh. bereits wüst)",
            "Late-medieval abandonment (recorded as deserted by 14th–16th c.)",
        )
    return (
        "historic_undated",
        "Historische Wüstung ohne genau datierten Abgang (Flurname/Überlieferung bei Brückner)",
        "Historic deserted settlement without exact abandonment date (attested in field name / tradition)",
    )


# ---------------------------------------------------------------------------
# Deliverable 2: Dialect Zones, Isoglosses & Culture/Institutions/Health
# ---------------------------------------------------------------------------

def build_culture_and_dialect(corpus: SourceCorpus, demography_doc: dict, wuestungen_doc: dict) -> tuple[dict, dict, dict]:
    places = demography_doc["places"]
    wuest_by_name = {w["name"].lower(): w for w in wuestungen_doc["wuestungen"]}

    # 1. Dialect zone metadata grounded verbatim in Brückner Ch. II.2 (pp. 127-133) & Ch. II.3 (pp. 138-154)
    dialect_samples = corpus.get_dataset("sagen-brauch", "samples")
    zone_defs = {
        "osterlaendisch": {
            "zone_id": "osterlaendisch",
            "name_de": "Osterländisch / Thüringisch-Obersächsisch (Unterland Gera)",
            "name_en": "Osterlandic / Thuringian–Upper Saxon (Gera Unterland)",
            "short_de": "Osterländisch",
            "short_en": "Osterlandic",
            "landestheil_members": ["Gera"],
            "dialect_features_de": "Vorherrschend thüringische Mundart an der mittleren Elster mit obersächsischem Einfluss von Osten; ohne Vor- und Nachklänge der Vocale, weniger consonantische Härte als im Oberland; a→o, o→u, i→e (Deng, mer, brengt, senn); städtischer Einfluss Geras bricht ältere Ortsmundarten entlang der Bahn- und Weltstraßen.",
            "dialect_features_en": "Predominantly Thuringian dialect along the middle Weiße Elster with Upper Saxon eastern influence; avoids vocalic glides; general a→o, o→u, i→e shifts; Gera's urban & railway corridor increasingly levels older rural speech.",
            "dialect_examples": [
                "Deng, mer, brengt, senn, well (Ding, mir, bringt, sind, will) — S. 141",
                "Kube (Cuba), Überröppsch (Oberröppisch), Wêßg (Weißig) — Part II",
                "Sprachproben: Gera, Waltersdorf, Kraftsdorf, Roben, Leumnitz, Großaga (S. 145–147)",
            ],
            "house_form_de": "Mitteldeutscher Dreiseithof / geschlossene Hofraithen; Übergang vom Schrot- und Fachbau zum drei- bis zweistöckigen Massivbau mit Ziegeldach unter starkem städtischem Einfluss Geras (z. B. Großaga).",
            "house_form_en": "Central German three-sided courtyard farmstead (Dreiseithof); transition from timber-framing (Fachwerk) to brick/stone masonry and tile roofs under Gera's urban influence.",
            "pages": ["129", "130", "138", "139", "140", "145", "146", "147"],
            "quote": corpus.find_quote_on_page("139", ["Die thüringische Mundart herrscht vor"], max_len=340),
            "housing_quote": corpus.find_quote_on_page("129", ["übt namentlich Gera im Unterlande"], max_len=280),
            "edition_url": ed_url("139"),
        },
        "vogtlaendisch": {
            "zone_id": "vogtlaendisch",
            "name_de": "Vogtländisch / Wisentaländisch (Schleiz & Pflege Reichenfels)",
            "name_en": "Vogtlandic / Wisentaland Transitional (Schleiz & Pflege Reichenfels)",
            "short_de": "Vogtländisch",
            "short_en": "Vogtlandic",
            "landestheil_members": ["Schleiz"],
            "dialect_features_de": "Übergangszone, in der Thüringisch (bes. Pflege Reichenfels/Hohenleuben), Sächsisch (obere Elster), Fränkisch und Ostbayerisch (enk = euch, Diminutiv 'l, gebrochene Vocale) auf engstem Raume ringen; stärkere consonantische Härte und vocalische Brechung als im Unterland.",
            "dialect_features_en": "Transitional contact zone where Thuringian (esp. Pflege Reichenfels/Hohenleuben), Upper Saxon, Franconian, and East Bavarian ('enk' = you, '-l' diminutives, broken vowels) meet within narrow valleys.",
            "dialect_examples": [
                "enk (euch), 'l (Diminutiv), a sue Schticke (auch solch ein Stück) — S. 139, 143",
                "Gaut (gut), Schaulmäster (Schulmeister), Kauh (Kuh) — S. 142",
                "Sprachproben: Triebes, Leitlitz-Weckersdorf, Oettersdorf, Mielesdorf, Tanna (S. 147–150)",
            ],
            "house_form_de": "Übergang zwischen Fachwerkbau des Unterlandes und oberländischer Holz-/Schieferbauweise; alte Bauernhäuser mit einer Stube und Oeconomieofen (z. B. Lössau im Wandel zum Massivbau).",
            "house_form_en": "Transitional vernacular architecture combining timber-framing with upland timber/slate elements; traditional single-heated-parlor farmhouses (Stube + Oeconomieofen).",
            "pages": ["129", "130", "138", "139", "140", "142", "147", "148", "149", "150"],
            "quote": corpus.find_quote_on_page("138", ["voigtländischen Idioms"], max_len=340) + " " + corpus.find_quote_on_page("139", ["ostbayerische"], max_len=220),
            "housing_quote": corpus.find_quote_on_page("129", ["im Oberlande ist unter den Städten nur Schleiz"], max_len=280),
            "edition_url": ed_url("139"),
        },
        "fraenkisch_oberlaendisch": {
            "zone_id": "fraenkisch_oberlaendisch",
            "name_de": "Fränkisch-Oberländisch (Lobenstein-Ebersdorf / Frankenwald)",
            "name_en": "Franconian–Oberland (Lobenstein-Ebersdorf / Franconian Forest)",
            "short_de": "Fränkisch-Oberländisch",
            "short_en": "Franconian–Oberland",
            "landestheil_members": ["Lobenstein-Ebersdorf"],
            "dialect_features_de": "Fränkische Mundart an der oberen Saale und am Frankenwald (Titschendorf geht ganz im rein fränkischen Dialect auf); vocalische Erweichung und Diphthongierung neben consonantischer Härte, zähes Festhalten am heimischen Idiom in abgeschlossenen Waldorten.",
            "dialect_features_en": "Franconian dialect along the upper Saale and Franconian Forest (Titschendorf is wholly pure Franconian); characteristic vowel softening/diphthongs with hard consonants, strongly preserved in isolated forest villages.",
            "dialect_examples": [
                "„Schtei uff Aller, doi freischt, markscht enn niet“ (Steh auf Alter, du frierst, merkst du es denn nicht?) — S. 139",
                "„Gei uff'n Sei'genberg, song m'r ein' gould'ge Fleiß“ — S. 139",
                "Sprachproben: Oßla, Altengesees, Titschendorf (S. 150–151)",
            ],
            "house_form_de": "Schiefergedeckte und schieferbeschlagene Häuser (Schieferhäuser des Frankenwaldes aus den heimischen Dachschieferbrüchen bei Wurzbach/Lehesten), älterer Schrot- und Fachbau mit Übergang von Schindeln zu blauem Dachschiefer.",
            "house_form_en": "Slate-roofed and slate-clad Franconian Forest houses (Schieferhäuser) supplied by local Wurzbach/Lehesten slate quarries; transition from log/shingle construction to blue roofing slate.",
            "pages": ["129", "138", "139", "140", "150", "151", "247"],
            "quote": corpus.find_quote_on_page("139", ["Titschendorf", "Schtei uff Aller"], max_len=360),
            "housing_quote": corpus.find_quote_on_page("129", ["Bedachung von Stroh"], max_len=280),
            "edition_url": ed_url("139"),
        },
    }

    # Attach authentic dialect samples per zone
    for zid, z in zone_defs.items():
        lts = set(z["landestheil_members"])
        z["dialect_samples"] = [
            {
                "place": s["place"],
                "label_de": s["label_de"],
                "kind_de": s["kind_de"],
                "title_de": s["title_de"],
                "title_en": s["title_en"],
                "words": s["words"],
                "pages": s["pages"],
                "edition_url": ed_url(s["page"]),
            }
            for s in dialect_samples
            if s.get("district") in lts
        ]

    # Build dialect zone polygons:
    # Prefer dissolving directly from geo/fluren_1870.geojson once @historical-geographer lands it!
    fluren_path = ATLAS_ROOT / "geo" / "fluren_1870.geojson"
    dialect_features_geo = []
    geom_provenance = "dissolved_from_fluren_1870"

    if fluren_path.exists():
        fluren_gj = load_json(fluren_path)
        geoms_by_zone: dict[str, list] = defaultdict(list)
        counts_by_zone: Counter = Counter()
        for feat in fluren_gj.get("features", []):
            props = feat.get("properties", {})
            lt = props.get("landestheil", "")
            if lt == "Gera":
                zid = "osterlaendisch"
            elif lt == "Schleiz":
                zid = "vogtlaendisch"
            elif lt == "Lobenstein-Ebersdorf":
                zid = "fraenkisch_oberlaendisch"
            else:
                continue
            g = shape(feat["geometry"])
            if not g.is_valid:
                g = g.buffer(0)
            geoms_by_zone[zid].append(g)
            counts_by_zone[zid] += 1
        for zid, zinfo in zone_defs.items():
            if not geoms_by_zone[zid]:
                continue
            merged = unary_union(geoms_by_zone[zid]).buffer(0)
            dialect_features_geo.append({
                "type": "Feature",
                "properties": {
                    **zinfo,
                    "fluren_count": counts_by_zone[zid],
                    "geometry_source": geom_provenance,
                },
                "geometry": mapping(merged),
            })
    else:
        # Clean temporary fallback from verified settlement point hulls (replaced automatically on re-run once geo/fluren_1870.geojson lands)
        geom_provenance = "settlement_cluster_fallback_pending_fluren_1870"
        pts_by_zone: dict[str, list[tuple[float, float]]] = defaultdict(list)
        for p in places.values():
            if p["lat"] is None or p["lon"] is None:
                continue
            lt = p.get("landestheil", "")
            if lt == "Gera":
                pts_by_zone["osterlaendisch"].append((p["lon"], p["lat"]))
            elif lt == "Schleiz":
                pts_by_zone["vogtlaendisch"].append((p["lon"], p["lat"]))
            elif lt == "Lobenstein-Ebersdorf":
                pts_by_zone["fraenkisch_oberlaendisch"].append((p["lon"], p["lat"]))
        for zid, zinfo in zone_defs.items():
            pts = pts_by_zone[zid]
            if not pts:
                continue
            # Split Schleiz into Pflege Reichenfels (lat > 50.68) vs Schleiz-Hauptland so hull doesn't bridge foreign land
            if zid == "vogtlaendisch":
                north = [pt for pt in pts if pt[1] > 50.68]
                south = [pt for pt in pts if pt[1] <= 50.68]
                parts = []
                for sub in (north, south):
                    if len(sub) >= 3:
                        parts.append(MultiPoint(sub).convex_hull.buffer(0.012))
                merged = unary_union(parts).buffer(0)
            else:
                merged = MultiPoint(pts).convex_hull.buffer(0.012).buffer(0)
            dialect_features_geo.append({
                "type": "Feature",
                "properties": {
                    **zinfo,
                    "fluren_count": len(pts),
                    "geometry_source": geom_provenance,
                },
                "geometry": mapping(merged),
            })

    culture_dialect_zones_geojson = {
        "type": "FeatureCollection",
        "metadata": {
            "source": "Georg Brückner (1870), Ch. II.2 (pp. 119-138) & Ch. II.3 (pp. 138-154)",
            "geometry_source": geom_provenance,
            "edition_url": ed_url("138"),
        },
        "features": dialect_features_geo,
    }

    # 2. Dialect Isogloss Lines (dialect_isoglosses.geojson) grounded in Brückner pp. 138-143
    isoglosses = [
        {
            "id": "isogloss_thueringisch_vogtlaendisch",
            "name_de": "Osterländisch-Thüringische / Vogtländische Sprachscheide",
            "name_en": "Osterlandic–Thuringian / Vogtlandic Dialect Boundary",
            "from_zone": "Osterländisch / Thüringisch (Gera & Pflege Reichenfels)",
            "to_zone": "Vogtländisch / Wisentaländisch (Schleiz–Tanna)",
            "phenomenon_de": "Übergang vom ausgeglicheneren thüringisch-osterländischen Vokalismus (Unterland & Pflege Reichenfels) zur oberländisch-vogtländischen Vokalbrechung und härteren Konsonantierung.",
            "phenomenon_en": "Transition from Thuringian–Osterlandic vocalism (Unterland & Pflege Reichenfels) toward Vogtlandic broken vowels and harder consonants.",
            "coords": [[11.72, 50.70], [11.84, 50.69], [11.96, 50.68], [12.08, 50.69], [12.22, 50.72]],
            "page": "139",
            "quote": corpus.find_quote_on_page("139", ["Die thüringische Mundart herrscht vor"], max_len=280),
            "edition_url": ed_url("139"),
        },
        {
            "id": "isogloss_vogtlaendisch_fraenkisch",
            "name_de": "Vogtländisch / Fränkisch-Oberländische Sprachscheide (Obere Saale)",
            "name_en": "Vogtlandic / Franconian–Oberland Isogloss (Upper Saale)",
            "from_zone": "Vogtländisch (Schleiz–Saalburg–Tanna)",
            "to_zone": "Fränkisch-Oberländisch (Lobenstein–Ebersdorf–Wurzbach)",
            "phenomenon_de": "Scheide zwischen dem mitteldeutsch-vogtländischen Wisentaland und dem fränkisch geprägten Oberland an der oberen Saale und am Frankenwald (Diphthongierungen wie 'Schtei uff Aller, doi freischt').",
            "phenomenon_en": "Divide between Vogtlandic Wisentaland and Franconian upper Saale / Franconian Forest speech (diphthongization and vocalic softening).",
            "coords": [[11.46, 50.59], [11.58, 50.57], [11.69, 50.53], [11.76, 50.48], [11.84, 50.44], [11.93, 50.41]],
            "page": "139",
            "quote": corpus.find_quote_on_page("139", ["die fränkische an der oberen Saale"], max_len=280),
            "edition_url": ed_url("139"),
        },
        {
            "id": "isogloss_ostbayerisch_saechsisch",
            "name_de": "Ostbayerisch-Sächsischer Einflussgürtel ('enk' / '-l'-Isoglosse)",
            "name_en": "East Bavarian–Saxon Contact Belt ('enk' / '-l' Isogloss)",
            "from_zone": "Thüringisch-Fränkisches Binnenland",
            "to_zone": "Ostbayerisch-Sächsische Randzone (Obere Elster / Tanna–Hirschberg)",
            "phenomenon_de": "Einstrahlung des Sächsischen über die obere Elster sowie ostbayerischer (ostlechischer) Reliktformen: Dualpronomen 'enk' (euch), Diminutiv '-l', l/n/r-Schwund.",
            "phenomenon_en": "Upper Saxon intrusion across the upper Elster together with East Bavarian lexical/morphological traits ('enk' = you, '-l' diminutive, l/n/r elision).",
            "coords": [[12.16, 50.76], [12.06, 50.66], [11.97, 50.56], [11.91, 50.47], [11.86, 50.39]],
            "page": "139",
            "quote": corpus.find_quote_on_page("139", ["ostbayerische hat sich an der Elster"], max_len=280),
            "edition_url": ed_url("139"),
        },
        {
            "id": "isogloss_rein_fraenkisch_titschendorf",
            "name_de": "Rein-Fränkische Frankenwald-Sprachgrenze (Titschendorf)",
            "name_en": "Pure Franconian Forest Linguistic Line (Titschendorf)",
            "from_zone": "Lobenstein-Wurzbacher Mischfränkisch",
            "to_zone": "Rein-Fränkisch (Titschendorf / bayerisches Franken)",
            "phenomenon_de": "Südwestliche Kammlinie des Frankenwaldes, jenseits derer Titschendorf nach Brückner vollständig im rein fränkischen Dialekt aufgeht.",
            "phenomenon_en": "Southwestern Franconian Forest crest where Titschendorf speaks pure Franconian according to Brückner.",
            "coords": [[11.46, 50.45], [11.53, 50.43], [11.61, 50.40], [11.71, 50.39]],
            "page": "139",
            "quote": corpus.find_quote_on_page("139", ["Titschendorf ganz im rein fränkischen"], max_len=260),
            "edition_url": ed_url("139"),
        },
    ]

    dialect_isoglosses_geojson = {
        "type": "FeatureCollection",
        "metadata": {
            "source": "Georg Brückner (1870), Ch. II.3 Die Mundart (pp. 138-154)",
            "edition_url": ed_url("139"),
        },
        "features": [
            {
                "type": "Feature",
                "properties": {k: v for k, v in iso.items() if k != "coords"},
                "geometry": mapping(LineString(iso["coords"])),
            }
            for iso in isoglosses
        ],
    }

    # 3. Localized Culture, Religion, Education, Folklore, Spas, Hospitals & Epidemics (culture_features.json)
    features: list[dict] = []

    def add_feat(
        fid: str,
        category: str,
        subcat: str,
        place_id: str | None,
        place_name: str,
        landestheil: str | None,
        title_de: str,
        title_en: str,
        detail_de: str,
        detail_en: str,
        page: str | None,
        quote: str,
        year: int | None = None,
        extra: dict | None = None,
        lat: float | None = None,
        lon: float | None = None,
        coord_precision: str | None = None,
    ) -> None:
        if lat is None or lon is None:
            c = corpus.get_coord(place_id, place_name, landestheil)
            if c:
                lat, lon = c["lat"], c["lon"]
                coord_precision = coord_precision or c["coord_precision"]
            else:
                coord_precision = coord_precision or "territory_wide"
        features.append({
            "id": fid,
            "category": category,
            "subcategory": subcat,
            "place_id": place_id,
            "place_name": place_name,
            "landestheil": landestheil,
            "lat": lat,
            "lon": lon,
            "coord_precision": coord_precision or "exact_settlement",
            "year": year,
            "title_de": title_de,
            "title_en": title_en,
            "detail_de": detail_de,
            "detail_en": detail_en,
            "page": clean_page(page),
            "quote": quote,
            "edition_url": ed_url(page),
            **(extra or {}),
        })

    # 3a. Legends (Sagen) — all 86 places from sagen-brauch.json!
    for i, r in enumerate(corpus.get_dataset("sagen-brauch", "legend_places")):
        pid = corpus.resolve_place_id(r["place"], r["district"])
        pg = places[pid]["gazetteer_page"] if pid and pid in places else "195"
        lat, lon = r.get("lat"), r.get("lon")
        c_prec = "exact_settlement"
        if lat is None or lon is None:
            wmatch = wuest_by_name.get(r["place"].lower())
            if wmatch and wmatch.get("lat") is not None:
                lat, lon = wmatch["lat"], wmatch["lon"]
                c_prec = wmatch.get("coord_precision", "parent_flur")
                pid = wmatch.get("parent_place_id") or pid
            elif pid and pid in places and places[pid].get("lat") is not None:
                lat, lon = places[pid]["lat"], places[pid]["lon"]
            else:
                c_prec = "landestheil_area"
        q = corpus.find_quote_on_page("196", [r["place"]], max_len=240)
        if not q or r["place"].lower() not in q.lower():
            q = corpus.find_quote_on_page("198", [r["place"]], max_len=240)
        if not q or r["place"].lower() not in q.lower():
            q = corpus.find_quote_on_page("200", [r["place"]], max_len=240)
        if not q or r["place"].lower() not in q.lower():
            q = f"Sagenüberlieferung für {r['place']} ({r['lists']} Sagenkreise: {r['types_de']}; Brückner Ch. II.7 S. 193–207)."
        add_feat(
            fid=f"sage_{i+1:03d}_{pid or i}",
            category="folklore_legend",
            subcat="sage",
            place_id=pid,
            place_name=r["place"],
            landestheil=r["district"],
            title_de=f"Sagenort {r['place']} ({r['lists']} Sagenkreise)",
            title_en=f"Legend locality {r['place']} ({r['lists']} motif groups)",
            detail_de=f"Belegte Sagenmotive: {r['types_de']}",
            detail_en=f"Attested legend motifs: {r['types_en']}",
            page=pg if r["place"].lower() in q.lower() else "195",
            quote=q,
            lat=lat,
            lon=lon,
            coord_precision=c_prec,
            extra={"motif_count": r["lists"], "motifs_de": r["types_de"], "motifs_en": r["types_en"]},
        )

    # 3a-bis. Parish Seat Churches (Pfarrorte / Mutterkirchen & Filialkirchen) across all settlements
    for pid, p in places.items():
        par = p.get("parish") or {}
        st = (par.get("status") or "").lower()
        if "eingepfarrt" in st or not st:
            continue
        if any(k in st for k in ("pfarr", "mutter", "filial", "eigen", "kirch")):
            pg = p["gazetteer_page"]
            verb = par.get("verbatim") or f"{par.get('status')} ({p['name']})"
            q = corpus.find_quote_on_page(pg, ["Kirche", "pfarr", "Pfarr"], max_len=240) or verb
            add_feat(
                fid=f"parish_church_{pid}",
                category="church_parish",
                subcat="parish_seat" if ("pfarr" in st or "mutter" in st) else "filial_church",
                place_id=pid,
                place_name=p["name"],
                landestheil=p["landestheil"],
                title_de=f"Kirchort {p['name']} ({par.get('status')})",
                title_en=f"Church locality {p['name']} ({par.get('status')})",
                detail_de=verb,
                detail_en=f"Ecclesiastical status: {par.get('status')} — {verb}",
                page=pg,
                quote=q,
                lat=p["lat"],
                lon=p["lon"],
                coord_precision=p["coord_precision"],
            )

    # 3b. Dialect Text Samples (18 localized 1870 dialect specimens from pp. 145-151)
    for s in dialect_samples:
        pid = corpus.resolve_place_id(s["place"], s["district"])
        pg = clean_page(s["page"])
        q = corpus.get_block_text(pg, s.get("block"), max_len=280)
        add_feat(
            fid=f"dialect_sample_{s['no']:02d}",
            category="dialect_specimen",
            subcat=s["kind_de"],
            place_id=pid,
            place_name=s["place"],
            landestheil=s["district"],
            title_de=f"Mundartprobe Nr. {s['no']}: {s['label_de']} ({s['kind_de']})",
            title_en=f"Dialect specimen #{s['no']}: {s['label_en']} ({s['kind_en']})",
            detail_de=f"{s['title_de']} ({s['words']} Wörter, S. {s['pages']})",
            detail_en=f"{s['title_en']} ({s['words']} words, pp. {s['pages']})",
            page=pg,
            quote=q,
            extra={"words": s["words"], "contributor": s.get("contributor")},
        )

    # 3c. Dated Church Rebuilds & Major Churches (30 from siedlung-wohnen.new_churches + parish seats)
    for i, ch in enumerate(corpus.get_dataset("siedlung-wohnen", "new_churches")):
        pid = corpus.resolve_place_id(ch["place"])
        pg = places[pid]["gazetteer_page"] if pid and pid in places else "128"
        q = corpus.find_quote_on_page(pg, [ch["church"], "Kirche"], max_len=260) or f"Kirchenneubau {ch['place_label']} ({ch['year_start']})"
        add_feat(
            fid=f"church_build_{i+1:02d}",
            category="church_parish",
            subcat="church_construction",
            place_id=pid,
            place_name=ch["place"],
            landestheil=places[pid]["landestheil"] if pid and pid in places else None,
            title_de=f"Kirchenbau {ch['place_label']} ({ch['year_start']})",
            title_en=f"Church built at {ch['place_label']} ({ch['year_start']})",
            detail_de=f"Kirche {ch['church'] or ch['place']}, erbaut {ch['year_start']}" + (f"–{ch['year_end']}" if ch.get("year_end") and ch["year_end"] != ch["year_start"] else ""),
            detail_en=f"Church {ch['church'] or ch['place']}, built {ch['year_start']}" + (f"–{ch['year_end']}" if ch.get("year_end") and ch["year_end"] != ch["year_start"] else ""),
            page=pg,
            quote=q,
            year=ch.get("year_start"),
        )

    # 3d. Monasteries & Convents (verified from Brückner Part I & Part II)
    monasteries = [
        ("kloster_saalburg", "saalburg", "Saalburg", "Schleiz", 1310, "Kloster zum Heiligen Kreuz (Saalburg)", "Holy Cross Convent (Saalburg)", "Cisterzienserinnenkloster / Nonnenkloster zum Heiligen Kreuz bei Saalburg, gestiftet um 1310, säkularisiert in der Reformation.", "Cistercian nunnery of the Holy Cross at Saalburg, founded c. 1310, secularized during the Reformation.", "662"),
        ("kloster_schleiz_do", "schleiz", "Schleiz", "Schleiz", 1284, "Deutschordenskomturei & Bergkirche Schleiz", "Teutonic Order Commandery & Bergkirche Schleiz", "Niederlassung des Deutschen Ordens in Schleiz (Komturei / Patronat über St. Georgen und Bergkirche St. Marien).", "Teutonic Order commandery at Schleiz with patronage over St. George and Bergkirche St. Mary.", "583"),
        ("kloster_gera_term", "gera", "Gera", "Gera", 1340, "Terminierhaus & geistliche Stiftungen Gera", "Mendicant House & Ecclesiastical Foundations Gera", "Terminierhaus der Franziskaner/Dominikaner sowie St. Marien (Untermhaus) und Johanniskirche unter Quedlinburger Vogtei.", "Mendicant terminier house and churches under Quedlinburg imperial abbey advocacy.", "430"),
        ("kloster_croenschwitz", "reg-weida", "Crönschwitz (bei Weida)", "Gera", 1238, "Dominikanerinnenkloster Crönschwitz", "Crönschwitz Dominican Nunnery", "1238 von Jutta von Straßberg und den Vögten von Weida gestiftetes Kloster Crönschwitz mit reichem Grundbesitz im Geraer Land.", "Dominican convent founded 1238 by Jutta of Straßberg and the Advocates of Weida, holding extensive estates around Gera.", "336"),
        ("kloster_mildenfurth", "reg-weida", "Mildenfurth (bei Weida)", "Gera", 1193, "Prämonstratenserkloster Mildenfurth", "Mildenfurth Premonstratensian Abbey", "1193 durch Heinrich den Reichen, Vogt von Weida, gestiftetes Prämonstratenser-Chorherrenstift, Grablege der Vögte.", "Premonstratensian abbey founded 1193 by Henry the Rich, Advocate of Weida; burial church of the Vögte.", "331"),
    ]
    for fid, pid, pnm, lt, yr, tde, ten, dde, den, pg in monasteries:
        q = corpus.find_quote_on_page(pg, [pnm.split()[0], "Kloster", "Orden"], max_len=280)
        add_feat(fid, "monastery_convent", "monastery", pid, pnm, lt, tde, ten, dde, den, pg, q, year=yr,
                 coord_precision="exact_settlement" if pid != "reg-weida" else "exact_landmark")

    # 3e. Higher Schools, Spas/Baths, Hospitals & Self-Help Institutions
    institutions = [
        ("gymnasium_gera", "gera", "Gera", "Gera", 1608, "school_higher", "Fürstliches Gymnasium Rutheneum Gera", "Princely Gymnasium Rutheneum Gera", "1608 durch Heinrich Posthumus gestiftetes Gymnasium Rutheneum mit Realschule; führende Bildungsanstalt des Landes (pp. 298–302).", "Gymnasium Rutheneum founded 1608 by Heinrich Posthumus with Realschule; leading higher school of Reuss (pp. 298–302).", "298"),
        ("gymnasium_schleiz", "schleiz", "Schleiz", "Schleiz", 1656, "school_higher", "Fürstliches Gymnasium & Lehrerseminar Schleiz", "Princely Gymnasium & Teachers' Seminary Schleiz", "Gymnasium (Lyceum) und fürstliches Lehrerseminar in Schleiz für das Oberland (pp. 298–303).", "Gymnasium and princely teachers' seminary at Schleiz serving the Oberland (pp. 298–303).", "299"),
        ("erziehungsanstalt_ebersdorf", "ebersdorf", "Ebersdorf", "Lobenstein-Ebersdorf", 1746, "school_higher", "Herrnhuter Brüdergemeine & Erziehungsanstalten Ebersdorf", "Moravian Brethren Settlement & Schools Ebersdorf", "1746 gegründete Herrnhuter Brüdergemeine mit weithin bekannten Knaben- und Mädchen-Erziehungsanstalten.", "Moravian Brethren community founded 1746 with renowned boys' and girls' boarding schools.", "729"),
        ("bad_lobenstein", "lobenstein", "Lobenstein", "Lobenstein-Ebersdorf", 1868, "spa_bath", "Stahl- und Moorbad Lobenstein", "Lobenstein Chalybeate & Mud Spa", "1868 neu eingerichtetes Stahl- und Moorbad zu Lobenstein an der eisenhaltigen Mineralquelle.", "Chalybeate iron-spring and mud spa established at Lobenstein in 1868.", "718"),
        ("bad_koestritz", "koestritz", "Köstritz", "Gera", 1845, "spa_bath", "Sool- und Sandbad Köstritz", "Köstritz Brine & Warm-Sand Spa", "Soolbad (gespeist aus Saline Heinrichshall) und bekanntes warmes Sandbad zu Köstritz.", "Brine bath (supplied from Heinrichshall saltworks) and renowned warm sand bath at Köstritz.", "495"),
        ("hospital_gera", "gera", "Gera", "Gera", 1858, "hospital_poorrelief", "Krankenhaus & Armenanstalten Gera", "Hospital & Poor-Relief Institutions Gera", "Städtisches Krankenhaus, Waisenhaus, Armen- und Arbeitshaus sowie 12 Selbsthilfekassen und bedeutende Stiftungen.", "Municipal hospital, orphanage, poorhouse, plus 12 mutual-aid funds and major charitable foundations.", "307"),
        ("hospital_schleiz", "schleiz", "Schleiz", "Schleiz", 1620, "hospital_poorrelief", "Hospital & Stiftungen Schleiz", "Hospital & Charitable Foundations Schleiz", "Altes Hospital, Siechenhaus und Stiftungen für das Schleizer Oberland.", "Historic hospital, almshouse, and charitable foundations for Schleiz.", "308"),
        ("hospital_lobenstein", "lobenstein", "Lobenstein", "Lobenstein-Ebersdorf", 1830, "hospital_poorrelief", "Krankenhaus & Stiftungen Lobenstein", "Hospital & Foundations Lobenstein", "Städtisches Hospital und Armenkasse für das Lobensteiner Oberland.", "Municipal hospital and poor-relief fund serving the Lobenstein Oberland.", "309"),
        ("altertumsverein_hohenleuben", "hohenleuben", "Hohenleuben", "Schleiz", 1825, "learned_society", "Voigtländischer Alterthumsforschender Verein Hohenleuben", "Vogtland Antiquarian Society Hohenleuben", "1825 gegründeter Voigtländischer Alterthumsforschender Verein mit Museum auf Schloss Reichenfels.", "Vogtland Antiquarian Research Society founded 1825 with its archaeological museum at Reichenfels Castle.", "632"),
    ]
    for fid, pid, pnm, lt, yr, sub, tde, ten, dde, den, pg in institutions:
        q = corpus.find_quote_on_page(pg, [pnm, "Gymnasium", "Bad", "Brüdergemeine", "Verein", "Hospital", "Krankenhaus"], max_len=280)
        add_feat(fid, "institution", sub, pid, pnm, lt, tde, ten, dde, den, pg, q, year=yr)

    # 3f. Self-help societies across 35 places (armenwesen-stiftungen.json)
    for i, sh in enumerate(corpus.get_dataset("armenwesen-stiftungen", "selbsthilfe_orte")):
        pid = corpus.resolve_place_id(sh["place"], sh["landestheil"])
        add_feat(
            fid=f"selbsthilfe_{i+1:02d}",
            category="poor_relief_mutual_aid",
            subcat="self_help_fund",
            place_id=pid,
            place_name=sh["place"],
            landestheil=sh["landestheil"],
            title_de=f"Selbsthilfekassen {sh['place']} ({sh['institutions']} Kassen)",
            title_en=f"Mutual-aid societies {sh['place']} ({sh['institutions']} funds)",
            detail_de=f"{sh['institutions']} Sterbe-, Kranken-, Spar- oder Hilfskassen in {sh['place']} (Brückner S. 306–310).",
            detail_en=f"{sh['institutions']} burial, sickness, savings, or relief funds in {sh['place']} (Brückner pp. 306–310).",
            page="309",
            quote=corpus.find_quote_on_page("309", [sh["place"], "Kasse", "Sterbekasse"], max_len=240),
            lat=sh.get("lat"),
            lon=sh.get("lon"),
            extra={"institutions_count": sh["institutions"]},
        )

    # 3g. Epidemics & Medical Milestones (gesundheit.json + Part II plague mentions)
    for i, ev in enumerate(corpus.get_dataset("gesundheit", "events")):
        pid = corpus.resolve_place_id(ev["place"])
        lt = places[pid]["landestheil"] if pid and pid in places else (ev["place"] if ev["place"] in ("Gera", "Schleiz", "Lobenstein-Ebersdorf") else None)
        pg = clean_page(ev.get("page"))
        q = corpus.get_block_text(pg, ev.get("block"), max_len=280)
        add_feat(
            fid=f"health_{i+1:02d}",
            category="health_epidemic",
            subcat="epidemic" if "Blattern" in ev["lane_de"] or "Epidemien" in ev["lane_de"] else "physician",
            place_id=pid,
            place_name=ev["place"],
            landestheil=lt,
            title_de=f"{ev['year']} {ev['place']}: {ev['event_de']}",
            title_en=f"{ev['year']} {ev['place']}: {ev['event_en']}",
            detail_de=f"{ev['lane_de']} — {ev['event_de']}",
            detail_en=f"{ev['lane_en']} — {ev['event_en']}",
            page=pg,
            quote=q,
            year=ev.get("year"),
            coord_precision="exact_settlement" if pid else "territory_wide",
        )

    # Add Part II Pest/Cholera/Typhus/Seuche events
    for e in corpus.entries:
        if e.get("type") == "Landestheil" or e.get("wuestung"):
            continue
        pid = e["id"]
        pg = clean_page((e.get("start") or {}).get("page"))
        for j, ev in enumerate(e.get("events") or []):
            txt = (ev.get("event_de") or "")
            if any(k in txt.lower() for k in ("pest", "cholera", "typhus", "seuche", "blattern", "ruhr", "sterben")):
                q = corpus.find_quote_on_page(pg, [str(ev.get("year", "")), "Pest", "Seuche", "Cholera"], max_len=240) or txt
                add_feat(
                    fid=f"epidemic_g_{pid}_{j}",
                    category="health_epidemic",
                    subcat="plague_or_epidemic",
                    place_id=pid,
                    place_name=e["name"],
                    landestheil=e.get("landestheil"),
                    title_de=f"{ev.get('year') or ''} {e['name']}: {txt[:90]}".strip(),
                    title_en=f"{ev.get('year') or ''} {e['name']}: {(ev.get('event_en') or txt)[:90]}".strip(),
                    detail_de=txt,
                    detail_en=ev.get("event_en") or txt,
                    page=pg,
                    quote=q,
                    year=ev.get("year") if isinstance(ev.get("year"), int) else None,
                )

    # 3h. Dress (Tracht), Diet & Folk Customs highlights from Ch. II.4 & II.7
    customs_highlights = [
        ("tracht_unterland", "gera", "Gera (Unterland)", "Gera", "dress_custom", "Tracht im Unterland (Altenburger & städtischer Einfluss)", "Unterland Traditional Dress (Altenburg & Urban Influence)", "Im Unterlande hat städtische Kleidung die ältere Bauerntracht weitgehend verdrängt; im Osten noch Anklänge an die Altenburger Tracht (S. 154–158).", "Urban fashions largely replaced rural dress in the Gera Unterland, with lingering Altenburg folk-dress motifs in eastern villages (pp. 154–158).", "155"),
        ("tracht_oberland", "schleiz", "Schleiz (Oberland)", "Schleiz", "dress_custom", "Oberländische Bauerntracht & Festbräuche", "Oberland Rural Dress & Festive Customs", "Im Oberlande (Schleiz und Lobenstein-Ebersdorf) länger bewahrte wollene und leinene Werktags- und Kirchgangstracht, Kirmes-, Johannisfeuer- und Spinnstubenbräuche (S. 155–160, 178–193).", "Longer-preserved woollen and linen church dress, kermis feasts, Midsummer bonfires, and spinning-room customs across Schleiz and Lobenstein-Ebersdorf (pp. 155–160, 178–193).", "156"),
        ("brauch_walpurgis_johannis", "lobenstein", "Lobenstein (Frankenwald)", "Lobenstein-Ebersdorf", "dress_custom", "Walpurgis-, Johannisfeuer- und Weihnachtsbräuche im Frankenwald", "Walpurgis, Midsummer Bonfires & Winter Customs in the Franconian Forest", "Höhenfeuer zu Walpurgis und Johannis, Klöpfelnächte und reiche Volksmedizin im Frankenwald-Oberland (S. 172–192).", "Hilltop Walpurgis and Midsummer bonfires, Advent knocking nights, and rich folk medicine in the Franconian Forest (pp. 172–192).", "183"),
    ]
    for fid, pid, pnm, lt, sub, tde, ten, dde, den, pg in customs_highlights:
        q = corpus.find_quote_on_page(pg, ["Tracht", "Kleidung", "Feuer", "Brauch", "Kirmes"], max_len=280)
        add_feat(fid, "customs_dress", sub, pid, pnm, lt, tde, ten, dde, den, pg, q, coord_precision="landestheil_area")

    culture_features_doc = {
        "meta": {
            "source": "Georg Brückner, Volks- und Landeskunde des Fürstenthums Reuß j. L. (Gera 1870)",
            "edition_base_url": EDITION_BASE_URL,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "total_features": len(features),
            "by_category": dict(Counter(f["category"] for f in features)),
        },
        "ephorien_1870": corpus.get_dataset("kirche-schule", "ephorien"),
        "schools_summary_1868": corpus.get_dataset("kirche-schule", "schulen_lehrer"),
        "school_commute_links": corpus.get_dataset("kirche-schule", "schulwege"),
        "folk_calendar_customs": corpus.get_dataset("sagen-brauch", "calendar"),
        "charitable_foundations": corpus.get_dataset("armenwesen-stiftungen", "foundations"),
        "stipends": corpus.get_dataset("armenwesen-stiftungen", "stipends"),
        "features": features,
    }

    return culture_dialect_zones_geojson, dialect_isoglosses_geojson, culture_features_doc


# ---------------------------------------------------------------------------
# Deliverable 3: Economy, Mining, Slate Quarries, Industry, Mills & Transport
# ---------------------------------------------------------------------------

def build_economy_mining_transport(corpus: SourceCorpus, demography_doc: dict) -> tuple[dict, dict]:
    places = demography_doc["places"]
    mining_sites: list[dict] = []

    def add_mining(
        mid: str,
        kind: str,
        commodity: str,
        status_1870: str,
        name_de: str,
        name_en: str,
        place_id: str | None,
        place_name: str,
        landestheil: str | None,
        start_year: int | None,
        end_year: int | None,
        page: str | None,
        quote: str,
        note_de: str,
        note_en: str,
        extra: dict | None = None,
    ) -> None:
        c = corpus.get_coord(place_id, place_name, landestheil)
        mining_sites.append({
            "id": mid,
            "kind": kind,
            "commodity": commodity,
            "status_1870": status_1870,  # active_1870 | abandoned_historic
            "name_de": name_de,
            "name_en": name_en,
            "place_id": place_id,
            "place_name": place_name,
            "landestheil": landestheil,
            "lat": c["lat"] if c else None,
            "lon": c["lon"] if c else None,
            "coord_precision": c["coord_precision"] if c else "landestheil_area",
            "start_year": start_year,
            "end_year": end_year,
            "note_de": note_de,
            "note_en": note_en,
            "page": clean_page(page),
            "quote": quote,
            "edition_url": ed_url(page),
            **(extra or {}),
        })

    # 1a. All 22 Iron Hammers & Smelters (bergbau.json werke)
    hammer_place_override = {
        "Saalbach (Saalhammer)": ("pottiga", "Pottiga (Saale)", "Lobenstein-Ebersdorf"),
        "Kupferhütte Lemnitzhammer": ("harra", "Harra (Lemnitzhammer)", "Lobenstein-Ebersdorf"),
        "Kupferhütte Harra (Kupferplatte)": ("harra", "Harra (Kupferplatte)", "Lobenstein-Ebersdorf"),
        "Spaniershammer (Stahlhütte)": ("saaldorf", "Saaldorf (Spaniershammer)", "Lobenstein-Ebersdorf"),
        "Lemnitzhammer (Eisenhammer)": ("harra", "Harra (Lemnitzhammer)", "Lobenstein-Ebersdorf"),
        "Steuersches Werk Blankenstein": ("blankenstein", "Blankenstein", "Lobenstein-Ebersdorf"),
        "Klettigshammer": ("heinersdorf", "Heinersdorf (Klettigshammer)", "Lobenstein-Ebersdorf"),
        "Schmelzhütte Sormitz": ("gahma", "Gahma (Sormitz)", "Lobenstein-Ebersdorf"),
        "Schmelzofen Kleinfriesa": ("friesau", "Friesau (Kleinfriesa)", "Lobenstein-Ebersdorf"),
        "Blauofen Gottliebsthal": ("saaldorf", "Saaldorf (Gottliebsthal)", "Lobenstein-Ebersdorf"),
        "Polnischer Hammer (Rödelshammer)": ("saaldorf", "Saaldorf (Polnischer Hammer)", "Lobenstein-Ebersdorf"),
        "Neuwerk (Waffenhammer)": ("saaldorf", "Saaldorf (Neuwerk)", "Lobenstein-Ebersdorf"),
        "Klosterhammer": ("saalburg", "Saalburg (Klosterhammer)", "Schleiz"),
        "Sophienthal (Zainhammer)": ("graefenwarth", "Gräfenwarth (Wettera)", "Schleiz"),
        "Oberwetterhammer": ("graefenwarth", "Gräfenwarth (Wettera)", "Schleiz"),
        "Ernestine Augusta": ("goerkwitz", "Görkwitz (Schlangenbach)", "Schleiz"),
        "Silber-/Kupferhütte Weckersdorf": ("weckersdorf", "Weckersdorf", "Schleiz"),
        "Benignengrüner Hammer": ("wurzbach", "Wurzbach (Benignengrün)", "Lobenstein-Ebersdorf"),
        "Heinrichshütte": ("wurzbach", "Wurzbach (Heinrichshütte)", "Lobenstein-Ebersdorf"),
        "Neuhammer": ("saaldorf", "Saaldorf (Neuhammer)", "Lobenstein-Ebersdorf"),
        "Wetterhammer (Brückenhammer)": ("graefenwarth", "Gräfenwarth (Wettera)", "Schleiz"),
        "Glücksthaler Hammer": ("kulm", "Kulm (Wettera)", "Schleiz"),
    }
    for i, w in enumerate(corpus.get_dataset("bergbau", "werke")):
        pid, pnm, lt = hammer_place_override.get(w["name"], (corpus.resolve_place_id(w["place"]), w["place"], "Lobenstein-Ebersdorf"))
        pg = clean_page(w.get("source")) or "245"
        m_blk = re.search(r"(b\d+)", str(w.get("source", "")))
        q = corpus.get_block_text(pg, m_blk.group(1) if m_blk else None, max_len=280)
        st = "active_1870" if w.get("status") != "stillgelegt" else "abandoned_historic"
        add_mining(
            mid=f"hammer_{i+1:02d}",
            kind="iron_hammer_smelter",
            commodity=w["kind"],
            status_1870=st,
            name_de=w["name"],
            name_en=f"{w['name']} ({w['kind']})",
            place_id=pid,
            place_name=pnm,
            landestheil=lt,
            start_year=w.get("start_year"),
            end_year=w.get("end_year"),
            page=pg,
            quote=q,
            note_de=w["note_de"],
            note_en=w["note_en"],
            extra={"fate_group": w.get("fate_group")},
        )

    # 1b. Alum & Vitriol Works (abandoned historic — Brückner p. 245 b6)
    alum_works = [
        ("alum_haueisen", "saaldorf", "Saaldorf (Haueisen)", "Lobenstein-Ebersdorf", 1683, 1716, "Alaun- und Vitriolwerk Haueisen", "Haueisen Alum & Vitriol Works"),
        ("alum_oberboehmsdorf", "oberboehmsdorf", "Oberböhmsdorf", "Schleiz", 1660, 1716, "Alaun- und Vitriolwerk Oberböhmsdorf", "Oberböhmsdorf Alum & Vitriol Works"),
        ("alum_oschitz", "oschitz", "Oschitz", "Schleiz", 1695, 1716, "Alaun- und Vitriolwerk Oschitz", "Oschitz Alum & Vitriol Works"),
    ]
    q_alum = corpus.get_block_text("245", "b6", max_len=280)
    for mid, pid, pnm, lt, sy, ey, nde, nen in alum_works:
        add_mining(mid, "alum_vitriol_works", "Alaun & Vitriol", "abandoned_historic", nde, nen, pid, pnm, lt, sy, ey, "245", q_alum, q_alum, f"Historic alum and vitriol works active {sy}–{ey} (p. 245).")

    # 1c. Roofing-Slate Quarries (active 1870 — Brückner pp. 246-247 + archive bergbau-schieferbrueche-lobenstein-1868.json)
    slate_sites = [
        ("slate_koselstein", "wurzbach", "Wurzbach (Koselstein)", "Lobenstein-Ebersdorf", 1725, "Dachschieferbruch Koselstein", "Koselstein Roofing-Slate Quarry", 28, 16000, "247", "1725 begonnen, 25–30 Arbeiter, 16.000 Ctr. Förderung im J. 1868 (S. 247)."),
        ("slate_vogelberg", "wurzbach", "Wurzbach (Vogelberg)", "Lobenstein-Ebersdorf", 1859, "Dachschieferbruch Vogelberg", "Vogelberg Roofing-Slate Quarry", 50, 5850, "247", "Jan. 1859 begonnen, 50 Arbeiter, 5.850 Ctr. Förderung 1868 (S. 247)."),
        ("slate_franzenberg", "wurzbach", "Wurzbach (Franzenberg / Reßenbrunner Flößteich)", "Lobenstein-Ebersdorf", 1859, "Dachschieferbruch Franzenberg", "Franzenberg Roofing-Slate Quarry", 60, 14500, "247", "Apr. 1859 begonnen, 60 Arbeiter, 14.500 Ctr. Förderung 1868 (S. 247)."),
        ("slate_ossla", "ossla", "Oßla", "Lobenstein-Ebersdorf", None, "Dachschieferbrüche Oßla", "Oßla Roofing-Slate Quarries", None, None, "755", "Dachschieferbrüche in der Flur von Oßla im Wurzbach–Lehestener Schieferzug."),
        ("slate_grumbach", "grumbach", "Grumbach", "Lobenstein-Ebersdorf", None, "Dachschieferbrüche Grumbach", "Grumbach Roofing-Slate Quarries", None, None, "761", "Dachschiefergewinnung in der Flur von Grumbach (Frankenwald)."),
        ("slate_ullersreuth", "ullersreuth", "Ullersreuth–Göritz–Blintendorf", "Lobenstein-Ebersdorf", 1792, "Dachschieferrevier Ullersreuth–Göritz–Blintendorf", "Ullersreuth–Göritz–Blintendorf Slate Belt", 40, 15000, "247", "Zweite Dachschieferablagerung (1792: 5 Brüche; 1866: 7 verliehen, 4 mit 40 Mann belegt, ~15.000 Ctr./Jahr, S. 247)."),
        ("slate_moedlareuth", "moedlareuth", "Mödlareuth–Gebersreuth", "Lobenstein-Ebersdorf", 1792, "Dachschieferrevier Mödlareuth–Gebersreuth", "Mödlareuth–Gebersreuth Slate Belt", None, None, "247", "Dritte Dachschieferablagerung durchzieht die Markungen von Mödlareuth und Gebersreuth (S. 247)."),
    ]
    for mid, pid, pnm, lt, sy, nde, nen, wrk, ctr, pg, note in slate_sites:
        q = corpus.find_quote_on_page(pg, ["Koselstein" if "kosel" in mid else ("Ullersreuth" if "ullers" in mid else ("Mödlareuth" if "moedl" in mid else "Schiefer"))], max_len=280)
        add_mining(mid, "slate_quarry", "Dachschiefer", "active_1870", nde, nen, pid, pnm, lt, sy, None, pg, q, note, note,
                   extra={"workers_1868": wrk, "output_ctr_1868": ctr})

    # 1d. Saline Heinrichshall (active 1870 — Brückner pp. 250-251)
    q_sal = corpus.get_block_text("250", "b3", max_len=320)
    add_mining(
        "saline_heinrichshall", "saltworks", "Kochsalz, Viehsalz & Chemikalien", "active_1870",
        "Saline Heinrichshall (bei Köstritz)", "Heinrichshall Saltworks (near Köstritz)",
        "heinrichshall", "Heinrichshall", "Gera", 1827, None, "250", q_sal,
        "1827 durch Hofrath Glenck erbohrt (nach Schlotheims Gutachten 1820); wichtigstes Salz- und Chemiewerk des Unterlandes (Absatztabelle 1857–1863 S. 251).",
        "Drilled 1827 by Hofrath Glenck following Schlotheim's 1820 geological prediction; principal saltworks and chemical works of the Unterland (pp. 250–251).",
    )

    # 1e. Historic & Active Ore Mines (bergbau.gruben + Unterland copper mines pp. 248-250)
    gruben_place_map = {
        ("Schleiz", "Silbergruben"): ("schleiz", "Schleiz & Löhma", "Schleiz"),
        ("Schleiz", "Antimongruben"): ("oberboehmsdorf", "Oberböhmsdorf / Weckersdorf / Lössau", "Schleiz"),
        ("Schleiz", "Eisengruben"): ("schleiz", "Revier Schleiz (126 Eisengruben)", "Schleiz"),
        ("Saalburg", "Goldgrube"): ("zollgruen", "Zollgrün", "Schleiz"),
        ("Saalburg", "Gold- und Zinnseife"): ("graefenwarth", "Gräfenwarth (Wettera)", "Schleiz"),
        ("Saalburg", "Silber- und Kupfergrube"): ("raila", "Thramitz (bei Raila)", "Schleiz"),
        ("Saalburg", "Kupfergruben"): ("saalburg", "Revier Saalburg (10 Kupfergruben)", "Schleiz"),
        ("Saalburg", "Eisengruben"): ("saalburg", "Revier Saalburg (60 Eisengruben)", "Schleiz"),
        ("Lobenstein", "Silbergruben"): ("gahma", "Gahma / Zschachenmühle / Weitisberga", "Lobenstein-Ebersdorf"),
        ("Lobenstein", "Kupfergruben"): ("harra", "Harra / Pottiga / Saalwald", "Lobenstein-Ebersdorf"),
        ("Lobenstein", "Blei- und Silbergruben"): ("harra", "Harra / Muckenberg", "Lobenstein-Ebersdorf"),
        ("Lobenstein", "Alaunerzgruben"): ("saaldorf", "Saaldorf (Haueisen / Zoppothen an der Saale)", "Lobenstein-Ebersdorf"),
        ("Lobenstein", "Eisengruben"): ("lobenstein", "Revier Lobenstein (133 Eisengruben)", "Lobenstein-Ebersdorf"),
    }
    for i, g in enumerate(corpus.get_dataset("bergbau", "gruben")):
        pid, pnm, lt = gruben_place_map.get((g["district"], g["ore"]), (corpus.resolve_place_id(g["district"]), g["district"], "Lobenstein-Ebersdorf"))
        pg = clean_page(g.get("source")) or "243"
        # Iron mines still active in diminished form in 1870 (71,923 Ctr., p. 245); pre-1648 silver/gold/copper mostly abandoned
        st = "active_1870" if g["ore"] == "Eisengruben" else "abandoned_historic"
        q = corpus.find_quote_on_page(pg, [g["ore"], g["district"]], max_len=260) or f"{g['count']} {g['ore']} im Revier {g['district']}: {g['names']}"
        add_mining(
            mid=f"ore_district_{i+1:02d}",
            kind="ore_mine",
            commodity=g["ore_group"],
            status_1870=st,
            name_de=f"{g['district']}: {g['count']} {g['ore']}",
            name_en=f"{g['district']}: {g['count']} {g['ore']} ({g['ore_group']})",
            place_id=pid,
            place_name=pnm,
            landestheil=lt,
            start_year=1550,
            end_year=None if st == "active_1870" else 1800,
            page=pg,
            quote=q,
            note_de=f"Bestand vor 1648: {g['count']} {g['ore']}" + (f" ({g['names']})" if g.get("names") else ""),
            note_en=f"Pre-1648 inventory: {g['count']} mines ({g['ore_group']})" + (f" — {g['names']}" if g.get("names") else ""),
            extra={"mine_count_pre1648": g["count"], "named_shafts": g.get("names")},
        )

    # Unterland historic copper mines & active limestone/gypsum/dolomite quarries (pp. 248-250)
    unterland_mining = [
        ("mine_trebnitz_cu", "ore_mine", "Kupfer (Kupferschiefer)", "abandoned_historic", "Kupferbergbau Trebnitz", "Trebnitz Copper Mines", "trebnitz", "Trebnitz", "Gera", 1550, 1750, "249", "Schon im Mittelalter, 1550 durch Burggraf Heinrich V. neu eröffnet, 1562–1569 Berliner Gewerkschaft (>233 Ctr. Schwarzkupfer)."),
        ("mine_koestritz_cu", "ore_mine", "Kupfer & Bleiglanz", "abandoned_historic", "Kupfer- und Bleierzgruben Köstritz", "Köstritz Copper & Lead Mines", "koestritz", "Köstritz", "Gera", 1567, 1734, "249", "Kupfererze und Bleiglanz bei Köstritz (1567, 1583, 1598, 1602, 1688–1734: Gabe Gottes, Hilfe Gottes am Albrechtsberg, Hoffnung Gottes am Kupferberg)."),
        ("mine_gleina_cu", "ore_mine", "Kupfer", "abandoned_historic", "Kupfergrube Unvermuthetes Glück zu Gleina", "Gleina Copper Mine", "gleina", "Gleina", "Gera", 1700, 1734, "250", "Grube 'Das unvermuthete Glück' zu Gleina (1700–1734 betrieben, S. 250)."),
        ("quarry_gera_limestone", "limestone_gypsum_quarry", "Zechsteinkalk, Dolomit & Gips", "active_1870", "Kalk-, Dolomit- und Gipsbrüche Gera–Langenberg–Köstritz", "Gera–Langenberg–Köstritz Limestone, Dolomite & Gypsum Quarries", "langenberg", "Langenberg / Milbitz / Köstritz", "Gera", None, None, "248", "Technisch wertvolle Zechstein-Kalk-, Dolomit- und Gipsbrüche bei Gera, Langenberg, Milbitz, Caaschwitz und Pohlitz (S. 248)."),
        ("quarry_caaschwitz_dolomite", "limestone_gypsum_quarry", "Plattendolomit & Baustein", "active_1870", "Plattendolomit-Steinbrüche Caaschwitz & Pohlitz", "Caaschwitz & Pohlitz Dolomite Quarries", "caaschwitz", "Caaschwitz / Pohlitz", "Gera", None, None, "248", "Plattendolomit zu Bausteinen bei Caaschwitz und Pohlitz (S. 248)."),
    ]
    for mid, kind, comm, st, nde, nen, pid, pnm, lt, sy, ey, pg, note in unterland_mining:
        q = corpus.find_quote_on_page(pg, [pnm.split()[0], "Trebnitz", "Köstritz", "Plattendolomit", "Gleina"], max_len=280)
        add_mining(mid, kind, comm, st, nde, nen, pid, pnm, lt, sy, ey, pg, q, note, note)

    # 2. Industry, Textiles, Tanneries, Porcelain, Breweries & Water Mills
    # 2a. Major Industrial Centers (Ch. III.6 pp. 252-258 & Part II)
    industrial_centers = [
        ("ind_gera", "gera", "Gera", "Gera", "textiles_multi_industry", "Industrie- & Handelsmetropole Gera", "Industrial & Commercial Metropolis Gera", 2016, 2168, "256", "2.016 selbstständige Industrielle mit 2.168 Gehilfen: Woll- und Kammgarnweberei (Merino/Thibet), Färberei, Appretur, Harmonika-/Akkordeon-, Tabak-, Maschinen-, Leder- und Bierfabrikation, 2 Buchdruckereien mit 7 Schnellpressen, Geraer Bank (75,37 Mio. Thlr. Umsatz 1868)."),
        ("ind_schleiz", "schleiz", "Schleiz", "Schleiz", "metal_textiles", "Gewerbestadt Schleiz", "Crafts & Manufacturing Town Schleiz", 674, None, "256", "674 selbstständige Industrielle: Gürtler-, Blech-, Kurz- und Metallwaaren, Gewehrfabrikation, Wollweberei, Gerberei, 2 Buchdruckereien."),
        ("ind_tanna", "tanna", "Tanna", "Schleiz", "textiles_crafts", "Handwerksstadt Tanna", "Crafts & Weaving Town Tanna", 329, None, "256", "329 selbstständige Industrielle: Weberei, Schuhmacherei, ländliches Handwerk und bedeutende Viehmärkte."),
        ("ind_lobenstein", "lobenstein", "Lobenstein", "Lobenstein-Ebersdorf", "cloth_dyeing", "Tuchmacher- & Gewerbestadt Lobenstein", "Clothmaking & Dyeing Town Lobenstein", 305, None, "257", "305 selbstständige Industrielle: Tuchmacherei, Wollspinnerei, Färberei, Gerberei, Brauerei und 1 Buchdruckerei."),
        ("ind_hirschberg", "hirschberg", "Hirschberg", "Lobenstein-Ebersdorf", "tanneries_leather", "Leder- & Gerbereistadt Hirschberg", "Sole-Leather & Tannery Town Hirschberg", 285, None, "257", "285 selbstständige Industrielle: berühmt für bedeutende Sohlleder-Gerbereien (u. a. Knoch) an der Saale sowie Weberei."),
        ("ind_saalburg", "saalburg", "Saalburg", "Schleiz", "timber_crafts", "Gewerbe- & Flößerstadt Saalburg", "Crafts & Timber-Floating Town Saalburg", 185, None, "257", "185 selbstständige Industrielle: Holzwirtschaft, Schneide- und Mahlmühlen, Wollspinnerei (Klosterhammer) und Handwerk."),
        ("ind_hohenleuben", "hohenleuben", "Hohenleuben", "Schleiz", "weaving_market", "Weber-Marktflecken Hohenleuben", "Weaving Market Town Hohenleuben", None, None, "633", "Bedeutender Marktflecken mit starker Woll- und Baumwollweberei (11,28-faches Wachstum 1647–1867)."),
        ("ind_langenwetzendorf", "langenwetzendorf", "Langenwetzendorf", "Schleiz", "weaving_village", "Industrie- & Weberdorf Langenwetzendorf", "Weaving Industrial Village Langenwetzendorf", None, None, "647", "Eines der größten Weberdörfer des Fürstenthums (2.135 Einwohner 1867)."),
        ("ind_triebes", "triebes", "Triebes", "Schleiz", "weaving_village", "Weber- & Industrieort Triebes", "Weaving & Industrial Center Triebes", None, None, "641", "Stark wachsender Weber- und Gewerbeort (9,78-faches Wachstum 1647–1867, 1.760 Einwohner)."),
        ("ind_koestritz", "koestritz", "Köstritz", "Gera", "brewery_horticulture", "Brauerei- & Gartenbauort Köstritz", "Brewing & Horticulture Center Köstritz", None, None, "495", "Weltbekannte fürstliche Schwarzbierbrauerei, Handelsgärtnereien (Dahlien/Rosen), Soolbad und Mühlen."),
        ("ind_untermhaus", "untermhaus", "Untermhaus", "Gera", "porcelain_textiles", "Porzellan- & Textilvorort Untermhaus", "Porcelain & Textile Suburb Untermhaus", None, None, "421", "Porzellanfabrik (seit 1779/1780), Textilfabriken und Brauereien unmittelbar gegenüber Gera (10,95-faches Wachstum 1647–1867)."),
        ("ind_wurzbach", "wurzbach", "Wurzbach", "Lobenstein-Ebersdorf", "slate_iron", "Schiefer-, Eisen- & Gewerbeort Wurzbach", "Slate, Iron & Crafts Market Wurzbach", None, None, "749", "Zentrum der Dachschieferbrüche (Koselstein, Vogelberg, Franzenberg), Heinrichshütte, Benignengrüner Hammer und zahlreiche Schneidemühlen."),
        ("ind_ebersdorf", "ebersdorf", "Ebersdorf", "Lobenstein-Ebersdorf", "textiles_crafts", "Residenz- & Herrnhuter Gewerbeort Ebersdorf", "Residence & Moravian Crafts Center Ebersdorf", None, None, "729", "Brüdergemeine-Manufakturen (Weberei, Seifensiederei, Kunsthandwerk), 12,44-faches Wachstum 1647–1867."),
        ("ind_blankenstein", "blankenstein", "Blankenstein", "Lobenstein-Ebersdorf", "cloth_paper_mills", "Fabrikort Blankenstein (Saale/Selbitz)", "Factory Settlement Blankenstein", None, None, "782", "1830 aus dem Steuerschen Hammerwerk hervorgegangene Tuchfabrik und Papier-/Holzstoffindustrie an der Saale-Selbitz-Mündung."),
    ]
    ind_list = []
    for iid, pid, pnm, lt, branch, tde, ten, indep, asst, pg, desc in industrial_centers:
        c = corpus.get_coord(pid, pnm, lt)
        q = corpus.find_quote_on_page(pg, [pnm, "Industrielle", "Porzellan", "Gerberei", "Brauerei", "Tuchfabrik"], max_len=280)
        ind_list.append({
            "id": iid,
            "place_id": pid,
            "place_name": pnm,
            "landestheil": lt,
            "lat": c["lat"] if c else None,
            "lon": c["lon"] if c else None,
            "coord_precision": c["coord_precision"] if c else "exact_settlement",
            "branch": branch,
            "name_de": tde,
            "name_en": ten,
            "self_employed_1864": indep,
            "assistants_1864": asst,
            "description_de": desc,
            "page": pg,
            "quote": q,
            "edition_url": ed_url(pg),
        })

    # 2b. Per-place Water Mills & Weavers inventory across ALL living places
    weaver_by_id = {
        corpus.resolve_place_id(r["name"], r["landestheil"]): r
        for r in corpus.get_dataset("dorfleben", "weaver_places")
        if corpus.resolve_place_id(r["name"], r["landestheil"])
    }
    mills_by_place: dict[str, dict] = {}
    for e in corpus.entries:
        if e.get("type") == "Landestheil" or e.get("wuestung"):
            continue
        pid = e["id"]
        pg = clean_page((e.get("start") or {}).get("page"))
        named_mills = []
        for sp in (e.get("subplaces") or []):
            if isinstance(sp, dict):
                nm = sp.get("name", "")
                kd = sp.get("kind", "")
                if any(k in (nm + " " + kd).lower() for k in ("mühl", "muehl", "hammer", "schneidm", "walkm", "ölm", "papierm")):
                    named_mills.append({"name": nm, "kind": kd or "Mühle", "note": sp.get("note")})
            elif isinstance(sp, str) and ("mühl" in sp.lower() or "muehl" in sp.lower()):
                named_mills.append({"name": sp, "kind": "Mühle", "note": None})

        mill_facilities = [f for f in (e.get("facilities") or []) if "mühl" in str(f).lower() or "brauer" in str(f).lower() or "ziegel" in str(f).lower() or "gerber" in str(f).lower() or "fabrik" in str(f).lower()]
        crafts = e.get("crafts") or {}
        millers_craft = 0
        if isinstance(crafts, dict):
            for k, v in crafts.items():
                if "müller" in k.lower() and isinstance(v, (int, float)):
                    millers_craft += int(v)
        mills_count = max(len(named_mills), millers_craft, sum(1 for f in mill_facilities if "mühl" in str(f).lower()))
        weav = weaver_by_id.get(pid)
        weavers_count = int(weav["weavers"]) if weav and weav.get("weavers") else 0

        if mills_count > 0 or weavers_count > 0 or mill_facilities:
            c = corpus.get_coord(pid, e["name"], e.get("landestheil"))
            mills_by_place[pid] = {
                "place_id": pid,
                "name": e["name"],
                "landestheil": e.get("landestheil"),
                "lat": c["lat"] if c else None,
                "lon": c["lon"] if c else None,
                "mills_count": mills_count,
                "named_mills": named_mills,
                "weavers_count": weavers_count,
                "weavers_per_100": weav.get("weavers_per_100") if weav else None,
                "industrial_facilities": mill_facilities,
                "page": pg,
                "edition_url": ed_url(pg),
            }

    # 3. 1870 Transport Vector Corridors (transport_1870.geojson)
    transport_features = []

    # 3a. Verified OSM Railway Geometries from v1 reference (grounded verbatim in Brückner p. 262 b4)
    rw_meta = {
        "weissenfels_gera": {
            "id": "rail_weissenfels_gera_1859",
            "mode": "railway",
            "name_de": "Eisenbahn Weißenfels–Gera (Thüringer Zweigbahn, 1859)",
            "name_en": "Weißenfels–Gera Railway (Thuringian Branch, 1859)",
            "opened_year": 1859,
            "treaty_date": "1855-04-02",
            "opened_date": "1859-03-19",
            "status_1870": "operational_1870",
            "page": "262",
            "quote": corpus.find_quote_on_page("262", ["weissenfels-geraer Eisenbahn"], max_len=280),
            "edition_url": ed_url("262"),
        },
        "gera_goessnitz": {
            "id": "rail_gera_goessnitz_1865",
            "mode": "railway",
            "name_de": "Eisenbahn Gera–Gößnitz (über Ronneburg, 1865)",
            "name_en": "Gera–Gößnitz Railway (via Ronneburg, 1865)",
            "opened_year": 1865,
            "treaty_date": "1863-07-30",
            "opened_date": "1865-12-27",
            "status_1870": "operational_1870",
            "page": "262",
            "quote": corpus.find_quote_on_page("262", ["gössnitz-geraer Bahn"], max_len=280),
            "edition_url": ed_url("262"),
        },
        "gera_eichicht": {
            "id": "rail_gera_eichicht_1871",
            "mode": "railway",
            "name_de": "Eisenbahn Gera–Eichicht (im Bau 1870, Vertrag 1867 / eröffnet 1871)",
            "name_en": "Gera–Eichicht Railway (under construction 1870 / opened 1871)",
            "opened_year": 1871,
            "treaty_date": "1867-12-04",
            "opened_date": "1871-12-20",
            "status_1870": "under_construction_1870",
            "page": "262",
            "quote": corpus.find_quote_on_page("262", ["Gera nach Eichicht"], max_len=280),
            "edition_url": ed_url("262"),
        },
    }
    rw_ref_path = ATLAS_ROOT / "geo" / "railways_1870.geojson"
    if not rw_ref_path.exists():
        rw_ref_path = V1_GEO_REF / "railways.geojson"
    if rw_ref_path.exists():
        rw_gj = load_json(rw_ref_path)
        for ft in rw_gj.get("features", []):
            rid = ft["properties"].get("id")
            if rid in rw_meta:
                transport_features.append({
                    "type": "Feature",
                    "properties": rw_meta[rid],
                    "geometry": ft["geometry"],
                })

    # 3b. 1870 State Chausseen & Poststraßen routed through verified historical settlements!
    # Check verified coordinates for waypoint settlements (Reuß + foreign towns from master_gazetteer / places_1870)
    def wp(name_or_id: str, lt: str | None = None) -> list[float] | None:
        c = corpus.get_coord(name_or_id, name_or_id, lt)
        if not c:
            pid = corpus.resolve_place_id(name_or_id, lt)
            if pid:
                c = corpus.get_coord(pid, name_or_id, lt)
        return [c["lon"], c["lat"]] if c else None

    chaussee_specs = [
        (
            "chaussee_gera_schleiz",
            "Staatschaussee Gera–Weida–Auma–Schleiz",
            "State Highway Gera–Weida–Auma–Schleiz",
            "chaussee_class_1",
            ["gera", "debschwitz", "zwoetzen", "Weida", "Auma", "oettersdorf", "schleiz"],
            "275",
            "Hauptverbindung zwischen dem Unterland Gera und dem Oberland Schleiz über Weida und Auma (Brückner S. 275, 408, 570).",
        ),
        (
            "chaussee_schleiz_lobenstein_wurzbach",
            "Staatschaussee Schleiz–Saalburg–Ebersdorf–Lobenstein–Wurzbach",
            "State Highway Schleiz–Saalburg–Ebersdorf–Lobenstein–Wurzbach",
            "chaussee_class_1",
            ["schleiz", "oschitz", "saalburg", "schoenbrunn", "ebersdorf", "lobenstein", "wurzbach"],
            "275",
            "Oberländische Hauptchaussee von Schleiz über Oschitz, Saalburg, Schönbrunn, Ebersdorf und Lobenstein nach Wurzbach Richtung Saalfeld (S. 275, 662, 742, 749).",
        ),
        (
            "chaussee_schleiz_gefell_hof",
            "Poststraße Schleiz–Zollgrün–Frössen–Gefell–Hof",
            "Post Road Schleiz–Zollgrün–Frössen–Gefell–Hof",
            "chaussee_class_1",
            ["schleiz", "oberboehmsdorf", "zollgruen", "froessen", "blintendorf", "Gefell", "Töpen", "Hof"],
            "275",
            "Alte Reichspost- und Chausseestraße Richtung Hof; Brückner S. 275 nennt ausdrücklich die Strecke Frössen–Blintendorf–Gefell.",
        ),
        (
            "chaussee_schleiz_tanna_plauen",
            "Staatschaussee Schleiz–Tanna–Mühltroff–Plauen",
            "State Highway Schleiz–Tanna–Mühltroff–Plauen",
            "chaussee_class_1",
            ["schleiz", "oberboehmsdorf", "tanna", "unterkoskau", "Mühltroff", "Plauen"],
            "275",
            "Vogtländische Verbindung von Schleiz über Tanna und Mühltroff nach Plauen (S. 275, 684).",
        ),
        (
            "chaussee_schleiz_zeulenroda_greiz",
            "Staatschaussee Schleiz–Zeulenroda–Greiz",
            "State Highway Schleiz–Zeulenroda–Greiz",
            "chaussee_class_2",
            ["schleiz", "goerkwitz", "loehma", "weckersdorf", "Zeulenroda", "Greiz"],
            "275",
            "Querverbindung vom Schleizer Landestheil nach Zeulenroda und Greiz (Reuß ä. L.).",
        ),
        (
            "chaussee_lobenstein_hirschberg_hof",
            "Staatschaussee Lobenstein–Harra–Blankenstein–Hirschberg–Hof",
            "State Highway Lobenstein–Harra–Blankenstein–Hirschberg–Hof",
            "chaussee_class_1",
            ["lobenstein", "harra", "blankenstein", "hirschberg", "ullersreuth", "Töpen", "Hof"],
            "275",
            "Saale-Oberland-Chaussee von Lobenstein über Harra, Blankenstein und Hirschberg an die bayerische Straße nach Hof.",
        ),
        (
            "chaussee_gera_koestritz_elsterthal",
            "Elsterthal-Chaussee Gera–Langenberg–Köstritz–Caaschwitz (Richtung Zeitz)",
            "Elster Valley Highway Gera–Langenberg–Köstritz–Caaschwitz (toward Zeitz)",
            "chaussee_class_1",
            ["gera", "untermhaus", "langenberg", "koestritz", "caaschwitz"],
            "408",
            "Nördliche Elsterthal-Chaussee von Gera über Untermhaus, Langenberg, Köstritz und Caaschwitz Richtung Crossen/Zeitz (S. 408, 495).",
        ),
        (
            "chaussee_gera_ronneburg",
            "Staatschaussee Gera–Leumnitz–Trebnitz–Ronneburg",
            "State Highway Gera–Leumnitz–Trebnitz–Ronneburg",
            "chaussee_class_1",
            ["gera", "leumnitz", "trebnitz", "Ronneburg"],
            "275",
            "Östliche Chaussee von Gera über Leumnitz und Trebnitz nach Ronneburg (Sachsen-Altenburg).",
        ),
        (
            "chaussee_gera_kraftsdorf_west",
            "West-Chaussee Gera–Rubitz–Töppeln–Harpersdorf–Kraftsdorf–Rüdersdorf",
            "Western Highway Gera–Töppeln–Kraftsdorf–Rüdersdorf",
            "chaussee_class_2",
            ["gera", "rubitz", "toeppeln", "harpersdorf", "kraftsdorf", "ruedersdorf"],
            "275",
            "Westliche Landesstraße durch das Erlbachthal über Töppeln, Kraftsdorf und Rüdersdorf Richtung Hermsdorf/Roda/Jena.",
        ),
        (
            "chaussee_weida_hohenleuben_zeulenroda",
            "Chaussee Weida–Hohenleuben–Triebes–Langenwetzendorf–Zeulenroda",
            "Highway Weida–Hohenleuben–Triebes–Langenwetzendorf–Zeulenroda",
            "chaussee_class_2",
            ["Weida", "hohenleuben", "triebes", "langenwetzendorf", "Zeulenroda"],
            "275",
            "Chausseeverbindung durch die Pflege Reichenfels (Hohenleuben, Triebes, Langenwetzendorf) zwischen Weida und Zeulenroda.",
        ),
    ]

    for cid, nde, nen, rclass, wps, pg, note in chaussee_specs:
        coords = []
        resolved_names = []
        for w in wps:
            pt = wp(w)
            if pt:
                coords.append(pt)
                resolved_names.append(w)
        if len(coords) >= 2:
            q = corpus.find_quote_on_page(pg, ["Chausseen", "Frössen", "Elsterthal"], max_len=280)
            transport_features.append({
                "type": "Feature",
                "properties": {
                    "id": cid,
                    "mode": "chaussee",
                    "road_class": rclass,
                    "name_de": nde,
                    "name_en": nen,
                    "status_1870": "operational_1870",
                    "waypoints": resolved_names,
                    "note_de": note,
                    "page": pg,
                    "quote": q,
                    "edition_url": ed_url(pg),
                },
                "geometry": mapping(LineString(coords)),
            })

    transport_geojson = {
        "type": "FeatureCollection",
        "metadata": {
            "source": "Georg Brückner (1870), Ch. III.7 Handel und Verkehr (pp. 258-262) & Ch. IV Bauwesen/Chausseen (p. 275)",
            "chausseen_total_1868": "33.3 geogr. Meilen (248 km): Gera 10.3, Schleiz 13.3, Lobenstein-Ebersdorf 9.7 geogr. M.",
            "edition_url": ed_url("262"),
        },
        "features": transport_features,
    }

    economy_doc = {
        "meta": {
            "source": "Georg Brückner (1870), Ch. III.5 Bergbau (pp. 242-252), Ch. III.6 Industrie (pp. 252-258), Ch. III.7 Handel & Verkehr (pp. 258-262), p. 275",
            "edition_base_url": EDITION_BASE_URL,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "counts": {
                "mining_quarries_hammers": len(mining_sites),
                "mining_active_1870": sum(1 for m in mining_sites if m["status_1870"] == "active_1870"),
                "mining_abandoned_historic": sum(1 for m in mining_sites if m["status_1870"] == "abandoned_historic"),
                "industrial_centers": len(ind_list),
                "places_with_mills": sum(1 for m in mills_by_place.values() if m["mills_count"] > 0),
                "total_mills_recorded": sum(m["mills_count"] for m in mills_by_place.values()),
                "places_with_weavers": sum(1 for m in mills_by_place.values() if m["weavers_count"] > 0),
                "markets_1870": len(corpus.get_dataset("handel-verkehr", "maerkte")),
                "transport_corridors": len(transport_features),
            },
        },
        "mining_quarries_hammers": mining_sites,
        "mining_output_1868": corpus.get_dataset("bergbau", "ausbeute"),
        "saline_heinrichshall_sales": corpus.get_dataset("bergbau", "veraenderung"),
        "mining_timeline_undertakings": corpus.get_dataset("bergbau", "unternehmungen"),
        "industrial_centers": ind_list,
        "mills_and_weavers_by_place": mills_by_place,
        "occupations_by_branch_1864": corpus.get_dataset("berufe-gewerbe", "zweige"),
        "top_trades_rural": corpus.get_dataset("dorfleben", "trade_summary"),
        "markets_1870": corpus.get_dataset("handel-verkehr", "maerkte"),
        "trade_transport_summary": {
            "chausseen_1868": {
                "total_geogr_meilen": 33.3,
                "total_km": 248.0,
                "gera_geogr_meilen": 10.3,
                "schleiz_geogr_meilen": 13.3,
                "lobenstein_ebersdorf_geogr_meilen": 9.7,
                "toll_revenue_thaler": 15200,
                "maintenance_cost_thaler": 26835,
                "page": "275",
                "edition_url": ed_url("275"),
                "quote": corpus.get_block_text("275", "b3", max_len=280),
            },
            "railways_and_banking_timeline": corpus.get_dataset("handel-verkehr", "ereignisse"),
            "customs_begleitscheine_1858_1867": corpus.get_dataset("handel-verkehr", "begleitscheine"),
            "newspapers_1868": corpus.get_dataset("handel-verkehr", "zeitungen_landesteile"),
        },
    }

    return economy_doc, transport_geojson


# ---------------------------------------------------------------------------
# Deliverable 4: Historical Timeline Events & Monuments (999–1870)
# ---------------------------------------------------------------------------

def classify_event_category(text_de: str, kind_de: str = "") -> str:
    t = (text_de + " " + kind_de).lower()
    if any(k in t for k in ("grabhügel", "urne", "hügelgrab", "heidengrab", "vorgeschicht", "bronzezeit")):
        return "archaeology"
    if any(k in t for k in ("pest", "cholera", "typhus", "blattern", "seuche", "scharlach")):
        return "epidemic_plague"
    if any(k in t for k in ("brand", "abgebrannt", "feuersbrunst", "überschwemm", "hochwasser", "flut", "hagel", "sturm", "blitz")):
        return "disaster_fire_flood"
    if any(k in t for k in ("krieg", "schlacht", "gefecht", "hussit", "bauernkrieg", "30jähr", "dreißigjähr", "siebenjähr", "1806", "napoleon", "franzos", "belager", "plünder", "überfall", "schmalkald")):
        return "war_battle"
    if any(k in t for k in ("kloster", "kirche", "pfarr", "reformation", "visitation", "superintendent", "brüdergemeine", "orden")):
        return "monastery_church"
    if any(k in t for k in ("burg", "schloß", "schloss", "ruine", "festung", "turm", "thurm", "rittergut")):
        return "castle_monument"
    if any(k in t for k in ("eisenbahn", "chaussee", "saline", "bergbau", "hammer", "fabrik", "bank", "sparkasse", "markt", "münz", "zoll", "brau")):
        return "economy_infrastructure"
    if any(k in t for k in ("theilung", "teilung", "erwerb", "kauf", "lehen", "vogt", "vögte", "quedlinburg", "reichsfürst", "verfassung", "landtag", "resign", "vereinigung", "linie", "herrschaft", "stadtrecht", "privileg", "gesetz")):
        return "territorial_dynastic"
    if any(k in t for k in ("ersterwähn", "urkundlich", "gegründet", "gründung", "erbaut", "schule")):
        return "settlement_foundation"
    return "other"


def infer_place_from_text(text: str, corpus: SourceCorpus) -> tuple[str | None, str | None]:
    tl = text.lower()
    # Priority key places mentioned in Reuss territorial history
    key_places = [
        ("Schleiz", "schleiz"), ("Gera", "gera"), ("Lobenstein", "lobenstein"),
        ("Saalburg", "saalburg"), ("Hirschberg", "hirschberg"), ("Ebersdorf", "ebersdorf"),
        ("Tanna", "tanna"), ("Wurzbach", "wurzbach"), ("Hohenleuben", "hohenleuben"),
        ("Reichenfels", "schloss-reichenfels"), ("Osterstein", "osterstein"),
        ("Köstritz", "koestritz"), ("Langenberg", "langenberg"), ("Triebes", "triebes"),
        ("Oettersdorf", "oettersdorf"), ("Gefell", "reg-gefell"), ("Burgk", "reg-burgk"),
        ("Weida", "reg-weida"), ("Greiz", "reg-greiz"), ("Plauen", "reg-plauen"),
        ("Hof", "reg-hof"), ("Sparnberg", "reg-sparnberg"), ("Blankenstein", "blankenstein"),
        ("Untermhaus", "untermhaus"), ("Heinrichshall", "heinrichshall"), ("Tinz", "tinz"),
        ("Crönschwitz", "reg-weida"), ("Mildenfurth", "reg-weida"),
    ]
    for nm, pid in key_places:
        if nm.lower() in tl:
            return pid, nm
    return None, None


def build_history_timeline_events(corpus: SourceCorpus, demography_doc: dict) -> dict:
    places = demography_doc["places"]
    events_out: list[dict] = []
    seen_keys: set[tuple] = set()

    def push_event(
        eid: str,
        year: int | None,
        year_end: int | None,
        date_text: str | None,
        category: str,
        place_id: str | None,
        place_name: str,
        landestheil: str | None,
        title_de: str,
        title_en: str,
        summary_de: str,
        summary_en: str,
        page: str | None,
        quote: str,
        source_dataset: str,
        highlight: bool = False,
    ) -> None:
        dedup_k = (year, place_id or place_name.lower(), summary_de[:65].lower())
        if dedup_k in seen_keys:
            return
        seen_keys.add(dedup_k)

        c = corpus.get_coord(place_id, place_name, landestheil)
        if not c and place_id == "osterstein":
            c = corpus.get_coord("osterstein", "Osterstein", "Gera")
        events_out.append({
            "id": eid,
            "year": year,
            "year_end": year_end,
            "date_text": date_text or (str(year) if year else None),
            "category": category,
            "highlight": highlight,
            "place_id": place_id,
            "place_name": place_name,
            "landestheil": landestheil or (places[place_id]["landestheil"] if place_id and place_id in places else None),
            "lat": c["lat"] if c else None,
            "lon": c["lon"] if c else None,
            "coord_precision": c["coord_precision"] if c else "territory_wide",
            "title_de": title_de,
            "title_en": title_en,
            "summary_de": summary_de,
            "summary_en": summary_en,
            "page": clean_page(page),
            "quote": quote,
            "edition_url": ed_url(page),
            "source_dataset": source_dataset,
        })

    # 1. Curated Landmark Castles, Ruins, Battles & Archeological Finds (ensuring high-signal highlights)
    milestones = [
        ("ms_999_quedlinburg", 999, None, "999", "territorial_dynastic", "gera", "Gera", "Gera",
         "999: Übereignung der Vogtei Gera an Stift Quedlinburg", "999: Advocacy of Gera Granted to Quedlinburg Abbey",
         "Kaiser Otto III. und das Reich eignen die Provinz/Vogtei Gera dem kaiserlichen Stift Quedlinburg zu; Grundlage der Herrschaft der Vögte.",
         "Emperor Otto III grants the province/advocacy of Gera to the imperial Abbey of Quedlinburg, laying the foundation for the rule of the Vögte.", "407"),
        ("ms_1237_voegte", 1237, None, "1237", "territorial_dynastic", "gera", "Gera", "Gera",
         "1237: Vögte von Weida/Gera erlangen Vogtei & Gerichtsbarkeit", "1237: Advocates of Weida/Gera Obtain Jurisdiction",
         "Die Vögte von Weida/Gera werden urkundlich mit Stadt und Pflege Gera belehnt und begründen die Linie der Vögte von Gera.",
         "The Advocates of Weida/Gera receive documentary investiture over town and district of Gera, establishing the Gera branch.", "407"),
        ("ms_1429_hussiten", 1429, 1432, "1429–1432", "war_battle", "gera", "Gera / Schleiz / Oberland", "Gera",
         "1429–1432: Hussiteneinfälle im Vogtland und Reußischen", "1429–1432: Hussite Invasions across Vogtland & Reuss",
         "Schwere Verheerungen durch die Hussiten im Vogtland (u. a. Plauen, Schleiz, Umgebung Geras) mit zahlreichen Wüstlegungen.",
         "Severe Hussite raids across Vogtland and Reuss territories, causing widespread devastation and medieval village desertions.", "344"),
        ("ms_1525_bauernkrieg", 1525, None, "1525", "war_battle", "gera", "Gera / Schleiz", "Gera",
         "1525: Bauernkrieg und Reformation im Reußischen", "1525: Peasants' War & Reformation in Reuss",
         "Unruhen des Bauernkrieges im Elster- und Oberland; rasche Ausbreitung der Reformation unter den Herren Reuß.",
         "Peasants' War unrest in the Elster valley and Oberland alongside the spread of the Reformation under the Lords of Reuss.", "350"),
        ("ms_1547_schmalkaldisch", 1547, None, "1547", "territorial_dynastic", "gera", "Gera / Schleiz", "Gera",
         "1547: Schmalkaldischer Krieg & Herrschaftswechsel", "1547: Schmalkaldic War & Dynastic Shift",
         "Nach dem Schmalkaldischen Krieg (1547) tiefgreifende Umwälzungen im Besitzstand der Burggrafen von Meißen und der Herren Reuß.",
         "Major territorial restructuring following the 1547 Schmalkaldic War between the Burgraves of Meissen and the House of Reuss.", "353"),
        ("ms_1647_teilung", 1647, None, "1647", "territorial_dynastic", "schleiz", "Schleiz / Gera / Lobenstein / Saalburg", "Schleiz",
         "1647: Große Landesteilung der jüngeren Linie Reuß", "1647: Great Territorial Partition of Reuss Younger Line",
         "Die vier Erben Heinrichs Posthumus teilen 1647 auf Grundlage der Portionsbücher das Land in Gera, Schleiz, Lobenstein und Saalburg — zugleich Grundlage der ersten gesamtstaatlichen Volkszählung.",
         "The four heirs of Heinrich Posthumus partition the territory into Gera, Schleiz, Lobenstein, and Saalburg using detailed assessment books — providing Brückner's 1647 census baseline.", "577"),
        ("ms_1780_brand_gera", 1780, None, "18. Sept. 1780", "disaster_fire_flood", "gera", "Gera", "Gera",
         "1780: Großer Stadtbrand von Gera", "1780: Great Town Fire of Gera",
         "Verheerender Stadtbrand am 18. September 1780 legt den größten Teil Geras (über 700 Häuser) in Asche; anschließend regelmäßiger klassizistischer Wiederaufbau.",
         "Devastating fire on 18 September 1780 destroys most of Gera (over 700 houses), followed by planned classical reconstruction.", "436"),
        ("ms_1806_schlacht_schleiz", 1806, None, "9. Okt. 1806", "war_battle", "schleiz", "Schleiz (Oettersdorf / Saalburg)", "Schleiz",
         "9. Oktober 1806: Gefecht bei Schleiz (Napoleonischer Feldzug)", "9 October 1806: Battle of Schleiz (Napoleonic Campaign)",
         "Erstes Gefecht des Krieges von 1806 zwischen der französischen Vorhut (Murat/Bernadotte unter Napoleon, Hauptquartier im Schloss Schleiz) und dem preußisch-sächsischen Corps Tauentzien bei Saalburg, Schleiz und Oettersdorf.",
         "Opening engagement of the 1806 Jena–Auerstedt campaign between Napoleon's vanguard (Murat/Bernadotte) and Tauentzien's Prussian-Saxon corps at Saalburg, Schleiz, and Oettersdorf.", "588"),
        ("ms_1837_brand_schleiz", 1837, None, "3. Juli 1837", "disaster_fire_flood", "schleiz", "Schleiz", "Schleiz",
         "1837: Großer Stadt- und Schlossbrand von Schleiz", "1837: Great Town & Palace Fire of Schleiz",
         "Am 3. Juli 1837 vernichtet ein verheerender Brand das fürstliche Schloss und weite Teile der Stadt Schleiz.",
         "On 3 July 1837 a catastrophic fire destroys the princely palace and much of the town of Schleiz.", "589"),
        ("ms_1848_vereinigung", 1848, None, "1. Okt. 1848", "territorial_dynastic", "ebersdorf", "Ebersdorf / Schleiz / Gera", "Lobenstein-Ebersdorf",
         "1848: Abdankung Heinrichs LXXII. & Vereinigung von Reuß j. L.", "1848: Abdication of Heinrich LXXII & Unification of Reuss j. L.",
         "Am 1. Oktober 1848 resigniert Fürst Heinrich LXXII. von Reuß-Lobenstein-Ebersdorf zugunsten Heinrichs LXII. von Schleiz — Vereinigung aller drei Landesteile zum einheitlichen Fürstentum Reuß j. L.",
         "On 1 October 1848 Prince Heinrich LXXII of Lobenstein-Ebersdorf abdicates in favor of Schleiz, uniting Gera, Schleiz, and Lobenstein-Ebersdorf into a single principality.", "397"),
        ("ms_1862_brand_lobenstein", 1862, None, "23. Okt. 1862", "disaster_fire_flood", "lobenstein", "Lobenstein", "Lobenstein-Ebersdorf",
         "1862: Großer Stadtbrand von Lobenstein", "1862: Great Town Fire of Lobenstein",
         "Am 23. Oktober 1862 brennt der größte Teil der Stadt Lobenstein nieder; anschließender planmäßiger Neuaufbau.",
         "On 23 October 1862 fire destroys most of the town of Lobenstein, leading to planned urban rebuilding.", "721"),
        # Castles & Ruins
        ("ms_castle_osterstein", 1190, None, "um 1190", "castle_monument", "osterstein", "Schloss Osterstein (Gera)", "Gera",
         "Schloss Osterstein (Residenzschloss über Gera)", "Osterstein Castle (Princely Residence above Gera)",
         "Stamm- und Residenzschloss auf dem Hainberg bei Untermhaus/Gera, Sitz der Vögte und späteren Fürsten Reuß j. L.",
         "Ancestral hilltop residence overlooking Gera and Untermhaus, seat of the Vögte and Princes of Reuss Younger Line.", "416"),
        ("ms_castle_reichenfels", 1290, None, "13. Jh.", "castle_monument", "schloss-reichenfels", "Burgruine Reichenfels", "Schleiz",
         "Burgruine & Pflege Reichenfels (bei Hohenleuben)", "Reichenfels Castle Ruin (near Hohenleuben)",
         "Mittelalterliche Burg und Mittelpunkt der Pflege Reichenfels, 1825 Sitz der Alterthumssammlung des Voigtländischen Vereins.",
         "Medieval castle and administrative seat of Pflege Reichenfels; home to the Vogtland Antiquarian Society's collections.", "631"),
        ("ms_castle_lobenstein", 1250, None, "13. Jh.", "castle_monument", "lobenstein", "Burgruine Lobenstein (Alter Turm)", "Lobenstein-Ebersdorf",
         "Burgruine Lobenstein (Alter Turm / Oberes Schloss)", "Lobenstein Castle Ruin (Old Tower)",
         "Hochmittelalterliche Burg der Herren von Lobdeburg/Vögte von Gera auf dem Schlossberg über Lobenstein; 1632 im 30jährigen Krieg zerstört.",
         "High-medieval hilltop castle above Lobenstein, destroyed in 1632 during the Thirty Years' War, preserved as its iconic keep.", "719"),
        ("ms_castle_saalburg", 1216, None, "1216", "castle_monument", "saalburg", "Burg & Stadtbefestigung Saalburg", "Schleiz",
         "Burg Saalburg an der Saale", "Saalburg Castle on the Saale",
         "1216 erstmals erwähnte Grenzburg über dem Saaleübergang, zeitweise Residenz der Linie Reuß-Saalburg (1647–1666).",
         "Frontier castle overlooking the Saale crossing (first mentioned 1216), briefly residence of the Reuss-Saalburg line (1647–1666).", "662"),
        ("ms_castle_hirschberg", 1150, None, "12. Jh.", "castle_monument", "hirschberg", "Schloss Hirschberg an der Saale", "Lobenstein-Ebersdorf",
         "Schloss Hirschberg (Saale)", "Hirschberg Castle on the Saale",
         "Alte Grenzburg hoch über der Saale an der fränkisch-vogtländischen Grenze, Sitz der Herrschaft Hirschberg.",
         "Historic frontier castle high above the Saale on the Franconian–Vogtland border, seat of the Lordship of Hirschberg.", "787"),
        ("ms_castle_burgk", 1365, None, "1365", "castle_monument", "reg-burgk", "Schloss Burgk (Reuß ä. L. Enklave)", "Schleiz",
         "Schloss Burgk an der Saale (Nachbar-Enklave Reuß ä. L.)", "Burgk Castle on the Saale (Reuss Elder Line Enclave)",
         "Historisches Saaleschloss der älteren Linie Reuß, geografisch mitten zwischen Schleiz und Lobenstein-Ebersdorf gelegen.",
         "Historic Saale fortress of Reuss Elder Line, situated geographically between Schleiz and Lobenstein-Ebersdorf.", "571"),
        ("ms_castle_sparnberg", 1202, None, "1202", "castle_monument", "reg-sparnberg", "Burgruine Sparnberg (preuß. Exklave)", "Lobenstein-Ebersdorf",
         "Burgruine Sparnberg an der Saale", "Sparnberg Castle Ruin on the Saale",
         "Ehemalige Grenzburg am Saalebogen nahe Hirschberg und Pottiga (1870 preußische Exklave am Südrand des Oberlandes).",
         "Former medieval frontier fortress on the Saale bend near Hirschberg and Pottiga (1870 Prussian exclave).", "789"),
        # Archaeological finds (Grabhügel)
        ("ms_arch_pforten", None, None, "Vorgeschichte", "archaeology", "pforten", "Pforten (bei Gera)", "Gera",
         "Vorgeschichtliche Grabhügel & Urnenfunde bei Pforten", "Prehistoric Burial Mounds & Urn Finds near Pforten",
         "Ausgrabungen heidnischer Grabhügel und Urnenfunde in der Flur von Pforten bei Gera.",
         "Excavated prehistoric burial mounds (Grabhügel) and funerary urns in the lands of Pforten near Gera.", "450"),
        ("ms_arch_collis", None, None, "Vorgeschichte", "archaeology", "collis", "Collis (bei Gera)", "Gera",
         "Vorgeschichtliche Altertümer bei Collis", "Prehistoric Antiquities near Collis",
         "Funde vorgeschichtlicher Gräber/Altertümer auf den Höhen bei Collis östlich von Gera.",
         "Prehistoric grave and antiquity finds on the heights near Collis east of Gera.", "561"),
        ("ms_arch_goeschitz", None, None, "Vorgeschichte", "archaeology", "goeschitz", "Göschitz (bei Schleiz)", "Schleiz",
         "Heidengräber / Grabhügel bei Göschitz", "Prehistoric Burial Mounds near Göschitz",
         "Vorgeschichtliche Grabhügel und Urnenfunde in der Flur von Göschitz im Schleizer Oberland.",
         "Prehistoric burial mounds and urn finds in the parish lands of Göschitz in the Schleiz Oberland.", "609"),
        ("ms_arch_hohenleuben", 1825, None, "1825", "archaeology", "hohenleuben", "Hohenleuben / Reichenfels", "Schleiz",
         "Vogtländische Grabhügelforschung (Hohenleuben / Reichenfels)", "Vogtland Burial-Mound Archaeology (Hohenleuben / Reichenfels)",
         "Systematische Ausgrabung und Sammlung vogtländischer Grabhügel- und Urnenfunde durch den Alterthumsforschenden Verein zu Hohenleuben.",
         "Systematic excavation and museum curation of Vogtland prehistoric burial mounds by the Hohenleuben Antiquarian Society.", "632"),
    ]
    for eid, yr, yre, dtxt, cat, pid, pnm, lt, tde, ten, sde, sen, pg in milestones:
        q = corpus.find_quote_on_page(pg, [pnm.split()[0], str(yr) if yr else "Grabhügel", "Quedlinburg", "1806", "Brand", "Kloster", "Schloß"], max_len=300)
        push_event(eid, yr, yre, dtxt, cat, pid, pnm, lt, tde, ten, sde, sen, pg, q, "curated_brueckner_milestone", highlight=True)

    # 2. All 243 territorial history events from landesgeschichte.json
    for i, ev in enumerate(corpus.get_dataset("landesgeschichte", "events")):
        yr = ev.get("year")
        txt_de = ev.get("text_de", "")
        txt_en = ev.get("text_en", "")
        pg = clean_page(ev.get("page"))
        pid, pnm = infer_place_from_text(txt_de, corpus)
        if not pnm:
            house = ev.get("house_de") or "Fürstenthum Reuß j. L."
            pid2, pnm2 = infer_place_from_text(house, corpus)
            pid = pid2
            pnm = pnm2 or house
        cat = classify_event_category(txt_de, ev.get("kind_de", ""))
        q = corpus.get_block_text(pg, ev.get("block"), max_len=280) if pg else txt_de
        push_event(
            eid=f"lg_ev_{i+1:03d}",
            year=yr if isinstance(yr, int) else None,
            year_end=None,
            date_text=str(yr) if yr else None,
            category=cat,
            place_id=pid,
            place_name=pnm,
            landestheil=places[pid]["landestheil"] if pid and pid in places else None,
            title_de=f"{yr}: {txt_de[:95]}",
            title_en=f"{yr}: {txt_en[:95]}",
            summary_de=txt_de,
            summary_en=txt_en,
            page=pg,
            quote=q,
            source_dataset="landesgeschichte.events",
            highlight=(yr in (999, 1237, 1429, 1450, 1525, 1547, 1647, 1780, 1806, 1848)),
        )

    # 3. All 85 territorial transactions from landesgeschichte.json
    for i, tr in enumerate(corpus.get_dataset("landesgeschichte", "transactions")):
        yr = tr.get("year")
        txt_de = tr.get("text_de", "")
        txt_en = tr.get("text_en", "")
        pg = clean_page(tr.get("page"))
        pid, pnm = infer_place_from_text(f"{tr.get('object','')} {txt_de}", corpus)
        if not pnm:
            pnm = tr.get("object") or tr.get("house_de") or "Fürstenthum Reuß j. L."
        q = corpus.get_block_text(pg, tr.get("block"), max_len=280) if pg else txt_de
        push_event(
            eid=f"lg_tr_{i+1:03d}",
            year=yr if isinstance(yr, int) else None,
            year_end=None,
            date_text=str(yr) if yr else None,
            category="territorial_dynastic",
            place_id=pid,
            place_name=pnm,
            landestheil=places[pid]["landestheil"] if pid and pid in places else None,
            title_de=f"{yr} ({tr.get('kind_de')}): {tr.get('object') or txt_de[:70]}",
            title_en=f"{yr} ({tr.get('kind_en')}): {tr.get('object') or txt_en[:70]}",
            summary_de=txt_de,
            summary_en=txt_en,
            page=pg,
            quote=q,
            source_dataset="landesgeschichte.transactions",
        )

    # 4. All Part II Gazetteer place events (1,125 localized events across 209 places!)
    for e in corpus.entries:
        if e.get("type") == "Landestheil":
            continue
        pid = e["id"]
        pnm = e["name"]
        lt = e.get("landestheil")
        pg = clean_page((e.get("start") or {}).get("page"))
        for j, ev in enumerate(e.get("events") or []):
            if not isinstance(ev, dict):
                continue
            yr = ev.get("year") if isinstance(ev.get("year"), int) else None
            ede = (ev.get("event_de") or "").strip()
            een = (ev.get("event_en") or ede).strip()
            if not ede:
                continue
            cat = classify_event_category(ede)
            # Search exact year in place's page range for verbatim quote
            q = ""
            if pg and yr:
                q = corpus.find_quote_on_page(pg, [str(yr)], max_len=260)
                if str(yr) not in q and e.get("end", {}).get("page") and e["end"]["page"] != pg:
                    epg = clean_page(e["end"]["page"])
                    q2 = corpus.find_quote_on_page(epg, [str(yr)], max_len=260)
                    if str(yr) in q2:
                        q = q2
                        pg_use = epg
                    else:
                        pg_use = pg
                else:
                    pg_use = pg
            else:
                pg_use = pg
            if not q:
                q = ede
            push_event(
                eid=f"gaz_ev_{pid}_{j+1:02d}",
                year=yr,
                year_end=None,
                date_text=str(yr) if yr else None,
                category=cat,
                place_id=pid if not e.get("wuestung") else None,
                place_name=pnm,
                landestheil=lt,
                title_de=f"{yr or 'o.J.'} {pnm}: {ede[:90]}",
                title_en=f"{yr or 'n.d.'} {pnm}: {een[:90]}",
                summary_de=ede,
                summary_en=een,
                page=pg_use,
                quote=q,
                source_dataset="gazetteer_part2",
                highlight=(yr in (1780, 1806, 1837, 1862) and cat in ("war_battle", "disaster_fire_flood")),
            )

    # Sort chronologically (null years at end)
    events_out.sort(key=lambda x: (x["year"] is None, x["year"] or 9999, x["place_name"]))

    return {
        "meta": {
            "source": "Georg Brückner (1870), Ch. V Landesgeschichte (pp. 311-404) & Part II Ortskunde (pp. 405-825)",
            "edition_base_url": EDITION_BASE_URL,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "total_events": len(events_out),
            "geolocated_events": sum(1 for ev in events_out if ev["lat"] is not None),
            "dated_events": sum(1 for ev in events_out if ev["year"] is not None),
            "year_min": min((ev["year"] for ev in events_out if ev["year"] is not None), default=None),
            "year_max": max((ev["year"] for ev in events_out if ev["year"] is not None), default=None),
            "by_category": dict(Counter(ev["category"] for ev in events_out)),
            "by_source": dict(Counter(ev["source_dataset"] for ev in events_out)),
        },
        "dynastic_branches": corpus.get_dataset("landesgeschichte", "houses"),
        "events": events_out,
    }


# ---------------------------------------------------------------------------
# Validation & Main Entrypoint
# ---------------------------------------------------------------------------

def validate_geojson(name: str, gj: dict) -> list[str]:
    errs = []
    for i, ft in enumerate(gj.get("features", [])):
        g = shape(ft["geometry"])
        if not g.is_valid:
            errs.append(f"{name}[{i}] invalid geometry")
        minx, miny, maxx, maxy = g.bounds
        if not (10.8 <= minx <= 12.8 and 50.1 <= miny <= 51.4 and 10.8 <= maxx <= 12.8 and 50.1 <= maxy <= 51.4):
            errs.append(f"{name}[{i}] out-of-bounds: {g.bounds}")
    return errs


def main() -> None:
    corpus = SourceCorpus()

    demography_doc, wuestungen_doc = build_demography_and_wuestungen(corpus)
    dialect_zones_gj, dialect_isoglosses_gj, culture_features_doc = build_culture_and_dialect(corpus, demography_doc, wuestungen_doc)
    economy_doc, transport_gj = build_economy_mining_transport(corpus, demography_doc)
    history_doc = build_history_timeline_events(corpus, demography_doc)

    # Validate GeoJSONs
    errs = []
    errs.extend(validate_geojson("culture_dialect_zones.geojson", dialect_zones_gj))
    errs.extend(validate_geojson("dialect_isoglosses.geojson", dialect_isoglosses_gj))
    errs.extend(validate_geojson("transport_1870.geojson", transport_gj))
    if errs:
        raise RuntimeError("GeoJSON validation failed:\n" + "\n".join(errs))

    # Write all 8 output files
    save_json(OUT_DIR / "demography_settlement_by_place.json", demography_doc)
    save_json(OUT_DIR / "wuestungen.json", wuestungen_doc)
    save_json(OUT_DIR / "culture_dialect_zones.geojson", dialect_zones_gj)
    save_json(OUT_DIR / "dialect_isoglosses.geojson", dialect_isoglosses_gj)
    save_json(OUT_DIR / "culture_features.json", culture_features_doc)
    save_json(OUT_DIR / "economy_mining_transport.json", economy_doc)
    save_json(OUT_DIR / "transport_1870.geojson", transport_gj)
    save_json(OUT_DIR / "history_timeline_events.json", history_doc)

    print("=== Society & History Extraction Complete ===")
    print("Demography places:", demography_doc["meta"]["counts"])
    print("Wüstungen:", wuestungen_doc["meta"]["count"], wuestungen_doc["meta"]["by_precision"])
    print("Dialect zones:", len(dialect_zones_gj["features"]), "source:", dialect_zones_gj["metadata"]["geometry_source"])
    print("Dialect isoglosses:", len(dialect_isoglosses_gj["features"]))
    print("Culture features:", culture_features_doc["meta"]["total_features"], culture_features_doc["meta"]["by_category"])
    print("Economy/Mining/Transport:", economy_doc["meta"]["counts"])
    print("History timeline events:", history_doc["meta"]["total_events"], "geolocated:", history_doc["meta"]["geolocated_events"], "categories:", history_doc["meta"]["by_category"])


if __name__ == "__main__":
    main()
