"""Blueprint part primitives. Each returns (verts, faces, t) where t in 0..1 runs along the part (gradient axis).

Coordinates: metres, Z up, the asset faces -Y, its left side is +X. Faces wind outward.
"""
import math
from mathutils import Matrix, Vector


def _frames(centres, mode):
    out = []
    n = len(centres)
    for i in range(n):
        t = centres[min(i + 1, n - 1)] - centres[max(i - 1, 0)]
        if t.length < 1e-9:
            t = Vector((0, 0, 1))
        t.normalize()
        if mode == "world" or abs(t.z) > 0.72:
            u = Vector((1, 0, 0))
            if mode != "world":
                u = (u - t * u.dot(t)).normalized()
                v = t.cross(u)
            else:
                v = Vector((0, 1, 0)); t = Vector((0, 0, 1)) if t.z >= 0 else Vector((0, 0, -1))
            if v.y < 0:
                v = -v
        else:
            u = t.cross(Vector((0, 0, 1))).normalized()
            v = u.cross(t).normalized()
        out.append((u, v, t))
    return out


def loft(p):
    """rings: [[x, y, z, rx, ry, twist_deg?], ...]. rx is sideways, ry front/back (or up for horizontal limbs).

    segments, cap (both|start|end|none), frame (path|world), folds {count, amp, phase}, jagged {amp, count},
    gap [deg per ring] with gap_dir (deg, 270 = front) for open shells, thickness for cloth, power (superellipse).
    A ring of radius 0 becomes a point.
    """
    rings = [list(r) + [0] * (6 - len(r)) for r in p["rings"]]
    seg = p.get("segments", 8)
    centres = [Vector(r[:3]) for r in rings]
    frames = _frames(centres, p.get("frame", "path"))
    folds, jag = p.get("folds"), p.get("jagged")
    gaps, gap_dir = p.get("gap"), math.radians(p.get("gap_dir", 270))
    power, thick = p.get("power", 2.0), p.get("thickness", 0)
    n = len(rings)
    cum = [0.0]
    for a, b in zip(centres, centres[1:]):
        cum.append(cum[-1] + (b - a).length)
    ts = [c / cum[-1] if cum[-1] else 0 for c in cum]
    closed = not gaps
    cols = seg if closed else seg + 1

    def point(i, k, inset=0.0):
        u, v, t = frames[i]
        rx, ry, tw = rings[i][3:6]
        if closed:
            ang = 2 * math.pi * k / seg + math.pi / seg
        else:
            g = math.radians(gaps[i])
            ang = gap_dir + g / 2 + (2 * math.pi - g) * k / seg
        c, s = math.cos(ang), math.sin(ang)
        if power != 2.0:
            c, s = (math.copysign(abs(x) ** (2 / power), x) for x in (c, s))
        r = 1.0
        if folds:
            r += folds["amp"] * ts[i] ** folds.get("curve", 1.0) * math.cos(folds["count"] * ang + folds.get("phase", 0))
        a = math.radians(tw)
        x, y = max(rx * r - inset, 0) * c, max(ry * r - inset, 0) * s
        x, y = x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)
        q = centres[i] + u * x + v * y
        if jag and i == n - 1:
            q += t * jag["amp"] * (0.5 + 0.5 * math.cos(jag.get("count", seg // 2) * ang + 0.7) + 0.35 * math.sin(3 * ang + jag.get("phase", 0)))
        return q

    verts, faces, tv = [], [], []

    def shell(inset):
        rows = []
        for i in range(n):
            if rings[i][3] < 1e-6 and rings[i][4] < 1e-6:
                away = (centres[i] - centres[1 if i == 0 else i - 1]).normalized() * inset * 1.5
                verts.append(centres[i] - away); tv.append(ts[i]); rows.append([len(verts) - 1] * cols)
            else:
                rows.append(list(range(len(verts), len(verts) + cols)))
                for k in range(cols):
                    verts.append(point(i, k, inset)); tv.append(ts[i])
        return rows

    def add(*ids):
        ids = [x for j, x in enumerate(ids) if x != ids[j - 1]]
        if len(ids) >= 3 and len(set(ids)) == len(ids):
            faces.append(ids)

    outer = shell(0)
    spans = range(seg) if closed else range(cols - 1)
    # u, v, t is right-handed when u x v points along t; otherwise the winding flips.
    u, v, t = frames[len(frames) // 2]
    flip = u.cross(v).dot(t) < 0

    def quad(a, b, c, d, inv=False):
        add(*((d, c, b, a) if flip != inv else (a, b, c, d)))

    for i in range(n - 1):
        for k in spans:
            j = (k + 1) % cols
            quad(outer[i][k], outer[i][j], outer[i + 1][j], outer[i + 1][k])
    if thick:
        inner = shell(thick)
        for i in range(n - 1):
            for k in spans:
                j = (k + 1) % cols
                quad(inner[i][k], inner[i][j], inner[i + 1][j], inner[i + 1][k], inv=True)
        for k in spans:
            j = (k + 1) % cols
            quad(inner[0][k], inner[0][j], outer[0][j], outer[0][k])
            quad(outer[-1][k], outer[-1][j], inner[-1][j], inner[-1][k])
        if not closed:
            for i in range(n - 1):
                quad(inner[i][0], outer[i][0], outer[i + 1][0], inner[i + 1][0])
                quad(outer[i][-1], inner[i][-1], inner[i + 1][-1], outer[i + 1][-1])
    else:
        cap = p.get("cap", "both")
        for end, row, inv in (("start", outer[0], True), ("end", outer[-1], False)):
            if cap in ("both", end) and len(set(row)) > 2:
                verts.append(sum((verts[x] for x in row), Vector()) / len(row)); tv.append(0.0 if end == "start" else 1.0)
                c = len(verts) - 1
                for k in spans:
                    j = (k + 1) % cols
                    a, b = row[k], row[j]
                    if flip != inv:
                        a, b = b, a
                    add(a, b, c)
    return verts, faces, tv


def ellipsoid(p):
    """center, radius [rx, ry, rz], segments, rows. Poles on Z."""
    c, r = Vector(p["center"]), p["radius"]
    seg, rows = p.get("segments", 8), p.get("rows", 5)
    rings = [[c.x, c.y, c.z - r[2], 0, 0]]
    for i in range(1, rows):
        a = math.pi * i / rows
        rings.append([c.x, c.y, c.z - r[2] * math.cos(a), r[0] * math.sin(a), r[1] * math.sin(a)])
    rings.append([c.x, c.y, c.z + r[2], 0, 0])
    return loft({"rings": rings, "segments": seg, "frame": "world"})


def box(p):
    """center, size, taper [x, y] scale of the top face, chamfer (vertical edges)."""
    c, s = Vector(p["center"]), [x / 2 for x in p["size"]]
    tx, ty = p.get("taper", [1, 1])
    ch = p.get("chamfer", 0)

    def outline(kx, ky):
        x, y = s[0] * kx, s[1] * ky
        if not ch:
            return [(-x, -y), (x, -y), (x, y), (-x, y)]
        d = min(ch, x * 0.95, y * 0.95)
        return [(-x + d, -y), (x - d, -y), (x, -y + d), (x, y - d), (x - d, y), (-x + d, y), (-x, y - d), (-x, -y + d)]
    lo, hi = outline(1, 1), outline(tx, ty)
    n = len(lo)
    verts = [c + Vector((x, y, -s[2])) for x, y in lo] + [c + Vector((x, y, s[2])) for x, y in hi]
    faces = [[i, (i + 1) % n, n + (i + 1) % n, n + i] for i in range(n)]
    faces += [list(range(n))[::-1], list(range(n, 2 * n))]
    return verts, faces, [0.0] * n + [1.0] * n


def blade(p):
    """Diamond-section blade. stations: [{p: spine point, a: edge offset, b: back offset, t: half thickness}], normal."""
    nrm = Vector(p.get("normal", [1, 0, 0])).normalized()
    verts, tv, rows = [], [], []
    st = p["stations"]
    for i, s in enumerate(st):
        c, t = Vector(s["p"]), i / (len(st) - 1)
        if not any(s.get("a", [0])) and not any(s.get("b", [0])):
            rows.append([len(verts)] * 4); verts.append(c); tv.append(t)
            continue
        th = s.get("t", 0.01)
        rows.append(list(range(len(verts), len(verts) + 4)))
        verts += [c + Vector(s["a"]), c + nrm * th, c + Vector(s["b"]), c - nrm * th]; tv += [t] * 4
    faces = []
    for r0, r1 in zip(rows, rows[1:]):
        for k in range(4):
            j = (k + 1) % 4
            ids = [r0[k], r0[j], r1[j], r1[k]]
            ids = [x for m, x in enumerate(ids) if x != ids[m - 1]]
            if len(ids) >= 3:
                faces.append(ids)
    for row, rev in ((rows[0], True), (rows[-1], False)):
        if len(set(row)) == 4:
            faces.append(row[::-1] if rev else list(row))
    return verts, faces, tv


BUILDERS = {"loft": loft, "ellipsoid": ellipsoid, "box": box, "blade": blade}


def build(part):
    verts, faces, t = BUILDERS[part["type"]](part)
    x = part.get("transform")
    if x:
        m = Matrix.LocRotScale(Vector(x.get("loc", (0, 0, 0))), None, None)
        rot = x.get("rot", (0, 0, 0))
        r = Matrix.Rotation(math.radians(rot[2]), 4, "Z") @ Matrix.Rotation(math.radians(rot[1]), 4, "Y") @ Matrix.Rotation(math.radians(rot[0]), 4, "X")
        s = Matrix.Diagonal(Vector(list(x.get("scale", (1, 1, 1))) + [1]))
        pivot = Matrix.Translation(Vector(x.get("pivot", (0, 0, 0))))
        full = m @ pivot @ r @ s @ pivot.inverted()
        verts = [full @ v for v in verts]
        if s.determinant() < 0:
            faces = [f[::-1] for f in faces]
    return verts, faces, t


def mirrored(verts, faces):
    return [Vector((-v.x, v.y, v.z)) for v in verts], [f[::-1] for f in faces]


def flip_name(name):
    for a, b in (("Left", "Right"), ("Right", "Left")):
        if name.startswith(a):
            return b + name[len(a):]
    return name
