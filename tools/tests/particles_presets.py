# Headless test of the particle presets: each comes in from the Asset Browser's entry as one top object holding its
# parts; dropped on a model it is attached there (its emitter follows the model, its particles stay where they were
# born); Tracer Fire aims at its Target and follows another object picked as Aim At; Rocket Smoke Trail makes smoke.
# With B4D_SHOTS set, renders each preset's Asset Browser picture into blenda4d/presets.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender -b --factory-startup --python tools/tests/particles_presets.py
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
    check({"swirl", "drag", "heat", "fade", "fire"} <= roles, "its turbulence, friction and colour/fade mappers")
    check(all(particles._owner_group(presets.part(root, r)) == grp for r in ("swirl", "drag", "heat", "fade", "fire")),
          "they sit under its group, so they act on the smoke only")
    stages = [k for k, _o in particles.stages_of(grp, bpy.context.scene)]
    check("pt_turbulence" in stages and "pt_colormapper" in stages, "the group's stages include them")
    play_to(30)
    pos, vel = points(grp)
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


def shots():
    """The Asset Browser pictures: each preset alone, rendered square."""
    from mathutils import Vector
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 48
    sc.cycles.use_denoising = True
    sc.render.resolution_x = sc.render.resolution_y = int(os.environ.get("B4D_RES", 256))
    sc.render.film_transparent = False
    w = bpy.data.worlds.new("bg"); sc.world = w; w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
    os.makedirs(presets.PREVIEWS, exist_ok=True)
    for pid, setup in (("tracer_fire", None), ("rocket_smoke", None)):
        for o in list(sc.objects):
            if o != cam:
                bpy.data.objects.remove(o)
        root = presets.build(bpy.context, pid, location=(0, 0, 0))
        bg.inputs[0].default_value = (0.02, 0.022, 0.03, 1) if pid == "tracer_fire" else (0.25, 0.32, 0.45, 1)
        bg.inputs[1].default_value = 1.0 if pid == "tracer_fire" else 0.6
        if pid == "tracer_fire":
            presets.part(root, "target").location = (0, 40, 0)
            cam.location = (4, -3, 1.2); look = Vector((0, 10, 0)); frame = 30
        else:                                         # on a rocket that lifts off
            rocket = bpy.data.objects.new("Rocket", None); sc.collection.objects.link(rocket)
            rocket.keyframe_insert("location", frame=0)
            rocket.location.z = 12.0; rocket.keyframe_insert("location", frame=60)
            presets.attach(root, rocket)
            light = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sc.collection.objects.link(light)
            light.rotation_euler = (0.7, 0.2, 0.9); light.data.energy = 3
            cam.location = (13, -13, 6); look = Vector((0, 0, 6)); frame = 60
        cam.rotation_euler = (look - cam.location).to_track_quat("-Z", "Y").to_euler()
        play_to(frame)
        sc.render.filepath = os.path.join(presets.PREVIEWS, pid + ".png")
        bpy.ops.render.render(write_still=True)
        print("shot", sc.render.filepath, flush=True)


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
    check(any(r["name"] == "Tracer Fire" for r in presets.rows()), "the presets list")
    path = os.path.join(OUT, "presets.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    root = bpy.data.objects["Tracer Fire"]
    check(root.b4d_fx_attach is not None and presets.part(root, "source").constraints.get("Attach") is not None,
          "saved and opened again: still attached")
    print("FAILED: " + "; ".join(FAIL) if FAIL else "PASSED", flush=True)


main()
