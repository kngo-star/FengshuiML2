"""
Reale Möbelmaße (Daten in moebelmasse.json) und die Logik, wie aus einer unvollständigen Foto-Messung ein Maß wird.

Grundsatz: Ein Foto zeigt fast nie ein ganzes Möbel. Darum gilt für jedes Maß
    • ganz zu sehen      → die Messung zählt, begrenzt auf real mögliche Maße;
    • teilweise verdeckt → die Messung ist nur eine UNTERGRENZE; aufgefüllt wird bis zum typischen Maß.
Länge, Breite und Höhe werden nie vertauscht: breite = quer zur Blickrichtung, tiefe = in Blickrichtung (Bett: Länge).
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional

TEILSTUECK = 0.75      # kleiner als 75 % des kleinsten realen Maßes: nur ein Stück des Möbels gemessen
PFAD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "moebelmasse.json")


@dataclass(frozen=True)
class Spanne:
    klein: float
    typisch: float
    gross: float

    def begrenzen(self, wert: float) -> float:
        return min(max(wert, self.klein), self.gross)


@dataclass(frozen=True)
class Masse:
    typ: str
    breite: Spanne
    tiefe: Spanne
    hoehe: Spanne


@dataclass(frozen=True)
class BettMass:
    """Ergebnis der Bett-Vermessung: Außenmaße und die dazu passende Matratze."""
    breite: float
    laenge: float
    matratze: tuple[float, float]

    @property
    def text(self) -> str:
        return f"{self.matratze[0] * 100:.0f}×{self.matratze[1] * 100:.0f}"


@lru_cache(maxsize=1)
def _daten() -> dict:
    with open(PFAD, encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=None)
def masse(typ: str) -> Optional[Masse]:
    d = _daten()["typen"].get(typ)
    return None if d is None else Masse(typ, *(Spanne(*d[k]) for k in ("breite", "tiefe", "hoehe")))


def bett_daten() -> dict:
    return _daten()["bett"]


def mass_aus_messung(gemessen: float, spanne: Spanne, verdeckt: bool) -> float:
    """Ein einzelnes Maß. verdeckt = mindestens ein Ende ist nicht zu sehen (anderes Möbel davor, Bildrand,
    Rückseite an der Wand). Eine Messung weit unter dem kleinsten realen Maß kann auch nur ein Teilstück sein."""
    verdeckt = verdeckt or gemessen < TEILSTUECK * spanne.klein
    return spanne.begrenzen(max(gemessen, spanne.typisch) if verdeckt else gemessen)


def bettmass(laengs: float, quer: float, laengs_verdeckt: bool, quer_verdeckt: bool,
             kinderzimmer: bool = False, quer_platz: Optional[float] = None) -> BettMass:
    """Sichtbare Ausdehnung längs/quer → reales Bett. Ein Bett ist nie 1,85 m lang, weil ein Ende verdeckt war:
    Außer bei Kinderbetten gilt die Normlänge 2,0 m, gemessene Mehrlänge (Rahmen, Überlänge) bleibt erhalten.
    quer_platz: so breit kann es höchstens sein (Platz bis zur Wand), falls bekannt."""
    b = bett_daten()
    rahmen = b["rahmen_max"]
    if kinderzimmer and not laengs_verdeckt and laengs <= b["kinderbett_max_laenge"]:
        km = min(b["kinderbetten"], key=lambda m: abs(m[1] - laengs) + abs(m[0] - quer))
        return BettMass(round(min(max(quer, km[0]), km[0] + rahmen), 2), round(min(max(laengs, km[1]), km[1] + rahmen), 2),
                        tuple(km))
    lo, hi = b["laenge_grenzen"]
    laenge = min(max(laengs, b["laenge"]), hi)
    breiten = b["matratzenbreiten"]
    typisch = b["typische_breite_kind"] if kinderzimmer else b["typische_breite"]
    if quer_verdeckt:                     # mindestens so breit wie sichtbar: kleinste Matratze, die das erreicht
        passend = [w for w in breiten if w + rahmen >= quer] or [breiten[-1]]
        w = max(passend[0], typisch) if quer < typisch else passend[0]
        if quer_platz is not None and w > quer_platz + 0.02:      # das typische Maß passt gar nicht bis zur Wand
            w = max([x for x in breiten if x <= quer_platz + 0.02] or [passend[0]])
        if quer_platz is not None:        # Rest bis zur Wand ist verdeckt: das Bett füllt ihn höchstens aus
            while w + rahmen < quer_platz and (n := next((x for x in breiten if x > w), None)) and n <= quer_platz + 0.02:
                w = n
    else:
        w = min(breiten, key=lambda x: abs(x + rahmen / 3 - quer) + b["seltene_breiten"].get(f"{x:.1f}", 0.0))
    return BettMass(round(min(max(quer, w), w + rahmen), 2), round(laenge, 2), (w, b["laenge"]))


def bett_kosten(laengs: float, quer: float, laengs_verdeckt: bool, quer_verdeckt: bool) -> float:
    """Wie schlecht passt „Länge = diese Achse“ zu realen Betten? (0 = perfekt). Entscheidet die Längsachse, wenn kein
    Kopfteil zu sehen ist: 2,0 × 1,4 sichtbar kann nur so herum liegen, nicht 1,4 lang und 2,0 breit."""
    b = bett_daten()
    L, breiten = b["laenge"], b["matratzenbreiten"]
    k = 0.0
    if laengs > L:
        k += max(0.0, laengs - b["laenge_grenzen"][1]) * 3 + (laengs - L) * 0.3
    else:                                 # zu kurz: bei verdecktem Ende erklärbar, sonst ein klarer Widerspruch
        k += (L - laengs) * (0.35 if laengs_verdeckt else 1.0)
    if quer > breiten[-1] + b["rahmen_max"]:
        k += (quer - breiten[-1]) * 3
    if quer_verdeckt:
        k += max(0.0, breiten[1] - quer) * 0.35
    else:
        k += min(abs(w - quer) + b["seltene_breiten"].get(f"{w:.1f}", 0.0) for w in breiten)
    return k
