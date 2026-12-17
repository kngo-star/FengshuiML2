"""
Simulierter Bewohner: Lässt sich in diesem Zimmer leben?

Die Regeln dazu stehen in regeln.py (H04–H06, H14 hart; A01–A03 „alltag“; K03 Rücken zur Tür) und steuern den Optimierer.
Dieses Modul macht daraus eine Auskunft in Zentimetern:

    pruefe(layout)                      → Alltag: Wege, Platz zum Benutzen, Sitzrichtung, Bodenfläche – alles gemessen
    Merker                              → schaut dem Optimierer zu: Was wäre die beste Anordnung OHNE diesen Mangel gewesen?
                                          Und welche wäre nach dem Buch allein die beste (ohne Rücksicht auf den Alltag)?
    kompromisse(layout, erg, merker)    → was übrig bleibt und warum („sonst nur 45 cm zum Fenster“, „Score 37 statt 71: …“)
    tuer_einfluss(v, layout)            → passt der Vorschlag noch, wenn die geschätzte Tür woanders ist?

Alles rechnet mit Raum, Öffnungen und Möbeln des übergebenen Layouts – keine Zahl gehört zu einem bestimmten Foto.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from . import geometrie as g
from . import regeln as R
from .bewertung import Ergebnis, bewerte
from .modell import Layout, Moebel

FRONT_MOEBEL = {"schrank": "Türen", "kommode": "Schubladen", "regal": "Fächer", "kuehlschrank": "Tür", "herd": "Ofentür",
                "spuele": "Arbeitsplatz", "waschbecken": "Waschplatz", "wc": "Sitzplatz"}
WEIT = R.WEIT                 # m – mehr wird nicht gemessen („150+ cm“)


def cm(m: float) -> str:
    return f"{m * 100:.0f}{'+' if m >= WEIT else ''} cm"


# ---------------------------------------------------------------------------------------------- Messen
@dataclass
class Mass:
    """Eine gemessene Strecke mit ihrem Soll."""
    name: str                  # Möbel oder „Fenster rechts“ – derselbe Name wie im Grundriss und in 3D
    was: str                   # „Weg ab Tür“, „Stuhl zurückschieben“ …
    ist: float                 # m
    soll: float                # m
    spiel: float = R.SPIEL

    @property
    def ok(self) -> bool:
        return self.ist >= self.soll - self.spiel


@dataclass
class Sitz:
    name: str
    lage: str                  # „vorn“ | „seitlich“ | „hinten“ – wo die Tür liegt, wenn man am Tisch sitzt
    winkel: float

    @property
    def ok(self) -> bool:
        return self.lage != "hinten"


@dataclass
class Alltag:
    wege: list[Mass] = field(default_factory=list)
    platz: list[Mass] = field(default_factory=list)
    sitz: list[Sitz] = field(default_factory=list)
    boden_frei: float = 0.0           # m² ohne Möbel
    boden_zusammen: float = 0.0       # m² davon, über die man von der Tür aus gehen kann
    teiler: str = ""                  # Möbel, das den Raum am stärksten zerschneidet (nur wenn die Fläche zu klein ist)
    quer: list[Mass] = field(default_factory=list)      # Möbel quer im Raum, neben denen weniger als 90 cm bleiben

    @property
    def boden_anteil(self) -> float:
        return self.boden_zusammen / self.boden_frei if self.boden_frei > 0 else 1.0

    @property
    def boden_ok(self) -> bool:
        return self.boden_anteil >= R.BODEN_ZIEL - 0.01

    @property
    def engster_weg(self) -> Optional[Mass]:
        return min(self.wege, key=lambda w: w.ist, default=None)

    def maengel(self) -> list[str]:
        """Alles, was im Alltag stört – in einem Satz mit Zahlen, das Wichtigste zuerst."""
        z = [f"{w.name}: nur {cm(w.ist)} Durchgang ab der Tür (Ziel {cm(w.soll)})" if w.ist > 0.1 else
             f"{w.name}: von der Tür aus nicht erreichbar" for w in self.wege if not w.ok]
        z += [f"{p.name}: nur {cm(p.ist)} Platz – {p.was} braucht {cm(p.soll)}" for p in self.platz if not p.ok]
        z += [f"{s.name}: Rücken zur Tür ({s.winkel:.0f}° neben der Blickrichtung)" for s in self.sitz if not s.ok]
        if not self.boden_ok:
            z.append(f"Bodenfläche: nur {self.boden_anteil:.0%} der freien Fläche hängen zusammen"
                     + (f" – {self.teiler} teilt den Raum" if self.teiler else ""))
        return z + [f"{q.name} steht quer im Raum: daneben bleiben {cm(q.ist)} (besser {cm(q.soll)})" for q in self.quer]


def _tuer_lage(m: Moebel, raum) -> Sitz:
    w = g.winkel_zu(g.personenpunkt(m), m.vorne, g.punkt_vor_oeffnung(raum.haupttuer, raum, 0.05))
    return Sitz(m.name, "hinten" if R.ruecken_zur_tuer(m, raum) else "vorn" if w <= 60 else "seitlich", w)


def _wand_name(name: str, alle: list, o, wandnamen: Optional[dict]) -> str:
    return f"{name} {(wandnamen or {}).get(o.wand, o.wand)}" if len({x.wand for x in alle}) > 1 else name


def wege(layout: Layout, wandnamen: Optional[dict] = None) -> list[Mass]:
    """Breite der engsten Stelle auf dem besten Weg von der Tür zu jedem Ziel. wandnamen: „unten“ → „hinter der Kamera“."""
    raum = layout.raum
    if raum.haupttuer is None:
        return []
    ziele = [(n, lambda k, p=p: any(k.erreicht_punkt(q, 0.55) for q in p)) for n, p in R.wege_ziele(layout)]
    ziele += [(t.name, lambda k, p=R.tisch_seiten(t): any(k.erreicht_punkt(q, 0.55) for q in p)) for t in layout.finde("esstisch")]
    fenster = R.zu_oeffnende_fenster(raum)
    ziele += [(_wand_name("Fenster", fenster, f, wandnamen), lambda k, z=R.fenster_zone(f, raum): k.erreicht_zone(z)) for f in fenster]
    # Balkon: nicht nur in die Nähe, sondern direkt davor treten können (A01) – die engere Messung zählt
    ziele += [("Die Balkontür", lambda k, zs=R.balkon_zonen(t, raum): any(k.erreicht_zone(z) for z in zs))
              for t in R.balkontueren(raum)]
    je: dict[str, float] = {}
    for name, ziel in ziele:                      # zwei Bettseiten, zwei Fensterflügel: die engere zählt
        b = min(WEIT, g.engstelle(layout, ziel, zelle=0.01 if raum.flaeche < 30 else 0.02, hoechstens=WEIT))
        name = {"Die Balkontür": "Balkontür", "Die zweite Tür": "Zweite Tür"}.get(name, name)
        je[name] = min(b, je.get(name, WEIT))
    return [Mass(n, "Weg ab Tür", b, g.GEHWEG) for n, b in je.items()]


def platz(layout: Layout) -> list[Mass]:
    """Platz, den jedes Möbel zum Benutzen hat (gemessen wie in Regel A02)."""
    aus = []
    for m in R._boden(layout):
        if m.typ == "schreibtisch":
            aus.append(Mass(m.name, "Stuhl zurückschieben", R.stuhl_tiefe(layout, m), R.STUHL_ZURUECK, R.STUHL_SPIEL))
        elif m.typ == "bett":
            aus.append(Mass(m.name, "Aussteigen", R.einstieg_tiefe(layout, m), R.EINSTIEG))
        elif m.typ in FRONT_MOEBEL:
            aus.append(Mass(m.name, FRONT_MOEBEL[m.typ], R.front_tiefe(layout, m), R.FRONT_FREI))
        elif m.typ == "esstisch":
            stuehle = [k for k in R._kinder(layout, m) if k.typ == "stuhl"]
            if stuehle:
                aus.append(Mass(m.name, "Stühle zurückschieben", min(R.essstuhl_tiefe(layout, k, m) for k in stuehle),
                                R.ESSSTUHL_ZURUECK))
    return aus


def pruefe(layout: Layout, wandnamen: Optional[dict] = None) -> Alltag:
    a = Alltag(wege(layout, wandnamen), platz(layout))
    raum = layout.raum
    if raum.haupttuer is None:
        return a
    a.sitz = [_tuer_lage(d, raum) for d in layout.finde("schreibtisch")]
    a.boden_frei, a.boden_zusammen = g.laufkarte(layout).flaechen()
    a.quer = [Mass(m.name, "Durchgang daneben", rest, R.DURCHGANG) for m, rest, _ in R.raumteiler(layout)]
    if not a.boden_ok:
        # Wer zerschneidet den Raum? Das Möbel, ohne das am meisten Boden dazukäme (mehr als seine eigene Fläche).
        bester = 0.3
        for m in R._boden(layout):
            ohne = Layout(raum, [x for x in layout.moebel if x is not m], layout.bewohner)
            gewinn = g.laufkarte(ohne).flaechen()[1] - a.boden_zusammen - m.breite * m.tiefe
            if gewinn > bester:
                bester, a.teiler = gewinn, m.name
    return a


# ---------------------------------------------------------------------------------------------- Kompromisse
KRITERIEN = ("A01", "A02", "K03", "A03")


def verletzt(erg: Ergebnis, kriterium: str) -> bool:
    if kriterium == "K03":                         # nur der Schreibtisch mit dem Rücken zur Tür, nicht „Bett sieht die Tür nicht“
        return any(b.alltag > 0 for b in erg.befunde.get("K03", []))
    return erg.strafen.get(kriterium, 0.0) > 0.02


class Merker:
    """Merkt sich während der Suche für jedes Alltags-Kriterium die beste machbare Anordnung, die es erfüllt. So lässt sich
    ein Kompromiss mit einer echten Alternative begründen statt mit einer Behauptung.

    buch: die beste machbare Anordnung nach dem Buch allein – Kosten ohne Alltag (Zusatzkosten wie „nicht ins Unsichtbare“
    zählen mit). Liegt ihr Score weit über dem Vorschlag, hat der Vorrang des Alltags Punkte gekostet; das soll dastehen
    (Schlauchzimmer 2,5 × 6 m: Bett quer 71 Punkte, aber nur 49 cm zum Fenster – längs 37)."""

    def __init__(self):
        self.geprueft = 0
        self.machbar = 0
        self.beste: dict[str, tuple[float, Layout]] = {}
        self.buch: Optional[tuple[float, float, Layout]] = None      # (Kosten ohne Alltag, Score, Anordnung)

    def sehen(self, layout: Layout, erg: Ergebnis, kosten: float) -> None:
        self.geprueft += 1
        if not erg.machbar:
            return
        self.machbar += 1
        for k in KRITERIEN:
            if (k not in self.beste or kosten < self.beste[k][0] - 1e-9) and not verletzt(erg, k):
                self.beste[k] = (kosten, layout.kopie())
        ohne_alltag = kosten - erg.alltag
        if self.buch is None or ohne_alltag < self.buch[0] - 1e-9:
            self.buch = (ohne_alltag, erg.score, layout.kopie())


def _preis(alt: Layout, neu: Alltag, e_neu: Ergebnis) -> str:
    """Was wäre in der Alternative schlechter? Erst Alltag in cm, dann die wichtigste Buchregel."""
    a, e = pruefe(alt), bewerte(alt)
    je_name = {(x.name, x.was): x for x in neu.wege + neu.platz}
    schlechter = []
    for x in a.wege + a.platz:
        y = je_name.get((x.name, x.was))
        if not x.ok and (y is None or x.ist < y.ist - 0.03):
            schlechter.append((x.soll - x.ist, (f"nur {cm(x.ist)} Durchgang zu „{x.name}“" if x.ist > 0.1 else f"kein Weg zu „{x.name}“") if x.was == "Weg ab Tür"
                               else f"bei „{x.name}“ nur {cm(x.ist)} Platz ({x.was} braucht {cm(x.soll)})"))
    if schlechter:
        return max(schlechter)[1]
    if any(not s.ok for s in a.sitz) and all(s.ok for s in neu.sitz):
        return "am Schreibtisch der Rücken zur Tür"
    if a.boden_anteil < neu.boden_anteil - 0.05 and not a.boden_ok:
        return f"nur {a.boden_anteil:.0%} zusammenhängende Bodenfläche" + (f" ({a.teiler} teilt den Raum)" if a.teiler else "")
    if a.quer and not neu.quer:
        return f"„{a.quer[0].name}“ quer im Raum mit nur {cm(a.quer[0].ist)} daneben"
    diff = [((e.strafen[r.id] - e_neu.strafen.get(r.id, 0.0)) * r.gewicht, r.titel) for r in e.regeln
            if r.kategorie not in ("hart", "alltag") and e.strafen[r.id] - e_neu.strafen.get(r.id, 0.0) > 0.05]
    return f"mehr Verstöße gegen das Buch ({max(diff)[1]})" if diff else ""


def kompromisse(layout: Layout, erg: Optional[Ergebnis] = None, merker: Optional[Merker] = None,
                alltag: Optional[Alltag] = None) -> list[str]:
    """Was im Vorschlag übrig bleibt – und warum. Leer, wenn der Bewohner überall hinkommt und alles benutzen kann."""
    erg, a = erg or bewerte(layout), alltag or pruefe(layout)
    suche = merker is not None and merker.geprueft > 0 and not merker.machbar
    aus = [f"⛔ {b.text}" + (f" – keine der {_tausender(merker.geprueft)} geprüften Anordnungen löst das; hier hilft nur ein "
                             "kleineres oder ein Möbel weniger" if suche else "") + "."
           for r in erg.regeln if r.kategorie == "hart" for b in erg.befunde[r.id]]
    mangel = {"A01": [w for w in a.wege if not w.ok], "A02": [p for p in a.platz if not p.ok],
              "K03": [s for s in a.sitz if not s.ok], "A03": ([] if a.boden_ok else [a]) + a.quer}
    for k in KRITERIEN:
        if not mangel[k]:
            continue
        texte = Alltag(mangel[k] if k == "A01" else [], mangel[k] if k == "A02" else [], mangel[k] if k == "K03" else [],
                       *((a.boden_frei, a.boden_zusammen, a.teiler, a.quer) if k == "A03" else (0.0, 0.0))).maengel()
        grund = ""
        if merker is not None and merker.machbar and verletzt(erg, k):
            if k not in merker.beste:
                grund = f"nicht vermeidbar: keine von {_tausender(merker.machbar)} geprüften machbaren Anordnungen schafft es"
            else:
                preis = _preis(merker.beste[k][1], a, erg)
                grund = f"sonst {preis}" if preis else "die Alternative ohne diesen Mangel wäre insgesamt schlechter"
        aus += [f"⚠ {t}" + (f" – {grund}" if grund else "") + "." for t in texte]
    buch = buch_vergleich(erg, merker, a)
    return aus + ([buch] if buch else [])


SCORE_SPRUNG = 10.0       # Punkte: erst ab diesem Abstand zur Anordnung nach dem Buch allein steht der Vergleich da


def buch_vergleich(erg: Ergebnis, merker: Optional[Merker], alltag: Alltag) -> str:
    """„Score 37 statt 71: …“ – wenn die Suche nach dem Buch allein deutlich mehr Punkte gefunden hätte, mit dem, was diese
    Anordnung im Alltag kostet. Leer, wenn es keinen solchen Abstand gibt oder die Alternative im Alltag nicht schlechter
    wäre (dann gibt es keinen ehrlichen Grund zu nennen)."""
    if merker is None or merker.buch is None:
        return ""
    _, score_buch, lay_buch = merker.buch
    if score_buch < erg.score + SCORE_SPRUNG:
        return ""
    e_buch = bewerte(lay_buch)
    if e_buch.alltag <= erg.alltag + 1e-6:
        return ""
    preis = _preis(lay_buch, alltag, erg)
    if not preis or preis.startswith("mehr Verstöße"):
        return ""
    return (f"ℹ Score {erg.score:.0f} statt {score_buch:.0f}: Nach dem Buch allein wäre eine andere Anordnung besser – dort "
            f"aber {preis}. Wege und Platz zum Benutzen gehen vor.")


def _tausender(n: int) -> str:
    return f"{n:,}".replace(",", "’")


# ---------------------------------------------------------------------------------------------- Geschätzte Tür
def tuer_einfluss(v, layout: Layout) -> tuple[int, int, list[str]]:
    """(passt nicht mehr, geprüft, Gründe): der Vorschlag bei anderen plausiblen Türstellen desselben Zimmers."""
    import copy

    from .engine import load_config
    from .modell import Oeffnung
    from .rueckfragen import _tuer_stellen
    sc = load_config().defaults["scenarios"]
    heute = layout.raum.haupttuer
    passt_nicht, geprueft, gruende = 0, 0, []
    for stelle, titel in _tuer_stellen(v, 4, sc):
        breite = sc["door_width_m"]
        von = min(max(stelle["mitte"] - breite / 2, 0.0), layout.raum.wandlaenge(stelle["wand"]) - breite)
        if heute is not None and heute.wand == stelle["wand"] and abs(heute.von - von) < 0.3:
            continue                                            # das ist die Stelle, mit der gerechnet wurde
        raum = copy.copy(layout.raum)
        raum.oeffnungen = [o for o in raum.oeffnungen if o.typ != "tuer"] + [Oeffnung("tuer", stelle["wand"], von, breite)]
        geprueft += 1
        e = bewerte(Layout(raum, layout.moebel, layout.bewohner))
        if not e.machbar:
            passt_nicht += 1
            b = next(b for r in e.regeln if r.kategorie == "hart" for b in e.befunde[r.id])
            gruende.append(f"{titel}: {b.text}")
    return passt_nicht, geprueft, gruende
