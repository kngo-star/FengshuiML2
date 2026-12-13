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
    r_falsch = v_falsch.layout.raum                                       # sichtbar verzerrt (Breite : Tiefe)
    assert max(abs(r_falsch.breite - wahr.breite), abs(r_falsch.tiefe - wahr.tiefe)) > 0.5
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


# ---------------------------------------------------------------- am Bildrand angeschnittene Möbel
def _foto_mit_angeschnittenem_bett(randobjekte_fest):
    from fengshui.demo_zimmer import demo_raum, leeres_zimmer
    from fengshui.foto import Erkennung
    from fengshui.foto3d import vermesse
    rgb, tiefe, kam, erk, _ = leeres_zimmer(demo_raum("schlafzimmer"))
    H, W = rgb.shape[:2]
    x1, y1, x2, y2 = 0, int(H * 0.6), int(W * 0.45), H - 1          # berührt linken und unteren Rand
    bett = Erkennung("bett", "bed", 0.8, (x1, y1, x2, y2), poly=[[x1, y1], [x2, y1], [x2, y2], [x1, y2]])
    v = vermesse(rgb.shape[:2], tiefe, kam, erk + [bett], "schlafzimmer", kamera_in_ecke=True,
                 randobjekte_fest=randobjekte_fest)
    return rgb, v


def test_angeschnittenes_bett_darf_beim_verbessern_umziehen():
    """Echtes Fehlerbild: Bett, Schreibtisch und Stuhl ragten aus dem Foto → alle „fest“ → der Optimierer
    durfte nur Sofa und Pflanze schieben, der Score blieb praktisch gleich."""
    _, v = _foto_mit_angeschnittenem_bett(randobjekte_fest=True)
    bett = v.layout.nach_name("Bett")
    assert bett.angeschnitten and bett.fest                      # alter Weg (z. B. reine Analyse) bleibt
    _, v = _foto_mit_angeschnittenem_bett(randobjekte_fest=False)
    bett = v.layout.nach_name("Bett")
    assert bett.angeschnitten and not bett.fest
    assert any("im Foto nur als Umriss" in h for h in v.hinweise)


def test_angeschnittenes_bett_im_foto_nur_als_umriss():
    """Ein halbes Bett auszuschneiden und woanders einzusetzen sähe kaputt aus – es wird nur angedeutet."""
    from fengshui.foto_korrektur import korrigiere_foto
    from fengshui.optimierer import Aenderung
    rgb, v = _foto_mit_angeschnittenem_bett(randobjekte_fest=False)
    neu = v.layout.kopie()
    b_alt, b_neu = v.layout.nach_name("Bett"), neu.nach_name("Bett")
    b_neu.y -= 0.5                                                # kleine Verschiebung ohne Drehung
    a = Aenderung("Bett", "bett", (b_alt.x, b_alt.y), (b_neu.x, b_neu.y), b_alt.rot, b_neu.rot)
    from fengshui import foto_korrektur
    retusche = []
    original = foto_korrektur.luecke_fuellen
    foto_korrektur.luecke_fuellen = lambda *args, **kw: retusche.append(1) or original(*args, **kw)
    try:
        korr, erkl, legende = korrigiere_foto(rgb, v, neu, [a], fuellen="opencv")
    finally:
        foto_korrektur.luecke_fuellen = original
    assert "nur als Umriss" in legende[0]
    assert not retusche              # weder ausgeschnitten noch alte Stelle wegretuschiert – das Bett bleibt im Foto


def test_studio_mit_angeschnittenem_bett_wird_deutlich_besser():
    """Nachbau von Aminas Studio (4,1 × 3,4 m, Glasfront oben, Tür unten links): Bett und Schreibtisch
    sind im Foto angeschnitten. Dürfen sie umziehen, steigt der Score deutlich."""
    def lay():
        raum = Raum("Studio", 4.1, 3.4, raumtyp="studio", oeffnungen=[
            Oeffnung("balkontuer", "oben", 1.6, 2.3, bruestung=0.0, hoehe=2.2), Oeffnung("tuer", "unten", 0.0, 0.9)])
        return Layout(raum, [
            Moebel("bett", 1.6, 2.0, 0.5, "Bett", x=2.45, y=1.3, rot=0, angeschnitten=True),
            Moebel("sofa", 1.9, 0.85, 0.8, "Sofa", x=2.55, y=2.6, rot=180),
            Moebel("schreibtisch", 0.7, 0.6, 0.75, "Schreibtisch", x=0.9, y=2.85, rot=180, angeschnitten=True),
            Moebel("couchtisch", 0.6, 0.6, 0.45, "Couchtisch", x=3.8, y=2.1),
            Moebel("pflanze", 0.6, 0.6, 1.2, "Pflanze", x=3.75, y=2.95, rund=True)], Bewohner())
    gesperrt = lay()
    for m in gesperrt.moebel:
        m.fest = m.angeschnitten
    _, e_gesperrt, _, e0 = korrigiere(gesperrt, iterationen=1500, neustarts=3, ausgabe=False, seed=5)
    neu, e_frei, aend, _ = korrigiere(lay(), iterationen=1500, neustarts=3, ausgabe=False, seed=5)
    assert e_frei.score > e_gesperrt.score + 10
    assert any(a.name in ("Bett", "Schreibtisch") for a in aend)


# ---------------------------------------------------------------- bekannte Raummaße (Fehlerbild 11. Dezember)
def test_bekannte_masse_werden_nicht_von_kamerahoehe_ueberschrieben():
    """Echtes Fehlerbild: 4,1 × 3,4 m eingegeben, vermessen wurden 2,03 × 1,60 m. Das Einrechnen der Maße hat die
    Tiefenkarte gestreckt – die zweite Vermessung fand die Kamerahöhe dann „unplausibel“ und normierte zurück."""
    from fengshui.demo_zimmer import demo_raum, leeres_zimmer
    from fengshui.foto3d import boden_skala_aus_massen, foto_masse, vermesse
    rgb, tiefe, kam, erk, _ = leeres_zimmer(demo_raum("schlafzimmer"))
    tiefe = tiefe * 0.5                                    # Tiefenmodell schätzt alles halb so weit
    v = vermesse(rgb.shape[:2], tiefe, kam, erk, "schlafzimmer")
    quer, laengs = foto_masse(v)
    ziel_quer, ziel_laengs = quer * 1.6, laengs * 1.3       # die Person kennt die echten (größeren) Maße
    skala = boden_skala_aus_massen(v, ziel_quer, ziel_laengs)
    v2 = vermesse(rgb.shape[:2], tiefe, kam, erk, "schlafzimmer", boden_skala=skala)
    q2, l2 = foto_masse(v2)
    assert abs(q2 - ziel_quer) < 0.1 and abs(l2 - ziel_laengs) < 0.1, (q2, l2, ziel_quer, ziel_laengs)
    assert abs(v2.kamerahoehe - v.kamerahoehe) < 0.05     # Höhen bleiben plausibel
    # Rückprojektion ins Foto bleibt stimmig: der Kamerastandort landet wieder genau bei der Kamera
    import numpy as np
    assert np.linalg.norm(v2.raum_zu_kamera(*v2.kamera_pos, v2.kamerahoehe)) < 0.02


def test_foto_breite_richtet_sich_nach_der_blickrichtung():
    """Die Raumachsen folgen den Wänden. Blickt die Kamera entlang x, ist „Breite im Foto“ die y-Ausdehnung."""
    from types import SimpleNamespace
    from fengshui.foto3d import boden_skala_aus_massen, foto_masse
    raum = SimpleNamespace(breite=2.03, tiefe=1.6)
    v = SimpleNamespace(layout=SimpleNamespace(raum=raum), kamera_blick=(0.95, 0.3))   # schaut nach „rechts“
    assert foto_masse(v) == (1.6, 2.03)
    sx, sy = boden_skala_aus_massen(v, 4.1, 3.4)          # 4,1 m quer im Foto, 3,4 m in die Tiefe
    assert abs(2.03 * sx - 3.4) < 1e-9 and abs(1.6 * sy - 4.1) < 1e-9
    v.kamera_blick = (0.2, 0.98)                          # schaut nach „oben“
    sx, sy = boden_skala_aus_massen(v, 4.1, 3.4)
    assert abs(2.03 * sx - 4.1) < 1e-9 and abs(1.6 * sy - 3.4) < 1e-9


def test_massstab_stimmen_und_heizkoerper():
    """Maßstab aus mehreren Bezugsgrößen: gewichteter Median, Kamerahöhe gleitend, Heizkörper bleibt frei."""
    from fengshui.foto3d import gewichteter_median, kamerahoehe_ziel
    assert gewichteter_median([]) == 1.0
    assert abs(gewichteter_median([("a", 0.7, 1.0)]) - 0.7) < 1e-9
    zwei = gewichteter_median([("Kamera", 0.51, 1.0), ("Tisch", 0.85, 1.0)])     # Widerspruch → Mittel
    assert 0.6 < zwei < 0.7
    drei = gewichteter_median([("Kamera", 0.73, 1.0), ("Tür", 1.56, 2.0), ("Fläche", 0.77, 1.0)])
    assert 0.7 < drei < 0.8                                                       # Ausreißer fliegt raus
    assert kamerahoehe_ziel(1.45) == 1.45                       # üblicher Bereich: Messung gilt
    assert abs(kamerahoehe_ziel(1.91) - 1.4) < 1e-9             # weit daneben: Standardhöhe
    assert 1.4 < kamerahoehe_ziel(1.65) < 1.6                   # knapp daneben: gleitend
    assert abs(kamerahoehe_ziel(1.6) - kamerahoehe_ziel(1.6001)) < 0.01


def test_heizkoerper_ist_hindernis():
    from fengshui.demo_zimmer import demo_vermessung
    _, v, _ = demo_vermessung()
    r = v.layout.raum
    v.heizkoerper = [(1.0, r.tiefe - 0.4, 2.0, r.tiefe)]
    v._hindernis = None
    assert v.hindernis_anteil((1.2, r.tiefe - 0.35, 1.8, r.tiefe - 0.05)) > 0.9    # Kommode vor dem Heizkörper
    assert v.hindernis_anteil((1.2, 0.5, 1.8, 1.0)) < 0.1                           # mitten im Raum frei


def test_deckenhoehe_flach_ja_dachschraege_nein():
    """Flache Decke gibt eine Stimme, eine Dachschräge (nur ein schmaler Streifen gleicher Höhe) nicht."""
    import numpy as np
    from fengshui.foto3d import deckenhoehe_messen
    rng = np.random.default_rng(0)
    H, n = 100, 4000
    vv = rng.integers(0, 30, n)                                   # alles im oberen Bildteil
    xy = rng.uniform([-2, 1], [2, 5], (n, 2))                     # 4 × 4 m Deckenfläche
    frei = np.ones(n, bool)
    flach = np.full(n, 3.3) + rng.normal(0, 0.02, n)              # Decke roh 3,3 m (Maßstab ~0,76)
    assert abs(deckenhoehe_messen(flach, frei, vv, H, xy, 2.0) - 3.3) < 0.05
    schraege = 1.0 + 0.6 * (xy[:, 1] - 1)                          # steigt mit dem Abstand: Dachschräge
    assert deckenhoehe_messen(schraege, frei, vv, H, xy, 1.9) is None


def test_moebel_oberkante_auch_wenn_unten_abgeschnitten():
    """Ein unten angeschnittenes Bett zählt trotzdem (Oberkante sichtbar), eine angeschnittene Tür nicht."""
    import numpy as np
    from fengshui.foto import Erkennung
    from fengshui.foto3d import massstab_stimmen
    H, W = 100, 100
    vv, uu = np.mgrid[0:H, 0:W]
    vv, uu = vv.ravel(), uu.ravel()
    m = np.zeros((H, W), bool)
    m[60:100, 10:50] = True
    hoehe = np.where(m[vv, uu], (100 - vv) / 40 * 0.8, 0.0)       # Bett-Oberkante roh 0,8 m
    bett = Erkennung("bett", "bed", 0.6, (10, 60, 50, 100))
    tuer = Erkennung("tuer", "door", 0.6, (10, 60, 50, 100))
    st = massstab_stimmen(hoehe, 0.0, [bett], [m], vv, uu, H)
    assert [q for q, _, _ in st] == ["Betthöhe"] and abs(st[0][1] - 0.5 / 0.8) < 0.05
    assert massstab_stimmen(hoehe, 0.0, [tuer], [m], vv, uu, H) == []
    kueche = Erkennung("herd", "stove", 0.6, (10, 60, 50, 99))
    st = massstab_stimmen(hoehe, 0.0, [kueche], [m], vv, uu, H)
    assert st and st[0][0] == "Arbeitsplatte"


def test_fenster_ueber_heizkoerper_aus_helligkeit():
    """Kein Fenster erkannt, aber über dem Heizkörper ist es hell → Fenster wird nachgetragen; dunkel → nicht."""
    import numpy as np
    from fengshui.demo_zimmer import demo_vermessung
    from fengshui.foto3d import fenster_ueber_heizkoerper
    for hell, erwartet in ((True, True), (False, False)):
        _, v, _ = demo_vermessung()
        r = v.layout.raum
        r.oeffnungen = [o for o in r.oeffnungen if not o.ist_fenster]
        v.heizkoerper_info = [("oben", 1.0, 2.2, 0.6, (200, 300, 300, 340))]
        rgb = np.full((480, 640, 3), 120, np.uint8)
        if hell:
            rgb[150:298, 200:300] = 240                              # Tageslicht über dem Heizkörper
        f = fenster_ueber_heizkoerper(v, rgb)
        assert (f is not None) == erwartet
        if erwartet:
            assert f.wand == "oben" and abs(f.breite - 1.2) < 1e-6 and r.fenster


def test_segformer_fenster_glastuer_und_doppelte():
    """SegFormer-Ergebnis → Erkennungen: Fenster neu, Glastür neben Fenster zählt zum Fenster, massive Tür wird
    eigene Zimmertür (seit Dez. 2026, siehe test_segformer_tueren), und was YOLOE schon hat, kommt nicht doppelt."""
    import numpy as np
    from fengshui.foto import Erkennung
    from fengshui.segment import ADE_FENSTER, ADE_HEIZKOERPER, ADE_TUER, erkennungen_aus_segmentierung
    lab = np.zeros((200, 300), np.uint8)
    lab[40:120, 100:160] = ADE_FENSTER                 # Fenster
    lab[40:190, 162:200] = ADE_TUER                    # Glastür direkt daneben
    lab[30:190, 10:50] = ADE_TUER                      # massive Zimmertür, weit weg
    lab[130:150, 105:155] = ADE_HEIZKOERPER            # Heizkörper unter dem Fenster
    neu = erkennungen_aus_segmentierung(lab, [])
    fenster = [e for e in neu if e.typ == "fenster"]
    assert len(fenster) == 1 and fenster[0].box[2] >= 195 and fenster[0].box[0] >= 95   # Glastür dabei, Zimmertür nicht
    assert [e.typ for e in neu].count("heizkoerper") == 1
    tueren = [e for e in neu if e.typ == "tuer"]
    assert len(tueren) == 1 and tueren[0].box[2] <= 50                    # die Zimmertür links, nicht die Glastür
    yolo = [Erkennung("fenster", "window", 0.5, (100, 40, 200, 190)), Erkennung("tuer", "door", 0.5, (10, 30, 50, 190))]
    assert [e.typ for e in erkennungen_aus_segmentierung(lab, yolo)] == ["heizkoerper"]
