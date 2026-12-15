"""
Synthetischer Test-Raum OHNE Foto: ein Zimmer mit Möbeln, deren Maße, Lage und Drehung genau bekannt sind.

Wozu? Um zu trennen, WO ein Fehler entsteht. Der Raum wird exakt berechnet (Tiefenkarte + perfekte Erkennungen) und
geht dann durch dieselbe Vermessung wie ein echtes Foto:

    echtes Foto:        KI-Erkennung (kann irren) → KI-Tiefe (kann irren) → foto3d.vermesse → Grundriss
    synthetischer Raum: exakte Masken             → exakte Tiefe          → foto3d.vermesse → Grundriss

Stimmt der Grundriss hier nicht, liegt der Fehler sicher im Code. Stimmt er hier, aber nicht beim Foto, liegt er an
der Erkennung oder der Tiefenschätzung. Aufruf: python diagnose_raum.py
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from .demo_zimmer import leeres_zimmer
from .foto import Erkennung, _umrisse
from .foto3d import Vermessung, vermesse
from .modell import Moebel, Oeffnung, Raum

KOPFTEIL_DICKE = 0.06      # m
MIN_PIXEL = 150            # weniger sichtbare Pixel: das Möbel gilt als nicht zu sehen


@dataclass
class Szene:
    name: str
    raum: Raum
    moebel: list[Moebel]
    kamera: tuple[float, float, float] = (0.35, 0.35, 1.45)
    ziel: Optional[tuple[float, float, float]] = None
    blickwinkel: float = 70.0
    kopfteil: float = 0.0                    # m über der Matratze (0 = Bett ohne Kopfteil)
    foto_von_tuer: bool = True
    bemerkung: str = ""


@dataclass
class Abweichung:
    """Wahr gegen gemessen für ein Möbel – alles in Metern und Grad."""
    name: str
    wahr: Moebel
    gemessen: Optional[Moebel]

    @property
    def fehlt(self) -> bool:
        return self.gemessen is None

    @property
    def d_breite(self) -> float:
        return self.gemessen.breite - self.wahr.breite

    @property
    def d_tiefe(self) -> float:
        return self.gemessen.tiefe - self.wahr.tiefe

    @property
    def d_lage(self) -> float:
        return math.hypot(self.gemessen.x - self.wahr.x, self.gemessen.y - self.wahr.y)

    @property
    def achse_falsch(self) -> bool:
        """Längs- und Querachse vertauscht (um 90° gedreht). Bei fast quadratischen Möbeln ohne Bedeutung."""
        if abs(self.wahr.breite - self.wahr.tiefe) <= 0.1:
            return False
        return (self.gemessen.rot - self.wahr.rot) % 180 != 0

    def zeile(self) -> str:
        w = self.wahr
        t = f"{self.name:14s} wahr {w.breite:.2f}×{w.tiefe:.2f} rot {w.rot:3d}"
        if self.fehlt:
            return t + "  →  FEHLT"
        m = self.gemessen
        return (t + f"  →  {m.breite:.2f}×{m.tiefe:.2f} rot {m.rot:3d}   Δb {self.d_breite:+.2f}  Δt {self.d_tiefe:+.2f}"
                    f"  Lage {self.d_lage:.2f} m" + ("  ACHSE FALSCH" if self.achse_falsch else ""))


@dataclass
class Messung:
    szene: Szene
    vermessung: Vermessung
    abweichungen: list[Abweichung] = field(default_factory=list)
    raum_masse: tuple[float, float] = (0.0, 0.0)          # gemessen, in den Achsen der Szene

    @property
    def d_raum(self) -> tuple[float, float]:
        w = self.szene.raum
        return self.raum_masse[0] - w.breite, self.raum_masse[1] - w.tiefe

    def finde(self, name: str) -> Abweichung:
        return next(a for a in self.abweichungen if a.name == name)

    def text(self) -> str:
        w, (b, t) = self.szene.raum, self.raum_masse
        z = [f"■ {self.szene.name}: Raum wahr {w.breite:.2f}×{w.tiefe:.2f}  →  gemessen {b:.2f}×{t:.2f} m"
             + (f"   ({self.szene.bemerkung})" if self.szene.bemerkung else "")]
        return "\n".join(z + ["    " + a.zeile() for a in self.abweichungen])


def _quader(m: Moebel, kopfteil: float) -> list[tuple[float, float, float, float, float]]:
    x1, y1, x2, y2 = m.rechteck
    q = [(x1, y1, x2, y2, m.hoehe)]
    if m.typ == "bett" and kopfteil > 0:
        hx, hy = m.hinten
        d = KOPFTEIL_DICKE
        if hx:
            q.append((x2 - d, y1, x2, y2, m.hoehe + kopfteil) if hx > 0 else (x1, y1, x1 + d, y2, m.hoehe + kopfteil))
        else:
            q.append((x1, y2 - d, x2, y2, m.hoehe + kopfteil) if hy > 0 else (x1, y1, x2, y1 + d, m.hoehe + kopfteil))
    return q


def rendern(sz: Szene, breite: int = 960, hoehe: int = 640, rauschen: float = 0.004):
    """(Bildform, Tiefenkarte, Kamera, Erkennungen) – die Masken berücksichtigen Verdeckung durch andere Möbel."""
    quader, besitzer = [], []
    for m in sz.moebel:
        for q in _quader(m, sz.kopfteil):
            quader.append(q)
            besitzer.append(m)
    kw = dict(bild_breite=breite, bild_hoehe=hoehe, kamera=sz.kamera, blickwinkel_grad=sz.blickwinkel, ziel=sz.ziel)
    rgb, tiefe, kam, erk, _ = leeres_zimmer(sz.raum, hindernisse=quader, rauschen=rauschen, **kw)
    # Instanzmasken: welches Möbel ist am Pixel das vorderste? (Tiefe je Möbel einzeln, dann Minimum)
    je = [leeres_zimmer(sz.raum, hindernisse=_quader(m, sz.kopfteil), rauschen=0.0, **kw)[1] for m in sz.moebel]
    leer = leeres_zimmer(sz.raum, rauschen=0.0, **kw)[1]
    alle = np.stack(je + [leer])
    vorn = np.where(alle.min(0) < leer - 1e-4, alle.argmin(0), -1)
    for i, m in enumerate(sz.moebel):
        maske = vorn == i
        if maske.sum() < MIN_PIXEL:
            continue
        ys, xs = np.nonzero(maske)
        teile = _umrisse(maske)
        erk.append(Erkennung(m.typ, f"synthetisch {m.name}", 0.9,
                             (float(xs.min()), float(ys.min()), float(xs.max()), float(ys.max())),
                             max(teile, key=len) if teile else None, polys=tuple(teile)))
    # Türen und Fenster, die ganz hinter Möbeln liegen, sieht auch das Modell nicht
    return rgb, tiefe, kam, erk


def ins_szenensystem(sz: Szene, v: Vermessung) -> tuple[dict, tuple[float, float]]:
    """Gemessene Möbel in die Koordinaten der Szene umrechnen: ({Name: Moebel}, (Raumbreite, Raumtiefe)).

    Die Vermessung richtet ihre Achsen nach Wänden und Blick aus – ihr Grundriss darf gegenüber der Szene um
    90/180/270° gedreht sein, und der Nullpunkt hängt an Wänden, die das Foto evtl. gar nicht zeigt. Beides ist kein
    Messfehler. Darum: Drehung aus der Blickrichtung, Lage relativ zur Kamera (die steht in beiden gleich)."""
    ziel = sz.ziel if sz.ziel is not None else (sz.raum.breite * 0.82, sz.raum.tiefe * 0.9, 0.95)
    wahr = math.degrees(math.atan2(ziel[1] - sz.kamera[1], ziel[0] - sz.kamera[0]))
    mess = math.degrees(math.atan2(v.kamera_blick[1], v.kamera_blick[0]))
    k = int(round((wahr - mess) / 90.0)) % 4                     # Vierteldrehungen gegen den Uhrzeigersinn
    c, s_ = [(1, 0), (0, 1), (-1, 0), (0, -1)][k]
    out = {}
    for m in v.layout.moebel:
        dx, dy = m.x - v.kamera_pos[0], m.y - v.kamera_pos[1]
        n = m.kopie()
        n.x, n.y = sz.kamera[0] + c * dx - s_ * dy, sz.kamera[1] + s_ * dx + c * dy
        n.rot = (m.rot - 90 * k) % 360                           # rot zählt im Uhrzeigersinn
        out[m.name] = n
    r = v.layout.raum
    return out, ((r.tiefe, r.breite) if k % 2 else (r.breite, r.tiefe))


def messen(sz: Szene, **kw) -> Messung:
    rgb, tiefe, kam, erk = rendern(sz)
    v = vermesse(rgb.shape[:2], tiefe, kam, erk, sz.raum.raumtyp, kamera_in_ecke=True, foto_von_tuer=sz.foto_von_tuer,
                 randobjekte_fest=False, **({"luecken_spaeter": True} | kw))
    try:
        from .foto3d import luecken_schliessen
        v.hinweise += luecken_schliessen(v)
    except ImportError:
        pass
    gemessen = {v.erkennungen[i].label: n for n, i in v.quelle.items()}
    nach_name, masse = ins_szenensystem(sz, v)
    abw = []
    sichtbar = {e.label for e in erk}
    for m in sz.moebel:
        label = f"synthetisch {m.name}"
        if label in sichtbar:
            abw.append(Abweichung(m.name, m, nach_name.get(gemessen.get(label))))
    return Messung(sz, v, abw, masse)


# ---------------------------------------------------------------------------------------------- Test-Räume
def _bett(b, x, y, rot, t=2.0, h=0.5, name="Bett"):
    return Moebel("bett", b, t, h, name=name, x=x, y=y, rot=rot)


def szenen() -> list[Szene]:
    """Räume, die genau die gemeldeten Fehler nachstellen (Maße erfunden, aber typisch)."""
    fenster_r = Oeffnung("fenster", "rechts", 0.6, 1.5, bruestung=0.9, hoehe=1.3)
    out = []
    # 1 · wie das rote Schlafzimmer: Schrank verdeckt die vordere Ecke des Betts, Nachttisch in der Lücke dahinter
    out.append(Szene("Bett hinter Schrank", Raum("S1", 4.5, 2.9, "schlafzimmer", 2.5, [fenster_r]), [
        Moebel("schrank", 0.9, 0.6, 2.1, name="Schrank", x=1.35, y=2.6, rot=180),
        _bett(1.4, 2.85, 2.2, 270),
        Moebel("nachttisch", 0.45, 0.4, 0.5, name="Nachttisch", x=4.2, y=2.6, rot=270),
        Moebel("hocker", 0.4, 0.4, 0.5, name="Hocker", x=4.0, y=1.25, rot=270),
        Moebel("schreibtisch", 0.9, 0.6, 0.72, name="Schreibtisch", x=4.2, y=0.55, rot=90),
    ], kamera=(0.3, 0.35, 1.45), ziel=(3.6, 1.6, 0.7), bemerkung="Schrank verdeckt eine Bettecke"))
    # 2 · Doppelbett mit Kopfteil an der Wand gegenüber
    out.append(Szene("Doppelbett 180", Raum("S2", 4.0, 4.2, "schlafzimmer", 2.5,
                                             [Oeffnung("fenster", "rechts", 1.2, 1.4, bruestung=0.9, hoehe=1.3)]), [
        _bett(1.8, 2.0, 3.2, 180),
        Moebel("nachttisch", 0.45, 0.4, 0.5, name="Nachttisch L", x=0.85, y=4.0, rot=180),
        Moebel("nachttisch", 0.45, 0.4, 0.5, name="Nachttisch R", x=3.15, y=4.0, rot=180),
        Moebel("kommode", 1.0, 0.45, 0.85, name="Kommode", x=0.225, y=2.2, rot=90),
    ], kamera=(3.6, 0.35, 1.5), ziel=(1.6, 3.2, 0.6), kopfteil=0.45))
    # 3 · schmales Bett quer zum Blick
    out.append(Szene("Einzelbett quer", Raum("S3", 3.4, 3.0, "kinderzimmer", 2.5,
                                              [Oeffnung("fenster", "oben", 0.2, 1.0, bruestung=0.9, hoehe=1.3)]), [
        _bett(0.9, 2.35, 2.5, 270, h=0.45),
        Moebel("schreibtisch", 1.2, 0.6, 0.74, name="Schreibtisch", x=0.3, y=1.9, rot=270),
    ], kamera=(1.7, 0.3, 1.4), ziel=(1.8, 2.6, 0.5), kopfteil=0.35))
    # 4 · Bett vom Bildrand abgeschnitten (nur das Fußende ist zu sehen)
    out.append(Szene("Bett am Bildrand", Raum("S4", 3.6, 4.0, "schlafzimmer", 2.5,
                                               [Oeffnung("fenster", "oben", 1.8, 1.3, bruestung=0.9, hoehe=1.3)]), [
        _bett(1.6, 1.0, 2.0, 90),
        Moebel("kommode", 1.2, 0.5, 0.9, name="Kommode", x=3.35, y=2.4, rot=270),
    ], kamera=(1.6, 0.3, 1.5), ziel=(2.9, 3.0, 0.6), bemerkung="Bett nur teilweise im Bild"))
    # 5 · kleines Zimmer, großes Bett: muss groß bleiben
    out.append(Szene("Kleines Zimmer", Raum("S5", 3.0, 2.7, "schlafzimmer", 2.5,
                                             [Oeffnung("fenster", "oben", 0.3, 1.0, bruestung=0.9, hoehe=1.3)]), [
        _bett(1.6, 2.0, 1.9, 270),
        Moebel("schrank", 1.0, 0.6, 2.0, name="Schrank", x=0.5, y=2.4, rot=180),
    ], kamera=(0.3, 0.3, 1.5), ziel=(2.2, 2.0, 0.4), bemerkung="Bett belegt 40 % der Fläche"))
    return out
