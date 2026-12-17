"""Sargposition (Füße zur Tür, Buch SZ-28): starkes Gewicht und Paravent als Notlösung."""
from fengshui.bewertung import bewerte
from fengshui.einrichten import lade_produkte, sargposition_abhilfe
from fengshui.modell import Layout, Moebel, Oeffnung, Raum
from fengshui.regeln import regel_nach_id


def _zimmer(bett_x: float = 1.5) -> Layout:
    raum = Raum("Test", 3.0, 3.6, raumtyp="schlafzimmer",
                oeffnungen=[Oeffnung("tuer", "unten", 1.05, 0.9, haupttuer=True),
                            Oeffnung("fenster", "links", 1.2, 1.0, bruestung=0.9, hoehe=1.3)])
    bett = Moebel("bett", breite=1.4, tiefe=2.0, hoehe=0.5, name="Bett")
    bett.rot, bett.x, bett.y = 180, bett_x, 3.6 - 1.0          # Kopf an der oberen Wand, Füße zur Tür
    return Layout(raum, [bett])


def test_sargposition_wiegt_am_staerksten():
    k04 = regel_nach_id("K04")
    weich = [r for r in __import__("fengshui.regeln", fromlist=["REGELN"]).REGELN if r.kategorie not in ("hart", "alltag")]
    assert k04.gewicht == max(r.gewicht for r in weich) and k04.gewicht >= 6
    erg = bewerte(_zimmer())
    assert erg.strafen["K04"] == 1.0 and erg.score < 50          # eine Sargposition kostet mehr als die Hälfte


def test_paravent_als_abhilfe():
    lay = _zimmer()
    erg = bewerte(lay)
    neu = sargposition_abhilfe(lay, erg, lade_produkte()["paravent"])
    assert neu is not None
    lay2, erg2 = neu
    p = lay2.nach_name("Paravent")
    assert p is not None and p.rot == 0                          # Vorderseite zum Bett, quer zum Bett
    assert erg2.machbar and erg2.strafen["K04"] < erg.strafen["K04"] and erg2.score > erg.score
    assert 1.6 > p.y > 0.9                                       # zwischen Fußende und Türaufschlag


def test_kein_paravent_ohne_sargposition():
    lay = _zimmer()
    lay.moebel[0].rot, lay.moebel[0].x, lay.moebel[0].y = 90, 1.0, 2.0        # Bett quer, Füße zur Seite
    lay.moebel[0].x = 1.0
    erg = bewerte(lay)
    assert erg.strafen.get("K04", 0) == 0
    assert sargposition_abhilfe(lay, erg, lade_produkte()["paravent"]) is None
