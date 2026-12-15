"""Zimmertür antippen – im Foto oder im Grundriss (statt „Wand wählen + Abstand in Metern“).

Die meisten Fotos werden von der Tür aus gemacht – dann sieht kein Modell die Tür. Ein Tipp der Person ist
in zwei Sekunden gemacht und immer richtig:

• Im Foto:      Strahl von der Kamera durch den angetippten Pixel → erste Wand, die er trifft (auch wenn man
                auf ein Möbel vor der Wand oder auf den Boden vor der Tür tippt).
• Im Grundriss: nächste Wand zum angetippten Punkt – auch die Wand hinter der Kamera, die das Foto nicht zeigt.

Die Stelle wird als kleines dict gespeichert (für gr.State) und kann auf eine neue Vermessung desselben Fotos
übertragen werden (andere Raummaße eingegeben → Tür bleibt an derselben Stelle).
"""
from __future__ import annotations

import math
from typing import Optional

import numpy as np

WAENDE = ("unten", "oben", "links", "rechts")
FANG = 0.6          # m – so nah an einer erkannten Tür: deren Lage und Breite übernehmen


# ---------------------------------------------------------------------------------------------- Rechnen
def _affin(v) -> tuple[np.ndarray, np.ndarray]:
    """raum_zu_kamera als P = A·(x, y, h) + t (die Abbildung ist affin)."""
    t = np.asarray(v.raum_zu_kamera(0.0, 0.0, 0.0), float)
    A = np.stack([np.asarray(v.raum_zu_kamera(*e), float) - t for e in np.eye(3)], axis=1)
    return A, t


def strahl(v, u: float, w: float) -> tuple[np.ndarray, np.ndarray]:
    """Kamerastandort und Blickrichtung durch Pixel (u, w) in Raumkoordinaten (x, y, Höhe)."""
    k = v.kamera
    A, t = _affin(v)
    Ai = np.linalg.inv(A)
    d = np.array([(u - k.cx) / k.fx, (w - k.cy) / k.fy, 1.0])
    return Ai @ (-t), Ai @ d


def _wandstelle(raum, x: float, y: float) -> tuple[str, float]:
    """Nächste Wand zu (x, y) und die Stelle darauf (Meter ab Wandanfang, wie Oeffnung.von)."""
    abst = {"links": abs(x), "rechts": abs(raum.breite - x), "unten": abs(y), "oben": abs(raum.tiefe - y)}
    wand = min(abst, key=abst.get)
    entlang = x if wand in ("unten", "oben") else y
    return wand, float(np.clip(entlang, 0.0, raum.wandlaenge(wand)))


def stelle_aus_foto(v, u: float, w: float) -> Optional[dict]:
    """Angetippter Pixel im Foto → {wand, mitte}. None, wenn der Strahl keine Wand trifft (z. B. Himmel)."""
    raum = v.layout.raum
    B, T, H = raum.breite, raum.tiefe, max(raum.hoehe or 2.5, 2.0)
    q0, r = strahl(v, u, w)
    treffer = []
    for wand, achse, wert in (("links", 0, 0.0), ("rechts", 0, B), ("unten", 1, 0.0), ("oben", 1, T)):
        if abs(r[achse]) < 1e-9:
            continue
        s = (wert - q0[achse]) / r[achse]
        if s <= 0.05:
            continue
        p = q0 + s * r
        andere = p[1 - achse]
        L = T if achse == 0 else B
        if -0.3 <= andere <= L + 0.3 and -0.3 <= p[2] <= H + 0.5:
            treffer.append((s, wand, float(np.clip(andere, 0.0, L))))
    if abs(r[2]) > 1e-9:                                  # Boden vor der Tür angetippt
        s = -q0[2] / r[2]
        if s > 0.05:
            p = q0 + s * r
            if -0.3 <= p[0] <= B + 0.3 and -0.3 <= p[1] <= T + 0.3:
                wand, entlang = _wandstelle(raum, p[0], p[1])
                treffer.append((s, wand, entlang))
    if not treffer:
        return None
    _, wand, mitte = min(treffer)
    return {"wand": wand, "mitte": round(mitte, 3), "quelle": "foto", "u": float(u), "w": float(w),
            "anteil": round(mitte / max(raum.wandlaenge(wand), 1e-6), 4)}


def stelle_aus_grundriss(info: dict, px: float, py: float) -> dict:
    """Angetippter Pixel im Grundriss-Bild (siehe grundriss_zum_tippen) → {wand, mitte}."""
    x = (px - info["x0"]) / info["s"]
    y = (info["y0"] - py) / info["s"]
    from types import SimpleNamespace
    raum = SimpleNamespace(breite=info["B"], tiefe=info["T"],
                           wandlaenge=lambda w_: info["B"] if w_ in ("unten", "oben") else info["T"])
    wand, mitte = _wandstelle(raum, x, y)
    return {"wand": wand, "mitte": round(mitte, 3), "quelle": "grundriss",
            "anteil": round(mitte / max(raum.wandlaenge(wand), 1e-6), 4)}


def stelle_in_tuer(v) -> dict:
    """„Ich stand beim Foto in der Tür“: Tür in der Wand hinter der Kamera, genau hinter dem Fotostandort."""
    from .einrichten import tuer_orte_waende
    raum = v.layout.raum
    wand = tuer_orte_waende(v)["hinten"]
    L = raum.wandlaenge(wand)
    pos = v.kamera_pos[0] if wand in ("unten", "oben") else v.kamera_pos[1]
    mitte = float(np.clip(pos, 0.0, L))
    return {"wand": wand, "mitte": round(mitte, 3), "quelle": "in_tuer", "anteil": round(mitte / max(L, 1e-6), 4)}


def stelle_uebertragen(v, stelle: dict) -> Optional[dict]:
    """Gespeicherte Stelle auf eine (neue) Vermessung übertragen: Foto-Tipp neu durchrechnen, Grundriss-Tipp
    an derselben relativen Stelle der Wand."""
    if not stelle:
        return None
    if stelle.get("quelle") == "in_tuer":
        return stelle_in_tuer(v)
    if stelle.get("quelle") == "foto" and "u" in stelle:
        neu = stelle_aus_foto(v, stelle["u"], stelle["w"])
        if neu is not None:
            return neu
    wand = stelle["wand"]
    L = v.layout.raum.wandlaenge(wand)
    return dict(stelle, mitte=round(float(np.clip(stelle.get("anteil", 0.5) * L, 0.0, L)), 3))


def tuer_an_stelle(v, stelle: dict, breite: Optional[float] = None) -> str:
    """Zimmertür an die angetippte Stelle setzen (ersetzt geschätzte Türen; Balkontüren und Klappen bleiben).
    Liegt dort schon eine im Foto erkannte Tür, wird deren Lage und Breite übernommen."""
    from .einrichten import TUER_BREITE
    from .modell import Oeffnung
    raum = v.layout.raum
    wand, mitte = stelle["wand"], float(stelle["mitte"])
    L = raum.wandlaenge(wand)
    br = float(breite or TUER_BREITE)
    erkannt = [o for o in raum.oeffnungen if o.typ == "tuer" and o.wand == wand
               and abs((o.von + o.breite / 2) - mitte) <= FANG + o.breite / 2]
    if erkannt and breite is None:
        o = min(erkannt, key=lambda o: abs((o.von + o.breite / 2) - mitte))
        von, bis = o.von, o.bis
        if bis - von < TUER_BREITE:
            # nur angeschnitten gesehen (Bildrand): auf Normalbreite verlängern – dorthin, wo das Foto nichts zeigt
            from .einrichten import _im_bild
            fehlt = TUER_BREITE - (bis - von)
            if _im_bild(v, wand, bis + 0.2) and not _im_bild(v, wand, von - 0.2):
                von -= fehlt
            elif _im_bild(v, wand, von - 0.2) and not _im_bild(v, wand, bis + 0.2):
                bis += fehlt
            else:
                von, bis = von - fehlt / 2, bis + fehlt / 2
        br = bis - von
    else:
        von = mitte - br / 2
    br = min(br, L)
    von = float(np.clip(von, 0.0, max(L - br, 0.0)))
    raum.oeffnungen = [o for o in raum.oeffnungen if o.typ != "tuer"]
    raum.oeffnungen.append(Oeffnung("tuer", wand, round(von, 2), round(br, 2), haupttuer=True))
    v.tuer_angetippt = True
    v.hinweise.append(f"Zimmertür laut deinem Tipp an Wand „{wand}“, {von:.2f}–{von + br:.2f} m.")
    return wand


def stelle_text(v, stelle: Optional[dict]) -> str:
    """Kurze Bestätigung in Worten (aus Sicht des Fotos)."""
    if not stelle:
        return "Noch keine Tür angetippt – das Tool schätzt sie aus dem Foto."
    from .einrichten import TUER_ORTE, tuer_orte_waende
    ort = next((o for o, w in tuer_orte_waende(v).items() if w == stelle["wand"]), None)
    wo = TUER_ORTE.get(ort, f"Wand „{stelle['wand']}“") if ort else f"Wand „{stelle['wand']}“"
    if stelle.get("quelle") == "in_tuer":
        return "🚪 Tür genau dort, wo du beim Foto standest. Stimmt nicht? Einfach im Foto oder Grundriss tippen."
    woher = "im Foto" if stelle.get("quelle") == "foto" else "im Grundriss"
    return f"🚪 Tür {wo} – {woher} angetippt. Stimmt nicht? Einfach nochmal tippen."


# ---------------------------------------------------------------------------------------------- Zeichnen
def grundriss_zum_tippen(v, stelle: Optional[dict] = None, breite_px: int = 760, hoehe_px: int = 600,
                         auswahl: Optional[str] = None, ecke: Optional[tuple] = None,
                         kopf: Optional[str] = None) -> tuple[np.ndarray, dict]:
    """Grundriss zum Antippen: Wände (beschriftet wie im Foto), Fenster, erkannte Türen, Möbel mit Ausrichtung
    (dunkle Kante = Kopfteil/Lehne/Rücken, Pfeil = Blickrichtung), Kamera mit Blickfeld – und die angetippte Tür
    (grün). auswahl: dieses Möbel blau hervorheben; ecke: erste Ecke beim Einzeichnen; kopf: Text oben.
    Rückgabe: (Bild, info für stelle_aus_grundriss)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle, Polygon, Rectangle, Wedge
    from .einrichten import TUER_ORTE, tuer_orte_waende
    raum = v.layout.raum
    B, T = raum.breite, raum.tiefe
    umriss = [tuple(p) for p in (getattr(raum, "umriss", None) or [])]
    xs, ys = [0.0, B] + [p[0] for p in umriss], [0.0, T] + [p[1] for p in umriss]
    bx0, bx1, by0, by1 = min(xs), max(xs), min(ys), max(ys)        # Erker darf über das Rechteck hinausgehen
    rand, oben_txt = 70, 46
    s = min((breite_px - 2 * rand) / (bx1 - bx0), (hoehe_px - 2 * rand - oben_txt) / (by1 - by0))
    x0 = (breite_px - (bx1 - bx0) * s) / 2 - bx0 * s
    y0 = oben_txt + rand + (hoehe_px - oben_txt - 2 * rand - (by1 - by0) * s) / 2 + by1 * s
    P = lambda x, y: (x0 + x * s, y0 - y * s)
    info = {"B": B, "T": T, "s": s, "x0": x0, "y0": y0, "breite_px": breite_px, "hoehe_px": hoehe_px}

    fig = plt.figure(figsize=(breite_px / 100, hoehe_px / 100), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, breite_px)
    ax.set_ylim(hoehe_px, 0)
    ax.axis("off")
    if len(umriss) >= 3:                                  # echte Raumform (Erker, Nische) aus raumform.py
        ax.add_patch(Polygon([P(*p) for p in umriss], closed=True, fc="#f4ead9", ec="#6b6255", lw=2.5, zorder=0))
    else:
        ax.add_patch(Rectangle(P(0, T), B * s, T * s, fc="#f4ead9", ec="none", zorder=0))
    # Möbel mit Ausrichtung
    for m in v.layout.moebel:
        if m.ist_deckenobjekt:
            continue
        _moebel_zeichnen(ax, P, m, s, gewaehlt=(m.name or m.typ) == auswahl)
    # Wände
    for a, b in (((0, 0), (B, 0)), ((B, 0), (B, T)), ((B, T), (0, T)), ((0, T), (0, 0))):
        (xa, ya), (xb, yb) = P(*a), P(*b)
        if len(umriss) >= 3:                              # Wände des Planers: dünner, die Form zeigt der Umriss
            ax.plot([xa, xb], [ya, yb], color="#2b2b2b", lw=3, alpha=0.55, zorder=4)
        else:
            ax.plot([xa, xb], [ya, yb], color="#2b2b2b", lw=6, solid_capstyle="projecting", zorder=4)
    # Wandnamen aus Sicht des Fotos
    pos = {"unten": (B / 2, by0 - 0.32), "oben": (B / 2, by1 + 0.32), "links": (bx0 - 0.32, T / 2),
           "rechts": (bx1 + 0.32, T / 2)}
    for ort, wand in tuer_orte_waende(v).items():
        x, y = P(*pos[wand])
        ax.text(x, y, TUER_ORTE.get(ort, ort), ha="center", va="center", fontsize=10.5, color="#1b7f5b",
                fontweight="bold", rotation=90 if wand in ("links", "rechts") else 0, zorder=6)
    # Öffnungen
    for o in raum.oeffnungen:
        (xa, ya), (xb, yb) = (P(*p) for p in o.endpunkte(raum))
        if o.typ == "tuer":
            if stelle:
                continue                                    # die angetippte Tür ersetzt die geschätzte
            ax.plot([xa, xb], [ya, yb], color="#e67e22", lw=7, ls=(0, (2, 1.5)), zorder=5)
            ax.text((xa + xb) / 2, (ya + yb) / 2, "Tür?", ha="center", va="center", fontsize=9, color="#b35900",
                    fontweight="bold", zorder=7, bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none"))
        else:
            farbe = "#7b2cbf" if o.typ == "balkontuer" else "#0096c7" if o.ist_fenster else "#9c8f7a"
            ax.plot([xa, xb], [ya, yb], color=farbe, lw=7, zorder=5)
    # Kamera mit Blickfeld
    kx, ky = v.kamera_pos
    bx, by = v.kamera_blick
    k = v.kamera
    halb = math.degrees(math.atan2(k.breite / 2, k.fx))
    mitte_w = math.degrees(math.atan2(by, bx))
    cx, cy = P(kx, ky)
    r = 1.6 * s
    ax.add_patch(Wedge((cx, cy), r, -(mitte_w + halb), -(mitte_w - halb), fc="#ffd54f", ec="none", alpha=0.35,
                       zorder=3))
    ax.add_patch(Circle((cx, cy), 9, fc="#333", ec="white", lw=2, zorder=8))
    ax.text(cx + 14 * (1 if bx >= 0 else -1), cy - 16 * (1 if by >= 0 else -1), "Foto",
            ha="left" if bx >= 0 else "right", va="center", fontsize=9, color="#333", zorder=8)
    # Angetippte Tür
    if stelle:
        tmp_oeff = _tuer_vorschau(v, stelle)
        (xa, ya), (xb, yb) = (P(*p) for p in tmp_oeff.endpunkte(raum))
        ax.plot([xa, xb], [ya, yb], color="#1f9d55", lw=10, solid_capstyle="butt", zorder=9)
        # Aufschlag nach innen
        innen = {"unten": (0, 1), "oben": (0, -1), "links": (1, 0), "rechts": (-1, 0)}[stelle["wand"]]
        (pa, pb) = tmp_oeff.endpunkte(raum)
        br = tmp_oeff.breite
        winkel = [math.radians(a) for a in np.linspace(0, 90, 20)]
        d = (pb[0] - pa[0]) / br, (pb[1] - pa[1]) / br
        bogen = [P(pa[0] + br * (math.cos(a) * d[0] + math.sin(a) * innen[0]),
                   pa[1] + br * (math.cos(a) * d[1] + math.sin(a) * innen[1])) for a in winkel]
        ax.plot([p[0] for p in bogen], [p[1] for p in bogen], color="#1f9d55", lw=1.5, ls=(0, (3, 2)), zorder=9)
        lx, ly = pa[0] + (pb[0] - pa[0]) / 2 + innen[0] * 0.35, pa[1] + (pb[1] - pa[1]) / 2 + innen[1] * 0.35
        if math.hypot(lx - kx, ly - ky) < 0.6:              # nicht aufs Kamera-Symbol schreiben
            zur_mitte = 1.0 if ((lx - kx) * d[0] + (ly - ky) * d[1]) >= 0 else -1.0
            if abs(zur_mitte) and (lx + d[0] * 0.7 * zur_mitte < 0 or ly + d[1] * 0.7 * zur_mitte < 0):
                zur_mitte = -zur_mitte
            lx, ly = lx + d[0] * 0.75 * zur_mitte, ly + d[1] * 0.75 * zur_mitte
        tx, ty = P(lx, ly)
        ax.text(tx, ty, "Tür", ha="center", va="center", fontsize=11, color="white", fontweight="bold", zorder=10,
                bbox=dict(boxstyle="round,pad=0.3", fc="#1f9d55", ec="none"))
    # Erste Ecke beim Einzeichnen
    if ecke is not None:
        ex, ey = P(*ecke)
        ax.add_patch(Circle((ex, ey), 9, fc="#1f6feb", ec="white", lw=2, zorder=12))
        ax.text(ex + 14, ey - 14, "1. Ecke", fontsize=9, color="#1f6feb", fontweight="bold", zorder=12)
    # Kopfzeile + Maßstab
    ax.text(breite_px / 2, 24, kopf or "Tippe auf die Wand, an der die Zimmertür ist (auch hinter dir)",
            ha="center", va="center", fontsize=12.5, color="#2b2b2b", fontweight="bold")
    ax.text(x0, y0 + 40, f"{B:.1f} × {T:.1f} m", ha="left", va="center", fontsize=9, color="#777")
    fig.canvas.draw()
    bild = np.asarray(fig.canvas.buffer_rgba())[..., :3].copy()
    plt.close(fig)
    return bild, info


def _moebel_zeichnen(ax, P, m, s: float, gewaehlt: bool = False):
    """Ein Möbel im Grundriss: Fläche, dunkle Rückseite (Kopfteil/Lehne), Pfeil in Blickrichtung, beim Bett Kissen."""
    from matplotlib.patches import FancyArrow, Polygon
    from .modell import ROT_VEKTOR
    vx, vy = ROT_VEKTOR[int(m.rot) % 360]                 # vorne
    rx, ry = vy, -vx                                      # rechts
    hb, ht = m.breite / 2, m.tiefe / 2
    L = lambda a, b: P(m.x + a * rx + b * vx, m.y + a * ry + b * vy)    # lokal: a nach rechts, b nach vorne
    fest = getattr(m, "fest", False)
    von_hand = getattr(m, "von_hand", False)
    fc = "#c9d6ea" if gewaehlt else ("#cfc6b6" if fest else "#dcd3c4")
    ec = "#1f6feb" if gewaehlt else ("#7a6f5d" if fest else "#a99c86")
    ax.add_patch(Polygon([L(-hb, -ht), L(hb, -ht), L(hb, ht), L(-hb, ht)], closed=True, fc=fc, ec=ec,
                         lw=3 if gewaehlt else 1, ls="--" if von_hand and not gewaehlt else "-", zorder=2))
    if m.ist_wandobjekt:
        return
    tiefe_kante = min(0.12, m.tiefe * 0.2)                # Rückseite: Kopfteil, Lehne, Schrankrücken
    ax.add_patch(Polygon([L(-hb, -ht), L(hb, -ht), L(hb, -ht + tiefe_kante), L(-hb, -ht + tiefe_kante)],
                         closed=True, fc="#6e5f49", ec="none", zorder=3))
    if m.typ in ("bett", "etagenbett", "tagesbett"):
        for a0, a1 in ((-hb + 0.08, -0.04), (0.04, hb - 0.08)) if m.breite >= 1.2 else ((-hb + 0.08, hb - 0.08),):
            ax.add_patch(Polygon([L(a0, -ht + 0.16), L(a1, -ht + 0.16), L(a1, -ht + 0.5), L(a0, -ht + 0.5)],
                                 closed=True, fc="white", ec="#a99c86", lw=0.8, zorder=3))
    if min(m.breite, m.tiefe) >= 0.35:                     # Pfeil: wohin man schaut (Bett: Fußende)
        (x1, y1), (x2, y2) = L(0, -ht * 0.05), L(0, ht * 0.75)
        ax.add_patch(FancyArrow(x1, y1, x2 - x1, y2 - y1, width=2.2, head_width=11, head_length=9,
                                length_includes_head=True, color="#1f6feb" if gewaehlt else "#8a7d68", zorder=4))
    cx, cy = L(0, 0)
    ax.text(cx, cy, m.name or m.typ, ha="center", va="center", fontsize=8.5, color="#3d342a", zorder=5,
            fontweight="bold" if gewaehlt else "normal",
            bbox=dict(boxstyle="round,pad=0.15", fc=(1, 1, 1, 0.65), ec="none"))


def _tuer_vorschau(v, stelle: dict):
    """Die Tür, wie tuer_an_stelle sie setzen würde – ohne v zu ändern."""
    import copy
    v2 = copy.copy(v)
    raum = copy.copy(v.layout.raum)
    raum.oeffnungen = list(raum.oeffnungen)          # Layout.kopie() teilt den Raum – hier nichts am Original ändern
    v2.layout = v.layout.kopie()
    v2.layout.raum = raum
    v2.hinweise = []
    tuer_an_stelle(v2, stelle)
    return next(o for o in v2.layout.raum.oeffnungen if o.typ == "tuer")
