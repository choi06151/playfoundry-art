"""Shared helpers for headless Blender scripts (Blender 5.x)."""
import argparse, json, logging, math, os, sys
from pathlib import Path
import bpy

ROOT = Path(__file__).resolve().parents[2]
logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s", stream=sys.stdout)
log = logging.getLogger("artstudio")


def script_args(required=(), defaults=None):
    """Arguments after `--`: either --args file.json, or --key value pairs for standalone use."""
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description="Values are JSON where possible, e.g. --size 64 --directions [4,8]")
    p.add_argument("--args"); p.add_argument("--result")
    known, rest = p.parse_known_args(argv)
    data = dict(defaults or {})
    if known.args:
        data.update(json.loads(Path(known.args).read_text(encoding="utf-8")))
    for key, value in zip(rest[::2], rest[1::2]):
        try:
            value = json.loads(value)
        except ValueError:
            pass
        data[key.lstrip("-").replace("-", "_")] = value
    missing = [k for k in required if data.get(k) is None]
    if missing:
        raise SystemExit(f"missing arguments: {', '.join(missing)}")
    data["_result"] = known.result
    return data


def finish(args, **result):
    result.setdefault("ok", True)
    text = json.dumps(result, ensure_ascii=False, default=str)
    if args.get("_result"):
        Path(args["_result"]).write_text(text, encoding="utf-8")
    else:
        print("RESULT " + text)


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.unit_settings.system, s.unit_settings.scale_length = "METRIC", 1.0
    return s


def open_blend(path):
    bpy.ops.wm.open_mainfile(filepath=str(path))


def save_blend(path):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)


def import_model(path):
    """Import a model into the current scene; .blend files are opened."""
    path = Path(path); ext = path.suffix.lower()
    if ext == ".blend":
        return open_blend(path)
    ops = {".fbx": lambda f: bpy.ops.import_scene.fbx(filepath=f), ".glb": lambda f: bpy.ops.import_scene.gltf(filepath=f),
           ".gltf": lambda f: bpy.ops.import_scene.gltf(filepath=f), ".obj": lambda f: bpy.ops.wm.obj_import(filepath=f),
           ".stl": lambda f: bpy.ops.wm.stl_import(filepath=f), ".ply": lambda f: bpy.ops.wm.ply_import(filepath=f)}
    if ext not in ops:
        raise SystemExit(f"unsupported model format: {ext}")
    ops[ext](str(path))


def meshes(lod=0):
    """Asset meshes. lod=0 gives LOD0 only, lod=None gives every LOD."""
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.get("as_helper")]
    return objs if lod is None else [o for o in objs if o.get("as_lod", 0) == lod]


def armature():
    return next((o for o in bpy.context.scene.objects if o.type == "ARMATURE" and not o.get("as_helper")), None)


def select(objs, active=None):
    if bpy.context.object and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    objs = list(objs)
    for o in objs:
        o.hide_set(False); o.select_set(True)
    bpy.context.view_layer.objects.active = active or (objs[0] if objs else None)


def tri_count(obj):
    return sum(len(p.vertices) - 2 for p in obj.data.polygons)


def srgb(hex_color):
    """'#rrggbb' to linear RGBA."""
    h = hex_color.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c) + (1.0,)


def clips():
    """Actions that belong to the asset, in creation order."""
    return sorted((a for a in bpy.data.actions if "as_clip" in a), key=lambda a: a.get("as_order", 0))


def assign_action(arm, action):
    ad = arm.animation_data or arm.animation_data_create()
    ad.action = action
    if action and action.slots and ad.action_slot is None:
        ad.action_slot = action.slots[0]


def fcurves(action):
    """Every F-Curve of an action. Action.fcurves no longer exists in Blender 5."""
    return [fc for layer in action.layers for strip in layer.strips for bag in strip.channelbags for fc in bag.fcurves]


def set_engine(name):
    bpy.context.scene.render.engine = name


def world_bounds(objs, depsgraph=None):
    import numpy as np
    pts = []
    for o in objs:
        e = o.evaluated_get(depsgraph) if depsgraph else o
        me = e.data
        co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", co)
        m = np.array(e.matrix_world)
        pts.append(co.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3])
    pts = np.concatenate(pts)
    return pts.min(0), pts.max(0)
