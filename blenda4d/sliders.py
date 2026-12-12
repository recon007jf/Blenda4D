# SPDX-License-Identifier: GPL-3.0-or-later
"""Every number on an Attribute Manager page is a number field and, beside it, a slider with a dot (Joseph's design D,
10 Dec 2026; the look is in the notes: slider_D_spec.md).

The field is Blender's own number field: units, dragging on it, typing, Undo, keys and its right-click menu are
Blender's. It takes any value. The slider has a fixed range for each setting (it never changes with the value); past
either end the dot sits at that end and turns orange.

Blender can't draw a control like the slider and doesn't tell an add-on where it put an item. So the slider's place is
held by two small coded pictures, one at each end of it. After Blender has drawn the page, Blenda finds them in what was
drawn and draws the slider over that place. A press there (the Property Editor key map) drags the dot.
Nothing is stored but the setting's own value."""
import bpy
import gpu
from gpu_extras.batch import batch_for_shader

from . import sliders_classic, style

_PASS = {"emboss", "icon_only", "expand", "slider", "toggle", "invert_checkbox"}
_FLOAT_KINDS = {"NONE", "FACTOR", "PERCENTAGE", "UNSIGNED", "PIXEL", "DISTANCE", "ANGLE", "TIME", "TIME_ABSOLUTE",
                "DISTANCE_CAMERA", "POWER", "TEMPERATURE", "WAVELENGTH", "MASS"}
INT_STEPS = (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 10000, 100000, 1000000)
FLOAT_STEPS = (0.1, 0.2, 0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 50.0, 100.0, 200.0, 500.0, 1000.0, 10000.0, 100000.0, 1000000.0)
WIDE = 1000.0                # a soft range wider than this: the slider's range comes from the setting's default
NO_END = 1e6                 # a soft limit this far out: no limit
FIELD_UNITS = 3.6            # the number field's width in layout units (72 points)
COLOURS = ((0, 0, 0), (0, 0, 1), (0, 1, 0), (0, 1, 1), (1, 0, 0), (1, 1, 0), (1, 1, 1))   # no magenta: that marks
CODES = len(COLOURS) ** 3                                                                # a picture's left band
END = CODES - 1              # the code of the picture at a slider's right end; the others number the sliders

_cells = {}                  # region pointer -> {"list": [(value, low, high, name, target, lit)], "drawn": bool}
_rects = {}                  # (region pointer, cell) -> (x0, y0, x1, y1) where the slider was drawn last
_icons = {}                  # cell -> icon id of its coded picture
_previews = []
_BARRED = {"FACTOR", "PERCENTAGE"}  # Blender always draws these with a bar in the field: shown through a plain twin
TWINS = 64                   # plain twins on one data-block in one drawing
_targets = {}                # (data-block pointer, twin name) -> (data-block session id, path to owner, attribute, index)
_count = {}                  # data-block pointer -> twins handed out in this drawing
_names = []
_shader = []
_handle = []
_keys = []


# --- which numbers get a slider, and its range ----------------------------------------------------------------------------
def _info(data, prop, index):
    """(rna property, value) of a single number setting, or None."""
    if not isinstance(prop, str) or prop.startswith('["'):
        return None
    try:
        p = data.bl_rna.properties.get(prop)
    except (AttributeError, ReferenceError):
        return None
    if p is None or p.type not in {"INT", "FLOAT"} or p.is_readonly:
        return None
    if p.subtype.startswith("COLOR") or (p.array_length and index < 0):
        return None
    if p.type == "FLOAT" and p.subtype not in _FLOAT_KINDS:
        return None
    try:
        v = getattr(data, prop)
        v = v[index] if index >= 0 else v
    except (AttributeError, TypeError, IndexError):
        return None
    return p, v


def _default(p, index):
    try:
        if p.array_length:
            return float(p.default_array[max(index, 0)])
        return float(p.default)
    except (AttributeError, IndexError, TypeError):
        return 0.0


def fixed_range(p, index=-1, label=None):
    """(low, high) of a setting's slider, or None (a field only). It comes from the setting alone, never its value, so
    the slider keeps its range. Settings with no limit either way (a position, an angle) have no slider."""
    lo, hi = float(p.soft_min), float(p.soft_max)
    if lo <= -NO_END and hi >= NO_END:
        return None
    if "seed" in p.identifier.lower() or "seed" in p.name.lower():
        return None                                  # a random seed is a name for a pattern: no range to slide in
    if hi - lo <= WIDE and lo > -NO_END:
        return (lo, hi) if hi > lo else None
    default = _default(p, index)                     # too wide to slide: a round top a little above the default
    percent = p.subtype == "PERCENTAGE" or (label or p.name).rstrip().endswith("%")
    if percent and lo <= 0 < hi and 0 <= default <= 100:
        return (0.0, min(100.0, hi))                 # a percentage slides from 0 to 100, as in Cinema 4D
    if lo < -WIDE and default == 0:                  # no real limits and a default of 0: nothing says how far a
        return None                                  # slider should go (a bevel size, a twist), so a field only
    steps = INT_STEPS if p.type == "INT" else FLOAT_STEPS
    need = max(2.0 * abs(default), 10.0 if p.type == "INT" else 1.0)
    top = next((s for s in steps if s >= need), steps[-1])
    if lo < -WIDE:                                   # no real lower limit (none, or a far one like -100000): from 0 when
        lo = 0.0 if default >= 0 else -top           # the default is 0 or more, else as far below zero as above
    top = min(lo + top if lo > 0 else top, hi)
    return (lo, top) if top > lo else None


# --- plain twins: a number Blender would draw with a bar, shown as a plain number ------------------------------------------
def _owner(self, t):
    """The setting's owner, looked up again from the data-block: a pointer kept from an earlier drawing can be freed
    (the owner removed, or the data-block deleted and a new one made at the same address), and reading it crashed."""
    uid, path, attr, index = t
    if self.session_uid != uid:                      # another data-block at a freed one's address
        raise ReferenceError(attr)
    return (self.path_resolve(path) if path else self), attr, index


def _twin_get(name):
    def get(self):
        t = _targets.get((self.as_pointer(), name))
        if t is not None:
            try:
                owner, attr, index = _owner(self, t)
                v = getattr(owner, attr)
                return float(v[index] if index >= 0 else v)
            except (AttributeError, ReferenceError, TypeError, IndexError, ValueError):
                pass
        return 0.0
    return get


def _twin_set(name):
    def set_(self, value):
        t = _targets.get((self.as_pointer(), name))
        if t is None:
            return
        try:
            owner, attr, index = _owner(self, t)
            p = owner.bl_rna.properties[attr]
            value = min(max(value, p.hard_min), p.hard_max)
            if index >= 0:
                getattr(owner, attr)[index] = value
            else:
                setattr(owner, attr, value)
        except (AttributeError, ReferenceError, TypeError, ValueError, KeyError, IndexError):
            pass
    return set_


def _twin(data, prop, index, kind):
    """The name of a plain twin of the setting for this drawing, or None (all taken)."""
    try:
        ident = data.id_data
        ptr = ident.as_pointer()
        path = "" if data == ident else data.path_from_id()
    except (AttributeError, ReferenceError, ValueError):
        return None
    n = _count.get(ptr, 0)
    if n >= TWINS:
        return None
    _count[ptr] = n + 1
    name = f"b4d_num_{kind}_{n}"
    _targets[(ptr, name)] = (ident.session_uid, path, prop, index)
    return name


# --- the coded pictures ---------------------------------------------------------------------------------------------------
def _icon(cell):
    """The icon of cell `cell`: 16 x 16, four bands side by side: magenta, then three whose colours give the cell's
    number. Every row of it holds the whole code, so a slider half scrolled out of view is still found."""
    icon = _icons.get(cell)
    if icon is None:
        if not _previews:
            from bpy.utils import previews
            _previews.append(previews.new())
        pv = _previews[0].new(f"b4d_dot_{cell}")
        pv.image_size = (16, 16)
        n, k = cell, len(COLOURS)
        a, b, c = COLOURS[n // (k * k) % k], COLOURS[n // k % k], COLOURS[n % k]
        row = []
        for band in ((1, 0, 1), a, b, c):
            row += (list(band) + [1.0]) * 4
        pv.image_pixels_float = row * 16
        icon = _icons[cell] = pv.icon_id
    return icon


def _find(px, s_min=0.6):
    """{code: [(x0, y_low, y_high, scale, strength)]} of the coded pictures in the region's pixels (rows from the bottom): where
    each is, and which of its rows are in view. A greyed row's pictures are drawn faded into the page; how much is
    read from the magenta band against the page just left of the picture.
    Every candidate row is read at once (numpy), not one by one: this runs on every redraw of the page."""
    import numpy as np
    q = px[..., :3].astype(np.int16)
    r, g, b = q[..., 0], q[..., 1], q[..., 2]
    mag = (r - g > 45) & (b - g > 45) & (np.abs(r - b) < 24)
    h, w = mag.shape
    start = mag.copy()
    start[:, 1:] &= ~mag[:, :-1]                    # magenta with no magenta just left of it
    last = mag.copy()
    last[:, :-1] &= ~mag[:, 1:]                     # magenta with no magenta just right of it
    ys, xs = np.nonzero(start)
    _ye, xe = np.nonzero(last)                       # (row by row, each run's end pairs with its start)
    found = {}
    if not len(ys):
        return found
    n = xe - xs + 1
    sc = n / 4.0
    ok = (sc >= s_min) & (xs >= 2)
    ys, xs, sc = ys[ok], xs[ok], sc[ok]
    page = q[ys, xs - 2].astype(np.float64)
    m = q[ys, (xs + 2 * sc).astype(np.int64)].astype(np.float64)
    alpha = (m[:, 0] - page[:, 0]) / np.maximum(255.0 - page[:, 0], 1.0)
    ok = alpha >= 0.25
    k = len(COLOURS)
    code = np.zeros(len(ys), dtype=np.int64)
    lookup = {col: i for i, col in enumerate(COLOURS)}
    for off in (6, 10, 14):                          # the middles of the three colour bands
        xx = (xs + off * sc).astype(np.int64)
        ok &= xx < w
        c = (q[ys, np.minimum(xx, w - 1)] - page * (1.0 - alpha)[:, None]) / np.where(alpha > 0, alpha, 1.0)[:, None]
        ok &= ~np.any(np.abs(np.clip(c, 0, 255) - np.where(c > 127, 255, 0)) > 70, axis=1)   # a clean band colour
        bits = c > 127
        idx = np.array([lookup.get((int(b0), int(b1), int(b2)), -1) for b0, b1, b2 in bits.tolist()], dtype=np.int64) \
            if len(bits) else np.zeros(0, dtype=np.int64)
        ok &= idx >= 0
        code = code * k + np.maximum(idx, 0)
    for y, x, s, a, cd in zip(ys[ok].tolist(), xs[ok].tolist(), sc[ok].tolist(), alpha[ok].tolist(), code[ok].tolist()):
        spots = found.setdefault(cd, [])
        for sp in spots:
            if abs(sp[0] - x) <= 2 and sp[1] - 2 <= y <= sp[2] + 2:
                sp[1], sp[2] = min(sp[1], y), max(sp[2], y)
                break
        else:
            spots.append([x, y, y, s, a])
    return {code: [tuple(sp) for sp in spots if sp[2] - sp[1] + 1 >= 3]       # a few rows: not a stray dot
            for code, spots in found.items()}


def _place(px, start, end):
    """(x0, y0, x1, y1, background) of the slider whose end pictures were found at `start` and `end`."""
    h, w = px.shape[:2]
    x, y_low, y_high, s = start[:4]
    ex = end[0]
    if y_low > 0 and y_high < h - 1:
        ym = (y_low + y_high) * 0.5
    elif y_low <= 0:                                 # cut by the region's bottom: the top row is the picture's top
        ym = y_high - 7.5 * s
    else:
        ym = y_low + 7.5 * s
    x0, x1 = x - 2 * s, ex + 18 * s
    yb = min(max(int((y_low + y_high) // 2), 0), h - 1)
    bx = min(int(x + 16 * s + 3), w - 1)             # just right of the left picture: the page itself
    bg = px[yb, bx, :3]
    return x0, ym - 10 * s, x1, ym + 10 * s, tuple(float(c) / 255.0 for c in bg)


def _pairs(found):
    """{cell: (start, end)}: each slider's left picture with the right-end picture on the same row."""
    ends = found.get(END, [])
    out = {}
    for code, starts in found.items():
        if code == END:
            continue
        for st in starts:
            best = None
            for en in ends:
                if en[0] > st[0] and min(st[2], en[2]) - max(st[1], en[1]) >= 0:
                    if best is None or en[0] < best[0]:
                        best = en
            if best is not None:
                out[code] = (st, best)
    return out


# --- drawing --------------------------------------------------------------------------------------------------------------
_VERT = """
void main()
{
  ppos = pos;
  gl_Position = ModelViewProjectionMatrix * vec4(pos, 0.0, 1.0);
}
"""

_FRAG = """
vec3 hexc(float r, float g, float b) { return vec3(r, g, b) / 255.0; }
float box(vec2 p, vec2 lo, vec2 hi, float rad)
{
  vec2 c = (lo + hi) * 0.5;
  vec2 q = abs(p - c) - ((hi - lo) * 0.5 - vec2(rad));
  return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - rad;
}
vec4 over_(vec4 under, vec3 col, float a) { return vec4(mix(under.rgb, col, a), max(under.a, a)); }
void main()
{
  float s = geo.w;
  vec2 p = ppos;
  vec4 c = vec4(bg.rgb, 1.0);
  /* the track: fully rounded, a faint shadow inside at its top and a faint light line under it */
  float tr = (track.w - track.y) * 0.5;
  float dt = box(p, track.xy, track.zw, tr);
  float below = box(p + vec2(0.0, s), track.xy, track.zw, tr);
  c = over_(c, vec3(1.0), 0.04 * clamp(-below + 0.5, 0.0, 1.0) * clamp(dt + 0.5, 0.0, 1.0));
  float inside = clamp(0.5 - dt, 0.0, 1.0);
  vec3 tc = hexc(21.0, 21.0, 21.0);
  float shade = clamp(1.0 - (track.w - p.y) / (2.0 * s), 0.0, 1.0);
  tc = mix(tc, vec3(0.0), 0.55 * shade * 0.6);
  /* the fill, from the left end to the dot */
  float fl = box(p, track.xy, vec2(geo.x, track.w), tr);
  float infill = clamp(0.5 - fl, 0.0, 1.0) * step(p.x, geo.x + tr);
  vec3 fc = hexc(63.0, 95.0, 147.0);
  fc = mix(fc, vec3(1.0), 0.08 * clamp(1.0 - (track.w - p.y) / s, 0.0, 1.0));
  tc = mix(tc, fc, infill * step(p.x, geo.x));
  c = over_(c, tc, inside);
  /* the dot's shadow */
  float r = geo.z;
  float ds = length(p - vec2(geo.x, geo.y - s)) - r;
  c = over_(c, vec3(0.0), 0.55 * (1.0 - smoothstep(-s, 2.0 * s, ds)));
  /* the dot: lit from the top left, a dark hairline round it, light along its top, shade along its bottom */
  float d = length(p - geo.xy) - r;
  float a = clamp(0.5 - d, 0.0, 1.0);
  vec2 lit = geo.xy + vec2(-0.3 * r, 0.4 * r);
  float t = clamp(length(p - lit) / (1.45 * r), 0.0, 1.0);
  vec3 c0, c1, c2, c3;
  if (state.x > 0.5) {
    c0 = hexc(255.0, 210.0, 154.0); c1 = hexc(246.0, 165.0, 76.0); c2 = hexc(224.0, 129.0, 42.0); c3 = hexc(197.0, 108.0, 28.0);
  }
  else {
    c0 = hexc(169.0, 189.0, 230.0); c1 = hexc(123.0, 152.0, 207.0); c2 = hexc(90.0, 120.0, 176.0); c3 = hexc(74.0, 102.0, 154.0);
  }
  vec3 dc = t < 0.38 ? mix(c0, c1, t / 0.38) : (t < 0.75 ? mix(c1, c2, (t - 0.38) / 0.37) : mix(c2, c3, (t - 0.75) / 0.25));
  dc *= state.y;
  float rim = clamp(1.0 - abs(d + 0.5 * s) / (0.6 * s), 0.0, 1.0);
  float up = clamp((p.y - geo.y) / r, 0.0, 1.0);
  float edge = clamp(1.0 - (-d) / (1.2 * s), 0.0, 1.0);
  dc = mix(dc, vec3(1.0), 0.35 * edge * up * up);
  dc = mix(dc, vec3(0.0), 0.25 * edge * clamp((geo.y - p.y) / r, 0.0, 1.0));
  dc = mix(dc, vec3(0.0), 0.45 * rim);
  c = over_(c, dc, a);
  fragColor = vec4(mix(bg.rgb, c.rgb, state.z), 1.0);   /* a greyed row: faded into the page */
}
"""


def _get_shader():
    if not _shader:
        iface = gpu.types.GPUStageInterfaceInfo("b4d_dot_iface")
        iface.smooth("VEC2", "ppos")
        info = gpu.types.GPUShaderCreateInfo()
        info.push_constant("MAT4", "ModelViewProjectionMatrix")
        info.push_constant("VEC4", "track")              # x0, y0, x1, y1 of the track
        info.push_constant("VEC4", "geo")                # dot x, dot y, dot radius, pixel scale
        info.push_constant("VEC4", "bg")                 # the page's colour
        info.push_constant("VEC4", "state")              # past an end, brightness, how much is shown (a greyed row)
        info.vertex_in(0, "VEC2", "pos")
        info.vertex_out(iface)
        info.fragment_out(0, "VEC4", "fragColor")
        info.vertex_source(_VERT)
        info.fragment_source(_FRAG)
        _shader.append(gpu.shader.create_from_info(info))
    return _shader[0]


def _draw_cell(rect, bg, value, lo, hi, s, hover, lit=True):
    x0, y0, x1, y1 = rect
    ym = (y0 + y1) * 0.5
    half = 6.5 * s
    r = 8.5 * s
    f = 0.0 if hi <= lo else (value - lo) / (hi - lo)
    past = f > 1.0 + 1e-6 or f < -1e-6
    f = min(max(f, 0.0), 1.0)
    dx = x0 + r + f * max(x1 - x0 - 2 * r, 0.0)
    sh = _get_shader()
    pad = 1.0
    quad = ((x0 - pad, y0 - pad), (x1 + pad, y0 - pad), (x1 + pad, y1 + pad), (x0 - pad, y1 + pad))
    batch = batch_for_shader(sh, "TRI_FAN", {"pos": quad})
    sh.bind()
    sh.uniform_float("ModelViewProjectionMatrix", gpu.matrix.get_projection_matrix() @ gpu.matrix.get_model_view_matrix())
    sh.uniform_float("track", (x0, ym - half, x1, ym + half))
    sh.uniform_float("geo", (dx, ym, r, s))
    sh.uniform_float("bg", (bg[0], bg[1], bg[2], 1.0))
    sh.uniform_float("state", (1.0 if past else 0.0, 1.08 if hover else 1.0, 1.0 if lit else 0.45, 0.0))
    batch.draw(sh)


def _draw():
    region = bpy.context.region
    if region is None:
        return
    key = region.as_pointer()
    table = _cells.get(key)
    if not table or not table["list"]:
        return
    table["drawn"] = True
    _count.clear()
    w, h = region.width, region.height
    if w < 4 or h < 4:
        return
    import numpy as np
    try:
        buf = gpu.state.active_framebuffer_get().read_color(0, 0, w, h, 4, 0, "UBYTE")
        px = np.asarray(buf, dtype=np.uint8).reshape(h, w, 4)
    except Exception:
        return
    found = _find(px)
    if not found:
        return
    mx, my = _mouse.get(key, (-1, -1))
    cells = table["list"]
    pairs = _pairs(found)
    _found[key] = pairs
    for k in [k for k in _rects if k[0] == key]:
        del _rects[k]
    gpu.state.blend_set("ALPHA")
    for cell, (start, end) in pairs.items():
        if cell >= len(cells):
            continue
        x0, y0, x1, y1, bg = _place(px, start, end)
        s = start[3]
        rect = (x0, y0, x1, y1)
        _rects[(key, cell)] = (rect, s)
        value, lo, hi, _name, _target, lit = cells[cell]
        lit = lit and start[4] > 0.8                 # Blender drew the row greyed: so is the slider
        hover = x0 <= mx <= x1 and y0 <= my <= y1
        _draw_cell(rect, bg, value, lo, hi, s, hover, lit)
    gpu.state.blend_set("NONE")


_found = {}                  # region pointer -> the pictures found in its last drawing (for tests)
_mouse = {}                  # region pointer -> the mouse in it during a drag (the dot is lit under it)


def _cell(value, lo, hi, name, target, lit=True):
    """A new cell in the region being drawn: its number."""
    region = bpy.context.region
    key = region.as_pointer() if region is not None else 0
    table = _cells.get(key)
    if table is None or table["drawn"]:
        table = _cells[key] = {"list": [], "drawn": False}
    table["list"].append((value, lo, hi, name, target, lit))
    return len(table["list"]) - 1


# --- the slider's drag ----------------------------------------------------------------------------------------------------
def _target(data, prop, index):
    """How to find the setting again at a press: (path to its data-block, the data-block's session id, path from the
    data-block to the owner, attribute, index). Nothing that points into memory is kept."""
    try:
        ident = data.id_data
        where = ident.path_from_module()
        path = "" if data == ident else data.path_from_id()
        return where[len("bpy.data."):], ident.session_uid, path, prop, index
    except (AttributeError, ReferenceError, ValueError, TypeError):
        return None


def _resolve(target):
    where, uid, path, prop, index = target
    ident = bpy.data.path_resolve(where)
    if ident.session_uid != uid:
        raise ReferenceError(prop)
    return (ident.path_resolve(path) if path else ident), prop, index


class BLENDA4D_OT_dot_slider(bpy.types.Operator):
    """A press on a slider (the Property Editor key map): the dot follows the mouse until it is let go. Anywhere else
    the press goes on to Blender."""
    bl_idname = "blenda4d.dot_slider"
    bl_label = "Slider"
    bl_options = {"UNDO", "INTERNAL"}

    def _get(self):
        v = getattr(self.owner, self.prop)
        return v[self.index] if self.index >= 0 else v

    def _set(self, v):
        p = self.owner.bl_rna.properties[self.prop]
        v = min(max(v, p.hard_min), p.hard_max)
        if p.type == "INT":
            v = int(round(v))
        if self.index >= 0:
            getattr(self.owner, self.prop)[self.index] = v
        else:
            setattr(self.owner, self.prop, v)

    def _at(self, x):
        x0, _y0, x1, _y1 = self.rect
        r = 8.5 * self.scale
        span = max(x1 - x0 - 2 * r, 1.0)
        f = min(max((x - x0 - r) / span, 0.0), 1.0)
        return self.low + f * (self.high - self.low)

    def invoke(self, context, event):
        region = context.region
        if region is None or region.type != "WINDOW":
            return {"PASS_THROUGH"}
        key = region.as_pointer()
        mx, my = event.mouse_region_x, event.mouse_region_y
        hit = None
        for (k, cell), (rect, s) in _rects.items():
            if k == key and rect[0] <= mx <= rect[2] and rect[1] <= my <= rect[3]:
                hit = cell, rect, s
                break
        table = _cells.get(key)
        if hit is None or table is None or hit[0] >= len(table["list"]):
            return {"PASS_THROUGH"}
        cell, self.rect, self.scale = hit
        _value, self.low, self.high, name, target = table["list"][cell][:5]
        if target is None:
            return {"PASS_THROUGH"}
        try:
            self.owner, self.prop, self.index = _resolve(target)
            self.old = self._get()
            self._set(self._at(mx))
        except (AttributeError, ReferenceError, TypeError, KeyError, IndexError, ValueError):
            return {"PASS_THROUGH"}
        self.key = key
        _mouse[key] = (mx, my)
        region.tag_redraw()
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def _end(self, context):
        _mouse.pop(self.key, None)
        if context.region is not None:
            context.region.tag_redraw()

    def modal(self, context, event):
        if event.type == "MOUSEMOVE":
            try:
                self._set(self._at(event.mouse_region_x))
            except (AttributeError, ReferenceError, TypeError, KeyError, IndexError, ValueError):
                self._end(context)
                return {"CANCELLED"}
            _mouse[self.key] = (event.mouse_region_x, event.mouse_region_y)
            if context.region is not None:
                context.region.tag_redraw()
            return {"RUNNING_MODAL"}
        if event.type == "LEFTMOUSE" and event.value == "RELEASE":
            self._end(context)
            return {"FINISHED"}
        if event.type in {"RIGHTMOUSE", "ESC"}:
            try:
                self._set(self.old)
            except (AttributeError, ReferenceError, TypeError, KeyError, IndexError, ValueError):
                pass
            self._end(context)
            return {"CANCELLED"}
        return {"RUNNING_MODAL"}


# --- a page's number ------------------------------------------------------------------------------------------------------
def begin():
    """A page starts drawing: plain twins (and Classic's stand-ins) are handed out again in the same order, so a drag
    keeps its own."""
    _count.clear()
    sliders_classic.begin()


def _field_share(own_split, cols=0.6):
    """The number field's share of the value column, so that it is about FIELD_UNITS wide. A page's value column is
    `cols` of the region's width less its margins: 0.6 in Blender's property split and keyrows.py's, 0.5 on pages that
    give long names more room (the camera's)."""
    region = bpy.context.region
    try:
        s = bpy.context.preferences.system.ui_scale * bpy.context.preferences.system.pixel_size
        width = (region.width - 34 * s) * cols - (4 * s if own_split else 26 * s)
        return min(max(FIELD_UNITS * 20 * s / width, 0.2), 0.6)
    except (AttributeError, ZeroDivisionError):
        return 0.35


COLS = [0.6]                                         # the value column's share while keyrows.py draws a custom field
_NAMED_KW = {"text", "icon", "icon_value", "expand", "toggle", "index", "invert_checkbox"}


def named(layout, data, prop, kw):
    """layout.prop, with Blender's own split row (the name in the left column, against the value) drawn as Modern's: the
    name on the left, as in Cinema 4D. Anything else is drawn as Blender draws it."""
    try:
        split = layout.use_property_split
    except AttributeError:
        split = False
    if not split or kw.get("text") == "" or not set(kw) <= _NAMED_KW or not isinstance(prop, str):
        return layout.prop(data, prop, **kw)
    p = None
    if not prop.startswith('["'):
        try:
            p = data.bl_rna.properties.get(prop)
        except (AttributeError, ReferenceError):
            p = None
        if p is None or p.type == "COLLECTION":
            return layout.prop(data, prop, **kw)
        if getattr(p, "is_array", False) and kw.get("index", -1) < 0 and not p.subtype.startswith("COLOR") \
                and p.array_length > 1:
            return layout.prop(data, prop, **kw)        # Blender draws a row per part ("X", "Y", "Z")
    kw = dict(kw)
    name = kw.pop("text", None) or (p.name if p is not None else prop[2:-2])
    row = layout.row(align=True)
    row.use_property_split = False
    row.use_property_decorate = False
    sp = row.split(factor=style.name_split(), align=True)
    style.name_label(sp.row(align=True), name)
    if kw.get("expand"):                             # an expanded menu's buttons keep their own names
        return sp.row(align=True).prop(data, prop, **kw)
    return sp.row(align=True).prop(data, prop, text="", **kw)


def prop(layout, data, prop, **kw):
    """layout.prop, as a number field and a slider whenever the setting is a number with a usable range (Modern; in
    Classic a slider with the number in it, sliders_classic.py)."""
    label = kw.pop("b4d_label", None)                # the row's name when keyrows.py draws it apart (a "%" in it counts)
    cols = kw.pop("b4d_cols", COLS[0])               # the value column's share of the page (keyrows.py's split)
    if not style.is_modern():
        return sliders_classic.prop(layout, data, prop, **kw)
    if _PASS & kw.keys() or not _handle:
        return named(layout, data, prop, kw)
    index = kw.get("index", -1)
    info = _info(data, prop, index)
    rng = fixed_range(info[0], index, kw.get("text") or label) if info is not None else None
    if rng is None:
        return named(layout, data, prop, kw)
    p, value = info
    lo, hi = rng
    while hasattr(layout, "_l"):                     # the plain layout under any stand-ins (this one, style.py's):
        layout = layout._l                           # its field and slider are drawn here, once
    text = kw.pop("text", None)
    name = p.name if text is None else text
    try:
        split = layout.use_property_split
    except AttributeError:
        split = False
    host = layout.row(align=False)
    host.use_property_split = False
    host.use_property_decorate = False
    if split and name:                               # the name in the left column, as Blender's own rows
        cols = 1.0 - style.name_split()
        sp = host.split(factor=style.name_split(), align=True)
        style.name_label(sp.row(align=True), name)
        host = sp.row(align=False)
    elif name:
        host.label(text=name)
    row = host.split(factor=_field_share(split and name, cols), align=False)
    field = row.row(align=True)
    twin = _twin(data, prop, index, "p" if p.subtype == "PERCENTAGE" else "f") if p.subtype in _BARRED else None
    if twin is not None:
        kw.pop("index", None)
        field.prop(data.id_data, twin, text="", **kw)
    else:
        field.prop(data, prop, text="", **kw)
    try:
        live = (layout.active, layout.enabled)
    except AttributeError:
        live = (True, True)
    cell = _cell(float(value), lo, hi, name or p.name, _target(data, prop, index) if live[1] else None, live[0] and live[1])
    slide = row.row(align=True)                      # the slider's place: a picture at each end
    slide.row(align=True).label(text="", icon_value=_icon(cell % END))
    right = slide.row(align=True)
    right.alignment = "RIGHT"
    right.label(text="", icon_value=_icon(END))
    return None


class Fill:
    """Stands in for a UILayout: prop() draws numbers as a field and a slider (above); the sub-layouts it makes are
    wrapped too."""
    __slots__ = ("_l",)
    _MAKERS = {"row", "column", "box", "split", "grid_flow", "column_flow", "panel", "panel_prop"}

    def __init__(self, layout):
        object.__setattr__(self, "_l", layout)

    def __getattr__(self, name):
        attr = getattr(self._l, name)
        if name in self._MAKERS:
            def make(*a, **kw):
                out = attr(*a, **kw)
                if isinstance(out, tuple):               # panel(): (header, body)
                    if name == "panel" and isinstance(out[0], bpy.types.UILayout):
                        from . import pin                # drawn for real: open or not, for the page scrolled (pin.py)
                        pin.remember_panel(a[0] if a else kw.get("idname"), out[1] is not None)
                    return tuple(Fill(o) if o is not None else None for o in out)
                return Fill(out)
            return make
        return attr

    def __setattr__(self, name, value):
        setattr(self._l, name, value)

    def prop(self, data, name, *a, **kw):
        if a:
            return self._l.prop(data, name, *a, **kw)
        from . import keyrows
        if keyrows.wants(self._l, data, name, kw) and keyrows.row(self._l, data, name, kw):
            return None                                  # a keyable setting: [diamond] [name] [value] (keyrows.py)
        return prop(self._l, data, name, **kw)


def wrap(layout):
    return layout if isinstance(layout, Fill) else Fill(layout)


def register():
    sliders_classic.register()
    for kind, digits in (("f", 3), ("p", 1)):
        for n in range(TWINS):
            name = f"b4d_num_{kind}_{n}"
            setattr(bpy.types.ID, name, bpy.props.FloatProperty(
                name="Value", description="", precision=digits, options=set(),
                get=_twin_get(name), set=_twin_set(name)))
            _names.append(name)
    bpy.utils.register_class(BLENDA4D_OT_dot_slider)
    _handle.append(bpy.types.SpaceProperties.draw_handler_add(_draw, (), "WINDOW", "POST_PIXEL"))
    kc = bpy.context.window_manager.keyconfigs.addon
    if kc:
        km = kc.keymaps.new(name="Property Editor", space_type="PROPERTIES")
        _keys.append((km, km.keymap_items.new(BLENDA4D_OT_dot_slider.bl_idname, "LEFTMOUSE", "PRESS")))


def unregister():
    while _keys:
        km, kmi = _keys.pop()
        try:
            km.keymap_items.remove(kmi)
        except (ReferenceError, RuntimeError):
            pass
    for h in _handle:
        try:
            bpy.types.SpaceProperties.draw_handler_remove(h, "WINDOW")
        except (ValueError, RuntimeError):
            pass
    _handle.clear()
    for name in _names:
        try:
            delattr(bpy.types.ID, name)
        except (AttributeError, RuntimeError):
            pass
    _names.clear()
    _targets.clear()
    try:
        bpy.utils.unregister_class(BLENDA4D_OT_dot_slider)
    except RuntimeError:
        pass
    for pc in _previews:
        try:
            from bpy.utils import previews
            previews.remove(pc)
        except (KeyError, RuntimeError):
            pass
    _previews.clear()
    _icons.clear()
    _cells.clear()
    _rects.clear()
    _shader.clear()
    sliders_classic.unregister()
