"""Gemeinsame Einstellungen für pytest."""
import os

# Tests rechnen überall gleich – auf dem Mac mit Grafikkarte wie auf einem Laptop ohne (sonst wählte tempo.py dort
# „schnell“, hier „genau“). Tests für den Schnell-Modus schalten ihn selbst um.
os.environ.setdefault("FENGSHUI_TEMPO", "genau")
