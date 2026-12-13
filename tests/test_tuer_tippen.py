"""Tür antippen: im Foto (Strahl → Wand) und im Grundriss (nächste Wand) – und die Übernahme in die Analyse."""
import copy

import numpy as np

from fengshui.tuer_tippen import (grundriss_zum_tippen, stelle_aus_foto, stelle_aus_grundriss, stelle_in_tuer,
                                  stelle_uebertragen, strahl, tuer_an_stelle)

_CACHE = {}


def _demo():
    """Demo-Schlafzimmer: Kamera links unten in der Ecke, Tür rechts (0,5–1,4 m, am Bildrand angeschnitten)."""
    if "v" not in _CACHE:
        from fengshui.demo_zimmer import demo_vermessung
        _CACHE["rgb"], _CACHE["v"], _CACHE["wahr"] = demo_vermessung("schlafzimmer")
    return _CACHE["rgb"], copy.deepcopy(_CACHE["v"])


def _wandpunkt(raum, wand, s):
    return {"unten": (s, 0.0), "oben": (s, raum.tiefe), "links": (0.0, s), "rechts": (raum.breite, s)}[wand]


def test_strahl_beginnt_an_der_kamera():
    _, v = _demo()
    q0, r = strahl(v, 600, 450)
    assert np.allclose(q0[:2], v.kamera_pos, atol=0.02) and abs(q0[2] - v.kamerahoehe) < 0.03
    assert r[0] * v.kamera_blick[0] + r[1] * v.kamera_blick[1] > 0          # schaut in Blickrichtung


def test_foto_tipp_auf_die_tuer():
    _, v = _demo()
    st = stelle_aus_foto(v, 1130, 500)                       # mitten auf die (angeschnittene) Tür
    assert st["wand"] == "rechts" and 0.9 <= st["mitte"] <= 1.45 and st["quelle"] == "foto"


def test_foto_tipp_rundweg_alle_sichtbaren_waende():
    """Punkt auf einer Wand ins Foto projizieren, dort tippen → dieselbe Wand und Stelle (±5 cm)."""
    _, v = _demo()
    raum = v.layout.raum
    geprueft = 0
    for wand in ("oben", "rechts", "links"):
        L = raum.wandlaenge(wand)
        for s in np.linspace(0.3, L - 0.3, 5):
            u, w, z = v.raum_zu_pixel(*_wandpunkt(raum, wand, s), 1.2)
            if not (z > 0 and 0 <= u < v.kamera.breite and 0 <= w < v.kamera.hoehe):
                continue
            st = stelle_aus_foto(v, u, w)
            assert st["wand"] == wand and abs(st["mitte"] - s) < 0.05, (wand, s, st)
            geprueft += 1
    assert geprueft >= 6


def test_foto_tipp_auf_den_boden_vor_der_tuer_und_an_die_decke():
    _, v = _demo()
    raum = v.layout.raum
    u, w, _ = v.raum_zu_pixel(raum.breite - 0.25, 1.2, 0.0)            # Boden 25 cm vor der rechten Wand
    st = stelle_aus_foto(v, u, w)
    assert st["wand"] == "rechts" and abs(st["mitte"] - 1.2) < 0.1
    assert stelle_aus_foto(v, 5, 5) is None                             # Decke: keine Wand in Reichweite


def test_grundriss_tipp_rundweg():
    _, v = _demo()
    raum = v.layout.raum
    bild, info = grundriss_zum_tippen(v)
    assert bild.shape == (info["hoehe_px"], info["breite_px"], 3)
    for wand in ("unten", "oben", "links", "rechts"):
        L = raum.wandlaenge(wand)
        for s in (0.2, L / 2, L - 0.2):
            x, y = _wandpunkt(raum, wand, s)
            px, py = info["x0"] + x * info["s"], info["y0"] - y * info["s"]
            for dx, dy in ((0, 0), (4, -3), (-4, 3)):                    # Finger trifft nie genau
                st = stelle_aus_grundriss(info, px + dx, py + dy)
                assert st["wand"] == wand and abs(st["mitte"] - s) < 0.05, (wand, s, st)


def test_tuer_an_stelle_ergaenzt_angeschnittene_tuer():
    _, v = _demo()
    tuer_an_stelle(v, stelle_aus_foto(v, 1130, 500))
    t = [o for o in v.layout.raum.oeffnungen if o.typ == "tuer"]
    assert len(t) == 1 and t[0].wand == "rechts" and t[0].haupttuer
    assert abs(t[0].von - 0.5) < 0.1 and abs(t[0].breite - 0.9) < 0.05       # wahr: 0,5–1,4 m
    assert v.tuer_angetippt and "Tipp" in v.hinweise[-1]


def test_tuer_an_stelle_ohne_erkannte_tuer():
    _, v = _demo()
    tuer_an_stelle(v, {"wand": "oben", "mitte": 0.1})                      # am Wandende: rückt in die Wand
    t = [o for o in v.layout.raum.oeffnungen if o.typ == "tuer"]
    assert len(t) == 1 and t[0].wand == "oben" and t[0].von == 0.0 and t[0].breite == 0.9
    assert any(o.typ == "fenster" for o in v.layout.raum.oeffnungen), "Fenster bleibt"


def test_vorschau_aendert_die_vermessung_nicht():
    _, v = _demo()
    vorher = [(o.typ, o.wand, o.von, o.breite) for o in v.layout.raum.oeffnungen]
    grundriss_zum_tippen(v, {"wand": "unten", "mitte": 1.0})
    assert [(o.typ, o.wand, o.von, o.breite) for o in v.layout.raum.oeffnungen] == vorher


def test_stelle_uebertragen_auf_neue_vermessung():
    """Andere Raummaße eingegeben → neue Vermessung: die Tür bleibt an derselben Stelle."""
    _, v = _demo()
    v2 = copy.deepcopy(v)
    v2.layout.raum.breite *= 1.2                                           # Raum breiter vermessen
    st = stelle_aus_grundriss(grundriss_zum_tippen(v)[1], *_px(v, "unten", 1.5))
    neu = stelle_uebertragen(v2, st)
    assert neu["wand"] == "unten" and abs(neu["mitte"] - 1.5 * 1.2) < 0.05
    st_t = stelle_in_tuer(v)
    assert stelle_uebertragen(v2, st_t) == stelle_in_tuer(v2)
    st_f = stelle_aus_foto(v, 1130, 500)
    assert stelle_uebertragen(v, st_f)["mitte"] == st_f["mitte"]
    assert stelle_uebertragen(v, None) is None


def _px(v, wand, s):
    info = grundriss_zum_tippen(v)[1]
    x, y = _wandpunkt(v.layout.raum, wand, s)
    return info["x0"] + x * info["s"], info["y0"] - y * info["s"]


def test_ich_stand_in_der_tuer():
    _, v = _demo()
    st = stelle_in_tuer(v)
    assert st["wand"] in ("unten", "links") and st["quelle"] == "in_tuer"
    assert abs(st["mitte"] - (v.kamera_pos[0] if st["wand"] == "unten" else v.kamera_pos[1])) < 1e-6


def test_zimmer_verbessern_nimmt_die_angetippte_tuer():
    import os
    import tempfile
    from PIL import Image
    from fengshui.einrichten import tuer_unsicher
    from fengshui.foto_korrektur import foto_korrigieren
    from fengshui.modell import Moebel
    rgb, v = _demo()
    v.layout.moebel.append(Moebel("bett", 1.6, 2.0, 0.5, "Bett", x=1.6, y=2.6, rot=0))
    with tempfile.TemporaryDirectory() as ordner:
        pfad = os.path.join(ordner, "demo.jpg")
        Image.fromarray(rgb).save(pfad)
        r = foto_korrigieren(pfad, "schlafzimmer", ausgabe_ordner=ordner, vermessung=(v, []), zeigen=False,
                             tuer="links", tuer_stelle={"wand": "oben", "mitte": 3.0, "quelle": "grundriss",
                                                        "anteil": 0.8})
    t = [o for o in r["vermessung"].layout.raum.oeffnungen if o.typ == "tuer"]
    assert len(t) == 1 and t[0].wand == "oben", "Tipp hat Vorrang vor der Auswahl „links“"
    assert tuer_unsicher(r["vermessung"]) is False
