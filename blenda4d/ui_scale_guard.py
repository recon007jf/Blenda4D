# SPDX-License-Identifier: GPL-3.0-or-later
"""A guard on the interface size (Preferences > Interface > Resolution Scale).

Set too high, the interface grows so large that the setting itself is out of reach (Joseph set 6.0 by accident,
Dec 8 2026). Above LIMIT, once the value stops changing, Blenda asks whether to keep it. Unless the answer is Keep
within WAIT seconds, the scale goes back to the last size below LIMIT, as a screen resolution change does on a
desktop: the safe answer needs no click. The question is a notice Blenda draws at a fixed size in the largest area,
so a huge scale cannot push it out of sight."""
import time

import bpy

LIMIT = 1.8                  # the largest scale taken without asking
WAIT = 15.0                  # seconds before an unanswered change goes back

_s = {"ok": None, "last": None, "steady": 0, "ask": None, "until": 0.0}


def _prefs():
    return bpy.context.preferences.view


def _main_window():
    wm = bpy.context.window_manager
    if wm is None or not wm.windows:
        return None
    return max(wm.windows, key=lambda w: w.width * w.height)


def _back():
    _prefs().ui_scale = _s["ok"]
    _s["ask"] = None


# --- the notice: drawn by Blenda at a fixed size (not scaled with the interface), so it is never too big to see, and
# it closes itself when time runs out (a Blender dialog cannot be closed from Python, and stacked up) -----------------
W_PX, H_PX, BTN_W, BTN_H = 420, 128, 120, 30


def _rects(region):
    px = bpy.context.preferences.system.pixel_size
    w, h = W_PX * px, H_PX * px
    x0, y0 = (region.width - w) / 2, (region.height - h) / 2
    bw, bh, pad = BTN_W * px, BTN_H * px, 14 * px
    keep = (x0 + w - pad - bw, y0 + pad, x0 + w - pad, y0 + pad + bh)
    back = (keep[0] - pad / 2 - bw, y0 + pad, keep[0] - pad / 2, y0 + pad + bh)
    return (x0, y0, x0 + w, y0 + h), keep, back


def _box(r, col):
    import gpu
    from gpu_extras.batch import batch_for_shader
    sh = gpu.shader.from_builtin("UNIFORM_COLOR")
    b = batch_for_shader(sh, "TRIS", {"pos": [(r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3])]},
                         indices=[(0, 1, 2), (0, 2, 3)])
    sh.uniform_float("color", col)
    b.draw(sh)


def _text(x, y, t, size, col=(0.92, 0.92, 0.92, 1.0)):
    import blf
    blf.size(0, size)
    blf.color(0, *col)
    blf.position(0, x, y, 0)
    blf.draw(0, t)


def _centre(r, t, size):
    import blf
    blf.size(0, size)
    w, h = blf.dimensions(0, t)
    _text((r[0] + r[2] - w) / 2, (r[1] + r[3] - h) / 2 + 1, t, size)


def _draw(op):
    ctx = bpy.context
    if ctx.area is None or ctx.area.as_pointer() != _s.get("area") or _s["ask"] is None:
        return
    import gpu
    px = ctx.preferences.system.pixel_size
    box, keep, back = _rects(ctx.region)
    gpu.state.blend_set("ALPHA")
    _box((box[0] - px, box[1] - px, box[2] + px, box[3] + px), (0.95, 0.65, 0.25, 1.0))
    _box(box, (0.11, 0.11, 0.12, 0.97))
    _box(keep, (0.30, 0.30, 0.32, 1.0))
    _box(back, (0.33, 0.42, 0.52, 1.0))
    left = max(0, int(_s["until"] - time.monotonic() + 0.99))
    _text(box[0] + 16 * px, box[3] - 30 * px, "Keep this interface size?", 15 * px)
    _text(box[0] + 16 * px, box[3] - 56 * px,
          f"Resolution Scale is {_s['ask']:.2f}. Back to {_s['ok']:.2f} in {left} s.", 12 * px, (0.8, 0.8, 0.8, 1))
    _centre(back, "Go Back", 12 * px)
    _centre(keep, "Keep", 12 * px)
    gpu.state.blend_set("NONE")


class BLENDA4D_OT_ui_scale_keep(bpy.types.Operator):
    bl_idname = "blenda4d.ui_scale_keep"
    bl_label = "Keep This Interface Size?"
    bl_description = "Keep the large interface size, or go back to the last one"
    bl_options = {"INTERNAL"}

    def invoke(self, context, event):
        area = context.area
        reg = next((r for r in area.regions if r.type == "WINDOW"), None) if area is not None else None
        if reg is None:
            return {"CANCELLED"}
        _s["area"] = area.as_pointer()
        self._area, self._reg = area, reg
        self._space = type(area.spaces.active)
        self._h = self._space.draw_handler_add(_draw, (self,), "WINDOW", "POST_PIXEL")
        self._t = context.window_manager.event_timer_add(0.5, window=context.window)
        context.window_manager.modal_handler_add(self)
        area.tag_redraw()
        return {"RUNNING_MODAL"}

    def _end(self, context):
        self._space.draw_handler_remove(self._h, "WINDOW")
        context.window_manager.event_timer_remove(self._t)
        for w in context.window_manager.windows:
            for a in w.screen.areas:
                a.tag_redraw()

    def modal(self, context, event):
        if _s["ask"] is None:                             # gone back, or changed again: the notice goes
            self._end(context)
            return {"CANCELLED"}
        if event.type == "TIMER":
            self._area.tag_redraw()
            return {"PASS_THROUGH"}
        if event.type == "LEFTMOUSE" and event.value == "PRESS":
            r = self._reg
            x, y = event.mouse_x - r.x, event.mouse_y - r.y
            _box_r, keep, back = _rects(r)
            if keep[0] <= x <= keep[2] and keep[1] <= y <= keep[3]:
                _s["ok"] = _s["ask"]                     # kept: no more asking for this size
                _s["ask"] = None
                self._end(context)
                return {"FINISHED"}
            if back[0] <= x <= back[2] and back[1] <= y <= back[3]:
                _back()
                self._end(context)
                return {"CANCELLED"}
            if _box_r[0] <= x <= _box_r[2] and _box_r[1] <= y <= _box_r[3]:
                return {"RUNNING_MODAL"}                 # a click on the notice stays there
        return {"PASS_THROUGH"}


def _tick():
    try:
        s = round(_prefs().ui_scale, 3)
    except AttributeError:
        return 1.0
    if _s["ok"] is None:                                  # at start the saved size is the user's own choice
        _s["ok"] = s
    if _s["ask"] is not None:
        if s != _s["ask"]:                                # changed again meanwhile: judged afresh below
            _s["ask"] = None
        elif time.monotonic() >= _s["until"]:
            _back()                                       # unanswered: back to the last size (the notice closes)
            return 0.5
        else:
            return 0.5
    if s <= LIMIT:
        _s["ok"], _s["last"], _s["steady"] = s, s, 0
        return 0.5
    if s == _s["ok"]:
        return 0.5
    if s != _s["last"]:                                   # still being dragged: wait for it to settle
        _s["last"], _s["steady"] = s, 0
        return 0.5
    _s["steady"] += 1
    if _s["steady"] < 2:
        return 0.5
    _s["ask"], _s["until"] = s, time.monotonic() + WAIT
    w = _main_window()
    if w is not None:
        area = max(w.screen.areas, key=lambda a: a.width * a.height)
        reg = next((r for r in area.regions if r.type == "WINDOW"), None)
        try:
            with bpy.context.temp_override(window=w, screen=w.screen, area=area, region=reg):
                bpy.ops.blenda4d.ui_scale_keep("INVOKE_DEFAULT")
        except RuntimeError as e:
            print("Blenda 4D: interface size", e)
    return 0.5


def register():
    bpy.utils.register_class(BLENDA4D_OT_ui_scale_keep)
    if not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=2.0, persistent=True)


def unregister():
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)
    bpy.utils.unregister_class(BLENDA4D_OT_ui_scale_keep)
