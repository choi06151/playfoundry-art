"""Build a mesh from a blueprint JSON (weapons, props, characters, creatures).

Standalone: blender -b --factory-startup --python Scripts/modeling/build_blueprint.py -- \
    --blueprint Templates/Weapons/Stylized_Sword.json --out sword.blend
"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import bpy, bmesh
from mathutils import Vector
import bl_common as bc, shapes


def make_materials(blueprint):
    mats = {}
    for i, (name, m) in enumerate(blueprint["materials"].items()):
        mat = bpy.data.materials.new(name)
        bsdf = next((n for n in (mat.node_tree.nodes if mat.node_tree else []) if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            nt = mat.node_tree
            bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
            out = nt.nodes.new("ShaderNodeOutputMaterial")
            nt.links.new(bsdf.outputs[0], out.inputs[0])
        color = bc.srgb(m["color"])
        bsdf.inputs["Base Color"].default_value = color
        bsdf.inputs["Roughness"].default_value = m.get("roughness", 0.8)
        bsdf.inputs["Metallic"].default_value = m.get("metallic", 0.0)
        if m.get("emission"):
            bsdf.inputs["Emission Color"].default_value = color
            bsdf.inputs["Emission Strength"].default_value = m["emission"]
        mat.diffuse_color = color
        mats[name] = (i, mat)
    return mats


def expand(blueprint):
    """Yield (part, verts, faces, t, bones), adding the mirrored copy for mirror parts."""
    for part in blueprint["parts"]:
        verts, faces, t = shapes.build(part)
        bones = part.get("bones", [])
        yield part, verts, faces, t, bones
        if part.get("mirror"):
            mv, mf = shapes.mirrored(verts, faces)
            yield part, mv, mf, t, [shapes.flip_name(b) for b in bones]


def build(blueprint, name):
    mats = make_materials(blueprint)
    mesh, bm = bpy.data.meshes.new(name), bmesh.new()
    shade = bm.verts.layers.float.new("as_shade")
    part_v = bm.verts.layers.int.new("as_part")
    mat_f = bm.faces.layers.int.new("as_mat")
    part_bones = []
    for index, (part, verts, faces, t, bones) in enumerate(expand(blueprint)):
        part_bones.append({"name": part.get("name", part["type"]), "bones": bones, "falloff": part.get("falloff", 4)})
        if part["material"] not in mats:
            raise SystemExit(f"part {part.get('name')}: unknown material {part['material']}")
        slot = mats[part["material"]][0]
        lo, hi = part.get("shade", [1.0, 1.0])
        bv = [bm.verts.new(v) for v in verts]
        for v, tt in zip(bv, t):
            v[shade], v[part_v] = lo + (hi - lo) * tt, index
        made = []
        for f in faces:
            try:
                face = bm.faces.new([bv[i] for i in f])
            except ValueError:
                continue
            face.material_index, face[mat_f], face.smooth = slot, slot, part.get("smooth", False)
            made.append(face)
        # Winding check per closed part: a negative signed volume means inside-out.
        vol = sum(f.calc_center_median().dot(f.normal) * f.calc_area() for f in made if (f.normal_update() or True))
        centre = sum((v.co for v in bv), Vector()) / len(bv)
        vol -= sum(centre.dot(f.normal) * f.calc_area() for f in made)
        if vol < 0 and not part.get("thickness"):
            for f in made:
                f.normal_flip()
        for v in bv:
            if not v.link_faces:
                bm.verts.remove(v)
    bm.to_mesh(mesh); bm.free()
    for _, mat in mats.values():
        mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj["as_parts"], obj["as_materials"] = json.dumps(part_bones), json.dumps(blueprint["materials"])
    return obj


def main():
    args = bc.script_args(["blueprint", "out"])
    path = Path(args["blueprint"])
    blueprint = json.loads((path if path.is_absolute() else bc.ROOT / path).read_text(encoding="utf-8"))
    bc.reset()
    obj = build(blueprint, args.get("name") or path.stem)
    height = args.get("height")
    if height:
        lo, hi = bc.world_bounds([obj])
        ref = blueprint.get("height") or float(hi[2] - lo[2])
        s = height / ref
        for v in obj.data.vertices:
            v.co *= s
        obj["as_scale"] = s
    bc.save_blend(args["out"])
    lo, hi = bc.world_bounds([obj])
    bc.finish(args, triangles=bc.tri_count(obj), vertices=len(obj.data.vertices), parts=len(json.loads(obj["as_parts"])),
              bounds=[list(map(float, lo)), list(map(float, hi))])


if __name__ == "__main__":
    main()
