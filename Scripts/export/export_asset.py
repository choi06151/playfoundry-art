"""Export FBX and GLB for game engines, then re-import each file and compare it with the source.

blender -b --factory-startup --python Scripts/export/export_asset.py -- --input a.blend --out_dir Models --name Sword --formats '["FBX","GLB"]'
"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import bpy
import bl_common as bc


def export_fbx(path, animated):
    bpy.ops.export_scene.fbx(filepath=str(path), use_selection=True, object_types={"ARMATURE", "MESH"}, axis_forward="-Z", axis_up="Y",
                             apply_scale_options="FBX_SCALE_ALL", mesh_smooth_type="FACE", use_mesh_modifiers=False, add_leaf_bones=False,
                             use_armature_deform_only=False, bake_anim=animated, bake_anim_use_all_actions=animated, bake_anim_use_nla_strips=False,
                             bake_anim_force_startend_keying=True, bake_anim_simplify_factor=0.0, path_mode="COPY", embed_textures=True)


def export_glb(path, animated):
    bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True, export_yup=True, export_apply=False, export_animations=animated,
                              export_animation_mode="ACTIONS", export_def_bones=False, export_skins=True, export_frame_range=False,
                              export_force_sampling=True, export_optimize_animation_size=False)


def main():
    args = bc.script_args(["input", "out_dir", "name"], {"formats": ["FBX", "GLB"], "static_split": False, "clip_dir": None})
    bc.open_blend(args["input"])
    objs, arm = bc.meshes(None), bc.armature()
    for o in objs:
        o.hide_render = False
    acts = bc.clips() if arm else []
    if arm:
        for a in [a for a in bpy.data.actions if "as_clip" not in a]:
            bpy.data.actions.remove(a)
        for pb in arm.pose.bones:                       # controls must not leak into the export
            for c in list(pb.constraints):
                pb.constraints.remove(c)
        for d in list(arm.animation_data.drivers) if arm.animation_data else []:
            arm.animation_data.drivers.remove(d)
        bc.select([arm]); bpy.ops.object.mode_set(mode="EDIT")
        for b in [b for b in arm.data.edit_bones if b.name.startswith(("CTRL_", "POLE_"))]:
            arm.data.edit_bones.remove(b)
        bpy.ops.object.mode_set(mode="OBJECT")
    out = Path(args["out_dir"]); out.mkdir(parents=True, exist_ok=True)
    expected = {"objects": len(objs), "triangles": sum(map(bc.tri_count, objs)), "bones": len(arm.data.bones) if arm else 0,
                "clips": sorted(a["as_clip"] for a in acts), "size": [round(float(b - a), 3) for a, b in zip(*bc.world_bounds(bc.meshes(0)))]}
    writers, files, want = {"FBX": (export_fbx, "fbx"), "GLB": (export_glb, "glb")}, [], {}
    groups = {args["name"]: objs + ([arm] if arm else [])}
    if args["static_split"]:                            # one file per module, LODs included
        groups = {o.name: [o] + [c for c in objs if c.name.startswith(o.name + "_LOD")] for o in bc.meshes(0)}
    for fmt in args["formats"]:
        if fmt not in writers:
            continue
        fn, ext = writers[fmt]
        for name, members in groups.items():
            saved = {m: m.matrix_world.copy() for m in members}
            if args["static_split"]:
                for m in members:
                    m.matrix_world.translation = (0, 0, 0)
            bpy.context.view_layer.update()
            bc.select(members, arm if arm else members[0])
            path = out / f"{name}.{ext}"
            base = [m for m in members if m.type == "MESH" and "_LOD" not in m.name]
            want[path.name] = {"objects": sum(m.type == "MESH" for m in members), "triangles": sum(bc.tri_count(m) for m in members if m.type == "MESH"),
                               "size": [round(float(b - a), 3) for a, b in zip(*bc.world_bounds(base))]}
            fn(path, bool(acts)); files.append(str(path))
            for m, w in saved.items():
                m.matrix_world = w
    clip_files = []
    if args["clip_dir"] and acts:                        # skeleton-only file per clip: Asset@Clip.fbx
        everything = [(a, a.name) for a in acts]
        for a in acts:
            folder = Path(args["clip_dir"]) / a["as_clip"]; folder.mkdir(parents=True, exist_ok=True)
            bc.assign_action(arm, a)
            bpy.context.scene.frame_start, bpy.context.scene.frame_end = 0, int(a.frame_end)
            bc.select([arm], arm)
            path = folder / f"{args['name']}@{a['as_clip']}.fbx"
            bpy.ops.export_scene.fbx(filepath=str(path), use_selection=True, object_types={"ARMATURE"}, axis_forward="-Z", axis_up="Y", apply_scale_options="FBX_SCALE_ALL",
                                     add_leaf_bones=False, bake_anim=True, bake_anim_use_all_actions=False, bake_anim_use_nla_strips=False, bake_anim_simplify_factor=0.0)
            clip_files.append(str(path))
    checks = []
    for f in files:
        bc.reset(); bc.import_model(f)
        ob = [o for o in bpy.context.scene.objects if o.type == "MESH" and len(o.data.polygons) and "Icosphere" not in o.name]
        ar = next((o for o in bpy.context.scene.objects if o.type == "ARMATURE"), None)
        got = {"file": Path(f).name, "bytes": Path(f).stat().st_size, "objects": len(ob), "triangles": sum(map(bc.tri_count, ob)),
               "bones": len(ar.data.bones) if ar else 0, "actions": sorted(a.name for a in bpy.data.actions)}
        if ar:
            ar.data.pose_position = "REST"; bpy.context.view_layer.update()
        base = [o for o in ob if "_LOD" not in o.name] or ob
        got["size"] = [round(float(b - a), 3) for a, b in zip(*bc.world_bounds(base, bpy.context.evaluated_depsgraph_get()))]
        problems, exp = [], want[got["file"]]
        for k in ("objects", "triangles"):
            if got[k] != exp[k]:
                problems.append(f"{k}: {got[k]} != {exp[k]}")
        if any(abs(a - b) > 0.02 * max(exp["size"]) for a, b in zip(got["size"], exp["size"])):
            problems.append(f"size: {got['size']} != {exp['size']}")
        if not args["static_split"]:
            if arm and got["bones"] != expected["bones"]:
                problems.append(f"bones: {got['bones']} != {expected['bones']}")
            lost = [c for c in expected["clips"] if not any(c in a for a in got["actions"])]
            if lost:
                problems.append(f"clips lost: {lost}")
        got["problems"] = problems; checks.append(got)
    bc.finish(args, files=files, clip_files=clip_files, expected=expected, roundtrip=checks, verdict="FAIL" if any(c["problems"] for c in checks) else "PASS")


if __name__ == "__main__":
    main()
