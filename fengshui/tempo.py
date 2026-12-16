"""Rechentempo der Foto-Auswertung – und eine Stoppuhr, die zeigt, wo die Zeit bleibt.

„genau“  – alles: Foto bis 2048 Pixel, YOLOE in vier Läufen (640/960, je gespiegelt), dazu ein zweiter Durchgang
           auf einer aufgeräumten Kopie (LaMa). Mit Grafikkarte (NVIDIA, Apple-Chip) gut eine halbe Minute.
„schnell“ – für Rechner ohne Grafikkarte: Foto bis 1280 Pixel, YOLOE in zwei Läufen (640, gespiegelt), kein
           Aufräum-Durchgang. Ein Zehntel der Modellrechnung, die Geometrie rund fünfmal schneller. Tiefe mit Depth Anything
           statt MoGe-2; SegFormer und die Zweitmeinung laufen wie bei „genau“.

Gewählt wird beim Start: Umgebungsvariable FENGSHUI_TEMPO=schnell|genau, sonst automatisch (Grafikkarte → genau).
Während die App läuft, bleibt der Modus fest – Erkennungs-Boxen (Möbelliste ②, Grundriss-Korrekturen) hängen an der
Bildgröße.
"""
from __future__ import annotations

import os
import time
from contextlib import contextmanager
from typing import Optional

MODI = {
    "genau": {"bild_max": 2048, "varianten": ((640, False), (640, True), (960, False), (960, True)),
              "aufraeumen": True, "tiefe": "moge2", "dauer": "mit Grafikkarte etwa 30–60 Sekunden"},
    "schnell": {"bild_max": 1280, "varianten": ((640, False), (640, True)),
                "aufraeumen": False, "tiefe": "da2", "dauer": "ohne Grafikkarte etwa 1–3 Minuten"},
}
_modus: Optional[str] = None


def _gpu() -> bool:
    try:
        import torch
        return bool(torch.cuda.is_available() or (getattr(torch.backends, "mps", None) is not None
                                                  and torch.backends.mps.is_available()))
    except Exception:
        return False


def modus() -> str:
    """„schnell“ oder „genau“ (einmal bestimmt, dann fest)."""
    global _modus
    if _modus is None:
        wunsch = os.environ.get("FENGSHUI_TEMPO", "").strip().lower()
        _modus = wunsch if wunsch in MODI else ("genau" if _gpu() else "schnell")
    return _modus


def setzen(neu: Optional[str]) -> None:
    """Für Tests und Skripte (None = wieder automatisch)."""
    global _modus
    if neu is not None and neu not in MODI:
        raise ValueError(f"Tempo {neu!r} – erlaubt: {', '.join(MODI)}")
    _modus = neu


def wert(name: str):
    return MODI[modus()][name]


def beschreibung() -> str:
    m = modus()
    quelle = "von dir gewählt" if os.environ.get("FENGSHUI_TEMPO", "").strip().lower() in MODI else "automatisch"
    if m == "schnell":
        return (f"⚡ Schnell-Modus ({quelle}, {wert('dauer')}). Genauer, aber langsamer: App mit "
                "FENGSHUI_TEMPO=genau starten – oder in Google Colab mit Grafikkarte.")
    return f"🎯 Genau-Modus ({quelle}, {wert('dauer')})."


class Stoppuhr:
    """with uhr("YOLOE"): … – sammelt die Zeiten je Schritt (gleiche Namen werden addiert)."""

    def __init__(self):
        self.zeiten: dict[str, float] = {}
        self._start = time.perf_counter()

    @contextmanager
    def __call__(self, schritt: str):
        t = time.perf_counter()
        try:
            yield
        finally:
            self.zeiten[schritt] = self.zeiten.get(schritt, 0.0) + time.perf_counter() - t

    @property
    def gesamt(self) -> float:
        return time.perf_counter() - self._start

    def text(self) -> str:
        teile = " · ".join(f"{k} {v:.0f} s" for k, v in sorted(self.zeiten.items(), key=lambda kv: -kv[1]))
        return f"{self.gesamt:.0f} s ({modus()}): {teile}"
