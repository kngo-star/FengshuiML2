"""
Raumform nachfragen, bevor eingerichtet wird.

Ein Foto zeigt die Wände gegenüber der Kamera; die Ecken neben und hinter dir sieht es nicht oder nur am Bildrand.
Springt dort eine Wand vor (Schacht, Pfeiler, abgeknickte Wand), weiß die App das nicht – und stellt womöglich ein
Möbel in die Wand. Darum zeigt die App nach dem Hochladen kleine Grundrisse zur Auswahl: das Rechteck wie gemessen
und Varianten für die Ecken, die das Foto nicht sicher zeigt. Die Person tippt die passende an; erst dann wird
eingerichtet. Ohne Auswahl bleibt es beim gemessenen Raum.
"""
from __future__ import annotations

import math
import os
import tempfile
from typing import Optional

import numpy as np

ECKE_MIN, ECKE_MAX = 0.6, 1.5      # m – Größe eines vorspringenden Wandstücks (Anteil des Raums, begrenzt)


def _ecken(v) -> list[tuple[str, tuple[float, float]]]:
    """Die beiden Raumecken seitlich der Kamera (links/rechts im Bild), die das Foto nicht sicher zeigt."""
    r = v.layout.raum
    kx, ky = v.kamera_pos
    bx, by = v.kamera_blick
    n = math.hypot(bx, by) or 1.0
    bx, by = bx / n, by / n
    aus = []
    for ecke in ((0.0, 0.0), (r.breite, 0.0), (0.0, r.tiefe), (r.breite, r.tiefe)):
        dx, dy = ecke[0] - kx, ecke[1] - ky
        d = math.hypot(dx, dy) or 1.0
        vor = (dx * bx + dy * by) / d                   # cos des Winkels zur Blickrichtung
        if d < 1.0 or vor > 0.8:                        # Ecke, in der du stehst, oder mitten im Bild
            continue
        seite = "links" if (bx * dy - by * dx) > 0 else "rechts"
        aus.append((seite, ecke))
    # je Seite die Ecke, die am weitesten seitlich liegt
    beste: dict[str, tuple[float, tuple[float, float]]] = {}
    for seite, ecke in aus:
        dx, dy = ecke[0] - kx, ecke[1] - ky
        quer = abs(bx * dy - by * dx)
        if seite not in beste or quer > beste[seite][0]:
            beste[seite] = (quer, ecke)
    return [(s, beste[s][1]) for s in ("links", "rechts") if s in beste]


def _ecke_ausschneiden(B: float, T: float, ecke: tuple[float, float]) -> list[tuple[float, float]]:
    """Rechteck B×T, in dem an `ecke` ein Wandstück vorspringt (L-Form)."""
    a = float(np.clip(0.25 * B, ECKE_MIN, ECKE_MAX))
    b = float(np.clip(0.25 * T, ECKE_MIN, ECKE_MAX))
    x0 = 0.0 if ecke[0] == 0 else B
    y0 = 0.0 if ecke[1] == 0 else T
    sx = 1 if x0 == 0 else -1
    sy = 1 if y0 == 0 else -1
    voll = [(0.0, 0.0), (B, 0.0), (B, T), (0.0, T)]
    i = voll.index((x0, y0))
    vorher, nachher = voll[i - 1], voll[(i + 1) % 4]
    # Ecke ersetzen durch drei Punkte (die Reihenfolge folgt dem Umlauf)
    p_vor = (x0 + sx * a, y0) if vorher[1] == y0 else (x0, y0 + sy * b)
    p_nach = (x0 + sx * a, y0) if nachher[1] == y0 else (x0, y0 + sy * b)
    innen = (x0 + sx * a, y0 + sy * b)
    poly = voll[:i] + [p_vor, innen, p_nach] + voll[i + 1:]
    return [(round(x, 2), round(y, 2)) for x, y in poly]


def optionen(v) -> list[dict]:
    """Auswahl für die Raumform: [{id, titel, umriss}] – umriss [] = Rechteck."""
    r = v.layout.raum
    B, T = r.breite, r.tiefe
    gemessen = list(getattr(r, "umriss", None) or [])
    aus = [{"id": "gemessen", "titel": "So wie gemessen" + (" (mit Erker/Nische)" if gemessen else " – Rechteck"),
            "umriss": gemessen}]
    if gemessen:
        aus.append({"id": "rechteck", "titel": "Doch ein einfaches Rechteck", "umriss": []})
    for seite, ecke in _ecken(v):
        aus.append({"id": f"ecke_{seite}", "titel": f"Am {seite}en Bildrand springt die Wand vor",
                    "umriss": _ecke_ausschneiden(B, T, ecke)})
    return aus


def unsicher(v) -> list[str]:
    """Gründe, warum Form oder Größe aus dem Foto unsicher sind (für den Hinweis über der Auswahl)."""
    gruende = []
    if len(getattr(v, "gesehene_waende", []) or []) <= 1:
        gruende.append("Das Foto zeigt nur eine Wand richtig – Raumgröße und Form sind geschätzt. Am genauesten "
                       "wird es mit einer gemessenen Wandlänge (unter „Mehr Einstellungen“) oder einem zweiten Foto.")
    if not any("Bildwinkel" in h for h in v.hinweise) and not getattr(getattr(v, "kamera", None),
                                                                      "bildwinkel_bekannt", False):
        gruende.append("Ohne Kameradaten ließ sich der Bildwinkel nicht sicher bestimmen – die Maße können "
                       "deutlich daneben liegen.")
    return gruende


def vorschau(v, option: dict, pfad: str) -> str:
    """Kleiner Grundriss einer Option: gesehene Wände durchgezogen, nicht gesehene gestrichelt, Kamera mit Blick."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon, Wedge

    r = v.layout.raum
    B, T = r.breite, r.tiefe
    poly = option["umriss"] or [(0, 0), (B, 0), (B, T), (0, T)]
    fig, ax = plt.subplots(figsize=(2.6, 2.6 * max(T, 1) / max(B, 1) + 0.3), dpi=90)
    ax.add_patch(Polygon(poly, closed=True, fc="#f3ead9", ec="none"))
    gesehen = set(getattr(v, "gesehene_waende", []) or [])
    a = np.asarray(poly + [poly[0]], float)
    for (x1, y1), (x2, y2) in zip(a[:-1], a[1:]):
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        wand = {"unten": my < 0.05, "oben": my > T - 0.05, "links": mx < 0.05, "rechts": mx > B - 0.05}
        sicher = any(w in gesehen and an for w, an in wand.items())
        ax.plot([x1, x2], [y1, y2], color="#222", lw=2.6 if sicher else 1.6, ls="-" if sicher else (0, (3, 2)))
    for o in r.oeffnungen:
        if not o.ist_fenster:
            continue
        s = {"oben": ([o.von, o.bis], [T, T]), "unten": ([o.von, o.bis], [0, 0]),
             "links": ([0, 0], [o.von, o.bis]), "rechts": ([B, B], [o.von, o.bis])}[o.wand]
        ax.plot(*s, color="#7b4fc9", lw=4, solid_capstyle="butt")
    kx, ky = v.kamera_pos
    w = math.degrees(math.atan2(v.kamera_blick[1], v.kamera_blick[0]))
    ax.add_patch(Wedge((kx, ky), 0.35 * max(B, T), w - 35, w + 35, fc="#e05a4f", alpha=0.18, ec="none"))
    ax.plot(kx, ky, marker="o", color="#e05a4f", ms=6)
    ax.set_aspect("equal")
    ax.set_xlim(min(0, a[:, 0].min()) - 0.2, max(B, a[:, 0].max()) + 0.2)
    ax.set_ylim(min(0, a[:, 1].min()) - 0.2, max(T, a[:, 1].max()) + 0.2)
    ax.axis("off")
    fig.tight_layout(pad=0.1)
    fig.savefig(pfad)
    plt.close(fig)
    return pfad


def vorschauen(v, ordner: Optional[str] = None) -> list[tuple[str, str, dict]]:
    """[(Bildpfad, Titel, Option)] für die Auswahl in der App."""
    ordner = ordner or tempfile.mkdtemp(prefix="raumform_")
    aus = []
    for i, o in enumerate(optionen(v)):
        aus.append((vorschau(v, o, os.path.join(ordner, f"form_{i}.png")), o["titel"], o))
    return aus


def anwenden(v, option: Optional[dict]) -> None:
    """Gewählte Raumform in die Vermessung übernehmen (Flächen außerhalb sind für Möbel gesperrt)."""
    if not option or option.get("id") == "gemessen":
        return
    v.layout.raum.umriss = list(option.get("umriss") or [])
    v._hindernis = None
    v.hinweise.append(f"Raumform von dir gewählt: {option['titel']}.")
