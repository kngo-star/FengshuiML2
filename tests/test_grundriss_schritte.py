"""Grundriss in der App: ↩ Schritt zurück, ⟲ alle Korrekturen zurück, Möbelliste ② im Grundriss – über die echten
Ereignis-Funktionen aus app.py (mit einem kleinen gradio-Ersatz, ohne Server)."""
import copy
import inspect

import numpy as np

from fengshui import grundriss_korrektur as gk
from fengshui.foto import Erkennung, box_schluessel
from fengshui.modell import Moebel
from tests.gradio_ersatz import app_ohne_gradio

_CACHE = {}
# Ausgaben aller Grundriss-Ereignisse (app._plan_ausgabe)
PLAN, INFO, STELLE, TEXT, KORR, AUSWAHL, ECKE, VERLAUF, KNOPF, OBEN, UNTEN = range(11)
BOX_BETT, BOX_STREIFEN = (500, 450, 900, 800), (0, 200, 60, 800)


def _zimmer():
    """Demo-Schlafzimmer (3,77 × 4,34 m, Tür rechts) mit erkanntem Bett und einem Schrank-Streifen am Bildrand."""
    if "v" not in _CACHE:
        from fengshui.demo_zimmer import demo_vermessung
        rgb, v, _ = demo_vermessung("schlafzimmer")
        erk = [Erkennung("bett", "bed", 0.9, BOX_BETT), Erkennung("schrank", "wardrobe", 0.6, BOX_STREIFEN)]
        masken = []
        for e in erk:
            mk = np.zeros(rgb.shape[:2], bool)
            x1, y1, x2, y2 = e.box
            mk[y1:y2, x1:x2] = True
            masken.append(mk)
        v.layout.moebel = [Moebel("bett", 1.4, 2.0, 0.5, "Bett", x=2.0, y=2.5, rot=180),
                           Moebel("schrank", 0.3, 1.4, 2.1, "Schrank", x=0.75, y=3.64, rot=180)]
        v.erkennungen, v.masken, v.quelle = erk, masken, {"Bett": 0, "Schrank": 1}
        _CACHE["v"] = v
    return copy.deepcopy(_CACHE["v"])


class _App:
    """Ein Tab der App mit festem Zustand – wie die gr.State-Werte im Browser."""

    def __init__(self, app, gr, art="verbessern"):
        self.app, self.gr = app, gr
        v = _zimmer()
        app._vermessung_erk = lambda *a, **k: (copy.deepcopy(v), list(v.erkennungen))
        self.f = app._tuer_ereignisse(art)
        self.ein = ["foto.jpg", "auto", 0, 0, None, None, None]
        self.z = dict(zip(("plan", "info", "stelle", "text", "korrektur", "auswahl", "ecke", "verlauf", "knopf",
                           "oben", "unten"), self.f["vorbereiten"]("foto.jpg", "auto", 0, 0, None)))
        self.modus = "tuer"

    def _merken(self, aus):
        if all(isinstance(a, dict) and a.get("__type__") == "update" and len(a) == 1 for a in aus):
            return aus                                    # nichts geändert (gr.update() ohne Werte)
        for n, a in zip(("plan", "info", "stelle", "text", "korrektur", "auswahl", "ecke", "verlauf", "knopf",
                         "oben", "unten"), aus):
            self.z[n] = a
        return aus

    def liste(self, tabelle, schluessel):
        self.ein[5:7] = [tabelle, schluessel]
        z = self.z
        return self._merken(self.f["liste"](*self.ein, z["korrektur"], z["stelle"], z["auswahl"], self.modus,
                                            z["verlauf"]))

    def modus_wechseln(self, modus):
        self.modus = modus
        z = self.z
        aus = self.f["modus"](modus, *self.ein, z["korrektur"], z["stelle"], z["auswahl"], z["verlauf"])
        assert len(aus) == 14
        return self._merken(aus[:11])

    def tippen(self, x, y, typ="schrank"):
        """Tipp in den Grundriss bei (x, y) in Metern."""
        z = self.z
        i = z["info"]
        evt = self.gr.SelectData((i["x0"] + x * i["s"], i["y0"] - y * i["s"]))
        return self._merken(self.f["im_grundriss"](*self.ein, self.modus, typ, z["korrektur"], z["stelle"],
                                                   z["auswahl"], z["ecke"], z["verlauf"], i, evt))

    def drehen(self, richtung="rechts"):
        z = self.z
        return self._merken(self.f[richtung](*self.ein, z["korrektur"], z["stelle"], z["auswahl"], z["verlauf"]))

    def entfernen(self):
        z = self.z
        return self._merken(self.f["entfernen"](*self.ein, z["korrektur"], z["stelle"], z["auswahl"], z["verlauf"]))

    def alles_zurueck(self):
        z = self.z
        return self._merken(self.f["alles_zurueck"](*self.ein, z["korrektur"], z["stelle"], self.modus, z["verlauf"]))

    def schritt_zurueck(self):
        z = self.z
        return self._merken(self.f["schritt_zurueck"](*self.ein, z["korrektur"], z["stelle"], z["auswahl"],
                                                      z["ecke"], self.modus, z["verlauf"]))

    def v(self):
        return self.app._korrigiert(*self.ein[:5], "verbessern", self.z["korrektur"],
                                    self.app._korrekturen(*self.ein[5:7]))

    def schritte(self):
        return len(self.z["verlauf"])


def test_schritt_zurueck_nimmt_tipp_fuer_tipp_zurueck():
    with app_ohne_gradio() as (app, gr):
        a = _App(app, gr)
        assert a.z["oben"]["visible"] and a.z["unten"]["visible"], "Grundriss-Bereich erscheint mit dem Foto"
        assert a.z["knopf"]["interactive"] is False and a.schritte() == 0
        a.modus_wechseln("moebel")
        a.tippen(2.0, 2.5)                                # Bett auswählen – kein Schritt
        assert a.z["auswahl"] == "Bett" and a.schritte() == 0
        a.drehen("rechts")
        assert a.schritte() == 1 and a.z["knopf"]["value"].endswith("(1)") and a.z["knopf"]["interactive"]
        nach_drehen = copy.deepcopy(a.z["korrektur"])
        a.tippen(1.5, 1.2)                                # Bett dorthin schieben
        assert a.schritte() == 2
        a.modus_wechseln("neu")
        a.tippen(0.05, 4.3)                               # erste Ecke: noch kein Schritt im Verlauf …
        assert a.schritte() == 2 and a.z["ecke"] is not None
        assert a.z["knopf"]["value"].endswith("(3)"), "… aber die halbe Ecke lässt sich zurücknehmen"
        a.tippen(0.6, 2.9)                                # zweite Ecke: Schrank eingezeichnet
        assert a.schritte() == 3 and "Schrank 2" in {m.name for m in a.v().layout.moebel}

        a.schritt_zurueck()                               # Schrank weg
        assert a.schritte() == 2 and "Schrank 2" not in {m.name for m in a.v().layout.moebel}
        a.schritt_zurueck()                               # Verschieben weg – Drehung bleibt
        assert a.z["korrektur"] == nach_drehen and a.v().layout.nach_name("Bett").rot == 270
        a.schritt_zurueck()                               # Drehung weg
        assert gk.ist_leer(a.z["korrektur"]) and a.v().layout.nach_name("Bett").rot == 180
        assert a.z["knopf"]["interactive"] is False
        gr.MELDUNGEN.clear()
        a.schritt_zurueck()
        assert any("nichts" in m for m in gr.MELDUNGEN)


def test_halbe_ecke_zuerst_zuruecknehmen():
    with app_ohne_gradio() as (app, gr):
        a = _App(app, gr)
        a.modus_wechseln("neu")
        a.tippen(3.0, 4.0)
        a.schritt_zurueck()
        assert a.z["ecke"] is None and a.schritte() == 0 and a.z["knopf"]["interactive"] is False


def test_alle_korrekturen_zurueck_laesst_sich_zuruecknehmen():
    with app_ohne_gradio() as (app, gr):
        a = _App(app, gr)
        a.modus_wechseln("moebel")
        a.tippen(2.0, 2.5)
        a.drehen("links")
        a.entfernen()
        assert "Bett" not in {m.name for m in a.v().layout.moebel}
        a.alles_zurueck()
        assert gk.ist_leer(a.z["korrektur"]) and a.v().layout.nach_name("Bett").rot == 180
        assert a.schritte() == 3
        a.schritt_zurueck()
        assert "Bett" not in {m.name for m in a.v().layout.moebel}, "Alles zurück ist selbst ein Schritt"
        a.alles_zurueck()
        a.alles_zurueck()                                 # nichts mehr da: kein leerer Schritt
        assert a.schritte() == 3


def test_tuer_tipp_ist_ein_schritt():
    with app_ohne_gradio() as (app, gr):
        a = _App(app, gr)
        raum = a.v().layout.raum
        a.tippen(raum.breite / 2, 0.0)                    # Wand unten
        assert a.z["stelle"] and a.z["stelle"]["wand"] == "unten" and a.schritte() == 1
        a.schritt_zurueck()
        assert a.z["stelle"] is None


def test_eingezeichneter_schrank_ersetzt_den_streifen_aus_dem_foto():
    """Aminas Bericht: Der Streifen „Schrank“ lag im eingezeichneten „Schrank 2“ – Überlappung, nicht erreichbar,
    kein Platz davor. Jetzt ersetzt der eingezeichnete den Streifen; ↩ holt ihn zurück."""
    with app_ohne_gradio() as (app, gr):
        a = _App(app, gr)
        a.modus_wechseln("neu")
        a.tippen(0.0, 4.34)
        a.tippen(1.0, 2.9)
        namen = {m.name for m in a.v().layout.moebel}
        assert "Schrank 2" in namen and "Schrank" not in namen
        assert any("ersetzt Schrank" in m for m in gr.MELDUNGEN)
        assert "ersetzt Schrank aus dem Foto" in a.z["text"]
        assert any("tief" in m for m in gr.MELDUNGEN), "1 m tiefer Schrank: Hinweis"
        a.schritt_zurueck()
        assert {"Schrank"} <= {m.name for m in a.v().layout.moebel}


def test_moebelliste_zieht_im_grundriss_mit_und_korrektur_bleibt_dran():
    with app_ohne_gradio() as (app, gr):
        a = _App(app, gr)
        a.modus_wechseln("moebel")
        a.tippen(2.0, 2.5)
        a.drehen("rechts")
        schluessel = [box_schluessel(Erkennung("bett", "", 1, BOX_BETT)),
                      box_schluessel(Erkennung("schrank", "", 1, BOX_STREIFEN))]
        tabelle = [[1, "Bett", "✓ 90%", "Sofa", ""], [2, "Schrank", "❓ 60%", "weg", ""]]
        a.liste(tabelle, schluessel)
        v = a.v()
        assert [m.name for m in v.layout.moebel] == ["Sofa"]
        assert v.layout.moebel[0].rot == 270 and v.layout.moebel[0].von_hand, "Drehung hängt an der Box, nicht am Namen"
        assert a.z["auswahl"] is None and a.schritte() == 1, "Liste ändern ist kein Schritt im Grundriss"


def test_verdrahtung_passt_zu_den_funktionen():
    """Jedes Ereignis: Eingaben passen zur Signatur, Grundriss-Ereignisse liefern genau ihre Ausgaben."""
    with app_ohne_gradio() as (app, gr):
        app.seite()
        grundriss = {f.__name__ for f in app._tuer_ereignisse("x").values()}
        geprueft = 0
        for _, fn, ein, aus, _ in gr.EREIGNISSE:
            if fn is None:
                continue
            f = inspect.unwrap(fn)
            ps = [p for p in inspect.signature(f).parameters.values()
                  if p.annotation not in (gr.SelectData, "gr.SelectData") and not isinstance(p.default, gr.Progress)]
            pflicht = [p for p in ps if p.default is inspect.Parameter.empty]
            assert len(pflicht) <= len(ein) <= len(ps), (f.__name__, len(ein), len(ps))
            if f.__name__ in grundriss:
                assert len(aus) == (14 if f.__name__ == "modus_wechsel" else 11), f.__name__
                geprueft += 1
        assert geprueft >= 2 * 12, "beide Tabs verdrahtet"
