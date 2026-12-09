# Headless test of the Vortex force and the Tornado preset against real tornadoes (Canton, Texas 2017 footage;
# Doppler-radar wind profiles): the air goes round one way, fastest at the core's edge and slower farther out (a
# Rankine vortex); outside the core it spirals in, inside it rises; the Tornado preset's funnel cloud is a dark grey
# volume turning down from some 600 m, and its debris whirls round its foot and falls back.
#   BLENDER_USER_CONFIG=<scratch> Blender -b --factory-startup --python tools/tests/particles_weather.py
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


def clear():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)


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


def cloud(grp):
    ev = grp.evaluated_get(bpy.context.evaluated_depsgraph_get())
    geo = ev.evaluated_geometry()
    pc = geo.pointcloud
    if pc is None:
        return [], []
    m = ev.matrix_world
    return ([m @ Vector(p.vector) for p in pc.attributes["position"].data],
            [m.to_3x3() @ Vector(p.vector) for p in pc.attributes["velocity"].data])


def vortex():
    clear()
    select(None)
    grp = make("pt_group")
    select(None)
    em = make("pt_emitter")
    em.b4d_pe_group = grp
    # still particles on a ring of radii, in a level disc 2 m up
    em.rotation_euler = (math.pi / 2, 0.0, 0.0)
    em.location = (0.0, 0.0, 2.0)
    em.b4d_pe_shape = "CIRCLE"
    em.b4d_pe_radius = 6000.0
    em.b4d_pe_mode, em.b4d_pe_count, em.b4d_pe_start = "SHOT", 600, 1
    em.b4d_pe_speed = 0.0
    em.b4d_pe_life = 1000.0
    select(grp)
    vx = make("pt_vortex")
    check(vx.parent == grp and particles._owner_group(vx) == grp, "Vortex made with the group selected goes under it")
    check([k for k, _o in particles.stages_of(grp, bpy.context.scene)] == ["pt_emitter", "pt_vortex"],
          "the group's stages: emitter, Vortex")
    vx.b4d_vx_speed, vx.b4d_vx_core, vx.b4d_vx_top = 3000.0, 1500.0, 1500.0
    vx.b4d_pf_response = 100.0
    vx.b4d_vx_inflow, vx.b4d_vx_updraft = 0.0, 0.0
    sc = bpy.context.scene
    for f in range(1, 7):
        sc.frame_set(f)
    pos, vel = cloud(grp)
    n = len(pos)
    ccw = sum(1 for p, v in zip(pos, vel) if Vector((-p.y, p.x, 0.0)).dot(v) > 0) / n
    check(ccw > 0.97, f"the air goes round one way ({ccw:.0%} counter-clockwise, as most northern-hemisphere tornadoes)")
    rings = {}
    for p, v in zip(pos, vel):
        r = p.xy.length
        tan = v.dot(Vector((-p.y, p.x, 0.0)).normalized()) if r else 0.0
        rings.setdefault(int(r // 5.0) * 5, []).append(tan)
    prof = {k: sum(t) / len(t) for k, t in sorted(rings.items()) if t}
    print("     speed by radius (m: m/s): " + "  ".join(f"{k}-{k + 5}: {s:.1f}" for k, s in prof.items()), flush=True)
    peak = max(prof, key=prof.get)
    check(peak in (10, 15), f"fastest at the core's edge (15 m here; fastest in the {peak}-{peak + 5} m ring)")
    check(abs(prof[peak] - 30.0) < 8.0, f"near Wind Speed there ({prof[peak]:.0f} m/s, Wind Speed 30)")
    far = max(prof)
    check(prof[0] < 0.6 * prof[peak] and prof[far] < 0.6 * prof[peak],
          f"and slower inside the core ({prof[0]:.0f}) and farther out ({prof[far]:.0f} m/s at {far} m)")
    # inflow and updraft
    vx.b4d_vx_inflow, vx.b4d_vx_updraft = 40.0, 2000.0
    particles.sync(sc)
    for f in range(1, 7):
        sc.frame_set(f)
    pos, vel = cloud(grp)
    out = [(p, v) for p, v in zip(pos, vel) if p.xy.length > 25.0]
    inn = [(p, v) for p, v in zip(pos, vel) if p.xy.length < 12.0]
    inward = sum(1 for p, v in out if v.xy.dot(p.xy) < 0) / max(len(out), 1)
    up = sum(v.z for _p, v in inn) / max(len(inn), 1)
    check(inward > 0.9, f"outside the core the air spirals in ({inward:.0%} heading inward)")
    check(up > 5.0, f"inside it the air rises ({up:.1f} m/s up, Updraft 20)")
    import inspect
    check("prop(" in inspect.getsource(particles.page_vortex), "Vortex has its own page")
    check(particles.ICONS.get("pt_vortex") and particles.LABELS.get("pt_vortex") == "Vortex", "Vortex has its name and icon")


def tornado():
    clear()
    a = lib.find(f"{presets.LIBRARY}|{presets.TYPE}|Tornado")
    check(a is not None and a["catalog"] == presets.FOLDER, "Tornado is an Asset Browser entry under Presets/Particles")
    root = assets.place(bpy.context, a, location=(0.0, 0.0, 0.0), target=None)
    bad = [o.name for o in [root, *root.children_recursive] if o.name.endswith((".001", ".002"))]
    check(not bad, f"no Blender-numbered names among its parts ({bad or 'none'})")
    grp, debris, shape = (presets.part(root, r) for r in ("group", "debris", "funnel"))
    check(None not in (grp, debris, shape), "a funnel cloud, its Funnel Shape and debris")
    check(grp.b4d_pg_render == "VOLUME" and shape.hide_render, "the funnel renders as cloud; its shape is only a guide")
    sc = bpy.context.scene
    for f in range(1, 121):
        sc.frame_set(f)
    pos, vel = cloud(grp)
    top = max(p.z for p in pos)
    print(f"     funnel: {len(pos)} puffs, up to {top:.0f} m", flush=True)
    check(len(pos) > 300 and top > 400.0, f"the funnel reaches up toward the cloud base ({top:.0f} m)")
    low = [p for p in pos if p.z < 100.0]
    high = [p for p in pos if p.z > 400.0]
    wl = sorted(p.xy.length for p in low)[len(low) // 2] if low else 0.0
    wh = sorted(p.xy.length for p in high)[len(high) // 2] if high else 0.0
    check(low and high and wh > 1.8 * wl, f"narrow at the ground, wide at the top ({wl:.0f} m, then {wh:.0f} m out)")
    ccw = sum(1 for p, v in zip(pos, vel) if Vector((-p.y, p.x, 0.0)).dot(v) > 0) / len(pos)
    check(ccw > 0.9, f"and turning ({ccw:.0%} counter-clockwise)")
    dp, dv = cloud(debris)
    turning = sum(1 for p, v in zip(dp, dv) if Vector((-p.y, p.x, 0.0)).dot(v) > 0) / max(len(dp), 1)
    dz = sorted(p.z for p in dp)[int(len(dp) * 0.8)] if dp else 0.0
    dr = sorted(p.xy.length for p in dp)[int(len(dp) * 0.8)] if dp else 0.0
    print(f"     debris: {len(dp)}, 80% below {dz:.0f} m, within {dr:.0f} m", flush=True)
    check(len(dp) > 100 and turning > 0.8, f"debris whirls round its foot ({turning:.0%} turning)")
    check(dz < 150.0 and dr < 250.0, "and stays low and near it")
    under = [p for p in dp if p.z < -1.0]
    print(f"     below ground: {len(under)}, lowest {min((p.z for p in dp), default=0):.1f} m; e.g. {under[:3]}", flush=True)
    check(not under, "never below the ground")
    for row in presets.PRESETS["tornado"]["controls"]:
        if row is not None:
            owner = presets.part(root, row[0])
            check(owner is not None and hasattr(owner, row[1]), f"control {row[2]} has its setting")


def main():
    menus.register(); bars.register(); managers.register()
    bpy.utils.register_class(kinds.BLENDA4D_OT_add_kind)
    particles.register()
    presets.register()
    bpy.context.scene.render.fps = 24
    vortex()
    tornado()
    print("PARTICLE WEATHER", "PASSED" if not FAIL else f"FAILED {len(FAIL)}: {FAIL}", flush=True)


try:
    main()
except Exception:
    import traceback
    traceback.print_exc()
    print("PARTICLE WEATHER CRASHED", flush=True)
sys.stdout.flush()
os._exit(0)
