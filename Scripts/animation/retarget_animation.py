"""Retarget clips from any humanoid motion file (or a rig with our names) onto an auto_rig.py skeleton.

blender -b --factory-startup --python-exit-code 1 --python Scripts/animation/retarget_animation.py -- --input rig.blend --source walk.fbx --out anim.blend \
    [--clips '{"mixamo.com":"Walk"}'] [--mapping map.json] [--in_place true] [--loop auto|true|false|'["Walk"]'] [--close_loop true]
Method: world-space rotation deltas from each rest pose, so bone rolls do not matter; arms and legs are first aligned to the source rest direction.
"""
import itertools, json, math, re, sys
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / "lib")]
import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector
import bl_common as bc
from generate_animation import write_action
from pose_engine import Solver

MAPS = json.loads((bc.ROOT / "Templates" / "Rigs" / "retarget_maps.json").read_text(encoding="utf-8"))


def export_motion(arm, path, fps=None):
    """Skeleton-only FBX with every action, laid out like a Mixamo download."""
    if fps:
        bpy.context.scene.render.fps = fps
    arm.animation_data.action = None                                   # the exporter stores the current pose as the rest pose
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix()
    bpy.context.view_layer.update()
    bc.select([arm], arm)
    bpy.ops.export_scene.fbx(filepath=str(path), use_selection=True, object_types={"ARMATURE"}, axis_forward="-Z", axis_up="Y", add_leaf_bones=False,
                             bake_anim=True, bake_anim_use_all_actions=True, bake_anim_use_nla_strips=False, bake_anim_simplify_factor=0.0)


# ---------------------------------------------------------------- names
def norm(name):
    return re.sub(r"[._\-\s]", "", name).lower()


def split_side(name):
    return next(((name[len(s):], i) for i, s in enumerate(("Left", "Right")) if name.startswith(s)), (name, None))


def auto_map(source, target):
    """{target bone: source bone} from the best matching name table, and that table's name."""
    best, best_name = {}, None
    for map_name, table in MAPS["maps"].items():
        prefix = table.get("prefix")
        hit = [n for n in source if prefix and re.search(prefix, n, re.I)]
        rank = lambda n: not n.startswith("ORG-")                      # Rigify: ORG bones carry the full rotation, DEF bones share the twist
        names = {}
        for n in sorted(hit or source, key=rank):
            names.setdefault(norm(re.sub(prefix, "", n, flags=re.I) if prefix else n), n)
        found, used = {}, set()
        for t in target:
            base, side = split_side(t)
            cands = [t] if table.get("identity") else [c.replace("{s}", table["sides"][side] if side is not None else "") for c in table["bones"].get(base, [])]
            src = next((names[norm(c)] for c in cands if norm(c) in names and names[norm(c)] not in used), None)
            if src:
                found[t] = src; used.add(src)
        if len(found) > len(best):
            best, best_name = found, map_name
    return best, best_name


def required_bones(rig, bones):
    need = [rig["body"]] + [l[k] for l in rig["limbs"] for k in ("upper", "lower", "end")]
    return need + [b for b in ("Chest", "Head") if b in bones]


def build_map(source, target, rig, custom):
    mapping, name = auto_map(source, target)
    for t, s in (custom or {}).items():
        if t not in target or (s and s not in source):
            raise SystemExit(f"mapping: '{t}': '{s}' names a bone that does not exist")
        mapping.pop(t, None)
        if s:
            mapping[t] = s
    missing = [b for b in required_bones(rig, target) if b not in mapping]
    if missing:
        raise SystemExit(f"unmapped required bones: {', '.join(missing)}. Best name table: {name}. Pass --mapping {{\"<our bone>\": \"<source bone>\"}}")
    return mapping, name


# ---------------------------------------------------------------- source
def rot(m):
    return m.to_3x3().normalized().to_quaternion()


def pose_bags(action):
    """(slot, number of bone curves) for every slot of an action."""
    return [(s, sum(fc.data_path.startswith("pose.bones") for l in action.layers for st in l.strips for b in st.channelbags if b.slot_handle == s.handle for fc in b.fcurves)) for s in action.slots]


def open_source(path):
    path = Path(path)
    if path.suffix.lower() == ".blend":
        bc.open_blend(path)
    else:
        bc.reset()
        if path.suffix.lower() == ".bvh":
            bpy.ops.import_anim.bvh(filepath=str(path), update_scene_fps=True)
        else:
            bc.import_model(path)


def clip_name(action, path, wanted, count):
    """Wanted name, or None if the action was not asked for."""
    raw = action.get("as_clip") or action.name
    if isinstance(wanted, dict):
        return next((v for k, v in wanted.items() if k == raw or k in raw), None)
    parts = [p for p in raw.split("|") if p]
    parts = [p for p in parts if not re.fullmatch(r"(mixamo\.com|Layer\d*|BaseLayer|Take ?\d+|Armature.*|.*_Rig)(\.\d+)?", p, re.I)] or [Path(path).stem]
    name = "_".join(w[:1].upper() + w[1:] for w in re.split(r"[^A-Za-z0-9]+", parts[-1]) if w) or "Clip"
    return name if not wanted or name in wanted or raw in wanted else None


def sample(path, target, rig, args):
    """Read the source once: rest pose and per-frame world matrices of the mapped bones, resampled to the output rate."""
    open_source(path)
    arms = [o for o in bpy.context.scene.objects if o.type == "ARMATURE" and not o.get("as_helper")]
    if not arms:
        raise SystemExit(f"no armature in {path}")
    arm = max(arms, key=lambda a: len(auto_map([b.name for b in a.data.bones], target)[0]))
    mapping, table = build_map([b.name for b in arm.data.bones], target, rig, args["mapping"])
    arm.data.pose_position = "POSE"
    ad = arm.animation_data or arm.animation_data_create()
    for t in list(ad.nla_tracks):
        ad.nla_tracks.remove(t)
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    names, clips, rest = {b.name for b in arm.data.bones}, [], None
    for act in sorted(bpy.data.actions, key=lambda a: (a.get("as_order", 0), a.name)):
        slot, n = max(pose_bags(act), key=lambda x: x[1], default=(None, 0))
        if not n or not any(f'"{b}"' in fc.data_path for fc in bc.fcurves(act) for b in names):
            continue
        name = clip_name(act, path, args["clips"], len(clips))
        if not name:
            continue
        while name in {c["name"] for c in clips}:
            name += "_2"
        ad.action = act; ad.action_slot = slot
        a, b = (act.frame_start, act.frame_end) if act.use_frame_range else act.frame_range
        count = max(2, round((b - a) / fps * args["fps"]))
        frames = []
        for i in range(count + 1):
            t = a + (b - a) * i / count
            scene.frame_set(int(t // 1), subframe=t % 1)
            w = arm.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world if arm.constraints or arm.parent else arm.matrix_world
            if rest is None:
                rest = {t_: w @ arm.data.bones[s].matrix_local for t_, s in mapping.items()}
            frames.append({t_: w @ arm.pose.bones[s].matrix for t_, s in mapping.items()})
        clips.append({"name": name, "source_action": act.name, "frames": frames, "seconds": (b - a) / fps, "loop": act.get("as_loop"), "events": act.get("as_events", "[]")})
    if not clips:
        raise SystemExit(f"no matching bone animation in {path}; actions: {[a.name for a in bpy.data.actions]}")
    start = clips[0]["frames"][0]
    warn = []
    if all(rot(start[b]).rotation_difference(rot(rest[b])).angle % (2 * math.pi) < 0.01 for b in rest) and len(rest) > 5:
        warn.append("the source rest pose equals its first frame: the file has no bind pose, so any lean or foot angle in that frame is lost. Export the motion with its skin")
    return {"warnings": warn, "rest": rest, "clips": clips, "mapping": mapping, "table": table, "fps": fps}


# ---------------------------------------------------------------- transfer
def facing(src, dst):
    """Rotation from source world axes to ours: best fit of the rest joints, snapped to whole axes unless the source is turned."""
    s, t = src - src.mean(0), dst - dst.mean(0)
    u, _, vt = np.linalg.svd(s.T @ t)
    r = vt.T @ np.diag([1, 1, np.sign(np.linalg.det(vt.T @ u.T))]) @ u.T
    grid = [np.array([[sg[i] * (p[i] == j) for j in range(3)] for i in range(3)]) for p in itertools.permutations(range(3)) for sg in itertools.product((1, -1), repeat=3)]
    q = max((g for g in grid if np.linalg.det(g) > 0), key=lambda g: np.trace(r.T @ g))
    e = r @ q.T
    yaw = math.atan2(e[1, 0] - e[0, 1], e[0, 0] + e[1, 1])
    m = Matrix.Rotation(yaw, 3, "Z") @ Matrix(q.tolist()) if abs(yaw) > math.radians(15) else Matrix(q.tolist())
    return m.to_quaternion()


def rest_alignment(solver, rig, src):
    """Per bone: rotation from our rest pose to the source rest pose (A-pose against T-pose). Torso, clavicles and feet keep our rest."""
    head, out = solver.head, {}
    for b in solver.bones:
        n, par = b.name, solver.parent[b.name]
        limb = next((l for l in rig["limbs"] if n in (l["upper"], l["lower"], l["end"])), None)
        if limb and n != limb["end"]:
            tip = limb["lower"] if n == limb["upper"] else limb["end"]
            out[n] = (head[tip] - head[n]).rotation_difference(src[tip] - src[n])
        elif par is None or n == rig["body"] or (limb and limb["kind"] == "foot"):
            out[n] = Quaternion()
        else:
            out[n] = out[par].copy()
    return out


def positions(solver, D, body, root=(0, 0, 0)):
    """Joint positions from rotations. `body` and `root` are offsets in metres."""
    P = {}
    for b in solver.bones:
        n, par = b.name, solver.parent[b.name]
        P[n] = P[par] + D[par] @ (solver.head[n] - solver.head[par]) if par else solver.head[n] + Vector(root)
        if n == solver.rig["body"]:
            P[n] = P[n] + Vector(body)
    return P


def balls(solver, feet, frames):
    """Tip of every foot bone per frame, the point validate_asset.py measures."""
    return {l["name"]: np.array([P[l["end"]] + D[l["end"]] @ (solver.tail[l["end"]] - solver.head[l["end"]]) for D, P in frames]) for l in feet}


def find_contacts(tracks, fps, unit):
    """Frames where a foot is planted: near its lowest height and moving with the ground. Returns per-frame flags and the ground velocity."""
    if not tracks:
        return [], np.zeros(2)
    low, vel = {}, {}
    floor = min(np.percentile(p[:, 2], 5) for p in tracks.values())
    for f, p in tracks.items():
        vel[f] = np.gradient(p[:, :2], axis=0) * fps
        low[f] = p[:, 2] < floor + 0.04 * unit
    pool = np.concatenate([vel[f][low[f]] for f in tracks])
    ground = np.median(pool, axis=0) if len(pool) else np.zeros(2)
    tol = max(0.2 * unit, 0.3 * float(np.linalg.norm(ground)))
    ok = {f: low[f] & (np.linalg.norm(vel[f] - ground, axis=1) < tol) for f in tracks}
    return [{f: bool(ok[f][i]) for f in tracks} for i in range(len(next(iter(ok.values()))))], ground


def foot_slide(tracks, contacts, fps, speed):
    """Speed of planted feet relative to the ground (which moves at +speed along Y for in-place clips)."""
    v = [math.hypot(d[0], d[1] - speed) for f, p in tracks.items() for i in range(len(p) - 1) if contacts[i][f] and contacts[i + 1][f] for d in [(p[i + 1] - p[i]) * fps]]
    return {"max_mps": round(max(v), 3), "mean_mps": round(sum(v) / len(v), 3), "contact_steps": len(v)} if v else {"max_mps": None, "mean_mps": None, "contact_steps": 0}


def close_loop(rots, body, window):
    """Fade the difference between the last and the first frame into the end of the clip. Returns the gap that was there, in degrees."""
    n, gap = len(rots) - 1, 0.0
    fix = {b: rots[0][b] @ rots[-1][b].inverted() for b in rots[0]}
    for b, q in fix.items():
        if q.w < 0:
            fix[b] = -q
        gap = max(gap, math.degrees(fix[b].angle))
    shift = body[0] - body[-1]
    for i in range(max(0, n - window), n + 1):
        t = (i - (n - window)) / window; w = t * t * (3 - 2 * t)
        for b in rots[i]:
            rots[i][b] = Quaternion().slerp(fix[b], w) @ rots[i][b]
        body[i] = body[i] + shift * w
    return gap


def store(arm, solver, name, frames, fps, order, loop, speed=0.0, root_motion=False, travel=(0, 0, 0), contacts=(), events="[]"):
    """Write a clip with the same custom properties as generate_animation.py."""
    loc = [solver.local(*f) for f in frames]
    act = write_action(arm, name, [x[0] for x in loc], [x[1] for x in loc], fps)
    act["as_clip"], act["as_loop"], act["as_order"] = name, bool(loop), order
    act["as_events"], act["as_speed"], act["as_root_motion"] = events, float(speed), bool(root_motion)
    act["as_travel"], act["as_contacts"] = json.dumps([float(x) for x in travel]), json.dumps(list(contacts))
    return act


def ground_weapon(solver, frames):
    """Turn the wrist when a held weapon would go through the floor."""
    wb = solver.rig.get("weapon", {}).get("bone")
    if not solver.weapon_pts or wb not in solver.parent:
        return 0
    hand, turned = solver.parent[wb], 0
    grip = solver.head[wb] - solver.head[hand]
    for D, P in frames:
        for k in range(4):
            Dw, _ = solver.ground_weapon(D[wb], P[wb])
            step = Dw @ D[wb].inverted()
            if abs(step.angle) < 1e-4:
                break
            turned += k == 0
            D[hand], D[wb] = step @ D[hand], Dw
            P[wb] = P[hand] + D[hand] @ grip
    if turned:
        solver.limit_wrists(frames)
    return turned


def retarget_clip(clip, src, solver, rig, args):
    """Source matrices to (D, P) frames in our armature space."""
    A, ratio, align, fps = src["axes"], src["ratio"], src["align"], args["fps"]
    rest_q = {b: rot(m) for b, m in src["rest"].items()}
    body, loop = rig["body"], clip["loop"]
    rots, off, src_feet = [], [], {l["name"]: [] for l in src["feet"]}
    for fr in clip["frames"]:
        D = {}
        for b in solver.bones:
            n, par = b.name, solver.parent[b.name]
            if n in fr and par is not None:
                D[n] = A @ (rot(fr[n]) @ rest_q[n].inverted()) @ A.inverted() @ align[n]
            else:
                D[n] = D[par].copy() if par else Quaternion()
        rots.append(D)
        off.append(np.array(A @ (fr[body].translation - src["rest"][body].translation)) * ratio)
        for l in src["feet"]:
            tip = next((b.name for b in solver.bones if solver.parent[b.name] == l["end"] and b.name in fr), l["end"])
            src_feet[l["name"]].append(np.array(A @ fr[tip].translation) * ratio)
    off, n = np.array(off), len(rots) - 1
    seconds = n / fps
    contacts, ground = find_contacts({f: np.array(p) for f, p in src_feet.items()}, fps, solver.unit)
    if np.linalg.norm(off[0, :2]) > 0.5 * solver.unit:                 # captured away from the origin
        off[:, :2] -= off[0, :2]
    travel = np.array([*(off[-1, :2] - off[0, :2]), 0.0])
    moving = np.linalg.norm(travel) > 0.25 * solver.unit
    path = travel * np.linspace(0, 1, n + 1)[:, None] if loop else (off - off[0]) * [1, 1, 0]
    root = np.zeros((n + 1, 3))
    if args["in_place"] or moving or loop:
        off = off - path                                               # sway stays in the hips, travel goes to the root or away
        if moving and not args["in_place"]:
            root = path
    root_motion = bool(moving and not args["in_place"])
    speed = (-travel[1] / seconds if moving else float(ground[1]) if ground[1] > 0.2 * solver.unit else 0.0) if loop else 0.0
    gap = close_loop(rots, off, max(2, round(n * args["loop_blend"]))) if loop and args["close_loop"] else None
    frames = [(D, positions(solver, D, o, r)) for D, o, r in zip(rots, off, root)]
    tracks, lift = balls(solver, src["feet"], frames), 0.0
    planted = [p[i, 2] - solver.tail[l["end"]].z for l in src["feet"] for p in [tracks[l["name"]]] for i in range(n + 1) if contacts[i][l["name"]]]
    if planted and args["ground"]:                                     # one constant shift: different foot heights, same motion
        lift = -float(np.median(planted))
        frames = [(D, positions(solver, D, o + np.array([0, 0, lift]), r)) for D, o, r in zip(rots, off, root)]
        tracks = balls(solver, src["feet"], frames)
    turned = ground_weapon(solver, frames)
    move = [Vector(r) for r in root]                                   # cloth is simulated in place, or a loop would jump back at its seam
    for (D, P), r in zip(frames, move):
        P.update({b: p - r for b, p in P.items()})
    solver.add_secondary(frames, 1 / fps, loop, [0, min(abs(speed), 4) * 0.10, min(abs(speed), 4) * 0.02])
    for (D, P), r in zip(frames, move):
        P.update({b: p + r for b, p in P.items()})
    info = {"clip": clip["name"], "source_action": clip["source_action"], "frames": n, "seconds": round(seconds, 3), "source_seconds": round(clip["seconds"], 3), "loop": loop,
            "speed": round(speed, 3), "root_motion": root_motion, "travel": [round(float(x), 3) for x in travel], "loop_gap_deg_before": None if gap is None else round(gap, 2),
            "ground_shift": round(lift, 4), "weapon_frames_turned": turned, "foot_slide": foot_slide(tracks, contacts, fps, 0.0 if root_motion else speed)}
    return frames, {"loop": loop, "speed": speed, "root_motion": root_motion, "travel": travel, "contacts": contacts, "events": clip["events"]}, info


def main():
    args = bc.script_args(["input", "source", "out"], {"clips": None, "mapping": None, "fps": 30, "in_place": False, "loop": "auto", "close_loop": True, "loop_blend": 0.25,
                                                      "ground": True, "keep_existing": False})
    if isinstance(args["mapping"], str):
        args["mapping"] = json.loads(Path(args["mapping"]).read_text(encoding="utf-8"))
    if isinstance(args["clips"], str):
        args["clips"] = [args["clips"]]

    def target():
        bc.open_blend(args["input"])
        arm = bc.armature()
        if not arm or "as_rig" not in arm:
            raise SystemExit("the input has no Art Studio rig; run auto_rig.py first")
        return arm, json.loads(arm["as_rig"])
    arm, rig = target()
    src = sample(args["source"], [b.name for b in arm.data.bones if not b.name.startswith(("CTRL_", "POLE_"))], rig, args)
    arm, rig = target()
    solver = Solver(arm, rig, bc.meshes(0))
    joints = [b for b in src["rest"] if solver.parent[b]]
    A = facing(np.array([src["rest"][b].translation for b in joints]), np.array([solver.head[b] for b in joints]))
    heads = {b: A @ m.translation for b, m in src["rest"].items()}
    src["feet"] = [l for l in rig["limbs"] if l["kind"] == "foot"]

    def reach(p, limbs):
        return sum((p[l["lower"]] - p[l["upper"]]).length + (p[l["end"]] - p[l["lower"]]).length for l in limbs)
    limbs = src["feet"] or rig["limbs"]
    if not limbs:
        raise SystemExit("the target rig has no limbs to take a scale from")
    src.update(axes=A, ratio=reach(solver.head, limbs) / reach(heads, limbs), align=rest_alignment(solver, rig, heads))
    order = 0
    if args["keep_existing"]:
        order = max([a.get("as_order", 0) for a in bc.clips()], default=-1) + 1
    else:
        for a in bc.clips():
            bpy.data.actions.remove(a)
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = args["fps"], 1.0
    arm.data.pose_position = "POSE"
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
    report, first = [], None
    for i, clip in enumerate(src["clips"]):
        want = args["loop"]
        if want == "auto":
            words = re.split(r"_|(?<=[a-z])(?=[A-Z])", clip["name"])
            clip["loop"] = bool(clip["loop"]) if clip["loop"] is not None else any(w.lower() in MAPS["loop_words"] for w in words)
        else:
            clip["loop"] = clip["name"] in want if isinstance(want, list) else bool(want)
        frames, meta, info = retarget_clip(clip, src, solver, rig, args)
        act = store(arm, solver, clip["name"], frames, args["fps"], order + i, **meta)
        first = first or act; report.append(info)
    bc.assign_action(arm, first)
    scene.frame_start, scene.frame_end = 0, int(first.frame_end)
    scene.frame_set(0)
    bc.save_blend(args["out"])
    bc.finish(args, clips=report, fps=args["fps"], source_fps=src["fps"], name_table=src["table"], mapping=src["mapping"], scale=round(src["ratio"], 5), warnings=src["warnings"],
              unmapped=[b.name for b in solver.bones if b.name not in src["mapping"]], source_axes=[round(math.degrees(a), 1) for a in A.to_euler()])


if __name__ == "__main__":
    main()
