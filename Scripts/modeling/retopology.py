"""Reduce or rebuild the topology of a dense mesh, and measure how far the surface moved.

blender -b --factory-startup --python Scripts/modeling/retopology.py -- --input dense.glb --out low.blend --triangles 6000 --mode decimate
mode "decimate" keeps UVs and textures (AI or scanned models with a texture). mode "quad" rebuilds even quads and drops UVs; bake_textures.py unwraps again.
"""
import itertools, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import bpy, bmesh
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import bl_common as bc


def surface(objs):
    v, f = [], []
    for o in objs:
        base = len(v); v += [o.matrix_world @ x.co for x in o.data.vertices]; f += [[base + i for i in p.vertices] for p in o.data.polygons]
    return v, f


def samples(a):
    pts = a[0] + [sum((a[0][i] for i in f), start=a[0][f[0]] * 0) / len(f) for f in a[1]]
    return pts[::max(1, len(pts) // 8000)]


def deviation(before, after):
    """Distances from the outside of the old surface to the new one, and from the new one to the old. Hidden inner faces do not count."""
    old, new = BVHTree.FromPolygons(*before), BVHTree.FromPolygons(*after)
    rays = [Vector(d).normalized() for d in itertools.product((-1, 0, 1), repeat=3) if any(d)]
    size = max((p.length for p in before[0]), default=1)
    seen = [p for p in samples(before) if any(old.ray_cast(p + d * size * 1e-4, d)[0] is None for d in rays)]
    return np.array([new.find_nearest(p)[3] for p in seen]), np.array([old.find_nearest(p)[3] for p in samples(after)])


def quads(o, faces):
    """QuadriFlow needs a closed manifold. A voxel remesh gives one, except where voxels touch at a corner; another grid size moves those."""
    source = o.data.copy()
    for cells in (160, 145, 175, 130, 190):
        old, o.data = o.data, source.copy(); bpy.data.meshes.remove(old)
        m = o.modifiers.new("remesh", "REMESH"); m.mode, m.voxel_size = "VOXEL", max(o.dimensions) / cells
        bpy.ops.object.modifier_apply(modifier=m.name)
        bm = bmesh.new(); bm.from_mesh(o.data)
        ok = all(e.is_manifold and e.is_contiguous for e in bm.edges) and all(v.is_manifold for v in bm.verts); bm.free()
        if ok and bpy.ops.object.quadriflow_remesh(target_faces=faces, use_mesh_symmetry=False) == {"FINISHED"}:
            return True
    return False


def main():
    args = bc.script_args(["input", "out", "triangles"], {"mode": "decimate", "max_deviation": 0.02})
    if args["mode"] not in ("decimate", "quad"):
        raise SystemExit("mode must be decimate or quad")
    if Path(args["input"]).suffix.lower() != ".blend":
        bc.reset()
    bc.import_model(args["input"])
    objs = bc.meshes(0); before = surface(objs); count = sum(map(bc.tri_count, objs))
    if any(m.type == "ARMATURE" for o in objs for m in o.modifiers):
        raise SystemExit("retopology comes before rigging: this mesh is already bound to an armature")
    for o in objs:
        share = max(12, round(args["triangles"] * bc.tri_count(o) / count))
        bc.select([o]); bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
        if args["mode"] == "quad":
            if not quads(o, share // 2):
                raise SystemExit(f"QuadriFlow failed on {o.name}; use mode decimate")
        if bc.tri_count(o) > share:
            m = o.modifiers.new("decimate", "DECIMATE"); m.ratio = share / bc.tri_count(o); m.use_collapse_triangulate = True
            bpy.ops.object.modifier_apply(modifier=m.name)
    after = surface(objs)
    size = float(max(b - a for a, b in zip(*bc.world_bounds(objs))))
    d = np.concatenate(deviation(before, after)) / size
    four = sum(len(p.vertices) == 4 for o in objs for p in o.data.polygons) / sum(len(o.data.polygons) for o in objs)
    worst = float(np.percentile(d, 99))
    bc.save_blend(args["out"])
    bc.finish(args, triangles_before=count, triangles=sum(map(bc.tri_count, objs)), quad_ratio=round(four, 3), deviation_mean=round(float(d.mean()), 5), deviation_p99=round(worst, 5),
              verdict="PASS" if worst <= args["max_deviation"] else "FAIL")


if __name__ == "__main__":
    main()
