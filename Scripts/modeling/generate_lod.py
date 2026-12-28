"""Add LODs (and optionally decimate LOD0 to a triangle budget). Vertex groups and UVs are kept.

blender -b --factory-startup --python Scripts/modeling/generate_lod.py -- --input a.blend --out a.blend --lod_count 2 --budget 10000
"""
import sys
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "lib"), str(Path(__file__).resolve().parent)]
import bpy
import bl_common as bc
from cleanup_mesh import clean


def decimate(obj, ratio):
    bc.select([obj])
    mod = obj.modifiers.new("as_decimate", "DECIMATE")
    mod.ratio, mod.use_collapse_triangulate = ratio, True
    while obj.modifiers.find(mod.name) > 0:
        bpy.ops.object.modifier_move_up(modifier=mod.name)
    bpy.ops.object.modifier_apply(modifier=mod.name)
    clean(obj, merge=1e-6)                                # collapsing leaves zero-area and duplicate faces that exporters drop


def main():
    args = bc.script_args(["input", "out"], {"lod_count": 2, "ratio": 0.5, "budget": 0})
    bc.open_blend(args["input"])
    for o in bc.meshes(None):
        if o.get("as_lod", 0) > 0:
            bpy.data.objects.remove(o)
    base = bc.meshes(0)
    total = sum(map(bc.tri_count, base))
    reduced = False
    if args["budget"] and total > args["budget"]:
        for o in base:
            decimate(o, args["budget"] / total * 0.98)
        reduced = True
    report = [{"lod": 0, "triangles": sum(map(bc.tri_count, base))}]
    for level in range(1, args["lod_count"] + 1):
        tris = 0
        for o in base:
            c = o.copy(); c.data = o.data.copy()
            c.name = c.data.name = f"{o.name}_LOD{level}"
            c["as_lod"] = level
            for coll in o.users_collection:
                coll.objects.link(c)
            decimate(c, args["ratio"] ** level)
            c.hide_render = True
            tris += bc.tri_count(c)
        report.append({"lod": level, "triangles": tris})
    bc.save_blend(args["out"])
    bc.finish(args, lods=report, budget_reduced=reduced)


if __name__ == "__main__":
    main()
