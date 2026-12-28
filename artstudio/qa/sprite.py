"""Technical QA for a finished sprite set, read back from disk (sprites.json and its sheets)."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
from ..pixel import ops

AIRBORNE = {"Jump", "Death", "Dash", "Attack", "Hit", "Run"}


def check(metadata: Path, limit: int | None = None, outline_width: int = 1, expected_clips=(), size=None, directions=None) -> dict:
    metadata = Path(metadata); data = json.loads(metadata.read_text(encoding="utf-8"))
    issues, metrics = [], {}

    def issue(code, severity, message, **extra):
        issues.append({"code": code, "severity": severity, "area": "sprite", "owner": "pixel-artist", "message": message, "data": extra})

    W, H = data["size"]
    if size and list(size) != [W, H]:
        issue("SPRITE_SIZE", "error", f"cell is {W}x{H}, expected {size[0]}x{size[1]}")
    if directions and len(data["directions"]) != directions:
        issue("SPRITE_DIRECTIONS", "error", f"{len(data['directions'])} directions, expected {directions}")
    have = {s["clip"] for s in data["sheets"]}
    if lost := [c for c in expected_clips if c not in have]:
        issue("SPRITE_CLIP_MISSING", "error", f"missing clips: {lost}")
    sheets = {}
    for s in data["sheets"]:
        path = metadata.parent / s["image"]
        if not path.exists():
            issue("SPRITE_SHEET_MISSING", "error", f"{s['image']} does not exist"); continue
        img = ops.load(path); sheets[s["clip"]] = img
        if img.shape[:2] != (H * len(s["rows"]), W * s["columns"]):
            issue("SPRITE_SHEET_SIZE", "error", f"{s['image']} is {img.shape[1]}x{img.shape[0]}, expected {W * s['columns']}x{H * len(s['rows'])}")
    frames = {}
    for f in data["frames"]:
        if f["clip"] in sheets:
            x, y, w, h = f["rect"]; frames[(f["clip"], f["direction"], f["index"])] = sheets[f["clip"]][y:y + h, x:x + w]
    want = {(s["clip"], d, i) for s in data["sheets"] for d in s["rows"] for i in range(s["columns"])}
    if gap := want - set(frames):
        issue("SPRITE_FRAME_MISSING", "error", f"{len(gap)} frames are not listed", frames=[list(g) for g in sorted(gap)[:10]])
    if blank := [k for k, f in frames.items() if not f[..., 3].any()]:
        issue("SPRITE_BLANK", "error", f"{len(blank)} empty frames", frames=[list(b) for b in blank[:10]])
    frames = {k: f for k, f in frames.items() if f[..., 3].any()}
    if not frames:
        issue("SPRITE_EMPTY", "error", "no usable frames")
        return {"verdict": "FAIL", "issues": issues, "metrics": metrics}
    soft = sum(int(((f[..., 3] > 0) & (f[..., 3] < 255)).sum()) for f in frames.values())
    if soft:
        issue("SPRITE_SOFT_ALPHA", "error", f"{soft} semi-transparent pixels", count=soft)
    pal = ops.colors(list(frames.values()))
    listed = {tuple(ops.hex_rgb(c)) for c in data["palette"]}
    metrics.update(frames=len(frames), colors=len(pal))
    if limit and len(pal) > limit:
        issue("SPRITE_PALETTE", "error", f"{len(pal)} colours, the limit is {limit}", count=len(pal))
    if stray := [ops.rgb_hex(c) for c in pal if tuple(c) not in listed]:
        issue("SPRITE_STRAY_COLOR", "error", f"{len(stray)} colours are not in the listed palette", colors=stray[:10])
    edge = [k for k, f in frames.items() if f[0, :, 3].any() or f[-1, :, 3].any() or f[:, 0, 3].any() or f[:, -1, 3].any()]
    if edge:
        issue("SPRITE_CLIPPED", "error", f"{len(edge)} frames touch the cell border and may be cut off", frames=[list(e) for e in edge[:10]])
    if outline_width:
        counts, effects = {}, {(f["clip"], f["direction"], f["index"]): {tuple(ops.hex_rgb(c)) for c in f.get("fx_colors", [])} for f in data["frames"]}
        for k, f in frames.items():
            solid = f[..., 3] > 0
            rim = solid & np.any([~ops._shift(solid, *d) for d in ops.CROSS], axis=0)
            for c, n in zip(*np.unique(f[rim][:, :3], axis=0, return_counts=True)):
                if tuple(c) in effects[k]:                  # a slash or flash is drawn without an outline on purpose
                    continue
                counts[tuple(c)] = counts.get(tuple(c), 0) + int(n)
        total = sum(counts.values()); line = max(counts, key=counts.get); bad = total - counts[line]
        metrics["outline"] = {"color": ops.rgb_hex(line), "coverage": round(1 - bad / total, 4)}
        if bad / total > 0.02:
            issue("SPRITE_OUTLINE", "error", f"{bad / total:.1%} of the silhouette edge is not outline-coloured")
    specks = 0
    for f in frames.values():
        lab, n = ops.components(f[..., 3] > 0)
        if n > 1:
            sizes = np.bincount(lab.ravel())[1:]; specks += int((sizes < 6).sum())
    if specks:
        issue("SPRITE_SPECKS", "warning", f"{specks} floating specks smaller than 6 pixels", count=specks)
    # Motion: grounded clips keep a steady foot row, loops close, and clips actually move.
    clips = {}
    for s in data["sheets"]:
        clip, n = s["clip"], s["columns"]
        foot, height, close = 0, {}, 0.0
        moved = 0
        for d in s["rows"]:
            seq = [frames[(clip, d, i)] for i in range(n) if (clip, d, i) in frames]
            if not seq:
                continue
            low = [int(np.nonzero(f[..., 3].any(1))[0].max()) for f in seq]
            top = [int(np.nonzero(f[..., 3].any(1))[0].min()) for f in seq]
            foot = max(foot, max(low) - min(low)); height[d] = low[0] - top[0] + 1
            if n > 1:
                step = [float((a != b).any(-1).sum()) for a, b in zip(seq, seq[1:])]
                moved = max(moved, max(step))
                if s["loop"] and n > 2:
                    close = max(close, float((seq[-1] != seq[0]).any(-1).sum()) / max(max(step), 1))
        clips[clip] = {"foot_row_range": foot, "loop_close_ratio": round(close, 2), "largest_step_px": int(moved)}
        if clip not in AIRBORNE and foot > max(3, H // 16):
            issue("SPRITE_FOOT_JITTER", "warning", f"{clip}: the lowest row moves by {foot} pixels", clip=clip)
        if s["loop"] and close > 1.6:
            issue("SPRITE_LOOP", "warning", f"{clip}: the last-to-first change is {close:.1f}x the largest step", clip=clip)
        if n > 1 and moved == 0:
            issue("SPRITE_STATIC", "error", f"{clip}: every frame is identical", clip=clip)
        if clip == "Idle" and height:
            clips[clip]["height_px"] = height
            if max(height.values()) > 1.35 * min(height.values()):
                issue("SPRITE_PROPORTION", "warning", f"Idle height varies by direction: {height}")
            if max(height.values()) < 0.45 * H:
                issue("SPRITE_SMALL", "warning", f"the character fills only {max(height.values())}px of the {H}px cell; long attacks force a smaller scale", height=max(height.values()))
    metrics["clips"] = clips
    if data.get("atlas"):
        atlas = ops.load(metadata.parent / data["atlas"]["image"])
        for f in data["frames"]:
            a = data["atlas"]["frames"].get(f["name"]); k = (f["clip"], f["direction"], f["index"])
            if a is None:
                issue("SPRITE_ATLAS", "error", f"{f['name']} is missing from the atlas"); break
            x, y, w, h = a["rect"]; tx, ty = a["trim"]
            if k in frames and not np.array_equal(atlas[y:y + h, x:x + w], frames[k][ty:ty + h, tx:tx + w]):
                issue("SPRITE_ATLAS", "error", f"{f['name']} differs between sheet and atlas"); break
    sev = {i["severity"] for i in issues}
    return {"verdict": "FAIL" if "error" in sev else "WARNING" if "warning" in sev else "PASS", "issues": issues, "metrics": metrics}
