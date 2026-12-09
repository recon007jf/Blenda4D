# UI run of tab handles (tabmenu.py, dock.py), Modern: every tab shows a handle and moves along its row by drag (over
# a tab's left half: in front of it); the order is kept through a rebuild; a right-click on a tab opens its menu and
# Move Left / Move Right / Split Below work; a panel's menu icon is its grip (a click opens the grip's menu) and the
# viewport's opens the View Panel menu, whose New View Window opens a 3D view in a window of its own.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --enable-event-simulate --window-geometry 100 60 1700 1000 \
#       --python tools/tests/tabmenu_ui.py
# Prints "B4D TABM ok ..." per check and "B4D TABM FAIL ..." for every check that does not hold.
import os, runpy, bpy
os.environ["B4D_STEPS"] = "wait"
ns = runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "try_ui.py"))
PLAN, OUT, STEP = ns["PLAN"], ns["OUT"], ns["_i"]
_keep = {}


def until(cond, most=20):
    """A step that waits (runs again, up to `most` ticks) until cond() holds: no fixed waits, no window counting."""
    left = [most]

    def go():
        try:
            ok = cond()
        except Exception:
            ok = False
        if not ok and left[0] > 0:
            left[0] -= 1
            STEP[0] -= 1                                   # this step again next tick
        else:
            left[0] = most
    return go


def windows():
    return {x.as_pointer() for x in bpy.context.window_manager.windows}


def w():
    return bpy.context.window_manager.windows[0]


def shot(n, win=None):
    win = win or w()
    for a in win.screen.areas:
        a.tag_redraw()
    with bpy.context.temp_override(window=win):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
        bpy.ops.screen.screenshot(filepath=os.path.join(OUT, n + ".png"))
    print("B4D SHOT", n, flush=True)


def check(n, ok):
    print("B4D TABM", "ok" if ok else "FAIL", n, flush=True)


def style(x):
    from blenda4d import style as st
    st.choose(x)


def area(role):
    from blenda4d import roles
    return next(iter(roles.areas(w().screen, role)), None)


def region(a):
    return next(r for r in a.regions if r.type == "WINDOW")


def names(role):
    from blenda4d import tabs
    return [n for n, *_ in tabs.tab_rects(region(area(role)))]


def vnames():
    from blenda4d import viewtabs
    return viewtabs.names(w())


def tab_at(role, name, where=0.5):
    """Window pixels on a manager's tab: `where` across it (0.25: its left half)."""
    from blenda4d import tabs
    r = region(area(role))
    x0, y0, x1, y1 = next((x0, y0, x1, y1) for n, x0, y0, x1, y1 in tabs.tab_rects(r) if n == name)
    return r.x + int(x0 + (x1 - x0) * where), r.y + int((y0 + y1) / 2)


def vtab_at(name, where=0.5):
    from blenda4d import viewtabs
    for a in w().screen.areas:
        for r in a.regions:
            if r.as_pointer() in viewtabs._rows:
                for n, x0, y0, x1, y1 in viewtabs.rects(r):
                    if n == name:
                        return r.x + int(x0 + (x1 - x0) * where), r.y + int((y0 + y1) / 2)
    return None


def drag(frm, to):
    """Steps: press at frm(), move a little, move to to(), let go."""
    def press():
        _keep["a"] = frm()
        x, y = _keep["a"]
        w().event_simulate("MOUSEMOVE", "NOTHING", x=x, y=y)
        w().event_simulate("LEFTMOUSE", "PRESS", x=x, y=y)

    def nudge():
        x, y = _keep["a"]
        w().event_simulate("MOUSEMOVE", "NOTHING", x=x + 12, y=y)

    def move():
        _keep["b"] = to()
        w().event_simulate("MOUSEMOVE", "NOTHING", x=_keep["b"][0], y=_keep["b"][1])

    def let_go():
        x, y = _keep["b"]
        w().event_simulate("LEFTMOUSE", "RELEASE", x=x, y=y)
    return [press, nudge, move, lambda: None, let_go, lambda: None, lambda: None]


def watch(menu):
    from blenda4d import grip, tabmenu
    cls = {"tab": tabmenu.BLENDA4D_MT_tab, "grip": grip.BLENDA4D_MT_grip, "view": tabmenu.BLENDA4D_MT_view_grip}[menu]
    key = "draw0_" + menu
    if key not in _keep:
        _keep[key] = cls.draw

        cls.draw = _seen(key, menu)
    _keep["seen_" + menu] = False


def _seen(key, menu):
    def draw(self, context):                              # two arguments: Blender calls draw with exactly these
        _keep["seen_" + menu] = True
        return _keep[key](self, context)
    return draw


def click(xy_fn, button="LEFTMOUSE"):
    def go():
        x, y = xy_fn()
        w().event_simulate("MOUSEMOVE", "NOTHING", x=x, y=y)
        w().event_simulate(button, "PRESS", x=x, y=y)
        w().event_simulate(button, "RELEASE", x=x, y=y)
    return go


def esc():
    w().event_simulate("ESC", "PRESS")
    w().event_simulate("ESC", "RELEASE")


def am_menu_icon():
    from blenda4d import grip, tabs
    r = region(area("ATTRIBUTES"))
    rs = tabs.tab_rects(r)
    s = bpy.context.preferences.system.ui_scale
    return r.x + grip._drawn.get(r.as_pointer(), 0) + int(10 * s), r.y + int(rs[0][2]) - int(12 * s)


def view_menu_icon():
    v = max((a for a in w().screen.areas if a.type == "VIEW_3D"), key=lambda a: a.width * a.height)
    r = next(r for r in v.regions if r.type == "TOOL_HEADER")
    return r.x + 12, r.y + r.height // 2


def op_for(name, row, opname, **kw):
    from blenda4d import tabmenu
    tabmenu._for.clear()
    tabmenu._for.update(name=name, row=row)
    from blenda4d import roles
    a = next(iter(roles.areas(w().screen, row)), None) if row != "VIEW" else None
    ov = dict(window=w(), screen=w().screen)
    if a is not None:
        ov.update(area=a, region=next(r for r in a.regions if r.type == "WINDOW"))
    with bpy.context.temp_override(**ov):
        getattr(bpy.ops.blenda4d, opname)(**kw)


W = [lambda: None] * 5
PLAN += [lambda: style("MODERN")] + W
PLAN += [lambda: check("the Attribute Manager's tabs at first", names("ATTRIBUTES") == ["ATTRIBUTES", "VARIATIONS", "LAYERS"]),
         lambda: shot("tabm_handles")]
# no handle on the tabs themselves
PLAN += [lambda: check("no handle on a tab", __import__("blenda4d.tabs").tabs.HAM == 0)]
# Layers dragged onto the left half of Attributes: first
PLAN += drag(lambda: tab_at("ATTRIBUTES", "LAYERS"), lambda: tab_at("ATTRIBUTES", "ATTRIBUTES", 0.25)) + W
PLAN += [lambda: check("Layers dragged in front of Attributes (%s)" % names("ATTRIBUTES"),
                       names("ATTRIBUTES") == ["LAYERS", "ATTRIBUTES", "VARIATIONS"]), lambda: shot("tabm_reordered")]
# Attributes itself onto the right half of Variations: last
PLAN += drag(lambda: tab_at("ATTRIBUTES", "ATTRIBUTES"), lambda: tab_at("ATTRIBUTES", "VARIATIONS", 0.8)) + W
PLAN += [lambda: check("Attributes dragged after Variations (%s)" % names("ATTRIBUTES"),
                       names("ATTRIBUTES") == ["LAYERS", "VARIATIONS", "ATTRIBUTES"])]
# the viewport's row: View after Render Viewer
PLAN += drag(lambda: vtab_at("VIEW"), lambda: vtab_at("PV", 0.8)) + W
PLAN += [lambda: check("View dragged after Render Viewer (%s)" % vnames(), vnames()[-1] == "VIEW"), lambda: shot("tabm_view_row")]
# kept through a rebuild
PLAN += [lambda: __import__("blenda4d.build").build.rebuild(w(), force=True)] + W * 4
PLAN += [lambda: check("rebuilt: the order kept", names("ATTRIBUTES") == ["LAYERS", "VARIATIONS", "ATTRIBUTES"] and vnames()[-1] == "VIEW")]
# right-click a tab: its menu; Move Left / Move Right
PLAN += [lambda: watch("tab"), click(lambda: tab_at("ATTRIBUTES", "VARIATIONS"), "RIGHTMOUSE"), lambda: None, lambda: None,
         lambda: check("a right-click on a tab opens its menu", _keep.get("seen_tab")), esc, lambda: None]
PLAN += [lambda: op_for("ATTRIBUTES", "ATTRIBUTES", "tab_move", step=-1)] + W[:2]
PLAN += [lambda: check("Move Left (%s)" % names("ATTRIBUTES"), names("ATTRIBUTES") == ["LAYERS", "ATTRIBUTES", "VARIATIONS"])]
PLAN += [lambda: op_for("LAYERS", "ATTRIBUTES", "tab_move", step=1)] + W[:2]
PLAN += [lambda: check("Move Right (%s)" % names("ATTRIBUTES"), names("ATTRIBUTES") == ["ATTRIBUTES", "LAYERS", "VARIATIONS"])]
PLAN += [lambda: op_for("VARIATIONS", "ATTRIBUTES", "tab_split")] + W * 2
PLAN += [lambda: check("Split Below", area("SPLIT") is not None), lambda: shot("tabm_split")]
PLAN += [lambda: op_for("VARIATIONS", "SPLIT", "split_back")] + W * 2
PLAN += [lambda: check("back from the split", area("SPLIT") is None and "VARIATIONS" in names("ATTRIBUTES"))]
# a panel's menu icon is its grip: a click opens the grip's menu (the Attribute Manager's own page: its menu row)
PLAN += [lambda: __import__("blenda4d.tabs").tabs.pick(w(), "ATTRIBUTES", "ATTRIBUTES")] + W[:2]
PLAN += [lambda: watch("grip"), click(am_menu_icon), lambda: None, lambda: None,
         lambda: check("a click on the Attribute Manager's menu icon opens its grip's menu", _keep.get("seen_grip")), esc, lambda: None]
PLAN += [lambda: _keep.update(wins=windows()), lambda: watch("view"), click(view_menu_icon), lambda: None, lambda: None,
         lambda: check("a click on the viewport's menu icon opens the View Panel menu", _keep.get("seen_view")), esc, lambda: None,
         lambda: check("and opens no window by itself", windows() == _keep["wins"])]
PLAN += [lambda: watch("grip"), click(am_menu_icon, "RIGHTMOUSE"), lambda: None, lambda: None,
         lambda: check("a right-click on it too", _keep.get("seen_grip")), esc, lambda: None]
# the page's menu icon is its tab's handle: with Variations shown, a drag on it moves the Variations tab
PLAN += [lambda: __import__("blenda4d.tabs").tabs.pick(w(), "ATTRIBUTES", "VARIATIONS")] + W[:3] + [lambda: shot("tabm_var_icon")]
PLAN += drag(am_menu_icon, lambda: tab_at("ATTRIBUTES", "ATTRIBUTES", 0.25)) + W
PLAN += [lambda: check("Variations' menu icon dragged in front of Attributes (%s)" % names("ATTRIBUTES"),
                       names("ATTRIBUTES")[0] == "VARIATIONS")]
PLAN += [lambda: __import__("blenda4d.tabs").tabs.pick(w(), "ATTRIBUTES", "LAYERS")] + W[:3] + [lambda: shot("tabm_layers_icon")]
# a right-click on the page's menu icon: Undock is there for Layers and Variations; the page floats, its tab hides
def undock_page(name):
    def go():
        from blenda4d import tabs
        tabs.pick(w(), "ATTRIBUTES", name)
        _keep["n"] = len(bpy.context.window_manager.windows)
        a = area("ATTRIBUTES")
        with bpy.context.temp_override(window=w(), area=a, region=region(a)):
            _keep["undock_ok"] = bpy.ops.blenda4d.panel_undock.poll()
            if _keep["undock_ok"]:
                bpy.ops.blenda4d.panel_undock()
    return go


def float_win(name):
    from blenda4d import floating
    return floating.window_of(name)


for page in ("VARIATIONS", "LAYERS"):
    PLAN += [lambda page=page: __import__("blenda4d.tabs").tabs.pick(w(), "ATTRIBUTES", page)] + W[:2]
    PLAN += [lambda: watch("grip"), click(am_menu_icon, "RIGHTMOUSE"), lambda: None, lambda: None,
             lambda page=page: check("%s: a right-click on its menu icon opens the grip's menu" % page, _keep.get("seen_grip")),
             esc, lambda: None]
    PLAN += [undock_page(page), until(lambda page=page: float_win(page) is not None)]
    PLAN += [lambda page=page: check("%s: Undock is offered" % page, _keep.get("undock_ok")),
             lambda page=page: check("%s floats in a window of its own" % page, float_win(page) is not None),
             lambda page=page: check("%s: its tab is gone from the Attribute Manager (%s)" % (page, names("ATTRIBUTES")),
                                     page not in names("ATTRIBUTES")),
             lambda: check("the Attribute Manager shows its own page", __import__("blenda4d.tabs").tabs.page(area("ATTRIBUTES")) == "ATTRIBUTES"),
             lambda page=page: shot("tabm_float_" + page.lower(), float_win(page)), lambda page=page: shot("tabm_float_main_" + page.lower())]
    PLAN += [lambda page=page: __import__("blenda4d.floating").floating.dock(page),
             until(lambda page=page: float_win(page) is None and page in names("ATTRIBUTES")
                   and len(bpy.context.window_manager.windows) == 1)]
    PLAN += [lambda page=page: check("%s docked: a tab again, shown (%s)" % (page, names("ATTRIBUTES")),
                                     float_win(page) is None and page in names("ATTRIBUTES")
                                     and __import__("blenda4d.tabs").tabs.page(area("ATTRIBUTES")) == page)]
# a floating window closed by hand stays closed: its page is a tab again (the watcher never opens windows by itself)
PLAN += [undock_page("VARIATIONS"), until(lambda: float_win("VARIATIONS") is not None)]
PLAN += [lambda: __import__("blenda4d.floating").floating._shut(float_win("VARIATIONS")),   # as its window's close button
         until(lambda: float_win("VARIATIONS") is None and len(bpy.context.window_manager.windows) == 1)]
PLAN += W * 4
PLAN += [lambda: check("closed by hand: not opened again", float_win("VARIATIONS") is None),
         lambda: check("closed by hand: Variations is a tab again (%s)" % names("ATTRIBUTES"), "VARIATIONS" in names("ATTRIBUTES"))]
# New View Window
def new_windows():
    return [x for x in bpy.context.window_manager.windows if x.as_pointer() not in _keep["wins"]]


PLAN += [lambda: _keep.update(wins=windows()), lambda: bpy.ops.blenda4d.view_window(), until(lambda: len(new_windows()) == 1)]
PLAN += [lambda: check("New View Window: one new window, a 3D view", len(new_windows()) == 1 and
                       new_windows()[0].screen.areas[0].type == "VIEW_3D")] + W[:2]
PLAN += [lambda: shot("tabm_view_window", new_windows()[0])]
PLAN += [lambda: open(os.path.join(OUT, "tabm_done.txt"), "w").write("ok"), lambda: None, lambda: bpy.ops.wm.quit_blender()]
