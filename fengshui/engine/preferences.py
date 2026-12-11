"""
Rückfragen zu den Bewohnern: Personenzahl, Pflanzen, Stauraum, Arbeitsplatz.

Diese Fragen blockieren nie: Bis zur Antwort gilt der `default` aus defaults.json (→ "preferences") und wird
im Ergebnis offen als Annahme genannt. Gefragt wird nur, was für den Raumtyp relevant und noch unbekannt ist.

    qs = preference_questions("schlafzimmer", Profile())
    profile = apply_preferences(Profile(), {"sleepers": "2 Personen", "plants": "nein"})
"""
from __future__ import annotations

import dataclasses
from typing import Optional

from .models import Profile
from .rules import Config, load_config
from .uncertainty import Question


def _relevant(q: dict, room_type: str) -> bool:
    return "*" in q["rooms"] or room_type in q["rooms"]


def preference_questions(room_type: str, profile: Optional[Profile] = None,
                         cfg: Optional[Config] = None) -> list[Question]:
    cfg = cfg or load_config()
    pc = cfg.defaults["preferences"]
    unk = cfg.defaults["questions"]["unknown"]
    profile = profile or Profile()
    out = []
    for q in pc["questions"]:
        if not _relevant(q, room_type) or profile.get(q["field"]) is not None:
            continue
        text = q.get("text_by_room", {}).get(room_type, q["text"])
        out.append(Question(q["id"], text, q["why"], list(q["options"]) + [unk]))
    return out[: pc["max_questions"]]


def apply_preferences(profile: Optional[Profile], answers: dict, cfg: Optional[Config] = None) -> Profile:
    """Angetippte Antworten übernehmen (unbekannte Antworten und „weiß nicht“ werden ignoriert)."""
    cfg = cfg or load_config()
    profile = profile or Profile()
    changes = {}
    for q in cfg.defaults["preferences"]["questions"]:
        a = answers.get(q["id"])
        if a in q["options"]:
            changes[q["field"]] = q["options"][a]
    if not changes:
        return profile
    if "sleepers" in changes:
        changes["couple"] = changes["sleepers"] >= 2
    return dataclasses.replace(profile, **changes)


def assumed_defaults(room_type: str, profile: Profile, cfg: Optional[Config] = None) -> list[str]:
    """Was das System annimmt, solange eine relevante Frage offen ist (für den Bericht)."""
    cfg = cfg or load_config()
    return [q["default_text"] for q in cfg.defaults["preferences"]["questions"]
            if _relevant(q, room_type) and profile.get(q["field"]) is None]
