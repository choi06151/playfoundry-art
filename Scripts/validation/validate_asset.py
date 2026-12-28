"""Technical QA for meshes, UVs, textures, rigs and clips. Read-only: it never saves the file.

blender -b --factory-startup --python Scripts/validation/validate_asset.py -- --input a.blend [--budget 10000] [--clips '["Idle"]']
Issue: {code, severity: error|warning|info, area, owner, message, data}. verdict: FAIL if any error, WARNING if any warning.
"""
import json, math, sys
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import bpy, bmesh
import numpy as np
import bl_common as bc

ISSUES, METRICS = [], {}


def issue(code, severity, area, owner, message, **data):
    ISSUES.append({"code": code, "severity": severity, "area": area, "owner": owner, "message": message, "data": data})


def check_mesh(objs, args):
    a3d = "artist-3d"
    tris = sum(map(bc.tri_count, objs))
    METRICS.update(triangles=tris, vertices=sum(len(o.data.vertices) for o in objs), objects=len(objs))
    if not tris:
        return issue("MESH_EMPTY", "error", "mesh", a3d, "no geometry")
    if args["budget"] and tris > args["budget"]:
        issue("MESH_OVER_BUDGET", "error", "mesh", a3d, f"{tris} triangles exceed the budget of {args['budget']}", triangles=tris, budget=args["budget"])
    totals = Counter()
    for o in objs:
        s = o.matrix_world.to_scale()
        if max(abs(x - 1) for x in s) > 1e-3 and not bc.armature():
            issue("MESH_UNAPPLIED_SCALE", "error", "mesh", a3d, f"{o.name} has unapplied scale {tuple(round(x, 3) for x in s)}")
        bm = bmesh.new(); bm.from_mesh(o.data); bm.verts.ensure_lookup_table()
        totals["loose"] += sum(not v.link_faces for v in bm.verts)
        totals["degenerate"] += sum(f.calc_area() < 1e-10 for f in bm.faces)
        totals["nonmanifold"] += sum(len(e.link_faces) > 2 for e in bm.edges)
        totals["open"] += sum(len(e.link_faces) == 1 for e in bm.edges)
        totals["flipped_edges"] += sum(len(e.link_faces) == 2 and not e.is_contiguous for e in bm.edges)
        co = np.array([v.co for v in bm.verts])
        if not np.isfinite(co).all():
            issue("MESH_NAN", "error", "mesh", a3d, f"{o.name} has non-finite coordinates")
        keys = Counter(frozenset(v.index for v in f.verts) for f in bm.faces)
        totals["duplicate_faces"] += sum(c - 1 for c in keys.values())
        seen, inverted = set(), 0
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
            if all(len(e.link_faces) == 2 for g in group for e in g.edges):
                vol = sum(g.verts[0].co.dot(g.verts[i].co.cross(g.verts[i + 1].co)) for g in group for i in range(1, len(g.verts) - 1))
                inverted += vol < 0
        totals["inverted_islands"] += inverted
        bm.free()
        if not o.material_slots or any(s.material is None for s in o.material_slots):
            issue("MATERIAL_MISSING", "error", "material", a3d, f"{o.name} has an empty material slot")
    METRICS["mesh"] = dict(totals)
    for key, code, sev, text in (("loose", "MESH_LOOSE", "error", "loose vertices"), ("degenerate", "MESH_DEGENERATE", "error", "zero-area faces"),
                                 ("nonmanifold", "MESH_NONMANIFOLD", "error", "edges shared by 3+ faces"), ("flipped_edges", "MESH_NORMALS", "error", "edges with opposing normals"),
                                 ("inverted_islands", "MESH_INVERTED", "error", "closed parts facing inward"), ("duplicate_faces", "MESH_DUPLICATE_FACES", "error", "duplicate faces"),
                                 ("open", "MESH_OPEN_EDGES", "info", "open boundary edges (fine for planes and cards)")):
        if totals[key]:
            issue(code, sev, "mesh", a3d, f"{totals[key]} {text}", count=totals[key])


def uv_triangles(o):
    me = o.data
    me.calc_loop_triangles()
    uv = np.empty(len(me.loops) * 2); me.uv_layers.active.data.foreach_get("uv", uv)
    loops = np.empty(len(me.loop_triangles) * 3, dtype=int); me.loop_triangles.foreach_get("loops", loops)
    return uv.reshape(-1, 2)[loops].reshape(-1, 3, 2)


def check_uv(objs, args):
    a3d, res = "artist-3d", 512
    count = np.zeros((res, res), np.uint16)
    outside = zero = 0
    for o in objs:
        if not o.data.uv_layers:
            issue("UV_MISSING", "error", "uv", a3d, f"{o.name} has no UV map")
            continue
        t = uv_triangles(o)
        outside += int(((t < -1e-4) | (t > 1 + 1e-4)).any(axis=(1, 2)).sum())
        area = np.abs(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])) if t.shape[-1] == 3 else np.abs((t[:, 1, 0] - t[:, 0, 0]) * (t[:, 2, 1] - t[:, 0, 1]) - (t[:, 1, 1] - t[:, 0, 1]) * (t[:, 2, 0] - t[:, 0, 0]))
        zero += int((area < 1e-12).sum())
        if args["uv_overlap_ok"]:
            continue
        for tri in t * res:                                  # rasterise pixel centres strictly inside each triangle
            lo, hi = np.floor(tri.min(0)).astype(int).clip(0, res - 1), np.ceil(tri.max(0)).astype(int).clip(0, res - 1)
            x, y = np.meshgrid(np.arange(lo[0], hi[0] + 1) + 0.5, np.arange(lo[1], hi[1] + 1) + 0.5)
            e = [(tri[(i + 1) % 3, 0] - tri[i, 0]) * (y - tri[i, 1]) - (tri[(i + 1) % 3, 1] - tri[i, 1]) * (x - tri[i, 0]) for i in range(3)]
            inside = ((e[0] > .02) & (e[1] > .02) & (e[2] > .02)) | ((e[0] < -.02) & (e[1] < -.02) & (e[2] < -.02))
            count[lo[1]:hi[1] + 1, lo[0]:hi[0] + 1] += inside.astype(np.uint16)
    if outside:
        issue("UV_OUT_OF_RANGE", "warning", "uv", a3d, f"{outside} triangles leave the 0-1 UV space", count=outside)
    if zero and not args["uv_overlap_ok"]:
        issue("UV_ZERO_AREA", "warning", "uv", a3d, f"{zero} triangles have no UV area", count=zero)
    if not args["uv_overlap_ok"]:
        used = int((count > 0).sum()); over = int((count > 1).sum())
        METRICS["uv"] = {"coverage": round(used / res ** 2, 3), "overlap": round(over / max(used, 1), 5)}
        if over / max(used, 1) > 0.005:
            issue("UV_OVERLAP", "error", "uv", a3d, f"{over / used:.1%} of the used UV area overlaps", ratio=over / used)
        if used / res ** 2 < 0.3:
            issue("UV_LOW_COVERAGE", "info", "uv", a3d, f"only {used / res ** 2:.0%} of the texture is used")


def check_textures(objs, args):
    images = {n.image for o in objs for s in o.material_slots if s.material for n in s.material.node_tree.nodes if n.type == "TEX_IMAGE" and n.image}
    METRICS["textures"] = {i.name: list(i.size) for i in images}
    if args["texture_resolution"] and not images:
        issue("TEXTURE_MISSING", "error", "texture", "artist-3d", "no image textures are assigned")
    for i in images:
        if not i.has_data and not i.pixels:
            issue("TEXTURE_UNREADABLE", "error", "texture", "artist-3d", f"{i.name} has no pixel data")
        elif args["texture_resolution"] and max(i.size) != args["texture_resolution"]:
            issue("TEXTURE_RESOLUTION", "warning", "texture", "artist-3d", f"{i.name} is {tuple(i.size)}, expected {args['texture_resolution']}")


def check_lods(args):
    counts = {}
    for o in bc.meshes(None):
        counts[o.get("as_lod", 0)] = counts.get(o.get("as_lod", 0), 0) + bc.tri_count(o)
    METRICS["lods"] = [counts[k] for k in sorted(counts)]
    if args["lod_count"] is not None and len(counts) - 1 != args["lod_count"]:
        issue("LOD_COUNT", "error", "lod", "artist-3d", f"{len(counts) - 1} LODs found, {args['lod_count']} expected")
    if any(b >= a for a, b in zip(METRICS["lods"], METRICS["lods"][1:])):
        issue("LOD_ORDER", "error", "lod", "artist-3d", f"LOD triangle counts do not decrease: {METRICS['lods']}")


def check_rig(arm, objs, args):
    rg = "rigging-animator"
    deform = {b.name for b in arm.data.bones if b.use_deform}
    roots = [b.name for b in arm.data.bones if not b.parent]
    METRICS["rig"] = {"deform_bones": len(deform), "roots": roots}
    if len(roots) != 1:
        issue("RIG_ROOTS", "error", "rig", rg, f"expected one root bone, found {roots}")
    bad = [b.name for b in arm.data.bones if b.length < 1e-4]
    if bad:
        issue("RIG_ZERO_BONE", "error", "rig", rg, f"zero-length bones: {bad}")
    odd = [b for b in deform if not b.isascii() or "." in b and b.endswith((".001", ".002"))]
    if odd:
        issue("RIG_NAMING", "warning", "rig", rg, f"unsafe bone names: {odd}")
    if any(abs(x - 1) > 1e-3 for x in arm.matrix_world.to_scale()):
        issue("RIG_SCALE", "error", "rig", rg, "the armature has unapplied scale")
    names = {b.name for b in arm.data.bones}
    lone = [b for b in names if b.startswith("Left") and "Right" + b[4:] not in names]
    if lone:
        issue("RIG_ASYMMETRY", "warning", "rig", rg, f"left bones without a right twin: {lone}")
    unweighted = notnorm = over = 0
    worst = 0
    for o in objs:
        if not any(m.type == "ARMATURE" and m.object == arm for m in o.modifiers):
            issue("RIG_NOT_BOUND", "error", "rig", rg, f"{o.name} is not bound to the armature")
            continue
        idx = {g.index for g in o.vertex_groups if g.name in deform}
        for v in o.data.vertices:
            ws = [g.weight for g in v.groups if g.group in idx and g.weight > 0]
            unweighted += not ws
            notnorm += bool(ws) and abs(sum(ws) - 1) > 0.01
            over += len(ws) > args["max_influences"]; worst = max(worst, len(ws))
    METRICS["rig"]["max_influences"] = worst
    for n, code, text in ((unweighted, "RIG_UNWEIGHTED", "vertices have no weight"), (notnorm, "RIG_NOT_NORMALIZED", "vertices have weights that do not sum to 1"),
                          (over, "RIG_INFLUENCES", f"vertices exceed {args['max_influences']} influences")):
        if n:
            issue(code, "error", "rig", rg, f"{n} {text}", count=n)
    for pb in arm.pose.bones:
        for c in pb.constraints:
            if c.type == "IK" and (not c.target or c.subtarget not in arm.pose.bones):
                issue("RIG_IK_TARGET", "error", "rig", rg, f"{pb.name}: the IK target is missing")


def edges_of(objs):
    out = []
    for o in objs:
        e = np.empty(len(o.data.edges) * 2, int); o.data.edges.foreach_get("vertices", e)
        out.append(e.reshape(-1, 2))
    return out


def world_verts(o, dg):
    e = o.evaluated_get(dg); co = np.empty(len(e.data.vertices) * 3); e.data.vertices.foreach_get("co", co)
    m = np.array(e.matrix_world)
    return co.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]


def part_name(obj, vertex):
    parts = json.loads(obj.get("as_parts", "null") or "null")
    if parts and "as_part" in obj.data.attributes:
        return parts[obj.data.attributes["as_part"].data[vertex].value]["name"]
    return obj.name


def check_animation(arm, objs, args):
    rg = "rigging-animator"
    acts = {a["as_clip"]: a for a in bc.clips()}
    missing = [c for c in args["clips"] if c not in acts]
    if missing:
        issue("ANIM_MISSING", "error", "animation", rg, f"missing clips: {missing}", clips=missing)
    scene, fps = bpy.context.scene, bpy.context.scene.render.fps
    rig = json.loads(arm.get("as_rig", "{}") or "{}")
    height = rig.get("height", 1.8) * rig.get("scale", 1)
    limits, feet = rig.get("joint_limits", {}), [l for l in rig.get("limbs", []) if l["kind"] == "foot"]
    arm.data.pose_position = "REST"; bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    edges = edges_of(objs)
    rest_len = [np.linalg.norm(world_verts(o, dg)[e[:, 0]] - world_verts(o, dg)[e[:, 1]], axis=1) for o, e in zip(objs, edges)]
    arm.data.pose_position = "POSE"
    METRICS["clips"] = {}
    for name, act in acts.items():
        bc.assign_action(arm, act)
        n = int(act.frame_end) + 1
        loop, contacts = bool(act["as_loop"]), json.loads(act.get("as_contacts", "[]") or "[]")
        if n < 2:
            issue("ANIM_LENGTH", "error", "animation", rg, f"{name} has no duration")
            continue
        lows, stretch, joint, jump, low_at, jump_at = [], 0.0, {}, 0.0, (0, ''), (0, '')
        mats, foot_pos, prev = [], [], None
        for f in range(n):
            scene.frame_set(f); dg = bpy.context.evaluated_depsgraph_get()
            vs = [world_verts(o, dg) for o in objs]
            low = min((float(v[:, 2].min()), k, int(v[:, 2].argmin())) for k, v in enumerate(vs))
            lows.append(low[0])
            if low[0] == min(lows):
                low_at = (f, part_name(objs[low[1]], low[2]))
            if f % 3 == 0:
                for v, e, r in zip(vs, edges, rest_len):
                    long = r > height * 0.01
                    if long.any():
                        L = np.linalg.norm(v[e[:, 0]] - v[e[:, 1]], axis=1)[long] / r[long]
                        stretch = max(stretch, float(np.percentile(L, 99.5)))
            pose = {pb.name: pb.matrix.copy() for pb in arm.pose.bones}
            for pb in arm.pose.bones:
                key = pb.name.removeprefix("Left").removeprefix("Right")
                if key in limits:
                    a = math.degrees(pb.matrix_basis.to_quaternion().angle); a = min(a, 360 - a)
                    if a > limits[key]:
                        joint[pb.name] = max(joint.get(pb.name, 0), round(a, 1))
            if prev:
                for b, m in pose.items():
                    d = math.degrees(prev[b].to_quaternion().rotation_difference(m.to_quaternion()).angle)
                    if min(d, 360 - d) > jump:
                        jump, jump_at = min(d, 360 - d), (f, b)
            prev = pose; mats.append(pose)
            foot_pos.append({l["name"]: np.array(arm.matrix_world @ arm.pose.bones[l["end"]].tail) for l in feet})
        m = {"frames": n - 1, "seconds": round((n - 1) / fps, 3), "lowest_z": round(min(lows), 4), "stretch_p99": round(stretch, 2), "max_step_deg": round(jump, 1)}
        if loop:
            gap = max((mats[0][b].translation - mats[-1][b].translation).length for b in mats[0])
            if act.get("as_root_motion"):
                gap = 0.0
            m["loop_gap"] = round(gap, 5)
            if gap > height * 0.005:
                issue("ANIM_LOOP_GAP", "error", "animation", rg, f"{name}: first and last frames differ by {gap * 100:.1f} cm", clip=name)
        if min(lows) < -height * 0.012:
            issue("ANIM_GROUND_PENETRATION", "error", "animation", rg, f"{name}: the mesh goes {-min(lows) * 100:.1f} cm below the ground (part '{low_at[1]}', frame {low_at[0]})", clip=name, depth=min(lows), frame=low_at[0], part=low_at[1])
        if contacts and feet and any(contacts):
            speed, slide = act.get("as_speed", 0), 0.0
            for f in range(n - 1):
                for l in feet:
                    if contacts[f].get(l["name"]) and contacts[f + 1].get(l["name"]):
                        d = (foot_pos[f + 1][l["name"]] - foot_pos[f][l["name"]]) * fps
                        want = 0 if act.get("as_root_motion") else speed
                        slide = max(slide, math.hypot(d[0], d[1] - want))
            m["foot_slide_mps"] = round(slide, 3)
            if slide > max(0.12, 0.12 * speed):
                issue("ANIM_FOOT_SLIDE", "warning", "animation", rg, f"{name}: feet slide up to {slide:.2f} m/s in contact", clip=name)
        if joint:
            issue("ANIM_JOINT_LIMIT", "warning", "animation", rg, f"{name}: joints past their limit: {joint}", clip=name, joints=joint)
        if jump > args["max_step_deg"]:
            issue("ANIM_POP", "warning", "animation", rg, f"{name}: {jump_at[1]} turns {jump:.0f} degrees in one frame (frame {jump_at[0]})", clip=name, bone=jump_at[1], frame=jump_at[0])
        if stretch > args["max_stretch"]:
            issue("RIG_STRETCH", "warning", "deformation", rg, f"{name}: edges stretch to {stretch:.1f}x their rest length", clip=name, stretch=stretch)
        METRICS["clips"][name] = m


def main():
    args = bc.script_args(["input"], {"budget": 0, "texture_resolution": 0, "lod_count": None, "max_influences": 4, "clips": [], "uv_overlap_ok": False,
                                     "max_step_deg": 60, "max_stretch": 2.6, "checks": ["mesh", "uv", "texture", "lod", "rig", "animation"]})
    if not str(args["input"]).endswith(".blend"):
        bc.reset()
    bc.import_model(args["input"])
    objs, arm, todo = bc.meshes(0), bc.armature(), args["checks"]
    if not objs:
        issue("MESH_EMPTY", "error", "mesh", "artist-3d", "no meshes found")
    else:
        if "mesh" in todo: check_mesh(objs, args)
        if "uv" in todo: check_uv(objs, args)
        if "texture" in todo: check_textures(objs, args)
        if "lod" in todo: check_lods(args)
        if arm and "rig" in todo: check_rig(arm, objs, args)
        if arm and "animation" in todo and (args["clips"] or bc.clips()): check_animation(arm, objs, args)
        if not arm and args["clips"]: issue("RIG_MISSING", "error", "rig", "rigging-animator", "clips were requested but there is no armature")
    sev = {i["severity"] for i in ISSUES}
    bc.finish(args, verdict="FAIL" if "error" in sev else "WARNING" if "warning" in sev else "PASS", issues=ISSUES, metrics=METRICS)


if __name__ == "__main__":
    main()
