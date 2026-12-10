"""Geometrie-Hilfen (Rechtecke, Zonen vor Öffnungen/Möbeln, Winkel, Laufweg-Raster)."""
from __future__ import annotations

import math
from collections import deque
from typing import Iterable, Optional

from .models import ROT_VEC, WALL_NORMAL, Furniture, Opening, Room

Rect = tuple[float, float, float, float]
Point = tuple[float, float]

VEC_WALL = {(0, 1): "top", (0, -1): "bottom", (1, 0): "right", (-1, 0): "left"}


# ---------------------------------------------------------------- Rechtecke
def area(r: Rect) -> float:
    return max(0.0, r[2] - r[0]) * max(0.0, r[3] - r[1])


def overlap(a: Rect, b: Rect) -> float:
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return w * h if (w > 0 and h > 0) else 0.0


def inside(r: Rect, room: Room, tol: float = 0.0) -> bool:
    return r[0] >= -tol and r[1] >= -tol and r[2] <= room.width + tol and r[3] <= room.depth + tol


def outside_share(zone: Rect, room: Room) -> float:
    a = area(zone)
    if a <= 0:
        return 0.0
    return 1.0 - overlap(zone, (0.0, 0.0, room.width, room.depth)) / a


def rect_distance(a: Rect, b: Rect) -> float:
    dx = max(0.0, max(a[0], b[0]) - min(a[2], b[2]))
    dy = max(0.0, max(a[1], b[1]) - min(a[3], b[3]))
    return math.hypot(dx, dy)


def center(r: Rect) -> Point:
    return ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)


# ---------------------------------------------------------------- Zonen an Möbeln
def strip(f: Furniture, direction: tuple[int, int], depth: float, extra: float = 0.0) -> Rect:
    """Streifen der Tiefe `depth` an der Seite `direction` eines Möbels (quer um `extra` verbreitert)."""
    x1, y1, x2, y2 = f.rect
    dx, dy = direction
    if dy > 0:
        return (x1 - extra, y2, x2 + extra, y2 + depth)
    if dy < 0:
        return (x1 - extra, y1 - depth, x2 + extra, y1)
    if dx > 0:
        return (x2, y1 - extra, x2 + depth, y2 + extra)
    return (x1 - depth, y1 - extra, x1, y2 + extra)


def side_vectors(f: Furniture) -> tuple[tuple[int, int], tuple[int, int]]:
    """(links, rechts) aus Sicht des Möbels (Blick nach vorne)."""
    fx, fy = f.front
    return (-fy, fx), (fy, -fx)


def side_strip(f: Furniture, side: str, depth: float, skip_back: float = 0.0) -> Rect:
    """Streifen links/rechts entlang der Längsseite; `skip_back` m am Rückende ausgespart (z. B. Nachttische)."""
    left, right = side_vectors(f)
    r = strip(f, left if side == "left" else right, depth)
    if skip_back <= 0:
        return r
    bx, by = f.back
    x1, y1, x2, y2 = r
    if by > 0:
        y2 -= skip_back
    elif by < 0:
        y1 += skip_back
    elif bx > 0:
        x2 -= skip_back
    else:
        x1 += skip_back
    return (x1, y1, x2, y2)


def gap_to_wall(f: Furniture, room: Room, direction: tuple[int, int]) -> float:
    x1, y1, x2, y2 = f.rect
    dx, dy = direction
    if dy > 0:
        return room.depth - y2
    if dy < 0:
        return y1
    if dx > 0:
        return room.width - x2
    return x1


def wall_in_direction(direction: tuple[int, int]) -> str:
    return VEC_WALL[direction]


def span_on_wall(f: Furniture, wall: str) -> tuple[float, float]:
    x1, y1, x2, y2 = f.rect
    return (x1, x2) if wall in ("bottom", "top") else (y1, y2)


def openings_on_wall(room: Room, wall: str, a: float, b: float, kinds: Optional[Iterable] = None) -> list[Opening]:
    res = []
    for o in room.openings:
        if o.wall != wall:
            continue
        if kinds is not None and o.kind not in kinds:
            continue
        if min(b, o.end) - max(a, o.offset) > 0:
            res.append(o)
    return res


# ---------------------------------------------------------------- Öffnungen
def opening_center(o: Opening, room: Room) -> Point:
    m = o.offset + o.width / 2
    return {"bottom": (m, 0.0), "top": (m, room.depth), "left": (0.0, m), "right": (room.width, m)}[o.wall]


def zone_in_front(o: Opening, room: Room, depth: float, margin: float = 0.0) -> Rect:
    """Rechteck direkt vor einer Öffnung (ins Rauminnere), quer um `margin` je Seite verbreitert."""
    a, b = o.offset - margin, o.end + margin
    if o.wall == "bottom":
        return (a, 0.0, b, depth)
    if o.wall == "top":
        return (a, room.depth - depth, b, room.depth)
    if o.wall == "left":
        return (0.0, a, depth, b)
    return (room.width - depth, a, room.width, b)


def door_swing(o: Opening, room: Room, max_leaf: float) -> Optional[Rect]:
    if o.swing != "inward":
        return None
    return zone_in_front(o, room, min(o.width, max_leaf))


def door_strip(o: Opening, room: Room, extra: float) -> Rect:
    """Flucht der Tür quer durch den ganzen Raum."""
    length = room.depth if o.wall in ("bottom", "top") else room.width
    return zone_in_front(o, room, length, extra)


def point_in_front(o: Opening, room: Room, dist: float) -> Point:
    cx, cy = opening_center(o, room)
    nx, ny = WALL_NORMAL[o.wall]
    return (cx + nx * dist, cy + ny * dist)


# ---------------------------------------------------------------- Winkel / Linien
def angle_to(origin: Point, gaze: tuple[float, float], target: Point) -> float:
    vx, vy = target[0] - origin[0], target[1] - origin[1]
    n = math.hypot(vx, vy)
    if n < 1e-9:
        return 0.0
    c = (vx * gaze[0] + vy * gaze[1]) / (n * math.hypot(*gaze))
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


def segment_hits_rect(p: Point, q: Point, r: Rect) -> bool:
    """Liang-Barsky: schneidet die Strecke p–q das Rechteck r?"""
    x0, y0 = p
    dx, dy = q[0] - x0, q[1] - y0
    t0, t1 = 0.0, 1.0
    for pk, qk in ((-dx, x0 - r[0]), (dx, r[2] - x0), (-dy, y0 - r[1]), (dy, r[3] - y0)):
        if abs(pk) < 1e-12:
            if qk < 0:
                return False
        else:
            t = qk / pk
            if pk < 0:
                t0 = max(t0, t)
            else:
                t1 = min(t1, t)
            if t0 > t1:
                return False
    return True


def occupant(f: Furniture, kind: str, o: dict) -> tuple[Point, tuple[float, float]]:
    """Wo sitzt/liegt/steht die Person und wohin schaut sie? (Punkt, Blickvektor). `o` = defaults["occupant"]."""
    fx, fy = ROT_VEC[f.rotation]
    if kind == "bed":                 # Kopf am Kopfteil, Blick zum Fußende
        d = f.depth * o["bed_head_share"]
        return (f.x - fx * d, f.y - fy * d), (fx, fy)
    if kind == "seat_back":           # Schreibtisch: Person sitzt an der Rückseite
        d = f.depth / 2 + o["seat_back_gap_m"]
        return (f.x - fx * d, f.y - fy * d), (fx, fy)
    if kind == "stand_front":         # Herd/Waschbecken: Person steht davor und schaut zum Gerät
        d = f.depth / 2 + o["stand_front_gap_m"]
        return (f.x + fx * d, f.y + fy * d), (-fx, -fy)
    d = o["seat_front_shift_m"]       # seat_front (Sofa, Sessel, WC)
    return (f.x + fx * d, f.y + fy * d), (fx, fy)


# ---------------------------------------------------------------- Laufweg-Raster
def free_grid(room: Room, obstacles: list[Rect], radius: float, step: float):
    """Raster der Zellmittelpunkte, an denen eine Person (Radius `radius`) stehen kann."""
    import numpy as np
    nx = max(1, int(round(room.width / step)))
    ny = max(1, int(round(room.depth / step)))
    cx = (np.arange(nx) + 0.5) * (room.width / nx)
    cy = (np.arange(ny) + 0.5) * (room.depth / ny)
    X, Y = np.meshgrid(cx, cy, indexing="ij")
    free = (X >= radius - 1e-9) & (Y >= radius - 1e-9) & (X <= room.width - radius + 1e-9) & \
           (Y <= room.depth - radius + 1e-9)
    r2 = radius * radius - 1e-9
    for r in obstacles:
        dx = np.maximum(np.maximum(r[0] - X, 0.0), X - r[2])
        dy = np.maximum(np.maximum(r[1] - Y, 0.0), Y - r[3])
        free &= (dx * dx + dy * dy) >= r2
    return free, cx, cy


def reachable_cells(free, cx, cy, start: Point, snap: float):
    """Breitensuche ab dem freien Rasterpunkt, der `start` am nächsten liegt (max. `snap` m entfernt)."""
    import numpy as np
    nx, ny = free.shape
    seen = np.zeros_like(free)
    dist = np.hypot(cx[:, None] - start[0], cy[None, :] - start[1])
    dist = np.where(free, dist, np.inf)
    k = int(np.argmin(dist))
    best = (k // ny, k % ny)
    if not np.isfinite(dist[best]) or dist[best] > snap:
        return seen
    try:                                   # schnell (C), falls scipy installiert ist
        from scipy.ndimage import label
        lab, _ = label(free)
        return lab == lab[best]
    except ImportError:
        pass
    q = deque([best])
    seen[best] = True
    fl = free.tolist()
    sl = seen.tolist()
    while q:
        i, j = q.popleft()
        for a, b in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
            if 0 <= a < nx and 0 <= b < ny and fl[a][b] and not sl[a][b]:
                sl[a][b] = True
                q.append((a, b))
    return np.array(sl, dtype=bool)


def zone_reached(seen, cx, cy, zone: Rect, margin: float) -> bool:
    import numpy as np
    ix = np.where((cx >= zone[0] - margin) & (cx <= zone[2] + margin))[0]
    iy = np.where((cy >= zone[1] - margin) & (cy <= zone[3] + margin))[0]
    if len(ix) == 0 or len(iy) == 0:
        return False
    return bool(seen[np.ix_(ix, iy)].any())
