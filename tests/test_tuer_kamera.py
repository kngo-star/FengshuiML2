"""
Tür genauer angeben, Abstellraum-Klappen erkennen und den Fotostandort freihalten.

Anlass: Dachzimmer-Foto aus der Tür. Die kleine Kniestock-Klappe wurde als Zimmertür gewertet, daher keine
Rückfrage – und der Kleiderschrank landete genau am Fotostandort und verdeckte das ganze Nachher-Bild.
"""
import math

import pytest

from fengshui.demo_zimmer import demo_raum, demo_vermessung
from fengshui.einrichten import (KAMERA_FREI, KAMERA_HOCH, KAMERA_SICHT_NAH, TUER_BREITE, einrichten,
                                 frage_tuer_konsole, kamera_sperre, mit_kamera_frei, tuer_ecke, tuer_frage_text,
                                 tuer_orte_waende, tuer_setzen, tuer_unsicher)
from fengshui.modell import Oeffnung


def _raum_mit_klappe():
    r = demo_raum("schlafzimmer")
    # Zimmertür nicht im Bild (Person steht darin), dafür eine 1,1 m hohe Klappe an der rechten Wand
    r.oeffnungen = [o for o in r.oeffnungen if o.typ != "tuer"] + [
        Oeffnung("tuer", wand="rechts", von=1.2, breite=0.8, hoehe=1.1)]
    return r


# ---------------------------------------------------------------------- Klappe ≠ Zimmertür
def test_niedrige_tuer_ist_abstellraum_klappe_und_es_wird_gefragt():
    _, v, _ = demo_vermessung(raum=_raum_mit_klappe())
    raum = v.layout.raum
    klappen = [o for o in raum.oeffnungen if o.typ == "schranktuer"]
    assert klappen and klappen[0].wand == "rechts" and klappen[0].hoehe < 1.5
    assert all(o.wand != "rechts" for o in raum.zimmertueren)      # Klappe ist nicht der Eingang
    assert tuer_unsicher(v)                                          # → App fragt nach der Tür
    assert "Kniestock-Klappe" in tuer_frage_text(v)
    assert any("Abstellraum" in h for h in v.hinweise)


def test_normale_tuer_bleibt_zimmertuer():
    _, v, _ = demo_vermessung()
    assert [o.wand for o in v.layout.raum.zimmertueren] == ["rechts"]
    assert not [o for o in v.layout.raum.oeffnungen if o.typ == "schranktuer"]


# ---------------------------------------------------------------------- Fotostandort frei
def test_kamera_sperre_geometrie():
    _, v, _ = demo_vermessung()
    sp = kamera_sperre(v)
    kx, ky = v.kamera_pos
    bx, by = v.kamera_blick
    n = math.hypot(bx, by)
    bx, by = bx / n, by / n

    def box(cx, cy, s=0.3):
        return (cx - s, cy - s, cx + s, cy + s)
    assert sp(box(kx, ky), 0.4) == 1.0                                       # direkt am Standort: auch niedrig
    vorne = (kx + bx * (KAMERA_SICHT_NAH - 0.5), ky + by * (KAMERA_SICHT_NAH - 0.5))
    assert sp(box(*vorne, 0.2), 2.0) == 1.0                                  # hoher Schrank kurz vor der Kamera
    assert sp(box(*vorne, 0.2), KAMERA_HOCH - 0.3) == 0.0                    # niedriger Couchtisch dort: ok
    weit = (kx + bx * (KAMERA_SICHT_NAH + 1.5), ky + by * (KAMERA_SICHT_NAH + 1.5))
    assert sp(box(*weit, 0.2), 2.0) == 0.0                                   # weiter hinten: ok
    assert sp(box(*vorne, 0.2), 2.0, hoehen=(1.2, 1.9)) == 0.0               # Wandbild: egal


def _dachzimmer():
    from fengshui.modell import Raum
    return Raum("Dach", 3.0, 3.6, raumtyp="schlafzimmer", hoehe=2.5, oeffnungen=[
        Oeffnung("fenster", "oben", 0.9, 1.2, bruestung=0.9, hoehe=1.2),
        Oeffnung("tuer", "rechts", 1.62, 0.8, hoehe=1.1)])            # nur die Klappe ist im Bild


def _stoerer(v, e):
    sp = kamera_sperre(v)
    return [m.name for m in e.layout.moebel
            if not m.fest and not m.ist_wandobjekt and not m.ist_deckenobjekt
            and m.typ not in ("teppich", "tischleuchte") and sp(m.rechteck, m.hoehe) > 0]


def test_eingerichtetes_zimmer_laesst_fotostandort_frei():
    """Ohne Sperre stellt der Einrichter hier den Kleiderschrank vor die Kamera (wie beim Dachzimmer-Foto)."""
    _, v, _ = demo_vermessung(raum=_dachzimmer())
    kw = dict(iterationen=800, neustarts=2, ausgabe=False, sichtbar=v.sichtbar)
    ohne = einrichten(v.fuer_optimierer(), "natur", "mittel", None, blockiert=getattr(v, "blockiert", None), **kw)
    mit = einrichten(v.fuer_optimierer(), "natur", "mittel", None,
                     blockiert=mit_kamera_frei(v, getattr(v, "blockiert", None)), **kw)
    assert "Kleiderschrank" in _stoerer(v, ohne)                 # Problem ist nachgestellt …
    assert not _stoerer(v, mit)                                  # … und behoben
    assert mit.layout.nach_name("Bett") is not None and mit.layout.nach_name("Kleiderschrank") is not None


def test_ohne_kamera_bleibt_blockiert_unveraendert():
    class OhneKamera:
        kamera_pos = None
        kamera_blick = None
    f = lambda r, h=1.0, hoehen=None: 0.25                                   # noqa: E731
    assert mit_kamera_frei(OhneKamera(), f) is f


# ---------------------------------------------------------------------- Tür genauer angeben
def test_ich_stand_in_der_tuer_setzt_tuer_hinter_den_standort():
    _, v, _ = demo_vermessung()
    wand = tuer_setzen(v, "in_tuer")
    assert wand == tuer_orte_waende(v)["hinten"]
    t = v.layout.raum.zimmertueren
    assert len(t) == 1 and t[0].breite == TUER_BREITE
    pos = v.kamera_pos[0] if wand in ("unten", "oben") else v.kamera_pos[1]
    assert t[0].von <= pos <= t[0].bis or t[0].von == 0.0


@pytest.mark.parametrize("wo", ["links", "rechts", "hinten", "gegenueber"])
def test_abstand_zur_ecke_wird_genau_uebernommen(wo):
    _, v, _ = demo_vermessung()
    wand = tuer_setzen(v, wo, "nah", abstand=1.2)
    t = v.layout.raum.zimmertueren[0]
    L = v.layout.raum.wandlaenge(wand)
    ecke = tuer_ecke(v, wand, wo)
    abstand = t.von if ecke == 0.0 else L - t.bis
    assert abs(abstand - 1.2) < 0.011 and abs(t.breite - TUER_BREITE) < 1e-9
    assert v.layout.raum.fenster


def test_links_rechts_messen_ab_der_ecke_bei_der_kamera():
    _, v, _ = demo_vermessung()
    for wo in ("links", "rechts"):
        wand = tuer_orte_waende(v)[wo]
        kam = v.kamera_pos[0] if wand in ("unten", "oben") else v.kamera_pos[1]
        ecke = tuer_ecke(v, wand, wo)
        assert abs(kam - ecke) <= v.layout.raum.wandlaenge(wand) / 2


def test_negativer_abstand_wird_abgelehnt():
    _, v, _ = demo_vermessung()
    with pytest.raises(ValueError):
        tuer_setzen(v, "links", "nah", abstand=-1)


def test_konsolen_frage_mit_abstand():
    _, v, _ = demo_vermessung()
    antworten = iter(["2", "1", "1,5"])
    assert frage_tuer_konsole(v, ask=lambda _: next(antworten)) == ("links", "nah", 1.5)
    assert frage_tuer_konsole(v, ask=lambda _: "0") == ("in_tuer", "nah", 0.0)
    assert frage_tuer_konsole(v, ask=lambda _: "") == ("auto", "nah", 0.0)


def test_app_bietet_standort_und_tuer_tippen_an():
    """Seit der Oberfläche vom Dezember: Tür antippen oder „ich stand in der Tür“ statt Wand + Abstand eintippen."""
    pytest.importorskip("gradio")
    import app
    knoepfe = {str(getattr(b, "value", "")) for b in app.seite().blocks.values()}
    assert any("Ich stand beim Foto in der Tür" in k for k in knoepfe)
    assert "Grundriss" in app.TUER_HINWEIS and "hinter dir" in app.TUER_HINWEIS
