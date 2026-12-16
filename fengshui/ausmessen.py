"""
Möbel aus ihren 3D-Punkten ausmessen: Was ist zu sehen, was ist verdeckt, welches reale Maß steckt dahinter?

Der wichtigste Gedanke: Die Kante einer Maske ist nur dann die Kante des MÖBELS, wenn dahinter etwas Entfernteres
liegt. Liegt dort etwas Näheres (ein Schrank vor dem Bett) oder endet das Foto, geht das Möbel unsichtbar weiter.
Früher galt jede Maskenkante als Möbelkante – ein vom Schrank verdecktes Bett wurde 10–70 cm zu klein.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from .modell import VEKTOR_ROT, Moebel, Raum
from .moebelmasse import bett_daten, bett_kosten, bettmass

RAND_ANTEIL = 0.03            # je Seite so viel der Fläche als Messrauschen abschneiden (und wieder zurückrechnen)
BLICK_INS_INNERE = 0.006      # Anteil der Bildbreite: so weit innen wird die Tiefe des Möbels abgelesen
KANTE_NAEHER = (0.12, 0.05)   # Nachbar mindestens 12 cm bzw. 5 % näher an der Kamera → er verdeckt das Möbel
SEITE_NAH = 0.2               # m – Randpunkte so nah an einer Seite gehören zu ihr
SEITE_VERDECKT = 0.3          # ab diesem Anteil verdeckter Randpunkte gilt eine Seite als nicht sichtbar

BETT_KOPF_HOEHER = 0.12       # m – Kopfteil/Kissen ragen über die Matratze
BETT_AN_WAND = 0.6            # m – so nah an einer Wand = steht dort an (Messrauschen der Tiefe)
BETT_WAND_BUENDIG = 0.12      # m – näher als das: an die Wand schieben, ohne weiter nachzudenken
FAST_QUADRATISCH = 0.35       # Kostenunterschied längs/quer: darunter entscheiden die Maße allein nicht (Bett 180 × 200)
LAENGS_KURZ, LAENGS_LANG = 1.45, 1.7   # m – in Kopfteil-Richtung ganz sichtbar und kürzer / quer dazu länger: Bett steht längs
KISSEN_HOEHER = 0.06          # m – Kissen am einen Ende liegen so viel höher als das Fußende
NACHTTISCH_AM_KOPF = 1.0      # m – so weit neben/hinter dem Kopfende darf der Nachttisch gemessen werden
NACHTTISCH_TIEFE_MAX = 0.8    # m – steht er HINTER dem Ende, muss danach spätestens so bald die Wand kommen


def ausdehnung(pts: np.ndarray, gewicht: Optional[np.ndarray] = None,
               rand: float = RAND_ANTEIL) -> tuple[np.ndarray, np.ndarray]:
    """(kleinste, größte) Koordinate je Achse. Ein Pixel zeigt weit hinten viel mehr Fläche als vorn; ohne Gewicht
    schneiden Perzentile darum vor allem das HINTERE Ende ab. gewicht = Fläche je Pixel (∝ Entfernung³ auf einer
    waagrechten Ebene). Das abgeschnittene Stück wird wieder zugerechnet, sonst ist jedes Möbel 4–6 % zu klein."""
    w = np.ones(len(pts)) if gewicht is None else np.asarray(gewicht, float)
    lo, hi = np.zeros(2), np.zeros(2)
    for a in (0, 1):
        o = np.argsort(pts[:, a])
        c = np.cumsum(w[o])
        c /= c[-1]
        x = pts[o, a]
        l_, h_ = float(x[np.searchsorted(c, rand)]), float(x[min(np.searchsorted(c, 1 - rand), len(x) - 1)])
        plus = (h_ - l_) * rand / (1 - 2 * rand)
        # nie über echte Punkte hinaus raten (schmale Möbel, wenig Rauschen)
        lo[a], hi[a] = max(l_ - plus, float(x[0])), min(h_ + plus, float(x[-1]))
    return lo, hi


@dataclass
class Sichtbar:
    """Anteil nicht sichtbarer Randpunkte je Seite: (Achse 0/1, Seite 0 = klein / 1 = groß) → 0..1."""
    anteile: dict = field(default_factory=dict)

    def verdeckt(self, achse: int, seite: int) -> bool:
        return self.anteile.get((achse, seite), 0.0) >= SEITE_VERDECKT

    def achse_verdeckt(self, achse: int) -> bool:
        return self.verdeckt(achse, 0) or self.verdeckt(achse, 1)


def maskenrand(maske: np.ndarray, tiefe: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Randpixel der Maske: (u, v, verdeckt?) – verdeckt = dort liegt etwas Näheres davor oder das Foto endet."""
    import cv2
    H, W = maske.shape
    r = max(3, int(round(BLICK_INS_INNERE * W)))
    m = maske.astype(np.uint8)
    innen = cv2.erode(m, np.ones((2 * r + 1, 2 * r + 1), np.uint8), borderValue=1)
    if innen.sum() < 20:
        innen = m
    # jedem Pixel außerhalb den nächsten inneren Pixel zuordnen; abgelesen wird in einem Ring knapp außerhalb
    _, marken = cv2.distanceTransformWithLabels(1 - innen, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    iy, ix = np.nonzero(innen)
    nr = np.zeros(int(marken.max()) + 1, int)
    nr[marken[iy, ix]] = np.arange(len(iy))
    aussen = cv2.dilate(m, np.ones((2 * r + 1, 2 * r + 1), np.uint8))
    naechst = cv2.dilate(m, np.ones((r, r), np.uint8))
    ry, rx = np.nonzero((aussen > 0) & (naechst == 0))
    k = nr[marken[ry, rx]]
    uv_u, uv_v = [ix[k]], [iy[k]]
    z_m, z_n = tiefe[iy[k], ix[k]], tiefe[ry, rx]
    verdeckt = [z_n < z_m - np.maximum(KANTE_NAEHER[0], KANTE_NAEHER[1] * z_m)]
    for sel in (np.nonzero(m[:, :3].any(1))[0], np.nonzero(m[:, -3:].any(1))[0]):     # linker / rechter Bildrand
        links = len(uv_u) == 1
        uv_u.append(np.full(len(sel), 2 if links else W - 3))
        uv_v.append(sel)
        verdeckt.append(np.ones(len(sel), bool))
    unten = np.nonzero(m[-3:, :].any(0))[0]
    uv_u.append(unten)
    uv_v.append(np.full(len(unten), H - 3))
    verdeckt.append(np.ones(len(unten), bool))
    return np.concatenate(uv_u), np.concatenate(uv_v), np.concatenate(verdeckt)


def sichtbarkeit(rand_xy: np.ndarray, verdeckt: np.ndarray, lo: np.ndarray, hi: np.ndarray) -> Sichtbar:
    """Ordnet die Randpunkte (Grundriss-Koordinaten) den vier Seiten des Möbels zu."""
    s = Sichtbar()
    ausd = hi - lo
    for a in (0, 1):
        nah_m = min(SEITE_NAH, 0.3 * max(ausd[a], 0.1))
        for seite, grenze in ((0, lo[a]), (1, hi[a])):
            nah = np.abs(rand_xy[:, a] - grenze) < nah_m
            # auch Randpunkte jenseits der Grenze (Rauschen) gehören dazu
            nah |= (rand_xy[:, a] < grenze) if seite == 0 else (rand_xy[:, a] > grenze)
            if nah.sum() >= 5:
                s.anteile[(a, seite)] = float(verdeckt[nah].mean())
    return s


# ---------------------------------------------------------------------------------------------- Bett
@dataclass
class BettLage:
    """Bett in Raumkoordinaten, noch ohne Wände: darf über den Raum hinausragen (dann ist der Raum zu klein geschätzt)."""
    achse: int                    # Längsachse: 0 = x, 1 = y
    kopf: int                     # Kopfende auf der kleinen (0) oder großen (1) Seite der Längsachse
    von: np.ndarray               # kleinste Ecke (x, y)
    bis: np.ndarray               # größte Ecke (x, y)
    matratze: tuple
    grund: str                    # woran das Kopfende erkannt wurde
    kopf_belegt: bool = False     # zwischen Kopfende und Wand steht etwas (Nachttisch)
    richtung_unsicher: bool = False   # in beide Richtungen verdeckt und kein Kopfteil: längs oder quer ist offen
    breite_unsicher: bool = False     # die Breite ist nur teilweise zu sehen

    @property
    def laenge(self) -> float:
        return float(self.bis[self.achse] - self.von[self.achse])

    @property
    def breite(self) -> float:
        q = 1 - self.achse
        return float(self.bis[q] - self.von[q])


def bett_lage(pts: np.ndarray, pts_h: np.ndarray, L: tuple[float, float], kam_pos, blick,
              sicht: Optional[Sichtbar] = None, gewicht: Optional[np.ndarray] = None, nachttische=(),
              kinderzimmer: bool = False, ursprung=(0.0, 0.0), offene_waende=()) -> Optional[BettLage]:
    """Bett aus seinen 3D-Punkten: Längsachse, Kopfende, reale Größe.

    Längsachse:  ein Ende ragt deutlich höher (Kopfteil) → dort ist der Kopf; sonst die Achse, zu der ein reales Bett
                 am besten passt (2,0 m lang, 0,8–2,0 m breit) – verdeckte Seiten dürfen kürzer gemessen sein.
    Kopfende:    Kopfteil, sonst Nachttisch daneben, sonst Ende an einer Wand, sonst das Ende weg von der Kamera.
    Größe:       moebelmasse.bettmass – reale Matratzen statt Rohmessung.
    ursprung/L:  Lage der Wände (kleine Ecke, Raumgröße); offene_waende: {(Achse, Seite)} – nur geschätzt, begrenzen nichts."""
    sicht = sicht or Sichtbar()
    lo, hi = ausdehnung(pts, gewicht)
    ausd = hi - lo
    if ausd.max() < 0.8:
        return None
    wand_lo, wand_hi = np.asarray(ursprung, float), np.asarray(ursprung, float) + np.asarray(L, float)
    matratze_h = float(np.median(pts_h))

    def kennzahlen(ax, seite):              # Höhe am Ende, Wandabstand, Kameraabstand
        rand = min(0.4, ausd[ax] / 3)
        if seite == 0:
            nah, wand_ab, pos = pts[:, ax] < lo[ax] + rand, lo[ax] - wand_lo[ax], lo[ax]
        else:
            nah, wand_ab, pos = pts[:, ax] > hi[ax] - rand, wand_hi[ax] - hi[ax], hi[ax]
        h = float(np.percentile(pts_h[nah], 90)) if nah.sum() >= 5 else matratze_h
        return h, float(wand_ab), abs(pos - kam_pos[ax])

    def nachttisch_bei(ax, seite) -> tuple[bool, bool]:
        """(steht einer am Ende?, steht er DAHINTER – also zwischen Bett und Wand?)"""
        q = 1 - ax
        wand_ab = kennzahlen(ax, seite)[1]
        for n in nachttische:
            raus = (lo[ax] - n[ax]) if seite == 0 else (n[ax] - hi[ax])
            if -0.5 < raus < NACHTTISCH_AM_KOPF and lo[q] - 0.7 < n[q] < hi[q] + 0.7:
                # Hinter dem Ende (statt daneben) ist es nur ein Nachttisch, wenn gleich dahinter die Wand kommt –
                # sonst ist es ein Hocker oder eine Bank am Fußende, und das Bett würde verkehrt herum gedreht.
                if raus > 0.1 and lo[q] - 0.3 < n[q] < hi[q] + 0.3 and wand_ab > raus + NACHTTISCH_TIEFE_MAX:
                    continue
                return True, raus > 0.1 and lo[q] - 0.3 < n[q] < hi[q] + 0.3
        return False, False

    def kopf_belege(ax, seite) -> int:
        """Was spricht dafür, dass an diesem Ende der Kopf liegt? Nachttisch SEITLICH neben dem Ende zählt am meisten."""
        q, ende, n_ = 1 - ax, (lo, hi)[seite][ax], 0
        for n in nachttische:
            neben = max(lo[q] - n[q], n[q] - hi[q])
            if -0.1 < neben < 0.7 and abs(n[ax] - ende) < 0.6:
                n_ += 2
        if enden[(ax, seite)][0] - enden[(ax, 1 - seite)][0] >= KISSEN_HOEHER:
            n_ += 1
        if enden[(ax, seite)][1] < 0.25 and enden[(ax, 1 - seite)][1] > 0.4:
            n_ += 1
        return n_

    enden = {(ax, sd): kennzahlen(ax, sd) for ax in (0, 1) for sd in (0, 1)}
    hoechstes = max(enden, key=lambda k: enden[k][0])
    rest = [enden[k][0] for k in enden if k != hoechstes]
    verd = [sicht.achse_verdeckt(0), sicht.achse_verdeckt(1)]
    offen = False
    ax = hoechstes[0]
    # Ein Polster oder Brett an der LÄNGSWAND ist kein Kopfteil: Ist das Bett in dieser Richtung ganz zu sehen und viel zu
    # kurz, quer dazu aber so lang wie ein Bett, steht es längs (WG-Zimmer: 1,93 × 1,01 m gemessen → „180×200“ daraus gemacht).
    laengspolster = not verd[ax] and ausd[ax] < LAENGS_KURZ and ausd[1 - ax] > LAENGS_LANG
    if enden[hoechstes][0] - float(np.median(rest)) >= BETT_KOPF_HOEHER and not laengspolster:
        (a, kopf), grund = hoechstes, "Kopfteil"
    else:
        kosten = [bett_kosten(float(ausd[ax]), float(ausd[1 - ax]), verd[ax], verd[1 - ax]) for ax in (0, 1)]
        offen = verd[0] and verd[1]         # nur eine Ecke des Betts im Bild: die Person muss es sagen
        if abs(kosten[0] - kosten[1]) < 0.05:   # beide möglich: fast immer wird vom Fußende her fotografiert
            a = int(np.argmax(np.abs(blick)))
        else:
            a = int(np.argmin(kosten))
        eindeutig = None
        # Fast quadratisch: gemessen wird leicht die falsche Achse. Nachttische, Kissen und Wand sagen mehr – zwei
        # Nachttische links und rechts vom selben Ende sogar dann, wenn die Maße eher für die andere Achse sprechen.
        belege = sorted(((kopf_belege(*k), k) for k in enden), reverse=True)
        noetig = 2 if abs(kosten[0] - kosten[1]) < FAST_QUADRATISCH else 4
        if belege[0][0] >= noetig and belege[0][0] > belege[1][0]:
            eindeutig = belege[0][1]
            a = eindeutig[0]
        e0, e1 = enden[(a, 0)], enden[(a, 1)]
        n0, n1 = nachttisch_bei(a, 0)[0], nachttisch_bei(a, 1)[0]
        if eindeutig is not None:
            kopf, grund, offen = eindeutig[1], "Nachttisch, Kissen und Wand", False
        elif n0 != n1:
            kopf, grund, offen = (0 if n0 else 1), "Nachttisch", False
        elif min(e0[1], e1[1]) < BETT_AN_WAND and abs(e0[1] - e1[1]) > 0.4:
            kopf, grund = (0 if e0[1] < e1[1] else 1), "Wand"
        else:
            kopf, grund = (0 if e0[2] > e1[2] else 1), "Blickrichtung"
    q = 1 - a

    def anlegen(ax, mass):
        """Reale Länge so auf die Messung legen, dass SICHTBARE Kanten bleiben, wo sie sind."""
        v0, v1 = sicht.verdeckt(ax, 0), sicht.verdeckt(ax, 1)
        if v0 == v1:                        # beide sichtbar oder beide verdeckt
            if mass <= ausd[ax] + 0.1 or v0:
                return (lo[ax] + hi[ax] - mass) / 2
            # beide „sichtbar“, aber zu kurz gemessen: das kameranahe Ende ist das verlässlichere
            v0 = abs(lo[ax] - kam_pos[ax]) > abs(hi[ax] - kam_pos[ax])
        return hi[ax] - mass if v0 else lo[ax]

    platz = None
    if verd[q] and (q, 0 if sicht.verdeckt(q, 0) else 1) not in offene_waende:   # so breit kann das Bett zur verdeckten Seite hin höchstens sein
        platz = float(hi[q] - wand_lo[q]) if sicht.verdeckt(q, 0) else float(wand_hi[q] - lo[q])
        if platz - ausd[q] > BETT_AN_WAND:  # weit weg von der Wand: nichts darüber bekannt
            platz = None
    m = bettmass(float(ausd[a]), float(ausd[q]), verd[a], verd[q], kinderzimmer, platz)
    von = np.zeros(2)
    von[a], von[q] = anlegen(a, m.laenge), anlegen(q, m.breite)
    bis = von.copy()
    bis[a] += m.laenge
    bis[q] += m.breite
    return BettLage(a, kopf, von, bis, m.matratze, grund, nachttisch_bei(a, kopf)[1], offen,
                    bool(verd[q]) and float(ausd[q]) < m.matratze[0] - 0.1)


def bett_ausrichten(pts: np.ndarray, pts_h: np.ndarray, raum: Raum, kam_pos, blick, name: str, hoehe_m: float,
                    sicht: Optional[Sichtbar] = None, gewicht: Optional[np.ndarray] = None, nachttische=(),
                    an_wand: bool = True, offene_waende=()) -> Optional[Moebel]:
    """Bett als Möbel im Raum. an_wand=True schiebt es an Wände, die höchstens BETT_AN_WAND entfernt sind; False
    überlässt größere Lücken foto3d.luecken_schliessen (dort entscheidet die Perspektive, ob die Wand oder das Bett
    falsch liegt). Gibt None zurück, wenn zu wenig vom Bett zu sehen ist."""
    L = (raum.breite, raum.tiefe)
    b = bett_lage(pts, pts_h, L, kam_pos, blick, sicht, gewicht, nachttische, raum.raumtyp == "kinderzimmer",
                  offene_waende=offene_waende)
    if b is None:
        return None
    nah = BETT_AN_WAND if an_wand else BETT_WAND_BUENDIG
    von, bis = b.von.copy(), b.bis.copy()
    for ax in (0, 1):
        d_lo, d_hi = von[ax], L[ax] - bis[ax]
        schub = 0.0
        if ax == b.achse:
            d, s = (d_lo, -1) if b.kopf == 0 else (d_hi, 1)
            if not b.kopf_belegt and abs(d) < nah:
                schub = s * d
        else:
            d, s = (d_lo, -1) if d_lo <= d_hi else (d_hi, 1)
            if d < nah:
                schub = s * d
        von[ax] += schub
        bis[ax] += schub
        if bis[ax] > L[ax]:
            von[ax], bis[ax] = von[ax] - (bis[ax] - L[ax]), L[ax]
        if von[ax] < 0:
            von[ax], bis[ax] = 0.0, bis[ax] - von[ax]
    s_kopf = -1 if b.kopf == 0 else 1
    fuss = (-s_kopf, 0) if b.achse == 0 else (0, -s_kopf)
    lo_h, _, hi_h = bett_daten()["liegehoehe"]
    mo = Moebel("bett", round(b.breite, 2), round(b.laenge, 2), round(float(np.clip(hoehe_m, lo_h, hi_h)), 2), name=name)
    mo.rot = VEKTOR_ROT[fuss]
    mo.x, mo.y = float((von[0] + bis[0]) / 2), float((von[1] + bis[1]) / 2)
    mo.notiz = f"Matratze {b.matratze[0] * 100:.0f}×{b.matratze[1] * 100:.0f}, Kopfende erkannt an: {b.grund}"
    mo.unsicher = tuple(t for t, u in (("richtung", b.richtung_unsicher), ("breite", b.breite_unsicher)) if u)
    return mo


# ---------------------------------------------------------------------------------------------- alle anderen Möbel
def _anlegen(lo: float, hi: float, mass: float, v0: bool, v1: bool, kam: float) -> tuple[float, float]:
    """Strecke der Länge `mass` auf die Messung [lo, hi] legen: sichtbare Enden bleiben, verdeckte werden verlängert."""
    if v0 == v1 and (v0 or mass <= hi - lo + 0.1):
        m = (lo + hi) / 2
        return m - mass / 2, m + mass / 2
    if v0 == v1:                                   # zu kurz gemessen: das kameranahe Ende ist verlässlicher
        v0 = abs(lo - kam) > abs(hi - kam)
    return (hi - mass, hi) if v0 else (lo, lo + mass)


LAENGLICH = 1.8            # Breite : Tiefe, ab der ein Möbel eine klare lange Seite hat (Sofa, Kommode, Schreibtisch …)
WAND_NAH = 0.6             # m – so nah muss die andere Wand sein, um für die nächste einzuspringen


def passende_wand(typ: str, wand: str, lo, hi, raum: Raum) -> str:
    """Die nächste Wand ist nicht immer die richtige: Ein Sofa an der Seitenwand, das vorne aus dem Bild läuft, liegt mit
    seiner Mitte oft näher an der hinteren Wand. Es wäre dann 1,6 m TIEF – das gibt es nicht. Dann gilt die Wand, an der
    die lange sichtbare Seite wirklich entlangläuft."""
    from .moebelmasse import masse
    m = masse(typ)
    if m is None or m.breite.typisch < LAENGLICH * m.tiefe.typisch:
        return wand
    a = 0 if wand in ("unten", "oben") else 1
    ausd = np.asarray(hi) - np.asarray(lo)
    if ausd[1 - a] <= m.tiefe.gross or ausd[1 - a] <= ausd[a] + 0.2:
        return wand
    L = raum.breite if a == 0 else raum.tiefe
    frei = {("links", "unten")[a]: float(lo[a]), ("rechts", "oben")[a]: float(L - hi[a])}
    beste = min(frei, key=frei.get)
    return beste if frei[beste] < WAND_NAH else wand


def moebel_ausrichten(typ: str, lo, hi, sicht: Sichtbar, raum: Raum, kam_pos, wand: Optional[str], rot_an_wand: int,
                      hoehe: float, kamerahoehe: float, name: str, standard: tuple[float, float, float]) -> Moebel:
    """Bodenmöbel (außer Bett) aus der sichtbaren Ausdehnung. wand = Wand, an der es steht, oder None (frei).
    breite/tiefe werden getrennt behandelt: die Breite sieht man von vorn, die Tiefe nur, wenn die Oberseite im Blick
    ist (Möbel niedriger als die Kamera) – sonst zeigt das Foto bloß die Front und die Messung ist eine Untergrenze."""
    from .moebelmasse import Spanne, mass_aus_messung, masse
    m = masse(typ)
    b_sp = m.breite if m else Spanne(0.6 * standard[0], standard[0], 1.8 * standard[0])
    t_sp = m.tiefe if m else Spanne(0.6 * standard[1], standard[1], 1.5 * standard[1])
    ausd = np.asarray(hi) - np.asarray(lo)
    oben_sichtbar = hoehe < kamerahoehe - 0.2
    L = (raum.breite, raum.tiefe)
    if wand is not None:
        a = 0 if wand in ("unten", "oben") else 1
    else:
        a = int(np.argmax(ausd))                   # frei: die lange Seite ist die Breite
    q = 1 - a
    breite = mass_aus_messung(float(ausd[a]), b_sp, sicht.achse_verdeckt(a))
    tiefe = mass_aus_messung(float(ausd[q]), t_sp, not oben_sichtbar or sicht.achse_verdeckt(q))
    va, ba = _anlegen(float(lo[a]), float(hi[a]), breite, sicht.verdeckt(a, 0), sicht.verdeckt(a, 1), kam_pos[a])
    va = float(np.clip(va, 0.0, max(L[a] - breite, 0.0)))
    if wand is not None:
        gross = wand in ("oben", "rechts")
        vq = L[q] - tiefe if gross else 0.0
        rot = rot_an_wand
        front = (q, 1, float(lo[q])) if gross else (q, 0, float(hi[q]))
    else:
        # Rückseite liegt von der Kamera weg: das nahe Ende ist zu sehen
        hinten_gross = lo[q] + hi[q] > 2 * kam_pos[q]
        vq, _ = _anlegen(float(lo[q]), float(hi[q]), tiefe, not hinten_gross, hinten_gross, kam_pos[q])
        vq = float(np.clip(vq, 0.0, max(L[q] - tiefe, 0.0)))
        rot = VEKTOR_ROT[((0, -1) if hinten_gross else (0, 1)) if q == 1 else ((-1, 0) if hinten_gross else (1, 0))]
    mo = Moebel(typ, round(breite, 2), round(tiefe, 2), round(hoehe, 2), name=name, rund=typ in ("pflanze", "kaktus"))
    if wand is not None:
        mo.gemessene_front = front                 # (Achse, Wandseite, Koordinate): belegt, wo die Wand sein muss
    mo.rot = rot
    mitte = [0.0, 0.0]
    mitte[a], mitte[q] = va + breite / 2, vq + tiefe / 2
    mo.x, mo.y = mitte
    if breite > ausd[a] + 0.02:
        mo.sichtbar_bereich = (a, float(lo[a]), float(hi[a]))      # ergänzter Teil darf gekürzt werden
    unsicher = [t for t, v in (("Breite", sicht.achse_verdeckt(a)), ("Tiefe", sicht.achse_verdeckt(q))) if v]
    if unsicher:
        mo.notiz = f"{' und '.join(unsicher)} teilweise verdeckt – auf ein übliches Maß ergänzt"
        # wie beim Bett vermerken: sonst gilt das Standardmaß (Schrank 1,50 m) als gemessen, und niemand fragt nach
        mo.unsicher = tuple(t.lower() for t in unsicher)
    return mo
