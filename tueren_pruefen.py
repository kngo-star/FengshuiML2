"""Türen an allen Fotos prüfen: YOLOE allein (vorher) gegen YOLOE + SegFormer-Zimmertüren (jetzt).

    python tueren_pruefen.py fotos/                 # alle Bilder im Ordner
    python tueren_pruefen.py white.jpg altbau.jpg   # einzelne Fotos
    python tueren_pruefen.py fotos/ --ohne-vergleich    # schneller: nur der neue Stand

Ergebnis in ausgabe/tuer_pruefung/<Datum-Uhrzeit>/:
  <foto>_tueren.jpg     Foto mit eingefärbten Funden + Gründe + Türen im Grundriss
  uebersicht.jpg        alle Prüfbilder auf einem Blatt
  tueren_pruefung.csv   Tabelle (öffnet in Excel): je Foto vorher/jetzt, übernommen, verworfen + Grund

Farben: blau = YOLOE · grün = SegFormer, im Grundriss · orange = SegFormer, in Metern verworfen ·
        rot = SegFormer, schon im Bild verworfen · türkis = Glastür (zählt zum Fenster) · lila = Klappe
Braucht dieselben Modelle wie die App (YOLOE, Depth Anything, SegFormer) – beim ersten Mal werden sie geladen.
"""
import argparse
import csv
import datetime
import glob
import os
import sys

BILDER = (".jpg", ".jpeg", ".png", ".webp", ".heic")


def fotos_finden(pfade: list[str]) -> list[str]:
    fotos = []
    for p in pfade:
        if os.path.isdir(p):
            fotos += sorted(f for f in glob.glob(os.path.join(p, "*")) if f.lower().endswith(BILDER)
                            and not f.lower().endswith(("_tueren.jpg", "_erkennung.jpg")))
        elif os.path.exists(p):
            fotos.append(p)
        else:
            print(f"  ⚠ nicht gefunden: {p}")
    return fotos


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pfade", nargs="+", help="Ordner oder Fotos")
    ap.add_argument("--raumtyp", default="auto")
    ap.add_argument("--ohne-vergleich", action="store_true", help="nicht zusätzlich den alten Stand rechnen")
    a = ap.parse_args()

    import numpy as np
    from PIL import Image
    from fengshui import segment
    from fengshui.foto3d import kamera_aus_foto, zimmer_aus_foto
    from fengshui.tuer_pruefung import pruefbild, uebersicht, zeile

    fotos = fotos_finden(a.pfade)
    if not fotos:
        sys.exit("Keine Fotos gefunden.")
    ordner = os.path.join("ausgabe", "tuer_pruefung", datetime.datetime.now().strftime("%Y-%m-%d_%H-%M"))
    os.makedirs(ordner, exist_ok=True)
    zeilen, bilder = [], []
    for i, pfad in enumerate(fotos, 1):
        name = os.path.splitext(os.path.basename(pfad))[0]
        print(f"[{i}/{len(fotos)}] {name} …", flush=True)
        try:
            v_alt = None
            if not a.ohne_vergleich:
                segment.TUEREN_UEBERNEHMEN = False
                v_alt, _, _ = zimmer_aus_foto(pfad, a.raumtyp)
            segment.TUEREN_UEBERNEHMEN = True
            v, erk, _ = zimmer_aus_foto(pfad, a.raumtyp)
            _, rgb = kamera_aus_foto(pfad)
            lab = segment.segmentiere(rgb)
            b = pruefbild(rgb, v, erk, lab, name, v_alt)
            Image.fromarray(b).save(os.path.join(ordner, f"{name}_tueren.jpg"), quality=90)
            bilder.append(b)
            z = zeile(name, v, erk, lab, v_alt)
        except Exception as fehler:            # ein kaputtes Foto soll die Prüfung nicht abbrechen
            print(f"   ⚠ {fehler}")
            z = {"foto": name, "gruende": f"FEHLER: {fehler}"}
        finally:
            segment.TUEREN_UEBERNEHMEN = True
        zeilen.append(z)
        print(f"   Türen im Grundriss: vorher {z.get('tueren_vorher', '?')} → jetzt {z.get('tueren_jetzt', '?')}"
              f" · SegFormer übernommen {z.get('segformer_im_grundriss', 0)},"
              f" verworfen {z.get('segformer_verworfen_meter', 0)} (Meter) / {z.get('segformer_verworfen_bild', 0)} (Bild)")
    Image.fromarray(uebersicht(bilder)).save(os.path.join(ordner, "uebersicht.jpg"), quality=85)
    spalten = ["foto", "tueren_vorher", "tueren_jetzt", "yoloe", "segformer_im_grundriss",
               "segformer_verworfen_meter", "segformer_verworfen_bild", "glastueren", "klappen", "grundriss", "gruende"]
    with open(os.path.join(ordner, "tueren_pruefung.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, spalten, delimiter=";", extrasaction="ignore")
        w.writeheader()
        w.writerows(zeilen)
    neu = sum(1 for z in zeilen if isinstance(z.get("tueren_vorher"), int)
              and z.get("tueren_jetzt", 0) > z["tueren_vorher"])
    print(f"\nFertig: {len(fotos)} Fotos, bei {neu} kommt eine Tür dazu. Ergebnisse: {ordner}")
    print("Bitte je Foto im Prüfbild nachsehen: Ist jede grüne Fläche wirklich eine Zimmertür? Fehlt eine?")


if __name__ == "__main__":
    main()
