"""Build a voxel environment kit (trees, rocks, plants, terrain tiles, props) and an optional diorama from one blueprint.

blender -b --factory-startup --python Scripts/modeling/generate_voxel_environment.py -- \
    --blueprint Templates/Environment/Voxel_Forest.json --out kit.blend --textures Textures --name Voxel_Forest \
    [--seed 7] [--scene_out diorama.blend] [--preview Preview] [--preview_size 1400]
--preview writes grid.png, category_{trees,tiles,props,plants}.png with a _back.png each, and diorama.png.

Everything above "Blender side" is plain numpy, so tests can import this file without Blender.
A grid is an int16 array [x, y, z]: 0 is air, n is palette entry n - 1. Front is -Y. Generators return (grid, origin in voxels).
The kit shares one palette texture. Each colour has four tones (light, base, dark, deep), chosen by face direction and occlusion.
Any generator parameter may be {"range": [lo, hi]} or {"choice": [...]}: it is drawn from the variant's own seed.
Greedy meshing leaves T-junctions between quads of different size; there are never edges shared by 3+ faces.
"""
import colorsys, json, math, sys, zlib
from pathlib import Path
import numpy as np

TONES, CELLS, TEX = 4, (16, 8), 64              # 32 colours x 4 tones = 16 x 8 cells of 4 x 8 pixels
SIDES = {"S": (1, 0), "N": (1, -1), "W": (0, 0), "E": (0, -1)}


def rng_for(*key):
    return np.random.default_rng(zlib.crc32("|".join(map(str, key)).encode()))


# ---------------------------------------------------------------- palette
class Palette:
    """{"leaf": ["#..", "#.."], "red": "#.."} becomes the entries leaf_1, leaf_2, red."""

    def __init__(self, spec):
        self.names, self.colors, self.ramps = [], [], {}
        for ramp, colors in spec.items():
            colors = [colors] if isinstance(colors, str) else colors
            self.ramps[ramp] = (len(self.names), len(colors))
            self.names += [ramp] if len(colors) == 1 else [f"{ramp}_{i + 1}" for i in range(len(colors))]
            self.colors += colors
        if len(self.names) > 32:
            raise SystemExit(f"the palette has {len(self.names)} colours, the limit is 32")

    def pick(self, ramp, t):
        """Voxel value(s) for t in 0..1 along a ramp (dark to light)."""
        if ramp not in self.ramps:
            raise SystemExit(f"unknown palette ramp '{ramp}'")
        start, n = self.ramps[ramp]
        return (start + 1 + np.clip(np.floor(np.asarray(t) * n), 0, n - 1)).astype(np.int16)

    def ramp_of(self, value):
        return next((r for r, (s, n) in self.ramps.items() if s < value <= s + n), None)

    def tone(self, index, tone):
        """Light tones drift to yellow, dark tones to blue, as in hand-painted palettes."""
        h = self.colors[index].lstrip("#")
        hue, sat, val = colorsys.rgb_to_hsv(*(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)))
        dv, ds, pull = ((1.10, 0.94, 0.05), (0.93, 1.0, 0.0), (0.76, 1.06, 0.07), (0.58, 1.08, 0.13))[tone]
        goal = 0.15 if tone == 0 else 0.66
        delta = (goal - hue + 0.5) % 1 - 0.5
        if abs(delta) > 0.42:                   # do not travel across the wheel through another hue
            delta = 0
        return colorsys.hsv_to_rgb((hue + delta * pull) % 1, min(1, sat * ds), min(1, val * dv))

    def texture(self):
        """[row from the bottom, column, RGB] in sRGB 0..1."""
        img = np.zeros((TEX, TEX, 3))
        cw, ch = TEX // CELLS[0], TEX // CELLS[1]
        for i in range(len(self.colors)):
            for t in range(TONES):
                c, r = self.cell(i * TONES + t)
                img[r * ch:(r + 1) * ch, c * cw:(c + 1) * cw] = self.tone(i, t)
        return img

    @staticmethod
    def cell(key):
        return key % CELLS[0], key // CELLS[0]

    @staticmethod
    def uv(key):
        c, r = Palette.cell(key)
        return (c + 0.5) / CELLS[0], (r + 0.5) / CELLS[1]


# ---------------------------------------------------------------- grid helpers
def noise(shape, scale, rng):
    """Smooth value noise in 0..1 with features about `scale` voxels wide."""
    lat = rng.random([int(s / scale) + 3 for s in shape])
    for ax, n in enumerate(shape):
        x = np.arange(n) / scale; i = x.astype(int); f = x - i; f = f * f * (3 - 2 * f)
        f = f.reshape([-1 if a == ax else 1 for a in range(len(shape))])
        lat = np.take(lat, i, ax) * (1 - f) + np.take(lat, i + 1, ax) * f
    lo, hi = lat.min(), lat.max()
    return (lat - lo) / max(hi - lo, 1e-6)


def coords(shape):
    return np.meshgrid(*(np.arange(n) + 0.5 for n in shape), indexing="ij")


def shift(a, axis, step, fill=0):
    """Value of the neighbour at +step along axis."""
    out = np.full_like(a, fill)
    src, dst = [slice(None)] * 3, [slice(None)] * 3
    src[axis], dst[axis] = (slice(step, None), slice(None, -step)) if step > 0 else (slice(None, step), slice(-step, None))
    out[tuple(dst)] = a[tuple(src)]
    return out


def fill_diagonals(g):
    """Fill one cell wherever two voxels touch along an edge only: that edge would have four faces."""
    g = g.copy()
    for _ in range(200):
        changed = False
        for a, b in ((0, 2), (1, 2), (0, 1)):   # the lower cell is filled first, which supports overhangs
            s = g > 0
            n_a, n_b, n_ab = shift(g, a, 1), shift(g, b, 1), shift(shift(g, a, 1), b, 1)
            rising = s & (n_ab > 0) & ~(n_a > 0) & ~(n_b > 0)
            falling = ~s & ~(n_ab > 0) & (n_a > 0) & (n_b > 0)
            if rising.any():
                idx = np.argwhere(rising); src = g[tuple(idx.T)]; idx[:, a] += 1
                g[tuple(idx.T)] = src; changed = True
            elif falling.any():
                g[falling] = n_a[falling]; changed = True
        if not changed:
            return g
    raise RuntimeError("fill_diagonals did not settle")


def keep_grounded(g):
    """Drop voxels that are not connected to the bottom layer."""
    s = g > 0
    reach = np.zeros_like(s); reach[:, :, 0] = s[:, :, 0]
    while True:
        grown = reach.copy()
        for ax in range(3):
            grown |= shift(reach, ax, 1) | shift(reach, ax, -1)
        grown &= s
        if (grown == reach).all():
            return np.where(reach, g, 0).astype(np.int16)
        reach = grown


def cavities(g):
    """Air cells sealed inside the solid. Their walls are invisible and count as inward-facing parts."""
    air = np.pad(g, 1) == 0
    reach = np.zeros_like(air); reach[0, 0, 0] = True
    while True:
        grown = reach.copy()
        for ax in range(3):
            grown |= shift(reach, ax, 1) | shift(reach, ax, -1)
        grown &= air
        if (grown == reach).all():
            return (air & ~reach)[1:-1, 1:-1, 1:-1]
        reach = grown


def clean_grid(g):
    g = fill_diagonals(keep_grounded(g))
    g[cavities(g)] = g[g > 0][0]                # never visible, so any colour will do
    return g


def finish_grid(g, origin):
    """Clean, crop to the bounding box, and move the origin along."""
    z0 = int(np.argwhere(g.any((0, 1)))[0, 0])
    g = clean_grid(g[:, :, z0:])
    at = np.argwhere(g); lo, hi = at.min(0), at.max(0) + 1
    g = g[lo[0]:hi[0], lo[1]:hi[1], lo[2]:hi[2]]
    o = (hi - lo)[:2] / 2 if origin is None else np.asarray(origin[:2], float) - lo[:2]
    return g, (float(o[0]), float(o[1]), 0.0 if origin is None or len(origin) < 3 else float(origin[2] - z0 - lo[2]))


def exposed_top(g):
    return (g > 0) & (shift(g, 2, 1) == 0)


def exposed(g):
    return (g > 0) & np.logical_or.reduce([shift(g, a, s) == 0 for a in range(3) for s in (1, -1)])


def cap(g, pal, spec, rng):
    """Moss, snow or leaves on upward faces: {"ramp", "amount", "drip"}."""
    if spec:
        top = exposed_top(g) & (noise(g.shape[:2], 2.6, rng)[..., None] > 1 - spec["amount"])
        top[:, :, :spec.get("from", 1)] = False
        t = noise(g.shape, 2.5, rng)
        g[top] = pal.pick(spec["ramp"], t)[top]
        drip = shift(top, 2, 1, False) & (g > 0) & (rng.random(g.shape) < spec.get("drip", 0))
        g[drip] = pal.pick(spec["ramp"], 0.0)
    return g


def sprinkle(g, pal, spec, rng, mask=None):
    """Single accent voxels on the surface, never two side by side: {"ramp", "count"}."""
    if spec:
        ok = exposed(g) & ~(shift(g, 2, 1) > 0) if spec.get("top") else exposed(g)
        cand = np.argwhere(ok if mask is None else ok & mask); rng.shuffle(cand)
        done = []
        for c in cand:
            if len(done) >= spec["count"]:
                break
            if all(np.abs(c - d).sum() > 3 for d in done):
                done.append(c); g[tuple(c)] = pal.pick(spec["ramp"], rng.random())
    return g


def walk(g, a, b, value, thick=1):
    """6-connected voxel line from a to b."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    n = int(np.abs(b - a).sum() * 2) + 1
    prev = None
    for i in range(n + 1):
        c = np.floor(a + (b - a) * i / n).astype(int)
        cells = [c]
        if prev is not None:
            p = prev.copy()
            for ax in (2, 0, 1):
                if p[ax] != c[ax]:
                    p[ax] = c[ax]; cells.append(p.copy())
        for q in cells:
            if (q >= 0).all() and (q + thick <= g.shape).all():
                g[q[0]:q[0] + thick, q[1]:q[1] + thick, q[2]] = value
        prev = c


def blobs(g, pal, items, ramp, rng, rough=0.35, flat=-0.55, power=2.0, bias=0.0, grain=3.0, lump=2.4):
    """Union of ellipsoids (centre, radii). Each one is shaded from its own dark underside to its light top, so clumps read."""
    x, y, z = coords(g.shape)
    best, level = np.full(g.shape, -9.0), np.zeros(g.shape)
    for (cx, cy, cz), (rx, ry, rz) in items:
        d = (np.abs((x - cx) / rx) ** power + np.abs((y - cy) / ry) ** power + np.abs((z - cz) / rz) ** power) ** (1 / power)
        f = np.where((z - cz) / rz < flat, -9.0, 1 - d)
        level = np.where(f > best, (z - cz) / rz, level); best = np.maximum(best, f)
    solid = best + (noise(g.shape, lump, rng) - 0.5) * rough > 0
    t = 0.40 + 0.42 * level + (noise(g.shape, grain, rng) - 0.5) * 0.55 + bias
    g[solid] = pal.pick(ramp, t)[solid]
    return solid


def largest_flat(g, least=2):
    """(area, axis, sign, layer, i0, j0, i1, j1) of the largest flat rectangle at least `least` voxels wide and high on a vertical side."""
    best = (0,)
    for axis in (0, 1):
        for sign in (1, -1):
            face = ((g > 0) & (shift(g, axis, sign) == 0)).transpose(axis, 1 - axis, 2)
            for layer in np.flatnonzero(face.any((1, 2))):
                run = np.zeros(face.shape[1], int)              # filled cells below each height, per column
                for j in range(face.shape[2]):
                    run = np.where(face[layer, :, j], run + 1, 0)
                    for i0 in np.flatnonzero(run >= least):
                        low = run[i0]
                        for i1 in range(i0, len(run)):
                            low = min(low, run[i1])
                            if low < least:
                                break
                            if i1 - i0 + 1 >= least and (i1 - i0 + 1) * low > best[0]:
                                best = (int((i1 - i0 + 1) * low), axis, sign, int(layer), int(i0), int(j - low + 1), i1 + 1, j + 1)
    return best


def chip(g, limit, rng):
    """Knock one-voxel-deep chunks out of the upper corners of flat sides until none is larger than `limit` voxels."""
    for _ in range(60 if limit else 0):
        area, *at = largest_flat(g)
        if area <= limit:
            break
        axis, _, layer, i0, j0, i1, j1 = at
        w, h = max(1, round((i1 - i0) * rng.uniform(.4, .65))), max(1, round((j1 - j0) * rng.uniform(.4, .65)))
        a = i0 if rng.random() < .5 else i1 - w
        cut = [slice(a, a + w)] * 3; cut[axis], cut[2] = layer, slice(j1 - h, j1)
        g[tuple(cut)] = 0
    return g


# ---------------------------------------------------------------- plants
def trunk(g, pal, c, height, r0, r1, ramp, rng, lean=(0, 0), roots=3):
    """Tapered round trunk with a root flare. Returns the centre at a height."""
    x, y, _ = coords(g.shape); tone = noise(g.shape, 1.8, rng)
    at = lambda z: (c[0] + lean[0] * (z / height) ** 1.6, c[1] + lean[1] * (z / height) ** 1.6)
    for z in range(int(height)):
        cx, cy = at(z)
        r = r0 + (r1 - r0) * z / height + (0.6 if z == 0 else 0)
        m = (x[:, :, z] - cx) ** 2 + (y[:, :, z] - cy) ** 2 <= r * r
        g[:, :, z][m] = pal.pick(ramp, tone[:, :, z])[m]
    turn = rng.random() * 6.28
    for k in range(roots):
        a = turn + 6.28 * k / roots + rng.uniform(-.4, .4); reach = r0 + rng.uniform(1.2, 2.2)
        walk(g, (*c, 0), (c[0] + math.cos(a) * reach, c[1] + math.sin(a) * reach, 0), pal.pick(ramp, 0.2))
    return at


def tree(p, rng, pal, vs):
    H, R = p["height"] / vs, p.get("canopy", 0.9) / vs
    style, bark, leaf, bias = p["style"], p.get("bark", "bark"), p.get("leaf", "leaf"), rng.uniform(-.06, .06)
    n = int(R * 3) + 12; n += n % 2
    g = np.zeros((n, n, int(H) + 8), np.int16)
    r0 = p.get("trunk", 0.16) / vs
    half = 0.5 if round(r0 * 2) % 2 else 0.0
    c = (n / 2 + half, n / 2 + half)
    if style == "broadleaf":
        lean = rng.uniform(-1.6, 1.6, 2)
        at = trunk(g, pal, c, H - R * 0.9, r0, r0 * 0.75, bark, rng, lean)
        squash, zc = p.get("squash", 0.8), H - R * p.get("squash", 0.8)
        cx, cy = at(H - R)
        items = [((cx, cy, zc), (R * .80, R * .80, R * squash))]
        count, turn = p.get("clumps", 5), rng.random() * 6.28
        for k in range(count):
            a = turn + 2.4 * k; q = R * rng.uniform(.42, .56); d = R * rng.uniform(.50, .62)
            items.append(((cx + math.cos(a) * d, cy + math.sin(a) * d, zc + R * squash * rng.uniform(-.55, .30)), (q, q, q * .85)))
        for (bx, by, bz), _ in items[1:3]:
            walk(g, (*at(H * .3), H * .3), (bx, by, bz), pal.pick(bark, .3))
        wood = g > 0
        solid = blobs(g, pal, items, leaf, rng, 0.30, bias=bias)
        low = wood & solid & (coords(g.shape)[2] < H - R * squash * 1.5)
        g[low] = pal.pick(bark, 0.4)
        sprinkle(g, pal, p.get("accent"), rng, solid)
        if p.get("marks"):                      # birch: short dark dashes on a pale trunk
            m = (g > 0) & ~solid & (rng.random(g.shape) < .16)
            g[m] = pal.pick(p["marks"], 0)
    elif style == "pine":
        trunk(g, pal, c, H - 2, r0, 0.8, bark, rng)
        x, y, _ = coords(g.shape); dx, dy = x[:, :, 0] - c[0], y[:, :, 0] - c[1]
        dist, ang = np.hypot(dx, dy), np.arctan2(dy, dx)
        tiers, z0, lift = p.get("tiers", 5), p.get("clear", 0.18) * H, p.get("step", 2)
        tall = (H - z0) / tiers; tone = noise(g.shape, 3.0, rng)
        for i in range(tiers):
            wide = R * (1 - i / tiers) ** 0.85 + 0.9
            lobes, ph = rng.integers(5, 8), rng.random() * 6.28
            ragged = 1 + 0.09 * np.sin(lobes * ang + ph)
            base, top = int(z0 + i * tall), int(z0 + (i + 1) * tall + (1.2 if i < tiers - 1 else 0))
            for z in range(base, top):
                step = (z - base) // lift * lift    # steps of 2-3 voxels read as boughs
                k = step / max(top - base - 1, 1)
                r = (wide * (1 - 0.78 * k) - (0.9 if z == base else 0)) * ragged
                m = dist <= r
                t = (-0.2 if z == base else 0.42 + 0.35 * (dist > r - 1.6)) + (tone[:, :, base + step] - .5) * .55 + bias
                g[:, :, z][m] = pal.pick(leaf, t)[m]
        mid = int(c[0] - .01), int(c[1] - .01)
        for z in range(int(H) - 2, int(H) + 1):
            g[mid[0], mid[1], z] = pal.pick(leaf, .9)
        cap(g, pal, p.get("cap"), rng)
    elif style == "dead":
        lean = rng.uniform(-2.5, 2.5, 2)
        at = trunk(g, pal, c, H * .8, r0, 0.8, bark, rng, lean, roots=4)
        count, turn = p.get("branches", 5), rng.random() * 6.28
        for k in range(count):
            z = H * (.34 + .42 * k / max(count - 1, 1)); a = turn + 2.4 * k; long = R * rng.uniform(.6, 1.0) * (1.1 - .4 * k / count)
            start = np.array([*at(z), z]); elbow = start + [math.cos(a) * long * .6, math.sin(a) * long * .6, long * .25]
            tip = elbow + [math.cos(a + .5) * long * .4, math.sin(a + .5) * long * .4, long * .7]
            walk(g, start, elbow, pal.pick(bark, .55), 2 if k < 2 else 1); walk(g, elbow, tip, pal.pick(bark, .8))
        walk(g, (*at(H * .8 - 1), H * .8 - 1), (*(np.array(at(H * .8)) + rng.uniform(-2, 2, 2)), H), pal.pick(bark, .8))
        cap(g, pal, p.get("cap"), rng)
    else:
        raise SystemExit(f"unknown tree style '{style}'")
    return finish_grid(g, c)


def bush(p, rng, pal, vs):
    R, H = p["radius"] / vs, p["height"] / vs
    n = int(R * 2.6) + 6
    g = np.zeros((n, n, int(H) + 4), np.int16); c = n / 2
    items, turn = [((c, c, H * .42), (R * .72, R * .72, H * .56))], rng.random() * 6.28
    for k in range(p.get("clumps", 3)):
        a = turn + 2.2 * k; q = R * rng.uniform(.48, .62)
        items.append(((c + math.cos(a) * R * .55, c + math.sin(a) * R * .55, H * rng.uniform(.2, .42)), (q, q, H * .42)))
    blobs(g, pal, items, p.get("leaf", "leaf"), rng, 0.25, flat=-2, bias=rng.uniform(-.05, .05))
    chip(g, p.get("chip"), rng)
    x, y, z = coords(g.shape)
    sprinkle(g, pal, p.get("accent"), rng, z > H * .3)
    return finish_grid(g, None)


def grass(p, rng, pal, vs):
    """form: dome (leafy clump), cattail (leaning stems with thick seed heads above a few blades) or spread (fountain of blades)."""
    H, n, form = p["height"] / vs, 11, p.get("form", "dome")
    g = np.zeros((n, n, int(H) + 5), np.int16)
    ramp, mid = p.get("ramp", "grass"), n // 2
    dark, body, light = pal.pick(ramp, 0), pal.pick(ramp, .5), pal.pick(ramp, .99)
    if form == "spread":                        # blades stand against the centre and step outward at the tip only
        h = max(3, round(H))
        g[mid, mid, :h] = body; g[mid, mid, h - 1] = light; g[mid, mid, 0] = dark
        for i, k in enumerate(rng.permutation(4)[:p.get("blades", 4)]):
            dx, dy = ((1, 0), (0, 1), (-1, 0), (0, -1))[k]
            bend = h - 1 - (i % 2)
            g[mid + dx, mid + dy, :bend] = body; g[mid + dx, mid + dy, 0] = dark
            g[mid + 2 * dx, mid + 2 * dy, bend - 1] = body; g[mid + 2 * dx, mid + 2 * dy, bend] = light
        return finish_grid(g, None)
    if form == "cattail":
        head = pal.pick(p.get("head", "bark"), .9)
        for (x, y), side, k in (((5, 5), 1, 1), ((4, 4), -1, .62))[:p.get("stems", 2)]:
            h = max(6, round(H * k)); long = 4 if h > 8 else 3      # h counts stem and head, the tip comes on top
            bend = (h - long) // 2
            g[x, y, :bend + 1] = dark; g[x + side, y, bend:h] = dark
            x0 = x + side - (side < 0)
            g[x0:x0 + 2, y:y + 2, h - long:h] = head
            g[x + side, y, h] = pal.pick("wood", .9)
        for x, y, h in ((5, 6, 4), (6, 5, 2), (4, 3, 3))[:p.get("blades", 3)]:
            g[x, y, :h] = body; g[x, y, h - 1] = light if h > 2 else body
        return finish_grid(g, None)
    cells = [(x, y) for x in range(n) for y in range(n) if 0 < math.hypot(x - mid, y - mid) < 2.3]
    done = []
    for x, y in [(mid, mid)] + [cells[i] for i in rng.permutation(len(cells))]:
        if len(done) >= p.get("blades", 6):
            break
        close = any(abs(x - a) + abs(y - b) == 1 for a, b in done)
        if close and rng.random() < .55 or any(abs(x - a) == abs(y - b) == 1 for a, b in done):
            continue                            # few direct neighbours and no diagonal ones, so blades stay separate
        h = max(1, round(H * rng.uniform(.8, 1.1) * (1 - .22 * math.hypot(x - mid, y - mid))))
        done.append((x, y))
        g[x, y, :h] = body; g[x, y, 0] = dark
        g[x, y, h - 1] = light if h > 1 else body
    return finish_grid(g, None)


def flower(p, rng, pal, vs):
    n, H = 13, p["height"] / vs
    g = np.zeros((n, n, int(H * 1.4) + 5), np.int16)
    spots = [(6, 6)] + [[(2, 4), (9, 3), (4, 9), (10, 9)][i] for i in rng.permutation(4)]
    for i, (x, y) in enumerate(spots[:p.get("count", 3)]):
        h = max(2, round(H * (1 if i == 0 else rng.uniform(.5, .85))))
        g[x, y, :h] = pal.pick("grass", .1)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            g[x + dx, y + dy, h] = pal.pick(p["petal"], .5)
        g[x, y, h] = pal.pick(p.get("heart", "yellow"), .5)
        if i == 0:
            g[x + 1, y, 1] = pal.pick("grass", .9)
    return finish_grid(g, None)


def mushroom(p, rng, pal, vs):
    n, H = 19, p["height"] / vs
    g = np.zeros((n, n, int(H) + 6), np.int16); x, y, _ = coords(g.shape); x, y = x[:, :, 0], y[:, :, 0]
    spots = [(9.5, 9.5, 1.0), (3.5, 7.5, .55), (14.5, 5.5, .45)][:p.get("count", 2)]
    for i, (cx, cy, k) in enumerate(spots):
        m = np.hypot(x - cx, y - cy)
        if i:                                   # small ones: thin visible stem, cap in two steps
            toadstool(g, pal, int(cx), int(cy), 0, 4 - i if H * k > 2.4 else 2, p)
            continue
        h, r = max(3, round(H)), p["cap"] / vs
        g[m <= 1.1, :h] = pal.pick(p.get("stem", "cream"), 0)
        for j in range(3):
            g[:, :, h - 1 + j][m <= r * (1, .86, .5)[j] + .15] = pal.pick(p["ramp"], .5)
        if p.get("spots"):
            zone = np.zeros(g.shape, bool); zone[:, :, h:] = (m <= r)[..., None]
            sprinkle(g, pal, {"ramp": p["spots"], "count": 6}, rng, zone)
    return finish_grid(g, None)


def toadstool(g, pal, x, y, z, stem, p):
    """Small mushroom standing on voxel height z: 1-voxel stem, 3 x 3 brim, plus-shaped crown."""
    cap_color = pal.pick(p["ramp"], .5)
    g[x, y, z:z + stem] = pal.pick(p.get("stem", "cream"), 0)
    g[x - 1:x + 2, y - 1:y + 2, z + stem] = cap_color
    g[x - 1:x + 2, y, z + stem + 1] = g[x, y - 1:y + 2, z + stem + 1] = cap_color
    if p.get("spots"):
        g[x, y, z + stem + 1] = pal.pick(p["spots"], .5)


def rock(p, rng, pal, vs):
    S = np.array(p["size"], float) / vs * rng.uniform(.9, 1.1, 3)
    n = np.ceil(S * 1.5).astype(int) + 4
    g = np.zeros(n, np.int16); c = n / 2
    items = [((c[0], c[1], S[2] * .36), tuple(S * [.5, .5, .62]))]
    for k in range(p.get("lumps", 2)):
        a = rng.random() * 6.28; q = rng.uniform(.45, .68)
        items.append(((c[0] + math.cos(a) * S[0] * .36, c[1] + math.sin(a) * S[1] * .36, S[2] * .2), tuple(S * [.5, .5, .62] * q)))
    blobs(g, pal, items, p.get("ramp", "stone"), rng, .16, flat=-2, power=5.0, bias=rng.uniform(-.05, .08), grain=6.0, lump=4.0)
    chip(g, p.get("chip"), rng)
    cap(g, pal, p.get("cap"), rng)
    return finish_grid(g, None)


# ---------------------------------------------------------------- props
def fence(p, rng, pal, vs):
    n, h = round(p.get("length", 2.0) / vs), round(p.get("height", 0.9) / vs)
    g = np.zeros((n, 2, h + 1), np.int16); ramp = p.get("ramp", "wood")
    for z in (round(h * .35), round(h * .72)):
        cut = int(rng.integers(8, 12)) if p.get("broken") and z > h * .5 else n
        g[:cut, 0, z] = pal.pick(ramp, .9 if z < h * .5 else .6)
        if cut < n:
            g[cut + 3:, 0, z] = pal.pick(ramp, .6)
    for i, x in enumerate((n // 4 - 1, n - n // 4 - 1)):         # posts sit inside, so rails of neighbours meet
        top = h + (int(rng.integers(0, 2)) if i else 0)
        g[x:x + 2, :, :top] = pal.pick(p.get("post", "bark"), .9)
        g[x:x + 2, :, 0] = pal.pick(p.get("post", "bark"), 0)
    return finish_grid(g, (n / 2, 1.0, 0))


def log(p, rng, pal, vs):
    L, r = round(p["length"] / vs), p["radius"] / vs
    d = int(math.ceil(r * 2)); w = d + 8
    upright = p.get("upright", False)
    g = np.zeros((L + 2, w, w), np.int16); cy, cz = w / 2, r
    x, y, z = coords(g.shape); m = np.hypot(y - cy, z - cz)
    streak = np.broadcast_to(noise((3, w, w), 1.3, rng)[1], g.shape) + (noise(g.shape, 4, rng) - .5) * .5
    body = (m <= r) & (x < L)
    g[body] = pal.pick(p.get("bark", "bark"), streak)[body]
    for end in ((0,) if upright else (0, L - 1)):
        g[end][m[end] <= r - .9] = pal.pick(p.get("wood", "wood"), .9)
        g[end][m[end] <= r - 1.9] = pal.pick(p.get("wood", "wood"), .1)
    if upright:                                 # a stump is the same log standing on its uncut end
        g = np.flip(np.transpose(g, (2, 1, 0)), 2)
        g = np.pad(g, ((3, 3), (0, 0), (0, 0)))
        z0 = int(np.argwhere(g.any((0, 1)))[0, 0]); g = g[:, :, z0:].copy()
        c = (r + 3, cy); turn = rng.random() * 6.28
        for k in range(4):
            a = turn + 1.57 * k + rng.uniform(-.3, .3); q = r + rng.uniform(.8, 2.0)
            walk(g, (c[0], c[1], 0), (c[0] + math.cos(a) * q, c[1] + math.sin(a) * q, 0), pal.pick(p.get("bark", "bark"), 0), 2)
    else:
        sx = int(L * rng.uniform(.55, .75)); up = int(cz + r)
        g[sx:sx + 2, int(cy):int(cy) + 2, up - 1:up + 2] = pal.pick(p.get("bark", "bark"), .9)
        g[sx:sx + 2, int(cy):int(cy) + 2, up + 1] = pal.pick(p.get("wood", "wood"), .9)
    cap(g, pal, p.get("cap"), rng)
    if p.get("fungus"):
        for x0, stem in ((2, 3), (6, 2)):       # on top of the log, clear of the branch stub
            toadstool(g, pal, x0, int(cy), int(np.flatnonzero(g[x0, int(cy)])[-1]) + 1, stem, {"ramp": p["fungus"], "spots": "cream"})
    return finish_grid(g, None)


def bridge(p, rng, pal, vs):
    L, W = round(p.get("length", 2.0) / vs), round(p.get("width", 1.2) / vs)
    rise, rail = p.get("rise", 0.3) / vs, round(p.get("rail", 0.5) / vs)
    g = np.zeros((L, W, int(rise) + rail + 5), np.int16)
    wood, beam = p.get("ramp", "wood"), p.get("beam", "bark")
    top = [1 + round(rise * math.sin(math.pi * (min(i, L - 1 - i) + .5) / L)) for i in range(L)]
    for x in range(L):
        t = top[x]
        g[x, 1:-1, max(0, t - 2):t] = pal.pick(beam, .1)
        g[x, 1:-1, t - 1] = pal.pick(wood, .9 if (x // 2 + (rng.random() < .12)) % 2 else .2)
        g[x, (0, -1), max(0, t - 2):t] = pal.pick(beam, .9)
        g[x, (0, -1), t + rail - 2] = pal.pick(wood, .2)
    for x in (0, L // 3, L - L // 3 - 2, L - 2):
        t = max(top[x:x + 2])
        for y in (0, W - 1):
            g[x:x + 2, y, max(0, t - 2):t + rail] = pal.pick(beam, .9)
    return finish_grid(g, (L / 2, W / 2, 0))


def stairs(p, rng, pal, vs):
    W, rise, n = round(p.get("width", 1.2) / vs), round(p.get("rise", 1.0) / vs), p.get("steps", 5)
    h, d = rise // n, round(p.get("depth", 0.3) / vs)
    g = np.zeros((W, d * n, rise), np.int16); tone = noise(g.shape, 3.5, rng)
    for i in range(n):
        g[:, d * i:, h * i:h * (i + 1)] = pal.pick(p.get("ramp", "stone"), tone[:, d * i:, h * i:h * (i + 1)] * .62)
        g[:, d * i, h * (i + 1) - 1] = pal.pick(p.get("ramp", "stone"), .99)
        if rng.random() < .8:                   # chipped front corner
            g[0 if rng.random() < .5 else W - 1, d * i, h * (i + 1) - 1] = 0
    cap(g, pal, p.get("cap"), rng)
    return finish_grid(g, None)


# ---------------------------------------------------------------- terrain tiles
class Edges:
    """2D fields that agree on every tile border: the border value depends only on the distance to the nearest corner."""

    def __init__(self, n, rng, seed):
        self.n, self.rng, self.seed = n, rng, seed
        i = np.arange(n); self.sym = np.minimum(i, n - 1 - i)
        w = np.clip(1 - self.sym / 3.0, 0, 1)
        self.wx, self.wy = np.broadcast_to(w[:, None], (n, n)), np.broadcast_to(w[None, :], (n, n))
        self.inner = (1 - self.wx) * (1 - self.wy)      # 0 on the border

    def field(self, key, scale, calm=1.0):
        """calm < 1 pulls the border towards the middle tone, so seams do not draw a frame around each tile."""
        shared = noise((self.n // 2 + 1,), max(scale * .9, 1.01), rng_for(self.seed, "edge", key))[self.sym]
        shared = .5 + (shared - .5) * calm
        ex, ey = np.broadcast_to(shared[None, :], (self.n, self.n)), np.broadcast_to(shared[:, None], (self.n, self.n))
        free = noise((self.n, self.n), scale, self.rng)
        return (self.wx * ex + self.wy * ey + self.inner * free) / (self.wx + self.wy + self.inner)


def channel(n, connect, half, wobble):
    """Signed distance (voxels) to a strip that leaves the tile through the sides in `connect`."""
    q = np.arange(n) + .5 - n / 2; x, y = np.meshgrid(q, q, indexing="ij"); c = n / 2
    step = {"N": (0, 1), "S": (0, -1), "E": (1, 0), "W": (-1, 0)}
    if len(connect) == 2 and not set(connect) in ({"N", "S"}, {"E", "W"}):
        sx, sy = (sum(step[s][k] for s in connect) for k in (0, 1))
        d = np.abs(np.hypot(x - sx * c, y - sy * c) - c)
    else:
        d = np.hypot(x, y) - (1.0 if len(connect) == 1 else 0)
        for s in connect:
            dx, dy = step[s]; along = x * dx + y * dy
            d = np.where(along >= 0, np.minimum(d, np.abs(x * dy + y * dx)), d)
    return d - half - wobble


def tile(p, rng, pal, vs):
    """Terrain block. The walkable surface is z = 0 and the footprint is exact; layers continue below.

    shape flat | path | water (connect: sides such as "NS", "NE", "NESW") | cliff (open: "S", "SE", or "inner") | slope (rises to the back, +Y).
    """
    n, D = round(p.get("size", 2.0) / vs), round(p.get("depth", 1.0) / vs)
    shape, layers = p.get("shape", "flat"), p.get("layers", [["grass", 2], ["dirt", 4], ["stone", 99]])
    E = Edges(n, rng, p["_seed"])
    lift = np.zeros((n, n), int)
    if shape == "slope":
        lift = np.broadcast_to(np.arange(n)[None, :] * D // n, (n, n))
    g = np.zeros((n, n, D + int(lift.max())), np.int16)
    z = np.arange(g.shape[2])[None, None, :]
    depth = (D + lift)[..., None] - 1 - z       # 0 is the surface voxel
    # Strata, with wavy borders and pebbles.
    bounds, total = [], 0
    for i, (ramp, thick) in enumerate(layers):
        total += thick
        bounds.append(total + np.round((E.field(f"b{i}", 3.6) - .5) * (1.6 if i else 2.2 if shape != "slope" else 0)).astype(int) + (lift if i else 0) if total < D else np.full((n, n), 999))    # on slopes only the turf follows the surface
    # The colour field of the strata is one row per height: long horizontal bands, cheap to mesh.
    top = E.field("top", 7.0 if shape == "slope" else 4.0 if shape == "flat" else 5.0, calm=.3)
    if shape == "slope":                        # one tone per step keeps the stairs readable and cheap
        top = top[np.minimum(np.arange(n) // 5 * 5 + 2, n - 1)][:, np.arange(n) // 2 * 2]
        top = np.where(np.minimum(np.arange(n), n - 1 - np.arange(n))[:, None] < 3, .5, top)
    for k in range(g.shape[2]):
        dk = depth[:, :, k]; band = 0.3 + 0.4 * (k // 2 % 2); tone = band + (E.field(f"s{k // 2}", 4.0) - .5) * .5; spots = E.field(f"p{k // 2}", 2.0)
        value, prev = np.zeros((n, n), np.int16), np.zeros((n, n), int)
        for i, (ramp, _) in enumerate(layers):
            inside = (dk >= prev) & (dk < bounds[i])
            t = np.where(dk == 0, top * 1.02, np.where(dk == 1, .2, 0.0)) if i == 0 and pal.ramps[ramp][1] > 2 and ramp != "stone" else tone if i < len(layers) - 1 or len(layers) == 1 else np.full((n, n), band * .8)
            value = np.where(inside, pal.pick(ramp, t), value); prev = bounds[i]
        pebble = (spots > (.95 if shape != "slope" else 2)) & (dk >= bounds[0] + 1) & (dk < bounds[-1 if len(layers) < 2 else 1])
        value = np.where(pebble, pal.pick(p.get("pebble", "stone"), .5), value)
        g[:, :, k] = np.where(dk >= 0, value, 0)
    wobble = (E.field("w", 4.2) - .5) * 2.4 * (E.inner > .95) * (shape != "slope")
    if shape == "path" or p.get("path"):
        d = channel(n, p.get("connect", "NS"), p.get("width", .8) / vs / 2, wobble)
        tone = E.field("path", 5.5)
        if shape == "slope":
            tone = np.broadcast_to(.9 - .7 * (np.arange(n) // 2 % 3 == 1), (n, n))      # log-like treads
        for x, y in np.argwhere(d <= 0):
            s = D + lift[x, y]
            g[x, y, s - 1] = 0; g[x, y, s - 2] = pal.pick(p.get("ramp", "sand"), tone[x, y])
        stones = np.argwhere((d <= -1) & (E.inner == 1) & (rng.random((n, n)) < (.03 if shape == "path" else 0)))
        for x, y in stones:
            g[x, y, D + lift[x, y] - 2] = pal.pick("stone", .9)
    elif shape == "water":
        d = channel(n, p.get("connect", "NS"), p.get("width", 1.2) / vs / 2, wobble)
        tone, foam = E.field("water", 6.5, calm=.3), E.field("foam", 3.4)
        for x, y in np.argwhere(d <= 1):
            wet = d[x, y] <= 0
            g[x, y, D - (3 if wet else 1):] = 0
            if wet:
                shallow = d[x, y] > -1.3 and foam[x, y] > .7
                g[x, y, D - 5:D - 3] = pal.pick(p.get("ramp", "water"), .99 if shallow else tone[x, y] * .8 * .82)
                g[x, y, D - 5] = pal.pick(p.get("ramp", "water"), 0)
            else:
                g[x, y, D - 5:D - 1] = pal.pick(p.get("bank", "sand"), .1); g[x, y, D - 2] = pal.pick(p.get("bank", "sand"), .9)
    elif shape == "cliff":
        i = np.arange(n) + .5
        near = {"S": np.broadcast_to(i[None, :], (n, n)), "N": np.broadcast_to((n - i)[None, :], (n, n)),
                "W": np.broadcast_to(i[:, None], (n, n)), "E": np.broadcast_to((n - i)[:, None], (n, n))}
        opened = p.get("open", "S")
        a, b = (near["S"], near["E"]) if opened in ("SE", "inner") else (near[opened], near[opened])
        R, grow = 11.0, np.zeros((n, n))
        if opened == "SE":
            both = (a < R) & (b < R)
            sd = np.where(both, R - np.hypot(R - a, R - b), np.minimum(a, b))
        elif opened == "inner":
            sd = np.maximum(a, b)               # square notch, which widens by `notch` voxels behind the border
            grow = p.get("notch", 2) * (np.minimum(a, b) > 2)
        else:
            sd = a
        profile = p.get("profile", [7, 7, 8, 8, 6, 6, 4, 4, 2, 0])     # set-back per height: a lip of turf, then rock steps down to the border
        for k in range(D):                      # k counts from the surface down
            r = profile[min(int(k * len(profile) / D), len(profile) - 1)]
            jut = np.round((E.field(f"j{k // 4}", 4.4) - .5) * 2.6 * (E.inner > .6)) if 1 < k < D - 2 and opened != "inner" else 0
            r = np.maximum(r + jut + grow * (1 - k / (D - 1)), 0); layer = g[:, :, D - 1 - k]
            if k > 1:
                layer[sd < r + 4] = pal.pick(p.get("face", "stone"), (.5, .9, .2)[k // 2 % 3])
            layer[sd < r] = 0
    sprinkle(g, pal, p.get("accent"), rng, np.broadcast_to(((E.inner == 1))[..., None], g.shape) & (depth == 0))
    g[:, :, 0][g[:, :, 0] > 0] = pal.pick(layers[-1][0], .1)
    return clean_grid(g), (n / 2, n / 2, float(D))


GENERATORS = {f.__name__: f for f in (tree, bush, grass, flower, mushroom, rock, fence, log, bridge, stairs, tile)}


# ---------------------------------------------------------------- meshing
def face_keys(g):
    """For each of the six directions: palette entry * TONES + tone + 1 on visible faces, else 0."""
    s = g > 0; up = shift(s, 2, 1, False)
    for axis in range(3):
        for sign in (1, -1):
            face = s & ~shift(s, axis, sign, False)
            if axis == 2:
                if sign > 0:                    # top: light, or base at the foot of a wall two or more voxels high
                    wall = np.logical_or.reduce([shift(up & shift(up, 2, 1, False), a, d, False) for a in (0, 1) for d in (1, -1)])
                    tone = np.where(wall, 1, 0)
                else:
                    tone = np.full(g.shape, 3)
            else:                               # side: base, or dark right below an overhang
                tone = np.where(shift(up, axis, sign, False), 2, 1)
            yield axis, sign, np.where(face, (g.astype(int) - 1) * TONES + tone + 1, 0)


def greedy(mask):
    """Rectangles (i0, j0, i1, j1, key) that cover equal cells of a 2D array."""
    m = mask.tolist(); ni, nj = mask.shape
    for i in range(ni):
        j = 0
        while j < nj:
            k = m[i][j]
            if not k:
                j += 1
                continue
            w = 1
            while j + w < nj and m[i][j + w] == k:
                w += 1
            h, row = 1, [k] * w
            while i + h < ni and m[i + h][j:j + w] == row:
                h += 1
            for a in range(i, i + h):
                m[a][j:j + w] = [0] * w
            yield i, j, i + h, j + w, k
            j += w


def mesh_grid(g):
    """(vertices in voxel units, quads, face keys) with outward winding."""
    index, verts, quads, keys = {}, [], [], []
    for axis, sign, key in face_keys(g):
        u, v = (axis + 1) % 3, (axis + 2) % 3
        arr = key.transpose(axis, u, v)
        for layer in np.flatnonzero(arr.any((1, 2))):
            m = arr[layer]; h, w = m.shape          # keep the best of eight scan orders
            options = []
            for fi, fj in ((0, 0), (0, 1), (1, 0), (1, 1)):
                f = m[::-1 if fi else 1, ::-1 if fj else 1]
                for found in (list(greedy(f)), [(a, b, c, d, k) for b, a, d, c, k in greedy(f.T)]):
                    options.append([(h - c if fi else a, w - d if fj else b, h - a if fi else c, w - b if fj else d, k) for a, b, c, d, k in found])
            for i0, j0, i1, j1, k in min(options, key=len):
                quad = []
                for a, b in ((i0, j0), (i1, j0), (i1, j1), (i0, j1)) if sign > 0 else ((i0, j0), (i0, j1), (i1, j1), (i1, j0)):
                    c = [0, 0, 0]; c[axis], c[u], c[v] = int(layer) + (sign > 0), a, b
                    c = tuple(c)
                    if c not in index:
                        index[c] = len(verts); verts.append(c)
                    quad.append(index[c])
                quads.append(quad); keys.append(k - 1)
    return verts, quads, keys


# ---------------------------------------------------------------- blueprint
def resolve(value, rng):
    if isinstance(value, dict):
        if set(value) == {"range"}:
            return float(rng.uniform(*value["range"]))
        if set(value) == {"choice"}:
            return value["choice"][int(rng.integers(len(value["choice"])))]
        return {k: resolve(v, rng) for k, v in value.items()}
    return value


def build_modules(bp, seed=None):
    """{object name: {grid, origin, generator, module}} for every variant."""
    seed, vs, pal, out = bp.get("seed", 0) if seed is None else seed, bp["voxel_size"], Palette(bp["palette"]), {}
    for m in bp["modules"]:
        if m["generator"] not in GENERATORS:
            raise SystemExit(f"{m['name']}: unknown generator '{m['generator']}'. Known: {', '.join(GENERATORS)}")
        variants = m.get("variants", 1)
        variants = [{}] * variants if isinstance(variants, int) else variants
        for i, extra in enumerate(variants):
            name = f"{m['name']}_{chr(65 + i)}"
            rng = rng_for(seed, m["name"], m.get("seed", 0), i)
            params = resolve({**m.get("params", {}), **extra}, rng) | {"_seed": seed}
            grid, origin = GENERATORS[m["generator"]](params, rng, pal, vs)
            out[name] = {"grid": grid, "origin": origin, "generator": m["generator"], "module": m["name"], "params": params}
    return out, pal


def turned(grid, origin, k):
    """Quarter turns counter-clockwise, seen from above."""
    ox, oy, oz = origin
    for _ in range(k % 4):
        grid, ox, oy = np.rot90(grid, 1, (0, 1)), grid.shape[1] - oy, ox
    return grid, (ox, oy, oz)


def compose(bp, modules, pal, seed=None):
    """Place modules on the tile map without voxel overlaps. Returns [{module, location (m), turns}]."""
    sc, vs = bp["scene"], bp["voxel_size"]
    rng = rng_for(bp.get("seed", 0) if seed is None else seed, "scene", sc.get("seed", 0))
    rows = sc["tiles"]; ny, nx = len(rows), len(rows[0])
    first = next(m for m in modules.values() if m["generator"] == "tile")["grid"]
    n, level = first.shape[0], round(sc.get("level", 1.0) / vs)
    base = level                                # world voxel z of the level 0 surface
    world = np.zeros((nx * n, ny * n, base + 3 * level + 70), np.int16)
    out, centre = [], np.array([nx * n / 2, ny * n / 2, base])

    def put(name, corner, k):
        g, o = turned(modules[name]["grid"], modules[name]["origin"], k)
        x, y, z = corner; part = world[x:x + g.shape[0], y:y + g.shape[1], z:z + g.shape[2]]
        part[g > 0] = g[g > 0]
        loc = (np.array(corner) + o - centre) * vs
        out.append({"module": name, "location": [round(float(v), 4) for v in loc], "turns": k})

    for r, row in enumerate(rows):
        for c, code in enumerate(row):
            if not code:
                continue
            name, k, lv = (code.split(":") + ["0", "0"])[:3]
            if name not in modules:
                raise SystemExit(f"scene: unknown tile '{name}'")
            corner = (c * n, (ny - 1 - r) * n)
            for low in range(int(lv)):
                put(sc["fill"], (*corner, base + low * level - level), 0)
            put(name, (*corner, base + int(lv) * level - round(modules[name]["origin"][2])), int(k))
    ground = np.where(world.any(2), world.shape[2] - (world[:, :, ::-1] > 0).argmax(2), 0)
    surface = np.take_along_axis(world, np.maximum(ground - 1, 0)[..., None], 2)[..., 0]
    names = np.array([""] + [pal.ramp_of(i + 1) for i in range(len(pal.names))])[surface]
    placed = []

    def attempt(name, x, y, k, on=None, spacing=0.0, margin=0, clear=0.0):
        """x, y: voxel position of the origin."""
        g, o = turned(modules[name]["grid"], modules[name]["origin"], k)
        cx, cy = round(x - o[0]), round(y - o[1])
        if cx < 0 or cy < 0 or cx + g.shape[0] > world.shape[0] or cy + g.shape[1] > world.shape[1]:
            return False
        if any(math.hypot(x - q[0], y - q[1]) < max(min(spacing, q[2]), clear, q[3]) for q in placed):
            return False
        s = g > 0; cols = s.any(2); low = s.argmax(2)
        top = ground[cx:cx + g.shape[0], cy:cy + g.shape[1]]
        foot = cols & (low == 0)
        z = int((top - low)[cols].max()) if on is None else int(top[foot].max())
        if on is not None:
            m = margin
            zone = (slice(max(cx - m, 0), cx + g.shape[0] + m), slice(max(cy - m, 0), cy + g.shape[1] + m))
            near = foot if not m else np.ones(names[zone].shape, bool)
            if (top[foot] != z).any() or not np.isin(names[zone][near] if m else names[cx:cx + g.shape[0], cy:cy + g.shape[1]][foot], on).all():
                return False
        if (world[cx:cx + g.shape[0], cy:cy + g.shape[1], z:z + g.shape[2]][s[:, :, :world.shape[2] - z]] > 0).any():
            return False
        put(name, (cx, cy, z), k); placed.append((x, y, spacing, clear))
        return True

    for item in sc.get("place", []):            # at: metres from the front left corner of the map
        x, y = (v / vs for v in item["at"])
        if not attempt(item["module"], x, y, item.get("turns", 0), spacing=item.get("spacing", 0.3) / vs, clear=item.get("clear", 0) / vs):
            raise SystemExit(f"scene: {item['module']} at {item['at']} overlaps something or leaves the map")
    for item in sc.get("scatter", []):
        done, options = 0, [k for k, m in modules.items() if m["module"] in item["modules"] or k in item["modules"]]
        x0, y0, x1, y1 = (v / vs for v in item.get("area", [0, 0, nx * n * vs, ny * n * vs]))
        for _ in range(item["count"] * 60):
            if done >= item["count"]:
                break
            name = options[int(rng.integers(len(options)))]
            done += attempt(name, rng.uniform(x0, x1), rng.uniform(y0, y1), int(rng.integers(4)), item.get("on", ["grass"]), item.get("spacing", 0.4) / vs,
                            round(item.get("margin", 0) / vs), item.get("clear", 0) / vs)
    return out


# ================================================================ Blender side
def make_material(name, pal, folder):
    import bpy
    folder.mkdir(parents=True, exist_ok=True)
    img = bpy.data.images.new(f"{name}_basecolor", TEX, TEX, alpha=False)
    img.colorspace_settings.name = "sRGB"
    img.pixels.foreach_set(np.dstack([pal.texture(), np.ones((TEX, TEX))]).astype(np.float32).ravel())
    img.filepath_raw, img.file_format = str(folder / f"{name}_basecolor.png"), "PNG"
    img.save(); img.pack()
    mat = bpy.data.materials.new(f"M_{name}")
    nt = mat.node_tree; nt.nodes.clear()
    bsdf, out, tex = nt.nodes.new("ShaderNodeBsdfPrincipled"), nt.nodes.new("ShaderNodeOutputMaterial"), nt.nodes.new("ShaderNodeTexImage")
    tex.image, tex.interpolation = img, "Closest"
    bsdf.inputs["Roughness"].default_value, bsdf.inputs["Metallic"].default_value = 0.9, 0.0
    nt.links.new(tex.outputs[0], bsdf.inputs["Base Color"]); nt.links.new(bsdf.outputs[0], out.inputs[0])
    return mat


def make_object(name, module, mat, vs, materials):
    import bpy
    verts, quads, keys = mesh_grid(module["grid"])
    co = np.round((np.array(verts, float) - module["origin"]) * vs, 5)
    me = bpy.data.meshes.new(name)
    me.from_pydata(co.tolist(), [], quads); me.materials.append(mat)
    uv = np.repeat(np.array([Palette.uv(k) for k in keys]), 4, axis=0)
    me.uv_layers.new(name="UVMap").data.foreach_set("uv", uv.astype(np.float32).ravel())
    me.attributes.new("as_mat", "INT", "FACE").data.foreach_set("value", [k // TONES for k in keys])
    me.update()
    obj = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(obj)
    obj["as_materials"], obj["as_generator"] = materials, module["generator"]
    return obj


ROWS = (("tree",), ("bush", "rock", "log"), ("fence", "bridge", "stairs"), ("tile",), ("grass", "flower", "mushroom"))


def lay_out(objs, modules, vs, width=18.5, gap=0.6):
    """Preview grid, tall modules at the back."""
    y = 0.0
    for kinds in ROWS:
        line, x, deep = [], 0.0, 0.0
        def flush():
            nonlocal y, line, x, deep
            if line and y:                      # leave room so this row does not hide the one behind
                y -= 1.35 * max(modules[o.name]["grid"].shape[2] for o, _ in line) * vs
            for o, cx in line:
                o.location = [round(v / vs) * vs for v in (cx - x / 2, y - deep / 2)] + [modules[o.name]["origin"][2] * vs]
            if line:
                y -= deep + gap
            line, x, deep = [], 0.0, 0.0
        for name, m in modules.items():
            if m["generator"] in kinds:
                w, d = m["grid"].shape[0] * vs, m["grid"].shape[1] * vs
                if x + w > width:
                    flush()
                line.append((objs[name], x + w / 2)); x += w + gap; deep = max(deep, d)
        flush()


CATEGORIES = {"trees": ("tree",), "tiles": ("tile",), "props": ("rock", "log", "fence", "bridge", "stairs"), "plants": ("bush", "grass", "flower", "mushroom")}


def label(text, spot, size, azimuth, elevation):
    """Dark, shadowless text that faces the camera. `spot` is the middle of its top edge."""
    import bpy
    mat = bpy.data.materials.get("as_label")
    if not mat:
        mat = bpy.data.materials.new("as_label"); nt = mat.node_tree; nt.nodes.clear()
        e, out = nt.nodes.new("ShaderNodeEmission"), nt.nodes.new("ShaderNodeOutputMaterial")
        e.inputs[0].default_value = (.018, .026, .04, 1); nt.links.new(e.outputs[0], out.inputs[0])
    cu = bpy.data.curves.new("as_label", "FONT"); cu.body, cu.size, cu.align_x, cu.align_y = text, size, "CENTER", "TOP"
    cu.materials.append(mat)
    o = bpy.data.objects.new("as_label", cu); o["as_helper"], o.visible_shadow = 1, False
    a, e = math.radians(azimuth), math.radians(elevation)
    toward = np.array([math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)])
    o.location, o.rotation_euler = np.array(spot) + toward * 3, (math.pi / 2 - e, 0, a)     # in front of everything
    bpy.context.collection.objects.link(o)
    return o


def arrange(objs, modules, groups, vs, azimuth, elevation, turns=0, gap=0.35, aspect=1.25, text=0.0):
    """Set the modules out for one camera: rows run across the picture and never hide each other.

    text: letter size as a share of the picture width; 0 is no names. Returns (objects shown, name labels).
    """
    a, e = math.radians(azimuth), math.radians(elevation)
    right, back = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
    boxes = []                                  # per group: name, picture width, depth, height, offset of the box centre, lift
    for kinds in groups:
        boxes.append([])
        for name, m in modules.items():
            if m["generator"] in kinds:
                g, o = turned(m["grid"], m["origin"], turns); w, d, h = (v * vs for v in g.shape)
                boxes[-1].append((name, w * abs(right[0]) + d * abs(right[1]), w * abs(back[0]) + d * abs(back[1]), h, (np.array(g.shape[:2]) / 2 - o[:2]) * vs, o[2] * vs))
    boxes = [b for b in boxes if b]
    size = 0.0                                  # letter size in metres
    span = lambda b: max(b[1], len(b[0]) * size * .62)          # room across the picture for a module and its name

    def rows(limit):
        out = []
        for group in boxes:
            out.append([]); x = 0.0
            for b in group:
                if out[-1] and x + span(b) > limit:
                    out.append([]); x = 0.0
                out[-1].append(b); x += span(b) + gap
        return out

    def score(lines):
        wide = max(sum(span(b) + gap for b in l) for l in lines)
        high = sum(max(b[2] for b in l) * math.sin(e) + max(b[3] for b in l) * math.cos(e) + gap + 2 * size for l in lines)
        return max(wide, high * aspect)

    if not boxes:
        return [], []
    best = lambda: min((rows(max(span(b) for g in boxes for b in g) * k) for k in np.arange(1, 14, .5)), key=score)
    for _ in range(4 if text else 0):           # letters follow the picture width, which follows the letters
        size = text * score(best())
    depth, shown, labels = 0.0, [], []
    for line in best():
        deep, tall = max(b[2] for b in line), max(b[3] for b in line)
        depth -= (tall * math.cos(e) + gap) / math.sin(e) + deep / 2        # forward by what this row would hide
        x = -sum(span(b) + gap for b in line) / 2
        for box in line:
            name, w, centre, lift = box[0], span(box), box[4], box[5]
            spot = right * (x + (w + gap) / 2) + back * depth - centre; x += w + gap
            objs[name].location, objs[name].rotation_euler = (*spot, lift), (0, 0, math.pi / 2 * turns); shown.append(objs[name])
            if text:
                labels.append(label(name, (*(right * (x - (w + gap) / 2) + back * (depth - deep / 2 - .6 * size / math.sin(e))), 0), size, azimuth, elevation))
        depth -= deep / 2 + 2 * size / math.sin(e)
    for o in objs.values():
        o.hide_render = o not in shown
    return shown, labels


def kit_previews(folder, objs, modules, vs, size):
    """grid.png with the whole kit, then category_<name>.png and category_<name>_back.png. Moves the objects: save the kit first."""
    files = {"grid": beauty(Path(folder) / "grid.png", arrange(objs, modules, ROWS, vs, 25, 35)[0], size, 25, 35)}
    for category, kinds in CATEGORIES.items():
        for turns, suffix in ((0, ""), (2, "_back")):
            shown, labels = arrange(objs, modules, [kinds], vs, 32, 30, turns, text=.016)
            if shown:
                name = f"category_{category}{suffix}"
                files[name] = beauty(Path(folder) / f"{name}.png", shown, size, 32, 30, labels=labels)
    return files


def beauty(path, objs, size, azimuth, elevation, floor=True, labels=()):
    """One preview render with a warm sun and soft sky light. Adds helpers to the open scene. `labels` are framed but not lit."""
    import bpy, bl_common as bc
    from mathutils import Vector
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rendering"))
    import render_views as rv
    s = bpy.context.scene
    for o in [o for o in s.objects if o.get("as_helper") and o not in objs and o not in labels]:     # stage of the previous picture
        bpy.data.objects.remove(o)
    rig, cam = rv.stage(size)
    s.eevee.taa_render_samples, s.render.film_transparent = 32, False
    if hasattr(s.eevee, "use_raytracing"):
        s.eevee.use_raytracing = True
    for o in rig.children:
        if o.type == "LIGHT":
            o.parent = None
            if o.name.startswith("key"):
                o.data.energy, o.data.color, o.rotation_euler = 3.1, (1, .94, .84), [math.radians(a) for a in (42, 0, azimuth - 38)]
            else:
                o.data.energy, o.data.use_shadow = (0.35, False) if o.name.startswith("fill") else (0.15, False)
    bg = next(n for n in s.world.node_tree.nodes if n.type == "BACKGROUND"); bg.inputs[0].default_value, bg.inputs[1].default_value = (.68, .77, .90, 1), .54
    lo, hi = (Vector(v) for v in bc.world_bounds(objs)); mid = (lo + hi) / 2
    if floor:
        me = bpy.data.meshes.new("as_floor"); r = 200
        me.from_pydata([(-r, -r, lo.z - .001), (r, -r, lo.z - .001), (r, r, lo.z - .001), (-r, r, lo.z - .001)], [], [(0, 1, 2, 3)])
        me.materials.append(m := bpy.data.materials.new("as_floor")); m.node_tree.nodes.clear()
        b, out = m.node_tree.nodes.new("ShaderNodeBsdfDiffuse"), m.node_tree.nodes.new("ShaderNodeOutputMaterial")
        b.inputs[0].default_value = (.42, .48, .50, 1); m.node_tree.links.new(b.outputs[0], out.inputs[0])
        f = bpy.data.objects.new("as_floor", me); f["as_helper"] = 1; s.collection.objects.link(f)
    # Frame the projected bounding boxes.
    a, e = math.radians(azimuth), math.radians(elevation)
    right = Vector((math.cos(a), math.sin(a), 0)); toward = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e))); up = toward.cross(right)
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) - mid for o in (*objs, *labels) for c in o.bound_box]
    us, vs_ = [p.dot(right) for p in pts], [p.dot(up) for p in pts]
    w, h = max(us) - min(us), max(vs_) - min(vs_)
    rv.aim(rig, cam, mid + right * ((max(us) + min(us)) / 2 + .03 * max(w, h)) + up * (max(vs_) + min(vs_)) / 2, max(w, h) / 2, azimuth, elevation)
    wide, high = w + .16 * max(w, h), h + .08 * max(w, h)       # room for shadows, which fall to the right
    wide = max(wide, high / 1.6)
    s.render.resolution_x, s.render.resolution_y = size, max(64, round(size * high / wide))
    cam.data.sensor_fit, cam.data.ortho_scale = "HORIZONTAL", wide
    cam.data.clip_end = 1000                    # the floor must reach past the picture
    return rv.shoot(path)


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
    import bpy, bl_common as bc
    args = bc.script_args(["blueprint", "out", "textures", "name"], {"seed": None, "scene_out": None, "preview": None, "preview_size": 1400})
    path = Path(args["blueprint"])
    bp = json.loads((path if path.is_absolute() else bc.ROOT / path).read_text(encoding="utf-8"))
    name, vs, previews = args["name"], bp["voxel_size"], {}
    modules, pal = build_modules(bp, args["seed"])
    bc.reset()
    mat = make_material(name, pal, Path(args["textures"]))
    materials = json.dumps({n: {"color": c, "roughness": 0.9} for n, c in zip(pal.names, pal.colors)})
    objs = {n: make_object(n, m, mat, vs, materials) for n, m in modules.items()}
    lay_out(objs, modules, vs)
    bc.save_blend(args["out"])
    report = {n: {"triangles": bc.tri_count(o), "size": [round(v * vs, 3) for v in modules[n]["grid"].shape], "generator": modules[n]["generator"]} for n, o in objs.items()}
    if args["preview"]:
        previews = kit_previews(args["preview"], objs, modules, vs, args["preview_size"])
    placed = []
    if bp.get("scene") and (args["scene_out"] or args["preview"]):
        placed = compose(bp, modules, pal, args["seed"])
        meshes = {n: o.data for n, o in objs.items()}
        for o in list(bpy.context.scene.objects):
            bpy.data.objects.remove(o)
        items = []
        for i, q in enumerate(placed):
            o = bpy.data.objects.new(f"Scene_{i:03d}_{q['module']}", meshes[q["module"]])
            o.location, o.rotation_euler = q["location"], (0, 0, math.pi / 2 * q["turns"])
            o["as_helper"], o["as_materials"] = 1, materials
            bpy.context.collection.objects.link(o); items.append(o)
        bpy.context.view_layer.update()
        if args["preview"]:
            view = bp["scene"].get("view", {})
            previews["diorama"] = beauty(Path(args["preview"]) / "diorama.png", items, args["preview_size"], view.get("azimuth", 32), view.get("elevation", 32), floor=False)
        if args["scene_out"]:
            bc.save_blend(args["scene_out"])
    bc.finish(args, modules=report, triangles=sum(r["triangles"] for r in report.values()), palette=len(pal.names), scene_objects=len(placed),
              textures={"basecolor": str(Path(args["textures"]) / f"{name}_basecolor.png")}, material=mat.name, previews=previews)


if __name__ == "__main__":
    main()
