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
PARTS = {"OBJECTS": ("OBJECTS", "OM_HEAD", "OM_BAR"), "ATTRIBUTES": ("ATTRIBUTES", "SPLIT"),
         "MATERIALS": ("MATERIALS", "MM_BAR"), "ASSETS": ("ASSETS", "AB_BAR"), "RENDER_QUEUE": ("RENDER_QUEUE",),
         "VARIATIONS": ("VARIATIONS",), "LAYERS": ("LAYERS",)}   # floating pages (floating.py)
OWNER = {part: name for name, parts in PARTS.items() for part in parts}
NAMES = {"OBJECTS": "Object Manager", "ATTRIBUTES": "Attribute Manager", "MATERIALS": "Material Manager",
         "ASSETS": "Asset Browser", "RENDER_QUEUE": "Render Queue", "VARIATIONS": "Variations", "LAYERS": "Layer Manager"}
COLUMN = {"OBJECTS": "OBJECTS", "ATTRIBUTES": "OBJECTS", "MATERIALS": "MATERIALS", "ASSETS": "ASSETS"}  # whose width
SHARED = ("OBJECTS", "ATTRIBUTES")       # one column, one above the other: only one of them can keep its height
CLOSABLE = ("MATERIALS", "ASSETS", "VARIATIONS", "LAYERS")   # a floating page's Close: a tab again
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
Drag: the whole group, with all its tabs (one tab moves by its page's menu icon)"""
    bl_idname = "blenda4d.grip"
    bl_label = "Grip"
    bl_options = {"INTERNAL"}

    def invoke(self, context, event):
        from . import dock, style
        win = context.window
        if win is None or not style.is_modern():
            return {"PASS_THROUGH"}
        x, y = event.mouse_x, event.mouse_y
        from . import viewtabs
        vt = viewtabs.hit(win, x, y)
        if vt is not None:                                 # the viewport's tab row: click a tab, or drag one away
            self.vtab, self.tab = vt[2], None
            self.which = vt[2]
            self.win, self.area, self.region = win, vt[0], vt[1]
            self.x, self.y, self.dragging = x, y, False
            context.window_manager.modal_handler_add(self)
            return {"RUNNING_MODAL"}
        self.vtab = None
        from . import tabmenu
        m = tabmenu.menu_icon_hit(win, x, y)
        if m is not None:                                  # a panel's menu icon: its grip (the viewport: its own menu)
            area, kind = m
            if kind == "VIEW":                             # its menu opens on release, as the grip's: a press that
                self.view_area, self.tab, self.which = area, None, None   # opens it lets the release pick its first item
                self.win, self.area, self.region = win, area, None
                self.x, self.y, self.dragging = x, y, False
                context.window_manager.modal_handler_add(self)
                return {"RUNNING_MODAL"}
            from . import tabs
            shown = tabs.page(area)
            self.region = next((r for r in area.regions if r.type == "WINDOW"), None)
            row = tabs._rows.get(self.region.as_pointer()) if self.region is not None else None
            if row is not None and shown in row[1]:        # the page's handle (Joseph): a drag moves the tab shown
                self.tab, self.which = (row[0], shown), shown
            else:
                self.tab, self.which = None, shown if dock.movable(shown) else manager(area)
            self.icon = True                               # a click opens the grip's menu, not the tab
            self.win, self.area = win, area
            self.x, self.y, self.dragging = x, y, False
            context.window_manager.modal_handler_add(self)
            return {"RUNNING_MODAL"}
        for area in win.screen.areas:
            if not (area.x <= x < area.x + area.width and area.y <= y < area.y + area.height) or manager(area) is None:
                continue
            region = next((r for r in area.regions if r.type == "WINDOW"), None)
            if region is None or region.as_pointer() not in _drawn:
                return {"PASS_THROUGH"}
            from . import tabs
            tab = tabs.tab_at(region, x - region.x, y - region.y) if tabs._rows.get(region.as_pointer()) else None
            if tab is None and not _hit(region, x, y):
                return {"PASS_THROUGH"}
            self.tab = (tabs._rows[region.as_pointer()][0], tab) if tab else None   # a press on a tab: click or drag it
            shown = tab or tabs.page(area)
            # Joseph: "if you mean an individual tab then the hamburger if you mean a group of tabs then the gripper".
            # A tab pressed moves that tab; the grip moves the whole group (the manager with all its tabs). A page split
            # off under the Attribute Manager is a group of its own.
            group = shown if roles.role(area) == "SPLIT" else manager(area)
            self.which = tab if tab else group
            self.win, self.area, self.region = win, area, region
            self.x, self.y, self.dragging = x, y, False
            context.window_manager.modal_handler_add(self)
            return {"RUNNING_MODAL"}
        return {"PASS_THROUGH"}

    def _menu(self, context):
        with context.temp_override(window=self.win, area=self.area, region=self.region):
            bpy.ops.wm.call_menu(name="BLENDA4D_MT_grip")

    def _open_space(self, event):
        """Let go away from every edge and outside the panel it came from (Joseph: "Grab it and drag it out into open
        space. Don't allow it to connect near another edge")."""
        a = self.area
        try:
            inside = a.x <= event.mouse_x < a.x + a.width and a.y <= event.mouse_y < a.y + a.height
        except ReferenceError:
            inside = False
        return not inside

    def _float(self, name):
        """Dropped in open space: it floats as a window of its own ("Let it float"). A group with tabs stays (one
        floating window holds one manager)."""
        from . import floating, layouts, tabs
        if self.vtab or not name or not floating.can_undock(name) or layouts.locked():
            return False
        if not self.tab and tabs.groups(self.win).get(name):
            return False
        a = self.area                                      # it opens where it was let go, about the size it had
        from .floatmove import ratio
        r = ratio(self.win)                                # the pointer and areas in pixels, the window in screen units
        floating.place_next(name, self.win.x + self._at[0] / r, self.win.y + self._at[1] / r, a.width / r, a.height / r)
        return floating.undock(self.win, name)

    def modal(self, context, event):
        from . import dock
        if event.type == "MOUSEMOVE":
            from . import viewtabs
            can = True if self.vtab else dock.movable(self.which) or bool(self.tab)   # every tab moves along its row
            from . import floating, floatmove
            afloat = floating.is_float(self.win)               # a floating panel: its handle moves its window (Joseph)
            if afloat:
                can = self.vtab is None and floating.can_undock(self.which)
            if not self.dragging and can and (afloat or not self.tab or self.tab[1] == self.which) \
                    and abs(event.mouse_x - self.x) + abs(event.mouse_y - self.y) >= dock.START:
                self.dragging = True
                if afloat:
                    floatmove.begin(self.win, self.which, self.x, self.y)
                else:
                    dock.drag_begin(self.win, self.which)
            if self.dragging:
                if afloat:
                    floatmove.to(event.mouse_x, event.mouse_y)
                else:
                    dock.drag_to(self.win, event.mouse_x, event.mouse_y)
        elif event.type == "LEFTMOUSE" and event.value == "RELEASE":
            if not self.dragging:                          # a click: on a tab, its page; on the grip, the menu
                if getattr(self, "view_area", None) is not None:
                    from . import tabmenu
                    tabmenu.view_menu(context, self.view_area)
                elif self.vtab:
                    from . import viewtabs
                    viewtabs.click(self.win, self.area, self.vtab)
                elif self.tab and not getattr(self, "icon", False):
                    from . import tabs
                    tabs.pick(self.win, *self.tab)
                else:
                    self._menu(context)
                return {"FINISHED"}
            from . import floatmove
            if floatmove.moving():                         # a floating window let go: docked on a band, else it stays
                floatmove.end()
                return {"FINISHED"}
            name, hit = dock.drag_end(self.win)
            if hit and dock.drop(self.win, name, hit):
                return {"FINISHED"}
            self._at = (event.mouse_x, event.mouse_y)
            if hit is None and self._open_space(event) and self._float(name):
                return {"FINISHED"}
            return {"CANCELLED"}
        elif event.type in {"ESC", "RIGHTMOUSE"}:
            from . import floatmove
            if floatmove.moving():
                floatmove.cancel()
            elif self.dragging:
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
        from . import floating
        layout.label(text=NAMES[name])
        afloat = floating.is_float(context.window)
        if afloat:                                         # a floating manager (floating.py): back into the layout
            layout.operator("blenda4d.panel_dock")
        else:
            layout.operator("blenda4d.panel_undock")
        layout.operator("blenda4d.panel_close").name = name
        if roles.role(context.area) == "SPLIT":            # a page split off under the Attribute Manager (splitpage.py)
            layout.operator("blenda4d.split_back")
        else:
            layout.operator("blenda4d.panel_make_tab")
        _tab_moves(layout, context)
        layout.separator()
        layout.operator("blenda4d.panel_fill", text="Fill Window")
        if name not in COLUMN or afloat:                   # the Render Queue, or a floating manager: no column here
            return
        layout.separator()
        layout.operator("blenda4d.panel_fixed", text="Fixed Width", icon="CHECKBOX_HLT" if width_fixed(context, COLUMN[name])
                        else "CHECKBOX_DEHLT").what = "w:" + COLUMN[name]
        if name in SHARED:
            layout.operator("blenda4d.panel_fixed", text="Fixed Height",
                            icon="CHECKBOX_HLT" if height_fixed() == name else "CHECKBOX_DEHLT").what = "h:" + name


def _tab_moves(layout, context):
    """The page shown, when it is one of several tabs: Move Left, Move Right, Split Below (tabmenu.py)."""
    from . import splitpage, tabmenu, tabs
    region = next((r for r in context.area.regions if r.type == "WINDOW"), None) if context.area else None
    row = tabs._rows.get(region.as_pointer()) if region is not None else None
    name = tabs.page(context.area) if context.area else None
    if row is None or name not in row[1] or len(row[1]) < 2:
        return
    tabmenu._for.clear()
    tabmenu._for.update(name=name, row=row[0])
    names = list(row[1])
    i = names.index(name)
    layout.separator()
    col = layout.column()
    col.enabled = i > 0
    col.operator("blenda4d.tab_move", text="Move Tab Left", icon="TRIA_LEFT").step = -1
    col = layout.column()
    col.enabled = i < len(names) - 1
    col.operator("blenda4d.tab_move", text="Move Tab Right", icon="TRIA_RIGHT").step = 1
    if splitpage.can_split(context.window, row[0], name):
        layout.operator("blenda4d.tab_split", text="Split Below")


def _queue_tab(context):
    from . import tabs
    main = next((w for w in context.window_manager.windows if roles.areas(w.screen, "OBJECTS")), None)
    return main is not None and "RENDER_QUEUE" in tabs.view_tabs(main)


def _shown(area):
    """The manager whose page this area shows: a guest's when its tab is picked (tabs.py)."""
    from . import tabs
    return tabs.page(area) if area is not None else None


class BLENDA4D_OT_panel_undock(bpy.types.Operator):
    """Take this out of the layout into a window of its own (floating.py)"""
    bl_idname = "blenda4d.panel_undock"
    bl_label = "Undock"

    @classmethod
    def poll(cls, context):
        from . import floating, layouts
        if manager(context.area) == "RENDER_QUEUE":
            if _queue_tab(context):
                return True
            cls.poll_message_set("The Render Queue has a window of its own already")
            return False
        if floating.is_float(context.window):
            return False
        if roles.role(context.area) == "SPLIT":                # a page split off under the Attribute Manager
            cls.poll_message_set("Make it a tab again first")
            return False
        if not floating.can_undock(_shown(context.area)):
            cls.poll_message_set("The Object and Attribute Managers stay in the layout; their tabs can float")
            return False
        if layouts.locked():
            cls.poll_message_set("The layout is locked")
            return False
        return True

    def execute(self, context):
        if manager(context.area) == "RENDER_QUEUE":
            from . import render_queue
            render_queue.undock(context)
            return {"FINISHED"}
        from . import floating
        return {"FINISHED"} if floating.undock(context.window, _shown(context.area)) else {"CANCELLED"}


class BLENDA4D_OT_panel_dock(bpy.types.Operator):
    """Put this back into the layout, where it was docked; its window closes"""
    bl_idname = "blenda4d.panel_dock"
    bl_label = "Dock"

    @classmethod
    def poll(cls, context):
        from . import floating
        return floating.is_float(context.window) and manager(context.area) in floating.NAMES

    def execute(self, context):
        from . import floating
        floating.dock(manager(context.area))
        return {"FINISHED"}


class BLENDA4D_OT_panel_make_tab(bpy.types.Operator):
    """Make this a tab beside Render Settings and Render Viewer, in the viewport's place.
For the managers: drag the grip onto another manager's title row"""
    bl_idname = "blenda4d.panel_make_tab"
    bl_label = "Make Tab"

    @classmethod
    def poll(cls, context):
        if manager(context.area) == "RENDER_QUEUE" and not _queue_tab(context):
            return True
        cls.poll_message_set("Drag the grip onto another manager's title row to make it a tab there")
        return False

    def execute(self, context):
        from . import render_queue
        return {"FINISHED"} if render_queue.make_tab(context) else {"CANCELLED"}


class BLENDA4D_OT_panel_close(bpy.types.Operator):
    """Close this manager"""
    bl_idname = "blenda4d.panel_close"
    bl_label = "Close"
    name: bpy.props.StringProperty(options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        name = manager(context.area)
        if name == "RENDER_QUEUE":
            return True
        if name is not None and name not in CLOSABLE:
            cls.poll_message_set("Every layout has the Object and Attribute Managers; arranging them freely is coming")
            return False
        return True

    def execute(self, context):
        from . import build, layouts
        name = self.name or manager(context.area)
        if name == "RENDER_QUEUE":                         # its window closes, or as a tab the viewport comes back
            from . import render_queue, render_settings
            render_queue._close_window()
            render_settings.show_view(context.window.screen)
            return {"FINISHED"}
        from . import floating
        if floating.is_float(context.window):              # a floating manager: its window closes
            floating.close(name)
            return {"FINISHED"}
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
        _keys.append((km, km.keymap_items.new("blenda4d.tab_context", "RIGHTMOUSE", "PRESS")))   # a tab's menu (tabmenu.py)
        # the Properties editor's own right-click menu comes before the Window's: the managers' tab rows need it there
        km = kc.keymaps.new(name="Property Editor", space_type="PROPERTIES")
        _keys.append((km, km.keymap_items.new("blenda4d.tab_context", "RIGHTMOUSE", "PRESS")))
    elif not want and _keys:
        _drop_keys()


def _drop_keys():
    for km, kmi in _keys:
        try:
            km.keymap_items.remove(kmi)
        except (ReferenceError, RuntimeError):
            pass
    _keys.clear()


classes = (BLENDA4D_MT_grip, BLENDA4D_OT_grip, BLENDA4D_OT_panel_undock, BLENDA4D_OT_panel_dock, BLENDA4D_OT_panel_make_tab, BLENDA4D_OT_panel_close,
           BLENDA4D_OT_panel_fill, BLENDA4D_OT_panel_fixed)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    from . import floating, splitpage, tabmenu
    floating.register()
    splitpage.register()
    tabmenu.register()
    if not bpy.app.background:
        bpy.app.timers.register(lambda: refresh() and None, first_interval=1.0)


def unregister():
    _drop_keys()
    from . import floating, splitpage, tabmenu
    tabmenu.unregister()
    splitpage.unregister()
    floating.unregister()
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
