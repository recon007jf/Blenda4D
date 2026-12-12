# Issue #80: a Target / Look at Camera tag, clicked in the Object Manager, then Delete / Backspace removes the tag
# and keeps its object. Real clicks and key presses through event_simulate.
#   BLENDER_USER_CONFIG=<scratch> C4DKIT_NO_SESSION=1 B4D_OUT=<folder> Blender --factory-startup --enable-event-simulate \
#       --window-geometry 100 60 1700 1000 --python tools/tests/tag_delete_ui.py
import importlib.util
import os
import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["B4D_STEPS"] = ""
spec = importlib.util.spec_from_file_location("try_ui", os.path.join(ROOT, "tools", "try_ui.py"))
ui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ui)
done = ui.PLAN.pop()
W = lambda: bpy.context.window_manager.windows[0]          # noqa: E731
FAIL = []
at = {"xy": (0, 0)}


def check(c, what):
    print(("B4D ok   " if c else "B4D FAIL ") + what, flush=True)
    if not c:
        FAIL.append(what)


def redraw():
    for a in W().screen.areas:
        a.tag_redraw()


def tag(name, key):
    ui.select(name)
    with bpy.context.temp_override(window=W()):
        bpy.ops.blenda4d.om_tag(key=key)
    from blenda4d import om_menu
    check(om_menu.has(bpy.data.objects[name], key), f"{name} has the {key} tag")
    redraw()


def deselect_all():
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    bpy.context.window_manager.b4d_am_subject = ""
    redraw()


def click_tag(name, key):
    from blenda4d import managers
    ob = bpy.data.objects[name]
    k = [t[2] for t in managers._tags(ob)].index(key)
    r = ui.om_region()
    area = next(a for a in W().screen.areas if r in a.regions[:])
    with bpy.context.temp_override(window=W(), area=area, region=r):
        x0, x1 = managers.tag_cell(bpy.context, r, managers.visible_rows(bpy.context), ob, k)
    at["xy"] = (r.x + int((x0 + x1) / 2), ui.row_y(ui.row_index(name)))
    ui.ev("MOUSEMOVE", "NOTHING", *at["xy"])


def state(label):
    s = bpy.context.window_manager.b4d_am_subject
    sel = [o.name for o in bpy.context.view_layer.objects if o.select_get()]
    print(f"B4D STATE {label}: subject={s!r} selected={sel}", flush=True)


def key(k):
    ui.ev("MOUSEMOVE", "NOTHING", *at["xy"])
    ui.ev(k, "PRESS", *at["xy"])
    ui.ev(k, "RELEASE", *at["xy"])


def after(name, k, label):
    from blenda4d import om_menu
    ob = bpy.data.objects.get(name)
    check(ob is not None, f"{label}: {name} still exists")
    check(ob is not None and not om_menu.has(ob, k), f"{label}: the {k} tag is gone")


N = lambda n=3: [lambda: None] * n                         # noqa: E731


def case(name, k, press, label, pre):
    return [pre, *N(3), lambda: click_tag(name, k), *N(1), lambda: ui.ev("LEFTMOUSE", "PRESS", *at["xy"]), *N(1),
            lambda: ui.ev("LEFTMOUSE", "RELEASE", *at["xy"]), *N(3), lambda: state(label + " after click"),
            lambda: ui.shot(label + "_1_clicked"), lambda: key(press), *N(3), lambda: after(name, k, label),
            lambda: state(label + " after key"), lambda: ui.shot(label + "_2_after_key")]


def finish():
    print("B4D RESULT", "all passed" if not FAIL else f"{len(FAIL)} failed: {FAIL}", flush=True)


steps = [*N(4), lambda: tag("Cube", "TARGET"), lambda: tag("Cube", "LOOK_CAMERA"), lambda: tag("Sphere", "TARGET"),
         *N(3), lambda: ui.shot("0_tags_added")]
steps += case("Cube", "TARGET", "DEL", "A_cube_selected_del", lambda: ui.select("Cube"))
steps += case("Cube", "LOOK_CAMERA", "BACK_SPACE", "B_nothing_selected_backspace", deselect_all)
steps += case("Sphere", "TARGET", "DEL", "C_other_selected_del", lambda: ui.select("Cube"))
steps += [finish, done, lambda: bpy.ops.wm.quit_blender()]
ui.PLAN += steps
