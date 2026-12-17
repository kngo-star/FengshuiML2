"""Ablauf in der App: Bilderkennung nur einmal je Foto, danach nur vermessen + anordnen; Auswertung, Grundriss und 3D nennen
dieselben Möbel und Maße; die Seite hat drei Bereiche, Seltenes steckt unter „Erweiterte Einstellungen“."""
import inspect
import os
import re

import numpy as np
import pytest
from PIL import Image

from fengshui import foto, foto3d, segment
from fengshui.demo_zimmer import demo_vermessung
from fengshui.foto import Erkennung
from fengshui.foto_korrektur import anordnen, ansichten_speichern, nummern
from fengshui.kurzbericht import einzelheiten, grundlage, umstellen, verbessern_text
from fengshui.modell import Moebel, Oeffnung
from fengshui.viewer3d import szene_daten
from tests.gradio_ersatz import app_ohne_gradio


# ------------------------------------------------------------------------------------------ Modelle zählen statt rechnen
@pytest.fixture
def modelle(monkeypatch):
    """Ersatz für YOLOE, SegFormer und die Tiefe: ein leeres Demo-Zimmer (echte Geometrie) und ein Zähler."""
    rgb, v, _ = demo_vermessung()
    zahl = {"yolo": 0, "seg": 0, "tiefe": 0}

    def erkenne(*a, **k):
        zahl["yolo"] += 1
        return [Erkennung("bett", "bed", 0.9, (300, 500, 800, 850))], (rgb.shape[1], rgb.shape[0])

    def segmentiere(bild, *a, **k):
        zahl["seg"] += 1
        return None if k.get("aus") else np.zeros(bild.shape[:2], np.uint8)

    def tiefe(bild, *a, kam=None, **k):
        zahl["tiefe"] += 1
        return np.array(v.tiefe, np.float32)
    monkeypatch.setattr(foto, "erkenne", erkenne)
    monkeypatch.setattr(foto, "aufgeraeumt_erkennen", lambda *a, **k: [])
    monkeypatch.setattr(foto, "modell_status", lambda *a, **k: "ok")
    monkeypatch.setattr(segment, "segmentiere", segmentiere)
    monkeypatch.setattr(foto3d, "schaetze_tiefe", tiefe)
    foto3d._KI.clear()
    yield zahl, rgb, v
    foto3d._KI.clear()


def _datei(ordner, rgb, name="zimmer.png"):
    pfad = os.path.join(str(ordner), name)
    Image.fromarray(rgb).save(pfad)
    return pfad


def test_bilderkennung_laeuft_nur_einmal_je_foto(modelle, tmp_path):
    zahl, rgb, v = modelle
    pfad = _datei(tmp_path, rgb)
    grad = float(np.degrees(2 * np.arctan(max(rgb.shape[:2]) / 2 / v.kamera.fx)))
    assert not foto3d.ki_bekannt(pfad)
    a, _, _ = foto3d.zimmer_aus_foto(pfad, "schlafzimmer", fov_grad=grad, foto_von_tuer=True)
    for kw in (dict(raumtyp="buero"), dict(raumtyp="schlafzimmer", bekannte_breite=3.5), dict(raumtyp="auto", bekannte_tiefe=4.0),
               dict(raumtyp="schlafzimmer", korrekturen={"gibtesnicht": "weg"})):
        foto3d.zimmer_aus_foto(pfad, fov_grad=grad, foto_von_tuer=True, **kw)
    assert zahl == {"yolo": 1, "seg": 1, "tiefe": 1}, "Raumtyp, Maße und Korrekturen brauchen keine Modelle"
    b, _, _ = foto3d.zimmer_aus_foto(pfad, "schlafzimmer", fov_grad=grad, foto_von_tuer=True)
    assert (a.layout.raum.breite, a.layout.raum.tiefe) == (b.layout.raum.breite, b.layout.raum.tiefe), "gleiches Ergebnis aus dem Speicher"
    assert "Zwischenspeicher" in b.protokoll.modelle and "Zwischenspeicher" not in a.protokoll.modelle


def test_anderes_foto_gleicher_name_wird_neu_analysiert(modelle, tmp_path):
    zahl, rgb, _ = modelle
    pfad = _datei(tmp_path, rgb)
    foto3d.zimmer_aus_foto(pfad, "schlafzimmer", fov_grad=70)
    _datei(tmp_path, np.roll(rgb, 7, axis=1))                                   # überschrieben: gleicher Pfad, anderer Inhalt
    assert not foto3d.ki_bekannt(pfad)
    foto3d.zimmer_aus_foto(pfad, "schlafzimmer", fov_grad=70)
    assert zahl["yolo"] == 2
    kopie = _datei(tmp_path, np.roll(rgb, 7, axis=1), "kopie.png")              # andere Datei, gleicher Inhalt
    foto3d.zimmer_aus_foto(kopie, "schlafzimmer", fov_grad=70)
    assert zahl["yolo"] == 2


def test_ausfall_wird_nicht_gemerkt_und_speicher_bleibt_klein(modelle, tmp_path, monkeypatch):
    zahl, rgb, _ = modelle
    pfad = _datei(tmp_path, rgb)
    echt = segment.segmentiere
    monkeypatch.setattr(segment, "segmentiere", lambda *a, **k: None)           # SegFormer nicht ladbar (kein Internet)
    foto3d.zimmer_aus_foto(pfad, "schlafzimmer", fov_grad=70)
    assert not foto3d.ki_bekannt(pfad) and len(foto3d._KI) == 0
    monkeypatch.setattr(segment, "segmentiere", echt)
    for i in range(foto3d.KI_SPEICHER + 2):
        foto3d.zimmer_aus_foto(_datei(tmp_path, np.roll(rgb, i + 1, axis=1), f"f{i}.png"), "schlafzimmer", fov_grad=70)
    assert len(foto3d._KI) == foto3d.KI_SPEICHER


# ------------------------------------------------------------------------------------------ Text = Grundriss = 3D
@pytest.fixture(scope="module")
def ergebnis():
    """Erfundenes schmales Zimmer mit Möbeln: anordnen() wie in der App, ohne Foto-Modelle."""
    _, v, _ = demo_vermessung()
    v.layout.raum.oeffnungen = [o for o in v.layout.raum.oeffnungen if o.typ != "tuer"] + [Oeffnung("tuer", "rechts", 0.5, 0.9)]
    v.layout.moebel = [Moebel("bett", 1.4, 2.0, 0.5, "Bett", 1.9, 2.2, 90), Moebel("schreibtisch", 1.2, 0.6, 0.74, "Schreibtisch", 0.3, 0.9, 270),
                       Moebel("schrank", 1.5, 0.6, 2.0, "Schrank", 1.1, 4.1, 180), Moebel("nachttisch", 0.45, 0.4, 0.45, "Nachttisch", 1.1, 3.2, 90)]
    v.layout.moebel[1].unsicher = ("breite",)
    return anordnen(v, [], tuer_geschaetzt=True)


def test_text_grundriss_und_3d_nennen_dieselben_moebel(ergebnis):
    r = ergebnis
    nr = nummern(r["aenderungen"], r["layout_neu"])
    assert nr and list(nr.values()) == list(range(1, len(nr) + 1))
    text = verbessern_text(r, "Schlafzimmer")
    for name, n in nr.items():
        assert re.search(rf"^{n}\. \*\*{re.escape(name)}\*\*", text, re.M), (n, name)
    szene = szene_daten(r["ist"], r["layout_neu"], aenderungen=[a for a in r["aenderungen"] if a.name in nr])
    assert {s["name"]: s["nr"] for s in szene["schritte"]} == nr, "gleiche Nummern in 3D"
    for m in szene["vorschlag"]["moebel"]:
        if not m["wand"] and not m["decke"]:
            assert f"{m['name']} {m['breite'] * 100:.0f} × {m['tiefe'] * 100:.0f} cm" in text, "gleiche Maße in Text und 3D"


def test_text_trennt_gemessen_geschaetzt_vorgeschlagen(ergebnis):
    text = verbessern_text(ergebnis, "Schlafzimmer")
    zeile = {w: next((z for z in text.splitlines() if z.startswith(f"- **{w}")), "") for w in ("Gemessen", "Geschätzt", "Vorgeschlagen")}
    assert "Bett 140 × 200 cm" in zeile["Gemessen"] and "Bett" not in zeile["Geschätzt"]
    assert "Schreibtisch 120 × 60 cm" in zeile["Geschätzt"] and "Tür" in zeile["Geschätzt"]
    assert "Wände, Türen und Fenster bleiben" in zeile["Vorgeschlagen"]
    v = ergebnis["vermessung"]
    assert any(z.startswith("- **Von dir:**") and "Breite" in z and "Tiefe" in z for z in grundlage(v, 3.8, 4.4))


def test_text_warnt_bei_geschaetzter_tuer_und_zeigt_zahlen(ergebnis):
    text = verbessern_text(ergebnis, "Schlafzimmer")
    assert text.startswith("> ⚠️ **Die Tür ist nur geschätzt**") and "auf die richtige Wand tippen" in text
    assert f"Score {ergebnis['vorher'].score:.0f} → {ergebnis['nachher'].score:.0f} von 100" in text
    assert re.search(r"\| Engster Weg ab der Tür \| .*\d+\+? cm .*\| .*\d+\+? cm .*\| ≥ 60 cm \|", text)
    assert not verbessern_text(dict(ergebnis, tuer_geschaetzt=False), "Schlafzimmer").startswith(">")
    lang = einzelheiten(ergebnis["alltag_vorher"], ergebnis["alltag_nachher"])
    assert all(f"{w.name} – {w.was}" in lang for w in ergebnis["alltag_nachher"].wege + ergebnis["alltag_nachher"].platz)


def test_schritte_nennen_den_gewinn_in_cm(ergebnis):
    for zeile in umstellen(ergebnis["aenderungen"], ergebnis["layout_neu"], ergebnis["alltag_vorher"], ergebnis["alltag_nachher"]):
        assert re.match(r"\d+\. \*\*.+\*\*.*: \d+,\d\d m verschieben", zeile) and " – " in zeile


def test_ansichten_werden_gezeichnet(ergebnis, tmp_path):
    d = ansichten_speichern(ergebnis, "z", str(tmp_path))
    bild = np.asarray(Image.open(d["grundriss"]).convert("RGB"))
    assert bild.shape[0] > 500 and (np.abs(bild.astype(int) - [207, 232, 213]).sum(2) < 12).mean() > 0.05, "Gehfläche ist zu sehen"
    seite = open(d["ansicht_3d"], encoding="utf-8").read()
    assert "Tür nur geschätzt" in seite and "Schreibtisch" in seite


# ------------------------------------------------------------------------------------------ Seite
def _app_quelle(name):
    with app_ohne_gradio() as (app, _):
        return inspect.getsource(getattr(app, name))


def test_drei_bereiche_und_erweitertes_eingeklappt():
    pytest.importorskip("gradio")
    import app
    texte = [str(getattr(b, "value", "")) for b in app.seite().blocks.values()]
    for kopf in ("## 1 · Foto und wichtigste Angaben", "## 2 · Grundriss und 3D", "## 3 · Auswertung"):
        assert texte.count(kopf) == 2, f"{kopf}: in beiden Tabs"
    klappen = [b for b in app.seite().blocks.values() if type(b).__name__ == "Accordion"]
    assert sum(b.label == "Erweiterte Einstellungen" for b in klappen) == 2 and not any(b.open for b in klappen)
    for tab, sichtbar, versteckt in (("_tab_verbessern", ("Raumtyp", "_bett_bedienung", "_masse_felder"), ("umstellen", "pflanzen", "_richtung_auswahl")),
                                     ("_tab_einrichten", ("Was soll es werden?", "_masse_felder"), ("budget", "pflanzen", "_richtung_auswahl"))):
        q = inspect.getsource(getattr(app, tab))
        grenze = q.index('gr.Accordion("Erweiterte Einstellungen"')
        assert all(q.index(s) < grenze for s in sichtbar) and all(q.index(s) > grenze for s in versteckt), tab


def test_aenderung_meldet_sofort_und_rechnet_kein_foto(monkeypatch):
    with app_ohne_gradio() as (app, gr):
        app.seite()
        monkeypatch.setattr(app, "_foto_bekannt", lambda f: True)
        melder = [fn for ereignis, fn, ein, aus, _ in gr.EREIGNISSE if fn is not None and fn.__name__ == "status"]
        texte = {fn("foto.jpg") for fn in melder}
        for was in ("Tür", "Raumtyp", "Bettmaß", "Raumbreite"):
            assert any(f"**{was} geändert**" in t and "nicht neu analysiert" in t for t in texte), was
        assert melder[0](None) == app.STATUS_LEER
        assert app._geaendert("Tür")("foto.jpg", None).get("__type__") == "update", "Zurücksetzen durch die App ist keine Änderung"


def test_neues_foto_versteckt_altes_ergebnis():
    with app_ohne_gradio() as (app, _):
        text, sicht = app._status_laeuft("foto.jpg")
        assert "analysiere" in text and sicht["visible"] is False


def test_zwischenspeicher_gibt_unabhaengige_kopien(monkeypatch, tmp_path):
    """Tür setzen in der einen Kopie darf die nächste nicht verändern – die großen Bilder werden aber geteilt, nicht kopiert."""
    rgb, v, _ = demo_vermessung()
    pfad = _datei(tmp_path, rgb)
    with app_ohne_gradio() as (app, _):
        monkeypatch.setattr(foto3d, "zimmer_aus_foto", lambda *a, **k: (v, [], None))
        a, _ = app._vermessung_erk(pfad, "schlafzimmer", 0)
        a.layout.raum.oeffnungen.clear()
        a.layout.moebel.append(Moebel("bett", 1, 2))
        b, _ = app._vermessung_erk(pfad, "schlafzimmer", 0)
        assert b.layout.raum.oeffnungen and not any(m.typ == "bett" for m in b.layout.moebel)
        assert a.tiefe is b.tiefe


def test_verbessern_und_foto_sind_getrennte_schritte(monkeypatch, tmp_path):
    """Erst Grundriss, 3D und Auswertung; das Foto mit LaMa kommt danach – und fehlt es, bleibt die Auswertung stehen."""
    rgb, v, _ = demo_vermessung()
    v.layout.moebel = [Moebel("bett", 1.4, 2.0, 0.5, "Bett", 1.0, 2.2, 90), Moebel("schreibtisch", 1.2, 0.6, 0.74, "Schreibtisch", 2.2, 0.3, 180)]
    import fengshui.foto_korrektur as fk
    monkeypatch.setattr(fk, "UMSTELLEN", {k: dict(w, iterationen=250) for k, w in fk.UMSTELLEN.items()})
    with app_ohne_gradio() as (app, gr):
        monkeypatch.setattr(app, "AUSGANG", str(tmp_path))
        monkeypatch.setattr(app, "_vermessung_erk", lambda *a, **k: (v, []))
        monkeypatch.setattr(fk, "fotos_speichern", lambda *a, **k: pytest.fail("zu früh"))
        aus = app.verbessern_ui(_datei(tmp_path, rgb), "schlafzimmer", "1", 0)
        assert aus[0].endswith("_plan_vorschlag.png") and "<iframe" in aus[1] and "Bewohner-Check" in aus[2] and aus[6].startswith("✅ Fertig")
        assert aus[10].endswith("_plan_heute.png"), "Heute und Vorschlag als zwei Bilder nebeneinander"
        assert any(p.endswith("_grundriss.png") for p in aus[4]), "zum Herunterladen weiter beide in einem Bild"

        def kaputt(*a, **k):
            raise RuntimeError("LaMa fehlt")
        monkeypatch.setattr(fk, "fotos_speichern", kaputt)
        assert app.foto_ui(aus[8])[:2] == (None, None) and any("LaMa fehlt" in m for m in gr.MELDUNGEN)
        assert app.foto_ui("gibt es nicht")[:2] == (None, None)


def test_einrichten_nummern_und_wandnamen_ueberall_gleich(tmp_path):
    """Einkaufsliste, Grundriss und 3D zählen gleich; Wände heißen wie am Grundriss („links im Bild“), nicht nach Plan-Koordinaten."""
    import json

    from fengshui.einrichten import richte_foto_ein
    from fengshui.kurzbericht import einrichten_text
    rgb, v, _ = demo_vermessung("schlafzimmer")
    r = richte_foto_ein(rgb, v, "schlafzimmer", "natur", "mittel", None, None, str(tmp_path), "z", ausgabe=False)
    e, seite = r["einrichtung"], open(r["dateien"]["3d.html"], encoding="utf-8").read()
    daten = json.loads(re.search(r'id="daten">(.*?)</script>', seite, re.S).group(1))
    in_3d = {s["name"]: s["nr"] for s in daten["schritte"]}
    assert in_3d and all(e.nummern[n] == nr for n, nr in in_3d.items())
    namen = {"links": "links im Bild", "oben": "gegenüber der Kamera", "rechts": "rechts im Bild", "unten": "hinter der Kamera"}
    for text in (r["liste_html"], einrichten_text(e, v, "Schlafzimmer", wandnamen=namen)):
        assert not re.search("Wand „(links|rechts|oben|unten)“", text) and "Wand " in text
