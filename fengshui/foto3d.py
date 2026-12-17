"""
Zimmer automatisch aus EINEM Foto vermessen – ohne Meter-Eingabe.

Pipeline
--------
1. Tiefenkarte: "Depth Anything V2 – Metric Indoor" schätzt für jedes Pixel die
   Entfernung in METERN (trainiert auf Innenräumen).
2. Kamera: Brennweite aus den EXIF-Daten des Fotos (oder Standard-Blickwinkel).
3. 3D-Punktwolke: jedes Pixel wird mit Tiefe + Brennweite in 3D zurückprojiziert.
4. Boden: RANSAC sucht die größte waagerechte Ebene unten im Bild.
5. Wände: Punkte zwischen 0,4 m und 2 m Höhe (ohne Möbel) werden auf den Boden
   projiziert; die Ausrichtung der Wände wird gesucht, die Wandlinien als
   Häufungen ("Peaks") gefunden → Raumbreite und -tiefe.
6. Möbel: YOLOE-Masken × Punktwolke → Grundfläche, Höhe, Wand im Rücken.
   Türen/Fenster → Wand, Position, Breite, Brüstung.
7. Ergebnis: Raum + Möbel mit Positionen (deine JETZIGE Einrichtung) →
   direkt bewertbar und optimierbar.

Grenzen (ehrlich):
  • Genauigkeit typischerweise ±10–20 cm, bei schwierigen Fotos mehr.
  • Ein Foto sieht nur einen Teil des Raums. Wände HINTER der Kamera werden
    geschätzt (Option `kamera_in_ecke=True`: du stehst beim Fotografieren in einer Ecke).
  • Verdeckte Möbel und verdeckte Rückseiten werden mit Standardmaßen ergänzt.
  Darum: Ergebnis kurz prüfen; einzelne Werte kannst du jederzeit überschreiben.

Bestes Foto: aus einer Zimmerecke diagonal in die gegenüberliegende Ecke,
Weitwinkel (0,5×), Handy auf Brusthöhe, möglichst gerade gehalten, Raum hell,
die Tür im Bild oder direkt hinter dir.
"""
from __future__ import annotations

import copy
import hashlib
import math
import threading
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from .ausmessen import (Sichtbar, ausdehnung, bett_ausrichten, bett_lage, maskenrand, moebel_ausrichten, passende_wand,
                        sichtbarkeit)
from .foto import STANDARD_MASSE, Erkennung
from .moebelmasse import TEILSTUECK, masse
from .modell import VEKTOR_ROT, VORNE_ZUR_WAND, WAND_NORMALE, Bewohner, Layout, Moebel, Oeffnung, Raum

TIEFENMODELL = "depth-anything/Depth-Anything-V2-Metric-Indoor-Base-hf"

WANDOBJEKTE_FOTO = {"tuer", "fenster", "spiegel", "bild", "wandregal", "uhr"}
BODENMOEBEL = {"bett", "nachttisch", "schreibtisch", "sofa", "sessel", "couchtisch", "esstisch", "schrank",
               "kommode", "regal", "pflanze", "kaktus", "tv", "aquarium", "stuhl", "klavier", "hocker",
               "beistelltisch"}
NICHT_ALS_MOEBEL = {"stuhl"}       # Stühle gehören zum Tisch, nicht in die Möbelliste (Hocker sind eigene Möbel)
STANDARD_TUER_HOEHE = 2.0
KLAPPE_MAX_HOEHE = 1.5            # m – niedrigere „Türen“ sind Kniestock-/Abstellraum-Klappen, keine Zimmertür
# Zusätzliche Prüfung für Türen, die nur SegFormer gefunden hat (YOLOE-Türen bleiben wie bisher)
SEG_TUER_HOEHE = (1.75, 2.7)      # m – Oberkante einer Zimmertür (Altbau bis ca. 2,6 m)
SEG_TUER_BREITE = (0.45, 1.9)     # m – einflügelig bis zweiflügelig; breiter = Schrankfront
SEG_TUER_BODEN = 0.3              # m – Unterkante höchstens so hoch (eine Tür steht auf dem Boden)
KANTE_RELATIV = 0.04              # Tiefensprung je Rasterschritt, ab dem ein Pixel als Kante gilt
HINDERNIS_WANDABSTAND = 0.25      # m – Wandpunkte weiter innen als das gehören zu einem Hindernis
HINDERNIS_MIN_PUNKTE = 3          # so viele Punkte je 10-cm-Zelle (Rauschen der Tiefenschätzung ignorieren)
BELEGT_RAND = 2.0                  # % der Messpunkte dürfen hinter einer geschätzten Wand liegen (Rauschen)
MIN_SICHTBAR = 4                   # so viele Prüfpunkte eines Möbels müssen im Bild liegen (steckt_in_wand)
STECKT_SPEICHER = 200_000          # so viele Antworten von steckt_in_wand merkt sich eine Vermessung (siehe _Speicher)


class _Speicher(dict):
    """Zwischenspeicher einer Vermessung, der beim Kopieren leer anfängt: Eine Kopie wird oft verändert (Raum erweitert,
    andere Tür), und Zehntausende gemerkte Antworten mitzukopieren kostete nur Zeit."""
    stempel: tuple = ()

    def __deepcopy__(self, memo):
        return _Speicher()

    def __copy__(self):
        return _Speicher()
STANDARD_KAMERAHOEHE = 1.4         # Handy auf Brusthöhe
KAMERAHOEHE_PLAUSIBEL = (0.9, 2.0)  # ausserhalb: Warnung im Ergebnis
KAMERAHOEHE_UEBLICH = (1.2, 1.6)    # so hoch hält man das Handy beim Fotografieren (Brust- bis Augenhöhe)

# Bezugsgrössen für den Maßstab (alles Meter). Das Tiefenmodell liegt beim Maßstab oft 20–50 % daneben, vor allem in
# leeren Räumen und bei Weitwinkel-Fotos. Jede Bezugsgröße im Bild gibt eine "Stimme" ab, wie stark der Raum
# gestreckt oder gestaucht werden muss; das gewichtete Mittel (Median) entscheidet. Gewicht ≈ wie verlässlich.
STANDARD_HEIZKOERPER_HOEHE = 0.6    # Kompaktheizkörper: 0,3–0,9 m, meist 0,5–0,6 m
GEWICHT = {"kamera": 1.0, "tuer": 2.0, "heizkoerper": 0.6, "flaeche": 1.0, "tisch": 1.0, "bett": 0.4,
           "decke": 0.8, "kueche": 1.0, "bad": 0.6, "couchtisch": 0.3}
# Oberkante von Möbeln mit genormter Höhe (m). Tische fast immer 72–76 cm, Betten (Matratze oben) 40–60 cm,
# Küchen-Arbeitsplatte 85–92 cm (Herd und Spüle sind darin eingebaut), Waschtisch 80–90 cm, Wannenrand 55–60 cm,
# Couchtisch 40–45 cm. Möbel mit sehr unterschiedlicher Höhe (Kommode, Schrank, Regal, Sofa-Lehne) taugen nicht.
MOEBEL_OBERKANTE = {"schreibtisch": ("Tischhöhe", 0.75, "tisch"), "esstisch": ("Tischhöhe", 0.75, "tisch"),
                    "bett": ("Betthöhe", 0.5, "bett"),
                    "herd": ("Arbeitsplatte", 0.9, "kueche"), "spuele": ("Arbeitsplatte", 0.9, "kueche"),
                    "waschbecken": ("Waschtisch", 0.85, "bad"), "badewanne": ("Wannenrand", 0.57, "bad"),
                    "couchtisch": ("Couchtisch", 0.42, "couchtisch")}
# Tische werden oft verwechselt (E-Piano, Hocker, Kommode als „desk“): als Maßstab erst ab dieser Sicherheit
MOEBEL_STIMME_CONF = {"schreibtisch": 0.5, "esstisch": 0.5, "couchtisch": 0.5}
# Flache Decke: in Wohnungen fast immer 2,4–2,6 m (Altbau bis 3 m – das fängt der Ausreißer-Filter ab).
# Dachschrägen werden erkannt und zählen nicht (die Deckenpunkte bilden dort nur einen schmalen Streifen).
STANDARD_DECKENHOEHE = 2.5
DECKE_MIN_ANTEIL = 0.3              # so viel der oberen Bildpunkte muss auf gleicher Höhe liegen
DECKE_MIN_AUSDEHNUNG = 1.5          # m – flache Decke ist in beide Richtungen breit (Dachschräge: < 1 m quer)
AUSREISSER = 1.4                    # Stimmen, die mehr als 40 % vom Mittel abweichen, zählen nicht
# Größte übliche Grundfläche je Raumtyp (m²). Liegt die Messung deutlich darüber, ist meist der Maßstab falsch.
FLAECHE_UEBLICH_MAX = {"schlafzimmer": 22.0, "gaestezimmer": 18.0, "kinderzimmer": 18.0, "buero": 18.0,
                       "esszimmer": 25.0, "wohnzimmer": 40.0, "studio": 35.0}
# Fenster über dem Heizkörper: Helle Fenster mit Blick nach draußen findet YOLOE oft gar nicht (Altbau-Schlafzimmer:
# "window" < 0.05, Heizkörper 0.97), und das Tiefenmodell sieht sie als flache Wand. Fast jeder Heizkörper steht
# aber unter einem Fenster. Wird im ganzen Foto kein Fenster erkannt, entscheidet die Helligkeit über dem Heizkörper:
# Altbau-Schlafzimmer 84 % heller als die Wand daneben, Dachzimmer (Heizkörper an der Kniestockwand) 8 %.
FENSTER_HELL_ANTEIL = 0.4
FENSTER_ECKE_ANTEIL = 0.2          # so viel eines Fensters muss auf einer zweiten Wand liegen (Erker, Eckfenster)
UNPLAUSIBEL_FLACH = 0.4           # Foto-Möbel, die nicht einmal 40 % ihrer üblichen Höhe erreichen, sind keine
HEIZKOERPER_FREI = 0.3              # m vor dem Heizkörper frei lassen (warme Luft muss in den Raum)


# ====================================================================== Kamera
@dataclass
class Kamera:
    fx: float
    fy: float
    cx: float
    cy: float
    breite: int
    hoehe: int
    bildwinkel_bekannt: bool = False     # aus Kameradaten (EXIF) oder vorgegeben – sonst nur 70°-Annahme
    geschaetzt: Optional[float] = None   # Bildwinkel (Grad, lange Bildseite), den MoGe-2 im Foto gesehen hat
    tiefe_status: str = ""               # welches Tiefenmodell wirklich gelaufen ist (für die Diagnose)


def kamera_aus_foto(pfad: str, fov_grad: Optional[float] = None) -> tuple["Kamera", np.ndarray]:
    """Lädt das Foto (EXIF-Drehung korrigiert) und schätzt die Brennweite in Pixeln.
    Auch iPhone-Fotos (HEIC), wenn `pillow-heif` installiert ist."""
    from PIL import Image, ImageOps
    try:
        from pillow_heif import register_heif_opener
        register_heif_opener()
    except ImportError:
        pass
    img = Image.open(pfad)
    exif = img.getexif()
    f35 = None
    try:
        f35 = exif.get_ifd(0x8769).get(41989) or exif.get(41989)   # FocalLengthIn35mmFilm
    except Exception:
        f35 = exif.get(41989)
    img = ImageOps.exif_transpose(img).convert("RGB")
    W, H = img.size
    # Arbeitsgröße: Die Modelle rechnen ohnehin mit 512–960 Pixeln; ein volles Handyfoto (12 Mio. Pixel) machte nur
    # Masken, Tiefenkarte und die Bildwinkel-Suche fünf- bis zehnmal langsamer (siehe tempo.py)
    from . import tempo
    k = tempo.wert("bild_max") / max(W, H)
    if k < 1:
        img = img.resize((max(1, round(W * k)), max(1, round(H * k))), Image.LANCZOS, reducing_gap=2.0)
        W, H = img.size
    lang = max(W, H)
    if fov_grad is not None:
        f = (lang / 2) / math.tan(math.radians(fov_grad) / 2)
    elif f35:
        f = float(f35) / 36.0 * lang
    else:
        f = (lang / 2) / math.tan(math.radians(70) / 2)    # typische Handy-Hauptkamera
    return Kamera(f, f, W / 2, H / 2, W, H, bildwinkel_bekannt=bool(fov_grad is not None or f35)), np.asarray(img)


def foto_groesse(pfad: str) -> tuple[int, int]:
    """(Breite, Höhe) des Originalfotos, wie es angezeigt wird (EXIF-Drehung beachtet) – ohne es ganz zu laden."""
    from PIL import Image
    with Image.open(pfad) as img:
        W, H = img.size
        try:
            drehung = img.getexif().get(274, 1)
        except Exception:
            drehung = 1
    return (H, W) if drehung in (5, 6, 7, 8) else (W, H)


def foto_zu_arbeitsbild(v: "Vermessung", pfad: str, u: float, w: float) -> tuple[float, float]:
    """Pixel im Originalfoto (Tipp in der App) -> Pixel im verkleinerten Arbeitsbild der Vermessung."""
    kam = getattr(v, "kamera", None)
    if kam is None:
        return u, w
    try:
        lang = max(foto_groesse(pfad))
    except Exception:
        return u, w
    k = max(kam.breite, kam.hoehe) / lang if lang else 1.0
    return u * k, w * k


# ====================================================================== Tiefe
_TIEFENNETZ: dict = {}


def rechengeraet() -> str:
    """GPU nutzen, wo es eine gibt: Apple-Chip (MPS) oder NVIDIA (CUDA) – sonst CPU."""
    import torch
    if torch.cuda.is_available():
        return "cuda"
    if getattr(torch.backends, "mps", None) is not None and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def _tiefennetz(modell: str):
    """Modell nur einmal laden (dauert länger als die Schätzung selbst) und danach im Speicher halten."""
    if modell not in _TIEFENNETZ:
        from transformers import AutoImageProcessor, AutoModelForDepthEstimation
        geraet = rechengeraet()
        net = AutoModelForDepthEstimation.from_pretrained(modell).eval()
        try:
            net = net.to(geraet)
        except Exception:                                # z. B. MPS-Operator fehlt: dann CPU
            geraet, net = "cpu", net.to("cpu")
        _TIEFENNETZ[modell] = (AutoImageProcessor.from_pretrained(modell), net, geraet)
    return _TIEFENNETZ[modell]


# Depth Anything V2 (Metric Indoor) sieht Zimmer zu groß: 30 echte Fotos aus SUN RGB-D gegen den Tiefensensor im Median
# 19 %, 26 gerenderte Zimmer 12 %. Gilt nur für dieses Modell – bei einem anderen neu bestimmen (sunrgbd_pruefen.py).
TIEFE_EICHUNG = 0.88
# Das Modell kennt das Objektiv nicht: Im Weitwinkel (Handy 0,5×) sieht alles klein aus und gilt als weit weg. Dieselben
# 7 gerenderten Zimmer, nur anderes Objektiv: 33 mm ×1,00, 24 mm ×1,32, 18 mm ×1,71, 13 mm ×2,36 zu weit – also 1/Brennweite.
# Die Eichung oben stammt von Fotos mit diesem Verhältnis (Brennweite : kurze Bildseite, Median der SUN-RGB-D-Kameras).
EICHUNG_BRENNWEITE = 1.22
GEEICHT_GEWICHT = 2.0              # Stimme „das geeichte Modell stimmt“ im Maßstab
GEEICHT_GRENZEN = (0.62, 1.3)      # Bezugsgrößen, die weiter abweichen, sind falsch gemessen (Boden nicht zu sehen …)


def objektiv_faktor(kam: Optional["Kamera"]) -> float:
    """Korrektur der KI-Tiefe für das Objektiv. 1.0, wenn der Bildwinkel nur angenommen ist (Foto ohne Kameradaten)."""
    if kam is None or not kam.bildwinkel_bekannt:
        return 1.0
    return float(np.clip(kam.fx / min(kam.breite, kam.hoehe) / EICHUNG_BRENNWEITE, 0.3, 2.0))


MOGE_MODELL = "microsoft/moge-2-vitb-normal"      # Gewichte nur für nicht kommerzielle Nutzung (fremd/moge2/HINWEIS.md)
MOGE_TOKENS = 1800                                # Auflösung: mehr = feiner, aber langsamer (erlaubt 1200–3600)
_MOGE: dict = {}


def tiefenmodell() -> str:
    """„moge2“ oder „da2“ (Depth Anything). Umgebungsvariable FENGSHUI_TIEFE, sonst je nach Tempo (tempo.py)."""
    import os
    from . import tempo
    wunsch = os.environ.get("FENGSHUI_TIEFE", "").strip().lower()
    return wunsch if wunsch in ("moge2", "da2") else tempo.wert("tiefe")


def moge_tiefe(rgb: np.ndarray, fov_x: Optional[float] = None) -> tuple[np.ndarray, float]:
    """(Tiefe in Metern, waagrechter Bildwinkel in Grad) mit MoGe-2. fov_x: bekannter Bildwinkel, sonst geschätzt.
    Keine Eichung nötig: 54 Fotos mit Tiefensensor im Median ×1,00."""
    import torch
    from .fremd.moge2 import MoGeModel
    if "netz" not in _MOGE:
        _MOGE["netz"], _MOGE["geraet"] = MoGeModel.from_pretrained(MOGE_MODELL).eval(), rechengeraet()
    bild = torch.from_numpy(np.array(rgb)).permute(2, 0, 1).float() / 255

    def rechnen(geraet):
        # .to() IM Versuch: fehlt ein Operator oder Speicher auf der Grafikkarte, geht es auf der CPU weiter
        o = _MOGE["netz"].to(geraet).infer(bild.to(geraet), num_tokens=MOGE_TOKENS, fov_x=fov_x, use_fp16=False,
                                           apply_mask=False)
        t, f = o["depth"].float().cpu().numpy(), float(o["intrinsics"][0, 0])
        if not np.isfinite(t).mean() > 0.9 or not f > 0:
            raise RuntimeError("MoGe-2 liefert keine brauchbare Tiefe")
        return t, f
    try:
        t, f = rechnen(_MOGE["geraet"])
    except Exception:
        if _MOGE["geraet"] == "cpu":
            raise
        _MOGE["geraet"] = "cpu"
        t, f = rechnen("cpu")
    t = np.nan_to_num(t, nan=20.0, posinf=20.0, neginf=0.05)
    return np.clip(t, 0.05, 20.0).astype(np.float32), math.degrees(2 * math.atan(0.5 / f))


def schaetze_tiefe(rgb: np.ndarray, modell: Optional[str] = None, kam: Optional["Kamera"] = None) -> np.ndarray:
    """Metrische Tiefe (Meter, Abstand entlang der Blickachse) für jedes Pixel. Ohne `modell`: MoGe-2, wenn eingestellt
    und ladbar (es trägt den geschätzten Bildwinkel in kam.geschaetzt ein), sonst Depth Anything – geeicht mit
    TIEFE_EICHUNG und, wenn die Kamera bekannt ist, mit dem Objektiv."""
    status = "ok: Depth Anything"
    if modell is None and tiefenmodell() == "moge2":
        if "fehler" not in _MOGE:
            try:
                H, W = rgb.shape[:2]
                fest = kam is not None and kam.bildwinkel_bekannt
                t, fov = moge_tiefe(rgb, math.degrees(2 * math.atan(W / 2 / kam.fx)) if fest else None)
                if kam is not None:
                    kam.tiefe_status = "ok: MoGe-2"
                    if not fest:
                        kam.geschaetzt = math.degrees(2 * math.atan(math.tan(math.radians(fov) / 2) * max(W, H) / W))
                return t
            except Exception as fehler:          # kein Internet beim ersten Mal, zu wenig Speicher …
                _MOGE.clear()                    # nicht bei jedem Foto neu versuchen
                _MOGE["fehler"] = f"{fehler.__class__.__name__}: {str(fehler)[:100]}"
                print(f"⚠ MoGe-2 nicht verfügbar ({_MOGE['fehler']}) – nehme Depth Anything.")
        status = f"ok: Depth Anything statt MoGe-2 ({_MOGE['fehler']})"
    modell = modell or TIEFENMODELL
    if kam is not None:
        kam.tiefe_status = status
    import torch
    from PIL import Image

    proc, net, geraet = _tiefennetz(modell)
    try:
        with torch.no_grad():
            tiefe = net(**proc(images=Image.fromarray(rgb), return_tensors="pt").to(geraet)).predicted_depth.float().cpu()
    except Exception:
        if geraet == "cpu":
            raise
        net = net.to("cpu")
        _TIEFENNETZ[modell] = (proc, net, "cpu")
        with torch.no_grad():
            tiefe = net(**proc(images=Image.fromarray(rgb), return_tensors="pt")).predicted_depth.float().cpu()
    tiefe = torch.nn.functional.interpolate(tiefe.unsqueeze(1), size=rgb.shape[:2], mode="bicubic",
                                            align_corners=False)[0, 0]
    return tiefe.clamp(min=0.05).numpy().astype(np.float32) * (
        TIEFE_EICHUNG * objektiv_faktor(kam) if modell == TIEFENMODELL else 1.0)


# ====================================================================== Masken
MASKE_RAND = 0.0         # Anteil der Bildbreite – so viel Rand um Möbel zählt nicht als Boden/Wand (0 = aus;
                         # die Masken aus foto._lauf sind schon großzügig genug)
MASKE_MIN_TEIL = 0.15   # Teile einer Maske kleiner als 15 % des größten Teils fallen weg
FENSTER_UEBER_HEIZKOERPER = 0.9   # m Brüstung, wenn ein Heizkörper darunter hängt
TIEFEN_LUECKE = 0.35    # m – so ein Sprung in der Tiefe trennt Möbel und Hintergrund


KOMMODE_HOEHE = (0.5, 1.1)   # m – so hoch gemessen ist ein „Schrank“ in Wahrheit eine Kommode
HINTER_GLAS = 0.12       # m – so weit hinter der Fensterwand liegen fast alle Punkte. Möbel VOR dem Fenster: immer < 0,05;
                         # Pflanzen auf der Fensterbank bis 0,08; Holzkiste auf dem Balkon: 0,15 (36 Fotos + 99 SUN-Zimmer)
GLAS_ANTEIL = 0.6        # Anteil der Box, der auf Fenster oder Glastür liegt


def glasanteil(box, erkennungen: list, form: tuple) -> float:
    """Anteil der Box (Pixel), der auf einem Fenster oder einer Glastür liegt."""
    import cv2
    x0, y0, x1, y1 = (int(max(a, 0)) for a in box)
    x1, y1 = min(x1, form[1]), min(y1, form[0])
    if x1 <= x0 or y1 <= y0:
        return 0.0
    m = np.zeros((y1 - y0, x1 - x0), np.uint8)
    for e in erkennungen:
        if e.typ not in ("fenster", "balkontuer"):
            continue
        polys = e.polys or ([e.poly] if e.poly else [])
        a, b, c, d = e.box
        for p in polys or [[(a, b), (c, b), (c, d), (a, d)]]:
            cv2.fillPoly(m, [np.array(p, np.float32).round().astype(np.int32)], 1, offset=(-x0, -y0))
    return float(m.mean())


def hinter_glas(pts: np.ndarray, raum: Raum, gesehen, anteil) -> bool:
    """Durch die Scheibe sieht die App Möbel auf dem Balkon. Sie liegen ganz hinter einer SICHTBAREN Wand (über eine nur
    geschätzte Wand darf ein Möbel hinausragen: Dort ist der Raum größer). `anteil`: Funktion, nur bei Bedarf gerechnet."""
    aus = {"links": -pts[:, 0], "rechts": pts[:, 0] - raum.breite, "unten": -pts[:, 1], "oben": pts[:, 1] - raum.tiefe}
    if not any(np.percentile(aus[w], 10) > HINTER_GLAS for w in gesehen if w in aus):
        return False
    return anteil() >= GLAS_ANTEIL


def _tiefen_cluster(z: np.ndarray, luecke: float = TIEFEN_LUECKE) -> np.ndarray:
    """Maske für die Punkte, die mit dem Median ohne Tiefensprung > `luecke` zusammenhängen."""
    if len(z) < 3:
        return np.ones(len(z), bool)
    ordnung = np.argsort(z)
    zs = z[ordnung]
    spruenge = np.nonzero(np.diff(zs) > luecke)[0]
    mitte = len(zs) // 2
    lo = spruenge[spruenge < mitte]
    hi = spruenge[spruenge >= mitte]
    a = (lo[-1] + 1) if len(lo) else 0
    b = (hi[0] + 1) if len(hi) else len(zs)
    ok = np.zeros(len(z), bool)
    ok[ordnung[a:b]] = True
    return ok


def maske_aus_erkennung(e: Erkennung, W: int, H: int) -> np.ndarray:
    from PIL import Image, ImageDraw
    m = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(m)
    teile = [t for t in (getattr(e, "polys", ()) or ()) if len(t) >= 3]
    if len(teile) > 1:
        # kleine abgesprengte Teile weglassen: meist ein Stück vom Nachbarmöbel, das das Modell dazugenommen hat
        # (Kinderzimmer: ein Stück Schreibtisch hing am Bett und machte es 1 m breiter)
        import cv2
        fl = [abs(cv2.contourArea(np.array(t, np.float32))) for t in teile]
        teile = [t for t, f in zip(teile, fl) if f >= MASKE_MIN_TEIL * max(fl)]
    if teile:
        for t in teile:
            d.polygon([tuple(p) for p in t], fill=1)
    elif e.poly and len(e.poly) >= 3:
        d.polygon([tuple(p) for p in e.poly], fill=1)
    else:   # nur Box: innere 60 % nehmen, damit weniger Hintergrund drin ist
        x1, y1, x2, y2 = e.box
        dx, dy = (x2 - x1) * 0.2, (y2 - y1) * 0.2
        d.rectangle((x1 + dx, y1 + dy, x2 - dx, y2 - dy), fill=1)
    return np.asarray(m, dtype=bool)


def _ist_rund(maske: np.ndarray) -> bool:
    """Grobe Formprüfung: Umriss mit vielen Ecken und ohne lange gerade Kanten -> rund/oval."""
    try:
        import cv2
    except ImportError:
        return False
    k, _ = cv2.findContours(maske.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not k:
        return False
    c = max(k, key=cv2.contourArea)
    umfang = cv2.arcLength(c, True)
    if umfang < 40:
        return False
    ecken = len(cv2.approxPolyDP(c, 0.02 * umfang, True))
    flaeche = cv2.contourArea(c)
    kreis = 4 * np.pi * flaeche / (umfang ** 2)     # 1 = Kreis, Quadrat ≈ 0.785
    return ecken >= 9 or kreis > 0.8


def _am_bildrand(maske: np.ndarray, rand: int = 3, anteil: float = 0.02) -> bool:
    """Berührt die Maske den linken, rechten oder unteren Bildrand deutlich?"""
    H, W = maske.shape
    hoehe_px = max(1, int(maske.any(1).sum()))
    breite_px = max(1, int(maske.any(0).sum()))
    links = maske[:, :rand].any(1).sum() / hoehe_px
    rechts = maske[:, -rand:].any(1).sum() / hoehe_px
    unten = maske[-rand:, :].any(0).sum() / breite_px
    return max(links, rechts, unten) > anteil * 10


def _doppelte_entfernen(erk: list[Erkennung], masken: list[np.ndarray], schwelle: float = 0.6):
    """Ein Objekt wird oft mehrfach erkannt (z. B. Bett als 'bed' UND 'sofa').
    Überdeckt eine Bodenmöbel-Maske eine andere zu >60 %, bleibt nur die sicherere."""
    flaeche = [max(1, int(m.sum())) for m in masken]
    reihenfolge = sorted(range(len(erk)), key=lambda i: -erk[i].conf)
    behalten: list[int] = []
    for i in reihenfolge:
        if erk[i].typ in BODENMOEBEL:
            doppelt = False
            for j in behalten:
                if erk[j].typ not in BODENMOEBEL:
                    continue
                ueber = int((masken[i] & masken[j]).sum())
                if ueber / min(flaeche[i], flaeche[j]) > schwelle:
                    doppelt = True
                    erk[i].verworfen = f"doppelt: dieselbe Stelle wie „{erk[j].typ}“ ({erk[j].conf:.0%})"
                    break
            if doppelt:
                continue
        behalten.append(i)
    behalten.sort()
    return [erk[i] for i in behalten], [masken[i] for i in behalten]


EINMAL_AM_PLATZ = ("bett", "sofa", "schrank", "kommode", "regal", "schreibtisch", "esstisch", "klavier")
GLEICHER_PLATZ = 0.4               # Anteil der kleineren Grundfläche, den zwei gleiche Möbel höchstens teilen können
BOX_IN_BOX = 0.6                   # so viel der kleineren Box liegt dabei auch im Bild in der größeren
EIN_STUECK = 1.1                   # beide zusammen höchstens so groß wie das kleinste übliche Möbel dieser Art (+10 % Messfehler)


def doppelt_gemessen(erkennungen: list, masken: list, punkte) -> list[tuple[int, int, str]]:
    """Paare (bleibt, gehört dazu, Grund): zwei Erkennungen derselben Art, die nur EIN Möbel sein können.

    Im Bild überlappen sich die Masken nicht immer (Bettrahmen und Matratze, Sitz und Lehne eines Sofas) – entscheidend ist der
    Platz im Raum. Zwei Möbel sind ausgeschlossen, wenn
      - beide auf demselben Stück Boden stehen und eins im Bild im anderen liegt, oder
      - sie sich im Bild berühren und beide zusammen nicht größer sind als das kleinste übliche Möbel dieser Art.
    Zwei echte Betten nebeneinander haben je ihren eigenen Boden und sind zusammen größer als eins: Sie bleiben zwei."""
    paare, vergeben = [], set()
    rang = sorted((i for i, e in enumerate(erkennungen) if e.typ in EINMAL_AM_PLATZ), key=lambda i: -erkennungen[i].conf)
    for n, i in enumerate(rang):
        for j in rang[n + 1:]:
            a, b = erkennungen[i], erkennungen[j]
            if i in vergeben or j in vergeben or a.typ != b.typ or punkte(i) is None or punkte(j) is None:
                continue
            (la, ha), (lb, hb) = (np.percentile(punkte(k)[0], [3, 97], axis=0) for k in (i, j))
            gemeinsam = float(np.prod(np.clip(np.minimum(ha, hb) - np.maximum(la, lb), 0.0, None)))
            kleiner = max(min(float(np.prod(ha - la)), float(np.prod(hb - lb))), 1e-3)
            box = max(0, min(a.box[2], b.box[2]) - max(a.box[0], b.box[0])) * max(0, min(a.box[3], b.box[3]) - max(a.box[1], b.box[1]))
            box_klein = max(1, min((k.box[2] - k.box[0]) * (k.box[3] - k.box[1]) for k in (a, b)))
            if gemeinsam / kleiner >= GLEICHER_PLATZ and box / box_klein >= BOX_IN_BOX:
                paare.append((i, j, "steht am selben Platz"))
                vergeben.add(j)
                continue
            m = masse(a.typ)
            kurz, lang = sorted((np.maximum(ha, hb) - np.minimum(la, lb)).tolist())
            if m is not None and box > 0 and lang <= EIN_STUECK * max(m.breite.klein, m.tiefe.klein) and \
                    kurz <= EIN_STUECK * min(m.breite.klein, m.tiefe.klein):
                paare.append((i, j, "für zwei ist dort kein Platz"))
                vergeben.add(j)
    return paare


# ====================================================================== Geometrie
def rueckprojektion(tiefe: np.ndarray, kam: Kamera, schritt: int = 4):
    H, W = tiefe.shape
    v, u = np.mgrid[0:H:schritt, 0:W:schritt]
    z = tiefe[v, u]
    x = (u - kam.cx) * z / kam.fx
    y = (v - kam.cy) * z / kam.fy
    return np.stack([x, y, z], -1).reshape(-1, 3), v.reshape(-1), u.reshape(-1)


def tiefen_kante(tiefe: np.ndarray, vv: np.ndarray, uu: np.ndarray, schritt: int,
                 schwelle: float = KANTE_RELATIV) -> np.ndarray:
    """True für Stichproben-Pixel an einer Tiefenkante (Nachbar 1–2 Raster weiter mehr als `schwelle`
    relativ näher oder weiter weg)."""
    H, W = tiefe.shape
    z = tiefe[vv, uu]
    kante = np.zeros(len(vv), bool)
    for dv, du in ((0, 1), (1, 0), (0, -1), (-1, 0)):
        for k in (1, 2):
            a = np.clip(vv + dv * k * schritt, 0, H - 1)
            b = np.clip(uu + du * k * schritt, 0, W - 1)
            kante |= np.abs(tiefe[a, b] - z) > schwelle * k * z
    return kante


def boden_ransac(punkte: np.ndarray, iterationen: int = 400, toleranz: float = 0.04,
                 max_neigung_grad: float = 40, rng=None):
    """Größte fast-waagerechte Ebene. Rückgabe (n, d) mit n·X + d = Höhe über Boden (n zeigt nach oben)."""
    rng = rng or np.random.default_rng(0)
    oben = np.array([0.0, -1.0, 0.0])      # Kamera-y zeigt nach unten
    cos_max = math.cos(math.radians(max_neigung_grad))
    best, best_n, best_d = 0, None, None
    N = len(punkte)
    if N < 50:
        raise ValueError("Zu wenig Bodenpunkte – ist der Boden im Bild?")
    for _ in range(iterationen):
        a, b, c = punkte[rng.choice(N, 3, replace=False)]
        n = np.cross(b - a, c - a)
        norm = np.linalg.norm(n)
        if norm < 1e-9:
            continue
        n /= norm
        if n @ oben < 0:
            n = -n
        if n @ oben < cos_max:
            continue
        d = -n @ a
        inl = np.abs(punkte @ n + d) < toleranz
        k = int(inl.sum())
        if k > best:
            best, best_n, best_d = k, n, d
    if best_n is None:
        raise ValueError("Kein Boden gefunden – Handy gerader halten und mehr Boden ins Bild nehmen.")
    # Feinanpassung mit allen Inliern (Ebene durch SVD)
    inl = punkte[np.abs(punkte @ best_n + best_d) < toleranz]
    mitte = inl.mean(0)
    _, _, vt = np.linalg.svd(inl - mitte, full_matrices=False)
    n = vt[2]
    if n @ oben < 0:
        n = -n
    d = -n @ mitte
    if d < 0:       # Kamera muss über dem Boden sein
        n, d = -n, -d
    return n, float(d)


def bodenachsen(n: np.ndarray):
    """Zwei Achsen in der Bodenebene: e1 ≈ Kamera-rechts, e2 ≈ Kamera-vorwärts."""
    x = np.array([1.0, 0, 0])
    e1 = x - (x @ n) * n
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(n, e1)
    if e2 @ np.array([0, 0, 1.0]) < 0:
        e2 = -e2
    return e1, e2


def _konzentration(xy: np.ndarray, winkel: float, bin_m: float = 0.05) -> float:
    c, s = math.cos(winkel), math.sin(winkel)
    r = xy @ np.array([[c, -s], [s, c]])
    score = 0.0
    for k in range(2):
        h, _ = np.histogram(r[:, k], bins=np.arange(r[:, k].min() - bin_m, r[:, k].max() + 2 * bin_m, bin_m))
        score += float((h.astype(float) ** 2).sum())
    return score


def wandausrichtung(xy: np.ndarray) -> float:
    """Drehwinkel (rad), bei dem die Wandpunkte am stärksten auf Linien liegen."""
    if len(xy) > 6000:
        xy = xy[np.random.default_rng(1).choice(len(xy), 6000, replace=False)]
    grob = max(range(0, 90, 2), key=lambda g: _konzentration(xy, math.radians(g)))
    fein = max(np.arange(grob - 2, grob + 2.01, 0.25), key=lambda g: _konzentration(xy, math.radians(g)))
    return math.radians(fein)


def wandlinien(werte: np.ndarray, bin_m: float = 0.05, min_anteil: float = 0.04) -> list[float]:
    """Positionen deutlicher Häufungen (= Wände) entlang einer Achse."""
    if len(werte) < 20:
        return []
    bins = np.arange(werte.min() - bin_m, werte.max() + 2 * bin_m, bin_m)
    h, kanten = np.histogram(werte, bins=bins)
    hs = np.convolve(h, [1, 2, 1], mode="same") / 4
    schwelle = max(min_anteil * len(werte), 15)
    peaks = []
    for i in range(1, len(hs) - 1):
        if hs[i] >= schwelle and hs[i] >= hs[i - 1] and hs[i] >= hs[i + 1]:
            sel = (werte >= kanten[max(0, i - 1)]) & (werte < kanten[min(len(kanten) - 1, i + 2)])
            peaks.append(float(np.median(werte[sel])))
    return peaks


# ====================================================================== Ergebnis
@dataclass
class Vermessung:
    layout: Layout                       # Raum + Möbel an ihren JETZIGEN Positionen
    kamera_pos: tuple[float, float]      # Standort der Kamera im Grundriss
    kamera_blick: tuple[float, float]
    kamerahoehe: float
    gesehene_waende: list[str]
    geschaetzte_waende: list[str]
    skalierung: float                    # Korrekturfaktor aus Türhöhe (1.0 = keiner)
    hinweise: list[str] = field(default_factory=list)
    wandpunkte: Optional[np.ndarray] = None    # für die Kontrollgrafik (Raumkoordinaten)
    bodenpunkte: Optional[np.ndarray] = None
    # für die Rückprojektion ins Foto (fengshui/foto_korrektur.py)
    kamera: Optional[Kamera] = None
    geometrie: Optional[dict] = None           # n, d, e1, e2, rot, links, unten
    erkennungen: list = field(default_factory=list)
    masken: list = field(default_factory=list)
    quelle: dict = field(default_factory=dict) # Möbelname -> Index in erkennungen/masken
    tiefe: Optional[np.ndarray] = None
    hindernispunkte: Optional[np.ndarray] = None  # Wandpunkte ohne Tiefenkanten (für hindernis_raster)
    heizkoerper: list = field(default_factory=list)  # Rechtecke (x1, y1, x2, y2) inkl. Freiraum davor
    stimmen: list = field(default_factory=list)      # Maßstab-Stimmen: (Quelle, Faktor, Gewicht)
    heizkoerper_info: list = field(default_factory=list)  # (Wand, von, bis, Oberkante, Bild-Box) je Heizkörper
    wandfuss: Optional[np.ndarray] = None       # Wandfuß-Punkte aus der Boden/Wand-Kante (raumform.py)
    raum_zweifel: Optional[object] = None       # raumgroesse.RaumZweifel: gemessener Raum zu klein für seine Möbel
    protokoll: Optional[object] = None          # diagnose.Protokoll: was aus jeder Erkennung wurde

    def sichtbar(self, rechteck: tuple[float, float, float, float], zelle: float = 0.1) -> float:
        """Anteil (0..1) einer Grundfläche, den das Foto tatsächlich gezeigt hat.
        Bereiche hinter der Kamera sind unbekannt – dort könnten Möbel oder Türen sein."""
        if getattr(self, "_sicht", None) is None:
            raum = self.layout.raum
            nx, ny = int(np.ceil(raum.breite / zelle)) + 1, int(np.ceil(raum.tiefe / zelle)) + 1
            g = np.zeros((nx, ny), bool)
            pts = self.bodenpunkte if self.bodenpunkte is not None else np.zeros((0, 2))
            ix = np.clip((pts[:, 0] / zelle).astype(int), 0, nx - 1)
            iy = np.clip((pts[:, 1] / zelle).astype(int), 0, ny - 1)
            g[ix, iy] = True
            for m in self.layout.moebel:                 # Flächen unter erkannten Möbeln sind auch "gesehen"
                if m.ist_wandobjekt or m.ist_deckenobjekt:
                    continue
                x1, y1, x2, y2 = m.rechteck
                g[max(0, int(x1 / zelle)):int(x2 / zelle) + 1, max(0, int(y1 / zelle)):int(y2 / zelle) + 1] = True
            try:                                        # kleine Lücken schließen (Wandfuß, Schatten)
                import cv2
                g = cv2.dilate(g.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
            except ImportError:
                pass
            self._sicht, self._zelle = g, zelle
        g, z = self._sicht, self._zelle
        x1, y1, x2, y2 = rechteck
        a = g[max(0, int(x1 / z)):max(int(x1 / z) + 1, int(np.ceil(x2 / z))),
              max(0, int(y1 / z)):max(int(y1 / z) + 1, int(np.ceil(y2 / z)))]
        return float(a.mean()) if a.size else 0.0

    def verdeckt_anteil(self, rechteck: tuple[float, float, float, float], zelle: float = 0.1) -> tuple[float, int]:
        """Wie viel vom BODEN in diesem Rechteck ist im Foto verdeckt (von etwas Näherem, z. B. dem Möbel davor)?
        Rückgabe (Anteil verdeckt, Anzahl Bodenpunkte im Bild). Perspektive statt Tiefe: Der Bodenpunkt wird ins
        Foto projiziert; zeigt das Foto dort etwas deutlich Näheres, ist der Boden dahinter nicht zu sehen."""
        if self.tiefe is None or self.kamera is None or self.geometrie is None:
            return 0.0, 0
        x1, y1, x2, y2 = rechteck
        xs = np.arange(x1 + zelle / 2, x2, zelle) if x2 - x1 > zelle else np.array([(x1 + x2) / 2])
        ys = np.arange(y1 + zelle / 2, y2, zelle) if y2 - y1 > zelle else np.array([(y1 + y2) / 2])
        X, Y = np.meshgrid(xs, ys, indexing="ij")
        g = self.geometrie
        r = np.stack([X.ravel() + g["links"], Y.ravel() + g["unten"]], -1) @ np.linalg.inv(g["rot"])
        P = r[:, :1] * g["e1"] + r[:, 1:] * g["e2"] + (0.02 - g["d"]) * g["n"]
        z = P[:, 2]
        k = self.kamera
        H, W = self.tiefe.shape
        vorn = z > 0.05
        u = np.where(vorn, k.fx * P[:, 0] / np.maximum(z, 1e-3) + k.cx, -1)
        v = np.where(vorn, k.fy * P[:, 1] / np.maximum(z, 1e-3) + k.cy, -1)
        im_bild = vorn & (u >= 0) & (u < W) & (v >= 0) & (v < H)
        n = int(im_bild.sum())
        if n == 0:
            return 0.0, 0
        foto_z = self.tiefe[v[im_bild].astype(int), u[im_bild].astype(int)]
        zz = z[im_bild]
        verdeckt = foto_z < zz - np.maximum(0.15, 0.06 * zz)
        return float(verdeckt.mean()), n

    def steckt_in_wand(self, rechteck: tuple[float, float, float, float], hoehe: float = 1.0,
                       toleranz: float = 0.3, hoehen: Optional[tuple[float, float]] = None) -> float:
        """Anteil (0..1) eines Möbels, der laut Foto IN einer Wand / einem Türrahmen stecken würde.

        Menschenverstand aus dem Foto: Wo das Foto an einer Stelle etwas Festes zeigt (Wand, Pfosten, Rahmen),
        das näher an der Kamera ist als das Möbel, steht das Möbel dahinter – also außerhalb des Raums oder
        mitten in der Wand. Die Raumvermessung ist ein Rechteck und kennt Nischen, Pfosten und Vorsprünge nicht;
        diese Prüfung fängt das ab. Teile außerhalb des Bildes oder hinter der Kamera zählen nicht.

        Die Antworten werden gemerkt: Beim Einrichten prüft jede Bewertung alle Möbel, auch die unbewegten – dieselben
        Plätze also tausendfach (vorher ~40 % der Rechenzeit). Gleiche Eingabe, gleiche Antwort, bitgenau; ändern sich
        Geometrie, Tiefenbild oder Kamera, gilt der Speicher nicht mehr."""
        if self.tiefe is None or self.kamera is None or self.geometrie is None:
            return 0.0
        g = self.geometrie
        k = self.kamera
        stempel = (id(g), g["links"], g["unten"], id(g["rot"]), id(self.tiefe), id(k), k.fx, k.fy, k.cx, k.cy)
        speicher = self.__dict__.get("_steckt")
        if speicher is None or speicher.stempel != stempel:
            speicher = _Speicher()
            speicher.stempel = stempel
            speicher.objekte = (g, g["rot"], self.tiefe, self.kamera)     # hält sie fest: ids bleiben eindeutig
            self._steckt = speicher
        schluessel = (tuple(rechteck), hoehe, toleranz, tuple(hoehen) if hoehen else None)
        wert = speicher.get(schluessel)
        if wert is None:
            if len(speicher) >= STECKT_SPEICHER:
                speicher.clear()
            wert = speicher[schluessel] = self._steckt_rechnen(rechteck, hoehe, toleranz, hoehen)
        return wert

    def _steckt_rechnen(self, rechteck: tuple[float, float, float, float], hoehe: float, toleranz: float,
                        hoehen: Optional[tuple[float, float]]) -> float:
        x1, y1, x2, y2 = rechteck
        xs = np.linspace(x1 + 0.05, x2 - 0.05, 5) if x2 - x1 > 0.1 else np.array([(x1 + x2) / 2])
        ys = np.linspace(y1 + 0.05, y2 - 0.05, 5) if y2 - y1 > 0.1 else np.array([(y1 + y2) / 2])
        hs = np.array(hoehen if hoehen else [0.3, max(0.35, min(hoehe, 1.8) - 0.1)])   # hoehen: z. B. Wandbild
        X, Y, Hh = np.meshgrid(xs, ys, hs, indexing="ij")
        g = self.geometrie
        r = np.stack([X.ravel() + g["links"], Y.ravel() + g["unten"]], -1) @ np.linalg.inv(g["rot"])
        P = (r[:, :1] * g["e1"] + r[:, 1:] * g["e2"] + (Hh.ravel()[:, None] - g["d"]) * g["n"])
        z = P[:, 2]
        k = self.kamera
        H, W = self.tiefe.shape
        vorn = z > 0.05
        u = np.where(vorn, k.fx * P[:, 0] / np.maximum(z, 1e-3) + k.cx, -1)
        v = np.where(vorn, k.fy * P[:, 1] / np.maximum(z, 1e-3) + k.cy, -1)
        im_bild = vorn & (u >= 0) & (u < W) & (v >= 0) & (v < H)
        if im_bild.sum() < MIN_SICHTBAR:
            return 0.0                       # (fast) nicht im Bild: das Foto sagt dazu nichts
        foto_z = self.tiefe[v[im_bild].astype(int), u[im_bild].astype(int)]
        dahinter = foto_z < z[im_bild] - toleranz
        # Anteil der SICHTBAREN Punkte: Ein Schrank, der nur mit einer Kante ins Bild ragt und genau dort hinter
        # einer Wand steckt, steckt in Wirklichkeit in der Wand.
        return float(dahinter.sum()) / float(im_bild.sum())

    def hindernis_raster(self, zelle: float = 0.1) -> np.ndarray:
        """Feste Hindernisse IM Raum, die das Foto zeigt, die aber keine erkannten Möbel sind: Pfosten,
        Wandvorsprünge, Kamin, eingebaute Schränke, Heizkörper … Die Vermessung macht aus dem Zimmer ein Rechteck;
        Wandpunkte (0,4–2 m hoch), die deutlich INNERHALB dieses Rechtecks liegen, gehören zu solchen Hindernissen.
        Rückgabe: Raster [x, y] mit True = belegt (Zelle `zelle` m)."""
        if getattr(self, "_hindernis", None) is not None and self._hindernis[0] == zelle:
            return self._hindernis[1]
        raum = self.layout.raum
        nx, ny = int(np.ceil(raum.breite / zelle)), int(np.ceil(raum.tiefe / zelle))
        g = np.zeros((nx, ny), bool)
        pts = getattr(self, "hindernispunkte", None)
        if pts is None:
            pts = np.zeros((0, 2))
        if len(pts):
            innen = ((pts[:, 0] > HINDERNIS_WANDABSTAND) & (pts[:, 0] < raum.breite - HINDERNIS_WANDABSTAND) &
                     (pts[:, 1] > HINDERNIS_WANDABSTAND) & (pts[:, 1] < raum.tiefe - HINDERNIS_WANDABSTAND))
            p = pts[innen]
            ix = np.clip((p[:, 0] / zelle).astype(int), 0, nx - 1)
            iy = np.clip((p[:, 1] / zelle).astype(int), 0, ny - 1)
            zaehler = np.zeros((nx, ny), int)
            np.add.at(zaehler, (ix, iy), 1)
            g = zaehler >= HINDERNIS_MIN_PUNKTE
            for m in self.layout.moebel:                # vorhandene (erkannte) Möbel sind keine Hindernisse
                x1, y1, x2, y2 = m.rechteck
                g[max(0, int(x1 / zelle) - 1):int(x2 / zelle) + 2, max(0, int(y1 / zelle) - 1):int(y2 / zelle) + 2] = False
            if g.any():                                  # Rand von 10 cm: die Kante ist unscharf gemessen
                try:
                    import cv2
                    g = cv2.dilate(g.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
                except ImportError:
                    pass
        if getattr(raum, "umriss", None):                # Nische, Vorsprung, schräge Ecke: gehört nicht zum Raum
            from .raumform import ausserhalb_raster
            g |= ausserhalb_raster(raum, nx, ny, zelle)
        for x1, y1, x2, y2 in getattr(self, "heizkoerper", []) or []:   # Heizkörper + Freiraum davor
            g[max(0, int(x1 / zelle)):max(int(x1 / zelle) + 1, int(np.ceil(x2 / zelle))),
              max(0, int(y1 / zelle)):max(int(y1 / zelle) + 1, int(np.ceil(y2 / zelle)))] = True
        self._hindernis = (zelle, g)
        return g

    def hindernis_anteil(self, rechteck: tuple[float, float, float, float], zelle: float = 0.1) -> float:
        """Anteil (0..1) einer Grundfläche, der auf einem festen Hindernis aus dem Foto liegt."""
        g = self.hindernis_raster(zelle)
        if not g.any():
            return 0.0
        x1, y1, x2, y2 = rechteck
        a = g[max(0, int(x1 / zelle)):max(int(x1 / zelle) + 1, int(np.ceil(x2 / zelle))),
              max(0, int(y1 / zelle)):max(int(y1 / zelle) + 1, int(np.ceil(y2 / zelle)))]
        return float(a.mean()) if a.size else 0.0

    def blockiert(self, rechteck: tuple[float, float, float, float], hoehe: float = 1.0,
                  hoehen: Optional[tuple[float, float]] = None) -> float:
        """Darf hier ein Möbel hin? 0 = frei, 1 = steht ganz in einem Hindernis oder hinter einer Wand.
        Kombiniert beide Foto-Prüfungen – gilt für jedes Foto, nicht nur für ein bestimmtes Zimmer."""
        w = self.steckt_in_wand(rechteck, hoehe, hoehen=hoehen)
        if hoehen:                                       # Wandbild: Bodenhindernisse sind egal
            return w
        return max(w, self.hindernis_anteil(rechteck))

    def unsichtbar_strafe(self, lay: Layout, gewicht: float = 40.0) -> float:
        """Kosten für Möbel, die in einen nicht gesehenen Bereich gestellt würden."""
        k = 0.0
        alt = {m.name: m for m in self.layout.moebel}
        for m in lay.moebel:
            if m.ist_wandobjekt or m.ist_deckenobjekt:
                continue
            a = alt.get(m.name)
            if a is not None and abs(a.x - m.x) < 0.05 and abs(a.y - m.y) < 0.05:
                continue                                 # nicht bewegt
            k += gewicht * max(0.0, 0.8 - self.sichtbar(m.rechteck))
        return k

    def raum_zu_kamera(self, x: float, y: float, h: float = 0.0) -> np.ndarray:
        """Punkt im Grundriss (x, y) in Höhe h -> 3D-Kamerakoordinaten."""
        g = self.geometrie
        r = np.array([x + g["links"], y + g["unten"]])
        a, b = r @ np.linalg.inv(g["rot"])      # = Transponierte, solange nicht gestreckt wurde
        return a * g["e1"] + b * g["e2"] + (h - g["d"]) * g["n"]

    def raum_zu_pixel(self, x: float, y: float, h: float = 0.0) -> tuple[float, float, float]:
        X = self.raum_zu_kamera(x, y, h)
        k = self.kamera
        z = float(X[2])
        if z <= 1e-3:
            return float("nan"), float("nan"), z
        return float(k.fx * X[0] / z + k.cx), float(k.fy * X[1] / z + k.cy), z

    def fuer_optimierer(self) -> Layout:
        """Gleiche Möbel, aber Nachttische/Couchtisch hängen am Hauptmöbel (für optimiere())."""
        lay = self.layout.kopie()
        moebel_verknuepfen(lay)
        for m in lay.moebel:
            if m.ist_deckenobjekt:           # hängt am Stromanschluss in der Decke – die Möbel weichen, nicht die Lampe
                m.fest = True
        return lay


NAH_AM_BETT = 0.6        # m – so nah muss ein Nachttisch am Bett stehen, um dazuzugehören
NAH_AM_SOFA = 1.2        # m – so nah muss ein Couchtisch am Sofa stehen
LEUCHTE_STEHT_AUF = ("nachttisch", "schreibtisch", "beistelltisch", "kommode", "sideboard", "konsole")
NAH_AN_ABLAGE = 0.15     # m – so nah muss eine Tischleuchte an der Ablage sein, um darauf zu stehen


def _seite_von(kind: Moebel, eltern: Moebel) -> str:
    """Steht `kind` links oder rechts vom Elternmöbel (aus Sicht der Person darauf)?"""
    fx, fy = eltern.vorne
    rx, ry = fy, -fx
    return "rechts" if (kind.x - eltern.x) * rx + (kind.y - eltern.y) * ry >= 0 else "links"


def moebel_verknuepfen(lay: Layout) -> None:
    """Nachttische ans Bett, Couchtisch ans Sofa, Stühle an den Esstisch hängen – aber nur, wenn sie wirklich
    daneben stehen. Sonst würde der Optimierer sie beim ersten Schritt quer durch den Raum „mitwandern“ lassen
    (z. B. einen als Couchtisch erkannten Beistelltisch neben dem Bett vor das Sofa – oder aufs Bett).
    Ein „Couchtisch“, der direkt am Bett und nicht VOR dem Sofa steht, ist in Wahrheit ein Nachttisch."""
    from .geometrie import abstand_rechtecke

    betten = [m for m in lay.moebel if m.typ == "bett"]
    sofas = [m for m in lay.moebel if m.typ == "sofa"]
    tische = [m for m in lay.moebel if m.typ == "esstisch"]

    def naechstes(m, liste):
        if not liste:
            return None, float("inf")
        p = min(liste, key=lambda o: abstand_rechtecke(o.rechteck, m.rechteck))
        return p, abstand_rechtecke(p.rechteck, m.rechteck)

    def vor_dem_sofa(tisch, sofa) -> bool:
        """Liegt der Tisch im Bereich vor der Sitzfläche (höchstens 50° neben der Blickrichtung)?"""
        dx, dy = tisch.x - sofa.x, tisch.y - sofa.y
        d = math.hypot(dx, dy)
        if d < 1e-6:
            return True
        fx, fy = sofa.vorne
        return (dx * fx + dy * fy) / d >= math.cos(math.radians(50))

    for m in lay.moebel:
        if m.typ == "couchtisch":
            sofa, d_sofa = naechstes(m, sofas)
            bett, d_bett = naechstes(m, betten)
            if sofa is not None and d_sofa <= NAH_AM_SOFA and vor_dem_sofa(m, sofa) and (
                    d_sofa <= d_bett or d_bett > NAH_AM_BETT):
                m.gehoert_zu, m.seite, m.abstand = sofa.name, "vorne", 0.45
            elif bett is not None and d_bett <= NAH_AM_BETT:
                m.typ = "nachttisch"            # Beistelltisch am Bett – Name bleibt (für die Foto-Masken)
        if m.typ == "nachttisch":
            bett, d_bett = naechstes(m, betten)
            if bett is not None and d_bett <= NAH_AM_BETT:
                seite = _seite_von(m, bett)
                # je Bettseite einer – ein zweiter auf derselben Seite bleibt ein eigenes Möbel (sonst ständen beide ineinander)
                if not any(k.gehoert_zu == bett.name and k.seite == seite for k in lay.moebel if k is not m):
                    m.gehoert_zu, m.seite = bett.name, seite
        if m.typ == "stuhl" and tische:
            m.gehoert_zu = min(tische, key=lambda t: (t.x - m.x) ** 2 + (t.y - m.y) ** 2).name
        if m.typ == "tischleuchte" and not m.gehoert_zu:      # zieht mit ihrem Tisch um, statt in der Luft zu bleiben
            ablage, d = naechstes(m, [o for o in lay.moebel if o.typ in LEUCHTE_STEHT_AUF])
            if ablage is not None and d <= NAH_AN_ABLAGE:
                m.gehoert_zu, m.seite = ablage.name, "auf_rand" if ablage.typ == "schreibtisch" else "auf"


def _median(st: list) -> float:
    st = sorted(st)
    halb, summe = sum(w for _, w in st) / 2, 0.0
    for lf, w in st:
        summe += w
        if summe >= halb - 1e-9:
            return lf
    return st[-1][0]


def gewichteter_median(stimmen: list) -> float:
    """Gewichteter Median der Faktoren (im Log-Raum). Stimmen, die weit vom Median abweichen, werden verworfen;
    aus den übrigen wird das gewichtete Mittel genommen. Widersprechen sich nur zwei Stimmen, zählt ihr Mittel
    (z. B. Kamerahöhe sagt 0,51, Tischhöhe 0,85 → 0,66) statt zufällig der einen."""
    st = [(math.log(f), w) for _, f, w in stimmen if f > 0 and w > 0]
    if not st:
        return 1.0
    if len(st) >= 3:
        m = _median(st)
        st = [(lf, w) for lf, w in st if abs(lf - m) <= math.log(AUSREISSER)] or st
    return float(math.exp(sum(lf * w for lf, w in st) / sum(w for _, w in st)))


def geeichter_massstab(stimmen: list) -> tuple[float, list[str]]:
    """(Faktor, verworfene Quellen) für eine geeichte Tiefenkarte. Die Tiefe ist dann schon ungefähr richtig; Bezugsgrößen
    dürfen sie nachziehen, aber nicht umwerfen. Früher galt z. B. „Kamera nur 0,6 m hoch“, weil das Bett für den Boden
    gehalten wurde, und das Zimmer wurde verdoppelt (SUN RGB-D: bis ×2,5)."""
    lo, hi = GEEICHT_GRENZEN
    gut = [(f, w) for _, f, w in stimmen if lo < f < hi and w > 0]
    summe = sum(w for _, w in gut) + GEEICHT_GEWICHT
    return math.exp(sum(math.log(f) * w for f, w in gut) / summe), [q for q, f, _ in stimmen if not lo < f < hi]


def kamerahoehe_ziel(gemessen: float) -> float:
    """Wahrscheinlichste echte Kamerahöhe zu einer gemessenen. Im üblichen Bereich (1,2–1,6 m) gilt die Messung.
    Je weiter sie danebenliegt, desto eher ist der Maßstab falsch → gleitend zur Standardhöhe 1,4 m
    (voll ab 0,2 m außerhalb). Gleitend, damit 1,59 m und 1,61 m nicht völlig verschieden ausgehen."""
    lo, hi = KAMERAHOEHE_UEBLICH
    if lo <= gemessen <= hi:
        return gemessen
    rand = hi if gemessen > hi else lo
    t = min(abs(gemessen - rand) / 0.2, 1.0)
    return rand + t * (STANDARD_KAMERAHOEHE - rand)


def _seg_tuer_pruefen(oben: float, unten: float, breite: float, oben_im_bild: bool = True,
                     unten_im_bild: bool = True, ganz_breit: bool = True) -> Optional[str]:
    """Tür nur von SegFormer: passt sie in Metern zu einer Tür? None = ja, sonst der Grund.
    Niedrige Türen (< KLAPPE_MAX_HOEHE) dürfen durch – sie werden danach zur Kniestock-Klappe.
    Was der Bildrand abschneidet, wird nicht geprüft (seitlich angeschnitten: nur die Höchstbreite)."""
    if unten_im_bild and unten > SEG_TUER_BODEN:
        return f"hängt {unten:.2f} m über dem Boden (Schrank-/Oberschranktür?)"
    if oben_im_bild and oben >= KLAPPE_MAX_HOEHE and not SEG_TUER_HOEHE[0] <= oben <= SEG_TUER_HOEHE[1]:
        return f"{oben:.2f} m hoch – keine Zimmertür ({SEG_TUER_HOEHE[0]}–{SEG_TUER_HOEHE[1]} m)"
    if breite > SEG_TUER_BREITE[1] or (ganz_breit and breite < SEG_TUER_BREITE[0]):
        return f"{breite:.2f} m breit – keine Zimmertür ({SEG_TUER_BREITE[0]}–{SEG_TUER_BREITE[1]} m)"
    return None


def _hochkant(xy: np.ndarray, oben: float, min_verhaeltnis: float = 1.6) -> bool:
    """Ist die Tür deutlich höher als breit? Zimmertüren: 2,0 × 0,8–0,9 m (≈ 2,3). Kniestock- oder Schranktüren
    im Dachzimmer sind fast quadratisch (Dachzimmer-Foto: 1,14) – sie taugen nicht als Maßstab."""
    if len(xy) < 10:
        return False
    c = xy - xy.mean(0)
    achse = np.linalg.svd(c, full_matrices=False)[2][0]
    p = c @ achse
    breite = float(np.percentile(p, 97) - np.percentile(p, 3))
    return breite < 0.05 or oben / breite >= min_verhaeltnis


def deckenhoehe_messen(hoehe: np.ndarray, frei: np.ndarray, vv: np.ndarray, H: int, boden_xy: np.ndarray,
                       kamerahoehe: float) -> Optional[float]:
    """Höhe einer FLACHEN Decke über dem Boden (in den Einheiten der Tiefenkarte) oder None.
    Flach heißt: ein großer Teil der oberen Bildpunkte liegt auf gleicher Höhe, und diese Punkte bedecken eine
    Fläche, die in beide Richtungen mindestens 1,5 m breit ist. Eine Dachschräge ergibt nur einen schmalen
    Streifen gleicher Höhe (Dachzimmer-Foto: 3,1 × 0,9 m, 20 % der Punkte) → keine Stimme."""
    oben = frei & (vv < H * 0.35) & (hoehe > kamerahoehe + 0.3)
    if oben.sum() < 200:
        return None
    hc = float(np.percentile(hoehe[oben], 95))
    band = oben & (np.abs(hoehe - hc) < 0.06 * hc)
    if band.sum() < DECKE_MIN_ANTEIL * oben.sum():
        return None
    q = boden_xy[band] - boden_xy[band].mean(0)
    achsen = np.linalg.svd(q, full_matrices=False)[2]
    for a in achsen:
        p = q @ a
        if np.percentile(p, 95) - np.percentile(p, 5) < DECKE_MIN_AUSDEHNUNG * hc / STANDARD_DECKENHOEHE:
            return None
    if _innenanteil(q, DECKE_ZELLE * hc / STANDARD_DECKENHOEHE) < DECKE_MIN_INNEN:
        return None                                        # zwei Wände über Eck: breit, aber nur ein dünnes „L“
    return float(np.median(hoehe[band]))


DECKE_ZELLE = 0.2             # m – Raster, in dem geprüft wird, ob die Punkte eine Fläche füllen
DECKE_MIN_INNEN = 0.2         # so viele belegte Zellen müssen rundum belegte Nachbarn haben (Fläche statt Linie)


def _innenanteil(xy: np.ndarray, zelle: float) -> float:
    """Füllen die Punkte eine Fläche (→ nahe 1) oder liegen sie nur auf Linien (→ 0)? Zeigt das Foto gar keine Decke,
    liegen die höchsten sichtbaren Punkte auf den WÄNDEN, alle etwa gleich hoch. Das hielt die Messung für eine
    1,87 m hohe Decke und machte Zimmer und Bett 11 % zu groß (synthetisch: Bett 1,40 → 1,60 m)."""
    ij = np.floor((xy - xy.min(0)) / zelle).astype(int)
    g = np.zeros(ij.max(0) + 3, int)
    np.add.at(g, (ij[:, 0] + 1, ij[:, 1] + 1), 1)
    b = g >= 2
    innen = b[1:-1, 1:-1] & b[:-2, 1:-1] & b[2:, 1:-1] & b[1:-1, :-2] & b[1:-1, 2:]
    return float(innen.sum() / max(b.sum(), 1))


FLAECHE_BIN = 0.03            # m – Höhenstufe für flaechenhoehe
FLAECHE_KLAR = 1.8            # die Hauptfläche muss so viel mehr Punkte haben als eine übliche Höhenstufe
PLATTE = {"schreibtisch", "esstisch", "couchtisch", "beistelltisch", "hocker"}
PLATTE_DICKE = 0.1            # m – so weit um die Hauptfläche herum zählen Punkte zur Platte
MIT_FLAECHE = {"bett", "schreibtisch", "esstisch", "couchtisch", "beistelltisch", "hocker", "nachttisch"}


def flaechenhoehe(h: np.ndarray) -> float:
    """Höhe der waagrechten Hauptfläche eines Möbels (Matratze, Tischplatte): die Höhe, auf der die meisten Punkte
    liegen. Nicht der höchste Punkt! Das 97. Perzentil misst beim Bett das Kopfteil, beim Tisch den Bildschirm. Als
    Maßstab („ein Bett ist 0,5 m hoch“) schrumpfte das ganze Zimmer samt Bett (synthetischer Raum „Doppelbett 180“:
    Kopfteil 0,95 m → Faktor 0,58 → Raum 3,39 × 3,59 statt 4,00 × 4,20 m)."""
    h = h[h > 0.12]
    if len(h) < 20:
        return float(np.percentile(h, 97)) if len(h) else 0.0
    n, kanten = np.histogram(h, bins=np.arange(0.12, max(float(h.max()), 0.3) + 2 * FLAECHE_BIN, FLAECHE_BIN))
    glatt = np.convolve(n, [0.5, 1.0, 0.5], mode="same")
    i = int(glatt.argmax())
    if glatt[i] < FLAECHE_KLAR * np.median(glatt[glatt > 0]):     # keine deutliche Fläche zu sehen (nur die Seite)
        return float(np.percentile(h, 97))
    nah = h[(h >= kanten[max(i - 1, 0)]) & (h <= kanten[min(i + 2, len(kanten) - 1)])]
    return float(np.median(nah))


def massstab_stimmen(hoehe: np.ndarray, kamerahoehe: float, erkennungen: list, masken: list,
                     vv: np.ndarray, uu: np.ndarray, H: int, tuer_kalibrierung: bool = True,
                     boden_xy: Optional[np.ndarray] = None, frei: Optional[np.ndarray] = None) -> list:
    """Maßstab-Stimmen aus Bezugsgrößen im Bild: [(Quelle, Faktor, Gewicht)]. Faktor > 1 = Raum größer machen.
    • Kamerahöhe: Handy auf Brust- bis Augenhöhe (1,2–1,6 m) – innerhalb dieses Bereichs keine Korrektur.
    • Zimmertür: Oberkante ≈ 2,0 m (nur wenn die gemessene Tür dazu passen kann, Kniestock-Türen fallen raus).
    • Heizkörper: ≈ 0,6 m hoch (schwache Stimme, Heizkörper sind unterschiedlich hoch).
    • Oberkanten genormter Möbel (MOEBEL_OBERKANTE): Tisch 0,75 m, Bett 0,5 m, Küchen-Arbeitsplatte 0,9 m,
      Waschtisch 0,85 m, Wannenrand 0,57 m, Couchtisch 0,42 m.
    • Flache Decke ≈ 2,5 m (nicht bei Dachschrägen).
    Ausreißer filtert gewichteter_median."""
    stimmen = []
    if boden_xy is None:
        boden_xy = np.zeros((len(hoehe), 2))
    if kamerahoehe > 0.1:
        stimmen.append(("Kamerahöhe", kamerahoehe_ziel(kamerahoehe) / kamerahoehe, GEWICHT["kamera"]))
    if frei is not None and kamerahoehe > 0.1:
        hd = deckenhoehe_messen(hoehe, frei, vv, H, boden_xy, kamerahoehe)
        if hd is not None:
            f = STANDARD_DECKENHOEHE / hd
            if 0.5 < f < 2.0:
                stimmen.append(("Deckenhöhe", f, GEWICHT["decke"]))
    tuer_genutzt = False
    for e, m in zip(erkennungen, masken):
        x1, y1, x2, y2 = e.box
        if y1 < 3:                                # oben abgeschnitten -> Oberkante nicht messbar
            continue
        # unten abgeschnitten: Oberkante eines Möbels bleibt messbar, Tür- und Heizkörperhöhe nicht
        unten_ab = y2 > H - 3
        sel = m[vv, uu]
        if sel.sum() < 30:
            continue
        h = hoehe[sel]
        if (e.typ == "tuer" and tuer_kalibrierung and not tuer_genutzt and not unten_ab
                and not e.label.startswith("segformer")):   # nur YOLOE-Türen als Maßstab (SegFormer: nur Lage)
            oben = float(np.percentile(h, 99.5))
            unten = float(np.percentile(h, 2))
            if oben > 0.5 and unten < 0.3 and _hochkant(boden_xy[sel], oben):   # Zimmertür: steht auf dem Boden,
                f = STANDARD_TUER_HOEHE / oben                                      # deutlich höher als breit
                if 0.6 < f < 1.6:
                    stimmen.append(("Türhöhe", f, GEWICHT["tuer"]))
                    tuer_genutzt = True
        elif e.typ in MOEBEL_OBERKANTE and e.conf >= MOEBEL_STIMME_CONF.get(e.typ, 0.4):
            quelle_, soll, g = MOEBEL_OBERKANTE[e.typ]
            oben = flaechenhoehe(h) if e.typ in MIT_FLAECHE else float(np.percentile(h, 97))
            if oben > 0.15:
                f = soll / oben
                if 0.5 < f < 2.0:
                    # unsichere Erkennungen zählen weniger (ein E-Piano als „Schreibtisch“ mit 0,45 hat den
                    # Maßstab des roten Schlafzimmers um 21 % verfälscht)
                    stimmen.append((quelle_, f, GEWICHT[g] * min(1.0, e.conf / 0.8)))
        elif e.typ == "heizkoerper" and e.conf >= 0.4 and not unten_ab:
            hk = float(np.percentile(h, 97) - np.percentile(h, 3))
            if hk > 0.1:
                f = STANDARD_HEIZKOERPER_HOEHE / hk
                if 0.5 < f < 2.0:
                    stimmen.append(("Heizkörper", f, GEWICHT["heizkoerper"]))
    return stimmen


# Schrank/Regal: Man sieht nur die Front, oft am Bildrand – die gemessene Mitte liegt weit vor der Wand.
SCHRANKARTIG = {"schrank", "regal", "kommode"}


def wand_rot(typ: str, wand: str) -> int:
    """Drehung eines Möbels, das an `wand` steht: Rückseite an der Wand, Vorderseite in den Raum. Ausnahme
    Schreibtisch: man sitzt auf der Raumseite und schaut zur Wand (Kinderzimmer-Test Dez. 2026: der Tisch war
    verkehrt herum – Stuhlplatz „in der Wand“, Vorher-Score viel zu schlecht)."""
    nx, ny = WAND_NORMALE[wand]
    return VEKTOR_ROT[(-nx, -ny)] if typ in VORNE_ZUR_WAND else VEKTOR_ROT[(nx, ny)]


def balkontuer_ueber_heizkoerper(raum, heizkoerper: list, hinweise: list) -> list[str]:
    """Eine „Balkontür“, unter der ein Heizkörper hängt, ist ein Fenster – vor einer Tür hängt nie ein Heizkörper
    (Kinderzimmer Dez. 2026: Fenster bis zum Heizkörper hinunter wurde als Balkontür erkannt). Ändert die Öffnungen,
    entfernt den alten Glastür-Hinweis aus `hinweise` und gibt neue Hinweise zurück."""
    neu = []
    for o in raum.oeffnungen:
        if o.typ != "balkontuer":
            continue
        for x1, y1, x2, y2 in heizkoerper:
            a, b = (x1, x2) if o.wand in ("unten", "oben") else (y1, y2)
            nah = {"unten": y1 < 0.5, "oben": y2 > raum.tiefe - 0.5, "links": x1 < 0.5,
                   "rechts": x2 > raum.breite - 0.5}[o.wand]
            if nah and a < o.von + o.breite and o.von < b:
                o.typ = "fenster"
                bruestung = max(o.bruestung, FENSTER_UEBER_HEIZKOERPER)
                o.hoehe = max(0.6, o.hoehe - (bruestung - o.bruestung))
                o.bruestung = bruestung
                hinweise[:] = [h for h in hinweise if not (h.startswith("Glastür an Wand") and o.wand in h)]
                neu.append(f"Unter dem Fenster an der Wand „{o.wand}“ hängt ein Heizkörper – also Fenster, keine "
                           "Balkontür.")
                break
    return neu
SCHRANK_WANDABSTAND = 1.0     # m – bis so weit vor einer Wand gilt ein Schrank noch als „an der Wand“
STEHT_FREI = {"hocker", "beistelltisch"}   # stehen oft absichtlich ein Stück vor der Wand
FREI_WANDABSTAND = 0.1
LIEGT_AUF_BETT = {"hocker", "beistelltisch"}    # Kissen hält YOLOE manchmal für einen „stool“
AUF_BETT_HOEHE = 0.3          # m – nichts davon reicht weiter hinunter: steht nicht auf dem Boden
AUF_MOEBEL_HOEHE = 0.6        # m – Unterkante einer Pflanze darüber: steht auf etwas
TV_TIEFE = 0.1                # m – Flachbildschirm mit Wandhalterung
TV_AN_DER_WAND = 0.7          # m – Unterkante eines Fernsehers darüber: hängt an der Wand
BALKONTUER_BRUESTUNG = 0.6   # m – sieht man Glas tiefer als hier, ist es eine Tür (Fensterbrüstung meist 0,8–1 m);
                             # der untere Teil der Tür ist oft vom Bett oder Sofa verdeckt
BALKONTUER_MIN_BREITE = 0.35  # m – sichtbarer Teil (Rest oft hinter dem Vorhang)
BALKONTUER_BREITE = 0.7       # m – so breit ist eine Balkontür mindestens


def fenster_abschnitte(ent: np.ndarray, h: np.ndarray, von: float, bis: float, raster: float = 0.1):
    """Eine erkannte Glasfläche an EINER Wand in Fenster und Balkontür aufteilen.

    Fenster + Balkontür nebeneinander sind im Foto oft eine einzige Erkennung („window“). Unterscheiden lassen sie
    sich an der Unterkante des Glases je Abschnitt der Wand: bei der Tür reicht es tiefer als jede Fensterbrüstung –
    auch wenn der unterste Teil von einem Möbel verdeckt ist. Rückgabe: [(typ, von, bis, brüstung, oberkante)]."""
    oben_w = float(np.percentile(h, 97))
    kanten = np.arange(von, bis + raster, raster)
    tief = []
    for a in kanten[:-1]:
        sel = (ent >= a) & (ent < a + raster)
        tief.append(float(np.percentile(h[sel], 5)) if sel.sum() >= 5 else np.nan)
    tief = np.array(tief)
    ist_tuer = np.where(np.isnan(tief), False, tief < BALKONTUER_BRUESTUNG)
    # Lücken (keine Punkte) dem Nachbarn zuschlagen, kurze Ausreißer glätten
    for i in range(1, len(ist_tuer) - 1):
        if ist_tuer[i - 1] == ist_tuer[i + 1] != ist_tuer[i]:
            ist_tuer[i] = ist_tuer[i - 1]
    abschnitte = []
    start = 0
    for i in range(1, len(ist_tuer) + 1):
        if i == len(ist_tuer) or ist_tuer[i] != ist_tuer[start]:
            abschnitte.append((bool(ist_tuer[start]), float(kanten[start]), float(kanten[i])))
            start = i
    tueren = [a for a in abschnitte if a[0] and a[2] - a[1] >= BALKONTUER_MIN_BREITE]
    if not tueren:
        brue = float(np.clip(np.percentile(h, 3), 0.0, 1.5))
        return [("balkontuer" if brue < 0.25 else "fenster", von, bis, brue, oben_w)]
    out = []
    for tuer, a, b in abschnitte:
        if tuer and b - a >= BALKONTUER_MIN_BREITE:
            out.append(("balkontuer", a, b, 0.0, oben_w))
        elif b - a >= 0.4:
            sel = (ent >= a) & (ent < b)
            brue = float(np.clip(np.percentile(h[sel], 3), 0.0, 1.5)) if sel.sum() >= 5 else 0.9
            out.append(("fenster", a, b, max(brue, BALKONTUER_BRUESTUNG), oben_w))
    # schmale Reste dem Nachbarn zuschlagen: Abschnitte lückenlos aneinander
    for i in range(1, len(out)):
        t, a, b, br, ob = out[i]
        out[i] = (t, out[i - 1][2], b, br, ob)
    if out:
        out[0] = (out[0][0], von, out[0][2], out[0][3], out[0][4])
        out[-1] = (out[-1][0], out[-1][1], bis, out[-1][3], out[-1][4])
    # Eine Tür ist mindestens BALKONTUER_BREITE breit: am Ende der Glasfläche nach außen verbreitern (der Rest
    # steckt hinter dem Vorhang), sonst auf Kosten des Fensters daneben
    for i, (t, a, b, br, ob) in enumerate(out):
        if t != "balkontuer" or b - a >= BALKONTUER_BREITE:
            continue
        fehlt = BALKONTUER_BREITE - (b - a)
        if i == len(out) - 1:
            out[i] = (t, a, b + fehlt, br, ob)
        elif i == 0:
            out[i] = (t, a - fehlt, b, br, ob)
        else:
            out[i] = (t, a, b + fehlt, br, ob)
            n = out[i + 1]
            out[i + 1] = (n[0], n[1] + fehlt, n[2], n[3], n[4])
    return [o for o in out if o[2] - o[1] >= 0.3]


WANDLINIE_MIN_HOEHE = 0.9    # m – Wandpunkte darunter (Möbelhöhe) zählen nicht für die Lage der Wände
BODEN_HINTER_WAND = 0.3      # m – so viel Boden darf (Messrauschen) hinter einer Wand liegen
BETT_UNSICHTBAR_AN_WAND = 0.95   # m – Lücke ganz außerhalb des Fotos: ein Bett steht dann an der Wand (Normalfall)


def vermesse(rgb_form: tuple[int, int], tiefe: np.ndarray, kam: Kamera, erkennungen: list[Erkennung],
             raumtyp: str = "schlafzimmer", kamera_in_ecke: bool = True, foto_von_tuer: bool = False,
             tuer_kalibrierung: bool = True, masken: Optional[list[np.ndarray]] = None,
             raumhoehe: Optional[float] = None, randobjekte_fest: bool = True,
             boden_skala: Optional[tuple[float, float]] = None,
             zusatz_stimmen: Optional[list] = None, luecken_spaeter: bool = False,
             geeicht: bool = False) -> Vermessung:
    """Kernfunktion: Tiefenkarte + Erkennungen → Raum und Möbel in Metern.
    luecken_spaeter: True, wenn danach luecken_schliessen() läuft – dann bleiben Lücken zwischen Bett und Wand erst
    einmal so, wie sie gemessen wurden.
    zusatz_stimmen: weitere Maßstab-Stimmen [(Quelle, Faktor, Gewicht)], z. B. aus der Fläche (zimmer_aus_foto)."""
    H, W = rgb_form
    hinweise: list[str] = []
    if masken is None:
        masken = [maske_aus_erkennung(e, W, H) for e in erkennungen]
    for e in erkennungen:                               # die Vermessung läuft oft mehrmals über dieselben Erkennungen
        e.verworfen = None
    erkennungen, masken = _doppelte_entfernen(list(erkennungen), list(masken))

    schritt = max(2, int(round(max(W, H) / 400)))
    P, vv, uu = rueckprojektion(tiefe, kam, schritt)
    alle_masken = np.zeros((H, W), bool)
    for e, m in zip(erkennungen, masken):
        if e.typ not in ("teppich",):
            alle_masken |= m
    # Optional einen Rand um die Möbel nicht als Boden/Wand nehmen (die Tiefenschätzung verwischt Möbelkanten über
    # einige Pixel; mit pixelgenauen Masken verbogen diese Punkte Wände und Bildwinkel)
    rand = int(round(max(W, H) * MASKE_RAND))
    um = alle_masken
    if rand > 0:
        import cv2
        um = cv2.dilate(alle_masken.astype(np.uint8), np.ones((2 * rand + 1, 2 * rand + 1), np.uint8)) > 0
    frei = ~um[vv, uu]

    # ---------- 1. Boden
    unten = vv > H * 0.45
    kandidaten = P[frei & unten]
    n, d = boden_ransac(kandidaten)
    hoehe = P @ n + d
    e1, e2 = bodenachsen(n)

    # ---------- 2. Maßstab aus Bezugsgrößen (Stimmen, siehe massstab_stimmen)
    boden_xy = np.stack([P @ e1, P @ e2], -1)
    stimmen = massstab_stimmen(hoehe, float(d), erkennungen, masken, vv, uu, H, tuer_kalibrierung, boden_xy, frei)
    stimmen += list(zusatz_stimmen or [])
    if geeicht:
        skala, weg = geeichter_massstab(stimmen)
        if any(q == "Kamerahöhe" for q in weg):
            hinweise.append("⚠ Der Boden ist kaum zu sehen – Maße sind unsicherer. Besser: Foto mit mehr Boden, oder Breite "
                            "und Tiefe eintragen.")
        stimmen = stimmen + [("Tiefenmodell geeicht", 1.0, GEEICHT_GEWICHT)]
    else:
        skala = gewichteter_median(stimmen)
    if abs(skala - 1.0) >= 0.03:
        hinweise.append(f"Maßstab korrigiert (Faktor {skala:.2f}) aus: " +
                        ", ".join(f"{q} {f:.2f}" for q, f, _ in stimmen) + ".")
    else:
        skala = 1.0
    if skala != 1.0:
        P = P * skala
        d = d * skala
        hoehe = P @ n + d
    kamerahoehe = d

    xy = np.stack([P @ e1, P @ e2], -1)       # Bodenkoordinaten, Kamera bei (0,0), Blick ≈ +y

    # ---------- 3. Wände
    h_max = min(2.0, (raumhoehe or 2.6) - 0.3)
    wand_sel = frei & (hoehe > 0.4) & (hoehe < h_max) & (np.linalg.norm(xy, axis=1) > 0.4)
    boden_sel = frei & (np.abs(hoehe) < 0.05)
    wxy = xy[wand_sel]
    if len(wxy) < 100:
        raise ValueError("Zu wenig Wandfläche sichtbar – fotografiere diagonal in eine Ecke.")
    theta = wandausrichtung(wxy)
    c, s_ = math.cos(theta), math.sin(theta)
    rot = np.array([[c, -s_], [s_, c]])
    richtung = rot                            # reine Drehung – für die Blickrichtung
    if boden_skala is not None:
        # Bekannte Raummaße: nur den Grundriss (waagrecht) je Raumachse strecken. Höhen bleiben, wie sie sind –
        # sonst würde die Plausibilitätsprüfung der Kamerahöhe die Angaben der Person wieder rückgängig machen.
        rot = rot @ np.diag([float(boden_skala[0]), float(boden_skala[1])])
    # Für die Wandlinien nur Punkte über Möbelhöhe: Kanten von Bett, Tisch oder Hocker, die an der Maske vorbei
    # „durchsickern“, bilden sonst eine falsche Wand mitten im Raum (rotes Schlafzimmer: Raum 1,8 statt 5 m tief).
    wl_sel = wand_sel & (hoehe > WANDLINIE_MIN_HOEHE)
    wxy_l = xy[wl_sel] if wl_sel.sum() >= max(100, 0.3 * len(wxy)) else wxy
    wr = wxy_l @ rot
    br = xy[boden_sel] @ rot

    grenzen = {}
    gesehen, geschaetzt = [], []
    for achse, (neg, pos) in enumerate([("links", "rechts"), ("unten", "oben")]):
        linien = wandlinien(wr[:, achse])
        lo = [p for p in linien if p < -0.15]
        hi = [p for p in linien if p > 0.15]
        boden_lo = np.percentile(br[:, achse], 1) if len(br) else -0.3
        boden_hi = np.percentile(br[:, achse], 99) if len(br) else 0.3
        # Eine Wand kann nicht vor sichtbarem Boden stehen: liegt deutlich Boden dahinter, ist die „Wand“ ein Möbel
        lo = [p for p in lo if p <= boden_lo + BODEN_HINTER_WAND]
        hi = [p for p in hi if p >= boden_hi - BODEN_HINTER_WAND]
        if lo:
            grenzen[neg] = min(lo); gesehen.append(neg)
        else:
            grenzen[neg] = min(-0.3, boden_lo - 0.05) if kamera_in_ecke else boden_lo
            geschaetzt.append(neg)
        if hi:
            grenzen[pos] = max(hi); gesehen.append(pos)
        else:
            grenzen[pos] = max(0.3, boden_hi + 0.05) if kamera_in_ecke else boden_hi
            geschaetzt.append(pos)
    blick = (np.array([[0.0, 1.0]]) @ richtung)[0]

    # Eine nur geschätzte Wand steht nie VOR etwas, das im Foto gemessen wurde: Boden allein sagt zu wenig, wenn Möbel
    # ihn verdecken (Regal 90 cm hinter der angenommenen Wand). Glas, Spiegel und offene Türen zeigen anderes als das Zimmer.
    durch = np.zeros((H, W), bool)
    for e, m in zip(erkennungen, masken):
        if e.typ in ("fenster", "tuer", "spiegel", "balkontuer"):
            durch |= m
    fest = ~durch[vv, uu] & ~tiefen_kante(tiefe, vv, uu, schritt) & (hoehe > -0.1)
    if fest.sum() >= 200:
        fr = xy[fest] @ rot
        for achse, (neg, pos) in enumerate([("links", "rechts"), ("unten", "oben")]):
            lo_, hi_ = np.percentile(fr[:, achse], [BELEGT_RAND, 100 - BELEGT_RAND])
            for w_, um in ((neg, grenzen[neg] - lo_), (pos, hi_ - grenzen[pos])):
                if w_ in geschaetzt and um > 0.1:
                    grenzen[w_] += -float(um) if w_ == neg else float(um)
                    hinweise.append(f"Raum an der nicht sichtbaren Wand „{w_}“ um {um:.2f} m größer: Dort ist im Foto noch etwas zu sehen.")

    # Punkte je Erkennung (ohne durchscheinenden Hintergrund) und welche Seiten verdeckt sind
    def punkte(i):
        """(xy im gedrehten System, Höhe, Flächengewicht je Pixel, Sichtbar) einer Erkennung oder None."""
        if i in _punkte:
            return _punkte[i]
        sel = masken[i][vv, uu]
        erg = None
        if sel.sum() >= 15:
            # Hintergrund, der durch die Maske "durchscheint", entfernen: zusammenhängender Tiefenbereich um den Median
            # (früher fest ±1 m – bei einem Bett, das vom Foto weg 2 m in den Raum reicht, fiel das Kopfende weg)
            ok = _tiefen_cluster(P[sel] @ e2)
            if ok.sum() >= 10:
                q, h_, z_ = (xy[sel] @ rot)[ok], hoehe[sel][ok], P[sel][ok][:, 2]
                gew = np.clip(z_, 0.3, None) ** 3
                if erkennungen[i].typ in PLATTE:
                    # zwischen Tischbeinen schaut der Boden durch – gemessen wird die Platte
                    platte = np.abs(h_ - flaechenhoehe(h_)) < PLATTE_DICKE
                    if platte.sum() >= 15:
                        q, gew = q[platte], gew[platte]
                        erg = (q, h_, gew, _sichtbar(i, q, gew))
                erg = erg or (q, h_, gew, _sichtbar(i, q, gew))
        _punkte[i] = erg
        return erg

    def _sichtbar(i, q, gew):
        if erkennungen[i].typ not in BODENMOEBEL:
            return Sichtbar()
        u, w_, verd = maskenrand(masken[i], tiefe)
        z_ = tiefe[w_, u].astype(float) * skala
        R_ = np.stack([(u - kam.cx) / kam.fx * z_, (w_ - kam.cy) / kam.fy * z_, z_], -1)
        return sichtbarkeit(np.stack([R_ @ e1, R_ @ e2], -1) @ rot, verd, *ausdehnung(q, gew))

    _punkte: dict = {}
    weg = set()
    for i, j, warum in doppelt_gemessen(erkennungen, masken, punkte):      # zwei Erkennungen, ein Möbel
        masken[i] = masken[i] | masken[j]
        a_, b_ = erkennungen[i].box, erkennungen[j].box
        erkennungen[i].box = (min(a_[0], b_[0]), min(a_[1], b_[1]), max(a_[2], b_[2]), max(a_[3], b_[3]))
        erkennungen[j].verworfen = f"dasselbe Möbel wie „{erkennungen[i].typ}“ ({warum})"
        hinweise.append(f"{erkennungen[i].typ.capitalize()} zweimal erkannt, aber es ist dasselbe Möbel ({warum}) – zusammengefasst.")
        weg.add(j)
    if weg:
        erkennungen = [e for k, e in enumerate(erkennungen) if k not in weg]
        masken = [m for k, m in enumerate(masken) if k not in weg]
        _punkte.clear()
    offene_waende = {{"links": (0, 0), "rechts": (0, 1), "unten": (1, 0), "oben": (1, 1)}[w] for w in geschaetzt}
    nachttische = [np.median(punkte(i)[0], axis=0) for i, e in enumerate(erkennungen)
                   if e.typ == "nachttisch" and punkte(i) is not None]

    # Ein Bett, das über eine nur GESCHÄTZTE Wand hinausragt, beweist: der Raum ist dort größer als angenommen.
    # (Früher wurde stattdessen das Bett in den zu kleinen Raum gequetscht.)
    for i, e in enumerate(erkennungen):
        if e.typ != "bett" or punkte(i) is None:
            continue
        q, h_, gew, si = punkte(i)
        lage = bett_lage(q, h_, (grenzen["rechts"] - grenzen["links"], grenzen["oben"] - grenzen["unten"]), (0.0, 0.0),
                         blick, si, gew, nachttische, raumtyp == "kinderzimmer", (grenzen["links"], grenzen["unten"]),
                         offene_waende)
        if lage is None:
            continue
        for achse, (neg, pos) in enumerate([("links", "rechts"), ("unten", "oben")]):
            if neg in geschaetzt and lage.von[achse] < grenzen[neg] - 0.05:
                hinweise.append(f"Raum an der nicht sichtbaren Wand „{neg}“ um {grenzen[neg] - lage.von[achse]:.2f} m "
                                "größer angenommen: Das Bett geht außerhalb des Fotos weiter.")
                grenzen[neg] = float(lage.von[achse])
            if pos in geschaetzt and lage.bis[achse] > grenzen[pos] + 0.05:
                hinweise.append(f"Raum an der nicht sichtbaren Wand „{pos}“ um {lage.bis[achse] - grenzen[pos]:.2f} m "
                                "größer angenommen: Das Bett geht außerhalb des Fotos weiter.")
                grenzen[pos] = float(lage.bis[achse])
    # Dasselbe für Möbel, die an einer nicht sichtbaren Wand angeschnitten sind (Schreibtisch, von dem nur die
    # Vorderkante im Bild ist): Platz für die übliche Tiefe statt eines 20 cm tiefen Tischs.
    for i, e in enumerate(erkennungen):
        m_ = masse(e.typ)
        if m_ is None or e.typ not in AN_WAND_TYPEN or e.typ == "bett" or punkte(i) is None:
            continue
        q, _, gew, _ = punkte(i)
        lo_, hi_ = ausdehnung(q, gew)
        for achse, (neg, pos) in enumerate([("links", "rechts"), ("unten", "oben")]):
            quer_, laengs_ = hi_[achse] - lo_[achse], hi_[1 - achse] - lo_[1 - achse]
            if quer_ >= TEILSTUECK * m_.tiefe.klein or laengs_ < max(quer_, TEILSTUECK * m_.breite.klein):
                continue                      # ganz zu sehen, oder zu wenig, um etwas zu sagen
            if neg in geschaetzt and abs(lo_[achse] - grenzen[neg]) < 0.4:
                grenzen[neg] = min(grenzen[neg], float(hi_[achse]) - m_.tiefe.typisch)
            elif pos in geschaetzt and abs(hi_[achse] - grenzen[pos]) < 0.4:
                grenzen[pos] = max(grenzen[pos], float(lo_[achse]) + m_.tiefe.typisch)
    breite = grenzen["rechts"] - grenzen["links"]
    tiefe_raum = grenzen["oben"] - grenzen["unten"]
    ecke = np.array([grenzen["links"], grenzen["unten"]])

    def raumkoord(q):              # (N,2) Bodenkoordinaten -> Raumkoordinaten
        return q @ rot - ecke

    kam_pos = raumkoord(np.zeros((1, 2)))[0]

    if raumhoehe is None:
        decke = hoehe[frei & (vv < H * 0.15)]
        oben_ = float(np.percentile(decke, 95)) if len(decke) > 50 else 0.0
        flach = deckenhoehe_messen(hoehe, frei, vv, H, xy, float(kamerahoehe))
        # Endet das Foto auf der Wand, ist der höchste Punkt NICHT die Decke (rotes Schlafzimmer: „2,20 m“)
        raumhoehe = float(np.clip(flach if flach is not None else max(oben_, STANDARD_DECKENHOEHE), 2.2, 3.5))

    raum = Raum("Zimmer (aus Foto)", round(float(breite), 2), round(float(tiefe_raum), 2), raumtyp=raumtyp,
                hoehe=round(raumhoehe, 2))

    # ---------- 4. Objekte
    def naechste_wand(px, py):
        abst = {"links": px, "rechts": raum.breite - px, "unten": py, "oben": raum.tiefe - py}
        w = min(abst, key=abst.get)
        return w, abst[w]

    def _ueber_dem_bett(j, px, py) -> bool:
        """Liegt der Punkt (Raumkoordinaten) im Grundriss auf dem Bett j (mit 15 cm Spielraum)?"""
        if punkte(j) is None:
            return True                               # Bett nicht messbar: wie früher nur nach dem Bild urteilen
        q_ = punkte(j)[0] - ecke
        (bx0, by0), (bx1, by1) = np.percentile(q_, 2, axis=0), np.percentile(q_, 98, axis=0)
        return bx0 - 0.15 <= px <= bx1 + 0.15 and by0 - 0.15 <= py <= by1 + 0.15

    moebel: list[Moebel] = []
    zaehler: dict[str, int] = {}
    quelle: dict[str, int] = {}
    heizkoerper: list[tuple[float, float, float, float]] = []
    hk_info: list = []
    for idx, (e, m) in enumerate(zip(erkennungen, masken)):
        if punkte(idx) is None:
            e.verworfen = e.verworfen or "zu wenige Messpunkte (zu klein oder zu dünn im Bild)"
            continue
        pts, pts_h, gew, sicht = punkte(idx)
        pts = pts - ecke
        x_lo, x_hi = np.percentile(pts[:, 0], [2, 98])
        y_lo, y_hi = np.percentile(pts[:, 1], [2, 98])
        cx, cy = (x_lo + x_hi) / 2, (y_lo + y_hi) / 2

        if e.typ == "heizkoerper":
            wand, _ = naechste_wand(cx, cy)
            entlang = pts[:, 0] if wand in ("unten", "oben") else pts[:, 1]
            von, bis = (float(v_) for v_ in np.percentile(entlang, [3, 97]))
            t = 0.1 + HEIZKOERPER_FREI                    # ca. 10 cm tief + Freiraum davor
            if wand == "unten":
                heizkoerper.append((von, 0.0, bis, t))
            elif wand == "oben":
                heizkoerper.append((von, raum.tiefe - t, bis, raum.tiefe))
            elif wand == "links":
                heizkoerper.append((0.0, von, t, bis))
            else:
                heizkoerper.append((raum.breite - t, von, raum.breite, bis))
            hk_info.append((wand, von, bis, float(np.percentile(pts_h, 97)), tuple(e.box)))
            continue

        if e.typ in ("tuer", "fenster"):
            wand, _ = naechste_wand(cx, cy)
            entlang = pts[:, 0] if wand in ("unten", "oben") else pts[:, 1]
            von, bis = np.percentile(entlang, [1, 99])
            br_ = float(np.clip(bis - von, 0.5, 3.0))
            oben = float(np.percentile(pts_h, 97))
            oben_im_bild = e.box[1] >= 3                 # Oberkante nicht abgeschnitten → Höhe messbar
            if e.typ == "tuer" and e.label.startswith("segformer"):
                e.verworfen = _seg_tuer_pruefen(oben, float(np.percentile(pts_h, 3)), float(bis - von),
                                                oben_im_bild, e.box[3] <= H - 3, 3 <= e.box[0] and e.box[2] <= W - 3)
                if e.verworfen:
                    continue
            if e.typ == "tuer" and "Einbauschrank" in e.label:
                e.klappe = True
                raum.oeffnungen.append(Oeffnung("schranktuer", wand, round(float(von), 2), round(br_, 2),
                                                hoehe=round(min(oben, raum.hoehe), 2), haupttuer=False))
                hinweise.append(f"Türen an Wand „{wand}“ ({br_:.1f} m breit) gelten als Einbauschrank, nicht als "
                                "Zimmertür – davor bleibt Platz frei.")
            elif e.typ == "tuer" and oben_im_bild and oben < KLAPPE_MAX_HOEHE:
                # Dachzimmer: kleine Tür im Kniestock = Abstellraum-Klappe. Davor bleibt Platz frei (wie bei einer
                # Schranktür), aber sie ist nicht der Eingang – sonst landet das Bett „gegenüber der Tür“ falsch.
                e.klappe = True
                raum.oeffnungen.append(Oeffnung("schranktuer", wand, round(float(von), 2), round(br_, 2),
                                                hoehe=round(oben, 2), haupttuer=False))
                hinweise.append(f"Kleine Tür an Wand „{wand}“ (ca. {oben:.1f} m hoch) = Abstellraum-/Kniestock-"
                                "Klappe, nicht die Zimmertür. Davor bleibt Platz frei.")
            elif e.typ == "tuer":
                raum.oeffnungen.append(Oeffnung("tuer", wand, round(float(von), 2), round(br_, 2),
                                                haupttuer=not any(o.typ == "tuer" for o in raum.oeffnungen)))
            else:
                # Ein Fenster kann über eine Ecke gehen (Erker, Eckfenster): dann je Wand eine eigene Öffnung.
                # Sonst fehlt der Teil auf der zweiten Wand, und dort landet ein Schrank vor dem Fenster.
                abst_w = np.stack([pts[:, 0], raum.breite - pts[:, 0], pts[:, 1], raum.tiefe - pts[:, 1]], 1)
                naechst = np.array(["links", "rechts", "unten", "oben"])[abst_w.argmin(1)]
                teile = []
                for w_ in ("links", "rechts", "unten", "oben"):
                    auf = naechst == w_
                    if auf.mean() < FENSTER_ECKE_ANTEIL or auf.sum() < 10:
                        continue
                    ent = pts[auf, 0] if w_ in ("unten", "oben") else pts[auf, 1]
                    v_, b_ = (float(x) for x in np.percentile(ent, [1, 99]))
                    if b_ - v_ >= 0.4:
                        teile.append((w_, v_, b_, pts_h[auf], ent))
                if len(teile) < 2:
                    ent = pts[:, 0] if wand in ("unten", "oben") else pts[:, 1]
                    teile = [(wand, float(von), float(bis), pts_h, ent)]
                for w_, v_, b_, h_, ent in teile:
                    v_, b_ = (float(np.clip(x, -1.0, raum.wandlaenge(w_) + 1.0)) for x in (v_, b_))    # Tiefen-Ausreißer im Glas
                    if b_ - v_ < 0.1:
                        continue
                    for typ, v2, b2, brue, oben_w in fenster_abschnitte(ent, h_, v_, b_):
                        L_ = raum.wandlaenge(w_)
                        br_w = float(np.clip(b2 - v2, 0.5, L_))
                        v2 = float(np.clip(v2, 0.0, max(L_ - br_w, 0.0)))
                        raum.oeffnungen.append(Oeffnung(typ, w_, round(v2, 2), round(br_w, 2),
                                                        bruestung=round(brue, 2), hoehe=round(oben_w - brue, 2)))
                        if typ == "balkontuer" and brue == 0.0 and e.label != "balkontuer-geschaetzt":
                            hinweise.append(f"Glastür an Wand „{w_}“ ({br_w:.1f} m breit) erkannt – das Glas reicht "
                                            "bis hinter die Möbel nach unten, also eine Balkon-/Terrassentür.")
            continue

        if hinter_glas(pts, raum, gesehen, lambda: glasanteil(e.box, erkennungen, rgb_form)):
            e.verworfen = "steht draußen hinter der Scheibe (Balkon, Garten), nicht im Zimmer"
            hinweise.append(f"{e.typ.capitalize()} hinter der Fensterscheibe gesehen – steht draußen, zählt nicht zum Zimmer.")
            continue
        if e.typ == "schrank" and KOMMODE_HOEHE[0] <= float(np.percentile(pts_h, 97)) <= KOMMODE_HOEHE[1]:
            # Ein 70 cm hoher „Schrank“ (Holzkommode am Bildrand) ist eine Kommode – früher fiel er ganz weg
            e.typ = "kommode"
        if e.typ not in STANDARD_MASSE or e.typ == "teppich":
            e.verworfen = "kein Möbel (Kleinkram, Deko oder flach)"
            continue
        if e.typ in NICHT_ALS_MOEBEL and any(x.typ == "schreibtisch" for x in erkennungen) \
                and not any(x.typ == "esstisch" for x in erkennungen):
            e.verworfen = "Stuhl: gehört zum Schreibtisch, wird dort mitgezeichnet"
            continue
        zaehler[e.typ] = zaehler.get(e.typ, 0) + 1
        name = e.typ.capitalize() + (f" {zaehler[e.typ]}" if zaehler[e.typ] > 1 else "")
        b0, t0, h0 = STANDARD_MASSE[e.typ]

        if e.typ in WANDOBJEKTE_FOTO:          # Spiegel, Bild, Wandregal
            wand, _ = naechste_wand(cx, cy)
            entlang = pts[:, 0] if wand in ("unten", "oben") else pts[:, 1]
            von, bis = np.percentile(entlang, [5, 95])
            mb = float(np.clip(bis - von, 0.2, 3.0))
            mo = Moebel(e.typ, round(mb, 2), t0, round(float(np.percentile(pts_h, 95) - np.percentile(pts_h, 5)), 2),
                        name=name)
            mo.rot = VEKTOR_ROT[WAND_NORMALE[wand]]
            mitte = (von + bis) / 2
            if wand == "unten":
                mo.x, mo.y = mitte, t0 / 2
            elif wand == "oben":
                mo.x, mo.y = mitte, raum.tiefe - t0 / 2
            elif wand == "links":
                mo.x, mo.y = t0 / 2, mitte
            else:
                mo.x, mo.y = raum.breite - t0 / 2, mitte
            moebel.append(mo)
            quelle[name] = idx
            continue

        if e.typ in ("pendelleuchte", "ventilator", "tischleuchte"):     # Decke bzw. auf einem Möbel
            mo = Moebel(e.typ, b0, t0, h0, name=name, rund=True)
            mo.x, mo.y = round(float(np.median(pts[:, 0])), 2), round(float(np.median(pts[:, 1])), 2)
            moebel.append(mo)
            quelle[name] = idx
            continue

        # ---- Bodenmöbel
        dx, dy = float(x_hi - x_lo), float(y_hi - y_lo)
        hoehe_m = float(np.clip(np.percentile(pts_h, 97), 0.2, 2.6))
        if h0 >= 0.6 and hoehe_m < UNPLAUSIBEL_FLACH * h0:
            # Ein „Schreibtisch“, der 20 cm hoch ist, ist keiner (Fußleiste, Spiegelung am Boden, Heizkörper …).
            # Bliebe er als festes Möbel stehen, wären seine Regeln (Stuhlplatz, Zugang) nie erfüllbar.
            hinweise.append(f"Im Foto als {e.typ} erkannt, aber nur {hoehe_m * 100:.0f} cm hoch gemessen – "
                            "das ist wohl keins, darum ignoriert.")
            e.verworfen = f"nur {hoehe_m * 100:.0f} cm hoch – zu flach für „{e.typ}“"
            zaehler[e.typ] -= 1
            continue
        wand, abstand = naechste_wand(cx, cy)
        an_wand = abstand < max(dx, dy) / 2 + (SCHRANK_WANDABSTAND if e.typ in SCHRANKARTIG else
                                               FREI_WANDABSTAND if e.typ in STEHT_FREI else 0.45)
        if e.typ in ("pflanze", "kaktus") and float(np.percentile(pts_h, 5)) > AUF_MOEBEL_HOEHE and e.box[3] < H - 3:
            # Topfpflanze auf Fensterbank, Kommode oder Tisch: Deko, kein Bodenmöbel (sonst „Pflanze vor dem Fenster“)
            e.verworfen = "steht auf der Fensterbank oder einem Möbel (Deko, kein Bodenmöbel)"
            zaehler[e.typ] -= 1
            continue
        if e.typ in LIEGT_AUF_BETT and float(np.percentile(pts_h, 3)) > AUF_BETT_HOEHE and any(
                b.typ == "bett" and (min(b.box[2], e.box[2]) - max(b.box[0], e.box[0])) * (min(b.box[3], e.box[3]) - max(b.box[1], e.box[1]))
                > 0.5 * (e.box[2] - e.box[0]) * (e.box[3] - e.box[1]) and b.box[2] > e.box[0] and b.box[0] < e.box[2]
                and _ueber_dem_bett(j, cx, cy) for j, b in enumerate(erkennungen)):
            # Nur im Bild über dem Bett reicht nicht: Ein Hocker direkt vor der Kamera, unten abgeschnitten, zeigt
            # auch nur seine Sitzfläche (tiefster sichtbarer Punkt 45 cm) – er steht aber am Boden, weit vor dem Bett.
            e.verworfen = "liegt auf dem Bett (Kissen oder Kram), kein Möbel am Boden"
            zaehler[e.typ] -= 1
            continue
        if e.typ in MIT_FLAECHE:
            hoehe_m = flaechenhoehe(pts_h)                 # Liegefläche/Tischplatte, nicht Kopfteil oder Bildschirm
        m_ = masse(e.typ)
        if m_ is not None:
            hoehe_m = m_.hoehe.begrenzen(hoehe_m)
        mo = None
        if e.typ == "bett":
            mo = bett_ausrichten(pts, pts_h, raum, kam_pos, blick, name, hoehe_m, sicht, gew,
                                 [n - ecke for n in nachttische], an_wand=not luecken_spaeter,
                                 offene_waende=offene_waende)
        if mo is None:
            lo_, hi_ = ausdehnung(pts, gew)
            if an_wand:
                wand = passende_wand(e.typ, wand, lo_, hi_, raum)
            mo = moebel_ausrichten(e.typ, lo_, hi_, sicht, raum, kam_pos, wand if an_wand else None,
                                   wand_rot(e.typ, wand), hoehe_m, float(kamerahoehe), name, (b0, t0, h0))
        mo.x, mo.y = round(mo.x, 2), round(mo.y, 2)
        if e.typ in ("couchtisch", "esstisch", "nachttisch") and _ist_rund(m):   # Schreibtische sind eckig
            mo.rund = True
        if _am_bildrand(m):
            mo.angeschnitten = True
            if randobjekte_fest:
                mo.fest = True
                hinweise.append(f"{name} ist vom Bildrand abgeschnitten – Maße unsicher, wird nicht verschoben.")
            else:
                hinweise.append(f"{name} ist vom Bildrand abgeschnitten – Maße geschätzt; wird im Grundriss umgestellt, "
                                f"im Foto nur als Umriss gezeigt.")
        if e.typ == "tv" and float(np.percentile(pts_h, 5)) > TV_AN_DER_WAND:
            # Fernseher hängt an der Wand (Unterkante hoch über dem Boden): nicht wie ein Möbel herumschieben
            mo.fest = mo.haengt = True
            mo.tiefe = TV_TIEFE
            nx_, ny_ = WAND_NORMALE[wand]
            mo.rot = VEKTOR_ROT[(nx_, ny_)]
            mo.x = mo.x if nx_ == 0 else (TV_TIEFE / 2 if nx_ > 0 else raum.breite - TV_TIEFE / 2)
            mo.y = mo.y if ny_ == 0 else (TV_TIEFE / 2 if ny_ > 0 else raum.tiefe - TV_TIEFE / 2)
            mo.hoehe = round(float(np.clip(np.percentile(pts_h, 95) - np.percentile(pts_h, 5), 0.35, 1.2)), 2)
            hinweise.append(f"{name} hängt an der Wand – bleibt, wo er ist.")
        moebel.append(mo)
        quelle[name] = idx

    # ---------- 4b. Unter einem Fenster mit Heizkörper ist keine Tür
    hinweise += balkontuer_ueber_heizkoerper(raum, heizkoerper, hinweise)

    # ---------- 5. Tür hinter der Kamera?
    if foto_von_tuer and not raum.zimmertueren:          # eine erkannte Balkontür ist nicht die Zimmertür
        rueck = (-blick[0], -blick[1])
        wand = max(WAND_NORMALE, key=lambda w: -(WAND_NORMALE[w][0] * rueck[0] + WAND_NORMALE[w][1] * rueck[1]))
        pos = kam_pos[0] if wand in ("unten", "oben") else kam_pos[1]
        L = raum.wandlaenge(wand)
        von = float(np.clip(pos - 0.45, 0.05, L - 0.95))
        raum.oeffnungen.append(Oeffnung("tuer", wand, round(von, 2), 0.9, geschaetzt=True))
        hinweise.append(f"Tür hinter der Kamera angenommen (Wand '{wand}').")
    if not raum.zimmertueren:
        hinweise.append("Keine Zimmertür gefunden – bitte Tür eintragen oder `foto_von_tuer=True` setzen, "
                        "sonst fehlen die Regeln zur Kommandoposition.")
    if not raum.fenster:
        hinweise.append("Kein Fenster erkannt – falls vorhanden, bitte nachtragen.")
    if geschaetzt:
        hinweise.append("Nicht sichtbare Wände (geschätzt): " + ", ".join(geschaetzt) +
                        (" – angenommen: du standest in einer Ecke." if kamera_in_ecke else ""))
    hinweise.append(f"Kamerahöhe gemessen: {kamerahoehe:.2f} m (Plausibilitätscheck: Brusthöhe ≈ 1,2–1,6 m).")
    if heizkoerper:
        hinweise.append(f"{len(heizkoerper)} Heizkörper erkannt – davor bleiben {HEIZKOERPER_FREI * 100:.0f} cm frei.")
    if not 0.9 <= kamerahoehe <= 2.0:
        hinweise.append("⚠ Kamerahöhe unplausibel – Maßstab evtl. falsch. Prüfe eine bekannte Länge (z. B. Bett 2,0 m).")

    lay = Layout(raum, moebel, Bewohner())
    _ergaenzungen_kuerzen(lay)
    _aufraeumen(lay)
    # Punkte für die Hindernis-Erkennung (Pfosten, Vorsprünge): ohne "fliegende Pixel" an Tiefenkanten – dort
    # mischt das Tiefenmodell Vorder- und Hintergrund und erzeugt Punkte mitten im Raum, die es nicht gibt.
    kante = tiefen_kante(tiefe, vv, uu, schritt)
    hpunkte = raumkoord(xy[wand_sel & ~kante])
    geo = {"n": n, "d": float(d), "e1": e1, "e2": e2, "rot": rot,
           "links": float(grenzen["links"]), "unten": float(grenzen["unten"])}
    return Vermessung(lay, (round(float(kam_pos[0]), 2), round(float(kam_pos[1]), 2)),
                      (float(blick[0]), float(blick[1])), round(kamerahoehe, 2), gesehen, geschaetzt, skala,
                      hinweise, raumkoord(wxy_l), raumkoord(xy[boden_sel]),
                      kam, geo, erkennungen, masken, quelle, tiefe * skala, hpunkte,
                      heizkoerper=heizkoerper, stimmen=stimmen, heizkoerper_info=hk_info)


def fenster_ueber_heizkoerper(v: "Vermessung", rgb: np.ndarray) -> Optional[Oeffnung]:
    """Fenster über einem Heizkörper nachtragen, wenn im Foto kein Fenster erkannt wurde, der Bereich über dem
    Heizkörper aber deutlich heller ist als die Wand daneben (Tageslicht). Trägt es in v.layout.raum ein.
    Breite = Heizkörperbreite (mind. 0,8 m), Brüstung knapp über dem Heizkörper, Höhe bis 30 cm unter die Decke."""
    raum = v.layout.raum
    if raum.fenster or not v.heizkoerper_info:
        return None
    grau = rgb.astype(np.float32).mean(axis=2) if rgb.ndim == 3 else rgb.astype(np.float32)
    beste = None
    for wand, von, bis, hk_oben, (x1, y1, x2, y2) in v.heizkoerper_info:
        x1, y1, x2, y2 = (int(round(c)) for c in (x1, y1, x2, y2))
        hb, w = max(y2 - y1, 5), max(x2 - x1, 5)
        o, u = max(0, y1 - 3 * hb), y1 - 2
        if u - o < 5:
            continue
        ueber = grau[o:u, x1:x2]
        daneben = np.concatenate([grau[o:u, max(0, x1 - w):x1].ravel(), grau[o:u, x2:x2 + w].ravel()])
        if ueber.size < 50 or daneben.size < 50:
            continue
        anteil = float(np.mean(ueber > np.percentile(daneben, 90)))
        if anteil < FENSTER_HELL_ANTEIL or (beste and anteil <= beste[0]):
            continue
        L = raum.wandlaenge(wand)
        breite = min(max(bis - von, 0.8), L)
        start = float(np.clip((von + bis) / 2 - breite / 2, 0.0, max(L - breite, 0.0)))
        brue = float(np.clip(hk_oben + 0.1, 0.6, 1.1))
        h_f = float(np.clip(raum.hoehe - 0.3 - brue, 0.8, 1.6))
        beste = (anteil, Oeffnung("fenster", wand, round(start, 2), round(breite, 2),
                                  bruestung=round(brue, 2), hoehe=round(h_f, 2)))
    if beste is None:
        return None
    f = beste[1]
    raum.oeffnungen.append(f)
    v.hinweise = [h for h in v.hinweise if not h.startswith("Kein Fenster erkannt")]
    v.hinweise.append(f"Fenster über dem Heizkörper angenommen (Wand „{f.wand}“, ca. {f.breite:.1f} m breit): "
                      "die Erkennung hat es nicht gefunden, aber dort ist es hell (Tageslicht).")
    return f


def _ergaenzungen_kuerzen(lay: Layout) -> None:
    """Ein verdecktes Maß wird auf das übliche ergänzt – aber nicht in ein anderes, gemessenes Möbel hinein. Sonst
    müsste _aufraeumen eins davon verschieben, obwohl beide richtig gemessen waren."""
    for m in lay.moebel:
        sb = getattr(m, "sichtbar_bereich", None)
        if not sb:
            continue
        achse, lo, hi = sb
        for o in lay.moebel:
            if o is m or o.ist_wandobjekt or o.ist_deckenobjekt or not _ueberlappt(m.rechteck, o.rechteck):
                continue
            von, bis = m.rechteck[achse], m.rechteck[achse + 2]
            o_von, o_bis = o.rechteck[achse], o.rechteck[achse + 2]
            if o_bis <= lo + 0.1:
                von = max(von, o_bis + 0.01)
            elif o_von >= hi - 0.1:
                bis = min(bis, o_von - 0.01)
            else:
                continue
            real = masse(m.typ)
            fehlt = real.breite.klein - (bis - von) if real is not None else 0.0
            if fehlt > 0:                     # kürzer gibt es das nicht: dann geht es auf der freien Seite weiter
                if o_bis <= lo + 0.1:
                    bis = min(bis + fehlt, lay.raum.breite if achse == 0 else lay.raum.tiefe)
                else:
                    von = max(von - fehlt, 0.0)
            m.breite = round(bis - von, 2)
            if achse == 0:
                m.x = (von + bis) / 2
            else:
                m.y = (von + bis) / 2


KNAPP_UEBERLAPPT = 0.1     # m – kleinere Überlappungen sind Messfehler


def _aufraeumen(lay: Layout, runden: int = 12) -> None:
    """Messrauschen ausgleichen: Möbel in den Raum schieben, kleine Überlappungen auflösen."""
    raum = lay.raum
    from .modell import FLACH
    boden = [m for m in lay.moebel if not m.ist_wandobjekt and m.typ not in FLACH]

    def klemmen(m):
        dx, dy = m.ausdehnung
        m.x = min(max(m.x, dx / 2 + 0.005), raum.breite - dx / 2 - 0.005)
        m.y = min(max(m.y, dy / 2 + 0.005), raum.tiefe - dy / 2 - 0.005)

    for _ in range(runden):
        bewegt = False
        for m in boden:
            klemmen(m)
        for i, a in enumerate(boden):
            for b in boden[i + 1:]:
                ax1, ay1, ax2, ay2 = a.rechteck
                bx1, by1, bx2, by2 = b.rechteck
                ox = min(ax2, bx2) - max(ax1, bx1)
                oy = min(ay2, by2) - max(ay1, by1)
                if ox <= 0.001 or oy <= 0.001:
                    continue
                # das kleinere Möbel weicht aus: in die Richtung mit dem kürzesten Weg, die im Raum bleibt
                # (früher nur entlang der kürzeren Überlappung – an der Wand schob es das Möbel hinaus, die
                # Klemme zurück, und es blieb überlappt: Nachttisch im Bett)
                klein, gross = (a, b) if a.breite * a.tiefe < b.breite * b.tiefe else (b, a)
                kx1, ky1, kx2, ky2 = klein.rechteck
                gx1, gy1, gx2, gy2 = gross.rechteck
                wege = [(gx2 - kx1 + 0.01, 0.0), (gx1 - kx2 - 0.01, 0.0), (0.0, gy2 - ky1 + 0.01), (0.0, gy1 - ky2 - 0.01)]
                passt = [(dx, dy) for dx, dy in wege
                         if kx1 + dx >= -0.005 and kx2 + dx <= raum.breite + 0.005
                         and ky1 + dy >= -0.005 and ky2 + dy <= raum.tiefe + 0.005]
                dx, dy = min(passt or wege, key=lambda w: abs(w[0]) + abs(w[1]))
                knapp = min(ox, oy)
                if knapp <= KNAPP_UEBERLAPPT and abs(dx) + abs(dy) > 2 * knapp + 0.05:
                    # 1–10 cm Messfehler: ein bisschen kürzen statt das Möbel quer durch den Raum zu schieben
                    # (synthetischer Raum „Kleines Zimmer“: der Schrank sprang wegen 5 mm um 1,6 m)
                    achse = 0 if ox <= oy else 1
                    klein_mitte, gross_mitte = (klein.x, gross.x) if achse == 0 else (klein.y, gross.y)
                    quer = (klein.rot % 180 == 0) == (achse == 0)          # breite liegt entlang dieser Achse
                    if quer:
                        klein.breite = round(klein.breite - knapp - 0.01, 3)
                    else:
                        klein.tiefe = round(klein.tiefe - knapp - 0.01, 3)
                    weg = -(knapp + 0.01) / 2 if klein_mitte < gross_mitte else (knapp + 0.01) / 2
                    klein.x, klein.y = klein.x + (weg if achse == 0 else 0.0), klein.y + (weg if achse == 1 else 0.0)
                    bewegt = True
                    continue
                klein.x += dx
                klein.y += dy
                bewegt = True
        if not bewegt:
            break
    for m in lay.moebel:
        if not m.ist_wandobjekt:
            klemmen(m)
        m.x, m.y = round(m.x, 3), round(m.y, 3)


# ====================================================================== Alles in einem
def kamera_mit_bildwinkel(kam: Kamera, fov_grad: float) -> Kamera:
    """Gleiche Kamera, anderer horizontaler Bildwinkel (bezogen auf die lange Bildseite)."""
    lang = max(kam.breite, kam.hoehe)
    f = (lang / 2) / math.tan(math.radians(fov_grad) / 2)
    return Kamera(f, f, kam.cx, kam.cy, kam.breite, kam.hoehe)


def bildwinkel_aus_massen(rgb_form: tuple[int, int], tiefe: np.ndarray, kam: Kamera, erkennungen: list,
                          breite: float, raumtiefe: float, **vermesse_kw) -> tuple[float, Kamera, "Vermessung"]:
    """Fotos ohne Kameradaten (z. B. per Messenger verschickt) haben keinen bekannten Bildwinkel. Ein falscher
    Winkel verzerrt das Verhältnis Breite : Tiefe. Kennt man beide Raummaße, wird der Winkel gesucht, bei dem das
    vermessene Verhältnis am besten passt. Die Tiefenkarte bleibt dieselbe – nur die Geometrie wird neu gerechnet.
    Rückgabe: (Winkel in Grad, Kamera, Vermessung)."""
    ziel = math.log(breite / raumtiefe)

    def fehler(fov):
        k = kamera_mit_bildwinkel(kam, fov)
        try:
            v = vermesse(rgb_form, tiefe, k, erkennungen, **vermesse_kw)
        except Exception:
            return float("inf"), k, None
        quer, laengs = foto_masse(v)
        if quer <= 0 or laengs <= 0:
            return float("inf"), k, v
        return abs(math.log(quer / laengs) - ziel), k, v

    kandidaten = {fov: fehler(fov) for fov in range(45, 125, 5)}
    bester = min(kandidaten, key=lambda w: kandidaten[w][0])
    for fov in range(bester - 4, bester + 5):                  # fein nachsuchen
        if 40 <= fov <= 130 and fov not in kandidaten:
            kandidaten[fov] = fehler(fov)
    bester = min(kandidaten, key=lambda w: kandidaten[w][0])
    _, k, v = kandidaten[bester]
    return float(bester), k, v


def blickt_entlang_x(v: "Vermessung") -> bool:
    """Schaut die Kamera eher entlang der x-Achse des Grundrisses? Dann ist die „Breite im Foto“ (links → rechts)
    die y-Ausdehnung des Raums (raum.tiefe) – die Raumachsen richten sich nach den Wänden, nicht nach der Kamera."""
    return abs(v.kamera_blick[0]) > abs(v.kamera_blick[1])


def foto_masse(v: "Vermessung") -> tuple[float, float]:
    """(Breite im Foto = quer zur Blickrichtung, Tiefe im Foto = entlang der Blickrichtung) in Metern."""
    r = v.layout.raum
    return (r.tiefe, r.breite) if blickt_entlang_x(v) else (r.breite, r.tiefe)


MOEBELHOEHEN_AB = 4                # so viele Möbel müssen dasselbe sagen, bevor ihre Höhen den Maßstab bewegen
MOEBELHOEHEN_GEWICHT = 3.0
MOEBELHOEHEN_STREUUNG = 1.35       # größtes/kleinstes Verhältnis der mittleren Hälfte: mehr = sie widersprechen sich


def moebelhoehen_stimme(v: "Vermessung") -> Optional[tuple[str, float, float]]:
    """Sind ALLE Möbel zugleich zu niedrig (Tisch 60, Bett 38, Nachttisch 32 cm), ist nicht jedes Möbel seltsam, sondern
    der Maßstab falsch. Stimme (Quelle, Faktor auf die rohe Tiefe, Gewicht) oder None."""
    q = []
    for name in v.quelle:
        m = next((x for x in v.layout.moebel if x.name == name), None)
        n = masse(m.typ) if m is not None and m.typ in MIT_FLAECHE and not m.angeschnitten else None
        if n is not None:
            q.append(m.hoehe / n.hoehe.typisch)
    if len(q) < MOEBELHOEHEN_AB:
        return None
    a, mitte, b = np.percentile(q, [25, 50, 75])
    if b / a > MOEBELHOEHEN_STREUUNG or not 0.75 < mitte < 1.35:
        return None
    return "Möbelhöhen", float(v.skalierung / mitte), MOEBELHOEHEN_GEWICHT


def flaeche_pruefen(v: "Vermessung", rgb_form, tiefe, kam, erk, raumtyp, kamera_in_ecke, foto_von_tuer,
                    randobjekte_fest, geeicht: bool = False) -> "Vermessung":
    """Plausibilität der Grundfläche: Ein Schlafzimmer mit 40 m² ist selten – viel häufiger ist der Maßstab der
    Tiefenschätzung falsch (leerer Raum, Weitwinkel). Liegt die Fläche deutlich über dem Üblichen für den Raumtyp,
    kommt eine weitere Stimme dazu, und die Vermessung wird mit allen Stimmen neu gerechnet."""
    grenze = FLAECHE_UEBLICH_MAX.get(raumtyp)
    flaeche = v.layout.raum.breite * v.layout.raum.tiefe
    if not grenze or flaeche <= grenze * 1.1:
        return v
    f_abs = v.skalierung * math.sqrt(grenze / flaeche)          # bezogen auf die rohe Tiefenkarte
    v2 = vermesse(rgb_form, tiefe, kam, erk, raumtyp, kamera_in_ecke, foto_von_tuer,
                  randobjekte_fest=randobjekte_fest, zusatz_stimmen=[("Fläche", f_abs, GEWICHT["flaeche"])],
                  luecken_spaeter=True, geeicht=geeicht)
    v2.hinweise.insert(0, f"Gemessene Fläche {flaeche:.0f} m² ist für den Raumtyp ungewöhnlich groß "
                          f"(üblich bis ca. {grenze:.0f} m²) – Maßstab mit allen Bezugsgrößen neu bestimmt. "
                          "Kennst du eine Wandlänge, trag sie ein, das ist genauer.")
    return v2


def zimmer_aus_foto(pfad: str, raumtyp: str = "auto", yolo_modell: Optional[str] = None,
                    conf: float = 0.2, kamera_in_ecke: bool = True, foto_von_tuer: bool = False,
                    fov_grad: Optional[float] = None, bekannte_breite: Optional[float] = None,
                    bekannte_tiefe: Optional[float] = None,
                    randobjekte_fest: bool = True,
                    korrekturen: Optional[dict] = None) -> tuple[Vermessung, list[Erkennung], np.ndarray]:
    """Foto → YOLO-Erkennung + Tiefenschätzung → Vermessung.

    korrekturen: von Hand berichtigte Möbel {box_schluessel: Typ | "weg"} (siehe foto.korrekturen_anwenden).

    bekannte_breite / bekannte_tiefe (optional): Wenn du EINE Länge kennst (z. B. die Raumbreite),
    wird der Maßstab daran ausgerichtet – das verbessert die Genauigkeit deutlich. Kennst du BEIDE, wird
    außerdem der Bildwinkel daraus geschätzt (wichtig bei Fotos ohne Kameradaten, z. B. aus Messengern).
    """
    # Die Modelle (und ihre Zwischenergebnisse) gibt es nur einmal: zwei Fotos nacheinander, nie durcheinander
    with _EIN_FOTO:
        return _zimmer_aus_foto(pfad, raumtyp, yolo_modell, conf, kamera_in_ecke, foto_von_tuer, fov_grad,
                                bekannte_breite, bekannte_tiefe, randobjekte_fest, korrekturen)


_EIN_FOTO = threading.RLock()


def _zimmer_aus_foto(pfad, raumtyp, yolo_modell, conf, kamera_in_ecke, foto_von_tuer, fov_grad, bekannte_breite,
                     bekannte_tiefe, randobjekte_fest, korrekturen) -> tuple[Vermessung, list[Erkennung], np.ndarray]:
    from . import foto as foto_modul
    # gedrehtes (EXIF-korrigiertes) Bild für YOLO, damit Masken und Tiefe zusammenpassen
    kam, rgb = kamera_aus_foto(pfad, fov_grad)
    with foto_modul.bilddatei(rgb) as tmp:
        return _auswerten(tmp, rgb, pfad, kam, raumtyp, yolo_modell, conf, kamera_in_ecke, foto_von_tuer, fov_grad,
                          bekannte_breite, bekannte_tiefe, randobjekte_fest, korrekturen)


def _auswerten(tmp, rgb, pfad, kam, raumtyp, yolo_modell, conf, kamera_in_ecke, foto_von_tuer, fov_grad,
               bekannte_breite, bekannte_tiefe, randobjekte_fest, korrekturen):
    from . import tempo
    uhr = tempo.Stoppuhr()
    with uhr("Geometrie"):          # Rest (Bildwinkel-Suche, Maßstab, Raumform …) – die Modelle ziehen ihre Zeit ab
        v, erk, tiefe = _auswerten_mit_uhr(uhr, tmp, rgb, pfad, kam, raumtyp, yolo_modell, conf, kamera_in_ecke,
                                           foto_von_tuer, fov_grad, bekannte_breite, bekannte_tiefe,
                                           randobjekte_fest, korrekturen)
    modelle_zeit = sum(z for k, z in uhr.zeiten.items() if k != "Geometrie")
    uhr.zeiten["Geometrie"] = max(0.0, uhr.zeiten["Geometrie"] - modelle_zeit)
    zeiten = uhr.text()
    print(f"⏱ Foto ausgewertet in {zeiten}  [{rgb.shape[1]}×{rgb.shape[0]} Pixel]", flush=True)
    if v.protokoll is not None and hasattr(v.protokoll, "modelle"):
        v.protokoll.modelle["Rechenzeit"] = f"ok: {zeiten}, Bild {rgb.shape[1]}×{rgb.shape[0]}"
    return v, erk, tiefe


@dataclass
class KIBefund:
    """Was die Modelle im Foto gesehen haben – hängt nur vom Foto ab, nicht von Raumtyp, Maßen, Tür oder Korrekturen."""
    kam: "Kamera"
    erk: list
    lab: Optional[np.ndarray]
    tiefe: np.ndarray
    modelle: dict
    knapp: list


KI_SPEICHER = 4                         # Fotos – je Foto etwa 20 MB (Tiefenkarte, Flächenkarte)
_KI: "OrderedDict[tuple, KIBefund]" = OrderedDict()


def _foto_kennung(pfad: str) -> str:
    with open(pfad, "rb") as f:
        return hashlib.sha1(f.read()).hexdigest()


def ki_schluessel(pfad: str, yolo_modell: Optional[str] = None, conf: float = 0.2, fov_grad: Optional[float] = None) -> tuple:
    """Gleicher Schlüssel = gleiches Ergebnis der Modelle. Der Inhalt des Fotos zählt, nicht der Dateiname."""
    from . import foto as foto_modul, segment, tempo
    return (_foto_kennung(pfad), tempo.modus(), tiefenmodell(), yolo_modell, conf, fov_grad,
            foto_modul.erkenne, segment.segmentiere, schaetze_tiefe)          # (Tests tauschen die Modelle aus)


def ki_bekannt(pfad: str) -> bool:
    """Wurde dieses Foto schon analysiert? Dann braucht eine Änderung an Tür, Raumtyp oder Maßen keine Modelle mehr."""
    try:
        return ki_schluessel(pfad) in _KI
    except OSError:
        return False


def _ki_auswerten(uhr, tmp, rgb, pfad, kam, yolo_modell, conf, fov_grad) -> KIBefund:
    """Alle Modelle einmal über das Foto laufen lassen – oder das gemerkte Ergebnis nehmen (als Kopie: die Vermessung trägt
    in die Erkennungen ein, was sie verworfen hat)."""
    schluessel = ki_schluessel(pfad, yolo_modell, conf, fov_grad)
    if schluessel in _KI:
        _KI.move_to_end(schluessel)
        b = _KI[schluessel]
        modelle = dict(b.modelle, **{"Zwischenspeicher": "ok: Foto war schon analysiert, Modelle nicht neu gerechnet"})
        return KIBefund(copy.copy(b.kam), copy.deepcopy(b.erk), b.lab, b.tiefe, modelle, list(b.knapp))
    from . import foto as foto_modul
    from . import tempo
    from .foto import erkenne
    from . import segment
    modelle: dict[str, str] = {}
    with uhr("YOLOE"):
        erk, _ = erkenne(tmp, yolo_modell, conf) if yolo_modell else erkenne(tmp, conf=conf)
    knapp = list(foto_modul.KNAPP_VERPASST)
    modelle["Möbel (YOLOE)"] = foto_modul.modell_status(yolo_modell)
    # Zweites Modell: SegFormer (ADE20K) findet helle Fenster, Schränke am Bildrand, Sessel – was YOLOE übersieht
    with uhr("SegFormer"):
        lab = segment.segmentiere(rgb)
    modelle["Fläche (SegFormer)"] = "ok" if lab is not None else f"AUSFALL: {segment.letzter_fehler or 'unbekannt'}"
    if lab is not None:
        erk = list(erk) + segment.moebel_aus_segmentierung(lab, erk, segment._sicherheit)
    if not yolo_modell and not tempo.wert("aufraeumen"):
        modelle["Aufräumen (LaMa)"] = "ok: übersprungen (Schnell-Modus)"
    elif not yolo_modell:                    # volles Zimmer: Kram wegrechnen, verdeckte Möbel dazunehmen
        with uhr("Aufräumen (LaMa + YOLOE)"):
            erk = list(erk) + foto_modul.aufgeraeumt_erkennen(tmp, erk, conf, modelle)
    erk = segment.einbauschraenke(list(erk))
    if lab is not None:
        erk = list(erk) + segment.erkennungen_aus_segmentierung(lab, erk, tueren=segment.TUEREN_UEBERNEHMEN)
    with uhr("Tiefe"):
        tiefe = schaetze_tiefe(rgb, kam=kam)
    modelle["Tiefe"] = kam.tiefe_status or "ok"
    if not any(m.startswith("AUSFALL") for m in modelle.values()):       # ein Ausfall (kein Internet …) wird neu versucht
        _KI[schluessel] = KIBefund(copy.copy(kam), copy.deepcopy(list(erk)), lab, tiefe, dict(modelle), list(knapp))
        while len(_KI) > KI_SPEICHER:
            _KI.popitem(last=False)
    return KIBefund(kam, list(erk), lab, tiefe, modelle, knapp)


def _auswerten_mit_uhr(uhr, tmp, rgb, pfad, kam, raumtyp, yolo_modell, conf, kamera_in_ecke, foto_von_tuer,
                       fov_grad, bekannte_breite, bekannte_tiefe, randobjekte_fest, korrekturen):
    b = _ki_auswerten(uhr, tmp, rgb, pfad, kam, yolo_modell, conf, fov_grad)
    kam, erk, lab, tiefe, modelle, knapp = b.kam, b.erk, b.lab, b.tiefe, b.modelle, b.knapp
    if korrekturen:
        from .foto import korrekturen_anwenden
        erk = korrekturen_anwenden(erk, korrekturen)
    if raumtyp in (None, "", "auto"):
        from .foto import raumtyp_erkennen
        raumtyp = raumtyp_erkennen(erk)
    winkel_hinweis = None
    if kam.geschaetzt and not (bekannte_breite and bekannte_tiefe):
        winkel = kam.geschaetzt                  # MoGe-2 sieht den Bildwinkel im Foto: typisch 3° daneben, 70° geraten: 13°
        kam = kamera_mit_bildwinkel(kam, winkel)
        winkel_hinweis = f"Bildwinkel aus dem Foto geschätzt: {winkel:.0f}° (Foto ohne Kameradaten)."
    elif not kam.bildwinkel_bekannt and not (bekannte_breite and bekannte_tiefe):
        # Foto ohne Kameradaten (z. B. über die App oder einen Messenger): Bildwinkel so wählen, dass die Wände
        # rechtwinklig zueinander stehen. Ein falscher Winkel verzerrt Raumform UND Raumgröße stark.
        from .raumform import bildwinkel_aus_rechtem_winkel
        gefunden = bildwinkel_aus_rechtem_winkel(rgb.shape[:2], tiefe, kam, erk, raumtyp=raumtyp,
                                                 kamera_in_ecke=kamera_in_ecke, foto_von_tuer=foto_von_tuer,
                                                 randobjekte_fest=randobjekte_fest)
        if gefunden is not None:
            winkel, kam = gefunden
            winkel_hinweis = (f"Bildwinkel aus den rechtwinkligen Wänden bestimmt: {winkel:.0f}° "
                              "(Foto ohne Kameradaten, vorher angenommen: 70°).")
    if bekannte_breite and bekannte_tiefe and fov_grad is None:
        # beide Maße bekannt: Bildwinkel so wählen, dass das Verhältnis Breite : Tiefe stimmt
        winkel, kam, v = bildwinkel_aus_massen(rgb.shape[:2], tiefe, kam, erk, bekannte_breite, bekannte_tiefe,
                                               raumtyp=raumtyp, kamera_in_ecke=kamera_in_ecke,
                                               foto_von_tuer=foto_von_tuer, randobjekte_fest=randobjekte_fest)
        winkel_hinweis = f"Bildwinkel aus deinen Raummaßen geschätzt: {winkel:.0f}° (Foto ohne Kameradaten)."
    else:
        v = vermesse(rgb.shape[:2], tiefe, kam, erk, raumtyp, kamera_in_ecke, foto_von_tuer,
                     randobjekte_fest=randobjekte_fest, luecken_spaeter=True, geeicht=True)
    if not bekannte_breite and not bekannte_tiefe:
        stimme = moebelhoehen_stimme(v)
        if stimme is not None:
            v = vermesse(rgb.shape[:2], tiefe, kam, erk, raumtyp, kamera_in_ecke, foto_von_tuer, geeicht=True,
                         randobjekte_fest=randobjekte_fest, zusatz_stimmen=[stimme], luecken_spaeter=True)
        v = flaeche_pruefen(v, rgb.shape[:2], tiefe, kam, erk, raumtyp, kamera_in_ecke, foto_von_tuer,
                            randobjekte_fest, geeicht=True)
    skala = boden_skala_aus_massen(v, bekannte_breite, bekannte_tiefe)
    if skala is not None:
        # gleiche Vermessung, nur der Grundriss wird auf die bekannten Maße gestreckt (Höhen bleiben)
        v = vermesse(rgb.shape[:2], tiefe, kam, erk, raumtyp, kamera_in_ecke, foto_von_tuer,
                     randobjekte_fest=randobjekte_fest, boden_skala=skala, luecken_spaeter=True, geeicht=True)
        f = float(np.sqrt(skala[0] * skala[1]))
        v.skalierung *= f
        if abs(skala[0] - skala[1]) < 0.01:
            v.hinweise.insert(0, f"Maßstab an deiner bekannten Länge ausgerichtet (Faktor {f:.2f}).")
        else:
            v.hinweise.insert(0, f"Grundriss an deine Raummaße angepasst (Faktoren {skala[0]:.2f} / {skala[1]:.2f}).")
    if winkel_hinweis:
        v.hinweise.insert(0, winkel_hinweis)
    fenster_ueber_heizkoerper(v, rgb)
    if lab is not None:                                  # Raumform: Erker, Nischen, schräge Wände
        from .raumform import umriss_eintragen
        umriss_eintragen(v, lab)
    v.hinweise += luecken_schliessen(v)      # Möbel vor verdeckter Lücke an die Wand (Perspektive)
    v.hinweise += tuer_neben_moebel(v)       # wo heute ein Möbel steht, ist keine Tür
    if foto_von_tuer:                        # Möbel bleiben im Zimmer: Dann muss es für sie groß genug sein
        from .raumgroesse import raum_pruefen
        v.hinweise += raum_pruefen(v, bool(bekannte_breite), bool(bekannte_tiefe))
    fenster_annehmen(v)                      # kein Fenster gefunden: das Übliche annehmen (und in der App fragen)
    himmelsrichtung_setzen(v, pfad)          # Kompass aus dem Foto, falls das Handy ihn gespeichert hat
    from .diagnose import protokoll_erstellen
    v.protokoll = protokoll_erstellen(v, erk, modelle, knapp)
    return v, erk, tiefe


def boden_skala_aus_massen(v: "Vermessung", bekannte_breite: Optional[float],
                           bekannte_tiefe: Optional[float]) -> Optional[tuple[float, float]]:
    """Streckfaktoren (x-Achse, y-Achse des Grundrisses), damit der vermessene Raum die bekannten Maße hat.
    bekannte_breite = links → rechts im Foto, bekannte_tiefe = von der Kamera zur hinteren Wand.
    Nur ein Maß bekannt: gleicher Faktor für beide Achsen."""
    quer, laengs = foto_masse(v)
    f_quer = bekannte_breite / quer if bekannte_breite and quer > 0 else None
    f_laengs = bekannte_tiefe / laengs if bekannte_tiefe and laengs > 0 else None
    if f_quer is None and f_laengs is None:
        return None
    f_quer = f_quer or f_laengs
    f_laengs = f_laengs or f_quer
    return (f_laengs, f_quer) if blickt_entlang_x(v) else (f_quer, f_laengs)


# ====================================================================== Ausgabe
def als_python_code(lay: Layout) -> str:
    r = lay.raum
    z = ["raum = Raum(", f'    name="{r.name}", breite={r.breite}, tiefe={r.tiefe}, hoehe={r.hoehe},',
         f'    raumtyp="{r.raumtyp}", nord_wand={r.nord_wand!r},   # Wand nach Norden (None = unbekannt)', "    oeffnungen=["]
    for o in r.oeffnungen:
        extra = f", bruestung={o.bruestung}" if o.ist_fenster else ""
        z.append(f'        Oeffnung("{o.typ}", wand="{o.wand}", von={o.von}, breite={o.breite}{extra}),')
    z += ["    ],", ")", "moebel = ["]
    for m in lay.moebel:
        extra = ", rund=True" if m.rund else ""
        z.append(f'    Moebel("{m.typ}", breite={m.breite}, tiefe={m.tiefe}, hoehe={m.hoehe}, name="{m.name}", '
                 f'x={m.x}, y={m.y}, rot={m.rot}{extra}),')
    z.append("]")
    return "\n".join(z)


def zeichne_vermessung(v: Vermessung, datei: Optional[str] = None, zeigen: bool = True, titel: str = ""):
    """Grundriss + Kontrollpunkte (grau = Wände, hellgrün = Boden) + Kamerastandort."""
    import matplotlib.pyplot as plt
    from .visualisierung import zeichne
    raum = v.layout.raum
    fig, ax = plt.subplots(figsize=(6.5, 6.5 * raum.tiefe / max(raum.breite, 0.1) + 0.6))
    if v.bodenpunkte is not None and len(v.bodenpunkte):
        bp = v.bodenpunkte[:: max(1, len(v.bodenpunkte) // 4000)]
        ax.scatter(bp[:, 0], bp[:, 1], s=1, c="#a7c957", alpha=0.25, zorder=0)
    if v.wandpunkte is not None and len(v.wandpunkte):
        wp = v.wandpunkte[:: max(1, len(v.wandpunkte) // 4000)]
        ax.scatter(wp[:, 0], wp[:, 1], s=1, c="#6c757d", alpha=0.35, zorder=0)
    zeichne(v.layout, titel or f"Aus Foto vermessen: {raum.breite:.2f} × {raum.tiefe:.2f} m", ax=ax, chi=False)
    kx, ky = v.kamera_pos
    ax.plot(kx, ky, marker="^", ms=11, color="#e63946", zorder=5)
    ax.annotate("", xy=(kx + v.kamera_blick[0] * 0.6, ky + v.kamera_blick[1] * 0.6), xytext=(kx, ky),
                arrowprops=dict(arrowstyle="->", color="#e63946", lw=2), zorder=5)
    ax.text(kx, ky - 0.18, "Kamera", color="#e63946", fontsize=7, ha="center")
    for w in v.geschaetzte_waende:
        pos = {"unten": (raum.breite / 2, 0.08), "oben": (raum.breite / 2, raum.tiefe - 0.08),
               "links": (0.08, raum.tiefe / 2), "rechts": (raum.breite - 0.08, raum.tiefe / 2)}[w]
        ax.text(*pos, "geschätzt", fontsize=7, color="#e76f51", ha="center", va="center",
                rotation=90 if w in ("links", "rechts") else 0)
    fig.tight_layout()
    if datei:
        fig.savefig(datei, dpi=140)
    if zeigen:
        plt.show()
    else:
        plt.close(fig)


def schreibe_mein_zimmer(v: Vermessung, pfad: str = "mein_zimmer.py", profil: Optional[dict] = None) -> None:
    """Schreibt das Vermessungsergebnis als mein_zimmer.py – danach laufen main.py / lernen.py wie gewohnt."""
    lay = v.fuer_optimierer()          # gleiche Positionen, Nachttische hängen am Bett
    r = lay.raum
    z = ['"""Automatisch aus einem Foto vermessen (fengshui/foto3d.py). Werte bei Bedarf korrigieren."""',
         "from fengshui.modell import Balken, Bewohner, Layout, Moebel, Oeffnung, Raum, Schraege", "", "",
         "def erstelle_layout() -> Layout:", "    raum = Raum(",
         f'        name="{r.name}", breite={r.breite}, tiefe={r.tiefe}, hoehe={r.hoehe},',
         f'        raumtyp="{r.raumtyp}",', "        nord_wand=None,   # optional: welche Wand zeigt nach Norden?",
         "        oeffnungen=["]
    for o in r.oeffnungen:
        extra = f", bruestung={o.bruestung}" if o.ist_fenster else ""
        z.append(f'            Oeffnung("{o.typ}", wand="{o.wand}", von={o.von}, breite={o.breite}{extra}),')
    z += ["        ],", "    )", "    moebel = ["]
    for m in lay.moebel:
        extra = ", rund=True" if m.rund else ""
        if m.gehoert_zu:
            extra += f', gehoert_zu="{m.gehoert_zu}", seite="{m.seite}"'
            if m.abstand != 0.02:
                extra += f", abstand={m.abstand}"
        z.append(f'        Moebel("{m.typ}", breite={m.breite}, tiefe={m.tiefe}, hoehe={m.hoehe}, '
                 f'name="{m.name}", x={m.x}, y={m.y}, rot={m.rot}{extra}),')
    z += ["    ]", "    bewohner = Bewohner(paar=False, sucht_partner=False, viele_bildschirme=False,",
          "                        arbeit_wichtiger_als_schlaf=False, pflanzen_sind_freunde=False)",
          "    return Layout(raum, moebel, bewohner)", "", "",
          f"PROFIL = {repr(profil or {})}", ""]
    with open(pfad, "w", encoding="utf-8") as f:
        f.write("\n".join(z))


# ====================================================================== Himmelsrichtung
# Feng Shui braucht die Himmelsrichtung (welche Wand nach Norden zeigt). Handys speichern beim Fotografieren die
# Kompassrichtung der Kamera im Foto (EXIF „GPSImgDirection“), wenn die Kamera Zugriff auf den Standort hat.
# Sonst kann man sie in der App angeben (Kompass-App: wohin zeigt das Handy beim Foto?).
BLICKRICHTUNGEN = {"Norden": 0.0, "Nordosten": 45.0, "Osten": 90.0, "Südosten": 135.0, "Süden": 180.0,
                   "Südwesten": 225.0, "Westen": 270.0, "Nordwesten": 315.0}
_WAND_NORMALE_AUSSEN = {"oben": (0.0, 1.0), "unten": (0.0, -1.0), "rechts": (1.0, 0.0), "links": (-1.0, 0.0)}


def kompass_aus_foto(pfad: str) -> Optional[float]:
    """Kompassrichtung der Kamera beim Foto in Grad (0 = Norden, 90 = Osten) aus den EXIF-Daten, sonst None."""
    try:
        from PIL import Image
        gps = Image.open(pfad).getexif().get_ifd(0x8825)
        wert = gps.get(17)                                  # GPSImgDirection
        if wert is None:
            return None
        grad = float(wert[0]) / float(wert[1]) if isinstance(wert, tuple) else float(wert)
        return grad % 360.0
    except Exception:
        return None


def nord_wand_aus_blick(blick, kompass_grad: float) -> str:
    """Welche Wand zeigt nach Norden? blick = Blickrichtung der Kamera im Grundriss (x rechts, y oben),
    kompass_grad = Richtung, in die die Kamera zeigte (im Uhrzeigersinn ab Norden)."""
    w = math.radians(kompass_grad)
    bx, by = blick
    # Norden = Blickrichtung um kompass_grad GEGEN den Uhrzeigersinn gedreht
    nx, ny = bx * math.cos(w) - by * math.sin(w), bx * math.sin(w) + by * math.cos(w)
    return max(_WAND_NORMALE_AUSSEN, key=lambda k: nx * _WAND_NORMALE_AUSSEN[k][0] + ny * _WAND_NORMALE_AUSSEN[k][1])


def himmelsrichtung_setzen(v: "Vermessung", foto: Optional[str] = None, blickrichtung: Optional[str] = None) -> Optional[str]:
    """Setzt raum.nord_wand aus der Angabe in der App (hat Vorrang) oder aus dem Foto. Gibt die Nordwand zurück."""
    grad, quelle = None, ""
    if blickrichtung in BLICKRICHTUNGEN:
        grad, quelle = BLICKRICHTUNGEN[blickrichtung], f"deiner Angabe (Blick nach {blickrichtung})"
    elif foto:
        grad = kompass_aus_foto(foto)
        quelle = f"dem Kompass im Foto ({grad:.0f}°)" if grad is not None else ""
    if grad is None:
        return None
    wand = nord_wand_aus_blick(v.kamera_blick, grad)
    v.layout.raum.nord_wand = wand
    text = f"Himmelsrichtung aus {quelle}: Die Wand „{wand}“ zeigt nach Norden."
    if text not in v.hinweise:
        v.hinweise = [h for h in v.hinweise if not h.startswith("Himmelsrichtung aus")] + [text]
    return wand


# ====================================================================== Möbel an die Wand (Perspektive)
# Aus einem Foto erscheinen Möbel oft 0,5–1 m vor der Wand: Die Tiefenschätzung misst die Möbelfront, die Wand
# dahinter ist verdeckt. Menschenverstand mit Perspektive: Wenn man den Boden zwischen Möbel und Wand im Foto gar
# nicht sehen KANN (er liegt hinter dem Möbel), gibt es keinen Beleg für eine Lücke – das Möbel steht an der Wand.
# Ist der Boden dort sichtbar, bleibt die Lücke (z. B. Bett mit Gang daneben).
AN_WAND_TYPEN = {"bett", "schrank", "kommode", "regal", "schreibtisch", "sofa", "klavier", "tv", "nachttisch",
                 "sideboard", "aquarium", "etagenbett", "konsole"}
LUECKE_MAX = 1.3          # m – größere Abstände werden nicht geschlossen
LUECKE_MIN = 0.06         # m
WAND_BERUEHRT = 0.08      # m – näher an einer Wand = steht dort
VERDECKT_SCHWELLE = 0.6   # so viel vom Boden in der Lücke muss verdeckt sein
LUECKE_MIN_PUNKTE = 6     # so viele Bodenpunkte der Lücke müssen im Bild liegen (sonst: Foto sagt nichts)


def luecken_schliessen(v: "Vermessung") -> list[str]:
    """Schiebt Möbel an die nächste Wand, wenn die Lücke dazwischen im Foto verdeckt ist. Gibt Hinweise zurück.
    Die sicherste Lücke (am stärksten verdeckt) zuerst; Kleines dazwischen (Nachttisch) weicht danach aus."""
    raum = v.layout.raum
    alle = [m for m in v.layout.moebel if not m.ist_wandobjekt and not m.ist_deckenobjekt]
    hinweise = []
    for m in alle:
        if m.typ not in AN_WAND_TYPEN or m.gehoert_zu:
            continue
        x1, y1, x2, y2 = m.rechteck
        if m.typ != "bett" and min(x1, y1, raum.breite - x2, raum.tiefe - y2) <= WAND_BERUEHRT:
            continue                                      # steht schon an einer Wand – nicht seitlich in die Ecke schieben
        kandidaten = []
        for achse in (0, 1):
            x1, y1, x2, y2 = m.rechteck
            L = raum.breite if achse == 0 else raum.tiefe
            lo, hi = (x1, x2) if achse == 0 else (y1, y2)
            seite, luecke = min([("lo", lo), ("hi", L - hi)], key=lambda s: s[1])
            if not (LUECKE_MIN < luecke < LUECKE_MAX):
                continue
            if achse == 0:
                streifen = (0.0, y1, x1, y2) if seite == "lo" else (x2, y1, raum.breite, y2)
            else:
                streifen = (x1, 0.0, x2, y1) if seite == "lo" else (x1, y2, x2, raum.tiefe)
            if any(o is not m and _ueberlappt(streifen, o.rechteck, 0.05) for o in alle):
                continue                                  # dort steht etwas (Nachttisch): die Lücke gibt es wirklich
            anteil, n = v.verdeckt_anteil(streifen)
            if n >= LUECKE_MIN_PUNKTE and anteil >= VERDECKT_SCHWELLE:
                kandidaten.append((anteil, achse, seite, luecke))
            elif n < LUECKE_MIN_PUNKTE and m.typ == "bett" and luecke < BETT_UNSICHTBAR_AN_WAND:
                kandidaten.append((0.5, achse, seite, luecke))   # nicht im Bild: das Übliche annehmen
        for anteil, achse, seite, luecke in sorted(kandidaten, reverse=True):
            x1, y1, x2, y2 = m.rechteck
            if seite == "hi":
                gekuerzt = _wand_heranziehen(v, m, achse, alle)
                if gekuerzt:
                    hinweise.append(gekuerzt)
                    x1, y1, x2, y2 = m.rechteck
                    luecke = (raum.breite - x2) if achse == 0 else (raum.tiefe - y2)
                    if luecke <= LUECKE_MIN:
                        continue
            schub = -luecke if seite == "lo" else luecke
            neu = (x1 + schub, y1, x2 + schub, y2) if achse == 0 else (x1, y1 + schub, x2, y2 + schub)
            if any(o is not m and o.breite * o.tiefe > GROSSES_MOEBEL and _ueberlappt(neu, o.rechteck) for o in alle):
                continue                                  # dazwischen steht ein großes Möbel
            if achse == 0:
                m.x += schub
            else:
                m.y += schub
            hinweise.append(f"{m.name}: {luecke:.2f} m näher an die Wand gerückt – der Boden dazwischen ist im Foto "
                            "verdeckt, eine Lücke ist also nicht zu sehen.")
    if hinweise:
        _aufraeumen(v.layout)                             # Kleines, das jetzt überlappt, weicht aus
        v._sicht = None
        v._hindernis = None
    return hinweise


GROSSES_MOEBEL = 0.6      # m² – kleinere Stücke (Nachttisch, Hocker) weichen aus, statt die Wand zu blockieren
WAND_ANKER_FLAECHE = 1.0  # m² – so große Möbel (Bett, Sofa, Schrank) dürfen die Lage der Wand korrigieren
WAND_MAX_KUERZEN = 1.0    # m – um höchstens so viel wird eine Raumseite gekürzt
BODEN_RAND = 0.05         # m – Abstand der Wand hinter dem letzten sichtbaren Bodenpunkt


def tuer_neben_moebel(v: "Vermessung") -> list[str]:
    """Eine nur ANGENOMMENE Tür (hinter der Kamera) darf nicht dort liegen, wo heute ein Möbel steht: Das Möbel ist im Foto
    zu sehen, die Tür nicht. Sie rückt an derselben Wand zur nächsten freien Stelle – so weit, dass die Kamera noch in der
    Türöffnung steht. (WG-Zimmer Dez. 2026: Die angenommene Tür schlug in die Kommode, darum galt das Zimmer schon
    heute als „nicht machbar“.) Gibt es keine freie Stelle, bleibt die Annahme."""
    from .geometrie import ueberlappung
    from .modell import FLACH
    from .regeln import eingang_zone
    raum = v.layout.raum
    tuer = next((o for o in raum.oeffnungen if o.typ == "tuer" and o.geschaetzt), None)
    if tuer is None:
        return []
    boden = [m for m in v.layout.moebel if not m.ist_wandobjekt and m.typ not in FLACH]

    def im_weg(von: float) -> list:
        probe = Oeffnung("tuer", tuer.wand, von, tuer.breite)
        return [m for m in boden if ueberlappung(eingang_zone(probe, raum), m.rechteck) > 0.01]
    stoert = im_weg(tuer.von)
    if not stoert:
        return []
    kam = v.kamera_pos[0] if tuer.wand in ("unten", "oben") else v.kamera_pos[1]
    bis = raum.wandlaenge(tuer.wand) - tuer.breite
    for k in range(1, int(tuer.breite / 0.05) + 1):
        for von in (round(tuer.von + 0.05 * k, 2), round(tuer.von - 0.05 * k, 2)):
            if 0.0 <= von <= bis and von - 0.1 <= kam <= von + tuer.breite + 0.1 and not im_weg(von):
                alt, tuer.von = tuer.von, von
                return [f"Angenommene Tür um {abs(von - alt) * 100:.0f} cm verschoben – dort steht heute "
                        f"{', '.join(m.name for m in stoert)}."]
    return []


def _wand_heranziehen(v: "Vermessung", m, achse: int, alle) -> Optional[str]:
    """Die Wand hinter einem großen Möbel an das Möbel heranziehen (Raum an dieser Seite kürzer).

    Hintergrund: Wandpunkte über einem Bett/Sofa sieht das Foto streifend; die Tiefenschätzung legt die Wand dann
    oft 0,5–0,9 m zu weit weg (rotes Schlafzimmer: Bett und Kopfende je ~0,7 m „vor“ den Wänden, Raum 4,4 × 4,1 statt
    ~3,8 × 3,4 m). Ist der Boden zwischen Möbel und Wand verdeckt, sagt das Foto nichts über eine Lücke – aber der
    SICHTBARE Boden zeigt, wie weit der Raum mindestens reicht. Die Wand rückt bis an das Möbel bzw. bis hinter den
    letzten sichtbaren Bodenpunkt, je nachdem, was weiter weg ist. Nur für die hintere/rechte Seite (die Seiten an
    der Kamera sind meist geschätzt und hängen am Koordinatenursprung)."""
    raum = v.layout.raum
    if m.breite * m.tiefe < WAND_ANKER_FLAECHE or getattr(raum, "umriss", None):
        return None
    L = raum.breite if achse == 0 else raum.tiefe
    rand = m.rechteck[2] if achse == 0 else m.rechteck[3]
    grenze = rand
    pts = v.bodenpunkte
    if pts is not None and len(pts):
        grenze = max(grenze, float(np.percentile(pts[:, achse], 99.5)) + BODEN_RAND)
    mit = []
    for o in alle:                                   # andere große Möbel bleiben im Raum (kleine weichen aus)
        if o is m or o.breite * o.tiefe < GROSSES_MOEBEL:
            continue
        kante = o.rechteck[2] if achse == 0 else o.rechteck[3]
        front = getattr(o, "gemessene_front", None)
        if front and front[0] == achse and front[1] == 1 and kante > L - WAND_BERUEHRT:
            # Es steht nur DESHALB dort, weil die Wand dort vermutet wurde. Gemessen ist seine Vorderseite: Front +
            # Tiefe des Schranks ist ein zweiter, unabhängiger Beleg für die Lage der Wand.
            tiefe_o = (o.rechteck[2] - o.rechteck[0]) if achse == 0 else (o.rechteck[3] - o.rechteck[1])
            grenze = max(grenze, min(front[2] + tiefe_o, kante))
            mit.append((o, tiefe_o))
        else:
            grenze = max(grenze, kante)
    neu = max(grenze, L - WAND_MAX_KUERZEN, 2.0)
    if neu >= L - 0.1:
        return None
    for o, tiefe_o in mit:
        if achse == 0:
            o.x = neu - tiefe_o / 2
        else:
            o.y = neu - tiefe_o / 2
    for w in (("unten", "oben") if achse == 0 else ("links", "rechts")):     # Fenster und Türen auf den kürzeren Wänden
        for o in raum.oeffnungen:
            if o.wand == w and o.bis > neu:
                o.von = round(max(0.0, min(o.von, neu - o.breite)), 2)
                o.breite = round(min(o.breite, neu - o.von), 2)
    if achse == 0:
        raum.breite = round(neu, 2)
    else:
        raum.tiefe = round(neu, 2)
    v._sicht = None
    v._hindernis = None
    wand = "rechts" if achse == 0 else "oben"
    return (f"Raum an der Wand „{wand}“ {L - neu:.2f} m kürzer als zuerst gemessen: {m.name} steht im Foto dort "
            f"an der Wand (der Boden dahinter ist verdeckt) – die Wand war zu weit weg geschätzt.")


def _ueberlappt(a, b, rand: float = 0.02) -> bool:
    return a[0] < b[2] - rand and b[0] < a[2] - rand and a[1] < b[3] - rand and b[1] < a[3] - rand


# ====================================================================== Fenster annehmen (Menschenverstand)
# Jedes Wohn- und Schlafzimmer hat ein Fenster (Bauvorschrift). Findet das Foto keins (Gegenlicht, unscharf, Fenster
# außerhalb des Bildes), rechnet die App nicht ohne – das würde alle Licht- und Fenster-Regeln abschalten –, sondern
# nimmt das Übliche an und fragt nach: Fenster in der Wand gegenüber (dort, wohin man beim Fotografieren schaut).
FENSTER_LAGEN = {"gegenüber": 0, "links": 90, "hinter mir": 180, "rechts": -90}
FENSTER_KEINS = "kein Fenster"
_RAUM_MIT_FENSTER = {"schlafzimmer", "wohnzimmer", "buero", "kinderzimmer", "kueche", "esszimmer", "auto"}


def wand_in_richtung(blick, drehung_grad: float) -> str:
    """Wand, die in Blickrichtung (gedreht um drehung_grad gegen den Uhrzeigersinn) liegt."""
    w = math.radians(drehung_grad)
    bx, by = blick
    nx, ny = bx * math.cos(w) - by * math.sin(w), bx * math.sin(w) + by * math.cos(w)
    return max(_WAND_NORMALE_AUSSEN, key=lambda k: nx * _WAND_NORMALE_AUSSEN[k][0] + ny * _WAND_NORMALE_AUSSEN[k][1])


def hat_fenster(v: "Vermessung") -> bool:
    return any(o.typ in ("fenster", "balkontuer") and not getattr(o, "angenommen", False)
               for o in v.layout.raum.oeffnungen)


def fenster_annehmen(v: "Vermessung", lage: Optional[str] = None) -> Optional[str]:
    """Setzt ein angenommenes Fenster, wenn keins erkannt wurde. lage = Antwort der Person (siehe FENSTER_LAGEN,
    FENSTER_KEINS); None = Standard „gegenüber“. Gibt den Hinweistext zurück (oder None)."""
    raum = v.layout.raum
    raum.oeffnungen = [o for o in raum.oeffnungen if not getattr(o, "angenommen", False)]
    v.hinweise = [h for h in v.hinweise if not h.startswith("Fenster angenommen")]
    if hat_fenster(v) or lage == FENSTER_KEINS:
        return None
    if lage is None and raum.raumtyp not in _RAUM_MIT_FENSTER:
        return None
    lage = lage if lage in FENSTER_LAGEN else "gegenüber"
    wand = wand_in_richtung(v.kamera_blick, FENSTER_LAGEN[lage])
    L = raum.wandlaenge(wand)
    breite = round(min(1.4, max(0.8, 0.4 * L)), 2)
    belegt = [(o.von, o.bis) for o in raum.oeffnungen if o.wand == wand]
    von = (L - breite) / 2
    for a, b in belegt:                                    # nicht über eine Tür legen
        if von < b and a < von + breite:
            von = b + 0.2 if b + 0.2 + breite <= L else max(0.0, a - 0.2 - breite)
    o = Oeffnung("fenster", wand, round(von, 2), breite, bruestung=0.9, hoehe=1.3)
    o.angenommen = True
    raum.oeffnungen.append(o)
    text = (f"Fenster angenommen ({lage}, Wand „{wand}“): Im Foto war keins zu erkennen – jedes Zimmer hat eins. "
            "Stimmt die Lage nicht, ändere sie oben bei „Wo ist das Fenster?“.")
    v.hinweise.append(text)
    v._sicht = None
    return text
