# SPDX-License-Identifier: GPL-3.0-or-later
"""Edge scroll: while something is dragged in a manager's list, holding it near the list's top or bottom edge (or
past it) scrolls the list that way, slowly at first and faster the further out, until the end of the list. The same
in every manager with a long list (Joseph, Dec 8): Object Manager, Material Manager, Layers, Render Queue.

A drag operator keeps one EdgeScroll: start() when the drag begins (it adds a timer, so the list keeps scrolling while
the mouse is still), tick() on every mouse move and timer event, stop() when the drag ends."""
import time

import bpy

TICK = 0.02                 # seconds between scroll steps
BAND = 1.5                  # units from the edge where scrolling starts
RATE_MIN, GAIN, RATE_MAX = 3.0, 25.0, 120.0   # units a second: at the band's edge, the gain with depth, the cap


def unit_px(region):
    """One list row in region pixels, at the interface scale and the region's zoom."""
    scale = bpy.context.preferences.system.ui_scale
    try:
        v2d = region.view2d
        zoom = (v2d.view_to_region(0, 0, clip=False)[1] - v2d.view_to_region(0, -1000, clip=False)[1]) / 1000
    except (AttributeError, ZeroDivisionError):
        zoom = 1.0
    return max(8.0, 20.0 * scale * max(zoom, 0.25))


class EdgeScroll:
    def __init__(self):
        self.timer = None
        self.area = self.region = None
        self._tick = None
        self._carry = 0.0
        self.moved_px = 0

    def start(self, context, area, region):
        self.area, self.region = area, region
        if self.timer is None:
            self.timer = context.window_manager.event_timer_add(TICK, window=context.window)

    def stop(self, context):
        if self.timer is not None:
            context.window_manager.event_timer_remove(self.timer)
            self.timer = None
        self._tick = None
        self._carry = 0.0

    def tick(self, context, event, unit=None):
        """Scroll if the mouse is in the edge band (or above or below the list, within its width). True if the list
        moved, so the caller can work out the drop place again."""
        r = self.region
        if r is None or not r.x <= event.mouse_x < r.x + r.width:
            self._tick = None
            return False
        u = unit or unit_px(r)
        band = BAND * u
        y = event.mouse_y - r.y
        up = y > r.height - band
        depth = (y - (r.height - band)) / band if up else (band - y) / band if y < band else 0.0
        if depth <= 0:
            self._tick = None
            self._carry = 0.0
            return False
        now = time.monotonic()
        dt = min(0.1, now - (self._tick if self._tick is not None else now - TICK))
        self._tick = now
        rate = min(RATE_MAX, RATE_MIN + GAIN * min(depth, 4.0) ** 1.5)
        self._carry += rate * u * dt
        step = int(self._carry)
        if step < 1:
            return False
        self._carry -= step
        v2d = r.view2d
        before = v2d.region_to_view(0, 0)[1]
        try:
            with context.temp_override(window=context.window, area=self.area, region=r):
                bpy.ops.view2d.pan(deltax=0, deltay=step if up else -step)
        except (RuntimeError, TypeError):
            return False
        r.tag_redraw()
        after = v2d.region_to_view(0, 0)[1]
        try:                                                # how far the list moved, in region pixels (+ = content up)
            self.moved_px = v2d.view_to_region(0, before, clip=False)[1] - v2d.view_to_region(0, after, clip=False)[1]
        except (TypeError, ValueError):
            self.moved_px = 0
        return after != before                              # False at the end of the list

    def rows(self, event, region, top, bottom, unit):
        """For lists that scroll a row at a time (Layers, Variations): how many rows to move now, + down the list,
        - up, 0 when the mouse is not in the band inside `top` and `bottom` (region y of the list's top and bottom)."""
        if not region.x <= event.mouse_x < region.x + region.width:
            self._tick = None
            return 0
        band = BAND * unit
        y = event.mouse_y - region.y
        up = y > top - band
        depth = (y - (top - band)) / band if up else (bottom + band - y) / band if y < bottom + band else 0.0
        if depth <= 0:
            self._tick = None
            self._carry = 0.0
            return 0
        now = time.monotonic()
        dt = min(0.1, now - (self._tick if self._tick is not None else now - TICK))
        self._tick = now
        self._carry += min(RATE_MAX, RATE_MIN + GAIN * min(depth, 4.0) ** 1.5) * dt
        n = int(self._carry)
        self._carry -= n
        return -n if up else n
