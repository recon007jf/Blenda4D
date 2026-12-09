# Headless test of smoke and fire the C4D way (fluids.py, fluid_presets.py), measured on the rocket-launch case:
#   an empty scene with an animated rocket -> Fluid Flow tag on its engine -> Rocket Launch preset -> Render Smoke & Fire ->
#   Bake. Checks the box covers the engine over the whole flight, counts the clicks, times the bake, checks the fire
#   and the ground smoke, renders a frame, and plays the baked file in plain Blender. Then every other preset is put
#   on its stand-in and played a little: fire burns / smoke rises, the Explosion bursts once and pushes outward.
#   BLENDER_USER_CONFIG=<scratch> Blender -b --factory-startup --python tools/tests/fluid_presets.py
#   B4D_RES=<divisions> overrides the rocket's bake resolution (default: the preset's); B4D_SHOTS=1 renders the
#   presets' Asset Browser pictures into blenda4d/presets/<id>.png.
import math
import os
import subprocess
import sys
import tempfile
import time

import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import blenda4d  # noqa: E402

FAIL = []
TMP = tempfile.mkdtemp(prefix="b4d_flow_")
CLICKS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


def click(n, what):
    CLICKS.append((n, what))


def fresh(frames=120):
    bpy.ops.wm.read_homefile(use_empty=True)
    sc = bpy.context.scene
    sc.render.fps = 24
    sc.frame_start, sc.frame_end = 1, frames
    sc.world = bpy.data.worlds.new("World")
    sc.world.use_nodes = True
    return sc


def evaluated_domain(out):
    return out.evaluated_get(bpy.context.evaluated_depsgraph_get()).modifiers[0].domain_settings


def grids(out):
    de = evaluated_domain(out)
    return list(de.density_grid), list(de.flame_grid), tuple(de.domain_resolution)


def inside(out, p, pad=0.0):
    loc, sc = out.location, out.scale
    return all(loc[i] - sc[i] - pad <= p[i] <= loc[i] + sc[i] + pad for i in range(3))


def rocket():
    """An animated rocket, as a user would have it: a body lifting off with an engine disc parented to it."""
    from blenda4d import fluid_presets
    sc = fresh()
    eng = fluid_presets._standin(bpy.context, "rocket", (0, 0, 0))
    return sc, eng, eng.parent


def rocket_launch():
    from blenda4d import fluids, om_menu, fluid_presets
    sc, eng, body = rocket()
    # 1. select the engine (1 click), Simulate > Fluid Flow (2 clicks)
    click(1, "select the engine in the viewport or Object Manager")
    om_menu.add(bpy.context, eng, "FLUID_FLOW")
    click(2, "Simulate > Fluid Flow")
    outs = fluids.outputs(sc, gas=True)
    check(len(outs) == 1 and outs[0].get("b4d_auto_size"), "the tag makes the Fluid Domain, Auto Size on")
    out = outs[0]
    check(abs(sc.gravity[2] + 9.81) < 0.01, "the tag brings Gravity (smoke rises against it)")
    # the box covers the engine over the whole flight
    ok = True
    for f in range(sc.frame_start, sc.frame_end + 1, 10):
        sc.frame_set(f)
        p = eng.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.translation
        ok = ok and inside(out, p)
    sc.frame_set(1)
    lo_z = out.location.z - out.scale.z
    check(ok, f"Auto Size: the box covers the engine over the whole flight (box {tuple(round(2 * s, 1) for s in out.scale)} m)")
    check(abs(lo_z) < 1e-4 and fluids.domain(out).use_collision_border_bottom, "the box stands on the ground, a wall")
    check(fluids.domain(out).use_adaptive_domain, "adaptive box on")
    # 2. the Rocket Launch preset dropped on the engine (Asset Browser: Presets tab + drag)
    a = fluid_presets.find("Rocket Launch")
    t0 = time.time()
    fluid_presets.place(bpy.context, a, target=eng)
    click(2, "Asset Browser: Presets tab, drag Rocket Launch onto the engine")
    f = fluids.flow(eng)
    d = fluids.domain(out)
    check(f.flow_type == "BOTH" and f.use_initial_velocity and f.velocity_coord[2] < 0,
          "Rocket Launch: fire + smoke blasting down")
    look = {label: s.default_value for label, s, *_ in fluids.look_nodes(out)}
    check(abs(look.get("Flame Length", 0) - 2.2) < 1e-5 and abs(look.get("Brightness", 0) - 80) < 1e-4,
          f"the look sliders are set ({len(look)} sliders)")
    check(out.active_material is not None and out.active_material.node_tree.nodes.get("Flame Colors") is not None,
          "the Smoke & Fire material has the flame color ramp")
    # 3. Render Smoke & Fire (Render Settings: 1 click to open, 1 click)
    bpy.ops.blenda4d.render_smoke_fire()
    click(2, "Render Settings > Render Smoke & Fire")
    check(fluids.is_render_smoke_fire(sc) and sc.cycles.volume_bounces == 4 and not sc.cycles.use_light_tree,
          "Render Smoke & Fire: Cycles volume settings")
    bg = next(n for n in sc.world.node_tree.nodes if n.type == "BACKGROUND")
    check(bg.inputs["Strength"].default_value == 0.0, "the world's light is off")
    # 4. Bake (select the Output, Cache tab, Bake: 3 clicks)
    res = int(os.environ.get("B4D_RES", "0"))
    if res:
        d.resolution_max = res
    d.cache_directory = os.path.join(TMP, "rocket")
    t1 = time.time()
    r = bpy.ops.blenda4d.fluid_bake(name=out.name, what="BAKE")
    bake_s = time.time() - t1
    click(3, "select the Fluid Domain, Cache tab, Bake")
    check(r == {"FINISHED"} and d.has_cache_baked_data, "Bake: the whole frame range is baked")
    frac, n, total = fluids.bake_progress(d)
    check(frac == 1.0 and n == total, f"the progress reads full ({n} of {total} frames)")
    vs = max(fluids.box_size(out)) / d.resolution_max
    print(f"MEASURE bake {bake_s:.1f} s for {total} frames at {d.resolution_max} divisions (voxel {vs * 100:.1f} cm), "
          f"box {tuple(round(x, 1) for x in fluids.box_size(out))} m; set-up {t1 - t0:.2f} s", flush=True)
    # what came out: a flame at the engine, and smoke on the ground spread wide
    sc.frame_set(60)
    dens, flame, (rx, ry, rz) = grids(out)
    check(sum(flame) > 1.0, f"frame 60: fire ({sum(flame):.1f})")
    check(sum(dens) > 10.0, f"frame 60: smoke ({sum(dens):.1f})")
    if rx * ry * rz == len(dens) and sum(dens) > 0:
        low = [i for i in range(len(dens)) if dens[i] > 0.05 and (i // (rx * ry)) < rz * 0.15]
        xs = [i % rx for i in low]
        check(len(low) > 50 and (max(xs) - min(xs)) > rx * 0.3,
              f"the smoke rolls along the ground ({len(low)} cells low down, {max(xs) - min(xs) if xs else 0} of {rx} wide)")
    # Clear Cache
    path = os.path.join(TMP, "rocket.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    shot = os.path.join(TMP, "rocket_f60.png")
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 240, 320, 100
    sc.cycles.samples = 8
    cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    bz = fluids.box_size(out).z
    cam.location = (0, -bz * 1.6, bz * 0.35)
    cam.rotation_euler = (math.radians(90), 0, 0)
    sc.render.filepath = shot
    t2 = time.time()
    bpy.ops.render.render(write_still=True)
    print(f"MEASURE render frame 60 at 240x320, 8 samples: {time.time() - t2:.1f} s", flush=True)
    img = bpy.data.images.load(shot)
    px = list(img.pixels)
    lit = sum(1 for i in range(0, len(px), 4) if px[i] > 0.5 and px[i] > px[i + 2] * 1.3)
    check(lit > 50, f"the render shows fire ({lit} orange pixels, {shot})")
    plain(path)
    bpy.ops.blenda4d.fluid_bake(name=out.name, what="FREE")
    check(not d.has_cache_baked_data, "Clear Cache frees it")
    return path


PLAIN = """
import bpy
sc = bpy.context.scene
out = next(o for o in sc.objects if any(m.type == 'FLUID' and m.fluid_type == 'DOMAIN' for m in o.modifiers))
sc.frame_set(40)
de = out.evaluated_get(bpy.context.evaluated_depsgraph_get()).modifiers[0].domain_settings
print('PLAIN', round(sum(de.density_grid), 1), round(sum(de.flame_grid), 1),
      out.active_material.node_tree.nodes['Flame Length'].outputs[0].default_value)
"""


def plain(path):
    """The saved, baked file in plain Blender: the cache plays and the look sliders are there."""
    r = subprocess.run([bpy.app.binary_path, "-b", "--factory-startup", path, "--python-expr", PLAIN],
                       capture_output=True, text=True, timeout=600)
    line = next((l for l in r.stdout.splitlines() if l.startswith("PLAIN")), "")
    parts = line.split()
    check(len(parts) == 4 and float(parts[1]) > 1 and float(parts[2]) > 0.1 and abs(float(parts[3]) - 2.2) < 1e-4,
          f"plain Blender plays the baked file and keeps the sliders: {line or r.stderr[-300:]}")


def others():
    from blenda4d import fluids, fluid_presets
    for pid in ("fire_campfire", "fire_torch", "fire_explosion", "fire_smoke_plume"):
        sc = fresh(60)
        a = next(r for r in fluid_presets.rows() if r["id"] == pid)
        out = fluid_presets.place(bpy.context, a, location=(0, 0, 0))
        d = fluids.domain(out)
        d.resolution_max = 40                         # quick
        d.cache_directory = os.path.join(TMP, pid)
        em = bpy.context.view_layer.objects.active
        most = 0.0
        for fr in range(1, 31):
            sc.frame_set(fr)
            most = max(most, sum(grids(out)[1]))
        dens, flame, (rx, ry, rz) = grids(out)
        flame = [most]
        name = a["name"]
        if pid == "fire_smoke_plume":
            check(sum(dens) > 5 and sum(flame) < 0.01, f"{name}: smoke, no fire ({sum(dens):.1f})")
        else:
            check(sum(flame) > 0.1, f"{name}: it burns ({sum(flame):.2f})")
        if rx * ry * rz == len(dens) and sum(dens) > 0:
            zc = sum(dens[i] * (i // (rx * ry)) for i in range(len(dens))) / sum(dens) / rz
            ez = (em.matrix_world.translation.z - (out.location.z - out.scale.z)) / fluids.box_size(out).z
            check(zc > ez, f"{name}: the smoke rises above its source ({zc:.2f} > {ez:.2f} of the box height)")
        if pid == "fire_explosion":
            f = fluids.flow(em)
            sc.frame_set(3)
            on3 = f.use_inflow
            sc.frame_set(10)
            check(on3 and not f.use_inflow, "Explosion: the fuel goes in once (Emitting keyed off after the burst)")
            push = [o for o in sc.objects if o.get("b4d_fluid_push") == em.name]
            check(len(push) == 1 and push[0].field.type == "FORCE", "Explosion: a short outward push (Force field)")


SHOT_FRAME = {"fire_rocket_launch": 70, "fire_explosion": 9, "fire_campfire": 50, "fire_torch": 50,
              "fire_smoke_plume": 60}


def shots():
    """The presets' pictures for the Asset Browser: each one played to its moment at a low resolution, with a ground,
    a sun for the smoke and the fire's own light, rendered small."""
    from blenda4d import fluids, fluid_presets
    only = [x for x in os.environ.get("B4D_ONLY", "").split(",") if x]
    for pid, p in fluid_presets.PRESETS.items():
        if only and pid not in only:
            continue
        at = SHOT_FRAME[pid]
        sc = fresh(at + 30)
        a = next(r for r in fluid_presets.rows() if r["id"] == pid)
        out = fluid_presets.place(bpy.context, a, location=(0, 0, 0))
        d = fluids.domain(out)
        d.resolution_max = int(os.environ.get("B4D_SHOT_RES", "80"))
        d.cache_directory = os.path.join(TMP, "shot_" + pid)
        bpy.ops.blenda4d.render_smoke_fire()
        bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, 0))
        ground = bpy.context.active_object
        gm = bpy.data.materials.new("Ground")
        gm.diffuse_color = (0.08, 0.08, 0.08, 1)
        gm.use_nodes = True
        next(n for n in gm.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"].default_value = \
            (0.06, 0.055, 0.05, 1)
        ground.data.materials.append(gm)
        sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
        sun.data.energy = 4.0
        bg = next(n for n in sc.world.node_tree.nodes if n.type == "BACKGROUND")
        bg.inputs["Strength"].default_value = 0.25          # a little sky for the picture (Render Smoke & Fire turns it off)
        sun.rotation_euler = (math.radians(50), 0, math.radians(35))
        sc.collection.objects.link(sun)
        for fr in range(1, at + 1):
            sc.frame_set(fr)
        cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
        sc.collection.objects.link(cam)
        sc.camera = cam
        size = fluids.box_size(out)
        em = bpy.context.view_layer.objects.active
        h = max(size.z * (0.55 if pid == "fire_rocket_launch" else 0.7), 1.0)
        aim = Vector((0, 0, h * 0.45))
        cam.data.lens = 40
        cam.location = aim + Vector((0, -h * 1.7, h * 0.05))
        cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.resolution_x = sc.render.resolution_y = 256
        sc.render.resolution_percentage = 100
        sc.cycles.samples = 32
        sc.render.filepath = os.path.join(fluid_presets.PREVIEWS, pid + ".png")
        bpy.ops.render.render(write_still=True)
        print("SHOT", sc.render.filepath, em.name, flush=True)


def main():
    blenda4d.register()
    from blenda4d import switch
    switch._register_mode()
    try:
        if os.environ.get("B4D_SHOTS"):
            shots()
            return
        rocket_launch()
        others()
        total = sum(n for n, _ in CLICKS)
        print(f"MEASURE clicks from an animated rocket to baked fire and smoke: {total}", flush=True)
        for n, what in CLICKS:
            print(f"   {n}  {what}", flush=True)
    finally:
        blenda4d.unregister()
        print("RESULT", "all passed" if not FAIL else f"{len(FAIL)} failed: {FAIL}", flush=True)


main()
