# UI run for particles_gizmos.py: every particle object made from the create column and drawn as its 3D picture, as
# made and turned 90 degrees on X, Y and Z. Each row of the grid is shot close up; gizmos_cells.json gives where each
# object sits in each shot (particles_gizmos_sheet.py makes one sheet of them). The file is saved for the
# plain-Blender check (particles_gizmos_plain.py opens it without Blenda).
#   BLENDER_USER_CONFIG=<scratch> C4DKIT_NO_SESSION=1 B4D_OUT=<folder> Blender --factory-startup --enable-event-simulate \
#       --window-geometry 100 60 1700 1000 --python tools/tests/particles_gizmos_ui.py
import importlib.util
import json
import math
import os

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["B4D_STEPS"] = ""
spec = importlib.util.spec_from_file_location("try_ui", os.path.join(ROOT, "tools", "try_ui.py"))
ui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ui)
done = ui.PLAN.pop()
W = lambda: bpy.context.window_manager.windows[0]          # noqa: E731

KINDS = ("pt_emitter", "pt_gravity", "pt_wind", "pt_turbulence", "pt_rotation",
         "pt_vortex", "pt_attractor", "pt_fieldforce", "pt_friction", "pt_flock", "pt_followspline", "pt_surfaceflow",
         "pt_colormapper", "pt_datamapper", "pt_spin", "pt_kill", "pt_collide", "pt_spawn", "pt_hitmarks",
         "pt_timecondition", "pt_fieldcondition")
COLS, GAP = 6, 2.4
MADE = []
CELLS = {}


def view3d():
    return next(a for a in W().screen.areas if a.type == "VIEW_3D")


def build():
    for o in list(bpy.data.objects):
        if o.type in ("MESH", "LIGHT", "CAMERA"):
            bpy.data.objects.remove(o)
    for i, k in enumerate(KINDS):
        with bpy.context.temp_override(window=W()):
            bpy.ops.blenda4d.add_kind(kind=k)
        ob = bpy.context.view_layer.objects.active
        ob.parent = None
        ob.location = ((i % COLS) * GAP - GAP * (COLS - 1) / 2, -(i // COLS) * GAP * 1.3, 0.0)
        MADE.append(ob.name)
        if k == "pt_emitter":
            ob.b4d_pe_spread = math.radians(30)
            ob.b4d_pe_size = (80, 80, 80)
        if k == "pt_kill":
            ob.b4d_pk_area = "SPHERE"
            ob.b4d_pk_radius = 60.0
        if k == "pt_spin":
            ob.b4d_ps_axis = "CUSTOM"
    for o in bpy.data.objects:                                   # the group the emitters made: out of the way
        if o.get("b4d_type") == "pt_group":
            o.hide_set(True)
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    print("B4D MADE", [(n, bpy.data.objects[n].empty_display_type) for n in MADE], flush=True)


def look(row, half=0):
    from mathutils import Euler, Vector
    a = view3d()
    r3 = a.spaces.active.region_3d
    r3.view_perspective = "ORTHO"
    r3.view_rotation = Euler((math.radians(64), 0, math.radians(22))).to_quaternion()
    r3.view_location = Vector(((half - 0.5) * GAP * 3, -row * GAP * 1.3, 0.3))
    r3.view_distance = 5.6
    a.spaces.active.overlay.show_floor = True
    a.tag_redraw()


def turn(axis):
    for n in MADE:
        o = bpy.data.objects[n]
        o.rotation_euler = (0, 0, 0)
        if axis:
            o.rotation_euler["XYZ".index(axis)] = math.radians(90)
    view3d().tag_redraw()


def record(row, name, half=0):
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    a = view3d()
    rg = next(r for r in a.regions if r.type == "WINDOW")
    r3 = a.spaces.active.region_3d
    H = W().height
    for n in MADE[row * COLS + half * 3:row * COLS + half * 3 + 3]:
        p = location_3d_to_region_2d(rg, r3, bpy.data.objects[n].matrix_world.translation)
        CELLS.setdefault(n, {})[name] = (f"row{row}{'ab'[half]}_{name}", rg.x + p.x, H - (rg.y + p.y))
    ui.shot(f"row{row}{'ab'[half]}_{name}")


def save():
    with open(os.path.join(ui.OUT, "gizmos_cells.json"), "w") as f:
        json.dump({"order": MADE, "cells": CELLS, "px_per_m": view_scale()}, f)
    path = os.path.join(ui.OUT, "gizmos.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    print("B4D SAVED", path, "dirty after:", bpy.data.is_dirty,
          [(n, bpy.data.objects[n].empty_display_type, bpy.data.objects[n].empty_display_size) for n in MADE[:4] if n in bpy.data.objects], flush=True)


def view_scale():
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    from mathutils import Vector
    a = view3d()
    rg = next(r for r in a.regions if r.type == "WINDOW")
    r3 = a.spaces.active.region_3d
    p0, p1 = location_3d_to_region_2d(rg, r3, Vector((0, 0, 0))), location_3d_to_region_2d(rg, r3, Vector((1, 0, 0)))
    return (p1 - p0).length


N = lambda k=2: [lambda: None] * k                      # noqa: E731
steps = [build, *N(3)]
for axis, name in ((None, "rest"), ("X", "rot_x"), ("Y", "rot_y"), ("Z", "rot_z")):
    steps += [lambda axis=axis: turn(axis)]
    for row in range(4):
        for half in (0, 1):
            steps += [lambda row=row, half=half: look(row, half), *N(1),
                      lambda row=row, name=name, half=half: record(row, name, half)]
def switch_off_and_delete():
    """The red X on Wind: it stops acting, stays in view (grey) and can still be picked and deleted."""
    from blenda4d import particles, roles
    wind = bpy.data.objects["Wind"]
    group = next(o for o in bpy.data.objects if o.get("b4d_type") == "pt_group")
    wind.b4d_enabled = False
    bpy.context.view_layer.update()
    acting = [o.name for _k, o in particles.stages_of(group, bpy.context.scene)]
    print("B4D OFF", "acting:", "Wind" in acting, "hidden:", wind.hide_viewport, "visible:", wind.visible_get(), flush=True)
    ui.select("Wind")
    print("B4D OFF selectable:", wind.select_get(), flush=True)


def delete_wind():
    from blenda4d import roles
    om = next(a for a in W().screen.areas if roles.role(a) == "OBJECTS")
    with bpy.context.temp_override(window=W(), area=om, region=next(r for r in om.regions if r.type == "WINDOW")):
        r = bpy.ops.blenda4d.om_delete()
    print("B4D DELETE", r, "Wind still there:", "Wind" in bpy.data.objects, flush=True)


steps += [lambda: turn(None), lambda: look(0), switch_off_and_delete, lambda: ui.select("Basic Emitter"), *N(2),
          lambda: ui.shot("wind_switched_off"), lambda: ui.select("Wind"), delete_wind, *N(2), lambda: ui.shot("wind_deleted"),
          lambda: ui.select("Vortex"), lambda: look(0), *N(2), lambda: ui.shot("selected_vortex"),
          lambda: setattr(view3d().spaces.active.region_3d, "view_distance", 5.6), save]
ui.PLAN += steps + [done, lambda: bpy.ops.wm.quit_blender()]
