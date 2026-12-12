"""
Fenster, Glastüren und Heizkörper per semantischer Segmentierung (SegFormer, ADE20K).

Warum zusätzlich zu YOLOE: YOLOE sucht Objekte mit klarer Form. Ein helles, überbelichtetes Fenster ist für das
Modell nur eine weiße Fläche. Getestet mit yoloe-11s/m/l und v8-l (Dez. 2026): Wohnzimmer mit Erker ≤ 0.13,
Altbau-Schlafzimmer ≤ 0.22 – beides unter der Schwelle. SegFormer ordnet jeden Pixel einer Klasse zu
(ADE20K: windowpane, door, radiator …) und fand an denselben Fotos die Fenster vollständig. Umgekehrt findet
YOLOE Dachfenster ("skylight"), die SegFormer verpasst. Darum laufen beide; was eines findet, zählt.
"""
from __future__ import annotations

from typing import Optional

import numpy as np

from .foto import Erkennung

SEGMODELL = "nvidia/segformer-b2-finetuned-ade-512-512"
ADE_FENSTER, ADE_TUER, ADE_HEIZKOERPER = 8, 14, 146      # Klassen-Nummern in ADE20K (id2label des Modells)
MIN_ANTEIL = {"fenster": 0.003, "heizkoerper": 0.002}    # kleinste Fläche (Anteil am Bild), sonst Rauschen
SCHON_DA = 0.3                                            # so viel Überdeckung mit einer YOLOE-Erkennung = doppelt

_modell = None


def segmentiere(rgb: np.ndarray, modell: str = SEGMODELL) -> Optional[np.ndarray]:
    """ADE20K-Klasse je Pixel (H × W, uint8) oder None, wenn das Modell nicht geladen werden kann."""
    global _modell
    try:
        import torch
        from PIL import Image
        from transformers import AutoImageProcessor, SegformerForSemanticSegmentation
        if _modell is None or _modell[0] != modell:
            _modell = (modell, AutoImageProcessor.from_pretrained(modell),
                       SegformerForSemanticSegmentation.from_pretrained(modell).eval())
        _, proc, net = _modell
        with torch.no_grad():
            logits = net(**proc(images=Image.fromarray(rgb), return_tensors="pt")).logits
        lab = torch.nn.functional.interpolate(logits, size=rgb.shape[:2], mode="bilinear", align_corners=False)
        return lab.argmax(1)[0].numpy().astype(np.uint8)
    except Exception:          # kein Netz, kein Modell, kein transformers: dann eben nur YOLOE
        return None


def _bereiche(maske: np.ndarray, min_pixel: int) -> list[np.ndarray]:
    import cv2
    m = maske.astype(np.uint8)
    k = np.ones((5, 5), np.uint8)
    m = cv2.morphologyEx(cv2.morphologyEx(m, cv2.MORPH_CLOSE, k), cv2.MORPH_OPEN, k)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
    return [lab == i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] >= min_pixel]


def _als_erkennung(typ: str, label: str, conf: float, m: np.ndarray) -> Erkennung:
    import cv2
    ys, xs = np.nonzero(m)
    kont, _ = cv2.findContours(m.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    k = max(kont, key=cv2.contourArea)
    k = cv2.approxPolyDP(k, 0.004 * cv2.arcLength(k, True), True)
    poly = [[float(p[0][0]), float(p[0][1])] for p in k]
    return Erkennung(typ, label, conf, (float(xs.min()), float(ys.min()), float(xs.max()), float(ys.max())),
                     poly if len(poly) >= 3 else None)


def erkennungen_aus_segmentierung(lab: np.ndarray, vorhandene: list[Erkennung]) -> list[Erkennung]:
    """Neue Erkennungen (Fenster, Glastüren als Fenster, Heizkörper), die YOLOE nicht schon gefunden hat.
    Glastüren: ADE20K markiert Balkon- und Erkertüren oft als "door". Eine Tür-Fläche, die an Fensterfläche
    grenzt, ist eine Glastür und zählt zum Fenster (foto3d macht daraus eine Balkontür, wenn sie bis zum Boden
    reicht). Massive Türen (Zimmer-, Schrank-, Kniestocktür) grenzen nicht an Fensterglas und bleiben außen vor."""
    import cv2
    from .foto3d import maske_aus_erkennung
    H, W = lab.shape
    fenster = lab == ADE_FENSTER
    if fenster.any():
        r = max(3, int(0.02 * W))
        nah = cv2.dilate(fenster.astype(np.uint8), np.ones((r, r), np.uint8)).astype(bool)
        for t in _bereiche(lab == ADE_TUER, int(0.002 * H * W)):
            if (t & nah).any():
                fenster |= t
    neu: list[Erkennung] = []
    for typ, maske, label, conf in (("fenster", fenster, "segformer windowpane", 0.9),
                                    ("heizkoerper", lab == ADE_HEIZKOERPER, "segformer radiator", 0.8)):
        alt = [maske_aus_erkennung(e, W, H) for e in vorhandene if e.typ == typ]
        for m in _bereiche(maske, int(MIN_ANTEIL[typ] * H * W)):
            flaeche = m.sum()
            if any((m & a).sum() > SCHON_DA * min(flaeche, a.sum()) for a in alt):
                continue
            neu.append(_als_erkennung(typ, label, conf, m))
    return neu
