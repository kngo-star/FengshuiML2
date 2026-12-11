"""
Wenig Platz, große Betten, Personen, Pflanzen, Stauraum, Arbeitsplatz und die Rückfrage-/3-Optionen-Logik.

Jeder Test prüft ein Verhalten, das im Bericht versprochen wird – nicht nur, dass „etwas“ herauskommt.
"""
import dataclasses

import pytest

from fengshui.engine import (Furniture, Layout, Opening, Profile, Room, ScanFlags, evaluate, plan_room,
                             plan_with_uncertainty)
from fengshui.engine.checks import occupancy_share, seat_count
from fengshui.engine.planner import relaxed_config, resolve_program
from fengshui.engine.preferences import apply_preferences, assumed_defaults, preference_questions
from fengshui.engine.report import full_report, rule_summary
from fengshui.engine.rules import ConfigError, book_references
from fengshui.engine.space import analyse_space
from tests.engine_helfer import CFG

UNK = CFG.defaults["questions"]["unknown"]
OCC = CFG.rule("H-OCCUPANCY").params


def zimmer(rt="schlafzimmer", w=3.5, d=3.8, tuer_x=0.15, fenster=True):
    ops = [Opening("door", "bottom", tuer_x, 0.9, is_main=True)]
    if fenster:
        ops.append(Opening("window", "top", round((w - 1.2) / 2, 2), 1.2, sill_height=0.9))
    return Room(rt, w, d, openings=ops)


def mattress(res, cfg=CFG):
    return cfg.catalog.item(res.furniture("bett").item_id)["mattress_width"]


# ====================================================================== nie leer, Priorität statt Zufall
@pytest.mark.parametrize("rt", sorted(CFG.programs))
def test_kleinster_typischer_raum_bekommt_alle_basis_moebel(rt):
    """Auch im kleinsten typischen Raum jedes Typs: nie leer, alle Ankermöbel (Priorität 1) stehen, machbar."""
    w, d = CFG.defaults["scenarios"]["typical_sizes"][rt][0]
    res = plan_room(zimmer(rt, w, d), explain=False)
    assert res.layout.furniture, "leerer Vorschlag"
    roots, _ = resolve_program(res.layout.room, Profile(), CFG)
    anchors = [s.slot for s in roots if s.priority == 1 and CFG.catalog.type_info(
        CFG.catalog.item(s.items[0])["type"]).get("anchor")]
    assert all(res.furniture(a) is not None for a in anchors), [n.reason for n in res.not_placed]
    assert res.feasible


@pytest.mark.parametrize("rt", sorted(CFG.programs))
def test_raum_wird_nie_ueberfuellt(rt):
    for w, d in CFG.defaults["scenarios"]["typical_sizes"][rt]:
        res = plan_room(zimmer(rt, w, d), explain=False)
        limit = OCC["by_room"].get(rt, OCC["max_share"])
        if not res.relaxations:
            assert occupancy_share(res.layout, CFG, OCC["ignore_types"]) <= limit + 1e-9


def test_gleiche_eingabe_gleiches_ergebnis():
    a = plan_room(zimmer(w=3.0, d=3.4), profile=Profile(sleepers=2), explain=False)
    b = plan_room(zimmer(w=3.0, d=3.4), profile=Profile(sleepers=2), explain=False)
    assert [(f.name, f.item_id, f.x, f.y, f.rotation) for f in a.layout.furniture] == \
           [(f.name, f.item_id, f.x, f.y, f.rotation) for f in b.layout.furniture]


# ====================================================================== kleines Zimmer / großes Bett
def test_paar_im_kleinen_zimmer_bekommt_trotzdem_ein_bett():
    """Früher: 2,6 × 3,0 m für ein Paar → gar kein Bett (nur ein Schrank). Jetzt: Bett steht, die nötigen
    Kompromisse sind ausdrücklich benannt, und das Bett ist breit genug für zwei."""
    res = plan_room(zimmer(w=2.6, d=3.0), profile=Profile(sleepers=2))
    assert res.furniture("bett") is not None
    assert res.relaxations and any("Notlösung" in a for a in res.assumptions)
    assert mattress(res) >= 1.2
    space = analyse_space(res)
    assert any(a.problem.startswith("Notlösung") for a in space.advice)


def test_paarbett_schrumpft_von_160_auf_140_statt_zu_fehlen():
    r = zimmer(w=3.4, d=3.6)                  # 12,2 m² → Startgröße 160 für Paare
    res = plan_room(r, profile=Profile(sleepers=2), explain=False)
    assert res.furniture("bett") is not None and mattress(res) >= 1.4
    assert resolve_program(r, Profile(sleepers=2), CFG)[0][0].items[0] == "bett_160"


def test_notloesung_greift_nur_wenn_noetig():
    res = plan_room(zimmer(w=3.6, d=4.2), profile=Profile(sleepers=2), explain=False)
    assert not res.relaxations and res.feasible


def test_vorhandenes_riesenbett_bekommt_konkreten_platzvorschlag():
    r = zimmer(w=2.8, d=3.2)
    riesig = Furniture("bett", 1.9, 2.1, 0.45, x=1.4, y=3.2 - 1.05, rotation=180, name="Bett (Bestand)")
    res = plan_room(r, existing=[riesig], profile=Profile(sleepers=1))
    rep = analyse_space(res)
    first = rep.advice[0]
    assert "Bett (Bestand)" in first.problem and first.priority == 1
    assert first.saves_m2 > 0.5 and "SZ-47" in first.book
    assert "Bett 120×200" in first.solution                  # größtes Bett, das den Raum nicht dominiert
    assert res.furniture("bett") is not None                 # Bestand wird nicht entfernt


def test_platzvorschlag_haelt_mindestbreite_fuer_paare_ein():
    r = zimmer(w=2.8, d=3.2)
    riesig = Furniture("bett", 1.9, 2.1, 0.45, x=1.4, y=3.2 - 1.05, rotation=180, name="Bett (Bestand)")
    res = plan_room(r, existing=[riesig], profile=Profile(sleepers=2), explain=False)
    bett_tipp = next(a for a in analyse_space(res).advice if "Bett (Bestand)" in a.problem)
    assert "140" in bett_tipp.solution or "160" in bett_tipp.solution


def test_grosszuegiger_raum_braucht_keine_platzloesung_mit_prioritaet_1():
    rep = analyse_space(plan_room(zimmer(w=4.0, d=4.6), explain=False))
    assert rep.level in ("großzügig", "ausgewogen")
    assert not [a for a in rep.advice if a.priority == 1]
    assert "Bodenfläche" in rep.text()


def test_teilmoebliert_bestand_wird_genutzt_und_ergaenzt():
    alt = Furniture("schrank", 1.0, 0.6, 2.0, x=3.5 - 0.3, y=3.0, rotation=270, name="Alter Schrank")
    res = plan_room(zimmer(), existing=[alt], explain=False)
    assert len(res.layout.by_type("schrank")) == 1             # kein zweiter Schrank
    assert res.furniture("bett") is not None
    assert any("Alter Schrank ist schon da" in n for n in res.notes)


# ====================================================================== Personen / Pflanzen / Stauraum / Arbeit
def test_profil_haelt_paar_und_schlaefer_synchron():
    assert Profile(couple=True).sleepers == 2
    assert Profile(sleepers=2).couple is True
    assert dataclasses.replace(Profile(couple=True), sleepers=1).couple is False
    with pytest.raises(ValueError):
        Profile(sleepers=3)
    with pytest.raises(ValueError):
        Profile(storage_need="riesig")


def test_zwei_schlaefer_brauchen_mindestens_140():
    res = plan_room(zimmer(w=3.6, d=4.0), profile=Profile(sleepers=2), explain=False)
    assert mattress(res) >= CFG.rule("H-BED-SLEEPERS").params["min_mattress_m"]["2"]
    assert evaluate(res.layout, CFG, only=["H-BED-SLEEPERS"]).feasible


def test_pflanzen_im_schlafzimmer_nur_auf_wunsch_und_am_fenster():
    ohne = plan_room(zimmer(w=4.0, d=4.6), profile=Profile(), explain=False)
    mit = plan_room(zimmer(w=4.0, d=4.6), profile=Profile(wants_plants=True), explain=False)
    assert not ohne.layout.by_type("pflanze")
    assert mit.layout.by_type("pflanze")
    assert evaluate(mit.layout, CFG, only=["S-PLANT-WINDOW"]).result("S-PLANT-WINDOW").ok


def test_klares_nein_zu_pflanzen_gilt_in_jedem_raum():
    for rt in ("wohnzimmer", "buero", "esszimmer"):
        w, d = CFG.defaults["scenarios"]["typical_sizes"][rt][1]
        assert plan_room(zimmer(rt, w, d), explain=False).layout.by_type("pflanze")
        assert not plan_room(zimmer(rt, w, d), profile=Profile(wants_plants=False), explain=False).layout.by_type("pflanze")


def test_stauraum_wenig_vs_viel():
    wenig = plan_room(zimmer(w=3.6, d=4.0), profile=Profile(storage_need="wenig"), explain=False)
    viel = plan_room(zimmer(w=3.6, d=4.0), profile=Profile(storage_need="viel"), explain=False)
    w_wenig = wenig.furniture("schrank").width
    w_viel = viel.furniture("schrank").width
    assert w_viel > w_wenig and not wenig.layout.by_type("kommode")


def test_arbeitsplatz_im_schlafzimmer_nur_auf_wunsch_mit_stuhl():
    assert not plan_room(zimmer(w=3.6, d=4.2), explain=False).layout.by_type("schreibtisch")
    res = plan_room(zimmer(w=3.6, d=4.2), profile=Profile(works_from_home=True), explain=False)
    assert res.layout.by_type("schreibtisch") and res.layout.by_type("stuhl")


def test_esszimmer_sechs_personen_sechs_stuehle_gerade_zahl():
    w, d = CFG.defaults["scenarios"]["typical_sizes"]["esszimmer"][2]
    res = plan_room(zimmer("esszimmer", w, d), profile=Profile(occupants=6), explain=False)
    assert len(res.layout.by_type("stuhl")) == 6
    assert res.furniture("esstisch").item_id == "esstisch_130"
    assert seat_count(res.layout, CFG) >= 6 and res.feasible


def test_sitzplaetze_wohnzimmer_folgen_der_personenzahl():
    w, d = CFG.defaults["scenarios"]["typical_sizes"]["wohnzimmer"][1]
    res = plan_room(zimmer("wohnzimmer", w, d), profile=Profile(occupants=4), explain=False)
    assert seat_count(res.layout, CFG) >= 4
    assert evaluate(res.layout, CFG, only=["S-ENOUGH-SEATS"]).result("S-ENOUGH-SEATS").ok


# ====================================================================== Rückfragen
def test_rueckfragen_schlafzimmer_personen_pflanzen_stauraum_arbeit():
    ids = [q.id for q in preference_questions("schlafzimmer", Profile())]
    assert ids == ["sleepers", "plants", "storage", "workspace"]
    assert all(UNK in q.options for q in preference_questions("schlafzimmer", Profile()))
    assert [q.id for q in preference_questions("wohnzimmer", Profile())] == ["occupants", "plants"]


def test_beantwortetes_wird_nicht_nochmal_gefragt():
    p = apply_preferences(Profile(), {"sleepers": "2 Personen", "plants": "nein", "storage": UNK})
    assert p.sleepers == 2 and p.couple and p.wants_plants is False and p.storage_need is None
    assert [q.id for q in preference_questions("schlafzimmer", p)] == ["storage", "workspace"]
    assert "normaler Stauraum" in assumed_defaults("schlafzimmer", p)


def test_antworten_aendern_den_plan():
    r = zimmer(w=3.6, d=4.2)
    out = plan_with_uncertainty(r, ScanFlags(), answers={"sleepers": "2 Personen", "plants": "ja, gern"})
    assert out.plan is not None and out.profile.couple
    assert mattress(out.plan) >= 1.4 and out.plan.layout.by_type("pflanze")
    assert "sleepers" not in [q.id for q in out.preference_questions]


def test_tuer_unklar_fragt_nach_grundriss_und_liefert_drei_optionen():
    """Wie im Screenshot: 3,5 × 3,8 m, Balkontür gegenüber, Zimmertür nicht im Bild."""
    flags = ScanFlags(missing_door=True, partial_view=True, visible_walls=("left", "top", "right"),
                      camera_xy=(1.75, 0.0))
    room = Room("schlafzimmer", 3.5, 3.8, openings=[Opening("balcony_door", "top", 1.3, 1.6)], flags=flags)
    out = plan_with_uncertainty(room, flags)
    door_q = next(q for q in out.questions if q.id == "door")
    assert CFG.defaults["questions"]["floorplan_option"] in door_q.options and "Grundriss" in door_q.text
    assert out.wants_floorplan and len(out.scenarios) == 3
    assert len({s.room.main_door.wall for s in out.scenarios}) == 3
    for s in out.scenarios:
        assert s.plan.feasible and s.plan.furniture("bett") is not None
        ev = evaluate(s.plan.layout, CFG, only=["S-FEET-TO-DOOR", "H-WINDOW-FRONT", "H-DOOR-SWING"])
        assert ev.feasible and ev.result("S-FEET-TO-DOOR").ok
    # Grundriss-Antwort ist kein Türplatz: Flag bleibt, weiter 3 Optionen
    again = plan_with_uncertainty(room, flags, answers={"door": CFG.defaults["questions"]["floorplan_option"]})
    assert len(again.scenarios) == 3
    # Tür beantwortet → genau ein Plan
    one = plan_with_uncertainty(room, flags, answers={"door": "hinter mir", "door_pos": "links"})
    assert one.plan is not None and not one.scenarios


def test_bericht_hat_struktur_und_regelzusammenfassung():
    out = plan_with_uncertainty(zimmer(w=2.8, d=3.2), ScanFlags())
    txt = full_report(out)
    for teil in ("## (A)", "## (B)", "## (C)", "Wie viele Personen schlafen", "Platz: Möbel belegen", "greifen"):
        assert teil in txt
    assert "erfüllt" in rule_summary(out.plan.evaluation)


# ====================================================================== Architektur
def test_lockern_veraendert_die_originale_konfiguration_nicht():
    before = CFG.rule("H-WALKWAY").params["min_width_m"]
    cfg2 = relaxed_config(CFG, {"H-WALKWAY": {"min_width_m": 0.5}})
    assert cfg2.rule("H-WALKWAY").params["min_width_m"] == 0.5
    assert CFG.rule("H-WALKWAY").params["min_width_m"] == before


def test_neue_regeln_verweisen_auf_echte_buchregeln():
    for rid in ("H-OCCUPANCY", "H-BED-SLEEPERS", "S-BED-PROPORTION", "S-SPACE-IN-FRONT", "S-TALL-TO-BACK",
                "S-ENOUGH-SEATS"):
        assert book_references(CFG.rule(rid))
    bad = dataclasses.replace(CFG.rule("H-OCCUPANCY"), book=("XX-99",))
    with pytest.raises(ConfigError):
        book_references(bad)


def test_harte_und_weiche_regeln_strikt_getrennt():
    hard = {r.id for r in CFG.hard_rules}
    soft = {r.id for r in CFG.soft_rules}
    assert not hard & soft
    assert {"H-OCCUPANCY", "H-BED-SLEEPERS"} <= hard
    assert {"S-BED-PROPORTION", "S-SPACE-IN-FRONT", "S-TALL-TO-BACK", "S-ENOUGH-SEATS"} <= soft
    assert all(r.id.startswith("H-") for r in CFG.hard_rules) and all(r.id.startswith("S-") for r in CFG.soft_rules)


def test_layout_ohne_bett_ist_fuer_bettregeln_nicht_aktiv():
    lay = Layout(zimmer(), [], Profile(sleepers=2))
    ev = evaluate(lay, CFG, only=["H-BED-SLEEPERS", "S-BED-PROPORTION", "S-ENOUGH-SEATS"])
    assert all(not r.active for r in ev.results)


def test_mini_bad_bekommt_dusche_statt_pflanze():
    """Früher fehlte im 1,8 × 2,4-m-Bad die Dusche (Priorität 1), während Pflanze und Regal (Priorität 3) standen."""
    r = Room("bad", 1.8, 2.4, openings=[Opening("door", "bottom", 0.15, 0.9, is_main=True),
                                        Opening("window", "top", 0.3, 1.2, sill_height=0.9)])
    res = plan_room(r, explain=False)
    assert res.furniture("wanne_dusche") is not None and res.feasible
    assert not [n for n in res.not_placed if n.priority == 1]
    assert res.relaxations                                   # Kompromiss wird offen genannt


def test_alter_einrichter_zeigt_platzhinweis_bei_riesenbett():
    from fengshui.einrichten import platz_hinweise
    from fengshui.engine.adapter import to_legacy_layout
    r = zimmer(w=2.8, d=3.2, fenster=False)
    gross = Layout(r, [Furniture("bett", 1.9, 2.1, 0.45, x=1.4, y=2.15, rotation=180, name="Bett")])
    tipps = platz_hinweise(to_legacy_layout(gross))
    assert tipps and "Bett: 45%" in tipps[0] and "120×200" in tipps[1]
    normal = Layout(zimmer(w=4.0, d=4.6), [Furniture("bett", 1.5, 2.1, 0.45, x=2.0, y=3.55, rotation=180, name="Bett")])
    assert platz_hinweise(to_legacy_layout(normal)) == []
