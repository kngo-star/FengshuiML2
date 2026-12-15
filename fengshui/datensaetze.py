"""
Einleser für zwei Forschungsdatensätze – die Daten selbst liegen NICHT im Projekt und dürfen nicht weitergegeben werden.

    3D-FRONT + 3D-FUTURE   eingerichtete CAD-Wohnungen → Räume und Möbel in unserem Format (zum Rendern und Vergleichen)
    ScanNet                echte, gescannte Zimmer     → Möbelmaße aus den Scans

Zugang: Nutzungsbedingungen selbst unterschreiben (Links in datensaetze_pruefen.py). Formate nach den offiziellen Repos
MIT-SPARK/ThreedFront bzw. facebookresearch/votenet (scannet/load_scannet_data.py).
"""
from __future__ import annotations

import json
import math
import os
from typing import Iterator, Optional

import numpy as np

# 3D-FUTURE „category“ (klein geschrieben, Teilwort) → unser Typ; Reihenfolge zählt
FUTURE_TYPEN = [("bunk bed", "etagenbett"), ("king-size bed", "bett"), ("single bed", "bett"), ("double bed", "bett"), ("nightstand", "nachttisch"),
                ("wardrobe", "schrank"), ("bookcase", "regal"), ("shelf", "regal"), ("sideboard", "kommode"), ("drawer chest", "kommode"),
                ("tv stand", "kommode"), ("coffee table", "couchtisch"), ("corner/side table", "beistelltisch"), ("dining table", "esstisch"),
                ("desk", "schreibtisch"), ("dressing table", "schreibtisch"), ("dining chair", "stuhl"), ("office chair", "stuhl"),
                ("stool", "hocker"), ("sofa", "sofa"), ("armchair", "sessel"), ("lounge chair", "sessel")]
SCANNET_TYPEN = {"bed": "bett", "nightstand": "nachttisch", "desk": "schreibtisch", "coffee table": "couchtisch", "end table": "beistelltisch",
                 "dining table": "esstisch", "couch": "sofa", "armchair": "sessel", "chair": "stuhl", "office chair": "stuhl", "stool": "hocker",
                 "ottoman": "hocker", "wardrobe": "schrank", "wardrobe closet": "schrank", "wardrobe cabinet": "schrank", "dresser": "kommode",
                 "bookshelf": "regal", "piano": "klavier"}
SCHIEF = 10.0             # Grad – stärker gedrehte Möbel kennt unser Grundriss nicht
RECHTECKIG = 0.92         # Bodenfläche / Rechteck: kleiner = verwinkelter Raum


def _future_typ(kategorie: Optional[str]) -> Optional[str]:
    k = (kategorie or "").lower()
    return next((t for teil, t in FUTURE_TYPEN if teil in k), None)


def _obj_kasten(pfad: str) -> np.ndarray:
    """(min, max) der Eckpunkte einer .obj-Datei."""
    with open(pfad, encoding="utf-8", errors="ignore") as f:
        p = np.array([[float(w) for w in z.split()[1:4]] for z in f if z.startswith("v ")])
    return np.stack([p.min(0), p.max(0)])


def _drehung(q) -> float:
    """Winkel um die Hochachse (Grad) aus dem Quaternion [x, y, z, w]."""
    return math.degrees(2 * math.atan2(q[1], q[3]))


def front3d_zimmer(json_pfad: str, future_ordner: str, kaesten: Optional[dict] = None) -> Iterator[dict]:
    """Rechteckige Räume einer 3D-FRONT-Wohnung als {name, raum, moebel} wie in blender_pruefen.py.

    3D-FRONT: y = Höhe, Boden = x/z, Möbel schauen nach +z. Unser Grundriss: X = x, Y = −z (sonst wäre er gespiegelt)."""
    with open(json_pfad, encoding="utf-8") as f:
        d = json.load(f)
    with open(os.path.join(future_ordner, "model_info.json"), encoding="utf-8") as f:
        kategorie = {m["model_id"]: m.get("category") for m in json.load(f)}
    kaesten = {} if kaesten is None else kaesten
    moebel = {m["uid"]: m for m in d["furniture"] if m.get("valid")}
    netze = {m["uid"]: m for m in d["mesh"]}
    for r in d["scene"]["room"]:
        boden, oeffnungen, stuecke, ok = [], [], [], True
        for c in r["children"]:
            if c["ref"] in netze:
                n = netze[c["ref"]]
                p = np.asarray(n["xyz"], float).reshape(-1, 3) * np.asarray(c.get("scale", [1, 1, 1])) + np.asarray(c.get("pos", [0, 0, 0]))
                p = np.stack([p[:, 0], -p[:, 2], p[:, 1]], 1)
                if n["type"] == "Floor":
                    boden.append((p, np.asarray(n["faces"], int).reshape(-1, 3)))
                elif n["type"] in ("Door", "Window", "BayWindow"):
                    oeffnungen.append((n["type"], p.min(0), p.max(0)))
            elif c["ref"] in moebel:
                jid = moebel[c["ref"]]["jid"]
                typ, pfad = _future_typ(kategorie.get(jid)), os.path.join(future_ordner, jid, "raw_model.obj")
                if typ is None or not os.path.exists(pfad):
                    continue
                if jid not in kaesten:
                    kaesten[jid] = _obj_kasten(pfad)
                lo, hi = kaesten[jid] * np.asarray(c["scale"])
                w = _drehung(c["rot"])
                rot = (180 - w) % 360
                if abs(rot - 90 * round(rot / 90)) > SCHIEF:
                    ok = False
                    break
                mx, mz, s, co = (lo[0] + hi[0]) / 2, (lo[2] + hi[2]) / 2, math.sin(math.radians(w)), math.cos(math.radians(w))
                stuecke.append({"typ": typ, "breite": hi[0] - lo[0], "tiefe": hi[2] - lo[2], "hoehe": c["pos"][1] + hi[1],
                                "x": c["pos"][0] + mx * co + mz * s, "y": -(c["pos"][2] - mx * s + mz * co), "rot": int(90 * round(rot / 90)) % 360})
        if not ok or not boden or not stuecke:
            continue
        alle = np.concatenate([p for p, _ in boden])
        lo, hi = alle.min(0), alle.max(0)
        flaeche = sum(0.5 * abs(np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]])[:, 2]).sum() for p, f in boden)
        B, T = float(hi[0] - lo[0]), float(hi[1] - lo[1])
        if flaeche < RECHTECKIG * B * T or flaeche > 1.02 * B * T:          # verwinkelt oder Flächen doppelt
            continue
        raum = {"typ": r["type"], "breite": round(B, 3), "tiefe": round(T, 3), "hoehe": 2.6, "oeffnungen": []}
        for art, a, b in oeffnungen:
            a, b = a - [lo[0], lo[1], lo[2]], b - [lo[0], lo[1], lo[2]]
            m = (a + b) / 2
            wand = min({"links": abs(m[0]), "rechts": abs(B - m[0]), "unten": abs(m[1]), "oben": abs(T - m[1])}.items(), key=lambda k: k[1])[0]
            i = 0 if wand in ("unten", "oben") else 1
            raum["oeffnungen"].append({"typ": "tuer" if art == "Door" else "fenster", "wand": wand, "von": round(float(max(a[i], 0)), 2),
                                       "breite": round(float(b[i] - a[i]), 2), "bruestung": round(float(a[2]), 2) if art != "Door" else 0.0,
                                       "hoehe": round(float(b[2] - a[2]), 2)})
        for k, m in enumerate(stuecke):
            m.update(name=f"{m['typ'].capitalize()} {k + 1}", x=round(float(m["x"] - lo[0]), 3), y=round(float(m["y"] - lo[1]), 3),
                     breite=round(float(m["breite"]), 3), tiefe=round(float(m["tiefe"]), 3), hoehe=round(float(m["hoehe"]), 3), kopfteil=0)
        yield {"name": r["instanceid"].replace("/", "_"), "raum": raum, "moebel": stuecke}


# ---------------------------------------------------------------------------------------------- ScanNet
_PLY = {"float": "<f4", "float32": "<f4", "double": "<f8", "uchar": "u1", "uint8": "u1", "char": "i1", "int": "<i4", "uint": "<u4", "short": "<i2", "ushort": "<u2"}


def ply_punkte(pfad: str) -> np.ndarray:
    """Eckpunkte (n × 3) einer binären PLY-Datei."""
    with open(pfad, "rb") as f:
        felder, n, im_vertex = [], 0, False
        while (z := f.readline().decode("ascii").split()) != ["end_header"]:
            if z[0] == "format" and z[1] != "binary_little_endian":
                raise ValueError(f"{pfad}: nur binary_little_endian")
            if z[0] == "element":
                im_vertex = z[1] == "vertex"
                n = int(z[2]) if im_vertex else n
            elif z[0] == "property" and im_vertex:
                felder.append((z[2], _PLY[z[1]]))
        d = np.frombuffer(f.read(n * np.dtype(felder).itemsize), dtype=felder, count=n)
    return np.stack([d["x"], d["y"], d["z"]], 1).astype(float)


def scannet_moebel(ordner: str) -> list[dict]:
    """Möbel eines ScanNet-Scans (scans/sceneXXXX_XX) mit ihren Maßen in Metern: lang, kurz (gedrehtes Rechteck), hoehe."""
    import cv2
    s = os.path.basename(os.path.normpath(ordner))
    p = ply_punkte(os.path.join(ordner, f"{s}_vh_clean_2.ply"))
    txt = os.path.join(ordner, f"{s}.txt")
    if os.path.exists(txt):
        for z in open(txt, encoding="utf-8"):
            if z.startswith("axisAlignment"):
                m = np.array([float(w) for w in z.split("=")[1].split()]).reshape(4, 4)
                p = p @ m[:3, :3].T + m[:3, 3]
    with open(os.path.join(ordner, f"{s}_vh_clean_2.0.010000.segs.json"), encoding="utf-8") as f:
        seg = np.asarray(json.load(f)["segIndices"])
    agg = next(a for a in (f"{s}.aggregation.json", f"{s}_vh_clean.aggregation.json") if os.path.exists(os.path.join(ordner, a)))
    with open(os.path.join(ordner, agg), encoding="utf-8") as f:
        gruppen = json.load(f)["segGroups"]
    boden = np.percentile(p[:, 2], 1)
    out = []
    for g in gruppen:
        typ = SCANNET_TYPEN.get(g["label"].strip().lower())
        q = p[np.isin(seg, g["segments"])] if typ else np.zeros((0, 3))
        if len(q) < 50:
            continue
        _, (a, b), _ = cv2.minAreaRect(q[:, :2].astype(np.float32))
        out.append({"typ": typ, "lang": float(max(a, b)), "kurz": float(min(a, b)), "hoehe": float(np.percentile(q[:, 2], 99) - boden)})
    return out


# ---------------------------------------------------------------------------------------------- Vergleich
def vergleich(stuecke: list[dict], spiel: float = 0.05) -> list[dict]:
    """Passen unsere Grenzen (moebelmasse.json) zu echten Möbeln? Je Typ: Median und Anteil innerhalb [klein, groß]."""
    from .moebelmasse import masse
    out = []
    for typ in sorted({s["typ"] for s in stuecke}):
        m, d = masse(typ), [s for s in stuecke if s["typ"] == typ]
        if m is None:
            continue
        lang = [max(s["lang"], s["kurz"]) if "lang" in s else max(s["breite"], s["tiefe"]) for s in d]
        kurz = [min(s["lang"], s["kurz"]) if "lang" in s else min(s["breite"], s["tiefe"]) for s in d]
        g_lang = (max(m.breite.klein, m.tiefe.klein), max(m.breite.gross, m.tiefe.gross))
        g_kurz = (min(m.breite.klein, m.tiefe.klein), min(m.breite.gross, m.tiefe.gross))
        drin = [g_lang[0] - spiel <= a <= g_lang[1] + spiel and g_kurz[0] - spiel <= b <= g_kurz[1] + spiel for a, b in zip(lang, kurz)]
        out.append({"typ": typ, "anzahl": len(d), "lang": float(np.median(lang)), "kurz": float(np.median(kurz)),
                    "hoehe": float(np.median([s["hoehe"] for s in d])), "passt": float(np.mean(drin)),
                    "grenzen": (g_lang, g_kurz)})
    return out
