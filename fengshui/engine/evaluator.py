"""
Auswertung: wendet die Regeldefinitionen auf ein Layout an und liefert pro Regel ein nachvollziehbares Ergebnis.

    feasible    = keine harte Regel verletzt
    soft_score  = 100 · (1 − Σ weight·penalty / Σ weight)   über alle aktiven weichen Regeln
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Optional

from .checks import CHECKS, Violation
from .models import Layout
from .rules import Config, RuleDefinition, load_config


@dataclass
class RuleResult:
    rule: RuleDefinition
    applicable: bool                 # Raumtyp/Bedingungen passen
    active: bool                     # es gibt etwas zu prüfen (z. B. ein Bett)
    violations: list[Violation] = field(default_factory=list)

    @property
    def penalty(self) -> float:
        return min(1.0, sum(v.penalty for v in self.violations))

    @property
    def ok(self) -> bool:
        return not self.violations

    @property
    def status(self) -> str:
        if not self.applicable:
            return "gilt nicht für diesen Raum"
        if not self.active:
            return "nicht aktiv (nichts zu prüfen)"
        if self.ok:
            return "erfüllt"
        return "VERLETZT" if self.rule.is_hard else f"teilweise verletzt ({self.penalty:.2f})"


@dataclass
class Evaluation:
    results: list[RuleResult]

    @property
    def hard_violations(self) -> list[tuple[RuleDefinition, Violation]]:
        return [(r.rule, v) for r in self.results if r.rule.is_hard for v in r.violations]

    @property
    def feasible(self) -> bool:
        return not self.hard_violations

    @property
    def soft_score(self) -> float:
        num = den = 0.0
        for r in self.results:
            if r.rule.is_hard or not (r.applicable and r.active):
                continue
            num += r.rule.weight * r.penalty
            den += r.rule.weight
        return 100.0 if den == 0 else 100.0 * (1.0 - num / den)

    @property
    def weighted_penalty(self) -> float:
        return sum(r.rule.weight * r.penalty for r in self.results
                   if not r.rule.is_hard and r.applicable and r.active)

    def result(self, rule_id: str) -> RuleResult:
        return next(r for r in self.results if r.rule.id == rule_id)

    def violations_for(self, furniture_name: str) -> list[tuple[RuleDefinition, Violation]]:
        return [(r.rule, v) for r in self.results for v in r.violations if v.furniture == furniture_name]


def evaluate(layout: Layout, cfg: Optional[Config] = None, only: Optional[Iterable[str]] = None,
             skip_checks: Iterable[str] = ()) -> Evaluation:
    """Alle (oder nur `only`) Regeln auswerten. `skip_checks`: Prüffunktionen auslassen (Planer: teure Laufweg-
    Prüfung erst für die besten Kandidaten)."""
    cfg = cfg or load_config()
    only = set(only) if only is not None else None
    skip = set(skip_checks)
    results = []
    for rule in cfg.rules:
        if only is not None and rule.id not in only:
            continue
        if rule.check in skip:
            continue
        if not rule.applies(layout.room, layout.profile):
            results.append(RuleResult(rule, False, False))
            continue
        found = CHECKS[rule.check](layout, rule.params, cfg)
        if found is None:
            results.append(RuleResult(rule, True, False))
        else:
            results.append(RuleResult(rule, True, True, list(found)))
    return Evaluation(results)
