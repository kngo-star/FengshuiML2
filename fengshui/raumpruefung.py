"""
Unabhängige Kontrolle eines fertigen Grundrisses – reine Geometrie, ohne den Regelcode zu benutzen.

Der Optimierer und seine Regeln können denselben Denkfehler teilen; dann sieht ein falsches Ergebnis „machbar“ aus.
Darum rechnet dieses Modul alles Harte noch einmal auf einem eigenen Weg nach (Raster statt Rechteckformeln für die
Laufwege) – für Tests und für `leere_raeume_pruefen.py`.

    pruefen(layout) → Liste von Problemen (leer = in Ordnung)
"""
from __future__ import annotations

from collections import deque

import numpy as np

from .modell import Layout, Moebel, Raum

TOLERANZ = 0.02               # m
PERSON = 0.45                 # m – so breit muss ein Durchgang mindestens sein (schmalster Weg im Zimmer)
TUERBLATT = 0.9               # m – normales Türblatt; breitere Türen sind zweiflüglig
HOCH = 1.2                    # m – ab hier nimmt ein Möbel vor dem Fenster Licht
VOR_FENSTER = 0.4             # m
BALKON_FREI = 0.5             # m – Streifen vor der Balkontür, in dem nichts stehen darf
ZELLE = 0.05                  # m – Raster für die Laufwege
DARF_UEBERLAPPEN = ("teppich",)
AUF_MOEBELN = ("tischleuchte", "tv", "pflanze")          # stehen auf einer Fläche
BASIS = {                     # ohne diese Stücke ist der Raum nicht „eingerichtet“ (eine Gruppe = eines davon)
    "schlafzimmer": [{"bett"}, {"schrank", "kommode", "regal"}],
    "gaestezimmer": [{"bett", "sofa"}],
    "kinderzimmer": [{"bett", "etagenbett"}, {"schrank", "kommode", "regal"}],
    "wohnzimmer": [{"sofa", "sessel"}, {"couchtisch", "beistelltisch"}],
    "esszimmer": [{"esstisch"}, {"stuhl"}],
    "buero": [{"schreibtisch"}, {"regal", "schrank", "kommode"}],
    "studio": [{"bett"}, {"schrank", "kommode", "regal"}],
}


def _am_boden(m: Moebel) -> bool:
    return not (m.ist_wandobjekt or m.ist_deckenobjekt or m.typ in DARF_UEBERLAPPEN)


def _schnitt(a, b) -> float:
    return max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))


def _streifen(raum: Raum, wand: str, von: float, bis: float, tief: float) -> tuple[float, float, float, float]:
    return {"unten": (von, 0.0, bis, tief), "oben": (von, raum.tiefe - tief, bis, raum.tiefe),
            "links": (0.0, von, tief, bis), "rechts": (raum.breite - tief, von, raum.breite, bis)}[wand]


def erreichbar(lay: Layout, person: float = PERSON) -> np.ndarray:
    """Raster: Wohin kommt eine `person` breite Person von der Zimmertür aus? (True = erreichbar)"""
    raum = lay.raum
    nx, ny = int(np.ceil(raum.breite / ZELLE)), int(np.ceil(raum.tiefe / ZELLE))
    X, Y = np.meshgrid((np.arange(nx) + 0.5) * ZELLE, (np.arange(ny) + 0.5) * ZELLE, indexing="ij")
    r = person / 2
    frei = (X >= r - ZELLE) & (X <= raum.breite - r + ZELLE) & (Y >= r - ZELLE) & (Y <= raum.tiefe - r + ZELLE)
    for m in lay.moebel:
        if not _am_boden(m) or m.typ in ("stuhl", "tischleuchte"):          # ein Stuhl lässt sich wegschieben
            continue
        x1, y1, x2, y2 = m.rechteck
        dx, dy = np.maximum(np.maximum(x1 - X, X - x2), 0), np.maximum(np.maximum(y1 - Y, Y - y2), 0)
        frei &= np.hypot(dx, dy) >= r - ZELLE / 2
    da = np.zeros_like(frei)
    tueren = [o for o in raum.oeffnungen if o.typ == "tuer"]
    start = deque()
    for t in tueren:
        x1, y1, x2, y2 = _streifen(raum, t.wand, t.von, t.bis, 0.6)
        for i, j in zip(*np.nonzero(frei & (X >= x1) & (X <= x2) & (Y >= y1) & (Y <= y2))):
            da[i, j] = True
            start.append((i, j))
    while start:
        i, j = start.popleft()
        for a, b in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
            if 0 <= a < nx and 0 <= b < ny and frei[a, b] and not da[a, b]:
                da[a, b] = True
                start.append((a, b))
    return da


def _kommt_hin(da: np.ndarray, rechteck, weite: float = PERSON / 2 + 0.2) -> bool:
    x1, y1, x2, y2 = rechteck
    nx, ny = da.shape
    X, Y = np.meshgrid((np.arange(nx) + 0.5) * ZELLE, (np.arange(ny) + 0.5) * ZELLE, indexing="ij")
    dx, dy = np.maximum(np.maximum(x1 - X, X - x2), 0), np.maximum(np.maximum(y1 - Y, Y - y2), 0)
    return bool((da & (np.hypot(dx, dy) <= weite)).any())


def pruefen(lay: Layout, vollstaendig: bool = True) -> list[str]:
    """Alle harten Verstöße in Worten. vollstaendig=True verlangt zusätzlich die Basis-Möbel des Raumtyps."""
    raum, aus = lay.raum, []
    boden = [m for m in lay.moebel if _am_boden(m)]
    for m in boden:
        x1, y1, x2, y2 = m.rechteck
        if min(x1, y1) < -TOLERANZ or x2 > raum.breite + TOLERANZ or y2 > raum.tiefe + TOLERANZ:
            aus.append(f"{m.name} ragt aus dem Raum")
    for i, a in enumerate(boden):
        for b in boden[i + 1:]:
            if {a.typ, b.typ} & set(AUF_MOEBELN) or "stuhl" in (a.typ, b.typ):
                continue                                    # Lampe auf dem Nachttisch, Stuhl unter dem Tisch
            if _schnitt(a.rechteck, b.rechteck) > 0.005:
                aus.append(f"{a.name} überlappt {b.name} ({_schnitt(a.rechteck, b.rechteck):.2f} m²)")
    for o in raum.oeffnungen:
        if o.typ in ("tuer", "balkontuer"):
            tief = min(o.breite, TUERBLATT) if o.typ == "tuer" else BALKON_FREI
            zone = _streifen(raum, o.wand, o.von + TOLERANZ, o.bis - TOLERANZ, tief - TOLERANZ)
            for m in boden:
                if _schnitt(m.rechteck, zone) > 0.005:
                    aus.append(f"{m.name} steht vor der {'Tür' if o.typ == 'tuer' else 'Balkontür'}")
        elif o.ist_fenster:
            zone = _streifen(raum, o.wand, o.von, o.bis, VOR_FENSTER)
            for m in boden:
                if m.hoehe > max(HOCH, o.bruestung) and m.typ not in ("stehleuchte", "pflanze") \
                        and _schnitt(m.rechteck, zone) > 0.02:
                    aus.append(f"{m.name} ({m.hoehe:.2f} m hoch) steht vor dem Fenster")
    if any(o.typ == "tuer" for o in raum.oeffnungen):
        da = erreichbar(lay)
        for m in boden:
            if m.typ in ("bett", "schrank", "kommode", "schreibtisch", "sofa", "esstisch", "regal", "etagenbett") \
                    and not _kommt_hin(da, m.rechteck):
                aus.append(f"{m.name} ist von der Tür aus nicht erreichbar")
        for o in raum.oeffnungen:
            if o.typ == "balkontuer" and not _kommt_hin(da, _streifen(raum, o.wand, o.von, o.bis, 0.1)):
                aus.append("Balkontür ist nicht erreichbar")
    if vollstaendig:
        typen = {m.typ for m in lay.moebel}
        for gruppe in BASIS.get(raum.raumtyp, []):
            if not typen & gruppe:
                aus.append(f"nicht eingerichtet: {' / '.join(sorted(gruppe))} fehlt")
    return aus


def weiche_befunde(lay: Layout) -> list[str]:
    """Kein Fehler, aber laut Buch ungünstig – zum Zählen über viele Räume."""
    raum, aus = lay.raum, []
    for b in (m for m in lay.moebel if m.typ in ("bett", "etagenbett")):
        x1, y1, x2, y2 = b.rechteck
        hx, hy = b.hinten
        luecke = {(-1, 0): x1, (1, 0): raum.breite - x2, (0, -1): y1, (0, 1): raum.tiefe - y2}[(hx, hy)]
        if luecke > 0.15:
            aus.append("Kopfende ohne Wand")
            continue
        wand = {(-1, 0): "links", (1, 0): "rechts", (0, -1): "unten", (0, 1): "oben"}[(hx, hy)]
        von, bis = (y1, y2) if hx else (x1, x2)
        for o in raum.oeffnungen:
            if o.wand == wand and min(bis, o.bis) - max(von, o.von) > 0.1:
                aus.append("Kopfende unter dem Fenster" if o.ist_fenster else "Kopfende an der Türwand-Öffnung")
    return aus
