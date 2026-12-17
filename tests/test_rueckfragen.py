"""Rückfragen, wenn das Foto etwas nicht entscheiden kann: Bett, Tür, Raum außerhalb des Bilds (3 Optionen)."""
import numpy as np
import pytest

from fengshui import rueckfragen as rf
from fengshui.modell import Bewohner, Layout, Moebel, Oeffnung, Raum
from fengshui.raumpruefung import pruefen
from fengshui.synthetik import messen, szenen

SZENEN = {s.name: s for s in szenen()}


@pytest.fixture()
def v():
    return messen(SZENEN["Bett hinter Schrank"]).vermessung


def ohne_tuer(v):
    v.layout.raum.oeffnungen = [o for o in v.layout.raum.oeffnungen if o.typ != "tuer"]
    return v


# ------------------------------------------------------------------------------------------ Bett
def test_bettgroesse_uebernehmen_und_an_der_wand_lassen(v):
    vorher = rf.hauptbett(v)
    wand_vorher = min(vorher.rechteck[1], v.layout.raum.tiefe - vorher.rechteck[3])
    rf.bett_setzen(v, "180×200")
    b = rf.hauptbett(v)
    assert (b.breite, b.tiefe) == (1.8, 2.0) and b.unsicher == ()
    x1, y1, x2, y2 = b.rechteck
    r = v.layout.raum
    assert x1 >= -0.01 and y1 >= -0.01 and x2 <= r.breite + 0.01 and y2 <= r.tiefe + 0.01
    assert min(y1, r.tiefe - y2) <= wand_vorher + 0.01


@pytest.mark.parametrize("wo", list(rf.KOPF_LAGEN))
def test_kopfende_waehlen(v, wo):
    from fengshui.modell import WAND_NORMALE
    rf.bett_setzen(v, None, wo)
    b = rf.hauptbett(v)
    wand = rf._wand_bei(v.kamera_blick, rf.KOPF_LAGEN[wo])
    nx, ny = WAND_NORMALE[wand]
    assert (round(b.hinten[0]), round(b.hinten[1])) == (-nx, -ny)


def test_langes_bett_vergroessert_lieber_den_raum():
    """„Bett wirkt zu klein“: Ein echtes 2-m-Bett wird nie gekürzt, damit es in einen zu klein gemessenen Raum passt."""
    v = messen(SZENEN["Kleines Zimmer"]).vermessung
    v.layout.raum.breite = v.layout.raum.tiefe = 1.9
    rf.bett_setzen(v, "160×200")
    b = rf.hauptbett(v)
    assert b.tiefe == 2.0 and max(v.layout.raum.breite, v.layout.raum.tiefe) >= 2.0


def test_automatisch_aendert_nichts(v):
    b = rf.hauptbett(v).kopie()
    assert rf.bett_setzen(v, rf.AUTO, rf.AUTO) is None
    assert rf.hauptbett(v).rechteck == b.rechteck


def test_frage_nennt_unsicherheit():
    v = messen(SZENEN["Bett am Bildrand"]).vermessung
    assert "längs oder quer" in rf.bett_frage(v)
    assert any("Bett" in u for u in rf.unklar(v))


# ------------------------------------------------------------------------------------------ Raum größer
@pytest.mark.parametrize("wand", ["links", "rechts", "unten", "oben"])
def test_raum_erweitern_laesst_moebel_im_foto_stehen(v, wand):
    """Wird eine verdeckte Wand verschoben, müssen alle Möbel im FOTO an derselben Stelle bleiben."""
    vorher = {m.name: v.raum_zu_pixel(m.x, m.y, 0.0)[:2] for m in v.layout.moebel}
    flaeche = v.layout.raum.breite * v.layout.raum.tiefe
    rf.raum_erweitern(v, wand, 0.5)
    for m in v.layout.moebel:
        assert np.allclose(v.raum_zu_pixel(m.x, m.y, 0.0)[:2], vorher[m.name], atol=0.6), m.name
    assert v.layout.raum.breite * v.layout.raum.tiefe > flaeche


def _option(wand, um=0.5, tuer=("unten", 0.5)):
    return {"titel": "Option X", "stelle": {"wand": tuer[0], "anteil": tuer[1]}, "breite": 0.9, "wand": wand, "um": um}


@pytest.mark.parametrize("wand", ["links", "rechts", "unten", "oben"])
def test_option_vergroessert_auch_die_l_form(v, wand):
    """Eine Option „Wand weiter weg“ schiebt die Wand – eine gewählte L-Form bleibt und wächst mit (Review Dez. 2026:
    vorher wurde der Umriss gelöscht, das Zimmer war wieder ein Rechteck)."""
    ohne_tuer(v)
    r = v.layout.raum
    B, T = r.breite, r.tiefe
    r.umriss = [(0.0, 0.0), (B, 0.0), (B, T - 1.0), (B - 1.0, T - 1.0), (B - 1.0, T), (0.0, T)]   # Ecke oben rechts fehlt
    vorher = r.flaeche
    assert rf.option_anwenden(v, _option(wand))
    kante = {"links": T, "rechts": T - 1.0, "unten": B, "oben": B - 1.0}[wand]         # so lang liegt der Umriss an
    assert len(r.umriss) == 6, "L-Form bleibt"
    assert r.flaeche == pytest.approx(vorher + 0.5 * kante, abs=0.03)
    xs, ys = [p[0] for p in r.umriss], [p[1] for p in r.umriss]
    assert (min(xs), min(ys), max(xs), max(ys)) == pytest.approx((0, 0, r.breite, r.tiefe), abs=0.01)


def test_tuer_tipp_ersetzt_nur_die_tuer_der_option(v):
    """Option gewählt, danach die Tür angetippt: Der Tipp gilt für die Tür, die Raumgröße der Option bleibt – und die
    Tür landet an der angetippten Stelle, auch wenn die Option die linke Wand verschoben hat."""
    from fengshui.tuer_tippen import stelle_uebertragen
    ohne_tuer(v)
    B = v.layout.raum.breite
    o = _option("links", tuer=("oben", 0.2))
    tipp = {"wand": "unten", "mitte": 1.0, "anteil": round(1.0 / B, 4), "quelle": "grundriss"}
    assert rf.option_anwenden(v, o, tuer_angetippt=True)
    assert v.layout.raum.breite == pytest.approx(B + 0.5, abs=0.01), "Raumgröße der Option gilt"
    assert not any(t.typ == "tuer" for t in v.layout.raum.oeffnungen), "die Tür kommt vom Tipp, nicht aus der Option"
    neu = rf.stelle_im_erweiterten_raum(v, o, tipp)
    assert stelle_uebertragen(v, neu)["mitte"] == pytest.approx(1.5, abs=0.01), "dieselbe Stelle an der Wand"
    seite = {"wand": "rechts", "mitte": 2.0, "anteil": 0.5, "quelle": "grundriss"}
    assert rf.stelle_im_erweiterten_raum(v, o, seite)["mitte"] == 2.0, "Wand parallel zur verschobenen: bleibt"
    assert rf.stelle_im_erweiterten_raum(v, None, tipp) is tipp


# ------------------------------------------------------------------------------------------ 3 Optionen
def test_drei_optionen_zeigen_das_zimmer_wie_es_ist(v, tmp_path):
    """Die Optionen fragen nur nach Tür und verdeckter Wand – sie richten nichts neu ein (Nutzer-Feedback Dez. 2026:
    „sehen aus wie Zimmer aus anderen Häusern“)."""
    ohne_tuer(v)
    original = [(m.name, m.x, m.y) for m in v.layout.moebel]
    optionen = rf.zimmer_optionen(v, "schlafzimmer", ordner=str(tmp_path))
    assert len(optionen) == 3
    assert len({(o.wahl["stelle"]["wand"], o.wahl["stelle"]["mitte"]) for o in optionen}) == 3
    assert len({o.wahl["stelle"]["wand"] for o in optionen}) >= 2
    for o in optionen:
        assert (tmp_path / o.bild.split("/")[-1]).exists() and "Score" not in o.unterschrift
        assert sorted(m.name for m in o.layout.moebel) == sorted(n for n, _, _ in original), "nichts dazu, nichts weg"
        if not o.wahl["um"]:                                   # Raum wie gemessen: alles steht, wo es heute steht
            assert [(m.name, m.x, m.y) for m in o.layout.moebel] == original
        assert sum(t.typ == "tuer" for t in o.layout.raum.oeffnungen) == 1
    assert [(m.name, m.x, m.y) for m in v.layout.moebel] == original       # Vorschau ändert die Vermessung nicht


def test_gewaehlte_option_gilt(v):
    ohne_tuer(v)
    o = rf.zimmer_optionen(v, "schlafzimmer")[1]
    breite, tiefe = v.layout.raum.breite, v.layout.raum.tiefe
    assert rf.option_anwenden(v, o.wahl)
    tuer = next(t for t in v.layout.raum.oeffnungen if t.typ == "tuer")
    assert tuer.wand == o.wahl["stelle"]["wand"]
    if o.wahl["um"]:
        assert v.layout.raum.breite + v.layout.raum.tiefe == pytest.approx(breite + tiefe + o.wahl["um"], abs=0.02)
    from fengshui.einrichten import tuer_unsicher
    assert not tuer_unsicher(v)                                    # danach wird nicht nochmal gefragt


def test_leeres_zimmer_bleibt_in_den_optionen_leer():
    from fengshui.demo_zimmer import demo_vermessung
    _, v, _ = demo_vermessung()
    ohne_tuer(v)
    v.layout.moebel = []
    optionen = rf.zimmer_optionen(v, "schlafzimmer", personen=2)
    assert len(optionen) == 3 and all(o.layout.moebel == [] for o in optionen)


def test_text_fragt_nach_grundriss_und_nennt_optionen(v):
    ohne_tuer(v)
    t = rf.optionen_text(v, rf.zimmer_optionen(v))
    assert "Grundriss" in t and "Zimmertür" in t and t.count("- **Option") == 3


# ------------------------------------------------------------------------------------------ Oberfläche
def test_app_stellt_alle_rueckfragen():
    pytest.importorskip("gradio")
    import app
    assert app.DEUTSCH["hocker"] == "Hocker" and app.DEUTSCH["beistelltisch"] == "Beistelltisch"
    seite = app.seite()
    etiketten = {str(getattr(b, "label", "")) for b in seite.blocks.values()}
    for frage in ("Matratze", "Kopfende", "Wie viele schlafen", "Pflanzen", "Breite (m)"):
        assert any(frage in e for e in etiketten), frage
    assert any("Diagnose" in e for e in etiketten)


def test_app_antworten_landen_in_der_vermessung(v):
    pytest.importorskip("gradio")
    import app
    ohne_tuer(v)
    wahl = rf.zimmer_optionen(v)[0].wahl
    app._antworten_uebernehmen(v, wahl, None, "160×200", None)
    assert rf.hauptbett(v).breite == 1.6
    assert any(o.typ == "tuer" for o in v.layout.raum.oeffnungen)


def test_angetippte_tuer_geht_vor_option(v):
    pytest.importorskip("gradio")
    import app
    ohne_tuer(v)
    app._antworten_uebernehmen(v, rf.zimmer_optionen(v)[0].wahl, {"wand": "unten", "mitte": 1.0})
    assert not any(o.typ == "tuer" for o in v.layout.raum.oeffnungen)     # setzt erst foto_korrigieren / einrichten


# ------------------------------------------------------------------------------------------ Kontrolle selbst
def test_unabhaengige_pruefung_findet_fehler():
    raum = Raum("R", 3.0, 3.5, "schlafzimmer", 2.5,
                [Oeffnung("tuer", "unten", 0.1, 0.9), Oeffnung("fenster", "oben", 0.8, 1.4, bruestung=0.9, hoehe=1.3)])
    bett = Moebel("bett", 1.4, 2.0, 0.5, "Bett", 2.2, 1.0, 0)
    gut = Layout(raum, [bett, Moebel("schrank", 1.0, 0.6, 2.0, "Schrank", 0.3, 2.2, 90)], Bewohner())
    assert pruefen(gut) == []
    vor_tuer = Layout(raum, [bett, Moebel("schrank", 1.0, 0.6, 2.0, "Schrank", 0.5, 0.3, 0)], Bewohner())
    vor_fenster = Layout(raum, [bett, Moebel("schrank", 1.0, 0.6, 2.0, "Schrank", 1.4, 3.2, 180)], Bewohner())
    assert any("vor der Tür" in p for p in pruefen(vor_tuer))
    assert any("Fenster" in p for p in pruefen(vor_fenster))
    assert any("fehlt" in p for p in pruefen(Layout(raum, [], Bewohner())))


def test_handkorrektur_vor_zimmer_option(v):
    """Erst die Handkorrektur (Anteile des GEMESSENEN Raums), dann darf eine Option den Raum vergrößern – umgekehrt
    stünde das von Hand verschobene Möbel an einer anderen Stelle im Foto."""
    import inspect

    pytest.importorskip("gradio")
    import app
    for fn in (app.verbessern_ui, app.einrichten_ui):
        q = inspect.getsource(fn)
        assert 0 < q.index("korrektur_anwenden(v") < q.index("_antworten_uebernehmen(")
