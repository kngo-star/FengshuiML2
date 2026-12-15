"""Handyfotos haben 12 Millionen Pixel – die Auswertung darf dafür nicht mehrere GB Speicher brauchen."""
import numpy as np
import pytest

from fengshui import foto3d, segment

torch = pytest.importorskip("torch")
pytest.importorskip("cv2")


def _logits():
    x = torch.zeros(1, 150, 128, 96)
    x[0, 7, :64] = 9.0            # obere Hälfte: Klasse 7, untere: Klasse 3
    x[0, 3, 64:] = 9.0
    return x


def test_hochrechnen_volles_handyfoto(monkeypatch):
    groessen = []
    echt = torch.nn.functional.interpolate

    def merke(x, size=None, **k):
        groessen.append((x.shape[1], *size))
        return echt(x, size=size, **k)
    monkeypatch.setattr(torch.nn.functional, "interpolate", merke)
    klassen, sicher = segment._hochrechnen(_logits(), (4096, 3072))
    assert max(k * h * b for k, h, b in groessen) < 25e6, "sonst 150 × 12 Mio. Zahlen = 7,5 GB"
    assert klassen.shape == sicher.shape == (4096, 3072) and klassen.dtype == np.uint8
    assert (klassen[:1990] == 7).all() and (klassen[2110:] == 3).all()


def test_kleines_foto_bleibt_pixelgenau():
    x = torch.randn(1, 150, 32, 40)
    voll = torch.nn.functional.interpolate(x, size=(300, 400), mode="bilinear", align_corners=False)
    klassen, sicher = segment._hochrechnen(x, (300, 400))
    assert (klassen == voll.argmax(1)[0].numpy()).all()
    assert np.allclose(sicher, voll.softmax(1).max(1).values[0].numpy(), atol=1e-5)


def _kamera(f35, bekannt=True, B=4096, H=3072):
    f = f35 / 36 * max(B, H)
    return foto3d.Kamera(f, f, B / 2, H / 2, B, H, bildwinkel_bekannt=bekannt)


def test_objektiv_faktor_weitwinkel():
    """Handy 0,5× (13 mm): Die KI-Tiefe ist 2,4-mal so weit wie bei 33 mm – ein Schlafzimmer wurde 5,4 × 7,1 m groß."""
    f = {mm: foto3d.objektiv_faktor(_kamera(mm)) for mm in (13, 18, 24, 33)}
    gemessen = {13: 2.36, 18: 1.71, 24: 1.32, 33: 1.0}          # gerenderte Zimmer mit bekannter Tiefe
    for mm, zu_weit in gemessen.items():
        assert f[mm] / f[33] * zu_weit == pytest.approx(1, abs=0.1), mm
    assert foto3d.objektiv_faktor(_kamera(33)) == pytest.approx(1.0, abs=0.01)


def test_objektiv_faktor_hochformat_gleich_und_ohne_kameradaten_eins():
    assert foto3d.objektiv_faktor(_kamera(24)) == foto3d.objektiv_faktor(_kamera(24, B=3072, H=4096))
    assert foto3d.objektiv_faktor(_kamera(13, bekannt=False)) == 1.0 == foto3d.objektiv_faktor(None)


def test_lama_rechnet_grosse_fotos_klein_und_laesst_den_rest_scharf(monkeypatch):
    from fengshui import foto_korrektur as fk
    gesehen = []

    def falsch(rgb, maske):
        gesehen.append(rgb.shape)
        return np.full_like(rgb, 200)
    monkeypatch.setattr(fk, "_lama_rechnen", falsch)
    rgb = np.random.default_rng(0).integers(0, 100, (4096, 3072, 3), np.uint8)
    maske = np.zeros((4096, 3072), bool)
    maske[1000:2000, 500:900] = True
    aus = fk._lama(rgb, maske)
    assert max(gesehen[0]) <= fk.LAMA_MAX and aus.shape == rgb.shape
    assert (aus[maske] == 200).all() and (aus[~maske] == rgb[~maske]).all()
