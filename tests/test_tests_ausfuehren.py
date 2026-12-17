"""tests_ausfuehren.py (PyCharm → Run) findet jede Testdatei selbst (Review Dez. 2026: 27 von 50 fehlten, weil sie
von Hand eingetragen werden mussten) und reicht ohne pytest nur Tests ohne Fixtures durch."""
import glob
import os

import pytest

import tests_ausfuehren as ta


def test_findet_jede_testdatei():
    hier = os.path.dirname(os.path.abspath(__file__))
    alle = sorted(os.path.splitext(os.path.basename(p))[0] for p in glob.glob(os.path.join(hier, "test_*.py")))
    assert ta.testmodule() == alle
    assert "test_tests_ausfuehren" in alle


def test_ohne_pfad_nur_der_testordner():
    assert ta.pytest_argumente([]) == ["tests", "-q"]
    assert ta.pytest_argumente(["-k", "bett"]) == ["tests", "-k", "bett", "-q"]
    assert ta.pytest_argumente(["tests/test_regeln.py", "-v"]) == ["tests/test_regeln.py", "-v"]
    assert ta.pytest_argumente(["tests/test_regeln.py::test_x"])[0] == "tests/test_regeln.py::test_x"


def _ohne():
    pass


def _fixture(tmp_path):
    pass


@pytest.mark.parametrize("a", [1, pytest.param(2), (3, 4)])
def _einer(a):
    pass


@pytest.mark.parametrize("a, b", [(1, 2), (3, 4)])
def _zwei(a, b):
    pass


@pytest.mark.parametrize("a", [1])
def _mit_fixture(a, monkeypatch):
    pass


def test_aufrufe_ohne_pytest():
    assert ta._aufrufe(_ohne) == [()]
    assert ta._aufrufe(_fixture) == [], "braucht pytest – wird übersprungen, nicht falsch aufgerufen"
    assert ta._aufrufe(_einer) == [(1,), (2,), ((3, 4),)]
    assert ta._aufrufe(_zwei) == [(1, 2), (3, 4)]
    assert ta._aufrufe(_mit_fixture) == []
