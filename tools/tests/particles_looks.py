# Headless test of the Particle Group's render looks: Sprites (one or several pictures in one sheet, picked at random
# or played over life), Shapes, Streaks (stretched along the flight by speed) and Blobs; each built for renders only
# unless Show in Viewport is on; and back to plain spheres. Renders one Cycles frame of each to B4D_OUT.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender -b --factory-startup --python tools/tests/particles_looks.py
import math
import os
import sys

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from blenda4d import bars, kinds, managers, menus, particles, particles_looks as looks  # noqa: E402

FAIL = []
OUT = os.environ.get("B4D_OUT", "/tmp")


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


def make(kind):
    before = set(bpy.data.objects)
    bpy.ops.blenda4d.add_kind(kind=kind)
    return [o for o in bpy.data.objects if o not in before]


def play_to(frame):
    for f in range(0, frame + 1):
        bpy.context.scene.frame_set(f)


def pictures():
    import numpy as np
    paths = []
    for i, c in enumerate(((1, .2, .2), (.2, 1, .2), (.2, .4, 1))):
        n = 64
        y, x = np.mgrid[0:n, 0:n] / (n - 1) * 2 - 1
        px = np.zeros((n, n, 4), np.float32)
        px[..., 0], px[..., 1], px[..., 2] = c
        px[..., 3] = np.clip(1 - np.sqrt(x * x + y * y), 0, 1)
        im = bpy.data.images.new(f"pic{i}", n, n, alpha=True)
        im.pixels.foreach_set(px.ravel())
        p = os.path.join(OUT, f"pic{i}.png")
        im.filepath_raw, im.file_format = p, "PNG"
        im.save()
        bpy.data.images.remove(im)
        paths.append(p)
    return paths


def evaluated(grp):
    geo = grp.evaluated_get(bpy.context.evaluated_depsgraph_get()).evaluated_geometry()
    inst = geo.instances_pointcloud()
    n_inst = len(inst.points) if inst is not None else 0
    data = {}
    if inst is not None:
        for name in ("b4d_cell", "b4d_life"):
            if name in inst.attributes:
                data[name] = [d.value for d in inst.attributes[name].data]
        if "instance_transform" in inst.attributes:
            data["xf"] = [tuple(d.value) for d in inst.attributes["instance_transform"].data]
    pc = geo.pointcloud
    pts = len(pc.points) if pc is not None else 0
    speeds = [d.vector.length for d in pc.attributes["velocity"].data] if pc is not None else []
    mesh = len(geo.mesh.vertices) if geo.mesh is not None else 0
    col = geo.mesh is not None and "Color" in geo.mesh.attributes
    return n_inst, pts, mesh, data, speeds, col


def render(name):
    sc = bpy.context.scene
    sc.render.filepath = os.path.join(OUT, f"look_{name}.png")
    bpy.ops.render.render(write_still=True)


def main():
    menus.register(); bars.register(); managers.register()
    bpy.utils.register_class(kinds.BLENDA4D_OT_add_kind)
    particles.register()
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    sc = bpy.context.scene
    sc.render.fps = 30
    sc.frame_start, sc.frame_end = 0, 250
    sc.b4d_sim_gravity = 0.0
    em = next(o for o in make("pt_emitter") if particles.kind(o) == particles.EMITTER)
    grp = em.b4d_pe_group
    em.b4d_pe_shape, em.b4d_pe_rate, em.b4d_pe_per, em.b4d_pe_life, em.b4d_pe_speed = "SPHERE", 300.0, "SECOND", 90.0, 100.0
    em.b4d_pe_spread, em.b4d_pe_pradius, em.b4d_pe_size, em.b4d_pe_color_mode = 60.0, 4.0, (20.0, 20.0, 20.0), "RANDOM"
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.location, cam.rotation_euler = (0, -3.2, 0.8), (math.radians(80), 0, 0)
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 16
    sc.render.resolution_x, sc.render.resolution_y = 480, 320
    w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.01, 0.01, 0.015, 1)

    # Sprites: three pictures, one click
    paths = pictures()
    particles.set_sprites(grp, paths)
    sheet = looks.sheet_of(grp)
    check(grp.b4d_pg_render == "SPRITES" and sheet is not None and tuple(grp["b4d_sprite_grid"]) == (2, 2, 3)
          and sheet.packed_file is not None, f"three pictures make a 2 x 2 sheet kept in the file ({tuple(grp.get('b4d_sprite_grid', ()))})")
    particles.sync(sc)
    play_to(40)
    n_inst, pts, mesh, data, speeds, _c = evaluated(grp)
    check(n_inst == 0 and pts > 300, f"Sprites are built for renders only: the viewport keeps the particles ({pts})")
    grp.b4d_pg_vol_view = True
    n_inst, pts2, mesh, data, speeds, _c = evaluated(grp)
    check(n_inst == pts, f"Show in Viewport: one sprite on each particle ({n_inst} of {pts})")
    cells = data.get("b4d_cell", [])
    check(cells and set(int(c) for c in cells) == {0, 1, 2}, f"Random: every picture is used ({sorted(set(int(c) for c in cells))})")
    render("sprites")
    grp.b4d_pg_sprite_order = "LIFE"
    play_to(40)
    n_inst, pts, mesh, data, speeds, _c = evaluated(grp)
    ok = all(int(c) == min(int(l * 3), 2) for c, l in zip(data.get("b4d_cell", []), data.get("b4d_life", [])))
    check(data.get("b4d_cell") and ok, "Over Life: each particle shows the picture for how far through its life it is")

    # Shapes
    grp.b4d_pg_render, grp.b4d_pg_shape = "SHAPES", "STAR"
    play_to(40)
    n_inst, pts, mesh, data, speeds, _c = evaluated(grp)
    check(n_inst > 300 and pts == 0, f"Shapes: a card in place of each particle ({n_inst})")
    render("shapes")

    # Streaks: as long as Length frames of travel
    grp.b4d_pg_render = "STREAKS"
    em.b4d_pe_speed, grp.b4d_pg_size, grp.b4d_pg_length = 1500.0, 40.0, 2.0
    play_to(40)
    n_inst, pts, mesh, data, speeds, _c = evaluated(grp)
    from mathutils import Matrix
    lens = sorted(Matrix(x).to_scale().x for x in data.get("xf", []))
    want = 15.0 * 2.0 / 30.0
    check(n_inst > 300 and lens and abs(lens[len(lens) // 2] - want) < 0.02,
          f"Streaks: each as long as 2 frames of its flight ({lens[len(lens) // 2] if lens else None:.3f} m, want {want:.3f})")
    render("streaks")

    # Blobs: one surface, coloured by the particles
    grp.b4d_pg_render, grp.b4d_pg_size = "BLOBS", 250.0
    em.b4d_pe_speed = 100.0
    play_to(40)
    n_inst, pts, mesh, data, speeds, col = evaluated(grp)
    check(n_inst == 0 and mesh > 1000 and col, f"Blobs: one mesh ({mesh} points) with the particles' colour")
    render("blobs")

    # back to spheres: the looks are gone
    grp.b4d_pg_render = "SOLID"
    play_to(40)
    n_inst, pts, mesh, data, speeds, _c = evaluated(grp)
    check(n_inst == 0 and mesh == 0 and pts > 300, "Solid again: plain particles")
    print("PARTICLE LOOKS", "PASSED" if not FAIL else f"FAILED {len(FAIL)}: {FAIL}", flush=True)


try:
    main()
except Exception:
    import traceback
    traceback.print_exc()
    print("PARTICLE LOOKS CRASHED", flush=True)
sys.stdout.flush()
os._exit(0)
