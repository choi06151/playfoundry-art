"""Import an asset package into a throwaway Unreal project and return the engine's own report. Same shape as unity.py."""
from __future__ import annotations
import json, os, re, subprocess, time
from pathlib import Path
from .. import config
from ..jobs import lock
from .blender import ToolError
from .unity import _read, _stop

SCRIPT = config.ROOT / "Adapters" / "Unreal" / "import_artstudio.py"
MARKER = "artstudio_test_project.json"
PLUGINS = ("PythonScriptPlugin", "EditorScriptingUtilities", "Interchange", "InterchangeEditor")


def find() -> str | None:
    return config.find_tool("unreal")


def version(exe: str) -> str:
    hit = re.search(r"UE_(\d+\.\d+)", str(exe))
    return hit.group(1) if hit else ""


def make_project(project_dir: Path, exe: str | None = None) -> Path:
    """Create a minimal content-only project. Refuses folders that hold something else."""
    project_dir = Path(project_dir)
    if project_dir.exists() and any(project_dir.iterdir()) and not (project_dir / MARKER).exists():
        raise ToolError(f"{project_dir} is not an Art Studio test project; refusing to touch it")
    (project_dir / "Content").mkdir(parents=True, exist_ok=True)
    (project_dir / "Config").mkdir(exist_ok=True)
    (project_dir / MARKER).write_text(json.dumps({"created_by": "artstudio/adapters/unreal.py"}), encoding="utf-8")
    project = {"FileVersion": 3, "EngineAssociation": version(exe or find() or ""), "Category": "", "Description": "Art Studio import test",
               "Plugins": [{"Name": n, "Enabled": True} for n in PLUGINS]}
    (project_dir / "UnrealTest.uproject").write_text(json.dumps(project, indent=2), encoding="utf-8")
    return project_dir


def explain(log: str) -> str:
    lines = [l.strip() for l in log.splitlines()]
    errors = [l for l in lines if re.search(r"\bError:|Fatal error|Traceback|Unhandled Exception|\w+Error: ", l)]
    return "Last log lines:\n" + "\n".join((errors or [l for l in lines if l])[-15:])


def verify(package_dir: Path, project_dir: Path | None = None, timeout: int = 1800) -> dict:
    """Import the package and return the report plus exit_code, seconds, log and report_path. ToolError means there was no report."""
    exe = find()
    if not exe:
        raise ToolError("Unreal not found. Install it with the Epic Games Launcher or set ARTSTUDIO_UNREAL to UnrealEditor-Cmd.exe.")
    package_dir = Path(package_dir).resolve()
    if not (package_dir / "Metadata" / "import.json").exists():
        raise ToolError(f"no Metadata/import.json in {package_dir}")
    project = Path(project_dir or config.WORKSPACE / "UnrealTest").resolve()
    with lock(config.WORKSPACE / "unreal_slot", timeout=timeout):
        make_project(project, exe)
        out = project / "ArtStudio"
        out.mkdir(exist_ok=True)
        report_file, log_file = out / f"{package_dir.name}.report.json", out / f"{package_dir.name}.log"
        report_file.unlink(missing_ok=True)
        # One string on purpose: Unreal parses -key="value with spaces" itself, and list quoting would wrap the whole argument instead.
        cmd = (f'"{exe}" "{project / "UnrealTest.uproject"}" -run=pythonscript -script="{SCRIPT}" -artstudioPackage="{package_dir}" -artstudioReport="{report_file}" '
               f'-abslog="{log_file}" -unattended -nop4 -nosplash -nullrhi -nosound -DDC=InstalledNoZenLocalFallback -stdout')
        start = time.monotonic()
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                env={**os.environ, "UE-LocalDataCachePath": str(project / "DerivedDataCache")})      # keep the cache out of the user's own
        try:
            code = proc.wait(timeout)
        except BaseException as e:
            _stop(proc)
            if isinstance(e, subprocess.TimeoutExpired):
                raise ToolError(f"Unreal was stopped after {timeout}s. Log: {log_file}\n{explain(_read(log_file))}") from e
            raise
    if not report_file.exists():
        raise ToolError(f"Unreal wrote no report (exit {code}). Log: {log_file}\n{explain(_read(log_file))}")
    report = json.loads(report_file.read_text(encoding="utf-8"))           # the exit code of the commandlet also counts unrelated log errors
    return report | {"exit_code": code, "seconds": round(time.monotonic() - start, 1), "log": str(log_file), "report_path": str(report_file)}
