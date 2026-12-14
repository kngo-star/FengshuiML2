"""Himmelsrichtung aus dem Handy-Kompass (EXIF) oder aus der Angabe in der App."""
from PIL import Image

from fengshui.foto3d import kompass_aus_foto, nord_wand_aus_blick


def test_nordwand_aus_blick():
    assert nord_wand_aus_blick((0.0, 1.0), 0) == "oben"        # Blick zur oberen Wand, Kamera zeigt nach Norden
    assert nord_wand_aus_blick((0.0, 1.0), 90) == "links"      # Blick nach Osten -> Norden ist links
    assert nord_wand_aus_blick((0.0, 1.0), 180) == "unten"
    assert nord_wand_aus_blick((1.0, 0.0), 270) == "unten"     # Blick nach rechts = Westen -> Norden rechts vom Blick
    assert nord_wand_aus_blick((0.92, 0.39), 0) == "rechts"    # schräger Blick: nächste Wand


def test_kompass_aus_exif(tmp_path):
    p = tmp_path / "f.jpg"
    ex = Image.Exif()
    ex[0x8825] = {16: "T", 17: 123.5}
    Image.new("RGB", (32, 24)).save(p, exif=ex)
    assert abs(kompass_aus_foto(str(p)) - 123.5) < 1e-6
    q = tmp_path / "g.jpg"
    Image.new("RGB", (32, 24)).save(q)
    assert kompass_aus_foto(str(q)) is None
