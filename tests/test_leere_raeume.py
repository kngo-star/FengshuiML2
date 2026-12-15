"""Leere Räume: immer komplett eingerichtet, Türen und Fenster frei – nachgerechnet ohne den Regelcode
(fengshui/raumpruefung.py). Der volle Durchlauf über 100 Räume: python leere_raeume_pruefen.py"""
import pytest

from fengshui.engine import Planner
from fengshui.engine.adapter import from_legacy_layout
from fengshui.modell import Bewohner, Layout, Moebel, Oeffnung, Raum
from leere_raeume_pruefen import GROESSEN, LAGEN, TYPEN, mit_app, mit_engine, oeffnungen
from fengshui.raumpruefung import pruefen


def _raum(typ, gr, lage):
    b, t = GROESSEN[gr]
    return Raum(typ, b, t, typ, 2.5, oeffnungen(lage, b, t))


@pytest.mark.parametrize("typ", TYPEN)
def test_engine_kleine_und_mittlere_raeume(typ):
    for gr in ("mittel",) if typ == "studio" else ("klein", "mittel"):
        for lage in (LAGEN[2], LAGEN[4]):                       # die zwei schwierigsten Lagen
            lay, _, _ = mit_engine(_raum(typ, gr, lage))
            assert pruefen(lay) == [], (typ, gr, lage)


@pytest.mark.parametrize("typ", ["schlafzimmer", "wohnzimmer", "buero"])
def test_app_planer_kleine_raeume(typ):
    lay, _, _ = mit_app(_raum(typ, "klein", LAGEN[1]))
    assert pruefen(lay) == []


@pytest.mark.parametrize("typ, lage, mindestens", [("esszimmer", LAGEN[2], 6), ("wohnzimmer", LAGEN[4], 5)])
def test_erst_kleiner_dann_weglassen(typ, lage, mindestens):
    """2,6 × 3,2 m: Früher ragten zwei Stühle aus dem Raum bzw. blieben nur Sofa und Couchtisch übrig, weil die App
    Möbel wegließ, statt einen kleineren Tisch zu nehmen."""
    lay, _, _ = mit_app(_raum(typ, "klein", lage))
    assert pruefen(lay) == []
    assert len([m for m in lay.moebel if not m.ist_wandobjekt and not m.ist_deckenobjekt]) >= mindestens


def test_kleines_esszimmer_hat_einen_tisch():
    """Früher: kein Tisch, aber „Score 100“."""
    raum = from_legacy_layout(Layout(_raum("esszimmer", "klein", LAGEN[4]), [], Bewohner())).room
    p = Planner().plan(raum, explain=False)
    tisch = next(f for f in p.layout.furniture if f.type == "esstisch")
    stuehle = [f for f in p.layout.furniture if f.type == "stuhl"]
    assert len(stuehle) in (2, 4) and (len(stuehle) == 2) == (tisch.width < 0.8)


def test_fehlendes_basis_moebel_senkt_den_score():
    from fengshui.engine.planner import NotPlaced
    p = Planner().plan(from_legacy_layout(Layout(_raum("esszimmer", "mittel", LAGEN[0]), [], Bewohner())).room, explain=False)
    voll = p.score
    p.not_placed.append(NotPlaced("esstisch", "Esstisch", 1, "Test"))
    assert p.score < voll


# ------------------------------------------------------------------------------------------ vorhandene Möbel
def _schlaf(status, b=2.6, t=3.0):
    raum = Raum("R", b, t, "schlafzimmer", 2.5, [Oeffnung("tuer", "unten", 0.1, 0.9),
                                                 Oeffnung("fenster", "oben", 0.6, 1.3, bruestung=0.9, hoehe=1.3)])
    return from_legacy_layout(Layout(raum, [Moebel("bett", 1.92, 2.12, 0.5, "Altes Bett", b - 0.96, t - 1.06, 180)],
                                     Bewohner(paar=True)), status=status)


def test_ersetzbares_zu_grosses_bett_wird_kleiner_statt_zu_verschwinden():
    from fengshui.engine import Profile
    eng = _schlaf("replaceable")
    p = Planner().plan(eng.room, list(eng.furniture), Profile(sleepers=2), explain=False)
    bett = next(f for f in p.layout.furniture if f.type == "bett")
    assert p.feasible and 1.4 <= bett.width < 1.92
    assert any("zu groß" in n for n in p.notes)


@pytest.mark.parametrize("status", ["fixed", "movable"])
def test_vorhandenes_bett_verschwindet_nie(status):
    from fengshui.engine import Profile
    eng = _schlaf(status, 3.0, 3.4)
    p = Planner().plan(eng.room, list(eng.furniture), Profile(sleepers=2), explain=False)
    betten = [f for f in p.layout.furniture if f.type == "bett"]
    assert len(betten) == 1 and betten[0].name == "Altes Bett" and betten[0].width == pytest.approx(1.92)


def test_unbekannte_moebel_stehen_nicht_doppelt():
    """Klavier im Schlafzimmer: kein Platz im Raumprogramm → bleibt stehen, genau einmal."""
    eng = _schlaf("movable", 4.5, 4.0)
    eng.furniture += from_legacy_layout(Layout(Raum("R", 4.5, 4.0, "schlafzimmer", 2.5, []),
                                               [Moebel("klavier", 1.5, 0.35, 0.9, "Klavier", 0.2, 2.6, 90)], Bewohner()),
                                        status="movable").furniture
    p = Planner().plan(eng.room, list(eng.furniture), explain=False)
    assert [f.name for f in p.layout.furniture].count("Klavier") == 1


def test_schreibtisch_darf_zur_wand_schauen():
    """Die Platzsuche der App bot dem Schreibtisch früher nur Plätze an, die Regel H16 verbietet."""
    from fengshui.bewertung import bewerte
    from fengshui.optimierer import an_wand_setzen
    raum = Raum("R", 3.5, 3.0, "buero", 2.5, [Oeffnung("tuer", "unten", 0.1, 0.9)])
    tisch = Moebel("schreibtisch", 1.2, 0.6, 0.75, "Schreibtisch", 1.7, 1.5, 0)
    lay = Layout(raum, [tisch], Bewohner())
    an_wand_setzen(tisch, lay, "oben", 1.8)
    erg = bewerte(lay)
    h16 = [b for rg in erg.regeln if rg.id == "H16" for b in erg.befunde[rg.id]]
    assert not h16
