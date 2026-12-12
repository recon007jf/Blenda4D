# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed tops (Joseph, Dec 8): a manager's title, menu bar and icon row stay at the top while its list scrolls.

A Blender panel region scrolls as a whole, so whatever is drawn at its top scrolls away with the list under it. In the
Material Manager, the Asset Browser and the Attribute Manager (in their own areas or as tabs of one another) the top is
kept in place this way, with no area added, so tab groups, floating windows, both styles and saved layouts are as before:
  - top() lays the title, menus and icon row out lower by exactly as much as the region is scrolled, so they land at
    the top of what shows, every redraw;
  - the list under them (rows()) leaves out the rows scrolled up under that top and starts right under it, so the
    list moves on by whole rows, as Blender's own lists and Blenda's drawn ones do. end() keeps the page as tall as
    before, so the scroll bar, the wheel, the trackpad and edge scrolling (edgescroll.py) work as they did; a click
    is put on its row with shift(). A page of any rows (the Attribute Manager's) goes through Skip (below), which
    leaves out whole items instead.
The Object Manager's top is an area of its own (OM_HEAD); pages drawn by Blenda itself (Layers, Variations) keep
their own menu row in place."""
import bpy

GAP = 4                      # the panel's own spacing above an item, pixels at scale 1: the spacer takes it into account
_now = {}                    # region pointer -> pixels the top was laid out lower by, in this redraw
_lists = {}                  # region pointer -> {list: (its full height, what is drawn of it, pixels moved up by, first row)}


def _scale():
    return bpy.context.preferences.system.ui_scale


def scrolled(region):
    """How many pixels the region's content is scrolled up (0 at the top)."""
    if region is None or region.type != "WINDOW":
        return 0
    try:
        top = region.view2d.region_to_view(0, region.height)[1]
    except (AttributeError, ValueError):
        return 0
    return max(0, int(round(-top)))


def _space(layout, px):
    """An empty band exactly px pixels high (a separator is 6 pixels per unit of factor at scale 1)."""
    if px > 0:
        layout.separator(factor=(px + 0.5) / (6.0 * _scale()))


def top(layout, context):
    """Call first in the panel: the rest of the top that follows is laid out where the region's top shows now."""
    region = context.region
    begin(context)
    s = scrolled(region)
    gap = round(GAP * _scale())
    used = s if s > gap else 0                            # the spacer brings the panel's own spacing with it
    _space(layout, used - gap)
    if region is not None:
        _now[region.as_pointer()] = used
    return used


def offset(context):
    """Pixels the top was laid out lower by in this redraw of the region (0 when not pinned)."""
    region = context.region
    return _now.get(region.as_pointer(), 0) if region is not None else 0


def offset_of(region):
    """offset(), for a region outside its redraw (a click being placed on a row)."""
    return _now.get(region.as_pointer(), 0) if region is not None else 0


def clear(context):
    """This region's page is not pinned (another page shown here): nothing is laid out lower."""
    if context.region is not None:
        _now.pop(context.region.as_pointer(), None)
        _lists.pop(context.region.as_pointer(), None)


def rows(context, heights, key="list"):
    """The index of the first row to draw in a list under the pinned top: the first row not scrolled up under it,
    drawn right under the top, so the list moves on by whole rows as it is scrolled, as Blender's own lists do.
    `heights`: each row's height in pixels, including the space after it, in order; `key` names the list when a page
    has more than one side by side. Call end() after the page."""
    region = context.region
    s = offset(context)
    whole = sum(heights)
    y, k = 0.0, 0
    if s > 0:
        for h in heights:
            if y >= s:
                break
            y += h
            k += 1
    if region is not None:
        _lists.setdefault(region.as_pointer(), {})[key] = (whole, whole - y, y - s if s > 0 else 0, k)
    return k


def _got(region, key):
    got = _lists.get(region.as_pointer(), {}) if region is not None else {}
    return got.get(key)


def shift(region, key="list"):
    """Pixels this list was moved up by in the region's last redraw: a row shows where it would be unpinned, less
    this. 0 when not pinned."""
    got = _got(region, key)
    return got[2] if got else 0


def first(region, key="list"):
    """The first row this list drew in the region's last redraw (the ones before it are under the pinned top)."""
    got = _got(region, key)
    return got[3] if got else 0


def end(layout, context):
    """After the page: an empty band at its foot that keeps the page as tall as unpinned, so the region's scroll
    range (and the scroll bar) stays as it was."""
    region = context.region
    got = list(_lists.get(region.as_pointer(), {}).values()) if region is not None else []
    s = offset(context)
    if s > 0 and got:
        _space(layout, int(round(max(g[0] for g in got) - s - max(g[1] for g in got))))


def begin(context):
    """A new redraw of the region: forget its lists."""
    if context.region is not None:
        _lists[context.region.as_pointer()] = {}


# --- a page of any rows (the Attribute Manager's pages) -------------------------------------------------------------------
# Rows are only known as they are drawn. Skip stands in for the page's layout: each thing the page puts in it (a setting,
# a row, a box...) is one item; while the items so far would still be under the pinned top they go into a _Sink, which
# draws nothing and counts their rows; the first item past that is drawn right under the top. So the page moves on by
# whole items as it is scrolled.
_LEAVES = {"prop", "operator", "label", "menu", "prop_enum", "prop_menu_enum", "operator_menu_enum", "prop_search",
           "popover", "template_ID", "template_any_ID", "template_icon", "template_color_picker", "template_list",
           "operator_menu_hold", "prop_with_popover", "prop_with_menu", "props_enum", "template_ID_preview",
           "template_preview", "template_curve_mapping", "template_color_ramp", "template_node_view", "template_image",
           "template_modifiers", "template_constraints", "template_shaderfx", "template_greasepencil_color"}
_TALL = {"template_list": 5, "template_curve_mapping": 8, "template_color_ramp": 4, "template_color_picker": 8,
         "template_preview": 9, "template_ID_preview": 5, "template_image": 6}
_ACROSS = {"row", "split"}                    # sub-layouts that put what is in them side by side
_MAKERS = {"row", "column", "box", "split", "grid_flow", "column_flow"}
_VALUES = {"scale_x": 1.0, "scale_y": 1.0, "ui_units_x": 0.0, "ui_units_y": 0.0, "enabled": True, "active": True,
           "alert": False, "use_property_split": False, "use_property_decorate": False, "emboss": "NORMAL",
           "alignment": "EXPAND", "direction": "VERTICAL", "operator_context": "INVOKE_DEFAULT", "active_default": False,
           "activate_init": False}


_open = {}                   # (region pointer, fold-out section idname) -> open, as last drawn (remember_panel)


def remember_panel(idname, is_open):
    """A fold-out section drawn for real: whether it is open, so the same section scrolled up under the pinned top is
    counted at its full height (an open one left out as one row made the page shorter, and the scroll stopped short)."""
    region = bpy.context.region
    if region is not None:
        _open[(region.as_pointer(), idname)] = is_open


def _is_open(name, a, kw):
    if name == "panel_prop":                             # its open state is the property it names
        try:
            data, prop = (list(a) + [kw.get("data"), kw.get("property")])[:2]
            return bool(getattr(data, prop))
        except (AttributeError, TypeError):
            return False
    idname = a[0] if a else kw.get("idname")
    closed = a[1] if len(a) > 1 else kw.get("default_closed", False)
    region = bpy.context.region
    got = _open.get((region.as_pointer(), idname)) if region is not None else None
    return (not closed) if got is None else got


class _Sink:
    """Takes everything drawn into an item scrolled up under the pinned top, draws none of it, and counts its rows."""
    __slots__ = ("_kids", "_across", "_scale")

    def __init__(self, across=False):
        object.__setattr__(self, "_kids", [])
        object.__setattr__(self, "_across", across)
        object.__setattr__(self, "_scale", 1.0)

    def rows(self):
        got = [k.rows() if isinstance(k, _Sink) else k for k in self._kids]
        return (max(got, default=0) if self._across else sum(got)) * self._scale

    def __getattr__(self, name):
        if name in _VALUES:
            return _VALUES[name]
        if name.startswith("_"):                            # not a layout call: a stand-in looking for the layout under
            raise AttributeError(name)                      # it (sliders.prop) finds none, and draws into this sink

        def call(*_a, **kw):
            if name in _MAKERS:
                sub = _Sink(across=name in _ACROSS)
                self._kids.append(sub)
                return sub
            if name in ("panel", "panel_prop"):             # a fold-out section: its header, and its body when open
                self._kids.append(1)
                if not _is_open(name, _a, kw):
                    return _Sink(), None
                body = _Sink()
                self._kids.append(body)
                return _Sink(), body
            if name == "separator":
                self._kids.append(0.3 * kw.get("factor", _a[0] if _a else 1.0))
                return None
            if name in _LEAVES:
                self._kids.append(_TALL.get(name, kw.get("rows", 1) if name == "template_list" else 1))
                return _Sink() if name == "operator" else None
            return None
        return call

    def __setattr__(self, name, value):
        if name == "scale_y" and isinstance(value, (int, float)) and value > 0:
            object.__setattr__(self, "_scale", float(value))


class _State:
    __slots__ = ("s", "y", "last", "on")

    def __init__(self, s):
        self.s, self.y, self.last, self.on = s, 0.0, None, s <= 0   # on: drawing for real (the items now show)


class Skip:
    """Stands in for a page's layout under the pinned top (see above). then() goes on counting in a sub-layout made
    outside it; call end() after the page."""
    __slots__ = ("_l", "_st")

    def __init__(self, layout, context=None, state=None):
        object.__setattr__(self, "_l", layout)
        object.__setattr__(self, "_st", state or _State(offset(context)))

    def then(self, layout):
        self._settle()
        return Skip(layout, state=self._st)

    @property
    def _on(self):
        return self._st.on

    def _row_px(self, rows):
        unit = 20 * _scale()
        return rows * unit + (2 * _scale() if rows else 0)    # an item's rows and the column's spacing after it

    def _settle(self):
        """The item before this one, now that all it holds is known, counted in."""
        st = self._st
        if st.last is not None:
            st.y += self._row_px(st.last.rows() if isinstance(st.last, _Sink) else st.last)
            st.last = None
        if st.y >= st.s:
            st.on = True

    def __getattr__(self, name):
        attr = getattr(self._l, name)
        if self._on or not callable(attr) or name in ("context_pointer_set", "context_string_set"):
            return attr

        def call(*a, **kw):
            self._settle()
            if self._on:
                return attr(*a, **kw)
            sink = _Sink(across=name in _ACROSS)
            out = getattr(sink, name)(*a, **kw)
            self._st.last = sink if name in _MAKERS or name in ("panel", "panel_prop") else (sink._kids[-1] if sink._kids else 0)
            if name in _MAKERS:
                return sink._kids[-1]
            return out
        return call

    def __setattr__(self, name, value):
        setattr(self._l, name, value)

    def end(self, layout):
        """After the page: the band that keeps it as tall as unpinned (what was left out, less the scroll)."""
        self._settle()
        st = self._st
        if st.s > 0 and st.on:
            _space(layout, int(round(st.y - st.s)))
