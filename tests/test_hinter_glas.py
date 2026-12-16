"""Die Holzkiste auf dem Balkon, durch die Scheibe gesehen, ist kein Schrank im Zimmer."""
import numpy as np

from fengshui.foto import Erkennung
from fengshui.foto3d import glasanteil, hinter_glas
from fengshui.modell import Raum

RAUM = Raum("schlafzimmer", 3.75, 4.27, "Test")
ALLE = ["rechts", "oben"]


def _punkte(x0, x1):
    return np.stack([np.linspace(x0, x1, 50), np.full(50, 3.0)], 1)


def test_kiste_auf_dem_balkon_zaehlt_nicht():
    assert hinter_glas(_punkte(3.90, 3.95), RAUM, ALLE, lambda: 1.0)


def test_moebel_vor_dem_fenster_und_pflanze_auf_der_fensterbank_bleiben():
    assert not hinter_glas(_punkte(3.2, 3.8), RAUM, ALLE, lambda: 1.0)
    assert not hinter_glas(_punkte(3.8, 4.0), RAUM, ALLE, lambda: 1.0)


def test_nur_hinter_glas_und_nur_hinter_einer_sichtbaren_wand():
    assert not hinter_glas(_punkte(3.9, 4.2), RAUM, ALLE, lambda: 0.2)          # Nische, kein Fenster
    assert not hinter_glas(_punkte(3.9, 4.2), RAUM, ["oben"], lambda: 1.0)      # Wand nur geschätzt: Raum ist größer


def test_glasanteil():
    f = Erkennung("fenster", "window", 0.9, (100, 100, 300, 300))
    assert glasanteil((150, 150, 200, 200), [f], (400, 400)) == 1.0
    assert 0.4 < glasanteil((50, 150, 150, 250), [f], (400, 400)) < 0.6
    assert glasanteil((150, 150, 200, 200), [], (400, 400)) == 0.0
