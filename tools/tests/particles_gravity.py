# Headless test of the project Gravity shared by Particles and Dynamics (Project Settings > Simulation, m/s per
# second; Joseph, Dec 3): it is 0 by default, so out of the box particles fall only by Gravity objects; set, it pulls
# every particle straight down on top of any Gravity objects, as in C4D 2027; Dynamics reads the same one setting;
# a file saved with the particles' own older project Gravity (cm/s per second) opens falling the same; a marble
# dropped with only the project Gravity still comes to rest on the floor.
#   BLENDER_USER_CONFIG=<scratch> Blender -b --factory-startup --python tools/tests/particles_gravity.py
import os
import sys
import tempfile

import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from blenda4d import assets, assets_library as lib, bars, dynamics, kinds, managers, menus, particles  # noqa: E402
from blenda4d import particles_presets as presets  # noqa: E402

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


def scene():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    select(None)
    grp = make("pt_group")
    select(None)
    em = make("pt_emitter")
    em.b4d_pe_group = grp
    em.b4d_pe_mode, em.b4d_pe_count, em.b4d_pe_start = "SHOT", 20, 1
    em.b4d_pe_speed, em.b4d_pe_life = 0.0, 1000.0
    return grp


def fall(grp, frames=25):
    """Mean vertical speed after frames-1 frames (m/s)."""
    sc = bpy.context.scene
    for f in range(1, frames + 1):
        sc.frame_set(f)
    geo = grp.evaluated_get(bpy.context.evaluated_depsgraph_get()).evaluated_geometry()
    vel = [Vector(p.vector) for p in geo.pointcloud.attributes["velocity"].data]
    return sum(v.z for v in vel) / len(vel)


def main():
    menus.register(); bars.register(); managers.register()
    bpy.utils.register_class(kinds.BLENDA4D_OT_add_kind)
    particles.register()
    dynamics.register()
    presets.register()
    sc = bpy.context.scene
    sc.render.fps = 24
    check(sc.b4d_dyn_gravity == 0.0, "the project Gravity is 0 by default")
    grp = scene()
    v = fall(grp)
    check(abs(v) < 1e-3, f"so with no Gravity object nothing falls ({v:.3f} m/s after 1 s)")
    sc.b4d_dyn_gravity = 9.81
    particles.sync(sc)
    v = fall(grp)
    check(abs(v + 9.81) < 0.3, f"set to 9.81, every particle falls by it ({v:.2f} m/s after 1 s)")
    select(grp)
    g = make("pt_gravity")
    g.b4d_pf_accel = 981.0
    particles.sync(sc)
    v = fall(grp)
    check(abs(v + 19.62) < 0.5, f"and it adds to a Gravity object's pull ({v:.2f} m/s after 1 s, both 9.81)")
    check(abs(dynamics.gravity_vector(sc).z + 19.62) < 1e-3, "Dynamics reads the same setting (and the Gravity object)")
    import inspect
    check("b4d_dyn_gravity" in inspect.getsource(dynamics), "shown once, as Gravity under Project Settings > Simulation")
    # a file saved with the particles' own older project Gravity, 981 cm/s per second
    bpy.data.objects.remove(g)
    sc.b4d_dyn_gravity = 0.0
    sc["b4d_sim_gravity"] = 981.0
    path = os.path.join(tempfile.mkdtemp(), "old_gravity.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
    bpy.ops.wm.open_mainfile(filepath=path)
    sc = bpy.context.scene
    sc.render.fps = 24
    check(abs(sc.b4d_dyn_gravity - 9.81) < 1e-4 and not sc.get("b4d_sim_gravity"),
          f"an older file opens with its Gravity moved over ({sc.b4d_dyn_gravity:.2f} m/s per second)")
    grp = next(o for o in bpy.data.objects if o.get("b4d_type") == "pt_group")
    particles.sync(sc)
    v = fall(grp)
    check(abs(v + 9.81) < 0.3, f"and its particles fall as they did ({v:.2f} m/s after 1 s)")
    # marbles with the project Gravity only
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    a = lib.find(f"{presets.LIBRARY}|{presets.TYPE}|Marbles")
    root = assets.place(bpy.context, a, location=(0.0, 0.0, 0.0), target=None)
    bpy.data.objects.remove(presets.part(root, "fall"))
    particles.sync(sc)
    marbles = presets.part(root, "group")
    for f in range(1, 24 * 8):
        sc.frame_set(f)
    geo = marbles.evaluated_get(bpy.context.evaluated_depsgraph_get()).evaluated_geometry()
    pc = geo.pointcloud
    pos = [Vector(p.vector) for p in pc.attributes["position"].data]
    vel = [Vector(p.vector) for p in pc.attributes["velocity"].data]
    on = [p for p in pos if abs(p.x) < 1.5 and abs(p.y) < 1.5]
    check(on and all(-0.002 < p.z < 0.03 for p in on),
          f"marbles dropped with only the project Gravity land and rest on the floor ({len(on)} on it)")
    check(max(abs(v.z) for v in vel) < 0.2, f"and stop hopping (fastest up or down {max(abs(v.z) for v in vel):.2f} m/s)")
    print("PARTICLE GRAVITY", "PASSED" if not FAIL else f"FAILED {len(FAIL)}: {FAIL}", flush=True)


try:
    main()
except Exception:
    import traceback
    traceback.print_exc()
    print("PARTICLE GRAVITY CRASHED", flush=True)
sys.stdout.flush()
os._exit(0)
