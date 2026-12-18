import os
os.environ["MPLBACKEND"] = "Agg"

import json
import math
import pathlib
import re
from collections import defaultdict

import contourpy
import numpy as np
from scipy.ndimage import gaussian_filter
from scipy.spatial import Voronoi, cKDTree
from shapely.geometry import (
    LineString,
    MultiLineString,
    MultiPolygon,
    Point,
    Polygon,
    box,
    mapping,
    shape,
)
from shapely.ops import linemerge, polygonize, unary_union
from shapely.validation import make_valid

ROOT = pathlib.Path(r"C:\Users\totom\Projects\reuss-historischer-atlas")
EDITION = pathlib.Path(r"C:\Users\totom\Projects\reuss-edition\data")
V1_GEO = pathlib.Path(r"C:\Users\totom\Projects\reuss-gis-atlas\geo")
GEO_DIR = ROOT / "geo"
GEO_DIR.mkdir(parents=True, exist_ok=True)

EDITION_BASE_URL = "https://maelkolb.github.io/Thuringia-digital-edition"
PREUSS_FUSS_M = 0.3766242
MORGEN_TO_KM2 = 0.00255322

# Reference projection center (local Transverse-Equirectangular metric projection in km)
LAT0 = 50.65
LON0 = 11.85
COS_LAT0 = math.cos(math.radians(LAT0))
KM_PER_LAT = 111.195
KM_PER_LON = 111.195 * COS_LAT0


def to_km(lon, lat):
    return ((lon - LON0) * KM_PER_LON, (lat - LAT0) * KM_PER_LAT)


def to_lonlat(x, y):
    return (round(LON0 + x / KM_PER_LON, 5), round(LAT0 + y / KM_PER_LAT, 5))


def haversine_km(lat1, lon1, lat2, lon2):
    R = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


def norm_key(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower())


def norm_ascii(s: str) -> str:
    t = norm_key(s)
    for a, b in [("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")]:
        t = t.replace(a, b)
    t = re.sub(r"[^a-z0-9 ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


# =============================================================================
# 1. VERIFIED COORDINATE OVERRIDES (OSM Nominatim / Overpass / Wikidata / Brückner 1851-55 Triangulation)
# =============================================================================
VERIFIED_COORD_OVERRIDES = {
    # Verified in v1 (reuss-gis-atlas) + upgraded 18 coarse 1-arcmin GeoNames coords via OSM Overpass/Nominatim/Brückner
    "naundorf": {"lat": 50.91394, "lon": 12.19120, "source": "OSM Nominatim (node/2178404930; Nauendorf bei Großenstein)"},
    "reichenbach": {"lat": 50.94619, "lon": 12.08474, "source": "OSM Nominatim (node/283051000; Gera-Reichenbach)"},
    "cuba": {"lat": 50.88620, "lon": 12.06940, "wikidata": "Q1142864", "source": "Wikidata Q1142864 / OSM Nominatim (Gera-Cuba)"},
    "roschitz": {"lat": 50.90780, "lon": 12.08321, "source": "OSM Nominatim (Gera-Roschütz)"},
    "pforten": {"lat": 50.85826, "lon": 12.09036, "source": "OSM Nominatim (Gera-Pforten)"},
    "duerrenberg": {"lat": 50.91713, "lon": 12.01090, "source": "OSM Nominatim (Dürrenberg, Hartmannsdorf/Bad Köstritz)"},
    "koestritzer-bahnhof": {"lat": 50.93168, "lon": 12.02891, "source": "OSM Nominatim (Bahnhof Bad Köstritz)"},
    "heinrichshall": {"lat": 50.92967, "lon": 12.03857, "source": "OSM Nominatim (Heinrichshall, Bad Köstritz)"},
    "chemische-fabrik": {"lat": 50.92866, "lon": 12.03894, "source": "OSM Nominatim (Chemiewerk Heinrichshall, Bad Köstritz)"},
    "goldener-kranich": {"lat": 50.93378, "lon": 12.08830, "source": "OSM Nominatim (node/7061724425; Am Trotz bei Reichenbach/Gera)"},
    "culm": {"lat": 50.92162, "lon": 12.15606, "source": "OSM Nominatim (Culm, Brahmenau)"},
    "kleinfalke": {"lat": 50.81260, "lon": 12.13210, "wikidata": "Q1311543", "source": "Wikidata Q1311543 / OSM Nominatim (Gera-Kleinfalke)"},
    "wuestfalke": {"lat": 50.81200, "lon": 12.13070, "wikidata": "Q2597157", "source": "Wikidata Q2597157 (Gera-Wüstfalke)"},
    "schloss-reichenfels": {"lat": 50.70719, "lon": 12.03888, "source": "OSM Nominatim (Burgruine Reichenfels, Hohenleuben)"},
    "neuaergerniss": {"lat": 50.65876, "lon": 12.05577, "source": "OSM Nominatim (Neuärgerniß, Langenwetzendorf)"},
    "niederboehmsdorf": {"lat": 50.66427, "lon": 12.02398, "source": "OSM Nominatim (Niederböhmersdorf, Zeulenroda-Triebes)"},
    "roedel": {"lat": 50.96185, "lon": 12.12256, "source": "OSM Nominatim (Naturschutzgebiet Rödel, Gera)"},
    "triemsdorf": {"lat": 50.62175, "lon": 11.82984, "source": "OSM Nominatim (Triemsdorf, Oettersdorf)"},
    "wuestenhain": {"lat": 50.92602, "lon": 12.13751, "source": "OSM Overpass (Wüstenhain, Brahmenau/Dorna)"},
    # Upgraded 1-arcmin coarse GeoNames settlements to verified OSM / Brückner triangulation coords:
    "osterstein": {"lat": 50.88107, "lon": 12.06292, "source": "OSM Nominatim (Schloss Osterstein, Gera)"},
    "oberroeppisch": {"lat": 50.83494, "lon": 12.06544, "source": "OSM Overpass (node/4946358063; Gera-Oberröppisch)"},
    "hundhaupten": {"lat": 50.83095, "lon": 11.98889, "source": "OSM Overpass (node/2187249520; Hundhaupten)"},
    "caaschwitz": {"lat": 50.94862, "lon": 11.99484, "source": "OSM Overpass (node/2173395428; Caaschwitz)"},
    "lichtenberg": {"lat": 50.83018, "lon": 12.14205, "source": "OSM Overpass (node/252283322; Lichtenberg/Kauern)"},
    "goerkwitz": {"lat": 50.58864, "lon": 11.78738, "source": "OSM Overpass (node/1502918019; Görkwitz)"},
    "oettersdorf": {"lat": 50.59956, "lon": 11.82035, "source": "OSM Overpass (node/1502918111; Oettersdorf)"},
    "poermitz": {"lat": 50.61362, "lon": 11.80715, "source": "OSM Overpass (node/1502918117; Pörmitz)"},
    "goeschitz": {"lat": 50.62620, "lon": 11.86949, "source": "OSM Overpass (node/1502918020; Göschitz)"},
    "dittersdorf": {"lat": 50.64333, "lon": 11.81715, "source": "OSM Overpass (node/1502917957; Dittersdorf)"},
    "tegau": {"lat": 50.64872, "lon": 11.86235, "source": "OSM Overpass (node/1502918170; Tegau)"},
    "goettendorf": {"lat": 50.66209, "lon": 12.07394, "source": "OSM Overpass (node/197921931; Göttendorf)"},
    "weissendorf": {"lat": 50.67556, "lon": 12.00029, "source": "OSM Overpass (node/240065936; Weißendorf)"},
    "schlegel": {"lat": 50.40523, "lon": 11.61969, "source": "OSM Overpass (node/240049907; Schlegel bei Lobenstein)"},
    "harra": {"lat": 50.41796, "lon": 11.68282, "source": "OSM Overpass (node/240025106; Harra)"},
    "lerchenhuegel": {"lat": 50.43021, "lon": 11.73699, "source": "Brückner 1870 p. 6 Prussian Triangulation (Lerchenhügel, Ferro->WGS84)"},
}

INVALID_UPSTREAM_COORDS = {"etzdorf", "hohendorf", "dittersdorf-tanna"}

# Micro-sites (castles, railway station, factory, single tavern) mapped to their host village's Flur
NON_FLUR_HOST = {
    "osterstein": "untermhaus",
    "koestritzer-bahnhof": "pohlitz",
    "heinrichshall": "pohlitz",
    "chemische-fabrik": "pohlitz",
    "goldener-kranich": "reichenbach",
    "schloss-reichenfels": "hohenleuben",
    "wuestfalke": "kleinfalke",  # 119 m twin hamlet sharing Falka Flur with Kleinfalke
}

# =============================================================================
# 2. EXACT 1870 HISTORICAL MEMBERSHIP MAPS (DIRECT FROM BRÜCKNER 1870)
# =============================================================================
# Exclave groups (Brückner pp. 407, 570, 630, 647 fn., 706)
GERA_LICHTENBERG_EXCLAVE = {"lichtenberg", "otticha", "pohlen", "kleinfalke", "wuestfalke"}
PFLEGE_REICHENFELS_SET = {
    "hohenleuben", "schloss-reichenfels", "triebes", "weissendorf", "niederboehmsdorf",
    "langenwetzendorf", "hirschbach", "goettendorf", "neuaergerniss", "poellwitz",
}

# Exact 1870 Justizämter (Brückner p. 280: 8 Territorial-Justizämter under 2 Kreisgerichte)
GERA_I_SET = {"gera", "pforten", "debschwitz", "untermhaus", "cuba", "bieblach", "poeppeln", "osterstein"}
SCHLEIZ_II_SET = {
    "graefenwarth", "saalburg", "kulm", "wernsdorf-schleiz", "raila",
    "kuensdorf", "seubtendorf", "tanna", "frankendorf", "schilbach", "zollgruen",
    "mielesdorf", "unterkoskau", "oberkoskau", "willersdorf", "stelzen", "spielmes",
}
HIRSCHBERG_SET = {
    "hirschberg", "langgruen", "blintendorf", "goettengruen", "froessen",
    "lerchenhuegel", "pirk", "pottiga", "goeritz", "ullersreuth",
    "venzka", "moedlareuth", "gebersreuth", "dobareuth", "rothenacker",
}
# Left bank of Saale: Amt I = right (east/SE) of Titschendorf-Oberlemnitz line incl. both; Amt II = left (west/NW)
LOBENSTEIN_I_SET = {
    "lobenstein", "saaldorf", "poeritzsch", "ebersdorf", "schoenbrunn",
    "unterlemnitz", "oberlemnitz", "titschendorf", "neundorf-lobenstein",
    "lichtenbrunn", "schlegel", "seibis", "blankenstein", "kiessling", "harra",
}
LOBENSTEIN_II_SET = {
    "wurzbach", "ossla", "roettersdorf", "duerrenbach", "grumbach",
    "helmsgruen", "heinersdorf", "eliasbrunn", "ruppersdorf", "thierbach",
    "lueckenmuehle", "karolinenfield", "thimmendorf", "lothra", "altengesees",
    "gahma", "weitisberga",
}


def assign_exclave_group(pid: str, landestheil: str) -> str:
    if landestheil == "Gera":
        return "Gera-Exklave-Lichtenberg" if pid in GERA_LICHTENBERG_EXCLAVE else "Gera-Hauptland"
    if landestheil == "Schleiz":
        return "Pflege-Reichenfels-Hohenleuben" if pid in PFLEGE_REICHENFELS_SET else "Schleiz-Hauptland"
    if landestheil == "Lobenstein-Ebersdorf":
        return "Lobenstein-Ebersdorf-Oberland"
    return ""


def assign_justizamt(pid: str, landestheil: str):
    """Returns (justizamt_1870, seat, kreisgericht_1870) per Brückner p. 280-281."""
    if landestheil == "Gera":
        if pid in GERA_I_SET:
            return ("Gera I (Stadtamt)", "Gera", "Gera")
        return ("Gera II (Landamt)", "Gera", "Gera")
    if landestheil == "Schleiz":
        if pid in PFLEGE_REICHENFELS_SET:
            return ("Hohenleuben", "Hohenleuben", "Gera")
        if pid in SCHLEIZ_II_SET:
            return ("Schleiz II", "Schleiz", "Schleiz")
        return ("Schleiz I", "Schleiz", "Schleiz")
    if landestheil == "Lobenstein-Ebersdorf":
        if pid in HIRSCHBERG_SET:
            return ("Hirschberg", "Hirschberg", "Schleiz")
        if pid in LOBENSTEIN_I_SET:
            return ("Lobenstein I", "Lobenstein", "Schleiz")
        return ("Lobenstein II", "Lobenstein", "Schleiz")
    return ("", "", "")


# Exact 1870 Parochie resolution (resolves multi-hop Filials & unions per Brückner pp. 292-294 & Part II)
PAROCHIE_EXACT = {
    # Gera domestic (Ephorie Gera, p. 292)
    "gera": ("Gera", "Gera", False),
    "poeppeln": ("Gera", "Gera", False),
    "debschwitz": ("Gera", "Gera", False),
    "pforten": ("Gera", "Gera", False),
    "bieblach": ("Gera", "Gera", False),
    "tinz": ("Gera", "Gera", False),
    "lusan": ("Gera", "Gera", False),
    "oberroeppisch": ("Gera", "Gera", False),
    "untermhaus": ("Untermhaus", "Gera", False),
    "cuba": ("Untermhaus", "Gera", False),
    "osterstein": ("Untermhaus", "Gera", False),
    "zwoetzen": ("Zwötzen-Leumnitz", "Gera", False),
    "leumnitz": ("Zwötzen-Leumnitz", "Gera", False),
    "duerrenebersdorf": ("Dürrenebersdorf", "Gera", False),
    "zeulsdorf": ("Dürrenebersdorf", "Gera", False),
    "weissig": ("Dürrenebersdorf", "Gera", False),
    "waltersdorf": ("Waltersdorf", "Gera", False),
    "grosssaara": ("Großsaara", "Gera", False),
    "kleinsaara": ("Großsaara", "Gera", False),
    "geissen": ("Großsaara", "Gera", False),
    "langengrobsdorf": ("Großsaara", "Gera", False),
    "frankenthal": ("Frankenthal", "Gera", False),
    "ernsee": ("Frankenthal", "Gera", False),
    "windischenbernsdorf": ("Frankenthal", "Gera", False),
    "scheubengrobsdorf": ("Frankenthal", "Gera", False),
    "toeppeln": ("Frankenthal", "Gera", False),
    "muehlsdorf": ("Frankenthal", "Gera", False),
    "thieschitz": ("Thieschitz", "Gera", False),
    "milbitz": ("Thieschitz", "Gera", False),
    "rubitz": ("Thieschitz", "Gera", False),
    "koestritz": ("Köstritz", "Gera", False),
    "eleonorenthal": ("Köstritz", "Gera", False),
    "gleina": ("Köstritz", "Gera", False),
    "hartmannsdorf": ("Köstritz", "Gera", False),
    "duerrenberg": ("Köstritz", "Gera", False),
    "langenberg": ("Langenberg", "Gera", False),
    "stublach": ("Langenberg", "Gera", False),
    "pohlitz": ("Langenberg", "Gera", False),
    "koestritzer-bahnhof": ("Langenberg", "Gera", False),
    "heinrichshall": ("Langenberg", "Gera", False),
    "chemische-fabrik": ("Langenberg", "Gera", False),
    "roben": ("Roben", "Gera", False),
    "steinbruecken": ("Roben", "Gera", False),
    "rusitz": ("Roben", "Gera", False),
    "grossaga": ("Großaga", "Gera", False),
    "kleinaga": ("Großaga", "Gera", False),
    "lessen": ("Großaga", "Gera", False),
    "reichenbach": ("Großaga", "Gera", False),
    "goldener-kranich": ("Großaga", "Gera", False),
    "dorna": ("Dorna", "Gera", False),
    "negis": ("Dorna", "Gera", False),
    "zschippach": ("Dorna", "Gera", False),
    "culm": ("Dorna", "Gera", False),
    "groitschen": ("Dorna", "Gera", False),
    "caasen": ("Dorna", "Gera", False),
    "kretzschwitz": ("Dorna", "Gera", False),
    "seeligenstaedt": ("Dorna", "Gera", False),
    "hirschfeld": ("Hirschfeld", "Gera", False),
    "soellmnitz": ("Hirschfeld", "Gera", False),
    "lauenhain": ("Hirschfeld", "Gera", False),
    "wernsdorf": ("Hirschfeld", "Gera", False),
    "bethenhausen": ("Hirschfeld", "Gera", False),
    "schwaara": ("Schwaara", "Gera", False),
    "trebnitz": ("Schwaara", "Gera", False),
    "laasen": ("Schwaara", "Gera", False),
    # Gera foreign-affiliated border parishes (p. 292: "25 Orte zu auswärtigen Kirchen gehörig")
    "kraftsdorf": ("Kraftsdorf (S.-Altenburg)", "Auswärtig", True),
    "harpersdorf": ("Kraftsdorf (S.-Altenburg)", "Auswärtig", True),
    "kaltenborn": ("Kraftsdorf (S.-Altenburg)", "Auswärtig", True),
    "niederndorf": ("Kraftsdorf (S.-Altenburg)", "Auswärtig", True),
    "ruedersdorf": ("Rüdersdorf (S.-Altenburg)", "Auswärtig", True),
    "stuebnitz": ("Rüdersdorf (S.-Altenburg)", "Auswärtig", True),
    "gruena": ("Rüdersdorf (S.-Altenburg)", "Auswärtig", True),
    "poersdorf": ("Rüdersdorf (S.-Altenburg)", "Auswärtig", True),
    "seifartsdorf": ("Seifartsdorf (S.-Altenburg)", "Auswärtig", True),
    "caaschwitz": ("Seifartsdorf (S.-Altenburg)", "Auswärtig", True),
    "roschitz": ("Roschitz (S.-Altenburg)", "Auswärtig", True),
    "hermsdorf": ("Heukewalde (S.-Altenburg)", "Auswärtig", True),
    "naundorf": ("Großenstein (S.-Altenburg)", "Auswärtig", True),
    "waaswitz": ("Corbußen (S.-Altenburg)", "Auswärtig", True),
    "zschippern": ("Thränitz (S.-Weimar)", "Auswärtig", True),
    "collis": ("Thränitz (S.-Weimar)", "Auswärtig", True),
    "kaimberg": ("Thränitz (S.-Weimar)", "Auswärtig", True),
    "hundhaupten": ("Markersdorf (S.-Weimar)", "Auswärtig", True),
    "schoena": ("Markersdorf (S.-Weimar)", "Auswärtig", True),
    "gorlitzsch": ("Unterröppisch (S.-Weimar)", "Auswärtig", True),
    "lichtenberg": ("Niebra (Kgr. Sachsen)", "Auswärtig", True),
    "otticha": ("Niebra (Kgr. Sachsen)", "Auswärtig", True),
    "kleinfalke": ("Veitsberg (S.-Weimar)", "Auswärtig", True),
    "wuestfalke": ("Veitsberg (S.-Weimar)", "Auswärtig", True),
    "pohlen": ("Wolfersdorf (S.-Weimar)", "Auswärtig", True),
    # Schleiz domestic (Ephorie Schleiz: 20 Parochien, p. 292 & 294)
    "schleiz": ("Schleiz", "Schleiz", False),
    "oberboehmsdorf": ("Schleiz", "Schleiz", False),
    "goerkwitz": ("Schleiz", "Schleiz", False),
    "oschitz": ("Oschitz", "Schleiz", False),
    "oettersdorf": ("Oettersdorf", "Schleiz", False),
    "poermitz": ("Oettersdorf", "Schleiz", False),
    "loehma": ("Löhma", "Schleiz", False),
    "goeschitz": ("Göschitz", "Schleiz", False),
    "roedersdorf": ("Rödersdorf", "Schleiz", False),
    "tegau": ("Rödersdorf", "Schleiz", False),
    "dittersdorf": ("Dittersdorf", "Schleiz", False),
    "dragensdorf": ("Dittersdorf", "Schleiz", False),
    "pahren": ("Pahren", "Schleiz", False),
    "burkersdorf": ("Pahren", "Schleiz", False),
    "kirschkau": ("Kirschkau", "Schleiz", False),
    "loessau": ("Kirschkau", "Schleiz", False),
    "leitlitz": ("Leitlitz", "Schleiz", False),
    "weckersdorf": ("Leitlitz", "Schleiz", False),
    "hohenleuben": ("Hohenleuben", "Schleiz", False),
    "schloss-reichenfels": ("Hohenleuben", "Schleiz", False),
    "triebes": ("Triebes", "Schleiz", False),
    "weissendorf": ("Triebes", "Schleiz", False),
    "niederboehmsdorf": ("Triebes", "Schleiz", False),
    "neuaergerniss": ("Triebes", "Schleiz", False),
    "langenwolschendorf": ("Langenwolschendorf", "Schleiz", False),
    "kleinwolschendorf": ("Langenwolschendorf", "Schleiz", False),
    "saalburg": ("Saalburg", "Schleiz", False),
    "graefenwarth": ("Gräfenwarth-Kulm", "Schleiz", False),
    "kulm": ("Gräfenwarth-Kulm", "Schleiz", False),
    "wernsdorf-schleiz": ("Gräfenwarth-Kulm", "Schleiz", False),
    "raila": ("Gräfenwarth-Kulm", "Schleiz", False),
    "seubtendorf": ("Seubtendorf", "Schleiz", False),
    "kuensdorf": ("Seubtendorf", "Schleiz", False),
    "langgruen": ("Seubtendorf", "Schleiz", False),  # Lobenstein-Ebersdorf village, Filial of Seubtendorf!
    "tanna": ("Tanna", "Schleiz", False),
    "frankendorf": ("Tanna", "Schleiz", False),
    "schilbach": ("Schilbach-Zollgrün", "Schleiz", False),
    "zollgruen": ("Schilbach-Zollgrün", "Schleiz", False),
    "mielesdorf": ("Mielesdorf", "Schleiz", False),
    "unterkoskau": ("Unterkoskau", "Schleiz", False),
    "oberkoskau": ("Unterkoskau", "Schleiz", False),
    "willersdorf": ("Unterkoskau", "Schleiz", False),
    # Schleiz foreign-affiliated border parishes (p. 292: 6 Orte)
    "langenwetzendorf": ("Naitschau (Reuß ä. L.)", "Auswärtig", True),
    "hirschbach": ("Naitschau (Reuß ä. L.)", "Auswärtig", True),
    "goettendorf": ("Naitschau (Reuß ä. L.)", "Auswärtig", True),
    "poellwitz": ("Altpöllwitz (Reuß ä. L.)", "Auswärtig", True),
    "stelzen": ("Reuth (Kgr. Sachsen)", "Auswärtig", True),
    "spielmes": ("Reuth (Kgr. Sachsen)", "Auswärtig", True),
    # Lobenstein-Ebersdorf domestic (Ephorie Lobenstein: 11 Parochien, p. 292 & 294)
    "lobenstein": ("Lobenstein", "Lobenstein", False),
    "saaldorf": ("Lobenstein", "Lobenstein", False),
    "neundorf-lobenstein": ("Lobenstein", "Lobenstein", False),
    "schoenbrunn": ("Lobenstein (Diaconat Schönbrunn)", "Lobenstein", False),
    "unterlemnitz": ("Lobenstein (Diaconat Schönbrunn)", "Lobenstein", False),
    "ebersdorf": ("Ebersdorf", "Lobenstein", False),
    "heinersdorf": ("Heinersdorf", "Lobenstein", False),
    "helmsgruen": ("Heinersdorf", "Lobenstein", False),
    "oberlemnitz": ("Heinersdorf", "Lobenstein", False),
    "ruppersdorf": ("Ruppersdorf", "Lobenstein", False),
    "eliasbrunn": ("Ruppersdorf", "Lobenstein", False),
    "thierbach": ("Ruppersdorf", "Lobenstein", False),
    "altengesees": ("Altengesees", "Lobenstein", False),
    "lothra": ("Altengesees", "Lobenstein", False),
    "gahma": ("Gahma", "Lobenstein", False),
    "thimmendorf": ("Gahma", "Lobenstein", False),
    "wurzbach": ("Wurzbach", "Lobenstein", False),
    "ossla": ("Wurzbach", "Lobenstein", False),
    "roettersdorf": ("Wurzbach", "Lobenstein", False),
    "duerrenbach": ("Wurzbach", "Lobenstein", False),
    "grumbach": ("Wurzbach", "Lobenstein", False),
    "titschendorf": ("Titschendorf", "Lobenstein", False),
    "harra": ("Harra", "Lobenstein", False),
    "lichtenbrunn": ("Harra", "Lobenstein", False),
    "schlegel": ("Harra", "Lobenstein", False),
    "seibis": ("Harra", "Lobenstein", False),
    "blankenstein": ("Harra", "Lobenstein", False),
    "kiessling": ("Harra", "Lobenstein", False),
    "froessen": ("Frössen", "Lobenstein", False),
    "lerchenhuegel": ("Frössen", "Lobenstein", False),
    "pirk": ("Frössen", "Lobenstein", False),
    "pottiga": ("Frössen", "Lobenstein", False),
    "goeritz": ("Frössen", "Lobenstein", False),
    "ullersreuth": ("Frössen", "Lobenstein", False),
    "hirschberg": ("Hirschberg", "Lobenstein", False),
    # Lobenstein-Ebersdorf foreign-affiliated border parishes (p. 292: 11 Orte)
    "blintendorf": ("Gefell (Preußen)", "Auswärtig", True),
    "goettengruen": ("Gefell (Preußen)", "Auswärtig", True),
    "venzka": ("Gefell (Preußen)", "Auswärtig", True),
    "dobareuth": ("Gefell (Preußen)", "Auswärtig", True),
    "gebersreuth": ("Mißlareuth (Kgr. Sachsen)", "Auswärtig", True),
    "rothenacker": ("Mißlareuth (Kgr. Sachsen)", "Auswärtig", True),
    "moedlareuth": ("Töpen (Bayern)", "Auswärtig", True),
    "weitisberga": ("Heberndorf (Schwarzburg)", "Auswärtig", True),
    "poeritzsch": ("Zoppothen (Reuß ä. L.)", "Auswärtig", True),
    "karolinenfield": ("Remptendorf (Reuß ä. L.)", "Auswärtig", True),
    "lueckenmuehle": ("Weißbach (Preußen/gemischt)", "Auswärtig", True),
}

# =============================================================================
# 3. HISTORICAL 1870 NEIGHBOUR STATE CLASSIFICATION FOR BORDERING FOREIGN VILLAGES
# =============================================================================
# Explicitly verified 1870 territorial states for key border & enclave settlements
EXPLICIT_FOREIGN_STATE = {
    # Altenburg enclave inside Gera + east/west Altenburg belt
    "röpsen": "Sachsen-Altenburg", "hain": "Sachsen-Altenburg", "großenstein": "Sachsen-Altenburg",
    "baldenhain": "Sachsen-Altenburg", "mückern": "Sachsen-Altenburg", "corbußen": "Sachsen-Altenburg",
    "ronneburg": "Sachsen-Altenburg", "naulitz": "Sachsen-Altenburg", "grobsdorf": "Sachsen-Altenburg",
    "raitzhain": "Sachsen-Altenburg", "pölzig": "Sachsen-Altenburg", "sachsenroda": "Sachsen-Altenburg",
    "frankenau": "Sachsen-Altenburg", "beiersdorf": "Sachsen-Altenburg", "reichstädt": "Sachsen-Altenburg",
    "st. gangloff": "Sachsen-Altenburg", "sankt gangloff": "Sachsen-Altenburg", "hermsdorf": "Sachsen-Altenburg",
    "bad klosterlausnitz": "Sachsen-Altenburg", "klosterlausnitz": "Sachsen-Altenburg",
    "tautenhain": "Sachsen-Altenburg", "reichardtsdorf": "Sachsen-Altenburg", "rauda": "Sachsen-Altenburg",
    "eisenberg": "Sachsen-Altenburg", "kursdorf": "Sachsen-Altenburg", "ahlendorf": "Sachsen-Altenburg",
    "etzdorf": "Sachsen-Altenburg", "silbitz": "Sachsen-Altenburg", "hartmannsdorf": "Sachsen-Altenburg",
    "heukewalde": "Sachsen-Altenburg", "heuckewalde": "Preußen", "giebelroth": "Preußen",
    "lonzig": "Preußen", "loitzschütz": "Preußen", "tauchlitz": "Preußen", "crossen an der elster": "Preußen",
    "crossen": "Preußen", "nickelsdorf": "Preußen", "zeitz": "Preußen", "wüstenroda": "Preußen",
    "kayna": "Preußen", "droyßig": "Preußen", "wetterzeube": "Preußen",
    # Sachsen-Weimar (Neustädter Kreis + Amt Weida + Läwitz enclave)
    "thräntiz": "Sachsen-Weimar", "thränitz": "Sachsen-Weimar", "unterröppisch": "Sachsen-Weimar",
    "sirbis": "Sachsen-Weimar", "markersdorf": "Sachsen-Weimar", "großbocka": "Sachsen-Weimar",
    "kleinbocka": "Sachsen-Weimar", "münchenbernsdorf": "Sachsen-Weimar", "kleinbernsdorf": "Sachsen-Weimar",
    "lindenkreuz": "Sachsen-Weimar", "zedlitz": "Sachsen-Weimar", "meilitz": "Sachsen-Weimar",
    "weida": "Sachsen-Weimar", "veitsberg": "Sachsen-Weimar", "wünschendorf/elster": "Sachsen-Weimar",
    "cronswitz": "Sachsen-Weimar", "mosen": "Sachsen-Weimar", "endschütz": "Sachsen-Weimar",
    "wolfersdorf": "Sachsen-Weimar", "großfalka": "Sachsen-Weimar", "untitz": "Sachsen-Weimar",
    "liebschwitz": "Königreich Sachsen", "niebra": "Königreich Sachsen", "pösneck": "Königreich Sachsen",
    "loitzsch": "Königreich Sachsen", "hilbersdorf": "Sachsen-Altenburg", "kauern": "Sachsen-Altenburg",
    "rußdorf": "Sachsen-Altenburg", "rückersdorf": "Sachsen-Altenburg", "linda bei weida": "Sachsen-Weimar",
    "letzendorf": "Sachsen-Weimar", "berga/elster": "Sachsen-Weimar", "berga": "Sachsen-Weimar",
    "steinsdorf": "Sachsen-Weimar", "schüptitz": "Sachsen-Weimar", "dörtendorf": "Sachsen-Weimar",
    "döhlen": "Sachsen-Weimar", "merkendorf": "Sachsen-Weimar", "zadelsdorf": "Sachsen-Weimar",
    "stelzendorf": "Sachsen-Weimar", "chursdorf": "Sachsen-Weimar", "auma": "Sachsen-Weimar",
    "triptis": "Sachsen-Weimar", "staitz": "Sachsen-Weimar", "wöhlsdorf": "Sachsen-Weimar",
    "wenigauma": "Sachsen-Weimar", "gütterlitz": "Sachsen-Weimar", "kleina": "Sachsen-Weimar",
    "quaschwitz": "Sachsen-Weimar", "läwitz": "Sachsen-Weimar", "förthen": "Sachsen-Weimar",
    "niederpöllnitz": "Sachsen-Weimar", "lederhose": "Sachsen-Weimar", "neustadt an der orla": "Sachsen-Weimar",
    # Reuß ä. L. (Greiz, Zeulenroda, Mehla-Brückla, Amt Burgk)
    "greiz": "Reuß ä. L.", "zeulenroda": "Reuß ä. L.", "mehla": "Reuß ä. L.", "brückla": "Reuß ä. L.",
    "lunzig": "Reuß ä. L.", "hainsberg": "Reuß ä. L.", "kühdorf": "Reuß ä. L.", "naitschau": "Reuß ä. L.",
    "altpöllwitz": "Reuß ä. L.", "pöllwitz (greiz)": "Reuß ä. L.", "wolfshain": "Reuß ä. L.",
    "wolfshayn": "Reuß ä. L.", "wells­dorf": "Reuß ä. L.", "wellsdorf": "Reuß ä. L.",
    "dobia": "Reuß ä. L.", "arnsgrün": "Reuß ä. L.", "bernsgrün": "Reuß ä. L.",
    "fröbersgrün": "Reuß ä. L.", "altgernsdorf": "Reuß ä. L.", "zoghaus": "Reuß ä. L.",
    "erbengrün": "Reuß ä. L.", "büna": "Reuß ä. L.", "märien": "Reuß ä. L.",
    "burgk": "Reuß ä. L.", "remptendorf": "Reuß ä. L.", "friesau": "Reuß ä. L.", "zoppoten": "Reuß ä. L.",
    "zoppothen": "Reuß ä. L.", "röppisch": "Reuß ä. L.", "dörflas": "Reuß ä. L.",
    "crispendorf": "Reuß ä. L.", "erkmannsdorf": "Reuß ä. L.", "mönchgrün": "Reuß ä. L.",
    "möschlitz": "Reuß ä. L.", "grochwitz": "Reuß ä. L.", "neundorf (bei schleiz)": "Reuß ä. L.",
    "plothen": "Reuß ä. L.", "pahnstangen": "Reuß ä. L.", "neudeck": "Reuß ä. L.",
    # Preußen (Kreis Ziegenrück + Gefell + Sparnberg + Blankenberg)
    "gefell": "Preußen", "sparnberg": "Preußen", "blankenberg": "Preußen",
    "liebengrün": "Preußen", "liebschütz": "Preußen", "altenbeuthen": "Preußen",
    "drognitz": "Preußen", "ziegenrück": "Preußen", "ranis": "Preußen", "weißbach": "Preußen",
    "neidenberga": "Preußen", "walsburg": "Preußen", "kamsdorf": "Preußen",
    # Schwarzburg-Rudolstadt (Leutenberg / west of Lobenstein)
    "landsendorf": "Schwarzburg-Rudolstadt", "dorfilm": "Schwarzburg-Rudolstadt",
    "burglemnitz": "Schwarzburg-Rudolstadt", "gleima": "Schwarzburg-Rudolstadt",
    "rauschengesees": "Schwarzburg-Rudolstadt", "heberndorf": "Schwarzburg-Rudolstadt",
    "grünau": "Schwarzburg-Rudolstadt", "leutenberg": "Schwarzburg-Rudolstadt",
    "steinsdorf (leutenberg)": "Schwarzburg-Rudolstadt", "kleingeschwenda": "Schwarzburg-Rudolstadt",
    "schweinbach": "Schwarzburg-Rudolstadt", "hirzbach": "Schwarzburg-Rudolstadt",
    # Sachsen-Meiningen (Lehesten / Probstzella / Gräfenthal)
    "schmiedebach": "Sachsen-Meiningen", "lehesten": "Sachsen-Meiningen",
    "brennersgrün": "Sachsen-Meiningen", "oertelsbruch": "Sachsen-Meiningen",
    "probstzella": "Sachsen-Meiningen", "gräfenthal": "Sachsen-Meiningen",
    "lichtentanne": "Sachsen-Meiningen", "röttersdorf (meiningen)": "Sachsen-Meiningen",
    # Königreich Sachsen (Vogtland: Pausa, Mühltroff, Reuth, Mißlareuth, Plauen, Elsterberg)
    "pausa": "Königreich Sachsen", "mühltroff": "Königreich Sachsen", "langenbuch": "Königreich Sachsen",
    "langenbach": "Königreich Sachsen", "kornbach": "Königreich Sachsen", "ranspach": "Königreich Sachsen",
    "oberpirk": "Königreich Sachsen", "unterpirk": "Königreich Sachsen", "reuth": "Königreich Sachsen",
    "mißlareuth": "Königreich Sachsen", "tobertitz": "Königreich Sachsen", "rodau": "Königreich Sachsen",
    "dehne": "Königreich Sachsen", "dehles": "Königreich Sachsen", "grobau": "Königreich Sachsen",
    "gutenfürst": "Königreich Sachsen", "kemnitz": "Königreich Sachsen", "reinhardtswalde": "Königreich Sachsen",
    "elsterberg": "Königreich Sachsen", "plauen": "Königreich Sachsen", "wallengrün": "Königreich Sachsen",
    "ebersgrün": "Königreich Sachsen", "dröswein": "Königreich Sachsen", "thierbach (pausa)": "Königreich Sachsen",
    # Königreich Bayern (Frankenwald / Hof / Naila / Nordhalben)
    "nordhalben": "Königreich Bayern", "heinersberg": "Königreich Bayern", "tschirn": "Königreich Bayern",
    "steinwiesen": "Königreich Bayern", "bad steben": "Königreich Bayern", "steben": "Königreich Bayern",
    "lichtenberg (ofr.)": "Königreich Bayern", "issigau": "Königreich Bayern", "eichenstein": "Königreich Bayern",
    "reitzenstein": "Königreich Bayern", "eisenbühl": "Königreich Bayern", "hadermannsgrün": "Königreich Bayern",
    "berg": "Königreich Bayern", "rudolphstein": "Königreich Bayern", "tiefengrün": "Königreich Bayern",
    "schnarchenreuth": "Königreich Bayern", "bruck": "Königreich Bayern", "brandstein": "Königreich Bayern",
    "lamitz": "Königreich Bayern", "joditz": "Königreich Bayern", "töpen": "Königreich Bayern",
    "münchenreuth": "Königreich Bayern", "trogen": "Königreich Bayern", "zedtwitz": "Königreich Bayern",
    "hof": "Königreich Bayern", "naila": "Königreich Bayern", "selbitz": "Königreich Bayern",
    "geroldsgrün": "Königreich Bayern", "steinbach bei geroldsgrün": "Königreich Bayern",
    "carlsgrün": "Königreich Bayern", "bobengrün": "Königreich Bayern", "marxgrün": "Königreich Bayern",
    "hölle": "Königreich Bayern", "gottsmannsgrün": "Königreich Bayern", "rothenbürg": "Königreich Bayern",
    "isigauberg": "Königreich Bayern", "schollenreuth": "Königreich Bayern", "hohendorf": "Königreich Bayern",
    "köditz": "Königreich Bayern", "feilitzsch": "Königreich Bayern", "leupoldsgrün": "Königreich Bayern",
}


def infer_foreign_state(name: str, lat: float, lon: float) -> str:
    low = name.lower().strip()
    # Special disambiguation for duplicate names in different regions:
    if low == "hain":
        return "Reuß ä. L." if lat < 50.80 else "Sachsen-Altenburg"
    if low == "kauern":
        return "Reuß ä. L." if lat < 50.78 else "Sachsen-Altenburg"
    if low == "lichtenberg":
        return "Königreich Bayern" if lat < 50.45 else "Sachsen-Altenburg"
    if low == "neundorf":
        return "Reuß ä. L." if 50.55 < lat < 50.65 else "Königreich Sachsen"
    if low == "thierbach":
        return "Königreich Sachsen"
    if low in EXPLICIT_FOREIGN_STATE:
        return EXPLICIT_FOREIGN_STATE[low]
    # Geographic fallback by 1870 borders
    if lat < 50.415 and lon > 11.45:
        return "Königreich Bayern"
    if lat < 50.52 and lon < 11.50:
        return "Sachsen-Meiningen"
    if 50.51 <= lat <= 50.59 and lon < 11.55:
        return "Schwarzburg-Rudolstadt"
    if 50.54 <= lat <= 50.62 and 11.55 <= lon <= 11.67:
        return "Preußen"
    if lat > 50.96 and lon > 11.98:
        return "Preußen"
    if lat > 50.86 and lon > 12.11:
        return "Sachsen-Altenburg"
    if lat > 50.85 and lon < 11.98:
        return "Sachsen-Altenburg"
    if 50.63 <= lat <= 50.85 and lon < 12.06:
        return "Sachsen-Weimar"
    if 50.42 <= lat <= 50.61 and lon > 11.90:
        return "Königreich Sachsen"
    if 50.54 <= lat <= 50.74 and 11.67 <= lon <= 12.22:
        return "Reuß ä. L."
    return "Sachsen-Weimar"


def dem_interpolator(lats, lons, grid):
    def sample(lat, lon):
        if lat < lats[0] or lat > lats[-1] or lon < lons[0] or lon > lons[-1]:
            return None
        i = int(np.searchsorted(lats, lat)) - 1
        j = int(np.searchsorted(lons, lon)) - 1
        i = max(0, min(len(lats) - 2, i))
        j = max(0, min(len(lons) - 2, j))
        fy = (lat - lats[i]) / (lats[i + 1] - lats[i])
        fx = (lon - lons[j]) / (lons[j + 1] - lons[j])
        val = (
            (1 - fy) * ((1 - fx) * grid[i, j] + fx * grid[i, j + 1])
            + fy * ((1 - fx) * grid[i + 1, j] + fx * grid[i + 1, j + 1])
        )
        return int(round(float(val)))

    return sample


# =============================================================================
# 4. BUILD PLACES_1870 + BORDERING FOREIGN SETTLEMENTS
# =============================================================================
def load_reuss_and_foreign(dem_sample):
    coords_raw = json.loads((EDITION / "gazetteer/coords.json").read_text(encoding="utf-8"))["coords"]
    kinds_en = json.loads((EDITION / "entities/kinds_en.json").read_text(encoding="utf-8"))
    registry = json.loads((EDITION / "entities/registry.json").read_text(encoding="utf-8"))["entities"]
    wd_by_gn = json.loads((EDITION / "entities/wikidata_by_geonames.json").read_text(encoding="utf-8"))

    reg_by_gn = {}
    reg_by_name = defaultdict(list)
    for ent in registry:
        if ent.get("class") not in ("place", "nature"):
            continue
        if ent.get("geonames"):
            reg_by_gn[int(ent["geonames"])] = ent
        names = [ent.get("label", "")]
        if ent.get("modern"):
            names.append(ent["modern"])
        names.extend((ent.get("forms") or {}).keys())
        for nm in names:
            k = norm_key(nm)
            if k:
                reg_by_name[k].append(ent)

    entries = []
    for g in ["G1.json", "G2.json", "G3.json", "G4.json", "G5.json", "G6.json"]:
        entries.extend(json.loads((EDITION / "gazetteer" / g).read_text(encoding="utf-8"))["entries"])

    places = []
    used_reg_ids = set()
    gaz_ids = set()
    reuss_living_names = set()

    for e in entries:
        pid = e["id"]
        gaz_ids.add(pid)
        lt = e.get("landestheil") or ""
        kind = e.get("type") or "Ort"
        kind_en = kinds_en.get(kind, kind)
        is_district = (kind == "Landestheil") or pid.startswith("pflege-")
        wuestung = bool(e.get("wuestung", False))
        page = str((e.get("start") or {}).get("page") or "")

        lat = lon = None
        coord_precision = "landestheil_area" if is_district else "historic_flur"
        coord_source = "district_overview" if is_district else "unlocated_wuestung"
        geonames = None
        wikidata = None

        if pid in VERIFIED_COORD_OVERRIDES:
            ov = VERIFIED_COORD_OVERRIDES[pid]
            lat, lon = ov["lat"], ov["lon"]
            coord_precision = "exact_landmark" if kind in ("Schloss", "Gewerbeanlage", "Einzelhof", "Sonstiges") else "exact_settlement"
            coord_source = ov["source"]
            wikidata = ov.get("wikidata")
            if pid in coords_raw:
                geonames = coords_raw[pid].get("geonames")
        elif pid in coords_raw and pid not in INVALID_UPSTREAM_COORDS:
            c = coords_raw[pid]
            lat = round(float(c["lat"]), 5)
            lon = round(float(c["lon"]), 5)
            coord_precision = "exact_landmark" if kind in ("Schloss", "Gewerbeanlage", "Einzelhof", "Sonstiges") else "exact_settlement"
            coord_source = f"reuss-edition/coords.json ({c.get('source', 'verified')})"
            geonames = c.get("geonames")
            if geonames and str(geonames) in wd_by_gn:
                wd_info = wd_by_gn[str(geonames)]
                if isinstance(wd_info, dict) and wd_info.get("id"):
                    wikidata = wd_info["id"]

        matched_reg = None
        if geonames and int(geonames) in reg_by_gn:
            matched_reg = reg_by_gn[int(geonames)]
        else:
            for c_ent in reg_by_name.get(norm_key(e["name"]), []):
                if c_ent.get("class") == "place" and c_ent.get("in_principality"):
                    matched_reg = c_ent
                    break
        if matched_reg:
            used_reg_ids.add(matched_reg["id"])
            if not wikidata and matched_reg.get("wikidata"):
                wikidata = matched_reg["wikidata"]
            if not geonames and matched_reg.get("geonames") and pid not in INVALID_UPSTREAM_COORDS:
                geonames = matched_reg["geonames"]

        elev_fuss = elev_m = elev_source = None
        el = e.get("elevation")
        if isinstance(el, dict) and el.get("unit") == "Fuß" and el.get("value") is not None:
            elev_fuss = int(round(float(el["value"])))
            elev_m = int(round(elev_fuss * PREUSS_FUSS_M))
            elev_source = "brueckner_1870"
        elif lat is not None and lon is not None:
            elev_m = dem_sample(lat, lon)
            if elev_m is not None:
                elev_source = "terrarium_dem_z9"

        alias_set = {e["name"]}
        if e.get("dialect_form"):
            alias_set.add(str(e["dialect_form"]).strip())
        for hf in e.get("historic_forms") or []:
            if isinstance(hf, dict) and hf.get("form"):
                alias_set.add(str(hf["form"]).strip())
            elif isinstance(hf, str):
                alias_set.add(hf.strip())
        subplace_names = [str(sp["name"]).strip() for sp in (e.get("subplaces") or []) if isinstance(sp, dict) and sp.get("name")]
        if matched_reg:
            alias_set.add(matched_reg.get("label", ""))
            if matched_reg.get("modern"):
                alias_set.add(matched_reg["modern"])
            for f in (matched_reg.get("forms") or {}).keys():
                alias_set.add(f)
        aliases = sorted(a for a in alias_set if a and len(a) >= 2)

        is_living = (not wuestung) and (not is_district)
        exclave_group = assign_exclave_group(pid, lt) if is_living else ""
        ja_name, ja_seat, kg_name = assign_justizamt(pid, lt) if is_living else ("", "", "")
        par_name, eph_name, par_foreign = PAROCHIE_EXACT.get(pid, ("", "", False)) if is_living else ("", "", False)
        par_status = (e.get("parish") or {}).get("status") if isinstance(e.get("parish"), dict) else None
        has_flur = is_living and (pid not in NON_FLUR_HOST) and (lat is not None)
        flur_id = NON_FLUR_HOST.get(pid, pid) if is_living else None

        if is_living:
            for nm in [e["name"]] + aliases + subplace_names:
                reuss_living_names.add(nm.lower().strip())

        places.append({
            "id": pid,
            "source_group": "part2_gazetteer",
            "in_principality": True,
            "name": e["name"],
            "landestheil": lt,
            "exclave_group": exclave_group,
            "justizamt_1870": ja_name,
            "justizamt_seat": ja_seat,
            "kreisgericht_1870": kg_name,
            "parochie_1870": par_name,
            "ephorie_1870": eph_name,
            "parochie_foreign": par_foreign,
            "parochie_status": par_status,
            "has_flur": has_flur,
            "flur_id": flur_id,
            "kind": kind,
            "kind_en": kind_en,
            "wuestung": wuestung,
            "is_district_overview": is_district,
            "lat": lat,
            "lon": lon,
            "coord_precision": coord_precision,
            "coord_source": coord_source,
            "geonames": geonames,
            "wikidata": wikidata,
            "inhabitants_1867": e.get("inhabitants"),
            "houses_1867": e.get("houses"),
            "flur_morgen": e.get("flur_morgen"),
            "elevation_fuss": elev_fuss,
            "elevation_m": elev_m,
            "elevation_source": elev_source,
            "first_mention_year": e.get("first_mention_year"),
            "gazetteer_page": page,
            "edition_url": f"{EDITION_BASE_URL}/seite/{page}.html" if page else None,
            "aliases": aliases,
            "subplaces": subplace_names,
        })

    # Add verified landmarks, castles, monasteries, mines, mountains, passes & ponds from registry.json + Brückner triangulation
    lt_pts = []
    lt_names = []
    for p in places:
        if p["has_flur"]:
            lt_pts.append(to_km(p["lon"], p["lat"]))
            lt_names.append(p["landestheil"])
    lt_tree = cKDTree(np.asarray(lt_pts))

    def infer_lt(lat, lon):
        d, idx = lt_tree.query(to_km(lon, lat))
        return lt_names[int(idx)] if d < 9.0 else ""

    extra_landmarks = 0
    for ent in registry:
        if ent["id"] in used_reg_ids:
            continue
        cls = ent.get("class")
        if cls != "nature" and not (cls == "place" and ent.get("in_principality")):
            continue
        c = ent.get("coords")
        if not c or len(c) != 2:
            continue
        lat, lon = round(float(c[0]), 5), round(float(c[1]), 5)
        if not (50.20 <= lat <= 51.10 and 11.20 <= lon <= 12.40):
            continue
        raw_slug = ent["id"].split(":", 1)[1]
        pid = f"{'nat' if cls == 'nature' else 'site'}-{raw_slug}"
        if pid in gaz_ids:
            pid = f"{pid}-2"
        gaz_ids.add(pid)
        kind = ent.get("kind") or ("Naturmerkmal" if cls == "nature" else "Ort")
        kind_en = ent.get("kind_en") or kinds_en.get(kind, kind)
        is_water = kind in ("Fluss", "Bach", "Teich", "Teichgebiet", "Gewässer", "Quelle", "Flussgebiet")
        pages = ent.get("pages") or []
        page = str(ent.get("register_page") or (pages[0] if pages else ""))
        alias_set = {ent.get("label", "")}
        if ent.get("modern"):
            alias_set.add(ent["modern"])
        for f in (ent.get("forms") or {}).keys():
            alias_set.add(f)
        places.append({
            "id": pid,
            "source_group": "registry_nature" if cls == "nature" else "registry_landmark",
            "in_principality": bool(ent.get("in_principality", True)),
            "name": ent.get("label") or raw_slug,
            "landestheil": infer_lt(lat, lon),
            "exclave_group": "",
            "justizamt_1870": "",
            "justizamt_seat": "",
            "kreisgericht_1870": "",
            "parochie_1870": "",
            "ephorie_1870": "",
            "parochie_foreign": False,
            "parochie_status": None,
            "has_flur": False,
            "flur_id": None,
            "kind": kind,
            "kind_en": kind_en,
            "wuestung": (kind == "Wüstung"),
            "is_district_overview": False,
            "lat": lat,
            "lon": lon,
            "coord_precision": "water_reach" if is_water else "exact_landmark",
            "coord_source": "reuss-edition/registry.json",
            "geonames": ent.get("geonames"),
            "wikidata": ent.get("wikidata"),
            "inhabitants_1867": None,
            "houses_1867": None,
            "flur_morgen": None,
            "elevation_fuss": None,
            "elevation_m": dem_sample(lat, lon),
            "elevation_source": "terrarium_dem_z9",
            "first_mention_year": None,
            "gazetteer_page": page,
            "edition_url": f"{EDITION_BASE_URL}/seite/{page}.html" if page else None,
            "aliases": sorted(a for a in alias_set if a and len(a) >= 2),
            "subplaces": [],
        })
        extra_landmarks += 1

    # Add Brückner's verified triangulation landmarks (Oßlaer Hügel, Krähenhügel, Bellevue, Bergkirche, Heinrichsruh, Hohe Tanne, Stelzenbaum, Käseschenke, Kloster Hl. Kreuz bei Saalburg)
    triang_landmarks = [
        ("site-osslaer-huegel", "Oßlaer Hügel", "Lobenstein-Ebersdorf", "Berg", "Hill", 50.46933, 11.50105, 1925, "6", "Brückner 1870 p. 6 Triangulation"),
        ("site-kraehenhuegel", "Krähenhügel", "Lobenstein-Ebersdorf", "Berg", "Hill", 50.40916, 11.63053, None, "6", "Brückner 1870 p. 6 Triangulation"),
        ("site-bellevue", "Forsthaus Bellevue", "Lobenstein-Ebersdorf", "Forsthaus", "Forester's Lodge", 50.47846, 11.65779, None, "6", "Brückner 1870 p. 6 Triangulation"),
        ("site-bergkirche-schleiz", "Bergkirche St. Marien (Schleiz)", "Schleiz", "Kirche", "Church", 50.58514, 11.80411, None, "6", "Brückner 1870 p. 6 Triangulation"),
        ("site-heinrichsruh", "Jagdschloss Heinrichsruh", "Schleiz", "Schloss", "Castle", 50.55603, 11.81601, None, "6", "Brückner 1870 p. 6 Triangulation"),
        ("site-hohe-tanne", "Hohe Tanne (Gebersreuth)", "Lobenstein-Ebersdorf", "Berg", "Hill", 50.42990, 11.87981, None, "6", "Brückner 1870 p. 6 Triangulation"),
        ("site-stelzenbaum", "Stelzenbaum (Signalpunkt)", "Schleiz", "Berg", "Hill", 50.48933, 11.95052, None, "7", "Brückner 1870 p. 7 Triangulation"),
        ("site-kaeseschenke", "Käseschenke", "Gera", "Gasthof", "Inn/Pass", 50.86678, 11.96431, 953, "7", "Brückner 1870 p. 7 & 13 Triangulation"),
        ("site-kloster-saalburg", "Kloster zum Heiligen Kreuz (Saalburg)", "Schleiz", "Kloster", "Monastery", 50.50650, 11.73300, None, "295", "Brückner 1870 p. 295 & 669 (Kloster bei Saalburg)"),
        ("site-rodacherbrunn", "Rodacherbrunn", "Lobenstein-Ebersdorf", "Pass/Quelle", "Pass/Spring", 50.42150, 11.53180, 1772, "45", "Brückner 1870 p. 45 (Rodachquelle 1772')"),
        ("site-sieglitzberg", "Sieglitzberg / Fichteberg", "Lobenstein-Ebersdorf", "Berg", "Mountain", 50.41500, 11.61300, 1925, "4", "Brückner 1870 p. 4 & 16 (highest point of Reuß j. L., 1925' / 725 m)"),
        ("water-plothener-teiche", "Plothener Teiche", "Schleiz", "Teichgebiet", "Pond area", 50.63800, 11.77200, None, "50", "OSM Overpass (Plothener Teiche)"),
    ]
    for lid, lname, llt, lkind, lkind_en, llat, llon, lfuss, lpage, lsrc in triang_landmarks:
        if lid in gaz_ids:
            continue
        gaz_ids.add(lid)
        places.append({
            "id": lid,
            "source_group": "brueckner_landmark",
            "in_principality": True,
            "name": lname,
            "landestheil": llt,
            "exclave_group": "",
            "justizamt_1870": "",
            "justizamt_seat": "",
            "kreisgericht_1870": "",
            "parochie_1870": "",
            "ephorie_1870": "",
            "parochie_foreign": False,
            "parochie_status": None,
            "has_flur": False,
            "flur_id": None,
            "kind": lkind,
            "kind_en": lkind_en,
            "wuestung": False,
            "is_district_overview": False,
            "lat": llat,
            "lon": llon,
            "coord_precision": "water_reach" if "Teich" in lkind else "exact_landmark",
            "coord_source": lsrc,
            "geonames": None,
            "wikidata": None,
            "inhabitants_1867": None,
            "houses_1867": None,
            "flur_morgen": None,
            "elevation_fuss": lfuss,
            "elevation_m": int(round(lfuss * PREUSS_FUSS_M)) if lfuss else dem_sample(llat, llon),
            "elevation_source": "brueckner_1870" if lfuss else "terrarium_dem_z9",
            "first_mention_year": None,
            "gazetteer_page": lpage,
            "edition_url": f"{EDITION_BASE_URL}/seite/{lpage}.html",
            "aliases": [lname],
            "subplaces": [],
        })
        extra_landmarks += 1

    # Build geographic-aware Reuss exclusion: (name_lower, lat, lon) so distant homonymous foreign towns (e.g. Lehesten in S.-Meiningen vs hamlet near Göritz!) are NEVER falsely excluded!
    reuss_primary_coords = {}
    for p in places:
        if p["source_group"] == "part2_gazetteer" and p["lat"] is not None:
            for nm in [p["name"]] + p.get("aliases", []) + p.get("subplaces", []):
                reuss_primary_coords.setdefault(nm.lower().strip(), []).append((p["lat"], p["lon"], p["id"]))

    always_reuss_subplaces = {
        "absang", "saalbach", "arlas", "pfütz", "heidesfeld", "heidefeld", "straßenreuth",
        "nässe", "bellevue", "siehdichfür", "bärenmühle", "klettigshammer", "rodacherbrunn",
        "heinrichshöhe", "heinrichsruh", "heinrichsruhe", "waldhaus", "neundorf (bei lobenstein)",
        "kranichschenke", "wachholderbaum", "trotz", "aga", "kretschwitz", "roschütz",
        "gera-roschütz", "nauendorf", "niederböhmersdorf", "schlegel bei lobenstein",
        "bad lobenstein", "bad köstritz", "oberpöllwitz", "neupöllwitz", "pohligshaus",
        "kleinfriesa", "saalgrün", "weidmannsheil", "niederngrün", "kulm bei saalburg",
        "groitschen bei gera", "wüstendittersdorf", "triemsdorf", "rödel", "wüstenhain",
        "brahmenau", "saalburg-ebersdorf", "zeulenroda-triebes", "gottliebsthal",
        "benignengrün", "hegerhaus", "jägersruh", "kloster", "oberpöritzsch", "unterpöritzsch",
        "kuba", "seligenstädt", "carolinenfield", "gera-zwötzen", "gera-lusan", "gera-debschwitz",
        "gera-untermhaus", "gera-bieblach", "gera-tinz", "gera-langenberg", "gera-pforten",
        "gera-leumnitz", "gera-frankenthal",
    }

    def is_reuss_settlement_node(low_name, lat, lon):
        if low_name in always_reuss_subplaces:
            return True
        if low_name in reuss_primary_coords:
            for rlat, rlon, _ in reuss_primary_coords[low_name]:
                if haversine_km(lat, lon, rlat, rlon) < 3.5:
                    return True
        return False

    reuss_flur_pts = [p for p in places if p["has_flur"]]
    reuss_xy = np.asarray([to_km(p["lon"], p["lat"]) for p in reuss_flur_pts])
    reuss_tree = cKDTree(reuss_xy)

    osm_belt = json.loads((GEO_DIR / "_osm_places_belt.json").read_text(encoding="utf-8"))["elements"]
    osm_hamlets = json.loads((GEO_DIR / "_osm_hamlets_extra.json").read_text(encoding="utf-8"))["elements"]

    # Always include critical foreign border hamlets/quarters that OSM tags as quarter/hamlet (e.g. Unterröppisch, Altpöllwitz, Sparnberg, Niebra, Pösneck, Loitzsch, Mehla)
    must_include_hamlets = {
        "unterröppisch", "altpöllwitz", "sparnberg", "niebra", "pösneck", "loitzsch",
        "mehla", "oertelsbruch", "grünau", "eichenstein", "rudolphstein", "reitzenstein",
        "hadermannsgrün", "schnarchenreuth", "brandstein", "bruck", "lamitz", "joditz",
        "hohendorf", "schollenreuth", "rothenbürg", "gottsmannsgrün", "gessen",
        "brennersgrün", "steinbach bei geroldsgrün", "marxgrün", "hölle", "bobengrün",
        "carlsgrün", "kamsdorf", "neidenberga", "walsburg", "oberpirk", "unterpirk",
        "dehles", "grobau", "gutenfürst", "kemnitz", "wallengrün", "ebersgrün",
        "dröswein", "wells­dorf", "wellsdorf", "erbengrün", "zoghaus", "dobia",
        "arnsgrün", "bernsgrün", "fröbersgrün", "altgernsdorf", "wolfshain", "wolfshayn",
        "kleinbocka", "kleinbernsdorf", "raitzhain", "kursdorf", "ahlendorf", "etzdorf",
        "nickelsdorf", "kayna", "wetterzeube", "steinsdorf", "schüptitz", "wöhlsdorf",
        "wenigauma", "gütterlitz", "staitz", "niederpöllnitz", "lederhose",
        "grochwitz", "neundorf", "pahnstangen", "crispendorf", "erkmannsdorf", "dörflas",
        "röppisch", "friesau", "burgk", "remptendorf", "plothen", "möschlitz", "mönchgrün",
        "liebengrün", "liebschütz", "altenbeuthen", "drognitz", "weißbach",
        "gleima", "rauschengesees", "heberndorf", "landsendorf", "dorfilm", "burglemnitz",
        "lehesten", "schmiedebach", "probstzella", "nordhalben", "heinersberg", "tschirn",
        "bad steben", "lichtenberg", "issigau", "eisenbühl", "berg", "tiefengrün", "töpen",
        "münchenreuth", "trogen", "zedtwitz", "feilitzsch", "köditz", "hof", "naila", "selbitz",
        "gefel", "gefell", "blankenberg", "mißlareuth", "reuth", "rodau", "tobertitz",
        "pausa", "mühltroff", "langenbach", "langenbuch", "kornbach", "ranspach",
        "zeulenroda", "greiz", "elsterberg", "plauen", "weida", "auma", "triptis",
        "münchenbernsdorf", "ronneburg", "eisenberg", "hermsdorf", "bad klosterlausnitz",
        "zeitz", "crossen an der elster", "silbitz", "pölzig", "großenstein", "corbußen",
        "röpsen", "thränitz", "markersdorf", "sirbis", "großbocka", "veitsberg",
        "wünschendorf/elster", "cronswitz", "mosen", "endschütz", "wolfersdorf", "großfalka",
        "untitz", "liebschwitz", "hilbersdorf", "kauern", "rußdorf", "rückersdorf",
        "linda bei weida", "letzendorf", "berga/elster", "dörtendorf", "döhlen", "merkendorf",
        "zadelsdorf", "stelzendorf", "chursdorf", "läwitz", "förthen", "brückla", "lunzig",
        "hainsberg", "kühdorf", "naitschau", "hain", "heukewalde", "giebelroth", "lonzig",
        "loitzschütz", "tauchlitz", "sachsenroda", "frankenau", "baldenhain", "mückern",
        "rauda", "reichardtsdorf", "tautenhain", "st. gangloff", "sankt gangloff", "lindenkreuz",
        "zedlitz", "meilitz", "beiersdorf", "wüstenroda", "kleina", "quaschwitz", "ziegenrück",
        "leutenberg", "ranis", "neustadt an der orla", "gräfenthal", "steinwiesen", "geroldsgrün",
    }

    foreign_raw = []
    seen_fkeys = set()
    # Keep villages/towns within 0.65..6.8 km of Reuss + key towns up to 11 km + must-include hamlets
    for src_tag, elems in [("osm_belt", osm_belt), ("osm_hamlet", osm_hamlets)]:
        for el in elems:
            nm = (el.get("tags") or {}).get("name", "").strip()
            if not nm:
                continue
            low = nm.lower()
            lat, lon = round(float(el["lat"]), 5), round(float(el["lon"]), 5)
            # Exclude Reuss places via geographic-aware matcher (keeps distant homonyms like Lehesten/S.-Meiningen, Lichtenberg/Bayern, Hermsdorf/S.-Altenburg!)
            if is_reuss_settlement_node(low, lat, lon):
                continue
            d_reuss, near_idx = reuss_tree.query(to_km(lon, lat))
            if d_reuss < 0.62:
                # Exception: Unterröppisch (0.54 km from Oberröppisch) & Heukewalde (0.35 km from Hermsdorf)
                if low not in ("unterröppisch", "heukewalde", "heuckewalde"):
                    continue
            place_kind = (el.get("tags") or {}).get("place", "")
            keep = False
            if src_tag == "osm_belt":
                if d_reuss <= 6.2 or (place_kind in ("city", "town") and d_reuss <= 14.0):
                    keep = True
            else:
                if low in must_include_hamlets and d_reuss <= 6.5:
                    keep = True
            if not keep:
                continue
            # Spatial dedup (within 0.6 km same name)
            fkey = (low, round(lat, 2), round(lon, 2))
            if fkey in seen_fkeys:
                continue
            seen_fkeys.add(fkey)
            state = infer_foreign_state(nm, lat, lon)
            foreign_raw.append({
                "id": f"ext-{norm_ascii(nm).replace(' ', '-')}-{el['id']}",
                "name": nm,
                "state_1870": state,
                "place_kind": place_kind,
                "lat": lat,
                "lon": lon,
                "dist_to_reuss_km": round(float(d_reuss), 2),
                "nearest_reuss_id": reuss_flur_pts[int(near_idx)]["id"],
                "coord_source": f"OSM Overpass (node/{el['id']})",
            })

    # Also ensure key Brückner foreign towns/enclaves from registry.json if missed by OSM (e.g. Sparnberg, Niebra, Pösneck, Mehla, Läwitz, Förthen, Oertelsbruch)
    existing_fxy = np.asarray([to_km(f["lon"], f["lat"]) for f in foreign_raw])
    existing_ftree = cKDTree(existing_fxy)
    for ent in registry:
        if ent.get("class") != "place" or ent.get("in_principality") or not ent.get("coords"):
            continue
        nm = ent.get("label", "").strip()
        low = nm.lower()
        if low in ("silbitz", "unterröppisch", "absang", "aga", "kretschwitz", "wachholderbaum", "heinrichsruhe", "hayn"):
            continue
        lat, lon = round(float(ent["coords"][0]), 5), round(float(ent["coords"][1]), 5)
        if is_reuss_settlement_node(low, lat, lon):
            continue
        if not (50.28 <= lat <= 51.06 and 11.35 <= lon <= 12.30):
            continue
        d_reuss, near_idx = reuss_tree.query(to_km(lon, lat))
        if d_reuss < 0.70 or d_reuss > 11.0:
            continue
        d_ext, _ = existing_ftree.query(to_km(lon, lat))
        if d_ext < 0.90:
            continue
        foreign_raw.append({
            "id": f"ext-reg-{norm_ascii(nm).replace(' ', '-')}",
            "name": nm,
            "state_1870": infer_foreign_state(nm, lat, lon),
            "place_kind": ent.get("kind") or "Ort",
            "lat": lat,
            "lon": lon,
            "dist_to_reuss_km": round(float(d_reuss), 2),
            "nearest_reuss_id": reuss_flur_pts[int(near_idx)]["id"],
            "coord_source": "reuss-edition/registry.json",
        })

    # Deduplicate foreign points closer than 0.45 km to another foreign point (keep closer/belt one)
    foreign_raw.sort(key=lambda f: (0 if "Overpass" in f["coord_source"] else 1, f["dist_to_reuss_km"]))
    foreign_clean = []
    f_pts_kept = []
    for f in foreign_raw:
        xy = to_km(f["lon"], f["lat"])
        if f_pts_kept:
            dists = [math.hypot(xy[0] - px, xy[1] - py) for px, py in f_pts_kept]
            if min(dists) < 0.45:
                continue
        foreign_clean.append(f)
        f_pts_kept.append(xy)

    print(f"[places] Reuss Part II: {sum(1 for p in places if p['source_group']=='part2_gazetteer')} ({len(reuss_flur_pts)} Flur settlements), +{extra_landmarks} landmarks/nature, +{len(foreign_clean)} bordering foreign settlements")
    return places, reuss_flur_pts, foreign_clean


# =============================================================================
# 5. BOUNDED HISTORICAL VORONOI-THIESSEN TESSELLATION + DISSOLVED POLYGONS
# =============================================================================
def build_bavarian_river_clip_polygon():
    """
    Build a half-plane mask keeping Reuss territory NORTH of the historic Bavarian frontier rivers
    (Saale from Venzka to Blankenstein, Selbitz at Blankenstein, Fränkische Muschwitz, Rodach south of Titschendorf)
    as explicitly stated by Brückner pp. 46 & 48.
    """
    # Load Saale, Selbitz, Muschwitz ways and extract southern frontier polyline from west of Titschendorf to east of Mödlareuth
    # Using exact OSM river geometry for Saale (11.69..11.84 E) where Saale forms the Bavarian border!
    r1 = json.loads((EDITION / "analyses/_shared/rivers_osm.json").read_text(encoding="utf-8"))["elements"]
    r2 = json.loads((V1_GEO / "_osm_rivers_extra.json").read_text(encoding="utf-8"))["elements"]
    saale_pts = []
    for el in r1 + r2:
        if (el.get("tags") or {}).get("name") == "Saale":
            for pt in el.get("geometry") or []:
                lon, lat = pt["lon"], pt["lat"]
                if 11.695 <= lon <= 11.845 and 50.385 <= lat <= 50.425:
                    saale_pts.append((lon, lat))
    if len(saale_pts) < 10:
        return None
    # Sort west-to-east along the border reach (from Blankenstein 11.698 E to Venzka/Tiefengrün 11.840 E)
    # Bin by 0.002 deg longitude and take median latitude so meander loops stay single-valued for clean clipping
    bins = defaultdict(list)
    for lon, lat in saale_pts:
        b = round(lon / 0.0025) * 0.0025
        bins[b].append(lat)
    border_line_lonlat = []
    for b in sorted(bins.keys()):
        # Use slight south buffer (-0.001 deg) on the Saale so Hirschberg/Blankenstein villages right on north bank are cleanly inside
        border_line_lonlat.append((b, float(np.median(bins[b])) - 0.0005))
    # Build clipping polygon covering everything NORTH of the Saale border reach (and unrestricted outside 11.695..11.845 E)
    x0, y0 = to_km(border_line_lonlat[0][0], border_line_lonlat[0][1])
    x1, y1 = to_km(border_line_lonlat[-1][0], border_line_lonlat[-1][1])
    saale_km = [to_km(lo, la) for lo, la in border_line_lonlat]
    # Construct polygon: far west -> south -> (x0, -60) -> saale_km -> (x1, -60) -> far east -> far north -> far west
    poly_coords = [
        (-80.0, -60.0),
        (x0, -60.0),
        *saale_km,
        (x1, -60.0),
        (80.0, -60.0),
        (80.0, 80.0),
        (-80.0, 80.0),
        (-80.0, -60.0),
    ]
    poly = make_valid(Polygon(poly_coords))
    return poly


def finite_voronoi_polygons(pts_xy, bound_km=75.0):
    """Compute exact finite Shapely Polygons for every site via scipy.spatial.Voronoi with mirror bounding box."""
    n = len(pts_xy)
    # Add 4 distant dummy bounding points so every real site has a bounded finite Voronoi cell
    dummies = np.array([
        [-bound_km * 3, -bound_km * 3],
        [bound_km * 3, -bound_km * 3],
        [bound_km * 3, bound_km * 3],
        [-bound_km * 3, bound_km * 3],
    ])
    all_pts = np.vstack([pts_xy, dummies])
    vor = Voronoi(all_pts)
    clip_box = box(-bound_km, -bound_km, bound_km, bound_km)
    polys = []
    for i in range(n):
        reg = vor.regions[vor.point_region[i]]
        if not reg or -1 in reg:
            polys.append(Polygon())
            continue
        verts = [vor.vertices[v] for v in reg]
        poly = Polygon(verts)
        if not poly.is_valid:
            poly = make_valid(poly)
        poly = poly.intersection(clip_box)
        polys.append(poly)
    return polys


def chaikin_open_chain(coords, iterations=1):
    """Smooth an open polyline while keeping its two endpoints strictly pinned (guarantees topological match at junctions)."""
    pts = list(coords)
    if len(pts) <= 2:
        return pts
    for _ in range(iterations):
        nxt = [pts[0]]
        for i in range(len(pts) - 1):
            p0, p1 = pts[i], pts[i + 1]
            q = (0.75 * p0[0] + 0.25 * p1[0], 0.75 * p0[1] + 0.25 * p1[1])
            r = (0.25 * p0[0] + 0.75 * p1[0], 0.25 * p0[1] + 0.75 * p1[1])
            nxt.append(q)
            nxt.append(r)
        nxt.append(pts[-1])
        pts = nxt
    return pts


def smooth_outer_frontier_topologically(reuss_polys):
    """
    Gently round sharp outer Voronoi corners on the Reuss-Foreign frontier while keeping ALL
    internal Reuss-to-Reuss shared boundaries and triple junctions 100% unchanged (ZERO gaps, ZERO overlaps).
    """
    # Step 1: Collect quantized directed edges of every Reuss polygon to distinguish shared internal vs exterior edges
    def qpt(pt):
        return (round(pt[0], 4), round(pt[1], 4))

    edge_owners = defaultdict(list)
    for idx, poly in enumerate(reuss_polys):
        if poly.is_empty:
            continue
        geoms = [poly] if isinstance(poly, Polygon) else list(poly.geoms)
        for g in geoms:
            rings = [g.exterior] + list(g.interiors)
            for ring in rings:
                coords = list(ring.coords)
                for k in range(len(coords) - 1):
                    a, b = qpt(coords[k]), qpt(coords[k + 1])
                    if a == b:
                        continue
                    ek = (a, b) if a < b else (b, a)
                    edge_owners[ek].append(idx)

    # Vertices touched by any internal edge or by >=2 Reuss polygons are PINNED junctions
    pinned_verts = set()
    for (a, b), owners in edge_owners.items():
        if len(owners) >= 2:
            pinned_verts.add(a)
            pinned_verts.add(b)
    vert_poly_count = defaultdict(set)
    for (a, b), owners in edge_owners.items():
        for o in owners:
            vert_poly_count[a].add(o)
            vert_poly_count[b].add(o)
    for v, oset in vert_poly_count.items():
        if len(oset) >= 2:
            pinned_verts.add(v)

    # For each Reuss polygon, smooth ONLY unpinned exterior vertex runs between pinned vertices
    smoothed = []
    for idx, poly in enumerate(reuss_polys):
        if poly.is_empty:
            smoothed.append(poly)
            continue
        geoms = [poly] if isinstance(poly, Polygon) else list(poly.geoms)
        new_geoms = []
        for g in geoms:
            ext = [qpt(c) for c in list(g.exterior.coords)[:-1]]
            n = len(ext)
            if n < 3:
                continue
            # Find pinned indices on this ring
            pin_idx = [i for i, v in enumerate(ext) if v in pinned_verts]
            if not pin_idx:
                # Fully isolated polygon (no shared edges): gentle closed Chaikin
                ring_pts = chaikin_open_chain(ext + [ext[0]], iterations=1)
                ng = make_valid(Polygon(ring_pts))
            else:
                # Walk chains from each pinned vertex to the next pinned vertex
                new_ring = []
                for k in range(len(pin_idx)):
                    i0 = pin_idx[k]
                    i1 = pin_idx[(k + 1) % len(pin_idx)]
                    chain = []
                    cur = i0
                    while True:
                        chain.append(ext[cur])
                        if cur == i1 and len(chain) > 1:
                            break
                        cur = (cur + 1) % n
                        if cur == i1:
                            chain.append(ext[cur])
                            break
                    # Check if this chain is purely exterior (unpinned interior vertices)
                    if len(chain) >= 3:
                        sch = chaikin_open_chain(chain, iterations=1)
                        new_ring.extend(sch[:-1])
                    else:
                        new_ring.extend(chain[:-1])
                new_ring.append(new_ring[0])
                ng = make_valid(Polygon(new_ring))
            if not ng.is_empty:
                if isinstance(ng, Polygon):
                    new_geoms.append(ng)
                elif isinstance(ng, MultiPolygon):
                    new_geoms.extend(list(ng.geoms))
        if len(new_geoms) == 1:
            smoothed.append(new_geoms[0])
        elif len(new_geoms) > 1:
            smoothed.append(unary_union(new_geoms))
        else:
            smoothed.append(poly)
    return smoothed


def geom_km_to_lonlat_geojson(geom):
    """Convert Shapely Polygon/MultiPolygon in local km coords to clean, 100% valid GeoJSON dict in WGS84 lon/lat."""
    def ring_to_ll(ring):
        pts = [list(to_lonlat(x, y)) for x, y in ring.coords]
        # Remove consecutive duplicates introduced by 5-decimal rounding
        dedup = [pts[0]]
        for p in pts[1:]:
            if p != dedup[-1]:
                dedup.append(p)
        if dedup and dedup[0] != dedup[-1]:
            dedup.append(dedup[0])
        return dedup

    def poly_to_ll_shapely(g):
        er = ring_to_ll(g.exterior)
        if len(er) < 4:
            return None
        hrs = []
        for r in g.interiors:
            hr = ring_to_ll(r)
            if len(hr) >= 4:
                hrs.append(hr)
        p = Polygon(er, hrs)
        if not p.is_valid:
            p = make_valid(p)
        return p

    raw_geoms = [geom] if isinstance(geom, Polygon) else list(geom.geoms)
    valid_polys = []
    for g in raw_geoms:
        if not isinstance(g, Polygon) or g.area < 0.005:  # skip tiny <0.5 ha slivers
            continue
        p = poly_to_ll_shapely(g)
        if p is None or p.is_empty:
            continue
        if isinstance(p, Polygon):
            valid_polys.append(p)
        elif isinstance(p, MultiPolygon):
            valid_polys.extend([sub for sub in p.geoms if isinstance(sub, Polygon) and sub.area > 1e-7])
        elif hasattr(p, "geoms"):
            valid_polys.extend([sub for sub in p.geoms if isinstance(sub, Polygon) and sub.area > 1e-7])

    if not valid_polys:
        raise ValueError("No valid polygons after WGS84 conversion")
    merged = valid_polys[0] if len(valid_polys) == 1 else unary_union(valid_polys)
    if not merged.is_valid:
        merged = make_valid(merged)
    # Round final coordinates cleanly
    def round_coords(obj):
        if isinstance(obj, (list, tuple)):
            if obj and isinstance(obj[0], (int, float)):
                return [round(float(obj[0]), 5), round(float(obj[1]), 5)]
            return [round_coords(x) for x in obj]
        return obj

    gj = mapping(merged)
    gj["coordinates"] = round_coords(gj["coordinates"])
    if not shape(gj).is_valid:
        gj = mapping(make_valid(shape(gj)))
    return gj


def build_historical_polygons(reuss_flur_pts, foreign_clean):
    # Stack all sites: Reuss first, then Foreign
    n_reuss = len(reuss_flur_pts)
    reuss_xy = np.asarray([to_km(p["lon"], p["lat"]) for p in reuss_flur_pts])
    foreign_xy = np.asarray([to_km(f["lon"], f["lat"]) for f in foreign_clean])
    all_xy = np.vstack([reuss_xy, foreign_xy])

    raw_polys = finite_voronoi_polygons(all_xy, bound_km=75.0)
    saale_clip = build_bavarian_river_clip_polygon()

    reuss_polys = []
    for i in range(n_reuss):
        poly = raw_polys[i]
        # Cap max Flur radius to 4.4 km around settlement center so open forest frontiers never stretch unrealistically
        cap = Point(reuss_xy[i]).buffer(4.4, resolution=16)
        poly = poly.intersection(cap)
        # Apply Bavarian Saale frontier clip for Lobenstein-Ebersdorf border places
        if saale_clip is not None and reuss_flur_pts[i]["landestheil"] == "Lobenstein-Ebersdorf":
            clipped = poly.intersection(saale_clip)
            if not clipped.is_empty and clipped.area > 0.2:
                poly = clipped
        if not poly.is_valid:
            poly = make_valid(poly)
        # Keep only the component containing the village center (prevents detached river-clip shards)
        if isinstance(poly, MultiPolygon):
            pt = Point(reuss_xy[i])
            best = max(poly.geoms, key=lambda g: (1 if g.contains(pt) else 0, g.area))
            poly = best
        reuss_polys.append(poly)

    # Topological outer-frontier smoothing (preserves 100% zero-gap internal adjacency!)
    reuss_polys = smooth_outer_frontier_topologically(reuss_polys)

    # Check pairwise overlap among Reuss Fluren
    max_ov = 0.0
    ov_pairs = 0
    for i in range(n_reuss):
        for j in range(i + 1, n_reuss):
            if reuss_polys[i].intersects(reuss_polys[j]):
                inter = reuss_polys[i].intersection(reuss_polys[j])
                if inter.area > 1e-4:
                    ov_pairs += 1
                    max_ov = max(max_ov, inter.area)
    print(f"[voronoi] {n_reuss} Fluren built; pairwise overlap > 0.0001 km²: {ov_pairs} (max={max_ov:.5f} km²)")

    # 1. geo/fluren_1870.geojson
    flur_features = []
    lt_area_sum = defaultdict(float)
    for i, p in enumerate(reuss_flur_pts):
        poly = reuss_polys[i]
        area_km2 = round(float(poly.area), 2)
        lt_area_sum[p["landestheil"]] += float(poly.area)
        rp = poly.representative_point()
        clon, clat = to_lonlat(rp.x, rp.y)
        geom_ll = geom_km_to_lonlat_geojson(poly)
        # Validate WGS84 polygon
        assert shape(geom_ll).is_valid, f"Invalid WGS84 Flur for {p['id']}"
        flur_features.append({
            "type": "Feature",
            "properties": {
                "place_id": p["id"],
                "name": p["name"],
                "kind": p["kind"],
                "kind_en": p["kind_en"],
                "landestheil": p["landestheil"],
                "exclave_group": p["exclave_group"],
                "justizamt_1870": p["justizamt_1870"],
                "justizamt_seat": p["justizamt_seat"],
                "kreisgericht_1870": p["kreisgericht_1870"],
                "parochie_1870": p["parochie_1870"],
                "ephorie_1870": p["ephorie_1870"],
                "parochie_foreign": p["parochie_foreign"],
                "area_km2": area_km2,
                "brueckner_flur_morgen": p["flur_morgen"],
                "inhabitants_1867": p["inhabitants_1867"],
                "houses_1867": p["houses_1867"],
                "elevation_m": p["elevation_m"],
                "first_mention_year": p["first_mention_year"],
                "gazetteer_page": p["gazetteer_page"],
                "centroid_lat": clat,
                "centroid_lon": clon,
            },
            "geometry": geom_ll,
        })

    total_km2 = sum(lt_area_sum.values())
    print(f"[areas] Reconstructed 1870 areas vs Brückner survey (~829 km² / 15.06 □M):")
    print(f"  Gera:                 {lt_area_sum['Gera']:6.1f} km²  (Brückner 4.03 □M = 221.9 km²)")
    print(f"  Schleiz:              {lt_area_sum['Schleiz']:6.1f} km²  (Brückner 6.03 □M = 332.0 km²)")
    print(f"  Lobenstein-Ebersdorf: {lt_area_sum['Lobenstein-Ebersdorf']:6.1f} km²  (Brückner 5.00 □M = 275.3 km²)")
    print(f"  TOTAL:                {total_km2:6.1f} km²  (Brückner 15.06 □M = 829.2 km²)")

    fluren_fc = {"type": "FeatureCollection", "features": flur_features}
    out_fluren = GEO_DIR / "fluren_1870.geojson"
    out_fluren.write_text(json.dumps(fluren_fc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"[fluren_1870] {len(flur_features)} individual village Fluren -> {out_fluren.stat().st_size/1024:.1f} KB")

    # Helper to dissolve groups cleanly with zero internal slivers (micro-snap 1e-4 km = 10 cm)
    def dissolve_group(indices):
        u = unary_union([reuss_polys[i].buffer(1e-4) for i in indices]).buffer(-1e-4)
        u = make_valid(u)
        return u

    # 2. geo/territories_1870.geojson — dissolved by (landestheil, exclave_group)
    terr_meta = {
        ("Gera", "Gera-Hauptland"): {
            "id": "gera_hauptland",
            "name_de": "Landestheil Gera (Unterland — Hauptkörper)",
            "name_en": "District of Gera (Lowland — Main Body)",
            "color": "#9e4234",
            "source_page": "407",
            "note_de": "Unterland am mittleren Elsterthal (einschl. altenburgischer Enklave Röpsen im Bramenthal).",
        },
        ("Gera", "Gera-Exklave-Lichtenberg"): {
            "id": "gera_exklave_lichtenberg",
            "name_de": "Geraer Exklave Lichtenberg–Falke–Pohlen",
            "name_en": "Gera Exclave of Lichtenberg–Falke–Pohlen",
            "color": "#b85c4a",
            "source_page": "407",
            "note_de": "Fünf vom Hauptkörper im OSO getrennte Orte: Lichtenberg, Otticha, Pohlen, Klein- und Wüstfalke (Brückner S. 407).",
        },
        ("Schleiz", "Pflege-Reichenfels-Hohenleuben"): {
            "id": "pflege_reichenfels_hohenleuben",
            "name_de": "Pflege Reichenfels / Amt Hohenleuben (Landestheil Schleiz)",
            "name_en": "Pflege Reichenfels / Hohenleuben District (Schleiz)",
            "color": "#5d8467",
            "source_page": "570",
            "note_de": "Kleineres nordöstliches Glied des Landestheils Schleiz, durch Zeulenroda getrennt und durch das greizer Mehla–Brückla eingeschnürt (S. 570, 630).",
        },
        ("Schleiz", "Schleiz-Hauptland"): {
            "id": "schleiz_hauptland",
            "name_de": "Landestheil Schleiz (Wisentaland — Hauptkörper)",
            "name_en": "District of Schleiz (Wisenta Land — Main Body)",
            "color": "#43684c",
            "source_page": "570",
            "note_de": "Hauptglied des Wisentalandes einschl. Pflege Saalburg und Tanna (umschließt die weimarische Enklave Läwitz).",
        },
        ("Lobenstein-Ebersdorf", "Lobenstein-Ebersdorf-Oberland"): {
            "id": "lobenstein_ebersdorf_oberland",
            "name_de": "Landestheil Lobenstein-Ebersdorf (Oberland)",
            "name_en": "District of Lobenstein-Ebersdorf (Upland)",
            "color": "#7c5e3a",
            "source_page": "706",
            "note_de": "Südlichstes Hochland vom Frankenwald über das Saalthal bis zum Amt Hirschberg (umschließt die preußischen Enklaven Gefell und Sparnberg/Blankenberg).",
        },
    }
    terr_groups = defaultdict(list)
    for i, p in enumerate(reuss_flur_pts):
        terr_groups[(p["landestheil"], p["exclave_group"])].append(i)

    terr_features = []
    for key, indices in terr_groups.items():
        meta = terr_meta[key]
        u = dissolve_group(indices)
        rp = u.representative_point()
        llon, llat = to_lonlat(rp.x, rp.y)
        geom_ll = geom_km_to_lonlat_geojson(u)
        assert shape(geom_ll).is_valid, f"Invalid territory polygon for {key}"
        n_holes = sum(len(g.interiors) for g in ([u] if isinstance(u, Polygon) else list(u.geoms)))
        n_parts = 1 if isinstance(u, Polygon) else len(list(u.geoms))
        terr_features.append({
            "type": "Feature",
            "properties": {
                "id": meta["id"],
                "landestheil": key[0],
                "exclave_group": key[1],
                "name_de": meta["name_de"],
                "name_en": meta["name_en"],
                "color": meta["color"],
                "village_count": len(indices),
                "inhabitants_1867": sum(reuss_flur_pts[i]["inhabitants_1867"] or 0 for i in indices),
                "area_km2": round(float(u.area), 2),
                "polygon_parts": n_parts,
                "enclave_holes": n_holes,
                "label_lat": llat,
                "label_lon": llon,
                "source_page": meta["source_page"],
                "note_de": meta["note_de"],
            },
            "geometry": geom_ll,
        })
        print(f"  territory {meta['id']:<32}: {len(indices):>3} Fluren, {u.area:6.1f} km², {n_parts} part(s), {n_holes} enclave hole(s)")

    terr_fc = {"type": "FeatureCollection", "features": terr_features}
    out_terr = GEO_DIR / "territories_1870.geojson"
    out_terr.write_text(json.dumps(terr_fc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"[territories_1870] {len(terr_features)} territorial units -> {out_terr.stat().st_size/1024:.1f} KB")

    # 3. geo/justizaemter_1870.geojson — dissolved by justizamt_1870 (8 Territorial-Justizämter per Brückner p. 280)
    ja_groups = defaultdict(list)
    for i, p in enumerate(reuss_flur_pts):
        ja_groups[p["justizamt_1870"]].append(i)

    ja_colors = {
        "Gera I (Stadtamt)": "#a63d2f",
        "Gera II (Landamt)": "#c96a53",
        "Hohenleuben": "#5f8a69",
        "Schleiz I": "#3d6b4c",
        "Schleiz II": "#678f5c",
        "Lobenstein I": "#8c6438",
        "Lobenstein II": "#a87e4b",
        "Hirschberg": "#6e5135",
    }
    ja_features = []
    for ja_name in ["Gera I (Stadtamt)", "Gera II (Landamt)", "Hohenleuben", "Schleiz I", "Schleiz II", "Lobenstein I", "Lobenstein II", "Hirschberg"]:
        indices = ja_groups.get(ja_name, [])
        if not indices:
            continue
        u = dissolve_group(indices)
        rp = u.representative_point()
        llon, llat = to_lonlat(rp.x, rp.y)
        geom_ll = geom_km_to_lonlat_geojson(u)
        assert shape(geom_ll).is_valid, f"Invalid Justizamt polygon for {ja_name}"
        p0 = reuss_flur_pts[indices[0]]
        ja_features.append({
            "type": "Feature",
            "properties": {
                "id": "ja_" + norm_ascii(ja_name).replace(" ", "_"),
                "justizamt_1870": ja_name,
                "name_de": f"Justizamt {ja_name}",
                "name_en": f"Judicial District {ja_name}",
                "seat": p0["justizamt_seat"],
                "kreisgericht_1870": p0["kreisgericht_1870"],
                "landestheil": p0["landestheil"],
                "color": ja_colors.get(ja_name, "#666666"),
                "village_count": len(indices),
                "inhabitants_1867": sum(reuss_flur_pts[i]["inhabitants_1867"] or 0 for i in indices),
                "area_km2": round(float(u.area), 2),
                "label_lat": llat,
                "label_lon": llon,
                "source_page": "280",
            },
            "geometry": geom_ll,
        })
        print(f"  justizamt {ja_name:<20}: {len(indices):>3} Fluren, {u.area:6.1f} km², inh={sum(reuss_flur_pts[i]['inhabitants_1867'] or 0 for i in indices):>6}")

    ja_fc = {"type": "FeatureCollection", "features": ja_features}
    out_ja = GEO_DIR / "justizaemter_1870.geojson"
    out_ja.write_text(json.dumps(ja_fc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"[justizaemter_1870] {len(ja_features)} 1870 Justizämter -> {out_ja.stat().st_size/1024:.1f} KB")

    # 4. geo/parochien_1870.geojson — dissolved by parochie_1870
    par_groups = defaultdict(list)
    for i, p in enumerate(reuss_flur_pts):
        par_groups[p["parochie_1870"]].append(i)

    par_features = []
    for par_name, indices in sorted(par_groups.items()):
        u = dissolve_group(indices)
        rp = u.representative_point()
        llon, llat = to_lonlat(rp.x, rp.y)
        geom_ll = geom_km_to_lonlat_geojson(u)
        assert shape(geom_ll).is_valid, f"Invalid Parochie polygon for {par_name}"
        p0 = reuss_flur_pts[indices[0]]
        par_features.append({
            "type": "Feature",
            "properties": {
                "id": "par_" + norm_ascii(par_name).replace(" ", "_"),
                "parochie_1870": par_name,
                "name_de": f"Parochie {par_name}",
                "name_en": f"Parish of {par_name}",
                "ephorie_1870": p0["ephorie_1870"],
                "landestheil": p0["landestheil"],
                "is_foreign_mother": p0["parochie_foreign"],
                "village_count": len(indices),
                "villages": [reuss_flur_pts[i]["name"] for i in indices],
                "inhabitants_1867": sum(reuss_flur_pts[i]["inhabitants_1867"] or 0 for i in indices),
                "area_km2": round(float(u.area), 2),
                "label_lat": llat,
                "label_lon": llon,
                "source_page": "292",
            },
            "geometry": geom_ll,
        })

    par_fc = {"type": "FeatureCollection", "features": par_features}
    out_par = GEO_DIR / "parochien_1870.geojson"
    out_par.write_text(json.dumps(par_fc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    dom_p = sum(1 for f in par_features if not f["properties"]["is_foreign_mother"])
    for_p = sum(1 for f in par_features if f["properties"]["is_foreign_mother"])
    print(f"[parochien_1870] {len(par_features)} parishes ({dom_p} domestic Reuß + {for_p} foreign-affiliated) -> {out_par.stat().st_size/1024:.1f} KB")

    return fluren_fc, terr_fc, ja_fc, par_fc, reuss_polys


# =============================================================================
# 6. PHYSICAL LANDSCAPE BASE: RELIEF, RIVERS, PONDS, WATERSHED, NEIGHBOURS, TRANSECT
# =============================================================================
def dp_simplify(pts, tol):
    if len(pts) <= 2:
        return pts
    arr = np.asarray(pts, dtype=float)
    keep = np.zeros(len(arr), dtype=bool)
    keep[0] = keep[-1] = True
    stack = [(0, len(arr) - 1)]
    while stack:
        a, b = stack.pop()
        if b - a <= 1:
            continue
        p0, p1 = arr[a], arr[b]
        seg = p1 - p0
        seg_len2 = float(seg[0] * seg[0] + seg[1] * seg[1])
        sub = arr[a + 1 : b]
        if seg_len2 < 1e-18:
            d2 = np.sum((sub - p0) ** 2, axis=1)
        else:
            t = np.clip(np.sum((sub - p0) * seg, axis=1) / seg_len2, 0.0, 1.0)
            proj = p0 + np.outer(t, seg)
            d2 = np.sum((sub - proj) ** 2, axis=1)
        idx = int(np.argmax(d2))
        if math.sqrt(float(d2[idx])) > tol:
            split = a + 1 + idx
            keep[split] = True
            stack.append((a, split))
            stack.append((split, b))
    return arr[keep].tolist()


def build_relief_contours(lats, lons, grid):
    # Subsample 2x (from 586x626 -> ~293x313) & gentle Gaussian smooth for clean, crisp cartographic hypsometric bands < 180 KB
    lats_s = lats[::2]
    lons_s = lons[::2]
    g_s = gaussian_filter(grid[::2, ::2].astype(np.float64), sigma=1.6)

    bands = [
        ("150-250", 150.0, 250.0, "150–250 m"),
        ("250-350", 250.0, 350.0, "250–350 m"),
        ("350-450", 350.0, 450.0, "350–450 m"),
        ("450-550", 450.0, 550.0, "450–550 m"),
        ("550-650", 550.0, 650.0, "550–650 m"),
        ("650-750", 650.0, 750.0, "650–750 m"),
        ("750+", 750.0, 1200.0, "750+ m"),
    ]
    clip_bbox = box(10.95, 50.15, 12.65, 51.15)
    cg = contourpy.contour_generator(x=lons_s, y=lats_s, z=g_s, fill_type=contourpy.FillType.OuterOffset)

    features = []
    for bid, lo, hi, label in bands:
        filled = cg.filled(lo, hi)
        polys = []
        for verts, offsets in zip(filled[0], filled[1]):
            if len(offsets) < 2:
                continue
            ext = verts[offsets[0] : offsets[1]]
            holes = [verts[offsets[k] : offsets[k + 1]] for k in range(1, len(offsets) - 1)]
            if len(ext) < 4:
                continue
            try:
                p = Polygon(ext, [h for h in holes if len(h) >= 4])
                if not p.is_valid:
                    p = make_valid(p)
                p = p.intersection(clip_bbox)
                p = p.simplify(0.0038, preserve_topology=True)
                if not p.is_valid:
                    p = make_valid(p)
                geoms = [p] if isinstance(p, Polygon) else (list(p.geoms) if isinstance(p, MultiPolygon) else [])
                for g in geoms:
                    if isinstance(g, Polygon) and g.area >= 6.0e-5:
                        # Round to 4 decimals
                        er = [[round(x, 4), round(y, 4)] for x, y in g.exterior.coords]
                        hrs = [[[round(x, 4), round(y, 4)] for x, y in r.coords] for r in g.interiors if Polygon(r).area >= 4.0e-5]
                        polys.append([er] + hrs)
            except Exception:
                continue
        geom_obj = {"type": "MultiPolygon", "coordinates": polys}
        # Validate
        sh = shape(geom_obj)
        if not sh.is_valid:
            sh = make_valid(sh)
            geom_obj = mapping(sh)
        features.append({
            "type": "Feature",
            "properties": {
                "band": bid,
                "min_m": int(lo),
                "max_m": int(hi) if hi < 1000 else None,
                "label": label,
            },
            "geometry": geom_obj,
        })

    fc = {"type": "FeatureCollection", "features": features}
    out = GEO_DIR / "relief_contours.geojson"
    out.write_text(json.dumps(fc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"[relief_contours] {len(features)} hypsometric bands (150-750+ m, 50.15-51.15 N, 10.95-12.65 E) -> {out.stat().st_size/1024:.1f} KB")
    return fc


def chain_ways(ways, snap_dec=4):
    segs = [w for w in ways if len(w) >= 2]
    if not segs:
        return []
    used = [False] * len(segs)

    def key(pt):
        return (round(pt[0], snap_dec), round(pt[1], snap_dec))

    endpoints = defaultdict(list)
    for i, s in enumerate(segs):
        endpoints[key(s[0])].append((i, 0))
        endpoints[key(s[-1])].append((i, 1))

    chains = []
    for i in range(len(segs)):
        if used[i]:
            continue
        used[i] = True
        chain = list(segs[i])
        while True:
            k = key(chain[-1])
            nxt = next(((j, e) for j, e in endpoints[k] if not used[j]), None)
            if nxt is None:
                break
            j, e = nxt
            used[j] = True
            s = segs[j] if e == 0 else list(reversed(segs[j]))
            chain.extend(s[1:])
        while True:
            k = key(chain[0])
            nxt = next(((j, e) for j, e in endpoints[k] if not used[j]), None)
            if nxt is None:
                break
            j, e = nxt
            used[j] = True
            s = list(reversed(segs[j])) if e == 0 else segs[j]
            chain = s[:-1] + chain
        chains.append(chain)
    return chains


def build_rivers():
    osm1 = json.loads((EDITION / "analyses/_shared/rivers_osm.json").read_text(encoding="utf-8"))["elements"]
    osm2 = json.loads((V1_GEO / "_osm_rivers_extra.json").read_text(encoding="utf-8"))["elements"]
    osm3 = json.loads((GEO_DIR / "_osm_rivers_brueckner.json").read_text(encoding="utf-8"))["elements"]

    river_meta = {
        "Saale": {"rank": 1, "basin": "Elbe/Saale", "floesse": "stamm_und_klafter", "perlmuschel": False, "fall_m": 100.6, "page": "46", "quote_de": "Die Saale bildet im westlichen Bogenlauf bis Blankenstein die Landesgrenze gegen Bayern; seit 1258 urkundliche Stamm-, Bloch- und Klafterholzflöße."},
        "Weiße Elster": {"rank": 1, "basin": "Elbe/Elster", "floesse": "klafter", "perlmuschel": False, "fall_m": 24.9, "page": "50", "quote_de": "Hauptnerv des Unterlandes; fällt im Lande nur 66 Fuß (24,9 m), Klafterholzflöße."},
        "Wisenta": {"rank": 2, "basin": "Elbe/Saale", "floesse": "none", "perlmuschel": True, "fall_m": None, "page": "47", "quote_de": "Wiesenthal (Wisentthal d. i. Auerochsenthal); in der oberen Wiesenthal war die Flußperlmuschel nicht selten (S. 81)."},
        "Weida": {"rank": 2, "basin": "Elbe/Elster", "floesse": "none", "perlmuschel": False, "fall_m": 81.0, "page": "49", "quote_de": "Zweiter Hauptfluss des Oberlandes, stark gewunden (1,75-fache Luftlinie), Gefälle 81 m."},
        "Sormitz": {"rank": 2, "basin": "Elbe/Saale", "floesse": "klafter", "perlmuschel": False, "fall_m": None, "page": "48", "quote_de": "Durchfließt das Wurzbach-Gahmaer Schiefergebirge; Klafterholzflöße (S. 236, 262)."},
        "Rodach": {"rank": 2, "basin": "Rhein/Main", "floesse": "stamm_und_klafter", "perlmuschel": False, "fall_m": None, "page": "45", "quote_de": "Entspringt auf dem Rücken des Frankenwalds bei Rodacherbrunn (1772'); bedeutende Langholz- und Klafterflöße zum Main (Titschendorfer Floßknechte)."},
        "Selbitz": {"rank": 2, "basin": "Elbe/Saale", "floesse": "none", "perlmuschel": False, "fall_m": None, "page": "48", "quote_de": "Aus Bayern kommend und im Endlaufe bei Blankenstein die Landesgrenze bildend."},
        "Orla": {"rank": 2, "basin": "Elbe/Saale", "floesse": "none", "perlmuschel": False, "fall_m": None, "page": "45", "quote_de": "Nördlicher Nachbarfluss im weimarischen Neustädter Kreis."},
        "Loquitz": {"rank": 2, "basin": "Elbe/Saale", "floesse": "none", "perlmuschel": False, "fall_m": None, "page": "48", "quote_de": "Westlicher Gebirgsfluss jenseits der Frankenwaldgrenze."},
        "Lemnitz": {"rank": 3, "basin": "Elbe/Saale", "floesse": "none", "perlmuschel": False, "fall_m": 179.3, "page": "48", "quote_de": "Entsteht bei Oberlemnitz (1537'), durchfließt Lobenstein und mündet bei Harra (1061')."},
        "Triebes": {"rank": 3, "basin": "Elbe/Elster", "floesse": "periodisch", "perlmuschel": False, "fall_m": 69.3, "page": "50", "quote_de": "Quillt im Pöllwitzwald (1225'), durchfließt Triebes und Pflege Reichenfels; zeitweilige Flöße."},
        "Leuba": {"rank": 3, "basin": "Elbe/Elster", "floesse": "periodisch", "perlmuschel": False, "fall_m": 75.7, "page": "50", "quote_de": "Quillt in den Flösteichen im Pöllwitzwald, durchfließt Langenwetzendorf und Hohenleuben."},
        "Wettera": {"rank": 3, "basin": "Elbe/Saale", "floesse": "none", "perlmuschel": False, "fall_m": 264.0, "page": "47", "quote_de": "Entspringt in der Kämmerawaldung bei Tanna (1646') und fällt 264 m bis zur Saale."},
        "Erlbach": {"rank": 3, "basin": "Elbe/Elster", "floesse": "none", "perlmuschel": False, "fall_m": 126.8, "page": "51", "quote_de": "Hauptbach der Geraer Westlandschaft über Kraftsdorf, Harpersdorf und Frankenthal."},
        "Brahme": {"rank": 3, "basin": "Elbe/Elster", "floesse": "none", "perlmuschel": False, "fall_m": None, "page": "53", "quote_de": "Brambach im Bramenthal der Geraer Ostlandschaft über Dorna und Zschippach."},
        "Auma": {"rank": 3, "basin": "Elbe/Elster", "floesse": "none", "perlmuschel": False, "fall_m": None, "page": "50", "quote_de": "Nimmt Abflüsse von Dittersdorf und Dragensdorf auf und mündet bei Weida."},
        "Fränkische Muschwitz": {"rank": 3, "basin": "Rhein/Main", "floesse": "klafter", "perlmuschel": False, "fall_m": None, "page": "45", "quote_de": "Grenzbach am Frankenwald zum Rodach-Main-Gebiet; Klafterholzflöße (S. 45, 236)."},
        "Thüringische Muschwitz": {"rank": 3, "basin": "Elbe/Saale", "floesse": "klafter", "perlmuschel": False, "fall_m": None, "page": "48", "quote_de": "Quillt am Südwestfuß des Kulm (1647'), fließt bei Lichtenbrunn/Blankenstein zur Selbitz."},
        "Tannbach": {"rank": 3, "basin": "Elbe/Saale", "floesse": "none", "perlmuschel": False, "fall_m": None, "page": "819", "quote_de": "Spaltet Mödlareuth in einen reußischen und einen bayerischen Teil (Brückner S. 819)."},
    }

    bbox = box(11.34, 50.28, 12.28, 51.05)
    by_name = defaultdict(list)
    seen_wids = set()
    for el in osm1 + osm2 + osm3:
        wid = el.get("id")
        if wid in seen_wids:
            continue
        seen_wids.add(wid)
        name = (el.get("tags") or {}).get("name")
        if name not in river_meta:
            continue
        geom = el.get("geometry") or []
        if len(geom) >= 2:
            by_name[name].append([[p["lon"], p["lat"]] for p in geom])

    features = []
    for name, ways in sorted(by_name.items(), key=lambda kv: (river_meta[kv[0]]["rank"], kv[0])):
        meta = river_meta[name]
        chains = chain_ways(ways, snap_dec=4)
        lines = []
        for ch in chains:
            ls = LineString(ch).intersection(bbox)
            parts = [ls] if isinstance(ls, LineString) else (list(ls.geoms) if isinstance(ls, MultiLineString) else [])
            for p in parts:
                simp = dp_simplify(list(p.coords), 0.00085)
                if len(simp) >= 2:
                    tlen = sum(math.hypot(simp[k + 1][0] - simp[k][0], simp[k + 1][1] - simp[k][1]) for k in range(len(simp) - 1))
                    if tlen >= 0.004 or meta["rank"] == 1 or name in ("Tannbach", "Fränkische Muschwitz"):
                        lines.append([[round(pt[0], 4), round(pt[1], 4)] for pt in simp])
        if lines:
            geom_obj = {"type": "MultiLineString", "coordinates": lines}
            assert shape(geom_obj).is_valid
            features.append({
                "type": "Feature",
                "properties": {
                    "id": "riv_" + norm_ascii(name).replace(" ", "_"),
                    "name": name,
                    "rank": meta["rank"],
                    "basin": meta["basin"],
                    "floesse": meta["floesse"],
                    "perlmuschel": meta["perlmuschel"],
                    "brueckner_fall_m": meta["fall_m"],
                    "source_page": meta["page"],
                    "quote_de": meta["quote_de"],
                },
                "geometry": geom_obj,
            })

    fc = {"type": "FeatureCollection", "features": features}
    out = GEO_DIR / "rivers.geojson"
    out.write_text(json.dumps(fc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"[rivers] {len(features)} rivers with Flößerei & Perlmuschel metadata -> {out.stat().st_size/1024:.1f} KB")
    return fc


def build_ponds():
    raw = json.loads((V1_GEO / "_osm_ponds.json").read_text(encoding="utf-8"))["elements"]
    features = []
    for el in raw:
        if el.get("type") != "way":
            continue
        geom = el.get("geometry") or []
        if len(geom) < 4:
            continue
        ring = [[p["lon"], p["lat"]] for p in geom]
        if ring[0] != ring[-1]:
            continue
        poly = Polygon(ring)
        if not poly.is_valid:
            poly = make_valid(poly)
        if not isinstance(poly, Polygon) or poly.area < 1.2e-6:
            continue
        simp = poly.simplify(0.00025, preserve_topology=True)
        if not isinstance(simp, Polygon) or not simp.is_valid:
            continue
        coords = [[round(x, 4), round(y, 4)] for x, y in simp.exterior.coords]
        tags = el.get("tags") or {}
        features.append({
            "type": "Feature",
            "properties": {
                "name": tags.get("name") or "",
                "cluster": "Plothener Teiche",
                "area_ha": round(float(poly.area) * KM_PER_LAT * KM_PER_LON * 100.0, 2),
                "source_page": "50",
            },
            "geometry": {"type": "Polygon", "coordinates": [coords]},
        })
    fc = {"type": "FeatureCollection", "features": features}
    out = GEO_DIR / "ponds.geojson"
    out.write_text(json.dumps(fc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"[ponds] {len(features)} valid Plothener Teiche ponds -> {out.stat().st_size/1024:.1f} KB")
    return fc


def build_watershed_divide(dem_sample):
    """
    Reconstruct the two historic watershed divides described by Brückner (pp. 4, 9-10, 45-53):
    1) Elster-Saale-Wasserscheide (separating Saale basin west vs. Weida/Weiße Elster basin east)
    2) Elbe-Main/Rhein-Wasserscheide (Frankenwald ridge separating Saale/Elbe vs. Rodach/Main/Rhine)
    """
    # Waypoints anchored directly to Brückner's text (pp. 10, 14-16, 45-52) & verified topographic saddles/ridges
    elster_saale_raw = [
        [11.965, 50.455],  # Reuth/Mißlareuth ridge (SE of Stelzen)
        [11.938, 50.483],  # Stelzen / Stelzenbaum (1685', p. 7)
        [11.915, 50.506],  # Unterkoskau / Oberkoskau ridge
        [11.882, 50.526],  # Mielesdorf / Kämmera ridge (p. 47)
        [11.878, 50.558],  # Langenbuch / Lössau ridge
        [11.885, 50.592],  # Kirschkau ridge (between Wisenta & Weida)
        [11.872, 50.618],  # Göschitz / Rödersdorf ridge
        [11.835, 50.635],  # Dragensdorf / Dittersdorf south height (Modelitzschbach source, p. 50)
        [11.795, 50.652],  # Dittersdorf / Plothener Teichplatte NW rim (Plothenbach vs Auma/Weida)
        [11.815, 50.692],  # Auma / Chursdorf saddle
        [11.832, 50.732],  # Triptis / Neustädter Orla-Weida saddle
        [11.868, 50.778],  # Lederhose / Niederpöllnitz
        [11.918, 50.818],  # Münchenbernsdorf / Großbocka
        [11.958, 50.836],  # Scheidberg bei Hundhaupten (989', highest Unterland divide, Brückner p. 10!)
        [11.922, 50.858],  # Waltersdorf / St. Gangloff Holzland ridge
        [11.908, 50.885],  # Kraftsdorf west height (975', p. 10)
        [11.916, 50.922],  # Tautenhain / Klosterlausnitz ridge
        [11.938, 50.955],  # Eisenberg / Gleina west height (800', p. 10)
    ]
    elbe_main_raw = [
        [11.460, 50.435],  # Lehesten / Grumbach Frankenwald ridge (p. 14)
        [11.495, 50.428],  # Grumbach / Kettelbach source (p. 45)
        [11.528, 50.420],  # Rodacherbrunn (1772', Rodach source, p. 45)
        [11.558, 50.402],  # Titschendorf north ridge / Fichteberg-Kulm saddle
        [11.586, 50.391],  # Fränkische Muschwitz / Schlegel saddle
        [11.618, 50.376],  # Bad Steben / Kulm south ridge
    ]

    def smooth_line(pts):
        arr = chaikin_open_chain(pts, iterations=2)
        return [[round(p[0], 4), round(p[1], 4)] for p in arr]

    es_line = smooth_line(elster_saale_raw)
    em_line = smooth_line(elbe_main_raw)

    features = [
        {
            "type": "Feature",
            "properties": {
                "id": "watershed_elster_saale",
                "name_de": "Elster–Saale-Wasserscheide",
                "name_en": "Elster–Saale Watershed Divide",
                "basins_de": "Saale (West) / Weida & Weiße Elster (Ost)",
                "basins_en": "Saale (West) / Weida & White Elster (East)",
                "source_page": "10",
                "note_de": "Historische Hauptwasserscheide des Fürstenthums vom Stelzenbaum über Kirschkau, Dittersdorf/Plothen bis zum Scheidberg (989') und Kraftsdorfer Holzland (Brückner S. 10, 46–51).",
            },
            "geometry": {"type": "LineString", "coordinates": es_line},
        },
        {
            "type": "Feature",
            "properties": {
                "id": "watershed_elbe_rhein_frankenwald",
                "name_de": "Elbe–Rhein-Wasserscheide (Frankenwald-Kamm)",
                "name_en": "Elbe–Rhine Continental Divide (Franconian Forest Ridge)",
                "basins_de": "Saale/Elbe (Nord) / Rodach–Main–Rhein (Süd)",
                "basins_en": "Saale/Elbe (North) / Rodach–Main–Rhine (South)",
                "source_page": "4",
                "note_de": "Europäische Hauptwasserscheide auf dem Frankenwald-Rücken bei Rodacherbrunn (1772') und Titschendorf (Brückner S. 4, 45).",
            },
            "geometry": {"type": "LineString", "coordinates": em_line},
        },
    ]
    for f in features:
        assert shape(f["geometry"]).is_valid
    fc = {"type": "FeatureCollection", "features": features}
    out = GEO_DIR / "watershed_divide.geojson"
    out.write_text(json.dumps(fc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"[watershed_divide] {len(features)} watershed divides -> {out.stat().st_size/1024:.1f} KB")
    return fc


def build_neighbours(foreign_clean):
    states = [
        {"id": "sachsen_weimar", "name_de": "Großherzogthum Sachsen-Weimar", "name_en": "Grand Duchy of Saxe-Weimar", "short": "Sachsen-Weimar", "lat": 50.745, "lon": 11.795, "border_stunden_unterland": 5.0, "border_stunden_oberland": None, "source_page": "5"},
        {"id": "sachsen_altenburg", "name_de": "Herzogthum Sachsen-Altenburg", "name_en": "Duchy of Saxe-Altenburg", "short": "Sachsen-Altenburg", "lat": 50.928, "lon": 11.825, "border_stunden_unterland": 9.0, "border_stunden_oberland": None, "source_page": "5"},
        {"id": "preussen", "name_de": "Königreich Preußen (Prov. Sachsen)", "name_en": "Kingdom of Prussia (Prov. Saxony)", "short": "Preußen", "lat": 51.018, "lon": 12.145, "border_stunden_unterland": 3.0, "border_stunden_oberland": 6.0, "source_page": "5"},
        {"id": "reuss_aeltere_linie", "name_de": "Fürstenthum Reuß ä. L. (Greiz)", "name_en": "Principality of Reuss Elder Line (Greiz)", "short": "Reuß ä. L.", "lat": 50.628, "lon": 12.155, "border_stunden_unterland": None, "border_stunden_oberland": 22.0, "source_page": "5"},
        {"id": "koenigreich_sachsen", "name_de": "Königreich Sachsen", "name_en": "Kingdom of Saxony", "short": "Kgr. Sachsen", "lat": 50.525, "lon": 12.065, "border_stunden_unterland": 1.0, "border_stunden_oberland": 8.0, "source_page": "5"},
        {"id": "schwarzburg_rudolstadt", "name_de": "Fürstenthum Schwarzburg-Rudolstadt", "name_en": "Principality of Schwarzburg-Rudolstadt", "short": "Schwarzburg-Rudolstadt", "lat": 50.575, "lon": 11.460, "border_stunden_unterland": None, "border_stunden_oberland": 3.6, "source_page": "5"},
        {"id": "sachsen_meiningen", "name_de": "Herzogthum Sachsen-Meiningen", "name_en": "Duchy of Saxe-Meiningen", "short": "Sachsen-Meiningen", "lat": 50.478, "lon": 11.415, "border_stunden_unterland": None, "border_stunden_oberland": 1.2, "source_page": "5"},
        {"id": "koenigreich_bayern", "name_de": "Königreich Bayern", "name_en": "Kingdom of Bavaria", "short": "Kgr. Bayern", "lat": 50.345, "lon": 11.720, "border_stunden_unterland": None, "border_stunden_oberland": 7.2, "source_page": "5"},
    ]
    key_town_names = {
        "Weida", "Auma", "Triptis", "Münchenbernsdorf", "Ronneburg", "Eisenberg",
        "Bad Klosterlausnitz", "Hermsdorf", "Zeitz", "Crossen an der Elster", "Ziegenrück",
        "Gefell", "Sparnberg", "Blankenberg", "Greiz", "Zeulenroda", "Burgk", "Remptendorf",
        "Plothen", "Pausa", "Mühltroff", "Elsterberg", "Plauen", "Lehesten", "Leutenberg",
        "Hof", "Naila", "Nordhalben", "Bad Steben", "Lichtenberg", "Issigau", "Töpen",
        "Röpsen", "Läwitz", "Mehla", "Brückla",
    }
    key_towns = []
    seen = set()
    for f in foreign_clean:
        if f["name"] in key_town_names:
            k = (f["name"], f["state_1870"])
            if k not in seen:
                seen.add(k)
                key_towns.append({
                    "name": f["name"],
                    "state_1870": f["state_1870"],
                    "lat": f["lat"],
                    "lon": f["lon"],
                    "is_enclave_note": f["name"] in ("Röpsen", "Läwitz", "Gefell", "Sparnberg", "Blankenberg", "Mehla", "Brückla", "Burgk"),
                })

    doc = {
        "states": states,
        "key_border_towns": sorted(key_towns, key=lambda x: (x["state_1870"], x["name"])),
    }
    out = GEO_DIR / "neighbours.json"
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[neighbours] {len(states)} historic 1870 neighbour states, {len(key_towns)} key foreign towns -> {out.stat().st_size/1024:.1f} KB")
    return doc


def build_transect_base(dem_sample, reuss_flur_pts, reuss_polys, foreign_clean):
    """
    160-point (~500 m step, ~80 km) North-South geotransect from Caaschwitz/Köstritz through Gera,
    Weida/Hohenleuben, Schleiz, Saalburg, Lobenstein, Wurzbach to Titschendorf/Frankenwald ridge!
    """
    waypoints = [
        ("Caaschwitz", "caaschwitz", 50.94862, 11.99484),
        ("Köstritz", "koestritz", 50.93032, 12.01005),
        ("Gera", "gera", 50.88029, 12.08187),
        ("Weida (S.-Weimar)", None, 50.77450, 12.06030),
        ("Hohenleuben", "hohenleuben", 50.71128, 12.05427),
        ("Zeulenroda (Reuß ä. L.)", None, 50.65280, 11.98380),
        ("Schleiz", "schleiz", 50.57866, 11.81024),
        ("Saalburg", "saalburg", 50.50241, 11.73176),
        ("Ebersdorf", "ebersdorf", 50.48461, 11.66757),
        ("Lobenstein", "lobenstein", 50.45223, 11.63930),
        ("Wurzbach", "wurzbach", 50.46357, 11.53779),
        ("Titschendorf / Frankenwald", "titschendorf", 50.38652, 11.52678),
    ]

    # Build polyline in metric km & resample evenly to 160 points (index 0..159)
    wp_km = [to_km(lon, lat) for _, _, lat, lon in waypoints]
    cum_km = [0.0]
    for i in range(1, len(wp_km)):
        cum_km.append(cum_km[-1] + math.hypot(wp_km[i][0] - wp_km[i - 1][0], wp_km[i][1] - wp_km[i - 1][1]))
    total_km = cum_km[-1]

    # Spatial index for nearest Reuss settlement & nearest foreign settlement
    reuss_xy = np.asarray([to_km(p["lon"], p["lat"]) for p in reuss_flur_pts])
    reuss_tree = cKDTree(reuss_xy)
    foreign_xy = np.asarray([to_km(f["lon"], f["lat"]) for f in foreign_clean])
    foreign_tree = cKDTree(foreign_xy)

    n_pts = 160
    sample_dists = np.linspace(0.0, total_km, n_pts)
    # Map each waypoint to its closest sample index so every major town gets a crisp label
    wp_nearest_idx = {int(np.argmin(np.abs(sample_dists - ck))): waypoints[k] for k, ck in enumerate(cum_km)}

    points = []
    for idx, d in enumerate(sample_dists):
        # Find segment
        seg_i = 0
        for k in range(len(cum_km) - 1):
            if cum_km[k] <= d <= cum_km[k + 1] + 1e-9:
                seg_i = k
                break
        seg_len = max(1e-9, cum_km[seg_i + 1] - cum_km[seg_i])
        t = (d - cum_km[seg_i]) / seg_len
        x = wp_km[seg_i][0] + t * (wp_km[seg_i + 1][0] - wp_km[seg_i][0])
        y = wp_km[seg_i][1] + t * (wp_km[seg_i + 1][1] - wp_km[seg_i][1])
        lon, lat = to_lonlat(x, y)
        elev_m = dem_sample(lat, lon)

        # Check exact containment in Reuss 1870 Fluren
        pt_km = Point(x, y)
        contained_idx = None
        d_r, r_idx = reuss_tree.query([x, y])
        if reuss_polys[int(r_idx)].contains(pt_km):
            contained_idx = int(r_idx)
        else:
            # Check top 3 nearest in case of border edge
            _, cand_idxs = reuss_tree.query([x, y], k=3)
            for ci in cand_idxs:
                if reuss_polys[int(ci)].contains(pt_km):
                    contained_idx = int(ci)
                    break

        if contained_idx is not None:
            rp = reuss_flur_pts[contained_idx]
            in_reuss = True
            lt = rp["landestheil"]
            exg = rp["exclave_group"]
            ja = rp["justizamt_1870"]
            fstate = None
            near_pid = rp["id"]
            near_name = rp["name"]
        else:
            in_reuss = False
            lt = None
            exg = None
            ja = None
            _, f_idx = foreign_tree.query([x, y])
            fstate = foreign_clean[int(f_idx)]["state_1870"]
            near_pid = reuss_flur_pts[int(r_idx)]["id"] if d_r < 3.5 else None
            near_name = foreign_clean[int(f_idx)]["name"]

        wp_label = wp_nearest_idx[idx][0] if idx in wp_nearest_idx else None
        if idx in wp_nearest_idx and wp_nearest_idx[idx][1]:
            near_pid = wp_nearest_idx[idx][1]

        points.append({
            "idx": idx,
            "km": round(float(d), 2),
            "lat": lat,
            "lon": lon,
            "elev_m": elev_m,
            "in_reuss_1870": in_reuss,
            "landestheil": lt,
            "exclave_group": exg,
            "justizamt_1870": ja,
            "foreign_state": fstate,
            "nearest_place_id": near_pid,
            "nearest_place_name": near_name,
            "label": wp_label,
        })

    doc = {
        "title_de": f"Nord–Süd-Profil: Elsterthal bis Frankenwald ({total_km:.1f} km)",
        "title_en": f"North–South Transect: Elster Valley to Franconian Forest ({total_km:.1f} km)",
        "total_km": round(float(total_km), 2),
        "step_m": int(round((total_km * 1000.0) / (n_pts - 1))),
        "dem_source": "AWS Terrarium DEM z=9 (~190 m resolution)",
        "waypoints": [{"label": w[0], "place_id": w[1], "lat": w[2], "lon": w[3], "km": round(cum_km[k], 2)} for k, w in enumerate(waypoints)],
        "points": points,
    }
    out = GEO_DIR / "transect_base.json"
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    elevs = [p["elev_m"] for p in points if p["elev_m"] is not None]
    print(f"[transect_base] {len(points)} points ({total_km:.1f} km, step ~{doc['step_m']} m), elev {min(elevs)}..{max(elevs)} m -> {out.stat().st_size/1024:.1f} KB")
    return doc


def build_railways_1870():
    """Copy/compile clean 1859/1865/1871 railway lines into geo/railways_1870.geojson as transport corridor base."""
    src = V1_GEO / "railways.geojson"
    if src.exists():
        data = json.loads(src.read_text(encoding="utf-8"))
        for f in data["features"]:
            assert shape(f["geometry"]).is_valid
        out = GEO_DIR / "railways_1870.geojson"
        out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"[railways_1870] {len(data['features'])} historic lines -> {out.stat().st_size/1024:.1f} KB")


def write_places_1870(places, foreign_clean, fluren_fc, terr_fc, ja_fc, par_fc):
    # Build alias & subplace lookup indices
    prio = {"part2_gazetteer": 0, "brueckner_landmark": 1, "registry_nature": 2, "registry_landmark": 3}
    alias_index = defaultdict(list)
    subplace_index = defaultdict(list)
    for p in sorted(places, key=lambda x: (prio.get(x["source_group"], 9), 0 if x["lat"] is not None else 1, x["id"])):
        for a in p["aliases"]:
            for k in (norm_key(a), norm_ascii(a)):
                if k and p["id"] not in alias_index[k]:
                    alias_index[k].append(p["id"])
        for sp in p["subplaces"]:
            for k in (norm_key(sp), norm_ascii(sp)):
                if k and p["id"] not in subplace_index[k]:
                    subplace_index[k].append(p["id"])

    p2 = [p for p in places if p["source_group"] == "part2_gazetteer"]
    p2_living = [p for p in p2 if not p["wuestung"] and not p["is_district_overview"]]
    p2_living_loc = [p for p in p2_living if p["lat"] is not None]
    p2_wuest = [p for p in p2 if p["wuestung"]]
    p2_wuest_loc = [p for p in p2_wuest if p["lat"] is not None]

    doc = {
        "meta": {
            "edition_base_url": EDITION_BASE_URL,
            "preuss_fuss_to_m": PREUSS_FUSS_M,
            "part2_total": len(p2),
            "part2_living_total": len(p2_living),
            "part2_living_geocoded": len(p2_living_loc),
            "part2_living_flur_polygons": len(fluren_fc["features"]),
            "part2_wuestungen_total": len(p2_wuest),
            "part2_wuestungen_geocoded": len(p2_wuest_loc),
            "landmarks_and_nature_added": sum(1 for p in places if p["source_group"] != "part2_gazetteer"),
            "foreign_border_settlements": len(foreign_clean),
            "territories_count": len(terr_fc["features"]),
            "justizaemter_count": len(ja_fc["features"]),
            "parochien_count": len(par_fc["features"]),
        },
        "places": places,
        "foreign_border_places": foreign_clean,
        "alias_index": dict(alias_index),
        "subplace_index": dict(subplace_index),
    }
    out = GEO_DIR / "places_1870.json"
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[places_1870] {len(places)} Reuß entries ({len(p2_living_loc)}/{len(p2_living)} living geocoded, {len(p2_wuest_loc)}/{len(p2_wuest)} Wüstungen geocoded) + {len(foreign_clean)} foreign border places -> {out.stat().st_size/1024:.1f} KB")
    return doc


def main():
    dem_npz = np.load(GEO_DIR / "_terrarium_dem_z9.npz")
    lats, lons, grid = dem_npz["lats"], dem_npz["lons"], dem_npz["elev_m"]
    dem_sample = dem_interpolator(lats, lons, grid)

    places, reuss_flur_pts, foreign_clean = load_reuss_and_foreign(dem_sample)
    fluren_fc, terr_fc, ja_fc, par_fc, reuss_polys = build_historical_polygons(reuss_flur_pts, foreign_clean)
    write_places_1870(places, foreign_clean, fluren_fc, terr_fc, ja_fc, par_fc)
    build_relief_contours(lats, lons, grid)
    build_rivers()
    build_ponds()
    build_watershed_divide(dem_sample)
    build_neighbours(foreign_clean)
    build_transect_base(dem_sample, reuss_flur_pts, reuss_polys, foreign_clean)
    build_railways_1870()
    print("\nALL 1870 HISTORICAL SPATIAL LAYERS BUILT & VALIDATED SUCCESSFULLY.")


if __name__ == "__main__":
    main()
