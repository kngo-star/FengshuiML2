"""
▶ Viele leere Räume einrichten und das Ergebnis unabhängig nachrechnen (alle Raumtypen × Größen × Tür-/Fensterlagen).

    python leere_raeume_pruefen.py                  beide Planer (App und Regel-Engine)
    python leere_raeume_pruefen.py app schlafzimmer nur der Planer der App, nur Schlafzimmer
    python leere_raeume_pruefen.py geprueft         Engine-Pläne, nachgeprüft mit den App-Regeln (wie die 3 Optionen)

Geprüft wird mit fengshui/raumpruefung.py – reine Geometrie, ohne den Regelcode.
"""
import os
import sys
import time
from collections import Counter

os.chdir(os.path.dirname(os.path.abspath(__file__)))

from fengshui.modell import Bewohner, Layout, Oeffnung, Raum  # noqa: E402
from fengshui.raumpruefung import pruefen, weiche_befunde  # noqa: E402

GROESSEN = {"klein": (2.6, 3.2), "mittel": (3.4, 4.2), "groß": (4.6, 5.4)}


def oeffnungen(lage: str, b: float, t: float) -> list[Oeffnung]:
    tuer, fenster = (lambda w, v: Oeffnung("tuer", w, round(v, 2), 0.9)), \
        (lambda w, v, br=1.3: Oeffnung("fenster", w, round(v, 2), br, bruestung=0.9, hoehe=1.3))
    return {"Tür Ecke, Fenster gegenüber": [tuer("unten", 0.15), fenster("oben", (b - 1.3) / 2)],
            "Tür Mitte, Fenster gegenüber": [tuer("unten", (b - 0.9) / 2), fenster("oben", (b - 1.3) / 2)],
            "Tür Mitte lange Wand, Fenster über Eck": [tuer("links", (t - 0.9) / 2), fenster("oben", b - 1.5)],
            "Fenster an zwei Wänden": [tuer("unten", b - 1.05), fenster("oben", 0.4), fenster("links", t / 2)],
            "Balkontür gegenüber": [tuer("unten", 0.15), Oeffnung("balkontuer", "oben", round(b - 1.4, 2), 0.9, hoehe=2.1)],
            }[lage]


LAGEN = ["Tür Ecke, Fenster gegenüber", "Tür Mitte, Fenster gegenüber", "Tür Mitte lange Wand, Fenster über Eck",
         "Fenster an zwei Wänden", "Balkontür gegenüber"]
TYPEN = ["schlafzimmer", "gaestezimmer", "kinderzimmer", "wohnzimmer", "esszimmer", "buero", "studio"]


def mit_app(raum: Raum, schnell: bool = True):
    from fengshui.einrichten import einrichten
    e = einrichten(Layout(raum, [], Bewohner()), ausgabe=False, seed=1,
                   **(dict(iterationen=800, neustarts=2) if schnell else {}))
    return e.layout, e.ergebnis.score, list(e.weggelassen)


def mit_engine(raum: Raum, schnell: bool = True):
    from fengshui.engine import Planner
    from fengshui.engine.adapter import from_legacy_layout, to_legacy_layout
    p = Planner().plan(from_legacy_layout(Layout(raum, [], Bewohner())).room, explain=False)
    return to_legacy_layout(p.layout), p.score, [n.label for n in p.not_placed]


def mit_engine_geprueft(raum: Raum, schnell: bool = True):
    """Engine-Plan, nachgeprüft und repariert mit den App-Regeln (so wie die 3 Zimmer-Optionen in der App)."""
    from fengshui.engine import Planner
    from fengshui.engine.adapter import app_pruefung, from_legacy_layout, to_legacy_layout
    p = Planner().plan(from_legacy_layout(Layout(raum, [], Bewohner())).room, explain=False)
    pr = app_pruefung(p.layout)
    return to_legacy_layout(pr.layout), pr.ergebnis.score, [n.label for n in p.not_placed]


def main(args: list[str]) -> int:
    planer = {"app": mit_app, "engine": mit_engine, "geprueft": mit_engine_geprueft}
    wahl = [a for a in args if a in planer] or ["app", "engine"]
    typen = [a for a in args if a in TYPEN] or TYPEN
    schlecht = 0
    for name in wahl:
        weich, anzahl, scores, zeit = Counter(), 0, [], time.time()
        for typ in typen:
            for gr, (b, t) in GROESSEN.items():
                if typ == "studio" and gr == "klein":
                    continue                                  # Schlafen + Wohnen auf 8 m² gibt es nicht sinnvoll
                for lage in LAGEN:
                    raum = Raum(typ, b, t, typ, 2.5, oeffnungen(lage, b, t))
                    lay, score, fehlt = planer[name](raum)
                    probleme = pruefen(lay)
                    weich.update(weiche_befunde(lay))
                    anzahl += 1
                    scores.append(score)
                    schlecht += bool(probleme)
                    boden = [m.name for m in lay.moebel if not m.ist_wandobjekt and not m.ist_deckenobjekt]
                    print(f"{'✓' if not probleme else '✗'} {name:6s} {typ:13s} {gr:6s} {lage:40s} Score {score:3.0f}  "
                          f"{len(boden):2d} Möbel" + (f"  {'; '.join(probleme)}" if probleme else ""), flush=True)
        print(f"== {name}: {anzahl} Räume, Score im Mittel {sum(scores) / len(scores):.0f}, ungünstig (weich): "
              f"{dict(weich)}, {time.time() - zeit:.0f} s\n", flush=True)
    print(f"{schlecht} Räume mit harten Problemen" if schlecht else "Alles in Ordnung.")
    return schlecht


if __name__ == "__main__":
    sys.exit(1 if main(sys.argv[1:]) else 0)
