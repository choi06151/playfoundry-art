"""Import an asset package into a throwaway Unity project and return the engine's own report.

Never point this at a user's project: verify() only opens projects that make_project() created.
"""
from __future__ import annotations
import json, os, re, subprocess, time
from pathlib import Path
from .. import config
from ..jobs import lock
from .blender import ToolError

IMPORTER = config.ROOT / "Adapters" / "Unity" / "com.artstudio.importer"
METHOD = "ArtStudio.Importer.ArtStudioImporter.ImportFromCommandLine"
MARKER = "artstudio_test_project.json"
MODULES = ("animation", "imageconversion", "imgui", "jsonserialize", "physics", "ui", "uielements")

ATLAS_V2 = 5            # SpritePackerMode.SpriteAtlasV2: without it Unity never packs, so the atlas could not be verified
EDITOR_SETTINGS = f"""%YAML 1.1
%TAG !u! tag:unity3d.com,2011:
--- !u!159 &1
EditorSettings:
  m_SerializationMode: 2
  m_SpritePackerMode: {ATLAS_V2}
"""

# Unity's own templates use linear colour; a bare project falls back to gamma, where lit colours wash out.
PLAYER_SETTINGS = """%YAML 1.1
%TAG !u! tag:unity3d.com,2011:
--- !u!129 &1
PlayerSettings:
  m_ActiveColorSpace: 1
"""

URP_SETUP = """// Written by artstudio/adapters/unity.py: makes URP the active pipeline of this test project.
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

static class ArtStudioUrpSetup
{
    // Not [InitializeOnLoad]: URP cannot load its own textures until the first import has finished.
    static void Run()
    {
        Apply();
        ArtStudio.Importer.ArtStudioImporter.ImportFromCommandLine();
    }

    static void Apply()
    {
        if (GraphicsSettings.defaultRenderPipeline != null) return;
        const string path = "Assets/Settings/URP.asset";
        var asset = AssetDatabase.LoadAssetAtPath<UniversalRenderPipelineAsset>(path);
        if (asset == null)
        {
            System.IO.Directory.CreateDirectory("Assets/Settings");
            var data = ScriptableObject.CreateInstance<UniversalRendererData>();
            AssetDatabase.CreateAsset(data, "Assets/Settings/URP_Renderer.asset");
            asset = UniversalRenderPipelineAsset.Create(data);
            AssetDatabase.CreateAsset(asset, path);
        }
        GraphicsSettings.defaultRenderPipeline = asset;
        AssetDatabase.SaveAssets();
    }
}
"""


def find() -> str | None:
    return config.find_tool("unity")


def version(exe: str) -> str:
    """The Hub names the install folder after the version."""
    hit = re.search(r"\d+\.\d+\.\d+[abfp]\d+", str(exe).replace("\\", "/"))
    return hit.group(0) if hit else ""


def _package_ref(packages_dir: Path) -> str:
    """file: reference to the importer, relative when possible so that spaces and non-ASCII parents never appear in it."""
    try:
        return "file:" + os.path.relpath(IMPORTER, packages_dir).replace("\\", "/")
    except ValueError:                                  # another drive
        return "file:" + IMPORTER.as_posix()


def _urp_version(exe: str) -> str:
    found = Path(exe).parent / "Data/Resources/PackageManager/BuiltInPackages/com.unity.render-pipelines.universal/package.json"
    if not found.exists():
        raise ToolError(f"this Unity install has no bundled URP package: {found}")
    return json.loads(found.read_text(encoding="utf-8-sig"))["version"]


def _write(path: Path, text: str) -> None:
    if not path.exists() or path.read_text(encoding="utf-8") != text:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def make_project(project_dir: Path, urp: bool = False, exe: str | None = None) -> Path:
    """Create or refresh a minimal project. Refuses folders that hold something else."""
    project_dir = Path(project_dir)
    if project_dir.exists() and any(project_dir.iterdir()) and not (project_dir / MARKER).exists():
        raise ToolError(f"{project_dir} is not an Art Studio test project; refusing to touch it")
    exe = exe or find()
    deps = {"com.artstudio.importer": _package_ref(project_dir / "Packages"), "com.unity.2d.sprite": "1.0.0"}
    if urp:
        if not exe:
            raise ToolError("Unity not found, so the URP version is unknown.")
        deps["com.unity.render-pipelines.universal"] = _urp_version(exe)
    deps |= {f"com.unity.modules.{m}": "1.0.0" for m in MODULES}
    (project_dir / "Assets").mkdir(parents=True, exist_ok=True)
    _write(project_dir / MARKER, json.dumps({"created_by": "artstudio/adapters/unity.py", "urp": urp}, indent=2))
    _write(project_dir / "Packages" / "manifest.json", json.dumps({"dependencies": deps}, indent=2, ensure_ascii=False))
    if exe and version(exe) and not (project_dir / "ProjectSettings" / "ProjectVersion.txt").exists():
        _write(project_dir / "ProjectSettings" / "ProjectVersion.txt", f"m_EditorVersion: {version(exe)}\n")
    editor = project_dir / "ProjectSettings" / "EditorSettings.asset"
    if editor.exists():
        _write(editor, re.sub(r"m_SpritePackerMode: \d+", f"m_SpritePackerMode: {ATLAS_V2}", editor.read_text(encoding="utf-8")))
    else:
        _write(editor, EDITOR_SETTINGS)
    player = project_dir / "ProjectSettings" / "ProjectSettings.asset"
    _write(player, re.sub(r"m_ActiveColorSpace: \d", "m_ActiveColorSpace: 1", player.read_text(encoding="utf-8")) if player.exists() else PLAYER_SETTINGS)
    if urp:
        _write(project_dir / "Assets" / "Editor" / "ArtStudioUrpSetup.cs", URP_SETUP)
    return project_dir


def explain(log: str) -> str:
    """The lines of a Unity log that say why a run failed."""
    lines = log.splitlines()
    compile_errors = list(dict.fromkeys(l.strip() for l in lines if re.search(r"error CS\d+", l)))
    if compile_errors:
        return "C# compile errors:\n" + "\n".join(compile_errors[:15])
    if re.search(r"No valid Unity Editor licen[sc]e|com\.unity\.editor\.headless.* was not found|No ULF license found", log, re.I):
        return "Unity has no usable licence. Open Unity Hub, sign in and activate a licence, then run this again."
    if "It looks like another Unity instance is running with this project open" in log:
        return "The test project is open in another Unity editor. Close that editor window first."
    packages = [l.strip() for l in lines if re.search(r"An error occurred while resolving packages|Package .* (?:cannot be found|not found)|Project has invalid dependencies", l)]
    if packages:
        at = next(i for i, l in enumerate(lines) if l.strip() == packages[0])
        return "Package Manager error:\n" + "\n".join(l.rstrip() for l in lines[at:at + 8])
    errors = [l.strip() for l in lines if re.search(r"Exception|\berror\b|Aborting batchmode|Crash!!!", l) and "Licensing" not in l]
    return "Last log lines:\n" + "\n".join((errors or [l for l in lines if l.strip()])[-15:])


def _free(project_dir: Path) -> None:
    """Unity keeps Temp/UnityLockfile open while an editor has the project. A leftover file from a crash is not locked."""
    held = project_dir / "Temp" / "UnityLockfile"
    try:
        if held.exists():
            with open(held, "r+b"):
                pass
    except PermissionError as e:
        raise ToolError(f"{project_dir} is open in another Unity editor. Close that window first.") from e


def _stop(proc: subprocess.Popen) -> None:
    """End only the Unity process started here, with its own children."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    else:
        proc.kill()
    proc.wait(30)


def verify(package_dir: Path, project_dir: Path | None = None, timeout: int = 900, urp: bool = False, preview: Path | None = None) -> dict:
    """Import the package and return Unity's report plus exit_code, seconds, log and report_path.

    A failed check gives ok=False. ToolError means Unity never produced a report. preview renders a PNG of the prefab and needs a GPU.
    """
    exe = find()
    if not exe:
        raise ToolError("Unity not found. Install an editor with Unity Hub or set ARTSTUDIO_UNITY to Unity.exe.")
    package_dir = Path(package_dir).resolve()
    if not (package_dir / "Metadata" / "import.json").exists():
        raise ToolError(f"no Metadata/import.json in {package_dir}")
    project = Path(project_dir or config.WORKSPACE / ("UnityTestURP" if urp else "UnityTest")).resolve()
    with lock(config.WORKSPACE / "unity_slot", timeout=timeout):        # one Unity process at a time
        make_project(project, urp, exe)
        _free(project)
        out = project / "ArtStudio"
        out.mkdir(exist_ok=True)
        report_file, log_file = out / f"{package_dir.name}.report.json", out / f"{package_dir.name}.log"
        report_file.unlink(missing_ok=True)
        cmd = [exe, "-batchmode", "-projectPath", str(project), "-logFile", str(log_file), "-executeMethod", "ArtStudioUrpSetup.Run" if urp else METHOD,
               "-artstudioPackage", str(package_dir), "-artstudioReport", str(report_file)]
        cmd += ["-artstudioPreview", str(Path(preview).resolve())] if preview else ["-nographics"]
        start = time.monotonic()
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            code = proc.wait(timeout)
        except BaseException as e:
            _stop(proc)
            if isinstance(e, subprocess.TimeoutExpired):
                raise ToolError(f"Unity was stopped after {timeout}s. Log: {log_file}\n{explain(_read(log_file))}") from e
            raise
    if not report_file.exists():
        raise ToolError(f"Unity wrote no report (exit {code}). Log: {log_file}\n{explain(_read(log_file))}")
    report = json.loads(report_file.read_text(encoding="utf-8-sig"))
    report["ok"] = bool(report.get("ok")) and code == 0
    if urp and report.get("render_pipeline") != "UniversalRenderPipelineAsset":
        report |= {"ok": False, "error": f"URP was requested but the active pipeline is {report.get('render_pipeline')}"}
    return report | {"exit_code": code, "seconds": round(time.monotonic() - start, 1), "log": str(log_file), "report_path": str(report_file)}


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.exists() else "(no log file)"
