"""Einleser für 3D-FRONT und ScanNet – geprüft an selbst gebauten Mini-Dateien im Originalformat (keine echten Daten)."""
import json
import math
import struct

import numpy as np
import pytest

from fengshui.datensaetze import front3d_zimmer, scannet_moebel, vergleich


def _obj(pfad, b, h, t):
    pfad.parent.mkdir(parents=True)
    pfad.write_text("".join(f"v {x} {y} {z}\n" for x in (-b / 2, b / 2) for y in (0, h) for z in (-t / 2, t / 2)))


def _front(tmp_path, winkel, boden=None):
    _obj(tmp_path / "future" / "bett1" / "raw_model.obj", 1.6, 1.0, 2.1)
    (tmp_path / "future" / "model_info.json").write_text(json.dumps([{"model_id": "bett1", "category": "King-size Bed"}]))
    b = math.radians(winkel) / 2
    boden = boden or ([10, 0, 5, 14, 0, 5, 14, 0, 8, 10, 0, 8], [0, 1, 2, 0, 2, 3])
    kind = {"rot": [0, 0, 0, 1], "pos": [0, 0, 0], "scale": [1, 1, 1]}
    d = {"furniture": [{"uid": "f1", "jid": "bett1", "valid": True}],
         "mesh": [{"uid": "m1", "type": "Floor", "xyz": boden[0], "faces": boden[1]},
                  {"uid": "m2", "type": "Door", "xyz": [10.2, 0, 5, 11.1, 0, 5, 11.1, 2.1, 5], "faces": [0, 1, 2]}],
         "scene": {"room": [{"type": "Bedroom", "instanceid": "Bedroom-1", "children": [
             {"ref": "m1", **kind}, {"ref": "m2", **kind},
             {"ref": "f1", "pos": [12, 0, 6.5], "rot": [0, math.sin(b), 0, math.cos(b)], "scale": [1, 1, 1]}]}]}}
    (tmp_path / "haus.json").write_text(json.dumps(d))
    return list(front3d_zimmer(str(tmp_path / "haus.json"), str(tmp_path / "future")))


@pytest.mark.parametrize("winkel, vorne_xz", [(0, (0, 1)), (90, (1, 0)), (180, (0, -1)), (-90, (-1, 0))])
def test_3dfront_masse_lage_und_drehung(tmp_path, winkel, vorne_xz):
    from fengshui.modell import Moebel
    z, = _front(tmp_path, winkel)
    assert (z["raum"]["breite"], z["raum"]["tiefe"]) == (4.0, 3.0)
    m = z["moebel"][0]
    assert (m["typ"], m["breite"], m["tiefe"], m["x"], m["y"]) == ("bett", 1.6, 2.1, 2.0, 1.5)
    fx, fy = Moebel("bett", 1.6, 2.1, .5, "B", 0, 0, m["rot"]).vorne
    assert (round(fx), round(fy)) == (vorne_xz[0], -vorne_xz[1])                    # unser Grundriss: Y = −z
    tuer, = z["raum"]["oeffnungen"]
    assert (tuer["typ"], tuer["wand"], tuer["von"], tuer["breite"]) == ("tuer", "oben", 0.2, 0.9)


def test_3dfront_schiefe_moebel_und_verwinkelte_raeume_fallen_weg(tmp_path):
    assert _front(tmp_path / "a", 45) == []
    l_form = ([0, 0, 0, 4, 0, 0, 4, 0, 2, 2, 0, 2, 2, 0, 4, 0, 0, 4], [0, 1, 2, 0, 2, 3, 0, 3, 4, 0, 4, 5])
    assert _front(tmp_path / "b", 0, l_form) == []


def test_scannet_misst_schraeg_stehendes_bett(tmp_path):
    """Im Scan steht das Bett um 30° gedreht: ein achsparalleler Kasten wäre viel zu groß."""
    o = tmp_path / "scene0000_00"
    o.mkdir()
    rng = np.random.default_rng(0)
    q = rng.uniform([-.8, -1, 0], [.8, 1, .5], (4000, 3))
    c, s = math.cos(.52), math.sin(.52)
    q[:, :2] = q[:, :2] @ np.array([[c, s], [-s, c]])
    boden = np.c_[rng.uniform(-3, 3, (2000, 2)), np.zeros(2000)]
    p = np.r_[q, boden]
    kopf = (f"ply\nformat binary_little_endian 1.0\nelement vertex {len(p)}\nproperty float x\nproperty float y\nproperty float z\n"
            "property uchar red\nproperty uchar green\nproperty uchar blue\nproperty uchar alpha\nelement face 0\n"
            "property list uchar int vertex_indices\nend_header\n")
    (o / "scene0000_00_vh_clean_2.ply").write_bytes(kopf.encode() + b"".join(struct.pack("<3f4B", *v, 0, 0, 0, 255) for v in p))
    (o / "scene0000_00_vh_clean_2.0.010000.segs.json").write_text(json.dumps({"segIndices": [1] * len(q) + [2] * len(boden)}))
    (o / "scene0000_00.aggregation.json").write_text(json.dumps({"segGroups": [
        {"objectId": 0, "label": "bed", "segments": [1]}, {"objectId": 1, "label": "floor", "segments": [2]}]}))
    (o / "scene0000_00.txt").write_text("axisAlignment = 1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1\n")
    m, = scannet_moebel(str(o))
    assert m["typ"] == "bett" and m["lang"] == pytest.approx(2.0, abs=.04) and m["kurz"] == pytest.approx(1.6, abs=.04)
    z, = vergleich([m])
    assert z["passt"] == 1.0


def test_scannet_mittelwerte_stuetzen_unsere_hoehen():
    """Mittlere ScanNet-Höhen (votenet, scannet_means.npz) liegen in unseren Spannen. Breite/Tiefe sind dort entlang der
    Raumachsen gemittelt und darum nicht vergleichbar; „cabinet“ mischt Küchen-, Kleider- und Unterschränke."""
    from fengshui.moebelmasse import masse
    for typ, h in {"sofa": .83, "regal": 1.69, "schreibtisch": .88}.items():
        assert masse(typ).hoehe.klein <= h <= masse(typ).hoehe.gross, typ
