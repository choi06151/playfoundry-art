"""Optional ComfyUI backend for concept images. The studio works without it.

Set ARTSTUDIO_COMFYUI_URL (default http://127.0.0.1:8188). Bring your own workflow in API format: `{prompt}`, `{seed}`, `{width}`
and `{height}` inside string values are filled in.
"""
from __future__ import annotations
import json, os, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

URL = lambda: os.environ.get("ARTSTUDIO_COMFYUI_URL", "http://127.0.0.1:8188").rstrip("/")


def _get(path: str, timeout: float = 30) -> bytes:
    with urllib.request.urlopen(URL() + path, timeout=timeout) as r:
        return r.read()


def available() -> bool:
    try:
        return "system" in json.loads(_get("/system_stats", 0.6))
    except (OSError, ValueError):
        return False


def _fill(node, values):
    if isinstance(node, dict):
        return {k: _fill(v, values) for k, v in node.items()}
    if isinstance(node, list):
        return [_fill(v, values) for v in node]
    if isinstance(node, str):
        for k, v in values.items():
            if node == f"{{{k}}}":
                return v
            node = node.replace(f"{{{k}}}", str(v))
    return node


def generate(workflow: Path, out: Path, timeout: float = 600, **values) -> list[Path]:
    """Queue a workflow, wait for it, and download its images."""
    graph = _fill(json.loads(Path(workflow).read_text(encoding="utf-8")), values)
    req = urllib.request.Request(URL() + "/prompt", json.dumps({"prompt": graph}).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            pid = json.loads(r.read())["prompt_id"]
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"ComfyUI rejected the workflow: {e.read().decode(errors='replace')[:500]}") from e
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        entry = json.loads(_get(f"/history/{pid}")).get(pid)
        if entry:
            if entry.get("status", {}).get("status_str") == "error":
                raise RuntimeError(f"ComfyUI failed: {json.dumps(entry['status'])[:500]}")
            out.mkdir(parents=True, exist_ok=True); files = []
            for node in entry.get("outputs", {}).values():
                for img in node.get("images", []):
                    target = out / Path(img["filename"]).name
                    target.write_bytes(_get("/view?" + urllib.parse.urlencode({k: img[k] for k in ("filename", "subfolder", "type")}))); files.append(target)
            return files
        time.sleep(1)
    raise TimeoutError("ComfyUI did not finish in time")
