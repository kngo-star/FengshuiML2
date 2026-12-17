"""Geometrische Hilfsfunktionen für die Regelprüfung."""
from __future__ import annotations

import math
from collections import deque
from typing import Iterable, Optional

from .modell import (FLACH, VEKTOR_WAND, WAND_NORMALE, Layout, Moebel, Oeffnung, Raum)

Rect = tuple[float, float, float, float]
Punkt = tuple[float, float]


# ---------------------------------------------------------------- Rechtecke
def ueberlappung(a: Rect, b: Rect, toleranz: float = 1e-6) -> float:
    """Überlappungsfläche zweier Rechtecke."""
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= toleranz or h <= toleranz:
        return 0.0
    return w * h


def abstand_rechtecke(a: Rect, b: Rect) -> float:
    dx = max(0.0, max(a[0], b[0]) - min(a[2], b[2]))
    dy = max(0.0, max(a[1], b[1]) - min(a[3], b[3]))
    return math.hypot(dx, dy)


def abstand_punkt_rechteck(p: Punkt, r: Rect) -> float:
    dx = max(r[0] - p[0], 0.0, p[0] - r[2])
    dy = max(r[1] - p[1], 0.0, p[1] - r[3])
    return math.hypot(dx, dy)


def im_raum(m: Moebel, raum: Raum, toleranz: float = 1e-6) -> bool:
    x1, y1, x2, y2 = m.rechteck
    return x1 >= -toleranz and y1 >= -toleranz and x2 <= raum.breite + toleranz and y2 <= raum.tiefe + toleranz


def ecken(r: Rect) -> list[Punkt]:
    return [(r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3])]


# ---------------------------------------------------------------- Wände
def abstand_zur_wand(m: Moebel, raum: Raum, richtung: tuple[int, int]) -> float:
    """Abstand der Möbelkante in `richtung` zur Wand in dieser Richtung."""
    x1, y1, x2, y2 = m.rechteck
    if richtung == (0, -1):
        return y1
    if richtung == (0, 1):
        return raum.tiefe - y2
    if richtung == (-1, 0):
        return x1
    return raum.breite - x2


def spanne_quer(m: Moebel, richtung: tuple[int, int]) -> tuple[float, float]:
    """Ausdehnung des Möbels entlang einer Wand, die in `richtung` liegt."""
    x1, y1, x2, y2 = m.rechteck
    if richtung[1] != 0:      # Wand unten/oben -> entlang x
        return x1, x2
    return y1, y2


def oeffnungen_an_wand(raum: Raum, wand: str, von: float, bis: float,
                       nur: Optional[Iterable[str]] = None) -> list[Oeffnung]:
    """Öffnungen auf `wand`, die das Intervall [von, bis] überlappen."""
    erg = []
    for o in raum.oeffnungen:
        if o.wand != wand:
            continue
        if nur is not None and o.typ not in nur:
            continue
        if min(bis, o.bis) - max(von, o.von) > 0.05:
            erg.append(o)
    return erg


def an_wand(m: Moebel, raum: Raum, toleranz: float = 0.15) -> list[str]:
    """Liste der Wände, die das Möbel (fast) berührt."""
    x1, y1, x2, y2 = m.rechteck
    w = []
    if y1 <= toleranz:
        w.append("unten")
    if raum.tiefe - y2 <= toleranz:
        w.append("oben")
    if x1 <= toleranz:
        w.append("links")
    if raum.breite - x2 <= toleranz:
        w.append("rechts")
    return w


# ---------------------------------------------------------------- Personen-/Blickpunkte
def personenpunkt(m: Moebel) -> Punkt:
    """Wo sich der Kopf/Körper der Person befindet, die das Möbel benutzt."""
    hx, hy = m.hinten
    if m.typ == "bett":
        # Kopf liegt ca. 35 cm vor dem Kopfteil
        halb = m.tiefe / 2 - 0.35
        return (m.x + hx * halb, m.y + hy * halb)
    if m.typ in ("schreibtisch", "esstisch"):
        # Person sitzt ca. 45 cm hinter der Tischkante
        halb = m.tiefe / 2 + 0.45
        return (m.x + hx * halb, m.y + hy * halb)
    return (m.x, m.y)


def rueckenabstand(m: Moebel, raum: Raum) -> float:
    """Abstand zwischen Rücken der Person (bzw. Rückseite des Möbels) und der Wand dahinter."""
    if m.typ in ("schreibtisch",):
        px, py = personenpunkt(m)
        hx, hy = m.hinten
        # Abstand Personenpunkt -> Wand in Rückrichtung, minus Oberkörpertiefe (~0.25)
        if hx == 0:
            d = py if hy < 0 else raum.tiefe - py
        else:
            d = px if hx < 0 else raum.breite - px
        return max(0.0, d - 0.25)
    return abstand_zur_wand(m, raum, m.hinten)


def winkel_zu(punkt: Punkt, blick: tuple[int, int], ziel: Punkt) -> float:
    """Winkel (Grad) zwischen Blickrichtung und Richtung zum Ziel."""
    vx, vy = ziel[0] - punkt[0], ziel[1] - punkt[1]
    n = math.hypot(vx, vy)
    if n < 1e-9:
        return 0.0
    c = (vx * blick[0] + vy * blick[1]) / n
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


def sichtlinie_frei(a: Punkt, b: Punkt, hindernisse: list[Rect], schritte: int = 40) -> bool:
    """Prüft, ob die Linie a->b durch keine (hohen) Möbel verläuft."""
    for i in range(1, schritte):
        t = i / schritte
        p = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        for r in hindernisse:
            if r[0] < p[0] < r[2] and r[1] < p[1] < r[3]:
                return False
    return True


# ---------------------------------------------------------------- Türen
MAX_FLUEGEL = 0.9          # m – breitester Türflügel, der in den Raum schwenkt


def tuer_schwenkbereich(t: Oeffnung, raum: Raum) -> Rect:
    """Fläche, die eine nach innen öffnende Tür beim Aufschwenken braucht."""
    (ax, ay), (bx, by) = t.endpunkte(raum)
    nx, ny = WAND_NORMALE[t.wand]
    # Ein Türflügel ist höchstens ~0,9 m breit. Eine 2,5 m breite Balkontür (festes Glasfeld + Flügel) schwenkt
    # nicht 2,5 m in den Raum – sonst wäre die halbe Zimmerfläche gesperrt und Möbel fallen weg.
    tiefe = min(t.breite, MAX_FLUEGEL)
    x1, x2 = min(ax, bx), max(ax, bx)
    y1, y2 = min(ay, by), max(ay, by)
    if nx != 0:
        x2 = x1 + tiefe if nx > 0 else x2
        x1 = x1 if nx > 0 else x1 - tiefe
    else:
        y2 = y1 + tiefe if ny > 0 else y2
        y1 = y1 if ny > 0 else y1 - tiefe
    return (x1, y1, x2, y2)


def punkt_vor_oeffnung(o: Oeffnung, raum: Raum, abstand: float = 0.3) -> Punkt:
    mx, my = o.mitte(raum)
    nx, ny = WAND_NORMALE[o.wand]
    return (mx + nx * abstand, my + ny * abstand)


def in_tuerflucht(m: Moebel, t: Oeffnung, raum: Raum, rand: float = 0.1) -> bool:
    """Liegt das Möbel im 'Strahl', der von der Tür quer durch den Raum geht?"""
    x1, y1, x2, y2 = m.rechteck
    if t.wand in ("unten", "oben"):
        return min(x2, t.bis + rand) - max(x1, t.von - rand) > 0.05
    return min(y2, t.bis + rand) - max(y1, t.von - rand) > 0.05


def schaut_zur_oeffnung(m: Moebel, o: Oeffnung) -> bool:
    """Zeigt die Vorderseite (beim Bett: Fußende) direkt auf diese Öffnung?"""
    wand_vorne = VEKTOR_WAND[m.vorne]
    if o.wand != wand_vorne:
        return False
    a, b = spanne_quer(m, m.vorne)
    return min(b, o.bis) - max(a, o.von) > 0.05


# ---------------------------------------------------------------- Chi-Fluss
GEGENUEBER = {"unten": "oben", "oben": "unten", "links": "rechts", "rechts": "links"}


def chi_korridor(raum: Raum, mit_faktor: bool = False):
    """Konvexe Vierecke zwischen jeder Tür und jeder anderen Öffnung (Fenster/Tür).

    Buch: Chi fließt von Eingang zum Ausgang (Fenster). Liegen beide sich gegenüber,
    schneidet das Chi schnell durch den Raum (Faktor 1.0) – liegen sie über Eck,
    nimmt es einen sanfteren, gebogenen Weg (Faktor 0.5).
    """
    polys = []
    for t in raum.tueren:
        for o in raum.oeffnungen:
            if o is t or o.typ == "schranktuer":
                continue
            if o.wand == t.wand:
                continue
            a1, a2 = t.endpunkte(raum)
            b1, b2 = o.endpunkte(raum)
            faktor = 1.0 if GEGENUEBER[t.wand] == o.wand else 0.5
            poly = _konvexe_huelle([a1, a2, b1, b2])
            polys.append((poly, faktor) if mit_faktor else poly)
    return polys


def _konvexe_huelle(punkte: list[Punkt]) -> list[Punkt]:
    pts = sorted(set(punkte))
    if len(pts) <= 2:
        return pts

    def kreuz(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    unten, oben = [], []
    for p in pts:
        while len(unten) >= 2 and kreuz(unten[-2], unten[-1], p) <= 0:
            unten.pop()
        unten.append(p)
    for p in reversed(pts):
        while len(oben) >= 2 and kreuz(oben[-2], oben[-1], p) <= 0:
            oben.pop()
        oben.append(p)
    return unten[:-1] + oben[:-1]


def punkt_in_polygon(p: Punkt, poly: list[Punkt]) -> bool:
    if len(poly) < 3:
        return False
    innen = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > p[1]) != (yj > p[1]):
            xs = (xj - xi) * (p[1] - yi) / (yj - yi + 1e-12) + xi
            if p[0] < xs:
                innen = not innen
        j = i
    return innen


def anteil_im_polygon(r: Rect, poly: list[Punkt], n: int = 6) -> float:
    """Anteil (0..1) eines Rechtecks, der in einem Polygon liegt (Stichproben-Raster)."""
    treffer = 0
    for i in range(n):
        for j in range(n):
            p = (r[0] + (i + 0.5) / n * (r[2] - r[0]), r[1] + (j + 0.5) / n * (r[3] - r[1]))
            if punkt_in_polygon(p, poly):
                treffer += 1
    return treffer / (n * n)


# ---------------------------------------------------------------- Laufwege
GEHWEG = 0.6               # m – so breit soll jeder Weg im Zimmer sein
REICHWEITE = 0.25          # m – so weit neben der Person darf ein Ziel liegen und gilt noch als erreicht
KARTE_ZELLE = 0.05         # m – Raster der Laufkarte (höchstens; die Zellen teilen den Raum genau auf, darum sieht die Karte
                           # ein gedrehtes oder gespiegeltes Zimmer gleich)
EINGANG_STREIFEN = 0.65    # m – bis hierhin steht man nach dem Hereinkommen …
EINGANG_SEITE = 0.15       # m – … und so weit neben der Türmitte


class Laufkarte:
    """Wo kommt eine Person hin, die `durchgang` Meter Platz braucht? EINE Karte für alle Wege-Fragen (harte Regel H04,
    Alltags-Prüfung, freie Bodenfläche) – so können sich die Prüfungen nicht widersprechen.

    frei[i, j]: Die Person kann mit ihrer Mitte in dieser Zelle stehen. da[i, j]: … und kommt von der Zimmertür dorthin.
    Möbel werden um den halben Durchgang vergrößert; die runden Ecken sind durch fünf Rechtecke angenähert (viel
    schneller als ein Abstand je Zelle, höchstens 4 cm daneben – und nur an Ecken)."""
    ECKEN = ((1.0, 0.0), (0.92, 0.38), (0.71, 0.71), (0.38, 0.92), (0.0, 1.0))

    def __init__(self, raum: Raum, rechtecke: list[Rect], durchgang: float = GEHWEG, zelle: float = KARTE_ZELLE):
        import numpy as np
        self.raum, self.radius = raum, durchgang / 2
        self.rechtecke = rechtecke
        self.nx, self.ny = max(1, math.ceil(raum.breite / zelle - 1e-6)), max(1, math.ceil(raum.tiefe / zelle - 1e-6))
        self.zx, self.zy = raum.breite / self.nx, raum.tiefe / self.ny
        r = self.radius
        self.frei = np.zeros((self.nx, self.ny), bool)
        self.frei[self._zellen((r, r, raum.breite - r, raum.tiefe - r), True)] = True
        for x1, y1, x2, y2 in rechtecke:
            for fx, fy in self.ECKEN:
                self.frei[self._zellen((x1 - fx * r, y1 - fy * r, x2 + fx * r, y2 + fy * r))] = False
        self.da = self._von_der_tuer()

    def _zellen(self, r: Rect, mit_rand: bool = False) -> tuple[slice, slice]:
        """Zellen, deren Mitte in diesem Rechteck liegt (mit_rand: genau auf dem Rand zählt mit)."""
        e = -1e-6 if mit_rand else 1e-6
        aus = []
        for von, bis, z, n in ((r[0], r[2], self.zx, self.nx), (r[1], r[3], self.zy, self.ny)):
            a = math.ceil((von + e) / z - 0.5)
            b = math.floor((bis - e) / z - 0.5) + 1
            aus.append(slice(min(max(a, 0), n), min(max(b, 0), n)))
        return aus[0], aus[1]

    def _start(self):
        t = self.raum.haupttuer
        if t is None:
            return None
        b, d, s, m = self.raum.breite, self.raum.tiefe, EINGANG_STREIFEN, (t.von + t.bis) / 2
        von, bis = m - EINGANG_SEITE, m + EINGANG_SEITE
        return self._zellen({"unten": (von, 0.0, bis, s), "oben": (von, d - s, bis, d), "links": (0.0, von, s, bis),
                             "rechts": (b - s, von, b, bis)}[t.wand], True)

    def _von_der_tuer(self):
        import numpy as np
        start = self._start()
        if start is None:                          # keine Tür bekannt: alles Freie gilt als erreichbar (wie bisher)
            return self.frei.copy()
        if not self.frei[start].any():
            return np.zeros_like(self.frei)
        try:
            from scipy.ndimage import label
            teile, _ = label(self.frei)
            nummern = np.unique(teile[start])
            nummern = nummern[nummern > 0]
            return teile == nummern[0] if len(nummern) == 1 else np.isin(teile, nummern)
        except ImportError:                        # ohne scipy: gleiche Suche in reinem Python
            da = np.zeros_like(self.frei)
            frei, (sx, sy) = self.frei.tolist(), start
            q = deque((i, j) for i in range(sx.start, sx.stop) for j in range(sy.start, sy.stop) if frei[i][j])
            for i, j in q:
                da[i, j] = True
                frei[i][j] = False
            while q:
                i, j = q.popleft()
                for a, b in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                    if 0 <= a < self.nx and 0 <= b < self.ny and frei[a][b]:
                        frei[a][b] = False
                        da[a, b] = True
                        q.append((a, b))
            return da

    def erreicht_punkt(self, p: Punkt, reichweite: Optional[float] = None) -> bool:
        """Kommt man so nah an den Punkt, dass man ihn benutzen kann?"""
        w = self.radius + REICHWEITE if reichweite is None else reichweite
        sx, sy = self._zellen((p[0] - w, p[1] - w, p[0] + w, p[1] + w), True)
        teil = self.da[sx, sy]
        if not teil.any():
            return False
        i, j = teil.nonzero()
        dx = (i + sx.start + 0.5) * self.zx - p[0]
        dy = (j + sy.start + 0.5) * self.zy - p[1]
        return bool((dx * dx + dy * dy <= w * w + 1e-9).any())

    def erreicht_zone(self, zone: Rect) -> bool:
        """Kann man (mit der Körpermitte) irgendwo in diesem Rechteck stehen?"""
        return bool(self.da[self._zellen(zone, True)].any())

    def belegt(self):
        import numpy as np
        b = np.zeros((self.nx, self.ny), bool)
        for r in self.rechtecke:
            b[self._zellen(r)] = True
        return b

    def gehflaeche(self):
        """Bodenfläche, über die man beim Herumgehen läuft (nicht nur die Körpermitte). Raster wie frei/da."""
        import numpy as np
        k = int(round(self.radius / min(self.zx, self.zy)))
        s = np.zeros((self.nx + 2 * k + 1, self.ny + 2 * k + 1), np.int32)      # Summentabelle: Fenstersumme ohne Schleife
        s[k + 1:k + 1 + self.nx, k + 1:k + 1 + self.ny] = self.da
        s = s.cumsum(0).cumsum(1)
        s = np.pad(s, ((0, k), (0, k)), mode="edge")
        n, m, w = self.nx, self.ny, 2 * k + 1
        summe = s[w:w + n, w:w + m] - s[:n, w:w + m] - s[w:w + n, :m] + s[:n, :m]
        return (summe > 0) & ~self.belegt()

    def flaechen(self) -> tuple[float, float]:
        """(freie Bodenfläche, davon zusammenhängend begehbar) in m²."""
        z = self.zx * self.zy
        return float((~self.belegt()).sum()) * z, float(self.gehflaeche().sum()) * z


def hindernisse(layout: Layout) -> list[Rect]:
    """Alles, um das man herumgehen muss."""
    return [m.rechteck for m in layout.moebel if not m.ist_wandobjekt and m.typ not in FLACH]


_KARTE: tuple = (None, None)      # zuletzt gerechnete Karte: mehrere Regeln fragen dasselbe Layout nacheinander


def laufkarte(layout: Layout, durchgang: float = GEHWEG, zelle: float = KARTE_ZELLE) -> Laufkarte:
    global _KARTE
    r, t = layout.raum, layout.raum.haupttuer
    rechtecke = hindernisse(layout)
    schluessel = (r.breite, r.tiefe, (t.wand, t.von, t.breite) if t else None, durchgang, zelle, tuple(rechtecke))
    alt, karte = _KARTE
    if alt != schluessel:
        karte = Laufkarte(r, rechtecke, durchgang, zelle)
        _KARTE = (schluessel, karte)
    return karte


def erreichbarkeit(layout: Layout, ziele: list[Punkt], durchgang: float = GEHWEG) -> list[bool]:
    """Sind die Zielpunkte von der Haupttür aus mit einem Durchgang von `durchgang` Metern erreichbar?"""
    if layout.raum.haupttuer is None:
        return [True] * len(ziele)
    karte = laufkarte(layout, durchgang)
    return [karte.erreicht_punkt(z) for z in ziele]


def engstelle(layout: Layout, ziel, genau: float = 0.01, zelle: float = 0.02, hoechstens: float = 1.5) -> float:
    """Wie breit ist die engste Stelle auf dem breitesten Weg von der Tür zum Ziel (Meter, höchstens `hoechstens`)?
    ziel: Funktion Laufkarte -> bool. 0 = kein Weg. Feines Raster, nur für den Bericht (nicht im Optimierer)."""
    if layout.raum.haupttuer is None:
        return hoechstens
    rechtecke = hindernisse(layout)

    def geht(breite: float) -> bool:
        return ziel(Laufkarte(layout.raum, rechtecke, breite, zelle))
    unten, oben = 0.1, hoechstens
    if not geht(unten):
        return 0.0
    if geht(oben):
        return oben
    while oben - unten > genau:
        mitte = (unten + oben) / 2
        unten, oben = (mitte, oben) if geht(mitte) else (unten, mitte)
    return unten
