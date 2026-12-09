# UI run of the managers' grip (grip.py), Modern: the grip opens its menu, Fill Window and Ctrl+Tab fill the window and
# bring the layout back, Close shuts the Material Manager, Fixed Width / Fixed Height decide who keeps their size when
# the window changes size, and Classic shows no grip.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --enable-event-simulate --window-geometry 100 60 1700 1000 \
#       --python tools/tests/grip_ui.py
# Prints "B4D GRIP ok ..." per check and "B4D GRIP FAIL ..." for every check that does not hold. B4D_GRIP_SCREEN=1 also
# saves a picture of the whole screen with the grip's menu open (grip_menu_screen.png; Blender's own screenshots never
# show a menu).
import os
import runpy
import subprocess

import bpy

os.environ["B4D_STEPS"] = "wait"
HERE = os.path.dirname(os.path.abspath(__file__))
ns = runpy.run_path(os.path.join(HERE, "..", "try_ui.py"))
PLAN, _shot, select, toggle, OUT = ns["PLAN"], ns["shot"], ns["select"], ns["toggle"], ns["OUT"]


def win():
    return bpy.context.window_manager.windows[0]


def shot(name):
    with bpy.context.temp_override(window=win()):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
    _shot(name)


def check(name, ok):
    print("B4D GRIP", "ok" if ok else "FAIL", name, flush=True)


def area(role):
    from blenda4d import roles
    return next(iter(roles.areas(win().screen, role)), None)


def over(role):
    """Mouse over the middle of a manager's area (window pixels, from the bottom left)."""
    a = area(role)
    win().event_simulate("MOUSEMOVE", "NOTHING", x=a.x + a.width // 2, y=a.y + a.height // 2)


def ctrl_tab(role):
    """Ctrl+Tab with the mouse over a manager (a real key press carries where the mouse is)."""
    def go():
        a = area(role)
        x, y, w = a.x + a.width // 2, a.y + a.height // 2, win()
        w.event_simulate("LEFT_CTRL", "PRESS", x=x, y=y)
        w.event_simulate("TAB", "PRESS", x=x, y=y, ctrl=True)
        w.event_simulate("TAB", "RELEASE", x=x, y=y, ctrl=True)
        w.event_simulate("LEFT_CTRL", "RELEASE", x=x, y=y)
    return go


def op(name, role, **kw):
    a = area(role) or win().screen.areas[0]
    region = next(r for r in a.regions if r.type == "WINDOW")
    with bpy.context.temp_override(window=win(), screen=win().screen, area=a, region=region):
        return getattr(bpy.ops.blenda4d, name)(**kw)


def poll(name, role):
    a = area(role)
    region = next(r for r in a.regions if r.type == "WINDOW")
    with bpy.context.temp_override(window=win(), screen=win().screen, area=a, region=region):
        return getattr(bpy.ops.blenda4d, name).poll()


_keep = {}


def style(which):
    from blenda4d import style as st
    st.choose(which)


def intact():
    from blenda4d import build
    return build.intact(win().screen)


# --- the grip's menu, clicked open -------------------------------------------------------------------------------------
def click_grip():
    a = area("OM_HEAD")
    from blenda4d import build
    x, y = a.x + build.px(14), a.y + a.height - build.px(14)     # the grip: the title row's first button
    w = win()
    w.event_simulate("MOUSEMOVE", "NOTHING", x=x, y=y)
    w.event_simulate("LEFTMOUSE", "PRESS", x=x, y=y)
    w.event_simulate("LEFTMOUSE", "RELEASE", x=x, y=y)


def watch_menu():
    """Note when the grip's menu is drawn: Blender only draws it while it is open."""
    from blenda4d import grip
    cls = grip.BLENDA4D_MT_grip
    if "draw0" not in _keep:
        _keep["draw0"] = cls.draw

        def draw(self, context):
            _keep["menu"] = True
            return _keep["draw0"](self, context)
        cls.draw = draw
    _keep["menu"] = False


def menu_open():
    pass


def screen_picture():
    if os.environ.get("B4D_GRIP_SCREEN"):
        subprocess.run(["screencapture", "-x", os.path.join(OUT, "grip_menu_screen.png")])


def close_menu():
    w = win()
    w.event_simulate("ESC", "PRESS")
    w.event_simulate("ESC", "RELEASE")


# --- Fill Window ----------------------------------------------------------------------------------------------------------
def filled(role):
    sc = win().screen
    from blenda4d import roles
    roles_now = [roles.role(a) for a in sc.areas]
    return sc.show_fullscreen and roles_now == [role]


# --- Fixed Width / Fixed Height, worked out on the corners as keepsize does on a new window size ----------------------
def sizes_after(dx, dy):
    from blenda4d import keepsize
    w = win()
    widths = keepsize._widths(w)
    c = keepsize.Corners(w)
    if not c.ok:
        return None
    c.scale_to(dx, dy)
    keepsize._solve(w, c, widths)
    s = __import__("blenda4d.build", fromlist=["x"])._scale()
    return {"OBJECTS": c.size(area("OBJECTS")), "ATTRIBUTES": c.size(area("ATTRIBUTES")), "widths": widths, "s": s}


def fixed_checks():
    from blenda4d import grip
    check("columns keep their width at first", grip.width_fixed(None, "OBJECTS"))
    check("no manager keeps its height at first", grip.height_fixed() is None)
    before = sizes_after(0, 0)
    free = sizes_after(0, -240)
    check("free: both managers give way to a lower window",
          free["OBJECTS"][1] < before["OBJECTS"][1] - 20 and free["ATTRIBUTES"][1] < before["ATTRIBUTES"][1] - 20)
    op("panel_fixed", "ATTRIBUTES", what="h:ATTRIBUTES")
    check("Fixed Height: the Attribute Manager is the one", grip.height_fixed() == "ATTRIBUTES")
    held = sizes_after(0, -240)
    check("Fixed Height: the Attribute Manager keeps its height",
          abs(held["ATTRIBUTES"][1] - before["ATTRIBUTES"][1]) <= 2)
    check("Fixed Height: the Object Manager takes it all", held["OBJECTS"][1] < before["OBJECTS"][1] - 200)
    op("panel_fixed", "OM_HEAD", what="h:OBJECTS")
    check("Fixed Height moves to the Object Manager", grip.height_fixed() == "OBJECTS")
    held = sizes_after(0, -240)
    check("Fixed Height: the Object Manager keeps its height", abs(held["OBJECTS"][1] - before["OBJECTS"][1]) <= 2)
    check("Fixed Height: the Attribute Manager takes it all", held["ATTRIBUTES"][1] < before["ATTRIBUTES"][1] - 200)
    op("panel_fixed", "OM_HEAD", what="h:OBJECTS")
    check("Fixed Height off again", grip.height_fixed() is None)
    wide = sizes_after(-300, 0)
    check("Fixed Width: the managers keep their width", abs(wide["OBJECTS"][0] - before["OBJECTS"][0]) <= 2)
    op("panel_fixed", "OM_HEAD", what="w:OBJECTS")
    check("Fixed Width off", not grip.width_fixed(None, "OBJECTS"))
    wide = sizes_after(-300, 0)
    check("not fixed: the managers get narrower with the window", wide["OBJECTS"][0] < before["OBJECTS"][0] - 20)
    op("panel_fixed", "OM_HEAD", what="w:OBJECTS")
    check("Fixed Width on again", grip.width_fixed(None, "OBJECTS"))


W = [lambda: None] * 8
PLAN += [lambda: style("MODERN")] + W + [lambda: select("Cube")] + W
PLAN += [lambda: shot("grip_modern")]
PLAN += [watch_menu, click_grip] + W[:4] + [menu_open, screen_picture, lambda: check("the grip opens its menu", _keep.get("menu")),
                               close_menu] + W[:3]
PLAN += [lambda: check("Undock is greyed out for now", not poll("panel_undock", "OBJECTS")),
         lambda: check("Make Tab is greyed out for now", not poll("panel_make_tab", "OBJECTS")),
         lambda: check("the Object Manager cannot be closed", not poll("panel_close", "OM_HEAD")),
         lambda: check("Fill Window works from the grip", poll("panel_fill", "OM_HEAD"))]
# Fill Window from the Object Manager's grip, back with Ctrl+Tab
PLAN += [lambda: op("panel_fill", "OM_HEAD")] + W * 2 + [lambda: check("Fill Window: only the Object Manager", filled("OBJECTS")),
                                                         lambda: shot("grip_fill_objects")]
PLAN += [lambda: over("OBJECTS"), ctrl_tab("OBJECTS")] + W[:6] + [lambda: check("Ctrl+Tab brings the layout back", not win().screen.show_fullscreen),
                                                       lambda: check("the layout is whole again", intact())]
# Ctrl+Tab over the Attribute Manager, twice
PLAN += [lambda: over("ATTRIBUTES"), ctrl_tab("ATTRIBUTES")] + W * 2 + [lambda: check("Ctrl+Tab fills with the Attribute Manager", filled("ATTRIBUTES")),
                                                          lambda: shot("grip_fill_attributes")]
PLAN += [lambda: over("ATTRIBUTES"), ctrl_tab("ATTRIBUTES")] + W[:6] + [lambda: check("Ctrl+Tab again: the layout", not win().screen.show_fullscreen and intact())]
# Close the Material Manager from its grip
PLAN += [lambda: toggle("MATERIALS")] + W * 2 + [lambda: check("the Material Manager is open", area("MATERIALS") is not None),
                                                 lambda: check("the Material Manager can be closed", poll("panel_close", "MATERIALS"))]
PLAN += [lambda: op("panel_close", "MATERIALS")] + W * 2 + [
    lambda: check("Close shuts the Material Manager", area("MATERIALS") is None and area("MM_BAR") is None),
    lambda: check("the layout is whole after Close", intact())]
PLAN += [fixed_checks]
PLAN += [lambda: style("CLASSIC")] + W + [lambda: shot("grip_classic")]
PLAN += [watch_menu, click_grip] + W[:4] + [menu_open, lambda: check("Classic: no grip menu", not _keep.get("menu")), close_menu] + W[:2]
PLAN += [lambda: check("Classic: Ctrl+Tab is not taken", not __import__("blenda4d.grip", fromlist=["x"])._keys)]
PLAN += [lambda: open(os.path.join(OUT, "grip_done.txt"), "w").write("ok"), lambda: bpy.ops.wm.quit_blender()]
