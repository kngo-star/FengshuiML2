"""
▶ Viele nachgebaute Zimmer automatisch einrichten und prüfen (Menschenverstand-Checks).

Rechtsklick → Run 'szenarien_pruefen'. Dauert einige Minuten. Ergebnis: Bericht in der Konsole und
Bilder + Grundrisse in ausgabe/szenarien/. Was geprüft wird, steht in fengshui/szenarien.py.
"""
import os
import sys
import time

HIER = os.path.dirname(os.path.abspath(__file__))
os.chdir(HIER)
sys.path.insert(0, HIER)

from fengshui.szenarien import SZENARIEN, pruefe  # noqa: E402


def main():
    schnell = "--schnell" in sys.argv
    namen = [a for a in sys.argv[1:] if not a.startswith("--")]
    ordner = os.path.join("ausgabe", "szenarien")
    os.makedirs(ordner, exist_ok=True)
    fehler = 0
    for sz in SZENARIEN:
        if namen and sz.name not in namen:
            continue
        t = time.time()
        p = pruefe(sz, ordner, schnell)
        fehler += not p.ok
        print(f"{'✓' if p.ok else '✗'} {sz.name:<32} Score {p.score:5.1f}  ({time.time() - t:4.0f} s)"
              + (f"  weggelassen: {', '.join(p.weggelassen)}" if p.weggelassen else ""))
        for pr in p.probleme:
            print(f"     • {pr}")
    print(f"\n{'Alles in Ordnung.' if not fehler else f'{fehler} Szenario(s) mit Problemen.'} "
          f"Bilder: {ordner}/")
    return fehler


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
