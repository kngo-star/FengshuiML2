"""Rückfragen (zum Antippen) und 3-Optionen-Logik bei Teilansicht / fehlender Tür / unsicheren Maßen."""
from fengshui.engine import Opening, Room, ScanFlags, apply_answers, plan_with_uncertainty, questions_for
from fengshui.engine.uncertainty import door_position_question, make_scenarios
from tests.engine_helfer import CFG

UNK = CFG.defaults["questions"]["unknown"]


def teilansicht():
    flags = ScanFlags(missing_door=True, partial_view=True, unknown_dimensions=True, depth_known=False,
                      visible_walls=("left", "top", "right"), camera_xy=(1.7, 0.0))
    return Room("schlafzimmer", 3.4, 3.7, openings=[Opening("window", "top", 1.1, 1.2, sill_height=0.9)],
                flags=flags), flags


def test_fragen_nur_zum_antippen_hoechstens_drei():
    room, flags = teilansicht()
    qs = questions_for(room, flags)
    assert 1 <= len(qs) <= CFG.defaults["questions"]["max_questions"]
    assert all(q.options and UNK in q.options for q in qs if q.kind == "choice")
    assert qs[0].id == "door"


def test_keine_fragen_wenn_alles_bekannt():
    r = Room("schlafzimmer", 3.4, 4.0, openings=[Opening("door", "bottom", 0.2, 0.9, is_main=True)])
    out = plan_with_uncertainty(r, ScanFlags())
    assert out.plan is not None and not out.questions and not out.scenarios


def test_genau_drei_verschiedene_optionen_jede_regelkonform():
    room, flags = teilansicht()
    out = plan_with_uncertainty(room, flags)
    assert len(out.scenarios) == 3
    tueren = {(s.room.main_door.wall, s.room.main_door.offset) for s in out.scenarios}
    assert len(tueren) == 3
    for s in out.scenarios:
        assert s.plan.feasible and len(s.plan.placements) >= 5
        assert s.assumptions and all("angenommen" in a or "ignoriert" in a for a in s.assumptions)


def test_tuer_zuerst_an_der_wand_die_das_foto_nicht_zeigt():
    room, flags = teilansicht()
    sc = make_scenarios(room, flags)
    assert sc[0].room.main_door.wall == "bottom"          # hinter der Kamera


def test_unsichere_tiefe_nie_kleiner_als_gemessen():
    room, flags = teilansicht()
    for s in make_scenarios(room, flags):
        assert s.room.width == 3.4                         # Breite war gemessen
        assert s.room.depth >= 3.7                         # Tiefe nur Mindestmaß


def test_antworten_loesen_alles_auf_und_geben_einen_plan():
    room, flags = teilansicht()
    ans = {"door": "links", "door_pos": "nah bei mir", "behind": "ca. 1 m"}
    r2, f2 = apply_answers(room, flags, ans)
    assert r2.main_door.wall == "left" and r2.main_door.offset < 1.0
    assert r2.depth == 3.7 + 1.0 and not f2.unknown_dimensions and not f2.missing_door
    out = plan_with_uncertainty(room, flags, answers=ans)
    assert out.plan is not None and out.plan.feasible and not out.scenarios


def test_weiss_nicht_fuehrt_zu_optionen():
    room, flags = teilansicht()
    out = plan_with_uncertainty(room, flags, answers={"door": UNK})
    assert len(out.scenarios) == 3


def test_nachfrage_zur_tuerlage_passt_zur_wand():
    assert "nah bei mir" in door_position_question({"door": "links"}).options
    assert "links" in door_position_question({"door": "gegenüber"}).options
    assert door_position_question({"door": UNK}) is None


def test_fehlende_fenster_werden_je_option_anders_angenommen():
    flags = ScanFlags(unknown_windows=True, visible_walls=("left", "top"))
    r = Room("buero", 3.0, 3.6, openings=[Opening("door", "bottom", 0.2, 0.9, is_main=True)], flags=flags)
    sc = make_scenarios(r, flags)
    walls = [tuple(sorted(o.wall for o in s.room.windows)) for s in sc]
    assert len(set(walls)) == 3


def test_zweites_foto_nur_wenn_wirklich_noetig():
    room, flags = teilansicht()
    assert "photo" not in [q.id for q in questions_for(room, flags)]           # 3 Wände sichtbar → reicht
    wenig = ScanFlags(partial_view=True, unknown_dimensions=True, width_known=False, depth_known=False,
                      visible_walls=("top",))
    r = Room("schlafzimmer", 2.5, 1.5, openings=[Opening("door", "top", 0.2, 0.9, is_main=True)], flags=wenig)
    assert "photo" in [q.id for q in questions_for(r, wenig)]
