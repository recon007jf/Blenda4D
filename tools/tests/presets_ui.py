# UI run of the particle presets: the sample scene from tools/try_ui.py, the Asset Browser's Presets tab opened on its
# Particles folder, Tracer Fire dragged from its picture onto the Cube in the viewport (it comes in attached to the
# Cube), then the effect's page in the Attribute Manager; Rocket Smoke Trail dragged onto the Floor plane.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> C4DKIT_NO_SESSION=1 Blender --factory-startup \
#       --enable-event-simulate --window-geometry 100 60 1700 1000 --python tools/tests/presets_ui.py
import os
import runpy

import bpy

os.environ["B4D_STEPS"] = "wait"
HERE = os.path.dirname(os.path.abspath(__file__))
ns = runpy.run_path(os.path.join(HERE, "..", "try_ui.py"))
PLAN, shot, toggle, ev = ns["PLAN"], ns["shot"], ns["toggle"], ns["ev"]
FAIL = []


def check(cond, what):
    print("B4D " + ("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


def area():
    from blenda4d import roles
    return roles.areas(bpy.context.window_manager.windows[0].screen, "ASSETS")[0]


def region():
    return next(r for r in area().regions if r.type == "WINDOW")


def redraw():
    for a in bpy.context.window_manager.windows[0].screen.areas:
        a.tag_redraw()


def open_presets():
    from blenda4d import assets, particles_presets as presets
    bpy.context.window_manager.b4d_ab_tab = "PRESETS"
    assets._st.update(folder=presets.FOLDER, home=False)
    redraw()


def tile_xy(i):
    from blenda4d import assets
    g = assets._st["geom"]
    r = region()
    u = assets._unit()
    left = r.width * assets.SPLIT
    colw = (r.width - left) / g["cols"]
    row, col = divmod(i, g["cols"])
    vx = left + colw * (col + 0.5)
    vy = -((assets.TOP_UNITS + assets.HEAD_UNITS) * u + row * (g["scale"] + 1 + assets.GAP_UNITS) * u + g["scale"] * u / 2)
    x, y = r.view2d.view_to_region(vx, vy, clip=False)
    return r.x + int(x), r.y + int(y)


def where_on_screen(ob):
    """Window position of an object's top middle (a point on its surface, seen from the viewport)."""
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    from mathutils import Vector
    vp = next(a for a in bpy.context.window_manager.windows[0].screen.areas if a.type == "VIEW_3D")
    r = next(r for r in vp.regions if r.type == "WINDOW")
    top = max((ob.matrix_world @ Vector(c)).z for c in ob.bound_box)
    p = location_3d_to_region_2d(r, vp.spaces.active.region_3d, Vector((*ob.matrix_world.translation.xy, top)))
    return r.x + int(p.x), r.y + int(p.y)


state = {}


def drag_start(name):
    from blenda4d import assets
    g = assets._st["geom"]
    keys = [k.split("|")[-1] for k in g["keys"]]
    print("B4D TILES", keys, flush=True)
    i = keys.index(name)
    state["before"] = set(bpy.data.objects)
    state["name"] = name
    x, y = tile_xy(i)
    state["xy"] = (x, y)
    ev("MOUSEMOVE", "NOTHING", x, y)
    ev("LEFTMOUSE", "PRESS", x, y)


def drag_move(k, to):
    x, y = state["xy"]
    tx, ty = to() if callable(to) else to
    state["to"] = (tx, ty)
    ev("MOUSEMOVE", "NOTHING", x + (tx - x) * k // 6, y + (ty - y) * k // 6)


def drag_end():
    ev("LEFTMOUSE", "RELEASE", *state["to"])


def floor_point():
    vp = next(a for a in bpy.context.window_manager.windows[0].screen.areas if a.type == "VIEW_3D")
    return vp.x + int(vp.width * 0.25), vp.y + int(vp.height * 0.3)


def report_tracer():
    from blenda4d import kinds, particles_presets as presets
    new = set(bpy.data.objects) - state["before"]
    root = next((o for o in new if o.get("b4d_type") == presets.KIND), None)
    check(root is not None and root.name == "Tracer Fire", "dragged in: one Tracer Fire effect")
    if root is None:
        return
    check(root.b4d_fx_attach == bpy.data.objects.get("Cube"), "dropped on the Cube: attached to it")
    check(bpy.context.view_layer.objects.active == root, "the effect is the selected object")
    check(kinds.kind_of(root) == presets.KIND, "its kind has a page")
    print("B4D NEW", sorted(o.name for o in new), flush=True)


def report_smoke():
    from blenda4d import particles_presets as presets
    new = set(bpy.data.objects) - state["before"]
    root = next((o for o in new if o.get("b4d_type") == presets.KIND), None)
    check(root is not None and root.name == "Rocket Smoke Trail", "dragged in: one Rocket Smoke Trail effect")
    if root is not None:
        check(root.b4d_fx_attach == bpy.data.objects.get("Floor"), "dropped on the Floor plane: attached to what it landed on")


def am_page():
    bpy.context.window_manager.b4d_am_tab = "EFFECT"
    redraw()


def done():
    print("B4D " + ("FAILED: " + "; ".join(FAIL) if FAIL else "PRESETS UI PASSED"), flush=True)


W = [lambda: None] * 5
last = PLAN.pop()
PLAN += [lambda: toggle("ASSETS")] + W + [open_presets] + W + [lambda: shot("pr_tab")]
PLAN += [lambda: drag_start("Tracer Fire")] + [lambda k=k: drag_move(k, lambda: where_on_screen(bpy.data.objects["Cube"]))
                                                  for k in range(1, 7)]
PLAN += [lambda: shot("pr_drag_mid"), drag_end, lambda: None, report_tracer, am_page] + W + [lambda: shot("pr_page")]
PLAN += [open_presets] + W + [lambda: drag_start("Rocket Smoke Trail")] + [lambda k=k: drag_move(k, floor_point) for k in range(1, 7)]
PLAN += [drag_end, lambda: None, report_smoke, am_page] + W + [lambda: shot("pr_smoke_page"), done]
PLAN += [last]
