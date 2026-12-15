"""Von der Erkennung zum Möbel: Was früher beim Umbenennen, Filtern und Zusammenführen verloren ging."""
import os

import numpy as np

from fengshui import foto, segment
from fengshui.foto import Erkennung, bilddatei, fusionieren


def E(typ, conf, box, label=None):
    return Erkennung(typ, label or typ, conf, box)


def test_hocker_und_beistelltisch_sind_eigene_moebel():
    """Der kleine Holztisch im roten Zimmer wurde mit 74 % erkannt – und als „Stuhl“ weggeworfen."""
    k = foto.WORLD_KLASSEN
    assert k["stool"] == "hocker" and k["side table"] == "beistelltisch"
    assert k["cabinet"] == "schrank" and k["bookcase"] == "regal" and k["chest of drawers"] == "kommode"
    for typ in ("hocker", "beistelltisch"):
        assert typ in foto.STANDARD_MASSE and foto.ist_moebel(typ)
    assert foto.korrektur_typ("Hocker") == "hocker" and foto.korrektur_typ("Beistelltisch") == "beistelltisch"


def test_hocker_ueberlebt_die_vermessung():
    from fengshui.foto3d import NICHT_ALS_MOEBEL
    assert "hocker" not in NICHT_ALS_MOEBEL and "beistelltisch" not in NICHT_ALS_MOEBEL


def test_sammelbox_ueber_tisch_und_klavier_verdraengt_keins_von_beiden():
    tisch, klavier = E("schreibtisch", 0.45, (100, 200, 200, 300)), E("klavier", 0.32, (210, 190, 320, 320))
    gruppe = E("schreibtisch", 0.40, (95, 185, 325, 325))
    typen = sorted(e.typ for e in foto._dedupe([gruppe, tisch, klavier], 0.5))
    assert typen == ["klavier", "schreibtisch"]


def test_echter_schreibtisch_ist_keine_sammelbox():
    tisch = E("schreibtisch", 0.88, (100, 100, 500, 400))
    drumherum = [E("stuhl", 0.8, (200, 250, 300, 400)), E("tischleuchte", 0.4, (120, 100, 180, 200)),
                 E("hocker", 0.5, (350, 300, 450, 400))]
    assert any(e.typ == "schreibtisch" and e.conf == 0.88 for e in foto._dedupe([tisch] + drumherum, 0.5))


def test_fusionieren_mehrere_laeufe_stabiler_als_einzelner():
    box = (10, 10, 110, 110)
    stabil = fusionieren([[E("schrank", 0.4, box)], [E("schrank", 0.5, box)], [E("schrank", 0.45, box)]])
    einmal = fusionieren([[E("schrank", 0.5, box)], [], []])
    assert len(stabil) == len(einmal) == 1 and stabil[0].conf > einmal[0].conf


# ------------------------------------------------------------------------------------------ zweites Modell
def _label(klasse, box, form=(400, 600)):
    lab = np.zeros(form, np.uint8)
    lab[300:] = 3                                                  # Boden
    x1, y1, x2, y2 = box
    lab[y1:y2, x1:x2] = klasse
    return lab


def test_schrank_den_nur_segformer_sieht_kommt_dazu():
    """Rotes Zimmer: Der Schrank links fehlte, obwohl SegFormer ihn sah – genutzt wurde es nur für Fenster und Türen."""
    neu = segment.moebel_aus_segmentierung(_label(10, (0, 40, 90, 380)), [])
    assert [e.typ for e in neu] == ["schrank"] and neu[0].label.startswith("segformer")


def test_schrankwand_aus_mehreren_klassen_ist_ein_moebel():
    lab = _label(10, (0, 40, 60, 380))
    lab[40:380, 60:100] = 24                                        # „shelf“ direkt daneben
    assert len(segment.moebel_aus_segmentierung(lab, [])) == 1


def test_beide_modelle_einig_erhoeht_die_sicherheit():
    e = E("schrank", 0.33, (0, 40, 90, 380))
    assert segment.moebel_aus_segmentierung(_label(10, (0, 40, 90, 380)), [e]) == []
    assert e.conf > 0.5 and "SegFormer" in e.label


def test_rauschen_wird_kein_moebel():
    assert segment.moebel_aus_segmentierung(_label(10, (300, 100, 312, 112)), []) == []


# ------------------------------------------------------------------------------------------ Zwischendateien
def test_jedes_foto_hat_seine_eigene_zwischendatei():
    """Früher lag jedes Foto unter demselben Namen im Temp-Ordner: Bei zwei gleichzeitigen Auswertungen standen Bett
    und Schrank aus Foto A im leeren Zimmer von Foto B."""
    rgb = np.zeros((20, 20, 3), np.uint8)
    with bilddatei(rgb) as a, bilddatei(rgb) as b:
        assert a != b and os.path.exists(a) and os.path.exists(b)
    assert not os.path.exists(a) and not os.path.exists(b)


# ------------------------------------------------------------------------------------------ Protokoll
def test_protokoll_nennt_jedes_moebel_und_ausfaelle(tmp_path):
    from fengshui.demo_zimmer import demo_vermessung
    from fengshui.diagnose import protokoll_erstellen
    _, v, _ = demo_vermessung()
    p = protokoll_erstellen(v, v.erkennungen, {"Möbel (YOLOE)": "AUSFALL: Ersatz yolo11n"}, [("schrank", "closet", .18, .2)])
    t = p.text()
    assert "✗ Möbel (YOLOE)" in t and "closet" in t and "MASSE" in t
    assert os.path.getsize(p.speichern(str(tmp_path / "d.txt"))) > 100
    import json
    assert "modelle" in json.load(open(p.speichern(str(tmp_path / "d.json")), encoding="utf-8"))


def test_layout_pruefen_findet_unmoegliche_masse():
    from fengshui.diagnose import layout_pruefen
    from fengshui.modell import Bewohner, Layout, Moebel, Raum
    raum = Raum("R", 2.5, 2.5, "schlafzimmer", 2.5, [])
    ok = Layout(raum, [Moebel("bett", 1.4, 2.0, 0.5, "Bett", 0.7, 1.0, 0)], Bewohner())
    raus = Layout(raum, [Moebel("bett", 1.4, 2.0, 0.5, "Bett", 2.4, 1.0, 0)], Bewohner())
    assert not layout_pruefen(ok) and layout_pruefen(raus)
