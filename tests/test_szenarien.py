"""Schnelle Auswahl der Szenarien aus fengshui/szenarien.py (alle: python szenarien_pruefen.py)."""
import tempfile

from fengshui.szenarien import SCHNELL, SZENARIEN, pruefe


def _pruefe(name):
    sz = next(s for s in SZENARIEN if s.name == name)
    p = pruefe(sz, tempfile.mkdtemp(), schnell=True)
    assert p.ok, f"{name}: " + "; ".join(p.probleme)


def test_szenario_standard():
    _pruefe("Standard")


def test_szenario_balkon_und_pfosten():
    _pruefe("Balkon+Pfosten")


def test_szenario_kamin_im_wohnzimmer():
    _pruefe("Kamin mittig")


def test_szenario_tuer_nicht_erkannt():
    _pruefe("Tür nicht erkannt, hinter mir")


def test_schnelle_auswahl_existiert():
    assert set(SCHNELL) <= {s.name for s in SZENARIEN}
