"""
Fenster, Glastüren, Zimmertüren und Heizkörper per semantischer Segmentierung (SegFormer, ADE20K).

Warum zusätzlich zu YOLOE: YOLOE sucht Objekte mit klarer Form. Ein helles, überbelichtetes Fenster ist für das
Modell nur eine weiße Fläche. Getestet mit yoloe-11s/m/l und v8-l (Dez. 2026): Wohnzimmer mit Erker ≤ 0.13,
Altbau-Schlafzimmer ≤ 0.22 – beides unter der Schwelle. SegFormer ordnet jeden Pixel einer Klasse zu
(ADE20K: windowpane, door, radiator …) und fand an denselben Fotos die Fenster vollständig. Umgekehrt findet
YOLOE Dachfenster ("skylight"), die SegFormer verpasst. Darum laufen beide; was eines findet, zählt.

Zimmertüren (massiv): Auch die übersieht YOLOE oft – z. B. eine weiße Tür in einer weißen Wand (Stockfoto
„white“: SegFormer markiert sie, YOLOE nicht). SegFormer-Türen, die NICHT an Fensterglas grenzen, werden darum
ebenfalls übernommen, wenn sie im Bild wie eine Tür aussehen (groß genug, hochkant, keine Schrankfront ringsum,
nicht schon von YOLOE gefunden). Die Vermessung prüft danach in Metern: steht auf dem Boden, 1,75–2,7 m hoch,
0,45–1,9 m breit. Niedrige Türen (< 1,5 m) werden wie bisher zur Kniestock-Klappe.
"""
from __future__ import annotations

from typing import Optional

import numpy as np

from .foto import Erkennung

SEGMODELL = "nvidia/segformer-b2-finetuned-ade-512-512"
ADE_FENSTER, ADE_TUER, ADE_HEIZKOERPER = 8, 14, 146      # Klassen-Nummern in ADE20K (id2label des Modells)
ADE_SCHRANK = (10, 35, 44)                                # cabinet, wardrobe/closet, chest of drawers
TUER_MIN_HOEHE_BILD = 0.22    # massive Tür: mindestens so viel der Bildhöhe (kleiner = Rauschen, Bild an der Wand)
TUER_MIN_HOCHKANT = 1.15      # Höhe : Breite im Bild (auch schräg gesehene Türen sind höher als breit)
TUER_SCHRANK_RING = 0.35      # so viel Schrank rings um die „Tür“ → Schranktür, keine Zimmertür
TUER_CONF = 0.5               # Sicherheit einer SegFormer-Tür (≥ einrichten.TUER_SICHER → keine Rückfrage)
SCHRANK_TYPEN = {"schrank", "kleiderschrank", "regal_geschlossen", "kommode", "schuhschrank"}
TUEREN_UEBERNEHMEN = True     # False = alter Stand (nur Glastüren) – z. B. für den Vergleich in tueren_pruefen.py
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
            from .foto3d import rechengeraet
            geraet = rechengeraet()
            net = SegformerForSemanticSegmentation.from_pretrained(modell).eval()
            try:
                net = net.to(geraet)
            except Exception:
                geraet, net = "cpu", net.to("cpu")
            _modell = (modell, AutoImageProcessor.from_pretrained(modell), net, geraet)
        _, proc, net, geraet = _modell
        try:
            with torch.no_grad():
                logits = net(**proc(images=Image.fromarray(rgb), return_tensors="pt").to(geraet)).logits.float().cpu()
        except Exception as fehler:          # z. B. Apple-GPU (MPS) kann eine Operation nicht: dann CPU
            if geraet == "cpu":
                raise
            print(f"⚠ SegFormer auf {geraet} fehlgeschlagen ({fehler.__class__.__name__}) – rechne auf der CPU.")
            net = net.to("cpu")
            _modell = (modell, proc, net, "cpu")
            with torch.no_grad():
                logits = net(**proc(images=Image.fromarray(rgb), return_tensors="pt")).logits.float().cpu()
        lab = torch.nn.functional.interpolate(logits, size=rgb.shape[:2], mode="bilinear", align_corners=False)
        return lab.argmax(1)[0].numpy().astype(np.uint8)
    except Exception as fehler:   # kein Netz, kein Modell, kein transformers: dann eben nur YOLOE
        print(f"⚠ SegFormer nicht verfügbar ({fehler.__class__.__name__}: {fehler}) – Fenster nur aus YOLOE.")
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


def tuer_kandidaten(lab: np.ndarray, vorhandene: list[Erkennung]
                    ) -> tuple[np.ndarray, list[tuple], list[np.ndarray]]:
    """SegFormer-Türflächen einordnen. Rückgabe: (Fenstermaske inkl. Glastüren,
    [(maske, grund)] für massive Türen – grund None = wird übernommen, sonst warum nicht,
    [Masken der Glastüren]) ."""
    import cv2
    from .foto3d import maske_aus_erkennung
    H, W = lab.shape
    fenster = lab == ADE_FENSTER
    nah = None
    if fenster.any():
        r = max(3, int(0.02 * W))
        nah = cv2.dilate(fenster.astype(np.uint8), np.ones((r, r), np.uint8)).astype(bool)
    glastueren, massiv = [], []
    for t in _bereiche(lab == ADE_TUER, int(0.002 * H * W)):
        (glastueren if nah is not None and (t & nah).any() else massiv).append(t)
    for t in glastueren:
        fenster |= t
    yolo_tueren = [maske_aus_erkennung(e, W, H) for e in vorhandene if e.typ == "tuer"]
    schraenke = [maske_aus_erkennung(e, W, H) for e in vorhandene if e.typ in SCHRANK_TYPEN]
    schrank_lab = np.isin(lab, ADE_SCHRANK)
    ring_r = max(5, int(0.03 * W))
    kandidaten = []
    for m in massiv:
        ys, xs = np.nonzero(m)
        h_px, w_px = ys.max() - ys.min() + 1, xs.max() - xs.min() + 1
        flaeche = m.sum()
        ring = cv2.dilate(m.astype(np.uint8), np.ones((ring_r, ring_r), np.uint8)).astype(bool) & ~m
        if h_px < TUER_MIN_HOEHE_BILD * H:
            grund = f"zu klein im Bild ({h_px / H:.0%} der Bildhöhe)"
        elif h_px < TUER_MIN_HOCHKANT * w_px:
            grund = f"nicht hochkant (Höhe : Breite = {h_px / w_px:.2f})"
        elif any((m & a).sum() > SCHON_DA * min(flaeche, a.sum()) for a in yolo_tueren):
            grund = "YOLOE hat diese Tür schon"
        elif ring.any() and schrank_lab[ring].mean() > TUER_SCHRANK_RING:
            grund = f"Schrankfront ringsum ({schrank_lab[ring].mean():.0%} Schrank)"
        elif any((m & a).sum() > SCHON_DA * flaeche for a in schraenke):
            grund = "liegt auf einem erkannten Schrank"
        else:
            grund = None
        kandidaten.append((m, grund))
    return fenster, kandidaten, glastueren


def erkennungen_aus_segmentierung(lab: np.ndarray, vorhandene: list[Erkennung],
                                  tueren: bool = True) -> list[Erkennung]:
    """Neue Erkennungen (Fenster, Glastüren als Fenster, Zimmertüren, Heizkörper), die YOLOE nicht schon hat.
    Glastüren: ADE20K markiert Balkon- und Erkertüren oft als "door". Eine Tür-Fläche, die an Fensterfläche
    grenzt, ist eine Glastür und zählt zum Fenster (foto3d macht daraus eine Balkontür, wenn sie bis zum Boden
    reicht). Massive Türen grenzen nicht an Fensterglas: sie werden als Zimmertür übernommen, wenn sie die
    Prüfungen in tuer_kandidaten bestehen (tueren=False: wie früher, nur Glastüren)."""
    from .foto3d import maske_aus_erkennung
    H, W = lab.shape
    fenster, kandidaten, _ = tuer_kandidaten(lab, vorhandene)
    neu: list[Erkennung] = []
    if tueren:
        neu += [_als_erkennung("tuer", "segformer door", TUER_CONF, m) for m, grund in kandidaten if grund is None]
    for typ, maske, label, conf in (("fenster", fenster, "segformer windowpane", 0.9),
                                    ("heizkoerper", lab == ADE_HEIZKOERPER, "segformer radiator", 0.8)):
        alt = [maske_aus_erkennung(e, W, H) for e in vorhandene if e.typ == typ]
        for m in _bereiche(maske, int(MIN_ANTEIL[typ] * H * W)):
            flaeche = m.sum()
            if any((m & a).sum() > SCHON_DA * min(flaeche, a.sum()) for a in alt):
                continue
            neu.append(_als_erkennung(typ, label, conf, m))
    return neu
