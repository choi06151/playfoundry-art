"""Job state: one folder per job with an atomic state file, event log and per-stage checkpoints."""
from __future__ import annotations
import hashlib, importlib, json, os, time, uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from . import config

STATES = ("Pending", "Planning", "Generating", "Validating", "Repairing", "Completed", "Failed", "Needs Review", "Cancelled")


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def digest(*parts) -> str:
    """Stable hash of JSON values and file contents (Path arguments hash the file or the folder)."""
    h = hashlib.sha256()
    for part in parts:
        if isinstance(part, Path):
            files = sorted(p for p in part.rglob("*") if p.is_file()) if part.is_dir() else [part]
            for f in files:
                if "__pycache__" not in f.parts:
                    h.update(f.name.encode()); h.update(f.read_bytes() if f.exists() else b"missing")
        else:
            h.update(json.dumps(part, sort_keys=True, default=str).encode())
    return h.hexdigest()[:16]


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    for attempt in range(20):          # Windows: a reader or antivirus can hold the target briefly
        try:
            return os.replace(tmp, path)
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.05)


def _notify(event: dict) -> None:
    """Pass job events to an outside system. Off unless [integration] event_hook = "module:function" is set; a broken hook never stops a job."""
    hook = config.settings().get("integration", {}).get("event_hook")
    if not hook:
        return
    try:
        module, _, name = hook.partition(":")
        getattr(importlib.import_module(module), name)(event)
    except Exception as e:
        with open(config.LOGS / "integration_errors.log", "a", encoding="utf-8") as fh:
            fh.write(f"{now()} {hook}: {type(e).__name__}: {e}\n")


class Job:
    def __init__(self, job_id: str):
        self.id = job_id
        self.dir = config.WORKSPACE / "Jobs" / job_id
        self.state_path = self.dir / "job.json"
        if not self.state_path.exists():
            raise FileNotFoundError(f"job not found: {job_id}")
        self.data = json.loads(self.state_path.read_text(encoding="utf-8"))

    @classmethod
    def create(cls, spec: dict, request: str = "") -> "Job":
        job_id = f"{datetime.now():%Y%m%d-%H%M%S}-{spec['asset_name']}-{uuid.uuid4().hex[:4]}"
        folder = config.WORKSPACE / "Jobs" / job_id
        folder.mkdir(parents=True)
        write_json(folder / "job.json", {
            "id": job_id, "asset": spec["asset_name"], "state": "Pending", "created": now(), "updated": now(),
            "request": request, "spec": spec, "stages": {}, "issues": [], "repairs": [], "agents": [],
            "cost": {"api_usd": 0.0, "agent_usd": 0.0, "input_tokens": 0, "output_tokens": 0}, "error": None})
        job = cls(job_id)
        job.event("job", "created")
        return job

    @staticmethod
    def list() -> list[dict]:
        out = []
        for path in sorted((config.WORKSPACE / "Jobs").glob("*/job.json"), reverse=True):
            d = json.loads(path.read_text(encoding="utf-8"))
            out.append({k: d[k] for k in ("id", "asset", "state", "updated")})
        return out

    @property
    def cancel_flag(self) -> Path:
        return self.dir / "cancel"

    def cancelled(self) -> bool:
        return self.cancel_flag.exists()

    def save(self) -> None:
        self.data["updated"] = now()
        write_json(self.state_path, self.data)

    def set_state(self, state: str, error: str | None = None) -> None:
        assert state in STATES, state
        self.data["state"], self.data["error"] = state, error
        self.event("state", state, error=error)
        self.save()

    def event(self, kind: str, message: str, **extra) -> None:
        line = json.dumps({"time": now(), "job": self.id, "kind": kind, "message": message, **extra}, ensure_ascii=False, default=str)
        config.LOGS.mkdir(parents=True, exist_ok=True)
        for target in (self.dir / "events.jsonl", config.LOGS / "studio.jsonl"):
            with open(target, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        _notify(json.loads(line))

    def add_cost(self, **amounts) -> None:
        for key, value in amounts.items():
            self.data["cost"][key] = round(self.data["cost"].get(key, 0) + value, 6)
        self.save()


def _alive(pid: int) -> bool:
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        handle = k.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        code = ctypes.c_ulong()
        k.GetExitCodeProcess(handle, ctypes.byref(code)); k.CloseHandle(handle)
        return code.value == 259
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


@contextmanager
def lock(target: Path, timeout: float = 900):
    """Single-writer lock beside a file, so two agents never write one .blend at once. Stale locks are reclaimed."""
    path = Path(f"{target}.lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode()); os.close(fd)
            break
        except (FileExistsError, PermissionError):
            try:
                pid = int(path.read_text() or 0)
                if pid and not _alive(pid):
                    path.unlink(missing_ok=True)
                    continue
            except (ValueError, OSError):
                pass
            if time.monotonic() > deadline:
                raise TimeoutError(f"locked by another process: {path}")
            time.sleep(0.1)
    try:
        yield
    finally:
        for attempt in range(100):                         # Windows: a waiting process may be reading the file right now
            try:
                path.unlink(missing_ok=True); break
            except PermissionError:
                time.sleep(0.02)
