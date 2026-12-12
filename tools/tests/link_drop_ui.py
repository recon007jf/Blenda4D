# UI run of dragging an object from the Object Manager into an object field of the Attribute Manager (link_drop.py):
# a spline dragged onto a Spline Emitter's Spline field fills it; a mesh is refused by that field; let go on a field
# that is not an object field changes nothing; the clipboard is kept.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> C4DKIT_NO_SESSION=1 \
#     Blender --factory-startup --enable-event-simulate --window-geometry 100 60 1700 1000 --python tools/tests/link_drop_ui.py
# Prints "B4D LD ok ..." per check, "B4D LD FAIL ..." for a check that does not hold, and "LINK DROP PASSED/FAILED".
import os
import sys
import traceback

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import blenda4d  # noqa: E402

blenda4d.register()
from blenda4d import link_drop, managers as M, particles as P, roles, switch  # noqa: E402

OUT = os.environ.get("B4D_OUT", "/tmp")
fails = []


def check(name, ok):
    print("B4D LD", "ok" if ok else "FAIL", name, flush=True)
    if not ok:
        fails.append(name)


def w():
    return bpy.context.window_manager.windows[0]


def area(role):
    a = next(a for a in w().screen.areas if roles.role(a) == role)
    return a, next(r for r in a.regions if r.type == "WINDOW")


def row_xy(name):
    """Window coordinates of the middle of an Object Manager row's name."""
    a, r = area("OBJECTS")
    with bpy.context.temp_override(window=w(), area=a, region=r):
        rows = M.visible_rows(bpy.context)
        i = next(i for i, (o, _d) in enumerate(rows) if o.name == name)
        b, t = M._row_y(r, i)
        x = M._name_x(bpy.context, r, rows[i][1])[1]
    return int(r.x + x + 12), int(r.y + (b + t) / 2)


def shot(n):
    with bpy.context.temp_override(window=w()):
        bpy.ops.screen.screenshot(filepath=os.path.join(OUT, f"link_drop_{n}.png"))


def gen():
    """The steps, as a generator: each yield waits that many seconds."""
    switch.set_mode(True)
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    cu = bpy.data.curves.new("Spline", "CURVE"); cu.splines.new("POLY").points.add(3)
    sp = bpy.data.objects.new("Spline", cu); bpy.context.scene.collection.objects.link(sp)
    me = bpy.data.objects.new("Box", bpy.data.meshes.new("Box")); bpy.context.scene.collection.objects.link(me)
    with bpy.context.temp_override(window=w()):
        em = P.create(bpy.context, P.SPLINE_EMITTER)
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    em.select_set(True); bpy.context.view_layer.objects.active = em
    yield 0.5
    bpy.context.window_manager.b4d_am_tab = "EMISSION"
    for a in w().screen.areas:
        a.tag_redraw()
    yield 0.8
    a, r = area("ATTRIBUTES")
    fx = r.x + int(r.width * 0.7)
    found = {}
    for y in range(r.y + r.height - 20, r.y + 20, -4):              # where the fields are, by hovering them
        w().event_simulate("MOUSEMOVE", "NOTHING", x=fx, y=y)
        yield 0.06
        p = link_drop._hovered_path(w(), a)
        if p:
            found.setdefault(p.rpartition(".")[2], y)
    print("FIELDS", found, flush=True)
    check("the Spline field is found by hovering it", "b4d_pe_spline" in found)
    number = next((k for k in found if k == "b4d_pe_thick" or k.startswith("b4d_fill_")), None)   # numbers are drawn
    check("a setting that is not an object field is found too", number is not None)        # with sliders (sliders.py)
    if "b4d_pe_spline" not in found:
        return

    def drag(name, y, mods=False):
        x0, y0 = row_xy(name)
        w().event_simulate("MOUSEMOVE", "NOTHING", x=x0, y=y0)
        w().event_simulate("LEFTMOUSE", "PRESS", x=x0, y=y0)
        for k in range(1, 16):
            w().event_simulate("MOUSEMOVE", "NOTHING", x=int(x0 + (fx - x0) * k / 15), y=int(y0 + (y - y0) * k / 15))
        w().event_simulate("LEFTMOUSE", "RELEASE", x=fx, y=y)

    bpy.context.window_manager.clipboard = "keep me"
    # a mesh onto the Spline field: refused (the field takes splines only)
    drag("Box", found["b4d_pe_spline"])
    yield 1.0
    check("a mesh is refused by the Spline field", em.b4d_pe_spline is None)
    check("nothing moved in the hierarchy", me.parent is None and sp.parent is None)
    # the spline onto Thickness: nothing changes
    drag("Spline", found[number])
    yield 1.0
    check("let go on a number field: nothing changes", em.b4d_pe_spline is None and sp.parent is None)
    # the spline onto the Spline field: it is filled
    drag("Spline", found["b4d_pe_spline"])
    yield 1.0
    shot("filled")
    check("the spline dragged onto the Spline field fills it", em.b4d_pe_spline == sp)
    check("the spline stays where it was in the Object Manager", sp.parent is None)
    check("the clipboard is kept", bpy.context.window_manager.clipboard == "keep me")
    check("the emitter is still the one shown", bpy.context.view_layer.objects.active == em)
    with bpy.context.temp_override(window=w()):
        bpy.ops.ed.undo()
    yield 0.5
    em = bpy.data.objects["Spline Emitter"]
    check("undo takes the field back to empty", em.b4d_pe_spline is None)


steps = gen()


def tick():
    try:
        return next(steps)
    except StopIteration:
        print("LINK DROP", "FAILED " + str(fails) if fails else "PASSED", flush=True)
    except Exception:
        traceback.print_exc()
        print("LINK DROP FAILED (error)", flush=True)
    bpy.ops.wm.quit_blender()
    return None


bpy.app.timers.register(tick, first_interval=4)
