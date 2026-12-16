"""
🔬 Stichproben quer durchs System – findet Fehler, die einzelne Tests nicht sehen. Ohne Foto und ohne KI-Modelle.

    python stichproben.py              alles (ca. 5 Minuten)
    python stichproben.py zufall 60    nur die Zufallszimmer, 60 Stück
    python stichproben.py drehen       nur die Dreh-/Spiegelprobe

Die vier Proben:
  drehen   Ganzes Zimmer um 90°/180° drehen oder spiegeln → jede Regelstrafe muss gleich bleiben (App-Regeln und
           Regel-Engine). Weicht eine ab, rechnet die Regel mit festen Richtungen statt mit Wänden.
  zufall   Zufällige Zimmer mit perfekter Erkennung und exakter Tiefe (synthetik.py) → Vermessung. Was hier fehlt,
           falsch gedreht oder falsch groß ist, liegt am CODE, nicht an der KI.
  planer   Leere Zimmer mit beiden Planern einrichten und jeweils mit den App-Regeln nachprüfen. Zwei Regelsysteme,
           die sich widersprechen, fallen hier auf.
  rand     Sonderfälle: kein Fenster, keine Tür, winziges/schmales Zimmer, zwei Türen, teilmöbliert.
"""
import math
import os
import random
import statistics
import sys
import time
from collections import Counter, defaultdict

HIER = os.path.dirname(os.path.abspath(__file__))
if HIER not in sys.path:
    sys.path.insert(0, HIER)

from fengshui.bewertung import bewerte  # noqa: E402
from fengshui.modell import Balken, Bewohner, Layout, Moebel, Oeffnung, Raum, Schraege  # noqa: E402

# ------------------------------------------------------------------------------------------ Drehen / Spiegeln
DREH_WAND = {"unten": "links", "oben": "rechts", "links": "oben", "rechts": "unten"}
SPIEGEL_WAND = {"unten": "unten", "oben": "oben", "links": "rechts", "rechts": "links"}


def _raum_umbauen(r: Raum, wand: dict, punkt, breite: float, tiefe: float, von_umdrehen: set) -> Raum:
    import copy
    oe = []
    for o in r.oeffnungen:
        n = copy.copy(o)
        n.wand = wand[o.wand]
        if o.wand in von_umdrehen:
            n.von = round(r.wandlaenge(o.wand) - o.bis, 6)
        oe.append(n)
    r2 = copy.copy(r)
    r2.breite, r2.tiefe, r2.oeffnungen = breite, tiefe, oe
    r2.nord_wand = wand.get(r.nord_wand) if r.nord_wand else None
    r2.aussenwaende = [wand[w] for w in r.aussenwaende]
    r2.umriss = [punkt(x, y) for x, y in r.umriss]
    r2.balken = []
    for b in r.balken:
        (ax, ay), (bx, by) = punkt(b.x1, b.y1), punkt(b.x2, b.y2)
        r2.balken.append(Balken(min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)))
    if r.schraege:
        r2.schraege = Schraege(wand[r.schraege.wand], r.schraege.hoehe_niedrig, r.schraege.laenge)
    return r2


def drehen(lay: Layout) -> Layout:
    """Um 90° im Uhrzeigersinn (von oben): (x, y) → (y, B − x), rot + 90."""
    B = lay.raum.breite
    punkt = lambda x, y: (y, B - x)  # noqa: E731
    r2 = _raum_umbauen(lay.raum, DREH_WAND, punkt, lay.raum.tiefe, lay.raum.breite, {"unten", "oben"})
    ms = []
    for m in lay.moebel:
        n = m.kopie()
        n.x, n.y = punkt(m.x, m.y)
        n.rot = (m.rot + 90) % 360
        ms.append(n)
    return Layout(r2, ms, lay.bewohner)


def spiegeln(lay: Layout) -> Layout:
    """Links ↔ rechts: x → B − x, rot 90 ↔ 270, Nachttisch-Seiten tauschen."""
    B = lay.raum.breite
    punkt = lambda x, y: (B - x, y)  # noqa: E731
    r2 = _raum_umbauen(lay.raum, SPIEGEL_WAND, punkt, lay.raum.breite, lay.raum.tiefe, {"unten", "oben"})
    ms = []
    for m in lay.moebel:
        n = m.kopie()
        n.x = B - m.x
        n.rot = {90: 270, 270: 90}.get(m.rot % 360, m.rot % 360)
        if m.seite in ("links", "rechts"):
            n.seite = "rechts" if m.seite == "links" else "links"
        ms.append(n)
    return Layout(r2, ms, lay.bewohner)


def _beispiel_layouts(schnell: bool) -> list[tuple[str, Layout]]:
    from fengshui.buchbeispiele import BEISPIELE
    from leere_raeume_pruefen import TYPEN, mit_app, oeffnungen
    out = [(k, f().layout) for k, f in BEISPIELE.items()]
    groessen = [((3.4, 4.2), "Tür Ecke, Fenster gegenüber")] if schnell else \
        [((3.4, 4.2), "Tür Ecke, Fenster gegenüber"), ((4.6, 5.4), "Fenster an zwei Wänden"),
         ((2.6, 3.2), "Tür Mitte lange Wand, Fenster über Eck")]
    for typ in TYPEN:
        for (b, t), lage in groessen:
            if typ == "studio" and b < 3:
                continue
            raum = Raum(typ, b, t, typ, 2.5, oeffnungen(lage, b, t), nord_wand="oben")
            out.append((f"{typ} {b}×{t}", mit_app(raum)[0]))
    return out


def probe_drehen(schnell: bool = False) -> int:
    from fengshui.engine.adapter import from_legacy_layout
    from fengshui.engine.evaluator import evaluate

    def app(lay):
        return dict(bewerte(lay).strafen)

    def engine(lay):
        return {r.rule.id: (r.penalty if r.applicable and r.active else 0.0) + 10 * len(r.violations) * r.rule.is_hard
                for r in evaluate(from_legacy_layout(lay)).results}

    lays = _beispiel_layouts(schnell)
    abw = defaultdict(list)
    for name, lay in lays:
        for system, f in (("App", app), ("Engine", engine)):
            s0 = f(lay)
            for art, t in (("90°", drehen), ("180°", lambda x: drehen(drehen(x))), ("Spiegel", spiegeln)):
                s = f(t(lay))
                for rid in set(s0) | set(s):
                    if abs(s0.get(rid, 0) - s.get(rid, 0)) > 1e-6:
                        abw[(system, rid)].append(f"{name} {art}: {s0.get(rid, 0):.2f} → {s.get(rid, 0):.2f}")
    print(f"\n■ DREHEN/SPIEGELN – {len(lays)} Zimmer × 3 Umformungen × 2 Regelsysteme")
    if not abw:
        print("  ✓ jede Regelstrafe bleibt gleich")
    for (system, rid), l in sorted(abw.items(), key=lambda kv: -len(kv[1])):
        print(f"  ✗ {system} {rid}: {len(l)}× anders, z. B. {l[0]}")
    return len(abw)


# ------------------------------------------------------------------------------------------ Zufallszimmer
ZUFALL_TYPEN = [  # Typ, Breite, Tiefe, Höhe, an der Wand?
    ("schrank", (0.8, 2.0), (0.55, 0.62), 2.0, True), ("kommode", (0.8, 1.4), (0.4, 0.5), 0.85, True),
    ("schreibtisch", (1.0, 1.4), (0.6, 0.7), 0.74, True), ("sofa", (1.6, 2.2), (0.85, 0.95), 0.8, True),
    ("regal", (0.6, 1.2), (0.3, 0.4), 1.8, True), ("nachttisch", (0.4, 0.5), (0.35, 0.45), 0.5, False),
    ("beistelltisch", (0.4, 0.55), (0.4, 0.55), 0.5, False), ("couchtisch", (0.8, 1.2), (0.5, 0.7), 0.42, False),
    ("sessel", (0.75, 0.9), (0.75, 0.9), 0.85, False), ("hocker", (0.35, 0.45), (0.35, 0.45), 0.45, False),
]
# Bei fast quadratischen oder frei stehenden Kleinmöbeln ist die Drehung nicht eindeutig – nicht als Fehler zählen
DREHUNG_EGAL = {"nachttisch", "beistelltisch", "couchtisch", "sessel", "hocker"}


def zufallszimmer(rng: random.Random, i: int):
    from fengshui.synthetik import Szene
    B, T = round(rng.uniform(3.0, 5.0), 2), round(rng.uniform(3.0, 5.0), 2)
    raum = Raum(f"Z{i}", B, T, "schlafzimmer", 2.5,
                [Oeffnung("fenster", "oben", round(B / 2 - 0.6, 2), 1.2, bruestung=0.9, hoehe=1.3)])
    kam = (0.35, 0.35, 1.5)
    moebel = [Moebel("bett", 1.4, 2.0, 0.5, "Bett", x=B * 0.62, y=T - 1.0, rot=180)]
    zaehl = Counter()
    for _ in range(60):
        if len(moebel) >= 6:
            break
        typ, br, ti, h, wand = rng.choice(ZUFALL_TYPEN)
        b, t = round(rng.uniform(*br), 2), round(rng.uniform(*ti), 2)
        if wand:
            w = rng.choice(["oben", "links", "rechts"])
            # Schreibtisch: man schaut zur Wand (vorne = Wand), alle anderen: Front in den Raum
            rot = {"oben": 180, "links": 90, "rechts": 270}[w]
            if typ == "schreibtisch":
                rot = (rot + 180) % 360
            x, y = {"oben": (rng.uniform(b / 2, B - b / 2), T - t / 2), "links": (t / 2, rng.uniform(1.0 + b / 2, T - b / 2)),
                    "rechts": (B - t / 2, rng.uniform(1.0 + b / 2, T - b / 2))}[w]
        else:
            rot, x, y = rng.choice([0, 90, 180, 270]), rng.uniform(0.8, B - 0.5), rng.uniform(1.2, T - 0.5)
        zaehl[typ] += 1
        m = Moebel(typ, b, t, h, f"{typ} {zaehl[typ]}", x=round(x, 2), y=round(y, 2), rot=rot)
        r = m.rechteck
        if r[0] < 0 or r[1] < 0 or r[2] > B or r[3] > T or math.hypot(x - kam[0], y - kam[1]) < 1.0:
            continue
        if any(not (r[2] + .08 <= o.rechteck[0] or o.rechteck[2] + .08 <= r[0] or r[3] + .08 <= o.rechteck[1]
                    or o.rechteck[3] + .08 <= r[1]) for o in moebel):
            continue
        moebel.append(m)
    return Szene(f"Zufall {i}", raum, moebel, kamera=kam, ziel=(B * 0.7, T * 0.85, 0.6))


def probe_zufall(anzahl: int = 30, seed: int = 7) -> int:
    from fengshui.synthetik import messen, rendern
    from fengshui.foto3d import vermesse
    rng = random.Random(seed)
    st = defaultdict(lambda: {"n": 0, "fehlt": [], "achse": 0, "front": 0, "db": [], "lage": []})
    raum_fehler, probleme = [], 0
    for i in range(anzahl):
        s = zufallszimmer(rng, i)
        m = messen(s)
        raum_fehler.append(max(abs(m.raum_masse[0] - s.raum.breite), abs(m.raum_masse[1] - s.raum.tiefe)))
        for a in m.abweichungen:
            d = st[a.wahr.typ]
            d["n"] += 1
            g = a.gemessen
            if g is None:
                rgb, tiefe, kam, erk = rendern(s)
                e = next(e for e in erk if e.label == f"synthetisch {a.name}")
                vermesse(rgb.shape[:2], tiefe, kam, erk, "schlafzimmer", kamera_in_ecke=True, randobjekte_fest=False)
                d["fehlt"].append(f"{s.name}: {a.name} – {e.verworfen or 'ohne Grund'}")
                continue
            if a.wahr.typ not in DREHUNG_EGAL:
                if (g.rot - a.wahr.rot) % 180:
                    d["achse"] += 1
                elif (g.rot - a.wahr.rot) % 360:
                    d["front"] += 1
            d["db"].append(abs(g.breite - a.wahr.breite) if (g.rot - a.wahr.rot) % 180 == 0 else
                           abs(g.breite - a.wahr.tiefe))
            d["lage"].append(math.hypot(g.x - a.wahr.x, g.y - a.wahr.y))
    print(f"\n■ ZUFALLSZIMMER – {anzahl} Zimmer mit perfekter Erkennung (Fehler hier = Code, nicht KI)")
    print(f"  Raummaß: größte Abweichung im Mittel {statistics.mean(raum_fehler):.2f} m, schlimmstes Zimmer "
          f"{max(raum_fehler):.2f} m")
    print(f"  {'Typ':14s} {'n':>3s} fehlt  Achse✗ Kopf/Front✗  |Δ Breite| Median/Max   Lage Median/Max")
    for t, d in sorted(st.items()):
        f = (lambda l: (statistics.median(l), max(l)) if l else (0.0, 0.0))
        db, la = f(d["db"]), f(d["lage"])
        dreh = "    –         –  " if t in DREHUNG_EGAL else f"{d['achse']:6d} {d['front']:9d}  "
        print(f"  {t:14s} {d['n']:3d} {len(d['fehlt']):5d} {dreh}   {db[0]:.2f}/{db[1]:.2f}            "
              f"{la[0]:.2f}/{la[1]:.2f}")
        probleme += len(d["fehlt"]) + d["achse"]
    for t, d in st.items():
        for z in d["fehlt"]:
            print(f"  ✗ fehlt: {z}")
    return probleme


# ------------------------------------------------------------------------------------------ Planer-Kreuzprobe
def probe_planer() -> int:
    from leere_raeume_pruefen import LAGEN, TYPEN, mit_app, mit_engine, mit_engine_geprueft, oeffnungen
    print("\n■ PLANER-KREUZPROBE – beide Planer, nachgeprüft mit den App-Regeln (harte Strafe muss 0 sein). "
          "„Engine + App-Prüfung“ ist das, was die App als 3 Zimmer-Optionen zeigt.")
    schlecht = Counter()
    beispiele = {}
    for typ in TYPEN:
        for (b, t) in ((2.6, 3.2), (3.4, 4.2)):
            if typ == "studio" and b < 3:
                continue
            for lage in LAGEN:
                raum = Raum(typ, b, t, typ, 2.5, oeffnungen(lage, b, t))
                for name, f in (("App-Planer", mit_app), ("Engine-Planer", mit_engine),
                                ("Engine + App-Prüfung", mit_engine_geprueft)):
                    lay, _, _ = f(raum)
                    e = bewerte(lay)
                    hart = {r.id for r in e.regeln if r.kategorie == "hart"}     # H13 ist „stil“, trotz H im Namen
                    for rid, bl in e.befunde.items():
                        if bl and rid in hart:
                            schlecht[(name, rid)] += 1
                            beispiele.setdefault((name, rid), f"{typ} {b}×{t}, {lage}: {bl[0].text}")
    for name in ("App-Planer", "Engine-Planer", "Engine + App-Prüfung"):
        if not any(k[0] == name for k in schlecht):
            print(f"  ✓ {name}: keine harten Verstöße")
    for (name, rid), n in schlecht.most_common():
        print(f"  ✗ {name}: {rid} in {n} Zimmern, z. B. {beispiele[(name, rid)]}")
    return sum(schlecht.values())


# ------------------------------------------------------------------------------------------ Sonderfälle
def probe_rand() -> int:
    from leere_raeume_pruefen import mit_app, mit_engine
    from fengshui.raumpruefung import pruefen
    F = lambda w, v, b=1.2: Oeffnung("fenster", w, v, b, bruestung=0.9, hoehe=1.3)  # noqa: E731
    T = lambda w, v: Oeffnung("tuer", w, v, 0.9)  # noqa: E731
    faelle = {
        "ohne Tür": Raum("a", 3.4, 4.0, "schlafzimmer", 2.5, [F("oben", 1.0)]),
        "ohne Fenster": Raum("b", 3.4, 4.0, "schlafzimmer", 2.5, [T("unten", 0.2)]),
        "winzig 1,8×2,2": Raum("d", 1.8, 2.2, "schlafzimmer", 2.5, [T("unten", 0.1), F("oben", 0.3, 1.0)]),
        "schmal 1,9×5,0": Raum("e", 1.9, 5.0, "buero", 2.5, [T("unten", 0.5), F("oben", 0.3, 1.0)]),
        "zwei Türen": Raum("h", 3.6, 4.2, "wohnzimmer", 2.5,
                           [T("unten", 0.2), Oeffnung("tuer", "links", 3.0, 0.9, haupttuer=False), F("oben", 1.2)]),
    }
    print("\n■ SONDERFÄLLE")
    probleme = 0
    for name, raum in faelle.items():
        for planer, f in (("App", mit_app), ("Engine", mit_engine)):
            try:
                lay, score, fehlt = f(raum)
            except Exception as ex:                          # noqa: BLE001 – hier zählt nur, DASS es scheitert
                print(f"  ✗ {name:16s} {planer:6s} Abbruch: {type(ex).__name__}: {str(ex)[:90]}")
                probleme += 1
                continue
            e = bewerte(lay)
            p = pruefen(lay)
            auffaellig = []
            if e.harte_strafe:
                auffaellig.append(f"harte Strafe {e.harte_strafe:.1f}")
            if p:
                auffaellig.append("; ".join(p))
            if not raum.tueren and score >= 99:
                auffaellig.append("Score 100 ohne Tür – Tür-Regeln fallen einfach weg")
            if raum.raumtyp == "schlafzimmer" and not lay.finde("bett") and e.score > 80:
                auffaellig.append(f"Schlafzimmer ohne Bett bekommt {e.score:.0f} Punkte")
            probleme += bool(auffaellig)
            print(f"  {'✗' if auffaellig else '✓'} {name:16s} {planer:6s} Score {score:5.1f}  {len(lay.moebel):2d} Möbel"
                  + (f"  weggelassen: {', '.join(fehlt)}" if fehlt else "") + (f"  → {' · '.join(auffaellig)}" if auffaellig else ""))
    return probleme


def main(args: list[str]) -> int:
    os.chdir(HIER)
    proben = {"drehen": probe_drehen, "zufall": probe_zufall, "planer": probe_planer, "rand": probe_rand}
    wahl = [a for a in args if a in proben] or list(proben)
    zahl = next((int(a) for a in args if a.isdigit()), None)
    t, probleme = time.time(), 0
    for name in wahl:
        probleme += proben[name](zahl) if (name == "zufall" and zahl) else proben[name]()
    print(f"\n{probleme} Auffälligkeiten · {time.time() - t:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
