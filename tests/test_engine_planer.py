"""Planer: leere + teilmöblierte Räume, enge Räume, Priorität statt Zufall, Begründungen, Zuverlässigkeit."""
import random

import pytest

from fengshui.engine import Furniture, Opening, Profile, Room, plan_room
from tests.engine_helfer import CFG

TYPISCH = {
    "schlafzimmer": (3.4, 4.0), "gaestezimmer": (3.0, 3.6), "kinderzimmer": (3.0, 3.8), "wohnzimmer": (4.2, 5.2),
    "esszimmer": (3.6, 4.2), "buero": (3.0, 3.6), "kueche": (3.0, 3.6), "bad": (2.2, 2.8), "studio": (4.6, 5.6),
}


def standard(rt, w, d):
    return Room(rt, w, d, openings=[Opening("door", "bottom", 0.15, 0.9, is_main=True),
                                    Opening("window", "top", w / 2 - 0.6, 1.2, sill_height=0.9)])


def test_jeder_raumtyp_hat_ein_programm():
    assert set(TYPISCH) <= set(CFG.programs)


@pytest.mark.parametrize("rt", sorted(TYPISCH))
def test_leerer_raum_wird_vollstaendig_und_regelkonform_eingerichtet(rt):
    res = plan_room(standard(rt, *TYPISCH[rt]), profile=Profile(works_from_home=True), explain=False)
    assert res.feasible, [f"{r.id}: {v.message}" for r, v in res.evaluation.hard_violations]
    assert not [n for n in res.not_placed if n.priority == 1], "Basis-Möbel fehlt"
    assert len(res.placements) >= 3
    soll = [s for s in CFG.programs[rt]["slots"] if s["priority"] <= 2]
    assert len([p for p in res.placements if p.priority <= 2]) >= 0.8 * len(soll) - 1   # fast alles Wichtige da


def test_nie_leerer_output_auch_im_winzigen_raum():
    res = plan_room(standard("schlafzimmer", 2.1, 2.4), explain=False)
    assert res.furniture("bett") is not None
    assert all(n.reason for n in res.not_placed), "Weggelassenes braucht eine Begründung"


def test_gleiche_eingabe_gleiches_ergebnis():
    r = standard("wohnzimmer", 4.0, 4.8)
    a = [(f.name, f.x, f.y, f.rotation) for f in plan_room(r, explain=False).layout.furniture]
    b = [(f.name, f.x, f.y, f.rotation) for f in plan_room(r, explain=False).layout.furniture]
    assert a == b


def test_kein_schrank_und_nichts_hohes_vor_fenstern_in_zufaelligen_raeumen():
    """Zuverlässigkeit: 24 zufällige Grundrisse – nie ein harter Verstoß, nie ein Schrank vor dem Fenster."""
    rng = random.Random(7)
    walls = ["bottom", "right", "top", "left"]
    for i in range(24):
        rt = ["schlafzimmer", "wohnzimmer", "buero", "kinderzimmer", "kueche", "studio"][i % 6]
        w, d = round(rng.uniform(2.8, 5.0), 2), round(rng.uniform(3.0, 5.2), 2)
        dw = rng.choice(walls)
        Ld = w if dw in ("bottom", "top") else d
        door = Opening("door", dw, round(rng.uniform(0.1, Ld - 1.0), 2), 0.9, is_main=True)
        ww = rng.choice([x for x in walls if x != dw])
        Lw = w if ww in ("bottom", "top") else d
        win = Opening("window", ww, round(rng.uniform(0.2, Lw - 1.4), 2), 1.2,
                      sill_height=rng.choice([None, 0.6, 0.9, 1.1]))
        res = plan_room(Room(rt, w, d, openings=[door, win]), explain=False)
        assert res.feasible, (rt, w, d, [f"{r.id}: {v.message}" for r, v in res.evaluation.hard_violations])
        assert res.evaluation.result("H-WINDOW-FRONT").ok
        assert len(res.placements) >= 2


def test_vorhandene_moebel_bleiben_stehen_und_werden_nicht_doppelt_gekauft():
    alt = Furniture("schrank", 1.5, 0.6, 2.0, x=0.3, y=2.0, rotation=90, name="Alter Schrank")
    res = plan_room(standard("schlafzimmer", 3.6, 4.2), existing=[alt], explain=False)
    steht = res.layout.by_name("Alter Schrank")
    assert (steht.x, steht.y, steht.rotation) == (0.3, 2.0, 90)
    assert len(res.layout.by_type("schrank")) == 1
    assert res.furniture("bett") is not None, "fehlende Möbel werden ergänzt"
    assert any("schon da" in n for n in res.notes)


def test_vorhandenes_bett_bekommt_nachttische_dazu():
    alt = Furniture("bett", 1.5, 2.1, 0.45, x=3.6 - 1.05, y=2.1, rotation=270, name="Mein Bett")
    res = plan_room(standard("schlafzimmer", 3.6, 4.2), existing=[alt], explain=False)
    kinder = [f for f in res.layout.furniture if f.parent == "Mein Bett"]
    assert {f.type for f in kinder} >= {"nachttisch"}


def test_bestand_vor_dem_fenster_wird_gemeldet_mit_vorschlag():
    alt = Furniture("schrank", 1.0, 0.6, 2.0, x=1.7, y=4.0 - 0.3, rotation=180, name="Alter Schrank")
    res = plan_room(standard("schlafzimmer", 3.4, 4.0), existing=[alt], explain=False)
    hinweis = [n for n in res.notes if n.startswith("Bestand: Alter Schrank")]
    assert hinweis and "Vorschlag" in hinweis[0] and "Wand" in hinweis[0]


def test_enger_raum_verkleinert_nach_prioritaet_statt_basis_wegzulassen():
    r = Room("schlafzimmer", 3.2, 3.6, openings=[Opening("door", "bottom", 1.0, 0.9, is_main=True),
                                                 Opening("window", "top", 0.5, 1.2, sill_height=0.9)])
    res = plan_room(r, explain=False)
    # Beide Basis-Möbel stehen, regelkonform. Seit den Platz-Regeln (S-SPACE-IN-FRONT, S-TALL-TO-BACK) findet der
    # Planer eine Anordnung, in der sogar das 140er-Bett und der Schrank passen; muss er verkleinern, sagt er es.
    assert res.feasible and res.furniture("schrank") is not None
    assert res.furniture("bett").item_id in ("bett_140", "bett_120")
    if res.furniture("bett").item_id == "bett_120":
        assert any("kleinere" in n and "Bett" in n for n in res.notes)


def test_weggelassenes_nennt_die_blockierende_regel():
    r = Room("kueche", 2.2, 2.8, openings=[Opening("door", "bottom", 0.1, 0.9, is_main=True),
                                           Opening("window", "top", 0.6, 0.8, sill_height=1.0)])
    res = plan_room(r, explain=False)
    rule_names = {x.name for x in CFG.rules}
    for n in res.not_placed:
        assert any(name in n.reason for name in rule_names) or "kein Platz" in n.reason


def test_ankermoebel_wird_begruendet():
    res = plan_room(standard("schlafzimmer", 3.4, 4.0))
    p = next(p for p in res.placements if p.slot == "bett")
    assert p.why_here and any("erfüllt" in w or "besser als" in w for w in p.why_here)
    assert p.reason                       # warum dieses Stück (Buchregel)


def test_schreibtisch_mit_stuhl_im_kleinen_buero():
    res = plan_room(Room("buero", 2.6, 3.0, openings=[Opening("door", "bottom", 0.1, 0.9, is_main=True),
                                                       Opening("window", "right", 1.0, 1.1, sill_height=0.9)]))
    assert res.furniture("schreibtisch") is not None and res.furniture("stuhl") is not None


def test_esstisch_nur_mit_allen_stuehlen():
    res = plan_room(standard("esszimmer", 3.6, 4.2), explain=False)
    assert len(res.layout.by_type("stuhl")) % 2 == 0 and res.layout.by_type("stuhl")


def test_paar_bekommt_bett_mit_zwei_zugaengen():
    res = plan_room(standard("schlafzimmer", 3.6, 4.2), profile=Profile(couple=True), explain=False)
    assert res.feasible and res.furniture("bett").item_id in ("bett_160", "bett_180")


def test_unbekannter_raumtyp_gibt_klare_meldung():
    with pytest.raises(ValueError, match="Raumprogramm"):
        plan_room(Room("garage", 3, 5))
