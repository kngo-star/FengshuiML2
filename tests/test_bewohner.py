"""Simulierter Bewohner: Kommt man überall hin, lässt sich alles benutzen, sitzt man richtig, bleibt der Boden zusammen?

Alle Zimmer hier sind erfunden und verschieden groß – nichts ist auf ein einzelnes Foto zugeschnitten. Die Mess-Funktionen
werden mit der unabhängigen Kontrolle (raumpruefung.py, anderes Raster, anderer Weg) gegengeprüft."""
import random

import numpy as np
import pytest

from fengshui import alltag, geometrie as g
from fengshui.alltag import Merker, kompromisse, pruefe, tuer_einfluss, verletzt
from fengshui.bewertung import bewerte
from fengshui.foto_korrektur import UMSTELLEN
from fengshui.modell import Bewohner, Layout, Moebel, Oeffnung, Raum
from fengshui.optimierer import (gesamtkosten, kandidaten_plaetze, kinder_platzieren, korrigiere, optimiere, plaene,
                                 zufallslayout)
from fengshui.raumpruefung import erreichbar, pruefen
from fengshui.regeln import REGELN, ruecken_zur_tuer, wege_ziele


def tuer(wand, von, breite=0.9):
    return Oeffnung("tuer", wand, von, breite)


def fenster(wand, von, breite=1.2):
    return Oeffnung("fenster", wand, von, breite, bruestung=0.9, hoehe=1.3)


def zimmer(b, t, oeffnungen, *moebel, typ="schlafzimmer", **bew):
    return Layout(Raum("Test", b, t, typ, 2.5, oeffnungen), [m.kopie() for m in moebel], Bewohner(**bew))


def bett(x, y, rot, b=1.0, name="Bett"):
    return Moebel("bett", b, 2.0, 0.5, name, x, y, rot)


def tisch(x, y, rot, b=1.2):
    return Moebel("schreibtisch", b, 0.6, 0.74, "Schreibtisch", x, y, rot)


SCHMAL = (4.4, 2.35, [tuer("links", 0.2), fenster("rechts", 0.5)])         # Tür und Fenster an den Enden


# ------------------------------------------------------------------------------------------ 1. Wege
def test_bett_quer_versperrt_den_weg_zum_fenster():
    quer, laengs = zimmer(*SCHMAL, bett(3.2, 1.35, 180)), zimmer(*SCHMAL, bett(3.4, 1.85, 270))
    assert bewerte(quer).strafen["A01"] == 1.0 and bewerte(laengs).strafen["A01"] == 0.0
    weg = {w.name: w for w in pruefe(quer).wege}["Fenster"]
    assert not weg.ok and weg.ist == pytest.approx(0.35, abs=0.02), "die Lücke am Fußende ist 35 cm breit"
    assert {w.name: w for w in pruefe(laengs).wege}["Fenster"].ist > 1.0
    assert gesamtkosten(bewerte(laengs)) < gesamtkosten(bewerte(quer)) - 50


@pytest.mark.parametrize("breite,geht", [(0.45, False), (0.55, False), (0.66, True), (0.9, True)])
def test_engstelle_wird_auf_den_zentimeter_gemessen(breite, geht):
    lay = zimmer(5.0, 3.0, [tuer("links", 0.1)], Moebel("schrank", 0.6, 3.0 - breite, 2.0, "Wand", 2.5, (3.0 + breite) / 2, 0),
                 Moebel("kommode", 0.9, 0.45, 0.8, "Kommode", 4.0, 2.7, 180))
    ziel = dict(wege_ziele(lay))["Kommode"]
    assert g.erreichbarkeit(lay, [ziel[0]]) == [geht]
    assert g.engstelle(lay, lambda k: k.erreicht_punkt(ziel[0]), zelle=0.01) == pytest.approx(breite, abs=0.02)


def test_wegsuche_ohne_scipy_gleich(monkeypatch):
    """Ohne scipy läuft dieselbe Suche in reinem Python (README: matplotlib und numpy reichen)."""
    import builtins
    echt = builtins.__import__
    rng = random.Random(5)
    lays = [zufallslayout(zimmer(*SCHMAL, bett(0, 0, 0), tisch(0, 0, 0), Moebel("schrank", 1.2, 0.6, 2.0, "Schrank")), rng) for _ in range(8)]
    mit = [g.Laufkarte(la.raum, g.hindernisse(la)).da for la in lays]
    monkeypatch.setattr(builtins, "__import__", lambda n, *a, **k: (_ for _ in ()).throw(ImportError(n)) if n.startswith("scipy") else echt(n, *a, **k))
    ohne = [g.Laufkarte(la.raum, g.hindernisse(la)).da for la in lays]
    assert all((a == b).all() for a, b in zip(mit, ohne)) and any(a.any() for a in mit)


def test_laufkarte_gegen_unabhaengige_kontrolle():
    """60 zufällige Zimmer: Wo die Laufkarte (60 cm) hinkommt, kommt auch die Kontrolle (45 cm, eigener Code) hin."""
    rng = random.Random(11)
    for _ in range(60):
        b, t = rng.uniform(2.2, 6.0), rng.uniform(2.2, 5.0)
        lay = zufallslayout(zimmer(b, t, [tuer(rng.choice(("links", "unten")), 0.2)], bett(0, 0, 0), tisch(0, 0, 0)), rng)
        k = g.Laufkarte(lay.raum, g.hindernisse(lay))
        da = erreichbar(lay)
        for i, j in zip(*np.nonzero(k.da)):
            x, y = int((i + 0.5) * k.zx / 0.05), int((j + 0.5) * k.zy / 0.05)
            umgebung = da[max(0, x - 2):x + 3, max(0, y - 2):y + 3]
            assert umgebung.any(), "Laufkarte behauptet einen Weg, den es nicht gibt"


# ------------------------------------------------------------------------------------------ 2. Platz zum Benutzen
def test_stuhl_braucht_90_cm_zum_aufstehen():
    def lay(abstand):
        return zimmer(4.0, 4.0, [tuer("unten", 0.1)], tisch(2.0, 3.7, 0), Moebel("kommode", 1.2, 0.45, 0.8, "Kommode", 2.0, 3.4 - abstand - 0.225, 180))
    assert bewerte(lay(0.73)).strafen["A02"] > 0.3 and bewerte(lay(0.95)).strafen["A02"] == 0.0
    p = {x.name: x for x in pruefe(lay(0.73)).platz}["Schreibtisch"]
    assert p.ist == pytest.approx(0.73, abs=0.01) and not p.ok and p.soll == 0.9


def test_bett_braucht_eine_freie_laengsseite():
    frei = zimmer(3.0, 4.0, [tuer("unten", 1.9)], bett(0.5, 3.0, 180))
    zu = zimmer(3.0, 4.0, [tuer("unten", 1.9)], bett(0.5, 3.0, 180), Moebel("schrank", 1.5, 0.6, 2.0, "Schrank", 1.6, 2.75, 270))
    assert bewerte(frei).strafen["A02"] == 0.0 and bewerte(zu).strafen["A02"] > 0.3
    assert {x.name: x for x in pruefe(frei).platz}["Bett"].ist > 1.4


# ------------------------------------------------------------------------------------------ 3. Sitzrichtung
@pytest.mark.parametrize("wand", ["links", "rechts", "unten", "oben"])
def test_ruecken_zur_tuer_gilt_an_jeder_wand(wand):
    """Tisch an der Wand gegenüber der Tür: Man schaut weg von ihr – auch wenn sie 110° schräg hinten liegt."""
    raum = Raum("R", 4.0, 4.0, "buero", 2.5, [tuer(wand, 0.2)])
    mitte = Raum("R", 4.0, 4.0, "buero", 2.5, [tuer(wand, 1.6)])
    gegen = {"links": (3.7, 3.2, 90), "rechts": (0.3, 3.2, 270), "unten": (3.2, 3.7, 0), "oben": (3.2, 0.3, 180)}[wand]
    neben = {"links": (2.0, 3.7, 0), "rechts": (2.0, 3.7, 0), "unten": (3.7, 2.0, 90), "oben": (3.7, 2.0, 90)}[wand]
    assert ruecken_zur_tuer(tisch(*gegen), raum) and not ruecken_zur_tuer(tisch(*neben), mitte)
    e = bewerte(Layout(raum, [tisch(*gegen)], Bewohner()))
    assert e.strafen["K03"] == 1.0 and e.alltag >= 30 and verletzt(e, "K03")


def test_bett_ohne_blick_zur_tuer_ist_kein_alltags_mangel():
    e = bewerte(zimmer(4.0, 4.0, [tuer("unten", 0.2)], bett(3.0, 1.0, 0)))
    assert e.strafen["K03"] > 0 and not verletzt(e, "K03")


# ------------------------------------------------------------------------------------------ 4. Freier Boden
def test_quer_stehendes_bett_schneidet_den_raum():
    quer, laengs = pruefe(zimmer(*SCHMAL, bett(2.2, 1.35, 180, 1.4))), pruefe(zimmer(*SCHMAL, bett(3.4, 1.65, 270, 1.4)))
    assert not quer.boden_ok and quer.teiler == "Bett" and "Bett teilt den Raum" in " ".join(quer.maengel())
    assert laengs.boden_ok and laengs.boden_zusammen > quer.boden_zusammen + 1.5


def test_langer_raum_quer_nur_wenn_ein_weg_bleibt():
    """K15 (Buch: im langen Raum quer stellen) gilt nur, wenn am Fußende 60 cm bleiben."""
    def laengs(schmal):
        return bewerte(zimmer(6.0, schmal, [tuer("links", 0.1), fenster("rechts", 0.5)], bett(4.9, schmal - 0.5, 270))).strafen["K15"]
    assert laengs(2.3) == 0.0 and laengs(2.7) > 0


# ------------------------------------------------------------------------------------------ Rangordnung, Anteile
def test_rangordnung_machbar_vor_alltag_vor_buch():
    from fengshui.bewertung import HART_SOCKEL
    je = {r.id: r.gewicht for r in REGELN if r.kategorie == "alltag"}
    assert je["A01"] > 100, "ein versperrter Weg wiegt mehr als der ganze Feng-Shui-Score"
    assert sum(je.values()) + 3 * 30 + 100 < HART_SOCKEL, "aber nie mehr als eine harte Regel"
    assert je["A01"] > je["A02"] > 30 and je["A02"] > je["A03"]


def test_gestreifte_ecke_ist_keine_sargposition():
    def k04(y):
        return bewerte(zimmer(4.4, 3.0, [tuer("links", 0.2), fenster("rechts", 0.5)], bett(3.4, y, 270))).strafen["K04"]
    assert k04(0.7) == 1.0 and 0 < k04(1.5) < 0.4 and k04(2.5) == 0.0


def test_score_bleibt_nach_dem_buch():
    """Die Alltags-Regeln steuern die Suche, verändern aber den Feng-Shui-Score nicht."""
    e = bewerte(zimmer(*SCHMAL, bett(3.2, 1.35, 180)))
    weich = sum(r.gewicht * e.strafen[r.id] for r in e.regeln if r.kategorie not in ("hart", "alltag"))
    assert e.alltag > 100 and e.score == pytest.approx(100 / (1 + weich / 5))


# ------------------------------------------------------------------------------------------ Suche
SETS = {"schlafzimmer": [Moebel("bett", 1.4, 2.0, 0.5, "Bett"), Moebel("nachttisch", 0.45, 0.4, 0.45, "Nachttisch", gehoert_zu="Bett", seite="links"),
                         Moebel("schreibtisch", 1.0, 0.6, 0.74, "Schreibtisch"), Moebel("kommode", 0.9, 0.45, 0.8, "Kommode")],
        "kinderzimmer": [Moebel("bett", 0.9, 2.0, 0.5, "Bett"), Moebel("schreibtisch", 1.0, 0.6, 0.74, "Schreibtisch"),
                         Moebel("schrank", 1.0, 0.6, 2.0, "Schrank")],
        "wohnzimmer": [Moebel("sofa", 2.0, 0.9, 0.8, "Sofa"), Moebel("tv", 1.2, 0.4, 1.0, "TV"), Moebel("regal", 0.8, 0.35, 1.8, "Regal"),
                       Moebel("couchtisch", 1.0, 0.6, 0.4, "Couchtisch", gehoert_zu="Sofa", seite="vorne", abstand=0.45)],
        "buero": [Moebel("schreibtisch", 1.4, 0.7, 0.74, "Schreibtisch"), Moebel("regal", 0.8, 0.35, 1.8, "Regal"), Moebel("schrank", 1.0, 0.6, 2.0, "Schrank")]}
ZIMMER = [("schlafzimmer", 4.5, 2.4, [tuer("links", 0.2), fenster("rechts", 0.5)]),             # schmal
          ("schlafzimmer", 2.4, 4.8, [tuer("unten", 0.1), fenster("oben", 0.6)]),               # schmal, gedreht
          ("schlafzimmer", 5.4, 4.6, [tuer("rechts", 0.3), fenster("oben", 2.0)]),              # groß
          ("kinderzimmer", 3.2, 2.5, [tuer("rechts", 1.4), fenster("links", 0.6)]),             # klein
          ("kinderzimmer", 3.4, 3.4, [tuer("unten", 2.3), fenster("unten", 0.4)]),              # Tür und Fenster in einer Wand
          ("wohnzimmer", 4.2, 3.8, [tuer("unten", 0.3), fenster("oben", 0.6), fenster("links", 1.6)]),      # zwei Fenster
          ("wohnzimmer", 5.6, 3.4, [tuer("links", 0.2), tuer("unten", 4.4), fenster("oben", 2.0)]),         # zwei Türen
          ("buero", 2.5, 3.9, [tuer("oben", 0.2), fenster("unten", 0.6)])]


@pytest.mark.parametrize("typ,b,t,oe", ZIMMER, ids=[f"{z[0]}_{z[1]}x{z[2]}" for z in ZIMMER])
def test_vorschlag_ist_bewohnbar(typ, b, t, oe):
    """Beliebige Zimmer, zufällig vollgestellt → neu geordnet: machbar, jeder Weg ≥ 60 cm, ans Fenster, nicht mit dem Rücken zur Tür.
    Gegengeprüft mit der Kontrolle, die den Regelcode nicht benutzt."""
    ist = zufallslayout(Layout(Raum(typ, b, t, typ, 2.5, oe), [m.kopie() for m in SETS[typ]], Bewohner()), random.Random(3))
    neu, erg, _, vorher = korrigiere(ist, **dict(UMSTELLEN["gross"], iterationen=700), ausgabe=False)
    a = pruefe(neu)
    assert erg.machbar and pruefen(neu, vollstaendig=False) == []
    assert all(w.ok for w in a.wege), a.maengel()
    assert all(s.ok for s in a.sitz), a.maengel()
    assert erg.alltag <= min(vorher.alltag, 15.0), a.maengel()
    assert {(m.name, m.breite, m.tiefe) for m in neu.moebel} == {(m.name, m.breite, m.tiefe) for m in ist.moebel}, "nur umgestellt, nichts geändert"


def test_kandidaten_enthalten_beide_ecken_und_buendige_plaetze():
    lay = zimmer(3.07, 4.0, [tuer("unten", 0.1)], bett(1.0, 3.0, 180), Moebel("kommode", 0.9, 0.45, 0.8, "Kommode"), tisch(0, 0, 0))
    plaetze = kandidaten_plaetze(lay.nach_name("Kommode"), lay)
    oben = sorted(x for x, _, rot, ort in plaetze if ort == "Wand „oben“")
    assert oben[0] == pytest.approx(0.45) and oben[-1] == pytest.approx(3.07 - 0.45)
    assert any(abs(x - 0.45 - 1.5) < 0.02 for x in oben), "bündig rechts neben dem Bett"
    ecken = [p for p in kandidaten_plaetze(lay.nach_name("Schreibtisch"), lay) if p[3].startswith("Ecke")]
    assert len(ecken) == 8, "Kommandoposition in jeder Ecke, beide Richtungen"


def test_strahlsuche_behaelt_verschiedene_plaetze_fuers_bett():
    lay = Layout(Raum("R", 3.8, 3.6, "schlafzimmer", 2.5, [tuer("unten", 0.2), fenster("oben", 1.0)]), [m.kopie() for m in SETS["schlafzimmer"]], Bewohner())
    p = plaene(lay, budget=9000)
    assert len({(m.rot, round(m.x / 0.75), round(m.y / 0.75)) for m in (q.nach_name("Bett") for q in p)}) >= 3
    k = [gesamtkosten(bewerte(q, nur_hart_wenn_unmachbar=True)) for q in p]
    assert k[0] == min(k), "bester Plan zuerst"


def test_schnelle_bewertung_gleich_wenn_machbar():
    rng, n = random.Random(1), 0
    basis = Layout(Raum("R", 4.4, 4.0, "schlafzimmer", 2.5, [tuer("unten", 0.2), fenster("oben", 1.0)]), [m.kopie() for m in SETS["schlafzimmer"]], Bewohner())
    for _ in range(150):
        lay = zufallslayout(basis, rng)
        voll, schnell = bewerte(lay), bewerte(lay, nur_hart_wenn_unmachbar=True)
        assert voll.harte_strafe == pytest.approx(schnell.harte_strafe)
        if voll.machbar:
            n += 1
            assert (voll.score, voll.alltag) == pytest.approx((schnell.score, schnell.alltag))
    assert n > 3


def test_stuehle_am_kleinen_tisch_stehen_nicht_ineinander():
    """Vier Stühle an 1,20 m: früher nur 40 cm Abstand bei 45 cm Breite – jedes kleine Esszimmer war „nicht machbar“."""
    lay = Layout(Raum("R", 3.4, 3.4, "esszimmer", 2.5, [tuer("unten", 0.1)]),
                 [Moebel("esstisch", 1.2, 0.8, 0.75, "Esstisch", 1.9, 2.0)] + [Moebel("stuhl", 0.45, 0.5, 0.9, f"S{i}", gehoert_zu="Esstisch") for i in range(4)], Bewohner())
    kinder_platzieren(lay)
    assert bewerte(lay).strafen["H01"] == 0.0


def test_deckenlampe_bleibt_tischlampe_zieht_mit():
    from fengshui.demo_zimmer import demo_vermessung
    _, v, _ = demo_vermessung()
    v.layout.moebel = [tisch(2.0, 0.3, 180), Moebel("tischleuchte", 0.3, 0.3, 0.5, "Tischleuchte", 2.7, 0.2, rund=True),
                       Moebel("pendelleuchte", 0.5, 0.5, 0.4, "Pendelleuchte", 1.9, 2.0, rund=True)]
    ist = v.fuer_optimierer()
    assert ist.nach_name("Pendelleuchte").fest and ist.nach_name("Tischleuchte").gehoert_zu == "Schreibtisch"
    neu = ist.kopie()
    neu.nach_name("Schreibtisch").x = 3.0
    kinder_platzieren(neu)
    x1, y1, x2, y2 = neu.nach_name("Schreibtisch").rechteck
    assert x1 < neu.nach_name("Tischleuchte").x < x2


# ------------------------------------------------------------------------------------------ 5. Kompromisse
def test_kompromiss_nennt_grund_und_zahlen():
    """Zimmer, in dem das Doppelbett nur quer passt: Der Mangel bleibt – mit Zentimetern und mit dem, was geprüft wurde."""
    lay = Layout(Raum("R", 2.2, 2.9, "schlafzimmer", 2.5, [tuer("unten", 0.1), fenster("oben", 0.5, 1.0)]), [bett(0, 0, 0, 1.4)], Bewohner())
    m = Merker()
    neu, erg = optimiere(lay, iterationen=300, neustarts=1, ausgabe=False, merker=m)[0]
    texte = kompromisse(neu, erg, m)
    assert texte and m.geprueft > 300
    assert any("Fenster: nur" in t and " cm" in t and "geprüften machbaren Anordnungen" in t for t in texte), texte


def test_kompromiss_vergleicht_mit_echter_alternative():
    """Der Merker behält die beste Anordnung ohne den Mangel – der Satz „sonst …“ beschreibt genau die."""
    schlecht, gut = zimmer(*SCHMAL, bett(3.2, 1.35, 180), tisch(1.8, 0.3, 180)), zimmer(*SCHMAL, bett(3.4, 1.85, 270), tisch(1.8, 0.3, 180))
    m = Merker()
    for lay in (schlecht, gut):
        m.sehen(lay, bewerte(lay), gesamtkosten(bewerte(lay)))
    assert "A01" in m.beste and m.beste["A01"][1].nach_name("Bett").rot == 270
    t = " ".join(kompromisse(schlecht, None, m))
    assert "Fenster: nur 29 cm" in t and ("sonst" in t or "schlechter" in t)


def test_ohne_suche_keine_behauptung():
    """Ohne Merker steht nur der Mangel da, nicht „nicht vermeidbar“ – das wäre erfunden."""
    t = " ".join(kompromisse(zimmer(*SCHMAL, bett(3.2, 1.35, 180))))
    assert "Fenster" in t and "sonst" not in t and "vermeidbar" not in t


def test_gutes_zimmer_ohne_kompromiss():
    assert kompromisse(zimmer(4.4, 4.0, [tuer("unten", 0.2), fenster("oben", 1.4)], bett(3.4, 2.5, 270, 1.4))) == []


# ------------------------------------------------------------------------------------------ 6. Geschätzte Tür
def test_angenommene_tuer_weicht_dem_moebel_aus():
    from fengshui.demo_zimmer import demo_vermessung
    from fengshui.foto3d import tuer_neben_moebel
    _, v, _ = demo_vermessung()
    raum = v.layout.raum
    raum.oeffnungen = [o for o in raum.oeffnungen if o.typ != "tuer"] + [Oeffnung("tuer", "links", 0.1, 0.9, geschaetzt=True)]
    v.kamera_pos, v.layout.moebel = (0.3, 0.7), [Moebel("kommode", 0.9, 0.45, 0.8, "Kommode", 1.2, 0.23, 0)]
    assert "Kommode" in tuer_neben_moebel(v)[0]
    t = raum.haupttuer
    assert t.von >= 0.44 and t.von <= v.kamera_pos[1] <= t.bis and bewerte(v.layout).strafen["H14"] == 0.0
    t.geschaetzt, t.von = False, 0.1                          # eine gesehene Tür wird nie verschoben
    assert tuer_neben_moebel(v) == [] and t.von == 0.1


def test_tuer_einfluss_prueft_andere_stellen():
    from fengshui.demo_zimmer import demo_vermessung
    _, v, _ = demo_vermessung()
    v.layout.moebel = []
    b, t = v.layout.raum.breite, v.layout.raum.tiefe
    leer = Layout(v.layout.raum, [], Bewohner())
    n, von, _ = tuer_einfluss(v, leer)
    assert von >= 2 and n == 0, "ein leeres Zimmer passt zu jeder Tür"
    voll = Layout(v.layout.raum, [Moebel("schrank", w, 0.6, 2.0, f"S{i}", x, y, r) for i, (w, x, y, r) in enumerate(
        [(b - 1.3, b / 2, t - 0.3, 180), (b - 1.3, b / 2, 0.3, 0), (t - 1.3, 0.3, t / 2, 90), (t - 1.3, b - 0.3, t / 2, 270)])], Bewohner())
    n, von, gruende = tuer_einfluss(v, voll)
    assert n >= 1 and len(gruende) == n


def test_merker_und_bericht_drehen_sich_mit():
    """Dieselbe Auskunft, egal wie das Zimmer im Plan liegt."""
    from stichproben import drehen, spiegeln
    lay = zimmer(*SCHMAL, bett(3.2, 1.35, 180), tisch(1.2, 0.3, 180))
    soll = sorted((w.name, round(w.ist, 2)) for w in pruefe(lay).wege + pruefe(lay).platz)
    for variante in (drehen(lay), drehen(drehen(lay)), spiegeln(lay)):
        a = pruefe(variante)
        ist = sorted((w.name, round(w.ist, 2)) for w in a.wege + a.platz)
        assert [n for n, _ in ist] == [n for n, _ in soll]
        assert all(abs(x - y) <= 0.03 for (_, x), (_, y) in zip(ist, soll)), (ist, soll)
        assert a.boden_anteil == pytest.approx(pruefe(lay).boden_anteil, abs=0.02)


def test_ohne_tuer_keine_wege_und_kein_absturz():
    a = pruefe(zimmer(4.0, 3.0, [fenster("oben", 1.0)], bett(1.0, 2.0, 180), tisch(3.0, 0.3, 180)))
    assert a.wege == [] and a.sitz == [] and len(a.platz) == 2 and alltag.kompromisse(zimmer(4.0, 3.0, [])) == []


def test_jeder_gemessene_mangel_steht_auch_in_den_kompromissen():
    """Schrank mit 52 cm statt 60 cm: klein, aber kein stiller Mangel – Tabelle, Regel und Meldung sagen dasselbe."""
    lay = zimmer(4.0, 4.0, [tuer("unten", 2.9)], Moebel("schrank", 1.5, 0.6, 2.0, "Schrank", 1.0, 3.7, 180),
                 Moebel("kommode", 0.9, 0.45, 0.8, "Kommode", 0.45, 3.4 - 0.52 - 0.225, 180))
    assert bewerte(lay).strafen["H06"] == 0.0 and 0 < bewerte(lay).strafen["A02"] < 0.3
    assert any("Schrank: nur 52 cm Platz" in t for t in kompromisse(lay))
    rng = random.Random(8)
    for typ, b, t, oe in ZIMMER:
        for _ in range(6):
            lay = zufallslayout(Layout(Raum(typ, b, t, typ, 2.5, oe), [m.kopie() for m in SETS[typ]], Bewohner()), rng)
            a, k = pruefe(lay), kompromisse(lay)
            assert len([x for x in k if x.startswith("⚠")]) == len(a.maengel())


def test_zwei_nachttische_auf_derselben_seite_stehen_nicht_ineinander():
    from fengshui.foto3d import moebel_verknuepfen
    lay = zimmer(3.3, 2.4, [tuer("links", 0.7)], bett(2.3, 1.9, 270, 0.9), Moebel("nachttisch", 0.4, 0.4, 0.5, "N1", 3.0, 1.2, 270),
                 Moebel("nachttisch", 0.3, 0.3, 0.5, "N2", 3.1, 1.0, 270))
    moebel_verknuepfen(lay)
    assert [lay.nach_name(n).gehoert_zu for n in ("N1", "N2")] == ["Bett", None]


def test_fest_haengender_fernseher_macht_das_zimmer_nicht_unmoeglich():
    """Ein gemessener Fernseher neben dem Fenster bleibt, wo er ist – sonst gälte jede Anordnung als „nicht machbar“ und der
    Bewohner zählte in der Suche gar nicht mehr."""
    lay = zimmer(4.4, 4.0, [tuer("unten", 0.2), fenster("rechts", 1.4)], bett(1.0, 2.5, 90, 1.4), Moebel("tv", 1.0, 0.08, 0.6, "TV", 4.36, 2.4, 270, haengt=True))
    tv = lay.nach_name("TV")
    tv.fest = False
    frei = bewerte(lay).strafen["H07"]
    tv.fest = True
    assert (not tv.ist_wandobjekt or frei == 1.0) and bewerte(lay).strafen["H07"] == 0.0


def test_moebel_quer_im_raum_braucht_90_cm_daneben():
    """Nicht nur Betten: Was den Raum teilt, lässt daneben 90 cm frei – oder es steht als Kompromiss da."""
    def quer(b, m):
        lay = zimmer(5.0, b, [tuer("links", 0.1)], m)
        return pruefe(lay).quer, bewerte(lay).strafen["A03"]
    eng, strafe_eng = quer(2.8, bett(2.5, 1.8, 180, 1.4))
    assert eng[0].ist == pytest.approx(0.8) and 0.1 < strafe_eng < 0.3
    assert quer(3.2, bett(2.5, 2.2, 180, 1.4)) == ([], 0.0)
    assert quer(2.8, bett(4.0, 2.1, 270, 1.4))[0] == [], "längs in der Ecke teilt nichts"
    assert quer(2.4, Moebel("schrank", 1.7, 0.6, 2.0, "Schrank", 2.5, 1.55, 90))[0][0].name == "Schrank"
    lay = zimmer(5.0, 2.8, [tuer("links", 0.1)], bett(2.5, 1.8, 180, 1.4))
    assert any("Bett steht quer im Raum: daneben bleiben 80 cm (besser 90 cm)" in t for t in kompromisse(lay))


def test_kein_mangel_ohne_regel_und_keine_regel_ohne_mangel():
    """Tabelle und Suche rechnen mit denselben Grenzen – auch bei Grenzfällen wie 88 cm statt 90 cm."""
    rng = random.Random(21)
    for typ, b, t, oe in ZIMMER:
        for _ in range(25):
            lay = zufallslayout(Layout(Raum(typ, b, t, typ, 2.5, oe), [m.kopie() for m in SETS[typ]], Bewohner()), rng)
            a, e = pruefe(lay), bewerte(lay)
            schlecht = [p for p in a.platz if not p.ok]
            assert not schlecht or max(e.strafen[r] for r in ("A02", "H05", "H06")) > 0, schlecht
            assert not a.quer or e.strafen["A03"] > 0
            assert any(not s.ok for s in a.sitz) == any(x.alltag > 0 for x in e.befunde["K03"])


def test_hindernis_aus_dem_foto_wiegt_mehr_als_jeder_alltags_mangel():
    """Für einen freien Weg darf kein Schrank in einen Pfosten gestellt werden (Kinderzimmer-Szenario, Dez. 2026)."""
    from fengshui.bewertung import HART_SOCKEL
    from fengshui.einrichten import WAND_STRAFE
    assert sum(r.gewicht for r in REGELN if r.kategorie == "alltag") + 3 * 30 < WAND_STRAFE < HART_SOCKEL
