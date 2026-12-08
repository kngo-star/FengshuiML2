"""
Tests für fengshui/einrichtungsregeln.py – die WENN-DANN-Regeln für das Einrichten leerer Räume.
"""
import json
import os
import tempfile

from fengshui import einrichtungsregeln as E
from fengshui.buchregeln import BUCHREGELN
from fengshui.einrichten import RAUMTYPEN as EINRICHTEN_TYPEN, _plan
from fengshui.katalog import lade_produkte
from fengshui.modell import Bewohner, Oeffnung, Raum


def fakten(raumtyp, breite=3.6, laenge=4.2, fenster=1, **mehr):
    return {"raumtyp": raumtyp, "breite": breite, "laenge": laenge, "fenster": fenster, **mehr}


def test_alle_verweise_sind_gueltig():
    ids = {b.id for b in BUCHREGELN}
    regel_ids = [r.id for r in E.REGELN]
    assert len(regel_ids) == len(set(regel_ids)), "doppelte Regel-ID"
    for r in E.REGELN:
        assert r.raeume and all(t in E.RAUMTYPEN for t in r.raeume), r.id
        assert r.buch and all(b in ids for b in r.buch), r.id
        assert r.phase in ("auswahl", "nach_platzierung"), r.id
        assert all(b[0] in E.FAKTEN for b in r.wenn), r.id
        assert all(o in E.OBJEKTE for o in r.ohne), r.id
        for s in r.dann:
            assert s.objekt in E.OBJEKTE, (r.id, s.objekt)
            assert s.prio in (1, 2, 3), r.id
            assert isinstance(s.menge, int) or s.menge in E.MENGEN, r.id
            assert all(E.ort_gueltig(o) for o in s.ort), (r.id, s.ort)
            assert all(n in E.VERBOTE for n in s.nicht), (r.id, s.nicht)


def test_jeder_raumtyp_bekommt_einen_plan():
    for rt in E.RAUMTYPEN:
        p = E.plane(fakten(rt, erkannt={"waschtisch", "herd", "spuele"}))
        assert p.anzahl >= 4, rt
        if rt in E.WOHNRAEUME:
            assert any(e.prio == 1 for e in p.eintraege), rt


def test_neuer_plan_ist_voller_als_der_alte():
    produkte = lade_produkte()
    for rt in ("schlafzimmer", "wohnzimmer", "esszimmer", "buero", "kinderzimmer", "studio"):
        raum = Raum("T", 3.6 if rt != "studio" else 4.5, 4.2 if rt != "studio" else 6.0, raumtyp=rt,
                    oeffnungen=[Oeffnung("tuer", "unten", 0.2, 0.9), Oeffnung("fenster", "oben", 1.0, 1.4)])
        alt = sum(w.menge if produkte[w.pid].typ == "zubehoer" else 1 for w in _plan(raum, Bewohner(), produkte))
        neu = E.plane(E.fakten_aus_raum(raum, Bewohner())).anzahl
        assert neu > alt, (rt, alt, neu)
    assert set(EINRICHTEN_TYPEN) <= set(E.RAUMTYPEN)


def test_schlafzimmer_ohne_spiegel_tv_pflanzen():
    p = E.plane(fakten("schlafzimmer", fenster=2))
    objekte = p.objekte()
    assert {"bett", "nachttisch", "kleiderschrank"} <= objekte
    assert not objekte & {"spiegel", "tv_lowboard", "pflanze_gross", "pflanze_klein", "aquarium"}
    assert next(e for e in p.eintraege if e.objekt == "nachttisch").menge == 2
    bett = next(e for e in p.eintraege if e.objekt == "bett")
    assert "kommando" in bett.ort and "fuesse_zur_tuer" in bett.nicht


def test_pflanzenfreund_bekommt_pflanzen_am_fenster():
    p = E.plane(fakten("schlafzimmer", pflanzenfreund=True))
    pflanze = next(e for e in p.eintraege if e.objekt == "pflanze_gross")
    assert "fensternah" in pflanze.ort and "nahe_bett" in pflanze.nicht


def test_ohne_fenster_keine_pflanzen_aber_uplighter():
    p = E.plane(fakten("wohnzimmer", fenster=0))
    assert "uplighter" in p.objekte() and not p.objekte() & {"pflanze_gross", "pflanze_klein"}


def test_anker_muessen_vorhanden_sein():
    buero = E.plane(fakten("buero"))
    assert "kissen_plaid" not in buero.objekte()              # kein Sofa, kein Bett → keine Kissen
    flur = E.plane(fakten("eingang", breite=1.6, laenge=4.5))
    bild = next(e for e in flur.eintraege if e.name == "Bild über der Ablage")
    assert "ueber:konsole" in bild.ort                         # Platzhalter @ablage → Konsole


def test_esstuehle_gerade_und_nach_gaesten():
    for gaeste in (0, 1, 3, 5):
        p = E.plane(fakten("esszimmer", breite=4.0, laenge=4.5, gaeste=gaeste))
        n = next(e for e in p.eintraege if e.objekt == "esstuhl").menge
        assert n % 2 == 0 and n >= 2


def test_bodenbelegung_wird_begrenzt():
    f = fakten("kinderzimmer", breite=2.4, laenge=2.8)
    p = E.plane(f)
    flaeche = 2.4 * 2.8
    nicht_pflicht = sum(E.OBJEKTE[e.objekt].boden_m2 * e.menge for e in p.eintraege if e.prio > 1)
    assert p.weggelassen and nicht_pflicht <= E.ANNAHMEN["max_bodenbelegung"] * flaeche


def test_regeln_nach_dem_platzieren():
    vorher = E.plane(fakten("wohnzimmer", sofa_frei=True))
    nachher = E.plane(fakten("wohnzimmer", sofa_frei=True), phase="nach_platzierung")
    assert "konsole" not in vorher.objekte()
    konsole = next(e for e in nachher.eintraege if e.objekt == "konsole")
    assert "hinter:sofa" in konsole.ort


def test_bad_und_kueche_nutzen_erkannte_objekte():
    bad = E.plane(fakten("bad", breite=2.0, laenge=2.6, erkannt={"waschtisch", "wc", "dusche"}))
    spiegel = next(e for e in bad.eintraege if e.objekt == "spiegel")
    assert "ueber:waschtisch" in spiegel.ort and "spiegelt_wc" in spiegel.nicht
    assert "hocker_holz" in bad.objekte()
    ohne = E.plane(fakten("bad", breite=2.0, laenge=2.6))
    assert "spiegel" not in ohne.objekte()                    # ohne erkannten Waschtisch kein Spiegel darüber
    kueche = E.plane(fakten("kueche", erkannt={"herd", "spuele"}))
    assert "spiegel" in kueche.ohne and "muelleimer_einbau" in kueche.objekte()


def test_export_json_und_markdown():
    md = E.als_markdown()
    assert all(r.id in md for r in E.REGELN)
    with tempfile.TemporaryDirectory() as ordner:
        pfad = os.path.join(ordner, "r.json")
        E.als_json(pfad)
        with open(pfad, encoding="utf-8") as f:
            daten = json.load(f)
    assert len(daten["regeln"]) == len(E.REGELN) and "orte" in daten and "objekte" in daten
