"""Vor-/Nachbereitung für den Vergleich mit WildDet3D und SpatialLM."""
import math

import numpy as np

from fengshui.vergleich_modelle import (Kasten, _kamera_zu_raum, lies_ply, lies_spatiallm, schreibe_ply,
                                        wilddet3d_kaesten)

# Kamera 1,5 m hoch, blickt waagrecht entlang Raum +y; Raum-Ursprung 2 m links und 0,5 m hinter der Kamera
GEO = {"n": [0.0, -1.0, 0.0], "d": 1.5, "e1": [1.0, 0.0, 0.0], "e2": [0.0, 0.0, 1.0],
       "rot": [[1.0, 0.0], [0.0, 1.0]], "links": -2.0, "unten": -0.5}


def test_kamera_zu_raum():
    xy, h = _kamera_zu_raum(np.array([[0.0, 1.5, 3.0], [1.0, 0.5, 1.0]]), GEO)
    assert np.allclose(xy, [[2.0, 3.5], [3.0, 1.5]]) and np.allclose(h, [0.0, 1.0])


def test_wilddet3d_kasten_landet_im_grundriss():
    # Bett 2,0 × 1,4 × 0,5 m, Mitte 3 m vor der Kamera am Boden (Kamera-y = 1,5 - 0,25), längs zur Blickrichtung:
    # Kasten-Achsen = Kamera-Achsen, d. h. Maß 1 (x) = 1,4, Maß 3 (z, Blick) = 2,0
    box = [0.0, 1.25, 3.0, 1.4, 0.5, 2.0, 1.0, 0.0, 0.0, 0.0]
    k = wilddet3d_kaesten([{"label": "bed", "score": 0.9, "box": box}], GEO)[0]
    assert k.typ == "bett" and abs(k.x - 2.0) < 1e-3 and abs(k.y - 3.5) < 1e-3
    assert sorted([round(k.breite, 2), round(k.tiefe, 2)]) == [1.4, 2.0] and k.laengsachse == "y"
    assert abs(k.hoehe - 0.5) < 1e-3


def test_spatiallm_ausgabe_lesen(tmp_path):
    p = tmp_path / "s.txt"
    p.write_text("wall_0=Wall(0,0,0,4,0,0,2.5,0)\nwindow_0=Window(wall_0,2,0,1.4,1.2,1.3)\n"
                 "bbox_0=Bbox(bed,1.0,2.0,0.25,1.5708,2.0,1.4,0.5)\nbbox_1=Bbox(nightstand,0.3,3.2,0.25,0,0.4,0.4,0.5)\n")
    s = lies_spatiallm(str(p))
    assert len(s["waende"]) == 1 and s["oeffnungen"][0]["typ"] == "fenster"
    bett = s["kaesten"][0]
    assert bett.typ == "bett" and abs(bett.winkel - 90) < 0.01 and bett.laengsachse == "y"
    assert s["kaesten"][1].typ == "nachttisch"


def test_ply_hin_und_zurueck(tmp_path):
    pts = np.random.default_rng(0).uniform(0, 4, (500, 3)).astype(np.float32)
    schreibe_ply(str(tmp_path / "w.ply"), pts, np.zeros((500, 3), np.uint8))
    assert np.allclose(lies_ply(str(tmp_path / "w.ply")), pts)


def test_kasten_ecken_gedreht():
    k = Kasten("bett", "Bett", 1.0, 1.0, 2.0, 1.0, 0.5, 90.0, "x")
    e = k.ecken()
    assert math.isclose(e[:, 0].max() - e[:, 0].min(), 1.0, abs_tol=1e-9)
    assert math.isclose(e[:, 1].max() - e[:, 1].min(), 2.0, abs_tol=1e-9)
