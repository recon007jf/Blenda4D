# SPDX-License-Identifier: GPL-3.0-or-later
"""Modern: the grip at the top left of every manager, and its menu.

Clicking the grip opens a menu for that manager: Undock, Close, Make Tab, Fill Window and Fixed Width / Fixed Height.
Fill Window (also Ctrl+Tab over any panel) shows only that manager, filling the window; doing it again brings the layout
back. Fixed Width and Fixed Height say which managers keep their size when the window changes size (keepsize.py does the
keeping): the columns keep their width unless told otherwise, and one of the Object and Attribute Managers, which share
a column, can keep its height while the other takes what is gained or lost.

Dragging the grip of the Material Manager or the Asset Browser docks it on the viewport's other side (dock.py).
Undock and Make Tab are in the menu already and greyed out: floating managers and tab groups come next (MODERN_UI.md).
Classic has no grip and none of this changes it: the settings below are the ones Blenda always had until they are
changed in the grip's menu."""
import bpy

from . import roles

# each manager is one or more areas (roles.py): the area its rows are in comes first
PARTS = {"OBJECTS": ("OBJECTS", "OM_HEAD", "OM_BAR"), "ATTRIBUTES": ("ATTRIBUTES",),
         "MATERIALS": ("MATERIALS", "MM_BAR"), "ASSETS": ("ASSETS", "AB_BAR")}
OWNER = {part: name for name, parts in PARTS.items() for part in parts}
NAMES = {"OBJECTS": "Object Manager", "ATTRIBUTES": "Attribute Manager", "MATERIALS": "Material Manager",
         "ASSETS": "Asset Browser"}
COLUMN = {"OBJECTS": "OBJECTS", "ATTRIBUTES": "OBJECTS", "MATERIALS": "MATERIALS", "ASSETS": "ASSETS"}  # whose width
SHARED = ("OBJECTS", "ATTRIBUTES")       # one column, one above the other: only one of them can keep its height
CLOSABLE = ("MATERIALS", "ASSETS")
KEY = "b4d_fixed"                        # on the workspace: {"w:OBJECTS": 0, "h:ATTRIBUTES": 1}, only what was changed
_keys = []
_drawn = {}                              # region -> pixels from its left edge to the grip (the tools column's, in the Asset Browser)


def manager(area):
    """The manager an area is part of, or None."""
    return OWNER.get(roles.role(area))


def _workspace(context=None):
    ctx = context or bpy.context
    win = getattr(ctx, "window", None)
    return getattr(win, "workspace", None) if win else getattr(ctx, "workspace", None)


def _store(context=None):
    ws = _workspace(context)
    return ws.get(KEY, {}) if ws is not None else {}


def width_fixed(screen_or_context, column):
    """Does this column keep its width when the window changes size? Yes, unless Fixed Width was turned off."""
    return bool(_store().get("w:" + column, 1))


def height_fixed():
    """The manager of the shared column that keeps its height, or None."""
    st = _store()
    return next((n for n in SHARED if st.get("h:" + n)), None)


def _set(context, key, value):
    ws = _workspace(context)
    if ws is None:
        return
    st = dict(ws.get(KEY, {}))
    st[key] = int(value)
    ws[KEY] = st


# --- the grip ---------------------------------------------------------------------------------------------------------
def draw(layout, context):
    """The grip, first in a manager's title row, apart from its tabs: the row to put the title in after it. Modern only:
    Classic draws nothing and gets None."""
    from . import style
    if not style.is_modern() or manager(context.area) is None:
        return None
    p = style._icons().get("grip")
    region = context.region
    unit = 20 * context.preferences.system.ui_scale     # one row's height in pixels
    from . import toolcol
    inset = toolcol.inset(context) if region is not None else 0
    inset += 10 * context.preferences.system.ui_scale if inset else 0     # toolcol.beside's gap
    share = (unit * 1.35) / max((region.width - inset) if region else 300, 1)
    sp = layout.split(factor=min(0.3, share), align=False)   # beside a title or a row of tabs
    # not a button: a button acts only on release, and the grip is also dragged (dock.py). The press is taken by
    # BLENDA4D_OT_grip from the window's keys, over the spot this is drawn in
    sp.label(text="", icon_value=p.icon_id if p is not None else 0)
    if region is not None:
        _drawn[region.as_pointer()] = inset
    return sp.row()


def _hit(region, x, y):
    """Is window pixel x, y on the grip drawn at the top left of this region?"""
    s = bpy.context.preferences.system.ui_scale
    unit = 20 * s
    left = region.x + _drawn.get(region.as_pointer(), 0)
    w = min((region.width - (left - region.x)) * 0.3, unit * 1.35)
    top = region.y + region.height
    return left <= x <= left + w + 2 * s and top - unit - 10 * s <= y <= top


class BLENDA4D_OT_grip(bpy.types.Operator):
    """Click: Undock, Close, Make Tab, Fill Window, Fixed Width / Height for this manager.
Drag (Material Manager, Asset Browser): to the viewport's other side"""
    bl_idname = "blenda4d.grip"
    bl_label = "Grip"
    bl_options = {"INTERNAL"}

    def invoke(self, context, event):
        from . import style
        win = context.window
        if win is None or not style.is_modern():
            return {"PASS_THROUGH"}
        x, y = event.mouse_x, event.mouse_y
        for area in win.screen.areas:
            if not (area.x <= x < area.x + area.width and area.y <= y < area.y + area.height) or manager(area) is None:
                continue
            region = next((r for r in area.regions if r.type == "WINDOW"), None)
            if region is None or region.as_pointer() not in _drawn or not _hit(region, x, y):
                return {"PASS_THROUGH"}
            self.which, self.win, self.area, self.region = manager(area), win, area, region
            self.x, self.y, self.dragging = x, y, False
            context.window_manager.modal_handler_add(self)
            return {"RUNNING_MODAL"}
        return {"PASS_THROUGH"}

    def _menu(self, context):
        with context.temp_override(window=self.win, area=self.area, region=self.region):
            bpy.ops.wm.call_menu(name="BLENDA4D_MT_grip")

    def modal(self, context, event):
        from . import dock
        if event.type == "MOUSEMOVE":
            if not self.dragging and dock.movable(self.which) and abs(event.mouse_x - self.x) + abs(event.mouse_y - self.y) >= dock.START:
                self.dragging = True
                dock.drag_begin(self.win, self.which)
            if self.dragging:
                dock.drag_to(self.win, event.mouse_x, event.mouse_y)
        elif event.type == "LEFTMOUSE" and event.value == "RELEASE":
            if not self.dragging:                          # a click: the menu, over the panel it was pressed in
                self._menu(context)
                return {"FINISHED"}
            name, where = dock.drag_end(self.win)
            if where and dock.move(self.win, name, where):
                return {"FINISHED"}
            return {"CANCELLED"}
        elif event.type in {"ESC", "RIGHTMOUSE"}:
            if self.dragging:
                dock.drag_end(self.win)
            return {"CANCELLED"}
        return {"RUNNING_MODAL"}


class BLENDA4D_MT_grip(bpy.types.Menu):
    bl_label = "Manager"

    def draw(self, context):
        layout = self.layout
        name = manager(context.area)
        if name is None:
            return
        layout.label(text=NAMES[name])
        layout.operator("blenda4d.panel_undock")
        layout.operator("blenda4d.panel_close").name = name
        layout.operator("blenda4d.panel_make_tab")
        layout.separator()
        layout.operator("blenda4d.panel_fill", text="Fill Window")
        layout.separator()
        layout.operator("blenda4d.panel_fixed", text="Fixed Width", icon="CHECKBOX_HLT" if width_fixed(context, COLUMN[name])
                        else "CHECKBOX_DEHLT").what = "w:" + COLUMN[name]
        if name in SHARED:
            layout.operator("blenda4d.panel_fixed", text="Fixed Height",
                            icon="CHECKBOX_HLT" if height_fixed() == name else "CHECKBOX_DEHLT").what = "h:" + name


class _Later:
    """A menu entry that is not working yet: greyed out, saying why."""
    @classmethod
    def poll(cls, context):
        cls.poll_message_set(cls.why)
        return False

    def execute(self, context):
        return {"CANCELLED"}


class BLENDA4D_OT_panel_undock(_Later, bpy.types.Operator):
    """Take this manager out of the layout into a window of its own"""
    bl_idname = "blenda4d.panel_undock"
    bl_label = "Undock"
    why = "Floating managers are coming next"


class BLENDA4D_OT_panel_make_tab(_Later, bpy.types.Operator):
    """Turn this manager into a tab that can be grouped with other managers"""
    bl_idname = "blenda4d.panel_make_tab"
    bl_label = "Make Tab"
    why = "Tab groups are coming after floating managers"


class BLENDA4D_OT_panel_close(bpy.types.Operator):
    """Close this manager"""
    bl_idname = "blenda4d.panel_close"
    bl_label = "Close"
    name: bpy.props.StringProperty(options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        name = manager(context.area)
        if name is not None and name not in CLOSABLE:
            cls.poll_message_set("Every layout has the Object and Attribute Managers; arranging them freely is coming")
            return False
        return True

    def execute(self, context):
        from . import build, layouts
        name = self.name or manager(context.area)
        if name not in CLOSABLE or not roles.areas(context.window.screen, name):
            return {"CANCELLED"}
        if layouts.locked():
            self.report({"INFO"}, "The layout is locked")
            return {"CANCELLED"}
        build.toggle(context.window, name, False)
        return {"FINISHED"}


class BLENDA4D_OT_panel_fill(bpy.types.Operator):
    """Show only this panel, filling the window. Again (or Ctrl+Tab) brings the layout back"""
    bl_idname = "blenda4d.panel_fill"
    bl_label = "Fill Window"

    @classmethod
    def poll(cls, context):
        return context.window is not None

    def invoke(self, context, event):
        return self._fill(context, self._under(context, event.mouse_x, event.mouse_y))

    def execute(self, context):
        return self._fill(context, context.area)

    @staticmethod
    def _under(context, x, y):
        """The panel under the mouse: a key pressed over the window can come with another (one of Blender's bars)."""
        return next((a for a in context.window.screen.areas
                     if a.x <= x < a.x + a.width and a.y <= y < a.y + a.height), None) or context.area

    def _fill(self, context, here):
        win, screen = context.window, context.window.screen
        if here is None:
            return {"CANCELLED"}
        if screen.show_fullscreen:                       # filled now: back to the layout
            area = here
        else:
            name = manager(here)
            area = roles.areas(screen, PARTS[name][0])[0] if name and roles.areas(screen, PARTS[name][0]) else here
            if roles.role(area) is not None and manager(area) is None:
                return {"CANCELLED"}                     # a strip (the command bar, tabs): nothing to fill with
        region = next((r for r in area.regions if r.type == "WINDOW"), None)
        with context.temp_override(window=win, screen=screen, area=area, region=region):
            bpy.ops.screen.screen_full_area(use_hide_panels=False)
        return {"FINISHED"}


class BLENDA4D_OT_panel_fixed(bpy.types.Operator):
    """Keep this size when the window changes size, or let it change with the window"""
    bl_idname = "blenda4d.panel_fixed"
    bl_label = "Fixed Size"
    what: bpy.props.StringProperty(options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, properties):
        if properties.what.startswith("w:"):
            return "Keep this column's width when the window changes size"
        return "Keep this manager's height when the window changes size: the other manager in the column changes instead"

    def execute(self, context):
        kind, _sep, name = self.what.partition(":")
        if kind == "w":
            _set(context, self.what, not width_fixed(context, name))
        elif name in SHARED:
            on = height_fixed() != name
            for other in SHARED:
                _set(context, "h:" + other, on and other == name)
        else:
            return {"CANCELLED"}
        return {"FINISHED"}


def refresh():
    """Ctrl+Tab fills the window with the panel under the cursor, and a press on a grip is its click or drag: only
    while Modern is on (style.apply calls this)."""
    from . import style
    want = style.is_modern() and not bpy.app.background
    if want and not _keys:
        kc = bpy.context.window_manager.keyconfigs.addon
        if kc is None:
            return
        km = kc.keymaps.new(name="Window", space_type="EMPTY")
        _keys.append((km, km.keymap_items.new("blenda4d.panel_fill", "TAB", "PRESS", ctrl=True)))
        _keys.append((km, km.keymap_items.new("blenda4d.grip", "LEFTMOUSE", "PRESS")))   # a click or a drag on a grip
    elif not want and _keys:
        _drop_keys()


def _drop_keys():
    for km, kmi in _keys:
        try:
            km.keymap_items.remove(kmi)
        except (ReferenceError, RuntimeError):
            pass
    _keys.clear()


classes = (BLENDA4D_MT_grip, BLENDA4D_OT_grip, BLENDA4D_OT_panel_undock, BLENDA4D_OT_panel_make_tab, BLENDA4D_OT_panel_close,
           BLENDA4D_OT_panel_fill, BLENDA4D_OT_panel_fixed)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    if not bpy.app.background:
        bpy.app.timers.register(lambda: refresh() and None, first_interval=1.0)


def unregister():
    _drop_keys()
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
