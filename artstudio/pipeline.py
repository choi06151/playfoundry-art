"""Stage graph with content-addressed checkpoints, QA gates, bounded repair, cancel and resume.

A stage's output folder is named by the hash of its inputs, so a finished stage is never run twice. That one mechanism
is the checkpoint, the resume point and the cache shared between jobs. A repair changes a stage's parameters, which changes
its hash and re-runs it with everything downstream.
"""
from __future__ import annotations
import json, os, shutil, time, traceback, uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable
from . import __version__, config, spec as specs
from .adapters import blender, image
from .adapters.blender import Cancelled, ToolError
from .jobs import Job, digest, lock, now, write_json
from .qa import sprite as sprite_qa

CACHE = lambda: config.WORKSPACE / "Cache"


@dataclass
class Stage:
    name: str
    agent: str                      # the sub-agent that owns the stage and its repairs
    run: Callable                   # run(ctx, out: Path, params: dict) -> dict
    deps: tuple = ()
    params: dict = field(default_factory=dict)
    code: tuple = ()                # files or folders whose change invalidates the stage


class Context:
    def __init__(self, job: Job, allow_paid: bool = False):
        self.job, self.spec, self.allow_paid = job, job.data["spec"], allow_paid
        self.profile = specs.load_profile(self.spec["style_profile"])
        self.dirs: dict[str, Path] = {}
        self.results: dict[str, dict] = {}
        self.deadline = time.monotonic() + config.settings()["limits"]["job_timeout_sec"]

    @property
    def name(self) -> str:
        return self.spec["asset_name"]

    def blender(self, script: str, args: dict, out: Path) -> dict:
        return blender.run(script, args, log=out / "logs" / (Path(script).stem + ".log"), cancelled=self.job.cancelled)


# ---------------------------------------------------------------- stages
def s_model(ctx, out, p):
    spec, src, blend = ctx.spec, ctx.spec["source"], out / "model.blend"
    height = spec["model"].get("height")
    if src["method"] == "voxel":
        return ctx.blender("modeling/generate_voxel_environment.py", {"blueprint": src["blueprint"], "out": blend, "textures": out / "Textures", "name": ctx.name,
                           "seed": spec["seed"], "scene_out": out / "scene.blend", "preview": out / "Preview"}, out)
    clean = {"out": blend, "name": ctx.name, "aggressive": p.get("aggressive", False), "merge_distance": p.get("merge_distance", 5e-5)}
    if src["method"] == "blueprint":
        ctx.blender("modeling/build_blueprint.py", {"blueprint": src["blueprint"], "out": out / "raw.blend", "name": ctx.name, "height": height}, out)
        return ctx.blender("modeling/cleanup_mesh.py", {"input": out / "raw.blend", **clean}, out)
    source = config.ROOT / src["input"] if src.get("input") else None
    if src["method"] == "ai3d":
        from .adapters import ai3d
        source, cost = ai3d.generate(src.get("provider", "meshy"), spec, out, ctx.allow_paid, cancelled=ctx.job.cancelled)
        ctx.job.add_cost(api_usd=cost)
    return ctx.blender("modeling/cleanup_mesh.py", {"input": source, **clean, "join": True, "height": height}, out)


def s_texture(ctx, out, p):
    t = ctx.profile.get("texture", {})
    r = ctx.blender("materials/bake_textures.py", {"input": ctx.dirs["model"] / "model.blend", "out": out / "model.blend", "textures": out / "Textures", "name": ctx.name,
                    "size": ctx.spec["model"]["texture_resolution"], "ao": t.get("ao", 0.45), "gradient": t.get("gradient", True), **p}, out)
    import numpy as np
    from PIL import Image
    orm = np.array(Image.open(r["textures"]["orm"]).convert("RGB"))
    ms = np.dstack([orm[..., 2]] * 3 + [255 - orm[..., 1]])                    # Unity: metallic in RGB, smoothness in A
    Image.fromarray(ms).save(out / "Textures" / f"{ctx.name}_metallic_smoothness.png")
    return r


def s_rig(ctx, out, p):
    return ctx.blender("rigging/auto_rig.py", {"input": ctx.dirs["texture"] / "model.blend", "out": out / "model.blend", "type": ctx.spec["rig"]["type"], "name": ctx.name,
                       "blueprint": ctx.spec["source"].get("blueprint") if ctx.spec["source"]["method"] == "blueprint" else None,
                       "max_influences": ctx.spec["rig"].get("max_influences", 4), "ik": ctx.spec["rig"].get("ik_enabled", True), **p}, out)


def s_animate(ctx, out, p):
    a = ctx.spec.get("animation", {})
    return ctx.blender("animation/generate_animation.py", {"input": ctx.dirs["rig"] / "model.blend", "out": out / "model.blend", "clips": ctx.spec["animations"],
                       "preset": a.get("preset"), "fps": a.get("fps", 30), "root_motion": a.get("root_motion", []), **p}, out)


def s_lod(ctx, out, p):
    source = next(ctx.dirs[s] for s in ("animate", "rig", "texture", "model") if s in ctx.dirs)
    return ctx.blender("modeling/generate_lod.py", {"input": source / "model.blend", "out": out / "model.blend", "lod_count": ctx.spec["model"]["lod_count"], **p}, out)


def s_validate(ctx, out, p):
    m, voxel = ctx.spec["model"], ctx.spec["source"]["method"] == "voxel"
    r = ctx.blender("validation/validate_asset.py", {"input": ctx.dirs["lod"] / "model.blend", "budget": 0 if voxel else m["polygon_budget"], "lod_count": m["lod_count"],
                    "texture_resolution": m["texture_resolution"], "clips": ctx.spec["animations"], "uv_overlap_ok": voxel, "max_influences": ctx.spec["rig"].get("max_influences", 4)}, out)
    write_json(out / "report.json", r)
    return r


def s_preview(ctx, out, p):
    size = config.settings()["render"]["preview_size"]
    source, prev = ctx.dirs["lod"] / "model.blend", out / "Preview"
    r = ctx.blender("rendering/render_views.py", {"input": source, "out_dir": prev / "views", "size": size}, out)
    files = dict(r["files"])
    refs = [config.ROOT / x for x in ctx.spec["references"] if (config.ROOT / x).is_file()]
    image.contact_sheet({**{f"reference {i + 1}": f for i, f in enumerate(refs)}, **files}, prev / "model_sheet.png")
    if refs:
        image.contact_sheet({"reference": refs[0], "front": files["front"], "three_quarter": files["three_quarter"]}, prev / "reference_comparison.png")
    if ctx.spec["animations"]:
        from PIL import Image
        a = ctx.blender("animation/render_animation_preview.py", {"input": source, "out_dir": out / "frames", "frames": 10, "size": 256}, out)
        for clip, d in a["clips"].items():
            image.gif([Image.open(f) for f in d["files"]], prev / "animation" / f"{clip}.gif", d["fps"])
        image.contact_sheet({f"{c} f{n}": f for c, d in a["clips"].items() for f, n in zip(d["files"], d["frames"])}, prev / "animation_sheet.png", columns=10, cell=224)
    if (made := ctx.dirs["model"] / "Preview").exists():      # voxel sets bring a module grid and a composed scene
        shutil.copytree(made, prev / "scene")
    return {"files": files}


def s_export(ctx, out, p):
    formats = [f for f in ctx.spec["export_formats"] if f in ("FBX", "GLB")]
    if not formats:
        return {"files": [], "verdict": "PASS"}
    r = ctx.blender("export/export_asset.py", {"input": ctx.dirs["lod"] / "model.blend", "out_dir": out / "Models", "name": ctx.name, "formats": formats,
                    "static_split": ctx.spec["source"]["method"] == "voxel", "clip_dir": out / "Animations" if ctx.spec["animations"] and "FBX" in formats else None}, out)
    bad = [f"{c['file']}: {x}" for c in r["roundtrip"] for x in c["problems"]]
    if bad:
        raise ToolError("export round trip changed the asset: " + "; ".join(bad))
    return r


def direction_sets(px) -> list[int]:
    d = px["directions"]
    return [d] if isinstance(d, int) else sorted(set(d))


def s_passes(ctx, out, p):
    px = ctx.spec["pixel_art"]
    sets = direction_sets(px); top = max(sets)
    if any(top % n for n in sets):
        raise ToolError(f"pixel_art.directions {sets}: every count must divide the largest one")
    return ctx.blender("pixel/render_multidirectional.py", {"input": ctx.dirs["lod"] / "model.blend", "out_dir": out / "raw", "size": px["resolution"], "directions": top, "view": px["view"],
                       "frames_per_clip": px["frames_per_clip"], "supersample": ctx.profile.get("supersample", 6), "margin": 1 + px["outline_width"], **p}, out)


def pixel_profile(ctx) -> dict:
    return {**ctx.profile, "outline_width": ctx.spec["pixel_art"]["outline_width"]}


def s_sprites(ctx, out, p):
    from .pixel import idpass, writer
    px, name = ctx.spec["pixel_art"], ctx.name
    limit = px["palette_limit"]
    profile = {**pixel_profile(ctx), **p}
    if ctx.spec["pipeline"] == "2D":
        from .pixel import direct
        src = ctx.spec["source"]
        if src["method"] == "image":
            from .pixel import ops
            W, H = px["resolution"]
            img = direct.clean_image(ops.load(config.ROOT / src["input"]), (W, H), limit, profile)
            result = {"frames": {("Static", "S", 0): img}, "palette": [ops.rgb_hex(c) for c in ops.colors(img)],
                      "meta": {"size": [W, H], "pivot_px": [W / 2, 1 + px["outline_width"]], "directions": ["S"], "clips": [{"clip": "Static", "loop": False, "seconds": 1.0, "events": [], "count": 1}]}}
        else:
            result = direct.render(json.loads((config.ROOT / src["blueprint"]).read_text(encoding="utf-8")), profile, limit, ctx.spec["animations"])
        sets = {f"{len(result['meta']['directions'])}Direction": result["meta"]["directions"]}
    else:
        result = idpass.pixelize(ctx.dirs["passes"] / "raw" / "raw.json", profile, limit)
        every = result["meta"]["directions"]
        sets = {f"{n}Direction": every[::len(every) // n] for n in direction_sets(px)}
    report, warnings = {}, []
    for label, dirs in sets.items():
        report[label] = writer.write_set(result, out / "Sprites" / label, name, px["pixels_per_unit"], dirs, source=ctx.job.id, preview=out / "Preview" / "sprites" / label)
    if "ASEPRITE" in ctx.spec["export_formats"]:
        from .adapters import aseprite
        r = aseprite.export(result["frames"], result["palette"], result["meta"], out / "Source" / f"{name}.aseprite")
        if r.get("skipped"):
            warnings.append(f"Aseprite file skipped: {r['skipped']}")
    return {"sets": report, "palette": result["palette"], "warnings": warnings}


def s_validate_sprites(ctx, out, p):
    px, merged = ctx.spec["pixel_art"], {"verdict": "PASS", "issues": [], "metrics": {}}
    rank = ["PASS", "WARNING", "FAIL"]
    clips = [] if ctx.spec["source"]["method"] == "image" else ctx.spec["animations"]
    for label, info in ctx.results["sprites"]["sets"].items():
        n = int(label.removesuffix("Direction")) if ctx.spec["pipeline"] != "2D" else None
        r = sprite_qa.check(ctx.dirs["sprites"] / "Sprites" / label / "sprites.json", px["palette_limit"], px["outline_width"], clips, px["resolution"], n)
        merged["verdict"] = max(merged["verdict"], r["verdict"], key=rank.index)
        merged["issues"] += [{**i, "data": {**i["data"], "set": label}} for i in r["issues"]]
        merged["metrics"][label] = r["metrics"]
    write_json(out / "report.json", merged)
    return merged


# ---------------------------------------------------------------- plan
def build_plan(spec: dict) -> list[Stage]:
    S, plan = config.SCRIPTS, []
    src = spec["source"]
    blueprint = tuple(config.ROOT / src[k] for k in ("blueprint", "input") if src.get(k))
    lib = (S / "lib",)
    pick = lambda *keys: {k: spec.get(k) for k in keys}
    if spec["pipeline"] != "2D":
        voxel = src["method"] == "voxel"
        build = tuple(S / "modeling" / f for f in (["generate_voxel_environment.py"] if voxel else ["build_blueprint.py", "cleanup_mesh.py"]))
        plan.append(Stage("model", "artist-3d", s_model, (), {"in": pick("source", "seed", "asset_name") | {"height": spec["model"].get("height")}}, blueprint + lib + build))
        last = "model"
        if not voxel:
            plan.append(Stage("texture", "artist-3d", s_texture, ("model",), {"in": {"size": spec["model"]["texture_resolution"], "profile": specs.load_profile(spec["style_profile"]).get("texture")}}, (S / "materials",)))
            last = "texture"
        if spec["rig"]["type"] != "none":
            plan.append(Stage("rig", "rigging-animator", s_rig, (last,), {"in": pick("rig")}, (S / "rigging/auto_rig.py", config.TEMPLATES / "Rigs")))
            last = "rig"
            if spec["animations"]:
                presets = {(spec.get("animation") or {}).get("preset"), spec["rig"]["type"]} - {None}
                motion = tuple(p for q in sorted(presets) for c in spec["animations"] if (p := config.TEMPLATES / "Animations" / q / f"{c}.json").exists())
                plan.append(Stage("animate", "rigging-animator", s_animate, (last,), {"in": pick("animations", "animation")}, motion + (S / "animation/generate_animation.py", S / "animation/pose_engine.py")))
                last = "animate"
        plan.append(Stage("lod", "artist-3d", s_lod, (last,), {"in": {"n": spec["model"]["lod_count"]}}, (S / "modeling/generate_lod.py",)))
        plan.append(Stage("validate", "technical-qa", s_validate, ("lod",), {"in": pick("model", "rig")}, (S / "validation",)))
        plan.append(Stage("preview", "technical-qa", s_preview, ("lod",), {"in": pick("references")}, (S / "rendering", S / "animation/render_animation_preview.py")))
        plan.append(Stage("export", "integration", s_export, ("lod",), {"in": pick("export_formats")}, (S / "export",)))
    if spec["pipeline"] != "3D":
        px = {"in": pick("pixel_art", "style_profile", "export_formats", "animations", "source", "asset_name")}
        code = (config.ROOT / "artstudio/pixel", config.ROOT / "StyleProfiles" / f"{spec['style_profile']}.json")
        if spec["pipeline"] == "3D+2D":
            geo = {k: v for k, v in spec["pixel_art"].items() if k in ("resolution", "directions", "view", "frames_per_clip", "outline_width")}
            plan.append(Stage("passes", "pixel-artist", s_passes, ("lod",), {"in": geo}, (S / "pixel/render_multidirectional.py",)))
            plan.append(Stage("sprites", "pixel-artist", s_sprites, ("passes",), px, code))
        else:
            plan.append(Stage("sprites", "pixel-artist", s_sprites, (), px, code + blueprint))
        plan.append(Stage("validate_sprites", "technical-qa", s_validate_sprites, ("sprites",), px, (config.ROOT / "artstudio/qa/sprite.py",)))
    return plan


def preflight(spec: dict) -> list[str]:
    """Problems that would stop generation, each phrased as work for an agent."""
    gaps = []
    if spec["pipeline"] != "2D":
        if not config.find_tool("blender"):
            gaps.append("Blender is not installed (research-tooling)")
        presets = [p for p in ((spec.get("animation") or {}).get("preset"), spec["rig"]["type"]) if p]
        for c in spec["animations"]:
            if not any((config.TEMPLATES / "Animations" / p / f"{c}.json").exists() for p in presets):
                gaps.append(f"no motion template for '{c}' in {presets} (rigging-animator)")
    elif spec["source"]["method"] == "pixel_blueprint":
        have = json.loads((config.ROOT / spec["source"]["blueprint"]).read_text(encoding="utf-8")).get("clips", {})
        names = set(have) if isinstance(have, dict) else {c.get("name") for c in have}
        gaps += [f"the pixel blueprint has no clip '{c}' (pixel-artist)" for c in spec["animations"] if c not in names]
    return gaps


# ---------------------------------------------------------------- repair rules
def repair_rules(issues: list[dict], overrides: dict, spec: dict) -> list[dict]:
    """Change stage parameters for issues a script can fix. Returns what was done; mutates overrides."""
    done = []

    def do(stage, issue, action, **params):
        slot = overrides.setdefault(stage, {})
        before = json.dumps(slot, sort_keys=True)
        for k, v in params.items():
            slot[k] = sorted(set(slot.get(k, [])) | set(v)) if isinstance(v, list) else v
        if json.dumps(slot, sort_keys=True) != before:
            done.append({"code": issue["code"], "agent": issue["owner"], "stage": stage, "action": action})
    for i in (i for i in issues if i["severity"] == "error"):
        code, d = i["code"], i.get("data", {})
        if code in ("MESH_NONMANIFOLD", "MESH_DEGENERATE", "MESH_LOOSE", "MESH_DUPLICATE_FACES", "MESH_NORMALS", "MESH_INVERTED") and spec["source"]["method"] != "voxel":
            do("model", i, "aggressive cleanup: split edges shared by 3+ faces, wider weld", aggressive=True, merge_distance=2e-4)
        elif code == "MESH_OVER_BUDGET":
            do("lod", i, f"decimate LOD0 to {d['budget']} triangles", budget=d["budget"])
        elif code == "UV_OVERLAP":
            do("texture", i, "unwrap again with a tighter angle and wider margin", uv_angle=max(30, overrides.get("texture", {}).get("uv_angle", 60) - 15), margin_px=6)
        elif code == "ANIM_GROUND_PENETRATION":
            do("animate", i, f"lift '{d['clip']}' to the floor", ground_fix=[d["clip"]])
        elif code == "SPRITE_CLIPPED":
            do("passes", i, "shrink the subject 4% inside its cell", fit=round(overrides.get("passes", {}).get("fit", 1.0) * 0.96, 4))
        elif code == "SPRITE_PALETTE":
            do("sprites", i, "use fewer tones per material", tones=max(1, overrides.get("sprites", {}).get("tones", 3) - 1))
    return done


# ---------------------------------------------------------------- runner
class Runner:
    def __init__(self, job: Job, allow_paid: bool = False):
        self.job, self.ctx = job, Context(job, allow_paid)
        self.plan = build_plan(job.data["spec"])
        self.keys: dict[str, str] = {}

    def params(self, st: Stage) -> dict:
        return self.job.data.setdefault("overrides", {}).get(st.name, {})

    def key(self, st: Stage) -> str:
        code = tuple(p for p in st.code if p.exists())
        return digest(st.name, st.params, self.params(st), [self.keys[d] for d in st.deps], *code)

    def run_stage(self, st: Stage) -> dict:
        job = self.job
        if job.cancelled():
            raise Cancelled(st.name)
        if time.monotonic() > self.ctx.deadline:
            raise ToolError("the job time budget is used up; raise limits.job_timeout_sec and resume")
        self.keys[st.name] = key = self.key(st)
        folder = CACHE() / f"{st.name}-{key}"
        record = {"key": key, "agent": st.agent, "state": "running", "started": now()}
        done = folder / "result.json"
        if not done.exists():
            job.data["stages"][st.name] = record; job.save(); job.event("stage", f"{st.name} started", agent=st.agent)
            retries = config.settings()["limits"]["stage_retries"]
            for attempt in range(retries + 1):
                tmp = CACHE() / f".{st.name}-{key}-{os.getpid()}"
                shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir(parents=True)
                start = time.monotonic()
                try:
                    result = st.run(self.ctx, tmp, self.params(st))
                    # Results hold absolute paths inside the working folder; store them for the final one.
                    text = json.dumps(result, default=str).replace(json.dumps(str(tmp))[1:-1], json.dumps(str(folder))[1:-1])
                    write_json(tmp / "result.json", {"result": json.loads(text), "seconds": round(time.monotonic() - start, 2)})
                    with lock(CACHE() / f"{st.name}-{key}"):
                        if not done.exists():
                            shutil.rmtree(folder, ignore_errors=True)
                            _rename(tmp, folder)
                    break
                except Cancelled:
                    raise
                except Exception as e:
                    logs = job.dir / "failed" / f"{st.name}-{attempt}"
                    if (tmp / "logs").exists():
                        shutil.copytree(tmp / "logs", logs, dirs_exist_ok=True)
                    job.event("error", f"{st.name} attempt {attempt + 1} failed: {e}")
                    if attempt == retries or not isinstance(e, (ToolError, OSError)):
                        record.update(state="failed", error=str(e)); job.save()
                        raise
                    time.sleep(3 * (attempt + 1))            # a crash under memory pressure often passes on a later try
                finally:
                    shutil.rmtree(tmp, ignore_errors=True)
            cached = False
        else:
            cached = True
        saved = json.loads(done.read_text(encoding="utf-8"))
        os.utime(done)                                       # `artstudio clean` removes the least recently used
        record.update(state="done", finished=now(), seconds=0 if cached else saved["seconds"], cached=cached, dir=str(folder))
        job.data["stages"][st.name] = record; job.save()
        job.event("stage", f"{st.name} {'reused' if cached else 'finished'}", seconds=record["seconds"])
        self.ctx.dirs[st.name], self.ctx.results[st.name] = folder, saved["result"]
        return saved["result"]

    def run(self) -> dict:
        job, limits = self.job, config.settings()["limits"]
        job.cancel_flag.unlink(missing_ok=True)
        job.data["pid"], job.data["issues"] = os.getpid(), []
        try:
            job.set_state("Planning")
            if gaps := preflight(self.ctx.spec):
                raise ToolError("cannot start: " + "; ".join(gaps))
            job.set_state("Generating")
            seen, rounds = None, 0
            index = 0
            while index < len(self.plan):
                st = self.plan[index]
                gate = st.name.startswith("validate")
                if gate:
                    job.set_state("Validating")
                result = self.run_stage(st)
                if gate:
                    job.data["issues"] = [i for i in job.data["issues"] if i.get("gate") != st.name] + [{**i, "gate": st.name} for i in result["issues"]]
                    if result["verdict"] == "FAIL":
                        state = sorted((i["code"], json.dumps(i.get("data", {}), sort_keys=True, default=str)) for i in result["issues"] if i["severity"] == "error")
                        fixes = [] if state == seen or rounds >= limits["max_repair_attempts"] else repair_rules(result["issues"], job.data["overrides"], self.ctx.spec)
                        if not fixes:
                            why = "the last repair changed nothing" if state == seen else "the repair limit is reached" if rounds >= limits["max_repair_attempts"] else "no automatic repair exists"
                            job.set_state("Needs Review", f"technical QA failed and {why}")
                            return job.data
                        seen, rounds = state, rounds + 1
                        job.data["repairs"] += [{**f, "round": rounds, "time": now()} for f in fixes]
                        job.set_state("Repairing")
                        for f in fixes:
                            job.event("repair", f["action"], **{k: f[k] for k in ("code", "agent", "stage")})
                        names = [s.name for s in self.plan]
                        index = min(names.index(f["stage"]) for f in fixes)
                        continue
                    seen, rounds = None, 0
                    job.set_state("Generating")
                index += 1
            from . import package
            info = package.assemble(self)
            job.data["package"] = info
            visual = info["qa"]["visual"]
            if visual == "PENDING" and config.settings()["agents"]["visual_qa"] == "auto":
                from . import agents
                job.set_state("Needs Review", "waiting for the visual-qa agent")
                try:
                    agents.visual_review(job.id)
                except agents.AgentError as e:
                    job.event("error", str(e))
                job.data = Job(job.id).data                 # the review wrote the verdict and the cost
                return job.data
            job.set_state("Completed" if visual in ("PASS", "WARNING") else "Needs Review", None if visual in ("PASS", "WARNING") else f"visual QA is {visual}: run `artstudio review {job.id}`")
        except Cancelled:
            job.set_state("Cancelled", "cancelled on request; `artstudio resume` continues from the last finished stage")
        except Exception as e:
            job.event("traceback", traceback.format_exc())
            job.set_state("Failed", str(e))
        finally:
            job.data.pop("pid", None); job.save()
        return job.data


def _rename(src: Path, dst: Path) -> None:
    for attempt in range(40):                               # antivirus can hold new files for a moment on Windows
        try:
            return os.replace(src, dst)
        except PermissionError:
            if attempt == 39:
                raise
            time.sleep(0.1)


def prune_cache(max_gb: float) -> dict:
    """Delete the least recently used stage outputs until the cache fits. Packages in Output/ are not touched."""
    entries = sorted((p for p in CACHE().glob("*-*") if (p / "result.json").exists()), key=lambda p: (p / "result.json").stat().st_mtime)
    size = {p: sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) for p in entries}
    total, removed = sum(size.values()), 0
    for p in entries:
        if total <= max_gb * 1e9:
            break
        shutil.rmtree(p, ignore_errors=True); total -= size[p]; removed += 1
    for p in config.WORKSPACE.glob("bl_*"):                 # argument folders of Blender runs that were killed
        if time.time() - p.stat().st_mtime > 86400:
            shutil.rmtree(p, ignore_errors=True)
    return {"removed": removed, "remaining": len(entries) - removed, "gigabytes": round(total / 1e9, 3)}
