"""Rigify IK/FK controls beside our deform skeleton, for hand animation, and baking back to clean clips.

blender -b --factory-startup --python-exit-code 1 --python Scripts/rigging/rigify_control_rig.py -- --input rig.blend --out controls.blend
    ... animate <Name>_Controls in the UI, one action per clip, frames at the output rate, then:
blender -b --factory-startup --python-exit-code 1 --python Scripts/rigging/rigify_control_rig.py -- --mode bake --input controls.blend --out anim.blend \
    [--clips '["Wave"]'] [--loop '["Wave"]'] [--secondary auto|true|false]
"""
import json, re, sys
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / p) for p in ("lib", "animation")]
import addon_utils, bpy
import numpy as np
from mathutils import Quaternion, Vector
import bl_common as bc

HELPER = "MCH-AS-"


def rigify_name(bone):
    """LeftUpperArm -> upper_arm.L"""
    base, side = next(((bone[len(s):], "." + s[0]) for s in ("Left", "Right") if bone.startswith(s)), (bone, ""))
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", base).lower() + side


def enable_rigify():
    """In-process only. Rigify reads its own preferences entry, so the entry must exist in memory; nothing saves it."""
    errors = []
    bpy.context.preferences.use_preferences_save = False
    mod = addon_utils.enable("rigify", default_set=True, persistent=True, handle_error=lambda ex: errors.append(repr(ex)))
    if mod is None:
        raise SystemExit(f"Rigify could not be enabled in Blender {bpy.app.version_string}: {errors or 'add-on not found'}")
    if not hasattr(bpy.types.PoseBone, "rigify_type"):
        raise SystemExit(f"Rigify {mod.bl_info['version']} did not register its bone properties in Blender {bpy.app.version_string}")
    return ".".join(map(str, mod.bl_info["version"]))


def plan(arm, rig):
    """[(chain of our bones, Rigify type)]: spine, head, limbs, then every other bone as a tentacle chain or a plain control."""
    bones = {b.name: b for b in arm.data.bones if not b.name.startswith(("CTRL_", "POLE_"))}
    limbs = {l[k] for l in rig["limbs"] for k in ("upper", "lower", "end")}
    line = [bones["Head"]] if "Head" in bones else []
    while line and line[0].parent and line[0].name != rig["body"]:
        line.insert(0, line[0].parent)
    names = [b.name for b in line]
    if names[:1] != [rig["body"]] or len(names) < 4:
        raise SystemExit(f"Rigify needs a spine of three bones plus a head; '{rig['type']}' has {names or 'no Head bone'} from '{rig['body']}'")
    out = [(names[:3], "spines.basic_spine"), (names[3:], "spines.super_head")]
    for l in rig["limbs"]:
        chain = [l["upper"], l["lower"], l["end"]]
        if l["kind"] == "foot":
            toe = [b.name for b in bones[l["end"]].children if b.name in bones]
            if len(toe) != 1:
                raise SystemExit(f"Rigify legs need exactly one toe bone under {l['end']}, found {toe}")
            out.append((chain + toe, "limbs.leg" if rig["unity_humanoid"] else "limbs.paw"))
        else:
            out.append((chain, "limbs.arm"))
    done = {n for c, _ in out for n in c}
    for n, b in bones.items():
        if n in done or b.parent is None:
            continue
        chain = [n]
        while (kids := [k for k in bones[chain[-1]].children if k.name not in done]) and len(kids) == 1 and kids[0].use_connect:
            chain.append(kids[0].name)
        out.append((chain, "limbs.simple_tentacle" if len(chain) > 1 else "basic.super_copy")); done |= set(chain)
    return out


def make_metarig(arm, rig, chains):
    """Our joints as a Rigify metarig. Straight limbs get a 0.5 % bend, because Rigify takes the hinge direction from it."""
    data = bpy.data.armatures.new("as_metarig"); meta = bpy.data.objects.new("as_metarig", data)
    bpy.context.scene.collection.objects.link(meta)
    meta.matrix_world = arm.matrix_world
    src, types = arm.data.bones, {}
    bend = {}
    for l in rig["limbs"]:
        a, k, e = (src[l[x]].head_local for x in ("upper", "lower", "end"))
        n = (e - a).normalized(); off = k - a; off = off - n * off.dot(n)
        if off.length < 0.004 * (e - a).length:
            pole = Vector((0, 1, 0)) if l["kind"] == "hand" else Vector(l["pole"])     # elbows point back, knees along their pole
            bend[l["lower"]] = a + n * (k - a).dot(n) + (pole - n * pole.dot(n)).normalized() * 0.005 * (e - a).length
    head = {b.name: bend.get(b.name, b.head_local).copy() for b in src}
    bc.select([meta]); bpy.ops.object.mode_set(mode="EDIT")
    eb = data.edit_bones
    for chain, kind in chains:
        for i, n in enumerate(chain):
            e = eb.new(rigify_name(n)); e.head = head[n]
            e.tail = head[chain[i + 1]] if i + 1 < len(chain) else src[n].tail_local
            e.align_roll(src[n].matrix_local.to_3x3().col[2])
    for chain, kind in chains:
        for i, n in enumerate(chain):
            par = src[n].parent
            if par and par.parent:                                     # children of our Root hang from Rigify's own root control
                eb[rigify_name(n)].parent = eb[rigify_name(par.name)]
            eb[rigify_name(n)].use_connect = i > 0
        types[rigify_name(chain[0])] = kind
        if kind == "limbs.leg":                                        # marks the heel for the foot roll
            ankle, foot = head[chain[2]], eb[rigify_name(chain[2])]
            heel = eb.new("heel_" + rigify_name(chain[2])); w = abs(ankle.z) * 0.4
            back = Vector((ankle.x - foot.tail.x, ankle.y - foot.tail.y, 0)) * 0.35
            heel.head, heel.tail = Vector((ankle.x - w, ankle.y, 0)) + back, Vector((ankle.x + w, ankle.y, 0)) + back
            heel.parent = foot
    bpy.ops.object.mode_set(mode="OBJECT")
    tone = {"spines": "Torso", "basic": "Extra", "limbs": "Limbs"}
    colls = {}
    for row, title in enumerate(("Torso", "Limbs", "FK", "Tweak", "Extra", "Root"), 1):
        colls[title] = data.collections.new(title); colls[title].rigify_ui_row = row
    for b in data.bones:
        colls["Torso"].assign(b)
    for name, kind in types.items():
        pb = meta.pose.bones[name]; pb.rigify_type = kind
        family = [name] + [b.name for b in data.bones[name].children_recursive if b.use_connect]
        for n in family:
            colls["Torso"].unassign(data.bones[n]); colls[tone[kind.split(".")[0]] if kind != "limbs.simple_tentacle" else "Extra"].assign(data.bones[n])
        p = pb.rigify_parameters
        if kind in ("limbs.leg", "limbs.arm", "limbs.paw"):
            p.segments = 1
        for ref, coll in (("fk_coll_refs", "FK"), ("tweak_coll_refs", "Tweak")):
            if hasattr(p, ref) and kind != "basic.super_copy":
                getattr(p, ref).add().set_collection(colls[coll])
    return meta


def build(args):
    version = enable_rigify()
    bc.open_blend(args["input"])
    arm = bc.armature()
    if not arm or "as_rig" not in arm:
        raise SystemExit("the input has no Art Studio rig; run auto_rig.py first")
    rig = json.loads(arm["as_rig"])
    chains = plan(arm, rig)
    before = set(bpy.data.objects)
    meta = make_metarig(arm, rig, chains)
    from rigify.generate import generate_rig
    try:
        bc.select([meta]); generate_rig(bpy.context, meta)
    except Exception as ex:
        raise SystemExit(f"Rigify {version} failed to generate on Blender {bpy.app.version_string}: {type(ex).__name__}: {ex}")
    if bpy.context.object and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    ctrl = meta.data.rigify_target_rig
    bpy.data.objects.remove(meta)
    ctrl.name = ctrl.data.name = arm.name.removesuffix("_Rig") + "_Controls"
    for o in set(bpy.data.objects) - before:                           # keeps validators and exporters away from controls and widgets
        o["as_helper"] = 1
    ours = [b.name for b in arm.data.bones if not b.name.startswith(("CTRL_", "POLE_"))]
    root = next(b.name for b in arm.data.bones if b.parent is None)
    bc.select([ctrl]); bpy.ops.object.mode_set(mode="EDIT")
    eb = ctrl.data.edit_bones
    for n in ours:                                                     # our rest orientation, riding on the Rigify bone
        e = eb.new(HELPER + n); rest = arm.data.bones[n]
        e.head, e.tail = rest.head_local, rest.tail_local; e.align_roll(rest.matrix_local.to_3x3().col[2])
        e.parent, e.use_deform = eb["root" if n == root else "ORG-" + rigify_name(n)], False
    bpy.ops.object.mode_set(mode="OBJECT")
    hidden = ctrl.data.collections.get("MCH") or ctrl.data.collections.new("MCH")
    hidden.is_visible = False
    bc.assign_action(arm, None)
    for pb in arm.pose.bones:
        pb.matrix_basis.identity()
    for n in ours:
        hidden.assign(ctrl.data.bones[HELPER + n])
        for kind in ("COPY_LOCATION", "COPY_ROTATION") if n in (root, rig["body"]) else ("COPY_ROTATION",):
            c = arm.pose.bones[n].constraints.new(kind); c.name = "AS_RIGIFY"; c.target, c.subtarget = ctrl, HELPER + n
    for pb in ctrl.pose.bones:                                         # our bones keep their length, so stretch would only mislead
        pb.ik_stretch = 0.0
        if "IK_Stretch" in pb:
            pb["IK_Stretch"] = 0.0
    ctrl["as_controls_for"] = arm.name
    arm.hide_select = True
    bc.select([ctrl]); bpy.context.view_layer.update()
    rest_error = max((arm.pose.bones[n].matrix.translation - arm.data.bones[n].head_local).length for n in ours)
    turn_error = max(min(q.angle, 6.283185307 - q.angle) for n in ours for q in [arm.pose.bones[n].matrix.to_quaternion().rotation_difference(arm.data.bones[n].matrix_local.to_quaternion())])
    if rest_error > 1e-3 or turn_error > 0.01:
        raise SystemExit(f"the control rig moves the rest pose by {rest_error * 1000:.1f} mm and {turn_error * 57.3:.2f} degrees")
    hidden_prefix = ("ORG-", "DEF-", "MCH-", "VIS_")
    controls = [b.name for b in ctrl.data.bones if not b.name.startswith(hidden_prefix)]
    bc.save_blend(args["out"])
    bc.finish(args, rigify=version, controls=controls, control_rig=ctrl.name, bones={n: "ORG-" + rigify_name(n) for n in ours if n != root}, types={c[0]: k for c, k in chains},
              rest_error_mm=round(rest_error * 1000, 4), rest_error_deg=round(turn_error * 57.29578, 4))


def bake(args):
    from pose_engine import Solver
    from retarget_animation import balls, close_loop, find_contacts, foot_slide, pose_bags, positions, store
    bc.open_blend(args["input"])
    scene = bpy.context.scene
    ctrl = next((o for o in scene.objects if o.type == "ARMATURE" and "as_controls_for" in o), None)
    if not ctrl:
        raise SystemExit("the input has no control rig; build one first")
    arm = bpy.data.objects[ctrl["as_controls_for"]]; rig = json.loads(arm["as_rig"])
    fps = scene.render.fps / scene.render.fps_base
    names = {b.name for b in ctrl.data.bones}
    acts = []
    for a in bpy.data.actions:
        slot, n = max(pose_bags(a), key=lambda x: x[1], default=(None, 0))
        if n and "as_clip" not in a and any(fc.data_path.split('"')[1] in names for fc in bc.fcurves(a) if '"' in fc.data_path):
            acts.append((a, slot))
    lost = [c for c in args["clips"] or [] if c not in {a.name for a, _ in acts}]
    if lost or not acts:
        raise SystemExit(f"no control-rig action for clips {lost or 'at all'}; actions on the controls: {[a.name for a, _ in acts]}")
    solver = Solver(arm, rig, bc.meshes(0))
    feet = [l for l in rig["limbs"] if l["kind"] == "foot"]
    root = next(b.name for b in solver.bones if b.parent is None)
    done, error = [], 0.0
    bc.assign_action(arm, None)
    ad = ctrl.animation_data or ctrl.animation_data_create()
    saved = {pb.name: pb.matrix_basis.copy() for pb in ctrl.pose.bones}
    for a, slot in acts:
        if args["clips"] and a.name not in args["clips"]:
            continue
        for pb in ctrl.pose.bones:                                     # controls without keys stay where the animator left them
            pb.matrix_basis = saved[pb.name]
        ad.action = a; ad.action_slot = slot
        lo, hi = (a.frame_start, a.frame_end) if a.use_frame_range else a.frame_range
        n = max(2, round((hi - lo) / fps * args["fps"]))
        rots, body, roots = [], [], []
        for i in range(n + 1):
            t = lo + (hi - lo) * i / n
            scene.frame_set(int(t // 1), subframe=t % 1)
            m = {b.name: arm.pose.bones[b.name].matrix.copy() for b in solver.bones}
            D = {k: v.to_quaternion() @ solver.rest_q[k].inverted() for k, v in m.items()}
            r = m[root].translation - solver.head[root]
            hips = solver.head[root] + r + D[root] @ (solver.head[rig["body"]] - solver.head[root])
            rots.append(D); roots.append(np.array(r)); body.append(np.array(m[rig["body"]].translation - hips))
            P = positions(solver, D, body[-1], r)
            error = max(error, max((P[k] - m[k].translation).length for k in m))
        loop = a.name in args["loop"] if isinstance(args["loop"], list) else bool(args["loop"] or a.use_cyclic)
        gap = close_loop(rots, body, max(2, n // 4)) if loop else None
        frames = [(D, positions(solver, D, b, r)) for D, b, r in zip(rots, body, roots)]
        tracks = balls(solver, feet, frames)
        contacts, ground = find_contacts(tracks, args["fps"], solver.unit)
        travel = roots[-1] - roots[0]
        root_motion = bool(np.linalg.norm(travel[:2]) > 0.05 * solver.unit)
        speed = float(ground[1]) if loop and not root_motion and ground[1] > 0.2 * solver.unit else 0.0
        keyed = {fc.data_path.split('"')[1] for fc in bc.fcurves(a) if '"' in fc.data_path}
        cloth = {rigify_name(b) for b in solver.secondary}
        spring = args["secondary"] if args["secondary"] != "auto" else not any(k.startswith(tuple(cloth)) for k in keyed) if cloth else False
        if spring:
            for (D, P), r in zip(frames, roots):
                P.update({b: p - Vector(r) for b, p in P.items()})
            solver.add_secondary(frames, 1 / args["fps"], loop, [0, min(speed, 4) * 0.10, min(speed, 4) * 0.02])
        done.append((a.name, frames, dict(loop=loop, speed=speed, root_motion=root_motion, travel=travel, contacts=contacts),
                     {"clip": a.name, "frames": n, "loop": loop, "speed": round(speed, 3), "root_motion": root_motion, "secondary": bool(spring),
                      "loop_gap_deg_before": None if gap is None else round(gap, 2), "foot_slide": foot_slide(tracks, contacts, args["fps"], speed)}))
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
        for c in [c for c in pb.constraints if c.name.startswith("AS_RIGIFY")]:
            pb.constraints.remove(c)
    scripts = [t for t in bpy.data.texts if t.name.split(".py")[0].endswith("rig_ui")]
    for o in [o for o in bpy.data.objects if o == ctrl or o.name.startswith("WGT-")]:
        bpy.data.objects.remove(o)
    for a, _ in acts:
        bpy.data.actions.remove(a)
    for t in scripts:                                                  # Rigify's GPL interface script is only needed with the controls
        bpy.data.texts.remove(t)
    for c in [c for c in bpy.data.collections if c.name.startswith("WGTS_")]:
        bpy.data.collections.remove(c)
    if not args["keep_existing"]:
        for a in bc.clips():
            bpy.data.actions.remove(a)
    order = max([a.get("as_order", 0) for a in bc.clips()], default=-1) + 1
    made = [store(arm, solver, name, frames, args["fps"], order + i, **meta) for i, (name, frames, meta, _) in enumerate(done)]
    scene.render.fps, scene.render.fps_base = args["fps"], 1.0
    arm.hide_select = False
    bc.assign_action(arm, made[0])
    scene.frame_start, scene.frame_end = 0, int(made[0].frame_end)
    scene.frame_set(0)
    bpy.ops.outliner.orphans_purge(do_recursive=True)
    bc.save_blend(args["out"])
    bc.finish(args, clips=[d[3] for d in done], fps=args["fps"], bake_error_mm=round(error * 1000, 4))


def main():
    args = bc.script_args(["input", "out"], {"mode": "build", "clips": None, "loop": None, "fps": 30, "secondary": "auto", "keep_existing": True})
    if Path(args["input"]).resolve() == Path(args["out"]).resolve():
        raise SystemExit("--out must differ from --input: the input is never changed")
    {"build": build, "bake": bake}[args["mode"]](args)


if __name__ == "__main__":
    main()
