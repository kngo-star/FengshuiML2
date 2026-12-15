"""Brücke zum bisherigen Datenmodell (fengshui/modell.py) – damit Renderer, Einkaufsliste und Foto-Vermessung
weiter funktionieren und die neue Engine schrittweise übernehmen kann."""
from __future__ import annotations

from typing import Optional

from .models import Furniture, Layout, Opening, OpeningKind, Profile, Room, ScanFlags

WALL_TO_LEGACY = {"bottom": "unten", "right": "rechts", "top": "oben", "left": "links"}
WALL_FROM_LEGACY = {v: k for k, v in WALL_TO_LEGACY.items()}
KIND_TO_LEGACY = {OpeningKind.DOOR: "tuer", OpeningKind.WINDOW: "fenster", OpeningKind.BALCONY_DOOR: "balkontuer"}
KIND_FROM_LEGACY = {"tuer": OpeningKind.DOOR, "fenster": OpeningKind.WINDOW, "balkontuer": OpeningKind.BALCONY_DOOR}


def to_legacy_layout(layout: Layout):
    from .. import modell as m
    r = layout.room
    main = r.main_door
    ops = [m.Oeffnung(KIND_TO_LEGACY[o.kind], WALL_TO_LEGACY[o.wall], o.offset, o.width,
                      bruestung=o.sill_height or 0.0, hoehe=o.height, haupttuer=(o is main))
           for o in r.openings]
    raum = m.Raum(r.name or r.room_type, r.width, r.depth, r.room_type, r.height, ops)
    moebel = [m.Moebel(f.type, f.width, f.depth, f.height, f.name, f.x, f.y, f.rotation, fest=f.fixed,
                       gehoert_zu=f.parent) for f in layout.furniture]
    bew = m.Bewohner(paar=layout.profile.couple, pflanzen_sind_freunde=layout.profile.plants_ok_in_bedroom)
    return m.Layout(raum, moebel, bew)


def from_legacy_layout(legacy, flags: Optional[ScanFlags] = None, existing_from_fixed: bool = False,
                       status: Optional[str] = None) -> Layout:
    """`existing_from_fixed=True`: nur feste Möbel (fest=True) gelten als Bestand, der Rest als neu geplant.
    `status`: was mit dem übrigen Bestand passieren darf („movable“/„replaceable“); fest=True bleibt immer „fixed“."""
    raum = legacy.raum
    ops = []
    for o in raum.oeffnungen:
        if o.typ not in KIND_FROM_LEGACY:
            continue                                   # Schranktüren o. Ä. sind keine Raumöffnungen
        kind = KIND_FROM_LEGACY[o.typ]
        sill = None if (kind == OpeningKind.WINDOW and o.bruestung <= 0) else o.bruestung   # 0 = unbekannt
        ops.append(Opening(kind, WALL_FROM_LEGACY[o.wand], max(0.0, o.von), o.breite, sill_height=sill,
                           height=o.hoehe, is_main=(o.typ == "tuer" and o.haupttuer)))
    room = Room(raum.raumtyp, raum.breite, raum.tiefe, raum.hoehe, ops, raum.name, flags or ScanFlags())
    furn = [Furniture(mo.typ, mo.breite, mo.tiefe, mo.hoehe, mo.x, mo.y, mo.rot, mo.name,
                      existing=mo.fest if existing_from_fixed else True, fixed=True, parent=mo.gehoert_zu,
                      status=("fixed" if mo.fest else status) if status else None)
            for mo in legacy.moebel]
    prof = Profile(couple=legacy.bewohner.paar, plants_ok_in_bedroom=legacy.bewohner.pflanzen_sind_freunde)
    return Layout(room, furn, prof)
