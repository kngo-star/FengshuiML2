"""Engine-Pläne (3 Zimmer-Optionen) müssen halten, was die App danach prüft.

stichproben.py planer fand: Pläne der Regel-Engine verletzten harte App-Regeln – H04 Laufweg in 33 von 65 Zimmern,
H05 Stuhlplatz in 18, H16 Schreibtisch in 16. Jetzt (1) stellt die Engine Schreibtische so, wie H16 es verlangt, und
(2) prüft die App jeden Engine-Plan nach und repariert ihn mit ihrem Optimierer (engine.adapter.app_pruefung).
"""
import json
import os

import pytest

from fengshui import regeln
from fengshui import rueckfragen as rf
from fengshui.bewertung import bewerte
from fengshui.engine import Planner
from fengshui.engine.adapter import app_pruefung, from_legacy_layout, to_legacy_layout
from fengshui.modell import Bewohner, Layout, Moebel, Oeffnung, Raum
from fengshui.synthetik import messen, szenen

KATALOG = os.path.join(os.path.dirname(regeln.__file__), "engine", "config", "furniture.json")
# H16 (regeln.WANDSEITE): welche Seite an die Wand gehört → so darf die Engine das Möbel stellen
ERLAUBT = {"vorne": {"front_to_wall"}, "hinten": {"back_to_wall"}}


def test_engine_stellt_wandmoebel_so_wie_h16():
    """Ändert jemand H16 oder den Engine-Katalog, muss das andere mitziehen – sonst zeigt die Vorschau Pläne, die die
    App danach als unzulässig bewertet (Schreibtisch mit dem Stuhl zur Wand = H16-Verstoß)."""
    typen = json.load(open(KATALOG, encoding="utf-8"))["types"]
    for typ, seite in regeln.WANDSEITE.items():
        if typ in typen:
            arten = set(typen[typ].get("placements", []))
            assert arten and arten <= ERLAUBT[seite], (typ, arten)


def _plan(typ, b, t, oeffnungen):
    raum = Raum(typ, b, t, typ, 2.5, oeffnungen)
    return Planner().plan(from_legacy_layout(Layout(raum, [], Bewohner())).room, explain=False)


T = lambda w, v: Oeffnung("tuer", w, v, 0.9)                                    # noqa: E731
F = lambda w, v, b=1.3: Oeffnung("fenster", w, v, b, bruestung=0.9, hoehe=1.3)  # noqa: E731
ZIMMER = {   # aus stichproben.py planer – dort hatte die Engine harte App-Verstöße
    "Kinderzimmer 3,4×4,2": ("kinderzimmer", 3.4, 4.2, [T("unten", 0.15), F("oben", 1.05)]),
    "Büro 2,6×3,2": ("buero", 2.6, 3.2, [T("unten", 0.15), F("oben", 0.65)]),
    "Schlafzimmer 2,6×3,2": ("schlafzimmer", 2.6, 3.2, [T("unten", 0.15), F("oben", 0.65)]),
    "Wohnzimmer mit Balkontür": ("wohnzimmer", 2.6, 3.2, [T("unten", 0.15),
                                                          Oeffnung("balkontuer", "oben", 1.2, 0.9, hoehe=2.1)]),
}


@pytest.mark.parametrize("name", list(ZIMMER))
def test_engine_plan_nach_app_pruefung_ohne_harte_verstoesse(name):
    p = _plan(*ZIMMER[name])
    pr = app_pruefung(p.layout)
    assert pr.ergebnis.harte_strafe == 0, [b.text for bl in pr.ergebnis.befunde.values() for b in bl
                                           if b.strafe and b.text and bl is not None][:5]
    assert pr.vorher_hart >= pr.ergebnis.harte_strafe
    assert bewerte(to_legacy_layout(pr.layout)).score == pytest.approx(pr.ergebnis.score), "geprüft = gezeigt"
    assert {f.name for f in pr.layout.furniture} == {f.name for f in p.layout.furniture}, "nichts weg, nichts dazu"


def test_pruefung_laesst_gute_plaene_in_ruhe():
    raum = Raum("R", 4.0, 4.5, "schlafzimmer", 2.5, [T("unten", 0.2), F("oben", 1.4)])
    lay = Layout(raum, [Moebel("bett", 1.4, 2.0, 0.5, "Bett", x=2.0, y=3.5, rot=180)], Bewohner())
    eng = from_legacy_layout(lay)
    pr = app_pruefung(eng)
    assert pr.machbar and pr.aenderungen == [] and pr.layout is eng


def test_zimmer_optionen_zeigen_den_app_score_und_halten_die_app_regeln():
    v = messen({s.name: s for s in szenen()}["Bett hinter Schrank"]).vermessung
    v.layout.raum.oeffnungen = [o for o in v.layout.raum.oeffnungen if o.typ != "tuer"]
    for o in rf.zimmer_optionen(v, "schlafzimmer"):
        gezeigt = bewerte(to_legacy_layout(o.plan.layout))
        assert o.pruefung is not None and gezeigt.score == pytest.approx(o.score)
        assert f"Score {o.score:.0f}" in o.unterschrift
        if gezeigt.machbar:
            assert "⚠" not in o.unterschrift
        else:
            assert "⚠" in o.unterschrift and any("⚠" in a for a in o.annahmen)
        assert o.plan.feasible, "die Reparatur darf keine harten Engine-Regeln brechen"
