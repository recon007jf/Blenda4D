# Headless test of the burst presets against their real-world references.
# Fireworks (5 inch aerial shell, 480 fps footage): the shell climbs, slowing, to about 150 m in 5.5 s trailing sparks;
# the stars leave at over 100 m/s, air stops them within about a second at some 50 m out; they sag and burn out in
# 2 to 3 s; Burst Frame sets how high the shell climbs (a thrown body: height = g t^2 / 2).
# Ground and Mid-Air Explosion (propane tank footage at 1000 fps; fuel fireballs ~20 m across burning ~1.7 s): the
# fireball reaches full size within a second, burns (gives light) only at first, then is smoke that rises; on the
# ground it is a half ball going up, in the air a whole ball.
# Nuclear Explosion (declassified test films): the cap rises fast and spreads wider than it is tall, a stem of dust
# climbs under it, a skirt of dust spreads out low along the ground.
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


def luminance(grp):
    ev = grp.evaluated_get(bpy.context.evaluated_depsgraph_get())
    geo = ev.evaluated_geometry()
    pc = geo.pointcloud
    return [a.value for a in pc.attributes["luminance"].data] if pc is not None and "luminance" in pc.attributes else []


def blast(name, up_only):
    clear()
    root = drop(name)
    grp, src = presets.part(root, "group"), presets.part(root, "source")
    check(grp.b4d_pg_render == "VOLUME" and bpy.context.scene.cycles.volume_bounces >= 4,
          f"{name}: renders as a cloud, with the light bounces thick smoke needs")
    sc = bpy.context.scene
    seen = {}
    for f in range(1, 145):
        sc.frame_set(f)
        if f in (4, 24, 72, 144):
            seen[f] = (points(grp)[0], luminance(grp))
    base = src.matrix_world.translation.z
    pos = seen[24][0]
    mid = sum(pos, Vector()) / len(pos)
    r = sorted((p - mid).length for p in pos)[int(len(pos) * 0.8)]
    check(3.0 < r < 10.0, f"{name}: within a second the fireball is full size ({r:.1f} m out, with its puffs some 20 m across)")
    check(max(seen[4][1]) > 1.0, f"{name}: it burns at first (light {max(seen[4][1]):.1f})")
    check(max(seen[72][1] or [0.0]) < 0.05, f"{name}: and has stopped burning by 3 s, as smoke ({max(seen[72][1] or [0.0]):.2f})")
    late = seen[144][0]
    rise = (sum(late, Vector()) / len(late)).z - mid.z
    check(rise > 4.0, f"{name}: the smoke rises ({rise:.1f} m from 1 s to 6 s)")
    low = min(p.z for p in pos) - base
    if up_only:
        check(low > -1.5, f"{name}: a half ball going up from the ground (lowest {low:.1f} m)")
    else:
        check(low < -3.0, f"{name}: a whole ball, out every way (lowest {low:.1f} m below the blast)")
        check(abs(base - 15.0) < 1e-3, f"{name}: dropped on the ground it goes off 15 m up")
    for row in presets.PRESETS[presets.find(name)["id"]]["controls"]:
        if row is not None:
            owner = presets.part(root, row[0])
            check(owner is not None and (hasattr(owner, row[1]) or row[1].startswith("@")), f"{name}: control {row[2]} has its setting")


def nuclear():
    clear()
    root = drop("Nuclear Explosion")
    cap, stem, skirt = presets.part(root, "group"), presets.part(root, "stem_group"), presets.part(root, "skirt_group")
    check(None not in (cap, stem, skirt), "Nuclear Explosion: a cap, a stem and a ground skirt")
    from blenda4d import particles_nodes as pn
    els = pn.ramp_group(presets.part(root, "heat")).nodes["Gradient"].color_ramp.elements
    check(len(els) == 6 and els[0].color[2] > 0.9,
          "its colours are its own, not those of the deleted explosion before it (a mapper of the same name)")
    sc = bpy.context.scene
    seen = {}
    for f in range(1, 241):
        sc.frame_set(f)
        if f in (72, 240):
            seen[f] = [points(g)[0] for g in (cap, stem, skirt)]
    def mid(ps):
        return sum(ps, Vector()) / len(ps)
    c72, c240 = mid(seen[72][0]), mid(seen[240][0])
    speed = (c240.z - c72.z) / 7.0
    print(f"     cap: {c72.z:.0f} m at 3 s, {c240.z:.0f} m at 10 s", flush=True)
    check(25.0 < speed < 60.0, f"the cap climbs fast ({speed:.0f} m/s; the films show tens of m/s)")
    capp = seen[240][0]
    wide = sorted((p - c240).xy.length for p in capp)[int(len(capp) * 0.8)]
    tall = sorted(abs(p.z - c240.z) for p in capp)[int(len(capp) * 0.8)]
    check(wide > 1.5 * tall, f"and spreads far wider than it is tall ({wide:.0f} m across the middle, {tall:.0f} m up and down)")
    stemp = seen[240][1]
    check(max(p.z for p in stemp) > min(p.z for p in capp) - 60.0, "the stem reaches up to the cap")
    check(max((p.xy - c240.xy).length for p in stemp) < wide, "and is narrower than it")
    skp = seen[240][2]
    check(sorted(p.z for p in skp)[int(len(skp) * 0.8)] < 40.0, "the skirt stays low along the ground")
    check(sorted(p.xy.length for p in skp)[int(len(skp) * 0.8)] > 100.0, "and spreads out wide")


def main():
    menus.register(); bars.register(); managers.register()
    bpy.utils.register_class(kinds.BLENDA4D_OT_add_kind)
    particles.register()
    presets.register()
    bpy.context.scene.render.fps = 24
    fireworks()
    blast("Ground Explosion", True)
    blast("Mid-Air Explosion", False)
    nuclear()
    print("PARTICLE BURSTS", "PASSED" if not FAIL else f"FAILED {len(FAIL)}: {FAIL}", flush=True)


try:
    main()
except Exception:
    import traceback
    traceback.print_exc()
    print("PARTICLE BURSTS CRASHED", flush=True)
sys.stdout.flush()
os._exit(0)
