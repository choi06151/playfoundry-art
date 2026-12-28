"""Render clips from N fixed directions as un-antialiased data passes for the pixeliser.

mode "id":    R = material index * 8 + 4, G = lighting 0..1, B = depth 0..1 (1 = near), A = coverage.
mode "color": RGB = albedo with stepped light, for models without Art Studio material ids.
Directions name where the asset faces on screen: S looks at the camera, W faces screen left.

blender -b --factory-startup --python Scripts/pixel/render_multidirectional.py -- --input a.blend --out_dir raw --size '[64,64]' --directions 8
"""
import json, math, sys
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / p) for p in ("lib", "rendering")]
import bpy
import numpy as np
from mathutils import Matrix, Vector
import bl_common as bc

ELEVATION = {"side": 0.0, "quarter": 30.0, "isometric": 35.264, "topdown": 60.0}
NAMES = {1: ["S"], 2: ["W", "E"], 4: ["S", "W", "N", "E"], 8: ["S", "SW", "W", "NW", "N", "NE", "E", "SE"]}


def directions(count):
    """[(name, camera azimuth in degrees)]"""
    if isinstance(count, list):
        return [(f"A{int(a):03d}", float(a)) for a in count]
    if count == 1:
        return [("S", 0.0)]
    if count == 2:
        return [("W", 90.0), ("E", 270.0)]
    names = NAMES.get(count) or [f"D{i:02d}" for i in range(count)]
    return [(names[i], 360.0 * i / count) for i in range(count)]


def data_material(mode, z_range, image=None):
    m = bpy.data.materials.new("as_pass"); nt = m.node_tree; nt.nodes.clear()
    N, L = nt.nodes.new, nt.links.new
    def math_node(op, a, b=None, clamp=False):
        n = N("ShaderNodeMath"); n.operation, n.use_clamp = op, clamp
        for i, v in enumerate((a, b)):
            if v is None: continue
            if hasattr(v, "node"): L(v, n.inputs[i])
            else: n.inputs[i].default_value = v
        return n.outputs[0]
    out, em, geo = N("ShaderNodeOutputMaterial"), N("ShaderNodeEmission"), N("ShaderNodeNewGeometry")
    L(em.outputs[0], out.inputs[0])
    dot = N("ShaderNodeVectorMath"); dot.operation = "DOT_PRODUCT"; dot.name = "light"
    L(geo.outputs["Normal"], dot.inputs[0])
    sep = N("ShaderNodeSeparateXYZ"); L(geo.outputs["Position"], sep.inputs[0])
    grad = math_node("DIVIDE", math_node("SUBTRACT", sep.outputs[2], z_range[0]), max(z_range[1] - z_range[0], 1e-3))
    light = math_node("ADD", math_node("MULTIPLY", dot.outputs["Value"], 0.40), 0.40)
    light = math_node("ADD", light, math_node("MULTIPLY", grad, 0.22), clamp=True)
    if mode == "id":
        attr = N("ShaderNodeAttribute"); attr.attribute_name = "as_mat"
        ident = math_node("DIVIDE", math_node("ADD", math_node("MULTIPLY", attr.outputs["Fac"], 8), 4.0), 255.0)
        cam = N("ShaderNodeCameraData")
        depth = N("ShaderNodeMapRange"); depth.name = "depth"; L(cam.outputs["View Z Depth"], depth.inputs["Value"])
        depth.inputs["To Min"].default_value, depth.inputs["To Max"].default_value = 1.0, 0.0
        comb = N("ShaderNodeCombineColor")
        L(ident, comb.inputs[0]); L(light, comb.inputs[1]); L(depth.outputs[0], comb.inputs[2]); L(comb.outputs[0], em.inputs[0])
    else:
        t = N("ShaderNodeTexImage"); t.image = image
        step = math_node("DIVIDE", math_node("FLOOR", math_node("MULTIPLY", light, 2.999)), 2.0)
        k = math_node("ADD", math_node("MULTIPLY", step, 0.55), 0.55)
        v = N("ShaderNodeVectorMath"); v.operation = "SCALE"; L(k, v.inputs["Scale"])
        if image: L(t.outputs[0], v.inputs[0])
        else: v.inputs[0].default_value = (.6, .6, .6)
        L(v.outputs[0], em.inputs[0])
    return m


def main():
    args = bc.script_args(["input", "out_dir", "size"], {"directions": 8, "view": "quarter", "frames_per_clip": 8, "supersample": 6, "clips": None,
                                                        "margin": 2, "mode": "auto", "fit": 1.0})
    if not str(args["input"]).endswith(".blend"):
        bc.reset()
    bc.import_model(args["input"])
    scene, arm, objs = bpy.context.scene, bc.armature(), bc.meshes(0)
    for o in bc.meshes(None):
        o.hide_render = o not in objs
    for o in list(scene.objects):
        if o.type in {"LIGHT", "CAMERA"}:
            bpy.data.objects.remove(o)
    mode = args["mode"]
    if mode == "auto":
        mode = "id" if all("as_mat" in o.data.attributes for o in objs) else "color"
    W, H = args["size"]; ss = args["supersample"]
    dirs = directions(args["directions"])
    elev = math.radians(ELEVATION.get(args["view"], 30.0) if isinstance(args["view"], str) else args["view"])
    # Plan the frames.
    plan = []
    if arm and bc.clips():
        arm.data.pose_position = "POSE"
        for a in bc.clips():
            if args["clips"] and a["as_clip"] not in args["clips"]:
                continue
            n = min(args["frames_per_clip"], int(a.frame_end) + (0 if a["as_loop"] else 1))
            end = a.frame_end * (1 - 1 / n) if a["as_loop"] else a.frame_end
            plan.append({"clip": a["as_clip"], "action": a, "frames": [round(x) for x in np.linspace(0, end, n)], "loop": bool(a["as_loop"]),
                         "seconds": a.frame_end / scene.render.fps, "events": json.loads(a.get("as_events", "[]"))})
    else:
        plan.append({"clip": "Static", "action": None, "frames": [0], "loop": False, "seconds": 1.0, "events": []})

    def pose(p, f):
        if p["action"]:
            bc.assign_action(arm, p["action"]); scene.frame_set(f)
            root = next(b for b in arm.pose.bones if not b.parent)
            off = (arm.matrix_world @ root.matrix).translation - (arm.matrix_world @ root.bone.matrix_local).translation
            return Vector((off.x, off.y, 0))
        return Vector()

    def basis(az):
        a = math.radians(az)
        right = Vector((math.cos(a), math.sin(a), 0)); back = Vector((math.sin(a), -math.cos(a), 0))
        toward = back * math.cos(elev) + Vector((0, 0, 1)) * math.sin(elev)
        return right, toward.cross(right), toward

    # One scale and one pivot for every frame and direction, from the projected silhouette.
    xs, ylo, yhi, dmax, zlo, zhi = 0.0, 1e9, -1e9, 0.0, 1e9, -1e9
    B = [np.array(basis(az)) for _, az in dirs]
    for p in plan:
        for f in p["frames"]:
            off = np.array(pose(p, f)); dg = bpy.context.evaluated_depsgraph_get()
            for o in objs:
                e = o.evaluated_get(dg); co = np.empty(len(e.data.vertices) * 3); e.data.vertices.foreach_get("co", co)
                m = np.array(e.matrix_world); v = co.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3] - off
                zlo, zhi = min(zlo, v[:, 2].min()), max(zhi, v[:, 2].max())
                for b in B:
                    q = v @ b.T
                    xs = max(xs, np.abs(q[:, 0]).max()); ylo, yhi = min(ylo, q[:, 1].min()), max(yhi, q[:, 1].max()); dmax = max(dmax, np.abs(q[:, 2]).max())
    mg = args["margin"]
    ppm = min((W - 2 * mg) / (2 * xs), (H - 2 * mg - 1) / (yhi - ylo)) * args["fit"]     # one row is spare for rounding the pivot up
    pivot_row = math.ceil(mg - ylo * ppm)                   # rows from the bottom to the ground point
    pivot = (W / 2, float(pivot_row))

    bc.set_engine("BLENDER_EEVEE")
    r = scene.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = W * ss * len(dirs), H * ss, 100
    r.film_transparent, r.filter_size, r.dither_intensity = True, 0.0, 0.0
    r.image_settings.file_format, r.image_settings.color_mode, r.image_settings.color_depth, r.image_settings.compression = "PNG", "RGBA", "8", 5
    scene.eevee.taa_render_samples = 1
    scene.view_settings.view_transform = "Raw" if mode == "id" else "Standard"
    image = None
    if mode == "color":
        image = next((n.image for o in objs for s in o.material_slots if s.material for n in s.material.node_tree.nodes
                      if n.type == "TEX_IMAGE" and n.image and n.outputs[0].links and n.outputs[0].links[0].to_socket.name == "Base Color"), None)
    mat = data_material(mode, (0.0, float(zhi)), image)
    for o in objs:
        for s in o.material_slots:
            s.material = mat
    cam = bpy.data.objects.new("as_cam", bpy.data.cameras.new("as_cam")); scene.collection.objects.link(cam); scene.camera = cam
    cam.data.type, cam.data.sensor_fit = "ORTHO", "HORIZONTAL"
    cam.data.ortho_scale = W * len(dirs) / ppm
    dist = dmax * 2 + 2
    cam.data.clip_start, cam.data.clip_end = 0.01, dist * 2 + 4
    if mode == "id":
        d = mat.node_tree.nodes["depth"]; d.inputs["From Min"].default_value, d.inputs["From Max"].default_value = dist - dmax, dist + dmax
    # Every direction is an instance of the asset, turned in place, so one render yields the whole strip.
    holder = bpy.data.collections.new("as_asset")
    for o in objs:
        holder.objects.link(o)
    tiles = []
    for i in range(len(dirs)):
        e = bpy.data.objects.new(f"as_tile_{i}", None); e.instance_type, e.instance_collection = "COLLECTION", holder
        scene.collection.objects.link(e); tiles.append(e)
    right, up, toward = basis(0)
    far = Vector((200, 0, 0))                       # well away from the original, which must stay renderable
    centre = far + up * ((H / 2 - pivot[1]) / ppm) + right * ((len(dirs) - 1) / 2 * W / ppm)
    cam.matrix_world = Matrix.Translation(centre + toward * dist) @ Matrix((right, up, toward)).transposed().to_4x4()
    mat.node_tree.nodes["light"].inputs[1].default_value = (up * 0.70 + toward * 0.60 - right * 0.38).normalized()
    out, frames = Path(args["out_dir"]), []
    for p in plan:
        for i, f in enumerate(p["frames"]):
            off = pose(p, f)
            for t, (_, az) in enumerate(dirs):
                tiles[t].matrix_world = Matrix.Translation(far + right * (t * W / ppm)) @ Matrix.Rotation(-math.radians(az), 4, "Z") @ Matrix.Translation(-off)
            path = out / f"{p['clip']}_{i:02d}.png"
            r.filepath = str(path); bpy.ops.render.render(write_still=True)
            frames += [{"clip": p["clip"], "direction": name, "index": i, "file": path.name, "tile": t, "source_frame": f} for t, (name, _) in enumerate(dirs)]
    meta = {"mode": mode, "size": [W, H], "supersample": ss, "pivot_px": pivot, "pixels_per_metre": ppm, "depth_range": 2 * dmax, "directions": [n for n, _ in dirs],
            "view": args["view"], "materials": json.loads(objs[0].get("as_materials", "{}") or "{}"),
            "clips": [{k: p[k] for k in ("clip", "loop", "seconds", "events")} | {"count": len(p["frames"])} for p in plan], "frames": frames}
    (out / "raw.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    bc.finish(args, raw=str(out / "raw.json"), images=len(frames), mode=mode, pixels_per_metre=ppm, pivot=pivot)


if __name__ == "__main__":
    main()
