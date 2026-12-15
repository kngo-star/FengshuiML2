"""
Diagnose: Wo ist ein Möbel verloren gegangen – beim KI-Modell oder im Code?

Jeder Lauf schreibt ein Protokoll mit allen Stufen:
    1 Modelle      welche KI-Modelle WIRKLICH gelaufen sind (Ersatzmodelle und Ausfälle waren früher unsichtbar)
    2 Roh          jede Erkennung mit Sicherheit, auch die knapp unter der Schwelle
    3 Verbleib     was aus jeder Erkennung wurde: im Grundriss / Öffnung / verworfen – mit Grund
    4 Maße         Möbelmaße in Metern, Drehung in Grad, belegte Fläche; Maßstab mit allen Stimmen
    5 Prüfung      Widersprüche (Bett größer als der Raum, überlappende oder aus dem Raum ragende Möbel …)

Aufruf: python diagnose_raum.py foto.jpg   ·   in der App unter „🔎 Diagnose“.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Optional

KNAPP = 0.5            # so nah (Anteil) unter der Schwelle gilt eine Erkennung als „knapp verpasst“
IM_GRUNDRISS, OEFFNUNG, VERWORFEN, BEIWERK = "im Grundriss", "Öffnung", "verworfen", "Beiwerk"


@dataclass
class Spur:
    """Weg einer Erkennung durch die Kette."""
    nr: int
    typ: str
    label: str                    # Originalbegriff des Modells, inkl. Quelle (YOLOE, SegFormer, aufgeräumt …)
    sicherheit: float
    box: tuple
    verbleib: str
    grund: str = ""
    name: str = ""                # Möbelname im Grundriss
    masse: Optional[dict] = None  # {"breite", "tiefe", "hoehe", "rot"} in m / Grad


@dataclass
class Protokoll:
    modelle: dict = field(default_factory=dict)       # Stufe -> "ok: …" | "AUSFALL: …"
    knapp: list = field(default_factory=list)         # [(typ, label, conf, schwelle)]
    spuren: list[Spur] = field(default_factory=list)
    raum: dict = field(default_factory=dict)
    massstab: list = field(default_factory=list)
    hinweise: list = field(default_factory=list)
    probleme: list = field(default_factory=list)

    @property
    def ausfaelle(self) -> list[str]:
        return [f"{k}: {v}" for k, v in self.modelle.items() if v.startswith("AUSFALL")]

    def verloren(self) -> list[Spur]:
        """Möbel, die das Modell gesehen, der Code aber nicht übernommen hat."""
        return [s for s in self.spuren if s.verbleib == VERWORFEN]

    def als_dict(self) -> dict:
        return asdict(self)

    def speichern(self, pfad: str) -> str:
        """.txt = zum Lesen, sonst JSON (für Vergleiche und eigene Auswertungen)."""
        with open(pfad, "w", encoding="utf-8") as f:
            if pfad.endswith(".txt"):
                f.write(self.text() + "\n")
                return pfad
            json.dump(self.als_dict(), f, indent=2, ensure_ascii=False, default=_json_zahl)
        return pfad

    def text(self) -> str:
        z = ["1 · MODELLE"] + [f"   {'✗' if v.startswith('AUSFALL') else '✓'} {k}: {v}" for k, v in self.modelle.items()]
        z += ["", "2/3 · ERKENNUNGEN UND IHR VERBLEIB"]
        zeichen = {IM_GRUNDRISS: "✓", OEFFNUNG: "▯", VERWORFEN: "✗", BEIWERK: "·"}
        for s in sorted(self.spuren, key=lambda s: (s.verbleib == BEIWERK, -s.sicherheit)):
            if s.verbleib == BEIWERK:
                continue
            m = s.masse
            mass = (f"  {m['breite']:.2f} breit × {m['tiefe']:.2f} {'lang' if s.typ == 'bett' else 'tief'} × "
                    f"{m['hoehe']:.2f} hoch, Drehung {m['rot']}°") if m else ""
            z.append(f"   {zeichen[s.verbleib]} {s.sicherheit:4.0%}  {s.typ:13s} {s.verbleib}{mass}"
                     f"{'  – ' + s.grund if s.grund else ''}   [{s.label}]")
        n = sum(1 for s in self.spuren if s.verbleib == BEIWERK)
        if n:
            z.append(f"   · {n}× Beiwerk (Kleinkram, Bücher, Kleider, Lampen, Heizkörper)")
        if self.knapp:
            z += ["   Knapp unter der Schwelle (Modell unsicher, nicht übernommen):"]
            z += [f"     {c:4.0%} (nötig {s:.0%})  {t} [{l}]" for t, l, c, s in self.knapp[:8]]
        r = self.raum
        if r:
            z += ["", "4 · MASSE", f"   Raum {r['breite']:.2f} × {r['tiefe']:.2f} m, Decke {r['hoehe']:.2f} m, "
                  f"Kamera {r['kamerahoehe']:.2f} m hoch; gemessene Wände: {', '.join(r['gesehen']) or '–'}; "
                  f"geschätzt: {', '.join(r['geschaetzt']) or '–'}",
                  f"   Möbel belegen {r['belegt']:.0%} der Fläche" + (f", das Bett allein {r['bett']:.0%}" if r["bett"] else "")]
        if self.massstab:
            z.append("   Maßstab-Stimmen: " + ", ".join(f"{q} ×{f:.2f}" for q, f, _ in self.massstab))
        z += ["", "5 · PRÜFUNG"] + ([f"   ⚠ {p}" for p in self.probleme] or ["   ✓ keine Widersprüche"])
        return "\n".join(z)


def _json_zahl(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return str(x)


def layout_pruefen(lay) -> list[str]:
    """Widersprüche in den Maßen – unabhängig davon, wie der Grundriss zustande kam."""
    from .moebelmasse import bett_daten, masse
    raum, p = lay.raum, []
    boden = [m for m in lay.moebel if not m.ist_wandobjekt and not m.ist_deckenobjekt
             and m.typ not in ("teppich", "tischleuchte")]
    for m in boden:
        x1, y1, x2, y2 = m.rechteck
        if x1 < -0.02 or y1 < -0.02 or x2 > raum.breite + 0.02 or y2 > raum.tiefe + 0.02:
            p.append(f"{m.name} ragt aus dem Raum ({m.breite:.2f} × {m.tiefe:.2f} m, Drehung {m.rot}°)")
        sp = masse(m.typ)
        if m.typ == "bett":
            lo, hi = bett_daten()["laenge_grenzen"]
            if not lo <= m.tiefe <= hi and not (raum.raumtyp == "kinderzimmer" and m.tiefe >= 1.4):
                p.append(f"{m.name}: Länge {m.tiefe:.2f} m ist kein reales Bett")
            if m.tiefe < m.breite - 0.05:
                p.append(f"{m.name}: breiter ({m.breite:.2f}) als lang ({m.tiefe:.2f}) – Achsen vertauscht?")
        elif sp and not (sp.breite.klein * 0.6 <= m.breite <= sp.breite.gross * 1.05
                         and sp.tiefe.klein * 0.6 <= m.tiefe <= sp.tiefe.gross * 1.05):
            p.append(f"{m.name}: {m.breite:.2f} × {m.tiefe:.2f} m ist für „{m.typ}“ ungewöhnlich")
    for i, a in enumerate(boden):
        for b in boden[i + 1:]:
            if a.gehoert_zu == b.name or b.gehoert_zu == a.name or "stuhl" in (a.typ, b.typ):
                continue
            ax, ay, bx, by = *a.rechteck[:2], *a.rechteck[2:]
            cx, cy, dx, dy = b.rechteck
            ox, oy = min(bx, dx) - max(ax, cx), min(by, dy) - max(ay, cy)
            if ox > 0.03 and oy > 0.03:
                p.append(f"{a.name} und {b.name} überlappen ({ox:.2f} × {oy:.2f} m)")
    return p


def protokoll_erstellen(v, erkennungen: list, modelle: Optional[dict] = None, knapp: Optional[list] = None) -> Protokoll:
    """Protokoll zu einer fertigen Vermessung. erkennungen = alle, die in die Vermessung hineingingen."""
    from .foto import KLEINKRAM, OEFFNUNGEN, ist_moebel
    name_von = {id(v.erkennungen[i]): n for n, i in v.quelle.items() if i < len(v.erkennungen)}
    drin = {id(e) for e in v.erkennungen}
    spuren = []
    for nr, e in enumerate(erkennungen, 1):
        name = name_von.get(id(e), "")
        m = v.layout.nach_name(name) if name else None
        grund = e.verworfen or ""
        if m is not None:
            art, grund = IM_GRUNDRISS, getattr(m, "notiz", "")
        elif e.typ in OEFFNUNGEN:
            art = VERWORFEN if grund else OEFFNUNG
        elif e.typ in KLEINKRAM or not ist_moebel(e.typ):
            art = BEIWERK
        else:
            art = VERWORFEN
            grund = grund or ("doppelt erkannt" if id(e) not in drin else "nicht messbar")
        spuren.append(Spur(nr, e.typ, e.label, float(e.conf), tuple(round(float(b)) for b in e.box), art, grund, name,
                           None if m is None else {"breite": float(m.breite), "tiefe": float(m.tiefe),
                                                   "hoehe": float(m.hoehe), "rot": int(m.rot)}))
    r = v.layout.raum
    boden = [m for m in v.layout.moebel if not m.ist_wandobjekt and not m.ist_deckenobjekt and m.typ != "tischleuchte"]
    fl = max(r.breite * r.tiefe, 0.1)
    raum = {"breite": float(r.breite), "tiefe": float(r.tiefe), "hoehe": float(r.hoehe),
            "kamerahoehe": float(v.kamerahoehe), "gesehen": list(v.gesehene_waende),
            "geschaetzt": list(v.geschaetzte_waende), "belegt": sum(m.breite * m.tiefe for m in boden) / fl,
            "bett": sum(m.breite * m.tiefe for m in boden if m.typ == "bett") / fl}
    return Protokoll(dict(modelle or {}), list(knapp or []), spuren, raum,
                     [(q, float(f), float(w)) for q, f, w in v.stimmen], list(v.hinweise), layout_pruefen(v.layout))
