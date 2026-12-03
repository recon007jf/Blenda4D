# SPDX-License-Identifier: GPL-3.0-or-later
"""Modern: the size slider at the bottom of the Object Manager, the Material Manager and the Asset Browser.

In Classic each of them has a bottom strip that is an area of its own (OM_BAR, MM_BAR, AB_BAR) with zoom out / Size /
zoom in. Being an area, that strip could be squashed or stretched by dragging the edge next to it. In Modern there is no
such area: the manager's own header, at its bottom edge, is the strip. A header keeps its height and moves with the
manager. The view switches (grid / list) stay Blender's buttons on its left; the size is a slim slider drawn on its right:
a thin track, the part up to the knob filled, a round knob. Press on it and drag to set the size.

fix_steps() makes a window's managers match the style: in Modern the strips are joined into their managers and the
headers shown at the bottom; in Classic the headers are hidden and the strips split off again."""
import bpy
import gpu
from gpu_extras.batch import batch_for_shader

from . import roles

FOOTED = {"OBJECTS": "OM_BAR", "MATERIALS": "MM_BAR", "ASSETS": "AB_BAR"}   # manager -> its strip in Classic
SIZE = {"OBJECTS": "b4d_om_zoom", "MATERIALS": "b4d_mm_px", "ASSETS": "b4d_ab_size"}
START = 0.52                  # the slider's track from this share of the strip's width ...
END = 14                      # ... to this many pixels (at scale 1) from its right edge
TRACK = (0.106, 0.106, 0.106, 1.0)
FILL = (0.294, 0.318, 0.475, 1.0)
KNOB = (0.42, 0.45, 0.72, 1.0)
GRAB = 8                      # pixels either side of the track that still take a press
_handles = []
_keys = []


def apart():
    """Are the strips areas of their own (Classic)?"""
    from . import style
    return not style.is_modern()


def footed(area):
    """The manager whose bottom header is the strip, or None."""
    name = roles.role(area)
    if name not in FOOTED or not area.spaces.active.show_region_header:
        return None
    from . import tabs
    return name if tabs.page(area) == name else None   # another manager's page shown here as a tab: no slider


def bars_ok(screen):
    """Each manager has its strip in Classic, and none in Modern."""
    want = 1 if apart() else 0
    return all(len(roles.areas(screen, bar)) == (want if roles.areas(screen, main) else 0)
               for main, bar in FOOTED.items())


# --- the window's managers to the style --------------------------------------------------------------------------------
def _header(area):
    return next((r for r in area.regions if r.type == "HEADER"), None)


def show(window, area):
    """The manager's header on, at its bottom edge."""
    space = area.spaces.active
    if not space.show_region_header:
        space.show_region_header = True
    region = _header(area)
    if region is not None and region.alignment != "BOTTOM":
        try:
            with bpy.context.temp_override(window=window, screen=window.screen, area=area, region=region):
                bpy.ops.screen.region_flip()
        except RuntimeError:
            pass


def fix_steps(window):
    from . import build, quadview
    screen = window.screen
    if not apart():
        for main, bar in FOOTED.items():
            for b in list(roles.areas(screen, bar)):
                mine = roles.areas(screen, main)
                if mine:
                    yield from quadview._join(window, b, mine[0])
                else:
                    with build._ov(window, b):
                        bpy.ops.screen.area_close()
                    yield
        for main in FOOTED:
            for a in roles.areas(screen, main):
                show(window, a)
    else:
        for main, bar in FOOTED.items():
            for a in roles.areas(screen, main):
                if a.spaces.active.show_region_header:
                    a.spaces.active.show_region_header = False
                    build.lay_out(window, a)
            for a in list(roles.areas(screen, main)):
                if roles.areas(screen, bar):
                    continue
                strip = yield from build.split(window, a, "HORIZONTAL", build.px(build.MM_BAR_PX) + build.EDGE, "BOTTOM")
                yield from build.make_role(window, strip, bar)
    for a in screen.areas:
        a.tag_redraw()


def restyle():
    """The style was changed (style.apply): every Blenda window's managers to it."""
    from . import build
    wins = [w for w in bpy.context.window_manager.windows if roles.areas(w.screen, "OBJECTS")]

    def all_steps():
        for w in wins:
            yield from fix_steps(w)
    if wins:
        build.run_steps(all_steps())


# --- the strip: the header's contents and the slider --------------------------------------------------------------------
def draw_header(layout, context, name):
    """The view switches on the left (Material Manager, Asset Browser); the slider is drawn over the right part."""
    wm = context.window_manager
    row = layout.row(align=True)
    if name == "MATERIALS":
        row.prop(wm, "b4d_mm_view", expand=True, icon_only=True)
    elif name == "ASSETS":
        row.prop(wm, "b4d_ab_view", expand=True, icon_only=True)


def _enabled(context, name):
    if name != "ASSETS":
        return True
    from . import assets
    wm = context.window_manager
    return wm.b4d_ab_view == "GRID" and not (assets._st.get("home") and not wm.b4d_ab_search)


def _track(region):
    s = bpy.context.preferences.system.ui_scale
    return region.width * START, region.width - END * s, region.height / 2


def _share(context, name):
    wm = context.window_manager
    p = wm.bl_rna.properties[SIZE[name]]
    lo, hi = p.hard_min, p.hard_max
    return (getattr(wm, SIZE[name]) - lo) / max(1e-9, hi - lo)


def _rect(x0, y0, x1, y1, color):
    sh = gpu.shader.from_builtin("UNIFORM_COLOR")
    batch = batch_for_shader(sh, "TRIS", {"pos": [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]}, indices=[(0, 1, 2), (0, 2, 3)])
    sh.bind()
    sh.uniform_float("color", color)
    batch.draw(sh)


def _circle(cx, cy, r, color, n=24):
    import math
    sh = gpu.shader.from_builtin("UNIFORM_COLOR")
    pts = [(cx, cy)] + [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n + 1)]
    batch = batch_for_shader(sh, "TRI_FAN", {"pos": pts})
    sh.bind()
    sh.uniform_float("color", color)
    batch.draw(sh)


def _draw():
    context = bpy.context
    area, region = context.area, context.region
    if area is None or region is None or region.type != "HEADER" or apart():
        return
    name = footed(area)
    if name is None:
        return
    s = context.preferences.system.ui_scale
    x0, x1, cy = _track(region)
    if x1 - x0 < 20 * s:
        return
    kx = x0 + (x1 - x0) * min(1.0, max(0.0, _share(context, name)))
    dim = 1.0 if _enabled(context, name) else 0.4
    gpu.state.blend_set("ALPHA")
    _rect(x0, cy - s, x1, cy + s, TRACK[:3] + (dim,))
    _rect(x0, cy - s, kx, cy + s, FILL[:3] + (dim,))
    _circle(kx, cy, 4.5 * s, KNOB[:3] + (dim,))
    gpu.state.blend_set("NONE")


def _set(context, name, region, x):
    x0, x1, _cy = _track(region)
    wm = context.window_manager
    p = wm.bl_rna.properties[SIZE[name]]
    v = p.hard_min + (p.hard_max - p.hard_min) * min(1.0, max(0.0, (x - x0) / max(1.0, x1 - x0)))
    setattr(wm, SIZE[name], round(v) if p.type == "INT" else v)
    region.tag_redraw()


class BLENDA4D_OT_footer_size(bpy.types.Operator):
    """Drag to make the names and icons (or previews) larger or smaller"""
    bl_idname = "blenda4d.footer_size"
    bl_label = "Size"
    bl_options = {"INTERNAL"}

    def invoke(self, context, event):
        if apart() or context.window is None:
            return {"PASS_THROUGH"}
        x, y = event.mouse_x, event.mouse_y
        for area in context.window.screen.areas:
            name = footed(area)
            region = _header(area) if name else None
            if region is None or not (region.x <= x < region.x + region.width and region.y <= y < region.y + region.height):
                continue
            x0, x1, _cy = _track(region)
            if not (x0 - GRAB <= x - region.x <= x1 + GRAB) or not _enabled(context, name):
                return {"PASS_THROUGH"}
            self.which, self.region = name, region
            self.before = getattr(context.window_manager, SIZE[name])
            _set(context, name, region, x - region.x)
            context.window_manager.modal_handler_add(self)
            return {"RUNNING_MODAL"}
        return {"PASS_THROUGH"}

    def modal(self, context, event):
        try:
            if event.type == "MOUSEMOVE":
                _set(context, self.which, self.region, event.mouse_x - self.region.x)
            elif event.type == "LEFTMOUSE" and event.value == "RELEASE":
                return {"FINISHED"}
            elif event.type in {"ESC", "RIGHTMOUSE"}:
                setattr(context.window_manager, SIZE[self.which], self.before)
                return {"CANCELLED"}
        except ReferenceError:
            return {"CANCELLED"}
        return {"RUNNING_MODAL"}


def register():
    bpy.utils.register_class(BLENDA4D_OT_footer_size)
    _handles.append(bpy.types.SpaceProperties.draw_handler_add(_draw, (), "HEADER", "POST_PIXEL"))
    kc = bpy.context.window_manager.keyconfigs.addon
    if kc:
        km = kc.keymaps.new(name="Window", space_type="EMPTY")
        _keys.append((km, km.keymap_items.new(BLENDA4D_OT_footer_size.bl_idname, "LEFTMOUSE", "PRESS")))


def unregister():
    while _keys:
        km, kmi = _keys.pop()
        try:
            km.keymap_items.remove(kmi)
        except (ReferenceError, RuntimeError):
            pass
    while _handles:
        bpy.types.SpaceProperties.draw_handler_remove(_handles.pop(), "HEADER")
    bpy.utils.unregister_class(BLENDA4D_OT_footer_size)
