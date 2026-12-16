"""Fehler aus den Stichproben (stichproben.py) mit perfekter Erkennung – also sicher Code, nicht KI:

1. Ein Hocker/Beistelltisch direkt vor der Kamera, unten abgeschnitten, galt als „liegt auf dem Bett“ und fehlte.
2. Ein Tisch in Verlängerung hinter dem Fußende galt als Nachttisch am Kopf – das Bett wurde verkehrt herum gedreht,
   obwohl das andere Ende an der Wand steht.
3. Ein angeschnittener Schrank wurde still auf 1,50 m ergänzt (wahr 0,90 m), ohne als geschätzt markiert zu sein.
"""
from fengshui import rueckfragen as rf
from fengshui.modell import Moebel, Oeffnung, Raum
from fengshui.synthetik import Szene, messen, rendern, szenen


def _gemessen(m, name):
    return next(a.gemessen for a in m.abweichungen if a.name == name)


def test_angeschnittener_tisch_vor_der_kamera_liegt_nicht_auf_dem_bett():
    s = Szene("Tisch vor der Kamera", Raum("R", 3.79, 3.33, "schlafzimmer", 2.5,
                                            [Oeffnung("fenster", "oben", 1.29, 1.2, bruestung=0.9, hoehe=1.3)]), [
        Moebel("bett", 1.4, 2.0, 0.5, "Bett", x=2.35, y=2.33, rot=180),
        Moebel("beistelltisch", 0.47, 0.51, 0.5, "Beistelltisch", x=1.23, y=1.42, rot=270),
    ], kamera=(0.35, 0.35, 1.5), ziel=(2.65, 2.83, 0.6))
    rgb, _, _, erk = rendern(s)
    tisch = next(e for e in erk if e.typ == "beistelltisch")
    assert tisch.box[3] >= rgb.shape[0] - 1, "Voraussetzung: unten vom Bildrand abgeschnitten"
    m = messen(s)
    g = _gemessen(m, "Beistelltisch")
    assert g is not None, "angeschnittener Tisch vor der Kamera fehlt im Grundriss"
    assert abs(g.x - 1.23) < 0.3 and abs(g.y - 1.42) < 0.3


def test_kissen_auf_dem_bett_wird_weiter_verworfen():
    """Gegenprobe: Was wirklich auf dem Bett liegt (hier ein „Hocker“ auf der Matratze), bleibt Kram."""
    s = Szene("Kram auf dem Bett", Raum("R", 3.8, 3.6, "schlafzimmer", 2.5,
                                         [Oeffnung("fenster", "oben", 0.3, 1.0, bruestung=0.9, hoehe=1.3)]), [
        Moebel("bett", 1.4, 2.0, 0.5, "Bett", x=2.3, y=2.6, rot=180),
    ], kamera=(0.35, 0.35, 1.5), ziel=(2.5, 2.8, 0.5))
    rgb, tiefe, kam, erk = rendern(s)
    import numpy as np
    from fengshui.foto import Erkennung
    from fengshui.foto3d import vermesse
    bett = next(e for e in erk if e.typ == "bett")
    x1, y1, x2, y2 = bett.box
    cx, cy = (x1 + x2) / 2, y1 + (y2 - y1) * 0.35                  # Mitte der Matratze im Bild
    box = (cx - 30, cy - 20, cx + 30, cy + 20)
    kram = Erkennung("hocker", "kissen", 0.8, box, [(box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3])])
    v = vermesse(rgb.shape[:2], tiefe, kam, erk + [kram], "schlafzimmer", kamera_in_ecke=True, randobjekte_fest=False)
    assert kram.verworfen, "Kram auf der Matratze darf kein Bodenmöbel werden"
    assert not any(m.typ == "hocker" for m in v.layout.moebel) and np.isfinite(v.layout.raum.breite)


def test_tisch_hinter_dem_fussende_dreht_das_bett_nicht():
    s = Szene("Bank am Fußende", Raum("R", 4.66, 4.04, "schlafzimmer", 2.5,
                                       [Oeffnung("fenster", "oben", 1.73, 1.2, bruestung=0.9, hoehe=1.3)]), [
        Moebel("bett", 1.4, 2.0, 0.5, "Bett", x=2.89, y=3.04, rot=180),          # Kopfende an der Wand oben
        Moebel("kommode", 1.24, 0.46, 0.85, "Kommode", x=4.43, y=1.72, rot=270),
        Moebel("nachttisch", 0.48, 0.36, 0.5, "Tischchen", x=2.93, y=1.24, rot=180),   # 0,6 m hinter dem Fußende
    ], kamera=(0.35, 0.35, 1.5), ziel=(3.26, 3.43, 0.6))
    b = _gemessen(messen(s), "Bett")
    assert b.rot % 360 == 180, "Kopfende gehört an die Wand, nicht zum Tischchen hinter dem Fußende"


def test_nachttisch_zwischen_kopfende_und_wand_zaehlt_weiter():
    """Gegenprobe (rotes Schlafzimmer): Nachttisch HINTER dem Kopfende, gleich danach die Wand."""
    s = {x.name: x for x in szenen()}["Bett hinter Schrank"]
    b = _gemessen(messen(s), "Bett")
    assert b.rot % 360 == 270


def test_angeschnittener_schrank_ist_als_geschaetzt_markiert():
    s = {x.name: x for x in szenen()}["Bett hinter Schrank"]
    v = messen(s).vermessung
    schrank = next(m for m in v.layout.moebel if m.typ == "schrank")
    assert "breite" in schrank.unsicher and "übliches Maß" in schrank.notiz
    assert any("Schrank" in u and "geschätzt" in u for u in rf.unklar(v))
    bett = next(m for m in v.layout.moebel if m.typ == "bett")
    assert "breite" not in bett.unsicher or "richtung" not in bett.unsicher
