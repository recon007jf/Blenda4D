# UI run of the interface style (style.py): Classic to Modern and back through Window > Interface Style, a switch
# clicked in the Attribute Manager, and the person's own theme back after Blender mode.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --enable-event-simulate --window-geometry 100 60 1700 1000 \
#       --python tools/tests/modern_ui.py
# Prints "B4D MODERN ok ..." per check and "B4D MODERN FAIL ..." for every check that does not hold.
# B4D_SWITCH_AT=x,y (window pixels from the top left) is where the Fillet switch of the cube's Object page is drawn.
import os
import runpy

import bpy

os.environ["B4D_STEPS"] = "wait"
HERE = os.path.dirname(os.path.abspath(__file__))
ns = runpy.run_path(os.path.join(HERE, "..", "try_ui.py"))
PLAN, _shot, select = ns["PLAN"], ns["shot"], ns["select"]


def shot(name):
    with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)    # the screenshot shows the latest frame
    _shot(name)
H = 1000
_keep = {}


def win():
    return bpy.context.window_manager.windows[0]


def check(name, ok):
    print("B4D MODERN", "ok" if ok else "FAIL", name, flush=True)


def ev(t, v="PRESS", x=None, y=None):
    kw = {} if x is None else {"x": x, "y": H - y}
    win().event_simulate(t, v, **kw)


def click(x, y):
    return [lambda: ev("MOUSEMOVE", "NOTHING", x, y), lambda: (ev("LEFTMOUSE", "PRESS", x, y), ev("LEFTMOUSE", "RELEASE", x, y))]


def key(k):
    return lambda: (ev(k, "PRESS"), ev(k, "RELEASE"))


def menu_pick(second):
    """Window > Interface Style > Classic (first) or Modern (second), with the mouse and the keyboard."""
    steps = click(940, 13) + [lambda: None, key("UP_ARROW"), lambda: None, key("RIGHT_ARROW"), lambda: None]
    if second:
        steps += [key("DOWN_ARROW")]
    return steps + [key("RET"), lambda: None, lambda: None]


def theme_values():
    """Every colour and number of the theme's interface widgets and editors, to compare."""
    th = bpy.context.preferences.themes[0]
    out = {}

    def walk(s, path, depth):
        for p in s.bl_rna.properties:
            if p.identifier == "rna_type":
                continue
            v = getattr(s, p.identifier, None)
            if p.type == "POINTER":
                if v is not None and depth:
                    walk(v, path + "." + p.identifier, depth - 1)
            elif p.type in {"FLOAT", "INT", "BOOLEAN", "ENUM"}:
                try:
                    v = tuple(round(x, 3) for x in v)
                except TypeError:
                    v = round(v, 3) if isinstance(v, float) else v
                out[path + "." + p.identifier] = v
    walk(th, "theme", 3)
    out["region_overlap"] = bpy.context.preferences.system.use_region_overlap
    return out


def diff(a, b):
    return [k for k in a if a[k] != b.get(k)]


def fillet():
    from blenda4d import managers, primitives
    ob = bpy.data.objects["Cube"]
    mod = managers._generator(ob)
    owner, attr = primitives.input_slot(mod, mod.node_group.interface.items_tree["Fillet"].identifier)
    return owner.path_resolve(attr) if attr.startswith("[") else getattr(owner, attr)


def style():
    from blenda4d import style
    return style.chosen()


def first():
    select("Cube")
    bpy.context.window_manager.b4d_am_tab = "OBJECT"
    _keep["classic"] = theme_values()
    check("starts Classic", style() == "CLASSIC")


def modern_on():
    ui = bpy.context.preferences.themes[0].user_interface
    check("Window menu chose Modern", style() == "MODERN")
    check("Modern theme is on", ui.wcol_num.roundness > 0.9 and ui.wcol_radio.roundness > 0.9)
    _keep["modern"] = theme_values()
    _keep["fillet"] = fillet()
    print("B4D MODERN fillet before", repr(_keep["fillet"]), flush=True)


def after_switch_click():
    v = fillet()
    print("B4D MODERN fillet after", repr(v), flush=True)
    check("clicking the Fillet switch turns Fillet on", _keep["fillet"] is not None and bool(v) != bool(_keep["fillet"]))


def classic_back():
    check("Window menu chose Classic", style() == "CLASSIC")
    d = diff(_keep["classic"], theme_values())
    check("Classic theme exactly as before (%d differences %s)" % (len(d), d[:5]), not d)


def blender_mode():
    from blenda4d import switch
    switch.set_mode(False)
    _keep["blender"] = theme_values()


def blender_mode_check():
    bpy.ops.preferences.reset_default_theme()
    d = diff(theme_values(), _keep["blender"])
    d = [k for k in d if k != "region_overlap"]
    check("Blender mode from Modern puts the person's own theme back (%d differences %s)" % (len(d), d[:5]), not d)
    check("Region Overlap back on", _keep["blender"]["region_overlap"])


def blenda_again():
    from blenda4d import switch
    switch.set_mode(True)


def blenda_again_check():
    check("Modern remembered when Blenda comes back", style() == "MODERN"
          and bpy.context.preferences.themes[0].user_interface.wcol_num.roundness > 0.9)
    d = diff(_keep["modern"], theme_values())
    check("Modern theme the same as before (%d differences %s)" % (len(d), d[:5]), not d)


sx, sy = (int(v) for v in os.environ.get("B4D_SWITCH_AT", "1548,783").split(","))
PLAN += [first, lambda: None, lambda: None, lambda: shot("classic_cube")]
PLAN += menu_pick(True) + [modern_on, lambda: None, lambda: shot("modern_cube")]
PLAN += click(sx, sy) + [lambda: None, after_switch_click, lambda: None, lambda: shot("modern_switch_clicked")]
PLAN += [lambda: ns["toggle"]("MATERIALS")] + [lambda: None] * 5 + [lambda: shot("modern_mats")]


def bend():
    cube = bpy.data.objects["Cube"]
    select("Cube")
    with bpy.context.temp_override(window=win()):
        bpy.ops.blenda4d.add_kind(kind="bend")
    b = bpy.context.view_layer.objects.active
    b.parent = cube
    bpy.context.window_manager.b4d_am_tab = "OBJECT"
    check("a Bend was made (%s)" % b.name, b.get("b4d_type") == "bend")


PLAN += [bend, lambda: None, lambda: None, lambda: shot("modern_bend")]


def hint_on():
    """Bend not under an object: its hint line ("Put it under an object...") shows, in a box in Modern."""
    _keep["bend_parent"] = bpy.context.view_layer.objects.active.parent
    bpy.context.view_layer.objects.active.parent = None


def hint_off():
    bpy.context.view_layer.objects.active.parent = _keep["bend_parent"]


def octane_on():
    """The Cycles and Octane buttons show only with the Octane add-on: stand in for it, and start from EEVEE."""
    from blenda4d import octane_live
    _keep["installed"] = octane_live.installed
    octane_live.installed = lambda: True
    bpy.context.scene.render.engine = "BLENDER_EEVEE"
    for a in win().screen.areas:
        a.tag_redraw()


def engine_is(name, label):
    return lambda: check(label + " (%s)" % bpy.context.scene.render.engine, bpy.context.scene.render.engine == name)


def octane_off():
    from blenda4d import octane_live
    octane_live.installed = _keep["installed"]


AWAY = [lambda: ev("MOUSEMOVE", "NOTHING", 600, 500)]          # no tooltip over the shot
def bar_at(env, x_full):
    """A right-hand command bar button: x_full is where it sat (from the window's left, y from the top) in a bar
    drawn at its full zoom (1.726); the Modern bar is drawn smaller, right-aligned, so the button is that much nearer
    the bar's right end. Or the place given in env."""
    if os.environ.get(env):
        return tuple(int(v) for v in os.environ[env].split(","))
    from blenda4d import bars, fitzoom
    _a, r = bars._palette_region(win())
    k = fitzoom.zoom_of(r) / 1.726
    right = r.x + r.width
    return int(right - (right - x_full) * k), int(H - (r.y + r.height / 2))


def click_at(env, x_full):
    def move():
        x, y = bar_at(env, x_full)
        ev("MOUSEMOVE", "NOTHING", x, y)

    def press():
        x, y = bar_at(env, x_full)
        ev("LEFTMOUSE", "PRESS", x, y)
        ev("LEFTMOUSE", "RELEASE", x, y)
    return [move, press]
PLAN += [hint_on] + AWAY + [lambda: None, lambda: None, lambda: shot("modern_hint"), hint_off]
PLAN += [octane_on] + AWAY + [lambda: None, lambda: None, lambda: shot("modern_engines")]
def frame30():
    bpy.context.scene.frame_current = 30                       # the playhead away from the start, for the picture


PLAN += click_at("B4D_CYCLES_AT", 1195) + [lambda: None, engine_is("CYCLES", "clicking Cycles in the command bar renders with Cycles"),
                         frame30] + AWAY + [lambda: None, lambda: None, lambda: shot("modern_cycles")]
PLAN += click_at("B4D_OCTANE_AT", 1236) + [lambda: None, engine_is("CYCLES", "Octane without the Octane add-on changes nothing")]
PLAN += [octane_off] + AWAY + [lambda: None, lambda: None, lambda: shot("modern_no_engines")]


def icon_fallback():
    """A Modern picture for one icon replaces it; an icon with none keeps its Classic picture."""
    import shutil
    import bpy.utils.previews
    from blenda4d import icons, style
    test = os.path.join(style.DIR, "mesh_cube__shapes.png")
    sphere = icons.icon("MESH_UVSPHERE", "shapes")
    try:
        shutil.copy(os.path.join(style.DIR, "switch_on.png"), test)
        bpy.utils.previews.remove(style._pcoll[0])
        style._pcoll[0] = None                          # read the folder again
        cube = icons.icon("MESH_CUBE", "shapes")
        check("a Modern picture replaces its icon", cube is not None and cube == style.modern_icon("mesh_cube__shapes"))
        check("an icon without a Modern picture keeps its Classic one",
              icons.icon("MESH_UVSPHERE", "shapes") == sphere and sphere is not None)
    finally:
        os.remove(test)
        bpy.utils.previews.remove(style._pcoll[0])
        style._pcoll[0] = None


PLAN += [icon_fallback]
PLAN += [lambda: ns["toggle"]("MATERIALS")] + [lambda: None] * 3
PLAN += menu_pick(False) + [classic_back, lambda: None, lambda: shot("classic_again")]
PLAN += menu_pick(True) + [lambda: None, blender_mode] + [lambda: None] * 6 + [lambda: shot("blender_mode"), blender_mode_check]
PLAN += [blenda_again] + [lambda: None] * 8 + [blenda_again_check, lambda: shot("modern_again")]
def moved():
    cube = bpy.data.objects["Cube"]
    _keep["x"] = cube.location.x
    bpy.ops.ed.undo_push(message="before the move")
    cube.location.x += 3.0
    bpy.ops.ed.undo_push(message="Move")


def undo_at():
    """The Undo button's middle in window pixels, from the command bar's own layout (its place moves with the
    gripper and the bar's size), or B4D_UNDO_AT."""
    if os.environ.get("B4D_UNDO_AT"):
        return tuple(int(v) for v in os.environ["B4D_UNDO_AT"].split(","))
    from blenda4d import bars
    _a, r, cells = bars.palette_cells(bpy.context.window_manager.windows[0])
    x0, y0, x1, y1, _i = next(c for c in cells if c[4] == "undo")
    return int(r.x + (x0 + x1) / 2), int(H - (r.y + (y0 + y1) / 2))


def click_undo():
    x, y = undo_at()
    print("B4D MODERN undo at", x, y, flush=True)
    ev("MOUSEMOVE", "NOTHING", x, y)


def press_undo():
    x, y = undo_at()
    ev("LEFTMOUSE", "PRESS", x, y)
    ev("LEFTMOUSE", "RELEASE", x, y)


PLAN += [moved, lambda: None, click_undo, press_undo] + [lambda: None, lambda: None, lambda: check(
    "clicking Undo in the command bar undoes the move (x %.2f, was %.2f)" % (bpy.data.objects["Cube"].location.x, _keep["x"]),
    abs(bpy.data.objects["Cube"].location.x - _keep["x"]) < 1e-4)]
PLAN += [lambda: print("B4D MODERN END", flush=True)]
