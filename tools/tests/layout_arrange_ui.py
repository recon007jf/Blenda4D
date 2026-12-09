# UI run of saved layouts keeping everything (layouts.py): palettes, dock sides, tab groups and fixed sizes are saved
# with a layout, each layout tab comes back as you left it, and a saved layout brings its own back in another file.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --enable-event-simulate --window-geometry 100 60 1700 1000 \
#       --python tools/tests/layout_arrange_ui.py
# Prints "B4D LA ok ..." per check and "B4D LA FAIL ..." for every check that does not hold.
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
def check(n, ok): print("B4D LA", "ok" if ok else "FAIL", n, flush=True)
def style(x):
    from blenda4d import style as st; st.choose(x)
def go(name):
    def f():
        from blenda4d import build
        build.run_steps(build.switch_steps(w(), name))
    return f
def P(): import blenda4d.palettes as p; return p
def tools(): return [i for i in P().current(w(), "TOOLS") if i]
def mm_left():
    from blenda4d import roles
    mm, v = roles.areas(w().screen, "MATERIALS"), [a for a in w().screen.areas if a.type == "VIEW_3D"]
    return bool(mm and v) and mm[0].x < min(a.x for a in v)
def arrange():
    from blenda4d import dock, tabs, grip
    order = tools(); order.remove("builtin.move"); order.insert(order.index("builtin.bevel") + 1, "builtin.move")
    P().store(w(), "TOOLS", order)
    tabs.add(w(), "ATTRIBUTES", "RENDER")
    with bpy.context.temp_override(window=w()):
        grip._set(bpy.context, "w:OBJECTS", 0)
def open_mm():
    from blenda4d import roles
    if not roles.areas(w().screen, "MATERIALS"):
        with bpy.context.temp_override(window=w(), screen=w().screen):
            bpy.ops.blenda4d.toggle_column(name="MATERIALS")
def dock_left():
    from blenda4d import dock; dock.move(w(), "MATERIALS", "LEFT")
def dock_right():
    from blenda4d import dock; dock.move(w(), "MATERIALS", "RIGHT")
def save():
    with bpy.context.temp_override(window=w(), screen=w().screen):
        bpy.ops.blenda4d.layout_save(name="Mine")
def mine_ok(tag):
    from blenda4d import dock, tabs, grip
    check(tag + ": Move under Bevel", tools().index("builtin.move") == tools().index("builtin.bevel") + 1)
    check(tag + ": Material Manager docked left", dock.side(w(), "MATERIALS") == "LEFT" and mm_left())
    check(tag + ": Render Settings a tab of the Attribute Manager", tabs.host_of(w(), "RENDER") == "ATTRIBUTES")
    check(tag + ": Object Manager width not fixed", not grip.width_fixed(w().screen, "OBJECTS"))
def intact():
    from blenda4d import build; return build.intact(w().screen)
W = [lambda: None] * 5
PLAN += [lambda: style("MODERN")] + W + [open_mm] + W * 2 + [dock_left] + W * 3 + [arrange] + W + [save] + W + [
    lambda: check("saved with its arrangement", set(__import__("blenda4d.layouts").layouts.load()["Mine"].get("arrangement", {})) >=
                  {"b4d_palettes", "b4d_side", "b4d_tabs", "b4d_fixed"}),
    lambda: mine_ok("saved"), lambda: shot("la_mine")]
PLAN += [go("Modeling")] + W * 4 + [lambda: P().reset(w(), "TOOLS"), lambda: __import__("blenda4d.tabs").tabs.remove(w(), "RENDER")] + W + [
    open_mm] + W * 2 + [dock_right] + W * 3 + [lambda: check("Modeling: changed its own", "builtin.move" in tools()[:4]), lambda: shot("la_modeling")]
PLAN += [go("Mine")] + W * 5 + [lambda: mine_ok("back to Mine"), lambda: check("back to Mine: whole", intact()), lambda: shot("la_mine_back")]
PLAN += [go("Modeling")] + W * 5 + [lambda: check("Modeling as left: Move near the top", "builtin.move" in tools()[:4]),
    lambda: check("Modeling as left: Material Manager not left", not mm_left()), lambda: check("Modeling: whole", intact())]
# another file: no memory of how layouts were left, the saved layout brings its own arrangement
PLAN += [lambda: w().workspace.pop("b4d_arrangements", None), go("Mine")] + W * 5 + [lambda: mine_ok("saved layout, fresh"),
    lambda: check("saved layout, fresh: whole", intact()), lambda: shot("la_mine_fresh"), lambda: bpy.ops.wm.quit_blender()]
