"""Render QA views: front, side, back, 45 degree, wireframe, and the rig if there is one.

blender -b --factory-startup --python Scripts/rendering/render_views.py -- --input a.blend --out_dir Preview --size 512
"""
import math, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import bpy
from mathutils import Vector
import bl_common as bc

VIEWS = {"front": (0, 8), "side": (90, 8), "back": (180, 8), "three_quarter": (40, 18)}


def stage(size, ground=None):
    s = bpy.context.scene
    bc.set_engine("BLENDER_EEVEE")
    s.eevee.taa_render_samples = 16
    s.render.resolution_x = s.render.resolution_y = size
    s.render.film_transparent = True
    s.view_settings.view_transform = "Standard"
    w = bpy.data.worlds.new("as_world"); s.world = w
    bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND") if w.node_tree and w.node_tree.nodes else None
    if bg is None:
        bg = w.node_tree.nodes.new("ShaderNodeBackground"); o = w.node_tree.nodes.new("ShaderNodeOutputWorld"); w.node_tree.links.new(bg.outputs[0], o.inputs[0])
    bg.inputs[0].default_value, bg.inputs[1].default_value = (0.30, 0.33, 0.40, 1), 0.9
    rig = bpy.data.objects.new("as_camera_rig", None); s.collection.objects.link(rig); rig["as_helper"] = 1
    for name, energy, rot, col in (("key", 3.2, (50, 0, -35), (1, .96, .9)), ("fill", 1.0, (60, 0, 60), (.75, .85, 1)), ("rim", 2.2, (-55, 0, 20), (.8, .9, 1))):
        l = bpy.data.lights.new(name, "SUN"); l.energy, l.color, l.angle = energy, col, 0.05
        ob = bpy.data.objects.new(name, l); ob.rotation_euler = [math.radians(a) for a in rot]; ob.parent = rig; s.collection.objects.link(ob); ob["as_helper"] = 1
    cam = bpy.data.objects.new("as_camera", bpy.data.cameras.new("as_camera")); s.collection.objects.link(cam); cam["as_helper"] = 1
    cam.data.type = "ORTHO"; cam.parent = rig; s.camera = cam
    return rig, cam


def aim(rig, cam, centre, radius, azimuth, elevation):
    """azimuth 0 looks at the front (camera at -Y); positive turns toward the asset's left side (+X)."""
    rig.location = centre
    rig.rotation_euler = (0, 0, math.radians(azimuth))
    e = math.radians(elevation)
    cam.location = Vector((0, -math.cos(e), math.sin(e))) * radius * 4
    cam.rotation_euler = (math.pi / 2 - e, 0, 0)
    cam.data.ortho_scale, cam.data.clip_end = radius * 2.1, radius * 10


def shoot(path):
    bpy.context.scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    return str(path)


def flat_material(name, colour):
    m = bpy.data.materials.new(name); nt = m.node_tree; nt.nodes.clear()
    e, o = nt.nodes.new("ShaderNodeEmission"), nt.nodes.new("ShaderNodeOutputMaterial")
    e.inputs[0].default_value = colour; nt.links.new(e.outputs[0], o.inputs[0])
    return m


def main():
    args = bc.script_args(["input", "out_dir"], {"size": 512, "wireframe": True, "rig": True})
    if not str(args["input"]).endswith(".blend"):
        bc.reset()
    bc.import_model(args["input"])
    objs, arm = bc.meshes(0), bc.armature()
    if arm:
        arm.data.pose_position = "REST"
    out = Path(args["out_dir"]); out.mkdir(parents=True, exist_ok=True)
    lo, hi = bc.world_bounds(objs)
    centre, radius = Vector((lo + hi) / 2), float(max(hi - lo)) / 2 * 1.12
    rig, cam = stage(args["size"])
    files = {}
    for name, (az, el) in VIEWS.items():
        aim(rig, cam, centre, radius, az, el)
        files[name] = shoot(out / f"{name}.png")
    aim(rig, cam, centre, radius, *VIEWS["three_quarter"])
    if args["wireframe"]:
        clay, wire = flat_material("as_clay", (.62, .65, .7, 1)), flat_material("as_wire", (.02, .03, .05, 1))
        saved, extra = [], []
        for o in objs:
            saved.append((o, [s.material for s in o.material_slots]))
            for s in o.material_slots:
                s.material = clay
            w = o.copy(); w.data = o.data.copy(); bpy.context.collection.objects.link(w); w["as_helper"] = 1
            w.data.materials.clear(); w.data.materials.append(wire)
            mod = w.modifiers.new("w", "WIREFRAME"); mod.thickness, mod.use_even_offset, mod.offset = radius * 0.006, False, 1
            extra.append(w)
        files["wireframe"] = shoot(out / "wireframe.png")
        for w in extra:
            bpy.data.objects.remove(w)
        for o, mats in saved:
            for s, m in zip(o.material_slots, mats):
                s.material = m
    if args["rig"] and arm:
        ghost, bone = flat_material("as_ghost", (.55, .58, .64, 1)), flat_material("as_bone", (.95, .35, .1, 1))
        for o in objs:
            for s in o.material_slots:
                s.material = ghost
            o.hide_render = True
        import shapes
        for b in arm.data.bones:
            if not b.use_deform and b.name != "Root":
                continue
            a, z = arm.matrix_world @ b.head_local, arm.matrix_world @ b.tail_local
            r = min(max((z - a).length * 0.10, radius * 0.008), radius * 0.03)
            mid = a.lerp(z, 0.2)
            v, f, _ = shapes.loft({"rings": [[*a, 0, 0], [*mid, r, r], [*z, 0, 0]], "segments": 4})
            me = bpy.data.meshes.new("b"); me.from_pydata(v, [], f); me.materials.append(bone)
            ob = bpy.data.objects.new("b", me); ob["as_helper"] = 1; bpy.context.collection.objects.link(ob)
        aim(rig, cam, centre, radius, 25, 10)
        files["rig"] = shoot(out / "rig.png")
    bc.finish(args, files=files)


if __name__ == "__main__":
    main()
