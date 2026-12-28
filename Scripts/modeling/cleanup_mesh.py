"""Clean a mesh in place: merge doubles, remove loose and degenerate geometry, fix normals, apply scale.

blender -b --factory-startup --python Scripts/modeling/cleanup_mesh.py -- --input in.blend --out out.blend [--merge_distance 0.00005]
"""
import math, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import bpy, bmesh
import bl_common as bc


def signed_volume(faces):
    vol = 0.0
    for f in faces:
        a = f.verts[0].co
        for i in range(1, len(f.verts) - 1):
            vol += a.dot(f.verts[i].co.cross(f.verts[i + 1].co)) / 6
    return vol


def islands(bm):
    seen = set()
    for f in bm.faces:
        if f in seen:
            continue
        stack, group = [f], []
        seen.add(f)
        while stack:
            g = stack.pop(); group.append(g)
            for e in g.edges:
                for h in e.link_faces:
                    if h not in seen:
                        seen.add(h); stack.append(h)
        yield group


def clean(obj, merge=5e-5, aggressive=False):
    before = (len(obj.data.vertices), len(obj.data.polygons))
    bm = bmesh.new(); bm.from_mesh(obj.data)
    part = bm.verts.layers.int.get("as_part")            # never weld separate blueprint parts together
    groups = {}
    for v in bm.verts:
        groups.setdefault(v[part] if part else 0, []).append(v)
    for verts in groups.values():
        bmesh.ops.remove_doubles(bm, verts=verts, dist=merge)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-6)
    zero = [f for f in bm.faces if f.calc_area() < 1e-10]
    bmesh.ops.delete(bm, geom=zero, context="FACES")
    if aggressive:                                        # detach faces along edges shared by 3+ faces
        bad = [e for e in bm.edges if len(e.link_faces) > 2]
        if bad:
            bmesh.ops.split_edges(bm, edges=bad)
    seen, dup = set(), []
    for f in bm.faces:
        key = frozenset(v.index for v in f.verts)
        dup.append(f) if key in seen else seen.add(key)
    bmesh.ops.delete(bm, geom=dup, context="FACES")
    bmesh.ops.delete(bm, geom=[e for e in bm.edges if not e.link_faces], context="EDGES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    flipped = 0
    for group in list(islands(bm)):
        if not all(e.is_manifold for f in group for e in f.edges):
            continue            # open shells keep their authored direction
        if not all(e.is_contiguous for f in group for e in f.edges):
            bmesh.ops.recalc_face_normals(bm, faces=group)
        if signed_volume(group) < 0:
            bmesh.ops.reverse_faces(bm, faces=group); flipped += 1
    bm.to_mesh(obj.data); bm.free(); obj.data.update()
    return {"object": obj.name, "vertices": [before[0], len(obj.data.vertices)], "faces": [before[1], len(obj.data.polygons)], "islands_flipped": flipped}


def main():
    args = bc.script_args(["input", "out"], {"merge_distance": 5e-5})
    if not str(args["input"]).endswith(".blend"):
        bc.reset()
    bc.import_model(args["input"])
    objs = bc.meshes(None)
    if not objs:
        raise SystemExit("no meshes in the input")
    if args.get("join") and len(objs) > 1:
        bc.select(objs); bpy.ops.object.join(); objs = [bpy.context.object]
    if not bc.armature():
        for o in objs:
            if o.parent:
                m = o.matrix_world.copy(); o.parent = None; o.matrix_world = m
        bc.select(objs); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        for o in [o for o in bpy.context.scene.objects if o.type == "EMPTY"]:
            bpy.data.objects.remove(o)
    if args.get("height"):
        lo, hi = bc.world_bounds(objs)
        s = args["height"] / max(float(hi[2] - lo[2]), 1e-6)
        if not bc.armature():
            for o in objs:
                for v in o.data.vertices:
                    v.co = ((v.co.x - (lo[0] + hi[0]) / 2) * s, (v.co.y - (lo[1] + hi[1]) / 2) * s, (v.co.z - lo[2]) * s)
    if args.get("name") and len(objs) == 1:
        objs[0].name = objs[0].data.name = args["name"]
    report = [clean(o, args["merge_distance"], args.get("aggressive", False)) for o in objs]
    bc.save_blend(args["out"])
    bc.finish(args, objects=report, triangles=sum(map(bc.tri_count, objs)))


if __name__ == "__main__":
    main()
