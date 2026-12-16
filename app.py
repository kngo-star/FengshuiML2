"""
🌿 WEB-OBERFLÄCHE – alles per Mausklick im Browser.

In PyCharm: Rechtsklick auf app.py → Run 'app'. Der Browser öffnet sich von selbst
(sonst die Adresse aus der Konsole öffnen, meist http://127.0.0.1:7860).
Beenden: in PyCharm auf das rote Quadrat ■ klicken.

Zwei Bereiche:
  🛋 Leeres Zimmer einrichten   – Foto eines leeren Raums → Möbel + Deko im Foto, Grundriss, Einkaufsliste
  🪄 Zimmer verbessern          – Foto eines eingerichteten Raums → Score, was nicht gut ist, korrigiertes Foto

Fotos bleiben auf deinem Computer. Ausnahme: Wenn du unten TEILEN = True setzt, bekommst du einen
öffentlichen Link (72 Stunden gültig), über den andere die Seite benutzen können – ihre Fotos werden
dann auf DEINEM Computer gerechnet.

Benötigt:  pip install "gradio>=6"   (steht auch in requirements.txt)
"""
import os
import time
import traceback

import matplotlib

# Die Web-App speichert Bilder nur (Grundriss, Übersicht), sie öffnet keine Fenster. Gradio rechnet in Nebenthreads;
# das macOS-Fenster-Backend von matplotlib darf aber nur im Hauptthread zeichnen („Cannot create a GUI
# FigureManager outside the main thread“). Aus PyCharm fiel das nicht auf, weil PyCharm ein eigenes Backend setzt.
matplotlib.use("Agg")

import gradio as gr  # noqa: E402

HIER = os.path.dirname(os.path.abspath(__file__))
os.chdir(HIER)                                   # damit produkte.json, affiliate.json usw. gefunden werden
AUSGANG = os.path.join(HIER, "ausgabe", "app")
# True = öffentlicher Link für Freunde/Lehrperson. Ohne Code-Änderung: FENGSHUI_TEILEN=1 (so macht es app_colab.ipynb)
TEILEN = os.environ.get("FENGSHUI_TEILEN") == "1"

from fengshui.einrichten import (RAUMTYPEN, richte_foto_ein, tuer_frage_text, tuer_unsicher,  # noqa: E402
                                 zimmer_einrichten)
from fengshui.ml import Personalisierung  # noqa: E402
from fengshui.modell import Bewohner  # noqa: E402

RAUM_NAMEN = {"schlafzimmer": "Schlafzimmer", "gaestezimmer": "Gästezimmer", "kinderzimmer": "Kinderzimmer",
              "wohnzimmer": "Wohnzimmer", "esszimmer": "Esszimmer", "buero": "Büro / Arbeitszimmer",
              "studio": "Studio (Schlafen + Wohnen)"}
RAUM_AUSWAHL = [(RAUM_NAMEN[r], r) for r in RAUMTYPEN]
STIL_AUSWAHL = [("Natur – Eiche, Beige", "natur"), ("Hell – Birke, Hellgrau", "hell"),
                ("Dunkel – Nussbaum, Anthrazit", "dunkel")]
BUDGET_AUSWAHL = [("günstig", "guenstig"), ("mittel", "mittel"), ("gehoben", "gehoben")]
PERSONEN_AUSWAHL = [("1 Person", "1"), ("2 Personen", "2")]
PFLANZEN_AUSWAHL = [("ja, gern (als Gruppe ans Fenster)", "ja"), ("nein", "nein")]


def _ja(wert) -> bool:
    """Radio-Antwort („2“/„ja“) oder alter Checkbox-Wert (True/False) → bool."""
    return wert is True or str(wert).lower() in ("2", "ja", "true")


TUER_HINWEIS = ("**🚪 Tür:** Tipp im Foto auf die Tür – oder im Grundriss auf die Wand, auch hinter dir. "
                "Ohne Tipp schätze ich sie.")


def _ordner() -> str:
    o = os.path.join(AUSGANG, time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(o, exist_ok=True)
    return o


def _ansicht_3d(pfad) -> str:
    """Die 3D-Seite eingebettet (iframe) – zum Drehen direkt in der Oberfläche."""
    if not pfad or not os.path.exists(pfad):
        return ""
    from fengshui.viewer3d import als_iframe
    with open(pfad, encoding="utf-8") as f:
        return ("<p style='margin:4px 0 6px;opacity:.75'>🧊 <b>3D-Ansicht zum Drehen</b> – oben rechts zwischen "
                "vorher und nachher umschalten. Als Datei unter „Herunterladen“ (_3d.html) zum Verschicken.</p>"
                + als_iframe(f.read(), 560))


def _fehler(fehler: Exception) -> gr.Error:
    traceback.print_exc()                         # ganze Meldung steht in der PyCharm-Konsole
    text = str(fehler) or fehler.__class__.__name__
    if "Keine Möbel" in text:
        text += " → Für ein leeres Zimmer den Bereich „Leeres Zimmer einrichten“ benutzen."
    return gr.Error(f"Das hat nicht geklappt: {text}", duration=None)


# ====================================================================== 🛋 Leeres Zimmer einrichten
def einrichten_ui(foto, raumtyp, stil, budget, paar, pflanzen, breite, tiefe=0, tuer_stelle=None, foto_gegen=None,
                  raumform=None, moebel_tabelle=None, moebel_schluessel=None, blickrichtung=None, fenster_lage=None,
                  option=None, korrektur=None, demo=False, fortschritt=gr.Progress()):
    unsicher = False
    if not demo and not foto:
        raise gr.Error("Bitte zuerst ein Foto hochladen – oder „Demo-Zimmer ausprobieren“ klicken.")
    bewohner = Bewohner(paar=_ja(paar), pflanzen_sind_freunde=_ja(pflanzen))
    gewichte = Personalisierung().gewichte
    ordner = _ordner()
    try:
        if demo:
            from fengshui.demo_zimmer import demo_vermessung
            fortschritt(0.1, desc="Baue das Demo-Zimmer …")
            rgb, v, _ = demo_vermessung(raumtyp)
            fortschritt(0.3, desc="Wähle und stelle die Möbel nach der Regelbasis …")
            r = richte_foto_ein(rgb, v, raumtyp, stil, budget, bewohner, gewichte, ordner, f"demo_{raumtyp}",
                                ausgabe=False)
        else:
            fortschritt(0.05, desc="Vermesse das Zimmer (beim ersten Mal werden die KI-Modelle geladen) …")
            if foto_gegen:
                fortschritt(0.05, desc="Vermesse das Zimmer aus zwei Fotos (dauert etwa doppelt so lange) …")
            v = _vermessung(foto, raumtyp, breite, tiefe, foto_gegen,
                            korrekturen=_korrekturen(moebel_tabelle, moebel_schluessel))
            himmelsrichtung_setzen(v, foto, blickrichtung)
            _fenster_setzen(v, fenster_lage)
            from fengshui.raumform_wahl import anwenden as raumform_anwenden
            raumform_anwenden(v, raumform)                # Raumform, die du unter dem Foto angetippt hast
            from fengshui.grundriss_korrektur import anwenden as korrektur_anwenden
            korrektur_anwenden(v, korrektur)              # von Hand gedrehte, verschobene, eingezeichnete Möbel
            # Ohne Tipp: aus dem Foto schätzen. Ist die Tür dort unsicher, wird trotzdem sofort mit der besten
            # Schätzung eingerichtet – der Hinweis erscheint zusätzlich, damit man sie antippen und neu klicken kann.
            _antworten_uebernehmen(v, option, tuer_stelle)      # angetippte Zimmer-Option (Tür + Raumgröße)
            unsicher = not tuer_stelle and not option and tuer_unsicher(v)
            fortschritt(0.3, desc="Wähle und stelle die Möbel nach der Regelbasis …")
            r = zimmer_einrichten(foto, raumtyp, stil, budget, ausgabe_ordner=ordner, bewohner=bewohner,
                                  gewichte=gewichte, bekannte_breite=breite or None, ausgabe=False,
                                  tuer="auto", vermessung=v, tuer_stelle=tuer_stelle or None)
    except gr.Error:
        raise
    except Exception as fehler:
        raise _fehler(fehler) from fehler

    e = r["einrichtung"]
    raum = e.layout.raum
    d = r["dateien"]
    kopf = (f"### {RAUM_NAMEN.get(raum.raumtyp, raum.raumtyp)} – Feng-Shui-Score **{e.ergebnis.score:.0f}/100**\n"
            f"Raum ca. {raum.breite:.1f} × {raum.tiefe:.1f} m · {len(e.positionen)} Produkte · "
            f"Richtpreis gesamt ca. **CHF {e.summe():,.0f}**".replace(",", "’"))
    if e.weggelassen:
        kopf += f"\n\nAus Platzgründen weggelassen: {', '.join(e.weggelassen)}."
    warum = [h for h in e.hinweise if " steht " in h and "wäre schlechter" in h]
    if warum:
        kopf += "\n\n**Warum so?**\n" + "\n".join(f"- {h}" for h in warum)
    downloads = [d["einkaufsliste.html"], d["uebersicht.png"], d["eingerichtet.jpg"], d["grundriss.png"],
                 d["einkaufsliste.json"]] + ([d["3d.html"]] if os.path.exists(d.get("3d.html", "")) else [])
    ansicht = _ansicht_3d(d.get("3d.html"))
    if not demo and unsicher:
        kopf = ("> ⚠ **Die Tür ist nur geschätzt** – tippe links im Foto oder im Grundriss auf die Tür und klick "
                "nochmal.\n\n" + tuer_frage_text(v) + "\n\n---\n" + kopf)
        return (r["foto"], r["bild_nummern"], d["grundriss.png"], kopf, r["liste_html"], downloads,
                gr.update(elem_classes=["frage"]), ansicht)
    return (r["foto"], r["bild_nummern"], d["grundriss.png"], kopf, r["liste_html"], downloads,
            gr.update(elem_classes=[]), ansicht)


_VERMESSUNGEN: dict = {}     # Foto → (Vermessung, Erkennungen): Grundriss zum Antippen, Tür-Tipp und Analyse
                             # nutzen dieselbe Vermessung – das Foto wird nur einmal gerechnet (spart ~1 Minute)


def himmelsrichtung_setzen(v, foto, blickrichtung):
    from fengshui.foto3d import himmelsrichtung_setzen as setzen
    return setzen(v, foto, None if blickrichtung in (None, "", AUTO_RICHTUNG) else blickrichtung)


AUTO_RICHTUNG = "automatisch (Kompass im Foto)"


def _fenster_setzen(v, lage):
    """Antwort auf „Wo ist das Fenster?“ übernehmen (nur wenn das Foto keins gezeigt hat)."""
    from fengshui.foto3d import fenster_annehmen
    fenster_annehmen(v, lage or None)


def _richtung_auswahl():
    from fengshui.foto3d import BLICKRICHTUNGEN
    return gr.Dropdown([AUTO_RICHTUNG] + list(BLICKRICHTUNGEN), value=AUTO_RICHTUNG,
                       label="🧭 Wohin hast du beim Foto geschaut? (Kompass-App)",
                       info="Für die Himmelsrichtungs-Regeln. Handyfotos mit Standort haben das schon gespeichert.")


def _vermessung_erk(foto: str, raumtyp: str, breite, tiefe=None, art: str = "einrichten", foto_gegen=None,
                    korrekturen=None):
    """(Vermessung, Erkennungen) aus dem Zwischenspeicher – jeder Aufruf bekommt eine eigene Kopie (die Tür
    setzen ändert sie). art „verbessern“ rechnet wie foto_korrigieren (angeschnittene Möbel dürfen umziehen).
    foto_gegen: optionales zweites Foto aus der gegenüberliegenden Ecke (zwei_fotos.py)."""
    import copy
    from fengshui.foto3d import zimmer_aus_foto
    from fengshui import tempo
    schluessel = (foto, os.path.getmtime(foto), tempo.modus(), art, raumtyp, breite or None, tiefe or None,
                  foto_gegen or None, os.path.getmtime(foto_gegen) if foto_gegen else None,
                  tuple(sorted(korrekturen.items())) if korrekturen else None)
    if schluessel not in _VERMESSUNGEN:
        if len(_VERMESSUNGEN) >= 4:
            _VERMESSUNGEN.pop(next(iter(_VERMESSUNGEN)))
        if foto_gegen:
            from fengshui.zwei_fotos import zimmer_aus_zwei_fotos
            v, erk, _ = zimmer_aus_zwei_fotos(foto, foto_gegen, raumtyp, kamera_in_ecke=True,
                                              bekannte_breite=breite or None, bekannte_tiefe=tiefe or None)
        elif art == "verbessern":
            v, erk, _ = zimmer_aus_foto(foto, raumtyp, kamera_in_ecke=True, foto_von_tuer=True,
                                        bekannte_breite=breite or None, bekannte_tiefe=tiefe or None,
                                        randobjekte_fest=False, korrekturen=korrekturen)
        else:
            v, erk, _ = zimmer_aus_foto(foto, raumtyp, kamera_in_ecke=True, bekannte_breite=breite or None,
                                        bekannte_tiefe=tiefe or None, korrekturen=korrekturen)
        _VERMESSUNGEN[schluessel] = (v, erk)
    return copy.deepcopy(_VERMESSUNGEN[schluessel])


def _vermessung(foto: str, raumtyp: str, breite, tiefe=None, foto_gegen=None, korrekturen=None):
    return _vermessung_erk(foto, raumtyp, breite, tiefe, foto_gegen=foto_gegen, korrekturen=korrekturen)[0]


def demo_ui(raumtyp, stil, budget, paar, pflanzen, fortschritt=gr.Progress()):
    return einrichten_ui(None, raumtyp, stil, budget, paar, pflanzen, None, demo=True, fortschritt=fortschritt)


# ====================================================================== 🚪 Tür antippen · ✏️ Grundriss korrigieren
MODUS_AUSWAHL = [("🚪 Tür", "tuer"), ("✋ Möbel drehen / verschieben", "moebel"),
                 ("➕ Fehlendes Möbel einzeichnen", "neu")]
MODUS_KOPF = {"tuer": "Tippe auf die Wand, an der die Zimmertür ist (auch hinter dir)",
              "moebel": "Tippe ein Möbel an – dann drehen oder eine neue Stelle antippen",
              "neu": "Tippe zwei gegenüberliegende Ecken des fehlenden Möbels an"}
MODUS_TEXT = {"tuer": ("**🚪 Tür festlegen**\n\n"
                       "1. Tippe im Foto auf die Tür – oder im Grundriss auf die Wand, an der sie ist (auch die Wand "
                       "hinter dir).\n"
                       "2. Die grüne Linie ist jetzt deine Tür. Nochmal tippen = woandershin.\n"
                       "3. Standest du beim Foto in der Tür? Dann einfach 🧍 klicken."),
              "moebel": ("**✋ Möbel drehen / verschieben**\n\n"
                         "1. Tippe ein Möbel an (im Grundriss oder im Foto) – es wird blau.\n"
                         "2. ↺ / ↻ dreht es um 90°. Der Pfeil zeigt, wohin man schaut – beim Bett zum Fußende, die "
                         "dunkle Kante ist das Kopfteil.\n"
                         "3. Tippe auf eine freie Stelle = das Möbel steht jetzt dort. Nochmal aufs Möbel = abwählen."),
              "neu": ("**➕ Fehlendes Möbel einzeichnen** (z. B. ein Schrank, den das Foto nur am Rand zeigt)\n\n"
                      "1. Wähle unten, was fehlt.\n"
                      "2. Tippe die erste Ecke an (blauer Punkt), dann die gegenüberliegende Ecke.\n"
                      "3. Nahe einer Wand rückt es an die Wand, die Front zeigt in den Raum. Liegt ein erkanntes Möbel "
                      "derselben Art darin (der Schrank-Streifen am Bildrand), wird es ersetzt.")}
KNOPF_SCHRITT = "↩ Schritt zurück"
KNOPF_ALLES = "⟲ Alle Korrekturen zurück"
LEGENDE = """<div class="fs-legende">
<span><i style="background:#1f9d55"></i>deine Tür</span>
<span><i class="gestrichelt"></i>Tür? (nur geschätzt)</span>
<span><i style="background:#0096c7"></i>Fenster</span>
<span><i style="background:#7b2cbf"></i>Balkontür</span>
<span><i class="moebel"></i>Möbel · dunkle Kante = Rücken/Kopfteil</span>
<span><b>➜</b> Blickrichtung (Bett: Fußende)</span>
<span><i class="moebel blau"></i>ausgewählt</span>
<span><i class="moebel hand"></i>von Hand geändert</span>
<span><b class="kamera">●</b><i class="faecher"></i>du beim Foto + Blickfeld</span>
</div>"""
ANLEITUNG = ("**Was ist das?** Dein Zimmer von oben – so, wie ich es aus dem Foto vermessen habe. Der schwarze Punkt "
             "bist du beim Fotografieren, der gelbe Fächer dein Blickfeld. Die grünen Wandnamen (*links im Bild*, "
             "*hinter der Kamera* …) helfen beim Zuordnen.\n\n"
             "**So korrigierst du:**\n\n"
             "1. Oben wählen, *was* du antippen willst: 🚪 Tür · ✋ Möbel drehen/verschieben · ➕ Fehlendes "
             "einzeichnen. Tippen geht im Grundriss **und** im Foto.\n"
             "2. Jeder Tipp ist ein Schritt. **↩ Schritt zurück** nimmt den letzten zurück (die Zahl zeigt, wie "
             "viele es gibt) – auch eine angetippte Tür oder eine halb gezeichnete Ecke.\n"
             "3. **⟲ Alle Korrekturen zurück** stellt alle Möbel wie erkannt hin (die Tür bleibt). Auch das lässt sich "
             "mit ↩ zurücknehmen.\n"
             "4. Falsch erkanntes Möbel (z. B. Regal als Bett)? In der **Möbelliste ②** auf das richtige Möbel oder "
             "*weg* stellen – der Grundriss zieht mit.\n"
             "5. Fertig: grüner Knopf ✨. Alle Korrekturen fließen in Score, Vorschlag und 3D-Ansicht ein. Ein neues "
             "Foto fängt von vorn an.")
VERLAUF_MAX = 50


def _nichts(n: int = 11):
    return tuple(gr.update() for _ in range(n))


def _korrigiert(foto, raumtyp, breite, tiefe, foto_gegen, art, korrektur, liste=None):
    """Vermessung (Zwischenspeicher) + Möbelliste ② als Vorschau + bisherige Grundriss-Korrekturen."""
    from fengshui.grundriss_korrektur import anwenden, moebelliste_anwenden
    v, _ = _vermessung_erk(foto, raumtyp, breite, tiefe, art, foto_gegen)
    return anwenden(moebelliste_anwenden(v, liste), korrektur)


def _schnitt(korrektur, stelle) -> dict:
    """Ein Eintrag im Verlauf (für ↩ Schritt zurück)."""
    import copy
    return {"k": copy.deepcopy(korrektur), "stelle": copy.deepcopy(stelle)}


def _gleich(a: dict, b: dict) -> bool:
    from fengshui.grundriss_korrektur import ist_leer
    norm = lambda k: None if ist_leer(k) else {s: k.get(s) for s in ("aenderungen", "weg", "neu")}
    return norm(a["k"]) == norm(b["k"]) and a["stelle"] == b["stelle"]


def _plan_ausgabe(v, stelle, korrektur, auswahl, ecke, modus, verlauf=None, vorher=None):
    """Die 11 Ausgaben aller Grundriss-Ereignisse: Bild, Info, Tür, Text, Korrektur, Auswahl, erste Ecke, Verlauf,
    Knopf „Schritt zurück“, Bereich oben (Auswahl Tür/Möbel/Neu), Bereich unten (Grundriss, Legende).
    vorher: Zustand vor diesem Tipp ({k, stelle}) – hat sich etwas geändert, kommt er in den Verlauf."""
    from fengshui.grundriss_korrektur import beschreibung
    from fengshui.tuer_tippen import grundriss_zum_tippen, stelle_text
    modus = modus or "tuer"
    verlauf = list(verlauf or [])
    if vorher is not None and not _gleich(vorher, _schnitt(korrektur, stelle)):
        verlauf = (verlauf + [vorher])[-VERLAUF_MAX:]
    kopf = MODUS_KOPF[modus]
    if modus == "moebel" and auswahl:
        kopf = f"{auswahl}: ↺ / ↻ drehen – oder neue Stelle antippen"
    if modus == "neu" and ecke is not None:
        kopf = "Jetzt die gegenüberliegende Ecke antippen"
    bild, info = grundriss_zum_tippen(v, stelle, auswahl=auswahl, ecke=ecke, kopf=kopf)
    text = MODUS_TEXT[modus] + ("\n\n" + stelle_text(v, stelle) if stelle else "")
    liste = beschreibung(korrektur)
    if liste:
        text += "\n\n✏️ **Von Hand korrigiert:** " + " · ".join(liste)
    schritte = len(verlauf) + (1 if ecke is not None else 0)
    knopf = gr.update(value=f"{KNOPF_SCHRITT} ({schritte})" if schritte else KNOPF_SCHRITT,
                      interactive=bool(schritte))
    return (gr.update(value=bild, visible=True), info, stelle, text, korrektur, auswahl, ecke, verlauf, knopf,
            gr.update(visible=True), gr.update(visible=True))


def _plan_aus():
    """Kein Foto: Grundriss-Bereich verstecken, alles zurücksetzen."""
    return (gr.update(value=None), None, None, TUER_HINWEIS, None, None, None, [],
            gr.update(value=KNOPF_SCHRITT, interactive=False), gr.update(visible=False), gr.update(visible=False))


def _tuer_ereignisse(art: str) -> dict:
    """Event-Funktionen für einen Tab. Eingaben beginnen immer mit [Foto, Raumtyp, Breite, Tiefe, Gegenfoto,
    Möbelliste, Listen-Schlüssel]; Ausgaben: die 11 von _plan_ausgabe."""
    from fengshui import grundriss_korrektur as gk
    from fengshui.tuer_tippen import stelle_aus_foto, stelle_aus_grundriss, stelle_in_tuer

    def vorbereiten(foto, raumtyp, breite, tiefe, foto_gegen, tabelle=None, schluessel=None,
                    fortschritt=gr.Progress()):
        """Nach dem Hochladen: Zimmer vermessen (wird für die Analyse wiederverwendet) und Grundriss zeigen.
        Ein neues Foto setzt Tür, Korrekturen und Verlauf zurück (die Möbelliste gehört noch zum alten Foto)."""
        if not foto:
            return _plan_aus()
        try:
            fortschritt(0.1, desc="Vermesse das Zimmer für den Grundriss (beim ersten Mal: Modelle laden) …")
            v = _korrigiert(foto, raumtyp, breite, tiefe, foto_gegen, art, None)
        except Exception as fehler:
            traceback.print_exc()
            return _plan_aus()[:3] + (f"⚠ Grundriss zum Antippen nicht möglich ({fehler}). Die Tür wird aus dem "
                                      "Foto geschätzt.",) + _plan_aus()[4:]
        return _plan_ausgabe(v, None, None, None, None, "tuer", [])

    def _punkt(info, evt):
        return (float(evt.index[0]) - info["x0"]) / info["s"], (info["y0"] - float(evt.index[1])) / info["s"]

    # laden(k): Vermessung mit Korrektur k (k=None: roh, nur mit der Möbelliste). Die Funktionen in
    # grundriss_korrektur bekommen immer die ROHE Vermessung und wenden die bisherige Korrektur selbst an;
    # gezeichnet wird die korrigierte.
    def _lader(foto, raumtyp, breite, tiefe, foto_gegen, tabelle, schluessel):
        liste = _korrekturen(tabelle, schluessel)
        return lambda k: _korrigiert(foto, raumtyp, breite, tiefe, foto_gegen, art, k, liste)

    def _moebel_tipp(laden, v, korrektur, stelle, auswahl, x, y, name, verlauf):
        """Möbel-Modus: Möbel antippen = auswählen (nochmal = abwählen); freie Stelle = Auswahl dorthin."""
        if name and name != auswahl:
            return _plan_ausgabe(v, stelle, korrektur, name, None, "moebel", verlauf)
        if name and name == auswahl:
            return _plan_ausgabe(v, stelle, korrektur, None, None, "moebel", verlauf)
        if auswahl and x is not None:
            vorher = _schnitt(korrektur, stelle)
            korrektur = gk.verschieben(laden(None), korrektur, auswahl, x, y)
            return _plan_ausgabe(laden(korrektur), stelle, korrektur, auswahl, None, "moebel", verlauf, vorher)
        gr.Warning("Dort ist kein Möbel – erst ein Möbel antippen, dann die neue Stelle.")
        return _nichts()

    def _neu_tipp(laden, v, korrektur, stelle, ecke, typ, x, y, verlauf):
        if ecke is None:
            return _plan_ausgabe(v, stelle, korrektur, None, (x, y), "neu", verlauf)
        vorher = _schnitt(korrektur, stelle)
        korrektur, name = gk.hinzufuegen(laden(None), korrektur, typ or "schrank", tuple(ecke), (x, y))
        ersetzt = gk.ersetzte(korrektur, name)
        if ersetzt:
            gr.Info(f"{name} ersetzt {', '.join(ersetzt)} aus dem Foto – das war derselbe Schrank, nur angeschnitten. "
                    "Falls nicht: ↩ Schritt zurück.")
        hinweis = gk.ungewoehnlich(korrektur, name)
        if hinweis:
            gr.Warning(hinweis)
        return _plan_ausgabe(laden(korrektur), stelle, korrektur, name, None, "neu", verlauf, vorher)

    def im_foto(foto, raumtyp, breite, tiefe, foto_gegen, tabelle, schluessel, modus, typ, korrektur, stelle, auswahl,
                ecke, verlauf, evt: gr.SelectData):
        if not foto or evt is None or evt.index is None:
            return _nichts()
        laden = _lader(foto, raumtyp, breite, tiefe, foto_gegen, tabelle, schluessel)
        v = laden(korrektur)
        from fengshui.foto3d import foto_zu_arbeitsbild
        u, w = foto_zu_arbeitsbild(v, foto, float(evt.index[0]), float(evt.index[1]))   # Foto ist verkleinert
        if modus == "moebel":
            name = gk.moebel_im_foto(v, u, w)
            p = gk.boden_aus_foto(v, u, w) if not name else None
            return _moebel_tipp(laden, v, korrektur, stelle, auswahl, *(p or (None, None)), name, verlauf)
        if modus == "neu":
            p = gk.boden_aus_foto(v, u, w)
            if p is None:
                gr.Warning("Bitte auf den Boden tippen (oder im Grundriss).")
                return _nichts()
            return _neu_tipp(laden, v, korrektur, stelle, ecke, typ, *p, verlauf)
        neu = stelle_aus_foto(v, u, w)
        if neu is None:
            gr.Warning("Dort ist keine Wand – tippe auf die Tür oder auf den Boden direkt davor.")
            return _nichts()
        return _plan_ausgabe(v, neu, korrektur, auswahl, None, "tuer", verlauf, _schnitt(korrektur, stelle))

    def im_grundriss(foto, raumtyp, breite, tiefe, foto_gegen, tabelle, schluessel, modus, typ, korrektur, stelle,
                     auswahl, ecke, verlauf, info, evt: gr.SelectData):
        if not foto or not info or evt is None or evt.index is None:
            return _nichts()
        laden = _lader(foto, raumtyp, breite, tiefe, foto_gegen, tabelle, schluessel)
        v = laden(korrektur)
        x, y = _punkt(info, evt)
        if modus == "moebel":
            return _moebel_tipp(laden, v, korrektur, stelle, auswahl, x, y, gk.moebel_bei(v, x, y), verlauf)
        if modus == "neu":
            raum = v.layout.raum
            return _neu_tipp(laden, v, korrektur, stelle, ecke, typ, min(max(x, 0.0), raum.breite),
                             min(max(y, 0.0), raum.tiefe), verlauf)
        return _plan_ausgabe(v, stelle_aus_grundriss(info, float(evt.index[0]), float(evt.index[1])), korrektur,
                             auswahl, None, "tuer", verlauf, _schnitt(korrektur, stelle))

    def _drehen(grad):
        def drehen(foto, raumtyp, breite, tiefe, foto_gegen, tabelle, schluessel, korrektur, stelle, auswahl,
                   verlauf):
            if not foto:
                return _nichts()
            if not auswahl:
                gr.Warning("Erst ein Möbel im Grundriss antippen.")
                return _nichts()
            laden = _lader(foto, raumtyp, breite, tiefe, foto_gegen, tabelle, schluessel)
            vorher = _schnitt(korrektur, stelle)
            korrektur = gk.drehen(laden(None), korrektur, auswahl, grad)
            return _plan_ausgabe(laden(korrektur), stelle, korrektur, auswahl, None, "moebel", verlauf, vorher)
        return drehen

    def entfernen(foto, raumtyp, breite, tiefe, foto_gegen, tabelle, schluessel, korrektur, stelle, auswahl, verlauf):
        if not foto:
            return _nichts()
        if not auswahl:
            gr.Warning("Erst ein Möbel im Grundriss antippen.")
            return _nichts()
        laden = _lader(foto, raumtyp, breite, tiefe, foto_gegen, tabelle, schluessel)
        vorher = _schnitt(korrektur, stelle)
        korrektur = gk.entfernen(korrektur, auswahl, laden(None))
        return _plan_ausgabe(laden(korrektur), stelle, korrektur, None, None, "moebel", verlauf, vorher)

    def alles_zurueck(foto, raumtyp, breite, tiefe, foto_gegen, tabelle, schluessel, korrektur, stelle, modus,
                      verlauf):
        """Alle Möbel-Korrekturen weg (die Tür bleibt) – lässt sich mit „Schritt zurück“ zurückholen."""
        if not foto:
            return _nichts()
        laden = _lader(foto, raumtyp, breite, tiefe, foto_gegen, tabelle, schluessel)
        return _plan_ausgabe(laden(None), stelle, None, None, None, modus, verlauf, _schnitt(korrektur, stelle))

    def schritt_zurueck(foto, raumtyp, breite, tiefe, foto_gegen, tabelle, schluessel, korrektur, stelle, auswahl,
                        ecke, modus, verlauf):
        """Den letzten Tipp zurücknehmen: erst eine halb gezeichnete Ecke, sonst den letzten Eintrag im Verlauf."""
        if not foto:
            return _nichts()
        laden = _lader(foto, raumtyp, breite, tiefe, foto_gegen, tabelle, schluessel)
        if ecke is not None:
            return _plan_ausgabe(laden(korrektur), stelle, korrektur, auswahl, None, modus, verlauf)
        if not verlauf:
            gr.Info("Es gibt noch nichts zum Zurücknehmen.")
            return _nichts()
        verlauf = list(verlauf)
        letzter = verlauf.pop()
        korrektur, stelle = letzter["k"], letzter["stelle"]
        v = laden(korrektur)
        if auswahl not in {m.name or m.typ for m in v.layout.moebel}:
            auswahl = None
        return _plan_ausgabe(v, stelle, korrektur, auswahl if modus == "moebel" else None, None, modus, verlauf)

    def ich_stand_in_der_tuer(foto, raumtyp, breite, tiefe, foto_gegen, tabelle, schluessel, korrektur, stelle,
                              verlauf, fortschritt=gr.Progress()):
        if not foto:
            raise gr.Error("Bitte zuerst ein Foto hochladen.")
        fortschritt(0.1, desc="Vermesse das Zimmer …")
        v = _lader(foto, raumtyp, breite, tiefe, foto_gegen, tabelle, schluessel)(korrektur)
        return _plan_ausgabe(v, stelle_in_tuer(v), korrektur, None, None, "tuer", verlauf, _schnitt(korrektur, stelle))

    def tuer_zuruecksetzen(foto, raumtyp, breite, tiefe, foto_gegen, tabelle, schluessel, korrektur, stelle, verlauf):
        if not foto:
            return _plan_aus()
        v = _lader(foto, raumtyp, breite, tiefe, foto_gegen, tabelle, schluessel)(korrektur)
        return _plan_ausgabe(v, None, korrektur, None, None, "tuer", verlauf, _schnitt(korrektur, stelle))

    def modus_wechsel(modus, foto, raumtyp, breite, tiefe, foto_gegen, tabelle, schluessel, korrektur, stelle,
                      auswahl, verlauf):
        sicht = (gr.update(visible=modus == "tuer"), gr.update(visible=modus == "moebel"),
                 gr.update(visible=modus == "neu"))
        if not foto:
            return _nichts() + sicht
        try:
            v = _lader(foto, raumtyp, breite, tiefe, foto_gegen, tabelle, schluessel)(korrektur)
        except Exception:
            traceback.print_exc()
            return _nichts() + sicht
        return _plan_ausgabe(v, stelle, korrektur, auswahl if modus == "moebel" else None, None, modus,
                             verlauf) + sicht

    def liste_geaendert(foto, raumtyp, breite, tiefe, foto_gegen, tabelle, schluessel, korrektur, stelle, auswahl,
                        modus, verlauf):
        """Möbelliste ② geändert (z. B. „weg“): Grundriss sofort nachziehen – ohne neu zu vermessen."""
        if not foto:
            return _nichts()
        try:
            v = _lader(foto, raumtyp, breite, tiefe, foto_gegen, tabelle, schluessel)(korrektur)
        except Exception:
            traceback.print_exc()
            return _nichts()
        if auswahl not in {m.name or m.typ for m in v.layout.moebel}:
            auswahl = None
        return _plan_ausgabe(v, stelle, korrektur, auswahl, None, modus, verlauf)

    return {"vorbereiten": vorbereiten, "im_foto": im_foto, "im_grundriss": im_grundriss,
            "links": _drehen(-90), "rechts": _drehen(90), "entfernen": entfernen, "alles_zurueck": alles_zurueck,
            "schritt_zurueck": schritt_zurueck, "in_tuer": ich_stand_in_der_tuer, "zuruecksetzen": tuer_zuruecksetzen,
            "modus": modus_wechsel, "liste": liste_geaendert}


def _tuer_bedienung(art: str):
    """Bereich unter dem Foto. Rückgabe (Reihenfolge fest, app.py greift über Indizes zu):
    0 Text, 1 Knopf „in der Tür“, 2 Knopf „Tür zurücksetzen“, 3 Grundriss, 4 Info, 5 Tür-Stelle, 6 Modus,
    7 Tür-Knöpfe, 8 Möbel-Knöpfe, 9 Art fürs Einzeichnen, 10 ↺, 11 ↻, 12 entfernen, 13 alle zurück,
    14 Korrektur, 15 Auswahl, 16 Ecke, 17 Verlauf, 18 Schritt zurück, 19 Bereich oben, 20 Bereich unten."""
    from fengshui.grundriss_korrektur import NEU_TYPEN
    with gr.Column(visible=False) as oben:
        modus = gr.Radio(MODUS_AUSWAHL, value="tuer", label="Grundriss prüfen – was möchtest du antippen?",
                         elem_id=f"modus-{art}")
    text = gr.Markdown(TUER_HINWEIS)
    with gr.Column(visible=False) as unten:
        with gr.Row() as tuer_reihe:
            in_tuer = gr.Button("🧍 Ich stand beim Foto in der Tür", size="sm")
            weg = gr.Button("↺ Tür zurücksetzen", size="sm")
        with gr.Row(visible=False) as moebel_reihe:
            links = gr.Button("↺ 90°", size="sm")
            rechts = gr.Button("↻ 90°", size="sm")
            loeschen = gr.Button("🗑 entfernen", size="sm")
        typ = gr.Dropdown(NEU_TYPEN, value="schrank", label="Was fehlt im Grundriss?", visible=False)
        plan = gr.Image(label="Grundriss von oben – zum Antippen", interactive=False, height=320,
                        elem_id=f"tuer-{art}")
        with gr.Row():
            schritt = gr.Button(KNOPF_SCHRITT, size="sm", interactive=False)
            zurueck = gr.Button(KNOPF_ALLES, size="sm")
        gr.HTML(LEGENDE)
        with gr.Accordion("ℹ️ So funktioniert der Grundriss", open=False):
            gr.Markdown(ANLEITUNG)
    info, stelle = gr.State(None), gr.State(None)
    korrektur, auswahl, ecke, verlauf = gr.State(None), gr.State(None), gr.State(None), gr.State([])
    return (text, in_tuer, weg, plan, info, stelle, modus, tuer_reihe, moebel_reihe, typ, links, rechts, loeschen,
            zurueck, korrektur, auswahl, ecke, verlauf, schritt, oben, unten)


def _tuer_verdrahten(art, foto, raum, breite, tiefe, text, in_tuer, weg, plan, info, stelle, modus, tuer_reihe,
                     moebel_reihe, typ, links, rechts, loeschen, zurueck, korrektur, auswahl, ecke, verlauf, schritt,
                     oben, unten, foto_gegen=None, moebelliste=None):
    """foto_gegen: Feld fürs zweite Foto (nur „Leeres Zimmer einrichten“) – sonst None.
    moebelliste: (Tabelle, Schlüssel) der Möbelliste ② – Änderungen dort zeigt der Grundriss sofort.
    Rückgabe: die Ereignisse „neues Foto“ (für .then(...))."""
    f = _tuer_ereignisse(art)
    gegen = foto_gegen if foto_gegen is not None else gr.State(None)
    tabelle, schluessel = moebelliste if moebelliste is not None else (gr.State(None), gr.State(None))
    ein = [foto, raum, breite, tiefe, gegen, tabelle, schluessel]
    aus = [plan, info, stelle, text, korrektur, auswahl, ecke, verlauf, schritt, oben, unten]
    ereignisse = [foto.change(f["vorbereiten"], ein, aus)]   # hochgeladen, eingefügt oder gelöscht
    if foto_gegen is not None:
        ereignisse.append(foto_gegen.change(f["vorbereiten"], ein, aus))   # zweites Foto: genauere Vermessung
    zustand = [modus, typ, korrektur, stelle, auswahl, ecke, verlauf]
    foto.select(f["im_foto"], ein + zustand, aus)
    plan.select(f["im_grundriss"], ein + zustand + [info], aus)
    links.click(f["links"], ein + [korrektur, stelle, auswahl, verlauf], aus)
    rechts.click(f["rechts"], ein + [korrektur, stelle, auswahl, verlauf], aus)
    loeschen.click(f["entfernen"], ein + [korrektur, stelle, auswahl, verlauf], aus)
    zurueck.click(f["alles_zurueck"], ein + [korrektur, stelle, modus, verlauf], aus)
    schritt.click(f["schritt_zurueck"], ein + [korrektur, stelle, auswahl, ecke, modus, verlauf], aus)
    in_tuer.click(f["in_tuer"], ein + [korrektur, stelle, verlauf], aus)
    weg.click(f["zuruecksetzen"], ein + [korrektur, stelle, verlauf], aus)
    modus.change(f["modus"], [modus] + ein + [korrektur, stelle, auswahl, verlauf],
                 aus + [tuer_reihe, moebel_reihe, typ])
    if moebelliste is not None:
        tabelle.change(f["liste"], ein + [korrektur, stelle, auswahl, modus, verlauf], aus)
    return ereignisse


# ====================================================================== 🪑 Erkannte Möbel prüfen
MOEBEL_KOPF = ["Nr", "Erkannt als", "Sicher?", "Richtig ist", "Vielleicht auch"]
DEUTSCH = {"bett": "Bett", "schreibtisch": "Schreibtisch", "stuhl": "Stuhl", "hocker": "Hocker",
           "beistelltisch": "Beistelltisch", "schrank": "Schrank",
           "kommode": "Kommode", "regal": "Regal", "nachttisch": "Nachttisch", "klavier": "Klavier",
           "sofa": "Sofa", "sessel": "Sessel", "couchtisch": "Couchtisch", "esstisch": "Tisch", "tv": "TV",
           "pflanze": "Pflanze", "stehleuchte": "Stehlampe", "spiegel": "Spiegel", "tischleuchte": "Tischlampe",
           "bild": "Bild", "etagenbett": "Etagenbett", "aquarium": "Aquarium"}
FENSTER_FRAGE_AUS = gr.update(visible=False)


def _de(typ: str) -> str:
    return DEUTSCH.get(typ, typ.capitalize())


def ausfall_text(v) -> str:
    """Sichtbare Warnung, wenn ein KI-Modell fehlt. Sonst sieht es aus, als stünden die Möbel nicht im Zimmer."""
    ausfaelle = getattr(getattr(v, "protokoll", None), "ausfaelle", [])
    if not ausfaelle:
        return ""
    return ("> ⚠️ **Ein KI-Modell fehlt – das Ergebnis ist unvollständig.** "
            + " · ".join(ausfaelle) + "  \n> Abhilfe: im Projektordner `pip install -r requirements.txt` ausführen "
            "(mit Internet), dann die App neu starten.\n\n")


def moebel_text(liste) -> str:
    from fengshui.foto import ist_unsicher
    if not liste:
        return ("### ② Prüfen\n**Keine Möbel erkannt.** Leeres Zimmer? Dann passt alles. Sonst: Foto heller oder "
                "aus größerem Abstand.")
    unsicher = [i for i, e in enumerate(liste, 1) if ist_unsicher(e)]
    t = "### ② Prüfen – stimmt das?\n"
    if unsicher:
        t += (f"**Bei {len(unsicher)} Möbel{'n' if len(unsicher) > 1 else ''} bin ich unsicher "
              f"(❓ Nr. {', '.join(map(str, unsicher))}, orange im Foto).** ")
    t += ("Ist etwas falsch, tippe in **„Richtig ist“** und schreib das richtige Möbel (*Klavier*, *Schrank*, "
          "*Hocker* …) oder **weg**. Fehlt ein Möbel oder stimmt ein Maß nicht? Unter „🔎 Diagnose“ steht, was die KI "
          "gesehen und was der Code daraus gemacht hat. Stimmt alles: einfach weiter zu ③.")
    return t


def moebel_vorbereiten(foto, raumtyp, breite, tiefe, art="einrichten"):
    """Nach dem Hochladen: erkannte Möbel nummeriert zeigen (unsichere markiert) und fragen, wo das Fenster ist,
    wenn keins erkannt wurde – bevor das Ergebnis berechnet wird."""
    leer = (gr.update(value=None, visible=False), gr.update(value=None, visible=False),
            gr.update(value="", visible=False), None, FENSTER_FRAGE_AUS)
    if not foto:
        return leer
    try:
        from fengshui.foto import box_schluessel, ist_unsicher, moebel_liste, zeichne_moebel_nummern
        from fengshui.foto3d import hat_fenster, kamera_aus_foto
        v, erk = _vermessung_erk(foto, raumtyp, breite, tiefe, art)
        # nur, was wirklich im Grundriss steht (z. B. nicht die Topfpflanze auf der Fensterbank)
        benutzt = [v.erkennungen[i] for i in v.quelle.values() if i < len(v.erkennungen)]
        liste = moebel_liste(benutzt or erk)
        _, rgb = kamera_aus_foto(foto)
        bild = zeichne_moebel_nummern(rgb, liste, os.path.join(_ordner(), "moebel_nummern.jpg"))   # gleiche Nummern
        ohne_fenster = not hat_fenster(v)
    except Exception:
        traceback.print_exc()
        return leer
    zeilen = []
    for i, e in enumerate(liste, 1):
        vielleicht = ", ".join(_de(t) for t, c in e.alternativen[:2] if c >= 0.05) if ist_unsicher(e) else ""
        zeilen.append([i, _de(e.typ), f"❓ {e.conf:.0%}" if ist_unsicher(e) else f"✓ {e.conf:.0%}", _de(e.typ),
                       vielleicht])
    fenster = (gr.update(visible=True, value="gegenüber") if ohne_fenster else FENSTER_FRAGE_AUS)
    return (gr.update(value=bild, visible=True), gr.update(value=zeilen or None, visible=bool(zeilen)),
            gr.update(value=ausfall_text(v) + moebel_text(liste), visible=True), [box_schluessel(e) for e in liste], fenster)


def _korrekturen(tabelle, schluessel) -> dict:
    """Tabelle aus der App -> {box_schluessel: Typ | "weg"} (nur geänderte Zeilen mit bekanntem Möbel)."""
    from fengshui.foto import korrektur_typ
    if tabelle is None or not schluessel:
        return {}
    zeilen = tabelle.values.tolist() if hasattr(tabelle, "values") else list(tabelle)
    out = {}
    for z, k in zip(zeilen, schluessel):
        if len(z) < 4:
            continue
        neu, alt = korrektur_typ(str(z[3])), korrektur_typ(str(z[1]))
        if neu and neu != alt:
            out[k] = neu
    return out


def _moebel_bedienung():
    """② Prüfen: Foto mit Nummern, Tabelle zum Korrigieren, Frage nach dem Fenster (nur wenn keins erkannt)."""
    from fengshui.foto3d import FENSTER_KEINS, FENSTER_LAGEN
    text = gr.Markdown(visible=False)
    bild = gr.Image(label="Erkannte Möbel – Nummern wie in der Tabelle", interactive=False, visible=False,
                    height=320)
    tabelle = gr.Dataframe(headers=MOEBEL_KOPF, datatype=["number", "str", "str", "str", "str"], interactive=True,
                           visible=False, show_label=False, col_count=(5, "fixed"), wrap=True)
    fenster = gr.Radio(list(FENSTER_LAGEN) + [FENSTER_KEINS], value="gegenüber", visible=False,
                       label="🪟 Ich habe kein Fenster gefunden – wo ist es? (von dir aus gesehen)")
    return text, bild, tabelle, gr.State(None), fenster


# ====================================================================== ❓ Rückfragen (rueckfragen.py)
def rueckfragen_vorbereiten(foto, raumtyp, breite, tiefe, personen, pflanzen, art="einrichten", foto_gegen=None):
    """Nach der Vermessung nur das fragen, was das Foto nicht entscheiden kann: Bettgröße/Kopfende, Tür und Raum
    außerhalb des Bilds (3 eingerichtete Optionen zum Antippen). Dazu die Diagnose: KI-Befund → Code-Ergebnis."""
    weg = gr.update(visible=False)
    leer = (weg, gr.update(visible=False, value="automatisch"), gr.update(visible=False, value="automatisch"),
            weg, gr.update(value=None, visible=False), None, None, "")
    if not foto:
        return leer
    try:
        from fengshui import rueckfragen as rf
        v, _ = _vermessung_erk(foto, raumtyp, breite, tiefe, art, foto_gegen)
        frage = rf.bett_frage(v) if art == "verbessern" else None
        optionen = []
        if rf.scan_flags(v).missing_door or rf.scan_flags(v).partial_view:
            optionen = rf.zimmer_optionen(v, raumtyp, 2 if _ja(personen) else 1, _ja(pflanzen) or None,
                                          ordner=_ordner())
        text = rf.optionen_text(v, optionen)
        diagnose = v.protokoll.text() if v.protokoll else ""
    except Exception:
        traceback.print_exc()
        return leer
    return (gr.update(value=frage or "", visible=bool(frage)),
            gr.update(visible=bool(frage), value="automatisch"), gr.update(visible=bool(frage), value="automatisch"),
            gr.update(value=text, visible=bool(text)),
            gr.update(value=[(o.bild, o.unterschrift) for o in optionen], visible=bool(optionen), selected_index=None),
            [o.wahl for o in optionen], None, diagnose)


def option_gewaehlt(optionen, text, evt: gr.SelectData):
    """Ausgaben: [Option, Text, Tür-Stelle] – die zuletzt gegebene Antwort gilt, ein früherer Tür-Tipp entfällt."""
    if not optionen or evt is None or evt.index is None:
        return gr.update(), gr.update(), gr.update()
    o = optionen[int(evt.index)]
    return o, gr.update(value=(text or "").split("\n\n✔ Gewählt:")[0] + f"\n\n✔ Gewählt: **{o['titel']}** – gilt beim "
                                                                      "nächsten Klick auf den grünen Knopf."), None


def _antworten_uebernehmen(v, option, tuer_stelle, bett_groesse=None, bett_kopf=None):
    """Antworten in die Vermessung schreiben. Eine angetippte Tür ist genauer als eine gewählte Option."""
    from fengshui import rueckfragen as rf
    rf.bett_setzen(v, bett_groesse, bett_kopf)
    if option and not tuer_stelle:
        rf.option_anwenden(v, option)


def _rueckfragen_bedienung(mit_bett: bool):
    """Bett-Frage + Optionen-Galerie: (Text, Größe, Kopfende, Optionen-Text, Galerie, Optionen, Wahl)."""
    from fengshui.rueckfragen import AUTO, KOPF_LAGEN, bettgroessen
    bett_text = gr.Markdown(visible=False)
    with gr.Row(visible=mit_bett):
        groesse = gr.Dropdown([AUTO] + bettgroessen(), value=AUTO, visible=False, label="Matratze (Breite × Länge, cm)")
        kopf = gr.Dropdown([AUTO] + list(KOPF_LAGEN), value=AUTO, visible=False,
                           label="Kopfende – wo? (von dir aus gesehen)")
    opt_text = gr.Markdown(visible=False)
    galerie = gr.Gallery(show_label=False, columns=3, height=260, allow_preview=False, visible=False,
                         object_fit="contain")
    return bett_text, groesse, kopf, opt_text, galerie, gr.State(None), gr.State(None)


# ====================================================================== 📐 Raumform nachfragen
RAUMFORM_TEXT = ("**📐 Wie sieht der Raum wirklich aus?** Das Foto zeigt nicht alle Ecken (gestrichelt = nicht "
                 "gesehen). Tippe die passende Form an – sonst gilt die erste.")


def raumform_vorbereiten(foto, raumtyp, breite, tiefe, foto_gegen):
    """Nach dem Hochladen (und der Vermessung): Formen zur Auswahl zeigen, bevor eingerichtet wird."""
    leer = (gr.update(value=None, visible=False), gr.update(value="", visible=False), None, None)
    if not foto:
        return leer
    try:
        from fengshui.raumform_wahl import unsicher, vorschauen
        v, _ = _vermessung_erk(foto, raumtyp, breite, tiefe, "einrichten", foto_gegen)
        bilder = vorschauen(v, _ordner())
    except Exception:
        traceback.print_exc()
        return leer
    text = RAUMFORM_TEXT + "".join(f"\n\n⚠ {g}" for g in unsicher(v)) + f"\n\n✔ Gewählt: {bilder[0][1]}"
    return (gr.update(value=[(b, t) for b, t, _ in bilder], visible=True, selected_index=0),
            gr.update(value=text, visible=True), [o for _, _, o in bilder], bilder[0][2])


def raumform_gewaehlt(optionen, text, evt: gr.SelectData):
    if not optionen or evt is None or evt.index is None:
        return gr.update(), gr.update()
    o = optionen[int(evt.index)]
    basis = (text or "").split("\n\n✔ Gewählt:")[0]
    return o, gr.update(value=basis + f"\n\n✔ Gewählt: {o['titel']}")


# ====================================================================== 🪄 Zimmer verbessern
def verbessern_ui(foto, raumtyp, paar, breite, tiefe=0, tuer_stelle=None, umstellen="gross",
                  moebel_tabelle=None, moebel_schluessel=None, blickrichtung=None, fenster_lage=None, pflanzen=None,
                  bett_groesse=None, bett_kopf=None, option=None, korrektur=None, fortschritt=gr.Progress()):
    if not foto:
        raise gr.Error("Bitte zuerst ein Foto hochladen.")
    from fengshui.foto_korrektur import foto_korrigieren
    ordner = _ordner()
    try:
        fortschritt(0.05, desc="Erkenne Möbel und vermesse das Zimmer (beim ersten Mal: Modelle laden) …")
        vermessung = _vermessung_erk(foto, raumtyp, breite, tiefe, "verbessern",
                                     korrekturen=_korrekturen(moebel_tabelle, moebel_schluessel))
        himmelsrichtung_setzen(vermessung[0], foto, blickrichtung)
        _fenster_setzen(vermessung[0], fenster_lage)
        # Reihenfolge wichtig: Handkorrekturen gelten im gemessenen Grundriss – die Antworten können den Raum vergrößern
        from fengshui.grundriss_korrektur import anwenden as korrektur_anwenden
        korrektur_anwenden(vermessung[0], korrektur)      # von Hand gedrehte, verschobene, eingezeichnete Möbel
        _antworten_uebernehmen(vermessung[0], option, tuer_stelle, bett_groesse, bett_kopf)
        fortschritt(0.4, desc="Suche eine bessere Anordnung …")
        r = foto_korrigieren(foto, raumtyp, ausgabe_ordner=ordner,
                             bewohner=Bewohner(paar=_ja(paar), pflanzen_sind_freunde=_ja(pflanzen)),
                             gewichte=Personalisierung().gewichte, bekannte_breite=breite or None,
                             bekannte_tiefe=tiefe or None, foto_von_tuer=True, tuer="frage",
                             vermessung=vermessung, tuer_stelle=tuer_stelle or None, zeigen=False,
                             umstellen=umstellen or "gross")
    except Exception as fehler:
        raise _fehler(fehler) from fehler
    vorher, nachher = r["vorher"].score, r["nachher"].score
    if r["legende"]:
        was = "\n".join(f"- {z}" for z in r["legende"])
    elif vorher < 70:
        was = "Keine bessere Anordnung gefunden – schau dir die Hinweise in der Analyse unten an."
    else:
        was = "Keine Änderung nötig – dein Zimmer passt schon gut."
    kopf = f"### {RAUM_NAMEN.get(r['raumtyp'], r['raumtyp'])} – Score **{vorher:.0f}** → **{nachher:.0f}**/100\n" + was
    from fengshui.einrichten import platz_hinweise
    eng = platz_hinweise(r["layout_neu"])
    if eng:
        kopf += "\n\n**📏 Wenig Platz**\n" + "\n".join(f"- {h}" for h in eng)
    unsicher = not tuer_stelle and not option and tuer_unsicher(r["vermessung"])
    if unsicher:
        kopf = ("> ⚠ **Die Tür ist nur geschätzt** – tippe links im Foto oder im Grundriss auf die Tür und klick "
                "nochmal.\n\n" + tuer_frage_text(r["vermessung"]) + "\n\n---\n" + kopf)
    d = r["dateien"]
    return (r["korrigiert"], r["erklaerung"], d["vorher_nachher"], kopf, r["analyse"].text(),
            [d[k] for k in ("ansicht_3d", "korrigiert", "aenderungen", "vorher_nachher", "erkennung", "erkennungen",
                            "grundriss_code", "diagnose") if os.path.exists(d.get(k, ""))],
            _ansicht_3d(d.get("ansicht_3d")), gr.update(elem_classes=["frage"] if unsicher else []))


# ====================================================================== Seite
CSS = """
.gradio-container {max-width: 1250px !important; margin: 0 auto;}
#tuer-einrichten.frage, #tuer-verbessern.frage {outline: 3px solid #e9a23b; border-radius: 10px;
  box-shadow: 0 0 0 6px rgba(233,162,59,.18);}
#kopf h1 {margin-bottom: 0;}
#kopf p {opacity: .8;}
.fsl {border-radius: 14px; overflow: hidden;}
.fsl a.knopf, .fsl a.knopf:visited {color: #fff !important; text-decoration: none !important;}
.fsl .mehr a {margin: 0 2px;}
#knopf-los {font-size: 17px;}
.diagnose textarea {font-family: ui-monospace, Menlo, monospace; font-size: 12.5px;}
.fs-legende {display: flex; flex-wrap: wrap; gap: 3px 14px; font-size: 12.5px; color: #5b5348; line-height: 1.6;}
.fs-legende span {white-space: nowrap;}
.fs-legende i {display: inline-block; width: 18px; height: 6px; border-radius: 2px; margin-right: 5px;
  vertical-align: middle;}
.fs-legende i.gestrichelt {height: 0; border-top: 6px dashed #e67e22; border-radius: 0;}
.fs-legende i.moebel {height: 9px; background: #dcd3c4; border: 1px solid #a99c86; border-top: 4px solid #6e5f49;}
.fs-legende i.moebel.blau {background: #c9d6ea; border: 2px solid #1f6feb;}
.fs-legende i.moebel.hand {border: 1px dashed #7a6f5d; border-top: 4px solid #6e5f49;}
.fs-legende i.faecher {width: 16px; height: 12px; background: rgba(255, 213, 79, .55);
  clip-path: polygon(0 50%, 100% 0, 100% 100%); margin-left: -3px;}
.fs-legende b.kamera {color: #333; margin-right: 2px;}
.fs-legende b {color: #8a7d68;}
"""


THEMA = gr.themes.Soft(primary_hue="emerald", neutral_hue="stone",
                       font=["-apple-system", "BlinkMacSystemFont", "Segoe UI", "Helvetica", "Arial", "sans-serif"])


SCHRITT = "### {}"
DIAGNOSE_TITEL = "🔎 Diagnose: Was hat die KI gesehen – und was hat der Code daraus gemacht?"
LEER_ERGEBNIS = ("### Ergebnis\nLade links ein Foto hoch. Ich zeige dir dann hier, was ich erkannt habe – du "
                 "prüfst es kurz, und mit dem grünen Knopf kommt das Ergebnis.")
def _analyse_laeuft_text() -> str:
    from fengshui import tempo
    return ("### ② Prüfen\n⏳ Ich schaue mir das Foto an (Möbel, Wände, Fenster) – " + tempo.wert("dauer") + " …\n\n"
            + tempo.beschreibung())


BEREIT = ("### Ergebnis\nWenn die Liste oben stimmt (oder korrigiert ist): links auf den grünen Knopf ✨. "
          "Die Berechnung dauert etwa eine Minute.")


def _status_laeuft(foto):
    return gr.update(value=_analyse_laeuft_text() if foto else LEER_ERGEBNIS, visible=True)


def _status_bereit(foto):
    return BEREIT if foto else LEER_ERGEBNIS


def _sichtbar_machen(fn, anzahl_bilder: int):
    """Ergebnis-Bilder sind leer versteckt (keine großen grauen Kästen vor dem Ergebnis) und erscheinen mit Inhalt."""
    import functools

    @functools.wraps(fn)
    def huelle(*args, **kwargs):
        erg = list(fn(*args, **kwargs))
        for i in range(anzahl_bilder):
            erg[i] = gr.update(value=erg[i], visible=erg[i] is not None)
        return tuple(erg)
    return huelle


def seite() -> gr.Blocks:
    with gr.Blocks(title="Feng-Shui-Zimmerplaner") as app:
        gr.Markdown("# 🌿 Feng-Shui-Zimmerplaner\n**① Foto hochladen → ② prüfen, was erkannt wurde → ③ Wünsche "
                    "wählen → Knopf.** Die Möbel werden nach den Regeln der Form-Schule gestellt – mit Begründung.",
                    elem_id="kopf")

        with gr.Tab("🪄 Zimmer verbessern (mit Möbeln)"):
            with gr.Row():
                with gr.Column(scale=1, min_width=330):
                    gr.Markdown(SCHRITT.format("① Foto"))
                    foto2 = gr.Image(type="filepath", label="Foto deines eingerichteten Zimmers", height=280,
                                     sources=["upload", "clipboard"])
                    gr.Markdown("<small>📸 Aus einer Ecke, quer, Boden und zwei Wände im Bild.</small>")
                    tuer_teile2 = _tuer_bedienung("verbessern")
                    gr.Markdown(SCHRITT.format("③ Deine Wünsche"))
                    umstellen2 = gr.Radio([("Komplett neu ordnen", "gross"), ("Nur wenig verschieben", "wenig")],
                                          value="gross", label="Wie viel darf umgestellt werden?")
                    paar2 = gr.Radio(PERSONEN_AUSWAHL, value="1", label="Wie viele schlafen im Bett?")
                    pflanzen2 = gr.Radio(PFLANZEN_AUSWAHL, value="nein", label="Pflanzen im Schlafzimmer?",
                                         info="Laut Buch nur, wenn sie dir Ruhe geben")
                    with gr.Accordion("⚙️ Genauer machen (optional)", open=False):
                        raum2 = gr.Dropdown([("automatisch erkennen", "auto")] + RAUM_AUSWAHL, value="auto",
                                            label="Raumtyp")
                        with gr.Row():
                            breite2 = gr.Number(label="Breite (m)", value=0, minimum=0, maximum=12,
                                                info="links → rechts im Foto, 0 = schätzen")
                            tiefe2 = gr.Number(label="Tiefe (m)", value=0, minimum=0, maximum=12,
                                               info="von dir bis zur Wand, 0 = schätzen")
                        richtung2 = _richtung_auswahl()
                    los2 = gr.Button("✨ Zimmer verbessern", variant="primary", size="lg")
                with gr.Column(scale=2):
                    pruef2, moebel_bild2, moebel_tab2, moebel_keys2, fenster2 = _moebel_bedienung()
                    (bett_text2, bett_gr2, bett_kopf2, opt_text2, opt_galerie2, optionen2,
                     option2) = _rueckfragen_bedienung(True)
                    kopf2 = gr.Markdown(LEER_ERGEBNIS)
                    with gr.Row():
                        korrigiert = gr.Image(label="Nachher: Möbel an der neuen Stelle", interactive=False,
                                              height=330, visible=False)
                        aenderungen = gr.Image(label="Was sich ändert: rot = jetzt, grün = neu", interactive=False,
                                               height=330, visible=False)
            ansicht3d2 = gr.HTML()
            vergleich = gr.Image(label="Vorher / Nachher mit Begründungen", interactive=False, visible=False)
            with gr.Accordion("📖 Ausführliche Analyse (laut Buch)", open=False):
                analyse = gr.Textbox(show_label=False, lines=18, interactive=False)
            with gr.Accordion(DIAGNOSE_TITEL, open=False):
                diagnose2 = gr.Textbox(show_label=False, lines=24, interactive=False, elem_classes=["diagnose"])
            dateien2 = gr.File(label="Herunterladen", file_count="multiple")
            plan2, tuer_stelle2 = tuer_teile2[3], tuer_teile2[5]
            foto2.change(_status_laeuft, [foto2], [pruef2])
            for ereignis2 in _tuer_verdrahten("verbessern", foto2, raum2, breite2, tiefe2, *tuer_teile2,
                                                moebelliste=(moebel_tab2, moebel_keys2)):
                ereignis2.then(lambda f, r, b, t: moebel_vorbereiten(f, r, b, t, "verbessern"),
                               [foto2, raum2, breite2, tiefe2],
                               [moebel_bild2, moebel_tab2, pruef2, moebel_keys2, fenster2]
                               ).then(lambda f, r, b, t, pa, pf: rueckfragen_vorbereiten(f, r, b, t, pa, pf, "verbessern"),
                                      [foto2, raum2, breite2, tiefe2, paar2, pflanzen2],
                                      [bett_text2, bett_gr2, bett_kopf2, opt_text2, opt_galerie2, optionen2, option2,
                                       diagnose2]
                                      ).then(_status_bereit, [foto2], [kopf2])
            opt_galerie2.select(option_gewaehlt, [optionen2, opt_text2], [option2, opt_text2, tuer_stelle2])
            los2.click(_sichtbar_machen(verbessern_ui, 3), [foto2, raum2, paar2, breite2, tiefe2, tuer_stelle2, umstellen2,
                                                            moebel_tab2, moebel_keys2, richtung2, fenster2, pflanzen2,
                                                            bett_gr2, bett_kopf2, option2, tuer_teile2[14]],
                       [korrigiert, aenderungen, vergleich, kopf2, analyse, dateien2, ansicht3d2, plan2])

        with gr.Tab("🛋 Leeres Zimmer einrichten"):
            with gr.Row():
                with gr.Column(scale=1, min_width=330):
                    gr.Markdown(SCHRITT.format("① Foto"))
                    foto = gr.Image(type="filepath", label="Foto des leeren Zimmers", height=280,
                                    sources=["upload", "clipboard"])
                    gr.Markdown("<small>📸 Aus einer Ecke, quer, Weitwinkel 0,5×, Boden und zwei Wände im Bild – "
                                "am besten auch die Tür.</small>")
                    tuer_teile = _tuer_bedienung("einrichten")
                    form_text = gr.Markdown("", visible=False)
                    form_galerie = gr.Gallery(label="Raumform", show_label=False, columns=3, height=200,
                                              allow_preview=False, visible=False, elem_id="raumform")
                    form_optionen, form_wahl = gr.State(None), gr.State(None)
                    gr.Markdown(SCHRITT.format("③ Deine Wünsche"))
                    raum = gr.Dropdown(RAUM_AUSWAHL, value="schlafzimmer", label="Was soll es werden?")
                    stil = gr.Radio(STIL_AUSWAHL, value="natur", label="Stil")
                    budget = gr.Radio(BUDGET_AUSWAHL, value="mittel", label="Budget")
                    paar = gr.Radio(PERSONEN_AUSWAHL, value="1", label="Wie viele schlafen im Bett?")
                    pflanzen = gr.Radio(PFLANZEN_AUSWAHL, value="nein", label="Pflanzen im Schlafzimmer?",
                                        info="Laut Buch nur, wenn sie dir Ruhe geben")
                    with gr.Accordion("⚙️ Genauer machen (optional)", open=False):
                        with gr.Row():
                            breite = gr.Number(label="Breite (m)", value=0, minimum=0, maximum=12,
                                               info="links → rechts im Foto, 0 = schätzen")
                            tiefe = gr.Number(label="Tiefe (m)", value=0, minimum=0, maximum=12,
                                              info="von dir bis zur Wand, 0 = schätzen")
                        richtung = _richtung_auswahl()
                        foto_gegen = gr.Image(type="filepath", label="📷 Zweites Foto aus der Ecke gegenüber",
                                              height=180, sources=["upload", "clipboard"])
                        gr.Markdown("<small>Stell dich in die Ecke gegenüber und fotografiere zurück: Dann sieht die "
                                    "App auch die Wand hinter dir (meist mit der Tür), die Maße werden genauer."
                                    "</small>")
                    los = gr.Button("✨ Zimmer einrichten", variant="primary", size="lg", elem_id="knopf-los")
                    demo = gr.Button("Kein Foto? Demo-Zimmer ausprobieren", size="sm")
                with gr.Column(scale=2):
                    moebel_text, moebel_bild, moebel_tab, moebel_keys, fenster1 = _moebel_bedienung()
                    (bett_text1, bett_gr1, bett_kopf1, opt_text1, opt_galerie1, optionen1,
                     option1) = _rueckfragen_bedienung(False)
                    kopf = gr.Markdown(LEER_ERGEBNIS)
                    with gr.Row():
                        vorher_bild = gr.Image(label="Vorher", interactive=False, height=330, visible=False)
                        nachher_bild = gr.Image(label="Nachher – Nummern = Einkaufsliste", interactive=False,
                                                height=330, visible=False)
                    grundriss = gr.Image(label="Grundriss", interactive=False, height=420, visible=False)
            ansicht3d = gr.HTML()
            liste = gr.HTML()
            dateien = gr.File(label="Herunterladen (die HTML-Datei kann man auch verschicken)",
                              file_count="multiple")
            with gr.Accordion(DIAGNOSE_TITEL, open=False):
                diagnose1 = gr.Textbox(show_label=False, lines=24, interactive=False, elem_classes=["diagnose"])
            plan, tuer_stelle = tuer_teile[3], tuer_teile[5]
            foto.change(_status_laeuft, [foto], [moebel_text])
            for ereignis in _tuer_verdrahten("einrichten", foto, raum, breite, tiefe, *tuer_teile,
                                             foto_gegen=foto_gegen, moebelliste=(moebel_tab, moebel_keys)):
                ereignis.then(raumform_vorbereiten, [foto, raum, breite, tiefe, foto_gegen],
                              [form_galerie, form_text, form_optionen, form_wahl])
                ereignis.then(moebel_vorbereiten, [foto, raum, breite, tiefe],
                              [moebel_bild, moebel_tab, moebel_text, moebel_keys, fenster1]
                              ).then(lambda f, r, b, t, pa, pf, g: rueckfragen_vorbereiten(f, r, b, t, pa, pf,
                                                                                           "einrichten", g),
                                     [foto, raum, breite, tiefe, paar, pflanzen, foto_gegen],
                                     [bett_text1, bett_gr1, bett_kopf1, opt_text1, opt_galerie1, optionen1, option1,
                                      diagnose1]
                                     ).then(_status_bereit, [foto], [kopf])
            opt_galerie1.select(option_gewaehlt, [optionen1, opt_text1], [option1, opt_text1, tuer_stelle])
            form_galerie.select(raumform_gewaehlt, [form_optionen, form_text], [form_wahl, form_text])
            aus = [vorher_bild, nachher_bild, grundriss, kopf, liste, dateien, plan, ansicht3d]
            los.click(_sichtbar_machen(einrichten_ui, 3), [foto, raum, stil, budget, paar, pflanzen, breite, tiefe,
                                                           tuer_stelle, foto_gegen, form_wahl, moebel_tab, moebel_keys,
                                                           richtung, fenster1, option1, tuer_teile[14]], aus)
            demo.click(_sichtbar_machen(demo_ui, 3), [raum, stil, budget, paar, pflanzen], aus)

        gr.Markdown("<small>Feng Shui ist ein Gestaltungs-Regelwerk, keine wissenschaftlich belegte Wirkung. "
                    "Maße aus Fotos sind auf etwa ±10–20 cm genau – vor dem Kauf nachmessen. "
                    "Preise sind grobe Richtpreise.</small>")
    return app


if __name__ == "__main__":
    os.makedirs(AUSGANG, exist_ok=True)
    from fengshui import tempo
    print(tempo.beschreibung(), flush=True)
    seite().queue().launch(inbrowser=True, share=TEILEN, allowed_paths=[AUSGANG],
                           theme=THEMA, css=CSS)
