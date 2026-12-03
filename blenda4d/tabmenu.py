# SPDX-License-Identifier: GPL-3.0-or-later
"""Modern: every tab and every panel's menu icon (the three lines at the start of its menu row) is a handle (Joseph).

- A tab: drag it along its row to put it elsewhere in the row (over another tab's left half: in front of it, its right
  half: after it, as Cinema 4D does), or anywhere a manager can go (dock.py). Right-click it: Move Left, Move Right,
  Undock, Split Below, Own Column, Make Tab, whichever fit that tab.
- A panel's menu icon: the same as its grip (grip.py), a click or right-click opens the grip's menu and a drag moves
  the panel. The viewport's opens the viewport's own menu: New View Window (a 3D view in a window of its own, as
  Cinema 4D's New View Panel), Four Views, Fill Window.

Where a press lands is worked out from where these are drawn (tabs.tab_rects, viewtabs.rects, the rows' layout)."""
import bpy

from . import roles

_for = {}                                             # what the open menu is about: {"name", "row", "window"}


# --- where a press lands --------------------------------------------------------------------------------------------------
def tab_hit(window, x, y):
    """(area, region, row key, tab name) for a manager's or the viewport's tab under window pixels x, y, or None."""
    from . import tabs, viewtabs
    vt = viewtabs.hit(window, x, y)
    if vt is not None:
        return vt[0], vt[1], "VIEW", vt[2]
    for a in window.screen.areas:
        if not (a.x <= x < a.x + a.width and a.y <= y < a.y + a.height):
            continue
        r = next((r for r in a.regions if r.type == "WINDOW"), None)
        got = tabs._rows.get(r.as_pointer()) if r is not None else None
        if got is None:
            continue
        name = tabs.tab_at(r, x - r.x, y - r.y)
        if name is not None:
            return a, r, got[0], name
    return None


def menu_icon_hit(window, x, y):
    """(area, "MANAGER" / "VIEW") when window pixels x, y are on a panel's menu icon, or None."""
    from . import grip, tabs
    s = bpy.context.preferences.system.ui_scale
    unit = 20 * s
    for a in window.screen.areas:
        if not (a.x <= x < a.x + a.width and a.y <= y < a.y + a.height):
            continue
        for r in a.regions:
            if not (r.x <= x < r.x + r.width and r.y <= y < r.y + r.height):
                continue
            if a.type == "VIEW_3D" and r.type in ("HEADER", "TOOL_HEADER"):
                from . import viewtabs
                if r.as_pointer() not in viewtabs._rows and x - r.x <= unit * 1.4:   # not the tab row: its menu row
                    return a, "VIEW"
            elif r.type == "WINDOW" and grip.manager(a) is not None and r.as_pointer() in tabs._rows:
                rs = tabs.tab_rects(r)
                if not rs:
                    continue
                left = r.x + grip._drawn.get(r.as_pointer(), 0)
                below = r.y + rs[0][2]                     # the menu row is the first under the tab row
                if left <= x <= left + unit * 1.4 and below - unit * 1.35 <= y < below:
                    return a, "MANAGER"
    return None


# --- the tab's menu --------------------------------------------------------------------------------------------------------
def _names(window, row):
    """The tabs of this row as they stand now."""
    from . import tabs, viewtabs
    if row == "VIEW":
        return viewtabs.names(window)
    for a in roles.areas(window.screen, row):
        r = next((r for r in a.regions if r.type == "WINDOW"), None)
        got = tabs._rows.get(r.as_pointer()) if r is not None else None
        if got is not None:
            return list(got[1])
    return []


class BLENDA4D_MT_tab(bpy.types.Menu):
    bl_label = "Tab"

    def draw(self, context):
        from . import dock, floating, splitpage, tabs, viewtabs
        layout = self.layout
        name, row, win = _for.get("name"), _for.get("row"), context.window
        if name is None:
            return
        titles = dict(tabs.TITLES, VIEW="View", PV="Render Viewer")
        layout.label(text=titles.get(name, name))
        names = _names(win, row)
        i = names.index(name) if name in names else -1
        col = layout.column()
        col.enabled = i > 0
        col.operator("blenda4d.tab_move", text="Move Left", icon="TRIA_LEFT").step = -1
        col = layout.column()
        col.enabled = 0 <= i < len(names) - 1
        col.operator("blenda4d.tab_move", text="Move Right", icon="TRIA_RIGHT").step = 1
        if row == splitpage.ROLE:
            layout.separator()
            layout.operator("blenda4d.split_back")
            return
        layout.separator()
        if name in floating.NAMES or name in ("RENDER_QUEUE", "PV"):
            layout.operator("blenda4d.tab_undock", text="Undock")
        if splitpage.can_split(win, row, name):
            layout.operator("blenda4d.tab_split", text="Split Below")
        if name in dock.HOME and tabs.host_of(win, name):
            layout.operator("blenda4d.tab_column", text="Own Column")
        if row == "VIEW" and name in viewtabs.GUESTS:
            layout.label(text="Drag it onto a manager's tab row to make it a tab there")


def _menu(context, name, row, area, region):
    _for.clear()
    _for.update(name=name, row=row)
    with context.temp_override(area=area, region=region):
        bpy.ops.wm.call_menu(name=BLENDA4D_MT_tab.__name__)


class BLENDA4D_OT_tab_move(bpy.types.Operator):
    """Move this tab one place along its row"""
    bl_idname = "blenda4d.tab_move"
    bl_label = "Move Tab"
    bl_options = {"INTERNAL"}
    step: bpy.props.IntProperty(default=1, options={"SKIP_SAVE"})

    def execute(self, context):
        from . import tabs
        name, row, win = _for.get("name"), _for.get("row"), context.window
        names = _names(win, row)
        if name not in names:
            return {"CANCELLED"}
        i = names.index(name) + self.step
        if not 0 <= i < len(names):
            return {"CANCELLED"}
        rest = [n for n in names if n != name]
        before = rest[i] if i < len(rest) else None
        tabs.reorder(win, row, names, name, before)
        for a in win.screen.areas:
            a.tag_redraw()
        return {"FINISHED"}


class BLENDA4D_OT_tab_undock(bpy.types.Operator):
    """Take this tab out into a window of its own"""
    bl_idname = "blenda4d.tab_undock"
    bl_label = "Undock"
    bl_options = {"INTERNAL"}

    def execute(self, context):
        from . import floating, layouts
        name, win = _for.get("name"), context.window
        if layouts.locked():
            self.report({"INFO"}, "The layout is locked")
            return {"CANCELLED"}
        if name in floating.NAMES:
            return {"FINISHED"} if floating.undock(win, name) else {"CANCELLED"}
        if name == "RENDER_QUEUE":
            from . import render_queue, tabs
            tabs.remove(win, "RENDER_QUEUE")
            render_queue.undock(context)
            return {"FINISHED"}
        if name == "PV":
            from . import dock
            return {"FINISHED"} if dock.drop(win, "PV", (None, "WINDOW")) else {"CANCELLED"}
        return {"CANCELLED"}


class BLENDA4D_OT_tab_split(bpy.types.Operator):
    """Give this page a section of its own under its manager; drag the line between them to size it"""
    bl_idname = "blenda4d.tab_split"
    bl_label = "Split Below"
    bl_options = {"INTERNAL"}

    def execute(self, context):
        from . import splitpage
        return {"FINISHED"} if splitpage.make(context.window, _for.get("row"), _for.get("name"), 0.4) else {"CANCELLED"}


class BLENDA4D_OT_tab_column(bpy.types.Operator):
    """No longer a tab: a column of its own beside the viewport, where it was docked"""
    bl_idname = "blenda4d.tab_column"
    bl_label = "Own Column"
    bl_options = {"INTERNAL"}

    def execute(self, context):
        from . import build, dock, layouts, tabs
        name, win = _for.get("name"), context.window
        if name not in dock.HOME or layouts.locked() or build.busy():
            return {"CANCELLED"}
        tabs.remove(win, name)
        build.run_steps(build.column_steps(win, name, True))
        return {"FINISHED"}


# --- the viewport's menu icon ------------------------------------------------------------------------------------------------
class BLENDA4D_MT_view_grip(bpy.types.Menu):
    bl_label = "View Panel"

    def draw(self, context):
        layout = self.layout
        layout.label(text="View Panel")
        layout.operator("blenda4d.view_window", icon="WINDOW")
        four = sum(a.type == "VIEW_3D" for a in context.screen.areas) > 1
        layout.operator("blenda4d.quad_view", text="One View" if four else "Four Views",
                        icon="FULLSCREEN_EXIT" if four else "FULLSCREEN_ENTER")
        layout.operator("blenda4d.panel_fill", text="Fill Window")


class BLENDA4D_OT_view_window(bpy.types.Operator):
    """A 3D view in a window of its own, as Cinema 4D's New View Panel: place it anywhere, on another screen too"""
    bl_idname = "blenda4d.view_window"
    bl_label = "New View Window"

    def execute(self, context):
        wm, win = context.window_manager, context.window
        before = {w.as_pointer() for w in wm.windows}
        big = max(win.screen.areas, key=lambda a: a.width * a.height)
        with context.temp_override(window=win, screen=win.screen, area=big):
            bpy.ops.screen.drivers_editor_show("INVOKE_DEFAULT")
        new = next((w for w in wm.windows if w.as_pointer() not in before), None)
        if new is None:
            return {"CANCELLED"}
        area = new.screen.areas[0]
        area.type = "VIEW_3D"
        v3d = area.spaces.active
        v3d.show_region_toolbar = v3d.show_region_ui = v3d.show_region_tool_header = False   # one menu row
        v3d.show_gizmo_navigate = False
        return {"FINISHED"}


def view_menu(context, area):
    region = next((r for r in area.regions if r.type == "WINDOW"), None)
    with context.temp_override(area=area, region=region):
        bpy.ops.wm.call_menu(name=BLENDA4D_MT_view_grip.__name__)


# --- a right-click on a tab or a menu icon -------------------------------------------------------------------------------------
class BLENDA4D_OT_tab_context(bpy.types.Operator):
    """Right-click on a tab or a panel's menu icon: its menu"""
    bl_idname = "blenda4d.tab_context"
    bl_label = "Tab Menu"
    bl_options = {"INTERNAL"}

    def invoke(self, context, event):
        from . import style
        win = context.window
        if win is None or not style.is_modern():
            return {"PASS_THROUGH"}
        x, y = event.mouse_x, event.mouse_y
        got = tab_hit(win, x, y)
        if got is not None:
            _menu(context, got[3], got[2], got[0], got[1])
            return {"FINISHED"}
        m = menu_icon_hit(win, x, y)
        if m is None:
            return {"PASS_THROUGH"}
        area, kind = m
        if kind == "VIEW":
            view_menu(context, area)
        else:
            region = next((r for r in area.regions if r.type == "WINDOW"), None)
            with context.temp_override(area=area, region=region):
                bpy.ops.wm.call_menu(name="BLENDA4D_MT_grip")
        return {"FINISHED"}


classes = (BLENDA4D_MT_tab, BLENDA4D_OT_tab_move, BLENDA4D_OT_tab_undock, BLENDA4D_OT_tab_split, BLENDA4D_OT_tab_column,
           BLENDA4D_MT_view_grip, BLENDA4D_OT_view_window, BLENDA4D_OT_tab_context)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
