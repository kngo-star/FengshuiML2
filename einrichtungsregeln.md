# Einrichtungsregeln (WENN–DANN)

Erzeugt aus `fengshui/einrichtungsregeln.py` – dort ändern, dann `python regeln_exportieren.py`.

Quelle: Cliff Tan, *Feng Shui Modern* (Bloomsbury 2022). Seiten = PDF-Ausgabe. In eigenen Worten zusammengefasst; jede Regel verweist auf die Buchregeln in `buchregeln.py`.

**112 Regeln**, 85 Objektarten, 33 Ortsangaben, 32 Verbote. Prio 1 = muss, 2 = soll, 3 = kann.

Eigene Annahmen (Zahlen, die das Buch nicht nennt): `klein_m2` = 10.0, `gross_m2` = 18.0, `lang_verhaeltnis` = 1.6, `flur_verhaeltnis` = 2.5, `decke_hoch_m` = 2.8, `decke_niedrig_m` = 2.4, `viele_fenster` = 3, `max_bodenbelegung` = 0.45, `gaeste_standard` = 2

## Alle Räume

**E-AL-01 Drei von vier Ecken beleuchten** · Räume: schlafzimmer, gaestezimmer, kinderzimmer, wohnzimmer, esszimmer, buero, studio, eingang
- WENN flaeche >= 9
- DANN mindestens 3× **Stehleuchte mit Schirm** (Prio 2) · Ort: freie_ecke, fensternah · nicht: ueber_sitzplatz
- Warum: Mehrere niedrige Lichtquellen statt einer Deckenlampe; eine Ecke bleibt dunkel (Yin). Eine Leuchte gehört vor oder neben ein Fenster.  
  Buch: LI-04, LI-05, LI-06 · S. 156–161

**E-AL-02 Gleiche, warme Leuchtmittel** · Räume: schlafzimmer, gaestezimmer, kinderzimmer, wohnzimmer, esszimmer, buero, studio, eingang
- WENN immer
- DANN `leuchten`× **Leuchtmittel 2700–2900 K, alle gleich** (Prio 2)
- Warum: Alle Leuchtmittel eines Raums gleich, um 2700–2900 K; im Schlafzimmer matt (opal).  
  Buch: LI-01, LI-02, LI-03 · S. 156–157

**E-AL-03 Pflanzengruppe am Fenster** · Räume: wohnzimmer, esszimmer, buero, studio, kinderzimmer
- WENN fenster >= 1
- DANN 1× **große Pflanze mit runden Blättern (Monstera, Geldbaum, Gummibaum)** (Prio 2) · Ort: fensternah · nicht: im_laufweg
- DANN 1× **kleine Pflanze mit runden Blättern (Peperomia, Jadepflanze, Farn)** (Prio 3) · Ort: neben:pflanze_gross
- NICHT einplanen: kaktus, kunstpflanze
- Warum: Pflanzen als Gruppe nahe am Fenster statt verstreut; runde, weiche Blätter. Keine Kakteen, keine Kunstpflanzen.  
  Buch: PF-04, PF-07, PF-08, PF-10 · S. 188–193

**E-AL-04 Raum ohne Fenster** · Räume: schlafzimmer, gaestezimmer, kinderzimmer, wohnzimmer, esszimmer, buero, studio, eingang, bad
- WENN fenster == 0
- DANN 1× **Deckenfluter (Uplighter)** (Prio 2) · Ort: freie_ecke
- DANN 1× **Mobile oder anderes bewegtes Objekt** (Prio 3) · Ort: raummitte · nicht: ueber_bett
- NICHT einplanen: pflanze_gross, pflanze_klein
- Warum: Ohne Fenster: weiches Licht gegen die Wände statt einer grellen Deckenleuchte, ein bewegtes Objekt gegen Stillstand. Pflanzen würden eingehen.  
  Buch: LI-11, KS-15, PF-01 · S. 160, 163, 176, 189

**E-AL-05 Langer Raum** · Räume: schlafzimmer, gaestezimmer, kinderzimmer, wohnzimmer, esszimmer, buero, studio
- WENN verhaeltnis >= 1.6
- DANN 1× **großes Bild** (Prio 2) · Ort: laengswand, augenhoehe
- DANN 1× **Leuchte am Raumende** (Prio 3) · Ort: stirnwand_fern
- Warum: Möbel quer zur Länge stellen; große Bilder an den Längswänden wirken wie Fenster; ein Blickfang (Leuchte, Kunst, Möbel) am Ende macht den Raum kürzer. Kein Spiegel an der Stirnwand.  
  Buch: WZ-22, SZ-48, EZ-21, LI-06 · S. 73, 84, 118, 160

**E-AL-06 Hohe Decke** · Räume: wohnzimmer, esszimmer, eingang, studio
- WENN deckenhoehe >= 2.8
- DANN 1× **großes Bild** (Prio 2) · Ort: augenhoehe
- DANN 1× **Pendelleuchte, rund oder kegelförmig** (Prio 2) · Ort: raummitte · nicht: ueber_sitzplatz
- Warum: Hohe Räume mit großer Kunst und einer Pendelleuchte füllen.  
  Buch: KS-19, LI-08 · S. 162, 171

**E-AL-07 Niedrige Decke** · Räume: schlafzimmer, gaestezimmer, kinderzimmer, wohnzimmer, esszimmer, buero, studio
- WENN deckenhoehe <= 2.4
- DANN 1× **Deckenfluter (Uplighter)** (Prio 2) · Ort: freie_ecke
- DANN 1× **Bild, Hochformat** (Prio 3) · Ort: augenhoehe
- Warum: Niedrige Decken mit Deckenfluter, niedrigen Möbeln und hochformatigen Bildern anheben.  
  Buch: LI-11, KS-19 · S. 160, 163, 171

**E-AL-08 Dachschräge** · Räume: schlafzimmer, gaestezimmer, kinderzimmer, wohnzimmer, esszimmer, buero, studio
- WENN dachschraege == True
- DANN 1× **Leuchte unter der Schräge** (Prio 2) · Ort: niedriges_ende_schraege
- Warum: Lampen am niedrigen Ende der Schräge 'heben' die Decke.  
  Buch: LI-06, WZ-11, SZ-34 · S. 71, 114, 161

**E-AL-09 Viele Fenster** · Räume: wohnzimmer, esszimmer, buero, studio, eingang
- WENN fenster >= 3
- DANN 1× **Windspiel (hohl)** (Prio 3) · Ort: durchgang · nicht: ueber_bett, ueber_kopf
- Warum: Ein hohles Windspiel bremst zu viel Chi in Durchgangsbereichen; nie über Bett oder Schreibtisch.  
  Buch: KS-16 · S. 176

**E-AL-10 Bild über niedrigem Möbel** · Räume: schlafzimmer, gaestezimmer, kinderzimmer, wohnzimmer, esszimmer, buero, studio, eingang
- WENN plan enthält sideboard oder kommode oder konsole
- DANN 1× **Bild über der Ablage** (Prio 2) · Ort: ueber:@ablage, augenhoehe
- Warum: Bilder mittig über ein niedriges Möbel hängen, Bildmitte auf Augenhöhe; über hohe Möbel nichts hängen.  
  Buch: KS-18 · S. 177

**E-AL-11 Flächen nie leer** · Räume: schlafzimmer, gaestezimmer, kinderzimmer, wohnzimmer, esszimmer, buero, studio, eingang
- WENN plan enthält sideboard oder kommode oder konsole
- DANN 1× **Vase mit frischen Blumen** (Prio 2) · Ort: auf:@ablage
- DANN 1× **Leuchte auf der Ablage** (Prio 3) · Ort: auf:@ablage
- DANN 1× **kleine Objekte als Gruppe (mit Platz drumherum)** (Prio 3) · Ort: auf:@ablage
- Warum: Vasen immer mit Blumen oder Obst; kleine Dinge als Gruppe mit Luft drumherum; eine Leuchte verankert Konsolen und Sideboards.  
  Buch: KS-06, KS-17, EZ-08 · S. 160, 173, 177

**E-AL-12 Unteres Drittel für Stauraum** · Räume: schlafzimmer, gaestezimmer, kinderzimmer, wohnzimmer, esszimmer, buero, studio, eingang, kueche, bad
- WENN immer
- NICHT einplanen: wandregal
- Warum: Stauraum gehört ins untere Drittel der Wand; die oberen zwei Drittel nur für Bilder, Lampen, Pflanzen. Keine offenen Wandregale.  
  Buch: EI5-03, KU-12, BU-18 · S. 150

**E-AL-13 Zettel an einen Ort** · Räume: buero, kinderzimmer, kueche
- WENN immer
- DANN 1× **Pinnwand (alle Zettel an einem Ort)** (Prio 3) · Ort: seitenwand · nicht: ueber_bett
- Warum: Lose Zettel und Postkarten sind Unordnung; alles auf eine Pinnwand.  
  Buch: KS-04 · S. 172

**E-AL-14 Keine Uhr** · Räume: esszimmer, schlafzimmer, gaestezimmer
- WENN immer
- NICHT einplanen: uhr
- Warum: Uhren erzeugen Eile – nicht beim Essen und nicht beim Schlafen.  
  Buch: KS-02, EZ-09 · S. 79, 170

**E-AL-15 Uhr, wo Pünktlichkeit zählt** · Räume: buero, kueche, eingang
- WENN immer
- DANN 1× **Wanduhr** (Prio 3) · Ort: seitenwand · nicht: ueber_kopf
- Warum: Uhren dort, wo man Präzision und Zeitgefühl möchte.  
  Buch: KS-02 · S. 170

**E-AL-17 Tür gegenüber dem Fenster** · Räume: wohnzimmer, esszimmer, buero, studio
- WENN tuer_fenster_gegenueber == True
- Warum: Liegen Ein- und Ausgang in einer Linie, schießt das Chi durch den Raum, ohne ihn zu füllen.  
  Buch: GL-09, EI-19, AN-06 · S. 24, 62

**E-AL-16 Farbakzente über Textilien** · Räume: schlafzimmer, gaestezimmer, kinderzimmer, wohnzimmer, esszimmer, buero, studio
- WENN immer
- DANN 1× **Kissen und Plaid (Farbakzente)** (Prio 3) · Ort: auf:sofa, auf:bett, auf:sessel
- Warum: Wer sich an farbige Wände nicht traut, bringt Farbe über Kissen, Plaids und Kunst – mit Maß.  
  Buch: KS-20, GL-03 · S. 178

## Schlaf- und Gästezimmer

**E-SZ-01 Bett in Kommandoposition** · Räume: schlafzimmer, gaestezimmer, studio
- WENN immer
- DANN 1× **Bett mit festem/gepolstertem Kopfteil** (Prio 1) · Ort: kommando · nicht: fenster_dahinter, an_tuerwand, in_linie_tuer, fuesse_zur_tuer, unter_balken
- Warum: Feste Wand hinter dem Kopfteil, Tür im Blick, nicht an der Türwand, Füße nicht zur Tür. Kopfteil fest oder gepolstert, Bett mit Luft darunter.  
  Buch: SZ-13, SZ-16, SZ-19, SZ-20, SZ-23, SZ-24, SZ-28, SZ-33 · S. 110–115

**E-SZ-02 Zwei Nachttische mit Leuchten** · Räume: schlafzimmer, gaestezimmer
- WENN flaeche >= 8
- DANN 2× **Nachttisch (rund oder niedriger als Matratze, geschlossen)** (Prio 1) · Ort: beidseitig:bett · nicht: ecke_zum_bett
- DANN 2× **Nachttischleuchten** (Prio 2) · Ort: auf:nachttisch
- Warum: Bett von beiden Seiten zugänglich; zwei Nachttische und zwei Lampen mit gleichem Gewicht. Nachttische rund oder niedriger als die Matratze, geschlossen, kein Glas; Lampen mit diffusem Licht.  
  Buch: SZ-25, SZ-26, SZ-45, LI-03, LI-10 · S. 113, 116

**E-SZ-03 Kleines Schlafzimmer: Bett in die Ecke** · Räume: schlafzimmer, gaestezimmer
- WENN flaeche < 8
- DANN 1× **Nachttisch (rund oder niedriger als Matratze, geschlossen)** (Prio 1) · Ort: neben:bett
- DANN 1× **Nachttischleuchten** (Prio 2) · Ort: auf:nachttisch
- Warum: Sehr klein: Bett mit der Längsseite an die Wand ist erlaubt (gut für Singles); dann ein Nachttisch. Große Stücke zuerst in die entferntesten Ecken.  
  Buch: SZ-27, SZ-47 · S. 113, 118

**E-SZ-04 Ein großer Kleiderschrank** · Räume: schlafzimmer, gaestezimmer, kinderzimmer, studio
- WENN immer
- DANN 1× **Kleiderschrank (ein großer statt mehrerer)** (Prio 1) · Ort: ecke_fern_tuer · nicht: ecke_zum_bett, in_linie_tuer
- Warum: Ein großer (am besten eingebauter) Schrank statt mehrerer kleiner – weniger Ecken. Türen dezent und geschlossen; ein freistehender Schrank kann eine unregelmäßige Wand begradigen.  
  Buch: SZ-41, SZ-05, SZ-42 · S. 116

**E-SZ-05 Schutz am Fußende** · Räume: schlafzimmer, gaestezimmer
- WENN flaeche >= 14
- DANN 1× **Bank oder Hocker** (Prio 2) · Ort: fussende:bett
- Warum: In größeren Räumen das Bett am Fußende mit einer Bank oder einem Sofa schützen.  
  Buch: SZ-06 · S. 108

**E-SZ-06 Langes Schlafzimmer** · Räume: schlafzimmer, gaestezimmer
- WENN verhaeltnis >= 1.6
- DANN 1× **Bank oder Hocker** (Prio 2) · Ort: fussende:bett
- DANN 1× **Bild an der Längswand** (Prio 3) · Ort: laengswand, augenhoehe
- Warum: Bett quer zur Raumlänge und nie ungeschützt am Raumende – ein Möbel davor; Kunst an die Längswände, keine Spiegel.  
  Buch: SZ-48 · S. 118

**E-SZ-07 Großes Schlafzimmer: Zonen** · Räume: schlafzimmer, gaestezimmer
- WENN flaeche >= 18.0
- DANN 1× **Lesesessel** (Prio 3) · Ort: ruhigste_zone · nicht: in_linie_tuer
- DANN 1× **Beistelltisch, rund** (Prio 3) · Ort: neben:sessel
- DANN 1× **Teppich Schlafzone** (Prio 2) · Ort: unter:bett
- DANN 1× **Teppich Sitzzone** (Prio 3) · Ort: unter:sessel
- Warum: Ein großer Raum lässt uns verloren fühlen: Schlaf- und Sitzzone bilden, jede mit eigenem Teppich.  
  Buch: SZ-06 · S. 108

**E-SZ-08 Ruhige Kunst statt Spiegel** · Räume: schlafzimmer, gaestezimmer
- WENN immer
- DANN 1× **Bild im Schlafzimmer** (Prio 2) · Ort: gegenueber:bett, augenhoehe · nicht: ueber_bett
- DANN 1× **leichter Wandbehang/Wandteppich** (Prio 3) · Ort: ueber:bett
- Warum: Ruhige Kunst mit horizontalen Linien; über dem Bett nur Leichtes (Wandbehang), nie schwere, verglaste Bilder. Kunst statt Spiegel, um den Raum zu ergänzen.  
  Buch: SZ-04, SZ-36, SZ-49 · S. 108, 114, 119

**E-SZ-09 Was nicht ins Schlafzimmer gehört** · Räume: schlafzimmer, gaestezimmer
- WENN immer
- NICHT einplanen: tv, computer, spiegel, aquarium, zimmerbrunnen, drache, wandregal, glastisch
- Warum: Keine Bildschirme, keine Spiegel (wenn doch: vom Bett nicht sichtbar), kein Wasser, keine Drachen und keine Regale über dem Kopfteil; keine schweren Lampen über dem Bett.  
  Buch: SZ-10, SZ-12, SZ-32, SZ-35, SZ-37, WA-03, KS-08 · S. 108–109, 114, 181

**E-SZ-10 Keine Pflanzen – außer man will sie** · Räume: schlafzimmer, gaestezimmer
- WENN pflanzenfreund == False
- NICHT einplanen: pflanze_gross, pflanze_klein
- Warum: Pflanzen bringen Yang und Energie; das Schlafzimmer soll ruhig sein.  
  Buch: SZ-12, PF-03 · S. 109, 189

**E-SZ-11 Pflanzenfreunde: Gruppe am Fenster** · Räume: schlafzimmer, gaestezimmer
- WENN pflanzenfreund == True UND fenster >= 1
- DANN 1× **große Pflanze mit runden Blättern (Monstera, Geldbaum, Gummibaum)** (Prio 3) · Ort: fensternah · nicht: nahe_bett
- DANN 1× **kleine Pflanze mit runden Blättern (Peperomia, Jadepflanze, Farn)** (Prio 3) · Ort: neben:pflanze_gross
- Warum: Wer Pflanzen als Freunde sieht: als eine Gruppe direkt ans Fenster, Bett möglichst weit weg.  
  Buch: PF-03 · S. 189

**E-SZ-12 Vorhänge** · Räume: schlafzimmer, gaestezimmer
- WENN fenster >= 1
- DANN `fenster`× **Vorhang (schwer, verdunkelnd)** (Prio 2) · Ort: fensternah
- Warum: Bei vielen Fenstern dringt zu viel Energie ein – nachts die Vorhänge schließen.  
  Buch: SZ-08, SZ-50 · S. 108, 119

**E-SZ-13 Helle Bettwäsche** · Räume: schlafzimmer, gaestezimmer, kinderzimmer, studio
- WENN immer
- DANN 1× **Bettwäsche in hellen, ruhigen Farben** (Prio 2) · Ort: auf:bett
- Warum: Helle, ruhige Farben; wenn dunkel, dann nicht Schwarz.  
  Buch: SZ-17 · S. 110

**E-SZ-14 Leichte Deckenleuchte** · Räume: schlafzimmer, gaestezimmer
- WENN immer
- DANN 1× **leichte Papier-Pendelleuchte** (Prio 3) · Ort: raummitte
- Warum: Über dem Bett nur eine leichte Papierleuchte – keine schweren Leuchter oder Ventilatoren.  
  Buch: SZ-35, LI-13 · S. 114, 164

**E-SZ-15 Schminktisch** · Räume: schlafzimmer, gaestezimmer
- WENN flaeche >= 14
- DANN 1× **Schminktisch** (Prio 3) · Ort: seitenwand · nicht: sichtbar_vom_bett
- Warum: Ein Schminktisch passt besser ins Schlafzimmer als ein Schreibtisch; Spiegel vom Bett weg drehen.  
  Buch: SZ-44 · S. 116

**E-SZ-16 Arbeiten im Schlafzimmer** · Räume: schlafzimmer, gaestezimmer
- WENN arbeitet_zuhause == True
- DANN 1× **Schreibtisch, hell/naturfarben** (Prio 2) · Ort: nahe_tuer, hellste_zone · nicht: ruecken_zur_tuer
- DANN 1× **Bürostuhl** (Prio 2) · Ort: vor:schreibtisch
- Warum: Arbeitsbereich klar getrennt: nahe der Tür und im helleren Teil, Schlafbereich hinten; eigener Stuhl, nie auf dem Bett arbeiten.  
  Buch: SZ-43, GR-07 · S. 116, 138

**E-SZ-18 Fußende zeigt zur Tür** · Räume: schlafzimmer, gaestezimmer, studio · *nach dem Platzieren*
- WENN bett_fuesse_zur_tuer == True
- DANN 1× **Bank oder Hocker** (Prio 2) · Ort: fussende:bett
- Warum: Zeigen die Füße in Linie zur Tür und lässt sich das Bett nicht anders stellen: ein schweres Möbel am Fußende (Bank) oder ein Paravent schützt.  
  Buch: SZ-28 · S. 110

**E-SZ-17 Gästezimmer mit zweiter Nutzung** · Räume: gaestezimmer
- WENN funktionen enthält arbeiten oder wohnen
- DANN 1× **Tagesbett oder Schlafsofa** (Prio 1) · Ort: kommando · nicht: fuesse_zur_tuer
- NICHT einplanen: bett
- Warum: Schlafsofa/Tagesbett so stellen, dass es aufgeklappt in der Kommandoposition liegt.  
  Buch: SZ-58 · S. 123

## Kinderzimmer

**E-KZ-01 Einzelbett mit Längsseite an der Wand** · Räume: kinderzimmer
- WENN immer
- DANN `kinder`× **Bett mit festem/gepolstertem Kopfteil** (Prio 1) · Ort: laengsseite_an_wand · nicht: fenster_dahinter, fuesse_zur_tuer, unter_balken
- DANN `kinder`× **Nachttisch (rund oder niedriger als Matratze, geschlossen)** (Prio 2) · Ort: neben:bett
- DANN `kinder`× **Nachtlicht** (Prio 2) · Ort: auf:nachttisch
- DANN `kinder`× **Bettwäsche in hellen, ruhigen Farben** (Prio 2) · Ort: auf:bett
- Warum: Ein Einzelbett mit der Längsseite an der Wand gibt Kindern Halt.  
  Buch: SZ-55 · S. 122

**E-KZ-02 Schreibtisch für das Kind** · Räume: kinderzimmer
- WENN flaeche >= 7
- DANN `kinder`× **Schreibtisch, hell/naturfarben** (Prio 1) · Ort: hellste_zone · nicht: bildschirm_zur_tuer, ruecken_zur_tuer
- DANN `kinder`× **Bürostuhl** (Prio 2) · Ort: vor:schreibtisch
- DANN `kinder`× **Schreibtischleuchte** (Prio 3) · Ort: auf:schreibtisch
- Warum: Bildschirm nicht so stellen, dass die Eltern von der Tür aus mitlesen – das gibt Sicherheit und Respekt. Computer sind im Kinderzimmer okay.  
  Buch: SZ-55, SZ-56 · S. 122

**E-KZ-03 Geschlossene Regale** · Räume: kinderzimmer
- WENN immer
- DANN 1× **Regal/Schrank mit Türen** (Prio 2) · Ort: wand_ohne_fenster, unteres_drittel
- NICHT einplanen: wandregal
- Warum: Offene Bücherregale wirken wie Balken; besser Regale mit Türen.  
  Buch: SZ-57 · S. 122

**E-KZ-04 Geteiltes Kinderzimmer** · Räume: kinderzimmer
- WENN kinder >= 2
- Warum: Gleich große Betten mit Abstand, kein Fuß am Kopf des anderen; jeder ein eigener Bereich. Etagenbett nur wenn nötig – das ältere Kind oben.  
  Buch: SZ-51, SZ-52 · S. 119–121

**E-KZ-05 Mehr Yang erlaubt** · Räume: kinderzimmer
- WENN immer
- DANN 1× **Teppich** (Prio 3) · Ort: raummitte
- DANN 1× **fröhliches Bild** (Prio 3) · Ort: seitenwand, augenhoehe · nicht: ueber_bett
- Warum: Kinderzimmer dürfen lebendiger sein als Schlafzimmer (Pflanzen, Farbe, Computer).  
  Buch: SZ-55 · S. 122

## Wohnzimmer

**E-WZ-01 Ein Hauptsofa in Kommandoposition** · Räume: wohnzimmer, studio
- WENN immer
- DANN 1× **Sofa (Hauptsitz, mit kräftiger Rückenlehne)** (Prio 1) · Ort: kommando · nicht: in_linie_tuer, unter_balken, fenster_dahinter
- Warum: Wand hinter dem Sofa, Platz davor, Blick zur Tür; nicht in Linie mit einem Flur. Ein Hauptsofa, der Rest ergänzt.  
  Buch: WZ-06, WZ-07 · S. 68

**E-WZ-02 Sitzkreis mit Sesseln** · Räume: wohnzimmer
- WENN immer
- DANN `sessel_sitzkreis`× **Sessel** (Prio 2) · Ort: schraeg_zu:sofa, gegenueber:sofa · nicht: in_linie_tuer
- Warum: Sitze schauen sich an; genug Plätze für Bewohner und Gäste; das Sofa nie allein lassen. Sessel zum Sofa drehen, nicht alle in eine Richtung.  
  Buch: WZ-02, WZ-03, WZ-12, WZ-13 · S. 68–71

**E-WZ-03 Couchtisch als Anker** · Räume: wohnzimmer, studio
- WENN immer
- DANN 1× **Couchtisch, rund oder oval** (Prio 1) · Ort: vor:sofa, raummitte
- DANN 1× **Schale auf dem Couchtisch** (Prio 2) · Ort: auf:couchtisch
- Warum: Ohne Couchtisch schwebt der Raum um eine Leere. Rund oder oval; darauf etwas Schönes und Lebendiges, z. B. eine runde Schale mit Obst.  
  Buch: WZ-14, KS-19 · S. 72, 177

**E-WZ-04 Beistelltisch** · Räume: wohnzimmer
- WENN immer
- DANN 1× **Beistelltisch, rund** (Prio 2) · Ort: neben:sofa
- Warum: Beistelltische machen kleine Sofas großzügiger.  
  Buch: WZ-15 · S. 72

**E-WZ-05 Fernseher dezent** · Räume: wohnzimmer, studio
- WENN tv == True
- DANN 1× **TV auf niedrigem Lowboard** (Prio 3) · Ort: freie_ecke, seitenwand · nicht: gegenueber_tuer, zentral, hoch_an_wand, ueber_kamin
- DANN 1× **Leuchte am Lowboard** (Prio 3) · Ort: auf:tv_lowboard
- Warum: Der TV ist nicht der Mittelpunkt: niedrig, in einer Ecke oder auf einem breiten Möbel mit einer Lampe am anderen Ende als Gegengewicht; nie über den Kamin.  
  Buch: WZ-16, WZ-17 · S. 72

**E-WZ-06 Sideboard** · Räume: wohnzimmer
- WENN flaeche >= 12
- DANN 1× **Sideboard (niedrig)** (Prio 2) · Ort: wand_ohne_fenster, unteres_drittel
- DANN 1× **hohes Accessoire (hohe Vase/Skulptur) – gibt Höhe** (Prio 3) · Ort: auf:sideboard
- Warum: Sideboards geben Stauraum und machen den Raum wohnlich; ein hohes Accessoire gibt Höhe, darüber ein Bild.  
  Buch: WZ-18 · S. 72

**E-WZ-07 Spiegel, wo ein Fenster fehlt** · Räume: wohnzimmer
- WENN immer
- DANN 1× **Spiegel, ganz und unverzerrt, auf Gesichtshöhe** (Prio 3) · Ort: wand_ohne_fenster, augenhoehe · nicht: spiegelt_tuer, spiegelt_tv, gegenueber_tuer
- Warum: Im Wohnzimmer sind Spiegel gut: dort aufhängen, wo man sich ein Fenster wünschen würde, und nur Schönes spiegeln.  
  Buch: WZ-05, SP-02, SP-05 · S. 68, 73, 180

**E-WZ-08 Leuchte über dem Couchtisch** · Räume: wohnzimmer
- WENN immer
- DANN 1× **Pendelleuchte, rund oder kegelförmig** (Prio 3) · Ort: ueber:couchtisch · nicht: ueber_sitzplatz
- Warum: Viele Lichtquellen; eine Statement-Leuchte nur über dem Couchtisch, nie über dem Sofa.  
  Buch: WZ-19, WZ-20, LI-08 · S. 73, 162

**E-WZ-09 Lebendige Deko** · Räume: wohnzimmer
- WENN immer
- DANN 1× **Pflanze an freier Ecke** (Prio 2) · Ort: freie_ecke · nicht: im_laufweg
- DANN 1× **Bild über dem Sofa** (Prio 2) · Ort: ueber:sofa, augenhoehe
- Warum: Das Wohnzimmer verträgt viel Energie: Pflanzen machen offene Ecken weich, ein großes Bild gibt Weite.  
  Buch: WZ-04, PF-02, KS-19 · S. 68, 70, 188

**E-WZ-10 Aquarium** · Räume: wohnzimmer
- WENN wasserobjekt == True
- DANN 1× **Aquarium** (Prio 3) · Ort: seitenwand · nicht: nahe_eingang
- Warum: Ein gepflegtes Aquarium passt ins energiereiche Wohnzimmer.  
  Buch: WZ-04, WA-04 · S. 68, 186

**E-WZ-11 Kleines Wohnzimmer** · Räume: wohnzimmer
- WENN flaeche < 14
- DANN `fenster`× **Vorhang, bodenlang (Decke bis Boden)** (Prio 2) · Ort: fensternah
- DANN 1× **großer Teppich** (Prio 2) · Ort: unter:couchtisch
- Warum: Weniger, aber größere Stücke (ein 2er-Sofa statt zweier Sessel); Größe über Dinge, die keinen Boden brauchen: großes Bild, große Leuchte, bodenlange Vorhänge. Teppich so groß, dass die Hälfte der Möbel darauf steht.  
  Buch: WZ-21 · S. 74

**E-WZ-12 Normaler/großer Teppich** · Räume: wohnzimmer
- WENN flaeche >= 14
- DANN 1× **großer Teppich** (Prio 2) · Ort: unter:couchtisch
- Warum: Ein Teppich verbindet den Sitzkreis; groß genug für die vorderen Beine von Sofa und Sesseln.  
  Buch: WZ-21, WZ-14 · S. 72, 74

**E-WZ-13 Viele Türen und Fenster** · Räume: wohnzimmer
- WENN tueren >= 2
- DANN 1× **Blickfang auf dem Couchtisch** (Prio 2) · Ort: auf:couchtisch
- Warum: Ein starker Mittelpunkt (großer Couchtisch mit Blickfang) lenkt von den vielen Türen ab; der Laufweg führt um die Sitzgruppe herum.  
  Buch: WZ-24 · S. 75

**E-WZ-18 Sitzplatz am Fenster** · Räume: wohnzimmer, studio
- WENN fenster >= 1 UND flaeche >= 20
- DANN 1× **Bank am Fenster** (Prio 3) · Ort: fensternah · nicht: im_laufweg
- Warum: Ohne Balkon verbindet ein Sitzplatz am Fenster mit draußen – eine Bank oder Liege, von der man hinein- oder hinausschaut.  
  Buch: GB-06 · S. 198

**E-WZ-14 Freistehendes Sofa** · Räume: wohnzimmer, studio · *nach dem Platzieren*
- WENN sofa_frei == True
- DANN 1× **Konsole, schmal und niedrig** (Prio 2) · Ort: hinter:sofa
- Warum: Steht das Sofa frei im Raum, gibt eine niedrige Konsole dahinter Rückendeckung.  
  Buch: WZ-10 · S. 71

**E-WZ-15 Religiöse Objekte** · Räume: wohnzimmer
- WENN religioes == True
- DANN 1× **religiöses Objekt, erhöht aufgestellt** (Prio 2) · Ort: auf:sideboard · nicht: boden
- Warum: Religiöse Objekte gehören in den wichtigsten Raum, das Wohnzimmer – erhöht, nie auf den Boden.  
  Buch: KS-13 · S. 175

**E-WZ-16 Wohnen und Essen in einem Raum** · Räume: wohnzimmer
- WENN funktionen enthält essen
- DANN 1× **Esstisch rund/oval, Holz oder Stein** (Prio 1) · Ort: hellste_zone
- DANN `esstuehle`× **Esszimmerstuhl (alle gleich, stabil)** (Prio 1) · Ort: beidseitig:esstisch · nicht: tischecke
- DANN 1× **Pendel über dem Esstisch** (Prio 2) · Ort: ueber:esstisch
- DANN 1× **Trenner** (Prio 2) · Ort: zwischen:sofa:esstisch
- Warum: Der Esstisch ragt nicht in den Wohnbereich; eine niedrige Konsole trennt die Zonen; Essen auf der aktiveren Seite bzw. nahe der Küche; Pendelleuchten nur über dem Esstisch.  
  Buch: GR-03 · S. 133–134

**E-WZ-17 Arbeiten im Wohnbereich** · Räume: wohnzimmer, esszimmer, studio
- WENN arbeitet_zuhause == True
- DANN 1× **Schreibtisch, hell/naturfarben** (Prio 2) · Ort: ruhigste_zone · nicht: nahe_kueche, im_laufweg, nahe_eingang, ruecken_zur_tuer
- DANN 1× **Bürostuhl** (Prio 2) · Ort: vor:schreibtisch
- Warum: Lieber ein kleiner eigener Schreibtisch am Rand – weit weg von Küche, Durchgängen und Eingang.  
  Buch: GR-06 · S. 137

## Esszimmer

**E-EZ-01 Esstisch in der Mitte** · Räume: esszimmer
- WENN immer
- DANN 1× **Esstisch rund/oval, Holz oder Stein** (Prio 1) · Ort: raummitte · nicht: an_wand, in_linie_tuer, im_laufweg
- NICHT einplanen: glastisch
- Warum: Der Tisch steht in der Mitte, mit Blick zum Eingang, aber nicht im Weg. Rund ist am besten, dann oval, quadratisch, rechteckig; Holz oder Stein, kein Glas; passende Größe.  
  Buch: EZ-03, EZ-10, EZ-12, EZ-13, EZ-14 · S. 77–81

**E-EZ-02 Gerade Zahl gleicher Stühle** · Räume: esszimmer
- WENN immer
- DANN `esstuehle`× **Esszimmerstuhl (alle gleich, stabil)** (Prio 1) · Ort: beidseitig:esstisch · nicht: tischecke
- NICHT einplanen: plastikstuhl
- Warum: Alle Stühle gleich und stabil, gerade Anzahl, keiner an einer Tischecke; Ersatzstühle aus dem Raum.  
  Buch: EZ-15, EZ-16, EZ-17, EZ-18 · S. 81

**E-EZ-03 Pendelleuchte über dem Tisch** · Räume: esszimmer, kueche, studio
- WENN plan enthält esstisch
- DANN 1× **Pendel über dem Esstisch** (Prio 1) · Ort: ueber:esstisch · nicht: ueber_sitzplatz
- Warum: Eine schöne Pendelleuchte mittig über dem Tisch – auch wenn der Tisch außermittig steht.  
  Buch: EZ-05, EZ-23, LI-09 · S. 77, 85, 162

**E-EZ-04 Sideboard an der Wand** · Räume: esszimmer
- WENN immer
- DANN 1× **Sideboard (niedrig)** (Prio 2) · Ort: wand_ohne_fenster, unteres_drittel · nicht: raummitte
- Warum: Konsolen und Sideboards stützen den Esstisch – an die Wand, nicht zu hoch; in der Mitte stehen nur Tisch und Stühle.  
  Buch: EZ-19 · S. 82

**E-EZ-05 Spiegel spiegelt den Tisch** · Räume: esszimmer
- WENN immer
- DANN 1× **Spiegel, ganz und unverzerrt, auf Gesichtshöhe** (Prio 3) · Ort: gegenueber:esstisch, augenhoehe · nicht: spiegelt_tuer
- Warum: Spiegel verdoppeln gutes Essen und schöne Momente – den Tisch spiegeln, nicht die Tür; ganze, unverzerrte Spiegel.  
  Buch: EZ-06, SP-05, SP-07 · S. 78, 180, 182

**E-EZ-06 Fröhliche Kunst** · Räume: esszimmer
- WENN immer
- DANN 1× **Bild über der Ablage** (Prio 2) · Ort: ueber:@ablage, laengswand, augenhoehe
- Warum: Kunst in fröhlichen, lebhaften Farben, gern mit Essen.  
  Buch: EZ-07 · S. 78

**E-EZ-07 Tisch nie leer** · Räume: esszimmer, kueche, studio
- WENN plan enthält esstisch
- DANN 1× **Blumen auf dem Esstisch** (Prio 2) · Ort: auf:esstisch
- DANN 1× **Obst auf der Ablage** (Prio 3) · Ort: auf:@ablage
- Warum: Fülle zeigen: Auf Tisch und Sideboard steht immer etwas – Obst oder Blumen.  
  Buch: EZ-08 · S. 78

**E-EZ-08 Pflanzen machen Ecken weich** · Räume: esszimmer
- WENN fenster >= 1
- DANN 1× **Pflanze an freier Ecke** (Prio 2) · Ort: freie_ecke, fensternah · nicht: im_laufweg
- Warum: Pflanzen an Ecken bringen Yang und machen Kanten weich – wenn genug Licht da ist.  
  Buch: EZ-08, PF-02 · S. 78–79

**E-EZ-09 Kleines Esszimmer** · Räume: esszimmer
- WENN flaeche < 10.0
- DANN 1× **hohes Tischobjekt** (Prio 2) · Ort: auf:esstisch
- DANN 1× **großes Bild** (Prio 2) · Ort: laengswand, augenhoehe
- Warum: Kleiner Tisch mit großzügigen Armlehnstühlen; nicht alles klein machen – ein großes Bild und ein hohes Tischobjekt lassen den Raum größer wirken; Spiegel helfen.  
  Buch: EZ-20 · S. 82–83

**E-EZ-10 Langes Esszimmer** · Räume: esszimmer
- WENN verhaeltnis >= 1.6
- DANN 1× **Konsole an der Stirnseite** (Prio 3) · Ort: stirnwand_fern
- DANN 1× **Spiegel, ganz und unverzerrt, auf Gesichtshöhe** (Prio 3) · Ort: laengswand · nicht: stirnwand, spiegelt_tuer
- NICHT einplanen: bank_lang
- Warum: Ovaler statt langer Tisch, Armlehnstühle, keine langen Bänke; Spiegel nur an den Längswänden; Stirnseiten für Konsolen frei lassen.  
  Buch: EZ-21 · S. 83–84

**E-EZ-11 Tisch in Linie mit der Haustür** · Räume: esszimmer, wohnzimmer, studio · *nach dem Platzieren*
- WENN tisch_in_linie_haustuer == True
- DANN 1× **Schutz-Konsole** (Prio 2) · Ort: nahe_tuer
- Warum: Steht der Esstisch in Linie mit der Wohnungstür, schützt ihn eine Konsole.  
  Buch: EZ-10 · S. 85

## Büro

**E-BU-01 Schreibtisch in Kommandoposition** · Räume: buero
- WENN immer
- DANN 1× **Schreibtisch, hell/naturfarben** (Prio 1) · Ort: kommando · nicht: ruecken_zur_tuer, fenster_dahinter, fenster_davor, nahe_tuer, unter_balken
- DANN 1× **Bürostuhl** (Prio 1) · Ort: vor:schreibtisch
- Warum: Wand im Rücken, Tür im Blick, nicht zu nah an der Tür; Fenster seitlich – nicht im Rücken, nicht davor. Kein Balken und keine Pendelleuchte über dem Kopf.  
  Buch: BU-04, BU-12, BU-13, BU-14 · S. 99–101

**E-BU-02 Wissen im Rücken** · Räume: buero
- WENN immer
- DANN 1× **Regal/Schrank mit Türen** (Prio 2) · Ort: hinter:schreibtisch, unteres_drittel
- NICHT einplanen: wandregal
- Warum: Hinter dir eine feste Wand mit dem Bücherregal (Karriere, Wissen, Mentoren); lieber mit Türen und in Reichweite.  
  Buch: BU-18, BU-19 · S. 101–102

**E-BU-03 Gleichmäßiges, helles Licht** · Räume: buero
- WENN immer
- DANN 1× **Deckenfluter (Uplighter)** (Prio 2) · Ort: freie_ecke
- DANN 1× **Schreibtischleuchte** (Prio 2) · Ort: auf:schreibtisch
- Warum: Im Büro gleichmäßig hell; ein kräftiger Deckenfluter gegen die weiße Decke gibt schattenfreies Licht.  
  Buch: BU-08, LI-11 · S. 98, 163

**E-BU-04 Pflanzen am Fenster** · Räume: buero
- WENN fenster >= 1
- DANN 1× **große Pflanze mit runden Blättern (Monstera, Geldbaum, Gummibaum)** (Prio 2) · Ort: fensternah
- Warum: Das Büro ist Yang – Pflanzen am Fenster stehen für Wachstum.  
  Buch: BU-10 · S. 98

**E-BU-05 Kunst und Familie** · Räume: buero
- WENN immer
- DANN 1× **Bild zum Thema Arbeit/Wachstum** (Prio 2) · Ort: gegenueber:schreibtisch, augenhoehe
- DANN 1× **Familienfoto im Rahmen (auf einer Fläche)** (Prio 3) · Ort: seitlich:schreibtisch
- Warum: Kunst, die die Arbeit und Wachstum symbolisiert; keine Porträts. Neben dir, was dich erinnert, wofür du arbeitest (Familie).  
  Buch: BU-07, KS-03 · S. 98, 101

**E-BU-06 Wasser bringt Wohlstand** · Räume: buero
- WENN wasserobjekt == True
- DANN 1× **Zimmerbrunnen (bewegtes Wasser)** (Prio 3) · Ort: seitenwand · nicht: ueber_kopf
- Warum: Ein gepflegtes Aquarium oder bewegtes Wasser passt zum Arbeiten.  
  Buch: BU-11, WA-01, WA-03 · S. 98, 185

**E-BU-07 Kundenbesuch** · Räume: buero
- WENN kundenbesuch == True
- DANN 1× **Besucherstuhl** (Prio 2) · Ort: vor:schreibtisch
- Warum: Kommen Kunden, braucht es einen einladenden Eingang und einen Platz für sie.  
  Buch: BU-05 · S. 98

**E-BU-08 Tagesbett** · Räume: buero
- WENN flaeche >= 12
- DANN 1× **Tagesbett oder Schlafsofa** (Prio 3) · Ort: wand_ohne_fenster · nicht: fuesse_zur_tuer
- Warum: Bei Platz ein Tagesbett zum Ausruhen oder für Gäste – die beste Position bleibt dem Schreibtisch.  
  Buch: BU-21 · S. 102

**E-BU-09 Viele Bildschirme** · Räume: buero
- WENN bildschirme >= 2
- NICHT einplanen: wandregal
- Warum: Mit vielen Bildschirmen lieber zur Wand schauen (Bildschirme wirken wie Fenster) – die Tür aber seitlich im Blick; keine Regale über dem Tisch.  
  Buch: BU-16 · S. 101

**E-BU-10 Rücken zur Tür unvermeidbar** · Räume: buero · *nach dem Platzieren*
- WENN ruecken_zur_tuer == True
- DANN 1× **kleiner Tischspiegel** (Prio 2) · Ort: auf:schreibtisch
- Warum: Muss der Rücken zur Tür zeigen: Tür beim Arbeiten schließen, kleiner Spiegel auf dem Tisch, Stuhl mit hoher Lehne.  
  Buch: BU-22 · S. 103

**E-BU-11 Schreibtisch vor der Wand** · Räume: buero
- WENN flaeche < 8
- DANN 1× **Pinnwand vor dem Tisch** (Prio 2) · Ort: ueber:schreibtisch
- Warum: Im kleinen Raum vor der Wand: tieferer Tisch, und Bilder oder eine Pinnwand an die Wand davor.  
  Buch: BU-23 · S. 103

## Studio

**E-ST-01 Schichten im Studio** · Räume: studio
- WENN immer
- DANN 1× **Bett mit festem/gepolstertem Kopfteil** (Prio 1) · Ort: ruhigste_zone · nicht: nahe_kueche, fuesse_zur_tuer
- DANN 1× **Raumteiler (niedriges Regal oder Paravent)** (Prio 2) · Ort: zwischen:bett:sofa
- Warum: Bett im privatesten Teil hinten, der Wohnbereich als Puffer, Essen nahe der Küche, Küche weit weg vom Bett; ein Raumteiler zwischen Küche und Bett.  
  Buch: GR-08 · S. 140–142

**E-ST-02 Essplatz nahe der Küche** · Räume: studio
- WENN flaeche >= 20
- DANN 1× **Esstisch rund/oval, Holz oder Stein** (Prio 2) · Ort: nahe:herd, kuechenseite · nicht: im_laufweg
- DANN 2× **Esszimmerstuhl (alle gleich, stabil)** (Prio 2) · Ort: beidseitig:esstisch · nicht: tischecke
- Warum: Der Esstisch gehört nahe an die Küche – diese Regel geht anderen vor. Im kleinen Studio reicht die Theke.  
  Buch: GR-08 · S. 140

**E-ST-03 Arbeitsplatz mit Tageslicht** · Räume: studio
- WENN arbeitet_zuhause == True
- DANN 1× **Schreibtisch, hell/naturfarben** (Prio 2) · Ort: hellste_zone · nicht: ruecken_zur_tuer
- DANN 1× **Bürostuhl** (Prio 2) · Ort: vor:schreibtisch
- Warum: Der Arbeitsplatz bekommt Tageslicht.  
  Buch: GR-07, GR-08 · S. 141–142

**E-ST-04 Kleiner Eingangsbereich** · Räume: studio
- WENN tuer_in_wohnraum == True
- DANN 1× **Garderobe** (Prio 2) · Ort: nahe_tuer · nicht: im_laufweg
- DANN 1× **Fußmatte (ohne Logo oder Verehrtes)** (Prio 3) · Ort: nahe_tuer
- Warum: Rund um die Tür einen kleinen Eingangsbereich schaffen, ohne ihn zuzustellen.  
  Buch: GR-08, EI-19 · S. 62, 140

## Eingang und Flur

**E-EI-01 Heller Eingang** · Räume: eingang
- WENN immer
- DANN 1× **Statement-Leuchte im Flur** (Prio 2) · Ort: raummitte
- DANN 1× **Leuchte am Flurende** (Prio 3) · Ort: stirnwand_fern
- Warum: Der Eingang ist immer hell; im engen Flur eine schöne Hängeleuchte, am Ende eine Leuchte, die hineinzieht.  
  Buch: EI-14, EI-21, LI-06 · S. 62, 65, 160

**E-EI-02 Blickfang** · Räume: eingang
- WENN immer
- DANN 1× **Konsole, schmal und niedrig** (Prio 2) · Ort: stirnwand_fern · nicht: im_laufweg
- DANN 1× **Vase mit frischen Blumen** (Prio 2) · Ort: auf:konsole
- Warum: Ein Blickfang (Konsole mit Blumen, Skulptur, Leuchte) lenkt den Blick in die Wohnung.  
  Buch: EI-21, EI-25, EI5-01 · S. 60, 65, 148

**E-EI-03 Breitblättrige Pflanze** · Räume: eingang
- WENN fenster >= 1
- DANN 1× **große Pflanze mit runden Blättern (Monstera, Geldbaum, Gummibaum)** (Prio 2) · Ort: seitenwand · nicht: im_laufweg
- Warum: Breitblättrige Pflanzen zeigen: Hier gedeiht Leben – nur mit Tageslicht.  
  Buch: EI-15, PF-02 · S. 62, 189

**E-EI-04 Spiegel an der Seitenwand** · Räume: eingang
- WENN immer
- DANN 1× **Spiegel, ganz und unverzerrt, auf Gesichtshöhe** (Prio 2) · Ort: seitenwand, augenhoehe · nicht: gegenueber_tuer, stirnwand
- Warum: Ein Spiegel an der Seitenwand macht den Flur breiter – nie gegenüber der Tür oder an der Stirnwand.  
  Buch: EI-13, EI-21 · S. 62, 65

**E-EI-05 Lebendige Bilder im langen Flur** · Räume: eingang
- WENN verhaeltnis >= 1.8
- DANN 2× **Bilder an den Flurwänden** (Prio 2) · Ort: seitenwand, augenhoehe
- Warum: Helle, lebendige Kunst an beiden Seiten lenkt von der Länge ab und bremst das Chi.  
  Buch: EI-21 · S. 65

**E-EI-06 Alles hat seinen Platz** · Räume: eingang
- WENN immer
- DANN 1× **Schuhschrank, geschlossen und niedrig** (Prio 2) · Ort: seitenwand, unteres_drittel · nicht: im_laufweg
- DANN 1× **Garderobe** (Prio 2) · Ort: nahe_tuer · nicht: im_laufweg
- DANN 1× **Fußmatte (ohne Logo oder Verehrtes)** (Prio 2) · Ort: nahe_tuer
- Warum: Den Flur wie ein Zimmer behandeln: Schuhe, Besen und Müll verschwinden; Fußmatte ohne Logo; Eingang frei.  
  Buch: EI-07, EI-11, EI-17, EI-20 · S. 59, 62–63

**E-EI-07 Tür direkt in den Wohnraum** · Räume: eingang, wohnzimmer, studio
- WENN tuer_in_wohnraum == True
- DANN 1× **Chi-Bremse** (Prio 2) · Ort: nahe_tuer · nicht: im_laufweg
- Warum: Öffnet die Wohnungstür direkt in den Wohnraum: Paravent oder Tisch mit Blumen als Puffer, Möbel so stellen, dass ein kleiner Eingangsbereich entsteht.  
  Buch: EI-19 · S. 62, 66

**E-EI-08 Langer, gerader Flur** · Räume: eingang
- WENN verhaeltnis >= 2.5
- DANN 2× **Statement-Leuchte im Flur** (Prio 2) · Ort: raummitte
- Warum: Ein langer Flur auf die Tür zu bringt rauschendes Chi – Paravent oder mehrere Hängeleuchten bremsen es.  
  Buch: EI-12 · S. 62

**E-EI-09 Treppe gegenüber der Tür** · Räume: eingang
- WENN erkannt enthält treppe
- DANN 1× **Windspiel (hohl)** (Prio 2) · Ort: durchgang
- DANN 1× **Statement-Leuchte an der Treppe** (Prio 2) · Ort: raummitte
- Warum: Liegt eine Treppe gegenüber der Tür: Paravent, Statement-Leuchte oder ein Windspiel dämpfen das Chi.  
  Buch: EI-24, KS-16 · S. 66, 176

**E-EI-10 Glückssymbole** · Räume: eingang
- WENN symbole == True
- DANN 1× **Fu-Hunde als Paar** (Prio 3) · Ort: nahe_tuer
- NICHT einplanen: geldfrosch, bagua_spiegel
- Warum: Fu-Hunde paarweise am Eingang (von innen nach außen: Weibchen rechts, Männchen links). Kein Geldfrosch am Eingang, kein Bagua-Spiegel im Haus.  
  Buch: KS-07, KS-09, KS-10 · S. 174–175

**E-EI-11 Wasser im Eingang** · Räume: eingang
- WENN wasserobjekt == True
- DANN 1× **Zimmerbrunnen (bewegtes Wasser)** (Prio 3) · Ort: seitenwand · nicht: im_laufweg
- Warum: Ein Wasserobjekt darf in den Eingang – gut gesichert, damit nichts überläuft; Wasser immer bewegt.  
  Buch: WA-01 · S. 185

**E-EI-12 Keine Kanten über dem Eingang** · Räume: eingang
- WENN immer
- NICHT einplanen: wandregal
- Warum: Keine offenen Regale, Kanten oder Balken über und um den Eingang.  
  Buch: EI-18 · S. 62

## Küche

**E-KU-01 Holz zwischen Feuer und Wasser** · Räume: kueche, studio · *nach dem Platzieren*
- WENN herd_spuele_nah == True
- DANN 1× **Pflanze zwischen Herd und Spüle** (Prio 2) · Ort: zwischen:herd:spuele · nicht: nahe_herd
- Warum: Stehen Herd und Spüle/Kühlschrank nebeneinander oder gegenüber, vermittelt Holz (eine Pflanze) – nicht direkt am Herd.  
  Buch: KU-08, PF-05 · S. 88, 190

**E-KU-02 Pflanze in der Küche** · Räume: kueche
- WENN fenster >= 1
- DANN 1× **Kräuter/Pflanze am Fenster** (Prio 3) · Ort: fensternah · nicht: nahe_herd
- Warum: Pflanzen (Holz) mildern die Hitze und vermitteln zwischen Feuer und Wasser.  
  Buch: PF-05 · S. 190

**E-KU-03 Ordnung sichtbar machen** · Räume: kueche
- WENN immer
- DANN 1× **Obstschale auf der Arbeitsfläche** (Prio 2) · Ort: auf:arbeitsflaeche
- DANN 1× **Mülleimer im Schrank (versteckt)** (Prio 2) · Ort: unteres_drittel
- NICHT einplanen: messerblock, wandregal
- Warum: Arbeitsflächen frei, Geräte verstauen; eine schöne Obstschale darf stehen. Mülleimer versteckt, Messer in die Schublade, wenig offene Regale.  
  Buch: KU-09, KU-11, KU-12, KU-14, GR-05 · S. 88–89, 136–137

**E-KU-04 Keine Spiegel in der Küche** · Räume: kueche
- WENN immer
- NICHT einplanen: spiegel
- Warum: Spiegel würden das aggressive Chi verteilen – besonders keiner, der den Herd spiegelt.  
  Buch: KU-13, SP-06 · S. 89, 181

**E-KU-05 Esstisch in der Küche** · Räume: kueche
- WENN flaeche >= 10 UND funktionen enthält essen
- DANN 1× **Esstisch rund/oval, Holz oder Stein** (Prio 2) · Ort: fern:herd · nicht: im_laufweg
- DANN `esstuehle`× **Esszimmerstuhl (alle gleich, stabil)** (Prio 2) · Ort: beidseitig:esstisch · nicht: tischecke
- Warum: Im Essbereich der Küche keine Polster, eher lässig; die Pendelleuchte gehört über den Tisch.  
  Buch: GR-05 · S. 136

**E-KU-06 Lange Küche** · Räume: kueche
- WENN verhaeltnis >= 2.0
- DANN 1× **breite Pendelleuchte** (Prio 2) · Ort: raummitte
- Warum: In langen Küchen eine breite Pendelleuchte statt einer Reihe kleiner (sonst wirkt es wie ein Waggon).  
  Buch: KU-21 · S. 96

**E-KU-07 Fensterlose Küche** · Räume: kueche
- WENN fenster == 0
- DANN 2× **Wandleuchte** (Prio 2) · Ort: seitenwand
- Warum: Mehr Seitenlicht; keine Spiegel, auch wenn es verlockt.  
  Buch: KU-23 · S. 96

## Bad

**E-BA-01 Spiegel über dem Waschtisch** · Räume: bad
- WENN erkannt enthält waschtisch
- DANN 1× **Spiegel, ganz und unverzerrt, auf Gesichtshöhe** (Prio 1) · Ort: ueber:waschtisch, augenhoehe · nicht: spiegelt_wc
- DANN 2× **Wandleuchte** (Prio 2) · Ort: beidseitig:spiegel
- Warum: Spiegel ganz und unverzerrt, nie aufs WC gerichtet; Licht von den Seiten neben dem Spiegel statt von oben.  
  Buch: BA-04, BA-15, SP-07 · S. 126, 131, 182

**E-BA-02 Pflanze nur mit Fenster** · Räume: bad
- WENN fenster >= 1
- DANN 1× **Farn oder feuchtigkeitsliebende Pflanze** (Prio 2) · Ort: fensternah
- Warum: Mit Tageslicht sind Pflanzen im feuchten Bad ideal (Holz + Wasser); ohne Fenster gar keine.  
  Buch: BA-08, PF-06 · S. 126, 190

**E-BA-03 Erde und Holz gleichen Wasser aus** · Räume: bad
- WENN immer
- DANN 1× **Badematte in Natur-/Erdton** (Prio 2) · Ort: vor:waschtisch
- DANN 1× **Holzhocker** (Prio 3) · Ort: neben:badewanne, neben:dusche
- Warum: Erd- und Holztöne (Naturstein, Holz) balancieren das Wasser; keine Feuerfarben wie Rot.  
  Buch: BA-02 · S. 125

**E-BA-04 Geschlossener Stauraum** · Räume: bad
- WENN immer
- DANN 1× **Waschtisch-Unterschrank, geschlossen** (Prio 2) · Ort: unter:waschtisch
- NICHT einplanen: wandregal
- Warum: Stauraum geschlossen; Einbauschränke in Nischen.  
  Buch: BA-17, EI5-03 · S. 131

**E-BA-05 Fensterloses Bad** · Räume: bad
- WENN fenster == 0
- DANN 1× **Duft/edle Pflegeprodukte** (Prio 3) · Ort: auf:waschtisch
- Warum: Ohne Fenster: Lüfter, große Spiegel, edle Düfte; Licht an den Wänden neben dem Spiegel.  
  Buch: BA-15 · S. 130–131

**E-BA-06 WC abschirmen** · Räume: bad · *nach dem Platzieren*
- WENN wc_von_tuer_sichtbar == True
- DANN 1× **Sichtschutz WC** (Prio 2) · Ort: zwischen:wc:waschtisch
- Warum: Das WC soll von der Tür aus nicht zu sehen sein – im großen Bad eine eigene Nische oder ein Sichtschutz.  
  Buch: BA-05, BA-11, BA-16 · S. 125, 129, 131

## Haustiere

**E-TI-01 Hund** · Räume: wohnzimmer, studio, buero
- WENN haustiere enthält hund
- DANN 1× **Hundebox** (Prio 2) · Ort: wand_ohne_fenster · nicht: in_linie_tuer
- Warum: Die Box so, dass der Hund sieht, wer zur Tür hereinkommt.  
  Buch: GR-10 · S. 143

**E-TI-02 Katze** · Räume: wohnzimmer, studio
- WENN haustiere enthält katze
- DANN 1× **Kratzbaum** (Prio 2) · Ort: nahe:sofa
- DANN 1× **Futter- und Wassernapf** (Prio 2) · Ort: nahe:esstisch
- DANN 1× **Katzenklo** (Prio 2) · Ort: ecke_fern_tuer · nicht: nahe_kueche
- Warum: Kratzbaum hoch und nah bei dir mit Blick in den Raum; Futter und Klo getrennt, Klo privat, Futter nahe deinem Essplatz.  
  Buch: GR-10, GR-11 · S. 143

**E-TI-03 Vogel, Nager, Fische** · Räume: wohnzimmer, buero
- WENN haustiere enthält vogel oder nager oder fisch oder reptil
- DANN 1× **Käfig oder Terrarium** (Prio 2) · Ort: wand_ohne_fenster · nicht: raummitte, nahe_eingang
- Warum: Käfige und Becken an eine Wand, im Wohnbereich – nicht in Küche, Bad oder Schlafzimmer, nicht am Eingang.  
  Buch: GR-09 · S. 143

## Objekte

| Schlüssel | Beschreibung | CV-Klasse | Katalog-Typ |
|---|---|---|---|
| `bett` | Bett mit festem/gepolstertem Kopfteil | bed | bett |
| `nachttisch` | Nachttisch (rund oder niedriger als Matratze, geschlossen) | nightstand | nachttisch |
| `kleiderschrank` | Kleiderschrank (ein großer statt mehrerer) | wardrobe | schrank |
| `kommode` | Kommode | dresser | kommode |
| `sideboard` | Sideboard (niedrig) | sideboard | kommode |
| `konsole` | Konsole, schmal und niedrig | console table | konsole |
| `regal_geschlossen` | Regal/Schrank mit Türen | cabinet | regal |
| `raumteiler` | Raumteiler (niedriges Regal oder Paravent) | room divider | regal |
| `paravent` | Paravent | folding screen | **fehlt** |
| `bank` | Bank oder Hocker | bench | bank |
| `sofa` | Sofa (Hauptsitz, mit kräftiger Rückenlehne) | sofa | sofa |
| `sessel` | Sessel | armchair | sessel |
| `beistelltisch` | Beistelltisch, rund | side table | beistelltisch |
| `couchtisch` | Couchtisch, rund oder oval | coffee table | couchtisch |
| `tv_lowboard` | TV auf niedrigem Lowboard | tv stand | tv |
| `esstisch` | Esstisch rund/oval, Holz oder Stein | dining table | esstisch |
| `esstuhl` | Esszimmerstuhl (alle gleich, stabil) | dining chair | stuhl |
| `schreibtisch` | Schreibtisch, hell/naturfarben | desk | schreibtisch |
| `buerostuhl` | Bürostuhl | office chair | zubehoer |
| `besucherstuhl` | Besucherstuhl | chair | **fehlt** |
| `tagesbett` | Tagesbett oder Schlafsofa | daybed | **fehlt** |
| `schminktisch` | Schminktisch | vanity table | **fehlt** |
| `schuhschrank` | Schuhschrank, geschlossen und niedrig | shoe cabinet | **fehlt** |
| `garderobe` | Garderobe | coat rack | **fehlt** |
| `teppich` | Teppich | rug | teppich |
| `tischleuchte` | Tischleuchte mit Schirm (diffus) | table lamp | tischleuchte |
| `stehleuchte` | Stehleuchte mit Schirm | floor lamp | stehleuchte |
| `uplighter` | Deckenfluter (Uplighter) | floor lamp | stehleuchte |
| `schreibtischleuchte` | Schreibtischleuchte | desk lamp | tischleuchte |
| `pendelleuchte` | Pendelleuchte, rund oder kegelförmig | pendant lamp | pendelleuchte |
| `pendelleuchte_leicht` | leichte Papier-Pendelleuchte | paper pendant lamp | pendelleuchte |
| `wandleuchte` | Wandleuchte | wall lamp | **fehlt** |
| `leuchtmittel` | Leuchtmittel 2700–2900 K, alle gleich | light bulb | zubehoer |
| `pflanze_gross` | große Pflanze mit runden Blättern (Monstera, Geldbaum, Gummibaum) | potted plant | pflanze |
| `pflanze_klein` | kleine Pflanze mit runden Blättern (Peperomia, Jadepflanze, Farn) | potted plant | pflanze |
| `zimmerbrunnen` | Zimmerbrunnen (bewegtes Wasser) | fountain | **fehlt** |
| `aquarium` | Aquarium | aquarium | **fehlt** |
| `windspiel` | Windspiel (hohl) | wind chime | zubehoer |
| `mobile` | Mobile oder anderes bewegtes Objekt | mobile | zubehoer |
| `bild` | Bild, Querformat | picture frame | bild |
| `bild_gross` | großes Bild | painting | bild |
| `bild_hochformat` | Bild, Hochformat | picture frame | bild |
| `bild_froehlich` | fröhliches Bild (lebhafte Farben, gern Essen) | painting | bild |
| `bild_wasser` | ruhiges Wasserbild (See, Wasserfall) | painting | bild |
| `wandbehang` | leichter Wandbehang/Wandteppich | tapestry | **fehlt** |
| `familienfoto` | Familienfoto im Rahmen (auf einer Fläche) | photo frame | zubehoer |
| `spiegel` | Spiegel, ganz und unverzerrt, auf Gesichtshöhe | mirror | spiegel |
| `tischspiegel` | kleiner Tischspiegel | mirror | spiegel |
| `pinnwand` | Pinnwand (alle Zettel an einem Ort) | bulletin board | pinnwand |
| `uhr` | Wanduhr | clock | uhr |
| `obstschale` | runde Schale mit Obst | fruit bowl | zubehoer |
| `vase_blumen` | Vase mit frischen Blumen | vase | zubehoer |
| `vase_hoch` | hohes Accessoire (hohe Vase/Skulptur) – gibt Höhe | vase | zubehoer |
| `schale_rund` | runde Schale/Objekt als Mittelpunkt | bowl | zubehoer |
| `objektgruppe` | kleine Objekte als Gruppe (mit Platz drumherum) | decoration | **fehlt** |
| `vorhang` | Vorhang (leicht) | curtain | zubehoer |
| `vorhang_verdunkelung` | Vorhang (schwer, verdunkelnd) | curtain | zubehoer |
| `vorhang_bodenlang` | Vorhang, bodenlang (Decke bis Boden) | curtain | zubehoer |
| `bettwaesche` | Bettwäsche in hellen, ruhigen Farben | bedding | zubehoer |
| `kissen_plaid` | Kissen und Plaid (Farbakzente) | cushion | zubehoer |
| `fussmatte` | Fußmatte (ohne Logo oder Verehrtes) | doormat | **fehlt** |
| `badematte` | Badematte in Natur-/Erdton | bath mat | **fehlt** |
| `hocker_holz` | Holzhocker | stool | **fehlt** |
| `duft` | Duft/edle Pflegeprodukte | toiletries | **fehlt** |
| `waschtischunterschrank` | Waschtisch-Unterschrank, geschlossen | bathroom cabinet | **fehlt** |
| `muelleimer_einbau` | Mülleimer im Schrank (versteckt) | trash can | **fehlt** |
| `religioeses_objekt` | religiöses Objekt, erhöht aufgestellt | religious statue | **fehlt** |
| `fu_hunde` | Fu-Hunde als Paar | statue | **fehlt** |
| `hundebox` | Hundebox | dog crate | **fehlt** |
| `kratzbaum` | Kratzbaum | cat tree | **fehlt** |
| `futterplatz` | Futter- und Wassernapf | pet bowl | **fehlt** |
| `katzenklo` | Katzenklo | litter box | **fehlt** |
| `kaefig` | Käfig oder Terrarium | cage | **fehlt** |
| `wandregal` | offenes Wandregal | wall shelf | **fehlt** |
| `tv` | Fernseher | tv | tv |
| `computer` | Computer | computer | **fehlt** |
| `drache` | Drachenfigur/-bild | dragon statue | **fehlt** |
| `glastisch` | Glastisch | glass table | **fehlt** |
| `plastikstuhl` | Plastikstuhl | plastic chair | **fehlt** |
| `kaktus` | Kaktus/spitze Pflanze | cactus | **fehlt** |
| `kunstpflanze` | Kunstpflanze | artificial plant | **fehlt** |
| `geldfrosch` | Geldfrosch | frog statue | **fehlt** |
| `bagua_spiegel` | Bagua-Spiegel | bagua mirror | **fehlt** |
| `messerblock` | Messerblock | knife block | **fehlt** |
| `bank_lang` | lange Sitzbank am Esstisch | bench | **fehlt** |

## Orte

- `kommando` – an fester Wand (kein Fenster dahinter), freier Blick zur Tür, nicht in Linie mit der Tür, nicht direkt neben der Tür
- `raummitte` – mittig im Raum bzw. in der Mitte der Zone
- `wand_ohne_fenster` – an einer Wand ohne Fenster
- `laengswand` – an einer langen Wand
- `stirnwand_fern` – an der kurzen Wand, die von der Tür am weitesten weg ist
- `seitenwand` – an einer Seitenwand (nicht gegenüber der Tür)
- `fensternah` – neben oder vor einem Fenster
- `freie_ecke` – in einer freien Raumecke
- `ecke_fern_tuer` – in einer Ecke weit weg von der Tür
- `nahe_tuer` – nahe der Tür, aber nicht davor
- `ruhigste_zone` – im ruhigsten, dunkelsten Teil (meist hinten)
- `hellste_zone` – im hellsten Teil (nahe den Fenstern)
- `augenhoehe` – Bildmitte etwa auf Augenhöhe (~1,5 m)
- `unteres_drittel` – Oberkante im unteren Drittel der Wandhöhe
- `durchgang` – im Durchgangsbereich
- `niedriges_ende_schraege` – unter dem niedrigen Ende der Dachschräge
- `laengsseite_an_wand` – Bett mit der Längsseite an einer Wand
- `quer` – quer zur Raumlänge
- `kuechenseite` – auf der Seite der Küchenzeile (wenn nicht erkannt: Seite nahe der Tür)
- `neben:*` – direkt neben dem Objekt
- `beidseitig:*` – links UND rechts des Objekts, gleiches Gewicht
- `vor:*` – vor dem Objekt (Blickrichtung)
- `hinter:*` – hinter dem Objekt (Rückseite)
- `auf:*` – auf dem Objekt
- `ueber:*` – über dem Objekt (an der Wand bzw. von der Decke)
- `unter:*` – unter dem Objekt
- `fussende:*` – am Fußende des Bettes
- `gegenueber:*` – gegenüber, zugewandt
- `schraeg_zu:*` – schräg zum Objekt, ihm zugewandt (Sitzkreis)
- `seitlich:*` – seitlich vom Objekt
- `zwischen:*:*` – zwischen den beiden Objekten
- `nahe:*` – in der Nähe
- `fern:*` – möglichst weit weg

## Verbote

- `in_linie_tuer` – nicht in einer Linie mit der Tür
- `an_tuerwand` – nicht an der Wand mit der Tür
- `gegenueber_tuer` – nicht direkt gegenüber der Tür
- `fenster_dahinter` – nicht mit dem Rücken/Kopfteil am Fenster
- `fuesse_zur_tuer` – Fußende nicht zur Tür
- `ruecken_zur_tuer` – nicht mit dem Rücken zur Tür
- `fenster_davor` – nicht mit Blick direkt ins Fenster
- `nahe_tuer` – nicht direkt an der Tür
- `unter_balken` – nicht unter einem Balken
- `ueber_bett` – nicht über dem Bett
- `ueber_sitzplatz` – nicht über Sitzplätzen
- `ueber_kopf` – nicht über dem Kopf am Arbeitsplatz
- `sichtbar_vom_bett` – vom Bett aus nicht sichtbar
- `spiegelt_tuer` – spiegelt keine Tür
- `spiegelt_tv` – spiegelt keinen Bildschirm
- `spiegelt_herd` – spiegelt nicht den Herd
- `spiegelt_wc` – spiegelt nicht das WC
- `nahe_herd` – nicht direkt am Herd
- `stirnwand` – nicht an der Stirnwand eines langen Raums/Flurs
- `raummitte` – nicht frei in der Raummitte
- `an_wand` – nicht direkt an die Wand (Platz rundherum)
- `tischecke` – nicht an eine Tischecke
- `ecke_zum_bett` – keine Möbelecke zeigt aufs Bett
- `im_laufweg` – nicht im Laufweg (60 cm frei)
- `zentral` – nicht als Mittelpunkt des Raums
- `hoch_an_wand` – nicht hoch an der Wand
- `ueber_kamin` – nicht über dem Kamin
- `bildschirm_zur_tuer` – Bildschirm von der Tür aus nicht einsehbar
- `boden` – nicht auf dem Boden
- `nahe_bett` – nicht in der Nähe des Bettes
- `nahe_eingang` – nicht nahe dem Eingang
- `nahe_kueche` – nicht nahe der Küche/des Herds

## Fakten

- `raumtyp` – scan/angabe – einer von RAUMTYPEN
- `flaeche` – scan – Bodenfläche in m²
- `breite` – scan – kurze Seite in m
- `laenge` – scan – lange Seite in m
- `verhaeltnis` – scan – lange Seite / kurze Seite
- `deckenhoehe` – scan – in m (unbekannt: 2.5)
- `fenster` – scan – Anzahl Fenster
- `tueren` – scan – Anzahl Türen (ohne Schranktüren)
- `balken` – scan – Deckenbalken vorhanden (bool)
- `dachschraege` – scan – Dachschräge vorhanden (bool)
- `erkannt` – scan – feste Objekte, z. B. {'herd','spuele','kuehlschrank','wc','badewanne','dusche','waschtisch','kamin','treppe'}
- `tuer_in_wohnraum` – scan – Wohnungstür öffnet direkt in diesen Raum (bool)
- `tuer_fenster_gegenueber` – scan – eine Tür liegt genau gegenüber einem Fenster (bool)
- `personen` – angabe – Bewohner (1)
- `paar` – angabe – Paar teilt das Bett (False)
- `gaeste` – angabe – übliche Gäste gleichzeitig (2)
- `kinder` – angabe – Kinder im Zimmer (Kinderzimmer: 1)
- `tv` – angabe – Fernseher gewünscht (True)
- `pflanzenfreund` – angabe – Pflanzen auch im Schlafzimmer (False)
- `arbeitet_zuhause` – angabe – braucht Arbeitsplatz (False)
- `bildschirme` – angabe – Bildschirme am Arbeitsplatz (1)
- `kundenbesuch` – angabe – Kunden kommen ins Büro (False)
- `haustiere` – angabe – z. B. {'hund','katze','vogel','fisch'}
- `funktionen` – angabe – weitere Nutzungen im Raum, z. B. {'essen','arbeiten','schlafen'}
- `symbole` – angabe – Feng-Shui-Symbole erwünscht (False)
- `religioes` – angabe – religiöse Objekte vorhanden (False)
- `wasserobjekt` – angabe – Zimmerbrunnen/Aquarium erwünscht (False)
- `sofa_frei` – grundriss – Sofa ohne Wand dahinter
- `ruecken_zur_tuer` – grundriss – Arbeitsplatz mit Rücken zur Tür
- `bett_fuesse_zur_tuer` – grundriss – Fußende zeigt zur Tür
- `tisch_in_linie_haustuer` – grundriss – Esstisch in Linie mit Haustür
- `herd_spuele_nah` – grundriss/scan – Herd neben oder gegenüber von Spüle/Kühlschrank
- `wc_von_tuer_sichtbar` – grundriss/scan – WC von der Badtür aus sichtbar
- `plan` – intern – Objekte, die schon eingeplant sind (für Regeln wie „über dem Sideboard“)
