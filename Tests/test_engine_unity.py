"""Unity adapter: project creation, error messages and the schema contract without Unity, then one real import."""
import json, re
from pathlib import Path
import jsonschema, numpy as np, pytest
from artstudio import config
from artstudio.adapters import unity
from artstudio.adapters.blender import ToolError
from artstudio.pixel import ops

EXE = r"C:\Program Files\Unity\Hub\Editor\6000.3.22f1\Editor\Unity.exe"
CODE = "\n".join(p.read_text(encoding="utf-8") for p in (unity.IMPORTER / "Editor").glob("*.cs"))
DIRS, CLIPS = ["S", "W", "N", "E"], [("Idle", 4, True, 125.0), ("Attack", 3, False, 100.0)]


def schema(name):
    return json.loads((config.ROOT / "Schemas" / f"{name}.schema.json").read_text(encoding="utf-8"))


def sprite_package(root: Path) -> Path:
    """Every frame holds one pixel whose colour encodes the frame, so wrong slicing would also be visible by eye."""
    W, H, frames, sheets = 16, 24, [], []
    folder = root / "Sprites" / "4Direction"
    for clip, count, loop, ms in CLIPS:
        cells = []
        for y, d in enumerate(DIRS):
            row = []
            for i in range(count):
                img = np.zeros((H, W, 4), np.uint8)
                img[4:22, 5:11] = [40 + 50 * y, 40 + 60 * i, 200 if loop else 60, 255]
                row.append(img)
                frames.append({"name": f"Test_Imp_{clip}_{d}_{i:02d}", "clip": clip, "direction": d, "index": i, "rect": [i * W, y * H, W, H], "duration_ms": ms})
            cells.append(row)
        ops.save(ops.sheet(cells), folder / f"Test_Imp_{clip}.png")
        sheets.append({"clip": clip, "image": f"Test_Imp_{clip}.png", "fps": 1000 / ms, "loop": loop, "columns": count, "rows": DIRS, "events": [] if loop else [{"frame": 1, "name": "hit"}]})
    sprites = {"schema": "artstudio/sprites@1", "asset": "Test_Imp", "size": [W, H], "pixels_per_unit": 16, "pivot": [0.5, 2 / H], "pivot_px": [8, 2], "filter": "point",
               "directions": DIRS, "palette": ["#ffffff"], "sheets": sheets, "frames": frames}
    manifest = {"schema": "artstudio/import@1", "asset": "Test_Imp", "asset_type": "pixel_character", "sprites": [{"set": "4Direction", "metadata": "Sprites/4Direction/sprites.json"}]}
    jsonschema.validate(sprites, schema("sprites")); jsonschema.validate(manifest, schema("import_manifest"))
    (folder / "sprites.json").write_text(json.dumps(sprites), encoding="utf-8")
    (root / "Metadata").mkdir(parents=True)
    (root / "Metadata" / "import.json").write_text(json.dumps(manifest), encoding="utf-8")
    return root


def test_make_project_is_minimal_and_repeatable(tmp_path):
    project = tmp_path / "유니티 테스트"
    for _ in range(2):
        unity.make_project(project, exe=EXE)
    deps = json.loads((project / "Packages" / "manifest.json").read_text(encoding="utf-8"))["dependencies"]
    ref = deps["com.artstudio.importer"].removeprefix("file:")
    assert (project / "Packages" / ref).resolve() == unity.IMPORTER.resolve()
    assert "com.unity.render-pipelines.universal" not in deps
    assert "6000.3.22f1" in (project / "ProjectSettings" / "ProjectVersion.txt").read_text()
    assert f"m_SpritePackerMode: {unity.ATLAS_V2}" in (project / "ProjectSettings" / "EditorSettings.asset").read_text()


def test_make_project_refuses_other_folders(tmp_path):
    (tmp_path / "Assets").mkdir()
    with pytest.raises(ToolError, match="refusing"):
        unity.make_project(tmp_path, exe=EXE)
    assert [p.name for p in tmp_path.iterdir()] == ["Assets"]


def test_verify_reports_missing_tool_and_manifest(tmp_path, monkeypatch):
    monkeypatch.setattr(unity, "find", lambda: None)
    with pytest.raises(ToolError, match="ARTSTUDIO_UNITY"):
        unity.verify(tmp_path)
    monkeypatch.setattr(unity, "find", lambda: EXE)
    with pytest.raises(ToolError, match="import.json"):
        unity.verify(tmp_path)


@pytest.mark.parametrize("log, expected", [
    ("x\nPackages/a/B.cs(3,4): error CS0103: The name 'q' does not exist\nmore", "error CS0103"),
    ("No valid Unity Editor license found. Please activate your license.", "licence"),
    ("It looks like another Unity instance is running with this project open.", "Close that editor"),
    ("An error occurred while resolving packages:\n  Project has invalid dependencies:\n    com.x: Package cannot be found", "com.x"),
    ("a\nNullReferenceException: boom\nb", "boom")])
def test_explain(log, expected):
    assert expected in unity.explain(log)


@pytest.mark.parametrize("name, unused", [("import_manifest", {"asset_type"}), ("sprites", {"filter", "size", "palette", "pixels_per_metre", "atlas", "source", "asset"})])
def test_importer_reads_every_schema_field(name, unused):
    """A new schema field must be handled by the importer or listed here on purpose."""
    missing = [k for k in schema(name)["properties"] if f'["{k}"]' not in CODE and k not in unused]
    assert not missing


def test_package_files_have_stable_ids():
    files = [p for p in unity.IMPORTER.rglob("*") if p.suffix != ".meta"]
    guids = [re.search(r"guid: (\w{32})", Path(f"{p}.meta").read_text(encoding="utf-8")).group(1) for p in files]
    assert len(set(guids)) == len(files)


@pytest.mark.slow
@pytest.mark.skipif(not unity.find(), reason="Unity is not installed")
def test_real_import(tmp_path):
    report = unity.verify(sprite_package(tmp_path / "패키지 with space" / "Test_Imp"))
    checks = {c["name"]: c for c in report["checks"]}
    assert report["ok"], [c for c in report["checks"] if not c["ok"]] or report.get("error")
    assert {"sprites", "sprite_textures", "sprite_clips", "atlas", "sprite_controller", "sprite_directions"} <= checks.keys()
    assert "28 of 28" in checks["atlas"]["detail"]
