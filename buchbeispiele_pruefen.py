"""
Prüft die Regelbasis an den nachgebauten GUT/SCHLECHT-Grundrissen aus dem Buch.

In PyCharm: Rechtsklick → Run 'buchbeispiele_pruefen'
Ergebnis: auswertung/buchbeispiele.md (Tabelle: welcher Fehler wird von welcher Regel erkannt)
          auswertung/buchbeispiele_<id>.png (Zeichnung der Nachbauten nebeneinander)
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from fengshui.bewertung import bewerte  # noqa: E402
from fengshui.buchbeispiele import BEISPIELE, PAARE  # noqa: E402
from fengshui.visualisierung import zeichne  # noqa: E402


def main():
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    os.makedirs("auswertung", exist_ok=True)
    z = ["# Buchbeispiele: Trifft die Regelbasis die Abbildungen des Buchs?", "",
         "Nachgebaute GUT/SCHLECHT-Grundrisse aus *Feng Shui Modern* (Seiten = PDF-Ausgabe). Nachgebaut sind nur "
         "Lage und Größe der Möbel (`fengshui/buchbeispiele.py`), nicht die Zeichnungen.", ""]
    for gut, schlecht in PAARE:
        bg, bs = BEISPIELE[gut](), BEISPIELE[schlecht]()
        eg, es = bewerte(bg.layout), bewerte(bs.layout)
        erkannt = sum(1 for f in bs.befunde if f.regeln and any(es.strafen.get(r, 0) > 0.05 for r in f.regeln))
        z += [f"## {bg.titel.replace(' GUT', '')} (S. {bs.seite}/{bg.seite})", "",
              f"Score GUT **{eg.score:.1f}**, SCHLECHT **{es.score:.1f}**. "
              f"Erkannte Fehler: **{erkannt} von {len(bs.befunde)}**.", "",
              "| Nr. | SCHLECHT laut Buch | Regel | erkannt? |", "|---|---|---|---|"]
        for f in bs.befunde:
            treffer = [f"{r} ({es.strafen.get(r, 0):.2f})" for r in f.regeln if es.strafen.get(r, 0) > 0.05]
            z.append(f"| {f.nr} | {f.text} | {', '.join(f.regeln) or '–'} | "
                     f"{'✓ ' + ', '.join(treffer) if treffer else '✗ ' + (f.hinweis or 'nicht erkannt')} |")
        z += ["", "| Nr. | GUT laut Buch | Regel | ohne Strafe? |", "|---|---|---|---|"]
        for f in bg.befunde:
            strafen = [f"{r} ({eg.strafen.get(r, 0):.2f})" for r in f.regeln if eg.strafen.get(r, 0) > 0.05]
            z.append(f"| {f.nr} | {f.text} | {', '.join(f.regeln) or '–'} | "
                     f"{'✗ ' + ', '.join(strafen) if strafen else '✓'} |")
        rest = sorted((r, s) for r, s in eg.strafen.items() if s > 0.05)
        if rest:
            z += ["", "Weitere Strafen im GUT-Grundriss: " + ", ".join(f"{r} ({s:.2f})" for r, s in rest)]
        z.append("")

        fig, achsen = plt.subplots(1, 2, figsize=(13, 6.8))
        for ax, b, e in ((achsen[0], bs, es), (achsen[1], bg, eg)):
            zeichne(b.layout, f"{b.titel} (S. {b.seite}) – Score {e.score:.0f}", ax=ax)
        fig.tight_layout()
        fig.savefig(os.path.join("auswertung", f"buchbeispiele_{gut}.png"), dpi=110)
        plt.close(fig)
    with open(os.path.join("auswertung", "buchbeispiele.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(z) + "\n")
    print("\n".join(z))


if __name__ == "__main__":
    main()
