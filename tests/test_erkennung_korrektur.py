"""Balkontür hinter dem Bett, Zusammenführen mehrerer Erkennungsläufe, Korrektur von Hand."""
import numpy as np

from fengshui.foto import (Erkennung, _dedupe, box_schluessel, fusionieren, korrektur_typ, korrekturen_anwenden,
                           moebel_liste)
from fengshui.foto3d import fenster_abschnitte


def test_glas_bis_hinters_bett_wird_balkontuer():
    """Fenster (Brüstung 0,9 m) und daneben Glastür, deren unterer Teil vom Bett verdeckt ist (Glas sichtbar ab 0,45 m)."""
    rng = np.random.default_rng(0)
    ent_f = rng.uniform(0.5, 2.0, 2000)
    h_f = rng.uniform(0.9, 2.1, 2000)
    ent_t = rng.uniform(2.0, 2.8, 1200)
    h_t = rng.uniform(0.45, 2.1, 1200)
    teile = fenster_abschnitte(np.r_[ent_f, ent_t], np.r_[h_f, h_t], 0.5, 2.8)
    typen = [t for t, *_ in teile]
    assert typen == ["fenster", "balkontuer"], teile
    tuer = teile[1]
    assert abs(tuer[1] - 2.0) < 0.15 and tuer[3] == 0.0 and tuer[2] - tuer[1] >= 0.7


def test_normales_fenster_bleibt_fenster():
    rng = np.random.default_rng(1)
    ent = rng.uniform(1.0, 2.4, 2000)
    h = rng.uniform(0.85, 2.0, 2000)
    assert [t for t, *_ in fenster_abschnitte(ent, h, 1.0, 2.4)] == ["fenster"]


def test_fusion_stimmt_ueber_typen_ab():
    """E-Piano: in zwei Läufen „klavier“, in einem „schreibtisch“ – gleiche Stelle -> ein Klavier."""
    box = (1060, 360, 1225, 735)
    laeufe = [[Erkennung("klavier", "piano", 0.43, box)], [Erkennung("klavier", "electronic keyboard", 0.4, box)],
              [Erkennung("schreibtisch", "desk", 0.38, (1062, 362, 1224, 730))], []]
    out = fusionieren(laeufe)
    assert len(out) == 1 and out[0].typ == "klavier"
    assert 0.2 < out[0].conf < 0.43            # nicht in jedem Lauf gefunden -> weniger sicher


def test_sammelbox_ueber_zwei_moebeln_faellt_weg():
    tisch = Erkennung("schreibtisch", "desk", 0.46, (890, 410, 1075, 580))
    piano = Erkennung("klavier", "piano", 0.40, (1060, 360, 1225, 735))
    gruppe = Erkennung("schreibtisch", "desk", 0.37, (885, 360, 1230, 740))
    assert {e.label for e in _dedupe([tisch, piano, gruppe], 0.6)} == {"desk", "piano"}
    assert len(_dedupe([tisch, piano, gruppe], 0.6)) == 2


def test_korrektur_von_hand():
    erk = [Erkennung("schreibtisch", "desk", 0.3, (1061, 362, 1225, 734)),
           Erkennung("bett", "bed", 0.9, (190, 400, 780, 700)),
           Erkennung("stuhl", "stool", 0.7, (785, 390, 910, 520))]
    nummern = moebel_liste(erk)
    assert [e.typ for e in nummern] == ["bett", "stuhl", "schreibtisch"]      # von links nach rechts
    korr = {box_schluessel(erk[0]): korrektur_typ("E-Piano"), box_schluessel(erk[2]): korrektur_typ("weg")}
    neu = korrekturen_anwenden(erk, korr)
    assert [e.typ for e in neu] == ["klavier", "bett"] and neu[0].conf >= 0.95
    assert korrektur_typ("Kleiderschrank") == "schrank" and korrektur_typ("Raumschiff") is None
