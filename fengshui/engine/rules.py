"""
Regeldefinitionen und Konfiguration – strikt getrennt von der Auswertungslogik.

    config/rules.json          → RuleDefinition (id, name, room_types, kind, weight, check, params …)
    config/furniture.json      → Möbelkatalog (Typ-Verhalten + konkrete Stücke mit Maßen)
    config/room_programs.json  → was in welchen Raum gehört (Basis/Ergänzung, Priorität)
    config/defaults.json       → Planer- und Szenario-Parameter

Die Prüffunktionen stehen in checks.py und werden über ihren Namen (`check`) gefunden.
Eigene Konfiguration: `load_config("mein/ordner")` – fehlende Dateien kommen aus dem Standardordner.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Optional

from .models import Profile, Room, RuleKind

CONFIG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config")
ALL_ROOMS = "*"


class ConfigError(ValueError):
    """Fehler in einer Konfigurationsdatei (mit verständlicher Meldung)."""


@dataclass(frozen=True)
class RuleDefinition:
    id: str
    name: str
    kind: RuleKind
    room_types: tuple[str, ...]
    weight: float
    check: str
    params: dict[str, Any] = field(default_factory=dict, hash=False, compare=False)
    source: str = ""
    legacy: tuple[str, ...] = ()
    when: dict[str, Any] = field(default_factory=dict, hash=False, compare=False)
    book: tuple[str, ...] = ()

    @property
    def is_hard(self) -> bool:
        return self.kind == RuleKind.HARD

    def applies(self, room: Room, profile: Profile) -> bool:
        if ALL_ROOMS not in self.room_types and room.room_type not in self.room_types:
            return False
        return conditions_met(self.when, room, profile)


def conditions_met(when: Optional[dict], room: Room, profile: Profile) -> bool:
    """Gemeinsame Bedingungs-Sprache für Regeln und Raumprogramme."""
    for key, val in (when or {}).items():
        if key == "min_area":
            if room.area < val:
                return False
        elif key == "max_area":
            if room.area > val:
                return False
        elif key == "has_window":
            if bool(room.windows) != bool(val):
                return False
        elif key.startswith("profile."):
            if profile.get(key.split(".", 1)[1]) != val:
                return False
        elif key.startswith("profile_not."):
            if profile.get(key.split(".", 1)[1]) == val:
                return False
        elif key.startswith("profile_min."):
            v = profile.get(key.split(".", 1)[1])
            if v is None or v < val:
                return False
        elif key.startswith("profile_max."):
            v = profile.get(key.split(".", 1)[1])
            if v is None or v > val:
                return False
        else:
            raise ConfigError(f"Unbekannte Bedingung '{key}' (erlaubt: min_area, max_area, has_window, "
                              "profile.<feld>, profile_not.<feld>, profile_min.<feld>, profile_max.<feld>)")
    return True


@dataclass
class Catalog:
    types: dict[str, dict]
    items: dict[str, dict]

    def item(self, item_id: str) -> dict:
        try:
            return self.items[item_id]
        except KeyError:
            raise ConfigError(f"Möbel '{item_id}' fehlt in furniture.json") from None

    def type_info(self, typ: str) -> dict:
        return self.types.get(typ, {})

    def is_floor(self, typ: str) -> bool:
        return self.type_info(typ).get("floor", True)

    def label(self, typ: str) -> str:
        return self.type_info(typ).get("label", typ)


@dataclass
class Config:
    rules: list[RuleDefinition]
    catalog: Catalog
    programs: dict[str, dict]
    priority_weights: dict[int, float]
    defaults: dict[str, Any]

    def rule(self, rule_id: str) -> RuleDefinition:
        for r in self.rules:
            if r.id == rule_id:
                return r
        raise KeyError(rule_id)

    @property
    def hard_rules(self) -> list[RuleDefinition]:
        return [r for r in self.rules if r.is_hard]

    @property
    def soft_rules(self) -> list[RuleDefinition]:
        return [r for r in self.rules if not r.is_hard]

    def applicable(self, room: Room, profile: Profile) -> list[RuleDefinition]:
        return [r for r in self.rules if r.applies(room, profile)]


def _read(name: str, folder: Optional[str]) -> dict:
    for base in ([folder] if folder else []) + [CONFIG_DIR]:
        path = os.path.join(base, name)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                try:
                    return json.load(fh)
                except json.JSONDecodeError as e:
                    raise ConfigError(f"{path}: kein gültiges JSON ({e})") from None
    raise ConfigError(f"Konfigurationsdatei {name} nicht gefunden")


def parse_rules(data: dict) -> list[RuleDefinition]:
    from .checks import CHECKS          # Registry der Prüffunktionen
    rules, seen = [], set()
    for i, raw in enumerate(data.get("rules", [])):
        where = f"rules.json, Regel #{i + 1} ({raw.get('id', '?')})"
        for key in ("id", "name", "kind", "room_types", "weight", "check"):
            if key not in raw:
                raise ConfigError(f"{where}: Feld '{key}' fehlt")
        if raw["id"] in seen:
            raise ConfigError(f"{where}: id doppelt vergeben")
        seen.add(raw["id"])
        try:
            kind = RuleKind(raw["kind"])
        except ValueError:
            raise ConfigError(f"{where}: kind muss 'hard' oder 'soft' sein") from None
        if raw["check"] not in CHECKS:
            raise ConfigError(f"{where}: Prüffunktion '{raw['check']}' gibt es nicht (vorhanden: {sorted(CHECKS)})")
        if not isinstance(raw["weight"], (int, float)) or raw["weight"] <= 0:
            raise ConfigError(f"{where}: weight muss > 0 sein")
        if not raw["room_types"]:
            raise ConfigError(f"{where}: room_types darf nicht leer sein (['*'] = alle Räume)")
        rules.append(RuleDefinition(
            id=raw["id"], name=raw["name"], kind=kind, room_types=tuple(raw["room_types"]),
            weight=float(raw["weight"]), check=raw["check"], params=dict(raw.get("params", {})),
            source=raw.get("source", ""), legacy=tuple(raw.get("legacy", [])), when=dict(raw.get("when", {})),
            book=tuple(raw.get("book", []))))
    return rules


def _validate_programs(programs: dict, catalog: Catalog) -> None:
    for room_type, prog in programs.items():
        slots = {s["slot"] for s in prog.get("slots", [])}
        for s in prog.get("slots", []):
            where = f"room_programs.json, {room_type}/{s.get('slot', '?')}"
            if s.get("priority") not in (1, 2, 3):
                raise ConfigError(f"{where}: priority muss 1, 2 oder 3 sein")
            lists = [s.get("choices", [])] + [c["choices"] for c in s.get("choices_if", [])]
            if not s.get("choices"):
                raise ConfigError(f"{where}: choices fehlt")
            for lst in lists:
                for c in lst:
                    catalog.item(c["item"])
            for c in s.get("count_if", []):
                if "when" not in c or not isinstance(c.get("count"), int) or c["count"] < 1:
                    raise ConfigError(f"{where}: count_if braucht 'when' und eine positive ganze Zahl 'count'")
            att = s.get("attach")
            if att and att.get("to") not in slots:
                raise ConfigError(f"{where}: attach.to='{att.get('to')}' ist kein Slot dieses Raums")


@lru_cache(maxsize=8)
def load_config(folder: Optional[str] = None) -> Config:
    fur = _read("furniture.json", folder)
    catalog = Catalog(fur["types"], fur["items"])
    for iid, it in catalog.items.items():
        if it.get("type") not in catalog.types:
            raise ConfigError(f"furniture.json: Möbel '{iid}' hat unbekannten Typ '{it.get('type')}'")
        for k in ("width", "depth", "height"):
            if not isinstance(it.get(k), (int, float)) or it[k] <= 0:
                raise ConfigError(f"furniture.json: Möbel '{iid}' braucht ein positives '{k}'")
    progs = _read("room_programs.json", folder)
    _validate_programs(progs["programs"], catalog)
    return Config(
        rules=parse_rules(_read("rules.json", folder)),
        catalog=catalog,
        programs=progs["programs"],
        priority_weights={int(k): float(v) for k, v in progs.get("priority_weights", {}).items()},
        defaults=_read("defaults.json", folder),
    )


def book_references(rule: RuleDefinition) -> list[str]:
    """Buchregel-IDs (fengshui/buchregeln.py), die über die alten Prüfungen auf diese Regel zeigen."""
    try:
        from ..buchregeln import BUCHREGELN
    except Exception:                      # Engine läuft auch ohne die alte Regelbasis
        return []
    refs = list(rule.book)
    known = {b.id for b in BUCHREGELN}
    for r in refs:
        if r not in known:
            raise ConfigError(f"rules.json, {rule.id}: Buchregel '{r}' gibt es nicht in fengshui/buchregeln.py")
    wanted = {f"grundriss:{x}" for x in rule.legacy}
    for b in BUCHREGELN:
        if wanted & set(b.pruefung) and b.id not in refs:
            refs.append(b.id)
    return refs
