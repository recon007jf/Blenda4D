# SPDX-License-Identifier: GPL-3.0-or-later
"""Floating managers: the Material Manager or the Asset Browser in a window of its own.

Undock (the grip's menu, grip.py) takes the manager out of the layout, which closes up behind it, and opens it in a
small window you can place anywhere, on another screen too. Dock puts it back where it was docked (dock.py); Close, or
closing its window, closes the manager. Its button in the command bar is pressed while it floats, and closes it.

Which managers float is kept on the workspace (KEY), saved with the file and with each layout (layouts.ARRANGE):
switching to a layout opens its floating managers and closes the others, and a file opened again opens them again.

The Object and Attribute Managers stay in the layout: much of Blenda finds them there."""
import bpy
from bpy.app.handlers import persistent

from . import roles

PAGES = ("VARIATIONS", "LAYERS")                     # pages of the Attribute Manager: their tab hides while they float
NAMES = ("MATERIALS", "ASSETS") + PAGES
LAYERS_FLAGS = ("show_properties_physics", "show_properties_effects")   # a floating Layer Manager's role (roles.py)
BARS = {"MATERIALS": "MM_BAR", "ASSETS": "AB_BAR"}       # Classic: the manager's bottom strip, an area of its own
KEY = "b4d_float"                                        # on the workspace: "MATERIALS,ASSETS"
EVERY = 0.5                                              # seconds between looks at the windows
_seen = set()                                            # floating managers whose window has been open: gone now, closed
_opening = set()                                         # a window asked for, not yet dressed
_place = {}                                              # name -> (left, top, width, height) on the screen for its window
_opened = {}                                             # name -> that window while it is dressed (not yet window_of)
_restore = set()                                         # windows to open once: newly asked to float (Undock, a layout
_last = [None]                                           # switched, a file loaded), or the style switched; never otherwise


def main_window():
    """The window with Blenda's layout in it."""
    wm = bpy.context.window_manager
    return next((w for w in wm.windows if roles.areas(w.screen, "OBJECTS")), None) if wm else None


def window_of(name):
    """The floating window that shows this manager, or None."""
    wm = bpy.context.window_manager
    for w in wm.windows if wm else ():
        if not roles.areas(w.screen, "OBJECTS") and roles.areas(w.screen, name):
            return w
    return None


def is_float(window):
    """Is this one of the floating managers' windows?"""
    return window is not None and not roles.areas(window.screen, "OBJECTS") and \
        any(roles.role(a) in NAMES for a in window.screen.areas)


def floating(ws):
    got = ws.get(KEY, "") if ws is not None else ""
    return [n for n in str(got).split(",") if n in NAMES]


def _keep(ws, names):
    if ws is None:
        return
    names = [n for n in NAMES if n in names]
    if names:
        ws[KEY] = ",".join(names)
    elif KEY in ws:
        del ws[KEY]


def place_next(name, left, top, width, height):
    """Where the next window of this panel opens: its top-left at screen point left, top (Blender's window units),
    about width x height. Without it, it opens where the panel was docked."""
    _place[name] = (left, top, width, height)


def _docked_place(window, name):
    """Where the panel is in the layout now (its area, or the manager it is a tab of), as a place for its window."""
    from . import tabs
    host = name if roles.areas(window.screen, name) else tabs.host_of(window, name) or ("ATTRIBUTES" if name in PAGES else None)
    a = next(iter(roles.areas(window.screen, host)), None) if host else None
    if a is None:
        return None
    from .floatmove import ratio
    r = ratio(window)                                    # the areas are in pixels, the window on the screen's scale
    return window.x + a.x / r, window.y + (a.y + a.height) / r, a.width / r, a.height / r


def can_undock(name):
    return name in NAMES


# --- out of the layout, and back ---------------------------------------------------------------------------------------
def undock(window, name):
    """Take the manager out of the layout (its column, or its tab in another manager) into a window of its own."""
    from . import build, tabs
    if name not in NAMES or build.busy():
        return False
    if name not in _place:
        got = _docked_place(window, name)                # from its menu: it opens where it was docked
        if got is not None:
            _place[name] = tuple(got) + (True,)        # its content lies exactly where the panel was
    ws = window.workspace
    _keep(ws, floating(ws) + [name])
    _seen.discard(name)
    _restore.add(name)                                   # its window is about to open: not "closed" meanwhile (_look)
    if name in PAGES:                                    # its tab hides (tabs.draw_title), the manager shows its own page
        from . import tabs as _t
        _t.pick(window, "ATTRIBUTES", "ATTRIBUTES")
        _later(lambda: open_window(name))
        return True
    if tabs.host_of(window, name):                       # a tab of another manager: its tab goes, the area stays
        tabs.remove(window, name)
        for a in window.screen.areas:
            a.tag_redraw()
        _later(lambda: open_window(name))
    elif roles.areas(window.screen, name):               # a column: the layout closes up behind it
        tabs.closed(window, name)
        build.run_steps(build.column_steps(window, name, False), done=lambda: open_window(name))
    else:
        open_window(name)
    return True


def dock(name):
    """Back into the layout where it was docked; its window closes."""
    close(name)
    from . import build
    if name in PAGES:                                    # a tab of the Attribute Manager again, shown
        main = main_window()
        if main is not None:
            from . import tabs
            tabs.pick(main, "ATTRIBUTES", name)
        return

    def back(tries=[0]):
        main = main_window()
        if main is None:
            return None
        if build.busy() and tries[0] < 100:
            tries[0] += 1
            return 0.05
        if not roles.areas(main.screen, name):
            build.toggle(main, name, True)
        return None
    _later(back)


def close(name):
    """The manager closes: no longer floating, its window closed."""
    main = main_window()
    if main is not None:
        _keep(main.workspace, [n for n in floating(main.workspace) if n != name])
    _seen.discard(name)
    _shut(window_of(name) or _opened.pop(name, None))     # a window still being dressed closes too


def _shut(win):
    if win is None:
        return

    def now():
        wm = bpy.context.window_manager
        if wm is not None and any(w.as_pointer() == ptr for w in wm.windows):
            with bpy.context.temp_override(window=win):
                bpy.ops.wm.window_close()
        return None
    ptr = win.as_pointer()
    _later(now)                                          # not from inside the window's own menu


def _later(fn, wait=0.05):
    def once():
        again = fn()                                     # a number: run again after so many seconds; anything else
        return again if isinstance(again, float) else None   # (open_window's True) runs it once, not every second
    bpy.app.timers.register(once, first_interval=wait)


# --- the window ----------------------------------------------------------------------------------------------------
def open_window(name):
    """A small window showing the manager, dressed for the style (Classic: its bottom strip under it)."""
    if window_of(name) is not None or name in _opening:
        return True
    main = main_window()
    if main is None:
        return False
    wm = bpy.context.window_manager
    before = {w.as_pointer() for w in wm.windows}
    big = max(main.screen.areas, key=lambda a: a.width * a.height)
    with bpy.context.temp_override(window=main, screen=main.screen, area=big):
        bpy.ops.screen.drivers_editor_show("INVOKE_DEFAULT")      # Blender's way to open a small floating window
    win = next((w for w in wm.windows if w.as_pointer() not in before), None)
    if win is None:
        return False
    area = win.screen.areas[0]
    area.type = "PROPERTIES"
    roles.set_role(area, name)
    _opening.add(name)
    _opened[name] = win

    def finish(tries=[0]):
        if not roles.alive(area) or _opened.get(name) is not win:   # gone, or closed while being dressed
            _opening.discard(name)
            return None
        try:
            if not roles.set_role(area, name) and tries[0] < 20:
                tries[0] += 1
                return 0.02
            roles.hide_nav(area, win)
            _dress(win, area, name)
            at = _place.pop(name, None)
            if at is not None:                           # where it was let go, or where it was docked
                from . import floatmove
                floatmove.place(win, *at)
            for a in win.screen.areas:
                a.tag_redraw()
        except (ReferenceError, RuntimeError) as ex:
            print("Blenda 4D: floating", name, ex)
        _opening.discard(name)
        _opened.pop(name, None)
        _restore.discard(name)                           # asked once, opened once: closed now means closed
        _seen.add(name)
        return None
    _later(finish)
    return True


def _dress(win, area, name):
    from . import build, footers
    if name not in BARS:                                 # a page: no strip of its own
        return
    if footers.apart():                                  # Classic: the strip is an area of its own, under the manager
        build.lay_out(win, area)
        strip = build.split_now(win, area, "HORIZONTAL", build.px(build.MM_BAR_PX) + build.EDGE, "BOTTOM")
        build.role_now(strip, BARS[name], win)

        def again(tries=[0]):                            # Blender takes the editor's page only after a frame
            if not roles.alive(strip):
                return None
            if not roles.set_role(strip, BARS[name]) and tries[0] < 20:
                tries[0] += 1
                return 0.02
            roles.hide_nav(strip, win)
            strip.tag_redraw()
            return None
        _later(again, 0.02)
    else:                                                # Modern: the strip is the manager's own header, at its foot
        space = area.spaces.active                       # (footers.show, without the screen: a small window's screen
        space.show_region_header = True                  # is temporary, and Blender refuses it in an override)
        region = next((r for r in area.regions if r.type == "HEADER"), None)
        if region is not None and region.alignment != "BOTTOM":
            with bpy.context.temp_override(window=win, area=area, region=region):
                bpy.ops.screen.region_flip()


def _fits(win, name):
    """Is the window dressed for the style shown now?"""
    from . import footers
    if name not in BARS:
        return True
    return bool(roles.areas(win.screen, BARS[name])) == footers.apart()


# --- kept in step with the workspace: layouts switched, windows closed, files opened, the style changed -------------
def _watch():
    try:
        _look()
    except (ReferenceError, RuntimeError, AttributeError) as ex:
        print("Blenda 4D: floating managers", ex)
    return EVERY


def _look():
    """Close what should not float. Open a window only when asked to once (_restore): a window that is gone for
    any other reason means the manager no longer floats, so a window that is not found can never be opened again
    and again."""
    from . import build
    main = main_window()
    if main is None or build.busy():
        return
    want = floating(main.workspace)
    new = set(want) - (_last[0] if _last[0] is not None else set())   # newly floating: a layout switched (it keeps its
    _restore.update(new)                                 # arrangement on the same workspace), a file loaded, Undock
    _last[0] = set(want)
    for name in NAMES:
        if name in _opening:
            continue
        win = window_of(name)
        if win is not None:
            _restore.discard(name)
            if name not in want:                         # another layout, where it does not float
                _shut(win)
            elif not _fits(win, name):                   # the style was switched: opened again (once), dressed for it
                _restore.add(name)
                _shut(win)
        elif name in want:
            if name in _restore and not roles.areas(main.screen, name):
                _restore.discard(name)
                open_window(name)
            else:                                        # its window was closed, or it is docked after all
                _keep(main.workspace, [n for n in want if n != name])
                for a in main.screen.areas:              # its tab shows again at once
                    a.tag_redraw()


@persistent
def _loaded(_dummy):
    _seen.clear()
    _opening.clear()
    _opened.clear()
    _last[0] = None                                      # the file's floating windows open once (_look)


def is_floating(where, name):
    """Is this page floating (its tab hidden in the Attribute Manager)?"""
    from . import tabs
    ws = tabs._workspace(where)
    return ws is not None and name in floating(ws)


class _PagePanel(roles.RolePanel):
    """A floating page: its grip and tab, then the page. Dock or Close (its grip's menu) makes it a tab again."""
    bl_label = "Page"

    def draw(self, context):
        from . import style, tabs
        layout = self.layout
        if style.is_modern():
            tabs.draw_title(layout, context, self.role)
        else:
            layout.operator("blenda4d.title", text=tabs.TITLES[self.role], depress=True).what = tabs.TITLES[self.role]
        tabs.draw_page(layout, context, self.role)


class BLENDA4D_PT_float_variations(_PagePanel, bpy.types.Panel):
    role = "VARIATIONS"


class BLENDA4D_PT_float_layers(_PagePanel, bpy.types.Panel):
    role = "LAYERS"


_panels = (BLENDA4D_PT_float_variations, BLENDA4D_PT_float_layers)


def register():
    roles.ROLE_FLAGS["LAYERS"] = LAYERS_FLAGS
    for c in _panels:
        bpy.utils.register_class(c)
    if _loaded not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_loaded)
    if not bpy.app.timers.is_registered(_watch):
        bpy.app.timers.register(_watch, first_interval=1.0, persistent=True)


def unregister():
    if bpy.app.timers.is_registered(_watch):
        bpy.app.timers.unregister(_watch)
    if _loaded in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_loaded)
    for c in reversed(_panels):
        bpy.utils.unregister_class(c)
    roles.ROLE_FLAGS.pop("LAYERS", None)
