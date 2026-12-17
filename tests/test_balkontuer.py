"""Vor der Balkontür bleibt ein Durchgang frei (Dez. 2026, Aminas Studio): Ein Hocker stand mitten vor der Balkontür, ein
Bett deckte das untere Ende ab – erlaubt, weil als Ziel „Balkontür“ ein Punkt vor der Türmitte galt, den man auch seitlich
erreicht. Jetzt muss man sich mit 60 cm Körperbreite direkt vor einen Flügel stellen können, der aufgeht (A01)."""

import pytest

from fengshui.alltag import pruefe
from fengshui.bewertung import bewerte
from fengshui.modell import Bewohner, Layout, Moebel, Oeffnung, Raum
from fengshui.regeln import BALKON_STRAFE, balkon_zonen

M = Moebel


def _zimmer(balkon_breite, moebel):
    raum = Raum("Test", 3.6, 4.0, "schlafzimmer", 2.5, [Oeffnung("tuer", "unten", 0.2, 0.9),
                                                         Oeffnung("balkontuer", "rechts", 1.5, balkon_breite, bruestung=0.0, hoehe=2.1)])
    return Layout(raum, moebel, Bewohner())


def _balkon_befund(lay):
    e = bewerte(lay)
    return [b.text for b in e.befunde["A01"] if "Balkontür" in b.text], e


def test_hocker_mitten_vor_schmaler_balkontuer():
    davor = _zimmer(0.9, [M("hocker", 0.45, 0.45, 0.45, "Hocker", 3.3, 1.95, 0)])
    texte, e = _balkon_befund(davor)
    assert texte and "Hocker" in texte[0] and e.strafen["A01"] == pytest.approx(BALKON_STRAFE)
    weg = pruefe(davor)
    assert next(w for w in weg.wege if w.name == "Balkontür").ist < 0.6, "der Bewohner-Check misst es in cm"
    daneben = _zimmer(0.9, [M("hocker", 0.45, 0.45, 0.45, "Hocker", 3.3, 0.6, 0)])
    assert _balkon_befund(daneben)[0] == []
    assert next(w for w in pruefe(daneben).wege if w.name == "Balkontür").ok


@pytest.mark.parametrize("typ", ["pflanze", "stehleuchte", "sessel"])
def test_auch_kleine_dinge_zaehlen(typ):
    assert _balkon_befund(_zimmer(0.9, [M(typ, 0.45, 0.45, 1.0, "Ding", 3.3, 1.95, 0)]))[0]


def test_teppich_vor_der_balkontuer_stoert_nicht():
    assert _balkon_befund(_zimmer(0.9, [M("teppich", 1.2, 1.8, 0.01, "Teppich", 2.9, 1.95, 0)]))[0] == []


def test_breite_glasfront_ein_freier_fluegel_genuegt():
    """2 m Glasfront = festes Feld + ein Flügel an einem Ende (wie H03): Ist ein Ende frei und erreichbar, passt es."""
    ein_ende = _zimmer(2.0, [M("kommode", 0.9, 0.45, 0.8, "Kommode", 3.375, 3.05, 270)])     # oberes Ende zugestellt
    assert len(balkon_zonen(ein_ende.raum.oeffnungen[1], ein_ende.raum)) == 2
    assert _balkon_befund(ein_ende)[0] == []
    beide = _zimmer(2.0, [M("kommode", 0.9, 0.45, 0.8, "Kommode", 3.375, 3.05, 270),
                          M("hocker", 0.45, 0.45, 0.45, "Hocker", 3.3, 1.8, 0)])                   # und unten der Hocker
    assert _balkon_befund(beide)[0]


def test_balkontuer_als_einzige_tuer_ist_kein_balkon():
    raum = Raum("Test", 3.6, 4.0, "schlafzimmer", 2.5, [Oeffnung("balkontuer", "rechts", 1.5, 0.9, bruestung=0.0, hoehe=2.1)])
    lay = Layout(raum, [M("hocker", 0.45, 0.45, 0.45, "Hocker", 3.3, 1.95, 0)], Bewohner())
    assert not [b for b in bewerte(lay).befunde["A01"] if "Balkontür" in b.text]


@pytest.fixture
def amina():
    """Aminas Studio, aus ihrem Grundriss-Vorschlag nachgebaut (±5 cm): Hocker mitten vor der 1,87-m-Balkontür, Bett am
    unteren Ende, Pflanze und Hocker lassen zum oberen Flügel nur 49 cm."""
    px = 530 / 3.35

    def X(p):
        return (p - 725) / px

    def Y(p):
        return (770 - p) / px
    raum = Raum("Studio", 3.35, 4.08, "studio", 2.5, [Oeffnung("tuer", "links", Y(760), Y(622) - Y(760)),
                                                         Oeffnung("balkontuer", "rechts", Y(422), Y(128) - Y(422), bruestung=0.0, hoehe=2.1)])

    def m(typ, b, t, h, n, x1, y1, x2, y2, rot):
        return Moebel(typ, b, t, h, n, (X(x1) + X(x2)) / 2, (Y(y1) + Y(y2)) / 2, rot)
    return Layout(raum, [m("schrank", 1.89, 0.71, 2.0, "Schrank", 728, 128, 838, 426, 90),
                         m("schreibtisch", 1.2, 0.6, 0.74, "Schreibtisch", 728, 428, 821, 617, 270),
                         m("pflanze", 0.69, 0.45, 1.2, "Pflanze", 1003, 130, 1110, 198, 180),
                         m("hocker", 0.59, 0.38, 0.45, "Hocker", 1148, 268, 1205, 360, 270),
                         m("bett", 1.4, 2.0, 0.5, "Bett", 940, 387, 1250, 607, 270),
                         m("sofa", 1.28, 1.04, 0.8, "Sofa 2", 955, 609, 1157, 769, 0),
                         m("couchtisch", 1.0, 0.6, 0.4, "Couchtisch", 1160, 610, 1250, 768, 90)], Bewohner())


def test_aminas_studio_hocker_vor_der_balkontuer(amina):
    texte, _ = _balkon_befund(amina)
    assert texte and "Hocker" in texte[0]
    assert next(w for w in pruefe(amina).wege if w.name == "Balkontür").ist < 0.6


def test_umstellen_macht_die_balkontuer_frei(amina):
    """Zimmer verbessern (komplett neu ordnen): danach kann man vor die Balkontür treten."""
    from fengshui.foto_korrektur import UMSTELLEN
    from fengshui.optimierer import korrigiere
    neu, e, _, _ = korrigiere(amina, None, **UMSTELLEN["gross"], ausgabe=False)         # wie in der App
    assert _balkon_befund(neu)[0] == []
    assert next(w for w in pruefe(neu).wege if w.name == "Balkontür").ok
