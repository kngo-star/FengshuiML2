"""
Neue Regel-Engine ausprobieren (Konsole oder PyCharm → Run).

  python einrichtung_planen.py --demo                        # 7 Raumtypen, leer + teilmöbliert + Teilansicht
  python einrichtung_planen.py --grundriss mein_raum.json    # Grundriss (Vogelperspektive) als JSON, siehe engine/io.py
  python einrichtung_planen.py --foto zimmer.jpg --raumtyp schlafzimmer
                                                             # 1 Foto → Fragen zum Antippen → Plan / 3 Optionen
  python einrichtung_planen.py --foto a.jpg --foto b.jpg ... # 2. Foto nur, wenn danach gefragt wurde
  --antworten '{"door": "links", "door_pos": "nah bei mir"}' # Antworten ohne Rückfrage übergeben

Ergebnis: Bericht (A) Rückfragen/Optionen, (B) Einrichtung + Begründungen, (C) aktive Regeln
          + Grundriss-Bilder in ausgabe/engine/.
"""
import argparse
import json
import os
import sys

PROJEKT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, PROJEKT)

from fengshui.engine import Furniture, Opening, Profile, Room, ScanFlags, plan_with_uncertainty  # noqa: E402
from fengshui.engine.assistant import analyse_photos, ask_console, render_options  # noqa: E402
from fengshui.engine.io import load_room  # noqa: E402
from fengshui.engine.report import full_report  # noqa: E402

AUSGABE = os.path.join(PROJEKT, "ausgabe", "engine")


def demo_raeume():
    D = lambda wall, off, w=0.9: Opening("door", wall, off, w, is_main=True)          # noqa: E731
    W = lambda wall, off, w=1.2, s=0.9: Opening("window", wall, off, w, sill_height=s)  # noqa: E731
    yield "schlafzimmer_leer", Room("schlafzimmer", 3.4, 4.0, openings=[D("bottom", 0.15), W("top", 1.1)]), [], None
    yield "schlafzimmer_teilmoebliert", Room("schlafzimmer", 3.6, 4.2, openings=[D("left", 0.2), W("right", 1.4, 1.4)]), \
        [Furniture("schrank", 1.5, 0.6, 2.0, x=1.8, y=4.2 - 0.3, rotation=180, name="Alter Schrank")], None
    yield "wohnzimmer_leer", Room("wohnzimmer", 4.2, 5.0, openings=[D("bottom", 0.2), W("top", 1.2, 2.0),
                                                                     Opening("balcony_door", "right", 2.6, 1.0)]), [], None
    yield "kueche_leer", Room("kueche", 3.0, 3.4, openings=[D("bottom", 0.2), W("top", 1.0, 1.0, 1.0)]), [], None
    yield "kinderzimmer_leer", Room("kinderzimmer", 3.0, 3.6, openings=[D("bottom", 0.1), W("top", 1.0)]), [], None
    yield "buero_klein", Room("buero", 2.6, 3.0, openings=[D("bottom", 0.1), W("right", 1.0, 1.1)]), [], None
    yield "schlafzimmer_teilansicht_ohne_tuer", Room("schlafzimmer", 3.4, 3.7, openings=[W("top", 1.0)],
                                                     flags=ScanFlags(missing_door=True, partial_view=True,
                                                                     unknown_dimensions=True, depth_known=False,
                                                                     visible_walls=("left", "top", "right"),
                                                                     camera_xy=(1.7, 0.0))), [], None


def ausgeben(name, outcome):
    print(full_report(outcome))
    for f in render_options(outcome, AUSGABE, name):
        print("Bild:", f)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--grundriss")
    ap.add_argument("--foto", action="append", default=[])
    ap.add_argument("--raumtyp", default="schlafzimmer")
    ap.add_argument("--antworten", default=None, help="JSON mit Antworten (sonst wird in der Konsole gefragt)")
    ap.add_argument("--paar", action="store_true")
    a = ap.parse_args(argv)
    profile = Profile(sleepers=2) if a.paar else Profile()
    if a.grundriss:
        room, existing, profile = load_room(a.grundriss)
        ausgeben(os.path.splitext(os.path.basename(a.grundriss))[0], plan_with_uncertainty(room, room.flags, existing, profile))
    elif a.foto:
        room, flags, notes = analyse_photos(a.foto, a.raumtyp)
        for n in notes:
            print("ℹ", n)
        answers = json.loads(a.antworten) if a.antworten else ask_console(room, flags, profile=profile)
        if answers.get("photo") == "Foto hinzufügen" and len(a.foto) == 1:
            pfad = input("Pfad zum zweiten Foto (aus der gegenüberliegenden Ecke): ").strip()
            if pfad:
                room, flags, notes = analyse_photos(a.foto + [pfad], a.raumtyp)
        ausgeben(os.path.splitext(os.path.basename(a.foto[0]))[0], plan_with_uncertainty(room, flags, None, profile,
                                                                                         answers=answers))
    else:
        for name, room, existing, prof in demo_raeume():
            print("\n" + "=" * 100 + f"\n{name}\n" + "=" * 100)
            ausgeben(name, plan_with_uncertainty(room, room.flags, existing, prof or profile))


if __name__ == "__main__":
    main()
