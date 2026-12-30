# SPDX-License-Identifier: GPL-3.0-or-later
"""The viewport's Move, Zoom and Rotate icons and the four-views button: a plate behind the one under the pointer, and
one in the selection colour behind the one in use, for as long as the drag lasts. While a view is moved, zoomed or
rotated, by an icon, a key or Alt and the mouse, or zoomed by scrolling, a white plus in it marks the point the view turns about.

The icons are drawn by bars.view_header and act through bars.BLENDA4D_OT_view_nav. Here is where they are in the row,
which one is under the pointer or in use, and the plates."""
import time

import bpy

from . import roles

NAMES = ("VIEWS", "ORBIT", "ZOOM", "PAN")             # from the right end of the row
RUNNING = {"VIEW3D_OT_move", "VIEW3D_OT_rotate", "VIEW3D_OT_zoom", "VIEW3D_OT_dolly", "BLENDA4D_OT_view_nav"}
LIFT = 0.10                                           # how much lighter the plate under the pointer is than the row
_state = {"hover": None, "active": None,              # (area pointer, name)
          "over": None, "plus": None,                 # area pointers: under the pointer; showing the plus
          "scroll": 0.0,                              # until when the plus stays after a scroll
          "pivot": None}                              # (the selection's middle or None,) for this drag
_last = [None]                                        # what Orbit Around Selection turned about last; False: not known
MOST_OBJECTS, MOST_POINTS = 5000, 50000               # selected objects, a mesh's points: finding their middle takes a frame
PRESSES = (("LEFTMOUSE", True), ("MIDDLEMOUSE", True), ("RIGHTMOUSE", True), ("ONE", False), ("TWO", False), ("THREE", False))
ZOOMING = ({"ctrl": True}, {"oskey": True})           # scrolling that zooms shows the plus, scrolling that moves does not
SCROLLS = (("TRACKPADZOOM", ({},)), ("TRACKPADPAN", ZOOMING), ("WHEELINMOUSE", ZOOMING), ("WHEELOUTMOUSE", ZOOMING))
STAY = 0.35                                           # seconds: a scroll is many short steps with no end of its own
_handles, _keymaps = [], []                           # PRESSES: (key, with Alt) that begin moving the view


# --- where the icons are ------------------------------------------------------------------------------------------------
def is_row(screen, region):
    """Is this header the one with the icons? One view has them in its second row (the first holds the tabs), each of
    four views in its only one."""
    if region.type not in {"HEADER", "TOOL_HEADER"} or region.width < 2 or region.height < 2:
        return False
    return region.type == "TOOL_HEADER" or bool(roles.areas(screen, "VIEW_TABS"))


def _sizes():
    """(an icon's size, the gap at the row's end). ui_scale has the pixel size in it already."""
    s = bpy.context.preferences.system
    return round(18 * s.ui_scale) + 2 * s.pixel_size, 8 * s.ui_scale


def at(region, x):
    """The icon at x, in the region's pixels, or None."""
    unit, pad = _sizes()
    k = int((region.width - x - pad) // unit)
    return NAMES[k] if 0 <= k < len(NAMES) else None


def under(context, event):
    """The icon under the pointer, or None."""
    area = context.area
    if area is None or area.type != "VIEW_3D":
        return None
    x, y = event.mouse_x, event.mouse_y
    r = next((r for r in area.regions if is_row(context.screen, r) and r.x <= x < r.x + r.width and r.y <= y < r.y + r.height), None)
    return at(r, x - r.x) if r is not None else None


# --- what is lit --------------------------------------------------------------------------------------------------------
def _light(key, area, name):
    new = (area.as_pointer(), name) if name else None
    if _state[key] == new:
        return
    old, _state[key] = _state[key], new
    pointers = {v[0] for v in (old, new) if v}
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            if a.as_pointer() in pointers:
                for r in a.regions:
                    if r.type in {"HEADER", "TOOL_HEADER"}:
                        r.tag_redraw()


def start(area, name):
    """A drag on an icon began: it stays lit until the drag ends."""
    _light("active", area, name)
    area.tag_redraw()                                 # the plus shows at the press, before the first move
    _watch_on()


def _watch_on():
    if not bpy.app.timers.is_registered(_watch):
        bpy.app.timers.register(_watch, first_interval=0.05)


def _running(window):
    """The command moving a view in this window now, or None."""
    return next((op.bl_idname for op in window.modal_operators if op.bl_idname in RUNNING), None) if window else None


def _watch():
    """Moving and rotating are Blender's own commands, which do not say when they end."""
    windows = bpy.context.window_manager.windows
    if any(_running(w) for w in windows) or time.monotonic() < _state["scroll"]:
        return 0.05
    _light("active", None, None)
    was, _state["plus"], _state["pivot"] = _state["plus"], None, None
    for a in (a for w in windows for a in w.screen.areas if a.as_pointer() == was):
        a.tag_redraw()
    return None


class BLENDA4D_OT_view_nav_hover(bpy.types.Operator):
    bl_idname = "blenda4d.view_nav_hover"
    bl_label = "Navigation Icon Under the Pointer"
    bl_description = "Lights the viewport's navigation icon under the pointer"
    bl_options = {"INTERNAL"}

    def invoke(self, context, event):
        _state["over"] = context.area.as_pointer() if context.area else None
        name = under(context, event)
        if name == "ORBIT" and context.area.spaces.active.region_3d.lock_rotation:
            name = None                               # a side view of the four stays flat: nothing to press there
        _light("hover", context.area, name)
        return {"PASS_THROUGH"}


class BLENDA4D_OT_view_nav_press(bpy.types.Operator):
    bl_idname = "blenda4d.view_nav_press"
    bl_label = "Show the View's Turning Point"
    bl_description = "Draws the view again as a key or button starts to move it, so the plus shows before the first move"
    bl_options = {"INTERNAL"}

    def invoke(self, context, event):
        if context.area is not None:
            _state["over"] = context.area.as_pointer()
            context.area.tag_redraw()
            if event.type.startswith(("TRACKPAD", "WHEEL")):
                _state["scroll"] = time.monotonic() + STAY
        return {"PASS_THROUGH"}


# --- the plates ---------------------------------------------------------------------------------------------------------
def _draw():
    context = bpy.context
    area, region = context.area, context.region
    if area is None or region is None or not is_row(context.screen, region):
        return
    me = area.as_pointer()
    active = _state["active"][1] if _state["active"] and _state["active"][0] == me else None
    hover = _state["hover"][1] if _state["hover"] and _state["hover"][0] == me else None
    name = active or hover                            # while one is dragged the pointer lights no other
    if name is None:
        return
    import gpu
    from . import style, tabs
    th = context.preferences.themes[0]
    row, sel = th.view_3d.space.header, th.user_interface.wcol_toggle.inner_sel
    s = context.preferences.system.ui_scale
    unit, pad = _sizes()
    x1 = region.width - pad - NAMES.index(name) * unit
    y0 = (region.height - unit) / 2
    light_row = sum(row[:3]) / 3 > 0.5
    # painted over the icon: light is added to a dark row (the icon stays as bright as it is), a light row is tinted
    if light_row:
        color = (*sel[:3], 0.45) if active else (0.0, 0.0, 0.0, 0.10)
    else:
        color = (*(max(0.0, a - b) for a, b in zip(sel[:3], row[:3])), 1.0) if active else (LIFT, LIFT, LIFT, 1.0)
    gpu.state.blend_set("ALPHA" if light_row else "ADDITIVE")
    tabs._tris(_plate(x1 - unit + s / 2, y0 + s / 2, x1 - s / 2, y0 + unit - s / 2, (6 if style.is_modern() else 3) * s), color)
    gpu.state.blend_set("NONE")


def _plate(x0, y0, x1, y1, r):
    """A rounded square as triangles."""
    from math import cos, pi, sin
    pts = [(cx + r * cos(q + i * pi / 12), cy + r * sin(q + i * pi / 12))
           for cx, cy, q in ((x1 - r, y1 - r, 0), (x0 + r, y1 - r, pi / 2), (x0 + r, y0 + r, pi), (x1 - r, y0 + r, 3 * pi / 2))
           for i in range(7)]
    mid = ((x0 + x1) / 2, (y0 + y1) / 2)
    return [(mid, a, pts[(i + 1) % len(pts)]) for i, a in enumerate(pts)]


# --- the plus -----------------------------------------------------------------------------------------------------------
def centre(context, how):
    """The point the view turns about, in the region's pixels, or None when it is not known."""
    region, sp = context.region, context.area.spaces.active
    rv, inputs = sp.region_3d, context.preferences.inputs
    if how == "VIEW3D_OT_rotate" and inputs.use_rotate_around_active:       # Blender's Orbit Around Selection
        if _state["pivot"] is None:                   # once per drag: nothing is edited meanwhile
            _state["pivot"] = (_selection_middle(context),)
        from bpy_extras.view3d_utils import location_3d_to_region_2d
        at_point = _state["pivot"][0]
        return location_3d_to_region_2d(region, rv, at_point) if at_point is not None else None
    if how == "VIEW3D_OT_rotate" and inputs.use_mouse_depth_navigate:
        return None                                   # about what was under the pointer
    if rv.view_perspective == "CAMERA" and sp.lock_camera and sp.camera:
        from bpy_extras.view3d_utils import location_3d_to_region_2d
        from mathutils import Vector
        return location_3d_to_region_2d(region, rv, sp.camera.matrix_world @ Vector((0, 0, -max(rv.view_distance, 0.01))))
    return region.width / 2, region.height / 2


def _selection_middle(context):
    """What Orbit Around Selection turns about: the middle of the selected objects' boxes, or of the selected points.
    With nothing selected Blender keeps the last such point, and before there was one it turns about the view's middle.
    None in modes where it is not worked out here, and with so much to go through that the drag would begin late."""
    from mathutils import Vector
    if context.mode == "OBJECT":
        chosen = context.selected_objects
        if len(chosen) > MOST_OBJECTS:
            _last[0] = False
            return None
        graph = context.evaluated_depsgraph_get()
        points = []
        for ob in (o.evaluated_get(graph) for o in chosen):
            points.append(ob.matrix_world @ (sum((Vector(c) for c in ob.bound_box), Vector()) / 8))
    elif context.mode == "EDIT_MESH":
        import bmesh
        meshes = [(ob, bmesh.from_edit_mesh(ob.data).verts) for ob in context.objects_in_mode_unique_data if ob.data.total_vert_sel]
        if sum(len(verts) for _ob, verts in meshes) > MOST_POINTS:
            _last[0] = False
            return None
        points = [ob.matrix_world @ v.co for ob, verts in meshes for v in verts if v.select]
    else:
        return None
    if points:
        _last[0] = tuple(sum(points, Vector()) / len(points))
    if _last[0] is False:                             # nothing selected now, and the last point was not worked out
        return None
    return Vector(_last[0]) if _last[0] else context.area.spaces.active.region_3d.view_location.copy()


def _draw_plus():
    context = bpy.context
    area = context.area
    how = _running(context.window) if area and context.region else None
    if how is None and time.monotonic() < _state["scroll"]:
        how = "SCROLL"
    if how is None:
        return
    me = area.as_pointer()
    if me != (_state["active"][0] if _state["active"] else _state["over"]):
        return
    at_point = centre(context, how)
    if at_point is None:
        return
    _state["plus"] = me
    _watch_on()                                       # begun by a key: takes the plus away at the end
    import gpu
    from . import tabs
    s = context.preferences.system.ui_scale
    x, y, arm, half = round(at_point[0]), round(at_point[1]), round(9 * s), max(1, round(s))
    gpu.state.blend_set("ALPHA")
    for grow, color in ((half, (0.0, 0.0, 0.0, 0.35)), (0, (1.0, 1.0, 1.0, 1.0))):      # an edge, seen on white too
        a, h = arm + grow, half + grow
        tabs._tris(tabs._rect(x - a, y - h, x + a, y + h), color)
        tabs._tris(tabs._rect(x - h, y + h, x + h, y + a) + tabs._rect(x - h, y - a, x + h, y - h), color)
    gpu.state.blend_set("NONE")


@bpy.app.handlers.persistent
def _loaded(_file):                                   # _last stays: Blender's own does too
    _state.update(hover=None, active=None, over=None, plus=None, scroll=0.0, pivot=None)


classes = (BLENDA4D_OT_view_nav_hover, BLENDA4D_OT_view_nav_press)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    for kind in ("HEADER", "TOOL_HEADER"):
        _handles.append((kind, bpy.types.SpaceView3D.draw_handler_add(_draw, (), kind, "POST_PIXEL")))
    _handles.append(("WINDOW", bpy.types.SpaceView3D.draw_handler_add(_draw_plus, (), "WINDOW", "POST_PIXEL")))
    bpy.app.handlers.load_post.append(_loaded)
    kc = bpy.context.window_manager.keyconfigs.addon
    if kc:                                            # where the icons' own press is: every area's moves pass here, so
        km = kc.keymaps.new(name="Screen Editing", space_type="EMPTY", region_type="WINDOW")      # leaving is seen too
        _keymaps.append((km, km.keymap_items.new(BLENDA4D_OT_view_nav_hover.bl_idname, "MOUSEMOVE", "ANY", head=True)))
        km = kc.keymaps.new(name="3D View", space_type="VIEW_3D")
        for key, alt in PRESSES:
            _keymaps.append((km, km.keymap_items.new(BLENDA4D_OT_view_nav_press.bl_idname, key, "PRESS", alt=alt, head=True)))
        for kind, held in SCROLLS:
            value = "PRESS" if kind.startswith("WHEEL") else "ANY"
            for mods in held:                         # Ctrl+Alt magnifies: no plus
                _keymaps.append((km, km.keymap_items.new(BLENDA4D_OT_view_nav_press.bl_idname, kind, value, head=True, **mods)))


def unregister():
    while _keymaps:
        km, kmi = _keymaps.pop()
        try:
            km.keymap_items.remove(kmi)
        except (ReferenceError, RuntimeError):
            pass
    if bpy.app.timers.is_registered(_watch):
        bpy.app.timers.unregister(_watch)
    if _loaded in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_loaded)
    while _handles:
        kind, h = _handles.pop()
        bpy.types.SpaceView3D.draw_handler_remove(h, kind)
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
    _state.update(hover=None, active=None, over=None, plus=None, scroll=0.0, pivot=None)
