"""Paths, settings and tool discovery."""
from __future__ import annotations
import glob, os, re, shutil, tomllib
from pathlib import Path

ROOT = Path(os.environ.get("ARTSTUDIO_ROOT") or Path(__file__).resolve().parent.parent)
SCRIPTS = ROOT / "Scripts"
TEMPLATES = ROOT / "Templates"
OUTPUT = Path(os.environ.get("ARTSTUDIO_OUTPUT") or ROOT / "Output")
WORKSPACE = Path(os.environ.get("ARTSTUDIO_WORKSPACE") or ROOT / "Workspace")
LOGS = WORKSPACE.parent / "Logs" if "ARTSTUDIO_WORKSPACE" in os.environ else ROOT / "Logs"


def settings() -> dict:
    cfg = tomllib.loads((ROOT / "Config" / "studio.toml").read_text(encoding="utf-8"))
    local = ROOT / "Config" / "studio.local.toml"
    if local.exists():
        for section, values in tomllib.loads(local.read_text(encoding="utf-8")).items():
            cfg.setdefault(section, {}).update(values)
    return cfg


_CANDIDATES = {
    "blender": [r"C:\Program Files\Blender Foundation\Blender *\blender.exe",
                "/Applications/Blender.app/Contents/MacOS/Blender", "/usr/bin/blender"],
    "unity": [r"C:\Program Files\Unity\Hub\Editor\*\Editor\Unity.exe",
              "/Applications/Unity/Hub/Editor/*/Unity.app/Contents/MacOS/Unity"],
    "unreal": [r"C:\Program Files\Epic Games\UE_*\Engine\Binaries\Win64\UnrealEditor-Cmd.exe"],
    "aseprite": [r"%LOCALAPPDATA%\Programs\Aseprite\aseprite.exe", r"C:\Program Files\Aseprite\aseprite.exe",
                 r"C:\Program Files (x86)\Steam\steamapps\common\Aseprite\aseprite.exe",
                 "/Applications/Aseprite.app/Contents/MacOS/aseprite"],
    "libresprite": [r"C:\Program Files\LibreSprite\libresprite.exe"],
    "claude": [r"%USERPROFILE%\.local\bin\claude.exe"],
    "ffmpeg": [],
}


def _version_key(path: str):
    return [int(n) for n in re.findall(r"\d+", path)]


def find_tool(name: str) -> str | None:
    """Env var, then config, then PATH, then known install folders (newest version wins)."""
    for value in (os.environ.get(f"ARTSTUDIO_{name.upper()}"), settings()["tools"].get(name)):
        if value:
            return value if Path(value).exists() else None
    if name not in ("unity", "unreal") and (hit := shutil.which(name)):
        return hit
    hits = [h for pattern in _CANDIDATES.get(name, []) for h in glob.glob(os.path.expandvars(pattern))]
    return max(hits, key=_version_key) if hits else None
