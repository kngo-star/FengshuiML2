"""Minimaler Ersatz für gradio: lädt app.py ohne Server, damit sich die Ereignis-Funktionen direkt testen lassen.

    with app_ohne_gradio() as (app, gr):
        app.seite()                     # baut die Oberfläche; gr.EREIGNISSE enthält die Verdrahtung
"""
import contextlib
import importlib
import sys
import types


def _modul() -> types.ModuleType:
    gr = types.ModuleType("gradio")

    class _Alles:
        def __init__(self, *a, **k):
            self.a, self.k = a, k

        def __call__(self, *a, **k):
            return _Alles()

        def __getattr__(self, n):
            if n.startswith("__"):
                raise AttributeError(n)
            return _Alles()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    gr.EREIGNISSE = []          # (Ereignis, Funktion, Eingaben, Ausgaben, Komponente)
    gr.MELDUNGEN = []

    class Komponente(_Alles):
        def __getattr__(self, n):
            if n.startswith("__"):
                raise AttributeError(n)

            def ereignis(fn=None, inputs=None, outputs=None, **k):
                gr.EREIGNISSE.append((n, fn, list(inputs or []), list(outputs or []), self))
                return Komponente()
            return ereignis

    for n in ("Image", "Dropdown", "Radio", "Number", "Button", "Markdown", "HTML", "File", "Textbox", "State",
              "Tab", "Row", "Column", "Accordion", "Blocks", "Gallery", "Dataframe", "Checkbox", "Slider"):
        setattr(gr, n, type(n, (Komponente,), {}))

    class Error(Exception):
        def __init__(self, msg="", duration=None):
            super().__init__(msg)

    class Progress:
        def __init__(self, *a, **k):
            pass

        def __call__(self, *a, **k):
            pass

    class SelectData:
        def __init__(self, index):
            self.index = index

    gr.Error, gr.Progress, gr.SelectData = Error, Progress, SelectData
    gr.Warning = lambda msg, *a, **k: gr.MELDUNGEN.append(msg)
    gr.Info = lambda msg, *a, **k: gr.MELDUNGEN.append(msg)
    gr.update = lambda **k: dict(k, __type__="update")
    gr.themes = _Alles()
    return gr


@contextlib.contextmanager
def app_ohne_gradio():
    alt = {n: sys.modules.get(n) for n in ("gradio", "app")}
    gr = _modul()
    sys.modules["gradio"] = gr
    sys.modules.pop("app", None)
    try:
        app = importlib.import_module("app")
        yield app, gr
    finally:
        for n, m in alt.items():
            if m is None:
                sys.modules.pop(n, None)
            else:
                sys.modules[n] = m
