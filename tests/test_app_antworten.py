"""Antworten in der App passen zusammen (Review Dez. 2026): Möbelliste und zweites Foto, Raumform und Zimmer-Option,
Zimmer-Option und angetippte Tür. Läuft ohne gradio (tests/gradio_ersatz.py) und ohne KI-Modelle."""
import os

import numpy as np
import pytest
from PIL import Image

from fengshui import foto, foto3d, segment
from fengshui import rueckfragen as rf
from fengshui.demo_zimmer import demo_vermessung
from fengshui.foto import Erkennung, box_schluessel
from tests.gradio_ersatz import app_ohne_gradio

BETT = (300, 500, 800, 850)


@pytest.fixture
def modelle(monkeypatch):
    """Ersatz für YOLOE, SegFormer und die Tiefe (wie in test_app_ablauf): leeres Demo-Zimmer mit einem Bett."""
    rgb, v, _ = demo_vermessung()
    monkeypatch.setattr(foto, "erkenne", lambda *a, **k: ([Erkennung("bett", "bed", 0.9, BETT)], (rgb.shape[1], rgb.shape[0])))
    monkeypatch.setattr(foto, "aufgeraeumt_erkennen", lambda *a, **k: [])
    monkeypatch.setattr(foto, "modell_status", lambda *a, **k: "ok")
    monkeypatch.setattr(segment, "segmentiere", lambda bild, *a, **k: None if k.get("aus") else np.zeros(bild.shape[:2], np.uint8))
    monkeypatch.setattr(foto3d, "schaetze_tiefe", lambda bild, *a, kam=None, **k: np.array(v.tiefe, np.float32))
    foto3d._KI.clear()
    yield rgb, v
    foto3d._KI.clear()


def _fotos(tmp_path, rgb):
    a, b = os.path.join(str(tmp_path), "foto1.png"), os.path.join(str(tmp_path), "foto2.png")
    Image.fromarray(rgb).save(a)
    Image.fromarray(np.roll(rgb, 3, axis=1)).save(b)
    return a, b


# ------------------------------------------------------------------------------------------ Möbelliste + zweites Foto
def test_moebelliste_gilt_auch_mit_zweitem_foto(modelle, tmp_path):
    """„Bett“ in der Liste auf „weg“ gestellt: Auch mit zweitem Foto ist es im Ergebnis weg (vorher wurde die Liste
    bei zwei Fotos übergangen) – und es kommt nicht über Foto 2 zurück."""
    from fengshui.zwei_fotos import zimmer_aus_zwei_fotos
    rgb, v = modelle
    a, b = _fotos(tmp_path, rgb)
    grad = float(np.degrees(2 * np.arctan(max(rgb.shape[:2]) / 2 / v.kamera.fx)))
    mit, _, _ = zimmer_aus_zwei_fotos(a, b, "schlafzimmer", kamera_in_ecke=True, fov_grad=grad)
    assert any(m.typ == "bett" for m in mit.layout.moebel)
    ohne, _, _ = zimmer_aus_zwei_fotos(a, b, "schlafzimmer", kamera_in_ecke=True, fov_grad=grad,
                                       korrekturen={box_schluessel(Erkennung("bett", "bed", 0.9, BETT)): "weg"})
    assert not any(m.typ == "bett" for m in ohne.layout.moebel)


def test_app_gibt_die_moebelliste_bei_zwei_fotos_weiter(tmp_path, monkeypatch):
    import fengshui.zwei_fotos as zf
    rgb, v, _ = demo_vermessung()
    a, b = _fotos(tmp_path, rgb)
    gesehen = {}

    def zwei(p1, p2, raumtyp, **kw):
        gesehen.update(kw)
        return v, [], None
    monkeypatch.setattr(zf, "zimmer_aus_zwei_fotos", zwei)
    with app_ohne_gradio() as (app, _):
        app._VERMESSUNGEN.clear()
        app._vermessung(a, "schlafzimmer", 0, 0, b, korrekturen={"1,2,3,4": "weg"})
    assert gesehen.get("korrekturen") == {"1,2,3,4": "weg"}


def test_moebelliste_nimmt_dieselbe_vermessung_wie_der_grundriss(tmp_path, monkeypatch):
    """Die nummerierte Liste ② und die Fenster-Frage kommen aus derselben Vermessung wie Grundriss und Ergebnis – mit
    zweitem Foto also aus beiden Fotos (zeigt erst Foto 2 das Fenster, wird nicht danach gefragt)."""
    rgb, _, _ = demo_vermessung()
    a, b = _fotos(tmp_path, rgb)
    with app_ohne_gradio() as (app, gr):
        aufrufe = []

        def vermessung(*args, **kw):
            aufrufe.append(args)
            raise RuntimeError("nur mitschreiben")
        monkeypatch.setattr(app, "_vermessung_erk", vermessung)
        app.moebel_vorbereiten(a, "schlafzimmer", 0, 0, "einrichten", b)
        assert aufrufe and aufrufe[0][5] == b
        app.seite()
        gegen = next(ein[4] for _, fn, ein, _, _ in gr.EREIGNISSE if fn is app.raumform_vorbereiten)
        liste = [ein for _, fn, ein, _, _ in gr.EREIGNISSE
                 if fn is not None and "moebel_vorbereiten" in fn.__code__.co_names and len(ein) == 5]
        assert liste and all(ein[4] is gegen for ein in liste), "Einrichten: Möbelliste bekommt das zweite Foto"


# ------------------------------------------------------------------------------------------ Raumform, Option, Tür-Tipp
def _l_form(v):
    r = v.layout.raum
    B, T = r.breite, r.tiefe
    return {"id": "ecke", "titel": "L-Form", "umriss": [(0.0, 0.0), (B, 0.0), (B, T - 1.0), (B - 1.0, T - 1.0), (B - 1.0, T), (0.0, T)]}


def test_raumform_bleibt_nach_zimmer_option():
    """Einrichten: erst die angetippte Raumform, dann die Option „Wand weiter weg“ – die L-Form darf nicht verschwinden."""
    from fengshui.raumform_wahl import anwenden as raumform_anwenden
    _, v, _ = demo_vermessung()
    raumform_anwenden(v, _l_form(v))
    option = {"titel": "Option B", "stelle": {"wand": "rechts", "anteil": 0.3}, "breite": 0.9, "wand": "links", "um": 0.6}
    with app_ohne_gradio() as (app, _):
        assert app._antworten_uebernehmen(v, option, None) is None
    assert len(v.layout.raum.umriss) == 6 and max(p[0] for p in v.layout.raum.umriss) == pytest.approx(v.layout.raum.breite)


def test_tuer_tipp_nach_option_behaelt_die_raumgroesse():
    _, v, _ = demo_vermessung()
    B = v.layout.raum.breite
    option = {"titel": "Option B", "stelle": {"wand": "rechts", "anteil": 0.3}, "breite": 0.9, "wand": "links", "um": 0.6}
    tipp = {"wand": "oben", "mitte": 1.0, "anteil": round(1.0 / B, 4), "quelle": "grundriss"}
    with app_ohne_gradio() as (app, _):
        stelle = app._antworten_uebernehmen(v, option, tipp)
    assert v.layout.raum.breite == pytest.approx(B + 0.6, abs=0.01)
    assert stelle["wand"] == "oben" and stelle["mitte"] == pytest.approx(1.6)
    assert any("selbst angetippt" in h for h in v.hinweise)


def test_auswahltext_sagt_was_ein_tuer_tipp_danach_bewirkt():
    optionen = [{"titel": "Option A: Tür rechts"}]
    with app_ohne_gradio() as (app, gr):
        _, text, stelle = app.option_gewaehlt(optionen, "Frage", gr.SelectData(0))
    assert "Raumgröße der Option bleibt" in text["value"] and stelle is None


def test_umriss_dehnen_laesst_nischen_stehen():
    u = [(0, 0), (4, 0), (4, 2), (3, 2), (3, 3), (0, 3)]
    assert rf._umriss_dehnen(u, 0, 4, 4.5) == [(0, 0), (4.5, 0), (4.5, 2), (3, 2), (3, 3), (0, 3)]
    assert rf._umriss_dehnen([], 0, 4, 4.5) == []
