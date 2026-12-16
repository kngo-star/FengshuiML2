"""Angeschnittene Sofas: richtige Wand und nie kürzer als ein echtes Sofa (gefunden an 99 SUN-RGB-D-Zimmern)."""
from fengshui.ausmessen import passende_wand
from fengshui.foto3d import _ergaenzungen_kuerzen
from fengshui.modell import Layout, Moebel, Raum
from fengshui.moebelmasse import masse

RAUM = Raum("wohnzimmer", 3.4, 3.0, "Test")


def test_sofa_laeuft_an_der_seitenwand_entlang():
    """0,8 × 1,6 m sichtbar, Mitte näher an der hinteren Wand: 1,6 m ist die Länge, nicht die Tiefe."""
    assert passende_wand("sofa", "oben", (0.1, 1.3), (0.9, 2.9), RAUM) == "links"
    assert passende_wand("sofa", "oben", (2.5, 1.3), (3.3, 2.9), RAUM) == "rechts"


def test_wand_bleibt_wenn_die_tiefe_moeglich_ist_oder_keine_andere_nah():
    assert passende_wand("sofa", "oben", (0.1, 2.0), (2.0, 2.9), RAUM) == "oben"
    assert passende_wand("sofa", "oben", (1.2, 1.3), (2.0, 2.9), RAUM) == "oben"          # frei im Raum
    assert passende_wand("nachttisch", "oben", (0.1, 1.3), (0.9, 2.9), RAUM) == "oben"    # hat keine lange Seite


def test_gekuerztes_sofa_bleibt_ein_sofa():
    sofa = Moebel("sofa", 2.0, 0.9, 0.85, name="Sofa")
    sofa.x, sofa.y, sofa.rot, sofa.sichtbar_bereich = 1.5, 0.45, 0, (0, 1.2, 1.8)
    tisch = Moebel("kommode", 0.9, 0.5, 0.8, name="Kommode")
    tisch.x, tisch.y = 0.65, 0.25                                                          # bis x = 1,10
    _ergaenzungen_kuerzen(Layout(RAUM, [sofa, tisch]))
    assert sofa.breite >= masse("sofa").breite.klein - 0.01
    assert sofa.rechteck[0] >= 1.1 and sofa.rechteck[2] <= RAUM.breite + 0.01
