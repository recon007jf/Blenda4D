# SPDX-License-Identifier: GPL-3.0-or-later
"""Modern: tab groups. A manager dropped onto another manager's title row (dock.py) becomes a tab there.

A group is one area: the host's (the Attribute Manager, the Material Manager or the Asset Browser) with a row of tabs at
its top, the host's own name first, then its guests. The area keeps its role (roles.py) and shows one page at a time;
clicking a tab shows that page. The Attribute Manager has always held Variations this way: Variations is its guest from
the start, and can be dragged to another group like any guest.

The guest's own column is closed while it is a tab. Dragging the grip drags the page shown: a guest dragged to the
viewport's edge is a column of its own again (dock.py), dragged onto another title row it joins that group. Showing a
manager from Blenda's menus (build.toggle) takes it out of its group first, and closing a host sends its guests home
(Variations back to the Attribute Manager, the others closed with it).

The groups are kept on the workspace (KEY, ON), saved with the file."""
import bpy

from . import roles

HOSTS = ("ATTRIBUTES", "MATERIALS", "ASSETS")         # one area each: a page can be shown in it
GUESTS = ("MATERIALS", "ASSETS", "VARIATIONS", "RENDER", "RENDER_QUEUE")   # what can be a tab of another manager
#        (Render Settings and the Render Queue come from the viewport's tab row: viewtabs.py)
TITLES = {"ATTRIBUTES": "Attributes", "MATERIALS": "Materials", "ASSETS": "Asset Browser", "VARIATIONS": "Variations",
          "LAYERS": "Layers", "LAYER_STATES": "Layer States",
          "OBJECTS": "Objects", "RENDER_QUEUE": "Render Queue", "RENDER": "Render Settings"}
HOME = {"ATTRIBUTES": ["VARIATIONS"]}                 # the groups until something is moved
OWN = {"ATTRIBUTES": ("LAYERS", "LAYER_STATES")}      # pages a host always shows as tabs after its guests (not movable)


ORDER = "b4d_tab_order"                               # on the workspace: {row: [names]}, a row's tabs as you put them
                                                      # (row: a host, or "VIEW" for the viewport's tab row)


def ordered(where, row, names):
    """The row's tabs in the order you put them; a tab never moved keeps its place among the others."""
    ws = _workspace(where)
    got = ws.get(ORDER, {}).get(row) if ws is not None else None
    if not got:
        return list(names)
    got = list(got)
    out = [n for n in got if n in names]
    for i, n in enumerate(names):                         # a new tab: after the one it follows by default
        if n not in out:
            prev = next((p for p in reversed(names[:i]) if p in out), None)
            out.insert(out.index(prev) + 1 if prev else 0, n)
    return out


def reorder(where, row, names, name, before):
    """Put `name` just before `before` in the row (at its end when None)."""
    ws = _workspace(where)
    if ws is None or name not in names:
        return False
    now = [n for n in names if n != name]
    now.insert(now.index(before) if before in now else len(now), name)
    if now == list(names):
        return False
    st = dict(ws.get(ORDER, {}))
    st[row] = now
    ws[ORDER] = st
    return True


def own_pages(host):
    """The host's fixed tabs: the Layer Manager and the Layer States Manager in the Attribute Manager, while
    their modules are on (layers_ui.py, layer_states.py)."""
    return [n for n in OWN.get(host, ())
            if (n != "LAYERS" or hasattr(bpy.types.Scene, "b4d_layers"))
            and (n != "LAYER_STATES" or hasattr(bpy.types.Scene, "b4d_layer_states"))]
KEY = "b4d_tabs"                                      # on the workspace: {host: [guest, ...]}
ON = "b4d_tab_on"                                     # on the workspace: {host: the guest shown}; none: the host's own page


def _workspace(where):
    from . import layouts
    if isinstance(where, bpy.types.Window):
        return where.workspace
    if isinstance(where, bpy.types.Screen):
        return layouts.workspace_of(where)
    if isinstance(where, bpy.types.Area):
        return layouts.workspace_of(where.id_data)
    return getattr(bpy.context, "workspace", None)


def groups(where):
    ws = _workspace(where)
    got = ws.get(KEY) if ws is not None else None
    if got is None:
        return {k: list(v) for k, v in HOME.items()}
    return {k: [g for g in v if g in GUESTS] for k, v in got.to_dict().items() if k in HOSTS}


def _save(where, gs):
    ws = _workspace(where)
    if ws is not None:
        ws[KEY] = {k: list(v) for k, v in gs.items() if v}


def _on(where):
    ws = _workspace(where)
    got = ws.get(ON) if ws is not None else None
    return got.to_dict() if got is not None else {}


def _set_on(where, host, guest):
    ws = _workspace(where)
    if ws is None:
        return
    on = _on(where)
    if guest:
        on[host] = guest
    else:
        on.pop(host, None)
    ws[ON] = on


def host_of(where, guest):
    """The manager whose group this guest is a tab in, or None."""
    return next((h for h, gs in groups(where).items() if guest in gs), None)


def page(area):
    """What this area shows: a guest's page when its tab is the one picked, else the area's own role."""
    host = roles.role(area)
    from . import splitpage
    if host == splitpage.ROLE:                             # a page split off under its host (splitpage.py)
        return splitpage.page_of(area) or host
    if host not in HOSTS:
        return host
    away = splitpage.page_of(area, host)                   # shown in its own section, not here
    from . import floating
    gone = set(floating.floating(_workspace(area))) if _workspace(area) is not None else set()   # in a window of its own
    if away:
        gone.add(away)
    gs = groups(area).get(host, [])
    on = _on(area).get(host)
    if on in gs and on not in gone:
        return on
    right = getattr(bpy.context.window_manager, "b4d_right_tab", "")
    if host == "ATTRIBUTES" and "VARIATIONS" in gs and right == "VARIATIONS" and "VARIATIONS" not in gone:
        return "VARIATIONS"
    if right in own_pages(host) and right not in gone:
        return right
    return host


def shows(area, name):
    """Does this area show this manager's page (its own, or as a tab of another)?"""
    return area is not None and page(area) == name


# --- moving pages between groups -----------------------------------------------------------------------------------------
def remove(where, guest):
    """Take a guest out of whatever group it is in."""
    gs = groups(where)
    for host, members in gs.items():
        if guest in members:
            members.remove(guest)
            if _on(where).get(host) == guest:
                _set_on(where, host, None)
    _save(where, gs)


def add(where, host, guest):
    """Make guest a tab of host, shown. A guest that hosted a group brings its tabs along."""
    gs = groups(where)
    for members in gs.values():
        if guest in members:
            members.remove(guest)
    moving = gs.pop(guest, []) if guest in HOSTS else []
    members = gs.setdefault(host, [])
    for g in [guest] + moving:
        if g != host and g not in members:
            members.append(g)
    _save(where, gs)
    for g in moving:
        _set_on(where, guest, None)
    _set_on(where, host, guest)


def closed(window, host):
    """A host's area was closed: its guests go home (Variations to the Attribute Manager)."""
    gs = groups(window)
    gone = gs.pop(host, [])
    if not gone:
        return
    if "VARIATIONS" in gone and host != "ATTRIBUTES":
        gs.setdefault("ATTRIBUTES", []).append("VARIATIONS")
    _save(window, gs)
    if "RENDER_QUEUE" in gone:                         # back to the viewport's tab row (Render Settings is always there)
        set_view_tab(window, "RENDER_QUEUE", True)
    _set_on(window, host, None)


# --- the viewport's tab row: View | Render Settings | Render Viewer, and what was made a tab there -------------------------
VIEW = "b4d_view_tabs"                                # on the workspace: ["RENDER_QUEUE"]


def view_tabs(where):
    ws = _workspace(where)
    got = ws.get(VIEW) if ws is not None else None
    return [n for n in (list(got) if got is not None else []) if n == "RENDER_QUEUE"]


def set_view_tab(where, name, on):
    ws = _workspace(where)
    if ws is None:
        return
    now = [n for n in view_tabs(where) if n != name] + ([name] if on else [])
    ws[VIEW] = now


# --- the tab row ------------------------------------------------------------------------------------------------------------
def draw_title(layout, context, host):
    """The title row of a manager: its grip and its tabs, its own name first, then its guests. Modern draws real folder
    tabs (_draw_tabs: the one shown joined to the page under it, the others set back); a press on one is taken with
    the grip's (grip.py), so a tab can be clicked or dragged out by itself. True when drawn."""
    from . import grip, splitpage, style
    gs = groups(context.area).get(host, []) if host in HOSTS else []
    outer = grip.draw(layout, context)
    row = (outer or layout).row(align=True)
    row.alignment = "LEFT"
    names = [host] + gs + own_pages(host)
    if host == splitpage.ROLE:                             # a page split off under its host: that page's tab alone
        names = [splitpage.page_of(context.area)]
    elif host in splitpage.HOSTS:                          # and not among its host's tabs, nor a page floating (floating.py)
        from . import floating
        names = [n for n in names if n != splitpage.page_of(context.area, host)
                 and not (n in floating.PAGES and floating.is_floating(context.area, n))]
    if host in HOSTS:
        names = ordered(context.area, host, names)         # as you put them (a tab dragged along its row)
    if style.is_modern() and context.region is not None:
        row.label(text="")                                 # the row's height: the tabs are drawn over it
        _rows[context.region.as_pointer()] = (host, names, roles.role(context.area))
        return True
    _rows.pop(context.region.as_pointer(), None) if context.region is not None else None
    shown = page(context.area)
    for name in names:
        op = row.operator("blenda4d.tab_pick", text=TITLES[name], depress=(shown == name) or (len(gs) == 0))
        op.host, op.name = host, name
    return True


# --- Modern's folder tabs -------------------------------------------------------------------------------------------------
_rows = {}                                            # region -> (host, [names]): a tab row was laid out there this redraw
TAB_TEXT = 12
HAM = 0                                               # no handle on a tab: the page's menu icon is its handle (Joseph)
STRIP = (0.105, 0.105, 0.11, 1.0)                     # the strip behind the tabs; the shown tab is the page's colour
GRIP = (0.62, 0.62, 0.66, 1.0)
TEXT_ON = (0.96, 0.78, 0.30, 1.0)                     # the shown tab's name: Classic's orange (theme.M_CHOSEN)
TEXT_OFF = (0.62, 0.62, 0.64, 1.0)


def _page_back():
    try:
        c = bpy.context.preferences.themes[0].properties.space.back
        return (c[0], c[1], c[2], 1.0)
    except (AttributeError, IndexError):
        return (0.16, 0.16, 0.16, 1.0)


def tab_rects(region):
    """[(name, x0, y0, x1, y1)] in region pixels for the tabs drawn in this region, left to right; [] when none."""
    got = _rows.get(region.as_pointer())
    if got is None:
        return []
    import blf
    from . import grip
    s = bpy.context.preferences.system.ui_scale
    unit = 20 * s
    left = grip._drawn.get(region.as_pointer(), 0)
    x = left + min((region.width - left) * 0.3, unit * 1.35) + 2 * s
    try:
        from . import pin                                  # follows the panel when it is scrolled, and stays at
        top = region.view2d.view_to_region(0, -pin.offset_of(region), clip=False)[1]   # the top when it is pinned
    except (AttributeError, ValueError):
        top = region.height
    top = min(top, region.height) - 3 * s
    y0, y1 = top - unit - 4 * s, top
    blf.size(0, TAB_TEXT * s)
    names = got[1]
    room = region.width - x - 4 * s
    pad, gap = 22 * s, 8 * s
    texts = {n: TITLES[n] for n in names}

    ham = HAM * s

    def need():
        return sum(blf.dimensions(0, texts[n])[0] + pad + ham for n in names) + gap * (len(names) - 1)
    if need() > room:                                      # too many to fit: tighter tabs first
        pad, gap = 12 * s, 4 * s
    while need() > room:                                   # then the longest name is shortened, a letter at a time
        n = max(names, key=lambda k: len(texts[k]))
        t = texts[n].rstrip("\u2026")
        if len(t) <= 3:
            break
        texts[n] = t[:-1].rstrip() + "\u2026"
    _texts[region.as_pointer()] = texts
    out = []
    for name in names:
        w = blf.dimensions(0, texts[name])[0] + pad + ham
        out.append((name, x, y0, x + w, y1))
        x += w + gap                                       # room for the shown tab's curved foot
    return out


_texts = {}                                           # region -> {name: the text its tab shows (shortened to fit)}


def tab_text(region, name):
    return _texts.get(region.as_pointer(), {}).get(name, TITLES[name])


def tab_at(region, x, y):
    """The tab under region pixels x, y, or None."""
    return next((n for n, x0, y0, x1, y1 in tab_rects(region) if x0 <= x <= x1 and y0 <= y <= y1), None)


def _tris(tris, color):
    import gpu
    from gpu_extras.batch import batch_for_shader
    sh = gpu.shader.from_builtin("UNIFORM_COLOR")
    batch = batch_for_shader(sh, "TRIS", {"pos": [p for t in tris for p in t]})
    sh.bind()
    sh.uniform_float("color", color)
    batch.draw(sh)


def _rect(x0, y0, x1, y1):
    return [((x0, y0), (x1, y0), (x1, y1)), ((x0, y0), (x1, y1), (x0, y1))]


def _fan(c, pts):
    return [(c, pts[i], pts[i + 1]) for i in range(len(pts) - 1)]


def _arc(cx, cy, r, a0, a1, n=8):
    import math
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
            for i in range(n + 1)]


def _tab(x0, y0, x1, y1, r, color):
    """The shown tab, as Cinema 4D draws it (Joseph): rounded at the top, its foot curving outwards into the page."""
    tris = _rect(x0, y0, x1, y1 - r) + _rect(x0 + r, y1 - r, x1 - r, y1)
    tris += _fan((x0 + r, y1 - r), _arc(x0 + r, y1 - r, r, 90, 180)) + _fan((x1 - r, y1 - r), _arc(x1 - r, y1 - r, r, 0, 90))
    tris += _fan((x0, y0), _arc(x0 - r, y0 + r, r, 270, 360))      # the foot: filled under a curve bowed inwards
    tris += _fan((x1, y0), _arc(x1 + r, y0 + r, r, 180, 270))
    _tris(tris, color)


MENU_ICON = 26                                        # room the menu icon takes at a menu row's start, scale 1


def menu_icon(x, mid, s, color):
    """The menu icon (three lines, as Blender's) at the start of a drawn menu row (layers_ui, variations_ui): the
    page's handle. A drag moves the page shown, a click opens its grip's menu (grip.py, tabmenu.py)."""
    w, t = 14 * s, max(1.0, round(1.5 * s))
    for k in (-1, 0, 1):
        y = round(mid + k * 4.5 * s)
        _tris(_rect(x, y - t / 2, x + w, y + t / 2), color)


def _grip(x, y, s):
    """The grip's six dots, drawn again over the darker strip."""
    for i in range(2):
        for j in range(3):
            cx, cy = x + (i - 0.5) * 5 * s, y + (j - 1) * 5 * s
            _tris(_fan((cx, cy), _arc(cx, cy, 1.3 * s, 0, 360, 12)), GRIP)


def _draw_tabs():
    import blf
    import gpu
    context = bpy.context
    region, area = context.region, context.area
    if region is None or area is None or region.type != "WINDOW":
        return
    got = _rows.get(region.as_pointer())
    from . import style
    if got is None or not style.is_modern() or got[2] != roles.role(area):
        return
    rects = tab_rects(region)
    if not rects:
        return
    from . import grip
    s = context.preferences.system.ui_scale
    shown = page(area)
    if shown not in got[1]:
        shown = got[0]
    base, top = rects[0][2], region.height
    gpu.state.blend_set("ALPHA")
    _tris(_rect(0, base, region.width, top), STRIP)        # the strip the tabs sit in, darker than the page
    left = grip._drawn.get(region.as_pointer(), 0)
    _grip(left + min((region.width - left) * 0.3, 20 * s * 1.35) / 2, (base + rects[0][4]) / 2, s)
    blf.size(0, TAB_TEXT * s)
    for name, x0, y0, x1, y1 in rects:
        on = name == shown
        if on:
            _tab(x0, y0, x1, y1, 6 * s, _page_back())
        blf.color(0, *(TEXT_ON if on else TEXT_OFF))
        text = tab_text(region, name)
        tw, th = blf.dimensions(0, text)
        blf.position(0, (x0 + HAM * s + x1 - tw) / 2, (y0 + y1 - th) / 2 + 1 * s, 0)
        blf.draw(0, text)
    gpu.state.blend_set("NONE")


def pick(window, host, name):
    """Show this tab's page (as a click on it does)."""
    wm = bpy.context.window_manager
    if host == "ATTRIBUTES" and name in ("ATTRIBUTES", "VARIATIONS") + OWN["ATTRIBUTES"]:
        _set_on(window, host, None)
        wm.b4d_right_tab = name
    elif host in HOSTS:
        _set_on(window, host, None if name == host else name)
    for a in window.screen.areas:
        a.tag_redraw()


def draw_page(layout, context, name):
    """A guest's page, under the host's title row."""
    from . import managers
    if name == "VARIATIONS":
        managers.draw_variations(layout, context)
    elif name == "LAYERS":
        layout.separator(factor=0.2)                       # layers_ui draws the Layer Manager under the tab row
    elif name == "LAYER_STATES":
        from . import layer_states
        layer_states.draw(layout, context)
    elif name == "MATERIALS":
        managers.materials_page(layout, context)
    elif name == "ASSETS":
        from . import assets
        assets.draw(layout, context, guest=True)
    elif name == "RENDER":
        from . import render_settings
        render_settings.draw_page(layout, context)
    elif name == "RENDER_QUEUE":
        from . import render_queue
        render_queue.draw(layout, context)


class BLENDA4D_OT_tab_pick(bpy.types.Operator):
    """Show this page"""
    bl_idname = "blenda4d.tab_pick"
    bl_label = "Tab"
    bl_options = {"INTERNAL"}
    host: bpy.props.StringProperty(options={"SKIP_SAVE"})
    name: bpy.props.StringProperty(options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, properties):
        from . import managers
        return managers.MANAGER_TIPS.get(TITLES.get(properties.name, ""), "Show " + TITLES.get(properties.name, "this page"))

    def execute(self, context):
        pick(context.window, self.host, self.name)
        return {"FINISHED"}


def right_tab_changed(wm, _context):
    """Something picked the Attribute Manager's own pages (b4d_right_tab): its guest tab is no longer the one shown."""
    for w in wm.windows:
        if _on(w).get("ATTRIBUTES"):
            _set_on(w, "ATTRIBUTES", None)
            for a in w.screen.areas:
                a.tag_redraw()


classes = (BLENDA4D_OT_tab_pick,)
_handles = []


def register():
    for c in classes:
        bpy.utils.register_class(c)
    _handles.append(bpy.types.SpaceProperties.draw_handler_add(_draw_tabs, (), "WINDOW", "POST_PIXEL"))


def unregister():
    while _handles:
        bpy.types.SpaceProperties.draw_handler_remove(_handles.pop(), "WINDOW")
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
