"""Rechentempo: Schnell-Modus für Rechner ohne Grafikkarte, Arbeitsgröße des Fotos, Stoppuhr je Schritt."""
import os
import tempfile

import numpy as np
import pytest
from PIL import Image

from fengshui import foto, foto3d, segment, tempo


@pytest.fixture
def modus():
    """tempo.setzen(...) im Test, danach wieder wie vorher (conftest: genau)."""
    alt = tempo._modus
    yield tempo.setzen
    tempo._modus = alt


def _foto(ordner, B, H, f35=None, drehung=None):
    exif = Image.Exif()
    if f35:
        exif[41989] = f35
    if drehung:
        exif[274] = drehung
    pfad = os.path.join(ordner, f"foto_{B}x{H}.jpg")
    Image.new("RGB", (B, H), (180, 170, 160)).save(pfad, exif=exif)
    return pfad


def test_automatisch_schnell_ohne_grafikkarte(monkeypatch, modus):
    monkeypatch.delenv("FENGSHUI_TEMPO", raising=False)
    monkeypatch.setattr(tempo, "_gpu", lambda: False)
    modus(None)
    assert tempo.modus() == "schnell" and "Schnell-Modus (automatisch" in tempo.beschreibung()
    monkeypatch.setattr(tempo, "_gpu", lambda: True)
    modus(None)
    assert tempo.modus() == "genau"
    monkeypatch.setenv("FENGSHUI_TEMPO", "schnell")
    modus(None)
    assert tempo.modus() == "schnell" and "von dir gewählt" in tempo.beschreibung()
    with pytest.raises(ValueError):
        modus("turbo")


def test_foto_wird_auf_arbeitsgroesse_verkleinert_und_brennweite_passt(modus):
    with tempfile.TemporaryDirectory() as d:
        pfad = _foto(d, 4032, 3024, f35=26)
        for m, lang in (("schnell", 1280), ("genau", 2048)):
            modus(m)
            kam, rgb = foto3d.kamera_aus_foto(pfad)
            assert max(rgb.shape[:2]) == lang and (kam.breite, kam.hoehe) == (rgb.shape[1], rgb.shape[0])
            assert kam.fx / lang == pytest.approx(26 / 36) and kam.bildwinkel_bekannt
            assert rgb.shape[1] / rgb.shape[0] == pytest.approx(4 / 3, abs=0.01)
        klein = _foto(d, 800, 600)
        kam, rgb = foto3d.kamera_aus_foto(klein)
        assert rgb.shape[:2] == (600, 800), "kleine Fotos bleiben, wie sie sind"


def test_tipp_ins_foto_wird_umgerechnet(modus):
    """Die App bekommt Pixel im Originalfoto, die Vermessung rechnet im verkleinerten Bild."""
    modus("schnell")
    with tempfile.TemporaryDirectory() as d:
        pfad = _foto(d, 4032, 3024)
        kam, _ = foto3d.kamera_aus_foto(pfad)

        class V:
            kamera = kam
        assert foto3d.foto_zu_arbeitsbild(V, pfad, 4032, 1512) == pytest.approx((1280, 480))
        hoch = _foto(d, 4032, 3024, drehung=6)            # Handy hochkant: EXIF dreht das Bild
        assert foto3d.foto_groesse(hoch) == (3024, 4032)
        assert foto3d.foto_zu_arbeitsbild(object(), pfad, 10, 20) == (10, 20)


def test_schnell_rechnet_yoloe_zweimal_statt_viermal(monkeypatch, modus):
    laeufe = []
    monkeypatch.setattr(foto, "_yolo_laden", lambda m: (None, {}))
    monkeypatch.setattr(foto, "_lauf", lambda m, z, rgb, g, sp, conf: laeufe.append((g, sp)) or [])
    with tempfile.TemporaryDirectory() as d:
        pfad = _foto(d, 640, 480)
        for m, erwartet in (("schnell", [(640, False), (640, True)]), ("genau", list(foto.VARIANTEN))):
            modus(m)
            laeufe.clear()
            foto._erkenne_mit(pfad, "yoloe-26x-seg.pt", 0.2)
            assert laeufe == erwartet, m
        laeufe.clear()
        foto._erkenne_mit(pfad, "yoloe-11s-seg.pt", 0.4, foto.VARIANTEN_SCHNELL)
        assert laeufe == [(640, False)], "ausdrücklich gewünschte Läufe bleiben"


def test_schnell_ueberspringt_aufraeumen_und_misst_die_zeit(monkeypatch, modus, capsys):
    from fengshui.demo_zimmer import demo_raum, leeres_zimmer
    rgb, tiefe, kam, erk, _ = leeres_zimmer(demo_raum("schlafzimmer"))
    monkeypatch.setattr(foto, "erkenne", lambda *a, **k: (list(erk), (rgb.shape[1], rgb.shape[0])))
    monkeypatch.setattr(segment, "segmentiere", lambda *a, **k: None)
    monkeypatch.setattr(foto3d, "schaetze_tiefe", lambda *a, **k: tiefe)

    def nicht_erlaubt(*a, **k):
        raise AssertionError("Aufräumen (LaMa) läuft im Schnell-Modus nicht")
    monkeypatch.setattr(foto, "aufgeraeumt_erkennen", nicht_erlaubt)
    modus("schnell")
    with tempfile.TemporaryDirectory() as d:
        pfad = os.path.join(d, "zimmer.jpg")
        Image.fromarray(rgb).save(pfad)
        v, _, _ = foto3d._auswerten(pfad, rgb, pfad, kam, "schlafzimmer", None, 0.2, True, False, None, None, None,
                                    True, None)
    m = v.protokoll.modelle
    assert "übersprungen (Schnell-Modus)" in m["Aufräumen (LaMa)"]
    assert m["Rechenzeit"].startswith("ok: ") and "(schnell)" in m["Rechenzeit"] and "Geometrie" in m["Rechenzeit"]
    assert "Rechenzeit" in v.protokoll.text()
    assert "⏱ Foto ausgewertet in" in capsys.readouterr().out
    assert v.layout.raum.breite > 2


def test_stoppuhr():
    uhr = tempo.Stoppuhr()
    with uhr("A"):
        pass
    with uhr("A"):
        pass
    with uhr("B"):
        sum(range(10000))
    assert set(uhr.zeiten) == {"A", "B"} and " s (" in uhr.text()
