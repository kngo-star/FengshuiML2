"""Grundriss von Hand korrigieren: Möbel drehen, verschieben, entfernen – und fehlende Möbel einzeichnen.

Warum: Das Foto zeigt nicht alles. Ein Schrank, von dem nur ein schmaler Streifen am Bildrand zu sehen ist, sieht
für jedes Modell wie Wand aus; ein Bett unter einer Decke hat kein sichtbares Kopfende, die Drehung ist geraten.
Die Person weiß es – zwei Tipps im Grundriss, und Score, Vorschlag und 3D-Ansicht stimmen.

Die Korrektur ist ein kleines dict (für gr.State) und wird bei jeder (neuen) Vermessung desselben Fotos wieder
angewendet. Positionen werden relativ zur Raumgröße gespeichert – gibt man danach andere Raummaße ein, bleiben die
Möbel an derselben Stelle im Raum. Möbel aus dem Foto werden über ihre Erkennung (Box im Foto) wiedergefunden, nicht
nur über den Namen: Wird in der Möbelliste ② z. B. „Couchtisch“ zu „Nachttisch“, bleibt die Drehung trotzdem dran.

    k = leer()
    k = drehen(v, k, "Bett", -90)                          # 90° gegen den Uhrzeiger (wie im Grundriss gesehen)
    k = hinzufuegen(v, k, "schrank", (0.0, 3.4), (0.6, 1.6))  # zwei gegenüberliegende Ecken
    anwenden(v, k)
"""
from __future__ import annotations

import copy
from typing import Optional

import numpy as np

WAND_FANG = 0.25        # m – so nah an einer Wand: an die Wand rücken
MIN_GROESSE = 0.3       # m – kleinste Seite eines eingezeichneten Möbels
FEST_TYPEN = {"schrank", "kleiderschrank", "regal_geschlossen", "einbauschrank", "kuechenzeile"}

# Was man einzeichnen kann (Typ, Name im Grundriss) – das Häufigste, was ein Foto übersieht
NEU_TYPEN = [("Schrank / Einbauschrank", "schrank"), ("Kommode", "kommode"), ("Regal", "regal"),
             ("Bett", "bett"), ("Sofa", "sofa"), ("Schreibtisch", "schreibtisch"), ("Sessel", "sessel"),
             ("Tisch", "esstisch"), ("Nachttisch", "nachttisch"), ("Pflanze", "pflanze"), ("Spiegel", "spiegel"),
             ("Heizkörper/Hindernis", "hindernis")]
_NAMEN = {t: n.split(" /")[0].split("/")[0] for n, t in NEU_TYPEN}


def leer() -> dict:
    return {"aenderungen": {}, "weg": [], "neu": [], "boxen": {}}


def _k(k: Optional[dict]) -> dict:
    k = copy.deepcopy(k) if k else leer()
    for schluessel, wert in leer().items():
        k.setdefault(schluessel, wert)
    return k


# Was zusammengehört: Ein eingezeichnetes Möbel ersetzt ein erkanntes derselben Familie, das darin liegt (z. B. den
# schmalen Schrank-Streifen am Bildrand, wenn man den ganzen Schrank einzeichnet).
FAMILIEN = [{"schrank", "kleiderschrank", "einbauschrank", "regal", "regal_geschlossen", "kommode", "sideboard"},
            {"bett", "etagenbett", "tagesbett"}, {"sofa", "sessel", "tagesbett"},
            {"schreibtisch", "esstisch", "couchtisch", "beistelltisch", "nachttisch"}]
ERSETZEN_ANTEIL = 0.5   # so viel vom erkannten Möbel liegt im eingezeichneten -> ersetzt


def _familie(a: str, b: str) -> bool:
    return a == b or any(a in f and b in f for f in FAMILIEN)


def _box(v, name: str) -> Optional[str]:
    """Erkennungs-Box (wie foto.box_schluessel) des Möbels aus dem Foto – None bei eingezeichneten Möbeln."""
    quelle, erk = getattr(v, "quelle", None) or {}, getattr(v, "erkennungen", None) or []
    i = quelle.get(name)
    if i is None or i >= len(erk) or getattr(erk[i], "box", None) is None:
        return None
    return ",".join(str(int(round(c))) for c in erk[i].box)


def _finden(v, k: dict, name: str):
    """Das Möbel der Vermessung, auf das sich der Korrektur-Eintrag `name` bezieht: über die Box im Foto, sonst
    über den Namen. Ist die Box bekannt, aber nicht mehr da (in der Möbelliste auf „weg“ gestellt), gibt es keins."""
    box = (k.get("boxen") or {}).get(name)
    if box:
        for m in v.layout.moebel:
            if _box(v, m.name or m.typ) == box:
                return m
        if getattr(v, "quelle", None):
            return None
    return next((m for m in v.layout.moebel if (m.name or m.typ) == name), None)


def ist_leer(k: Optional[dict]) -> bool:
    return not k or not (k.get("aenderungen") or k.get("weg") or k.get("neu"))


# ---------------------------------------------------------------------------------------------- Anwenden
def anwenden(v, k: Optional[dict]):
    """Korrektur auf die Vermessung anwenden (ändert v.layout.moebel). Gibt v zurück."""
    if ist_leer(k):
        return v
    from .modell import Moebel
    raum = v.layout.raum
    B, T = raum.breite, raum.tiefe
    weg = {id(m) for n in k.get("weg", []) for m in [_finden(v, k, n)] if m is not None}
    aenderungen = {}
    for n, a in k.get("aenderungen", {}).items():
        m = _finden(v, k, n)
        if m is not None:
            aenderungen[id(m)] = a
    moebel = [m for m in v.layout.moebel if id(m) not in weg]
    for m in moebel:
        a = aenderungen.get(id(m))
        if a:
            m.rot = int(a["rot"]) % 360
            m.x, m.y = _an_waende(raum, *_klemmen(raum, a["x"] * B, a["y"] * T, *_masse(m)), *_masse(m),
                                  a.get("an", []))
            m.von_hand = True
            m.angeschnitten = False
    for n in k.get("neu", []):
        m = Moebel(n["typ"], n["breite"], n["tiefe"], n["hoehe"], n["name"], x=n["x"] * B, y=n["y"] * T,
                   rot=int(n["rot"]) % 360, fest=bool(n.get("fest")))
        m.x, m.y = _an_waende(raum, *_klemmen(raum, m.x, m.y, *_masse(m)), *_masse(m), n.get("an", []))
        m.von_hand = True
        moebel.append(m)
    v.layout.moebel = moebel
    if hasattr(v, "_hindernis"):
        v._hindernis = None
    v.hinweise.append("Von Hand korrigiert: " + "; ".join(beschreibung(k)) + ".")
    return v


def beschreibung(k: Optional[dict]) -> list[str]:
    """Die Korrekturen in Worten."""
    if ist_leer(k):
        return []
    neu_namen = {n["name"] for n in k.get("neu", [])}
    z = [f"{n} gedreht/verschoben" for n in k.get("aenderungen", {}) if n not in neu_namen]
    ersetzt = {e for n in k.get("neu", []) for e in n.get("ersetzt", [])}
    z += [f"{n['name']} eingezeichnet ({n['breite']:.2f} × {n['tiefe']:.2f} m"
          + (f", ersetzt {', '.join(n['ersetzt'])} aus dem Foto" if n.get("ersetzt") else "") + ")"
          for n in k.get("neu", [])]
    z += [f"{n} entfernt" for n in k.get("weg", []) if n not in ersetzt]
    return z


# ---------------------------------------------------------------------------------------------- Finden
def _masse(m) -> tuple[float, float]:
    """Ausdehnung im Grundriss (x, y) – je nach Drehung."""
    return (m.breite, m.tiefe) if m.rot % 180 == 0 else (m.tiefe, m.breite)


def moebel_bei(v, x: float, y: float, toleranz: float = 0.12) -> Optional[str]:
    """Name des Möbels unter dem Punkt (x, y) im Grundriss – bei Überlappung das kleinste."""
    treffer = []
    for m in v.layout.moebel:
        if m.ist_deckenobjekt:
            continue
        dx, dy = _masse(m)
        if abs(x - m.x) <= dx / 2 + toleranz and abs(y - m.y) <= dy / 2 + toleranz:
            treffer.append((dx * dy, m.name or m.typ))
    return min(treffer)[1] if treffer else None


def moebel_im_foto(v, u: float, w: float) -> Optional[str]:
    """Name des Möbels, auf das im Foto getippt wurde (über seine Erkennungsmaske)."""
    masken, quelle = getattr(v, "masken", None) or [], getattr(v, "quelle", None) or {}
    namen = {m.name or m.typ for m in v.layout.moebel}
    ui, wi = int(round(u)), int(round(w))
    treffer = []
    for name, idx in quelle.items():
        if name not in namen or idx >= len(masken):
            continue
        mk = masken[idx]
        if 0 <= wi < mk.shape[0] and 0 <= ui < mk.shape[1] and mk[wi, ui]:
            treffer.append((int(mk.sum()), name))
    return min(treffer)[1] if treffer else None


def boden_aus_foto(v, u: float, w: float) -> Optional[tuple[float, float]]:
    """Punkt auf dem Boden, auf den im Foto getippt wurde (für Ecken beim Einzeichnen)."""
    from .tuer_tippen import strahl
    q0, r = strahl(v, u, w)
    if r[2] >= -1e-9:
        return None
    s = -q0[2] / r[2]
    raum = v.layout.raum
    x, y = float(q0[0] + s * r[0]), float(q0[1] + s * r[1])
    return float(np.clip(x, 0.0, raum.breite)), float(np.clip(y, 0.0, raum.tiefe))


# ---------------------------------------------------------------------------------------------- Ändern
def _aktuell(v, k: dict, name: str):
    """Das Möbel, wie es nach der bisherigen Korrektur aussieht (auf einer Kopie)."""
    v2 = copy.copy(v)
    v2.layout = v.layout.kopie()
    v2.hinweise = []
    anwenden(v2, k)
    return next((m for m in v2.layout.moebel if (m.name or m.typ) == name), None)


def _klemmen(raum, x: float, y: float, dx: float, dy: float) -> tuple[float, float]:
    """Exakt in den Raum (die relative Speicherung rundet – sonst ragt ein Möbel 0,01 mm über die Wand)."""
    return (float(min(max(x, dx / 2), max(dx / 2, raum.breite - dx / 2))),
            float(min(max(y, dy / 2), max(dy / 2, raum.tiefe - dy / 2))))


def _waende_an(raum, x: float, y: float, dx: float, dy: float, fang: float = 0.01) -> list[str]:
    """An welchen Wänden steht ein Möbel (bis 1 cm Abstand)?"""
    return [w for w, d in (("links", x - dx / 2), ("rechts", raum.breite - x - dx / 2), ("unten", y - dy / 2),
                           ("oben", raum.tiefe - y - dy / 2)) if d < fang]


def _an_waende(raum, x: float, y: float, dx: float, dy: float, an) -> tuple[float, float]:
    """Wieder an die Wände rücken, an denen das Möbel beim Korrigieren stand – auch wenn die neue Vermessung den
    Raum anders groß macht (relative Lage allein würde es von der Wand wegrücken)."""
    if "links" in an:
        x = dx / 2
    elif "rechts" in an:
        x = raum.breite - dx / 2
    if "unten" in an:
        y = dy / 2
    elif "oben" in an:
        y = raum.tiefe - dy / 2
    return x, y


def _im_raum(raum, x: float, y: float, dx: float, dy: float) -> tuple[float, float]:
    """Mittelpunkt so verschieben, dass das Möbel ganz im Raum steht; nahe einer Wand: an die Wand."""
    x = float(np.clip(x, dx / 2, max(dx / 2, raum.breite - dx / 2)))
    y = float(np.clip(y, dy / 2, max(dy / 2, raum.tiefe - dy / 2)))
    if x - dx / 2 < WAND_FANG:
        x = dx / 2
    elif raum.breite - (x + dx / 2) < WAND_FANG:
        x = raum.breite - dx / 2
    if y - dy / 2 < WAND_FANG:
        y = dy / 2
    elif raum.tiefe - (y + dy / 2) < WAND_FANG:
        y = raum.tiefe - dy / 2
    return x, y


def _merken(v, k: dict, m) -> dict:
    raum = v.layout.raum
    name = m.name or m.typ
    eintrag = {"x": round(m.x / raum.breite, 9), "y": round(m.y / raum.tiefe, 9), "rot": int(m.rot) % 360,
               "an": _waende_an(raum, m.x, m.y, *_masse(m))}
    for n in k["neu"]:                                    # selbst eingezeichnet: dort ändern
        if n["name"] == name:
            n.update(eintrag)
            return k
    box = _box(v, name)
    if box:                                               # dasselbe Möbel unter altem Namen (Möbelliste ②): ersetzen
        for alt in [n for n, b in k["boxen"].items() if b == box and n != name]:
            k["aenderungen"].pop(alt, None)
        k["boxen"][name] = box
    k["aenderungen"][name] = eintrag
    return k


def drehen(v, k: Optional[dict], name: str, grad: int) -> dict:
    """Um 90°-Schritte drehen. grad > 0 = im Uhrzeigersinn, < 0 = gegen den Uhrzeiger (wie im Grundriss gesehen).
    Ein Möbel an der Wand bleibt an der Wand (es dreht um die Ecke, nicht in die Wand hinein)."""
    k = _k(k)
    m = _aktuell(v, k, name)
    if m is None:
        return k
    raum = v.layout.raum
    alt_dx, alt_dy = _masse(m)
    an_wand = {"links": m.x - alt_dx / 2 < WAND_FANG, "rechts": raum.breite - (m.x + alt_dx / 2) < WAND_FANG,
               "unten": m.y - alt_dy / 2 < WAND_FANG, "oben": raum.tiefe - (m.y + alt_dy / 2) < WAND_FANG}
    m.rot = (int(m.rot) + int(grad)) % 360
    dx, dy = _masse(m)
    x, y = m.x, m.y
    if an_wand["links"]:
        x = dx / 2
    elif an_wand["rechts"]:
        x = raum.breite - dx / 2
    if an_wand["unten"]:
        y = dy / 2
    elif an_wand["oben"]:
        y = raum.tiefe - dy / 2
    m.x, m.y = _im_raum(raum, x, y, dx, dy)
    return _merken(v, k, m)


def verschieben(v, k: Optional[dict], name: str, x: float, y: float) -> dict:
    """Mittelpunkt an (x, y) – bleibt im Raum, rückt nahe einer Wand an die Wand."""
    k = _k(k)
    m = _aktuell(v, k, name)
    if m is None:
        return k
    m.x, m.y = _im_raum(v.layout.raum, x, y, *_masse(m))
    return _merken(v, k, m)


def entfernen(k: Optional[dict], name: str, v=None) -> dict:
    """Möbel entfernen. Ein eingezeichnetes verschwindet ganz (und gibt die erkannten Möbel zurück, die es ersetzt
    hat), ein erkanntes kommt auf die Liste „weg“. v (rohe Vermessung, optional): Box im Foto mitmerken."""
    k = _k(k)
    eigenes = next((n for n in k["neu"] if n["name"] == name), None)
    if eigenes is not None:
        k["neu"].remove(eigenes)
        for e in eigenes.get("ersetzt", []):
            if e in k["weg"]:
                k["weg"].remove(e)
    elif name not in k["weg"]:
        k["weg"].append(name)
        box = _box(v, name) if v is not None else None
        if box:
            k["boxen"][name] = box
    k["aenderungen"].pop(name, None)
    return k


def hinzufuegen(v, k: Optional[dict], typ: str, ecke1: tuple, ecke2: tuple) -> tuple[dict, str]:
    """Möbel als Rechteck zwischen zwei gegenüberliegenden Ecken einzeichnen. Kanten nahe einer Wand rücken an die
    Wand; die Front zeigt von der nächsten Wand weg in den Raum. Rückgabe: (Korrektur, Name des neuen Möbels)."""
    from .foto import STANDARD_MASSE
    k = _k(k)
    raum = v.layout.raum
    B, T = raum.breite, raum.tiefe
    x0, x1 = sorted((float(ecke1[0]), float(ecke2[0])))
    y0, y1 = sorted((float(ecke1[1]), float(ecke2[1])))
    x0, x1 = (0.0 if x0 < WAND_FANG else x0), (B if B - x1 < WAND_FANG else x1)
    y0, y1 = (0.0 if y0 < WAND_FANG else y0), (T if T - y1 < WAND_FANG else y1)
    x0, x1, y0, y1 = max(0.0, x0), min(B, x1), max(0.0, y0), min(T, y1)
    if x1 - x0 < MIN_GROESSE:
        x1 = min(B, x0 + MIN_GROESSE) if x0 + MIN_GROESSE <= B else x1
        x0 = x1 - MIN_GROESSE
    if y1 - y0 < MIN_GROESSE:
        y1 = min(T, y0 + MIN_GROESSE) if y0 + MIN_GROESSE <= T else y1
        y0 = y1 - MIN_GROESSE
    abst = {"links": x0, "rechts": B - x1, "unten": y0, "oben": T - y1}
    wand = min(abst, key=abst.get)
    rot = {"unten": 0, "oben": 180, "links": 90, "rechts": 270}[wand]
    entlang, quer = ((x1 - x0), (y1 - y0)) if wand in ("unten", "oben") else ((y1 - y0), (x1 - x0))
    hoehe = STANDARD_MASSE.get(typ, (0, 0, 0.8))[2] if typ in STANDARD_MASSE else 0.8
    vorhanden = {m.name or m.typ for m in v.layout.moebel} | {n["name"] for n in k["neu"]}
    basis = _NAMEN.get(typ, typ.capitalize())
    name, i = basis, 2
    while name in vorhanden:
        name, i = f"{basis} {i}", i + 1
    an = [w for w, d in (("links", x0), ("rechts", B - x1), ("unten", y0), ("oben", T - y1)) if d < 0.01]
    # Liegt ein erkanntes Möbel derselben Art zum größten Teil im neuen (der Schrank-Streifen am Bildrand), ist es
    # dasselbe Möbel – sonst stünden zwei Schränke übereinander (Überlappung, „nicht erreichbar“, „kein Platz davor“).
    ersetzt = []
    for m in _aktuelle_moebel(v, k):
        if getattr(m, "von_hand", False) and any(n["name"] == (m.name or m.typ) for n in k["neu"]):
            continue
        if not _familie(m.typ, typ if typ != "hindernis" else "kommode") or m.ist_deckenobjekt:
            continue
        ax0, ay0, ax1, ay1 = m.rechteck
        fl = max(1e-9, (ax1 - ax0) * (ay1 - ay0))
        drin = max(0.0, min(ax1, x1) - max(ax0, x0)) * max(0.0, min(ay1, y1) - max(ay0, y0))
        if drin / fl >= ERSETZEN_ANTEIL:
            n_m = m.name or m.typ
            k = entfernen(k, n_m, v)
            ersetzt.append(n_m)
    k["neu"].append({"typ": typ if typ != "hindernis" else "kommode", "name": name, "an": an,
                     "x": round((x0 + x1) / 2 / B, 9), "y": round((y0 + y1) / 2 / T, 9), "rot": rot,
                     "breite": round(entlang, 2), "tiefe": round(quer, 2), "hoehe": round(hoehe, 2),
                     "fest": typ in FEST_TYPEN or typ == "hindernis", "ersetzt": ersetzt})
    return k, name


def _aktuelle_moebel(v, k: dict) -> list:
    """Alle Möbel, wie sie nach der bisherigen Korrektur stehen (auf einer Kopie)."""
    v2 = copy.copy(v)
    v2.layout = v.layout.kopie()
    v2.hinweise = []
    anwenden(v2, k)
    return list(v2.layout.moebel)


def ungewoehnlich(k: Optional[dict], name: str) -> Optional[str]:
    """Hinweis, wenn ein eingezeichnetes Möbel viel tiefer ist als üblich (zwei Ecken zu weit auseinander getippt)."""
    from .foto import STANDARD_MASSE
    n = next((n for n in (k or {}).get("neu", []) if n["name"] == name), None)
    if n is None or n["typ"] not in STANDARD_MASSE or n["typ"] == "bett":
        return None
    ueblich = STANDARD_MASSE[n["typ"]][1]
    if n["tiefe"] > max(1.5 * ueblich, ueblich + 0.3):
        return (f"{name} ist {n['tiefe']:.2f} m tief – üblich sind etwa {ueblich:.2f} m. Ist er wirklich so tief? "
                "Sonst ↩ Schritt zurück und die Ecken enger antippen (die Tiefe fehlt sonst als Bodenfläche).")
    return None


def ersetzte(k: Optional[dict], name: str) -> list[str]:
    """Welche erkannten Möbel das eingezeichnete Möbel `name` ersetzt hat."""
    return next((list(n.get("ersetzt", [])) for n in (k or {}).get("neu", []) if n["name"] == name), [])


# ---------------------------------------------------------------------------------------------- Möbelliste ②
def moebelliste_anwenden(v, korrekturen: Optional[dict]):
    """Vorschau der Möbelliste ② im Grundriss, ohne neu zu rechnen: {box_schluessel: Typ | "weg"} – „weg“
    verschwindet, ein anderer Typ bekommt Typ und Namen (Schrank, Klavier …). Die genaue Vermessung mit der Liste
    rechnet erst der grüne Knopf; die Grundriss-Korrekturen finden die Möbel dann über die Box wieder."""
    if not korrekturen:
        return v
    namen = {m.name or m.typ for m in v.layout.moebel}
    behalten = []
    for m in v.layout.moebel:
        alt = m.name or m.typ
        z = korrekturen.get(_box(v, alt) or "")
        if z == "weg":
            continue
        if z and z != m.typ:
            basis, i = z.capitalize(), 2
            neu = basis
            while neu in namen:
                neu, i = f"{basis} {i}", i + 1
            namen.add(neu)
            m.typ, m.name = z, neu
            if alt in (getattr(v, "quelle", None) or {}):
                v.quelle[neu] = v.quelle.pop(alt)
        behalten.append(m)
    v.layout.moebel = behalten
    return v
