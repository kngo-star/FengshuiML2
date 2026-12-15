"""🔎 Liegt ein Fehler an der KI oder am Code?

    python diagnose_raum.py                 synthetische Räume OHNE Foto und ohne KI: Maße und Drehungen sind bekannt.
                                            Stimmt hier etwas nicht, rechnet der Code falsch.
    python diagnose_raum.py foto.jpg …      ein echtes Foto: jede Erkennung, ihr Verbleib und alle Maße.
                                            Fehlt ein Möbel schon bei den Erkennungen, hat das KI-Modell es nicht gesehen.
"""
import os
import sys


def raeume() -> int:
    from fengshui.synthetik import messen, szenen
    for s in szenen():
        print(messen(s).text())
    return 0


def fotos(pfade: list[str]) -> int:
    from fengshui.foto3d import zimmer_aus_foto
    ordner = os.path.join("ausgabe", "diagnose")
    os.makedirs(ordner, exist_ok=True)
    for pfad in pfade:
        v, _, _ = zimmer_aus_foto(pfad, foto_von_tuer=True, randobjekte_fest=False)
        stamm = os.path.join(ordner, os.path.splitext(os.path.basename(pfad))[0])
        print(f"\n===== {pfad}\n{v.protokoll.text()}")
        print("gespeichert:", v.protokoll.speichern(stamm + "_diagnose.txt"), v.protokoll.speichern(stamm + "_diagnose.json"))
    return 0


if __name__ == "__main__":
    pfade = [os.path.abspath(p) for p in sys.argv[1:]]
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    sys.exit(fotos(pfade) if pfade else raeume())
