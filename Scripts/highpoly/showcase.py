"""Cinematic renders of a high-poly .blend in a ruined cathedral. Cycles on the GPU.

blender -b --factory-startup -P Scripts/highpoly/showcase.py -- --input knight.blend --out folder --shots ["full","bust"]
"""
import math, random, sys, time
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / "lib")]
import bpy
import numpy as np
from mathutils import Vector
import bl_common as bc
from hp_lib import *

SHOTS = {"full": ((1.0, -5.0, .80), (.02, 0, 1.36), 48, (1080, 1350)), "bust": ((.62, -2.15, 1.72), (-.02, 0, 1.74), 62, (1350, 1080)), "back": ((-2.2, 4.6, 1.6), (0, 0, 1.3), 50, (1080, 1350))}


def stone(name, a, b, wet=False, bricks=None):
    g = G(name); m, f = g.noise(2.2, 10, .65), g.noise(18, 10, .7); h = g.math("ADD", g.math("MULTIPLY", m, .5), g.math("MULTIPLY", f, .5)); col = g.mix(g.ramp(h, .35, .65), rgb(a), rgb(b))
    nrm = g.bump(h, .9, .05)
    if bricks:
        t = g.n("TexBrick", {"Vector": g.co, "Scale": bricks, "Mortar Size": .012, "Mortar Smooth": .6, "Color1": (.75, .75, .75, 1), "Color2": (1, 1, 1, 1), "Mortar": (0, 0, 0, 1), "Brick Width": .9, "Row Height": .6}); k = g.math("SUBTRACT", 1.0, t.outputs[1])
        col = g.mix(k, rgb("050505"), g.mix(.5, col, g.mix(t.outputs[0], rgb(a), rgb(b)))); nrm = g.bump(k, 1.0, .03, nrm); h = g.math("MULTIPLY", h, k)
    r = g.ramp(f, .3, .7, .6, .85)
    if wet:
        w = g.ramp(g.math("ADD", h, g.math("MULTIPLY", g.noise(.9, 3), .6)), .84, .70); r = g.math("ADD", g.math("MULTIPLY", g.math("SUBTRACT", 1.0, w), .42), .035); col = g.mix(w, col, g.mix(.72, col, rgb("020203")))
        flat = g.n("NewGeometry").outputs["Normal"]; x = g.n("Mix", data_type="VECTOR"); g.set(x.inputs[0], w); g.set(x.inputs[4], nrm); g.set(x.inputs[5], flat); nrm = x.outputs[1]
    return g.surface(Base_Color=col, Roughness=r, Normal=nrm)


def arch(c, w, h, r, mat, n=60):
    """Pointed arch in the xz plane."""
    c = Vector(c); R = w * 1.25; pts = []
    q1 = math.acos((R - w / 2) / R)
    for s in (-1, 1):
        half = [c + Vector((s * (w / 2 - R + R * math.cos(q)), 0, h + R * math.sin(q))) for q in np.linspace(0, q1, n // 2)]
        half = [c + Vector((s * w / 2, 0, 0))] + half; pts += half if s < 0 else half[::-1]
    return tube("arch", pts, r, mat)


def cathedral():
    stone("floor", "1a1b1e", "35353a", True, 1.0); stone("wall", "17181c", "34343a", bricks=1.3); stone("column", "1c1d21", "3b3b40")
    mesh("ground", [(-14, -9, 0), (14, -9, 0), (14, 16, 0), (-14, 16, 0)], [(0, 1, 2, 3)], "floor")
    random.seed(4)
    for y in (2.6, 5.6, 8.6):
        for s in (-1, 1):
            x = s * 2.75
            for q in range(8):
                a = q * math.pi / 4; tube("shaft", [(x + math.cos(a) * .27, y + math.sin(a) * .27, z) for z in (0, 9)], .105, "column", res=8)
            tube("core", [(x, y, 0), (x, y, 9)], .30, "column", res=8)
            for z, r in ((.10, .50), (.26, .44), (.38, .40), (4.2, .43), (4.32, .47)):
                tube("base", [(x, y, z - .05), (x, y, z + .05)], r, "column", res=10)
            for k in (0, .13, -.13):
                o = arch((s * 2.75 + s * 0, y + k, 4.3), 0.01, 0, .01, "column") if False else None
        for k, r in ((0, .16), (.18, .09), (-.18, .09)):
            arch((0, y + k, 0), 5.0, 4.4, r, "column")
    # end wall with a tall window
    glow("moon", "7fa6d8", 1.6); Y = 11.5
    for a, b in (((-14, 0), (-1.5, 14)), ((1.5, 0), (14, 14)), ((-1.5, 0), (1.5, 1.6))):
        mesh("wall", [(a[0], Y, a[1]), (b[0], Y, a[1]), (b[0], Y, b[1]), (a[0], Y, b[1])], [(0, 1, 2, 3)], "wall")
    mesh("sky", [(-1.5, Y + .6, 1.6), (1.5, Y + .6, 1.6), (1.5, Y + .6, 11), (-1.5, Y + .6, 11)], [(0, 1, 2, 3)], "moon")
    for w in (3.0, 2.7):
        arch((0, Y - .1, 1.6), w, 3.6, .10, "column")
    for x in (-.5, .5):
        tube("mullion", [(x, Y, 1.6), (x, Y, 9)], .05, "column")
    for z in (3.0, 4.4, 5.8):
        tube("bar", [(-1.5, Y, z), (1.5, Y, z)], .03, "column")
    for k in range(150):                                                     # rubble
        x, y, r = random.uniform(-4, 4), random.uniform(-1.8, 9), random.random() ** 4 * .16 + .012
        if abs(x) < .75 and y < 1.2 and y > -1:
            continue
        o = ball("rubble", (0, 0, 0), r, "column", (random.uniform(.7, 1.4), random.uniform(.7, 1.2), random.uniform(.5, .9)), 12); o.location = (x, y, r * .3); o.rotation_euler = [random.uniform(0, 6) for _ in range(3)]
        t = bpy.data.textures.get("rock") or bpy.data.textures.new("rock", "VORONOI"); t.noise_scale = .12; mod(o, "SUBSURF", levels=1, render_levels=2); mod(o, "DISPLACE", texture=t, strength=r * .9, mid_level=.5, texture_coords="GLOBAL")
    fog = bpy.data.materials.new("fog"); nt = fog.node_tree; nt.nodes.clear(); o, v = nt.nodes.new("ShaderNodeOutputMaterial"), nt.nodes.new("ShaderNodeVolumeScatter"); v.inputs["Density"].default_value, v.inputs["Anisotropy"].default_value, v.inputs["Color"].default_value = .010, .5, (.80, .88, 1, 1); nt.links.new(v.outputs[0], o.inputs["Volume"])
    MATS["fog"] = fog; a, b = (-13, -8.5, -.2), (13, 11.4, 9); q = [(x, y, z) for z in (a[2], b[2]) for y in (a[1], b[1]) for x in (a[0], b[0])]; mesh("fog", q, [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)], "fog", False)


def light(kind, loc, to, energy, color, size=1.0, spot=None):
    d = bpy.data.lights.new("l", kind); d.energy, d.color = energy, color
    if kind == "AREA":
        d.size = size
    else:
        d.shadow_soft_size = size
    if spot:
        d.spot_size, d.spot_blend = math.radians(spot), .6
    o = bpy.data.objects.new("l", d); bpy.context.scene.collection.objects.link(o); o.location = loc; o.rotation_euler = (Vector(to) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()


def main():
    args = bc.script_args(["input", "out"], {"shots": ["full", "bust"], "add": [], "samples": 160, "scale": 1.0}); bc.open_blend(args["input"])
    for f in args["add"]:
        with bpy.data.libraries.load(str(Path(f).resolve())) as (src, dst):
            dst.objects = src.objects
        for o in dst.objects:
            bpy.context.scene.collection.objects.link(o)
    s = bpy.context.scene; out = Path(args["out"]).resolve(); out.mkdir(parents=True, exist_ok=True)
    cathedral()
    light("AREA", (-2.6, -3.0, 3.6), (0, 0, 1.5), 330, (.86, .92, 1), 1.3)                 # key
    light("AREA", (3.2, -2.4, 1.6), (0, 0, 1.2), 34, (1, .62, .36), 1.6)                   # warm fill
    light("SPOT", (1.9, 3.4, 3.7), (0, 0, 1.55), 1500, (.55, .74, 1), .25, 50)             # cool rim
    light("SPOT", (-2.3, 2.7, 2.5), (0, 0, 1.4), 700, (1, .50, .22), .25, 55)              # warm rim
    light("AREA", (0, 10.8, 6.5), (0, 0, 1.0), 900, (.50, .68, 1), 3.0)                   # moon shafts
    w = bpy.data.worlds.new("w"); s.world = w; w.node_tree.nodes["Background"].inputs[0].default_value = (.012, .016, .024, 1)
    p = bpy.context.preferences.addons["cycles"].preferences; p.compute_device_type = "OPTIX"; p.get_devices()
    for d in p.devices:
        d.use = d.type == "OPTIX"
    s.render.engine = "CYCLES"; c = s.cycles; c.device, c.samples, c.use_denoising, c.denoiser, c.max_bounces, c.volume_bounces, c.sample_clamp_indirect = "GPU", args["samples"], True, "OPENIMAGEDENOISE", 8, 0, 4
    s.view_settings.view_transform = "AgX"; s.view_settings.look = "AgX - Medium High Contrast"; s.view_settings.exposure = .35
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); s.collection.objects.link(cam); s.camera = cam; done = {}
    for name in args["shots"]:
        t = time.time(); loc, to, lens, res = SHOTS[name]; cam.location = loc; cam.rotation_euler = (Vector(to) - Vector(loc)).to_track_quat("-Z", "Y").to_euler(); cam.data.lens = lens
        cam.data.dof.use_dof, cam.data.dof.focus_distance, cam.data.dof.aperture_fstop = True, (Vector(to) - Vector(loc)).length - .12, 2.8 if name != "bust" else 4
        s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = *res, int(100 * args["scale"]); s.render.filepath = str(out / f"{name}.png"); bpy.ops.render.render(write_still=True); done[name] = round(time.time() - t, 1)
    bc.finish(args, seconds=done)


if __name__ == "__main__":
    main()
