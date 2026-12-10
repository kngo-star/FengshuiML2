"""Gemeinsame Bausteine für die Engine-Tests (keine Testfunktionen)."""
from typing import Optional

from fengshui.engine import Furniture, Layout, Opening, Profile, Room, evaluate, load_config

CFG = load_config()

# Standardraum 3,5 × 4,0 m: Tür unten links (Mitte bei x=0,65), Fenster oben (x 1,2–2,4, Brüstung 0,9 m)
TUER = Opening("door", "bottom", 0.2, 0.9, is_main=True)
FENSTER = Opening("window", "top", 1.2, 1.2, sill_height=0.9)


def raum(rt: str = "schlafzimmer", w: float = 3.5, d: float = 4.0, ops: Optional[list] = None) -> Room:
    return Room(rt, w, d, openings=list(ops) if ops is not None else [TUER, FENSTER])


def M(typ: str, w: float, d: float, h: float, x: float, y: float, rot: int = 0, name: Optional[str] = None,
      parent: Optional[str] = None) -> Furniture:
    return Furniture(typ, w, d, h, x=x, y=y, rotation=rot, name=name or typ.capitalize(), parent=parent)


def layout(r: Room, *moebel: Furniture, couple: bool = False) -> Layout:
    return Layout(r, list(moebel), Profile(couple=couple))


def strafe(rule_id: str, lay: Layout) -> Optional[float]:
    """Strafe 0..1 der Regel, None = nicht aktiv / gilt nicht."""
    res = evaluate(lay, CFG, only=[rule_id]).result(rule_id)
    return res.penalty if (res.applicable and res.active) else None


# Häufige Möbel (Maße wie im Katalog)
def bett(x, y, rot, w=1.5):
    return M("bett", w, 2.1, 0.45, x, y, rot, "Bett")


def schrank(x, y, rot, h=2.0, w=1.0):
    return M("schrank", w, 0.6, h, x, y, rot, "Schrank")
