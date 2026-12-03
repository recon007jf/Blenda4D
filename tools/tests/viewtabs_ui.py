# UI run of the viewport's tab row as Modern folder tabs (viewtabs.py): its tabs click; Render Settings dragged onto
# the Attribute Manager's title row becomes its tab and drags back home; the Render Queue does the same; Render
# Viewer dragged out opens in a window of its own; Classic keeps working.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --enable-event-simulate --window-geometry 100 60 1700 1000 \
#       --python tools/tests/viewtabs_ui.py
# Prints "B4D VT ok ..." per check and "B4D VT FAIL ..." for every check that does not hold.
import os
import runpy

import bpy

os.environ["B4D_STEPS"] = "wait"
HERE = os.path.dirname(os.path.abspath(__file__))
ns = runpy.run_path(os.path.join(HERE, "..", "try_ui.py"))
PLAN, _shot, select, OUT = ns["PLAN"], ns["shot"], ns["select"], ns["OUT"]
_k = {}


def win():
    return bpy.context.window_manager.windows[0]


def shot(name):
    for a in win().screen.areas:
        a.tag_redraw()
    with bpy.context.temp_override(window=win()):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
    _shot(name)


def check(name, ok):
    print("B4D VT", "ok" if ok else "FAIL", name, flush=True)


def area(role):
    from blenda4d import roles
    return next(iter(roles.areas(win().screen, role)), None)


def style(which):
    from blenda4d import style as st
    st.choose(which)


def intact():
    from blenda4d import build
    return build.intact(win().screen)


def row_tab_xy(name):
    """Window pixels of a tab in the viewport's row."""
    from blenda4d import viewtabs
    for a in win().screen.areas:
        for r in a.regions:
            if r.as_pointer() in viewtabs._rows:
                for n, x0, y0, x1, y1 in viewtabs.rects(r):
                    if n == name:
                        return int(r.x + (x0 + x1) / 2), int(r.y + (y0 + y1) / 2)
    return None


def row_names():
    from blenda4d import viewtabs
    return viewtabs.names(win())


def shown():
    from blenda4d import viewtabs
    return viewtabs.shown(win().screen)


def title_xy(role):
    from blenda4d import build
    a = area(role)
    return a.x + a.width - build.px(40), a.y + a.height - build.px(14)


def manager_tab_xy(host, name):
    from blenda4d import tabs
    a = area(host)
    r = next(r for r in a.regions if r.type == "WINDOW")
    for n, x0, y0, x1, y1 in tabs.tab_rects(r):
        if n == name:
            return int(r.x + (x0 + x1) / 2), int(r.y + (y0 + y1) / 2)
    return None


def click_tab(name):
    def go():
        x, y = row_tab_xy(name)
        w = win()
        w.event_simulate("MOUSEMOVE", "NOTHING", x=x, y=y)
        w.event_simulate("LEFTMOUSE", "PRESS", x=x, y=y)
        w.event_simulate("LEFTMOUSE", "RELEASE", x=x, y=y)
    return go


def drag(src, to):
    """Press at src(), move in steps to to(), then let_go."""
    def go():
        x0, y0 = src()
        x1, y1 = to()
        w = win()
        w.event_simulate("MOUSEMOVE", "NOTHING", x=x0, y=y0)
        w.event_simulate("LEFTMOUSE", "PRESS", x=x0, y=y0)
        for i in range(1, 11):
            w.event_simulate("MOUSEMOVE", "NOTHING", x=x0 + (x1 - x0) * i // 10, y=y0 + (y1 - y0) * i // 10)
        _k["end"] = (x1, y1)
    return go


def let_go():
    from blenda4d import dock
    _k["band"] = dock._drag.get("side")
    x, y = _k["end"]
    win().event_simulate("LEFTMOUSE", "RELEASE", x=x, y=y)


def groups():
    from blenda4d import tabs
    return tabs.groups(win())


def page(role):
    from blenda4d import tabs
    a = area(role)
    return tabs.page(a) if a else None


def main_op(op, **kw):
    def go():
        with bpy.context.temp_override(window=win(), screen=win().screen):
            getattr(bpy.ops.blenda4d, op)(**kw)
    return go


def rq_window():
    from blenda4d import render_queue
    return render_queue.window()


def rq_make_tab():
    from blenda4d import render_queue, roles
    w = rq_window()
    a = next(a for a in w.screen.areas if roles.role(a) == render_queue.ROLE)
    r = next(r for r in a.regions if r.type == "WINDOW")
    kw = {} if w.screen.is_temporary else {"screen": w.screen}
    with bpy.context.temp_override(window=w, area=a, region=r, **kw):
        bpy.ops.blenda4d.panel_make_tab()


def view_xy():
    v = max((a for a in win().screen.areas if a.type == "VIEW_3D"), key=lambda a: a.width * a.height)
    return v.x + v.width // 2, v.y + v.height // 2


def viewer_window():
    from blenda4d import viewer
    w = viewer.window()
    return w is not None and not viewer.docked(w)


def close_viewer():
    from blenda4d import viewer
    viewer.close_window()


W = [lambda: None] * 6
PLAN += [lambda: style("MODERN")] + W * 2 + [lambda: select("Cube")] + W
PLAN += [lambda: check("the row: View, Render Settings, Render Viewer", row_names() == ["VIEW", "RENDER", "PV"]),
         lambda: check("View is the tab shown", shown() == "VIEW"), lambda: shot("vt_start")]
# clicks
PLAN += [click_tab("RENDER")] + W * 2 + [lambda: check("click Render Settings: shown in the viewport's place", area("RENDER") is not None),
                                     lambda: check("its tab is the one shown", shown() == "RENDER"), lambda: shot("vt_rs")]
PLAN += [click_tab("VIEW")] + W + [lambda: check("click View: the viewport is back", area("RENDER") is None and shown() == "VIEW")]
# Render Settings onto the Attribute Manager
PLAN += [drag(lambda: row_tab_xy("RENDER"), lambda: title_xy("ATTRIBUTES"))] + W[:2] + [let_go] + W + [
    lambda: check("dragging over the title row, the band says tab", _k["band"] == "TAB"),
    lambda: check("Render Settings is the Attribute Manager's tab", "RENDER" in groups().get("ATTRIBUTES", [])),
    lambda: check("its page is shown there", page("ATTRIBUTES") == "RENDER"),
    lambda: check("the viewport's row no longer has it", row_names() == ["VIEW", "PV"]),
    lambda: check("the viewport stays", area("RENDER") is None and shown() == "VIEW"),
    lambda: check("the layout is whole", intact()), lambda: shot("vt_rs_in_am")]
PLAN += [main_op("view_tab"), main_op("render_settings")] + W[:3] + [lambda: check("Render > Render Settings picks its tab", page("ATTRIBUTES") == "RENDER")]
# and home again
PLAN += [drag(lambda: manager_tab_xy("ATTRIBUTES", "RENDER"), lambda: row_tab_xy("VIEW"))] + W[:2] + [let_go] + W + [
    lambda: check("dragging over the viewport's row, the band says home", _k["band"] == "HOME"),
    lambda: check("home: no longer the Attribute Manager's tab", "RENDER" not in groups().get("ATTRIBUTES", [])),
    lambda: check("home: in the row again", row_names() == ["VIEW", "RENDER", "PV"]),
    lambda: check("home: shown in the viewport's place", area("RENDER") is not None),
    lambda: check("home: the Attribute Manager shows its own page", page("ATTRIBUTES") != "RENDER")]
PLAN += [click_tab("VIEW")] + W
# the Render Queue: a tab in the row, then the Attribute Manager's, then home
PLAN += [main_op("render_queue")] + W[:3] + [rq_make_tab] + W + [lambda: check("Render Queue: a tab in the row", row_names() == ["VIEW", "RENDER", "PV", "RENDER_QUEUE"])]
PLAN += [drag(lambda: row_tab_xy("RENDER_QUEUE"), lambda: title_xy("ATTRIBUTES"))] + W[:2] + [let_go] + W + [
    lambda: check("Render Queue: the Attribute Manager's tab", "RENDER_QUEUE" in groups().get("ATTRIBUTES", [])),
    lambda: check("Render Queue: its page shown there", page("ATTRIBUTES") == "RENDER_QUEUE"),
    lambda: check("Render Queue: gone from the row", "RENDER_QUEUE" not in row_names()),
    lambda: check("Render Queue: no window", rq_window() is None), lambda: shot("vt_rq_in_am")]
PLAN += [drag(lambda: manager_tab_xy("ATTRIBUTES", "RENDER_QUEUE"), lambda: row_tab_xy("PV"))] + W[:2] + [let_go] + W + [
    lambda: check("Render Queue home: in the row again", "RENDER_QUEUE" in row_names()),
    lambda: check("Render Queue home: shown in the viewport's place", shown() == "RENDER_QUEUE")]
PLAN += [click_tab("VIEW")] + W
# Render Viewer out into a window of its own
PLAN += [drag(lambda: row_tab_xy("PV"), view_xy)] + W[:2] + [let_go] + W * 2 + [
    lambda: check("Render Viewer dragged out: a window of its own", viewer_window()),
    lambda: check("Render Viewer dragged out: the viewport stays", shown() == "VIEW"),
    lambda: check("whole", intact()), close_viewer] + W
PLAN += [lambda: style("CLASSIC")] + W * 2 + [lambda: check("Classic: whole", intact()), lambda: shot("vt_classic")]
PLAN += [lambda: open(os.path.join(OUT, "vt_done.txt"), "w").write("ok"), lambda: bpy.ops.wm.quit_blender()]
