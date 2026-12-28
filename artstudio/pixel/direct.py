"""Pipeline A: pixel art without 3D. A 2D cut-out rig that is rasterised on the pixel grid for every frame.

Space: X right, Y up, whole numbers are pixel centres, (0, 0) is the pivot pixel. Angles are degrees, counter-clockwise.
Finished bitmaps are never rotated. Joints snap to pixels, stamps move by whole pixels and lean by row shifts.
"""
from __future__ import annotations
import json, math
from functools import lru_cache
from pathlib import Path
import jsonschema
import numpy as np
from PIL import Image
from . import ops
from ..config import ROOT

LIGHT = np.array([-0.55, 0.835])                            # towards the light: top-left
LINE = -2                                                   # material index of outline-coloured pixels
SLOPES = sorted({s * a + b for a in (0.0, math.degrees(math.atan2(1, 3)), math.degrees(math.atan2(1, 2)), 45.0,
                 math.degrees(math.atan2(2, 1)), math.degrees(math.atan2(3, 1))) for s in (1, -1) for b in (0, 180, 360)})


class BlueprintError(ValueError):
    pass


@lru_cache(1)
def _validator():
    return jsonschema.Draft202012Validator(json.loads((ROOT / "Schemas" / "pixel_blueprint.schema.json").read_text(encoding="utf-8")))


def load_blueprint(path) -> dict:
    bp = json.loads(Path(path).read_text(encoding="utf-8"))
    validate(bp)
    return bp


def validate(bp: dict) -> None:
    """Schema first, then every cross reference, so a typo fails here and not as a missing limb."""
    errors = [f"{'/'.join(map(str, e.path)) or '(root)'}: {e.message[:200]}" for e in _validator().iter_errors(bp)]
    if errors:
        raise BlueprintError("; ".join(errors[:5]))
    bones, stamps, key = bp["bones"], bp.get("stamps", {}), bp.get("key", {})

    def need(name, table, where):
        if name not in table:
            raise BlueprintError(f"{where}: unknown name '{name}'")
    for n, b in bones.items():
        seen, p = {n}, b.get("parent")
        while p:
            need(p, bones, f"bones/{n}/parent")
            if p in seen:
                raise BlueprintError(f"bones/{n}: parent loop")
            seen.add(p); p = bones[p].get("parent")
    for i, ik in enumerate(bp.get("ik", [])):
        for n in [*ik["chain"], ik["target"]]:
            need(n, bones, f"ik/{i}")
        if bones[ik["chain"][1]].get("parent") != ik["chain"][0]:
            raise BlueprintError(f"ik/{i}: the second bone must be a child of the first")
    for c, v in key.items():
        if v != "outline":
            need(v[0], bp["materials"], f"key/{c}")
            if "ramp" in bp["materials"][v[0]] and v[1] >= len(bp["materials"][v[0]]["ramp"]):
                raise BlueprintError(f"key/{c}: tone {v[1]} is outside the ramp of '{v[0]}'")
    for n, s in stamps.items():
        for ch in set("".join(s["rows"])) - {"."}:
            need(ch, key, f"stamps/{n}")
    ids = {}
    for i, p in enumerate(bp["parts"]):
        for b in [p[k] for k in ("bone", "to") if k in p] + p.get("bones", []):
            need(b, bones, f"parts/{i}")
        if "material" in p:
            need(p["material"], bp["materials"], f"parts/{i}")
        if p["shape"] == "stamp":
            need(p["stamp"], stamps, f"parts/{i}")
        ids[p.get("id", f"part{i}")] = p
    for c, clip in bp["clips"].items():
        for ch in clip.get("keys", {}):
            need(ch.rpartition(".")[0], bones, f"clips/{c}/keys/{ch}")
        for pid, steps in clip.get("swaps", {}).items():
            need(pid, ids, f"clips/{c}/swaps")
            for _, s in steps:
                if s is not None:
                    need(s, stamps, f"clips/{c}/swaps/{pid}")
        for f in clip.get("fx", []):
            need(f["material"], bp["materials"], f"clips/{c}/fx")
        for f in [e["frame"] for e in clip.get("events", []) + clip.get("fx", [])]:
            if f >= clip["frames"]:
                raise BlueprintError(f"clips/{c}: frame {f} is past the end")
        if len(clip.get("duration_ms", [])) not in (0, clip["frames"]):
            raise BlueprintError(f"clips/{c}: duration_ms needs one value per frame")


# ---------------------------------------------------------------- motion

def monotone(keys: list, t: float, period: float | None = None) -> float:
    """Monotone cubic (Fritsch-Carlson): smooth, and never overshoots a key, so a planted foot stays planted."""
    ks = sorted((float(a), float(b)) for a, b in keys)
    if len(ks) == 1:
        return ks[0][1]
    if period:
        ks = [k for k in ks if k[0] < period]
        ks = [(a - period, b) for a, b in ks] + ks + [(a + period, b) for a, b in ks]
    x, y = np.array(ks).T
    if t <= x[0] or t >= x[-1]:
        return float(y[0] if t <= x[0] else y[-1])
    h, d = np.diff(x), np.diff(y) / np.diff(x)
    m = np.zeros(len(x))
    m[0], m[-1] = d[0], d[-1]
    for i in range(1, len(x) - 1):
        if d[i - 1] * d[i] > 0:
            a, b = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (a + b) / (a / d[i - 1] + b / d[i])
    i = int(np.searchsorted(x, t, "right")) - 1
    s = (t - x[i]) / h[i]
    return float((1 + 2 * s) * (1 - s) ** 2 * y[i] + s * (1 - s) ** 2 * h[i] * m[i] + s * s * (3 - 2 * s) * y[i + 1] + s * s * (s - 1) * h[i] * m[i + 1])


def _step(steps: list, t: float, default):
    for frame, value in sorted(steps, key=lambda s: s[0]):
        if frame <= t:
            default = value
    return default


def solve_pose(bp: dict, clip: dict, frame: int) -> dict[str, tuple[np.ndarray, float]]:
    """World position and angle per bone. Two-bone IK chains end exactly on their target."""
    bones, keys = bp["bones"], clip.get("keys", {})
    period = clip["frames"] if clip["loop"] else None
    chan = {c: monotone(k, frame, period) for c, k in keys.items()}
    iks = {b: ik for ik in bp.get("ik", []) for b in ik["chain"]}
    out: dict = {}

    def rot(v, a):
        c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
        return np.array([c * v[0] - s * v[1], s * v[0] + c * v[1]])

    def world(n):
        if n in out:
            return out[n]
        b = bones[n]
        base, angle = world(b["parent"]) if b.get("parent") else (np.zeros(2), 0.0)
        at = np.array(b.get("at", [0, 0]), float) + [chan.get(n + ".x", 0), chan.get(n + ".y", 0)]
        pos = base + rot(at, angle)
        own = b.get("angle", 0) + chan.get(n + ".angle", 0)
        if n in iks:
            ik = iks[n]; first, second = ik["chain"]; end = world(ik["target"])[0]
            if n == first:
                l1, l2 = float(np.hypot(*bones[second].get("at", [0, 0]))), float(ik["length"])
                v = end - pos; d = float(np.hypot(*v))
                if d > (l1 + l2) * 1.12:
                    raise BlueprintError(f"frame {frame}: '{ik['target']}' is {d:.1f}px from '{first}', the limb reaches {l1 + l2:.1f}px")
                d2 = min(max(d, abs(l1 - l2) + 1e-6), l1 + l2 - 1e-6)
                bend = math.degrees(math.acos(np.clip((l1 * l1 + d2 * d2 - l2 * l2) / (2 * l1 * d2), -1, 1)))
                out[n] = (pos, math.degrees(math.atan2(v[1], v[0])) + ik.get("bend", 1) * bend)
            else:
                out[n] = (pos, math.degrees(math.atan2(*(end - pos)[::-1])))
        else:
            out[n] = (pos, own + (angle if b.get("inherit_angle", True) else 0))
        return out[n]
    for n in bones:
        world(n)
    return out


# ---------------------------------------------------------------- shapes
# Each shape returns (mask, material index array, tone array) on the canvas grid. Tone -1 means "use light".

def _snap(p) -> np.ndarray:
    return np.floor(np.asarray(p, float) + 0.5)


def _band(light: np.ndarray, n: int) -> np.ndarray:
    """Light -1..1 to a tone. The middle tone gets the widest band."""
    if n <= 1:
        return np.zeros(light.shape, int)
    edges = np.linspace(-0.42, 0.42, n - 1) if n > 2 else np.array([0.0])
    return np.searchsorted(edges, light, "right")


def _lean(a: float) -> float:
    return math.tan(math.radians(max(-50.0, min(50.0, a))))


class Canvas:
    def __init__(self, bp: dict, tones: dict[str, int]):
        self.bp, self.tones = bp, tones
        self.W, self.H = bp["size"]
        self.px, self.py = bp["pivot"]
        self.names = list(bp["materials"])
        yy, xx = np.mgrid[0:self.H, 0:self.W]
        self.X, self.Y = xx - self.px, (self.H - 1 - yy) - self.py
        self.mat = np.full((self.H, self.W), -1); self.tone = np.zeros((self.H, self.W), int)
        self.group = np.full((self.H, self.W), -1); self.groups: dict = {}

    def tones_of(self, part) -> list[int]:
        return part.get("tones") or list(range(self.tones[part["material"]]))

    # shapes -----------------------------------------------------
    def capsule(self, part, pose):
        off = np.array(part.get("shift", [0, 0]), float)
        a = _snap(pose[part["bone"]][0]) + off
        b = _snap(pose[part["to"]][0]) + off if "to" in part else a
        r0, r1 = part["r"]
        v = b - a; L2 = float(v @ v)
        t = np.clip(((self.X - a[0]) * v[0] + (self.Y - a[1]) * v[1]) / L2, 0, 1) if L2 else np.zeros(self.X.shape)
        r = r0 + (r1 - r0) * t
        dx, dy = self.X - a[0] - t * v[0], self.Y - a[1] - t * v[1]
        return dx * dx + dy * dy <= r * r, (dx * LIGHT[0] + dy * LIGHT[1]) / r + part.get("bias", 0) - 0.35 * (t - 0.5)

    def ellipse(self, part, pose):
        pos, ang = pose[part["bone"]]
        c = _snap(pos) + part.get("at", [0, 0]); rx, ry = part["r"]
        k = _lean(ang)
        dx, dy = (self.X - c[0] + np.round(k * (self.Y - c[1]))) / rx, (self.Y - c[1]) / ry
        return dx * dx + dy * dy <= 1, dx * LIGHT[0] + dy * LIGHT[1] + part.get("bias", 0)

    def polygon(self, part, pose):
        pos, ang = pose[part["bone"]]
        c, s = math.cos(math.radians(ang)), math.sin(math.radians(ang))
        pts = _snap(_snap(pos) + np.array([[c * x - s * y, s * x + c * y] for x, y in part["points"]]))
        inside = np.zeros(self.X.shape, bool); edge = np.zeros(self.X.shape, bool)
        for (x0, y0), (x1, y1) in zip(pts, np.roll(pts, -1, 0)):
            with np.errstate(divide="ignore", invalid="ignore"):
                inside ^= ((y0 > self.Y) != (y1 > self.Y)) & (self.X < (x1 - x0) * (self.Y - y0) / (y1 - y0) + x0)
            n = int(max(abs(x1 - x0), abs(y1 - y0), 1))
            for i in range(n + 1):
                self._mark(edge, x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n)
        mid, half = (pts.max(0) + pts.min(0)) / 2, np.maximum((pts.max(0) - pts.min(0)) / 2, 1)
        return inside | edge, ((self.X - mid[0]) / half[0] * LIGHT[0] + (self.Y - mid[1]) / half[1] * LIGHT[1]) * 0.8 + part.get("bias", 0)

    def _mark(self, mask, x, y):
        c, r = int(math.floor(x + 0.5)) + self.px, self.H - 1 - (int(math.floor(y + 0.5)) + self.py)
        if 0 <= c < self.W and 0 <= r < self.H:
            mask[r, c] = True

    def strip(self, part, pose):
        """A straight rigid piece (blade, grip, guard) along the bone's own axis, on clean pixel slopes when asked."""
        pos, ang = pose[part["bone"]]
        if part.get("clean", True):
            a = (ang + 180) % 360 - 180
            ang = min(SLOPES, key=lambda s: abs(s - a))
        c, s = math.cos(math.radians(ang)), math.sin(math.radians(ang))
        p = _snap(pos)
        along = (self.X - p[0]) * c + (self.Y - p[1]) * s
        across = -(self.X - p[0]) * s + (self.Y - p[1]) * c
        if np.array([-s, c]) @ LIGHT < 0:
            across = -across                                # lane +1 is always the lit side
        a0, a1 = part["span"]; tip = part.get("tip", 0)
        eps = 1e-6
        mask = (along >= a0 - eps) & (along <= a1 + eps) & (np.abs(across) <= part["half"] + eps)
        if tip:                                             # taper towards one real pixel, so the point is sharp at any slope
            e = _snap(p + a1 * np.array([c, s]))
            side = np.abs(-(self.X - e[0]) * s + (self.Y - e[1]) * c)
            ahead = (self.X - e[0]) * c + (self.Y - e[1]) * s
            mask &= (ahead <= eps) & (side <= -ahead / tip * part["half"] + 0.36)
            mask |= (self.X == e[0]) & (self.Y == e[1])
        return mask, across / max(part["half"], 0.5) * 0.95 + part.get("bias", 0)

    def ribbon(self, part, pose):
        """Cloth through a chain of bones. `folds` are tones across the width, `hem` shortens strands for a torn edge."""
        pts = np.array([pose[b][0] for b in part["bones"]])
        pts = _snap(pts)
        n = len(pts); T = np.linspace(0, n - 1, 40 * n)
        curve = np.stack([np.interp(T, range(n), pts[:, k]) for k in (0, 1)], 1)
        for _ in range(24):                                 # round the corners of the chain
            curve[1:-1] = (curve[:-2] + 2 * curve[1:-1] + curve[2:]) / 4
        tan = np.gradient(curve, axis=0); tan /= np.maximum(np.hypot(*tan.T), 1e-6)[:, None]
        nor = np.stack([-tan[:, 1], tan[:, 0]], 1)
        w = np.interp(T, range(n), part["widths"])
        folds, hem = part["folds"], part.get("hem", [0])
        best: dict = {}
        U = np.linspace(0, 1, 97)
        for k in range(len(T)):
            v = k / (len(T) - 1)
            for u in U:
                if v > 1 - hem[min(int(u * len(hem)), len(hem) - 1)]:
                    continue
                x, y = curve[k] + nor[k] * (u - 0.5) * 2 * w[k]
                X, Y = math.floor(x + 0.5), math.floor(y + 0.5)
                d = max(abs(x - X), abs(y - Y))
                if d < 0.36 and d < best.get((X, Y), (9,))[0]:
                    best[X, Y] = (d, folds[min(int(u * len(folds)), len(folds) - 1)])
        mask = np.zeros(self.X.shape, bool); tone = np.zeros(self.X.shape, int)
        for (X, Y), (_, t) in best.items():
            c, r = X + self.px, self.H - 1 - (Y + self.py)
            if 0 <= c < self.W and 0 <= r < self.H:
                mask[r, c], tone[r, c] = True, t
        return mask, tone

    def stamp(self, name, part, pose):
        """Hand-drawn rows. Moves by whole pixels and leans by shifting whole rows."""
        st, key = self.bp["stamps"][name], self.bp["key"]
        pos, ang = pose[part["bone"]]
        ax, ay = st["anchor"]; p = _snap(pos) + part.get("at", [0, 0])
        k = _lean(ang) if part.get("lean", True) else 0.0
        mask = np.zeros(self.X.shape, bool); mat = np.zeros(self.X.shape, int); tone = np.zeros(self.X.shape, int)
        for j, row in enumerate(st["rows"]):
            up = ay - j
            for i, ch in enumerate(row):
                if ch == ".":
                    continue
                c = int(p[0] + i - ax - math.floor(k * up + 0.5)) + self.px
                r = self.H - 1 - (int(p[1] + up) + self.py)
                if 0 <= c < self.W and 0 <= r < self.H:
                    mask[r, c] = True
                    mat[r, c], tone[r, c] = (LINE, 0) if key[ch] == "outline" else (self.names.index(key[ch][0]), key[ch][1])
        return mask, mat, tone

    def arc(self, fx, pose):
        """Smear: a crescent, thin at `from`, full at `to`, hottest tone on the outer rim."""
        cx, cy = _snap(pose[fx["bone"]][0]) + fx.get("at", [0, 0]) if "bone" in fx else np.array(fx["at"], float)
        dx, dy = self.X - cx, self.Y - cy
        dist = np.hypot(dx, dy)
        a0, a1 = fx["from"], fx["to"]; sweep = a1 - a0
        ang = np.degrees(np.arctan2(dy, dx))
        prog = ((ang - a0) * (1 if sweep > 0 else -1)) % 360 / abs(sweep)
        r_in, r_out = fx["r"]
        thick = (r_out - r_in) * np.clip(prog, 0, 1) ** fx.get("taper", 0.8)
        mask = (prog <= 1) & (dist <= r_out) & (dist >= r_out - thick) & (thick > 0.6)
        depth = np.clip((r_out - dist) / np.maximum(thick, 1e-6), 0, 0.999) * 0.75 + (1 - np.clip(prog, 0, 1)) * 0.5
        tones = fx["tones"]
        idx = np.clip((depth * len(tones)).astype(int), 0, len(tones) - 1)
        for g in range(fx.get("gaps", 0)):                  # broken speed lines at the tail
            mask &= ~((np.abs(dist - (r_out - (g + 1) * (r_out - r_in) / (fx["gaps"] + 1))) < 0.5) & (prog < 0.75))
        return mask, np.array(tones)[idx]

    # drawing ----------------------------------------------------
    def draw(self, part, pose, stamp=None):
        shape = part["shape"]
        if shape == "stamp":
            mask, mat, tone = self.stamp(stamp, part, pose)
        else:
            mask, val = getattr(self, shape)(part, pose)
            mat = np.full(mask.shape, self.names.index(part["material"]))
            tones = self.tones_of(part)
            tone = val if shape == "ribbon" else np.array(tones)[_band(val, len(tones))]
        shade = part.get("shade", 0)
        if shade:
            tone = np.maximum(tone + shade, 0)
        gid = self.groups.setdefault(part.get("group", f"#{len(self.groups)}"), len(self.groups))
        contour = part.get("contour", "dark")
        if contour != "none":
            near = np.any([ops._shift(mask, *d) for d in ops.CROSS], 0) & ~mask & (self.mat >= 0) & (self.group != gid)
            if contour == "line":
                self.mat[near] = LINE
            else:
                self.tone[near] = np.maximum(self.tone[near] - 1, 0) if contour == "soft" else 0
        self.mat[mask], self.tone[mask], self.group[mask] = mat[mask], tone[mask], gid

    def image(self, ramps, line) -> np.ndarray:
        out = np.zeros((self.H, self.W, 4), np.uint8)
        for i, r in enumerate(ramps):
            m = self.mat == i
            out[m, :3] = np.array(r)[np.minimum(self.tone[m], len(r) - 1)]; out[m, 3] = 255
        out[self.mat == LINE] = [*line, 255]
        return out


# ---------------------------------------------------------------- colour

def _fit(materials: dict, profile: dict, limit: int):
    """Ramps that fit the limit with the outline. Materials may share colours; over the limit the longest ramp loses a middle tone."""
    line = ops.hex_rgb(profile.get("outline_color", "#14121c"))
    ramps = [[ops.hex_rgb(c) for c in m["ramp"]] if "ramp" in m else
             ops.ramp(m["color"], m.get("tones", profile.get("tones", 3)), profile.get("contrast", 0.11), profile.get("hue_shift", 0.018))
             for m in materials.values()]

    def count():
        return len({ops.rgb_hex(c) for r in ramps for c in r} | {ops.rgb_hex(line)})
    full = [len(r) for r in ramps]
    while count() > limit:
        i = max(range(len(ramps)), key=lambda k: len({ops.rgb_hex(c) for c in ramps[k]}))
        kinds = [ops.rgb_hex(c) for c in ramps[i]]
        uniq = list(dict.fromkeys(kinds))
        if len(uniq) == 1:
            raise BlueprintError(f"{len(ramps)} materials cannot fit a {limit}-colour palette; share colours or merge materials")
        lab = ops.oklab([ops.hex_rgb(u) for u in uniq])
        k = int(np.argmin(((lab[1:] - lab[:-1]) ** 2).sum(1)))          # merge the closest neighbours, keep the darker one
        ramps[i] = [ops.hex_rgb(uniq[k] if c == uniq[k + 1] else c) for c in kinds]
    return ramps, line, dict(zip(materials, full))


# ---------------------------------------------------------------- render

def render(blueprint: dict, profile: dict, limit: int, clips: list[str] | None = None) -> dict:
    """Same shape as idpass.pixelize: {"frames": {(clip, direction, index): rgba}, "palette": [hex], "meta": {...}}."""
    validate(blueprint)
    unknown = set(clips or []) - set(blueprint["clips"])
    if unknown:
        raise BlueprintError(f"no such clip: {', '.join(sorted(unknown))}")
    ramps, line, tones = _fit(blueprint["materials"], profile, limit)
    parts = [(p.get("z", 0), i, p) for i, p in enumerate(blueprint["parts"])]
    parts.sort(key=lambda p: p[:2])
    W, H = blueprint["size"]
    mirror = "W" in blueprint.get("directions", ["E"])
    if mirror and blueprint["pivot"][0] * 2 != W:
        raise BlueprintError("a mirrored W direction needs the pivot in the middle of the canvas, all directions share one pivot")
    frames, plan = {}, []
    width = profile.get("outline_width", 1)
    for name, clip in blueprint["clips"].items():
        if clips and name not in clips:
            continue
        n = clip["frames"]
        for f in range(n):
            pose = solve_pose(blueprint, clip, f)
            cv = Canvas(blueprint, tones)
            for _, i, p in parts:
                stamp = _step(clip.get("swaps", {}).get(p.get("id", f"part{i}"), []), f, p.get("stamp"))
                if p["shape"] != "stamp" or stamp:
                    cv.draw(p, pose, stamp)
            img = cv.image(ramps, line)
            if width:
                img = ops.outline(img, line, width)
            for fx in clip.get("fx", []):                   # effects carry no outline
                if fx["frame"] != f:
                    continue
                mask, tone = cv.arc(fx, pose)
                if not fx.get("front", False):
                    mask &= img[..., 3] == 0
                r = np.array(ramps[cv.names.index(fx["material"])])
                img[mask, :3] = r[np.minimum(tone[mask], len(r) - 1)]; img[mask, 3] = 255
            frames[name, "E", f] = img
        span = n if clip["loop"] else max(n - 1, 1)          # like the 3D route: a one-shot's last frame is the end of the clip
        meta = {"clip": name, "loop": clip["loop"], "seconds": round(span / clip["fps"], 4), "count": n, "fps": clip["fps"],
                "events": [{"t": round(e["frame"] / span, 4), "name": e["name"]} for e in clip.get("events", [])]}
        if clip.get("fx"):                                  # sprite QA accepts these colours on the rim of these frames only
            meta["fx_colors"] = {}
            for fx in clip["fx"]:
                r = ramps[list(blueprint["materials"]).index(fx["material"])]
                meta["fx_colors"].setdefault(fx["frame"], set()).update(ops.rgb_hex(r[min(t, len(r) - 1)]) for t in fx["tones"])
        if "duration_ms" in clip:
            meta["duration_ms"] = clip["duration_ms"]
        plan.append(meta)
    if mirror:
        frames |= {(c, "W", i): f[:, ::-1].copy() for (c, _, i), f in list(frames.items())}
    return {"frames": frames, "palette": [ops.rgb_hex(c) for c in ops.colors(list(frames.values()))],
            "meta": {"mode": "direct", "size": [W, H], "pivot_px": [float(v) for v in blueprint["pivot"]],
                     "directions": ["E", "W"] if mirror else ["E"], "clips": plan}}


# ---------------------------------------------------------------- drawn or generated images

def _remove_background(img: np.ndarray, tolerance: float, fringe: int) -> np.ndarray:
    """Flood fill from the corners. Only pixels joined to a corner go, so background-coloured details inside survive.

    Then up to `fringe` pixels of soft edge go too: those still nearer to the background than to the subject behind them.
    """
    out, lab = img.copy(), ops.oklab(img[..., :3])
    h, w = img.shape[:2]
    gone = np.zeros((h, w), bool)
    for y, x in ((0, 0), (0, w - 1), (h - 1, 0), (h - 1, w - 1)):
        if gone[y, x]:
            continue
        like = ((lab - lab[y, x]) ** 2).sum(2) < tolerance ** 2
        front = np.zeros((h, w), bool); front[y, x] = True
        fill = front.copy()
        while front.any():
            front = np.any([ops._shift(front, *d) for d in ops.CROSS], 0) & like & ~fill
            fill |= front
        gone |= fill
    back = np.stack([lab[y, x] for y, x in {(0, 0), (0, w - 1), (h - 1, 0), (h - 1, w - 1)}])
    dist = np.sqrt(((lab[:, :, None] - back) ** 2).sum(3).min(2))
    far = np.where(gone, 0, dist)
    for _ in range(fringe):
        far = np.max([far] + [ops._shift(far, *d) for d in ops.CROSS], 0)
    soft = dist < 0.5 * far
    for _ in range(fringe):
        gone |= np.any([ops._shift(gone, *d) for d in ops.CROSS], 0) & soft
    out[gone] = 0
    return out


def clean_image(img: np.ndarray, size: tuple[int, int], limit: int, profile: dict, margin: int = 1, tolerance: float = 0.06) -> np.ndarray:
    """Any drawn or AI-generated picture to one clean sprite: background off, cropped, voted down, shared palette, outlined, bottom-centred."""
    img = np.asarray(img)
    if img.ndim != 3 or img.shape[2] not in (3, 4):
        raise ValueError("clean_image needs an RGB or RGBA image")
    if img.shape[2] == 3:
        img = np.dstack([img, np.full(img.shape[:2], 255, np.uint8)])
    W, H = size
    width = profile.get("outline_width", 1)
    room = (W - 2 * (margin + width), H - 2 * (margin + width))
    if min(room) < 1:
        raise ValueError(f"{W}x{H} leaves no room for the sprite")
    cell = max(2, min(8, 768 // max(size)))                 # a few source pixels per sprite pixel are enough to vote
    shrink = cell * max(size) / max(img.shape[:2])
    if shrink < 1:
        img = np.array(Image.fromarray(img, "RGBA").resize((max(1, round(img.shape[1] * shrink)), max(1, round(img.shape[0] * shrink))), Image.BOX))
    if (img[..., 3] >= 128).all():
        img = _remove_background(img, tolerance, max(1, round(max(img.shape[:2]) / max(size) * 0.75)))
    img = ops.remove_antialiasing(img)
    lab, n = ops.components(img[..., 3] > 0)
    if n > 1:                                               # dust would otherwise stretch the crop
        sizes = np.bincount(lab.ravel())[1:]
        img[np.isin(lab, np.nonzero(sizes < 0.002 * sizes.sum())[0] + 1)] = 0
    ys, xs = np.nonzero(img[..., 3])
    if not len(ys):
        raise ValueError("nothing left after background removal")
    img = img[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    h, w = img.shape[:2]
    k = min(room[0] / w, room[1] / h, 1.0)
    small = (max(1, round(w * k)), max(1, round(h * k)))
    line = ops.hex_rgb(profile.get("outline_color", "#14121c"))
    step = max(1, int(math.sqrt(h * w / 40000)))
    palette = ops.extract_palette([img[::step, ::step]], limit - (1 if width else 0))
    s = ops.remove_orphans(ops.downscale_vote(img, small, palette, profile.get("coverage", 0.45)))
    ys, xs = np.nonzero(s[..., 3])
    if not len(ys):
        raise ValueError("the subject is too thin for this size")
    s = s[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    out = np.zeros((H, W, 4), np.uint8)
    y, x = H - margin - width - s.shape[0], (W - s.shape[1]) // 2
    out[y:y + s.shape[0], x:x + s.shape[1]] = s
    return _outline_once(out, line, width) if width else out


def _outline_once(img: np.ndarray, line, width: int) -> np.ndarray:
    """Outline, but reuse a dark line the picture already has instead of doubling it."""
    solid = img[..., 3] > 0
    edge = solid & np.any([ops._shift(~solid, *d) for d in ops.CROSS], 0)
    dark = edge & (ops.oklab(img[..., :3])[..., 0] < ops.oklab(line)[0] + 0.14)
    out = img.copy()
    out[dark] = [*line, 255]
    full = ops.outline(img, line, width)
    grow = solid & ~dark
    for _ in range(width):
        grow = grow | np.any([ops._shift(grow, *d) for d in ops.CROSS], 0)
    ring = ~solid & (full[..., 3] > 0) & grow
    out[ring] = [*line, 255]
    return out
