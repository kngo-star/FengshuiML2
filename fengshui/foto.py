"""
Foto-Analyse: Möbel in einem Zimmerfoto mit YOLO erkennen → Feng-Shui-Empfehlungen.

Unterstützte Modelle (Paket `ultralytics`):
  • YOLOE (Standard) bzw. YOLO-World – "open vocabulary": erkennen beliebige Begriffe wie
    "wardrobe", "mirror", "window", "nightstand" … – ideal für Einrichtung.
  • normales YOLO (COCO, 80 Klassen): kennt bed, couch, chair, tv, potted plant,
    clock, laptop … aber KEINE Schränke, Spiegel, Fenster, Türen.

WICHTIG – was ein Foto kann und was nicht:
  Ein einzelnes Foto ist 2D. Es zeigt, WELCHE Dinge im Raum sind und wie sie im Bild
  zueinander liegen (z.B. Regal über dem Bett, Spiegel neben dem Bett). Es liefert
  aber keine Maße und keinen Grundriss. Daher:
    1. Foto-Regeln (F..) geben direkte Hinweise – als "wahrscheinlich, bitte prüfen".
    2. Die erkannten Möbel werden in eine Möbelliste (Standardmaße) umgewandelt,
       die zusammen mit deinen Raummaßen in den Optimierer geht.
"""
from __future__ import annotations

import json
import os
import tempfile
from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from typing import Optional

from .modell import Moebel

# ------------------------------------------------------------------ Klassen-Zuordnung
# YOLO-World-Prompt (englisch)  ->  interner Typ
WORLD_KLASSEN = {
    "bed": "bett",
    "nightstand": "nachttisch",
    "desk": "schreibtisch",
    "office chair": "stuhl",
    "chair": "stuhl",
    "sofa": "sofa",
    "armchair": "sessel",
    "coffee table": "couchtisch",
    "dining table": "esstisch",
    "wardrobe": "schrank",
    "dresser": "kommode",
    "bookshelf": "regal",
    "wall shelf": "wandregal",
    "mirror": "spiegel",
    "picture frame": "bild",
    "window": "fenster",
    # Balkon- und Terrassentüren aus Glas erkennt YOLOE mit "window" oft gar nicht (getestet: conf < 0.05),
    # mit "sliding glass door" dagegen sicher (≈ 0.4). Sie zählen als Fenster; foto3d.py macht daraus eine
    # Balkontür, wenn die Glasfläche bis zum Boden reicht.
    "sliding glass door": "fenster",
    "balcony door": "fenster",
    "french door": "fenster",
    "door": "tuer",
    # Dachfenster: "window" findet sie nicht (getestet: Dachzimmer < 0.05), "skylight" sicher (≈ 0.6)
    "skylight": "fenster",
    "roof window": "fenster",
    # Heizkörper: "radiator" allein ≈ 0.03, "wall radiator" ≈ 0.97 (Dachzimmer, Dez. 2026)
    "wall radiator": "heizkoerper",
    "potted plant": "pflanze",
    "cactus": "kaktus",
    "television": "tv",
    "computer monitor": "bildschirm",
    "laptop": "bildschirm",
    "cell phone": "handy",
    "ceiling lamp": "pendelleuchte",
    "ceiling fan": "ventilator",
    "floor lamp": "stehleuchte",
    "table lamp": "tischleuchte",
    "clock": "uhr",
    "aquarium": "aquarium",
    "rug": "teppich",
    "pile of clothes": "kleidung",
    "cardboard box": "karton",
    "book": "buch",
    "bottle": "kleinkram",
    "cup": "kleinkram",
    "bag": "kleinkram",
    "shoe": "kleinkram",
    "stove": "herd",
    "kitchen sink": "spuele",
    "refrigerator": "kuehlschrank",
    "toilet": "wc",
    "bathtub": "badewanne",
    "shower": "dusche",
    "bathroom sink": "waschbecken",
    "bunk bed": "etagenbett",
    "knife": "messer",
    "trash can": "muell",
    "fireplace": "kamin",
    # Ohne eigene Klasse landen E-Piano und Hocker als „desk“ in der Liste (Foto rotes Schlafzimmer, Dez. 2026:
    # drei „Schreibtische“). Mit eigenem Prompt gewinnt die richtige Klasse: „keyboard stand“ 0.23, „stool“ 0.31.
    "keyboard stand": "klavier",
    "electronic keyboard": "klavier",
    "piano": "klavier",
    # Ausformuliert trifft YOLOE das E-Piano deutlich besser (0.51 statt 0.11, Dez. 2026) – „desk“ bekam es sonst
    "electric piano on a stand": "klavier",
    "piano keyboard": "klavier",
    "synthesizer": "klavier",
    # Kleine Tische und Hocker sind eigene Möbel. Früher „stool“ -> stuhl, und Stühle fallen beim Vermessen weg:
    # der Holzhocker im roten Schlafzimmer (0.74!) verschwand so spurlos.
    "stool": "hocker",
    "ottoman": "hocker",
    "side table": "beistelltisch",
    # Schränke haben viele Namen; mit „wardrobe“ allein blieb die Schrankwand am Bildrand unerkannt („cabinet“ 0.33)
    "cabinet": "schrank",
    "closet": "schrank",
    "bookcase": "regal",
    "shelving unit": "regal",
    "sideboard": "kommode",
    "chest of drawers": "kommode",
}

# „desk“ ist für YOLOE ein Sammelbegriff für alles Tischartige. Steht an derselben Stelle ein genauerer Begriff fast
# gleich stark (E-Piano 1.11 gegen desk 1.10 über vier Läufe), gewinnt der genauere.
SAMMELBEGRIFF_FAKTOR = {"schreibtisch": 0.8}

# COCO-Klassen (normales YOLO)  ->  interner Typ
COCO_KLASSEN = {
    "bed": "bett", "couch": "sofa", "chair": "stuhl", "dining table": "esstisch", "potted plant": "pflanze",
    "tv": "tv", "laptop": "bildschirm", "keyboard": "bildschirm", "mouse": "kleinkram", "cell phone": "handy",
    "clock": "uhr", "vase": "vase", "book": "buch", "bottle": "kleinkram", "cup": "kleinkram",
    "backpack": "kleinkram", "handbag": "kleinkram", "suitcase": "kleinkram", "remote": "kleinkram",
    "refrigerator": "kuehlschrank", "oven": "herd", "microwave": "mikrowelle", "sink": "spuele", "toilet": "wc",
}

# Klassen, die oft verwechselt werden (Kamin -> TV, Tischlampe -> Hängelampe …), brauchen mehr Sicherheit
# Deckenleuchten: runde Wasserzeichen von Stockfotos (123RF) werden als "ceiling lamp" mit 0.45–0.52 erkannt
MIN_CONF = {"messer": 0.35, "muell": 0.3, "kamin": 0.35, "tv": 0.35, "pendelleuchte": 0.6, "ventilator": 0.4, "aquarium": 0.4, "uhr": 0.35,
            "kaktus": 0.4, "handy": 0.35, "tuer": 0.3, "fenster": 0.25,
            "spiegel": 0.3}   # Spiegel: Zettel/Poster an der Wand werden mit ~0.2 als „mirror“ erkannt

# Raumhohe Türrahmen (oft am Bildrand angeschnitten) erkennt YOLOE nur mit geringer Sicherheit (~0.2).
# Ein Objekt, das als "door" erkannt wird UND fast die ganze Bildhöhe einnimmt, ist trotzdem fast immer eine Tür.
TUER_HOCH = 0.6           # Anteil der Bildhöhe
TUER_HOCH_CONF = 0.15

KLEINKRAM = {"kleinkram", "buch", "kleidung", "karton"}
LAMPEN = {"pendelleuchte", "stehleuchte", "tischleuchte"}
BILDSCHIRME = {"tv", "bildschirm", "handy"}

# Standardmaße für die Umwandlung in eine Möbelliste (breite, tiefe, hoehe)
STANDARD_MASSE = {
    "bett": (1.4, 2.0, 0.5), "nachttisch": (0.45, 0.4, 0.5), "schreibtisch": (1.2, 0.6, 0.75),
    "sofa": (2.0, 0.9, 0.85), "sessel": (0.8, 0.8, 0.9), "couchtisch": (1.0, 0.6, 0.4),
    "esstisch": (1.4, 0.9, 0.75), "schrank": (1.5, 0.6, 2.1), "kommode": (1.0, 0.45, 0.85),
    "regal": (0.8, 0.35, 1.8), "wandregal": (0.8, 0.25, 0.3), "spiegel": (0.6, 0.04, 1.6),
    "bild": (0.7, 0.03, 0.5), "pflanze": (0.45, 0.45, 1.0), "kaktus": (0.3, 0.3, 0.6),
    "tv": (1.4, 0.45, 0.6), "aquarium": (0.8, 0.4, 1.2), "teppich": (2.0, 1.4, 0.01),
    "stuhl": (0.45, 0.5, 0.9), "stehleuchte": (0.35, 0.35, 1.6), "tischleuchte": (0.3, 0.3, 0.5),
    "pendelleuchte": (0.5, 0.5, 0.4), "herd": (0.6, 0.6, 0.9), "spuele": (0.8, 0.6, 0.9),
    "kuehlschrank": (0.6, 0.65, 1.8), "wc": (0.4, 0.65, 0.8), "badewanne": (0.75, 1.7, 0.6),
    "dusche": (0.9, 0.9, 2.0), "waschbecken": (0.6, 0.45, 0.85), "etagenbett": (0.95, 2.0, 1.6),
    "klavier": (1.4, 0.5, 0.9), "hocker": (0.4, 0.4, 0.46), "beistelltisch": (0.45, 0.45, 0.5),
}


@dataclass
class Erkennung:
    typ: str            # interner Typ (bett, schrank, …)
    label: str          # Originallabel des Modells
    conf: float
    box: tuple[float, float, float, float]   # x1, y1, x2, y2 in Pixeln (y nach unten)
    poly: Optional[list] = None               # Umriss [[x, y], …] in Pixeln (nur Segmentierungsmodelle wie YOLOE)
    klappe: bool = False                      # „Tür“, die sich als niedrige Abstellraum-Klappe herausgestellt hat
    verworfen: Optional[str] = None           # Grund, warum die Vermessung sie nicht übernommen hat (SegFormer-Tür)
    alternativen: tuple = ()                  # andere Typen, die das Modell an derselben Stelle sah: ((typ, conf), …)
    polys: tuple = ()                         # alle Außenumrisse der Maske (ein Möbel kann in Teile zerfallen)

    def norm(self, w: int, h: int) -> tuple[float, float, float, float]:
        x1, y1, x2, y2 = self.box
        return (x1 / w, y1 / h, x2 / w, y2 / h)


@dataclass
class FotoHinweis:
    stufe: str          # "✗" Problem | "!" bitte prüfen | "✓" gut | "ℹ" Info
    regel: str
    text: str


# ------------------------------------------------------------------ Erkennung
# Hauptmodell: YOLOE-26x (Ultralytics, 2026). Getestet Dez. 2026 auf dem roten Schlafzimmer: findet Schrank (0.58),
# Hocker (0.81), E-Piano (0.63), Nachttisch (0.85), wo YOLOE-11s nur „desk“ ×3 sah. CPU: ~1,5 s statt 0,3 s.
# Wird beim ersten Start von GitHub geladen (164 MB, dazu Text-Encoder mobileclip2_b.ts).
YOLO_MODELL = "yoloe-26x-seg.pt"
# Zweite Meinung (klein, 0,2 s): findet manche Möbel, die das große Modell übersieht (z. B. Kommode im möblierten
# Schlafzimmer 0.50 vs. nichts). Wird nur übernommen, wo das Hauptmodell nichts hat.
ZWEITE_MEINUNG = "yoloe-11s-seg.pt"
ZWEITE_MEINUNG_CONF = 0.4
ERSATZ_MODELLE = ("yoloe-11s-seg.pt", "yolo11n.pt")     # falls das Hauptmodell nicht geladen werden kann


def erkenne(bild: str, modell: str = YOLO_MODELL, conf: float = 0.2,
            iou_dedupe: float = 0.6, zweite_meinung: Optional[str] = ZWEITE_MEINUNG) -> tuple[list[Erkennung], tuple[int, int]]:
    """Führt YOLO auf einem Foto aus. Gibt (Erkennungen, (Breite, Höhe)) zurück.

    modell:
      "yoloe-26x-seg.pt" / "yoloe-26l-seg.pt"  -> YOLOE-26, Text-Prompts (Standard, am genauesten)
      "yoloe-11s-seg.pt" / "yoloe-11m-seg.pt"  -> YOLOE-11, Text-Prompts (schneller, ungenauer)
      "yolov8s-world.pt"                       -> YOLO-World, Text-Prompts (braucht CLIP-Download)
      "yolo11n.pt" / "yolov8n.pt" usw.         -> COCO-Modell (80 feste Klassen, kein Schrank/Spiegel/Fenster)
      eigener Pfad "best.pt"                   -> selbst trainiertes Modell (Labels = Typnamen oder WORLD_KLASSEN)
    Falls das Text-Prompt-Modell nicht lädt, wird automatisch auf yolo11n.pt (COCO) ausgewichen.
    """
    erg, groesse = _erkenne_mit(bild, modell, conf)
    knapp = list(KNAPP_VERPASST)
    if zweite_meinung and zweite_meinung != modell and _YOLO_NAME.get(modell) != zweite_meinung:
        try:
            extra, _ = _erkenne_mit(bild, zweite_meinung, max(conf, ZWEITE_MEINUNG_CONF), VARIANTEN_SCHNELL)
        except Exception:
            extra = []
        for e in extra:
            if e.typ in KLEINKRAM or e.typ in OEFFNUNGEN or e.typ not in STANDARD_MASSE:
                continue
            if any(_iou(e.box, k.box) > 0.3 or _enthalten(e.box, k.box) > 0.6 or _enthalten(k.box, e.box) > 0.6
                   for k in erg):
                continue
            e.label = e.label + " (2. Meinung)"
            erg.append(e)
    KNAPP_VERPASST[:] = knapp
    return _dedupe(erg, iou_dedupe), groesse


# Test-Time-Augmentation: Das gleiche Foto in mehreren Größen und gespiegelt. Einzelne Läufe schwanken stark
# (rotes Schlafzimmer, YOLOE-26x: Schrank 0.19 / 0.27 / 0.50 / gar nicht, E-Piano mal „desk“, mal „piano“).
# Zusammengeführt zählt, was über die Varianten hinweg stabil ist.
VARIANTEN = ((640, False), (640, True), (960, False), (960, True))      # „genau“ – „schnell“ nimmt nur die 640er (tempo.py)
VARIANTEN_SCHNELL = ((640, False),)          # für kleine Modelle / Zweitmeinung


def _lauf(m, zuordnung, rgb, groesse: int, spiegeln: bool, conf: float) -> list[Erkennung]:
    import numpy as np
    H, W = rgb.shape[:2]
    bild = rgb[:, ::-1] if spiegeln else rgb
    res = m.predict(np.ascontiguousarray(bild[:, :, ::-1]), conf=conf, imgsz=groesse, verbose=False)[0]
    masken = res.masks.data.cpu().numpy() if getattr(res, "masks", None) is not None else None
    out = []
    for i, b in enumerate(res.boxes):
        label = res.names[int(b.cls)]
        typ = zuordnung.get(label, label if label in STANDARD_MASSE else None)
        if typ is None:
            continue
        x1, y1, x2, y2 = (float(v) for v in b.xyxy[0].tolist())
        teile = _umrisse(masken[i] > 0.5, (H, W)) if masken is not None else []
        if spiegeln:
            x1, x2 = W - x2, W - x1
            teile = [[[round(W - x, 1), y] for x, y in t] for t in teile]
        poly = max(teile, key=len) if teile else None
        out.append(Erkennung(typ, label, float(b.conf), (x1, y1, x2, y2), poly, polys=tuple(teile)))
    return out


def _umrisse(maske, ziel: tuple = None, min_flaeche: float = 0.0002) -> list:
    """Alle Außenumrisse einer Maske als Polygone, in Pixeln des Fotos (`ziel` = (H, W); die Maske hat die
    Auflösung des Modell-Eingangs mit Rand). Früher: Ultralytics' masks.xy hängt die Teile einer zerfallenen Maske
    zu EINEM Polygon zusammen – gefüllt gab das Löcher und dünne Striche (Bett im Kinderzimmer: nur Kopfteil und
    vordere Matratze, die Bettdecke fehlte, Bett lag quer). Bewusst NICHT pixelgenau (retina_masks): die etwas
    großzügigeren Masken halten die verwischten Möbelkanten der Tiefenkarte aus Boden und Wänden heraus – mit
    pixelgenauen Masken wurde das rote Schlafzimmer 6,1 statt 4,5 m lang."""
    import cv2
    import numpy as np
    h, w = maske.shape[:2]
    k, _ = cv2.findContours(maske.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = []
    for c in k:
        if cv2.contourArea(c) < min_flaeche * h * w or len(c) < 3:
            continue
        c = c.reshape(-1, 2).astype(np.float32)
        if ziel is not None and tuple(ziel[:2]) != (h, w):
            from ultralytics.utils import ops
            c = np.asarray(ops.scale_coords((h, w), c, ziel, normalize=False), dtype=float)
        if len(c) >= 3:
            out.append(np.asarray(c, dtype=float).round(1).tolist())
    return out


def _ist_moebel(typ: str) -> bool:
    return typ in STANDARD_MASSE and typ not in KLEINKRAM and typ not in ("teppich",)


def fusionieren(laeufe: list[list[Erkennung]], iou: float = 0.5) -> list[Erkennung]:
    """Erkennungen mehrerer Läufe zusammenführen. Gleiches Ding = Boxen überlappen (IoU) – bei Möbeln auch über
    die Typgrenze, denn genau da schwankt das Modell (E-Piano: desk/piano/electronic keyboard). Der Typ ist der mit
    der größten Summe an Sicherheit, die Sicherheit das Mittel aus Durchschnitt (fehlt = 0) und Maximum."""
    n = len(laeufe)
    gruppen: list[list[tuple[int, Erkennung]]] = []
    for k, lauf in enumerate(laeufe):
        for e in sorted(lauf, key=lambda x: -x.conf):
            beste, best_iou = None, iou
            for g in gruppen:
                ref = max((x for _, x in g), key=lambda x: x.conf)
                gleiche_art = ref.typ == e.typ or (_ist_moebel(ref.typ) and _ist_moebel(e.typ))
                if not gleiche_art:
                    continue
                w = _iou(ref.box, e.box)
                if w > best_iou:
                    beste, best_iou = g, w
            if beste is None:
                gruppen.append([(k, e)])
            else:
                beste.append((k, e))
    out = []
    for g in gruppen:
        # je Lauf zählt pro Typ nur die beste Box – sonst gewinnt der Typ mit den meisten Synonymen im Prompt
        je_typ: dict[tuple, float] = {}
        for k, e in g:
            je_typ[(e.typ, k)] = max(je_typ.get((e.typ, k), 0.0), e.conf)
        summe: dict[str, float] = {}
        for (t, _), c in je_typ.items():
            summe[t] = summe.get(t, 0.0) + c
        typ = max(summe, key=lambda t: summe[t] * SAMMELBEGRIFF_FAKTOR.get(t, 1.0))
        je_lauf = {}
        for k, e in g:
            if e.typ == typ:
                je_lauf[k] = max(je_lauf.get(k, 0.0), e.conf)
        mittel = sum(je_lauf.values()) / n
        maximum = max(je_lauf.values())
        vertreter = max((e for k, e in g if e.typ == typ), key=lambda e: (e.poly is not None, e.conf))
        alt = tuple((t, round(c / n, 3)) for t, c in sorted(summe.items(), key=lambda x: -x[1]) if t != typ)
        out.append(Erkennung(typ, vertreter.label, round((mittel + maximum) / 2, 4), vertreter.box, vertreter.poly,
                             alternativen=alt, polys=vertreter.polys))
    return out


def _erkenne_mit(bild: str, modell: str, conf: float,
                 varianten=None) -> tuple[list[Erkennung], tuple[int, int]]:
    """varianten=None: so viele Läufe, wie das Rechentempo erlaubt (tempo.py: genau 4, schnell 2)."""
    import numpy as np
    from PIL import Image, ImageOps
    if varianten is None:
        from . import tempo
        varianten = tempo.wert("varianten")
    m, zuordnung = _yolo_laden(modell)
    rgb = np.asarray(ImageOps.exif_transpose(Image.open(bild)).convert("RGB"))
    h, w = rgb.shape[:2]
    roh = min(conf, TUER_HOCH_CONF) * (0.6 if len(varianten) > 1 else 1.0)   # Rest wird unten gefiltert
    laeufe = [_lauf(m, zuordnung, rgb, g, sp, roh) for g, sp in varianten]
    erg: list[Erkennung] = []
    KNAPP_VERPASST.clear()
    for e in (fusionieren(laeufe) if len(laeufe) > 1 else laeufe[0]):
        x1, y1, x2, y2 = e.box
        schwelle = max(conf, MIN_CONF.get(e.typ, 0.0))
        if e.typ == "tuer" and (y2 - y1) >= TUER_HOCH * h:
            schwelle = min(schwelle, TUER_HOCH_CONF)     # raumhoher Rahmen: fast sicher eine Tür
        if e.conf >= schwelle:
            erg.append(e)
        elif e.conf >= 0.5 * schwelle and ist_moebel(e.typ):
            KNAPP_VERPASST.append((e.typ, e.label, round(e.conf, 3), schwelle))
    KNAPP_VERPASST.sort(key=lambda k: -k[2])
    return erg, (w, h)


KNAPP_VERPASST: list[tuple] = []     # Möbel knapp unter der Schwelle aus dem letzten Lauf – nur für die Diagnose


_YOLO: dict = {}
_YOLO_NAME: dict = {}          # gewünschtes Modell -> tatsächlich geladenes (nach Ersatz)


def _yolo_laden(modell: str):
    """YOLO samt Text-Prompts nur einmal laden: Laden + Text-Encoder dauern ~10× länger als die Erkennung."""
    if modell in _YOLO:
        return _YOLO[modell]
    from ultralytics import YOLO

    prompts = list(WORLD_KLASSEN)
    name = modell.lower()
    try:
        if "yoloe" in name:
            from ultralytics import YOLOE
            m = YOLOE(modell)
            m.set_classes(prompts, m.get_text_pe(prompts))
            zuordnung = WORLD_KLASSEN
        elif "world" in name:
            from ultralytics import YOLOWorld
            m = YOLOWorld(modell)
            m.set_classes(prompts)
            zuordnung = WORLD_KLASSEN
        else:
            m = YOLO(modell)
            zuordnung = {**COCO_KLASSEN, **WORLD_KLASSEN}
    except Exception as fehler:          # z.B. kein Internet für Download oder Text-Encoder
        kette = (YOLO_MODELL,) + ERSATZ_MODELLE
        i = kette.index(modell) if modell in kette else -1
        if i + 1 >= len(kette):
            raise
        ersatz = kette[i + 1]
        print(f"⚠ {modell} konnte nicht geladen werden ({fehler.__class__.__name__}) – nutze {ersatz}.")
        m, zuordnung = _yolo_laden(ersatz)
        _YOLO_NAME[modell] = _YOLO_NAME.get(ersatz, ersatz)
    _YOLO[modell] = (m, zuordnung)
    _YOLO_NAME.setdefault(modell, modell)
    return m, zuordnung


def _iou(a, b) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def _enthalten(a, b) -> float:
    """Anteil der Box a, der in Box b liegt."""
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    fa = (a[2] - a[0]) * (a[3] - a[1])
    return ix * iy / fa if fa > 0 else 0.0


OEFFNUNGEN = {"fenster", "tuer"}
ENTHALTEN_DOPPELT = OEFFNUNGEN | {"heizkoerper"}


def _dedupe(erg: list[Erkennung], schwelle: float) -> list[Erkennung]:
    """Doppelte Boxen gleichen Typs (z.B. 'chair' + 'office chair') zusammenfassen.
    Fenster/Türen: Ein Flügel oder Teilfeld INNERHALB einer schon erkannten Öffnung ist kein zweites Fenster
    (Balkontür = festes Glasfeld + Türflügel wird sonst dreimal erkannt)."""
    # 1. Sammelboxen zuerst weg: eine Box, die zwei andere Möbel fast ganz umschließt, ist die Gruppe („desk“ über
    #    Tisch + Piano). Früher kam das zuletzt – bis dahin hatte die Sammelbox das Piano schon verdrängt.
    #    Stuhl, Hocker und Lampe zählen nicht mit: die stehen ganz normal vor, unter oder auf einem echten Tisch.
    moebel = [e for e in erg if ist_moebel(e.typ) and e.typ not in GEHOERT_ZUM_TISCH]
    sammel = {id(e) for e in moebel
              if sum(1 for k in moebel if k is not e and k.conf >= e.conf * 0.5 and _enthalten(k.box, e.box) > 0.8
                     and _iou(k.box, e.box) < 0.8) >= 2
              and e.typ not in ("bett", "sofa", "esstisch", "schrank", "regal")}
    erg = _genauer_begriff(sorted((e for e in erg if id(e) not in sammel), key=lambda e: -e.conf))
    behalten: list[Erkennung] = []
    for e in erg:
        doppelt = any(e.typ == k.typ and (_iou(e.box, k.box) > schwelle or
                                          (e.typ in ENTHALTEN_DOPPELT and _enthalten(e.box, k.box) > 0.7))
                      for k in behalten)
        # Ein schwächeres Möbel fast ganz in einem stärkeren ANDEREN Möbel ist meist dasselbe Ding unter falschem
        # Namen (E-Piano zusätzlich als „desk“ 0.28 im „electronic keyboard“ 0.51).
        verdeckt = ist_moebel(e.typ) and any(
            k.typ != e.typ and ist_moebel(k.typ) and k.typ != "bett"
            and k.conf > e.conf and _enthalten(e.box, k.box) > 0.75 for k in behalten)
        if not doppelt and not verdeckt:
            behalten.append(e)
    return behalten


GEHOERT_ZUM_TISCH = {"stuhl", "hocker", "tischleuchte", "bild", "spiegel", "pflanze", "kaktus"}
GENAUER = {"klavier": "schreibtisch"}     # genauer Begriff -> Sammelbegriff, unter dem YOLOE dasselbe Ding oft führt


def _genauer_begriff(erg: list[Erkennung]) -> list[Erkennung]:
    """Steckt ein „Klavier“ in einem etwa gleich sicheren „Schreibtisch“, ist beides das Klavier samt Ständer:
    Typ vom genaueren Begriff, Umriss vom größeren."""
    weg = set()
    for k in erg:
        sammelbegriff = GENAUER.get(k.typ)
        if sammelbegriff is None:
            continue
        fk = max((k.box[2] - k.box[0]) * (k.box[3] - k.box[1]), 1.0)
        for e in erg:
            if e.typ != sammelbegriff or id(e) in weg or _enthalten(k.box, e.box) < 0.75:
                continue
            fe = max((e.box[2] - e.box[0]) * (e.box[3] - e.box[1]), 1.0)
            if fk / fe < 0.3 or k.conf < SAMMELBEGRIFF_FAKTOR.get(e.typ, 1.0) * e.conf:
                continue                                  # kleines Keyboard auf einem echten Schreibtisch
            k.alternativen = ((e.typ, round(e.conf, 3)),)
            k.box = (min(k.box[0], e.box[0]), min(k.box[1], e.box[1]), max(k.box[2], e.box[2]), max(k.box[3], e.box[3]))
            k.polys = tuple(e.polys or ([e.poly] if e.poly else [])) + tuple(k.polys or ([k.poly] if k.poly else []))
            k.poly = e.poly or k.poly
            weg.add(id(e))
    return [e for e in erg if id(e) not in weg]


def speichere_erkennungen(erk: list[Erkennung], groesse: tuple[int, int], pfad: str) -> None:
    with open(pfad, "w", encoding="utf-8") as f:
        json.dump({"groesse": groesse, "erkennungen": [asdict(e) for e in erk]}, f, indent=2, ensure_ascii=False)


def lade_erkennungen(pfad: str) -> tuple[list[Erkennung], tuple[int, int]]:
    with open(pfad, encoding="utf-8") as f:
        d = json.load(f)
    return [Erkennung(e["typ"], e["label"], e["conf"], tuple(e["box"]), e.get("poly"),
                      polys=tuple(e.get("polys") or ()))
            for e in d["erkennungen"]], tuple(d["groesse"])


# ------------------------------------------------------------------ Bild-Geometrie (normiert 0..1, y nach unten)
def _h_ueberlapp(a, b) -> float:
    """Horizontale Überlappung relativ zur schmaleren Box."""
    ov = min(a[2], b[2]) - max(a[0], b[0])
    return max(0.0, ov) / max(1e-6, min(a[2] - a[0], b[2] - b[0]))


def _ueber(a, b, toleranz: float = 0.05) -> bool:
    """a liegt im Bild oberhalb von b (Unterkante a über Oberkante b)."""
    return a[3] <= b[1] + toleranz


def _h_abstand(a, b) -> float:
    return max(0.0, max(a[0], b[0]) - min(a[2], b[2]))


# ------------------------------------------------------------------ Foto-Regeln
def foto_empfehlungen(erk: list[Erkennung], groesse: tuple[int, int], raumtyp: str = "schlafzimmer") -> list[FotoHinweis]:
    w, h = groesse
    n = {e.typ: [] for e in erk}
    for e in erk:
        n[e.typ].append(e.norm(w, h))
    anz = Counter(e.typ for e in erk)
    schlaf = raumtyp in ("schlafzimmer", "gaestezimmer", "studio")
    H: list[FotoHinweis] = []

    def add(stufe, regel, text):
        H.append(FotoHinweis(stufe, regel, text))

    betten = n.get("bett", [])
    sitz = betten + n.get("sofa", []) + n.get("schreibtisch", [])

    # F01 Bildschirme / Elektronik
    bs = sum(anz[t] for t in BILDSCHIRME)
    if schlaf and bs:
        add("✗", "F01", f"{bs} Bildschirm(e)/Elektronik im Schlafzimmer erkannt (TV, Monitor, Laptop, Handy). "
                        "Möglichst raus; sonst nachts ausschalten und abdecken (glänzend schwarz wirkt wie ein Spiegel).")

    # F02 Spiegel
    for sp in n.get("spiegel", []):
        if schlaf:
            add("!", "F02", "Spiegel im Schlafzimmer: Prüfe, ob du dich vom Bett aus siehst – wenn ja, umhängen "
                            "oder abdecken. Nie am Fußende.")
        for b in betten:
            if _h_abstand(sp, b) < 0.08 or _h_ueberlapp(sp, b) > 0.3:
                add("✗", "F02", "Spiegel hängt direkt beim/über dem Bett – Spiegel wirken wie Türen und bringen Unruhe.")
                break

    # F03 Regale über dem Bett / Schreibtisch
    for r in n.get("wandregal", []) + n.get("regal", []):
        for b in betten:
            if _h_ueberlapp(r, b) > 0.3 and _ueber(r, b):
                add("✗", "F03", "Regal über dem Bett erkannt – wie eine Klinge über dem Kopf. Bitte abmontieren/versetzen.")
        for d in n.get("schreibtisch", []):
            if _h_ueberlapp(r, d) > 0.3 and _ueber(r, d) and (r[3] - r[1]) < 0.25:
                add("!", "F03", "Wandregal über dem Schreibtisch – wirkt bedrückend; besser hinter oder neben dich.")

    # F04 Bilder über dem Bett
    for bi in n.get("bild", []):
        for b in betten:
            if _h_ueberlapp(bi, b) > 0.3 and _ueber(bi, b):
                add("!", "F04", "Bild über dem Bett: nur leichte Bilder/Textilien, keine schweren Rahmen mit Glas.")

    # F05 Leuchten / Ventilator über Bett oder Sitzplatz
    for l in n.get("pendelleuchte", []) + n.get("ventilator", []):
        for s in sitz:
            if _h_ueberlapp(l, s) > 0.4 and _ueber(l, s, 0.0) and l[1] < 0.3:
                add("!", "F05", "Hängeleuchte/Ventilator scheint über Bett bzw. Sitzplatz zu hängen – "
                                "nichts Schweres über dem Kopf (leichte Papierleuchte ist ok).")
                break

    # F06 Fenster hinter dem Bett
    for f in n.get("fenster", []):
        for b in betten:
            if _h_ueberlapp(f, b) > 0.5 and _ueber(f, b, 0.12) and b[1] - f[3] < 0.15:
                add("!", "F06", "Fenster direkt über/hinter dem Bett: Falls das Kopfteil am Fenster steht → umstellen; "
                                "sonst massives Kopfteil, Brüstung höher als Kopfteil, schwere Vorhänge.")

    # F07 Tür in Bettachse
    for t in n.get("tuer", []):
        for b in betten:
            mx = (t[0] + t[2]) / 2
            if b[0] < mx < b[2]:
                add("!", "F07", "Tür liegt im Bild in Linie mit dem Bett – prüfe, dass die Füße nicht direkt zur Tür zeigen.")

    # F08 Pflanzen
    pfl = n.get("pflanze", [])
    for p in pfl:
        if schlaf:
            nah = any(_h_abstand(p, b) < 0.05 for b in betten)
            add("✗" if nah else "!", "F08", "Pflanze " + ("direkt am Bett" if nah else "im Schlafzimmer") +
                ": im Schlafzimmer möglichst keine – wenn doch, als Gruppe direkt ans Fenster, weit weg vom Bett.")
        fenster = n.get("fenster", [])
        if fenster and all(_h_abstand(p, f) > 0.15 for f in fenster):
            add("!", "F08", "Pflanze steht weit vom Fenster – braucht Licht (eine tote Pflanze ist schlechter als keine).")
    if anz["kaktus"]:
        add("✗", "F08", "Kaktus erkannt: stachelig, steht für unwirtliches Klima – nicht in die Wohnung (draußen ok).")
    if raumtyp in ("wohnzimmer", "buero", "esszimmer") and not pfl:
        add("ℹ", "F08", "Keine Pflanze erkannt: Ein paar großblättrige Pflanzen (Monstera, Geldbaum) nahe dem Fenster "
                        "bringen Leben (Holz-Element).")

    # F09 Unordnung / untere-Drittel-Regel
    klein = [e for e in erk if e.typ in KLEINKRAM]
    if len(klein) >= 6:
        add("✗", "F09", f"{len(klein)} lose Gegenstände (Kleidung, Kartons, Flaschen, Bücher …) erkannt – Unordnung "
                        "blockiert Chi. Kategorien bilden und alles verstauen.")
    oben = [e for e in klein if e.norm(w, h)[3] < 0.4]
    if len(oben) >= 2:
        add("!", "F09", "Stauraum/Gegenstände im oberen Bildbereich – untere Drittel = Stauraum, obere zwei Drittel "
                        "frei für Deko.")
    if anz["kleidung"]:
        add("✗", "F09", "Kleidung liegt herum – Schrank ordentlich, nicht vollstopfen; Bett morgens machen.")

    # F10 Uhr
    if anz["uhr"] and raumtyp in ("schlafzimmer", "esszimmer", "gaestezimmer"):
        add("✗", "F10", "Uhr erkannt – im Schlaf- und Esszimmer erzeugt sie Zeitdruck.")

    # F11 Aquarium
    if anz["aquarium"] and schlaf:
        add("✗", "F11", "Aquarium im Schlafzimmer = viel Yang/Wasser – besser ins Wohnzimmer oder Büro.")

    # F12 Schreibtisch vor dem Fenster
    for d in n.get("schreibtisch", []):
        for f in n.get("fenster", []):
            if _h_ueberlapp(f, d) > 0.5 and _ueber(f, d, 0.15):
                add("!", "F12", "Schreibtisch steht wohl direkt vor dem Fenster – Blendung/Ablenkung. Ideal: Fenster seitlich, "
                                "Wand im Rücken, Tür im Blick.")
    if schlaf and n.get("schreibtisch") and betten:
        d, b = n["schreibtisch"][0], betten[0]
        if _h_abstand(d, b) < 0.05:
            add("!", "F13", "Schreibtisch direkt neben dem Bett – Zonen trennen (Arbeiten näher zur Tür, Schlafen hinten).")

    # F14 Nachttische
    if betten:
        nt = anz["nachttisch"]
        if nt == 0:
            add("ℹ", "F14", "Keine Nachttische erkannt – ein Paar mit gleichem visuellem Gewicht (rund oder niedriger als "
                            "die Matratze) stabilisiert das Bett.")
        elif nt == 1:
            add("!", "F14", "Nur ein Nachttisch – für Balance (und Offenheit für einen Partner) auf beiden Seiten einen.")
        else:
            add("✓", "F14", "Nachttische auf beiden Seiten – gut.")

    # F15 hohe Regale
    for r in n.get("regal", []):
        if r[3] - r[1] > 0.55:
            add("!", "F15", "Hohes (offenes) Regal – offene Regale erzeugen aggressives Chi; besser niedrig oder mit Türen.")

    # F16 Licht
    lampen = sum(anz[t] for t in LAMPEN)
    if lampen < 2:
        add("ℹ", "F16", f"{lampen} Lampe(n) erkannt – besser mehrere niedrige Lichtquellen (3 von 4 Ecken), "
                        "gleiche Farbtemperatur ~2700 K" + (", im Schlafzimmer diffus" if schlaf else "") + ".")

    # F17 mehrere Schränke
    if anz["schrank"] >= 2:
        add("!", "F17", "Mehrere Schränke = viele Ecken. Ein großer bzw. Einbauschrank wirkt ruhiger.")

    # F18 Wohnzimmer: Sitzkreis / TV
    if raumtyp in ("wohnzimmer", "studio") and n.get("sofa"):
        if not anz["couchtisch"]:
            add("!", "F18", "Kein Couchtisch erkannt – er verankert den Raum und verbindet die Sitzplätze.")
        if not anz["sessel"]:
            add("ℹ", "F18", "Sofa allein – mit Sessel oder Hocker zum geschlossenen Sitzkreis ergänzen (Sessel zum Sofa drehen).")
        for tv in n.get("tv", []):
            mx = (tv[0] + tv[2]) / 2
            if 0.33 < mx < 0.66 and (tv[2] - tv[0]) > 0.2:
                add("!", "F18", "Fernseher steht prominent in der Bildmitte – lieber in eine Ecke, niedrig, nicht über Kamin.")

    # F19 Esstisch: gerade Stuhlanzahl
    if n.get("esstisch") and raumtyp in ("esszimmer", "wohnzimmer", "studio"):
        st = anz["stuhl"]
        if st % 2 == 1:
            add("!", "F19", f"{st} Stühle erkannt – gerade Anzahl, alle gleich, keiner an den Tischecken.")

    # F20 Messer offen (Küche)
    if anz["messer"] and raumtyp in ("kueche", "studio", "esszimmer"):
        add("✗", "F20", "Messer liegen offen – Messer stehen für Aggression; in Schubladen aufbewahren.")
    # F21 Mülleimer sichtbar
    if anz["muell"]:
        add("!", "F21", "Mülleimer ist sichtbar – Müll und Recycling möglichst verstecken.")
    # F22 Fernseher über dem Kamin
    for tv in n.get("tv", []):
        for k in n.get("kamin", []):
            if _h_ueberlapp(tv, k) > 0.4 and _ueber(tv, k, 0.1):
                add("✗", "F22", "Fernseher über dem Kamin – dort bekommt er zu viel Bedeutung; lieber niedrig in eine Ecke.")

    if betten and not any(x.stufe == "✗" for x in H):
        add("✓", "F00", "Keine groben Probleme im Bild erkannt.")
    add("ℹ", "F99", "Foto-Hinweise sind Schätzungen aus 2D-Bildlage. Für Kommandoposition, Türlinie und Chi-Bahn "
                    "Raummaße in mein_zimmer.py eintragen und den Optimierer laufen lassen.")
    return H


# ------------------------------------------------------------------ Raumtyp erkennen
def raumtyp_erkennen(erk: list[Erkennung]) -> str:
    """Schätzt den Raumtyp aus den erkannten Objekten (Bett -> Schlafzimmer, WC -> Bad, …)."""
    da = {e.typ for e in erk if e.conf >= 0.3} or {e.typ for e in erk}
    if da & {"wc", "badewanne", "dusche"}:
        return "bad"
    if da & {"herd", "spuele", "kuehlschrank"} and not da & {"bett", "sofa"}:
        return "kueche"
    if "bett" in da and da & {"herd", "spuele", "kuehlschrank"}:
        return "studio"                 # Bett + Küche im selben Raum
    if "etagenbett" in da:
        return "kinderzimmer"
    if "bett" in da:
        return "schlafzimmer"
    if "sofa" in da or "tv" in da:
        return "wohnzimmer"
    if "esstisch" in da:
        return "esszimmer"
    if "schreibtisch" in da or "bildschirm" in da:
        return "buero"
    return "schlafzimmer"


# ------------------------------------------------------------------ Brücke zum Optimierer
def zu_moebelliste(erk: list[Erkennung]) -> list[Moebel]:
    """Erkannte Möbel -> Moebel-Objekte mit Standardmaßen (bitte nachmessen und anpassen!)."""
    liste: list[Moebel] = []
    zaehler = Counter()
    betten, sofas = [], []
    for e in sorted(erk, key=lambda e: e.typ != "bett" and e.typ != "sofa"):
        if e.typ not in STANDARD_MASSE or e.typ in ("teppich",):
            continue
        zaehler[e.typ] += 1
        b, t, hh = STANDARD_MASSE[e.typ]
        name = e.typ.capitalize() + (f" {zaehler[e.typ]}" if zaehler[e.typ] > 1 else "")
        m = Moebel(e.typ, b, t, hh, name=name, rund=e.typ in ("pflanze", "kaktus"))
        if e.typ == "bett":
            betten.append(m)
        if e.typ == "sofa":
            sofas.append(m)
        if e.typ == "nachttisch" and betten:
            m.gehoert_zu = betten[0].name
            m.seite = "links" if zaehler["nachttisch"] % 2 == 1 else "rechts"
        if e.typ == "couchtisch" and sofas:
            m.gehoert_zu, m.seite, m.abstand = sofas[0].name, "vorne", 0.45
        liste.append(m)
    return liste


def zu_profil(erk: list[Erkennung], raumtyp: str = "schlafzimmer") -> dict:
    """Teil-Profil für den Ausstattungs-Check aus den Erkennungen."""
    anz = Counter(e.typ for e in erk)
    return {
        "computer_im_raum": anz["bildschirm"] + anz["tv"] > 0,
        "smartphone_am_bett": anz["handy"] > 0,
        "uhr_im_raum": anz["uhr"] > 0,
        "anzahl_lichtquellen": sum(anz[t] for t in LAMPEN),
        "unordnung": sum(anz[t] for t in KLEINKRAM) >= 6,
        "kleiderschrank": "mehrere" if anz["schrank"] >= 2 else ("freistehend" if anz["schrank"] else None),
        "pflanzenarten": (["kaktus"] if anz["kaktus"] else []),
        "messer_sichtbar": anz["messer"] > 0,
        "muell_sichtbar": anz["muell"] > 0,
    }


# ------------------------------------------------------------------ Ausgabe
FARBE = {"✗": (214, 40, 40), "!": (244, 162, 97), "✓": (42, 157, 143), "ℹ": (100, 100, 100)}


def zeichne_erkennungen(bild: str, erk: list[Erkennung], ziel: str) -> None:
    from PIL import Image, ImageDraw
    img = Image.open(bild).convert("RGB")
    d = ImageDraw.Draw(img)
    st = max(2, img.width // 400)
    for e in erk:
        farbe = (42, 157, 143) if e.typ in ("bett", "sofa", "schreibtisch") else (231, 111, 81)
        d.rectangle(e.box, outline=farbe, width=st)
        txt = f"{e.typ} {e.conf:.2f}"
        x, y = e.box[0], max(0, e.box[1] - 14 * st // 2 - 4)
        d.rectangle((x, y, x + 7 * len(txt) * st // 2 + 6, y + 14 * st // 2 + 4), fill=farbe)
        d.text((x + 3, y + 2), txt, fill=(255, 255, 255))
    img.save(ziel)


def text_bericht(erk: list[Erkennung], hinweise: list[FotoHinweis]) -> str:
    z = ["=== Foto-Analyse ===", "Erkannt: " + ", ".join(f"{k}×{v}" for k, v in Counter(e.typ for e in erk).most_common()), ""]
    reihenfolge = {"✗": 0, "!": 1, "ℹ": 2, "✓": 3}
    for x in sorted(hinweise, key=lambda x: reihenfolge[x.stufe]):
        z.append(f"  {x.stufe} [{x.regel}] {x.text}")
    return "\n".join(z)


# ------------------------------------------------------------------ Erkennung von Hand korrigieren
# Die Möbelerkennung irrt sich bei manchen Fotos hartnäckig (E-Piano als Schreibtisch, Schrank am Bildrand übersehen).
# Darum zeigt die App vor dem Ergebnis die erkannten Möbel nummeriert und lässt sie korrigieren.
KORREKTUR_TYPEN = {
    "weg": "weg", "löschen": "weg", "loeschen": "weg", "nichts": "weg", "falsch": "weg", "entfernen": "weg", "-": "weg",
    "tisch": "esstisch", "esstisch": "esstisch", "piano": "klavier", "e-piano": "klavier", "keyboard": "klavier",
    "hocker": "hocker", "pouf": "hocker", "stuhl": "stuhl", "beistelltisch": "beistelltisch",
    "kleiner tisch": "beistelltisch", "tischchen": "beistelltisch", "sessel": "sessel", "sofa": "sofa", "couch": "sofa", "bett": "bett",
    "schrank": "schrank", "kleiderschrank": "schrank", "kommode": "kommode", "regal": "regal", "nachttisch": "nachttisch",
    "schreibtisch": "schreibtisch", "pult": "schreibtisch", "klavier": "klavier", "pflanze": "pflanze", "tv": "tv",
    "fernseher": "tv", "couchtisch": "couchtisch", "stehleuchte": "stehleuchte", "stehlampe": "stehleuchte",
    "spiegel": "spiegel", "teppich": "teppich", "tischlampe": "tischleuchte",
    "tischleuchte": "tischleuchte", "bild": "bild", "etagenbett": "etagenbett", "aquarium": "aquarium",
    "sideboard": "kommode", "wardrobe": "schrank",
}


UNSICHER_CONF = 0.5     # darunter fragt die App nach („❓ bitte prüfen“)


def ist_unsicher(e: Erkennung) -> bool:
    """Unsicher = geringe Sicherheit ODER ein anderer Typ war an derselben Stelle fast genauso stark."""
    if e.conf < UNSICHER_CONF:
        return True
    return bool(e.alternativen) and e.alternativen[0][1] >= 0.6 * e.conf


def ist_moebel(typ: str) -> bool:
    return typ in STANDARD_MASSE and typ not in KLEINKRAM and typ != "teppich"


def moebel_liste(erk: list[Erkennung]) -> list[Erkennung]:
    """Die Möbel unter den Erkennungen, von links nach rechts – diese Reihenfolge = Nummern in der App."""
    return sorted((e for e in erk if ist_moebel(e.typ)), key=lambda e: (e.box[0] + e.box[2]) / 2)


def box_schluessel(e: Erkennung) -> str:
    return ",".join(str(int(round(v))) for v in e.box)


def korrektur_typ(text: str) -> Optional[str]:
    """Eingabe der Person („E-Piano“, „weg“, „Schrank“) -> interner Typ, „weg“ oder None (unbekannt)."""
    t = (text or "").strip().lower()
    if not t:
        return None
    if t in KORREKTUR_TYPEN:
        return KORREKTUR_TYPEN[t]
    return t if t in STANDARD_MASSE else None


def korrekturen_anwenden(erk: list[Erkennung], korrekturen: Optional[dict]) -> list[Erkennung]:
    """korrekturen: {box_schluessel: neuer Typ | "weg"}. Korrigierte Möbel gelten als sicher erkannt."""
    if not korrekturen:
        return erk
    out = []
    for e in erk:
        neu = korrekturen.get(box_schluessel(e))
        if neu is None or neu == e.typ:
            out.append(e)
        elif neu != "weg":
            out.append(Erkennung(neu, f"{e.label} → von Hand: {neu}", max(e.conf, 0.95), e.box, e.poly,
                                 polys=e.polys))
    return out


def zeichne_moebel_nummern(rgb, erk: list[Erkennung], ziel: str) -> str:
    """Foto mit den nummerierten Möbeln (gleiche Nummern wie in der Tabelle der App)."""
    from PIL import Image, ImageDraw, ImageFont
    img = Image.fromarray(rgb).convert("RGB")
    d = ImageDraw.Draw(img)
    st = max(2, img.width // 300)
    try:
        schrift = ImageFont.load_default(size=max(14, img.width // 45))
    except TypeError:
        schrift = ImageFont.load_default()
    farben = [(230, 57, 70), (42, 157, 143), (233, 196, 106), (69, 123, 157), (244, 162, 97), (131, 56, 236)]
    for i, e in enumerate(moebel_liste(erk), 1):
        unsicher = ist_unsicher(e)
        f = (255, 140, 0) if unsicher else farben[(i - 1) % len(farben)]
        x1, y1, x2, y2 = e.box
        d.rectangle([x1, y1, x2, y2], outline=f, width=st * (2 if unsicher else 1))
        text = f"{i} {e.typ}" + (" ?" if unsicher else "")
        tb = d.textbbox((x1, y1), text, font=schrift)
        d.rectangle([x1, y1, tb[2] + 8, tb[3] + 6], fill=f)
        d.text((x1 + 4, y1 + 2), text, fill="white", font=schrift)
    img.save(ziel, quality=90)
    return ziel


# ------------------------------------------------------------------ Aufräumen vor der Erkennung
# Kleider, Kartons und Kram verdecken Möbel und den Boden. Getestet (Dez. 2026, rotes Schlafzimmer, 12 % des Bildes
# Kram): Kram per LaMa wegretuschiert -> der Kleiderschrank am Bildrand wird gefunden, den das Modell im
# unaufgeräumten Foto nie sah. Aber: im fast aufgeräumten möblierten Schlafzimmer (1 % Kram) ging dafür eine
# Kommode verloren. Darum: nur bei viel Kram, und nur als ZUSATZ – Möbel aus dem aufgeräumten Bild kommen dazu,
# wo das Original nichts hat; nichts aus dem Original fällt weg.
AUFRAEUMEN_AB = 0.05        # Anteil des Bildes mit Kram, ab dem aufgeräumt wird
AUFRAEUMEN_CONF = 0.3


def kram_maske(erk: list[Erkennung], w: int, h: int):
    import cv2
    import numpy as np
    m = np.zeros((h, w), np.uint8)
    for e in erk:
        if e.typ in KLEINKRAM and (e.polys or e.poly):
            cv2.fillPoly(m, [np.array(t, np.int32) for t in (e.polys or [e.poly])], 255)
    return cv2.dilate(m, np.ones((15, 15), np.uint8)) > 0


def aufgeraeumt_erkennen(pfad: str, erk: list[Erkennung], conf: float = 0.2,
                         status: Optional[dict] = None) -> list[Erkennung]:
    """Zusätzliche Möbel aus einer aufgeräumten Kopie des Fotos (Kram wegretuschiert). Leer, wenn kaum Kram.
    status bekommt unter „Aufräumen (LaMa)“, ob der Schritt lief – ein Ausfall war früher nur in der Konsole zu sehen."""
    status = {} if status is None else status
    import numpy as np
    from PIL import Image
    rgb = np.asarray(Image.open(pfad).convert("RGB"))
    h, w = rgb.shape[:2]
    maske = kram_maske(erk, w, h)
    if maske.mean() < AUFRAEUMEN_AB:
        status["Aufräumen (LaMa)"] = f"ok: nicht nötig ({maske.mean():.0%} Kram im Bild)"
        return []
    try:
        from .foto_korrektur import _lama
        sauber = _lama(rgb, maske)
    except Exception as fehler:               # kein LaMa (offline): dann eben ohne
        print(f"⚠ Aufräumen übersprungen ({fehler.__class__.__name__}).")
        status["Aufräumen (LaMa)"] = f"AUSFALL: {fehler.__class__.__name__}: {str(fehler)[:120]}"
        return []
    with bilddatei(sauber) as tmp:
        neu, _ = erkenne(tmp, conf=conf, zweite_meinung=None)
    extra = []
    for e in neu:
        if not ist_moebel(e.typ) or e.conf < AUFRAEUMEN_CONF:
            continue
        if any(_iou(e.box, k.box) > 0.3 or _enthalten(e.box, k.box) > 0.6 or _enthalten(k.box, e.box) > 0.6
               for k in erk if ist_moebel(k.typ) or k.typ in OEFFNUNGEN):
            continue
        e.label = e.label + " (aufgeräumt)"
        extra.append(e)
    status["Aufräumen (LaMa)"] = f"ok: {maske.mean():.0%} Kram entfernt, {len(extra)} Möbel zusätzlich gefunden"
    return extra


@contextmanager
def bilddatei(rgb):
    """Bild als eigene, eindeutig benannte Datei (wird danach gelöscht). Früher lag jedes Foto unter demselben festen
    Namen im Temp-Ordner: liefen zwei Auswertungen gleichzeitig, kamen Möbel aus dem falschen Foto in den Grundriss."""
    from PIL import Image
    fd, pfad = tempfile.mkstemp(prefix="fengshui_", suffix=".jpg")
    os.close(fd)
    try:
        Image.fromarray(rgb).save(pfad, quality=95)
        yield pfad
    finally:
        os.unlink(pfad)


def modell_status(gewuenscht: Optional[str] = None) -> str:
    """Welches YOLO-Modell wirklich lief („AUSFALL“, wenn ein Ersatzmodell einspringen musste)."""
    g = gewuenscht or YOLO_MODELL
    echt = _YOLO_NAME.get(g)
    if echt is None:
        return "nicht gelaufen"
    if echt == g:
        return f"ok: {g}"
    ohne = " – das Ersatzmodell kennt KEINE Schränke, Nachttische, Fenster und Türen" if "yoloe" not in echt else ""
    return f"AUSFALL: {g} ließ sich nicht laden, Ersatz {echt}{ohne}"
