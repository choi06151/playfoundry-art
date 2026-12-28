"""Turn 3D data passes (Scripts/pixel/render_multidirectional.py) into finished pixel frames."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
from . import ops


def build_ramps(materials: dict, area: np.ndarray, limit: int, profile: dict) -> tuple[list[list[np.ndarray]], np.ndarray]:
    """Give each material up to `tones` colours, largest areas first, within the palette limit. One slot is the outline."""
    line = ops.hex_rgb(profile.get("outline_color", "#14121c"))
    budget = limit - (1 if profile.get("outline_width", 1) else 0)
    names, want = list(materials), profile.get("tones", 3)
    used = [i for i in range(len(names)) if i < len(area) and area[i] > 0]
    tones = {i: 1 for i in used}
    if len(used) > budget:
        raise ValueError(f"{len(used)} visible materials cannot fit a {limit}-colour palette; merge materials or raise palette_limit")
    order = sorted(used, key=lambda i: -area[i])
    for level in range(2, want + 1):
        for i in order:
            flat = materials[names[i]].get("tones", want)
            if tones[i] < level <= flat and sum(tones.values()) < budget:
                tones[i] = level
    out = []
    for i, n in enumerate(names):
        m = materials[n]
        if m.get("ramp") and i in tones:
            r = [ops.hex_rgb(c) for c in m["ramp"]]
            out.append(r if len(r) <= tones[i] else [r[round(k)] for k in np.linspace(0, len(r) - 1, tones[i])])
        else:
            out.append(ops.ramp(m["color"], tones.get(i, 1), profile.get("contrast", 0.11), profile.get("hue_shift", 0.018)))
    return out, line


def reduce_frame(raw: np.ndarray, W: int, H: int, ss: int, thin: np.ndarray, coverage: float, thin_coverage: float):
    """Majority material per cell with mean light over the winner. Returns ids (-1 = empty), light, depth."""
    cell = raw.reshape(H, ss, W, ss, 4).transpose(0, 2, 1, 3, 4).reshape(H, W, ss * ss, 4)
    solid = cell[..., 3] > 127
    ids = np.where(solid, cell[..., 0].astype(int) // 8, -1)
    n = len(thin)
    counts = np.stack([(ids == k).sum(-1) for k in range(n)], -1)
    weighted = counts * np.where(thin, 1.7, 1.0)
    win = weighted.argmax(-1)
    total = ss * ss
    keep = (solid.sum(-1) >= coverage * total) | (thin[win] & (np.take_along_axis(counts, win[..., None], -1)[..., 0] >= thin_coverage * total))
    mask = ids == win[..., None]
    cnt = np.maximum(mask.sum(-1), 1)
    light = (cell[..., 1] * mask).sum(-1) / cnt / 255
    depth = (cell[..., 2] * mask).sum(-1) / cnt / 255
    return np.where(keep, win, -1), light, depth


def pixelize(raw_json: Path, profile: dict, limit: int) -> dict:
    """Returns {"frames": {(clip, dir, i): rgba}, "palette": [...], "meta": raw metadata}."""
    meta = json.loads(Path(raw_json).read_text(encoding="utf-8"))
    folder = Path(raw_json).parent
    W, H = meta["size"]; ss = meta["supersample"]
    keys = [(f["clip"], f["direction"], f["index"]) for f in meta["frames"]]
    strips = {name: ops.load(folder / name) for name in {f["file"] for f in meta["frames"]}}
    raws = {k: strips[f["file"]][:, f["tile"] * W * ss:(f["tile"] + 1) * W * ss] for k, f in zip(keys, meta["frames"])}
    width = profile.get("outline_width", 1)
    frames = {}
    if meta["mode"] == "color":
        line = ops.hex_rgb(profile.get("outline_color", "#14121c"))
        palette = ops.extract_palette([r[::3, ::3] for r in raws.values()], limit - (1 if width else 0))
        for k, r in raws.items():
            frames[k] = ops.remove_orphans(ops.downscale_vote(r, (W, H), palette, profile.get("coverage", 0.45)))
    else:
        mats = meta["materials"]
        thin = np.array([bool(m.get("thin", m.get("metallic", 0) > 0.5 or n in ("wood", "shaft", "bone"))) for n, m in mats.items()])
        reduced = {k: reduce_frame(r, W, H, ss, thin, profile.get("coverage", 0.45), profile.get("thin_coverage", 0.24)) for k, r in raws.items()}
        area = np.zeros(len(mats))
        for ids, _, _ in reduced.values():
            v, c = np.unique(ids[ids >= 0], return_counts=True); area[v] += c
        ramps, line = build_ramps(mats, area, limit, profile)
        lo, hi = profile.get("light_range", [0.30, 0.82])
        gap = profile.get("depth_line", 0.09) / max(meta["depth_range"], 1e-6)
        for k, (ids, light, depth) in reduced.items():
            behind = np.zeros(ids.shape, bool)
            for d in ops.CROSS:                             # a surface just behind a nearer one gets a contact shadow
                near, solid = ops._shift(depth, *d), ops._shift(ids >= 0, *d)
                behind |= solid & (near - depth > gap)
            out = np.zeros((H, W, 4), np.uint8)
            for i, r in enumerate(ramps):
                m = ids == i
                if not m.any():
                    continue
                level = np.clip(((light - lo) / (hi - lo) * len(r)).astype(int), 0, len(r) - 1)
                level = np.where(behind, np.maximum(level - 1, 0), level)
                out[m, :3] = np.array(r)[level[m]]; out[m, 3] = 255
            frames[k] = ops.remove_orphans(out)
    if width:
        frames = {k: ops.outline(f, line, width) for k, f in frames.items()}
    return {"frames": frames, "palette": [ops.rgb_hex(c) for c in ops.colors(list(frames.values()))], "meta": meta}
