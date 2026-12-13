"""WildDet3D (Allen AI) auf unseren Vergleichsfotos laufen lassen – über die öffentliche Demo auf Hugging Face.

Läuft auf deinem Mac im Terminal (keine Grafikkarte nötig, gerechnet wird auf dem Server von Hugging Face):

    cd ~/PycharmProjects/FengshuiML2
    source .venv/bin/activate          # falls du ein venv benutzt
    python vergleich/wilddet3d_space.py

Liest jeden Ordner in ausgabe/vergleich/ (foto.jpg + unser.json aus vergleich/vorbereiten.py) und legt daneben ab:
    wilddet3d_bild.png     Foto mit den 3D-Kästen
    wilddet3d_tiefe.png    Tiefenkarte von WildDet3D
    wilddet3d_bev.html     Draufsicht (Bird's Eye View) der Kästen
    wilddet3d_info.txt     Kamera-Infos der Demo
    wilddet3d_api.json     Beschreibung der Demo-Schnittstelle (zur Fehlersuche)

Lizenz: WildDet3D steht unter der SAM-Lizenz – nur für Forschung und Lehre. Die Demo hat ein Tageskontingent;
mit Hugging-Face-Login (HF_TOKEN setzen oder `huggingface-cli login`) ist es größer.
"""
import glob
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fengshui.vergleich_modelle import WILDDET3D_PROMPT  # noqa: E402

SPACE = "allenai/WildDet3D"
ENDPUNKT = "/run_wilddet3d"


def verbinden():
    from gradio_client import Client
    token = os.environ.get("HF_TOKEN")
    try:
        return Client(SPACE, hf_token=token, verbose=False)
    except TypeError:
        return Client(SPACE, token=token, verbose=False)


def argumente(api: dict, foto: str, kamera: dict) -> dict:
    from gradio_client import handle_file
    ep = api["named_endpoints"].get(ENDPUNKT) or next(iter(api["named_endpoints"].values()))
    werte = {}
    for p in ep["parameters"]:
        name = p.get("parameter_name") or p.get("label")
        text = f"{name} {p.get('label', '')}".lower()
        komp = (p.get("component") or "").lower()
        if komp == "image":
            werte[name] = handle_file(foto)
        elif komp == "radio":
            werte[name] = "Text"
        elif komp == "slider":
            werte[name] = 0.25
        elif komp == "checkbox" and ("actual" in text or "intrinsic" in text or "_k" in text):
            werte[name] = True
        elif komp == "number" and any(k in text.split() or text.startswith(k) for k in ("fx", "fy", "cx", "cy")):
            k = next(k for k in ("fx", "fy", "cx", "cy") if k in text.split() or text.startswith(k))
            werte[name] = float(kamera[k])
        elif komp == "textbox" and "prompt" in text:
            werte[name] = WILDDET3D_PROMPT
        elif p.get("parameter_has_default"):
            werte[name] = p.get("parameter_default")
    return werte


def main():
    ordner = sorted(d for d in glob.glob("ausgabe/vergleich/*") if os.path.exists(os.path.join(d, "foto.jpg")))
    if not ordner:
        sys.exit("Keine Vergleichsordner in ausgabe/vergleich/ – zuerst vergleich/vorbereiten.py laufen lassen.")
    c = verbinden()
    api = c.view_api(return_format="dict", print_info=False)
    for d in ordner:
        with open(os.path.join(d, "wilddet3d_api.json"), "w") as f:
            json.dump(api, f, indent=1, default=str)
        kamera = json.load(open(os.path.join(d, "unser.json")))["kamera"]
        werte = argumente(api, os.path.abspath(os.path.join(d, "foto.jpg")), kamera)
        print(f"→ {os.path.basename(d)}: frage WildDet3D … ({', '.join(f'{k}={v}' for k, v in werte.items() if k != 'input_image')})")
        try:
            erg = c.predict(**werte, api_name=ENDPUNKT)
        except Exception as fehler:
            print(f"   ✗ Fehler: {fehler}")
            continue
        namen = ["wilddet3d_bild.png", "wilddet3d_info.txt", "wilddet3d_tiefe.png", "wilddet3d_bev.html"]
        for wert, ziel in zip(erg if isinstance(erg, (list, tuple)) else [erg], namen):
            ziel = os.path.join(d, ziel)
            if isinstance(wert, dict):
                wert = wert.get("path") or wert.get("value") or json.dumps(wert)
            if isinstance(wert, str) and os.path.exists(wert):
                shutil.copy(wert, ziel)
            else:
                with open(ziel, "w", encoding="utf-8") as f:
                    f.write(str(wert))
        print(f"   ✓ gespeichert in {d}")
    print("\nFertig. Sag Claude Bescheid – er liest die Ergebnisse und vergleicht.")


if __name__ == "__main__":
    main()
