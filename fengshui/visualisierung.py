"""Grundriss-Darstellung mit matplotlib."""
from __future__ import annotations

from typing import Optional

from . import geometrie as g
from .modell import Layout

FARBEN = {
    "bett": "#c9b79c", "nachttisch": "#a89070", "schreibtisch": "#9fb7a0", "sofa": "#b8a3c9",
    "sessel": "#cbb8dc", "couchtisch": "#d9cbb0", "schrank": "#8c8c8c", "kommode": "#a0a0a0", "klavier": "#3a3a40",
    "regal": "#9a8478", "pflanze": "#5d9b5d", "spiegel": "#7fb3d5", "bild": "#e0a458",
    "wandregal": "#6d5a4e", "tv": "#333333", "esstisch": "#c2a278", "bank": "#bfae93",
    "konsole": "#b09a7e", "teppich": "#efe6d8", "stuhl": "#d4c4a8", "stehleuchte": "#f4d35e",
    "tischleuchte": "#f4d35e", "pendelleuchte": "#f4d35e", "herd": "#e76f51", "spuele": "#8ecae6",
    "kuehlschrank": "#bde0fe", "wc": "#e0e0e0", "badewanne": "#a2d2ff", "dusche": "#cde7f0",
    "waschbecken": "#bde0fe", "etagenbett": "#c9b79c", "hocker": "#cdb48a", "beistelltisch": "#d9cbb0",
}


def _kissen(ax, m):
    """Kopfkissen am Kopfteil – zeigt eindeutig, wo der Kopf liegt."""
    from matplotlib.patches import FancyBboxPatch
    hx, hy = m.hinten
    lang, tief = m.breite - 0.25, 0.32           # quer zum Bett, in Bettrichtung
    cx, cy = m.x + hx * (m.tiefe / 2 - 0.26), m.y + hy * (m.tiefe / 2 - 0.26)
    w, h = (lang, tief) if hy else (tief, lang)
    ax.add_patch(FancyBboxPatch((cx - w / 2, cy - h / 2), w, h, boxstyle="round,pad=0,rounding_size=0.08",
                                fc="#fffaf2", ec="#8a7457", lw=1))


def _stuhl(ax, m):
    """Stuhl hinter dem Schreibtisch (Sitzfläche + Lehne) – zeigt eindeutig, auf welcher Seite man sitzt."""
    from matplotlib.patches import FancyBboxPatch
    px, py = g.personenpunkt(m)
    hx, hy = m.hinten
    a = 0.4
    ax.add_patch(FancyBboxPatch((px - a / 2, py - a / 2), a, a, boxstyle="round,pad=0,rounding_size=0.06",
                                fc="#e9f5f2", ec="#2a9d8f", lw=1.3))
    # Lehne auf der Seite, die vom Tisch weg zeigt
    lx, ly = px + hx * (a / 2), py + hy * (a / 2)
    if hy:
        ax.plot([px - a / 2, px + a / 2], [ly, ly], color="#2a9d8f", lw=4, solid_capstyle="round")
    else:
        ax.plot([lx, lx], [py - a / 2, py + a / 2], color="#2a9d8f", lw=4, solid_capstyle="round")


def zeichne(layout: Layout, titel: str = "", datei: Optional[str] = None, zeigen: bool = True,
            ax=None, chi: bool = True):
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyArrow, Polygon, Rectangle

    raum = layout.raum
    eigene_figur = ax is None
    if eigene_figur:
        fig, ax = plt.subplots(figsize=(6.5, 6.5 * raum.tiefe / raum.breite + 0.6))
    ax.set_aspect("equal")
    umriss = getattr(raum, "umriss", None)
    if umriss and len(umriss) >= 3:
        # echte Raumform (Erker, Nische): Rechteck nur noch dünn, Flächen außerhalb des Raums schraffiert
        from matplotlib.patches import PathPatch
        from matplotlib.path import Path as MPath
        rechteck = [(0, 0), (raum.breite, 0), (raum.breite, raum.tiefe), (0, raum.tiefe), (0, 0)]
        u = [tuple(q) for q in umriss]
        a2 = sum(u[i][0] * u[(i + 1) % len(u)][1] - u[(i + 1) % len(u)][0] * u[i][1] for i in range(len(u)))
        if a2 > 0:                       # Loch muss gegen das Rechteck (gegen den Uhrzeigersinn) laufen
            u = u[::-1]
        ring = u + [u[0]]
        pfad = MPath(rechteck + ring, [MPath.MOVETO] + [MPath.LINETO] * 4 + [MPath.MOVETO]
                     + [MPath.LINETO] * (len(ring) - 1))
        schraffur = PathPatch(pfad, fc="#e7e3dc", ec="none", hatch="////", lw=0, zorder=0.5)
        ax.add_patch(schraffur)
        schraffur.set_clip_path(Rectangle((0, 0), raum.breite, raum.tiefe, transform=ax.transData))  # nur im Rechteck
        ax.add_patch(Rectangle((0, 0), raum.breite, raum.tiefe, fill=False, lw=0.8, ec="#999", ls="--"))
        ax.add_patch(Polygon(umriss, closed=True, fill=False, lw=3, ec="#222", zorder=3))
    else:
        ax.add_patch(Rectangle((0, 0), raum.breite, raum.tiefe, fill=False, lw=3, ec="#222"))

    # Chi-Bahnen Tür <-> Fenster
    if chi:
        for poly, faktor in g.chi_korridor(raum, mit_faktor=True):
            if len(poly) >= 3:
                ax.add_patch(Polygon(poly, closed=True, fc="#f4a261", alpha=0.16 * faktor, ec="none"))

    # Balken
    for b in raum.balken:
        ax.add_patch(Rectangle((min(b.x1, b.x2), min(b.y1, b.y2)), abs(b.x2 - b.x1), abs(b.y2 - b.y1),
                               fill=False, hatch="///", ec="#999", lw=0.8))
    # Dachschräge
    if raum.schraege:
        s = raum.schraege
        r = {"unten": (0, 0, raum.breite, s.laenge), "oben": (0, raum.tiefe - s.laenge, raum.breite, s.laenge),
             "links": (0, 0, s.laenge, raum.tiefe), "rechts": (raum.breite - s.laenge, 0, s.laenge, raum.tiefe)}[s.wand]
        ax.add_patch(Rectangle(r[:2], r[2], r[3], fc="#ddd", alpha=0.4, ec="none"))
        ax.text(r[0] + r[2] / 2, r[1] + r[3] / 2, "Schräge", ha="center", va="center", fontsize=7, color="#777")

    # Öffnungen
    for o in raum.oeffnungen:
        (ax1, ay1), (ax2, ay2) = o.endpunkte(raum)
        farbe = {"tuer": "#d62828", "balkontuer": "#7b2cbf", "fenster": "#0096c7", "schranktuer": "#999"}[o.typ]
        ax.plot([ax1, ax2], [ay1, ay2], color=farbe, lw=7, solid_capstyle="butt")
        if o.ist_tuer:
            z = g.tuer_schwenkbereich(o, raum)
            ax.add_patch(Rectangle((z[0], z[1]), z[2] - z[0], z[3] - z[1], fc=farbe, alpha=0.07, ec=farbe, ls=":"))

    # Möbel (Teppich zuerst)
    for m in sorted(layout.moebel, key=lambda m: (m.typ != "teppich", m.ist_deckenobjekt)):
        x1, y1, x2, y2 = m.rechteck
        farbe = FARBEN.get(m.typ, "#cccccc")
        if m.ist_deckenobjekt:          # Hängeleuchte: gestrichelter Kreis über allem
            from matplotlib.patches import Circle
            ax.add_patch(Circle((m.x, m.y), max(x2 - x1, 0.3) / 2, fc=farbe, alpha=0.35, ec="#b8860b", ls="--", lw=1.2))
            ax.text(m.x, m.y, m.name, ha="center", va="center", fontsize=5.5, color="#6b5000")
            continue
        if m.rund:
            from matplotlib.patches import Ellipse
            ax.add_patch(Ellipse((m.x, m.y), x2 - x1, y2 - y1, fc=farbe, ec="#333", lw=1))
        else:
            ax.add_patch(Rectangle((x1, y1), x2 - x1, y2 - y1, fc=farbe, ec="#333", lw=1, alpha=0.95))
        if m.typ == "bett":
            # Kopfteil hervorheben
            hx, hy = m.hinten
            if hy:
                yk = y2 if hy > 0 else y1
                ax.plot([x1, x2], [yk, yk], color="#5a4632", lw=4)
            else:
                xk = x2 if hx > 0 else x1
                ax.plot([xk, xk], [y1, y2], color="#5a4632", lw=4)
        if not m.ist_wandobjekt and m.typ not in ("pflanze", "teppich", "nachttisch", "stehleuchte", "tischleuchte"):
            vx, vy = m.vorne
            ax.add_patch(FancyArrow(m.x, m.y, vx * 0.25, vy * 0.25, width=0.02, head_width=0.09,
                                    head_length=0.07, color="#333"))
        groesse = 7 if min(x2 - x1, y2 - y1) > 0.4 else 5.5
        # Leuchte auf dem Nachttisch usw.: kein zweiter Name an derselben Stelle (sonst überlappt die Schrift)
        auf_anderem = any(o is not m and o.typ != "teppich" and not o.ist_wandobjekt and
                          o.rechteck[0] <= m.x <= o.rechteck[2] and o.rechteck[1] <= m.y <= o.rechteck[3] and
                          (o.rechteck[2] - o.rechteck[0]) * (o.rechteck[3] - o.rechteck[1]) > (x2 - x1) * (y2 - y1)
                          for o in layout.moebel)
        if auf_anderem:
            continue
        ax.text(m.x, m.y - 0.12 if not m.ist_wandobjekt else m.y, m.name, ha="center", va="center",
                fontsize=groesse, color="#111")
        if m.typ == "bett":
            _kissen(ax, m)
        elif m.typ == "schreibtisch":
            _stuhl(ax, m)
        elif m.typ == "sofa":
            px, py = g.personenpunkt(m)
            ax.plot(px, py, "o", ms=5, color="#2a9d8f")

    xs = [0, raum.breite] + [x for x, _ in (getattr(raum, "umriss", None) or [])]
    ys = [0, raum.tiefe] + [y for _, y in (getattr(raum, "umriss", None) or [])]
    ax.set_xlim(min(xs) - 0.3, max(xs) + 0.3)
    ax.set_ylim(min(ys) - 0.3, max(ys) + 0.3)
    ax.set_xticks([])
    ax.set_yticks([])
    for wand, (x, y) in {"unten": (raum.breite / 2, -0.2), "oben": (raum.breite / 2, raum.tiefe + 0.2),
                         "links": (-0.2, raum.tiefe / 2), "rechts": (raum.breite + 0.2, raum.tiefe / 2)}.items():
        hr = raum.himmelsrichtung(wand)
        ax.text(x, y, wand + (f" ({hr})" if hr else ""), ha="center", va="center", fontsize=7, color="#666",
                rotation=90 if wand in ("links", "rechts") else 0)
    ax.set_title(titel, fontsize=10)
    if eigene_figur:
        fig.tight_layout()
        if datei:
            fig.savefig(datei, dpi=140)
        if zeigen:
            plt.show()
        else:
            plt.close(fig)
    return ax


def zeichne_mehrere(ergebnisse, datei: Optional[str] = None, zeigen: bool = True):
    import matplotlib.pyplot as plt
    n = len(ergebnisse)
    raum = ergebnisse[0][0].raum
    fig, axs = plt.subplots(1, n, figsize=(5 * n, 5 * raum.tiefe / raum.breite + 0.8))
    if n == 1:
        axs = [axs]
    for i, ((lay, erg), ax) in enumerate(zip(ergebnisse, axs)):
        zeichne(lay, f"Variante {i + 1}: Score {erg.score:.1f}", ax=ax)
    fig.tight_layout()
    if datei:
        fig.savefig(datei, dpi=140)
    if zeigen:
        plt.show()
    else:
        plt.close(fig)


# ---------------------------------------------------------------------------------------------- Heute | Vorschlag
GEHFLAECHE, ABGESCHNITTEN = "#cfe8d5", "#f3c9c0"
NEU = "#1b7f5b"


def _dunkel(farbe: str) -> bool:
    r, gr, b = (int(farbe[i:i + 2], 16) for i in (1, 3, 5)) if farbe.startswith("#") and len(farbe) == 7 else (200, 200, 200)
    return 0.3 * r + 0.59 * gr + 0.11 * b < 100


def _beschriften(ax, m, px_je_m: float, raum=None, andere=()):
    """Name und Maße (cm, Breite × Tiefe wie im Text und in 3D) – quer, hochkant oder klein, je nachdem, was hineinpasst."""
    x1, y1, x2, y2 = m.rechteck
    b, h = (x2 - x1) * px_je_m, (y2 - y1) * px_je_m          # in Punkt (1/72 Zoll)
    masse = f"{m.breite * 100:.0f} × {m.tiefe * 100:.0f}"
    schrift = "#ffffff" if _dunkel(FARBEN.get(m.typ, "#cccccc")) else "#1c1a17"
    zeilen = [f"{m.name}\n{masse}", m.name]
    for text in zeilen:
        n, laengste = text.count("\n") + 1, max(len(t) for t in text.split("\n"))
        for groesse in (9.5, 8.5, 7.5, 6.5, 6.0):
            for breit, hoch, winkel in ((b, h, 0), (h, b, 90)):
                if laengste * groesse * 0.63 <= breit - 3 and n * groesse * 1.25 <= hoch - 2:
                    ax.text(m.x, m.y, text, ha="center", va="center", fontsize=groesse, color=schrift, rotation=winkel,
                            linespacing=1.15, zorder=7)
                    return
    # zu klein: Name daneben – dort, wo kein anderes Möbel und keine Wand im Weg ist
    halb, hoch = len(m.name) * 6.5 * 0.29 / px_je_m, 8.5 / px_je_m
    B, T = (raum.breite, raum.tiefe) if raum is not None else (ax.get_xlim()[1], ax.get_ylim()[1])
    mitte = min(max(m.x, halb + 0.05), B - halb - 0.05)
    stellen = [(mitte, y2 + 0.03 + hoch / 2), (mitte, y1 - 0.03 - hoch / 2), (x2 + 0.05 + halb, m.y), (x1 - 0.05 - halb, m.y)]

    def stoert(x, y):
        r = (x - halb, y - hoch / 2, x + halb, y + hoch / 2)
        aussen = max(0.0, -r[0]) + max(0.0, r[2] - B) + max(0.0, -r[1]) + max(0.0, r[3] - T)
        return aussen * 10 + sum(g.ueberlappung(r, o.rechteck) for o in andere if o is not m)
    x, y = min(stellen, key=lambda s: stoert(*s))
    ax.text(x, y, m.name, ha="center", va="center", fontsize=6.5, color="#4a443b", zorder=7)


TOTE_ECKE = 0.25      # m² – kleinere Reste zwischen Möbeln sind normal und werden nicht rot markiert


def _grosse_teile(maske, ab: float):
    """Nur zusammenhängende Flächen ab `ab` Zellen behalten."""
    import numpy as np
    try:
        from scipy.ndimage import label
    except ImportError:
        return maske
    teile, _ = label(maske)
    gross = np.bincount(teile.ravel()) >= ab
    gross[0] = False
    return gross[teile]


def _plan(ax, lay: Layout, titel: str, px_je_m: float, nummern: dict, wandnamen: dict, tuer_geschaetzt: bool, kamera=None,
          geschaetzte_waende=()):
    import numpy as np
    from matplotlib.patches import Circle, Ellipse, Polygon, Rectangle, Wedge
    raum = lay.raum
    B, T = raum.breite, raum.tiefe
    ax.set_aspect("equal")
    ax.set_xlim(-0.42, B + 0.42)
    ax.set_ylim(-0.42, T + 0.42)
    ax.axis("off")
    ax.add_patch(Rectangle((0, 0), B, T, fc="#faf6ee", ec="none", zorder=0))
    if raum.haupttuer is not None:              # wo man gehen kann (grün) und wo freier Boden abgeschnitten ist (rot)
        karte = g.laufkarte(lay)
        geht, frei = karte.gehflaeche(), ~karte.belegt()
        frei = _grosse_teile(frei & ~geht, TOTE_ECKE / (karte.zx * karte.zy)) | geht
        bild = np.zeros((karte.ny, karte.nx, 4))
        for maske, farbe in ((frei & ~geht, ABGESCHNITTEN), (geht, GEHFLAECHE)):
            bild[maske.T] = [int(farbe[i:i + 2], 16) / 255 for i in (1, 3, 5)] + [1.0]
        ax.imshow(bild, origin="lower", extent=(0, B, 0, T), interpolation="nearest", zorder=0.5, aspect="equal")
    umriss = getattr(raum, "umriss", None) or []
    if len(umriss) >= 3:
        ax.add_patch(Polygon(umriss, closed=True, fill=False, lw=1.2, ls="--", ec="#6b6255", zorder=5))
    ax.add_patch(Rectangle((0, 0), B, T, fill=False, lw=4, ec="#2b2b2b", zorder=5, joinstyle="miter"))
    for o in raum.oeffnungen:
        (xa, ya), (xb, yb) = o.endpunkte(raum)
        if o.typ == "tuer":
            farbe = "#e67e22" if tuer_geschaetzt else "#c0392b"
            ax.plot([xa, xb], [ya, yb], color="white", lw=6, solid_capstyle="butt", zorder=6)
            ax.plot([xa, xb], [ya, yb], color=farbe, lw=6, ls=(0, (1.2, 0.6)) if tuer_geschaetzt else "-", zorder=6.1,
                    solid_capstyle="butt", dash_capstyle="butt")
            z = g.tuer_schwenkbereich(o, raum)
            ecke = {"unten": ((z[0], 0), 0, 90), "oben": ((z[0], T), 270, 360), "links": ((0, z[1]), 0, 90),
                    "rechts": ((B, z[1]), 90, 180)}[o.wand]
            ax.add_patch(Wedge(ecke[0], min(o.breite, g.MAX_FLUEGEL), ecke[1], ecke[2], fc=farbe, alpha=0.10, ec=farbe, lw=0.8,
                               zorder=1))
            text = "Tür (geschätzt)" if tuer_geschaetzt else "Tür"
        else:
            farbe = {"balkontuer": "#7b2cbf", "fenster": "#0096c7"}.get(o.typ, "#9c8f7a")
            ax.plot([xa, xb], [ya, yb], color=farbe, lw=6, solid_capstyle="butt", zorder=6)
            text = {"balkontuer": "Balkontür", "fenster": "Fenster"}.get(o.typ, "")
        mx, my = o.mitte(raum)
        dx, dy = {"unten": (0, -0.17), "oben": (0, 0.17), "links": (-0.17, 0), "rechts": (0.17, 0)}[o.wand]
        ax.text(mx + dx, my + dy, text, ha="center", va="center", fontsize=7.5, color=farbe, fontweight="bold",
                rotation=90 if dx else 0, zorder=8)
    for wand, (x, y) in {"unten": (B / 2, -0.35), "oben": (B / 2, T + 0.35), "links": (-0.35, T / 2), "rechts": (B + 0.35, T / 2)}.items():
        laenge = raum.wandlaenge(wand)
        quer = {"links", "rechts"} if wand in ("unten", "oben") else {"unten", "oben"}
        ca = "≈ " if quer & set(geschaetzte_waende) else ""
        name = wandnamen.get(wand, wand)
        ax.text(x, y, f"{name} · {ca}{laenge:.2f} m".replace(".", ",") if wand in ("unten", "links") else name, ha="center", va="center",
                fontsize=7.5, color="#6b6255", rotation=90 if wand in ("links", "rechts") else 0, zorder=8)
    if kamera is not None:
        ax.plot(*kamera, marker="o", ms=5, color="#333", mec="white", zorder=9)
        ax.text(kamera[0] + 0.07, kamera[1], "Foto", fontsize=6.5, color="#333", va="center", zorder=9)
    for m in sorted(lay.moebel, key=lambda m: (m.typ != "teppich", m.ist_deckenobjekt, m.ist_wandobjekt, m.typ in FLACH_KLEIN)):
        x1, y1, x2, y2 = m.rechteck
        farbe = FARBEN.get(m.typ, "#cccccc")
        if m.ist_deckenobjekt:
            ax.add_patch(Circle((m.x, m.y), max(x2 - x1, 0.3) / 2, fill=False, ec="#b8860b", ls=":", lw=1.1, zorder=8))
            ax.text(m.x, m.y, m.name.replace("Pendelleuchte", "Decken-\nlampe"), ha="center", va="center", fontsize=5.8, color="#8a6508", zorder=8)
            continue
        neu = m.name in nummern
        rand = dict(ec=NEU if neu else "#4a443b", lw=2.2 if neu else 1.0)
        if m.typ == "tischleuchte":                      # klein, damit der Name des Tisches lesbar bleibt
            ax.add_patch(Circle((m.x, m.y), 0.08, fc=farbe, zorder=4, ec="#4a443b", lw=0.8))
            continue
        if m.rund:
            ax.add_patch(Ellipse((m.x, m.y), x2 - x1, y2 - y1, fc=farbe, zorder=4, **rand))
        else:
            ax.add_patch(Rectangle((x1, y1), x2 - x1, y2 - y1, fc=farbe, zorder=3, **rand))
        if m.typ in FLACH_KLEIN:
            continue
        hx, hy = m.hinten
        if not m.ist_wandobjekt and not m.rund:                  # dunkle Kante = Kopfteil / Rücken
            k = {(0, 1): ((x1, x2), (y2, y2)), (0, -1): ((x1, x2), (y1, y1)), (1, 0): ((x2, x2), (y1, y2)), (-1, 0): ((x1, x1), (y1, y2))}[(hx, hy)]
            if m.typ != "schreibtisch":
                ax.plot(*k, color="#4d3b2a", lw=3, zorder=4, solid_capstyle="butt")
        if m.typ == "bett":
            lang, tief = m.breite - 0.22, 0.3
            cx, cy = m.x + hx * (m.tiefe / 2 - 0.24), m.y + hy * (m.tiefe / 2 - 0.24)
            w, h = (lang, tief) if hy else (tief, lang)
            ax.add_patch(Rectangle((cx - w / 2, cy - h / 2), w, h, fc="#fffaf2", ec="#8a7457", lw=0.8, zorder=4))
        elif m.typ == "schreibtisch" and not any(k.typ == "stuhl" and k.gehoert_zu == m.name for k in lay.moebel):
            _stuhl(ax, m)
        if not m.ist_wandobjekt:
            _beschriften(ax, m, px_je_m, raum, [o for o in lay.moebel if o.typ not in FLACH_KLEIN and not o.ist_deckenobjekt])
        if neu:
            ax.text(x1, y2, str(nummern[m.name]), fontsize=7.5, color="white", fontweight="bold", ha="center", va="center",
                    zorder=10, bbox=dict(boxstyle="circle,pad=0.22", fc=NEU, ec="white", lw=0.8))
    ax.set_title(titel, fontsize=12, fontweight="bold", color="#2b2b2b", loc="left", pad=6)


FLACH_KLEIN = {"tischleuchte", "teppich"}


PLAN_ZOLL_APP = 4.6     # Zoll für die längere Seite eines Plans in der App: kleiner gezeichnet = größere Schrift auf dem
                        # Bildschirm (Bild wird auf die Spaltenbreite skaliert; mit 7,2 Zoll war sie kaum lesbar)


def zeichne_plan(layout: Layout, datei: Optional[str] = None, titel: str = "", nummern: Optional[dict] = None, wandnamen: Optional[dict] = None,
                 tuer_geschaetzt: bool = False, kamera=None, geschaetzte_waende=(), zoll: float = 7.2):
    """Ein Grundriss im selben Stil wie zeichne_vergleich (für „Leeres Zimmer einrichten“: Nummern = Einkaufsliste).
    zoll: Größe der längeren Seite – gleich groß gezeichnete Pläne desselben Raums haben denselben Maßstab."""
    import matplotlib.pyplot as plt
    B, T = layout.raum.breite + 0.84, layout.raum.tiefe + 0.84
    s = min(zoll / B, zoll / T)
    fig = plt.figure(figsize=(B * s, T * s + 0.45), facecolor="white")
    ax = fig.add_axes([0, 0, 1, T * s / (T * s + 0.45)])
    _plan(ax, layout, titel, s * 72, nummern or {}, wandnamen or {}, tuer_geschaetzt, kamera, geschaetzte_waende)
    if datei:
        fig.savefig(datei, dpi=150)
    plt.close(fig)
    return datei


def zeichne_paar(heute: Layout, vorschlag: Layout, nummern: dict, dateien: tuple[str, str], titel=("Heute", "Vorschlag"),
                 wandnamen: Optional[dict] = None, tuer_geschaetzt: bool = False, kamera=None, geschaetzte_waende=(),
                 zoll: float = PLAN_ZOLL_APP) -> tuple[str, str]:
    """Heute und Vorschlag als ZWEI Bilder in gleicher Größe und gleichem Maßstab – die App stellt sie nebeneinander (auf
    schmalen Bildschirmen untereinander); die Legende steht dort als Text darunter. zeichne_vergleich bleibt fürs Herunterladen."""
    zeichne_plan(heute, dateien[0], titel[0], {}, wandnamen, tuer_geschaetzt, kamera, geschaetzte_waende, zoll)
    zeichne_plan(vorschlag, dateien[1], titel[1], nummern, wandnamen, tuer_geschaetzt, None, geschaetzte_waende, zoll)
    return dateien


def zeichne_vergleich(heute: Layout, vorschlag: Layout, nummern: dict, datei: Optional[str] = None, titel=("Heute", "Vorschlag"),
                      wandnamen: Optional[dict] = None, tuer_geschaetzt: bool = False, kamera=None, geschaetzte_waende=()):
    """Beide Grundrisse im selben Maßstab: breite Zimmer untereinander, hohe nebeneinander. nummern: Möbelname → Nummer in der
    Liste „Umstellen“ (grün umrandet). Grüner Boden = begehbar mit 60 cm, rötlich = frei, aber abgeschnitten."""
    import matplotlib.pyplot as plt
    B, T = heute.raum.breite + 0.84, heute.raum.tiefe + 0.84
    unter = B > 1.15 * T
    s = min(7.6 / B, 4.4 / T) if unter else min(4.4 / B, 7.6 / T)            # Zoll je Meter
    kopf, fuss = 0.42, 0.42
    groesse = (B * s, 2 * (T * s + kopf) + fuss) if unter else (2 * B * s, T * s + kopf + fuss)
    fig = plt.figure(figsize=groesse, facecolor="white")
    W, H = groesse
    plaetze = ([(0, fuss + T * s + kopf, B * s, T * s), (0, fuss, B * s, T * s)] if unter else
               [(0, fuss, B * s, T * s), (B * s, fuss, B * s, T * s)])
    for (x, y, w, h), lay, t, nr, kam in zip(plaetze, (heute, vorschlag), titel, ({}, nummern), (kamera, None)):
        ax = fig.add_axes([x / W, y / H, w / W, h / H])
        _plan(ax, lay, t, s * 72, nr, wandnamen or {}, tuer_geschaetzt, kam, geschaetzte_waende)
    from matplotlib.patches import Rectangle
    ax = fig.add_axes([0, 0, 1, fuss / H * 0.8])
    ax.axis("off")
    ax.set_xlim(0, W)
    ax.set_ylim(0, 1)
    x = 0.15
    for farbe, rand, text in ((GEHFLAECHE, "none", "begehbar (60 cm)"), (ABGESCHNITTEN, "none", "frei, aber zu eng"), ("white", NEU, "umgestellt")):
        ax.add_patch(Rectangle((x, 0.3), 0.2, 0.42, fc=farbe, ec=rand, lw=2))
        ax.text(x + 0.27, 0.5, text, fontsize=8, va="center", color="#4a443b")
        x += 0.42 + len(text) * 0.075
    if datei:
        fig.savefig(datei, dpi=150)
    plt.close(fig)
    return datei
