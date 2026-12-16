"""Ein echtes Zimmer mit bemaßtem Grundriss: Misst die App es noch richtig? Foto privat (daten/privat/, nicht im Repo).
Läuft nur auf Wunsch (lädt alle KI-Modelle, 1–3 Minuten):  FENGSHUI_ECHTE_FOTOS=1 python -m pytest tests/test_echtes_zimmer.py"""
import os

import pytest

FOTO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "daten", "privat", "studio.jpg")
FENSTERWAND, ANDERE_SEITE, GLAS, WAND_DANEBEN = 4.10, 3.40, 2.40, 1.70      # m, aus dem Plan

pytestmark = pytest.mark.skipif(os.environ.get("FENGSHUI_ECHTE_FOTOS") != "1" or not os.path.exists(FOTO),
                                reason="privates Foto fehlt oder FENGSHUI_ECHTE_FOTOS=1 nicht gesetzt")


def test_studio_wird_richtig_gemessen(monkeypatch):
    from fengshui import foto3d
    monkeypatch.setenv("FENGSHUI_TIEFE", "moge2")
    v, _, _ = foto3d.zimmer_aus_foto(FOTO, "schlafzimmer")
    assert "MoGe-2" in v.protokoll.modelle["Tiefe"] and "statt" not in v.protokoll.modelle["Tiefe"]
    raum = v.layout.raum
    tuer = next(o for o in raum.oeffnungen if o.typ == "balkontuer")
    quer = tuer.wand in ("links", "rechts")
    fensterwand, andere = (raum.tiefe, raum.breite) if quer else (raum.breite, raum.tiefe)
    assert fensterwand == pytest.approx(FENSTERWAND, rel=0.08)
    assert andere == pytest.approx(ANDERE_SEITE, rel=0.15)                  # Wand hinter der Kamera nur geschätzt
    assert tuer.breite == pytest.approx(GLAS, abs=0.2)
    assert min(tuer.von, fensterwand - tuer.von - tuer.breite) < 0.3        # Glas beginnt in der Ecke beim Sofa
    typen = [m.typ for m in v.layout.moebel]
    assert {"bett", "sofa", "schreibtisch"} <= set(typen)
    assert "schrank" not in typen, "Holzkiste auf dem Balkon (hinter der Scheibe)"
