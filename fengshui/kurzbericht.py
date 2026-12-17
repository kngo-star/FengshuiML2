"""
Kurze Auswertung für die App (Markdown): was umgestellt wird, ob man im Zimmer leben kann, was übrig bleibt – mit Zahlen.

Alle Namen und Maße kommen aus demselben Layout wie der 2D-Grundriss und die 3D-Ansicht. Drei Wörter sind streng getrennt:
    gemessen      im Foto gesehen und vermessen (±10–20 cm) – oder von der Person eingetragen
    geschätzt     nicht (ganz) im Foto: Wand hinter der Kamera, verdeckte Möbelkante, angenommene Tür
    vorgeschlagen die neuen Plätze aus dem Optimierer
"""
from __future__ import annotations

from typing import Optional

from .alltag import Alltag, cm
from .modell import FLACH, Layout

HAKEN, KREUZ = "✓", "✗"


def ist_begruendung(hinweis: str) -> bool:
    return " steht " in hinweis and "wäre schlechter" in hinweis


def raum_text(raumtyp: str) -> str:
    return {"buero": "Büro", "kueche": "Küche"}.get(raumtyp, raumtyp.capitalize())


def waende_benennen(text: str, wandnamen: Optional[dict]) -> str:
    """„an der Wand „links““ (Plan-Koordinaten) → „an der Wand rechts im Bild“ – dieselben Namen wie am Grundriss."""
    for wand, name in (wandnamen or {}).items():
        text = text.replace(f"Wand „{wand}“", f"Wand {name}")
    return text


def raummass(v) -> str:
    """Breite (links → rechts im Foto) × Tiefe (von dir weg) – dieselbe Reihenfolge in Text und 3D."""
    from .foto3d import foto_masse
    b, t = foto_masse(v)
    return f"{b:.2f} × {t:.2f} m".replace(".", ",")


def m2(x: float) -> str:
    return f"{x:.1f} m²".replace(".", ",")


def meter(x: float) -> str:
    return f"{x:.2f} m".replace(".", ",")


def groesse(m) -> str:
    """Breite × Tiefe in cm – genau so steht es im Grundriss und in 3D."""
    return f"{m.breite * 100:.0f} × {m.tiefe * 100:.0f} cm"


def _zeichen(ok: bool) -> str:
    return HAKEN if ok else KREUZ


def score_satz(neu, vorher=None) -> str:
    if neu.tuer_fehlt:
        return "Score nicht bewertbar, die Tür fehlt"
    return f"Score {vorher.score:.0f} → {neu.score:.0f} von 100" if vorher is not None else f"Score {neu.score:.0f} von 100"


def alltag_kurz(a: Alltag) -> str:
    n = len(a.maengel())
    return "ohne Mängel" if n == 0 else "1 Mangel" if n == 1 else f"{n} Mängel"


def _gewinn(name: str, heute: Optional[Alltag], neu: Optional[Alltag]) -> list[str]:
    """Was wird durch diesen Schritt im Alltag besser – in cm."""
    if heute is None or neu is None:
        return []
    nachher = {(x.name, x.was): x for x in neu.platz + neu.wege}
    aus = [f"{x.was}: {cm(x.ist)} → {cm(nachher[(x.name, x.was)].ist)}" for x in heute.platz + heute.wege
           if x.name == name and not x.ok and (x.name, x.was) in nachher and nachher[(x.name, x.was)].ok]
    alt, jetzt = ({s.name: s for s in a.sitz} for a in (heute, neu))
    if name in alt and name in jetzt and not alt[name].ok and jetzt[name].ok:
        aus.append("kein Rücken mehr zur Tür")
    return aus


SCHON_IN_CM = ("Alles lässt sich bequem benutzen", "Platz für den Schreibtischstuhl", "Schränke zugänglich", "Laufwege frei",
               "Bewohner kommt überall hin", "Tür im Blick")


def umstellen(aenderungen: list, neu: Layout, a_heute: Optional[Alltag] = None, a_neu: Optional[Alltag] = None) -> list[str]:
    """Nummerierte Schritte (dieselbe Nummer wie im Grundriss). Was mitwandert, steht beim Elternmöbel."""
    from .foto_korrektur import nummern
    nr = nummern(aenderungen, neu)
    aus = []
    for a in aenderungen:
        if a.name not in nr:
            continue
        mit = [k.name for k in neu.moebel if k.gehoert_zu == a.name and any(b.name == k.name for b in aenderungen)]
        was = f"**{a.name}**" + (f" (mit {', '.join(mit)})" if mit else "") + f": {a.schritt}"
        grund = _gewinn(a.name, a_heute, a_neu)
        grund += [g for g in a.gruende if not g.startswith(("wandert mit", "macht Platz") + (SCHON_IN_CM if grund else ()))]
        aus.append(f"{nr[a.name]}. {was}" + (f" – {'; '.join(grund[:2])}" if grund else " – macht Platz für die anderen"))
    return aus


def alltag_tabelle(heute: Optional[Alltag], neu: Alltag) -> list[str]:
    """Die vier Fragen des simulierten Bewohners als Tabelle."""
    def spalten(a: Optional[Alltag]) -> list[str]:
        if a is None:
            return ["–"] * 4
        w = a.engster_weg
        eng = sorted((p for p in a.platz if not p.ok), key=lambda p: p.ist / p.soll)
        hinten = [s for s in a.sitz if not s.ok]
        return [f"{_zeichen(w.ok)} {cm(w.ist)} ({w.name})" if w else "keine Tür bekannt",
                f"{_zeichen(not eng)} {len(a.platz) - len(eng)} von {len(a.platz)}" + (f" – {eng[0].name}: {cm(eng[0].ist)}" if eng else ""),
                ("–" if not a.sitz else f"{KREUZ} im Rücken ({hinten[0].winkel:.0f}°)" if hinten else
                 f"{HAKEN} {', '.join(sorted({s.lage for s in a.sitz}))} ({max(s.winkel for s in a.sitz):.0f}°)"),
                (f"{_zeichen(a.boden_ok and not a.quer)} {m2(a.boden_zusammen)} von {m2(a.boden_frei)} ({a.boden_anteil:.0%})"
                 + (f", {a.quer[0].name} quer: {cm(a.quer[0].ist)} daneben" if a.quer else "")) if a.boden_frei else "–"]
    fragen = ["Engster Weg ab der Tür", "Möbel mit genug Platz zum Benutzen", "Tür vom Schreibtisch aus", "Freier Boden am Stück"]
    ziele = ["≥ 60 cm", "alle", "vorn oder seitlich", "≥ 85 %, nichts quer"]
    zeilen = list(zip(fragen, spalten(heute), spalten(neu), ziele))
    if not neu.sitz and not (heute and heute.sitz):
        zeilen.pop(2)
    kopf = ["| Bewohner-Check | Heute | Vorschlag | Ziel |", "|---|---|---|---|"] if heute else ["| Bewohner-Check | Vorschlag | Ziel |", "|---|---|---|"]
    return kopf + [f"| {f} | {h} | {n} | {z} |" if heute else f"| {f} | {n} | {z} |" for f, h, n, z in zeilen]


def einzelheiten(heute: Optional[Alltag], neu: Alltag) -> str:
    """Jede gemessene Strecke (für die ausführliche Analyse)."""
    alt = {(x.name, x.was): x for x in (heute.wege + heute.platz if heute else [])}
    z = ["BEWOHNER-CHECK IM EINZELNEN (heute → Vorschlag, Ziel)"]
    for x in neu.wege + neu.platz:
        y = alt.get((x.name, x.was))
        z.append(f"  {_zeichen(x.ok)} {x.name} – {x.was}: " + (f"{cm(y.ist)} → " if y else "") + f"{cm(x.ist)} (Ziel {cm(x.soll)})")
    return "\n".join(z)


def grundlage(v, breite: Optional[float] = None, tiefe: Optional[float] = None, tuer_geschaetzt: bool = False,
              wandnamen: Optional[dict] = None) -> list[str]:
    """Was kommt von der Person, was ist gemessen, was geschätzt?"""
    raum, namen = v.layout.raum, wandnamen or {}
    from .foto3d import blickt_entlang_x
    x_unklar, y_unklar = bool({"links", "rechts"} & set(v.geschaetzte_waende)), bool({"unten", "oben"} & set(v.geschaetzte_waende))
    x, y = (raum.breite, x_unklar), (raum.tiefe, y_unklar)
    (b, b_unklar), (t, t_unklar) = (y, x) if blickt_entlang_x(v) else (x, y)      # wie in der App: links → rechts / von dir weg
    von_dir, gemessen, geschaetzt = [], [], []
    zweifel = getattr(v, "raum_zweifel", None)
    verschoben = {"x" if w in ("links", "rechts") else "y" for w in (zweifel.waende if zweifel else ())}
    achsen = ("y", "x") if blickt_entlang_x(v) else ("x", "y")
    for name, wert, unklar, angabe, achse in (("Breite", b, b_unklar, breite, achsen[0]), ("Tiefe", t, t_unklar, tiefe, achsen[1])):
        ziel = von_dir if angabe else geschaetzt if unklar else gemessen
        mindestens = "mindestens " if ziel is geschaetzt and achse in verschoben else ""
        ziel.append(f"{name} {mindestens}{meter(wert)}" + (" (eine Wand ist nicht im Bild)" if ziel is geschaetzt else ""))
    if any(getattr(o, "angenommen", False) for o in raum.oeffnungen):
        geschaetzt.append("Fenster (im Foto nicht zu sehen)")
    fenster = [o for o in raum.oeffnungen if o.ist_fenster and not getattr(o, "angenommen", False)]
    if fenster:
        gemessen.append(", ".join(f"{'Balkontür' if o.typ == 'balkontuer' else 'Fenster'} {o.breite * 100:.0f} cm" for o in fenster))
    for m in v.layout.moebel:
        if m.ist_wandobjekt or m.ist_deckenobjekt or m.typ in FLACH:
            continue
        text = f"{m.name} {groesse(m)}"
        if getattr(m, "von_hand", False) or "deiner Angabe" in (m.notiz or ""):
            von_dir.append(text)
        elif m.angeschnitten or {"breite", "tiefe"} & set(m.unsicher or ()) or "ergänzt" in (m.notiz or ""):
            geschaetzt.append(text + " (teils verdeckt)")
        else:
            gemessen.append(text)
    tuer = raum.haupttuer
    if tuer is not None:
        ziel = geschaetzt if tuer_geschaetzt else von_dir if getattr(v, "tuer_angetippt", False) else gemessen
        ziel.append(f"Tür ({namen.get(tuer.wand, tuer.wand)})")
    zeilen = [f"- {titel} {' · '.join(liste)}" for titel, liste in
              (("**Von dir:**", von_dir), ("**Gemessen** (±10–20 cm):", gemessen), ("**Geschätzt:**", geschaetzt)) if liste]
    return zeilen + ["- **Vorgeschlagen:** nur die neuen Plätze – Wände, Türen und Fenster bleiben."]


def tuer_warnung(geschaetzt: bool, einfluss: Optional[tuple]) -> str:
    """Deutlicher Hinweis, wenn die Tür nur geschätzt ist – mit dem, was das für DIESEN Vorschlag heißt."""
    if not geschaetzt:
        return ""
    t = ("> ⚠️ **Die Tür ist nur geschätzt** – im Foto ist sie nicht sicher zu sehen. Ihre Lage bestimmt Wege, Bett und "
         "Schreibtisch stark.")
    if einfluss and einfluss[1]:
        n, von, _ = einfluss
        t += (f" Läge sie woanders, passt dieser Vorschlag in {n} von {von} geprüften Fällen nicht mehr." if n else
              f" Dieser Vorschlag hielte auch bei {von} anderen Türstellen.")
    return t + " **Bitte oben im Grundriss auf die richtige Wand tippen**, dann neu anordnen.\n\n"


def verbessern_text(r: dict, raumname: str, breite: Optional[float] = None, tiefe: Optional[float] = None) -> str:
    """Auswertung für „Zimmer verbessern“ aus einem foto_korrektur.anordnen()-Ergebnis."""
    from .raumgroesse import raum_frage
    heute, neu = r["alltag_vorher"], r["alltag_nachher"]
    frage = raum_frage(r["vermessung"], breite, tiefe)
    if not r["nachher"].machbar:
        # Ehrlich: Das ist kein Vorschlag. Score und Umstell-Schritte für einen Raum, in den nichts passt, wären erfunden genau.
        gruende = [b.text for g in r["nachher"].regeln if g.kategorie == "hart" for b in r["nachher"].befunde[g.id]]
        return "\n".join(
            [f"> {frage or '⚠️ **Für diese Möbel gibt es in diesem Raum keine brauchbare Anordnung.** Bitte prüfe Raummaße, Tür und Möbelliste.'}",
             "", f"### {raumname}: kein brauchbarer Vorschlag möglich", "Was nicht geht:"] + [f"- {t}" for t in gruende[:4]]
            + ["", "**Woher die Zahlen kommen**"] + grundlage(r["vermessung"], breite, tiefe, r["tuer_geschaetzt"], r["wandnamen"]))
    z = [f"> {frage}\n" if frage else "", tuer_warnung(r["tuer_geschaetzt"], r["tuer_einfluss"]).rstrip("\n"),
         f"### {raumname}: {score_satz(r['nachher'], r['vorher'])} · Alltag: {alltag_kurz(heute)} → {alltag_kurz(neu)}"]
    if r["nachher"].score < r["vorher"].score - 0.5:
        z.append("*Der Feng-Shui-Score sinkt, weil ein freier Weg und benutzbare Möbel vorgehen.*")
    schritte = umstellen(r["aenderungen"], r["layout_neu"], heute, neu)
    if schritte:
        z += ["", "**Umstellen** (Nummern wie im Grundriss)"] + schritte
    elif neu.maengel() or r["vorher"].score < 70:
        z += ["", "**Umstellen:** Keine bessere Anordnung mit diesen Möbeln gefunden."]
    else:
        z += ["", "**Umstellen:** Nichts – dein Zimmer passt schon gut."]
    z += [""] + alltag_tabelle(heute, neu)
    if r["kompromisse"]:
        z += ["", "**Was übrig bleibt – und warum**"] + [f"- {k}" for k in r["kompromisse"]]
    z += ["", "**Woher die Zahlen kommen**"] + grundlage(r["vermessung"], breite, tiefe, r["tuer_geschaetzt"], r["wandnamen"])
    return "\n".join(z).strip()


def einrichten_text(e, v, raumname: str, breite: Optional[float] = None, tiefe: Optional[float] = None, tuer_geschaetzt: bool = False,
                    einfluss: Optional[tuple] = None, wandnamen: Optional[dict] = None) -> str:
    """Auswertung für „Leeres Zimmer einrichten“ (e: einrichten.Einrichtung)."""
    from .alltag import kompromisse, pruefe
    a = pruefe(e.layout, wandnamen)
    preis = f"{e.summe():,.0f}".replace(",", "’")
    z = [tuer_warnung(tuer_geschaetzt, einfluss).rstrip("\n"),
         f"### {raumname}: {score_satz(e.ergebnis)} · Alltag: {alltag_kurz(a)}",
         f"{len(e.positionen)} Produkte · Richtpreis gesamt ca. **CHF {preis}**"]
    if e.weggelassen:
        z.append(f"\nAus Platzgründen weggelassen: {', '.join(e.weggelassen)}.")
    z += [""] + alltag_tabelle(None, a)
    rest = kompromisse(e.layout, e.ergebnis, e.merker, a)
    if rest:
        z += ["", "**Was übrig bleibt – und warum**"] + [f"- {k}" for k in rest]
    warum = [h for h in e.hinweise if ist_begruendung(h)]
    if warum:
        z += ["", "**Warum so?**"] + [f"- {waende_benennen(h, wandnamen)}" for h in warum]
    z += ["", "**Woher die Zahlen kommen**"] + grundlage(v, breite, tiefe, tuer_geschaetzt, wandnamen)
    return "\n".join(z).strip()
