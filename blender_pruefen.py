"""
▶ Fotorealistische Zimmer mit bekannten Maßen durch die GANZE Foto-Kette schicken (BlenderProc + alle KI-Modelle).

    python blender_pruefen.py szenen 16            1. 16 zufällige Zimmer erzeugen → ausgabe/blender/szenen.json
    blenderproc run blender_rendern.py ausgabe/blender/szenen.json ausgabe/blender      2. rendern (pip install blenderproc)
    python blender_pruefen.py messen               3. vermessen und mit der Wahrheit vergleichen

Jedes Bild wird zweimal gemessen: mit der Tiefe der KI und mit der wahren Tiefe aus Blender. Ist nur das erste falsch,
liegt es am Tiefenmodell; sind beide falsch, liegt es an der Erkennung oder am Code.
"""
import json
import math
import os
import random
import sys

import numpy as np

os.chdir(os.path.dirname(os.path.abspath(__file__)))

from fengshui.modell import Bewohner, Layout, Moebel, Oeffnung, Raum  # noqa: E402
from fengshui.synthetik import Szene, ins_szenensystem  # noqa: E402

ORDNER = os.path.join("ausgabe", "blender")
# Typen, die man auf einem Foto verwechseln darf, ohne dass der Grundriss falsch wird
GLEICH = [{"schrank", "regal", "kommode"}, {"nachttisch", "kommode", "beistelltisch", "hocker"},
          {"schreibtisch", "esstisch"}, {"stuhl", "hocker"}, {"couchtisch", "beistelltisch", "hocker"}, {"sofa", "sessel"}, {"bett"}]
SICHTBAR_AB = 0.008           # Anteil am Bild, ab dem ein Möbel gefunden werden muss
NAH = 0.9                     # m – so nah muss es stehen, um als dasselbe Möbel zu gelten


def zufallszimmer(k: int) -> dict:
    """Zimmer Nr. k (immer gleich): Maße und Möbel zufällig, gestellt von der Regel-Engine, Kamera in einer freien Ecke."""
    from fengshui.engine import Planner, Profile
    from fengshui.engine.adapter import from_legacy_layout, to_legacy_layout
    rng = random.Random(1000 + k)
    while True:
        typ = rng.choice(["schlafzimmer", "schlafzimmer", "kinderzimmer", "buero", "wohnzimmer"])
        b, t = round(rng.uniform(2.8, 4.8), 2), round(rng.uniform(3.0, 5.2), 2)
        fb = round(rng.uniform(1.0, 1.7), 2)
        wand = rng.choice(["oben", "links", "rechts"])
        L = b if wand == "oben" else t
        raum = Raum(f"B{k}", b, t, typ, round(rng.uniform(2.4, 2.7), 2), [
            Oeffnung("tuer", "unten", round(rng.choice([0.15, b - 1.05]), 2), 0.9, hoehe=2.0),
            Oeffnung("fenster", wand, round(rng.uniform(0.4, L - fb - 0.3), 2), fb, bruestung=0.9, hoehe=1.3)])
        eigen = {"schlafzimmer": [("bett", rng.choice([1.4, 1.6, 1.8]) + .05, 2.05, .5), ("schrank", rng.uniform(1, 2), .6, rng.uniform(1.9, 2.2))],
                 "kinderzimmer": [("bett", rng.choice([.9, 1.0]) + .05, 2.05, .45), ("schrank", rng.uniform(.8, 1.2), .55, 1.9), ("schreibtisch", rng.uniform(1, 1.3), .6, .74)],
                 "buero": [("schreibtisch", rng.uniform(1.2, 1.6), .7, .74)], "wohnzimmer": [("sofa", rng.uniform(1.6, 2.2), .92, .82)]}[typ]
        start = Layout(raum, [Moebel(a, round(x, 2), y, round(z, 2), a.capitalize(), 1, 1, 0) for a, x, y, z in eigen], Bewohner())
        eng = from_legacy_layout(start, status="movable")
        plan = Planner().plan(eng.room, list(eng.furniture), Profile(sleepers=1, wants_plants=False), explain=False)
        if not plan.feasible:
            continue
        erlaubt = {"bett", "schrank", "kommode", "regal", "nachttisch", "schreibtisch", "stuhl", "sofa", "couchtisch", "esstisch"}
        moebel = [m for m in to_legacy_layout(plan.layout).moebel if m.typ in erlaubt]
        if typ != "buero" and rng.random() < .5:                           # der Holzhocker, der früher verloren ging
            moebel.append(Moebel("hocker", .38, .38, .46, "Hocker", 0, 0, 0))
            for _ in range(200):
                h = moebel[-1]
                h.x, h.y = rng.uniform(.3, b - .3), rng.uniform(1.2, t - .3)
                r1 = h.rechteck
                if all(r1[2] + .1 < q[0] or q[2] + .1 < r1[0] or r1[3] + .1 < q[1] or q[3] + .1 < r1[1]
                       for q in (m.rechteck for m in moebel[:-1])):
                    break
            else:
                moebel.pop()
        ecken = [(.3, .3), (b - .3, .3), (.3, t - .3), (b - .3, t - .3)]
        rng.shuffle(ecken)
        for x, y in ecken:                                                 # wo könnte man stehen und viel sehen?
            if any(q[0] - .3 < x < q[2] + .3 and q[1] - .3 < y < q[3] + .3 for q in (m.rechteck for m in moebel)):
                continue
            ziel = (x + (b / 2 - x) * 1.6, y + (t / 2 - y) * 1.6, .55)
            w0, halb = math.atan2(ziel[1] - y, ziel[0] - x), math.radians(33)
            drin = [m for m in moebel if abs((math.atan2(m.y - y, m.x - x) - w0 + math.pi) % (2 * math.pi) - math.pi) < halb]
            if len(drin) >= max(2, len(moebel) - 2):
                return {"name": f"zimmer_{k:02d}", "raum": {"typ": typ, "breite": b, "tiefe": t, "hoehe": raum.hoehe, "oeffnungen": [
                    {"typ": o.typ, "wand": o.wand, "von": o.von, "breite": o.breite, "bruestung": o.bruestung, "hoehe": o.hoehe}
                    for o in raum.oeffnungen]},
                    "moebel": [{"typ": m.typ, "name": m.name, "breite": round(m.breite, 3), "tiefe": round(m.tiefe, 3), "hoehe": m.hoehe,
                                "x": round(m.x, 3), "y": round(m.y, 3), "rot": m.rot,
                                "kopfteil": rng.choice([0, .4]) if m.typ == "bett" else 0} for m in moebel],
                    "kamera": [x, y, round(rng.uniform(1.35, 1.6), 2)], "ziel": [round(z, 3) for z in ziel], "blickwinkel": 72.0}


def als_szene(s: dict) -> Szene:
    r = s["raum"]
    raum = Raum(s["name"], r["breite"], r["tiefe"], r.get("typ", "schlafzimmer"), r["hoehe"],
                [Oeffnung(o["typ"], o["wand"], o["von"], o["breite"], bruestung=o["bruestung"], hoehe=o["hoehe"]) for o in r["oeffnungen"]])
    return Szene(s["name"], raum, [Moebel(m["typ"], m["breite"], m["tiefe"], m["hoehe"], m["name"], m["x"], m["y"], m["rot"])
                                   for m in s["moebel"]], tuple(s["kamera"]), tuple(s["ziel"]), s["blickwinkel"])


def moebel_masken(s: dict, tiefe: np.ndarray) -> np.ndarray:
    """Welches Möbel (10 + Nummer) zeigt jedes Pixel? Aus der wahren Tiefe: Bildpunkt → Punkt im Raum → in welchem Möbel?"""
    H, W = tiefe.shape
    f = W / 2 / math.tan(math.radians(s["blickwinkel"]) / 2)
    vor = np.subtract(s["ziel"], s["kamera"]); vor = vor / np.linalg.norm(vor)
    rechts = np.cross(vor, [0, 0, 1]); rechts = rechts / np.linalg.norm(rechts)
    unten = np.cross(vor, rechts)
    Y, X = np.indices((H, W))
    z = tiefe[..., None]
    P = np.asarray(s["kamera"]) + z * (vor + (X[..., None] + .5 - W / 2) / f * rechts + (Y[..., None] + .5 - H / 2) / f * unten)
    seg = np.zeros((H, W), np.uint8)
    for i, m in enumerate(s["moebel"]):
        b, t = (m["breite"], m["tiefe"]) if m["rot"] % 180 == 0 else (m["tiefe"], m["breite"])
        seg[(abs(P[..., 0] - m["x"]) < b / 2 + .04) & (abs(P[..., 1] - m["y"]) < t / 2 + .04) & (P[..., 2] > .02)
            & (P[..., 2] < m["hoehe"] + m.get("kopfteil", 0) + .25)] = 10 + i
    return seg


def vergleichen(s: dict, v, seg: np.ndarray) -> dict:
    sz = als_szene(s)
    gemessen, (b, t) = ins_szenensystem(sz, v)
    frei = list(gemessen.values())
    zeilen = []
    for i, m in sorted(enumerate(sz.moebel), key=lambda im: -(seg == 10 + im[0]).sum()):
        anteil = float((seg == 10 + i).mean())
        kand = [g for g in frei if any(m.typ in gr and g.typ in gr for gr in GLEICH) or g.typ == m.typ]
        g = min(kand, key=lambda g: math.hypot(g.x - m.x, g.y - m.y), default=None)
        ok = g is not None and math.hypot(g.x - m.x, g.y - m.y) <= NAH
        if ok:
            frei.remove(g)
        if anteil < SICHTBAR_AB or m.typ == "stuhl":   # kaum zu sehen: muss nicht gefunden werden, ist aber auch nicht
            continue                                   # erfunden; Stühle zeichnet die App mit dem Tisch
        zeilen.append({"name": m.name, "typ": m.typ, "anteil": round(anteil, 3), "gefunden": ok, "als": g.typ if ok else None,
                       "wahr": (m.breite, m.tiefe, m.rot), "gemessen": (g.breite, g.tiefe, g.rot) if ok else None})
    return {"name": s["name"], "raumtyp": sz.raum.raumtyp, "raum_wahr": (sz.raum.breite, sz.raum.tiefe), "raum": (b, t), "moebel": zeilen,
            "erfunden": [g.typ for g in frei if not g.ist_wandobjekt and g.typ not in ("stuhl", "tischleuchte")],
            "unsicher": [m.typ for m in v.layout.moebel if m.unsicher]}


def glas_einsetzen(tiefe: np.ndarray) -> np.ndarray:
    """Durchs Fenster sieht Blender bis ins Unendliche. Eine Glasscheibe einsetzen: 1/Tiefe ist auf einer Ebene linear im
    Bild, darum reicht eine Ausgleichsebene durch den Fensterrahmen."""
    import cv2
    t = np.nan_to_num(tiefe.astype(float), posinf=1e9)
    n, lab = cv2.connectedComponents((t > 15).astype(np.uint8))
    Y, X = np.indices(t.shape)
    for k in range(1, n):
        m = lab == k
        ring = (cv2.dilate(m.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0) & (t <= 15)
        A = np.c_[X[ring], Y[ring], np.ones(ring.sum())]
        c = np.linalg.lstsq(A, 1 / t[ring], rcond=None)[0]
        t[m] = 1 / np.clip(c[0] * X[m] + c[1] * Y[m] + c[2], 1 / 15, 2)
    return t


def bericht(alle: list[dict], titel: str) -> None:
    print(f"\n== {titel}")
    for e in alle:
        fehlt = [m["typ"] for m in e["moebel"] if not m["gefunden"]]
        bett = next((m for m in e["moebel"] if m["typ"] == "bett" and m["gefunden"]), None)
        print(f"{e['name']} {e['raumtyp']:12s} Raum {e['raum_wahr'][0]:.2f}×{e['raum_wahr'][1]:.2f} → {e['raum'][0]:.2f}×{e['raum'][1]:.2f}"
              + (f"  Bett {bett['wahr'][0]:.2f}×{bett['wahr'][1]:.2f}/{bett['wahr'][2]}° → {bett['gemessen'][0]:.2f}×{bett['gemessen'][1]:.2f}/{bett['gemessen'][2]}°" if bett else "")
              + (f"  fehlt: {fehlt}" if fehlt else "") + (f"  erfunden: {e['erfunden']}" if e["erfunden"] else "")
              + (f"  (unsicher: {e['unsicher']})" if e["unsicher"] else ""))
    m = [x for e in alle for x in e["moebel"]]
    raum = [abs(a - w) / w for e in alle for a, w in zip(e["raum"], e["raum_wahr"])]
    betten = [x for x in m if x["typ"] == "bett" and x["gefunden"]]
    print(f"Möbel gefunden {sum(x['gefunden'] for x in m)}/{len(m)}, erfunden {sum(len(e['erfunden']) for e in alle)} · "
          f"Raummaß Fehler Median {np.median(raum):.0%}, größter {max(raum):.0%}")
    if betten:
        print(f"Bett: Breite Fehler Median {np.median([abs(x['gemessen'][0] - x['wahr'][0]) for x in betten]) * 100:.0f} cm, Länge "
              f"{np.median([abs(x['gemessen'][1] - x['wahr'][1]) for x in betten]) * 100:.0f} cm, Drehung richtig "
              f"{sum(x['gemessen'][2] % 360 == x['wahr'][2] % 360 for x in betten)}/{len(betten)}")


def messen(namen: list[str]) -> None:
    from fengshui import foto3d
    szenen = [s for s in json.load(open(os.path.join(ORDNER, "szenen.json"), encoding="utf-8")) if not namen or s["name"] in namen]
    ki_tiefe, erg = foto3d.schaetze_tiefe, {"ki": [], "wahr": []}
    for s in szenen:
        bild = os.path.join(ORDNER, s["name"] + ".jpg")
        if not os.path.exists(bild):
            continue
        d = np.load(bild[:-4] + ".npz")
        wahr = glas_einsetzen(d["tiefe"])
        for art in erg:
            foto3d.schaetze_tiefe = ki_tiefe if art == "ki" else (lambda rgb, *a, **k: wahr)
            try:
                v, _, _ = foto3d.zimmer_aus_foto(bild, s["raum"].get("typ", "auto"), fov_grad=s["blickwinkel"], foto_von_tuer=True,
                                                 randobjekte_fest=False)
            finally:
                foto3d.schaetze_tiefe = ki_tiefe
            erg[art].append(vergleichen(s, v, moebel_masken(s, wahr)))
            v.protokoll.speichern(bild[:-4] + f"_{art}.txt")
        print("vermessen:", s["name"], flush=True)
    json.dump(erg, open(os.path.join(ORDNER, "ergebnis.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    bericht(erg["ki"], "Ganze Kette (KI-Erkennung + KI-Tiefe) – so arbeitet die App")
    bericht(erg["wahr"], "KI-Erkennung + WAHRE Tiefe – was dann noch falsch ist, liegt an Erkennung oder Code")


if __name__ == "__main__":
    os.makedirs(ORDNER, exist_ok=True)
    if sys.argv[1:2] == ["szenen"]:
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 16
        json.dump([zufallszimmer(k) for k in range(n)], open(os.path.join(ORDNER, "szenen.json"), "w", encoding="utf-8"), indent=1)
        print(f"{n} Zimmer → {ORDNER}/szenen.json")
    elif sys.argv[1:2] == ["messen"]:
        messen(sys.argv[2:])
    else:
        print(__doc__)
