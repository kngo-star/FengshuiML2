"""30 echte Schweizer Zimmer mit ihren echten Türen und Fenstern (Swiss Dwellings, CC BY 4.0) werden fehlerfrei eingerichtet."""
import json
import os

import pytest

from fengshui.foto3d import FLAECHE_UEBLICH_MAX
from fengshui.modell import Oeffnung, Raum
from fengshui.raumpruefung import pruefen

with open(os.path.join(os.path.dirname(__file__), "schweizer_zimmer.json"), encoding="utf-8") as f:
    ZIMMER = json.load(f)["zimmer"]


def _raum(z):
    return Raum(z["typ"], z["breite"], z["tiefe"], z["typ"], 2.5, [
        Oeffnung(t, w, v, b) if t == "tuer" else Oeffnung(t, w, v, b, bruestung=0.9, hoehe=1.3) for t, w, v, b in z["oeffnungen"]])


@pytest.mark.parametrize("z", ZIMMER, ids=lambda z: f"{z['typ']}_{z['breite']}x{z['tiefe']}")
def test_echtes_zimmer_wird_eingerichtet(z):
    from leere_raeume_pruefen import mit_engine
    assert pruefen(mit_engine(_raum(z))[0]) == []


def test_flaechengrenze_passt_zu_echten_schlafzimmern():
    """2349 Schweizer Schlafzimmer: Median 14 m², nur 3 % über 22 m²."""
    assert FLAECHE_UEBLICH_MAX["schlafzimmer"] == 22.0
