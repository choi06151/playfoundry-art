"""Unwrap, then bake every material into one atlas: base colour (with painted gradient and AO), metallic-roughness, emission.

blender -b --factory-startup --python Scripts/materials/bake_textures.py -- --input a.blend --out b.blend --textures Textures --name Sword --size 1024
glTF channel packing for the ORM map: G = roughness, B = metallic.
"""
import json, math, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import bpy
import bl_common as bc


def unwrap(objs, size, angle=60, margin_px=4):
    bc.select(objs)
    for o in objs:
        while o.data.uv_layers:
            o.data.uv_layers.remove(o.data.uv_layers[0])
        o.data.uv_layers.new(name="UVMap")
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(angle), island_margin=0, correct_aspect=True, scale_to_bounds=False)
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale()
    bpy.ops.uv.pack_islands(rotate=True, margin_method="FRACTION", margin=margin_px / size, shape_method="CONCAVE")
    bpy.ops.object.mode_set(mode="OBJECT")


def bake_nodes(mat, spec, mode, ao, gradient, glow=1.0):
    """Rebuild mat as an emission shader holding the value to bake."""
    nt = mat.node_tree; nt.nodes.clear()
    N, L = nt.nodes.new, nt.links.new
    out, em = N("ShaderNodeOutputMaterial"), N("ShaderNodeEmission")
    L(em.outputs[0], out.inputs[0])
    if mode == "orm":
        em.inputs[0].default_value = (1.0, spec.get("roughness", 0.8), spec.get("metallic", 0.0), 1)
        return
    if mode == "emission":
        c = bc.srgb(spec["color"]); k = spec.get("emission", 0) / glow         # the atlas material multiplies the map by the strongest value
        em.inputs[0].default_value = (c[0] * k, c[1] * k, c[2] * k, 1)
        return
    tex = spec.get("_image")
    if tex:
        node = N("ShaderNodeTexImage"); node.image = tex; colour = node.outputs[0]
        uv = N("ShaderNodeUVMap"); uv.uv_map = spec["_uv"]; L(uv.outputs[0], node.inputs[0])
    else:
        node = N("ShaderNodeRGB"); node.outputs[0].default_value = bc.srgb(spec["color"]); colour = node.outputs[0]
    shade = N("ShaderNodeAttribute"); shade.attribute_name = "as_shade"
    fac = shade.outputs["Fac"]
    if not gradient:
        one = N("ShaderNodeValue"); one.outputs[0].default_value = 1.0; fac = one.outputs[0]
    if ao and not spec.get("emission"):
        a = N("ShaderNodeAmbientOcclusion"); a.samples = 8; a.inputs["Distance"].default_value = ao["distance"]
        mr = N("ShaderNodeMapRange"); L(a.outputs["AO"], mr.inputs["Value"])
        mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = 1 - ao["strength"], 1.0
        mul = N("ShaderNodeMath"); mul.operation = "MULTIPLY"; L(fac, mul.inputs[0]); L(mr.outputs[0], mul.inputs[1]); fac = mul.outputs[0]
    vm = N("ShaderNodeVectorMath"); vm.operation = "SCALE"
    L(colour, vm.inputs[0]); L(fac, vm.inputs["Scale"]); L(vm.outputs[0], em.inputs[0])


def main():
    args = bc.script_args(["input", "out", "textures", "name"], {"size": 1024, "samples": 12, "ao": 0.45, "gradient": True, "unwrap": True, "margin_px": 4, "uv_angle": 60})
    bc.open_blend(args["input"])
    objs = bc.meshes(0)
    size, name = int(args["size"]), args["name"]
    folder = Path(args["textures"]); folder.mkdir(parents=True, exist_ok=True)
    specs = json.loads(objs[0].get("as_materials", "null") or "null")
    mats = [m for m in {s.material for o in objs for s in o.material_slots} if m]
    if specs is None:                                    # imported model: read its shaders
        specs = {}
        for m in mats:
            b = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            col = list(b.inputs["Base Color"].default_value)[:3] if b else [0.6] * 3
            hexv = "#" + "".join(f"{round(max(0, min(1, (12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055))) * 255):02x}" for c in col)
            specs[m.name] = {"color": hexv, "roughness": b.inputs["Roughness"].default_value if b else 0.8,
                             "metallic": b.inputs["Metallic"].default_value if b else 0.0}
            link = b.inputs["Base Color"].links if b else ()
            if link and link[0].from_node.type == "TEX_IMAGE":
                specs[m.name].update(_image=link[0].from_node.image, _uv="as_source_uv")
        for o in objs:
            if "as_shade" not in o.data.attributes:
                a = o.data.attributes.new("as_shade", "FLOAT", "POINT"); a.data.foreach_set("value", [1.0] * len(o.data.vertices))
            if "as_mat" not in o.data.attributes:
                a = o.data.attributes.new("as_mat", "INT", "FACE")
                order = {m: i for i, m in enumerate(specs)}
                a.data.foreach_set("value", [order.get(o.material_slots[p.material_index].material.name, 0) if o.material_slots else 0 for p in o.data.polygons])
    has_image = any("_image" in s for s in specs.values())
    if args["unwrap"] and not has_image:
        unwrap(objs, size, args["uv_angle"], args["margin_px"])
    elif has_image:
        for o in objs:
            o.data.uv_layers.active.name = "as_source_uv"
            src = o.data.uv_layers.active; new = o.data.uv_layers.new(name="UVMap", do_init=True)
            o.data.uv_layers.active = new; new.active_render = True

    scene = bpy.context.scene
    bc.set_engine("CYCLES")
    scene.cycles.device, scene.cycles.samples, scene.cycles.use_denoising = "CPU", args["samples"], False
    scene.render.bake.margin = max(args["margin_px"], 2)
    scene.view_settings.view_transform = "Standard"
    lo, hi = bc.world_bounds(objs)
    ao = {"distance": float(max(hi - lo)) * 0.12, "strength": args["ao"]} if args["ao"] else None
    passes = ["basecolor", "orm"] + (["emission"] if any(s.get("emission") for s in specs.values()) else [])
    strength = max((s.get("emission", 0) for s in specs.values()), default=0)
    images = {}
    for mode in passes:
        img = bpy.data.images.new(f"{name}_{mode}", size, size, alpha=False)
        img.colorspace_settings.name = "Non-Color" if mode == "orm" else "sRGB"
        for m in mats:
            bake_nodes(m, specs[m.name], mode, ao, args["gradient"], strength or 1.0)
            node = m.node_tree.nodes.new("ShaderNodeTexImage"); node.image = img
            m.node_tree.nodes.active = node
        bc.select(objs)
        scene.cycles.samples = args["samples"] if mode == "basecolor" else 1
        bpy.ops.object.bake(type="EMIT", use_clear=True)
        img.filepath_raw, img.file_format = str(folder / f"{name}_{mode}.png"), "PNG"
        img.save(); images[mode] = img

    atlas = bpy.data.materials.new(f"M_{name}")
    nt = atlas.node_tree; nt.nodes.clear()
    N, L = nt.nodes.new, nt.links.new
    bsdf, out = N("ShaderNodeBsdfPrincipled"), N("ShaderNodeOutputMaterial"); L(bsdf.outputs[0], out.inputs[0])
    t = N("ShaderNodeTexImage"); t.image = images["basecolor"]; L(t.outputs[0], bsdf.inputs["Base Color"])
    t = N("ShaderNodeTexImage"); t.image = images["orm"]; sep = N("ShaderNodeSeparateColor"); L(t.outputs[0], sep.inputs[0])
    L(sep.outputs[1], bsdf.inputs["Roughness"]); L(sep.outputs[2], bsdf.inputs["Metallic"])
    if "emission" in images:
        t = N("ShaderNodeTexImage"); t.image = images["emission"]; L(t.outputs[0], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = strength
    for o in objs:
        if "as_source_uv" in o.data.uv_layers:
            o.data.uv_layers.remove(o.data.uv_layers["as_source_uv"])
        o.data.materials.clear(); o.data.materials.append(atlas)
        o.data.polygons.foreach_set("material_index", [0] * len(o.data.polygons))
        o["as_materials"] = json.dumps({k: {a: b for a, b in v.items() if a[0] != "_"} for k, v in specs.items()})
    for m in mats:
        bpy.data.materials.remove(m)
    for img in images.values():
        img.pack()
    bc.save_blend(args["out"])
    bc.finish(args, textures={k: str(folder / f"{name}_{k}.png") for k in images}, size=size, material=atlas.name, emission_strength=strength)


if __name__ == "__main__":
    main()
