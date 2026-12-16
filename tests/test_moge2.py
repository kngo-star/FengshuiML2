"""MoGe-2 als Tiefenmodell: Auswahl, Bildwinkel, Ersatz bei Ausfall – ohne die 419 MB Gewichte."""
import importlib
import math

import numpy as np
import pytest

from fengshui import foto3d, tempo

pytest.importorskip("torch")
RGB = np.zeros((300, 400, 3), np.uint8)


@pytest.fixture(autouse=True)
def sauber(monkeypatch):
    monkeypatch.delenv("FENGSHUI_TIEFE", raising=False)
    monkeypatch.setattr(foto3d, "_MOGE", {})
    yield
    tempo.setzen(None)


def _kam(B=400, H=300, fov=70, bekannt=False):
    f = max(B, H) / 2 / math.tan(math.radians(fov) / 2)
    return foto3d.Kamera(f, f, B / 2, H / 2, B, H, bildwinkel_bekannt=bekannt)


def test_auswahl_nach_tempo_und_umgebungsvariable(monkeypatch):
    tempo.setzen("genau")
    assert foto3d.tiefenmodell() == "moge2"
    tempo.setzen("schnell")
    assert foto3d.tiefenmodell() == "da2"
    monkeypatch.setenv("FENGSHUI_TIEFE", "moge2")
    assert foto3d.tiefenmodell() == "moge2"


def test_bildwinkel_bekannt_wird_benutzt_sonst_geschaetzt(monkeypatch):
    tempo.setzen("genau")
    gesehen = []

    def falsch(rgb, fov_x=None):
        gesehen.append(fov_x)
        return np.full(rgb.shape[:2], 2.0, np.float32), fov_x or 90.0
    monkeypatch.setattr(foto3d, "moge_tiefe", falsch)
    k = _kam(fov=60, bekannt=True)
    foto3d.schaetze_tiefe(RGB, kam=k)
    assert gesehen[-1] == pytest.approx(60) and k.geschaetzt is None
    k = _kam()
    foto3d.schaetze_tiefe(RGB, kam=k)
    assert gesehen[-1] is None and k.geschaetzt == pytest.approx(90) and "MoGe" in k.tiefe_status
    hoch = _kam(300, 400)                                       # Hochformat: Winkel gilt für die lange Seite
    foto3d.schaetze_tiefe(RGB.transpose(1, 0, 2), kam=hoch)
    assert hoch.geschaetzt == pytest.approx(math.degrees(2 * math.atan(4 / 3)))


def test_ausfall_nimmt_depth_anything_und_sagt_es(monkeypatch):
    import torch
    tempo.setzen("genau")
    versuche = []

    def kaputt(*a, **k):
        versuche.append(1)
        raise OSError("kein Internet")

    class Proc:
        def __call__(self, **k):
            return self

        def to(self, g):
            return {}
    netz = type("N", (), {"__call__": lambda s, **k: type("O", (), {"predicted_depth": torch.full((1, 30, 40), 2.0)})()})()
    monkeypatch.setattr(foto3d, "moge_tiefe", kaputt)
    monkeypatch.setattr(foto3d, "_tiefennetz", lambda m: (Proc(), netz, "cpu"))
    for _ in range(2):
        k = _kam()
        t = foto3d.schaetze_tiefe(RGB, kam=k)
    assert t.shape == (300, 400) and t[0, 0] == pytest.approx(2.0 * foto3d.TIEFE_EICHUNG)
    assert "statt MoGe-2" in k.tiefe_status and "kein Internet" in k.tiefe_status and k.geschaetzt is None
    assert len(versuche) == 1, "nicht bei jedem Foto neu versuchen"


def test_uebernommener_code_laedt_ohne_zusatzpakete():
    m = importlib.import_module("fengshui.fremd.moge2")
    assert hasattr(m.MoGeModel, "infer")
