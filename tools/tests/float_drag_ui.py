# UI run of floating by dragging (grip.py), Modern. Joseph: "Grab it and drag it out into open space. Don't allow it to
# connect near another edge ... Let it float." A page's menu icon (≡) dragged into open space floats that page as a window
# of its own; dragged near the viewport's edge it docks there as before. Real drags of the menu icon.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --enable-event-simulate --no-window-focus \
#       --window-geometry 100 60 1700 1000 --python tools/tests/float_drag_ui.py
# Prints "B4D FD ok ..." per check and "B4D FD FAIL ..." for every check that does not hold; float_drag_done.txt at the end.
import os, runpy, bpy
os.environ["B4D_STEPS"] = "wait"
ns = runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "try_ui.py"))
PLAN, OUT, STEP = ns["PLAN"], ns["OUT"], ns["_i"]
W = [lambda: None] * 4
_k = {}


def until(cond, most=25):
    left = [most]

    def go():
        try:
            ok = cond()
        except Exception:
            ok = False
        if not ok and left[0] > 0:
            left[0] -= 1
            STEP[0] -= 1
        else:
            left[0] = most
    return go


def w():
    return bpy.context.window_manager.windows[0]


def check(n, ok):
    print("B4D FD", "ok" if ok else "FAIL", n, flush=True)


def area(role):
    from blenda4d import roles
    return next(iter(roles.areas(w().screen, role)), None)


def view():
    from blenda4d import dock
    return dock._view(w())


def floats(name):
    from blenda4d import floating
    return floating.window_of(name) is not None


def shot(n):
    for a in w().screen.areas:
        a.tag_redraw()
    with bpy.context.temp_override(window=w()):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
        bpy.ops.screen.screenshot(filepath=os.path.join(OUT, n + ".png"))


def shot_float(name, n):
    from blenda4d import floating
    fw = floating.window_of(name)
    if fw is None:
        return
    with bpy.context.temp_override(window=fw):            # a temporary screen: no screen override
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
        for _ in range(2):                                  # the first can be the frame before the window drew (blank)
            bpy.ops.screen.screenshot(filepath=os.path.join(OUT, n + ".png"))


def icon_xy(role):
    """The shown page's menu icon (≡) at the start of its menu row."""
    from blenda4d import grip, tabs
    a = area(role)
    r = next(r for r in a.regions if r.type == "WINDOW")
    rs = tabs.tab_rects(r)
    s = bpy.context.preferences.system.ui_scale
    return int(r.x + grip._drawn.get(r.as_pointer(), 0) + 10 * s), int(r.y + rs[0][2] - 12 * s)


def drag(role, to):
    """Steps: press on role's menu icon, move there in steps, let go."""
    def press():
        _k["from"] = icon_xy(role)
        x, y = _k["from"]
        w().event_simulate("MOUSEMOVE", "NOTHING", x=x, y=y)
        w().event_simulate("LEFTMOUSE", "PRESS", x=x, y=y)

    def move():
        x0, y0 = _k["from"]
        x1, y1 = _k["to"] = to()
        for i in range(1, 11):
            w().event_simulate("MOUSEMOVE", "NOTHING", x=x0 + (x1 - x0) * i // 10, y=y0 + (y1 - y0) * i // 10)

    def let_go():
        x, y = _k["to"]
        w().event_simulate("LEFTMOUSE", "RELEASE", x=x, y=y)
    return [press, move, lambda: None, let_go]


def middle():
    v = view()
    return v.x + v.width // 2, v.y + v.height // 2


def bottom_edge():
    v = view()
    return v.x + v.width // 2, v.y + 20


def dock_back(name):
    def go():
        from blenda4d import floating
        floating.dock(name)
    return go


PLAN += [lambda: __import__("blenda4d.style").style.choose("MODERN")] + W
PLAN += [lambda: __import__("blenda4d.build").build.toggle(w(), "MATERIALS", True),
         until(lambda: area("MATERIALS") is not None and not __import__("blenda4d.build").build.busy())] + W
# the Material Manager's ≡ dragged into the middle of the viewport: it floats
PLAN += drag("MATERIALS", middle) + [until(lambda: floats("MATERIALS"))] + W + [
    lambda: check("Material Manager: its ≡ dragged into open space floats it", floats("MATERIALS")),
    lambda: check("Material Manager: its column left the layout", area("MATERIALS") is None),
    lambda: shot("fd_mm_floating")] + W * 3 + [lambda: shot_float("MATERIALS", "fd_mm_window")]
PLAN += [dock_back("MATERIALS"), until(lambda: not floats("MATERIALS") and area("MATERIALS") is not None)] + W + [
    lambda: check("docked again from its menu", area("MATERIALS") is not None)]
# dragged near the viewport's foot it docks there; it does not float
PLAN += drag("MATERIALS", bottom_edge) + [until(lambda: __import__("blenda4d.dock").dock.side(w(), "MATERIALS") == "BOTTOM")] + W + [
    lambda: check("near an edge: it docks there (bottom)", __import__("blenda4d.dock").dock.side(w(), "MATERIALS") == "BOTTOM"),
    lambda: check("near an edge: no floating window", not floats("MATERIALS")), lambda: shot("fd_mm_bottom")]
# one tab: Variations, shown in the Attribute Manager, dragged by its ≡ into open space
PLAN += [lambda: __import__("blenda4d.tabs").tabs.pick(w(), "ATTRIBUTES", "VARIATIONS")] + W[:2]
PLAN += drag("ATTRIBUTES", middle) + [until(lambda: floats("VARIATIONS"))] + W + [
    lambda: check("Variations: its ≡ dragged into open space floats it", floats("VARIATIONS")),
    lambda: check("Variations: the Attribute Manager shows its own page", __import__("blenda4d.tabs").tabs.page(area("ATTRIBUTES")) == "ATTRIBUTES"),
    lambda: shot("fd_var_floating")] + W * 3 + [lambda: shot_float("VARIATIONS", "fd_var_window")]
PLAN += [dock_back("VARIATIONS"), until(lambda: not floats("VARIATIONS"))] + W + [
    lambda: check("Variations docked again: a tab of the Attribute Manager", not floats("VARIATIONS"))]
PLAN += [lambda: open(os.path.join(OUT, "float_drag_done.txt"), "w").write("ok"), lambda: None, lambda: bpy.ops.wm.quit_blender()]
