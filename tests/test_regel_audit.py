"""Regel-Audit: Jede Regel muss ein gezielt schlechtes Beispiel erkennen UND das passende gute durchgehen lassen.

Hier stehen die Regeln, die bisher kein Test namentlich prüfte (Regel-Engine: siehe test_engine_regeln.py)."""
import pytest

from fengshui.bewertung import bewerte
from fengshui.modell import Balken, Bewohner, Layout, Moebel, Oeffnung, Raum, Schraege
from fengshui.regeln import REGELN

TUER = Oeffnung("tuer", "unten", 0.1, 0.9)
FENSTER = Oeffnung("fenster", "oben", 1.5, 1.2, bruestung=0.9, hoehe=1.3)


def M(typ, b, t, x, y, rot=0, h=0.5, name=None, **kw):
    return Moebel(typ, b, t, h, name or typ.capitalize(), x, y, rot, **kw)


def bett(x=2.5, y=2.95, rot=180, b=1.4, name="Bett"):
    return M("bett", b, 2.0, x, y, rot, name=name)


def rund(typ, x, y, d=1.1, **kw):
    return M(typ, d, d, x, y, rund=True, h=0.75, **kw)


# Regel, Raumtyp, schlechtes Layout, gutes Layout, (Raum-Extras schlecht, Raum-Extras gut)
FAELLE = [
    ("K08", "schlafzimmer", [bett()], [bett()], ({"balken": [Balken(0, 2.5, 5, 2.7)]}, {"balken": [Balken(0, 0.2, 5, 0.4)]})),
    ("K09", "schlafzimmer", [bett()], [bett(y=1.05, rot=0)],
     ({"schraege": Schraege("oben", 1.0, 1.5)}, {"schraege": Schraege("oben", 1.0, 1.5)})),
    ("K15", "schlafzimmer", [bett(x=1.3, y=4.9)], [bett(x=1.05, y=4.0, rot=90)], ({"breite": 2.6, "tiefe": 6.0},) * 2),
    ("C07", "schlafzimmer", [bett()], [bett()],
     ({"altbau": True, "aussenwaende": ["oben"]}, {"altbau": True, "aussenwaende": ["rechts"]})),
    ("S02", "buero", [M("regal", 1, .3, 1, 3.8, 180, h=2.2)], [M("regal", 1, .3, 1, 3.8, 180, h=1.0)], None),
    ("L01", "schlafzimmer", [bett(), M("pendelleuchte", .4, .4, 2.5, 2.9)], [bett(), M("pendelleuchte", .4, .4, 4.5, .5)], None),
    ("E06", "esszimmer", [rund("esstisch", 2.5, 2), M("uhr", .3, .05, 2.5, 3.9, 180)], [rund("esstisch", 2.5, 2)], None),
    ("G01", "kinderzimmer", [bett(1.5, b=.9, name="A"), bett(2.45, b=.9, name="B")],
     [bett(1.0, b=.9, name="A"), bett(3.5, b=.9, name="B")], None),
    ("G02", "kinderzimmer", [bett(1.05, 1.0, 90, .9, "A"), bett(3.2, 1.0, 90, .9, "B")],
     [bett(1.0, b=.9, name="A"), bett(3.5, b=.9, name="B")], None),
    ("G03", "kinderzimmer", [M("etagenbett", 1, 2, 2.5, 2.95, 180, h=1.6)], [bett()], None),
    ("C08", "schlafzimmer", [bett()], [bett()], ({"oeffnungen": [TUER]}, {})),
    ("C10", "schlafzimmer", [bett(), M("windspiel", .2, .2, 2.5, 2.9)], [bett(), M("windspiel", .2, .2, 4.7, .3)], None),
    ("C11", "schlafzimmer", [bett(), M("altar", .6, .4, 4.5, .3, h=1.0)], [bett()], None),
    ("K17", "schlafzimmer", [bett(), M("nachttisch", .45, .4, 1.5, 3.8, 180)],
     [bett(), M("nachttisch", .45, .4, 1.5, 3.8, 180, name="L"), M("nachttisch", .45, .4, 3.5, 3.8, 180, name="R")], None),
    ("T02", "wohnzimmer", [M("hundebox", .8, .6, 4, 3.5, 0)], [M("hundebox", .8, .6, 4, 3.5, 180)], None),
    ("T03", "wohnzimmer", [M("katzenklo", .5, .4, 4, 3.5), M("futternapf", .3, .3, 4, 2.8)],
     [M("katzenklo", .5, .4, 4, 3.5), M("futternapf", .3, .3, 1, 1.5)], None),
    ("L02", "esszimmer", [rund("esstisch", 2.5, 2), M("pendelleuchte", .4, .4, 3.5, 3)],
     [rund("esstisch", 2.5, 2), M("pendelleuchte", .4, .4, 2.5, 2)], None),
    ("E01", "esszimmer", [M("esstisch", 1.8, .9, 2.5, 2)], [rund("esstisch", 2.5, 2)], None),
    ("E02", "esszimmer", [rund("esstisch", 2.5, 2)] + [M("stuhl", .45, .5, 2.5 + dx, 2, name=f"S{dx}") for dx in (-.7, .7, 1.9)],
     [rund("esstisch", 2.5, 2)] + [M("stuhl", .45, .5, 2.5 + dx, 2, name=f"S{dx}") for dx in (-.7, .7)], None),
    ("E03", "esszimmer", [rund("esstisch", 2, 2), M("kommode", 1, .45, 3.6, 2)],
     [rund("esstisch", 2, 2), M("kommode", 1, .45, 4, 3.77, 180)], None),
    ("E07", "esszimmer", [rund("esstisch", 2.5, 2), M("bank", 1.5, .4, 2.5, 2.9, 180)], [rund("esstisch", 2.5, 2)], None),
    ("W01", "wohnzimmer", [M("sofa", 2, .9, 2.5, 3.5, 180, name="A"), M("sofa", 2, .9, 2.5, 1.0, 0, name="B")],
     [M("sofa", 2, .9, 2.5, 3.5, 180, name="A"), M("sofa", 2, .9, 2.5, 1.0, 0, name="B"), rund("couchtisch", 2.5, 2.25, .8)], None),
    ("W02", "wohnzimmer", [M("sofa", 2, .9, 2.5, 3.5, 180)], [M("sofa", 2, .9, 2.5, 3.5, 180), rund("couchtisch", 2.5, 2.3, .8)], None),
    ("W03", "wohnzimmer", [M("sofa", 2, .9, 2.5, 3.5, 180)], [M("sofa", 2, .9, 2.5, 3.5, 180), M("sessel", .8, .8, 1, 2, 90)], None),
    ("S09", "wohnzimmer", [M("tv", 1.2, .3, 2.5, 3.8, 180), M("kamin", 1.2, .4, 2.5, 3.8, 180)],
     [M("tv", 1.2, .3, .15, 2.5, 90), M("kamin", 1.2, .4, 3.5, 3.8, 180)], None),
    ("B02", "buero", [M("schreibtisch", 1.8, .8, 1.5, 3.6, name="A"), M("schreibtisch", 1, .5, 4, 3.7, name="B")],
     [M("schreibtisch", 1.4, .7, 1.5, 3.6, name="A"), M("schreibtisch", 1.4, .7, 4, 3.6, name="B")], None),
    ("B03", "buero", [M("sofa", 1.6, .9, .9, 3.5, 180)], [M("sofa", 1.6, .9, 4.5, 2.5, 270)], None),
    ("KU1", "kueche", [M("herd", .6, .6, .5, 3.7, 180, h=.9)], [M("herd", .6, .6, 4.7, 2.8, 270, h=.9)], None),
    ("KU2", "kueche", [M("herd", .6, .6, 3.0, 3.7, 180, h=.9), M("spuele", .6, .6, 3.65, 3.7, 180, h=.9)],
     [M("herd", .6, .6, 3.0, 3.7, 180, h=.9), M("spuele", .6, .6, 4.4, 3.7, 180, h=.9)], None),
    ("KU3", "kueche", [M("herd", .6, .6, 2.0, 3.7, 180, h=.9)], [M("herd", .6, .6, 4.0, 3.7, 180, h=.9)], None),
    ("KU5", "kueche", [M("herd", .6, .6, 4.0, 3.7, 180, h=.9), M("stuhl", .45, .5, 4.0, 2.8)],
     [M("herd", .6, .6, 4.0, 3.7, 180, h=.9), M("stuhl", .45, .5, 1.0, 2.0)], None),
    ("KU4", "kueche", [M("herd", .6, .6, 4.0, 3.7, 180, h=.9), M("spiegel", .6, .05, 4.0, .03, 0)],
     [M("herd", .6, .6, 4.0, 3.7, 180, h=.9)], None),
    ("BA1", "bad", [M("wc", .4, .6, .55, 3.7, 180)], [M("wc", .4, .6, 4.7, 1.2, 270)], None),
    ("BA2", "bad", [M("wc", .4, .6, 2.5, 3.7, 180), M("badewanne", 1.7, .75, 3.8, 3.62, 180)],
     [M("wc", .4, .6, 4.7, 1.2, 270), M("badewanne", 1.7, .75, 3.8, 3.62, 180)], None),
    ("BA3", "bad", [M("badewanne", .75, 1.7, .5, 3.15, 180)], [M("badewanne", 1.7, .75, 3.8, 3.62, 180)], None),
    ("BA4", "bad", [M("waschbecken", .6, .45, 2.5, 3.77, 180)], [M("waschbecken", .6, .45, 4.77, 2.0, 270)], None),
    ("BA5", "bad", [M("wc", .4, .6, 2.5, 3.7, 180), M("spiegel", .6, .05, 2.5, .03, 0, h=1.6)],
     [M("wc", .4, .6, 4.7, 1.2, 270), M("spiegel", .6, .05, 1.5, .03, 0, h=1.6)], None),
    ("H08", "schlafzimmer", [bett(), M("schrank", 1.5, .6, .6, 2.6, 90, h=2)], [bett(), M("schrank", 1.5, .6, .3, 2.6, 90, h=2)], None),
    ("H11", "buero", [M("schreibtisch", 1.4, .7, 2.5, 3.0, 180), M("schrank", 1, .5, 2.5, 2.3, 180, h=2)],
     [M("schreibtisch", 1.4, .7, 2.5, 3.6, 0), M("schrank", 1, .5, 4.7, 1.5, 270, h=2)], None),
    ("H15", "schlafzimmer", [bett(y=2.4)], [bett(y=3.0)], None),
]


def befunde(rid, raumtyp, moebel, extras):
    angaben = {"breite": 5.0, "tiefe": 4.0, "hoehe": 2.5, "oeffnungen": [TUER, FENSTER], **(extras or {})}
    lay = Layout(Raum("Audit", raumtyp=raumtyp, **angaben), [m.kopie() for m in moebel], Bewohner(paar=True))
    erg = bewerte(lay)
    for rg in erg.regeln:
        if rg.id == rid:
            return erg.befunde[rid]
    pytest.fail(f"Regel {rid} gilt für {raumtyp} gar nicht – Raumtyp oder Auslöser in regeln.py prüfen")


@pytest.mark.parametrize("fall", FAELLE, ids=[f[0] for f in FAELLE])
def test_regel_erkennt_schlecht_und_laesst_gut_durch(fall):
    rid, raumtyp, schlecht, gut, extras = fall
    e_schlecht, e_gut = extras or ({}, {})
    assert befunde(rid, raumtyp, schlecht, e_schlecht), f"{rid} schlägt beim schlechten Beispiel nicht an"
    try:
        ok = befunde(rid, raumtyp, gut, e_gut)
    except pytest.fail.Exception:
        ok = []                                          # Regel ohne Auslöser gar nicht im Spiel (z. B. keine Uhr)
    assert not ok, f"{rid} schlägt beim guten Beispiel an: {[b.text for b in ok]}"


def test_keine_tote_regel():
    """Jede Regel ist entweder oben, in einem eigenen Test oder in zufällig vollgestellten Räumen nachweislich aktiv.
    Wer eine Regel ergänzt, die nie anschlägt, merkt es hier."""
    import glob
    import os
    import random

    from fengshui.einrichten import _moebel_aus, _plan
    from fengshui.katalog import lade_produkte
    from fengshui.optimierer import kinder_platzieren, zufallslayout
    from leere_raeume_pruefen import GROESSEN, LAGEN, TYPEN, oeffnungen
    texte = "".join(open(p, encoding="utf-8").read() for p in glob.glob(os.path.join(os.path.dirname(__file__), "*.py")))
    aktiv = {r.id for r in REGELN if f'"{r.id}"' in texte or f"'{r.id}'" in texte}
    produkte, rng = lade_produkte(), random.Random(3)
    extra = [("klavier", 1.5, .4, 1.0), ("spiegel", .6, .05, 1.6), ("aquarium", .8, .4, .6), ("kaktus", .2, .2, .3),
             ("tv", 1.2, .4, 1.0)]
    for typ in TYPEN:
        for lage in LAGEN:
            b, t = GROESSEN["mittel"]
            raum, bew = Raum(typ, b, t, typ, 2.5, oeffnungen(lage, b, t)), Bewohner(paar=True)
            moebel = [_moebel_aus(w, produkte[w.pid]) for w in _plan(raum, bew, produkte) if produkte[w.pid].typ != "zubehoer"]
            lay = Layout(raum, moebel + [M(n, b_, t_, 1, 1, h=h) for n, b_, t_, h in extra], bew)
            kinder_platzieren(lay)
            for _ in range(15):
                erg = bewerte(zufallslayout(lay, rng))
                aktiv |= {rid for rid, b in erg.befunde.items() if b}
    assert sorted({r.id for r in REGELN} - aktiv) == []
