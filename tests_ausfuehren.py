"""
Alle Tests ausführen – prüft, ob Regeln, Vermessung, Planer und App-Abläufe richtig programmiert sind.

In PyCharm: Rechtsklick auf tests_ausfuehren.py -> Run 'tests_ausfuehren'   (alle Tests, etwa 10 Minuten)
Im Terminal:
    python tests_ausfuehren.py                          alle Tests
    python tests_ausfuehren.py tests/test_regeln.py     nur eine Datei
    python tests_ausfuehren.py -k bett                  nur Tests mit „bett“ im Namen

Neue Testdateien (tests/test_*.py) werden automatisch gefunden – hier muss nichts eingetragen werden.
Mit pytest (steht in requirements.txt) laufen alle Tests. Ohne pytest laufen nur die Tests, die keine pytest-Hilfen
(z. B. tmp_path, monkeypatch) brauchen; die übrigen werden als übersprungen gemeldet.
"""
import glob
import importlib
import inspect
import os
import sys
import time
import traceback

# Projektordner zum Suchpfad hinzufügen – so laufen die Tests auch, wenn man sie
# aus einem anderen Ordner startet (z. B. `python ../FengshuiML2/tests_ausfuehren.py`).
PROJEKT = os.path.dirname(os.path.abspath(__file__))
if PROJEKT not in sys.path:
    sys.path.insert(0, PROJEKT)
os.chdir(PROJEKT)                                   # Tests lesen Dateien wie produkte.json relativ zum Projekt
os.environ.setdefault("FENGSHUI_TEMPO", "genau")      # überall gleich rechnen (siehe tests/conftest.py)


def testmodule() -> list[str]:
    """Alle Testdateien im Ordner tests/ (Modulnamen, sortiert)."""
    return sorted(os.path.splitext(os.path.basename(p))[0]
                  for p in glob.glob(os.path.join(PROJEKT, "tests", "test_*.py")))


def pytest_argumente(argumente: list[str]) -> list[str]:
    """Ohne eigene Datei- oder Ordnerangabe: den Ordner tests/ (nicht das ganze Projekt mit fremdem Code)."""
    argumente = list(argumente)
    if not any(os.path.exists(a.split("::")[0]) for a in argumente if not a.startswith("-")):
        argumente.insert(0, "tests")
    if not any(a in ("-v", "-vv", "-q", "-qq") for a in argumente):
        argumente.append("-q")
    return argumente


def _aufrufe(f) -> list[tuple]:
    """Argumentlisten, mit denen ein Test ohne pytest laufen kann: [()] ohne Parameter, aufgefächerte
    parametrize-Werte – oder [] wenn er Fixtures wie tmp_path braucht."""
    parameter = [n for n, p in inspect.signature(f).parameters.items() if p.default is inspect.Parameter.empty]
    marks = [m for m in getattr(f, "pytestmark", []) if m.name == "parametrize"]
    if not parameter:
        return [()]
    if len(marks) != 1:
        return []
    namen = [n.strip() for n in marks[0].args[0].split(",")] if isinstance(marks[0].args[0], str) \
        else list(marks[0].args[0])
    if sorted(namen) != sorted(parameter):
        return []                                  # braucht zusätzlich Fixtures
    werte = [getattr(w, "values", w) for w in marks[0].args[1]]     # pytest.param(...) auspacken
    return [tuple(w) if len(namen) > 1 else (w[0] if isinstance(w, tuple) and len(w) == 1 else w,) for w in werte]


def ohne_pytest() -> int:
    """Notbetrieb ohne pytest: jede Testdatei laden und alle Tests ausführen, die ohne pytest-Hilfen laufen."""
    tests, uebersprungen = [], []
    for name in testmodule():
        try:
            modul = importlib.import_module(f"tests.{name}")
        except Exception as e:                     # noqa: BLE001 – z. B. pytest oder gradio fehlt
            uebersprungen.append(f"{name} ({type(e).__name__}: {e})")
            continue
        for n, f in vars(modul).items():
            if not (n.startswith("test_") and inspect.isfunction(f)):
                continue
            aufrufe = _aufrufe(f)
            if not aufrufe:
                uebersprungen.append(f"{name}::{n} (braucht pytest)")
            for args in aufrufe:
                titel = n if not args else f"{n}[{args[0] if not callable(args[0]) else '…'}]"
                tests.append((titel, f, args))
    ok, fehler = 0, []
    start = time.time()
    for titel, f, args in tests:
        lesbar = titel[5:].replace("_", " ")
        try:
            f(*args)
            ok += 1
            print(f"  ✓ {lesbar}")
        except Exception as e:                     # noqa: BLE001 – jeden Fehler melden
            fehler.append((titel, e))
            print(f"  ✗ {lesbar}\n      {type(e).__name__}: {e}")
    print()
    print(f"{ok} von {len(tests)} Tests bestanden ({time.time() - start:.0f} s).")
    if uebersprungen:
        print(f"{len(uebersprungen)} übersprungen – für alle Tests: pip install pytest")
    if fehler:
        print("\nDetails zum ersten Fehler:")
        traceback.print_exception(fehler[0][1])
        return 1
    return 0


def main(argumente: list[str] | None = None) -> int:
    argumente = sys.argv[1:] if argumente is None else argumente
    try:
        import pytest
    except ImportError:
        print("pytest ist nicht installiert – führe nur die Tests aus, die ohne pytest laufen.\n")
        return ohne_pytest()
    return int(pytest.main(pytest_argumente(argumente)))


if __name__ == "__main__":
    raise SystemExit(main())
