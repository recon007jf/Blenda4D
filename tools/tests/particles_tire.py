# Headless test of the Tire Smoke preset against a real burnout (2400 fps footage): specks of rubber fly back first;
# dense white smoke leaves the contact patch backward at about 10 m/s, the air stops it within a metre or two, and it
# billows to metres across, rolling out low along the ground for seconds. Dropped on a wheel it rides along with it
# but does not turn round as the wheel spins.
#   BLENDER_USER_CONFIG=<scratch> Blender -b --factory-startup --python tools/tests/particles_tire.py
import math
import os
import sys

import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from blenda4d import assets, assets_library as lib, bars, kinds, managers, menus, particles  # noqa: E402
from blenda4d import particles_presets as presets  # noqa: E402

FAIL = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


def cloud(grp):
    ev = grp.evaluated_get(bpy.context.evaluated_depsgraph_get())
    geo = ev.evaluated_geometry()
    pc = geo.pointcloud
    if pc is None:
        return [], [], []
    m = ev.matrix_world
    rad = [a.value for a in pc.attributes["radius"].data] if "radius" in pc.attributes else []
    return ([m @ Vector(p.vector) for p in pc.attributes["position"].data],
            [m.to_3x3() @ Vector(p.vector) for p in pc.attributes["velocity"].data], rad)


def smoke():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    a = lib.find(f"{presets.LIBRARY}|{presets.TYPE}|Tire Smoke")
    check(a is not None and a["catalog"] == presets.FOLDER, "Tire Smoke is an Asset Browser entry under Presets/Particles")
    root = assets.place(bpy.context, a, location=(0.0, 0.0, 0.0), target=None)
    grp, bits = presets.part(root, "group"), presets.part(root, "bits")
    check(grp.b4d_pg_render == "VOLUME" and bits is not None, "white smoke as a cloud, and rubber bits")
    sc = bpy.context.scene
    seen = {}
    for f in range(1, 97):
        sc.frame_set(f)
        if f in (3, 24, 72, 96):
            seen[f] = (cloud(grp), cloud(bits))
    (p3, v3, r3), (b3, bv3, _br) = seen[3]
    check(len(b3) > 0 and sum(v.length for v in bv3) / len(bv3) > 8.0,
          f"rubber bits fly back fast from the start ({sum(v.length for v in bv3) / max(len(bv3), 1):.0f} m/s)")
    check(sum(v.y for v in v3) / len(v3) < -4.0, f"the smoke leaves backward ({sum(v.y for v in v3) / len(v3):.1f} m/s along -Y)")
    p96, v96, r96 = seen[96][0]
    slow = sorted(v.length for v in v96)[len(v96) // 2]
    check(slow < 1.5, f"the air soon stops it: most puffs drift ({slow:.1f} m/s, the middle one)")
    behind = sorted(-p.y for p in p96)[len(p96) // 2]
    low = sorted(p.z for p in p96)[int(len(p96) * 0.8)]
    wide = max(p.x for p in p96) - min(p.x for p in p96)
    print(f"     after 4 s: {len(p96)} puffs; middle {behind:.1f} m behind; 80% below {low:.1f} m; {wide:.1f} m wide; "
          f"puffs {min(r3):.2f} m at first, up to {max(r96):.2f} m", flush=True)
    check(behind > 1.0, "the smoke lies behind the tire")
    check(low < 2.0, "and rolls out low along the ground")
    check(wide > 1.5, "spreading wide")
    check(max(r96) > 5 * min(r3), "puffs billow to many times their first size")
    check(min(p.z for p in p96) > -0.3, f"never down through the road (lowest {min(p.z for p in p96):.2f} m)")
    for row in presets.PRESETS["tire_smoke"]["controls"]:
        if row is not None:
            owner = root if row[0] == "" else presets.part(root, row[0])
            check(owner is not None and (hasattr(owner, row[1]) or row[1].startswith("@")), f"control {row[2]} has its setting")


def wheel():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    bpy.ops.mesh.primitive_cylinder_add(radius=0.33, depth=0.22, location=(0.0, 0.0, 0.33), rotation=(0.0, math.pi / 2, 0.0))
    w = bpy.context.active_object
    bpy.ops.object.transform_apply(rotation=True)      # the axle along X, as wheels are built
    a = lib.find(f"{presets.LIBRARY}|{presets.TYPE}|Tire Smoke")
    root = assets.place(bpy.context, a, location=(0.0, 0.0, 0.0), target=w)
    src = presets.part(root, "source")
    check(root.b4d_fx_attach == w, "dropped on a wheel, it attaches to it")
    def back():
        bpy.context.view_layer.update()
        return src.matrix_world.to_3x3() @ Vector((0.0, 1.0, 0.0))
    d0 = back()
    w.rotation_euler.x = math.radians(130.0)            # the wheel spins
    d1 = back()
    check(d0.dot(d1) > 0.999 and (src.matrix_world.translation.z < 0.2),
          f"as the wheel spins the smoke still goes back along the road, from the bottom ({d1.y:.2f}, {d1.z:.2f})")
    w.location.y = 5.0
    w.rotation_euler.z = math.radians(90.0)             # the car drives on and turns
    d2 = back()
    check(abs(src.matrix_world.translation.y - 5.0) < 0.5 and abs(abs(d2.x) - abs(d0.y)) < 0.05,
          "and it rides along and turns with the car")


def main():
    menus.register(); bars.register(); managers.register()
    bpy.utils.register_class(kinds.BLENDA4D_OT_add_kind)
    particles.register()
    presets.register()
    bpy.context.scene.render.fps = 24
    smoke()
    wheel()
    print("PARTICLE TIRE", "PASSED" if not FAIL else f"FAILED {len(FAIL)}: {FAIL}", flush=True)


try:
    main()
except Exception:
    import traceback
    traceback.print_exc()
    print("PARTICLE TIRE CRASHED", flush=True)
sys.stdout.flush()
os._exit(0)
