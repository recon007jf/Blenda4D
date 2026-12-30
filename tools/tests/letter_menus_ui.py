# UI check of the Modeling menu: real key presses (simulated events) in the viewport, M and then a letter.
#   BLENDER_USER_CONFIG=<scratch> BLENDER_USER_SCRIPTS=<scratch> \
#     Blender --factory-startup --enable-event-simulate --window-geometry 100 60 1700 1000 --python tools/tests/letter_menus_ui.py
# B4D_LOOK=OBJECT looks at the menu with a whole object. B4D_HOLD=<seconds> keeps the menu open that long at the end, to look at it (Blender's own screenshots leave menus out).
import os
import sys

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import blenda4d  # noqa: E402
from blenda4d import letter_menus  # noqa: E402

HOLD = float(os.environ.get("B4D_HOLD", "0"))
FAIL, STEPS = [], []
blenda4d.register()


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        FAIL.append(what)


def view():
    w = bpy.context.window_manager.windows[0]
    return w, max((a for a in w.screen.areas if a.type == "VIEW_3D"), key=lambda a: a.width * a.height)


def press(*keys):
    w, a = view()
    x, y = a.x + a.width // 2, a.y + a.height // 2
    w.event_simulate(type="MOUSEMOVE", value="NOTHING", x=x, y=y)
    for k in keys:
        w.event_simulate(type=k, value="PRESS", x=x, y=y)
        w.event_simulate(type=k, value="RELEASE", x=x, y=y)


def tool():
    return bpy.context.workspace.tools.from_space_view3d_mode("EDIT_MESH", create=False).idname


def me():
    ob = bpy.context.edit_object
    ob.update_from_editmode()
    return ob.data


def start():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    bpy.ops.mesh.primitive_cube_add(size=2)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_mode(type="FACE")
    bpy.ops.mesh.select_all(action="SELECT")


def reset():
    w, a = view()
    with bpy.context.temp_override(window=w, area=a, region=next(r for r in a.regions if r.type == "WINDOW")):
        res = bpy.ops.wm.tool_set_by_id(name="builtin.select_box")
    if res != {"FINISHED"} or tool() != "builtin.select_box":
        check(False, f"back to the selection tool ({res}, {tool()})")




def whole():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    bpy.ops.mesh.primitive_cube_add(size=2)


def whole_check():
    check(bpy.context.mode == "EDIT_MESH" and tool() == "builtin.bevel", f"a whole object, M S -> its polygons with Bevel ({bpy.context.mode}, {tool()})")
    bpy.ops.object.mode_set(mode="OBJECT")


def dim_check():
    check(bpy.context.mode == "OBJECT" and len(bpy.context.object.data.vertices) == 8, "a whole object, M Q (dimmed) changes nothing")
    press("ESC")


STEPS += [whole, lambda: press("M", "S"), whole_check, lambda: press("M", "Q"), dim_check]
STEPS.append(start)
TOOLS = [it[0] for it in letter_menus.MODELING if it and len(it) == 2 and (it[1] == "SLIDE" or it[1].startswith("builtin."))]
for key in TOOLS:
    def check_tool(key=key):
        it = next(i for i in letter_menus.MODELING if i and i[0] == key)
        want = letter_menus.entry(bpy.context, it)[1]
        check(tool() == want, f"M {key} -> {want} ({tool()})")
    STEPS += [reset, lambda key=key: press("M", key), check_tool]              # typed at once, as fast hands do


def slow_check():
    check(tool() == "builtin.bevel", f"M, a pause, S -> Bevel ({tool()})")


STEPS += [reset, lambda: press("M"), lambda: press("S"), slow_check]


def esc_check():
    check(tool() == "builtin.select_box", f"M, Esc changes nothing ({tool()})")


STEPS += [reset, lambda: press("M"), lambda: press("ESC"), esc_check]
STEPS += [lambda: press("M", "I"), lambda: check(bpy.context.tool_settings.use_proportional_edit, "M I -> Soft Selection on"),
          lambda: press("M", "I"), lambda: check(not bpy.context.tool_settings.use_proportional_edit, "M I again -> off")]
STEPS += [lambda: press("M", "Q"), lambda: check(len(me().vertices) == 1, f"M Q welds the cube to one point ({len(me().vertices)})"),
          lambda: bpy.ops.ed.undo(), lambda: check(len(me().vertices) == 8, f"one undo brings it back ({len(me().vertices)})")]


def look():
    bpy.ops.object.mode_set(mode=os.environ.get("B4D_LOOK", "EDIT"))
    press("M")


if HOLD:
    STEPS += [look, lambda: print("B4D LOOK", flush=True)]


def done():
    print("LETTER MENUS UI", "PASSED" if not FAIL else f"FAILED {len(FAIL)} {FAIL}", flush=True)
    bpy.ops.wm.quit_blender()


def tick(i=[0]):
    if i[0] >= len(STEPS):
        done()
        return None
    try:
        with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
            STEPS[i[0]]()
    except Exception as ex:
        check(False, f"step {i[0]}: {ex!r}")
    i[0] += 1
    return HOLD if HOLD and i[0] == len(STEPS) else 0.25


bpy.app.timers.register(tick, first_interval=4.0)
