"""Die 3D-Ansicht hat in beiden Tabs die volle Breite (Nutzer-Feedback Dez. 2026: neben dem Grundriss war sie
„hineingequetscht“, ihre Bedienfelder deckten das Zimmer zu). Prüft den Aufbau in app.py, ohne gradio."""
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


def test_3d_ansicht_steht_nicht_neben_dem_grundriss():
    with open(APP, encoding="utf-8") as f:
        baum = ast.parse(f.read())
    for tab in ("_tab_verbessern", "_tab_einrichten"):
        for name in ("ansicht", "grundriss"):
            bloecke = _container(baum, tab, name)
            assert not any(b.startswith("gr.Row") for b in bloecke), f"{tab}: {name} steht in einer Reihe: {bloecke}"
