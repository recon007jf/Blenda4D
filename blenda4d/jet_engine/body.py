# SPDX-License-Identifier: GPL-3.0-or-later
# The engine body ahead of the nozzle: casings section by section, the intake, guide vanes and fan, and the
# dressing (pipes, harness, gearbox and boxes). Fixed parts hang on the Root bone; the fan spins with Throttle.
import math, random
import bpy
from mathutils import Vector, Matrix
from .parts import Mesh, P, put, _mat

TAU = math.tau


def mats():
    return {
        "steel": _mat("Engine Steel", (0.52, 0.52, 0.53), 1.0, 0.32, streak=(0.44, 0.44, 0.45)),
        "dark": _mat("Engine Hot Section", (0.22, 0.21, 0.205), 1.0, 0.40, streak=(0.17, 0.165, 0.16),
                     heat=[(0.0, (1, 1, 1)), (0.5, (0.95, 0.85, 0.75)), (1.0, (0.85, 0.8, 0.9))]),
        "gold": _mat("Engine Flange Gold", (0.72, 0.58, 0.33), 1.0, 0.30),
        "blue": _mat("Engine Blue Band", (0.10, 0.16, 0.38), 1.0, 0.28),
        "ti": _mat("Fan Titanium", (0.58, 0.58, 0.60), 1.0, 0.30, streak=(0.50, 0.50, 0.52)),
        "vane": _mat("Guide Vane Titanium", (0.30, 0.30, 0.32), 1.0, 0.48, streak=(0.24, 0.24, 0.25)),
        "core": _mat("Core Casing Gunmetal", (0.27, 0.27, 0.26), 1.0, 0.40, streak=(0.21, 0.21, 0.20)),
        "lip": _mat("Intake Lip", (0.78, 0.78, 0.79), 1.0, 0.12),
        "pipe": _mat("Pipe Steel", (0.62, 0.62, 0.63), 1.0, 0.25),
        "pipe_dark": _mat("Pipe Dark", (0.26, 0.25, 0.24), 1.0, 0.35),
        "harness_blue": _mat("Harness Blue", (0.03, 0.10, 0.45), 0.0, 0.45),
        "harness_orange": _mat("Harness Orange", (0.85, 0.22, 0.04), 0.0, 0.45),
        "yellow": _mat("Fitting Yellow", (0.85, 0.65, 0.08), 0.3, 0.4),
        "box": _mat("Accessory Grey", (0.36, 0.37, 0.36), 0.8, 0.45, streak=(0.30, 0.31, 0.30)),
        "rubber": _mat("Rubber Black", (0.02, 0.02, 0.02), 0.0, 0.7),
    }


def _bevel(ob, width):
    bv = ob.modifiers.new("Bevel", "BEVEL")
    bv.width, bv.segments, bv.limit_method = width, 2, "ANGLE"
    return bv


def ring(m, x, r, w, h, segs=96):
    """A raised hoop: width w along the engine, height h above radius r."""
    m.lathe([(x, r), (x, r + h), (x + w, r + h), (x + w, r)], segs=segs)


def casings(context, rig, M, coll):
    out = {}
    # neck and afterburner duct drum
    m = Mesh()
    m.lathe([(-0.25, 0.60), (-0.95, 0.60), (-0.98, 0.665), (-1.74, 0.665), (-1.76, 0.60)][::-1])
    for x in (-1.0, -1.74):
        ring(m, x - 0.015, 0.665, 0.03, 0.025)
    for k in range(6):
        ring(m, -1.62 + k * 0.11, 0.665, 0.008, 0.003, segs=128)          # rivet rows
    ring(m, -0.62, 0.60, 0.04, 0.02)
    out["duct"] = put(context, rig, "Duct", m.done("Duct", M["steel"]), "Root", 0.0, coll)
    # combustor / turbine: darker, many flanges
    m = Mesh()
    m.lathe([(-1.76, 0.60), (-2.40, 0.60)][::-1])
    for x, h in ((-1.80, 0.05), (-1.95, 0.03), (-2.05, 0.06), (-2.22, 0.03), (-2.36, 0.07)):
        ring(m, x, 0.60, 0.025, h)
    for k in range(18):                                                  # bolt heads on the big flange
        a = TAU * k / 18
        m.box(P(-2.07, 0.665, a), (0.03, 0.02, 0.02), Matrix.Rotation(a, 3, "X"))
    out["hot"] = put(context, rig, "Hot Section", m.done("Hot Section", M["dark"]), "Root", 0.0, coll)
    # fuel manifold: a ring pipe with yellow fittings
    m = Mesh()
    m.lathe([(-2.15, 0.655), (-2.135, 0.67), (-2.12, 0.655), (-2.135, 0.64)], segs=96)
    for k in range(16):
        a = TAU * (k + 0.5) / 16
        m.box(P(-2.135, 0.675, a), (0.05, 0.03, 0.04), Matrix.Rotation(a, 3, "X"))
    put(context, rig, "Fuel Manifold", m.done("Fuel Manifold", M["pipe"]), "Root", 0.0, coll)
    m = Mesh()
    for k in range(18):
        a = TAU * (k + 0.5) / 18
        R = Matrix.Rotation(a, 3, "X")
        for dx in (-0.045, 0.045):                                       # the H's two uprights, along the engine
            m.box(P(-2.135 + dx, 0.70, a), (0.028, 0.05, 0.075), R)
        m.box(P(-2.135, 0.70, a), (0.09, 0.034, 0.03), R)               # its crossbar
        m.tube(P(-2.135, 0.725, a), P(-2.135, 0.76, a), 0.014, sides=6)  # the fuel nozzle's hex nut on top
    fit = put(context, rig, "Fuel Fittings", m.done("Fuel Fittings", M["yellow"]), "Root", 0.0, coll)
    _bevel(fit, 0.004)
    # core casing: a waffle grid of ribs
    m = Mesh()
    m.lathe([(-2.40, 0.62), (-2.45, 0.68), (-4.45, 0.68), (-4.50, 0.70)][::-1])
    for k in range(20):
        ring(m, -2.52 - k * 0.10, 0.68, 0.012, 0.008, segs=128)
    for k in range(60):
        a = TAU * k / 60
        m.box(P(-3.47, 0.684, a), (1.96, 0.008, 0.012), Matrix.Rotation(a, 3, "X"))
    ring(m, -2.43, 0.68, 0.03, 0.03)
    ring(m, -3.45, 0.68, 0.03, 0.025)
    out["core"] = put(context, rig, "Core Casing", m.done("Core Casing", M["core"]), "Root", 0.0, coll)
    # fan casing: close ribs, a horizontal split flange, the gold bolted flange, the blue band, the lip
    m = Mesh()
    m.lathe([(-4.50, 0.70), (-4.55, 0.72), (-5.30, 0.72)][::-1])
    for k in range(26):
        ring(m, -4.62 - k * 0.026, 0.72, 0.010, 0.014, segs=128)
    for side in (0.0, math.pi):                                          # the split line, both sides
        m.box(P(-4.92, 0.735, side + math.pi / 2), (0.70, 0.03, 0.035), Matrix.Rotation(side + math.pi / 2, 3, "X"))
        for k in range(22):
            m.box(P(-4.58 - k * 0.032, 0.75, side + math.pi / 2), (0.012, 0.015, 0.018), Matrix.Rotation(side + math.pi / 2, 3, "X"))
    out["fan_casing"] = put(context, rig, "Fan Casing", m.done("Fan Casing", M["steel"]), "Root", 0.0, coll)
    m = Mesh()
    ring(m, -4.55, 0.70, 0.04, 0.05)
    for k in range(60):
        a = TAU * k / 60
        m.box(P(-4.53, 0.755, a), (0.02, 0.012, 0.012), Matrix.Rotation(a, 3, "X"))
    put(context, rig, "Fan Flange", m.done("Fan Flange", M["gold"]), "Root", 0.0, coll)
    m = Mesh()
    m.lathe([(-5.30, 0.72), (-5.30, 0.745), (-5.40, 0.745), (-5.40, 0.72)])
    put(context, rig, "Blue Band", m.done("Blue Band", M["blue"]), "Root", 0.0, coll)
    m = Mesh()                                                           # rolled lip, inside wall down to the fan
    m.lathe([(-4.40, 0.70), (-5.38, 0.70)])
    put(context, rig, "Intake Wall", m.done("Intake Wall", M["steel"]), "Root", 0.0, coll)
    m = Mesh()
    lip = [(-5.38, 0.70), (-5.40, 0.70)]
    for k in range(9):
        t = math.pi * k / 8
        lip.append((-5.40 - 0.035 * math.sin(t), 0.725 - 0.03 * math.cos(t)))
    lip += [(-5.40, 0.745)]
    m.lathe(lip)
    put(context, rig, "Intake Lip", m.done("Intake Lip", M["lip"], smooth_deg=60), "Root", 0.0, coll)
    return out


def front(context, rig, M, coll):
    # inlet guide vanes on a fixed hub with a pointed, holed spinner
    m = Mesh()
    m.lathe([(-5.36, 0.0), (-5.30, 0.03), (-5.18, 0.12), (-5.08, 0.20), (-5.00, 0.24), (-4.85, 0.25), (-4.70, 0.25)])
    put(context, rig, "Spinner", m.done("Spinner", M["ti"], smooth_deg=50), "Root", 0.0, coll)
    m = Mesh()
    prof = [(-5.36, 0.0), (-5.30, 0.03), (-5.18, 0.12), (-5.08, 0.20), (-5.00, 0.24), (-4.85, 0.25)]
    def r_at(x):
        for (xa, ra), (xb, rb) in zip(prof, prof[1:]):
            if xa <= x <= xb:
                return ra + (rb - ra) * (x - xa) / (xb - xa)
        return prof[-1][1]
    for row, x in enumerate((-5.12, -5.06, -5.00)):
        for k in range(14):
            a = TAU * (k + 0.5 * row) / 14
            r = r_at(x) - 0.004
            m.box(P(x, r + 0.002, a), (0.035, 0.006, 0.018), Matrix.Rotation(a, 3, "X"))
    put(context, rig, "Spinner Holes", m.done("Spinner Holes", M["rubber"]), "Root", 0.0, coll)
    m = Mesh()
    nv = 20
    # solid struts with a rounded nose and a thin tail (a closed airfoil loop at each radius), nearly radial
    sec = []                                                             # (along the chord 0..1, half thickness)
    for i in range(9):
        u = 0.5 - 0.5 * math.cos(math.pi * i / 8)
        sec.append((u, 0.5 * (2.97 * math.sqrt(u) - 1.26 * u - 3.52 * u * u + 2.84 * u ** 3 - 1.02 * u ** 4)))
    loop = sec + [(u, -t) for u, t in sec[-2:0:-1]]
    for k in range(nv):
        a = TAU * k / nv
        side = P(0, 1, a + math.pi / 2) - P(0, 0, 0)                     # round the engine at this vane
        rows = []
        for r in (0.24, 0.36, 0.48, 0.60, 0.71):
            f = (r - 0.24) / 0.47
            tw = math.radians(6 + 6 * f)
            chord, th = 0.22 + 0.10 * f, 0.13 - 0.03 * f                 # thickness as a share of the chord
            x0 = -4.98 - chord / 2
            ax, sd = Vector((math.cos(tw), 0, 0)), side * math.sin(tw)   # the chord line, turned a little
            nrm = side * math.cos(tw) - Vector((math.sin(tw), 0, 0))
            row = []
            for u, t in loop:
                q = P(x0, r, a) + (ax + sd) * (u * chord) + nrm * (t * th * chord)
                row.append(q)
            rows.append(row)
        m.grid(rows, closed_v=True)
    put(context, rig, "Guide Vanes", m.done("Guide Vanes", M["vane"]), "Root", 0.0, coll)
    # the fan rotor behind them: spins with Throttle
    m = Mesh()
    m.lathe([(-4.72, 0.25), (-4.48, 0.27)])
    nb = 30
    for k in range(nb):
        a = TAU * k / nb
        rows = []
        for r in (0.26, 0.48, 0.69):
            tw = math.radians(25 + 35 * (r - 0.26) / 0.43)
            c, w = -4.60, 0.17
            rows.append([P(c - w / 2 * math.cos(tw), r, a - w / 2 * math.sin(tw) / r),
                         P(c + w / 2 * math.cos(tw), r, a + w / 2 * math.sin(tw) / r)])
        for side in (-1, 1):
            m.grid([[v + (P(0, 1, a + math.pi / 2) - P(0, 0, 0)) * 0.005 * side for v in row] for row in rows], flip=side < 0)
    fan = put(context, rig, "Fan", m.done("Fan", M["ti"]), "Root", 0.0, coll)
    fc = fan.driver_add("rotation_euler", 0)
    d = fc.driver
    d.type = "SCRIPTED"
    v = d.variables.new()
    v.name = "thr"
    v.targets[0].id, v.targets[0].data_path = rig, '["Throttle"]'
    d.expression = "frame * 0.31 * thr"
    return fan


def _route(x0, x1, xm, a0, a1, base, lift):
    """A hard pipe: up off the casing at x0, along the engine to xm, round the engine from a0 to a1, along to x1,
    and down onto the casing. Corners get a near point each side so the curve bends tightly, as bent tube does."""
    r = base + lift
    corners = [P(x0, base + 0.005, a0), P(x0 + 0.0001, r, a0)]
    corners.append(P(xm, r, a0))
    steps = max(1, int(abs(a1 - a0) / math.radians(8)))
    for i in range(1, steps):
        corners.append(P(xm, r, a0 + (a1 - a0) * i / steps))
    corners += [P(xm, r, a1), P(x1, r, a1), P(x1 + 0.0001, base + 0.005, a1)]
    out = [corners[0]]
    for i in range(1, len(corners) - 1):
        p, q, n = corners[i - 1], corners[i], corners[i + 1]
        bend = (q - p).normalized().dot((n - q).normalized()) < 0.97
        if bend:
            k = min(0.11, (q - p).length / 2.2, (n - q).length / 2.2)
            out += [q + (p - q).normalized() * k, q, q + (n - q).normalized() * k]
        else:
            out.append(q)
    out.append(corners[-1])
    return out


def _tangent_frame(p, q):
    """Unit direction from p to q."""
    d = q - p
    return d.normalized() if d.length > 1e-6 else Vector((1, 0, 0))


def _smooth_route(rng, x0, x1, a0, base, lift, bend):
    """A bent tube the way the photos show them: up off the casing, then straight runs at any slant (along,
    across or diagonal round the engine), joined by wide bends, then back down onto the casing."""
    n = rng.randint(1, 3)
    xs = sorted([rng.uniform(x0, x1) for _ in range(n)])
    way = [(x0, a0)]
    a = a0
    for x in xs + [x1]:
        a += rng.uniform(-0.45, 0.45)
        way.append((x, a))
    r = base + lift
    corners = [P(x0, base + 0.01, a0), P(x0 + 0.0001, r, a0)]
    for (xa, aa), (xb, ab) in zip(way, way[1:]):
        steps = max(1, int(abs(ab - aa) / math.radians(7)))
        for i in range(1, steps + 1):                     # keep the run at its height round the casing
            t = i / steps
            corners.append(P(xa + (xb - xa) * t, r, aa + (ab - aa) * t))
    xe, ae = way[-1]
    corners.append(P(xe + 0.0001, base + 0.01, ae))
    out = [corners[0]]
    for i in range(1, len(corners) - 1):
        p, q, nx = corners[i - 1], corners[i], corners[i + 1]
        if (q - p).normalized().dot((nx - q).normalized()) < 0.97:
            k = min(bend, (q - p).length / 2.2, (nx - q).length / 2.2)
            out += [q + (p - q).normalized() * k, q, q + (nx - q).normalized() * k]
        else:
            out.append(q)
    out.append(corners[-1])
    return out


def _offset(pts, off, base):
    """The same route moved sideways by off (metres round the engine), for a pipe running beside it."""
    out = []
    for q in pts:
        a = math.atan2(q.z, q.y) + off / max(base, 0.3)
        r = math.hypot(q.y, q.z)
        out.append(P(q.x, r, a))
    return out


def _wavy(rng, x0, x1, a0, base, lift):
    """A harness loom: a soft wandering line, never a hard bend."""
    n = 14
    amp, ph, drift = rng.uniform(0.06, 0.18), rng.uniform(0, TAU), rng.uniform(-0.4, 0.4)
    pts = [P(x0, base + 0.008, a0)]
    for i in range(n + 1):
        t = i / n
        a = a0 + drift * t + amp * math.sin(ph + t * rng.uniform(4, 7))
        pts.append(P(x0 + (x1 - x0) * t, base + lift + 0.01 * math.sin(t * 9 + ph), a))
    pts.append(P(x1, base + 0.008, math.atan2(pts[-1].z, pts[-1].y)))
    return pts


def _curve(name, splines, depth, mat, coll, order=4):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = depth
    cu.bevel_resolution = 3
    cu.use_fill_caps = True
    for pts in splines:
        sp = cu.splines.new("NURBS")
        sp.resolution_u = 8
        sp.points.add(len(pts) - 1)
        for p, q in zip(sp.points, pts):
            p.co = (*q, 1.0)
        sp.order_u = order
        sp.use_endpoint_u = True
    cu.materials.append(mat)
    ob = bpy.data.objects.new(name, cu)
    coll.objects.link(ob)
    return ob


# zones along the engine: (from x, to x, casing radius, clearance over its flanges)
ZONES = [(-4.40, -2.50, 0.68, 0.03), (-4.40, -2.50, 0.68, 0.03), (-4.40, -2.50, 0.68, 0.03),
         (-1.70, -1.04, 0.665, 0.04), (-0.92, -0.32, 0.60, 0.03)]


def dressing(context, rig, M, coll, seed=7):
    rng = random.Random(seed)
    kinds = {  # radius, how wide its bends are, material
        "Pipes Thin": (0.009, 0.10, M["pipe"]),
        "Pipes": (0.015, 0.16, M["pipe"]),
        "Pipes Thick": (0.030, 0.26, M["pipe"]),
        "Pipes Dark": (0.020, 0.20, M["pipe_dark"]),
    }
    groups = {k: [] for k in kinds}
    ends = []                                   # (point on the casing, outward direction, pipe radius)
    for k in range(46):
        x0, x1, base, clear = ZONES[rng.randrange(len(ZONES))]
        a = rng.uniform(-math.pi, math.pi) if rng.random() < 0.7 else rng.uniform(-2.8, -0.4)    # all round, a few more underneath
        lo = rng.uniform(x0, x0 + (x1 - x0) * 0.3)
        hi = rng.uniform(max(lo + 0.35, x1 - (x1 - x0) * 0.35), x1)
        g = rng.choices(list(kinds), weights=(3, 4, 1.6, 2))[0]
        rad, bend, _ = kinds[g]
        lift = clear + rad * 2.2 + rng.uniform(0.0, 0.05)
        route = _smooth_route(rng, lo, hi, a, base, lift, bend)
        count = rng.choice((1, 2, 2, 3)) if g in ("Pipes Thin", "Pipes") else 1
        for j in range(count):
            pts = _offset(route, (j - (count - 1) / 2) * rad * 3.2, base)
            groups[g].append(pts)
            for q in (pts[0], pts[-1]):
                ends.append((q, rad, base))
    # fuel lines round the combustor: thin, with the tight square bends of small bent tube
    fuel = []
    for k in range(10):
        a = TAU * (k * 1.8 + 0.5) / 18
        fuel.append(_route(-2.12, rng.uniform(-1.95, -1.80), -2.0, a, a + rng.uniform(-0.12, 0.12), 0.60, 0.085))
    groups["Fuel Lines"] = fuel
    kinds["Fuel Lines"] = (0.007, 0.04, M["pipe"])
    # harness looms: blue mid-engine, orange forward, with black P-clamps
    looms = {"Harness Blue": [], "Harness Orange": []}
    for k in range(9):
        if k < 6:
            looms["Harness Blue"].append(_wavy(rng, -4.30, rng.uniform(-3.2, -2.55), rng.uniform(-2.8, 2.8), 0.68, 0.035))
        else:
            looms["Harness Orange"].append(_wavy(rng, -4.45, -3.6, rng.uniform(-2.6, -1.2), 0.72, 0.04))
    for name, spl in groups.items():
        rad, _, mat = kinds[name]
        ob = _curve(name, spl, rad, mat, coll)
        ob.parent, ob.parent_type, ob.parent_bone = rig, "BONE", "Root"
        context.view_layer.update()
        ob.matrix_world = rig.matrix_world.copy()
    for name, spl in looms.items():
        ob = _curve(name, spl, 0.013, M["harness_blue" if "Blue" in name else "harness_orange"], coll, order=5)
        ob.parent, ob.parent_type, ob.parent_bone = rig, "BONE", "Root"
        context.view_layer.update()
        ob.matrix_world = rig.matrix_world.copy()
    # end fittings: a boss on the casing and a hex nut where each pipe dives in
    m = Mesh()
    for q, rad, base in ends:
        a = math.atan2(q.z, q.y)
        m.tube(P(q.x, base - 0.005, a), P(q.x, base + 0.012, a), rad * 2.3, sides=16)
        m.tube(P(q.x, base + 0.012, a), P(q.x, base + 0.012 + rad * 2.4, a), rad * 1.55, sides=6)
    put(context, rig, "Pipe Fittings", m.done("Pipe Fittings", M["box"]), "Root", 0.0, coll)
    # clamps: a band round the pipe on a short bracket down to the casing, every so often along a straight run
    m = Mesh()
    for name in ("Pipes", "Pipes Thick", "Pipes Dark"):
        rad = kinds[name][0]
        for pts in groups[name]:
            for i in range(3, len(pts) - 3, 4):
                q = pts[i]
                d = _tangent_frame(pts[i - 1], pts[i + 1])
                m.tube(q - d * 0.012, q + d * 0.012, rad * 1.45, sides=12)
                a = math.atan2(q.z, q.y)
                r = math.hypot(q.y, q.z)
                base = 0.68 if q.x < -2.45 else (0.665 if -1.74 < q.x < -0.98 else 0.60)
                h = max(0.01, r - rad - base)
                m.box(P(q.x, base + h / 2, a), (0.014, h, rad * 1.6), Matrix.Rotation(a, 3, "X"))
    put(context, rig, "Pipe Clamps", m.done("Pipe Clamps", M["box"]), "Root", 0.0, coll)
    m = Mesh()                                                             # P-clamps on the looms
    for spl in looms.values():
        for pts in spl:
            for i in range(2, len(pts) - 2, 2):
                d = _tangent_frame(pts[i - 1], pts[i + 1])
                m.tube(pts[i] - d * 0.008, pts[i] + d * 0.008, 0.019, sides=12)
    put(context, rig, "Harness Clamps", m.done("Harness Clamps", M["rubber"]), "Root", 0.0, coll)
    # accessory gearbox and boxes under the fan casing and core (bevelled so their edges catch the light)
    m = Mesh()
    under = -math.pi / 2
    m.box(P(-4.0, 0.80, under), (0.90, 0.16, 0.34), Matrix.Rotation(under, 3, "X"))      # gearbox body
    for k, (x, w, h, d_) in enumerate(((-4.35, 0.22, 0.20, 0.24), (-4.05, 0.18, 0.24, 0.20), (-3.72, 0.26, 0.18, 0.28),
                                       (-3.35, 0.20, 0.22, 0.22), (-2.95, 0.30, 0.16, 0.26))):
        a = under + (0.35 if k % 2 else -0.35)
        m.box(P(x, 0.78 + h / 2, a), (w, h, d_), Matrix.Rotation(a, 3, "X"))
    for x, a, r in ((-4.25, under + 0.6, 0.06), (-3.9, under - 0.7, 0.07), (-3.5, under + 0.8, 0.05), (-3.1, under - 0.5, 0.06)):
        c = P(x, 0.85, a)
        m.tube(c - Vector((0.10, 0, 0)), c + Vector((0.10, 0, 0)), r, sides=24)                # pumps
        m.tube(c - Vector((0.12, 0, 0)), c - Vector((0.10, 0, 0)), r * 1.25, sides=24)         # their flanges
    for k in range(16):
        x = rng.uniform(-4.4, -1.9)
        a = under + rng.uniform(-1.3, 1.3)
        base = 0.68 if x < -2.4 else 0.60
        w, h, d_ = rng.uniform(0.08, 0.22), rng.uniform(0.05, 0.14), rng.uniform(0.07, 0.18)
        if rng.random() < 0.5:
            m.box(P(x, base + 0.03 + h / 2, a), (w, h, d_), Matrix.Rotation(a, 3, "X"))
        else:
            c = P(x, base + 0.03 + h / 2, a)
            m.tube(c - Vector((w / 2, 0, 0)), c + Vector((w / 2, 0, 0)), h / 2, sides=20)
    acc = put(context, rig, "Accessories", m.done("Accessories", M["box"]), "Root", 0.0, coll)
    _bevel(acc, 0.008)
    m = Mesh()
    for spl in looms.values():                                             # connectors at the loom ends
        for pts in spl:
            for q, nq in ((pts[1], pts[2]), (pts[-2], pts[-3])):
                d = _tangent_frame(nq, q)
                m.tube(q - d * 0.03, q + d * 0.01, 0.022, sides=12)
    put(context, rig, "Connectors", m.done("Connectors", M["yellow"]), "Root", 0.0, coll)


def build(context, rig):
    if "Throttle" not in rig.keys():
        rig["Throttle"] = 1.0
    M = mats()
    coll = bpy.data.collections.new("Engine Body")
    coll["b4d_auto"] = True                 # Blenda's own: never listed in the Object Manager (nothing_hidden.AUTO_COLL)
    context.collection.children.link(coll)
    casings(context, rig, M, coll)
    fan = front(context, rig, M, coll)
    dressing(context, rig, M, coll)
    return coll, fan
