"""Aufbau von Bereich 2 (Dez. 2026): Die Grundrisse „Heute“ und „Vorschlag“ stehen als zwei Bilder nebeneinander (auf schmalen
Bildschirmen untereinander, über die Mindestbreite der Spalten), die 3D-Ansicht darunter in voller Breite – neben dem Grundriss
war sie „hineingequetscht“. Prüft den Aufbau in app.py, ohne gradio."""
import ast
import os

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app.py")


def _container(baum: ast.AST, funktion: str, name: str) -> list[str]:
    """Die gr.Row/gr.Column/…-Blöcke, in denen `name = …` in `funktion` steht (von außen nach innen)."""
    fn = next(n for n in ast.walk(baum) if isinstance(n, ast.FunctionDef) and n.name == funktion)
    gefunden: list[list[str]] = []

    def besuche(knoten, stapel):
        for kind in ast.iter_child_nodes(knoten):
            neu = stapel
            if isinstance(kind, ast.With):
                neu = stapel + [ast.unparse(item.context_expr) for item in kind.items]
            if isinstance(kind, ast.Assign) and any(isinstance(z, ast.Name) and z.id == name for z in kind.targets):
                gefunden.append(neu)
            besuche(kind, neu)
    besuche(fn, [])
    assert len(gefunden) == 1, f"{name} in {funktion}: {len(gefunden)}×"
    return gefunden[0]


def _baum():
    with open(APP, encoding="utf-8") as f:
        return ast.parse(f.read())


def test_3d_ansicht_hat_die_volle_breite():
    baum = _baum()
    for tab in ("_tab_verbessern", "_tab_einrichten"):
        bloecke = _container(baum, tab, "ansicht")
        assert not any(b.startswith("gr.Row") for b in bloecke), f"{tab}: 3D steht in einer Reihe: {bloecke}"


def test_heute_und_vorschlag_nebeneinander_schmal_untereinander():
    baum = _baum()
    heute, vorschlag = _container(baum, "_tab_verbessern", "grundriss_heute"), _container(baum, "_tab_verbessern", "grundriss")
    reihe = [b for b in heute if b.startswith("gr.Row")]
    assert reihe and reihe == [b for b in vorschlag if b.startswith("gr.Row")], "beide in derselben Reihe"
    assert all("min_width" in b for b in (heute[-1], vorschlag[-1])), "Mindestbreite: schmal rutschen sie untereinander"
