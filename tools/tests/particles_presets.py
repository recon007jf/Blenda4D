# Headless test of the particle presets: each comes in from the Asset Browser's entry as one top object holding its
# parts; dropped on a model it is attached there (its emitter follows the model, its particles stay where they were
# born); Tracer Fire aims at its Target and follows another object picked as Aim At; Rocket Smoke Trail makes smoke.
# With B4D_SHOTS set, renders each preset's Asset Browser picture into blenda4d/presets.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender -b --factory-startup --python tools/tests/particles_presets.py
import math
import os
import sys

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from blenda4d import assets, assets_library as lib, bars, kinds, managers, menus, particles  # noqa: E402
from blenda4d import particles_presets as presets  # noqa: E402

FAIL = []
OUT = os.environ.get("B4D_OUT", "/tmp")


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


def play_to(frame):
    for f in range(0, frame + 1):
        bpy.context.scene.frame_set(f)


def points(grp):
    """Positions and velocities (world) of the group's particles."""
    from mathutils import Vector
    ev = grp.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m = ev.matrix_world
    geo = ev.evaluated_geometry()
    pc = geo.pointcloud
    if pc is None:
        return [], []
    pos = [m @ Vector(p.co) for p in pc.points]
    vel = [m.to_3x3() @ Vector(v.vector) for v in pc.attributes["velocity"].data] if "velocity" in pc.attributes else []
    return pos, vel


def tracer(cube):
    from mathutils import Vector
    a = lib.find(f"{presets.LIBRARY}|{presets.TYPE}|Tracer Fire")
    check(a is not None and a["catalog"] == presets.FOLDER, "Tracer Fire is an Asset Browser entry under Presets/Particles")
    root = assets.place(bpy.context, a, location=(1.0, 0.0, 2.0), target=cube)
    check(root.get("b4d_type") == presets.KIND and kinds.kind_of(root) == presets.KIND, "one top object: a Particle Effect")
    src, grp, tgt = (presets.part(root, r) for r in ("source", "group", "target"))
    check(None not in (src, grp, tgt), "its parts: emitter, Particle Group, Target")
    check(particles.kind(src) == particles.EMITTER and src.b4d_pe_group == grp, "the emitter fills the effect's group")
    check(grp.b4d_pg_render == "STREAKS", "the group renders Streaks")
    check(root.b4d_fx_attach == cube, "dropped on the cube: attached to it")
    bpy.context.view_layer.update()
    check((src.matrix_world.translation - Vector((1.0, 0.0, 2.0))).length < 1e-4, "the emitter sits where it was dropped")
    cube.location.x += 3.0
    bpy.context.view_layer.update()
    check(abs(src.matrix_world.translation.x - 4.0) < 1e-3, "it follows the cube when the cube moves")
    cube.location.x -= 3.0
    play_to(20)
    pos, vel = points(grp)
    check(len(pos) >= 5, f"rounds are fired ({len(pos)})")
    bpy.context.view_layer.update()
    aim = (tgt.matrix_world.translation - src.matrix_world.translation).normalized()
    if vel:
        mean = sum(vel, Vector()) / len(vel)
        check(mean.normalized().dot(aim) > 0.98, f"the rounds fly at the Target ({mean.normalized().dot(aim):.3f})")
    # Aim At another object: the emitter turns to it
    other = bpy.data.objects.new("Enemy", None)
    bpy.context.collection.objects.link(other)
    other.location = (-20.0, 10.0, 2.0)
    root.b4d_fx_aim = other
    bpy.context.view_layer.update()
    to = (other.location - src.matrix_world.translation).normalized()
    y = src.matrix_world.to_3x3() @ Vector((0, 1, 0))
    check(y.normalized().dot(to) > 0.999, "Aim At: the emitter turns to the picked object")
    other.location = (20.0, -10.0, 2.0)
    bpy.context.view_layer.update()
    to = (other.location - src.matrix_world.translation).normalized()
    y = src.matrix_world.to_3x3() @ Vector((0, 1, 0))
    check(y.normalized().dot(to) > 0.999, "...and follows it as it moves")
    root.b4d_fx_aim = tgt
    # the page's controls are the parts' own settings
    grp.b4d_pg_core = (0.2, 1.0, 0.3)
    check(tuple(round(c, 3) for c in presets.part(root, "group").b4d_pg_core) == (0.2, 1.0, 0.3), "Core Color is the group's")
    # let go
    root.b4d_fx_attach = None
    bpy.context.view_layer.update()
    check(src.constraints.get("Attach") is None, "Attach To cleared: no longer attached")
    check((src.matrix_world.translation - Vector((1.0, 0.0, 2.0))).length < 1e-3, "...and it stays where it was")
    root.b4d_fx_attach = cube
    check(src.constraints.get("Attach") is not None and src.constraints[0].name == "Attach",
          "Attach To picked again: attached, before the aim")
    root.b4d_fx_attach = root
    check(root.b4d_fx_attach == cube and src.constraints["Attach"].target == cube,
          "an effect cannot be attached to itself: it stays attached as it was")
    return root


def smoke(rocket):
    a = lib.find(f"{presets.LIBRARY}|{presets.TYPE}|Rocket Smoke Trail")
    root = assets.place(bpy.context, a, location=(0.0, 5.0, 0.0), target=rocket)
    src, grp = presets.part(root, "source"), presets.part(root, "group")
    check(grp.b4d_pg_render == "VOLUME", "the smoke group renders as Smoke")
    roles = {o.get("b4d_fx_role") for o in root.children_recursive}
    check({"swirl", "drag", "heat", "fade", "fire", "spread", "rise"} <= roles, "its turbulence, friction and colour/fade mappers")
    check(all(particles._owner_group(presets.part(root, r)) == grp for r in ("swirl", "drag", "heat", "fade", "fire", "spread", "rise")),
          "they sit under its group, so they act on the smoke only")
    stages = [k for k, _o in particles.stages_of(grp, bpy.context.scene)]
    check("pt_turbulence" in stages and "pt_colormapper" in stages, "the group's stages include them")
    play_to(30)
    pos, vel = points(grp)
    check(bpy.context.scene.cycles.volume_bounces >= 4, "Cycles lets light bounce inside the smoke (white, not grey)")
    check(len(pos) > 100, f"smoke puffs are born ({len(pos)})")
    if vel:
        down = sum(1 for v in vel if v.z < 0) / len(vel)
        check(down > 0.6, f"the exhaust leaves downward ({down:.0%})")
    def has_volume():
        geo = grp.evaluated_get(bpy.context.evaluated_depsgraph_get()).evaluated_geometry()
        return geo.volume is not None
    sc = bpy.context.scene
    sc.b4d_rendered_view = False
    check(not has_volume(), "a Solid viewport shows the puffs, not the smoke (fast)")
    particles.set_rendered_view(sc, True)
    check(has_volume(), "a Rendered viewport shows the smoke itself")
    particles.set_rendered_view(sc, False)
    # a rocket lifting off fast: the smoke is born all along its way, not in one clump per frame
    src.b4d_pe_speed, src.b4d_pe_speed_var = 300.0, 0.0     # a slow exhaust, so only the rocket's own speed could leave gaps
    rocket.keyframe_insert("location", frame=0)
    rocket.location.z += 12.0
    rocket.keyframe_insert("location", frame=60)
    play_to(60)
    pos, _vel = points(grp)
    top = sorted(p.z for p in pos)[-60:]
    gap = max(b - a for a, b in zip(top, top[1:]))
    check(gap < 0.15, f"a fast-moving emitter leaves no gaps between frames (largest {gap:.2f} m)")
    others = presets.part(bpy.data.objects["Tracer Fire"], "group")
    check(not any(k == "pt_turbulence" for k, _o in particles.stages_of(others, bpy.context.scene)),
          "the tracers are not swirled by the smoke's turbulence")
    return root


# per preset: camera place, where it looks, frame, background colour, background strength, sun
SHOTS = {"tracer_fire": ((4, -3, 1.2), (0, 10, 0), 30, (0.02, 0.022, 0.03), 1.0, False),
         "rocket_smoke": ((13, -13, 6), (0, 0, 6), 60, (0.25, 0.32, 0.45), 0.6, True),
         "sparks": ((2.6, -2.6, 1.2), (0, 0, 0.8), 30, (0.02, 0.022, 0.03), 1.0, False),
         "magic_dust": ((1.6, -1.6, 0.6), (0, 0, 0), 60, (0.03, 0.02, 0.06), 1.0, False),
         "confetti": ((5, -5, 2.5), (0, 0, 2.5), 24, (0.12, 0.1, 0.18), 1.0, True),
         "snow": ((9, -9, 3), (0, 0, 3), 120, (0.05, 0.07, 0.12), 1.0, False),
         "rain": ((9, -9, 3), (0, 0, 3), 40, (0.04, 0.05, 0.07), 1.0, False),
         # flocks: the camera is placed from the flock's middle once it has flown ("flock")
         "birds": ((-9, -16, -4), "flock", 150, (0.62, 0.66, 0.72), 1.0, False),
         "fish": ((-2.2, -3.0, -0.6), "flock", 150, (0.02, 0.16, 0.24), 1.0, True),
         "marbles": ((0.3, -0.3, 0.13), (0, 0, 0.03), 78, (0.55, 0.55, 0.58), 0.8, True),
         "fireworks": ((0, -190, 70), (0, 0, 135), 146, (0.004, 0.005, 0.012), 1.0, False),
         "explosion_ground": ((0, -48, 8), (0, 0, 11), 36, (0.35, 0.42, 0.55), 0.6, True),
         "explosion_air": ((0, -48, 18), (0, 0, 20), 36, (0.35, 0.42, 0.55), 0.6, True),
         "explosion_nuclear": ((0, -1500, 25), (0, 0, 250), 200, (0.45, 0.52, 0.62), 0.7, True),
         "tornado": ((0, -1300, 40), (0, 0, 290), 120, (0.3, 0.33, 0.33), 0.7, True),
         "tire_smoke": ((6.5, 0.6, 1.5), (0, -1.6, 0.6), 96, (0.3, 0.34, 0.4), 0.6, True),
         "rain_objects": ((0.7, -1.7, 1.15), (0.05, 0, 0.5), 96, (0.05, 0.06, 0.08), 1.0, True),
         "laser_bolts": ((2.6, 5.4, 2.0), (0.0, 8.8, 1.5), 61, (0.02, 0.02, 0.03), 1.0, True),
         "laser_beam": ((2.4, 4.6, 2.0), (0.0, 7.0, 1.5), 72, (0.02, 0.02, 0.03), 1.0, True),
         "gunfire_impacts": ((1.3, 13.0, 1.8), (0.0, 14.9, 1.45), 60, (0.04, 0.045, 0.05), 1.0, True),
         "grinder_sparks": ((3.2, 0.2, 1.1), (0.0, 1.8, 0.5), 30, (0.015, 0.015, 0.02), 1.0, False),
         "welding_sparks": ((1.5, -1.5, 1.3), (0.0, 0.0, 0.75), 40, (0.015, 0.015, 0.02), 1.0, False),
         "sorcerer_portal": ((1.2, -6.0, 0.3), (0.0, 0.0, -0.4), 60, (0.01, 0.01, 0.015), 1.0, False),
         "cosmic_portal": ((0.8, -4.6, 0.2), (0.0, 0.0, 0.0), 60, (0.005, 0.005, 0.012), 1.0, False),
         "campfire_embers": ((2.2, -2.2, 1.0), (0.0, 0.0, 1.0), 90, (0.01, 0.008, 0.012), 1.0, False),
         "fountain": ((2.6, -2.6, 1.0), (0.0, 0.0, 0.7), 60, (0.25, 0.32, 0.45), 0.8, True),
         "bubbles": ((1.6, -1.6, 0.9), (0.0, 0.0, 0.9), 150, (0.01, 0.06, 0.1), 1.0, True),
         "falling_leaves": ((3.0, -3.0, 2.6), (0.0, 0.0, 2.3), 150, (0.55, 0.6, 0.66), 0.9, True),
         "fireflies": ((3.5, -3.5, 1.2), (0.0, 0.0, 0.9), 150, (0.01, 0.015, 0.03), 1.0, False),
         "steam": ((1.5, -1.5, 0.8), (0.0, 0.0, 0.65), 60, (0.04, 0.045, 0.05), 1.0, True),
         "dust_impact": ((7, -7, 2.5), (0, 0, 1.0), 40, (0.45, 0.5, 0.58), 0.8, True),
         "explosion_smoke": ((0, -40, 8), (0, 0, 10), 90, (0.45, 0.52, 0.62), 0.7, True),
         "thruster_flame": ((2.2, -2.2, -0.6), (0.0, 0.0, -0.9), 20, (0.005, 0.005, 0.01), 1.0, False)}


def shots():
    """The Asset Browser pictures: each preset alone, rendered square."""
    from mathutils import Vector
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 48
    sc.cycles.use_denoising = True
    sc.render.resolution_x = sc.render.resolution_y = int(os.environ.get("B4D_RES", 256))
    w = bpy.data.worlds.new("bg"); sc.world = w; w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    os.makedirs(presets.PREVIEWS, exist_ok=True)
    only = [x for x in os.environ.get("B4D_ONLY", "").split(",") if x]
    for pid, (cam_at, look, frame, color, strength, sun) in SHOTS.items():
        if only and pid not in only:
            continue
        for o in list(sc.objects):
            bpy.data.objects.remove(o)
        cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
        cam.data.clip_end = 20000.0                  # (the mushroom cloud is seen from over a kilometre)
        root = presets.build(bpy.context, pid, location=(0, 0, 0))
        if pid == "tracer_fire":
            presets.part(root, "target").location = (0, 40, 0)
        if pid == "rocket_smoke":                     # on a rocket that lifts off
            rocket = bpy.data.objects.new("Rocket", None); sc.collection.objects.link(rocket)
            rocket.keyframe_insert("location", frame=0)
            rocket.location.z = 12.0; rocket.keyframe_insert("location", frame=60)
            presets.attach(root, rocket)
        if pid == "tire_smoke":                       # a tire on a road
            bpy.ops.mesh.primitive_torus_add(major_radius=0.24, minor_radius=0.09, location=(0, 0, 0.33),
                                             rotation=(0, math.pi / 2, 0))
            tire = bpy.context.active_object
            tm = bpy.data.materials.new("tire"); tm.diffuse_color = (0.02, 0.02, 0.02, 1)
            tm.use_nodes = True; tm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.02, 0.02, 0.02, 1)
            tire.data.materials.append(tm)
            bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0))
            rm = bpy.data.materials.new("road"); rm.use_nodes = True
            rm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.08, 0.08, 0.085, 1)
            bpy.context.active_object.data.materials.append(rm)
        if sun:
            light = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sc.collection.objects.link(light)
            light.rotation_euler = (0.7, 0.2, 0.9); light.data.energy = 3
        sc.render.use_motion_blur = pid == "rain_objects"   # (falling rain reads as streaks, as a camera sees it)
        if pid == "rain_objects":                     # a rim light so the clear water catches highlights
            rim = bpy.data.objects.new("rim", bpy.data.lights.new("rim", "AREA")); sc.collection.objects.link(rim)
            rim.data.energy = 600; rim.data.size = 2.0; rim.location = (0.3, 2.0, 2.2)
            rim.rotation_euler = (Vector((0, 0, 0.5)) - rim.location).to_track_quat("-Z", "Y").to_euler()
            presets.part(root, "source").b4d_pe_rate = 6000.0   # (a downpour, so the picture shows it)
        bg.inputs[0].default_value = (*color, 1)
        bg.inputs[1].default_value = strength
        play_to(frame)
        if look == "flock":
            pos, _vel = points(presets.part(root, "group"))
            look = sum(pos, Vector()) / len(pos)
            cam_at = look + Vector(cam_at)
        cam.location = cam_at
        cam.rotation_euler = (Vector(look) - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(os.environ.get("B4D_SHOT_DIR", presets.PREVIEWS), pid + ".png")
        bpy.ops.render.render(write_still=True)
        print("shot", sc.render.filepath, flush=True)


def portals():
    """The two portals: each opens from a point on its Open Frame, stands upright, and its particles do what the
    effect is: the Sorcerer's Portal flings sparks that fall; the Cosmic Portal's energy spirals into its middle and
    its vortex turns only its own particles; Close Frame shrinks it shut."""
    from mathutils import Vector
    sc = bpy.context.scene
    for pid in ("sorcerer_portal", "cosmic_portal"):
        name = presets.PRESETS[pid]["name"]
        root = presets.build(bpy.context, pid, location=(60, 0, 2))
        grp, ring = presets.part(root, "group"), presets.part(root, "ring")
        check(root.name == name and grp is not None and ring is not None and presets.part(root, "window") is not None,
              f"{name}: its parts")
        for row in presets.PRESETS[pid]["controls"]:
            if row is not None:
                owner = presets.part(root, row[0])
                check(owner is not None and hasattr(owner, row[1]), f"{name}: control {row[2]} has its setting")
        sc.frame_set(1)
        check(ring.scale[0] < 0.01, f"{name}: closed before it opens ({ring.scale[0]:.3f})")
        play_to(60)
        check(abs(ring.scale[0] - 1.0) < 1e-3, f"{name}: open after Open Frame ({ring.scale[0]:.3f})")
        normal = ring.matrix_world.to_3x3() @ Vector((0, 0, 1))
        check(abs(normal.z) < 0.01, f"{name}: stands upright")
        pos, vel = points(grp)
        check(len(pos) > 500, f"{name}: makes particles ({len(pos)})")
        c = Vector((60, 0, 2))
        if pid == "sorcerer_portal":
            check(sum(p.z for p in pos) / len(pos) < 2.0, f"{name}: sparks fall")
        else:
            d = sorted((p - c).length for p in pos)
            check(d[len(d) // 2] < 1.0, f"{name}: energy spirals inward (half within {d[len(d) // 2]:.2f} m of a 1.2 m rim)")
            vx = presets.part(root, "vortex")
            check(particles._owner_group(vx) == grp, f"{name}: its vortex turns only its own particles")
        presets.part(root, "source").b4d_pe_stop = 70
        play_to(95)
        check(ring.scale[0] < 0.01, f"{name}: shut after Close Frame ({ring.scale[0]:.3f})")
        for o in [root] + list(root.children_recursive):
            bpy.data.objects.remove(o)


def others():
    """The other presets: each comes in whole and makes what it should."""
    from mathutils import Vector
    sc = bpy.context.scene
    for pid in ("sparks", "magic_dust", "confetti", "snow", "rain"):
        root = presets.build(bpy.context, pid, location=(30, 0, 0))
        name = presets.PRESETS[pid]["name"]
        grp = presets.part(root, "group")
        check(root.name == name and grp is not None and presets.part(root, "source") is not None, f"{name}: its parts")
        for row in presets.PRESETS[pid]["controls"]:
            if row is not None:
                owner = presets.part(root, row[0])
                check(owner is not None and hasattr(owner, row[1]), f"{name}: control {row[2]} has its setting")
        play_to(40)
        pos, vel = points(grp)
        check(len(pos) > 20, f"{name}: makes particles ({len(pos)})")
        if pid == "confetti":
            check(len(pos) == 400, f"Confetti: one burst of 400 pieces ({len(pos)})")
        if pid in ("snow", "rain"):
            check(all(p.z < 10.01 + 1e-3 for p in pos) and sum(v.z for v in vel) / len(vel) < 0, f"{name}: falls from the sky")
            xs = [p.x - 30 for p in pos]
            check(max(xs) - min(xs) > 10, f"{name}: over a wide area ({max(xs) - min(xs):.1f} m)")
            check(root.b4d_fx_attach is None, f"{name}: never attached")
        if pid == "sparks":
            check(sum(v.z for v in vel) / len(vel) > -20, f"Sparks: thrown up, then falling")
        for o in [root] + list(root.children_recursive):
            bpy.data.objects.remove(o)


def radii(grp):
    """The particles' true radii (what renders), however the viewport draws them."""
    ev = grp.evaluated_get(bpy.context.evaluated_depsgraph_get())
    geo = ev.evaluated_geometry()                     # (kept: the point cloud lives as long as it)
    pc = geo.pointcloud
    if pc is None or not len(pc.points):
        return []
    a = pc.attributes.get("b4d_radius") or pc.attributes["radius"]
    return [d.value for d in a.data]


def impacts():
    """The hit presets: each comes in whole, its controls resolve, what it fires hits the wall and what a hit throws
    out appears at a size that renders; the wall is marked where it is hit."""
    sc = bpy.context.scene
    seconds = {"laser_bolts": ("spark_group",), "laser_beam": ("spark_group",),
               "gunfire_impacts": ("dust_group", "chip_group"), "grinder_sparks": (), "welding_sparks": ()}
    for i, (pid, others_) in enumerate(seconds.items()):
        root = presets.build(bpy.context, pid, location=(60 + 40 * i, 0, 0))
        name = presets.PRESETS[pid]["name"]
        for row in presets.PRESETS[pid]["controls"]:
            if row is not None:
                owner = presets.part(root, row[0])
                check(owner is not None and hasattr(owner, row[1]), f"{name}: control {row[2]} has its setting")
        groups = [presets.part(root, "group")] + [presets.part(root, r) for r in others_]
        check(all(g is not None for g in groups), f"{name}: its groups")
        most = [0] * len(groups)
        small = []
        for f in range(0, 49):
            sc.frame_set(f)
            if f >= 20:
                for k, g in enumerate(groups):
                    r = radii(g)
                    most[k] = max(most[k], len(r))
                    if k and r:
                        small.append(min(r))
        check(most[0] > 0, f"{name}: fires ({most[0]})")
        for k, g in enumerate(groups[1:], 1):
            check(most[k] > 0, f"{name}: hits throw out {g.name} ({most[k]})")
        if small:
            check(min(small) > 1e-4, f"{name}: what a hit throws out has a size ({min(small) * 100:.2f} cm)")
        wall = presets.part(root, "floor")
        if wall is not None and pid != "welding_sparks" and pid != "grinder_sparks":
            ev = wall.evaluated_get(bpy.context.evaluated_depsgraph_get())
            at = ev.data.attributes.get("b4d_hit_map")
            mx = max((d.value for d in at.data), default=0.0) if at else 0.0
            check(mx > 0.05, f"{name}: the wall is marked where hit ({mx:.2f})")
        for o in [root] + list(root.children_recursive):
            bpy.data.objects.remove(o)


def batch2():
    """Batch 2: each comes in whole, its controls resolve, and its particles do what the effect is."""
    from mathutils import Vector
    sc = bpy.context.scene
    frames = {"campfire_embers": 60, "fountain": 60, "bubbles": 120, "falling_leaves": 120, "fireflies": 120,
              "steam": 50, "dust_impact": 60, "explosion_smoke": 90, "thruster_flame": 20}
    for i, (pid, frame) in enumerate(frames.items()):
        at = Vector((300 + 60 * i, 0, 0))
        root = presets.build(bpy.context, pid, location=at)
        name = presets.PRESETS[pid]["name"]
        grp = presets.part(root, "group")
        check(root.name == name and grp is not None and presets.part(root, "source") is not None, f"{name}: its parts")
        for row in presets.PRESETS[pid]["controls"]:
            if row is not None:
                owner = presets.part(root, row[0])
                ok = owner is not None and (row[1] == "@ramp" or hasattr(owner, row[1]))
                check(ok, f"{name}: control {row[2]} has its setting")
        check(os.path.exists(os.path.join(presets.PREVIEWS, pid + ".png")), f"{name}: has its Asset Browser picture")
        play_to(frame)
        pos, vel = points(grp)
        n = len(pos)
        check(n > 5, f"{name}: makes particles ({n})")
        if not n:
            continue
        mz = sum(p.z for p in pos) / n - at.z
        vz = sum(v.z for v in vel) / n if vel else 0.0
        spread = max(max(abs(p.x - at.x), abs(p.y - at.y)) for p in pos)
        print(f"     {name}: n {n}, mean height {mz:.2f} m, mean vz {vz:.2f} m/s, reach {spread:.2f} m", flush=True)
        if pid == "campfire_embers":
            check(vz > 0.1 and mz > 0.3, f"{name}: embers drift up ({mz:.2f} m, {vz:.2f} m/s)")
        if pid == "fountain":
            top = max(p.z for p in pos) - at.z
            check(0.9 < top < 1.8, f"{name}: the jet rises about 1.3 m ({top:.2f} m)")
            check(min(p.z for p in pos) > at.z - 0.02, f"{name}: the water falls into the basin, not through it")
            check(any(v.z < -1.0 for v in vel), f"{name}: and falls back")
        if pid == "bubbles":
            check(vz > 0.1 and vz < 1.0, f"{name}: bubbles rise steadily ({vz:.2f} m/s)")
        if pid == "falling_leaves":
            check(-1.5 < vz < -0.1, f"{name}: leaves fall slowly ({vz:.2f} m/s)")
            check(len(particles.carried(presets.part(root, "source"))) == 4, f"{name}: they show four stand-in leaves")
        if pid == "fireflies":
            check(abs(vz) < 0.3 and 0.0 < mz < 2.5, f"{name}: fireflies hover at meadow height ({mz:.2f} m)")
        if pid == "steam":
            check(vz > 0.1, f"{name}: steam rises ({vz:.2f} m/s)")
        if pid == "dust_impact":
            check(spread > 2.0 and mz < 1.5, f"{name}: dust spreads low and wide ({spread:.1f} m out, {mz:.2f} m up)")
            check(min(p.z for p in pos) > at.z - 0.05, f"{name}: it stays above the ground")
        if pid == "explosion_smoke":
            check(mz > 2.0, f"{name}: the smoke climbs ({mz:.1f} m)")
        if pid == "thruster_flame":
            check(vz < -5.0, f"{name}: the flame leaves the nozzle fast ({vz:.1f} m/s)")
            check(mz > -3.0, f"{name}: and dies within a few metres ({mz:.2f} m)")
        for o in [root] + list(root.children_recursive):
            bpy.data.objects.remove(o)


def main():
    menus.register(); bars.register(); managers.register()
    bpy.utils.register_class(kinds.BLENDA4D_OT_add_kind)
    particles.register()
    presets.register()
    if os.environ.get("B4D_SHOTS"):
        shots()
        return
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    bpy.ops.mesh.primitive_cube_add(location=(0, 0, 1))
    cube = bpy.context.active_object
    bpy.ops.mesh.primitive_cylinder_add(location=(0, 5, 3), depth=4, radius=0.4)
    rocket = bpy.context.active_object
    tracer(cube)
    smoke(rocket)
    others()
    portals()
    impacts()
    batch2()
    check(any(r["name"] == "Tracer Fire" for r in presets.rows()), "the presets list")
    path = os.path.join(OUT, "presets.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    root = bpy.data.objects["Tracer Fire"]
    check(root.b4d_fx_attach is not None and presets.part(root, "source").constraints.get("Attach") is not None,
          "saved and opened again: still attached")
    print("FAILED: " + "; ".join(FAIL) if FAIL else "PASSED", flush=True)


main()
