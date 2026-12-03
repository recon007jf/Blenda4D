# Headless test of the burst presets against their real-world references.
# Fireworks (5 inch aerial shell, 480 fps footage): the shell climbs, slowing, to about 150 m in 5.5 s trailing sparks;
# the stars leave at over 100 m/s, air stops them within about a second at some 50 m out; they sag and burn out in
# 2 to 3 s; Burst Frame sets how high the shell climbs (a thrown body: height = g t^2 / 2).
#   BLENDER_USER_CONFIG=<scratch> Blender -b --factory-startup --python tools/tests/particles_bursts.py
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


def clear():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)


def drop(name, target=None, at=(0.0, 0.0, 0.0)):
    a = lib.find(f"{presets.LIBRARY}|{presets.TYPE}|{name}")
    check(a is not None and a["catalog"] == presets.FOLDER, f"{name} is an Asset Browser entry under Presets/Particles")
    return assets.place(bpy.context, a, location=at, target=target)


def points(grp):
    ev = grp.evaluated_get(bpy.context.evaluated_depsgraph_get())
    geo = ev.evaluated_geometry()
    pc = geo.pointcloud
    if pc is None:
        return [], []
    return ([ev.matrix_world @ Vector(p.vector) for p in pc.attributes["position"].data],
            [Vector(p.vector) for p in pc.attributes["velocity"].data])


def fireworks():
    clear()
    root = drop("Fireworks")
    shell, burst, stars, trail = (presets.part(root, r) for r in ("shell", "burst", "group", "trail"))
    check(None not in (shell, burst, stars, trail), "Fireworks: a shell with its trail, a burst with its stars")
    sc = bpy.context.scene
    bf = burst.b4d_pe_start
    seen = {}
    for f in range(1, bf + 120):
        sc.frame_set(f)
        if f in (bf // 2, bf - 1, bf + 1, bf + 12, bf + 24, bf + 48, bf + 100):
            seen[f] = (shell.matrix_world.translation.z, points(trail), points(stars))
    t = bf / sc.render.fps
    check(abs(seen[bf - 1][0] - 9.81 * t * t / 2) < 2.0, f"the shell climbs to {seen[bf - 1][0]:.0f} m by the burst "
          f"(5 inch shells burst near 150 m; {t:.1f} s up)")
    check(seen[bf // 2][0] > 0.7 * seen[bf - 1][0], "slowing as it climbs (three quarters up at half time)")
    check(len(seen[bf // 2][1][0]) > 10, f"trailing sparks on the way up ({len(seen[bf // 2][1][0])})")
    check(len(seen[bf + 24][1][0]) == 0, "and no more sparks once it has burst")
    check(not seen[bf - 1][2][0] and len(seen[bf + 1][2][0]) == burst.b4d_pe_count, f"{burst.b4d_pe_count} stars, all on the Burst Frame")
    def spread(f):
        pos, vel = seen[f][2]
        mid = sum(pos, Vector()) / len(pos)
        return sorted((p - mid).length for p in pos)[len(pos) // 2], sum(v.length for v in vel) / len(vel), mid
    r1, v1, m1 = spread(bf + 1)
    r24, v24, m24 = spread(bf + 24)
    r48, v48, m48 = spread(bf + 48)
    print(f"     burst: {v1:.0f} m/s at first, {v24:.1f} m/s after 1 s; {r24:.0f} m then {r48:.0f} m out; middle "
          f"{m1.z:.0f} m, {m48.z:.0f} m after 2 s", flush=True)
    check(v1 > 80, f"the stars leave fast ({v1:.0f} m/s)")
    check(v24 < 0.15 * v1, f"air has nearly stopped them within a second ({v24:.1f} m/s)")
    check(35 < r24 < 65 and r48 - r24 < 5, f"so the ball grows to about 50 m out and stops ({r24:.0f} m, then {r48:.0f} m)")
    check(m48.z < m24.z - 1.0, "then sags")
    check(not seen[bf + 100][2][0], "and has burned out within 4 s")
    # Burst Frame sets the height
    burst.b4d_pe_start = 96
    sc.frame_set(1); sc.frame_set(96)
    check(abs(shell.matrix_world.translation.z - 9.81 * 4.0 ** 2 / 2) < 1.0,
          f"an earlier Burst Frame bursts lower ({shell.matrix_world.translation.z:.0f} m at 4 s)")
    for row in presets.PRESETS["fireworks"]["controls"]:
        if row is not None:
            owner = presets.part(root, row[0])
            check(owner is not None and hasattr(owner, row[1]), f"Fireworks: control {row[2]} has its setting")


def main():
    menus.register(); bars.register(); managers.register()
    bpy.utils.register_class(kinds.BLENDA4D_OT_add_kind)
    particles.register()
    presets.register()
    bpy.context.scene.render.fps = 24
    fireworks()
    print("PARTICLE BURSTS", "PASSED" if not FAIL else f"FAILED {len(FAIL)}: {FAIL}", flush=True)


try:
    main()
except Exception:
    import traceback
    traceback.print_exc()
    print("PARTICLE BURSTS CRASHED", flush=True)
sys.stdout.flush()
os._exit(0)
