"""Maßstab mit geeichter KI-Tiefe und der Einleser für SUN RGB-D (keine echten Daten nötig)."""
import json

import pytest

from fengshui.foto3d import GEEICHT_GRENZEN, geeichter_massstab


def test_unsinnige_bezugsgroessen_werfen_den_massstab_nicht_um():
    """SUN RGB-D: Das Bett galt als Boden, die „Kamera“ stand 0,6 m hoch, und das Zimmer wurde mehr als verdoppelt."""
    f, weg = geeichter_massstab([("Kamerahöhe", 2.32, 1.0), ("Betthöhe", 1.72, 0.4), ("Fläche", 1.58, 1.0)])
    assert f == 1.0 and weg == ["Kamerahöhe", "Betthöhe", "Fläche"]


def test_glaubhafte_bezugsgroessen_ziehen_nach():
    f, weg = geeichter_massstab([("Kamerahöhe", 0.85, 1.0), ("Türhöhe", 0.85, 2.0)])
    assert 0.85 < f < 0.95 and weg == []
    assert geeichter_massstab([])[0] == 1.0


def test_faktor_bleibt_immer_in_den_grenzen():
    lo, hi = GEEICHT_GRENZEN
    for a in (0.1, 0.63, 0.9, 1.29, 5.0):
        for b in (0.2, 0.7, 1.2, 3.0):
            assert lo < geeichter_massstab([("a", a, 2.0), ("b", b, 1.0)])[0] < hi


def test_ohne_eichung_bleibt_die_alte_regel():
    """Synthetische Räume haben die wahre Tiefe – dort darf keine Eichung mitreden."""
    from fengshui.synthetik import messen, szenen
    v = messen(szenen()[0]).vermessung
    assert not any("geeicht" in q for q, _, _ in v.stimmen)


def test_sunrgbd_boxen_einlesen():
    from sunrgbd_pruefen import _boxen
    def box(name, rechteck=True):
        return {"name": name, "polygon": [{"Ymin": .4, "Ymax": .9, "rectangle": rechteck, "X": [0, 1.4, 1.4, 0], "Z": [2, 2, 4, 4]}]}
    b = _boxen(json.dumps({"objects": [box("bed"), box("plate"), box("night_stand"), box("sofa", False), None]}).encode())
    assert [x["typ"] for x in b] == ["bett", "nachttisch"]
    assert (b[0]["kurz"], b[0]["lang"], b[0]["rechts"], b[0]["vorn"]) == pytest.approx((1.4, 2.0, .7, 3.0))


def test_app_moebel_im_kamerasystem():
    """Ein Möbel 2 m vor und 1 m rechts der Kamera muss in jeder Blickrichtung genau dort herauskommen."""
    from types import SimpleNamespace as N

    from fengshui.modell import Bewohner, Layout, Moebel, Raum
    from sunrgbd_pruefen import gemessen
    for blick, pos in (((0, 1), (3, 4)), ((1, 0), (4, 1)), ((0, -1), (1, 0)), ((-1, 0), (0, 3))):
        lay = Layout(Raum("R", 6, 6, "schlafzimmer", 2.5, []), [Moebel("bett", 1.4, 2, .5, "Bett", *pos, 0)], Bewohner())
        m, = gemessen(N(layout=lay, kamera_pos=(2, 2), kamera_blick=blick))
        assert (round(m["rechts"], 6), round(m["vorn"], 6)) == (1, 2), blick


def test_alle_moebel_zu_niedrig_heisst_massstab_falsch():
    """Rotes Zimmer: Tisch 60, Bett 38, Nachttisch 32 cm hoch – ein Möbel allein sagt nichts, vier zusammen schon."""
    from types import SimpleNamespace as N

    from fengshui.foto3d import moebelhoehen_stimme
    from fengshui.modell import Bewohner, Layout, Moebel, Raum
    from fengshui.moebelmasse import masse

    def v(faktoren):
        typen = ["bett", "nachttisch", "schreibtisch", "hocker"][:len(faktoren)]
        m = [Moebel(t, 1, 1, masse(t).hoehe.typisch * f, t, 1, 1, 0) for t, f in zip(typen, faktoren)]
        return N(layout=Layout(Raum("R", 4, 4, "schlafzimmer", 2.5, []), m, Bewohner()), quelle={t: i for i, t in enumerate(typen)},
                 skalierung=1.0)
    assert moebelhoehen_stimme(v([.8, .8, .8, .8]))[1] == pytest.approx(1.25)
    assert moebelhoehen_stimme(v([.8, .8, .8])) is None                  # zu wenige
    assert moebelhoehen_stimme(v([.6, .7, 1.2, 1.4])) is None            # widersprechen sich
