"""Menschenverstand, wenn das Foto nichts Sicheres sagt: Fenster annehmen, unsichere Möbel markieren,
Wandabstände aus der Perspektive, Überlappungen sauber auflösen."""
from fengshui.demo_zimmer import demo_vermessung
from fengshui.foto import Erkennung, ist_unsicher
from fengshui.foto3d import (FENSTER_KEINS, _aufraeumen, fenster_annehmen, hat_fenster, luecken_schliessen,
                             wand_in_richtung)
from fengshui.modell import Bewohner, Layout, Moebel, Raum


def test_wand_in_richtung():
    assert wand_in_richtung((0.0, 1.0), 0) == "oben"
    assert wand_in_richtung((0.0, 1.0), 90) == "links"
    assert wand_in_richtung((0.0, 1.0), -90) == "rechts"
    assert wand_in_richtung((0.0, 1.0), 180) == "unten"


def test_kein_fenster_erkannt_dann_gegenueber_annehmen():
    _, v, _ = demo_vermessung()
    v.layout.raum.oeffnungen = [o for o in v.layout.raum.oeffnungen if o.typ not in ("fenster", "balkontuer")]
    assert not hat_fenster(v)
    text = fenster_annehmen(v)
    f = [o for o in v.layout.raum.oeffnungen if o.typ == "fenster"]
    assert text and len(f) == 1 and f[0].wand == wand_in_richtung(v.kamera_blick, 0)
    fenster_annehmen(v, "links")                          # Antwort der Person ersetzt die Annahme
    f = [o for o in v.layout.raum.oeffnungen if o.typ == "fenster"]
    assert len(f) == 1 and f[0].wand == wand_in_richtung(v.kamera_blick, 90)
    fenster_annehmen(v, FENSTER_KEINS)
    assert not [o for o in v.layout.raum.oeffnungen if o.typ == "fenster"]


def test_erkanntes_fenster_bleibt_unangetastet():
    _, v, _ = demo_vermessung()
    vorher = [(o.typ, o.wand, o.von) for o in v.layout.raum.oeffnungen]
    assert hat_fenster(v) and fenster_annehmen(v) is None
    assert [(o.typ, o.wand, o.von) for o in v.layout.raum.oeffnungen] == vorher


def test_unsicher():
    assert ist_unsicher(Erkennung("schreibtisch", "desk", 0.3, (0, 0, 1, 1)))
    assert not ist_unsicher(Erkennung("bett", "bed", 0.9, (0, 0, 1, 1)))
    assert ist_unsicher(Erkennung("schreibtisch", "desk", 0.7, (0, 0, 1, 1), alternativen=(("klavier", 0.5),)))


def test_ueberlappung_an_der_wand_weicht_seitlich_aus():
    """Nachttisch steckt im Bett, das Bett steht an der Wand: früher schob die Auflösung den Nachttisch in die
    Wand, die Klemme zurück – er blieb im Bett. Jetzt weicht er zur Seite aus."""
    raum = Raum("R", 4.0, 3.4)
    bett = Moebel("bett", 1.6, 2.0, 0.5, name="Bett", x=3.0, y=2.6, rot=270)       # x 2–4, y 1.8–3.4
    nt = Moebel("nachttisch", 0.6, 0.45, 0.5, name="Nachttisch", x=3.7, y=3.0, rot=270)
    lay = Layout(raum, [bett, nt], Bewohner())
    _aufraeumen(lay)
    x1, y1, x2, y2 = nt.rechteck
    bx1, by1, bx2, by2 = bett.rechteck
    assert x2 <= bx1 + 0.01 or x1 >= bx2 - 0.01 or y2 <= by1 + 0.01 or y1 >= by2 - 0.01


def test_luecken_schliessen_ohne_foto_aendert_nichts():
    _, v, _ = demo_vermessung()
    v.tiefe = None
    vorher = [(m.x, m.y) for m in v.layout.moebel]
    assert luecken_schliessen(v) == []
    assert [(m.x, m.y) for m in v.layout.moebel] == vorher
