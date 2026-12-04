# SPDX-License-Identifier: GPL-3.0-or-later
"""Particle objects in the viewport: each draws as its own Object Manager picture, in 3D and in coloured lines, so
turning it shows which way it pushes or turns (particles.py's draw handler draws what segments() gives).

Axes as the rest of Blenda names them: the object's Y (up) is Blender's local Z, its Z (forward) is Blender's local Y.
Every shape is in the object's own space, so it follows the object's position, rotation and scale. The pictures are
Empty Display Size across (0.5 m when made), except where the object has a size of its own (an emitter's shape, a
Kill ball or box, the Vortex funnel, the Turbulence swirls): those are drawn at that size.

Plain Blender never runs the draw handler, so each object also carries the nearest shape of Blender's own empties
(Display As), shown in plain Blender and hidden in Blenda (see the end of this file)."""
import math

import bpy
from mathutils import Matrix, Vector

# the pictures' colours (blenda4d/icons_modern/set/pt_*.png): coral, its light and dark tints, the mapper's yellow and blue
CORAL = (0.94, 0.54, 0.40)
LIGHT = (0.97, 0.78, 0.71)
DARK = (0.85, 0.38, 0.26)
YELLOW = (0.97, 0.84, 0.40)
BLUE = (0.47, 0.69, 0.96)

DRAWN = ("pt_emitter", "pt_meshemitter", "pt_splineemitter", "pt_gravity", "pt_wind", "pt_turbulence", "pt_rotation",
         "pt_vortex", "pt_attractor", "pt_fieldforce", "pt_friction", "pt_flock", "pt_followspline", "pt_surfaceflow",
         "pt_colormapper", "pt_datamapper", "pt_spin", "pt_kill", "pt_collide", "pt_spawn", "pt_hitmarks",
         "pt_timecondition", "pt_fieldcondition")

# Blender's own empty shape nearest each picture, for plain Blender (measured: CONE points along local +Y, the
# object's Z; SINGLE_ARROW along local +Z, the object's Y; CIRCLE stands in the local XZ plane, round the object's Z).
# Rotation and Vortex turn round the object's Y, which no ring of Blender's goes round: they show that axis as an arrow.
NATIVE = {"pt_emitter": "CONE", "pt_meshemitter": "CONE", "pt_splineemitter": "CONE",
          "pt_gravity": "SINGLE_ARROW", "pt_wind": "CONE", "pt_fieldforce": "CONE", "pt_flock": "CONE",
          "pt_followspline": "CONE", "pt_rotation": "SINGLE_ARROW", "pt_vortex": "SINGLE_ARROW", "pt_spin": "CIRCLE",
          "pt_timecondition": "CIRCLE", "pt_attractor": "SPHERE", "pt_turbulence": "SPHERE",
          "pt_fieldcondition": "SPHERE", "pt_kill": "SPHERE", "pt_friction": "CUBE", "pt_collide": "CUBE",
          "pt_surfaceflow": "PLAIN_AXES", "pt_spawn": "PLAIN_AXES", "pt_hitmarks": "PLAIN_AXES",
          "pt_colormapper": "PLAIN_AXES", "pt_datamapper": "PLAIN_AXES"}

TAU = 2 * math.pi


def _kind(o):
    return o.get("b4d_type") if o is not None else None


class _Pen:
    """Collects coloured line segments in the object's own space."""

    def __init__(self):
        self.seg = []

    def line(self, a, b, col):
        self.seg.append((Vector(a), Vector(b), col))

    def poly(self, pts, col, closed=False):
        pts = [Vector(p) for p in pts]
        for i in range(len(pts) - (0 if closed else 1)):
            self.seg.append((pts[i], pts[(i + 1) % len(pts)], col))

    def dashed(self, pts, col, closed=False, on=2, off=1):
        pts = [Vector(p) for p in pts]
        n = len(pts) - (0 if closed else 1)
        for i in range(n):
            if i % (on + off) < on:
                self.seg.append((pts[i], pts[(i + 1) % len(pts)], col))

    def ring(self, c, r, normal=(0, 0, 1), col=CORAL, n=40, a0=0.0, a1=TAU, dashed=False):
        u, v = _basis(normal)
        c = Vector(c)
        closed = abs(a1 - a0 - TAU) < 1e-6
        k = n if closed else max(2, int(n * abs(a1 - a0) / TAU) + 1)
        pts = [c + (u * math.cos(a0 + (a1 - a0) * i / k) + v * math.sin(a0 + (a1 - a0) * i / k)) * r
               for i in range(k + (0 if closed else 1))]
        (self.dashed if dashed else self.poly)(pts, col, closed)

    def ball(self, c, r, col, n=24):
        for nrm in ((1, 0, 0), (0, 1, 0), (0, 0, 1)):
            self.ring(c, r, nrm, col, n)

    def head(self, tip, d, size, col, ring=True):
        """A 3D arrowhead at tip pointing along d: four barbs and a ring round their ends, so it reads from any side."""
        d = Vector(d).normalized()
        u, v = _basis(d)
        tip = Vector(tip)
        back = tip - d * size
        w = size * 0.45
        for s in (u, -u, v, -v):
            self.line(tip, back + s * w, col)
        if ring:
            self.ring(back, w, d, col, 12)

    def arrow(self, a, b, col, size=None, ring=True):
        a, b = Vector(a), Vector(b)
        self.line(a, b, col)
        self.head(b, b - a, size if size is not None else 0.22 * (b - a).length, col, ring)

    def box(self, lo, hi, col):
        c = [Vector((x, y, z)) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
        for a, b in ((0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3), (4, 6), (5, 7), (0, 4), (1, 5), (2, 6), (3, 7)):
            self.line(c[a], c[b], col)

    def dot(self, c, col, r=0.05):
        self.ring(c, r, (0, 1, 0), col, 10)
        self.ring(c, r, (0, 0, 1), col, 10)


def _basis(n):
    n = Vector(n).normalized()
    ref = Vector((1, 0, 0)) if abs(n.x) < 0.9 else Vector((0, 1, 0))
    u = n.cross(ref).normalized()
    return u, n.cross(u).normalized()


# --- the pictures (unit size: about -1 to 1; the caller scales them by Empty Display Size) ------------------------

def _gravity(p, o):
    s = -1 if o.b4d_pf_accel >= 0 else 1                        # pulls along -Y (Blender -Z); a negative pull lifts
    p.arrow((0, 0, -0.9 * s), (0, 0, 1.0 * s), CORAL, 0.45)
    for x, z in ((-0.55, 0.6), (-0.55, 0.0), (-0.55, -0.6), (0.55, 0.75), (0.55, 0.15), (0.55, -0.45)):
        p.dot((x, 0, z), LIGHT)
        p.dot((0, x, z - 0.15), LIGHT)


def _wind(p, o):
    s = 1 if o.b4d_pf_wind >= 0 else -1                         # blows along Z (Blender +Y)
    p.arrow((0, -1.0 * s, 0), (0, 1.0 * s, 0), CORAL, 0.35)
    for i, a in enumerate((0.3, 2.4, 4.5)):                     # three streamlines round the axis, curling at their end
        c, d = math.cos(a) * 0.45, math.sin(a) * 0.45
        y0, y1 = -0.85 + 0.15 * i, 0.55 - 0.1 * i
        p.line((c, y0 * s, d), (c, y1 * s, d), LIGHT)
        u = Vector((c, 0, d)).normalized() * 0.16
        curl = [Vector((c, y1 * s, d)) + Vector((0, s * 0.16 * math.sin(t), 0)) + u * (1 - math.cos(t))
                for t in [math.pi * k / 8 for k in range(9)]]
        p.poly(curl, LIGHT)


def _turbulence(p, o):
    r = max(o.b4d_pf_scale * 0.01 * 0.5, 0.02)                  # swirls Scale across, in metres (not Display Size)
    for nrm, col, a0, k in (((0, 1, 0), CORAL, 0.0, 1.0), ((0, 0, 1), LIGHT, 2.6, 0.6)):
        u, v = _basis(nrm)
        pts = []
        for i in range(73):
            t = i / 72
            a = a0 + t * TAU * 2.2
            rr = r * k * (0.12 + 0.88 * t)
            pts.append(u * math.cos(a) * rr + v * math.sin(a) * rr)
        p.poly(pts, col)
    for q in ((0.8, 0.5, 0.9), (-0.9, -0.4, 0.7), (0.7, -0.8, -0.8), (-0.6, 0.8, -0.9)):
        p.dot(Vector(q) * r, LIGHT, r * 0.07)


def _rotation(p, o):
    s = 1 if o.b4d_pf_strength >= 0 else -1                     # counter-clockwise round Y seen from above
    p.line((0, 0, -1.0), (0, 0, 1.0), LIGHT)
    p.ring((0, 0, 0), 1.0, (0, 0, 1), CORAL, 48)
    for a in (0.0, math.pi):
        tip = Vector((math.cos(a), math.sin(a), 0))
        p.head(tip, Vector((-math.sin(a), math.cos(a), 0)) * s, 0.28, CORAL)
    for a in (1.2, 2.3, 4.0, 5.3):
        p.dot((math.cos(a), math.sin(a), 0), LIGHT, 0.07)


def _vortex(p, o):
    s = 1 if o.b4d_vx_speed >= 0 else -1                        # turns counter-clockwise round Y seen from above
    r0, r1 = max(o.b4d_vx_core, 0.0), max(o.b4d_vx_top, 0.0)
    h = max(o.b4d_vx_height, 1.0)
    top = max(r0, r1, 1e-6)
    k0, k1 = 0.18 + 0.82 * r0 / top, 0.18 + 0.82 * r1 / top      # the funnel's shape from Core and Top Radius
    hh = min(max(h / top, 0.6), 2.5)                            # and its height, kept readable
    p.ring((0, 0, 0), 1.0, (0, 0, 1), DARK, 48)                 # the ground the air spirals in over
    pts = []
    for i in range(161):
        t = i / 160
        a = s * t * TAU * 3.5
        rr = k0 + (k1 - k0) * t
        pts.append(Vector((math.cos(a) * rr, math.sin(a) * rr, t * hh)))
    p.poly(pts, CORAL)
    p.head(pts[-1], (pts[-1] - pts[-4]), 0.3, CORAL)
    p.ring((0, 0, hh), k1, (0, 0, 1), LIGHT, 40)
    p.arrow((0, 0, 0.1), (0, 0, hh * 0.75), LIGHT, 0.2)         # the updraft in the core


def _vortex_real(p, o):
    """The real core, in metres: Core Radius at the bottom, Top Radius at Height."""
    r0, r1, h = o.b4d_vx_core * 0.01, o.b4d_vx_top * 0.01, o.b4d_vx_height * 0.01
    p.ring((0, 0, 0), r0, (0, 0, 1), DARK, 64, dashed=True)
    p.ring((0, 0, h), r1, (0, 0, 1), DARK, 64, dashed=True)
    for a in (0, math.pi / 2, math.pi, 1.5 * math.pi):
        c, d = math.cos(a), math.sin(a)
        p.dashed([Vector((c * r0, d * r0, 0)).lerp(Vector((c * r1, d * r1, h)), i / 16) for i in range(17)], DARK)


def _attractor(p, o):
    s = 1 if o.b4d_pf_strength >= 0 else -1                     # pulls in; a negative Strength pushes out
    p.ball((0, 0, 0), 0.22, CORAL)
    for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
        d = Vector(d)
        a, b = (d * 1.0, d * 0.38) if s > 0 else (d * 0.38, d * 1.0)
        p.arrow(a, b, LIGHT, 0.2)


def _fieldforce(p, o):
    s = 1 if o.b4d_pf_strength >= 0 else -1                     # pushes along Z (Blender +Y) where its fields reach
    sq = [(-0.7, 0, -0.7), (0.7, 0, -0.7), (0.7, 0, 0.7), (-0.7, 0, 0.7)]
    for y in (-0.6, 0.6):
        pts = []
        for i in range(4):
            a, b = Vector(sq[i]), Vector(sq[(i + 1) % 4])
            pts += [a.lerp(b, k / 6) + Vector((0, y, 0)) for k in range(6)]
        p.dashed(pts, LIGHT, closed=True)
    p.arrow((0, -1.0 * s, 0), (0, 1.1 * s, 0), CORAL, 0.4)


def _friction(p, o):
    p.ball((0, 0.15, 0), 0.3, CORAL)
    p.poly([(-0.6, 0.6, -0.6), (0.6, 0.6, -0.6), (0.6, 0.6, 0.6), (-0.6, 0.6, 0.6)], DARK, closed=True)
    for x, z, l in ((0, 0.18, 0.7), (-0.18, -0.12, 0.55), (0.15, -0.2, 0.45)):
        p.line((x, -0.25 - l, z), (x, -0.25, z), LIGHT)


def _flock(p, o):
    for (x, y, z), sc, col in (((0.0, 0.4, 0.25), 1.0, LIGHT), ((-0.6, -0.1, 0.0), 0.8, CORAL),
                               ((0.55, -0.2, -0.1), 0.85, CORAL), ((-0.1, -0.6, -0.4), 0.7, DARK),
                               ((0.35, 0.6, -0.45), 0.6, DARK)):
        c, k = Vector((x, y, z)), 0.45 * sc                     # a dart heading along Z (Blender +Y)
        tip, l, r = c + Vector((0, k, 0)), c + Vector((-k * 0.55, -k * 0.6, 0)), c + Vector((k * 0.55, -k * 0.6, 0))
        notch, fin = c + Vector((0, -k * 0.25, 0)), c + Vector((0, -k * 0.5, k * 0.35))
        p.poly([tip, l, notch, r], col, closed=True)
        p.poly([tip, fin, notch], col)


def _followspline(p, o):
    pts = [Vector((0.55 * math.sin(t * 3.0), -0.9 + 1.7 * t, 0.35 * math.sin(t * 4.5))) for t in [i / 40 for i in range(41)]]
    p.dashed(pts, LIGHT, on=2, off=1)
    p.head(pts[-1], pts[-1] - pts[-3], 0.3, CORAL)
    for i in (6, 17, 28):
        p.dot(pts[i], CORAL, 0.08)


def _surfaceflow(p, o):
    def h(x, y):
        return 0.35 * math.sin(x * 2.2 + 0.4) * math.cos(y * 1.6)
    for y in (-0.7, -0.35, 0.0, 0.35, 0.7):
        p.poly([(x, y, h(x, y) - 0.3) for x in [-1 + i / 15 for i in range(31)]], DARK)
    for x in (-1.0, 0.0, 1.0):
        p.poly([(x, y, h(x, y) - 0.3) for y in [-0.7 + i / 10 for i in range(15)]], DARK)
    path = [Vector((x, 0, h(x, 0) - 0.12)) for x in [-0.9 + i / 15 for i in range(28)]]
    p.poly(path, CORAL)
    p.head(path[-1], path[-1] - path[-2], 0.25, CORAL)
    p.dot(path[8], LIGHT, 0.09)
    p.dot(path[19], LIGHT, 0.09)


def _colormapper(p, o):
    for x, col in ((-0.6, CORAL), (0.0, YELLOW), (0.6, BLUE)):
        p.ball((x, 0, 0.35), 0.22, col)
    cols = (CORAL, YELLOW, BLUE)
    for i in range(12):                                          # the gradient bar, coral to yellow to blue
        t0, t1 = i / 12, (i + 1) / 12
        c = cols[0] if t0 < 1 / 3 else cols[1] if t0 < 2 / 3 else cols[2]
        x0, x1 = -0.9 + 1.8 * t0, -0.9 + 1.8 * t1
        for z in (-0.3, -0.55):
            p.line((x0, 0, z), (x1, 0, z), c)
    p.line((-0.9, 0, -0.3), (-0.9, 0, -0.55), CORAL)
    p.line((0.9, 0, -0.3), (0.9, 0, -0.55), BLUE)


def _datamapper(p, o):
    p.poly([(-0.8, 0, 0.9), (-0.8, 0, -0.8), (0.9, 0, -0.8)], LIGHT)
    curve = [Vector((-0.75 + 1.55 * t, 0, -0.7 + 1.4 * (3 * t * t - 2 * t ** 3))) for t in [i / 30 for i in range(31)]]
    p.poly(curve, CORAL)
    for i in (3, 15, 27):
        p.dot(curve[i], CORAL, 0.08)


def _spin(p, o):
    p.ball((0, 0, 0), 0.3, CORAL)
    mode = o.b4d_ps_axis
    if mode == "CUSTOM":
        v = Vector((o.b4d_ps_vector[0], o.b4d_ps_vector[2], o.b4d_ps_vector[1]))   # X, Y, Z as Blenda names them
        axes = [v if v.length > 1e-6 else Vector((0, 0, 1))]
    elif mode == "TRAVEL":
        axes = [Vector((0, 1, 0))]
    else:                                                        # Random: each particle its own way
        axes = [Vector((0, 0, 1)), Vector((1, 0.0, 0.6))]
    for i, ax in enumerate(axes):
        ax = ax.normalized()
        col = LIGHT if i == 0 else DARK
        p.ring((0, 0, 0), 0.75, ax, col, 40, 0.0, TAU * 0.82)
        u, v = _basis(ax)
        a = TAU * 0.82
        tip = (u * math.cos(a) + v * math.sin(a)) * 0.75
        p.head(tip, -u * math.sin(a) + v * math.cos(a), 0.25, col)
        if mode != "RANDOM":
            p.line(-ax * 1.0, ax * 1.0, DARK)


def _kill(p, o):
    m = 0.01
    if o.b4d_pk_area == "SPHERE":                               # the area it kills in, at its size
        p.ball((0, 0, 0), o.b4d_pk_radius * m, CORAL, 48)
    elif o.b4d_pk_area == "BOX":
        hx, hy, hz = o.b4d_pk_size[0] * m / 2, o.b4d_pk_size[2] * m / 2, o.b4d_pk_size[1] * m / 2
        p.box((-hx, -hy, -hz), (hx, hy, hz), CORAL)
    else:                                                        # everywhere: the picture's ball
        p.ring((0, 0, 0), 0.3, (0, 1, 0), CORAL, 32)
        p.ring((0, 0, 0), 0.3, (1, 0, 0), CORAL, 32)
    k = 0.15                                                     # a 3D X at its middle, always this size (m)
    for a, b in (((-k, -k, -k), (k, k, k)), ((k, -k, -k), (-k, k, k)), ((-k, k, -k), (k, -k, k)), ((k, k, -k), (-k, -k, k))):
        p.line(a, b, LIGHT)


def _collide(p, o):
    p.poly([(-0.7, 0.7, -0.8), (0.7, 0.7, -0.8), (0.7, 0.7, 0.8), (-0.7, 0.7, 0.8)], DARK, closed=True)
    hit = Vector((0, 0.7, 0.1))
    come = [Vector((-0.2, -0.9, 0.8)).lerp(hit, i / 10) for i in range(11)]
    go = [hit.lerp(Vector((0.3, -0.9, -0.6)), i / 10) for i in range(11)]
    p.dashed(come, LIGHT)
    p.dashed(go, LIGHT)
    p.head(go[-1], go[-1] - go[-2], 0.22, LIGHT)
    p.ball(come[0], 0.13, CORAL)


def _spawn(p, o):
    p.poly([(-0.9, -0.9, -0.3), (0.9, -0.9, -0.3), (0.9, 0.9, -0.3), (-0.9, 0.9, -0.3)], DARK, closed=True)
    c = Vector((0, 0, -0.1))
    p.ball(c, 0.15, CORAL)
    for i in range(7):
        a = TAU * i / 7
        el = 0.35 if i % 2 else 0.95
        d = Vector((math.cos(a) * math.cos(el), math.sin(a) * math.cos(el), math.sin(el)))
        p.line(c + d * 0.25, c + d * 0.8, LIGHT)
        p.dot(c + d * 0.88, LIGHT, 0.06)
    p.line(c + Vector((0, 0, 0.25)), c + Vector((0, 0, 1.0)), LIGHT)


def _hitmarks(p, o):
    p.box((-0.9, -0.6, -0.6), (0.9, 0.6, -0.35), DARK)
    for x, y in ((-0.45, 0.1), (0.15, -0.2), (0.6, 0.25)):
        p.ring((x, y, -0.35), 0.14, (0, 0, 1), DARK, 16)
    for x, y in ((-0.45, 0.1), (0.15, -0.2)):
        p.arrow((x - 0.15, y, 0.9), (x, y, -0.25), LIGHT, 0.15, ring=False)
        p.dot((x - 0.13, y, 0.75), CORAL, 0.07)


def _timecondition(p, o):
    p.ring((0, 0, 0), 0.8, (0, 1, 0), CORAL, 40)
    p.ring((0, 0, 0), 0.8, (0, 0, 1), DARK, 40, dashed=True)
    p.line((0, 0, 0), (0, 0, 0.55), CORAL)
    p.line((0, 0, 0), (0.38, 0, -0.2), CORAL)
    for i in range(12):
        a = TAU * i / 12
        p.line((math.cos(a) * 0.68, 0, math.sin(a) * 0.68), (math.cos(a) * 0.8, 0, math.sin(a) * 0.8), LIGHT)


def _fieldcondition(p, o):
    p.ring((0, 0, 0), 0.85, (0, 1, 0), LIGHT, 36, dashed=True)
    p.ring((0, 0, 0), 0.85, (0, 0, 1), LIGHT, 36, dashed=True)
    p.dot((-0.3, 0.1, 0.25), CORAL, 0.1)
    p.dot((0.0, -0.2, -0.3), CORAL, 0.1)
    p.poly([(0.3, 0, 0.0), (0.5, 0, -0.3), (1.0, 0, 0.4)], CORAL)


def _meshemitter(p, o):
    k = 0.4
    p.box((-k, -k, -k - 0.4), (k, k, k - 0.4), CORAL)
    for q in ((-0.3, 0.1, 0.35), (0.2, -0.2, 0.55), (0.45, 0.25, 0.3), (-0.05, 0.3, 0.8)):
        p.dot(q, LIGHT, 0.07)
    p.arrow((0, 0, 0.05), (0, 0, 1.0), LIGHT, 0.25)


def _splineemitter(p, o):
    pts = [Vector((-1 + 2 * t, 0.25 * math.sin(t * 7), 0.3 * math.sin(t * TAU) - 0.4)) for t in [i / 40 for i in range(41)]]
    p.poly(pts, CORAL)
    for q in ((-0.5, 0, 0.1), (0.0, 0.1, 0.35), (0.45, -0.1, 0.15), (0.75, 0, 0.6)):
        p.dot(q, LIGHT, 0.07)
    p.arrow(pts[24], pts[24] + Vector((0, 0, 0.9)), LIGHT, 0.22)


ICONS = {"pt_gravity": _gravity, "pt_wind": _wind, "pt_rotation": _rotation, "pt_vortex": _vortex,
         "pt_attractor": _attractor, "pt_fieldforce": _fieldforce, "pt_friction": _friction, "pt_flock": _flock,
         "pt_followspline": _followspline, "pt_surfaceflow": _surfaceflow, "pt_colormapper": _colormapper,
         "pt_datamapper": _datamapper, "pt_spin": _spin, "pt_collide": _collide,
         "pt_spawn": _spawn, "pt_hitmarks": _hitmarks, "pt_timecondition": _timecondition,
         "pt_fieldcondition": _fieldcondition, "pt_meshemitter": _meshemitter, "pt_splineemitter": _splineemitter}
REAL = {"pt_turbulence": _turbulence, "pt_kill": _kill, "pt_vortex": _vortex_real}     # drawn at their own size


# --- the basic emitter: its shape at its size, the way it emits ---------------------------------------------------

def _emitter(p, o):
    cm = 0.01
    shape = o.b4d_pe_shape
    if shape == "RECTANGLE":
        hx, hz = o.b4d_pe_size[0] * cm / 2, o.b4d_pe_size[1] * cm / 2
        p.poly([(-hx, 0, -hz), (hx, 0, -hz), (hx, 0, hz), (-hx, 0, hz)], CORAL, closed=True)
        length = max(hx, hz)
    elif shape == "CUBE":
        hx, hy, hz = o.b4d_pe_size[0] * cm / 2, o.b4d_pe_size[2] * cm / 2, o.b4d_pe_size[1] * cm / 2
        p.box((-hx, -hy, -hz), (hx, hy, hz), CORAL)
        length = max(hx, hz)
    elif shape in ("CIRCLE", "SPHERE"):
        r = o.b4d_pe_radius * cm
        p.ring((0, 0, 0), r, (0, 1, 0), CORAL, 48)
        if shape == "SPHERE":
            p.ring((0, 0, 0), r, (0, 0, 1), CORAL, 48)
            p.ring((0, 0, 0), r, (1, 0, 0), CORAL, 48)
        length = r
    else:
        p.dot((0, 0, 0), CORAL, 0.04)
        length = 0.25
    length = max(length, 0.25)
    mode = o.b4d_pe_direction
    if mode == "AXIS":                                           # along Z (Blender +Y), spread inside a cone
        p.arrow((0, 0, 0), (0, length, 0), LIGHT, min(0.12, length * 0.3))
        sp = min(o.b4d_pe_spread, math.pi)
        if sp > 1e-3:
            if sp < math.pi / 2:
                r, y = math.sin(sp) * length, math.cos(sp) * length
                p.ring((0, y, 0), r, (0, 1, 0), DARK, 32)
                for a in (0, math.pi / 2, math.pi, 1.5 * math.pi):
                    p.line((0, 0, 0), (math.cos(a) * r, y, math.sin(a) * r), DARK)
            else:                                                # a cone wider than a half sphere: its rim
                r, y = math.sin(sp) * length, math.cos(sp) * length
                p.ring((0, y, 0), r, (0, 1, 0), DARK, 32)
                for a in (0, math.pi / 2, math.pi, 1.5 * math.pi):
                    c, s = math.cos(a), math.sin(a)
                    p.poly([(c * math.sin(t) * length, math.cos(t) * length, s * math.sin(t) * length)
                            for t in [sp * i / 12 for i in range(13)]], DARK)
    elif mode == "RADIAL":                                       # out from the centre
        for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
            d = Vector(d)
            p.arrow(d * length * 0.3, d * length, LIGHT, min(0.1, length * 0.25), ring=False)
    else:                                                        # every way at random
        for i in range(10):
            a, z = TAU * i * 0.618, -0.9 + 1.8 * i / 9
            d = Vector((math.cos(a) * math.sqrt(1 - z * z), math.sin(a) * math.sqrt(1 - z * z), z))
            p.line(d * length * 0.3, d * length * (0.7 + 0.3 * ((i * 7) % 3) / 2), LIGHT)


# --- what particles.py draws ---------------------------------------------------------------------------------------

def segments(o):
    """The object's picture as [(world a, world b, colour), ...] (none for an emitter under an object: it emits from
    that object, not a shape of its own)."""
    k = _kind(o)
    p = _Pen()
    try:
        if k == "pt_emitter":
            from .particles import host
            if host(o) is not None:
                return []
            _emitter(p, o)
            m = o.matrix_world
            return [(m @ a, m @ b, c) for a, b, c in p.seg]
        real = REAL.get(k)
        if real is not None:
            real(p, o)
        n = len(p.seg)
        icon = ICONS.get(k)
        if icon is not None:
            icon(p, o)
    except (AttributeError, TypeError):                          # a property not registered (yet): nothing to draw
        return []
    m = o.matrix_world
    ms = m @ Matrix.Scale(_size(o), 4)
    return [(m @ a, m @ b, c) for a, b, c in p.seg[:n]] + [(ms @ a, ms @ b, c) for a, b, c in p.seg[n:]]


def lines(o):
    """The picture as plain line ends [(world a, world b), ...] (for picking objects by their outline)."""
    return [(a, b) for a, b, _c in segments(o)]


def draw(ctx, objs):
    """Draw the objects' pictures, brighter and thicker when selected (called from particles.py's draw handler)."""
    import gpu
    from gpu_extras.batch import batch_for_shader
    sh = gpu.shader.from_builtin("POLYLINE_FLAT_COLOR")
    sh.uniform_float("viewportSize", (ctx.region.width, ctx.region.height))
    gpu.state.blend_set("ALPHA")
    for sel in (False, True):                                    # selected ones last, on top
        pos, col = [], []
        for o in objs:
            if o.select_get() != sel:
                continue
            for a, b, c in segments(o):
                rgba = (min(c[0] * 1.12, 1.0), min(c[1] * 1.12, 1.0), min(c[2] * 1.12, 1.0), 1.0) if sel \
                    else (c[0], c[1], c[2], 0.9)
                pos += (a, b)
                col += (rgba, rgba)
        if pos:
            sh.uniform_float("lineWidth", 2.5 if sel else 1.5)
            batch_for_shader(sh, "LINES", {"pos": pos, "color": col}).draw(sh)
    gpu.state.blend_set("NONE")


# --- plain Blender's own shape ---------------------------------------------------------------------------------------
# In Blenda the coloured picture is the object's look, so Blender's own shape is kept out of sight (display size
# HIDDEN). The shape and size plain Blender should show are kept on the object ("b4d_native", "b4d_native_size") and
# put on it while the file is written (and when Blenda mode goes off), so a file made in Blenda shows in plain Blender
# which way each force points, as near as Blender's own empty shapes allow.

HIDDEN = 1e-4
PICTURE = 0.5                                                    # the pictures' size when made


def _size(o):
    """The picture's size: the empty's own Display Size as plain Blender shows it (while hidden, as it was kept)."""
    if o.empty_display_size > 1e-3:
        return o.empty_display_size
    try:
        return max(float(o.get("b4d_native_size", PICTURE)), 1e-3)
    except (TypeError, ValueError):
        return PICTURE


def native(o):
    """The empty shape and size plain Blender should show for this object (None, None: not a particle object)."""
    k = _kind(o)
    shape = NATIVE.get(k)
    if shape is None:
        return None, None
    if k == "pt_kill":
        a = getattr(o, "b4d_pk_area", "EVERYWHERE")
        if a == "SPHERE":
            return "SPHERE", max(o.b4d_pk_radius * 0.01, 1e-3)
        if a == "BOX":
            return "CUBE", max(max(o.b4d_pk_size) * 0.005, 1e-3)
        return "PLAIN_AXES", _size(o)
    if k == "pt_emitter":
        return "CONE", 0.25                                      # the emitter draws its shape; Blender a cone the way it emits
    stored = o.get("b4d_native")
    if stored and stored != o.empty_display_type and o.empty_display_size > 1e-3:
        shape = o.empty_display_type                             # changed in plain Blender: keep that
    elif stored:
        shape = stored
    return shape, _size(o)


def _particle_empties(objs):
    return [o for o in objs if o.type == "EMPTY" and _kind(o) in NATIVE]


def hide(objs=None):
    """Blenda's look: remember the native shape and size, keep Blender's own drawing out of sight."""
    for o in _particle_empties(objs if objs is not None else bpy.data.objects):
        shape, size = native(o)
        if o.get("b4d_native") != shape:
            o["b4d_native"] = shape
        if abs(float(o.get("b4d_native_size", -1.0)) - size) > 1e-6:
            o["b4d_native_size"] = size
        if o.empty_display_type != shape:
            o.empty_display_type = shape
        if o.empty_display_size != HIDDEN:
            o.empty_display_size = HIDDEN


def show(objs=None):
    """Plain Blender's look: the native shape at its size."""
    for o in _particle_empties(objs if objs is not None else bpy.data.objects):
        shape, size = native(o)
        if o.empty_display_type != shape:
            o.empty_display_type = shape
        if abs(o.empty_display_size - size) > 1e-6:
            o.empty_display_size = size


def _on_update(scene, depsgraph=None):
    try:
        objs = [u.id.original for u in depsgraph.updates if isinstance(u.id, bpy.types.Object)] \
            if depsgraph is not None else None
        if objs is None or objs:
            hide(objs)
    except Exception:
        pass


@bpy.app.handlers.persistent
def _before_save(*_):
    try:
        show()
    except Exception:
        pass


@bpy.app.handlers.persistent
def _after_save(*_):
    try:
        hide()
    except Exception:
        pass


_HANDLERS = (("depsgraph_update_post", _on_update), ("load_post", _after_save), ("save_pre", _before_save),
             ("save_post", _after_save))


def register():
    for name, fn in _HANDLERS:
        hs = getattr(bpy.app.handlers, name)
        if fn not in hs:
            hs.append(fn)
    try:
        hide()
    except Exception:
        pass


def unregister():
    for name, fn in _HANDLERS:
        hs = getattr(bpy.app.handlers, name)
        if fn in hs:
            hs.remove(fn)
    try:
        show()                                                   # Blender mode: Blender's own shapes again
    except Exception:
        pass
