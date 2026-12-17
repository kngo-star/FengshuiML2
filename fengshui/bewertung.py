"""Bewertet ein Layout mit der Regelbasis und erzeugt einen lesbaren Bericht."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .modell import Layout
from .regeln import Befund, Regel, anwendbare_regeln


@dataclass
class Ergebnis:
    score: float                         # 0..100 (nur weiche Regeln; 100 = keine Verstöße)
    harte_strafe: float                  # Summe gewichteter harter Verstöße (0 = alles machbar)
    strafen: dict[str, float]            # Regel-ID -> Strafe 0..1
    befunde: dict[str, list[Befund]]     # Regel-ID -> Befunde
    regeln: list[Regel] = field(default_factory=list)
    alltag: float = 0.0                  # simulierter Bewohner: Punkte für Engstellen & Co. (0 = im Alltag alles gut).
                                         # Nicht im Score – der bleibt nach dem Buch –, aber im Optimierer geht es vor.

    tuer_fehlt: bool = False             # Raum ohne Zimmertür: Wege, Kommandoposition und Türflucht sind dann gar nicht prüfbar

    def score_text(self, stellen: int = 0) -> str:
        """Score zum Anzeigen. Ohne Tür gibt es keine Zahl: Die wichtigsten Regeln fielen still weg, ein leerer Raum ohne Tür
        bekäme 95 Punkte."""
        return "nicht bewertbar (Tür fehlt)" if self.tuer_fehlt else f"{self.score:.{stellen}f}"

    @property
    def score_zahl(self) -> Optional[float]:
        return None if self.tuer_fehlt else self.score

    @property
    def machbar(self) -> bool:
        return self.harte_strafe < 1e-6

    @property
    def kosten(self) -> float:
        """Für den Optimierer: kleiner = besser. Reihenfolge: machbar vor Alltag vor Buch-Score."""
        return (0.0 if self.machbar else HART_SOCKEL + self.harte_strafe * 50) + self.alltag + (100 - self.score)


HART_SOCKEL = 500.0      # auch ein kleiner harter Verstoß wiegt mehr als alle Alltags-Punkte zusammen


def bewerte(layout: Layout, gewichte: Optional[dict[str, float]] = None, nur_hart_wenn_unmachbar: bool = False) -> Ergebnis:
    """nur_hart_wenn_unmachbar: für die Suche – verletzt ein Layout eine harte Regel, ist egal, wie schön es sonst wäre.
    Die weichen Regeln werden dann nicht gerechnet (Score 0); gut die Hälfte aller Versuche fällt so früh heraus."""
    regeln = anwendbare_regeln(layout.raum.raumtyp)
    strafen, befunde = {}, {}
    weich_summe, hart, alltag = 0.0, 0.0, 0.0
    if nur_hart_wenn_unmachbar:
        for r in regeln:
            if r.kategorie == "hart":
                befunde[r.id] = b = r.pruefe(layout)
                strafen[r.id] = min(1.0, sum(x.strafe for x in b))
                hart += r.gewicht * sum(x.strafe for x in b)
        if hart >= 1e-6:
            return Ergebnis(0.0, hart, strafen, befunde, regeln, tuer_fehlt=layout.raum.haupttuer is None)
    for r in regeln:
        if r.kategorie == "hart" and nur_hart_wenn_unmachbar:
            continue                                  # oben schon geprüft: alle erfüllt
        b = r.pruefe(layout)
        s = min(1.0, sum(x.strafe for x in b))
        strafen[r.id] = s
        befunde[r.id] = b
        w = (gewichte or {}).get(r.id, r.gewicht)
        if r.kategorie == "hart":
            # ungedeckelt: Ist eine harte Regel schon durch etwas Unvermeidbares voll (zwei feste Schränke überlappen),
            # muss jeder weitere Verstoß trotzdem zählen – sonst schob der Optimierer den Couchtisch in den Schrank
            hart += r.gewicht * sum(x.strafe for x in b)
        elif r.kategorie == "alltag":
            alltag += r.gewicht * s
        else:
            alltag += sum(x.alltag for x in b)
            weich_summe += w * s
    # 0 Verstöße = 100 Punkte; je 5 gewichtete Strafpunkte halbiert sich der Score
    score = 100.0 / (1.0 + weich_summe / 5.0)
    return Ergebnis(score, hart, strafen, befunde, regeln, alltag, tuer_fehlt=layout.raum.haupttuer is None)


def bericht(layout: Layout, erg: Optional[Ergebnis] = None, gewichte=None) -> str:
    erg = erg or bewerte(layout, gewichte)
    z = []
    z.append(f"=== Feng-Shui-Bewertung: {layout.raum.name} ({layout.raum.raumtyp}) ===")
    if erg.tuer_fehlt:
        z.append("⚠ Tür fehlt: Trag die Zimmertür ein – Wege, Kommandoposition und Türflucht sind sonst nicht prüfbar.")
    z.append(f"Score: {erg.score_text(1)}" + ("" if erg.tuer_fehlt else " / 100") + ("" if erg.machbar else "   ⚠ NICHT MACHBAR (harte Regeln verletzt)"))
    z.append("")
    z.append("Möbel:")
    for m in layout.moebel:
        z.append(f"  - {m.name:<16} x={m.x:5.2f}  y={m.y:5.2f}  Blick={_richtung(m.rot):<6} ({m.breite:.2f}×{m.tiefe:.2f} m)")
    z.append("")
    probleme = [(r, erg.befunde[r.id]) for r in erg.regeln if erg.befunde[r.id]]
    if not probleme:
        z.append("✓ Keine Regel verletzt.")
    else:
        z.append("Hinweise (nach Wichtigkeit):")
        probleme.sort(key=lambda rb: -(rb[0].gewicht * erg.strafen[rb[0].id]) -
                      {"hart": 1000, "alltag": 100}.get(rb[0].kategorie, 0))
        for r, bs in probleme:
            z.append(f"  [{r.id}] {r.titel}  (Strafe {erg.strafen[r.id]:.2f}, Gewicht {r.gewicht})")
            for b in bs:
                z.append(f"        • {b.text}")
    erfuellt = [r for r in erg.regeln if not erg.befunde[r.id]]
    z.append("")
    z.append("Erfüllt: " + ", ".join(f"{r.id} {r.titel}" for r in erfuellt))
    return "\n".join(z)


def _richtung(rot: int) -> str:
    return {0: "oben", 90: "rechts", 180: "unten", 270: "links"}[rot % 360]
