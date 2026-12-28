"""Write finished frames to an editable, indexed .aseprite file through the Aseprite CLI, and prove that it reads back identical."""
from __future__ import annotations
import json, os, subprocess, tempfile
from pathlib import Path
import numpy as np
from .. import config
from ..pixel import ops
from .blender import ToolError

# Pixels travel inside the script: Lua file access asks for permission and does not take Unicode paths on Windows.
_LUA = """
local W, H = {w}, {h}
local spr = Sprite(W, H, ColorMode.INDEXED)
spr.transparentColor = 0
local pal = Palette({ncolors})
pal:setColor(0, Color{{r=0, g=0, b=0, a=0}})
{colors}
spr:setPalette(pal)
local layer = spr.layers[1]
layer.name = "Sprite"
local data = {{
{data}
}}
local ms = {{{durations}}}
for i = 2, #data do spr:newEmptyFrame(i) end
for i = 1, #data do
  local img = Image(W, H, ColorMode.INDEXED)
  img.bytes = data[i]
  local old = layer:cel(i)
  if old then spr:deleteCel(old) end
  spr:newCel(layer, i, img, Point(0, 0))
  spr.frames[i].duration = ms[i] / 1000
end
{tags}
if not spr:saveAs({out}) then error("could not save") end
"""


def _quote(text: str) -> str:
    return '"' + "".join(f"\\{b:03d}" if b < 32 or b > 126 or b in (34, 92) else chr(b) for b in str(text).encode("utf-8")) + '"'


def _run(args: list[str], timeout: int = 120) -> str:
    try:
        proc = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired as e:
        raise ToolError(f"Aseprite timed out after {timeout}s") from e
    text = (proc.stdout + proc.stderr).strip()
    if proc.returncode:
        raise ToolError(f"Aseprite failed (exit {proc.returncode}): {text[-800:]}")
    return text


def _durations(clip: dict) -> list[int]:
    if clip.get("duration_ms"):
        return [int(d) for d in clip["duration_ms"]]
    n = clip["count"]
    spans = n if clip["loop"] else max(n - 1, 1)            # a one-shot's last frame sits at the end of the clip
    return [max(1, round(1000 * clip["seconds"] / spans))] * n


def export(frames: dict, palette: list[str], meta: dict, out_path) -> dict:
    """frames, palette and meta as returned by direct.render or idpass.pixelize. One tag per clip, or per clip and direction."""
    exe = config.find_tool("aseprite")
    if not exe:
        return {"skipped": "Aseprite not found. Install it or set ARTSTUDIO_ASEPRITE."}
    if len(palette) > 255:
        raise ValueError(f"{len(palette)} colours do not fit an indexed sprite")
    out_path = Path(out_path).resolve()
    if out_path.suffix.lower() not in (".aseprite", ".ase"):
        raise ValueError(f"{out_path.name}: use the .aseprite extension")
    W, H = meta["size"]
    order, tags, ms = [], [], []
    several = len(meta["directions"]) > 1
    for clip in meta["clips"]:
        for d in meta["directions"]:
            keys = [(clip["clip"], d, i) for i in range(clip["count"])]
            missing = [k for k in keys if k not in frames]
            if missing:
                raise ValueError(f"missing frame {missing[0]}")
            tags.append({"name": f"{clip['clip']}_{d}" if several else clip["clip"], "from": len(order) + 1, "to": len(order) + len(keys),
                         "loop": clip["loop"], "data": json.dumps({"loop": clip["loop"], "events": clip.get("events", [])})})
            order += keys; ms += _durations(clip)
    if not order:
        raise ValueError("no frames to export")
    lut = {tuple(ops.hex_rgb(c)): i + 1 for i, c in enumerate(palette)}
    data = []
    for k in order:
        img = frames[k]
        if img.shape[:2] != (H, W):
            raise ValueError(f"{k}: frame is {img.shape[1]}x{img.shape[0]}, expected {W}x{H}")
        if not np.isin(img[..., 3], (0, 255)).all():
            raise ValueError(f"{k}: alpha must be 0 or 255")
        idx = np.zeros((H, W), np.uint8); solid = img[..., 3] > 0
        for c in np.unique(img[solid][:, :3], axis=0):
            if tuple(c) not in lut:
                raise ValueError(f"{k}: colour {ops.rgb_hex(c)} is not in the palette")
            idx[solid & (img[..., :3] == c).all(-1)] = lut[tuple(c)]
        data.append('"' + "".join(f"\\{v:03d}" for v in idx.ravel()) + '"')
    config.WORKSPACE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=config.WORKSPACE, prefix="ase_") as tmp:
        tmp = Path(tmp)
        draft, script = tmp / "draft.aseprite", tmp / "export.lua"
        script.write_text(_LUA.format(
            w=W, h=H, ncolors=len(palette) + 1, out=_quote(draft), data=",\n".join(data), durations=", ".join(map(str, ms)),
            colors="\n".join("pal:setColor({}, Color{{r={}, g={}, b={}, a=255}})".format(i + 1, *ops.hex_rgb(c)) for i, c in enumerate(palette)),
            tags="\n".join(f"do local t = spr:newTag({t['from']}, {t['to']}); t.name = {_quote(t['name'])}; t.data = {_quote(t['data'])}"
                           f"{'' if t['loop'] else '; t.repeats = 1'} end" for t in tags)), encoding="utf-8")
        log = _run([exe, "-b", "--script", str(script)])
        if not draft.exists():
            raise ToolError(f"Aseprite wrote no file: {log[-800:] or 'no message'}")
        _verify(exe, draft, tmp, [frames[k] for k in order], ms, tags)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        os.replace(draft, out_path)
    return {"file": str(out_path), "frames": len(order), "tags": [t["name"] for t in tags], "colors": len(palette), "verified": True}


def _verify(exe: str, file: Path, tmp: Path, expected: list[np.ndarray], ms: list[int], tags: list[dict]) -> None:
    """Export through the CLI again and compare every pixel, duration and tag."""
    sheet, info = tmp / "check.png", tmp / "check.json"
    _run([exe, "-b", str(file), "--sheet-type", "rows", "--sheet-columns", "16", "--sheet", str(sheet),
          "--data", str(info), "--format", "json-array", "--list-tags"])
    if not sheet.exists() or not info.exists():
        raise ToolError("Aseprite could not read back the exported file")
    img, meta = ops.load(sheet), json.loads(info.read_text(encoding="utf-8"))
    if len(meta["frames"]) != len(expected):
        raise ToolError(f"roundtrip: {len(meta['frames'])} frames instead of {len(expected)}")
    for i, (f, want) in enumerate(zip(meta["frames"], expected)):
        r = f["frame"]; got = ops.remove_antialiasing(img[r["y"]:r["y"] + r["h"], r["x"]:r["x"] + r["w"]])
        if got.shape != want.shape or not np.array_equal(got, ops.remove_antialiasing(want)):
            raise ToolError(f"roundtrip: frame {i} differs")
        if abs(f["duration"] - ms[i]) > 1:
            raise ToolError(f"roundtrip: frame {i} lasts {f['duration']} ms instead of {ms[i]}")
    got_tags = [(t["name"], t["from"] + 1, t["to"] + 1) for t in meta["meta"]["frameTags"]]
    if got_tags != [(t["name"], t["from"], t["to"]) for t in tags]:
        raise ToolError(f"roundtrip: tags differ: {got_tags}")
