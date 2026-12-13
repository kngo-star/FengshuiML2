"""Raumform nachfragen (Optionen fürs Antippen), unplausible Foto-Möbel, kein sinnloses Weglassen."""
import os

from fengshui.demo_zimmer import demo_vermessung
from fengshui.einrichten import einrichten
from fengshui.modell import Bewohner, Layout, Moebel, Oeffnung, Raum
from fengshui.raumform import ausserhalb_raster, flaeche
from fengshui.raumform_wahl import _ecke_ausschneiden, anwenden, optionen, vorschauen


def test_ecke_ausschneiden_ergibt_l_form():
    for ecke in ((0.0, 0.0), (5.0, 0.0), (0.0, 4.0), (5.0, 4.0)):
        poly = _ecke_ausschneiden(5.0, 4.0, ecke)
        assert len(poly) == 6
        assert abs(flaeche(poly) - (20.0 - 1.25 * 1.0)) < 1e-6, ecke      # 25 % je Seite: 1,25 × 1,0 m


def test_optionen_links_und_rechts_neben_der_kamera(tmp_path):
    _, v, _ = demo_vermessung()
    o = optionen(v)
    assert o[0]["id"] == "gemessen" and o[0]["umriss"] == []
    assert {x["id"] for x in o[1:]} == {"ecke_links", "ecke_rechts"}
    bilder = vorschauen(v, str(tmp_path))
    assert len(bilder) == len(o) and all(os.path.exists(p) for p, _, _ in bilder)


def test_gewaehlte_form_sperrt_die_ecke():
    _, v, _ = demo_vermessung()
    wahl = next(x for x in optionen(v) if x["id"] == "ecke_rechts")
    anwenden(v, wahl)
    r = v.layout.raum
    assert r.umriss == wahl["umriss"] and any("Raumform von dir gewählt" in h for h in v.hinweise)
    g = v.hindernis_raster(0.1)
    assert (g & ausserhalb_raster(r, *g.shape, 0.1)).sum() == ausserhalb_raster(r, *g.shape, 0.1).sum() > 0
    anwenden(v, optionen(v)[0])                                  # „so wie gemessen“ ändert nichts
    assert r.umriss == wahl["umriss"]


def test_vorhandenes_stueck_mit_regelverstoss_streicht_nichts():
    """Ein festes Stück (aus dem Foto), das eine harte Regel verletzt, darf nicht dazu führen, dass Runde um Runde
    neue Möbel gestrichen werden (Foto „leerer Raum“: falscher Schreibtisch → 11 Stücke weg)."""
    raum = Raum("Test", 5.0, 4.2, raumtyp="schlafzimmer",
                oeffnungen=[Oeffnung("tuer", "unten", 0.1, 0.9, haupttuer=True),
                            Oeffnung("fenster", "rechts", 1.5, 1.4, bruestung=0.9, hoehe=1.3)])
    tisch = Moebel("schreibtisch", breite=1.2, tiefe=0.5, hoehe=0.75, name="Schreibtisch")
    tisch.rot, tisch.x, tisch.y, tisch.fest = 180, 2.5, 4.2 - 0.25, True
    stuhl_weg = Moebel("kommode", breite=1.2, tiefe=0.45, hoehe=0.9, name="Kommode alt")
    stuhl_weg.rot, stuhl_weg.x, stuhl_weg.y, stuhl_weg.fest = 180, 2.5, 4.2 - 0.5 - 0.25, True   # Stuhlplatz zu
    e = einrichten(Layout(raum, [tisch, stuhl_weg], Bewohner()), seed=1, ausgabe=False, iterationen=600,
                   neustarts=2)
    assert any("vorhandenes Stück" in h for h in e.hinweise)
    assert len(e.weggelassen) <= 3, e.weggelassen                # vorher: alles bis aufs Bett gestrichen
    assert e.layout.nach_name("Bett") and e.layout.nach_name("Kleiderschrank")
    harte = [b for rg in e.ergebnis.regeln if rg.kategorie == "hart" for b in e.ergebnis.befunde[rg.id]]
    assert all(b.moebel in ("Schreibtisch", "Kommode alt") for b in harte)
