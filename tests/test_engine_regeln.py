"""
Ein Test pro Regel der neuen Engine (fengshui/engine/config/rules.json): je ein Layout, das die Regel
verletzt, und eines, das sie erfüllt. test_jede_regel_hat_einen_testfall stellt sicher, dass keine Regel
ohne Test bleibt.
"""
import pytest

from fengshui.engine import Layout, Opening, Profile
from tests.engine_helfer import CFG, FENSTER, TUER, M, bett, layout, raum, schrank, strafe

R = raum()
WZ = raum("wohnzimmer", 4.2, 5.0)
KU = raum("kueche", 3.5, 4.0)
ESS = raum("esszimmer", 3.6, 4.0, [TUER, Opening("window", "top", 1.2, 1.2, sill_height=0.9)])
BAD = raum("bad", 2.4, 2.8, [Opening("door", "bottom", 0.1, 0.8, is_main=True)])
BUE = raum("buero", 3.5, 4.0)
KLEIN = raum("schlafzimmer", 2.4, 2.8)          # 6,7 m²: Grenze Bodenbelegung 55 % = 3,7 m²

# Regel-ID → (verletzendes Layout, erfüllendes Layout)
FAELLE = {
    "H-INSIDE": (layout(R, schrank(0.2, 2.0, 90)), layout(R, schrank(0.3, 2.0, 90))),
    "H-OVERLAP": (layout(R, M("kommode", 1.0, 0.45, 0.8, 1.0, 3.8, 180, "K1"), M("kommode", 1.0, 0.45, 0.8, 1.5, 3.8, 180, "K2")),
                  layout(R, M("kommode", 1.0, 0.45, 0.8, 0.6, 3.8, 180, "K1"), M("kommode", 1.0, 0.45, 0.8, 2.9, 3.8, 180, "K2"))),
    "H-DOOR-SWING": (layout(R, M("kommode", 1.0, 0.45, 0.8, 0.65, 0.3, 0)), layout(R, M("kommode", 1.0, 0.45, 0.8, 2.8, 0.23, 0))),
    "H-ENTRANCE": (layout(R, M("stehleuchte", 0.3, 0.3, 1.6, 0.65, 1.06)), layout(R, M("stehleuchte", 0.3, 0.3, 1.6, 3.3, 0.2))),
    "H-WINDOW-FRONT": (layout(R, M("regal", 0.8, 0.38, 1.1, 1.8, 3.81, 180)), layout(R, M("kommode", 1.0, 0.45, 0.8, 1.8, 3.78, 180))),
    "H-WALKWAY": (layout(R, M("bett", 1.5, 2.1, 0.45, 2.45, 2.4, 270, "Bett"), M("regal", 0.8, 0.38, 1.1, 1.8, 3.81, 180)),
                  layout(R, M("bett", 1.5, 2.1, 0.45, 2.45, 1.6, 270, "Bett"), M("regal", 0.8, 0.38, 1.1, 0.6, 3.81, 180))),
    "H-FRONT-CLEARANCE": (layout(R, schrank(0.3, 2.0, 90), M("kommode", 1.0, 0.45, 0.8, 0.9, 2.0, 270)),
                          layout(R, schrank(0.3, 2.0, 90), M("kommode", 1.0, 0.45, 0.8, 3.27, 2.0, 270))),
    "H-AGAINST-WALL": (layout(R, schrank(0.8, 2.0, 90)), layout(R, schrank(0.3, 2.0, 90))),

    # Schreibtisch 1,2 × 0,6: zur Wand oben gedreht (Tür im Rücken) vs. Rücken zur Wand oben mit Blick zur Tür
    "S-COMMAND-VIEW": (layout(BUE, M("schreibtisch", 1.2, 0.6, 0.75, 2.8, 3.7, 0)),
                       layout(BUE, M("schreibtisch", 1.2, 0.6, 0.75, 2.8, 4.0 - 0.7 - 0.3, 180))),
    "S-SOLID-BACK": (layout(WZ, M("sofa", 2.1, 0.95, 0.82, 2.1, 2.5, 0)), layout(WZ, M("sofa", 2.1, 0.95, 0.82, 2.1, 5.0 - 0.475, 180))),
    "S-FEET-TO-DOOR": (layout(R, bett(0.85, 4.0 - 1.05, 180)), layout(R, bett(3.5 - 1.05, 2.4, 270))),
    "S-NO-WINDOW-BEHIND": (layout(R, bett(1.8, 4.0 - 1.05, 180)), layout(R, bett(3.5 - 1.05, 2.4, 270))),
    "S-DOOR-LINE": (layout(BUE, M("schreibtisch", 1.2, 0.6, 0.75, 0.65, 4.0 - 1.0, 180)),
                    layout(BUE, M("schreibtisch", 1.2, 0.6, 0.75, 2.8, 4.0 - 1.0, 180))),
    "S-DOOR-DISTANCE": (layout(WZ, M("sofa", 2.1, 0.95, 0.82, 1.6, 1.4, 0)), layout(WZ, M("sofa", 2.1, 0.95, 0.82, 2.9, 5.0 - 0.475, 180))),
    "S-CHI-PATH": (layout(R, bett(1.2, 2.0, 90)), layout(R, bett(3.5 - 1.05, 1.0, 270))),
    "S-BED-NOT-DOOR-WALL": (layout(R, bett(2.5, 1.05, 0)), layout(R, bett(2.5, 4.0 - 1.05, 180))),
    "S-BED-BOTH-SIDES": (layout(R, bett(3.5 - 0.75, 4.0 - 1.05, 180)), layout(R, bett(1.75, 4.0 - 1.05, 180))),
    "S-DESK-WINDOW-SIDE": (layout(BUE, M("schreibtisch", 1.2, 0.6, 0.75, 1.8, 4.0 - 1.0, 180)),
                           layout(BUE, M("schreibtisch", 1.2, 0.6, 0.75, 1.0, 2.0, 90))),
    "S-WINDOW-AIRY": (layout(R, M("kommode", 1.0, 0.45, 0.8, 1.8, 3.78, 180)), layout(R, M("kommode", 1.0, 0.45, 0.8, 0.6, 3.78, 180))),
    "S-BED-CENTERED": (layout(R, bett(3.5 - 1.05, 0.75 + 1.1, 270)), layout(R, bett(3.5 - 1.05, 2.0, 270))),
    "S-SEATING-CIRCLE": (layout(WZ, M("sofa", 2.1, 0.95, 0.82, 2.1, 4.52, 180), M("sessel", 0.8, 0.8, 0.85, 0.4, 3.0, 270)),
                         layout(WZ, M("sofa", 2.1, 0.95, 0.82, 2.1, 4.52, 180), M("sessel", 0.8, 0.8, 0.85, 0.4, 3.0, 90))),
    "S-TV-VISIBLE": (layout(WZ, M("sofa", 2.1, 0.95, 0.82, 2.1, 4.52, 180), M("tv", 1.4, 0.4, 1.15, 0.2, 4.0, 90)),
                     layout(WZ, M("sofa", 2.1, 0.95, 0.82, 2.1, 4.52, 180), M("tv", 1.4, 0.4, 1.15, 2.1, 1.5, 0))),
    "S-DINING-CENTER": (layout(ESS, M("esstisch", 1.1, 1.1, 0.75, 0.55, 2.0)), layout(ESS, M("esstisch", 1.1, 1.1, 0.75, 1.8, 2.2))),
    "S-FIRE-WATER": (layout(KU, M("herd", 0.6, 0.6, 0.9, 0.3, 2.0, 90), M("spuele", 0.8, 0.6, 0.9, 0.3, 2.7, 90)),
                     layout(KU, M("herd", 0.6, 0.6, 0.9, 0.3, 1.5, 90), M("spuele", 0.8, 0.6, 0.9, 0.3, 3.0, 90))),
    "S-STOVE-NOT-UNDER-WINDOW": (layout(KU, M("herd", 0.6, 0.6, 0.9, 1.8, 3.7, 180)), layout(KU, M("herd", 0.6, 0.6, 0.9, 0.3, 2.0, 90))),
    "S-WORK-TRIANGLE": (layout(KU, M("herd", 0.6, 0.6, 0.9, 3.2, 0.3, 0), M("spuele", 0.8, 0.6, 0.9, 0.3, 3.6, 90),
                                 M("kuehlschrank", 0.6, 0.65, 1.85, 3.2, 3.7, 270)),
                        layout(KU, M("herd", 0.6, 0.6, 0.9, 0.3, 1.5, 90), M("spuele", 0.8, 0.6, 0.9, 0.3, 2.9, 90),
                               M("kuehlschrank", 0.6, 0.65, 1.85, 1.0, 3.67, 180))),
    "S-KITCHEN-RUN": (layout(KU, M("herd", 0.6, 0.6, 0.9, 0.3, 1.0, 90), M("spuele", 0.8, 0.6, 0.9, 0.3, 3.0, 90)),
                      layout(KU, M("herd", 0.6, 0.6, 0.9, 0.3, 1.0, 90), M("arbeitsplatte", 0.6, 0.6, 0.9, 0.3, 1.6, 90),
                             M("spuele", 0.8, 0.6, 0.9, 0.3, 2.3, 90))),
    "S-WC-AWAY-FROM-TUB": (layout(BAD, M("wc", 0.4, 0.65, 0.8, 2.2, 1.0, 270), M("badewanne", 1.7, 0.75, 0.6, 2.02, 2.0, 270)),
                           layout(BAD, M("wc", 0.4, 0.65, 0.8, 0.2, 2.2, 90), M("badewanne", 1.7, 0.75, 0.6, 2.02, 1.8, 270))),
    "S-CORNER-LIGHT": (layout(R, *[M("stehleuchte", 0.3, 0.3, 1.6, x, y, 0, f"L{i}") for i, (x, y) in enumerate([(1.75, 0.2), (0.2, 2.0), (3.3, 2.0)])]),
                       layout(R, *[M("stehleuchte", 0.3, 0.3, 1.6, x, y, 0, f"L{i}") for i, (x, y) in enumerate([(3.3, 0.2), (0.2, 3.8), (3.3, 3.8)])])),
    "S-PLANT-WINDOW": (layout(R, M("pflanze", 0.45, 0.45, 1.2, 3.2, 0.3)), layout(R, M("pflanze", 0.45, 0.45, 1.2, 2.7, 3.75))),

    # ---- Platz / kleine Räume (Buch OR-04, WZ-21, SZ-47, SZ-22, SZ-25, WZ-03)
    # 140er-Bett (3,15 m²) + Schrank (0,6 m²) = 56 % von 6,7 m² → überfüllt; 120er-Bett + Schrank = 50 % → ok
    "H-OCCUPANCY": (layout(KLEIN, bett(1.65, 1.05, 0), schrank(0.5, 2.5, 180)),
                    layout(KLEIN, bett(1.75, 1.05, 0, w=1.3), schrank(0.5, 2.5, 180))),
    # Paar im 120er-Bett (Liegefläche 1,2 m) vs. 140er
    "H-BED-SLEEPERS": (layout(R, bett(1.75, 2.95, 180, w=1.3), couple=True), layout(R, bett(1.75, 2.95, 180), couple=True)),
    # 140er-Bett im 6,7-m²-Raum = 47 % der Fläche vs. 22 % im 14-m²-Raum
    "S-BED-PROPORTION": (layout(KLEIN, bett(1.65, 1.05, 0)), layout(R, bett(1.75, 2.95, 180))),
    # Fußende bei y = 1,9: Kommode 30 cm davor vs. 1,9 m frei bis zur Wand
    "S-SPACE-IN-FRONT": (layout(R, bett(1.75, 2.95, 180), M("kommode", 1.0, 0.45, 0.8, 1.75, 1.375, 0)),
                         layout(R, bett(1.75, 2.95, 180))),
    # Schrank 1,4 m neben der Tür (26 % der Diagonale) vs. hinterste Ecke
    "S-TALL-TO-BACK": (layout(R, schrank(2.0, 0.3, 0)), layout(R, schrank(3.2, 3.4, 270))),
    # 5 Personen: Sofa 2,1 m (3 Plätze) vs. Sofa + 2 Sessel
    "S-ENOUGH-SEATS": (Layout(WZ, [M("sofa", 2.1, 0.95, 0.82, 2.1, 4.52, 180)], Profile(occupants=5)),
                       Layout(WZ, [M("sofa", 2.1, 0.95, 0.82, 2.1, 4.52, 180), M("sessel", 0.8, 0.8, 0.85, 0.4, 3.0, 90, "S1"),
                                   M("sessel", 0.8, 0.8, 0.85, 3.8, 3.0, 270, "S2")], Profile(occupants=5))),
}


def test_jede_regel_hat_einen_testfall():
    fehlend = [r.id for r in CFG.rules if r.id not in FAELLE]
    assert not fehlend, f"Regeln ohne Test: {fehlend}"


@pytest.mark.parametrize("rid", sorted(FAELLE))
def test_regel_erkennt_verstoss(rid):
    s = strafe(rid, FAELLE[rid][0])
    assert s is not None and s > 0, f"{rid} sollte verletzt sein (Strafe {s})"


@pytest.mark.parametrize("rid", sorted(FAELLE))
def test_regel_ist_erfuellt(rid):
    s = strafe(rid, FAELLE[rid][1])
    assert s == 0, f"{rid} sollte erfüllt sein (Strafe {s})"


# ---------------------------------------------------------------- Fenster: die Fälle aus der Aufgabe einzeln
def test_schrank_nie_vor_dem_fenster_auch_wenn_niedrig():
    # 0,80 m hoch, Brüstung 0,90 m: nur das Typ-Verbot („nie ein Schrank vor dem Fenster“) greift
    assert strafe("H-WINDOW-FRONT", layout(R, schrank(1.8, 3.7, 180, h=0.8))) == 1.0


def test_regal_hoeher_als_bruestung_ist_verboten():
    assert strafe("H-WINDOW-FRONT", layout(R, M("regal", 0.8, 0.38, 1.1, 1.8, 3.81, 180))) == 1.0


def test_unbekannte_bruestung_nutzt_standardhoehe():
    r = raum(ops=[TUER, Opening("window", "top", 1.2, 1.2)])          # sill_height=None
    assert strafe("H-WINDOW-FRONT", layout(r, M("regal", 0.8, 0.38, 1.1, 1.8, 3.81, 180))) == 1.0
    assert strafe("H-WINDOW-FRONT", layout(r, M("kommode", 1.0, 0.45, 0.8, 1.8, 3.78, 180))) == 0


def test_niedrige_moebel_und_pflanzen_duerfen_unters_fenster():
    lay = layout(R, M("kommode", 1.0, 0.45, 0.8, 1.6, 3.78, 180), M("pflanze", 0.45, 0.45, 1.2, 2.2, 3.75))
    assert strafe("H-WINDOW-FRONT", lay) == 0


def test_balkontuer_bleibt_ganz_frei():
    r = raum(ops=[TUER, Opening("balcony_door", "top", 1.2, 1.0)])
    assert strafe("H-WINDOW-FRONT", layout(r, M("kommode", 1.0, 0.45, 0.8, 1.7, 3.78, 180))) == 1.0


def test_schrank_neben_dem_fenster_ist_ok():
    assert strafe("H-WINDOW-FRONT", layout(R, schrank(0.6, 3.7, 180))) == 0


def test_paar_braucht_beide_bettseiten_erreichbar():
    an_wand = bett(3.5 - 0.75, 4.0 - 1.05, 180)
    assert strafe("H-WALKWAY", layout(R, an_wand)) == 0
    assert strafe("H-WALKWAY", layout(R, an_wand, couple=True)) == 1.0


def test_gang_von_genau_60_cm_reicht():
    lay = layout(R, M("bett", 1.0, 2.1, 0.45, 1.7, 1.55, 180, "Bett"), schrank(0.3, 1.6, 90))
    # Lücke zwischen Schrank (x ≤ 0,6) und Bett (x ≥ 1,2) = 0,60 m
    assert lay.furniture[0].rect[0] - lay.furniture[1].rect[2] == pytest.approx(0.6)
    assert strafe("H-WALKWAY", lay) == 0


def test_stuhl_am_schreibtisch_blockiert_den_zugang_nicht():
    d = M("schreibtisch", 1.2, 0.6, 0.75, 2.8, 4.0 - 1.0, 180, "Schreibtisch")
    stuhl = M("stuhl", 0.6, 0.6, 1.0, 2.8, 4.0 - 0.55, 180, "Stuhl", parent="Schreibtisch")
    assert strafe("H-WALKWAY", layout(BUE, d, stuhl)) == 0


def test_nicht_aktiv_ohne_tuer():
    r = raum(ops=[FENSTER])
    assert strafe("S-COMMAND-VIEW", layout(r, bett(2.45, 2.4, 270))) is None
    assert strafe("H-WALKWAY", layout(r, bett(2.45, 2.4, 270))) is None


def test_regel_gilt_nur_fuer_passende_raumtypen():
    assert strafe("S-FIRE-WATER", layout(R, M("herd", 0.6, 0.6, 0.9, 0.3, 2.0, 90))) is None
