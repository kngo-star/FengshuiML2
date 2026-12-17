"""
SZENARIEN – automatische Prüfung „leeres Zimmer einrichten“ an vielen nachgebauten Zimmern.

Warum? Ein Fehler, der bei EINEM Foto auffällt (Schrank im Pfosten, Bett vor der Tür, Bild über dem Türrahmen),
soll bei keinem Zimmer mehr vorkommen. Darum werden hier viele verschiedene Zimmer gebaut – klein und groß,
Tür hier oder dort, Balkontür, Pfosten, Wandvorsprung, Kamin, Tür im Foto nicht erkannt … – und jedes Ergebnis
wird gegen feste Regeln des Menschenverstands geprüft:

  1. machbar:      keine harte Regel verletzt (Tür geht auf, Eingang frei, Laufwege, Bett an der Wand …)
  2. im Raum:      jedes Möbel steht im ECHTEN Raum (nicht nur im vermessenen Rechteck)
  3. Hindernisse:  kein Möbel steht in einem Pfosten / Vorsprung / Kamin
  4. Verdeckung:   im Bild wird kein Möbel über etwas gemalt, das in Wirklichkeit davor steht
  5. Tür:          vor der ECHTEN Zimmertür steht nichts (auch wenn das Foto sie nicht gezeigt hat und die
                   Person sie angegeben hat)

Benutzung:  python szenarien_pruefen.py           (alle Szenarien, Bericht + Bilder in ausgabe/szenarien/)
            tests/test_szenarien.py               (eine schnelle Auswahl läuft bei jedem Testlauf mit)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from .modell import Oeffnung, Raum

ECHT_TOLERANZ = 0.12      # m – so weit darf die Vermessung von den echten Wänden abweichen


@dataclass
class Szenario:
    name: str
    breite: float
    tiefe: float
    oeffnungen: list[Oeffnung]
    raumtyp: str = "schlafzimmer"
    hindernisse: list[tuple] = field(default_factory=list)      # (x1, y1, x2, y2, hoehe)
    kamera: tuple = (0.35, 0.35, 1.45)
    ziel: Optional[tuple] = None
    tuer_erkennen: bool = True
    tuer_angabe: str = "auto"                                    # was die Person in der App angibt
    tuer_lage: str = "nah"
    hoehe: float = 2.5

    def raum(self) -> Raum:
        return Raum(self.name, self.breite, self.tiefe, raumtyp=self.raumtyp, hoehe=self.hoehe,
                    oeffnungen=[Oeffnung(o.typ, o.wand, o.von, o.breite, o.bruestung, o.hoehe, o.haupttuer, o.geschaetzt)
                                for o in self.oeffnungen])


def _t(wand, von, breite=0.9):
    return Oeffnung("tuer", wand, von, breite, hoehe=2.0)


def _f(wand, von, breite=1.4, bruestung=0.9, hoehe=1.3):
    return Oeffnung("fenster", wand, von, breite, bruestung=bruestung, hoehe=hoehe)


def _b(wand, von, breite=2.0):
    return Oeffnung("balkontuer", wand, von, breite, bruestung=0.0, hoehe=2.1, haupttuer=False)


SZENARIEN: list[Szenario] = [
    Szenario("Standard", 3.8, 4.4, [_t("rechts", 0.5), _f("oben", 1.1, 1.6)]),
    Szenario("Klein", 2.9, 3.3, [_t("rechts", 0.3), _f("oben", 0.8, 1.2)]),
    Szenario("Gross", 4.6, 5.4, [_t("unten", 3.2), _f("oben", 1.5, 1.8), _f("rechts", 2.5, 1.2)]),
    # wie Kevins Zimmer: Balkontür, Pfosten neben der Kamera, Tür nicht erkannt
    Szenario("Balkon+Pfosten", 3.5, 3.8, [_t("links", 1.0), _b("rechts", 1.5, 2.0)],
             hindernisse=[(0.0, 1.9, 0.75, 2.05, 2.5)], kamera=(0.5, 0.4, 1.4), tuer_erkennen=False,
             tuer_angabe="links", tuer_lage="mitte"),
    Szenario("Pfeiler in der Ecke", 4.0, 4.2, [_t("unten", 2.6), _f("oben", 1.2, 1.6)],
             hindernisse=[(3.55, 3.75, 4.0, 4.2, 2.5)]),
    Szenario("Kamin mittig", 4.2, 4.6, [_t("rechts", 0.4), _f("unten", 2.2, 1.4)], raumtyp="wohnzimmer",
             hindernisse=[(1.5, 4.1, 2.7, 4.6, 1.2)]),
    Szenario("Tür nicht erkannt, hinter mir", 3.6, 4.0, [_t("unten", 0.0), _f("oben", 1.0, 1.4)],
             tuer_erkennen=False, tuer_angabe="hinten", kamera=(0.45, 0.25, 1.45)),
    Szenario("Tür gegenüber", 3.4, 4.2, [_t("oben", 2.2), _f("rechts", 1.4, 1.4)], raumtyp="buero"),
    Szenario("Kinderzimmer schmal", 2.7, 4.0, [_t("unten", 1.6), _f("oben", 0.7, 1.2)], raumtyp="kinderzimmer"),
    Szenario("Wohnzimmer Balkon", 4.4, 5.0, [_t("links", 0.3), _b("oben", 1.6, 2.4)], raumtyp="wohnzimmer"),
    Szenario("Vorsprung lange Wand", 3.6, 4.8, [_t("unten", 2.5), _f("rechts", 2.6, 1.4)],
             hindernisse=[(0.0, 2.2, 0.45, 2.8, 2.5)], ziel=(2.9, 4.3, 1.0)),
    Szenario("Niedriges Dach", 3.6, 4.0, [_t("rechts", 0.3), _f("oben", 1.2, 1.2)], hoehe=2.3),
]

SCHNELL = ["Standard", "Balkon+Pfosten", "Kamin mittig", "Tür nicht erkannt, hinter mir"]


# ---------------------------------------------------------------------- Prüfen
@dataclass
class Pruefung:
    szenario: str
    probleme: list[str]
    score: float
    weggelassen: list[str]
    dateien: dict

    @property
    def ok(self) -> bool:
        return not self.probleme


def _ueberlapp(a, b) -> float:
    return max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))


def richtige_antwort(v, wahr: Raum) -> Optional[tuple[str, str]]:
    """Was eine Person auf „Wo ist die Zimmertür?“ antworten würde: Wand aus Sicht des Fotos + Lage."""
    from .einrichten import tuer_orte_waende
    t = next((o for o in wahr.oeffnungen if o.typ == "tuer"), None)
    if t is None:
        return None
    wo = next((o for o, w in tuer_orte_waende(v).items() if w == t.wand), None)
    if wo is None:
        return None
    L = wahr.wandlaenge(t.wand)
    kam = v.kamera_pos[0] if t.wand in ("unten", "oben") else v.kamera_pos[1]
    mitte = (t.von + t.bis) / 2
    if wo == "hinten" and abs(mitte - kam) < 0.6:
        return wo, "nah"
    nahes_ende = 0.0 if kam < L / 2 else L
    d = abs(mitte - nahes_ende) / L
    return wo, ("nah" if d < 0.33 else "mitte" if d < 0.67 else "fern")


def pruefe(sz: Szenario, ausgabe_ordner: Optional[str] = None, schnell: bool = False) -> Pruefung:
    """Baut das Zimmer, „fotografiert“ es, vermisst es wie ein echtes Foto, richtet es ein und prüft das Ergebnis."""
    from .bewertung import bewerte
    from .demo_zimmer import leeres_zimmer
    from .einrichten import richte_foto_ein, tuer_hinter_kamera, tuer_setzen, tuer_unsicher
    from .foto3d import vermesse
    from .render3d import zeichne_ins_foto

    wahr = sz.raum()
    rgb, tiefe, kam, erk, _ = leeres_zimmer(wahr, kamera=sz.kamera, ziel=sz.ziel, hindernisse=sz.hindernisse,
                                            tuer_erkennen=sz.tuer_erkennen)
    v = vermesse(rgb.shape[:2], tiefe, kam, erk, sz.raumtyp, kamera_in_ecke=True)
    probleme: list[str] = []

    # Tür: so, wie es die App macht – unsicher → die App fragt, die Person antwortet (richtig)
    if sz.tuer_angabe != "auto":
        tuer_setzen(v, sz.tuer_angabe, sz.tuer_lage)
    elif tuer_unsicher(v):
        antwort = richtige_antwort(v, wahr)
        if antwort:
            tuer_setzen(v, *antwort)
        else:
            tuer_hinter_kamera(v)

    # Vermessung ↔ echter Raum (Ursprung: echte linke untere Ecke ≈ vermessene)
    r = v.layout.raum
    if abs(r.breite - wahr.breite) > 0.35 or abs(r.tiefe - wahr.tiefe) > 0.35:
        probleme.append(f"Vermessung weicht stark ab: {r.breite:.2f}×{r.tiefe:.2f} statt "
                        f"{wahr.breite:.2f}×{wahr.tiefe:.2f} m")

    optionen = dict(iterationen=600, neustarts=2) if schnell else {}
    ordner = ausgabe_ordner or "ausgabe/szenarien"
    stamm = sz.name.replace(" ", "_").replace("+", "_").replace(",", "")
    res = richte_foto_ein(rgb, v, sz.raumtyp, "natur", "mittel", ausgabe_ordner=ordner, stamm=stamm,
                          ausgabe=False, **optionen)
    e = res["einrichtung"]
    erg = bewerte(e.layout)

    # 1 machbar
    if not erg.machbar:
        harte = [b.text for rg in erg.regeln if rg.kategorie == "hart" for b in erg.befunde[rg.id]]
        probleme.append("nicht machbar: " + "; ".join(harte[:4]))

    boden = [m for m in e.layout.moebel if not m.fest and not m.ist_wandobjekt and not m.ist_deckenobjekt
             and m.typ not in ("teppich",)]
    for m in boden:
        x1, y1, x2, y2 = m.rechteck
        # 2 im echten Raum
        if x1 < -ECHT_TOLERANZ or y1 < -ECHT_TOLERANZ or x2 > wahr.breite + ECHT_TOLERANZ or \
                y2 > wahr.tiefe + ECHT_TOLERANZ:
            probleme.append(f"{m.name} ragt aus dem echten Raum ({x1:.2f},{y1:.2f})–({x2:.2f},{y2:.2f})")
        # 3 nicht in einem Hindernis
        for h in sz.hindernisse:
            kern = (h[0] + 0.08, h[1] + 0.08, h[2] - 0.08, h[3] - 0.08)
            if kern[2] > kern[0] and kern[3] > kern[1] and _ueberlapp(m.rechteck, kern) > 0.01:
                probleme.append(f"{m.name} steht im Hindernis {h[:4]}")
        # 5 nicht vor der echten Tür (Aufschlag + 20 cm)
        for t in wahr.oeffnungen:
            if t.typ != "tuer" or m.typ in ("tischleuchte",):
                continue
            (ax, ay), (bx, by) = t.endpunkte(wahr)
            zone = {"unten": (t.von, 0.0, t.bis, 1.0), "oben": (t.von, wahr.tiefe - 1.0, t.bis, wahr.tiefe),
                    "links": (0.0, t.von, 1.0, t.bis), "rechts": (wahr.breite - 1.0, t.von, wahr.breite, t.bis)}[t.wand]
            kern = (zone[0] + 0.1, zone[1] + 0.1, zone[2] - 0.1, zone[3] - 0.1)
            if _ueberlapp(m.rechteck, kern) > 0.05:       # Vermessung ist ±10 cm genau
                probleme.append(f"{m.name} steht vor der echten Tür ({t.wand})")

    # Wandbilder nicht in / hinter einem Hindernis
    for m in e.layout.moebel:
        if m.ist_wandobjekt and not m.fest:
            for h in sz.hindernisse:
                rand = (h[0] - 0.05, h[1] - 0.05, h[2] + 0.05, h[3] + 0.05)
                if _ueberlapp(m.rechteck, rand) > 0.0 and h[4] > 1.2:
                    probleme.append(f"{m.name} hängt an einem Hindernis {h[:4]}")

    # 4 Verdeckung: kein Möbelpixel dort, wo das (echte) Foto näher ist
    bild = zeichne_ins_foto(rgb, v, e.layout, nur=e.neu)
    maske = bild["maske"]
    mt = bild["tiefe"]
    hh, ww = maske.shape[:2]
    yy = np.clip((np.arange(hh) * tiefe.shape[0] / hh).astype(int), 0, tiefe.shape[0] - 1)
    xx = np.clip((np.arange(ww) * tiefe.shape[1] / ww).astype(int), 0, tiefe.shape[1] - 1)
    ft = tiefe[yy][:, xx]
    if mt.shape == ft.shape:
        falsch = (maske > 0.5) & np.isfinite(mt) & (ft < mt * 0.85 - 0.35)
        if falsch.sum() > 0.002 * falsch.size:
            probleme.append(f"Bild: {falsch.mean():.1%} der Pixel zeigen ein Möbel über etwas, das davor steht")

    return Pruefung(sz.name, probleme, e.ergebnis.score, list(e.weggelassen), res["dateien"])


def alle(namen: Optional[list[str]] = None, ausgabe_ordner: Optional[str] = None,
         schnell: bool = False) -> list[Pruefung]:
    return [pruefe(sz, ausgabe_ordner, schnell) for sz in SZENARIEN if namen is None or sz.name in namen]
