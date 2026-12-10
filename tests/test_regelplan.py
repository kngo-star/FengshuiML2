"""
Tests für fengshui/regelplan.py – wie die Einrichtungsregeln in das Einrichten (einrichten.py) kommen.

Ausführen: in PyCharm `tests_ausfuehren.py` → Run   (oder im Terminal: python -m pytest tests)
"""
from fengshui import einrichtungsregeln as E
from fengshui.einrichten import _plan, _regeln_anwenden, einrichten
from fengshui.katalog import lade_produkte
from fengshui.modell import Bewohner, Layout, Moebel, Oeffnung, Raum
from fengshui.regelplan import OBJEKT_PRODUKT, VOM_GRUNDPLAN, fakten, ort_kosten, uebernehmen

PRODUKTE = lade_produkte()
SCHNELL = dict(iterationen=1200, neustarts=3, ausgabe=False)


def raum(breite=4.0, tiefe=4.2, raumtyp="schlafzimmer", hoehe=2.5, fenster=True, fenster_von=1.3):
    o = [Oeffnung("tuer", wand="unten", von=0.2, breite=0.9)]
    if fenster:
        o.append(Oeffnung("fenster", wand="oben", von=fenster_von, breite=1.4, bruestung=0.9))
    return Raum("Test", breite, tiefe, raumtyp=raumtyp, hoehe=hoehe, oeffnungen=o)


def anwenden(r, bewohner=None, angaben=None):
    bewohner = bewohner or Bewohner()
    hinweise = []
    neu, orte, regeln, dazu = _regeln_anwenden(r, bewohner, _plan(r, bewohner, PRODUKTE), PRODUKTE, hinweise,
                                               True, angaben)
    return neu, orte, regeln, dazu, hinweise


def test_jedes_katalog_objekt_hat_ein_produkt():
    for o, pid in OBJEKT_PRODUKT.items():
        assert o in E.OBJEKTE and pid in PRODUKTE, (o, pid)
    for o, obj in E.OBJEKTE.items():
        if obj.produkt is not None:
            assert o in OBJEKT_PRODUKT or o in VOM_GRUNDPLAN or o in ("tv", "bett", "tischspiegel"), o


def test_was_im_grundplan_fehlt_kommt_dazu():
    neu, orte, regeln, dazu, _ = anwenden(raum(raumtyp="wohnzimmer"))
    namen = [w.name for w in neu]
    assert len(namen) == len(set(namen)), "keine doppelten Namen"
    beistell = next(w for w in neu if w.pid == "beistelltisch-rund")
    assert beistell.gehoert_zu == "Sofa" and beistell.seite in ("links", "rechts")
    assert sum(1 for w in neu if w.pid == "sofa-2" or w.pid == "sofa-3") == 1, "kein zweites Sofa"
    leuchten = sum(1 for w in neu if PRODUKTE[w.pid].typ in ("stehleuchte", "tischleuchte"))
    assert leuchten >= 3, "drei von vier Ecken beleuchten (E-AL-01)"
    assert regeln and all(r.startswith("E-") for r in regeln)


def test_raum_ohne_fenster_ohne_pflanzen():
    neu, *_ = anwenden(raum(raumtyp="wohnzimmer", fenster=False))
    assert not any(PRODUKTE[w.pid].typ == "pflanze" for w in neu)
    assert any(w.pid == "stehleuchte-uplight" for w in neu)


def test_deckenhoehe_bestimmt_bilder():
    niedrig, *_ = anwenden(raum(raumtyp="wohnzimmer", hoehe=2.3))
    hoch, *_ = anwenden(raum(raumtyp="wohnzimmer", hoehe=3.0))
    assert any(w.pid == "bild-hoch" for w in niedrig)
    assert any(w.pid == "bild-gross" for w in hoch)


def test_tuer_gegenueber_fenster_gibt_hinweis():
    *_, hinweise = anwenden(raum(raumtyp="wohnzimmer", fenster_von=0.0))
    assert any("Chi" in h for h in hinweise), hinweise
    *_, hinweise = anwenden(raum(raumtyp="wohnzimmer"))
    assert not hinweise


def test_frei_stehendes_sofa_bekommt_konsole():
    r = raum(5.0, 5.0, "wohnzimmer")
    sofa = Moebel("sofa", 1.6, 0.9, 0.82, name="Sofa", x=2.5, y=2.5, rot=0)
    plan = _plan(r, Bewohner(), PRODUKTE)
    u = uebernehmen(plan, fakten(r, Bewohner(), layout=Layout(r, [sofa], Bewohner())), PRODUKTE, "nach_platzierung")
    assert any(n.pid == "konsole-schmal" and n.seite == "hinten" and n.gehoert_zu == "Sofa" for n in u.neu)
    sofa.y = 0.46                                            # an der Wand: keine Konsole
    u = uebernehmen(plan, fakten(r, Bewohner(), layout=Layout(r, [sofa], Bewohner())), PRODUKTE, "nach_platzierung")
    assert not u.neu


def test_ort_kosten_fenster_und_ecke():
    r = raum(raumtyp="wohnzimmer")
    nah = Moebel("pflanze", 0.5, 0.5, 1.0, name="Monstera", x=2.0, y=3.9)
    fern = Moebel("pflanze", 0.5, 0.5, 1.0, name="Monstera", x=2.0, y=0.5)
    assert ort_kosten(Layout(r, [nah], Bewohner()), {"Monstera": "fenster"}) == 0
    assert ort_kosten(Layout(r, [fern], Bewohner()), {"Monstera": "fenster"}) > 1
    ecke = Moebel("stehleuchte", 0.35, 0.35, 1.6, name="Stehleuchte", x=0.3, y=0.3)
    assert ort_kosten(Layout(r, [ecke], Bewohner()), {"Stehleuchte": "ecke"}) == 0


def test_kleines_zimmer_behaelt_bild_und_leuchten():
    """Bilder und Leuchten auf Tischen brauchen keinen Boden – sie fallen bei Platzmangel nicht zuerst weg."""
    e = einrichten(Layout(raum(3.0, 3.2), [], Bewohner()), seed=1, **SCHNELL)
    namen = {m.name for m in e.layout.moebel}
    assert "Bett" in namen and "Bild" in namen and "Leuchte links" in namen, namen


def test_grosse_raeume_werden_voller():
    # Qualitätsaussage (Score) braucht die volle Suchtiefe des Annealings: mit 1200 Iterationen schwankt der Score
    # je nach Seed um ±15 Punkte (gemessen Dez. 2026 nach der strengeren Fensterregel H10) – das wäre Zufall, nicht Regel.
    VOLL = dict(SCHNELL, iterationen=3000)
    for rt in ("wohnzimmer", "buero", "schlafzimmer"):
        ohne = einrichten(Layout(raum(4.6, 5.2, rt), [], Bewohner()), seed=2, mit_regeln=False, **VOLL)
        mit = einrichten(Layout(raum(4.6, 5.2, rt), [], Bewohner()), seed=2, **VOLL)
        assert mit.ergebnis.machbar and len(mit.layout.moebel) > len(ohne.layout.moebel), rt
        assert mit.ergebnis.score >= ohne.ergebnis.score - 10, (rt, mit.ergebnis.score, ohne.ergebnis.score)
        assert mit.regeln
