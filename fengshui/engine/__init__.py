"""
Modulare Feng-Shui-Regel-Engine.

    from fengshui.engine import Room, Opening, Furniture, Profile, plan_room, plan_with_uncertainty, evaluate

Aufbau
  config/*.json   Regeldefinitionen, Möbelkatalog, Raumprogramme, Parameter (nur Daten)
  models.py       Datenmodelle (Room, Opening, Furniture, ScanFlags, Profile, Layout)
  rules.py        Laden + Validieren der Konfiguration, RuleDefinition
  checks.py       Prüffunktionen (harte Constraints + weiche Feng-Shui-Regeln)
  evaluator.py    Regeln anwenden → Ergebnis je Regel, machbar?, Score
  planner.py      Prioritäts-Planer (Beam-Search, Reparatur, Begründungen)
  uncertainty.py  Rückfragen + 3 Szenarien bei Teilansicht / fehlender Tür / unsicheren Maßen
  preferences.py  Rückfragen zu den Bewohnern (Personen, Pflanzen, Stauraum, Arbeitsplatz)
  space.py        Platz-Analyse: Belegung, Bettanteil, Platzlösungen mit Buchregel
  vision.py       Foto → Punktwolke → Raumabschnitt, Maße, Tür/Fenster, Flags
  assistant.py    Nutzer-Ablauf: 1 Foto → Fragen zum Antippen → Plan oder 3 Bild-Optionen
  adapter.py      Brücke zum alten Datenmodell (fengshui/modell.py)
"""
from .evaluator import Evaluation, evaluate
from .models import Furniture, FurnitureStatus, Layout, Opening, OpeningKind, Profile, Room, RuleKind, ScanFlags
from .planner import PlanResult, Planner, plan_room
from .rules import Config, RuleDefinition, load_config
from .uncertainty import Outcome, apply_answers, plan_with_uncertainty, questions_for
from .preferences import apply_preferences, preference_questions
from .space import SpaceReport, analyse_space

__all__ = ["Room", "Opening", "OpeningKind", "Furniture", "FurnitureStatus", "Profile", "Layout", "ScanFlags", "RuleKind",
           "RuleDefinition", "Config", "load_config", "evaluate", "Evaluation", "Planner", "PlanResult", "plan_room",
           "plan_with_uncertainty", "questions_for", "apply_answers", "Outcome", "preference_questions",
           "apply_preferences", "analyse_space", "SpaceReport"]
