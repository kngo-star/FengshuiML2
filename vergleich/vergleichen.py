"""Ergebnisse von WildDet3D und SpatialLM mit unserer Vermessung vergleichen.

    python vergleich/vergleichen.py

Liest je Ordner in ausgabe/vergleich/: unser.json, spatiallm.txt (aus Colab), wilddet3d.json (aus Colab).
Schreibt vergleich_<name>.png (Foto + Grundrisse nebeneinander) und ausgabe/vergleich/vergleich.md (Tabellen).
"""
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fengshui.vergleich_modelle import (lies_spatiallm, tabelle, wilddet3d_kaesten,  # noqa: E402
                                        zeichne_vergleich)


def main(wurzel="ausgabe/vergleich"):
    bericht = ["# Modellvergleich: unser Modell vs. WildDet3D vs. SpatialLM\n"]
    for d in sorted(glob.glob(os.path.join(wurzel, "*"))):
        if not os.path.exists(os.path.join(d, "unser.json")):
            continue
        name = os.path.basename(d)
        unser = json.load(open(os.path.join(d, "unser.json"), encoding="utf-8"))
        andere, waende = {}, None
        p = os.path.join(d, "wilddet3d.json")
        if os.path.exists(p):
            w = json.load(open(p))
            andere["WildDet3D"] = wilddet3d_kaesten(w["boxen"], unser["geometrie"], w.get("halbe_masse", False))
        p = os.path.join(d, "spatiallm.txt")
        if os.path.exists(p):
            s = lies_spatiallm(p)
            andere["SpatialLM"] = s["kaesten"]
            waende = s["waende"]
        zeichne_vergleich(unser, andere, os.path.join(d, f"vergleich_{name}.png"), name,
                          foto=os.path.join(d, "foto.jpg"), spatiallm_waende=waende)
        bericht.append(f"\n## {name}\n\nRaum (unser): {unser['raum']['breite']} × {unser['raum']['tiefe']} m"
                       + (f", SpatialLM-Wände: {len(waende)}" if waende is not None else "") + "\n\n")
        bericht.append(tabelle(unser, andere))
        print(f"✓ {name}: {', '.join(andere) or 'nur unser Modell'}")
    with open(os.path.join(wurzel, "vergleich.md"), "w", encoding="utf-8") as f:
        f.write("".join(bericht))
    print("→", os.path.join(wurzel, "vergleich.md"))


if __name__ == "__main__":
    main(*sys.argv[1:])
