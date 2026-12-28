"""Generate baked FK clips from motion templates in Templates/Animations/<preset>/<Clip>.json.

blender -b --factory-startup --python Scripts/animation/generate_animation.py -- --input rig.blend --out anim.blend \
    --clips '["Idle","Walk"]' --preset humanoid
"""
import json, sys
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / "lib")]
import bpy
import numpy as np
from mathutils import Vector
import bl_common as bc
from pose_engine import Motion, Solver


def find_template(clip, presets):
    for p in presets:
        f = bc.ROOT / "Templates" / "Animations" / p / f"{clip}.json"
        if f.exists():
            return f
    raise SystemExit(f"no motion template for clip '{clip}' in {presets}")


def write_action(arm, name, quats, locs, fps):
    old = bpy.data.actions.get(name)
    if old:
        bpy.data.actions.remove(old)
    act = bpy.data.actions.new(name); act.use_fake_user = True
    slot = act.slots.new("OBJECT", arm.name)
    strip = act.layers.new("Layer").strips.new(type="KEYFRAME")
    bag = strip.channelbag(slot, ensure=True)
    n = len(quats)
    times = np.arange(n, dtype=float)

    def curve(path, index, values, group):
        fc = bag.fcurves.new(path, index=index, group_name=group)
        fc.keyframe_points.add(n)
        co = np.empty(2 * n); co[0::2], co[1::2] = times, values
        fc.keyframe_points.foreach_set("co", co)
        fc.keyframe_points.foreach_set("interpolation", [1] * n)     # linear: one key per frame
        fc.update()
    for bone in quats[0]:
        arr = np.array([q[bone] for q in quats])
        for i in range(1, n):
            if arr[i] @ arr[i - 1] < 0:
                arr[i] = -arr[i]
        path = f'pose.bones["{bone}"].rotation_quaternion'
        for k in range(4):
            curve(path, k, arr[:, k], bone)
    for bone in locs[0]:
        arr = np.array([l[bone] for l in locs])
        for k in range(3):
            curve(f'pose.bones["{bone}"].location', k, arr[:, k], bone)
    act.use_frame_range, act.frame_start, act.frame_end = True, 0, n - 1
    return act


def lowest_points(arm, objs, act, n):
    bc.assign_action(arm, act)
    out = []
    for f in range(n):
        bpy.context.scene.frame_set(f)
        lo, _ = bc.world_bounds(objs, bpy.context.evaluated_depsgraph_get())
        out.append(float(lo[2]))
    return out


def main():
    args = bc.script_args(["input", "out", "clips"], {"preset": None, "fps": 30, "root_motion": [], "ground_fix": [], "keep_existing": False})
    bc.open_blend(args["input"])
    arm, objs = bc.armature(), bc.meshes(0)
    if not arm or "as_rig" not in arm:
        raise SystemExit("the input has no Art Studio rig; run auto_rig.py or retarget_animation.py")
    rig = json.loads(arm["as_rig"])
    presets = [p for p in (args["preset"], rig["type"]) if p]
    scene = bpy.context.scene
    scene.render.fps = args["fps"]
    arm.data.pose_position = "POSE"
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
    if not args["keep_existing"]:
        for a in bc.clips():
            bpy.data.actions.remove(a)
    solver, report = Solver(arm, rig, objs), []
    for order, clip in enumerate(args["clips"]):
        data = json.loads(find_template(clip, presets).read_text(encoding="utf-8"))
        scale = args["fps"] / data.get("fps", 30)
        data["frames"] = max(2, round(data["frames"] * scale))
        motion = Motion(data, rig)
        n = motion.frames + 1
        channels = [motion.sample(i / motion.frames) for i in range(n)]
        root_motion = clip in args["root_motion"]
        root_track = [list(c.get(("root", None), [0, 0, 0])) for c in channels]
        if not root_motion:
            for c in channels:
                if ("root", None) in c:
                    c[("root", None)] = [0, 0, c[("root", None)][2]]
        speed = 0.0
        if data.get("gait"):
            speed = data["gait"]["stride"] * solver.unit / (data["gait"]["duty"] * motion.frames / args["fps"])
            if root_motion:
                for i, c in enumerate(channels):
                    c[("root", None)] = [0, -speed * i / args["fps"] / solver.unit, 0]

        def bake():
            frames = [solver.solve(c) for c in channels]
            if not motion.loop:
                solver.limit_wrists(frames, [c.get(("weapon", "free"), [0])[0] for c in channels])
            wind = [0, min(speed, 4) * 0.10 * data.get("drag", 1.0), min(speed, 4) * 0.02]
            travel = [Vector((*c.get(("root", None), [0, 0])[:2], 0)) * solver.unit if motion.loop else Vector() for c in channels]
            for (D, P), r in zip(frames, travel):            # a loop is simulated in place, or the cloth sees the root jump back at the seam
                P.update({b: p - r for b, p in P.items()})
            solver.add_secondary(frames, 1 / args["fps"], motion.loop, wind)
            for (D, P), r in zip(frames, travel):
                P.update({b: p + r for b, p in P.items()})
            loc = [solver.local(*f) for f in frames]
            return write_action(arm, clip, [x[0] for x in loc], [x[1] for x in loc], args["fps"])
        act = bake()
        lifted = 0.0
        if clip in args["ground_fix"]:
            total = np.zeros(n)
            for _ in range(8):                               # cloth re-simulates after each lift, so iterate
                low = np.array(lowest_points(arm, objs, act, n))
                need = np.maximum(0.0, -low + 0.002)
                if need.max() <= 0.004:
                    break
                k = np.array([1, 2, 1]) / 4
                pad = np.pad(need, 1, mode="wrap" if motion.loop else "edge")
                need = np.maximum(need, np.convolve(pad, k, "valid"))
                total += need; lifted = float(total.max())
                for c, d in zip(channels, need):
                    root = c.get(("root", None), [0, 0, 0])
                    c[("root", None)] = [root[0], root[1], root[2] + float(d) / solver.unit]
                act = bake()
        act["as_clip"], act["as_loop"], act["as_order"] = clip, motion.loop, order
        act["as_events"] = json.dumps(data.get("events", []))
        act["as_speed"] = speed
        act["as_root_motion"] = root_motion
        act["as_travel"] = json.dumps([x * solver.unit for x in root_track[-1]])
        act["as_contacts"] = json.dumps([motion.contacts(i / motion.frames) for i in range(n)])
        report.append({"clip": clip, "frames": motion.frames, "seconds": round(motion.frames / args["fps"], 3), "loop": motion.loop,
                       "speed": round(speed, 3), "root_motion": root_motion, "ground_lift": round(lifted, 4), "events": data.get("events", [])})
    first = bc.clips()[0] if bc.clips() else None
    if first:
        bc.assign_action(arm, first)
        scene.frame_start, scene.frame_end = 0, int(first.frame_end)
        scene.frame_set(0)
    bc.save_blend(args["out"])
    bc.finish(args, clips=report, fps=args["fps"])


if __name__ == "__main__":
    main()
