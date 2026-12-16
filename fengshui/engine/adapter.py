"""Brücke zum bisherigen Datenmodell (fengshui/modell.py) – damit Renderer, Einkaufsliste und Foto-Vermessung
weiter funktionieren und die neue Engine schrittweise übernehmen kann."""
from __future__ import annotations

from dataclasses import dataclass, field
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


# ---------------------------------------------------------------------------------------------- App-Regeln als Richter
APP_REPARATUR_SCHRITTE = 800       # kurzer Lauf des App-Optimierers: ~2–3 s je Plan statt ~10 s, fast gleich gut


@dataclass
class AppPruefung:
    """Ein Engine-Plan, nachgeprüft mit den Regeln der App (bewertung.py) – denselben, die das Endergebnis bewerten."""
    layout: Layout                  # Engine-Layout, ggf. repariert
    ergebnis: object                # bewertung.Ergebnis (score 0–100, machbar, befunde)
    aenderungen: list[str] = field(default_factory=list)
    vorher_hart: float = 0.0        # harte Strafe der App VOR der Reparatur

    @property
    def machbar(self) -> bool:
        return bool(self.ergebnis.machbar)


def app_pruefung(layout: Layout, cfg=None, reparieren: bool = True,
                 schritte: int = APP_REPARATUR_SCHRITTE) -> AppPruefung:
    """Engine und App haben eigene Regeln (z. B. Laufweg: Engine 55 cm mit Toleranz, in engen Räumen 50 cm, Stühle
    zählen nicht – App 60 cm). Pläne der Engine verletzten deshalb oft harte App-Regeln (stichproben.py planer:
    H04 in 33 von 65 Zimmern). Hier entscheidet die App: Verstöße repariert ihr Optimierer mit möglichst wenig Umstellen.
    Die Reparatur gilt nur, wenn sie die harten App-Verstöße verringert, ohne neue harte Engine-Verstöße zu schaffen."""
    from ..bewertung import bewerte
    legacy = to_legacy_layout(layout)
    erg = bewerte(legacy)
    out = AppPruefung(layout, erg, [], erg.harte_strafe)
    if not reparieren or erg.machbar:
        return out
    from ..optimierer import HART, korrigiere
    from .evaluator import evaluate
    from .rules import load_config
    cfg = cfg or load_config()
    hart = [r.id for r in cfg.hard_rules]

    def engine_verstoesse(lay_engine) -> set:
        # Laufwege prüft die App selbst (H04, strenger); das Raster der Engine wäre hier zu teuer
        ev = evaluate(lay_engine, cfg, only=hart, skip_checks=("walkways",))
        return {(r.id, v.furniture or v.message) for r, v in ev.hard_violations}

    schon = engine_verstoesse(layout)

    def engine_kosten(lay) -> float:
        """Die Reparatur darf keine harten Engine-Regeln brechen, die die App nicht kennt (z. B. Eingangsbereich frei:
        sonst landete der Fernseher direkt hinter der Tür)."""
        return HART * len(engine_verstoesse(from_legacy_layout(lay)) - schon)

    neu, erg2, aend, _ = korrigiere(legacy, seed=1, ausgabe=False, iterationen=schritte, neustarts=1,
                                    zusatzkosten=engine_kosten)
    if erg2.harte_strafe >= erg.harte_strafe - 1e-9:
        return out
    stand = {m.name: m for m in neu.moebel}
    repariert = layout.copy()
    for f in repariert.furniture:
        m = stand.get(f.name)
        if m is not None:
            f.x, f.y, f.rotation = m.x, m.y, int(m.rot) % 360
    if len(evaluate(repariert, cfg).hard_violations) > len(evaluate(layout, cfg).hard_violations):
        return out
    return AppPruefung(repariert, erg2, [a.text() for a in aend], erg.harte_strafe)
