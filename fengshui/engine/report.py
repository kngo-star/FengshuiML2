"""Lesbare Ausgabe in der Struktur (A) Rückfragen/Optionen, (B) Einrichtung & Begründungen, (C) Regeln."""
from __future__ import annotations

from typing import Optional

from .evaluator import Evaluation
from .planner import PlanResult
from .rules import Config, book_references, load_config
from .uncertainty import Outcome


def rule_table(ev: Evaluation, with_book: bool = True) -> str:
    """Welche Regeln sind aktiv und greifen? (eine Zeile je Regel)"""
    rows = ["| ID | Regel | Art | Gewicht | Status | Buchregeln |", "|---|---|---|---|---|---|"]
    for r in ev.results:
        refs = ", ".join(book_references(r.rule)[:4]) if with_book else ""
        w = "–" if r.rule.is_hard else f"{r.rule.weight:g}"
        rows.append(f"| {r.rule.id} | {r.rule.name} | {'hart' if r.rule.is_hard else 'weich'} | {w} | {r.status} | "
                    f"{refs or '–'} |")
    return "\n".join(rows)


def rule_summary(ev: Evaluation) -> str:
    """Kurz: wie viele Regeln gelten hier, wie viele greifen (haben etwas zu prüfen), wie viele sind erfüllt."""
    app = [r for r in ev.results if r.applicable]
    act = [r for r in app if r.active]
    ok = [r for r in act if r.ok]
    hard = [r for r in act if r.rule.is_hard]
    return (f"{len(ev.results)} Regeln definiert · {len(app)} gelten für diesen Raum · {len(act)} greifen "
            f"({len(hard)} hart, {len(act) - len(hard)} weich) · {len(ok)} erfüllt · "
            f"{len(act) - len(ok)} mit Kompromiss/Verletzung")


def plan_text(res: PlanResult, title: Optional[str] = None, cfg: Optional[Config] = None) -> str:
    L = []
    r = res.layout.room
    L.append(f"### {title or r.room_type.capitalize()} – {r.width:.2f} × {r.depth:.2f} m ({r.area:.1f} m²)")
    L.append(f"Machbar: {'ja' if res.feasible else 'NEIN'} · Feng-Shui-Score: {res.score:.0f}/100 · "
             f"{len(res.placements)} Stücke")
    for a in res.assumptions:
        L.append(f"⚠ {a}")
    L.append("")
    for p in sorted(res.placements, key=lambda p: (p.priority or 9, p.name)):
        tag = "Bestand" if p.existing else f"P{p.priority}"
        L.append(f"- **{p.name}** [{tag}] {p.label} – {p.where}")
        if p.reason:
            L.append(f"    - Warum dieses Stück: {p.reason}")
        for w in p.why_here:
            L.append(f"    - Warum hier: {w}")
        for c in p.compromises:
            L.append(f"    - Kompromiss: {c}")
    if res.not_placed:
        L.append("")
        L.append("Nicht platziert (nach Priorität entschieden):")
        for n in res.not_placed:
            L.append(f"- {n.label} (P{n.priority}): {n.reason}")
    if res.notes:
        L.append("")
        for n in res.notes:
            L.append(f"- Hinweis: {n}")
    if res.accessories:
        L.append("")
        L.append("Ergänzend (ohne festen Platz im Grundriss): " +
                 "; ".join(f"{a['label']} ({a.get('reason', '')})" for a in res.accessories))
    from .space import analyse_space
    L.append("")
    L.append(analyse_space(res, cfg).text())
    return "\n".join(L)


def full_report(outcome: Outcome, cfg: Optional[Config] = None) -> str:
    cfg = cfg or load_config()
    L = ["## (A) Rückfragen / 3 Optionen"]
    if not outcome.needs_input:
        L.append("Keine Rückfragen zum Raum nötig – Grundriss, Tür und Maße sind bekannt.")
    elif not outcome.scenarios:
        L.append("Alles Wichtige ist bekannt. Optional:")
        for q in outcome.questions:
            L.append(f"- {q.text}  [{' | '.join(q.options)}]")
    else:
        for i, q in enumerate(outcome.questions, 1):
            L.append(f"{i}. {q.text}  [{' | '.join(q.options)}]\n   _Warum:_ {q.why}")
        L.append("")
        L.append("Solange keine Antwort da ist, drei realistische Szenarien mit je einem regelkonformen Vorschlag:")
        for s in outcome.scenarios:
            L.append(f"- **{s.title}** – " + "; ".join(s.assumptions))
    if outcome.preference_questions:
        L.append("")
        L.append("Zu euch (damit das Zimmer passt – bis zur Antwort gilt: " + ", ".join(outcome.assumed) + "):")
        for q in outcome.preference_questions:
            L.append(f"- {q.text}  [{' | '.join(q.options)}]\n   _Warum:_ {q.why}")
    L.append("")
    L.append("## (B) Einrichtungsvorschlag & Begründungen")
    plans = [(None, outcome.plan)] if outcome.plan else [(s.title, s.plan) for s in outcome.scenarios]
    for title, p in plans:
        L.append(plan_text(p, title, cfg))
        L.append("")
    L.append("## (C) Aktive Regeln")
    L.append(rule_summary(plans[0][1].evaluation))
    L.append("")
    L.append(rule_table(plans[0][1].evaluation))
    return "\n".join(L)
