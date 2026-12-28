"""Command line. Results go to stdout as JSON with --json; progress and errors go to stderr. Exit codes: 0 ok, 1 failed, 2 bad input, 3 package made but visual QA is open, 4 technical QA failed and no package was made."""
from __future__ import annotations
import argparse, json, os, sys
from pathlib import Path
from . import api


def _csv(v):
    return [x for x in v.split(",") if x]


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="artstudio", description="AI Game Art Studio")
    p.add_argument("--json", action="store_true", help="print the full result as JSON")
    s = p.add_subparsers(dest="cmd", required=True)
    s.add_parser("doctor", help="check tools, GPU and disk")
    c = s.add_parser("plan", help="show stages and missing pieces for a spec"); c.add_argument("--spec", required=True)
    c = s.add_parser("generate", help="run the whole pipeline for one or more specs"); c.add_argument("--spec", required=True, nargs="+")
    c.add_argument("--detach", action="store_true", help="return a job id at once"); c.add_argument("--allow-paid", action="store_true")
    c = s.add_parser("request", help="natural language to asset, through the orchestrator sub-agent"); c.add_argument("text"); c.add_argument("--spec-only", action="store_true")
    s.add_parser("jobs", help="list jobs")
    for name, text in (("status", "show a job"), ("cancel", "stop a running job")):
        c = s.add_parser(name, help=text); c.add_argument("job")
    for name, text in (("resume", "continue a stopped job"), ("retry", "run again without earlier repairs")):
        c = s.add_parser(name, help=text); c.add_argument("job"); c.add_argument("--detach", action="store_true")
    c = s.add_parser("review", help="record or request a visual verdict"); c.add_argument("job")
    g = c.add_mutually_exclusive_group(required=True)
    g.add_argument("--verdict-file"); g.add_argument("--auto", action="store_true", help="ask the visual-qa sub-agent"); g.add_argument("--approve", metavar="NOTE", help="approve as the user"); g.add_argument("--reject", metavar="NOTE")
    c.add_argument("--by", help="who judged; required with --verdict-file")
    c = s.add_parser("repair", help="hand open QA errors to the sub-agents that own them, then rebuild"); c.add_argument("job")
    s.add_parser("assets", help="list finished packages")
    c = s.add_parser("rig", help="rig an existing model"); c.add_argument("--input", required=True); c.add_argument("--out", required=True); c.add_argument("--type", default="humanoid"); c.add_argument("--blueprint")
    c = s.add_parser("animate", help="generate clips on a rigged .blend"); c.add_argument("--input", required=True); c.add_argument("--out", required=True)
    c.add_argument("--clips", type=_csv, default=["Idle", "Walk", "Run", "Attack", "Hit", "Death"]); c.add_argument("--preset"); c.add_argument("--fps", type=int, default=30); c.add_argument("--root-motion", type=_csv, default=[])
    c = s.add_parser("pixelize", help="pixel sprites from a model"); c.add_argument("--input", required=True); c.add_argument("--out", required=True); c.add_argument("--size", type=int, nargs="+", default=[64])
    c.add_argument("--directions", type=int, default=8); c.add_argument("--view", default="quarter", choices=["side", "quarter", "isometric", "topdown"]); c.add_argument("--palette", type=int, default=12)
    c.add_argument("--frames", type=int, default=8); c.add_argument("--profile", default="default_3tone"); c.add_argument("--clips", type=_csv)
    c = s.add_parser("validate", help="technical QA for a model, sprites.json or package"); c.add_argument("--input", required=True); c.add_argument("--budget", type=int, default=0)
    c = s.add_parser("export", help="FBX/GLB from a .blend, or engine verification of a package"); g = c.add_mutually_exclusive_group(required=True); g.add_argument("--input"); g.add_argument("--package")
    c.add_argument("--out"); c.add_argument("--engine", choices=["unity", "unreal"], default="unity")
    c = s.add_parser("clean", help="shrink the stage cache"); c.add_argument("--max-gb", type=float, default=2.0)
    s.add_parser("manifest", help="print STUDIO_MANIFEST.json"); s.add_parser("schemas", help="print every JSON Schema"); s.add_parser("mcp", help="serve the studio over MCP (stdio)")
    c = s.add_parser("_work"); c.add_argument("job"); c.add_argument("--allow-paid", action="store_true")
    return p


def _note(text: str, verdict: str) -> dict:
    n = 4 if verdict == "PASS" else 2
    return {"verdict": verdict, "summary": text, "scores": dict.fromkeys(("silhouette", "style_match", "readability", "animation"), n), "issues": []}


def agents_depth() -> int:
    return int(os.environ.get("ARTSTUDIO_AGENT_DEPTH", 0))


def _code(r: dict) -> int:
    return {"Failed": 1, "Cancelled": 1, "Needs Review": 3 if r.get("package") else 4}.get(r["state"], 0)


def run(a) -> tuple[object, int]:
    c = a.cmd
    if c == "doctor": r = api.doctor(); return r, 0 if r["ok"] else 1
    if c == "plan": r = api.plan(a.spec); return r, 1 if r["gaps"] else 0
    if c == "generate":
        fn = api.submit if a.detach else api.generate
        out = []
        for s in a.spec:                                     # one bad spec does not stop the batch
            try:
                out.append(fn(s, allow_paid=a.allow_paid))
            except (ValueError, OSError) as e:
                out.append({"spec": s, "state": "Failed", "error": str(e)})
        codes = {_code(r) for r in out}
        return (out if len(out) > 1 else out[0]), next((c for c in (1, 4, 3) if c in codes), 0)
    if c == "request":
        from . import agents
        r = agents.request(a.text, spec_only=a.spec_only); return r, 0 if r.get("ok") else 1
    if c == "jobs": return api.list_jobs(), 0
    if c == "status": return api.status(a.job), 0
    if c == "cancel": return api.cancel(a.job), 0
    if c in ("resume", "retry"): r = getattr(api, c)(a.job, detach=a.detach); return r, _code(r)
    if c == "review":
        if a.auto:
            from . import agents
            return agents.visual_review(a.job), 0
        if a.verdict_file and not a.by:
            raise ValueError("--verdict-file needs --by, e.g. --by \"visual-qa agent\": a verdict must say who gave it")
        if not a.verdict_file and agents_depth():
            raise ValueError("--approve and --reject are for people; an agent records a visual-qa verdict with --verdict-file and --by")
        v = json.loads(Path(a.verdict_file).read_text(encoding="utf-8")) if a.verdict_file else _note(a.approve or a.reject, "PASS" if a.approve else "FAIL")
        return api.review(a.job, v, a.by or "user"), 0
    if c == "repair":
        from . import agents
        r = agents.repair(a.job); return r, _code(r)
    if c == "assets": return api.list_assets(), 0
    if c == "rig": return api.rig(a.input, a.out, a.type, a.blueprint), 0
    if c == "animate": return api.animate(a.input, a.out, a.clips, a.preset, a.fps, a.root_motion), 0
    if c == "pixelize":
        r = api.pixelize(a.input, a.out, (a.size * 2)[:2], a.directions, a.view, a.palette, a.frames, a.profile, a.clips); return r, 1 if r["qa"]["verdict"] == "FAIL" else 0
    if c == "validate":
        r = api.validate(a.input, **({"budget": a.budget} if a.budget else {})); return r, 1 if r["verdict"] == "FAIL" else 0
    if c == "export":
        if a.package: r = api.verify_engine(a.package, a.engine); return r, 0 if r.get("ok") else 1
        if not a.out: raise ValueError("--out is required with --input")
        r = api.export(a.input, a.out); return r, 1 if r["verdict"] == "FAIL" else 0
    if c == "clean":
        from .pipeline import prune_cache
        return prune_cache(a.max_gb), 0
    if c == "manifest": return api.manifest(), 0
    if c == "schemas": return api.schemas(), 0
    if c == "_work":
        from .jobs import Job
        from .pipeline import Runner
        return {"state": Runner(Job(a.job), a.allow_paid).run()["state"]}, 0


def show(cmd: str, r) -> str:
    """Short human output; anything without a special case is JSON."""
    if isinstance(r, dict) and "job_id" in r and "stages" in r:
        lines = [f"{r['asset']}  {r['state']}  {r['job_id']}"] + ([f"  {r['error']}"] if r["error"] else [])
        lines += [f"  {k:<17}{v['state']:<8}{'cached' if v.get('cached') else str(v.get('seconds') or '') + 's':<9}{v['agent']}" for k, v in r["stages"].items()]
        lines += [f"  repair {x['round']}: {x['code']} -> {x['action']}" for x in r["repairs"]] + [f"  {i['severity']}: {i['code']} {i['message']}" for i in r["issues"]]
        if r["package"]: lines.append(f"  package v{r['package']['version']}: {r['package']['path']}  technical {r['package']['qa']['technical']}, visual {r['package']['qa']['visual']}")
        return "\n".join(lines)
    if cmd == "doctor":
        return "\n".join([f"Studio {r['studio']}  Python {r['python']}  GPU {r['gpu'] or 'not detected'}  free disk {r['free_disk_gb']} GB"] + [f"  {k:<12}{v or 'not found'}" for k, v in r["tools"].items()] + [f"  {'yes' if v else 'no ':<5}{k}" for k, v in r["capabilities"].items()])
    if cmd in ("jobs", "assets"):
        return "\n".join("  ".join(str(x.get(k, "")) for k in (("id", "state", "updated") if cmd == "jobs" else ("name", "version", "state", "path"))) for x in r) or "none"
    if isinstance(r, list) and r and "stages" in r[0]:
        return "\n".join(show(cmd, x) for x in r)
    return json.dumps(r, indent=2, ensure_ascii=False, default=str)


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    a = parser().parse_args(argv)
    if a.cmd == "mcp":
        from .mcp_server import serve
        return serve()
    try:
        result, code = run(a)
    except (ValueError, FileNotFoundError) as e:
        print(f"error: {e}", file=sys.stderr); return 2
    except Exception as e:
        print(f"error: {e}", file=sys.stderr); return 1
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str) if a.json else show(a.cmd, result))
    return code
