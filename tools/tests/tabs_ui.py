# UI run of tab groups (tabs.py, dock.py), Modern: drag the Material Manager's grip onto the Attribute Manager's title row
# and it becomes a tab there; its tabs switch pages; Variations, dragged by its menu icon (one tab) while it is shown, joins
# the Asset Browser's group; the Asset Browser's grip moves its whole group, Variations with it; the Material Manager dragged out to the viewport's edge is a column again; the groups stay when the
# layout is laid out again; closing the Asset Browser sends Variations home; Classic keeps working.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --enable-event-simulate --window-geometry 100 60 1700 1000 \
#       --python tools/tests/tabs_ui.py
# Prints "B4D TABS ok ..." per check and "B4D TABS FAIL ..." for every check that does not hold.
import os
import runpy

import bpy

os.environ["B4D_STEPS"] = "wait"
HERE = os.path.dirname(os.path.abspath(__file__))
ns = runpy.run_path(os.path.join(HERE, "..", "try_ui.py"))
PLAN, _shot, select, toggle, OUT = ns["PLAN"], ns["shot"], ns["select"], ns["toggle"], ns["OUT"]
_k = {}


def win():
    return bpy.context.window_manager.windows[0]


def shot(name):
    with bpy.context.temp_override(window=win()):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
    _shot(name)


def check(name, ok):
    print("B4D TABS", "ok" if ok else "FAIL", name, flush=True)


def area(role):
    from blenda4d import roles
    return next(iter(roles.areas(win().screen, role)), None)


def style(which):
    from blenda4d import style as st
    st.choose(which)


def intact():
    from blenda4d import build
    return build.intact(win().screen)


def grip_xy(role):
    from blenda4d import build, grip
    a = area(role)
    r = next(r for r in a.regions if r.type == "WINDOW")
    return int(r.x + grip._drawn.get(r.as_pointer(), 0)) + build.px(14), a.y + a.height - build.px(14)


def icon_xy(role):
    """The shown page's menu icon (≡), at the start of its menu row: the handle that moves one tab (Joseph)."""
    from blenda4d import grip, tabs
    a = area(role)
    r = next(r for r in a.regions if r.type == "WINDOW")
    rs = tabs.tab_rects(r)
    s = bpy.context.preferences.system.ui_scale
    return int(r.x + grip._drawn.get(r.as_pointer(), 0) + 10 * s), int(r.y + rs[0][2] - 12 * s)


def title_xy(role):
    from blenda4d import build
    a = area(role)
    return a.x + a.width // 2, a.y + a.height - build.px(14)


def edge_xy(side):
    from blenda4d import dock
    v = dock._view(win())
    return (v.x + v.width - 30, v.y + v.height // 2) if side == "RIGHT" else (v.x + 30, v.y + v.height // 2)


def drag(src, to, tab=False):
    """Press on src's grip (or, for one tab, on the shown page's menu icon), move in steps to the point to() gives."""
    def go():
        x0, y0 = icon_xy(src) if tab else grip_xy(src)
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
    _k["band"] = dock._drag.get("side")                    # read after Blender has handled the moves
    x, y = _k["end"]
    win().event_simulate("LEFTMOUSE", "RELEASE", x=x, y=y)


def groups():
    from blenda4d import tabs
    return tabs.groups(win())


def page(role):
    from blenda4d import tabs
    a = area(role)
    return tabs.page(a) if a else None


def pick(host, name):
    def go():
        a = area(host)
        r = next(r for r in a.regions if r.type == "WINDOW")
        with bpy.context.temp_override(window=win(), screen=win().screen, area=a, region=r):
            bpy.ops.blenda4d.tab_pick(host=host, name=name)
    return go


def renew():
    from blenda4d import build
    build.run_steps(build.renew_steps(win()))


def close_assets():
    from blenda4d import build
    build.toggle(win(), "ASSETS", False)


def mm_poll():
    a = area("ATTRIBUTES")
    r = next(r for r in a.regions if r.type == "WINDOW")
    with bpy.context.temp_override(window=win(), screen=win().screen, area=a, region=r):
        return bpy.ops.blenda4d.mm_click.poll()


W = [lambda: None] * 8
PLAN += [lambda: style("MODERN")] + W * 2 + [lambda: select("Cube")] + W
PLAN += [lambda: toggle("MATERIALS")] + W * 3 + [lambda: check("start: Variations is the Attribute Manager's tab", groups() == {"ATTRIBUTES": ["VARIATIONS"]})]
# the Material Manager onto the Attribute Manager's title row
PLAN += [drag("MATERIALS", lambda: title_xy("ATTRIBUTES"))] + W[:2] + [let_go] + W * 4 + [
    lambda: check("while dragging over the title row, the band says tab", _k["band"] == "TAB"),
    lambda: check("the Material Manager's column is closed", area("MATERIALS") is None),
    lambda: check("it is a tab of the Attribute Manager", groups().get("ATTRIBUTES") == ["VARIATIONS", "MATERIALS"]),
    lambda: check("its page is shown there", page("ATTRIBUTES") == "MATERIALS"),
    lambda: check("its clicks work there", mm_poll()),
    lambda: check("the layout is whole", intact()), lambda: shot("tabs_mm_in_am")]
PLAN += [pick("ATTRIBUTES", "ATTRIBUTES")] + W[:2] + [lambda: check("the Attributes tab shows the Attribute Manager", page("ATTRIBUTES") == "ATTRIBUTES")]
PLAN += [pick("ATTRIBUTES", "VARIATIONS")] + W[:2] + [lambda: check("the Variations tab shows Variations", page("ATTRIBUTES") == "VARIATIONS")]
# Variations, dragged by its menu icon (≡: one tab) while shown, onto the Asset Browser's top row
PLAN += [lambda: toggle("ASSETS")] + W * 4
PLAN += [drag("ATTRIBUTES", lambda: title_xy("ASSETS"), tab=True)] + W[:2] + [let_go] + W * 3 + [
    lambda: check("Variations is now the Asset Browser's tab", groups().get("ASSETS") == ["VARIATIONS"]),
    lambda: check("the Asset Browser shows it", page("ASSETS") == "VARIATIONS"),
    lambda: check("the Attribute Manager keeps the Material Manager only", groups().get("ATTRIBUTES") == ["MATERIALS"]),
    lambda: shot("tabs_var_in_ab")]
# the Material Manager out again by its menu icon (one tab), to the viewport's right edge
PLAN += [pick("ATTRIBUTES", "MATERIALS")] + W[:2]
PLAN += [drag("ATTRIBUTES", lambda: edge_xy("RIGHT"), tab=True)] + W[:2] + [let_go] + W * 4 + [
    lambda: check("dragged out: the Material Manager is a column again", area("MATERIALS") is not None),
    lambda: check("dragged out: no longer a tab", "MATERIALS" not in groups().get("ATTRIBUTES", [])),
    lambda: check("dragged out: the layout is whole", intact()), lambda: shot("tabs_mm_out")]
# laid out again: the groups stay
PLAN += [renew] + W * 4 + [lambda: check("laid out again: Variations still the Asset Browser's tab", groups().get("ASSETS") == ["VARIATIONS"]),
                           lambda: check("laid out again: whole", intact())]
# the grip moves the whole group (Joseph: "if you mean a group of tabs then the gripper"): the Asset Browser's grip,
# dragged while its Variations tab is shown, takes the Asset Browser to the right with Variations still its tab
PLAN += [pick("ASSETS", "VARIATIONS")] + W[:2]
PLAN += [drag("ASSETS", lambda: edge_xy("RIGHT"))] + W[:2] + [let_go] + W * 4 + [
    lambda: check("grip: the Asset Browser moved as a whole, to the right", area("ASSETS") is not None
                  and area("ASSETS").x > __import__("blenda4d.dock").dock._view(win()).x),
    lambda: check("grip: Variations is still its tab", groups().get("ASSETS") == ["VARIATIONS"]),
    lambda: check("grip: the layout is whole", intact()), lambda: shot("tabs_group_moved")]
# the Asset Browser closed: Variations goes home
PLAN += [close_assets] + W * 4 + [lambda: check("Asset Browser closed: Variations is home", groups().get("ATTRIBUTES") == ["VARIATIONS"]),
                                  lambda: shot("tabs_home")]
# the Render Queue: its grip's Make Tab puts it beside Render Viewer, in the viewport's place
def main_op(op, **kw):
    def go():
        with bpy.context.temp_override(window=win(), screen=win().screen):
            getattr(bpy.ops.blenda4d, op)(**kw)
    return go


def rq_window():
    from blenda4d import render_queue
    return render_queue.window()


def rq_op(op):
    def go():
        from blenda4d import render_queue, roles
        w = rq_window() or win()
        a = next(a for a in w.screen.areas if roles.role(a) == render_queue.ROLE)
        r = next(r for r in a.regions if r.type == "WINDOW")
        kw = {} if w.screen.is_temporary else {"screen": w.screen}      # Blender refuses a small window's screen
        with bpy.context.temp_override(window=w, area=a, region=r, **kw):
            _k[op] = getattr(bpy.ops.blenda4d, op).poll()
            if _k[op]:
                getattr(bpy.ops.blenda4d, op)()
    return go


def rq_docked():
    from blenda4d import render_queue
    return render_queue.docked(win().screen) is not None


def view_tabs():
    from blenda4d import tabs
    return tabs.view_tabs(win())


PLAN += [main_op("render_queue")] + W * 3 + [lambda: check("the Render Queue opens as a window", rq_window() is not None)]
PLAN += [rq_op("panel_make_tab")] + W * 3 + [
    lambda: check("Make Tab is offered in its grip's menu", _k["panel_make_tab"]),
    lambda: check("Make Tab: its window closed", rq_window() is None),
    lambda: check("Make Tab: a tab in the viewport's tab row", view_tabs() == ["RENDER_QUEUE"]),
    lambda: check("Make Tab: shown in the viewport's place", rq_docked()), lambda: shot("tabs_rq_tab")]
PLAN += [main_op("view_tab")] + W[:3] + [lambda: check("View: the viewport is back", not rq_docked() and any(a.type == "VIEW_3D" for a in win().screen.areas))]
PLAN += [main_op("rq_tab")] + W[:3] + [lambda: check("the Render Queue tab shows it again", rq_docked())]
PLAN += [main_op("render_settings")] + W[:3] + [lambda: check("Render Settings takes its place", not rq_docked() and area("RENDER") is not None)]
PLAN += [main_op("view_tab")] + W[:2] + [main_op("render_queue")] + W[:3] + [lambda: check("Render > Render Queue shows the tab", rq_docked() and rq_window() is None)]
PLAN += [rq_op("panel_undock")] + W * 3 + [
    lambda: check("Undock: a window again", rq_window() is not None),
    lambda: check("Undock: no longer a tab", view_tabs() == []),
    lambda: check("Undock: the viewport is back", not rq_docked()), lambda: check("Undock: whole", intact())]
PLAN += [lambda: style("CLASSIC")] + W * 3 + [lambda: check("Classic: whole", intact()), lambda: shot("tabs_classic")]
PLAN += [lambda: open(os.path.join(OUT, "tabs_done.txt"), "w").write("ok"), lambda: bpy.ops.wm.quit_blender()]
