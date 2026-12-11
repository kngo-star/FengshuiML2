"""
Prüffunktionen (Auswertungslogik). Jede Funktion bekommt das Layout, die `params` aus rules.json und die
Konfiguration und liefert

    None              → Regel ist hier nicht aktiv (z. B. kein Herd im Raum, keine Tür bekannt)
    []                → aktiv und erfüllt
    [Violation, …]    → verletzt; penalty 0..1 je Befund (die Regel-Strafe ist min(1, Summe))

Keine Maße im Code: alle Schwellen kommen aus `params` (rules.json) oder dem Möbelkatalog (furniture.json).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, Optional

from . import geometry as g
from .models import WALL_DE, Furniture, Layout, OpeningKind


@dataclass
class Violation:
    penalty: float
    message: str
    furniture: str = ""


CheckFn = Callable[[Layout, dict, "object"], Optional[list[Violation]]]
CHECKS: dict[str, CheckFn] = {}


def check(name: str):
    def deco(fn):
        CHECKS[name] = fn
        return fn
    return deco


REPORT_EPS = 0.02   # numerisches Rauschen: kleinere Strafen werden nicht gemeldet (keine Fachregel)


def _clamp(v: float) -> float:
    return max(0.0, min(1.0, v))


def _floor(layout: Layout, cfg) -> list[Furniture]:
    """Möbel, die auf dem Boden im Weg stehen (ohne Teppich, Tischleuchte …)."""
    return [f for f in layout.furniture if cfg.catalog.is_floor(f.type)]


def _children(layout: Layout, parent: Furniture) -> set[str]:
    return {f.name for f in layout.furniture if f.parent == parent.name}


def _blocked_share(layout: Layout, cfg, zone: g.Rect, ignore: set[str]) -> float:
    a = g.area(zone)
    if a <= 0:
        return 0.0
    blocked = g.outside_share(zone, layout.room) * a
    for f in _floor(layout, cfg):
        if f.name not in ignore:
            blocked += g.overlap(zone, f.rect)
    return _clamp(blocked / a)


def _de(wall: str) -> str:
    return WALL_DE.get(wall, wall)


# ====================================================================== HARTE CONSTRAINTS
@check("inside_room")
def inside_room(layout, p, cfg):
    return [Violation(1.0, f"{f.name} ragt aus dem Raum", f.name)
            for f in layout.furniture if not g.inside(f.rect, layout.room, p["tolerance_m"])]


@check("no_overlap")
def no_overlap(layout, p, cfg):
    res = []
    floor = _floor(layout, cfg)
    for i, a in enumerate(floor):
        for b in floor[i + 1:]:
            if a.parent == b.name or b.parent == a.name:
                if "stuhl" in (a.type, b.type):
                    continue                      # Stuhl darf ein Stück unter seinen Tisch
            ov = g.overlap(a.rect, b.rect)
            if ov > p["tolerance_m2"]:
                res.append(Violation(1.0, f"{a.name} überlappt {b.name} ({ov:.2f} m²)", a.name))
    return res


@check("door_swing_clear")
def door_swing_clear(layout, p, cfg):
    doors = layout.room.doors
    if not doors:
        return None
    res = []
    for d in doors:
        zone = g.door_swing(d, layout.room, p["max_leaf_m"])
        if zone is None:
            continue
        for f in _floor(layout, cfg):
            if g.overlap(zone, f.rect) > p["min_overlap_m2"]:
                res.append(Violation(1.0, f"{f.name} steht im Aufschlag der Tür (Wand {_de(d.wall)})", f.name))
    return res


@check("entrance_clear")
def entrance_clear(layout, p, cfg):
    d = layout.room.main_door
    if d is None:
        return None
    zone = g.zone_in_front(d, layout.room, p["depth_m"], p["side_margin_m"])
    return [Violation(1.0, f"{f.name} steht im Eingangsbereich (Wand {_de(d.wall)})", f.name)
            for f in _floor(layout, cfg) if g.overlap(zone, f.rect) > p["min_overlap_m2"]]


@check("window_front_clear")
def window_front_clear(layout, p, cfg):
    wins = layout.room.windows
    if not wins:
        return None
    res = []
    for w in wins:
        zone = g.zone_in_front(w, layout.room, p["depth_m"])
        if w.kind == OpeningKind.BALCONY_DOOR:
            limit, why = 0.0, "vor der Balkontür (Durchgang)"
        elif w.sill_height is not None:
            limit, why = w.sill_height + p["sill_tolerance_m"], f"höher als die Brüstung ({w.sill_height:.2f} m)"
        else:
            limit, why = p["free_height_unknown_sill_m"], f"höher als {p['free_height_unknown_sill_m']:.2f} m (Brüstung unbekannt)"
        for f in _floor(layout, cfg):
            if g.overlap(zone, f.rect) <= p["min_overlap_m2"]:
                continue
            if f.type in p["banned_types"]:
                res.append(Violation(1.0, f"{f.name} steht vor dem Fenster (Wand {_de(w.wall)}) – "
                                          f"{cfg.catalog.label(f.type)} nie vor ein Fenster", f.name))
            elif cfg.catalog.type_info(f.type).get("window_ok") and w.kind != OpeningKind.BALCONY_DOOR:
                continue
            elif f.height > limit:
                res.append(Violation(1.0, f"{f.name} ({f.height:.2f} m) steht {why}, Wand {_de(w.wall)}", f.name))
    return res


def _access_zones(f: Furniture, layout: Layout, cfg, depth: float, head_skip: float) -> list[list[g.Rect]]:
    """Zugangszonen je Möbel: Liste von Alternativen (eine davon muss erreichbar sein). Bett bei Paaren: beide Seiten."""
    acc = cfg.catalog.type_info(f.type).get("access", "none")
    if acc == "sides":
        skip = head_skip if any(c.type == "nachttisch" for c in layout.furniture if c.parent == f.name) else 0.0
        zl, zr = g.side_strip(f, "left", depth, skip), g.side_strip(f, "right", depth, skip)
        return [[zl], [zr]] if layout.profile.couple else [[zl, zr]]
    if acc == "front":
        return [[g.strip(f, f.front, depth)]]
    if acc == "back":
        return [[g.strip(f, f.back, depth)]]
    if acc == "front_or_sides":
        left, right = g.side_vectors(f)
        return [[g.strip(f, f.front, depth), g.strip(f, left, depth), g.strip(f, right, depth)]]
    if acc == "around":
        return [[g.strip(f, d, depth) for d in ((0, 1), (0, -1), (1, 0), (-1, 0))]]
    return []


@check("walkways")
def walkways(layout, p, cfg):
    room = layout.room
    door = room.main_door
    if door is None:
        return None
    radius = p["min_width_m"] / 2 - p["tolerance_m"]      # Messtoleranz: Raster trifft exakte Gangbreiten sonst nie
    floor = _floor(layout, cfg)
    # Stühle an Tisch/Schreibtisch werden beim Benutzen weggeschoben → kein Hindernis für Laufwege
    movable = set(p["movable_child_types"])
    obstacles = [f.rect for f in floor if not (f.parent and f.type in movable)]
    free, cx, cy = g.free_grid(room, obstacles, radius, p["grid_m"])
    start = g.point_in_front(door, room, radius + p["grid_m"])
    seen = g.reachable_cells(free, cx, cy, start, snap=radius + 2 * p["grid_m"])
    margin = p["grid_m"] / 2
    res = []
    if not seen.any():
        return [Violation(1.0, f"Direkt hinter der Tür ist kein {p['min_width_m'] * 100:.0f}-cm-Durchgang frei")]
    for f in floor:
        if f.parent and cfg.catalog.type_info(f.type).get("access", "none") == "none":
            continue
        for alternatives in _access_zones(f, layout, cfg, p["access_depth_m"], p["bed_head_skip_m"]):
            if not any(g.zone_reached(seen, cx, cy, z, margin) for z in alternatives):
                res.append(Violation(1.0, f"{f.name} ist von der Tür aus nicht mit {p['min_width_m'] * 100:.0f} cm "
                                          "Durchgang erreichbar", f.name))
                break
    for o in room.doors:
        if o is door:
            continue
        z = g.zone_in_front(o, room, p["access_depth_m"])
        if not g.zone_reached(seen, cx, cy, z, margin):
            res.append(Violation(1.0, f"Die {'Balkontür' if o.kind == OpeningKind.BALCONY_DOOR else 'zweite Tür'} "
                                      f"(Wand {_de(o.wall)}) ist nicht erreichbar"))
    return res


@check("front_clearance")
def front_clearance(layout, p, cfg):
    res, active = [], False
    for f in _floor(layout, cfg):
        info = cfg.catalog.type_info(f.type)
        item = cfg.catalog.items.get(f.item_id, {}) if f.item_id else {}
        for key, direction, what in (("front_clearance", f.front, "vor"), ("back_clearance", f.back, "hinter")):
            depth = item.get(key, info.get(key))          # Stück-Wert (z. B. Schiebetüren) vor Typ-Wert
            if not depth:
                continue
            active = True
            share = _blocked_share(layout, cfg, g.strip(f, direction, depth), {f.name} | _children(layout, f))
            if share > p["max_blocked_share"]:
                res.append(Violation(_clamp(share), f"{what} {f.name} sind {share:.0%} der {depth * 100:.0f}-cm-"
                                                    "Nutzfläche verstellt", f.name))
    return res if active else None


@check("against_wall")
def against_wall(layout, p, cfg):
    subj = [f for f in layout.furniture if f.type in p["types"] and not f.parent]
    if not subj:
        return None
    res = []
    for f in subj:
        gap = g.gap_to_wall(f, layout.room, f.back)
        if gap > p["max_gap_m"]:
            res.append(Violation(1.0, f"{f.name} steht {gap:.2f} m vor der Wand statt daran", f.name))
    return res


# ---------------------------------------------------------------------- Platz / Raumauslastung
def _occupancy_items(layout: Layout, cfg, ignore_types) -> list[Furniture]:
    return [f for f in _floor(layout, cfg) if f.type not in ignore_types]


def occupancy_share(layout: Layout, cfg, ignore_types=()) -> float:
    """Anteil der Bodenfläche, den Möbel belegen (0..1). Teppiche/Tischleuchten zählen nicht."""
    area = layout.room.area
    used = sum(g.area(f.rect) for f in _occupancy_items(layout, cfg, ignore_types))
    return used / area if area > 0 else 1.0


def max_occupancy(room_type: str, p: dict) -> float:
    return p.get("by_room", {}).get(room_type, p["max_share"])


@check("floor_occupancy")
def floor_occupancy(layout, p, cfg):
    """Buch OR-04 / WZ-21: Auch zu viele Möbel sind Unordnung – Platzgefühl und Wege vor Vollständigkeit.
    Harte Obergrenze: Möbel dürfen höchstens `max_share` der Bodenfläche belegen."""
    items = _occupancy_items(layout, cfg, p.get("ignore_types", ()))
    if not items:
        return None
    share = occupancy_share(layout, cfg, p.get("ignore_types", ()))
    limit = max_occupancy(layout.room.room_type, p)
    if share > limit + 1e-9:
        biggest = max(items, key=lambda f: g.area(f.rect))
        return [Violation(1.0, f"Möbel belegen {share:.0%} der Bodenfläche (Grenze {limit:.0%}) – Raum wäre "
                               "überfüllt", biggest.name)]
    return []


def _mattress_width(f: Furniture, cfg, frame_m: float) -> float:
    item = cfg.catalog.items.get(f.item_id, {}) if f.item_id else {}
    return item.get("mattress_width", f.width - frame_m)


@check("bed_fits_sleepers")
def bed_fits_sleepers(layout, p, cfg):
    """Buch SZ-25/SZ-53: Paare schlafen zusammen in einem Bett, von beiden Seiten zugänglich – das Bett muss
    für die Zahl der Schläfer breit genug sein (Mindestbreiten in params, keine Maße im Code)."""
    beds = _subjects(layout, ("bett",))
    if not beds:
        return None
    need = p["min_mattress_m"].get(str(layout.profile.sleepers_n), p["min_mattress_m"]["1"])
    res = []
    for b in beds:
        mw = _mattress_width(b, cfg, p["frame_m"])
        if mw + 1e-9 < need:
            res.append(Violation(1.0, f"{b.name} ist {mw * 100:.0f} cm breit – für {layout.profile.sleepers_n} "
                                      f"Person(en) mindestens {need * 100:.0f} cm", b.name))
    return res


# ====================================================================== WEICHE FENG-SHUI-REGELN
def _subjects(layout: Layout, types) -> list[Furniture]:
    return [f for f in layout.furniture if f.type in types and not f.parent]


@check("command_door_view")
def command_door_view(layout, p, cfg):
    door = layout.room.main_door
    subj = _subjects(layout, p["types"])
    if door is None or not subj:
        return None
    target = g.opening_center(door, layout.room)
    res = []
    for f in subj:
        kind = cfg.catalog.type_info(f.type).get("occupant", "seat_front")
        pos, gaze = g.occupant(f, kind, cfg.defaults["occupant"])
        ang = g.angle_to(pos, gaze, target)
        pen = _clamp((ang - p["ideal_deg"]) / (p["max_deg"] - p["ideal_deg"]))
        if pen > 0:
            res.append(Violation(pen, f"Von {f.name} aus liegt die Tür {ang:.0f}° neben der Blickrichtung", f.name))
    return res


@check("solid_back")
def solid_back(layout, p, cfg):
    subj = _subjects(layout, p["types"])
    if not subj:
        return None
    res = []
    for f in subj:
        limit = p["desk_max_gap_m"] if f.type == "schreibtisch" else p["max_gap_m"]
        gap = g.gap_to_wall(f, layout.room, f.back)
        wall = g.wall_in_direction(f.back)
        if gap > limit:
            res.append(Violation(_clamp(p["free_base_penalty"] + gap / 2), f"Hinter {f.name} ist keine Wand ({gap:.2f} m frei)", f.name))
            continue
        a, b = g.span_on_wall(f, wall)
        if g.openings_on_wall(layout.room, wall, a, b, kinds=(OpeningKind.DOOR,)):
            res.append(Violation(p["door_behind_penalty"], f"Hinter {f.name} liegt eine Tür statt einer festen Wand", f.name))
    return res


@check("bed_feet_to_door")
def bed_feet_to_door(layout, p, cfg):
    beds = _subjects(layout, ("bett",))
    if not beds or not layout.room.doors:
        return None
    res = []
    for b in beds:
        wall = g.wall_in_direction(b.front)
        a, c = g.span_on_wall(b, wall)
        hits = g.openings_on_wall(layout.room, wall, a - p["strip_extra_m"], c + p["strip_extra_m"],
                                  kinds=(OpeningKind.DOOR, OpeningKind.BALCONY_DOOR))
        if hits:
            res.append(Violation(1.0, f"Fußende von {b.name} zeigt direkt auf die Tür (Wand {_de(wall)})", b.name))
    return res


@check("no_window_behind")
def no_window_behind(layout, p, cfg):
    subj = _subjects(layout, p["types"])
    if not subj or not layout.room.windows:
        return None
    res = []
    for f in subj:
        wall = g.wall_in_direction(f.back)
        reach = p["desk_reach_m"] if f.type == "schreibtisch" else p["reach_m"]
        if g.gap_to_wall(f, layout.room, f.back) > reach:
            continue
        a, b = g.span_on_wall(f, wall)
        if g.openings_on_wall(layout.room, wall, a, b, kinds=(OpeningKind.WINDOW, OpeningKind.BALCONY_DOOR)):
            res.append(Violation(1.0, f"{f.name} hat ein Fenster im Rücken (Wand {_de(wall)})", f.name))
    return res


@check("door_line")
def door_line(layout, p, cfg):
    subj = _subjects(layout, p["types"])
    if not subj or not layout.room.doors:
        return None
    res = []
    for d in layout.room.doors:
        if d.kind != OpeningKind.DOOR:
            continue
        zone = g.door_strip(d, layout.room, p["strip_extra_m"])
        for f in subj:
            share = g.overlap(zone, f.rect) / max(1e-9, g.area(f.rect))
            if share > p["min_share"]:
                res.append(Violation(_clamp(share), f"{f.name} steht in der Türflucht (Wand {_de(d.wall)})", f.name))
    return res


@check("door_distance")
def door_distance(layout, p, cfg):
    door = layout.room.main_door
    subj = _subjects(layout, p["types"])
    if door is None or not subj:
        return None
    dx, dy = g.opening_center(door, layout.room)
    diag = math.hypot(layout.room.width, layout.room.depth)
    res = []
    for f in subj:
        ratio = math.hypot(f.x - dx, f.y - dy) / diag
        pen = _clamp((p["ideal_ratio"] - ratio) / p["ideal_ratio"])
        if pen > REPORT_EPS:
            res.append(Violation(pen, f"{f.name} steht nah an der Tür ({ratio:.0%} der Raumdiagonale)", f.name))
    return res


@check("chi_path")
def chi_path(layout, p, cfg):
    door = layout.room.main_door
    subj = _subjects(layout, p["types"])
    wins = [w for w in layout.room.windows if door is not None and w.wall != door.wall]
    if door is None or not subj or not wins:
        return None
    a = g.opening_center(door, layout.room)
    opposite = {"bottom": "top", "top": "bottom", "left": "right", "right": "left"}
    res = []
    for w in wins:
        b = g.opening_center(w, layout.room)
        for f in subj:
            if g.segment_hits_rect(a, b, f.rect):
                pen = 1.0 if w.wall == opposite[door.wall] else p["side_window_penalty"]
                res.append(Violation(pen, f"{f.name} steht in der Chi-Bahn zwischen Tür und Fenster ({_de(w.wall)})", f.name))
    return res


@check("bed_not_on_door_wall")
def bed_not_on_door_wall(layout, p, cfg):
    door = layout.room.main_door
    beds = _subjects(layout, ("bett",))
    if door is None or not beds:
        return None
    return [Violation(1.0, f"{b.name} steht an der Türwand ({_de(door.wall)})", b.name)
            for b in beds if g.wall_in_direction(b.back) == door.wall]


@check("bed_both_sides")
def bed_both_sides(layout, p, cfg):
    beds = _subjects(layout, ("bett",))
    if not beds:
        return None
    res = []
    for b in beds:
        kids = _children(layout, b) | {b.name}
        blocked = [s for s in ("left", "right")
                   if _blocked_share(layout, cfg, g.side_strip(b, s, p["min_side_m"], p["head_skip_m"]), kids) > p["blocked_share"]]
        if blocked:
            factor = p["couple_factor"] if layout.profile.couple else 1.0
            res.append(Violation(_clamp(p["per_side_penalty"] * len(blocked) * factor),
                                 f"{b.name} ist nur von {2 - len(blocked)} Seite(n) zugänglich", b.name))
    return res


@check("desk_window_side")
def desk_window_side(layout, p, cfg):
    desks = _subjects(layout, ("schreibtisch",))
    wins = layout.room.windows
    if not desks or not wins:
        return None
    res = []
    for d in desks:
        pos, gaze = g.occupant(d, "seat_back", cfg.defaults["occupant"])
        near = min(wins, key=lambda w: math.dist(pos, g.opening_center(w, layout.room)))
        ang = g.angle_to(pos, gaze, g.opening_center(near, layout.room))
        if ang > p["behind_deg"]:
            res.append(Violation(1.0, f"Am {d.name} ist das Fenster im Rücken", d.name))
        elif ang < p["front_deg"]:
            res.append(Violation(p["front_penalty"], f"Am {d.name} blickt man direkt ins Fenster (blendet)", d.name))
    return res


@check("window_airy")
def window_airy(layout, p, cfg):
    wins = layout.room.windows
    if not wins:
        return None
    res = []
    for w in wins:
        zone = g.zone_in_front(w, layout.room, p["depth_m"])
        for f in _floor(layout, cfg):
            if f.type in p["ignore_types"]:
                continue
            share = g.overlap(zone, f.rect) / max(1e-9, g.area(zone))
            if share > p["min_share"]:
                res.append(Violation(_clamp(p["factor"] * share), f"{f.name} steht im Fensterbereich ({_de(w.wall)})", f.name))
    return res


@check("centered_on_wall")
def centered_on_wall(layout, p, cfg):
    subj = _subjects(layout, p["types"])
    if not subj:
        return None
    res = []
    for f in subj:
        wall = g.wall_in_direction(f.back)
        L = layout.room.wall_length(wall)
        pos = f.x if wall in ("bottom", "top") else f.y
        pen = _clamp(abs(pos - L / 2) / (L / 2))
        if pen > REPORT_EPS:
            res.append(Violation(pen, f"{f.name} steht nicht mittig an der Wand {_de(wall)}", f.name))
    return res


@check("seating_circle")
def seating_circle(layout, p, cfg):
    chairs = _subjects(layout, ("sessel",))
    anchors = _subjects(layout, ("sofa",)) or layout.by_type("couchtisch")
    if not chairs or not anchors:
        return None
    res = []
    for s in chairs:
        a = min(anchors, key=lambda x: math.dist((s.x, s.y), (x.x, x.y)))
        pos, gaze = g.occupant(s, "seat_front", cfg.defaults["occupant"])
        ang = g.angle_to(pos, gaze, (a.x, a.y))
        dist = math.dist((s.x, s.y), (a.x, a.y))
        pen = _clamp((ang - p["max_angle_deg"]) / p["angle_falloff_deg"]) + _clamp((dist - p["max_dist_m"]) / p["max_dist_m"])
        if pen > REPORT_EPS:
            res.append(Violation(_clamp(pen), f"{s.name} gehört nicht zum Sitzkreis ({ang:.0f}°, {dist:.1f} m zum {a.name})",
                                 s.name))
    return res


@check("tv_visible")
def tv_visible(layout, p, cfg):
    tvs, sofas = _subjects(layout, ("tv",)), _subjects(layout, ("sofa",))
    if not tvs or not sofas:
        return None
    res = []
    for tv in tvs:
        for s in sofas:
            pos, gaze = g.occupant(s, "seat_front", cfg.defaults["occupant"])
            ang = g.angle_to(pos, gaze, (tv.x, tv.y))
            pen = _clamp((ang - p["max_angle_deg"]) / (p["full_angle_deg"] - p["max_angle_deg"]))
            back = g.angle_to((tv.x, tv.y), tv.front, pos)
            if back > p["tv_facing_max_deg"]:
                pen = max(pen, p["not_facing_penalty"])
            if pen > REPORT_EPS:
                res.append(Violation(pen, f"Vom {s.name} aus liegt der {tv.name} {ang:.0f}° seitlich", tv.name))
    return res


@check("dining_center")
def dining_center(layout, p, cfg):
    tables = _subjects(layout, ("esstisch",))
    if not tables:
        return None
    res = []
    for t in tables:
        x1, y1, x2, y2 = t.rect
        gap = min(x1, y1, layout.room.width - x2, layout.room.depth - y2)
        pen = _clamp((p["min_wall_gap_m"] - gap) / p["min_wall_gap_m"])
        if pen > REPORT_EPS:
            res.append(Violation(pen, f"{t.name} steht zu nah an der Wand ({gap:.2f} m)", t.name))
    return res


@check("fire_water")
def fire_water(layout, p, cfg):
    fire, water = _subjects(layout, p["fire"]), _subjects(layout, p["water"])
    if not fire or not water:
        return None
    res = []
    for f in fire:
        for w in water:
            d = g.rect_distance(f.rect, w.rect)
            if d < p["min_gap_m"]:
                res.append(Violation(1.0, f"{f.name} (Feuer) steht direkt neben {w.name} (Wasser), {d:.2f} m", f.name))
            elif f.front == tuple(-v for v in w.front) and math.dist((f.x, f.y), (w.x, w.y)) < p["opposite_max_dist_m"]:
                res.append(Violation(p["opposite_penalty"], f"{f.name} steht {w.name} direkt gegenüber", f.name))
    return res


@check("not_under_window")
def not_under_window(layout, p, cfg):
    subj = _subjects(layout, p["types"])
    if not subj or not layout.room.windows:
        return None
    res = []
    for f in subj:
        wall = g.wall_in_direction(f.back)
        if g.gap_to_wall(f, layout.room, f.back) > p["max_dist_m"]:
            continue
        a, b = g.span_on_wall(f, wall)
        if g.openings_on_wall(layout.room, wall, a, b, kinds=(OpeningKind.WINDOW,)):
            res.append(Violation(1.0, f"{f.name} steht unter dem Fenster (Wand {_de(wall)})", f.name))
    return res


@check("work_triangle")
def work_triangle(layout, p, cfg):
    pts = []
    for typ in ("herd", "spuele", "kuehlschrank"):
        fs = _subjects(layout, (typ,))
        if not fs:
            return None
        pts.append((fs[0].x, fs[0].y))
    per = math.dist(pts[0], pts[1]) + math.dist(pts[1], pts[2]) + math.dist(pts[2], pts[0])
    if per < p["min_m"]:
        return [Violation(_clamp((p["min_m"] - per) / p["min_m"]), f"Arbeitsdreieck sehr eng ({per:.1f} m)")]
    if per > p["max_m"]:
        return [Violation(_clamp((per - p["max_m"]) / p["max_m"]), f"Arbeitsdreieck zu weit ({per:.1f} m)")]
    return []


@check("kitchen_run")
def kitchen_run(layout, p, cfg):
    """Küchenmodule bilden eine zusammenhängende Zeile; neben dem Herd liegt eine Arbeitsfläche (Abstellfläche)."""
    mods = [f for f in layout.furniture if f.type in p["types"]]
    if len(mods) < 2:
        return None
    res = []
    for m in mods:
        if not any(g.rect_distance(m.rect, o.rect) <= p["max_gap_m"] for o in mods if o is not m):
            res.append(Violation(1.0 / len(mods), f"{m.name} steht allein statt in der Küchenzeile", m.name))
    for h in [m for m in mods if m.type in p["stove_types"]]:
        if not any(o.type in p["worktop_types"] and g.rect_distance(h.rect, o.rect) <= p["max_gap_m"] for o in mods):
            res.append(Violation(p["stove_worktop_penalty"], f"neben {h.name} fehlt eine Arbeitsfläche", h.name))
    return res


@check("keep_apart")
def keep_apart(layout, p, cfg):
    A, B = _subjects(layout, p["a"]), _subjects(layout, p["b"])
    if not A or not B:
        return None
    res = []
    for a in A:
        for b in B:
            d = g.rect_distance(a.rect, b.rect)
            if d < p["min_dist_m"]:
                res.append(Violation(_clamp(1 - d / p["min_dist_m"]), f"{a.name} steht direkt neben {b.name}", a.name))
    return res


@check("corner_light")
def corner_light(layout, p, cfg):
    lamps = [f for f in layout.furniture if f.type in p["lamp_types"] or f.type == "tischleuchte"]
    if not lamps:
        return None
    W, D = layout.room.width, layout.room.depth
    corners = [(0, 0), (W, 0), (0, D), (W, D)]
    lit = sum(1 for c in corners if any(math.dist(c, (l.x, l.y)) <= p["corner_radius_m"] for l in lamps))
    need = min(p["target_corners"], len(lamps))
    if lit >= need:
        return []
    return [Violation(_clamp((need - lit) / need), f"nur {lit} von 4 Ecken beleuchtet (Ziel: {need})")]


@check("plant_near_window")
def plant_near_window(layout, p, cfg):
    plants, wins = _subjects(layout, ("pflanze",)), layout.room.windows
    if not plants or not wins:
        return None
    res = []
    for pl in plants:
        d = min(math.dist((pl.x, pl.y), g.opening_center(w, layout.room)) for w in wins)
        if d > p["max_dist_m"]:
            res.append(Violation(_clamp((d - p["max_dist_m"]) / p["falloff_m"]), f"{pl.name} steht {d:.1f} m vom Fenster entfernt",
                                 pl.name))
    return res


# ---------------------------------------------------------------------- Platzgefühl (weich)
@check("bed_proportion")
def bed_proportion(layout, p, cfg):
    """Buch SZ-47/SZ-22: Im kleinen Schlafzimmer das Bett nicht beengen – es soll den Raum nicht ausfüllen.
    Strafe steigt linear vom idealen Anteil bis zum Höchstanteil der Bodenfläche."""
    beds = _subjects(layout, ("bett",))
    if not beds:
        return None
    res = []
    for b in beds:
        share = g.area(b.rect) / layout.room.area
        pen = _clamp((share - p["ideal_share"]) / (p["max_share"] - p["ideal_share"]))
        if pen > REPORT_EPS:
            res.append(Violation(pen, f"{b.name} nimmt {share:.0%} der Bodenfläche ein (ideal ≤ "
                                      f"{p['ideal_share']:.0%})", b.name))
    return res


def _free_ahead(layout: Layout, cfg, f: Furniture, limit: float, step: float, tol: float) -> float:
    """Wie weit ist es vor der Vorderseite von `f` frei (bis Wand oder nächstes Bodenmöbel)?"""
    ignore = {f.name} | _children(layout, f)
    d = 0.0
    while d < limit:
        d2 = min(limit, d + step)
        zone = g.strip(f, f.front, d2)
        if _blocked_share(layout, cfg, zone, ignore) > tol:
            return d
        d = d2
    return limit


@check("space_in_front")
def space_in_front(layout, p, cfg):
    """Buch SZ-22 / GL-15 (Vogel): vor Bett bzw. Sofa ausreichend offener Raum – nicht vor eine Wand starren."""
    subj = _subjects(layout, p["types"])
    if not subj:
        return None
    res = []
    for f in subj:
        free = _free_ahead(layout, cfg, f, p["comfort_m"], p["step_m"], p["blocked_tolerance"])
        pen = _clamp((p["comfort_m"] - free) / (p["comfort_m"] - p["min_m"])) if free < p["comfort_m"] else 0.0
        if pen > REPORT_EPS:
            res.append(Violation(pen, f"Vor {f.name} sind nur {free:.2f} m frei (angenehm ab {p['comfort_m']:.2f} m)",
                                 f.name))
    return res


@check("tall_away_from_entrance")
def tall_away_from_entrance(layout, p, cfg):
    """Buch SZ-47 / EI-17: große, hohe Stücke in die hinteren Ecken – nicht direkt am Eingang (der Raum wirkt
    sonst schon beim Hereinkommen eng)."""
    door = layout.room.main_door
    tall = [f for f in _floor(layout, cfg) if f.type in p["types"] and f.height >= p["min_height_m"] and not f.parent]
    if door is None or not tall:
        return None
    dc = g.opening_center(door, layout.room)
    diag = math.hypot(layout.room.width, layout.room.depth)
    res = []
    for f in tall:
        d = math.dist((f.x, f.y), dc) / diag
        pen = _clamp((p["min_share_of_diag"] - d) / p["min_share_of_diag"])
        if pen > REPORT_EPS:
            res.append(Violation(pen, f"{f.name} (hoch) steht nah am Eingang ({d:.0%} der Raumdiagonale)", f.name))
    return res


def seat_count(layout: Layout, cfg) -> int:
    n = 0
    for f in layout.furniture:
        item = cfg.catalog.items.get(f.item_id, {}) if f.item_id else {}
        info = cfg.catalog.type_info(f.type)
        if "seats" in item:
            n += item["seats"]
        elif "seats" in info:
            n += info["seats"]
        elif info.get("seat_width_m"):                     # Bestand ohne Katalog-ID: aus der Breite schätzen
            n += int(f.width // info["seat_width_m"])
    return n


@check("enough_seats")
def enough_seats(layout, p, cfg):
    """Buch WZ-03: genug Sitzplätze für alle Bewohner. Nur aktiv, wenn die Personenzahl bekannt ist."""
    if layout.profile.occupants is None:
        return None
    need = layout.profile.occupants_n
    have = seat_count(layout, cfg)
    if have >= need:
        return []
    return [Violation(_clamp((need - have) / need), f"{have} Sitzplätze für {need} Personen")]


# ====================================================================== Wen betrifft eine Regel?
_FIXED_SUBJECTS = {
    "bed_feet_to_door": ("bett",), "bed_not_on_door_wall": ("bett",), "bed_both_sides": ("bett",),
    "desk_window_side": ("schreibtisch",), "seating_circle": ("sessel",), "tv_visible": ("tv", "sofa"),
    "dining_center": ("esstisch",), "work_triangle": ("herd", "spuele", "kuehlschrank"), "plant_near_window": ("pflanze",),
    "kitchen_run": ("herd", "spuele", "kuehlschrank", "arbeitsplatte"),
    "bed_proportion": ("bett",), "bed_fits_sleepers": ("bett",), "enough_seats": ("sofa", "sessel", "stuhl"),
}


def subject_types(check_name: str, params: dict) -> tuple[str, ...]:
    """Möbeltypen, die eine Prüfung betrifft (für Begründungen „erfüllt: …“). Leer = alle/räumlich."""
    if check_name in _FIXED_SUBJECTS:
        return _FIXED_SUBJECTS[check_name]
    out = []
    for key in ("types", "fire", "water", "a", "b", "lamp_types"):
        out += list(params.get(key, []))
    return tuple(out)
