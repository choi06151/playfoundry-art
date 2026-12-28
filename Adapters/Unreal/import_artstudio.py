"""Import one Art Studio package into the open Unreal project and report what really arrived.

UnrealEditor-Cmd <project.uproject> -run=pythonscript -script=import_artstudio.py -artstudioPackage="<dir>" -artstudioReport="<json>"
Reads only Metadata/import.json. Sprites are not imported (Paper2D is not used).
"""
import json, re, traceback
from pathlib import Path
import unreal

HOME = "/Game/ArtStudio"
LIB, TOOLS, MEL = unreal.EditorAssetLibrary, unreal.AssetToolsHelpers.get_asset_tools(), unreal.MaterialEditingLibrary


class Report:
    def __init__(self):
        self.data = {"ok": True, "unreal_version": unreal.SystemLibrary.get_engine_version(), "notes": []}
        self.checks = []

    def check(self, name, ok, detail):
        self.data["ok"] &= bool(ok)
        self.checks.append({"name": name, "ok": bool(ok), "detail": detail})
        unreal.log(f"[ArtStudio] {'ok' if ok else 'FAIL'} {name}: {detail}")

    def save(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(self.data | {"checks": self.checks}, indent=2, ensure_ascii=False), encoding="utf-8")


def argument(name):
    hit = re.search(rf'-{name}=(?:"([^"]*)"|(\S+))', unreal.SystemLibrary.get_command_line())
    return (hit.group(1) or hit.group(2)) if hit else None


def assets(folder, cls):
    found = [LIB.load_asset(p) for p in LIB.list_assets(folder, recursive=True)]
    return [a for a in found if isinstance(a, cls)]


def import_texture(file, folder, slot, point):
    task = unreal.AssetImportTask()
    for key, value in {"filename": str(file), "destination_path": folder, "automated": True, "replace_existing": True, "save": True}.items():
        task.set_editor_property(key, value)
    TOOLS.import_asset_tasks([task])
    tex = LIB.load_asset(f"{folder}/{file.stem}")
    if not isinstance(tex, unreal.Texture2D):
        raise RuntimeError(f"texture did not import: {file.name}")
    data = slot not in ("basecolor", "emission")
    tex.set_editor_property("srgb", not data)
    tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS if data else unreal.TextureCompressionSettings.TC_DEFAULT)
    if point:
        tex.set_editor_property("filter", unreal.TextureFilter.TF_NEAREST)
        tex.set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS)
    LIB.save_loaded_asset(tex)
    return tex


def build_material(name, folder, textures, strength, skeletal):
    """Base colour, ORM (glTF packing: G = roughness, B = metallic) and emission."""
    path = f"{folder}/M_{name}"
    mat = LIB.load_asset(path) if LIB.does_asset_exist(path) else TOOLS.create_asset(f"M_{name}", folder, unreal.Material, unreal.MaterialFactoryNew())
    MEL.delete_all_material_expressions(mat)
    prop = unreal.MaterialProperty

    def sample(slot, y):
        node = MEL.create_material_expression(mat, unreal.MaterialExpressionTextureSample, -600, y)
        node.set_editor_property("texture", textures[slot])
        if slot == "orm":
            node.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
        return node
    if "basecolor" in textures:
        MEL.connect_material_property(sample("basecolor", 0), "RGB", prop.MP_BASE_COLOR)
    if "orm" in textures:
        orm = sample("orm", 300)
        MEL.connect_material_property(orm, "G", prop.MP_ROUGHNESS)
        MEL.connect_material_property(orm, "B", prop.MP_METALLIC)
    if "emission" in textures:
        glow, times = sample("emission", 600), MEL.create_material_expression(mat, unreal.MaterialExpressionMultiply, -250, 600)
        times.set_editor_property("const_b", float(strength))
        MEL.connect_material_expressions(glow, "RGB", times, "A")
        MEL.connect_material_property(times, "", prop.MP_EMISSIVE_COLOR)
    if skeletal:
        MEL.set_material_usage(mat, unreal.MaterialUsage.MATUSAGE_SKELETAL_MESH)
    MEL.recompile_material(mat)
    LIB.save_loaded_asset(mat)
    return mat


def import_model(file, folder, skeletal, animated, embedded_materials):
    pipe = unreal.InterchangeGenericAssetsPipeline()
    pipe.set_editor_property("use_source_name_for_asset", False)
    mesh, anim = pipe.get_editor_property("mesh_pipeline"), pipe.get_editor_property("animation_pipeline")
    # LOD meshes are separate nodes called *_LOD1. Combining would weld them into LOD0.
    mesh.set_editor_property("combine_static_meshes_behavior", unreal.InterchangeCombineStaticMeshesBehavior.DO_NOT_COMBINE)
    mesh.set_editor_property("combine_skeletal_meshes_behavior", unreal.InterchangeCombineSkeletalMeshesBehavior.DO_NOT_COMBINE)
    mesh.set_editor_property("build_nanite", False)
    mesh.set_editor_property("create_physics_asset", skeletal)
    mesh.set_editor_property("import_static_meshes", not skeletal)
    mesh.set_editor_property("import_skeletal_meshes", skeletal)
    anim.set_editor_property("import_animations", animated)
    looks = pipe.get_editor_property("material_pipeline")
    looks.set_editor_property("import_materials", embedded_materials)
    looks.get_editor_property("texture_pipeline").set_editor_property("import_textures", embedded_materials)
    params = unreal.ImportAssetParameters()
    params.set_editor_property("is_automated", True)
    params.set_editor_property("replace_existing", True)
    params.set_editor_property("override_pipelines", [unreal.SoftObjectPath(pipe.get_path_name())])
    manager = unreal.InterchangeManager.get_interchange_manager_scripted()
    if not manager.import_asset(folder, unreal.InterchangeManager.create_source_data(str(file)), params):
        raise RuntimeError(f"Interchange refused {file.name}")


def level(asset):
    hit = re.search(r"_LOD(\d+)$", asset.get_name())
    return int(hit.group(1)) if hit else 0


def subsystem(module, cls):
    """In a commandlet the mesh editor modules are not loaded, and without them their subsystems do not exist."""
    unreal.load_module(module)
    found = unreal.get_editor_subsystem(cls)
    if not found:
        raise RuntimeError(f"{cls.__name__} is not available")
    return found


def finish_static(folder, material, manifest, report):
    editor = subsystem("StaticMeshEditor", unreal.StaticMeshEditorSubsystem)
    meshes = assets(folder, unreal.StaticMesh)
    want = manifest["model"].get("lod_count", 0) + 1          # lod_count is the number of LODs after LOD0
    counts = {}
    for base in [m for m in meshes if level(m) == 0]:
        for lod in sorted((m for m in meshes if level(m) and re.sub(r"_LOD\d+$", "", m.get_name()) == base.get_name()), key=level):
            editor.set_lod_from_static_mesh(base, level(lod), lod, 0, True)
        if material:
            for i in range(len(base.get_editor_property("static_materials"))):
                base.set_material(i, material)
        LIB.save_loaded_asset(base)
        counts[base.get_name()] = [base.get_num_triangles(i) for i in range(editor.get_lod_count(base))]
    for lod in [m for m in meshes if level(m)]:
        LIB.delete_loaded_asset(lod)
    report.check("static_mesh", counts and all(len(c) == want and all(c) for c in counts.values()), f"triangles by LOD {counts}, manifest wants {want} levels")
    return [m for m in assets(folder, unreal.StaticMesh)]


def finish_skeletal(folder, material, manifest, report):
    editor = subsystem("SkeletalMeshEditor", unreal.SkeletalMeshEditorSubsystem)
    meshes = assets(folder, unreal.SkeletalMesh)
    want = manifest["model"].get("lod_count", 0) + 1          # lod_count is the number of LODs after LOD0
    main = [m for m in meshes if level(m) == 0]
    for lod in [m for m in meshes if level(m)]:
        LIB.delete_loaded_asset(lod)
    for spare in [a for a in assets(folder, unreal.PhysicsAsset) if re.search(r"_LOD\d+_PhysicsAsset$", a.get_name())]:
        LIB.delete_loaded_asset(spare)
    if want > 1:
        report.data["notes"].append("skeletal LODs were regenerated by Unreal; the *_LOD meshes in the FBX are not used")
    counts = {}
    for mesh in main:
        if want > 1:
            editor.regenerate_lod(mesh, want, True, False)
        if material:
            slots = [slot.copy() for slot in mesh.get_editor_property("materials")]      # iterating yields copies, so write a new list back
            for slot in slots:
                slot.set_editor_property("material_interface", material)
            mesh.set_editor_property("materials", slots)
        LIB.save_loaded_asset(mesh)
        counts[mesh.get_name()] = editor.get_lod_count(mesh)
    report.check("skeletal_mesh", len(main) > 0 and all(c == want for c in counts.values()) and all(m.get_editor_property("skeleton") for m in main), f"LODs {counts}, manifest wants {want}")
    return main


def check_clips(folder, manifest, report):
    found = {a.get_name(): a for a in assets(folder, unreal.AnimSequence)}
    problems, info = [], []
    for clip in manifest.get("clips", []):
        tail = re.sub(r"\W", "_", clip["take"].split("|")[-1])
        hits = [n for n in found if n == clip["name"] or n.endswith("_" + tail) or n == tail]
        if not hits:
            problems.append(f"{clip['name']} is missing"); continue
        seq, new = found[min(hits, key=len)], f"{folder}/A_{manifest['asset']}_{clip['name']}"
        if seq.get_path_name().split(".")[0] != new:
            if LIB.does_asset_exist(new):
                LIB.delete_asset(new)
            LIB.rename_asset(seq.get_path_name().split(".")[0], new)
            seq = LIB.load_asset(new)
        seq.set_editor_property("enable_root_motion", clip.get("root_motion", False))
        length, want = seq.get_play_length(), clip["frames"] / clip["fps"]
        if abs(length - want) > 1.01 / clip["fps"]:
            problems.append(f"{clip['name']} lasts {length:.3f}s, expected {want:.3f}s")
        LIB.save_loaded_asset(seq)
        info.append(f"{clip['name']} {length:.2f}s")
    report.data["notes"].append("looping and events are not stored on Unreal AnimSequences here; read them from import.json when building the Animation Blueprint")
    report.check("clips", not problems, "; ".join(problems) or ", ".join(info))


def run(report):
    package = Path(argument("artstudioPackage") or "")
    file = package / "Metadata" / "import.json"
    if not file.is_file():
        raise RuntimeError(f"no Metadata/import.json in {package}")
    manifest = json.loads(file.read_text(encoding="utf-8-sig"))
    if manifest.get("schema") != "artstudio/import@1":
        raise RuntimeError(f"unsupported schema {manifest.get('schema')}")
    name, model = manifest["asset"], manifest.get("model")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise RuntimeError(f"unsafe asset name {name}")
    folder = f"{HOME}/{name}"
    report.data |= {"asset": name, "project_folder": folder}
    if manifest.get("sprites"):
        report.data["notes"].append("sprites are not imported into Unreal")
    if not model:
        raise RuntimeError("the package has no model; the Unreal importer handles 3D assets only")

    if LIB.does_directory_exist(folder):          # our own throwaway project: assets left by an earlier import would be checked instead of the new ones
        LIB.delete_directory(folder)
    paths = {k: package / v for k, v in manifest.get("textures", {}).items() if k != "metallic_smoothness"}      # Unity packing
    point = manifest.get("texture_point_filter", False)
    textures = {k: import_texture(p, f"{folder}/Textures", k, point) for k, p in paths.items()}
    skeletal = bool(model.get("root_bone") or model.get("humanoid") or manifest.get("clips"))
    material = build_material(name, f"{folder}/Materials", textures, manifest.get("emission_strength", 1), skeletal) if "basecolor" in textures else None
    for rel in model["files"]:
        if rel.lower().endswith(".fbx"):
            import_model(package / rel, f"{folder}/Models", skeletal, bool(manifest.get("clips")), material is None)

    meshes = (finish_skeletal if skeletal else finish_static)(f"{folder}/Models", material, manifest, report)
    if model.get("height") and meshes:
        boxes = [m.get_bounding_box() if not skeletal else None for m in meshes]
        heights = [b.max.z - b.min.z for b in boxes if b] or [m.get_bounds().box_extent.z * 2 for m in meshes]
        got = max(heights) / 100
        # Skeletal bounds come from the reference pose or the physics asset, so they are looser than mesh bounds.
        report.check("height", abs(got - model["height"]) <= (0.15 if skeletal else 0.03) * model["height"], f"{got:.3f} m in Unreal, {model['height']:.3f} m in the manifest")
    if manifest.get("clips"):
        check_clips(f"{folder}/Models", manifest, report)
    if textures:
        wrong = [k for k, t in textures.items() if t.get_editor_property("srgb") != (k in ("basecolor", "emission"))]
        report.check("textures", not wrong, f"wrong sRGB flag: {wrong}" if wrong else ", ".join(f"{k} {t.blueprint_get_size_x()}x{t.blueprint_get_size_y()}" for k, t in textures.items()))
    if material:
        # get_used_textures() is empty without a GPU, so follow the graph instead.
        prop, wired = unreal.MaterialProperty, {}
        for slot, target in (("basecolor", prop.MP_BASE_COLOR), ("orm", prop.MP_ROUGHNESS), ("orm", prop.MP_METALLIC), ("emission", prop.MP_EMISSIVE_COLOR)):
            node = MEL.get_material_property_input_node(material, target)
            if isinstance(node, unreal.MaterialExpressionMultiply):
                node = next((n for n in MEL.get_inputs_for_material_expression(material, node) if n), None)
            wired[slot] = wired.get(slot, True) and isinstance(node, unreal.MaterialExpressionTextureSample) and node.get_editor_property("texture") == textures.get(slot)
        lost = [k for k in textures if not wired[k]]
        slots = [s.get_editor_property("material_interface") for m in meshes for s in m.get_editor_property("materials" if skeletal else "static_materials")]
        report.check("material", not lost and slots and all(s == material for s in slots), f"not wired in the material: {lost}" if lost else f"M_{name} on {sum(s == material for s in slots)} of {len(slots)} slots")
    unreal.EditorLoadingAndSavingUtils.save_dirty_packages(False, True)


report = Report()
try:
    run(report)
except Exception as error:
    report.data |= {"ok": False, "error": f"{type(error).__name__}: {error}", "trace": traceback.format_exc()}
    unreal.log_error(f"[ArtStudio] {error}")
target = argument("artstudioReport")
if target:
    report.save(target)
if not report.data["ok"]:
    raise SystemExit(1)
