"""
Rückfragen und 3-Optionen-Logik bei unvollständigem Scan.

Zeigt ein Foto nur einen Teil des Raums, fehlt die Tür oder sind die Maße unsicher, dann
  1. stellt das System gezielte Rückfragen (Grundriss/Vogelperspektive, Türlage, Maße, Fenster) und
  2. erzeugt – solange keine Antwort da ist – genau drei realistische Raum-Szenarien und richtet jedes
     regelkonform ein. Jede Annahme wird offen genannt.

Szenarien sind deterministisch: gleiche Eingabe → gleiche drei Optionen.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .models import WALL_DE, WALLS, Furniture, Opening, OpeningKind, Profile, Room, ScanFlags
from .planner import PlanResult, Planner
from .rules import Config, load_config

OPPOSITE = {"bottom": "top", "top": "bottom", "left": "right", "right": "left"}
# Aus Sicht des Fotos (Kamera schaut Richtung „top“): wie heißt die Wand für Menschen?
PHOTO_NAME = {"top": "gegenüber", "left": "links", "right": "rechts", "bottom": "hinter dir (Kameraseite)"}


@dataclass
class Question:
    id: str
    text: str
    why: str
    options: list[str] = field(default_factory=list)   # zum Antippen; „weiß nicht“ ist immer dabei
    kind: str = "choice"                                 # choice | photo


@dataclass
class Scenario:
    id: str
    title: str
    room: Room
    assumptions: list[str]
    plan: Optional[PlanResult] = None


@dataclass
class Outcome:
    questions: list[Question] = field(default_factory=list)
    scenarios: list[Scenario] = field(default_factory=list)
    plan: Optional[PlanResult] = None          # nur wenn nichts unsicher war
    preference_questions: list[Question] = field(default_factory=list)   # Personen, Pflanzen … (blockieren nie)
    assumed: list[str] = field(default_factory=list)                     # Annahmen, solange Antworten fehlen
    profile: Optional[Profile] = None

    @property
    def needs_input(self) -> bool:
        return bool(self.questions)

    @property
    def wants_floorplan(self) -> bool:
        """Grundriss/Vogelperspektive würde die Unsicherheit beseitigen (Tür unklar oder nur Teilansicht)."""
        return any(q.id in ("door", "photo") for q in self.questions)

    @property
    def plans(self) -> list[tuple[Optional[str], PlanResult]]:
        return [(None, self.plan)] if self.plan else [(s.title, s.plan) for s in self.scenarios]


# ====================================================================== Rückfragen
# Grundsatz: 1 Foto reicht. Gefragt wird nur, was die Einrichtung wirklich ändert – höchstens
# `questions.max_questions` Fragen, alle zum Antippen. Ein zweites Foto wird nur verlangt, wenn nach den
# Antworten noch Wände unbekannt wären (Teilansicht).
DOOR_WALL = {"hinter mir": "bottom", "links": "left", "rechts": "right", "gegenüber": "top"}
DOOR_POS_SIDE = ["nah bei mir", "in der Mitte", "weit weg"]          # Tür links/rechts
DOOR_POS_FRONT = ["links", "in der Mitte", "rechts"]                 # Tür gegenüber/hinter mir (aus Kamerasicht)
WINDOW_ANSWERS = {"keine weiteren": None, "eins hinter mir": "bottom", "eins links": "left", "eins rechts": "right",
                  "eins gegenüber": "top"}


def questions_for(room: Optional[Room], flags: ScanFlags, cfg: Optional[Config] = None) -> list[Question]:
    cfg = cfg or load_config()
    q = cfg.defaults["questions"]
    unk = q["unknown"]
    qs: list[Question] = []
    if flags.missing_door:
        qs.append(Question("door", "Wo ist die Zimmertür – von deinem Foto aus gesehen? Am genauesten: ein "
                                   "Grundriss bzw. eine Skizze von oben (Vogelperspektive) mit Tür und Fenstern.",
                           "Ohne Tür lassen sich Kommandoposition, Eingang und Laufwege nicht prüfen – die Tür "
                           "bestimmt, wo das Bett hin darf.",
                           list(DOOR_WALL) + [q["floorplan_option"], unk]))
    if flags.unknown_dimensions and not flags.depth_known:
        qs.append(Question("behind", "Wie viel Platz war hinter dir bis zur Wand, als du fotografiert hast?",
                           "Die Wand hinter der Kamera ist nicht im Bild – damit kenne ich die Raumtiefe.",
                           list(q["behind_m"]) + [unk]))
    if flags.unknown_dimensions and not flags.width_known:
        qs.append(Question("width", "Wie breit ist der Raum ungefähr (von links nach rechts im Foto)?",
                           "Eine Seitenwand war nicht (ganz) im Bild.", list(q["width_m"]) + [unk]))
    if flags.unknown_windows:
        qs.append(Question("windows", "Gibt es noch ein Fenster oder eine Balkontür, das nicht im Foto ist?",
                           "Vor Fenstern gilt eine Sperrzone für Schränke und hohe Möbel.",
                           list(WINDOW_ANSWERS) + [unk]))
    if flags.partial_view and len(flags.visible_walls) < 2:
        qs.append(Question("photo", "Optional für ein genaueres Ergebnis: ein zweites Foto aus der gegenüberliegenden "
                                    "Ecke (oder ein Grundriss / Handskizze mit Maßen).",
                           "Im Foto ist nur ein kleiner Teil des Raums zu sehen.",
                           ["Foto hinzufügen", "Grundriss hinzufügen", "ohne weiter"], kind="photo"))
    return qs[: q["max_questions"]]


def door_position_question(answers: dict, cfg: Optional[Config] = None) -> Optional[Question]:
    """Nachfrage nach der Lage an der Wand – nur wenn die Wand beantwortet wurde."""
    cfg = cfg or load_config()
    wall = DOOR_WALL.get(answers.get("door", ""))
    if wall is None:
        return None
    opts = DOOR_POS_SIDE if wall in ("left", "right") else DOOR_POS_FRONT
    return Question("door_pos", "Wo an dieser Wand ungefähr?", "Bestimmt Eingangsbereich und Türflucht.",
                    opts + [cfg.defaults["questions"]["unknown"]])


def apply_answers(room: Room, flags: ScanFlags, answers: dict, cfg: Optional[Config] = None) -> tuple[Room, ScanFlags]:
    """Antworten (Text der angetippten Option) in Raum + Flags übernehmen. „weiß nicht“ lässt das Flag stehen."""
    cfg = cfg or load_config()
    q, sc = cfg.defaults["questions"], cfg.defaults["scenarios"]
    r, f = room.copy(), ScanFlags(**{**flags.__dict__, "notes": list(flags.notes)})
    cam = f.camera_xy or (r.width / 2, 0.0)

    behind = q["behind_m"].get(answers.get("behind", ""))
    if behind is not None and not f.depth_known:
        r.depth += behind                                   # gemessen war: Kamera → Wand gegenüber
        for o in r.openings:
            if o.wall in ("left", "right"):
                o.offset += behind
        cam = (cam[0], cam[1] + behind)
        f.depth_known = True
    width = q["width_m"].get(answers.get("width", ""))
    if width is not None and not f.width_known:
        r.width = max(width, r.width)
        f.width_known = True
    if f.width_known and f.depth_known:
        f.unknown_dimensions = False

    wall = DOOR_WALL.get(answers.get("door", ""))
    if wall is not None:
        L, dw, gap = r.wall_length(wall), sc["door_width_m"], sc["door_corner_gap_m"]
        pos = answers.get("door_pos", "in der Mitte")
        if wall in ("left", "right"):
            near = min(max(cam[1] - dw / 2, gap), L - dw - gap)
            off = {"nah bei mir": near, "weit weg": L - dw - gap}.get(pos, (L - dw) / 2)
        else:
            off = {"links": gap, "rechts": L - dw - gap}.get(pos, (L - dw) / 2)
        r.openings = [o for o in r.openings if o.kind != OpeningKind.DOOR]
        r.openings.append(Opening(OpeningKind.DOOR, wall, round(max(0.0, off), 2), dw, is_main=True))
        f.missing_door = False

    ans_w = answers.get("windows")
    if ans_w in WINDOW_ANSWERS:
        w_wall = WINDOW_ANSWERS[ans_w]
        if w_wall is not None:
            L = r.wall_length(w_wall)
            ww = min(sc["window_width_m"], L - 0.4)
            r.openings.append(Opening(OpeningKind.WINDOW, w_wall, round((L - ww) / 2, 2), ww,
                                      sill_height=sc["window_sill_m"], uncertain=True))
            f.notes.append(f"Fenster an der Wand {WALL_DE[w_wall]} mittig angenommen (Brüstung {sc['window_sill_m']} m).")
        f.unknown_windows = False
    f.camera_xy = cam
    f.partial_view = f.partial_view and (f.missing_door or f.unknown_dimensions or f.unknown_windows)
    r.flags = f
    return r, f


# ====================================================================== Szenarien
def _free_spans(room: Room, wall: str) -> list[tuple[float, float]]:
    """Wandabschnitte ohne Öffnung."""
    L = room.wall_length(wall)
    occ = sorted((o.offset, o.end) for o in room.openings if o.wall == wall)
    spans, pos = [], 0.0
    for a, b in occ:
        if a > pos:
            spans.append((pos, a))
        pos = max(pos, b)
    if pos < L:
        spans.append((pos, L))
    return spans


def door_candidates(room: Room, flags: ScanFlags, cfg: Config) -> list[tuple[str, float, str]]:
    """Mögliche Türlagen (Wand, offset, Beschreibung), nach Plausibilität sortiert:
    1. Wände, die im Foto nicht zu sehen waren (die Tür ist sehr oft hinter der Kamera),
    2. Wände ohne Fenster, 3. Tür nahe einer Ecke (so werden die meisten Zimmertüren gesetzt)."""
    sc = cfg.defaults["scenarios"]
    w, gap = sc["door_width_m"], sc["door_corner_gap_m"]
    win_walls = {o.wall for o in room.windows}
    hidden = [x for x in WALLS if x not in flags.visible_walls]
    cands = []
    for wall in WALLS:
        for a, b in _free_spans(room, wall):
            if b - a < w + gap:
                continue
            for corner, off in (("links/unten", a + gap), ("rechts/oben", b - gap - w)):
                rank = (0 if wall in hidden else 1, 1 if wall in win_walls else 0,
                        0 if off <= gap + 1e-6 or off + w >= room.wall_length(wall) - gap - 1e-6 else 1)
                cands.append((rank, wall, round(off, 3), corner))
    cands.sort(key=lambda c: (c[0], WALLS.index(c[1]), c[2]))
    out, seen = [], set()
    for _, wall, off, corner in cands:
        if (wall, off) in seen:
            continue
        seen.add((wall, off))
        side = _corner_text(room, wall, off, w)
        out.append((wall, off, f"Tür an der Wand {WALL_DE[wall]} ({PHOTO_NAME[wall]}), {side}"))
    return out


def _corner_text(room: Room, wall: str, off: float, width: float) -> str:
    L = room.wall_length(wall)
    if off < L / 2 - width / 2:
        return "nahe der linken Ecke" if wall in ("bottom", "top") else "nahe der unteren Ecke"
    return "nahe der rechten Ecke" if wall in ("bottom", "top") else "nahe der oberen Ecke"


def _pick_distinct(cands: list, n: int) -> list:
    """n Kandidaten mit möglichst verschiedenen Wänden (sonst verschiedenen Ecken)."""
    picked = []
    for c in cands:
        if len(picked) >= n:
            break
        if all(c[0] != p[0] for p in picked):
            picked.append(c)
    for c in cands:
        if len(picked) >= n:
            break
        if c not in picked and all(abs(c[1] - p[1]) > 0.5 or c[0] != p[0] for p in picked):
            picked.append(c)
    return picked


def _resize(room: Room, width: float, depth: float) -> Room:
    """Raum auf neue Maße bringen; Öffnungen behalten ihre relative Lage."""
    r = room.copy()
    sx, sy = width / room.width, depth / room.depth
    r.width, r.depth = width, depth
    for o in r.openings:
        f = sx if o.wall in ("bottom", "top") else sy
        L = r.wall_length(o.wall)
        o.offset = min(max(0.0, o.offset * f), max(0.0, L - o.width))
        o.uncertain = True
    return r


def make_scenarios(room: Room, flags: ScanFlags, cfg: Optional[Config] = None) -> list[Scenario]:
    cfg = cfg or load_config()
    sc = cfg.defaults["scenarios"]
    n = sc["count"]
    sizes = sc["typical_sizes"].get(room.room_type)
    variants: list[tuple[Room, list[str], str]] = []

    # --- Maße
    if flags.unknown_dimensions and sizes:
        order = [1, 0, 2]                      # mittel zuerst (am wahrscheinlichsten), dann klein, groß
        both_unknown = flags.width_known and flags.depth_known      # Altfall: nichts Genaueres bekannt
        dims = []
        for k, i in enumerate(order):
            tw, td = sizes[i]
            # Gemessenes bleibt; nur Geschätztes variiert – aber nie kleiner als im Foto sichtbar
            w = tw if both_unknown else (room.width if flags.width_known else max(tw, room.width))
            d = td if both_unknown else (room.depth if flags.depth_known else max(td, room.depth))
            dims.append(((round(w, 2), round(d, 2)), ("mittel", "klein", "groß")[k]))
    else:
        dims = [((room.width, room.depth), None)] * n

    # --- Fenster: bei unbekannten Fenstern variiert jede Option die Annahme
    base = room.copy()
    base.flags = ScanFlags()
    if flags.unknown_windows:
        if base.windows:
            win_walls = [None, "bottom", "left" if "left" not in flags.visible_walls else "right"]
        else:
            win_walls = ["top", "bottom", "left"]
    else:
        win_walls = [None] * n

    for k in range(n):
        (w, d), label = dims[k]
        r = _resize(base, w, d) if (w, d) != (base.width, base.depth) else base.copy()
        notes = []
        if label:
            notes.append(f"angenommen: Raumgröße {label}, {w:.2f} × {d:.2f} m (typisch für {room.room_type})")
        ww_wall = win_walls[k % len(win_walls)]
        if flags.unknown_windows:
            if ww_wall is None:
                notes.append("angenommen: keine weiteren Fenster außer den erkannten")
            else:
                L = r.wall_length(ww_wall)
                ww = min(sc["window_width_m"], L - 0.4)
                r.openings.append(Opening(OpeningKind.WINDOW, ww_wall, round((L - ww) / 2, 3), ww,
                                          sill_height=sc["window_sill_m"], uncertain=True))
                notes.append(f"angenommen: Fenster mittig an der Wand {WALL_DE[ww_wall]} ({PHOTO_NAME[ww_wall]}), "
                             f"Brüstung {sc['window_sill_m']:.2f} m")
        variants.append((r, notes, label or ""))

    # --- Tür
    if flags.missing_door or room.main_door is None:
        # Türkandidaten auf dem ersten Szenario-Raum bestimmen, dann je Szenario einen anderen
        cands = door_candidates(variants[0][0], flags, cfg)
        chosen = _pick_distinct(cands, n)
        for k, (r, notes, label) in enumerate(variants):
            if k >= len(chosen):
                break
            wall, off, text = chosen[k]
            L = r.wall_length(wall)
            dw = sc["door_width_m"]
            off = min(off * (L / variants[0][0].wall_length(wall)), L - dw)
            r.openings = [o for o in r.openings if o.kind != OpeningKind.DOOR]
            clash = [o for o in r.openings if o.wall == wall and min(o.end, off + dw) - max(o.offset, off) > 0]
            r.openings = [o for o in r.openings if o not in clash]     # angenommenes Fenster weicht der Tür
            r.openings.append(Opening(OpeningKind.DOOR, wall, round(off, 3), dw, is_main=True, uncertain=True))
            notes.insert(0, "angenommen: " + text)
            if clash:
                notes[:] = [x for x in notes if "Fenster mittig an der Wand " + WALL_DE[wall] not in x]

    letters = "ABCDEFG"
    out = []
    for k, (r, notes, label) in enumerate(variants[:n]):
        door = r.main_door
        title = f"Option {letters[k]}: " + (f"Tür {WALL_DE[door.wall]}" if door else "ohne Tür") + \
                (f", Raum {r.width:.1f} × {r.depth:.1f} m" if label else "")
        out.append(Scenario(letters[k], title, r, notes))
    return out


# ====================================================================== Einstieg
def plan_with_uncertainty(room: Room, flags: Optional[ScanFlags] = None, existing: Optional[list[Furniture]] = None,
                          profile: Optional[Profile] = None, cfg: Optional[Config] = None,
                          answers: Optional[dict] = None) -> Outcome:
    """Ist nichts Wesentliches unsicher → ein Plan. Sonst → Rückfragen + 3 Szenarien mit je einem regelkonformen
    Plan. `answers`: bereits angetippte Antworten (werden zuerst übernommen)."""
    cfg = cfg or load_config()
    from .preferences import apply_preferences, assumed_defaults, preference_questions
    profile = apply_preferences(profile, answers or {}, cfg)
    pref_qs = preference_questions(room.room_type, profile, cfg)
    assumed = assumed_defaults(room.room_type, profile, cfg)
    flags = flags or room.flags
    if room.main_door is None and not flags.missing_door:
        flags = ScanFlags(**{**flags.__dict__, "missing_door": True})
    if answers:
        room, flags = apply_answers(room, flags, answers, cfg)
    planner = Planner(cfg)
    qs = [q for q in questions_for(room, flags, cfg) if not answers or q.id not in answers]
    if not (flags.missing_door or flags.unknown_dimensions or flags.unknown_windows):
        out = Outcome(plan=planner.plan(room, existing, profile), preference_questions=pref_qs, assumed=assumed,
                      profile=profile)
        out.questions = [q for q in qs if q.kind == "photo"]       # höchstens noch: optionales 2. Foto
        if flags.partial_view:
            out.plan.assumptions.append("Teilansicht: Der Raum ist nicht ganz im Bild – Tür, Maße und Fenster "
                                        "stammen aus deinen Antworten.")
        return out
    scen = make_scenarios(room, flags, cfg)
    for s in scen:
        kept = [f for f in (existing or []) if _fits(f, s.room)]
        s.plan = planner.plan(s.room, kept, profile)
        if len(kept) < len(existing or []):
            s.assumptions.append("Vorhandene Möbel außerhalb dieses Szenario-Raums wurden ignoriert.")
    return Outcome(questions=qs, scenarios=scen, preference_questions=pref_qs, assumed=assumed, profile=profile)


def _fits(f: Furniture, room: Room) -> bool:
    x1, y1, x2, y2 = f.rect
    return x1 >= 0 and y1 >= 0 and x2 <= room.width and y2 <= room.depth
