"""Fotos für den Modellvergleich vorbereiten: unsere Vermessung + Punktwolke je Foto.

    python vergleich/vorbereiten.py foto1.jpg foto2.jpg …

Legt je Foto einen Ordner ausgabe/vergleich/<name>/ an (foto.jpg, unser.json, punktwolke.ply, tiefe.npy) und packt
alles in ausgabe/vergleich_eingabe.zip – diese Datei lädst du im Colab-Notebook hoch.
"""
import os
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fengshui.vergleich_modelle import exportieren  # noqa: E402

ZIEL = "ausgabe/vergleich"


def packen(ziel=ZIEL, zipdatei="ausgabe/vergleich_eingabe.zip"):
    with zipfile.ZipFile(zipdatei, "w", zipfile.ZIP_DEFLATED) as z:
        for ordner in sorted(os.listdir(ziel)):
            for datei in ("foto.jpg", "unser.json", "punktwolke.ply", "tiefe.npy"):
                p = os.path.join(ziel, ordner, datei)
                if os.path.exists(p):
                    z.write(p, os.path.join(ordner, datei))
    return zipdatei


if __name__ == "__main__":
    for foto in sys.argv[1:]:
        name = os.path.splitext(os.path.basename(foto))[0]
        d = exportieren(foto, os.path.join(ZIEL, name))
        print(f"✓ {name}: {d['raum']['breite']} × {d['raum']['tiefe']} m, {d['punkte']} Punkte, "
              f"Möbel: {', '.join(m['name'] for m in d['moebel']) or '–'}")
    print("→", packen())
