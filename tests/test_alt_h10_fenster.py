"""Korrektur der ALTEN Regelbasis (fengshui/regeln.py, H10): kein Schrank vor dem Fenster – zuverlässig.
Vorher galt nur „ab 1,5 m Höhe“; ein 1,1-m-Regal oder ein 1,4-m-Schrank vor einer 0,9-m-Brüstung rutschte durch."""
from fengshui.modell import Layout, Moebel, Oeffnung, Raum
from fengshui.regeln import regel_nach_id


def _strafe(moebel, bruestung=0.9, typ="fenster"):
    r = Raum("t", 4.0, 3.5, "schlafzimmer", oeffnungen=[Oeffnung("tuer", "unten", 0.2, 0.9),
                                                         Oeffnung(typ, "oben", 1.5, 1.2, bruestung=bruestung)])
    return len(regel_nach_id("H10").pruefe(Layout(r, [moebel])))


def test_regal_hoeher_als_bruestung():
    assert _strafe(Moebel("regal", 0.8, 0.38, 1.1, "Regal", x=2.1, y=3.5 - 0.19, rot=180)) == 1


def test_niedriger_schrank_trotzdem_verboten():
    assert _strafe(Moebel("schrank", 1.0, 0.6, 0.8, "Schrank", x=2.1, y=3.5 - 0.3, rot=180)) == 1   # unter Brüstung!


def test_kommode_unter_der_fensterbank_erlaubt():
    assert _strafe(Moebel("kommode", 1.0, 0.45, 0.8, "Kommode", x=2.1, y=3.5 - 0.23, rot=180)) == 0


def test_pflanze_am_fenster_erlaubt():
    assert _strafe(Moebel("pflanze", 0.45, 0.45, 1.2, "Pflanze", x=2.1, y=3.5 - 0.23, rot=180)) == 0


def test_unbekannte_bruestung_grenze_ein_meter():
    assert _strafe(Moebel("regal", 0.8, 0.38, 1.1, "Regal", x=2.1, y=3.5 - 0.19, rot=180), bruestung=0.0) == 1
    assert _strafe(Moebel("kommode", 1.0, 0.45, 0.8, "Kommode", x=2.1, y=3.5 - 0.23, rot=180), bruestung=0.0) == 0
