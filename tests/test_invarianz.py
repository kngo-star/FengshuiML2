"""Ein Zimmer gedreht oder gespiegelt ist dasselbe Zimmer: Jede Regelstrafe muss gleich bleiben (App-Regeln und
Regel-Engine). Weicht eine ab, rechnet die Regel mit festen Richtungen statt mit Wänden. (stichproben.py drehen)"""
import pytest

from fengshui.bewertung import bewerte
from fengshui.buchbeispiele import BEISPIELE
from fengshui.einrichten import einrichten
from fengshui.engine.adapter import from_legacy_layout
from fengshui.engine.evaluator import evaluate
from fengshui.modell import Bewohner, Layout, Moebel, Oeffnung, Raum
from stichproben import drehen, spiegeln

UMFORMUNGEN = {"90°": drehen, "180°": lambda x: drehen(drehen(x)), "Spiegel": spiegeln}


def _layouts():
    out = [f().layout for f in BEISPIELE.values()]
    raum = Raum("S", 3.4, 4.2, "schlafzimmer", 2.5, [Oeffnung("tuer", "unten", 0.15, 0.9),
                                                     Oeffnung("fenster", "oben", 1.05, 1.3, bruestung=0.9, hoehe=1.3),
                                                     Oeffnung("fenster", "links", 2.0, 1.0, bruestung=0.9, hoehe=1.3)],
                nord_wand="oben")
    out.append(einrichten(Layout(raum, [], Bewohner()), ausgabe=False, seed=1, iterationen=600, neustarts=1).layout)
    schief = Layout(raum, [Moebel("bett", 1.4, 2.0, 0.5, "Bett", x=1.0, y=1.4, rot=90),
                           Moebel("schreibtisch", 1.2, 0.6, 0.75, "Schreibtisch", x=2.8, y=3.0, rot=180),
                           Moebel("schrank", 1.5, 0.6, 2.1, "Schrank", x=2.5, y=0.6, rot=0)], Bewohner())
    out.append(schief)
    return out


LAYOUTS = _layouts()


@pytest.mark.parametrize("art", list(UMFORMUNGEN))
@pytest.mark.parametrize("i", range(len(LAYOUTS)))
def test_app_regeln_drehen_und_spiegeln(i, art):
    lay = LAYOUTS[i]
    vorher, nachher = bewerte(lay).strafen, bewerte(UMFORMUNGEN[art](lay)).strafen
    anders = {r: (vorher.get(r, 0), nachher.get(r, 0)) for r in set(vorher) | set(nachher)
              if abs(vorher.get(r, 0) - nachher.get(r, 0)) > 1e-6}
    assert not anders, anders


@pytest.mark.parametrize("art", list(UMFORMUNGEN))
def test_engine_regeln_drehen_und_spiegeln(art):
    def strafen(lay):
        return {r.rule.id: (round(r.penalty, 6), len(r.violations)) for r in evaluate(from_legacy_layout(lay)).results}
    for lay in LAYOUTS:
        assert strafen(lay) == strafen(UMFORMUNGEN[art](lay))


def test_drehen_viermal_ist_wieder_dasselbe():
    lay = LAYOUTS[-1]
    zurueck = drehen(drehen(drehen(drehen(lay))))
    assert [(round(m.x, 6), round(m.y, 6), m.rot) for m in zurueck.moebel] == [(m.x, m.y, m.rot) for m in lay.moebel]
    assert [(o.wand, round(o.von, 6)) for o in zurueck.raum.oeffnungen] == [(o.wand, o.von) for o in lay.raum.oeffnungen]
