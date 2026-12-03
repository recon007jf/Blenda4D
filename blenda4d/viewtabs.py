# SPDX-License-Identifier: GPL-3.0-or-later
"""Modern: the viewport's tab row (View | Render Settings | Render Viewer, and the Render Queue when it was made a tab
there) as folder tabs, like the managers' tab rows (tabs.py), and the tabs that can move:

- Render Settings and the Render Queue, dragged onto a manager's title row, become tabs of that manager (tabs.py
  groups). Dragged back onto the viewport's tab row, they are the viewport's tabs again.
- Render Viewer, dragged out of the row, opens in a window of its own. Clicking its tab brings it back.

The row is laid out as one empty label (bars.view_tabs) and painted by a POST_PIXEL handler. A press on a tab is taken
by the grip's operator (grip.py): a click runs the tab, a drag moves it (dock.py shows where it would land).
Classic keeps its buttons."""
import bpy

from . import roles

ORDER = ("VIEW", "RENDER", "PV", "RENDER_QUEUE")
TITLES = {"VIEW": "View", "RENDER": "Render Settings", "PV": "Render Viewer", "RENDER_QUEUE": "Render Queue"}
GUESTS = ("RENDER", "RENDER_QUEUE")                   # can be a manager's tab (tabs.GUESTS)
MOVABLE = ("RENDER", "RENDER_QUEUE", "PV")
_rows = {}                                            # region -> [names] laid out this redraw
_handles = []


def _main(window):
    return window if window is not None and roles.areas(window.screen, "OBJECTS") else None


def names(window):
    """The tabs in the viewport's row now: what was moved to a manager is not among them."""
    from . import tabs
    out = ["VIEW"]
    if tabs.host_of(window, "RENDER") is None:
        out.append("RENDER")
    out.append("PV")
    if "RENDER_QUEUE" in tabs.view_tabs(window) and tabs.host_of(window, "RENDER_QUEUE") is None:
        out.append("RENDER_QUEUE")
    return tabs.ordered(window, "VIEW", out)               # as you put them (a tab dragged along the row)


def shown(screen):
    from . import render_queue
    if roles.areas(screen, "RENDER"):
        return "RENDER"
    if roles.areas(screen, "PV_TOP"):
        return "PV"
    if render_queue.docked(screen) is not None:
        return "RENDER_QUEUE"
    return "VIEW"


def draw(layout, context):
    """Modern: the row's place; the tabs are painted over it. True when drawn."""
    from . import style
    if not style.is_modern() or context.region is None or context.window is None:
        return False
    row = layout.row(align=True)
    row.alignment = "LEFT"
    row.label(text="")
    _rows[context.region.as_pointer()] = names(context.window)
    return True


def forget(region):
    if region is not None:
        _rows.pop(region.as_pointer(), None)


# --- geometry and painting ---------------------------------------------------------------------------------------------
def rects(region):
    """[(name, x0, y0, x1, y1)] in region pixels."""
    got = _rows.get(region.as_pointer())
    if not got:
        return []
    import blf
    from . import tabs
    s = bpy.context.preferences.system.ui_scale
    y1 = min(region.height - 3 * s, 24 * s)
    y0 = 0
    if region.type == "WINDOW":                            # four views' own row: an area of its own, tabs along its foot
        y1 = min(region.height - 2 * s, y1)
    blf.size(0, tabs.TAB_TEXT * s)
    x, out = 10 * s, []
    for name in got:
        w = blf.dimensions(0, TITLES[name])[0] + 22 * s + tabs.HAM * s
        out.append((name, x, y0, x + w, y1))
        x += w + 8 * s
    return out


def tab_at(region, x, y):
    return next((n for n, x0, y0, x1, y1 in rects(region) if x0 <= x <= x1 and y0 <= y <= y1), None)


def hit(window, x, y):
    """(area, region, name) for a tab of the row under window pixels x, y, or None."""
    for a in window.screen.areas:
        if not (a.x <= x < a.x + a.width and a.y <= y < a.y + a.height):
            continue
        for r in a.regions:
            if r.as_pointer() in _rows and r.x <= x < r.x + r.width and r.y <= y < r.y + r.height:
                name = tab_at(r, x - r.x, y - r.y)
                if name is not None:
                    return a, r, name
    return None


def row_at(window, x, y):
    """The area whose tab row is under window pixels x, y (a drop there brings a tab home), or None."""
    for a in window.screen.areas:
        for r in a.regions:
            if r.as_pointer() in _rows and r.x <= x < r.x + r.width and r.y <= y < r.y + r.height:
                return a
    return None


def _under_colour(area):
    """The colour of what lies under the row, which the shown tab joins."""
    th = bpy.context.preferences.themes[0]
    try:
        c = th.properties.space.back if area.type == "PROPERTIES" and roles.role(area) != "VIEW_TABS" else th.view_3d.space.header
        return (c[0], c[1], c[2], 1.0)
    except (AttributeError, IndexError):
        return (0.2, 0.2, 0.2, 1.0)


def _draw():
    import blf
    import gpu
    context = bpy.context
    region, area = context.region, context.area
    if region is None or area is None or region.as_pointer() not in _rows:
        return
    from . import dock, style, tabs
    if not style.is_modern():
        return
    rs = rects(region)
    if not rs:
        return
    s = context.preferences.system.ui_scale
    on = shown(context.window.screen) if context.window else "VIEW"
    gpu.state.blend_set("ALPHA")
    tabs._tris(tabs._rect(0, 0, region.width, region.height), tabs.STRIP)
    blf.size(0, tabs.TAB_TEXT * s)
    for name, x0, y0, x1, y1 in rs:
        if name == on:
            tabs._tab(x0, y0, x1, y1, 6 * s, _under_colour(area))
        tabs.handle(x0, y0, y1, s, tabs.TEXT_ON if name == on else tabs.TEXT_OFF)
        blf.color(0, *(tabs.TEXT_ON if name == on else tabs.TEXT_OFF))
        tw, th = blf.dimensions(0, TITLES[name])
        blf.position(0, round((x0 + tabs.HAM * s + x1 - tw) / 2), round((y0 + y1 - th) / 2 + 1 * s), 0)
        blf.draw(0, TITLES[name])
    view = dock._drag.get("view")
    try:
        here = dock._drag.get("side") == "HOME" and view is not None and view.as_pointer() == area.as_pointer()
    except ReferenceError:
        here = False
    dock.order_line(region, "VIEW")                        # a tab dragged along the row: where it would go
    if here:                                               # let go here: the tab comes home to this row
        line = max(2.0, round(3 * s))
        tabs._tris(tabs._rect(0, 0, region.width, region.height), dock.BAND)
        tabs._tris(tabs._rect(0, 0, region.width, line), dock.LINE)
    gpu.state.blend_set("NONE")


# --- clicks and drops ----------------------------------------------------------------------------------------------------
def click(window, area, name):
    """A click on a tab: show it, as its button did."""
    op = {"VIEW": "view_tab", "RENDER": "render_settings", "PV": "render_viewer", "RENDER_QUEUE": "rq_tab"}[name]
    with bpy.context.temp_override(window=window, screen=window.screen, area=area):
        getattr(bpy.ops.blenda4d, op)()
    _redraw(window)


def _redraw(window):
    for a in window.screen.areas:
        a.tag_redraw()


def target(window, x, y, name):
    """Where a dragged view tab or render guest lands: (area, "TAB") on a manager's title row, (area, "HOME") on the
    viewport's tab row (a guest coming home), (None, "WINDOW") anywhere off the row (the Render Viewer), or None."""
    from . import tabs
    if name == "PV":
        return None if row_at(window, x, y) is not None else (None, "WINDOW")
    row = row_at(window, x, y)
    if row is not None:
        return (row, "HOME") if tabs.host_of(window, name) is not None else None
    return None


def drop(window, name, hit):
    """Let go of a dragged view tab or render guest over `hit` (dock.target)."""
    from . import render_queue, render_settings, tabs
    area, where = hit
    screen = window.screen
    if name == "PV":
        from . import viewer
        if where != "WINDOW":
            return False
        if viewer.docked(window):
            from . import viewer_ui
            viewer_ui._pop(True)
        else:
            viewer.open_window(bpy.context)
        _redraw(window)
        return True
    if where == "TAB":
        host = roles.role(area)
        if name == "RENDER" and roles.areas(screen, "RENDER"):
            render_settings.show_view(screen)              # it was in the viewport's place: the viewport comes back
        if name == "RENDER_QUEUE":
            render_queue.undock_view(screen)
            tabs.set_view_tab(window, "RENDER_QUEUE", False)
        tabs.add(window, host, name)
        _redraw(window)
        return True
    if where == "HOME":
        tabs.remove(window, name)
        if name == "RENDER_QUEUE":
            tabs.set_view_tab(window, "RENDER_QUEUE", True)
        view = next((a for a in screen.areas if a.type == "VIEW_3D"), None)
        click(window, view, name)                          # shown in the viewport's place, as its tab is the one picked
        return True
    return False


def register():
    for space in (bpy.types.SpaceView3D, bpy.types.SpaceProperties):
        _handles.append((space, "HEADER", space.draw_handler_add(_draw, (), "HEADER", "POST_PIXEL")))
    _handles.append((bpy.types.SpaceProperties, "WINDOW", bpy.types.SpaceProperties.draw_handler_add(_draw, (), "WINDOW", "POST_PIXEL")))


def unregister():
    while _handles:
        space, kind, h = _handles.pop()
        space.draw_handler_remove(h, kind)
    _rows.clear()
