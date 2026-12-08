"""
REGELPLAN – bringt die Einrichtungsregeln (einrichtungsregeln.plane) in das Einrichten (einrichten.py).

`plane()` sagt, WELCHE Objekte in einen Raum gehören und WO – in Wörtern wie "neben:sofa", "fensternah",
"freie_ecke". `einrichten.py` braucht Produkte aus produkte.json, Anker (Beistelltisch rechts neben dem Sofa) und
Platzierungswünsche. Diese Datei übersetzt:

    Objekt   → Produkt-ID              (OBJEKT_PRODUKT; Objekte ohne Produkt werden übersprungen)
    Ort      → Anker gehoert_zu/seite  ("neben:sofa" → rechts neben dem Sofa, "hinter:sofa" → dahinter …)
             → Platzierungswunsch      ("fensternah" → "fenster", "freie_ecke" → "ecke" …), zählt beim Platzieren
                                         als weiche Kosten (ort_kosten) – die Buchregeln in regeln.py gehen vor
    ohne     → Stücke aus dem Grundplan nehmen (z. B. Pflanzen im Raum ohne Fenster)
    nicht    → wird nicht übersetzt: diese Verbote prüft regeln.py beim Platzieren ohnehin

Der Grundplan aus einrichten._plan() bleibt die Basis (er wählt z. B. die Bettbreite nach Raumgröße). Aus dem
Regelplan kommt nur dazu, was im Grundplan fehlt.
"""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field
from typing import Optional

from . import geometrie as g
from .einrichtungsregeln import OBJEKTE, REGELN, fakten_aus_raum, plane
from .modell import VEKTOR_WAND, Layout, Raum

# ---------------------------------------------------------------------- Objekt → Produkt
OBJEKT_PRODUKT = {
    "nachttisch": "nachttisch-rund", "kleiderschrank": "schrank-100", "kommode": "kommode-100",
    "sideboard": "sideboard-160", "konsole": "konsole-schmal", "raumteiler": "konsole-schmal",
    "regal_geschlossen": "regal-niedrig", "bank": "bank-bett", "sofa": "sofa-2", "sessel": "sessel",
    "beistelltisch": "beistelltisch-rund", "couchtisch": "couchtisch-rund", "tv_lowboard": "tv-lowboard",
    "esstisch": "esstisch-rund-110", "esstuhl": "stuhl-ess", "schreibtisch": "schreibtisch-100",
    "buerostuhl": "stuhl-buero", "tischleuchte": "tischleuchte", "stehleuchte": "stehleuchte",
    "uplighter": "stehleuchte-uplight", "schreibtischleuchte": "schreibtischleuchte",
    "pendelleuchte": "pendelleuchte-rund", "pflanze_gross": "pflanze-monstera", "pflanze_klein": "pflanze-farn",
    "bild": "bild-landschaft", "bild_gross": "bild-gross", "bild_hochformat": "bild-hoch",
    "bild_froehlich": "bild-froehlich", "bild_wasser": "bild-landschaft", "spiegel": "spiegel-wand",
    "pinnwand": "pinnwand", "uhr": "wanduhr", "obstschale": "obstschale", "vase_blumen": "vase-blumen",
    "vase_hoch": "vase-terrakotta", "schale_rund": "schale-metall", "kissen_plaid": "kissen-plaid",
    "familienfoto": "bilderrahmen", "mobile": "mobile", "windspiel": "windspiel",
}
# Diese Objekte regelt der Grundplan selbst (Größe nach Raum, Menge nach Fenstern bzw. Leuchten)
VOM_GRUNDPLAN = {"bett", "teppich", "vorhang", "vorhang_verdunkelung", "vorhang_bodenlang", "bettwaesche",
                 "leuchtmittel", "pendelleuchte_leicht"}
# Kurze Namen für Grundriss und Einkaufsliste
KURZNAME = {"beistelltisch": "Beistelltisch", "konsole": "Konsole", "raumteiler": "Konsole", "bank": "Bank",
            "sessel": "Sessel", "stehleuchte": "Stehleuchte", "uplighter": "Deckenfluter",
            "schreibtischleuchte": "Schreibtischleuchte", "tischleuchte": "Tischleuchte",
            "pflanze_gross": "Pflanze", "pflanze_klein": "Farn", "bild": "Bild", "bild_gross": "Bild groß",
            "bild_hochformat": "Bild hoch", "bild_froehlich": "Bild", "bild_wasser": "Bild", "spiegel": "Spiegel",
            "pinnwand": "Pinnwand", "uhr": "Wanduhr", "obstschale": "Obstschale", "vase_blumen": "Vase mit Blumen",
            "vase_hoch": "hohe Vase", "schale_rund": "runde Schale", "kissen_plaid": "Kissen und Plaid",
            "familienfoto": "Bilderrahmen", "mobile": "Mobile", "windspiel": "Windspiel", "esstuhl": "Stuhl",
            "regal_geschlossen": "Regal", "kommode": "Kommode", "sideboard": "Sideboard", "sofa": "Sofa",
            "couchtisch": "Couchtisch", "tv_lowboard": "TV-Lowboard", "esstisch": "Esstisch",
            "schreibtisch": "Schreibtisch", "buerostuhl": "Schreibtischstuhl", "nachttisch": "Nachttisch",
            "kleiderschrank": "Kleiderschrank", "pendelleuchte": "Pendelleuchte"}
# Anker, die sich gegenseitig vertreten („auf dem Sideboard“ passt auch auf eine Kommode)
GLEICHWERTIG = [{"sideboard", "kommode", "konsole"}, {"regal_geschlossen", "raumteiler"},
                {"pflanze_gross", "pflanze_klein"}, {"stehleuchte", "uplighter"}]
GRUPPE_LEUCHTEN = {"tischleuchte", "stehleuchte", "uplighter"}          # „drei von vier Ecken“

# ---------------------------------------------------------------------- Ort → Anker bzw. Platzierungswunsch
ANKER_SEITE = {"neben": "rechts", "beidseitig": "rechts", "fussende": "vorne", "vor": "vorne", "hinter": "hinten",
               "auf": "auf", "unter": "unter", "seitlich": "auf"}
ORT_WUNSCH = {"fensternah": "fenster", "hellste_zone": "fenster", "freie_ecke": "ecke", "ecke_fern_tuer": "ecke_fern",
              "laengswand": "lange_wand", "stirnwand_fern": "stirnwand_fern", "niedriges_ende_schraege": "wand_niedrig",
              "seitenwand": "seitenwand", "ruhigste_zone": "fern_tuer", "wand_ohne_fenster": "wand_ohne_fenster"}
ORTE = {"fenster": "nahe an einem Fenster", "ecke": "in einer Raumecke", "ecke_fern": "in einer Ecke weit weg von der Tür",
        "lange_wand": "an einer langen Wand", "stirnwand_fern": "an der kurzen Wand weit weg von der Tür",
        "wand_niedrig": "an der niedrigen Seite der Dachschräge",
        "seitenwand": "an einer Seitenwand (nicht an oder gegenüber der Tür)", "fern_tuer": "weit weg von der Tür",
        "wand_ohne_fenster": "an einer Wand ohne Fenster", "ueber:NAME": "an der Wand über dem Möbel NAME"}

_PHASE = {r.id: r.phase for r in REGELN}


def objekt_von(pid: str, typ: str) -> str:
    """Welches Objekt der Regeln ist dieses Produkt? (für den Abgleich mit dem Grundplan)"""
    for o, p in OBJEKT_PRODUKT.items():
        if p == pid and o not in ("raumteiler", "bild_wasser"):
            return o
    return {"bett": "bett", "schrank": "kleiderschrank", "kommode": "kommode", "regal": "regal_geschlossen",
            "sofa": "sofa", "couchtisch": "couchtisch", "esstisch": "esstisch", "schreibtisch": "schreibtisch",
            "teppich": "teppich", "pflanze": "pflanze_klein", "bild": "bild", "spiegel": "spiegel",
            "pendelleuchte": "pendelleuchte", "stehleuchte": "stehleuchte", "tischleuchte": "tischleuchte"}.get(
        typ, {"pflanze-geldbaum": "pflanze_klein", "vorhang-verdunkelung": "vorhang_verdunkelung",
              "vorhang-leicht": "vorhang", "bettwaesche-hell": "bettwaesche",
              "leuchtmittel-2700k": "leuchtmittel"}.get(pid, pid))


def _gleichwertig(o: str) -> set[str]:
    return next((gr for gr in GLEICHWERTIG if o in gr), {o})


@dataclass
class Neu:
    pid: str
    name: str
    prio: int
    gehoert_zu: Optional[str] = None
    seite: Optional[str] = None
    abstand: float = 0.05
    ort: Optional[str] = None
    zusammen: Optional[str] = None


@dataclass
class Uebernahme:
    neu: list[Neu] = field(default_factory=list)
    ohne_namen: set[str] = field(default_factory=set)
    orte: dict[str, str] = field(default_factory=dict)
    hinweise: list[str] = field(default_factory=list)
    regeln: list[str] = field(default_factory=list)
    ersetzt: dict[str, str] = field(default_factory=dict)      # Name im Grundplan -> neue Produkt-ID


def fakten(raum: Raum, bewohner=None, mit_tv: bool = True, angaben: Optional[dict] = None,
           layout: Optional[Layout] = None) -> dict:
    """Fakten für plane(): aus dem Scan, den Angaben – und (Phase nachher) aus dem fertigen Grundriss."""
    f = fakten_aus_raum(raum, bewohner, {"tv": mit_tv, **(angaben or {})})
    if layout is not None:
        r = layout.raum
        f["sofa_frei"] = any(g.rueckenabstand(s, r) > 0.15 for s in layout.finde("sofa") if not s.fest)
        f["bett_fuesse_zur_tuer"] = any(g.schaut_zur_oeffnung(b, t) for b in layout.finde("bett") if not b.fest
                                        for t in r.tueren)
        f["ruecken_zur_tuer"] = any(
            g.winkel_zu(g.personenpunkt(d), d.vorne, r.haupttuer.mitte(r)) > 120
            for d in layout.finde("schreibtisch") if not d.fest and r.haupttuer is not None)
    return f


FAMILIE = {"bild": "bild", "bild_gross": "bild", "bild_hochformat": "bild", "bild_froehlich": "bild",
           "bild_wasser": "bild", "pflanze_gross": "pflanze", "pflanze_klein": "pflanze",
           "stehleuchte": "stehleuchte", "uplighter": "stehleuchte", "sideboard": "ablage", "kommode": "ablage"}


def uebernehmen(plan_wuensche: list, f: dict, produkte: dict, phase: str = "auswahl") -> Uebernahme:
    """Regelplan berechnen und mit dem Grundplan abgleichen.

    Jedes Objekt des Regelplans wird einem passenden Stück des Grundplans zugeordnet (gleiche Familie, z. B. jedes
    Bild); dieses Stück bekommt den Ort der Regel und – wenn die Regel ein anderes Produkt will (großes Bild statt
    kleinem) – das neue Produkt. Was keinen Partner im Grundplan hat, kommt dazu. Verbotenes fällt weg.

    plan_wuensche: Einträge mit .pid, .name, .gehoert_zu, .seite, .menge (einrichten.Wunsch).
    phase="nach_platzierung": nur die Stücke aus Regeln, die den fertigen Grundriss brauchen.
    """
    p = plane(f, phase=phase)
    # Nur echte Tipps weitergeben (Regeln ohne Stücke, z. B. „Tür gegenüber dem Fenster“) – keine internen Notizen
    tipps = {r.id for r in REGELN if r.hinweis and not r.dann}
    u = Uebernahme(hinweise=[h.split(": ", 1)[1] for h in p.hinweise if h.split(": ", 1)[0] in tipps])
    namen = {w.name for w in plan_wuensche}
    objekt = {w.name: objekt_von(w.pid, produkte[w.pid].typ) for w in plan_wuensche}
    ersetzt: dict[str, str] = {}

    if phase == "auswahl":
        weg = {n for n, o in objekt.items() if o in p.ohne}
        while True:                                          # was an einem weggelassenen Stück hängt, fällt mit
            mehr = {w.name for w in plan_wuensche if w.gehoert_zu in weg and w.name not in weg}
            if not mehr:
                break
            weg |= mehr
        u.ohne_namen = weg

    def familie(o: str) -> str:
        return FAMILIE.get(o, o)

    frei = {}                                                # Familie -> unbenutzte Stücke des Grundplans
    for w in plan_wuensche:
        if w.name not in u.ohne_namen:
            frei.setdefault(familie(objekt[w.name]), []).append(w)

    def objekt_von_name(name: str) -> Optional[str]:
        if name in objekt:
            return objekt[name]
        x = next((x for x in u.neu if x.name == name), None)
        return objekt_von(x.pid, produkte[x.pid].typ) if x else None

    def finde(o: str) -> Optional[str]:
        """Name eines Stücks im Plan, das als Anker für Objekt `o` dienen kann."""
        for kand in [o] + sorted(_gleichwertig(o) - {o}):
            for w in plan_wuensche:
                if objekt[w.name] == kand and w.name not in u.ohne_namen:
                    return w.name
            for x in u.neu:
                if objekt_von(x.pid, produkte[x.pid].typ) == kand:
                    return x.name
        return None

    def belegt(anker: str, seite: str) -> bool:
        """Steht an dieser Seite des Ankers schon ein Möbel/eine Leuchte? (Zubehör zählt nicht)"""
        def ist(x) -> bool:
            return x.gehoert_zu == anker and produkte[x.pid].typ != "zubehoer" and \
                (x.seite == seite or {x.seite, seite} <= {"auf", "auf_rand"})
        return any(ist(w) for w in plan_wuensche if w.name not in u.ohne_namen) or any(ist(x) for x in u.neu)

    def anker_von(e) -> Optional[str]:
        """Ort-Wort mit Anker, z. B. "neben:sofa"; Pendelleuchte "ueber:esstisch" hängt am Tisch."""
        for o in e.ort:
            wort = o.split(":")[0]
            if ":" in o and wort in ANKER_SEITE:
                return o
            if wort == "ueber" and e.objekt in ("pendelleuchte", "pendelleuchte_leicht"):
                return "auf:" + o.split(":")[1]
        if e.objekt == "raumteiler":                     # niedriger Raumteiler = Konsole hinter dem Sofa
            return "hinter:sofa"
        return None

    def nehmen(e, anker: Optional[str]):
        """Passendes, noch freies Stück des Grundplans: gleicher Anker bevorzugt, sonst frei stehend."""
        pool = frei.get(familie(e.objekt), [])
        ziel = _gleichwertig(anker.split(":")[1]) if anker else None
        for w in pool:
            a = objekt.get(w.gehoert_zu) if w.gehoert_zu else None
            if (ziel is None and a is None) or (ziel is not None and a in ziel):
                pool.remove(w)
                return w
        for w in pool:
            if ziel is None or not w.gehoert_zu:
                pool.remove(w)
                return w
        return None

    def eindeutig(name: str) -> str:
        alle = namen | {x.name for x in u.neu}
        if name not in alle:
            return name
        i = 2
        while f"{name} {i}" in alle:
            i += 1
        return f"{name} {i}"

    gruppen_ziel = 0
    # erst frei stehende Stücke, dann die, die an anderen hängen (damit der Anker schon im Plan ist)
    for e in sorted(p.eintraege, key=lambda e: (anker_von(e) is not None, e.prio, e.name)):
        if phase == "nach_platzierung" and not any(_PHASE.get(r) == "nach_platzierung" for r in e.regeln):
            continue
        if e.objekt in GRUPPE_LEUCHTEN:
            gruppen_ziel += e.menge
        if e.name.endswith("(Ecke)") or e.objekt in VOM_GRUNDPLAN:
            continue                                         # Ecken-Leuchten: am Ende auffüllen
        pid = OBJEKT_PRODUKT.get(e.objekt)
        if pid is None or pid not in produkte:
            continue
        typ = produkte[pid].typ
        anker_ort = anker_von(e)
        wunsch = next((ORT_WUNSCH[o] for o in e.ort if o in ORT_WUNSCH), None)
        ueber = next((o.split(":")[1] for o in e.ort if o.startswith("ueber:")), None)
        if ueber and typ in ("bild", "spiegel", "pinnwand", "uhr") and finde(ueber):
            wunsch, anker_ort = f"ueber:{finde(ueber)}", None
        gegriffen = False
        anzahl = e.menge if typ != "zubehoer" else 1
        for _ in range(anzahl):
            w = nehmen(e, anker_ort)
            if w is not None:                                # passendes Stück im Grundplan: Ort/Produkt übernehmen
                if not w.gehoert_zu and wunsch and w.name not in u.orte:
                    u.orte[w.name] = wunsch
                    gegriffen = True
                if objekt[w.name] != e.objekt and typ == produkte[w.pid].typ and phase == "auswahl" \
                        and familie(e.objekt) in ("bild", "stehleuchte"):
                    ersetzt[w.name] = pid
                    gegriffen = True
                continue
            gehoert_zu, seite = None, None
            if anker_ort is not None:
                wort, ziel = anker_ort.split(":")[0], anker_ort.split(":")[1]
                gehoert_zu = finde(ziel)
                if gehoert_zu is None:
                    break                                    # Anker fehlt im Plan → Stück entfällt
                seite = None if typ == "zubehoer" else ANKER_SEITE[wort]
                if seite == "rechts" and belegt(gehoert_zu, "rechts"):
                    seite = "links"
                elif seite == "auf" and pid == "schreibtischleuchte":
                    seite = "auf_rand"
                if seite in ("links", "vorne", "hinten", "auf", "auf_rand") and belegt(gehoert_zu, seite):
                    break
            elif typ == "zubehoer" and e.ort and all(":" in o for o in e.ort):
                break                                        # Zubehör, dessen Anker es nicht gibt
            if e.objekt == "esstuhl":
                gehoert_zu, seite = finde("esstisch"), None
            if gehoert_zu and typ == "tischleuchte" and objekt_von_name(gehoert_zu) == "tv_lowboard":
                break                                        # Lampe neben den TV gehört aufs Möbel, nicht auf den TV
            basis = e.name if e.name != OBJEKTE[e.objekt].name else KURZNAME.get(e.objekt, e.objekt)
            if e.objekt == "esstuhl":
                k = 1
                while f"Stuhl {k}" in namen | {x.name for x in u.neu}:
                    k += 1
                basis = f"Stuhl {k}"
            u.neu.append(Neu(pid, eindeutig(basis), max(e.prio, 2),
                             gehoert_zu, seite, ort=None if gehoert_zu else wunsch))
            gegriffen = True
        if e.objekt == "esstuhl":                            # Stühle nur paarweise (gerade Zahl)
            stuehle = [x for x in u.neu if x.pid == pid]
            if len(stuehle) % 2:
                u.neu.remove(stuehle.pop())
            for a, b in zip(stuehle[0::2], stuehle[1::2]):
                a.zusammen, b.zusammen = b.name, a.name
        if gegriffen:
            u.regeln += [r for r in e.regeln if r not in u.regeln]

    # „drei von vier Ecken“ (E-AL-01): niedrige Leuchten bis zur Zahl des Regelplans auffüllen
    if gruppen_ziel and phase == "auswahl":
        ist = sum(1 for w in plan_wuensche if objekt[w.name] in GRUPPE_LEUCHTEN and w.name not in u.ohne_namen)
        ist += sum(1 for x in u.neu if objekt_von(x.pid, produkte[x.pid].typ) in GRUPPE_LEUCHTEN)
        for _ in range(max(0, gruppen_ziel - ist)):
            u.neu.append(Neu("stehleuchte", eindeutig("Stehleuchte Ecke"), 3, ort="ecke"))
        if gruppen_ziel > ist and "E-AL-01" not in u.regeln:
            u.regeln.append("E-AL-01")
    u.ersetzt = ersetzt
    return u


# ---------------------------------------------------------------------- Platzierungswünsche als weiche Kosten
def _wand_von(m, raum: Raum) -> Optional[str]:
    if m.ist_wandobjekt:
        return VEKTOR_WAND[m.hinten]
    if g.abstand_zur_wand(m, raum, m.hinten) <= 0.2:
        return VEKTOR_WAND[m.hinten]
    return None


def ort_kosten(layout: Layout, orte: dict[str, str]) -> float:
    """0 = alle Platzierungswünsche erfüllt; pro verfehltem Wunsch etwa 1 (bzw. Meter Abstand)."""
    raum = layout.raum
    B, T = raum.breite, raum.tiefe
    ecken = ((0, 0), (B, 0), (0, T), (B, T))
    tuer = raum.haupttuer
    tp = tuer.mitte(raum) if tuer else None
    k = 0.0
    for name, ort in orte.items():
        m = layout.nach_name(name)
        if m is None or m.fest or m.gehoert_zu:
            continue
        art, _, rest = ort.partition(":")
        p = (m.x, m.y)
        if art == "fenster":
            ziele = [o.mitte(raum) for o in raum.fenster]
            if ziele:
                k += max(0.0, min(math.dist(p, z) for z in ziele) - 0.9)
        elif art == "ecke":
            k += max(0.0, min(math.dist(p, e) for e in ecken) - 0.6)
        elif art == "ecke_fern":
            fern = sorted(ecken, key=lambda e: -math.dist(e, tp))[:2] if tp else ecken
            k += max(0.0, min(math.dist(p, e) for e in fern) - 0.8)
        elif art == "fern_tuer":
            if tp:
                k += max(0.0, 0.6 * math.hypot(B, T) - math.dist(p, tp))
        elif art == "ueber":
            anker = layout.nach_name(rest)
            if anker is not None:
                k += max(0.0, math.dist(p, (anker.x, anker.y)) - max(anker.tiefe, 0.3) - 0.3)
        else:
            wand = _wand_von(m, raum)
            if wand is None:
                k += 1.0
                continue
            lang = raum.wandlaenge(wand) >= max(B, T) - 1e-6
            if art == "lange_wand":
                ok = lang
            elif art == "stirnwand_fern":
                ok = raum.wandlaenge(wand) <= min(B, T) + 1e-6 and (tuer is None or wand != tuer.wand)
            elif art == "seitenwand":
                ok = tuer is None or wand not in (tuer.wand, g.GEGENUEBER[tuer.wand])
            elif art == "wand_ohne_fenster":
                ok = not any(o.wand == wand for o in raum.fenster)
            elif art == "wand_niedrig":
                ok = raum.schraege is None or wand == raum.schraege.wand
            else:
                ok = True
            k += 0.0 if ok else 1.0
    # Drei von vier Ecken (LI-05): frei stehende Stehleuchten verteilen statt nebeneinander stellen
    if any(o in ("ecke", "fenster", "stirnwand_fern", "ecke_fern") for o in orte.values()):
        lampen = [m for m in layout.finde("stehleuchte") if not m.gehoert_zu]
        for i, a in enumerate(lampen):
            for b in lampen[i + 1:]:
                k += max(0.0, 1.5 - math.dist((a.x, a.y), (b.x, b.y)))
    return k


def zaehle(plan_wuensche: list, produkte: dict) -> Counter:
    """Objekte im Plan zählen (für Tests und Berichte)."""
    return Counter(objekt_von(w.pid, produkte[w.pid].typ) for w in plan_wuensche)
