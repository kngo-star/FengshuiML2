"""
EINRICHTUNGSREGELN – was in einen LEEREN Raum gehört (WENN-DANN, aus dem Buch abgeleitet).

Die 322 Buchregeln in buchregeln.py PRÜFEN, ob eine Einrichtung gut ist. Diese Regeln hier ERZEUGEN eine
Einrichtung: Sie sagen, welche Stücke dazukommen, welche ersetzt werden und wo sie hinsollen – abhängig
davon, was die Kamera im leeren Raum misst.

WENN – nur Merkmale, die ein Raum-Scan eindeutig liefert (foto3d.py → Raum):
    raumtyp, flaeche (m²), kurz/lang (Seiten in m), laengs (lang ÷ kurz), decke (Höhe in m),
    fenster/tueren/oeffnungen (Anzahl), schraege, balken, balkontuer, tuer_fenster_gegenueber
    dazu die Angaben der Bewohner: paar, pflanzen_ok
    Phase "nachher" (nach dem Platzieren, aus dem Grundriss): sofa_frei, bett_fuss_zur_tuer

DANN – Aktionen auf dem Einrichtungsplan:
    neu       Stück(e) dazu (Produkt-ID aus produkte.json, Name im Grundriss, Priorität, Anker)
    ersetze   ein geplantes Stück durch ein anderes Produkt (z. B. großes statt kleines Bild)
    ohne      Möbeltypen aus dem Plan nehmen (z. B. Pflanzen im Raum ohne Fenster)
    orte      Platzierungswunsch für schon geplante Stücke ("fenster", "ecke", "lange_wand" …)
    tipp      Hinweis, wenn sich etwas nicht durch ein Möbel lösen lässt

Jede Regel nennt die Buchregeln (IDs aus buchregeln.py), aus denen sie folgt, und die Seite im PDF.
Die Regeln sind sinngemäß und in eigenen Worten formuliert.

Die Zahlen in den WENN-Teilen (14/15/16/17/18/20 m², Seitenverhältnis 1,4/1,5, Decke 2,40/2,80 m) stehen NICHT im
Buch – es sagt nur „großer Raum“, „langer Raum“, „niedrige Decke“. Sie sind eigene Schwellen für den Code und
lassen sich hier anpassen.

Wichtig – das Buch selbst bremst: Es warnt davor, Wände und Regale nur „zum Füllen“ zu bestücken (KS-01),
nennt zu viele Möbel Unordnung und rät in kleinen Räumen zu WENIGEN, GRÖSSEREN Stücken (WZ-21). Darum wächst
die Einrichtung hier mit der Raumgröße und mit dem, was der Raum braucht (Licht in den Ecken, Halt für das
Sofa, Zonen in großen Räumen) – nicht mit Deko um ihrer selbst willen.

Benutzt von einrichten.py; exportiert nach regelbasis.md/.json (regeln_exportieren.py).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Optional

from . import geometrie as g
from .modell import VEKTOR_WAND, Bewohner, Layout, Raum

WOHNEN = ("wohnzimmer", "studio")
SCHLAFEN = ("schlafzimmer", "gaestezimmer")
ALLE_RAEUME = ("schlafzimmer", "gaestezimmer", "kinderzimmer", "wohnzimmer", "esszimmer", "buero", "studio")

# Platzierungswünsche (Feld `ort`), werden als weiche Kosten beim Platzieren berücksichtigt:
ORTE = {
    "fenster": "nahe an einem Fenster",
    "ecke": "in einer Raumecke",
    "lange_wand": "an einer der langen Wände",
    "stirnwand": "an einer der kurzen Wände (Stirnseite)",
    "gegenueber_tuer": "an der Wand gegenüber der Tür (erster Blick beim Eintreten)",
    "wand_niedrig": "an der niedrigen Seite der Dachschräge",
    "hinter:NAME": "hinter der Person am Möbel NAME",
}


@dataclass(frozen=True)
class Neu:
    """Ein Stück, das eine Regel in den Plan aufnimmt."""
    pid: str                         # Produkt-ID aus produkte.json
    name: str                        # Name im Grundriss (eindeutig)
    prio: int = 3                    # 1 muss, 2 soll, 3 schön zu haben (wird bei Platzmangel zuerst weggelassen)
    gehoert_zu: Optional[str] = None  # Anker: steht neben/auf/vor/hinter diesem Möbel
    seite: Optional[str] = None      # "links" | "rechts" | "vorne" | "hinten" | "auf" | "auf_rand" | "unter"
    abstand: float = 0.05
    ort: Optional[str] = None        # Platzierungswunsch, siehe ORTE
    zusammen: Optional[str] = None   # wird nur zusammen mit diesem Stück weggelassen (z. B. Stuhlpaar)


@dataclass(frozen=True)
class EinrichtungsRegel:
    id: str
    thema: str
    raeume: tuple[str, ...]
    wenn: tuple[tuple[str, str, Any], ...]        # (Merkmal, Operator, Wert) – alle müssen zutreffen
    wenn_text: str
    dann_text: str
    warum: str
    buch: tuple[str, ...]                         # Buchregel-IDs (buchregeln.py)
    seite: str                                    # Fundstelle im PDF
    neu: tuple[Neu, ...] = ()
    ersetze: tuple[tuple[str, str], ...] = ()     # (Name im Plan, neue Produkt-ID)
    ohne: tuple[str, ...] = ()                    # Möbeltypen, die aus dem Plan genommen werden
    orte: tuple[tuple[str, str], ...] = ()        # (Name im Plan, Platzierungswunsch)
    braucht: tuple[str, ...] = ()                 # diese Namen müssen im Plan stehen
    tipp: str = ""
    phase: str = "vorher"                         # "vorher" (aus dem Scan) | "nachher" (aus dem Grundriss)

    def gilt_fuer(self, raumtyp: str) -> bool:
        return raumtyp in self.raeume

    @property
    def wenn_maschine(self) -> str:
        teile = [f"raumtyp in {list(self.raeume)}"] + [f"{m} {op} {w!r}" for m, op, w in self.wenn]
        teile += [f"Plan enthält {n!r}" for n in self.braucht]
        return " UND ".join(teile)


def _r(id, thema, raeume, wenn, wenn_text, dann_text, warum, buch, seite, **kw) -> EinrichtungsRegel:
    return EinrichtungsRegel(id, thema, tuple(raeume), tuple(wenn), wenn_text, dann_text, warum, tuple(buch),
                             seite, **{k: tuple(v) if isinstance(v, list) else v for k, v in kw.items()})


# =====================================================================================================
# DIE REGELN  (Reihenfolge zählt: spätere Regeln können frühere überschreiben, z. B. Deckenhöhe → Bildformat)
# =====================================================================================================
EINRICHTUNGSREGELN: list[EinrichtungsRegel] = [
    # ------------------------------------------------------------------ Licht
    _r("ER-L01", "Drei von vier Ecken beleuchten", ("wohnzimmer", "esszimmer", "studio"),
       [("flaeche", ">=", 14)],
       "der Raum ist 14 m² oder größer",
       "eine zweite Stehleuchte in eine Ecke stellen – zusammen mit Tisch- und Stehleuchte sind dann drei Ecken "
       "beleuchtet, eine bleibt bewusst im Schatten",
       "Mehrere niedrige Lichtquellen geben Tiefe; drei beleuchtete Ecken und eine dunkle halten Yin und Yang "
       "im Gleichgewicht.",
       ["LI-05", "LI-04", "WZ-19"], "PDF-S. 160",
       neu=[Neu("stehleuchte", "Stehleuchte 2", 3, ort="ecke")], orte=[("Stehleuchte", "ecke")]),
    _r("ER-L02", "Stehleuchte in die Ecke", ("schlafzimmer", "gaestezimmer", "kinderzimmer", "buero"),
       [],
       "im Plan steht eine Steh- oder Deckenfluter-Leuchte",
       "die Stehleuchte in eine Raumecke stellen",
       "Stehleuchten gehören in Ecken – dort heben sie das Licht und lassen die Mitte ruhig.",
       ["LI-05"], "PDF-S. 160",
       orte=[("Stehleuchte", "ecke"), ("Deckenfluter", "ecke")]),
    _r("ER-L03", "Licht vor dem Fenster", ("wohnzimmer", "esszimmer", "studio"),
       [("fenster", ">=", 1)],
       "der Raum hat mindestens ein Fenster",
       "die erste Stehleuchte nahe ans Fenster stellen",
       "Am Fenster kommt tagsüber das Licht her – abends wirkt eine Lampe dort am natürlichsten.",
       ["LI-06"], "PDF-S. 160",
       orte=[("Stehleuchte", "fenster")]),
    _r("ER-L04", "Niedrige Decke: Licht nach oben", ALLE_RAEUME,
       [("decke", "<", 2.4)],
       "die Decke ist niedriger als 2,40 m",
       "einen Deckenfluter (Uplighter) in eine Ecke stellen",
       "Stehleuchten und Uplighter lassen niedrige Decken höher wirken.",
       ["LI-11", "KS-19"], "PDF-S. 160, 163",
       neu=[Neu("stehleuchte-uplight", "Deckenfluter", 2, ort="ecke")]),
    _r("ER-L05", "Kein Fenster: Uplighter statt Pflanzen", ALLE_RAEUME,
       [("fenster", "==", 0)],
       "der Raum hat kein Fenster",
       "Pflanzen weglassen (sie würden eingehen), stattdessen einen Deckenfluter, der Licht an die Wände wirft, "
       "und eine volle Obstschale als Zeichen von Leben",
       "Ohne Tageslicht sterben Pflanzen; Kunstpflanzen lehnt das Buch ab. Weiches Licht an den Wänden ersetzt das "
       "fehlende Fenster besser als eine einzelne Deckenlampe.",
       ["LI-11", "PF-06", "PF-10", "BA-08"], "PDF-S. 163, 193–194",
       ohne=["pflanze"], neu=[Neu("stehleuchte-uplight", "Deckenfluter", 2, ort="ecke"),
                              Neu("obstschale", "Obstschale", 3)]),
    _r("ER-L06", "Dachschräge: Licht an die niedrige Seite", ALLE_RAEUME,
       [("schraege", "==", True)],
       "der Raum hat eine Dachschräge",
       "eine Stehleuchte an die niedrige Seite der Schräge stellen",
       "Licht unter dem niedrigen Ende ‚hebt‘ die drückende Decke optisch an.",
       ["LI-06", "WZ-11", "SZ-34"], "PDF-S. 70, 160",
       neu=[Neu("stehleuchte", "Leuchte Schräge", 3, ort="wand_niedrig")]),
    _r("ER-L07", "Arbeitsleuchte auf dem Schreibtisch", ("buero",),
       [],
       "im Büro steht ein Schreibtisch",
       "eine Schreibtischleuchte auf den Tisch stellen",
       "Im Büro soll das Licht gleichmäßig und hell sein; gerichtete Arbeitsleuchten gehören auf Arbeitstische "
       "(nicht ins Schlafzimmer).",
       ["BU-08", "LI-04"], "PDF-S. 99, 162–163",
       braucht=["Schreibtisch"], neu=[Neu("schreibtischleuchte", "Schreibtischleuchte", 2, "Schreibtisch", "auf_rand")]),

    # ------------------------------------------------------------------ Wohnzimmer
    _r("ER-W01", "Beistelltisch neben dem Sofa", WOHNEN,
       [],
       "im Plan steht ein Sofa",
       "einen runden Beistelltisch rechts neben das Sofa stellen",
       "Beistelltische lassen das Sofa breiter und großzügiger wirken und geben den Sitzenden seitlichen Halt "
       "(Drache und Tiger).",
       ["WZ-15", "GL-16"], "PDF-S. 71",
       braucht=["Sofa"], neu=[Neu("beistelltisch-rund", "Beistelltisch", 2, "Sofa", "rechts", 0.05)]),
    _r("ER-W02", "Großes Wohnzimmer: Beistelltische auf beiden Seiten", ("wohnzimmer",),
       [("flaeche", ">=", 18)],
       "das Wohnzimmer ist 18 m² oder größer",
       "einen zweiten Beistelltisch links neben das Sofa stellen",
       "Links und rechts gleich viel Halt – das Sofa wirkt im großen Raum nicht verloren.",
       ["WZ-15", "GL-16"], "PDF-S. 71",
       braucht=["Sofa"], neu=[Neu("beistelltisch-rund", "Beistelltisch links", 3, "Sofa", "links", 0.05)]),
    _r("ER-W03", "Genug Sitzplätze für Bewohner und Gäste", ("wohnzimmer",),
       [("paar", "==", True), ("flaeche", ">=", 14)],
       "zwei Personen wohnen hier und der Raum ist 14 m² oder größer",
       "einen zweiten Sessel zum Sitzkreis stellen",
       "Im Wohnzimmer ist jeder willkommen: Es braucht Plätze für alle Bewohner UND Gäste; Sessel schauen zum Sofa.",
       ["WZ-03", "WZ-12", "WZ-02"], "PDF-S. 68, 71",
       neu=[Neu("sessel", "Sessel 2", 2)]),
    _r("ER-W04", "Leseecke: Licht am Sessel", ("wohnzimmer",),
       [("flaeche", ">=", 18)],
       "das Wohnzimmer ist 18 m² oder größer",
       "neben den Sessel eine Leseleuchte stellen",
       "Gerichtetes Licht gehört an Plätze, an denen man liest – als Stehleuchte direkt neben dem Sessel.",
       ["WZ-23", "LI-04"], "PDF-S. 75, 163",
       braucht=["Sessel"], neu=[Neu("stehleuchte", "Leseleuchte", 3, "Sessel", "links", 0.05)]),
    _r("ER-W05", "Vase mit Blumen auf das Sideboard", ("wohnzimmer", "esszimmer"),
       [],
       "im Plan steht ein Sideboard",
       "eine Vase mit frischen Blumen auf das Sideboard stellen",
       "Vasen gehören auf Tische und Sideboards – und sind immer gefüllt; Tische und Sideboards sind nie leer.",
       ["KS-06", "EZ-08"], "PDF-S. 78, 173",
       braucht=["Sideboard"], neu=[Neu("vase-blumen", "Vase mit Blumen", 3, "Sideboard", "auf")]),
    _r("ER-W06", "Kissen und Plaid aufs Sofa", WOHNEN,
       [],
       "im Plan steht ein Sofa",
       "zwei Kissen und ein Plaid in einer Akzentfarbe aufs Sofa legen",
       "Wer sich an farbige Wände nicht traut, bringt Farbe über Objekte und Decken ins Zimmer – mit Zurückhaltung.",
       ["KS-20"], "PDF-S. 178",
       braucht=["Sofa"], neu=[Neu("kissen-plaid", "Kissen und Plaid", 3, "Sofa")]),
    _r("ER-W07", "Familienfotos auf den Beistelltisch", ("wohnzimmer",),
       [],
       "im Plan steht ein Beistelltisch",
       "gerahmte Familienfotos auf den Beistelltisch stellen (nicht hoch an die Wand)",
       "Fotos von Menschen, die man liebt, stehen nah bei einem – als säßen sie mit am Tisch.",
       ["KS-03"], "PDF-S. 172",
       braucht=["Beistelltisch"], neu=[Neu("bilderrahmen", "Bilderrahmen", 3, "Beistelltisch", "auf")]),
    _r("ER-W08", "Großes Wohnzimmer: großes Bild über dem Sideboard", ("wohnzimmer",),
       [("flaeche", ">=", 16)],
       "das Wohnzimmer ist 16 m² oder größer",
       "statt des kleinen ein großes Bild aufhängen, mittig über einem niedrigen Möbel",
       "Große Bilder hängen mittig über niedrigen Möbeln; ein großes Bild gibt mehr Weite als viele kleine.",
       ["KS-18", "KS-19", "WZ-18"], "PDF-S. 71, 177",
       ersetze=[("Bild", "bild-gross")]),
    _r("ER-W09", "Kleines Wohnzimmer: wenige, große Stücke", ("wohnzimmer",),
       [("flaeche", "<", 12)],
       "das Wohnzimmer ist kleiner als 12 m²",
       "ein großes Bild statt eines kleinen; keine zusätzlichen Kleinmöbel",
       "Ein kleiner Raum ist gemütlich: lieber wenige, große Stücke und Größe über Kunst und Licht, die keinen "
       "Boden brauchen.",
       ["WZ-21"], "PDF-S. 72",
       ersetze=[("Bild", "bild-gross")]),
    _r("ER-W10", "Langes Wohnzimmer: Kunst an die Längswand, Licht ans Ende", ("wohnzimmer",),
       [("laengs", ">=", 1.5)],
       "der Raum ist mindestens anderthalbmal so lang wie breit",
       "Bild und Spiegel an eine lange Wand, die zweite Stehleuchte an die Stirnseite",
       "Kunst an den Längswänden wirkt wie ein Fenster und macht den Raum breiter; ein Spiegel am Ende würde das "
       "Chi beschleunigen; Licht am Ende holt den Raum nach vorne.",
       ["WZ-22", "LI-06"], "PDF-S. 73, 160",
       orte=[("Bild", "lange_wand"), ("Spiegel", "lange_wand"), ("Stehleuchte 2", "stirnwand")]),
    _r("ER-W11", "Viele Türen und Fenster: starke Mitte", ("wohnzimmer",),
       [("oeffnungen", ">=", 4)],
       "der Raum hat vier oder mehr Türen und Fenster",
       "einen größeren runden Couchtisch (100 cm) als Mittelpunkt",
       "Viele Öffnungen ziehen den Blick weg – ein großer Couchtisch verankert die Sitzgruppe.",
       ["WZ-24", "WZ-14"], "PDF-S. 71, 75",
       ersetze=[("Couchtisch", "couchtisch-rund-100")]),
    _r("ER-W12", "Pflanzen als Gruppe ans Fenster", ("wohnzimmer", "esszimmer", "buero", "studio"),
       [("fenster", ">=", 1)],
       "der Raum hat ein Fenster",
       "die Pflanzen als Gruppe nahe ans Fenster stellen (nicht im Raum verteilen)",
       "Pflanzen brauchen Licht und wirken als Gruppe stärker; am Fenster mildern sie grelles Licht.",
       ["PF-04", "BU-10", "PF-02"], "PDF-S. 99, 189–190",
       orte=[("Monstera", "fenster")]),
    _r("ER-W13", "Mehrere Fenster: dritte Pflanze in die Gruppe", ("wohnzimmer", "buero"),
       [("fenster", ">=", 2), ("flaeche", ">=", 16)],
       "zwei oder mehr Fenster und mindestens 16 m²",
       "einen Farn zur Pflanzengruppe stellen",
       "Volle, weiche, grüne Pflanzen sind die besten; Farne zeigen, dass das Zuhause fruchtbar ist.",
       ["PF-04", "PF-07"], "PDF-S. 190",
       braucht=["Monstera"], neu=[Neu("pflanze-farn", "Farn", 3, "Monstera", "links", 0.1)]),
    _r("ER-W14", "Frei stehendes Sofa: Konsole dahinter", WOHNEN,
       [("sofa_frei", "==", True)],
       "das Sofa steht nach dem Platzieren nicht mit dem Rücken an einer Wand",
       "eine niedrige Konsole direkt hinter das Sofa stellen",
       "Ohne Wand fehlt der Schildkröte der Rückhalt; eine niedrige Konsole gibt ihn zurück.",
       ["WZ-10", "GL-14"], "PDF-S. 70",
       braucht=["Sofa"], neu=[Neu("konsole-schmal", "Konsole", 2, "Sofa", "hinten", 0.05)], phase="nachher"),

    # ------------------------------------------------------------------ Esszimmer
    _r("ER-E01", "Großer Tisch: sechs Stühle", ("esszimmer",),
       [("flaeche", ">=", 16), ("kurz", ">=", 3.6)],
       "das Esszimmer ist 16 m² oder größer und mindestens 3,60 m breit (großer runder Tisch)",
       "zwei weitere gleiche Stühle – insgesamt sechs, immer eine gerade Zahl",
       "Der Tisch passt zur Zahl der Gäste – zu große, immer leere Tische bringen Ungleichgewicht; die Stuhlzahl "
       "ist gerade, alle Stühle gleich.",
       ["EZ-16", "EZ-15", "EZ-03"], "PDF-S. 80–81",
       braucht=["Esstisch"],
       neu=[Neu("stuhl-ess", "Stuhl 5", 2, "Esstisch", zusammen="Stuhl 6"),
            Neu("stuhl-ess", "Stuhl 6", 2, "Esstisch", zusammen="Stuhl 5")]),
    _r("ER-E02", "Langes Esszimmer: Konsole an die Stirnseite", ("esszimmer",),
       [("laengs", ">=", 1.4)],
       "der Raum ist mindestens 1,4-mal so lang wie breit",
       "eine Konsole an eine Stirnwand, Spiegel und Bild an die Längswände",
       "Im langen Esszimmer bleibt an den Enden Platz für Konsolen; Spiegel und Kunst an den Längswänden machen ihn "
       "breiter, Spiegel an den Enden würden das Chi beschleunigen.",
       ["EZ-21", "EZ-19"], "PDF-S. 84",
       neu=[Neu("konsole-schmal", "Konsole", 3, ort="stirnwand")],
       orte=[("Spiegel", "lange_wand"), ("Bild", "lange_wand")]),
    _r("ER-E03", "Kleines Esszimmer: großes Bild", ("esszimmer",),
       [("flaeche", "<", 12)],
       "das Esszimmer ist kleiner als 12 m²",
       "ein großes statt eines kleinen Bildes",
       "Im kleinen Esszimmer nicht alles klein machen: ein großes Kunstwerk lässt den Raum größer wirken.",
       ["EZ-20", "KS-19"], "PDF-S. 82",
       ersetze=[("Bild", "bild-gross")]),
    _r("ER-E04", "Pflanzen machen die Ecken weich", ("esszimmer", "wohnzimmer"),
       [("flaeche", ">=", 14), ("fenster", ">=", 1)],
       "der Raum ist 14 m² oder größer und hat ein Fenster",
       "eine zweite große Pflanze in eine freie Ecke",
       "Leere Ecken werden mit Möbeln gefüllt oder mit Pflanzen weich gemacht; Pflanzen bringen Yang-Energie.",
       ["PF-02"], "PDF-S. 70, 79, 189",
       neu=[Neu("pflanze-monstera", "Pflanze Ecke", 3, ort="ecke")]),
    _r("ER-E05", "Blickfang gegenüber der Tür", ("wohnzimmer", "esszimmer"),
       [("laengs", "<", 1.5), ("tueren", ">=", 1)],
       "der Raum ist nicht lang und schmal und hat eine Tür",
       "das Bild an die Wand gegenüber der Tür hängen",
       "Ein Raum muss vor allem von einem Punkt aus gut aussehen: vom Eingang. Ein Blickfang dort zieht hinein.",
       ["EI5-01", "EI5-02", "EI-21"], "PDF-S. 65, 148",
       orte=[("Bild", "gegenueber_tuer")]),

    # ------------------------------------------------------------------ Schlafzimmer
    _r("ER-S01", "Großes Schlafzimmer: Bank am Fußende", SCHLAFEN,
       [("flaeche", ">=", 15)],
       "das Schlafzimmer ist 15 m² oder größer",
       "eine gepolsterte Bank ans Fußende des Bettes",
       "Ein großes Schlafzimmer wirkt schutzlos; eine Bank am Fußende schützt den Bereich um das Bett.",
       ["SZ-06"], "PDF-S. 108",
       braucht=["Bett"], neu=[Neu("bank-bett", "Bank", 3, "Bett", "vorne", 0.08)]),
    _r("ER-S02", "Fußende zur Tür: Bank davor", SCHLAFEN + ("studio",),
       [("bett_fuss_zur_tuer", "==", True)],
       "das Fußende zeigt nach dem Platzieren direkt zur Tür",
       "ein schweres Möbel – eine Bank – ans Fußende stellen",
       "Die Füße sollen nicht in Linie zur Tür zeigen; geht es nicht anders, schützt ein schweres Möbel am Fußende.",
       ["SZ-28"], "PDF-S. 110",
       braucht=["Bett"], neu=[Neu("bank-bett", "Bank", 2, "Bett", "vorne", 0.08)], phase="nachher"),
    _r("ER-S03", "Großes Schlafzimmer: Sitzecke als zweite Zone", ("schlafzimmer",),
       [("flaeche", ">=", 17)],
       "das Schlafzimmer ist 17 m² oder größer",
       "eine Sitzecke: Sessel mit Beistelltisch in eine Ecke",
       "Große Schlafzimmer in Zonen gliedern – Schlafen und Sitzen; ein Sessel lenkt zudem das Chi vom Bett ab.",
       ["SZ-06", "GL-13"], "PDF-S. 108, 112",
       neu=[Neu("sessel", "Sessel", 3, ort="ecke"),
            Neu("beistelltisch-rund", "Beistelltisch", 3, "Sessel", "rechts", 0.05)]),
    _r("ER-S04", "Langes Schlafzimmer: Kunst an die Längswand", SCHLAFEN + ("kinderzimmer",),
       [("laengs", ">=", 1.5)],
       "das Zimmer ist mindestens anderthalbmal so lang wie breit",
       "das Bild an eine lange Wand und ein zweites leichtes Bild dazu – keine Spiegel",
       "Kunst an den Längswänden macht den Raum breiter; Spiegel stören im Schlafzimmer die Ruhe.",
       ["SZ-48", "KS-19"], "PDF-S. 118",
       orte=[("Bild", "lange_wand")], neu=[Neu("bild-landschaft", "Bild 2", 3, ort="lange_wand")]),
    _r("ER-S05", "Schlafzimmer ohne Fenster", SCHLAFEN + ("kinderzimmer",),
       [("fenster", "==", 0)],
       "der Scan findet im Schlafzimmer kein Fenster",
       "Hinweis: laut Buch nie einen fensterlosen Raum zum Schlafen nutzen",
       "Ein Schlafzimmer braucht Tür und Fenster für einen gesunden Chi-Fluss – wo keine Pflanze leben könnte, "
       "soll man nicht schlafen.",
       ["SZ-07"], "PDF-S. 108",
       tipp="Im Foto wurde kein Fenster gefunden. Das Buch rät, einen Raum ohne Fenster nicht als Schlafzimmer zu "
            "nutzen – falls doch eines da ist: so fotografieren, dass es im Bild ist."),

    # ------------------------------------------------------------------ Büro
    _r("ER-B01", "Regal hinter dem Arbeitsplatz", ("buero",),
       [],
       "im Büro stehen Schreibtisch und Regal",
       "das Regal hinter die Person am Schreibtisch stellen, in Reichweite",
       "Nachschlagewerke hinter dir geben Rückhalt (Wissen, Mentoren); vor dir bleibt es frei für klare Gedanken.",
       ["BU-19"], "PDF-S. 101, 106",
       braucht=["Regal", "Schreibtisch"], orte=[("Regal", "hinter:Schreibtisch")]),
    _r("ER-B02", "Wanduhr ins Arbeitszimmer", ("buero",),
       [],
       "der Raum ist ein Büro",
       "eine runde Wanduhr aufhängen",
       "Uhren gehören dorthin, wo Präzision und ein Gefühl für Zeit gewollt sind – ins Büro, nicht ins Ess- oder "
       "Schlafzimmer.",
       ["KS-02"], "PDF-S. 170",
       neu=[Neu("wanduhr", "Wanduhr", 3)]),
    _r("ER-B03", "Familienfoto seitlich am Arbeitsplatz", ("buero",),
       [],
       "im Büro steht ein Schreibtisch",
       "ein gerahmtes Foto der Familie auf den Schreibtisch, seitlich",
       "Ein Bild dessen, wofür man arbeitet, gehört neben einen – es erinnert an das Warum.",
       ["KS-03"], "PDF-S. 101, 172",
       braucht=["Schreibtisch"], neu=[Neu("bilderrahmen", "Bilderrahmen", 3, "Schreibtisch", "auf")]),
    _r("ER-B04", "Leseplatz im Büro", ("buero",),
       [("flaeche", ">=", 12)],
       "im Büro steht ein Lesesessel (ab 12 m²)",
       "eine Leseleuchte neben den Sessel",
       "Gerichtetes Licht gehört an Arbeits- und Leseplätze, als Stehleuchte direkt neben den Sessel.",
       ["BU-21", "LI-04"], "PDF-S. 102, 163",
       braucht=["Lesesessel"], neu=[Neu("stehleuchte", "Leseleuchte", 3, "Lesesessel", "links", 0.05)]),

    # ------------------------------------------------------------------ Kinderzimmer
    _r("ER-K01", "Kinderzimmer: fröhlich und lebendig", ("kinderzimmer",),
       [],
       "der Raum ist ein Kinderzimmer",
       "ein fröhliches, farbiges Bild statt einer ruhigen Landschaft; ein Mobile",
       "Das Kinderzimmer ist energiereicher und darf mehr Yang haben; Mobiles bewegen sich sanft und beruhigen.",
       ["SZ-55", "KS-15"], "PDF-S. 122, 176",
       ersetze=[("Bild", "bild-froehlich")], neu=[Neu("mobile", "Mobile", 3)]),
    _r("ER-K02", "Kinderzimmer: Pflanze ans Fenster", ("kinderzimmer",),
       [("fenster", ">=", 1)],
       "das Kinderzimmer hat ein Fenster",
       "die Pflanze nahe ans Fenster stellen",
       "Pflanzen sind im Kinderzimmer gut – am Fenster bekommen sie Licht.",
       ["SZ-55", "PF-04"], "PDF-S. 122, 190",
       orte=[("Geldbaum", "fenster")]),

    # ------------------------------------------------------------------ Studio
    _r("ER-T01", "Studio: Konsole trennt Schlafen und Wohnen", ("studio",),
       [("flaeche", ">=", 20)],
       "das Studio ist 20 m² oder größer",
       "eine niedrige Konsole hinter das Sofa – sie trennt den Wohn- vom Schlafbereich",
       "Ein geteilter Raum soll nur geteilt WIRKEN: Jede Funktion bekommt ihren Bereich; der Wohnbereich puffert "
       "zum Schlafbereich, niedrige Möbel trennen die Zonen.",
       ["GR-01", "GR-03", "GR-08"], "PDF-S. 133, 140–141",
       braucht=["Sofa"], neu=[Neu("konsole-schmal", "Konsole", 3, "Sofa", "hinten", 0.05)]),
    _r("ER-T02", "Bank am Fenster", ("studio", "wohnzimmer"),
       [("fenster", ">=", 1), ("flaeche", ">=", 20), ("balkontuer", "==", False)],
       "der Raum hat ein Fenster, keinen Balkon und ist 20 m² oder größer",
       "eine Bank unter oder neben das Fenster",
       "Ohne Außenbereich verbindet ein Sitzplatz am Fenster mit draußen – man kann hinein- oder hinausschauen.",
       ["GB-06"], "PDF-S. 198",
       neu=[Neu("bank-bett", "Fensterbank", 3, ort="fenster")]),

    # ------------------------------------------------------------------ Raumhöhe und Öffnungen (alle Räume)
    _r("ER-A01", "Hohe Decke: großes Bild", ("wohnzimmer", "esszimmer", "buero", "studio"),
       [("decke", ">=", 2.8)],
       "die Decke ist 2,80 m oder höher",
       "ein großes Bild statt eines kleinen",
       "Hohe Räume füllt man mit großer Kunst und Hängeleuchten, nicht mit kleinen Dingen.",
       ["KS-19", "KS-18"], "PDF-S. 171",
       ersetze=[("Bild", "bild-gross")]),
    _r("ER-A02", "Niedrige Decke: Bild im Hochformat", ALLE_RAEUME,
       [("decke", "<", 2.4)],
       "die Decke ist niedriger als 2,40 m",
       "ein schmales Bild im Hochformat statt im Querformat",
       "Hochformatige Bilder lassen die Decke höher wirken (Holz-Element); niedrige Möbel helfen zusätzlich.",
       ["KS-19"], "PDF-S. 171, 177",
       ersetze=[("Bild", "bild-hoch")]),
    _r("ER-A03", "Viele Fenster: Windspiel", ("wohnzimmer", "esszimmer", "studio"),
       [("fenster", ">=", 3)],
       "der Raum hat drei oder mehr Fenster",
       "ein hohles Windspiel in die Nähe der Fenster hängen (nie über Bett oder Schreibtisch)",
       "Windspiele bremsen und verteilen das Chi dort, wo zu viele Fenster sind.",
       ["KS-16"], "PDF-S. 176",
       neu=[Neu("windspiel", "Windspiel", 3)]),
    _r("ER-A04", "Tür gegenüber dem Fenster: Chi bremsen", ("wohnzimmer", "esszimmer", "studio", "buero"),
       [("tuer_fenster_gegenueber", "==", True)],
       "eine Tür liegt genau gegenüber einem Fenster",
       "Hinweis: den direkten Weg Tür → Fenster mit einer Pflanze oder einem Tisch mit Blumen brechen, ohne den "
       "Durchgang zu versperren",
       "Liegen Ein- und Ausgang in einer Linie, schießt das Chi durch den Raum, ohne ihn zu füllen.",
       ["GL-09", "EI-19", "AN-06"], "PDF-S. 24, 62",
       tipp="Tür und Fenster liegen sich genau gegenüber – das Chi schießt durch. Eine Pflanze oder ein kleiner Tisch "
            "mit Blumen seitlich in dieser Linie bremst es (den Weg frei lassen)."),
]


# =====================================================================================================
# MERKMALE – was der Scan liefert
# =====================================================================================================
def _gegenueber(raum: Raum) -> bool:
    for t in raum.tueren:
        for f in raum.fenster:
            if f is t or g.GEGENUEBER[t.wand] != f.wand:
                continue
            if min(t.bis, f.bis) - max(t.von, f.von) > 0.1:
                return True
    return False


def merkmale(raum: Raum, bewohner: Optional[Bewohner] = None) -> dict[str, Any]:
    """Alle Merkmale, die die WENN-Teile benutzen – nur aus dem vermessenen Raum und den Bewohner-Angaben."""
    bewohner = bewohner or Bewohner()
    kurz, lang = sorted((raum.breite, raum.tiefe))
    return {
        "raumtyp": raum.raumtyp,
        "flaeche": raum.breite * raum.tiefe,
        "kurz": kurz,
        "lang": lang,
        "laengs": lang / kurz if kurz > 0 else 1.0,
        "decke": raum.hoehe,
        "fenster": len(raum.fenster),
        "tueren": len(raum.tueren),
        "oeffnungen": len(raum.fenster) + len([t for t in raum.tueren if not t.ist_fenster]),
        "schraege": raum.schraege is not None,
        "balken": bool(raum.balken),
        "balkontuer": any(o.typ == "balkontuer" for o in raum.oeffnungen),
        "tuer_fenster_gegenueber": _gegenueber(raum),
        "paar": bewohner.paar,
        "pflanzen_ok": bewohner.pflanzen_sind_freunde,
    }


def merkmale_nachher(layout: Layout) -> dict[str, Any]:
    """Merkmale aus dem fertigen Grundriss (Phase 'nachher')."""
    raum = layout.raum
    m = merkmale(raum, layout.bewohner)
    m["sofa_frei"] = any(g.rueckenabstand(s, raum) > 0.15 for s in layout.finde("sofa") if not s.fest)
    m["bett_fuss_zur_tuer"] = any(g.schaut_zur_oeffnung(b, t) for b in layout.finde("bett") if not b.fest
                                  for t in raum.tueren)
    return m


_OPS = {"==": lambda a, b: a == b, "!=": lambda a, b: a != b, ">=": lambda a, b: a >= b,
        "<=": lambda a, b: a <= b, ">": lambda a, b: a > b, "<": lambda a, b: a < b,
        "in": lambda a, b: a in b}


def trifft_zu(regel: EinrichtungsRegel, mm: dict[str, Any]) -> bool:
    if not regel.gilt_fuer(mm["raumtyp"]):
        return False
    return all(_OPS[op](mm[k], w) for k, op, w in regel.wenn)


# =====================================================================================================
# ANWENDEN – auf einen Plan aus Einträgen mit .pid, .name, .gehoert_zu (z. B. einrichten.Wunsch)
# =====================================================================================================
@dataclass
class Anwendung:
    neu: list[Neu] = field(default_factory=list)            # aufzunehmende Stücke
    ersetzt: dict[str, str] = field(default_factory=dict)   # Name -> neue Produkt-ID
    ohne_namen: set[str] = field(default_factory=set)       # aus dem Plan zu nehmen
    orte: dict[str, str] = field(default_factory=dict)      # Name -> Platzierungswunsch
    tipps: list[str] = field(default_factory=list)
    regeln: list[str] = field(default_factory=list)         # IDs der Regeln, die gegriffen haben


def anwenden(plan: list, mm: dict[str, Any], produkte: dict, phase: str = "vorher") -> Anwendung:
    """Wendet alle Regeln der Phase auf den Plan an und liefert die Änderungen (der Plan selbst bleibt unverändert).

    plan: Einträge mit .pid, .name, .gehoert_zu; mm: Merkmale (merkmale() bzw. merkmale_nachher()).
    """
    a = Anwendung()
    namen = {w.name: w for w in plan}
    typ_von = {w.name: produkte[w.pid].typ for w in plan}

    def da(name: str) -> bool:
        return name in namen and name not in a.ohne_namen or any(n.name == name for n in a.neu)

    for r in EINRICHTUNGSREGELN:
        if r.phase != phase or not trifft_zu(r, mm):
            continue
        if not all(da(b) for b in r.braucht):
            continue
        gegriffen = False
        for typ in r.ohne:                                   # Typen aus dem Plan nehmen (+ was daran hängt)
            weg = {n for n, t in typ_von.items() if t == typ and n not in a.ohne_namen}
            geaendert = bool(weg)
            while geaendert:
                geaendert = False
                for w in plan:
                    if w.gehoert_zu in weg and w.name not in weg:
                        weg.add(w.name)
                        geaendert = True
            if weg:
                a.ohne_namen |= weg
                gegriffen = True
        for name, pid in r.ersetze:
            if name in namen and name not in a.ohne_namen and pid in produkte:
                if produkte[namen[name].pid].typ == produkte[pid].typ:
                    a.ersetzt[name] = pid
                    gegriffen = True
        for n in r.neu:
            if da(n.name) or n.pid not in produkte:
                continue
            if n.gehoert_zu and not da(n.gehoert_zu):
                continue
            a.neu.append(n)
            gegriffen = True
        for name, ort in r.orte:
            if da(name):
                a.orte[name] = ort
                gegriffen = True
        if r.tipp:
            a.tipps.append(r.tipp)
            gegriffen = True
        if gegriffen:
            a.regeln.append(r.id)
    return a


# =====================================================================================================
# PLATZIERUNGSWÜNSCHE als weiche Kosten (die Feng-Shui-Regeln in regeln.py haben immer Vorrang)
# =====================================================================================================
def _wand_von(m, raum: Raum) -> Optional[str]:
    """An welcher Wand steht/hängt das Stück? (None = frei im Raum)"""
    if m.ist_wandobjekt:
        return VEKTOR_WAND[m.hinten]
    if g.abstand_zur_wand(m, raum, m.hinten) <= 0.2:
        return VEKTOR_WAND[m.hinten]
    return None


def ort_kosten(layout: Layout, orte: dict[str, str]) -> float:
    """0 = alle Platzierungswünsche erfüllt; pro verfehltem Wunsch etwa 1 (bzw. Meter Abstand)."""
    raum = layout.raum
    B, T = raum.breite, raum.tiefe
    k = 0.0
    for name, ort in orte.items():
        m = layout.nach_name(name)
        if m is None or m.fest or m.gehoert_zu:
            continue
        art, _, rest = ort.partition(":")
        p = (m.x, m.y)
        if art == "fenster":
            ziele = [o.mitte(raum) for o in raum.fenster]
            if ziele:
                k += max(0.0, min(math.dist(p, z) for z in ziele) - 0.9)
        elif art == "ecke":
            k += max(0.0, min(math.dist(p, e) for e in ((0, 0), (B, 0), (0, T), (B, T))) - 0.6)
        elif art in ("lange_wand", "stirnwand", "gegenueber_tuer", "wand_niedrig"):
            wand = _wand_von(m, raum)
            if wand is None:
                k += 1.0
                continue
            lang = raum.wandlaenge(wand) >= max(B, T) - 1e-6
            kurz = raum.wandlaenge(wand) <= min(B, T) + 1e-6
            if art == "lange_wand":
                ok = lang
            elif art == "stirnwand":
                ok = kurz
            elif art == "gegenueber_tuer":
                t = raum.haupttuer
                ok = t is None or wand == g.GEGENUEBER[t.wand]
            else:
                ok = raum.schraege is None or wand == raum.schraege.wand
            k += 0.0 if ok else 1.0
        elif art == "hinter":
            anker = layout.nach_name(rest)
            if anker is not None:
                px, py = g.personenpunkt(anker)
                hx, hy = anker.hinten
                k += max(0.0, math.dist(p, (px + hx * 0.8, py + hy * 0.8)) - 1.0)
    # Drei von vier Ecken (LI-05): frei stehende Stehleuchten verteilen statt nebeneinander stellen
    if any(o in ("ecke", "fenster", "stirnwand") for o in orte.values()):
        lampen = [m for m in layout.finde("stehleuchte") if not m.gehoert_zu]
        for i, a in enumerate(lampen):
            for b in lampen[i + 1:]:
                k += max(0.0, 1.5 - math.dist((a.x, a.y), (b.x, b.y)))
    return k


# =====================================================================================================
# Text für Menschen (Export in regelbasis.md)
# =====================================================================================================
def als_text(r: EinrichtungsRegel) -> str:
    teile = []
    if r.neu:
        teile.append("neu: " + ", ".join(f"{n.name} ({n.pid}" + (f", {n.seite or 'an'} {n.gehoert_zu}" if n.gehoert_zu else "")
                                         + (f", Ort {n.ort}" if n.ort else "") + ")" for n in r.neu))
    if r.ersetze:
        teile.append("ersetze: " + ", ".join(f"{a} → {b}" for a, b in r.ersetze))
    if r.ohne:
        teile.append("ohne: " + ", ".join(r.ohne))
    if r.orte:
        teile.append("Ort: " + ", ".join(f"{a} → {b}" for a, b in r.orte))
    if r.tipp:
        teile.append("Hinweis")
    return "; ".join(teile)
