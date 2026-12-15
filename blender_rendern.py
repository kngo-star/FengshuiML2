"""Fotorealistische Testzimmer mit bekannten Maßen rendern (BlenderProc).

    blenderproc run blender_rendern.py szenen.json zielordner [samples]

Die Szenen schreibt blender_pruefen.py. Alles ist selbst modelliert (kein Datensatz nötig). Koordinaten wie im Projekt:
x nach rechts, y nach hinten, z = Höhe; Möbel mit rot = 0 schauen nach +y, rot zählt im Uhrzeigersinn."""
import blenderproc as bp

import json
import math
import os
import random
import sys

import bpy
import numpy as np

MAT = {}


def material(name, farbe, rau=0.6, holz=False, stoff=False):
    if name in MAT:
        return MAT[name]
    m = bp.material.create(name)
    m.set_principled_shader_value("Base Color", [*farbe, 1])
    m.set_principled_shader_value("Roughness", rau)
    if holz or stoff:
        n, l = m.blender_obj.node_tree.nodes, m.blender_obj.node_tree.links
        bsdf = next(k for k in n if k.type == "BSDF_PRINCIPLED")
        tc, mp, no, cr = (n.new(t) for t in ("ShaderNodeTexCoord", "ShaderNodeMapping", "ShaderNodeTexNoise", "ShaderNodeValToRGB"))
        mp.inputs["Scale"].default_value = (2, 25, 25) if holz else (6, 6, 6)
        no.inputs["Detail"].default_value = 8
        for i, f in ((0, 0.62 if holz else 0.85), (1, 1.15)):
            cr.color_ramp.elements[i].color = (*[min(1, c * f) for c in farbe], 1)
        cr.color_ramp.elements[0].position, cr.color_ramp.elements[1].position = 0.3, 0.7
        l.new(tc.outputs["Object"], mp.inputs[0]); l.new(mp.outputs[0], no.inputs["Vector"])
        l.new(no.outputs[0], cr.inputs[0]); l.new(cr.outputs[0], bsdf.inputs["Base Color"])
        if stoff:
            b = n.new("ShaderNodeBump"); b.inputs["Strength"].default_value = 0.35
            l.new(no.outputs[0], b.inputs["Height"]); l.new(b.outputs[0], bsdf.inputs["Normal"])
    MAT[name] = m
    return m


def dielen():
    """Parkett: Dielen (Ziegelmuster) mit Holzmaserung."""
    m = bp.material.create("dielen")
    n, l = m.blender_obj.node_tree.nodes, m.blender_obj.node_tree.links
    bsdf = next(k for k in n if k.type == "BSDF_PRINCIPLED")
    tc, br = n.new("ShaderNodeTexCoord"), n.new("ShaderNodeTexBrick")
    for k, w in {"Color1": (.42, .25, .13, 1), "Color2": (.52, .33, .18, 1), "Mortar": (.15, .09, .05, 1), "Scale": 1.0,
                 "Mortar Size": .003, "Brick Width": 1.2, "Row Height": .14}.items():
        br.inputs[k].default_value = w
    l.new(tc.outputs["Object"], br.inputs["Vector"]); l.new(br.outputs["Color"], bsdf.inputs["Base Color"])
    m.set_principled_shader_value("Roughness", 0.35)
    return m


class Bau:
    """Baut Teile in Möbelkoordinaten (Mitte = 0/0, Boden = 0, vorne = +y) und stellt sie in den Raum."""

    def __init__(self, x, y, rot, kat):
        self.x, self.y, self.w, self.kat = x, y, -math.radians(rot), kat

    def kasten(self, x, y, z, b, t, h, mat, rund=0.006, falten=0.0):
        o = bp.object.create_primitive("CUBE")
        o.set_scale([b / 2, t / 2, h / 2]); o.persist_transformation_into_mesh(location=False, rotation=False)
        if falten:                                              # Bettdecke, Kissen: weich und etwas zerknittert
            o.add_modifier("SUBSURF", levels=5, render_levels=5, subdivision_type="SIMPLE")
            o.add_modifier("BEVEL", width=min(h * .45, .06), segments=4)
            tex = bpy.data.textures.new("falten", "CLOUDS"); tex.noise_scale = 0.28
            o.add_modifier("DISPLACE", texture=tex, strength=falten, texture_coords="GLOBAL")
        elif rund:
            o.add_modifier("BEVEL", width=min(rund, b / 4, t / 4, h / 4), segments=3)
        c, s = math.cos(self.w), math.sin(self.w)
        o.set_location([self.x + c * x - s * y, self.y + s * x + c * y, z + h / 2]); o.set_rotation_euler([0, 0, self.w])
        o.replace_materials(mat); o.set_cp("category_id", self.kat)
        return o


def moebel(m, kat, rng):
    b, t, h = m["breite"], m["tiefe"], m["hoehe"]
    k = Bau(m["x"], m["y"], m["rot"], kat).kasten
    holz = [material("eiche", (.55, .38, .22), holz=True), material("nuss", (.24, .13, .07), holz=True),
            material("weiss", (.8, .8, .78), .4)][m.get("holz", rng.randrange(3))]
    metall, weiss = material("metall", (.3, .3, .3), .3), material("laken", (.82, .81, .78), .9, stoff=True)
    typ = m["typ"]
    if typ == "bett":
        decke = material("decke%d" % rng.randrange(3), rng.choice([(.25, .35, .5), (.6, .55, .45), (.45, .2, .2)]), .95, stoff=True)
        k(0, 0, .08, b, t, max(h - .28, .08), holz)
        k(0, 0, h - .2, b - .04, t - .05, .18, weiss, .05)
        k(0, t * .12, h - .07, b + .02, t * .72, .07, decke, falten=.03)
        n = 2 if b > 1.3 else 1
        for i in range(n):
            k((i - (n - 1) / 2) * b / n, -t / 2 + .28, h - .02, b / n * .82, .42, .13, weiss, falten=.03)
        if m.get("kopfteil"):
            k(0, -t / 2 + .03, 0, b, .06, h + m["kopfteil"], holz, .02)
    elif typ in ("schrank", "kommode", "nachttisch"):
        k(0, -.01, 0, b, t - .02, h, holz)
        if typ == "schrank":
            n = max(2, round(b / .5))
            for i in range(n):
                cx = (i - (n - 1) / 2) * b / n
                k(cx, t / 2 - .01, .07, b / n - .008, .02, h - .1, holz)
                k(cx + (.5 - i % 2) * 2 * (b / n / 2 - .05), t / 2 + .015, h * .45, .015, .025, .18, metall)
        else:
            n = 4 if h > .7 else 2
            for i in range(n):
                k(0, t / 2 - .01, .05 + i * (h - .08) / n, b - .04, .02, (h - .08) / n - .012, holz)
                k(0, t / 2 + .012, .05 + (i + .5) * (h - .08) / n, min(.16, b / 3), .02, .015, metall)
    elif typ == "regal":
        for sx in (-1, 1):
            k(sx * (b / 2 - .01), 0, 0, .02, t, h, holz)
        k(0, -t / 2 + .005, 0, b, .01, h, holz)
        n = max(2, round(h / .35))
        for i in range(n + 1):
            z = i * (h - .02) / n
            k(0, 0, z, b - .04, t, .02, holz)
            x = -b / 2 + .04
            while i < n and x < b / 2 - .12:
                d, hb = rng.uniform(.02, .05), rng.uniform(.6, .9) * (h / n - .03)
                if rng.random() < .8:
                    k(x + d / 2, .02, z + .02, d, t * .7, hb, material("buch%d" % rng.randrange(5), [(.5, .1, .1), (.1, .2, .4), (.1, .3, .2), (.7, .6, .4), (.1, .1, .1)][rng.randrange(5)]), .002)
                x += d + .003
    elif typ in ("schreibtisch", "hocker", "beistelltisch", "esstisch", "couchtisch"):
        k(0, 0, h - .035, b, t, .035, holz, .01)
        d = .035 if typ == "hocker" else .05
        for sx in (-1, 1):
            for sy in (-1, 1):
                k(sx * (b / 2 - d), sy * (t / 2 - d), 0, d, d, h - .035, holz)
        if typ == "schreibtisch":                               # Laptop, Personenseite = -y
            k(0, 0, h, .34, .24, .018, metall); k(0, .12, h + .01, .34, .012, .22, material("schirm", (.03, .04, .06), .2))
    elif typ == "stuhl":
        k(0, 0, .43, b, t * .9, .04, holz, .01)
        for sx in (-1, 1):
            for sy in (-1, 1):
                k(sx * (b / 2 - .025), sy * (t / 2 - .05), 0, .035, .035, .43 if sy > 0 else h, holz)
        k(0, -t / 2 + .05, h - .28, b - .06, .02, .26, holz)
    elif typ == "sofa":
        st = material("sofa", (.3, .34, .36), .95, stoff=True)
        k(0, 0, .08, b, t, .3, st, .04); k(0, -t / 2 + .12, .3, b, .24, h - .3, st, .06)
        for sx in (-1, 1):
            k(sx * (b / 2 - .1), 0, .1, .2, t, .5, st, .05)
            k(sx * (b / 4 - .05), .08, .36, b / 2 - .12, t - .3, .13, st, .04)
    else:
        k(0, 0, 0, b, t, h, holz)


def raum(r, rng):
    B, T, H = r["breite"], r["tiefe"], r["hoehe"]
    wand = material("wand", rng.choice([(.78, .76, .72), (.65, .7, .68), (.75, .66, .55)]), .9)
    weiss = material("lack", (.85, .85, .83), .35)
    k = Bau(0, 0, 0, 1).kasten
    o = k(B / 2, T / 2, -.1, B, T, .1, dielen(), 0); o.set_cp("category_id", 2)
    k(B / 2, T / 2, H, B + .4, T + .4, .1, material("decke_raum", (.9, .9, .89), .9), 0)
    for w in ("unten", "oben", "links", "rechts"):
        quer = w in ("unten", "oben")
        L, aussen = (B if quer else T), {"unten": -.1, "oben": T + .1, "links": -.1, "rechts": B + .1}[w]

        def teil(von, bis, z0, z1, mat=wand, dick=.2, versatz=0.0):
            if bis - von < 1e-3 or z1 - z0 < 1e-3:
                return
            m, a = (von + bis) / 2, aussen + versatz
            (k(m, a, z0, bis - von, dick, z1 - z0, mat, 0) if quer else k(a, m, z0, dick, bis - von, z1 - z0, mat, 0))
        innen = {"unten": 1, "links": 1, "oben": -1, "rechts": -1}[w]
        pos = 0.0
        for f in sorted((o for o in r["oeffnungen"] if o["wand"] == w), key=lambda o: o["von"]):
            a, e = f["von"], f["von"] + f["breite"]
            z0 = f["bruestung"] if f["typ"] == "fenster" else 0.0
            z1 = min(z0 + f["hoehe"], H - .05) if f["typ"] == "fenster" else 2.05
            teil(pos, a, 0, H); teil(a, e, 0, z0); teil(a, e, z1, H)
            if f["typ"] == "tuer":
                teil(a + .04, e - .04, 0, z1 - .04, weiss, .04, innen * .08)
                teil(e - .14, e - .06, 1.0, 1.03, material("metall", (.3, .3, .3), .3), .03, innen * .13)
                for x in (a, e - .07):
                    teil(x, x + .07, 0, z1 + .03, weiss, .03, innen * .11)
                teil(a, e, z1 - .04, z1 + .03, weiss, .03, innen * .11)
            else:                                               # Rahmen, Sprossen, helles Draußen
                for x in (a, (a + e) / 2 - .03, e - .06):
                    teil(x, x + .06, z0, z1, weiss, .06)
                teil(a, e, z0, z0 + .06, weiss, .07); teil(a, e, z1 - .06, z1, weiss, .07)
                if z0 > .1:
                    teil(a - .05, e + .05, z0 - .03, z0, weiss, .2, innen * .1)
                m = (a + e) / 2
                li = bp.types.Light(); li.set_type("AREA"); li.set_energy(65 * f["breite"] * (z1 - z0))
                li.blender_obj.data.shape = "RECTANGLE"
                li.blender_obj.data.size, li.blender_obj.data.size_y = f["breite"], z1 - z0
                li.set_location([m, aussen - innen * .25, (z0 + z1) / 2] if quer else [aussen - innen * .25, m, (z0 + z1) / 2])
                li.set_rotation_euler([math.pi / 2, 0, {"unten": math.pi, "oben": 0, "links": math.pi / 2, "rechts": -math.pi / 2}[w]])
            pos = e
        teil(pos, L, 0, H)
        teil(0, L, 0, .07, weiss, .015, innen * .107) if not any(o["wand"] == w and o["typ"] != "fenster" for o in r["oeffnungen"]) else None
    lampe = bp.types.Light(); lampe.set_location([B / 2, T / 2, H - .25]); lampe.set_energy(B * T * 3.5); lampe.set_radius(.2)


def main():
    szenen, ziel = json.load(open(sys.argv[1], encoding="utf-8")), sys.argv[2]
    samples = int(sys.argv[3]) if len(sys.argv) > 3 else 24
    os.makedirs(ziel, exist_ok=True)
    for i, s in enumerate(szenen):
        datei = os.path.join(ziel, s["name"] + ".jpg")
        if os.path.exists(datei):
            continue
        MAT.clear()
        bp.init() if i == 0 else bp.clean_up(clean_up_camera=True)
        rng = random.Random(s["name"])
        raum(s["raum"], rng)
        for j, m in enumerate(s["moebel"]):
            moebel(m, 10 + j, rng)
        bp.camera.set_resolution(960, 640)
        bp.camera.set_intrinsics_from_blender_params(math.radians(s["blickwinkel"]), lens_unit="FOV")
        kam, hin = np.array(s["kamera"]), np.array(s["ziel"])
        bp.camera.add_camera_pose(bp.math.build_transformation_mat(kam, bp.camera.rotation_from_forward_vec(hin - kam)), frame=0)
        bp.renderer.set_world_background([.75, .85, 1.0], 1.6)
        bp.renderer.set_max_amount_of_samples(samples)
        bp.renderer.set_light_bounces(diffuse_bounces=4, glossy_bounces=2, max_bounces=5)
        if i == 0:
            bp.renderer.enable_depth_output(False)
        d = bp.renderer.render()
        from PIL import Image
        Image.fromarray(d["colors"][0]).save(datei, quality=93)
        np.savez_compressed(datei[:-4] + ".npz", tiefe=d["depth"][0].astype(np.float32))
        print("GERENDERT", datei, flush=True)


main()
