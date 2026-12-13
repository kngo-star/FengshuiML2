"""Vergleich unserer Foto-Vermessung mit WildDet3D (Allen AI) und SpatialLM (Manycore).

Beide Modelle brauchen eine NVIDIA-GPU (CUDA). Darum läuft hier nur die Vor- und Nachbereitung:

  1. `exportieren(...)`   – unsere Vermessung eines Fotos als Ordner: Foto, unser.json (Raum, Möbel, Kamera,
                             Geometrie) und punktwolke.ply (Raumkoordinaten, Meter, z nach oben – so erwartet
                             SpatialLM die Eingabe).
  2. WildDet3D/SpatialLM laufen extern (HF-Space bzw. Colab, siehe Ordner `vergleich/`).
  3. `vergleichen(...)`   – liest deren Ergebnisse, rechnet sie in unseren Grundriss um und zeichnet
                             die drei Grundrisse nebeneinander + eine Tabelle (Möbel, Bettrichtung, Raumgröße).

Koordinaten: Raum x = 0..Breite („links“ → „rechts“), y = 0..Tiefe („unten“ → „oben“), z = Höhe über dem Boden.
Kamera (OpenCV): x rechts, y unten, z nach vorn.
"""
from __future__ import annotations

import json
import math
import os
import re
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

# Klassen, nach denen wir die anderen Modelle fragen (englisch) -> unser Typ
KLASSEN = {
    "bed": "bett", "nightstand": "nachttisch", "desk": "schreibtisch", "chair": "stuhl", "stool": "stuhl",
    "sofa": "sofa", "armchair": "sessel", "coffee table": "couchtisch", "table": "esstisch",
    "dining table": "esstisch", "wardrobe": "schrank", "cabinet": "schrank", "dresser": "kommode",
    "bookshelf": "regal", "shelf": "regal", "bookcase": "regal", "piano": "klavier", "keyboard": "klavier",
    "plant": "pflanze", "potted plant": "pflanze", "tv": "tv", "television": "tv", "lamp": "stehleuchte",
    "floor lamp": "stehleuchte", "mirror": "spiegel", "rug": "teppich", "carpet": "teppich",
    "door": "tuer", "window": "fenster", "radiator": "heizkoerper", "curtain": "vorhang",
    "side table": "nachttisch", "tv cabinet": "kommode", "tv stand": "kommode",
}
WILDDET3D_PROMPT = ".".join(["bed", "nightstand", "desk", "chair", "stool", "sofa", "armchair", "coffee table",
                             "dining table", "wardrobe", "dresser", "bookshelf", "piano", "potted plant",
                             "television", "floor lamp", "mirror", "rug", "door", "window", "radiator"])
# SpatialLM kennt eine feste Liste (~60); diese sind für Wohnräume relevant
SPATIALLM_KATEGORIEN = ["bed", "nightstand", "desk", "chair", "sofa", "coffee_table", "dining_table", "wardrobe",
                        "cabinet", "dresser", "bookcase", "shelf", "plants", "tv", "floor_lamp", "mirror", "carpet",
                        "piano", "stool", "side_table", "curtain"]


@dataclass
class Kasten:
    """Ein Möbel als gedrehter Kasten im Grundriss."""
    typ: str
    label: str
    x: float
    y: float
    breite: float          # entlang der eigenen x-Achse
    tiefe: float           # entlang der eigenen y-Achse
    hoehe: float
    winkel: float          # Drehung um z in Grad (0 = Achsen wie der Raum)
    quelle: str
    score: Optional[float] = None
    extra: dict = field(default_factory=dict)

    def ecken(self) -> np.ndarray:
        c, s = math.cos(math.radians(self.winkel)), math.sin(math.radians(self.winkel))
        hx, hy = self.breite / 2, self.tiefe / 2
        lok = np.array([[-hx, -hy], [hx, -hy], [hx, hy], [-hx, hy]])
        return lok @ np.array([[c, s], [-s, c]]) + [self.x, self.y]

    @property
    def laengsachse(self) -> str:
        """'x' oder 'y': entlang welcher Raumachse die lange Seite liegt."""
        w = math.radians(self.winkel)
        lang = (math.cos(w), math.sin(w)) if self.breite >= self.tiefe else (-math.sin(w), math.cos(w))
        return "x" if abs(lang[0]) >= abs(lang[1]) else "y"


# ====================================================================== 1. Export
def _kamera_zu_raum(P: np.ndarray, geo: dict) -> tuple[np.ndarray, np.ndarray]:
    """(N,3) Kamerapunkte -> (N,2) Grundriss + (N,) Höhe, mit unserer Boden-/Wandgeometrie."""
    n, d, e1, e2, rot = (np.asarray(geo[k], float) for k in ("n", "d", "e1", "e2", "rot"))
    h = P @ n + float(d)
    ab = np.stack([P @ e1, P @ e2], -1) @ rot
    return ab - [geo["links"], geo["unten"]], h


def punktwolke(v, rgb: np.ndarray, schritt: int = 2, rand: float = 0.3) -> tuple[np.ndarray, np.ndarray]:
    """Farbige Punktwolke im Raum (Meter, z oben). Ohne „fliegende Pixel“ an Tiefenkanten und ohne das, was durchs
    Fenster nach draußen geht (außerhalb des Raums + `rand`)."""
    from .foto3d import rueckprojektion, tiefen_kante
    tiefe = v.tiefe
    P, vv, uu = rueckprojektion(tiefe, v.kamera, schritt)
    xy, h = _kamera_zu_raum(P, v.geometrie)
    r = v.layout.raum
    ok = ~tiefen_kante(tiefe, vv, uu, schritt)
    ok &= (xy[:, 0] > -rand) & (xy[:, 0] < r.breite + rand) & (xy[:, 1] > -rand) & (xy[:, 1] < r.tiefe + rand)
    ok &= (h > -0.15) & (h < r.hoehe + 0.15)
    pts = np.column_stack([xy[ok], h[ok]]).astype(np.float32)
    return pts, rgb[vv[ok], uu[ok]].astype(np.uint8)


def schreibe_ply(pfad: str, pts: np.ndarray, farben: np.ndarray) -> None:
    kopf = ("ply\nformat binary_little_endian 1.0\n"
            f"element vertex {len(pts)}\n"
            "property float x\nproperty float y\nproperty float z\n"
            "property uchar red\nproperty uchar green\nproperty uchar blue\nend_header\n")
    rec = np.empty(len(pts), dtype=[("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("r", "u1"), ("g", "u1"), ("b", "u1")])
    rec["x"], rec["y"], rec["z"] = pts[:, 0], pts[:, 1], pts[:, 2]
    rec["r"], rec["g"], rec["b"] = farben[:, 0], farben[:, 1], farben[:, 2]
    with open(pfad, "wb") as f:
        f.write(kopf.encode("ascii"))
        f.write(rec.tobytes())


def lies_ply(pfad: str) -> np.ndarray:
    with open(pfad, "rb") as f:
        kopf = b""
        while not kopf.endswith(b"end_header\n"):
            kopf += f.readline()
        n = int(re.search(rb"element vertex (\d+)", kopf).group(1))
        rec = np.frombuffer(f.read(), dtype=[("x", "<f4"), ("y", "<f4"), ("z", "<f4"),
                                              ("r", "u1"), ("g", "u1"), ("b", "u1")], count=n)
    return np.column_stack([rec["x"], rec["y"], rec["z"]])


def unsere_kaesten(lay) -> list[Kasten]:
    out = []
    for m in lay.moebel:
        if m.ist_wandobjekt or getattr(m, "ist_deckenobjekt", False):
            continue
        # unsere Möbel: breite quer zur Blickrichtung, rot = Blickrichtung (0 = +y). Kasten-Winkel: Drehung der
        # eigenen x-Achse (= Breite) gegen die Raum-x-Achse.
        out.append(Kasten(m.typ, m.name, m.x, m.y, m.breite, m.tiefe, m.hoehe, float(m.rot % 180), "unser",
                          extra={"rot": m.rot}))
    return out


def exportieren(foto: str, ordner: str, raumtyp: str = "auto") -> dict:
    """Unsere Vermessung + Punktwolke für den Vergleich in `ordner` schreiben."""
    from PIL import Image
    from .foto3d import kamera_aus_foto, zimmer_aus_foto
    os.makedirs(ordner, exist_ok=True)
    v, erk, _ = zimmer_aus_foto(foto, raumtyp)
    _, rgb = kamera_aus_foto(foto)
    Image.fromarray(rgb).save(os.path.join(ordner, "foto.jpg"), quality=95)
    pts, farben = punktwolke(v, rgb)
    schreibe_ply(os.path.join(ordner, "punktwolke.ply"), pts, farben)
    np.save(os.path.join(ordner, "tiefe.npy"), v.tiefe.astype(np.float32))
    r = v.layout.raum
    k = v.kamera
    geo = {key: (np.asarray(val).tolist() if hasattr(val, "__len__") else float(val))
           for key, val in v.geometrie.items()}
    daten = {
        "raum": {"breite": r.breite, "tiefe": r.tiefe, "hoehe": r.hoehe, "umriss": r.umriss,
                 "oeffnungen": [{"typ": o.typ, "wand": o.wand, "von": o.von, "breite": o.breite}
                                for o in r.oeffnungen]},
        "moebel": [{"typ": m.typ, "name": m.name, "x": m.x, "y": m.y, "breite": m.breite, "tiefe": m.tiefe,
                    "hoehe": m.hoehe, "rot": m.rot} for m in v.layout.moebel if not m.ist_wandobjekt],
        "kamera": {"fx": k.fx, "fy": k.fy, "cx": k.cx, "cy": k.cy, "breite": k.breite, "hoehe": k.hoehe,
                   "pos": list(v.kamera_pos), "blick": list(v.kamera_blick), "hoehe_m": v.kamerahoehe},
        "geometrie": geo,
        "punkte": int(len(pts)),
        "hinweise": v.hinweise,
    }
    with open(os.path.join(ordner, "unser.json"), "w", encoding="utf-8") as f:
        json.dump(daten, f, indent=1, ensure_ascii=False)
    return daten


# ====================================================================== 2. Ergebnisse der anderen Modelle lesen
_ZEILE = re.compile(r"^\s*(\w+)\s*=\s*(Wall|Door|Window|Bbox)\((.*)\)\s*$")


def lies_spatiallm(pfad: str) -> dict:
    """SpatialLM-Ausgabe (eine Zeile je Element, z. B. `bbox_0=Bbox(bed,1.2,0.8,0.25,1.57,2.0,1.4,0.5)`)."""
    waende, oeffnungen, kaesten = {}, [], []
    with open(pfad, encoding="utf-8") as f:
        for zeile in f:
            m = _ZEILE.match(zeile)
            if not m:
                continue
            name, art, args = m.group(1), m.group(2), [a.strip().strip("'\"") for a in m.group(3).split(",")]
            if art == "Wall":
                ax, ay, az, bx, by, bz, hoehe, dicke = (float(a) for a in args[:8])
                waende[name] = ((ax, ay), (bx, by), hoehe)
            elif art in ("Door", "Window"):
                oeffnungen.append({"typ": "tuer" if art == "Door" else "fenster", "wand": args[0],
                                   "pos": (float(args[1]), float(args[2]), float(args[3])),
                                   "breite": float(args[4]), "hoehe": float(args[5])})
            else:
                label = args[0]
                x, y, z, winkel, sx, sy, sz = (float(a) for a in args[1:8])
                typ = KLASSEN.get(label.replace("_", " "), label)
                kaesten.append(Kasten(typ, label, x, y, sx, sy, sz, math.degrees(winkel), "spatiallm"))
    return {"waende": waende, "oeffnungen": oeffnungen, "kaesten": kaesten}


def _quat_zu_matrix(w, x, y, z) -> np.ndarray:
    n = math.sqrt(w * w + x * x + y * y + z * z) or 1.0
    w, x, y, z = w / n, x / n, y / n, z / n
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def wilddet3d_kaesten(boxen: list[dict], geo: dict, halbe_masse: bool = False) -> list[Kasten]:
    """WildDet3D-Kästen (Kamerakoordinaten: Mitte xyz, Maße, Quaternion wxyz) -> Grundriss.
    Jede Box: {"label", "score", "box": [cx, cy, cz, d1, d2, d3, qw, qx, qy, qz]}.
    Wir nehmen die 8 Ecken, rechnen sie in den Raum um und legen den kleinsten gedrehten Kasten darum."""
    import cv2
    out = []
    for b in boxen:
        c = np.array(b["box"][:3], float)
        d = np.array(b["box"][3:6], float) * (1.0 if halbe_masse else 0.5)
        R = _quat_zu_matrix(*b["box"][6:10])
        ecken = np.array([[sx, sy, sz] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]) * d
        P = ecken @ R.T + c
        xy, h = _kamera_zu_raum(P, geo)
        (mx, my), (w, t), ang = cv2.minAreaRect(xy.astype(np.float32))
        label = b.get("label", "?")
        out.append(Kasten(KLASSEN.get(label, label), label, float(mx), float(my), float(w), float(t),
                          float(h.max() - max(h.min(), 0.0)), float(ang), "wilddet3d", b.get("score")))
    return out


# ====================================================================== 3. Vergleichen
def bett_zusammenfassung(k: list[Kasten]) -> str:
    betten = [x for x in k if x.typ == "bett"]
    if not betten:
        return "kein Bett"
    b = max(betten, key=lambda x: x.breite * x.tiefe)
    return f"{max(b.breite, b.tiefe):.2f} × {min(b.breite, b.tiefe):.2f} m, Längsachse {b.laengsachse}"


def zeichne_vergleich(unser: dict, andere: dict[str, list[Kasten]], datei: str, titel: str = "",
                      foto: Optional[str] = None, spatiallm_waende: Optional[dict] = None) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon, Rectangle

    spalten = 1 + len(andere) + (1 if foto else 0)
    fig, achsen = plt.subplots(1, spalten, figsize=(5.2 * spalten, 5.4))
    achsen = np.atleast_1d(achsen)
    i = 0
    if foto:
        from PIL import Image
        achsen[0].imshow(Image.open(foto))
        achsen[0].set_title("Foto")
        achsen[0].axis("off")
        i = 1
    r = unser["raum"]
    farben = {"bett": "#c9a27e", "schreibtisch": "#7a8b99", "klavier": "#333", "regal": "#9c7b5b",
              "schrank": "#888", "kommode": "#aaa", "pflanze": "#5a9", "stuhl": "#cba", "nachttisch": "#dcb"}
    kam = unser["kamera"]
    unsere = [Kasten(m["typ"], m["name"], m["x"], m["y"], m["breite"], m["tiefe"], m["hoehe"],
                     float(m["rot"] % 180), "unser") for m in unser["moebel"]]
    for ax, (name, kaesten) in zip(achsen[i:], [("Unser Modell", unsere)] + list(andere.items())):
        ax.add_patch(Rectangle((0, 0), r["breite"], r["tiefe"], fill=False, lw=2.5, color="k"))
        if name.lower().startswith("spatiallm") and spatiallm_waende:
            for (a, b, _) in spatiallm_waende.values():
                ax.plot([a[0], b[0]], [a[1], b[1]], color="#d33", lw=2)
        for k in kaesten:
            if k.typ in ("tuer", "fenster", "teppich", "vorhang", "heizkoerper", "spiegel"):
                continue
            ax.add_patch(Polygon(k.ecken(), closed=True, alpha=0.7, ec="k",
                                 fc=farben.get(k.typ, "#bbb")))
            ax.text(k.x, k.y, k.label if name != "Unser Modell" else k.label, ha="center", va="center",
                    fontsize=7)
        ax.plot(*kam["pos"], marker="^", color="r", ms=10)
        ax.arrow(kam["pos"][0], kam["pos"][1], kam["blick"][0] * 0.6, kam["blick"][1] * 0.6, color="r",
                 head_width=0.12)
        ax.set_aspect("equal")
        ax.set_xlim(-0.8, r["breite"] + 0.8)
        ax.set_ylim(-0.8, r["tiefe"] + 0.8)
        ax.set_title(f"{name}\nBett: {bett_zusammenfassung(kaesten)}", fontsize=9)
    if titel:
        fig.suptitle(titel)
    fig.tight_layout()
    fig.savefig(datei, dpi=110)
    plt.close(fig)


def tabelle(unser: dict, andere: dict[str, list[Kasten]]) -> str:
    def zaehlen(k):
        z: dict[str, int] = {}
        for x in k:
            z[x.typ] = z.get(x.typ, 0) + 1
        return z
    unsere = [Kasten(m["typ"], m["name"], m["x"], m["y"], m["breite"], m["tiefe"], m["hoehe"],
                     float(m["rot"] % 180), "unser") for m in unser["moebel"]]
    alle = {"unser": zaehlen(unsere), **{n: zaehlen(k) for n, k in andere.items()}}
    typen = sorted({t for z in alle.values() for t in z})
    kopf = "| Möbel | " + " | ".join(alle) + " |\n|---|" + "---|" * len(alle) + "\n"
    zeilen = "".join(f"| {t} | " + " | ".join(str(z.get(t, "–")) for z in alle.values()) + " |\n" for t in typen)
    betten = "| **Bett** | " + bett_zusammenfassung(unsere) + " | " + \
             " | ".join(bett_zusammenfassung(k) for k in andere.values()) + " |\n"
    return kopf + zeilen + betten
