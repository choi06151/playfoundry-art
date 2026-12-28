"""Asset Specification: schema validation, per-type defaults, and a record of every default chosen."""
from __future__ import annotations
import copy, json
from pathlib import Path
import jsonschema
from .config import ROOT, TEMPLATES

SCHEMA = json.loads((ROOT / "Schemas" / "asset_spec.schema.json").read_text(encoding="utf-8"))
RIGGED = {"character", "creature"}

_BASE = {
    "target_engine": "Unity", "target_platform": "PC", "art_style": "stylized",
    "style_profile": "default_3tone", "description": "", "references": [], "seed": 1,
}
_TYPE = {
    "character": {"model": {"polygon_budget": 10000, "texture_resolution": 1024, "lod_count": 2},
                  "rig": {"type": "humanoid", "ik_enabled": True, "max_influences": 4},
                  "animations": ["Idle", "Walk", "Run", "Attack", "Hit", "Death"]},
    "creature": {"model": {"polygon_budget": 8000, "texture_resolution": 1024, "lod_count": 2},
                 "rig": {"type": "quadruped", "ik_enabled": True, "max_influences": 4},
                 "animations": ["Idle", "Walk", "Attack", "Death"]},
    "weapon": {"model": {"polygon_budget": 2000, "texture_resolution": 512, "lod_count": 1}, "rig": {"type": "none"}, "animations": []},
    "prop": {"model": {"polygon_budget": 1500, "texture_resolution": 512, "lod_count": 1}, "rig": {"type": "none"}, "animations": []},
    "environment": {"model": {"polygon_budget": 6000, "texture_resolution": 64, "lod_count": 0}, "rig": {"type": "none"}, "animations": []},
    "pixel_character": {"animations": ["Idle", "Walk", "Attack"]},
}
_PIXEL = {"enabled": True, "resolution": [64, 64], "directions": 8, "view": "quarter", "palette_limit": 12,
          "outline_width": 1, "anti_aliasing": False, "frames_per_clip": 8, "pixels_per_unit": 32}
_MOBILE = {"character": 5000, "creature": 4000, "weapon": 800, "prop": 500, "environment": 3000}


class SpecError(ValueError):
    pass


def _merge(spec: dict, defaults: dict, decisions: list, prefix: str = "") -> None:
    for key, value in defaults.items():
        if key not in spec:
            spec[key] = copy.deepcopy(value)
            decisions.append({"field": prefix + key, "value": value, "reason": "default"})
        elif isinstance(value, dict) and isinstance(spec[key], dict):
            _merge(spec[key], value, decisions, f"{prefix}{key}.")


def validate(spec: dict) -> None:
    errors = sorted(jsonschema.Draft202012Validator(SCHEMA).iter_errors(spec), key=lambda e: list(e.path))
    if errors:
        raise SpecError("; ".join(f"{'.'.join(map(str, e.path)) or '(root)'}: {e.message}" for e in errors))


def resolve(raw: dict) -> dict:
    """Validate, fill defaults, and check that referenced files exist."""
    spec = copy.deepcopy(raw)
    validate(spec)
    decisions = spec.setdefault("decisions", [])
    kind = spec["asset_type"]
    if kind == "pixel_character" and spec["pipeline"] != "2D":
        raise SpecError("asset_type pixel_character needs pipeline 2D")
    _merge(spec, _BASE, decisions)
    if spec["pipeline"] == "2D":
        type_defaults = {"animations": _TYPE["pixel_character"]["animations"]}
    else:
        type_defaults = copy.deepcopy(_TYPE[kind])
        if spec["target_platform"] in ("Mobile", "Web") and "polygon_budget" not in spec.get("model", {}):
            type_defaults["model"]["polygon_budget"] = _MOBILE[kind]
    _merge(spec, type_defaults, decisions)
    if spec["pipeline"] != "3D":
        _merge(spec, {"pixel_art": dict(_PIXEL, directions=1, view="side") if spec["pipeline"] == "2D" else _PIXEL}, decisions)
    if "export_formats" not in spec:
        _merge(spec, {"export_formats": ["PNG", "ASEPRITE"] if spec["pipeline"] == "2D" else ["FBX", "GLB", "PNG"]}, decisions)

    source = spec.setdefault("source", {})
    if "method" not in source:
        source["method"] = ("pixel_blueprint" if spec["pipeline"] == "2D" else "import" if "input" in source
                            else "voxel" if kind == "environment" else "blueprint")
        decisions.append({"field": "source.method", "value": source["method"], "reason": f"default for {kind}/{spec['pipeline']}"})
    method = source["method"]
    if method in ("blueprint", "pixel_blueprint", "voxel"):
        if "blueprint" not in source:
            hit = next(TEMPLATES.glob(f"*/{spec['asset_name']}.json"), None)
            if not hit:
                raise SpecError(f"source.blueprint is missing and no Templates/*/{spec['asset_name']}.json exists. "
                                "Have the artist-3d or pixel-artist agent author one first.")
            source["blueprint"] = hit.relative_to(ROOT).as_posix()
            decisions.append({"field": "source.blueprint", "value": source["blueprint"], "reason": "matched by asset name"})
        if not (ROOT / source["blueprint"]).is_file():
            raise SpecError(f"blueprint not found: {source['blueprint']}")
    elif method in ("import", "image"):
        if not source.get("input") or not (ROOT / source["input"]).is_file():
            raise SpecError(f"source.input not found: {source.get('input')}")
    if spec["pipeline"] != "2D" and spec["animations"] and spec["rig"]["type"] == "none":
        raise SpecError("animations need a rig: set rig.type or clear animations")
    return spec


def load(path: str | Path) -> dict:
    return resolve(json.loads(Path(path).read_text(encoding="utf-8")))


def load_profile(name: str) -> dict:
    path = ROOT / "StyleProfiles" / f"{name}.json"
    if not path.exists():
        raise SpecError(f"style profile not found: {name}")
    return json.loads(path.read_text(encoding="utf-8"))
