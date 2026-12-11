"""
Tests für die Foto-Pipeline ohne KI-Modelle:
- Beistell-/Couchtische werden nur angebunden, wenn sie wirklich am Sofa bzw. Bett stehen
  (Fehlerbild aus einem echten Foto: Beistelltisch am Bett als „Couchtisch“ erkannt → wanderte aufs Bett).
- Diagnose-Dateien (Erkennungsbild, Erkennungen, Grundriss-Code) werden geschrieben und sind lauffähig.
"""
import json
import os
import tempfile

from fengshui.foto3d import moebel_verknuepfen
from fengshui.modell import Bewohner, Layout, Moebel, Oeffnung, Raum
from fengshui.optimierer import korrigiere


def _studio(*moebel):
    raum = Raum("Studio", 4.1, 3.4, raumtyp="studio", oeffnungen=[
        Oeffnung("tuer", "oben", 0.0, 0.9), Oeffnung("fenster", "unten", 0.0, 1.7, bruestung=0.0)])
    return Layout(raum, list(moebel), Bewohner())


def test_beistelltisch_am_bett_wird_nachttisch():
    lay = _studio(Moebel("bett", 1.4, 2.0, 0.5, "Bett", x=0.71, y=1.35, rot=0),
                  Moebel("sofa", 1.6, 0.85, 0.8, "Sofa", x=3.26, y=0.44, rot=0),
                  Moebel("couchtisch", 0.45, 0.45, 0.55, "Couchtisch", x=1.66, y=0.6, rot=0, rund=True))
    moebel_verknuepfen(lay)
    tisch = lay.nach_name("Couchtisch")
    assert tisch.typ == "nachttisch" and tisch.gehoert_zu == "Bett" and tisch.seite == "rechts"


def test_couchtisch_vor_dem_sofa_bleibt_am_sofa():
    lay = _studio(Moebel("sofa", 1.6, 0.85, 0.8, "Sofa", x=3.26, y=0.44, rot=0),
                  Moebel("couchtisch", 0.6, 0.6, 0.45, "Couchtisch", x=3.26, y=1.6, rot=0))
    moebel_verknuepfen(lay)
    t = lay.nach_name("Couchtisch")
    assert t.typ == "couchtisch" and t.gehoert_zu == "Sofa" and t.seite == "vorne"


def test_weit_entfernte_tische_bleiben_frei():
    lay = _studio(Moebel("bett", 1.4, 2.0, 0.5, "Bett", x=0.71, y=1.35, rot=0),
                  Moebel("sofa", 1.6, 0.85, 0.8, "Sofa", x=3.26, y=0.44, rot=0),
                  Moebel("couchtisch", 0.6, 0.6, 0.45, "Couchtisch", x=2.6, y=2.9, rot=0),
                  Moebel("nachttisch", 0.45, 0.45, 0.55, "Nachttisch", x=3.8, y=3.1, rot=0))
    moebel_verknuepfen(lay)
    assert lay.nach_name("Couchtisch").gehoert_zu is None
    assert lay.nach_name("Nachttisch").gehoert_zu is None


def test_korrektur_schiebt_beistelltisch_nicht_aufs_bett():
    lay = _studio(Moebel("bett", 1.4, 2.0, 0.5, "Bett", x=0.71, y=1.35, rot=0),
                  Moebel("sofa", 1.6, 0.85, 0.8, "Sofa", x=3.26, y=0.44, rot=0),
                  Moebel("couchtisch", 0.45, 0.45, 0.55, "Couchtisch", x=1.66, y=0.6, rot=0, rund=True))
    moebel_verknuepfen(lay)
    neu, e_neu, aenderungen, _ = korrigiere(lay, iterationen=400, neustarts=1, ausgabe=False, seed=3)
    tisch, bett = neu.nach_name("Couchtisch"), neu.nach_name("Bett")
    from fengshui.geometrie import ueberlappung
    assert ueberlappung(tisch.rechteck, bett.rechteck) < 0.01
    # früher: „Couchtisch: 1,7 m verschieben – weil: wandert mit Sofa“, obwohl das Sofa gar nicht umzog
    assert not any(a.name == "Couchtisch" and "wandert mit Sofa" in a.gruende for a in aenderungen)


def test_diagnose_dateien():
    from fengshui.demo_zimmer import demo_vermessung, leeres_zimmer, demo_raum
    from fengshui.foto_korrektur import _diagnose_speichern
    rgb, v, _ = demo_vermessung("schlafzimmer")
    _, _, _, erk, _ = leeres_zimmer(demo_raum("schlafzimmer"))
    with tempfile.TemporaryDirectory() as ordner:
        d = {k: os.path.join(ordner, f"t_{k}{e}") for k, e in
             (("erkennung", ".jpg"), ("erkennungen", ".json"), ("grundriss_code", ".py"))}
        _diagnose_speichern("egal.jpg", rgb, erk, v, d)
        assert os.path.getsize(d["erkennung"]) > 1000
        with open(d["erkennungen"], encoding="utf-8") as f:
            assert len(json.load(f)["erkennungen"]) == len(erk)
        ns = {}
        with open(d["grundriss_code"], encoding="utf-8") as f:
            exec(f.read(), ns)                   # der Grundriss-Code muss lauffähig sein
        assert ns["layout"].raum.breite == v.layout.raum.breite


def test_echtes_foto_beistelltisch_neben_sofa_und_bett():
    """Grundriss genau so, wie ihn die App aus einem echten Studio-Foto vermessen hat (Tiefe zu kurz, darum
    überlappen Bett, Sofa und Tisch). Der Tisch steht seitlich vom Sofa, direkt am Bett → Nachttisch."""
    raum = Raum("Zimmer (aus Foto)", 4.18, 2.48, hoehe=2.74, raumtyp="studio")
    lay = Layout(raum, [
        Moebel("bett", 1.81, 2.0, 0.63, "Bett", x=2.65, y=1.005, rot=0),
        Moebel("sofa", 1.47, 0.98, 0.91, "Sofa", x=2.76, y=1.985, rot=180),
        Moebel("schreibtisch", 0.72, 0.63, 0.75, "Schreibtisch", x=0.95, y=2.16, rot=180),
        Moebel("couchtisch", 0.6, 0.75, 0.57, "Couchtisch", x=3.8, y=1.485, rot=270),
        Moebel("pflanze", 0.7, 0.68, 0.93, "Pflanze", x=3.825, y=2.135, rot=180, rund=True),
    ], Bewohner())
    moebel_verknuepfen(lay)
    t = lay.nach_name("Couchtisch")
    assert t.typ == "nachttisch" and t.gehoert_zu == "Bett"


def test_bildwinkel_aus_raummassen():
    """Foto ohne Kameradaten: falscher Bildwinkel verzerrt Breite : Tiefe. Mit beiden Maßen wird er gefunden."""
    from fengshui.demo_zimmer import demo_raum, leeres_zimmer
    from fengshui.foto3d import bildwinkel_aus_massen, kamera_mit_bildwinkel, vermesse
    rgb, tiefe, kam, erk, wahr = leeres_zimmer(demo_raum("wohnzimmer"))
    falsch = kamera_mit_bildwinkel(kam, 60)
    v_falsch = vermesse(rgb.shape[:2], tiefe, falsch, erk, "wohnzimmer")
    assert abs(v_falsch.layout.raum.breite - wahr.breite) > 0.5          # sichtbar verzerrt
    winkel, _, v = bildwinkel_aus_massen(rgb.shape[:2], tiefe, falsch, erk, wahr.breite, wahr.tiefe,
                                         raumtyp="wohnzimmer")
    assert abs(winkel - 82) <= 3
    assert abs(v.layout.raum.breite - wahr.breite) < 0.25 and abs(v.layout.raum.tiefe - wahr.tiefe) < 0.25


def test_foto_korrigieren_mit_tuer_angabe():
    """„Zimmer verbessern“ nimmt die Tür-Angabe wie „Leeres Zimmer einrichten“ (hier: links im Bild)."""
    import tempfile
    from PIL import Image
    from fengshui.demo_zimmer import demo_vermessung
    from fengshui.einrichten import tuer_orte_waende
    from fengshui.foto_korrektur import foto_korrigieren
    from fengshui.modell import Moebel
    rgb, v, _ = demo_vermessung("schlafzimmer")
    v.layout.moebel.append(Moebel("bett", 1.6, 2.0, 0.5, "Bett", x=1.5, y=1.5, rot=0))
    with tempfile.TemporaryDirectory() as ordner:
        pfad = os.path.join(ordner, "demo.jpg")
        Image.fromarray(rgb).save(pfad)
        wand = tuer_orte_waende(v)["links"]
        r = foto_korrigieren(pfad, "schlafzimmer", ausgabe_ordner=ordner, vermessung=(v, []),
                             tuer="links", tuer_lage="mitte", zeigen=False)
    tueren = r["vermessung"].layout.raum.tueren
    assert len(tueren) == 1 and tueren[0].wand == wand


def test_doppelte_foto_hinweise_nur_einmal():
    from fengshui.analyse import analysiere
    from fengshui.bewertung import bewerte
    from tests.test_regeln import bett, layout, raum
    lay = layout(raum(), bett())
    e = bewerte(lay)
    h = [("✗", "F05", "Pflanze direkt am Bett"), ("✗", "F05", "Pflanze direkt am Bett")]
    a = analysiere(lay, e, lay, e, [], h)
    assert len(a.foto_hinweise) == 1


def _studio_mit_glasfront():
    """Studio wie auf dem echten Foto: breite Glasfront (Balkontür bis zum Boden) an der hinteren Wand,
    Sofa und Bett davor, Zimmertür hinter der Kamera."""
    raum = Raum("Studio", 4.1, 3.4, raumtyp="studio", oeffnungen=[
        Oeffnung("balkontuer", "oben", 1.6, 2.3, bruestung=0.0, hoehe=2.2)])
    return Layout(raum, [
        Moebel("sofa", 1.6, 0.85, 0.8, "Sofa", x=0.85, y=2.9, rot=180),
        Moebel("bett", 1.4, 2.0, 0.5, "Bett", x=3.38, y=1.35, rot=180),
    ], Bewohner())


def test_balkontuer_ist_keine_zimmertuer():
    lay = _studio_mit_glasfront()
    assert lay.raum.tueren and not lay.raum.zimmertueren          # Durchgang ja, Zimmertür nein
    lay.raum.oeffnungen.append(Oeffnung("tuer", "unten", 0.1, 0.9))
    assert lay.raum.haupttuer.typ == "tuer"                        # Kommandoposition misst zur Zimmertür


def test_tuer_hinter_kamera_trotz_erkannter_balkontuer():
    from types import SimpleNamespace
    from fengshui.einrichten import tuer_hinter_kamera
    lay = _studio_mit_glasfront()
    v = SimpleNamespace(layout=lay, kamera_blick=(0.0, 1.0), kamera_pos=(0.5, 0.2), hinweise=[])
    assert tuer_hinter_kamera(v)                                   # früher: False, weil die Balkontür „zählte“
    assert [t.wand for t in lay.raum.zimmertueren] == ["unten"]


def test_breite_balkontuer_sperrt_nur_einen_fluegel():
    """Nur ein Flügel schwenkt auf. Steht an einem Ende nichts, ist der Aufschlag frei (vorher: ganze Glasfront
    0,9 m tief gesperrt → Sofa, Bett, Tisch „im Aufschlag“ → keine gültige Lösung, Score blieb gleich)."""
    from fengshui.regeln import REGELN
    h03 = next(r for r in REGELN if r.id == "H03")
    lay = _studio_mit_glasfront()
    lay.moebel.append(Moebel("couchtisch", 0.6, 0.6, 0.45, "Couchtisch", x=1.9, y=3.0, rot=0))
    assert h03.pruefe(lay) == []                                   # rechtes Ende (am Bett vorbei) ist frei
    lay.moebel.append(Moebel("pflanze", 0.5, 0.5, 1.2, "Pflanze", x=3.6, y=3.1, rot=0, rund=True))
    assert len(h03.pruefe(lay)) == 1                               # jetzt ist an jedem Ende etwas im Weg
