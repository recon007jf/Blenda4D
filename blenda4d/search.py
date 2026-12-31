# SPDX-License-Identifier: GPL-3.0-or-later
"""Search: one box over the viewport that finds any command, object, tag or add-on by name.

Shift+C opens it (Edit > Search... does the same). The object rows are the native Add menu's own
catalog - the operators Shift+A runs - so they follow Blender itself; Enter places the chosen
object at the world origin (0, 0, 0). Results are context-sensitive: with the Object, Attribute or
Asset Manager active, add rows rank above commands; with the Material Manager, tags lead; everywhere
else commands lead. Blenda 4D's own items lead them all, one entry each - every item of the
twelve Create groups (Shapes, Splines, Text, ...) on its own line, matched by the typed word;
Enter or a single click creates it, exactly as the Create column's own button does.
Enter runs the chosen row, the arrows and the wheel move through the list, Esc
or a click outside closes it. The box is drawn like Blenda's other overlays: in the viewport's own
pixels, in the house colours, with no window of its own. The magnifying glass is Modern's picture
when the Modern style is on; Classic draws the same shape itself.
"""
import math
import re
import sys
import unicodedata

import blf
import bpy
import gpu
from gpu_extras.batch import batch_for_shader

from . import addons_ui, om_menu, roles, strip, style

CMD, ADD, OBJ, TAG, PLG = "Command", "Add", "Object", "Tag", "Add-on"
BLD = "Blenda 4D"  # the add-on's own creation groups; they lead the list
_ORDER = {BLD: 0, ADD: 1, CMD: 2, OBJ: 3, TAG: 4, PLG: 5}
# Which manager is open when the search opens decides what leads the list.
# Object work leads with the Add rows: they are Blender's own Add menu catalog.
_LEAD = {"OBJECTS": ADD, "ATTRIBUTES": ADD, "ASSETS": ADD, "OM_BAR": ADD, "OM_HEAD": ADD,
         "MATERIALS": TAG, "MM_BAR": TAG}
_MAX_ROWS = 10
_LIVE = {}
_handle = [None]
_ops_cache = None
_add_cache = None
_WORDS = re.compile(r"[\s_./-]+")
_DIM = (0.55, 0.55, 0.55, 1.0)


# --------------------------------------------------------------------------- drawing

def _poly(pts, col):
    sh = gpu.shader.from_builtin("UNIFORM_COLOR")
    batch = batch_for_shader(sh, "TRI_FAN", {"pos": pts})
    sh.bind()
    sh.uniform_float("color", col)
    batch.draw(sh)


def _disc(cx, cy, r, col, n=18):
    _poly([(cx, cy)] + [(cx + r * math.cos(2 * math.pi * i / n),
                         cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)], col)


def _bar(x0, y0, x1, y1, w, col):
    """A thick line, drawn as a quad."""
    dx, dy = x1 - x0, y1 - y0
    d = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / d * w * 0.5, dx / d * w * 0.5
    _poly([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], col)


def _glyph(cat, x, y, s, col, bg):
    if cat == BLD:  # four squares: a group of the add-on's own items
        g, w = 4.2 * s, 2.7 * s
        for dx in (-1, 1):
            for dy in (-1, 1):
                cx, cy = x + dx * g, y + dy * g
                _poly([(cx - w, cy - w), (cx + w, cy - w), (cx + w, cy + w), (cx - w, cy + w)], col)
    elif cat == ADD:  # a plus: add it at the origin
        r = 6.0 * s
        _bar(x - r, y, x + r, y, 2.0 * s, col)
        _bar(x, y - r, x, y + r, 2.0 * s, col)
    elif cat == CMD:  # a play triangle: run it
        r = 6.0 * s
        _poly([(x - r * 0.55, y - r * 0.9), (x - r * 0.55, y + r * 0.9), (x + r * 0.75, y)], col)
    elif cat == OBJ:  # a cube: hexagon silhouette with three edges meeting in the middle
        r = 7.0 * s
        _poly([(x + r * math.cos(math.radians(a)), y + r * math.sin(math.radians(a)))
               for a in (90, 150, 210, 270, 330, 30)], col)
        for a in (90, 210, 330):
            _bar(x, y, x + r * math.cos(math.radians(a)), y + r * math.sin(math.radians(a)),
                 1.3 * s, bg)
    elif cat == TAG:  # a tag: flat pentagon with a hole near the point
        r = 7.0 * s
        _poly([(x - r, y + r * 0.6), (x - r, y - r * 0.6), (x + r * 0.1, y - r * 0.6),
               (x + r, y), (x + r * 0.1, y + r * 0.6)], col)
        _disc(x + r * 0.45, y, 1.5 * s, bg, 10)
    else:  # add-on: a plug with two prongs
        w, h = 5.5 * s, 4.0 * s
        _poly([(x - w, y - h), (x + w, y - h), (x + w, y + h * 0.35), (x - w, y + h * 0.35)], col)
        _bar(x - w * 0.45, y + h * 0.35, x - w * 0.45, y + h * 0.95, 1.7 * s, col)
        _bar(x + w * 0.45, y + h * 0.35, x + w * 0.45, y + h * 0.95, 1.7 * s, col)


def _glass(x, y, s, col, bg):
    """A magnifying glass: Modern's picture when there is one, the same shape drawn else."""
    path = style.pic_path("t_commander")
    if path and style.file_exists(path):
        strip._icon(path, x - 8 * s, y - 8 * s, 16 * s)
        return
    r = 5.0 * s
    _disc(x - 1.2 * s, y + 1.2 * s, r, col)
    _disc(x - 1.2 * s, y + 1.2 * s, r * 0.55, bg)
    _bar(x + 2.4 * s, y - 2.4 * s, x + 6.2 * s, y - 6.2 * s, 2.0 * s, col)


def _text(s, x, y, col, size):
    blf.size(0, size)
    blf.color(0, col[0], col[1], col[2], col[3] if len(col) > 3 else 1.0)
    blf.position(0, x, y, 0)
    blf.draw(0, s)


def _fit(text, maxw, size):
    blf.size(0, size)
    if blf.dimensions(0, text)[0] <= maxw:
        return text
    while text and blf.dimensions(0, text + "...")[0] > maxw:
        text = text[:-1]
    return text + "..."


def _region():
    area = _LIVE.get("area")
    if area is None:
        return None
    try:
        for r in area.regions:
            if r.type == "WINDOW":
                return r
    except ReferenceError:
        return None
    return None


def _geom(region):
    s = bpy.context.preferences.system.ui_scale
    bw = max(int(340 * s), min(int(720 * s), region.width - int(48 * s)))
    rh, fh, hh, pad, gap = int(28 * s), int(38 * s), int(26 * s), int(9 * s), int(7 * s)
    n = len(_LIVE.get("results", []))
    vis = max(1, min(n, _MAX_ROWS))
    x0 = (region.width - bw) // 2
    y_top = region.height - int(52 * s)
    bh = fh + gap + vis * rh + hh + 2 * pad
    y0 = y_top - bh
    if y0 < int(8 * s):  # short window: show fewer rows
        vis = max(1, vis - int(math.ceil((int(8 * s) - y0) / rh)))
        bh = fh + gap + vis * rh + hh + 2 * pad
        y0 = y_top - bh
    _LIVE["scroll"] = max(0, min(_LIVE.get("scroll", 0), max(0, n - vis)))
    return dict(s=s, bw=bw, rh=rh, fh=fh, hh=hh, pad=pad, gap=gap,
                x0=x0, y0=y0, y_top=y_top, vis=vis, scroll=_LIVE["scroll"])


def _bld_icon_path(group, index):
    """The item's own Blenda 4D picture for a search row: Modern's set picture first, then the house icon
    file - the resolution the create strip uses (strip._default_items). None when neither exists."""
    from . import bars, icon_map, style
    members = bars.GROUPS.get(group)
    if not members or not 0 <= index < len(members):
        return None
    label, icon, _op, props = members[index]
    return style.pic_path(icon_map.for_entry(label, props)) or strip._icon_path(group, icon, members)


def _draw():
    if not _LIVE:
        return
    region = bpy.context.region
    area = bpy.context.area
    if region is None or area is None or region.type != "WINDOW":
        return
    if _LIVE.get("area_ptr") != area.as_pointer():
        return
    g = _geom(region)
    s = g["s"]
    bg = strip.TIP_BG
    x0, bw, pad = g["x0"], g["bw"], g["pad"]
    strip._round_rect(x0 - 1, g["y0"] - 1, x0 + bw + 1, g["y_top"] + 1,
                      int(7 * s), strip.TIP_BORDER)
    strip._round_rect(x0, g["y0"], x0 + bw, g["y_top"], int(6 * s), bg)
    # the field
    fy1 = g["y_top"] - pad
    fy0 = fy1 - g["fh"]
    fmid = (fy0 + fy1) * 0.5
    _glass(x0 + pad + int(9 * s), fmid, s, strip.MARK, bg)
    text = _LIVE["text"]
    size = int(15 * s)
    tx = x0 + pad + int(27 * s)
    shown = _fit(text if text else "Search commands, objects, tags, add-ons...",
                 x0 + bw - pad - tx - int(14 * s), size)
    _text(shown, tx, fmid - size * 0.36, strip.TIP_COLOR if text else _DIM, size)
    if text and _LIVE.get("caret", True):
        cx = tx + blf.dimensions(0, shown)[0] + int(2 * s)
        strip._rect(cx, fy0 + int(8 * s), cx + max(1, int(1.5 * s)), fy1 - int(8 * s),
                    strip.TIP_COLOR)
    # the rows
    rows_top = fy0 - g["gap"]
    strip._rect(x0 + pad, rows_top + int(3 * s), x0 + bw - pad, rows_top + int(4 * s),
                strip.DIVIDER)
    results = _LIVE.get("results", [])
    scroll, sel, hover = _LIVE.get("scroll", 0), _LIVE.get("sel", 0), _LIVE.get("hover", -1)
    nsize = int(13 * s)
    for j in range(g["vis"]):
        idx = scroll + j
        if idx >= len(results):
            break
        cat, label, payload = results[idx]
        ry1 = rows_top - j * g["rh"]
        ry0 = ry1 - g["rh"]
        rmid = (ry0 + ry1) * 0.5
        rowbg = bg
        if idx == sel:
            strip._round_rect(x0 + int(4 * s), ry0 + int(2 * s), x0 + bw - int(4 * s),
                              ry1 - int(2 * s), int(4 * s), strip.PRESSED)
            rowbg = strip.PRESSED
        elif idx == hover:
            strip._round_rect(x0 + int(4 * s), ry0 + int(2 * s), x0 + bw - int(4 * s),
                              ry1 - int(2 * s), int(4 * s), strip.HOVER)
            rowbg = strip.HOVER
        ix = x0 + pad + int(9 * s)
        path = _bld_icon_path(*payload) if cat == BLD else None
        if path:
            strip._icon(path, ix - int(8 * s), rmid - int(8 * s), int(16 * s))
        else:
            _glyph(cat, ix, rmid, s, strip.MARK, rowbg)
        _text(_fit(label, bw - pad * 2 - int(72 * s), nsize), x0 + pad + int(27 * s),
              rmid - nsize * 0.36, strip.TIP_COLOR if idx == sel else (0.8, 0.8, 0.8, 1.0), nsize)
        csize = int(11 * s)
        blf.size(0, csize)
        _text(cat, x0 + bw - pad - blf.dimensions(0, cat)[0], rmid - csize * 0.36, _DIM, csize)
    # the hint line
    n = len(results)
    hsize = int(11 * s)
    hy = g["y0"] + int(7 * s)
    left = ("%s results" % format(n, ",")) if n else (
        "No matches" if _LIVE["text"].strip() else "Type to search")
    right = "Enter runs  ·  Esc closes"
    blf.size(0, hsize)
    _text(left, x0 + pad, hy, _DIM, hsize)
    _text(right, x0 + bw - pad - blf.dimensions(0, right)[0], hy, _DIM, hsize)


def _hit(g, x, y):
    """What the point (x, y) in region pixels is: field, row index, box, or None outside."""
    x0, bw = g["x0"], g["bw"]
    if not (x0 <= x <= x0 + bw and g["y0"] <= y <= g["y_top"]):
        return None
    fy0 = g["y_top"] - g["pad"] - g["fh"]
    if y >= fy0 - g["gap"]:
        return ("field", -1)
    j = int((fy0 - g["gap"] - y) // g["rh"])
    if 0 <= j < g["vis"]:
        return ("row", g["scroll"] + j)
    return ("box", -1)


def _redraw():
    area = _LIVE.get("area")
    if area is not None:
        try:
            area.tag_redraw()
        except ReferenceError:
            pass


def _finish(context, ret):
    timer = _LIVE.pop("timer", None)
    if timer is not None:
        try:
            context.window_manager.event_timer_remove(timer)
        except Exception:
            pass
    area = _LIVE.get("area")
    _LIVE.clear()
    if area is not None:
        try:
            area.tag_redraw()
        except ReferenceError:
            pass
    return ret


# --------------------------------------------------------------------------- results

# Commands that load over the current session, revert it, or end it. Blender
# shows no confirmation for these, so running one from the box would throw away
# unsaved work; they never appear in the list, and the run step refuses them
# even if a row carries one by mistake.
_BLOCKED = frozenset({
    "wm.open_mainfile", "wm.append", "wm.lib_reload", "wm.path_open",
    "wm.revert_mainfile", "wm.window_close",
})


def _blocked(idname):
    """True for a command that would replace or end the session."""
    return idname in _BLOCKED or idname.startswith(("wm.read_", "wm.quit", "wm.recover_"))


def _push_undo():
    # An operator called from Python pushes no undo step of its own -- the window
    # manager does that for menu and hotkey calls -- so without this, Ctrl+Z after
    # a run takes back an older unrelated change instead of the one just made.
    try:
        bpy.ops.ed.undo_push()
    except Exception:
        pass


def _push_after(ret):
    # A step saved after a run that finished straight away gives redo a target;
    # a modal run (RUNNING_MODAL) has not changed anything yet, so it gets none.
    try:
        if "FINISHED" in ret:
            _push_undo()
    except TypeError:
        pass


def _commands():
    """Every operator Blender knows: idname -> (label, description)."""
    global _ops_cache
    if _ops_cache is not None:
        return _ops_cache
    out = {}
    stack = list(bpy.types.Operator.__subclasses__())
    seen = set()
    while stack:
        cls = stack.pop()
        if cls in seen:
            continue
        seen.add(cls)
        stack.extend(cls.__subclasses__())
        idn = getattr(cls, "bl_idname", "")
        if not idn or idn.startswith("blenda4d.pt_") or idn == "blenda4d.noop" or _blocked(idn):
            continue
        out[idn] = (getattr(cls, "bl_label", "") or "", getattr(cls, "bl_description", "") or "")
    for mod in dir(bpy.ops):
        if mod.startswith("_"):
            continue
        try:
            names = dir(getattr(bpy.ops, mod))
        except Exception:
            continue
        for op in names:
            if op.startswith("_"):
                continue
            idn = mod + "." + op
            if _blocked(idn):
                continue
            if idn not in out:
                out[idn] = (op.replace("_", " ").title(), "")
    _ops_cache = out
    return out


def _score(label, extra, q):
    """How well a row matches: 0 means no match. Empty query matches everything."""
    if not q:
        return 1.0
    low = label.lower()
    if low == q:
        return 4.0
    if low.startswith(q):
        return 3.0
    if any(w.startswith(q) for w in _WORDS.split(low)):
        return 2.0
    if q in low:
        return 1.0
    both = (label + " " + extra).lower()
    if any(w.startswith(q) for w in _WORDS.split(both)):
        return 0.5
    if q in both:
        return 0.25
    return 0.0


def _add_catalog():
    """The native Add menu's own operators - what Shift+A offers - as
    (idname, label, extra) rows. Read from Blender's operator registry at
    runtime, so the search follows whatever Blender itself provides."""
    global _add_cache
    if _add_cache is not None:
        return _add_cache
    out = []
    for modname in ("mesh", "curve", "object"):
        mod = getattr(bpy.ops, modname)
        for name in sorted(dir(mod)):
            is_prim = name.startswith("primitive_") and name.endswith("_add")
            is_extra = modname == "object" and name in ("empty_add", "text_add")
            if not (is_prim or is_extra):
                continue
            idn = modname + "." + name
            try:
                label = getattr(mod, name).get_rna_type().name or name
            except Exception:
                label = name
            if label.startswith("Add "):
                label = label[4:]
            # an unaccented, space-free alias so "bezier" finds "Bézier"
            fold = unicodedata.normalize("NFKD", label).encode("ascii", "ignore").decode()
            extra = "add new object %s %s" % (fold.lower(), label.replace(" ", "").lower())
            out.append((idn, label or name, extra))
    _add_cache = out
    return out


_bld_cache = None
# The add-on's own creation groups, as they stand in the Create column (bars.CREATE_GROUPS):
# the twelve beyond Null and Camera. Read at runtime, so the list follows the column.
_BLD_KEYS = (("shapes", "Shapes"), ("splines", "Splines"), ("text", "Text"),
             ("generators", "Generators"), ("moclone", "Moclone"), ("volume", "Volumes"),
             ("deformers", "Deformer"), ("effectors", "Effectors"), ("fields", "Fields"),
             ("particles", "Particles"), ("lights", "Lights"), ("environment", "Environment"))


def _bld_items():
    global _bld_cache
    if _bld_cache is not None:
        return _bld_cache
    from . import bars
    rows = []
    for key, label in _BLD_KEYS:
        members = bars.GROUPS.get(key)
        if members is None:
            continue  # the group is gone from the Create column; nothing to list
        tip = bars.GROUP_TIPS.get(key, "")
        for i in range(len(members)):
            # one entry per item, each on its own line; the group rides along in
            # the hidden text, so typing the group's name finds all of its items
            rows.append((members[i][0], "%s %s %s" % (label, tip, key), (key, i)))
    _bld_cache = rows
    return rows


def _results(context):
    q = _LIVE["text"].strip().lower()
    lead = _LIVE["lead"]
    rows = []
    shown = set()

    def add(cat, label, extra, payload):
        sc = _score(label, extra, q)
        sig = (cat, label.lower())
        if sc and sig not in shown:
            shown.add(sig)
            home = 0 if cat == CMD and payload.startswith("blenda4d.") else 1
            # the add-on's own items lead, ahead of everything else
            rows.append((0 if cat == BLD else 1, -sc * (1.5 if cat == lead else 1.0),
                         _ORDER[cat], home, label.lower(), cat, label, payload))

    add_ids = {entry[0] for entry in _add_catalog()}
    for idn, (label, desc) in _commands().items():
        if idn in add_ids:
            continue  # the Add rows carry these; a Command row would only confuse
        add(CMD, label or idn, idn + " " + desc, idn)
    for idn, label, extra in _add_catalog():
        add(ADD, label, extra, idn)
    for label, extra, payload in _bld_items():
        add(BLD, label, extra, payload)
    for ob in context.scene.objects:
        add(OBJ, ob.name, "", ob)
    for key, tag in om_menu.TAGS.items():
        add(TAG, tag[1], tag[0], key)
    seen = set()
    for a in bpy.context.preferences.addons:
        name = addons_ui.addon_name(a.module)
        if name.lower() not in seen:
            seen.add(name.lower())
            add(PLG, name, a.module, a.module)
    own = addons_ui._own_package()
    for mod in list(sys.modules):
        if mod.startswith("bl_ext.") and mod.count(".") >= 2:
            pkg = ".".join(mod.split(".")[:3])
            if pkg != own and pkg.lower() not in seen:
                seen.add(pkg.lower())
                add(PLG, addons_ui.addon_name(pkg), pkg, pkg)
    rows.sort()
    return [(r[5], r[6], r[7]) for r in rows]


def _refresh(context):
    _LIVE["results"] = _results(context)
    _LIVE["sel"] = 0
    _LIVE["scroll"] = 0
    _LIVE["hover"] = -1


def _keep_visible():
    region = _region()
    if region is None:
        return
    g = _geom(region)
    sel, vis = _LIVE["sel"], g["vis"]
    scroll = _LIVE.get("scroll", 0)
    if sel < scroll:
        _LIVE["scroll"] = sel
    elif sel >= scroll + vis:
        _LIVE["scroll"] = sel - vis + 1


# --------------------------------------------------------------------------- the operator

class BLENDA4D_OT_search(bpy.types.Operator):
    """Search commands, objects, tags and add-ons by name"""

    bl_idname = "blenda4d.search"
    bl_label = "Search"
    bl_description = "Search commands, objects, tags and add-ons by name"

    text: bpy.props.StringProperty(
        name="Text", description="Start the search with this text",
        options={"SKIP_SAVE"})

    @staticmethod
    def _viewport(context):
        best = None
        for area in context.window.screen.areas:
            if area.type == "VIEW_3D" and (best is None or
                                           area.width * area.height > best.width * best.height):
                best = area
        return best or context.area

    def invoke(self, context, event):
        if _LIVE:
            return {"CANCELLED"}
        area = self._viewport(context)
        region = None
        if area is not None:
            for r in area.regions:
                if r.type == "WINDOW":
                    region = r
                    break
        if area is None or region is None:
            return {"CANCELLED"}
        try:
            role = roles.role_of(context)
        except Exception:
            role = None
        self._b4d_key = id(self)
        _LIVE["uid"] = self._b4d_key
        _LIVE["text"] = self.text
        _LIVE["results"] = []
        _LIVE["sel"] = 0
        _LIVE["scroll"] = 0
        _LIVE["hover"] = -1
        _LIVE["caret"] = True
        _LIVE["lead"] = _LEAD.get(role, "")
        _LIVE["area"] = area
        _LIVE["area_ptr"] = area.as_pointer()
        _LIVE["region"] = region
        _LIVE["timer"] = None
        self.text = ""
        _LIVE["results"] = _results(context)
        _LIVE["timer"] = context.window_manager.event_timer_add(0.5, window=context.window)
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def _viewport_override(self, context):
        """The override dict dispatched operators run with: this window, scene and viewport."""
        vl = context.view_layer
        ov = {"window": context.window, "scene": context.scene,
              "object": vl.objects.active,
              "active_object": vl.objects.active,
              "selected_objects": [o for o in vl.objects if o.select_get()]}
        area = _LIVE.get("area")
        if area is not None:
            try:
                ov["area"] = area
                region = _region()
                if region is not None:
                    ov["region"] = region
                    ov["space"] = area.spaces.active
            except ReferenceError:
                pass
        return ov

    def _run(self, context):
        results = _LIVE.get("results", [])
        sel = _LIVE.get("sel", 0)
        if not results or sel >= len(results):
            return _finish(context, {"FINISHED"})
        cat, label, payload = results[sel]
        if cat == CMD:
            if _blocked(payload):
                self.report({"INFO"}, "Kept out of search: it would replace or end the session")
                return _finish(context, {"FINISHED"})
            mod, _, op = payload.partition(".")
            try:
                # INVOKE_DEFAULT, the way a menu runs a command: one that needs a
                # dialog gets one instead of running blind over the session.
                with context.temp_override(**self._viewport_override(context)):
                    run = getattr(getattr(bpy.ops, mod), op)
                    if payload.startswith("ed."):
                        # ed.undo/ed.redo move the undo stack themselves; a step
                        # pushed around one makes Undo a no-op and clears Redo.
                        run("INVOKE_DEFAULT")
                    else:
                        _push_undo()
                        _push_after(run("INVOKE_DEFAULT"))
            except Exception as ex:
                self.report({"INFO"}, "%s: %s" % (payload, ex))
        elif cat == ADD:
            # the native Add menu's own operator, placed at the world origin
            if context.mode != "OBJECT":
                self.report({"INFO"}, "Switch to Object mode to add %s" % label)
                return _finish(context, {"FINISHED"})
            mod, _, op = payload.partition(".")
            try:
                with context.temp_override(**self._viewport_override(context)):
                    _push_undo()
                    _push_after(getattr(getattr(bpy.ops, mod), op)(location=(0.0, 0.0, 0.0)))
            except Exception as ex:
                self.report({"INFO"}, "%s: %s" % (payload, ex))
        elif cat == BLD:
            # the item's own entry — the Create column's own operator does the work,
            # so a member with no operator yet reports it exactly as the column does
            if context.mode != "OBJECT":
                self.report({"INFO"}, "Switch to Object mode to create %s" % label)
                return _finish(context, {"FINISHED"})
            group, index = payload
            try:
                with context.temp_override(**self._viewport_override(context)):
                    _push_undo()
                    _push_after(bpy.ops.blenda4d.create(group=group, index=index))
            except Exception as ex:
                self.report({"INFO"}, "%s: %s" % (label, ex))
        elif cat == OBJ:
            try:
                payload.select_set(True)
                context.view_layer.objects.active = payload
            except ReferenceError:
                pass
        elif cat == TAG:
            n = 0
            for ob in context.scene.objects:
                try:
                    if om_menu.has(ob, payload):
                        ob.select_set(True)
                        n += 1
                except Exception:
                    continue
            if not n:
                self.report({"INFO"}, "No object carries the %s tag" % label)
        else:
            try:
                bpy.ops.preferences.addon_show(module=payload)
            except Exception:
                self.report({"INFO"}, "Open Preferences > Add-ons to find %s" % label)
        return _finish(context, {"FINISHED"})

    def modal(self, context, event):
        if not _LIVE or _LIVE.get("uid") != getattr(self, "_b4d_key", -1):

            return _finish(context, {"CANCELLED"})
        t, k = event.type, event.value
        region = _region()
        if region is None:
            return _finish(context, {"CANCELLED"})
        ox, oy = region.x, region.y
        if t == "TIMER":
            _LIVE["caret"] = not _LIVE.get("caret", True)
            _redraw()
            return {"RUNNING_MODAL"}
        # WINDOW_DEACTIVATE is ignored on purpose: a transient focus change (a
        # notification, another app stealing focus for a moment) must not close
        # the box. It closes on Esc, on Enter, or on a click outside it.
        if t == "TEXTINPUT":
            ch = event.text
            if ch and len(ch) == 1 and ch.isprintable():
                _LIVE["text"] += ch
                _refresh(context)
            return {"RUNNING_MODAL"}
        if t in {"BACK_SPACE", "BACKSPACE", "DEL", "DELETE"} and k == "PRESS":
            _LIVE["text"] = _LIVE["text"][:-1]
            _refresh(context)
            return {"RUNNING_MODAL"}
        if t in {"RET", "RETURN", "KP_ENTER", "NUMPAD_ENTER"} and k == "PRESS":
            return self._run(context)
        if t in {"ESC", "ESCAPE"} and k == "PRESS":
            return _finish(context, {"CANCELLED"})
        if k == "PRESS":
            # the character of a key press, the way every other Blenda field reads it
            ch = getattr(event, "unicode", None)
            if ch and len(ch) == 1 and ch.isprintable():
                _LIVE["text"] += ch
                _refresh(context)
                return {"RUNNING_MODAL"}
        if t in {"UP_ARROW", "DOWN_ARROW"} and k == "PRESS":
            n = len(_LIVE["results"])
            if n:
                _LIVE["sel"] = max(0, min(n - 1, _LIVE["sel"] + (-1 if t == "UP_ARROW" else 1)))
                _keep_visible()
                _redraw()
            return {"RUNNING_MODAL"}
        if t in {"WHEELUPMOUSE", "WHEELDOWNMOUSE"}:
            _LIVE["scroll"] = max(0, _LIVE.get("scroll", 0) + (-3 if t == "WHEELUPMOUSE" else 3))
            _redraw()
            return {"RUNNING_MODAL"}
        if t in {"MOUSEMOVE", "INBETWEEN_MOUSEMOVE"}:
            g = _geom(region)
            hit = _hit(g, event.mouse_x - ox, event.mouse_y - oy)
            _LIVE["hover"] = hit[1] if hit is not None and hit[0] == "row" else -1
            _redraw()
            return {"RUNNING_MODAL"}
        if t in {"LEFTMOUSE", "RIGHTMOUSE", "MIDDLEMOUSE"}:
            g = _geom(region)
            hit = _hit(g, event.mouse_x - ox, event.mouse_y - oy)
            if k == "RELEASE":
                if t == "LEFTMOUSE" and hit is not None and hit[0] == "row":
                    _LIVE["sel"] = hit[1]
                    return self._run(context)
                if hit is None:
                    return _finish(context, {"FINISHED"})
            return {"RUNNING_MODAL"}
        return {"RUNNING_MODAL"}


def register():
    bpy.utils.register_class(BLENDA4D_OT_search)
    if _handle[0] is None:
        _handle[0] = bpy.types.SpaceView3D.draw_handler_add(_draw, (), "WINDOW", "POST_PIXEL")


def unregister():
    global _handle
    if _handle[0] is not None:
        try:
            bpy.types.SpaceView3D.draw_handler_remove(_handle[0], "WINDOW")
        except Exception:
            pass
        _handle[0] = None
    timer = _LIVE.get("timer")
    if timer is not None:
        try:
            bpy.context.window_manager.event_timer_remove(timer)
        except Exception:
            pass
    _LIVE.clear()
    bpy.utils.unregister_class(BLENDA4D_OT_search)