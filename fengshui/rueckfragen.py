"""
Rückfragen nach der Foto-Vermessung – nur, was das Foto wirklich nicht entscheiden kann.

    bett_frage / bett_setzen     Größe und Kopfende des Betts (halb im Bild, verdeckt)
    unklar                       Was ist unklar? (Tür, nicht sichtbare Wände, Bett) – als kurze Sätze
    zimmer_optionen              keine Tür / Teilansicht und kein Grundriss zur Hand: 3 realistische Zimmer mit Tür an
                                 verschiedenen Stellen, jedes nach den harten Regeln eingerichtet, zum Antippen

Parameter der Optionen: engine/config/defaults.json → "scenarios".
"""
from __future__ import annotations

import copy
import os
from dataclasses import dataclass
from typing import Optional

from .modell import VEKTOR_ROT, WAND_NORMALE, Layout
from .moebelmasse import bett_daten

AUTO = "automatisch"
LEICHTES = {"stuhl", "hocker", "beistelltisch", "tischleuchte", "stehleuchte", "teppich", "pflanze", "kaktus"}
KOPF_LAGEN = {"gegenüber": 0, "links": 90, "rechts": -90, "vorn bei mir": 180}     # Grad zur Blickrichtung
WAND_NAH = 0.1             # m – so nah an einer Wand gilt das Bett als angestellt
KOPF_AN_WAND = 1.0         # m – nach einer Antwort zum Kopfende: bis zu dieser Lücke an die Wand rücken
GRUNDRISS_TEXT = ("📐 **Hast du einen Grundriss oder eine Skizze von oben?** Dann trag oben Breite und Tiefe "
                  "ein und tippe im Plan auf die Wand mit der Tür – genauer geht es nicht.")


# ---------------------------------------------------------------------------------------------- Bett
def bettgroessen() -> list[str]:
    return [f"{int(round(b * 100))}×200" for b in bett_daten()["matratzenbreiten"] if b >= 0.9]


def hauptbett(v):
    betten = [m for m in v.layout.moebel if m.typ == "bett"]
    return max(betten, key=lambda m: m.breite * m.tiefe) if betten else None


def bett_frage(v) -> Optional[str]:
    """Text zur Bett-Frage – mit dem, was gemessen wurde. None, wenn kein Bett im Bild ist."""
    b = hauptbett(v)
    if b is None:
        return None
    r = v.layout.raum
    anteil = b.breite * b.tiefe / max(r.breite * r.tiefe, 0.1)
    t = (f"🛏 **Bett gemessen: {b.breite * 100:.0f} × {b.tiefe * 100:.0f} cm** (Breite × Länge, {anteil:.0%} der Zimmerfläche"
         f"{'; ' + b.notiz if b.notiz else ''}).")
    if "richtung" in b.unsicher:
        t += (" ⚠ Im Foto ist nur eine Ecke zu sehen – **ob es längs oder quer liegt, kann ich nicht erkennen.** "
              "Bitte wähle das Kopfende.")
    elif "breite" in b.unsicher:
        t += " ⚠ Ein Teil ist verdeckt – **die Breite ist geschätzt.** Bitte kurz prüfen."
    else:
        t += " Stimmt das nicht, wähle die richtige Größe oder das Kopfende."
    return t


def _wand_bei(blick, grad: float) -> str:
    from .foto3d import wand_in_richtung
    return wand_in_richtung(blick, grad)


def bett_setzen(v, groesse: Optional[str] = None, kopfende: Optional[str] = None) -> Optional[str]:
    """Antwort der Person übernehmen. Das Bett bleibt an den Wänden, an denen es schon steht; braucht ein langes Bett
    mehr Platz, als gemessen wurde, wächst der Raum an einer nicht sichtbaren Wand (nie das Bett schrumpfen)."""
    b = hauptbett(v)
    g = None if groesse in (None, "", AUTO) else str(groesse)
    k = None if kopfende in (None, "", AUTO) else kopfende
    if b is None or (g is None and k is None):
        return None
    raum = v.layout.raum
    L = (raum.breite, raum.tiefe)
    x1, y1, x2, y2 = b.rechteck
    alt = ((x1, x2), (y1, y2))
    if g is not None:
        breite, laenge = (float(t) / 100 for t in g.replace("x", "×").split("×"))
        b.breite, b.tiefe = round(breite, 2), round(laenge, 2)
    if k is not None:
        wand = _wand_bei(v.kamera_blick, KOPF_LAGEN[k])
        b.rot = VEKTOR_ROT[WAND_NORMALE[wand]]                   # Rückseite (Kopfteil) an diese Wand
    mass = b.ausdehnung
    kopf_achse = 0 if b.hinten[0] else 1
    kopf_gross = b.hinten[kopf_achse] > 0
    neu = []
    for a in (0, 1):
        (von, bis), m = alt[a], mass[a]
        if m > L[a]:
            _raum_groesser(v, a, m - L[a])
            L = (raum.breite, raum.tiefe)
        luecke = (L[a] - bis) if kopf_gross else von
        if a == kopf_achse and k is not None and luecke < KOPF_AN_WAND:
            von = L[a] - m if kopf_gross else 0.0
        elif von <= WAND_NAH:
            von = 0.0
        elif L[a] - bis <= WAND_NAH:
            von = L[a] - m
        else:
            von = (von + bis) / 2 - m / 2
        neu.append(min(max(von, 0.0), L[a] - m) + m / 2)
    b.x, b.y = round(neu[0], 3), round(neu[1], 3)
    b.unsicher = ()
    b.notiz = "laut deiner Angabe"
    from .foto3d import _aufraeumen
    _aufraeumen(v.layout)
    v._sicht = v._hindernis = None
    text = (f"Bett laut deiner Angabe: {b.breite:.2f} × {b.tiefe:.2f} m" + (f", Kopfende {k}" if k else "") + ".")
    v.hinweise.append(text)
    return text


def _raum_groesser(v, achse: int, um: float) -> None:
    raum = v.layout.raum
    if achse == 0:
        raum.breite = round(raum.breite + um, 2)
    else:
        raum.tiefe = round(raum.tiefe + um, 2)
    v.hinweise.append(f"Raum um {um:.2f} m größer angenommen, damit das Bett in echter Länge hineinpasst – bitte Maße prüfen.")


# ---------------------------------------------------------------------------------------------- Was ist unklar?
def scan_flags(v):
    """Unsicherheits-Flags der Regel-Engine (missing_door, partial_view, unknown_dimensions) aus der Vermessung."""
    from .einrichten import tuer_unsicher
    from .engine.adapter import WALL_FROM_LEGACY
    from .engine.models import ScanFlags
    gesehen = tuple(WALL_FROM_LEGACY[w] for w in v.gesehene_waende)
    quer = {"links", "rechts"} & set(v.geschaetzte_waende)
    laengs = {"unten", "oben"} & set(v.geschaetzte_waende)
    return ScanFlags(missing_door=tuer_unsicher(v), partial_view=len(gesehen) < 2,
                     unknown_dimensions=bool(quer or laengs), visible_walls=gesehen, width_known=not quer,
                     depth_known=not laengs)


GROSS_GESCHAETZT = {"schrank", "kommode", "regal", "sofa", "schreibtisch", "esstisch", "klavier", "sideboard"}


def unklar(v) -> list[str]:
    f = scan_flags(v)
    b = hauptbett(v)
    out = []
    if f.missing_door:
        out.append("wo die **Zimmertür** ist")
    if f.partial_view:
        out.append("wie der Raum **außerhalb des Fotos** weitergeht (nur ein Teil ist im Bild)")
    if b is not None and "richtung" in b.unsicher:
        out.append("ob das **Bett** längs oder quer liegt")
    for m in v.layout.moebel:            # große Möbel, deren Breite am Bildrand auf ein Standardmaß ergänzt wurde
        if m.typ in GROSS_GESCHAETZT and "breite" in getattr(m, "unsicher", ()):
            out.append(f"wie breit **{m.name}** ist (nur teilweise zu sehen, auf {m.breite:.2f} m geschätzt – im "
                       "Grundriss mit ✋ oder ➕ korrigieren)")
    return out


# ---------------------------------------------------------------------------------------------- 3 Optionen
@dataclass
class ZimmerOption:
    """Eine Annahme über das, was das Foto nicht zeigt (wo die Tür ist, wie weit die verdeckte Wand weg ist) – gezeigt
    an DEINEM Zimmer, so wie es heute ist. Umgestellt wird erst nach „✨ Zimmer verbessern“, und dann nur Möbel: Wände,
    Türen und Fenster bleiben, wo sie sind (Nutzer-Feedback Dez. 2026: Die Optionen sahen aus wie Zimmer aus anderen
    Häusern, weil die Engine jedes komplett neu eingerichtet hatte)."""
    wahl: dict                       # titel, stelle (Tür), breite, wand + um (Raum größer) → option_anwenden
    annahmen: list[str]
    layout: Layout                   # Raum dieser Option mit den vorhandenen Möbeln, wo sie heute stehen
    bild: str = ""

    @property
    def titel(self) -> str:
        return self.wahl["titel"]

    @property
    def unterschrift(self) -> str:
        r = self.layout.raum
        return f"{self.titel} · ca. {r.breite:.1f} × {r.tiefe:.1f} m"


def _tuer_stellen(v, anzahl: int, sc: dict) -> list[tuple[dict, str]]:
    """Plausible Türstellen, verschiedene Wände zuerst: nicht im Foto zu sehen (sonst hätte man sie erkannt), frei von
    Fenstern und Möbeln, nahe am Fotostandort (die meisten Fotos macht man von der Tür aus)."""
    from .einrichten import TUER_ORTE, _im_bild, tuer_orte_waende
    from .tuer_tippen import stelle_in_tuer
    raum, br = v.layout.raum, sc["door_width_m"]
    orte = {w: o for o, w in tuer_orte_waende(v).items()}
    kam = v.kamera_pos
    kandidaten = []
    for wand in ("unten", "oben", "links", "rechts"):
        L = raum.wandlaenge(wand)
        s = br / 2 + sc["door_corner_gap_m"]
        while s <= L - br / 2 - sc["door_corner_gap_m"] + 1e-9:
            if not any(o.wand == wand and o.von < s + br / 2 and s - br / 2 < o.bis and o.typ != "tuer"
                       for o in raum.oeffnungen):
                zone = {"unten": (s - br / 2, 0, s + br / 2, br), "oben": (s - br / 2, raum.tiefe - br, s + br / 2, raum.tiefe),
                        "links": (0, s - br / 2, br, s + br / 2),
                        "rechts": (raum.breite - br, s - br / 2, raum.breite, s + br / 2)}[wand]
                im_weg = sum(max(0.0, min(zone[2], m.rechteck[2]) - max(zone[0], m.rechteck[0])) *
                             max(0.0, min(zone[3], m.rechteck[3]) - max(zone[1], m.rechteck[1]))
                             for m in v.layout.moebel if not m.ist_wandobjekt and not m.ist_deckenobjekt)
                sichtbar = sum(_im_bild(v, wand, s + d) for d in (-br / 2, 0.0, br / 2)) / 3
                x, y = {"unten": (s, 0.0), "oben": (s, raum.tiefe), "links": (0.0, s), "rechts": (raum.breite, s)}[wand]
                weg = ((x - kam[0]) ** 2 + (y - kam[1]) ** 2) ** 0.5
                kosten = 3.0 * sichtbar + 2.0 * min(im_weg / 0.3, 1.0) + 0.5 * weg / max(raum.breite, raum.tiefe)
                kandidaten.append((round(kosten, 4), wand, round(s, 2)))
            s += sc["door_search_step_m"]
    kandidaten.sort()
    gewaehlt: list[tuple[str, float]] = []
    in_tuer = stelle_in_tuer(v)
    if any(w == in_tuer["wand"] and abs(s - in_tuer["mitte"]) < 0.5 for _, w, s in kandidaten):
        gewaehlt.append((in_tuer["wand"], in_tuer["mitte"]))
    for nur_neue_wand in (True, False):
        for _, wand, s in kandidaten:
            if len(gewaehlt) >= anzahl:
                break
            if any(w == wand and (nur_neue_wand or abs(s - t) < 1.2 * br) for w, t in gewaehlt):
                continue
            gewaehlt.append((wand, s))
    out = []
    for i, (wand, s) in enumerate(gewaehlt[:anzahl]):
        L = raum.wandlaenge(wand)
        st = {"wand": wand, "mitte": s, "quelle": "grundriss", "anteil": round(s / max(L, 1e-6), 4)}
        ort = TUER_ORTE.get(orte.get(wand, ""), f"Wand „{wand}“")
        nah = " (dort standest du)" if i == 0 and (wand, s) == (in_tuer["wand"], in_tuer["mitte"]) else ""
        out.append((st, f"Tür {ort}{nah}"))
    return out


def verdeckte_wand(v) -> Optional[str]:
    """Die nicht sichtbare Wand, deren Lage am unsichersten ist (hinter der Kamera zuerst). None = alle gemessen."""
    if not v.geschaetzte_waende:
        return None
    bx, by = v.kamera_blick
    return max(v.geschaetzte_waende, key=lambda w: WAND_NORMALE[w][0] * bx + WAND_NORMALE[w][1] * by)


UMRISS_AN_DER_WAND = 0.05     # m – so nah an der verschobenen Wand liegt eine Ecke des Umrisses noch auf ihr


def _umriss_dehnen(umriss: list, achse: int, alt: float, neu: float) -> list:
    """Ecken des Raumumrisses (L-Form usw.), die auf der verschobenen Wand liegen, mit der Wand mitnehmen – Nischen
    und Vorsprünge an den anderen Wänden bleiben, wie sie sind."""
    def mit(p):
        q = list(p)
        if abs(q[achse] - alt) <= UMRISS_AN_DER_WAND:
            q[achse] = neu
        return type(p)(q) if isinstance(p, (list, tuple)) else tuple(q)
    return [mit(p) for p in umriss or []]


def raum_erweitern(v, wand: str, um: float) -> None:
    """Wand `wand` um `um` Meter nach außen. Alles Gemessene bleibt, wo es ist – bei links/unten rückt der Nullpunkt
    mit, darum wandern Möbel, Öffnungen, Kamera und Messpunkte im Koordinatensystem mit."""
    raum = v.layout.raum
    achse = 0 if wand in ("links", "rechts") else 1
    alt = raum.breite if achse == 0 else raum.tiefe
    if achse == 0:
        raum.breite = round(raum.breite + um, 2)
    else:
        raum.tiefe = round(raum.tiefe + um, 2)
    v._sicht = v._hindernis = None
    if wand in ("rechts", "oben"):
        raum.umriss = _umriss_dehnen(raum.umriss, achse, alt, raum.breite if achse == 0 else raum.tiefe)
        return
    schub = (um, 0.0) if achse == 0 else (0.0, um)
    quer = ("unten", "oben") if achse == 0 else ("links", "rechts")
    for m in v.layout.moebel:
        m.x, m.y = round(m.x + schub[0], 3), round(m.y + schub[1], 3)
    for o in raum.oeffnungen:
        if o.wand in quer:
            o.von = round(o.von + um, 2)
    if getattr(raum, "umriss", None):
        raum.umriss = _umriss_dehnen([(x + schub[0], y + schub[1]) for x, y in raum.umriss], achse, um, 0.0)
    v.kamera_pos = (v.kamera_pos[0] + schub[0], v.kamera_pos[1] + schub[1])
    if v.geometrie is not None:
        schluessel = "links" if achse == 0 else "unten"
        v.geometrie = dict(v.geometrie, **{schluessel: v.geometrie[schluessel] - um})
    for name in ("wandpunkte", "bodenpunkte", "hindernispunkte", "wandfuss"):
        pts = getattr(v, name, None)
        if pts is not None and len(pts):
            pts = pts.copy()
            pts[:, achse] += um
            setattr(v, name, pts)
    v.heizkoerper = [(x1 + schub[0], y1 + schub[1], x2 + schub[0], y2 + schub[1]) for x1, y1, x2, y2 in v.heizkoerper]
    v.heizkoerper_info = [(i[0], i[1] + um, i[2] + um, *i[3:]) if i[0] in quer else i for i in v.heizkoerper_info]


def _kopie(v):
    """Kopie, deren Grundriss man ändern darf (Tiefenkarte und Masken werden geteilt, nicht verdoppelt)."""
    v2 = copy.copy(v)
    v2.layout = copy.deepcopy(v.layout)
    v2.hinweise = list(v.hinweise)
    v2._sicht = v2._hindernis = None
    return v2


def option_anwenden(v, option: Optional[dict], tuer_angetippt: bool = False) -> bool:
    """Angetippte Option (ZimmerOption.wahl) in die Vermessung übernehmen: erst die Tür, dann die Raumgröße.
    tuer_angetippt: Die Tür wurde danach noch im Foto/Grundriss angetippt – der Tipp ist genauer und ersetzt nur die
    Tür der Option (setzt der Aufrufer, siehe stelle_im_erweiterten_raum); die Raumgröße der Option gilt weiter."""
    if not option:
        return False
    raum = v.layout.raum
    if not tuer_angetippt:
        from .tuer_tippen import tuer_an_stelle
        stelle = dict(option["stelle"], mitte=option["stelle"]["anteil"] * raum.wandlaenge(option["stelle"]["wand"]))
        tuer_an_stelle(v, stelle, breite=option["breite"])
    if option.get("wand"):
        raum_erweitern(v, option["wand"], option["um"])     # eine gewählte Raumform (L-Form) wächst mit
        v.hinweise.append(f"Raum laut gewählter Option {option['um']:.1f} m größer als aus dem Foto geschätzt.")
    v.hinweise.append(f"Von dir gewählt: {option['titel']}" + (" (die Tür hast du selbst angetippt)" if tuer_angetippt
                                                              else "") + ".")
    return True


def stelle_im_erweiterten_raum(v, option: Optional[dict], stelle: Optional[dict]) -> Optional[dict]:
    """Im Grundriss angetippte Tür (gemessener Raum) auf den Raum übertragen, den option_anwenden vergrößert hat: Wird
    die linke oder untere Wand verschoben, rücken Türen an den Querwänden um dasselbe Stück mit. (Foto- und
    „Ich stand in der Tür“-Tipps rechnet stelle_uebertragen ohnehin neu aus der Kamera.)"""
    if not stelle or not option or not option.get("wand") or stelle.get("quelle") == "in_tuer":
        return stelle
    wand, um = option["wand"], float(option["um"])
    quer = ("unten", "oben") if wand in ("links", "rechts") else ("links", "rechts")
    mitte = float(stelle["mitte"]) + (um if wand in ("links", "unten") and stelle["wand"] in quer else 0.0)
    L = v.layout.raum.wandlaenge(stelle["wand"])
    return dict(stelle, mitte=round(mitte, 3), anteil=round(mitte / max(L, 1e-6), 4))


def zimmer_optionen(v, raumtyp: Optional[str] = None, personen: int = 1, pflanzen: Optional[bool] = None,
                    arbeitsplatz: Optional[bool] = None, ordner: Optional[str] = None) -> list[ZimmerOption]:
    """Drei Annahmen zu dem, was das Foto nicht zeigt: Tür an verschiedenen Stellen, verdeckte Wand verschieden weit
    weg. Jede zeigt das Zimmer, wie es heute ist – nichts wird neu eingerichtet. (personen/pflanzen/arbeitsplatz:
    bleiben für Aufrufer erhalten, gelten aber erst für den Vorschlag nach „✨ Zimmer verbessern“.)"""
    from .engine import load_config
    from .engine import plot
    from .engine.adapter import from_legacy_layout
    cfg = load_config()
    sc = cfg.defaults["scenarios"]
    optionen = []
    for k, (stelle, titel) in enumerate(_tuer_stellen(v, sc["count"], sc)):
        v2 = _kopie(v)
        um = sc["hidden_wall_extra_m"][k % len(sc["hidden_wall_extra_m"])]
        wand = verdeckte_wand(v) if um > 0 else None
        wahl = {"titel": f"Option {'ABCDEFG'[k]}: {titel}", "stelle": stelle, "breite": sc["door_width_m"],
                "wand": wand, "um": um if wand else 0.0}
        option_anwenden(v2, wahl)
        lay = v2.layout
        lay.raum.raumtyp = raumtyp if raumtyp not in (None, "", "auto") else lay.raum.raumtyp
        annahmen = [f"nicht sichtbare Wand {um:.1f} m weiter weg als geschätzt"] if wand else []
        o = ZimmerOption(wahl, annahmen, lay)
        if ordner:
            zeigen = lay.kopie()
            zeigen.moebel = [m for m in lay.moebel if not m.ist_wandobjekt and not m.ist_deckenobjekt]
            o.bild = plot.save(from_legacy_layout(zeigen), os.path.join(ordner, f"option_{'abcdefg'[k]}.png"),
                               o.unterschrift, cfg)
        optionen.append(o)
    return optionen


def optionen_text(v, optionen: list[ZimmerOption]) -> str:
    was = unklar(v)
    if not was:
        return ""
    t = "### ❓ Noch unklar\nAus dem Foto kann ich nicht sicher sagen, " + " und ".join(was) + ".\n\n" + GRUNDRISS_TEXT
    if optionen:
        t += ("\n\n**Kein Grundriss da?** Dann tippe unten die Option an, die deinem Zimmer am nächsten kommt "
              "(rot = Tür, blau = Fenster, gestrichelt umrandet = deine Möbel). Die Bilder zeigen dein Zimmer, wie es "
              "heute ist – sie fragen nur, wo die Tür ist und wie weit die nicht sichtbare Wand weg ist. Umgestellt "
              "wird erst nach dem Klick auf ✨, und nur Möbel:\n" +
              "\n".join(f"- **{o.titel}** – {'; '.join(o.annahmen) or 'Raum wie gemessen'}" for o in optionen))
    return t
