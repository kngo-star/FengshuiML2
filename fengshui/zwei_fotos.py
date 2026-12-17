"""
Zwei Fotos desselben Zimmers zu EINER Vermessung zusammenführen (zweites Foto aus der Gegenrichtung).

Warum: Aus einem Foto (von der Ecke aus) sieht man nur die zwei Wände gegenüber. Die Wände hinter der Kamera –
meist die mit der Zimmertür – sind geschätzt, und die Raumgröße hängt an einem einzigen Maßstab. Ein zweites Foto
aus der gegenüberliegenden Ecke zeigt genau diese Wände.

Wie:
1. Beide Fotos einzeln vermessen (je mit Bildwinkel, Maßstab, Fenstern, Türen, Raumform).
2. Die Drehung von Foto 2 zu Foto 1 bestimmen (0°, 90°, 180°, 270°): Raummaße müssen zusammenpassen, die
   Kameras stehen an verschiedenen Stellen und schauen eher gegeneinander.
3. Raummaße mitteln (geometrisches Mittel – zwei unabhängige Maßstäbe gleichen sich aus).
4. Foto 1 bleibt die Grundlage fürs Nachher-Bild; aus Foto 2 kommen Türen, Fenster, Heizkörper, gesehene
   Bodenfläche, Hindernisse und Raumform dazu. Bei Widerspruch gilt das Foto, das die Wand gesehen hat.
"""
from __future__ import annotations

import copy
import math
from typing import Optional

import numpy as np

from .modell import ROT_VEKTOR, VEKTOR_ROT, Oeffnung

WAENDE = ("links", "rechts", "unten", "oben")
MASSE_WARNUNG = 1.25      # weichen die Maße der Fotos um mehr als 25 % ab: Hinweis (anderes Zimmer? Maßstab?)


# ---------------------------------------------------------------------------------------------- Geometrie
def drehung(k: int, B2: float, T2: float):
    """Abbildung der Raumkoordinaten von Foto 2 um k·90° (gegen den Uhrzeigersinn) in ein Rechteck ab (0, 0).
    Rückgabe: (Punktfunktion, Richtungsfunktion, (Breite, Tiefe) nach der Drehung)."""
    k %= 4
    if k == 0:
        return (lambda x, y: (x, y)), (lambda a, b: (a, b)), (B2, T2)
    if k == 1:
        return (lambda x, y: (T2 - y, x)), (lambda a, b: (-b, a)), (T2, B2)
    if k == 2:
        return (lambda x, y: (B2 - x, T2 - y)), (lambda a, b: (-a, -b)), (B2, T2)
    return (lambda x, y: (y, B2 - x)), (lambda a, b: (b, -a)), (T2, B2)


def _wandstrecke(wand: str, von: float, bis: float, B: float, T: float):
    return {"unten": ((von, 0.0), (bis, 0.0)), "oben": ((von, T), (bis, T)),
            "links": ((0.0, von), (0.0, bis)), "rechts": ((B, von), (B, bis))}[wand]


def _auf_wand(a, b, B: float, T: float) -> tuple[str, float, float]:
    """Strecke (zwei Punkte auf dem Rand) → (Wand, von, bis)."""
    (xa, ya), (xb, yb) = a, b
    if abs(ya - yb) <= abs(xa - xb):                       # waagrecht: unten oder oben
        wand = "unten" if (ya + yb) / 2 < T / 2 else "oben"
        return wand, min(xa, xb), max(xa, xb)
    wand = "links" if (xa + xb) / 2 < B / 2 else "rechts"
    return wand, min(ya, yb), max(ya, yb)


def _wand_abbilden(wand: str, abb, B2: float, T2: float, B: float, T: float) -> str:
    (a, b) = _wandstrecke(wand, 0.25 * (B2 if wand in ("unten", "oben") else T2),
                          0.75 * (B2 if wand in ("unten", "oben") else T2), B2, T2)
    return _auf_wand(abb(*a), abb(*b), B, T)[0]


def _rot_abbilden(rot: int, richtung) -> int:
    vx, vy = ROT_VEKTOR[int(rot) % 360]
    a, b = richtung(vx, vy)
    return VEKTOR_ROT[(int(round(a)), int(round(b)))]


def strecken(v, sx: float, sy: float):
    """Kopie der Vermessung, deren Grundriss um sx (x) und sy (y) gestreckt ist – Höhen bleiben. Die Geometrie
    fürs Foto (Rückprojektion) wird mitgestreckt, das Nachher-Bild passt also weiter zum Foto."""
    v = copy.deepcopy(v)
    r = v.layout.raum
    r.breite, r.tiefe = round(r.breite * sx, 2), round(r.tiefe * sy, 2)
    for o in r.oeffnungen:
        f = sx if o.wand in ("unten", "oben") else sy
        o.von, o.breite = round(o.von * f, 2), round(o.breite * f, 2)
    for m in v.layout.moebel:
        m.x, m.y = m.x * sx, m.y * sy
    for b in getattr(r, "balken", None) or []:
        b.x1, b.x2, b.y1, b.y2 = b.x1 * sx, b.x2 * sx, b.y1 * sy, b.y2 * sy
    if r.schraege is not None:
        r.schraege.laenge *= sy if r.schraege.wand in ("unten", "oben") else sx
    if getattr(r, "umriss", None):
        r.umriss = [(round(x * sx, 2), round(y * sy, 2)) for x, y in r.umriss]
    for name in ("wandpunkte", "bodenpunkte", "hindernispunkte", "wandfuss"):
        a = getattr(v, name, None)
        if a is not None and len(a):
            setattr(v, name, np.asarray(a) * [sx, sy])
    v.heizkoerper = [(x1 * sx, y1 * sy, x2 * sx, y2 * sy) for x1, y1, x2, y2 in (v.heizkoerper or [])]
    v.heizkoerper_info = [(w, von * (sx if w in ("unten", "oben") else sy), bis * (sx if w in ("unten", "oben") else sy),
                           h, box) for w, von, bis, h, box in (getattr(v, "heizkoerper_info", None) or [])]
    v.kamera_pos = (v.kamera_pos[0] * sx, v.kamera_pos[1] * sy)
    if v.geometrie is not None:
        g = dict(v.geometrie)
        g["rot"] = g["rot"] @ np.diag([sx, sy])
        g["links"], g["unten"] = g["links"] * sx, g["unten"] * sy
        v.geometrie = g
    v._sicht = None
    v._hindernis = None
    return v


# ---------------------------------------------------------------------------------------------- Drehung finden
def _art(typ: str) -> str:
    return "glas" if typ in ("fenster", "balkontuer") else typ


def _oeffnungen_abgebildet(r2, abb, B: float, T: float) -> list:
    aus = []
    for o in r2.oeffnungen:
        a, b = _wandstrecke(o.wand, o.von, o.von + o.breite, r2.breite, r2.tiefe)
        aus.append((o, *_auf_wand(abb(*a), abb(*b), B, T)))
    return aus


def _passt(liste: list, wand: str, von: float, bis: float, art: str) -> bool:
    return any(w == wand and _art(t) == art and min(bis, b) - max(von, a) > 0.5 * min(bis - von, b - a)
               for t, w, a, b in liste)


UNSICHER = 0.12          # liegen zwei Drehungen so nah beieinander, ist die Zuordnung nicht eindeutig


def drehung_bestimmen(v1, v2) -> tuple[int, float, bool]:
    """Welche Drehung (k·90°) bringt Foto 2 auf Foto 1? Rückgabe (k, Kosten, eindeutig).
    Kriterien: Raummaße passen; die Kameras stehen an verschiedenen Stellen und schauen eher gegeneinander;
    vor allem aber müssen Fenster und Türen, die BEIDE Fotos zeigen, nach der Drehung an derselben Stelle liegen
    (sonst sind z. B. 90° und 270° in einem fast quadratischen Raum nicht zu unterscheiden)."""
    r1, r2 = v1.layout.raum, v2.layout.raum
    diag = math.hypot(r1.breite, r1.tiefe)
    b1 = np.array(v1.kamera_blick, float)
    b1 /= np.linalg.norm(b1) or 1
    o1 = [(o.typ, o.wand, o.von, o.von + o.breite) for o in r1.oeffnungen]
    gesehen1 = set(v1.gesehene_waende)
    alle = []
    for k in range(4):
        abb0, richt, (Bk, Tk) = drehung(k, r2.breite, r2.tiefe)
        sx, sy = r1.breite / Bk, r1.tiefe / Tk                 # Foto 2 im Maßstab von Foto 1

        def abb(x, y, abb0=abb0, sx=sx, sy=sy):
            a, b = abb0(x, y)
            return a * sx, b * sy
        masse = abs(math.log(1 / sx)) + abs(math.log(1 / sy))
        kx, ky = abb(*v2.kamera_pos)
        abstand = math.hypot(kx - v1.kamera_pos[0], ky - v1.kamera_pos[1]) / diag
        b2 = np.array(richt(*v2.kamera_blick), float)
        b2 /= np.linalg.norm(b2) or 1
        kosten = masse + 1.0 * max(0.0, 0.6 - abstand) + 0.4 * (1 + float(b1 @ b2)) / 2
        # Öffnungen abgleichen, wo beide Fotos dieselbe Wand gesehen haben
        o2 = [(o.typ, w, a, b) for o, w, a, b in _oeffnungen_abgebildet(r2, abb, r1.breite, r1.tiefe)]
        gesehen2 = {_wand_abbilden(w, abb, r2.breite, r2.tiefe, r1.breite, r1.tiefe) for w in v2.gesehene_waende}
        for t, w, a, b in o2:
            if w in gesehen1:
                kosten += -0.35 if _passt(o1, w, a, b, _art(t)) else 0.35
        for t, w, a, b in o1:
            if w in gesehen2 and not _passt(o2, w, a, b, _art(t)):
                kosten += 0.35
        kosten += 0.0 if k == 2 else 0.05                        # Vorgabe: Foto aus der Gegenrichtung
        alle.append((kosten, k))
    alle.sort()
    return alle[0][1], alle[0][0], alle[1][0] - alle[0][0] >= UNSICHER


# ---------------------------------------------------------------------------------------------- Zusammenführen
def zusammenfuehren(v1, v2, masse_von_foto1: bool = False):
    """Neue Vermessung aus zwei Fotos (Foto 1 = Grundlage fürs Bild). masse_von_foto1: Raummaße nicht mitteln
    (z. B. weil sie für Foto 1 eingegeben wurden)."""
    r1, r2 = v1.layout.raum, v2.layout.raum
    k, kosten, eindeutig = drehung_bestimmen(v1, v2)
    abb0, richt, (Bk, Tk) = drehung(k, r2.breite, r2.tiefe)
    if masse_von_foto1:
        B, T = r1.breite, r1.tiefe
    else:
        B, T = round(math.sqrt(r1.breite * Bk), 2), round(math.sqrt(r1.tiefe * Tk), 2)
    v = strecken(v1, B / r1.breite, T / r1.tiefe)
    r = v.layout.raum
    s2x, s2y = B / Bk, T / Tk

    def abb(x, y):
        a, b = abb0(x, y)
        return a * s2x, b * s2y

    gesehen2 = {_wand_abbilden(w, abb, r2.breite, r2.tiefe, B, T) for w in v2.gesehene_waende}
    gesehen1 = set(v1.gesehene_waende)

    # --- Öffnungen
    uebernommen = []
    for o in r2.oeffnungen:
        a, b = _wandstrecke(o.wand, o.von, o.von + o.breite, r2.breite, r2.tiefe)
        wand, von, bis = _auf_wand(abb(*a), abb(*b), B, T)
        neu = Oeffnung(o.typ, wand, round(von, 2), round(bis - von, 2), bruestung=o.bruestung, hoehe=o.hoehe)
        gleiche = [x for x in r.oeffnungen if x.wand == wand and
                   min(bis, x.von + x.breite) - max(von, x.von) > 0.5 * min(bis - von, x.breite)]
        if gleiche:
            if wand in gesehen2 and wand not in gesehen1:      # Foto 2 hat diese Wand gesehen, Foto 1 nicht
                for x in gleiche:
                    r.oeffnungen.remove(x)
            else:
                continue
        r.oeffnungen.append(neu)
        uebernommen.append(neu)
    tueren = [o for o in r.oeffnungen if o.typ == "tuer"]   # genau eine Haupttür
    haupt = next((o for o in tueren if o.haupttuer), tueren[0] if tueren else None)
    for o in tueren:
        o.haupttuer = o is haupt

    # --- Punkte (gesehener Boden, Wände, Hindernisse) und Heizkörper
    def punkte(a):
        if a is None or not len(a):
            return np.zeros((0, 2))
        return np.array([abb(x, y) for x, y in np.asarray(a)])
    for name in ("bodenpunkte", "wandpunkte", "hindernispunkte"):
        alt = getattr(v, name, None)
        alt = np.zeros((0, 2)) if alt is None else np.asarray(alt)
        setattr(v, name, np.concatenate([alt, punkte(getattr(v2, name, None))]))
    for x1, y1, x2, y2 in v2.heizkoerper or []:
        (ax, ay), (bx, by) = abb(x1, y1), abb(x2, y2)
        rect = (min(ax, bx), min(ay, by), max(ax, bx), max(ay, by))
        if not any(min(rect[2], h[2]) > max(rect[0], h[0]) and min(rect[3], h[3]) > max(rect[1], h[1])
                   for h in v.heizkoerper):
            v.heizkoerper.append(rect)

    # --- Möbel, die nur Foto 2 zeigt (in Foto 1 nicht gesehen)
    v._sicht = None
    neue_moebel = []
    for m in v2.layout.moebel:
        mm = copy.deepcopy(m)
        mm.x, mm.y = abb(m.x, m.y)
        mm.rot = _rot_abbilden(m.rot, richt)
        if v.sichtbar(mm.rechteck) >= 0.5:
            continue                                            # das zeigt schon Foto 1
        namen = {x.name for x in v.layout.moebel}
        while mm.name in namen:
            mm.name = mm.name + " (Foto 2)"
        neue_moebel.append(mm)
    v.layout.moebel.extend(neue_moebel)

    # --- Raumform aus beiden Fotos
    from .raumform import umriss_vereinen
    u2 = [abb(x, y) for x, y in (r2.umriss or [])]
    r.umriss = umriss_vereinen(B, T, [r.umriss or None, u2 or None])

    v.gesehene_waende = sorted(gesehen1 | gesehen2)
    v.geschaetzte_waende = [w for w in WAENDE if w not in v.gesehene_waende]
    v._sicht = None
    v._hindernis = None

    # --- Hinweise
    grad = (k * 90) % 360
    text = (f"Zwei Fotos zusammengeführt (Foto 2 um {grad}° gedreht zugeordnet). "
            f"Foto 1: {r1.breite:.1f} × {r1.tiefe:.1f} m, Foto 2: {Bk:.1f} × {Tk:.1f} m → "
            f"{B:.1f} × {T:.1f} m" + (" (Maße von Foto 1)" if masse_von_foto1 else " (gemittelt)") + ".")
    if uebernommen:
        text += " Aus Foto 2 dazu: " + ", ".join(f"{o.typ} (Wand „{o.wand}“)" for o in uebernommen) + "."
    v.hinweise = [h for h in v.hinweise if not h.startswith("Nicht sichtbare Wände")]
    v.hinweise.insert(0, text)
    if max(r1.breite / Bk, Bk / r1.breite, r1.tiefe / Tk, Tk / r1.tiefe) > MASSE_WARNUNG:
        v.hinweise.insert(1, "⚠ Die beiden Fotos ergeben deutlich verschiedene Raummaße – ist es dasselbe Zimmer? "
                             "Am genauesten wird es mit einer gemessenen Wandlänge.")
    if not eindeutig:
        v.hinweise.insert(1, "⚠ Wie Foto 2 zu Foto 1 gedreht ist, war nicht eindeutig (kein Fenster und keine Tür auf "
                             "beiden Fotos, Raum fast quadratisch). Angenommen: aus der gegenüberliegenden Ecke. "
                             "Am sichersten: Foto 2 genau aus der gegenüberliegenden Ecke aufnehmen.")
    if v.geschaetzte_waende:
        v.hinweise.append("Nicht sichtbare Wände (geschätzt): " + ", ".join(v.geschaetzte_waende) + ".")
    v.zwei_fotos = {"drehung": grad, "kosten": round(kosten, 3), "eindeutig": eindeutig, "foto1": (r1.breite, r1.tiefe),
                    "foto2": (Bk, Tk), "ergebnis": (B, T)}
    return v


def zimmer_aus_zwei_fotos(pfad1: str, pfad2: str, raumtyp: str = "auto", bekannte_breite: Optional[float] = None,
                          bekannte_tiefe: Optional[float] = None, korrekturen: Optional[dict] = None, **kw):
    """Beide Fotos vermessen und zusammenführen. bekannte_breite/-tiefe gelten für Foto 1 (Blickrichtung dort).
    korrekturen: Möbelliste aus der App ({box_schluessel: Typ | "weg"}) – die Nummern dort stammen aus Foto 1, darum
    gelten sie nur für Foto 1. (Was in Foto 1 entfernt wurde, kommt nicht über Foto 2 zurück: Möbel aus Foto 2 werden
    nur übernommen, wo Foto 1 nichts gesehen hat.)"""
    from .foto3d import zimmer_aus_foto
    v1, erk1, tiefe1 = zimmer_aus_foto(pfad1, raumtyp, bekannte_breite=bekannte_breite,
                                       bekannte_tiefe=bekannte_tiefe, korrekturen=korrekturen, **kw)
    v2, _, _ = zimmer_aus_foto(pfad2, v1.layout.raum.raumtyp, **kw)
    v = zusammenfuehren(v1, v2, masse_von_foto1=bool(bekannte_breite or bekannte_tiefe))
    return v, erk1, tiefe1
