"""The studio as an MCP server over stdio: newline-delimited JSON-RPC 2.0, no extra dependency. Long work returns a job id at once."""
from __future__ import annotations
import json, sys
from . import __version__, api

PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
STR, INT, BOOL, LIST = {"type": "string"}, {"type": "integer"}, {"type": "boolean"}, {"type": "array", "items": {"type": "string"}}
JOB = ({"job_id": STR}, ["job_id"])
SPEC = {"description": "An asset spec object (asset_spec schema) or a path to one", "type": ["object", "string"]}

# name: (function, description, properties, required, read only)
TOOLS = {
    "doctor": (api.doctor, "Installed tools, GPU, disk and what the studio can do on this machine.", {}, [], True),
    "manifest": (api.manifest, "Studio manifest: identity, version, capabilities and entry points.", {}, [], True),
    "schemas": (api.schemas, "Every JSON Schema the studio reads or writes.", {}, [], True),
    "plan_asset": (api.plan, "Validate a spec, fill defaults, list stages and missing blueprints or clips. Builds nothing.", {"spec": SPEC}, ["spec"], True),
    "generate_asset": (lambda spec, request="": api.submit(spec, request=request), "Start a job for a spec and return its job id at once. Poll job_status.", {"spec": SPEC, "request": STR}, ["spec"], False),
    "job_status": (api.status, "State, stages, issues, repairs, cost and package path of a job.", *JOB, True),
    "list_jobs": (api.list_jobs, "Recent jobs, newest first.", {"limit": INT}, [], True),
    "cancel_job": (api.cancel, "Stop a running job after its current step.", *JOB, False),
    "resume_job": (lambda job_id: api.resume(job_id, detach=True), "Continue a stopped job from its last finished stage.", *JOB, False),
    "retry_job": (lambda job_id: api.retry(job_id, detach=True), "Run a job again without its earlier automatic repairs.", *JOB, False),
    "review_asset": (lambda job_id, verdict, by="mcp client": api.review(job_id, verdict, by), "Record a visual verdict (visual_verdict schema) after looking at the package previews.",
                     {"job_id": STR, "verdict": {"type": "object"}, "by": STR}, ["job_id", "verdict"], False),
    "list_assets": (api.list_assets, "Finished packages with id, version, QA state and path.", {}, [], True),
    "validate_asset": (api.validate, "Technical QA of a model file, sprites.json or package folder.", {"path": STR}, ["path"], True),
    "rig_model": (api.rig, "Rig an existing model.", {"path": STR, "out": STR, "rig_type": {"enum": ["humanoid", "quadruped", "floating", "mechanical", "simple"]}, "blueprint": STR}, ["path", "out"], False),
    "animate_model": (api.animate, "Generate clips on a rigged .blend.", {"path": STR, "out": STR, "clips": LIST, "preset": STR, "fps": INT, "root_motion": LIST}, ["path", "out", "clips"], False),
    "pixelize_model": (api.pixelize, "Multi-directional pixel sprites from a model.", {"path": STR, "out": STR, "size": {"type": "array", "items": INT}, "directions": INT, "view": {"enum": ["side", "quarter", "isometric", "topdown"]},
                       "palette": INT, "frames": INT, "profile": STR, "clips": LIST, "ppu": INT}, ["path", "out"], False),
    "export_model": (api.export, "FBX and GLB from a .blend, checked by importing them again.", {"path": STR, "out": STR, "formats": LIST}, ["path", "out"], False),
    "verify_in_engine": (api.verify_engine, "Import a package into a throwaway Unity or Unreal project and return the engine's report. Takes minutes.", {"package_path": STR, "engine": {"enum": ["unity", "unreal"]}}, ["package_path"], False),
}


def describe() -> list[dict]:
    return [{"name": n, "description": d, "inputSchema": {"type": "object", "properties": p, "required": r, "additionalProperties": False}, "annotations": {"readOnlyHint": ro, "destructiveHint": False}}
            for n, (_, d, p, r, ro) in TOOLS.items()]


def handle(msg: dict) -> dict | None:
    """One JSON-RPC message in, one response out, or None for a notification."""
    if not isinstance(msg, dict) or "method" not in msg:
        return None if isinstance(msg, dict) and "id" in msg else _error(None, -32600, "invalid request")
    ident, method, params = msg.get("id"), msg["method"], msg.get("params") or {}
    if "id" not in msg:
        return None
    if method == "initialize":
        asked = params.get("protocolVersion")
        result = {"protocolVersion": asked if asked in PROTOCOLS else PROTOCOLS[0], "capabilities": {"tools": {}}, "serverInfo": {"name": "ai-game-art-studio", "version": __version__},
                  "instructions": "Write a spec, call plan_asset, then generate_asset, then poll job_status. Look at the Preview images before review_asset."}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": describe()}
    elif method == "tools/call":
        import jsonschema
        entry = next((t for t in describe() if t["name"] == params.get("name")), None)
        if not entry:
            return _error(ident, -32602, f"unknown tool: {params.get('name')}")
        try:
            args = params.get("arguments") or {}
            jsonschema.validate(args, entry["inputSchema"])
            data = json.loads(json.dumps(TOOLS[entry["name"]][0](**args), default=str))
            result = {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}], "structuredContent": data if isinstance(data, dict) else {"items": data}, "isError": False}
        except Exception as e:                               # the caller's model reads tool errors and can correct itself
            result = {"content": [{"type": "text", "text": getattr(e, "message", None) or str(e)}], "isError": True}
    else:
        return _error(ident, -32601, f"method not found: {method}")
    return {"jsonrpc": "2.0", "id": ident, "result": result}


def _error(ident, code, message):
    return {"jsonrpc": "2.0", "id": ident, "error": {"code": code, "message": message}}


def serve() -> int:
    out, sys.stdout = sys.stdout, sys.stderr                 # stdout carries protocol messages only
    sys.stdin.reconfigure(encoding="utf-8")
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            reply = handle(json.loads(line))
        except ValueError:
            reply = _error(None, -32700, "parse error")
        if reply is not None:
            out.write(json.dumps(reply, ensure_ascii=False) + "\n"); out.flush()
    return 0
