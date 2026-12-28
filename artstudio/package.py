"""Collect finished stage outputs into one versioned asset package with an identity, checksums and QA."""
from __future__ import annotations
import hashlib, json, os, shutil, uuid
from pathlib import Path
import jsonschema
from . import __version__, config
from .adapters import image
from .jobs import digest, lock, now, write_json

HUMAN = {**{b: b for b in ("Hips", "Spine", "Chest", "Neck", "Head")},
         **{s + b: s + b for s in ("Left", "Right") for b in ("Shoulder", "UpperArm", "LowerArm", "Hand", "UpperLeg", "LowerLeg", "Foot", "Toes")}}


def schema(name: str) -> dict:
    return json.loads((config.ROOT / "Schemas" / f"{name}.schema.json").read_text(encoding="utf-8"))


def package_dir(spec: dict) -> Path:
    return config.OUTPUT / ("Assets2D" if spec["pipeline"] == "2D" else "Assets3D") / spec["asset_name"]


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while chunk := fh.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def import_manifest(ctx, root: Path) -> dict:
    spec, res = ctx.spec, ctx.results
    m = {"schema": "artstudio/import@1", "asset": ctx.name, "asset_type": spec["asset_type"]}
    rel = lambda p: p.relative_to(root).as_posix()
    if res.get("export", {}).get("files"):
        rig = res.get("rig", {})
        m["model"] = {"files": sorted(rel(p) for p in (root / "Models").iterdir()), "humanoid": bool(rig.get("unity_humanoid")), "lod_count": spec["model"]["lod_count"],
                      "height": res["export"]["expected"]["size"][2]}
        if rig:
            m["model"]["root_bone"] = "Root"
        if rig.get("unity_humanoid"):
            m["model"]["human_bones"] = HUMAN
        tex = {k: root / "Textures" / f"{ctx.name}_{k}.png" for k in ("basecolor", "orm", "metallic_smoothness", "emission")}
        m["textures"] = {k: rel(p) for k, p in tex.items() if p.exists()}
        m["emission_strength"] = res.get("texture", {}).get("emission_strength", 0)
        m["texture_point_filter"] = spec["source"]["method"] == "voxel"
        fps = res.get("animate", {}).get("fps", 30)
        m["clips"] = [{"name": c["clip"], "take": f"{ctx.name}_Rig|{c['clip']}", "frames": c["frames"], "fps": fps, "loop": c["loop"], "root_motion": c["root_motion"], "speed": c["speed"],
                       "events": [{"time": round(e["t"] * c["seconds"], 4), "name": e["name"]} for e in c["events"]]} for c in res.get("animate", {}).get("clips", [])]
    if "sprites" in res:
        m["sprites"] = [{"set": k, "metadata": f"Sprites/{k}/sprites.json"} for k in res["sprites"]["sets"]]
    jsonschema.validate(m, schema("import_manifest"))
    return m


def assemble(runner) -> dict:
    ctx, job = runner.ctx, runner.job
    spec, target = ctx.spec, package_dir(ctx.spec)
    fingerprint = digest(spec, sorted(runner.keys.items()))
    with lock(target):
        old = None
        if target.exists():
            record = target / "Metadata" / "asset_record.json"
            if not record.exists():
                raise RuntimeError(f"{target} exists but was not made by this studio; move it or rename the asset")
            old = json.loads(record.read_text(encoding="utf-8"))
            if old.get("spec_hash") == fingerprint:
                return {"path": str(target), "version": old["version"], "asset_id": old["asset_id"], "qa": old["qa"], "unchanged": True}
        root = target.with_name(f".{target.name}-{os.getpid()}")
        shutil.rmtree(root, ignore_errors=True); root.mkdir(parents=True)
        d, name = ctx.dirs, ctx.name

        def put(src: Path, dst: str):
            if src.is_dir():
                shutil.copytree(src, root / dst, dirs_exist_ok=True)
            elif src.exists():
                (root / dst).parent.mkdir(parents=True, exist_ok=True); shutil.copy2(src, root / dst)
        if "lod" in d:
            put(d["lod"] / "model.blend", f"Source/{name}.blend")
            put((d.get("texture") or d["model"]) / "Textures", "Textures")
            put(d["export"] / "Models", "Models"); put(d["export"] / "Animations", "Animations"); put(d["preview"] / "Preview", "Preview")
        if "sprites" in d:
            for sub in ("Sprites", "Preview", "Source"):
                put(d["sprites"] / sub, sub)
        for c in ctx.results.get("animate", {}).get("clips", []):
            write_json(root / "Animations" / c["clip"] / "clip.json", c)
            put(root / "Preview" / "animation" / f"{c['clip']}.gif", f"Animations/{c['clip']}/preview.gif")
        if spec["source"].get("blueprint"):
            put(config.ROOT / spec["source"]["blueprint"], "Source/blueprint.json")
        technical = {g: ctx.results[g] for g in ("validate", "validate_sprites") if g in ctx.results}
        rank = ["PASS", "WARNING", "FAIL"]
        verdict = max((r["verdict"] for r in technical.values()), key=rank.index)
        issues = [i for r in technical.values() for i in r["issues"]]
        report = {"verdict": verdict, "issues": issues, "metrics": {k: r["metrics"] for k, r in technical.items()}, "repairs": job.data["repairs"],
                  "export_roundtrip": ctx.results.get("export", {}).get("roundtrip", []), "job_id": job.id, "created": now()}
        jsonschema.validate(json.loads(json.dumps(report, default=str)), schema("qa_report"))
        write_json(root / "QA" / "technical_report.json", report)
        write_json(root / "Metadata" / "import.json", import_manifest(ctx, root))
        write_json(root / "asset_spec.json", spec)
        qa = {"technical": verdict, "visual": "PENDING", "visual_by": None, "warnings": [f"{i['code']}: {i['message']}" for i in issues if i["severity"] == "warning"] + ctx.results.get("sprites", {}).get("warnings", [])}
        write_visual(root, qa, None)
        write_readme(root, ctx, qa, technical)
        version = old["version"] + 1 if old else 1
        record = {"schema": "artstudio/asset_record@1", "asset_id": old["asset_id"] if old else str(uuid.uuid4()), "asset_name": name, "version": version, "job_id": job.id, "created": now(),
                  "studio": {"name": "AI Game Art Studio", "version": __version__}, "tools": {"blender": Path(config.find_tool("blender") or "none").parent.name}, "spec": spec, "spec_hash": fingerprint,
                  "files": [{"path": p.relative_to(root).as_posix(), "sha256": sha(p), "bytes": p.stat().st_size} for p in sorted(root.rglob("*")) if p.is_file()],
                  "qa": qa, "state": "Needs Review", "cost": job.data["cost"], "license": "Generated by this studio from its own templates; no third-party assets"
                  if spec["source"]["method"] not in ("import", "ai3d", "image") else "Depends on the source model or image: see its terms", "seconds": round(sum(s.get("seconds") or 0 for s in job.data["stages"].values()), 1)}
        jsonschema.validate(json.loads(json.dumps(record, default=str)), schema("asset_record"))
        write_json(root / "Metadata" / "asset_record.json", record)
        from .pipeline import _rename
        if old:                                              # keep the previous version instead of overwriting it
            keep = config.OUTPUT / "Versions" / name / f"v{old['version']}"
            keep.parent.mkdir(parents=True, exist_ok=True)
            if keep.exists():
                keep = keep.with_name(f"{keep.name}-{uuid.uuid4().hex[:4]}")
            _rename(target, keep)
        _rename(root, target)
    return {"path": str(target), "version": version, "asset_id": record["asset_id"], "qa": qa}


def write_visual(root: Path, qa: dict, verdict: dict | None) -> None:
    images = [p.relative_to(root).as_posix() for p in sorted((root / "Preview").rglob("*")) if p.suffix in (".png", ".gif")]
    lines = ["# Visual QA", "", f"Verdict: **{qa['visual']}**", f"Reviewed by: {qa['visual_by'] or 'nobody yet'}", ""]
    if verdict:
        lines += [verdict["summary"], "", "| Criterion | Score (0-5) |", "|---|---|"] + [f"| {k} | {v} |" for k, v in verdict["scores"].items()] + [""]
        lines += [f"- **{i['severity']}** ({i['owner']}) {i['message']}" + (f" `{i['image']}`" if i.get("image") else "") for i in verdict["issues"]] + [""]
    else:
        lines += ["Technical checks do not judge looks. Somebody has to open the images below and record a verdict with `artstudio review`.", ""]
    lines += ["## Images", ""] + [f"- `{i}`" for i in images if i.endswith(".png")] + [f"- {sum(i.endswith('.gif') for i in images)} GIFs under `Preview/`"]
    (root / "QA").mkdir(exist_ok=True)
    (root / "QA" / "visual_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_readme(root: Path, ctx, qa, technical) -> None:
    s, m = ctx.spec, technical.get("validate", {}).get("metrics", {})
    lines = [f"# {ctx.name}", "", s["description"] or "No description.", "", f"- Type: {s['asset_type']}, pipeline {s['pipeline']}, target {s['target_engine']}", f"- Technical QA: {qa['technical']}"]
    if m:
        lines.append(f"- Triangles by LOD: {m.get('lods')}, textures: {m.get('textures')}")
    if s["animations"]:
        lines.append(f"- Clips: {', '.join(s['animations'])}")
    if "sprites" in ctx.results:
        lines.append("- Sprites: " + ", ".join(f"{k} ({v['frames']} frames, {v['colors']} colours)" for k, v in ctx.results["sprites"]["sets"].items()))
    lines += ["", "| Folder | Contents |", "|---|---|", "| `Source/` | Editable .blend or .aseprite, and the blueprint |", "| `Models/`, `Textures/`, `Animations/` | Engine-ready files |", "| `Sprites/` | Sheets, atlas and `sprites.json` |",
              "| `Metadata/` | `import.json` for engine importers, `asset_record.json` with IDs and checksums |", "| `QA/`, `Preview/` | Reports and images |"]
    (root / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def locate(info: dict) -> Path:
    """Where the version a job produced lives now: a newer version moves the older one to Output/Versions."""
    path = Path(info["path"])
    for p in (path, *sorted((config.OUTPUT / "Versions" / path.name).glob(f"v{info['version']}*"))):
        f = p / "Metadata" / "asset_record.json"
        if f.exists():
            r = json.loads(f.read_text(encoding="utf-8"))
            if (r["version"], r["asset_id"]) == (info["version"], info["asset_id"]):
                return p
    raise RuntimeError(f"version {info['version']} of {path.name} is no longer on disk")


def record_review(path: Path, verdict: dict, by: str) -> dict:
    """Attach a visual verdict to a package. A FAIL keeps the asset out of the Completed state."""
    jsonschema.validate(verdict, schema("visual_verdict"))
    file = path / "Metadata" / "asset_record.json"
    record = json.loads(file.read_text(encoding="utf-8"))
    record["qa"].update(visual=verdict["verdict"], visual_by=by)
    record["state"] = "Completed" if verdict["verdict"] != "FAIL" and record["qa"]["technical"] != "FAIL" else "Needs Review"
    write_visual(path, record["qa"], verdict); write_json(path / "QA" / "visual_verdict.json", verdict)
    for rel in ("QA/visual_report.md", "QA/visual_verdict.json"):
        p = path / rel
        record["files"] = [f for f in record["files"] if f["path"] != rel] + [{"path": rel, "sha256": sha(p), "bytes": p.stat().st_size}]
    write_json(file, record)
    return record
