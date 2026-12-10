"""Foto-Vermessung (Geometrie) mit synthetischen Räumen exakt bekannter Maße – ohne Modelle/Downloads."""
import os
import tempfile

import pytest

from fengshui.engine import Opening
from fengshui.engine.assistant import analyse_photos, render_options, run
from fengshui.engine.vision import measure_pointmap, synthetic_view

OPS = [Opening("door", "left", 0.3, 0.9, height=2.0), Opening("window", "top", 1.0, 1.2, sill_height=0.9, height=1.3)]


def messen(**kw):
    pts, lab = synthetic_view(3.4, 4.0, openings=OPS, **kw)
    return measure_pointmap(pts, lab)


def test_ganzer_raum_von_der_tuerseite():
    m = messen(cam_xy=(1.7, 0.3))
    assert m.flags.width_known and m.width == pytest.approx(3.4, abs=0.05)
    assert not m.flags.depth_known and m.depth == pytest.approx(3.7, abs=0.05)     # Wand hinter der Kamera fehlt
    assert m.camera_height == pytest.approx(1.4, abs=0.03)
    win = [o for o in m.openings if o.is_window][0]
    assert win.wall == "top" and win.offset == pytest.approx(1.0, abs=0.1) and win.width == pytest.approx(1.2, abs=0.1)
    assert win.sill_height == pytest.approx(0.9, abs=0.06)
    assert not m.flags.partial_view and m.flags.unknown_dimensions


def test_tuer_ausserhalb_des_bildes_wird_als_fehlend_gemeldet():
    assert messen(cam_xy=(1.7, 0.3)).flags.missing_door


def test_sichtbare_tuer_wird_gefunden():
    ops = [Opening("door", "top", 2.2, 0.9, height=2.0)]
    pts, lab = synthetic_view(3.4, 4.0, openings=ops, cam_xy=(1.7, 0.3))
    m = measure_pointmap(pts, lab)
    d = [o for o in m.openings if o.is_door][0]
    assert d.wall == "top" and d.offset == pytest.approx(2.2, abs=0.1) and not m.flags.missing_door


def test_teilansicht_wird_erkannt():
    m = messen(cam_xy=(1.7, 2.6), hfov_deg=60, pitch_deg=-35)
    assert m.flags.partial_view and len(m.walls) < 3


def test_robust_gegen_tiefenrauschen():
    m = messen(cam_xy=(1.7, 0.3), noise=0.02)
    assert m.width == pytest.approx(3.4, abs=0.1)


def test_zwei_fotos_aus_gegenueberliegenden_ecken_loesen_alles():
    v = {"a": dict(cam_xy=(1.7, 0.3), hfov_deg=80), "b": dict(cam_xy=(1.7, 3.7), yaw_deg=180, hfov_deg=90)}
    room, flags, _ = analyse_photos(["a", "b"], "schlafzimmer", measure=lambda p: messen(**v[p]))
    assert room.width == pytest.approx(3.4, abs=0.05) and room.depth == pytest.approx(4.0, abs=0.2)
    door = room.main_door
    assert door is not None and door.wall == "left" and door.offset == pytest.approx(0.3, abs=0.15)
    assert not (flags.missing_door or flags.unknown_dimensions or flags.partial_view)


def test_ein_foto_fragen_dann_plan_und_bilder():
    room, flags, _ = analyse_photos(["a"], "schlafzimmer", measure=lambda p: messen(cam_xy=(1.7, 0.3)))
    out = run(room, flags)
    assert out.questions and len(out.scenarios) == 3
    pytest.importorskip("matplotlib")
    with tempfile.TemporaryDirectory() as d:
        files = render_options(out, d, "t")
        assert len(files) == 4 and all(os.path.getsize(f) > 1000 for f in files)
    out2 = run(room, flags, answers={"door": "links", "door_pos": "nah bei mir", "behind": "direkt an der Wand (unter 0,5 m)"})
    assert out2.plan is not None and out2.plan.feasible
