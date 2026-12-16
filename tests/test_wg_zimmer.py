"""WG-Zimmer (Nutzer-Feedback 16.12.2026): Einzelbett längs an der Wand, Stuhl nicht im Eingang, Stuhl in 3D sichtbar."""
import numpy as np

from fengshui.ausmessen import Sichtbar, bett_lage
from fengshui.modell import Bewohner, Layout, Moebel, Oeffnung, Raum
from fengshui.regeln import _h14
from fengshui.viewer3d import moebel_daten


def _bett(lang=1.93, quer=1.01, polster=0.35):
    r = np.random.default_rng(0)
    p = np.stack([r.uniform(2.1, 2.1 + lang, 4000), r.uniform(2.47 - quer, 2.47, 4000)], 1)
    h = np.where(p[:, 1] > 2.47 - 0.15, 0.5 + polster, 0.48) + r.normal(0, 0.01, 4000)      # Polster an der Längswand
    return p, h


def test_polster_an_der_laengswand_ist_kein_kopfteil():
    p, h = _bett()
    b = bett_lage(p, h, (4.28, 2.47), (0.3, 0.9), (1.0, 0.1), Sichtbar())
    assert b.achse == 0 and b.breite < 1.2 and 1.9 < b.laenge < 2.2


def test_echtes_kopfteil_am_doppelbett_bleibt():
    p, h = _bett(lang=1.8, quer=2.0)
    b = bett_lage(p, h, (4.28, 4.0), (0.3, 0.9), (0.0, 1.0), Sichtbar())
    assert b.achse == 1 and b.grund == "Kopfteil"


def _zimmer(x, y, rot):
    raum = Raum("z", 4.25, 2.45, "schlafzimmer", 2.5, [Oeffnung("tuer", "links", 0.14, 0.9)])
    t = Moebel("schreibtisch", 1.03, 0.6, 0.71, name="Schreibtisch")
    t.x, t.y, t.rot = x, y, rot
    return Layout(raum, [t], Bewohner())


def test_stuhl_am_schreibtisch_darf_nicht_im_eingang_stehen():
    im_weg = _zimmer(0.52, 1.4, 0)                  # Tisch neben dem Eingang, die Person säße direkt vor der Tür
    if im_weg.moebel[0].hinten[1] > 0:
        im_weg.moebel[0].rot = 180
    assert any("sitzt" in b.text for b in _h14(im_weg))
    assert _h14(_zimmer(3.4, 1.6, 0)) == []


def test_3d_ansicht_zeichnet_den_stuhl_zum_schreibtisch():
    lay = _zimmer(3.4, 1.6, 0)
    assert moebel_daten(lay)[0]["stuhl"] is True
    s = Moebel("stuhl", 0.46, 0.48, 0.85, name="Stuhl")
    s.x, s.y = 3.4, 0.9
    lay.moebel.append(s)
    assert moebel_daten(lay)[0]["stuhl"] is False
