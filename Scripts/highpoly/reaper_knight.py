"""High-poly reaper knight: layered plate, mail, simulated cloak, great scythe. Character faces -Y, Z up, metres.

blender -b --factory-startup -P Scripts/highpoly/reaper_knight.py -- --out knight.blend
"""
import math, random, sys
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / "lib")]
import bpy, bmesh
import numpy as np
from mathutils import Matrix, Vector, noise
import bl_common as bc
from hp_lib import *

J = {"hip": (0, 0, 1.06), "neck": (0, .01, 1.80), "head": (0, -.03, 1.90),
     "sh.R": (-.275, .01, 1.69), "el.R": (-.50, .00, 1.43), "ha.R": (-.62, -.27, 1.47),
     "sh.L": (.275, .01, 1.69), "el.L": (.46, .06, 1.39), "ha.L": (.53, -.10, 1.13),
     "th.R": (-.125, 0, 1.04), "kn.R": (-.20, -.09, .58), "an.R": (-.235, -.05, .12),
     "th.L": (.125, 0, 1.04), "kn.L": (.19, .01, .58), "an.L": (.245, .09, .12)}
UP = Matrix.Identity(4)
gauss = lambda a, c, w: math.exp(-((a - c) / w) ** 2)


def materials():
    metal("steel", "3b3e44", "c9c4b8", rough=.34, rust_amount=.75)
    metal("etched", "303238", "c9c4b8", rough=.36, rust_amount=.6, etch=1)
    metal("steel_dark", "1c1d21", "9a958b", rough=.40, rust_amount=.6)
    metal("gold", "6b4a1c", "d9b26a", rust="1a140a", rust_amount=.6, rough=.32, dents=.15)
    metal("blade", "34363a", "c8c6c0", rust="3a130c", rust_amount=.55, rough=.28)
    metal("blade_edge", "8c8e90", "e8e6e0", rust="3a130c", rust_amount=.25, rough=.18, dents=.1)
    cloth("cloak", "08080a", "17141a"); cloth("tabard", "2a0608", "3d0c0d")
    mail("mail"); leather("leather"); bone("bone"); bone("horn", "14100d", "4a3f30"); glow("eyes", "ff4a12", 14)
    g = G("void"); g.surface(Base_Color=(.002, .002, .002, 1), Roughness=1)


def torso():
    Shell("mail_torso", UP, [(.98, .19, .15), (1.15, .150, .118), (1.35, .19, .14), (1.55, .21, .15), (1.70, .16, .115), (1.77, .082, .082), (1.88, .070, .074)], "mail", trim=0, thick=.004)
    ridge = lambda a, t: .13 * gauss(a, 0, .13) + .085 * (gauss(a, .66, .36) + gauss(a, -.66, .36)) * gauss(t, .60, .26) - .05 * gauss(a, 0, .5) * gauss(t, .15, .25)
    rows = [(1.19, .150, .122, 0, 0), (1.29, .172, .140, 0, -.004), (1.42, .222, .176, 0, -.014), (1.55, .250, .190, 0, -.012), (1.655, .222, .160, 0, .002), (1.715, .165, .125, 0, .010)]
    c = Shell("cuirass", UP, rows, seg=96, bump=ridge, thick=.007, trim=.006, edges="b", rivets=22, rivet_t=(.06,))
    for s in (1, -1):                                                        # layered breast plates with their own rims
        for k, (a0, a1, t0, t1, off, m) in enumerate(((5, 88, .42, .97, .010, "etched"), (5, 62, .56, .95, .019, "steel"))):
            rr = [(*(lambda q: (q[0], q[1] + off, q[2] + off, q[3], q[4]))(c.rows[int(round((t0 + (t1 - t0) * x) * (len(c.rows) - 1)))]),) for x in np.linspace(0, 1, 7)]
            cutx = lambda a, t, t0=t0, t1=t1: ridge(a, t0 + (t1 - t0) * t)
            q = Shell(f"breast{k}", UP, rr, m, arc=(a0, a1) if s > 0 else (-a1, -a0), seg=44, bump=cutx, thick=.006, trim=.0044, edges="tbs", rivets=9 if k == 0 else 0, rivet_t=(.10,))
            if k:
                q.scroll(s * 33, .52, 19, s, .019, start=.4 if s > 0 else math.pi - .4); q.scroll(s * 17, .30, 7, -s, .019, r=.0024, start=2 if s > 0 else math.pi - 2); q.scroll(s * 50, .22, 7, -s, .019, r=.0024, start=2 if s > 0 else math.pi - 2); q.scroll(s * 50, .80, 7, s, .019, r=.0024, start=1 if s > 0 else math.pi - 1)
        c.draw([(s * (6 + 52 * x ** 1.4), .10 + .34 * x) for x in np.linspace(0, 1, 50)], .0036); c.scroll(s * 30, .20, 9, -s, .0125, r=.0025, start=2.2 if s > 0 else math.pi - 2.2)
    m = c.P(0, .60, .030); skull("chest_skull", m, .050)
    for s in (1, -1):
        for i in range(4):                                                   # wings beside the skull
            a = m + Vector((s * .030, .006, .018 - .017 * i)); spike("wing", a, a + Vector((s * (.120 - .018 * i), .028, .050 - .030 * i)), .0085, "gold", (s * .005, -.012, .012))
    lames("plackart", UP, [(1.10, .160, .134), (1.18, .152, .126), (1.31, .184, .154, 0, -.006)], 4, mat="etched", bump=lambda a, t: .13 * gauss(a, 0, .13), flare=.006, thick=.005, trim=.0032, seg=80, rivets=20, rivet_t=(.25,))
    lames("fauld", UP, [(.90, .275, .232), (1.00, .240, .200), (1.16, .165, .138)], 6, flare=.011, thick=.005, trim=.0036, seg=80, rivets=26, rivet_t=(.22,), bump=lambda a, t: .05 * gauss(a, 0, .15))
    lames("gorget", UP, [(1.675, .205, .160, 0, .004), (1.725, .135, .128, 0, .004), (1.775, .092, .098, 0, 0), (1.835, .088, .096, 0, -.006)], 5, flare=.007, thick=.004, trim=.0036, seg=72, bump=lambda a, t: .09 * gauss(a, 0, .2))
    b = Shell("belt", UP, [(1.105, .182, .152), (1.125, .185, .155), (1.145, .180, .150)], "leather", thick=.007, trim=.003, rivets=24, rivet_t=(.5,))
    m = b.P(0, .5, .012); ball("buckle", m, .046, "gold", (1, .35, 1), 32); skull("belt_skull", m + Vector((0, -.018, .004)), .034)
    for s in (1, -1):
        for x, w, L, z in ((.150, .100, .34, 1.02), (.262, .088, .30, 1.03)):
            d = Vector((s * (.35 if x < .2 else 1.6), -1, 0)).normalized(); o = Vector((s * x, -.150 if x < .2 else -.055, z)); M = frame(o, o + Vector((d.x * .10, d.y * .10, -L)), d)
            t = Shell("tasset", M, [(0, w, .05, 0, .045), (L * .33, w * 1.08, .056, 0, .045), (L * .7, w * .96, .05, 0, .045), (L, w * .40, .03, 0, .035)], "etched" if x > .2 else "steel", arc=(-74, 74), seg=48, thick=.006, trim=.0048, edges="tbs", bump=lambda a, t: .14 * gauss(a, 0, .12), rivets=7, rivet_t=(.07,))
            t.scroll(20, .34, 14, 1, .016, start=.5); t.scroll(-20, .34, 14, -1, .016, start=math.pi - .5); t.scroll(14, .66, 9, -1, .014, r=.0025, start=2); t.scroll(-14, .66, 9, 1, .014, r=.0025, start=math.pi - 2)


def skull(name, c, h, front=(0, -1, 0)):
    """A carved skull of half height h: a dense sphere pushed by sockets, nose, cheekbones and jaw."""
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=96, v_segments=72, radius=1); g2 = lambda x, z, cx, cz, wx, wz: math.exp(-((x - cx) / wx) ** 2 - ((z - cz) / wz) ** 2)
    for v in bm.verts:
        x, y, z = v.co; f = max(0, -y) ** .5; ax = abs(x); w = 1.0 if z > -.05 else 1 - .42 * min(1, (-.05 - z) / .75) ** .8
        X, Y, Z = x * .80 * w, y * (.95 if z > -.1 else .95 - .25 * min(1, (-.1 - z) / .9)), z * 1.08
        d = -.40 * g2(ax, z, .36, .02, .20, .19) - .30 * g2(x, z, 0, -.27, .085 + .06 * max(0, -.2 - z), .12) + .12 * g2(ax, z, .36, .27, .26, .08) + .13 * g2(ax, z, .52, -.24, .17, .10) - .13 * g2(ax, z, .52, -.52, .16, .17) + .10 * g2(x, z, 0, -.55, .30, .16)
        if -.72 < z < -.42 and ax < .40:
            d += .035 * abs(math.sin(x * 26)) - .07 * g2(0, z, 0, -.57, 1, .018)
        v.co = (X, Y - d * f * (1 if y < 0 else 0), Z)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); me.transform(Matrix.Translation(Vector(c)) @ Matrix.Scale(h, 4)); me.polygons.foreach_set("use_smooth", [True] * len(me.polygons)); ob = link(bpy.data.objects.new(name, me), "bone")
    for s in (1, -1):
        ball("socket_dark", Vector(c) + Vector((s * .29, -.56, .03)) * h, .135 * h, "void", (1, .5, 1))
    return ob


def pauldron(s):
    c = Vector(J["sh.R" if s < 0 else "sh.L"]) + Vector((s * -.010, 0, .0)); e = Vector(J["el.R" if s < 0 else "el.L"])
    M = frame(c, e, (0, -1, 0)); L = (e - c).length
    lames("pauldron_lame", M, [(L * .72, .098, .098), (L * .45, .122, .122), (L * .10, .142, .142)], 5, flare=.010, mat="etched", seg=64, thick=.005, trim=.0040, rivets=20, rivet_t=(.25,))
    d = Vector((s * .52, 0, .86)).normalized(); M = frame(c - d * .02, c + d, (0, -1, 0)); fl = lambda a, t: .07 * math.cos(a * 3) ** 10 * (1 - t)
    for k, (z0, r, h) in enumerate(((-.045, .176, .10), (.000, .166, .10), (.040, .146, .12))):
        top = [(z0, r, r * 1.04), (z0 + h * .35, r * .97, r), (z0 + h * .75, r * .78, r * .80), (z0 + h, r * .52, r * .54)] if k < 2 else [(z0, r, r * 1.04), (z0 + .045, r * .90, r * .93), (z0 + .085, r * .60, r * .62), (z0 + .105, r * .22, r * .23), (z0 + .110, .003, .003)]
        p = Shell(f"pauldron{k}", M, top, "steel" if k != 1 else "etched", seg=88, thick=.007, trim=.0060, edges="b", rivets=20, rivet_t=(.13,), bump=fl)
    for q in (-52, 0, 52):
        p.scroll(q + (90 if s > 0 else -90), .42, 22, 1 if q > 0 else -1, .0088, start=.6)
    out = p.P(math.radians(90 * s), .42, .012)
    for i, (y, k) in enumerate(((-.085, .13), (-.035, .21), (.030, .25), (.090, .16))):
        a = p.P(math.radians(s * (90 + y * 560)), .55, -.004); b = a + Vector((s * k * .55, y * .55, k)); spike("pauldron_spike", a, b, .021, "steel_dark", (s * .035, 0, -.02), 26)
        F = frame(a, a.lerp(b, .3) + Vector((s * .02, 0, 0))).to_3x3(); tube("spike_ring", [a + (b - a) * .07 + F @ Vector((math.cos(q) * .0215, math.sin(q) * .0215, 0)) for q in np.linspace(0, 6.283, 24, endpoint=False)], .0050, "gold", True)


def capsule(name, a, b, r1, r2, mat, **kw):
    L = (Vector(b) - Vector(a)).length
    return Shell(name, frame(a, b, kw.pop("front", (0, -1, .01))), [(-r1 * .6, r1 * .5, r1 * .5), (0, r1, r1), (L * .5, (r1 + r2) * .53, (r1 + r2) * .53), (L, r2, r2), (L + r2 * .6, r2 * .4, r2 * .4)], mat, seg=20, thick=.0016, trim=0, **kw)


def hand(s, wrist, centre, axis, palm):
    """Gauntlet whose fingers close around a bar through centre along axis. palm points from the bar to the back of the hand."""
    wrist, C, A, B = Vector(wrist), Vector(centre), Vector(axis).normalized(), Vector(palm).normalized(); S = A.cross(B) * s
    back = C + B * .050
    M = frame(wrist, back + (back - wrist).normalized() * .02, B); L = (back - wrist).length
    for k in range(4):
        z = L * (.05 + .27 * k); w = .036 + .0045 * k
        Shell("hand_plate", M, [(z, w, .026), (z + L * .2, w + .003, .029), (z + L * .36, w + .004, .030)], arc=(-100, 100), seg=28, thick=.0035, trim=.0022, edges="t")
    capsule("palm", wrist, back, .030, .036, "leather")
    for f in range(4):
        h = A * (.036 - .024 * f); R = (.034, .035, .034, .031)[f]
        pts = [C + h + (B * math.cos(q) + S * math.sin(q)) * (R + .006) for q in (.35, 1.45, 2.65, 3.75)]
        ball("knuckle", pts[0] + B * .010, .0135, "steel", seg=16); spike("knuckle_spike", pts[0] + B * .018, pts[0] + B * .043, .006, "gold")
        for i in range(3):
            capsule("finger", pts[i], pts[i + 1], .0118 - .0012 * i, .0108 - .0014 * i, "steel_dark")
            ball("joint", pts[i + 1], .0125 - .0014 * i, "steel", seg=14)
        spike("claw", pts[3], pts[3] + (pts[3] - pts[2]).normalized() * .026, .0085, "steel")
    q0 = C + A * .052 + B * .032 - S * .012; q1 = C + A * .046 - S * .040; q2 = C + A * .020 - S * .034 - B * .030
    capsule("thumb", q0, q1, .0135, .0125, "steel_dark"); capsule("thumb", q1, q2, .0125, .009, "steel"); ball("joint", q1, .0145, "steel")


def arm(s):
    k = "R" if s < 0 else "L"; a, e, h = (Vector(J[f"{x}.{k}"]) for x in ("sh", "el", "ha")); out = Vector((s, -.35, 0))
    capsule("mail_arm", a, e, .066, .056, "mail"); capsule("mail_arm", e, h, .052, .036, "mail")
    M = frame(a, e, out); L = (e - a).length
    lames("rerebrace", M, [(L * .30, .078, .078), (L * .62, .076, .076), (L * .92, .066, .066)], 3, flare=.004, thick=.005, trim=.0034, seg=40)
    d = (e - (a + h) / 2).normalized()
    ball("couter", e, .066, "steel", (1, 1, 1), 40)
    Shell("couter_fan", frame(e, e + d, (0, 0, 1)), [(-.012, .098, .098), (.025, .088, .088), (.052, .052, .052), (.068, .010, .010)], seg=56, thick=.005, trim=.004, edges="b", bump=lambda q, t: .14 * math.cos(q * 4) ** 2 * (1 - t))
    spike("couter_spike", e + d * .055, e + d * .15, .015, "steel_dark", (0, 0, .012), 20)
    M = frame(e, h, out); L = (h - e).length
    v = Shell("vambrace", M, [(L * .16, .063, .063), (L * .34, .067, .065), (L * .62, .055, .053), (L * .86, .046, .043)], seg=56, thick=.006, trim=.0046, bump=lambda q, t: .10 * gauss(q, 0, .18), rivets=10, rivet_t=(.09, .91))
    v.scroll(28, .40, 20, 1, .013, start=.5); v.scroll(-28, .40, 20, -1, .013, start=math.pi - .5); v.scroll(24, .72, 14, -1, .012, r=.0026, start=2)
    Shell("cuff", M, [(L * .74, .049, .047), (L * .88, .058, .055), (L * .99, .072, .068)], seg=48, thick=.004, trim=.004, edges="t", bump=lambda q, t: .10 * math.cos(q * 3) ** 6 * t)


def leg(s):
    k = "R" if s < 0 else "L"; a, n, f = (Vector(J[f"{x}.{k}"]) for x in ("th", "kn", "an")); fr = Vector((s * .22, -1, 0))
    capsule("mail_leg", a, n, .098, .068, "mail"); capsule("mail_leg", n, f, .064, .048, "mail")
    M = frame(a, n, fr); L = (n - a).length
    c = Shell("cuisse", M, [(L * .26, .112, .114), (L * .50, .108, .110), (L * .74, .092, .094), (L * .90, .080, .084)], seg=72, thick=.006, trim=.005, bump=lambda q, t: .09 * gauss(q, 0, .15), rivets=14, rivet_t=(.08, .92))
    c.scroll(26, .55, 17, 1, .016, start=.5); c.scroll(-26, .55, 17, -1, .016, start=math.pi - .5)
    d = Vector((fr.x, -1, .1)).normalized()
    for i, (z, r) in enumerate(((-.060, .082), (-.030, .086), (.030, .084), (.058, .078))):
        q = frame(n, f, fr); Shell("poleyn_lame", q, [(z - .022, r, r), (z, r + .005, r + .006), (z + .022, r, r)], arc=(-115, 115), seg=44, thick=.004, trim=.003, edges="tb")
    Shell("poleyn", frame(n + d * .030, n + d, (0, 0, 1)), [(-.010, .084, .092), (.030, .078, .084), (.058, .048, .052), (.074, .008, .008)], seg=56, thick=.006, trim=.0048, edges="b", bump=lambda q, t: .10 * gauss(abs(q), 0, .2) + .10 * gauss(abs(q), math.pi, .2))
    spike("knee_spike", n + d * .095, n + d * .165 + Vector((0, 0, .035)), .014, "gold", (0, 0, -.01), 18)
    for w in (-1, 1):
        for i in range(3):
            o = n + Vector((w * .074, .010, .045 - .040 * i)); spike("knee_wing", o, o + Vector((w * (.060 - .008 * i), .035, .075 - .035 * i)), .011, "steel_dark", (w * .012, 0, 0))
    M = frame(n, f, fr); L = (f - n).length
    g = Shell("greave", M, [(L * .13, .080, .084, 0, 0), (L * .32, .092, .100, 0, .014), (L * .62, .068, .074, 0, .008), (L * .94, .060, .064, 0, 0)], seg=72, thick=.006, trim=.005, bump=lambda q, t: .13 * gauss(q, 0, .13), rivets=12, rivet_t=(.06, .95))
    o = lames("greave_guard", M, [(L * .60, .074, .080, 0, .006), (L * .95, .070, .074, 0, 0)][::-1], 3, mat="etched", flare=.006, arc=(-100, 100), seg=44, thick=.004, trim=.0032, edges="bs", bump=lambda q, t: .13 * gauss(q, 0, .13))
    g.scroll(30, .34, 18, 1, .0125, start=.5); g.scroll(-30, .34, 18, -1, .0125, start=math.pi - .5); g.draw([(12 + 10 * math.sin(x * 9), .5 + .4 * x) for x in np.linspace(0, 1, 50)], .003); g.draw([(-12 - 10 * math.sin(x * 9), .5 + .4 * x) for x in np.linspace(0, 1, 50)], .003)
    fw = Vector((fr.x, -1, 0)).normalized(); heel = Vector((f.x, f.y, .0)) - fw * .075; M = frame(heel, heel + fw, (0, 0, 1))
    prof = [(0, .046, .075), (.07, .055, .118), (.16, .058, .085), (.25, .052, .058), (.33, .020, .030), (.365, .004, .010)]
    P = _smooth_rows(prof); n6 = 7
    Shell("sabaton_sole", M, [(z, x * .96, y * .5) for z, x, y in prof], "leather", arc=(-180, 180), seg=32, thick=.003, trim=0)
    for i in range(n6):
        u, w = i / n6, min(1, (i + 1.4) / n6); r = [P[int(q * (len(P) - 1))].copy() for q in (u, u + (w - u) * .33, u + (w - u) * .66, w)]
        for j, x in enumerate(r):
            x[1] += .006 * (1 - j / 3) + .002; x[2] += .006 * (1 - j / 3) + .002
        Shell("sabaton", M, r, arc=(-92, 92), seg=36, thick=.004, trim=.0028, edges="b", bump=lambda q, t: .07 * gauss(q, 0, .2))


def _smooth_rows(rows):
    from hp_lib import _smooth
    return _smooth(rows, 10)


def helm():
    H = Vector(J["head"]); M = Matrix.Translation(H)
    face = lambda a, t: .34 * gauss(a, 0, .15) * gauss(t, .22, .26) + .06 * gauss(a, 0, .42) + .07 * gauss(abs(a), .78, .16) * gauss(t, .30, .18) - .05 * gauss(abs(a), .45, .14) * gauss(t, .22, .16)
    helmet = Shell("helm", M, [(-.085, .058, .082, 0, -.012), (-.03, .084, .108, 0, -.006), (.04, .102, .120, 0, 0), (.11, .108, .124, 0, .004), (.175, .098, .114, 0, .008), (.225, .062, .078, 0, .012), (.248, .006, .008, 0, .014)], seg=144, bump=face, thick=.006, trim=.005, edges="b", rivets=20, rivet_t=(.05,))
    # eye slits: dark sockets with embers behind, framed in gold
    for s in (1, -1):
        L = [(s * (7 + 33 * x), .440 + .060 * x + .012 * math.sin(math.pi * x)) for x in np.linspace(0, 1, 30)]
        W = [math.sin(math.pi * (.10 + .84 * i / 29)) for i in range(30)]
        tube("slit", [helmet.P(math.radians(a), t, .0055) for a, t in L], .0105, "void", radii=W)
        tube("ember", [helmet.P(math.radians(a), t, .0125) for a, t in L[4:-7]], .0032, "eyes", radii=W[4:-7])
        for o, r in ((.030, .0042), (-.028, .0034)):
            helmet.draw([(a, t + o) for a, t in L], r, "gold", True)
        for i in range(5):                                                   # breaths
            helmet.draw([(s * (13 + 6.5 * i + 3 * x), .10 + .012 * i + .15 * x) for x in np.linspace(0, 1, 14)], .0036, "void")
        helmet.scroll(s * 62, .52, 17, s, .011, start=.5 if s > 0 else math.pi - .5)
        b = H + Vector((s * .092, .010, .135))                               # horns
        spike("horn", b, b + Vector((s * .20, .05, .33)), .036, "horn", (s * .125, -.05, -.060), 110)
        tube("horn_ring", [b + (Vector((s * .75, .1, .45)).normalized() * .012) + (frame(b, b + Vector((s * .85, .1, .40))).to_3x3() @ Vector((math.cos(q) * .036, math.sin(q) * .036, 0))) for q in np.linspace(0, 6.283, 28, endpoint=False)], .0075, "gold", True)
    helmet.draw([(0, t) for t in np.linspace(.02, .36, 20)], .005, "gold", False); helmet.draw([(0, t) for t in np.linspace(.47, .97, 40)], .0055, "gold", False)
    for i, a in enumerate((-64, -40, -18, 0, 18, 40, 64)):                   # crown
        L = .085 - .0008 * abs(a) + (.035 if a == 0 else 0); p = helmet.P(math.radians(a), .60, .004); q = p + Vector((math.sin(math.radians(a)) * .020, -math.cos(math.radians(a)) * .020, L)); spike("crown", p, q, .0095, "gold", (0, 0, 0))
    helmet.ring(.60, .0065, "gold", .008)


def scythe():
    c = Vector(J["ha.R"]) + Vector((-.055, -.075, .0)); ax = Vector((.03, -.04, 1)).normalized(); lo, hi = c - ax * (c.z - .02), c + ax * 1.36
    n = 160; pts = [lo.lerp(hi, t) + Vector((.012 * math.sin(t * 7), .010 * math.sin(t * 9), 0)) * (1 - math.exp(-((t - .53) / .15) ** 2)) for t in np.linspace(0, 1, n)]
    tube("shaft", pts, .0175, "leather", radii=[1 + .10 * noise.noise(Vector((i * .21, 0, 0))) for i in range(n)], res=6)
    for t0, t1 in ((.10, .22), (.42, .66), (.80, .88)):
        w = [lo.lerp(hi, t) + frame(lo, hi).to_3x3() @ Vector((math.cos(q) * .0205, math.sin(q) * .0205, 0)) for t, q in zip(np.linspace(t0, t1, 700), np.linspace(0, (t1 - t0) * 720, 700))]
        tube("wrap", w, .0042, "leather", res=2)
    for t in (.02, .09, .23, .41, .67, .79, .89, .955):
        o = lo.lerp(hi, t); F = frame(lo, hi).to_3x3(); tube("band", [o + F @ Vector((math.cos(q) * .022, math.sin(q) * .022, 0)) for q in np.linspace(0, 6.283, 28, endpoint=False)], .0068, "gold", True)
    spike("butt", lo + ax * .03, lo - ax * .02, .02, "steel_dark")
    x = Vector((1, .10, 0)).normalized(); M = Matrix((x, ax.cross(x).normalized(), ax)).transposed().to_4x4(); M.translation = hi - ax * .06
    blade("scythe_blade", [(-.13, .10), (-.02, .125), (.20, .165), (.48, .130), (.78, -.03), (1.02, -.33)], [(-.10, -.03), (-.02, -.055), (.18, .000), (.43, -.035), (.72, -.16), (1.02, -.33)], M, .016, "blade", "blade_edge")
    for i in range(3):
        a = M @ Vector((-.09 + .13 * i, 0, .10 + .012 * i)); spike("blade_spike", a, a + ax * (.11 - .02 * i) - x * .05, .013, "blade", (-.012, 0, 0))
    o = M @ Vector((0, 0, .035)); ball("socket_plate", o, .062, "steel_dark", (1, .52, 1.25), 40); skull("scythe_skull", o + Vector((0, -.030, .004)), .062)
    for s in (1, -1):
        ball("ember", o + Vector((s * .018, -.030 - .040, .006)), .0034, "eyes")
    links = 13; top = M @ Vector((-.10, 0, .02))
    for i in range(links):                                                   # hanging chain
        p = top - Vector((0, 0, .024 * i)) + Vector((.004 * math.sin(i), 0, 0)); tube("chain", [p + (Vector((math.cos(q) * .0085, 0, math.sin(q) * .016)) if i % 2 else Vector((0, math.cos(q) * .0085, math.sin(q) * .016))) for q in np.linspace(0, 6.283, 20, endpoint=False)], .0030, "steel_dark", True)
    return c, ax


def cloth_piece(name, P, nu, nv, mat, pins, colliders, frames=60, wind=None, tear=.12, seed=3, passes=2):
    """Drape a sheet P(u, v), v from top to bottom; then tear the lower edge."""
    v = [P(i / (nu - 1), j / (nv - 1)) for j in range(nv) for i in range(nu)]
    f = [(j * nu + i, j * nu + i + 1, (j + 1) * nu + i + 1, (j + 1) * nu + i) for j in range(nv - 1) for i in range(nu - 1)]
    ob = mesh(name, v, f, mat); g = ob.vertex_groups.new(name="pin"); g.add([j * nu + i for j in range(nv) for i in range(nu) if pins(i / (nu - 1), j / (nv - 1))], 1, "REPLACE")
    c = mod(ob, "CLOTH"); s = c.settings; s.quality, s.mass, s.tension_stiffness, s.compression_stiffness, s.shear_stiffness, s.bending_stiffness, s.air_damping, s.vertex_group_mass = 8, .35, 25, 25, 8, .35, 1.5, "pin"
    c.collision_settings.distance_min, c.collision_settings.collision_quality, c.collision_settings.use_self_collision, c.collision_settings.self_distance_min = .012, 4, True, .006
    c.point_cache.frame_end = frames; sc = bpy.context.scene; sc.frame_end = frames
    for fr in range(1, frames + 1):
        sc.frame_set(fr)
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get())); old = ob.data; ob.modifiers.clear(); ob.data = me; bpy.data.meshes.remove(old)
    bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table(); idx = {x.index: (x.index % nu / (nu - 1), x.index // nu / (nv - 1)) for x in bm.verts}
    bmesh.ops.delete(bm, geom=[q for q in bm.faces if (lambda u, w: w > 1 - tear * (1.0 + 1.5 * noise.noise(Vector((u * 9, seed, 0))) + 1.1 * noise.noise(Vector((u * 38, seed, 5)))) or (w > .55 and noise.noise(Vector((u * 13, w * 10, seed + 9))) > .60))(*[sum(idx[x.index][k] for x in q.verts) / 4 for k in (0, 1)])], context="FACES")
    bm.to_mesh(me); bm.free(); me.polygons.foreach_set("use_smooth", [True] * len(me.polygons)); me.update()
    mod(ob, "SUBSURF", levels=1, render_levels=passes); mod(ob, "SOLIDIFY", thickness=.004, offset=0)
    t = bpy.data.textures.new(name, "CLOUDS"); t.noise_scale, t.noise_depth = .05, 4; mod(ob, "DISPLACE", texture=t, strength=.007, mid_level=.5, texture_coords="GLOBAL")
    return ob


def cloaks():
    col = []
    def body(name, a, b, r1, r2):
        L = (Vector(b) - Vector(a)).length; o = Shell(name, frame(a, b, (.01, -1, .01)), [(-r1 * .6, r1 * .4, r1 * .4), (0, r1, r1), (L, r2, r2), (L + r2 * .6, r2 * .4, r2 * .4)], "void", seg=24, trim=0, sub=0).ob
        mod(o, "COLLISION"); o.collision.thickness_outer = .012; o.collision.cloth_friction = 12; o.hide_render = True; o["as_helper"] = 1; col.append(o)
    body("c_torso", (0, 0, 1.1), (0, .0, 1.62), .20, .215); body("c_hip", (0, 0, .92), (0, 0, 1.1), .25, .20)
    for s in "RL":
        body("c_sh", (0, .01, 1.66), J[f"sh.{s}"], .13, .155); body("c_arm", J[f"sh.{s}"], J[f"el.{s}"], .11, .10); body("c_th", J[f"th.{s}"], J[f"kn.{s}"], .125, .10); body("c_sn", J[f"kn.{s}"], J[f"an.{s}"], .10, .08)
    me = mesh("c_floor", [(-3, -3, .004), (3, -3, .004), (3, 3, .004), (-3, 3, .004)], [(0, 1, 2, 3)], "void"); mod(me, "COLLISION"); me.hide_render = True; me["as_helper"] = 1; col.append(me)

    def cape(u, v):
        a = math.radians(-86 + 172 * u); fold = math.sin(u * 52) * (.014 + .040 * v) + .02 * math.sin(u * 21 + 1) * v
        r = .215 + .42 * v ** .8 + fold; return (math.sin(a) * r * 1.10, .06 + math.cos(a) * r * .85 + .12 * v, 1.755 - 1.72 * v - .10 * abs(2 * u - 1) ** 3)
    cloth_piece("cloak", cape, 150, 100, "cloak", lambda u, v: v == 0, col, 42)
    for o in col:
        o.modifiers.clear() if o.name.startswith("c_floor") else None
        bpy.data.objects.remove(o)


def tabard(y, w, L, seed):
    s = -1 if y < 0 else 1; nu, nv = 60, 120
    def P(u, v):
        n = noise.noise(Vector((u * 3, v * 2.5, seed))); fold = math.sin(u * 17 + 2.2 * v + seed) * .013 * (.35 + v) + .035 * n * v
        return (((u - .5) * w * (1 - .12 * math.sin(v * 3)) + .02 * n * v), y + s * (.052 * math.sin(min(1, v * 2.6) * 1.57) + fold), 1.10 - L * v)
    f = [(j * nu + i, j * nu + i + 1, (j + 1) * nu + i + 1, (j + 1) * nu + i) for j in range(nv - 1) for i in range(nu - 1) if j / nv < 1 - .13 * (1 + 1.6 * noise.noise(Vector((i * .17, seed, 0))) + noise.noise(Vector((i * .7, seed, 3)))) and not (j / nv > .6 and noise.noise(Vector((i * .16, j * .07, seed))) > .52)]
    ob = mesh("tabard", [P(i / (nu - 1), j / (nv - 1)) for j in range(nv) for i in range(nu)], f, "tabard"); mod(ob, "SOLIDIFY", thickness=.004, offset=0); mod(ob, "SUBSURF", levels=1, render_levels=2)
    if s < 0:                                                                # embroidered borders
        for e in (.07, .93):
            tube("hem", [Vector(P(e, v)) + Vector((0, -.004, 0)) for v in np.linspace(.02, .80, 90)], .0032, "gold")


def main():
    args = bc.script_args(["out"], {"part": "all"}); bc.reset(); random.seed(1)
    materials()
    if args["part"] in ("all", "body"):
        torso(); helm(); tabard(-.205, .19, .80, 2); tabard(.20, .26, .72, 8)
        for s in (1, -1):
            pauldron(s); arm(s); leg(s)
        c, ax = scythe()
        hand(-1, J["ha.R"], c, ax, (.55, .80, 0)); hl = Vector(J["ha.L"]); hand(1, hl, hl + Vector((-.012, -.075, -.075)), (-.25, -.85, .45), (1, -.1, .25))
    if args["part"] in ("all", "cloth"):
        cloaks()
    bc.save_blend(args["out"])
    dg = bpy.context.evaluated_depsgraph_get(); tri = 0
    for o in bpy.context.scene.objects:
        e = o.evaluated_get(dg); m = e.to_mesh(); m.calc_loop_triangles(); tri += len(m.loop_triangles); e.to_mesh_clear()
    bc.finish(args, triangles=tri, objects=len(bpy.context.scene.objects))


if __name__ == "__main__":
    main()
