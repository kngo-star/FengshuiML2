"""Grundriss von Hand korrigieren: drehen, verschieben, entfernen, einzeichnen – und die Übernahme in die Analyse."""
import copy
import json
import re
from types import SimpleNamespace

import numpy as np

from fengshui import grundriss_korrektur as gk
from fengshui.modell import Bewohner, Layout, Moebel, Oeffnung, Raum


def _aminas_fall():
    """Wie im Grundriss aus Aminas Foto: Bett rechts unten mit Blick nach oben (falsch – in Wahrheit Fußende zur
    Tür links), Schreibtisch links, Sofa oben; Tür links unten. Der Schrank links fehlt."""
    raum = Raum("Studio", 3.4, 4.1, raumtyp="studio", oeffnungen=[Oeffnung("tuer", "links", 0.0, 0.9)])
    lay = Layout(raum, [Moebel("bett", 1.4, 2.0, 0.5, "Bett", x=2.7, y=1.0, rot=0),
                        Moebel("schreibtisch", 0.7, 0.5, 0.75, "Schreibtisch", x=0.75, y=2.3, rot=180),
                        Moebel("sofa", 1.6, 0.85, 0.8, "Sofa", x=1.9, y=3.675, rot=180)], Bewohner())
    return SimpleNamespace(layout=lay, hinweise=[])


def _angewendet(v, k):
    v2 = copy.deepcopy(v)
    return gk.anwenden(v2, k)


def test_bett_90_grad_nach_links_bleibt_in_der_ecke():
    v = _aminas_fall()
    k = gk.drehen(v, None, "Bett", -90)                  # gegen den Uhrzeiger: Fußende zeigt nach links (Tür)
    b = _angewendet(v, k).layout.nach_name("Bett")
    assert b.rot == 270
    assert abs((b.x + b.tiefe / 2) - 3.4) < 1e-6 and abs((b.y - b.breite / 2)) < 1e-6   # rechte + untere Wand
    assert v.layout.nach_name("Bett").rot == 0, "das Original bleibt unverändert"


def test_viermal_drehen_ist_wie_vorher():
    v = _aminas_fall()
    k = None
    for _ in range(4):
        k = gk.drehen(v, k, "Bett", 90)
    b = _angewendet(v, k).layout.nach_name("Bett")
    assert b.rot == 0 and abs(b.x - 2.7) < 1e-6 and abs(b.y - 1.0) < 1e-6


def test_schrank_an_der_linken_wand_einzeichnen():
    """Aminas Fall: Schrank links, von der hinteren Wand bis zum Schreibtisch – Ecken leicht daneben getippt."""
    v = _aminas_fall()
    k, name = gk.hinzufuegen(v, None, "schrank", (0.1, 4.0), (0.62, 2.62))
    s = _angewendet(v, k).layout.nach_name(name)
    assert name == "Schrank" and s.fest and s.typ == "schrank"
    assert s.rot == 90                                    # Front zeigt von der linken Wand weg in den Raum
    assert abs(s.x - s.tiefe / 2) < 1e-6 and abs((s.y + s.breite / 2) - 4.1) < 1e-6   # an Wand links + oben
    assert abs(s.breite - 1.48) < 0.01 and abs(s.tiefe - 0.62) < 0.01 and s.hoehe > 1.8
    k2, name2 = gk.hinzufuegen(v, k, "schrank", (3.0, 4.1), (3.4, 3.5))
    assert name2 == "Schrank 2"


def test_einzeichnen_mitten_im_raum_und_mindestgroesse():
    v = _aminas_fall()
    k, name = gk.hinzufuegen(v, None, "pflanze", (1.7, 1.7), (1.75, 1.72))   # versehentlich fast ein Punkt
    p = _angewendet(v, k).layout.nach_name(name)
    assert p.breite >= gk.MIN_GROESSE - 1e-9 and p.tiefe >= gk.MIN_GROESSE - 1e-9 and not p.fest


def test_verschieben_bleibt_im_raum_und_rueckt_an_die_wand():
    v = _aminas_fall()
    k = gk.verschieben(v, None, "Schreibtisch", -1.0, 2.0)          # weit außerhalb getippt
    d = _angewendet(v, k).layout.nach_name("Schreibtisch")
    assert abs(d.x - d.breite / 2) < 1e-6 and abs(d.y - 2.0) < 1e-6
    k = gk.verschieben(v, None, "Schreibtisch", 0.5, 2.0)           # 15 cm vor der Wand → an die Wand
    assert abs(_angewendet(v, k).layout.nach_name("Schreibtisch").x - 0.35) < 1e-6


def test_entfernen_erkanntes_und_eingezeichnetes():
    v = _aminas_fall()
    k = gk.entfernen(None, "Sofa")                                   # falsch erkannt
    assert [m.name for m in _angewendet(v, k).layout.moebel] == ["Bett", "Schreibtisch"]
    k, name = gk.hinzufuegen(v, k, "kommode", (1.0, 0.0), (2.0, 0.45))
    k = gk.entfernen(k, name)                                         # selbst eingezeichnet → einfach weg
    assert k["neu"] == [] and k["weg"] == ["Sofa"]
    assert "Sofa entfernt" in gk.beschreibung(k)


def test_korrektur_folgt_neuer_vermessung():
    """Andere Raummaße eingegeben → neue Vermessung: Möbel bleiben an derselben Stelle im Raum (relativ)."""
    v = _aminas_fall()
    k, _ = gk.hinzufuegen(v, gk.drehen(v, None, "Bett", -90), "schrank", (0.0, 4.1), (0.6, 2.6))
    v2 = copy.deepcopy(v)
    v2.layout.raum.breite, v2.layout.raum.tiefe = 4.1, 3.4 * 4.1 / 3.4 + 0.5
    gk.anwenden(v2, k)
    s = v2.layout.nach_name("Schrank")
    assert abs(s.x - s.tiefe / 2) < 1e-6 and abs(s.y + s.breite / 2 - v2.layout.raum.tiefe) < 0.6
    assert v2.layout.nach_name("Bett").rot == 270


def test_angewendet_liegt_exakt_im_raum():
    """Regression: relative Speicherung rundet – das Bett ragte 0,01 mm über die Wand („Alles im Raum“ verletzt)."""
    from fengshui.bewertung import bewerte
    v = _aminas_fall()
    k = gk.verschieben(v, gk.drehen(v, None, "Bett", -90), "Bett", 2.6, 0.3)
    k, _ = gk.hinzufuegen(v, k, "schrank", (0.05, 4.1), (0.62, 2.95))
    e = bewerte(_angewendet(v, k).layout)
    assert e.strafen.get("H02", 0) == 0


def test_treffer_im_grundriss_und_im_foto():
    v = _aminas_fall()
    assert gk.moebel_bei(v, 3.0, 0.5) == "Bett" and gk.moebel_bei(v, 1.7, 2.0) is None
    v.layout.moebel.append(Moebel("nachttisch", 0.4, 0.4, 0.5, "Nachttisch", x=2.0, y=0.25))
    assert gk.moebel_bei(v, 2.0, 0.25) == "Nachttisch", "bei Überlappung das kleinere"
    maske = np.zeros((60, 80), bool)
    maske[20:40, 30:60] = True
    v.masken, v.quelle = [maske], {"Bett": 0}
    assert gk.moebel_im_foto(v, 40, 30) == "Bett" and gk.moebel_im_foto(v, 5, 5) is None


def test_boden_aus_foto_rundweg():
    from fengshui.demo_zimmer import demo_vermessung
    _, v, _ = demo_vermessung("schlafzimmer")
    for x, y in ((1.5, 2.0), (2.8, 3.5), (0.8, 1.2)):
        u, w, _ = v.raum_zu_pixel(x, y, 0.0)
        p = gk.boden_aus_foto(v, u, w)
        assert p is not None and abs(p[0] - x) < 0.02 and abs(p[1] - y) < 0.02
    assert gk.boden_aus_foto(v, 600, 5) is None                     # Decke


def test_leere_korrektur_aendert_nichts():
    v = _aminas_fall()
    vorher = [(m.name, m.x, m.y, m.rot) for m in v.layout.moebel]
    gk.anwenden(v, None)
    gk.anwenden(v, gk.leer())
    assert [(m.name, m.x, m.y, m.rot) for m in v.layout.moebel] == vorher and v.hinweise == []


def test_grundriss_zeigt_auswahl_und_ecke():
    from fengshui.demo_zimmer import demo_vermessung
    from fengshui.tuer_tippen import grundriss_zum_tippen
    _, v, _ = demo_vermessung("schlafzimmer")
    v.layout.moebel.append(Moebel("bett", 1.4, 2.0, 0.5, "Bett", x=2.5, y=2.0, rot=90))
    a, _ = grundriss_zum_tippen(v)
    b, _ = grundriss_zum_tippen(v, auswahl="Bett", ecke=(1.0, 1.0), kopf="Test")
    assert a.shape == b.shape and (a != b).any()


def test_zimmer_verbessern_mit_korrektur():
    """Bett gedreht + Schrank eingezeichnet → beides steht im Ist-Zustand (3D-Ansicht „heute“) und der Schrank
    bleibt im Vorschlag, wo er ist (fest)."""
    import os
    import tempfile
    from PIL import Image
    from fengshui.demo_zimmer import demo_vermessung
    from fengshui.foto_korrektur import foto_korrigieren
    rgb, v, _ = demo_vermessung("schlafzimmer")
    v.layout.moebel.append(Moebel("bett", 1.4, 2.0, 0.5, "Bett", x=3.07, y=1.6, rot=0))
    k = gk.drehen(v, None, "Bett", -90)
    k, _ = gk.hinzufuegen(v, k, "schrank", (0.0, 4.34), (0.6, 2.9))
    gk.anwenden(v, k)
    with tempfile.TemporaryDirectory() as ordner:
        pfad = os.path.join(ordner, "demo.jpg")
        Image.fromarray(rgb).save(pfad)
        r = foto_korrigieren(pfad, "schlafzimmer", ausgabe_ordner=ordner, vermessung=(v, []), zeigen=False)
        seite = open(r["dateien"]["ansicht_3d"], encoding="utf-8").read()
    d = json.loads(re.search(r'id="daten">(.*?)</script>', seite, re.S).group(1))
    heute = {m["name"]: m for m in d["heute"]["moebel"]}
    neu = {m["name"]: m for m in d["vorschlag"]["moebel"]}
    assert heute["Bett"]["rot"] == 270 and "Schrank" in heute
    assert (neu["Schrank"]["x"], neu["Schrank"]["y"]) == (heute["Schrank"]["x"], heute["Schrank"]["y"])


def _mit_erkennungen():
    """Aminas Fall mit Erkennungs-Boxen, wie aus dem Foto (Bett = Box 0, Schreibtisch = Box 1)."""
    from fengshui.foto import Erkennung
    v = _aminas_fall()
    v.erkennungen = [Erkennung("bett", "bed", 0.9, (500, 400, 900, 800)),
                     Erkennung("schreibtisch", "desk", 0.8, (50, 300, 250, 600))]
    v.quelle = {"Bett": 0, "Schreibtisch": 1}
    return v


def test_korrektur_findet_moebel_ueber_die_box_auch_mit_neuem_namen():
    """Wird in der Möbelliste ② aus dem Bett ein anderes Möbel (neuer Name), bleibt die Drehung trotzdem dran."""
    v = _mit_erkennungen()
    k = gk.drehen(v, None, "Bett", -90)
    k = gk.entfernen(k, "Schreibtisch", v)
    assert k["boxen"] == {"Bett": "500,400,900,800", "Schreibtisch": "50,300,250,600"}
    neu = copy.deepcopy(v)                                # neue Vermessung: andere Namen, gleiche Boxen
    neu.layout.nach_name("Bett").name = "Tagesbett"
    neu.layout.nach_name("Schreibtisch").name = "Kommode"
    neu.quelle = {"Tagesbett": 0, "Kommode": 1}
    gk.anwenden(neu, k)
    assert [m.name for m in neu.layout.moebel] == ["Tagesbett", "Sofa"]
    assert neu.layout.nach_name("Tagesbett").rot == 270
    # Box nicht mehr da (in der Liste auf „weg“ gestellt): nicht aus Versehen ein anderes Möbel gleichen Namens drehen
    ohne = copy.deepcopy(v)
    ohne.erkennungen[0].box = (1, 2, 3, 4)
    gk.anwenden(ohne, k)
    assert ohne.layout.nach_name("Bett").rot == 0


def test_moebelliste_vorschau():
    from fengshui.foto import box_schluessel
    v = _mit_erkennungen()
    gk.moebelliste_anwenden(v, {box_schluessel(v.erkennungen[0]): "weg",
                                box_schluessel(v.erkennungen[1]): "klavier"})
    assert [(m.name, m.typ) for m in v.layout.moebel] == [("Klavier", "klavier"), ("Sofa", "sofa")]
    assert v.quelle == {"Bett": 0, "Klavier": 1}


def test_eingezeichnet_ersetzt_nur_dieselbe_art_und_gibt_beim_loeschen_zurueck():
    v = _aminas_fall()
    v.layout.moebel.append(Moebel("schrank", 0.3, 1.4, 2.1, "Schrank", x=0.75, y=3.4, rot=180))   # Streifen
    k, name = gk.hinzufuegen(v, None, "schrank", (0.0, 4.1), (1.2, 2.0))
    assert name == "Schrank 2" and gk.ersetzte(k, name) == ["Schrank"] and "Schreibtisch" not in k["weg"]
    namen = {m.name for m in _angewendet(v, k).layout.moebel}
    assert "Schrank" not in namen and "Schreibtisch" in namen, "Schreibtisch liegt halb drin, ist aber kein Schrank"
    assert "ersetzt Schrank aus dem Foto" in " ".join(gk.beschreibung(k))
    assert "Schrank entfernt" not in gk.beschreibung(k)
    k = gk.entfernen(k, name)
    assert {"Schrank", "Schreibtisch"} <= {m.name for m in _angewendet(v, k).layout.moebel}


def test_zu_tief_eingezeichneter_schrank_gibt_einen_hinweis():
    v = _aminas_fall()
    k, name = gk.hinzufuegen(v, None, "schrank", (0.0, 4.1), (1.21, 2.0))     # wie in Aminas Bericht: 1,21 m tief
    assert "1.21 m tief" in gk.ungewoehnlich(k, name)
    k, name = gk.hinzufuegen(v, k, "schrank", (3.4, 4.1), (2.8, 3.0))
    assert gk.ungewoehnlich(k, name) is None


def test_harte_strafe_zaehlt_jeden_verstoss():
    """Überlappen zwei feste Schränke schon (unvermeidbar), muss eine weitere Überlappung trotzdem mehr kosten –
    sonst stellte der Optimierer den Couchtisch in den Schrank (Aminas Bericht)."""
    from fengshui.bewertung import bewerte
    v = _aminas_fall()
    lay = v.layout
    lay.moebel += [Moebel("schrank", 2.0, 1.2, 2.1, "Schrank", x=0.6, y=3.1, rot=90, fest=True),
                   Moebel("schrank", 0.3, 1.4, 2.1, "Schrank 2", x=0.98, y=3.4, rot=180, fest=True)]
    ohne = bewerte(lay).harte_strafe
    lay.moebel.append(Moebel("couchtisch", 0.6, 0.6, 0.45, "Couchtisch", x=1.0, y=2.8))
    assert bewerte(lay).harte_strafe > ohne + 1
