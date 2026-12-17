"""
Optimierer: findet automatisch gute Möbelanordnungen.

Verfahren: Simulated Annealing (stochastische Suche) mit mehreren Neustarts.
Zielfunktion = Kosten aus der Regelbasis (harte Regeln stark bestraft) – optional mit
persönlich gelernten Gewichten aus ml.py.
"""
from __future__ import annotations

import math
import random
from typing import Optional

from .bewertung import HART_SOCKEL, Ergebnis, bewerte
from .modell import VEKTOR_ROT, VORNE_ZUR_WAND, WAND_NORMALE, WAENDE, Layout, Moebel


# ------------------------------------------------------------------ Platzierungshelfer
def an_wand_setzen(m: Moebel, layout: Layout, wand: str, pos: float) -> None:
    """Setzt Möbel an `wand`; `pos` = Mittelpunkt entlang der Wand. Rückseite zur Wand – nur der Schreibtisch mit
    der Vorderkante (VORNE_ZUR_WAND). Früher galt das auch für ihn nicht: Planer und systematische Suche boten dann
    nur Plätze an, die die harte Regel H16 verbietet, und gültige fand allein der Zufall."""
    raum = layout.raum
    n = WAND_NORMALE[wand]
    m.rot = VEKTOR_ROT[(-n[0], -n[1])] if m.typ in VORNE_ZUR_WAND else VEKTOR_ROT[n]
    dx, dy = m.ausdehnung
    if wand == "unten":
        m.x, m.y = pos, dy / 2
    elif wand == "oben":
        m.x, m.y = pos, raum.tiefe - dy / 2
    elif wand == "links":
        m.x, m.y = dx / 2, pos
    else:
        m.x, m.y = raum.breite - dx / 2, pos


def _zufall_an_wand(m: Moebel, layout: Layout, rng: random.Random) -> None:
    if m.ist_deckenobjekt:          # Pendelleuchte / Ventilator: irgendwo an der Decke
        m.x = rng.uniform(0.3, layout.raum.breite - 0.3)
        m.y = rng.uniform(0.3, layout.raum.tiefe - 0.3)
        return
    wand = rng.choice(WAENDE)
    L = layout.raum.wandlaenge(wand)
    halb = m.breite / 2
    if L <= 2 * halb:
        pos = L / 2
    else:
        pos = rng.uniform(halb, L - halb)
    an_wand_setzen(m, layout, wand, pos)


def an_naechste_wand(m: Moebel, layout: Layout) -> None:
    """Rückt ein Möbel an die nächste Wand (Rücken zur Wand, Blick in den Raum), an derselben Stelle entlang."""
    r = layout.raum
    abst = {"links": m.x, "rechts": r.breite - m.x, "unten": m.y, "oben": r.tiefe - m.y}
    wand = min(abst, key=abst.get)
    an_wand_setzen(m, layout, wand, m.x if wand in ("unten", "oben") else m.y)
    _klemmen(m, layout)


def _nur_an_wand(m: Moebel) -> bool:
    """Einzelner Sessel (Lesesessel): immer an einer Wand. Sessel der Sitzgruppe hängen am Couchtisch."""
    return m.typ == "sessel" and not m.gehoert_zu


def _klemmen(m: Moebel, layout: Layout) -> None:
    dx, dy = m.ausdehnung
    m.x = min(max(m.x, dx / 2), layout.raum.breite - dx / 2)
    m.y = min(max(m.y, dy / 2), layout.raum.tiefe - dy / 2)


def _stuehle_um_tisch(layout: Layout, tisch: Moebel, stuehle: list[Moebel]) -> None:
    """Stühle gleichmäßig an die beiden langen Tischseiten verteilen, Blick zum Tisch, keiner an den Ecken."""
    if tisch.rund and len(stuehle) > 4:                 # runder Tisch, mehr als 4 Stühle: gleichmäßig im Kreis
        n = len(stuehle)
        for i, s in enumerate(stuehle):
            w = 2 * math.pi * i / n
            r = tisch.breite / 2 + s.tiefe / 2 - 0.12
            s.x, s.y = tisch.x + r * math.cos(w), tisch.y + r * math.sin(w)
            blick = (-math.cos(w), -math.sin(w))       # zum Tisch – auf die nächste Hauptrichtung gerundet
            s.rot = VEKTOR_ROT[(round(blick[0]), 0) if abs(blick[0]) >= abs(blick[1]) else (0, round(blick[1]))]
        return
    fx, fy = tisch.vorne
    rx, ry = fy, -fx
    lang_entlang_breite = tisch.breite >= tisch.tiefe
    if lang_entlang_breite:
        a_vec, n_vec, laenge, abst = (rx, ry), (fx, fy), tisch.breite, tisch.tiefe / 2
    else:
        a_vec, n_vec, laenge, abst = (fx, fy), (rx, ry), tisch.tiefe, tisch.breite / 2
    pro_seite = max(1, int(laenge // 0.55))           # ca. 55 cm Platz pro Person
    if tisch.rund:                                    # runder Tisch: je ein Stuhl pro Seite, rundherum verteilt
        pro_seite = 1
    lang = stuehle[: 2 * pro_seite]
    kopf = stuehle[2 * pro_seite:]
    for vorz, gruppe in zip((1, -1), (lang[0::2], lang[1::2])):
        k = len(gruppe)
        for i, s in enumerate(gruppe):
            # gleichmäßig mit Abstand zu den Ecken – aber nie ineinander (2 Stühle an 1,20 m standen nur 40 cm auseinander)
            schritt = max(laenge / (k + 1), s.breite + 0.03)
            entlang = (i - (k - 1) / 2) * schritt
            raus = vorz * (abst + s.tiefe / 2 - 0.12)      # leicht unter den Tisch geschoben
            s.x = tisch.x + a_vec[0] * entlang + n_vec[0] * raus
            s.y = tisch.y + a_vec[1] * entlang + n_vec[1] * raus
            s.rot = VEKTOR_ROT[(-vorz * n_vec[0], -vorz * n_vec[1])]   # schaut zum Tisch
    for vorz, s in zip((1, -1), kopf):                    # übrige Stühle an die Kopfenden
        raus = vorz * (laenge / 2 + s.tiefe / 2 - 0.12)
        s.x = tisch.x + a_vec[0] * raus
        s.y = tisch.y + a_vec[1] * raus
        s.rot = VEKTOR_ROT[(-vorz * a_vec[0], -vorz * a_vec[1])]


def einzelner_nachttisch(layout: Layout, m: Moebel) -> Optional[Moebel]:
    """Ein einzelner Nachttisch darf links oder rechts vom Bett stehen – steht das Bett in der Ecke, passt nur eine Seite."""
    kinder = [k for k in layout.moebel if k.gehoert_zu == m.name and k.seite in ("links", "rechts")]
    return kinder[0] if len(kinder) == 1 and not kinder[0].fest else None


def _stufe(layout: Layout, m: Moebel) -> int:
    n, p = 0, m
    while p is not None and p.gehoert_zu and n < 5:
        n, p = n + 1, layout.nach_name(p.gehoert_zu)
    return n


def kinder_platzieren(layout: Layout) -> None:
    """Nachttische, Couchtisch, Bank am Fußende usw. relativ zum Elternmöbel setzen."""
    for tisch in layout.finde("esstisch"):
        stuehle = [k for k in layout.moebel if k.gehoert_zu == tisch.name and k.typ == "stuhl"]
        if stuehle:
            _stuehle_um_tisch(layout, tisch, stuehle)
    kinder = [k for k in layout.moebel if k.gehoert_zu]
    eltern = {k.gehoert_zu for k in kinder}
    if any(k.name in eltern for k in kinder):              # Leuchte auf dem Nachttisch am Bett: erst der Nachttisch
        kinder.sort(key=lambda k: _stufe(layout, k))
    for k in kinder:
        if not k.gehoert_zu or (k.typ == "stuhl" and (p := layout.nach_name(k.gehoert_zu)) and p.typ == "esstisch"):
            continue
        p = layout.nach_name(k.gehoert_zu)
        if p is None:
            continue
        fx, fy = p.vorne
        rx, ry = fy, -fx                       # "rechts" aus Sicht der Person
        k.rot = p.rot
        if k.seite in ("links", "rechts"):
            s = 1 if k.seite == "rechts" else -1
            # bündig mit der Rückseite (Kopfteil) des Elternmöbels
            vor = -(p.tiefe / 2 - k.tiefe / 2)
            quer = s * (p.breite / 2 + k.breite / 2 + k.abstand)
            k.x = p.x + fx * vor + rx * quer
            k.y = p.y + fy * vor + ry * quer
        elif k.seite in ("flanke_links", "flanke_rechts"):
            # Sessel seitlich am Couchtisch, Blick zum Tisch (U-Form um den Tisch: Sofa + zwei Sessel)
            s = 1 if k.seite == "flanke_rechts" else -1
            quer = s * (p.breite / 2 + k.abstand + k.tiefe / 2)
            k.x, k.y = p.x + rx * quer, p.y + ry * quer
            k.rot = VEKTOR_ROT[(-s * rx, -s * ry)]
            _klemmen(k, layout)
        elif k.seite == "vorne":
            vor = p.tiefe / 2 + k.abstand + k.tiefe / 2
            k.x, k.y = p.x + fx * vor, p.y + fy * vor
        elif k.seite == "hinten":
            vor = -(p.tiefe / 2 + k.abstand + k.tiefe / 2)
            k.x, k.y = p.x + fx * vor, p.y + fy * vor
        elif k.seite == "auf":                  # Tischleuchte auf dem Nachttisch, Pendelleuchte über dem Tisch
            k.x, k.y = p.x, p.y
        elif k.seite == "auf_rand":             # Schreibtischleuchte: hintere linke Ecke der Tischplatte
            vor = p.tiefe / 2 - k.tiefe / 2 - 0.05
            quer = -(p.breite / 2 - k.breite / 2 - 0.05)
            k.x = p.x + fx * vor + rx * quer
            k.y = p.y + fy * vor + ry * quer
        elif k.seite == "unter":                # Teppich: liegt unter dem Möbel, um `abstand` nach vorne geschoben
            k.x, k.y = p.x + fx * k.abstand, p.y + fy * k.abstand
            _klemmen(k, layout)


def _beweglich(layout: Layout) -> list[Moebel]:
    return [m for m in layout.moebel if not m.fest and not m.gehoert_zu]


def zufallslayout(layout: Layout, rng: random.Random) -> Layout:
    neu = layout.kopie()
    for m in _beweglich(neu):
        _zufall_an_wand(m, neu, rng)
    kinder_platzieren(neu)
    return neu


def _nachbar(layout: Layout, rng: random.Random, temperatur_anteil: float) -> Layout:
    neu = layout.kopie()
    bew = _beweglich(neu)
    if not bew:
        return neu
    m = rng.choice(bew)
    nacht = einzelner_nachttisch(neu, m)
    if nacht is not None and rng.random() < 0.15:
        nacht.seite = "rechts" if nacht.seite == "links" else "links"
    zug = rng.random()
    if m.ist_wandobjekt:
        if zug < 0.5:
            _zufall_an_wand(m, neu, rng)
        else:
            # entlang der Wand schieben
            vx, vy = m.vorne
            schritt = rng.gauss(0, 0.5 * temperatur_anteil + 0.1)
            if vx == 0:
                m.x += schritt
            else:
                m.y += schritt
            _klemmen(m, neu)
    elif zug < 0.30:
        _zufall_an_wand(m, neu, rng)
    elif zug < 0.60:
        # entlang der Wand gleiten (Rückseite bleibt an der Wand)
        vx, vy = m.vorne
        schritt = rng.gauss(0, 0.6 * temperatur_anteil + 0.08)
        if vx == 0:
            m.x += schritt
        else:
            m.y += schritt
        _klemmen(m, neu)
    elif zug < 0.75 and m.typ != "sessel":          # Sessel nur an der Wand (Lesesessel) oder am Couchtisch
        # freie Verschiebung (z.B. Esstisch in die Mitte, Sofa frei stehend)
        m.x += rng.gauss(0, 0.5 * temperatur_anteil + 0.05)
        m.y += rng.gauss(0, 0.5 * temperatur_anteil + 0.05)
        _klemmen(m, neu)
    elif zug < 0.87:
        m.rot = rng.choice([0, 90, 180, 270])
        _klemmen(m, neu)
    else:
        # zwei Möbel tauschen ihre Plätze
        andere = [o for o in bew if o is not m and not o.ist_wandobjekt]
        if andere:
            o = rng.choice(andere)
            m.x, o.x = o.x, m.x
            m.y, o.y = o.y, m.y
            m.rot, o.rot = o.rot, m.rot
            _klemmen(m, neu)
            _klemmen(o, neu)
    for x in bew:                         # Drehen oder Tauschen darf einen Lesesessel nicht in den Raum stellen
        if _nur_an_wand(x):
            an_naechste_wand(x, neu)
    kinder_platzieren(neu)
    return neu


# ------------------------------------------------------------------ Kosten
STANDARD_SEED = 2026      # fester Seed: gleiches Zimmer → gleiches Ergebnis (nachvollziehbar statt Zufall)
HART = 1000.0             # harte Regeln (Tür frei, Laufweg, nichts überlappt …) sind nicht verhandelbar:
                          # 1 harter Verstoß wiegt mehr als alle weichen Feng-Shui-Regeln zusammen (max. 100)
PLAN_BONUS = 1.0          # bei (fast) gleichen Kosten gewinnt der nachvollziehbare Plan, nicht der Zufall


def gesamtkosten(erg: Ergebnis) -> float:
    return (0.0 if erg.machbar else HART_SOCKEL + erg.harte_strafe * HART) + erg.alltag + (100.0 - erg.score)


# ------------------------------------------------------------------ Plan wie ein Innenarchitekt
# dürfen auch frei im Raum stehen. Sessel nicht: Wohnzimmer-Sessel hängen am Couchtisch (flanke_*), ein einzelner
# Lesesessel gehört an eine Wand oder in eine Ecke – nicht mitten in den Raum (Nutzer-Feedback Dez. 2026).
FREI_STEHEND = {"esstisch", "couchtisch", "sofa"}
SCHRITT_WAND = 0.15       # m – Raster entlang der Wand
SCHRITT_FREI = 0.30       # m – Raster im Raum


def _reihenfolge(m: Moebel) -> tuple:
    """Erst die Ankermöbel (Bett, Sofa, Schreibtisch: Kommandoposition), dann große vor kleinen Stücken,
    Wandbilder und Deckenleuchten zuletzt."""
    from .modell import KOMMANDO_MOEBEL
    return (m.ist_wandobjekt or m.ist_deckenobjekt, m.typ not in KOMMANDO_MOEBEL, -m.breite * m.tiefe, m.name)


def _mit_kindern(layout: Layout, namen: set[str]) -> set[str]:
    """Namen + alles, was (auch über mehrere Stufen) daran hängt: Bett → Nachttisch → Leuchte."""
    neu = set(namen)
    while True:
        dazu = {m.name for m in layout.moebel if m.gehoert_zu in neu and m.name not in neu}
        if not dazu:
            return neu
        neu |= dazu


def _stellen_an_wand(m: Moebel, layout: Layout, wand: str, halb: float, L: float) -> list[float]:
    """Mittelpunkte entlang einer Wand: alle 15 cm, dazu beide Ecken und bündig neben Möbel, Türen und Fenster. In kleinen
    Zimmern liegt die einzige gute Lösung oft genau dort – das Raster ließ die zweite Ecke aus und 5 cm fehlten dann."""
    stellen = {round(halb, 3), round(L - halb, 3)}
    pos = halb
    while pos <= L - halb + 1e-9:
        stellen.add(round(pos, 3))
        pos += SCHRITT_WAND
    kanten = [(o.von - 0.01, o.bis + 0.01) for o in layout.raum.oeffnungen if o.wand == wand]
    for o in layout.moebel:
        if o is m or o.name == m.name or o.ist_deckenobjekt or o.ist_wandobjekt or o.gehoert_zu == m.name or o.typ == "teppich":
            continue
        x1, y1, x2, y2 = o.rechteck
        kanten.append((x1 - 0.01, x2 + 0.01) if wand in ("unten", "oben") else (y1 - 0.01, y2 + 0.01))
    for a, b in kanten:
        stellen |= {round(p, 3) for p in (a - halb, b + halb) if halb - 1e-6 <= p <= L - halb + 1e-6}
    return sorted(stellen)


def kandidaten_plaetze(m: Moebel, layout: Layout):
    """Alle sinnvollen Plätze für ein Möbel, in fester Reihenfolge: (x, y, rot, Beschreibung)."""
    raum = layout.raum
    plaetze = []
    if m.ist_deckenobjekt:
        y = SCHRITT_FREI
        while y < raum.tiefe:
            x = SCHRITT_FREI
            while x < raum.breite:
                plaetze.append((x, y, m.rot, "Decke"))
                x += SCHRITT_FREI
            y += SCHRITT_FREI
        return plaetze
    probe = m.kopie()
    for wand in WAENDE:                                   # Rückseite (Schreibtisch: Vorderkante) an die Wand
        L = raum.wandlaenge(wand)
        an_wand_setzen(probe, layout, wand, L / 2)
        ausdehnung_entlang = probe.ausdehnung[0] if wand in ("unten", "oben") else probe.ausdehnung[1]
        halb = ausdehnung_entlang / 2
        if L < 2 * halb:
            continue
        for pos in _stellen_an_wand(m, layout, wand, halb, L):
            an_wand_setzen(probe, layout, wand, pos)
            plaetze.append((probe.x, probe.y, probe.rot, f"Wand „{wand}“"))
    if m.typ == "schreibtisch":                           # Kommandoposition: in der Ecke, Rücken zur Wand, Blick in den Raum
        from .regeln import STUHL_ZURUECK                 # (H16 erlaubt sie – angeboten hat sie bisher nur der Zufall)
        b, t = raum.breite, raum.tiefe
        for wand, (nx, ny) in WAND_NORMALE.items():
            probe.rot = VEKTOR_ROT[(nx, ny)]
            dx, dy = probe.ausdehnung
            ab = STUHL_ZURUECK + 0.02
            if nx:
                x = ab + dx / 2 if nx > 0 else b - ab - dx / 2
                stellen = [(x, dy / 2), (x, t - dy / 2)]
            else:
                y = ab + dy / 2 if ny > 0 else t - ab - dy / 2
                stellen = [(dx / 2, y), (b - dx / 2, y)]
            plaetze += [(x, y, probe.rot, f"Ecke, Rücken zur Wand „{wand}“") for x, y in stellen]
    if m.typ in FREI_STEHEND:                             # frei im Raum, vier Blickrichtungen
        for rot in (0, 90, 180, 270):
            probe.rot = rot
            dx, dy = probe.ausdehnung
            y = dy / 2
            while y <= raum.tiefe - dy / 2 + 1e-9:
                x = dx / 2
                while x <= raum.breite - dx / 2 + 1e-9:
                    plaetze.append((x, y, rot, "frei im Raum"))
                    x += SCHRITT_FREI
                y += SCHRITT_FREI
    return plaetze


PLAN_BUDGET = 12          # × iterationen: so viele Anordnungen darf der Plan prüfen (halb fürs Stellen, halb fürs Nachrücken).
                          # Wenige Möbel = viele Varianten; ein volles Wohnzimmer mit 14 Stücken = eine, dafür nicht minutenlang
STRAHL_MAX = 40
VARIANTEN_NACHRUECKEN = 12
JE_ELTERN = 8             # so viele Plätze je Teil-Plan laufen weiter (letztes Stück: nur der beste) – sonst besteht der
                          # Strahl bald nur noch aus Varianten derselben Idee


PLAN_GUT = 20.0           # Kosten (100 − Score + Alltag), unter denen eine zweite Strahlsuche kaum noch etwas findet
VIELFALT = ((4, 1.0), (8, 0.6))          # (teiler, Anteil am Budget) – zwei Strahlsuchen: höchstens 1/4 bzw. 1/8 der Teil-Pläne mit demselben Platz fürs Ankermöbel. Die erste vertieft
                          # wenige Plätze, die zweite verfolgt doppelt so viele (mein_zimmer: 54,0 → 60,8 Punkte) – jede findet
                          # Zimmer, die die andere verpasst


def plaene(layout: Layout, gewichte: Optional[dict[str, float]] = None, zusatzkosten=None, budget: int = 15000,
           protokoll: Optional[list] = None, merker=None) -> list[Layout]:
    """Konstruktive Pläne ohne Zufall, bester zuerst (zwei Strahlsuchen, siehe VIELFALT und _strahlsuche)."""
    funde = []
    for teiler, anteil in VIELFALT:
        breite, strahl = _strahlsuche(layout, gewichte, zusatzkosten, int(budget * anteil), merker, teiler)
        funde += strahl
        if breite <= teiler or strahl[0][0] < PLAN_GUT:        # nur ein Plan je Platz (die zweite wäre dieselbe) oder schon gut
            break
    funde.sort(key=lambda t: t[0])
    if protokoll is not None:
        protokoll += funde[0][2]
    return [lay for _, lay, _ in funde]


def _strahlsuche(layout: Layout, gewichte, zusatzkosten, budget: int, merker, teiler: int) -> tuple[int, list[tuple]]:
    """(Strahlbreite, [(Kosten, Plan, Orte)]): Ein Stück nach dem anderen (Ankermöbel zuerst) kommt an die Plätze,
    die mit den schon gestellten Stücken die wenigsten Regelverstöße ergeben. Noch nicht gestellte Stücke sind solange
    „nicht im Raum“.

    Statt nur EINEN Platz je Stück zu behalten, laufen mehrere Teil-Pläne nebeneinander weiter (Strahlsuche): In schmalen
    Zimmern ist der beste Platz fürs Bett allein oft der, an dem danach der Schreibtisch nicht mehr passt.
    budget: so viele Anordnungen dürfen geprüft werden – daraus folgt, wie viele Teil-Pläne weiterlaufen.
    """
    alle = layout.kopie()
    reihenfolge = sorted(_beweglich(alle), key=_reihenfolge)
    fest = {m.name for m in alle.moebel if m.fest}
    aufwand = sum(len(kandidaten_plaetze(m, alle)) for m in reihenfolge)
    breite = max(1, min(STRAHL_MAX, budget // max(1, aufwand)))

    def teil_layout(stand: Layout, namen: set[str]) -> Layout:
        lay = stand.kopie()
        drin = _mit_kindern(stand, namen)
        lay.moebel = [m for m in lay.moebel if m.name in drin]
        kinder_platzieren(lay)
        return lay

    strahl = [(0.0, alle, [])]
    gestellt = set(fest)
    for nr, m in enumerate(reihenfolge):
        gestellt = gestellt | {m.name}
        ganz = nr == len(reihenfolge) - 1
        naechste = []
        for _, stand, orte in strahl:
            lay = teil_layout(stand, gestellt)
            ziel = lay.nach_name(m.name)
            nacht = einzelner_nachttisch(lay, ziel)
            je_platz: dict[tuple, tuple] = {}               # bester Platz je Wandstück: sonst sind alle Varianten Nachbarn
            for x, y, rot, ort in kandidaten_plaetze(ziel, lay):
                ziel.x, ziel.y, ziel.rot = x, y, rot
                for seite in ("links", "rechts") if nacht is not None else (None,):
                    if nacht is not None:
                        nacht.seite = seite
                    kinder_platzieren(lay)
                    erg = bewerte(lay, gewichte, nur_hart_wenn_unmachbar=True)
                    k = gesamtkosten(erg) + (zusatzkosten(lay) if zusatzkosten else 0.0)
                    if merker is not None and ganz:
                        merker.sehen(lay, erg, k)
                    gegend = (rot, round(x / 0.75), round(y / 0.75)) if breite > 1 else ()
                    if gegend not in je_platz or k < je_platz[gegend][0] - 1e-9:
                        je_platz[gegend] = (k, x, y, rot, ort, seite)
            weiter = breite if nr == 0 else 1 if ganz else JE_ELTERN
            for k, x, y, rot, ort, seite in sorted(je_platz.values(), key=lambda p: p[0])[:weiter]:
                neu = stand.kopie()
                n = neu.nach_name(m.name)
                n.x, n.y, n.rot = x, y, rot
                if seite is not None:
                    neu.nach_name(nacht.name).seite = seite
                naechste.append((k, neu, orte + [(m.name, ort)]))
        if naechste:
            strahl = _vielfaeltig(sorted(naechste, key=lambda z: z[0]), reihenfolge[0].name, breite, teiler)
    for _, lay, _ in strahl:
        kinder_platzieren(lay)
    return breite, strahl


def nachruecken(layout: Layout, kosten, budget: list, gewichte: Optional[dict[str, float]] = None) -> tuple[float, Layout]:
    """Jedes Stück noch einmal an alle Plätze setzen, jetzt wo die anderen stehen – bis sich nichts mehr verbessert oder das
    Budget ([Anzahl], wird heruntergezählt) aufgebraucht ist. Der Plan stellt eins nach dem anderen; das letzte Stück passt oft erst,
    wenn ein früheres 5 cm rückt."""
    bestes = layout.kopie()
    k_best = kosten(bestes, bewerte(bestes, gewichte, nur_hart_wenn_unmachbar=True))
    besser = True
    while besser and budget[0] > 0:
        besser = False
        for name in [m.name for m in sorted(_beweglich(bestes), key=_reihenfolge)]:
            lay = bestes.kopie()
            ziel, nacht = lay.nach_name(name), einzelner_nachttisch(lay, lay.nach_name(name))
            fund = None
            if budget[0] <= 0:
                break
            for x, y, rot, _ in kandidaten_plaetze(ziel, bestes):
                budget[0] -= 1
                ziel.x, ziel.y, ziel.rot = x, y, rot
                for seite in ("links", "rechts") if nacht is not None else (None,):
                    if nacht is not None:
                        nacht.seite = seite
                    kinder_platzieren(lay)
                    k = kosten(lay, bewerte(lay, gewichte, nur_hart_wenn_unmachbar=True))
                    if k < k_best - 1e-6:
                        k_best, fund = k, (x, y, rot, seite)
            if fund:
                ziel.x, ziel.y, ziel.rot = fund[:3]
                if nacht is not None:
                    nacht.seite = fund[3]
                kinder_platzieren(lay)
                bestes, besser = lay, True
    return k_best, bestes


def _vielfaeltig(teilplaene: list[tuple], anker: str, breite: int, teiler: int) -> list[tuple]:
    """Die besten `breite` Teil-Pläne – aber höchstens jeder `teiler`-te mit demselben Platz fürs Ankermöbel. Sonst bestehen sie bald
    aus lauter Varianten einer einzigen Idee (Lampe links, Lampe rechts), und ist die eine Sackgasse, sind es alle."""
    hoechstens, zahl, aus, rest = max(1, math.ceil(breite / teiler)), {}, [], []
    for t in teilplaene:
        a = t[1].nach_name(anker)
        platz = (a.rot, round(a.x / 0.75), round(a.y / 0.75))
        zahl[platz] = zahl.get(platz, 0) + 1
        (aus if zahl[platz] <= hoechstens else rest).append(t)
    return sorted((aus + rest)[:breite], key=lambda t: t[0])


def planen(layout: Layout, gewichte: Optional[dict[str, float]] = None, zusatzkosten=None,
           protokoll: Optional[list] = None) -> Layout:
    """Der beste konstruktive Plan (siehe plaene)."""
    return plaene(layout, gewichte, zusatzkosten, protokoll=protokoll)[0]


def begruende(layout: Layout, gewichte: Optional[dict[str, float]] = None, zusatzkosten=None,
              typen: tuple = ("bett", "sofa", "schreibtisch", "schrank", "esstisch")) -> list[str]:
    """Warum steht ein Ankermöbel genau hier? Vergleicht mit dem besten Platz an einer ANDEREN Wand und nennt
    die Regeln, die dort schlechter erfüllt wären."""
    from .modell import WAND_NORMALE
    erg0 = bewerte(layout, gewichte)
    titel = {r.id: r.titel for r in erg0.regeln}
    saetze = []
    for m in layout.moebel:
        if m.typ not in typen or m.fest or m.gehoert_zu:
            continue
        hinten = m.vorne if m.typ in VORNE_ZUR_WAND else (-m.vorne[0], -m.vorne[1])     # Seite an der Wand
        jetzt = next((w for w, n in WAND_NORMALE.items() if (-n[0], -n[1]) == hinten), None)
        bester = None
        lay = layout.kopie()
        ziel = lay.nach_name(m.name)
        for x, y, rot, ort in kandidaten_plaetze(ziel, lay):
            if jetzt and ort == f"Wand „{jetzt}“":
                continue
            ziel.x, ziel.y, ziel.rot = x, y, rot
            kinder_platzieren(lay)
            e = bewerte(lay, gewichte)
            k = gesamtkosten(e) + (zusatzkosten(lay) if zusatzkosten else 0.0)
            if bester is None or k < bester[0]:
                bester = (k, ort, e)
        if bester is None:
            continue
        _, ort, e_alt = bester
        diff = []
        for rid, s_alt in e_alt.strafen.items():
            s_jetzt = erg0.strafen.get(rid, 0.0)
            r = next(r for r in e_alt.regeln if r.id == rid)
            gew = HART if r.kategorie == "hart" else (gewichte or {}).get(rid, r.gewicht)
            if s_alt - s_jetzt > 0.05:
                diff.append(((s_alt - s_jetzt) * gew, rid))
        diff.sort(reverse=True)
        hier = f"an der Wand „{jetzt}“" if jetzt else "frei im Raum"
        if diff:
            gruende = ", ".join(f"{titel.get(rid, rid)} ({rid})" for _, rid in diff[:3])
            saetze.append(f"{m.name} steht {hier}: {ort} wäre schlechter wegen {gruende}.")
        else:
            saetze.append(f"{m.name} steht {hier} (gleich gut wie {ort}).")
    return saetze


# ------------------------------------------------------------------ Simulated Annealing
def optimiere(layout: Layout, iterationen: int = 3000, neustarts: int = 6,
              gewichte: Optional[dict[str, float]] = None, seed: Optional[int] = None,
              anzahl_ergebnisse: int = 3, ausgabe: bool = True,
              zusatzkosten=None, mit_plan: bool = True, merker=None) -> list[tuple[Layout, Ergebnis]]:
    """Gibt die besten, voneinander verschiedenen Layouts zurück (bestes zuerst).

    zusatzkosten: optionale Funktion Layout -> Kosten, die zu den Regelkosten addiert wird
    (z. B. „Möbel sollen im Foto sichtbar sein“ beim Einrichten eines leeren Zimmers).
    mit_plan: zuerst einen Plan wie ein Mensch machen (`planen`) und nur verbessern; die Zufallssuche läuft
              zusätzlich und gewinnt nur, wenn sie nach den Regeln deutlich besser ist.
    seed: None = fester Standard-Seed → gleiches Zimmer, gleiches Ergebnis.
    merker: optional alltag.Merker – sieht jede geprüfte Anordnung (für die Begründung der Kompromisse).
    """
    rng = random.Random(STANDARD_SEED if seed is None else seed)
    kandidaten: list[tuple[float, Layout, Ergebnis]] = []
    t_start, t_ende = 6.0, 0.03

    def kosten(lay: Layout, erg: Ergebnis) -> float:
        k = gesamtkosten(erg) + (zusatzkosten(lay) if zusatzkosten else 0.0)
        if merker is not None:
            merker.sehen(lay, erg, k)
        return k

    def klettern(lay: Layout, schritte: int, weite: float) -> tuple[float, Layout, Ergebnis]:
        """Nur Verbesserungen annehmen. Ist die Anordnung nicht machbar, zählen trotzdem auch die weichen Regeln – sonst
        bliebe in zu kleinen Zimmern irgendein Grundriss stehen."""
        bestes, e_best = lay, bewerte(lay, gewichte)
        k_best = kosten(bestes, e_best)
        for _ in range(schritte):
            neu = _nachbar(bestes, rng, weite)
            e_neu = bewerte(neu, gewichte, nur_hart_wenn_unmachbar=e_best.machbar)
            k_neu = kosten(neu, e_neu)
            if k_neu < k_best:
                bestes, e_best, k_best = neu, e_neu, k_neu
        return k_best, bestes, e_best

    if mit_plan:
        # Lauf 0: wie ein Innenarchitekt – Ankermöbel zuerst, jedes Stück an den besten Platz (kein Zufall),
        # danach nur noch kleine Verbesserungen. Die Zufallsläufe dürfen das nur schlagen, wenn sie nach den
        # Regeln wirklich besser sind.
        auswahl, budget = [], [PLAN_BUDGET * iterationen // 2]
        for lay in plaene(layout, gewichte, zusatzkosten, budget[0], merker=merker):
            if len(auswahl) < VARIANTEN_NACHRUECKEN and all(deutlich_verschieden(lay, v) for v in auswahl):
                auswahl.append(lay)
        besser = sorted((nachruecken(lay, kosten, budget, gewichte) for lay in auswahl), key=lambda kl: kl[0])
        for _, lay in besser[:2]:
            k_best, bestes, e_best = klettern(lay, iterationen // 4, 0.1)
            kandidaten.append((k_best - PLAN_BONUS, bestes, e_best))
        if ausgabe:
            _, _, e_best = min(kandidaten, key=lambda kle: kle[0])
            print(f"  Plan (Ankermöbel zuerst): Score {e_best.score:5.1f} "
                  f"({'machbar' if e_best.machbar else 'NICHT machbar'})")

    plan_starts = [lay for _, lay in besser] if mit_plan else []
    for lauf in range(neustarts):
        # Lauf 1 beginnt ganz zufällig, die übrigen bei je einem anderen Plan: In vollen Zimmern (14 Stücke) findet die
        # Suche vom Zufall aus nicht mehr in eine gute Ordnung.
        aktuell = plan_starts[lauf - 1].kopie() if 1 <= lauf <= len(plan_starts) else zufallslayout(layout, rng)
        e_akt = bewerte(aktuell, gewichte, nur_hart_wenn_unmachbar=True)
        k_akt = kosten(aktuell, e_akt)
        bestes, e_best, k_best = aktuell, e_akt, k_akt
        for i in range(iterationen):
            anteil = 1 - i / iterationen
            T = t_start * (t_ende / t_start) ** (i / iterationen)
            neu = _nachbar(aktuell, rng, anteil)
            e_neu = bewerte(neu, gewichte, nur_hart_wenn_unmachbar=True)
            k_neu = kosten(neu, e_neu)
            delta = k_neu - k_akt
            if delta < 0 or rng.random() < math.exp(-delta / T):
                aktuell, e_akt, k_akt = neu, e_neu, k_neu
                if k_akt < k_best:
                    bestes, e_best, k_best = aktuell, e_akt, k_akt
        k_best, bestes, e_best = klettern(bestes, iterationen // 4, 0.1)      # Feinschliff
        if ausgabe:
            status = "machbar" if e_best.machbar else "NICHT machbar"
            print(f"  Lauf {lauf + 1}/{neustarts}: Score {e_best.score:5.1f} ({status})")
        kandidaten.append((k_best, bestes, e_best))

    kandidaten.sort(key=lambda kle: kle[0])
    if kandidaten and kandidaten[0][2].machbar:          # letzter Blick: Steht jedes Stück wirklich am besten Platz?
        k, lay = nachruecken(kandidaten[0][1], kosten, [2 * iterationen], gewichte)
        if k < kandidaten[0][0] - 1e-6:
            kandidaten.insert(0, (k, lay, bewerte(lay, gewichte)))
    kandidaten = [(lay, erg) for _, lay, erg in kandidaten]
    # nur deutlich verschiedene Layouts behalten
    vielfalt: list[tuple[Layout, Ergebnis]] = []
    for lay, erg in kandidaten:
        if all(_unterschied(lay, v[0]) > 0.5 for v in vielfalt):
            vielfalt.append((lay, erg))
        if len(vielfalt) >= anzahl_ergebnisse:
            break
    return vielfalt


def deutlich_verschieden(a: Layout, b: Layout, min_weg: float = 0.6, min_flaeche: float = 0.4) -> bool:
    """True, wenn mindestens ein großes Möbel (Bett, Schreibtisch, Schrank …) woanders steht
    (≥ `min_weg` verschoben) oder anders gedreht ist. Kleine Verschiebungen zählen nicht."""
    for m, n in zip(a.moebel, b.moebel):
        if m.gehoert_zu or m.ist_wandobjekt or m.breite * m.tiefe < min_flaeche:
            continue
        if math.hypot(m.x - n.x, m.y - n.y) >= min_weg or m.rot % 360 != n.rot % 360:
            return True
    return False


def _unterschied(a: Layout, b: Layout) -> float:
    return sum(math.hypot(m.x - n.x, m.y - n.y) + (0.5 if m.rot != n.rot else 0)
               for m, n in zip(a.moebel, b.moebel))


# ------------------------------------------------------------------ Minimal-Korrektur
from dataclasses import dataclass as _dataclass, field as _field


@_dataclass
class Aenderung:
    name: str
    typ: str
    von: tuple[float, float]
    nach: tuple[float, float]
    rot_von: int
    rot_nach: int
    gruende: list[str] = _field(default_factory=list)

    @property
    def gedreht(self) -> bool:
        return self.rot_von % 360 != self.rot_nach % 360

    @property
    def strecke(self) -> float:
        return math.dist(self.von, self.nach)

    @property
    def schritt(self) -> str:
        """„1,17 m verschieben, um 90° drehen“ – überall gleich (Auswertung, 3D, Bericht)."""
        t = f"{self.strecke:.2f} m verschieben".replace(".", ",")
        if self.gedreht:
            t += f", um {min((self.rot_nach - self.rot_von) % 360, (self.rot_von - self.rot_nach) % 360)}° drehen"
        return t

    def text(self) -> str:
        return f"{self.name}: {self.schritt}"


def _bewegungskosten(neu: Layout, ist: dict, preis_m: float, preis_drehung: float,
                     grundpreis: float = 0.0) -> float:
    """Aufwand fürs Umstellen: Grundpreis pro angefasstem Möbel + Preis pro Meter + Preis pro Drehung.

    Der Grundpreis sorgt dafür, dass sich kein Möbel für einen Mini-Gewinn bewegt – erst „anpacken“
    kostet etwas, dann zählt jeder Meter.
    """
    k = 0.0
    for m in neu.moebel:
        a = ist.get(m.name)
        if a is None:
            continue
        if m.gehoert_zu:       # Nachttisch & Co. wandern mit dem Elternmöbel mit – kein eigener Aufwand
            continue
        weg = math.dist((m.x, m.y), (a[0], a[1]))
        gedreht = m.rot % 360 != a[2] % 360
        k += preis_m * weg
        if gedreht:
            k += preis_drehung
        if weg > 0.01 or gedreht:
            k += grundpreis
    return k


def _zuruecksetzen(lay: Layout, name: str, pos: tuple) -> Layout:
    test = lay.kopie()
    t = test.nach_name(name)
    t.x, t.y, t.rot = pos
    kinder_platzieren(test)
    return test


def _gruende(mit: Ergebnis, ohne: Ergebnis, name: str = "", vorher: Optional[Ergebnis] = None) -> list[str]:
    """Welche Regeln werden durch diese Änderung gelöst oder besser?

    1) Vergleich mit/ohne genau diese Änderung (nur weiche Regeln – „Keine Überlappung“ wäre bei einer
       Umstellung mehrerer Möbel nur ein Folgeeffekt).
    2) Sonst: Probleme, die dieses Möbel vorher hatte und die jetzt gelöst/besser sind.
    """
    regeln = {r.id: r for r in mit.regeln}

    def text(rid, s_neu):
        return f"{regeln[rid].titel} ({'gelöst' if s_neu < 0.01 else 'besser'})"

    besser = []
    if ohne.machbar or not mit.machbar:
        for rid, s_mit in mit.strafen.items():
            d = ohne.strafen.get(rid, 0.0) - s_mit
            if d > 0.05 and rid in regeln and regeln[rid].kategorie != "hart":
                besser.append((regeln[rid].gewicht * d, text(rid, s_mit)))
    if not besser and vorher is not None:
        for rid, bs in vorher.befunde.items():
            if rid in regeln and any(b.moebel == name for b in bs):
                d = vorher.strafen[rid] - mit.strafen.get(rid, 0.0)
                if d > 0.05:
                    besser.append((regeln[rid].gewicht * d, text(rid, mit.strafen.get(rid, 0.0))))
    besser.sort(key=lambda x: -x[0])
    return [t for _, t in besser] or ["macht Platz für die anderen Änderungen"]


VOLLES_ZIMMER = 7         # ab so vielen eigenständigen Möbeln am Boden …
LAEUFE_VOLL = 3           # … mindestens so viele Suchläufe: Der Plan kann dann nur noch wenige Varianten verfolgen
                          # (Buchbeispiel WZ-S70, 14 Stücke: 1 Lauf 73,9 Punkte, 3 Läufe 93,6)


def korrigiere(ist: Layout, gewichte: Optional[dict[str, float]] = None, iterationen: int = 2500,
               neustarts: int = 3, preis_pro_meter: float = 1.0, preis_drehung: float = 1.0,
               seed: Optional[int] = None, ausgabe: bool = True, zusatzkosten=None,
               grundpreis: float = 2.0, min_weg: float = 0.30, min_gewinn: float = 3.0,
               neu_planen: bool = False, merker=None):
    """Verbessert die JETZIGE Einrichtung mit möglichst wenig Umstellen.

    neu_planen: zusätzlich das Zimmer mit denselben Möbeln von Grund auf neu planen (wie beim Einrichten:
    Plan wie ein Mensch + Suche) und diese Pläne als Startpunkte nehmen. Für „Komplett neu ordnen“ – sonst findet
    die Suche, die vom jetzigen Zustand ausgeht, eine gute ganz andere Anordnung oft nicht.

    zusatzkosten: optionale Funktion Layout -> Kosten (z. B. "nicht in unbekannte Bereiche stellen").
    merker: optional alltag.Merker – sieht jede geprüfte Anordnung (für die Begründung der Kompromisse).

    Jedes angefasste Möbel kostet `grundpreis`, jeder Meter `preis_pro_meter`, jede Drehung
    `preis_drehung` – ein Möbel wird also nur bewegt, wenn es dadurch deutlich besser wird.

    Danach werden alle Änderungen einzeln geprüft (keine „Gimmick“-Vorschläge):
      * Verschiebungen unter `min_weg` (ohne Drehung) werden zurückgenommen –
        außer sie sind nötig, damit eine harte Regel (z. B. Laufweg frei) erfüllt bleibt.
      * Jede Änderung muss für sich mindestens `min_gewinn` Punkte bringen, sonst bleibt das Möbel stehen.
      * Jede übrige Änderung bekommt als Grund die Regeln, die sie löst oder verbessert.
    Rückgabe: (neues Layout, Ergebnis, Liste der Änderungen, Ergebnis vorher)
    """
    rng = random.Random(STANDARD_SEED if seed is None else seed)
    if neu_planen and sum(not (m.gehoert_zu or m.ist_wandobjekt or m.ist_deckenobjekt) for m in _beweglich(ist)) >= VOLLES_ZIMMER:
        neustarts = max(neustarts, LAEUFE_VOLL)
    ist_pos = {m.name: (m.x, m.y, m.rot) for m in ist.moebel}
    e_ist = bewerte(ist, gewichte)

    def kosten(lay, erg):
        k = erg.kosten + _bewegungskosten(lay, ist_pos, preis_pro_meter, preis_drehung, grundpreis)
        k += zusatzkosten(lay) if zusatzkosten else 0.0
        if merker is not None:
            merker.sehen(lay, erg, k)
        return k

    # (Die Suche rechnet bei unmachbaren Anordnungen nur die harten Regeln – damit die Kosten vergleichbar sind, auch hier.)
    bestes_g, e_best_g = ist.kopie(), bewerte(ist, gewichte, nur_hart_wenn_unmachbar=True)
    k_best_g = kosten(bestes_g, e_best_g)

    # 1) Systematisch: jedes bewegliche Möbel probeweise an jede Wand / jede Position (10-cm-Raster)
    for _ in range(2):
        verbessert = False
        for m in _beweglich(bestes_g):
            if m.ist_deckenobjekt:
                continue
            for wand in WAENDE:
                L = bestes_g.raum.wandlaenge(wand)
                halb = m.breite / 2
                pos = halb
                while pos <= L - halb + 1e-9:
                    for tausch in (False, True):     # einzelnen Nachttisch auch auf die andere Seite
                        test = bestes_g.kopie()
                        if tausch:
                            nacht = einzelner_nachttisch(test, m)
                            if nacht is None:
                                continue
                            nacht.seite = "rechts" if nacht.seite == "links" else "links"
                        an_wand_setzen(test.nach_name(m.name), test, wand, pos)
                        kinder_platzieren(test)
                        e_t = bewerte(test, gewichte, nur_hart_wenn_unmachbar=True)
                        k_t = kosten(test, e_t)
                        if k_t < k_best_g - 1e-6:
                            bestes_g, k_best_g, e_best_g, verbessert = test, k_t, e_t, True
                    pos += 0.1
        if not verbessert:
            break
    neue_plaene = []
    if neu_planen:
        neue_plaene = optimiere(ist, iterationen=iterationen, neustarts=max(2, neustarts), gewichte=gewichte, seed=seed,
                                anzahl_ergebnisse=3, ausgabe=False, zusatzkosten=zusatzkosten, merker=merker)
        for lay, _ in neue_plaene:
            e_p = bewerte(lay, gewichte, nur_hart_wenn_unmachbar=True)
            k_p = kosten(lay, e_p)
            if k_p < k_best_g - 1e-6:
                bestes_g, k_best_g, e_best_g = lay.kopie(), k_p, e_p
    start = bestes_g.kopie()
    e_start = bewerte(start, gewichte, nur_hart_wenn_unmachbar=True)

    # 2) Simulated Annealing zum Feinschliff
    t_start, t_ende = 3.0, 0.02
    for lauf in range(neustarts):
        aktuell, e_akt = start.kopie(), e_start
        k_akt = kosten(aktuell, e_akt)
        bestes, k_best, e_best = aktuell, k_akt, e_akt
        for i in range(iterationen):
            anteil = 1 - i / iterationen
            T = t_start * (t_ende / t_start) ** (i / iterationen)
            neu = _nachbar(aktuell, rng, 0.25 + 0.5 * anteil)
            e_neu = bewerte(neu, gewichte, nur_hart_wenn_unmachbar=True)
            k_neu = kosten(neu, e_neu)
            if k_neu < k_akt or rng.random() < math.exp(-(k_neu - k_akt) / T):
                aktuell, e_akt, k_akt = neu, e_neu, k_neu
                if k_akt < k_best:
                    bestes, k_best, e_best = aktuell, k_akt, e_akt
        if ausgabe:
            print(f"  Lauf {lauf + 1}/{neustarts}: Score {e_best.score:5.1f}"
                  f"{'' if e_best.machbar else ' (NICHT machbar)'}")
        if k_best < k_best_g:
            bestes_g, k_best_g, e_best_g = bestes, k_best, e_best

    # ---- Nur sinnvolle Änderungen behalten -------------------------------------------
    def regelkosten(lay, erg):          # ohne Umstell-Aufwand: wie gut ist das Zimmer?
        return erg.kosten + (zusatzkosten(lay) if zusatzkosten else 0.0)

    def bewegt(lay):
        out = []
        for m in lay.moebel:
            if m.gehoert_zu:
                continue
            a = ist_pos[m.name]
            weg = math.dist((m.x, m.y), (a[0], a[1]))
            if weg > 0.01 or m.rot % 360 != a[2] % 360:
                out.append((weg, m.rot % 360 != a[2] % 360, m.name))
        return sorted(out)              # kleinste Bewegung zuerst prüfen

    def aufraeumen(lay, erg):
        """Nimmt Mini-Verschiebungen und Änderungen ohne echten Gewinn zurück."""
        geaendert = True
        while geaendert:
            geaendert = False
            for weg, gedreht, name in bewegt(lay):
                test = _zuruecksetzen(lay, name, ist_pos[name])
                e_t = bewerte(test, gewichte)
                if erg.machbar and not e_t.machbar:
                    continue            # Änderung ist nötig (harte Regel)
                mini = weg < min_weg and not gedreht
                gewinn = regelkosten(test, e_t) - regelkosten(lay, erg)
                if mini or gewinn < min_gewinn:
                    lay, erg, geaendert = test, e_t, True
                    break               # Liste neu aufbauen, Möbel beeinflussen sich gegenseitig
        return lay, erg

    # Kandidaten: (a) schrittweise verbesserte Einrichtung, (b) komplett neue gute Anordnungen,
    # von denen nur so viel übernommen wird, wie sich lohnt. Gewinner = beste Bilanz aus Zimmer + Aufwand.
    kandidaten = [aufraeumen(bestes_g, bewerte(bestes_g, gewichte))]
    # (Mit neu_planen gibt es sie schon – ein zweites Mal suchen brachte nichts und kostete ein Viertel der Zeit.)
    ziele = neue_plaene or optimiere(ist, iterationen=max(600, iterationen // 2), neustarts=neustarts + 1,
                                     gewichte=gewichte, seed=rng.randrange(10 ** 9), anzahl_ergebnisse=3, ausgabe=False,
                                     zusatzkosten=zusatzkosten, merker=merker)
    for ziel, e_ziel in ziele:
        if e_ist.machbar and not e_ziel.machbar:
            continue
        kandidaten.append(aufraeumen(ziel, e_ziel))
    kandidaten.append((ist.kopie(), e_ist))
    bestes_g, e_best_g = min(kandidaten, key=lambda le: (not le[1].machbar, kosten(le[0], le[1])))

    aenderungen = []
    for m in bestes_g.moebel:
        x0, y0, r0 = ist_pos[m.name]
        if m.gehoert_zu:        # Nachttisch & Co. drehen nur, wenn das Elternmöbel gedreht wird
            p = bestes_g.nach_name(m.gehoert_zu)
            if p is not None and p.rot % 360 == ist_pos[p.name][2] % 360:
                r0 = m.rot
        if math.dist((m.x, m.y), (x0, y0)) > 0.08 or (r0 % 360 != m.rot % 360):
            if m.gehoert_zu:
                gruende = [f"wandert mit {m.gehoert_zu}"]
            else:
                ohne = bewerte(_zuruecksetzen(bestes_g, m.name, (x0, y0, r0)), gewichte)
                gruende = _gruende(e_best_g, ohne, m.name, e_ist)
            aenderungen.append(Aenderung(m.name, m.typ, (round(x0, 2), round(y0, 2)), (round(m.x, 2), round(m.y, 2)),
                                         r0, m.rot, gruende))
    return bestes_g, e_best_g, aenderungen, e_ist
