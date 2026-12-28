"""Blender-backed checks: injected defects must be found, repaired where a rule exists, and tools must work on foreign files."""
import json
from pathlib import Path
import numpy as np
import pytest
from PIL import Image
from artstudio import api, config
from artstudio.adapters import blender

pytestmark = pytest.mark.blender
HELPER = '''import sys
from pathlib import Path
sys.path.insert(0, r"{lib}")
import bpy, bmesh
import bl_common as bc
args = bc.script_args([], {{}})
{body}
bc.finish(args)
'''


def bl(tmp_path, body, **args):
    f = tmp_path / "helper.py"; f.write_text(HELPER.format(lib=config.SCRIPTS / "lib", body=body), encoding="utf-8")
    return blender.run(str(f), args)


@pytest.fixture(scope="module")
def sword(tmp_path_factory):
    d = tmp_path_factory.mktemp("sword")
    blender.run("modeling/build_blueprint.py", {"blueprint": config.TEMPLATES / "Weapons/Stylized_Sword.json", "out": d / "raw.blend", "name": "Sword"})
    blender.run("modeling/cleanup_mesh.py", {"input": d / "raw.blend", "out": d / "sword.blend", "name": "Sword"})
    return d / "sword.blend"


def test_mesh_defects_are_found_and_cleaned(sword, tmp_path):
    bad = tmp_path / "bad.blend"
    bl(tmp_path, '''bc.open_blend(args["src"]); o = bc.meshes(0)[0]
bm = bmesh.new(); bm.from_mesh(o.data)
bm.verts.new((0, 0, 3))
f = list(bm.faces)[0]; f.normal_flip()
e = next(e for e in bm.edges if len(e.link_faces) == 2); v = bm.verts.new((1, 1, 1)); bm.faces.new((e.verts[0], e.verts[1], v))
a, b, c = (bm.verts.new((2, 2, z)) for z in (0, 1, 2)); bm.faces.new((a, b, c))
bm.to_mesh(o.data); bm.free(); bc.save_blend(args["out"])''', src=str(sword), out=str(bad))
    codes = {i["code"] for i in api.validate(bad)["issues"]}
    assert {"MESH_LOOSE", "MESH_NORMALS", "MESH_NONMANIFOLD", "MESH_DEGENERATE"} <= codes
    blender.run("modeling/cleanup_mesh.py", {"input": bad, "out": tmp_path / "fixed.blend", "name": "Sword", "aggressive": True})
    left = {i["code"] for i in api.validate(tmp_path / "fixed.blend")["issues"] if i["severity"] == "error"}
    assert not left & {"MESH_LOOSE", "MESH_NORMALS", "MESH_NONMANIFOLD", "MESH_DEGENERATE"}


@pytest.mark.parametrize("mode", ["decimate", "quad"])
def test_retopology_hits_the_budget_and_keeps_the_surface(tmp_path, mode):
    bl(tmp_path, '''bc.reset(); bpy.ops.mesh.primitive_monkey_add(); o = bpy.context.object
m = o.modifiers.new("s", "SUBSURF"); m.levels = 3; bpy.ops.object.modifier_apply(modifier="s"); bc.save_blend(args["out"])''', out=str(tmp_path / "dense.blend"))
    r = blender.run("modeling/retopology.py", {"input": tmp_path / "dense.blend", "out": tmp_path / "low.blend", "triangles": 3000, "mode": mode})
    assert r["triangles_before"] > 50000 and 1500 < r["triangles"] <= 3000 and r["verdict"] == "PASS", r


def test_foreign_model_can_be_rigged_animated_and_pixelized(tmp_path):
    """A plain humanoid-shaped mesh from another tool: no blueprint, no studio metadata."""
    bl(tmp_path, '''bc.reset(); s = bpy.context.scene
m = bpy.data.objects.new("body", bpy.data.meshes.new("body")); s.collection.objects.link(m)
import mathutils
bm = bmesh.new()
def box(c, d):
    r = bmesh.ops.create_cube(bm, size=1)["verts"]; bmesh.ops.scale(bm, vec=d, verts=r); bmesh.ops.translate(bm, vec=c, verts=r)
box((0,0,1.2),(.4,.25,.6)); box((0,0,1.68),(.22,.24,.26))
for x in (-1,1): box((x*.1,0,.45),(.16,.18,.9)); box((x*.5,0,1.43),(.62,.12,.12))
bm.to_mesh(m.data); bm.free()
r = m.modifiers.new("r","REMESH"); r.mode, r.voxel_size = "VOXEL", .035
bc.select([m]); bpy.ops.object.modifier_apply(modifier="r")
bpy.ops.export_scene.gltf(filepath=args["out"], export_format="GLB")''', out=str(tmp_path / "body.glb"))
    api.rig(tmp_path / "body.glb", tmp_path / "rigged.blend")
    r = api.animate(tmp_path / "rigged.blend", tmp_path / "anim.blend", ["Walk"])
    assert [c["clip"] for c in r["clips"]] == ["Walk"]
    qa = api.validate(tmp_path / "anim.blend", clips=["Walk"])
    assert not [i for i in qa["issues"] if i["severity"] == "error" and i["area"] in ("rig", "animation")], qa["issues"]
    px = api.pixelize(tmp_path / "anim.blend", tmp_path / "px", directions=4, frames=4)
    assert px["frames"] == 16 and px["qa"]["verdict"] != "FAIL", px["qa"]["issues"]


def test_glow_keeps_the_ratio_between_materials(sword, tmp_path):
    """One emission map and one strength serve every material, so the map carries each material's share."""
    r = blender.run("materials/bake_textures.py", {"input": sword, "out": tmp_path / "t.blend", "textures": tmp_path, "size": 256, "name": "G"})
    px = np.asarray(Image.open(r["textures"]["emission"]).convert("RGB")).reshape(-1, 3).astype(int)
    seen = lambda rgb: (abs(px - rgb).max(1) <= 3).sum()
    assert r["emission_strength"] == 0.3
    assert seen((0x6F, 0xE6, 0xF2)) > 5             # gem_table, 0.3 of 0.3
    linear = lambda v: ((v / 255 + 0.055) / 1.055) ** 2.4 if v > 10 else v / 255 / 12.92
    dim = [round(255 * (1.055 * (linear(v) * 0.08 / 0.3) ** (1 / 2.4) - 0.055)) for v in (0x1F, 0x93, 0xB8)]
    assert seen(dim) > 5 and not seen((0x1F, 0x93, 0xB8))                       # gem, 0.08 of 0.3
