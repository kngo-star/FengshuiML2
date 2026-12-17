"""
▶ Simulierter Bewohner über viele Zimmer: Kommt man überall hin, lässt sich alles benutzen, bleibt der Boden zusammen?

    python alltag_pruefen.py                 46 Zimmer (30 echte Schweizer Grundrisse + 16 kleine, schmale, grosse), ca. 6 Minuten
    python alltag_pruefen.py 8               nur die ersten 8
    python alltag_pruefen.py speichern a.json   Kennzahlen speichern (vor einer Änderung)
    python alltag_pruefen.py vergleich a.json   … und danach vergleichen: Welches Zimmer ist schlechter geworden?

Jedes Zimmer wird zufällig vollgestellt („heute“) und mit denselben Möbeln neu geordnet wie in „Zimmer verbessern“.
"""
import json
import os
import random
import sys
import time

HIER = os.path.dirname(os.path.abspath(__file__))
if HIER not in sys.path:
    sys.path.insert(0, HIER)

from fengshui.modell import Bewohner, Layout, Moebel, Oeffnung, Raum  # noqa: E402

M = Moebel


def _t(wand, von, breite=0.9):
    return Oeffnung("tuer", wand, von, breite)


def _f(wand, von, breite=1.2, bruestung=0.9):
    return Oeffnung("fenster", wand, von, breite, bruestung=bruestung, hoehe=1.3)


def _b(wand, von, breite=0.9):
    return Oeffnung("balkontuer", wand, von, breite, hoehe=2.1, haupttuer=False)


# klein, schmal, gross – Tür und Fenster gegenüber, über Eck, auf derselben Wand, zwei Türen, Balkon
FORMEN = [
    ("schmal, Tür und Fenster an den Enden", "schlafzimmer", 4.3, 2.3, [_t("links", 0.15), _f("rechts", 0.3)]),
    ("schmal, Tür in der Längswand", "schlafzimmer", 4.6, 2.4, [_t("unten", 0.4), _f("rechts", 0.6)]),
    ("Schlauch", "schlafzimmer", 2.5, 6.0, [_t("unten", 0.8), _f("oben", 0.6)]),
    ("winzig", "schlafzimmer", 2.3, 3.0, [_t("unten", 0.1), _f("oben", 0.6, 1.0)]),
    ("winzig quer", "kinderzimmer", 3.2, 2.2, [_t("rechts", 1.2), _f("links", 0.5)]),
    ("klein quadratisch", "kinderzimmer", 2.8, 2.8, [_t("oben", 1.8), _f("unten", 0.8)]),
    ("Tür Mitte lange Wand", "schlafzimmer", 4.2, 3.0, [_t("unten", 1.65), _f("oben", 1.4)]),
    ("Fenster und Tür auf derselben Wand", "buero", 3.6, 3.2, [_t("unten", 0.2), _f("unten", 1.9)]),
    ("Balkontür und Fenster", "schlafzimmer", 3.8, 3.6, [_t("links", 0.2), _b("rechts", 2.4), _f("rechts", 0.6)]),
    ("zwei Türen", "wohnzimmer", 4.4, 3.8, [_t("unten", 0.3), _t("rechts", 2.5), _f("oben", 1.2, 1.8)]),
    ("Fenster an drei Wänden", "wohnzimmer", 5.0, 4.2, [_t("unten", 0.3), _f("oben", 1.0), _f("links", 1.5), _f("rechts", 1.5)]),
    ("gross", "schlafzimmer", 5.6, 5.0, [_t("rechts", 0.4), _f("oben", 1.6, 1.8)]),
    ("gross und lang", "wohnzimmer", 7.0, 3.8, [_t("links", 0.3), _f("rechts", 1.0, 1.8), _b("oben", 4.5)]),
    ("Studio", "studio", 5.2, 4.2, [_t("unten", 0.3), _f("oben", 0.8, 1.6), _f("oben", 3.2, 1.4)]),
    ("Büro schmal", "buero", 2.2, 4.0, [_t("oben", 0.2), _f("unten", 0.6)]),
    ("Esszimmer klein", "esszimmer", 3.0, 3.2, [_t("links", 0.2), _f("rechts", 1.0)]),
]


def moebel(typ: str, flaeche: float, nr: int) -> list[Moebel]:
    """Übliche Möbel für Raumtyp und Grösse (nr wechselt die Ausstattung ab)."""
    schrank = M("schrank", 1.0 if flaeche < 11 else 1.5 if flaeche < 16 else 2.0, 0.6, 2.0, "Schrank")
    tisch = M("schreibtisch", 1.0 if flaeche < 10 else 1.2, 0.6, 0.74, "Schreibtisch")
    regal, kommode = M("regal", 0.8, 0.35, 1.8, "Regal"), M("kommode", 0.9, 0.45, 0.8, "Kommode")
    stuehle = [M("stuhl", 0.45, 0.5, 0.9, f"Stuhl {i + 1}", gehoert_zu="Esstisch") for i in range(4)]
    if typ == "wohnzimmer":
        aus = [M("sofa", 1.8 if flaeche < 16 else 2.2, 0.9, 0.8, "Sofa"),
               M("couchtisch", 1.0, 0.6, 0.4, "Couchtisch", gehoert_zu="Sofa", seite="vorne", abstand=0.45),
               M("tv", 1.2, 0.4, 1.0, "TV"), regal] + ([M("sessel", 0.8, 0.8, 0.8, "Sessel")] if nr % 2 else [])
        return aus + ([M("esstisch", 1.4, 0.8, 0.75, "Esstisch")] + stuehle if flaeche > 22 else [])
    if typ == "buero":
        return [M("schreibtisch", 1.4, 0.7, 0.74, "Schreibtisch"), regal, kommode] + ([schrank] if nr % 2 else [])
    if typ == "esszimmer":
        return [M("esstisch", 1.2 if flaeche < 11 else 1.6, 0.8, 0.75, "Esstisch"), M("sideboard", 1.2, 0.4, 0.8, "Sideboard")] + stuehle
    breite = 0.9 if typ == "kinderzimmer" or flaeche < 9 else 1.0 if flaeche < 10.5 else 1.4 if flaeche < 14 else 1.6
    aus = [M("bett", breite, 2.0, 0.5, "Bett"), M("nachttisch", 0.45, 0.4, 0.45, "Nachttisch", gehoert_zu="Bett", seite="rechts"), schrank]
    if typ == "studio":
        return aus + [tisch, M("sofa", 1.6, 0.85, 0.8, "Sofa"), kommode]
    return aus + ([tisch] if typ == "kinderzimmer" or nr % 3 != 2 else []) + ([kommode] if nr % 2 or flaeche > 12 else [regal])


def zimmer() -> list[tuple[str, Layout]]:
    """(Name, Zimmer „heute“): zufällig, aber immer gleich vollgestellt."""
    from fengshui.optimierer import zufallslayout
    with open(os.path.join(HIER, "tests", "schweizer_zimmer.json"), encoding="utf-8") as f:
        schweiz = json.load(f)["zimmer"]
    plaene = [(n, typ, b, t, oe) for n, typ, b, t, oe in FORMEN]
    for z in schweiz:
        oe = [Oeffnung(t, w, v, b) if t == "tuer" else Oeffnung(t, w, v, b, bruestung=0.0 if t == "balkontuer" else 0.9, hoehe=1.3)
              for t, w, v, b in z["oeffnungen"]]
        plaene.append(("Schweiz", z["typ"], z["breite"], z["tiefe"], oe))
    aus = []
    for nr, (name, typ, b, t, oe) in enumerate(plaene):
        lay = Layout(Raum(name, b, t, typ, 2.5, oe), moebel(typ, b * t, nr), Bewohner())
        aus.append((f"{nr + 1:02d} {name} {typ} {b:.1f}×{t:.1f}", zufallslayout(lay, random.Random(nr))))
    return aus


def kennzahlen(lay: Layout) -> dict:
    from fengshui.alltag import pruefe
    from fengshui.bewertung import bewerte
    a, e = pruefe(lay), bewerte(lay)
    fenster = [w.ist for w in a.wege if w.name.startswith("Fenster")]
    return {"hart": round(e.harte_strafe, 2), "alltag": round(e.alltag, 1), "score": round(e.score, 1),
            "engster_weg": round(min((w.ist for w in a.wege), default=1.5), 2), "fenster": round(max(fenster, default=1.5), 2),
            "platz_fehlt": sum(not p.ok for p in a.platz), "platz": len(a.platz),
            "ruecken": sum(not s.ok for s in a.sitz), "tische": len(a.sitz), "boden": round(a.boden_anteil, 3),
            "quer": len(a.quer)}


def verbessern(lay: Layout):
    from fengshui.foto_korrektur import UMSTELLEN
    from fengshui.optimierer import korrigiere
    t = time.perf_counter()
    neu, _, _, _ = korrigiere(lay, None, **UMSTELLEN["gross"], ausgabe=False)
    return neu, time.perf_counter() - t


def zusammenfassung(reihen: dict) -> str:
    v = list(reihen.values())
    n = len(v)
    tische = sum(r["tische"] for r in v)
    return (f"{n} Zimmer · machbar {sum(r['hart'] == 0 for r in v)}/{n} · jeder Weg ≥ 60 cm {sum(r['engster_weg'] >= .585 for r in v)}/{n} · "
            f"Fenster erreichbar {sum(r['fenster'] >= .585 for r in v)}/{n} · alles benutzbar {sum(r['platz_fehlt'] == 0 for r in v)}/{n} · "
            f"Rücken zur Tür {sum(r['ruecken'] for r in v)}/{tische} Tische · Boden zusammen {sum(r['boden'] for r in v) / n:.0%} "
            f"(schlechtestes {min(r['boden'] for r in v):.0%}) · Raum quer geteilt {sum(r.get('quer', 0) > 0 for r in v)}/{n} · Score {sum(r['score'] for r in v) / n:.1f} · "
            f"{sum(r.get('zeit', 0) for r in v) / n:.1f} s je Zimmer")


def schlechter(alt: dict, neu: dict) -> list[str]:
    """Was ist im Alltag schlechter geworden? (Score zählt nicht: Er darf für einen freien Weg sinken.)"""
    aus = []
    if neu["hart"] > alt["hart"] + 0.01:
        aus.append(f"hart {alt['hart']} → {neu['hart']}")
    if neu["alltag"] > alt["alltag"] + 0.5 and neu["hart"] >= alt["hart"]:
        aus.append(f"Alltag {alt['alltag']} → {neu['alltag']}")
    return aus


def main(argv: list[str]) -> None:
    alle = zimmer()
    if argv and argv[0].isdigit():
        alle = alle[: int(argv[0])]
    reihen = {}
    for name, lay in alle:
        neu, zeit = verbessern(lay)
        r = reihen[name] = dict(kennzahlen(neu), zeit=round(zeit, 1))
        zeichen = "✓" if r["hart"] == 0 and r["alltag"] < 0.5 else "⛔" if r["hart"] else "⚠"
        print(f"{zeichen} {name:62s} Score {r['score']:5.1f}  Alltag {r['alltag']:5.1f}  engster Weg {r['engster_weg'] * 100:4.0f} cm  "
              f"Boden {r['boden']:4.0%}  {r['zeit']:4.1f} s", flush=True)
    print("\n" + zusammenfassung(reihen))
    if argv[:1] == ["speichern"]:
        with open(argv[1], "w", encoding="utf-8") as f:
            json.dump(reihen, f, ensure_ascii=False, indent=1)
    if argv[:1] == ["vergleich"]:
        with open(argv[1], encoding="utf-8") as f:
            alt = json.load(f)
        print("vorher: " + zusammenfassung({k: v for k, v in alt.items() if k in reihen}))
        for name in reihen:
            if name in alt and (was := schlechter(alt[name], reihen[name])):
                print(f"  schlechter: {name}: {', '.join(was)}")


if __name__ == "__main__":
    main(sys.argv[1:])
