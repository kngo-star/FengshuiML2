"""3D-Ansicht (viewer3d): Daten, Seite, Einbindung in „Zimmer verbessern“."""
import json
import os
import re
import shutil
import subprocess
import tempfile

from fengshui.modell import Bewohner, Layout, Moebel, Oeffnung, Raum
from fengshui.viewer3d import (THREE_CDN, als_iframe, bewegte_moebel, kamera_aus_vermessung, szene_daten,
                               viewer_html, viewer_speichern)


def _raum():
    return Raum("Studio", 4.1, 3.4, raumtyp="studio", hoehe=2.4, oeffnungen=[
        Oeffnung("balkontuer", "oben", 2.4, 1.7, bruestung=0.0, hoehe=2.2), Oeffnung("tuer", "unten", 3.2, 0.9)])


def _paar():
    heute = Layout(_raum(), [Moebel("bett", 1.4, 2.0, 0.5, "Bett", x=3.4, y=1.3, rot=0),
                             Moebel("sofa", 1.6, 0.85, 0.8, "Sofa", x=0.95, y=2.97, rot=180),
                             Moebel("pflanze", 0.5, 0.5, 1.3, "Pflanze", x=2.15, y=3.1, rund=True)], Bewohner())
    neu = heute.kopie()
    neu.moebel = [m.kopie() for m in heute.moebel]
    neu.nach_name("Bett").x, neu.nach_name("Bett").y, neu.nach_name("Bett").rot = 0.75, 2.4, 180
    neu.nach_name("Sofa").x, neu.nach_name("Sofa").y, neu.nach_name("Sofa").rot = 1.7, 0.43, 0
    return heute, neu


def _daten_aus_seite(seite: str) -> dict:
    m = re.search(r'<script type="application/json" id="daten">(.*?)</script>', seite, re.S)
    assert m, "Daten-Block fehlt"
    return json.loads(m.group(1))


def test_seite_enthaelt_raum_moebel_und_schritte():
    heute, neu = _paar()

    class A:                                         # wie optimierer.Aenderung
        def __init__(self, name, text): self.name, self._t = name, text
        def text(self): return self._t
    seite = viewer_html(heute, neu, titel="Test", score_heute=21, score_vorschlag=50,
                        aenderungen=[A("Sofa", "Sofa nach vorne"), A("Bett", "Bett nach hinten links")],
                        kamera={"x": 3.2, "y": -0.6, "h": 1.7, "bx": -0.3, "by": 1.0})
    assert seite.startswith("<!DOCTYPE html>") and THREE_CDN + "build/three.module.js" in seite
    d = _daten_aus_seite(seite)
    assert d["heute"]["raum"]["breite"] == 4.1 and d["heute"]["raum"]["tiefe"] == 3.4
    assert {o["typ"] for o in d["heute"]["raum"]["oeffnungen"]} == {"balkontuer", "tuer"}
    assert len(d["heute"]["moebel"]) == len(d["vorschlag"]["moebel"]) == 3
    # Reihenfolge wie in den Änderungen des Optimierers, unbewegte Pflanze fehlt
    assert [s["name"] for s in d["schritte"]] == ["Sofa", "Bett"]
    assert d["schritte"][1]["text"] == "Bett nach hinten links"
    assert d["score_heute"] == 21 and d["score_vorschlag"] == 50 and d["kamera"]["h"] == 1.7


def test_ohne_vorschlag_und_ohne_aenderungen():
    heute, neu = _paar()
    d = _daten_aus_seite(viewer_html(heute))
    assert d["vorschlag"] is None and d["schritte"] == []
    d = szene_daten(heute, neu)                       # ohne Texte: Standardtext, größter Weg zuerst
    assert [s["name"] for s in d["schritte"]] == bewegte_moebel(heute, neu) == ["Bett", "Sofa"]
    assert d["schritte"][0]["text"] == "Bett umstellen"


def test_neue_moebel_und_doppelte_namen():
    """Leeres Zimmer → eingerichtet: alles ist „neu dazu“; zwei gleichnamige Stühle bleiben unterscheidbar."""
    leer = Layout(_raum(), [], Bewohner())
    voll = Layout(_raum(), [Moebel("stuhl", 0.45, 0.45, 0.9, "Stuhl", x=1, y=1),
                            Moebel("stuhl", 0.45, 0.45, 0.9, "Stuhl", x=2, y=1)], Bewohner())
    d = szene_daten(leer, voll)
    assert [m["name"] for m in d["vorschlag"]["moebel"]] == ["Stuhl", "Stuhl 2"]
    assert all(s.get("neu") for s in d["schritte"]) and len(d["schritte"]) == 2
    assert [m.name for m in voll.moebel] == ["Stuhl", "Stuhl"], "das Original-Layout bleibt unverändert"


def test_kein_skript_ausbruch_durch_namen():
    heute, _ = _paar()
    heute.moebel[0].name = "</script><b>Bett"
    seite = viewer_html(heute)
    assert seite.count("</script>") == 3              # importmap, Daten, Modul – kein vorzeitiges Ende
    assert _daten_aus_seite(seite)["heute"]["moebel"][0]["name"] == "</script><b>Bett"


def test_iframe_zum_einbetten():
    heute, neu = _paar()
    f = als_iframe(viewer_html(heute, neu), 500)
    assert f.startswith("<iframe srcdoc=") and "height:500px" in f and "<script" not in f   # alles maskiert


def test_kamera_aus_vermessung():
    from fengshui.demo_zimmer import demo_vermessung
    _, v, _ = demo_vermessung("schlafzimmer")
    k = kamera_aus_vermessung(v)
    assert k is not None and 0.9 <= k["h"] <= 2.2 and abs(k["bx"]) + abs(k["by"]) > 0.5
    assert kamera_aus_vermessung(object()) is None


def test_modul_skript_ist_gueltiges_javascript():
    """Syntax des eingebetteten JavaScript prüfen (nur wenn Node.js installiert ist)."""
    node = shutil.which("node")
    if not node:
        return
    heute, neu = _paar()
    skript = re.search(r'<script type="module">(.*?)</script>', viewer_html(heute, neu), re.S).group(1)
    with tempfile.TemporaryDirectory() as ordner:
        pfad = os.path.join(ordner, "viewer.mjs")
        with open(pfad, "w", encoding="utf-8") as f:
            f.write(skript)
        r = subprocess.run([node, "--check", pfad], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_zimmer_verbessern_schreibt_3d_ansicht():
    from PIL import Image
    from fengshui.demo_zimmer import demo_vermessung
    from fengshui.foto_korrektur import foto_korrigieren
    rgb, v, _ = demo_vermessung("schlafzimmer")
    v.layout.moebel.append(Moebel("bett", 1.6, 2.0, 0.5, "Bett", x=1.5, y=1.5, rot=0))
    with tempfile.TemporaryDirectory() as ordner:
        pfad = os.path.join(ordner, "demo.jpg")
        Image.fromarray(rgb).save(pfad)
        r = foto_korrigieren(pfad, "schlafzimmer", ausgabe_ordner=ordner, vermessung=(v, []), zeigen=False)
        datei = r["dateien"]["ansicht_3d"]
        assert datei.endswith("demo_3d.html") and os.path.exists(datei)
        d = _daten_aus_seite(open(datei, encoding="utf-8").read())
    assert d["kamera"] is not None, "Ansicht „Wie im Foto“ braucht den Kamerastandort"
    assert any(m["typ"] == "bett" for m in d["vorschlag"]["moebel"])
    assert d["score_heute"] == round(r["vorher"].score) and d["score_vorschlag"] == round(r["nachher"].score)


def test_speichern(tmp=None):
    heute, neu = _paar()
    with tempfile.TemporaryDirectory() as ordner:
        p = viewer_speichern(os.path.join(ordner, "x.html"), heute, neu, three_url="/lokal/three")
        seite = open(p, encoding="utf-8").read()
    assert '"three": "/lokal/three/build/three.module.js"' in seite
    assert '"three/addons/": "/lokal/three/examples/jsm/"' in seite


def test_ansicht_erholt_sich_wenn_die_grafikkarte_wegbricht():
    """„Zimmer verbessern“ rechnet nach dem Anzeigen noch das Foto (LaMa) auf derselben Grafikkarte. Nahm der Browser der Seite dabei die
    Zeichenfläche weg, blieben nur Namen auf weißem Grund. Im Browser nachgestellt; hier: die Teile, die es dafür braucht, sind da."""
    heute, neu = _paar()
    skript = re.search(r'<script type="module">(.*?)</script>', viewer_html(heute, neu), re.S).group(1)
    assert "'webglcontextlost'" in skript and "'webglcontextrestored'" in skript
    assert skript.count("new THREE.WebGLRenderer(") == 1 and "neueZeichenflaeche(); groesse();" in skript, "neue Zeichenfläche anlegen"
    assert "new OrbitControls(kamera, buehne)" in skript, "Drehen hängt nicht an einem canvas, der ersetzt wird"
    assert "CanvasTexture" not in skript, "Inhalt eines canvas geht bei einem Absturz verloren (schwarzer Boden)"
    assert "if (jetzt > wachBis || weg()) return;" in skript, "in Ruhe nicht zeichnen: schont die Grafikkarte"
