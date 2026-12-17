"""
LEERES ZIMMER EINRICHTEN – Foto eines leeren Raums rein, eingerichtetes Zimmer + Einkaufsliste raus.

Ablauf
------
1. Vermessen:   foto3d.py bestimmt aus dem Foto Raumgröße, Tür, Fenster und die Kamera.
2. Auswählen:   Je nach Raumtyp und Raumgröße wird aus dem Produktkatalog (produkte.json) eine Einrichtung
                zusammengestellt – nach den Regeln der Buch-Regelbasis (z. B. gepolstertes Kopfteil, zwei runde
                Nachttische, runder Couchtisch, keine Pflanzen/Spiegel/Bildschirme im Schlafzimmer, mehrere
                niedrige Lichtquellen, alle fünf Elemente im Raum).
3. Platzieren:  Der vorhandene Optimierer (optimierer.py) stellt die Möbel mit der Regelbasis (regeln.py)
                so, dass Kommandoposition, Chi-Fluss, Laufwege usw. stimmen. Passt etwas nicht in den Raum,
                wird das unwichtigste Stück weggelassen.
4. Zeichnen:    render3d.py zeichnet die Möbel maßstabsgetreu ins Foto.
5. Einkaufen:   katalog.py schreibt die nummerierte Einkaufsliste mit Shop-Links (Affiliate) und der
                Begründung zu jedem Produkt.

Ehrliche Grenzen
----------------
• Das Bild ist eine 3D-Skizze im Foto, kein Foto-Realismus (optional: fengshui/realistisch.py).
• Die Links führen zur Shop-Suche nach einem passenden Produkt-Typ, solange in produkte.json kein
  bestimmtes Produkt verlinkt ist. Preise sind grobe Richtpreise.
• Maße aus einem Foto sind auf etwa ±10–20 cm genau – vor dem Kauf nachmessen.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, replace
from typing import Callable, Optional

from .alltag import Merker
from .bewertung import Ergebnis, bewerte
from .regelplan import fakten as regel_fakten
from .regelplan import ort_kosten, uebernehmen
from .katalog import (ELEMENT_NAME, STILE, Position, Produkt, bild_als_daten, einkaufsliste_daten,
                      einkaufsliste_html, einkaufsliste_text, hex_zu_rgb, lade_produkte, lade_shops)
from .modell import DECKENOBJEKTE, FLACH, VEKTOR_WAND, WANDOBJEKTE, Bewohner, Layout, Moebel
from .optimierer import begruende, kinder_platzieren, optimiere

BETTGROESSEN = ["bett-90", "bett-120", "bett-140", "bett-160", "bett-180"]
MAX_KLEINER = 3           # so viele andere Stücke (Tisch, Schrank, Sofa …) dürfen eine Stufe kleiner werden (katalog: kleiner)
MAX_BETT_KLEINER = 2      # höchstens zwei Größen schmaler (160 → 120), dann lieber Stücke weglassen
WAND_STRAFE = 450.0       # Möbel steckt laut Foto in einer Wand/einem Pfosten: schlimmer als jeder Alltags-Mangel (höchstens
                          # ~300 Punkte), aber lösbar – darum unter dem Sockel der harten Regeln (bewertung.HART_SOCKEL)
KAMERA_STRAFE = 40.0      # je Möbel am Fotostandort: nur fürs Bild – darum weniger als ein versperrter Weg (A01: 120) und viel weniger
                          # als ein Pfosten (Szenarien „Klein“, „Balkon+Pfosten“: Schrank und Kommode galten dort als „im Hindernis“)
KAMERA_FREI = 0.7         # m – um den Fotostandort bleibt alles frei (dort stand man; ein Möbel verdeckt sonst das Bild)
KAMERA_SICHT_NAH = 1.6    # m – so nah vor der Kamera kein hohes Möbel im Blickfeld …
KAMERA_SICHT_WINKEL = 35  # Grad – … innerhalb dieses halben Öffnungswinkels
KAMERA_HOCH = 1.0         # m – ab dieser Höhe verdeckt ein Möbel den Blick

RAUMTYPEN = ("schlafzimmer", "gaestezimmer", "kinderzimmer", "wohnzimmer", "esszimmer", "buero", "studio")
ELEMENTE = ("holz", "feuer", "erde", "metall", "wasser")


# ====================================================================== 1. Auswahl
@dataclass
class Wunsch:
    """Ein Stück der Einrichtung, bevor es platziert ist."""
    pid: str                               # Produkt-ID aus produkte.json
    name: str                              # Name im Grundriss
    prio: int = 1                          # 1 = muss, 2 = soll, 3 = schön zu haben (wird zuerst weggelassen)
    gehoert_zu: Optional[str] = None       # hängt an diesem Möbel (Nachttisch → Bett)
    seite: Optional[str] = None            # "links" | "rechts" | "vorne" | "hinten" | "auf" | "auf_rand" | "unter"
    abstand: float = 0.02
    quer: bool = False                     # Teppich quer legen (lange Seite quer zum Möbel)
    menge: int = 1                         # nur für Zubehör ohne eigenes Möbel im Grundriss
    ort: Optional[str] = None              # Platzierungswunsch aus regelplan.py ("fenster", "ecke" …)
    zusammen: Optional[str] = None         # wird nur zusammen mit diesem Stück weggelassen (Stuhlpaar)


DACHFENSTER_BRUESTUNG = 1.1     # m – höher liegende Fenster gelten als Dachfenster (keine Vorhänge)

def _teppich(raum, wunschgroesse: list[str], produkte: dict) -> Optional[str]:
    """Größten Teppich aus der Wunschliste nehmen, der gut in den Raum passt."""
    kurz = min(raum.breite, raum.tiefe)
    for pid in wunschgroesse:
        if max(produkte[pid].masse[0], produkte[pid].masse[1]) <= kurz - 0.4:
            return pid
    return None


def _plan(raum, bewohner: Bewohner, produkte: dict, mit_tv: bool = True) -> list[Wunsch]:
    """Einrichtungsplan für den Raumtyp – jede Entscheidung folgt einer Regel aus der Buch-Regelbasis."""
    A = raum.breite * raum.tiefe
    kurz, lang = min(raum.breite, raum.tiefe), max(raum.breite, raum.tiefe)
    # Bodenlange Vorhänge nur an normalen Fenstern; Dachfenster (Brüstung hoch, in der Schräge) bekommen keine
    fenster = sum(1 for f in raum.fenster if f.bruestung <= DACHFENSTER_BRUESTUNG)
    rt = raum.raumtyp
    W = Wunsch
    w: list[Wunsch] = []

    if rt in ("schlafzimmer", "gaestezimmer"):
        if bewohner.paar:
            bett = "bett-180" if (A >= 15 and kurz >= 3.4) else "bett-160"
        else:
            bett = "bett-90" if A < 8 else "bett-120" if A < 10 else "bett-140" if A < 17 else "bett-160"
        bb = produkte[bett].masse[0]
        w += [W(bett, "Bett", 1),
              W("nachttisch-rund", "Nachttisch links", 2, "Bett", "links"),
              W("nachttisch-rund", "Nachttisch rechts", 2, "Bett", "rechts"),
              W("schrank-100" if A < 9 else "schrank-150" if A < 15 else "schrank-200", "Kleiderschrank", 1),
              W("tischleuchte", "Leuchte links", 2, "Nachttisch links", "auf"),
              W("tischleuchte", "Leuchte rechts", 2, "Nachttisch rechts", "auf")]
        t = _teppich(raum, ["teppich-200x290"] if bb > 1.75 else ["teppich-160x230", "teppich-140x200"]
                     if bb > 1.15 else ["teppich-140x200"], produkte)
        if t:
            w.append(W(t, "Teppich", 2, "Bett", "unter", abstand=0.55, quer=True))
        if A >= 11:
            w.append(W("kommode-100", "Kommode", 3))
        w.append(W("bild-landschaft", "Bild", 3))
        if A >= 10:
            w.append(W("stehleuchte", "Stehleuchte", 3))
        if bewohner.pflanzen_sind_freunde:                     # Buch: sonst keine Pflanzen im Schlafzimmer
            w.append(W("pflanze-monstera", "Monstera", 3))
        if fenster:
            w.append(W("vorhang-verdunkelung", "Vorhänge", 2, menge=fenster))
        w.append(W("bettwaesche-hell", "Bettwäsche", 2))

    elif rt == "kinderzimmer":
        w += [W("bett-90", "Bett", 1),
              W("nachttisch-rund", "Nachttisch", 2, "Bett", "links"),
              W("schrank-100", "Kleiderschrank", 1),
              W("schreibtisch-100", "Schreibtisch", 2),
              W("stuhl-buero", "Schreibtischstuhl", 2, "Schreibtisch"),
              W("tischleuchte", "Nachtlicht", 2, "Nachttisch", "auf")]
        t = _teppich(raum, ["teppich-140x200"], produkte)
        if t:
            w.append(W(t, "Teppich", 3, "Bett", "unter", abstand=0.9, quer=False))
        w += [W("regal-niedrig", "Regal", 3), W("stehleuchte", "Stehleuchte", 3),
              W("pflanze-geldbaum", "Geldbaum", 3), W("bild-landschaft", "Bild", 3)]
        if fenster:
            w.append(W("vorhang-verdunkelung", "Vorhänge", 2, menge=fenster))
        w.append(W("bettwaesche-hell", "Bettwäsche", 2))

    elif rt == "wohnzimmer":
        sofa = "sofa-3" if (A >= 16 and lang >= 3.8) else "sofa-2"
        st = produkte[sofa].masse[1]
        w += [W(sofa, "Sofa", 1),
              W("couchtisch-rund", "Couchtisch", 1, "Sofa", "vorne", abstand=0.45),
              # Sessel seitlich am Couchtisch, Blick zum Tisch – nie mit dem Rücken zum Sofa oder in Sofa-Richtung
              W("sessel", "Sessel", 2, "Couchtisch", "flanke_rechts", abstand=0.35)]
        t = _teppich(raum, ["teppich-200x290", "teppich-160x230"] if A >= 16 else ["teppich-160x230"], produkte)
        if t:
            w.append(W(t, "Teppich", 2, "Sofa", "unter", abstand=st / 2 + 0.45 + 0.3, quer=True))
        w.append(W("sideboard-160" if A >= 14 else "kommode-100", "Sideboard", 2))
        w += [W("stehleuchte", "Stehleuchte", 2),
              W("pflanze-monstera", "Monstera", 2),
              W("pflanze-geldbaum", "Geldbaum", 3, "Monstera", "rechts", abstand=0.1),
              W("tischleuchte", "Tischleuchte", 3, "Sideboard", "auf"),
              W("pendelleuchte-rund", "Pendelleuchte", 3, "Couchtisch", "auf")]
        if mit_tv:
            w.append(W("tv-lowboard", "TV-Lowboard", 3))
        w += [W("spiegel-wand", "Spiegel", 3), W("bild-landschaft", "Bild", 3)]
        if A >= 22:
            w.append(W("sessel", "Sessel 2", 3, "Couchtisch", "flanke_links", abstand=0.35))
        if fenster:
            w.append(W("vorhang-leicht", "Vorhänge", 2, menge=fenster))
        w.append(W("obstschale", "Obstschale", 3, "Couchtisch"))

    elif rt == "esszimmer":
        gross = A >= 16 and kurz >= 3.6
        tisch, n = ("esstisch-rund-130" if gross else "esstisch-rund-110"), 4      # gerade Anzahl, rundherum
        w.append(W(tisch, "Esstisch", 1))
        w += [W("stuhl-ess", f"Stuhl {i + 1}", 1, "Esstisch") for i in range(n)]
        w += [W("pendelleuchte-rund", "Pendelleuchte", 2, "Esstisch", "auf"),
              W("sideboard-160" if lang >= 3.4 else "kommode-100", "Sideboard", 2),
              W("pflanze-monstera", "Monstera", 2)]
        t = _teppich(raum, ["teppich-rund-200", "teppich-rund-160"] if gross else ["teppich-rund-200"], produkte)
        if t and produkte[t].masse[0] >= produkte[tisch].masse[0] + 0.8:
            w.append(W(t, "Teppich", 3, "Esstisch", "unter", abstand=0.0))
        w += [W("tischleuchte", "Tischleuchte", 3, "Sideboard", "auf"),
              W("stehleuchte", "Stehleuchte", 3),
              W("spiegel-wand", "Spiegel", 3),
              W("bild-froehlich", "Bild", 3)]
        if fenster:
            w.append(W("vorhang-leicht", "Vorhänge", 3, menge=fenster))
        w.append(W("obstschale", "Obstschale", 2, "Esstisch"))

    elif rt == "buero":
        tisch = "schreibtisch-120" if A < 8 else "schreibtisch-140" if A < 13 else "schreibtisch-160"
        w += [W(tisch, "Schreibtisch", 1),
              W("stuhl-buero", "Schreibtischstuhl", 1, "Schreibtisch"),
              W("regal-niedrig", "Regal", 2),
              W("stehleuchte-uplight", "Deckenfluter", 2),
              W("pflanze-monstera", "Monstera", 2),
              W("tischleuchte", "Tischleuchte", 3, "Regal", "auf"),
              W("pflanze-geldbaum", "Geldbaum", 3, "Monstera", "rechts", abstand=0.1),
              W("bild-landschaft", "Bild", 3),
              W("pinnwand", "Pinnwand", 3)]
        if A >= 10:
            w.append(W("kommode-100", "Kommode", 3))
        if A >= 12:
            w.append(W("sessel", "Lesesessel", 3))

    elif rt == "studio":
        st = produkte["sofa-2"].masse[1]
        w += [W("bett-140", "Bett", 1),
              W("nachttisch-rund", "Nachttisch links", 2, "Bett", "links"),
              W("nachttisch-rund", "Nachttisch rechts", 3, "Bett", "rechts"),
              W("sofa-2", "Sofa", 1),
              W("couchtisch-rund", "Couchtisch", 2, "Sofa", "vorne", abstand=0.45),
              W("schrank-150" if A >= 20 else "schrank-100", "Kleiderschrank", 1),
              W("tischleuchte", "Leuchte links", 2, "Nachttisch links", "auf"),
              W("stehleuchte", "Stehleuchte", 2)]
        t = _teppich(raum, ["teppich-160x230"], produkte)
        if t:
            w.append(W(t, "Teppich", 3, "Sofa", "unter", abstand=st / 2 + 0.45 + 0.3, quer=True))
        w += [W("sessel", "Sessel", 3, "Couchtisch", "flanke_rechts", abstand=0.35), W("bild-landschaft", "Bild", 3)]
        if fenster:
            w.append(W("vorhang-verdunkelung", "Vorhänge", 2, menge=fenster))
        w.append(W("bettwaesche-hell", "Bettwäsche", 2))
    else:
        raise ValueError(f"Einrichten gibt es für: {', '.join(RAUMTYPEN)} – nicht für '{rt}'.")
    return w


# ====================================================================== 2. Platzierung
EXTRA_STOERT = 6.0      # Score-Punkte: so viel besser ohne das Zusatzstück → es bleibt weg („weniger ist mehr“, OR-04)


@dataclass
class Einrichtung:
    layout: Layout
    ergebnis: Ergebnis
    positionen: list[Position]
    aussehen: dict = field(default_factory=dict)        # Möbelname -> Farben/Variante fürs Bild
    deko: list = field(default_factory=list)            # Vorhänge (nur im Bild, kein Möbel im Grundriss)
    elemente: dict = field(default_factory=dict)        # Element -> Produkte
    hinweise: list[str] = field(default_factory=list)
    weggelassen: list[str] = field(default_factory=list)
    neu: set = field(default_factory=set)               # Namen der neu gestellten Möbel
    stil: str = "natur"
    budget: str = "mittel"
    regeln: list[str] = field(default_factory=list)     # angewandte Einrichtungsregeln (E-…)
    merker: object = None                               # alltag.Merker der Suche (für die Begründung der Kompromisse)

    @property
    def nummern(self) -> dict[str, int]:
        return {name: p.nr for p in self.positionen for name in p.moebel}

    def summe(self) -> float:
        return sum(p.preis(self.budget) for p in self.positionen)

    def text(self, shops: Optional[dict] = None) -> str:
        r = self.layout.raum
        z = [f"EINRICHTUNG ({r.raumtyp}, {r.breite:.2f} × {r.tiefe:.2f} m) – Feng-Shui-Score {self.ergebnis.score_text()}/100"
             + ("" if self.ergebnis.machbar else "  ⚠ nicht alle praktischen Regeln erfüllt"), ""]
        z.append("DIE FÜNF ELEMENTE")
        for el in ELEMENTE:
            z.append(f"  {ELEMENT_NAME[el]:<7} {', '.join(self.elemente.get(el, [])) or '–'}")
        z.append("")
        z.append(einkaufsliste_text(self.positionen, shops or lade_shops(), self.stil, self.budget))
        if self.hinweise:
            z += ["", "HINWEISE"] + [f"  • {h}" for h in self.hinweise]
        if self.regeln:
            z += ["", "ANGEWANDTE EINRICHTUNGSREGELN (einrichtungsregeln.py): " + ", ".join(self.regeln)]
        return "\n".join(z)


def _moebel_aus(wunsch: Wunsch, p: Produkt) -> Moebel:
    b, t, h = p.masse
    if wunsch.quer:
        b, t = max(b, t), min(b, t)
    typ = p.typ
    m = Moebel(typ, breite=b, tiefe=t, hoehe=h, name=wunsch.name, rund=p.rund)
    if wunsch.gehoert_zu:
        m.gehoert_zu, m.seite, m.abstand = wunsch.gehoert_zu, wunsch.seite, wunsch.abstand
    return m


def _regeln_anwenden(raum, bewohner: Bewohner, wuensche: list[Wunsch], produkte: dict, hinweise: list[str],
                     mit_tv: bool, angaben: Optional[dict]) -> tuple[list[Wunsch], dict[str, str], list[str], set[str]]:
    """Einrichtungsregeln (einrichtungsregeln.py, über regelplan.py) auf den Grundplan anwenden:
    fehlende Stücke dazu, Produkte tauschen (z. B. großes Bild), Verbotenes weglassen, Orte vormerken."""
    u = uebernehmen(wuensche, regel_fakten(raum, bewohner, mit_tv, angaben), produkte)
    neu: list[Wunsch] = []
    for w in wuensche:
        if w.name in u.ohne_namen:
            continue
        neu.append(replace(w, pid=u.ersetzt[w.name]) if w.name in u.ersetzt else w)
    for n in u.neu:
        neu.append(Wunsch(n.pid, n.name, n.prio, n.gehoert_zu, n.seite, n.abstand, ort=n.ort, zusammen=n.zusammen))
    orte = {w.name: w.ort for w in neu if w.ort}
    orte.update(u.orte)
    hinweise += [h for h in u.hinweise if h not in hinweise]
    return neu, orte, u.regeln, {n.name for n in u.neu}


def _braucht_boden(p: Produkt) -> bool:
    """Steht das Stück auf dem Boden im Weg? (Bilder, Leuchten auf Tischen, Teppiche, Zubehör: nein)"""
    return p.typ != "zubehoer" and p.typ not in WANDOBJEKTE | DECKENOBJEKTE | FLACH


def _eine_stufe_kleiner(wuensche: list[Wunsch], problem: set, produkte: dict) -> Optional[str]:
    """Ein Möbel, das (oder dessen Anhängsel) eine harte Regel verletzt, gegen das nächstkleinere Stück tauschen.
    Gibt den Hinweistext zurück, None = nichts zu verkleinern. Das Bett hat seine eigene Regel (BETTGROESSEN)."""
    for w in sorted(wuensche, key=lambda w: w.prio):
        p = produkte[w.pid]
        if not p.kleiner or p.kleiner not in produkte or not (_abhaengige(wuensche, w.name) & problem):
            continue
        neu = produkte[p.kleiner]
        w.pid = neu.id
        if neu.plaetze:
            stuehle = [x for x in wuensche if x.gehoert_zu == w.name and produkte[x.pid].typ == "stuhl"]
            for x in stuehle[neu.plaetze:]:
                wuensche.remove(x)
        return f"{w.name} eine Stufe kleiner gewählt ({neu.name} statt {p.name}) – sonst passt es hier nicht."
    return None


def _abhaengige(wuensche: list[Wunsch], name: str) -> set[str]:
    weg = {name}
    geaendert = True
    while geaendert:
        geaendert = False
        for w in wuensche:
            if w.gehoert_zu in weg and w.name not in weg:
                weg.add(w.name)
                geaendert = True
    return weg


def _wand_konflikte(lay: Layout, abstand: float = 0.25, fenster_abstand: float = 0.45) -> float:
    """Praktisch (steht nicht im Buch): Bilder/Spiegel hängen nicht übereinander und nicht hinter dem Vorhang."""
    from . import geometrie as g
    k = 0.0
    wand = [m for m in lay.moebel if m.ist_wandobjekt]
    spannen = []
    for m in wand:
        r = (-m.vorne[0], -m.vorne[1])
        spannen.append((VEKTOR_WAND[r], *g.spanne_quer(m, r)))
    for i, (w1, a1, b1) in enumerate(spannen):
        for w2, a2, b2 in spannen[i + 1:]:
            if w1 == w2 and min(b1, b2) - max(a1, a2) > -abstand:
                k += 1.0
        for f in lay.raum.fenster:
            if f.wand == w1 and min(b1, f.bis) - max(a1, f.von) > -fenster_abstand:
                k += 1.0
    for m in lay.moebel:                    # das TV-Möbel steht mit dem Rücken an einer Wand, nicht quer im Raum
        if m.typ == "tv" and not m.fest:
            k += min(2.0, g.abstand_zur_wand(m, lay.raum, m.hinten) / 0.3)
    return k


def _ort(m: Moebel, layout: Layout) -> str:
    raum = layout.raum
    if m.gehoert_zu:
        wie = {"links": "links neben", "rechts": "rechts neben", "vorne": "vor", "hinten": "hinter",
               "auf": "auf/über", "auf_rand": "auf", "unter": "unter"}.get(m.seite or "", "bei")
        return f"{wie} {m.gehoert_zu}"
    if m.ist_deckenobjekt:
        return "an der Decke"
    x1, y1, x2, y2 = m.rechteck
    abst = {"unten": y1, "oben": raum.tiefe - y2, "links": x1, "rechts": raum.breite - x2}
    wand = VEKTOR_WAND[m.hinten]
    if abst[wand] < 0.15:
        entlang = m.x if wand in ("unten", "oben") else m.y
        return f"an der Wand „{wand}“, Mitte {entlang:.1f} m vom Wandanfang".replace(".", ",")
    naechste = min(abst, key=abst.get)
    if abst[naechste] < 0.15:
        return f"an der Wand „{naechste}“"
    return "frei im Raum"


def einrichten(basis: Layout, stil: str = "natur", budget: str = "mittel",
               gewichte: Optional[dict] = None, iterationen: int = 3000, neustarts: int = 2,
               seed: Optional[int] = None, sichtbar: Optional[Callable] = None, sichtbar_gewicht: float = 4.0,
               mit_tv: bool = True, produkte: Optional[dict] = None, ausgabe: bool = True,
               max_runden: int = 8, mit_regeln: bool = True, angaben: Optional[dict] = None,
               blockiert: Optional[Callable] = None) -> Einrichtung:
    """Richtet den Raum in `basis` ein (leer oder mit schon vorhandenen Möbeln, die stehen bleiben).

    sichtbar: optionale Funktion Rechteck -> Anteil 0..1, der im Foto zu sehen ist. Möbel werden dann
              (mit kleinem Gewicht) lieber dorthin gestellt, wo das Foto sie zeigen kann. Die Feng-Shui-Regeln
              haben immer Vorrang.
    mit_regeln: die Einrichtungsregeln aus einrichtungsregeln.py anwenden (mehr Stücke je nach Raumgröße,
                Deckenhöhe, Fenstern …). False = nur der Grundplan.
    blockiert:  optionale Funktion (Rechteck, Höhe) -> Anteil 0..1, der laut Foto in einer Wand / einem Pfosten
                stecken würde (foto3d.Vermessung.steckt_in_wand). Solche Plätze sind praktisch verboten.
    angaben:    weitere Angaben der Bewohner für die Einrichtungsregeln, z. B. {"gaeste": 4,
                "arbeitet_zuhause": True} – siehe einrichtungsregeln.FAKTEN.
    """
    if stil not in STILE:
        raise ValueError(f"Stil '{stil}' gibt es nicht – möglich: {', '.join(STILE)}")
    produkte = produkte or lade_produkte()
    raum = basis.raum
    if raum.raumtyp not in RAUMTYPEN:
        raise ValueError(f"Einrichten gibt es für: {', '.join(RAUMTYPEN)} – nicht für '{raum.raumtyp}'.")
    hinweise: list[str] = []

    # ---- vorhandene Möbel bleiben stehen; ihre Typen werden nicht noch einmal gekauft
    bestand = [m.kopie() for m in basis.moebel]
    for m in bestand:
        m.fest = True
    vorhandene_typen = {m.typ for m in bestand}
    wuensche = _plan(raum, basis.bewohner, produkte, mit_tv)
    orte: dict[str, str] = {}
    angewandt: list[str] = []
    regel_stuecke: set[str] = set()
    if mit_regeln:
        wuensche, orte, angewandt, regel_stuecke = _regeln_anwenden(raum, basis.bewohner, wuensche, produkte,
                                                                     hinweise, mit_tv, angaben)
    umbenennen: dict[str, str] = {}
    for w in list(wuensche):
        p = produkte[w.pid]
        if p.typ != "zubehoer" and p.typ in vorhandene_typen and not w.gehoert_zu:
            alt = next(m for m in bestand if m.typ == p.typ)
            umbenennen[w.name] = alt.name
            wuensche.remove(w)
            hinweise.append(f"{alt.name} ist schon da – kein neues Stück vom Typ „{p.typ}“ eingeplant.")
    for w in list(wuensche):
        p = produkte[w.pid]
        if p.typ != "zubehoer" and p.typ in vorhandene_typen and w.gehoert_zu:
            wuensche.remove(w)                                  # z. B. Nachttische, wenn schon welche da sind
            continue
        if w.gehoert_zu in umbenennen:
            w.gehoert_zu = umbenennen[w.gehoert_zu]

    def zusatz(lay: Layout) -> float:
        k = 3.0 * _wand_konflikte(lay)
        if orte:
            k += 1.5 * ort_kosten(lay, orte)
        if sichtbar is not None and sichtbar_gewicht > 0:
            for m in lay.moebel:
                if m.fest or m.gehoert_zu or m.ist_deckenobjekt:
                    continue
                k += sichtbar_gewicht * (0.5 if m.ist_wandobjekt else 1.0) * max(0.0, 0.7 - sichtbar(m.rechteck))
        return k + steckt(lay)

    def steckt(lay: Layout) -> float:
        """Kosten für Stücke, die im Foto auf einem Pfosten, Vorsprung oder hinter der Wand ständen – und (viel kleiner) für
        Stücke dort, wo du beim Fotografieren standest."""
        k = 0.0
        foto, sperre = getattr(blockiert, "teile", (blockiert, None))
        for m in lay.moebel if blockiert is not None else ():
            if m.fest or m.ist_deckenobjekt or m.typ in ("teppich", "tischleuchte"):
                continue
            if m.ist_wandobjekt:                # Bild/Spiegel: hängt auf ca. 1,2–1,9 m – nicht über einen Pfosten
                k += WAND_STRAFE * foto(m.rechteck, m.hoehe, hoehen=(1.2, 1.9))
            else:
                k += WAND_STRAFE * foto(m.rechteck, m.hoehe)
                if sperre is not None:
                    k += KAMERA_STRAFE * sperre(m.rechteck, m.hoehe)
        return k

    # ---- platzieren; wenn es nicht passt, das unwichtigste Stück weglassen und noch einmal
    weggelassen: list[str] = []
    lay, erg = None, None
    bett_kleiner = 0
    stuecke_kleiner = 0
    for runde in range(max_runden + MAX_BETT_KLEINER + MAX_KLEINER):
        moebel = [m.kopie() for m in bestand]
        for w in wuensche:
            p = produkte[w.pid]
            if p.typ != "zubehoer":
                moebel.append(_moebel_aus(w, p))
        start = Layout(raum, moebel, basis.bewohner)
        kinder_platzieren(start)
        if ausgabe:
            print(f"  Stelle {sum(1 for m in moebel if not m.fest)} Stücke nach der Regelbasis … "
                  f"(Runde {runde + 1})")
        merker = Merker()                       # je Runde neu: Es sind jedes Mal andere Möbel
        lay, erg = optimiere(start, iterationen=iterationen, neustarts=neustarts, gewichte=gewichte,
                             seed=(seed or 0) + runde, anzahl_ergebnisse=1, ausgabe=False,
                             zusatzkosten=zusatz, merker=merker)[0]
        if erg.machbar:
            break
        # Menschenverstand: Passt das Bett nicht (steht im Eingang, vor der Balkontür …), lieber ein schmaleres
        # Bett als Nachttische, Teppich und Bild wegzulassen.
        bett_probleme = [b for rg in erg.regeln if rg.kategorie == "hart" for b in erg.befunde[rg.id]
                         if b.moebel and b.moebel.startswith("Bett")]
        bett_w = next((w for w in wuensche if w.name == "Bett" and w.pid in BETTGROESSEN), None)
        if bett_probleme and bett_w is not None and BETTGROESSEN.index(bett_w.pid) > 0 and \
                bett_kleiner < MAX_BETT_KLEINER:
            alt = bett_w.pid
            bett_w.pid = BETTGROESSEN[BETTGROESSEN.index(alt) - 1]
            bett_kleiner += 1
            hinweise.append(f"Schmaleres Bett gewählt ({bett_w.pid.split('-')[1]} statt {alt.split('-')[1]} cm "
                            f"Liegefläche) – sonst passt es nicht neben Tür und Fenster.")
            continue
        # Liegen alle harten Verstöße an Möbeln, die ohnehin stehen bleiben (aus dem Foto), hilft Weglassen nicht:
        # Der Raum würde nur leerer, nicht machbarer (Foto: „Schreibtisch“ an der Wand → 11 Stücke gestrichen).
        harte = [b for rg in erg.regeln if rg.kategorie == "hart" for b in erg.befunde[rg.id]]
        fest = {m.name for m in bestand}
        if harte and all(b.moebel in fest for b in harte):
            hinweise.append("Ein vorhandenes Stück verletzt eine praktische Regel (" +
                            "; ".join(sorted({b.text for b in harte})) + "). Es bleibt stehen, wie im Foto – "
                            "dafür wird nichts anderes weggelassen.")
            break
        kandidaten = [w for w in wuensche if produkte[w.pid].typ != "zubehoer" and w.prio > 1]
        if not kandidaten:
            hinweise.append("Der Raum ist sehr klein: Nicht alle praktischen Regeln (z. B. 60 cm Laufweg) "
                            "lassen sich erfüllen. Bitte den Grundriss prüfen.")
            break
        # Erst kleiner, dann weglassen: Ragt ein Stuhl aus dem Raum, hilft ein kleinerer Tisch – nicht der Verzicht auf
        # Sideboard, Pflanze und Bild (so blieb ein kleines Esszimmer fast leer und war trotzdem nicht machbar).
        enger = _eine_stufe_kleiner(wuensche, {b.moebel for b in harte}, produkte) if stuecke_kleiner < MAX_KLEINER else None
        if enger:
            stuecke_kleiner += 1
            hinweise.append(enger)
            continue
        # Platz schaffen: zuerst Stücke, die auf dem Boden stehen – Bilder, Leuchten auf Tischen und Teppiche
        # brauchen keinen Boden; sie wegzulassen macht den Raum nur leerer, nicht machbarer.
        boden = [w for w in kandidaten if _braucht_boden(produkte[w.pid])]
        raus = max(boden or kandidaten, key=lambda w: (w.prio, produkte[w.pid].masse[0] * produkte[w.pid].masse[1],
                                                       wuensche.index(w)))
        weg = _abhaengige(wuensche, raus.name)
        if raus.zusammen:
            weg |= _abhaengige(wuensche, raus.zusammen)
        weggelassen += [w.name for w in wuensche if w.name in weg]
        wuensche = [w for w in wuensche if w.name not in weg]

    # ---- Ein Zusatzstück, das selbst stört (Lesesessel mit dem Rücken zum Fernseher, weil nur dort Platz war), bleibt weg.
    if mit_regeln and erg.machbar:
        for w in [w for w in wuensche if w.name in regel_stuecke and w.prio > 1 and _braucht_boden(produkte[w.pid])]:
            weg = _abhaengige(wuensche, w.name)
            probe = lay.kopie()
            probe.moebel = [m for m in probe.moebel if m.name not in weg]
            erg2 = bewerte(probe, gewichte)
            if erg2.machbar and erg2.alltag <= erg.alltag + 0.5 and erg2.score - steckt(probe) >= erg.score - steckt(lay) + EXTRA_STOERT:
                lay, erg = probe, erg2
                weggelassen += [x.name for x in wuensche if x.name in weg]
                wuensche = [x for x in wuensche if x.name not in weg]

    # ---- Gegenprobe: Mehr Stücke nur, wenn die Feng-Shui-Bewertung nicht deutlich leidet. Ist der Score niedrig,
    #      wird einmal ohne die zusätzlichen Bodenstücke aus den Einrichtungsregeln gerechnet.
    if mit_regeln and erg.machbar and (erg.score < 80 or erg.alltag > 5 or steckt(lay) > EXTRA_STOERT):
        extra = [w for w in wuensche if w.name in regel_stuecke and _braucht_boden(produkte[w.pid])]
        if extra:
            weg = set().union(*(_abhaengige(wuensche, w.name) for w in extra))
            rest = [w for w in wuensche if w.name not in weg]
            moebel = [m.kopie() for m in bestand] + [_moebel_aus(w, produkte[w.pid]) for w in rest
                                                      if produkte[w.pid].typ != "zubehoer"]
            start = Layout(raum, moebel, basis.bewohner)
            kinder_platzieren(start)
            merker2 = Merker()
            lay2, erg2 = optimiere(start, iterationen=iterationen, neustarts=neustarts, gewichte=gewichte,
                                   seed=(seed or 0) + 100, anzahl_ergebnisse=1, ausgabe=False,
                                   zusatzkosten=zusatz, merker=merker2)[0]
            if erg2.machbar and (erg2.alltag < erg.alltag - 5 or (erg2.alltag <= erg.alltag + 0.5 and
                                                                  erg2.score - steckt(lay2) > erg.score - steckt(lay) + 10)):
                lay, erg, merker = lay2, erg2, merker2
                weggelassen += [w.name for w in wuensche if w.name in weg]
                wuensche = rest
    if weggelassen:
        hinweise.append("Aus Platzgründen weggelassen: " + ", ".join(weggelassen) + ".")
    if erg.machbar:
        hinweise += begruende(lay, gewichte, zusatz)        # warum steht das Bett genau hier?
        hinweise += platz_hinweise(lay)                     # Bett zu groß? Raum zu voll? → Platzlösungen

    # ---- Einrichtungsregeln, Phase 'nachher': hängt vom fertigen Grundriss ab (z. B. Sofa steht frei →
    #      Konsole dahinter). Wird nur übernommen, wenn alles machbar bleibt und der Score nicht sinkt.
    if mit_regeln and erg.machbar:
        a2 = uebernehmen(wuensche, regel_fakten(raum, basis.bewohner, mit_tv, angaben, layout=lay), produkte,
                         "nach_platzierung")
        dazu = [Wunsch(n.pid, n.name, n.prio, n.gehoert_zu, n.seite, n.abstand) for n in a2.neu
                if produkte[n.pid].typ != "zubehoer" and n.gehoert_zu]
        if dazu:
            probe = lay.kopie()
            for w in dazu:
                probe.moebel.append(_moebel_aus(w, produkte[w.pid]))
            kinder_platzieren(probe)
            erg2 = bewerte(probe, gewichte)
            if erg2.machbar and erg2.score >= erg.score - 0.5 and erg2.alltag <= erg.alltag + 0.5:
                lay, erg = probe, erg2
                wuensche += dazu
                angewandt += a2.regeln

    # ---- Abhilfe aus dem Buch (SZ-28): Zeigt das Fußende trotz allem zur Tür (Sargposition), kommt ein Paravent
    #      zwischen Bett und Tür – aber nur, wenn alles machbar bleibt und der Score dadurch steigt.
    if erg.machbar and "paravent" in produkte and erg.strafen.get("K04", 0) > 0.3:
        abhilfe = sargposition_abhilfe(lay, erg, produkte["paravent"], gewichte, blockiert)
        if abhilfe is not None:
            lay, erg = abhilfe
            wuensche.append(Wunsch("paravent", "Paravent", 2))
            hinweise.append("Das Fußende zeigt zur Tür (Sargposition) – einen besseren Platz fürs Bett gibt es hier "
                            "nicht. Darum steht ein Paravent zwischen Bett und Tür, wie das Buch rät (SZ-28).")

    # ---- Aussehen (Farben) und Deko fürs Bild
    palette = {k: hex_zu_rgb(v[0]) for k, v in STILE[stil].items()}
    aussehen: dict[str, dict] = {}
    deko: list[dict] = []
    nach_name = {m.name: m for m in lay.moebel}
    for w in wuensche:
        p = produkte[w.pid]
        if p.typ == "zubehoer":
            if p.variante == "stuhl_am_tisch" and w.gehoert_zu in nach_name:
                aussehen.setdefault(w.gehoert_zu, {}).update(stuhl=p.farbe(stil), stuhl_name=w.name)
            elif p.variante == "vorhang":
                farbe = palette["textil"] if p.id == "vorhang-leicht" else tuple(int(c * 0.82) for c in palette["stoff"])
                deko += [{"art": "vorhang", "fenster": f, "farbe": farbe} for f in raum.fenster]
            elif p.id == "obstschale" and w.gehoert_zu in nach_name:
                aussehen.setdefault(w.gehoert_zu, {})["schale"] = True
            continue
        a = aussehen.setdefault(w.name, {})
        a.update(farbe=p.farbe(stil), variante=p.variante, textil=palette["textil"], metall=palette["metall"],
                 akzent=palette["stoff_akzent"], rahmen=palette["holz"] if p.typ != "bild" else (250, 249, 246))

    # ---- fünf Elemente: fehlt eines, kommt ein kleiner Akzent dazu (Buch: alle fünf sollen vertreten sein)
    def elemente_von(ws):
        el: dict[str, list[str]] = {e: [] for e in ELEMENTE}
        for w in ws:
            p = produkte[w.pid]
            if p.element in el and w.name not in el[p.element]:
                el[p.element].append(w.name)
        return el

    schlaf = raum.raumtyp in ("schlafzimmer", "gaestezimmer", "studio")
    akzent = {"wasser": "kissen-dunkelblau", "metall": "schale-metall", "feuer": "vase-terrakotta",
              "erde": "schale-keramik", "holz": "schale-holz" if schlaf else "pflanze-geldbaum"}
    for el, namen in elemente_von(wuensche).items():
        if not namen:
            pid = akzent[el]
            if produkte[pid].typ == "zubehoer":
                wuensche.append(Wunsch(pid, produkte[pid].name.split(" (")[0], 3))
            else:
                wuensche.append(Wunsch("schale-holz", produkte["schale-holz"].name, 3))
    # warme, gleiche Leuchtmittel für alle Lampen
    lampen = sum(1 for w in wuensche if produkte[w.pid].typ in ("tischleuchte", "stehleuchte", "pendelleuchte"))
    if lampen:
        wuensche.append(Wunsch("leuchtmittel-2700k", "Leuchtmittel", 2, menge=lampen))
    elemente = elemente_von(wuensche)

    # ---- Einkaufsliste: gleiche Produkte zusammenfassen, in sinnvoller Reihenfolge nummerieren
    reihenfolge: list[str] = []
    gruppen: dict[str, Position] = {}
    for w in sorted(wuensche, key=lambda w: (produkte[w.pid].typ == "zubehoer", w.prio)):
        p = produkte[w.pid]
        if w.pid not in gruppen:
            gruppen[w.pid] = Position(0, p, 0)
            reihenfolge.append(w.pid)
        pos = gruppen[w.pid]
        pos.menge += w.menge
        if p.typ != "zubehoer" or p.variante == "stuhl_am_tisch":
            pos.moebel.append(w.name)
    positionen = []
    for nr, pid in enumerate(reihenfolge, 1):
        pos = gruppen[pid]
        pos.nr = nr
        erste = nach_name.get(pos.moebel[0]) if pos.moebel else None
        if erste is not None:
            pos.ort = _ort(erste, lay) if len(pos.moebel) == 1 else ", ".join(pos.moebel)
        positionen.append(pos)

    if not lay.raum.zimmertueren:
        hinweise.append("Im Foto wurde keine Tür gefunden. Ohne Tür fehlen die Regeln zur Kommandoposition – "
                        "am besten so fotografieren, dass die Tür im Bild ist, oder aus der Tür heraus.")
    return Einrichtung(lay, erg, positionen, aussehen, deko, elemente, hinweise, weggelassen,
                       {w.name for w in wuensche if produkte[w.pid].typ != "zubehoer"}, stil, budget, angewandt, merker)


def sargposition_abhilfe(lay: Layout, erg: Ergebnis, produkt: Produkt, gewichte: Optional[dict] = None,
                         blockiert: Optional[Callable] = None) -> Optional[tuple[Layout, Ergebnis]]:
    """Paravent auf die Linie Fußende → Tür stellen (Buch SZ-28: „sonst Paravent oder schweres Möbel am Fußende“).
    Probiert Stellen entlang dieser Linie (auch leicht seitlich versetzt), Paravent quer zum Bett. Genommen wird die
    beste Stelle, an der alles machbar bleibt (Laufweg, Türaufschlag, Fenster, Foto-Hindernisse) und der Score
    steigt. Rückgabe (neues Layout, Ergebnis) oder None."""
    from . import geometrie as g
    from .modell import VEKTOR_ROT
    raum = lay.raum
    b_, t_, h_ = produkt.masse
    beste = None
    for bett in lay.finde("bett"):
        for tuer in raum.tueren:
            if not g.schaut_zur_oeffnung(bett, tuer):
                continue
            vx, vy = bett.vorne
            fuss = (bett.x + vx * bett.tiefe / 2, bett.y + vy * bett.tiefe / 2)
            ziel = g.punkt_vor_oeffnung(tuer, raum, 0.05)
            for anteil in (0.15, 0.25, 0.35, 0.45, 0.55, 0.65):
                for seitlich in (0.0, 0.25, -0.25, 0.5, -0.5):
                    x = fuss[0] + (ziel[0] - fuss[0]) * anteil + (-vy) * seitlich
                    y = fuss[1] + (ziel[1] - fuss[1]) * anteil + vx * seitlich
                    m = Moebel("paravent", breite=b_, tiefe=t_, hoehe=h_, name="Paravent")
                    m.rot = VEKTOR_ROT[(-vx, -vy)]              # Vorderseite zum Bett, Breite quer zum Bett
                    m.x, m.y = x, y
                    x1, y1, x2, y2 = m.rechteck
                    if x1 < 0 or y1 < 0 or x2 > raum.breite or y2 > raum.tiefe:
                        continue
                    if blockiert is not None and blockiert(m.rechteck, m.hoehe) > 0.2:
                        continue
                    probe = lay.kopie()
                    probe.moebel.append(m)
                    e2 = bewerte(probe, gewichte)
                    if (e2.machbar and e2.strafen.get("K04", 0) < erg.strafen.get("K04", 0)
                            and e2.alltag <= erg.alltag + 0.5 and e2.score > erg.score and (beste is None or e2.score > beste[1].score)):
                        beste = (probe, e2)
    return beste


# ====================================================================== 3. Foto → Ergebnisdateien
def richte_foto_ein(rgb, v, raumtyp: str = "schlafzimmer", stil: str = "natur", budget: str = "mittel",
                    bewohner: Optional[Bewohner] = None, gewichte: Optional[dict] = None,
                    ausgabe_ordner: str = "ausgabe", stamm: str = "zimmer", zeigen: bool = False,
                    shops: Optional[dict] = None, realistisch: bool = False, **optionen) -> dict:
    """Kern der Funktion: Foto (als Array) + Vermessung → eingerichtetes Foto, Grundriss, Einkaufsliste.

    Getrennt von `zimmer_einrichten`, damit es sich ohne KI-Modelle testen lässt (siehe demo_zimmer.py).
    """
    import numpy as np
    from PIL import Image
    from .render3d import beschrifte, moebel_sichtbar, zeichne_ins_foto

    os.makedirs(ausgabe_ordner, exist_ok=True)
    shops = shops or lade_shops()
    basis = v.fuer_optimierer()
    basis.raum.raumtyp = raumtyp
    if bewohner is not None:
        basis.bewohner = bewohner
    e = einrichten(basis, stil, budget, gewichte, sichtbar=v.sichtbar,
                   blockiert=mit_kamera_frei(v, getattr(v, "blockiert", None)), **optionen)

    r = zeichne_ins_foto(rgb, v, e.layout, e.aussehen, e.deko, nur=e.neu)
    pr, sz = r["projektion"], r["szene"]
    mit_nummern = beschrifte(r["bild"], pr, sz, e.nummern, r["tiefe"])

    # was ist im Foto zu sehen?
    nach_name = {m.name: m for m in e.layout.moebel}
    ausserhalb = []
    for pos in e.positionen:
        echte = [nach_name[n] for n in pos.moebel if n in nach_name]
        if not echte:
            continue
        zu_sehen = [m.name for m in echte if moebel_sichtbar(pr, r["tiefe"], sz, m)]
        pos.im_foto = bool(zu_sehen)
        ausserhalb += [m.name for m in echte if m.name not in zu_sehen]
    if ausserhalb:
        e.hinweise.append("Nicht im Foto sichtbar (neben/hinter der Kamera oder verdeckt – siehe Grundriss): "
                          + ", ".join(ausserhalb) + ".")
    e.hinweise.append("Maße aus einem Foto sind auf etwa ±10–20 cm genau. Vor dem Kauf nachmessen.")
    e.hinweise += [h for h in v.hinweise if "Kamerahöhe gemessen" not in h]

    d = {k: os.path.join(ausgabe_ordner, f"{stamm}_{k}") for k in
         ("eingerichtet.jpg", "eingerichtet_nummern.jpg", "vorher.jpg", "grundriss.png", "einkaufsliste.html",
          "einkaufsliste.txt", "einkaufsliste.json", "uebersicht.png")}
    Image.fromarray(r["bild"]).save(d["eingerichtet.jpg"], quality=92)
    Image.fromarray(mit_nummern).save(d["eingerichtet_nummern.jpg"], quality=92)
    Image.fromarray(r["foto"]).save(d["vorher.jpg"], quality=92)
    zeichne_grundriss(e, d["grundriss.png"], v)
    d["3d.html"] = os.path.join(ausgabe_ordner, f"{stamm}_3d.html")
    try:                                  # 3D-Ansicht zum Drehen (leer ↔ eingerichtet) – ein Extra
        from .kurzbericht import raum_text, raummass
        from .viewer3d import viewer_speichern
        rm = e.layout.raum
        viewer_speichern(d["3d.html"], basis, e.layout, titel=f"Dein {raum_text(rm.raumtyp)} in 3D",
                         untertitel=raummass(v) + f" · Stil „{stil}“",
                         score_vorschlag=e.ergebnis.score_zahl, kamera=v, heute_text="Leer", neu_text="Eingerichtet",
                         nummern=e.nummern)
    except Exception as fehler:
        print(f"  (3D-Ansicht nicht erzeugt: {fehler})")

    raum = e.layout.raum
    titel = f"Dein {raum.raumtyp.capitalize()} – eingerichtet nach Feng Shui"
    unter = (f"Raum ca. {raum.breite:.1f} × {raum.tiefe:.1f} m · Stil „{stil}“ · Budget „{budget}“ · "
             f"Feng-Shui-Score {e.ergebnis.score:.0f}/100")
    kacheln = [("Feng-Shui-Score", e.ergebnis.score_text()), ("Produkte", str(len(e.positionen))),
               ("Richtpreis gesamt", f"CHF {e.summe():,.0f}".replace(",", "’")),
               ("Raumfläche", f"{raum.flaeche:.0f} m²")]
    seite = einkaufsliste_html(
        e.positionen, shops, stil, budget, titel, unter,
        bilder=[(bild_als_daten(d["vorher.jpg"]), "Vorher: das leere Zimmer"),
                (bild_als_daten(d["eingerichtet_nummern.jpg"]), "Nachher: Nummern = Einkaufsliste"),
                (bild_als_daten(d["grundriss.png"]), "Grundriss mit denselben Nummern")],
        kacheln=kacheln, elemente={el: e.elemente.get(el, []) for el in ELEMENTE}, hinweise=e.hinweise)
    from .kurzbericht import ist_begruendung, waende_benennen
    wandnamen = {w: TUER_ORTE[o] for o, w in tuer_orte_waende(v).items()}      # „links“ im Plan → „links im Bild“
    with open(d["einkaufsliste.html"], "w", encoding="utf-8") as f:
        f.write(waende_benennen(seite, wandnamen))
    liste_eingebettet = waende_benennen(einkaufsliste_html(     # für die App: ohne Bilder und ohne, was schon darüber steht
        e.positionen, shops, stil, budget, "", "", elemente={el: e.elemente.get(el, []) for el in ELEMENTE},
        hinweise=[h for h in e.hinweise if not ist_begruendung(h)], eingebettet=True), wandnamen)
    with open(d["einkaufsliste.txt"], "w", encoding="utf-8") as f:
        f.write(e.text(shops))
    with open(d["einkaufsliste.json"], "w", encoding="utf-8") as f:
        json.dump({"raumtyp": raum.raumtyp, "raum_m": [raum.breite, raum.tiefe], "score": round(e.ergebnis.score, 1),
                   "stil": stil, "budget": budget, "summe_chf": e.summe(),
                   "positionen": einkaufsliste_daten(e.positionen, shops, stil, budget)},
                  f, ensure_ascii=False, indent=1)
    uebersicht(r["foto"], mit_nummern, e, d["uebersicht.png"], v, zeigen=zeigen)

    if realistisch:                       # optional + experimentell: generative KI (siehe realistisch.py)
        try:
            from .realistisch import verschoenere
            H, W = r["bild"].shape[:2]
            yy = np.clip((np.arange(H) * v.tiefe.shape[0] / H).astype(int), 0, v.tiefe.shape[0] - 1)
            xx = np.clip((np.arange(W) * v.tiefe.shape[1] / W).astype(int), 0, v.tiefe.shape[1] - 1)
            ki = verschoenere(r["bild"], r["foto"], r["maske"], r["tiefe"], v.tiefe[yy][:, xx], raum.raumtyp, stil)
            d["eingerichtet_ki.jpg"] = os.path.join(ausgabe_ordner, f"{stamm}_eingerichtet_ki.jpg")
            Image.fromarray(ki).save(d["eingerichtet_ki.jpg"], quality=92)
        except Exception as fehler:       # das KI-Bild ist ein Extra – der Rest ist schon gespeichert
            print(f"  (KI-Bild nicht erzeugt: {fehler.__class__.__name__}: {fehler})")
    return {"einrichtung": e, "bild": r["bild"], "bild_nummern": mit_nummern, "foto": r["foto"],
            "liste_html": liste_eingebettet,
            "tiefe": r["tiefe"], "maske": r["maske"], "vermessung": v, "dateien": d,
            "raumtyp": raum.raumtyp}


def kamera_sperre(v) -> Callable:
    """(Rechteck, Höhe) → 1, wenn ein Möbel dort das Foto verdecken würde: direkt am Fotostandort (dort stand die
    Person – oft in der Tür) oder als hohes Stück kurz vor der Kamera im Blickfeld. Sonst 0."""
    import math
    kx, ky = v.kamera_pos
    bx, by = v.kamera_blick
    n = math.hypot(bx, by) or 1.0
    bx, by = bx / n, by / n
    cos_w = math.cos(math.radians(KAMERA_SICHT_WINKEL))

    def sperre(rechteck, hoehe: float = 1.0, hoehen=None) -> float:
        if hoehen:                                     # Wandbild über Kopfhöhe verdeckt nichts
            return 0.0
        x1, y1, x2, y2 = rechteck
        dx, dy = max(x1 - kx, 0.0, kx - x2), max(y1 - ky, 0.0, ky - y2)
        if math.hypot(dx, dy) < KAMERA_FREI:
            return 1.0
        if hoehe < KAMERA_HOCH:
            return 0.0
        pts = [(x1, y1), (x1, y2), (x2, y1), (x2, y2), ((x1 + x2) / 2, (y1 + y2) / 2),
               (min(max(kx, x1), x2), min(max(ky, y1), y2))]           # Ecken, Mitte, nächster Punkt
        for px, py in pts:
            d = math.hypot(px - kx, py - ky)
            if 0 < d < KAMERA_SICHT_NAH and ((px - kx) * bx + (py - ky) * by) / d > cos_w:
                return 1.0
        return 0.0
    return sperre


def mit_kamera_frei(v, blockiert: Optional[Callable]) -> Optional[Callable]:
    """Foto-Hindernisse und Kamera-Sperrzone zusammen (das Strengere gilt)."""
    if getattr(v, "kamera_pos", None) is None or getattr(v, "kamera_blick", None) is None:
        return blockiert
    sperre = kamera_sperre(v)

    def foto(rechteck, hoehe: float = 1.0, hoehen=None) -> float:
        return blockiert(rechteck, hoehe, hoehen=hoehen) if blockiert is not None else 0.0

    def beides(rechteck, hoehe: float = 1.0, hoehen=None) -> float:
        return max(foto(rechteck, hoehe, hoehen), sperre(rechteck, hoehe, hoehen=hoehen))
    beides.teile = (foto, sperre)                      # einrichten() gewichtet sie verschieden: Pfosten ≠ Fotostandort
    return beides


def zimmer_einrichten(pfad: str, raumtyp: str = "schlafzimmer", stil: str = "natur", budget: str = "mittel",
                      ausgabe_ordner: str = "ausgabe", bewohner: Optional[Bewohner] = None,
                      gewichte: Optional[dict] = None, kamera_in_ecke: bool = True, foto_von_tuer: bool = True,
                      bekannte_breite: Optional[float] = None, zeigen: bool = False, vermessung=None,
                      tuer: str = "auto", tuer_lage: str = "nah", tuer_abstand: float = 0.0,
                      tuer_stelle: Optional[dict] = None, **optionen) -> dict:
    """Foto eines leeren Zimmers rein → eingerichtetes Foto + Grundriss + Einkaufsliste raus.

    foto_von_tuer=True: Wird im Foto keine Tür gefunden, nimmt das Programm an, dass du in der Tür standest.
    vermessung: schon vorhandenes Ergebnis von foto3d.zimmer_aus_foto (spart die Rechenzeit ein zweites Mal).
    tuer: Wo ist die Zimmertür? "auto" (aus dem Foto, sonst hinter der Kamera) | "hinten" (hinter der Kamera) |
          "links" / "rechts" (Wand links/rechts vom Blick) | "gegenueber" (Wand, auf die die Kamera schaut) |
          "frage" (in der Konsole nachfragen, wenn das Foto keine Tür sicher zeigt) |
          "in_tuer" (ich stand beim Foto in der Tür).
    tuer_abstand: Meter von der Ecke bis zur Tür (siehe tuer_setzen), 0 = unbekannt → grob nach tuer_lage.
    tuer_stelle: im Foto oder Grundriss angetippte Tür (siehe tuer_tippen) – hat Vorrang vor tuer/tuer_lage.
    """
    from .foto3d import kamera_aus_foto, zimmer_aus_foto

    v = vermessung
    if v is None:
        v, _, _ = zimmer_aus_foto(pfad, raumtyp, kamera_in_ecke=kamera_in_ecke, bekannte_breite=bekannte_breite)
    stelle = None
    if tuer_stelle:
        from .tuer_tippen import stelle_uebertragen, tuer_an_stelle
        stelle = stelle_uebertragen(v, tuer_stelle)
    if stelle:
        tuer_an_stelle(v, stelle)
    else:
        if tuer == "frage":
            tuer, tuer_lage, tuer_abstand = frage_tuer_konsole(v) if tuer_unsicher(v) else ("auto", tuer_lage, 0.0)
        if tuer and tuer != "auto":
            tuer_setzen(v, tuer, tuer_lage, tuer_abstand)
        elif foto_von_tuer:
            tuer_hinter_kamera(v)
    _, rgb = kamera_aus_foto(pfad)
    stamm = os.path.splitext(os.path.basename(pfad))[0]
    return richte_foto_ein(rgb, v, raumtyp, stil, budget, bewohner, gewichte, ausgabe_ordner, stamm,
                           zeigen=zeigen, **optionen)


def tuer_hinter_kamera(v) -> bool:
    """Keine Tür im Foto? Dann stand die Person vermutlich in der Tür: Tür in die Wand hinter der Kamera setzen."""
    from .modell import WAND_NORMALE, Oeffnung
    raum = v.layout.raum
    if raum.zimmertueren:                          # eine Balkontür zählt nicht als Zimmertür
        return False
    rueck = (-v.kamera_blick[0], -v.kamera_blick[1])
    wand = max(WAND_NORMALE, key=lambda w: -(WAND_NORMALE[w][0] * rueck[0] + WAND_NORMALE[w][1] * rueck[1]))
    pos = v.kamera_pos[0] if wand in ("unten", "oben") else v.kamera_pos[1]
    L = raum.wandlaenge(wand)
    von = min(max(pos - 0.45, 0.05), max(0.05, L - 0.95))
    raum.oeffnungen.append(Oeffnung("tuer", wand, round(von, 2), 0.9, geschaetzt=True))
    v.hinweise.append(f"Keine Tür im Foto gefunden – angenommen: Du standest in der Tür (Wand „{wand}“).")
    from .foto3d import tuer_neben_moebel
    v.hinweise += tuer_neben_moebel(v)
    return True


TUER_ORTE = {"hinten": "hinter der Kamera", "links": "links im Bild", "rechts": "rechts im Bild",
             "gegenueber": "gegenüber der Kamera", "in_tuer": "genau dort, wo du beim Foto standest"}


def _wand_in_richtung(v, richtung: tuple[float, float]) -> str:
    """Die Wand, die in dieser Blickrichtung (Raumkoordinaten) liegt."""
    from .modell import WAND_NORMALE
    # Wandnormalen zeigen in den Raum hinein -> gesuchte Wand hat die Normale ENTGEGEN der Richtung
    return max(WAND_NORMALE, key=lambda w: -(WAND_NORMALE[w][0] * richtung[0] + WAND_NORMALE[w][1] * richtung[1]))


TUER_LAGEN = {"nah": "nah bei mir", "mitte": "in der Mitte der Wand", "fern": "am weiten Ende"}


def tuer_ecke(v, wand: str, wo: str) -> float:
    """Ab welchem Wandende wird der Tür-Abstand gemessen? (0 oder Wandlänge)
    links/rechts: ab der Ecke, die näher bei dir (der Kamera) liegt.
    hinten/gegenueber: ab der Ecke, die im Foto LINKS liegt (hinter dir: links, wenn du ins Foto schaust)."""
    L = v.layout.raum.wandlaenge(wand)
    if wo in ("links", "rechts"):
        kamera_entlang = v.kamera_pos[0] if wand in ("unten", "oben") else v.kamera_pos[1]
        return 0.0 if kamera_entlang < L / 2 else L
    bx, by = v.kamera_blick
    lx, ly = -by, bx                                   # „links“ im Foto als Richtung im Grundriss
    entlang_links = lx if wand in ("unten", "oben") else ly
    return L if entlang_links > 0 else 0.0


def tuer_setzen(v, wo: str, lage: str = "nah", abstand: float = 0.0) -> str:
    """Zimmertür dorthin setzen, wo die Person sie angegeben hat (ersetzt eine aus dem Foto geschätzte Tür).

    wo:      Wand aus Sicht des Fotos – "hinten", "links", "rechts", "gegenueber" – oder "in_tuer"
             (ich stand beim Foto in der Tür: Tür genau hinter dem Fotostandort).
    lage:    Wo an dieser Wand? "nah" (Ende nahe der Kamera; bei „hinten“: genau hinter dir), "mitte", "fern".
    abstand: Meter von der Ecke (siehe tuer_ecke) bis zur Türkante. > 0 = genau, dann ohne Sicherheitszuschlag.
    """
    from .modell import Oeffnung
    if wo not in TUER_ORTE:
        raise ValueError(f"Unbekannter Tür-Ort „{wo}“ – erlaubt: auto, {', '.join(TUER_ORTE)}")
    if lage not in TUER_LAGEN:
        raise ValueError(f"Unbekannte Lage „{lage}“ – erlaubt: {', '.join(TUER_LAGEN)}")
    abstand = float(abstand or 0.0)
    if abstand < 0:
        raise ValueError("Tür-Abstand muss ≥ 0 m sein")
    raum = v.layout.raum
    if wo == "in_tuer":
        wand = tuer_orte_waende(v)["hinten"]
        L = raum.wandlaenge(wand)
        pos = v.kamera_pos[0] if wand in ("unten", "oben") else v.kamera_pos[1]
        von = min(max(pos - TUER_BREITE / 2, 0.0), max(0.0, L - TUER_BREITE))
        raum.oeffnungen = [o for o in raum.oeffnungen if o.typ != "tuer"]
        raum.oeffnungen.append(Oeffnung("tuer", wand, round(von, 2), TUER_BREITE))
        v.hinweise.append(f"Zimmertür laut deiner Angabe dort, wo du beim Foto standest (Wand „{wand}“).")
        return wand
    wand = tuer_orte_waende(v)[wo]
    if abstand > 0:
        L = raum.wandlaenge(wand)
        ecke = tuer_ecke(v, wand, wo)
        von = abstand if ecke == 0.0 else L - abstand - TUER_BREITE
        von = min(max(von, 0.0), max(0.0, L - TUER_BREITE))
        raum.oeffnungen = [o for o in raum.oeffnungen if o.typ != "tuer"]
        raum.oeffnungen.append(Oeffnung("tuer", wand, round(von, 2), TUER_BREITE))
        v.hinweise.append(f"Zimmertür laut deiner Angabe {TUER_ORTE[wo]}, {abstand:.2f} m von der Ecke "
                          f"(Wand „{wand}“).")
        return wand
    gesehen = next((o for o in raum.oeffnungen if o.typ == "tuer" and o.wand == wand), None)
    raum.oeffnungen = [o for o in raum.oeffnungen if o.typ != "tuer"]      # Balkontüren bleiben
    L = raum.wandlaenge(wand)
    if gesehen is not None:
        # Das Foto hat an dieser Wand schon (einen Teil) einer Tür gesehen: diese Stelle nehmen. Ist sie am Bildrand
        # abgeschnitten, auf Normalbreite in die Richtung verlängern, die das Foto nicht mehr zeigt.
        von, bis = gesehen.von, gesehen.bis
        if bis - von < TUER_BREITE:
            fehlt = TUER_BREITE - (bis - von)
            if _im_bild(v, wand, bis + 0.2) and not _im_bild(v, wand, von - 0.2):
                von -= fehlt
            elif _im_bild(v, wand, von - 0.2) and not _im_bild(v, wand, bis + 0.2):
                bis += fehlt
            else:
                von, bis = von - fehlt / 2, bis + fehlt / 2
        von, bis = max(0.0, von), min(L, bis)
        raum.oeffnungen.append(Oeffnung("tuer", wand, round(von, 2), round(bis - von, 2)))
        v.hinweise.append(f"Zimmertür laut deiner Angabe {TUER_ORTE[wo]} – Stelle aus dem Foto (Wand „{wand}“).")
        return wand
    kamera_entlang = v.kamera_pos[0] if wand in ("unten", "oben") else v.kamera_pos[1]
    nahes_ende = 0.0 if kamera_entlang < L / 2 else L
    if lage == "mitte":
        pos = L / 2
    elif lage == "nah":
        pos = kamera_entlang if wo == "hinten" else abs(nahes_ende - 0.6)
    else:
        pos = abs((L - nahes_ende) - 0.6)
    # Die Lage ist nur grob angegeben (nah / Mitte / fern): Menschenverstand – lieber etwas mehr Platz frei lassen.
    # Die Tür wird darum breiter eingetragen als eine echte Tür (Unsicherheit auf beiden Seiten).
    b = TUER_BREITE + 2 * TUER_UNSICHER
    belegt = [(o.von, o.bis) for o in raum.oeffnungen if o.wand == wand]
    von = min(max(pos - b / 2, 0.0), max(0.0, L - b))
    for a, e in belegt:                       # nicht in ein Fenster / eine Balkontür hinein
        if von < e and von + b > a:
            von = e + 0.05 if e + 0.05 + b <= L else max(0.0, a - 0.05 - b)
    raum.oeffnungen.append(Oeffnung("tuer", wand, round(von, 2), round(min(b, L - von), 2)))
    v.hinweise.append(f"Zimmertür laut deiner Angabe {TUER_ORTE[wo]}, {TUER_LAGEN[lage]} (Wand „{wand}“) – "
                      f"genaue Stelle unbekannt, darum ist rund um die Tür etwas mehr Platz frei gelassen.")
    return wand


TUER_BREITE = 0.9         # m – normale Zimmertür
TUER_UNSICHER = 0.25      # m – so viel Spielraum je Seite, wenn die Tür-Lage nur grob angegeben ist


def _im_bild(v, wand: str, s: float, h: float = 1.0) -> bool:
    """Liegt die Stelle `s` (m entlang der Wand) in Höhe h im Bildausschnitt des Fotos?"""
    raum = v.layout.raum
    x, y = {"unten": (s, 0.0), "oben": (s, raum.tiefe), "links": (0.0, s), "rechts": (raum.breite, s)}[wand]
    try:
        u, w, z = v.raum_zu_pixel(x, y, h)
    except Exception:
        return False
    k = v.kamera
    return z > 0 and 0 <= u < k.breite and 0 <= w < k.hoehe


# ---------------------------------------------------------------------- Tür nachfragen
TUER_SICHER = 0.35        # ab dieser Erkennungssicherheit wird nicht nachgefragt


def tuer_unsicher(v) -> bool:
    """Soll nach der Zimmertür gefragt werden? Ja, wenn das Foto keine Tür sicher zeigt – dann ist die
    Tür-Position nur geraten, und ein Bett vor der Tür ist der häufigste grobe Fehler."""
    raum = v.layout.raum
    if getattr(v, "tuer_angetippt", False):
        return False                         # die Person hat die Tür selbst angetippt
    if not any(o.typ == "tuer" for o in raum.oeffnungen):
        return True
    tueren = [e for e in getattr(v, "erkennungen", []) if e.typ == "tuer" and not getattr(e, "klappe", False)
              and not getattr(e, "verworfen", None)]
    if not tueren:
        return True
    e = max(tueren, key=lambda t: t.conf)
    W = getattr(getattr(v, "kamera", None), "breite", None)
    am_rand = W is not None and (e.box[0] < 3 or e.box[2] > W - 3)      # nur angeschnitten im Bild
    return e.conf < TUER_SICHER or am_rand


def tuer_frage_text(v) -> str:
    """Kurze Frage an die Person – mit dem, was das Foto schon vermuten lässt."""
    raum = v.layout.raum
    t = next((o for o in raum.oeffnungen if o.typ == "tuer"), None)
    if t is None:
        vermutung = "Im Foto habe ich keine Tür gefunden."
    else:
        ort = next((o for o, w in tuer_orte_waende(v).items() if w == t.wand), t.wand)
        vermutung = f"Im Foto sieht es nach einer Tür **{TUER_ORTE.get(ort, ort)}** aus – aber nicht sicher."
    klappen = [o for o in raum.oeffnungen if o.typ == "schranktuer"]
    if klappen:
        vermutung += (" Die kleine Tür (" + ", ".join(f"ca. {o.hoehe:.1f} m hoch" for o in klappen) +
                      ") habe ich als **Abstellraum-/Kniestock-Klappe** gewertet, nicht als Zimmertür.")
    return ("### 📍 Wo ist die Zimmertür?\n" + vermutung + " Die Tür bestimmt, wo das Bett hin darf.\n\n"
            "Tippe links **im Foto auf die Tür** oder **im Grundriss auf die Wand mit der Tür** – standest du beim "
            "Foto in der Tür, klick **„🧍 Ich stand beim Foto in der Tür“**. Dann nochmal auf ✨. "
            "Ohne Tipp rechne ich mit der Vermutung.")


def tuer_orte_waende(v) -> dict[str, str]:
    """Ort aus Sicht des Fotos ("links", "hinten" …) → Wand im Grundriss ("unten" …)."""
    bx, by = v.kamera_blick
    richtungen = {"hinten": (-bx, -by), "gegenueber": (bx, by), "links": (-by, bx), "rechts": (by, -bx)}
    return {o: _wand_in_richtung(v, r) for o, r in richtungen.items()}


def zeichne_tuer_frage(v, datei: str) -> str:
    """Kleiner Grundriss zum Antworten: Jede Wand ist so beschriftet, wie man sie im Foto sieht."""
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    raum = v.layout.raum
    fig, ax = plt.subplots(figsize=(5.2, 5.2 * raum.tiefe / max(raum.breite, 0.1) + 0.4))
    ax.add_patch(Rectangle((0, 0), raum.breite, raum.tiefe, fill=False, lw=3, ec="#222"))
    mitte = {"unten": (raum.breite / 2, -0.25), "oben": (raum.breite / 2, raum.tiefe + 0.25),
             "links": (-0.25, raum.tiefe / 2), "rechts": (raum.breite + 0.25, raum.tiefe / 2)}
    for ort, wand in tuer_orte_waende(v).items():
        x, y = mitte[wand]
        ax.text(x, y, TUER_ORTE[ort], ha="center", va="center", fontsize=10, fontweight="bold", color="#1b7f5b",
                rotation=90 if wand in ("links", "rechts") else 0)
    for o in raum.oeffnungen:
        (x1, y1), (x2, y2) = o.endpunkte(raum)
        farbe = "#7b2cbf" if o.typ == "balkontuer" else "#0096c7" if o.ist_fenster else "#d62828"
        ax.plot([x1, x2], [y1, y2], color=farbe, lw=7, ls="--" if o.typ == "tuer" else "-")
    kx, ky = v.kamera_pos
    ax.annotate("", xy=(kx + v.kamera_blick[0] * 0.8, ky + v.kamera_blick[1] * 0.8), xytext=(kx, ky),
                arrowprops=dict(arrowstyle="->", color="#e63946", lw=2))
    ax.plot(kx, ky, marker="o", color="#e63946", ms=9)
    ax.text(kx, ky - 0.22, "du (Foto)", color="#e63946", ha="center", fontsize=8)
    ax.set_xlim(-0.6, raum.breite + 0.6)
    ax.set_ylim(-0.6, raum.tiefe + 0.6)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title("Wo ist die Zimmertür?  (rot gestrichelt = Vermutung)", fontsize=10)
    fig.tight_layout()
    fig.savefig(datei, dpi=120)
    plt.close(fig)
    return datei


def frage_tuer_konsole(v, ask: Callable[[str], str] = input) -> tuple[str, str, float]:
    """Fragt in der Konsole nach der Tür (für zimmer_einrichten.py). Enter = schätzen lassen.
    Rückgabe: (wo, lage, abstand in m; 0 = unbekannt)."""
    print(tuer_frage_text(v).replace("### ", "").replace("**", ""))
    wahl = {"0": "in_tuer", "1": "hinten", "2": "links", "3": "rechts", "4": "gegenueber", "": "auto"}
    antwort = ask("  0 = ich stand beim Foto in der Tür, 1 = hinter mir (andere Stelle), 2 = links im Bild, "
                  "3 = rechts im Bild, 4 = gegenüber, Enter = schätzen: ")
    wo = wahl.get(antwort.strip(), "auto")
    if wo in ("auto", "in_tuer"):
        return wo, "nah", 0.0
    lagen = {"1": "nah", "2": "mitte", "3": "fern", "": "nah"}
    lage = lagen.get(ask("  Wo an dieser Wand?  1 = nah bei mir, 2 = Mitte, 3 = weites Ende  [1]: ").strip(), "nah")
    ecke = "näher bei dir" if wo in ("links", "rechts") else "links im Foto"
    try:
        abstand = float(ask(f"  Genauer: Abstand Ecke ({ecke}) bis Tür in m, Enter = weiß nicht: ").strip()
                        .replace(",", ".") or 0)
    except ValueError:
        abstand = 0.0
    return wo, lage, max(0.0, abstand)


# ====================================================================== Grafiken
def zeichne_grundriss(e: Einrichtung, datei: Optional[str] = None, v=None, ax=None):
    """Grundriss mit den Nummern der Einkaufsliste (und dem Kamerastandort, falls ein Foto vorliegt)."""
    import matplotlib.pyplot as plt
    import numpy as np
    from .visualisierung import zeichne

    raum = e.layout.raum
    eigene = ax is None
    if eigene:
        fig, ax = plt.subplots(figsize=(6.5, 6.5 * raum.tiefe / max(raum.breite, 0.1) + 0.7))
    zeichne(e.layout, f"Grundriss – Score {e.ergebnis.score_text()}", ax=ax, chi=True)
    for name, nr in e.nummern.items():
        m = e.layout.nach_name(name)
        if m is None:
            continue
        ax.text(m.x, m.y + 0.13, str(nr), color="white", fontsize=7, fontweight="bold", ha="center", va="center",
                zorder=12, bbox=dict(boxstyle="circle,pad=0.22", fc="#7a5c3a", ec="white", lw=0.8))
    if v is not None:
        kx, ky = v.kamera_pos
        ax.plot(kx, ky, marker="^", ms=10, color="#e63946", zorder=9)
        ax.annotate("", xy=(kx + v.kamera_blick[0] * 0.5, ky + v.kamera_blick[1] * 0.5), xytext=(kx, ky),
                    arrowprops=dict(arrowstyle="->", color="#e63946", lw=1.6), zorder=9)
        ax.text(kx, ky - 0.17, "Kamera", color="#e63946", fontsize=7, ha="center")
        if hasattr(v, "hindernis_raster"):           # Pfosten / Vorsprünge aus dem Foto
            from matplotlib.patches import Rectangle
            g = v.hindernis_raster()
            for i, j in zip(*np.nonzero(g)) if g.any() else ():
                ax.add_patch(Rectangle((i * 0.1, j * 0.1), 0.1, 0.1, fc="#555", ec="none", alpha=0.55, zorder=8))
            if g.any():
                i, j = np.argwhere(g).mean(0)
                ax.text(i * 0.1 + 0.05, j * 0.1 - 0.12, "Hindernis (Foto)", fontsize=6, ha="center", color="#333",
                        zorder=9)
    if eigene:
        fig.tight_layout()
        if datei:
            fig.savefig(datei, dpi=140)
        plt.close(fig)
    return ax


def uebersicht(foto, bild, e: Einrichtung, datei: Optional[str] = None, v=None, zeigen: bool = False):
    """Ein Blatt: leer | eingerichtet | Grundriss, darunter die Einkaufsliste in Kurzform."""
    import textwrap
    import matplotlib.pyplot as plt

    fig = plt.figure(figsize=(18, 10))
    gs = fig.add_gridspec(2, 3, height_ratios=[4.6, 2.7], width_ratios=[1, 1, 0.8])
    for i, (b, t) in enumerate([(foto, "Vorher: leeres Zimmer"),
                                (bild, f"Nachher: eingerichtet – Feng-Shui-Score {e.ergebnis.score:.0f}/100")]):
        ax = fig.add_subplot(gs[0, i])
        ax.imshow(b)
        ax.set_title(t, fontsize=13, fontweight="bold")
        ax.axis("off")
    zeichne_grundriss(e, v=v, ax=fig.add_subplot(gs[0, 2]))

    zeilen = [f"EINKAUFSLISTE  (Stil „{e.stil}“, Budget „{e.budget}“, Richtpreis gesamt ca. CHF {e.summe():.0f})", ""]
    for p in e.positionen:
        regel = f"  [{', '.join(p.produkt.buch[:2])}]" if p.produkt.buch else ""
        zeilen.append(f"{p.nr:>2}. {p.menge}× {p.produkt.name} – ca. CHF {p.preis(e.budget):.0f}{regel}")
    halb = (len(zeilen) + 1) // 2 + 1
    for spalte, teil in enumerate((zeilen[:halb], zeilen[halb:])):
        ax = fig.add_subplot(gs[1, spalte])
        ax.axis("off")
        text = []
        for z in teil:
            text += textwrap.wrap(z, 78, subsequent_indent="      ") or [""]
        ax.text(0.0, 1.0, "\n".join(text[:17]), va="top", fontsize=9.6, family="DejaVu Sans", linespacing=1.4)
    ax = fig.add_subplot(gs[1, 2])
    ax.axis("off")
    text = ["DIE FÜNF ELEMENTE", ""]
    for el in ELEMENTE:
        text += textwrap.wrap(f"{ELEMENT_NAME[el]}: {', '.join(e.elemente.get(el, [])) or '–'}", 54,
                              subsequent_indent="    ")
    text += ["", "Links zu den Shops: siehe …_einkaufsliste.html"]
    ax.text(0.0, 1.0, "\n".join(text), va="top", fontsize=9.6, family="DejaVu Sans", linespacing=1.4)
    fig.tight_layout()
    if datei:
        fig.savefig(datei, dpi=110)
    if zeigen:
        plt.show()
    else:
        plt.close(fig)


def platz_hinweise(lay: Layout, max_tipps: int = 2) -> list[str]:
    """Platz-Analyse der Regel-Engine für das fertige Zimmer: nur wenn es eng wird oder das Bett den Raum
    dominiert (Buch SZ-47, SZ-22, OR-04). Wand-, Decken- und flache Objekte zählen nicht als Bodenfläche."""
    try:
        from .engine.adapter import from_legacy_layout
        from .engine.rules import load_config
        from .engine.space import analyse_space
        nicht_boden = set(FLACH) | set(WANDOBJEKTE) | set(DECKENOBJEKTE)
        boden = replace(lay, moebel=[m for m in lay.moebel if m.typ not in nicht_boden])
        cfg = load_config()
        rep = analyse_space(from_legacy_layout(boden, existing_from_fixed=True), cfg)
    except Exception:                       # Engine-Hinweis ist ein Zusatz – darf das Einrichten nie stoppen
        return []
    if rep.level not in ("eng", "überfüllt") and (rep.bed_share or 0) <= cfg.defaults["space"]["bed_warn_share"]:
        return []
    return [rep.text().split("\n")[0]] + [f"Platz schaffen: {a.line()}" for a in rep.advice[:max_tipps]]
