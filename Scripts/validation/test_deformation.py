"""Pose every main joint to its limit and measure how the skin holds up. Read-only: it never saves the file.

blender -b --factory-startup --python-exit-code 1 --python Scripts/validation/test_deformation.py -- --input rig.blend [--out_dir Preview/deform] [--size 384]
Issues have the shape of validate_asset.py. verdict: FAIL if any error, WARNING if any warning. Limits: {metric: [warning, error]}.
  joint_volume_loss  volume enclosed around the joint by the faces that blend across it
  part_volume_loss   worst closed mesh part
  flipped            share of the blending faces that turn against their bones
  degenerate         faces that collapse below 1 % of their area
  stretch            longest edge against its rest length (edges over 1 % of the height)
"""
import json, math, sys
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parent)] + [str(Path(__file__).resolve().parents[1] / p) for p in ("lib", "animation", "rendering")]
import bpy
import numpy as np
from mathutils import Quaternion, Vector
import bl_common as bc
from validate_asset import ISSUES, edges_of, issue, part_name, world_verts

LIMITS = {"joint_volume_loss": [0.35, 0.60], "part_volume_loss": [0.20, 0.45], "flipped": [0.05, 0.20], "degenerate": [0, 10], "stretch": [2.6, 5.0]}
FORWARD, UP = Vector((0, -1, 0)), Vector((0, 0, 1))


def poses(arm, rig):
    """[(pose name, joint bone, {bone: rotation in character axes, relative to the parent})] for the joints this rig has."""
    B, out = arm.data.bones, []

    def swing(bone, tip, toward, deg):
        """Turn a limb bone toward a direction, about the axis square to both."""
        d = (B[tip].head_local - B[bone].head_local).normalized()
        return {bone: Quaternion(d.cross(toward).normalized(), math.radians(deg))}

    def side_name(l, word):
        side = "Left" if l["upper"].startswith("Left") else "Right" if l["upper"].startswith("Right") else ""
        return f"{side}_{word}".lstrip("_")
    human = rig["unity_humanoid"]
    for l in rig["limbs"]:
        up, low, end = l["upper"], l["lower"], l["end"]
        fold = -Vector(l["pole"]).normalized()                         # the pole marks where the joint points; the limb folds away from it
        tag = "" if human else "_" + l["name"].split("_")[0]
        if l["kind"] == "hand":
            side = Vector((1 if B[up].head_local.x > 0 else -1, 0, 0))
            out += [(side_name(l, "Elbow_120"), low, swing(low, end, fold, 120)), (side_name(l, "Shoulder_Flex_90"), up, swing(up, low, FORWARD, 90))]
            d = (B[low].head_local - B[up].head_local).normalized()
            hang = math.degrees(d.angle(-UP))                          # abduction counts from a hanging arm
            out.append((side_name(l, "Shoulder_Abduct_80"), up, {up: d.rotation_difference(Quaternion(Vector((0, 1, 0)), math.radians(-80 * side.x)) @ -UP)}))
            if hang > 20:
                out.append((side_name(l, "Shoulder_Hang"), up, {up: d.rotation_difference(Quaternion(Vector((0, 1, 0)), math.radians(-10 * side.x)) @ -UP)}))
        else:
            out.append((side_name(l, "Knee_130" + tag), low, swing(low, end, fold, 130)))
            out.append((side_name(l, "Hip_90" + tag), up, swing(up, low, FORWARD, 90)))
    turn = lambda axis, deg: Quaternion(axis, math.radians(deg))
    spine = [b for b in ("Spine", "Chest") if b in B]
    if spine:                                                          # 35 degrees in total, shared like a real bend
        for word, axis in (("Bend", (1, 0, 0)), ("Side", (0, 1, 0)), ("Twist", (0, 0, 1))):
            out.append((f"Spine_{word}_35", spine[0], {b: turn(axis, 35 / len(spine)) for b in spine}))
    if "Head" in B:
        out += [("Head_Nod_45", "Head", {"Head": turn((1, 0, 0), 45)}), ("Head_Turn_45", "Head", {"Head": turn((0, 0, 1), 45)})]
    if not out:                                                        # doors, turrets, props: every deform bone that hangs from another one
        out = [(f"{b.name}_45", b.name, {b.name: turn((1, 0, 0), 45)}) for b in B if b.use_deform and b.parent]
    return out


class Skin:
    """Rest data of one mesh."""

    def __init__(self, obj, arm, dg):
        self.obj, me = obj, obj.data
        # Every face becomes a fan around its centre: a bent n-gon has no other triangulation that treats left and right alike.
        n, corner = len(me.polygons), np.empty(len(me.loops), int); me.loops.foreach_get("vertex_index", corner)
        start, self.sides = np.empty(n, int), np.empty(n, int); me.polygons.foreach_get("loop_start", start); me.polygons.foreach_get("loop_total", self.sides)
        self.corner, self.face = corner, np.repeat(np.arange(n), self.sides)
        follow = np.arange(len(corner)) + 1; follow[start + self.sides - 1] = start
        self.tris = np.stack([corner, corner[follow], len(me.vertices) + self.face], axis=1)
        self.edges, self.rest = edges_of([obj])[0], self.points(dg)
        deform = {b.name for b in arm.data.bones if b.use_deform}
        names = {g.index: g.name for g in obj.vertex_groups if g.name in deform}
        self.bones = sorted(set(names.values())); col = {b: i for i, b in enumerate(self.bones)}
        self.weights = np.zeros((len(me.vertices), len(self.bones)))
        for v in me.vertices:
            for g in v.groups:
                if g.group in names:
                    self.weights[v.index, col[names[g.group]]] = g.weight
        self.unweighted = np.nonzero(self.weights.sum(1) < 1e-4)[0]
        self.weights = self.with_centres(self.weights)
        self.total = self.weights.sum(1)
        self.edge_len = np.linalg.norm(self.rest[self.edges[:, 0]] - self.rest[self.edges[:, 1]], axis=1)
        self.normal, self.area = self.normals(self.rest)
        # Mesh islands, and whether each one is closed (only closed parts have a volume).
        label = np.arange(len(me.vertices))
        while True:
            low = np.minimum(label[self.edges[:, 0]], label[self.edges[:, 1]]); new = label.copy()
            np.minimum.at(new, self.edges[:, 0], low); np.minimum.at(new, self.edges[:, 1], low)
            if (new == label).all():
                break
            label = new
        self.island = label[self.tris[:, 0]]
        half = np.sort(np.concatenate([self.tris[:, [0, 1]], self.tris[:, [1, 2]], self.tris[:, [2, 0]]]), axis=1)
        pairs, count = np.unique(half, axis=0, return_counts=True)
        self.closed = set(np.unique(label)) - set(label[pairs[count != 2][:, 0]].tolist())

    def with_centres(self, values):
        centre = np.zeros((len(self.sides), values.shape[1])); np.add.at(centre, self.face, values[self.corner])
        return np.concatenate([values, centre / self.sides[:, None]])

    def points(self, dg):
        return self.with_centres(world_verts(self.obj, dg))

    def normals(self, co):
        n = np.cross(co[self.tris[:, 1]] - co[self.tris[:, 0]], co[self.tris[:, 2]] - co[self.tris[:, 0]])
        length = np.linalg.norm(n, axis=1)
        return n / np.maximum(length, 1e-20)[:, None], length / 2

    def cones(self, co, apex, faces):
        """Signed volumes between a point and the faces."""
        a, b, c = (co[self.tris[faces, k]] - apex for k in range(3))
        return np.einsum("ij,ij->i", a, np.cross(b, c)) / 6


def measure(skin, dg, turns, moved, joint_rest, joint_pose, height):
    """Metrics of one mesh in the current pose, plus the vertex or face behind each one."""
    co = skin.points(dg)
    k = np.array([b in moved for b in skin.bones])
    share = skin.weights[:, k].sum(1) / np.maximum(skin.total, 1e-9)
    blend = ((share > 0.02) & (share < 0.98))[skin.tris].any(1) | (share[skin.tris].max(1) - share[skin.tris].min(1) > 0.02)
    normal, area = skin.normals(co)
    m, at = {"joint_volume_loss": 0.0, "part_volume_loss": 0.0, "flipped": 0.0, "degenerate": 0, "stretch": 1.0}, {}
    # Expected normals: every face turns with the average rotation of its bones.
    R = np.array([turns[b] for b in skin.bones])
    mean = np.einsum("fb,bij->fij", skin.weights[skin.tris].mean(1), R)
    expect = np.einsum("fij,fj->fi", mean, skin.normal)
    sane = skin.area > 1e-10
    flip = sane & (area > 1e-10) & (np.einsum("ij,ij->i", normal, expect) < 0)
    if blend.any():
        m["flipped"] = float(skin.area[flip & blend].sum() / max(skin.area[blend].sum(), 1e-20))
        before, after = skin.cones(skin.rest, joint_rest, blend).sum(), skin.cones(co, joint_pose, blend).sum()
        if before > (0.01 * height) ** 3:
            m["joint_volume_loss"] = float(1 - after / before)
    m["flipped_faces"], m["blend_faces"] = int(flip.sum()), int(blend.sum())
    if flip.any():
        at["flipped"] = int(skin.tris[np.nonzero(flip)[0][0], 0])
    dead = sane & (area < np.maximum(skin.area * 0.01, 1e-10))
    m["degenerate"] = int(dead.sum())
    if dead.any():
        at["degenerate"] = int(skin.tris[np.nonzero(dead)[0][0], 0])
    long = skin.edge_len > height * 0.01
    if long.any():
        r = np.linalg.norm(co[skin.edges[:, 0]] - co[skin.edges[:, 1]], axis=1)[long] / skin.edge_len[long]
        m["stretch"], at["stretch"] = float(r.max()), int(skin.edges[long][r.argmax(), 0])
    centre = np.zeros(3)
    v0, v1 = skin.cones(skin.rest, centre, slice(None)), skin.cones(co, centre, slice(None))
    for i in skin.closed:
        f = skin.island == i
        a, b = v0[f].sum(), v1[f].sum()
        if a > (0.01 * height) ** 3 and 1 - b / a > m["part_volume_loss"]:
            m["part_volume_loss"], at["part_volume_loss"] = float(1 - b / a), int(skin.tris[f][0, 0])
    return m, at


def contact_image(path, size, objs, dg, focus, height):
    """Two views of the whole pose and two close-ups of the joint, side by side."""
    from render_views import aim, shoot, stage
    s = bpy.context.scene
    if "as_deform" not in s:
        s["as_deform"] = 1; stage(size); s.eevee.taa_render_samples = 4
    rig, cam = next(o for o in s.objects if o.name.startswith("as_camera_rig")), s.camera
    lo, hi = bc.world_bounds(objs, dg)
    whole, radius = Vector((lo + hi) / 2), float(max(hi - lo)) / 2 * 1.05
    tiles = []
    for k, (centre, r, az, el) in enumerate(((whole, radius, 25, 12), (whole, radius, 115, 12), (focus, height * 0.2, 25, 12), (focus, height * 0.2, 205, 25))):
        aim(rig, cam, centre, r, az, el)
        cam.location *= radius / r; cam.data.clip_end = radius * 12     # step back in close-ups; the view is orthographic
        img = bpy.data.images.load(shoot(path.with_suffix(f".{k}.png")))
        px = np.empty(size * size * 4, np.float32); img.pixels.foreach_get(px); px = px.reshape(size, size, 4)
        px[..., :3] = px[..., :3] * px[..., 3:] + 0.42 * (1 - px[..., 3:]); px[..., 3] = 1
        tiles.append(px); bpy.data.images.remove(img); path.with_suffix(f".{k}.png").unlink()
    out = bpy.data.images.new("contact", size * 4, size); out.pixels.foreach_set(np.concatenate(tiles, axis=1).ravel())
    out.filepath_raw, out.file_format = str(path), "PNG"; out.save(); bpy.data.images.remove(out)
    return str(path)


def main():
    args = bc.script_args(["input"], {"out_dir": None, "size": 384, "poses": None, "limits": {}})
    bc.open_blend(args["input"])
    arm, objs, rg = bc.armature(), bc.meshes(0), "rigging-animator"
    if not arm or "as_rig" not in arm:
        raise SystemExit("the input has no Art Studio rig; run auto_rig.py first")
    rig, limits = json.loads(arm["as_rig"]), {**LIMITS, **args["limits"]}
    bc.assign_action(arm, None)
    arm["ik_fk"] = 0.0
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"; pb.matrix_basis.identity()
    for o in bc.meshes(None):
        o.hide_render = o not in objs
    arm.data.pose_position = "POSE"; bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    skins = [Skin(o, arm, dg) for o in objs]
    lo, hi = bc.world_bounds(objs, dg); height = rig.get("height", 1.8) * rig.get("scale", 1)
    for s in skins:
        bad = s.unweighted
        if len(bad):
            issue("DEFORM_UNWEIGHTED", "error", "deformation", rg, f"{s.obj.name}: {len(bad)} vertices have no weight and stay behind in every pose", count=len(bad), part=part_name(s.obj, int(bad[0])))
    rest_q = {b.name: b.matrix_local.to_quaternion() for b in arm.data.bones}
    text = {"joint_volume_loss": ("DEFORM_JOINT_VOLUME", "the joint loses {:.0%} of its volume"), "part_volume_loss": ("DEFORM_PART_VOLUME", "part '{p}' loses {:.0%} of its volume"),
            "flipped": ("DEFORM_FLIPPED", "{:.0%} of the skin around the joint turns inside out (part '{p}')"), "degenerate": ("DEFORM_DEGENERATE", "{} faces collapse (part '{p}')"),
            "stretch": ("DEFORM_STRETCH", "an edge of part '{p}' stretches to {:.1f}x")}
    todo = [p for p in poses(arm, rig) if not args["poses"] or p[0] in args["poses"]]
    report, files = {}, {}
    if args["out_dir"]:
        Path(args["out_dir"]).mkdir(parents=True, exist_ok=True)
    for name, joint, rots in todo:
        for pb in arm.pose.bones:
            pb.matrix_basis.identity()
        for b, q in rots.items():
            arm.pose.bones[b].rotation_quaternion = rest_q[b].inverted() @ q @ rest_q[b]
        bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get()
        w = arm.matrix_world.to_3x3()
        turns = {pb.name: np.array(w @ (pb.matrix.to_quaternion() @ rest_q[pb.name].inverted()).to_matrix() @ w.inverted()) for pb in arm.pose.bones}
        moved = {joint} | {b.name for b in arm.data.bones[joint].children_recursive}
        a, b = (np.array(arm.matrix_world @ p) for p in (arm.data.bones[joint].head_local, arm.pose.bones[joint].head))
        total = {}
        for s in skins:
            m, at = measure(s, dg, turns, moved, a, b, height)
            for k, v in m.items():
                if k not in total or v > total[k][0]:
                    total[k] = (v, part_name(s.obj, at[k]) if k in at else s.obj.name)
        report[name] = {"joint": joint, "unweighted": sum(len(s.unweighted) for s in skins), **{k: round(v, 4) for k, (v, _) in total.items()}}
        for k, (warn, fail) in limits.items():
            v, part = total[k]
            if v > warn:
                issue(text[k][0], "error" if v > fail else "warning", "deformation", rg, f"{name}: " + text[k][1].format(v, p=part), pose=name, bone=joint, part=part, value=round(v, 4), limit=warn if v <= fail else fail)
        if args["out_dir"]:
            files[name] = contact_image(Path(args["out_dir"]) / f"{name}.png", args["size"], objs, dg, Vector(b), height)
    sev = {i["severity"] for i in ISSUES}
    bc.finish(args, verdict="FAIL" if "error" in sev else "WARNING" if "warning" in sev else "PASS", issues=ISSUES, poses=report, limits=limits, files=files)


if __name__ == "__main__":
    main()
