"""Läuft das Projekt auch bei anderen, die nur das Repo klonen?"""
import json
import os
import re
from types import SimpleNamespace

import pytest

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _lies(name):
    with open(os.path.join(HIER, name), encoding="utf-8") as f:
        return f.read()


def test_clip_steht_in_requirements():
    """Ohne CLIP lädt YOLOE keine Textbegriffe: Die App wich still auf yolo11n aus und fand keine Schränke."""
    assert re.search(r"^clip @ git\+https://github\.com/ultralytics/CLIP", _lies("requirements.txt"), re.M)


def test_fehlendes_modell_ist_in_der_app_sichtbar():
    pytest.importorskip("gradio")
    import app
    from fengshui.diagnose import Protokoll
    ok = SimpleNamespace(protokoll=Protokoll(modelle={"Möbel (YOLOE)": "ok: x"}))
    weg = SimpleNamespace(protokoll=Protokoll(modelle={"Möbel (YOLOE)": "AUSFALL: x, Ersatz yolo11n.pt"}))
    assert app.ausfall_text(ok) == "" == app.ausfall_text(SimpleNamespace())
    assert "yolo11n.pt" in app.ausfall_text(weg) and "requirements.txt" in app.ausfall_text(weg)


def test_colab_notebook_startet_die_app_mit_link():
    zellen = json.loads(_lies("app_colab.ipynb"))["cells"]
    code = "\n".join("".join(z["source"]) for z in zellen if z["cell_type"] == "code")
    assert "requirements.txt" in code and "FENGSHUI_TEILEN=1 python app.py" in code
    assert 'environ.get("FENGSHUI_TEILEN")' in _lies("app.py")
