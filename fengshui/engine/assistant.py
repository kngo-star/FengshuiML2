"""
Foto-Assistent für Nutzer: 1 Foto rein → System schätzt den Raum → höchstens 2–3 Fragen zum Antippen →
Plan, oder bei „weiß nicht“ drei Bild-Optionen. Ein zweites Foto wird nur verlangt, wenn es wirklich nötig ist.

    from fengshui.engine.assistant import analyse_photos, run
    room, flags, notes = analyse_photos(["zimmer.jpg"], "schlafzimmer")
    outcome = run(room, flags, answers={"door": "links", "door_pos": "nah bei mir"})
"""
from __future__ import annotations

import os
from typing import Callable, Optional

from . import plot
from .models import Opening, Profile, Room, ScanFlags
from .rules import Config, load_config
from .uncertainty import Outcome, door_position_question, plan_with_uncertainty, questions_for
from .vision import Measurement

FLIP = {"top": "bottom", "bottom": "top", "left": "right", "right": "left"}


def combine_measurements(m1: Measurement, m2: Measurement, cfg: Optional[Config] = None) -> Measurement:
    """Zwei Einzelfotos zusammenführen, wenn kein Mehrbild-Modell da ist. Annahme (wird dem Nutzer so gesagt):
    Foto 2 ist aus der gegenüberliegenden Ecke aufgenommen, also um 180° gedreht."""
    cfg = cfg or load_config()
    off = cfg.defaults["questions"]["two_photo_camera_wall_offset_m"]
    f1, f2 = m1.flags, m2.flags
    widths = [m.width for m in (m1, m2) if m.flags.width_known]
    W = sum(widths) / len(widths) if widths else max(m1.width, m2.width)
    w_known = bool(widths)
    saw_far_1, saw_far_2 = "top" in m1.walls, "top" in m2.walls
    if f1.depth_known or f2.depth_known:
        D = m1.depth if f1.depth_known else m2.depth
        d_known = True
    elif saw_far_1 and saw_far_2:              # jede Kamera sieht die Wand hinter der anderen
        D = max(m1.depth, m2.depth) + off
        d_known = True
    else:
        D, d_known = max(m1.depth, m2.depth), False
    shift1 = D - m1.depth if not f1.depth_known else 0.0
    ops: list[Opening] = []
    for o in m1.openings:
        o = Opening(o.kind, o.wall, o.offset, o.width, o.sill_height, o.height, o.is_main)
        if o.wall in ("left", "right"):
            o.offset += shift1
        ops.append(o)
    for o in m2.openings:
        wall = FLIP[o.wall]
        L = W if wall in ("bottom", "top") else D
        if wall in ("bottom", "top"):
            new_off = W - o.end
        else:
            new_off = m2.depth - o.end if not f2.depth_known else D - o.end
        new_off = min(max(0.0, new_off), max(0.0, L - o.width))
        if any(x.kind == o.kind and x.wall == wall and min(x.end, new_off + o.width) - max(x.offset, new_off) > 0
               for x in ops):
            continue                               # schon aus Foto 1 bekannt
        ops.append(Opening(o.kind, wall, round(new_off, 2), o.width, o.sill_height, o.height, o.is_main))
    visible = tuple(sorted(set(m1.walls) | {FLIP[w] for w in m2.walls}))
    flags = ScanFlags(
        missing_door=not any(o.is_door and o.kind.value == "door" for o in ops),
        partial_view=len(visible) < 3, unknown_dimensions=not (w_known and d_known),
        unknown_windows=not any(o.is_window for o in ops) and len(visible) < 4,
        visible_walls=visible, width_known=w_known, depth_known=d_known,
        camera_xy=(m1.camera_xy[0], (m1.camera_xy[1] + shift1)))
    notes = m1.notes + [f"2 Fotos zusammengeführt (Annahme: Foto 2 aus der gegenüberliegenden Ecke, Kameras ca. "
                        f"{off:.1f} m vor der Wand) – Tiefe ±0,3 m."]
    heights = [h for h in (m1.height, m2.height) if h]
    return Measurement(W, D, sum(heights) / len(heights) if heights else None, m1.camera_height, flags.camera_xy,
                       {**m1.walls}, ops, flags, notes)


def analyse_photos(paths: list[str], room_type: str, depth_backend: Optional[str] = None,
                   measure: Optional[Callable[[str], Measurement]] = None) -> tuple[Room, ScanFlags, list[str]]:
    """1 Foto (Standard) oder 2 Fotos. Bei 2 Fotos zuerst Mehrbild-Rekonstruktion (Depth Anything 3), sonst
    Zusammenführen zweier Einzelmessungen. `measure` erlaubt Tests ohne Modelle."""
    from . import vision
    if not 1 <= len(paths) <= 2:
        raise ValueError("Bitte 1 Foto (oder 2, wenn danach gefragt wurde) angeben.")
    use_models = measure is None
    measure = measure or (lambda p: vision.measure_photo(p, depth_backend))
    m = None
    if len(paths) == 2 and use_models:
        try:
            m = vision.measure_photos_multiview(paths)       # eine gemeinsame 3D-Szene aus beiden Fotos
        except ImportError:
            m = None                                         # depth-anything-3 nicht installiert
    if m is None:
        m = measure(paths[0]) if len(paths) == 1 else combine_measurements(measure(paths[0]), measure(paths[1]))
    room = m.to_room(room_type)
    return room, m.flags, m.notes


def run(room: Room, flags: ScanFlags, answers: Optional[dict] = None, profile: Optional[Profile] = None,
        existing=None, cfg: Optional[Config] = None) -> Outcome:
    return plan_with_uncertainty(room, flags, existing, profile, cfg, answers=answers or {})


def ask_console(room: Room, flags: ScanFlags, ask: Callable[[str], str] = input, cfg: Optional[Config] = None,
                profile: Optional[Profile] = None) -> dict:
    """Fragen in der Konsole stellen (Zahl oder Text eingeben, Enter = weiß nicht): erst zum Raum (Tür,
    Grundriss, Maße), dann zu den Bewohnern (Personen, Pflanzen, Stauraum, Arbeitsplatz)."""
    from .preferences import preference_questions
    cfg = cfg or load_config()
    unk = cfg.defaults["questions"]["unknown"]
    answers: dict = {}

    def one(q):
        print(f"\n{q.text}")
        for i, o in enumerate(q.options, 1):
            print(f"  {i}) {o}")
        raw = ask("Antwort (Nummer, Enter = weiß nicht): ").strip()
        if raw.isdigit() and 1 <= int(raw) <= len(q.options):
            return q.options[int(raw) - 1]
        return raw if raw in q.options else unk

    for q in questions_for(room, flags, cfg):
        a = one(q)
        answers[q.id] = a
        if q.id == "door":
            fq = door_position_question(answers, cfg)
            if fq:
                answers["door_pos"] = one(fq)
    for q in preference_questions(room.room_type, profile, cfg):
        answers[q.id] = one(q)
    return {k: v for k, v in answers.items() if v != unk}


def render_options(outcome: Outcome, folder: str, prefix: str = "einrichtung", cfg: Optional[Config] = None) -> list[str]:
    """Bilder: entweder der eine Plan oder die drei Optionen (je ein Grundriss + eine Übersicht)."""
    os.makedirs(folder, exist_ok=True)
    files = []
    if outcome.plan is not None:
        files.append(plot.save(outcome.plan.layout, os.path.join(folder, f"{prefix}_plan.png"),
                               f"Vorschlag – Score {outcome.plan.score:.0f}/100", cfg))
        return files
    items = []
    for s in outcome.scenarios:
        title = f"{s.title} – Score {s.plan.score:.0f}"
        files.append(plot.save(s.plan.layout, os.path.join(folder, f"{prefix}_option_{s.id}.png"), title, cfg))
        items.append((s.plan.layout, title))
    files.insert(0, plot.save_many(items, os.path.join(folder, f"{prefix}_3_optionen.png"), cfg))
    return files
