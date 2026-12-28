"""Create an armature from Templates/Rigs/<type>.json and skin the mesh.

Blueprint meshes are skinned per part: every part lists the bones allowed to move it. Other meshes use Blender's
bone-heat weights, with a distance fallback. IK/FK: control bones get IK constraints driven by armature["ik_fk"]
(0 = FK, the baked clips; 1 = IK, for hand editing). Controls are not exported.

blender -b --factory-startup --python Scripts/rigging/auto_rig.py -- --input a.blend --out b.blend --type humanoid
"""
import copy, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import bpy
from mathutils import Vector
from mathutils.geometry import intersect_point_line
import bl_common as bc, shapes


def load_rig(rig_type, blueprint=None, scale=1.0):
    rig = json.loads((bc.ROOT / "Templates" / "Rigs" / f"{rig_type}.json").read_text(encoding="utf-8"))
    blueprint = blueprint or {}
    over = blueprint.get("rig_overrides", {})
    bones = []
    for b in rig["bones"] + blueprint.get("extra_bones", []):
        b = {**b, **over.get(b["name"], {})}
        bones.append(b)
        if b.get("mirror"):
            m = copy.deepcopy(b)
            m["name"], m["parent"] = shapes.flip_name(b["name"]), shapes.flip_name(b["parent"])
            for k in ("head", "tail"):
                m[k][0] = -m[k][0]
            bones.append(m)
    names = {b["name"] for b in bones}
    ordered, done = [], set()
    while bones:                                    # parents first
        ready = [b for b in bones if b["parent"] in done or b["parent"] is None]
        if not ready:
            raise SystemExit(f"bones with a missing parent: {[b['name'] for b in bones]}")
        ordered += ready; done |= {b["name"] for b in ready}
        bones = [b for b in bones if b["name"] not in done]
    for b in ordered:
        b["head"], b["tail"] = ([x * scale for x in b[k]] for k in ("head", "tail"))
    rig["bones"], rig["scale"] = ordered, scale
    for key in ("weapon", "limbs", "joint_limits"):
        if key in blueprint.get("rig_config", {}):
            rig[key] = blueprint["rig_config"][key]
    if "weapon" in rig and "weapon_grip2" in blueprint:
        rig["weapon"]["grip2"] = blueprint["weapon_grip2"] * scale
    return rig


def make_armature(rig, name):
    arm = bpy.data.objects.new(f"{name}_Rig", bpy.data.armatures.new(f"{name}_Rig"))
    bpy.context.collection.objects.link(arm)
    bc.select([arm]); bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones
    for b in rig["bones"]:
        e = eb.new(b["name"]); e.head, e.tail = b["head"], b["tail"]
        e.roll = 0
        if b["parent"]:
            e.parent = eb[b["parent"]]
            e.use_connect = (e.parent.tail - e.head).length < 1e-5
        e.use_deform = b.get("deform", True)
    bpy.ops.object.mode_set(mode="OBJECT")
    arm["as_rig"] = json.dumps(rig)
    return arm


def segment_distance(p, a, b):
    q, t = intersect_point_line(p, a, b)
    return (p - (a if t <= 0 else b if t >= 1 else q)).length


def distance_weights(p, bones, segs, power, limit):
    ds = {b: max(segment_distance(p, *segs[b]), 1e-4) for b in bones}
    near = min(ds.values())
    w = {b: (near / d) ** power for b, d in ds.items()}
    top = sorted(w.items(), key=lambda x: -x[1])[:limit]
    top = [(b, x) for b, x in top if x > 0.02]
    s = sum(x for _, x in top)
    return [(b, x / s) for b, x in top]


def skin(obj, arm, rig, limit):
    segs = {b.name: (b.head_local.copy(), b.tail_local.copy()) for b in arm.data.bones}
    deform = [b.name for b in arm.data.bones if b.use_deform]
    obj.vertex_groups.clear()
    parts = json.loads(obj.get("as_parts", "null") or "null")
    method = "parts"
    if parts and "as_part" in obj.data.attributes:
        ids = obj.data.attributes["as_part"].data
        for p in parts:
            unknown = set(p["bones"]) - set(segs)
            if unknown:
                raise SystemExit(f"part {p['name']}: unknown bones {sorted(unknown)}")
        weights = [distance_weights(v.co, parts[ids[v.index].value]["bones"] or deform, segs, parts[ids[v.index].value]["falloff"], limit) for v in obj.data.vertices]
    else:
        method = "distance"
        if not rig.get("rigid"):
            bc.select([obj, arm], arm)
            bpy.ops.object.parent_set(type="ARMATURE_AUTO")
            missing = [v for v in obj.data.vertices if sum(g.weight for g in v.groups) < 1e-4]
            method = "bone_heat" if len(missing) < len(obj.data.vertices) * 0.5 else "distance"
            if method == "bone_heat":
                names = {g.index: g.name for g in obj.vertex_groups}
                for v in missing:
                    for b, w in distance_weights(v.co, deform, segs, 4, limit):
                        (obj.vertex_groups.get(b) or obj.vertex_groups.new(name=b)).add([v.index], w, "REPLACE")
        if method == "distance":
            obj.vertex_groups.clear()
            weights = [distance_weights(v.co, deform, segs, 40 if rig.get("rigid") else 4, 1 if rig.get("rigid") else limit) for v in obj.data.vertices]
    if method != "bone_heat":
        for i, ws in enumerate(weights):
            for b, w in ws:
                (obj.vertex_groups.get(b) or obj.vertex_groups.new(name=b)).add([i], w, "REPLACE")
    obj.modifiers.clear()
    obj.parent = arm
    obj.matrix_parent_inverse = arm.matrix_world.inverted()
    mod = obj.modifiers.new("Armature", "ARMATURE"); mod.object = arm
    return method


def normalize(obj, limit=4):
    """Drop tiny and excess influences, then make each vertex sum to 1."""
    changed = 0
    names = {g.index: g for g in obj.vertex_groups}
    for v in obj.data.vertices:
        ws = sorted(((g.group, g.weight) for g in v.groups), key=lambda x: -x[1])
        keep = [w for w in ws[:limit] if w[1] > 0.005]
        total = sum(w for _, w in keep)
        if total <= 0 or (len(keep) == len(ws) and abs(total - 1) < 1e-5):
            continue
        changed += 1
        for g, _ in ws[len(keep):]:
            names[g].remove([v.index])
        for g, w in keep:
            names[g].add([v.index], w / total, "REPLACE")
    return changed


def add_ik(arm, rig):
    arm["ik_fk"] = 0.0
    arm.id_properties_ui("ik_fk").update(min=0.0, max=1.0, description="0 = FK (baked clips), 1 = IK controls")
    bc.select([arm]); bpy.ops.object.mode_set(mode="EDIT")
    eb, made = arm.data.edit_bones, []
    for limb in rig["limbs"]:
        end, up, low = eb[limb["end"]], eb[limb["upper"]], eb[limb["lower"]]
        length = up.length + low.length
        c = eb.new(f"CTRL_{limb['name']}"); c.head = end.head; c.tail = end.head + Vector((0, 0, length * 0.2))
        c.parent, c.use_deform = eb["Root"], False
        p = eb.new(f"POLE_{limb['name']}"); p.head = low.head + Vector(limb["pole"]).normalized() * length * 0.6
        p.tail = p.head + Vector((0, 0, length * 0.1)); p.parent, p.use_deform = eb["Root"], False
        made.append(limb)
    bpy.ops.object.mode_set(mode="OBJECT")
    for limb in made:
        pb = arm.pose.bones[limb["lower"]]
        k = pb.constraints.new("IK"); k.name = "AS_IK"
        k.target, k.subtarget, k.chain_count = arm, f"CTRL_{limb['name']}", 2
        k.pole_target, k.pole_subtarget = arm, f"POLE_{limb['name']}"
        k.pole_angle = pole_angle(arm, limb)
        d = k.driver_add("influence").driver
        d.type = "AVERAGE"; v = d.variables.new(); v.targets[0].id, v.targets[0].data_path = arm, '["ik_fk"]'
        pb.lock_ik_y = True
    coll = arm.data.collections.new("Controls")
    for b in arm.data.bones:
        if b.name.startswith(("CTRL_", "POLE_")):
            coll.assign(b)
    return len(made)


def pole_angle(arm, limb):
    """Angle that keeps the rest pose unchanged when IK turns on (standard signed-angle construction)."""
    up, low = arm.data.bones[limb["upper"]], arm.data.bones[limb["lower"]]
    pole = arm.data.bones[f"POLE_{limb['name']}"].head_local
    axis = low.tail_local - up.head_local
    normal = axis.cross(pole - up.head_local)
    proj = normal.cross(up.tail_local - up.head_local)
    x = up.matrix_local.to_3x3().col[0]
    angle = x.angle(proj)
    return -angle if x.cross(proj).angle(up.tail_local - up.head_local) < 1 else angle


def main():
    args = bc.script_args(["input", "out", "type"], {"max_influences": 4, "ik": True, "blueprint": None})
    bc.open_blend(args["input"])
    objs = bc.meshes(0)
    old = bc.armature()
    if old:
        for o in objs:
            o.modifiers.clear(); o.parent = None
        bpy.data.objects.remove(old)
    blueprint = None
    if args["blueprint"]:
        p = Path(args["blueprint"])
        blueprint = json.loads((p if p.is_absolute() else bc.ROOT / p).read_text(encoding="utf-8"))
        scale = objs[0].get("as_scale", 1.0)
    else:
        template = json.loads((bc.ROOT / "Templates" / "Rigs" / f"{args['type']}.json").read_text(encoding="utf-8"))
        lo, hi = bc.world_bounds(objs)
        scale = float(hi[2]) / template["height"]
    rig = load_rig(args["type"], blueprint, scale)
    arm = make_armature(rig, args.get("name") or objs[0].name)
    methods = {}
    for o in objs:
        methods[o.name] = skin(o, arm, rig, args["max_influences"])
        normalize(o, args["max_influences"])
    iks = add_ik(arm, rig) if args["ik"] and rig["limbs"] else 0
    bc.save_blend(args["out"])
    bc.finish(args, bones=len([b for b in arm.data.bones if b.use_deform]), ik_chains=iks, weights=methods, scale=scale, unity_humanoid=rig["unity_humanoid"])


if __name__ == "__main__":
    main()
