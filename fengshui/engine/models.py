"""
Datenmodelle der Regel-Engine (reine dataclasses, keine Zusatzpakete).

Koordinaten wie im restlichen Projekt (Draufsicht, Meter):

    (0, depth) ┌──────── top ────────┐ (width, depth)
               left                right
         (0,0) └─────── bottom ──────┘ (width, 0)

`rotation` = Blickrichtung/Vorderseite eines Möbels: 0 = +y (nach „top“), 90 = +x, 180 = −y, 270 = −x.
Bett: Fußende zeigt nach vorne, Kopfteil ist die Rückseite. Schreibtisch: Blickrichtung der sitzenden Person.

Die Feldnamen sind bewusst englisch (so wie in der Aufgabenstellung: `door`, `window`, `missing_door` …);
alle Texte für Menschen (Begründungen, Rückfragen) sind deutsch.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

WALLS = ("bottom", "right", "top", "left")
WALL_DE = {"bottom": "unten", "right": "rechts", "top": "oben", "left": "links"}
# Normale jeder Wand ins Rauminnere
WALL_NORMAL = {"bottom": (0, 1), "top": (0, -1), "left": (1, 0), "right": (-1, 0)}
ROT_VEC = {0: (0, 1), 90: (1, 0), 180: (0, -1), 270: (-1, 0)}
# Rotation eines Möbels, das mit dem RÜCKEN an dieser Wand steht (schaut ins Zimmer)
ROT_BACK_TO_WALL = {"bottom": 0, "top": 180, "left": 90, "right": 270}


class OpeningKind(str, Enum):
    DOOR = "door"
    WINDOW = "window"
    BALCONY_DOOR = "balcony_door"     # zählt als Fenster (Licht) UND als Durchgang


class RuleKind(str, Enum):
    HARD = "hard"     # Constraint: darf nie verletzt werden (Überlappung, Sperrzonen, Laufwege …)
    SOFT = "soft"     # Feng-Shui-Regel: Strafpunkte, gewichtet


class FurnitureStatus(str, Enum):
    """Was darf mit einem VORHANDENEN Möbel passieren?"""
    FIXED = "fixed"               # bleibt genau, wo es steht (Einbauschrank, Küchenzeile)
    MOVABLE = "movable"           # behält seine Maße, darf woanders hin
    REPLACEABLE = "replaceable"   # darf umziehen und, wenn der Platz nicht reicht, gegen ein kleineres getauscht werden


@dataclass
class Opening:
    kind: OpeningKind
    wall: str                     # "bottom" | "right" | "top" | "left"
    offset: float                 # Abstand vom Wandanfang (bottom/top: ab x=0, left/right: ab y=0)
    width: float
    sill_height: Optional[float] = None   # Fenster: Brüstungshöhe; None = unbekannt (dann Konfig-Standard)
    height: float = 2.0
    is_main: bool = False         # Zimmertür, durch die man hereinkommt
    swing: str = "inward"         # "inward" | "outward" | "sliding"
    uncertain: bool = False       # Position nur geschätzt (z. B. aus einem Szenario)

    def __post_init__(self):
        self.kind = OpeningKind(self.kind)
        if self.wall not in WALLS:
            raise ValueError(f"Unbekannte Wand '{self.wall}' – erlaubt: {WALLS}")
        if self.width <= 0 or self.offset < 0:
            raise ValueError(f"Öffnung mit ungültigen Maßen: offset={self.offset}, width={self.width}")
        if self.swing not in ("inward", "outward", "sliding"):
            raise ValueError(f"swing muss inward/outward/sliding sein, nicht '{self.swing}'")

    @property
    def end(self) -> float:
        return self.offset + self.width

    @property
    def is_door(self) -> bool:
        return self.kind in (OpeningKind.DOOR, OpeningKind.BALCONY_DOOR)

    @property
    def is_window(self) -> bool:
        return self.kind in (OpeningKind.WINDOW, OpeningKind.BALCONY_DOOR)


@dataclass
class ScanFlags:
    """Was beim Scan/Foto unsicher war. Steuert Rückfragen und die 3-Optionen-Logik."""
    missing_door: bool = False          # keine Tür erkannt / Lage unbekannt
    partial_view: bool = False          # Foto zeigt nur einen Teil des Raums
    unknown_dimensions: bool = False    # Breite und/oder Tiefe nur geschätzt
    unknown_windows: bool = False       # Fenster nicht sicher erkannt
    visible_walls: tuple[str, ...] = WALLS   # welche Wände im Bild zu sehen waren
    width_known: bool = True            # bei unknown_dimensions: ist Room.width gemessen oder nur Mindestmaß?
    depth_known: bool = True            # dito für Room.depth
    camera_xy: Optional[tuple[float, float]] = None   # wo stand die Kamera (Draufsicht, Raumkoordinaten)?
    notes: list[str] = field(default_factory=list)

    @property
    def any(self) -> bool:
        return self.missing_door or self.partial_view or self.unknown_dimensions or self.unknown_windows


@dataclass
class Room:
    room_type: str
    width: float
    depth: float
    height: float = 2.5
    openings: list[Opening] = field(default_factory=list)
    name: str = ""
    flags: ScanFlags = field(default_factory=ScanFlags)

    def __post_init__(self):
        if self.width <= 0 or self.depth <= 0:
            raise ValueError(f"Raummaße müssen positiv sein: {self.width} × {self.depth}")
        for o in self.openings:
            if o.end > self.wall_length(o.wall) + 1e-6:
                raise ValueError(f"Öffnung ({o.kind.value}, Wand {o.wall}) ragt über die Wand hinaus")
        if not self.name:
            self.name = self.room_type

    @property
    def area(self) -> float:
        return self.width * self.depth

    @property
    def doors(self) -> list[Opening]:
        return [o for o in self.openings if o.is_door]

    @property
    def windows(self) -> list[Opening]:
        return [o for o in self.openings if o.is_window]

    @property
    def main_door(self) -> Optional[Opening]:
        for o in self.openings:
            if o.kind == OpeningKind.DOOR and o.is_main:
                return o
        plain = [o for o in self.openings if o.kind == OpeningKind.DOOR]
        if plain:
            return plain[0]
        return self.doors[0] if self.doors else None

    def wall_length(self, wall: str) -> float:
        return self.width if wall in ("bottom", "top") else self.depth

    def copy(self) -> "Room":
        return copy.deepcopy(self)


@dataclass
class Furniture:
    """Ein Möbel im Raum – vorhanden (existing) oder neu vorgeschlagen."""
    type: str                      # Möbeltyp aus dem Katalog, z. B. "bett", "schrank"
    width: float                   # quer zur Blickrichtung
    depth: float                   # in Blickrichtung (Bett: Länge)
    height: float
    x: float = 0.0                 # Mittelpunkt
    y: float = 0.0
    rotation: int = 0
    name: str = ""
    existing: bool = False         # stand schon im Raum (Bestand)
    fixed: bool = False            # darf nicht verschoben werden
    item_id: str = ""              # Katalog-Eintrag (z. B. "bett_140")
    parent: Optional[str] = None   # gehört zu (Nachttisch → Bett)
    slot: str = ""                 # Slot im Raumprogramm
    meta: dict[str, Any] = field(default_factory=dict)
    status: Optional[FurnitureStatus] = None   # nur für Bestand; None = fixed (wie bisher)

    def __post_init__(self):
        if self.status is not None:
            self.status = FurnitureStatus(self.status)
            self.fixed = self.status == FurnitureStatus.FIXED
        self.rotation = int(self.rotation) % 360
        if self.rotation not in ROT_VEC:
            raise ValueError(f"rotation muss 0/90/180/270 sein, nicht {self.rotation}")
        if min(self.width, self.depth) <= 0 or self.height < 0:
            raise ValueError(f"Möbel '{self.name or self.type}' hat ungültige Maße")
        if not self.name:
            self.name = self.type

    @property
    def front(self) -> tuple[int, int]:
        return ROT_VEC[self.rotation]

    @property
    def back(self) -> tuple[int, int]:
        fx, fy = self.front
        return (-fx, -fy)

    @property
    def extent(self) -> tuple[float, float]:
        """(dx, dy) in Raumkoordinaten."""
        return (self.width, self.depth) if self.rotation % 180 == 0 else (self.depth, self.width)

    @property
    def rect(self) -> tuple[float, float, float, float]:
        dx, dy = self.extent
        return (self.x - dx / 2, self.y - dy / 2, self.x + dx / 2, self.y + dy / 2)

    def copy(self) -> "Furniture":
        f = copy.copy(self)
        f.meta = dict(self.meta)
        return f


STORAGE_NEEDS = ("wenig", "normal", "viel")


@dataclass
class Profile:
    """Angaben der Bewohner, die Regeln oder das Raumprogramm beeinflussen.

    `None` heißt „nicht gefragt / unbekannt“ – dafür stellt preferences.py gezielte Rückfragen und nimmt bis zur
    Antwort einen sicheren Standard an (1 Person, keine Pflanzen im Schlafzimmer, normaler Stauraum).
    `couple` und `plants_ok_in_bedroom` bleiben für den alten Code erhalten und werden synchron gehalten.
    """
    couple: bool = False
    works_from_home: Optional[bool] = None    # Arbeitsplatz gebraucht? (None = nicht gefragt → kein Schreibtisch)
    has_tv: bool = True
    plants_ok_in_bedroom: bool = False
    guests: int = 0
    occupants: Optional[int] = None        # wie viele Personen nutzen den Raum (Wohn-/Esszimmer: Sitzplätze)
    sleepers: Optional[int] = None         # wie viele Personen schlafen im Bett (1 oder 2)
    wants_plants: Optional[bool] = None    # Pflanzen gewünscht? (Schlafzimmer: nur wenn sie Ruhe geben, SZ-12)
    storage_need: Optional[str] = None     # "wenig" | "normal" | "viel"

    def __post_init__(self):
        if self.sleepers is None and self.couple:
            self.sleepers = 2
        if self.sleepers is not None:
            if not 1 <= int(self.sleepers) <= 2:
                raise ValueError("sleepers: 1 oder 2 Personen pro Bett (mehr Personen = mehrere Betten/Räume)")
            self.sleepers = int(self.sleepers)
            self.couple = self.sleepers >= 2
        if self.occupants is not None and int(self.occupants) < 1:
            raise ValueError("occupants muss mindestens 1 sein")
        if self.wants_plants is not None:
            self.plants_ok_in_bedroom = bool(self.wants_plants)
        if self.storage_need is not None and self.storage_need not in STORAGE_NEEDS:
            raise ValueError(f"storage_need muss eines von {STORAGE_NEEDS} sein")

    # ---- abgeleitete Werte (mit sicherem Standard, wenn unbekannt) – nutzbar in Bedingungen als profile.<name>
    @property
    def sleepers_n(self) -> int:
        return self.sleepers or 1

    @property
    def occupants_n(self) -> int:
        return max(self.occupants or 1, self.sleepers_n)

    @property
    def storage(self) -> str:
        return self.storage_need or "normal"

    @property
    def plants_wanted(self) -> bool:
        """Pflanzen außerhalb des Schlafzimmers: Standard ja (Buch: Lebens-Chi), nur ein klares Nein schaltet ab."""
        return self.wants_plants is not False

    def unknown(self) -> list[str]:
        """Felder, nach denen noch nicht gefragt wurde."""
        return [k for k in ("sleepers", "occupants", "wants_plants", "storage_need", "works_from_home")
                if getattr(self, k) is None]

    def get(self, key: str, default=None):
        return getattr(self, key, default)


@dataclass
class Layout:
    room: Room
    furniture: list[Furniture] = field(default_factory=list)
    profile: Profile = field(default_factory=Profile)

    def by_type(self, *types: str) -> list[Furniture]:
        return [f for f in self.furniture if f.type in types]

    def by_name(self, name: str) -> Optional[Furniture]:
        return next((f for f in self.furniture if f.name == name), None)

    def copy(self) -> "Layout":
        return Layout(self.room, [f.copy() for f in self.furniture], self.profile)
