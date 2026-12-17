"""Rechenzeit „Leeres Zimmer einrichten“ (Aufgabe 5, Dez. 2026): steckt_in_wand merkt sich seine Antworten. Vorher kostete
die Prüfung ~40 % der Zeit, weil jede Bewertung alle Möbel prüft, auch die unbewegten. Schneller darf nur heißen: dieselben
Antworten, dasselbe Ergebnis."""
import copy
import random

import pytest

from fengshui.szenarien import SZENARIEN


@pytest.fixture(scope="module")
def vermessung():
    """Szenario mit Pfosten und Balkon: dort steckt ein Teil der Plätze wirklich in der Wand."""
    from fengshui.demo_zimmer import leeres_zimmer
    from fengshui.foto3d import vermesse
    sz = next(s for s in SZENARIEN if s.name == "Balkon+Pfosten")
    rgb, tiefe, kam, erk, _ = leeres_zimmer(sz.raum(), kamera=sz.kamera, ziel=sz.ziel, hindernisse=sz.hindernisse,
                                            tuer_erkennen=sz.tuer_erkennen)
    return vermesse(rgb.shape[:2], tiefe, kam, erk, sz.raumtyp, kamera_in_ecke=True)


def _rechtecke(v, n=300):
    rng = random.Random(7)
    r = v.layout.raum
    aus = []
    for _ in range(n):
        b, t = rng.uniform(0.3, 2.2), rng.uniform(0.3, 2.2)
        x, y = rng.uniform(-0.3, r.breite - b + 0.3), rng.uniform(-0.3, r.tiefe - t + 0.3)
        aus.append(((x, y, x + b, y + t), rng.choice([0.4, 0.8, 2.0])))
    return aus


def test_gemerkte_antwort_ist_dieselbe(vermessung):
    v = copy.deepcopy(vermessung)
    proben = _rechtecke(v)
    frisch = [v._steckt_rechnen(r, h, 0.3, None) for r, h in proben]
    assert any(f > 0.5 for f in frisch) and any(f == 0 for f in frisch), "Stichprobe trifft Wand und freien Boden"
    assert [v.steckt_in_wand(r, h) for r, h in proben] == frisch
    assert [v.steckt_in_wand(r, h) for r, h in proben] == frisch, "zweiter Durchgang aus dem Speicher"
    assert v.steckt_in_wand(proben[0][0], hoehen=(1.2, 1.9)) == v._steckt_rechnen(proben[0][0], 1.0, 0.3, (1.2, 1.9))


def test_speicher_gilt_nicht_mehr_wenn_sich_der_raum_aendert(vermessung):
    from fengshui.rueckfragen import raum_erweitern
    v = copy.deepcopy(vermessung)
    proben = _rechtecke(v, 80)
    [v.steckt_in_wand(r, h) for r, h in proben]
    raum_erweitern(v, "links", 0.5)                       # neue Geometrie: alle Koordinaten verschoben
    assert [v.steckt_in_wand(r, h) for r, h in proben] == [v._steckt_rechnen(r, h, 0.3, None) for r, h in proben]
    v.kamera.fx *= 1.1                                    # auch eine geänderte Kamera macht den Speicher ungültig
    assert [v.steckt_in_wand(r, h) for r, h in proben] == [v._steckt_rechnen(r, h, 0.3, None) for r, h in proben]


def test_kopie_faengt_leer_an(vermessung):
    v = copy.deepcopy(vermessung)
    v.steckt_in_wand((0.5, 0.5, 1.5, 1.2))
    assert len(v._steckt) == 1
    assert len(copy.deepcopy(v).__dict__.get("_steckt") or {}) == 0


def test_einrichten_mit_speicher_genau_wie_ohne(monkeypatch, tmp_path):
    """Das ganze Einrichten (kurz gerechnet) ergibt mit und ohne Speicher dieselbe Anordnung."""
    from fengshui import foto3d
    from fengshui.szenarien import pruefe
    sz = next(s for s in SZENARIEN if s.name == "Balkon+Pfosten")
    import fengshui.einrichten as ein
    gefangen = []
    alt = ein.richte_foto_ein

    def mitschreiben(*a, **k):
        r = alt(*a, **k)
        gefangen.append(sorted((m.name, m.x, m.y, m.rot) for m in r["einrichtung"].layout.moebel))
        return r
    monkeypatch.setattr(ein, "richte_foto_ein", mitschreiben)
    pruefe(sz, str(tmp_path), schnell=True)
    monkeypatch.setattr(foto3d.Vermessung, "steckt_in_wand",
                        lambda self, r, hoehe=1.0, toleranz=0.3, hoehen=None: self._steckt_rechnen(r, hoehe, toleranz, hoehen))
    pruefe(sz, str(tmp_path), schnell=True)
    assert len(gefangen) == 2 and gefangen[0] == gefangen[1]
