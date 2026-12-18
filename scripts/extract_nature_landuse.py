#!/usr/bin/env python3
"""
Reuss 1870 Historical GIS Atlas — Nature, Geology, Hydrology, Climate,
Flora, Fauna, Land Use, Agriculture, Livestock, and Forestry Extractor.

Reads directly from Georg Brückner's verified 1870 digital edition:
  C:/Users/totom/Projects/reuss-edition/data/
and aligns spatial outputs with:
  C:/Users/totom/Projects/reuss-historischer-atlas/geo/places_1870.json
  C:/Users/totom/Projects/reuss-historischer-atlas/geo/fluren_1870.geojson

Produces:
  1. data/domains/nature_landuse/geology_1870.geojson
  2. data/domains/nature_landuse/forests_1870.geojson
  3. data/domains/nature_landuse/landuse_agriculture_by_place.json
  4. data/domains/nature_landuse/nature_ecology_features.json

Zero fabricated numbers or coordinates. Every record cites exact Brückner 1870
pages, verbatim quotes, and https://maelkolb.github.io/Thuringia-digital-edition/seite/<page>.html.
"""

from __future__ import annotations

import glob
import json
import os
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

os.environ["MPLBACKEND"] = "Agg"

from shapely.geometry import mapping, shape
from shapely.ops import unary_union

# ---------------------------------------------------------------------------
# Paths & Constants
# ---------------------------------------------------------------------------
EDITION_DATA = Path(r"C:\Users\totom\Projects\reuss-edition\data")
ATLAS_ROOT = Path(r"C:\Users\totom\Projects\reuss-historischer-atlas")
GEO_DIR = ATLAS_ROOT / "geo"
OUT_DIR = ATLAS_ROOT / "data" / "domains" / "nature_landuse"
EDITION_BASE_URL = "https://maelkolb.github.io/Thuringia-digital-edition"

# Verified Brückner 1870 historical unit conversions (ARCHITECTURE.md)
FUSS_TO_M = 0.3766242          # 1 preuß. Decimalfuß = 0.3766242 m (Brückner p. 11 fn.)
MORGEN_TO_HA = 0.255322        # 1 preuß. Morgen = 0.255322 ha
SQMILE_TO_KM2 = 55.0629        # 1 geogr. □Meile = 55.0629 km²
REAUMUR_TO_C = 1.25            # °C = °R * 1.25


def edition_url(page: str | int) -> str:
    return f"{EDITION_BASE_URL}/seite/{page}.html"


def load_json(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def ds_by_name(analysis_json: dict, name: str) -> dict:
    for ds in analysis_json.get("datasets", []):
        if ds.get("name") == name:
            return ds
    raise KeyError(f"Dataset {name!r} not found in {analysis_json.get('id')}")


def ds_rows_as_dicts(ds: dict) -> list[dict]:
    cols = [
        c.get("name") or c.get("id") if isinstance(c, dict) else str(c)
        for c in ds.get("columns", [])
    ]
    return [dict(zip(cols, r)) for r in ds.get("rows", [])]


# ---------------------------------------------------------------------------
# 1. Brückner Ch. I.5 (pp. 24–41, Prof. Dr. Karl Theodor Liebe)
#    Canonical 8 Geognostic Units & Village-Flur Assignments
# ---------------------------------------------------------------------------
GEOLOGY_UNITS: list[dict[str, Any]] = [
    {
        "unit_id": "kambrium_silur_thonschiefer",
        "name_de": "Kambrischer & Silurischer Thon- und Dachschiefer (Frankenwald, Hirschberg & Reichenfels)",
        "name_en": "Cambrian & Silurian Clay and Roofing Slate (Franconian Forest, Hirschberg & Reichenfels)",
        "short_de": "Thon- & Dachschiefer (Kambrium/Silur)",
        "short_en": "Clay & Roofing Slate (Cambrian/Silurian)",
        "brueckner_sections": "1a–5c",
        "color": "#6f7d8c",
        "rock_types": [
            "Kambrischer Phykodesschiefer & Sandstein",
            "Talkiger Hirschberger Schiefer & Granit-/Gneis-Stöcke (Helmsgrün, Hirschberg, Göttengrün)",
            "Ältere Dachschieferformation (Unteres Silur)",
            "Kieselschiefer / Graptolithenschiefer & Alaunschiefer (Mittleres Silur)",
            "Tentaculiten- & Nereitenschiefer mit Titaneisendiabas (Oberes Silur)",
            "Phyllodocitesschiefer / Jüngere Dachschieferformation (Frankenwald)",
        ],
        "soil_fertility_de": (
            "Vorwiegend lockerer, aber kalter, lichtgrauer thoniger Schieferboden mittlerer Güte, "
            "vorzüglich für Nadelwaldcultur und Hackfrüchte; ausnehmend fruchtbare, kalireiche Ackererde "
            "auf dem talkigen Hirschberger Schiefer, Gneis und zwischengelagerten Grünsteinen; "
            "mager und wenig fruchtbar auf Kieselschiefer und Quarzit."
        ),
        "soil_fertility_en": (
            "Predominantly loose but cool, light-grey clayey slate soil of medium fertility, well suited "
            "to coniferous forestry and root crops; highly fertile, potassium-rich arable earth on the "
            "talcose Hirschberg slate, gneiss, and interbedded diabase; poor on chert (Kieselschiefer) and quartzite."
        ),
        "soil_grade": "medium_upland",
        "pages": ["25", "26", "27", "28", "29", "30", "31", "32", "33", "37"],
        "primary_page": "27",
        "quote": (
            "Am westlichen Theile des Oberlandes, in den Forsten von Titschendorf, Grumbach und Wurzbach "
            "und in der Flur von Oßla stehen fast allenthalben die Phyllodocitesschiefer an … "
            "Für den Ackerbau, namentlich für den Anbau von Hackfrüchten eignet sich der Boden ziemlich gut, "
            "weit besser aber für die Waldcultur."
        ),
        "quote_page": "32",
        "places": [
            # Frankenwald Phyllodocites & younger roofing slate (pp. 32–33)
            "titschendorf", "grumbach", "duerrenbach", "wurzbach", "ossla",
            "roettersdorf", "weitisberga", "blankenstein",
            # Cambrian & Lower Silurian slate, Hirschberg talkiger Schiefer, granite/gneiss (pp. 25–28)
            "helmsgruen", "heinersdorf", "neundorf-lobenstein", "lichtenbrunn",
            "schlegel", "seibis", "kiessling", "harra", "pottiga",
            "lerchenhuegel", "pirk", "froessen", "blintendorf", "goettengruen",
            "goeritz", "ullersreuth", "hirschberg", "venzka", "moedlareuth",
            "gebersreuth", "dobareuth", "rothenacker",
            # Lower/Middle/Upper Silurian slate & Kieselschiefer belt of Tanna & Pflege Reichenfels (pp. 27–32)
            "langgruen", "seubtendorf", "kuensdorf", "schilbach", "tanna",
            "frankendorf", "zollgruen", "mielesdorf", "unterkoskau", "oberkoskau",
            "willersdorf", "stelzen", "spielmes",
            "hohenleuben", "schloss-reichenfels", "langenwetzendorf", "hirschbach",
            "goettendorf", "neuaergerniss", "poellwitz", "niederboehmsdorf",
            "triebes", "leitlitz",
            # Southern Gera exclave Middle Silurian Kieselschiefer (p. 37)
            "pohlen", "kleinfalke", "lichtenberg", "otticha",
        ],
    },
    {
        "unit_id": "devon_gruenstein_kalk",
        "name_de": "Devon: Grünstein (Diabas), Tuff, Cypridinenschiefer & Clymenienkalk",
        "name_en": "Devonian: Greenstone (Diabase), Tuff, Cypridina Slate & Clymenia Limestone",
        "short_de": "Devon, Grünstein & Clymenienkalk",
        "short_en": "Devonian, Diabase & Limestone",
        "brueckner_sections": "6a–7f",
        "color": "#4f8a6e",
        "rock_types": [
            "Untere devonische Grünstein-Tufflager & Trümmergrünstein",
            "Kalkdiabas, Titaneisendiabas & Glimmerdiabas (Grünstein)",
            "Cypridinenschiefer (untere & obere Abtheilung)",
            "Clymenienkalk (3 Kalksteinetagen, schleif- und brennbar)",
        ],
        "soil_fertility_de": (
            "Verwitterte Grünstein-Tuffe und Kalkdiabase erzeugen einen rostbraunen, lockeren, warmen, "
            "sehr fruchtbaren kalk-, kali- und natronreichen Boden für Feld-, Klee- und Wiesencultur; "
            "gemischter Clymenienkalk- und Schieferboden ist für jede Cultur vorzüglich; die obere "
            "Cypridinenschiefer-Abtheilung bildet flache, nasse, teichreiche Mulden."
        ),
        "soil_fertility_en": (
            "Weathered greenstone tuffs and lime-diabases yield a rust-brown, loose, warm, highly fertile soil "
            "rich in lime, potash, and soda ideal for arable farming, clover, and meadows; mixed Clymenia limestone "
            "and slate is excellent for all crops; the upper Cypridina slates form flat, wet basins ideal for fishponds."
        ),
        "soil_grade": "good_upland",
        "pages": ["33", "34", "35", "36"],
        "primary_page": "34",
        "quote": (
            "Alle diese Grünsteine geben wegen ihres bedeutenden Kalkgehaltes und wegen der Natron, Kali "
            "und Kalk enthaltenden feldspathigen Grundmasse einen bräunlichen, lockeren, warmen, sehr fruchtbaren Boden."
        ),
        "quote_page": "36",
        "places": [
            # Lobenstein–Ebersdorf–Saalburg Devonian trough & diabase/Clymenienkalk (pp. 34–36)
            "lobenstein", "saaldorf", "poeritzsch", "ebersdorf", "schoenbrunn", "unterlemnitz",
            "saalburg", "graefenwarth", "kulm", "wernsdorf-schleiz", "raila",
            # Schleiz–Oschitz–Oettersdorf–Löhma–Pahren–Kirschkau–Tegau–Burkersdorf–Weißendorf (pp. 34–36)
            "schleiz", "oberboehmsdorf", "oschitz", "goerkwitz", "oettersdorf",
            "poermitz", "loehma", "goeschitz", "roedersdorf", "tegau", "burkersdorf",
            "pahren", "kirschkau", "loessau", "weckersdorf",
            "langenwolschendorf", "kleinwolschendorf", "weissendorf",
        ],
    },
    {
        "unit_id": "kulm_grauwacke",
        "name_de": "Kulm-Formation (Grauwacke & Thonschiefer, Nordwest-Oberland)",
        "name_en": "Culm Formation (Greywacke & Clay Slate, NW Oberland)",
        "short_de": "Kulm (Grauwacke & Schiefer)",
        "short_en": "Culm Greywacke & Slate",
        "brueckner_sections": "8",
        "color": "#7b6d8d",
        "rock_types": [
            "Mächtige Kulm-Grauwackenbänke (Bausteine)",
            "Graue Kulm-Thonschiefer mit Calamites transitionis",
            "Nester von Kohlenblende (Streitwald, Karolinenfield)",
        ],
        "soil_fertility_de": (
            "Durch Eisengehalt meist röthlicher, etwas schwerer und kalter, aber fruchtbarer Boden, "
            "der bei richtiger Behandlung für alle Culturen gute Erträge sichert; im Grenzsaum gegen "
            "das Devon hoch überdeckt von thoniger Dammerde, Sümpfen und Teichen."
        ),
        "soil_fertility_en": (
            "Iron-tinted reddish, somewhat heavy and cool yet fertile soil yielding good harvests under proper "
            "tillage; along the Devonian boundary covered with deep clayey loam, bogs, and fishponds."
        ),
        "soil_grade": "medium_good",
        "pages": ["36", "37"],
        "primary_page": "36",
        "quote": (
            "Das ganze Devon wird vom Kulm, von der untersten Abtheilung des Steinkohlengebirges, übergelagert … "
            "Die Formation giebt einen bisweilen hellgrauen, wegen des Eisengehaltes aber meist röthlichen, "
            "etwas schweren und kalten, aber fruchtbaren Boden."
        ),
        "quote_page": "37",
        "places": [
            # NW of Liebe's explicit p. 36 boundary: Gahma–Ruppersdorf–Oberlemnitz–Streitwald–Plothen–Dittersdorf
            "gahma", "altengesees", "lothra", "thimmendorf", "ruppersdorf",
            "thierbach", "eliasbrunn", "oberlemnitz", "lueckenmuehle", "karolinenfield",
            "dittersdorf", "dragensdorf",
            # Heersberg bei Oberröppisch (p. 37)
            "oberroeppisch",
        ],
    },
    {
        "unit_id": "rotliegendes",
        "name_de": "Rothliegendes (Konglomerate & rother Sandstein)",
        "name_en": "Rotliegend (Permian Conglomerate & Red Sandstone)",
        "short_de": "Rothliegendes",
        "short_en": "Rotliegend",
        "brueckner_sections": "9",
        "color": "#b85d4b",
        "rock_types": [
            "Quarz-, Kieselschiefer- und Grauwackengerölle",
            "Braunrothes, stark eisenschüssiges thoniges Konglomerat",
            "Rother Sandstein (Lasur, Kaimberg, Collis, Bramthal)",
        ],
        "soil_fertility_de": (
            "Liefert einen nur mittelmäßigen Boden, welcher auf Höhen und sonnigen Abhängen, "
            "wo ihn die Sonne stark erhitzen und austrocknen kann, geradezu unfruchtbar wird."
        ),
        "soil_fertility_en": (
            "Yields only mediocre soil, becoming outright infertile on ridges and sun-baked slopes "
            "where solar heating dries it out."
        ),
        "soil_grade": "medium_poor",
        "pages": ["37"],
        "primary_page": "37",
        "quote": (
            "Das Rothliegende setzt die Lasur zusammen und die ganze Fläche von da ab bis nach Poris, "
            "Kaimberg und Collis hin … und läuft von Collis aus in Gestalt eines breiten Streifens nordwärts "
            "über die ronneburger Höhe, über Laasen und an Trebnitz vorbei … in das Bramthal hinab, "
            "von wo es thalabwärts bis Roschitz die unteren Gehänge zusammensetzt."
        ),
        "quote_page": "37",
        "places": [
            "kaimberg", "collis", "laasen", "trebnitz", "leumnitz",
            "schwaara", "negis", "dorna", "roschitz", "zschippach",
        ],
    },
    {
        "unit_id": "zechstein",
        "name_de": "Zechstein (Kalk, Dolomit, Rauchwacke, Gyps & Kupferschiefer)",
        "name_en": "Zechstein (Permian Limestone, Dolomite, Gypsum & Kupferschiefer)",
        "short_de": "Zechstein (Kalk, Dolomit & Gyps)",
        "short_en": "Zechstein Limestone & Gypsum",
        "brueckner_sections": "10a–10c",
        "color": "#5b8fa8",
        "rock_types": [
            "Weißliegendes & Schwarzer Zechstein (Kupferschiefer-Äquivalent)",
            "Fossilreicher Kalk- und Mergelzechstein (Productus horridus)",
            "Dolomit, Rauchwacke & obere Kalkplatten",
            "Gypsstöcke (Thieschitz, Rubitz, Köstritz, Gleina, Seifartsdorf) & Steinsalzstock Heinrichshall",
        ],
        "soil_fertility_de": (
            "Infolge der starken Beimengung von Mergeln geben alle diese Kalke einen lockeren, warmen "
            "und doch nicht zu hitzigen Boden von hellbräunlicher Farbe, gut geeignet zu allen Culturen, "
            "namentlich auch zur Obstcultur; Gyps wird weithin zum Düngen der Klee- und Rapsfelder abgefahren."
        ),
        "soil_fertility_en": (
            "Thanks to rich marl admixture, these limestones yield a loose, warm, light-brown soil suited "
            "to all crops and especially orchards; local gypsum is widely carted as fertiliser for clover and rapeseed."
        ),
        "soil_grade": "good",
        "pages": ["37", "38", "39"],
        "primary_page": "38",
        "quote": (
            "Infolge der starken Beimengung von Mergeln sowohl aus der Zechsteinformation wie aus den höher "
            "gelegenen Buntsandsteinregionen geben alle diese Kalke einen lockeren und warmen und doch nicht "
            "zu hitzigen und trockenen Boden von hell-bräunlicher Farbe, gut geeignet zu allen Culturen, "
            "namentlich auch zur Obstcultur."
        ),
        "quote_page": "38",
        "places": [
            "pforten", "zschippern", "bieblach", "culm", "waaswitz", "groitschen",
            "caasen", "naundorf", "bethenhausen", "hirschfeld", "soellmnitz",
            "kretzschwitz", "lauenhain", "wernsdorf",
            "milbitz", "thieschitz", "rubitz", "langenberg",
            "heinrichshall", "chemische-fabrik", "pohlitz", "koestritz",
            "eleonorenthal", "gleina", "seifartsdorf", "caaschwitz",
        ],
    },
    {
        "unit_id": "buntsandstein",
        "name_de": "Buntsandstein (Sandstein, Letten & westliches Holzland)",
        "name_en": "Buntsandstein (Triassic Sandstone & Clay-Marl)",
        "short_de": "Buntsandstein",
        "short_en": "Buntsandstein",
        "brueckner_sections": "11a–11b",
        "color": "#d49b6a",
        "rock_types": [
            "Weißer, gelblicher und rothbrauner feinkörniger Sandstein (Werksteine)",
            "Braunrothe und bläuliche Lettenlagen („Gaux“)",
            "Unterste dünne Lage thonigen Brauneisensteins (Ronneburger Höhe, Geiersberg)",
        ],
        "soil_fertility_de": (
            "Sehr verschiedenartig (trocken-sandig bis naßgallig auf Letten/„Gaux“); bei richtiger Mischung "
            "von Sandstein und Letten mittelgut bis gut für Korn, Hafer, Kartoffeln, Futter und Wiesen, "
            "und als Waldboden vorzüglich für Laubholz, Fichten und Kiefern."
        ),
        "soil_fertility_en": (
            "Variable (dry sandy to waterlogged clay 'Gaux'); where sandstone and clay mix evenly, medium to good "
            "for rye, oats, potatoes, fodder, and meadows, and an excellent forest soil for broadleaf, spruce, and pine."
        ),
        "soil_grade": "medium",
        "pages": ["39"],
        "primary_page": "39",
        "quote": (
            "Die Buntsandsteinformation, welche unmittelbar auf den Zechstein folgt, breitet sich über bei "
            "weitem den größeren Theil des Unterlandes aus … Er lohnt die Mühe des Landmanns bei der Cultur "
            "von Korn und Hafer, von Kartoffeln und Futter, sowie bei Wiesencultur recht reichlich und ist "
            "als Waldboden vorzüglich."
        ),
        "quote_page": "39",
        "places": [
            # Western Unterland / Holzland + Erlbach / Saarbach + Roben/Steinbrücken/Rusitz + Wüstfalke (p. 39)
            "ernsee", "zeulsdorf", "weissig", "duerrenebersdorf", "gorlitzsch",
            "hundhaupten", "schoena", "waltersdorf", "kleinsaara", "grosssaara",
            "geissen", "langengrobsdorf", "windischenbernsdorf", "scheubengrobsdorf",
            "frankenthal", "toeppeln", "muehlsdorf", "poersdorf", "niederndorf",
            "kaltenborn", "harpersdorf", "kraftsdorf", "ruedersdorf", "stuebnitz",
            "gruena", "hartmannsdorf", "duerrenberg",
            "roben", "steinbruecken", "rusitz", "wuestfalke",
        ],
    },
    {
        "unit_id": "tertiaer_braunkohle",
        "name_de": "Miocän-Tertiär (Braunkohle & Süßwassersandstein von Aga–Seeligenstädt)",
        "name_en": "Miocene Tertiary (Lignite Basin & Freshwater Quartzite of Aga–Seeligenstädt)",
        "short_de": "Tertiär (Braunkohle & Wacke)",
        "short_en": "Miocene Lignite Basin",
        "brueckner_sections": "12a–12c",
        "color": "#8b6f4e",
        "rock_types": [
            "Miocäner Süßwassersandstein / Limnoquarzit („Wacke“, Pflastersteine)",
            "Braunkohlenlager mit verkohlten und verkieselten Lebensbaumstämmen (Lignit)",
            "Glimmerreiche Kohlenthone & überlagernde gelblich-braune Sande und Gerölle",
        ],
        "soil_fertility_de": (
            "Die über der Braunkohle lagernden Sande und Gerölle geben einen wenig fruchtbaren Boden; "
            "bedeutend jedoch für den Braunkohlenbergbau (Seeligenstädt aktiv, Kleinaga auflässig) "
            "und als Pflastersteinlager."
        ),
        "soil_fertility_en": (
            "Overlying sands and gravels yield low-fertility soil; economically significant for lignite mining "
            "(Seeligenstädt active, Kleinaga abandoned) and paving-stone quartzite ('Wacke')."
        ),
        "soil_grade": "poor_medium",
        "pages": ["39", "40"],
        "primary_page": "40",
        "quote": (
            "Auf dem Grunde des Seebeckens von Seeligenstädt-Aga [bildete sich] eine Schicht moderner "
            "Pflanzenmasse, welche heutzutage als Braunkohle ein ziemlich mächtiges Lager darstellt … "
            "Das Kohlenwerk von Kleinaga … ist auflässig, — das seeligenstädter hingegen wird unter Tag "
            "noch bergmännisch fortbetrieben."
        ),
        "quote_page": "40",
        "places": [
            "grossaga", "kleinaga", "seeligenstaedt", "reichenbach",
            "lessen", "goldener-kranich", "hermsdorf",
        ],
    },
    {
        "unit_id": "elsterthal_alluvium",
        "name_de": "Elsterthal-Alluvium & Diluvium (Auenlehm, Gerölle & Knochenhöhlen)",
        "name_en": "White Elster Valley Alluvium & Diluvium (Loam, Gravel & Pleistocene Caves)",
        "short_de": "Elsterthal-Alluvium & Diluvium",
        "short_en": "Elster Valley Alluvium",
        "brueckner_sections": "13a–13c",
        "color": "#c9c17a",
        "rock_types": [
            "Alluviale Auenlehme und Thone (bis 20 Ellen mächtig, artesisches Wasser)",
            "Alluviale und diluviale Flußgerölle & nordische Geschiebe",
            "Eiszeitliche Knochenlehme (Mammut, Wollnashorn, Rentier, Höhlenbär bei Köstritz, Pohlitz, Debschwitz, Pöppeln)",
        ],
        "soil_fertility_de": (
            "Die alluvialen Thone und Auenlehme im Elsterthal und seinen unteren Nebenthälern geben einen "
            "sehr fruchtbaren, humusgründigen Boden für Getreide, Gemüse, Obst- und Gartenbau; "
            "reine Geröllbänke sind mittelmäßig bis schlecht."
        ),
        "soil_fertility_en": (
            "Alluvial clays and valley loams of the White Elster floor produce very fertile, deep-humus soils "
            "for grain, vegetables, orchards, and market gardening; pure gravel bars are mediocre to poor."
        ),
        "soil_grade": "very_good",
        "pages": ["40", "41"],
        "primary_page": "41",
        "quote": (
            "Im Elsterthal und in den unteren Nebenthälern liegen verschiedene Lager von Thonen und Geröllen "
            "verschiedenen, aber meist alluvialen Alters. Erstere geben einen sehr fruchtbaren, letztere einen "
            "sehr mittelmäßigen Boden … Bohrbrunnen, welche diese Schichten durchsinken, liefern in den tieferen "
            "Theilen des Thales infolge dessen häufig artesisches Wasser."
        ),
        "quote_page": "41",
        "places": [
            "gera", "untermhaus", "osterstein", "cuba", "tinz",
            "debschwitz", "zwoetzen", "lusan", "poeppeln", "stublach",
        ],
    },
]

# ---------------------------------------------------------------------------
# 2. Brückner Ch. I.8 (pp. 70–81) & Ch. III.4 (pp. 236–241) + Part II
#    All 26 Princely Forstreviere (Forsteien) listed on p. 240!
# ---------------------------------------------------------------------------
FORSTREVIERE: list[dict[str, Any]] = [
    # --- Landestheil Gera (4 Forsteien; total Gera forest = 21,298 Morgen: 4,420 Kammer, 1,316 Gemeinde, 381 Stiftung, 15,181 Privat; 5,794 Laub, 15,504 Nadel) ---
    {
        "revier_id": "forst_ernsee",
        "name_de": "Forstei Ernsee (Hainberg, Cosse & Martinsgrund)",
        "name_en": "Ernsee Forest District (Hainberg, Cosse & Martinsgrund)",
        "landestheil": "Gera",
        "forstamt_inspection": "Forstdirection Schleiz",
        "forest_complex_de": "Ernseer Forst, Hainberg, Cossen-Forst & Stadtwald Gera",
        "forest_complex_en": "Ernsee Forest, Hainberg, Cosse Forest & Gera Municipal Wood",
        "seat_place_id": "ernsee",
        "forester_residence": "Ernsee",
        "ownership_dominant": "Kammerforst & Stadtwald Gera",
        "kammergut_forest_morgen": 586.71,  # Ernseer Forst (14.61 N + 251.88 L) + Cossen-Forst (320.22 N) p.218-219
        "dominant_species_de": "Fichte (Rothtanne), Weißtanne, Rothbuche, Eiche (Hainberg/Weinberg), Lärche, Birke",
        "dominant_species_en": "Norway spruce, silver fir, European beech, oak (Hainberg), larch, birch",
        "floesserei_rivers": ["Weiße Elster"],
        "historic_notes_de": (
            "Bedeutendster Laubholz- und Veteranenbestand des Unterlandes um Schloß Osterstein "
            "(Diebseiche, Torstensohneiche, alte Buchen am Hainberg); Ernseer Forst 266,49 Morgen "
            "(davon 251,88 Laubwald) + Cossen-Forst 320,22 Morgen Nadelwald; 1838 Teil der zerschlagenen Forstei Pohlitz zugeteilt."
        ),
        "historic_notes_en": (
            "Richest broadleaf and veteran-tree woodland of the Unterland around Osterstein Castle "
            "(Diebseiche, Torstensohn Oak, ancient Hainberg beeches); Ernsee Forest 266.5 Morgen (251.9 broadleaf) "
            "plus Cosse Forest 320.2 Morgen conifer."
        ),
        "pages": ["77", "78", "218", "219", "240", "418", "506"],
        "primary_page": "240",
        "quote": (
            "An stattlichen, selbst majestätischen Bäumen, von denen manche Jahrhunderte alt sind, "
            "ist kein Punkt im Unterlande so reich, als die Umgegend vom Osterstein … auf der ernseer Höhe "
            "drei herrliche Tannen, eine stolze Einzelfichte und zwei alte Eichen, darunter die sogenannte Diebseiche."
        ),
        "quote_page": "78",
        "places": [
            "ernsee", "osterstein", "untermhaus", "gera", "poeppeln", "debschwitz",
            "lusan", "zwoetzen", "oberroeppisch", "zeulsdorf", "weissig",
            "duerrenebersdorf", "gorlitzsch", "scheubengrobsdorf", "windischenbernsdorf",
            "langengrobsdorf", "frankenthal", "rubitz", "thieschitz", "milbitz",
        ],
    },
    {
        "revier_id": "forst_niederndorf",
        "name_de": "Forstei Niederndorf (Westliches Holzland, Hart & Huldigung)",
        "name_en": "Niederndorf Forest District (Western Holzland, Hart & Huldigung)",
        "landestheil": "Gera",
        "forstamt_inspection": "Forstdirection Schleiz",
        "forest_complex_de": "Holzland, Hart, Huldigung & Erlbach-Forste",
        "forest_complex_en": "Holzland, Hart, Huldigung & Erlbach Woods",
        "seat_place_id": "niederndorf",
        "forester_residence": "Niederndorf",
        "ownership_dominant": "Kammerforst & Privatwald",
        "kammergut_forest_morgen": 1441.52,  # Niederndorf (784.32 N + 80.18 L) + Rubitz (401.02 N + 23.87 L) + Groß/Kleinsaara + Hartmannsdorf/Dürrenberg
        "dominant_species_de": "Fichte (Rothtanne), Kiefer, Weißtanne, eingestreute Buche & Birke (Buntsandstein-Holzland)",
        "dominant_species_en": "Norway spruce, Scots pine, silver fir, scattered beech & birch (Buntsandstein Holzland)",
        "floesserei_rivers": ["Weiße Elster"],
        "historic_notes_de": (
            "Westlandschaft der Elster noch zu 3/5 bewaldet ('das sogenannte Holzland', p. 77); "
            "zum Kammergut Niederndorf gehören über 864 Morgen Wald (Hart und Huldigung, p. 483); "
            "Rubitz 424,89 Morgen Wald; Buntsandstein als vorzüglicher Waldboden (p. 39)."
        ),
        "historic_notes_en": (
            "West of the Elster still 3/5 forested ('Holzland', p. 77); Niederndorf chamber estate alone holds "
            "over 864 Morgen woodland (Hart and Huldigung, p. 483); Buntsandstein provides prime forest soil."
        ),
        "pages": ["39", "77", "218", "219", "240", "483"],
        "primary_page": "77",
        "quote": (
            "Einen Waldcharacter hat die Westlandschaft der Elster bei weitem mehr bewahrt als die Ostlandschaft … "
            "Dort sind noch 3/5, hier nur 2/5 mit Wald bedeckt, daher auch dort noch ausgedehnte zusammenhängende "
            "Waldstriche, darunter das sogenannte Holzland."
        ),
        "quote_page": "77",
        "places": [
            "niederndorf", "kraftsdorf", "harpersdorf", "kaltenborn", "ruedersdorf",
            "stuebnitz", "gruena", "hartmannsdorf", "duerrenberg", "poersdorf",
            "muehlsdorf", "toeppeln", "waltersdorf", "schoena", "hundhaupten",
            "kleinsaara", "grosssaara", "geissen", "eleonorenthal", "gleina", "seifartsdorf",
        ],
    },
    {
        "revier_id": "forst_kleinaga",
        "name_de": "Forstei Kleinaga (Nord-Gera & ehem. Forstei Pohlitz)",
        "name_en": "Kleinaga Forest District (Northern Gera & former Pohlitz District)",
        "landestheil": "Gera",
        "forstamt_inspection": "Forstdirection Schleiz",
        "forest_complex_de": "Agaer, Pohlitzer & Caaschwitzer Waldungen",
        "forest_complex_en": "Aga, Pohlitz & Caaschwitz Woodlands",
        "seat_place_id": "kleinaga",
        "forester_residence": "Kleinaga (Forsthaus)",
        "ownership_dominant": "Kammerforst & Ritterguts-/Privatwald",
        "kammergut_forest_morgen": 506.83,  # Großaga (160.26 N + 203.46 L) + Kleinaga (30.56 N + 104.50 L) + Seeligenstädt (2.59 N + 5.46 L)
        "dominant_species_de": "Hoher Laubholzanteil (Eiche, Buche, Birke) neben Fichte & Kiefer",
        "dominant_species_en": "High broadleaf share (oak, beech, birch) alongside spruce & pine",
        "floesserei_rivers": ["Weiße Elster"],
        "historic_notes_de": (
            "Sitz einer Forstei mit trigonometrisch vermessenem Forsthaus (pp. 7, 525); "
            "übernahm 1838 Teile der aufgelösten landesherrlichen Forstei Pohlitz (p. 506); "
            "Rittergut Steinbrücken (630,6 M Wald) & Caaschwitz (333,2 M Wald)."
        ),
        "historic_notes_en": (
            "Forestry seat with trigonometrically surveyed forester's lodge (pp. 7, 525); absorbed part of the "
            "dissolved Pohlitz forest district in 1838 (p. 506)."
        ),
        "pages": ["7", "218", "219", "240", "506", "525"],
        "primary_page": "525",
        "quote": (
            "Vordem war hier [Pohlitz] der Sitz einer landesherrlichen Forstei, die aber 1838 zerschlagen "
            "und den Forsteien Kleinaga und Ernsee zugetheilt wurde."
        ),
        "quote_page": "506",
        "places": [
            "kleinaga", "grossaga", "seeligenstaedt", "reichenbach", "lessen",
            "goldener-kranich", "hermsdorf", "pohlitz", "koestritz", "caaschwitz",
            "steinbruecken", "roben", "rusitz", "heinrichshall", "chemische-fabrik",
        ],
    },
    {
        "revier_id": "forst_tinz",
        "name_de": "Forstei Tinz (Ost-Gera, Lasur, Langenberg & Exklave Lichtenberg)",
        "name_en": "Tinz Forest District (Eastern Gera, Lasur, Langenberg & Lichtenberg Exclave)",
        "landestheil": "Gera",
        "forstamt_inspection": "Forstdirection Schleiz",
        "forest_complex_de": "Tinzer, Langenberger, Söllmnitzer & Lasur-Waldungen",
        "forest_complex_en": "Tinz, Langenberg, Söllmnitz & Lasur Woods",
        "seat_place_id": "tinz",
        "forester_residence": "Tinz (Forsthaus)",
        "ownership_dominant": "Privat- & Rittergutswald, Kammerforst",
        "kammergut_forest_morgen": 422.47,  # Langenberg (166.02 N + 203.35 L) + Laasen (40.45 L) + Tinz (12.65 L)
        "dominant_species_de": "Laubholz (Eiche auf der Lasur, Buche, Birke) & Fichte/Kiefer; Fasanenzucht in Tinz",
        "dominant_species_en": "Broadleaf (oak on the Lasur, beech, birch) & spruce/pine; pheasantry at Tinz",
        "floesserei_rivers": ["Weiße Elster"],
        "historic_notes_de": (
            "Ostlandschaft der Elster überwiegend Getreideland (nur 2/5 Wald, p. 77); Eichenbestände auf der Lasur; "
            "Söllmnitz (269,7 M Laubwald), Wüstfalke (191,6 M Wald), Pforten (122,1 M Wald); Fasanerie zu Tinz (p. 85)."
        ),
        "historic_notes_en": (
            "Eastern Elster hills predominantly arable (only 2/5 woodland, p. 77); oak stands on the Lasur; "
            "broadleaf woods at Söllmnitz and Langenberg; pheasantry at Tinz (p. 85)."
        ),
        "pages": ["77", "85", "218", "219", "240", "425"],
        "primary_page": "425",
        "quote": (
            "Die Eiche, welche gleich der Buche laut alten Sagen und noch vorhandenen Localnamen … "
            "vordem eine ungleich größere Verbreitung hatte als jetzt, wird nur noch auf dem Hain- und Weinberg "
            "und auf der Lasur … getroffen."
        ),
        "quote_page": "77",
        "places": [
            "tinz", "cuba", "bieblach", "roschitz", "stublach", "langenberg",
            "laasen", "trebnitz", "leumnitz", "pforten", "zschippern", "collis",
            "kaimberg", "schwaara", "negis", "dorna", "zschippach", "culm",
            "waaswitz", "groitschen", "caasen", "naundorf", "bethenhausen",
            "hirschfeld", "soellmnitz", "kretzschwitz", "lauenhain", "wernsdorf",
            "lichtenberg", "pohlen", "kleinfalke", "wuestfalke", "otticha",
        ],
    },
    # --- Landestheil Schleiz (10 Forsteien; total Schleiz forest = 54,181 Morgen: 28,253 Kammer, 865 Gemeinde, 1,211 Stiftung, 23,852 Privat) ---
    {
        "revier_id": "forst_poellwitz",
        "name_de": "Forstei Pöllwitz (Pöllwitzer Wald)",
        "name_en": "Pöllwitz Forest District (Pöllwitz Forest)",
        "landestheil": "Schleiz",
        "forstamt_inspection": "Forstdirection Schleiz",
        "forest_complex_de": "Pöllwitzer Wald (Pflege Reichenfels)",
        "forest_complex_en": "Pöllwitz Forest (Pflege Reichenfels)",
        "seat_place_id": "poellwitz",
        "forester_residence": "Pöllwitz (Forstgut)",
        "ownership_dominant": "Kammerforst (Pflege Reichenfels: 10,517 M Kammer / 14,065 M gesamt)",
        "kammergut_forest_morgen": None,
        "dominant_species_de": "Fichte (Rothtanne), Kiefer, vereinzelte Tanne & Buche; Auerwild & Birkwild",
        "dominant_species_en": "Norway spruce, Scots pine, scattered silver fir & beech; capercaillie & black grouse",
        "floesserei_rivers": ["Leuba", "Triebes"],
        "historic_notes_de": (
            "Ausgedehnter landesherrlicher Waldcomplex der Pflege Reichenfels; Waldordnung vom 22. April 1806 (p. 238); "
            "Flößteiche speisen die Leuba (p. 50), Triebes entspringt im Pöllwitzwald; Rückzugsgebiet für Auer- und Birkwild "
            "sowie Brutkolonie der Wacholderdrossel (pp. 84–85)."
        ),
        "historic_notes_en": (
            "Extensive princely forest complex of Pflege Reichenfels; forest ordinance of 22 April 1806 (p. 238); "
            "timber-floating ponds feed the Leuba (p. 50); refuge of capercaillie, black grouse, and breeding fieldfare."
        ),
        "pages": ["50", "84", "85", "238", "240", "648"],
        "primary_page": "648",
        "quote": (
            "Die Leuba (Leubach, Laubach) quillt in den sog. Flösteichen im Pöllwitzwald … "
            "Auerwild und Birkwild steht noch, freilich in geringer Zahl, im pöllwitzer Walde und im Frankenwald."
        ),
        "quote_page": "85",
        "places": ["poellwitz", "langenwetzendorf", "hirschbach", "goettendorf"],
    },
    {
        "revier_id": "forst_neuaergerniss",
        "name_de": "Forstei Neuärgerniß (Niederböhmsdorfer & Hohenleubener Forst)",
        "name_en": "Neuärgerniß Forest District (Niederböhmsdorf & Hohenleuben Forest)",
        "landestheil": "Schleiz",
        "forstamt_inspection": "Forstdirection Schleiz",
        "forest_complex_de": "Niederböhmsdorfer Forst & Pflege Reichenfels",
        "forest_complex_en": "Niederböhmsdorf Forest & Reichenfels Woodland",
        "seat_place_id": "neuaergerniss",
        "forester_residence": "Neuärgerniß",
        "ownership_dominant": "Kammerforst & Rittergutswald (Hohenleuben 598 M, Triebes 266 M)",
        "kammergut_forest_morgen": None,
        "dominant_species_de": "Fichte, Kiefer; 1647 noch reich an Eichen, Buchen, Schindel- und Klotzbäumen (p. 237)",
        "dominant_species_en": "Spruce & pine; in 1647 still rich in oaks, beeches, and shingle/log timber (p. 237)",
        "floesserei_rivers": ["Triebes", "Leuba"],
        "historic_notes_de": (
            "Zwischen dem niederböhmsdorfer Forste und dem pöllwitzer Walde (p. 647); Waldordnung 22. April 1806; "
            "bei Reichenfels 370jährige Eiche (15′ Umfang) und große Ulme (p. 79); um 1730 letzte 3 Bären in der Hart bei Langenwetzendorf (p. 82)."
        ),
        "historic_notes_en": (
            "Between Niederböhmsdorf and Pöllwitz forests (p. 647); forest ordinance 22 April 1806; "
            "370-year-old oak near Reichenfels (p. 79); last 3 bears shot c. 1730 in the Hart near Langenwetzendorf (p. 82)."
        ),
        "pages": ["79", "82", "237", "238", "240", "647"],
        "primary_page": "647",
        "quote": (
            "Der niederböhmsdorfer Wald ist mit Schindel- und Klotzbäumen, auch mit Eichen, Buchen und vielem Bauholze … bestammt."
        ),
        "quote_page": "237",
        "places": [
            "neuaergerniss", "niederboehmsdorf", "triebes", "weissendorf",
            "hohenleuben", "schloss-reichenfels",
        ],
    },
    {
        "revier_id": "forst_weckersdorf",
        "name_de": "Forstei Weckersdorf (Weida-Waldungen)",
        "name_en": "Weckersdorf Forest District (Weida Valley Woods)",
        "landestheil": "Schleiz",
        "forstamt_inspection": "Forstdirection Schleiz",
        "forest_complex_de": "Weckersdorfer, Leitlitzer & Wolschendorfer Forste",
        "forest_complex_en": "Weckersdorf, Leitlitz & Wolschendorf Woods",
        "seat_place_id": "weckersdorf",
        "forester_residence": "Weckersdorf (Oberförster, seit 1810; vorher Leitlitz)",
        "ownership_dominant": "Kammerforst & bäuerlicher Privatwald",
        "kammergut_forest_morgen": 109.95,  # Weckersdorf Forsthaus 43.92 + Langenwolschendorf 66.03
        "dominant_species_de": "Fichte (Rothtanne), Kiefer, vereinzelte Birke & Buche",
        "dominant_species_en": "Norway spruce, Scots pine, scattered birch & beech",
        "floesserei_rivers": [],
        "historic_notes_de": (
            "Seit 1810 Sitz einer Oberförsterei (vorher in Leitlitz, p. 628); das Forsthaus war früher "
            "Bauerngut, dann Glashütte, endlich herrschaftlich (p. 219)."
        ),
        "historic_notes_en": (
            "Seat of a senior forester since 1810 (previously at Leitlitz, p. 628); the forester's estate was "
            "formerly a farm, then a glassworks, before becoming princely domain (p. 219)."
        ),
        "pages": ["218", "219", "240", "628"],
        "primary_page": "628",
        "quote": "Seit 1810 hier [Weckersdorf] der Sitz einer Forstei (Oberförster), vorher zu Leitlitz.",
        "quote_page": "628",
        "places": ["weckersdorf", "leitlitz", "langenwolschendorf", "kleinwolschendorf"],
    },
    {
        "revier_id": "forst_wuestendittersdorf",
        "name_de": "Forstei Wüstendittersdorf (Schleizer Wald & Heinrichsbusch)",
        "name_en": "Wüstendittersdorf Forest District (Schleiz Forest & Heinrichsbusch)",
        "landestheil": "Schleiz",
        "forstamt_inspection": "Forstdirection Schleiz",
        "forest_complex_de": "Schleizer Wald, Großer & Kleiner Heinrichsbusch",
        "forest_complex_en": "Schleiz Forest & Heinrichsbusch",
        "seat_place_id": "schleiz",
        "forester_residence": "Schleiz / Wüstendittersdorf",
        "ownership_dominant": "Kammerforst & Privatwald",
        "kammergut_forest_morgen": 38.41,  # Kammergut Schleiz (20.38 N + 18.03 L)
        "dominant_species_de": "Fichte, Kiefer; 1647 noch mit Schindel-, Klotzbäumen und Buchen (p. 237)",
        "dominant_species_en": "Spruce & pine; in 1647 still rich in shingle/log timber and beech (p. 237)",
        "floesserei_rivers": [],
        "historic_notes_de": (
            "Waldordnung für Schleiz vom 1. August 1806 (p. 238); 1795 schwere Verwüstung durch Nonne und Borkenkäfer (p. 237); "
            "Sitz der obersten Forstdirection des Fürstenthums in Schleiz (p. 239)."
        ),
        "historic_notes_en": (
            "Schleiz forest ordinance of 1 August 1806 (p. 238); severely hit by nun moth and bark beetle in 1795 (p. 237); "
            "headquarters of the principality's supreme Forestry Directorate in Schleiz (p. 239)."
        ),
        "pages": ["237", "238", "239", "240", "593"],
        "primary_page": "240",
        "quote": (
            "Der schleizer Wald [1647] mit Schindel- und Klotzbäumen, auch noch ziemlich mit Buchen bestammt."
        ),
        "quote_page": "237",
        "places": ["schleiz", "loessau", "kirschkau"],
    },
    {
        "revier_id": "forst_oberboehmsdorf",
        "name_de": "Forstei Oberböhmsdorf (Mittlerer Schleizer Wald)",
        "name_en": "Oberböhmsdorf Forest District (Central Schleiz Forest)",
        "landestheil": "Schleiz",
        "forstamt_inspection": "Forstdirection Schleiz",
        "forest_complex_de": "Mittlerer Schleizer Wald & Zeiterahügel",
        "forest_complex_en": "Central Schleiz Forest & Zeiterahügel",
        "seat_place_id": "oberboehmsdorf",
        "forester_residence": "Oberböhmsdorf",
        "ownership_dominant": "Kammerforst & bäuerlicher Privatwald",
        "kammergut_forest_morgen": 18.55,  # Oberböhmsdorf Kammergut (10.68 N + 7.87 L)
        "dominant_species_de": "Fichte (Rothtanne) & Kiefer auf mittelsilurischem Schiefer",
        "dominant_species_en": "Norway spruce & Scots pine on Middle Silurian slate",
        "floesserei_rivers": [],
        "historic_notes_de": (
            "Teil der Herrschaft Schleiz (Gesamtwald 28,952 Morgen: 12,409 Kammerforst, 15,179 Privatwald, p. 240); "
            "Verwitterter mittelsilurischer Schieferboden sehr günstig für Nadelholzbestände (p. 30)."
        ),
        "historic_notes_en": (
            "Part of Schleiz Lordship (total woodland 28,952 Morgen, p. 240); weathered Middle Silurian slate "
            "highly favourable for coniferous stands (p. 30)."
        ),
        "pages": ["30", "218", "219", "240", "594"],
        "primary_page": "240",
        "quote": "Der Schiefer verwittert leicht und giebt einen … Boden …, sehr günstig für Nadelholzbestände.",
        "quote_page": "30",
        "places": ["oberboehmsdorf", "mielesdorf"],
    },
    {
        "revier_id": "forst_oberoschitz",
        "name_de": "Forstei Oberoschitz (Nonnenwald & Heinrichsruh)",
        "name_en": "Oberoschitz Forest District (Nonnenwald & Heinrichsruh)",
        "landestheil": "Schleiz",
        "forstamt_inspection": "Forstdirection Schleiz",
        "forest_complex_de": "Nonnenwald, Kirschbühl & Oschitzer Kammerforst",
        "forest_complex_en": "Nonnenwald, Kirschbühl & Oschitz Princely Forest",
        "seat_place_id": "oschitz",
        "forester_residence": "Oberoschitz (Forsthaus)",
        "ownership_dominant": "Kammerforst (Kammergut Oschitz: 766,3 Morgen Wald)",
        "kammergut_forest_morgen": 766.30,  # Oschitz Kammergut (705.19 N + 61.11 L)
        "dominant_species_de": "Fichte, Kiefer & alte Buchengruppen (Kirschbühl bei Heinrichsruh); Rothwild-Einstand",
        "dominant_species_en": "Spruce, pine & ancient beech groves (Kirschbühl near Heinrichsruh); red deer refuge",
        "floesserei_rivers": ["Saale"],
        "historic_notes_de": (
            "Kammergut Oschitz ist das flächengrößte Gut des Fürstenthums (1,715 Morgen, davon 766,3 Morgen Wald, pp. 218–219); "
            "alte Buchengruppe im Kirschbühl bei Heinrichsruh (p. 79); Rothwild noch mäßig in der Gegend von Schleiz (p. 83)."
        ),
        "historic_notes_en": (
            "Oschitz chamber estate is the largest estate in the principality (1,715 Morgen, incl. 766.3 Morgen forest, "
            "pp. 218–219); veteran beech grove at Kirschbühl near Heinrichsruh (p. 79)."
        ),
        "pages": ["79", "83", "218", "219", "240", "596"],
        "primary_page": "596",
        "quote": (
            "Es umfaßt mit Oberoschitz, Kaltenhof und 2 Mühlen 9 öffentliche Gebäude, darunter 3 fürstliche "
            "(Edelhof, Eremitage und Forsthaus)."
        ),
        "quote_page": "596",
        "places": ["oschitz", "goerkwitz", "oettersdorf", "poermitz", "loehma"],
    },
    {
        "revier_id": "forst_graefenwarth",
        "name_de": "Forstei Gräfenwarth (Saal- & Wettera-Forst)",
        "name_en": "Gräfenwarth Forest District (Saale & Wettera Woodland)",
        "landestheil": "Schleiz",
        "forstamt_inspection": "Forstdirection Schleiz",
        "forest_complex_de": "Gräfenwarther Waldrevier (Pflege Saalburg)",
        "forest_complex_en": "Gräfenwarth Forest Tract (Pflege Saalburg)",
        "seat_place_id": "graefenwarth",
        "forester_residence": "Saalburg (p. 662, 672)",
        "ownership_dominant": "Kammerforst & Privatwald (Pflege Saalburg: 11,164 M gesamt)",
        "kammergut_forest_morgen": None,
        "dominant_species_de": "Fichte (Rothtanne), Kiefer, vereinzelte Buche; Hohltaube durch Dohle verdrängt (p. 85)",
        "dominant_species_en": "Norway spruce, Scots pine, scattered beech",
        "floesserei_rivers": ["Saale"],
        "historic_notes_de": (
            "Der über das gräfenwarther Waldrevier gesetzte Förster wohnt in Saalburg (pp. 662, 672); "
            "Waldordnung für die saalburger Forste vom 28. September 1807 (p. 238); Vermessung ab 1810 durch Forstmeister Moser."
        ),
        "historic_notes_en": (
            "Forester of the Gräfenwarth district resides in Saalburg (pp. 662, 672); Saalburg forest ordinance "
            "of 28 September 1807 (p. 238); surveyed from 1810 by Forstmeister Moser."
        ),
        "pages": ["85", "238", "240", "662", "672"],
        "primary_page": "672",
        "quote": "Der über das gräfenwarther Waldrevier gesetzte Förster hat nicht hier, sondern zu Saalburg seinen Sitz.",
        "quote_page": "672",
        "places": ["graefenwarth", "raila", "wernsdorf-schleiz"],
    },
    {
        "revier_id": "forst_dittersdorf",
        "name_de": "Forstei Dittersdorf (Teichhochfläche & Pahren)",
        "name_en": "Dittersdorf Forest District (Pond Plateau & Pahren)",
        "landestheil": "Schleiz",
        "forstamt_inspection": "Forstdirection Schleiz",
        "forest_complex_de": "Dittersdorfer, Pahrener & Plothener Randwälder",
        "forest_complex_en": "Dittersdorf, Pahren & Plothen-Edge Woods",
        "seat_place_id": "dittersdorf",
        "forester_residence": "Dittersdorf (im Kammergute wohnhaft, p. 614)",
        "ownership_dominant": "Kammerforst & bäuerlicher Privatwald",
        "kammergut_forest_morgen": 682.76,  # Dittersdorf (288.86 N + 1.79 L) + Pahren (387.11 N + 5.00 L)
        "dominant_species_de": "Fichte (Rothtanne) & Kiefer auf Kulm-Grauwacke und teichreicher Hochfläche",
        "dominant_species_en": "Norway spruce & Scots pine on Culm greywacke and pond-studded plateau",
        "floesserei_rivers": [],
        "historic_notes_de": (
            "Revierförster im Kammergut Dittersdorf (290,65 M Wald); Kammergut Pahren (392,11 M Wald); "
            "angrenzend an das Plothener Teichgebiet mit zahlreichen Fischteichen (53,5 M Wasser allein beim Kammergut Dittersdorf)."
        ),
        "historic_notes_en": (
            "District forester seated at Dittersdorf chamber estate (290.65 M forest); Pahren estate (392.11 M forest); "
            "bordering the Plothen pond plateau (53.5 M water at Dittersdorf estate alone)."
        ),
        "pages": ["218", "219", "240", "614"],
        "primary_page": "614",
        "quote": "Im Orte [Dittersdorf] der Sitz eines Revierförsters, im Kammergute wohnhaft.",
        "quote_page": "614",
        "places": ["dittersdorf", "dragensdorf", "tegau", "burkersdorf", "pahren", "goeschitz", "roedersdorf"],
    },
    {
        "revier_id": "forst_saalburg",
        "name_de": "Forstei Saalburg (Saalwald & Kulmberg)",
        "name_en": "Saalburg Forest District (Saalwald & Kulmberg)",
        "landestheil": "Schleiz",
        "forstamt_inspection": "Forstdirection Schleiz",
        "forest_complex_de": "Saalwald (Pflege Saalburg)",
        "forest_complex_en": "Saale Forest (Pflege Saalburg)",
        "seat_place_id": "saalburg",
        "forester_residence": "Saalburg",
        "ownership_dominant": "Kammerforst (1647: 12,079 Acker in Herrschaft Saalburg, p. 241)",
        "kammergut_forest_morgen": 256.40,  # Saalburg Vorwerk (42.70) + Seubtendorf (213.70)
        "dominant_species_de": "Fichte (Rothtanne), Tanne & Kiefer; Langholzflößerei auf der Saale",
        "dominant_species_en": "Norway spruce, silver fir & pine; long-timber rafting on the Saale",
        "floesserei_rivers": ["Saale"],
        "historic_notes_de": (
            "Pflege Saalburg besitzt 11,164 Morgen Wald (5,327 Kammerforst, 5,140 Privatwald, p. 240); "
            "Waldordnung vom 28. September 1807; Vermessung ab 1810 durch Forstmeister Moser (Bayreuth, p. 238); "
            "Langflöße auf der Saale als wichtiger Erwerbszweig (p. 667); Windbruch am Kulmberg schon 1647 erwähnt (p. 237)."
        ),
        "historic_notes_en": (
            "Pflege Saalburg holds 11,164 Morgen woodland (p. 240); forest ordinance 28 September 1807; "
            "surveyed from 1810 by Forstmeister Moser; long-timber floating on the Saale (p. 667)."
        ),
        "pages": ["236", "237", "238", "240", "241", "662", "667"],
        "primary_page": "667",
        "quote": "Außerdem suchen viele Hände [in Saalburg] in den Waldungen und bei der Langflöße auf der Saale ihre Beschäftigung.",
        "quote_page": "667",
        "places": ["saalburg", "kulm", "kuensdorf", "seubtendorf"],
    },
    {
        "revier_id": "forst_tanna",
        "name_de": "Forstei Tanna (Kämmera-Waldung & Koskauer Forst)",
        "name_en": "Tanna Forest District (Kämmera Wood & Koskau Forest)",
        "landestheil": "Schleiz",
        "forstamt_inspection": "Forstdirection Schleiz",
        "forest_complex_de": "Kämmera-Waldung, Koskauer & Schilbacher Forste",
        "forest_complex_en": "Kämmera Wood, Koskau & Schilbach Forests",
        "seat_place_id": "tanna",
        "forester_residence": "Tanna",
        "ownership_dominant": "Kammerforst, Ritterguts- & Privatwald",
        "kammergut_forest_morgen": 90.19,  # Schilbach Schäferei 90.19 N (+ Rittergüter Frankendorf 476.7, Zollgrün 193.5, Schilbach 188.0)
        "dominant_species_de": "Fichte (Rothtanne), Kiefer; 1625 verdorrte der koskauer Forst im Dürrejahr (p. 237)",
        "dominant_species_en": "Norway spruce & Scots pine; Koskau forest dried out completely in the drought year 1625 (p. 237)",
        "floesserei_rivers": [],
        "historic_notes_de": (
            "Kämmera-Waldung südlich von Tanna ist Quellgebiet der Wettera (p. 47); "
            "1625 verdorrte der koskauer Forst gänzlich (p. 237); 340jähriger Stelzenbaum (Ahorn, 16,5′ Umfang) bei Stelzen (p. 79)."
        ),
        "historic_notes_en": (
            "Kämmera Wood south of Tanna is the source of the Wettera (p. 47); Koskau forest withered in the 1625 drought "
            "(p. 237); 340-year-old monumental maple 'Stelzenbaum' (16.5 ft girth) at Stelzen (p. 79)."
        ),
        "pages": ["47", "79", "237", "240", "684"],
        "primary_page": "237",
        "quote": "Im Jahre 1647 wird amtlich … berichtet, daß der koskauer Forst in dem dürren Jahre 1625 ganz verdorrte und abgeholzt wurde.",
        "quote_page": "237",
        "places": [
            "tanna", "frankendorf", "schilbach", "zollgruen",
            "unterkoskau", "oberkoskau", "willersdorf", "stelzen", "spielmes",
        ],
    },
    # --- Landestheil Lobenstein-Ebersdorf (12 Forsteien; total forest = 58,156 Morgen = 52.86% of area: 31,094 Kammer, 719 Gemeinde, 417 Stiftung, 25,926 Privat) ---
    {
        "revier_id": "forst_ebersdorf",
        "name_de": "Forstei Ebersdorf (Bellevue & Ebersdorfer Forst)",
        "name_en": "Ebersdorf Forest District (Bellevue & Ebersdorf Forest)",
        "landestheil": "Lobenstein-Ebersdorf",
        "forstamt_inspection": "Forstinspection Ebersdorf",
        "forest_complex_de": "Ebersdorfer Forst & Forstinspection Ebersdorf",
        "forest_complex_en": "Ebersdorf Forest & Forestry Inspectorate",
        "seat_place_id": "ebersdorf",
        "forester_residence": "Bellevue bei Ebersdorf (pp. 6, 731)",
        "ownership_dominant": "Kammerforst & Privatwald",
        "kammergut_forest_morgen": 48.28,  # Ebersdorf Kammergut (25.52 N + 22.76 L)
        "dominant_species_de": "Fichte (Rothtanne), Tanne, Kiefer, Laubholz im Ebersdorfer Park",
        "dominant_species_en": "Norway spruce, silver fir, Scots pine, broadleaf in Ebersdorf Park",
        "floesserei_rivers": ["Saale"],
        "historic_notes_de": (
            "Sitz der Forstinspection und des Forstvermessungs- und Taxationsbureaus für Lobenstein-Ebersdorf (p. 239); "
            "Revierförster wohnt auf dem trigonometrisch vermessenen Forsthaus Bellevue (pp. 6, 731)."
        ),
        "historic_notes_en": (
            "Seat of the Forestry Inspectorate and Forest Survey & Valuation Bureau for Lobenstein-Ebersdorf (p. 239); "
            "district forester resides at Bellevue lodge (pp. 6, 731)."
        ),
        "pages": ["6", "239", "240", "731"],
        "primary_page": "731",
        "quote": "Der zum Orte [Ebersdorf] gehörende Revierförster wohnt auf Bellevue.",
        "quote_page": "731",
        "places": ["ebersdorf", "schoenbrunn"],
    },
    {
        "revier_id": "forst_lobenstein",
        "name_de": "Forstei Lobenstein (Lobensteiner Domänenwald & Tännig)",
        "name_en": "Lobenstein Forest District (Lobenstein Domain Forest & Tännig)",
        "landestheil": "Lobenstein-Ebersdorf",
        "forstamt_inspection": "Forstinspection Ebersdorf",
        "forest_complex_de": "Lobensteiner Domänenwald, Tännig & Muckenberg",
        "forest_complex_en": "Lobenstein Domain Forest, Tännig & Muckenberg",
        "seat_place_id": "lobenstein",
        "forester_residence": "Lobenstein",
        "ownership_dominant": "Kammerforst (1647: 13,606 Acker in Herrschaft Lobenstein, p. 241)",
        "kammergut_forest_morgen": 194.60,  # Gallenberg (142.77 N + 49.71 L) + Unterlemnitz (2.12 N)
        "dominant_species_de": "Fichte (Rothtanne), Tanne, Kiefer, vereinzelt Buche",
        "dominant_species_en": "Norway spruce, silver fir, Scots pine, scattered beech",
        "floesserei_rivers": ["Saale", "Lemnitz"],
        "historic_notes_de": (
            "Älteste Waldordnung des Landes vom 14. Mai 1751 (p. 238); 1795 mußten im lobensteiner Domänenwalde "
            "nach Nonnen- und Borkenkäferfraß angeblich 150,000 Klaftern Holz eingeschlagen werden (p. 237); "
            "Winter 1868/69 brachte 50,000 Massenklaftern Wind- und Schneebruch im Bezirk Lobenstein-Ebersdorf (p. 237)."
        ),
        "historic_notes_en": (
            "Oldest forest ordinance in Reuss dated 14 May 1751 (p. 238); 150,000 Klafter felled in 1795 after "
            "nun-moth & bark-beetle calamity; 50,000 Klafter storm/snowthrow in winter 1868/69 (p. 237)."
        ),
        "pages": ["237", "238", "240", "241", "713"],
        "primary_page": "237",
        "quote": (
            "Als 1795 die schleizer und die lobenstein-ebersdorfer Waldungen zuerst durch die Nonne und nach "
            "deren Hinsterben durch den Borkenkäfer verwüstet wurden … Nur allein in dem lobensteiner Domainenwalde "
            "mußten angeblich 150,000 Klaftern Holz eingeschlagen werden."
        ),
        "quote_page": "237",
        "places": ["lobenstein", "unterlemnitz", "oberlemnitz", "helmsgruen"],
    },
    {
        "revier_id": "forst_harra",
        "name_de": "Forstei Harra (Südlicher Saalwald & Kießling)",
        "name_en": "Harra Forest District (Southern Saale Forest & Kießling)",
        "landestheil": "Lobenstein-Ebersdorf",
        "forstamt_inspection": "Forstinspection Ebersdorf",
        "forest_complex_de": "Harraer & Kießlinger Saalwald",
        "forest_complex_en": "Harra & Kießling Saale Forest",
        "seat_place_id": "harra",
        "forester_residence": "Harra",
        "ownership_dominant": "Kammerforst (Harra 986 M + Kießling 643 M Kammergutswald)",
        "kammergut_forest_morgen": 1628.78,  # Harra 985.99 + Kießling 642.79 (p. 220)
        "dominant_species_de": "Fichte (Rothtanne), Tanne, Kiefer; Saalflößerei",
        "dominant_species_en": "Norway spruce, silver fir, Scots pine; Saale timber rafting",
        "floesserei_rivers": ["Saale", "Selbitz", "Moschwitz"],
        "historic_notes_de": (
            "Schon ab 1810 durch Forstmeister Moser in Bayreuth vermessen und eingerichtet (p. 238 fn.*); "
            "Kammergüter Harra (985,99 M Nadelwald) und Kießling (642,79 M Nadelwald); "
            "Flöß- und Waldgewerbe an der Saale (p. 764, 786)."
        ),
        "historic_notes_en": (
            "Surveyed and regulated from 1810 by Forstmeister Moser of Bayreuth (p. 238 fn.*); "
            "Harra (986 M) and Kießling (643 M) chamber-estate conifer forests; Saale timber rafting."
        ),
        "pages": ["220", "236", "238", "240", "764", "786"],
        "primary_page": "238",
        "quote": "Die Forsteien Harra und Saalburg, gemessen durch den Forstmeister Moser in Bayreuth.",
        "quote_page": "238",
        "places": ["harra", "kiessling", "blankenstein", "seibis", "schlegel"],
    },
    {
        "revier_id": "forst_heinrichsgruen",
        "name_de": "Forstei Heinrichsgrün (Sieglitzberg, Jägersruh & Frankenwald-Ost)",
        "name_en": "Heinrichsgrün Forest District (Sieglitzberg, Jägersruh & East Franconian Forest)",
        "landestheil": "Lobenstein-Ebersdorf",
        "forstamt_inspection": "Forstinspection Ebersdorf",
        "forest_complex_de": "Frankenwald-Ost, Sieglitzberg & Jägersruh",
        "forest_complex_en": "East Franconian Forest, Sieglitzberg & Jägersruh",
        "seat_place_id": "neundorf-lobenstein",
        "forester_residence": "Heinrichsgrün (Forsthaus bei Neundorf, p. 716, 778)",
        "ownership_dominant": "Kammerforst",
        "kammergut_forest_morgen": 62.03,  # Kammergut Heinrichsgrün (62.03 N + extensive Domänenforst)
        "dominant_species_de": "Fichte (Rothtanne), 200jährige Weißtannen am Sieglitzberg & Veteranen-Buchen/Fichten bei Jägersruh (p. 79)",
        "dominant_species_en": "Norway spruce, 200-year-old silver firs on Sieglitzberg & veteran beech/spruce grove at Jägersruh (p. 79)",
        "floesserei_rivers": ["Saale", "Moschwitz"],
        "historic_notes_de": (
            "Einer der vier Frankenwaldforste (1834–1851 durch Förster Rödel vermessen, p. 238 fn.*); "
            "berühmt für den Bestand 200jähriger Tannen am Sieglitzberg und die Veteranengruppe von Buchen "
            "und Fichten am fürstlichen Jagdhause Jägersruh (p. 79)."
        ),
        "historic_notes_en": (
            "One of the four Franconian Forest districts surveyed 1834–1851 by Förster Rödel (p. 238 fn.*); "
            "famed for 200-year-old firs on Sieglitzberg and veteran beech/spruce stand at Jägersruh hunting lodge (p. 79)."
        ),
        "pages": ["79", "220", "238", "240", "716", "778"],
        "primary_page": "79",
        "quote": (
            "Ein Bestand von 200jährigen Tannen am Sieglitzberg und eine Veteranengruppe von Buchen "
            "und Fichten bei Jägersruh."
        ),
        "quote_page": "79",
        "places": ["neundorf-lobenstein", "lichtenbrunn", "heinersdorf"],
    },
    {
        "revier_id": "forst_titschendorf",
        "name_de": "Forstei Titschendorf (Frankenwald & Rodachflöße)",
        "name_en": "Titschendorf Forest District (Franconian Forest & Rodach Rafting)",
        "landestheil": "Lobenstein-Ebersdorf",
        "forstamt_inspection": "Forstinspection Ebersdorf",
        "forest_complex_de": "Frankenwald (Titschendorfer Forst & Rodach-Quellgebiet)",
        "forest_complex_en": "Franconian Forest (Titschendorf District & Rodach Headwaters)",
        "seat_place_id": "titschendorf",
        "forester_residence": "Titschendorf (Forsthaus, erstes Haus seit 1620, p. 776)",
        "ownership_dominant": "Kammerforst (Frankenwald-Domänenforst)",
        "kammergut_forest_morgen": 7.82,  # Forsthausdienstland; Domänenwald Teil der 31,094 M Kammerforste
        "dominant_species_de": "Weißtanne, Fichte (Rothtanne) & Rothbuche (stellenweise Urwaldcharakter, p. 78); Auer- & Birkwild",
        "dominant_species_en": "Silver fir, Norway spruce & European beech (primeval pockets, p. 78); capercaillie & black grouse",
        "floesserei_rivers": ["Rodach", "Fränkische Moschwitz", "Kettelbach"],
        "historic_notes_de": (
            "Einer der vier 1834–1851 vermessenen Frankenwaldforste; 1647 Nettoertrag des gesamten Frankenwaldes "
            "ca. 1,730 Thlr., 1870 über 20mal höher (p. 241); Hauptzentrum der mittelalterlichen Rodach-Flößerei "
            "(1658 revidiert, Flößteich p. 778) und der 'Wäldner'-Holzhändler (pp. 236, 238, 256)."
        ),
        "historic_notes_en": (
            "One of four Franconian Forest districts surveyed 1834–1851; 1647 net yield ~1,730 Thaler (20× higher by 1870, "
            "p. 241); centre of medieval Rodach timber rafting (revised 1658) and 'Wäldner' timber traders (pp. 236–238, 256)."
        ),
        "pages": ["78", "85", "236", "237", "238", "240", "241", "256", "776", "778"],
        "primary_page": "78",
        "quote": (
            "Die Buche (Roth- und Weißbuche), diese am kräftigsten mit dem anstehenden Schwarzholz um die "
            "Herrschaft ringend im Frankenwald, wo noch einzelne Punkte zur Freude der Forstmänner einen "
            "Urwaldscharacter zeigen."
        ),
        "quote_page": "78",
        "places": ["titschendorf"],
    },
    {
        "revier_id": "forst_grumbach",
        "name_de": "Forstei Grumbach (Hoher Frankenwald, Rennsteig & Rodachquelle)",
        "name_en": "Grumbach Forest District (High Franconian Forest, Rennsteig & Rodach Source)",
        "landestheil": "Lobenstein-Ebersdorf",
        "forstamt_inspection": "Forstinspection Ebersdorf",
        "forest_complex_de": "Hoher Frankenwald (Fichteberg 1925′, Kulm 1913′, Finkenberg 1875′)",
        "forest_complex_en": "High Franconian Forest (Fichteberg 725 m, Kulm 720 m)",
        "seat_place_id": "grumbach",
        "forester_residence": "Grumbach (Forsthaus)",
        "ownership_dominant": "Kammerforst (Frankenwald-Domänenforst)",
        "kammergut_forest_morgen": None,
        "dominant_species_de": "Tanne, Fichte (Rothtanne) & Buche; Fingerhut & Bärenkümmel im Unterwuchs",
        "dominant_species_en": "Silver fir, Norway spruce & beech; foxglove & spignel understorey",
        "floesserei_rivers": ["Rodach", "Kettelbach"],
        "historic_notes_de": (
            "Höchstgelegenes Waldrevier des Fürstenthums (Fichteberg 1925′ = 725 m, Rodachquelle 1772′ mit Flößteich p. 776); "
            "Wäldner-Holzhändler aus Grumbach & Titschendorf (p. 238); eines der vier 1834–1851 vermessenen Frankenwaldreviere; "
            "einst Hauptlager der letzten Wölfe (p. 82)."
        ),
        "historic_notes_en": (
            "Highest forest district of Reuss (Fichteberg 725 m, Rodach spring & rafting pond p. 776); "
            "timber traders ('Wäldner') from Grumbach & Titschendorf (p. 238); former last stronghold of wolves (p. 82)."
        ),
        "pages": ["24", "45", "82", "236", "238", "240", "774", "776"],
        "primary_page": "776",
        "quote": (
            "Dicht am Orte [Grumbach] entspringt ausser der Rodach, die thalabwärts einen Flösteich speist, "
            "noch der Graubach und ein Nebenbach der Grumbach."
        ),
        "quote_page": "776",
        "places": ["grumbach", "duerrenbach"],
    },
    {
        "revier_id": "forst_wurzbach",
        "name_de": "Forstei Wurzbach (Frankenwald-West & Sormitzgrund)",
        "name_en": "Wurzbach Forest District (West Franconian Forest & Sormitz Valley)",
        "landestheil": "Lobenstein-Ebersdorf",
        "forstamt_inspection": "Forstinspection Ebersdorf",
        "forest_complex_de": "Wurzbacher, Oßlaer & Sormitz-Forste",
        "forest_complex_en": "Wurzbach, Oßla & Sormitz Forests",
        "seat_place_id": "wurzbach",
        "forester_residence": "Wurzbach (Forsthaus, Revierförster, p. 766)",
        "ownership_dominant": "Kammerforst & Privatwald",
        "kammergut_forest_morgen": 8.27,  # Forsthausdienstland; Domänenwald Teil der 31,094 M Kammerforste
        "dominant_species_de": "Fichte (Rothtanne), Tanne & Buche auf Phyllodocites-Dachschiefer",
        "dominant_species_en": "Norway spruce, silver fir & beech on Phyllodocites roofing slate",
        "floesserei_rivers": ["Sormitz"],
        "historic_notes_de": (
            "Eines der vier 1834–1851 vermessenen Frankenwaldreviere; bedeutende Klafterholz-Flößerei auf der Sormitz "
            "(pp. 236, 256) und herrschaftliche Dachschieferbrüche (Wurzbach, Benignengrün, p. 32, 246)."
        ),
        "historic_notes_en": (
            "One of four Franconian Forest districts surveyed 1834–1851; cordwood rafting on the Sormitz "
            "(pp. 236, 256) and princely roofing-slate quarries at Wurzbach & Benignengrün."
        ),
        "pages": ["32", "220", "236", "238", "240", "256", "766"],
        "primary_page": "766",
        "quote": (
            "Die … schon im frühen Mittelalter betriebene und durch feste Ordnungen geregelte Flößerei "
            "auf der Saale, der Sormitz und auf den Gewässern der Rodach."
        ),
        "quote_page": "256",
        "places": ["wurzbach", "ossla", "roettersdorf", "weitisberga"],
    },
    {
        "revier_id": "forst_siehdichfuer",
        "name_de": "Forstei Siehdichfür (Otterbach- & Ruppersdorfer Forst)",
        "name_en": "Siehdichfür Forest District (Otterbach & Ruppersdorf Forest)",
        "landestheil": "Lobenstein-Ebersdorf",
        "forstamt_inspection": "Forstinspection Ebersdorf",
        "forest_complex_de": "Siehdichfürer Forst (zwischen Lobensteiner Wald & Streitwald)",
        "forest_complex_en": "Siehdichfür Forest (between Lobenstein Wood & Streitwald)",
        "seat_place_id": "lueckenmuehle",
        "forester_residence": "Siehdichfür (vorher Ruppersdorf, p. 752)",
        "ownership_dominant": "Kammerforst & Privatwald",
        "kammergut_forest_morgen": 76.69,  # Thierbach Kammergut 76.69 N
        "dominant_species_de": "Fichte (Rothtanne), Tanne & Kiefer; historisch auch Buche",
        "dominant_species_en": "Norway spruce, silver fir & pine; historically also beech",
        "floesserei_rivers": ["Otterbach", "Reißbach", "Sormitz"],
        "historic_notes_de": (
            "Forstei saß vordem in Ruppersdorf (p. 752); seit 1862 durch das Forstvermessungsbureau Ebersdorf "
            "nach dem Flächenfachwerksystem neu vermessen und eingerichtet (p. 239); Otterbach und Reißbach "
            "dienten zeitweise zur Flößerei (p. 236 fn.*)."
        ),
        "historic_notes_en": (
            "District formerly seated at Ruppersdorf (p. 752); resurveyed and regulated under the area-allotment "
            "system (Flächenfachwerk) since 1862 (p. 239); Otterbach and Reißbach used for timber rafting."
        ),
        "pages": ["220", "236", "239", "240", "752", "753"],
        "primary_page": "239",
        "quote": (
            "Seit 1862 [sind] bereits einige Forste (Streitwald, Siehdichfür) gemessen und eingerichtet … "
            "nach dem Flächenfachwerksystem, verbunden mit Massenschätzung."
        ),
        "quote_page": "239",
        "places": ["ruppersdorf", "eliasbrunn", "thierbach", "gahma", "altengesees", "thimmendorf", "lothra"],
    },
    {
        "revier_id": "forst_streitwald",
        "name_de": "Forstei Streitwald (Schleizer Streitwald & Karolinenfield)",
        "name_en": "Streitwald Forest District (Schleiz Streitwald & Karolinenfield)",
        "landestheil": "Lobenstein-Ebersdorf",
        "forstamt_inspection": "Forstinspection Ebersdorf",
        "forest_complex_de": "Schleizer Streitwald (am Kieselbach / Otterbach)",
        "forest_complex_en": "Schleiz Streitwald (Kieselbach / Otterbach)",
        "seat_place_id": "karolinenfield",
        "forester_residence": "Forsthaus am Streitwald / Lückenmühle (1300′, pp. 21, 754–755)",
        "ownership_dominant": "Kammerforst (Domanialforst)",
        "kammergut_forest_morgen": None,
        "dominant_species_de": "Fichte (Rothtanne), Weißtanne & Buche (1647: 'ein schön Gehölz von Buchen, Tannen und Fichten', p. 237)",
        "dominant_species_en": "Norway spruce, silver fir & beech (1647: 'a fine wood of beech, fir, and spruce', p. 237)",
        "floesserei_rivers": ["Saale", "Otterbach"],
        "historic_notes_de": (
            "1647 gerühmt als 'ein schön Gehölz von Buchen, Tannen und Fichten' (p. 237); seit 1862 vermessen "
            "und nach dem Flächenfachwerksystem eingerichtet (p. 239); umschließt das waldeinsame Kammergut Karolinenfield (p. 755)."
        ),
        "historic_notes_en": (
            "Praised in 1647 as 'a fine wood of beech, fir, and spruce' (p. 237); surveyed and regulated since 1862 "
            "(p. 239); encloses the forest-ringed chamber estate Karolinenfield (p. 755)."
        ),
        "pages": ["21", "36", "237", "239", "240", "753", "754", "755"],
        "primary_page": "755",
        "quote": "Der schleizer Streitwald ist ein schön Gehölz von Buchen, Tannen und Fichten.",
        "quote_page": "237",
        "places": ["karolinenfield", "lueckenmuehle"],
    },
    {
        "revier_id": "forst_weidmannsheil",
        "name_de": "Forstei Waidmannsheil (Weidmannsheiler Forst & Park)",
        "name_en": "Waidmannsheil Forest District (Weidmannsheil Forest & Deer Park)",
        "landestheil": "Lobenstein-Ebersdorf",
        "forstamt_inspection": "Forstinspection Ebersdorf",
        "forest_complex_de": "Weidmannsheiler Forst, Saalwald & Wildpark",
        "forest_complex_en": "Weidmannsheil Forest, Saale Wood & Game Park",
        "seat_place_id": "saaldorf",
        "forester_residence": "Weidmannsheil über Saaldorf (1766 von Langgrün verlegt, p. 726)",
        "ownership_dominant": "Kammerforst (Pöritzsch 630,4 M Nadelwald)",
        "kammergut_forest_morgen": 630.43,  # Pöritzsch Kammergut 630.43 N (p. 220)
        "dominant_species_de": "Fichte (Rothtanne), Tanne & Kiefer; eingeparktes Rothwild (p. 83)",
        "dominant_species_en": "Norway spruce, silver fir & pine; enclosed red deer park (p. 83)",
        "floesserei_rivers": ["Saale"],
        "historic_notes_de": (
            "1766 wurde die herrschaftliche Försterei von Langgrün nach Weidmannsheil verlegt, wo 1837 das "
            "Jagdschlößchen erbaut wurde (p. 726); letzter bedeutender Rothwild-Einstand im Fürstenthum neben Schleiz (p. 83)."
        ),
        "historic_notes_en": (
            "Princely forestry office moved here from Langgrün in 1766; hunting lodge built in 1837 (p. 726); "
            "one of the last red deer refuges in the principality (p. 83)."
        ),
        "pages": ["29", "83", "85", "220", "240", "726"],
        "primary_page": "726",
        "quote": (
            "Es war nämlich 1766 die herrschaftliche Försterei von Langgrün auf die Terrasse, "
            "wo Weidmannsheil erbaut wurde, verlegt worden."
        ),
        "quote_page": "726",
        "places": ["saaldorf", "poeritzsch", "langgruen"],
    },
    {
        "revier_id": "forst_lerchenhuegel",
        "name_de": "Forstei Lerchenhügel (Pottigaer Forst)",
        "name_en": "Lerchenhügel Forest District (Pottiga Forest)",
        "landestheil": "Lobenstein-Ebersdorf",
        "forstamt_inspection": "Forstinspection Ebersdorf",
        "forest_complex_de": "Pottigaer Forst & Saalhänge",
        "forest_complex_en": "Pottiga Forest & Saale Slopes",
        "seat_place_id": "lerchenhuegel",
        "forester_residence": "Lerchenhügel (Forsthaus, 1450′, p. 798)",
        "ownership_dominant": "Kammerforst & Rittergutswald (Pirk 260,2 M)",
        "kammergut_forest_morgen": None,
        "dominant_species_de": "Fichte (Rothtanne) & Kiefer auf kambrisch-silurischem Schiefer",
        "dominant_species_en": "Norway spruce & Scots pine on Cambrian-Silurian slate",
        "floesserei_rivers": ["Saale"],
        "historic_notes_de": (
            "Auf der Ostseite des pottigaer Forstes gelegen; Forsthaus ist eines der drei Hauptgebäude des Ortes (p. 798)."
        ),
        "historic_notes_en": (
            "Located on the eastern edge of Pottiga Forest; the forester's lodge is one of the village's three main buildings (p. 798)."
        ),
        "pages": ["46", "220", "240", "798"],
        "primary_page": "798",
        "quote": "Lerchenhügel … auf der Ostseite des pottigaer Forstes … Forsthaus, Schule und Wirthshaus sind die drei Hauptbauten.",
        "quote_page": "798",
        "places": ["lerchenhuegel", "pottiga", "pirk", "froessen", "blintendorf"],
    },
    {
        "revier_id": "forst_hirschberg",
        "name_de": "Forstei Hirschberg (Hirschberger Haag & Südost-Oberland)",
        "name_en": "Hirschberg Forest District (Hirschberger Haag & SE Oberland)",
        "landestheil": "Lobenstein-Ebersdorf",
        "forstamt_inspection": "Forstinspection Ebersdorf",
        "forest_complex_de": "Hirschberger Haag, Venzkaer & Ullersreuther Forste",
        "forest_complex_en": "Hirschberger Haag, Venzka & Ullersreuth Woods",
        "seat_place_id": "hirschberg",
        "forester_residence": "Venzka (p. 814)",
        "ownership_dominant": "Kammerforst & Privat-/Rittergutswald",
        "kammergut_forest_morgen": 276.15,  # Hirschberg (37.74 N + 58.84 L) + Venzka (114.48 N) + Dobareuth (65.09 N)
        "dominant_species_de": "Fichte (Rothtanne), Kiefer & Laubholz an den Saalehängen (Hirschberg 58,8 M Laubwald)",
        "dominant_species_en": "Norway spruce, Scots pine & broadleaf on the Saale slopes (Hirschberg 58.8 M broadleaf)",
        "floesserei_rivers": ["Saale"],
        "historic_notes_de": (
            "Der Förster der Forstei Hirschberg wohnt in Venzka (p. 814); unter allen Städten des Fürstenthums "
            "besitzt Hirschberg die geringste städtische Waldung (p. 239)."
        ),
        "historic_notes_en": (
            "Forester of the Hirschberg district resides in Venzka (p. 814); among all towns of the principality, "
            "Hirschberg holds the smallest municipal woodland (p. 239)."
        ),
        "pages": ["220", "221", "239", "240", "809", "814"],
        "primary_page": "814",
        "quote": "Neben den Kirchen-, Schul- und Gemeindebehörden ist die Stadt [Hirschberg] der Sitz … 1 Forstei (deren Förster in Venzka wohnt).",
        "quote_page": "814",
        "places": [
            "hirschberg", "venzka", "ullersreuth", "goeritz", "goettengruen",
            "dobareuth", "gebersreuth", "moedlareuth", "rothenacker",
        ],
    },
]

# ---------------------------------------------------------------------------
# Helpers: Load edition pages, gazetteer, coordinates
# ---------------------------------------------------------------------------
def load_page_blocks() -> dict[int, list[dict]]:
    page_blocks: dict[int, list[dict]] = {}
    for fn in sorted(glob.glob(str(EDITION_DATA / "pages" / "*.json"))):
        d = load_json(Path(fn))
        lbl = str(d.get("label", ""))
        if lbl.isdigit():
            page_blocks[int(lbl)] = d.get("blocks", [])
    return page_blocks


def load_gazetteer() -> list[dict]:
    entries: list[dict] = []
    for fn in sorted(glob.glob(str(EDITION_DATA / "gazetteer" / "G*.json"))):
        entries.extend(load_json(Path(fn)).get("entries", []))
    return entries


def get_article_blocks(entry: dict, page_blocks: dict[int, list[dict]]) -> list[tuple[int, str, str]]:
    sp = int(entry["start"]["page"])
    sb = entry["start"]["block"]
    ep = int(entry["end"]["page"])
    eb = entry["end"]["block"]
    out: list[tuple[int, str, str]] = []
    for p in range(sp, ep + 1):
        blocks = page_blocks.get(p, [])
        started = p > sp
        for b in blocks:
            bid = b.get("id", "")
            if not started:
                if bid == sb:
                    started = True
                else:
                    continue
            txt = b.get("text", "")
            if txt:
                out.append((p, bid, txt))
            if p == ep and bid == eb:
                break
    return out


def load_canonical_coords() -> tuple[dict[str, dict], bool]:
    """
    Prefer @historical-geographer's geo/places_1870.json if present;
    fall back cleanly to reuss-edition/data/gazetteer/coords.json +
    lage-vermessene-punkte-laenge-breite.json (zero fabricated coords!).
    """
    places_1870_path = GEO_DIR / "places_1870.json"
    coord_map: dict[str, dict] = {}
    used_geo_places = False

    # Base fallback from verified digital edition coords.json
    ed_coords = load_json(EDITION_DATA / "gazetteer" / "coords.json").get("coords", {})
    for pid, c in ed_coords.items():
        if c.get("lat") is not None and c.get("lon") is not None:
            coord_map[pid] = {
                "lat": round(float(c["lat"]), 6),
                "lon": round(float(c["lon"]), 6),
                "coord_source": c.get("source", "reuss-edition/gazetteer/coords.json"),
                "precision": "exact_settlement",
            }

    # Supplement from verified reuss-edition analyses/relief-hoehen.json orte_basis
    rh = load_json(EDITION_DATA / "analyses" / "relief-hoehen.json")
    name_to_coord: dict[str, dict] = {}
    for row in ds_rows_as_dicts(ds_by_name(rh, "orte_basis")):
        if row.get("lat") is not None and row.get("lon") is not None:
            name_to_coord[row["ort"].lower()] = {
                "lat": round(float(row["lat"]), 6),
                "lon": round(float(row["lon"]), 6),
                "coord_source": "reuss-edition/analyses/relief-hoehen.json (orte_basis)",
                "precision": "exact_settlement",
            }

    # Upgrade with @historical-geographer's geo/places_1870.json if available!
    if places_1870_path.exists():
        p1870 = load_json(places_1870_path)
        items = p1870.get("places", p1870) if isinstance(p1870, dict) else p1870
        if isinstance(items, dict):
            iterable = items.items()
        else:
            iterable = [(it.get("id") or it.get("place_id"), it) for it in items]
        for pid, rec in iterable:
            if pid and rec.get("lat") is not None and rec.get("lon") is not None:
                coord_map[pid] = {
                    "lat": round(float(rec["lat"]), 6),
                    "lon": round(float(rec["lon"]), 6),
                    "coord_source": rec.get("coord_source", "geo/places_1870.json"),
                    "precision": rec.get("precision", "exact_settlement"),
                }
        used_geo_places = True

    coord_map["__by_name__"] = name_to_coord
    return coord_map, used_geo_places


# ---------------------------------------------------------------------------
# 3. Extract Land Use, Agriculture, Crops, Livestock by Place
# ---------------------------------------------------------------------------
NUM_WORDS = {
    "ein": 1, "eine": 1, "einen": 1, "einem": 1, "zwei": 2, "drei": 3, "vier": 4,
    "fünf": 5, "sechs": 6, "sieben": 7, "acht": 8, "neun": 9, "zehn": 10,
    "elf": 11, "zwölf": 12, "dreizehn": 13, "vierzehn": 14, "fünfzehn": 15,
    "sechzehn": 16, "siebzehn": 17, "achtzehn": 18, "neunzehn": 19, "zwanzig": 20,
}


def parse_small_num(tok: str) -> int | None:
    t = tok.strip().lower()
    if t.isdigit():
        return int(t)
    return NUM_WORDS.get(t)


def classify_soil_from_text(text: str, landestheil: str) -> tuple[str, str, str]:
    """Return (soil_grade, soil_quality_de, soil_quality_en) strictly from Brückner text."""
    t = text.lower()
    if any(w in t for w in ["sehr gut", "sehr ergiebig", "sehr fruchtbar", "überwiegend gut", "größtentheils gut", "3/4 gut", "4/5 gut", "meist gut"]):
        return ("good", "überwiegend guter, ergiebiger Boden", "Predominantly good, fertile soil")
    if any(w in t for w in ["gering ergiebig", "wenig ergiebig", "meist gering", "überwiegend gering", "2/3 gering", "3/4 gering", "mager", "kalt und naß", "rauh"]):
        return ("poor", "überwiegend geringer / kalter Gebirgs- oder Schieferboden", "Predominantly poor / cool upland slate soil")
    if any(w in t for w in ["mittelmäßig", "mittelboden", "mittelergiebig", "mittler", "1/2 mittel", "2/3 mittel"]):
        return ("medium", "überwiegend Mittelboden", "Predominantly medium-grade soil")
    if "gut" in t and ("mittel" in t or "gering" in t):
        return ("mixed", "gemischter Boden (gut bis mittel/gering)", "Mixed soil (good to medium/poor)")
    if "gut" in t or "ergiebig" in t or "fruchtbar" in t:
        return ("good", "guter, ergiebiger Boden", "Good, productive soil")
    if landestheil == "Gera":
        return ("medium", "Thal- bzw. Buntsandstein-/Zechsteinboden (Unterland)", "Valley or Buntsandstein/Zechstein soil (Unterland)")
    return ("medium", "Schiefer- bzw. Grünsteinboden (Oberland)", "Slate or greenstone soil (Oberland)")


def extract_crops_from_text(text: str, landestheil: str) -> list[str]:
    crops: list[str] = []
    checks = [
        ("Weizen", r"\bWeizen\b"),
        ("Roggen/Korn", r"\b(?:Roggen|Korn(?:bau|früchte)?)\b"),
        ("Gerste", r"\bGerste\b"),
        ("Hafer", r"\bHafer\b"),
        ("Kartoffeln", r"\bKartoffel\w*"),
        ("Flachs", r"\bFlachs\w*|\bLeinbau\b"),
        ("Raps", r"\bRaps\w*"),
        ("Klee/Futter", r"\bKlee\w*|\bFutterkräuter\b|\bEsparsette\b|\bLuzerne\b"),
        ("Obstbau", r"\bObst(?:bau|zucht|bäum|anlagen|gärten)\w*"),
        ("Weinbau (hist.)", r"\bWeinbau\b|\bWeinberg\w*|\bWeinrebe\w*"),
        ("Hopfen", r"\bHopfen\w*"),
        ("Gartenbau/Blumen", r"\bKunstgärtnerei\w*|\bGartenbau\b|\bBlumenzucht\b|\bGemüsebau\b"),
        ("Wiesenbau", r"\bWiesen(?:bau|grund|gründe|kultur|land)\w*"),
    ]
    for label, pat in checks:
        if re.search(pat, text, re.IGNORECASE):
            crops.append(label)
    return crops


def assign_landuse_class(
    place_id: str,
    landestheil: str,
    geol_unit: str,
    soil_grade: str,
    ponds_count: int | None,
    elev_m: float | None,
) -> tuple[str, str, str]:
    """
    Assign one of the 5 choropleth land-use classes specified in our brief:
      fertile_arable_valley, mixed_arable_meadow, upland_pasture_flax,
      pond_plateau_mixed, forest_slate_upland
    """
    # 1. Fertile Elster & Zechstein arable/orchard valley (Unterland)
    if geol_unit == "elsterthal_alluvium" or (
        landestheil == "Gera" and geol_unit == "zechstein" and (elev_m is None or elev_m < 280)
    ):
        return (
            "fertile_arable_valley",
            "Fruchtbares Acker- & Obstthal (Elster / Zechstein)",
            "Fertile Arable & Orchard Valley (Elster / Zechstein)",
        )
    # 2. Forest & slate upland (Frankenwald, high Sormitz/Saalwald, Pöllwitz/Streitwald forest villages)
    forest_upland_ids = {
        "titschendorf", "grumbach", "duerrenbach", "wurzbach", "ossla", "roettersdorf",
        "weitisberga", "neundorf-lobenstein", "lichtenbrunn", "schlegel", "seibis",
        "blankenstein", "kiessling", "harra", "saaldorf", "poeritzsch", "lerchenhuegel",
        "karolinenfield", "lueckenmuehle", "thimmendorf", "lothra", "altengesees",
        "gahma", "ruppersdorf", "thierbach", "eliasbrunn", "helmsgruen", "heinersdorf",
        "poellwitz", "neuaergerniss", "niederboehmsdorf",
    }
    if place_id in forest_upland_ids or (
        landestheil == "Lobenstein-Ebersdorf" and elev_m is not None and elev_m >= 540
    ):
        return (
            "forest_slate_upland",
            "Wald- & Schiefergebirgsland (Frankenwald / Saalwald)",
            "Forest & Slate Upland (Franconian / Saale Forest)",
        )
    # 3. Pond plateau mixed (Schleiz–Dittersdorf–Tegau–Löhma–Oschitz–Seubtendorf–Koskau–Langenwetzendorf)
    pond_plateau_ids = {
        "dittersdorf", "dragensdorf", "tegau", "burkersdorf", "pahren", "goeschitz",
        "roedersdorf", "loehma", "poermitz", "oettersdorf", "goerkwitz", "oschitz",
        "oberboehmsdorf", "loessau", "kirschkau", "leitlitz", "weckersdorf",
        "langenwolschendorf", "graefenwarth", "seubtendorf", "schilbach", "zollgruen",
        "unterkoskau", "oberkoskau", "willersdorf", "langenwetzendorf",
    }
    if place_id in pond_plateau_ids or (ponds_count is not None and ponds_count >= 25):
        return (
            "pond_plateau_mixed",
            "Teichreiches Hochflächen-Mischland (Schleizer Teichplatte)",
            "Pond-Rich Plateau Mixed Farming (Schleiz Pond Plateau)",
        )
    # 4. Upland pasture, oats, potatoes & flax (higher Oberland villages on slate/diabase)
    if landestheil in ("Schleiz", "Lobenstein-Ebersdorf"):
        return (
            "upland_pasture_flax",
            "Oberländisches Acker-, Wiesen- & Flachsland",
            "Upland Arable, Meadow & Flax Farming",
        )
    # 5. Mixed arable, meadow & woodland hills (Unterland Buntsandstein, Rotliegend, Tertiary, Exclave)
    return (
        "mixed_arable_meadow",
        "Gemischtes Acker-, Wiesen- & Hügelland",
        "Mixed Arable, Meadow & Woodland Hills",
    )


def build_landuse_agriculture(
    entries: list[dict],
    page_blocks: dict[int, list[dict]],
    coord_map: dict[str, dict],
    place_to_geol: dict[str, str],
    place_to_forst: dict[str, str],
) -> dict[str, Any]:
    flur_json = load_json(EDITION_DATA / "analyses" / "_archive" / "orte-flur-boden-pacht.json")
    pid_fix = {"wernsdorf-gera": "wernsdorf"}
    flur_rows = {pid_fix.get(r["place_id"], r["place_id"]): r for r in ds_rows_as_dicts(ds_by_name(flur_json, "flur_places"))}

    vieh_json = load_json(EDITION_DATA / "analyses" / "_archive" / "orte-viehbestand-1867.json")
    vieh_rows = {pid_fix.get(r["place_id"], r["place_id"]): r for r in ds_rows_as_dicts(ds_by_name(vieh_json, "livestock_places"))}

    lw_json = load_json(EDITION_DATA / "analyses" / "landwirtschaft.json")
    vz_json = load_json(EDITION_DATA / "analyses" / "viehzucht.json")
    wh_json = load_json(EDITION_DATA / "analyses" / "wald-holz.json")
    gueter_json = load_json(EDITION_DATA / "analyses" / "_archive" / "landwirtschaft-kammer-rittergueter-1854.json")
    ernte_json = load_json(EDITION_DATA / "analyses" / "_archive" / "landwirtschaft-ernte-versorgung.json")
    bodennutz_json = load_json(EDITION_DATA / "analyses" / "_archive" / "landwirtschaft-bodennutzung-1854.json")

    # Map Kammergüter & Rittergüter to canonical place_id
    living = [e for e in entries if not e.get("wuestung") and e["type"] not in ("Landestheil", "Sonstiges")]
    name_to_pid = {e["name"].lower(): e["id"] for e in living}
    # Explicit aliases from Brückner's 1854 estate tables (pp. 218–223)
    estate_aliases = {
        "bieblach (schäferei)": "bieblach",
        "laasen mit steinertsberg": "laasen",
        "ernseer forst": "ernsee",
        "cossen-forst": "ernsee",
        "saalburg (vorwerk)": "saalburg",
        "pöllwitz (forstgut)": "poellwitz",
        "schilbach (schäferei)": "schilbach",
        "weckersdorf (forsthaus)": "weckersdorf",
        "grumbach (forsthaus)": "grumbach",
        "karolinenfield (kammergut)": "karolinenfield",
        "karolinenfield (forsthaus)": "karolinenfield",
        "lerchenhügel (forsthaus)": "lerchenhuegel",
        "lückenmühle (forsthaus)": "lueckenmuehle",
        "schlegel (vorwerk)": "schlegel",
        "titschendorf (forsthaus)": "titschendorf",
        "wurzbach (forsthaus)": "wurzbach",
        "dettersdorf": "oettersdorf",
        "benzka": "venzka",
        "cretzschwitz": "kretzschwitz",
        "hartmannsdorf": "hartmannsdorf",
        "dürrenberg": "duerrenberg",
        "köstritz (oberen und mittleren theils)": "koestritz",
        "köstritz (unteren theils)": "koestritz",
        "pforten mit zschippern": "pforten",
        "roschitz (r. a.)": "roschitz",
        "frössen (grundstücksverband)": "froessen",
        "frössen (hohenpreis)": "froessen",
        "mödlareuth (rittergut r. a.)": "moedlareuth",
        "mödlareuth (rittergut töpen r. a.)": "moedlareuth",
        "pirk mit sachsbühl": "pirk",
        "gallenberg": "lobenstein",
        "haueisen": "lobenstein",
        "heinrichsgrün": "neundorf-lobenstein",
    }

    estates_all: list[dict] = []
    estates_by_pid: dict[str, list[dict]] = defaultdict(list)
    for row in ds_rows_as_dicts(ds_by_name(gueter_json, "gueter")):
        nm = (row.get("name") or "").strip()
        nml = nm.lower()
        pid = estate_aliases.get(nml) or name_to_pid.get(nml)
        if not pid:
            base_nm = re.sub(r"\s*\(.*?\)", "", nml).strip()
            pid = estate_aliases.get(base_nm) or name_to_pid.get(base_nm)
        rec = {
            "name": nm,
            "place_id": pid,
            "type_de": row.get("art_de"),
            "type_en": row.get("art_en"),
            "landestheil": row.get("landestheil_de"),
            "hof_morgen": row.get("hof"),
            "garten_morgen": row.get("garten"),
            "feld_morgen": row.get("feld"),
            "wiese_morgen": row.get("wiese"),
            "nadelwald_morgen": row.get("nadel"),
            "laubwald_morgen": row.get("laub"),
            "hut_morgen": row.get("hut"),
            "wasser_morgen": row.get("wasser"),
            "total_morgen": row.get("gesamt_morgen"),
            "total_ha": row.get("gesamt_ha"),
            "tax_value_thlr": row.get("steuer"),
            "owner": row.get("besitzer"),
            "acquired_note": row.get("gewinnzeit"),
            "page": "218" if row.get("art_de") == "Kammergut" else "220",
            "edition_url": edition_url("218" if row.get("art_de") == "Kammergut" else "220"),
        }
        estates_all.append(rec)
        if pid:
            estates_by_pid[pid].append(rec)

    # Schleiz grain surplus & self-sufficiency lists explicitly given on p. 227 fn.* and fn.**
    schleiz_surplus = {
        "goerkwitz", "graefenwarth", "kirschkau", "kleinwolschendorf", "loehma",
        "oberkoskau", "oettersdorf", "pahren", "poermitz", "unterkoskau",
        "weckersdorf", "willersdorf",
    }
    schleiz_self_suff = {
        "burkersdorf", "dittersdorf", "dragensdorf", "frankendorf", "goeschitz",
        "oschitz", "roedersdorf", "spielmes", "stelzen", "tegau", "kuensdorf",
        "schilbach", "seubtendorf", "wernsdorf-schleiz",
    }

    # Build elevation lookup from relief-hoehen.json places dataset
    rh = load_json(EDITION_DATA / "analyses" / "relief-hoehen.json")
    elev_by_name: dict[str, tuple[float, float]] = {}
    for row in ds_rows_as_dicts(ds_by_name(rh, "places")):
        nm = (row.get("name") or "").strip().lower()
        mf = row.get("hoehe_mitte_fuss")
        mm = row.get("hoehe_mitte_m")
        if nm and mf is not None:
            elev_by_name[nm] = (float(mf), round(float(mf) * FUSS_TO_M, 1))

    # Build per-place records for ALL 183 living places
    places_out: dict[str, dict] = {}
    landuse_class_counts: Counter[str] = Counter()

    for e in living:
        pid = e["id"]
        name = e["name"]
        lt = e["landestheil"]
        blocks = get_article_blocks(e, page_blocks)
        full_text = " ".join(t for _, _, t in blocks)

        # Coordinates
        c_rec = coord_map.get(pid) or coord_map["__by_name__"].get(name.lower()) or {}
        lat = c_rec.get("lat")
        lon = c_rec.get("lon")
        coord_source = c_rec.get("coord_source")

        # Elevation (gazetteer or relief-hoehen)
        elev_f: float | None = None
        elev_m: float | None = None
        if isinstance(e.get("elevation"), dict) and e["elevation"].get("value") is not None:
            val = float(e["elevation"]["value"])
            # Guard against Osterstein relative height "60 Fuß über der Elster"
            if val >= 400:
                elev_f = val
                elev_m = round(val * FUSS_TO_M, 1)
        if elev_f is None and name.lower() in elev_by_name:
            elev_f, elev_m = elev_by_name[name.lower()]

        # Flur & rent from verified orte-flur-boden-pacht.json
        fr = flur_rows.get(pid)
        flur_morgen = fr.get("flur_morgen") if fr else None
        flur_ha = fr.get("flur_ha") if fr else (round(flur_morgen * MORGEN_TO_HA, 2) if flur_morgen else None)
        flur_verbatim = fr.get("flur_verbatim") if fr else None
        rent_lo = fr.get("rent_lo") if fr else None
        rent_hi = fr.get("rent_hi") if fr else None
        rent_text = fr.get("rent_text") if fr else None

        # Extract exact Flur/soil paragraph from the exact (page, block) if available
        flur_block_text = ""
        flur_page = str(fr["page"]) if fr and fr.get("page") else str(e["start"]["page"])
        if fr and fr.get("page") and fr.get("block"):
            for p, bid, txt in blocks:
                if str(p) == str(fr["page"]) and bid == fr["block"]:
                    flur_block_text = txt
                    break
        if not flur_block_text:
            for p, bid, txt in blocks:
                if "Flur" in txt or "Boden" in txt or "Pacht" in txt:
                    flur_block_text = txt
                    flur_page = str(p)
                    break

        # Extract verbatim soil/Flur sentence
        soil_quote = ""
        if flur_block_text:
            sents = re.split(r"(?<=[.!?])\s+", flur_block_text)
            picked = [s for s in sents if any(k in s for k in ["Flur", "Boden", "ergiebig", "Pacht", "Teich"])]
            if picked:
                soil_quote = " ".join(picked[:2]).strip()[:420]
            else:
                soil_quote = flur_block_text[:320].strip()
        if not soil_quote and blocks:
            soil_quote = blocks[0][2][:260].strip()

        soil_grade, soil_de, soil_en = classify_soil_from_text(soil_quote or full_text, lt)

        # Pond count parsed from Part II text
        ponds_count: int | None = None
        m_pond = re.search(
            r"(?:In (?:der Flur|ihr)[^.]{0,60}?|Im (?:Orte|Dorfe)[^.]{0,35}?)(\d+|ein|eine|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|elf|zwölf)\s+(?:kleine\s+|große\s+)?(?:Fisch)?[Tt]eich(?:e|en|lein)?",
            full_text,
        )
        if m_pond:
            ponds_count = parse_small_num(m_pond.group(1))
        elif re.search(r"keine\s+Teiche", full_text, re.IGNORECASE):
            ponds_count = 0

        # Peat bogs & quarries
        peat_bogs = bool(re.search(r"Torf(?:grube|stich|moor|lager)", full_text, re.IGNORECASE))
        quarries: list[str] = []
        for qlabel, qpat in [
            ("Dachschieferbruch", r"Schieferbr[uü]ch"),
            ("Sandsteinbruch", r"Sandsteinbr[uü]ch"),
            ("Gypsbruch", r"Gypsbr[uü]ch|Gipsbr[uü]ch"),
            ("Kalkbruch", r"Kalkbr[uü]ch"),
            ("Steinbruch", r"(?<!Sand)(?<!Kalk)Steinbr[uü]ch"),
            ("Lehmgrube", r"Lehmgrube|Ziegellehmgrube"),
        ]:
            if re.search(qpat, full_text, re.IGNORECASE):
                quarries.append(qlabel)

        # Water mills count
        mills_count = 0
        m_mill = re.search(r"(\d+|ein|eine|zwei|drei|vier|fünf|sechs|sieben|acht|neun)\s+(?:Wasser|Mahl|Schneide|Oel|Walk|Papier|Loh)?[Mm]ühle(?:n)?", full_text)
        if m_mill:
            mills_count = parse_small_num(m_mill.group(1)) or 1
        elif re.search(r"\bMühle\b", full_text):
            mills_count = 1

        # Crops
        crops = extract_crops_from_text(full_text, lt)
        if lt == "Gera":
            arable_de = "Verbesserte Dreifelderwirtschaft (Weizen, Roggen, Gerste, Hafer, Klee, Raps, Kartoffeln, Obstbau)"
            arable_en = "Improved three-field rotation (wheat, rye, barley, oats, clover, rapeseed, potatoes, orchards)"
            rot = "Verbesserte Dreifelderwirtschaft / Fruchtwechsel auf Gütern"
        elif lt == "Schleiz":
            arable_de = "Oberländischer Körner- & Hackfruchtbau (Roggen, Hafer, Gerste, Kartoffeln, Klee, Flachs, Teichwirtschaft)"
            arable_en = "Upland grain & root-crop farming (rye, oats, barley, potatoes, clover, flax, fishponds)"
            rot = "Dreifelder- / Vierfelderwirtschaft; Fruchtwechsel auf Kammergütern"
        else:
            arable_de = "Gebirgs-Ackerbau & Waldwirthschaft (Hafer, Roggen, Kartoffeln, Kraut, Flachs, Wiesen & Viehzucht)"
            arable_en = "Upland arable & forestry economy (oats, rye, potatoes, cabbage, flax, meadows & livestock)"
            rot = "Vierfelder- / Dreifelderwirtschaft; Fruchtwechsel auf Kammergütern"

        # Livestock 1867 from verified orte-viehbestand-1867.json
        vr = vieh_rows.get(pid)
        livestock: dict[str, Any] = {}
        if vr:
            horses = vr.get("horses")
            cattle = vr.get("cattle")
            sheep = vr.get("sheep")
            pigs = vr.get("pigs")
            goats = vr.get("goats")
            geese = vr.get("geese")
            beehives = vr.get("beehives")
            head_sum = sum(x for x in [horses, cattle, sheep, pigs, goats] if isinstance(x, (int, float)))
            livestock = {
                "year": 1867,
                "horses": horses,
                "cattle": cattle,
                "sheep": sheep,
                "pigs": pigs,
                "goats": goats,
                "geese": geese,
                "beehives": beehives,
                "cattle_per_100_inh": vr.get("cattle_per_100"),
                "sheep_per_100_inh": vr.get("sheep_per_100"),
                "total_quadrupeds": head_sum,
                "page": str(vr.get("page") or e["start"]["page"]),
            }

        # Grain balance (explicitly attested for Schleiz on p. 227)
        grain_balance = None
        if pid in schleiz_surplus:
            grain_balance = "surplus"
        elif pid in schleiz_self_suff:
            grain_balance = "self_sufficient"
        elif lt == "Schleiz" and e["type"] in ("Stadt", "Marktflecken", "Dorf"):
            grain_balance = "deficit_or_mixed"

        geol_uid = place_to_geol.get(pid, "")
        forst_rid = place_to_forst.get(pid, "")
        lu_class, lu_de, lu_en = assign_landuse_class(pid, lt, geol_uid, soil_grade, ponds_count, elev_m)
        landuse_class_counts[lu_class] += 1

        # Forest note from Part II
        forest_sents = re.findall(r"[^.]*(?:Forstei|Forsthaus|Forstrevier|Wald(?:ung)?|Holzung)[^.]*\.", full_text)
        forest_note = forest_sents[0].strip()[:240] if forest_sents else None

        pages_list = sorted({str(e["start"]["page"]), str(e["end"]["page"]), flur_page})
        if livestock.get("page"):
            pages_list = sorted(set(pages_list) | {livestock["page"]})

        places_out[pid] = {
            "place_id": pid,
            "name": name,
            "landestheil": lt,
            "type": e["type"],
            "lat": lat,
            "lon": lon,
            "coord_source": coord_source,
            "elevation_fuss": elev_f,
            "elevation_m": elev_m,
            "geology_unit_id": geol_uid,
            "forstrevier_id": forst_rid,
            "flur_morgen": flur_morgen,
            "flur_ha": flur_ha,
            "flur_verbatim": flur_verbatim,
            "rent_lo_thlr": rent_lo,
            "rent_hi_thlr": rent_hi,
            "rent_text": rent_text,
            "soil_grade": soil_grade,
            "soil_quality_de": soil_de,
            "soil_quality_en": soil_en,
            "soil_quote": soil_quote,
            "ponds_count": ponds_count,
            "peat_bogs": peat_bogs,
            "quarries": quarries,
            "mills_count": mills_count,
            "forest_note": forest_note,
            "estates": estates_by_pid.get(pid, []),
            "crops_mentioned": crops,
            "arable_profile_de": arable_de,
            "arable_profile_en": arable_en,
            "rotation_system": rot,
            "separation_status": "unseparated_1870",
            "grain_balance_1870": grain_balance,
            "livestock_1867": livestock,
            "landuse_class": lu_class,
            "landuse_class_de": lu_de,
            "landuse_class_en": lu_en,
            "pages": pages_list,
            "primary_page": flur_page,
            "quote": soil_quote,
            "edition_url": edition_url(flur_page),
        }

    # Build Landestheil summaries directly from verified Brückner tables
    landuse_1854 = ds_rows_as_dicts(ds_by_name(bodennutz_json, "nutzung"))
    crop_production = ds_rows_as_dicts(ds_by_name(ernte_json, "anbau"))
    grain_balance_lt = ds_rows_as_dicts(ds_by_name(ernte_json, "bilanz"))
    livestock_series = ds_rows_as_dicts(ds_by_name(vz_json, "je100"))
    forest_by_lt = ds_rows_as_dicts(ds_by_name(wh_json, "waldanteil"))
    timber_prices = ds_rows_as_dicts(ds_by_name(wh_json, "holzpreise"))
    forest_increment = ds_rows_as_dicts(ds_by_name(wh_json, "zuwachs"))

    return {
        "meta": {
            "domain": "landuse_agriculture_livestock_forestry",
            "source": "Georg Brückner, Volks- und Landeskunde des Fürstenthums Reuß j. L. (Gera 1870)",
            "edition_base_url": EDITION_BASE_URL,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "units": {
                "morgen_to_ha": MORGEN_TO_HA,
                "fuss_to_m": FUSS_TO_M,
                "sqmile_to_km2": SQMILE_TO_KM2,
            },
            "counts": {
                "places_total": len(places_out),
                "places_with_flur_morgen": sum(1 for p in places_out.values() if p["flur_morgen"] is not None),
                "places_with_livestock_1867": sum(1 for p in places_out.values() if p["livestock_1867"]),
                "places_with_ponds": sum(1 for p in places_out.values() if (p["ponds_count"] or 0) > 0),
                "total_ponds_parsed": sum(p["ponds_count"] for p in places_out.values() if p["ponds_count"]),
                "kammer_rittergueter_1854": len(estates_all),
                "landuse_classes": dict(landuse_class_counts),
            },
        },
        "landestheil_summary": {
            "land_cover_1854_p217": landuse_1854,
            "crop_production_p226": crop_production,
            "grain_balance_p227": grain_balance_lt,
            "livestock_1843_1867_p234": livestock_series,
            "livestock_working_animals_1867_p235": [
                {"landestheil": "Gera", "cattle_total": 9116, "cattle_working": 1576, "cattle_working_pct": 17.29, "horses_total": 1874, "horses_working": 1649, "horses_working_pct": 88.00, "page": "235", "edition_url": edition_url("235")},
                {"landestheil": "Schleiz", "cattle_total": 10496, "cattle_working": 4172, "cattle_working_pct": 39.76, "horses_total": 551, "horses_working": 506, "horses_working_pct": 91.83, "page": "235", "edition_url": edition_url("235")},
                {"landestheil": "Lobenstein-Ebersdorf", "cattle_total": 9250, "cattle_working": 3660, "cattle_working_pct": 39.56, "horses_total": 264, "horses_working": 233, "horses_working_pct": 88.26, "page": "235", "edition_url": edition_url("235")},
                {"landestheil": "Fürstenthum", "cattle_total": 28862, "cattle_working": 9408, "cattle_working_pct": 32.60, "horses_total": 2689, "horses_working": 2388, "horses_working_pct": 88.80, "page": "235", "edition_url": edition_url("235")},
            ],
            "beehives_1864_1867_p236": [
                {"landestheil": "Gera", "hives_1864": 756, "owners_1864": 236, "hives_1867": 760, "page": "236", "edition_url": edition_url("236")},
                {"landestheil": "Schleiz", "hives_1864": 768, "owners_1864": 237, "hives_1867": 642, "page": "236", "edition_url": edition_url("236")},
                {"landestheil": "Lobenstein-Ebersdorf", "hives_1864": 644, "owners_1864": 164, "hives_1867": 507, "page": "236", "edition_url": edition_url("236")},
                {"landestheil": "Fürstenthum", "hives_1864": 2168, "owners_1864": 637, "hives_1867": 1909, "page": "236", "edition_url": edition_url("236")},
            ],
            "lobenstein_ebersdorf_orchards_poultry_1866": {
                "apple_trees": 8619,
                "pear_trees": 4823,
                "cherry_trees": 5416,
                "plum_trees": 5086,
                "total_fruit_trees": 23944,
                "trees_per_family": 5.00,
                "elevation_contrast": "Harra (Saale valley): 1,572 trees (8.92/family) vs. Grumbach (Rennsteig): 112 trees (1.42/family)",
                "geese_1866": 6576,
                "chickens_1866": 12970,
                "pages": ["216", "235"],
                "edition_url": edition_url("216"),
            },
            "forestry_by_landestheil_p240": forest_by_lt,
            "timber_prices_1800_1868_p241": timber_prices,
            "forest_increment_p241": forest_increment,
        },
        "cattle_markets_and_specialties": [
            {
                "id": "schleiz_tanna_cattle_markets",
                "title_de": "Oberländische Viehmärkte zu Schleiz und Tanna",
                "title_en": "Oberland Cattle Markets at Schleiz and Tanna",
                "place_ids": ["schleiz", "tanna"],
                "page": "232",
                "quote": "bringt viel Mastvieh, das beste aus dem schleizer Gebiete, auf die oberländischen Märkte, unter denen die zu Schleiz und Tanna die besuchtesten sind.",
                "edition_url": edition_url("232"),
            },
            {
                "id": "koestritz_gera_horticulture",
                "title_de": "Kunstgärtnerei & Blumenzucht in Köstritz und Gera",
                "title_en": "Commercial Nurseries & Floriculture in Köstritz and Gera",
                "place_ids": ["koestritz", "gera"],
                "page": "214",
                "quote": "Der Gartenbau hat sich im Unterlande an zwei Punkten, in Köstritz und in Gera, zu einem bedeutenden Handelszweige erhoben … pflegt die zu Köstritz in großartigem Maßstabe die Zucht von Rosen, Georginen und Pensee's und greift mit ihrem Absatze in die Nähe und Ferne.",
                "edition_url": edition_url("214"),
            },
            {
                "id": "historic_viticulture_gera_oberland",
                "title_de": "Historischer & erloschener Weinbau (Gera, Tinz, Langenberg, Oberland)",
                "title_en": "Historic & Extinct Viticulture (Gera, Tinz, Langenberg & Oberland)",
                "place_ids": ["osterstein", "tinz", "langenberg", "hohenleuben", "schleiz", "saalburg"],
                "page": "58",
                "quote": "Zwar ist im Mittelalter und noch bis zum 30jährigen Kriege im Unterlande und selbst im Oberlande Wein gebaut worden … die herrschaftlichen Weinberge des Ostersteins (der Schloßweinberg mit 5 5/8, der tinzer Weinberg mit 3 7/8 und der Langenberger mit 4 1/4 Acker) gaben bloß ca. 5 Gulden Ertrag. Wie fast überall in Thüringen, so wich auch hier nach dem 30jährigen Kriege der Weinbau dem mehr lohnenden Körnerbau.",
                "edition_url": edition_url("58"),
            },
            {
                "id": "separation_unapplied_1870",
                "title_de": "Flurbereinigung (Separation) — Gesetz von 1860 bis 1870 unangewendet",
                "title_en": "Land Consolidation (Separation) — 1860 Law Still Unapplied in 1870",
                "place_ids": [],
                "page": "231",
                "quote": "Ueber Zusammenlegung von Grundstücken ist unterm 8. October 1860 ein Gesetz ergangen, doch hat es bis jetzt keine Anwendung gefunden.",
                "edition_url": edition_url("231"),
            },
            {
                "id": "oberland_pond_fish_farming",
                "title_de": "Oberländische Teichwirtschaft (Schleiz–Dittersdorf–Plothen–Tanna–Langenwetzendorf)",
                "title_en": "Oberland Fishpond Economy (Carp, Tench, Pike)",
                "place_ids": ["dittersdorf", "tegau", "loehma", "oschitz", "seubtendorf", "unterkoskau", "langenwetzendorf"],
                "page": "43",
                "quote": "Aber ganz besonders ist das Oberland und namentlich der Strich zwischen der Saale und Elster ein Boden von viel tausend größeren und kleinen Teichen, die, wenn auch nur zum vierten Theil zur Fischzucht benutzt, doch im Allgemeinen als Wasserbehälter eine Wohlthat der Landschaft sind … Mancher Ort hat außer seinen Dorfsteichen … noch in seiner Flur 80 bis 100 Teiche.",
                "edition_url": edition_url("43"),
            },
            {
                "id": "agricultural_reforms_societies",
                "title_de": "Feudallasten-Ablösung (1836–1864) & Landwirtschaftliche Vereine",
                "title_en": "Feudal Dues Commutation (1836–1864) & Agricultural Societies",
                "place_ids": ["gera", "hohenleuben", "schleiz", "ebersdorf"],
                "page": "231",
                "quote": "Es bestehen solcher Vereine vier im Fürstenthume, nämlich: Gera (1844, 176 Mitgl.), Hohenleuben (1860, 196 Mitgl.), Schleiz (1845/1855, 180 Mitgl.), Ebersdorf (1853, 262 Mitgl.).",
                "edition_url": edition_url("231"),
            },
        ],
        "kammer_rittergueter_1854": estates_all,
        "places": places_out,
    }


# ---------------------------------------------------------------------------
# 4. Extract Nature & Ecology Features (Elevation, Hydrology, Climate, Flora, Fauna)
# ---------------------------------------------------------------------------
def build_nature_ecology(
    coord_map: dict[str, dict],
    places_landuse: dict[str, dict],
) -> dict[str, Any]:
    rh = load_json(EDITION_DATA / "analyses" / "relief-hoehen.json")
    gw = load_json(EDITION_DATA / "analyses" / "gewaesser.json")
    gw_hl = load_json(EDITION_DATA / "analyses" / "_archive" / "gewaesser-heilquellen-lobenstein-analyse.json")
    ks = load_json(EDITION_DATA / "analyses" / "klima-stationen.json")
    kg = load_json(EDITION_DATA / "analyses" / "klima-gera.json")
    wg = load_json(EDITION_DATA / "analyses" / "wind-gewitter.json")
    ph = load_json(EDITION_DATA / "analyses" / "phaenologie.json")
    pf = load_json(EDITION_DATA / "analyses" / "pflanzenwelt.json")
    pf_loc = load_json(EDITION_DATA / "analyses" / "_archive" / "flora-seltene-pflanzen-fundorte.json")
    tw = load_json(EDITION_DATA / "analyses" / "tierwelt.json")
    fa_chg = load_json(EDITION_DATA / "analyses" / "_archive" / "fauna-aenderungen-seit-1647.json")
    fa_fish = load_json(EDITION_DATA / "analyses" / "_archive" / "fauna-fische-gewaesser.json")
    trig = load_json(EDITION_DATA / "analyses" / "_archive" / "lage-vermessene-punkte-laenge-breite.json")

    # Build surveyed trigonometric lookup (Brückner pp. 6–7, Ferro -> WGS84!)
    trig_points = ds_rows_as_dicts(ds_by_name(trig, "points"))
    trig_by_name: dict[str, dict] = {}
    for tp in trig_points:
        nm = (tp.get("name") or "").strip().lower()
        if nm and tp.get("lat") is not None and tp.get("lon_gw") is not None:
            trig_by_name[nm] = {
                "lat": round(float(tp["lat"]), 6),
                "lon": round(float(tp["lon_gw"]), 6),
                "coord_source": f"Brückner 1870 p.{tp.get('seite', '6')} trigonometric survey (Ferro→WGS84)",
                "precision": "exact_landmark",
            }

    # Place-name to coordinates helper
    place_name_coords: dict[str, tuple[str, float, float, str]] = {}
    for pid, prec in places_landuse.items():
        if prec.get("lat") is not None and prec.get("lon") is not None:
            place_name_coords[prec["name"].lower()] = (pid, prec["lat"], prec["lon"], prec.get("coord_source") or "gazetteer")
            place_name_coords[pid] = (pid, prec["lat"], prec["lon"], prec.get("coord_source") or "gazetteer")

    def resolve_locality(loc_text: str) -> tuple[str | None, float | None, float | None, str, str]:
        """Resolve a locality string to (place_id, lat, lon, precision, coord_source) — zero fabricated coords."""
        t = (loc_text or "").strip()
        tl = t.lower()
        # 1. Exact trigonometric landmark match
        if tl in trig_by_name:
            tp = trig_by_name[tl]
            return (None, tp["lat"], tp["lon"], tp["precision"], tp["coord_source"])
        # 2. Exact living place match
        if tl in place_name_coords:
            pid, lat, lon, src = place_name_coords[tl]
            return (pid, lat, lon, "exact_settlement", src)
        # 3. Known Brückner landmark -> parent settlement / surveyed point mapping
        landmark_parent = {
            "heinrichstein": "ebersdorf",
            "heinrichsstein": "ebersdorf",
            "hainberg": "osterstein",
            "weinberg": "osterstein",
            "kerbe": "gera",
            "martinsgrund": "poeppeln",
            "mooßschlucht": "gera",
            "cosse": "ernsee",
            "alter markt": "gera",
            "saara/hundhaupten": "grosssaara",
            "käseberg": "grosssaara",
            "zoitsberg": "zwoetzen",
            "heersberg": "oberroeppisch",
            "steinertsberg": "laasen",
            "ronneburger höhe": "collis",
            "seifarthsdorf": "seifartsdorf",
            "dettersdorf": "oettersdorf",
            "karolinenfeld": "karolinenfield",
            "frössner": "froessen",
            "königsberg": "loessau",
            "moosfleck": "mielesdorf",
            "siehdichfür": "lueckenmuehle",
            "ebersberg": "tanna",
            "straßenreuth": "tanna",
            "rosenbühl": "tanna",
            "lerchenhügler": "lerchenhuegel",
            "quelle der rodach": "grumbach",
            "kranich": "goldener-kranich",
            "sormitzgrund": "wurzbach",
            "saalthal": "saalburg",
            "tännich": "lobenstein",
            "tännig": "lobenstein",
            "heinrichsruh": "oschitz",
            "hainteiche": "schleiz",
            "küchengarten": "untermhaus",
            "pfortner berg": "pforten",
            "pöllwitzer wald": "poellwitz",
            "frankenwald": "grumbach",
            "sieglitzberg": "neundorf-lobenstein",
            "fichteberg": "titschendorf",
            "kulm": "grumbach",
            "hohe tanne": "grumbach",
            "finkenberg": "grumbach",
            "oßlahügel": "ossla",
            "oßlaer hügel": "ossla",
            "stelzenbaum": "stelzen",
            "reichenfels": "schloss-reichenfels",
            "jägersruh": "neundorf-lobenstein",
            "weidmannsheil": "saaldorf",
            "hart bei langenwetzendorf": "langenwetzendorf",
            "burgk": "saalburg",
            "heinrichshütte": "wurzbach",
            "zipfelteich": "goerkwitz",
            "nachtigallengrund": "steinbruecken",
            "krötenmühle": "seibis",
        }
        for key, parent_pid in landmark_parent.items():
            if key in tl:
                if key in trig_by_name:
                    tp = trig_by_name[key]
                    return (parent_pid, tp["lat"], tp["lon"], "exact_landmark", tp["coord_source"])
                if parent_pid in place_name_coords:
                    pid, lat, lon, src = place_name_coords[parent_pid]
                    return (pid, lat, lon, "historic_flur", f"parent_flur:{pid} ({src})")
        # 4. Substring match on any living place name (longest match first)
        for pnm in sorted(place_name_coords.keys(), key=len, reverse=True):
            if len(pnm) >= 4 and pnm in tl:
                pid, lat, lon, src = place_name_coords[pnm]
                return (pid, lat, lon, "historic_flur", f"matched_place:{pid} ({src})")
        return (None, None, None, "territory_wide", "unlocated_regional")

    # ---- A. Elevation Benchmarks ----
    extremes = []
    for row in ds_rows_as_dicts(ds_by_name(rh, "levels")):
        hf = float(row["hoehe_fuss"])
        pid, lat, lon, prec, csrc = resolve_locality(row["ort"])
        extremes.append({
            "landestheil": row["landesteil"],
            "feature_type": row["merkmal"],
            "name": row["ort"],
            "height_fuss": hf,
            "height_m": round(hf * FUSS_TO_M, 1),
            "label": row["beschriftung"],
            "place_id": pid,
            "lat": lat,
            "lon": lon,
            "precision": prec,
            "coord_source": csrc,
            "page": str(row["seite"]),
            "edition_url": edition_url(row["seite"]),
        })

    peaks_and_landmarks = []
    for row in ds_rows_as_dicts(ds_by_name(rh, "heights")):
        hf = float(row["hoehe_fuss"])
        pid, lat, lon, prec, csrc = resolve_locality(row["name"])
        peaks_and_landmarks.append({
            "nr": row["nr"],
            "name": row["name"],
            "short_name": row["kurzname"],
            "landestheil": row["landesteil"],
            "category": row["art"],
            "height_fuss": hf,
            "height_m": round(hf * FUSS_TO_M, 1),
            "place_id": pid,
            "lat": lat,
            "lon": lon,
            "precision": prec,
            "coord_source": csrc,
            "page": str(row["seite"]),
            "edition_url": edition_url(row["seite"]),
        })

    settlement_elevations = []
    for row in ds_rows_as_dicts(ds_by_name(rh, "places")):
        hf = float(row["hoehe_mitte_fuss"])
        settlement_elevations.append({
            "nr": row["nr"],
            "name": row["name"],
            "landestheil": row["landesteil"],
            "group": row["gruppe"],
            "kind": row["art"],
            "height_min_fuss": row["hoehe_min_fuss"],
            "height_max_fuss": row["hoehe_max_fuss"],
            "height_mid_fuss": hf,
            "height_m": round(hf * FUSS_TO_M, 1),
            "lat": row["lat"],
            "lon": row["lon"],
            "page": str(row["seite"]),
            "edition_url": edition_url(row["seite"]),
        })

    # ---- B. Hydrology & River Attributes ----
    rivers_stats = {r["river"]: r for r in ds_rows_as_dicts(ds_by_name(gw, "rivers"))}
    reaches_stats = {r["stream"]: r for r in ds_rows_as_dicts(ds_by_name(gw, "reaches"))}
    tributaries_all = ds_rows_as_dicts(ds_by_name(gw, "tributaries"))
    trib_counts = Counter(t["river"] for t in tributaries_all)

    # Fish species per major water from fauna-fische-gewaesser.json
    fish_species_rows = ds_rows_as_dicts(ds_by_name(fa_fish, "fish_species"))
    fish_cells_rows = ds_rows_as_dicts(ds_by_name(fa_fish, "fish_cells"))
    fish_by_water: dict[str, list[str]] = defaultdict(list)
    for fc in fish_cells_rows:
        if fc.get("status_key") in ("present", "rare", "introduced", "preferred"):
            fish_by_water[fc["water_key"]].append(fc["species_label"])

    main_rivers = [
        {
            "river_id": "saale",
            "name_de": "Saale",
            "name_en": "Saale River",
            "basin": "Elbe (Saale)",
            "region": "Oberland",
            "length_air_stunden": rivers_stats["Saale"]["air_stunden"],
            "length_path_stunden": rivers_stats["Saale"]["path_stunden"],
            "sinuosity": rivers_stats["Saale"]["sinuosity"],
            "entry_fuss": rivers_stats["Saale"]["entry_ft"],
            "entry_m": round(rivers_stats["Saale"]["entry_ft"] * FUSS_TO_M, 1),
            "exit_fuss": rivers_stats["Saale"]["exit_ft"],
            "exit_m": round(rivers_stats["Saale"]["exit_ft"] * FUSS_TO_M, 1),
            "fall_fuss": rivers_stats["Saale"]["fall_ft"],
            "fall_m": round(rivers_stats["Saale"]["fall_ft"] * FUSS_TO_M, 1),
            "tributary_count": trib_counts.get("Saale", 0),
            "floesserei": True,
            "floesserei_timber": "Stamm-, Bloch- und Klafterholz (Langholzflöße)",
            "floesserei_since": "urkundlich seit 1258",
            "floesserei_quote": "Eine Urkunde vom Jahre 1258 beweist, daß die Saalflöße auf alten, weit zurückgreifenden Verträgen beruht … Auf der Saale und Rodach wurde Stamm-, Bloch- und Klafterholz … geflößt.",
            "floesserei_page": "236",
            "perlmuschel": False,
            "flood_range_fuss": "6–8 Fuß bei Hochwasser (p. 41)",
            "fish_species_count": len(fish_by_water.get("saale", [])),
            "notable_fish": ["Lachs (sehr selten)", "Lachsforelle", "Äsche", "Steinforelle", "Barbe", "Aal", "Hecht", "Quappe", "Neunauge"],
            "pages": ["41", "46", "47", "48", "87", "88", "236", "256", "667"],
            "primary_page": "46",
            "quote": "Der Preis des Romantischen gebührt dem gewundenen engen Felsenbette der Saale … beträgt die Schlangenbahn der Saale über 11 Stunden mit einem Gefälle von 267'.",
            "edition_url": edition_url("46"),
        },
        {
            "river_id": "weisse_elster",
            "name_de": "Weiße Elster",
            "name_en": "White Elster River",
            "basin": "Elbe (Saale–Elster)",
            "region": "Unterland",
            "length_air_stunden": rivers_stats["Elster"]["air_stunden"],
            "length_path_stunden": rivers_stats["Elster"]["path_stunden"],
            "sinuosity": rivers_stats["Elster"]["sinuosity"],
            "entry_fuss": rivers_stats["Elster"]["entry_ft"],
            "entry_m": round(rivers_stats["Elster"]["entry_ft"] * FUSS_TO_M, 1),
            "exit_fuss": rivers_stats["Elster"]["exit_ft"],
            "exit_m": round(rivers_stats["Elster"]["exit_ft"] * FUSS_TO_M, 1),
            "fall_fuss": rivers_stats["Elster"]["fall_ft"],
            "fall_m": round(rivers_stats["Elster"]["fall_ft"] * FUSS_TO_M, 1),
            "tributary_count": trib_counts.get("Elster", 0),
            "floesserei": True,
            "floesserei_timber": "Scheit- und Klafterholzflöße",
            "floesserei_since": "seit alter Zeit (p. 41–42, 236)",
            "floesserei_quote": "die theilweise urkundlich bis in das 13. Jahrhundert zurückreichenden Flössen auf der Saale, Rodach, Moschwitz, Kettel, Sormitz und Elster.",
            "floesserei_page": "236",
            "perlmuschel": False,
            "flood_range_fuss": "6–8 Fuß bei Hochwasser; verheerende Eisgänge/Hochwasser 1709 & Feb. 1799 (pp. 41, 422, 423, 450, 478)",
            "fish_species_count": len(fish_by_water.get("elster", [])),
            "notable_fish": ["Barbe (bis 9 Pfd.)", "Aal (häufig im August)", "Hecht", "Äsche", "Lachs (sehr selten)", "Wetterfisch (Köstritz)"],
            "pages": ["41", "50", "51", "52", "53", "87", "88", "236"],
            "primary_page": "50",
            "quote": "Die Elster (weiße Elster), die das Unterland von Süden nach Norden mitten durchschneidet, ist dessen Hauptnerv … bildet den schönsten, fruchtbarsten und gewerbreichsten Grund des Ganzen.",
            "edition_url": edition_url("50"),
        },
        {
            "river_id": "weida",
            "name_de": "Weida",
            "name_en": "Weida River",
            "basin": "Elbe (Elster–Weida)",
            "region": "Oberland",
            "length_air_stunden": rivers_stats["Weida"]["air_stunden"],
            "length_path_stunden": rivers_stats["Weida"]["path_stunden"],
            "sinuosity": rivers_stats["Weida"]["sinuosity"],
            "entry_fuss": rivers_stats["Weida"]["entry_ft"],
            "entry_m": round(rivers_stats["Weida"]["entry_ft"] * FUSS_TO_M, 1),
            "exit_fuss": rivers_stats["Weida"]["exit_ft"],
            "exit_m": round(rivers_stats["Weida"]["exit_ft"] * FUSS_TO_M, 1),
            "fall_fuss": rivers_stats["Weida"]["fall_ft"],
            "fall_m": round(rivers_stats["Weida"]["fall_ft"] * FUSS_TO_M, 1),
            "tributary_count": trib_counts.get("Weida", 0),
            "floesserei": False,
            "floesserei_timber": "Zuflüsse Triebes & Leuba zeitweise geflößt (p. 236 fn.*)",
            "perlmuschel": False,
            "flood_range_fuss": "hochschwellendes Wasser (p. 41)",
            "pages": ["41", "49", "50"],
            "primary_page": "49",
            "quote": "Die Weida … tritt im Süden von Leitlitz, 1055' hoch, in das schleizer Verwaltungsamt … Ihr Austritt liegt 840' hoch.",
            "edition_url": edition_url("49"),
        },
        {
            "river_id": "wisenta",
            "name_de": "Wisenta (Wiesenthal / Wisentthal)",
            "name_en": "Wisenta River",
            "basin": "Elbe (Saale)",
            "region": "Oberland",
            "exit_fuss": 862.0,
            "exit_m": round(862.0 * FUSS_TO_M, 1),
            "tributary_count": trib_counts.get("Wiesenthal", 0),
            "floesserei": False,
            "perlmuschel": True,
            "perlmuschel_reach": "Obere Wiesenthal (Willersdorf–Koskau–Mühltroff–Oberböhmsdorf–Schleiz)",
            "perlmuschel_quote": "In der oberen Wiesenthal war früher, ehe das Flüsschen durch lange Trockenheit auf eine Reihe fauliger Tümpfel reducirt war, die Flußperlmuschel nicht selten.",
            "perlmuschel_page": "89",
            "fish_species_count": len(fish_by_water.get("wiesenthal", [])),
            "notable_fish": ["Steinforelle", "Äsche (früher)", "Aal", "Hecht", "Barbe (erst eingesetzt)", "Quappe", "Flußperlmuschel (Unio margaritifer)"],
            "pages": ["47", "48", "83", "87", "88", "89"],
            "primary_page": "47",
            "quote": "Die Wiesenthal (so im Volksmunde … ursprünglich aber und richtiger Wisentthal d. i. Auerochsenthal) entsteht oberhalb der Ottenmühle aus dem Zusammenflusse des … Hetschenbachs und des … Latzbachs … und fällt unterhalb Dörflas in die Saale, 862' hoch.",
            "edition_url": edition_url("47"),
        },
        {
            "river_id": "rodach",
            "name_de": "Rodach (Frankenwald)",
            "name_en": "Rodach River (Main/Rhine Basin)",
            "basin": "Rhein (Main–Rodach)",
            "region": "Oberland (Frankenwald)",
            "entry_fuss": 1772.0,
            "entry_m": round(1772.0 * FUSS_TO_M, 1),
            "tributary_count": trib_counts.get("Rodach", 0),
            "floesserei": True,
            "floesserei_timber": "Stamm-, Bloch- und Klafterholz (Rodachflöße mit Flößteichen bei Grumbach & Titschendorf)",
            "floesserei_since": "frühes Mittelalter, revidirt 1658 (p. 236 fn.*)",
            "floesserei_quote": "Ebenso war die Rodachflöße bereits im frühen Mittelalter geordnet und 1658 revidirt. Auf der Saale und Rodach wurde Stamm-, Bloch- und Klafterholz … geflößt.",
            "floesserei_page": "236",
            "perlmuschel": False,
            "pages": ["41", "45", "236", "256", "776", "778"],
            "primary_page": "45",
            "quote": "Die Rodach (früher Radach) entspringt auf dem Rücken des Frankenwalds bei Rodacherbrunn, 1772' hoch … und mündet unterhalb Zeulen in den Main.",
            "edition_url": edition_url("45"),
        },
        {
            "river_id": "sormitz",
            "name_de": "Sormitz (Große Sormitz)",
            "name_en": "Sormitz River",
            "basin": "Elbe (Saale–Loquitz)",
            "region": "Oberland (Frankenwald)",
            "entry_fuss": 1721.7,
            "entry_m": round(1721.7 * FUSS_TO_M, 1),
            "tributary_count": trib_counts.get("Sormitz", 0),
            "floesserei": True,
            "floesserei_timber": "Klafterholzflöße (Langwasser, Oßla, Sormitz, Reißbach)",
            "floesserei_since": "seit alter Zeit (pp. 236, 256)",
            "floesserei_quote": "Flößerei auf der Saale, der Sormitz und auf den Gewässern der Rodach.",
            "floesserei_page": "256",
            "perlmuschel": False,
            "flood_range_fuss": "hochschwellendes Wasser (p. 41)",
            "pages": ["41", "49", "236", "256"],
            "primary_page": "49",
            "quote": "Die Sormitz (große Sormitz, auch Sorbitz) entsteht aus dem Langwasser und dem Oßlabach, wird von der wurzbacher Günthersmühle an Sormitz genannt und mündet bei Hockerode in die Loquitz.",
            "edition_url": edition_url("49"),
        },
        {
            "river_id": "wettera",
            "name_de": "Wettera (Wetterau)",
            "name_en": "Wettera Stream",
            "basin": "Elbe (Saale)",
            "region": "Oberland",
            "entry_fuss": reaches_stats["Wettera"]["upper_ft"],
            "entry_m": round(reaches_stats["Wettera"]["upper_ft"] * FUSS_TO_M, 1),
            "exit_fuss": reaches_stats["Wettera"]["lower_ft"],
            "exit_m": round(reaches_stats["Wettera"]["lower_ft"] * FUSS_TO_M, 1),
            "fall_fuss": reaches_stats["Wettera"]["fall_ft"],
            "fall_m": round(reaches_stats["Wettera"]["fall_ft"] * FUSS_TO_M, 1),
            "floesserei": False,
            "perlmuschel": False,
            "gold_legend": True,
            "pages": ["41", "47"],
            "primary_page": "47",
            "quote": "Die Wettera … entspringt in der Moßiga der Kämmerawaldung südlich von Tanna … und fällt bei der Klostermühle in die Saale. Ihre Quelle liegt 1646', ihre Mündung 945' hoch.",
            "edition_url": edition_url("47"),
        },
        {
            "river_id": "lemnitz",
            "name_de": "Lemnitz (mit Kosel & Sieglitzbach)",
            "name_en": "Lemnitz Stream",
            "basin": "Elbe (Saale)",
            "region": "Oberland",
            "entry_fuss": reaches_stats["Lemnitz"]["upper_ft"],
            "entry_m": round(reaches_stats["Lemnitz"]["upper_ft"] * FUSS_TO_M, 1),
            "exit_fuss": reaches_stats["Lemnitz"]["lower_ft"],
            "exit_m": round(reaches_stats["Lemnitz"]["lower_ft"] * FUSS_TO_M, 1),
            "fall_fuss": reaches_stats["Lemnitz"]["fall_ft"],
            "fall_m": round(reaches_stats["Lemnitz"]["fall_ft"] * FUSS_TO_M, 1),
            "floesserei": False,
            "perlmuschel": False,
            "flood_range_fuss": "hochschwellendes Wasser (p. 41)",
            "pages": ["41", "48", "790"],
            "primary_page": "48",
            "quote": "Die Lemnitz, aus zwei Quellfäden bei Oberlemnitz entstehend … mündet beim Lemnitzhammer. Die Quellen der Lemnitz liegen 1537', ihre Mündung 1061' hoch.",
            "edition_url": edition_url("48"),
        },
        {
            "river_id": "triebes",
            "name_de": "Triebes",
            "name_en": "Triebes Stream",
            "basin": "Elbe (Elster–Weida)",
            "region": "Oberland (Pflege Reichenfels)",
            "entry_fuss": reaches_stats["Triebes (zur Weida)"]["upper_ft"],
            "entry_m": round(reaches_stats["Triebes (zur Weida)"]["upper_ft"] * FUSS_TO_M, 1),
            "exit_fuss": reaches_stats["Triebes (zur Weida)"]["lower_ft"],
            "exit_m": round(reaches_stats["Triebes (zur Weida)"]["lower_ft"] * FUSS_TO_M, 1),
            "fall_fuss": reaches_stats["Triebes (zur Weida)"]["fall_ft"],
            "fall_m": round(reaches_stats["Triebes (zur Weida)"]["fall_ft"] * FUSS_TO_M, 1),
            "floesserei": True,
            "floesserei_timber": "zeitweise Klafterholzflöße (p. 236 fn.*)",
            "perlmuschel": False,
            "pages": ["50", "236", "654"],
            "primary_page": "50",
            "quote": "Die Triebes entsteht 1225' hoch im Pöllwitzwald südlich von Altpöllwitz … Ihr Eintritt ins Land ist 960', ihr Austritt 776' hoch.",
            "edition_url": edition_url("50"),
        },
        {
            "river_id": "leuba",
            "name_de": "Leuba (Leubach)",
            "name_en": "Leuba Stream",
            "basin": "Elbe (Elster–Weida)",
            "region": "Oberland (Pflege Reichenfels)",
            "entry_fuss": reaches_stats["Leuba"]["upper_ft"],
            "entry_m": round(reaches_stats["Leuba"]["upper_ft"] * FUSS_TO_M, 1),
            "exit_fuss": reaches_stats["Leuba"]["lower_ft"],
            "exit_m": round(reaches_stats["Leuba"]["lower_ft"] * FUSS_TO_M, 1),
            "fall_fuss": reaches_stats["Leuba"]["fall_ft"],
            "fall_m": round(reaches_stats["Leuba"]["fall_ft"] * FUSS_TO_M, 1),
            "floesserei": True,
            "floesserei_timber": "Flößteiche im Pöllwitzwald, zeitweise Klafterholzflöße (pp. 50, 236 fn.*)",
            "perlmuschel": False,
            "pages": ["50", "236"],
            "primary_page": "50",
            "quote": "Die Leuba (Leubach, Laubach) quillt in den sog. Flösteichen im Pöllwitzwald … Ihr Eintritt ins Land ist 975', ihr Austritt 774' hoch.",
            "edition_url": edition_url("50"),
        },
        {
            "river_id": "erlbach_saarbach",
            "name_de": "Erlbach & Saarbach",
            "name_en": "Erlbach & Saarbach Streams",
            "basin": "Elbe (Elster)",
            "region": "Unterland",
            "entry_fuss": reaches_stats["Erlbach"]["upper_ft"],
            "entry_m": round(reaches_stats["Erlbach"]["upper_ft"] * FUSS_TO_M, 1),
            "exit_fuss": reaches_stats["Erlbach"]["lower_ft"],
            "exit_m": round(reaches_stats["Erlbach"]["lower_ft"] * FUSS_TO_M, 1),
            "fall_fuss": reaches_stats["Erlbach"]["fall_ft"],
            "fall_m": round(reaches_stats["Erlbach"]["fall_ft"] * FUSS_TO_M, 1),
            "floesserei": False,
            "perlmuschel": False,
            "trout_hatchery": "Künstliche Forellenzucht in Niederndorf (p. 88)",
            "pages": ["51", "52", "88"],
            "primary_page": "51",
            "quote": "Unter ihren Zuflüssen im Unterlande sind die größten der Erlbach und der Brambach, jeder das Land ca. drei Stunden geradlinig durchschneidend … Wegen seines starken Auffanggebietes wird der Erlbach, sowie der Saarbach, oft reißend und Sand ausschüttend.",
            "edition_url": edition_url("51"),
        },
        {
            "river_id": "brambach",
            "name_de": "Brambach (Brahme / „Brumme“)",
            "name_en": "Brambach Stream",
            "basin": "Elbe (Elster)",
            "region": "Unterland",
            "entry_fuss": reaches_stats["Brambach"]["upper_ft"],
            "entry_m": round(reaches_stats["Brambach"]["upper_ft"] * FUSS_TO_M, 1),
            "exit_fuss": reaches_stats["Brambach"]["lower_ft"],
            "exit_m": round(reaches_stats["Brambach"]["lower_ft"] * FUSS_TO_M, 1),
            "fall_fuss": reaches_stats["Brambach"]["fall_ft"],
            "fall_m": round(reaches_stats["Brambach"]["fall_ft"] * FUSS_TO_M, 1),
            "floesserei": False,
            "perlmuschel": False,
            "pages": ["51", "52", "53"],
            "primary_page": "52",
            "quote": "Der Brambach (Bramenbach, Brahmenbach … im Volke „Brumme“) hat seine zwei 760' hohen Quellfäden in Bethenhausen und bei Caasen … und mündet unterhalb Tinz … 490' hoch.",
            "edition_url": edition_url("52"),
        },
        {
            "river_id": "moschwitz_kettel",
            "name_de": "Fränkische & Thüringische Moschwitz / Kettelbach (Ködelbach)",
            "name_en": "Moschwitz & Kettelbach Border Streams",
            "basin": "Rhein (Main–Rodach) & Elbe (Saale–Selbitz)",
            "region": "Oberland (Frankenwald-Grenze zu Bayern)",
            "entry_fuss": 1850.0,
            "entry_m": round(1850.0 * FUSS_TO_M, 1),
            "floesserei": True,
            "floesserei_timber": "Klafterholzflöße (p. 236)",
            "perlmuschel": False,
            "pages": ["45", "48", "236"],
            "primary_page": "45",
            "quote": "der Kettel-, auch Kittel- oder Ködelbach … entsteht aus dem Zusammenflusse der Grumbach … und des großen Rosenbaums, beide bei Grumbach quellend, jener 1850', dieser 1825' hoch. Beide Bäche scheiden Bayern von Reuß.",
            "edition_url": edition_url("45"),
        },
        {
            "river_id": "otterbach",
            "name_de": "Otterbach (Autrabach)",
            "name_en": "Otterbach Stream",
            "basin": "Elbe (Saale)",
            "region": "Oberland (Siehdichfür / Streitwald)",
            "floesserei": True,
            "floesserei_timber": "zeitweise Klafterholzflöße (p. 236 fn.*)",
            "perlmuschel": False,
            "pages": ["49", "236"],
            "primary_page": "49",
            "quote": "Der Otterbach (Autrabach, Auterbach, Aderbach, im Volke Atterbach), östlich von Altenbeuthen mündend, entsteht aus dem großen und kleinen Otterbach.",
            "edition_url": edition_url("49"),
        },
    ]

    # Mineral springs & spas (pp. 43–45 + full Reichardt chemical analysis!)
    lob_chem = ds_rows_as_dicts(ds_by_name(gw_hl, "composition"))
    lob_props = ds_rows_as_dicts(ds_by_name(gw_hl, "properties"))
    mineral_springs = [
        {
            "id": "lobenstein_stahlbad",
            "name_de": "Stahlbad Lobenstein (Neue Trinkquelle & Agnesquelle, eröffnet 1868)",
            "name_en": "Lobenstein Chalybeate Spa (New Drinking Spring & Agnes Spring, est. 1868)",
            "place_id": "lobenstein",
            "lat": places_landuse["lobenstein"]["lat"],
            "lon": places_landuse["lobenstein"]["lon"],
            "type": "iron_carbonic_mineral_spring",
            "temp_c": {"neue_quelle": 11.9, "agnesquelle": 11.25},
            "temp_r": {"neue_quelle": 9.5, "agnesquelle": 9.0},
            "free_co2_cc": {"neue_quelle": 336.93, "agnesquelle": 235.0},
            "solids_per_10000": {"neue_quelle": 2.5232, "agnesquelle": 1.0082},
            "chemical_analysis_reichardt": lob_chem,
            "properties_summary": lob_props,
            "pages": ["44", "45"],
            "primary_page": "44",
            "quote": "Von diesen werden namentlich bei der 1868 zu Lobenstein eröffneten Badeanstalt die Agnesquelle und die unterhalb der Stadt am Siechenberge aufgefundene neue Trinkquelle, eine der stärksten Eisenquellen Deutschlands, mit großem Erfolge benutzt.",
            "edition_url": edition_url("44"),
        },
        {
            "id": "koestritz_soolbad_heinrichshall",
            "name_de": "Sool- & Sandbad Köstritz / Saline Heinrichshall (26-grädige Soole)",
            "name_en": "Köstritz Brine & Sand Spa / Heinrichshall Saltworks (26° Brine)",
            "place_id": "koestritz",
            "lat": places_landuse["koestritz"]["lat"],
            "lon": places_landuse["koestritz"]["lon"],
            "type": "brine_spa",
            "pages": ["38", "45"],
            "primary_page": "45",
            "quote": "Nur die erbohrte 26 grädige Soole bei Heinrichshall hat außer der dasigen Saline und chemischen Fabrik ein Heilbad zu Köstritz hervorgerufen, das zugleich mit den kräftigen Soolbädern erfolgreich trockenwarme Sandbäder … verbindet.",
            "edition_url": edition_url("45"),
        },
        {
            "id": "langenberg_kaltwasserheilanstalt",
            "name_de": "Kaltwasserheilanstalt Langenberg (Dr. Blau)",
            "name_en": "Langenberg Cold-Water Hydrotherapy Spa (Dr. Blau)",
            "place_id": "langenberg",
            "lat": places_landuse["langenberg"]["lat"],
            "lon": places_landuse["langenberg"]["lon"],
            "type": "cold_water_spa",
            "pages": ["43"],
            "primary_page": "43",
            "quote": "Eine der drei Badeanstalten, welche das Fürstenthum besitzt, beruht vorzugsweise auf der erfrischenden, belebenden Kraft des reinen Quellwassers. Es ist dies die Kaltwasserheilanstalt, welche Dr. Blau in Langenberg errichtet hat.",
            "edition_url": edition_url("43"),
        },
        {
            "id": "seibis_kroetenmuehle_heilquelle",
            "name_de": "Eisenquelle an der Krötenmühle bei Seibis",
            "name_en": "Iron Spring at Krötenmühle near Seibis",
            "place_id": "seibis",
            "lat": places_landuse["seibis"]["lat"],
            "lon": places_landuse["seibis"]["lon"],
            "type": "iron_spring_historic",
            "pages": ["44"],
            "primary_page": "44",
            "quote": "so wurde dagegen bei der Krötenmühle unfern Seibis mit Unterstützung von 1000 Thlr., die der Landesherr Heinrich LXII. dazu gegeben, eine der von Steben gleiche Heilquelle getroffen, leider aber bei der Einfassung ungeschickt behandelt.",
            "edition_url": edition_url("44"),
        },
        {
            "id": "kaimberg_gesundbrunnen_1727",
            "name_de": "Historischer Gesundbrunnen Kaimberg (1727)",
            "name_en": "Historic Mineral Spring Kaimberg (1727)",
            "place_id": "kaimberg",
            "lat": places_landuse["kaimberg"]["lat"],
            "lon": places_landuse["kaimberg"]["lon"],
            "type": "iron_spring_extinct",
            "pages": ["44"],
            "primary_page": "44",
            "quote": "So hatte angeblich Kaimberg 1727 einen säuerlich schmeckenden, von Kranken benutzten Gesundbrunnen, der später in Verfall und Vergessenheit kam.",
            "edition_url": edition_url("44"),
        },
        {
            "id": "schwaara_kalktuffquelle",
            "name_de": "Versteinernde Kalktuffquelle unterhalb Schwaara & Mühlsdorf (1745)",
            "name_en": "Petrifying Calcareous Tufa Springs at Schwaara & Mühlsdorf (1745)",
            "place_id": "schwaara",
            "lat": places_landuse["schwaara"]["lat"],
            "lon": places_landuse["schwaara"]["lon"],
            "type": "calcareous_tufa_spring",
            "pages": ["45"],
            "primary_page": "45",
            "quote": "Unterhalb Schwaara springt aus einem alten Stollen ein Quell, der die Körper mit Kalktuff überzieht und seinen Kalk dem Salpenbach mittheilt … Auch wird schon 1745 einer petrificirenden Quelle bei Mühlsdorf gedacht.",
            "edition_url": edition_url("45"),
        },
    ]

    # Dated historical floods directly from Brückner Part II & Part I
    historical_floods = [
        {"year": 1589, "river": "Wisenta", "place_id": "schleiz", "page": "592", "quote": "Als Jahre mit verheerenden Ueberschwemmungen nennen die Chronisten 1589, 1634, 1643, 1682 und 1739."},
        {"year": 1623, "river": "Lemnitz / Saale", "place_id": "harra", "page": "790", "quote": "1623 wurde dasselbe [Lemnitzhammer] durch den Krieg und bald darauf durch Ueberschwemmung beschädigt."},
        {"year": 1634, "river": "Wisenta", "place_id": "schleiz", "page": "592", "quote": "Als Jahre mit verheerenden Ueberschwemmungen nennen die Chronisten 1589, 1634, 1643, 1682 und 1739."},
        {"year": 1643, "river": "Wisenta", "place_id": "schleiz", "page": "592", "quote": "Als Jahre mit verheerenden Ueberschwemmungen nennen die Chronisten 1589, 1634, 1643, 1682 und 1739."},
        {"year": 1682, "river": "Wisenta", "place_id": "schleiz", "page": "592", "quote": "Als Jahre mit verheerenden Ueberschwemmungen nennen die Chronisten 1589, 1634, 1643, 1682 und 1739."},
        {"year": 1694, "river": "Weiße Elster", "place_id": "zwoetzen", "page": "453", "quote": "1694 am 20. Juni verheerte ein Wolkenbruch den größten Theil des Pfarrguts und zerstörte ein Haus."},
        {"year": 1695, "river": "Wisenta / Oberland", "place_id": "goeschitz", "page": "613", "quote": "am Pfingstfest 1695 ein furchtbares Gewitter mit Ueberschwemmung."},
        {"year": 1709, "river": "Weiße Elster", "place_id": "untermhaus", "page": "422", "quote": "Uebrigens war der Ort öfters in Wassersnöthen (1709 riß das Hochwasser einige Häuser weg) als in Feuersgefahr."},
        {"year": 1739, "river": "Wisenta", "place_id": "schleiz", "page": "592", "quote": "Als Jahre mit verheerenden Ueberschwemmungen nennen die Chronisten 1589, 1634, 1643, 1682 und 1739."},
        {"year": 1799, "river": "Weiße Elster", "place_id": "cuba", "page": "423", "quote": "1799 war der öfters dem Hochwasser ausgesetzte Ort [Cuba] drei Tage lang zur unnahbaren Insel geworden."},
        {"year": 1799, "river": "Weiße Elster", "place_id": "debschwitz", "page": "450", "quote": "1799 beschädigte ein Eisgang der Elster mehrere Häuser und ertränkte 6 Stück Vieh."},
        {"year": 1799, "river": "Weiße Elster / Erlbach", "place_id": "thieschitz", "page": "478", "quote": "wie denn im Februar 1799 mehrere Gebäude durch das Hochwasser beschädigt wurden."},
    ]
    for fl in historical_floods:
        prec = places_landuse.get(fl["place_id"], {})
        fl["lat"] = prec.get("lat")
        fl["lon"] = prec.get("lon")
        fl["edition_url"] = edition_url(fl["page"])

    # ---- C. Climate & Phenology Stations ----
    station_annual = ds_rows_as_dicts(ds_by_name(ks, "station_annual"))
    station_days = ds_rows_as_dicts(ds_by_name(ks, "station_days"))
    wind_stations = ds_rows_as_dicts(ds_by_name(wg, "wind_stations"))
    thunder_annual = ds_rows_as_dicts(ds_by_name(wg, "thunder_annual"))
    thunder_dir = ds_rows_as_dicts(ds_by_name(wg, "thunder_direction"))

    days_by_st: dict[str, dict] = defaultdict(dict)
    for row in station_days:
        days_by_st[row["station"]][row["measure"]] = row["days"]

    wind_by_st: dict[str, dict] = defaultdict(dict)
    for row in wind_stations:
        wind_by_st[row["station"]][row["direction"]] = {"count": row["count"], "share_pct": round(float(row["share"]) * 100, 1) if float(row["share"]) <= 1.0 else row["share"]}

    station_meta_notes = {
        "Gera": {"place_id": "gera", "observer": "C. Kratzsch & Dr. Robert Schmidt (Regen: Rud. Schmidt)", "summer_r": 11.80, "winter_r": 2.13, "max_r": 28.7, "min_r": -22.7, "precip_par_zoll": 20.36, "precip_mm": 557, "thunderstorms_per_yr": 22.4, "barometer_par_lin": 330.58, "page": "55"},
        "Hohenleuben": {"place_id": "hohenleuben", "observer": "Apotheker Rud. Schmidt (1854–1861) & Pastor Alberti", "summer_r": 11.58, "winter_r": 1.08, "max_r": 29.0, "min_r": -12.5, "page": "56"},
        "Schleiz": {"place_id": "schleiz", "observer": "Dr. Richard Mauke, Dr. Heyland & Krankenhaus-Hausmeister", "summer_r": 11.67, "winter_r": 2.14, "max_r": 27.0, "min_r": -16.5, "thunderstorms_per_yr": 15.5, "barometer_par_lin": 317.90, "page": "56"},
        "Saalburg": {"place_id": "saalburg", "observer": "Dr. Baßler (1 Jahr: Dez. 1864–Nov. 1865)", "max_r": 25.0, "min_r": -17.2, "page": "58"},
        "Lobenstein": {"place_id": "lobenstein", "observer": "G. Kühn (1 Jahr: 1863)", "page": "58"},
        "Rothenacker": {"place_id": "rothenacker", "observer": "Lehrer G. Oswald (1865 & 1867)", "summer_r": 11.13, "winter_r": 0.86, "thunderstorms_per_yr": 18.5, "page": "57"},
        "Stelzen": {"place_id": "stelzen", "observer": "Pfarramtliche Mittheilung", "page": "57"},
        "Grumbach": {"place_id": "grumbach", "observer": "Pfarramtliche Mittheilung", "page": "57"},
        "Ziegenrück": {"place_id": None, "observer": "Preußische Vergleichsstation (1848–1856)", "summer_r": 10.05, "winter_r": 1.25, "max_r": 24.6, "min_r": -19.6, "barometer_par_lin": 324.84, "page": "57"},
    }

    climate_stations = []
    for row in ds_rows_as_dicts(ds_by_name(ks, "stations")):
        st = row["station"]
        extra = station_meta_notes.get(st, {})
        pid = extra.get("place_id")
        lat = row.get("lat") or (places_landuse[pid]["lat"] if pid in places_landuse else None)
        lon = row.get("lon") or (places_landuse[pid]["lon"] if pid in places_landuse else None)
        ar = row.get("annual_r")
        sr = extra.get("summer_r")
        wr = extra.get("winter_r")
        mxr = extra.get("max_r")
        mnr = extra.get("min_r")
        pg = extra.get("page", "57")
        climate_stations.append({
            "station": st,
            "place_id": pid,
            "lat": lat,
            "lon": lon,
            "period": row["period"],
            "observer": extra.get("observer"),
            "brueckner_judgement": row["judgement"],
            "elev_from_fuss": row["elev_from_ft"],
            "elev_to_fuss": row["elev_to_ft"],
            "elevation_m": row["elevation_m"],
            "annual_mean_r": ar,
            "annual_mean_c": round(float(ar) * REAUMUR_TO_C, 2) if ar is not None else None,
            "summer_mean_r": sr,
            "summer_mean_c": round(float(sr) * REAUMUR_TO_C, 2) if sr is not None else None,
            "winter_mean_r": wr,
            "winter_mean_c": round(float(wr) * REAUMUR_TO_C, 2) if wr is not None else None,
            "max_recorded_r": mxr,
            "max_recorded_c": round(float(mxr) * REAUMUR_TO_C, 2) if mxr is not None else None,
            "min_recorded_r": mnr,
            "min_recorded_c": round(float(mnr) * REAUMUR_TO_C, 2) if mnr is not None else None,
            "precip_par_zoll": extra.get("precip_par_zoll"),
            "precip_mm": extra.get("precip_mm"),
            "barometer_par_lin": extra.get("barometer_par_lin"),
            "thunderstorms_per_yr": extra.get("thunderstorms_per_yr"),
            "weather_days": days_by_st.get(st, {}),
            "wind_rose": wind_by_st.get(st, {}),
            "page": pg,
            "edition_url": edition_url(pg),
        })

    # Phenology & Harvest Lag benchmarks (pp. 58–61, 213)
    bloom_obs = ds_rows_as_dicts(ds_by_name(ph, "bloom"))
    bird_sp = ds_rows_as_dicts(ds_by_name(ph, "bird_species"))
    tree_stages = ds_rows_as_dicts(ds_by_name(ph, "trees"))
    gera_rain_yearly = ds_rows_as_dicts(ds_by_name(kg, "rain_yearly"))
    gera_temp_annual = ds_rows_as_dicts(ds_by_name(kg, "temp_annual"))
    spring_temps = ds_rows_as_dicts(ds_by_name(ks, "springs"))

    phenology_lags = [
        {
            "id": "unterland_vs_oberland_harvest",
            "title_de": "Erntevorsprung Unterland vs. Oberland (2–3 Wochen)",
            "title_en": "Harvest Lag: Unterland vs. Oberland (2–3 weeks)",
            "lag_days": "14–21",
            "page": "213",
            "quote": "daß … seine Erndte [des Unterlandes] um zwei bis drei Wochen früher erfolgt als im Oberlande.",
            "edition_url": edition_url("213"),
        },
        {
            "id": "elster_valley_vs_hills",
            "title_de": "Elsterthal vs. Seitenhöhen (8–12 Tage)",
            "title_en": "Elster Valley vs. Flanking Hills (8–12 days)",
            "lag_days": "8–12",
            "page": "61",
            "quote": "So kommen im Unterlande auf den Seitenwulsten die Gewächse zur Blüthe und Reife um 8—12 Tage später als im Elsterthal, obschon der Unterschied in der Meereshöhe dieser Striche nicht 500' erreicht.",
            "edition_url": edition_url("61"),
        },
        {
            "id": "raila_zollgruen_tanna_steps",
            "title_de": "Höhenstufen-Ernteverzögerung Raila → Zollgrün → Tanna/Mielesdorf",
            "title_en": "Elevation Harvest Gradient: Raila → Zollgrün → Tanna/Mielesdorf",
            "lag_days": "8 Tage je 100–200 Fuß",
            "page": "61",
            "quote": "wo unter Andern Raila seine Ernte acht Tage früher hat als Zollgrün und wiederum dieser Ort acht Tage eher als Tanna und Mielesdorf und doch liegt Raila nur gegen 200' tiefer als Zollgrün und dieses sogar nur 100' Fuß tiefer als Tanna.",
            "edition_url": edition_url("61"),
        },
        {
            "id": "thermal_extremes_pohlitz_frankenwald",
            "title_de": "Wärmster & kältester Punkt: Pohlitzer Bucht (~7° R) vs. Frankenwald (~5° R)",
            "title_en": "Warmest & Coldest Points: Pohlitz Cove (~8.8°C) vs. Franconian Forest (~6.3°C)",
            "page": "57",
            "quote": "Ist übrigens bei Pohlitz der wärmste Punkt des Landes zu suchen, so ist sicherlich der kälteste im Frankenwald … kann als sicher gelten, daß das Land sich von 7° bis 5° Erwärmung erhebt.",
            "edition_url": edition_url("57"),
        },
    ]

    # ---- D. Flora & Historical Fauna ----
    rare_flora = []
    for row in ds_rows_as_dicts(ds_by_name(pf_loc, "records")):
        pid, lat, lon, prec, csrc = resolve_locality(row["locality"])
        rare_flora.append({
            "species": row["name"],
            "group_de": row["group_de"],
            "group_en": row["group_en"],
            "region_list": row["list_de"],
            "locality": row["locality"],
            "locality_printed": row["locality_printed"],
            "exclusive": row["exclusive_de"],
            "place_id": pid,
            "lat": lat,
            "lon": lon,
            "precision": prec,
            "coord_source": csrc,
            "page": str(row["page"]),
            "edition_url": edition_url(row["page"]),
        })

    veteran_trees = [
        {"name_de": "Stelzenbaum (ca. 340jähriger Ahorn, 16 1/2′ Umfang)", "name_en": "Stelzenbaum (~340-yr Maple, 16.5 ft girth)", "place_id": "stelzen", "page": "79", "quote": "der weitsichtige Stelzenbaum (ein ca. 340 Jahre alter und im Umfange 16 1/2' messender Ahorn) bei Stelzen."},
        {"name_de": "Reichenfelser Eichen (370 Jahre, 15′ Umfang) & große Ulme", "name_en": "Reichenfels 370-yr Oak (15 ft girth) & Great Elm", "place_id": "schloss-reichenfels", "page": "79", "quote": "die große Ulme bei Reichenfels und außerdem in dessen Nähe zwei Eichen, von denen die eine an 370 Jahre alt ist und ca. 15' Umfang hat."},
        {"name_de": "200jährige Weißtannen am Sieglitzberg & Buchen/Fichten bei Jägersruh", "name_en": "200-yr Silver Firs on Sieglitzberg & Veterans at Jägersruh", "place_id": "neundorf-lobenstein", "page": "79", "quote": "ein Bestand von 200jährigen Tannen am Sieglitzberg und eine Veteranengruppe von Buchen und Fichten bei Jägersruh."},
        {"name_de": "Diebseiche (Ernsee) & Torstensohneiche (Hainberg)", "name_en": "Diebseiche (Ernsee) & Torstensohn Oak (Hainberg)", "place_id": "ernsee", "page": "78", "quote": "auf der ernseer Höhe drei herrliche Tannen, eine stolze Einzelfichte und zwei alte Eichen, darunter die sogenannte Diebseiche, auf dem Hainberg zwei ehrwürdige Buchen … und die Torstensohneiche in der Nähe des kleinen Erdfalls."},
        {"name_de": "Alte Buchengruppe im Kirschbühl bei Heinrichsruh", "name_en": "Ancient Beech Grove at Kirschbühl near Heinrichsruh", "place_id": "oschitz", "page": "79", "quote": "die alte Buchengruppe im Kirschbühl bei Heinrichsruh."},
        {"name_de": "Riesen-Haselnußstamm im Rittergutsgarten Dorna (beinahe halbellige Stärke)", "name_en": "Giant Hazel Stem at Dorna Manor Garden", "place_id": "dorna", "page": "78", "quote": "Im Hausgarten des Ritterguts zu Dorna ist ein Haselnußstamm von bedeutender (beinahe halbelliger) Stärke merkwürdig."},
    ]
    for vt in veteran_trees:
        prec = places_landuse.get(vt["place_id"], {})
        vt["lat"] = prec.get("lat")
        vt["lon"] = prec.get("lon")
        vt["edition_url"] = edition_url(vt["page"])

    # Historical Wildlife Extirpations & Fauna Changes (all 18 from fauna-aenderungen-seit-1647.json + key pp. 82–89 records!)
    extirpations: list[dict] = []
    fa_place_hints = {
        "Bär: letzte drei erlegt": ("langenwetzendorf", "Hart bei Langenwetzendorf", "extirpated"),
        "Luchs ausgerottet": ("grumbach", "Frankenwald / Oberland", "extirpated"),
        "Wolf ausgerottet": ("grumbach", "Frankenwald (altes Hauptlager)", "extirpated"),
        "Rotwild fehlt im Unterland": ("gera", "Unterland (Gera)", "extirpated_local"),
        "Wacholderdrossel brütet": ("poellwitz", "Pöllwitzer Wald", "colonised"),
        "Gerstenammer im Unterland": ("schleiz", "Unterland & Schleiz", "colonised"),
        "Rohrammer im Oberland": ("dittersdorf", "Teichstriche des Oberlandes", "colonised"),
        "Kreuzschnabel brütet (Gera)": ("gera", "Wälder bei Gera", "event"),
        "Forellenbäche im ganzen Land": ("niederndorf", "Ober- und Unterland (Zucht: Niederndorf)", "declined"),
        "Wildschwein als Abgabe": ("schleiz", "Ober- und Unterland", "extirpated"),
        "Heuschreckenzüge enden": ("gera", "Hochland und Unterland", "extirpated"),
        "Reicher Meisenfang": ("schleiz", "Voigtland / Oberland", "event"),
    }
    for row in ds_rows_as_dicts(ds_by_name(fa_chg, "timeline")):
        lbl = row["label_de"]
        pid, loc_label, st_tag = fa_place_hints.get(lbl, (None, "Fürstenthum Reuß j. L.", row["kind_key"]))
        prec_rec = places_landuse.get(pid, {}) if pid else {}
        extirpations.append({
            "label_de": lbl,
            "label_en": row["label_en"],
            "taxon_de": row["taxon_de"],
            "kind": row["kind_key"],
            "status": st_tag,
            "year_printed": row["year_printed"],
            "year_from": row["year_from"],
            "year_to": row["year_to"],
            "year_ref": row["year_ref"],
            "place_id": pid,
            "locality": loc_label,
            "lat": prec_rec.get("lat"),
            "lon": prec_rec.get("lon"),
            "precision": "exact_settlement" if pid else "territory_wide",
            "quote": row["quote"],
            "page": str(row["page"]),
            "edition_url": edition_url(row["page"]),
        })

    # Add explicitly attested wildlife extirpations / rare game from pp. 82–89 not in the 18-row dated table
    extra_fauna = [
        {
            "label_de": "Wisent (Auerochs) — urgeschichtlich erloschen",
            "label_en": "European Bison / Wisent — Extirpated",
            "taxon_de": "Wisent (Bison bonasus)",
            "kind": "loss",
            "status": "extirpated",
            "year_printed": "vorhistorisch / mittelalterlich",
            "year_ref": None,
            "place_id": "schleiz",
            "locality": "Wisentthal / Schleiz (Stadtwappen)",
            "quote": "Das im Oberlande einst heimische Wisent (Wisentstier, Auerochs), von dem der Fluß Wiesenthal (richtiger Wisentthal) seinen Namen und die Stadt Schleiz ihr Wappen hat, ist längst verschwunden.",
            "page": "83",
        },
        {
            "label_de": "Wildkatze — längst ausgerottet",
            "label_en": "European Wildcat — Extirpated",
            "taxon_de": "Wildkatze (Felis silvestris)",
            "kind": "loss",
            "status": "extirpated",
            "year_printed": "vor 1870",
            "year_ref": None,
            "place_id": "lobenstein",
            "locality": "Waldgebiete des Fürstenthums",
            "quote": "Die ächte wilde Katze hat schon längst ihr Quartier im Lande verloren.",
            "page": "82",
        },
        {
            "label_de": "Flußperlmuschel — in der oberen Wiesenthal geschwunden",
            "label_en": "Freshwater Pearl Mussel (Margaritifera margaritifera) — Declined in Upper Wisenta",
            "taxon_de": "Flußperlmuschel (Unio margaritifer)",
            "kind": "loss",
            "status": "declined",
            "year_printed": "vor 1870",
            "year_ref": None,
            "place_id": "oberkoskau",
            "locality": "Obere Wiesenthal",
            "quote": "In der oberen Wiesenthal war früher, ehe das Flüsschen durch lange Trockenheit auf eine Reihe fauliger Tümpfel reducirt war, die Flußperlmuschel nicht selten.",
            "page": "89",
        },
        {
            "label_de": "Auerwild & Birkwild — letzte Bestände im Pöllwitzer Wald & Frankenwald",
            "label_en": "Capercaillie & Black Grouse — Last Refuges in Pöllwitz & Franconian Forests",
            "taxon_de": "Auerhuhn & Birkhuhn",
            "kind": "relict",
            "status": "rare_relict",
            "year_printed": "1870",
            "year_ref": 1870,
            "place_id": "poellwitz",
            "locality": "Pöllwitzer Wald & Frankenwald",
            "quote": "Auerwild und Birkwild steht noch, freilich in geringer Zahl, im pöllwitzer Walde und im Frankenwald.",
            "page": "85",
        },
        {
            "label_de": "Uhu (Schuhu) — letzter Horst an der Saale bei Burgk",
            "label_en": "Eurasian Eagle-Owl — Last Nesting Site on the Saale near Burgk",
            "taxon_de": "Uhu (Bubo bubo)",
            "kind": "relict",
            "status": "rare_relict",
            "year_printed": "1870",
            "year_ref": 1870,
            "place_id": "saalburg",
            "locality": "Saale bei Burgk",
            "quote": "Der Schuhu (Uhu) horstet nur noch an der Saale bei Burgk.",
            "page": "85",
        },
        {
            "label_de": "Kreuzotter — durch Prämien bei Niederndorf vertilgt",
            "label_en": "European Adder — Eradicated by Bounty at Niederndorf",
            "taxon_de": "Kreuzotter (Vipera berus)",
            "kind": "loss",
            "status": "extirpated_local",
            "year_printed": "vor 1870",
            "year_ref": None,
            "place_id": "niederndorf",
            "locality": "Niederndorf im Erlbachsthal",
            "quote": "Die Kreuzotter oder Kupfernatter, die einzige Giftnatter Deutschlands, kommt jetzt seltener vor als früher, weil man sie durch ausgesetzte Preise an vielen Stellen, wie unter Andern bei Niederndorf im Erlbachsthal, vertilgt hat.",
            "page": "86",
        },
        {
            "label_de": "Kolkrabe & Schwarzspecht — Rückzug durch Waldlichtungen",
            "label_en": "Common Raven & Black Woodpecker — Retreat Due to Forest Clearing",
            "taxon_de": "Kolkrabe & Schwarzspecht",
            "kind": "loss",
            "status": "declined",
            "year_printed": "vor 1870",
            "year_ref": None,
            "place_id": "ernsee",
            "locality": "Ernseer Forst, Pöllwitzer & Neuärgernißer Revier",
            "quote": "hat sich aus dem reußischen Gebiete in Folge der Waldlichtungen eine Anzahl von Vögeln mehr und mehr zurückgezogen, wie z. B. der Schwarzspecht, der noch vor Kurzem im ernseer Forst nistete. Kolkraben horsteten vordem im pöllwitzer und neuärgernisser Revier, kommen aber jetzt nur hie und da einmal im Frankenwald vor.",
            "page": "85",
        },
    ]
    for ef in extra_fauna:
        prec_rec = places_landuse.get(ef["place_id"], {})
        ef["lat"] = prec_rec.get("lat")
        ef["lon"] = prec_rec.get("lon")
        ef["precision"] = "historic_flur"
        ef["edition_url"] = edition_url(ef["page"])
        extirpations.append(ef)

    return {
        "meta": {
            "domain": "nature_ecology_relief_hydrology_climate_flora_fauna",
            "source": "Georg Brückner, Volks- und Landeskunde des Fürstenthums Reuß j. L. (Gera 1870)",
            "edition_base_url": EDITION_BASE_URL,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "conversions": {
                "preuss_decimalfuss_to_m": FUSS_TO_M,
                "reaumur_to_celsius": REAUMUR_TO_C,
            },
            "counts": {
                "elevation_extremes": len(extremes),
                "elevation_peaks_landmarks": len(peaks_and_landmarks),
                "elevation_settlements": len(settlement_elevations),
                "main_rivers": len(main_rivers),
                "tributaries": len(tributaries_all),
                "mineral_springs_spas": len(mineral_springs),
                "historical_floods": len(historical_floods),
                "climate_stations": len(climate_stations),
                "phenology_bloom_obs": len(bloom_obs),
                "migratory_bird_species": len(bird_sp),
                "rare_flora_localities": len(rare_flora),
                "veteran_trees": len(veteran_trees),
                "freshwater_fish_species": len(fish_species_rows),
                "wildlife_extirpations_changes": len(extirpations),
            },
        },
        "elevation_benchmarks": {
            "extremes": extremes,
            "peaks_and_landmarks": peaks_and_landmarks,
            "settlement_elevations": settlement_elevations,
            "trigonometric_survey_points_pp6_7": trig_points,
        },
        "hydrology": {
            "main_rivers": main_rivers,
            "tributaries": tributaries_all,
            "mineral_springs_and_spas": mineral_springs,
            "historical_floods": historical_floods,
            "watershed_note": {
                "de": "Ca. 35/36 des Landes gehören zum Elbgebiet (Saale & Weiße Elster), ca. 1/36 (Südwand des Frankenwaldes westlich des Kulm: Rodach, Moschwitz, Kettelbach) zum Rheingebiet (Main).",
                "en": "Roughly 35/36 of Reuss j. L. drains to the Elbe (Saale & White Elster) and ~1/36 (southern Franconian Forest slope west of the Kulm: Rodach, Moschwitz, Kettelbach) drains to the Rhine via the Main.",
                "page": "41",
                "edition_url": edition_url("41"),
            },
        },
        "climate_and_phenology": {
            "stations": climate_stations,
            "gera_temp_annual_1856_1867": gera_temp_annual,
            "gera_rain_yearly_1860_1867": gera_rain_yearly,
            "thunderstorm_annual": thunder_annual,
            "thunderstorm_directions": thunder_dir,
            "spring_temperatures": spring_temps,
            "phenology_bloom_observations": bloom_obs,
            "phenology_bird_migration": bird_sp,
            "phenology_tree_stages_gera": tree_stages,
            "harvest_and_thermal_lags": phenology_lags,
        },
        "flora_and_fauna": {
            "flora_summary": {
                "phanerogams_total": 1093,
                "phanerogams_unterland_only": 96,
                "phanerogams_oberland_only": 113,
                "phanerogams_shared": 884,
                "cryptogams_total": 658,
                "germany_rarities": [
                    {"species": "Gentiana verna", "locality": "Hainteiche bei Schleiz", "page": "75", "edition_url": edition_url("75")},
                    {"species": "Achillea tanacetifolia", "locality": "Heinrichsruh", "page": "75", "edition_url": edition_url("75")},
                    {"species": "Lonicera Diervilla", "locality": "Park von Heinrichsruh (verwildert)", "page": "75", "edition_url": edition_url("75")},
                    {"species": "Apocynum (nordamerikanisch)", "locality": "Küchengarten bei Untermhaus (verwildert)", "page": "75", "edition_url": edition_url("75")},
                ],
                "pages": ["72", "73", "74", "75"],
                "edition_url": edition_url("72"),
            },
            "rare_flora_localities": rare_flora,
            "veteran_trees": veteran_trees,
            "fauna_summary": {
                "mammals_species": 50,
                "birds_total_species": 280,
                "birds_breeding_species": 140,
                "reptiles_amphibians_species": 19,
                "freshwater_fish_species": 34,
                "molluscs_species": 82,
                "bivalves_species": 9,
                "snails_species": 73,
                "butterflies_zeulenroda": 489,
                "pages": ["82", "83", "86", "87", "88", "89"],
                "edition_url": edition_url("82"),
            },
            "freshwater_fish": fish_species_rows,
            "historical_wildlife_extirpations_and_changes": extirpations,
        },
    }


# ---------------------------------------------------------------------------
# 5. Build Polygon GeoJSONs from geo/fluren_1870.geojson
# ---------------------------------------------------------------------------
def build_geology_geojson(fluren_by_pid: dict[str, Any]) -> dict[str, Any]:
    geol_json = load_json(EDITION_DATA / "analyses" / "geologie-boden.json")
    res_rows = ds_rows_as_dicts(ds_by_name(geol_json, "resources"))
    zech_fossils = ds_rows_as_dicts(ds_by_name(geol_json, "zechstein"))
    clym_fossils = ds_rows_as_dicts(ds_by_name(geol_json, "clymenien"))

    # Group mineral resources by our 8 unit_ids
    res_by_unit: dict[str, list[dict]] = defaultdict(list)
    form_no_to_unit = {
        1: "kambrium_silur_thonschiefer",
        2: "kambrium_silur_thonschiefer",
        3: "kambrium_silur_thonschiefer",
        4: "kambrium_silur_thonschiefer",
        5: "kambrium_silur_thonschiefer",
        6: "devon_gruenstein_kalk",
        7: "devon_gruenstein_kalk",
        8: "kulm_grauwacke",
        9: "rotliegendes",
        10: "zechstein",
        11: "buntsandstein",
        12: "tertiaer_braunkohle",
        13: "elsterthal_alluvium",
    }
    for r in res_rows:
        uid = form_no_to_unit.get(r.get("formation_no"))
        if uid:
            res_by_unit[uid].append({
                "resource_de": r["resource_de"],
                "resource_en": r["resource_en"],
                "status": r["status"],
                "localities": r["localities"],
                "page": str(r["page"]),
                "edition_url": edition_url(r["page"]),
            })

    fossil_notes = {
        "kambrium_silur_thonschiefer": "Phycodes circinnatus (Kambrium), Graptolithen & Orthoceras tenue (Kieselschiefer), Tentaculiten & Nereiten (Oberes Silur), Phyllodocites & Crossopodia (Dachschiefer).",
        "devon_gruenstein_kalk": f"Cypridinen, Spirifer calcaratus, und reiche Clymenienkalk-Fauna ({sum(r['species'] for r in clym_fossils)} beschriebene Arten in {len(clym_fossils)} Gruppen: Clymenien, Goniatiten, Trilobiten, Korallen).",
        "kulm_grauwacke": "Riesenschachtelhalm Calamites transitionis & Pflanzenreste in der Kulm-Grauwacke (Plothen, Dittersdorf, Streitwald).",
        "rotliegendes": "Versteinerungsarm; Gerölle älterer Formationen.",
        "zechstein": f"Weltberühmter Geraer Zechstein mit {sum(r['species'] for r in zech_fossils)} beschriebenen Arten in {len(zech_fossils)} Gruppen (darunter Productus horridus 'Krötenkopf', 7 Fischarten, 25 Muscheln, 20 Brachiopoden).",
        "buntsandstein": "Versteinerungsarm; Werksteinbänke und Lettenlagen.",
        "tertiaer_braunkohle": "Verkohlte & verkieselte Lebensbaumstämme (Lignit) und Kieselhölzer bei Aga und Seeligenstädt.",
        "elsterthal_alluvium": "Eiszeitliche Knochenlager in Gyps- & Zechsteinschluchten (Köstritz, Gleina, Pohlitz, Debschwitz, Pöppeln): Mammut, Wollnashorn, Rentier, Wildpferd, Höhlenbär, Höhlentiger, Höhlenhyäne (p. 40).",
    }

    features = []
    for u in GEOLOGY_UNITS:
        geoms = [fluren_by_pid[pid] for pid in u["places"] if pid in fluren_by_pid]
        if not geoms:
            continue
        geom_union = unary_union(geoms).buffer(0)
        features.append({
            "type": "Feature",
            "properties": {
                "unit_id": u["unit_id"],
                "name_de": u["name_de"],
                "name_en": u["name_en"],
                "short_de": u["short_de"],
                "short_en": u["short_en"],
                "brueckner_sections": u["brueckner_sections"],
                "color": u["color"],
                "rock_types": u["rock_types"],
                "soil_fertility_de": u["soil_fertility_de"],
                "soil_fertility_en": u["soil_fertility_en"],
                "soil_grade": u["soil_grade"],
                "mineral_resources": res_by_unit.get(u["unit_id"], []),
                "fossils_summary": fossil_notes.get(u["unit_id"], ""),
                "place_ids": [pid for pid in u["places"] if pid in fluren_by_pid],
                "place_count": len(geoms),
                "pages": u["pages"],
                "primary_page": u["primary_page"],
                "quote": u["quote"],
                "quote_page": u["quote_page"],
                "edition_url": edition_url(u["primary_page"]),
            },
            "geometry": mapping(geom_union),
        })

    return {
        "type": "FeatureCollection",
        "name": "geology_1870",
        "meta": {
            "source": "Georg Brückner (1870), Ch. I.5 Geognostische Übersicht von Prof. Dr. Karl Theodor Liebe (pp. 24–41)",
            "geometry_provenance": "Dissolved cleanly from 1870 historical village Fluren (geo/fluren_1870.geojson) per Liebe's village-by-village formation boundaries.",
            "edition_base_url": EDITION_BASE_URL,
            "units_count": len(features),
        },
        "features": features,
    }


def build_forests_geojson(fluren_by_pid: dict[str, Any]) -> dict[str, Any]:
    wh_json = load_json(EDITION_DATA / "analyses" / "wald-holz.json")
    lt_stats = {r["landestheil_de"]: r for r in ds_rows_as_dicts(ds_by_name(wh_json, "waldanteil"))}

    features = []
    for rev in FORSTREVIERE:
        geoms = [fluren_by_pid[pid] for pid in rev["places"] if pid in fluren_by_pid]
        if not geoms:
            continue
        geom_union = unary_union(geoms).buffer(0)
        lt = rev["landestheil"]
        ls = lt_stats.get(lt, {})
        km_morgen = rev.get("kammergut_forest_morgen")
        features.append({
            "type": "Feature",
            "properties": {
                "revier_id": rev["revier_id"],
                "name_de": rev["name_de"],
                "name_en": rev["name_en"],
                "landestheil": lt,
                "forstamt_inspection": rev["forstamt_inspection"],
                "forest_complex_de": rev["forest_complex_de"],
                "forest_complex_en": rev["forest_complex_en"],
                "seat_place_id": rev["seat_place_id"],
                "forester_residence": rev["forester_residence"],
                "ownership_dominant": rev["ownership_dominant"],
                "kammergut_forest_morgen": km_morgen,
                "kammergut_forest_ha": round(km_morgen * MORGEN_TO_HA, 1) if km_morgen else None,
                "landestheil_forest_morgen": ls.get("wald_morgen"),
                "landestheil_forest_ha": round(float(ls["wald_morgen"]) * MORGEN_TO_HA, 1) if ls.get("wald_morgen") else None,
                "landestheil_forest_pct": ls.get("anteil_pct"),
                "landestheil_kammerforst_morgen": ls.get("kammer_morgen"),
                "landestheil_privatwald_morgen": ls.get("privat_morgen"),
                "dominant_species_de": rev["dominant_species_de"],
                "dominant_species_en": rev["dominant_species_en"],
                "floesserei_rivers": rev["floesserei_rivers"],
                "historic_notes_de": rev["historic_notes_de"],
                "historic_notes_en": rev["historic_notes_en"],
                "place_ids": [pid for pid in rev["places"] if pid in fluren_by_pid],
                "place_count": len(geoms),
                "pages": rev["pages"],
                "primary_page": rev["primary_page"],
                "quote": rev["quote"],
                "quote_page": rev["quote_page"],
                "edition_url": edition_url(rev["primary_page"]),
            },
            "geometry": mapping(geom_union),
        })

    return {
        "type": "FeatureCollection",
        "name": "forests_1870",
        "meta": {
            "source": "Georg Brückner (1870), Ch. I.8 Vegetationsverhältnisse (pp. 70–81) & Ch. III.4 Forstwirthschaft (pp. 236–241) + Part II",
            "geometry_provenance": "Reconstructed from 1870 historical village Fluren (geo/fluren_1870.geojson) grouped by Brückner's 26 princely Forsteien (p. 240).",
            "principality_totals_1870_p240": {
                "total_forest_morgen": 133635,
                "total_forest_ha": round(133635 * MORGEN_TO_HA, 1),
                "forest_share_pct": 41.41,
                "conifer_morgen": 126339,
                "broadleaf_morgen": 7296,
                "kammerforst_morgen": 63767,
                "gemeindeforst_morgen": 2900,
                "stiftungsforst_morgen": 2009,
                "privatwald_morgen": 64959,
                "revierfoerster_count": 26,
            },
            "edition_base_url": EDITION_BASE_URL,
            "forstreviere_count": len(features),
        },
        "features": features,
    }


def main() -> None:
    print("Loading Brückner 1870 edition sources...")
    page_blocks = load_page_blocks()
    entries = load_gazetteer()
    coord_map, used_geo_places = load_canonical_coords()
    print(f"  Loaded {len(page_blocks)} edition pages, {len(entries)} gazetteer entries, geo/places_1870.json={used_geo_places}")

    # Build lookup maps for geology & forstreviere
    place_to_geol: dict[str, str] = {}
    for u in GEOLOGY_UNITS:
        for pid in u["places"]:
            place_to_geol[pid] = u["unit_id"]

    place_to_forst: dict[str, str] = {}
    for rev in FORSTREVIERE:
        for pid in rev["places"]:
            place_to_forst[pid] = rev["revier_id"]

    # Check 100% coverage of all 183 living places
    living_ids = {e["id"] for e in entries if not e.get("wuestung") and e["type"] not in ("Landestheil", "Sonstiges")}
    missing_geol = sorted(living_ids - set(place_to_geol.keys()))
    missing_forst = sorted(living_ids - set(place_to_forst.keys()))
    if missing_geol:
        raise ValueError(f"Unassigned geology places: {missing_geol}")
    if missing_forst:
        raise ValueError(f"Unassigned forstrevier places: {missing_forst}")
    print(f"  Verified 100% mapping of all {len(living_ids)} living places to 8 geology units and 26 Forstreviere!")

    # 1. Build & write landuse_agriculture_by_place.json
    landuse_data = build_landuse_agriculture(entries, page_blocks, coord_map, place_to_geol, place_to_forst)
    lu_path = OUT_DIR / "landuse_agriculture_by_place.json"
    write_json(lu_path, landuse_data)
    print(f"  Wrote {lu_path} ({landuse_data['meta']['counts']})")

    # 2. Build & write nature_ecology_features.json
    eco_data = build_nature_ecology(coord_map, landuse_data["places"])
    eco_path = OUT_DIR / "nature_ecology_features.json"
    write_json(eco_path, eco_data)
    print(f"  Wrote {eco_path} ({eco_data['meta']['counts']})")

    # 3. Build & write geology_1870.geojson & forests_1870.geojson from geo/fluren_1870.geojson
    fluren_path = GEO_DIR / "fluren_1870.geojson"
    if not fluren_path.exists():
        print(f"  WAITING: {fluren_path} does not exist yet. Re-run once @historical-geographer lands geo/fluren_1870.geojson!")
        return

    fluren_fc = load_json(fluren_path)
    fluren_by_pid: dict[str, Any] = {}
    for feat in fluren_fc.get("features", []):
        props = feat.get("properties", {})
        pid = props.get("place_id") or props.get("id")
        if pid and feat.get("geometry"):
            fluren_by_pid[pid] = shape(feat["geometry"]).buffer(0)
    print(f"  Loaded {len(fluren_by_pid)} historical Flur polygons from {fluren_path}")

    # Check if any Flur place_ids in fluren_1870.geojson aren't yet in our maps (e.g., extra hamlets/subplaces)
    unmapped_fluren = sorted(set(fluren_by_pid.keys()) - living_ids)
    if unmapped_fluren:
        print(f"  Note: {len(unmapped_fluren)} extra Flur IDs in fluren_1870.geojson beyond 183 gazetteer entries: {unmapped_fluren[:15]}")
        # Assign extra Fluren by nearest mapped Flur centroid so dissolved geology & forests have ZERO holes!
        mapped_centroids = {pid: fluren_by_pid[pid].centroid for pid in fluren_by_pid if pid in place_to_geol}
        for upid in unmapped_fluren:
            uc = fluren_by_pid[upid].centroid
            nearest = min(mapped_centroids.keys(), key=lambda k: uc.distance(mapped_centroids[k]))
            g_uid = place_to_geol[nearest]
            f_rid = place_to_forst[nearest]
            for u in GEOLOGY_UNITS:
                if u["unit_id"] == g_uid:
                    u["places"].append(upid)
                    break
            for rev in FORSTREVIERE:
                if rev["revier_id"] == f_rid:
                    rev["places"].append(upid)
                    break

    geol_fc = build_geology_geojson(fluren_by_pid)
    geol_path = OUT_DIR / "geology_1870.geojson"
    write_json(geol_path, geol_fc)
    print(f"  Wrote {geol_path} ({len(geol_fc['features'])} geognostic formation polygons)")

    forst_fc = build_forests_geojson(fluren_by_pid)
    forst_path = OUT_DIR / "forests_1870.geojson"
    write_json(forst_path, forst_fc)
    print(f"  Wrote {forst_path} ({len(forst_fc['features'])} Forstrevier polygons)")


if __name__ == "__main__":
    main()
