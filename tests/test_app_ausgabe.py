"""Ausgabeordner der App (Review Dez. 2026): Jeder Klick bekommt einen eigenen Ordner, auch in derselben Sekunde, und
alte Ergebnisse – mit Kopien der Fotos – werden beim Start gelöscht. Läuft ohne gradio (tests/gradio_ersatz.py)."""
import os
import time

from tests.gradio_ersatz import app_ohne_gradio


def test_zwei_klicks_in_derselben_sekunde_bekommen_eigene_ordner(tmp_path, monkeypatch):
    with app_ohne_gradio() as (app, _):
        monkeypatch.setattr(app, "AUSGANG", str(tmp_path / "app"))
        monkeypatch.setattr(app.time, "strftime", lambda *a: "20261217-120000")
        a, b, c = app._ordner(), app._ordner(), app._ordner()
    assert len({a, b, c}) == 3
    assert [os.path.basename(p) for p in (a, b, c)] == ["20261217-120000", "20261217-120000-2", "20261217-120000-3"]


def test_alte_ergebnisse_werden_geloescht_anderes_bleibt(tmp_path, monkeypatch):
    ausgang = tmp_path / "app"
    jetzt = time.mktime(time.strptime("20261217-120000", "%Y%m%d-%H%M%S"))
    alt = ["20261201-080000", "20261201-080000-2", "20261209-115959"]
    neu = ["20261211-120001", "20261217-110000"]
    fremd = ["meine_bilder", "20261201"]
    for name in alt + neu + fremd:
        (ausgang / name).mkdir(parents=True)
        (ausgang / name / "foto.jpg").write_bytes(b"x")
    (ausgang / "20261101-080000.txt").write_text("Datei, kein Ordner")
    with app_ohne_gradio() as (app, _):
        monkeypatch.setattr(app, "AUSGANG", str(ausgang))
        assert app.alte_ergebnisse_loeschen(7, jetzt=jetzt) == 3
        assert app.alte_ergebnisse_loeschen(7, jetzt=jetzt) == 0
    uebrig = sorted(os.listdir(ausgang))
    assert uebrig == sorted(neu + fremd + ["20261101-080000.txt"])


def test_ohne_ausgabeordner_kein_fehler(tmp_path, monkeypatch):
    with app_ohne_gradio() as (app, _):
        monkeypatch.setattr(app, "AUSGANG", str(tmp_path / "gibt_es_nicht"))
        assert app.alte_ergebnisse_loeschen() == 0
