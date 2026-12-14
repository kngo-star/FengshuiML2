"""Bettrichtung aus dem Foto (Kopfteil, Blickrichtung, Wand) und Regel H16 (nichts mitten in den Raum)."""
import numpy as np

from fengshui.bewertung import bewerte
from fengshui.foto3d import bett_ausrichten
from fengshui.modell import Bewohner, Layout, Moebel, Oeffnung, Raum


def _punkte(x0, x1, y0, y1, n=3000, seed=1):
    r = np.random.default_rng(seed)
    return np.stack([r.uniform(x0, x1, n), r.uniform(y0, y1, n)], 1)


def test_fast_quadratisch_gesehenes_bett_liegt_in_blickrichtung():
    """Foto rotes Schlafzimmer: Bett vom Fußende fotografiert, Tiefe verkürzt (1,37 × 1,32 m sichtbar), ohne
    Kopfteil. Früher: Kopf an der Längswand (90° falsch). Jetzt: Kopf weg von der Kamera, an der Fensterwand."""
    raum = Raum("R", 4.6, 3.4)
    pts = _punkte(2.07, 3.44, 1.53, 2.85)
    h = np.full(len(pts), 0.44)
    b = bett_ausrichten(pts, h, raum, (0.3, 0.56), (0.95, 0.33), "Bett", 0.46)
    assert b.rot == 270                                   # Fuß zeigt zur Kamera (−x)
    assert abs(b.rechteck[2] - raum.breite) < 0.01        # Kopfende an der Wand
    assert abs(b.rechteck[3] - raum.tiefe) < 0.01         # Längsseite an der Wand (0,55 m Messlücke)


def test_kopfteil_entscheidet():
    raum = Raum("R", 4.0, 4.0)
    pts = _punkte(1.0, 2.6, 1.8, 3.9)
    h = np.where(pts[:, 1] > 3.6, 1.0, 0.45)             # Kopfteil an der oberen Wand
    b = bett_ausrichten(pts, h, raum, (2.0, 0.3), (0.0, 1.0), "Bett", 1.0)
    assert b.rot == 180 and abs(b.rechteck[3] - raum.tiefe) < 0.01


def test_seitlich_gesehenes_bett_mit_klarer_laengsachse():
    raum = Raum("R", 5.0, 4.0)
    pts = _punkte(1.5, 3.5, 2.5, 3.9)                     # 2,0 × 1,4 m, Längsachse quer zum Blick
    h = np.full(len(pts), 0.45)
    b = bett_ausrichten(pts, h, raum, (2.5, 0.3), (0.0, 1.0), "Bett", 0.45)
    assert b.rot in (90, 270) and 1.85 <= b.tiefe <= 2.25


def test_schreibtisch_mitten_im_raum_ist_hart_verboten():
    raum = Raum("R", 4.0, 4.0, raumtyp="schlafzimmer", oeffnungen=[Oeffnung("tuer", "unten", 0.2, 0.9)])
    t = Moebel("schreibtisch", 1.2, 0.6, 0.75, name="Schreibtisch", x=2.0, y=2.0, rot=0)
    e = bewerte(Layout(raum, [t], Bewohner()))
    assert e.befunde["H16"]
    t.y = 4.0 - 0.3                                       # an der Wand: in Ordnung
    assert not bewerte(Layout(raum, [t], Bewohner())).befunde["H16"]


def test_bett_schwebt_nicht_vor_der_wand():
    """Rotes Schlafzimmer (Originalfoto): Bettpunkte 0,72 m vor der linken Wand, auf der anderen Seite 1,76 m frei,
    Kopfende 1,3 m vor der Fensterwand – im Foto steht das Bett an beiden Wänden. Früher: Bett mitten im Raum."""
    raum = Raum("R", 4.44, 4.06)
    pts = _punkte(1.62, 3.14, 1.76, 3.34)
    h = np.full(len(pts), 0.5)
    b = bett_ausrichten(pts, h, raum, (0.3, 0.71), (0.92, 0.39), "Bett", 0.56)
    assert b.rot == 270
    assert abs(b.rechteck[2] - raum.breite) < 0.01 and abs(b.rechteck[3] - raum.tiefe) < 0.01


def test_freistehendes_doppelbett_bleibt_mittig():
    raum = Raum("R", 4.0, 4.5)
    pts = _punkte(1.2, 2.8, 2.3, 4.4)                     # Kopf an der oberen Wand, links/rechts je 1,2 m frei
    h = np.where(pts[:, 1] > 4.1, 1.0, 0.45)
    b = bett_ausrichten(pts, h, raum, (2.0, 0.3), (0.0, 1.0), "Bett", 1.0)
    assert b.rot == 180 and 1.7 < b.x < 2.3
