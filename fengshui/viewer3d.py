"""3D-Ansicht zum Drehen: Layout (heute und Vorschlag) → eigenständige HTML-Seite mit Three.js.

Die Seite braucht keine Installation – Doppelklick öffnet sie im Browser (three.js wird aus dem Netz geladen).
Raum, Fenster, Türen und Möbel kommen 1:1 aus dem `Layout`; die Möbel werden als einfache, prozedurale
Modelle gezeichnet (Bett mit Kissen, Sofa mit Lehne, Tisch mit Beinen …). Beim Umschalten „Heute ↔ Vorschlag“
gleiten die Möbel an ihren neuen Platz – so sieht man auf einen Blick, was sich ändert.

    from fengshui.viewer3d import viewer_speichern
    viewer_speichern("zimmer_3d.html", ist, neu, score_heute=41, score_vorschlag=63, aenderungen=aenderungen)
"""
from __future__ import annotations

import html
import json
import math
from typing import Iterable, Optional

from .modell import Layout

THREE_CDN = "https://cdn.jsdelivr.net/npm/three@0.170.0/"


# ---------------------------------------------------------------------------------------------- Daten
def _runde(w: float) -> float:
    return round(float(w), 3)


def raum_daten(layout: Layout) -> dict:
    r = layout.raum
    d = {"breite": _runde(r.breite), "tiefe": _runde(r.tiefe), "hoehe": _runde(r.hoehe or 2.5),
         "raumtyp": r.raumtyp, "name": r.name,
         "oeffnungen": [{"typ": o.typ, "wand": o.wand, "von": _runde(o.von), "breite": _runde(o.breite),
                         "bruestung": _runde(o.bruestung), "hoehe": _runde(o.hoehe),
                         "haupttuer": bool(getattr(o, "haupttuer", False))} for o in r.oeffnungen],
         "balken": [[_runde(b.x1), _runde(b.y1), _runde(b.x2), _runde(b.y2)] for b in (r.balken or [])],
         "schraege": None,
         "umriss": [[_runde(x), _runde(y)] for x, y in (getattr(r, "umriss", None) or [])]}
    if r.schraege is not None:
        s = r.schraege
        d["schraege"] = {"wand": s.wand, "hoehe_niedrig": _runde(s.hoehe_niedrig), "laenge": _runde(s.laenge)}
    return d


def _braucht_stuhl(m, layout: Layout) -> bool:
    """Schreibtisch ohne eigenen Stuhl in der Liste: Die Ansicht zeichnet einen dazu (wie der Grundriss)."""
    return m.typ == "schreibtisch" and not any(
        k.typ in ("stuhl", "buerostuhl") and math.hypot(k.x - m.x, k.y - m.y) < 1.2 for k in layout.moebel)


def moebel_daten(layout: Layout) -> list[dict]:
    return [{"typ": m.typ, "name": m.name or m.typ, "x": _runde(m.x), "y": _runde(m.y), "rot": int(m.rot) % 360,
             "breite": _runde(m.breite), "tiefe": _runde(m.tiefe), "hoehe": _runde(m.hoehe),
             "rund": bool(m.rund), "wand": bool(m.ist_wandobjekt), "decke": bool(m.ist_deckenobjekt),
             "stuhl": _braucht_stuhl(m, layout)}
            for m in layout.moebel]


def _eindeutige_namen(layout: Optional[Layout]) -> None:
    """Gleiche Namen (zwei „Stuhl“) bekommen eine Nummer, damit heute/Vorschlag sauber zugeordnet werden."""
    if layout is None:
        return
    gesehen: dict = {}
    for m in layout.moebel:
        n = m.name or m.typ
        if n in gesehen:
            gesehen[n] += 1
            m.name = f"{n} {gesehen[n]}"
        else:
            gesehen[n] = 1


def bewegte_moebel(heute: Layout, vorschlag: Layout, schwelle: float = 0.05) -> list[str]:
    """Namen der Möbel, die im Vorschlag woanders stehen oder gedreht sind (größte Wege zuerst)."""
    alt = {m.name or m.typ: m for m in heute.moebel}
    wege = []
    for m in vorschlag.moebel:
        a = alt.get(m.name or m.typ)
        if a is None:
            continue
        weg = math.hypot(m.x - a.x, m.y - a.y)
        if weg > schwelle or (m.rot - a.rot) % 360:
            wege.append((weg, m.name or m.typ))
    return [n for _, n in sorted(wege, key=lambda t: -t[0])]


def kamera_aus_vermessung(v) -> Optional[dict]:
    """Standort und Blickrichtung der Fotokamera im Grundriss (für die Ansicht „Wie im Foto“)."""
    try:
        (x, y), (bx, by) = v.kamera_pos, v.kamera_blick
        return {"x": _runde(x), "y": _runde(y), "h": _runde(getattr(v, "kamerahoehe", 1.4) or 1.4),
                "bx": _runde(bx), "by": _runde(by)}
    except Exception:
        return None


def szene_daten(heute: Layout, vorschlag: Optional[Layout] = None, *, titel: str = "",
                untertitel: str = "", score_heute: Optional[float] = None,
                score_vorschlag: Optional[float] = None, kamera=None,
                aenderungen: Optional[Iterable] = None, neu_text: str = "Vorschlag",
                heute_text: str = "Heute", nummern: Optional[dict] = None) -> dict:
    """Alles, was die Seite braucht, als JSON-taugliches dict. nummern: Möbelname → Nummer (Einkaufsliste, Grundriss)."""
    heute, vorschlag = heute.kopie(), (vorschlag.kopie() if vorschlag is not None else None)
    _eindeutige_namen(heute)
    _eindeutige_namen(vorschlag)
    if kamera is not None and not isinstance(kamera, dict):
        kamera = kamera_aus_vermessung(kamera)
    schritte = []
    if vorschlag is not None:
        texte = {}
        for a in aenderungen or []:
            name = getattr(a, "name", None)
            if name:
                texte[name] = a.text() if hasattr(a, "text") else str(a)
        alt_namen = {m.name for m in heute.moebel}
        bewegt = bewegte_moebel(heute, vorschlag)
        # Gibt es eine Änderungsliste, zählt nur sie: ein um 5 cm an die Wand gerückter Schrank ist kein eigener Schritt
        reihe = [n for n in texte if n in bewegt] + ([] if texte else bewegt)
        for nr, name in enumerate(reihe, 1):
            schritte.append({"nr": nr, "name": name, "text": texte.get(name, f"{name} umstellen")})
        for m in vorschlag.moebel:
            if m.name not in alt_namen:
                schritte.append({"nr": (nummern or {}).get(m.name, len(schritte) + 1), "name": m.name,
                                 "text": f"{m.name} neu dazu", "neu": True})
        if nummern:
            schritte.sort(key=lambda s: s["nr"])
    return {"titel": titel or "3D-Ansicht", "untertitel": untertitel,
            "heute": {"raum": raum_daten(heute), "moebel": moebel_daten(heute)},
            "vorschlag": ({"raum": raum_daten(vorschlag), "moebel": moebel_daten(vorschlag)}
                          if vorschlag is not None else None),
            "score_heute": None if score_heute is None else round(float(score_heute)),
            "score_vorschlag": None if score_vorschlag is None else round(float(score_vorschlag)),
            "kamera": kamera, "schritte": schritte, "neu_text": neu_text, "heute_text": heute_text}


# ---------------------------------------------------------------------------------------------- HTML
def viewer_html(heute: Layout, vorschlag: Optional[Layout] = None, *, three_url: str = THREE_CDN,
                **kw) -> str:
    """Eigenständige HTML-Seite (eine Datei) mit der drehbaren 3D-Ansicht."""
    daten = json.dumps(szene_daten(heute, vorschlag, **kw), ensure_ascii=False).replace("</", "<\\/")
    titel = html.escape(kw.get("titel") or "3D-Ansicht")
    basis = three_url if three_url.endswith("/") else three_url + "/"
    return (_SEITE.replace("__TITEL__", titel).replace("__DATEN__", daten)
            .replace("__THREE__", basis + "build/three.module.js")
            .replace("__ADDONS__", basis + "examples/jsm/"))


def viewer_speichern(pfad: str, heute: Layout, vorschlag: Optional[Layout] = None, **kw) -> str:
    with open(pfad, "w", encoding="utf-8") as f:
        f.write(viewer_html(heute, vorschlag, **kw))
    return pfad


def als_iframe(seite: str, hoehe: int = 560) -> str:
    """Zum Einbetten in Gradio (gr.HTML): die Seite läuft im eigenen iframe, damit ihre Skripte laufen."""
    return (f'<iframe srcdoc="{html.escape(seite, quote=True)}" style="width:100%;height:{hoehe}px;border:0;'
            f'border-radius:14px;background:#f6f3ee" allow="fullscreen" loading="lazy"></iframe>')


_SEITE = r"""<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITEL__</title>
<link rel="icon" href="data:,">
<style>
  :root { --tinte:#2b2b2b; --grau:#6b6b6b; --linie:#e4ded4; --papier:#f6f3ee; --akzent:#1f7a5c; --alt:#c0392b; }
  * { box-sizing: border-box; }
  html, body { margin:0; height:100%; background:var(--papier); color:var(--tinte);
    font: 14px/1.4 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; overflow:hidden; }
  #buehne { position:fixed; inset:0; }
  canvas { display:block; outline:none; }
  .karte { position:absolute; background:rgba(255,255,255,.92); border:1px solid var(--linie);
    border-radius:12px; box-shadow:0 4px 18px rgba(60,40,20,.08); backdrop-filter: blur(6px); }
  #kopf { top:14px; left:14px; padding:12px 16px; max-width:min(440px, calc(100vw - 28px)); }
  #kopf h1 { font-size:17px; margin:0 0 2px; }
  #kopf .unter { color:var(--grau); font-size:12.5px; }
  #kopf .score { margin-top:6px; font-size:13px; }
  #kopf .score b { font-size:15px; }
  #modus { top:14px; right:14px; padding:4px; display:flex; gap:4px; }
  button { font:inherit; border:0; background:transparent; color:var(--tinte); padding:7px 12px;
    border-radius:8px; cursor:pointer; white-space:nowrap; }
  button:hover { background:#efe9df; }
  button.an { background:var(--tinte); color:#fff; }
  button:focus-visible { outline:2px solid var(--akzent); outline-offset:1px; }
  #ansichten { left:50%; transform:translateX(-50%); bottom:14px; padding:4px; display:flex; gap:2px;
    flex-wrap:wrap; justify-content:center; max-width:calc(100vw - 28px); }
  #schritte { top:72px; right:14px; width:min(300px, calc(100vw - 28px)); padding:10px 12px;
    max-height:calc(100vh - 160px); overflow:auto; }
  #schritte h2 { font-size:13px; margin:0 0 6px; color:var(--grau); font-weight:600; }
  #schritte ol { list-style:none; margin:0; padding:0; }
  #schritte li { display:flex; gap:8px; padding:5px 2px; border-top:1px solid #f0ebe3; cursor:pointer; }
  #schritte li:first-child { border-top:0; }
  #schritte li:hover { background:#faf7f2; }
  .nr { flex:none; width:22px; height:22px; border-radius:50%; background:var(--akzent); color:#fff;
    font-weight:700; font-size:12px; display:grid; place-items:center; }
  #schritte .txt { font-size:12.5px; }
  #schritte .optionen { margin-top:8px; padding-top:8px; border-top:1px solid var(--linie); font-size:12.5px;
    color:var(--grau); display:grid; gap:4px; }
  #schritte label { cursor:pointer; }
  #kopf .hilfe { margin-top:6px; font-size:11px; color:#9a9387; }
  #schritte .kopfzeile { display:flex; justify-content:space-between; align-items:center; gap:8px; }
  #schritte .zu { padding:2px 8px; font-size:12px; color:var(--grau); }
  #schritte.eingeklappt ol, #schritte.eingeklappt .optionen { display:none; }
  #schritte li.aktiv { background:#eef6f2; }
  .etikett { position:absolute; transform:translate(-50%, -100%); pointer-events:none; white-space:nowrap;
    font-size:12px; font-weight:600; padding:3px 8px; border-radius:999px; background:rgba(255,255,255,.9);
    color:var(--tinte); border:1px solid var(--linie); }
  .etikett.bewegt { background:var(--akzent); color:#fff; border-color:#fff; }
  .etikett small { opacity:.65; font-weight:500; }
  .etikett .n { display:inline-block; margin-right:5px; font-weight:800; }
  #fehler { position:absolute; inset:0; display:none; place-items:center; text-align:center; padding:30px;
    color:var(--grau); pointer-events:none; }
  /* schmal (Spalte neben dem Grundriss): Umschalter oben, Titelkarte darunter – sonst verdeckt eine die andere */
  @media (max-width: 860px) { #kopf { top:64px; padding:8px 12px; max-width:min(300px, calc(100vw - 28px)); } #kopf h1 { font-size:15px; }
    #modus { left:14px; right:auto; } #schritte { display:none; } #kopf .hilfe { display:none; } }
</style>
<script type="importmap">
{ "imports": { "three": "__THREE__", "three/addons/": "__ADDONS__" } }
</script>
</head>
<body>
<div id="buehne"></div>
<div id="etiketten"></div>
<div id="kopf" class="karte"><h1></h1><div class="unter"></div><div class="score"></div>
<div class="hilfe">Ziehen = drehen · Scrollen = zoomen · rechte Maustaste = schieben</div></div>
<div id="modus" class="karte"></div>
<div id="schritte" class="karte"></div>
<div id="ansichten" class="karte"></div>
<div id="fehler"></div>
<script type="application/json" id="daten">__DATEN__</script>
<script type="module">
const D = JSON.parse(document.getElementById('daten').textContent);
let THREE, OrbitControls;
try {
  THREE = await import('three');
  ({ OrbitControls } = await import('three/addons/controls/OrbitControls.js'));
} catch (e) {
  const f = document.getElementById('fehler');
  f.style.display = 'grid';
  f.innerHTML = '<div><b>Die 3D-Ansicht konnte nicht geladen werden.</b><br>Sie braucht beim ersten Öffnen ' +
    'eine Internetverbindung (lädt three.js).<br><small>' + String(e).replace(/</g, '&lt;') + '</small></div>';
  throw e;
}

// ------------------------------------------------------------------ Grundlagen
const R = D.heute.raum;
const B = R.breite, T = R.tiefe, H = R.hoehe;
const P = (x, y, h) => new THREE.Vector3(x, h, -y);           // Grundriss (x, y) + Höhe → three.js
const buehne = document.getElementById('buehne');
// Rechnet nebenan die Foto-KI auf derselben Grafikkarte, nimmt der Browser der Seite manchmal die Zeichenfläche weg
// (weiß, trauriges Gesicht oben links) und gibt sie nicht immer zurück. Dann eine neue anlegen, bis es klappt.
let renderer = null, verluste = 0, wachBis = 0;
const wach = () => { wachBis = performance.now() + 3000; };          // nur zeichnen, wenn sich etwas bewegen kann: schont die Karte
for (const e of ['pointerdown', 'pointermove', 'wheel', 'keydown', 'click', 'change', 'resize'])
  window.addEventListener(e, wach, { capture: true, passive: true });
const weg = () => !renderer || renderer.getContext().isContextLost();
function neueZeichenflaeche() {
  const sparsam = verluste > 1;                                      // zweiter Verlust: weniger Grafikspeicher brauchen
  const r = new THREE.WebGLRenderer({ antialias: !sparsam, preserveDrawingBuffer: true });
  r.setPixelRatio(sparsam ? 1 : Math.min(window.devicePixelRatio, 2));
  r.shadowMap.enabled = !sparsam;
  r.shadowMap.type = THREE.PCFSoftShadowMap;
  r.outputColorSpace = THREE.SRGBColorSpace;
  r.toneMapping = THREE.ACESFilmicToneMapping;
  r.toneMappingExposure = 1.05;
  r.domElement.addEventListener('webglcontextlost', () => { if (r === renderer) verloren(); });
  r.domElement.addEventListener('webglcontextrestored', () => { if (r === renderer) zeigeVerlust(); });
  if (renderer) { renderer.dispose(); renderer.domElement.remove(); }
  renderer = r;
  buehne.appendChild(r.domElement);
}
function zeigeVerlust() {
  const f = document.getElementById('fehler'), fehlt = weg();
  f.innerHTML = '<div><b>Die Grafikkarte ist gerade ausgelastet.</b><br>Die 3D-Ansicht kommt gleich von selbst wieder.<br>' +
    '<small>Falls nicht: die 3D-Datei unter „Herunterladen“ öffnen.</small></div>';
  f.style.display = fehlt ? 'grid' : 'none';
  buehne.style.visibility = document.getElementById('etiketten').style.visibility = fehlt ? 'hidden' : 'visible';
  wach();
}
function verloren() {
  verluste++;
  zeigeVerlust();
  setTimeout(() => {
    if (!weg()) return;                                              // der Browser hat sie selbst zurückgegeben
    try { neueZeichenflaeche(); groesse(); zeigeVerlust(); } catch (e) { verloren(); }
  }, Math.min(30000, 1000 * 2 ** (verluste - 1)));                   // 1, 2, 4 … höchstens 30 s
}
try { neueZeichenflaeche(); } catch (e) { verloren(); }
const szene = new THREE.Scene();
szene.background = new THREE.Color('#f6f3ee');
const kamera = new THREE.PerspectiveCamera(50, 1, 0.05, 100);
const steuerung = new OrbitControls(kamera, buehne);               // nicht am canvas: der kann ersetzt werden
steuerung.enableDamping = true;
steuerung.maxPolarAngle = Math.PI * 0.495;
steuerung.minDistance = 0.4;
steuerung.maxDistance = 30;
steuerung.target.copy(P(B / 2, T / 2, 0.6));

szene.add(new THREE.HemisphereLight('#fffaf0', '#c9b79c', 1.6));
const sonne = new THREE.DirectionalLight('#fff4e0', 2.2);
sonne.castShadow = true;
sonne.shadow.mapSize.set(2048, 2048);
sonne.shadow.bias = -0.0004;
sonne.shadow.normalBias = 0.02;
const fenster = R.oeffnungen.filter(o => o.typ === 'fenster' || o.typ === 'balkontuer');
const lichtWand = fenster.length ? fenster.reduce((a, o) => (o.breite * o.hoehe > a.breite * a.hoehe ? o : a)).wand : 'oben';
const aussen = { unten: [0, -1], oben: [0, 1], links: [-1, 0], rechts: [1, 0] };
{
  const n = aussen[lichtWand];
  sonne.position.copy(P(B / 2 + n[0] * 6 + 2, T / 2 + n[1] * 6 + 1.5, 7));
  sonne.target.position.copy(P(B / 2, T / 2, 0));
  const s = Math.max(B, T) * 0.9 + 1;
  Object.assign(sonne.shadow.camera, { left: -s, right: s, top: s, bottom: -s, near: 0.5, far: 30 });
  szene.add(sonne, sonne.target);
}

const mat = {};
function M(farbe, opt = {}) {
  const k = farbe + JSON.stringify(opt);
  if (!mat[k]) mat[k] = new THREE.MeshStandardMaterial(Object.assign({ color: farbe, roughness: 0.85 }, opt));
  return mat[k];
}
const FARBE = {
  holz: '#b88a5a', holzDunkel: '#6e5235', holzHell: '#d8bf98', stoff: '#a9a4bb', stoffDunkel: '#8f8aa3',
  leinen: '#e7dcc8', weiss: '#f4f1ea', schwarz: '#34343a', metall: '#9aa0a6', gruen: '#4f8a50',
  topf: '#b8734e', wand: '#efe9df', boden: '#d6b58a', decke: '#f7f4ef', rahmen: '#ffffff',
};

// ------------------------------------------------------------------ Raum
function decke(x, y) {
  const s = R.schraege;
  if (!s) return H;
  const d = { unten: y, oben: T - y, links: x, rechts: B - x }[s.wand];
  return d >= s.laenge ? H : s.hoehe_niedrig + (H - s.hoehe_niedrig) * d / s.laenge;
}

function bodenTextur() {
  const c = document.createElement('canvas');
  c.width = 512; c.height = 512;
  const g = c.getContext('2d');
  g.fillStyle = '#d9b88d'; g.fillRect(0, 0, 512, 512);
  for (let i = 0; i < 8; i++) {                         // 8 Dielen pro Meter
    const x = i * 64;
    g.fillStyle = ['#d6b387', '#dcbd93', '#d2ae80', '#dab98e'][i % 4];
    g.fillRect(x + 1, 0, 62, 512);
    g.fillStyle = 'rgba(120,80,40,.10)';
    g.fillRect(x + 1, (i * 173) % 512, 62, 2);
    g.fillStyle = 'rgba(90,60,30,.28)';
    g.fillRect(x, 0, 1.5, 512);
  }
  // Pixel statt canvas: Dessen Inhalt geht bei einem Grafik-Ausfall mit verloren, der Boden wäre danach schwarz
  const t = new THREE.DataTexture(new Uint8Array(g.getImageData(0, 0, 512, 512).data), 512, 512);
  t.flipY = t.generateMipmaps = t.needsUpdate = true;
  t.magFilter = THREE.LinearFilter;
  t.minFilter = THREE.LinearMipmapLinearFilter;
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 4;
  return t;
}

const RECHTECK = {   // Anfang, Richtung, Länge, Außen-Normale
  unten: { s: [0, 0], d: [1, 0], L: B, n: [0, -1] }, oben: { s: [0, T], d: [1, 0], L: B, n: [0, 1] },
  links: { s: [0, 0], d: [0, 1], L: T, n: [-1, 0] }, rechts: { s: [B, 0], d: [0, 1], L: T, n: [1, 0] },
};
// Echte Raumform (Erker, Nische): Wände entlang des Umrisses. Fenster/Türen sind im Grundriss einer der vier
// Rechteckwände zugeordnet; hier landen sie auf den Umriss-Kanten, die zu dieser Wand gehören (z. B. die
// schrägen Erkerwände), anteilig nach ihrer Lage entlang der Wand.
const UMRISS = (R.umriss && R.umriss.length >= 3) ? (() => {
  let u = R.umriss.map(p => [p[0], p[1]]);
  let a = 0;
  for (let i = 0; i < u.length; i++) { const p = u[i], q = u[(i + 1) % u.length]; a += p[0] * q[1] - q[0] * p[1]; }
  if (a < 0) u.reverse();                            // gegen den Uhrzeigersinn → Außen-Normale rechts der Kante
  return u;
})() : null;
function naechsteRechteckwand(x, y) {
  const d = { links: x, rechts: B - x, unten: y, oben: T - y };
  return Object.keys(d).reduce((a, b) => (d[a] <= d[b] ? a : b));
}
const WAENDE = UMRISS ? Object.fromEntries(UMRISS.map((p, i) => {
  const q = UMRISS[(i + 1) % UMRISS.length];
  const dx = q[0] - p[0], dy = q[1] - p[1], L = Math.hypot(dx, dy) || 1e-6;
  return ['k' + i, { s: p, d: [dx / L, dy / L], L, n: [dy / L, -dx / L],
                    rechteck: naechsteRechteckwand((p[0] + q[0]) / 2, (p[1] + q[1]) / 2) }];
}).filter(([, w]) => w.L > 0.02)) : RECHTECK;
const OEFF = UMRISS ? R.oeffnungen.flatMap(o => {
  const achse = (o.wand === 'unten' || o.wand === 'oben') ? 0 : 1;
  const aus = [];
  for (const [name, w] of Object.entries(WAENDE)) {
    if (w.rechteck !== o.wand) continue;
    const ua = w.s[achse], ub = w.s[achse] + w.d[achse] * w.L;
    if (Math.abs(ub - ua) < 0.05) continue;           // Kante quer zur Wand: kein Platz für die Öffnung
    const lo = Math.max(o.von, Math.min(ua, ub)), hi = Math.min(o.von + o.breite, Math.max(ua, ub));
    if (hi - lo < 0.05) continue;
    const t0 = (lo - ua) / (ub - ua), t1 = (hi - ua) / (ub - ua);
    aus.push(Object.assign({}, o, { wand: name, von: Math.min(t0, t1) * w.L, breite: Math.abs(t1 - t0) * w.L }));
  }
  return aus;
}) : R.oeffnungen;
const wandGruppen = {};
const ausblick = [];
const deckenGruppe = new THREE.Group();

function wandPunkt(w, u, h, aus = 0) {
  return P(w.s[0] + w.d[0] * u + w.n[0] * aus, w.s[1] + w.d[1] * u + w.n[1] * aus, h);
}

function baueRaum() {
  let boden;
  if (UMRISS) {                                          // Boden in der echten Raumform (UV = Meter)
    const form = new THREE.Shape(UMRISS.map(p => new THREE.Vector2(p[0], p[1])));
    boden = new THREE.Mesh(new THREE.ShapeGeometry(form), new THREE.MeshStandardMaterial({ map: bodenTextur(), roughness: 0.7 }));
    boden.material.map.repeat.set(1, 1);
    boden.rotation.x = -Math.PI / 2;
  } else {
    boden = new THREE.Mesh(new THREE.PlaneGeometry(B, T),
      new THREE.MeshStandardMaterial({ map: bodenTextur(), roughness: 0.7 }));
    boden.material.map.repeat.set(B, T);
    boden.rotation.x = -Math.PI / 2;
    boden.position.copy(P(B / 2, T / 2, 0));
  }
  boden.receiveShadow = true;
  szene.add(boden);

  for (const [name, w] of Object.entries(WAENDE)) {
    const g = new THREE.Group();
    const auf = OEFF.filter(o => o.wand === name).sort((a, b) => a.von - b.von);
    const schnitte = new Set([0, w.L]);
    for (const o of auf) { schnitte.add(Math.max(0, o.von)); schnitte.add(Math.min(w.L, o.von + o.breite)); }
    for (let k = 1; k < 24; k++) schnitte.add(w.L * k / 24);          // für Dachschrägen
    const us = [...schnitte].filter(u => u >= 0 && u <= w.L).sort((a, b) => a - b);
    const pos = [];
    const quad = (u0, u1, a0, a1, b0, b1) => {   // Unterkante a, Oberkante b (an u0 / u1)
      if (b0 - a0 < 0.001 && b1 - a1 < 0.001) return;
      const p = [wandPunkt(w, u0, a0), wandPunkt(w, u1, a1), wandPunkt(w, u1, b1), wandPunkt(w, u0, b0)];
      pos.push(...p[0].toArray(), ...p[1].toArray(), ...p[2].toArray(),
               ...p[0].toArray(), ...p[2].toArray(), ...p[3].toArray());
    };
    for (let i = 0; i < us.length - 1; i++) {
      const u0 = us[i], u1 = us[i + 1];
      if (u1 - u0 < 1e-4) continue;
      const um = (u0 + u1) / 2;
      const hoch = u => { const p = [w.s[0] + w.d[0] * u, w.s[1] + w.d[1] * u]; return decke(p[0], p[1]); };
      const t0 = hoch(u0), t1 = hoch(u1);
      const o = auf.find(o => um > o.von && um < o.von + o.breite);
      if (!o) { quad(u0, u1, 0, 0, t0, t1); continue; }
      const ob = Math.min(o.bruestung + o.hoehe, Math.min(t0, t1) - 0.02);
      quad(u0, u1, 0, 0, o.bruestung, o.bruestung);
      quad(u0, u1, ob, ob, t0, t1);
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    geo.computeVertexNormals();
    const wand = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color: FARBE.wand, roughness: 0.95,
      side: THREE.DoubleSide }));
    wand.receiveShadow = true;
    g.add(wand);
    // Sockelleiste
    const leiste = new THREE.Mesh(new THREE.BoxGeometry(w.L, 0.06, 0.012), M('#e2d9cb'));
    leiste.position.copy(wandPunkt(w, w.L / 2, 0.03, -0.006));
    leiste.rotation.y = Math.atan2(w.d[1], w.d[0]);
    g.add(leiste);
    for (const o of auf) g.add(baueOeffnung(o, w));
    g.userData = { n: w.n, mitte: [w.s[0] + w.d[0] * w.L / 2, w.s[1] + w.d[1] * w.L / 2] };
    wandGruppen[name] = g;
    szene.add(g);
  }

  // Decke als Gitter (folgt einer Dachschräge); bei echter Raumform flach in dieser Form
  if (UMRISS) {
    const form = new THREE.Shape(UMRISS.map(p => new THREE.Vector2(p[0], p[1])));
    const dm = new THREE.Mesh(new THREE.ShapeGeometry(form), new THREE.MeshStandardMaterial({ color: FARBE.decke,
      side: THREE.DoubleSide, roughness: 1 }));
    dm.rotation.x = -Math.PI / 2;
    dm.position.y = H;
    deckenGruppe.add(dm);
    szene.add(deckenGruppe);
    return;
  }
  const n = 24;
  const dg = new THREE.PlaneGeometry(B, T, n, n);
  const p = dg.attributes.position;
  for (let i = 0; i < p.count; i++) {
    const x = p.getX(i) + B / 2, y = p.getY(i) + T / 2;
    p.setXYZ(i, x, decke(x, y), -y);
  }
  dg.computeVertexNormals();
  const dm = new THREE.Mesh(dg, new THREE.MeshStandardMaterial({ color: FARBE.decke, side: THREE.DoubleSide,
    roughness: 1 }));
  deckenGruppe.add(dm);
  for (const [x1, y1, x2, y2] of R.balken) {
    const bx = Math.abs(x2 - x1), by = Math.abs(y2 - y1);
    const bal = new THREE.Mesh(new THREE.BoxGeometry(bx, 0.22, by), M(FARBE.holzDunkel));
    const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
    bal.position.copy(P(mx, my, decke(mx, my) - 0.11));
    deckenGruppe.add(bal);
  }
  szene.add(deckenGruppe);
}

function baueOeffnung(o, w) {
  const g = new THREE.Group();
  const um = o.von + o.breite / 2;
  const winkel = Math.atan2(w.d[1], w.d[0]);
  const teil = (bw, bh, bd, u, h, aus, m) => {
    const t = new THREE.Mesh(new THREE.BoxGeometry(bw, bh, bd), m);
    t.position.copy(wandPunkt(w, u, h, aus));
    t.rotation.y = winkel;
    g.add(t);
    return t;
  };
  const oben = Math.min(o.bruestung + o.hoehe, decke(...[w.s[0] + w.d[0] * um, w.s[1] + w.d[1] * um]) - 0.02);
  const hoehe = oben - o.bruestung;
  const rahmen = M(FARBE.rahmen, { roughness: 0.5 });
  const r = 0.05;
  if (o.typ === 'fenster' || o.typ === 'balkontuer') {
    const glas = new THREE.MeshStandardMaterial({ color: '#cfe6f2', transparent: true, opacity: 0.28,
      roughness: 0.05, metalness: 0.1, side: THREE.DoubleSide, depthWrite: false });
    teil(o.breite, hoehe, 0.01, um, o.bruestung + hoehe / 2, 0, glas);
    teil(o.breite, r, 0.07, um, oben - r / 2, 0, rahmen);
    teil(o.breite, r, 0.07, um, o.bruestung + r / 2, 0, rahmen);
    teil(r, hoehe, 0.07, o.von + r / 2, o.bruestung + hoehe / 2, 0, rahmen);
    teil(r, hoehe, 0.07, o.von + o.breite - r / 2, o.bruestung + hoehe / 2, 0, rahmen);
    const fluegel = Math.max(1, Math.round(o.breite / 0.9));
    for (let k = 1; k < fluegel; k++) teil(r * 0.8, hoehe, 0.06, o.von + o.breite * k / fluegel,
      o.bruestung + hoehe / 2, 0, rahmen);
    if (o.typ === 'fenster' && o.bruestung > 0.2)        // Fensterbank innen
      teil(o.breite + 0.1, 0.03, 0.2, um, o.bruestung - 0.015, -0.09, M('#ece7de'));
    if (o.typ === 'balkontuer') {                        // Griff
      teil(0.02, 0.14, 0.04, o.von + o.breite - 0.12, 1.05, -0.03, M(FARBE.metall, { metalness: 0.6, roughness: 0.3 }));
      if (o.breite <= 1.2) g.add(aufschlag(o, w));
    }
    // Ausblick: heller Himmel + Grün hinter dem Glas
    const draussen = new THREE.Mesh(new THREE.PlaneGeometry(o.breite + 0.6, hoehe + 0.4),
      new THREE.MeshBasicMaterial({ color: '#d8ebf5' }));
    draussen.position.copy(wandPunkt(w, um, o.bruestung + hoehe / 2, 1.2));
    draussen.rotation.y = winkel;
    g.add(draussen);
    ausblick.push(draussen);
    const gruen = new THREE.Mesh(new THREE.PlaneGeometry(o.breite + 0.6, Math.min(0.6, hoehe * 0.35)),
      new THREE.MeshBasicMaterial({ color: '#a9c79a' }));
    gruen.position.copy(wandPunkt(w, um, o.bruestung + hoehe * 0.3, 1.19));
    gruen.rotation.y = winkel;
    g.add(gruen);
    ausblick.push(gruen);
  } else if (o.typ === 'tuer') {
    teil(o.breite + 2 * r, r, 0.12, um, oben + r / 2, 0, rahmen);
    teil(r, oben, 0.12, o.von - r / 2, oben / 2, 0, rahmen);
    teil(r, oben, 0.12, o.von + o.breite + r / 2, oben / 2, 0, rahmen);
    // Türblatt, leicht geöffnet (dreht nach innen um das Band bei „von“)
    const blatt = new THREE.Group();
    const platte = new THREE.Mesh(new THREE.BoxGeometry(o.breite - 0.02, oben - 0.01, 0.04), M('#f1ede6', { roughness: 0.6 }));
    platte.position.set((o.breite - 0.02) / 2, (oben - 0.01) / 2, 0);
    platte.castShadow = true;
    blatt.add(platte);
    const griff = new THREE.Mesh(new THREE.BoxGeometry(0.12, 0.02, 0.02), M(FARBE.metall, { metalness: 0.7, roughness: 0.3 }));
    griff.position.set(o.breite - 0.12, 1.05, -0.04);
    blatt.add(griff);
    blatt.position.copy(wandPunkt(w, o.von, 0, -0.02));
    // three.js: Drehung um y bildet (1,0,0) auf (cos, 0, -sin) ab = Grundriss-Richtung (cos, sin)
    const innen = [-w.n[0], -w.n[1]];
    const richtung = Math.atan2(innen[1], innen[0]);
    const entlang = Math.atan2(w.d[1], w.d[0]);
    const auf = 0.45;                                           // ~26° offen
    let delta = richtung - entlang;
    while (delta > Math.PI) delta -= 2 * Math.PI;
    while (delta < -Math.PI) delta += 2 * Math.PI;
    blatt.rotation.y = entlang + Math.sign(delta) * auf;
    g.add(blatt);
    g.add(aufschlag(o, w));
  } else {                                               // Schranktür o. Ä.: Fläche auf der Wand
    teil(o.breite, hoehe, 0.02, um, o.bruestung + hoehe / 2, -0.012, M('#e6ddcf'));
  }
  return g;
}

function aufschlag(o, w) {                               // Türaufschlag als gestrichelter Viertelkreis
  const innen = [-w.n[0], -w.n[1]];
  const pts = [];
  for (let k = 0; k <= 24; k++) {
    const a = (Math.PI / 2) * k / 24;
    const u = Math.cos(a) * o.breite, v = Math.sin(a) * o.breite;
    pts.push(P(w.s[0] + w.d[0] * (o.von + u) + innen[0] * v, w.s[1] + w.d[1] * (o.von + u) + innen[1] * v, 0.004));
  }
  pts.push(P(w.s[0] + w.d[0] * o.von, w.s[1] + w.d[1] * o.von, 0.004));
  const geo = new THREE.BufferGeometry().setFromPoints(pts);
  const l = new THREE.Line(geo, new THREE.LineDashedMaterial({ color: '#8c7b66', dashSize: 0.06, gapSize: 0.05 }));
  l.computeLineDistances();
  return l;
}

// ------------------------------------------------------------------ Möbel (lokal: Breite = x, vorne = -z)
function box(g, w, h, d, a, y0, b, m, schatten = true) {
  const t = new THREE.Mesh(new THREE.BoxGeometry(Math.max(w, 0.005), Math.max(h, 0.005), Math.max(d, 0.005)), m);
  t.position.set(a, y0 + h / 2, -b);
  t.castShadow = schatten; t.receiveShadow = true;
  g.add(t);
  return t;
}
function zyl(g, r, h, a, y0, b, m, seg = 24, r2 = null) {
  const t = new THREE.Mesh(new THREE.CylinderGeometry(r2 ?? r, r, h, seg), m);
  t.position.set(a, y0 + h / 2, -b);
  t.castShadow = true; t.receiveShadow = true;
  g.add(t);
  return t;
}
function beine(g, w, d, h, m, dicke = 0.04, rand = 0.04) {
  for (const sa of [-1, 1]) for (const sb of [-1, 1])
    box(g, dicke, h, dicke, sa * (w / 2 - rand), 0, sb * (d / 2 - rand), m);
}

const TYP_GRUPPE = (t) => {
  if (/bett/.test(t)) return 'bett';
  if (/^(sofa|tagesbett)/.test(t)) return 'sofa';
  if (/sessel/.test(t)) return 'sessel';
  if (/(stuhl|hocker)/.test(t)) return 'stuhl';
  if (/^(schreibtisch|esstisch|konsole|schminktisch)/.test(t)) return 'tisch';
  if (/^(couchtisch|beistelltisch|glastisch)/.test(t)) return 'tischchen';
  if (/nachttisch/.test(t)) return 'nachttisch';
  if (/^(schrank|kleiderschrank|regal_geschlossen|schuhschrank|garderobe|kuehlschrank)/.test(t)) return 'schrank';
  if (/^(kommode|sideboard|tv_lowboard|waschtischunterschrank)/.test(t)) return 'kommode';
  if (/^(regal|wandregal)$/.test(t)) return 'regal';
  if (/^tv$/.test(t)) return 'tv';
  if (/(pflanze|kaktus)/.test(t)) return 'pflanze';
  if (/^(stehleuchte|uplighter)/.test(t)) return 'stehleuchte';
  if (/^(tischleuchte|schreibtischleuchte)/.test(t)) return 'tischleuchte';
  if (/pendelleuchte/.test(t)) return 'pendel';
  if (/^(teppich|fussmatte|badematte)/.test(t)) return 'teppich';
  if (/spiegel/.test(t)) return 'spiegel';
  if (/^(bild|pinnwand|familienfoto|wandbehang)/.test(t)) return 'bild';
  if (/^uhr/.test(t)) return 'uhr';
  if (/(raumteiler|paravent)/.test(t)) return 'paravent';
  if (/aquarium/.test(t)) return 'aquarium';
  return 'kiste';
};

function baueMoebel(m) {
  const g = new THREE.Group();
  const w = m.breite, d = m.tiefe, h = Math.max(m.hoehe, 0.01);
  const art = TYP_GRUPPE(m.typ);
  if (art === 'bett') {
    const oben = Math.max(h, 0.42);
    box(g, w, oben - 0.2, d, 0, 0.06, 0, M(FARBE.holz));
    box(g, w - 0.04, 0.18, d - 0.06, 0, oben - 0.18, 0.01, M(FARBE.weiss));
    box(g, w + 0.01, 0.06, d * 0.68, 0, oben - 0.07, d / 2 - d * 0.34, M(FARBE.leinen));
    box(g, w + 0.012, 0.035, 0.16, 0, oben - 0.04, d / 2 - d * 0.68 + 0.08, M('#f3ece0'));
    const kissen = w >= 1.15 ? [-w / 4 + 0.02, w / 4 - 0.02] : [0];
    for (const a of kissen) box(g, Math.min(0.6, w / kissen.length - 0.12), 0.12, 0.38, a, oben, -d / 2 + 0.28, M('#ffffff'));
    box(g, w + 0.04, 0.95, 0.07, 0, 0, -d / 2 + 0.035, M(FARBE.holzDunkel));
    if (m.typ === 'etagenbett') {
      box(g, w, 0.2, d, 0, 1.35, 0, M(FARBE.holz));
      box(g, w - 0.04, 0.16, d - 0.06, 0, 1.55, 0, M(FARBE.leinen));
      for (const sa of [-1, 1]) for (const sb of [-1, 1]) box(g, 0.05, 1.9, 0.05, sa * (w / 2 - 0.025), 0, sb * (d / 2 - 0.025), M(FARBE.holzDunkel));
    }
  } else if (art === 'sofa' || art === 'sessel') {
    const stoff = M(FARBE.stoff), dunkel = M(FARBE.stoffDunkel);
    const arm = Math.min(0.16, w * 0.12), lehne = Math.min(0.22, d * 0.26), sitz = 0.44;
    for (const sa of [-1, 1]) for (const sb of [-1, 1]) box(g, 0.04, 0.1, 0.04, sa * (w / 2 - 0.08), 0, sb * (d / 2 - 0.08), M(FARBE.holzDunkel));
    box(g, w, sitz - 0.18, d, 0, 0.1, 0, dunkel);
    const n = art === 'sessel' ? 1 : Math.max(2, Math.round((w - 2 * arm) / 0.75));
    const kw = (w - 2 * arm) / n;
    for (let i = 0; i < n; i++) box(g, kw - 0.015, 0.12, d - lehne - 0.02, -w / 2 + arm + kw * (i + 0.5), sitz - 0.1, lehne / 2, stoff);
    box(g, w, Math.max(h, 0.7) - sitz + 0.02, lehne, 0, sitz - 0.02, -d / 2 + lehne / 2, dunkel);
    for (let i = 0; i < n; i++) box(g, kw - 0.04, Math.max(h, 0.7) - sitz - 0.1, 0.12, -w / 2 + arm + kw * (i + 0.5), sitz + 0.02, -d / 2 + lehne + 0.06, stoff);
    for (const sa of [-1, 1]) box(g, arm, 0.22, d, sa * (w / 2 - arm / 2), sitz - 0.02, 0, dunkel);
  } else if (art === 'stuhl') {
    const sitz = Math.min(0.47, h * 0.55);
    const m1 = m.typ === 'buerostuhl' ? M(FARBE.schwarz) : M(FARBE.holz);
    if (m.typ === 'buerostuhl') {
      zyl(g, 0.03, sitz - 0.05, 0, 0.05, 0, M(FARBE.metall, { metalness: 0.6, roughness: 0.4 }), 12);
      for (let k = 0; k < 5; k++) { const a = k * 2 * Math.PI / 5; box(g, 0.03, 0.03, 0.28, Math.sin(a) * 0.13, 0.02, Math.cos(a) * 0.13, M(FARBE.schwarz)).rotation.y = a; }
    } else beine(g, w - 0.04, d - 0.04, sitz, m1, 0.035, 0.02);
    box(g, w - 0.02, 0.05, d - 0.04, 0, sitz, 0, m.typ === 'buerostuhl' ? M('#55555c') : M(FARBE.holzHell));
    if (!/hocker/.test(m.typ)) box(g, w - 0.06, Math.max(h, 0.8) - sitz - 0.05, 0.04, 0, sitz + 0.05, -d / 2 + 0.04, m1);
  } else if (art === 'tisch' || art === 'tischchen') {
    const holz = /glastisch/.test(m.typ)
      ? new THREE.MeshStandardMaterial({ color: '#cfe3ea', transparent: true, opacity: 0.45, roughness: 0.1 })
      : (m.typ === 'schreibtisch' ? M('#3a3a40', { roughness: 0.6 }) : M(FARBE.holz));
    const bein = m.typ === 'schreibtisch' ? M('#2a2a2e') : M(FARBE.holzDunkel);
    if (m.rund) {
      zyl(g, Math.min(w, d) / 2, 0.035, 0, h - 0.035, 0, holz, 32);
      zyl(g, 0.035, h - 0.035, 0, 0, 0, bein, 12);
      zyl(g, Math.min(w, d) * 0.22, 0.02, 0, 0, 0, bein, 24);
    } else {
      box(g, w, 0.035, d, 0, h - 0.035, 0, holz);
      beine(g, w, d, h - 0.035, bein, 0.045, 0.04);
    }
    if (m.typ === 'schreibtisch' && w > 0.6) {          // Laptop: Bildschirm zur sitzenden Person
      box(g, 0.34, 0.015, 0.24, 0, h, 0.02, M('#b8c3cc', { metalness: 0.4, roughness: 0.4 }));
      const s = box(g, 0.34, 0.23, 0.012, 0, h + 0.015, 0.14, M('#7f93a6', { metalness: 0.3, roughness: 0.4 }));
      s.rotation.x = 0.25;
    }
    if (m.stuhl) {                                      // der Stuhl gehört zum Tisch, steht aber nicht in der Möbelliste
      const st = new THREE.Group(); st.position.z = d / 2 + 0.16; g.add(st);   // Gruppen: +z = hinten (box() dreht z um)
      beine(st, 0.42, 0.42, 0.45, M(FARBE.holz), 0.035, 0.02);
      box(st, 0.44, 0.05, 0.44, 0, 0.45, 0, M(FARBE.holzHell));
      box(st, 0.4, 0.36, 0.04, 0, 0.5, -0.2, M(FARBE.holz));
    }
  } else if (art === 'nachttisch') {
    if (m.rund) { zyl(g, Math.min(w, d) / 2, 0.03, 0, h - 0.03, 0, M(FARBE.holz)); zyl(g, 0.03, h - 0.03, 0, 0, 0, M(FARBE.holzDunkel), 12); zyl(g, Math.min(w, d) * 0.32, 0.24, 0, 0.02, 0, M('#d8c29a'), 20); }
    else { box(g, w, h, d, 0, 0, 0, M(FARBE.holz)); box(g, w - 0.06, 0.01, 0.01, 0, h * 0.62, d / 2 + 0.003, M(FARBE.holzDunkel), false); }
  } else if (art === 'schrank' || art === 'kommode') {
    const korpus = M(m.typ === 'kuehlschrank' ? '#f2f2f0' : (art === 'schrank' ? '#e9e2d6' : FARBE.holz));
    box(g, w, h, d, 0, 0, 0, korpus);
    const fugen = M('#b9ac98');
    if (art === 'schrank') {
      const n = Math.max(1, Math.round(w / 0.5));
      for (let k = 1; k < n; k++) box(g, 0.008, h - 0.04, 0.006, -w / 2 + w * k / n, 0.02, d / 2 + 0.003, fugen, false);
      for (let k = 0; k < n; k++) box(g, 0.015, 0.18, 0.02, -w / 2 + w * (k + 0.5) / n + (k % 2 ? -1 : 1) * (w / n / 2 - 0.06), h * 0.48, d / 2 + 0.01, M(FARBE.metall, { metalness: 0.6, roughness: 0.3 }), false);
    } else {
      const n = Math.max(2, Math.round(h / 0.25));
      for (let k = 1; k < n; k++) box(g, w - 0.04, 0.008, 0.006, 0, h * k / n, d / 2 + 0.003, fugen, false);
    }
  } else if (art === 'regal') {
    const holz = M(FARBE.holzHell);
    for (const sa of [-1, 1]) box(g, 0.02, h, d, sa * (w / 2 - 0.01), 0, 0, holz);
    const n = Math.max(1, Math.round(h / 0.36));
    for (let k = 0; k <= n; k++) box(g, w - 0.04, 0.02, d, 0, Math.min(h - 0.02, k * h / n), 0, holz);
    const buch = ['#8b5a4a', '#4f6d7a', '#c9a86a', '#6e7f5a', '#a14f4f'];
    for (let k = 0; k < n; k++) for (let i = 0; i < 5; i++) if ((k + i) % 3) box(g, w / 9, Math.min(0.26, h / n - 0.06), d * 0.75, -w / 2 + 0.06 + i * w / 6, k * h / n + 0.02, 0, M(buch[(k * 2 + i) % 5]));
    if (m.wand) g.userData.hoch = 1.35;
  } else if (art === 'tv' && m.wand) {                  // hängt an der Wand: nur der Bildschirm
    g.userData.hoch = Math.max(0.6, 1.5 - h / 2);
    box(g, w, h, 0.05, 0, 0, 0, M('#1d1d22', { roughness: 0.3 }));
  } else if (art === 'tv') {
    const unten = Math.min(0.5, h * 0.75);
    box(g, w, unten, d, 0, 0, 0, M(FARBE.holz));
    box(g, Math.min(w * 0.85, 1.4), Math.min(0.75, w * 0.5), 0.04, 0, unten + 0.06, -d / 2 + 0.12, M('#1d1d22', { roughness: 0.3 }));
    box(g, 0.25, 0.06, 0.15, 0, unten, -d / 2 + 0.12, M('#1d1d22'));
  } else if (art === 'pflanze') {
    const r = Math.max(0.1, Math.min(w, d) * 0.33);
    const topfH = Math.min(0.35, h * 0.3);
    zyl(g, r * 0.8, topfH, 0, 0, 0, M(FARBE.topf), 20, r);
    if (/kaktus/.test(m.typ)) {
      zyl(g, r * 0.45, h - topfH, 0, topfH, 0, M('#5b8f4e'), 12);
      zyl(g, r * 0.25, (h - topfH) * 0.4, r * 0.55, topfH + (h - topfH) * 0.35, 0, M('#5b8f4e'), 10);
    } else {
      const gruen = [M('#3f7a43', { flatShading: true }), M('#4f8a50', { flatShading: true }), M('#62a05c', { flatShading: true })];
      const n = 9;
      for (let k = 0; k < n; k++) {
        const t = k / (n - 1);
        const a = k * 2.4;
        const rr = (0.25 + 0.75 * Math.sin(Math.PI * Math.min(1, t * 1.15))) * Math.max(r * 1.6, 0.18);
        const kugel = new THREE.Mesh(new THREE.IcosahedronGeometry(Math.max(0.09, r * 0.9) * (1 - 0.3 * t), 0), gruen[k % 3]);
        kugel.position.set(Math.cos(a) * rr * 0.55, topfH + (h - topfH) * (0.15 + 0.8 * t), -Math.sin(a) * rr * 0.55);
        kugel.castShadow = true;
        g.add(kugel);
      }
    }
  } else if (art === 'stehleuchte') {
    zyl(g, 0.14, 0.02, 0, 0, 0, M(FARBE.schwarz), 20);
    zyl(g, 0.012, h - 0.25, 0, 0.02, 0, M(FARBE.schwarz), 8);
    zyl(g, 0.17, 0.25, 0, h - 0.27, 0, M('#f7ecd2', { emissive: '#ffe2a8', emissiveIntensity: 0.5 }), 24, 0.11);
  } else if (art === 'tischleuchte') {
    zyl(g, 0.07, 0.02, 0, 0, 0, M(FARBE.holzDunkel), 16);
    zyl(g, 0.012, Math.max(h, 0.35) - 0.16, 0, 0.02, 0, M(FARBE.holzDunkel), 8);
    zyl(g, 0.13, 0.16, 0, Math.max(h, 0.35) - 0.16, 0, M('#f7ecd2', { emissive: '#ffe2a8', emissiveIntensity: 0.5 }), 20, 0.08);
  } else if (art === 'pendel') {
    g.userData.decke = true;
    box(g, 0.006, 0.6, 0.006, 0, -0.6, 0, M(FARBE.schwarz), false);
    zyl(g, Math.min(w, d) / 2, 0.22, 0, -0.82, 0, M('#f2e6cc', { emissive: '#ffe2a8', emissiveIntensity: 0.6, side: THREE.DoubleSide }), 24, Math.min(w, d) / 5);
  } else if (art === 'teppich') {
    box(g, w, 0.012, d, 0, 0, 0, M('#cdbfa6'), false);
    box(g, w - 0.16, 0.013, d - 0.16, 0, 0, 0, M('#d9cdb7'), false);
  } else if (art === 'spiegel') {
    g.userData.hoch = Math.max(0.25, 1.5 - h / 2);
    box(g, w, h, 0.03, 0, 0, 0, M('#e8e2d8'));
    box(g, w - 0.06, h - 0.06, 0.005, 0, 0.03, 0.017, M('#d3e1e8', { metalness: 0.0, roughness: 0.12, emissive: '#9fb6c2', emissiveIntensity: 0.25 }), false);
  } else if (art === 'bild') {
    g.userData.hoch = 1.55 - h / 2;
    box(g, w, h, 0.03, 0, 0, 0, M(FARBE.holzDunkel));
    box(g, w - 0.06, h - 0.06, 0.005, 0, 0.03, 0.017, M(m.typ === 'pinnwand' ? '#c8a97e' : '#b9c7c0'), false);
    box(g, (w - 0.06) * 0.6, (h - 0.06) * 0.35, 0.004, -0.04, 0.03 + (h - 0.06) * 0.2, 0.021, M('#d39f72'), false);
  } else if (art === 'uhr') {
    g.userData.hoch = 1.8;
    const z = zyl(g, Math.min(w, h) / 2, 0.03, 0, 0, 0, M('#ffffff'), 32);
    z.rotation.x = Math.PI / 2; z.position.y = Math.min(w, h) / 2;
  } else if (art === 'paravent') {
    const n = 3, pw = w / n;
    for (let k = 0; k < n; k++) { const p = box(g, pw, h, 0.025, -w / 2 + pw * (k + 0.5), 0, (k % 2 ? 0.06 : -0.06), M('#e3d6bf')); p.rotation.y = (k % 2 ? 0.35 : -0.35); }
  } else if (art === 'aquarium') {
    box(g, w, 0.7, d, 0, 0, 0, M(FARBE.holzDunkel));
    box(g, w, Math.max(0.3, h - 0.7), d, 0, 0.7, 0, new THREE.MeshStandardMaterial({ color: '#7fb8d6', transparent: true, opacity: 0.55, roughness: 0.1 }));
  } else {
    box(g, w, h, d, 0, 0, 0, M('#cbbfae'));
  }
  return g;
}

// Untergrund für Kleinkram (Tischleuchte auf dem Nachttisch …)
function untergrundHoehe(liste, m) {
  if (!/(tischleuchte|schreibtischleuchte|vase|obstschale|schale|computer|duft|geldfrosch|tischspiegel)/.test(m.typ)) return 0;
  let h = 0;
  for (const o of liste) {
    if (o === m || o.wand || o.decke) continue;
    const [dx, dy] = o.rot % 180 === 0 ? [o.breite, o.tiefe] : [o.tiefe, o.breite];
    if (Math.abs(m.x - o.x) <= dx / 2 && Math.abs(m.y - o.y) <= dy / 2) h = Math.max(h, o.hoehe);
  }
  return h;
}

// ------------------------------------------------------------------ Zustände: heute / Vorschlag
const ZUSTAENDE = { heute: D.heute.moebel };
if (D.vorschlag) ZUSTAENDE.vorschlag = D.vorschlag.moebel;
const nummer = {};
for (const s of D.schritte) nummer[s.name] = s.nr;

const objekte = {};          // name → { gruppe, posen: {heute, vorschlag}, daten }
function pose(liste, m) {
  return { x: m.x, y: m.y, rot: m.rot, h0: untergrundHoehe(liste, m) };
}
for (const [zustand, liste] of Object.entries(ZUSTAENDE)) {
  for (const m of liste) {
    if (!objekte[m.name]) {
      const g = baueMoebel(m);
      szene.add(g);
      objekte[m.name] = { gruppe: g, posen: {}, daten: m };
    }
    objekte[m.name].posen[zustand] = pose(liste, m);
  }
}

function hoeheVon(o, p) {
  const g = o.gruppe;
  if (g.userData.decke) return decke(p.x, p.y);
  if (g.userData.hoch !== undefined) return g.userData.hoch;
  return p.h0 || 0;
}
function setzePose(o, p, sichtbar) {
  const g = o.gruppe;
  g.position.copy(P(p.x, p.y, hoeheVon(o, p)));
  g.rotation.y = -p.rot * Math.PI / 180;
  g.scale.setScalar(Math.max(0.001, sichtbar));
  g.visible = sichtbar > 0.002;
}

// Geister (alte Plätze) + Pfeile
const geister = new THREE.Group();
szene.add(geister);
if (D.vorschlag) {
  for (const s of D.schritte) {
    const o = objekte[s.name];
    if (!o || !o.posen.heute || !o.posen.vorschlag) continue;
    const a = o.posen.heute, b = o.posen.vorschlag, m = o.daten;
    const [dx, dy] = a.rot % 180 === 0 ? [m.breite, m.tiefe] : [m.tiefe, m.breite];
    const hh = Math.max(0.02, Math.min(m.hoehe, 0.5));
    const kiste = new THREE.Mesh(new THREE.BoxGeometry(dx, hh, dy),
      new THREE.MeshBasicMaterial({ color: '#c0392b', transparent: true, opacity: 0.08, depthWrite: false }));
    kiste.position.copy(P(a.x, a.y, hh / 2 + 0.003));
    const kante = new THREE.LineSegments(new THREE.EdgesGeometry(kiste.geometry),
      new THREE.LineDashedMaterial({ color: '#c0392b', dashSize: 0.07, gapSize: 0.05 }));
    kante.position.copy(kiste.position);
    kante.computeLineDistances();
    const gg = new THREE.Group();
    gg.add(kiste, kante);
    const von = P(a.x, a.y, 0.03), nach = P(b.x, b.y, 0.03);
    const laenge = von.distanceTo(nach);
    if (laenge > 0.25) {
      const pfeil = new THREE.ArrowHelper(nach.clone().sub(von).normalize(), von, laenge, 0xe67e22, Math.min(0.3, laenge * 0.35), 0.18);
      pfeil.userData.pfeil = true;
      gg.add(pfeil);
    }
    gg.userData.name = s.name;
    geister.add(gg);
  }
}

// ------------------------------------------------------------------ Bedienung
const kopf = document.getElementById('kopf');
kopf.querySelector('h1').textContent = D.titel;
kopf.querySelector('.unter').textContent = D.untertitel || `Raum ${B.toFixed(1)} × ${T.toFixed(1)} m`;
const score = kopf.querySelector('.score');
if (D.score_heute != null && D.score_vorschlag != null)
  score.innerHTML = `Feng-Shui-Score <b>${D.score_heute}</b> → <b style="color:var(--akzent)">${D.score_vorschlag}</b> / 100`;
else if (D.score_heute != null) score.innerHTML = `Feng-Shui-Score <b>${D.score_heute}</b> / 100`;
else if (D.score_vorschlag != null) score.innerHTML = `Feng-Shui-Score <b style="color:var(--akzent)">${D.score_vorschlag}</b> / 100`;

let zustand = D.vorschlag ? 'vorschlag' : 'heute';
const modus = document.getElementById('modus');
const knoepfe = {};
if (D.vorschlag) {
  for (const [z, text] of [['heute', D.heute_text || 'Heute'], ['vorschlag', D.neu_text || 'Vorschlag']]) {
    const k = document.createElement('button');
    k.textContent = text;
    k.onclick = () => wechsle(z);
    modus.appendChild(k);
    knoepfe[z] = k;
  }
} else modus.style.display = 'none';

const schritteEl = document.getElementById('schritte');
let geisterAn = true, namenAn = true;
function baueSchritte() {
  let h = '';
  if (D.schritte.length) {
    const alleNeu = D.schritte.every(s => s.neu);
    h += '<div class="kopfzeile"><h2>' + (alleNeu ? 'Was dazukommt' : 'Was sich ändert') + '</h2><button class="zu" title="Liste ein-/ausklappen">–</button></div><ol>';
    for (const s of D.schritte) h += `<li data-name="${s.name.replace(/"/g, '&quot;')}"><span class="nr">${s.nr}</span><span class="txt">${s.text.replace(/</g, '&lt;')}</span></li>`;
    h += '</ol>';
  } else if (D.vorschlag) h += '<h2>Keine Umstellung nötig</h2>';
  h += '<div class="optionen">';
  if (D.vorschlag && D.schritte.length) h += '<label><input type="checkbox" id="opt-geister" checked> alte Plätze zeigen</label>';
  h += '<label><input type="checkbox" id="opt-namen" checked> Namen zeigen</label>';
  h += '<label><input type="checkbox" id="opt-decke"> Decke zeigen</label></div>';
  schritteEl.innerHTML = h;
  const og = document.getElementById('opt-geister');
  if (og) og.onchange = () => { geisterAn = og.checked; };
  document.getElementById('opt-namen').onchange = (e) => { namenAn = e.target.checked; };
  document.getElementById('opt-decke').onchange = (e) => { deckeAn = e.target.checked; };
  for (const li of schritteEl.querySelectorAll('li')) li.onclick = () => waehle(li.dataset.name);
  const zu = schritteEl.querySelector('.zu');
  if (zu) zu.onclick = () => {
    schritteEl.classList.toggle('eingeklappt');
    zu.textContent = schritteEl.classList.contains('eingeklappt') ? '+' : '–';
    groesse();
  };
}
let gewaehlt = null;
function waehle(name) {
  gewaehlt = gewaehlt === name ? null : name;
  for (const li of schritteEl.querySelectorAll('li')) li.classList.toggle('aktiv', li.dataset.name === gewaehlt);
  if (gewaehlt) { if (zustand !== 'vorschlag') wechsle('vorschlag'); zeigeAuf(gewaehlt); }
}
let deckeAn = false;

// Ansichten
const mitte = P(B / 2, T / 2, 0.55);
const gross = Math.max(B, T);
const ANSICHTEN = [];
if (D.kamera) {
  const k = D.kamera;
  const n = Math.hypot(k.bx, k.by) || 1;
  ANSICHTEN.push(['Wie im Foto', P(k.x, k.y, k.h), P(k.x + k.bx / n * 3, k.y + k.by / n * 3, Math.max(0.5, k.h - 0.9)), 68]);
}
ANSICHTEN.push(['Schräg', P(B * 0.82, -T * 0.55, gross * 1.25 + 1.1), mitte, 45]);
ANSICHTEN.push(['Von oben', P(B / 2, T / 2 - 0.001 - gross * 0.06, gross * 1.9 + 1.2), P(B / 2, T / 2, 0), 45]);
const tuer = R.oeffnungen.find(o => o.typ === 'tuer' && o.haupttuer) || R.oeffnungen.find(o => o.typ === 'tuer');
if (tuer) {
  const w = RECHTECK[tuer.wand];
  const u = tuer.von + tuer.breite / 2;
  const p = [w.s[0] + w.d[0] * u - w.n[0] * 0.25, w.s[1] + w.d[1] * u - w.n[1] * 0.25];
  ANSICHTEN.push(['Vom Eingang', P(p[0], p[1], 1.6), P(p[0] - w.n[0] * 3, p[1] - w.n[1] * 3, 0.7), 70]);
}
ANSICHTEN.push(['Andere Seite', P(B * 0.2, T * 1.55, gross * 1.1 + 1.0), mitte, 45]);
const ansichten = document.getElementById('ansichten');
let flug = null;
for (const [name, pos, ziel, fov] of ANSICHTEN) {
  const k = document.createElement('button');
  k.textContent = name;
  k.onclick = () => fliege(pos, ziel, fov);
  ansichten.appendChild(k);
}
function fliege(pos, ziel, fov, dauer = 900) {
  wach();
  flug = { t0: performance.now(), dauer, p0: kamera.position.clone(), z0: steuerung.target.clone(), f0: kamera.fov,
           p1: pos.clone(), z1: ziel.clone(), f1: fov };
}
function zeigeAuf(name) {
  const o = objekte[name];
  if (!o) return;
  const m = o.daten;
  const ziel = o.gruppe.position.clone().add(new THREE.Vector3(0, Math.min(0.5, m.hoehe / 2), 0));
  const rich = kamera.position.clone().sub(steuerung.target).normalize();
  if (rich.y < 0.45) { rich.y = 0.45; rich.normalize(); }
  const abstand = 1.5 * Math.max(m.breite, m.tiefe, m.hoehe) + 1.8;
  fliege(ziel.clone().add(rich.multiplyScalar(abstand)), ziel, 50);
  hervor = { name, bis: performance.now() + 1800 };
}
let hervor = null;

// Wechsel mit Gleiten
let anim = null;
function wechsle(z, sofort = false) {
  wach();
  zustand = z;
  for (const [k, b] of Object.entries(knoepfe)) b.classList.toggle('an', k === z);
  const start = {};
  for (const [n, o] of Object.entries(objekte)) {
    start[n] = { x: o.gruppe.position.x, y: -o.gruppe.position.z, rot: -o.gruppe.rotation.y * 180 / Math.PI,
                 s: o.gruppe.visible ? o.gruppe.scale.x : 0, h0: o._h0 ?? 0 };
  }
  anim = { t0: performance.now(), dauer: sofort ? 0 : 1100, start };
}
const glatt = t => t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
function schritt(jetzt) {
  if (!anim) return;
  const t = anim.dauer ? Math.min(1, (jetzt - anim.t0) / anim.dauer) : 1;
  const k = glatt(t);
  for (const [n, o] of Object.entries(objekte)) {
    const ziel = o.posen[zustand];
    const s0 = anim.start[n];
    if (ziel) {
      const p0 = o.posen[zustand === 'heute' ? 'vorschlag' : 'heute'] || ziel;
      const von = s0.s > 0.002 ? { x: s0.x, y: s0.y, rot: s0.rot } : ziel;
      let dr = ((ziel.rot - von.rot) % 360 + 540) % 360 - 180;
      const p = { x: von.x + (ziel.x - von.x) * k, y: von.y + (ziel.y - von.y) * k, rot: von.rot + dr * k,
                  h0: ziel.h0 };
      setzePose(o, p, s0.s > 0.002 ? 1 : k);
      o._h0 = ziel.h0;
    } else {
      const p = { x: s0.x, y: s0.y, rot: s0.rot, h0: s0.h0 };
      setzePose(o, p, (s0.s) * (1 - k));
    }
  }
  if (t >= 1) anim = null;
}

// Etiketten
const etikettenEl = document.getElementById('etiketten');
const etiketten = {};
for (const [n, o] of Object.entries(objekte)) {
  const e = document.createElement('div');
  e.className = 'etikett';
  etikettenEl.appendChild(e);
  etiketten[n] = e;
}
const v3 = new THREE.Vector3();
function etikettenZeichnen() {
  const w = buehne.clientWidth, h = buehne.clientHeight;
  for (const [n, o] of Object.entries(objekte)) {
    const e = etiketten[n];
    const m = o.daten;
    const zeigen = namenAn && o.gruppe.visible && o.gruppe.scale.x > 0.6 && !/^(teppich|tischleuchte)$/.test(m.typ);
    if (!zeigen) { e.style.display = 'none'; continue; }
    const hoch = (o.gruppe.userData.decke ? -0.85 : (o.gruppe.userData.hoch !== undefined ? m.hoehe : Math.max(m.hoehe, 0.3))) + 0.12;
    v3.copy(o.gruppe.position).add(new THREE.Vector3(0, hoch, 0)).project(kamera);
    if (v3.z > 1 || v3.z < -1) { e.style.display = 'none'; continue; }
    const bewegt = zustand === 'vorschlag' && nummer[n];
    e.className = 'etikett' + (bewegt ? ' bewegt' : '');
    const masse = m.decke || m.wand ? '' : ` <small>${Math.round(m.breite * 100)} × ${Math.round(m.tiefe * 100)}</small>`;   // cm, wie im Grundriss
    e.innerHTML = (bewegt ? `<span class="n">${nummer[n]}</span>` : '') + n.replace(/</g, '&lt;') + masse;
    e.style.display = 'block';
    e.style.left = ((v3.x + 1) / 2 * w) + 'px';
    e.style.top = ((1 - v3.y) / 2 * h) + 'px';
    e.style.opacity = hervor && hervor.name !== n && performance.now() < hervor.bis ? 0.35 : 1;
  }
}

// Wände, die zwischen Kamera und Raum stehen, ausblenden (Puppenhaus-Ansicht)
function wegschneiden() {
  const cx = kamera.position.x, cy = -kamera.position.z;
  for (const g of Object.values(wandGruppen)) {
    const [nx, ny] = g.userData.n, [mx, my] = g.userData.mitte;
    g.visible = (nx * (cx - mx) + ny * (cy - my)) < 0.02;
  }
  const drin = cx > 0 && cx < B && cy > 0 && cy < T;
  for (const a of ausblick) a.visible = kamera.position.y < H + 0.6;
  deckenGruppe.visible = (deckeAn || drin) && kamera.position.y < H - 0.05;
}

function groesse() {
  const w = buehne.clientWidth, h = buehne.clientHeight;
  if (renderer) {
    renderer.setSize(w, h, false);
    renderer.domElement.style.width = w + 'px';
    renderer.domElement.style.height = h + 'px';
  }
  kamera.aspect = w / Math.max(1, h);
  const liste = document.getElementById('schritte');
  const breitListe = liste && liste.offsetParent !== null && !liste.classList.contains('eingeklappt') && w > 900
    ? liste.offsetWidth + 28 : 0;
  if (breitListe) kamera.setViewOffset(w + breitListe, h, breitListe, 0, w, h);
  else kamera.clearViewOffset();
  kamera.updateProjectionMatrix();
}
window.addEventListener('resize', groesse);

function loop(jetzt) {
  requestAnimationFrame(loop);
  if (jetzt > wachBis || weg()) return;
  if (flug) {
    const t = Math.min(1, (jetzt - flug.t0) / flug.dauer), k = glatt(t);
    kamera.position.lerpVectors(flug.p0, flug.p1, k);
    steuerung.target.lerpVectors(flug.z0, flug.z1, k);
    kamera.fov = flug.f0 + (flug.f1 - flug.f0) * k;
    kamera.updateProjectionMatrix();
    if (t >= 1) flug = null;
  }
  schritt(jetzt);
  geister.visible = (geisterAn || gewaehlt) && zustand === 'vorschlag' && !anim;
  for (const gg of geister.children) {
    const an = !gewaehlt || gg.userData.name === gewaehlt;
    gg.visible = an;
    for (const c of gg.children) if (c.userData.pfeil) c.visible = gewaehlt === gg.userData.name;
  }
  steuerung.update();
  wegschneiden();
  renderer.render(szene, kamera);
  etikettenZeichnen();
}

baueRaum();
baueSchritte();
groesse();
const erste = ANSICHTEN.find(a => a[0] === 'Schräg');
kamera.position.copy(erste[1]); steuerung.target.copy(erste[2]); kamera.fov = erste[3]; kamera.updateProjectionMatrix();
for (const o of Object.values(objekte)) setzePose(o, o.posen[zustand] || o.posen.heute, o.posen[zustand] ? 1 : 0);
wechsle(zustand, true);
// Kontrolle: was wirklich gezeichnet ist, in Metern (Grundriss x/y) – Konsole: __viewer.masse()
function masse() {
  const aus = { raum: { breite: B, tiefe: T, hoehe: H }, moebel: {} };
  for (const [name, o] of Object.entries(objekte)) {
    const k = new THREE.Box3().setFromObject(o.gruppe), r = x => Math.round(x * 100) / 100;
    aus.moebel[name] = { x1: r(k.min.x), x2: r(k.max.x), y1: r(-k.max.z), y2: r(-k.min.z), hoehe: r(k.max.y - k.min.y) };
  }
  return aus;
}
window.__viewer = { wechsle, fliege, ANSICHTEN, zustand: () => zustand, masse, bereit: true };
requestAnimationFrame(loop);
</script>
</body>
</html>
"""
