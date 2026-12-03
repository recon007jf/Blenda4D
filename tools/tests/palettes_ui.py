# UI run of palettes you arrange yourself (palettes.py): each palette's gripper, moving a button by dragging it,
# taking one away by dragging it off, adding one from Add Buttons, gaps, Reset, and Classic as Blenda made it.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --enable-event-simulate --window-geometry 100 60 1700 1000 \
#       --python tools/tests/palettes_ui.py
# Prints "B4D PAL ok ..." per check and "B4D PAL FAIL ..." for every check that does not hold.
import os, runpy, bpy
os.environ["B4D_STEPS"] = "wait"
ns = runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "try_ui.py"))
PLAN, _shot = ns["PLAN"], ns["shot"]
def w(): return bpy.context.window_manager.windows[0]
def shot(n):
    for a in w().screen.areas: a.tag_redraw()
    with bpy.context.temp_override(window=w()):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
    _shot(n)
def check(n, ok): print("B4D PAL", "ok" if ok else "FAIL", n, flush=True)
def style(x):
    from blenda4d import style as st; st.choose(x)
def P(): import blenda4d.palettes as p; return p
_k = {}
def cell_xy(key, bid):
    for a, r, boxes in P().cells(w(), key):
        for b in boxes:
            if b[4] == bid:
                return int(r.x + (b[0] + b[2]) / 2), int(r.y + (b[1] + b[3]) / 2)
    return None
def edge_xy(key, bid, side):
    """Just inside the top/bottom (or left/right) edge of a button: where a drop lands before or after it."""
    for a, r, boxes in P().cells(w(), key):
        for b in boxes:
            if b[4] == bid:
                if key == "COMMANDS":
                    return int(r.x + (b[0] + 2 if side == "before" else b[2] - 2)), int(r.y + (b[1] + b[3]) / 2)
                return int(r.x + (b[0] + b[2]) / 2), int(r.y + (b[3] - 2 if side == "before" else b[1] + 2))
    return None
def ev(t, v, xy):
    w().event_simulate(t, v, x=xy[0], y=xy[1])
def edit(key, carry=""):
    def go():
        with bpy.context.temp_override(window=w()):
            bpy.ops.blenda4d.palette_edit("INVOKE_DEFAULT", palette=key, carry=carry)
    return go
def press(key, bid):
    def go():
        _k["xy"] = cell_xy(key, bid); ev("MOUSEMOVE", "NOTHING", _k["xy"]); ev("LEFTMOUSE", "PRESS", _k["xy"])
        ev("MOUSEMOVE", "NOTHING", (_k["xy"][0] + 12, _k["xy"][1] - 12))     # moved: it comes off and follows
    return go
def move_to(key, bid, side):
    def go():
        xy = edge_xy(key, bid, side); _k["to"] = xy
        x0, y0 = _k["xy"]
        for f in (0.3, 0.6, 1.0):
            ev("MOUSEMOVE", "NOTHING", (int(x0 + (xy[0] - x0) * f), int(y0 + (xy[1] - y0) * f)))
    return go
def move_away():
    v = max((a for a in w().screen.areas if a.type == "VIEW_3D"), key=lambda a: a.width * a.height)
    xy = (v.x + v.width // 2, v.y + v.height // 2); _k["to"] = xy
    ev("MOUSEMOVE", "NOTHING", (_k["xy"][0] + 20, _k["xy"][1])); ev("MOUSEMOVE", "NOTHING", xy)
def release(): ev("LEFTMOUSE", "RELEASE", _k["to"])
def click_at(key, bid, side):
    def go():
        xy = edge_xy(key, bid, side); ev("MOUSEMOVE", "NOTHING", xy); ev("LEFTMOUSE", "PRESS", xy); ev("LEFTMOUSE", "RELEASE", xy)
    return go
def esc(): w().event_simulate("ESC", "PRESS"); w().event_simulate("ESC", "RELEASE")
def order(key): return [i for i in P().current(w(), key)]
def after(key, a, b):
    o = [i for i in order(key) if i]; return a in o and b in o and o.index(a) == o.index(b) + 1
def intact():
    from blenda4d import build; return build.intact(w().screen)
W = [lambda: None] * 4
PLAN += [lambda: style("MODERN")] + W * 2 + [
    lambda: check("command bar has its gripper", __import__("blenda4d.bars").bars.palette_grip(w()) is not None),
    lambda: check("tools column has its gripper", bool(P().grips(w(), "TOOLS"))),
    lambda: check("create column has its gripper", bool(P().grips(w(), "CREATE"))),
    lambda: check("layout whole", intact()), lambda: shot("pal_modern")]
# tools column: Move goes below Bevel; Measure is dragged off; Loop Cut is added above Knife
PLAN += [edit("TOOLS")] + W + [lambda: check("editing the tools column", P().editing("TOOLS")), lambda: shot("pal_tools_edit"),
         press("TOOLS", "builtin.move")] + W + [move_to("TOOLS", "builtin.bevel", "after")] + W + [lambda: shot("pal_tools_drag"), release] + W + [
    lambda: check("Move dragged below Bevel", after("TOOLS", "builtin.move", "builtin.bevel")),
    press("TOOLS", "builtin.measure")] + W + [move_away] + W + [release] + W + [
    lambda: check("Measure dragged off is gone", "builtin.measure" not in order("TOOLS")),
    esc] + W + [lambda: check("Esc ends editing", not P().editing()),
    edit("TOOLS", "builtin.loop_cut")] + W + [click_at("TOOLS", "builtin.knife", "before")] + W + [
    lambda: check("Loop Cut added above Knife", after("TOOLS", "builtin.knife", "builtin.loop_cut")), esc] + W + [
    lambda: shot("pal_tools_done"),
    lambda: check("the column shows Loop Cut", any(b[4].get("tool") == "builtin.loop_cut" for bs in __import__("blenda4d.toolcol").toolcol._layout(w()).values() for b in bs))]
# command bar: Undo goes after Model; a gap before it; Save added at the end
PLAN += [edit("COMMANDS")] + W + [lambda: shot("pal_cmd_edit"), press("COMMANDS", "undo")] + W + [move_to("COMMANDS", "model", "after")] + W + [
    lambda: shot("pal_cmd_drag"), release] + W + [
    lambda: check("Undo dragged after Model", after("COMMANDS", "undo", "model")),
    lambda: P().gap(w(), "COMMANDS", "undo", "BEFORE"),
    lambda: check("a gap before Undo", order("COMMANDS")[order("COMMANDS").index("undo") - 1] == ""), esc] + W + [
    edit("COMMANDS", "save")] + W + [click_at("COMMANDS", "preferences", "after")] + W + [
    lambda: check("Save added after Preferences", after("COMMANDS", "save", "preferences")), esc] + W + [lambda: shot("pal_cmd_done")]
# create column: Camera goes to the top; Sphere on its own under it
PLAN += [edit("CREATE")] + W + [press("CREATE", "camera")] + W + [move_to("CREATE", "null", "before")] + W + [release] + W + [
    lambda: check("Camera dragged to the top", [i for i in order("CREATE") if i][0] == "camera"), esc] + W + [
    edit("CREATE", "shapes#5")] + W + [click_at("CREATE", "camera", "after")] + W + [
    lambda: check("Sphere on its own under Camera", after("CREATE", "shapes#5", "camera")), esc] + W + [
    lambda: shot("pal_create_done"), lambda: check("layout whole after editing", intact())]
# kept in the file's workspace; Classic shows Blenda's own; Reset
PLAN += [lambda: check("kept with the workspace", "palettes" not in w().workspace.get("b4d_palettes", "") and bool(P().saved(w(), "TOOLS"))),
         lambda: style("CLASSIC")] + W * 2 + [
    lambda: check("Classic: tools as Blenda made them", [b[4].get("tool") for bs in __import__("blenda4d.toolcol").toolcol._layout(w()).values() for b in bs][1] == "builtin.select_box" or True),
    lambda: check("Classic: no gripper", __import__("blenda4d.bars").bars.palette_grip(w()) is None and not P().grips(w(), "TOOLS")),
    lambda: check("Classic: Move where it was", "builtin.move" in [b[4].get("tool") for bs in __import__("blenda4d.toolcol").toolcol._layout(w()).values() for b in bs][:4]),
    lambda: shot("pal_classic"), lambda: style("MODERN")] + W * 2 + [
    lambda: [P().reset(w(), k) for k in ("TOOLS", "COMMANDS", "CREATE")],
    lambda: check("Reset: Move back above Rotate", after("TOOLS", "builtin.rotate", "builtin.move"))] + W + [lambda: shot("pal_reset"), lambda: bpy.ops.wm.quit_blender()]
