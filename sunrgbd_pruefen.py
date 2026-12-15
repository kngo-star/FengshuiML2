"""
▶ Wie genau ist die App auf ECHTEN Fotos? Vergleich mit SUN RGB-D (Kinect-Fotos mit eingetragenen Möbelboxen).

    python sunrgbd_pruefen.py auswahl ~/Downloads/SUNRGBD.zip     Zimmer zufällig wählen → daten/sunrgbd_auswahl.zip
    python sunrgbd_pruefen.py messen lernen                       Hälfte 1: hier darf man Fehler suchen und beheben
    python sunrgbd_pruefen.py messen test                         Hälfte 2: NUR für die Endzahl, nie daran einstellen

Daten: https://rgbd.cs.princeton.edu (Song, Lichtenberg, Xiao, CVPR 2015 – bei Nutzung samt NYUv2, B3DO und SUN3D zitieren).
Die Daten bleiben in daten/ und kommen nicht ins Repo.
"""
import hashlib
import io
import json
import math
import os
import re
import sys
import zipfile

AUSWAHL = os.path.join("daten", "sunrgbd_auswahl.zip")
ANZAHL = {"bedroom": 36, "living_room": 12, "home_office": 4, "office": 8}
RAUMTYP = {"bedroom": "schlafzimmer", "living_room": "wohnzimmer", "home_office": "buero", "office": "buero"}
TYPEN = {"bed": "bett", "night_stand": "nachttisch", "nightstand": "nachttisch", "desk": "schreibtisch", "coffee_table": "couchtisch", "endtable": "beistelltisch",
         "end_table": "beistelltisch", "side_table": "beistelltisch", "table": "esstisch", "dining_table": "esstisch", "sofa": "sofa", "sofa_chair": "sessel",
         "ottoman": "hocker", "stool": "hocker", "wardrobe": "schrank", "closet": "schrank", "cabinet": "schrank", "dresser": "kommode",
         "drawer": "kommode", "chest": "kommode", "bookshelf": "regal", "shelf": "regal", "piano": "klavier"}
GLEICH = [{"schrank", "regal", "kommode"}, {"nachttisch", "kommode", "beistelltisch", "hocker"}, {"couchtisch", "beistelltisch", "hocker"},
          {"schreibtisch", "esstisch", "couchtisch", "beistelltisch"}, {"sofa", "sessel"}]
NAH = 0.8                    # m (plus halbe Möbellänge) – so nah muss es stehen, um als dasselbe Möbel zu gelten


def _boxen(roh: bytes) -> list[dict]:
    """Möbelboxen im aufrechten Kamerasystem: rechts / vorn von der Kamera, lange und kurze Seite, Oberkante (m)."""
    out = []
    for o in json.loads(roh.decode("utf-8", "replace")).get("objects", []):
        if not o or not o.get("polygon"):
            continue
        typ = TYPEN.get(re.sub(r"[ :].*$", "", o["name"].strip().lower().replace(" ", "_")))
        p = o["polygon"][0]
        if typ is None or not p.get("rectangle") or len(p["X"]) != 4:
            continue
        X, Z = p["X"], p["Z"]
        a, b = math.dist((X[0], Z[0]), (X[1], Z[1])), math.dist((X[1], Z[1]), (X[2], Z[2]))
        if min(a, b) < 0.15:
            continue
        out.append({"typ": typ, "lang": max(a, b), "kurz": min(a, b), "hoehe": abs(p["Ymax"] - p["Ymin"]), "rechts": sum(X) / 4, "vorn": sum(Z) / 4})
    return out


def auswahl(quelle: str) -> None:
    z = zipfile.ZipFile(quelle)
    namen = z.namelist()
    nach = {}
    for n in namen:
        t = n.split("/annotation3Dfinal/")
        if len(t) == 2 and t[1] == "index.json":
            nach[t[0]] = {}
    for n in namen:
        for teil, k in (("/image/", "bild"), ("/depth_bfx/", "tiefe"), ("/extrinsics/", "lage")):
            t = n.split(teil)
            if len(t) == 2 and t[1] and t[0] in nach:
                nach[t[0]][k] = n
    ordner = sorted(nach, key=lambda o: hashlib.md5(o.encode()).hexdigest())           # zufällig, aber immer gleich
    offen, gewaehlt, reihen = dict(ANZAHL), [], set()
    for o in ordner:
        reihe = re.sub(r"(_\d+|/\d{6,}.*|\d{2})$", "", o.split("/frame")[0]) if "sun3d" in o or "kinect2data" in o else o
        if len(nach[o]) < 3 or reihe in reihen:                                       # nicht zweimal dasselbe Zimmer
            continue
        try:
            szene = z.read(o + "/scene.txt").decode().strip()
            if offen.get(szene, 0) <= 0:
                continue
            boxen = _boxen(z.read(o + "/annotation3Dfinal/index.json"))
        except (KeyError, ValueError):
            continue
        if len(boxen) < 2 or (szene == "bedroom" and not any(b["typ"] == "bett" for b in boxen)):
            continue
        offen[szene] -= 1
        reihen.add(reihe)
        gewaehlt.append({"ordner": o, "szene": szene, "teil": "lernen" if len(gewaehlt) % 2 == 0 else "test", **nach[o]})
        if not any(offen.values()):
            break
    os.makedirs("daten", exist_ok=True)
    with zipfile.ZipFile(AUSWAHL, "w") as ziel:
        ziel.writestr("auswahl.json", json.dumps(gewaehlt, indent=1))
        for g in gewaehlt:
            for d in (g["bild"], g["tiefe"], g["lage"], g["ordner"] + "/annotation3Dfinal/index.json", g["ordner"] + "/annotation3Dlayout/index.json",
                      g["ordner"] + "/intrinsics.txt"):
                if d in z.NameToInfo:
                    ziel.writestr(d, z.read(d))
    print(f"{len(gewaehlt)} Zimmer → {AUSWAHL} ({os.path.getsize(AUSWAHL) / 1e6:.0f} MB), nicht voll: { {k: v for k, v in offen.items() if v} }")


def gemessen(v) -> list[dict]:
    """Möbel der App im selben System: rechts / vorn von der Kamera."""
    n = math.hypot(*v.kamera_blick)
    bx, by = v.kamera_blick[0] / n, v.kamera_blick[1] / n
    out = []
    for m in v.layout.moebel:
        if m.ist_wandobjekt or m.ist_deckenobjekt:
            continue
        dx, dy = m.x - v.kamera_pos[0], m.y - v.kamera_pos[1]
        out.append({"typ": m.typ, "lang": max(m.breite, m.tiefe), "kurz": min(m.breite, m.tiefe), "hoehe": m.hoehe,
                    "rechts": dx * by - dy * bx, "vorn": dx * bx + dy * by, "laengs_vorn": (m.rot % 180 == 0) == (abs(by) > abs(bx))})
    return out


def zuordnen(wahr: list[dict], app: list[dict]) -> list[tuple]:
    frei, paare = list(app), []
    for w in sorted(wahr, key=lambda w: -w["lang"] * w["kurz"]):
        d = lambda g: math.hypot(g["rechts"] - w["rechts"], g["vorn"] - w["vorn"])     # noqa: E731
        kand = [g for g in frei if (g["typ"] == w["typ"] or any(w["typ"] in s and g["typ"] in s for s in GLEICH)) and d(g) < NAH + w["lang"] / 2]
        g = min(kand, key=d, default=None)
        if g:
            frei.remove(g)
        paare.append((w, g))
    return paare


def messen(teil: str) -> None:
    import tempfile

    import numpy as np
    from PIL import Image

    from fengshui import foto3d
    z = zipfile.ZipFile(AUSWAHL)
    ki, letzte, alle = foto3d.schaetze_tiefe, {}, []

    def merken(rgb, *a, **k):
        letzte["t"] = ki(rgb, *a, **k)
        return letzte["t"]
    foto3d.schaetze_tiefe = merken
    for nr, g in enumerate(json.loads(z.read("auswahl.json"))):
        if g["teil"] != teil:
            continue
        bild = Image.open(io.BytesIO(z.read(g["bild"]))).convert("RGB")
        fx = float(z.read(g["ordner"] + "/intrinsics.txt").split()[0])
        fov = math.degrees(2 * math.atan(bild.width / 2 / fx))
        with tempfile.TemporaryDirectory() as o:
            pfad = os.path.join(o, f"sun{nr:02d}.jpg")
            bild.save(pfad, quality=95)
            try:
                v, _, _ = foto3d.zimmer_aus_foto(pfad, RAUMTYP[g["szene"]], fov_grad=fov, foto_von_tuer=True, randobjekte_fest=False)
            except Exception as e:                                                     # ein Absturz ist auch ein Ergebnis
                print(f"{nr:2d} {g['szene']:12s} FEHLER {e.__class__.__name__}: {str(e)[:90]}", flush=True)
                alle.append({"nr": nr, "fehler": str(e)})
                continue
        roh = np.asarray(Image.open(io.BytesIO(z.read(g["tiefe"])))).astype(np.uint16)
        sensor = ((roh >> 3) | (roh << 13)).astype(float) / 1000
        t = np.asarray(Image.fromarray(letzte["t"].astype(np.float32)).resize((sensor.shape[1], sensor.shape[0])))
        ok = (sensor > .5) & (sensor < 8)
        q = t[ok] / sensor[ok]
        boxen = [b for b in _boxen(z.read(g["ordner"] + "/annotation3Dfinal/index.json")) if b["vorn"] < 6]
        paare = zuordnen(boxen, gemessen(v))
        e = {"nr": nr, "szene": g["szene"], "ordner": g["ordner"], "fov": fov, "tiefe_faktor": float(np.median(q)), "skala": v.skalierung,
             "app_faktor": float(np.median(q)) * v.skalierung, "paare": paare, "kamerahoehe": v.kamerahoehe, "stimmen": v.stimmen,
             "raum": (v.layout.raum.breite, v.layout.raum.tiefe)}
        alle.append(e)
        bett = next(((w, m) for w, m in paare if w["typ"] == "bett" and m), None)
        print(f"{nr:2d} {g['szene']:12s} gefunden {sum(m is not None for _, m in paare)}/{len(paare)}  Maßstab KI ×{e['tiefe_faktor']:.2f} → App ×{e['app_faktor']:.2f}"
              + (f"  Bett {bett[0]['kurz']:.2f}×{bett[0]['lang']:.2f} → {bett[1]['kurz']:.2f}×{bett[1]['lang']:.2f}" if bett else "")
              + f"  fehlt: {[w['typ'] for w, m in paare if not m]}", flush=True)
        if "fengshui_merken" in globals():
            globals()["fengshui_merken"](nr, g, v, sensor, boxen, letzte["t"])
    foto3d.schaetze_tiefe = ki
    bericht(alle, teil)


def bericht(alle: list[dict], teil: str) -> None:
    import numpy as np
    gut = [e for e in alle if "paare" in e]
    p = [x for e in gut for x in e["paare"]]
    print(f"\n== SUN RGB-D „{teil}“: {len(gut)} Fotos vermessen, {len(alle) - len(gut)} abgestürzt")
    print(f"Möbel gefunden {sum(m is not None for _, m in p)}/{len(p)}")
    for t in sorted({w["typ"] for w, _ in p}):
        q = [(w, m) for w, m in p if w["typ"] == t]
        tr = [(w, m) for w, m in q if m]
        print(f"   {t:13s} {len(tr):2d}/{len(q):2d}" + (f"   lange Seite Fehler Median {np.median([abs(m['lang'] - w['lang']) for w, m in tr]) * 100:3.0f} cm, kurze "
              f"{np.median([abs(m['kurz'] - w['kurz']) for w, m in tr]) * 100:3.0f} cm" if tr else ""))
    for name, k in (("Tiefenmodell allein", "tiefe_faktor"), ("App (nach Maßstab-Korrektur)", "app_faktor")):
        f = np.array([e[k] for e in gut])
        print(f"Maßstab {name}: Median ×{np.median(f):.2f}, typischer Fehler {np.median(abs(f - 1)):.0%}, größter {max(abs(f - 1)):.0%}")


if __name__ == "__main__":
    if sys.argv[1:2] == ["auswahl"] and len(sys.argv) == 3:
        quelle = os.path.abspath(os.path.expanduser(sys.argv[2]))
        os.chdir(os.path.dirname(os.path.abspath(__file__)))
        auswahl(quelle)
    elif sys.argv[1:2] == ["messen"] and sys.argv[2:] in (["lernen"], ["test"]):
        os.chdir(os.path.dirname(os.path.abspath(__file__)))
        messen(sys.argv[2])
    else:
        print(__doc__)
