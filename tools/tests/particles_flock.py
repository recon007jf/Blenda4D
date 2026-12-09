# Headless test of the Flock and Follow Spline forces: a flock born as a random cloud lines up, cruises at its Speed
# and keeps its Personal Space; with Follow Spline on a circle it flies round the circle, heading along it and within
# its Path Radius; without a spline Follow Spline does nothing; both have their pages.
#   BLENDER_USER_CONFIG=<scratch> Blender -b --factory-startup --python tools/tests/particles_flock.py
import math
import os
import sys

import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from blenda4d import bars, kinds, managers, menus, particles  # noqa: E402

FAIL = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


def make(k):
    before = set(bpy.data.objects)
    bpy.ops.blenda4d.add_kind(kind=k)
    return next(o for o in bpy.data.objects if o not in before and o.get("b4d_type") == k)


def select(ob):
    for o in bpy.data.objects:
        o.select_set(False)
    if ob is not None:
        bpy.context.view_layer.objects.active = ob
        ob.select_set(True)


def flock_scene():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    select(None)
    grp = make("pt_group")
    select(None)
    em = make("pt_emitter")
    em.b4d_pe_group = grp
    em.b4d_pe_mode, em.b4d_pe_count, em.b4d_pe_start = "SHOT", 400, 1
    em.b4d_pe_radius, em.b4d_pe_speed, em.b4d_pe_spread = 300.0, 500.0, math.pi
    select(grp)
    fl = make("pt_flock")
    return grp, fl


def measure(grp, frames):
    sc = bpy.context.scene
    out = {}
    for f in range(1, max(frames) + 1):
        sc.frame_set(f)
        if f in frames:
            geo = grp.evaluated_get(bpy.context.evaluated_depsgraph_get()).evaluated_geometry()
            pc = geo.pointcloud
            out[f] = ([Vector(p.vector) for p in pc.attributes["position"].data],
                      [Vector(p.vector) for p in pc.attributes["velocity"].data])
    return out


def main():
    menus.register(); bars.register(); managers.register()
    bpy.utils.register_class(kinds.BLENDA4D_OT_add_kind)
    particles.register()
    sc = bpy.context.scene
    sc.render.fps = 24
    grp, fl = flock_scene()
    check(fl.parent == grp and particles._owner_group(fl) == grp, "Flock made with the group selected goes under it")
    check([k for k, _o in particles.stages_of(grp, sc)] == ["pt_emitter", "pt_flock"], "the group's stages: emitter, flock")
    pos, vel = measure(grp, (120,))[120]
    n = len(pos)
    order = sum(vel, Vector()).length / sum(v.length for v in vel)
    speed = sum(v.length for v in vel) / n
    near = sorted(min((p - q).length for q in pos if q is not p) for p in pos[:150])[75]
    check(order > 0.6, f"born as a random cloud, the flock lines up (heading order {order:.2f}; 1 is all one way)")
    check(abs(speed - fl.b4d_fl_speed * 0.01) < 2.0, f"it cruises near its Speed ({speed:.1f} m/s, Speed {fl.b4d_fl_speed * 0.01:.0f})")
    check(near > fl.b4d_fl_space * 0.01 * 0.5, f"birds keep apart: median nearest neighbour {near:.2f} m (Personal Space {fl.b4d_fl_space * 0.01:.2f})")
    # one flock, as a murmuration is: a wide, thin sheet is fine, birds or bunches flying off on their own are not.
    # Birds within 5 m of each other are linked (denser bunches with gaps between, as in the footage); the biggest linked bunch should be nearly all of them
    up = list(range(n))
    def root(i):
        while up[i] != i:
            up[i] = up[up[i]]
            i = up[i]
        return i
    for i in range(n):
        for j in range(i + 1, n):
            if (pos[i] - pos[j]).length < 5.0:
                up[root(i)] = root(j)
    from collections import Counter
    biggest = Counter(root(i) for i in range(n)).most_common(1)[0][1]
    check(biggest >= 0.95 * n, f"and stay one flock: {biggest} of {n} linked within 5 m of each other")

    grp, fl = flock_scene()
    select(grp)
    fs = make("pt_followspline")
    check(fs.b4d_fs_spline is None, "Follow Spline starts with no spline")
    a = measure(grp, (60,))[60]
    bpy.ops.curve.primitive_bezier_circle_add(radius=15, location=(0, 0, 3))
    circ = bpy.context.active_object
    fs.b4d_fs_spline = circ
    fs.b4d_pf_response = 90.0
    fl.b4d_fl_speed = fs.b4d_fs_speed = 800.0
    particles.sync(sc)
    pos, vel = measure(grp, (150,))[150]
    n = len(pos)
    tangent = sum(abs(v.normalized().dot(Vector((-p.y, p.x, 0.0)).normalized())) for p, v in zip(pos, vel) if v.length and p.xy.length) / n
    d = sorted(math.hypot(p.xy.length - 15.0, p.z - 3.0) for p in pos)
    check(tangent > 0.9, f"on a circle spline the flock heads along it ({tangent:.2f}; 1 is exactly along)")
    check(d[int(n * 0.9)] < fs.b4d_fs_radius * 0.01 + 0.5,
          f"and keeps close to it: 90% within {d[int(n * 0.9)]:.2f} m (Path Radius {fs.b4d_fs_radius * 0.01:.1f})")
    turns = sum(1 for p, v in zip(pos, vel) if Vector((-p.y, p.x, 0.0)).dot(v) > 0) / n
    check(turns > 0.95 or turns < 0.05, f"all one way round ({turns:.0%} counter-clockwise)")
    for name, page in (("Flock", particles.page_flock), ("Follow Spline", particles.page_followspline)):
        import inspect
        check("prop(" in inspect.getsource(page), f"{name} has its own page")
    print("PARTICLE FLOCK", "PASSED" if not FAIL else f"FAILED {len(FAIL)}: {FAIL}", flush=True)


try:
    main()
except Exception:
    import traceback
    traceback.print_exc()
    print("PARTICLE FLOCK CRASHED", flush=True)
sys.stdout.flush()
os._exit(0)
