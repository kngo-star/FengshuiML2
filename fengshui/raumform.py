"""
Raumform aus dem Foto: echte Wandverläufe statt nur Rechteck (Erker, schräge Wände, Nischen, Vorsprünge).

Bisher macht die Vermessung aus jedem Zimmer ein Rechteck. Ein Erker oder eine abgeschrägte Ecke kommt darin nicht
vor. Hier wird die Kante zwischen Boden und Wand gemessen: Für jede Bildspalte liegt der oberste Bodenpixel
(SegFormer, ADE20K: floor/rug) direkt unter der Wand. Der Sehstrahl durch diesen Pixel schneidet die Bodenebene
genau am Wandfuß – das hängt nur von Kamera und Boden ab, nicht von der (an Kanten unscharfen) Tiefenkarte.

Aus diesen Wandfuß-Punkten ergibt sich, wo der Raum über das Rechteck HINAUSgeht (Erker, Ausbuchtung) und wo das
Rechteck Fläche enthält, die gar nicht zum Raum gehört (Nische, Vorsprung, schräge Ecke). Nur deutliche
Abweichungen zählen (≥ 0,5 m² und ≥ 30 cm), damit Messrauschen den Grundriss nicht zerfranst.

Der Planer arbeitet weiter mit dem Rechteck (Wände links/rechts/oben/unten, alle Regeln bleiben gültig);
Flächen im Rechteck, die nicht zum Raum gehören, sind für Möbel gesperrt. Grundriss und 3D-Ansicht zeigen den Umriss.
"""
from __future__ import annotations

import math
from typing import Optional

import numpy as np

ADE_BODEN = (3, 28)                                   # floor, rug
# Über dem Wandfuß muss MASSIVE Wand sein: wall, curtain, column, fireplace, radiator. Kein Glas (Fenster, Tür,
# Glastür): durch eine offene oder gläserne Tür sieht man den Boden dahinter – das ist kein Teil des Zimmers.
ADE_WANDARTIG = (0, 18, 42, 49, 146)
ZELLE = 0.05            # m – Raster für Flächen
MIN_FLAECHE = 0.5       # m² – kleinere Abweichungen sind Messrauschen
MIN_ABSTAND = 0.3       # m – so weit muss eine Abweichung über das Rechteck hinaus- bzw. hineinreichen
MAX_LUECKE_GRAD = 2.5   # zwei Wandfuß-Punkte mit größerer Winkellücke (Möbel davor) werden nicht verbunden
MIN_PUNKTE = 60
# Möbel laut SegFormer (ADE20K): Bett, Schrank, Tisch, Pflanze, Stuhl, Sofa, Regal, Sessel, Sitz, Schreibtisch,
# Kleiderschrank, Lampe, Kommode, Theke, Kissen, Bücherregal, Couchtisch, Bank, Arbeitsplatte, Herd, Drehstuhl,
# Hocker/Ottomane, Anrichte, Hocker, Decke (Textil)
ADE_MOEBEL = (7, 10, 15, 17, 19, 23, 24, 30, 31, 33, 35, 36, 44, 45, 57, 62, 64, 69, 70, 71, 75, 97, 99, 110, 131)
MAX_AUSBUCHTUNG = 2.0   # m – tiefer ist kein Erker, sondern der Blick in einen anderen Raum


def wandfuss_punkte(v, lab: np.ndarray, schritt: int = 2) -> np.ndarray:
    """Punkte am Wandfuß (Raumkoordinaten, in Bildspalten-Reihenfolge). Spalten, in denen über dem Boden keine
    Wand zu sehen ist (Möbel davor, Bildrand), fallen weg – dort wäre die Kante die des Möbels."""
    import cv2
    g, kam = v.geometrie, v.kamera
    if g is None or kam is None or lab is None:
        return np.zeros((0, 2))
    H, W = lab.shape
    boden = np.isin(lab, ADE_BODEN).astype(np.uint8)
    boden = cv2.morphologyEx(boden, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    n_, cc, st, _ = cv2.connectedComponentsWithStats(boden, 8)
    if n_ <= 1:
        return np.zeros((0, 2))
    boden = cc == 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
    wandartig = np.isin(lab, ADE_WANDARTIG)
    # Möbel am Wandfuß (Bett, Sofa, Kommode …): dort ist die Kante die des Möbels, nicht die der Wand.
    # Grundlage ist die Segmentierung; YOLOE-Möbel nur bei hoher Sicherheit (sonst sperrt eine Fehlerkennung
    # mit großer Maske – leeres Zimmer, "Bett" 0.31 über 28 % des Bildes – die ganze Wand).
    moebel = np.isin(lab, ADE_MOEBEL).astype(np.uint8)
    for e, m in zip(getattr(v, "erkennungen", []) or [], getattr(v, "masken", []) or []):
        if (e.typ not in ("fenster", "tuer", "heizkoerper", "teppich") and e.conf >= 0.5
                and m is not None and m.shape == (H, W)):
            moebel |= m.astype(np.uint8)
    moebel = cv2.dilate(moebel, np.ones((21, 21), np.uint8)).astype(bool)
    pts = []
    for u in range(0, W, schritt):
        sp = np.nonzero(boden[:, u])[0]
        if len(sp) < 8:
            continue
        vb = int(sp.min())
        if vb < 8:
            continue
        if wandartig[vb - 8:vb, u].mean() < 0.7:      # direkt darüber muss massive Wand sein
            continue
        if moebel[vb, u]:
            continue
        ray = np.array([(u - kam.cx) / kam.fx, (vb - kam.cy) / kam.fy, 1.0])
        nr = float(ray @ g["n"])
        if nr >= -1e-3:
            continue
        X = ray * (-g["d"] / nr)
        if np.linalg.norm(X) > 20:
            continue
        q = np.array([X @ g["e1"], X @ g["e2"]]) @ g["rot"] - np.array([g["links"], g["unten"]])
        pts.append(q)
    return np.array(pts) if pts else np.zeros((0, 2))


def _raster(gx: np.ndarray, gy: np.ndarray, polys: list) -> np.ndarray:
    """Polygone (Raumkoordinaten) in ein Raster mit Zellmitten gx (Spalten) × gy (Zeilen) füllen → [y, x]."""
    import cv2
    m = np.zeros((len(gy), len(gx)), np.uint8)
    x0, y0 = gx[0] - ZELLE / 2, gy[0] - ZELLE / 2
    for p in polys:
        a = np.round((np.asarray(p, float) - [x0, y0]) / ZELLE - 0.5).astype(np.int32)
        if len(a) >= 3:
            cv2.fillPoly(m, [a.reshape(-1, 1, 2)], 1)
    return m.astype(bool)


def _deutlich(maske: np.ndarray, abstand: np.ndarray, max_abstand: float = 99.0) -> np.ndarray:
    """Nur zusammenhängende Flächen ≥ MIN_FLAECHE, die mindestens MIN_ABSTAND (und höchstens max_abstand) tief
    reichen."""
    import cv2
    n_, cc, st, _ = cv2.connectedComponentsWithStats(maske.astype(np.uint8), 8)
    aus = np.zeros_like(maske)
    for i in range(1, n_):
        teil = cc == i
        tief = abstand[teil].max()
        if st[i, cv2.CC_STAT_AREA] * ZELLE ** 2 >= MIN_FLAECHE and MIN_ABSTAND <= tief <= max_abstand:
            aus |= teil
    return aus


def _polygon_aus_maske(maske: np.ndarray, gx: np.ndarray, gy: np.ndarray) -> list[tuple[float, float]]:
    import cv2
    m = cv2.morphologyEx(maske.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    kont, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not kont:
        return []
    k = max(kont, key=cv2.contourArea)
    k = cv2.approxPolyDP(k, 0.08 / ZELLE, True).reshape(-1, 2).astype(float)
    # Pixelkanten → Meter (Konturen liegen auf Zellmitten: halbe Zelle nach außen ist hier vernachlässigbar)
    return [(round(float(gx[0] + x * ZELLE), 2), round(float(gy[0] + y * ZELLE), 2)) for x, y in k]


def _einrasten(poly: list, B: float, T: float, toleranz: float = 0.12) -> list[tuple[float, float]]:
    """Ecken nahe an den Rechteckwänden genau auf die Wand legen (saubere Linien statt 4 cm Zacken)."""
    aus = []
    for x, y in poly:
        for ziel in (0.0, B):
            if abs(x - ziel) < toleranz:
                x = ziel
        for ziel in (0.0, T):
            if abs(y - ziel) < toleranz:
                y = ziel
        if not aus or (abs(aus[-1][0] - x) > 1e-6 or abs(aus[-1][1] - y) > 1e-6):
            aus.append((round(x, 2), round(y, 2)))
    if len(aus) > 1 and aus[0] == aus[-1]:
        aus.pop()
    return aus


def flaeche(poly: list) -> float:
    """Fläche eines Polygons (Gaußsche Trapezformel)."""
    if len(poly) < 3:
        return 0.0
    a = np.asarray(poly, float)
    return float(abs(np.dot(a[:, 0], np.roll(a[:, 1], -1)) - np.dot(a[:, 1], np.roll(a[:, 0], -1))) / 2)


def schiefe_waende_geradestellen(pts: np.ndarray, B: float, T: float, band: float = 0.8,
                                 max_kipp_grad: float = 15.0, max_rest: float = 0.035) -> np.ndarray:
    """Liegen die Wandfuß-Punkte an einer Wand auf EINER geraden, leicht gekippten Linie, ist das ein Messfehler
    (Bildwinkel, Bodenebene) und keine schräge Wand: diese Punkte auf die Rechteckwand legen. Ein Erker besteht
    aus mehreren Stücken mit Knick und passt nicht auf eine Linie – er bleibt erhalten."""
    p = np.array(pts, float)
    laenge = {0: T, 1: B}
    for achse, wert in ((0, 0.0), (0, B), (1, 0.0), (1, T)):
        quer = p[:, 1 - achse]                           # Ecken auslassen: dort liegen Punkte der Nachbarwand
        nah = (np.abs(p[:, achse] - wert) < band) & (quer > 0.4) & (quer < laenge[achse] - 0.4)
        if nah.sum() < 30:
            continue
        q = p[nah]
        c = q - q.mean(0)
        _, sv, vt = np.linalg.svd(c, full_matrices=False)
        d = vt[0]
        rest = np.abs(c @ vt[1])
        entlang = c @ d
        kipp = math.degrees(math.atan2(abs(d[achse]), abs(d[1 - achse])))
        if (np.sqrt(np.mean(rest ** 2)) < max_rest and kipp < max_kipp_grad
                and np.ptp(entlang) > 1.5):
            # alle Punkte auf dieser Linie (auch in den Ecken) auf die Wand legen
            auf_linie = (np.abs(p[:, achse] - wert) < band) & (np.abs((p - q.mean(0)) @ vt[1]) < 3 * max_rest)
            p[auf_linie, achse] = wert
    return p


def abweichungen(pts: np.ndarray, kamera: tuple[float, float], B: float, T: float
                 ) -> Optional[tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]]:
    """Raster (gx, gy, ausbuchtung, einbuchtung) aus Wandfuß-Punkten, oder None bei zu wenig Punkten.
    Ausbuchtung: gesehener Boden außerhalb des Rechtecks. Einbuchtung: Rechteckfläche HINTER einer gesehenen
    Wand. Nur zwischen benachbarten Punkten ohne Lücke (sonst stand dort ein Möbel und die Wand ist unbekannt)."""
    if len(pts) < MIN_PUNKTE:
        return None
    pts = schiefe_waende_geradestellen(pts, B, T)
    kx, ky = kamera
    rand = 2.0
    x_lo, x_hi = min(0.0, pts[:, 0].min()) - rand, max(B, pts[:, 0].max()) + rand
    y_lo, y_hi = min(0.0, pts[:, 1].min()) - rand, max(T, pts[:, 1].max()) + rand
    gx = np.arange(x_lo, x_hi, ZELLE) + ZELLE / 2
    gy = np.arange(y_lo, y_hi, ZELLE) + ZELLE / 2
    winkel = np.arctan2(pts[:, 1] - ky, pts[:, 0] - kx)
    vor, hinter = [], []
    weit = 3 * max(B, T) + 5
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        dw = abs(math.degrees(math.atan2(math.sin(winkel[i + 1] - winkel[i]), math.cos(winkel[i + 1] - winkel[i]))))
        if dw > MAX_LUECKE_GRAD or np.linalg.norm(a - b) > 0.4:
            continue
        vor.append([(kx, ky), tuple(a), tuple(b)])
        ra = (a - [kx, ky]) / max(np.linalg.norm(a - [kx, ky]), 1e-6)
        rb = (b - [kx, ky]) / max(np.linalg.norm(b - [kx, ky]), 1e-6)
        hinter.append([tuple(a + ra * 0.06), tuple(b + rb * 0.06), tuple(b + rb * weit), tuple(a + ra * weit)])
    if len(vor) < MIN_PUNKTE // 2:
        return None
    X, Y = np.meshgrid(gx, gy)
    R = (X >= 0) & (X <= B) & (Y >= 0) & (Y <= T)
    gesehen = _raster(gx, gy, vor)
    dahinter = _raster(gx, gy, hinter) & ~gesehen
    # Abstand zur Rechteckkante (außen bzw. innen)
    aussen_ab = np.hypot(np.maximum(0, np.maximum(-X, X - B)), np.maximum(0, np.maximum(-Y, Y - T)))
    innen_ab = np.minimum(np.minimum(X, B - X), np.minimum(Y, T - Y))
    aus = _deutlich(gesehen & ~R, aussen_ab, MAX_AUSBUCHTUNG)
    ein = _deutlich(dahinter & R, np.where(R, innen_ab, 0))
    return gx, gy, aus, ein


def umriss_aus_masken(gx, gy, B: float, T: float, aus: np.ndarray, ein: np.ndarray) -> list[tuple[float, float]]:
    X, Y = np.meshgrid(gx, gy)
    R = (X >= 0) & (X <= B) & (Y >= 0) & (Y <= T)
    if not aus.any() and not ein.any():
        return []
    return _einrasten(_polygon_aus_maske((R | aus) & ~ein, gx, gy), B, T)


def umriss_eintragen(v, lab: Optional[np.ndarray]) -> Optional[list]:
    """Raumform bestimmen und in v.layout.raum.umriss eintragen (nur bei deutlichen Abweichungen vom Rechteck).
    Gibt den Umriss zurück oder None."""
    if lab is None:
        return None
    r = v.layout.raum
    pts = wandfuss_punkte(v, lab)
    erg = abweichungen(pts, v.kamera_pos, r.breite, r.tiefe)
    if erg is None:
        return None
    gx, gy, aus, ein = erg
    poly = umriss_aus_masken(gx, gy, r.breite, r.tiefe, aus, ein)
    if len(poly) < 4:
        return None
    r.umriss = poly
    v.wandfuss = pts
    teile = []
    if aus.any():
        teile.append(f"Erker/Ausbuchtung ca. {aus.sum() * ZELLE ** 2:.1f} m²")
    if ein.any():
        teile.append(f"Nische/Vorsprung ca. {ein.sum() * ZELLE ** 2:.1f} m² (dort keine Möbel)")
    v.hinweise.append("Raumform aus dem Foto: kein reines Rechteck – " + ", ".join(teile) + ".")
    v._hindernis = None
    return poly


def ausserhalb_raster(raum, nx: int, ny: int, zelle: float) -> np.ndarray:
    """Raster [x, y] des Rechtecks: True = Zelle gehört laut Umriss NICHT zum Raum (für Möbel gesperrt)."""
    g = np.zeros((nx, ny), bool)
    poly = getattr(raum, "umriss", None)
    if not poly or len(poly) < 3:
        return g
    from matplotlib.path import Path
    xs = (np.arange(nx) + 0.5) * zelle
    ys = (np.arange(ny) + 0.5) * zelle
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    innen = Path(np.asarray(poly, float)).contains_points(np.stack([X.ravel(), Y.ravel()], 1), radius=1e-9)
    return ~innen.reshape(nx, ny)


# ====================================================================== Bildwinkel aus rechten Winkeln
# Fotos ohne Kameradaten (über die App hochgeladen, per Messenger verschickt) haben keinen bekannten Bildwinkel;
# angenommen werden 70°. Ein falscher Winkel verzerrt die Winkel zwischen den Wänden UND die Raumgröße stark
# (synthetisch: ein 5,2 × 4,0 m Raum, aufgenommen mit 95°, wird mit 70° als 7,9 × 4,6 m vermessen).
# Fast alle Zimmer haben rechtwinklige Wände. Darum wird der Bildwinkel gesucht, bei dem die beiden Hauptwände
# im Grundriss 90° bilden. Synthetisch getestet (60°, 70°, 82°, 95°): gefunden auf ±3°, Maße auf ±5 %.
WINKEL_SUCHE = tuple(range(45, 126, 5))   # bis 125°: Ultraweitwinkel 0,5× hat ca. 110–120°
WINKEL_MIN = 84.0         # so rechtwinklig muss es beim besten Bildwinkel werden
WINKEL_KONTRAST = 6.0     # … und ±15° daneben um so viel schlechter (sonst ist das Ergebnis nicht eindeutig)


def winkel_hauptwaende(punkte: Optional[np.ndarray], toleranz: float = 0.04, versuche: int = 300,
                       seed: int = 0) -> Optional[float]:
    """Winkel (Grad, 0–90) zwischen den zwei Wänden mit den meisten Punkten (Grundriss-Punkte, sequentielles
    RANSAC). None, wenn keine zwei deutlichen Wände zu sehen sind."""
    if punkte is None or len(punkte) < 60:
        return None
    rng = np.random.default_rng(seed)
    rest = np.asarray(punkte, float)
    if len(rest) > 4000:
        rest = rest[rng.choice(len(rest), 4000, replace=False)]
    mindest = max(25, int(0.1 * len(rest)))
    richtungen = []
    for _ in range(2):
        if len(rest) < mindest:
            return None
        best = None
        for _ in range(versuche):
            i, j = rng.choice(len(rest), 2, replace=False)
            d = rest[j] - rest[i]
            L = float(np.linalg.norm(d))
            if L < 0.3:
                continue
            if richtungen and abs(float(d @ richtungen[0])) / L > math.cos(math.radians(30)):
                continue                  # zweite Wand: nicht die gegenüberliegende (parallele) Wand
            nrm = np.array([-d[1], d[0]]) / L
            inl = np.abs((rest - rest[i]) @ nrm) < toleranz
            if best is None or inl.sum() > best.sum():
                best = inl
        if best is None or best.sum() < mindest:
            return None
        q = rest[best] - rest[best].mean(0)
        richtungen.append(np.linalg.svd(q, full_matrices=False)[2][0])
        rest = rest[~best]
    return float(np.degrees(np.arccos(min(1.0, abs(float(richtungen[0] @ richtungen[1]))))))


def bildwinkel_aus_rechtem_winkel(rgb_form, tiefe: np.ndarray, kam, erkennungen: list, **vermesse_kw):
    """(Bildwinkel in Grad, Kamera) mit rechtwinkligen Hauptwänden – oder None, wenn das Foto das nicht
    eindeutig zeigt (nur eine Wand sichtbar, zu wenig Wand, flache Kurve)."""
    from .foto3d import kamera_mit_bildwinkel, vermesse

    def winkel(fov: float) -> Optional[float]:
        try:
            v = vermesse(rgb_form, tiefe, kamera_mit_bildwinkel(kam, fov), erkennungen, **vermesse_kw)
        except Exception:
            return None
        return winkel_hauptwaende(v.wandpunkte)

    grob = {f: winkel(f) for f in WINKEL_SUCHE}
    gueltig = {f: a for f, a in grob.items() if a is not None}
    if not gueltig:
        return None
    bester = max(gueltig, key=gueltig.get)
    if gueltig[bester] < WINKEL_MIN:
        return None
    if any(grob.get(f, 0.0) is None for f in (bester - 5, bester + 5)):
        # Bestwert direkt neben einem Winkel, bei dem gar keine zwei Wände mehr zu finden sind: Rand des
        # Gültigkeitsbereichs, nicht verlässlich (rotes Schlafzimmer bei Nacht: 59° statt 70°, Raum 5,4 statt 4,4 m)
        return None
    seiten = [gueltig.get(f) for f in (bester - 15, bester + 15) if f in grob]
    seiten = [a if a is not None else 0.0 for a in seiten]
    if not seiten or max(seiten) > gueltig[bester] - WINKEL_KONTRAST:
        return None
    fein = {f: winkel(f) for f in range(bester - 4, bester + 5)}
    fein = {f: a for f, a in fein.items() if a is not None}
    fov = max(fein, key=fein.get) if fein else bester
    k = kamera_mit_bildwinkel(kam, fov)
    return float(fov), k


def umriss_vereinen(B: float, T: float, umrisse: list) -> list:
    """Raumform aus mehreren Fotos (alle in denselben Raumkoordinaten). None/leer = Rechteck.
    Ausbuchtungen zählen, wenn EIN Foto sie zeigt. Rechteckfläche fällt weg, sobald EIN Foto sie ausschließt:
    Ein Foto, das diese Ecke gar nicht sieht, liefert dort nur das Rechteck – das ist Unwissen, kein Befund."""
    polys = [u for u in umrisse if u]
    if not polys:
        return []
    alle = np.array([p for u in polys for p in u] + [(0, 0), (B, T)], float)
    gx = np.arange(alle[:, 0].min() - 0.5, alle[:, 0].max() + 0.5, ZELLE) + ZELLE / 2
    gy = np.arange(alle[:, 1].min() - 0.5, alle[:, 1].max() + 0.5, ZELLE) + ZELLE / 2
    X, Y = np.meshgrid(gx, gy)
    R = (X >= 0) & (X <= B) & (Y >= 0) & (Y <= T)
    masken = [_raster(gx, gy, [u]) if u else R for u in umrisse if u is not None] or [R]
    if len(masken) < len(umrisse):              # ein Foto ohne Umriss = Rechteck
        masken.append(R)
    innen = np.logical_and.reduce(masken) & R
    aussen = np.logical_or.reduce(masken) & ~R
    F = innen | aussen
    if (F == R).all():
        return []
    return _einrasten(_polygon_aus_maske(F, gx, gy), B, T)
