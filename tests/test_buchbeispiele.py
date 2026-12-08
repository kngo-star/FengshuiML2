"""
Prüft die Regelbasis an den GUT/SCHLECHT-Grundrissen aus dem Buch (fengshui/buchbeispiele.py).
"""
from fengshui.bewertung import bewerte
from fengshui.buchbeispiele import BEISPIELE, PAARE


def test_gut_schlaegt_schlecht_deutlich():
    for gut, schlecht in PAARE:
        g, s = bewerte(BEISPIELE[gut]().layout), bewerte(BEISPIELE[schlecht]().layout)
        assert g.score > s.score + 20, (gut, g.score, s.score)
        assert g.machbar, gut


def test_nummerierte_fehler_werden_erkannt():
    for gut, schlecht in PAARE:
        b = BEISPIELE[schlecht]()
        e = bewerte(b.layout)
        for f in b.befunde:
            if f.regeln:
                assert any(e.strafen.get(r, 0) > 0.05 for r in f.regeln), (b.id, f.nr, f.text)
            else:
                assert f.hinweis, (b.id, f.nr, "Lücke ohne Hinweis")


def test_gute_loesungen_werden_nicht_bestraft():
    for gut, _ in PAARE:
        b = BEISPIELE[gut]()
        e = bewerte(b.layout)
        for f in b.befunde:
            for r in f.regeln:
                assert e.strafen.get(r, 0) <= 0.05, (b.id, f.nr, r, e.strafen.get(r))
