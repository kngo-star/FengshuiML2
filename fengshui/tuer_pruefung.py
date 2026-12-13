"""Prüfbild für Türen: Was findet YOLOE, was findet SegFormer zusätzlich – und was landet im Grundriss?

Je Foto ein Bild mit farbigen Flächen und Begründungen, dazu eine Zeile für die Gesamttabelle.
Wird von `tueren_pruefen.py` benutzt (alle Fotos eines Ordners); die Funktionen hier brauchen keine KI-Modelle
und lassen sich darum auch mit dem Demo-Zimmer testen.

Farben:  blau = YOLOE-Tür · grün = SegFormer-Tür, im Grundriss · orange = SegFormer-Tür, in Metern verworfen
         rot = SegFormer-Fläche, schon im Bild verworfen · türkis = Glastür (zählt zum Fenster) · lila = Klappe
"""
from __future__ import annotations

from typing import Optional

import numpy as np

FARBE = {"yoloe": (52, 120, 246), "ok": (24, 160, 80), "meter": (240, 140, 20), "bild": (215, 45, 45),
         "glas": (0, 165, 200), "klappe": (150, 80, 200)}
TEXT = {"yoloe": "YOLOE-Tür", "ok": "SegFormer-Tür ✓ im Grundriss", "meter": "SegFormer-Tür ✗ (Meter)",
        "bild": "SegFormer-Fläche ✗ (Bild)", "glas": "Glastür → Fenster", "klappe": "Klappe (Kniestock)"}


def _schrift(groesse: int):
    from PIL import ImageFont
    for name in ("arial.ttf", "DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                 "/System/Library/Fonts/Supplemental/Arial.ttf"):
        try:
            return ImageFont.truetype(name, groesse)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=groesse)
    except TypeError:
        return ImageFont.load_default()


def eintraege(rgb_form: tuple[int, int], erk: list, lab: Optional[np.ndarray]) -> list[dict]:
    """Alle Tür-Funde eines Fotos mit Art, Maske und Begründung."""
    from .foto3d import maske_aus_erkennung
    H, W = rgb_form
    aus: list[dict] = []
    for e in erk:
        if e.typ != "tuer":
            continue
        m = maske_aus_erkennung(e, W, H)
        if not e.label.startswith("segformer"):
            art = "klappe" if e.klappe else "yoloe"
            aus.append({"art": art, "maske": m, "text": f"{TEXT[art]} ({e.conf:.2f})", "grund": None})
        elif e.verworfen:
            aus.append({"art": "meter", "maske": m, "text": TEXT["meter"], "grund": e.verworfen})
        else:
            art = "klappe" if e.klappe else "ok"
            aus.append({"art": art, "maske": m, "text": TEXT[art], "grund": None})
    if lab is not None:
        from .segment import tuer_kandidaten
        yolo = [e for e in erk if not e.label.startswith("segformer")]
        _, kandidaten, glas = tuer_kandidaten(lab, yolo)
        for m, grund in kandidaten:
            if grund is not None and grund != "YOLOE hat diese Tür schon":
                aus.append({"art": "bild", "maske": m, "text": TEXT["bild"], "grund": grund})
        for m in glas:
            aus.append({"art": "glas", "maske": m, "text": TEXT["glas"], "grund": None})
    return aus


def tueren_text(v) -> list[str]:
    """Die Türen im Grundriss, lesbar."""
    zeilen = []
    for o in v.layout.raum.oeffnungen:
        if o.typ in ("tuer", "schranktuer"):
            art = "Zimmertür" + (" (Haupttür)" if getattr(o, "haupttuer", False) else "") if o.typ == "tuer" \
                else "Klappe/Schranktür"
            zeilen.append(f"{art}: Wand „{o.wand}“, {o.von:.2f}–{o.von + o.breite:.2f} m")
    return zeilen or ["keine Tür im Grundriss"]


def zeile(name: str, v, erk: list, lab: Optional[np.ndarray], v_alt=None) -> dict:
    """Eine Zeile der Gesamttabelle."""
    ein = eintraege(_form(v, lab), erk, lab)
    zaehle = lambda art: sum(1 for x in ein if x["art"] == art)
    tueren = lambda vv: sum(1 for o in vv.layout.raum.oeffnungen if o.typ == "tuer")
    return {"foto": name, "yoloe": zaehle("yoloe"), "segformer_im_grundriss": zaehle("ok"),
            "segformer_verworfen_meter": zaehle("meter"), "segformer_verworfen_bild": zaehle("bild"),
            "glastueren": zaehle("glas"), "klappen": zaehle("klappe"),
            "tueren_vorher": tueren(v_alt) if v_alt is not None else "",
            "tueren_jetzt": tueren(v),
            "gruende": "; ".join(f"{x['art']}: {x['grund']}" for x in ein if x["grund"]),
            "grundriss": " | ".join(tueren_text(v))}


def _form(v, lab) -> tuple[int, int]:
    if lab is not None:
        return lab.shape[:2]
    k = getattr(v, "kamera", None)
    return (int(k.hoehe), int(k.breite))


def pruefbild(rgb: np.ndarray, v, erk: list, lab: Optional[np.ndarray], name: str = "",
              v_alt=None) -> np.ndarray:
    """Foto mit eingefärbten Tür-Funden + Spalte mit Legende, Gründen und den Türen im Grundriss."""
    from PIL import Image, ImageDraw
    H, W = rgb.shape[:2]
    ein = eintraege((H, W), erk, lab)
    bild = rgb.astype(np.float32).copy()
    for x in ein:
        m = x["maske"]
        bild[m] = bild[m] * 0.55 + np.array(FARBE[x["art"]], np.float32) * 0.45
    foto = Image.fromarray(bild.clip(0, 255).astype(np.uint8))
    d = ImageDraw.Draw(foto)
    s = _schrift(max(14, W // 70))
    for i, x in enumerate(ein, 1):
        ys, xs = np.nonzero(x["maske"])
        if not len(xs):
            continue
        d.rectangle([xs.min(), ys.min(), xs.max(), ys.max()], outline=FARBE[x["art"]], width=max(2, W // 400))
        tx, ty = int(xs.min()) + 4, int(ys.min()) + 4
        d.rectangle([tx - 2, ty - 2, tx + s.size * 1.6, ty + s.size + 4], fill=FARBE[x["art"]])
        d.text((tx + 2, ty), str(i), fill="white", font=s)
    # Seitenspalte
    breit = max(420, W // 3)
    seite = Image.new("RGB", (breit, H), "white")
    ds = ImageDraw.Draw(seite)
    g, k = _schrift(max(18, H // 40)), _schrift(max(13, H // 62))
    y = 14
    ds.text((14, y), name or "Foto", fill=(30, 30, 30), font=g)
    y += g.size + 14
    for i, x in enumerate(ein, 1):
        ds.rectangle([14, y + 2, 14 + k.size, y + 2 + k.size], fill=FARBE[x["art"]])
        ds.text((20 + k.size, y), f"{i}  {x['text']}", fill=(30, 30, 30), font=k)
        y += k.size + 6
        if x["grund"]:
            for teil in _umbrechen(x["grund"], 46):
                ds.text((34 + k.size, y), teil, fill=(110, 110, 110), font=k)
                y += k.size + 4
        y += 4
    if not ein:
        ds.text((14, y), "Keine Tür gefunden (weder YOLOE noch SegFormer).", fill=(110, 110, 110), font=k)
        y += k.size + 8
    if lab is None:
        ds.text((14, y), "SegFormer nicht verfügbar (transformers/torch?)", fill=FARBE["bild"], font=k)
        y += k.size + 8
    y += 10
    ds.text((14, y), "Im Grundriss:", fill=(30, 30, 30), font=g)
    y += g.size + 6
    for t in tueren_text(v):
        for teil in _umbrechen(t, 50):
            ds.text((14, y), teil, fill=(30, 30, 30), font=k)
            y += k.size + 4
    if v_alt is not None:
        y += 8
        ds.text((14, y), "Vorher (nur YOLOE):", fill=(110, 110, 110), font=k)
        y += k.size + 4
        for t in tueren_text(v_alt):
            for teil in _umbrechen(t, 50):
                ds.text((14, y), teil, fill=(110, 110, 110), font=k)
                y += k.size + 4
    gesamt = Image.new("RGB", (W + breit, H), "white")
    gesamt.paste(foto, (0, 0))
    gesamt.paste(seite, (W, 0))
    return np.asarray(gesamt)


def _umbrechen(text: str, n: int) -> list[str]:
    import textwrap
    return textwrap.wrap(text, n) or [""]


def uebersicht(bilder: list[np.ndarray], spalten: int = 3, breite: int = 900) -> np.ndarray:
    """Alle Prüfbilder als Kontaktbogen."""
    from PIL import Image
    if not bilder:
        return np.full((10, 10, 3), 255, np.uint8)
    klein = []
    for b in bilder:
        im = Image.fromarray(b)
        im = im.resize((breite, int(im.height * breite / im.width)))
        klein.append(im)
    h = max(im.height for im in klein)
    zeilen = (len(klein) + spalten - 1) // spalten
    bogen = Image.new("RGB", (spalten * breite, zeilen * h), "white")
    for i, im in enumerate(klein):
        bogen.paste(im, ((i % spalten) * breite, (i // spalten) * h))
    return np.asarray(bogen)
