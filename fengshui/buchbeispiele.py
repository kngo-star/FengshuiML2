"""
BUCHBEISPIELE – die GUT/SCHLECHT-Grundrisse aus dem Buch, als eigene Layouts nachgebaut.

Quelle: Cliff Tan, „Feng Shui Modern“ (Bloomsbury 2022), Illustrationen von Dura Lee. Seiten = PDF-Ausgabe.
Die Zeichnungen selbst sind NICHT im Projekt – nachgebaut sind nur Lage und Größe der Möbel.

Wozu? Das Buch nummeriert in jedem Paar, was falsch bzw. richtig ist. Damit lässt sich prüfen, ob unsere
Regelbasis das Buch richtig umsetzt:
  1. Bekommt GUT einen höheren Score als SCHLECHT?
  2. Erkennt die passende Regel jeden nummerierten Fehler (Strafe im SCHLECHT-Grundriss, keine im GUT-Grundriss)?

Maße: Die Abbildungen haben keinen Maßstab. Er wird über die Tür geschätzt (0,9 m ≈ 63 px bei 150 dpi →
70 px pro Meter). Möbelgrößen sind darum auf etwa ±15 cm genau; für die Anordnung reicht das.
Drehungen: Das Modell kennt nur 0/90/180/270 Grad – schräg gestellte Sessel sind auf die nächste Richtung
gerundet.

Jedes Beispiel hat eine Liste `BEFUNDE`: Nummer im Buch → Text → Regel-IDs, die ihn erkennen sollen
(leer = unsere Regelbasis hat dafür noch keine Prüfung).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .modell import Bewohner, Layout, Moebel, Oeffnung, Raum

PX_PRO_M = 70.0          # 150-dpi-Rendering der PDF-Seite, siehe oben


def _m(px: float, ursprung: float) -> float:
    return round((px - ursprung) / PX_PRO_M, 2)


@dataclass
class Befund:
    nr: str
    text: str                       # Bildunterschrift, sinngemäß
    regeln: tuple = ()              # Regel-IDs aus regeln.py, die das erkennen sollen
    hinweis: str = ""


@dataclass
class Buchbeispiel:
    id: str
    titel: str
    seite: int
    art: str                        # "gut" | "schlecht"
    layout: Layout
    befunde: list = field(default_factory=list)
    partner: str = ""               # ID des Gegenstücks


# ====================================================================== Wohnzimmer (S. 69/70)
# Bildkoordinaten (Ausschnitt): Innenwand links x=73, rechts x=440, unten y=523. Oben eine Nische bis zur
# großen Glastür zum Balkon (y=150, x 145–395); die schmalen Wandstücke links/rechts der Nische sind
# weggelassen, der Raum reicht also bis zur Glastür. Die Glastür ist als Fenster bis zum Boden nachgebaut –
# das Buch sagt selbst: verglaste Terrassentüren zählen als Fenster, nicht als Türen (Kap. Eingang, S. 61).
_L, _U = 73, 523


def _x(px):
    return _m(px, _L)


def _y(py):
    return round((_U - py) / PX_PRO_M, 2)


def _wohnzimmer_raum(name: str) -> Raum:
    return Raum(name, breite=_x(440), tiefe=_y(150), raumtyp="wohnzimmer", hoehe=2.6, oeffnungen=[
        Oeffnung("tuer", wand="unten", von=_x(150), breite=0.9, hoehe=2.1),
        Oeffnung("fenster", wand="oben", von=_x(145), breite=_m(395, 145), bruestung=0.0, hoehe=2.2),
    ])


def _moebel(typ, breite, tiefe, x_px, y_px, rot, name="", hoehe=0.8, rund=False, wand=None, raum=None) -> Moebel:
    """Möbel aus Bildkoordinaten. `wand`: an diese Wand schieben (Bildmitten sind nur ±5 cm genau)."""
    m = Moebel(typ, breite=breite, tiefe=tiefe, hoehe=hoehe, name=name or typ, x=_x(x_px), y=_y(y_px), rot=rot,
               rund=rund)
    dx, dy = m.ausdehnung
    if wand == "links":
        m.x = round(dx / 2 + 0.01, 3)
    elif wand == "rechts":
        m.x = round(_x(440) - dx / 2 - 0.01, 3)
    elif wand == "unten":
        m.y = round(dy / 2 + 0.01, 3)
    elif wand == "oben":
        m.y = round(_y(150) - dy / 2 - 0.01, 3)
    return m


def wohnzimmer_schlecht() -> Buchbeispiel:
    lay = Layout(_wohnzimmer_raum("Buch S. 69 – Wohnzimmer SCHLECHT"), [
        _moebel("tv", 1.8, 0.45, 267, 198, 180, "TV-Lowboard", hoehe=0.5),          # 4: vor der Glastür, Mittelpunkt
        _moebel("teppich", 2.0, 1.4, 268, 305, 0, "Teppich", hoehe=0.01),
        _moebel("sofa", 1.8, 0.95, 267, 421, 0, "Sofa"),                           # 2: frei im Raum, Rücken zur Tür
        _moebel("couchtisch", 0.7, 0.7, 198, 355, 0, "Beistelltisch rund", hoehe=0.45, rund=True),
        _moebel("sessel", 0.85, 0.85, 140, 380, 0, "Sessel links"),                # 3: schaut zum TV
        _moebel("sofa", 1.8, 0.95, 405, 317, 270, "Sofa rechts", wand="rechts"),   # zweites Sofa an der rechten Wand
        _moebel("sessel", 0.85, 0.85, 405, 490, 0, "Sessel allein"),               # 6: außerhalb des Kreises
        _moebel("kommode", 0.95, 0.7, 97, 262, 90, "Schrank links", hoehe=1.0, wand="links"),   # 5: freie Ecken
        _moebel("kommode", 0.95, 0.7, 97, 489, 90, "Schrank an der Tür", hoehe=1.0, wand="links"),  # 1: enger Eingang
    ], Bewohner())
    return Buchbeispiel("WZ-S69", "Wohnzimmer SCHLECHT", 69, "schlecht", lay, [
        Befund("1", "enger Eingang erschwert das Hereinkommen", ("H04",)),
        Befund("2", "Sofa nicht in Kommandoposition", ("K01", "K03")),
        Befund("3", "alle Sitze schauen auf den TV", ("S06",)),
        Befund("4", "TV an der prominentesten Stelle", ("S05",)),
        Befund("5", "frei stehende Möbel mit offenen Ecken", (),
               "noch keine Prüfung für Möbelecken außerhalb des Schlafzimmers"),
        Befund("6", "einzelner Sessel außerhalb des Kreises (unwillkommener Gast)", ("S06",)),
    ], partner="WZ-S70")


def wohnzimmer_gut() -> Buchbeispiel:
    lay = Layout(_wohnzimmer_raum("Buch S. 70 – Wohnzimmer GUT"), [
        _moebel("kommode", 2.4, 0.6, 97, 290, 90, "Sideboard links", hoehe=0.8, wand="links"),
        _moebel("tv", 2.0, 0.6, 97, 446, 90, "TV-Möbel links", hoehe=0.6, wand="links"),  # 4: dezent, nicht im Blick
        _moebel("tischleuchte", 0.3, 0.3, 97, 230, 90, "Leuchte auf dem Sideboard", hoehe=0.5, wand="links"),
        _moebel("sessel", 0.85, 0.85, 185, 210, 90, "Sessel"),                     # 3: schließt den Kreis
        _moebel("sofa", 2.6, 0.95, 405, 345, 270, "Sofa", wand="rechts"),          # 2: groß, in Kommandoposition
        _moebel("beistelltisch", 0.45, 0.45, 420, 237, 270, "Beistelltisch oben", hoehe=0.55, wand="rechts"),
        _moebel("beistelltisch", 0.45, 0.45, 420, 453, 270, "Beistelltisch unten", hoehe=0.55, wand="rechts"),
        _moebel("tischleuchte", 0.3, 0.3, 420, 237, 270, "Leuchte oben", hoehe=0.5, wand="rechts"),
        _moebel("tischleuchte", 0.3, 0.3, 420, 453, 270, "Leuchte unten", hoehe=0.5, wand="rechts"),
        _moebel("pflanze", 0.45, 0.45, 400, 195, 0, "Pflanze", hoehe=1.2, rund=True),  # 5: Ecke weich
        _moebel("teppich", 3.1, 3.5, 282, 342, 0, "Teppich", hoehe=0.01),
        _moebel("couchtisch", 1.2, 1.2, 288, 345, 0, "Couchtisch", hoehe=0.4),       # 6: Anker
        _moebel("bank", 1.5, 0.55, 290, 465, 0, "Hocker/Bank", hoehe=0.45),
        _moebel("konsole", 2.8, 0.45, 339, 505, 0, "Konsole unten", hoehe=0.8, wand="unten"),
    ], Bewohner())
    return Buchbeispiel("WZ-S70", "Wohnzimmer GUT", 70, "gut", lay, [
        Befund("1", "offener Eingang – das Chi kann sanft hereinfließen", ("H04",)),
        Befund("2", "großzügiges Sofa in Kommandoposition", ("K01", "K03")),
        Befund("3", "die Sitze bilden einen geschlossenen Kreis", ("S06",)),
        Befund("4", "TV dezent und vom Eingang aus nicht zu sehen", ("S05",)),
        Befund("5", "offene Ecken mit Möbeln oder Pflanzen gefüllt", ("C03",),
               "Pflanze in der Ecke bekommt genug Licht"),
        Befund("6", "markanter Couchtisch als Anker", ()),
    ], partner="WZ-S69")


BEISPIELE = {"WZ-S69": wohnzimmer_schlecht, "WZ-S70": wohnzimmer_gut}
PAARE = [("WZ-S70", "WZ-S69")]          # (gut, schlecht)
