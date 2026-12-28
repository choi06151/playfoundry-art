"""Rig-independent pose evaluation used by every generated clip.

Rotations are authored in character axes, relative to the parent, as [pitch, roll, yaw] degrees about X, Y, Z
(applied Y, then X, then Z). The asset faces -Y, its left is +X. Positive pitch leans forward.
Right* bones are authored mirrored: the same numbers on Left* and Right* give a symmetric pose.
Offsets are in limb lengths, so one motion template fits rigs of any size.
"""
import json, math
import numpy as np
from mathutils import Matrix, Quaternion, Vector

TAU = 2 * math.pi


def euler_q(v):
    x, y, z = (math.radians(a) for a in v)
    return Quaternion((0, 0, 1), z) @ Quaternion((1, 0, 0), x) @ Quaternion((0, 1, 0), y)


def frame_q(d0, e0, d1, e1):
    """Rotation taking the orthogonal frame (d0, e0) to (d1, e1)."""
    def basis(d, e):
        d = Vector(d).normalized(); e = Vector(e); e = (e - d * e.dot(d))
        e = e.normalized() if e.length > 1e-6 else d.orthogonal().normalized()
        return Matrix((d, e, d.cross(e))).transposed()
    return (basis(d1, e1) @ basis(d0, e0).transposed()).to_quaternion()


def pchip(ts, vs, periodic):
    """Monotone cubic through keys: no overshoot, so feet never dip under the floor between keys."""
    ts, vs = np.asarray(ts, float), np.asarray(vs, float)
    if len(ts) == 1:
        return lambda t: vs[0]
    h = np.diff(ts); d = np.diff(vs, axis=0) / h[:, None]
    m = np.zeros_like(vs)
    def mid(dl, dr, hl, hr):
        w1, w2 = 2 * hr + hl, hr + 2 * hl
        with np.errstate(divide="ignore", invalid="ignore"):
            r = (w1 + w2) / (w1 / dl + w2 / dr)
        return np.where(dl * dr > 0, r, 0.0)
    for i in range(1, len(ts) - 1):
        m[i] = mid(d[i - 1], d[i], h[i - 1], h[i])
    if periodic:
        m[0] = m[-1] = mid(d[-1], d[0], h[-1], h[0])

    def f(t):
        t = min(max(t, ts[0]), ts[-1])
        i = min(int(np.searchsorted(ts, t, side="right")) - 1, len(h) - 1)
        s = (t - ts[i]) / h[i]
        return ((1 + 2 * s) * (1 - s) ** 2 * vs[i] + s * (1 - s) ** 2 * h[i] * m[i]
                + s * s * (3 - 2 * s) * vs[i + 1] + s * s * (s - 1) * h[i] * m[i + 1])
    return f


class Motion:
    """A clip template: keyframed ("keys") or generated ("gait")."""

    def __init__(self, data, rig):
        self.data, self.rig = data, rig
        self.frames, self.loop = int(data["frames"]), bool(data.get("loop", False))
        self.feet = [l["name"] for l in rig["limbs"] if l["kind"] == "foot"]
        self.curves = {}
        chans = {}
        for key in data.get("keys", []):
            for path, value in self._flat(key):
                chans.setdefault(path, []).append((key["t"], value))
        for path, pts in chans.items():
            if pts[0][0] > 0:
                pts.insert(0, (0.0, pts[0][1] if path[0] in ("hands", "weapon") else [0.0] * len(pts[0][1])))
            if pts[-1][0] < 1:
                pts.append((1.0, pts[0][1] if self.loop else pts[-1][1]))
            self.curves[path] = pchip([p[0] for p in pts], [p[1] for p in pts], self.loop)

    @staticmethod
    def _flat(key):
        for name, value in key.items():
            if name in ("t", "note"):
                continue
            if isinstance(value, dict):
                for sub, v in value.items():
                    yield (name, sub), list(v) if isinstance(v, (list, tuple)) else [v]
            else:
                yield (name, None), list(value) if isinstance(value, (list, tuple)) else [value]

    def sample(self, t):
        """Channels at t in 0..1: {(kind, name): [values]}."""
        out = {p: [float(x) for x in f(t)] for p, f in self.curves.items()}
        g = self.data.get("gait")
        if g:
            for path, w in g.get("waves", {}).items():
                kind, _, name = path.partition(".")
                p = (kind, name or None)
                val = np.array(w.get("base", out.get(p, [0] * len(w.get("a1", w.get("a2", [0, 0, 0]))))), float)
                for h in (1, 2):
                    if f"a{h}" in w:
                        val = val + np.array(w[f"a{h}"], float) * math.sin(TAU * h * (t + w.get(f"p{h}", 0)))
                out[p] = [float(x) for x in val]
            for foot in self.feet:
                out[("feet", foot)] = self._gait_foot(g, foot, t)
        return out

    def _gait_foot(self, g, foot, t):
        phase = (t + g["phase"][foot]) % 1
        duty, stride = g["duty"], g["stride"]
        x = g.get("width", {}).get(foot, 0)
        shift = g.get("offset_y", {}).get(foot, 0)
        if phase < duty:
            s = phase / duty
            roll = max(0, (s - 0.7) / 0.3) ** 2 * g.get("toe_off", 35)
            return [x, shift + stride * (s - 0.5), 0, roll]
        s = (phase - duty) / (1 - duty)
        ease = s * s * (3 - 2 * s)
        roll = g.get("toe_off", 35) * (1 - s) ** 1.5 * math.cos(s * 2.2) - g.get("toe_up", 12) * math.sin(math.pi * s) * s
        return [x, shift + stride * (0.5 - ease), g["lift"] * math.sin(math.pi * s) ** 1.3 if s < 1 else 0, roll * (1 - s ** 4)]

    def contacts(self, t):
        g = self.data.get("gait")
        if g:
            return {f: ((t + g["phase"][f]) % 1) < g["duty"] * 0.7 for f in self.feet}
        return {}


class Solver:
    def __init__(self, arm, rig, objs=()):
        self.rig, self.scale = rig, rig["scale"]
        self.bones = [b for b in arm.data.bones if not b.name.startswith(("CTRL_", "POLE_"))]
        self.rest_q = {b.name: b.matrix_local.to_quaternion() for b in self.bones}
        self.head = {b.name: b.head_local.copy() for b in self.bones}
        self.tail = {b.name: b.tail_local.copy() for b in self.bones}
        self.parent = {b.name: b.parent.name if b.parent else None for b in self.bones}
        self.limbs = {l["name"]: l for l in rig["limbs"]}
        self.owner = {l[k]: l["name"] for l in rig["limbs"] for k in ("upper", "lower", "end")}
        feet = [l for l in rig["limbs"] if l["kind"] == "foot"]
        self.unit = self.limb_length(feet[0]) if feet else self.scale * rig["height"] * 0.45
        self.secondary = {b["name"]: b["secondary"] for b in rig["bones"] if b.get("secondary")}
        self.weapon_pts, self.cloth, self.solids = [], {}, {}
        self._measure(objs)

    def _measure(self, objs):
        """Weapon extents and how far each spring bone's mesh hangs below its tail, for ground contact."""
        wb, pts = self.rig.get("weapon", {}).get("bone"), []
        cloth, solid = [], {}
        for o in objs:
            names = {g.index: g.name for g in o.vertex_groups}
            for v in o.data.vertices:
                if not v.groups:
                    continue
                b = names[max(v.groups, key=lambda g: g.weight).group]
                if b == wb:
                    pts.append(v.co.copy())
                elif b in self.secondary:
                    cloth.append((v.co.copy(), [(names[g.group], g.weight) for g in v.groups]))
                    if self.secondary[b].get("follow"):          # a skirt panel also pads the leg it covers, so a cape stays outside it
                        side = "Right" if b.startswith("Right") else "Left"
                        limb = self.limbs[self.owner[self.secondary[b]["follow"]["bone"]]]
                        near = min((limb[k].replace("Left", side).replace("Right", side) for k in ("upper", "lower")), key=lambda n: self.off_bone(v.co, n).length)
                        solid.setdefault(near, []).append(self.off_bone(v.co, near).length)
                else:
                    solid.setdefault(b, []).append(self.off_bone(v.co, b).length)
        for k in range(3):
            if pts:
                self.weapon_pts += [min(pts, key=lambda c: c[k]), max(pts, key=lambda c: c[k])]

        # Per spring bone: rest positions, weights on the bone's own chain, and weights on everything else.
        self.cloth = {}
        for name in self.secondary:
            sub = {name}
            for b in self.bones:
                if self.parent[b.name] in sub:
                    sub.add(b.name)
            rows = [(co, ws) for co, ws in cloth if dict(ws).get(name, 0) > 0.05 and sum(w for b, w in ws if b in sub and b != name) < 0.5]
            line, up = set(sub), self.parent[name]
            while up:
                line.add(up); up = self.parent[up]
            rows = [(co, ws) for co, ws in rows if sum(w for b, w in ws if b in self.secondary and b not in line) < 0.5]   # the rest belongs to a neighbouring strip
            if rows:
                self.cloth[name] = (np.array([co for co, _ in rows]) - np.array(self.head[name]), np.array([sum(w for b, w in ws if b in sub) for _, ws in rows]),
                                    [(co, [(b, w) for b, w in ws if b not in sub]) for co, ws in rows])
                if self.secondary[name].get("collide"):
                    self.solids[name] = self.body_capsules(name, [co for co, _ in rows], solid)

    def off_bone(self, p, b):
        """Vector from the nearest point of a bone to p, at rest."""
        axis = self.tail[b] - self.head[b]
        return p - self.head[b] - axis * min(1.0, max(0.0, (p - self.head[b]).dot(axis) / axis.length_squared))

    def body_capsules(self, name, points, solid):
        """Trunk and leg bones as capsules sized by their skin: (way out, [(bone, clearance per cloth vertex)]).

        A vertex never has to stay further out than it does at rest, so the rest pose is always free of contact."""
        body, up = [b for l in self.rig["limbs"] if l["kind"] == "foot" for b in (l["upper"], l["lower"], l["end"])], self.parent[name]
        while up:
            body.append(up); up = self.parent[up]
        mid = sum(points, Vector()) / len(points) - self.head[self.rig["body"]]
        side, out = Vector((mid.x, mid.y, 0)).normalized(), []
        for b in body:
            if b not in solid or b in self.secondary:
                continue
            off = [self.off_bone(p, b) for p in points]
            radius = float(np.percentile(solid[b], 55)) + self.secondary[name]["collide"] * self.scale
            out.append((b, np.array([min(radius, o.length * 0.88) if o.dot(side) > 0.35 * o.length else 0.0 for o in off])))
        return side, out

    def drag(self, q, a, name, D, P, behind=0.6):
        """Swing a cloth bone until its skinned vertices clear the floor and the body."""
        if name not in self.cloth:
            return q
        rel, weight, others = self.cloth[name]
        fixed = np.array([sum((w * (P[b] + D[b] @ (co - self.head[b])) for b, w in ws), Vector()) for co, ws in others])
        reach, back = (rel ** 2).sum(1) ** 0.5, D[self.rig["body"]] @ Vector((0, 1, 0))
        side, capsules = self.solids.get(name, (Vector((0, 1, 0)), ()))
        way = D[self.rig["body"]] @ side
        solids = [(np.array(P[b]), np.array(D[b] @ (self.tail[b] - self.head[b])), np.where(reach > 0.4 * reach.max(), keep, 0)) for b, keep in capsules]
        for _ in range(28 if solids else 14):
            pos = rel @ np.array(q.to_matrix()).T
            p = fixed + weight[:, None] * (np.array(a) + pos)
            i = int(p[:, 2].argmin())
            if p[i, 2] < 0.003:
                lever = Vector(pos[i])
                flat = Vector((lever.x, lever.y, 0)) + Vector((back.x, back.y, 0)) * lever.length * behind     # cloth is pushed away behind the body
                if flat.length < 0.05:
                    flat = Vector((0, 0.05, 0))
                step = min(0.3, max(0.015, (0.008 - p[i, 2]) / max(weight[i] * flat.length, 0.02)))
                q = Quaternion(flat.cross(Vector((0, 0, 1))).normalized(), step) @ q
                continue
            worst = (0.002, None)
            for start, axis, keep in solids:                   # distance each vertex must travel along `way` to leave the capsule
                d = p - start
                d = d - np.outer(np.clip(d @ axis / (axis @ axis), 0, 1), axis)
                along, inside = d @ np.array(way), keep ** 2 - (d * d).sum(1)
                need = np.where(inside > 0, np.sqrt(np.maximum(along ** 2 + inside, 0)) - along, 0)
                k = int(need.argmax())
                if need[k] > worst[0]:
                    worst = (float(need[k]), k)
            if worst[1] is None:
                break
            hinge = Vector(pos[worst[1]]).cross(way)
            if hinge.length < 0.02:
                break
            q = Quaternion(hinge.normalized(), min(0.25, max(0.01, worst[0] / max(weight[worst[1]] * hinge.length, 0.03)))) @ q
        return q

    def limit_wrists(self, frames, free=None, degrees=38):
        """Cap wrist speed: gripping a shaft that lines up with the forearm has no unique wrist twist."""
        wb = self.rig.get("weapon", {}).get("bone")
        for l in (l for l in self.rig["limbs"] if l["kind"] == "hand"):
            low, end = l["lower"], l["end"]
            prev = None
            for i, (D, P) in enumerate(frames):
                rel = D[low].inverted() @ D[end]
                if prev is not None:
                    if prev.dot(rel) < 0:
                        rel.negate()
                    ang = prev.rotation_difference(rel).angle
                    if ang > math.radians(degrees):
                        rel = prev.slerp(rel, math.radians(degrees) / ang)
                        D[end] = D[low] @ rel
                        for b in self.bones:
                            if self.parent[b.name] == end and not (b.name == wb and free and free[i] > 0):
                                P[b.name] = P[end] + D[end] @ (self.head[b.name] - self.head[end])
                                if b.name != wb:
                                    D[b.name] = D[end].copy()
                prev = rel

    def ground_weapon(self, Dw, W):
        """Tilt a held weapon so that none of it is under the floor. Returns (rotation, height still missing)."""
        wb = self.rig["weapon"]["bone"]
        low = 0.0
        for _ in range(16):
            pts = [Dw @ (p - self.head[wb]) for p in self.weapon_pts]
            lever = min(pts, key=lambda q: q.z)
            low = W.z + lever.z
            if low >= 0:
                return Dw, 0.0
            flat = Vector((lever.x, lever.y, 0))
            if flat.length < 0.02:
                flat = Vector((0, -0.02, 0))
            need = min(0.3, math.asin(min(1, max(-1, -W.z / lever.length))) - math.asin(max(-1, min(1, lever.z / lever.length))) if W.z < lever.length else 0.3)
            Dw = Quaternion(lever.cross(Vector((0, 0, 1))).normalized(), need + 0.002) @ Dw
        return Dw, max(0.0, -low)

    def limb_length(self, l):
        return (self.tail[l["upper"]] - self.head[l["upper"]]).length + (self.tail[l["lower"]] - self.head[l["lower"]]).length

    def solve(self, ch):
        """Absolute delta rotations D and joint positions P for one frame."""
        D, P, stash = {}, {}, {}
        rig, body = self.rig, self.rig["body"]
        root_off = Vector(ch.get(("root", None), [0, 0, 0])) * self.unit
        free = min(1.0, max(0.0, ch.get(("weapon", "free"), [0.0])[0]))     # 1 = dropped: the weapon follows weapon.pos, not the hand

        def fk(name):
            v = list(ch.get(("rot", name), [0, 0, 0]))
            if name.startswith("Right"):
                v[1], v[2] = -v[1], -v[2]
            return euler_q(v)

        def pos(name):
            par = self.parent[name]
            if par is None:
                return self.head[name] + root_off
            get(par)
            p = P[par] + D[par] @ (self.head[name] - self.head[par])
            if name == body:
                p = p + Vector(ch.get(("hips", None), [0, 0, 0])) * self.unit
            return p

        def two_bone(l, target, pole):
            up, low = l["upper"], l["lower"]
            a = P[up]
            v1, v2 = self.tail[up] - self.head[up], self.head[l["end"]] - self.head[low]
            l1, l2 = v1.length, v2.length
            to = target - a
            folded = math.sqrt(l1 * l1 + l2 * l2 - 2 * l1 * l2 * math.cos(math.radians(38)))   # joints flex 142 deg at most
            dist = min(max(to.length, folded), (l1 + l2) * 0.9995)
            n = to.normalized() if to.length > 1e-6 else Vector((0, 0, -1))
            pole = pole - n * pole.dot(n)
            pole = pole.normalized() if pole.length > 1e-4 else n.orthogonal().normalized()
            ca = max(-1, min(1, (l1 * l1 + dist * dist - l2 * l2) / (2 * l1 * dist)))
            knee = a + n * (l1 * ca) + pole * (l1 * math.sqrt(max(0, 1 - ca * ca)))
            end = a + n * dist
            hinge = n.cross(pole)
            rest_pole = Vector(l["pole"]).normalized()
            chain = self.head[l["end"]] - self.head[up]
            rest_n = chain.normalized()
            rest_hinge = rest_n.cross(rest_pole - rest_n * rest_pole.dot(rest_n)).normalized()
            return frame_q(v1, rest_hinge, knee - a, hinge), frame_q(v2, rest_hinge, end - knee, hinge), knee, end

        def solve_limb(name):
            l = self.limbs[name]
            up, low, end = l["upper"], l["lower"], l["end"]
            P[up] = pos(up)
            Dp = D[self.parent[up]]
            fu = Dp @ fk(up); fl = fu @ fk(low); fe = fl @ fk(end)
            if l["kind"] == "foot":
                w = ch.get(("leg_ik", None), [1.0])[0]
                f = ch.get(("feet", name), [0, 0, 0, 0])
                De = euler_q([f[3] if len(f) > 3 else 0, 0, f[4] if len(f) > 4 else 0])
                ball = self.tail[end] + Vector(f[:3]) * self.unit + root_off
                foot = self.head[end] - self.tail[end]
                if len(f) > 3 and f[3] < 0:                    # heel strike: pivot on the heel, not the ball
                    ball = ball + Vector((0, 0, math.hypot(foot.x, foot.y) * 1.55 * math.sin(math.radians(-f[3]))))
                target = ball + De @ foot
                pole = (D[body] @ Vector(l["pole"])).lerp(Vector(l["pole"]), 0.5)
            else:
                grip = ch.get(("grip", None), [0.0])[0] if name == "L_hand" and rig.get("weapon", {}).get("grip2") else 0.0
                h = ch.get(("hands", name[0]))
                w, De = 0.0, None
                target = Vector()
                pole = D[self.parent[up]] @ Vector(l["pole"])
                if h:
                    w = h[3] if len(h) > 3 else 1.0
                    target = P[up] + Vector(h[:3]) * self.limb_length(l)
                if grip > 0.001:
                    wb = rig["weapon"]["bone"]
                    get(wb)
                    axis = D[wb] @ Vector(rig["weapon"]["axis"])
                    point = P[wb] + axis * rig["weapon"]["grip2"]
                    palm = self.head[wb] - self.head[rig["limbs"][[x["name"] for x in rig["limbs"]].index("R_hand")]["end"]]
                    palm = Vector((-palm.x, palm.y, palm.z))
                    goal = point.copy()
                    for _ in range(3):
                        _, dl, _, _ = two_bone(l, goal, pole)
                        dh = self.align_grip(dl, axis)
                        goal = point - dh @ palm
                    base = target if h else P[up] + fu @ (self.tail[up] - self.head[up]) + fl @ (self.head[end] - self.head[low])
                    target = base.lerp(goal, grip); w = max(w, min(1.0, grip / 0.35))
            if w > 0:
                iu, il, _, _ = two_bone(l, target, pole)
                if w < 1:
                    iu, il = fu.slerp(iu, w), fl.slerp(il, w)
                fu, fl = iu, il
                fe = fe.slerp(De, w) if l["kind"] == "foot" else fl @ fk(end)
                if l["kind"] == "hand":
                    wp = ch.get(("weapon", "dir"))
                    if name == "R_hand" and wp:
                        wb = rig["weapon"]["bone"]
                        loose = Dw = frame_q(rig["weapon"]["axis"], rig["weapon"]["edge"], wp, ch[("weapon", "edge")])
                        for _ in range(3):
                            fe = self.align_grip(fl, Dw @ Vector(rig["weapon"]["axis"]))
                            W = P[up] + fu @ (self.tail[up] - self.head[up]) + fl @ (self.head[end] - self.head[low]) + fe @ (self.head[wb] - self.head[end])
                            Dw, missing = self.ground_weapon(Dw, W)
                            if missing <= 0.002:
                                break
                            target = target + Vector((0, 0, missing * (1 - free)))
                            fu, fl, _, _ = two_bone(l, target, pole)
                        fe = self.align_grip(fl, Dw @ Vector(rig["weapon"]["axis"]))
                        if free:
                            Dw, fe = Dw.slerp(loose, free), fe.slerp(fl @ fk(end), free)
                        stash[wb] = Dw
                    elif name == "L_hand" and grip > 0.001:
                        fe = fe.slerp(self.align_grip(fl, axis), grip)
            stash[up], stash[low], stash[end] = fu, fl, fe

        def get(name):
            if name in D:
                return
            par = self.parent[name]
            if par:
                get(par)
            P[name] = pos(name)
            if name in self.owner:
                if name not in stash:
                    solve_limb(self.owner[name])
                D[name] = stash[name]
            elif rig.get("weapon", {}).get("bone") == name and ("weapon", "dir") in ch:
                D[name] = stash.get(name) or frame_q(rig["weapon"]["axis"], rig["weapon"]["edge"], ch[("weapon", "dir")], ch[("weapon", "edge")])
                if free:                                       # rests on the floor on its lowest point
                    P[name] = P[name].lerp(Vector((root_off.x, root_off.y, 0)) + Vector(ch[("weapon", "pos")]) * self.unit, free)
                    P[name].z = max(P[name].z, 0.002 - min((D[name] @ (q - self.head[name])).z for q in self.weapon_pts))
            elif par in self.owner and self.limbs[self.owner[par]]["kind"] == "foot":
                D[name] = D[par] @ fk(name)                    # toes stay flat while the heel lifts
                f = ch.get(("feet", self.owner[par]), [0, 0, 0, 0])
                w = ch.get(("leg_ik", None), [1.0])[0] * max(0.0, 1 - f[2] / 0.12)
                if len(f) > 3 and f[3] > 0 and w > 0:
                    D[name] = Quaternion((1, 0, 0), -math.radians(min(f[3], 60)) * w) @ D[name]
            else:
                D[name] = (D[par] if par else Quaternion()) @ fk(name)

        for b in self.bones:
            get(b.name)
        return D, P

    def align_grip(self, forearm, direction):
        """Smallest wrist rotation that lines the closed fist up with a shaft."""
        axis = Vector(self.rig["weapon"]["axis"])
        cur = forearm @ axis
        d = Vector(direction).normalized()
        return cur.rotation_difference(d) @ forearm

    def add_secondary(self, frames, dt, loop, wind):
        """Damped-spring follow-through on bones flagged `secondary` (cloaks, tails)."""
        order = [b.name for b in self.bones if b.name in self.secondary]
        n = len(frames)
        own = {b: [D[self.parent[b]].inverted() @ D[b] for D, _ in frames] for b in order}   # authored pose, before springs overwrite it
        for name in order:
            s = self.secondary[name]
            par = self.parent[name]
            if s.get("follow"):
                self.follow(frames, name, own[name], s["follow"])
                continue
            vec = self.tail[name] - self.head[name]
            L = vec.length
            def aim(i):
                D, P = frames[i]
                a = P[par] + D[par] @ (self.head[name] - self.head[par])
                d = D[par] @ own[name][i] @ vec
                droop = s.get("gravity", 0) * (1 - max(-1, min(1, d.normalized().dot(vec.normalized())))) * L
                d = (d + Vector((0, 0, -droop))).normalized() * L
                return a, a + d + Vector(wind) * L
            a, tip = aim(0)
            vel, last = Vector(), None
            seq = list(range(n - 1)) * 3 + [n - 1] if loop else [0] * 5 + list(range(n))
            for step, i in enumerate(seq):
                a, goal = aim(i)
                for _ in range(4):
                    h = dt / 4
                    vel += ((goal - tip) * s["stiffness"] - vel * s["damping"]) * h
                    tip = tip + vel * h
                    r = (tip - a).normalized() if (tip - a).length > 1e-6 else (goal - a).normalized()
                    tip = a + r * L                             # fixed length: lag along the bone cannot bend it
                    vel -= r * vel.dot(r)
                base = goal - a
                want = tip - a
                rot = base.rotation_difference(want) if want.length > 1e-6 else Quaternion()
                if rot.angle > math.radians(48):
                    rot = Quaternion(rot.axis, math.radians(48))
                rot = Quaternion().slerp(rot, min(1.0, s.get("gain", 1.0)))
                base_q = frames[i][0][par] @ own[name][i]
                wind_rot = (base_q @ vec).rotation_difference(goal - a)
                D, P = frames[i]
                if (step >= 2 * (n - 1)) if loop else (step >= 5):
                    P[name] = a
                    final = rot @ wind_rot @ base_q
                    final = self.drag(final, a, name, D, P)
                    if last is not None:
                        turn = last.rotation_difference(final)
                        ang = min(turn.angle, TAU - turn.angle)
                        if ang > math.radians(42):              # no single-frame flips
                            final = last.slerp(final if last.dot(final) >= 0 else -final, math.radians(42) / ang)
                    last = final
                    D[name] = final
            if loop:
                frames[-1][0][name], frames[-1][1][name] = frames[0][0][name].copy(), frames[0][1][name].copy()
            for i in range(n):              # children that are not springs follow rigidly
                D, P = frames[i]
                for b in self.bones:
                    if self.parent[b.name] == name:
                        P[b.name] = P[name] + D[name] @ (self.head[b.name] - self.head[name])
                        if b.name not in self.secondary:
                            D[b.name] = D[name].copy()

    def follow(self, frames, name, own, how):
        """Skirt panel: takes over the swing of a limb bone, `forward` and `back` as shares, so cloth in front of a leg goes with the
        raised thigh and stays hanging when that leg swings back. `other` is the share taken from the opposite leg's forward swing."""
        par, left, right = self.parent[name], how["bone"].replace("Right", "Left"), how["bone"].replace("Left", "Right")
        leg, twin = (right, left) if name.startswith("Right") else (left, right)      # a mirrored bone still carries the name of the left limb
        for i, (D, P) in enumerate(frames):
            def swing(b):
                d = D[par].inverted() @ D[b] @ (self.tail[b] - self.head[b])
                pitch = math.atan2(-d.y, -d.z)
                return max(-0.6, min(1.75, pitch + TAU if pitch < -math.pi / 2 else pitch)), math.asin(max(-1, min(1, d.x / d.length)))
            pitch, side = swing(leg)
            pitch = max(pitch * how.get("forward", 1) if pitch > 0 else pitch * how.get("back", 0), swing(twin)[0] * how.get("other", 0))
            P[name] = P[par] + D[par] @ (self.head[name] - self.head[par])
            q = Quaternion((0, 1, 0), -side * how.get("side", 0.5)) @ Quaternion((1, 0, 0), -pitch)
            D[name] = self.drag(D[par] @ q @ own[i], P[name], name, D, P, 0)

    def local(self, D, P):
        """Pose-bone quaternions, plus locations for the root, body and weapon bones."""
        quats, locs = {}, {}
        for b in self.bones:
            n, par = b.name, self.parent[b.name]
            rel = (D[par].inverted() if par else Quaternion()) @ D[n]
            quats[n] = self.rest_q[n].inverted() @ rel @ self.rest_q[n]
            if par is None or n in (self.rig["body"], self.rig.get("weapon", {}).get("bone")):
                base = P[par] + D[par] @ (self.head[n] - self.head[par]) if par else self.head[n]
                delta = P[n] - base
                locs[n] = self.rest_q[n].inverted() @ ((D[par].inverted() if par else Quaternion()) @ delta)
        return quats, locs
