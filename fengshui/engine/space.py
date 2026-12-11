"""
Platz-Analyse: Wie voll ist der Raum, nimmt das Bett zu viel ein, und wie lässt sich Platz schaffen?

Liefert konkrete, nach Wirkung sortierte Vorschläge mit Buchregel – z. B. „Bett 180 → 140 spart 0,84 m²“,
„Schiebetürenschrank statt Drehtüren“, „Kommode weglassen, Bett mit Schubladen“. Alle Schwellen und Texte
stehen in defaults.json → "space"; Mindest-Bettbreiten kommen aus der Regel H-BED-SLEEPERS.

    rep = analyse_space(plan_result)
    print(rep.text())
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from . import geometry as g
from .checks import occupancy_share
from .evaluator import evaluate
from .models import Furniture, Layout
from .planner import PlanResult
from .rules import Config, load_config


@dataclass
class SpaceAdvice:
    problem: str
    solution: str
    saves_m2: float = 0.0
    book: tuple[str, ...] = ()
    priority: int = 2                 # 1 = zuerst tun (Basis-Möbel / harte Regel betroffen)

    def line(self) -> str:
        save = f" (spart ca. {self.saves_m2:.2f} m²)" if self.saves_m2 > 0.005 else ""
        refs = f" [{', '.join(self.book)}]" if self.book else ""
        return f"{self.problem} → {self.solution}{save}{refs}"


@dataclass
class SpaceReport:
    occupancy: float
    limit: float
    free_m2: float
    level: str
    bed_share: Optional[float]
    advice: list[SpaceAdvice] = field(default_factory=list)

    def text(self) -> str:
        L = [f"Platz: Möbel belegen {self.occupancy:.0%} der Bodenfläche (Grenze {self.limit:.0%}) – "
             f"{self.level}; frei bleiben ca. {self.free_m2:.1f} m²."]
        if self.bed_share is not None:
            L[0] += f" Bett: {self.bed_share:.0%} der Fläche."
        if self.advice:
            L.append("So lässt sich Platz schaffen (wichtigstes zuerst):")
            L += [f"- {a.line()}" for a in self.advice]
        return "\n".join(L)


def _level(share: float, levels: list) -> str:
    for limit, name in levels:
        if share <= limit:
            return name
    return levels[-1][1]


def _bed_rule(cfg: Config):
    return next((r for r in cfg.rules if r.check == "bed_fits_sleepers"), None)


def smaller_bed(bed: Furniture, room_area: float, sleepers: int, cfg: Config) -> Optional[tuple[str, dict]]:
    """Größtes Katalog-Bett, das schmaler ist, für die Schläfer reicht und unter die Warnschwelle kommt –
    sonst das schmalste noch erlaubte. None = es gibt kein passendes kleineres Bett."""
    rule = _bed_rule(cfg)
    need = rule.params["min_mattress_m"].get(str(sleepers), rule.params["min_mattress_m"]["1"]) if rule else 0.0
    target = cfg.defaults["space"]["bed_target_share"]
    beds = sorted(((iid, it) for iid, it in cfg.catalog.items.items()
                   if it["type"] == "bett" and it.get("mattress_width", it["width"]) + 1e-9 >= need
                   and it["width"] < bed.width - 1e-9), key=lambda kv: -kv[1]["width"])
    if not beds:
        return None
    for iid, it in beds:
        if it["width"] * it["depth"] / room_area <= target:
            return iid, it
    return beds[-1]


def analyse_space(res: PlanResult | Layout, cfg: Optional[Config] = None) -> SpaceReport:
    """Für einen Plan des Planers oder für ein beliebiges Layout (z. B. aus dem alten Einrichter / einem Foto)."""
    cfg = cfg or load_config()
    if isinstance(res, Layout):
        res = PlanResult(res, evaluate(res, cfg), [], [], [], [])
    sp = cfg.defaults["space"]
    alt = sp["alternatives"]
    lay = res.layout
    room = lay.room
    occ_rule = next((r for r in cfg.rules if r.check == "floor_occupancy"), None)
    limit = (occ_rule.params.get("by_room", {}).get(room.room_type, occ_rule.params["max_share"])
             if occ_rule else 1.0)
    share = occupancy_share(lay, cfg, sp["ignore_types"])
    beds = [f for f in lay.furniture if f.type == "bett" and not f.parent]
    bed_share = sum(g.area(b.rect) for b in beds) / room.area if beds else None
    advice: list[SpaceAdvice] = []

    # 1) Bett zu groß für den Raum (vor allem Bestand: das System darf es nicht selbst tauschen)
    for b in beds:
        own = g.area(b.rect) / room.area
        if own <= sp["bed_warn_share"]:
            continue
        cand = smaller_bed(b, room.area, lay.profile.sleepers_n, cfg)
        who = f"für {lay.profile.sleepers_n} Person{'en' if lay.profile.sleepers_n > 1 else ''}"
        if cand is not None:
            iid, it = cand
            saves = (b.width - it["width"]) * b.depth
            advice.append(SpaceAdvice(
                f"{b.name} nimmt {own:.0%} der Bodenfläche ein",
                f"{it['label']} reicht {who}" + (" – das vorhandene Bett tauschen" if b.existing else ""),
                saves, tuple(alt["bett"]["book"]), 1 if b.existing else 2))
        else:
            advice.append(SpaceAdvice(f"{b.name} nimmt {own:.0%} der Bodenfläche ein (kleinstes passendes Bett "
                                      f"{who})", alt["bett"]["solution"], 0.0, tuple(alt["bett"]["book"]), 2))

    # 2) Was nicht hineingepasst hat → platzsparende Alternative je Typ
    for n in res.not_placed:
        typ = next((it["type"] for it in cfg.catalog.items.values() if it["label"] == n.label), "default")
        a = alt.get(typ, alt["default"])
        advice.append(SpaceAdvice(f"{n.label} passt nicht ({n.reason})", a["solution"], 0.0, tuple(a["book"]),
                                  n.priority))

    # 3) Notlösungen offen nennen
    for r in res.relaxations:
        advice.append(SpaceAdvice(f"Notlösung aktiv: {r}", "nur mit diesem Kompromiss passen alle Basis-Möbel – "
                                  "besser: weniger/kleinere Stücke oder einen größeren Raum nutzen",
                                  0.0, ("SZ-47", "OR-04"), 1))

    # 4) Raum eng/überfüllt → Ergänzungen mit niedrigster Priorität zuerst weglassen
    level = _level(share, sp["levels"])
    if share > sp["levels"][1][0]:
        extras = [p for p in res.placements if p.priority == 3 and not p.existing
                  and cfg.catalog.is_floor(cfg.catalog.item(p.item_id)["type"] if p.item_id else "x")]
        if extras:
            saves = sum(g.area(f.rect) for f in lay.furniture if f.name in {p.name for p in extras})
            advice.append(SpaceAdvice(f"Raum wirkt {level} ({share:.0%} belegt)",
                                      sp["declutter"]["solution"] + ": " + ", ".join(p.name for p in extras),
                                      saves, tuple(sp["declutter"]["book"]), 3))

    # 5) Weiche Platz-Regeln, die verletzt sind
    for rr in res.evaluation.results:
        if not rr.violations:
            continue
        if rr.rule.check == "space_in_front" and any(v.furniture in {b.name for b in beds} for v in rr.violations):
            advice.append(SpaceAdvice(rr.violations[0].message, sp["front_of_bed"]["solution"], 0.0,
                                      tuple(sp["front_of_bed"]["book"]), 3))
        if rr.rule.check == "tall_away_from_entrance":
            advice.append(SpaceAdvice(rr.violations[0].message, sp["tall_near_door"]["solution"], 0.0,
                                      tuple(sp["tall_near_door"]["book"]), 3))

    seen, unique = set(), []
    for a in advice:                                # gleiche Lösung nur einmal (z. B. zwei Nachttische)
        if (a.problem, a.solution) not in seen:
            seen.add((a.problem, a.solution))
            unique.append(a)
    advice = sorted(unique, key=lambda a: (a.priority, -a.saves_m2, a.problem))
    free = room.area * (1 - share)
    return SpaceReport(share, limit, free, level, bed_share, advice)
