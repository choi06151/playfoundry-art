"""Run Scripts/**.py inside headless Blender and return their JSON result. One Blender runs at a time per machine workspace."""
from __future__ import annotations
import json, os, subprocess, tempfile, time
from pathlib import Path
from .. import config
from ..jobs import lock


class ToolError(RuntimeError):
    pass


class Cancelled(RuntimeError):
    pass


def run(script: str, args: dict, blend: Path | None = None, timeout: int | None = None, log: Path | None = None,
        cancelled=lambda: False) -> dict:
    """script is relative to Scripts/. args are passed as JSON. The script must call bl_common.finish()."""
    exe = config.find_tool("blender")
    if not exe:
        raise ToolError("Blender not found. Install it or set ARTSTUDIO_BLENDER.")
    limits = config.settings()["limits"]
    config.WORKSPACE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=config.WORKSPACE, prefix="bl_") as tmp:
        arg_file, result_file = Path(tmp) / "args.json", Path(tmp) / "result.json"
        arg_file.write_text(json.dumps(args, default=str), encoding="utf-8")
        cmd = [exe, "--background", "--factory-startup", "--python-exit-code", "3"]
        if blend:
            cmd.insert(3, str(blend))
        cmd += ["--python", str(config.SCRIPTS / script), "--", "--args", str(arg_file), "--result", str(result_file)]
        start = time.monotonic()
        with lock(config.ROOT / "Workspace" / "blender_slot"):  # one slot per install, also for tests with their own workspace
            limit = timeout or limits["stage_timeout_sec"]
            out_file = Path(tmp) / "out.txt"
            with open(out_file, "wb") as sink:
                proc = subprocess.Popen(cmd, stdout=sink, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
                start = time.monotonic()
                try:
                    while proc.poll() is None:
                        if cancelled():
                            raise Cancelled(script)
                        if time.monotonic() - start > limit:
                            raise ToolError(f"{script} timed out after {limit:.0f}s")
                        time.sleep(0.05)
                finally:
                    if proc.poll() is None:
                        proc.kill(); proc.wait()
            output = out_file.read_text(encoding="utf-8", errors="replace")
        if log:
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text(" ".join(cmd) + "\n" + output, encoding="utf-8")
        if proc.returncode or not result_file.exists():
            tail = "\n".join(output.strip().splitlines()[-15:])
            raise ToolError(f"{script} failed (exit {proc.returncode})\n{tail}")
        result = json.loads(result_file.read_text(encoding="utf-8"))
        result["seconds"] = round(time.monotonic() - start, 2)
        return result
