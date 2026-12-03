# UI run of a manager split in two (splitpage.py), Modern: the Layers tab dragged down into the Attribute Manager's
# lower part gets a section of its own there, as high as where it was let go; it stays through a rebuild of the layout
# and a switch of style; dragged back onto the tab row it is a tab again. Variations splits off too.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --enable-event-simulate --window-geometry 100 60 1700 1000 \
#       --python tools/tests/splitpage_ui.py
# Prints "B4D SPLIT ok ..." per check and "B4D SPLIT FAIL ..." for every check that does not hold.
import os, runpy, bpy
os.environ["B4D_STEPS"] = "wait"
ns = runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "try_ui.py"))
PLAN, OUT = ns["PLAN"], ns["OUT"]
_keep = {}


def w():
    return bpy.context.window_manager.windows[0]


def shot(n):
    for a in w().screen.areas:
        a.tag_redraw()
    with bpy.context.temp_override(window=w()):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
        bpy.ops.screen.screenshot(filepath=os.path.join(OUT, n + ".png"))
    print("B4D SHOT", n, flush=True)


def check(n, ok):
    print("B4D SPLIT", "ok" if ok else "FAIL", n, flush=True)


def style(x):
    from blenda4d import style as st
    st.choose(x)


def area(role):
    from blenda4d import roles
    return next(iter(roles.areas(w().screen, role)), None)


def split():
    from blenda4d import splitpage
    return splitpage.split_of(w())


def tab_xy(role, name):
    """Window pixels of a tab's middle in a manager's tab row."""
    from blenda4d import tabs
    a = area(role)
    r = next(r for r in a.regions if r.type == "WINDOW")
    got = next(((x0, y0, x1, y1) for n, x0, y0, x1, y1 in tabs.tab_rects(r) if n == name), None)
    if got is None:
        return None
    x0, y0, x1, y1 = got
    return r.x + int((x0 + x1) / 2), r.y + int((y0 + y1) / 2)


def press(role, name):
    def go():
        xy = tab_xy(role, name)
        _keep["xy"] = xy
        if xy is None:
            check("the %s tab is in the %s row" % (name, role), False)
            return
        w().event_simulate("MOUSEMOVE", "NOTHING", x=xy[0], y=xy[1])
        w().event_simulate("LEFTMOUSE", "PRESS", x=xy[0], y=xy[1])
    return go


def move_to(fn):
    def go():
        x, y = fn()
        _keep["to"] = (x, y)
        w().event_simulate("MOUSEMOVE", "NOTHING", x=x, y=y)
    return go


def release():
    x, y = _keep.get("to", _keep.get("xy") or (0, 0))
    w().event_simulate("LEFTMOUSE", "RELEASE", x=x, y=y)


def quarter():
    """A quarter of the way up the Attribute Manager: the page takes its bottom quarter."""
    a = area("ATTRIBUTES")
    return a.x + a.width // 2, a.y + a.height // 4


def step(x, y):
    return lambda: w().event_simulate("MOUSEMOVE", "NOTHING", x=x, y=y)


def rebuild():
    from blenda4d import build
    build.rebuild(w(), force=True)


def names(role):
    from blenda4d import tabs
    r = next(r for r in area(role).regions if r.type == "WINDOW")
    return [n for n, *_ in tabs.tab_rects(r)]


def share():
    s, a = area("SPLIT"), area("ATTRIBUTES")
    return s.height / max(1, s.height + a.height) if s and a else 0


W = [lambda: None] * 5
PLAN += [lambda: style("MODERN")] + W + [lambda: setattr(bpy.context.window_manager, "b4d_right_tab", "LAYERS")] + W
PLAN += [lambda: check("Layers is a tab of the Attribute Manager", "LAYERS" in names("ATTRIBUTES"))]
# drag the Layers tab down to a quarter of the way up and let go
PLAN += [press("ATTRIBUTES", "LAYERS")]
PLAN += [lambda: step(_keep["xy"][0], _keep["xy"][1] - 20)(), lambda: step(_keep["xy"][0], _keep["xy"][1] - 120)()]
PLAN += [move_to(quarter), lambda: None, lambda: shot("split_band"), release] + W * 2
PLAN += [lambda: check("Layers has a section of its own", area("SPLIT") is not None and split() and split()[0] == "LAYERS"),
         lambda: check("about a quarter of the height (%.2f)" % share(), 0.18 < share() < 0.32),
         lambda: check("Layers is no longer among the tabs", "LAYERS" not in names("ATTRIBUTES")),
         lambda: check("the section shows Layers", names("SPLIT") == ["LAYERS"]),
         lambda: check("the Attribute Manager shows its own page", __import__("blenda4d.tabs").tabs.page(area("ATTRIBUTES")) == "ATTRIBUTES"),
         lambda: check("the layout is whole", __import__("blenda4d.build").build.intact(w().screen)),
         lambda: shot("split_layers")]
# a rebuild and a switch of style keep it
PLAN += [rebuild] + W * 4
PLAN += [lambda: check("rebuilt: still split", area("SPLIT") is not None and split()[0] == "LAYERS"),
         lambda: check("rebuilt: its share kept (%.2f)" % share(), 0.18 < share() < 0.32)]
PLAN += [lambda: style("CLASSIC")] + W * 3 + [lambda: check("Classic: still split", area("SPLIT") is not None),
                                              lambda: shot("split_classic")]
PLAN += [lambda: style("MODERN")] + W * 3
# drag it back onto the tab row
PLAN += [press("SPLIT", "LAYERS"), lambda: step(_keep["xy"][0], _keep["xy"][1] + 30)()]
PLAN += [move_to(lambda: tab_xy("ATTRIBUTES", "ATTRIBUTES")), lambda: None, release] + W * 2
PLAN += [lambda: check("back: no section", area("SPLIT") is None and not split()),
         lambda: check("back: Layers is a tab again", "LAYERS" in names("ATTRIBUTES")),
         lambda: check("back: the layout is whole", __import__("blenda4d.build").build.intact(w().screen)),
         lambda: shot("split_back")]
# Variations too, at half the height
PLAN += [press("ATTRIBUTES", "VARIATIONS"), lambda: step(_keep["xy"][0], _keep["xy"][1] - 120)(),
         move_to(lambda: (area("ATTRIBUTES").x + 100, area("ATTRIBUTES").y + area("ATTRIBUTES").height // 2)), lambda: None, release] + W * 2
PLAN += [lambda: check("Variations splits off", area("SPLIT") is not None and split()[0] == "VARIATIONS"),
         lambda: shot("split_variations")]
PLAN += [lambda: open(os.path.join(OUT, "split_done.txt"), "w").write("ok"), lambda: None, lambda: bpy.ops.wm.quit_blender()]
