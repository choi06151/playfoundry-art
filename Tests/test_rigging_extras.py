"""Retargeting, Rigify control rig and deformation test on the Grim_Reaper. pytest runs the tests; Blender runs this same file for its fixtures."""
import json, math, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
try:
    import bpy
except ImportError:
    bpy = None
ARMS = {"LeftArm": "LeftUpperArm", "LeftForeArm": "LeftLowerArm", "RightArm": "RightUpperArm", "RightForeArm": "RightLowerArm"}
LEGS = {"LeftUpLeg": "LeftUpperLeg", "LeftLeg": "LeftLowerLeg", "RightUpLeg": "RightUpperLeg", "RightLeg": "RightLowerLeg"}
TORSO = {"Hips": "Hips", "Spine2": "Chest", "Head": "Head"}
NEXT = {"UpperArm": "LowerArm", "LowerArm": "Hand", "UpperLeg": "LowerLeg", "LowerLeg": "Foot"}

if bpy:                                                                # ------------------------------ inside Blender
    sys.path[:0] = [str(ROOT / "Scripts" / p) for p in ("lib", "animation")]
    import bl_common as bc
    from mathutils import Matrix, Quaternion, Vector

    def turn(axis, deg):
        return Quaternion(axis, math.radians(deg))

    # A lanky stranger in centimetres: long legs, short arms, three spine bones, arbitrary rolls.
    JOINTS = {"Hips": (None, (0, 1, 104)), "Spine": ("Hips", (0, 0, 114)), "Spine1": ("Spine", (0, 1, 125)), "Spine2": ("Spine1", (0, 2, 137)), "Neck": ("Spine2", (0, 2, 152)),
              "Head": ("Neck", (0, 0, 161)), "LeftShoulder": ("Spine2", (5, 1, 147)), "LeftArm": ("LeftShoulder", (17, 2, 147)), "LeftForeArm": ("LeftArm", (39, 2, 147)),
              "LeftHand": ("LeftForeArm", (59, 2, 147)), "LeftUpLeg": ("Hips", (9, 1, 99)), "LeftLeg": ("LeftUpLeg", (9, 0, 53)), "LeftFoot": ("LeftLeg", (9, 3, 9)), "LeftToeBase": ("LeftFoot", (9, -11, 2))}
    TIPS = {"Head": (0, 0, 182), "LeftHand": (76, 2, 147), "LeftToeBase": (9, -19, 2)}

    def skeleton(arm_drop):
        j = {k: (p, Vector(v)) for k, (p, v) in JOINTS.items()}
        tips = {k: Vector(v) for k, v in TIPS.items()}
        pivot, r = j["LeftArm"][1].copy(), turn((0, 1, 0), arm_drop)
        for k in ("LeftForeArm", "LeftHand"):
            j[k] = (j[k][0], pivot + r @ (j[k][1] - pivot))
        tips["LeftHand"] = pivot + r @ (tips["LeftHand"] - pivot)
        flip = lambda v: Vector((-v.x, v.y, v.z))
        for k in [k for k in j if k.startswith("Left")]:
            par = j[k][0]
            j["Right" + k[4:]] = (par.replace("Left", "Right"), flip(j[k][1]))
            if k in tips:
                tips["Right" + k[4:]] = flip(tips[k])
        return j, tips

    def walk_pose(j, u):
        """Rotations of the T-pose skeleton at phase u (0..1), and the hips position. Feet follow a gait with exact two-bone IK."""
        s, hips = math.sin(2 * math.pi * u), j["Hips"][1] + Vector((2 * math.sin(2 * math.pi * u), -110 * u, -7 + 1.5 * math.cos(4 * math.pi * u)))
        D = {"Hips": turn((0, 0, 1), 6 * s), "Spine": turn((1, 0, 0), 4), "Spine1": turn((1, 0, 0), 5), "Spine2": turn((0, 0, 1), -9 * s) @ turn((1, 0, 0), 6), "Neck": turn((1, 0, 0), 3), "Head": turn((0, 0, 1), 12 * s)}
        for side, sg, ph in (("Left", 1, 0.0), ("Right", -1, 0.5)):
            sw = sg * s
            D[side + "Shoulder"] = D["Spine2"]
            D[side + "Arm"] = turn((1, 0, 0), 28 * sw) @ turn((0, 1, 0), 72 * sg)
            D[side + "ForeArm"] = turn((1, 0, 0), 28 * sw - 25 - 12 * sw) @ turn((0, 1, 0), 78 * sg)
            D[side + "Hand"] = D[side + "ForeArm"]
            p, duty, stride = (u + ph) % 1, 0.6, 66.0
            if p < duty:
                y, z = stride * (p / duty - 0.5), 0.0
            else:
                q = (p - duty) / (1 - duty); q2 = q * q * (3 - 2 * q)
                y, z = stride * (0.5 - q2), 14 * math.sin(math.pi * q) ** 2
            up, low, end = (j[side + k][1] for k in ("UpLeg", "Leg", "Foot"))
            hip = hips + D["Hips"] @ (up - j["Hips"][1])
            to = Vector((sg * 9, j["Hips"][1].y - 110 * u + y, end.z + z)) - hip
            l1, l2, d = (low - up).length, (end - low).length, to.length
            n = to.normalized(); pole = (Vector((0, -1, 0)) - n * -n.y).normalized()
            ca = (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d)
            knee = hip + n * l1 * ca + pole * l1 * math.sqrt(max(0, 1 - ca * ca))
            D[side + "UpLeg"] = (low - up).rotation_difference(knee - hip)
            D[side + "Leg"] = (end - low).rotation_difference(hip + to - knee)
            D[side + "Foot"] = D[side + "ToeBase"] = Quaternion()
        return D, hips

    def build_source(a):
        """Mixamo-named FBX with a known walk, plus the true world directions at every output frame."""
        from retarget_animation import export_motion
        s = bc.reset(); s.render.fps = 24
        tpose, _ = skeleton(0)
        j, tips = skeleton(a["arm_drop"])
        arm = bpy.data.objects.new("Armature", bpy.data.armatures.new("Armature")); s.collection.objects.link(arm)
        bc.select([arm]); bpy.ops.object.mode_set(mode="EDIT")
        for i, (n, (par, head)) in enumerate(j.items()):
            e = arm.data.edit_bones.new("mixamorig:" + n); e.head = head
            kid = next((c for c in j if j[c][0] == n and (j[c][1] - head).length > 1), None)
            e.tail = tips.get(n) or j[kid][1]; e.roll = math.radians(37 * i % 360 - 140)
            if par:
                e.parent = arm.data.edit_bones["mixamorig:" + par]
        bpy.ops.object.mode_set(mode="OBJECT")
        arm.scale, arm.rotation_euler = (0.01,) * 3, (0, 0, math.radians(a["yaw"]))
        rq = {n: arm.data.bones["mixamorig:" + n].matrix_local.to_quaternion() for n in j}
        frames = 24

        def full(u):
            D, hips = walk_pose(tpose, u)
            for sg, side in ((1, "Left"), (-1, "Right")):              # same world pose from a rest pose with lowered arms
                for k in ("Arm", "ForeArm", "Hand"):
                    D[side + k] = D[side + k] @ turn((0, 1, 0), -a["arm_drop"] * sg)
            return D, hips
        for f in range(frames + 1):
            D, hips = full(f / frames)
            for n, (par, head) in j.items():
                pb = arm.pose.bones["mixamorig:" + n]; pb.rotation_mode = "QUATERNION"
                q = rq[n].inverted() @ (D[par].inverted() if par else Quaternion()) @ D[n] @ rq[n]
                pb.rotation_quaternion = q; pb.keyframe_insert("rotation_quaternion", frame=f + 1)
                if not par:
                    pb.location = rq[n].inverted() @ (hips - head); pb.keyframe_insert("location", frame=f + 1)
        arm.animation_data.action.name = "mixamo.com"
        for fc in bc.fcurves(arm.animation_data.action):
            for k in fc.keyframe_points:
                k.interpolation = "LINEAR"
        truth, back = [], arm.rotation_euler.to_matrix().inverted()     # read from the evaluated source, undoing its facing
        pb = {n: arm.pose.bones["mixamorig:" + n] for n in j}
        for i in range(31):
            t = 1 + frames * i / 30
            s.frame_set(int(t), subframe=t % 1)
            w, row = back @ arm.matrix_world.to_3x3(), {}
            for n in [*ARMS, *LEGS]:
                kid = next(c for c in j if j[c][0] == n)
                row[n] = list((w @ (pb[kid].head - pb[n].head)).normalized())
            for n in TORSO:
                row[n] = list(pb[n].matrix.to_quaternion() @ rq[n].inverted() @ Vector((0, -1, 0)))
            truth.append(row)
        export_motion(arm, a["fbx"], 24)
        return truth

    def sources(a):
        from retarget_animation import auto_map
        maps = {k: auto_map(v, a["target"]) for k, v in a["names"].items()}
        bc.finish(a, maps=maps, truth={k: build_source(v) for k, v in a["walks"].items()})

    def read_dirs(a):
        """The same directions measured on the retargeted file, and the joints and mesh for other comparisons."""
        bc.finish(a, files={k: measure_dirs(v) for k, v in a["inputs"].items()})

    def measure_dirs(path):
        bc.open_blend(path); arm = bc.armature(); out = {}
        for act in bc.clips():
            bc.assign_action(arm, act); rows = []
            for f in range(int(act.frame_end) + 1):
                bpy.context.scene.frame_set(f); pb = arm.pose.bones; row = {}
                for n, t in {**ARMS, **LEGS}.items():
                    side = "Left" if t.startswith("Left") else "Right"
                    row[n] = list((pb[side + NEXT[t[len(side):]]].head - pb[t].head).normalized())
                for n, t in TORSO.items():
                    row[n] = list((pb[t].matrix.to_quaternion() @ pb[t].bone.matrix_local.to_quaternion().inverted()) @ Vector((0, -1, 0)))
                row["hips"], row["root"] = list(pb["Hips"].head), list(pb["Root"].head)
                rows.append(row)
            out[act["as_clip"]] = {"rows": rows, "props": {k: act[k] for k in act.keys() if k.startswith("as_")}, "end": act.frame_end, "slots": len(act.slots)}
        return {"clips": out, "fps": bpy.context.scene.render.fps}

    def mesh_points(arm):
        o = bc.meshes(0)[0].evaluated_get(bpy.context.evaluated_depsgraph_get())
        return [list(o.matrix_world @ v.co) for v in list(o.data.vertices)[::7]]

    def key_controls(a):
        """Animate the Rigify controls the way a person would: torso, one IK hand, one IK foot, one FK arm, the head."""
        bc.open_blend(a["input"]); s = bpy.context.scene; s.render.fps = 30
        ctrl = next(o for o in s.objects if "as_controls_for" in o); arm = bc.armature(); pb = ctrl.pose.bones
        bc.assign_action(ctrl, bpy.data.actions.new("Wave"))
        def key(name, frame, loc=None, rot=None, world=None):
            b = pb[name]
            if world:                                                  # an offset in metres along world axes
                b.location = b.bone.matrix_local.to_3x3().inverted() @ Vector(world) if b.bone.use_local_location else Vector(world)
                b.keyframe_insert("location", frame=frame)
            if rot:
                b.rotation_mode = "XYZ"; b.rotation_euler = [math.radians(x) for x in rot]; b.keyframe_insert("rotation_euler", frame=frame)
        for f, k in ((0, 0), (10, 1), (20, .5), (30, 0)):
            key("torso", f, world=(0.03 * k, 0, -0.05 * k), rot=(0, 0, 12 * k))
            key("hand_ik.L", f, world=(-0.20 * k, -0.22 * k, 0.18 * k))
            key("foot_ik.L", f, world=(0, -0.20 * k, 0.10 * k))
            key("head", f, rot=(0, 25 * k, 0))
            key("upper_arm_fk.R", f, rot=(30 * k, 0, 40 * k)); key("lower_arm_fk.R", f, rot=(-50 * k, 0, 0))
        pb["upper_arm_parent.R"]["IK_FK"] = 1.0
        frames, gaps = [], []
        for f in range(31):
            s.frame_set(f); frames.append(mesh_points(arm))
            gaps.append([(arm.pose.bones["LeftHand"].head - pb["hand_ik.L"].head).length, (arm.pose.bones["LeftFoot"].head - ctrl.pose.bones["ORG-foot.L"].head).length])
        bc.save_blend(a["out"]); bc.finish(a, frames=frames, gaps=gaps)

    def read_mesh(a):
        bc.open_blend(a["input"]); arm = bc.armature(); act = next(x for x in bc.clips() if x["as_clip"] == a["clip"]); bc.assign_action(arm, act); frames = []
        for f in range(int(act.frame_end) + 1):
            bpy.context.scene.frame_set(f); frames.append(mesh_points(arm))
        bc.finish(a, frames=frames, clips=[x["as_clip"] for x in bc.clips()], objects=[o.name for o in bpy.data.objects], texts=[t.name for t in bpy.data.texts],
                  constraints=[c.name for p in arm.pose.bones for c in p.constraints])

    def break_weights(a):
        """Ten vertices without weights, and one head vertex glued to a hand."""
        bc.open_blend(a["input"]); o = bc.meshes(0)[0]
        head = o.vertex_groups["Head"].index
        for v in list(o.data.vertices)[:10]:
            for g in list(v.groups):
                o.vertex_groups[g.group].remove([v.index])
        v = next(v for v in list(o.data.vertices)[10:] if any(g.group == head and g.weight > 0.9 for g in v.groups))
        for g in list(v.groups):
            o.vertex_groups[g.group].remove([v.index])
        o.vertex_groups["LeftHand"].add([v.index], 1.0, "REPLACE")
        bc.save_blend(a["out"]); bc.finish(a)

    if __name__ == "__main__":
        A = bc.script_args(["do"])
        {f.__name__: f for f in (sources, read_dirs, key_controls, read_mesh, break_weights)}[A["do"]](A)

else:                                                                  # ------------------------------ pytest side
    import hashlib
    import numpy as np, pytest
    from artstudio import config
    from artstudio.adapters import blender
    pytestmark = pytest.mark.blender
    WORK = config.WORKSPACE / "rigx" / "test"
    SELF = "../Tests/test_rigging_extras.py"
    HUMAN = ["Root", "Hips", "Spine", "Chest", "Neck", "Head"] + [s + b for s in ("Left", "Right") for b in ("Shoulder", "UpperArm", "LowerArm", "Hand", "UpperLeg", "LowerLeg", "Foot", "Toes")]

    def fixture(do, **args):
        return blender.run(SELF, {"do": do, **args}, log=WORK / f"{do}.log")

    def digest(path):
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()

    @pytest.fixture(scope="module")
    def reaper():
        """A Grim_Reaper built here from its blueprint, so the result never depends on what the cache or Output/ happens to hold."""
        WORK.mkdir(parents=True, exist_ok=True)
        src, step = config.TEMPLATES / "Characters/Grim_Reaper.json", {n: WORK / f"{n}.blend" for n in ("raw", "clean", "rig", "reaper")}
        blender.run("modeling/build_blueprint.py", {"blueprint": src, "out": step["raw"], "name": "Grim_Reaper"})
        blender.run("modeling/cleanup_mesh.py", {"input": step["raw"], "out": step["clean"], "name": "Grim_Reaper"})
        blender.run("rigging/auto_rig.py", {"input": step["clean"], "out": step["rig"], "type": "humanoid", "name": "Grim_Reaper", "blueprint": src, "max_influences": 4, "ik": True})
        blender.run("animation/generate_animation.py", {"input": step["rig"], "out": step["reaper"], "clips": ["Idle", "Walk"], "preset": "humanoid_polearm", "fps": 30, "root_motion": []})
        return step["reaper"]

    def angles(truth, rows):
        return {n: max(math.degrees(math.acos(max(-1, min(1, float(np.dot(a[n], b[n])))))) for a, b in zip(truth, rows)) for n in truth[0]}

    WALKS = {"T": {"arm_drop": 0, "yaw": 0}, "A": {"arm_drop": 48, "yaw": 90}}          # rest pose and facing of the source

    def both(names, sides):
        return [n.replace("{s}", s) for n in names for s in (sides if "{s}" in n else [""])]
    NAMES = {
        "unreal": both(["root", "pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "head", "clavicle{s}", "upperarm{s}", "upperarm_twist_01{s}", "lowerarm{s}", "hand{s}", "thigh{s}", "calf{s}", "foot{s}", "ball{s}"], ["_l", "_r"]),
        "rigify": both(["root", "torso", "hand_ik{s}"] + [p + b for p in ("DEF-", "ORG-") for b in ("spine", "spine.001", "spine.002", "spine.003", "spine.004", "spine.005", "spine.006", "shoulder{s}", "upper_arm{s}", "forearm{s}", "hand{s}",
                        "thigh{s}", "shin{s}", "foot{s}", "toe{s}")] + ["DEF-upper_arm{s}.001"], [".L", ".R"]),
        "quaternius": both(["Hips", "Abdomen", "Torso", "Neck", "Head", "Shoulder{s}", "UpperArm{s}", "LowerArm{s}", "Palm{s}", "UpperLeg{s}", "LowerLeg{s}", "Foot{s}"], [".L", ".R"]),
        "artstudio": HUMAN}

    @pytest.fixture(scope="module")
    def made(reaper):
        return fixture("sources", target=HUMAN, names=NAMES, walks={k: {**v, "fbx": WORK / f"walk_{k}.fbx"} for k, v in WALKS.items()})

    @pytest.fixture(scope="module")
    def walks(reaper, made):
        """Both sources retargeted, and the result read back."""
        before, out = digest(reaper), {}
        for k in WALKS:
            out[k] = blender.run("animation/retarget_animation.py", {"input": reaper, "source": WORK / f"walk_{k}.fbx", "out": WORK / f"walk_{k}.blend", "clips": {"mixamo.com": "Walk"}, "in_place": k == "T"}, log=WORK / f"retarget_{k}.log")
        assert digest(reaper) == before
        got = fixture("read_dirs", inputs={k: WORK / f"walk_{k}.blend" for k in WALKS})["files"]
        return {k: (made["truth"][k], out[k], got[k]) for k in WALKS}

    @pytest.mark.parametrize("rest", WALKS)
    def test_retarget_matches_source(walks, rest):
        truth, r, got = walks[rest]
        in_place, clip, walk = rest == "T", r["clips"][0], got["clips"]["Walk"]
        assert r["name_table"] == "mixamo" and not r["warnings"] and r["source_fps"] == 24
        assert (clip["frames"], clip["loop"], clip["root_motion"]) == (30, True, not in_place)
        assert got["fps"] == 30 and walk["end"] == 30 and walk["slots"] == 1 and len(walk["rows"]) == 31
        assert {"as_clip", "as_loop", "as_order", "as_events", "as_speed", "as_root_motion", "as_travel", "as_contacts"} <= set(walk["props"])
        err = angles(truth, walk["rows"])
        assert max(err.values()) < 1.0, err
        assert max(math.degrees(math.acos(np.dot(truth[0]["LeftUpLeg"], row["LeftUpLeg"]))) for row in truth) > 25      # real motion, not a frozen pose
        y, root = (np.array([row[k][1] for row in walk["rows"]]) for k in ("hips", "root"))
        travel = -1.10 * r["scale"]                                    # the source walks 1.10 m
        if in_place:
            assert np.ptp(y) < 0.03 and np.ptp(root) < 1e-4
        else:
            assert abs(root[-1] - travel) < 0.01
        assert clip["speed"] == pytest.approx(-travel, abs=0.02)
        assert clip["foot_slide"]["contact_steps"] > 15 and clip["foot_slide"]["max_mps"] < 0.12
        qa = blender.run("validation/validate_asset.py", {"input": WORK / f"walk_{rest}.blend", "clips": ["Walk"], "checks": ["rig", "animation"]})
        assert qa["verdict"] == "PASS", qa["issues"]

    def test_unmapped_bone_is_named(reaper, made):
        with pytest.raises(blender.ToolError, match="unmapped required bones: LeftLowerArm"):
            blender.run("animation/retarget_animation.py", {"input": reaper, "source": WORK / "walk_T.fbx", "out": WORK / "never.blend", "mapping": {"LeftLowerArm": None}})
        assert not (WORK / "never.blend").exists()

    def test_name_tables(made):
        maps = made["maps"]
        assert {k: v[1] for k, v in maps.items()} == {k: k for k in NAMES}
        assert (maps["unreal"][0]["Chest"], maps["unreal"][0]["RightLowerLeg"], maps["unreal"][0]["LeftUpperArm"]) == ("spine_03", "calf_r", "upperarm_l")
        assert (maps["rigify"][0]["Chest"], maps["rigify"][0]["LeftLowerArm"], maps["rigify"][0]["Head"]) == ("ORG-spine.003", "ORG-forearm.L", "ORG-spine.006")
        assert (maps["quaternius"][0]["Chest"], maps["quaternius"][0]["RightHand"]) == ("Torso", "Palm.R")
        for k, (m, _) in maps.items():
            assert len(m) >= (17 if k == "quaternius" else 21), (k, sorted(set(HUMAN) - set(m)))

    def test_rigify_controls_and_bake(reaper):
        ctrl, keyed, baked = (WORK / f"{n}.blend" for n in ("controls", "keyed", "baked"))
        before = digest(reaper)
        r = blender.run("rigging/rigify_control_rig.py", {"input": reaper, "out": ctrl})
        assert digest(reaper) == before
        assert r["rest_error_mm"] < 0.1 and r["rest_error_deg"] < 0.1
        assert {"root", "torso", "chest", "head", "hand_ik.L", "hand_fk.R", "foot_ik.L", "foot_heel_ik.R"} <= set(r["controls"])
        k = fixture("key_controls", input=ctrl, out=keyed)
        gaps = np.array(k["gaps"])
        assert gaps[:, 0].max() < 0.005 and gaps[:, 1].max() < 0.001   # limbs reach their IK controls
        b = blender.run("rigging/rigify_control_rig.py", {"mode": "bake", "input": keyed, "out": baked, "loop": ["Wave"], "secondary": False})
        assert b["bake_error_mm"] < 0.1
        m = fixture("read_mesh", input=baked, clip="Wave")
        posed, clean = np.array(k["frames"]), np.array(m["frames"])
        assert np.linalg.norm(posed - posed[0], axis=2).max() > 0.3    # it moved
        assert np.abs(posed - clean).max() < 1e-4                      # and the clean skeleton moves the same way
        assert not [o for o in m["objects"] if not o.startswith("Grim_Reaper") or o.endswith("_Controls")] and not m["texts"] and set(m["constraints"]) <= {"AS_IK"}
        qa = blender.run("validation/validate_asset.py", {"input": baked, "clips": ["Wave"], "checks": ["rig", "animation"]})
        assert "Wave" in qa["metrics"]["clips"] and not [i for i in qa["issues"] if i["data"].get("clip", "Wave") == "Wave" and (i["severity"] == "error" or "clip" in i["data"])], qa["issues"]

    def test_deformation(reaper):
        out = WORK / "deform"
        shutil.rmtree(out, ignore_errors=True)
        r = blender.run("validation/test_deformation.py", {"input": reaper, "out_dir": out, "size": 128, "poses": [f"{s}_{p}" for s in ("Left", "Right") for p in ("Hip_90", "Knee_130", "Elbow_120")]})
        assert r["verdict"] in ("PASS", "WARNING", "FAIL")
        assert len(r["files"]) == 6
        assert all(Path(f).stat().st_size > 5000 for f in r["files"].values()) and set(r["files"]) == set(r["poses"])
        for i in r["issues"]:
            assert {"code", "severity", "area", "owner", "message", "data"} == set(i)
        for word in ("Hip_90", "Knee_130", "Elbow_120"):               # a near-symmetric character must measure near-symmetric
            a, b = (r["poses"][f"{s}_{word}"]["part_volume_loss"] for s in ("Left", "Right"))
            assert abs(a - b) < 0.05, (word, a, b)
        fixture("break_weights", input=reaper, out=WORK / "broken.blend")
        bad = blender.run("validation/test_deformation.py", {"input": WORK / "broken.blend"})
        errors = {i["code"] for i in bad["issues"] if i["severity"] == "error"}
        assert bad["verdict"] == "FAIL" and {"DEFORM_UNWEIGHTED", "DEFORM_STRETCH"} <= errors, errors
        assert {"LeftLowerArm", "RightLowerLeg", "LeftUpperArm", "RightUpperLeg", "Spine", "Head"} <= {p["joint"] for p in bad["poses"].values()}
