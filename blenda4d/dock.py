# SPDX-License-Identifier: GPL-3.0-or-later
"""Modern: drag a manager by its grip to dock it somewhere else.

The Material Manager and the Asset Browser are columns beside the viewport: the Material Manager on its right, the Asset
Browser on its left. Drag either by its grip (grip.py) and the viewport shows where it would go: a light band along its
left, right or bottom edge while the pointer is near that edge. Let go there and the manager moves there: a column on
that side, or at the bottom a strip across the viewport's foot just above the Timeline (both there: side by side),
built by Blenda's own steps (build.py) like any column, and it stays there: the side is kept on the workspace, saved
with the file, and every later build of the layout puts it there. Let go anywhere else, or press Esc, and nothing moves.
A click without a drag opens the grip's menu as before.

Not yet (MODERN_UI.md): moving the Object and Attribute Managers, docking beside panels other than the viewport,
floating windows and tab groups."""
import bpy
import gpu
from gpu_extras.batch import batch_for_shader

from . import roles

HOME = {"MATERIALS": "RIGHT", "ASSETS": "LEFT"}   # where each column has always been
HEIGHT = 230                                      # pixels at scale 1, docked at the bottom: a strip above the Timeline
KEY = "b4d_side"                                  # on the workspace: {"MATERIALS": "LEFT"}, only what was moved
START = 6                                         # pixels the pointer moves before a press on the grip is a drag
ZONE = 0.22                                       # the share of the viewport's width, from each edge, that takes a drop
BAND = (0.55, 0.62, 0.95, 0.22)
LINE = (0.70, 0.76, 1.0, 0.95)
_drag = {}                                        # while dragging: {"name", "side", "view"}
_handles = []


def _workspace(where):
    from . import layouts
    if isinstance(where, bpy.types.Window):
        return where.workspace
    return layouts.workspace_of(where)


SIDES = ("LEFT", "RIGHT", "BOTTOM")


def side(where, name):
    """Where this manager is docked: "LEFT" or "RIGHT" of the viewport, a column, or "BOTTOM", a strip across its foot
    just above the Timeline. `where` is a window or a screen."""
    ws = _workspace(where)
    got = ws.get(KEY, {}).get(name) if ws is not None else None
    return got if got in SIDES else HOME[name]


def moved(screen, name):
    """Is this column docked away from where it has always been?"""
    return name in HOME and side(screen, name) != HOME[name]


def set_side(window, name, where):
    ws = window.workspace
    st = dict(ws.get(KEY, {}))
    if where == HOME[name]:
        st.pop(name, None)
    else:
        st[name] = where
    ws[KEY] = st


def movable(name):
    from . import tabs
    return name in HOME or name in tabs.GUESTS or name == "PV"


# --- where a drop would land ----------------------------------------------------------------------------------------
def _view(window):
    views = [a for a in window.screen.areas if a.type == "VIEW_3D"]
    return max(views, key=lambda a: a.width * a.height) if views else None


def _title_hit(region, y):
    s = bpy.context.preferences.system.ui_scale
    top = region.y + region.height
    return top - 30 * s <= y <= top


def target(window, x, y, name=None):
    """Where a drop at window pixels x, y lands: (area, "TAB") on another manager's title row, which makes it a tab
    there (tabs.py); (view, "LEFT" / "RIGHT" / "BOTTOM") near the viewport's edge, the one the pointer is nearest; or
    None."""
    from . import tabs, viewtabs
    if name == "PV":                                      # the Render Viewer: out of the row into a window
        return viewtabs.target(window, x, y, name)
    for a in window.screen.areas:
        host = roles.role(a)
        if host not in tabs.HOSTS or not (a.x <= x < a.x + a.width and a.y <= y < a.y + a.height):
            continue
        r = next((r for r in a.regions if r.type == "WINDOW"), None)
        if r is None or not _title_hit(r, y) or name in (None, host) or tabs.host_of(window, name) == host:
            return None
        return a, "TAB"
    if name in viewtabs.GUESTS:                            # Render Settings, the Render Queue: home to the viewport's row
        return viewtabs.target(window, x, y, name)
    if name is not None and name not in HOME:              # Variations: only ever a tab
        return None
    v = _view(window)
    if v is None or not (v.x <= x < v.x + v.width and v.y <= y < v.y + v.height):
        return None
    near = {"LEFT": (x - v.x) / max(60, v.width * ZONE), "RIGHT": (v.x + v.width - x) / max(60, v.width * ZONE),
            "BOTTOM": (y - v.y) / max(60, v.height * ZONE)}
    edge = min(near, key=near.get)
    return (v, edge) if near[edge] < 1 else None


def move_steps(window, name, where):
    """The column out of the layout and in again on the other side, by Blenda's own steps."""
    from . import build
    set_side(window, name, where)
    yield from build.column_steps(window, name, False)
    yield from build.column_steps(window, name, True)


def move(window, name, where):
    """Dock this column on that side of the viewport. False when nothing is to be done."""
    from . import build, layouts
    if not movable(name) or where == side(window, name) or not roles.areas(window.screen, name) or layouts.locked():
        return False
    build.run_steps(move_steps(window, name, where))
    return True


def drop(window, name, hit):
    """Let go of a dragged manager over `hit` (target()): a tab of another manager, or docked at the viewport's edge."""
    from . import build, layouts, tabs, viewtabs
    if hit is not None and name in viewtabs.MOVABLE and not layouts.locked():
        return viewtabs.drop(window, name, hit)
    if hit is None or not movable(name) or layouts.locked():
        return False
    area, where = hit
    own = bool(roles.areas(window.screen, name))           # in an area of its own, not a tab
    if where == "TAB":
        host = roles.role(area)

        def steps():
            if own:                                        # its column closes; its own tabs come along
                yield from build.column_steps(window, name, False)
            tabs.add(window, host, name)
            for a in window.screen.areas:
                a.tag_redraw()
        build.run_steps(steps())
        return True
    if own:
        return move(window, name, where)
    tabs.remove(window, name)                              # a tab dragged out: a column of its own again

    def out():
        set_side(window, name, where)
        yield from build.column_steps(window, name, True)
    build.run_steps(out())
    return True


# --- the light band while dragging ------------------------------------------------------------------------------------
def _rect(x0, y0, x1, y1, color):
    sh = gpu.shader.from_builtin("UNIFORM_COLOR")
    batch = batch_for_shader(sh, "TRIS", {"pos": [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]}, indices=[(0, 1, 2), (0, 2, 3)])
    sh.bind()
    sh.uniform_float("color", color)
    batch.draw(sh)


def _draw():
    if _drag.get("side") in (None, "TAB"):
        return
    context = bpy.context
    area, region = context.area, context.region
    view = _drag.get("view")
    if area is None or region is None or view is None:
        return
    try:
        if area.as_pointer() != view.as_pointer():
            return
    except ReferenceError:
        return
    s = context.preferences.system.ui_scale
    from . import build
    w = min(region.width * 0.45, build.px(build.MATERIALS_PX if _drag["name"] == "MATERIALS" else build.ASSETS_PX))
    line = max(2.0, round(3 * s))
    gpu.state.blend_set("ALPHA")
    if _drag["side"] == "BOTTOM":
        h = min(region.height * 0.45, build.px(HEIGHT))
        _rect(0, 0, region.width, h, BAND)
        _rect(0, 0, region.width, line, LINE)
    elif _drag["side"] == "LEFT":
        _rect(0, 0, w, region.height, BAND)
        _rect(0, 0, line, region.height, LINE)
    else:
        _rect(region.width - w, 0, region.width, region.height, BAND)
        _rect(region.width - line, 0, region.width, region.height, LINE)
    gpu.state.blend_set("NONE")


def _redraw(window):
    for a in window.screen.areas:
        if a.type in {"VIEW_3D", "PROPERTIES"}:
            a.tag_redraw()


def _draw_title():
    """The band over a manager's title row: let go here and it is a tab there."""
    if _drag.get("side") != "TAB":
        return
    context = bpy.context
    area, region, view = context.area, context.region, _drag.get("view")
    try:
        if area is None or region is None or view is None or area.as_pointer() != view.as_pointer():
            return
    except ReferenceError:
        return
    s = context.preferences.system.ui_scale
    h = 30 * s
    line = max(2.0, round(3 * s))
    gpu.state.blend_set("ALPHA")
    _rect(0, region.height - h, region.width, region.height, BAND)
    _rect(0, region.height - h, region.width, region.height - h + line, LINE)
    gpu.state.blend_set("NONE")


def drag_begin(window, name):
    _drag.clear()
    _drag.update(name=name, side=None, view=None, hit=None)
    window.cursor_modal_set("HAND")


def drag_to(window, x, y):
    """The pointer moved while dragging: the band follows. Where it would land, or None."""
    name = _drag.get("name")
    if name is None:                                       # the drag already ended (a window opened under it)
        return None
    hit = target(window, x, y, name)
    own = name in HOME and bool(roles.areas(window.screen, name))
    if hit and hit[1] != "TAB" and own and hit[1] == side(window, name):
        hit = None                                         # where it is already
    where = hit[1] if hit else None
    old = (_drag.get("side"), _drag.get("view"))
    _drag["view"], _drag["side"], _drag["hit"] = (hit[0] if hit else None), where, hit
    if (where, _drag["view"]) != old:
        _redraw(window)
    return hit


def drag_end(window):
    where = _drag.get("hit")
    name = _drag.get("name")
    _drag.clear()
    try:
        window.cursor_modal_restore()
    except ReferenceError:
        pass
    _redraw(window)
    return name, where


def register():
    _handles.append((bpy.types.SpaceView3D, bpy.types.SpaceView3D.draw_handler_add(_draw, (), "WINDOW", "POST_PIXEL")))
    _handles.append((bpy.types.SpaceProperties, bpy.types.SpaceProperties.draw_handler_add(_draw_title, (), "WINDOW", "POST_PIXEL")))


def unregister():
    _drag.clear()
    while _handles:
        cls, h = _handles.pop()
        cls.draw_handler_remove(h, "WINDOW")
