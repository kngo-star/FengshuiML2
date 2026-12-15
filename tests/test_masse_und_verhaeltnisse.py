"""Stimmen Zimmer, Bett und Möbel in Metern – und welche Seite ist schuld, wenn nicht (KI oder Code)?

Alles hier läuft OHNE Foto und ohne KI-Modelle: synthetische Räume mit bekannten Maßen (fengshui/synthetik.py)."""
import math

import pytest

from fengshui.modell import Moebel, Oeffnung, Raum
from fengshui.moebelmasse import TEILSTUECK, bett_daten, bettmass, mass_aus_messung, masse
from fengshui.synthetik import Szene, messen, szenen

SZENEN = {s.name: s for s in szenen()}
UNENTSCHEIDBAR = "Bett am Bildrand"


@pytest.fixture(scope="module")
def messungen():
    return {n: messen(s) for n, s in SZENEN.items()}


# ------------------------------------------------------------------------------------------ Raum und Bett
@pytest.mark.parametrize("name", [n for n in SZENEN if n != UNENTSCHEIDBAR])
def test_raum_und_bett_in_echter_groesse(messungen, name):
    """Gemeldet: „Bett zu klein, Zimmermaße stimmen nicht“. Raum ±15 cm, Bett ±10 cm, Drehung genau."""
    m = messungen[name]
    for gemessen, wahr in zip(m.raum_masse, (m.szene.raum.breite, m.szene.raum.tiefe)):
        assert gemessen == pytest.approx(wahr, abs=0.15)
    bett = next(a for a in m.abweichungen if a.wahr.typ == "bett")
    assert bett.gemessen is not None
    assert bett.gemessen.breite == pytest.approx(bett.wahr.breite, abs=0.10)
    assert bett.gemessen.tiefe == pytest.approx(bett.wahr.tiefe, abs=0.10)
    assert bett.gemessen.rot % 360 == bett.wahr.rot % 360


def test_alle_gesehenen_moebel_kommen_im_grundriss_an(messungen):
    """Gemeldet: „Schränke und kleine Tische fehlen“ – was erkannt ist, darf der Code nicht verlieren."""
    for name, m in messungen.items():
        assert [a.name for a in m.abweichungen if a.gemessen is None] == [], name


def test_bett_verhaeltnis_zum_zimmer(messungen):
    """Im kleinen Zimmer belegt das 160er-Bett rund 40 % der Fläche – genau das muss auch herauskommen."""
    m = messungen["Kleines Zimmer"]
    bett = next(a for a in m.abweichungen if a.wahr.typ == "bett")
    anteil = bett.gemessen.breite * bett.gemessen.tiefe / (m.raum_masse[0] * m.raum_masse[1])
    wahr = bett.wahr.breite * bett.wahr.tiefe / (m.szene.raum.breite * m.szene.raum.tiefe)
    assert anteil == pytest.approx(wahr, abs=0.04)


def test_unentscheidbares_bett_wird_gemeldet_statt_geraten(messungen):
    b = next(x for x in messungen[UNENTSCHEIDBAR].vermessung.layout.moebel if x.typ == "bett")
    assert "richtung" in b.unsicher


@pytest.mark.parametrize("wand, x, y, rot", [("oben", 2.2, 3.0, 180), ("rechts", 3.2, 2.4, 270), ("links", 1.0, 2.7, 90)])
def test_bett_an_jeder_wand(wand, x, y, rot):
    """Länge und Breite dürfen nie vertauscht sein, egal an welcher Wand das Kopfende steht."""
    s = Szene(f"Kopf {wand}", Raum("R", 4.2, 4.0, "schlafzimmer", 2.5,
                                   [Oeffnung("fenster", "rechts", 0.4, 0.8, bruestung=0.9, hoehe=1.2)]),
              [Moebel("bett", 1.4, 2.0, 0.5, name="Bett", x=x, y=y, rot=rot)],
              kamera=(3.8, 0.35, 1.5) if wand == "links" else (0.4, 0.35, 1.5), ziel=(2.1, 2.6, 0.5), kopfteil=0.4)
    m = messen(s)
    b = m.abweichungen[0].gemessen
    assert b.breite == pytest.approx(1.4, abs=0.12) and b.tiefe == pytest.approx(2.0, abs=0.12)
    assert b.rot % 360 == rot


@pytest.mark.parametrize("breite", [1.6, 1.85])
@pytest.mark.parametrize("kam_x", [0.35, 4.05])
def test_breites_bett_ohne_kopfteil_wird_nicht_um_90_grad_gedreht(breite, kam_x):
    """Gefunden mit fotorealistischen Blender-Zimmern: 180 × 200 ist fast quadratisch, der Code entschied nach der
    Blickrichtung und lag in 3 von 6 Zimmern falsch. Die Nachttische zeigen eindeutig, wo der Kopf liegt."""
    x = 2.2
    s = Szene("breit", Raum("R", 4.4, 3.9, "schlafzimmer", 2.5, [Oeffnung("fenster", "links", 1.0, 1.2, bruestung=0.9, hoehe=1.3)]),
              [Moebel("bett", breite, 2.0, 0.5, name="Bett", x=x, y=2.9, rot=180)]
              + [Moebel("nachttisch", 0.45, 0.4, 0.5, name=n, x=x + v * (breite / 2 + 0.25), y=3.7, rot=180) for n, v in (("L", -1), ("R", 1))],
              kamera=(kam_x, 0.35, 1.5), ziel=(2.2, 2.4, 0.5))
    b = next(a for a in messen(s).abweichungen if a.wahr.typ == "bett").gemessen
    assert b.rot % 360 == 180
    assert b.breite == pytest.approx(breite, abs=0.12) and b.tiefe == pytest.approx(2.0, abs=0.12)


def test_kissen_sind_kein_hocker():
    from fengshui.foto3d import maske_aus_erkennung, vermesse
    from fengshui.synthetik import _umrisse, rendern
    from fengshui.foto import Erkennung
    s = SZENEN["Doppelbett 180"]
    rgb, tiefe, kam, erk = rendern(s)
    bett = next(e for e in erk if e.typ == "bett")
    x1, y1, x2, y2 = bett.box
    box = (x1 + .35 * (x2 - x1), y1 + .45 * (y2 - y1), x1 + .6 * (x2 - x1), y1 + .6 * (y2 - y1))
    kissen = Erkennung("hocker", "stool", 0.5, box, [[box[0], box[1]], [box[2], box[1]], [box[2], box[3]], [box[0], box[3]]])
    maske = maske_aus_erkennung(bett, rgb.shape[1], rgb.shape[0])          # das Kissen fehlt in der Bettmaske
    maske[:int(box[3]) + 4, int(box[0]) - 3:int(box[2]) + 4] = False
    bett.polys = tuple(_umrisse(maske))
    bett.poly = max(bett.polys, key=len)
    v = vermesse(rgb.shape[:2], tiefe, kam, erk + [kissen], "schlafzimmer", kamera_in_ecke=True, foto_von_tuer=True, randobjekte_fest=False)
    assert not any(m.typ == "hocker" for m in v.layout.moebel) and "Bett" in kissen.verworfen


def test_halb_verdecktes_kinderbett_bleibt_schmal():
    assert bettmass(2.0, 0.6, False, True, kinderzimmer=True).matratze[0] == 0.9
    assert bettmass(2.0, 0.6, False, True).matratze[0] == 1.4


def test_kopfteil_verkleinert_den_raum_nicht():
    """Früher zählte das Kopfteil als Liegehöhe: der Maßstab schrumpfte und mit ihm das ganze Zimmer (auf 86 %)."""
    raeume = []
    for kopfteil in (0.0, 0.45, 0.8):
        s = SZENEN["Doppelbett 180"]
        raeume.append(messen(Szene(s.name, s.raum, s.moebel, s.kamera, s.ziel, s.blickwinkel, kopfteil)).raum_masse)
    for r in raeume[1:]:
        assert r == pytest.approx(raeume[0], abs=0.08)


# ------------------------------------------------------------------------------------------ Möbelmaße
def test_moebelmasse_widerspruchsfrei():
    from fengshui.foto import STANDARD_MASSE
    for typ, std in STANDARD_MASSE.items():
        m = masse(typ)
        if m is None:
            continue
        for spanne in (m.breite, m.tiefe, m.hoehe):
            assert 0 < spanne.klein <= spanne.typisch <= spanne.gross, typ
        if typ not in ("bett", "etagenbett"):
            assert m.breite.klein - 1e-6 <= std[0] <= m.breite.gross + 1e-6, f"{typ}: Standardbreite passt nicht"


def test_verdeckte_kante_ist_untergrenze():
    sp = masse("schrank").tiefe
    assert mass_aus_messung(0.20, sp, verdeckt=True) >= sp.klein               # nur ein Streifen zu sehen
    assert mass_aus_messung(sp.typisch, sp, verdeckt=False) == pytest.approx(sp.typisch, abs=0.02)


@pytest.mark.parametrize("laengs, quer, erwartet", [(1.97, 0.92, 0.9), (2.03, 1.38, 1.4), (1.96, 1.63, 1.6), (2.05, 1.84, 1.8)])
def test_bett_bekommt_echte_matratzengroesse(laengs, quer, erwartet):
    b = bettmass(laengs, quer, False, False)
    assert b.matratze[0] == pytest.approx(erwartet) and 1.9 <= b.laenge <= 2.2
    assert b.matratze[0] in bett_daten()["matratzenbreiten"]


def test_halb_verdecktes_bett_bleibt_in_voller_laenge():
    b = bettmass(1.2, 1.4, laengs_verdeckt=True, quer_verdeckt=False)
    assert b.laenge >= 1.9
    assert 0 < TEILSTUECK < 1


# ------------------------------------------------------------------------------------------ OpenCV „Pixel pro cm“
def test_pixel_pro_cm_versagt_mit_perspektive():
    """Warum die Referenz-Repos (object-size, Measuring-Size-of-Objects) hier nicht reichen: EIN Maßstab fürs ganze
    Bild gilt nur in einer Ebene quer zur Kamera. Zwei gleich breite Möbel in 1,5 m und 4 m Abstand wirken verschieden."""
    f = 700.0                                                     # Pixel (typisches Handyfoto, 960 px breit)
    nah, fern = f * 0.9 / 1.5, f * 0.9 / 4.0                       # je 90 cm breit
    px_pro_cm = nah / 90
    assert fern / px_pro_cm < 0.5 * 90                             # das hintere Möbel würde auf unter die Hälfte schrumpfen
    assert math.isclose(fern * 4.0 / f, 0.9)                       # mit Tiefe stimmt das Maß wieder
