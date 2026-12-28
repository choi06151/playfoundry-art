"""High-poly building blocks: plate shells with trims and rivets, tubes, blades, simulated cloth, worn PBR materials (Blender 5.x)."""
import math
import bpy, bmesh
import numpy as np
from mathutils import Matrix, Vector, noise

MATS = {}


def link(ob, mat=None):
    bpy.context.scene.collection.objects.link(ob)
    if mat:
        ob.data.materials.append(MATS[mat])
    return ob


def mesh(name, verts, faces, mat, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces); me.validate()
    me.polygons.foreach_set("use_smooth", [smooth] * len(me.polygons))
    return link(bpy.data.objects.new(name, me), mat)


def mod(ob, kind, **kw):
    m = ob.modifiers.new(kind.title(), kind)
    for k, v in kw.items():
        setattr(m, k, v)
    return m


def frame(a, b, front=(0, -1, 0)):
    """Local z runs from a to b, local -y looks to the front."""
    a, b = Vector(a), Vector(b)
    z = (b - a).normalized(); f = Vector(front); y = -(f - z * f.dot(z)).normalized(); x = y.cross(z)
    m = Matrix((x, y, z)).transposed().to_4x4(); m.translation = a
    return m


def _smooth(rows, n):
    """Catmull-Rom through the control rows."""
    r = np.array(rows, float)
    if len(r) < 3:
        return np.array([r[0] + (r[-1] - r[0]) * i / n for i in range(n + 1)])
    p = np.vstack([2 * r[0] - r[1], r, 2 * r[-1] - r[-2]]); out = []
    for i in range(1, len(p) - 2):
        for t in np.linspace(0, 1, n, endpoint=False):
            out.append(.5 * (2 * p[i] + (p[i + 1] - p[i - 1]) * t + (2 * p[i - 1] - 5 * p[i] + 4 * p[i + 1] - p[i + 2]) * t * t + (3 * p[i] - p[i - 1] - 3 * p[i + 1] + p[i + 2]) * t ** 3))
    return np.array(out + [r[-1]])


def tube(name, pts, r, mat, cyclic=False, radii=None, res=4):
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"; cu.bevel_depth, cu.bevel_resolution, cu.use_fill_caps = r, res, True
    s = cu.splines.new("POLY"); s.points.add(len(pts) - 1); s.use_cyclic_u, s.use_smooth = cyclic, True
    for i, p in enumerate(pts):
        s.points[i].co = (*p, 1); s.points[i].radius = radii[i] if radii is not None else 1
    return link(bpy.data.objects.new(name, cu), mat)


def ball(name, c, r, mat, scale=(1, 1, 1), seg=16):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=r)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    me.transform(Matrix.Translation(Vector(c)) @ Matrix.Diagonal((*scale, 1))); me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    return link(bpy.data.objects.new(name, me), mat)


class Shell:
    """A curved armour plate. rows: (z, rx, ry[, cx, cy]) in the frame. angle 0 is the front, arc in degrees."""

    def __init__(self, name, M, rows, mat="steel", arc=(-180, 180), seg=56, thick=.006, bump=None, n=4, trim=.005, trim_mat="gold", edges="tb", rivets=0, rivet_t=(.12,), sub=1):
        self.M, self.closed = M, arc[1] - arc[0] >= 359.9
        self.rows = _smooth([tuple(r) + (0,) * (5 - len(r)) for r in rows], n); self.arc = [math.radians(x) for x in arc]; self.bump = bump
        cols = seg if self.closed else seg + 1; R = len(self.rows)
        v = [self.P(self.arc[0] + (self.arc[1] - self.arc[0]) * j / seg, i / (R - 1)) for i in range(R) for j in range(cols)]
        f = [(i * cols + j, i * cols + (j + 1) % cols, (i + 1) * cols + (j + 1) % cols, (i + 1) * cols + j) for i in range(R - 1) for j in range(seg)]
        self.ob = mesh(name, v, f, mat)
        mod(self.ob, "SOLIDIFY", thickness=thick, offset=1, use_even_offset=True)
        mod(self.ob, "BEVEL", width=min(.0018, thick * .3), segments=2, limit_method="ANGLE", angle_limit=.7)
        if sub:
            mod(self.ob, "SUBSURF", levels=sub, render_levels=sub)
        self.name, self.thick, a0, a1 = name, thick, *self.arc
        if trim:
            for e, t in (("t", 1), ("b", 0)):
                if e in edges:
                    self.ring(t, trim, trim_mat)
            if "s" in edges and not self.closed:
                for a in (a0, a1):
                    tube(name + "_side", [self.P(a, t, thick * .5) for t in np.linspace(0, 1, 40)], trim, trim_mat)
        for t in rivet_t if rivets else ():
            for k in range(rivets):
                a = a0 + (a1 - a0) * (k + .5) / rivets
                ball(name + "_rivet", self.P(a, t, thick), .0062, trim_mat, seg=12)

    def P(self, a, t, off=0):
        x = max(0, min(1, t)) * (len(self.rows) - 1); i = min(int(x), len(self.rows) - 2); z, rx, ry, cx, cy = self.rows[i] + (self.rows[i + 1] - self.rows[i]) * (x - i)
        k = 1 + (self.bump(a, t) if self.bump else 0)
        return self.M @ Vector((cx + math.sin(a) * (rx * k + off), cy - math.cos(a) * (ry * k + off), z))

    def ring(self, t, r, mat, off=None):
        a0, a1 = self.arc; n = 120
        tube(self.name + "_trim", [self.P(a0 + (a1 - a0) * j / n, t, self.thick * .5 if off is None else off) for j in range(n if self.closed else n + 1)], r, mat, self.closed)

    def draw(self, pts, r, mat="gold", taper=True):
        """Raised ornament: pts are (angle in degrees, t)."""
        n = len(pts)
        tube(self.name + "_ornament", [self.P(math.radians(a), t, self.thick * 1.05) for a, t in pts], r, mat, radii=[.35 + .65 * math.sin(math.pi * (i + .5) / n) for i in range(n)] if taper else None)

    def scroll(self, a, t, size, turn=1, aspect=1.0, r=.0032, mat="gold", start=0.0):
        """A vine spiral. size in degrees; aspect converts degrees to t."""
        self.draw([(a + size * (1 - s) ** .8 * math.cos(start + turn * s * 9.5), t + size * aspect * (1 - s) ** .8 * math.sin(start + turn * s * 9.5)) for s in np.linspace(0, .93, 70)], r, mat)


def lames(name, M, rows, count, overlap=.35, flare=.012, **kw):
    """Overlapping plates along one profile, each a little wider at its free edge."""
    prof = _smooth([tuple(r) + (0,) * (5 - len(r)) for r in rows], 16); N = len(prof) - 1; out = []
    for k in range(count):
        a, b = k / count, min(1, (k + 1 + overlap) / count)
        rr = [prof[int(round((a + (b - a) * s) * N))].copy() for s in (0, .33, .66, 1)]
        for r, s in zip(rr, (1, .66, .33, 0)):
            r[1] += flare * s; r[2] += flare * s
        out.append(Shell(f"{name}{k}", M, rr, **kw))
    return out


def spike(name, a, b, r, mat, bend=(0, 0, 0), ridges=0):
    a, b, bend = Vector(a), Vector(b), Vector(bend); T = np.linspace(0, 1, 60)
    return tube(name, [a.lerp(b, t) + bend * math.sin(math.pi * t) for t in T], r, mat, radii=[max(.02, (1 - t) ** .75) * (1 + (.09 * math.sin(t * ridges) if ridges else 0)) for t in T], res=8)


def blade(name, outer, inner, M, thick, mat, edge_mat):
    """A blade between a spine and a cutting edge: 2D points in the xz plane of M, ground to a sharp edge."""
    o, i = _smooth(outer, 14), _smooth(inner, 14); n = min(len(o), len(i)); v, f = [], []
    prof = ((0, .55), (.07, 1), (.45, .9), (.60, .62), (.66, .60), (1, .0))
    for k in range(n):
        w = max(.05, 1 - (k / (n - 1)) ** 3)
        for side in (1, -1):
            for s, h in prof:
                p = o[k] + (i[k] - o[k]) * s; v.append(M @ Vector((p[0], side * h * thick * w, p[1])))
    m = len(prof)
    for k in range(n - 1):
        for s in range(m - 1):
            q = (k * 2 * m + s, k * 2 * m + s + 1, (k + 1) * 2 * m + s + 1, (k + 1) * 2 * m + s); f.append(q); f.append(tuple(x + m for x in reversed(q)))
        f.append((k * 2 * m + m, k * 2 * m, (k + 1) * 2 * m, (k + 1) * 2 * m + m))
    ob = mesh(name, v, f, mat, smooth=False); ob.data.materials.append(MATS[edge_mat])
    for p in ob.data.polygons:
        c = sum((ob.data.vertices[x].index % m for x in p.vertices)) / len(p.vertices)
        p.material_index = 1 if c > 3.9 else 0
    return ob


# --- materials --------------------------------------------------------------------------------------------------------

class G:
    """Small node graph writer."""

    def __init__(self, name):
        self.m = bpy.data.materials.new(name); self.t = self.m.node_tree; self.t.nodes.clear(); MATS[name] = self.m
        self.out = self.n("OutputMaterial"); self.co = self.n("TexCoord").outputs["Object"]

    def n(self, kind, _in=None, **kw):
        x = self.t.nodes.new("ShaderNode" + kind)
        for k, v in kw.items():
            setattr(x, k, v)
        for k, v in (_in or {}).items():
            self.set(x.inputs[k], v)
        return x

    def set(self, sock, v):
        if hasattr(v, "links"):
            self.t.links.new(v, sock)
        else:
            sock.default_value = v

    def math(self, op, a, b=0.0, clamp=False):
        x = self.n("Math", operation=op, use_clamp=clamp); self.set(x.inputs[0], a); self.set(x.inputs[1], b); return x.outputs[0]

    def noise(self, scale, detail=6, rough=.6, stretch=None, w=0):
        co = self.co
        if stretch:
            co = self.n("Mapping", {"Vector": co, "Scale": stretch, "Rotation": (w, w * .7, w * 1.3)}).outputs[0]
        return self.n("TexNoise", {"Vector": co, "Scale": scale, "Detail": detail, "Roughness": rough}).outputs[0]

    def ramp(self, v, lo, hi, a=0.0, b=1.0):
        return self.n("MapRange", {"Value": v, "From Min": lo, "From Max": hi, "To Min": a, "To Max": b}, interpolation_type="SMOOTHSTEP").outputs[0]

    def mix(self, f, a, b):
        x = self.n("Mix", data_type="RGBA"); self.set(x.inputs[0], f); self.set(x.inputs[6], a); self.set(x.inputs[7], b); return x.outputs[2]

    def bump(self, h, strength, dist, normal=None):
        x = self.n("Bump", {"Height": h, "Strength": strength, "Distance": dist})
        if normal:
            self.set(x.inputs["Normal"], normal)
        return x.outputs[0]

    def edge(self, radius=.005):
        """1 on convex and concave edges."""
        b = self.n("Bevel", {"Radius": radius}, samples=6).outputs[0]; g = self.n("NewGeometry").outputs["Normal"]
        d = self.n("VectorMath", {0: b, 1: g}, operation="DOT_PRODUCT").outputs["Value"]
        return self.math("SUBTRACT", 1.0, d)

    def ao(self, d=.06):
        return self.n("AmbientOcclusion", {"Distance": d}, samples=6).outputs["AO"]

    def surface(self, **kw):
        b = self.n("BsdfPrincipled", {k.replace("_", " "): v for k, v in kw.items()}); self.t.links.new(b.outputs[0], self.out.inputs[0]); return self.m


def rgb(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c) + (1.0,)


def metal(name, base, worn, rust="4a2412", rust_amount=.5, rough=.38, dents=.35, etch=0):
    g = G(name)
    big, mid, fine = g.noise(5, 8), g.noise(22, 8, .7), g.noise(160, 4)
    ed = g.math("MULTIPLY", g.ramp(g.edge(.007), .004, .07), g.ramp(mid, .36, .56), True)
    dirt = g.math("MULTIPLY", g.ramp(g.ao(), .85, .30), g.ramp(big, .25, .6), True)
    scr = g.math("MAXIMUM", g.ramp(g.noise(9, 3, .5, (1, 26, 1), .5), .655, .69), g.ramp(g.noise(8, 3, .5, (22, 1, 1), 1.1), .665, .70))
    scr = g.math("MULTIPLY", scr, g.ramp(mid, .45, .6))
    ru = g.math("MULTIPLY", g.ramp(g.math("ADD", g.math("MULTIPLY", big, .6), g.math("MULTIPLY", mid, .4)), .51, .62), rust_amount, True)
    col = g.mix(g.ramp(big, .3, .7), rgb(base), tuple(c * 1.9 for c in rgb(base)[:3]) + (1,))
    col = g.mix(g.math("MAXIMUM", ed, g.math("MULTIPLY", scr, .6)), col, rgb(worn))
    grime = g.math("MAXIMUM", dirt, ru); col = g.mix(grime, col, g.mix(mid, rgb("0d0906"), rgb(rust)))
    r = g.math("ADD", g.ramp(mid, .3, .7, rough - .14, rough + .22), g.math("MULTIPLY", grime, .4), True)
    r = g.math("SUBTRACT", r, g.math("MULTIPLY", ed, .14), True)
    nb = g.bump(g.noise(13, 2, .4), dents, .006); nb = g.bump(g.math("SUBTRACT", g.math("MULTIPLY", fine, .35), g.math("MULTIPLY", scr, 1.0)), .35, .0009, nb)
    nb = g.bump(g.math("MULTIPLY", ru, mid), .6, .003, nb)
    if etch:                                                                 # engraved vines: bent cell borders with dirt in the grooves
        warp = g.n("VectorMath", {0: g.co, 1: g.n("VectorMath", {0: g.n("TexNoise", {"Vector": g.co, "Scale": 26.0, "Detail": 1.0}).outputs[1], "Scale": .035}, operation="SCALE").outputs[0]}, operation="ADD").outputs[0]
        v = g.n("TexVoronoi", {"Vector": warp, "Scale": 42.0}, feature="DISTANCE_TO_EDGE").outputs[0]; line = g.ramp(v, .10, .03)
        col = g.mix(g.math("MULTIPLY", line, .85), col, rgb("050403")); r = g.math("ADD", r, g.math("MULTIPLY", line, .3), True); nb = g.bump(g.math("SUBTRACT", 1.0, line), .8, .0016, nb)
    return g.surface(Base_Color=col, Metallic=g.math("SUBTRACT", 1.0, g.math("MULTIPLY", grime, .85)), Roughness=r, Normal=nb)


def cloth(name, a, b, weave=900, sheen=.25):
    g = G(name); big, mid = g.noise(3, 8, .65), g.noise(30, 6)
    x = g.n("SeparateXYZ", {0: g.co})
    w = g.math("MULTIPLY", g.math("SINE", g.math("MULTIPLY", g.math("ADD", x.outputs[0], x.outputs[1]), weave)), g.math("SINE", g.math("MULTIPLY", x.outputs[2], weave)))
    mud = g.math("MULTIPLY", g.ramp(x.outputs[2], .75, .05), g.ramp(mid, .3, .6), True)
    col = g.mix(mud, g.mix(g.ramp(big, .35, .65), rgb(a), rgb(b)), rgb("1c1510"))
    return g.surface(Base_Color=col, Roughness=.88, Sheen_Weight=sheen, Sheen_Roughness=.4, Normal=g.bump(w, .25, .0012, g.bump(mid, .5, .004)))


def mail(name):
    g = G(name); v = g.n("TexVoronoi", {"Vector": g.n("Mapping", {"Vector": g.co, "Scale": (1, 1, 1.5)}).outputs[0], "Scale": 105, "Randomness": .12}, feature="F1").outputs[0]
    ring = g.math("SUBTRACT", 1.0, g.math("ABSOLUTE", g.math("MULTIPLY", g.math("SUBTRACT", v, .34), 5.0)), True)
    return g.surface(Base_Color=g.mix(ring, rgb("050505"), rgb("5b5a58")), Metallic=ring, Roughness=.42, Normal=g.bump(ring, 1.0, .005))


def leather(name):
    g = G(name); m = g.noise(35, 8, .7); v = g.n("TexVoronoi", {"Vector": g.co, "Scale": 260}).outputs[0]
    return g.surface(Base_Color=g.mix(m, rgb("120b07"), rgb("3b2415")), Roughness=g.ramp(m, .3, .7, .45, .75), Normal=g.bump(v, .4, .0015, g.bump(m, .5, .003)))


def glow(name, c, k):
    g = G(name); return g.surface(Base_Color=(0, 0, 0, 1), Emission_Color=rgb(c), Emission_Strength=k)


def bone(name, a="6d5f49", b_="a39576"):
    g = G(name); m, b = g.noise(40, 8, .7), g.noise(6, 5)
    return g.surface(Base_Color=g.mix(g.math("MULTIPLY", g.ramp(g.ao(.05), .9, .4), .9), g.mix(b, rgb(a), rgb(b_)), rgb("1c130b")), Roughness=.6, Normal=g.bump(m, .5, .003))
