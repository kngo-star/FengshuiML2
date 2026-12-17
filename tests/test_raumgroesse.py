"""Passt der gemessene Raum zu seinen Möbeln? – Teilansichten, Doppel-Erkennungen, Hindernisse, fehlende Tür, volle Zimmer.

Alle Räume sind erfunden; keine Zahl gehört zu einem bestimmten Foto."""
import copy

import numpy as np
import pytest

from fengshui import foto3d, raumgroesse as rg
from fengshui.bewertung import bericht, bewerte
from fengshui.demo_zimmer import demo_vermessung
from fengshui.foto import Erkennung
from fengshui.foto_korrektur import HINDERNIS_RAND, anordnen, hindernis_strafe
from fengshui.kurzbericht import grundlage, verbessern_text
from fengshui.modell import Bewohner, Layout, Moebel, Oeffnung, Raum


def ecke(b, t, moebel, waende=("links", "unten"), raumtyp="schlafzimmer"):
    """Vermessung eines Zimmers, von dem nur eine Ecke im Bild ist (die Wände `waende` sind geschätzt)."""
    _, v, _ = demo_vermessung()
    v = copy.copy(v)
    v.layout = Layout(Raum("R", b, t, raumtyp, 2.5, [Oeffnung("tuer", "unten", 0.1, 0.9, geschaetzt=True)]), moebel, Bewohner())
    v.geschaetzte_waende, v.gesehene_waende = list(waende), [w for w in ("links", "rechts", "unten", "oben") if w not in waende]
    v.kamera_pos, v.kamera_blick, v.hinweise, v.quelle = (0.4, 0.4), (0.0, 1.0), [], {}
    v.heizkoerper, v.hindernispunkte, v._sicht, v._hindernis = [], None, None, None
    return v


def bett():
    return Moebel("bett", 1.6, 2.0, 0.5, "Bett", 1.0, 1.1, 180)


# ------------------------------------------------------------------------------------------ 1. Raumgröße
def test_zu_kleiner_raum_waechst_nur_an_unsichtbaren_waenden():
    v = ecke(1.9, 2.2, [bett(), Moebel("schreibtisch", 1.2, 0.6, 0.74, "Schreibtisch", 1.2, 1.9, 0)])
    text = rg.raum_pruefen(v)
    z, r = v.raum_zweifel, v.layout.raum
    assert z.geloest and set(z.waende) <= {"links", "unten"} and (z.breite, z.tiefe) == (1.9, 2.2)
    assert r.breite == pytest.approx(1.9 + z.waende.get("links", 0)) and r.tiefe == pytest.approx(2.2 + z.waende.get("unten", 0))
    assert rg.passt(v.fuer_optimierer()) and "Kleiner kann er nicht sein" in text[0]


def test_vergroesserung_ist_die_kleinste():
    """Keine erfundenen Maße: Einen Schritt kleiner passt es nicht mehr."""
    v = ecke(1.9, 2.2, [bett(), Moebel("schreibtisch", 1.2, 0.6, 0.74, "Schreibtisch", 1.2, 1.9, 0)])
    vorher = copy.deepcopy(v.layout)
    rg.raum_pruefen(v)
    kleiner = round(sum(v.raum_zweifel.waende.values()) - rg.SCHRITT, 2)
    v.layout = vorher
    if kleiner > 0:
        from fengshui.rueckfragen import _kopie, raum_erweitern
        for variante in rg._varianten(kleiner, ["links", "unten"]):
            v2 = _kopie(v)
            for w, um in variante.items():
                raum_erweitern(v2, w, um)
            assert not rg.passt(v2.fuer_optimierer())


def test_passender_raum_bleibt_unveraendert():
    v = ecke(4.0, 3.6, [bett(), Moebel("schreibtisch", 1.2, 0.6, 0.74, "Schreibtisch", 3.0, 3.3, 0)])
    assert rg.raum_pruefen(v) == [] and v.raum_zweifel is None and v.layout.raum.breite == 4.0
    assert rg.raum_frage(v) is None


def test_angaben_der_person_und_gesehene_waende_bleiben():
    zwei = [bett(), Moebel("schreibtisch", 1.2, 0.6, 0.74, "Schreibtisch", 1.2, 1.9, 0)]
    v = ecke(1.9, 2.2, [m.kopie() for m in zwei])
    rg.raum_pruefen(v, breite_bekannt=True)
    assert v.layout.raum.breite == 1.9 and "links" not in v.raum_zweifel.waende
    v = ecke(1.9, 2.2, [m.kopie() for m in zwei])
    rg.raum_pruefen(v, breite_bekannt=True, tiefe_bekannt=True)
    assert (v.layout.raum.breite, v.layout.raum.tiefe) == (1.9, 2.2)
    assert "deine Angabe" in rg.raum_frage(v, 1.9, 2.2)
    v = ecke(1.9, 2.2, [m.kopie() for m in zwei], waende=())
    rg.raum_pruefen(v)
    assert (v.layout.raum.breite, v.layout.raum.tiefe) == (1.9, 2.2) and "nicht in den gemessenen Raum" in rg.raum_frage(v)


def test_frage_nennt_sichtbares_und_mindestmass():
    v = ecke(1.9, 2.2, [bett(), Moebel("schreibtisch", 1.2, 0.6, 0.74, "Schreibtisch", 1.2, 1.9, 0)])
    rg.raum_pruefen(v)
    t = rg.raum_frage(v)
    assert "1,90 × 2,20 m" in t and "mindestens" in t and "trag Breite und Tiefe ein" in t
    assert "trag die Tiefe ein" in rg.raum_frage(v, breite=3.0)
    assert any("mindestens" in z for z in grundlage(v) if z.startswith("- **Geschätzt"))


def test_kleiner_ausschnitt_wird_gefragt_grosses_zimmer_nicht():
    """Passt alles, aber zwei Wände fehlen und es sind nur 6 m²: vermutlich ein Ausschnitt – fragen, nichts ändern."""
    klein = [Moebel("kommode", 0.9, 0.45, 0.8, "Kommode", 1.5, 2.2, 180)]
    v = ecke(2.4, 2.5, klein)
    rg.raum_pruefen(v)
    assert v.raum_zweifel is not None and not v.raum_zweifel.waende and v.layout.raum.breite == 2.4
    assert "nur ein Teil deines Zimmers" in rg.raum_frage(v)
    for v in (ecke(4.0, 3.0, klein), ecke(2.4, 2.5, klein, waende=("unten",)), ecke(2.4, 2.5, klein, raumtyp="bad")):
        rg.raum_pruefen(v)
        assert v.raum_zweifel is None


def test_unmoeglich_ergibt_keinen_vorschlag():
    """In 1,7 × 2,1 m passt kein Doppelbett samt Schrank: Das steht da – ohne Score und ohne Umstell-Schritte."""
    v = ecke(1.7, 2.1, [bett(), Moebel("schrank", 1.5, 0.6, 2.0, "Schrank", 0.8, 1.8, 180)], waende=())
    rg.raum_pruefen(v)
    r = anordnen(v, [])
    text = verbessern_text(r, "Schlafzimmer")
    assert not r["nachher"].machbar and "kein brauchbarer Vorschlag" in text and "Breite und Tiefe" in text
    assert "Umstellen" not in text and "Score" not in text


# ------------------------------------------------------------------------------------------ 2. Doppelt erkannt
def _fund(typ, box, conf=0.7):
    return Erkennung(typ, typ, conf, box)


def _flaeche(x1, y1, x2, y2):
    x, y = np.meshgrid(np.linspace(x1, x2, 12), np.linspace(y1, y2, 12))
    return np.stack([x.ravel(), y.ravel()], -1), None, None, None


@pytest.mark.parametrize("typ,a,b,boxen,eins", [
    ("bett", (0, 0, 1.5, 2.0), (0.7, 0.2, 1.4, 1.9), ((0, 0, 100, 100), (50, 20, 95, 90)), True),        # Rahmen und Matratze
    ("sofa", (0, 0, 0.3, 0.5), (0.3, 0, 0.8, 0.6), ((0, 0, 50, 50), (45, 10, 90, 60)), True),            # Lehne und Sitz
    ("bett", (0, 0, 0.9, 2.0), (0.95, 0, 1.85, 2.0), ((0, 0, 50, 90), (45, 0, 99, 90)), False),          # zwei Betten nebeneinander
    ("bett", (0, 0, 0.9, 2.0), (2.0, 0, 2.9, 2.0), ((0, 0, 40, 90), (60, 0, 99, 90)), False),            # zwei Betten im Raum
    ("sofa", (0, 0, 2.0, 0.9), (0, 2.0, 2.0, 2.9), ((0, 0, 90, 40), (0, 50, 90, 90)), False),            # zwei Sofas gegenüber
    ("schreibtisch", (0, 0, 1.2, 0.6), (1.2, 0, 2.4, 0.6), ((0, 0, 50, 40), (48, 0, 99, 40)), False),    # zwei Tische in einer Reihe
])
def test_dasselbe_moebel_nur_einmal(typ, a, b, boxen, eins):
    punkte = [_flaeche(*a), _flaeche(*b)]
    paare = foto3d.doppelt_gemessen([_fund(typ, boxen[0], 0.8), _fund(typ, boxen[1], 0.6)], [None, None], lambda i: punkte[i])
    assert bool(paare) == eins and (not eins or paare[0][:2] == (0, 1)), "die sicherere Erkennung bleibt"


def test_verschiedene_moebel_am_selben_platz_bleiben_zwei():
    punkte = [_flaeche(0, 0, 1, 1)] * 2
    assert foto3d.doppelt_gemessen([_fund("bett", (0, 0, 9, 9)), _fund("regal", (0, 0, 9, 9))], [None, None], lambda i: punkte[i]) == []


# ------------------------------------------------------------------------------------------ 3. Hindernisse
def test_hindernis_rand_billig_klar_darin_teuer_heute_schon_dort_frei():
    v = ecke(4.0, 4.0, [], waende=())
    v.heizkoerper = [(0.0, 1.0, 0.4, 2.0)]
    heute = Layout(v.layout.raum, [Moebel("kommode", 1.0, 0.45, 0.8, "Kommode", 0.23, 1.5, 90)], Bewohner())
    weg = heute.kopie()
    weg.nach_name("Kommode").x = 3.5
    assert hindernis_strafe(v, heute, heute) == 0.0, "steht heute schon dort"
    assert hindernis_strafe(v, weg, heute) == 0.0
    assert hindernis_strafe(v, heute, weg) > 200, "neu hineingestellt: schlimmer als ein versperrter Weg"
    streift = weg.kopie()
    streift.nach_name("Kommode").x, streift.nach_name("Kommode").y = 0.55, 1.5
    assert v.hindernis_anteil(streift.nach_name("Kommode").rechteck) <= HINDERNIS_RAND and hindernis_strafe(v, streift, weg) < 10


def test_fotostandort_ist_kein_hindernis():
    """Ein Pfosten ist tabu, der Platz, an dem du fotografiert hast, nur ein Wunsch – weniger als ein versperrter Weg."""
    from fengshui.einrichten import KAMERA_STRAFE, WAND_STRAFE, mit_kamera_frei
    from fengshui.regeln import REGELN
    v = ecke(4.0, 4.0, [], waende=())
    beides = mit_kamera_frei(v, lambda r, h=1.0, hoehen=None: 0.0)
    am_standort = (0.1, 0.1, 0.9, 0.7)
    foto, sperre = beides.teile
    assert beides(am_standort) == 1.0 and foto(am_standort) == 0.0 and sperre(am_standort) == 1.0
    assert KAMERA_STRAFE < next(r.gewicht for r in REGELN if r.id == "A01") < WAND_STRAFE


# ------------------------------------------------------------------------------------------ 4. Suche, 6. fehlende Tür
def test_strahl_verfolgt_acht_plaetze_fuers_ankermoebel():
    from fengshui.optimierer import plaene
    lay = Layout(Raum("R", 3.8, 3.6, "schlafzimmer", 2.5, [Oeffnung("tuer", "unten", 0.2, 0.9), Oeffnung("fenster", "oben", 1.0, 1.2, 0.9, 1.3)]),
                 [Moebel("bett", 1.4, 2.0, 0.5, "Bett"), Moebel("schreibtisch", 1.0, 0.6, 0.74, "Schreibtisch"),
                  Moebel("kommode", 0.9, 0.45, 0.8, "Kommode")], Bewohner())
    assert len({(m.rot, round(m.x / 0.75), round(m.y / 0.75)) for m in (p.nach_name("Bett") for p in plaene(lay))}) >= 6


def test_volles_zimmer_wird_gruendlicher_gesucht(monkeypatch):
    from fengshui import optimierer as o
    laeufe = []
    echt = o.optimiere

    def merken(lay, **k):
        laeufe.append(k["neustarts"])
        return echt(lay, **dict(k, iterationen=20, neustarts=1))
    monkeypatch.setattr(o, "optimiere", merken)
    raum = Raum("R", 6.0, 6.0, "wohnzimmer", 2.5, [Oeffnung("tuer", "unten", 0.2, 0.9)])
    for n in (3, o.VOLLES_ZIMMER):
        lay = Layout(raum, [Moebel("kommode", 0.6, 0.4, 0.8, f"K{i}", 0.4 + 0.7 * i, 5.7, 180) for i in range(n)], Bewohner())
        o.korrigiere(lay, iterationen=20, neustarts=1, neu_planen=True, ausgabe=False)
    assert laeufe == [2, o.LAEUFE_VOLL]


def test_raum_ohne_tuer_hat_keinen_score():
    ohne = Layout(Raum("R", 4.0, 3.0, "schlafzimmer", 2.5, [Oeffnung("fenster", "oben", 1.0, 1.0, 0.9, 1.3)]), [], Bewohner())
    e = bewerte(ohne)
    assert e.tuer_fehlt and e.score_zahl is None and "nicht bewertbar" in e.score_text()
    assert "Tür fehlt" in bericht(ohne) and "/ 100" not in bericht(ohne).splitlines()[2]
    mit = copy.deepcopy(ohne)
    mit.raum.oeffnungen.append(Oeffnung("tuer", "unten", 0.2, 0.9))
    assert not bewerte(mit).tuer_fehlt and bewerte(mit).score_text(1) == f"{bewerte(mit).score:.1f}"


def test_angenommenes_fenster_gilt_nicht_als_gemessen():
    v = ecke(4.0, 3.6, [bett()])
    foto3d.fenster_annehmen(v)
    zeilen = {z.split("**")[1]: z for z in grundlage(v)}
    assert "Fenster" in zeilen["Geschätzt:"] and "Fenster" not in zeilen.get("Gemessen", "")
