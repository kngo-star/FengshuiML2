"""
Passt der gemessene Raum zu den Möbeln, die darin stehen?

Zeigt ein Foto nur eine Zimmerecke, sind zwei oder drei Wände nicht im Bild. Ihre Lage ist dann nur eine Untergrenze (knapp hinter
der Kamera bzw. hinter dem letzten Messpunkt) – verglichen mit SUN RGB-D stehen sie oft Meter zu nah. Beweisen lässt sich mehr:
Die Möbel stehen heute in diesem Zimmer, und die Tür geht auf. Passt das nicht, ist der Raum größer als gemessen.

    raum_pruefen(v)      → nicht sichtbare Wände so weit hinausrücken, bis Möbel und Tür hineinpassen (nie weiter). Das Ergebnis ist eine
                           MINDESTGRÖSSE, kein Maß – die App sagt das und fragt nach Breite und Tiefe.
    raum_frage(v)        → diese Frage als Text (oder None)

Gesehene Wände und Maße, die die Person eingetragen hat, werden nie verschoben.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

SCHRITT = 0.2              # m – so fein wird die Mindestgröße gesucht
HOECHSTENS = 2.4           # m – mehr wird nicht angenommen; dann bleibt nur die Frage
ENG_AB = 0.25              # Anteil der Grundfläche unter Möbeln, ab dem geprüft wird (darunter passt es praktisch immer)
TEILBILD_AB = 8.0          # m² – so kleine Wohnräume sind selten; sind zudem zwei Wände nicht im Bild, fehlt meist ein Teil des Zimmers
WOHNRAEUME = ("schlafzimmer", "kinderzimmer", "wohnzimmer", "esszimmer", "buero", "studio")
PLAN_AUFWAND = (2500, 15000)        # Bewertungen: erst schnell, dann gründlich


@dataclass
class RaumZweifel:
    """Der gemessene Raum ist für seine Möbel zu klein – oder so klein, dass wohl nur ein Teil davon im Bild ist."""
    breite: float                    # m, wie gemessen (Plan-Koordinaten)
    tiefe: float
    waende: dict[str, float] = field(default_factory=dict)      # Wand → um so viel hinausgerückt
    geloest: bool = False            # passen die Möbel jetzt?
    verdeckt: bool = True            # gibt es überhaupt Wände, die nicht im Bild sind?


def _platz_noetig(lay) -> float:
    """Anteil der Raumfläche, den Möbel am Boden belegen."""
    from .regeln import _boden
    return sum(m.breite * m.tiefe for m in _boden(lay)) / max(lay.raum.breite * lay.raum.tiefe, 0.1)


def passt(lay, sicher: bool = False) -> bool:
    """Gibt es eine Anordnung dieser Möbel, die alle harten Regeln erfüllt (nichts steht ineinander, Tür geht auf, man kommt hin)?
    sicher: Vor einem „Nein“ sucht auch noch der volle Optimierer – „unmöglich“ sagt die App nur nach gründlicher Suche."""
    from .bewertung import bewerte
    from .optimierer import optimiere, plaene

    def geht(la) -> bool:
        return bewerte(la, nur_hart_wenn_unmachbar=True).machbar
    if geht(lay) or any(geht(p) for aufwand in PLAN_AUFWAND for p in plaene(lay, budget=aufwand)):
        return True
    return sicher and optimiere(lay, iterationen=1500, neustarts=1, ausgabe=False)[0][1].machbar


def _varianten(um: float, waende: list[str]) -> list[dict[str, float]]:
    """Den Raum um zusammen `um` Meter vergrößern: eine Wand allein oder zwei über Eck je zur Hälfte."""
    halb = round(um / 2, 2)
    return [{w: um} for w in waende] + [{a: halb, b: halb} for k, a in enumerate(waende) for b in waende[k + 1:]
                                        if {a, b} not in ({"links", "rechts"}, {"unten", "oben"})]


def _kleinste_vergroesserung(v, waende: list[str]) -> Optional[dict[str, float]]:
    """Kleinste Vergrößerung, bei der die Möbel hineinpassen (Intervallhalbierung in 20-cm-Schritten), oder None."""
    from .rueckfragen import _kopie, raum_erweitern

    def loesung(stufe: int) -> Optional[dict[str, float]]:
        for variante in _varianten(round(stufe * SCHRITT, 2), waende):
            v2 = _kopie(v)
            for wand, um in variante.items():
                raum_erweitern(v2, wand, um)
            if passt(v2.fuer_optimierer()):
                return variante
        return None
    unten, oben = 0, round(HOECHSTENS / SCHRITT)           # unten: passt nicht, oben: passt
    beste = loesung(oben)
    if beste is None:
        return None
    while oben - unten > 1:
        mitte = (unten + oben) // 2
        gefunden = loesung(mitte)
        if gefunden is None:
            unten = mitte
        else:
            oben, beste = mitte, gefunden
    return beste


def raum_pruefen(v, breite_bekannt: bool = False, tiefe_bekannt: bool = False) -> list[str]:
    """Ist der Raum für die erkannten Möbel nachweislich zu klein, nicht sichtbare Wände bis zur Mindestgröße hinausrücken."""
    from .foto3d import blickt_entlang_x
    from .rueckfragen import raum_erweitern, verdeckte_wand
    v.raum_zweifel = None
    quer_bekannt, laengs_bekannt = (tiefe_bekannt, breite_bekannt) if blickt_entlang_x(v) else (breite_bekannt, tiefe_bekannt)
    offen = [w for w in v.geschaetzte_waende if not (quer_bekannt if w in ("links", "rechts") else laengs_bekannt)]
    raum = v.layout.raum
    if raum.haupttuer is None:
        return []
    lay = v.fuer_optimierer()
    if _platz_noetig(lay) < ENG_AB or passt(lay, sicher=True):
        if len(offen) >= 2 and raum.raumtyp in WOHNRAEUME and raum.breite * raum.tiefe < TEILBILD_AB:
            v.raum_zweifel = RaumZweifel(raum.breite, raum.tiefe, geloest=True)        # passt, ist aber wohl nur ein Ausschnitt
        return []
    v.raum_zweifel = z = RaumZweifel(raum.breite, raum.tiefe, verdeckt=bool(offen))
    offen.sort(key=lambda w: w != verdeckte_wand(v))       # zuerst die Wand hinter der Kamera: von ihr sieht man am wenigsten
    versuch = _kleinste_vergroesserung(v, offen) if offen else None
    if versuch:
        for wand, um in versuch.items():
            raum_erweitern(v, wand, um)
        z.waende, z.geloest = versuch, True
        return [f"Raum auf {raum.breite:.2f} × {raum.tiefe:.2f} m vergrößert (gemessen {z.breite:.2f} × {z.tiefe:.2f} m): Kleiner "
                "kann er nicht sein, sonst hätten die erkannten Möbel und die Tür keinen Platz. Die verschobene Wand ist nicht im Bild."]
    return [f"⚠ Die erkannten Möbel passen nicht in den gemessenen Raum ({z.breite:.2f} × {z.tiefe:.2f} m)."]


def raum_frage(v, breite: Optional[float] = None, tiefe: Optional[float] = None) -> Optional[str]:
    """Deutliche Frage nach Breite und Tiefe, wenn das Foto die Raumgröße nicht hergibt. None = nichts zu fragen."""
    z = getattr(v, "raum_zweifel", None)
    if z is None:
        return None
    from .foto3d import blickt_entlang_x, foto_masse
    b, t = foto_masse(v)
    b0, t0 = (z.tiefe, z.breite) if blickt_entlang_x(v) else (z.breite, z.tiefe)
    m = lambda x, y: f"{x:.2f} × {y:.2f} m".replace(".", ",")                        # noqa: E731
    if breite and tiefe:
        return (f"⚠️ **Die erkannten Möbel passen nicht in {m(b, t)}** (deine Angabe). Bitte prüfe Breite und Tiefe – oder "
                "streich unter „Erkannte Möbel prüfen“, was es nicht gibt.")
    if not z.verdeckt:
        return (f"⚠️ **Die erkannten Möbel passen nicht in den gemessenen Raum ({m(b, t)}).** Bitte prüfe Breite und Tiefe – oder "
                "streich unter „Erkannte Möbel prüfen“, was es nicht gibt.")
    fehlt = "die Tiefe" if breite else "die Breite" if tiefe else "Breite und Tiefe"
    if z.geloest and not z.waende:
        return (f"⚠️ **Wahrscheinlich ist nur ein Teil deines Zimmers im Bild.** Sichtbar sind {m(b, t)}, die übrigen Wände kann ich nicht "
                f"sehen. **Bitte trag {fehlt} ein**, sonst rechne ich nur mit diesem Ausschnitt.")
    if z.geloest:
        return (f"⚠️ **Dein Zimmer ist nur teilweise im Bild.** Sichtbar sind {m(b0, t0)}, dort passen deine Möbel nicht hinein. "
                f"Ich rechne mit **mindestens {m(b, t)}** – wahrscheinlich ist es größer. **Bitte trag {fehlt} ein.**")
    return (f"⚠️ **Dein Zimmer ist nur teilweise im Bild.** In die sichtbaren {m(b0, t0)} passen die erkannten Möbel nicht. "
            f"**Bitte trag {fehlt} ein** – oder streich unter „Erkannte Möbel prüfen“, was es nicht gibt.")
