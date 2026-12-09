# SPDX-License-Identifier: GPL-3.0-or-later
"""Modern: a manager split in two. Drag one of the Attribute Manager's tabs (Variations, Layers, or a manager grouped
there) down into its lower part and let go: that page gets a section of its own under the Attribute Manager, as high as
where you let go. The line between them moves like any panel edge, so the page can take a quarter of the column or
most of it. Drag the page's tab back onto the Attribute Manager's tab row (or its grip's Make Tab) and it is a tab again.

The split is kept on the workspace (KEY): saved with the file and with each layout (layouts.ARRANGE), and every build
of the layout puts it back at its share of the height (build.steps). The section is an area of its own role (ROLE)."""
import bpy

from . import roles

ROLE = "SPLIT"
FLAGS = ("show_properties_world", "show_properties_physics")   # all single tab flags are taken (roles.py)
HOSTS = ("ATTRIBUTES",)
KEY = "b4d_split"                                        # on the workspace: {"ATTRIBUTES": "LAYERS:0.25"}
LEAST, MOST = 0.12, 0.85                                 # the page's share of the host's height
_handles = []


def _ws(where):
    from . import tabs
    return tabs._workspace(where)


def split_of(where, host="ATTRIBUTES"):
    """(page, share) split off under this host, or None."""
    ws = _ws(where)
    got = ws.get(KEY, {}).get(host) if ws is not None else None
    if not got:
        return None
    page, _sep, share = str(got).partition(":")
    try:
        share = float(share)
    except ValueError:
        share = 0.4
    return page, min(MOST, max(LEAST, share))


def page_of(where, host="ATTRIBUTES"):
    got = split_of(where, host)
    return got[0] if got else None


def _keep(ws, host, page, share):
    if ws is None:
        return
    st = dict(ws.get(KEY, {}))
    if page:
        st[host] = "%s:%.3f" % (page, share)
    else:
        st.pop(host, None)
    if st:
        ws[KEY] = st
    elif KEY in ws:
        del ws[KEY]


def can_split(window, host, name):
    """Can this page of the host's tab row be split off under it?"""
    from . import tabs
    if host not in HOSTS or name in (None, host) or page_of(window, host):
        return False
    return name in tabs.groups(window).get(host, []) or name in tabs.own_pages(host)


def area_of(screen):
    return next(iter(roles.areas(screen, ROLE)), None)


def intact(screen):
    """One section under the Attribute Manager when a page is split off, none when not."""
    return len(roles.areas(screen, ROLE)) == (1 if page_of(screen) and roles.areas(screen, "ATTRIBUTES") else 0)


# --- making and undoing a split ---------------------------------------------------------------------------------------
def add_steps(window):
    """The section, cut from the bottom of the Attribute Manager at the page's share (build.py)."""
    from . import build
    got = split_of(window)
    host = next(iter(roles.areas(window.screen, "ATTRIBUTES")), None)
    if not got or host is None or area_of(window.screen) is not None:
        return
    build.lay_out(window, host)
    area = yield from build.split(window, host, "HORIZONTAL", max(build.px(60), round(host.height * got[1])), "BOTTOM")
    build.role_now(area, ROLE, window)
    yield from build.settle(window, (area, ROLE))
    area.tag_redraw()


def remove_steps(window):
    from . import quadview
    area, host = area_of(window.screen), next(iter(roles.areas(window.screen, "ATTRIBUTES")), None)
    if area is not None and host is not None:
        yield from quadview._join(window, area, host)
    elif area is not None:
        from . import build
        with build._ov(window, area):
            bpy.ops.screen.area_close()
        yield


def make(window, host, name, share):
    """Split this page off under the host, `share` of its height."""
    from . import build, layouts, tabs
    if not can_split(window, host, name) or build.busy() or layouts.locked():
        return False
    if tabs.page(roles.areas(window.screen, host)[0]) == name:
        tabs.pick(window, host, host)                     # the host shows its own page again
    _keep(window.workspace, host, name, min(MOST, max(LEAST, share)))

    def steps():
        yield from add_steps(window)
        for a in window.screen.areas:
            a.tag_redraw()
    build.run_steps(steps())
    return True


def unsplit(window, host="ATTRIBUTES", show=True):
    """The page is a tab of the host again, shown."""
    from . import build, tabs
    name = page_of(window, host)
    if name is None or build.busy():
        return False
    _keep(window.workspace, host, None, 0)

    def steps():
        yield from remove_steps(window)
        if show:
            tabs.pick(window, host, name)
        for a in window.screen.areas:
            a.tag_redraw()
    build.run_steps(steps())
    return True


# --- the section's share, kept as you drag its edge --------------------------------------------------------------------
def _watch():
    try:
        from . import build
        wm = bpy.context.window_manager
        for w in wm.windows if wm and not build.busy() else ():
            area, host = area_of(w.screen), next(iter(roles.areas(w.screen, "ATTRIBUTES")), None)
            got = split_of(w)
            if area is None or host is None or not got or w.screen.show_fullscreen:
                continue
            share = area.height / max(1, area.height + host.height)
            if abs(share - got[1]) > 0.01:
                _keep(w.workspace, "ATTRIBUTES", got[0], share)
    except (ReferenceError, RuntimeError, AttributeError):
        pass
    return 1.0


# --- drawing -----------------------------------------------------------------------------------------------------------
class BLENDA4D_PT_split(roles.RolePanel, bpy.types.Panel):
    bl_label = "Split"
    role = ROLE

    def draw(self, context):
        from . import style, tabs
        layout = self.layout
        name = page_of(context.area)
        if name is None:
            return
        if style.is_modern():
            tabs.draw_title(layout, context, ROLE)         # the grip and the page's tab: drag it back to the tab row
        else:
            layout.operator("blenda4d.title", text=tabs.TITLES.get(name, name), depress=True).what = tabs.TITLES.get(name, name)
        tabs.draw_page(layout, context, name)


class BLENDA4D_OT_split_back(bpy.types.Operator):
    """Make this page a tab of the Attribute Manager again"""
    bl_idname = "blenda4d.split_back"
    bl_label = "Make Tab"

    @classmethod
    def poll(cls, context):
        return roles.role(context.area) == ROLE

    def execute(self, context):
        return {"FINISHED"} if unsplit(context.window) else {"CANCELLED"}


classes = (BLENDA4D_PT_split, BLENDA4D_OT_split_back)


def register():
    roles.ROLE_FLAGS[ROLE] = FLAGS
    for c in classes:
        bpy.utils.register_class(c)
    if not bpy.app.timers.is_registered(_watch):
        bpy.app.timers.register(_watch, first_interval=1.0, persistent=True)


def unregister():
    if bpy.app.timers.is_registered(_watch):
        bpy.app.timers.unregister(_watch)
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
    roles.ROLE_FLAGS.pop(ROLE, None)
