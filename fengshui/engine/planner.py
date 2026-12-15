"""
Prioritäts-Planer: richtet leere und teilmöblierte Räume ein – deterministisch, nachvollziehbar, nie leer.

Ablauf
------
1. Raumprogramm auflösen (room_programs.json): welche Slots gelten (Raumtyp, Fläche, Fenster, Profil)?
   Was schon im Raum steht, erfüllt den passenden Slot (Bestand bleibt stehen).
2. Gruppen bilden: Hauptmöbel + angehängte Stücke (Bett → Nachttische → Leuchten, Teppich).
   Reihenfolge: Priorität 1 → 2 → 3, innerhalb davon Ankermöbel (Kommandoposition) zuerst, dann große vor kleinen.
3. Beam-Search: Für jede Gruppe alle sinnvollen Plätze erzeugen (an jeder Wand im Raster, frei im Raum, …),
   zuerst harte Constraints prüfen (Überlappung, Sperrzonen, Laufwege), dann die Feng-Shui-Regeln bewerten.
   Die besten `beam_width` Teil-Einrichtungen werden weiterverfolgt – so verbaut ein früher Platz nicht alles.
4. Passt ein Basis-Möbel (Priorität 1) nicht, wird gezielt das größte frühere Stück eine Größe kleiner gewählt
   (Reparatur statt Zufall); passt eine Ergänzung nicht, wird sie mit Grund weggelassen.
5. Lokale Verbesserung: jede Gruppe wird bei festem Rest noch einmal an den besten Platz gestellt.
6. Begründung: Für jedes Hauptmöbel wird der beste Platz an einer ANDEREN Wand gesucht und gesagt, welche
   Regeln dort schlechter wären. Für Weggelassenes wird gezählt, welche harte Regel die Plätze blockiert hat.
"""
from __future__ import annotations

import copy
import math

from collections import Counter
from dataclasses import dataclass, field
from typing import Optional

from . import geometry as g
from .checks import subject_types
from .evaluator import Evaluation, evaluate
from .models import (ROT_BACK_TO_WALL, ROT_VEC, WALL_DE, WALLS, Furniture, FurnitureStatus, Layout, Profile,
                     Room)
from .rules import Config, conditions_met, load_config

VEC_ROT = {v: k for k, v in ROT_VEC.items()}
OWN_PREFIX = "own:"          # Katalog-IDs vorhandener Möbel, die umziehen dürfen


# ====================================================================== Datenklassen
@dataclass
class Slot:
    slot: str
    priority: int
    items: list[str]                  # Katalog-IDs, bevorzugte zuerst, dann kleinere Alternativen
    reason: str = ""
    attach: Optional[dict] = None
    children: list["Slot"] = field(default_factory=list)
    variant: int = 0                  # aktuell gewählte Alternative (Reparatur kann sie erhöhen)
    existing: Optional[str] = None    # erfüllt durch vorhandenes Möbel (Name)

    @property
    def item(self) -> str:
        return self.items[min(self.variant, len(self.items) - 1)]


@dataclass
class Placement:
    name: str
    slot: str
    priority: int
    item_id: str
    label: str
    where: str
    reason: str
    why_here: list[str] = field(default_factory=list)
    compromises: list[str] = field(default_factory=list)
    existing: bool = False


@dataclass
class NotPlaced:
    slot: str
    label: str
    priority: int
    reason: str
    blockers: dict[str, int] = field(default_factory=dict)


@dataclass
class PlanResult:
    layout: Layout
    evaluation: Evaluation
    placements: list[Placement]
    not_placed: list[NotPlaced]
    notes: list[str]
    accessories: list[dict]
    assumptions: list[str] = field(default_factory=list)
    relaxations: list[str] = field(default_factory=list)   # Notlösungen, die gelten mussten (siehe defaults.json)

    @property
    def feasible(self) -> bool:
        return self.evaluation.feasible

    @property
    def score(self) -> float:
        """Weiche Regeln 0–100. Fehlt ein Basis-Möbel, zählt das mit: ein Esszimmer ohne Tisch ist nie „100“."""
        base = sum(1 for f in self.layout.furniture if f.slot and self._prio(f) == 1)
        missing = sum(1 for n in self.not_placed if n.priority == 1)
        return self.evaluation.soft_score * (base / (base + missing) if missing else 1.0)

    def _prio(self, f: Furniture) -> int:
        return next((p.priority for p in self.placements if p.slot == f.slot), 3)

    def furniture(self, slot: str) -> Optional[Furniture]:
        return next((f for f in self.layout.furniture if f.slot == slot), None)


@dataclass
class _State:
    furniture: list[Furniture]
    placed: dict[str, str]            # slot → Möbelname
    missing: dict[str, NotPlaced]
    fill: float = 0.0
    cost: float = 0.0
    tag: str = ""                     # Wand des zuletzt gestellten Hauptmöbels (für Vielfalt im Beam)

    def key(self):
        return (-round(self.fill, 6), round(self.cost, 6))


# ====================================================================== Programm
def resolve_program(room: Room, profile: Profile, cfg: Config,
                    extra_items: Optional[dict[str, list[str]]] = None) -> tuple[list[Slot], list[dict]]:
    if room.room_type not in cfg.programs:
        raise ValueError(f"Kein Raumprogramm für '{room.room_type}'. Vorhanden: {', '.join(sorted(cfg.programs))}")
    prog = cfg.programs[room.room_type]
    slots: dict[str, Slot] = {}
    order: list[Slot] = []
    for raw in prog["slots"]:
        if not conditions_met(raw.get("when"), room, profile):
            continue
        choices = raw["choices"]
        for alt in raw.get("choices_if", []):
            if conditions_met(alt["when"], room, profile):
                choices = alt["choices"]
                break
        start = next((i for i, c in enumerate(choices) if c.get("min_area", 0) <= room.area), len(choices) - 1)
        attach = dict(raw["attach"]) if raw.get("attach") else None
        for alt in raw.get("count_if", []):          # z. B. 6 statt 4 Stühle ab 5 Personen
            if attach is not None and conditions_met(alt["when"], room, profile):
                attach["count"] = alt["count"]
                break
        items = [c["item"] for c in choices[start:]]
        items += [i for i in (extra_items or {}).get(raw["slot"], []) if i not in items]   # Notlösung
        s = Slot(raw["slot"], raw["priority"], items, raw.get("reason", ""), attach)
        slots[s.slot] = s
        order.append(s)
    roots = []
    for s in order:
        if s.attach:
            parent = slots.get(s.attach["to"])
            if parent is None:              # Eltern-Slot gilt hier nicht (z. B. kein Schreibtisch → kein Stuhl)
                continue
            parent.children.append(s)
        else:
            roots.append(s)
    acc = [a for a in prog.get("accessories", []) if conditions_met(a.get("when"), room, profile)]
    return roots, acc


def _walk(slot: Slot):
    yield slot
    for c in slot.children:
        yield from _walk(c)


# ====================================================================== Planer
class Planner:
    def __init__(self, cfg: Optional[Config] = None, extra_items: Optional[dict[str, list[str]]] = None,
                 own_items: Optional[dict[str, list[list[str]]]] = None):
        self.cfg = cfg or load_config()
        self.extra_items = extra_items or {}
        self.own_items = own_items or {}          # Möbeltyp → je vorhandenem Stück die erlaubten Katalog-IDs
        self.p = self.cfg.defaults["planner"]
        self._rule_params = {r.check: r.params for r in self.cfg.rules}

    # ---------------------------------------------------------------- Möbel aus Katalog
    def make(self, slot: Slot, item_id: Optional[str] = None, parent: Optional[str] = None) -> Furniture:
        iid = item_id or slot.item
        it = self.cfg.catalog.item(iid)
        return Furniture(it["type"], it["width"], it["depth"], it["height"], name=self._name(slot), item_id=iid,
                         parent=parent, slot=slot.slot)

    def _name(self, slot: Slot) -> str:
        label = slot.slot.replace("_", " ")
        return label[:1].upper() + label[1:]

    # ---------------------------------------------------------------- Kandidaten
    def candidates(self, f: Furniture, room: Room) -> list[tuple[float, float, int, str]]:
        info = self.cfg.catalog.type_info(f.type)
        res = []
        step = self.p["wall_step_m"]
        for mode in info.get("placements", []):
            if mode in ("back_to_wall", "back_gap", "front_to_wall"):
                for wall in WALLS:
                    rot = ROT_BACK_TO_WALL[wall]
                    if mode == "front_to_wall":
                        rot = (rot + 180) % 360
                    probe = Furniture(f.type, f.width, f.depth, f.height, rotation=rot)
                    along = probe.extent[0] if wall in ("bottom", "top") else probe.extent[1]
                    perp = probe.extent[1] if wall in ("bottom", "top") else probe.extent[0]
                    dist = perp / 2 + (info.get("back_clearance", 0.0) if mode == "back_gap" else 0.0)
                    L = room.wall_length(wall)
                    if along > L + 1e-9:
                        continue
                    positions = {round(along / 2, 4), round(L - along / 2, 4), round(L / 2, 4)}
                    t = along / 2
                    while t <= L - along / 2 + 1e-9:
                        positions.add(round(t, 4))
                        t += step
                    for t in sorted(positions):
                        if wall == "bottom":
                            x, y = t, dist
                        elif wall == "top":
                            x, y = t, room.depth - dist
                        elif wall == "left":
                            x, y = dist, t
                        else:
                            x, y = room.width - dist, t
                        res.append((x, y, rot, f"Wand {WALL_DE[wall]}"))
            elif mode == "free":
                fs = self.p["free_step_m"]
                if abs(f.width - f.depth) > 1e-9:
                    rots = (0, 90, 180, 270)
                else:                                     # zwei Stühle: gegenüber in x- ODER y-Richtung
                    rots = (0, 90) if self.cfg.catalog.items.get(f.item_id, {}).get("seats_around") == 2 else (0,)
                for rot in rots:
                    probe = Furniture(f.type, f.width, f.depth, f.height, rotation=rot)
                    dx, dy = probe.extent
                    y = dy / 2
                    while y <= room.depth - dy / 2 + 1e-9:
                        x = dx / 2
                        while x <= room.width - dx / 2 + 1e-9:
                            res.append((round(x, 4), round(y, 4), rot, "frei im Raum"))
                            x += fs
                        y += fs
        return res

    def _attach(self, ch: Slot, parent: Furniture) -> Optional[dict]:
        """Wie hängt `ch` an `parent`? An einem kleinen Tisch (Katalog: seats_around) sitzen weniger Leute – die
        überzähligen Stühle entfallen (None)."""
        seats = self.cfg.catalog.items.get(parent.item_id, {}).get("seats_around")
        if not seats or ch.attach.get("side") != "around":
            return ch.attach
        return dict(ch.attach, count=seats) if ch.attach.get("index", 0) < seats else None

    def attach_child(self, parent: Furniture, child: Furniture, att: dict) -> Furniture:
        c = child.copy()
        side = att["side"]
        fx, fy = parent.front
        left, right = g.side_vectors(parent)
        if side in ("left", "right"):
            vx, vy = left if side == "left" else right
            off = parent.width / 2 + att.get("gap", 0.0) + c.width / 2
            back = parent.depth / 2 - c.depth / 2          # Rückkanten bündig (Nachttisch am Kopfteil)
            c.x = parent.x + vx * off - fx * back
            c.y = parent.y + vy * off - fy * back
            c.rotation = parent.rotation
        elif side == "front":
            d = parent.depth / 2 + att.get("gap", 0.0) + c.depth / 2
            c.x, c.y, c.rotation = parent.x + fx * d, parent.y + fy * d, parent.rotation
        elif side == "back":
            d = parent.depth / 2 + c.depth / 2 - self.p["chair_desk_overlap_m"]
            c.x, c.y, c.rotation = parent.x - fx * d, parent.y - fy * d, parent.rotation
        elif side == "under":
            s = att.get("shift", 0.0)
            c.x, c.y, c.rotation = parent.x + fx * s, parent.y + fy * s, parent.rotation
        elif side == "on":
            c.x, c.y, c.rotation = parent.x, parent.y, parent.rotation
        elif side == "around":
            n, k = att.get("count", 4), att.get("index", 0)
            r = max(parent.width, parent.depth) / 2 + c.depth / 2 + self.p["chair_around_gap_m"]
            if n in (2, 4):
                dirs = [(0, -1), (0, 1), (-1, 0), (1, 0)] if n == 4 else list(g.side_vectors(parent))
                dx, dy = dirs[k % len(dirs)]
                c.x, c.y = parent.x + dx * r, parent.y + dy * r
                c.rotation = VEC_ROT[(-dx, -dy)]
            else:                                   # gleichmäßig im Kreis (runder Tisch, z. B. 6 Stühle)
                a = 2 * math.pi * (k % n) / n - math.pi / 2
                dx, dy = math.cos(a), math.sin(a)
                c.x, c.y = parent.x + dx * r, parent.y + dy * r
                ax = (round(dx), 0) if abs(dx) >= abs(dy) else (0, round(dy))   # Stuhl schaut zum Tisch
                c.rotation = VEC_ROT[(-ax[0], -ax[1])]
        else:
            raise ValueError(f"Unbekannte attach.side '{side}'")
        return c

    # ---------------------------------------------------------------- Bewertung
    def _hard_set(self, lay: Layout, with_walkways: bool) -> set:
        hard = [r.id for r in self.cfg.hard_rules]
        ev = evaluate(lay, self.cfg, only=hard, skip_checks=() if with_walkways else ("walkways",))
        return {(rule.id, v.message) for rule, v in ev.hard_violations}

    def _new_hard(self, lay: Layout, baseline: set, with_walkways: bool) -> list[str]:
        return [rid for rid, _ in self._hard_set(lay, with_walkways) - baseline]

    def _soft_cost(self, lay: Layout) -> float:
        soft = [r.id for r in self.cfg.soft_rules]
        return evaluate(lay, self.cfg, only=soft).weighted_penalty

    def _weight(self, prio: int) -> float:
        return self.cfg.priority_weights.get(prio, 1.0)

    # ---------------------------------------------------------------- eine Gruppe stellen
    def place_group(self, st: _State, root: Slot, layout_proto: Layout, blockers: Counter,
                    parent_existing: Optional[Furniture] = None) -> list[_State]:
        """Alle guten Plätze für eine Gruppe (Hauptmöbel + Kinder) im Zustand `st`."""
        room = layout_proto.room
        base = Layout(room, [f.copy() for f in st.furniture], layout_proto.profile)
        baseline_local = self._hard_set(base, False)
        baseline_walk = None
        options = []
        if parent_existing is not None:          # Hauptmöbel ist Bestand: nur die Kinder dazustellen
            positions = [(parent_existing.x, parent_existing.y, parent_existing.rotation, "Bestand")]
            proto = parent_existing
        else:
            proto = self.make(root)
            positions = self.candidates(proto, room)
            if not positions:
                blockers["passt an keine Wand (zu groß)"] += 1
        for x, y, rot, where in positions:
            if parent_existing is None:
                f = proto.copy()
                f.x, f.y, f.rotation = x, y, rot
                trial = Layout(room, base.furniture + [f], base.profile)
                new = self._new_hard(trial, baseline_local, False)
                if new:
                    blockers.update(set(new))
                    continue
            else:
                f = parent_existing
                trial = Layout(room, list(base.furniture), base.profile)
            added, fill = self._add_children(trial, f, root, baseline_local)
            if None in added:
                blockers["Pflicht-Stück (z. B. Stuhl) passt nicht dazu"] += 1
                continue
            if parent_existing is None:
                fill += self._weight(root.priority)
            cost = self._soft_cost(trial)
            options.append((cost - fill, cost, fill, trial, added, f))
        options.sort(key=lambda o: (o[0], o[5].name, o[5].x, o[5].y, o[5].rotation))
        results, checked = [], 0
        for _, cost, fill, trial, added, f in options:
            if checked >= self.p["walkway_checks_per_state"] and results:
                break
            checked += 1
            if baseline_walk is None:
                baseline_walk = self._hard_set(base, True)
            new = self._new_hard(trial, baseline_walk, True)
            if new:
                blockers.update(set(new))
                continue
            placed = dict(st.placed)
            for s in added:
                placed[s.slot] = s.slot
            if parent_existing is None:
                placed[root.slot] = f.name
            results.append(_State(trial.furniture, placed, dict(st.missing), st.fill + fill, cost,
                                  describe_wall(f, room)))
            if len(results) >= self.p["beam_width"]:
                break
        return results

    def _add_children(self, trial: Layout, parent: Furniture, slot: Slot, baseline: set) -> tuple[list[Slot], float]:
        """Kinder an das Hauptmöbel hängen. Gibt (hinzugefügte Slots, Füllwert) zurück; fehlt ein Pflicht-Kind
        (attach.required), ist der Platz ungültig → ([None], 0)."""
        added, fill = [], 0.0
        for ch in slot.children:
            att = self._attach(ch, parent)
            if ch.existing or att is None:
                continue
            ok = False
            for iid in ch.items[ch.variant:]:
                c = self.attach_child(parent, self.make(ch, iid, parent=parent.name), att)
                trial.furniture.append(c)
                if self._new_hard(trial, baseline, False):
                    trial.furniture.pop()
                    continue
                added.append(ch)
                fill += self._weight(ch.priority)
                sub, subfill = self._add_children(trial, c, ch, baseline)
                added += sub
                fill += subfill
                ok = True
                break
            if not ok and ch.attach.get("required"):
                return [None], 0.0
        return added, fill

    # ---------------------------------------------------------------- Bestand zuordnen
    def _match_existing(self, roots: list[Slot], existing: list[Furniture]) -> list[str]:
        notes, used = [], set()
        for root in roots:
            for s in _walk(root):
                typ = self.cfg.catalog.item(s.item)["type"]
                match = next((f for f in existing if f.type == typ and f.name not in used), None)
                if match is not None:
                    s.existing = match.name
                    used.add(match.name)
                    match.slot = match.slot or s.slot
                    notes.append(f"{match.name} ist schon da – erfüllt „{s.slot.replace('_', ' ')}“, kein neues Stück.")
        return notes

    # ---------------------------------------------------------------- Hauptfunktion
    def plan(self, room: Room, existing: Optional[list[Furniture]] = None, profile: Optional[Profile] = None,
             explain: bool = True) -> PlanResult:
        profile = profile or Profile()
        existing = [f.copy() for f in (existing or [])]
        flexible = [f for f in existing if f.status in (FurnitureStatus.MOVABLE, FurnitureStatus.REPLACEABLE)]
        if flexible:
            return self._plan_flexible(room, [f for f in existing if f not in flexible], flexible, profile, explain)
        for f in existing:
            f.existing = True
            f.fixed = True
        roots, accessories = resolve_program(room, profile, self.cfg, self.extra_items)
        self._use_own_items(roots)
        notes = self._match_existing(roots, existing)
        assumptions = []
        if room.main_door is None:
            assumptions.append("Keine Tür bekannt – Kommandoposition, Eingang und Laufwege konnten nicht geprüft werden.")
        proto = Layout(room, existing, profile)

        best, promoted = None, []
        repair_notes: list[str] = []
        for attempt in range(self.p["max_repair_attempts"]):
            state = self._beam(roots, proto, existing, promoted)
            state = self._improve(state, roots, proto, existing, promoted)
            if best is None or state.key() < best.key():
                best = state
            missing = sorted(state.missing.values(), key=lambda m: (m.priority, m.slot))
            if not missing:
                break
            first = missing[0]
            if first.slot not in promoted:          # Reparatur 1: das wichtigste fehlende Stück früher stellen
                promoted.append(first.slot)
                continue
            if first.priority > 1 or not self._downgrade(roots, first.slot, repair_notes):
                break                              # Reparatur 2 (nur Basis-Möbel): größtes Stück verkleinern
        state = best
        final_labels = {self.cfg.catalog.item(f.item_id)["label"] for f in state.furniture if f.item_id}
        notes += [n for n, new_label in repair_notes if new_label in final_labels]   # nur, was wirklich gilt
        lay = Layout(room, state.furniture, profile)
        ev = evaluate(lay, self.cfg)
        placements = self._describe(lay, roots, ev, explain)
        notes += self._existing_notes(lay, ev)
        not_placed = list(state.missing.values()) + self._missing_children(lay, roots, state)
        not_placed.sort(key=lambda m: (m.priority, m.slot))
        result = PlanResult(lay, ev, placements, not_placed, notes, accessories, assumptions)
        if not self.extra_items and self._missing_anchor(result, roots):
            relaxed = self._plan_relaxed(room, existing, profile, explain, roots)
            if relaxed is not None:
                return relaxed
        return result

    # ---------------------------------------------------------------- Bestand, der umziehen darf
    def _plan_flexible(self, room, fixed, flexible, profile, explain) -> PlanResult:
        """Verschiebbare und ersetzbare Möbel werden wie neue geplant – aber mit ihren echten Maßen. Ersetzbare dürfen
        zusätzlich auf kleinere Katalog-Stücke desselben Typs ausweichen, wenn es sonst nicht passt: Größe für Größe,
        jeweils mit vollständiger Planung; der erste Plan ohne fehlendes Basis-Möbel und ohne Notlösung gewinnt."""
        items, own, notes = dict(self.cfg.catalog.items), {}, []
        roots = resolve_program(room, profile, self.cfg, self.extra_items)[0]
        types = {self.cfg.catalog.item(s.item)["type"] for r in roots for s in _walk(r)}
        beiwerk = types - {self.cfg.catalog.item(r.item)["type"] for r in roots}      # hängt an einem Hauptmöbel
        fixed, alle, flexible = list(fixed), flexible, []
        for f in alle:
            if f.type not in types:                # kein Platz im Raumprogramm vorgesehen (Klavier im Schlafzimmer …)
                f.status, f.fixed = FurnitureStatus.FIXED, True
                fixed.append(f)
                notes.append(f"{f.name} bleibt stehen: „{f.type}“ kommt im Plan für {room.room_type} nicht vor.")
                continue
            flexible.append(f)
            iid = f"{OWN_PREFIX}{f.name}"
            items[iid] = {"type": f.type, "label": f.name, "width": f.width, "depth": f.depth, "height": f.height}
            rule = None
            if f.type == "bett":
                rule = next((r for r in self.cfg.rules if r.check == "bed_fits_sleepers"), None)
                items[iid]["mattress_width"] = f.width - (rule.params.get("frame_m", 0.0) if rule else 0.0)
            smaller = []
            if f.status == FurnitureStatus.REPLACEABLE:
                need = 0.0
                if f.type == "bett" and rule is not None:          # nie schmaler, als die Schläfer brauchen
                    need = rule.params["min_mattress_m"].get(str(profile.sleepers_n), 0.0)
                smaller = sorted((k for k, it in self.cfg.catalog.items.items() if it["type"] == f.type
                                  and it.get("mattress_width", it["width"]) >= need - 1e-6
                                  and it["width"] * it["depth"] < f.width * f.depth - 1e-6
                                  and it["width"] <= f.width + 1e-6),
                                 key=lambda k: -self.cfg.catalog.items[k]["width"] * self.cfg.catalog.items[k]["depth"])
            own.setdefault(f.type, []).append([[iid] + smaller, 0])
        cfg = Config(self.cfg.rules, type(self.cfg.catalog)(self.cfg.catalog.types, items), self.cfg.programs,
                     self.cfg.priority_weights, self.cfg.defaults)
        best = None
        while True:
            pick = {t: [[v[0][v[1]]] for v in w] for t, w in own.items()}
            cand = Planner(cfg, self.extra_items, pick).plan(room, fixed, profile, explain)
            key = (sum(1 for n in cand.not_placed if n.priority == 1), not cand.feasible, len(cand.relaxations))
            if best is None or key < best[0]:
                best = (key, cand)
            steps = [v for w in own.values() for v in w if v[1] < len(v[0]) - 1]
            if best[0] == (0, False, 0) or not steps:
                break
            area = lambda v: items[v[0][v[1]]]["width"] * items[v[0][v[1]]]["depth"]      # noqa: E731
            max(steps, key=area)[1] += 1                             # das größte ersetzbare Stück eine Stufe kleiner
        res = best[1]
        by_item = {f"{OWN_PREFIX}{f.name}": f for f in flexible}
        rename = {}
        for f in res.layout.furniture:
            old = by_item.get(f.item_id)
            if old is None:
                continue
            rename[f.name] = old.name
            f.name, f.existing, f.status, f.item_id = old.name, True, old.status, ""
            way = math.dist((f.x, f.y), (old.x, old.y))
            if way > cfg.defaults["planner"]["wall_touch_m"] or f.rotation != old.rotation:
                notes.append(f"{old.name}: {way:.2f} m umstellen" + (" und drehen" if f.rotation != old.rotation else "")
                             + f" → {describe_position(f, res.layout)}")
        for f in res.layout.furniture:
            f.parent = rename.get(f.parent, f.parent)
        for p in res.placements:
            if p.name in rename:
                p.name, p.existing = rename[p.name], True
        kept = {f.name for f in res.layout.furniture}
        lost = [f for f in flexible if f.name not in kept and f.status != FurnitureStatus.FIXED
                and not (f.status == FurnitureStatus.REPLACEABLE
                         and any(x.type == f.type and not x.existing for x in res.layout.furniture))]
        lost = [f for f in lost if f.type not in beiwerk or not self._swap_in_own(f, res, notes)]
        if lost:                                   # nie ein vorhandenes Möbel verschwinden lassen: dann bleibt es stehen
            stay = {f.name for f in lost}
            for f in flexible:
                if f.name in stay:
                    f.status, f.fixed = FurnitureStatus.FIXED, True
            again = Planner(self.cfg, self.extra_items).plan(room, fixed + flexible, profile, explain)
            if res.feasible and not again.feasible and all(f.type in beiwerk for f in lost):
                # Ein Nachttisch, der stehen bliebe, versperrt z. B. die Tür: lieber ehrlich sagen, dass er hier
                # keinen Platz hat, als seinetwegen einen unbrauchbaren Plan zeigen.
                res.notes = notes + [f"{f.name}: neben dem Hauptmöbel ist hier kein Platz mehr – anderswo weiternutzen."
                                     for f in lost] + res.notes
                return res
            again.notes = notes + [f"{f.name} bleibt stehen: Es gibt keinen anderen Platz, der alle harten Regeln erfüllt."
                                   for f in lost] + again.notes
            return again
        for f in flexible:
            if f.name in kept:
                continue
            new = next((x for x in res.layout.furniture if x.type == f.type and not x.existing), None)
            if new is not None and f.status == FurnitureStatus.REPLACEABLE:
                saved = f.width * f.depth - new.width * new.depth
                notes.append(f"{f.name} ({f.width:.2f} × {f.depth:.2f} m) ist für den Raum zu groß → ersetzen durch "
                             f"{cfg.catalog.item(new.item_id)['label']}, spart {saved:.2f} m².")
        res.notes = notes + res.notes
        return res

    def _swap_in_own(self, f: Furniture, res: PlanResult, notes: list[str]) -> bool:
        """Auf der anderen Seite des Betts steht ein NEUER Nachttisch, während der eigene übrig bleibt? Dann den
        eigenen dorthin stellen (mit seinen echten Maßen, sofern die harten Regeln das zulassen)."""
        lay = res.layout
        for x in [x for x in lay.furniture if x.type == f.type and not x.existing]:
            own = copy.copy(f)
            own.rotation, own.parent, own.slot = x.rotation, x.parent, x.slot
            own.fixed = False
            shift = (f.depth - x.depth) / 2                     # Rückkante bleibt an der Wand
            own.x, own.y = x.x + x.front[0] * shift, x.y + x.front[1] * shift
            new = Layout(lay.room, [own if y is x else y for y in lay.furniture], lay.profile)
            ev = evaluate(new, self.cfg)
            if ev.feasible or not res.evaluation.feasible:
                for y in new.furniture:
                    if y.parent == x.name:
                        y.parent = own.name
                for p in res.placements:
                    if p.name == x.name:
                        p.name, p.existing = own.name, True
                res.layout, res.evaluation = new, ev
                notes.append(f"{f.name} → {describe_position(own, new)}")
                return True
        return False

    def _use_own_items(self, roots: list[Slot]) -> None:
        """Slots mit den vorhandenen Möbeln (statt Katalogware) füllen."""
        offen = {t: list(v) for t, v in self.own_items.items()}
        for root in roots:
            for s in _walk(root):
                typ = self.cfg.catalog.item(s.item)["type"]
                if offen.get(typ):
                    s.items, s.variant = offen[typ].pop(0), 0

    # ---------------------------------------------------------------- Notlösung bei Platzmangel
    def _missing_anchor(self, res: PlanResult, roots: list[Slot]) -> Optional[str]:
        """Fehlt ein Basis-Möbel (Priorität 1: Bett, Schrank, Dusche …)? Ohne es wäre der Vorschlag unbrauchbar."""
        for n in res.not_placed:
            if n.priority == 1 and any(r.slot == n.slot for r in roots):
                return n.slot
        return None

    def _plan_relaxed(self, room, existing, profile, explain, roots) -> Optional[PlanResult]:
        """Stufenweise, in fester Reihenfolge (defaults.json → planner.anchor_fallback), genau benannte Regeln
        lockern, bis alle Basis-Möbel passen. Jede Lockerung wird im Ergebnis offen ausgewiesen."""
        steps = self.p.get("anchor_fallback", [])
        overrides: dict[str, dict] = {}
        extra: dict[str, list[str]] = {}
        labels: list[str] = []
        for step in steps:
            if step.get("when") and not conditions_met(step["when"], room, profile or Profile()):
                continue
            if step.get("rule"):
                overrides.setdefault(step["rule"], {}).update(step.get("params", {}))
            for slot, items in step.get("slot_items", {}).items():
                extra.setdefault(slot, []).extend(items)
            labels.append(step["label"])
            cfg2 = relaxed_config(self.cfg, overrides)
            res = Planner(cfg2, extra or {"_": []}, self.own_items).plan(room, existing, profile, explain)
            if not Planner(cfg2, {"_": []})._missing_anchor(res, roots):
                res.relaxations = list(labels)
                res.assumptions.append("Notlösung wegen Platzmangel: " + "; ".join(labels) + ".")
                return res
        return None

    def _order(self, roots: list[Slot], promoted: tuple = ()) -> list[Slot]:
        """Priorität 1 → 3, Ankermöbel zuerst, große vor kleinen. `promoted`: Reparatur – diese Slots direkt
        nach dem ersten Ankermöbel stellen (sie haben vorher keinen Platz mehr gefunden)."""
        def key(s: Slot):
            it = self.cfg.catalog.item(s.item)
            anchor = self.cfg.catalog.type_info(it["type"]).get("anchor", False)
            return (s.priority, not anchor, -it["width"] * it["depth"], s.slot)
        order = sorted(roots, key=key)
        if promoted:
            front = [s for s in order if s.slot in promoted]
            rest = [s for s in order if s.slot not in promoted]
            order = rest[:1] + sorted(front, key=lambda s: promoted.index(s.slot)) + rest[1:]
        return order

    def _beam(self, roots: list[Slot], proto: Layout, existing: list[Furniture], promoted=()) -> _State:
        states = [_State([f.copy() for f in existing], {}, {})]
        for root in self._order(roots, tuple(promoted)):
            nxt = []
            for st in states:
                blockers: Counter = Counter()
                parent_existing = None
                if root.existing:
                    parent_existing = next(f for f in st.furniture if f.name == root.existing)
                    if not any(not c.existing for c in root.children):
                        nxt.append(st)
                        continue
                found = self.place_group(st, root, proto, blockers, parent_existing)
                if found:
                    nxt += found
                else:
                    miss = dict(st.missing)
                    miss[root.slot] = self._not_placed(root, blockers)
                    nxt.append(_State(st.furniture, dict(st.placed), miss, st.fill, st.cost))
            nxt.sort(key=lambda s: (s.key(), [(f.name, f.x, f.y, f.rotation) for f in s.furniture]))
            uniq, seen = [], set()
            for s in nxt:
                sig = tuple(sorted((f.name, round(f.x, 3), round(f.y, 3), f.rotation) for f in s.furniture))
                if sig not in seen:
                    seen.add(sig)
                    uniq.append(s)
            states = self._diverse(uniq, self.p["beam_width"])
        return states[0]

    @staticmethod
    def _diverse(states: list[_State], width: int) -> list[_State]:
        """Beste Zustände, aber mit echten Alternativen: zuerst je Wand-Tag der beste, dann der Rest."""
        picked, tags = [], set()
        for s in states:
            if s.tag not in tags:
                picked.append(s)
                tags.add(s.tag)
            if len(picked) >= width:
                break
        for s in states:
            if len(picked) >= width:
                break
            if s not in picked:
                picked.append(s)
        picked.sort(key=lambda s: s.key())
        return picked

    def _group_names(self, st: _State, root: Slot) -> set[str]:
        names = {self._name(s) for s in _walk(root)}
        return {f.name for f in st.furniture if f.name in names and not f.existing}

    def _improve(self, st: _State, roots: list[Slot], proto: Layout, existing: list[Furniture],
                 promoted=()) -> _State:
        """Lokale Verbesserung: jede Gruppe bei festem Rest neu stellen; Weggelassenes erneut versuchen."""
        for _ in range(self.p["local_search_passes"]):
            changed = False
            for root in self._order(roots, tuple(promoted)):
                if root.existing:
                    continue
                names = self._group_names(st, root)
                rest = _State([f for f in st.furniture if f.name not in names], {}, dict(st.missing))
                rest.missing.pop(root.slot, None)
                blockers: Counter = Counter()
                found = self.place_group(rest, root, proto, blockers)
                if not found:
                    continue
                cand = found[0]
                lay = Layout(proto.room, cand.furniture, proto.profile)
                new_fill = self._fill_of(lay, roots)
                old_fill = self._fill_of(Layout(proto.room, st.furniture, proto.profile), roots)
                new_cost = self._soft_cost(lay)
                old_cost = self._soft_cost(Layout(proto.room, st.furniture, proto.profile))
                if (new_fill, -new_cost) > (old_fill + 1e-9, -old_cost + self.p["score_tie_epsilon"]):
                    st = _State(cand.furniture, {**st.placed, **cand.placed}, cand.missing, new_fill, new_cost)
                    changed = True
            if not changed:
                break
        return st

    def _fill_of(self, lay: Layout, roots: list[Slot]) -> float:
        present = {f.slot for f in lay.furniture if not f.existing}
        return sum(self._weight(s.priority) for r in roots for s in _walk(r) if s.slot in present)

    def _downgrade(self, roots: list[Slot], missing_slot: str, notes: list) -> bool:
        """Platz schaffen nach Priorität: das größte Stück mit einer kleineren Alternative eine Stufe kleiner."""
        # Das fehlende Stück selbst zählt mit: ein Paar-Bett 160 darf auf 140 schrumpfen, statt ganz zu fehlen
        # (Buch SZ-47: „das Bett nicht beengen“ – lieber kleiner als gar nicht bzw. eingequetscht).
        cands = [s for r in roots for s in _walk(r) if s.variant < len(s.items) - 1
                 and not s.existing and self.cfg.catalog.is_floor(self.cfg.catalog.item(s.item)["type"])]
        if not cands:
            return False
        def size(s):
            it = self.cfg.catalog.item(s.item)
            return it["width"] * it["depth"]
        s = max(cands, key=lambda s: (size(s), s.priority, s.slot))
        old = self.cfg.catalog.item(s.item)["label"]
        s.variant += 1
        new = self.cfg.catalog.item(s.item)["label"]
        if s.slot == missing_slot:
            notes.append((f"{old} passt hier nicht regelkonform → {new} (kleinere bzw. platzsparende Variante; "
                          "lieber passend als gar nicht).", new))
        else:
            notes.append((f"Platz für „{missing_slot.replace('_', ' ')}“ geschaffen: {old} → {new} (kleinere bzw. "
                          "platzsparende Variante, weil ein Basis-Möbel sonst nicht passt).", new))
        return True

    def _missing_children(self, lay: Layout, roots: list[Slot], state: _State) -> list[NotPlaced]:
        """Angehängte Stücke (Nachttisch, Stuhl …), die beim fertigen Hauptmöbel keinen Platz hatten – mit Grund."""
        present = {f.slot for f in lay.furniture}
        names = {r.id: r.name for r in self.cfg.rules}
        out = []
        for root in roots:
            for s in _walk(root):
                for ch in s.children:
                    if ch.slot in present or ch.existing or ch.slot in state.missing:
                        continue
                    parent = next((f for f in lay.furniture if f.slot == s.slot), None)
                    if parent is None:
                        continue                          # Eltern fehlen → schon als fehlend gemeldet
                    att = self._attach(ch, parent)
                    if att is None:
                        continue                          # an diesem Tisch sitzen weniger Leute
                    probe = self.attach_child(parent, self.make(ch, parent=parent.name), att)
                    base = self._hard_set(lay, False)
                    new = self._new_hard(Layout(lay.room, lay.furniture + [probe], lay.profile), base, False)
                    why = ", ".join(sorted({names.get(r, r) for r in new})) or "kein Platz"
                    label = self.cfg.catalog.item(ch.item)["label"]
                    out.append(NotPlaced(ch.slot, label, ch.priority, f"neben/an {parent.name} kein Platz ({why})",
                                         dict(Counter(new))))
        return out

    def _not_placed(self, root: Slot, blockers: Counter) -> NotPlaced:
        label = self.cfg.catalog.item(root.item)["label"]
        names = {r.id: r.name for r in self.cfg.rules}
        top = blockers.most_common(3)
        if top:
            why = "; ".join(f"{n}× {names.get(rid, rid)}" for rid, n in top)
            reason = f"kein Platz, der alle harten Regeln erfüllt – blockiert durch: {why}"
        else:
            reason = "kein Platz gefunden"
        return NotPlaced(root.slot, label, root.priority, reason, dict(blockers))

    # ---------------------------------------------------------------- Begründungen
    def _describe(self, lay: Layout, roots: list[Slot], ev: Evaluation, explain: bool) -> list[Placement]:
        slots = {s.slot: s for r in roots for s in _walk(r)}
        res = []
        for f in lay.furniture:
            s = slots.get(f.slot)
            label = self.cfg.catalog.item(f.item_id)["label"] if f.item_id else self.cfg.catalog.label(f.type)
            comp = [f"{rule.name}: {v.message}" for rule, v in ev.violations_for(f.name)]
            p = Placement(f.name, f.slot, s.priority if s else 0, f.item_id, label, describe_position(f, lay),
                          s.reason if s else "", [], comp, f.existing)
            if explain and not f.parent and not f.existing and s is not None:
                p.why_here = self._why_here(lay, f, s, ev)
            res.append(p)
        return res

    def _why_here(self, lay: Layout, f: Furniture, slot: Slot, ev: Evaluation) -> list[str]:
        here = describe_wall(f, lay.room)
        names = {self._name(s) for s in _walk(slot)}
        rest = _State([x for x in lay.furniture if x.name not in names], {}, {})
        best_alt = None
        proto = Layout(lay.room, [], lay.profile)
        for x, y, rot, where in self.candidates(f, lay.room):
            probe = f.copy()
            probe.x, probe.y, probe.rotation = x, y, rot
            if describe_wall(probe, lay.room) == here:
                continue
            trial = Layout(lay.room, rest.furniture + [probe], lay.profile)
            if self._new_hard(trial, self._hard_set(Layout(lay.room, rest.furniture, lay.profile), False), False):
                continue
            added, _ = self._add_children(trial, probe, slot, set())
            cost = self._soft_cost(trial)
            if best_alt is None or cost < best_alt[0]:
                best_alt = (cost, trial, describe_wall(probe, lay.room))
        out = []
        sat = [r.rule.name for r in ev.results if not r.rule.is_hard and r.active and r.applicable and r.ok
               and f.type in subject_types(r.rule.check, r.rule.params)]
        if sat:
            out.append("erfüllt: " + ", ".join(sat[:4]))
        if best_alt is None:
            out.append(f"{here}: einziger Bereich, an dem alle harten Regeln erfüllt sind")
            return out
        alt_ev = evaluate(best_alt[1], self.cfg)
        worse = []
        for r in alt_ev.results:
            if r.rule.is_hard or not r.active:
                continue
            now = ev.result(r.rule.id).penalty
            if r.penalty - now > self.p["explain_min_diff"]:
                worse.append((r.rule.weight * (r.penalty - now), r.rule.name))
        worse.sort(reverse=True)
        if worse:
            out.append(f"besser als {best_alt[2]}: dort schlechter bei " + ", ".join(n for _, n in worse[:3]))
        else:
            out.append(f"gleich gut wie {best_alt[2]} – gewählt nach fester Reihenfolge (deterministisch)")
        return out

    def _existing_notes(self, lay: Layout, ev: Evaluation) -> list[str]:
        notes = []
        for f in lay.furniture:
            if not f.existing:
                continue
            hard = [(r, v) for r, v in ev.violations_for(f.name) if r.is_hard]
            if hard:
                notes.append(f"Bestand: {f.name} verletzt „{hard[0][0].name}“ ({hard[0][1].message}) – "
                             "bitte umstellen; Vorschlag: " + self._suggest_move(lay, f))
        return notes

    def _suggest_move(self, lay: Layout, f: Furniture) -> str:
        others = [x for x in lay.furniture if x.name != f.name and x.parent != f.name]
        base = Layout(lay.room, others, lay.profile)
        baseline = self._hard_set(base, True)
        best = None
        for x, y, rot, where in self.candidates(f, lay.room):
            probe = f.copy()
            probe.x, probe.y, probe.rotation = x, y, rot
            trial = Layout(lay.room, others + [probe], lay.profile)
            if self._new_hard(trial, baseline, False):
                continue
            cost = self._soft_cost(trial)
            if best is None or cost < best[0]:
                best = (cost, trial, probe)
        if best is None or self._new_hard(best[1], baseline, True):
            return "kein regelkonformer Platz gefunden."
        return describe_position(best[2], best[1]) + "."


def relaxed_config(cfg: Config, overrides: dict[str, dict]) -> Config:
    """Kopie der Konfiguration mit überschriebenen Regel-Parametern (Original bleibt unverändert)."""
    import dataclasses
    rules = [dataclasses.replace(r, params={**r.params, **overrides[r.id]}) if r.id in overrides else r
             for r in cfg.rules]
    return Config(rules, cfg.catalog, cfg.programs, cfg.priority_weights, cfg.defaults)


# ====================================================================== Texte
def describe_wall(f: Furniture, room: Room, cfg: Optional[Config] = None) -> str:
    if f.parent:
        return f"bei {f.parent}"
    cfg = cfg or load_config()
    touch = cfg.defaults["planner"]["wall_touch_m"]
    wall = g.wall_in_direction(f.back)
    if g.gap_to_wall(f, room, f.back) <= touch:
        return f"Wand {WALL_DE[wall]}"
    front_wall = g.wall_in_direction(f.front)
    if g.gap_to_wall(f, room, f.front) <= touch:
        return f"Wand {WALL_DE[front_wall]} (zur Wand gedreht)"
    gap = cfg.catalog.type_info(f.type).get("back_clearance", 0.0)
    if gap and g.gap_to_wall(f, room, f.back) <= gap + touch:
        return f"Wand {WALL_DE[wall]} (Stuhl davor)"
    return "frei im Raum"


def describe_position(f: Furniture, lay: Layout) -> str:
    room = lay.room
    if f.parent:
        side = {"nachttisch": "neben", "tischleuchte": "auf", "teppich": "unter", "couchtisch": "vor",
                "stuhl": "an"}.get(f.type, "bei")
        return f"{side} {f.parent}"
    w = describe_wall(f, room)
    wall = g.wall_in_direction(f.back)
    along = f.x if wall in ("bottom", "top") else f.y
    look = {0: "oben", 90: "rechts", 180: "unten", 270: "links"}[f.rotation]
    if w.startswith("Wand"):
        return f"{w}, Mitte bei {along:.2f} m, Blick nach {look}"
    return f"{w} (x={f.x:.2f}, y={f.y:.2f}), Blick nach {look}"


def plan_room(room: Room, existing: Optional[list[Furniture]] = None, profile: Optional[Profile] = None,
              cfg: Optional[Config] = None, explain: bool = True) -> PlanResult:
    return Planner(cfg).plan(room, existing, profile, explain)
