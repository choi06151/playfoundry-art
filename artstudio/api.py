"""Public interface of the studio. The CLI, the MCP server and other programs all call these functions.

Every function takes and returns plain JSON-compatible data. Long work is a job: submit() returns an id at once,
and status/cancel/resume/retry act on that id from any process.
"""
from __future__ import annotations
import json, os, shutil, subprocess, sys
from pathlib import Path
from . import __version__, config, jobs, package, pipeline, spec as specs

ACTIVE = ("Pending", "Planning", "Generating", "Validating", "Repairing")


def _spec(value) -> dict:
    return specs.resolve(value) if isinstance(value, dict) else specs.load(value)


def summary(job: jobs.Job) -> dict:
    d = job.data
    out = {"job_id": d["id"], "asset": d["asset"], "state": d["state"], "error": d["error"], "created": d["created"], "updated": d["updated"], "cost": d["cost"],
           "stages": {k: {x: v.get(x) for x in ("state", "agent", "seconds", "cached")} for k, v in d["stages"].items()},
           "issues": d["issues"], "repairs": d["repairs"], "package": d.get("package")}
    if d["state"] in ACTIVE and d.get("pid") and not jobs._alive(d["pid"]):
        out.update(state="Failed", error="the worker process stopped; `artstudio resume` continues from the last finished stage")
    return out


def plan(spec) -> dict:
    s = _spec(spec)
    return {"spec": s, "stages": [{"name": x.name, "agent": x.agent, "after": list(x.deps)} for x in pipeline.build_plan(s)], "gaps": pipeline.preflight(s)}


def generate(spec, request: str = "", allow_paid: bool = False) -> dict:
    """Run a job to the end in this process."""
    job = jobs.Job.create(_spec(spec), request)
    pipeline.Runner(job, allow_paid).run()
    return summary(job)


def _spawn(job: jobs.Job, allow_paid: bool) -> None:
    flags = (subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == "nt" else 0
    with open(job.dir / "worker.log", "ab") as log:
        p = subprocess.Popen([sys.executable, "-m", "artstudio", "_work", job.id] + (["--allow-paid"] if allow_paid else []), stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                             cwd=config.ROOT, creationflags=flags, start_new_session=os.name != "nt")
    job.data["pid"] = p.pid; job.save()


def submit(spec, request: str = "", allow_paid: bool = False) -> dict:
    """Start a job in a separate process and return immediately."""
    job = jobs.Job.create(_spec(spec), request)
    _spawn(job, allow_paid)
    return {"job_id": job.id, "state": "Pending"}


def status(job_id: str) -> dict:
    return summary(jobs.Job(job_id))


def list_jobs(limit: int = 20) -> list[dict]:
    return jobs.Job.list()[:limit]


def cancel(job_id: str) -> dict:
    job = jobs.Job(job_id)
    if summary(job)["state"] not in ACTIVE:
        return {"job_id": job_id, "state": job.data["state"], "cancelled": False}
    job.cancel_flag.touch()
    return {"job_id": job_id, "state": job.data["state"], "cancelled": True}


def resume(job_id: str, detach: bool = False, allow_paid: bool = False, reset_repairs: bool = False) -> dict:
    """Continue a stopped job. Finished stages are reused unless their inputs changed. reset_repairs retries with the original parameters."""
    job = jobs.Job(job_id)
    if summary(job)["state"] in ACTIVE and job.data.get("pid"):
        raise RuntimeError(f"{job_id} is still running")
    if reset_repairs:
        job.data["overrides"], job.data["repairs"] = {}, []
        job.save()
    if detach:
        job.cancel_flag.unlink(missing_ok=True); job.set_state("Pending"); _spawn(job, allow_paid)
        return {"job_id": job_id, "state": "Pending"}
    pipeline.Runner(job, allow_paid).run()
    return summary(job)


def retry(job_id: str, detach: bool = False) -> dict:
    return resume(job_id, detach, reset_repairs=True)


def review(job_id: str, verdict: dict, by: str = "user") -> dict:
    """Record a visual verdict (Schemas/visual_verdict.schema.json) for a job's package."""
    job = jobs.Job(job_id)
    if not job.data.get("package"):
        raise RuntimeError(f"{job_id} has no package to review (state {job.data['state']}: {job.data['error']})")
    record = package.record_review(package.locate(job.data["package"]), verdict, by)
    job.data["package"]["qa"] = record["qa"]
    job.set_state(record["state"], None if record["state"] == "Completed" else f"visual QA: {verdict['summary']}")
    return summary(job)


def list_assets() -> list[dict]:
    out = []
    for f in sorted(config.OUTPUT.glob("Assets*/*/Metadata/asset_record.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        out.append({"asset_id": r["asset_id"], "name": r["asset_name"], "version": r["version"], "created": r["created"], "state": r["state"], "qa": r["qa"], "path": str(f.parent.parent)})
    return out


def validate(path: str, **options) -> dict:
    """Technical QA for a model file, a sprites.json, or a whole package folder (which also checks checksums)."""
    p = Path(path).resolve()
    if p.is_dir():
        record = json.loads((p / "Metadata" / "asset_record.json").read_text(encoding="utf-8"))
        spec, parts = record["spec"], {}
        broken = [f["path"] for f in record["files"] if not (p / f["path"]).exists() or package.sha(p / f["path"]) != f["sha256"]]
        if spec["pipeline"] != "2D":
            voxel = spec["source"]["method"] == "voxel"
            parts["model"] = validate(p / "Source" / f"{spec['asset_name']}.blend", budget=0 if voxel else spec["model"]["polygon_budget"], clips=spec["animations"], uv_overlap_ok=voxel)
        for s in sorted(p.glob("Sprites/*/sprites.json")):
            px = spec["pixel_art"]
            parts[s.parent.name] = validate(s, limit=px["palette_limit"], outline_width=px["outline_width"])
        verdict = max([r["verdict"] for r in parts.values()] + ["FAIL" if broken else "PASS"], key=["PASS", "WARNING", "FAIL"].index)
        return {"verdict": verdict, "changed_files": broken, "parts": parts}
    if p.suffix == ".json":
        from .qa import sprite
        return sprite.check(p, **options)
    from .adapters import blender
    return blender.run("validation/validate_asset.py", {"input": p, **options})


def rig(path: str, out: str, rig_type: str = "humanoid", blueprint: str | None = None) -> dict:
    from .adapters import blender
    source, target = Path(path).resolve(), Path(out).resolve()
    if source.suffix != ".blend":
        blender.run("modeling/cleanup_mesh.py", {"input": source, "out": target, "join": True, "name": target.stem})
        source = target
    return blender.run("rigging/auto_rig.py", {"input": source, "out": target, "type": rig_type, "blueprint": blueprint})


def animate(path: str, out: str, clips: list[str], preset: str | None = None, fps: int = 30, root_motion: list[str] = ()) -> dict:
    from .adapters import blender
    return blender.run("animation/generate_animation.py", {"input": Path(path).resolve(), "out": Path(out).resolve(), "clips": clips, "preset": preset, "fps": fps, "root_motion": list(root_motion)})


def pixelize(path: str, out: str, size=(64, 64), directions: int = 8, view: str = "quarter", palette: int = 12, frames: int = 8, profile: str = "default_3tone", clips=None, ppu: int = 32) -> dict:
    """Pixel sprites from any model file, rigged or static."""
    from .adapters import blender
    from .pixel import idpass, writer
    from .qa import sprite
    target = Path(out).resolve(); raw = target / ".raw"
    prof = specs.load_profile(profile)
    r = blender.run("pixel/render_multidirectional.py", {"input": Path(path).resolve(), "out_dir": raw, "size": list(size), "directions": directions, "view": view, "frames_per_clip": frames, "clips": clips,
                    "supersample": prof.get("supersample", 6), "margin": 1 + prof.get("outline_width", 1)})
    result = idpass.pixelize(Path(r["raw"]), prof, palette)
    info = writer.write_set(result, target, Path(path).stem, ppu, source=str(path), preview=target / "Preview")
    shutil.rmtree(raw, ignore_errors=True)
    return {**info, "qa": sprite.check(target / "sprites.json", palette, prof.get("outline_width", 1))}


def export(path: str, out: str, formats=("FBX", "GLB")) -> dict:
    from .adapters import blender
    p = Path(path).resolve()
    return blender.run("export/export_asset.py", {"input": p, "out_dir": Path(out).resolve(), "name": p.stem, "formats": list(formats)})


def verify_engine(package_path: str, engine: str = "unity") -> dict:
    """Import a package into a throwaway engine project and store the engine's own report in the package."""
    import importlib
    if engine not in ("unity", "unreal"):
        raise ValueError("engine must be unity or unreal")
    p = Path(package_path).resolve()
    extra = {"preview": p / "Unity" / "unity_view.png"} if engine == "unity" else {}
    report = importlib.import_module(f".adapters.{engine}", __package__).verify(p, **extra)
    jobs.write_json(p / engine.capitalize() / "engine_report.json", report)
    return report


def doctor() -> dict:
    from .adapters import ai3d, comfyui
    tools = {t: config.find_tool(t) for t in ("blender", "unity", "unreal", "aseprite", "libresprite", "claude", "ffmpeg")}
    space = shutil.disk_usage(config.ROOT)
    gpu = None
    if exe := shutil.which("nvidia-smi"):
        r = subprocess.run([exe, "--query-gpu=name,memory.total", "--format=csv,noheader"], capture_output=True, text=True)
        gpu = r.stdout.strip() or None
    need = {"generate 3D assets": bool(tools["blender"]), "generate 2D assets": True, "editable .aseprite output": bool(tools["aseprite"]), "verify in Unity": bool(tools["unity"]), "verify in Unreal": bool(tools["unreal"]),
            "run sub-agents headless": bool(tools["claude"]), "AI 3D through an API": any(ai3d.available().values()), "AI images through ComfyUI": comfyui.available()}
    return {"studio": __version__, "root": str(config.ROOT), "python": sys.version.split()[0], "tools": tools, "gpu": gpu, "free_disk_gb": round(space.free / 1e9, 1), "capabilities": need,
            "ok": bool(tools["blender"]) and space.free > 2e9}


def manifest() -> dict:
    return json.loads((config.ROOT / "STUDIO_MANIFEST.json").read_text(encoding="utf-8"))


def schemas() -> dict:
    return {f.name.removesuffix(".schema.json"): json.loads(f.read_text(encoding="utf-8")) for f in sorted((config.ROOT / "Schemas").glob("*.schema.json"))}
