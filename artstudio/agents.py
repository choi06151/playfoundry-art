"""Headless sub-agents through the Claude CLI. The studio works without this module; it automates what a person or an interactive session does.

An agent's word is never the result: every claim is checked against job files afterwards. Each call has a cost ceiling (limits.max_agent_cost_usd).
"""
from __future__ import annotations
import json, os, subprocess
from pathlib import Path
from . import api, config, jobs, package, spec as specs

STUDIO_CLI = ["Bash(uv run artstudio *)"]
EDIT = ["Read", "Write", "Edit", "Glob", "Grep"]
REQUEST = {"type": "object", "required": ["spec_path", "job_ids", "summary", "unverified"], "additionalProperties": False, "properties": {
    "spec_path": {"type": "string"}, "job_ids": {"type": "array", "items": {"type": "string"}}, "summary": {"type": "string"}, "unverified": {"type": "array", "items": {"type": "string"}}}}
REPAIR = {"type": "object", "required": ["changed_files", "summary"], "additionalProperties": False, "properties": {"changed_files": {"type": "array", "items": {"type": "string"}}, "summary": {"type": "string"}}}


class AgentError(RuntimeError):
    pass


def call(agent: str, prompt: str, schema: dict, tools=("Read", "Glob", "Grep"), allowed=(), timeout: int = 900, job: jobs.Job | None = None, bill: dict | None = None) -> dict:
    """Run one registered agent (.claude/agents/<agent>.md) and return its schema-checked JSON. The cost goes to the job, or to bill when no job exists yet."""
    exe = config.find_tool("claude")
    if not exe:
        raise AgentError("the Claude CLI is not installed; run the role in an interactive session, or use `artstudio review --approve/--reject`")
    cfg = config.settings()
    cmd = [exe, "-p", "--agent", agent, "--output-format", "json", "--json-schema", json.dumps(schema), "--max-budget-usd", str(cfg["limits"]["max_agent_cost_usd"]),
           "--no-session-persistence", "--strict-mcp-config", "--permission-mode", "acceptEdits" if "Write" in tools else "default", "--tools", ",".join(tools)]
    if allowed:
        cmd += ["--allowedTools", *allowed]
    if cfg["agents"].get("model"):
        cmd += ["--model", cfg["agents"]["model"]]
    env = {**os.environ, "ARTSTUDIO_AGENT_DEPTH": str(depth() + 1)}
    if depth() >= 2:
        raise AgentError("agents may not call agents more than two levels deep")
    try:
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, cwd=config.ROOT, env=env)
    except subprocess.TimeoutExpired:
        raise AgentError(f"{agent} did not finish in {timeout}s")
    try:
        out = json.loads(r.stdout)
        out = out[-1] if isinstance(out, list) else out
    except ValueError:
        raise AgentError(f"{agent} returned no JSON (exit {r.returncode}): {(r.stderr or r.stdout)[-600:]}")
    usage, cost = out.get("usage", {}), out.get("total_cost_usd") or 0
    spent = {"agent_usd": cost, "input_tokens": sum(usage.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")), "output_tokens": usage.get("output_tokens") or 0}
    if bill is not None:
        bill.update(spent)
    if job:
        job.data["agents"].append({"agent": agent, "time": jobs.now(), "cost_usd": cost, "seconds": round((out.get("duration_ms") or 0) / 1000, 1), "ok": not out.get("is_error")})
        job.add_cost(**spent)
        job.event("agent", f"{agent} finished", cost_usd=cost)
    if out.get("is_error") or not isinstance(out.get("structured_output"), dict):
        raise AgentError(f"{agent} failed: {out.get('subtype')}: {str(out.get('result'))[:600]}")
    return out["structured_output"]


def depth() -> int:
    return int(os.environ.get("ARTSTUDIO_AGENT_DEPTH", 0))


def request(text: str, spec_only: bool = False) -> dict:
    """Natural language to a spec (spec_only) or to a finished package, through the orchestrator."""
    if spec_only:
        have = sorted(p.relative_to(config.ROOT).as_posix() for p in config.TEMPLATES.glob("*/*.json"))
        styles = sorted(p.stem for p in (config.ROOT / "StyleProfiles").glob("*.json"))
        schema = {"type": "object", "required": ["spec"], "additionalProperties": False, "properties": {"spec": {"type": "object"}}}
        prompt = (f"Write the asset spec for this request. Follow Schemas/asset_spec.schema.json (read it). Do not build anything.\nExisting blueprints: {have}\nStyle profiles: {styles}\n"
                  f"Set only what the request states or clearly implies; the studio fills and records defaults. Leave out `source.blueprint` when none of the existing ones is this asset.\n\nRequest:\n{text}")
        bill = {}
        raw = call("orchestrator", prompt, schema, timeout=300, bill=bill)["spec"]
        specs.validate(raw)
        path = config.ROOT / "Specs" / f"{raw['asset_name']}.json"
        if path.exists() and json.loads(path.read_text(encoding="utf-8")) != raw:
            path = config.WORKSPACE / "Specs" / path.name       # an existing spec is somebody's file
        jobs.write_json(path, raw)
        try:
            return {"ok": True, "spec_path": str(path), "spec": raw, "gaps": api.plan(raw)["gaps"], "cost": bill}
        except specs.SpecError as e:
            return {"ok": True, "spec_path": str(path), "spec": raw, "gaps": [str(e)], "cost": bill}
    before = {j["id"] for j in api.list_jobs(10**6)}
    prompt = f"Handle this asset request end to end, as your instructions describe. Finish only when a job has produced a package, or the retry limit is reached.\n\nRequest:\n{text}"
    bill = {}
    r = call("orchestrator", prompt, REQUEST, bill=bill, tools=("Agent", "Bash", *EDIT), allowed=STUDIO_CLI, timeout=config.settings()["limits"]["job_timeout_sec"])
    made = [api.status(j) for j in r["job_ids"] if j not in before and (config.WORKSPACE / "Jobs" / j / "job.json").exists()]
    done = [j for j in made if j["package"]]
    return {**r, "ok": bool(done), "cost": bill, "jobs": made, "packages": [j["package"] for j in done], "claimed_but_missing": [j for j in r["job_ids"] if j not in {m["job_id"] for m in made}]}


def visual_review(job_id: str) -> dict:
    """The visual-qa agent opens the preview images and its verdict is recorded on the package."""
    job = jobs.Job(job_id)
    if not job.data.get("package"):
        raise RuntimeError(f"{job_id} has no package to review")
    root = package.locate(job.data["package"])
    images = [p for p in sorted((root / "Preview").rglob("*.png")) if p.name.endswith("sheet.png") or p.stem.startswith("reference") or p.parent.name == "scene"]
    prompt = (f"Judge this asset. Spec: {root / 'asset_spec.json'}\nOpen every one of these images:\n" + "\n".join(map(str, images))
              + "\nSheets are read left to right in time; each animation row is one clip. In sprite sheets each row is one clip and one direction.")
    verdict = call("visual-qa", prompt, _plain(json.loads((config.ROOT / "Schemas/visual_verdict.schema.json").read_text(encoding="utf-8"))), timeout=600, job=job)
    return api.review(job_id, verdict, by="visual-qa agent")


def repair(job_id: str) -> dict:
    """Hand each open error to the agent that owns it, rebuild, check again. Stops at limits.max_repair_attempts rounds."""
    limit = config.settings()["limits"]["max_repair_attempts"]
    for n in range(1, limit + 1):
        job = jobs.Job(job_id); root = job.data.get("package") and package.locate(job.data["package"])
        issues = [i for i in job.data["issues"] if i["severity"] == "error"]
        verdict = root / "QA" / "visual_verdict.json" if root else None
        if not issues and verdict and verdict.exists():
            v = json.loads(verdict.read_text(encoding="utf-8"))
            issues = [i for i in v["issues"] if i["severity"] != "info"] if v["verdict"] == "FAIL" else []
        if not issues:
            break
        for owner in sorted({i["owner"] for i in issues}):
            mine = [i for i in issues if i["owner"] == owner]
            src = job.data["spec"]["source"].get("blueprint")
            r = call(owner, f"Repair {job.data['asset']} (job {job_id}). Fix the cause in the source data, never the check or its threshold. Blueprint: {src}. Images are relative to {root or job.dir}. Do not run the job; the studio rebuilds it afterwards.\nIssues:\n"
                     + json.dumps(mine, ensure_ascii=False, indent=1), REPAIR, tools=("Bash", *EDIT), allowed=STUDIO_CLI, job=job)
            job.data["repairs"].append({"round": n, "time": jobs.now(), "code": "AGENT", "agent": owner, "stage": "source", "action": r["summary"]}); job.save()
        state = api.resume(job_id)
        if state["package"] and state["package"]["qa"]["visual"] == "PENDING":
            visual_review(job_id)
    return api.status(job_id)


def _plain(schema: dict) -> dict:
    return {k: v for k, v in schema.items() if not k.startswith("$")}
