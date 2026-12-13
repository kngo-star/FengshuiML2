"""Zimmertüren aus SegFormer: welche Türfläche wird übernommen, welche nicht – und warum."""
import numpy as np

from fengshui.foto import Erkennung
from fengshui.modell import Oeffnung, Raum
from fengshui.segment import (ADE_FENSTER, ADE_TUER, TUER_CONF, erkennungen_aus_segmentierung,
                              tuer_kandidaten)

H, W = 400, 600


def _lab():
    return np.zeros((H, W), np.uint8)


def _gruende(lab, vorhandene=()):
    return [g for _, g in tuer_kandidaten(lab, list(vorhandene))[1]]


def test_massive_tuer_wird_uebernommen():
    """Stockfoto „white“: weiße Tür an der linken Wand – SegFormer sieht sie, YOLOE nicht."""
    lab = _lab()
    lab[60:360, 40:150] = ADE_TUER
    neu = erkennungen_aus_segmentierung(lab, [])
    assert [e.typ for e in neu] == ["tuer"]
    assert neu[0].label == "segformer door" and neu[0].conf == TUER_CONF and neu[0].poly
    assert erkennungen_aus_segmentierung(lab, [], tueren=False) == []       # alter Stand: nur Glastüren


def test_glastuer_bleibt_fenster():
    lab = _lab()
    lab[60:200, 200:320] = ADE_FENSTER
    lab[60:360, 322:400] = ADE_TUER                    # grenzt ans Fensterglas → Balkon-/Erkertür
    neu = erkennungen_aus_segmentierung(lab, [])
    assert [e.typ for e in neu] == ["fenster"] and neu[0].box[2] >= 395


def test_kleine_und_liegende_flaechen_sind_keine_tuer():
    lab = _lab()
    lab[100:160, 40:80] = ADE_TUER                     # 15 % der Bildhöhe: Bild, Rauschen
    assert _gruende(lab)[0].startswith("zu klein")
    lab = _lab()
    lab[100:250, 40:260] = ADE_TUER                    # breiter als hoch
    assert _gruende(lab)[0].startswith("nicht hochkant")


def test_schranktuer_wird_aussortiert():
    """Türfläche mitten in einer Schrankfront (ADE20K: wardrobe) – Schranktür, nicht die Zimmertür."""
    lab = _lab()
    lab[50:370, 20:400] = 35                           # wardrobe
    lab[60:360, 140:240] = ADE_TUER
    assert _gruende(lab)[0].startswith("Schrankfront")
    lab = _lab()                                       # oder YOLOE hat dort einen Schrank erkannt
    lab[60:360, 140:240] = ADE_TUER
    schrank = Erkennung("kleiderschrank", "wardrobe", 0.6, (100, 40, 300, 370))
    assert _gruende(lab, [schrank])[0] == "liegt auf einem erkannten Schrank"


def test_yoloe_tuer_kommt_nicht_doppelt():
    lab = _lab()
    lab[60:360, 40:150] = ADE_TUER
    yolo = Erkennung("tuer", "door", 0.6, (35, 55, 155, 365))
    assert _gruende(lab, [yolo]) == ["YOLOE hat diese Tür schon"]
    assert erkennungen_aus_segmentierung(lab, [yolo]) == []


def test_pruefung_in_metern():
    from fengshui.foto3d import _seg_tuer_pruefen
    assert _seg_tuer_pruefen(oben=2.05, unten=0.0, breite=0.86) is None
    assert _seg_tuer_pruefen(2.05, 0.0, 1.6) is None                                   # zweiflügelig
    assert _seg_tuer_pruefen(1.2, 0.0, 0.8) is None              # niedrig → wird danach zur Kniestock-Klappe
    assert "über dem Boden" in _seg_tuer_pruefen(2.2, 0.6, 0.8)                      # Oberschranktür
    assert "hoch" in _seg_tuer_pruefen(3.1, 0.0, 0.9)                                 # raumhoher Schrank
    assert "hoch" in _seg_tuer_pruefen(1.6, 0.0, 0.8)                                 # weder Tür noch Klappe
    assert "breit" in _seg_tuer_pruefen(2.1, 0.0, 2.4)                                # Schrankfront
    assert "breit" in _seg_tuer_pruefen(2.1, 0.0, 0.3)
    # Bildrand: was abgeschnitten ist, wird nicht geprüft
    assert _seg_tuer_pruefen(3.1, 0.0, 0.9, oben_im_bild=False) is None
    assert _seg_tuer_pruefen(2.0, 0.6, 0.9, unten_im_bild=False) is None
    assert _seg_tuer_pruefen(2.0, 0.0, 0.3, ganz_breit=False) is None
    assert "breit" in _seg_tuer_pruefen(2.0, 0.0, 2.3, ganz_breit=False)


def _zimmer_mit_tuer_hinten():
    """Demo-Zimmer (Kamera links unten in der Ecke) mit Tür in der Rückwand, voll im Bild."""
    from fengshui.demo_zimmer import leeres_zimmer
    raum = Raum("Test", 3.8, 4.4, raumtyp="schlafzimmer", hoehe=2.5, oeffnungen=[
        Oeffnung("tuer", wand="oben", von=2.4, breite=0.9, hoehe=2.0),
        Oeffnung("fenster", wand="oben", von=0.5, breite=1.4, bruestung=0.9, hoehe=1.3)])
    rgb, tiefe, kam, erk, _ = leeres_zimmer(raum)
    tuer = next(e for e in erk if e.typ == "tuer")
    assert 3 <= tuer.box[0] and tuer.box[2] <= rgb.shape[1] - 3, "Tür muss ganz im Bild sein"
    tuer.label = "segformer door"                  # so, als hätte nur SegFormer sie gefunden
    return rgb, tiefe, kam, erk, tuer


def test_segformer_tuer_landet_im_grundriss():
    from fengshui.foto3d import vermesse
    rgb, tiefe, kam, erk, tuer = _zimmer_mit_tuer_hinten()
    v = vermesse(rgb.shape[:2], tiefe, kam, erk, "schlafzimmer", kamera_in_ecke=True)
    assert tuer.verworfen is None
    t = [o for o in v.layout.raum.oeffnungen if o.typ == "tuer"]
    assert len(t) == 1 and t[0].wand == "oben" and abs(t[0].von - 2.4) < 0.25 and abs(t[0].breite - 0.9) < 0.2


def test_schwebende_tuerflaeche_wird_verworfen():
    """Untere Hälfte fehlt (z. B. Oberschrank): hängt über dem Boden → keine Zimmertür im Grundriss."""
    from fengshui.foto3d import vermesse
    rgb, tiefe, kam, erk, tuer = _zimmer_mit_tuer_hinten()
    x1, y1, x2, y2 = tuer.box
    mitte = y1 + (y2 - y1) * 0.5
    tuer.box = (x1, y1, x2, mitte)
    tuer.poly = [[x, min(y, mitte)] for x, y in tuer.poly]
    v = vermesse(rgb.shape[:2], tiefe, kam, erk, "schlafzimmer", kamera_in_ecke=True)
    assert tuer.verworfen and "über dem Boden" in tuer.verworfen
    assert not any(o.typ == "tuer" and o.wand == "oben" for o in v.layout.raum.oeffnungen)


def test_segformer_tuer_ist_kein_massstab():
    """Nur YOLOE-Türen kalibrieren den Maßstab – eine falsch erkannte Schrankfront soll ihn nicht verziehen."""
    from fengshui.foto3d import vermesse
    rgb, tiefe, kam, erk, tuer = _zimmer_mit_tuer_hinten()
    tuer.label = "door"
    mit_yoloe = vermesse(rgb.shape[:2], tiefe * 0.8, kam, erk, "schlafzimmer", kamera_in_ecke=True)
    tuer.label = "segformer door"
    nur_seg = vermesse(rgb.shape[:2], tiefe * 0.8, kam, erk, "schlafzimmer", kamera_in_ecke=True)
    assert any("Tür" in q for q, *_ in mit_yoloe.stimmen)
    assert not any("Tür" in q for q, *_ in nur_seg.stimmen)


def test_verworfene_tuer_zaehlt_nicht_als_sicher():
    from types import SimpleNamespace
    from fengshui.einrichten import tuer_unsicher
    raum = Raum("T", 4, 4, oeffnungen=[Oeffnung("tuer", "unten", 1, 0.9)])
    e = Erkennung("tuer", "segformer door", 0.5, (100, 50, 200, 380))
    v = SimpleNamespace(layout=SimpleNamespace(raum=raum), erkennungen=[e], kamera=SimpleNamespace(breite=600))
    assert tuer_unsicher(v) is False
    e.verworfen = "hängt 0.60 m über dem Boden"
    assert tuer_unsicher(v) is True


def _demo_mit_segformer():
    """Demo-Zimmer, in dem YOLOE nur das Fenster findet; SegFormer sieht Tür, Oberschrank, Fleck, Glastür."""
    from fengshui.demo_zimmer import leeres_zimmer
    from fengshui.foto3d import maske_aus_erkennung, vermesse
    from fengshui.segment import erkennungen_aus_segmentierung
    raum = Raum("Test", 3.8, 4.4, raumtyp="schlafzimmer", hoehe=2.5, oeffnungen=[
        Oeffnung("tuer", wand="oben", von=2.4, breite=0.9, hoehe=2.0),
        Oeffnung("fenster", wand="oben", von=0.5, breite=1.4, bruestung=0.9, hoehe=1.3)])
    rgb, tiefe, kam, erk, _ = leeres_zimmer(raum)
    H_, W_ = rgb.shape[:2]
    tuer = next(e for e in erk if e.typ == "tuer")
    fenster = next(e for e in erk if e.typ == "fenster")
    lab = np.zeros((H_, W_), np.uint8)
    lab[maske_aus_erkennung(fenster, W_, H_)] = ADE_FENSTER
    lab[maske_aus_erkennung(tuer, W_, H_)] = ADE_TUER                       # echte Zimmertür (YOLOE übersieht sie)
    fx1, fy1, fx2, fy2 = (int(c) for c in fenster.box)
    lab[fy1:fy2 + 40, fx2 + 1:fx2 + 40] = ADE_TUER                          # Glastür direkt neben dem Fenster
    tx1, ty1, tx2, ty2 = (int(c) for c in tuer.box)
    lab[ty1:ty1 + int(0.75 * (ty2 - ty1)), tx2 + 25:tx2 + 85] = ADE_TUER    # schwebt ~0,5 m über dem Boden
    lab[40:100, 1100:1140] = ADE_TUER                                        # kleiner Fleck an der Decke
    yolo = [fenster]
    alles = yolo + erkennungen_aus_segmentierung(lab, yolo)
    v = vermesse(rgb.shape[:2], tiefe, kam, alles, "schlafzimmer", kamera_in_ecke=True)
    v_alt = vermesse(rgb.shape[:2], tiefe, kam, yolo + erkennungen_aus_segmentierung(lab, yolo, tueren=False),
                     "schlafzimmer", kamera_in_ecke=True)
    return rgb, v, alles, lab, v_alt


def test_pruefbild_und_tabellenzeile():
    from fengshui.tuer_pruefung import pruefbild, uebersicht, zeile
    rgb, v, erk, lab, v_alt = _demo_mit_segformer()
    z = zeile("demo", v, erk, lab, v_alt)
    assert z["yoloe"] == 0 and z["segformer_im_grundriss"] == 1
    assert z["segformer_verworfen_meter"] == 1 and "über dem Boden" in z["gruende"]
    assert z["segformer_verworfen_bild"] == 1 and "zu klein" in z["gruende"]
    assert z["glastueren"] == 1
    assert "Wand „oben“" in z["grundriss"]
    t_alt = [o for o in v_alt.layout.raum.oeffnungen if o.typ == "tuer"]
    assert not any(o.wand == "oben" for o in t_alt), "vorher: Tür in der Rückwand fehlte"
    b = pruefbild(rgb, v, erk, lab, "demo", v_alt)
    assert b.shape[0] == rgb.shape[0] and b.shape[1] > rgb.shape[1] and b.dtype == np.uint8
    assert uebersicht([b, b], spalten=2, breite=300).shape[1] == 600
