"""Grundriss als JSON lesen/schreiben – so kann ein Plan aus der Vogelperspektive direkt eingegeben werden.

Beispiel `grundriss.json`:
{
  "room_type": "schlafzimmer", "width": 3.4, "depth": 4.1, "height": 2.5,
  "openings": [
    {"kind": "door",   "wall": "bottom", "offset": 0.15, "width": 0.9, "is_main": true},
    {"kind": "window", "wall": "top",    "offset": 1.1,  "width": 1.2, "sill_height": 0.9}
  ],
  "furniture": [ {"type": "schrank", "width": 1.5, "depth": 0.6, "height": 2.0, "x": 0.3, "y": 2.0, "rotation": 90,
                   "status": "movable"} ],        (fixed = bleibt | movable = darf umziehen | replaceable = darf getauscht werden)
  "flags": {"partial_view": false},
  "profile": {"couple": true}
}
"""
from __future__ import annotations

import json
from dataclasses import asdict, fields
from typing import Any

from .models import Furniture, Layout, Opening, Profile, Room, ScanFlags


def _only(cls, data: dict) -> dict:
    names = {f.name for f in fields(cls)}
    unknown = set(data) - names
    if unknown:
        raise ValueError(f"{cls.__name__}: unbekannte Felder {sorted(unknown)} (erlaubt: {sorted(names)})")
    return data


def room_from_dict(d: dict[str, Any]) -> tuple[Room, list[Furniture], Profile]:
    flags = ScanFlags(**_only(ScanFlags, dict(d.get("flags", {}))))
    if "visible_walls" in d.get("flags", {}):
        flags.visible_walls = tuple(flags.visible_walls)
    ops = [Opening(**_only(Opening, o)) for o in d.get("openings", [])]
    room = Room(d["room_type"], d["width"], d["depth"], d.get("height", 2.5), ops, d.get("name", ""), flags)
    furn = []
    for f in d.get("furniture", []):
        f = dict(f)
        f.setdefault("existing", True)
        if f.get("status") is None:
            f.setdefault("fixed", True)
        furn.append(Furniture(**_only(Furniture, f)))
    profile = Profile(**_only(Profile, d.get("profile", {})))
    return room, furn, profile


def load_room(path: str) -> tuple[Room, list[Furniture], Profile]:
    with open(path, encoding="utf-8") as fh:
        return room_from_dict(json.load(fh))


def layout_to_dict(layout: Layout) -> dict[str, Any]:
    r = layout.room
    return {
        "room_type": r.room_type, "width": r.width, "depth": r.depth, "height": r.height, "name": r.name,
        "openings": [{**asdict(o), "kind": o.kind.value} for o in r.openings],
        "furniture": [{k: v for k, v in asdict(f).items() if k != "meta"} for f in layout.furniture],
        "profile": asdict(layout.profile),
    }
