"""Score in schmalen Zimmern (Aufgabe 4, Dez. 2026): Im Schlauchzimmer 2,5 × 6 m fiel der Score von 71 auf 37, weil der freie
Weg Vorrang hat. Gesucht: eine Anordnung mit freiem Weg UND besserem Score.

Ergebnis: Es gibt keine. Ein 2 m langes Bett quer lässt in 2,5 m Breite nur 50 cm (Weg ≥ 60 cm) – nur längs bleibt der Weg
frei, und längs zeigen die Füße zur Tür oder das Fenster liegt im Rücken. Eine fast erschöpfende Suche (500 Bettstellen ×
Nachttischseite, die übrigen Stücke je Stelle über alle Wandplätze) fand höchstens 36,9, der Optimierer mit 8-facher Rechenzeit
37,1 – der normale Lauf 37,0. In den anderen kleinen Zimmern aus alltag_pruefen.py war der Optimierer gleich gut oder besser.
Darum bleibt der Vorrang, aber der Vorschlag sagt jetzt, was der Weg gekostet hat („Score 37 statt 71: …“)."""
import pytest

from fengshui.alltag import Merker, buch_vergleich, kompromisse, pruefe, SCORE_SPRUNG
from fengshui.bewertung import bewerte
from fengshui.optimierer import kandidaten_plaetze, kinder_platzieren


@pytest.fixture(scope="module")
def schlauch():
    import alltag_pruefen
    name, lay = alltag_pruefen.zimmer()[2]
    assert name.startswith("03 Schlauch") and (lay.raum.breite, lay.raum.tiefe) == (2.5, 6.0)
    return lay


def test_bett_quer_teilt_das_schlauchzimmer_immer(schlauch):
    """Die Ursache: An jeder Wandstelle, an der das Bett quer steht, fehlt der 60-cm-Weg (oder der Boden zerfällt)."""
    lay = schlauch.kopie()
    lay.moebel = [m for m in lay.moebel if m.name in ("Bett", "Nachttisch")]
    bett = lay.nach_name("Bett")
    quer = [p for p in kandidaten_plaetze(bett, lay) if p[2] in (90, 270)]
    assert len(quer) > 20
    for x, y, rot, _ in quer:
        bett.x, bett.y, bett.rot = x, y, rot
        kinder_platzieren(lay)
        e = bewerte(lay)
        assert not e.machbar or e.alltag > 0, f"Bett quer bei y={y:.2f} ohne Alltagsmangel"


def test_schlauchzimmer_weg_geht_vor_und_der_preis_steht_dabei(schlauch):
    from fengshui.foto_korrektur import UMSTELLEN
    from fengshui.optimierer import korrigiere
    m = Merker()
    neu, e, _, _ = korrigiere(schlauch, None, **UMSTELLEN["gross"], ausgabe=False, merker=m)
    assert e.machbar and e.alltag == 0 and e.score >= 36.5, "Vorrang bleibt – und die beste Längs-Anordnung wird gefunden"
    assert m.buch[1] >= 65, "die Suche hat die Quer-Anordnung gesehen"
    zeile = [k for k in kompromisse(neu, e, m) if k.startswith("ℹ Score")]
    assert len(zeile) == 1 and "statt 7" in zeile[0] and "Durchgang zu „Fenster" in zeile[0]


def test_buch_vergleich_nur_mit_echtem_grund(schlauch):
    lay = schlauch.kopie()
    e, a = bewerte(lay), pruefe(lay)
    assert buch_vergleich(e, None, a) == ""
    m = Merker()
    assert buch_vergleich(e, m, a) == "", "nichts gesehen – nichts zu sagen"
    m.buch = (0.0, e.score + SCORE_SPRUNG - 1, lay)
    assert buch_vergleich(e, m, a) == "", "kleiner Abstand: kein Hinweis"
    m.buch = (0.0, e.score + 30, lay.kopie())
    assert buch_vergleich(e, m, a) == "", "Alternative im Alltag nicht schlechter: kein erfundener Grund"
