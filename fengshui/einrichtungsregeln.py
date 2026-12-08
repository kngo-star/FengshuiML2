"""
EINRICHTUNGSREGELN – was in einen (leeren) Raum gehört und wohin. WENN-DANN-Regeln aus dem Buch.

Quelle: Cliff Tan, „Feng Shui Modern“ (Bloomsbury 2022). Seitenangaben = Seiten der PDF-Ausgabe.
Alle Regeln sind in eigenen Worten zusammengefasst und verweisen auf die Buchregeln in buchregeln.py.

Wozu?
-----
`buchregeln.py` sagt, was an einer Einrichtung gut oder schlecht ist. Für einen LEEREN Raum braucht man aber
zuerst die Frage: WELCHE Stücke gehören hinein? Diese Datei beantwortet sie – inklusive Deko – so, dass ein
Programm sie direkt auswerten kann:

    fakten = fakten_aus_raum(raum, bewohner, angaben={"tv": True})      # oder ein eigenes Dict
    plan = plane(fakten)                                                  # → Plan mit allen Stücken
    for e in plan.eintraege: print(e.menge, e.objekt, e.ort, e.nicht)

Aufbau einer Regel
------------------
    WENN  alle Bedingungen in `wenn` gelten       (Fakt, Operator, Wert) – z. B. ("flaeche", ">=", 14)
    DANN  diese Stücke einplanen                   Stueck(objekt, menge, prio, ort, nicht)
          und diese Objekte NICHT einplanen        `ohne`

Fakten kommen nur aus Dingen, die ein Raum-Scan eindeutig liefert (Maße, Türen, Fenster, Deckenhöhe,
Balken, Schräge, fest eingebaute Objekte wie Herd/WC) – plus wenige Angaben der Bewohner (Personen, TV …).
Siehe FAKTEN.

  prio   1 = muss, 2 = soll, 3 = kann (wird bei Platzmangel zuerst weggelassen)
  ort    WO das Stück hin soll – Wörter aus ORTE, z. B. "kommando", "neben:bett", "ueber:esstisch"
  nicht  WO es NICHT hin darf – Wörter aus VERBOTE, z. B. "in_linie_tuer", "ueber_bett"
  phase  "auswahl" = vor dem Platzieren; "nach_platzierung" = braucht Fakten aus dem fertigen Grundriss
         (z. B. "sofa_frei": steht das Sofa ohne Wand dahinter?)

Ehrliche Grenzen
----------------
• Die Regeln geben das Buch wieder; Feng Shui ist wissenschaftlich nicht belegt.
• Wenige Werte sind eigene Annahmen, weil das Buch keine Zahlen nennt (Flächengrenzen für „klein/groß“,
  max. Bodenbelegung). Sie sind in ANNAHMEN gesammelt und im Text mit „Annahme“ markiert.
• Das Buch warnt selbst: zu viele Möbel sind Unordnung (OR-04). Mehr Fülle kommt darum vor allem über
  Deko auf Flächen und an Wänden – nicht über mehr Bodenmöbel. `plane()` begrenzt die Bodenbelegung.
"""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from typing import Optional

# ====================================================================== Annahmen (nicht aus dem Buch)
ANNAHMEN = {
    "klein_m2": 10.0,            # „kleiner Raum“ unter dieser Fläche
    "gross_m2": 18.0,            # „großer Raum“ ab dieser Fläche
    "lang_verhaeltnis": 1.6,     # „langer Raum“: lange Seite / kurze Seite
    "flur_verhaeltnis": 2.5,     # „langer, gerader Flur“
    "decke_hoch_m": 2.8,
    "decke_niedrig_m": 2.4,
    "viele_fenster": 3,
    "max_bodenbelegung": 0.45,   # höchstens 45 % der Bodenfläche mit Möbeln (Buch: zu viel Möbel = Unordnung)
    "gaeste_standard": 2,
}

# ====================================================================== Raumtypen
SCHLAF = ("schlafzimmer", "gaestezimmer")
WOHNRAEUME = ("schlafzimmer", "gaestezimmer", "kinderzimmer", "wohnzimmer", "esszimmer", "buero", "studio")
ALLE = WOHNRAEUME + ("eingang", "kueche", "bad")
RAUMTYPEN = ALLE

# ====================================================================== Fakten (Eingabe)
FAKTEN = {
    # --- aus dem Scan
    "raumtyp": "scan/angabe – einer von RAUMTYPEN",
    "flaeche": "scan – Bodenfläche in m²",
    "breite": "scan – kurze Seite in m", "laenge": "scan – lange Seite in m",
    "verhaeltnis": "scan – lange Seite / kurze Seite",
    "deckenhoehe": "scan – in m (unbekannt: 2.5)",
    "fenster": "scan – Anzahl Fenster", "tueren": "scan – Anzahl Türen (ohne Schranktüren)",
    "balken": "scan – Deckenbalken vorhanden (bool)", "dachschraege": "scan – Dachschräge vorhanden (bool)",
    "erkannt": "scan – feste Objekte, z. B. {'herd','spuele','kuehlschrank','wc','badewanne','dusche',"
               "'waschtisch','kamin','treppe'}",
    "tuer_in_wohnraum": "scan – Wohnungstür öffnet direkt in diesen Raum (bool)",
    "tuer_fenster_gegenueber": "scan – eine Tür liegt genau gegenüber einem Fenster (bool)",
    # --- Angaben der Bewohner (mit Standardwert)
    "personen": "angabe – Bewohner (1)", "paar": "angabe – Paar teilt das Bett (False)",
    "gaeste": "angabe – übliche Gäste gleichzeitig (2)", "kinder": "angabe – Kinder im Zimmer (Kinderzimmer: 1)",
    "tv": "angabe – Fernseher gewünscht (True)", "pflanzenfreund": "angabe – Pflanzen auch im Schlafzimmer (False)",
    "arbeitet_zuhause": "angabe – braucht Arbeitsplatz (False)", "bildschirme": "angabe – Bildschirme am Arbeitsplatz (1)",
    "kundenbesuch": "angabe – Kunden kommen ins Büro (False)", "haustiere": "angabe – z. B. {'hund','katze','vogel','fisch'}",
    "funktionen": "angabe – weitere Nutzungen im Raum, z. B. {'essen','arbeiten','schlafen'}",
    "symbole": "angabe – Feng-Shui-Symbole erwünscht (False)", "religioes": "angabe – religiöse Objekte vorhanden (False)",
    "wasserobjekt": "angabe – Zimmerbrunnen/Aquarium erwünscht (False)",
    # --- nur Phase „nach_platzierung“ (aus dem fertigen Grundriss)
    "sofa_frei": "grundriss – Sofa ohne Wand dahinter", "ruecken_zur_tuer": "grundriss – Arbeitsplatz mit Rücken zur Tür",
    "bett_fuesse_zur_tuer": "grundriss – Fußende zeigt zur Tür", "tisch_in_linie_haustuer": "grundriss – Esstisch in Linie mit Haustür",
    "herd_spuele_nah": "grundriss/scan – Herd neben oder gegenüber von Spüle/Kühlschrank",
    "wc_von_tuer_sichtbar": "grundriss/scan – WC von der Badtür aus sichtbar",
    "plan": "intern – Objekte, die schon eingeplant sind (für Regeln wie „über dem Sideboard“)",
}
STANDARD = {"deckenhoehe": 2.5, "fenster": 0, "tueren": 1, "balken": False, "dachschraege": False,
            "erkannt": frozenset(), "tuer_in_wohnraum": False, "tuer_fenster_gegenueber": False,
            "personen": 1, "paar": False,
            "gaeste": ANNAHMEN["gaeste_standard"], "kinder": 0, "tv": True, "pflanzenfreund": False,
            "arbeitet_zuhause": False, "bildschirme": 1, "kundenbesuch": False, "haustiere": frozenset(),
            "funktionen": frozenset(), "symbole": False, "religioes": False, "wasserobjekt": False,
            "sofa_frei": False, "ruecken_zur_tuer": False, "bett_fuesse_zur_tuer": False,
            "tisch_in_linie_haustuer": False, "herd_spuele_nah": False, "wc_von_tuer_sichtbar": False}

# ====================================================================== Objekte
@dataclass(frozen=True)
class Objekt:
    name: str
    cv: str                      # englische Klasse für Objekterkennung (z. B. YOLOE-Textprompt)
    produkt: Optional[str]       # Typ in produkte.json – None = fehlt noch im Katalog
    boden_m2: float = 0.0        # ungefähre Bodenfläche (0 = steht auf/hängt an etwas)
    gruppe: str = ""             # für „mindestens“-Regeln (z. B. alle niedrigen Leuchten)
    element: str = ""            # Feng-Shui-Element (holz/feuer/erde/metall/wasser), wenn eindeutig


def _o(name, cv, produkt=None, boden=0.0, gruppe="", element=""):
    return Objekt(name, cv, produkt, boden, gruppe, element)


OBJEKTE: dict[str, Objekt] = {k: v for k, v in {
    # --- große Möbel
    "bett": _o("Bett mit festem/gepolstertem Kopfteil", "bed", "bett", 3.2, "", "erde"),
    "nachttisch": _o("Nachttisch (rund oder niedriger als Matratze, geschlossen)", "nightstand", "nachttisch", 0.2),
    "kleiderschrank": _o("Kleiderschrank (ein großer statt mehrerer)", "wardrobe", "schrank", 0.9),
    "kommode": _o("Kommode", "dresser", "kommode", 0.5),
    "sideboard": _o("Sideboard (niedrig)", "sideboard", "kommode", 0.7),
    "konsole": _o("Konsole, schmal und niedrig", "console table", "konsole", 0.4),
    "regal_geschlossen": _o("Regal/Schrank mit Türen", "cabinet", "regal", 0.4),
    "raumteiler": _o("Raumteiler (niedriges Regal oder Paravent)", "room divider", "regal", 0.5),
    "paravent": _o("Paravent", "folding screen", None, 0.3),
    "bank": _o("Bank oder Hocker", "bench", "bank", 0.5),
    "sofa": _o("Sofa (Hauptsitz, mit kräftiger Rückenlehne)", "sofa", "sofa", 1.9),
    "sessel": _o("Sessel", "armchair", "sessel", 0.7),
    "beistelltisch": _o("Beistelltisch, rund", "side table", "beistelltisch", 0.2),
    "couchtisch": _o("Couchtisch, rund oder oval", "coffee table", "couchtisch", 0.8, "", "erde"),
    "tv_lowboard": _o("TV auf niedrigem Lowboard", "tv stand", "tv", 0.6),
    "esstisch": _o("Esstisch rund/oval, Holz oder Stein", "dining table", "esstisch", 1.2, "", "erde"),
    "esstuhl": _o("Esszimmerstuhl (alle gleich, stabil)", "dining chair", "stuhl", 0.0),
    "schreibtisch": _o("Schreibtisch, hell/naturfarben", "desk", "schreibtisch", 0.9),
    "buerostuhl": _o("Bürostuhl", "office chair", "zubehoer", 0.0),
    "besucherstuhl": _o("Besucherstuhl", "chair", None, 0.4),
    "tagesbett": _o("Tagesbett oder Schlafsofa", "daybed", None, 1.6),
    "schminktisch": _o("Schminktisch", "vanity table", None, 0.5),
    "schuhschrank": _o("Schuhschrank, geschlossen und niedrig", "shoe cabinet", None, 0.3),
    "garderobe": _o("Garderobe", "coat rack", None, 0.2),
    "teppich": _o("Teppich", "rug", "teppich", 0.0),
    # --- Licht
    "tischleuchte": _o("Tischleuchte mit Schirm (diffus)", "table lamp", "tischleuchte", 0.0, "leuchte_niedrig", "feuer"),
    "stehleuchte": _o("Stehleuchte mit Schirm", "floor lamp", "stehleuchte", 0.1, "leuchte_niedrig", "feuer"),
    "uplighter": _o("Deckenfluter (Uplighter)", "floor lamp", "stehleuchte", 0.1, "leuchte_niedrig", "feuer"),
    "schreibtischleuchte": _o("Schreibtischleuchte", "desk lamp", "tischleuchte", 0.0, "", "feuer"),
    "pendelleuchte": _o("Pendelleuchte, rund oder kegelförmig", "pendant lamp", "pendelleuchte", 0.0, "", "metall"),
    "pendelleuchte_leicht": _o("leichte Papier-Pendelleuchte", "paper pendant lamp", "pendelleuchte", 0.0),
    "wandleuchte": _o("Wandleuchte", "wall lamp", None, 0.0),
    "leuchtmittel": _o("Leuchtmittel 2700–2900 K, alle gleich", "light bulb", "zubehoer"),
    # --- Pflanzen, Wasser, Bewegung
    "pflanze_gross": _o("große Pflanze mit runden Blättern (Monstera, Geldbaum, Gummibaum)", "potted plant",
                        "pflanze", 0.15, "pflanze", "holz"),
    "pflanze_klein": _o("kleine Pflanze mit runden Blättern (Peperomia, Jadepflanze, Farn)", "potted plant",
                        "pflanze", 0.0, "pflanze", "holz"),
    "zimmerbrunnen": _o("Zimmerbrunnen (bewegtes Wasser)", "fountain", None, 0.1, "", "wasser"),
    "aquarium": _o("Aquarium", "aquarium", None, 0.3, "", "wasser"),
    "windspiel": _o("Windspiel (hohl)", "wind chime", "zubehoer"),
    "mobile": _o("Mobile oder anderes bewegtes Objekt", "mobile", "zubehoer"),
    # --- Wand
    "bild": _o("Bild, Querformat", "picture frame", "bild"),
    "bild_gross": _o("großes Bild", "painting", "bild"),
    "bild_hochformat": _o("Bild, Hochformat", "picture frame", "bild", 0.0, "", "holz"),
    "bild_froehlich": _o("fröhliches Bild (lebhafte Farben, gern Essen)", "painting", "bild", 0.0, "", "feuer"),
    "bild_wasser": _o("ruhiges Wasserbild (See, Wasserfall)", "painting", "bild", 0.0, "", "wasser"),
    "wandbehang": _o("leichter Wandbehang/Wandteppich", "tapestry", None),
    "familienfoto": _o("Familienfoto im Rahmen (auf einer Fläche)", "photo frame", "zubehoer"),
    "spiegel": _o("Spiegel, ganz und unverzerrt, auf Gesichtshöhe", "mirror", "spiegel", 0.0, "", "wasser"),
    "tischspiegel": _o("kleiner Tischspiegel", "mirror", "spiegel"),
    "pinnwand": _o("Pinnwand (alle Zettel an einem Ort)", "bulletin board", "pinnwand"),
    "uhr": _o("Wanduhr", "clock", "uhr", 0.0, "", "metall"),
    # --- Deko auf Flächen und Textilien
    "obstschale": _o("runde Schale mit Obst", "fruit bowl", "zubehoer", 0.0, "", "erde"),
    "vase_blumen": _o("Vase mit frischen Blumen", "vase", "zubehoer", 0.0, "", "erde"),
    "vase_hoch": _o("hohes Accessoire (hohe Vase/Skulptur) – gibt Höhe", "vase", "zubehoer"),
    "schale_rund": _o("runde Schale/Objekt als Mittelpunkt", "bowl", "zubehoer", 0.0, "", "metall"),
    "objektgruppe": _o("kleine Objekte als Gruppe (mit Platz drumherum)", "decoration", None),
    "vorhang": _o("Vorhang (leicht)", "curtain", "zubehoer"),
    "vorhang_verdunkelung": _o("Vorhang (schwer, verdunkelnd)", "curtain", "zubehoer"),
    "vorhang_bodenlang": _o("Vorhang, bodenlang (Decke bis Boden)", "curtain", "zubehoer"),
    "bettwaesche": _o("Bettwäsche in hellen, ruhigen Farben", "bedding", "zubehoer"),
    "kissen_plaid": _o("Kissen und Plaid (Farbakzente)", "cushion", "zubehoer"),
    "fussmatte": _o("Fußmatte (ohne Logo oder Verehrtes)", "doormat", None),
    "badematte": _o("Badematte in Natur-/Erdton", "bath mat", None, 0.0, "", "erde"),
    "hocker_holz": _o("Holzhocker", "stool", None, 0.1, "", "holz"),
    "duft": _o("Duft/edle Pflegeprodukte", "toiletries", None),
    "waschtischunterschrank": _o("Waschtisch-Unterschrank, geschlossen", "bathroom cabinet", None, 0.3),
    "muelleimer_einbau": _o("Mülleimer im Schrank (versteckt)", "trash can", None),
    "religioeses_objekt": _o("religiöses Objekt, erhöht aufgestellt", "religious statue", None),
    "fu_hunde": _o("Fu-Hunde als Paar", "statue", None),
    # --- Haustiere
    "hundebox": _o("Hundebox", "dog crate", None, 0.6),
    "kratzbaum": _o("Kratzbaum", "cat tree", None, 0.3),
    "futterplatz": _o("Futter- und Wassernapf", "pet bowl", None),
    "katzenklo": _o("Katzenklo", "litter box", None, 0.2),
    "kaefig": _o("Käfig oder Terrarium", "cage", None, 0.3),
    # --- nur als Verbot (werden nie eingeplant)
    "wandregal": _o("offenes Wandregal", "wall shelf", None),
    "tv": _o("Fernseher", "tv", "tv"), "computer": _o("Computer", "computer", None),
    "drache": _o("Drachenfigur/-bild", "dragon statue", None), "glastisch": _o("Glastisch", "glass table", None),
    "plastikstuhl": _o("Plastikstuhl", "plastic chair", None), "kaktus": _o("Kaktus/spitze Pflanze", "cactus", None),
    "kunstpflanze": _o("Kunstpflanze", "artificial plant", None), "geldfrosch": _o("Geldfrosch", "frog statue", None),
    "bagua_spiegel": _o("Bagua-Spiegel", "bagua mirror", None), "messerblock": _o("Messerblock", "knife block", None),
    "bank_lang": _o("lange Sitzbank am Esstisch", "bench", None),
}.items()}

FESTE_OBJEKTE = {"herd": "stove", "spuele": "sink", "kuehlschrank": "refrigerator", "wc": "toilet",
                 "badewanne": "bathtub", "dusche": "shower", "waschtisch": "bathroom sink", "kamin": "fireplace",
                 "treppe": "stairs", "heizkoerper": "radiator",
                 "arbeitsflaeche": "countertop"}

# ====================================================================== Orte und Verbote
ORTE = {
    "kommando": "an fester Wand (kein Fenster dahinter), freier Blick zur Tür, nicht in Linie mit der Tür, "
                "nicht direkt neben der Tür",
    "raummitte": "mittig im Raum bzw. in der Mitte der Zone",
    "wand_ohne_fenster": "an einer Wand ohne Fenster",
    "laengswand": "an einer langen Wand", "stirnwand_fern": "an der kurzen Wand, die von der Tür am weitesten weg ist",
    "seitenwand": "an einer Seitenwand (nicht gegenüber der Tür)", "fensternah": "neben oder vor einem Fenster",
    "freie_ecke": "in einer freien Raumecke", "ecke_fern_tuer": "in einer Ecke weit weg von der Tür",
    "nahe_tuer": "nahe der Tür, aber nicht davor", "ruhigste_zone": "im ruhigsten, dunkelsten Teil (meist hinten)",
    "hellste_zone": "im hellsten Teil (nahe den Fenstern)", "augenhoehe": "Bildmitte etwa auf Augenhöhe (~1,5 m)",
    "unteres_drittel": "Oberkante im unteren Drittel der Wandhöhe", "durchgang": "im Durchgangsbereich",
    "niedriges_ende_schraege": "unter dem niedrigen Ende der Dachschräge",
    "laengsseite_an_wand": "Bett mit der Längsseite an einer Wand", "quer": "quer zur Raumlänge",
    "kuechenseite": "auf der Seite der Küchenzeile (wenn nicht erkannt: Seite nahe der Tür)",
    # parametrisiert: <wort>:<objekt> bzw. zwischen:<objekt>:<objekt>
    "neben:*": "direkt neben dem Objekt", "beidseitig:*": "links UND rechts des Objekts, gleiches Gewicht",
    "vor:*": "vor dem Objekt (Blickrichtung)", "hinter:*": "hinter dem Objekt (Rückseite)",
    "auf:*": "auf dem Objekt", "ueber:*": "über dem Objekt (an der Wand bzw. von der Decke)",
    "unter:*": "unter dem Objekt", "fussende:*": "am Fußende des Bettes",
    "gegenueber:*": "gegenüber, zugewandt", "schraeg_zu:*": "schräg zum Objekt, ihm zugewandt (Sitzkreis)",
    "seitlich:*": "seitlich vom Objekt", "zwischen:*:*": "zwischen den beiden Objekten",
    "nahe:*": "in der Nähe", "fern:*": "möglichst weit weg",
}
VERBOTE = {
    "in_linie_tuer": "nicht in einer Linie mit der Tür", "an_tuerwand": "nicht an der Wand mit der Tür",
    "gegenueber_tuer": "nicht direkt gegenüber der Tür", "fenster_dahinter": "nicht mit dem Rücken/Kopfteil am Fenster",
    "fuesse_zur_tuer": "Fußende nicht zur Tür", "ruecken_zur_tuer": "nicht mit dem Rücken zur Tür",
    "fenster_davor": "nicht mit Blick direkt ins Fenster", "nahe_tuer": "nicht direkt an der Tür",
    "unter_balken": "nicht unter einem Balken", "ueber_bett": "nicht über dem Bett",
    "ueber_sitzplatz": "nicht über Sitzplätzen", "ueber_kopf": "nicht über dem Kopf am Arbeitsplatz",
    "sichtbar_vom_bett": "vom Bett aus nicht sichtbar", "spiegelt_tuer": "spiegelt keine Tür",
    "spiegelt_tv": "spiegelt keinen Bildschirm", "spiegelt_herd": "spiegelt nicht den Herd",
    "spiegelt_wc": "spiegelt nicht das WC", "nahe_herd": "nicht direkt am Herd",
    "stirnwand": "nicht an der Stirnwand eines langen Raums/Flurs", "raummitte": "nicht frei in der Raummitte",
    "an_wand": "nicht direkt an die Wand (Platz rundherum)", "tischecke": "nicht an eine Tischecke",
    "ecke_zum_bett": "keine Möbelecke zeigt aufs Bett", "im_laufweg": "nicht im Laufweg (60 cm frei)",
    "zentral": "nicht als Mittelpunkt des Raums", "hoch_an_wand": "nicht hoch an der Wand",
    "ueber_kamin": "nicht über dem Kamin", "bildschirm_zur_tuer": "Bildschirm von der Tür aus nicht einsehbar",
    "boden": "nicht auf dem Boden", "nahe_bett": "nicht in der Nähe des Bettes",
    "nahe_eingang": "nicht nahe dem Eingang", "nahe_kueche": "nicht nahe der Küche/des Herds",
}


# Platzhalter für Anker: das erste davon, das im Plan ist
PLATZHALTER = {"@ablage": ("sideboard", "kommode", "konsole")}


def ort_gueltig(ort: str) -> bool:
    if ort in ORTE:
        return True
    teile = ort.split(":")
    muster = teile[0] + ":" + ":".join("*" for _ in teile[1:])
    return muster in ORTE and all(t in OBJEKTE or t in FESTE_OBJEKTE or t in PLATZHALTER for t in teile[1:])


# ====================================================================== Regeln
@dataclass(frozen=True)
class Stueck:
    objekt: str
    menge: object = 1                    # Zahl oder Name einer Mengenformel aus MENGEN
    prio: int = 2
    ort: tuple = ()
    nicht: tuple = ()
    name: str = ""                       # eigener Name, wenn es dasselbe Objekt mehrmals mit anderem Ort gibt
    mindestens: bool = False             # True: nur so viele ergänzen, dass die GRUPPE `menge` erreicht

    @property
    def schluessel(self) -> str:
        return self.name or self.objekt


@dataclass(frozen=True)
class EinrichtungsRegel:
    id: str
    raeume: tuple
    titel: str
    wenn: tuple                          # ((fakt, operator, wert), …) – alle müssen gelten
    dann: tuple                          # (Stueck, …)
    warum: str
    buch: tuple                          # IDs aus buchregeln.py
    seiten: str                          # Seiten der PDF-Ausgabe
    ohne: tuple = ()                     # diese Objekte nicht einplanen
    phase: str = "auswahl"
    hinweis: str = ""


REGELN: list[EinrichtungsRegel] = []


def R(id, raeume, titel, wenn, dann, warum, buch, seiten, ohne=(), phase="auswahl", hinweis=""):
    REGELN.append(EinrichtungsRegel(id, tuple(raeume), titel, tuple(wenn), tuple(dann), warum, tuple(buch),
                                    seiten, tuple(ohne), phase, hinweis))


S = Stueck
A = ANNAHMEN

# ---------------------------------------------------------------------- für alle Wohnräume
R("E-AL-01", WOHNRAEUME + ("eingang",), "Drei von vier Ecken beleuchten", [("flaeche", ">=", 9)],
  [S("stehleuchte", 3, 2, ("freie_ecke", "fensternah"), ("ueber_sitzplatz",), mindestens=True)],
  "Mehrere niedrige Lichtquellen statt einer Deckenlampe; eine Ecke bleibt dunkel (Yin). Eine Leuchte "
  "gehört vor oder neben ein Fenster.", ("LI-04", "LI-05", "LI-06"), "156–161")
R("E-AL-02", WOHNRAEUME + ("eingang",), "Gleiche, warme Leuchtmittel", [],
  [S("leuchtmittel", "leuchten", 2)],
  "Alle Leuchtmittel eines Raums gleich, um 2700–2900 K; im Schlafzimmer matt (opal).",
  ("LI-01", "LI-02", "LI-03"), "156–157")
R("E-AL-03", ("wohnzimmer", "esszimmer", "buero", "studio", "kinderzimmer"), "Pflanzengruppe am Fenster",
  [("fenster", ">=", 1)],
  [S("pflanze_gross", 1, 2, ("fensternah",), ("im_laufweg",)),
   S("pflanze_klein", 1, 3, ("neben:pflanze_gross",))],
  "Pflanzen als Gruppe nahe am Fenster statt verstreut; runde, weiche Blätter. Keine Kakteen, keine "
  "Kunstpflanzen.", ("PF-04", "PF-07", "PF-08", "PF-10"), "188–193", ohne=("kaktus", "kunstpflanze"))
R("E-AL-04", WOHNRAEUME + ("eingang", "bad"), "Raum ohne Fenster", [("fenster", "==", 0)],
  [S("uplighter", 1, 2, ("freie_ecke",)), S("mobile", 1, 3, ("raummitte",), ("ueber_bett",))],
  "Ohne Fenster: weiches Licht gegen die Wände statt einer grellen Deckenleuchte, ein bewegtes Objekt gegen "
  "Stillstand. Pflanzen würden eingehen.", ("LI-11", "KS-15", "PF-01"), "160, 163, 176, 189",
  ohne=("pflanze_gross", "pflanze_klein"))
R("E-AL-05", WOHNRAEUME, "Langer Raum", [("verhaeltnis", ">=", A["lang_verhaeltnis"])],
  [S("bild_gross", 1, 2, ("laengswand", "augenhoehe")),
   S("stehleuchte", 1, 3, ("stirnwand_fern",), name="Leuchte am Raumende")],
  "Möbel quer zur Länge stellen; große Bilder an den Längswänden wirken wie Fenster; ein Blickfang (Leuchte, "
  "Kunst, Möbel) am Ende macht den Raum kürzer. Kein Spiegel an der Stirnwand.",
  ("WZ-22", "SZ-48", "EZ-21", "LI-06"), "73, 84, 118, 160", hinweis="Spiegel: Verbot 'stirnwand'")
R("E-AL-06", ("wohnzimmer", "esszimmer", "eingang", "studio"), "Hohe Decke", [("deckenhoehe", ">=", A["decke_hoch_m"])],
  [S("bild_gross", 1, 2, ("augenhoehe",)), S("pendelleuchte", 1, 2, ("raummitte",), ("ueber_sitzplatz",))],
  "Hohe Räume mit großer Kunst und einer Pendelleuchte füllen.", ("KS-19", "LI-08"), "162, 171")
R("E-AL-07", WOHNRAEUME, "Niedrige Decke", [("deckenhoehe", "<=", A["decke_niedrig_m"])],
  [S("uplighter", 1, 2, ("freie_ecke",)), S("bild_hochformat", 1, 3, ("augenhoehe",))],
  "Niedrige Decken mit Deckenfluter, niedrigen Möbeln und hochformatigen Bildern anheben.",
  ("LI-11", "KS-19"), "160, 163, 171")
R("E-AL-08", WOHNRAEUME, "Dachschräge", [("dachschraege", "==", True)],
  [S("tischleuchte", 1, 2, ("niedriges_ende_schraege",), name="Leuchte unter der Schräge")],
  "Lampen am niedrigen Ende der Schräge 'heben' die Decke.", ("LI-06", "WZ-11", "SZ-34"), "71, 114, 161")
R("E-AL-09", ("wohnzimmer", "esszimmer", "buero", "studio", "eingang"), "Viele Fenster",
  [("fenster", ">=", A["viele_fenster"])],
  [S("windspiel", 1, 3, ("durchgang",), ("ueber_bett", "ueber_kopf"))],
  "Ein hohles Windspiel bremst zu viel Chi in Durchgangsbereichen; nie über Bett oder Schreibtisch.",
  ("KS-16",), "176")
R("E-AL-10", WOHNRAEUME + ("eingang",), "Bild über niedrigem Möbel", [("plan", "enthaelt_eins", ("sideboard", "kommode", "konsole"))],
  [S("bild", 1, 2, ("ueber:@ablage", "augenhoehe"), name="Bild über der Ablage")],
  "Bilder mittig über ein niedriges Möbel hängen, Bildmitte auf Augenhöhe; über hohe Möbel nichts hängen.",
  ("KS-18",), "177")
R("E-AL-11", WOHNRAEUME + ("eingang",), "Flächen nie leer", [("plan", "enthaelt_eins", ("sideboard", "kommode", "konsole"))],
  [S("vase_blumen", 1, 2, ("auf:@ablage",)), S("tischleuchte", 1, 3, ("auf:@ablage",), name="Leuchte auf der Ablage"),
   S("objektgruppe", 1, 3, ("auf:@ablage",))],
  "Vasen immer mit Blumen oder Obst; kleine Dinge als Gruppe mit Luft drumherum; eine Leuchte verankert "
  "Konsolen und Sideboards.", ("KS-06", "KS-17", "EZ-08"), "160, 173, 177")
R("E-AL-12", WOHNRAEUME + ("eingang", "kueche", "bad"), "Unteres Drittel für Stauraum", [],
  [], "Stauraum gehört ins untere Drittel der Wand; die oberen zwei Drittel nur für Bilder, Lampen, Pflanzen. "
  "Keine offenen Wandregale.", ("EI5-03", "KU-12", "BU-18"), "150", ohne=("wandregal",))
R("E-AL-13", ("buero", "kinderzimmer", "kueche"), "Zettel an einen Ort", [],
  [S("pinnwand", 1, 3, ("seitenwand",), ("ueber_bett",))],
  "Lose Zettel und Postkarten sind Unordnung; alles auf eine Pinnwand.", ("KS-04",), "172")
R("E-AL-14", ("esszimmer", "schlafzimmer", "gaestezimmer"), "Keine Uhr", [],
  [], "Uhren erzeugen Eile – nicht beim Essen und nicht beim Schlafen.", ("KS-02", "EZ-09"), "79, 170", ohne=("uhr",))
R("E-AL-15", ("buero", "kueche", "eingang"), "Uhr, wo Pünktlichkeit zählt", [],
  [S("uhr", 1, 3, ("seitenwand",), ("ueber_kopf",))],
  "Uhren dort, wo man Präzision und Zeitgefühl möchte.", ("KS-02",), "170")
R("E-AL-17", ("wohnzimmer", "esszimmer", "buero", "studio"), "Tür gegenüber dem Fenster",
  [("tuer_fenster_gegenueber", "==", True)], [],
  "Liegen Ein- und Ausgang in einer Linie, schießt das Chi durch den Raum, ohne ihn zu füllen.",
  ("GL-09", "EI-19", "AN-06"), "24, 62",
  hinweis="Tür und Fenster liegen sich genau gegenüber – eine Pflanze oder ein kleiner Tisch mit Blumen seitlich "
          "in dieser Linie bremst das Chi (den Weg frei lassen).")
R("E-AL-16", WOHNRAEUME, "Farbakzente über Textilien", [],
  [S("kissen_plaid", 1, 3, ("auf:sofa", "auf:bett", "auf:sessel"))],
  "Wer sich an farbige Wände nicht traut, bringt Farbe über Kissen, Plaids und Kunst – mit Maß.",
  ("KS-20", "GL-03"), "178")

# ---------------------------------------------------------------------- Schlafzimmer / Gästezimmer
R("E-SZ-01", SCHLAF + ("studio",), "Bett in Kommandoposition", [],
  [S("bett", 1, 1, ("kommando",), ("fenster_dahinter", "an_tuerwand", "in_linie_tuer", "fuesse_zur_tuer",
                                    "unter_balken"))],
  "Feste Wand hinter dem Kopfteil, Tür im Blick, nicht an der Türwand, Füße nicht zur Tür. Kopfteil fest oder "
  "gepolstert, Bett mit Luft darunter.", ("SZ-13", "SZ-16", "SZ-19", "SZ-20", "SZ-23", "SZ-24", "SZ-28", "SZ-33"),
  "110–115")
R("E-SZ-02", SCHLAF, "Zwei Nachttische mit Leuchten", [("flaeche", ">=", 8)],
  [S("nachttisch", 2, 1, ("beidseitig:bett",), ("ecke_zum_bett",)),
   S("tischleuchte", 2, 2, ("auf:nachttisch",), name="Nachttischleuchten")],
  "Bett von beiden Seiten zugänglich; zwei Nachttische und zwei Lampen mit gleichem Gewicht. Nachttische rund "
  "oder niedriger als die Matratze, geschlossen, kein Glas; Lampen mit diffusem Licht.",
  ("SZ-25", "SZ-26", "SZ-45", "LI-03", "LI-10"), "113, 116")
R("E-SZ-03", SCHLAF, "Kleines Schlafzimmer: Bett in die Ecke", [("flaeche", "<", 8)],
  [S("nachttisch", 1, 1, ("neben:bett",)), S("tischleuchte", 1, 2, ("auf:nachttisch",), name="Nachttischleuchten")],
  "Sehr klein: Bett mit der Längsseite an die Wand ist erlaubt (gut für Singles); dann ein Nachttisch. "
  "Große Stücke zuerst in die entferntesten Ecken.", ("SZ-27", "SZ-47"), "113, 118")
R("E-SZ-04", SCHLAF + ("kinderzimmer", "studio"), "Ein großer Kleiderschrank", [],
  [S("kleiderschrank", 1, 1, ("ecke_fern_tuer",), ("ecke_zum_bett", "in_linie_tuer"))],
  "Ein großer (am besten eingebauter) Schrank statt mehrerer kleiner – weniger Ecken. Türen dezent und "
  "geschlossen; ein freistehender Schrank kann eine unregelmäßige Wand begradigen.",
  ("SZ-41", "SZ-05", "SZ-42"), "116")
R("E-SZ-05", SCHLAF, "Schutz am Fußende", [("flaeche", ">=", 14)],
  [S("bank", 1, 2, ("fussende:bett",))],
  "In größeren Räumen das Bett am Fußende mit einer Bank oder einem Sofa schützen.", ("SZ-06",), "108")
R("E-SZ-06", SCHLAF, "Langes Schlafzimmer", [("verhaeltnis", ">=", A["lang_verhaeltnis"])],
  [S("bank", 1, 2, ("fussende:bett",)), S("bild", 1, 3, ("laengswand", "augenhoehe"), name="Bild an der Längswand")],
  "Bett quer zur Raumlänge und nie ungeschützt am Raumende – ein Möbel davor; Kunst an die Längswände, "
  "keine Spiegel.", ("SZ-48",), "118")
R("E-SZ-07", SCHLAF, "Großes Schlafzimmer: Zonen", [("flaeche", ">=", A["gross_m2"])],
  [S("sessel", 1, 3, ("ruhigste_zone",), ("in_linie_tuer",), name="Lesesessel"),
   S("beistelltisch", 1, 3, ("neben:sessel",)), S("teppich", 1, 2, ("unter:bett",), name="Teppich Schlafzone"),
   S("teppich", 1, 3, ("unter:sessel",), name="Teppich Sitzzone")],
  "Ein großer Raum lässt uns verloren fühlen: Schlaf- und Sitzzone bilden, jede mit eigenem Teppich.",
  ("SZ-06",), "108")
R("E-SZ-08", SCHLAF, "Ruhige Kunst statt Spiegel", [],
  [S("bild", 1, 2, ("gegenueber:bett", "augenhoehe"), ("ueber_bett",), name="Bild im Schlafzimmer"),
   S("wandbehang", 1, 3, ("ueber:bett",))],
  "Ruhige Kunst mit horizontalen Linien; über dem Bett nur Leichtes (Wandbehang), nie schwere, verglaste Bilder. "
  "Kunst statt Spiegel, um den Raum zu ergänzen.", ("SZ-04", "SZ-36", "SZ-49"), "108, 114, 119")
R("E-SZ-09", SCHLAF, "Was nicht ins Schlafzimmer gehört", [],
  [], "Keine Bildschirme, keine Spiegel (wenn doch: vom Bett nicht sichtbar), kein Wasser, keine Drachen und keine "
  "Regale über dem Kopfteil; keine schweren Lampen über dem Bett.",
  ("SZ-10", "SZ-12", "SZ-32", "SZ-35", "SZ-37", "WA-03", "KS-08"), "108–109, 114, 181",
  ohne=("tv", "computer", "spiegel", "aquarium", "zimmerbrunnen", "drache", "wandregal", "glastisch"))
R("E-SZ-10", SCHLAF, "Keine Pflanzen – außer man will sie", [("pflanzenfreund", "==", False)],
  [], "Pflanzen bringen Yang und Energie; das Schlafzimmer soll ruhig sein.", ("SZ-12", "PF-03"), "109, 189",
  ohne=("pflanze_gross", "pflanze_klein"))
R("E-SZ-11", SCHLAF, "Pflanzenfreunde: Gruppe am Fenster", [("pflanzenfreund", "==", True), ("fenster", ">=", 1)],
  [S("pflanze_gross", 1, 3, ("fensternah",), ("nahe_bett",)), S("pflanze_klein", 1, 3, ("neben:pflanze_gross",))],
  "Wer Pflanzen als Freunde sieht: als eine Gruppe direkt ans Fenster, Bett möglichst weit weg.", ("PF-03",), "189")
R("E-SZ-12", SCHLAF, "Vorhänge", [("fenster", ">=", 1)],
  [S("vorhang_verdunkelung", "fenster", 2, ("fensternah",))],
  "Bei vielen Fenstern dringt zu viel Energie ein – nachts die Vorhänge schließen.", ("SZ-08", "SZ-50"), "108, 119")
R("E-SZ-13", SCHLAF + ("kinderzimmer", "studio"), "Helle Bettwäsche", [],
  [S("bettwaesche", 1, 2, ("auf:bett",))], "Helle, ruhige Farben; wenn dunkel, dann nicht Schwarz.", ("SZ-17",), "110")
R("E-SZ-14", SCHLAF, "Leichte Deckenleuchte", [],
  [S("pendelleuchte_leicht", 1, 3, ("raummitte",))],
  "Über dem Bett nur eine leichte Papierleuchte – keine schweren Leuchter oder Ventilatoren.", ("SZ-35", "LI-13"), "114, 164")
R("E-SZ-15", SCHLAF, "Schminktisch", [("flaeche", ">=", 14)],
  [S("schminktisch", 1, 3, ("seitenwand",), ("sichtbar_vom_bett",))],
  "Ein Schminktisch passt besser ins Schlafzimmer als ein Schreibtisch; Spiegel vom Bett weg drehen.", ("SZ-44",), "116")
R("E-SZ-16", SCHLAF, "Arbeiten im Schlafzimmer", [("arbeitet_zuhause", "==", True)],
  [S("schreibtisch", 1, 2, ("nahe_tuer", "hellste_zone"), ("ruecken_zur_tuer",)), S("buerostuhl", 1, 2, ("vor:schreibtisch",))],
  "Arbeitsbereich klar getrennt: nahe der Tür und im helleren Teil, Schlafbereich hinten; eigener Stuhl, nie auf "
  "dem Bett arbeiten.", ("SZ-43", "GR-07"), "116, 138")
R("E-SZ-18", SCHLAF + ("studio",), "Fußende zeigt zur Tür", [("bett_fuesse_zur_tuer", "==", True)],
  [S("bank", 1, 2, ("fussende:bett",))],
  "Zeigen die Füße in Linie zur Tür und lässt sich das Bett nicht anders stellen: ein schweres Möbel am Fußende "
  "(Bank) oder ein Paravent schützt.", ("SZ-28",), "110", phase="nach_platzierung")
R("E-SZ-17", ("gaestezimmer",), "Gästezimmer mit zweiter Nutzung", [("funktionen", "enthaelt_eins", ("arbeiten", "wohnen"))],
  [S("tagesbett", 1, 1, ("kommando",), ("fuesse_zur_tuer",))],
  "Schlafsofa/Tagesbett so stellen, dass es aufgeklappt in der Kommandoposition liegt.", ("SZ-58",), "123",
  ohne=("bett",), hinweis="ersetzt das Bett")

# ---------------------------------------------------------------------- Kinderzimmer
R("E-KZ-01", ("kinderzimmer",), "Einzelbett mit Längsseite an der Wand", [],
  [S("bett", "kinder", 1, ("laengsseite_an_wand",), ("fenster_dahinter", "fuesse_zur_tuer", "unter_balken")),
   S("nachttisch", "kinder", 2, ("neben:bett",)), S("tischleuchte", "kinder", 2, ("auf:nachttisch",), name="Nachtlicht"),
   S("bettwaesche", "kinder", 2, ("auf:bett",))],
  "Ein Einzelbett mit der Längsseite an der Wand gibt Kindern Halt.", ("SZ-55",), "122")
R("E-KZ-02", ("kinderzimmer",), "Schreibtisch für das Kind", [("flaeche", ">=", 7)],
  [S("schreibtisch", "kinder", 1, ("hellste_zone",), ("bildschirm_zur_tuer", "ruecken_zur_tuer")),
   S("buerostuhl", "kinder", 2, ("vor:schreibtisch",)), S("schreibtischleuchte", "kinder", 3, ("auf:schreibtisch",))],
  "Bildschirm nicht so stellen, dass die Eltern von der Tür aus mitlesen – das gibt Sicherheit und Respekt. "
  "Computer sind im Kinderzimmer okay.", ("SZ-55", "SZ-56"), "122")
R("E-KZ-03", ("kinderzimmer",), "Geschlossene Regale", [],
  [S("regal_geschlossen", 1, 2, ("wand_ohne_fenster", "unteres_drittel"))],
  "Offene Bücherregale wirken wie Balken; besser Regale mit Türen.", ("SZ-57",), "122", ohne=("wandregal",))
R("E-KZ-04", ("kinderzimmer",), "Geteiltes Kinderzimmer", [("kinder", ">=", 2)],
  [], "Gleich große Betten mit Abstand, kein Fuß am Kopf des anderen; jeder ein eigener Bereich. Etagenbett nur "
  "wenn nötig – das ältere Kind oben.", ("SZ-51", "SZ-52"), "119–121", hinweis="Platzierung: Betten getrennt")
R("E-KZ-05", ("kinderzimmer",), "Mehr Yang erlaubt", [],
  [S("teppich", 1, 3, ("raummitte",)), S("bild", 1, 3, ("seitenwand", "augenhoehe"), ("ueber_bett",), name="fröhliches Bild")],
  "Kinderzimmer dürfen lebendiger sein als Schlafzimmer (Pflanzen, Farbe, Computer).", ("SZ-55",), "122")

# ---------------------------------------------------------------------- Wohnzimmer
R("E-WZ-01", ("wohnzimmer", "studio"), "Ein Hauptsofa in Kommandoposition", [],
  [S("sofa", 1, 1, ("kommando",), ("in_linie_tuer", "unter_balken", "fenster_dahinter"))],
  "Wand hinter dem Sofa, Platz davor, Blick zur Tür; nicht in Linie mit einem Flur. Ein Hauptsofa, der Rest "
  "ergänzt.", ("WZ-06", "WZ-07"), "68")
R("E-WZ-02", ("wohnzimmer",), "Sitzkreis mit Sesseln", [],
  [S("sessel", "sessel_sitzkreis", 2, ("schraeg_zu:sofa", "gegenueber:sofa"), ("in_linie_tuer",))],
  "Sitze schauen sich an; genug Plätze für Bewohner und Gäste; das Sofa nie allein lassen. Sessel zum Sofa "
  "drehen, nicht alle in eine Richtung.", ("WZ-02", "WZ-03", "WZ-12", "WZ-13"), "68–71")
R("E-WZ-03", ("wohnzimmer", "studio"), "Couchtisch als Anker", [],
  [S("couchtisch", 1, 1, ("vor:sofa", "raummitte")),
   S("obstschale", 1, 2, ("auf:couchtisch",), name="Schale auf dem Couchtisch")],
  "Ohne Couchtisch schwebt der Raum um eine Leere. Rund oder oval; darauf etwas Schönes und Lebendiges, z. B. "
  "eine runde Schale mit Obst.", ("WZ-14", "KS-19"), "72, 177")
R("E-WZ-04", ("wohnzimmer",), "Beistelltisch", [],
  [S("beistelltisch", 1, 2, ("neben:sofa",))],
  "Beistelltische machen kleine Sofas großzügiger.", ("WZ-15",), "72")
R("E-WZ-05", ("wohnzimmer", "studio"), "Fernseher dezent", [("tv", "==", True)],
  [S("tv_lowboard", 1, 3, ("freie_ecke", "seitenwand"), ("gegenueber_tuer", "zentral", "hoch_an_wand", "ueber_kamin")),
   S("tischleuchte", 1, 3, ("auf:tv_lowboard",), name="Leuchte am Lowboard")],
  "Der TV ist nicht der Mittelpunkt: niedrig, in einer Ecke oder auf einem breiten Möbel mit einer Lampe am "
  "anderen Ende als Gegengewicht; nie über den Kamin.", ("WZ-16", "WZ-17"), "72")
R("E-WZ-06", ("wohnzimmer",), "Sideboard", [("flaeche", ">=", 12)],
  [S("sideboard", 1, 2, ("wand_ohne_fenster", "unteres_drittel")), S("vase_hoch", 1, 3, ("auf:sideboard",))],
  "Sideboards geben Stauraum und machen den Raum wohnlich; ein hohes Accessoire gibt Höhe, darüber ein Bild.",
  ("WZ-18",), "72")
R("E-WZ-07", ("wohnzimmer",), "Spiegel, wo ein Fenster fehlt", [],
  [S("spiegel", 1, 3, ("wand_ohne_fenster", "augenhoehe"), ("spiegelt_tuer", "spiegelt_tv", "gegenueber_tuer"))],
  "Im Wohnzimmer sind Spiegel gut: dort aufhängen, wo man sich ein Fenster wünschen würde, und nur Schönes "
  "spiegeln.", ("WZ-05", "SP-02", "SP-05"), "68, 73, 180")
R("E-WZ-08", ("wohnzimmer",), "Leuchte über dem Couchtisch", [],
  [S("pendelleuchte", 1, 3, ("ueber:couchtisch",), ("ueber_sitzplatz",))],
  "Viele Lichtquellen; eine Statement-Leuchte nur über dem Couchtisch, nie über dem Sofa.", ("WZ-19", "WZ-20", "LI-08"),
  "73, 162")
R("E-WZ-09", ("wohnzimmer",), "Lebendige Deko", [],
  [S("pflanze_gross", 1, 2, ("freie_ecke",), ("im_laufweg",), name="Pflanze an freier Ecke"),
   S("bild_gross", 1, 2, ("ueber:sofa", "augenhoehe"), name="Bild über dem Sofa")],
  "Das Wohnzimmer verträgt viel Energie: Pflanzen machen offene Ecken weich, ein großes Bild gibt Weite.",
  ("WZ-04", "PF-02", "KS-19"), "68, 70, 188")
R("E-WZ-10", ("wohnzimmer",), "Aquarium", [("wasserobjekt", "==", True)],
  [S("aquarium", 1, 3, ("seitenwand",), ("nahe_eingang",))],
  "Ein gepflegtes Aquarium passt ins energiereiche Wohnzimmer.", ("WZ-04", "WA-04"), "68, 186")
R("E-WZ-11", ("wohnzimmer",), "Kleines Wohnzimmer", [("flaeche", "<", 14)],
  [S("vorhang_bodenlang", "fenster", 2, ("fensternah",)), S("teppich", 1, 2, ("unter:couchtisch",), name="großer Teppich")],
  "Weniger, aber größere Stücke (ein 2er-Sofa statt zweier Sessel); Größe über Dinge, die keinen Boden brauchen: "
  "großes Bild, große Leuchte, bodenlange Vorhänge. Teppich so groß, dass die Hälfte der Möbel darauf steht.",
  ("WZ-21",), "74", hinweis="Sessel auf 1 begrenzen (Mengenformel sessel_sitzkreis)")
R("E-WZ-12", ("wohnzimmer",), "Normaler/großer Teppich", [("flaeche", ">=", 14)],
  [S("teppich", 1, 2, ("unter:couchtisch",), name="großer Teppich")],
  "Ein Teppich verbindet den Sitzkreis; groß genug für die vorderen Beine von Sofa und Sesseln.", ("WZ-21", "WZ-14"), "72, 74")
R("E-WZ-13", ("wohnzimmer",), "Viele Türen und Fenster", [("tueren", ">=", 2)],
  [S("schale_rund", 1, 2, ("auf:couchtisch",), name="Blickfang auf dem Couchtisch")],
  "Ein starker Mittelpunkt (großer Couchtisch mit Blickfang) lenkt von den vielen Türen ab; der Laufweg führt um "
  "die Sitzgruppe herum.", ("WZ-24",), "75")
R("E-WZ-18", ("wohnzimmer", "studio"), "Sitzplatz am Fenster", [("fenster", ">=", 1), ("flaeche", ">=", 20)],
  [S("bank", 1, 3, ("fensternah",), ("im_laufweg",), name="Bank am Fenster")],
  "Ohne Balkon verbindet ein Sitzplatz am Fenster mit draußen – eine Bank oder Liege, von der man hinein- oder "
  "hinausschaut.", ("GB-06",), "198")
R("E-WZ-14", ("wohnzimmer", "studio"), "Freistehendes Sofa", [("sofa_frei", "==", True)],
  [S("konsole", 1, 2, ("hinter:sofa",))],
  "Steht das Sofa frei im Raum, gibt eine niedrige Konsole dahinter Rückendeckung.", ("WZ-10",), "71",
  phase="nach_platzierung")
R("E-WZ-15", ("wohnzimmer",), "Religiöse Objekte", [("religioes", "==", True)],
  [S("religioeses_objekt", 1, 2, ("auf:sideboard",), ("boden",))],
  "Religiöse Objekte gehören in den wichtigsten Raum, das Wohnzimmer – erhöht, nie auf den Boden.", ("KS-13",), "175")
R("E-WZ-16", ("wohnzimmer",), "Wohnen und Essen in einem Raum", [("funktionen", "enthaelt", "essen")],
  [S("esstisch", 1, 1, ("hellste_zone",)), S("esstuhl", "esstuehle", 1, ("beidseitig:esstisch",), ("tischecke",)),
   S("pendelleuchte", 1, 2, ("ueber:esstisch",), name="Pendel über dem Esstisch"),
   S("konsole", 1, 2, ("zwischen:sofa:esstisch",), name="Trenner")],
  "Der Esstisch ragt nicht in den Wohnbereich; eine niedrige Konsole trennt die Zonen; Essen auf der aktiveren "
  "Seite bzw. nahe der Küche; Pendelleuchten nur über dem Esstisch.", ("GR-03",), "133–134")
R("E-WZ-17", ("wohnzimmer", "esszimmer", "studio"), "Arbeiten im Wohnbereich", [("arbeitet_zuhause", "==", True)],
  [S("schreibtisch", 1, 2, ("ruhigste_zone",), ("nahe_kueche", "im_laufweg", "nahe_eingang", "ruecken_zur_tuer")),
   S("buerostuhl", 1, 2, ("vor:schreibtisch",))],
  "Lieber ein kleiner eigener Schreibtisch am Rand – weit weg von Küche, Durchgängen und Eingang.", ("GR-06",), "137")

# ---------------------------------------------------------------------- Esszimmer
R("E-EZ-01", ("esszimmer",), "Esstisch in der Mitte", [],
  [S("esstisch", 1, 1, ("raummitte",), ("an_wand", "in_linie_tuer", "im_laufweg"))],
  "Der Tisch steht in der Mitte, mit Blick zum Eingang, aber nicht im Weg. Rund ist am besten, dann oval, "
  "quadratisch, rechteckig; Holz oder Stein, kein Glas; passende Größe.",
  ("EZ-03", "EZ-10", "EZ-12", "EZ-13", "EZ-14"), "77–81", ohne=("glastisch",))
R("E-EZ-02", ("esszimmer",), "Gerade Zahl gleicher Stühle", [],
  [S("esstuhl", "esstuehle", 1, ("beidseitig:esstisch",), ("tischecke",))],
  "Alle Stühle gleich und stabil, gerade Anzahl, keiner an einer Tischecke; Ersatzstühle aus dem Raum.",
  ("EZ-15", "EZ-16", "EZ-17", "EZ-18"), "81", ohne=("plastikstuhl",))
R("E-EZ-03", ("esszimmer", "kueche", "studio"), "Pendelleuchte über dem Tisch", [("plan", "enthaelt", "esstisch")],
  [S("pendelleuchte", 1, 1, ("ueber:esstisch",), ("ueber_sitzplatz",), name="Pendel über dem Esstisch")],
  "Eine schöne Pendelleuchte mittig über dem Tisch – auch wenn der Tisch außermittig steht.", ("EZ-05", "EZ-23", "LI-09"),
  "77, 85, 162")
R("E-EZ-04", ("esszimmer",), "Sideboard an der Wand", [],
  [S("sideboard", 1, 2, ("wand_ohne_fenster", "unteres_drittel"), ("raummitte",))],
  "Konsolen und Sideboards stützen den Esstisch – an die Wand, nicht zu hoch; in der Mitte stehen nur Tisch und "
  "Stühle.", ("EZ-19",), "82")
R("E-EZ-05", ("esszimmer",), "Spiegel spiegelt den Tisch", [],
  [S("spiegel", 1, 3, ("gegenueber:esstisch", "augenhoehe"), ("spiegelt_tuer",))],
  "Spiegel verdoppeln gutes Essen und schöne Momente – den Tisch spiegeln, nicht die Tür; ganze, unverzerrte "
  "Spiegel.", ("EZ-06", "SP-05", "SP-07"), "78, 180, 182")
R("E-EZ-06", ("esszimmer",), "Fröhliche Kunst", [],
  [S("bild_froehlich", 1, 2, ("ueber:@ablage", "laengswand", "augenhoehe"), name="Bild über der Ablage")],
  "Kunst in fröhlichen, lebhaften Farben, gern mit Essen.", ("EZ-07",), "78")
R("E-EZ-07", ("esszimmer", "kueche", "studio"), "Tisch nie leer", [("plan", "enthaelt", "esstisch")],
  [S("vase_blumen", 1, 2, ("auf:esstisch",), name="Blumen auf dem Esstisch"),
   S("obstschale", 1, 3, ("auf:@ablage",), name="Obst auf der Ablage")],
  "Fülle zeigen: Auf Tisch und Sideboard steht immer etwas – Obst oder Blumen.", ("EZ-08",), "78")
R("E-EZ-08", ("esszimmer",), "Pflanzen machen Ecken weich", [("fenster", ">=", 1)],
  [S("pflanze_gross", 1, 2, ("freie_ecke", "fensternah"), ("im_laufweg",), name="Pflanze an freier Ecke")],
  "Pflanzen an Ecken bringen Yang und machen Kanten weich – wenn genug Licht da ist.", ("EZ-08", "PF-02"), "78–79")
R("E-EZ-09", ("esszimmer",), "Kleines Esszimmer", [("flaeche", "<", A["klein_m2"])],
  [S("vase_hoch", 1, 2, ("auf:esstisch",), name="hohes Tischobjekt"), S("bild_gross", 1, 2, ("laengswand", "augenhoehe"))],
  "Kleiner Tisch mit großzügigen Armlehnstühlen; nicht alles klein machen – ein großes Bild und ein hohes "
  "Tischobjekt lassen den Raum größer wirken; Spiegel helfen.", ("EZ-20",), "82–83")
R("E-EZ-10", ("esszimmer",), "Langes Esszimmer", [("verhaeltnis", ">=", A["lang_verhaeltnis"])],
  [S("konsole", 1, 3, ("stirnwand_fern",), name="Konsole an der Stirnseite"),
   S("spiegel", 1, 3, ("laengswand",), ("stirnwand", "spiegelt_tuer"))],
  "Ovaler statt langer Tisch, Armlehnstühle, keine langen Bänke; Spiegel nur an den Längswänden; Stirnseiten "
  "für Konsolen frei lassen.", ("EZ-21",), "83–84", ohne=("bank_lang",))
R("E-EZ-11", ("esszimmer", "wohnzimmer", "studio"), "Tisch in Linie mit der Haustür", [("tisch_in_linie_haustuer", "==", True)],
  [S("konsole", 1, 2, ("nahe_tuer",), name="Schutz-Konsole")],
  "Steht der Esstisch in Linie mit der Wohnungstür, schützt ihn eine Konsole.", ("EZ-10",), "85",
  phase="nach_platzierung")

# ---------------------------------------------------------------------- Büro
R("E-BU-01", ("buero",), "Schreibtisch in Kommandoposition", [],
  [S("schreibtisch", 1, 1, ("kommando",), ("ruecken_zur_tuer", "fenster_dahinter", "fenster_davor", "nahe_tuer",
                                           "unter_balken")),
   S("buerostuhl", 1, 1, ("vor:schreibtisch",))],
  "Wand im Rücken, Tür im Blick, nicht zu nah an der Tür; Fenster seitlich – nicht im Rücken, nicht davor. "
  "Kein Balken und keine Pendelleuchte über dem Kopf.", ("BU-04", "BU-12", "BU-13", "BU-14"), "99–101")
R("E-BU-02", ("buero",), "Wissen im Rücken", [],
  [S("regal_geschlossen", 1, 2, ("hinter:schreibtisch", "unteres_drittel"))],
  "Hinter dir eine feste Wand mit dem Bücherregal (Karriere, Wissen, Mentoren); lieber mit Türen und in Reichweite.",
  ("BU-18", "BU-19"), "101–102", ohne=("wandregal",))
R("E-BU-03", ("buero",), "Gleichmäßiges, helles Licht", [],
  [S("uplighter", 1, 2, ("freie_ecke",)), S("schreibtischleuchte", 1, 2, ("auf:schreibtisch",))],
  "Im Büro gleichmäßig hell; ein kräftiger Deckenfluter gegen die weiße Decke gibt schattenfreies Licht.",
  ("BU-08", "LI-11"), "98, 163")
R("E-BU-04", ("buero",), "Pflanzen am Fenster", [("fenster", ">=", 1)],
  [S("pflanze_gross", 1, 2, ("fensternah",))], "Das Büro ist Yang – Pflanzen am Fenster stehen für Wachstum.",
  ("BU-10",), "98")
R("E-BU-05", ("buero",), "Kunst und Familie", [],
  [S("bild", 1, 2, ("gegenueber:schreibtisch", "augenhoehe"), name="Bild zum Thema Arbeit/Wachstum"),
   S("familienfoto", 1, 3, ("seitlich:schreibtisch",))],
  "Kunst, die die Arbeit und Wachstum symbolisiert; keine Porträts. Neben dir, was dich erinnert, wofür du "
  "arbeitest (Familie).", ("BU-07", "KS-03"), "98, 101")
R("E-BU-06", ("buero",), "Wasser bringt Wohlstand", [("wasserobjekt", "==", True)],
  [S("zimmerbrunnen", 1, 3, ("seitenwand",), ("ueber_kopf",))],
  "Ein gepflegtes Aquarium oder bewegtes Wasser passt zum Arbeiten.", ("BU-11", "WA-01", "WA-03"), "98, 185")
R("E-BU-07", ("buero",), "Kundenbesuch", [("kundenbesuch", "==", True)],
  [S("besucherstuhl", 1, 2, ("vor:schreibtisch",), ())],
  "Kommen Kunden, braucht es einen einladenden Eingang und einen Platz für sie.", ("BU-05",), "98")
R("E-BU-08", ("buero",), "Tagesbett", [("flaeche", ">=", 12)],
  [S("tagesbett", 1, 3, ("wand_ohne_fenster",), ("fuesse_zur_tuer",))],
  "Bei Platz ein Tagesbett zum Ausruhen oder für Gäste – die beste Position bleibt dem Schreibtisch.", ("BU-21",), "102")
R("E-BU-09", ("buero",), "Viele Bildschirme", [("bildschirme", ">=", 2)],
  [], "Mit vielen Bildschirmen lieber zur Wand schauen (Bildschirme wirken wie Fenster) – die Tür aber seitlich im "
  "Blick; keine Regale über dem Tisch.", ("BU-16",), "101", ohne=("wandregal",))
R("E-BU-10", ("buero",), "Rücken zur Tür unvermeidbar", [("ruecken_zur_tuer", "==", True)],
  [S("tischspiegel", 1, 2, ("auf:schreibtisch",))],
  "Muss der Rücken zur Tür zeigen: Tür beim Arbeiten schließen, kleiner Spiegel auf dem Tisch, Stuhl mit hoher "
  "Lehne.", ("BU-22",), "103", phase="nach_platzierung")
R("E-BU-11", ("buero",), "Schreibtisch vor der Wand", [("flaeche", "<", 8)],
  [S("pinnwand", 1, 2, ("ueber:schreibtisch",), name="Pinnwand vor dem Tisch")],
  "Im kleinen Raum vor der Wand: tieferer Tisch, und Bilder oder eine Pinnwand an die Wand davor.", ("BU-23",), "103")

# ---------------------------------------------------------------------- Studio (alles in einem Raum)
R("E-ST-01", ("studio",), "Schichten im Studio", [],
  [S("bett", 1, 1, ("ruhigste_zone",), ("nahe_kueche", "fuesse_zur_tuer")),
   S("raumteiler", 1, 2, ("zwischen:bett:sofa",))],
  "Bett im privatesten Teil hinten, der Wohnbereich als Puffer, Essen nahe der Küche, Küche weit weg vom Bett; "
  "ein Raumteiler zwischen Küche und Bett.", ("GR-08",), "140–142")
R("E-ST-02", ("studio",), "Essplatz nahe der Küche", [("flaeche", ">=", 20)],
  [S("esstisch", 1, 2, ("nahe:herd", "kuechenseite"), ("im_laufweg",)),
   S("esstuhl", 2, 2, ("beidseitig:esstisch",), ("tischecke",))],
  "Der Esstisch gehört nahe an die Küche – diese Regel geht anderen vor. Im kleinen Studio reicht die Theke.",
  ("GR-08",), "140")
R("E-ST-03", ("studio",), "Arbeitsplatz mit Tageslicht", [("arbeitet_zuhause", "==", True)],
  [S("schreibtisch", 1, 2, ("hellste_zone",), ("ruecken_zur_tuer",)), S("buerostuhl", 1, 2, ("vor:schreibtisch",))],
  "Der Arbeitsplatz bekommt Tageslicht.", ("GR-07", "GR-08"), "141–142")
R("E-ST-04", ("studio",), "Kleiner Eingangsbereich", [("tuer_in_wohnraum", "==", True)],
  [S("garderobe", 1, 2, ("nahe_tuer",), ("im_laufweg",)), S("fussmatte", 1, 3, ("nahe_tuer",))],
  "Rund um die Tür einen kleinen Eingangsbereich schaffen, ohne ihn zuzustellen.", ("GR-08", "EI-19"), "62, 140")

# ---------------------------------------------------------------------- Eingang / Flur
R("E-EI-01", ("eingang",), "Heller Eingang", [],
  [S("pendelleuchte", 1, 2, ("raummitte",), name="Statement-Leuchte im Flur"),
   S("stehleuchte", 1, 3, ("stirnwand_fern",), name="Leuchte am Flurende")],
  "Der Eingang ist immer hell; im engen Flur eine schöne Hängeleuchte, am Ende eine Leuchte, die hineinzieht.",
  ("EI-14", "EI-21", "LI-06"), "62, 65, 160")
R("E-EI-02", ("eingang",), "Blickfang", [],
  [S("konsole", 1, 2, ("stirnwand_fern",), ("im_laufweg",)), S("vase_blumen", 1, 2, ("auf:konsole",))],
  "Ein Blickfang (Konsole mit Blumen, Skulptur, Leuchte) lenkt den Blick in die Wohnung.", ("EI-21", "EI-25", "EI5-01"),
  "60, 65, 148")
R("E-EI-03", ("eingang",), "Breitblättrige Pflanze", [("fenster", ">=", 1)],
  [S("pflanze_gross", 1, 2, ("seitenwand",), ("im_laufweg",))],
  "Breitblättrige Pflanzen zeigen: Hier gedeiht Leben – nur mit Tageslicht.", ("EI-15", "PF-02"), "62, 189")
R("E-EI-04", ("eingang",), "Spiegel an der Seitenwand", [],
  [S("spiegel", 1, 2, ("seitenwand", "augenhoehe"), ("gegenueber_tuer", "stirnwand"))],
  "Ein Spiegel an der Seitenwand macht den Flur breiter – nie gegenüber der Tür oder an der Stirnwand.",
  ("EI-13", "EI-21"), "62, 65")
R("E-EI-05", ("eingang",), "Lebendige Bilder im langen Flur", [("verhaeltnis", ">=", 1.8)],
  [S("bild_froehlich", 2, 2, ("seitenwand", "augenhoehe"), name="Bilder an den Flurwänden")],
  "Helle, lebendige Kunst an beiden Seiten lenkt von der Länge ab und bremst das Chi.", ("EI-21",), "65")
R("E-EI-06", ("eingang",), "Alles hat seinen Platz", [],
  [S("schuhschrank", 1, 2, ("seitenwand", "unteres_drittel"), ("im_laufweg",)),
   S("garderobe", 1, 2, ("nahe_tuer",), ("im_laufweg",)), S("fussmatte", 1, 2, ("nahe_tuer",))],
  "Den Flur wie ein Zimmer behandeln: Schuhe, Besen und Müll verschwinden; Fußmatte ohne Logo; Eingang frei.",
  ("EI-07", "EI-11", "EI-17", "EI-20"), "59, 62–63")
R("E-EI-07", ("eingang", "wohnzimmer", "studio"), "Tür direkt in den Wohnraum", [("tuer_in_wohnraum", "==", True)],
  [S("paravent", 1, 2, ("nahe_tuer",), ("im_laufweg",), name="Chi-Bremse")],
  "Öffnet die Wohnungstür direkt in den Wohnraum: Paravent oder Tisch mit Blumen als Puffer, Möbel so stellen, "
  "dass ein kleiner Eingangsbereich entsteht.", ("EI-19",), "62, 66")
R("E-EI-08", ("eingang",), "Langer, gerader Flur", [("verhaeltnis", ">=", A["flur_verhaeltnis"])],
  [S("pendelleuchte", 2, 2, ("raummitte",), name="Statement-Leuchte im Flur")],
  "Ein langer Flur auf die Tür zu bringt rauschendes Chi – Paravent oder mehrere Hängeleuchten bremsen es.",
  ("EI-12",), "62")
R("E-EI-09", ("eingang",), "Treppe gegenüber der Tür", [("erkannt", "enthaelt", "treppe")],
  [S("windspiel", 1, 2, ("durchgang",)),
   S("pendelleuchte", 1, 2, ("raummitte",), name="Statement-Leuchte an der Treppe")],
  "Liegt eine Treppe gegenüber der Tür: Paravent, Statement-Leuchte oder ein Windspiel dämpfen das Chi.",
  ("EI-24", "KS-16"), "66, 176")
R("E-EI-10", ("eingang",), "Glückssymbole", [("symbole", "==", True)],
  [S("fu_hunde", 1, 3, ("nahe_tuer",))],
  "Fu-Hunde paarweise am Eingang (von innen nach außen: Weibchen rechts, Männchen links). Kein Geldfrosch am "
  "Eingang, kein Bagua-Spiegel im Haus.", ("KS-07", "KS-09", "KS-10"), "174–175", ohne=("geldfrosch", "bagua_spiegel"))
R("E-EI-11", ("eingang",), "Wasser im Eingang", [("wasserobjekt", "==", True)],
  [S("zimmerbrunnen", 1, 3, ("seitenwand",), ("im_laufweg",))],
  "Ein Wasserobjekt darf in den Eingang – gut gesichert, damit nichts überläuft; Wasser immer bewegt.",
  ("WA-01",), "185")
R("E-EI-12", ("eingang",), "Keine Kanten über dem Eingang", [], [],
  "Keine offenen Regale, Kanten oder Balken über und um den Eingang.", ("EI-18",), "62", ohne=("wandregal",))

# ---------------------------------------------------------------------- Küche (feste Geräte aus dem Scan)
R("E-KU-01", ("kueche", "studio"), "Holz zwischen Feuer und Wasser", [("herd_spuele_nah", "==", True)],
  [S("pflanze_klein", 1, 2, ("zwischen:herd:spuele",), ("nahe_herd",), name="Pflanze zwischen Herd und Spüle")],
  "Stehen Herd und Spüle/Kühlschrank nebeneinander oder gegenüber, vermittelt Holz (eine Pflanze) – nicht direkt "
  "am Herd.", ("KU-08", "PF-05"), "88, 190", phase="nach_platzierung")
R("E-KU-02", ("kueche",), "Pflanze in der Küche", [("fenster", ">=", 1)],
  [S("pflanze_klein", 1, 3, ("fensternah",), ("nahe_herd",), name="Kräuter/Pflanze am Fenster")],
  "Pflanzen (Holz) mildern die Hitze und vermitteln zwischen Feuer und Wasser.", ("PF-05",), "190")
R("E-KU-03", ("kueche",), "Ordnung sichtbar machen", [],
  [S("obstschale", 1, 2, ("auf:arbeitsflaeche",), name="Obstschale auf der Arbeitsfläche"),
   S("muelleimer_einbau", 1, 2, ("unteres_drittel",))],
  "Arbeitsflächen frei, Geräte verstauen; eine schöne Obstschale darf stehen. Mülleimer versteckt, Messer in die "
  "Schublade, wenig offene Regale.", ("KU-09", "KU-11", "KU-12", "KU-14", "GR-05"), "88–89, 136–137",
  ohne=("messerblock", "wandregal"))
R("E-KU-04", ("kueche",), "Keine Spiegel in der Küche", [],
  [], "Spiegel würden das aggressive Chi verteilen – besonders keiner, der den Herd spiegelt.", ("KU-13", "SP-06"),
  "89, 181", ohne=("spiegel",))
R("E-KU-05", ("kueche",), "Esstisch in der Küche", [("flaeche", ">=", 10), ("funktionen", "enthaelt", "essen")],
  [S("esstisch", 1, 2, ("fern:herd",), ("im_laufweg",)), S("esstuhl", "esstuehle", 2, ("beidseitig:esstisch",), ("tischecke",))],
  "Im Essbereich der Küche keine Polster, eher lässig; die Pendelleuchte gehört über den Tisch.", ("GR-05",), "136")
R("E-KU-06", ("kueche",), "Lange Küche", [("verhaeltnis", ">=", 2.0)],
  [S("pendelleuchte", 1, 2, ("raummitte",), name="breite Pendelleuchte")],
  "In langen Küchen eine breite Pendelleuchte statt einer Reihe kleiner (sonst wirkt es wie ein Waggon).",
  ("KU-21",), "96")
R("E-KU-07", ("kueche",), "Fensterlose Küche", [("fenster", "==", 0)],
  [S("wandleuchte", 2, 2, ("seitenwand",))], "Mehr Seitenlicht; keine Spiegel, auch wenn es verlockt.", ("KU-23",), "96")

# ---------------------------------------------------------------------- Bad (feste Objekte aus dem Scan)
R("E-BA-01", ("bad",), "Spiegel über dem Waschtisch", [("erkannt", "enthaelt", "waschtisch")],
  [S("spiegel", 1, 1, ("ueber:waschtisch", "augenhoehe"), ("spiegelt_wc",)),
   S("wandleuchte", 2, 2, ("beidseitig:spiegel",))],
  "Spiegel ganz und unverzerrt, nie aufs WC gerichtet; Licht von den Seiten neben dem Spiegel statt von oben.",
  ("BA-04", "BA-15", "SP-07"), "126, 131, 182")
R("E-BA-02", ("bad",), "Pflanze nur mit Fenster", [("fenster", ">=", 1)],
  [S("pflanze_klein", 1, 2, ("fensternah",), name="Farn oder feuchtigkeitsliebende Pflanze")],
  "Mit Tageslicht sind Pflanzen im feuchten Bad ideal (Holz + Wasser); ohne Fenster gar keine.", ("BA-08", "PF-06"),
  "126, 190")
R("E-BA-03", ("bad",), "Erde und Holz gleichen Wasser aus", [],
  [S("badematte", 1, 2, ("vor:waschtisch",)), S("hocker_holz", 1, 3, ("neben:badewanne", "neben:dusche"))],
  "Erd- und Holztöne (Naturstein, Holz) balancieren das Wasser; keine Feuerfarben wie Rot.", ("BA-02",), "125")
R("E-BA-04", ("bad",), "Geschlossener Stauraum", [],
  [S("waschtischunterschrank", 1, 2, ("unter:waschtisch",))],
  "Stauraum geschlossen; Einbauschränke in Nischen.", ("BA-17", "EI5-03"), "131", ohne=("wandregal",))
R("E-BA-05", ("bad",), "Fensterloses Bad", [("fenster", "==", 0)],
  [S("duft", 1, 3, ("auf:waschtisch",))],
  "Ohne Fenster: Lüfter, große Spiegel, edle Düfte; Licht an den Wänden neben dem Spiegel.", ("BA-15",), "130–131")
R("E-BA-06", ("bad",), "WC abschirmen", [("wc_von_tuer_sichtbar", "==", True)],
  [S("paravent", 1, 2, ("zwischen:wc:waschtisch",), name="Sichtschutz WC")],
  "Das WC soll von der Tür aus nicht zu sehen sein – im großen Bad eine eigene Nische oder ein Sichtschutz.",
  ("BA-05", "BA-11", "BA-16"), "125, 129, 131", phase="nach_platzierung")

# ---------------------------------------------------------------------- Haustiere
R("E-TI-01", ("wohnzimmer", "studio", "buero"), "Hund", [("haustiere", "enthaelt", "hund")],
  [S("hundebox", 1, 2, ("wand_ohne_fenster",), ("in_linie_tuer",))],
  "Die Box so, dass der Hund sieht, wer zur Tür hereinkommt.", ("GR-10",), "143")
R("E-TI-02", ("wohnzimmer", "studio"), "Katze", [("haustiere", "enthaelt", "katze")],
  [S("kratzbaum", 1, 2, ("nahe:sofa",)), S("futterplatz", 1, 2, ("nahe:esstisch",)),
   S("katzenklo", 1, 2, ("ecke_fern_tuer",), ("nahe_kueche",))],
  "Kratzbaum hoch und nah bei dir mit Blick in den Raum; Futter und Klo getrennt, Klo privat, Futter nahe deinem "
  "Essplatz.", ("GR-10", "GR-11"), "143")
R("E-TI-03", ("wohnzimmer", "buero"), "Vogel, Nager, Fische", [("haustiere", "enthaelt_eins", ("vogel", "nager", "fisch", "reptil"))],
  [S("kaefig", 1, 2, ("wand_ohne_fenster",), ("raummitte", "nahe_eingang"))],
  "Käfige und Becken an eine Wand, im Wohnbereich – nicht in Küche, Bad oder Schlafzimmer, nicht am Eingang.",
  ("GR-09",), "143")


# ====================================================================== Mengenformeln
def _gerade(n: int) -> int:
    return n + (n % 2)


def _sofa_plaetze(f) -> int:
    return 3 if (f["flaeche"] >= 16 and f["laenge"] >= 3.8) else 2


MENGEN = {
    "fenster": lambda f: max(1, int(f["fenster"])),
    "kinder": lambda f: max(1, int(f.get("kinder") or 1)),
    "sessel_sitzkreis": lambda f: max(1, min(1 if f["flaeche"] < 14 else 2 if f["flaeche"] < 22 else 3,
                                             f["personen"] + f["gaeste"] - _sofa_plaetze(f))),
    "esstuehle": lambda f: min(2 if f["flaeche"] < 7 else 4 if f["flaeche"] < 12 else 6 if f["flaeche"] < 18 else 8,
                               max(2, _gerade(f["personen"] + f["gaeste"]))),
    "leuchten": lambda f: 0,                 # wird in plane() aus den eingeplanten Leuchten berechnet
}


# ====================================================================== Auswertung
def _gilt(bed, f) -> bool:
    fakt, op, wert = bed
    if fakt not in f:
        return False
    v = f[fakt]
    if op == "==":
        return v == wert
    if op == "!=":
        return v != wert
    if op in (">=", "<=", ">", "<"):
        return {">=": v >= wert, "<=": v <= wert, ">": v > wert, "<": v < wert}[op]
    if op == "in":
        return v in wert
    if op == "enthaelt":
        return wert in v
    if op == "enthaelt_eins":
        return any(w in v for w in wert)
    raise ValueError(f"Unbekannter Operator {op}")


@dataclass
class Eintrag:
    objekt: str
    name: str
    menge: int
    prio: int
    ort: list
    nicht: list
    regeln: list
    beschreibung: str = ""
    cv: str = ""
    im_katalog: bool = True


@dataclass
class Plan:
    raumtyp: str
    eintraege: list = field(default_factory=list)
    ohne: dict = field(default_factory=dict)          # Objekt -> Regel-IDs
    hinweise: list = field(default_factory=list)
    regeln: list = field(default_factory=list)        # IDs der angewandten Regeln
    weggelassen: list = field(default_factory=list)

    @property
    def anzahl(self) -> int:
        """Stücke ohne Leuchtmittel (die sieht man nicht)."""
        return sum(e.menge for e in self.eintraege if e.objekt != "leuchtmittel")

    def objekte(self) -> set:
        return {e.objekt for e in self.eintraege}

    def text(self) -> str:
        z = [f"Einrichtungsplan {self.raumtyp}: {self.anzahl} Stücke ({len(self.eintraege)} Positionen)"]
        for e in sorted(self.eintraege, key=lambda e: (e.prio, e.name)):
            z.append(f"  [{e.prio}] {e.menge}× {e.name:<32} Ort: {', '.join(e.ort) or '–'}"
                     + (f" | nicht: {', '.join(e.nicht)}" if e.nicht else "") + f"  ({', '.join(e.regeln)})")
        if self.ohne:
            z.append("  NICHT einplanen: " + ", ".join(sorted(self.ohne)))
        if self.weggelassen:
            z.append("  Aus Platzgründen weggelassen: " + ", ".join(self.weggelassen))
        return "\n".join(z)


def vollstaendige_fakten(fakten: dict) -> dict:
    f = dict(STANDARD)
    f.update({k: v for k, v in fakten.items() if v is not None})
    if "breite" in f and "laenge" in f:
        kurz, lang = sorted((f["breite"], f["laenge"]))
        f["breite"], f["laenge"] = kurz, lang
        f.setdefault("flaeche", kurz * lang)
        f.setdefault("verhaeltnis", lang / kurz if kurz else 1.0)
    f.setdefault("flaeche", 12.0)
    f.setdefault("laenge", math.sqrt(f["flaeche"]))
    f.setdefault("breite", f["flaeche"] / f["laenge"])
    f.setdefault("verhaeltnis", f["laenge"] / f["breite"])
    if f.get("raumtyp") == "kinderzimmer" and not f.get("kinder"):
        f["kinder"] = 1
    for k in ("erkannt", "haustiere", "funktionen"):
        f[k] = frozenset(f[k])
    if f.get("raumtyp") == "kueche":                     # eine Küche hat immer eine Arbeitsfläche
        f["erkannt"] = f["erkannt"] | {"arbeitsflaeche"}
    if f["raumtyp"] not in RAUMTYPEN:
        raise ValueError(f"Raumtyp '{f['raumtyp']}' unbekannt – möglich: {', '.join(RAUMTYPEN)}")
    return f


ANKER_WOERTER = ("auf", "ueber", "unter", "neben", "beidseitig", "fussende", "vor", "hinter", "gegenueber",
                 "schraeg_zu", "seitlich", "zwischen", "nahe")


def _anker_pruefen(sammlung: dict, f: dict, plan: "Plan") -> None:
    """Stücke, die NUR an anderen Objekten hängen („auf:sofa“), brauchen diese Objekte im Plan oder im Scan.
    Platzhalter wie @ablage werden durch das vorhandene Objekt ersetzt. Wiederholen, bis nichts mehr wegfällt."""
    while True:
        da = {e.objekt for e in sammlung.values()} | set(f["erkannt"])
        weg = []
        for k, e in sammlung.items():
            neu_ort, anker_da, nur_anker = [], False, True
            for o in e.ort:
                teile = o.split(":")
                if teile[0] not in ANKER_WOERTER or len(teile) == 1:
                    neu_ort.append(o)
                    nur_anker = False
                    continue
                ziele = []
                for teil in teile[1:]:
                    ziele.append(next((x for x in PLATZHALTER[teil] if x in da), None) if teil in PLATZHALTER
                                 else teil)
                if all(z is not None and z in da for z in ziele):
                    aufgeloest = ":".join([teile[0]] + ziele)
                    if aufgeloest not in neu_ort:
                        neu_ort.append(aufgeloest)
                    anker_da = True
            if nur_anker and e.ort and not anker_da:
                weg.append(k)
            else:
                e.ort = neu_ort
        if not weg:
            return
        for k in weg:
            plan.hinweise.append(f"„{sammlung[k].name}“ entfällt – das Möbel, an dem es hängt, fehlt.")
            del sammlung[k]


def plane(fakten: dict, phase: str = "auswahl", max_belegung: Optional[float] = None) -> Plan:
    """Alle passenden Regeln anwenden → vollständiger Einrichtungsplan (ohne Koordinaten).

    phase="auswahl": vor dem Platzieren. phase="nach_platzierung": zusätzlich die Regeln, die Fakten aus dem
    fertigen Grundriss brauchen (sofa_frei, ruecken_zur_tuer …) – dafür diese Fakten mitgeben.
    """
    f = vollstaendige_fakten(fakten)
    phasen = ("auswahl",) if phase == "auswahl" else ("auswahl", "nach_platzierung")
    rt = f["raumtyp"]
    plan = Plan(rt)
    sammlung: dict[str, Eintrag] = {}
    mindest: list[tuple[Stueck, str]] = []
    angewandt: set[str] = set()

    def menge_von(s: Stueck) -> int:
        return int(MENGEN[s.menge](f)) if isinstance(s.menge, str) else int(s.menge)

    # bis zu 3 Durchgänge, damit Regeln mit ("plan", …) auf schon eingeplante Stücke reagieren können
    for _ in range(3):
        f["plan"] = frozenset(e.objekt for e in sammlung.values())
        neu = False
        for r in REGELN:
            if r.id in angewandt or rt not in r.raeume or r.phase not in phasen:
                continue
            if not all(_gilt(b, f) for b in r.wenn):
                continue
            angewandt.add(r.id)
            neu = True
            plan.regeln.append(r.id)
            for o in r.ohne:
                plan.ohne.setdefault(o, []).append(r.id)
            if r.hinweis:
                plan.hinweise.append(f"{r.id}: {r.hinweis}")
            for s in r.dann:
                if s.mindestens:
                    mindest.append((s, r.id))
                    continue
                e = sammlung.get(s.schluessel)
                if e is None:
                    o = OBJEKTE[s.objekt]
                    sammlung[s.schluessel] = Eintrag(s.objekt, s.name or o.name, menge_von(s), s.prio, list(s.ort),
                                                     list(s.nicht), [r.id], o.name, o.cv, o.produkt is not None)
                else:
                    e.menge = max(e.menge, menge_von(s))
                    e.prio = min(e.prio, s.prio)
                    e.ort += [x for x in s.ort if x not in e.ort]
                    e.nicht += [x for x in s.nicht if x not in e.nicht]
                    e.regeln.append(r.id)
        if not neu:
            break

    # Verbote gewinnen
    for k in [k for k, e in sammlung.items() if e.objekt in plan.ohne]:
        del sammlung[k]
    _anker_pruefen(sammlung, f, plan)
    # „mindestens“: Gruppe auffüllen (z. B. drei niedrige Leuchten)
    for s, rid in mindest:
        gruppe = OBJEKTE[s.objekt].gruppe
        vorhanden = sum(e.menge for e in sammlung.values() if OBJEKTE[e.objekt].gruppe == gruppe)
        fehlt = menge_von(s) - vorhanden
        if fehlt > 0 and s.objekt not in plan.ohne:
            o = OBJEKTE[s.objekt]
            schl = f"{s.objekt} (Ecke)"
            sammlung[schl] = Eintrag(s.objekt, o.name.split(" (")[0] + " (Ecke)", fehlt, s.prio, list(s.ort),
                                     list(s.nicht), [rid], o.name, o.cv, o.produkt is not None)
    # Leuchtmittel = Anzahl Leuchten
    for e in sammlung.values():
        if e.objekt == "leuchtmittel":
            e.menge = sum(x.menge for x in sammlung.values()
                          if x.objekt in ("tischleuchte", "stehleuchte", "uplighter", "schreibtischleuchte",
                                          "pendelleuchte", "pendelleuchte_leicht", "wandleuchte"))
    sammlung = {k: e for k, e in sammlung.items() if e.menge > 0}

    # Bodenbelegung begrenzen (Buch OR-04: zu viele Möbel = Unordnung) – unwichtigste Bodenmöbel zuerst raus
    grenze = (max_belegung if max_belegung is not None else ANNAHMEN["max_bodenbelegung"]) * f["flaeche"]

    def boden(e: Eintrag) -> float:
        if e.objekt == "bett" and not (f["paar"] or rt in ("schlafzimmer", "studio") and f["flaeche"] >= 10):
            return 1.9                                       # Einzelbett statt Doppelbett
        return OBJEKTE[e.objekt].boden_m2

    def belegung():
        return sum(boden(e) * e.menge for e in sammlung.values())

    while belegung() > grenze:
        kandidaten = [(e.prio, boden(e) * e.menge, k) for k, e in sammlung.items() if e.prio > 1 and boden(e) > 0]
        if not kandidaten:
            plan.hinweise.append("Der Raum ist für die Pflicht-Möbel sehr knapp (Bodenbelegung über der Grenze).")
            break
        _, _, k = max(kandidaten)
        plan.weggelassen.append(sammlung[k].name)
        abh = [k2 for k2, e2 in sammlung.items()
               if any(o.split(":", 1)[-1] == sammlung[k].objekt for o in e2.ort if o.startswith(("auf:", "unter:")))]
        for k2 in abh:
            plan.weggelassen.append(sammlung[k2].name)
            del sammlung[k2]
        del sammlung[k]

    plan.eintraege = list(sammlung.values())
    return plan


def _tuer_fenster_gegenueber(raum) -> bool:
    gegenueber = {"unten": "oben", "oben": "unten", "links": "rechts", "rechts": "links"}
    for t in raum.tueren:
        for o in raum.fenster:
            if o is not t and gegenueber[t.wand] == o.wand and min(t.bis, o.bis) - max(t.von, o.von) > 0.1:
                return True
    return False


def fakten_aus_raum(raum, bewohner=None, angaben: Optional[dict] = None) -> dict:
    """Fakten aus einem `modell.Raum` (z. B. aus foto3d.py) + optionalen Angaben der Bewohner."""
    f = {"raumtyp": raum.raumtyp, "breite": raum.breite, "laenge": raum.tiefe,
         "deckenhoehe": getattr(raum, "hoehe", 2.5), "fenster": len(raum.fenster), "tueren": len(raum.tueren),
         "balken": bool(getattr(raum, "balken", None)), "dachschraege": getattr(raum, "schraege", None) is not None,
         "tuer_fenster_gegenueber": _tuer_fenster_gegenueber(raum)}
    if bewohner is not None:
        f["paar"] = bool(getattr(bewohner, "paar", False))
        f["personen"] = 2 if f["paar"] else 1
        f["pflanzenfreund"] = bool(getattr(bewohner, "pflanzen_sind_freunde", False))
    f.update(angaben or {})
    return f


# ====================================================================== Export
def als_dict() -> dict:
    return {"quelle": "Cliff Tan, Feng Shui Modern (Bloomsbury 2022) – Seiten der PDF-Ausgabe",
            "annahmen": ANNAHMEN, "fakten": FAKTEN, "standard": {k: (sorted(v) if isinstance(v, frozenset) else v)
                                                                  for k, v in STANDARD.items()},
            "objekte": {k: asdict(v) for k, v in OBJEKTE.items()}, "feste_objekte": FESTE_OBJEKTE,
            "orte": ORTE, "verbote": VERBOTE,
            "regeln": [{**{k: v for k, v in asdict(r).items() if k != "dann"},
                        "wenn": [list(b) for b in r.wenn],
                        "dann": [asdict(s) for s in r.dann]} for r in REGELN]}


def als_json(pfad: str) -> None:
    with open(pfad, "w", encoding="utf-8") as fh:
        json.dump(als_dict(), fh, ensure_ascii=False, indent=1, default=list)


def _bedingung_text(b) -> str:
    fakt, op, wert = b
    if isinstance(wert, (tuple, list)):
        wert = " oder ".join(map(str, wert))
    return {"enthaelt": f"{fakt} enthält {wert}", "enthaelt_eins": f"{fakt} enthält {wert}"}.get(op, f"{fakt} {op} {wert}")


def als_markdown() -> str:
    namen = {"AL": "Alle Räume", "SZ": "Schlaf- und Gästezimmer", "KZ": "Kinderzimmer", "WZ": "Wohnzimmer",
             "EZ": "Esszimmer", "BU": "Büro", "ST": "Studio", "EI": "Eingang und Flur", "KU": "Küche", "BA": "Bad",
             "TI": "Haustiere"}
    z = ["# Einrichtungsregeln (WENN–DANN)", "",
         "Erzeugt aus `fengshui/einrichtungsregeln.py` – dort ändern, dann `python regeln_exportieren.py`.", "",
         "Quelle: Cliff Tan, *Feng Shui Modern* (Bloomsbury 2022). Seiten = PDF-Ausgabe. In eigenen Worten "
         "zusammengefasst; jede Regel verweist auf die Buchregeln in `buchregeln.py`.", "",
         f"**{len(REGELN)} Regeln**, {len(OBJEKTE)} Objektarten, {len(ORTE)} Ortsangaben, {len(VERBOTE)} Verbote. "
         "Prio 1 = muss, 2 = soll, 3 = kann.", "",
         "Eigene Annahmen (Zahlen, die das Buch nicht nennt): " +
         ", ".join(f"`{k}` = {v}" for k, v in ANNAHMEN.items()), ""]
    gruppe = None
    for r in REGELN:
        g = r.id.split("-")[1]
        if g != gruppe:
            gruppe = g
            z += [f"## {namen.get(g, g)}", ""]
        wenn = " UND ".join(_bedingung_text(b) for b in r.wenn) or "immer"
        z.append(f"**{r.id} {r.titel}** · Räume: {', '.join(r.raeume)}" +
                 (" · *nach dem Platzieren*" if r.phase != "auswahl" else ""))
        z.append(f"- WENN {wenn}")
        for s in r.dann:
            o = OBJEKTE[s.objekt]
            menge = s.menge if isinstance(s.menge, int) else f"`{s.menge}`"
            z.append(f"- DANN {'mindestens ' if s.mindestens else ''}{menge}× **{s.name or o.name}** (Prio {s.prio})"
                     + (f" · Ort: {', '.join(s.ort)}" if s.ort else "")
                     + (f" · nicht: {', '.join(s.nicht)}" if s.nicht else ""))
        if r.ohne:
            z.append(f"- NICHT einplanen: {', '.join(r.ohne)}")
        z.append(f"- Warum: {r.warum}  ")
        z.append(f"  Buch: {', '.join(r.buch)} · S. {r.seiten}")
        z.append("")
    z += ["## Objekte", "", "| Schlüssel | Beschreibung | CV-Klasse | Katalog-Typ |", "|---|---|---|---|"]
    z += [f"| `{k}` | {o.name} | {o.cv} | {o.produkt or '**fehlt**'} |" for k, o in OBJEKTE.items()]
    z += ["", "## Orte", ""] + [f"- `{k}` – {v}" for k, v in ORTE.items()]
    z += ["", "## Verbote", ""] + [f"- `{k}` – {v}" for k, v in VERBOTE.items()]
    z += ["", "## Fakten", ""] + [f"- `{k}` – {v}" for k, v in FAKTEN.items()]
    return "\n".join(z) + "\n"
