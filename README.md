# FengshuiML2 – Feng-Shui-Zimmerplaner

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/kngo-star/FengshuiML2/blob/main/fengshui_colab.ipynb)

Regelbasis + Optimierer + Machine Learning + YOLO-Fotoanalyse

Python-Projekt für PyCharm, das dein Zimmer automatisch nach den Feng-Shui-Regeln aus dem Buch
einrichtet (Form-Schule: Kommandoposition, Chi-Fluss, fünf Elemente).

**Auf einen Blick (aktueller Stand):**

| | Anzahl |
|---|---|
| Buchregeln (WENN-DANN, `fengshui/buchregeln.py`) | 322 |
| davon automatisch geprüft (Grundriss, Foto oder Profil) | 219 |
| geometrische Prüfungen (`fengshui/regeln.py`) | 90 = 77 aus dem Buch + 13 Menschenverstand (H08–H16, K18, Alltag A01–A03) |
| Einrichtungsregeln für leere Räume (`fengshui/einrichtungsregeln.py`) | 112 |
| Foto-Prüfungen (`fengshui/foto.py`) | F01–F19 |
| Tests (`python -m pytest tests`) | 765 |
| Szenarien (nachgebaute Zimmer, `szenarien_pruefen.py`) | 12 |

Die Zahlen in den Abschnitten „Version 2 … 7“ weiter unten beschreiben den Stand der jeweiligen Version.

**Quelle der Regeln:** Cliff Tan, *Feng Shui Modern*, Illustrationen von Dura Lee, Bloomsbury 2022 (ISBN 978-1-5266-3999-8). Die Regeln sind sinngemäß und in
eigenen Worten zusammengefasst, nicht wörtlich übernommen.

## 🚀 Neu hier? So läuft die App bei dir

**In der Cloud, ohne Installation:**
[![App in Colab öffnen](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/kngo-star/FengshuiML2/blob/main/app_colab.ipynb)
→ Zelle starten, am Ende den `gradio.live`-Link anklicken. Braucht nur ein Google-Konto.

**Auf dem eigenen Computer** (Python 3.10 oder neuer, Git, etwa 5 GB frei):

```
git clone https://github.com/kngo-star/FengshuiML2.git
cd FengshuiML2
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Beim ersten Foto lädt die App ihre KI-Modelle selbst herunter (rund 2 GB), danach geht es schneller. Testfotos und
Datensätze (SUN RGB-D, 3D-FRONT …) braucht man **nicht** – sie dienen nur zum Nachmessen der Genauigkeit.
Fehlt ein Modell, steht das in der App als ⚠️-Warnung unter dem Foto.

**Dauert das Prüfen zu lange?** Ohne Grafikkarte (NVIDIA oder Apple-Chip) schaltet die App von selbst in den
**⚡ Schnell-Modus**: Foto auf 1280 Pixel verkleinert, Möbelerkennung in 2 statt 4 Läufen, kein zweiter Durchgang auf
einer „aufgeräumten“ Kopie. Ein Foto braucht dann etwa 1–3 Minuten statt 10. Mit Grafikkarte rechnet sie **🎯 genau**.
Selbst wählen: vor dem Start `FENGSHUI_TEMPO=genau` oder `=schnell` setzen (PyCharm: *Run → Edit Configurations →
Environment variables*; Windows-Konsole: `set FENGSHUI_TEMPO=genau`). Wohin die Zeit geht, steht nach jedem Foto im
Terminal (`⏱ Foto ausgewertet in …`) und in der App unter „🔎 Diagnose“. Am schnellsten und genau zugleich: die App in
Colab mit kostenloser Grafikkarte (Link oben). Code: `fengshui/tempo.py`.

## ▶ Am einfachsten: nur ein Foto reinlegen (`start.py`)

1. In PyCharm: Rechtsklick auf **`start.py`** → **Run 'start'** (einmal starten, läuft dann weiter).
2. Der Ordner **`fotos_rein`** öffnet sich – Foto(s) deines Zimmers hineinziehen (`.jpg`, `.png`, iPhone-`.heic`).
3. Fertig: In **`fotos_raus`** erscheinen pro Foto `…_korrigiert.jpg`, `…_aenderungen.jpg`,
   `…_vorher_nachher.png` (öffnet sich automatisch) und `…_bericht.txt`.

Der Raumtyp (Schlafzimmer, Wohnzimmer, Büro, Küche, Bad …) wird **automatisch erkannt**.
Fotos bleiben auf deinem Computer – `fotos_rein/` und `fotos_raus/` werden nicht zu GitHub hochgeladen.

## 🌿 Web-Oberfläche (`app.py`) – am einfachsten

Rechtsklick auf **`app.py` → Run 'app'**. Im Browser öffnet sich eine Seite (http://127.0.0.1:7860) mit zwei Tabs. Jeder
Tab hat dieselben drei Bereiche: **1 · Foto und wichtigste Angaben** (Raumtyp, Tür, Bettmaß, bekannte Raummaße), **2 · Grundriss
und 3D** (heute ↔ Vorschlag) und **3 · Auswertung** (Score, Bewohner-Check in cm, Schritte, was übrig bleibt und warum). Alles
Seltene steckt unter „Erweiterte Einstellungen“.

- **🛋 Leeres Zimmer einrichten:** Foto hochladen, Raumtyp, Stil und Budget wählen, klicken → Vorher/Nachher,
  Grundriss und Einkaufsliste mit Shop-Links. Ohne Foto: „Demo-Zimmer ausprobieren“.
- **🪄 Zimmer verbessern:** Foto eines eingerichteten Zimmers → Score, korrigiertes Foto, ausführliche Analyse.
- **Schnell ändern:** Die KI-Bilderkennung läuft **einmal je Foto** und wird gemerkt (nach Bildinhalt, die letzten 4 Fotos). Wer
  danach Tür, Raumtyp, Bett- oder Raummaß ändert, rechnet nur Vermessung und Anordnung neu; die Statuszeile sagt, was gerade gilt.
  Grundriss, 3D und Auswertung erscheinen zuerst, das bearbeitete Foto kommt danach. Code: `foto3d._KI`, `app.verbessern_ui`.
- **🚪 Tür antippen** (in beiden Tabs): Nach dem Hochladen erscheint unter dem Foto ein Grundriss. Tippe
  **im Foto auf die Tür** oder **im Grundriss auf die Wand** – auch die Wand hinter dir, die das Foto nicht zeigt
  (die meisten Fotos werden von der Tür aus gemacht, dann sieht kein Modell die Tür). Oder ein Klick auf
  „Ich stand beim Foto in der Tür“. Die grüne Tür im Grundriss zeigt, was ankommt; ohne Tipp wird sie aus dem
  Foto geschätzt. Code: `fengshui/tuer_tippen.py` (Foto: Strahl von der Kamera durch den Pixel → erste Wand;
  Grundriss: nächste Wand). Die Vermessung fürs Antippen wird für die Analyse wiederverwendet – kein Extra-Warten.
- **✏️ Grundriss korrigieren** (gleiche Stelle, Auswahl über dem Grundriss): Das Foto zeigt nicht alles – ein
  Schrank, von dem nur ein Streifen am Bildrand zu sehen ist, sieht für jedes Modell wie Wand aus; bei einem Bett
  unter der Decke ist die Drehung geraten.
  *✋ Möbel drehen / verschieben:* Möbel im Grundriss oder Foto antippen → ↺ / ↻ um 90°, freie Stelle antippen =
  dorthin, 🗑 entfernen (falsch erkannt). Der Pfeil zeigt die Blickrichtung (Bett: Fußende), die dunkle Kante
  Kopfteil/Lehne. *➕ Fehlendes Möbel einzeichnen:* Art wählen, zwei gegenüberliegende Ecken antippen – nahe einer
  Wand rückt es an die Wand, die Front zeigt in den Raum; Schränke gelten als fest. Liegt ein erkanntes Möbel
  derselben Art zum größten Teil darin (der Schrank-Streifen am Bildrand), wird es ersetzt – sonst stünden zwei
  Schränke übereinander. Ist das Eingezeichnete viel tiefer als üblich, kommt ein Hinweis.
  *↩ Schritt zurück* nimmt den letzten Tipp zurück (auch Tür und halbe Ecke, die Zahl zeigt, wie viele es gibt),
  *⟲ Alle Korrekturen zurück* stellt alle Möbel wie erkannt hin (die Tür bleibt) und lässt sich ebenfalls
  zurücknehmen. Unter dem Grundriss stehen eine Legende und „ℹ️ So funktioniert der Grundriss“. Änderungen in der
  Liste „Erkannte Möbel prüfen“ (z. B. *weg*) zeigt der Grundriss sofort; die Korrekturen hängen an der Erkennung im Foto, nicht am
  Namen, und bleiben deshalb auch dran, wenn aus dem „Couchtisch“ ein „Nachttisch“ wird. Die Korrektur fließt in
  Score, Vorschlag und 3D-Ansicht ein. Code: `fengshui/grundriss_korrektur.py`, Tests ohne Server:
  `tests/test_grundriss_schritte.py` (mit `tests/gradio_ersatz.py`).
- **📐 Grundriss im Ergebnis:** „Heute“ und „Vorschlag“ als zwei Bilder nebeneinander, gleich groß und im selben Maßstab
  (auf schmalen Bildschirmen untereinander), die Legende darunter, die 3D-Ansicht darunter in voller Breite. Zum Herunterladen
  gibt es weiter beide in einem Bild (`…_grundriss.png`). Code: `zeichne_paar` in `fengshui/visualisierung.py`.
- **🧊 3D-Ansicht zum Drehen** (in beiden Tabs): der Raum mit allen Möbeln, oben rechts zwischen
  *heute* und *Vorschlag* (bzw. *leer* und *eingerichtet*) umschalten – die Möbel gleiten an ihren neuen Platz.
  Ansichten „Wie im Foto“, „Von oben“, „Vom Eingang“; Klick auf einen Schritt der Liste zeigt das Möbel mit
  altem Platz und Pfeil. Als Datei `…_3d.html` unter „Herunterladen“: Doppelklick öffnet sie in jedem Browser,
  man kann sie verschicken (lädt beim Öffnen three.js aus dem Internet). Code: `fengshui/viewer3d.py`.

Ergebnisse liegen auch in `ausgabe/app/<Datum-Uhrzeit>/` (mit Kopien deiner Fotos). Beim Start der App werden
Ordner gelöscht, die älter als 7 Tage sind (`AUFBEWAHREN_TAGE` in `app.py`). Mit `TEILEN = True` oben in `app.py` gibt es einen
öffentlichen Link (72 h gültig), z. B. für die Präsentation – gerechnet wird dann trotzdem auf deinem Computer.
⚠ Jeder, der den Link kennt, kann Fotos hochladen und Rechenzeit auf deinem Computer nutzen. Nach der Präsentation
wieder `TEILEN = False` setzen und die App neu starten.
Benötigt `pip install "gradio>=6"` (steht in `requirements.txt`).

## 🛋 Leeres Zimmer einrichten + Einkaufsliste (`zimmer_einrichten.py`)

**Foto eines leeren Raums rein → eingerichtetes Zimmer mit Möbeln und Deko raus, dazu eine Einkaufsliste
mit Shop-Links.**

![Beispiel: nachgebautes leeres Zimmer, als Wohnzimmer eingerichtet](beispiele/einrichten_demo.jpg)

1. Foto als `leeres_zimmer.jpg` in den Projektordner legen (oder gar kein Foto: dann läuft ein Demo-Zimmer).
2. In `zimmer_einrichten.py` oben `RAUMTYP`, `STIL` und `BUDGET` wählen → Rechtsklick → **Run**.
3. In `ausgabe/` erscheinen `…_eingerichtet.jpg`, `…_eingerichtet_nummern.jpg`, `…_grundriss.png`,
   `…_uebersicht.png` und **`…_einkaufsliste.html`** (öffnet sich automatisch).

Auch `start.py` kann das: Liegt in `fotos_rein` ein Foto **ohne Möbel**, wird der Raum eingerichtet
(Raumtyp aus dem Dateinamen, z. B. `wohnzimmer_leer.jpg`, sonst `LEERES_ZIMMER_WIRD`).

**So funktioniert es** (`fengshui/einrichten.py`):

| Schritt | Was passiert | Datei |
|---|---|---|
| 1 Vermessen | Raumgröße, Tür, Fenster und Kamera aus dem Foto | `foto3d.py` |
| 2 Auswählen | Grundplan je Raumtyp und Raumgröße, ergänzt durch die Einrichtungsregeln (Beistelltisch, Bank am Fußende, Licht in drei Ecken, Pflanzengruppe am Fenster …) – jede Wahl folgt einer Buchregel | `einrichten.py`, `einrichtungsregeln.py`, `regelplan.py`, `produkte.json` |
| 3 Platzieren | Der Optimierer stellt alles mit der Regelbasis; passt etwas nicht, fällt das Unwichtigste weg | `optimierer.py`, `regeln.py` |
| 4 Zeichnen | Möbel als 3D-Modelle in echten Maßen perspektivisch ins Foto (z-Buffer, Schatten, Lampenschein) | `render3d.py` |
| 5 Einkaufen | Nummerierte Einkaufsliste: Produkt, Maße, Buchregel, Begründung, Richtpreis, Shop-Link | `katalog.py`, `affiliate.json` |

**Beispiele für Auswahlregeln aus dem Buch:** gepolstertes Kopfteil und niedriges Bett (SZ-13, SZ-15), zwei gleiche,
runde Nachttische (SZ-45, SZ-26), im Schlafzimmer keine Pflanzen, Spiegel oder Bildschirme (SZ-12, SZ-32, SZ-03),
runder Couch- und Esstisch (WZ-14, EZ-12), gerade Stuhlzahl (EZ-16), Hängeleuchte nur über dem Tisch (LI-08),
mehrere niedrige Lichtquellen mit 2700 K (LI-04, LI-02), alle fünf Elemente im Raum (GL-03).

**Geld verdienen (Affiliate):** In `affiliate.json` stehen die Shops (IKEA, Galaxus, Amazon). Solange dort keine
Partner-Kennung eingetragen ist, sind es normale Links. Mit Kennung (z. B. Amazon `tag`) oder der Deeplink-Vorlage
eines Affiliate-Netzwerks werden daraus Partner-Links, und die Einkaufsliste kennzeichnet sie automatisch als
**Werbelink**. In `produkte.json` kannst du bei jedem Eintrag unter `link` ein bestimmtes Produkt verlinken.

**Ehrliche Grenzen:**
- Das Bild ist eine maßstabsgetreue **3D-Skizze im Foto**, kein Foto-Realismus. `KI_BILD = True` versucht zusätzlich
  ein realistischeres Bild mit generativer KI (`fengshui/realistisch.py`, braucht GPU, **experimentell und nicht
  automatisch getestet**).
- Ohne eigenes Produkt unter `link` führen die Links zur **Shop-Suche** nach einem passenden Produkt-Typ.
  Die Preise sind **geschätzte Richtpreise**, keine Live-Preise.
- Getestet ist die Funktion an **12 nachgebauten** leeren Zimmern (`fengshui/szenarien.py`) und an einem echten Foto.
  Bei echten Fotos gelten die Grenzen der Vermessung (±10–20 cm).

**Mit Absicht statt Zufall (Dez. 2026):**
- **Plan wie ein Innenarchitekt** (`optimierer.planen`): Bett zuerst an den besten Platz (15-cm-Raster an allen
  Wänden), dann der Rest – gleiches Foto ergibt immer dasselbe Ergebnis. In der App steht unter „Warum so?“,
  warum das Bett genau dort steht.
- **Wo ist die Tür?** Zeigt das Foto keine Tür sicher, **fragt die App nach** (Wand aus Sicht des Fotos + nah /
  Mitte / weit). In der Konsole: `python zimmer_einrichten.py foto.jpg --tuer frage`.
- **Menschenverstand aus dem Foto:** Pfosten, Vorsprünge, Kamin usw. erkennt `Vermessung.hindernis_raster`; dort
  und hinter Wänden (`steckt_in_wand`) steht kein Möbel. Was im Foto näher ist, verdeckt die Möbel im Bild.
- **Szenario-Prüfung:** `python szenarien_pruefen.py` richtet 12 verschiedene Zimmer ein (klein/groß, Balkon,
  Pfosten, Kamin, Tür nicht erkannt …) und prüft: machbar, im echten Raum, nicht im Hindernis, nichts vor der
  echten Tür, richtige Verdeckung im Bild. Bilder in `ausgabe/szenarien/`.

## In Google Colab nutzen (ohne Installation)

Oben auf **Open in Colab** klicken und die Zellen von oben nach unten ausführen.
Das Notebook holt den Code automatisch aus diesem Repo (`QUELLE = "github"`).

## Installation in PyCharm

1. In PyCharm **File → New → Project from Version Control** → URL `https://github.com/kngo-star/FengshuiML2.git`
   (oder das Repo als ZIP herunterladen, entpacken und mit **File → Open** öffnen).
2. Python-Interpreter einrichten (Python ≥ 3.10): **Settings → Project → Python Interpreter**.
3. Im PyCharm-Terminal: `pip install -r requirements.txt`.
   - Für Grundriss, Optimierer und Tests reichen `matplotlib`, `numpy` und `pytest`:
     `pip install matplotlib numpy pytest`
   - Alles andere (scikit-learn, ultralytics, torch, transformers, gradio …) braucht man nur für
     Gradient Boosting, Foto-Funktionen und die Web-Oberfläche. Das ist ein großer Download (mehrere GB).
4. Prüfen, ob alles läuft: Rechtsklick auf `tests_ausfuehren.py` → **Run** (alle Tests, etwa 10 Minuten).

## Benutzung

| Schritt | Datei | Was passiert |
|---|---|---|
| 1 | `mein_zimmer.py` | Maße, Türen, Fenster, Balken, Dachschräge, Möbel und dein Profil eintragen |
| 2 | `main.py` → Run | Optimierer sucht die besten Anordnungen, druckt Bewertung und Hinweise, speichert Grundrisse in `ausgabe/` |
| 3 | `lernen.py` → Run | du bewertest Vorschläge mit 0–10; die Noten **prüfen** die Regelbasis (Rangkorrelation) und zeigen, wo eine Regel fehlt (`meine_bewertungen.json`) |
| 4 | `main.py` erneut | die Regeln bleiben gleich (`GEWICHTE_ANPASSEN = False`, siehe Version 7); nur für Experimente lassen sich Gewichte aus den Noten lernen |
| 🪄 | `foto_korrigieren.py` → Run | **Foto rein → dasselbe Foto mit korrigierten Möbeln raus** (nur Problem-Möbel werden minimal verschoben) |
| ✨ | `zimmer_aus_foto.py` → Run | **Zimmer aus einem Foto vermessen** – keine Meter eintippen: Raummaße, Tür/Fenster, Möbelpositionen → Bewertung + Optimierung |
| 📷 | `foto_empfehlung.py` → Run | **Foto deines Zimmers** → YOLO erkennt Möbel → Feng-Shui-Empfehlungen + Möbelliste für den Optimierer |
| 🌿 | `app.py` → Run | **Web-Oberfläche im Browser**: Foto hochladen, klicken – leeres Zimmer einrichten oder Zimmer verbessern |
| 🛋 | `zimmer_einrichten.py` → Run | **Leeres Zimmer → eingerichtetes Foto + Einkaufsliste mit Shop-Links** (Möbel und Deko nach der Regelbasis) |
| ⚖ | `regelkonflikte.py` → Run | Welche Buchregeln blockieren sich in deinem Zimmer, welche scheitern am Raum? + Obergrenze für den Score |
| 🆚 | `paarvergleich.py` | Studie „Welches Zimmer gefällt dir besser?“: Bogen erstellen, Antworten sammeln, mit Bradley-Terry auswerten |
| ⬆ | `push.py` → Run | Änderungen mit GitHub synchronisieren: holt erst die Änderungen deines Teams, dann Commit + Push |
| – | `regeln_exportieren.py` | schreibt die gesamte Regelbasis als `regelbasis.md` / `regelbasis.json` |

Deine **aktuelle** Einrichtung bewerten: in `mein_zimmer.py` bei den Möbeln `x`, `y`, `rot` angeben –
`main.py` bewertet sie dann zuerst. Möbel, die nicht bewegt werden dürfen: `fest=True`.

## Koordinaten

```
(0,tiefe) ┌──── oben ────┐
          links        rechts      rot = Blickrichtung / Vorderseite:
(0,0)     └──── unten ───┘ (breite,0)   0=oben  90=rechts  180=unten  270=links
```
Bett: Vorderseite = Fußende, `tiefe` = Bettlänge. Schreibtisch: Richtung, in die du beim Sitzen schaust.
Nachttische/Couchtisch/Bank hängen mit `gehoert_zu` + `seite` am Hauptmöbel und wandern mit.

## Aufbau

```
fengshui/
  modell.py        Raum, Oeffnung, Balken, Schraege, Moebel, Bewohner, Layout
  geometrie.py     Abstände, Sichtwinkel, Türflucht, Chi-Bahnen, Laufkarte (wo kommt man mit 60 cm Breite hin?)
  regeln.py        REGELBASIS: 90 prüfbare Regeln (hart / alltag / kommando / chi / zonen / stil)
  wissen.py        Wissensbasis: 5 Elemente + Zyklen, Himmelsrichtungen, Raumprofile, Licht (Kelvin),
                   Pflanzen, Spiegel, Stauraum, Symbol-Objekte, Möbelformen
  ausstattung.py   Check für Farben, Licht, Bett, Pflanzen, Ordnung (aus dem PROFIL-Dict)
  bewertung.py     Score 0–100 + Bericht
  optimierer.py    Plan (Strahlsuche über alle sinnvollen Plätze) + Simulated Annealing, verschiedene Varianten
  alltag.py        Simulierter Bewohner: Wege, Platz zum Benutzen, Sitzrichtung, Bodenfläche in cm; Kompromisse begründen
  kurzbericht.py   Auswertung in der App: Zahlen, Schritte, gemessen / geschätzt / vorgeschlagen
  ml.py            Noten ↔ Regeln vergleichen (Rangkorrelation); optional (GEWICHTE_ANPASSEN, standardmäßig aus)
                   lernt eine nicht-negative Ridge-Regression Regelgewichte; exportiere_datensatz() erzeugt CSV-Daten
  visualisierung.py Grundriss mit Türaufschlag, Chi-Bahnen (orange), Balken, Personenpunkt (grün)
  einrichten.py    Leeres Zimmer einrichten: Auswahl nach Buchregeln → Optimierer → Bild → Einkaufsliste
  katalog.py       Produktkatalog (produkte.json), Shop-/Affiliate-Links (affiliate.json), Einkaufsliste als HTML
  render3d.py      Möbel als 3D-Modelle perspektivisch ins Foto zeichnen (z-Buffer, Schatten, Lampenschein)
  demo_zimmer.py   nachgebautes leeres Zimmer (Bild + Tiefenkarte) zum Ausprobieren und Testen ohne KI-Modelle
  realistisch.py   optional/experimentell: KI-Bild mit Stable Diffusion + ControlNet (Tiefe)
```

## Wie die Regelbasis rechnet

Jede Regel liefert Strafen 0…1. Harte Regeln (Überlappung, Tür geht auf, 60-cm-Laufwege, Stuhlplatz …)
müssen erfüllt sein. Danach kommen die **Alltagsregeln** (Kategorie `alltag`, siehe „Simulierter Bewohner“): Sie gehen dem Buch vor,
zählen aber nicht in den Score. Weiche Regeln werden gewichtet: `Score = 100 / (1 + Σ Gewicht·Strafe / 5)`.
Eine eigene Regel ergänzt du so:

```python
@regel("X01", "Mein Titel", "Beschreibung", "Quelle", "stil", 1.0, raumtypen={"schlafzimmer"})
def _x01(layout):
    return [Befund(0.5, "Text", "Möbelname")]  # leere Liste = Regel erfüllt
```

## Wichtigste Regeln (Auszug)

- **Kommandoposition:** feste Wand im Rücken, Tür im Blick, nicht in Linie mit der Tür, kein Fenster im Rücken
- **Bett:** Füße nie zur Tür, nicht an der Türwand, nicht unter Balken/Schräge, beidseitig zugänglich (Paare),
  keine Spiegel/Regale/schweren Bilder in Bettnähe, quer im langen Raum, weg von Pflanzen
- **Schreibtisch:** Fenster seitlich, Rücken nie zur Tür, nicht direkt an der Tür, im Zimmer näher zur Tür als das Bett
- **Chi:** Bett/Sofa/Schreibtisch nicht in der Bahn Tür↔Fenster; keine spitzen Möbelecken auf dich gerichtet
- **Stil:** untere Drittel = Stauraum, keine hohen offenen Regale, Fenster nicht zustellen, Sitzkreis im Wohnzimmer

Das Buch betont selbst: Fühlt sich eine Regel falsch an, folge deinem Gefühl – genau dafür ist `lernen.py` da.

## Foto-Analyse mit YOLO (`foto_empfehlung.py`)

1. Foto als `mein_zimmer.jpg` in den Projektordner legen (oder Pfad oben in `FOTO` eintragen), `RAUMTYP` setzen.
2. Run. Beim ersten Start lädt ultralytics das Modell (YOLOE, ~30 MB + Text-Encoder) automatisch.
3. Ergebnis: Hinweise in der Konsole, `ausgabe/foto_erkennung.jpg` (Boxen), `ausgabe/erkennungen.json`
   und eine fertige `Moebel(...)`-Liste zum Kopieren in `mein_zimmer.py`.
4. Mit `OPTIMIEREN = True` (bzw. `--optimieren`) wird die erkannte Möbelliste direkt mit den Raummaßen aus
   `mein_zimmer.py` optimiert.

Modell: Standard ist **YOLOE** mit Text-Prompts (erkennt auch Schrank, Spiegel, Fenster, Tür, Nachttisch, Wandregal).
Alternativen: `yolov8s-world.pt` (YOLO-World) oder `yolo11n.pt` (nur 80 COCO-Klassen – kein Schrank/Spiegel/Fenster).
Eigene Begriffe ergänzt du in `fengshui/foto.py` → `WORLD_KLASSEN`.

Foto-Regeln F01–F19: Elektronik im Schlafzimmer, Spiegel am Bett, Regal/Bild/Leuchte über dem Bett,
Fenster hinter dem Bett, Tür in Bettlinie, Pflanzen (Bett/Licht/Kaktus), Unordnung & untere-Drittel-Regel,
Uhr, Aquarium, Schreibtisch vor dem Fenster, Nachttisch-Paar, hohe offene Regale, Anzahl Lampen,
mehrere Schränke, Sitzkreis/Couchtisch/TV im Wohnzimmer, gerade Stuhlanzahl.

**Grenzen:** Ein Foto ist 2D – Abstände, Blickwinkel zur Tür und die Chi-Bahn lassen sich nur schätzen.
Die Hinweise sind deshalb als „bitte prüfen" formuliert; die genaue Prüfung macht der Grundriss-Teil.
Tipp: Aus der Tür heraus mit Weitwinkel fotografieren, Raum hell. Mehrere Fotos (je eine Wand) liefern mehr.

## ✨ Zimmer aus einem Foto vermessen (`zimmer_aus_foto.py`, Colab-Schritt 3A)

Keine Meter-Eingabe nötig: **YOLOE** findet Möbel, Türen und Fenster (mit Umrissmasken),
**Depth Anything V2 – Metric Indoor** schätzt für jedes Pixel die Entfernung in Metern.
`fengshui/foto3d.py` macht daraus:

1. 3D-Punktwolke (Brennweite aus den EXIF-Daten des Fotos)
2. Boden per RANSAC → Kamerahöhe und Höhen aller Punkte
3. Wände: Ausrichtung + Wandlinien → **Raumbreite und -tiefe**
4. Möbel: Grundfläche, Höhe, Wand im Rücken; Türen/Fenster mit Position, Breite, Brüstung
5. Maßstab-Check über die Türhöhe (2,0 m); optional eine bekannte Länge angeben (`--breite 3.6`)
6. Ergebnis wird als `mein_zimmer.py` geschrieben → `main.py` bewertet deine **jetzige** Einrichtung und optimiert

**Foto-Tipps:** aus einer Zimmerecke diagonal in die gegenüberliegende Ecke, Weitwinkel (0,5×),
Brusthöhe, Handy gerade, Raum hell, Boden + mindestens zwei Wände sichtbar.

**Genauigkeit:** im Test an einem gerenderten Zimmer (3,60 × 4,20 m) lagen Raummaße und Möbel
bei ±5–10 cm; mit echten Fotos ist ±10–20 cm realistisch. Wände hinter der Kamera werden geschätzt,
verdeckte Möbelrückseiten mit Standardmaßen ergänzt – Ergebnis kurz prüfen und bei Bedarf korrigieren.

### 🚪 Türen: YOLOE + SegFormer (Dez. 2026)

YOLOE übersieht helle Türen in hellen Wänden (Stockfoto „white“: Tür an der linken Wand). SegFormer (ADE20K,
`fengshui/segment.py`) markiert sie meist. Jede SegFormer-Türfläche wird eingeordnet:

| Fall | Erkennung | Ergebnis |
|---|---|---|
| grenzt an Fensterglas | Balkon-/Erkertür | zählt zum Fenster (wie bisher) |
| kleiner als 22 % der Bildhöhe oder nicht hochkant | Bild, Rauschen | verworfen |
| ringsum Schrank (ADE20K) oder auf einem YOLOE-Schrank | Schranktür | verworfen |
| YOLOE hat sie schon | – | nicht doppelt |
| sonst | **Zimmertür** | übernommen, dann in Metern geprüft ↓ |

In Metern (`vermesse`): steht auf dem Boden (Unterkante ≤ 0,3 m), Oberkante 1,75–2,7 m, Breite 0,45–1,9 m.
Unter 1,5 m hoch → wie bisher Kniestock-Klappe. Was der Bildrand abschneidet, wird nicht geprüft.
SegFormer-Türen bestimmen nur die **Lage**, nicht den Maßstab (den kalibrieren weiter nur YOLOE-Türen).

**An allen Fotos prüfen:** `python tueren_pruefen.py fotos/` → je Foto ein Prüfbild (blau = YOLOE,
grün = SegFormer im Grundriss, orange/rot = verworfen mit Grund, türkis = Glastür, lila = Klappe), dazu
`uebersicht.jpg` und `tueren_pruefung.csv` (vorher nur YOLOE ↔ jetzt) in `ausgabe/tuer_pruefung/`.

## 🪄 Dasselbe Foto mit korrigierten Möbeln (`foto_korrigieren.py`, Colab-Schritt 3B)

1. Foto vermessen (siehe oben) → Raum, Möbel, Masken, Kamera
2. **Minimal-Korrektur** (`optimierer.korrigiere`): Start bei deiner jetzigen Einrichtung; jedes Möbel wird
   systematisch an jeder Wand/Position getestet, dann Feinschliff per Simulated Annealing. Verschieben kostet
   Punkte pro Meter, Drehen kostet extra → nur Möbel mit echten Problemen werden bewegt.
3. **Foto bearbeiten** (`fengshui/foto_korrektur.py`): Möbel ausschneiden, Lücke mit **LaMa** füllen,
   Ausschnitt perspektivisch skaliert an die neue Bodenposition setzen, Verdeckungen nachbilden.
4. Ausgabe: `foto_korrigiert.jpg`, `foto_aenderungen.jpg` (rot = jetzt, grün = neu, Pfeile, Nummern),
   `foto_vorher_nachher.png` mit Begründung je Änderung.

5. `foto_3d.html`: drehbare 3D-Ansicht heute ↔ Vorschlag (siehe Web-Oberfläche).

**Grenzen:** Das verschobene Möbel behält die Ansicht aus dem Originalfoto (bei großen Wegen sieht man die
Perspektive). Gedrehte Möbel werden nur als 3D-Umriss gezeigt. Vom Bildrand abgeschnittene Möbel werden im Foto
nur als Umriss angedeutet – vollständig zu sehen sind sie im Grundriss und in der 3D-Ansicht.

## Neue Regeln (Version 2)
Licht (L01–L03), Esszimmer (E01–E06), geteiltes Schlafzimmer (G01–G03), Studio-Schichten (ST1),
**Küche** (KU1–KU4, Raumtyp `kueche`) und **Bad** (BA1–BA5, Raumtyp `bad`) – insgesamt jetzt 59 Regeln.
Neue Möbeltypen: `stuhl` (mit `gehoert_zu="Esstisch"` automatisch um den Tisch verteilt), `stehleuchte`,
`tischleuchte`, `pendelleuchte`, `herd`, `spuele`, `kuehlschrank`, `wc`, `badewanne`, `dusche`,
`waschbecken`, `etagenbett`.

## Ausführliche Analyse mit Begründung (Version 3)
Jedes Ergebnis enthält jetzt (`…_bericht.txt` und Vorher/Nachher-Grafik):
- **Was nicht gut ist – und warum**: jede Regel mit der Begründung aus dem Buch (Kommandoposition, Chi,
  Sha-Chi durch spitze Ecken, Spiegel wie Türen …) und **Abhilfe**, falls du nicht umstellen kannst
  (`fengshui/erklaerungen.py`).
- **Was schon gut ist** und **was sich nicht prüfen ließ** (z. B. keine Tür im Foto).
- **Grundriss von oben**: alt (rot gestrichelt) → neu, mit Kamerastandort.
- Neue Positionen nur im **sichtbaren** Teil des Raums (hinter der Kamera könnten Möbel oder Türen sein).
- Gedrehte Möbel: alte Stelle wird entfernt, neue Stelle als grüne 3D-Box „hierhin (gedreht)“.
- Runde Tische werden an ihrer Form erkannt (keine falschen „spitzen Ecken“).

## 📖 Regelbasis aus dem Buch (Version 4) – `fengshui/buchregeln.py`

Das ganze Buch ist jetzt als **Wissensbasis aus WENN-DANN-Regeln** erfasst (322 Regeln, alle Kapitel:
Grundlagen, Anwendung, Wohnung wählen, Eingang, Wohnzimmer, Esszimmer, Küche, Büro, Schlafzimmer, Bad,
gemeinsame Räume, Eindruck, Ordnung, Licht, Farben, Kunst & Objekte, Spiegel & Kristalle, Wasser, Pflanzen,
Garten & Balkon). Jede Regel hat:

| Feld | Bedeutung |
|---|---|
| `wenn` / `dann` | Situation → Empfehlung |
| `warum` / `abhilfe` | Begründung aus dem Buch / was tun, wenn man nicht umstellen kann |
| `prio` | 1 wichtig · 2 mittel · 3 klein |
| `raeume`, `objekte` | wofür die Regel gilt |
| `pruefung` | automatische Prüfung: `grundriss:K04` (Geometrie, 77 Prüfungen in `regeln.py`), `foto:F02` (YOLO) |
| `profil` | deklarative Bedingungen auf deinen Angaben, z. B. `("leuchtmittel", "==", "klar")` |

**219 Regeln werden automatisch geprüft** (Grundriss, Foto oder Profil), die übrigen erscheinen als Tipp-Checkliste
im Bericht. Der Bericht zeigt zu jedem Problem die Buchregel (WENN → DANN, Warum, Abhilfe, „Siehe auch“),
was schon gut ist, was sich nicht prüfen ließ und die passenden Tipps für den Raum.

`python regeln_exportieren.py` erzeugt **`regelbasis.md`** (lesbarer Katalog) und **`regelbasis.json`**
(maschinenlesbar – z. B. für ein Sprachmodell oder eigene ML-Experimente).
Neue Regel ergänzen: einen `R(...)`-Eintrag in `buchregeln.py` hinzufügen – fertig.

## ✅ Tests & Evaluation (Version 5)

| Datei | Run in PyCharm | Wofür |
|---|---|---|
| `tests_ausfuehren.py` | Run (ca. 10 min) | **Alle Tests** (damals 24, heute über 700 – Zahl oben in der Tabelle). Findet jede Datei `tests/test_*.py` selbst; mit Argument nur eine Datei (`tests_ausfuehren.py tests/test_regeln.py`) oder ein Stichwort (`-k bett`). Ohne pytest laufen nur die Tests ohne pytest-Hilfen. Inhalt u. a.: Für die wichtigsten Regeln je ein Testzimmer, das laut Buch klar falsch ist, und eines, das klar richtig ist (Bett frei im Raum, Füße zur Tür, Rücken zur Tür, Fenster im Rücken, Spiegel aufs Bett …). Dazu: alle Regeln stürzen nie ab und liefern Strafen 0…1, alle Verweise der Buch-Regelbasis zeigen auf echte Prüfungen, der Optimierer schlägt den Zufall, die Korrektur macht keine Mini-Verschiebungen. |
| `auswertung.py` | Run (2–4 min) | Zahlen und Grafiken für den Bericht im Ordner `auswertung/`: Optimierer vs. Zufall, Minimal-Korrektur vorher/nachher, Simulationsstudie zum Präferenzlernen (virtuelle Testpersonen), Kreuzvalidierung eurer echten Bewertungen. |

**Keine „Gimmick“-Änderungen mehr:** Die Foto-Korrektur (`korrigiere()` in `optimierer.py`) verlangt jetzt
einen Grundpreis pro angefasstem Möbel, nimmt Verschiebungen unter 30 cm zurück (außer sie sind für eine harte Regel
nötig) und behält nur Änderungen, die für sich mindestens 3 Punkte bringen. Jede Änderung nennt die Regel, die sie löst.
Zusätzlich werden komplett neue gute Anordnungen geprüft und davon nur so viel übernommen, wie sich lohnt.
Behoben: Ein Fehler ließ die Korrektur manchmal eine höhere Punktzahl melden, obwohl nichts umgestellt wurde.

**Bewerten (`lernen.py`):** Es kommen nur noch Vorschläge, bei denen mindestens ein großes Möbel ≥ 1 m woanders
steht oder anders gedreht ist – halb gründlich optimiert, halb nur kurz (plausibel, aber mit Schwächen).

## 🗣️ Nutzer-Feedback → neue Regeln (Version 6)

Beim ersten Bewertungsbogen (Runde 1) hat Kevin 7 Vorschläge bewertet und kommentiert. Die Kommentare zeigten
Mängel, die die Regelbasis noch nicht kannte – daraus wurden neue Regeln in `fengshui/regeln.py`:

| Regel | Art | Kommentar aus Runde 1 |
|---|---|---|
| H08 Schränke stehen an der Wand | hart | „Kleiderschrank ist nicht an der Wand“ |
| H09 Spiegel und Bilder nicht verdecken | hart | „Kleiderschrank deckt den Spiegel“ |
| H10 Kein hohes Möbel vor dem Fenster | hart (verschärft S03) | „Kleiderschrank deckt Fenster“ |
| H11 Arbeitsplatz frei benutzbar | hart | „Schrank / Monstera blockiert den Schreibtisch“ |

Die Noten aus Runde 1 werden **nicht** fürs Training benutzt (`daten/runde1_antworten.json`), weil die Vorschläge
diese Mängel hatten. `lernen.py` erzeugt jetzt nur noch Vorschläge, die alle harten Regeln erfüllen: die Hälfte
optimal nach dem aktuellen Modell, die andere Hälfte optimal für einen zufällig veränderten „Geschmack“.
Ein Test (`test_runde1_feedback_wird_erkannt`) prüft, dass jeder kommentierte Mangel jetzt eine Regel verletzt.

## 📐 Grundsatz: Buch + Menschenverstand · 🌳 Gradient Boosting (Version 7)

**Regeln:** Es gelten die Regeln aus dem Buch (77 Prüfungen, jede mit einer Buchregel verknüpft). Regeln mit
**Menschenverstand** (`herkunft="verstand"`, derzeit H08–H11) gibt es nur dort, wo das Buch nichts sagt – nie gegen
das Buch. Darum wurde P01 „Schreibtisch an einer Wand“ wieder entfernt (Geschmack, widerspricht der Kommandoposition).

**Noten:** Bewertungen ändern die Regeln nicht mehr (`GEWICHTE_ANPASSEN = False` in `fengshui/ml.py`). Sie dienen
zum **Prüfen** (Rangkorrelation Regel-Score ↔ Note) und um **Lücken** zu finden (`bewertungen_importieren.py`,
`lernen.py`, Teil 3 in `auswertung.py`). Grund: Die Noten widersprachen sich zwischen Personen (ρ = −0,26) und
teils bei einer Person (Noten vs. Kommentare).

**Gradient Boosting (`surrogat_trainieren.py` → Run, ca. 3 min, braucht scikit-learn):**
Die Regelbasis bewertet 6000 automatisch erzeugte Grundrisse (= Labels ohne Handarbeit). Gradient Boosting lernt,
den Score und „machbar ja/nein“ aus 72 geometrischen Merkmalen vorherzusagen – Vergleich mit Mittelwert, linearer
Regression und Random Forest per **10-facher Kreuzvalidierung**, dazu Lernkurve, Merkmalswichtigkeit und ein
Nutzentest (Vorauswahl aus 2000 Kandidaten). Ergebnis: `auswertung/surrogat_bericht.md`.

| Modell | MAE (Score-Punkte) | R² |
|---|---|---|
| Mittelwert raten | 5,77 | 0,00 |
| Lineare Regression | 3,51 | 0,62 |
| Random Forest | 1,71 | 0,90 |
| **Gradient Boosting** | **1,18** | **0,95** |

## ⚖ Regelkonflikte · 🆚 Paarvergleichs-Studie (Version 8)

**Warum nur ~61 von 100 Punkten?** `regelkonflikte.py` (ca. 2 min) untersucht jede Regel, die im besten Grundriss
noch verletzt ist, mit zwei Experimenten: *allein* (nur diese Regel zählt – ist sie dann erfüllbar?) und
*erzwingen* (zählt 5-fach – welche anderen Regeln werden dafür schlechter?). Ergebnis für `mein_zimmer.py`
(`auswertung/regelkonflikte.md`):

| Ursache | Regeln |
|---|---|
| **Raum** – auch allein nicht erfüllbar | C01 Chi-Bahn Tür ↔ Fenster, C02 Spiegel, L03 Ecken beleuchten |
| **Konflikt** im Buch | K06 Abstand zur Tür und C05 Zonen ↔ K02 Kein Fenster im Rücken (+ C09, C03); K16 Bett zentral ↔ K01, K03, C02 |

Die Obergrenze für dieses Zimmer liegt bei etwa **83 Punkten**; der beste Grundriss (61) erreicht davon 74 %.
Ein Score sollte darum immer relativ zum Bestwert desselben Zimmers gelesen werden (`relativer_score()`).

**Achtung Zufall:** Der Optimierer landet je nach Startwert in verschiedenen Lösungen. Mit der Einstellung aus
`main.py` (6 Neustarts × 3000 Schritte) kamen bei 8 verschiedenen Seeds 53–61 Punkte heraus; einzelne Läufe
streuen von ~36 bis 61. Für wichtige Ergebnisse `NEUSTARTS` erhöhen oder mehrmals laufen lassen.

**Paarvergleich statt Noten:** Die Noten aus Runde 1–2 widersprachen sich. Menschen vergleichen zwei Zimmer viel
zuverlässiger, als sie Noten vergeben. Ablauf:

1. `python paarvergleich.py erstellen runde4` – für Runde 3 schon erledigt: **`ausgabe/runde3_bogen.html`**
   (eine Datei, läuft offline im Browser und auf dem Handy, ca. 5 Minuten: 15 Paare + 2 Wiederholungen
   zur Kontrolle). Einfach per Mail/Chat verschicken.
2. Am Ende zeigt der Bogen einen Code (`PV1|runde3|KN~etwas|3-1,2=5,…`), den die Person zurückschickt.
   `python paarvergleich.py hinzufuegen "<Code>"` speichert ihn in `daten/runde3_paarvergleich.txt`.
3. `python paarvergleich.py auswerten runde3` → `auswertung/paarvergleich_runde3.md` + Grafik:
   - **Bradley-Terry-Modell:** Beliebtheit jedes Zimmers mit 95-%-Intervall (Bootstrap über Personen)
   - **Trefferquote der Regeln:** Wie oft gewinnt das Zimmer mit dem höheren Buch-Score? (50 % = Zufall)
   - Konsistenz (wiederholte Paare) und Einigkeit zwischen Personen
   - **Machine Learning:** logistisches Modell mit Gewichten ≥ 0 – welche Regeln erklären die Entscheidungen?
     Geprüft mit Leave-one-person-out gegen die Buch-Gewichte. Wird nur berichtet; die Regeln bleiben, wie sie sind.

**Wie viele Personen?** `python paarvergleich.py planung`: Stimmen die Regeln in 65 % der Fälle mit dem Gefühl
überein, reichen etwa 10 Personen; bei nur 60 % braucht es 15–20. Weil echte Personen verschieden ticken,
lieber **20 Personen** einplanen. Bitte Kürzel statt Namen verwenden – die Antwortdatei kommt auf GitHub.

## 🛋 Einrichtungsregeln für leere Räume (Version 9)

`fengshui/einrichtungsregeln.py` beantwortet die Frage, **welche** Stücke in einen leeren Raum gehören und **wohin** –
inklusive Deko. 112 WENN-DANN-Regeln aus dem Buch, jede mit Verweis auf die Buchregeln und die Buchseite.

```python
from fengshui.einrichtungsregeln import plane, fakten_aus_raum
plan = plane(fakten_aus_raum(raum, bewohner, angaben={"tv": True, "gaeste": 2}))
print(plan.text())          # alle Stücke mit Menge, Priorität, Ort ("kommando", "ueber:esstisch" …) und Verboten
```

- **Bedingungen** nur aus dem, was ein Raum-Scan eindeutig liefert (Maße, Türen, Fenster, Deckenhöhe, Balken,
  Schräge, erkannte feste Objekte wie Herd/WC/Waschtisch) plus wenige Angaben (Personen, Gäste, TV …).
- **Orte und Verbote** als feste Wörter (`ORTE`, `VERBOTE`), damit der Platzierungs-Code sie direkt umsetzen kann.
- **Objekte** mit englischer Klasse für die Objekterkennung (`cv`) und dem Typ in `produkte.json`
  (`produkt = None` → fehlt noch im Katalog).
- **Weniger ist mehr:** Mehr Fülle kommt über Deko auf Flächen und Wänden; Bodenmöbel sind auf 45 % der
  Fläche begrenzt (Buch: zu viele Möbel = Unordnung). Stücke, die an einem fehlenden Möbel hängen, entfallen.
- Neu auch für **Eingang, Küche und Bad**.
- Lesbar: `einrichtungsregeln.md`; für andere Programme: `einrichtungsregeln.json` (beides von
  `regeln_exportieren.py` erzeugt).

| Raum (Beispiel) | heute (`_plan`) | mit Einrichtungsregeln |
|---|---|---|
| Schlafzimmer 3,6 × 4,0 m | 12 | 15 |
| Wohnzimmer 4,5 × 5,0 m | 16 | 22 |
| Esszimmer 3,6 × 4,0 m | 15 | 19 |
| Büro 3,0 × 3,5 m | 10 | 13 |
| Kinderzimmer 3,0 × 3,5 m | 13 | 17 |
| Studio 4,5 × 6,0 m | 13 | 19 |
| Eingang 1,6 × 4,5 m | – | 16 |
| Küche / Bad | – | 5 / 7 (Deko und Zubehör zu den erkannten Einbauten) |

### Eingebaut in „Leeres Zimmer einrichten“ (Version 10)

`fengshui/regelplan.py` verbindet die Regeln mit `einrichten.py`:

- **Grundplan + Regeln:** Der feste Grundplan (`_plan`, z. B. Bettbreite nach Raumgröße) bleibt die Basis. Jedes Objekt
  aus `plane()` wird einem passenden Stück des Grundplans zugeordnet (dieses bekommt den Ort der Regel, z. B.
  `fensternah`, und wenn nötig ein anderes Produkt, z. B. ein großes Bild); was fehlt, kommt dazu, Verbotenes fällt weg.
- **Orte:** Anker-Wörter (`neben:sofa`, `fussende:bett`, `hinter:sofa`, `auf:schreibtisch` …) werden zu „steht
  neben/vor/hinter/auf“, die übrigen (`fensternah`, `freie_ecke`, `laengswand`, `seitenwand` …) zu weichen Kosten beim
  Platzieren. Die Verbote prüft ohnehin `regeln.py`.
- **Nach dem Platzieren:** Steht das Sofa frei → Konsole dahinter (E-WZ-14); zeigt das Fußende zur Tür → Bank
  (E-SZ-18). Wird nur übernommen, wenn alles machbar bleibt.
- **Gegenprobe:** Sinkt der Feng-Shui-Score mit den Zusatzstücken unter 80, wird einmal ohne sie gerechnet und das
  bessere Ergebnis genommen.
- **Platzmangel:** Zuerst fallen Stücke weg, die Boden brauchen – Bilder und Leuchten auf Tischen bleiben.
- **Fernsehen (H12/H13, Menschenverstand):** Gibt es einen TV, liegt er vom Sofa aus im Blickfeld (hart); Sessel sollen ihn ebenfalls sehen (weich – im guten Buchbeispiel S. 70 schaut der Sessel bewusst zum Sofa).
- **Neu im Katalog:** Beistelltisch, Konsole, Bank, großer Couchtisch, großes und hohes Bild, Wanduhr,
  Schreibtischleuchte, Farn, Vase mit Blumen, Kissen/Plaid, Bilderrahmen, Mobile, Windspiel (Bank und Uhr werden
  auch gezeichnet). Weitere Angaben: `einrichten(..., angaben={"gaeste": 4})`; nur Grundplan: `mit_regeln=False`.

Stücke im Grundriss, nachgebaute leere Räume (Demo):

| Raum | 9,6 m² | 16,7 m² | 24,8 m² |
|---|---|---|---|
| Schlafzimmer | 4 → 9 | 10 → 11 | 10 → 13 |
| Wohnzimmer | 13 → 15 | 13 → 17 | 14 → 19 |
| Esszimmer | 13 → 17 | 12 → 15 | 12 → 15 |
| Büro | 8 → 11 | 10 → 13 | 10 → 13 |
| Kinderzimmer | 10 → 14 | 10 → 14 | 10 → 14 |

Noch nicht im Katalog (werden übersprungen): Wandleuchte, Schuhschrank, Garderobe, Paravent, Tagesbett,
Schminktisch u. a. – siehe Objektliste in `einrichtungsregeln.md`. Eingang, Küche und Bad lassen sich planen
(`plane()`), aber noch nicht über `einrichten()` einrichten.

## 📖 Buchbeispiele als Prüfstand (Version 10)

`fengshui/buchbeispiele.py` baut die GUT/SCHLECHT-Grundrisse aus dem Buch nach (nur Lage und Größe der Möbel,
nicht die Zeichnungen). `buchbeispiele_pruefen.py` prüft, ob die Regelbasis jeden nummerierten Fehler erkennt
→ `auswertung/buchbeispiele.md`. Erstes Paar: **Wohnzimmer S. 69/70** – GUT 82,6, SCHLECHT 33,5 Punkte,
5 von 6 Fehlern erkannt (offen: offene Möbelecken außerhalb des Schlafzimmers).

Dabei gefunden und behoben: C03 maß den Abstand Pflanze ↔ Fenster nur zur Fenstermitte (falsch bei breiten
Glastüren); S06 nahm als Mitte des Sitzkreises einen geschätzten Punkt statt des echten Couchtischs und kannte
„alle Sitze schauen auf den TV“ nicht.



## 🧩 Neue Regel-Engine (`fengshui/engine/`, Dez. 2026)

Modular, datengetrieben, deterministisch – für alle Raumtypen (Schlaf-, Wohn-, Ess-, Kinder-, Gästezimmer, Büro,
Küche, Bad, Studio), für leere und teilmöblierte Räume, Teilansichten und Grundrisse.

| Datei | Inhalt |
|---|---|
| `config/rules.json` | **Regeldefinitionen als Daten**: `id`, `name`, `room_types`, `kind` (`hard`/`soft`), `weight`, `check`, `params`, `legacy` (→ Buchregel-IDs) |
| `config/furniture.json` | Möbelkatalog: Maße, Platzierungsart, Nutzflächen |
| `config/room_programs.json` | Raumprogramm je Raumtyp: Basis (P1) / Ergänzung (P2/P3), Größen nach Fläche, angehängte Stücke |
| `config/defaults.json` | Planer-, Szenario-, Rückfrage- und Vision-Parameter |
| `models.py` | `Room`, `Opening` (door/window/balcony_door), `Furniture` (existing/fixed), `Profile` (Personen, Pflanzen, Stauraum, Arbeitsplatz), `ScanFlags` (`missing_door`, `partial_view`, `unknown_dimensions` …) |
| `checks.py` / `evaluator.py` | Prüffunktionen (keine Zahlen im Code) / Auswertung je Regel: gilt? aktiv? erfüllt? |
| `planner.py` | Prioritäts-Planer: Beam-Search, harte Constraints zuerst, Reparatur (kleinere Variante), Begründungen |
| `uncertainty.py` / `preferences.py` | Rückfragen zum Antippen (Raum + Bewohner) + **3 Szenarien** mit je einem regelkonformen Plan |
| `space.py` | Platz-Analyse: Belegung, Bettanteil, Platzlösungen mit Buchregel |
| `vision.py` / `assistant.py` | Foto → Raumabschnitt, Maße, Tür/Fenster, Flags · Nutzer-Ablauf: 1 Foto → Fragen → Plan oder 3 Bild-Optionen |

**Ausprobieren:** `python einrichtung_planen.py --demo` (Bilder in `ausgabe/engine/`) ·
`python einrichtung_planen.py --foto zimmer.jpg --raumtyp schlafzimmer` · `--grundriss raum.json` (Format: `engine/io.py`)

**Neue Regel:** Eintrag in `rules.json` + Prüffunktion mit `@check("name")` in `checks.py` + Testfall in
`tests/test_engine_regeln.py` (`FAELLE`) – `test_jede_regel_hat_einen_testfall` erzwingt das.

**Engine und App-Regeln:** Die Engine hat eigene Regeln (`rules.json`), die App ihre (`regeln.py`). Wer Engine-Pläne
zeigt, prüft sie mit `engine.adapter.app_pruefung()` nach: harte App-Verstöße repariert der App-Optimierer, ohne neue
harte Engine-Verstöße (z. B. Eingangsbereich frei). Schreibtische stellt die Engine mit Blick zur Wand (erlaubt H16
immer); `tests/test_engine_app_abgleich.py` schlägt an, wenn jemand nur eine Seite ändert. Wie gut beide
zusammenpassen: `python stichproben.py planer` (Dez. 2026: harte App-Verstöße in Engine-Plänen 70 → 3).

**3 Zimmer-Optionen in der App** (Tür unklar / Teilansicht): Sie zeigen das Zimmer, **wie es heute ist** – nur die Tür
an verschiedenen Stellen und die nicht sichtbare Wand verschieden weit weg. Sie richten nichts neu ein; umgestellt wird
erst nach „✨ Zimmer verbessern“, und nur Möbel. (Bis Dez. 2026 richtete die Engine jede Option komplett neu ein – das sah
aus wie drei Zimmer aus anderen Häusern.)

**H16 und die Kommandoposition:** Ein Schreibtisch mit Rücken zur Wand (Stuhl dazwischen, 0,7–1,2 m) und Blick in den
Raum ist erlaubt, wenn er mit einer Seite an einer zweiten Wand steht – in der Ecke. Frei im Raum bleibt er ein harter
Fehler. (`regeln._kommando_in_der_ecke`)

### Wenig Platz, große Betten, Personen & Pflanzen (Dez. 2026)

| Regel | Art | Was sie prüft | Buch |
|---|---|---|---|
| `H-OCCUPANCY` | hart | Möbel belegen höchstens 50 % der Bodenfläche (Schlafräume 55 %, Bad/Küche 60 %) – Teppiche zählen nicht | OR-04, WZ-21, SZ-47, BA-14 |
| `H-BED-SLEEPERS` | hart | Liegefläche ≥ 90 cm (1 Person) bzw. ≥ 140 cm (2 Personen) | SZ-25, SZ-53 |
| `S-BED-PROPORTION` | weich | Bett nimmt ideal ≤ 25 % der Fläche ein, Strafe bis 45 % | SZ-47, SZ-22 |
| `S-SPACE-IN-FRONT` | weich | vor Fußende/Sofa mindestens 60, angenehm 90 cm frei | SZ-22, GL-15 |
| `S-TALL-TO-BACK` | weich | hohe Schränke/Regale weg vom Eingang (≥ 35 % der Raumdiagonale) | SZ-47, EI-17 |
| `S-ENOUGH-SEATS` | weich | Sitzplätze ≥ Personen (nur wenn die Personenzahl bekannt ist) | WZ-03 |

- **Fehlt ein Basis-Möbel (Priorität 1)**, verkleinert der Planer zuerst das größte Stück – auch das fehlende selbst
  (Paar-Bett 160 → 140, Schrank → Schiebetüren). Reicht das nicht, lockert er **benannte** Regeln in fester
  Reihenfolge (`defaults.json → planner.anchor_fallback`: Durchgang 50 cm, Eingang 80 cm, …) und schreibt jede
  Lockerung als „Notlösung“ in den Plan. Ohne Zufall: gleiche Eingabe → gleiches Ergebnis.
- **Platz-Analyse** (`engine/space.py`): Belegung in %, Bettanteil, und konkrete Lösungen mit Ersparnis in m², z. B.
  „Bett 180 (Bestand) → Bett 120×200 reicht für 1 Person (spart 1,26 m²)“. Texte und Schwellen: `defaults.json → space`.
  Erscheint auch in der App unter „Warum so?“, wenn es eng wird oder das Bett den Raum dominiert.
- **Rückfragen zu den Bewohnern** (`engine/preferences.py`): Wie viele schlafen im Bett? Wie viele wohnen/essen hier?
  Pflanzen gewünscht? Wie viel Stauraum? Arbeitsplatz? – blockieren nie; bis zur Antwort gilt ein sicherer Standard,
  der im Bericht steht. `Profile(sleepers=2, occupants=4, wants_plants=True, storage_need="viel", works_from_home=True)`.
- **Tür unklar / Teilansicht:** Die Türfrage bietet „Grundriss / Skizze von oben hochladen“ an; bis dahin 3 Optionen.

**Foto-Modelle:** Standard-Backend `moge2` (MoGe-2), Mehrbild `depth-anything/DA3NESTED-GIANT-LARGE`, Segmentierung
OneFormer (ADE20K). Ohne diese Pakete funktioniert alles außer `measure_photo()`; das alte Depth Anything V2 bleibt als
Backend `da2_metric`. Genauigkeit auf echten Fotos ist noch nicht gemessen – dafür Fotos mit nachgemessenen Maßen sammeln.

## 🚶 Simulierter Bewohner (Dez. 2026)

Ein Vorschlag kann nach dem Buch gut und im Alltag unbrauchbar sein: In einem 2,3 m schmalen WG-Zimmer stellte die App das Bett quer,
27 cm vor das Fenster – mit einem hohen Score. Darum geht jetzt ein Bewohner durch jede geprüfte Anordnung:

| Frage | Grenze | Regel |
|---|---|---|
| Komme ich von der Tür zu Bett, Tisch, Schrank – ans Fenster und direkt vor die Balkontür (kein Hocker, keine Pflanze davor)? | 60 cm breiter Weg | H04, A01 |
| Kann ich den Stuhl zurückschieben, aussteigen, Türen und Schubladen öffnen? | 90 / 60 / 60 cm | H05, H06, A02 |
| Sitze ich mit dem Rücken zur Tür? | Tür vorn oder seitlich | K03 |
| Bleibt der freie Boden eine Fläche? | ≥ 85 % am Stück; steht etwas quer im Raum, 90 cm daneben | A03 |

- **Reihenfolge der Suche:** machbar → Alltag → Score nach dem Buch. Der Score darf deshalb für einen freien Weg sinken; das steht dann dabei.
- **Kompromisse mit Grund:** Bleibt ein Mangel, vergleicht die App mit der besten geprüften Anordnung *ohne* ihn („sonst nur 45 cm
  Durchgang zu …“) oder sagt, dass keine geprüfte Anordnung ihn löst (`alltag.Merker`, `alltag.kompromisse`).
- **Geschätzte Tür:** Ist die Tür nicht im Foto, steht das zuoberst – samt der Zahl der anderen Türstellen, bei denen der Vorschlag
  nicht mehr passt (`alltag.tuer_einfluss`). Eine angenommene Tür rückt weg von Möbeln, die heute davorstehen.

`python alltag_pruefen.py` misst das an 46 festen Zimmern (30 echte Schweizer Grundrisse, 16 schwierige Formen von 2,3 × 3,0 m bis
zum Schlauch), alle zufällig vollgestellt; `alltag_pruefen.py vergleich datei.json` zeigt, wo eine Änderung etwas schlechter macht.

| Vorher → nachher (gleiche Zimmer, gleiche Messung) | 46 feste Zimmer | 45 echte Fotos | 12 leere Zimmer |
|---|---|---|---|
| jeder Weg ≥ 60 cm | 38 → **46** | 31 → **39** | 8 → **12** |
| Fenster erreichbar | 40 → **46** | 33 → **40** | 9 → **12** |
| alle Möbel benutzbar | 30 → **45** | 26 → **39** | 8 → **12** |
| ohne harten Fehler | 44 → **46** | 36 → **38** | 12 → 12 |
| Tische mit dem Rücken zur Tür | 0 von 29 → 0 | 3 von 21 → **1** | 1 von 2 → **0** |
| freier Boden am Stück (Mittel) | 91 → **94 %** | 83 → **89 %** | 88 → **93 %** |
| Score nach dem Buch (Mittel) | 72,2 → 70,9 | 64,7 → 65,1 | 70,4 → 71,0 |
| Rechenzeit fürs Anordnen (2 CPU-Kerne) | 17,5 → **8,7 s** | 12,4 → **7,4 s** | 50 → 46 s |

**Rechenzeit leere Zimmer (Dez. 2026):** `steckt_in_wand` (stünde ein Möbel im Foto in einer Wand oder einem Pfosten?) merkt sich
seine Antworten – die Suche fragt dieselben Plätze tausendfach. Die 12 Szenarien aus `szenarien_pruefen.py`: im Mittel 55 → **27 s**
je Zimmer auf der Prüfmaschine (2 Kerne), Anordnungen, Scores und Ausgabedateien bitgenau gleich.

Die Fotos (SUN RGB-D und eigene) liegen nicht im Repo. Bei 7 (Stand damals; heute bei keinem, siehe „Nur eine Zimmerecke im Bild“) davon bleibt ein harter Fehler: sehr kleine gemessene Räume (meist unter
5 m²), in die die erkannten Möbel nicht passen; eines davon (`sun_l10_004`) ist dabei schlechter als vorher (Sofa vor der Tür).

**Grenzen:** In sehr kleinen Zimmern passt nicht alles – dann steht da, was bleibt. Steht das Bett längs statt quer, sinkt der Score oft
deutlich, weil dann z. B. das Fenster im Rücken liegt. Alle Wege gelten nur so genau wie die Maße aus dem Foto (±10–20 cm).

## 🧩 Nur eine Zimmerecke im Bild (Dez. 2026)

Gesehene Wände misst die App auf etwa 20 cm genau. Wände, die **nicht im Bild** sind, kann kein Foto hergeben: Verglichen mit SUN RGB-D
standen sie im Mittel 2 m zu nah, das Zimmer wirkte viel zu klein und die Möbel passten nicht hinein. Darum gilt jetzt:

- **Was zu sehen ist, zählt:** Eine geschätzte Wand steht nie vor Möbeln oder Wandflächen, die das Foto zeigt.
- **Mindestgröße statt Maß:** Passen die Möbel auch nach gründlicher Suche nicht, rücken nur die unsichtbaren Wände hinaus, bis es gerade
  geht (`raumgroesse.py`). Das steht als „mindestens“ da, und die App fragt nach Breite und Tiefe.
- **Kein erfundener Vorschlag:** Geht es trotzdem nicht, steht „kein brauchbarer Vorschlag möglich“ da, ohne Score und ohne Schritte.
- **Ein Möbel, zwei Erkennungen:** Zwei gleiche Möbel auf demselben Stück Boden werden zusammengefasst; zwei echte Betten bleiben zwei.
- **Hindernisse:** Pfosten und Heizkörper wiegen mehr als jeder Alltags-Mangel, der Fotostandort weniger. Wer heute dort steht, zahlt nichts.
- **Raum ohne Zimmertür:** „nicht bewertbar (Tür fehlt)“ statt 95 Punkte.

| 45 echte Fotos, vorher → nachher | |
|---|---|
| brauchbarer Vorschlag (kein harter Fehler) | 38 → **45** |
| jeder Weg ≥ 60 cm | 39 → **41** |
| alle Möbel benutzbar | 39 → **45** |
| Score im Mittel | 65,1 → **68,2** |
| App fragt nach der Raumgröße | 0 → 18 |

**Grenzen:** Die Mindestgröße ist fast immer kleiner als das echte Zimmer (auf der Testhälfte etwa halb so groß). Nur Breite und Tiefe von Hand
machen es genau. Der Preis ist Zeit: Vermessen und Anordnen dauern je Foto im Mittel 17 statt 12 s (2 CPU-Kerne).

## 📏 Erkennung, Maße und Rückfragen (Dez. 2026)

**Liegt ein Fehler an der KI oder am Code?** Jeder Lauf schreibt ein Protokoll: welche Modelle wirklich liefen, jede
Erkennung mit Sicherheit, was daraus wurde (im Grundriss / verworfen – mit Grund), alle Maße und Widersprüche. In der App
unter „🔎 Diagnose“, als Datei `<foto>_diagnose.txt`, oder:

| Befehl | Was er zeigt |
|---|---|
| `python diagnose_raum.py` | synthetische Räume ohne Foto und ohne KI: rechnet der **Code** richtig? |
| `python diagnose_raum.py foto.jpg` | ein echtes Foto: was hat das **KI-Modell** gesehen, was wurde daraus? |
| `python leere_raeume_pruefen.py` | 200 leere Räume einrichten und unabhängig nachrechnen |

| Modul | Aufgabe |
|---|---|
| `fengshui/moebelmasse.json` / `.py` | reale Möbelmaße (klein / typisch / groß), Matratzengrößen – keine Zahlen im Code |
| `fengshui/ausmessen.py` | Bett und Möbel ausmessen: eine verdeckte Kante ist eine Untergrenze, kein Maß |
| `fengshui/synthetik.py` | Test-Räume mit bekannten Maßen, aus der Sicht einer Kamera gerendert |
| `fengshui/diagnose.py` | Protokoll |
| `fengshui/rueckfragen.py` | Bettgröße/Kopfende, unklare Tür, Teilansicht → 3 eingerichtete Zimmer zum Antippen |
| `fengshui/raumpruefung.py` | Kontrolle fertiger Grundrisse, reine Geometrie ohne den Regelcode |

- **Schränke und kleine Tische:** YOLOE bekommt genauere Begriffe (stool, side table, cabinet …), SegFormer ergänzt Möbel,
  die YOLOE übersieht. Auf 13 Testfotos (6 möblierte mit 28 von Hand markierten Möbeln, 7 leere): 20 → 27 Möbel gefunden,
  0 erfundene.
- **Eng?** Erst wird ein Stück kleiner (`kleiner` in `produkte.json`), dann erst wird etwas weggelassen.
- **Vorhandene Möbel** haben in der Engine einen Status: `fixed` (bleibt), `movable` (darf umziehen), `replaceable` (darf
  durch ein kleineres ersetzt werden).
- **Grenzen:** Maße ±10–20 cm. Ist vom Bett nur eine Ecke im Bild, lässt sich längs/quer nicht entscheiden – dann fragt die
  App. „Pixel pro cm“ aus einem Referenzobjekt (übliche OpenCV-Anleitungen) gilt nur in einer Ebene quer zur Kamera und
  liegt im Zimmer um bis zu ein Drittel daneben.

### 🎬 Härtetest mit BlenderProc, 3D-FRONT und ScanNet

Fotorealistische Zimmer mit exakt bekannten Maßen laufen durch die ganze Kette – einmal mit KI-Tiefe, einmal mit wahrer
Tiefe. So sieht man, ob ein Fehler am Tiefenmodell oder am Code liegt.

```
pip install blenderproc
python blender_pruefen.py szenen 16
blenderproc run blender_rendern.py ausgabe/blender/szenen.json ausgabe/blender
python blender_pruefen.py messen
```

Ergebnis auf 10 Zimmern, an denen nichts eingestellt wurde:

| | KI-Tiefe (so arbeitet die App) | wahre Tiefe |
|---|---|---|
| Möbel gefunden | 25 von 33 | 31 von 33 |
| Raummaß, Fehler Median / größter | 6 % / 27 % | 0 % / 14 % |
| Bett richtig gedreht (von den zugeordneten) | 4 von 5 | 5 von 7 |

**Echte Fotos (SUN RGB-D, `sunrgbd_pruefen.py`):** 60 zufällig gewählte Zimmer, verglichen mit dem Tiefensensor. An 30 wurden
Fehler gesucht, die anderen 30 dienten nur der Endzahl (29 messbar, bei einem war zu wenig Wand zu sehen):

| | vorher | nachher |
|---|---|---|
| typischer Maßfehler | 12 % | 7 % |
| größter Maßfehler | 182 % | 15 % |
| Möbel gefunden | 65 von 81 | 68 von 81 |

Grund: Depth Anything V2 sieht Zimmer zu groß (`TIEFE_EICHUNG`), und war der Boden verdeckt, galt das Bett als Boden.
Die Blender-Zahlen oben stammen von vor dieser Eichung.
**Nachprüfung an 100 neuen Zimmern (16.12.2026):** Maßstab im Mittel ×1,01, typischer Fehler 8 %; ein Foto wurde abgelehnt
(zu wenig Wand sichtbar). Gefundener Fehler: Angeschnittene Sofas kamen an die falsche Wand und wurden zu kurz. Behoben.
**Echte Grundrisse:** 272 Zimmer aus *Swiss Dwellings* v3.0.0 (Archilyse AG, CC BY 4.0, zenodo.org/records/7788422) mit echten
Türen und Fenstern wurden ohne harten Fehler eingerichtet; 30 weitere Beispiele liegen als fester Test in `tests/schweizer_zimmer.json`.
**Erstes ganzes Zimmer mit bemaßtem Grundriss (WhatsApp-Foto ohne Kameradaten):** Fensterwand 4,27 statt 4,10 m, andere Seite
3,75 statt 3,40 m (Wand hinter der Kamera geschätzt), Glasfront 2,41 statt 2,40 m. Mit Depth Anything waren es 7,09 × 4,41 m.
Das Foto ist privat: Liegt es unter `daten/privat/studio.jpg`, prüft `FENGSHUI_ECHTE_FOTOS=1 python -m pytest tests/test_echtes_zimmer.py` nach.

**Tiefe mit MoGe-2 (Microsoft), im Genau-Modus Standard:** Maßstabsfehler 4,9 % statt 8,3 % (54 Fotos, Bildwinkel bekannt). Ohne
Kameradaten (WhatsApp) schätzt es den Bildwinkel auf 3° genau, vorher waren es 13°; auch 0,5×-Weitwinkel wird erkannt. Die
Möbelmaße wurden dadurch im Mittel nicht genauer. Der Code liegt in `fengshui/fremd/moge2` (MIT/Apache). **Die Gewichte (419 MB,
lädt die App selbst) sind nur für nicht kommerzielle Nutzung frei** (CC BY-NC-SA 4.0) – für ein Schulprojekt in Ordnung, sonst
`FENGSHUI_TIEFE=da2` setzen. Ohne Grafikkarte (Schnell-Modus) oder ohne Internet rechnet weiter Depth Anything.

**Weitwinkel (Handy 0,5×):** Das Tiefenmodell kennt das Objektiv nicht und sah solche Zimmer 2,4-mal zu groß. Steht die
Brennweite im Foto (EXIF), rechnet die App das jetzt heraus (`objektiv_faktor`). Deshalb das Originalfoto hochladen:
Messenger löschen diese Angabe. Daten bleiben in `daten/`, nicht im Repo.

**3D-FRONT / ScanNet:** `datensaetze_pruefen.py` liest beide ein (Möbelmaße prüfen, 3D-FRONT-Zimmer rendern). Die Daten
liegen nicht im Projekt: Nutzungsbedingungen selbst akzeptieren, Links stehen in der Datei. Getestet nur mit
nachgebauten Mini-Dateien im Originalformat.

## Lizenzen der Modelle (wichtig vor einem Verkauf)

Für ein Schulprojekt (Lehre/Forschung) ist alles erlaubt. Bevor die App an zahlende Kunden geht, muss das hier gelöst sein:

| Teil | Modell | Lizenz | Für Kunden |
|---|---|---|---|
| Möbelerkennung | YOLOE (Ultralytics) | AGPL-3.0 | nur wenn die ganze App offen unter AGPL steht – sonst Lizenz kaufen |
| Tiefe / Raummasse | Depth Anything V2 Metric Indoor **Base** | CC-BY-NC-4.0 | nein → auf **Small** (Apache-2.0) umstellen |
| Fenster/Türen/Wände | SegFormer B2 ADE20K (NVIDIA) | NVIDIA Source Code License (nicht-kommerziell) | nein → durch frei lizenziertes Modell ersetzen |

Alles läuft ohne Grafikkarte (CPU; auf Apple-Chips automatisch mit der eingebauten Grafik).
