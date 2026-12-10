"""
Foto → Raumabschnitt, Maße, Tür/Fenster und Unsicherheits-Flags.

Pipeline (jeder Schritt austauschbar):
  1. Metrische Punktwolke pro Pixel        estimate_pointmap()   Backend: moge2 | depth_pro | da2_metric
  2. Semantik Wand/Boden/Decke/Tür/Fenster segment_structure()   Backend: oneformer (ADE20K)
  3. Geometrie (reines numpy, getestet)    measure_pointmap()
       • Boden-Ebene per RANSAC → „oben“-Richtung, Kamerahöhe
       • Wandpunkte auf den Boden projizieren, Manhattan-Ausrichtung suchen (Winkel mit den schärfsten Peaks)
       • Wandlinien links / rechts / hinten (/ vorne) als Peaks → sichtbare Wände
       • Maße: zwischen zwei sichtbaren, gegenüberliegenden Wänden = gemessen; sonst nur Mindestmaß
       • Tür-/Fensterpixel → nächste Wand → Lage, Breite, Brüstung
  4. Flags: partial_view (weniger als 3 Wände), missing_door, unknown_dimensions (+ welche Seite),
     unknown_windows → steuern Rückfragen und 3-Optionen-Logik (uncertainty.py).

Die Modell-Backends brauchen torch + Download (GB) und sind hier NICHT automatisch getestet; die Geometrie
(Schritt 3) ist mit synthetischen Räumen getestet (synthetic_view()).
Koordinaten der Punktwolke: OpenCV-Kamera (x rechts, y unten, z nach vorne), Meter.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from .models import Opening, OpeningKind, Room, ScanFlags
from .rules import load_config

FLOOR, WALL, CEILING, DOOR, WINDOW, OTHER = 1, 2, 3, 4, 5, 0


@dataclass
class Measurement:
    width: float                       # gemessen oder Mindestmaß (siehe flags.width_known)
    depth: float
    height: Optional[float]
    camera_height: float
    camera_xy: tuple[float, float]     # Kameraposition im Raum (Draufsicht)
    walls: dict[str, float]            # sichtbare Wände: Name → Lage (m) im ausgerichteten Bodensystem
    openings: list[Opening]
    flags: ScanFlags
    notes: list[str] = field(default_factory=list)

    def to_room(self, room_type: str) -> Room:
        return Room(room_type, round(self.width, 2), round(self.depth, 2), round(self.height or 2.5, 2),
                    list(self.openings), flags=self.flags)


# ====================================================================== Geometrie (getestet)
def _ransac_plane(P: np.ndarray, iters: int, tol: float, rng: np.random.Generator):
    best, best_n = None, -1
    n = len(P)
    for _ in range(iters):
        a, b, c = P[rng.choice(n, 3, replace=False)]
        nrm = np.cross(b - a, c - a)
        L = np.linalg.norm(nrm)
        if L < 1e-9:
            continue
        nrm /= L
        d = -nrm @ a
        cnt = int((np.abs(P @ nrm + d) < tol).sum())
        if cnt > best_n:
            best, best_n = (nrm, d), cnt
    nrm, d = best
    inl = np.abs(P @ nrm + d) < tol
    # Feinanpassung per SVD auf den Inliern
    Q = P[inl]
    c = Q.mean(axis=0)
    nrm = np.linalg.svd(Q - c)[2][-1]
    return nrm, -nrm @ c


def _peak(values: np.ndarray, bin_m: float, min_count: int) -> Optional[float]:
    if len(values) < min_count:
        return None
    lo, hi = values.min(), values.max()
    bins = max(1, int(math.ceil((hi - lo) / bin_m)))
    hist, edges = np.histogram(values, bins=bins, range=(lo, lo + bins * bin_m))
    k = int(np.argmax(hist))
    if hist[k] + (hist[k - 1] if k > 0 else 0) + (hist[k + 1] if k + 1 < len(hist) else 0) < min_count:
        return None
    sel = values[(values >= edges[max(0, k - 1)]) & (values <= edges[min(len(edges) - 1, k + 2)])]
    return float(np.median(sel))


def measure_pointmap(points: np.ndarray, labels: np.ndarray, valid: Optional[np.ndarray] = None,
                     params: Optional[dict] = None, seed: int = 0) -> Measurement:
    """points: (H, W, 3) metrisch in Kamerakoordinaten; labels: (H, W) mit FLOOR/WALL/…"""
    p = params or load_config().defaults["vision"]
    rng = np.random.default_rng(seed)
    P = points.reshape(-1, 3).astype(float)
    L = labels.reshape(-1)
    ok = np.isfinite(P).all(axis=1) & (np.linalg.norm(P, axis=1) > 1e-6)
    if valid is not None:
        ok &= valid.reshape(-1)
    P, L = P[ok], L[ok]
    if len(P) > p["max_points"]:
        idx = rng.choice(len(P), p["max_points"], replace=False)
        P, L = P[idx], L[idx]
    notes = []

    # ---- 1. Boden
    F = P[L == FLOOR]
    if len(F) < 50:
        raise ValueError("Zu wenig Bodenfläche im Bild erkannt – bitte so fotografieren, dass der Boden sichtbar ist.")
    nrm, d = _ransac_plane(F, p["ransac_iterations"], p["floor_inlier_m"], rng)
    if nrm @ np.array([0.0, -1.0, 0.0]) < 0:          # Normale soll nach oben zeigen (Kamera-y zeigt nach unten)
        nrm, d = -nrm, -d
    cam_h = float(d)                                   # Abstand Kamera (Ursprung) zur Bodenebene
    up = nrm
    fwd = np.array([0.0, 0.0, 1.0]) - up * up[2]       # Kamerablick auf den Boden projiziert
    fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, up)                          # rechtsdrehend: x rechts
    right /= np.linalg.norm(right)
    h = P @ up + d                                     # Höhe über dem Boden
    u, v = P @ right, P @ fwd                          # Bodenkoordinaten (Kamera bei 0, 0)

    # ---- 2. Manhattan-Ausrichtung aus den Wandpunkten
    band = (L == WALL) & (h > p["wall_height_band_m"][0]) & (h < p["wall_height_band_m"][1])
    wu, wv = u[band], v[band]
    if len(wu) < 50:
        raise ValueError("Zu wenig Wandfläche im Bild erkannt.")
    best_a, best_s = 0.0, -1.0
    for a in np.arange(-45.0, 45.0, p["manhattan_step_deg"]):
        t = math.radians(a)
        ru = wu * math.cos(t) + wv * math.sin(t)
        rv = -wu * math.sin(t) + wv * math.cos(t)
        s = 0.0
        for vals in (ru, rv):
            hist, _ = np.histogram(vals, bins=max(1, int((vals.max() - vals.min()) / p["bin_m"])))
            s += float((hist.astype(float) ** 2).sum())
        if s > best_s:
            best_a, best_s = a, s
    t = math.radians(best_a)
    rot = lambda U, V: (U * math.cos(t) + V * math.sin(t), -U * math.sin(t) + V * math.cos(t))
    wu, wv = rot(wu, wv)
    fu, fv = rot(u[L == FLOOR], v[L == FLOOR])

    # ---- 3. Wandlinien: in jeder Richtung der äußerste kräftige Peak
    min_cnt = max(30, int(p["min_wall_share"] * len(wu)))
    walls: dict[str, float] = {}
    for name, vals, other, sign in (("left", wu, wv, -1), ("right", wu, wv, 1), ("top", wv, wu, 1), ("bottom", wv, wu, -1)):
        side = vals[(vals * sign) > 0.3]
        oth = other[(vals * sign) > 0.3]
        if len(side) < min_cnt:
            continue
        # äußerster Peak: Werte nahe am Extrem dieser Seite
        q = np.quantile(side * sign, 0.97) * sign
        near = np.abs(side - q) < 0.25
        pk = _peak(side[near], p["bin_m"], min_cnt)
        if pk is None:
            continue
        along = oth[np.abs(side - pk) < 2 * p["bin_m"]]
        if len(along) < min_cnt or along.max() - along.min() < p["min_wall_extent_m"]:
            continue
        walls[name] = pk

    # ---- 4. Maße
    u_lo = walls.get("left", float(fu.min()))
    u_hi = walls.get("right", float(fu.max()))
    v_hi = walls.get("top", float(fv.max()))
    v_lo = walls.get("bottom", min(0.0, float(fv.min())))   # Kamera steht im Raum
    width, depth = u_hi - u_lo, v_hi - v_lo
    width_known = "left" in walls and "right" in walls
    depth_known = "top" in walls and "bottom" in walls
    Hc = h[L == CEILING]
    height = float(np.median(Hc)) if len(Hc) > 50 else None

    # ---- 5. Türen / Fenster
    def to_room(U, V):                                       # Bodensystem → Raumkoordinaten
        return U - u_lo, V - v_lo

    openings = []
    for lab, kind in ((DOOR, OpeningKind.DOOR), (WINDOW, OpeningKind.WINDOW)):
        sel = L == lab
        if sel.sum() < p["min_opening_points"]:
            continue
        ou, ov = rot(u[sel], v[sel])
        oh = h[sel]
        X, Y = to_room(ou, ov)
        # nächste Wand je Punkt; Mehrheitsentscheid
        dist = {"left": np.abs(X), "right": np.abs(X - width), "bottom": np.abs(Y), "top": np.abs(Y - depth)}
        wall = min(dist, key=lambda w: float(np.median(dist[w])))
        on = dist[wall] < p["opening_wall_tol_m"]
        if on.sum() < p["min_opening_points"]:
            continue
        along = (X if wall in ("bottom", "top") else Y)[on]
        a, b = float(np.quantile(along, 0.02)), float(np.quantile(along, 0.98))
        Lw = width if wall in ("bottom", "top") else depth
        a, b = max(0.0, a), min(Lw, b)
        if b - a < 0.3:
            continue
        sill = None if kind == OpeningKind.DOOR else round(float(np.quantile(oh[on], 0.02)), 2)
        if kind == OpeningKind.WINDOW and sill is not None and sill < 0.15:
            kind, sill = OpeningKind.BALCONY_DOOR, 0.0           # bodentief → Balkon-/Fenstertür
        openings.append(Opening(kind, wall, round(a, 2), round(b - a, 2), sill_height=sill,
                                is_main=(kind == OpeningKind.DOOR)))

    visible = tuple(w for w in ("bottom", "right", "top", "left") if w in walls)
    flags = ScanFlags(
        missing_door=not any(o.kind == OpeningKind.DOOR for o in openings),
        partial_view=len(walls) < 3,
        unknown_dimensions=not (width_known and depth_known),
        unknown_windows=not any(o.is_window for o in openings) and len(walls) < 4,
        visible_walls=visible, width_known=width_known, depth_known=depth_known,
        camera_xy=(round(-u_lo, 2), round(-v_lo, 2)))
    if not depth_known:
        notes.append(f"Tiefe nur als Mindestmaß bekannt ({depth:.2f} m) – die Wand hinter der Kamera ist nicht im Bild.")
    if not width_known:
        notes.append(f"Breite nur als Mindestmaß bekannt ({width:.2f} m).")
    return Measurement(width, depth, height, cam_h, (-u_lo, -v_lo), walls, openings, flags, notes)


# ====================================================================== Synthetische Testräume
def synthetic_view(width: float, depth: float, height: float = 2.5, cam_xy=(0.5, 0.5), cam_h: float = 1.4,
                   yaw_deg: float = 0.0, pitch_deg: float = -10.0, hfov_deg: float = 70.0, size=(160, 120),
                   openings: Optional[list[Opening]] = None, noise: float = 0.0, seed: int = 0):
    """Rendert einen Quaderraum aus Kamerasicht: (points, labels). Kamera schaut bei yaw=0 Richtung Wand „top“.
    Dient zum Testen von measure_pointmap() mit exakt bekannten Maßen."""
    W, H = size
    f = (W / 2) / math.tan(math.radians(hfov_deg) / 2)
    jj, ii = np.meshgrid(np.arange(W), np.arange(H))
    dirs_cam = np.stack([(jj + 0.5 - W / 2) / f, (ii + 0.5 - H / 2) / f, np.ones_like(jj, float)], -1)
    yaw, pitch = math.radians(yaw_deg), math.radians(pitch_deg)
    # Welt: X rechts (Raum-x), Y nach vorne (Raum-y), Z oben. Kamera: x rechts, y unten, z vorne.
    R_pitch = np.array([[1, 0, 0], [0, math.cos(pitch), -math.sin(pitch)], [0, math.sin(pitch), math.cos(pitch)]])
    base = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float)      # Kamera → Welt bei yaw=pitch=0
    R_yaw = np.array([[math.cos(yaw), math.sin(yaw), 0], [-math.sin(yaw), math.cos(yaw), 0], [0, 0, 1]])
    Rcw = R_yaw @ base @ R_pitch
    D = dirs_cam @ Rcw.T
    C = np.array([cam_xy[0], cam_xy[1], cam_h])
    tbest = np.full((H, W), np.inf)
    lab = np.zeros((H, W), int)
    hitwall = np.full((H, W), "", object)
    planes = [("floor", 2, 0.0), ("ceiling", 2, height), ("left", 0, 0.0), ("right", 0, width),
              ("bottom", 1, 0.0), ("top", 1, depth)]
    with np.errstate(divide="ignore", invalid="ignore"):
        for name, ax, val in planes:
            t = (val - C[ax]) / D[..., ax]
            Pt = C + t[..., None] * D
            inside = (t > 1e-6) & (Pt[..., 0] >= -1e-6) & (Pt[..., 0] <= width + 1e-6) & \
                     (Pt[..., 1] >= -1e-6) & (Pt[..., 1] <= depth + 1e-6) & (Pt[..., 2] >= -1e-6) & \
                     (Pt[..., 2] <= height + 1e-6)
            better = inside & (t < tbest)
            tbest[better] = t[better]
            lab[better] = {"floor": FLOOR, "ceiling": CEILING}.get(name, WALL)
            hitwall[better] = name
    Pw = C + tbest[..., None] * D
    for o in openings or []:
        on = hitwall == o.wall
        along = Pw[..., 0] if o.wall in ("bottom", "top") else Pw[..., 1]
        z0 = 0.0 if o.kind == OpeningKind.DOOR else (o.sill_height or 0.0)
        m = on & (along >= o.offset) & (along <= o.end) & (Pw[..., 2] >= z0) & (Pw[..., 2] <= z0 + o.height)
        lab[m] = DOOR if o.kind == OpeningKind.DOOR else WINDOW
    Pc = (Pw - C) @ Rcw                                    # Welt → Kamera
    if noise > 0:
        rng = np.random.default_rng(seed)
        Pc = Pc * (1 + rng.normal(0, noise, Pc.shape[:2])[..., None])
    return Pc, lab


# ====================================================================== Modell-Backends (optional)
def _device():
    import torch
    if torch.cuda.is_available():
        return torch.device("cuda")
    if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


def backproject(depth: np.ndarray, focal_px: float) -> np.ndarray:
    H, W = depth.shape
    jj, ii = np.meshgrid(np.arange(W), np.arange(H))
    x = (jj + 0.5 - W / 2) / focal_px * depth
    y = (ii + 0.5 - H / 2) / focal_px * depth
    return np.stack([x, y, depth], -1)


def estimate_pointmap(rgb: np.ndarray, backend: Optional[str] = None, focal_px: Optional[float] = None):
    """Metrische Punktwolke (H, W, 3) + Gültigkeitsmaske. Empfohlen: moge2 (liefert Punkte UND Brennweite)."""
    cfg = load_config().defaults["vision"]
    backend = backend or cfg["depth_backend"]
    name = cfg["models"][backend]
    import torch
    dev = _device()
    H, W = rgb.shape[:2]
    if backend == "moge2":                       # pip install git+https://github.com/microsoft/MoGe.git
        from moge.model.v2 import MoGeModel
        model = MoGeModel.from_pretrained(name).to(dev).eval()
        inp = torch.tensor(rgb / 255.0, dtype=torch.float32, device=dev).permute(2, 0, 1)
        with torch.no_grad():
            out = model.infer(inp)
        return out["points"].cpu().numpy(), out["mask"].cpu().numpy().astype(bool)
    if backend == "depth_pro":                   # transformers ≥ 4.48, Lizenz: Apple-ASCL (Forschung)
        from PIL import Image
        from transformers import DepthProForDepthEstimation, DepthProImageProcessorFast
        proc = DepthProImageProcessorFast.from_pretrained(name)
        model = DepthProForDepthEstimation.from_pretrained(name).to(dev).eval()
        inputs = proc(images=Image.fromarray(rgb), return_tensors="pt").to(dev)
        with torch.no_grad():
            out = model(**inputs)
        post = proc.post_process_depth_estimation(out, target_sizes=[(H, W)])[0]
        depth = post["predicted_depth"].cpu().numpy()
        f = focal_px or float(post["focal_length"])
        return backproject(depth, f), np.isfinite(depth)
    if backend == "da2_metric":                  # wie bisher in foto3d.py; braucht Brennweite (EXIF)
        from PIL import Image
        from transformers import AutoImageProcessor, AutoModelForDepthEstimation
        proc = AutoImageProcessor.from_pretrained(name)
        model = AutoModelForDepthEstimation.from_pretrained(name).to(dev).eval()
        inputs = proc(images=Image.fromarray(rgb), return_tensors="pt").to(dev)
        with torch.no_grad():
            d = model(**inputs).predicted_depth
        d = torch.nn.functional.interpolate(d[:, None], size=(H, W), mode="bilinear", align_corners=False)[0, 0]
        depth = d.cpu().numpy()
        f = focal_px or (W / 2) / math.tan(math.radians(cfg["default_hfov_deg"]) / 2)
        return backproject(depth, f), np.isfinite(depth)
    raise ValueError(f"Unbekanntes Tiefen-Backend '{backend}' (moge2 | depth_pro | da2_metric)")


def segment_structure(rgb: np.ndarray, backend: Optional[str] = None) -> np.ndarray:
    """Labelkarte (H, W) mit FLOOR/WALL/CEILING/DOOR/WINDOW aus einer ADE20K-Segmentierung."""
    cfg = load_config().defaults["vision"]
    backend = backend or cfg["seg_backend"]
    if backend != "oneformer":
        raise ValueError(f"Unbekanntes Segmentierungs-Backend '{backend}'")
    import torch
    from PIL import Image
    from transformers import OneFormerForUniversalSegmentation, OneFormerProcessor
    name = cfg["models"]["oneformer"]
    proc = OneFormerProcessor.from_pretrained(name)
    model = OneFormerForUniversalSegmentation.from_pretrained(name).to(_device()).eval()
    inputs = proc(images=Image.fromarray(rgb), task_inputs=["semantic"], return_tensors="pt").to(model.device)
    with torch.no_grad():
        out = model(**inputs)
    seg = proc.post_process_semantic_segmentation(out, target_sizes=[rgb.shape[:2]])[0].cpu().numpy()
    lab = np.full(seg.shape, OTHER, int)
    ids = {"floor": FLOOR, "wall": WALL, "ceiling": CEILING, "door": DOOR, "window": WINDOW}
    for key, code in ids.items():
        for ade in cfg["ade20k_labels"][key]:
            lab[seg == ade] = code
    return lab


def measure_photos_multiview(paths: list[str]) -> Measurement:
    """Zwei (oder mehr) Fotos desselben Raums → EINE metrische Punktwolke (Depth Anything 3, Mehrbild-Modus mit
    Kameraposen) → Vermessung im System der ersten Kamera. Dadurch wird auch die Wand hinter Foto 1 gemessen.
    pip install depth-anything-3   (bzw. git clone https://github.com/ByteDance-Seed/Depth-Anything-3)"""
    from depth_anything_3.api import DepthAnything3          # ImportError → Aufrufer fällt zurück
    cfg = load_config().defaults["vision"]
    dev = _device()
    model = DepthAnything3.from_pretrained(cfg["models"]["da3_multiview"]).to(dev)
    pred = model.inference(paths)
    depth = np.asarray(pred.depth)                       # (N, H, W) Meter
    K = np.asarray(pred.intrinsics)                      # (N, 3, 3)
    E = np.asarray(pred.extrinsics)                      # (N, 3, 4) Welt → Kamera
    imgs = np.asarray(pred.processed_images)             # (N, H, W, 3)
    R0, t0 = E[0, :, :3], E[0, :, 3]
    pts, labs = [], []
    for i in range(depth.shape[0]):
        H, W = depth[i].shape
        jj, ii = np.meshgrid(np.arange(W), np.arange(H))
        ray = np.stack([jj + 0.5, ii + 0.5, np.ones_like(jj, float)], -1) @ np.linalg.inv(K[i]).T
        Xc = ray * depth[i][..., None]
        R, t = E[i, :, :3], E[i, :, 3]
        Xw = (Xc - t) @ R                                  # R^T (Xc − t)
        pts.append((Xw @ R0.T + t0).reshape(-1, 3))        # ins System der ersten Kamera
        labs.append(segment_structure(imgs[i]).reshape(-1))
    P = np.concatenate(pts)[None]
    Lb = np.concatenate(labs)[None]
    m = measure_pointmap(P, Lb)
    m.notes.append(f"{len(paths)} Fotos mit Depth Anything 3 zu einer 3D-Szene zusammengesetzt.")
    return m


def measure_photo(path: str, depth_backend: Optional[str] = None, focal_px: Optional[float] = None) -> Measurement:
    """Foto vermessen (lädt die Modelle; GPU/MPS empfohlen)."""
    from PIL import Image, ImageOps
    rgb = np.asarray(ImageOps.exif_transpose(Image.open(path)).convert("RGB"))
    pts, valid = estimate_pointmap(rgb, depth_backend, focal_px)
    lab = segment_structure(rgb)
    return measure_pointmap(pts, lab, valid)
