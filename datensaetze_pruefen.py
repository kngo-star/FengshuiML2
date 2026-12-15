"""
▶ Unsere Möbelmaße und die Foto-Kette gegen 3D-FRONT und ScanNet prüfen.

    python datensaetze_pruefen.py scannet  PFAD/scans
    python datensaetze_pruefen.py 3dfront  PFAD/3D-FRONT  PFAD/3D-FUTURE-model  [Anzahl Testzimmer]

3dfront schreibt zusätzlich ausgabe/blender/szenen.json – danach wie in blender_pruefen.py rendern und messen.

Zugang (nur du selbst kannst zustimmen; beide sind für Forschung gedacht – vor einem Verkauf die Bedingungen lesen):
    ScanNet    http://www.scan-net.org → Formular unterschreiben, an scannet@googlegroups.com schicken.
               Pro Scan reichen: *_vh_clean_2.ply, *_vh_clean_2.0.010000.segs.json, *.aggregation.json, *.txt
    3D-FRONT   https://tianchi.aliyun.com/specials/promotion/alibaba-3d-scene-dataset
"""
import glob
import json
import os
import random
import sys

from fengshui.datensaetze import front3d_zimmer, scannet_moebel, vergleich


def tabelle(stuecke: list[dict]) -> None:
    print(f"\n{len(stuecke)} Möbel\n{'Typ':14s}{'Anzahl':>7s}{'lang':>7s}{'kurz':>7s}{'hoch':>7s}   in unseren Grenzen")
    for z in vergleich(stuecke):
        (a, b), (c, d) = z["grenzen"]
        print(f"{z['typ']:14s}{z['anzahl']:7d}{z['lang']:7.2f}{z['kurz']:7.2f}{z['hoehe']:7.2f}   {z['passt']:4.0%}   "
              f"(lang {a:.2f}–{b:.2f}, kurz {c:.2f}–{d:.2f}){'   ← Grenzen prüfen' if z['passt'] < 0.8 and z['anzahl'] >= 20 else ''}")


def kamera_dazu(s: dict, rng: random.Random) -> bool:
    b, t = s["raum"]["breite"], s["raum"]["tiefe"]
    ecken = [(.3, .3), (b - .3, .3), (.3, t - .3), (b - .3, t - .3)]
    rng.shuffle(ecken)
    for x, y in ecken:
        frei = True
        for m in s["moebel"]:
            mb, mt = (m["breite"], m["tiefe"]) if m["rot"] % 180 == 0 else (m["tiefe"], m["breite"])
            frei &= abs(x - m["x"]) > mb / 2 + .3 or abs(y - m["y"]) > mt / 2 + .3
        if frei:
            s.update(kamera=[x, y, 1.45], ziel=[x + (b / 2 - x) * 1.6, y + (t / 2 - y) * 1.6, .55], blickwinkel=72.0)
            return True
    return False


def main(a: list[str]) -> None:
    if a[:1] == ["scannet"] and len(a) == 2:
        stuecke = []
        for o in sorted(glob.glob(os.path.join(a[1], "scene*_*"))):
            try:
                stuecke += scannet_moebel(o)
            except (FileNotFoundError, StopIteration, ValueError) as fehler:
                print(f"übersprungen: {os.path.basename(o)} ({fehler})")
        tabelle(stuecke)
    elif a[:1] == ["3dfront"] and len(a) >= 3:
        kaesten, zimmer = {}, []
        for p in sorted(glob.glob(os.path.join(a[1], "*.json"))):
            zimmer += front3d_zimmer(p, a[2], kaesten)
        print(f"{len(zimmer)} rechteckige Zimmer")
        tabelle([m for z in zimmer for m in z["moebel"]])
        rng = random.Random(1)
        rng.shuffle(zimmer)
        gut = [z for z in zimmer if 6 <= z["raum"]["breite"] * z["raum"]["tiefe"] <= 30 and len(z["moebel"]) >= 3 and kamera_dazu(z, rng)]
        gut = gut[:int(a[3]) if len(a) > 3 else 16]
        os.makedirs(os.path.join("ausgabe", "blender"), exist_ok=True)
        with open(os.path.join("ausgabe", "blender", "szenen.json"), "w", encoding="utf-8") as f:
            json.dump(gut, f, indent=1, ensure_ascii=False)
        print(f"{len(gut)} Testzimmer → ausgabe/blender/szenen.json")
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
