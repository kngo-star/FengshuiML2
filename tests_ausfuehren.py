"""
Alle Tests ausführen – prüft, ob die Regeln richtig programmiert sind.

In PyCharm: Rechtsklick auf tests_ausfuehren.py -> Run 'tests_ausfuehren'
(Kein zusätzliches Paket nötig. Wer pytest installiert hat, kann auch `python -m pytest tests` nutzen.)
"""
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

from tests import (test_alt_h10_fenster, test_buchbeispiele, test_einrichten, test_einrichtungsregeln,  # noqa: E402
                   test_engine_konfig, test_engine_planer, test_engine_regeln, test_engine_unsicherheit,
                   test_engine_vision, test_foto_diagnose, test_regelplan, test_regeln, test_segformer_tueren,
                   test_studie, test_szenarien, test_tuer_tippen, test_viewer3d, test_grundriss_korrektur,
                   test_grundriss_schritte, test_tempo, test_invarianz,
                   test_stichproben_fehler, test_engine_app_abgleich)


def main():
    module = (test_regeln, test_einrichten, test_studie, test_einrichtungsregeln, test_buchbeispiele, test_regelplan,
              test_foto_diagnose, test_szenarien, test_alt_h10_fenster, test_engine_konfig, test_engine_regeln,
              test_engine_planer, test_engine_unsicherheit, test_engine_vision, test_viewer3d, test_segformer_tueren,
              test_tuer_tippen, test_grundriss_korrektur, test_grundriss_schritte, test_tempo,
              test_invarianz, test_stichproben_fehler, test_engine_app_abgleich)
    tests = []
    for modul in module:
        for n, f in vars(modul).items():
            if not (n.startswith("test_") and callable(f)):
                continue
            marks = [m for m in getattr(f, "pytestmark", []) if m.name == "parametrize"]
            if not marks:                                  # ohne pytest: parametrisierte Tests selbst auffächern
                tests.append((n, f))
                continue
            names, values = marks[0].args[0], marks[0].args[1]
            for v in values:
                args = v if isinstance(v, tuple) and "," in names else (v,)
                tests.append((f"{n}[{args[0] if not callable(args[0]) else '…'}]",
                              (lambda f=f, args=args: f(*args))))
    ok, fehler = 0, []
    start = time.time()
    for name, f in tests:
        titel = name[5:].replace("_", " ")
        try:
            f()
            ok += 1
            print(f"  ✓ {titel}")
        except Exception as e:                      # noqa: BLE001 – jeden Fehler melden
            fehler.append((name, e))
            print(f"  ✗ {titel}\n      {type(e).__name__}: {e}")
    print()
    print(f"{ok} von {len(tests)} Tests bestanden ({time.time() - start:.0f} s).")
    if fehler:
        print("\nDetails zum ersten Fehler:")
        traceback.print_exception(fehler[0][1])
        raise SystemExit(1)


if __name__ == "__main__":
    main()
