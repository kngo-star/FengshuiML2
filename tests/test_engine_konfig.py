"""Konfiguration: Validierung, keine Magic Numbers in der Auswertungslogik, Buchbezug, Adapter zum Altsystem."""
import ast
import json
import os
import shutil
import tempfile

import pytest

from fengshui.engine import Furniture, Layout, Opening, Room, RuleKind
from fengshui.engine.adapter import from_legacy_layout, to_legacy_layout
from fengshui.engine.rules import CONFIG_DIR, ConfigError, book_references, load_config
from tests.engine_helfer import CFG

ENGINE = os.path.dirname(CONFIG_DIR)


def test_konfiguration_laedt_und_trennt_hart_und_weich():
    assert CFG.hard_rules and CFG.soft_rules
    assert all(r.kind in (RuleKind.HARD, RuleKind.SOFT) for r in CFG.rules)
    assert {"H-WINDOW-FRONT", "H-WALKWAY", "H-DOOR-SWING", "H-ENTRANCE", "H-OVERLAP"} <= {r.id for r in CFG.hard_rules}


def _kaputt(aendern):
    tmp = tempfile.mkdtemp()
    shutil.copy(os.path.join(CONFIG_DIR, "rules.json"), tmp)
    p = os.path.join(tmp, "rules.json")
    d = json.load(open(p, encoding="utf-8"))
    aendern(d["rules"])
    json.dump(d, open(p, "w", encoding="utf-8"))
    load_config.cache_clear()
    try:
        return load_config(tmp)
    finally:
        load_config.cache_clear()


@pytest.mark.parametrize("aendern,meldung", [
    (lambda rs: rs.append(dict(rs[0])), "doppelt"),
    (lambda rs: rs[0].update(kind="mittel"), "hard"),
    (lambda rs: rs[0].update(check="gibt_es_nicht"), "Prüffunktion"),
    (lambda rs: rs[0].update(weight=0), "weight"),
    (lambda rs: rs[0].pop("room_types"), "room_types"),
])
def test_fehlerhafte_regeldatei_gibt_verstaendliche_meldung(aendern, meldung):
    with pytest.raises(ConfigError, match=meldung):
        _kaputt(aendern)


def test_keine_magic_numbers_in_den_pruefungen():
    """Alle Schwellen kommen aus rules.json/furniture.json – im Code stehen nur 0, 1, 2, 100 (cm-Anzeige),
    die Rauschschwelle REPORT_EPS und Schutz gegen Division durch 0."""
    erlaubt = {0, 1, 2, 100, 0.0, 1.0, 0.02, 1e-9}
    tree = ast.parse(open(os.path.join(ENGINE, "checks.py"), encoding="utf-8").read())
    zahlen = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, (int, float))
              and not isinstance(n.value, bool)}
    assert zahlen <= erlaubt, f"Zahlen im Code statt in der Konfiguration: {sorted(zahlen - erlaubt)}"


def test_jede_regel_mit_altpruefung_hat_buchbezug():
    ohne = [r.id for r in CFG.rules if r.legacy and not book_references(r)]
    # H-ENTRANCE/H-AGAINST-WALL sind Menschenverstand-Ergänzungen (H14/H15) ohne Buchregel-Verweis
    assert set(ohne) <= {"H-ENTRANCE", "H-AGAINST-WALL", "S-TV-VISIBLE"}, ohne


def test_raumprogramme_verweisen_nur_auf_katalog():
    for rt, prog in CFG.programs.items():
        for s in prog["slots"]:
            for c in s["choices"]:
                assert c["item"] in CFG.catalog.items, (rt, c["item"])


def test_adapter_hin_und_zurueck():
    r = Room("schlafzimmer", 3.4, 4.0, openings=[Opening("door", "bottom", 0.2, 0.9, is_main=True),
                                                 Opening("window", "top", 1.0, 1.2, sill_height=0.9)])
    lay = Layout(r, [Furniture("bett", 1.5, 2.1, 0.45, x=2.35, y=2.0, rotation=270, name="Bett")])
    zurueck = from_legacy_layout(to_legacy_layout(lay))
    assert (zurueck.room.width, zurueck.room.depth) == (3.4, 4.0)
    assert zurueck.room.main_door.wall == "bottom" and zurueck.room.windows[0].sill_height == 0.9
    b = zurueck.by_name("Bett")
    assert (b.x, b.y, b.rotation) == (2.35, 2.0, 270)
