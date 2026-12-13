"""Raumform (Erker, Nischen), Bildwinkel aus rechten Winkeln, Zusammenführen zweier Fotos."""
import numpy as np

from fengshui import foto3d as f3
from fengshui.demo_zimmer import demo_raum, leeres_zimmer
from fengshui.modell import Layout, Oeffnung
from fengshui.raumform import (abweichungen, ausserhalb_raster, bildwinkel_aus_rechtem_winkel, flaeche,
                               schiefe_waende_geradestellen, umriss_aus_masken, umriss_vereinen,
                               winkel_hauptwaende)


def _wandfuss(B, T, erker=None, kipp=0.0, n=400):
    """Wandfuß-Punkte der zwei Wände gegenüber einer Kamera bei (0.3, 0.3): oben (y=T) und rechts (x=B)."""
    pts = []
    for x in np.linspace(0.2, B, n // 2):                               # obere Wand (optional gekippt)
        y = T + kipp * (x - B / 2)
        if erker and erker[0] <= x <= erker[1]:
            y = T + erker[2]
        pts.append((x, y))
    for y in np.linspace(T, 0.2, n // 2):                               # rechte Wand
        pts.append((B, y))
    return np.array(pts)


def test_erker_wird_ausbuchtung():
    B, T = 4.0, 5.0
    pts = _wandfuss(B, T, erker=(1.5, 3.0, 0.8))
    gx, gy, aus, ein = abweichungen(pts, (0.3, 0.3), B, T)
    assert abs(aus.sum() * 0.05 ** 2 - 1.2) < 0.3 and not ein.any()
    poly = umriss_aus_masken(gx, gy, B, T, aus, ein)
    assert max(y for _, y in poly) > T + 0.6 and abs(flaeche(poly) - (B * T + 1.2)) < 0.4


def test_gerades_zimmer_bleibt_rechteck_auch_leicht_schief_gemessen():
    B, T = 4.0, 5.0
    for kipp in (0.0, 0.12):                                            # 0,12 ≈ 7° Messfehler
        pts = _wandfuss(B, T, kipp=kipp)
        gx, gy, aus, ein = abweichungen(pts, (0.3, 0.3), B, T)
        assert not aus.any() and not ein.any(), kipp
    gerade = schiefe_waende_geradestellen(_wandfuss(B, T, kipp=0.12), B, T)
    assert np.abs(gerade[:200, 1] - T).max() < 1e-9


def test_nische_wird_gesperrt():
    """Fläche, die laut Umriss nicht zum Raum gehört, ist im Hindernisraster belegt."""
    raum = demo_raum("schlafzimmer", 4.0, 5.0)
    raum.umriss = [(0, 0), (4, 0), (4, 4.0), (3.0, 4.0), (3.0, 5.0), (0, 5.0)]      # Ecke oben rechts fehlt
    g = ausserhalb_raster(raum, 40, 50, 0.1)
    assert g[35, 45] and not g[10, 10] and not g[20, 45]
    assert abs(raum.flaeche - 19.0) < 1e-6


def test_umriss_vereinen_erker_aus_einem_foto_nische_aus_dem_anderen():
    B, T = 4.0, 5.0
    erker = [(0, 0), (B, 0), (B, T), (3, T), (2.5, T + 0.8), (1.5, T + 0.8), (1, T), (0, T)]
    nische = [(0, 0), (B, 0), (B, T), (0.8, T), (0.8, 0.8 * 0 + 1.0), (0, 1.0)]
    u = umriss_vereinen(B, T, [erker, nische])
    a = flaeche(u)
    assert abs(a - (B * T + 1.2 - 0.8 * (T - 1.0))) < 0.4
    assert umriss_vereinen(B, T, [None, None]) == []


def test_bildwinkel_aus_rechtem_winkel_findet_weitwinkel():
    """Raum 5,2 × 4,0 m, aufgenommen mit 95°: mit der 70°-Annahme wären es ~7,9 × 4,6 m."""
    rgb, tiefe, kam, erk, _ = leeres_zimmer(demo_raum("schlafzimmer", 5.2, 4.0), kamera=(0.3, 0.5, 1.35),
                                           blickwinkel_grad=95)
    k70 = f3.kamera_mit_bildwinkel(kam, 70)
    falsch = f3.vermesse(rgb.shape[:2], tiefe, k70, erk, "schlafzimmer").layout.raum
    assert falsch.breite > 6.5
    fov, k = bildwinkel_aus_rechtem_winkel(rgb.shape[:2], tiefe, k70, erk, raumtyp="schlafzimmer")
    assert abs(fov - 95) <= 3
    r = f3.vermesse(rgb.shape[:2], tiefe, k, erk, "schlafzimmer").layout.raum
    assert abs(r.breite - 5.2) < 0.25 and abs(r.tiefe - 4.0) < 0.25


def test_winkel_hauptwaende_ignoriert_parallele_wand():
    p = np.array([(x, 0.0) for x in np.linspace(0, 4, 200)] + [(x, 3.0) for x in np.linspace(0, 4, 180)] +
                 [(4.0, y) for y in np.linspace(0, 3, 120)])
    assert abs(winkel_hauptwaende(p) - 90) < 2


def test_zwei_fotos_tuer_hinter_der_kamera():
    """Foto 1 sieht die Tür nicht (hinter der Kamera); Foto 2 aus der Gegenrichtung schon."""
    from fengshui.zwei_fotos import zusammenfuehren
    B, T = 4.2, 5.0
    raum = demo_raum("schlafzimmer", B, T)
    raum.oeffnungen = [o for o in raum.oeffnungen if o.typ != "tuer"] + [Oeffnung("tuer", "unten", 2.6, 0.9,
                                                                                    haupttuer=True)]
    rgb1, t1, k1, e1, _ = leeres_zimmer(raum, kamera=(0.35, 0.35, 1.45), blickwinkel_grad=80)
    rgb2, t2, k2, e2, _ = leeres_zimmer(raum, kamera=(B - 0.35, T - 0.35, 1.45), blickwinkel_grad=80,
                                        ziel=(0.18 * B, 0.1 * T, 0.95))
    v1 = f3.vermesse(rgb1.shape[:2], t1, k1, e1, "schlafzimmer")
    v2 = f3.vermesse(rgb2.shape[:2], t2, k2, e2, "schlafzimmer")
    assert not v1.layout.raum.tueren
    v = zusammenfuehren(v1, v2)
    r = v.layout.raum
    assert v.zwei_fotos["drehung"] == 180 and v.zwei_fotos["eindeutig"]
    assert [(o.wand, round(o.von, 1)) for o in r.tueren] == [("unten", 2.6)] and r.tueren[0].haupttuer
    assert [o.wand for o in r.fenster] == ["oben"]
    assert abs(r.breite - B) < 0.15 and abs(r.tiefe - T) < 0.15
    assert set(v.gesehene_waende) == {"links", "rechts", "unten", "oben"}
    # Rückprojektion ins Foto 1 bleibt gültig (Foto 1 ist die Grundlage fürs Nachher-Bild)
    u, w, z = v.raum_zu_pixel(r.breite * 0.8, r.tiefe * 0.9, 0.0)
    u1, w1, z1 = v1.raum_zu_pixel(v1.layout.raum.breite * 0.8, v1.layout.raum.tiefe * 0.9, 0.0)
    assert abs(u - u1) < 2 and abs(w - w1) < 2


def test_viewer_daten_enthalten_umriss():
    from fengshui.viewer3d import raum_daten
    raum = demo_raum("wohnzimmer", 4.0, 5.0)
    assert raum_daten(Layout(raum, []))["umriss"] == []
    raum.umriss = [(0, 0), (4, 0), (4, 5), (2.5, 5.6), (1.5, 5.6), (0, 5)]
    assert raum_daten(Layout(raum, []))["umriss"][3] == [2.5, 5.6]
