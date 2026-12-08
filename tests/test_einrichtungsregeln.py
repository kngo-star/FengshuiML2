"""
Tests für die Einrichtungsregeln (fengshui/einrichtungsregeln.py): Was kommt in einen leeren Raum?

Ausführen: in PyCharm `tests_ausfuehren.py` → Run   (oder im Terminal: python -m pytest tests)
"""
from fengshui.buchregeln import BUCHREGELN
from fengshui.einrichten import _plan, einrichten
from fengshui.einrichtungsregeln import (_OPS, EINRICHTUNGSREGELN, ORTE, anwenden, merkmale, merkmale_nachher,
                                         ort_kosten)
from fengshui.katalog import lade_produkte
from fengshui.modell import Bewohner, Layout, Moebel, Oeffnung, Raum

PRODUKTE = lade_produkte()
SCHNELL = dict(iterationen=1200, neustarts=3, ausgabe=False)


def raum(breite=4.0, tiefe=4.2, raumtyp="schlafzimmer", hoehe=2.5, fenster=True):
    o = [Oeffnung("tuer", wand="unten", von=0.2, breite=0.9)]
    if fenster:
        o.append(Oeffnung("fenster", wand="oben", von=1.3, breite=1.4, bruestung=0.9))
    return Raum("Test", breite, tiefe, raumtyp=raumtyp, hoehe=hoehe, oeffnungen=o)


def plan_mit_regeln(r, bewohner=None):
    bewohner = bewohner or Bewohner()
    plan = _plan(r, bewohner, PRODUKTE)
    return plan, anwenden(plan, merkmale(r, bewohner), PRODUKTE)


def test_regeln_sind_vollstaendig_und_belegt():
    ids = [r.id for r in EINRICHTUNGSREGELN]
    assert len(ids) == len(set(ids)), "doppelte Regel-ID"
    buch = {r.id for r in BUCHREGELN}
    beispiel = merkmale(raum()) | merkmale_nachher(Layout(raum(), [], Bewohner()))
    for r in EINRICHTUNGSREGELN:
        assert r.buch and set(r.buch) <= buch, f"{r.id}: unbekannte Buchregel {set(r.buch) - buch}"
        assert r.seite.startswith("PDF-S."), r.id
        assert r.wenn_text and r.dann_text and r.warum, r.id
        assert r.neu or r.ersetze or r.ohne or r.orte or r.tipp, f"{r.id} tut nichts"
        for k, op, _ in r.wenn:
            assert k in beispiel and op in _OPS, f"{r.id}: Merkmal {k} / Operator {op}"
        for n in r.neu:
            assert n.pid in PRODUKTE, f"{r.id}: Produkt {n.pid} fehlt in produkte.json"
            assert n.ort is None or n.ort.split(":")[0] + (":NAME" if ":" in n.ort else "") in ORTE, n.ort
        for _, pid in r.ersetze:
            assert pid in PRODUKTE, f"{r.id}: Produkt {pid} fehlt"
        for _, ort in r.orte:
            assert ort.split(":")[0] + (":NAME" if ":" in ort else "") in ORTE, ort


def test_merkmale_kommen_nur_aus_dem_scan():
    r = raum(3.0, 6.0, "wohnzimmer")
    m = merkmale(r)
    assert abs(m["flaeche"] - 18.0) < 1e-9 and m["laengs"] == 2.0 and m["fenster"] == 1 and m["tueren"] == 1
    assert not m["tuer_fenster_gegenueber"]
    r.oeffnungen[1].von = 0.4                               # Fenster genau gegenüber der Tür
    assert merkmale(r)["tuer_fenster_gegenueber"]


def test_grosses_schlafzimmer_bekommt_zonen():
    _, klein = plan_mit_regeln(raum(3.2, 3.4))
    _, gross = plan_mit_regeln(raum(4.6, 5.0))
    namen = lambda a: {n.name for n in a.neu}  # noqa: E731
    assert "Bank" not in namen(klein) and "Sessel" not in namen(klein)
    assert {"Bank", "Sessel", "Beistelltisch"} <= namen(gross), namen(gross)
    assert not {PRODUKTE[n.pid].typ for n in gross.neu} & {"pflanze", "spiegel", "tv"}, "nichts gegen das Buch"


def test_raum_ohne_fenster_ohne_pflanzen():
    plan, a = plan_mit_regeln(raum(raumtyp="wohnzimmer", fenster=False))
    pflanzen = {w.name for w in plan if PRODUKTE[w.pid].typ == "pflanze"}
    assert pflanzen and pflanzen <= a.ohne_namen, "Pflanzen ohne Fenster weglassen (ER-L05)"
    assert any(n.pid == "stehleuchte-uplight" for n in a.neu)
    _, s = plan_mit_regeln(raum(fenster=False))
    assert s.tipps, "Schlafzimmer ohne Fenster: ehrlicher Hinweis (ER-S05)"


def test_deckenhoehe_bestimmt_bildformat():
    _, niedrig = plan_mit_regeln(raum(raumtyp="wohnzimmer", hoehe=2.3))
    _, hoch = plan_mit_regeln(raum(raumtyp="wohnzimmer", hoehe=3.0))
    assert niedrig.ersetzt.get("Bild") == "bild-hoch"
    assert hoch.ersetzt.get("Bild") == "bild-gross"


def test_frei_stehendes_sofa_bekommt_konsole():
    r = raum(5.0, 5.0, "wohnzimmer")
    sofa = Moebel("sofa", 1.6, 0.9, 0.82, name="Sofa", x=2.5, y=2.5, rot=0)
    plan = _plan(r, Bewohner(), PRODUKTE)
    a = anwenden(plan, merkmale_nachher(Layout(r, [sofa], Bewohner())), PRODUKTE, "nachher")
    assert any(n.pid == "konsole-schmal" and n.seite == "hinten" for n in a.neu), a.regeln
    sofa.y = 0.45 + 0.01                                    # an der Wand: keine Konsole
    a = anwenden(plan, merkmale_nachher(Layout(r, [sofa], Bewohner())), PRODUKTE, "nachher")
    assert not any(n.pid == "konsole-schmal" for n in a.neu)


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
    for rt in ("wohnzimmer", "buero"):
        ohne = einrichten(Layout(raum(4.6, 5.2, rt), [], Bewohner()), seed=2, mit_regeln=False, **SCHNELL)
        mit = einrichten(Layout(raum(4.6, 5.2, rt), [], Bewohner()), seed=2, **SCHNELL)
        assert mit.ergebnis.machbar and len(mit.layout.moebel) > len(ohne.layout.moebel), rt
        assert mit.ergebnis.score >= ohne.ergebnis.score - 10, (rt, mit.ergebnis.score, ohne.ergebnis.score)
        assert mit.regeln and all(r.startswith("ER-") for r in mit.regeln)
