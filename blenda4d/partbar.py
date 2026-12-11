# SPDX-License-Identifier: GPL-3.0-or-later
"""The Particles tab's tool bar: every particle object as a button with its name beside its picture, in a column at
the viewport's left, next to the tools column. Particle tools do not explain themselves by their pictures alone
(Joseph), so here each one is named.

Drawn inside the viewport like the tools column (toolcol.py): it keeps its pixel size whatever the window does, and
takes no Blender region. A POST_PIXEL handler paints it; while the pointer is over it a small modal operator takes
hover and clicks and hands everything else on. Shown while the layout is the Particles tab, or one saved from it."""
import time

import blf
import bpy

from . import roles, strip, switch

TAB = "Particles"
WIDTH = 150            # px at UI scale 1
ROW = 28
ICON = 20
TOP = 6
GAP = 9                # between groups
TEXT = 12
TEXT_COLOR = (0.86, 0.86, 0.86, 1.0)
LIFT = 0.07            # the bar is this much lighter than the tools column beside it (Joseph), so the two read apart
LINE = (1.0, 1.0, 1.0, 0.07)   # the faint line between two items

_state = {"hover": None, "running": False}
_tip = {}
_handles = []
_keymaps = []


def _scale():
    return bpy.context.preferences.system.ui_scale


def shown(window):
    if window is None or not switch.is_on() or window.workspace.name != switch.WORKSPACE:
        return False
    from . import layouts
    return layouts.spec_of(window.screen)["base"] == TAB and not roles.areas(window.screen, "PV_TOP")


def _host(window):
    """(viewport area, its WINDOW region, left x, top y) in region pixels, or None."""
    if not shown(window):
        return None
    views = [a for a in window.screen.areas if a.type == "VIEW_3D"]
    if not views:
        return None
    a = max(views, key=lambda v: v.width * v.height)
    r = next((g for g in a.regions if g.type == "WINDOW"), None)
    if r is None or r.width <= 1:
        return None
    from . import toolcol
    left = next((c[2] for c in toolcol.columns(window) if c[0] == a), 0)
    top = r.y + r.height
    for h in a.regions:
        if h.type in {"HEADER", "TOOL_HEADER"} and h.height > 1 and h.alignment == "TOP":
            top = min(top, h.y)
    return a, r, left, top - r.y


def groups():
    """The bar's groups, in particles.ORDER: emitters, the group, forces, mappers, conditions, then the rest (Spin, Kill, Collide...).
    New particle objects join their group by themselves."""
    from . import particles
    known = (particles.EMITTERS, (particles.GROUP,), particles.FORCES, particles.MAPPERS, getattr(particles, "CONDITIONS", ()))
    out = [tuple(k for k in particles.ORDER if k in g) for g in known]
    out.append(tuple(k for k in particles.ORDER if not any(k in g for g in known)))
    return [g for g in out if g]


def _items():
    from . import particles
    out = []
    for g in groups():
        if out:
            out.append(None)
        for k in g:
            if k in particles.LABELS:
                out.append({"kind": k, "label": particles.LABELS[k], "tip": particles.TIPS.get(k, particles.LABELS[k])})
    return out


def _layout(window):
    """(host, [(x0, y0, x1, y1, item)]) in region pixels."""
    host = _host(window)
    if host is None:
        return None, []
    a, r, left, top = host
    s = _scale()
    y, boxes = top - TOP * s, []
    for it in _items():
        if it is None:
            y -= GAP * s
            continue
        boxes.append((left + 4 * s, y - ROW * s, left + (WIDTH - 4) * s, y, it))
        y -= ROW * s
    return host, boxes


def _picture(kind):
    """Modern: the coral pt_ picture; Classic: Blender's icon tinted coral (icons/<icon>__particles.png)."""
    import os
    from . import icon_map, icons, particles, style
    if style.is_modern():
        return style.pic_path(icon_map.KIND.get(kind))
    icon = particles.ICONS.get(kind)
    p = os.path.join(icons.DIR, f"{icon.lower()}__particles.png") if icon else None
    return p if p and style.file_exists(p) else None


def _back(area):
    from . import toolcol
    c = toolcol._bg(area)
    return (min(1.0, c[0] + LIFT), min(1.0, c[1] + LIFT), min(1.0, c[2] + LIFT), 1.0)


def _draw():
    context = bpy.context
    region, area = context.region, context.area
    if region is None or region.type != "WINDOW" or area is None or area.type != "VIEW_3D":
        return
    host, boxes = _layout(context.window)
    if host is None or host[0] != area:
        return
    import gpu
    from . import toolcol
    s, left, top = _scale(), host[2], host[3]
    bottom = (boxes[-1][1] - TOP * s) if boxes else top
    strip._rect(left, max(0, bottom), left + WIDTH * s, top, _back(area))
    gpu.state.blend_set("ALPHA")
    for (_a, y0, _b, _c, _i), (_d, _e, _f, y1, _j) in zip(boxes, boxes[1:]):
        y = round((y0 + y1) / 2)                          # midway between two items (across a group's gap too)
        strip._rect(left + 6 * s, y, left + (WIDTH - 6) * s, y + max(1, round(s)), LINE)
    gpu.state.blend_set("NONE")
    blf.size(0, TEXT * s)
    for x0, y0, x1, y1, it in boxes:
        if it["label"] == _state["hover"]:
            strip._round_rect(x0, y0 + 1, x1, y1 - 1, strip.RADIUS * s, strip.HOVER)
        tx = x0 + 8 * s
        path = _picture(it["kind"])
        if path:
            size = ICON * s
            strip._icon(path, x0 + 6 * s, y0 + (y1 - y0 - size) / 2, size)
            tx = x0 + 6 * s + size + 8 * s
        gpu.state.blend_set("ALPHA")
        blf.color(0, *TEXT_COLOR)
        th = blf.dimensions(0, "Xg")[1]
        blf.position(0, round(tx), round((y0 + y1 - th) / 2 + 2 * s), 0)
        blf.draw(0, it["label"])
        gpu.state.blend_set("NONE")


def _draw_tip():
    if not _tip.get("shown") or bpy.context.region is None or bpy.context.region.type != "WINDOW":
        return
    region = bpy.context.region
    s = _scale()
    blf.size(0, strip.TIP_TEXT * s)
    tw = blf.dimensions(0, _tip["text"])[0]
    w, h = tw + 14 * s, strip.TIP_TEXT * s + 10 * s
    rx, ry = _tip["x"] + 6 * s - region.x, _tip["y"] - h / 2 - region.y
    if rx > region.width or rx + w < 0 or ry > region.height or ry + h < 0:
        return
    import gpu
    strip._round_rect(rx, ry, rx + w, ry + h, 3 * s, strip.TIP_BORDER)
    strip._round_rect(rx + 1, ry + 1, rx + w - 1, ry + h - 1, 2.5 * s, strip.TIP_BG)
    gpu.state.blend_set("ALPHA")
    blf.color(0, *strip.TIP_COLOR)
    blf.position(0, rx + 7 * s, ry + 7 * s, 0)
    blf.draw(0, _tip["text"])
    gpu.state.blend_set("NONE")


def _under(window, mx, my):
    """(host, box) under a window position; host None when the pointer is not over the bar."""
    host, boxes = _layout(window)
    if host is None:
        return None, None
    a, r, left, top = host
    x, y = mx - r.x, my - r.y
    bottom = (boxes[-1][1] - TOP * _scale()) if boxes else top
    if not (left <= x < left + WIDTH * _scale() and bottom <= y < top):
        return None, None
    return host, next((b for b in boxes if b[0] <= x <= b[2] and b[1] <= y <= b[3]), None)


def _redraw(window):
    for a in window.screen.areas:
        if a.type == "VIEW_3D":
            a.tag_redraw()


def _tip_tick():
    if not _tip or _tip.get("shown"):
        return None
    if time.time() - _tip["t"] < strip.TIP_DELAY:
        return 0.05
    _tip["shown"] = True
    for w in bpy.context.window_manager.windows:
        _redraw(w)
    return None


class BLENDA4D_OT_partbar(bpy.types.Operator):
    bl_idname = "blenda4d.partbar"
    bl_label = "Particle tool bar"
    bl_description = "Takes the pointer while it is over the Particles tab's tool bar"
    bl_options = {"INTERNAL"}

    def invoke(self, context, event):
        if _state["running"] or _under(context.window, event.mouse_x, event.mouse_y)[0] is None:
            return {"PASS_THROUGH"}
        self._window = context.window
        _state["running"] = True
        context.window_manager.modal_handler_add(self)
        self._hover(event)
        return {"RUNNING_MODAL"}

    def _hover(self, event):
        host, box = _under(self._window, event.mouse_x, event.mouse_y)
        name = box[4]["label"] if box else None
        if name != _state["hover"]:
            _state["hover"] = name
            _tip.clear()
            if box is not None:
                r = host[1]
                _tip.update(text=box[4]["tip"], x=r.x + box[2], y=r.y + (box[1] + box[3]) / 2, t=time.time(), shown=False)
                if not bpy.app.timers.is_registered(_tip_tick):
                    bpy.app.timers.register(_tip_tick, first_interval=strip.TIP_DELAY)
            _redraw(self._window)
        return host, box

    def _end(self):
        _state.update(running=False, hover=None)
        _tip.clear()
        _redraw(self._window)

    def modal(self, context, event):
        host, box = self._hover(event)
        if host is None or event.type == "WINDOW_DEACTIVATE":
            self._end()
            return {"CANCELLED", "PASS_THROUGH"}
        if event.type == "LEFTMOUSE" and event.value == "PRESS":
            if box is not None:
                _tip.clear()
                make(self._window, box[4]["kind"])
            return {"RUNNING_MODAL"}
        if event.type in {"LEFTMOUSE", "MOUSEMOVE", "INBETWEEN_MOUSEMOVE", "RIGHTMOUSE", "MIDDLEMOUSE"}:
            return {"RUNNING_MODAL"}
        return {"PASS_THROUGH"}

    def cancel(self, context):
        _state.update(running=False, hover=None)


def make(window, kind):
    """Make a particle object, as its create button does."""
    host = _host(window)
    kw = {"window": window, "screen": window.screen}
    if host is not None:
        kw.update(area=host[0], region=host[1])
    with bpy.context.temp_override(**kw):
        bpy.ops.blenda4d.add_kind("INVOKE_DEFAULT", kind=kind)
    _redraw(window)


classes = (BLENDA4D_OT_partbar,)


@bpy.app.handlers.persistent
def _loaded(_file):
    _state.update(running=False, hover=None)
    _tip.clear()


def register():
    _state.update(running=False, hover=None)
    for c in classes:
        bpy.utils.register_class(c)
    for fn in (_draw, _draw_tip):
        _handles.append(bpy.types.SpaceView3D.draw_handler_add(fn, (), "WINDOW", "POST_PIXEL"))
    if _loaded not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_loaded)
    kc = bpy.context.window_manager.keyconfigs.addon
    if kc:
        km = kc.keymaps.new(name="3D View Generic", space_type="VIEW_3D", region_type="WINDOW")
        _keymaps.append((km, km.keymap_items.new(BLENDA4D_OT_partbar.bl_idname, "MOUSEMOVE", "ANY", head=True)))


def unregister():
    if _loaded in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_loaded)
    for km, kmi in _keymaps:
        try:
            km.keymap_items.remove(kmi)
        except (ReferenceError, RuntimeError):
            pass
    _keymaps.clear()
    while _handles:
        bpy.types.SpaceView3D.draw_handler_remove(_handles.pop(), "WINDOW")
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
