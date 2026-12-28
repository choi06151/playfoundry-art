"""Text or image to 3D through a paid API. Off by default.

Three locks must all be open: the provider's key in the environment, limits.max_api_cost_usd above 0, and allow_paid on the call.
A provider is a class with estimate_usd, create, poll. Adding one does not touch the pipeline.
Request fields follow the providers' published docs as of 2026-12-24 (Docs/Research/03-*.md). No live call has been made.
"""
from __future__ import annotations
import base64, json, mimetypes, os, time, urllib.error, urllib.request
from pathlib import Path
from .. import config


class PaidCallRefused(PermissionError):
    pass


def http(method: str, url: str, key: str, body: dict | None = None, timeout: float = 60) -> dict:
    req = urllib.request.Request(url, json.dumps(body).encode() if body is not None else None, {"Authorization": f"Bearer {key}", "Content-Type": "application/json", "User-Agent": "artstudio"}, method=method)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 3:
                time.sleep(min(60, float(e.headers.get("Retry-After") or 5))); continue
            raise RuntimeError(f"{url} returned {e.code}: {e.read().decode(errors='replace')[:400]}") from e


def data_uri(path: Path) -> str:
    return f"data:{mimetypes.guess_type(path.name)[0] or 'image/png'};base64,{base64.b64encode(path.read_bytes()).decode()}"


class Meshy:
    env, base = "MESHY_API_KEY", "https://api.meshy.ai/openapi/v2"
    estimate_usd = 0.80

    def create(self, key, spec, image: Path | None) -> str:
        body = {"ai_model": "latest", "should_texture": True, "texture_model": "latest", "target_polycount": spec["model"]["polygon_budget"], "topology": "triangle", "target_formats": ["glb"]}
        if spec["rig"]["type"] == "humanoid":
            body["pose_mode"] = "t-pose"
        path = "/image-to-3d" if image else "/text-to-3d"
        body |= {"image_url": data_uri(image)} if image else {"prompt": f"{spec['description']}, {spec['art_style']}"[:600]}
        return http("POST", self.base + path, key, body)["id"]

    def poll(self, key, task):
        t = http("GET", f"{self.base}/tasks/{task}", key)
        state = {"SUCCEEDED": "done", "FAILED": "failed", "CANCELED": "failed"}.get(t["status"], "running")
        return state, (t.get("output") or {}).get("model_urls", {}).get("glb"), (t.get("task_error") or {}).get("message", "")


class Tripo:
    env, base = "TRIPO_API_KEY", "https://openapi.tripo3d.ai/v3"
    estimate_usd = 0.60

    def create(self, key, spec, image: Path | None) -> str:
        body = {"model": "v3.1-20260211", "face_limit": spec["model"]["polygon_budget"], "texture": True, "pbr": True}
        if image:
            raise NotImplementedError("Tripo image input needs the multipart /files upload, which is not implemented; use Meshy or a text prompt")
        return http("POST", self.base + "/generation/text-to-model", key, body | {"prompt": f"{spec['description']}, {spec['art_style']}"[:1000]})["data"]["task_id"]

    def poll(self, key, task):
        t = http("GET", f"{self.base}/tasks/{task}", key)["data"]
        state = {"success": "done", **dict.fromkeys(("failed", "cancelled", "banned", "expired"), "failed")}.get(t["status"], "running")
        return state, (t.get("output") or {}).get("model_url"), t.get("error_message") or ""


PROVIDERS = {"meshy": Meshy, "tripo": Tripo}


def available() -> dict[str, bool]:
    return {n: bool(os.environ.get(p.env)) for n, p in PROVIDERS.items()}


def generate(provider: str, spec: dict, out: Path, allow_paid: bool, cancelled=lambda: False) -> tuple[Path, float]:
    p = PROVIDERS[provider]()
    cap = config.settings()["limits"]["max_api_cost_usd"]
    if not allow_paid or cap < p.estimate_usd:
        raise PaidCallRefused(f"{provider} costs about ${p.estimate_usd:.2f} per model. Set limits.max_api_cost_usd (now {cap}) and pass --allow-paid, or use a blueprint instead.")
    key = os.environ.get(p.env)
    if not key:
        raise PaidCallRefused(f"set {p.env} in the environment")
    image = next((config.ROOT / r for r in spec["references"] if (config.ROOT / r).is_file()), None)
    task = p.create(key, spec, image)
    (out / "task.json").write_text(json.dumps({"provider": provider, "task": task}), encoding="utf-8")
    deadline = time.monotonic() + 1500
    while time.monotonic() < deadline:
        if cancelled():
            raise RuntimeError(f"cancelled while {provider} task {task} was running; the provider may still charge for it")
        state, url, error = p.poll(key, task)
        if state == "failed":
            raise RuntimeError(f"{provider} task {task} failed: {error}")
        if state == "done":
            target = out / "ai_model.glb"
            with urllib.request.urlopen(url, timeout=300) as r:
                target.write_bytes(r.read())
            return target, p.estimate_usd
        time.sleep(5)
    raise TimeoutError(f"{provider} task {task} did not finish in 25 minutes")
