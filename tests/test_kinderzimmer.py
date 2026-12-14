"""Lehren aus dem Kinderzimmer-Foto (Dez. 2026): Bett lag quer, Schreibtisch verkehrt herum, Fenster über dem
Heizkörper wurde zur Balkontür, Schreibtisch nur mit der Schmalseite an der Wand."""
import numpy as np

from fengshui.bewertung import bewerte
from fengshui.foto import Erkennung, _umrisse
from fengshui.foto3d import (_tiefen_cluster, balkontuer_ueber_heizkoerper, maske_aus_erkennung,
                             wand_rot)
from fengshui.modell import Bewohner, Layout, Moebel, Oeffnung, Raum
from fengshui.regeln import REGELN


def _regel(rid):
    return next(r for r in REGELN if r.id == rid)


def test_tiefe_langes_moebel_bleibt_ganz():
    # Bett vom Foto weg 2,4 m lang: gleichmäßig verteilte Tiefen – nichts darf wegfallen (früher fest ±1 m)
    z = np.linspace(1.5, 3.9, 400)
    assert _tiefen_cluster(z).all()


def test_tiefe_hintergrund_hinter_luecke_faellt_weg():
    vorne = np.linspace(2.0, 2.6, 300)
    wand = np.linspace(3.6, 3.7, 40)           # durch die Maske sichtbare Wand 1 m dahinter
    ok = _tiefen_cluster(np.concatenate([vorne, wand]))
    assert ok[:300].all() and not ok[300:].any()


def test_umrisse_findet_alle_teile():
    m = np.zeros((100, 100), bool)
    m[10:40, 10:40] = True
    m[60:90, 50:95] = True
    teile = _umrisse(m)
    assert len(teile) == 2


def test_maske_laesst_kleine_abgesprengte_teile_weg():
    gross = [[10, 10], [80, 10], [80, 80], [10, 80]]
    klein = [[90, 90], [95, 90], [95, 95], [90, 95]]
    e = Erkennung("bett", "bed", 0.8, (10, 10, 95, 95), polys=[gross, klein])
    m = maske_aus_erkennung(e, 100, 100)
    assert m[50, 50] and not m[92, 92]


def test_schreibtisch_schaut_zur_wand():
    # an der rechten Wand: Vorderseite (Blick) nach rechts = 90°; Schrank dagegen mit dem Rücken zur Wand
    assert wand_rot("schreibtisch", "rechts") == 90
    assert wand_rot("schrank", "rechts") == 270
    assert wand_rot("schreibtisch", "unten") == 180


def test_heizkoerper_unter_balkontuer_macht_fenster():
    raum = Raum("t", 4.0, 3.8, oeffnungen=[Oeffnung("balkontuer", "oben", 2.6, 0.8)])
    hinweise = ["Glastür an Wand „oben“ bis zum Boden – als Balkontür eingetragen."]
    neu = balkontuer_ueber_heizkoerper(raum, [(2.5, 3.5, 3.5, 3.8)], hinweise)
    o = raum.oeffnungen[0]
    assert o.typ == "fenster" and o.bruestung >= 0.9
    assert neu and not hinweise


def test_balkontuer_ohne_heizkoerper_bleibt():
    raum = Raum("t", 4.0, 3.8, oeffnungen=[Oeffnung("balkontuer", "oben", 2.6, 0.8)])
    assert not balkontuer_ueber_heizkoerper(raum, [(0.2, 3.5, 1.0, 3.8)], [])   # Heizkörper woanders
    assert raum.oeffnungen[0].typ == "balkontuer"


def _schreibtisch_layout(x, y, rot):
    raum = Raum("t", 4.0, 3.8, raumtyp="arbeitszimmer", oeffnungen=[Oeffnung("tuer", "links", 0.1, 0.9)])
    return Layout(raum, [Moebel("schreibtisch", 1.2, 0.6, 0.75, name="Tisch", x=x, y=y, rot=rot)], Bewohner())


def test_h16_schmalseite_an_der_wand_reicht_nicht():
    # 1,2 × 0,6, gedreht (Blick nach links): Schmalseite an der oberen Wand, Stuhl quer davor
    lay = _schreibtisch_layout(2.0, 3.8 - 0.6, 270)
    bef = _regel("H16").pruefe(lay)
    assert bef and "quer" in bef[0].text


def test_h16_tisch_mit_kante_an_der_wand_ok():
    lay = _schreibtisch_layout(2.0, 3.8 - 0.3, 0)      # Blick nach oben, Tischkante an der oberen Wand
    assert not _regel("H16").pruefe(lay)


def test_h16_tv_mit_ruecken_an_der_wand_ok():
    raum = Raum("t", 4.0, 3.8, raumtyp="wohnzimmer")
    tv = Moebel("tv", 1.2, 0.4, 0.6, name="TV", x=2.0, y=0.2, rot=0)   # Rücken unten an der Wand
    assert not _regel("H16").pruefe(Layout(raum, [tv], Bewohner()))


def test_schreibtisch_an_der_wand_kostet_nur_wenig():
    # Tisch richtig an der Wand: offener Raum im Rücken ist kein großer Abzug mehr (H16 und K01 widersprachen sich)
    lay = _schreibtisch_layout(2.0, 3.8 - 0.3, 0)
    e = bewerte(lay)
    assert e.strafen.get("K01", 0) <= 0.25 and e.strafen.get("K12", 0) <= 0.2


def _bildwinkel_mit_kurve(monkeypatch, kurve):
    import fengshui.foto3d as f3
    import fengshui.raumform as rf
    letzt = {}

    def kam_fov(kam, fov):
        letzt["f"] = fov
        return fov

    class V:
        wandpunkte = None

    monkeypatch.setattr(f3, "kamera_mit_bildwinkel", kam_fov)
    monkeypatch.setattr(f3, "vermesse", lambda *a, **k: V())
    monkeypatch.setattr(rf, "winkel_hauptwaende", lambda p: kurve(letzt["f"]))
    return rf.bildwinkel_aus_rechtem_winkel((480, 640), None, None, [])


def test_bildwinkel_klarer_gipfel_wird_genommen(monkeypatch):
    r = _bildwinkel_mit_kurve(monkeypatch, lambda f: 89.0 - abs(f - 78) * 1.0)
    assert r is not None and abs(r[0] - 78) <= 1


def test_bildwinkel_am_rand_der_gueltigkeit_wird_verworfen(monkeypatch):
    # unter 57° findet die Vermessung keine zwei Wände mehr – der Bestwert direkt daneben ist nicht verlässlich
    r = _bildwinkel_mit_kurve(monkeypatch, lambda f: None if f < 57 else 86.0 - (f - 57) * 1.0)
    assert r is None
