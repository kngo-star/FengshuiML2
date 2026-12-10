"""Grundriss-Zeichnung (matplotlib): Möbel, Türaufschlag, Fenster-Sperrzonen, Eingangsbereich."""
from __future__ import annotations

import math
from typing import Optional

from . import geometry as g
from .models import Layout, OpeningKind
from .rules import Config, load_config

FARBEN = {"bett": "#c9b28f", "schrank": "#8d6e63", "kommode": "#a1887f", "regal": "#a1887f", "sofa": "#7f9cb0",
          "sessel": "#9fb4c4", "schreibtisch": "#b0a27f", "esstisch": "#b49a6c", "stuhl": "#d7ccc8",
          "pflanze": "#7cb342", "stehleuchte": "#ffd54f", "tischleuchte": "#ffe082", "teppich": "#efe6da",
          "tv": "#616161", "herd": "#e57373", "spuele": "#64b5f6", "kuehlschrank": "#90caf9",
          "arbeitsplatte": "#cfd8dc", "wc": "#eceff1", "waschbecken": "#b3e5fc", "dusche": "#b2ebf2",
          "badewanne": "#b2ebf2", "nachttisch": "#bcaaa4", "couchtisch": "#bcaaa4"}


def draw(layout: Layout, ax=None, title: Optional[str] = None, cfg: Optional[Config] = None, zones: bool = True):
    import matplotlib.pyplot as plt
    from matplotlib.patches import Arc, Rectangle
    cfg = cfg or load_config()
    room = layout.room
    if ax is None:
        _, ax = plt.subplots(figsize=(6, 6 * room.depth / room.width + 0.6))
    ax.add_patch(Rectangle((0, 0), room.width, room.depth, fill=False, lw=3, color="#333"))
    if zones:
        wf = cfg.rule("H-WINDOW-FRONT").params
        en = cfg.rule("H-ENTRANCE").params
        for w in room.windows:
            z = g.zone_in_front(w, room, wf["depth_m"])
            ax.add_patch(Rectangle(z[:2], z[2] - z[0], z[3] - z[1], color="#64b5f6", alpha=0.15, lw=0))
        d = room.main_door
        if d is not None:
            z = g.zone_in_front(d, room, en["depth_m"], en["side_margin_m"])
            ax.add_patch(Rectangle(z[:2], z[2] - z[0], z[3] - z[1], color="#ef9a9a", alpha=0.15, lw=0))
    leaf = cfg.rule("H-DOOR-SWING").params["max_leaf_m"]
    for o in room.openings:
        (cx, cy) = g.opening_center(o, room)
        horiz = o.wall in ("bottom", "top")
        a0, a1 = o.offset, o.end
        if o.is_window:
            col = "#1e88e5"
            if horiz:
                ax.plot([a0, a1], [cy, cy], color=col, lw=6)
            else:
                ax.plot([cx, cx], [a0, a1], color=col, lw=6)
        if o.is_door:
            col = "#e53935" if o.kind == OpeningKind.DOOR else "#1e88e5"
            if horiz:
                ax.plot([a0, a1], [cy, cy], color="white", lw=4)
            else:
                ax.plot([cx, cx], [a0, a1], color="white", lw=4)
            r = min(o.width, leaf)
            hinge = {"bottom": (a0, 0), "top": (a0, room.depth), "left": (0, a0), "right": (room.width, a0)}[o.wall]
            start = {"bottom": 0, "top": 270, "left": 0, "right": 90}[o.wall]
            ax.add_patch(Arc(hinge, 2 * r, 2 * r, theta1=start, theta2=start + 90, color=col, lw=1.2, ls="--"))
    for f in sorted(layout.furniture, key=lambda f: f.type != "teppich"):
        x1, y1, x2, y2 = f.rect
        ax.add_patch(Rectangle((x1, y1), x2 - x1, y2 - y1, facecolor=FARBEN.get(f.type, "#ccc"),
                               edgecolor="#333" if f.type != "teppich" else "#bbb", lw=1.2 if not f.existing else 2.2,
                               ls="-" if not f.existing else "--", alpha=0.95 if f.type != "teppich" else 0.7))
        if f.type not in ("teppich", "tischleuchte"):
            fx, fy = f.front
            ax.annotate("", xy=(f.x + fx * 0.25, f.y + fy * 0.25), xytext=(f.x, f.y),
                        arrowprops=dict(arrowstyle="->", color="#333", lw=0.8))
            size = 7 if (x2 - x1) * (y2 - y1) > 0.5 else 5.5
            ax.text(f.x, f.y, f.name, ha="center", va="center", fontsize=size)
    ax.set_xlim(-0.2, room.width + 0.2)
    ax.set_ylim(-0.2, room.depth + 0.2)
    ax.set_aspect("equal")
    ax.set_title(title or room.room_type, fontsize=10)
    ax.tick_params(labelsize=7)
    return ax


def save(layout: Layout, path: str, title: Optional[str] = None, cfg: Optional[Config] = None) -> str:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ax = draw(layout, title=title, cfg=cfg)
    ax.figure.tight_layout()
    ax.figure.savefig(path, dpi=130)
    plt.close(ax.figure)
    return path


def save_many(layouts: list[tuple[Layout, str]], path: str, cfg: Optional[Config] = None) -> str:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    n = len(layouts)
    cols = min(3, n)
    rows = math.ceil(n / cols)
    fig, axes = plt.subplots(rows, cols, figsize=(5.2 * cols, 5.6 * rows), squeeze=False)
    for ax, (lay, title) in zip(axes.flat, layouts):
        draw(lay, ax=ax, title=title, cfg=cfg)
    for ax in list(axes.flat)[n:]:
        ax.axis("off")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path
