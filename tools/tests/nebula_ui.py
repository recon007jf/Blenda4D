# UI run of the nebula presets: the sample scene from tools/try_ui.py, the Asset Browser's Presets tab opened on
# Presets > Nebulae, Crimson Nebula dragged from its picture into the viewport, then its Nebula page in the Attribute
# Manager, its rows in the Object Manager, and the viewport in Solid and Rendered with it selected and not. Then the
# page is used with real clicks and typing (Shape to Wispy, Dust Lanes, Star Count, the 1:1 resolution button, the
# Cycles tab, folding the Quality section), the Gas Color and a light's power
# are set, and the Rendered viewport is shot again.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> C4DKIT_NO_SESSION=1 Blender --factory-startup \
#       --enable-event-simulate --window-geometry 100 60 1700 1000 --python tools/tests/nebula_ui.py
# B4D_STYLE=MODERN for the Modern look (Classic by default).
import os
import runpy

import bpy

os.environ["B4D_STEPS"] = "wait"
HERE = os.path.dirname(os.path.abspath(__file__))
ns = runpy.run_path(os.path.join(HERE, "..", "try_ui.py"))
PLAN, shot, toggle, ev, select = ns["PLAN"], ns["shot"], ns["toggle"], ns["ev"], ns["select"]
STYLE = os.environ.get("B4D_STYLE", "CLASSIC")
TAG = STYLE.lower()
FAIL = []
state = {}


def check(cond, what):
    print("B4D " + ("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


def screen():
    return bpy.context.window_manager.windows[0].screen


def area():
    from blenda4d import roles
    return roles.areas(screen(), "ASSETS")[0]


def region():
    return next(r for r in area().regions if r.type == "WINDOW")


def viewport():
    return next(a for a in screen().areas if a.type == "VIEW_3D")


def redraw():
    for a in screen().areas:
        a.tag_redraw()


def setup():
    from blenda4d import nebula_presets, style, kinds
    if nebula_presets.KIND not in kinds.KINDS:       # until the module is wired into Blenda's start-up (ask MAIN)
        nebula_presets.register()
    style.choose(STYLE)
    print("B4D STYLE", style.chosen(), flush=True)


def open_presets():
    from blenda4d import assets, nebula_presets as neb
    bpy.context.window_manager.b4d_ab_tab = "PRESETS"
    assets._st.update(folder=neb.FOLDER, home=False)
    redraw()


def tile_xy(i):
    from blenda4d import assets
    g = assets._st["geom"]
    r = region()
    u = assets._unit()
    left = r.width * assets.SPLIT
    colw = (r.width - left) / g["cols"]
    row, col = divmod(i, g["cols"])
    vx = left + colw * (col + 0.5)
    vy = -((assets.TOP_UNITS + assets.HEAD_UNITS) * u + row * (g["scale"] + 1 + assets.GAP_UNITS) * u + g["scale"] * u / 2)
    x, y = r.view2d.view_to_region(vx, vy, clip=False)
    return r.x + int(x), r.y + int(y)


def space_point():
    vp = viewport()
    return vp.x + int(vp.width * 0.5), vp.y + int(vp.height * 0.5)


def drag_start(name):
    from blenda4d import assets
    keys = [k.split("|")[-1] for k in assets._st["geom"]["keys"]]
    print("B4D TILES", keys, flush=True)
    check(name in keys, f"{name} is in the Nebulae folder")
    state["before"] = set(bpy.data.objects)
    x, y = tile_xy(keys.index(name))
    state["xy"] = (x, y)
    ev("MOUSEMOVE", "NOTHING", x, y)
    ev("LEFTMOUSE", "PRESS", x, y)


def drag_move(k):
    x, y = state["xy"]
    tx, ty = space_point()
    state["to"] = (tx, ty)
    ev("MOUSEMOVE", "NOTHING", x + (tx - x) * k // 6, y + (ty - y) * k // 6)


def drag_end():
    ev("LEFTMOUSE", "RELEASE", *state["to"])


def report():
    from blenda4d import kinds, nebula_presets as neb
    new = set(bpy.data.objects) - state["before"]
    root = next((o for o in new if o.get("b4d_type") == neb.KIND), None)
    check(root is not None and root.name.startswith("Crimson Nebula"), "dragged in: one Crimson Nebula")
    if root is None:
        return
    state["root"] = root.name
    check(bpy.context.view_layer.objects.active == root, "the nebula is the selected object")
    check(kinds.kind_of(root) == neb.KIND, "its kind has a page")
    check(len(neb.parts(root, "light")) == 3 and len(neb.parts(root, "stars")) == 1, "lights and stars under it")
    print("B4D NEW", sorted(o.name for o in new), flush=True)


def frame():
    vp = viewport()
    r3 = vp.spaces.active.region_3d
    r3.view_location = bpy.data.objects[state["root"]].location
    r3.view_distance = 55.0
    redraw()


def page():
    bpy.context.window_manager.b4d_am_tab = "NEBULA"
    redraw()


def shading(kind):
    vp = viewport()
    vp.spaces.active.shading.type = kind
    redraw()


def sel(on):
    root = bpy.data.objects[state["root"]]
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    if on:
        root.select_set(True)
        bpy.context.view_layer.objects.active = root
    else:
        bpy.context.view_layer.objects.active = None
    redraw()


# Where the page's rows are, measured from screenshots of a 1700 x 1000 window (from its top left). With the page at
# the top: the Wispy button and Dust Lanes. With it scrolled to the end: Star Count, the 1:1 resolution button, the
# Cycles button and the Quality section's header (clicked last, to fold it; with Cycles chosen the page is shorter).
CLICKS = {"CLASSIC": {"wispy": (1640, 655), "dust": (1583, 889), "count": (1583, 624), "res1": (1406, 821),
                      "cycles": (1610, 771), "fold": (1423, 748)},
          "MODERN": {"wispy": (1640, 655), "dust": (1583, 889), "count": (1583, 614), "res1": (1406, 811),
                     "cycles": (1610, 762), "fold": (1423, 738)}}


def click_steps(name):
    """A click as separate steps (move, press, release), so a value field opens for typing."""
    def xy():
        p = CLICKS.get(STYLE, {}).get(name)
        return None if p is None else (p[0], 1000 - p[1])

    def move():
        if xy():
            ev("MOUSEMOVE", "NOTHING", *xy())

    def press():
        if xy():
            ev("LEFTMOUSE", "PRESS", *xy())

    def release():
        if xy():
            ev("LEFTMOUSE", "RELEASE", *xy())
    return [move, lambda: None, press, release, lambda: None, lambda: None]


DIGITS = {"0": "ZERO", "1": "ONE", "2": "TWO", "3": "THREE", "4": "FOUR", "5": "FIVE", "6": "SIX", "7": "SEVEN",
          "8": "EIGHT", "9": "NINE", ".": "PERIOD"}


def type_text(text):
    """Typed into the field a click opened (it opens with its whole text selected), then Return."""
    w = bpy.context.window_manager.windows[0]
    if not CLICKS.get(STYLE):
        return
    for ch in text:
        w.event_simulate(DIGITS[ch], "PRESS", unicode=ch)
        w.event_simulate(DIGITS[ch], "RELEASE")
    w.event_simulate("RET", "PRESS")
    w.event_simulate("RET", "RELEASE")


def check_top():
    if not CLICKS.get(STYLE):
        print("B4D (no click positions for this style yet: rows not clicked)", flush=True)
        return
    root = bpy.data.objects[state["root"]]
    check(root["b4d_neb_shape"] == 2, f"clicked Wispy: shape {root['b4d_neb_shape']}")
    check(abs(root["b4d_neb_dust"] - 1.0) < 1e-6, f"typed Dust Lanes 1: {root['b4d_neb_dust']}")


def check_end():
    from blenda4d import nebula_presets as neb
    if not CLICKS.get(STYLE):
        return
    root = bpy.data.objects[state["root"]]
    st = neb.parts(root, "stars")[0]
    dg = bpy.context.evaluated_depsgraph_get()
    n = sum(1 for i in dg.object_instances if i.is_instance and i.parent and i.parent.original == st)
    check(n == 300, f"typed Star Count 300: {n} stars")
    sc = bpy.context.scene
    check(sc.eevee.volumetric_tile_size == "1", f"clicked resolution 1:1: 1:{sc.eevee.volumetric_tile_size}")
    check(sc.render.engine == "CYCLES", f"clicked Cycles: the scene renders with {sc.render.engine}")


def quality_tab(tab):
    bpy.context.scene.b4d_neb_engine = tab
    redraw()


def check_page_rows():
    """The ramps the page shows are the gas material's own nodes, and a new nebula left EEVEE's volumes at 1:2."""
    from blenda4d import nebula_presets as neb
    root = bpy.data.objects[state["root"]]
    nodes = root.active_material.node_tree.nodes
    for name in (neb.CLOUD, neb.GASD, neb.FALLOFF):
        check(nodes.get(name) is not None and nodes[name].type == "VALTORGB", f"the {name} ramp is in the material")
    check(int(bpy.context.scene.eevee.volumetric_tile_size) <= 2,
          f"volume resolution 1:{bpy.context.scene.eevee.volumetric_tile_size}")


def change():
    """The settings the clicks don't reach (colour pickers open a pop-up), set as their rows set them."""
    from blenda4d import nebula_presets as neb
    root = bpy.data.objects[state["root"]]
    root["b4d_neb_color_1"] = (0.1, 0.9, 0.3)
    neb.parts(root, "light")[0].data.energy *= 3
    root.update_tag()
    redraw()


def scroll_page(n):
    from blenda4d import roles
    a = roles.areas(screen(), "ATTRIBUTES")[0]
    r = next(r for r in a.regions if r.type == "WINDOW")
    x, y = r.x + r.width // 2, r.y + r.height // 2
    ev("MOUSEMOVE", "NOTHING", x, y)
    for _ in range(n):
        ev("WHEELDOWNMOUSE", "PRESS", x, y)


def done():
    print("B4D " + ("FAILED: " + "; ".join(FAIL) if FAIL else "NEBULA UI PASSED"), flush=True)


W = [lambda: None] * 5
L = [lambda: None] * 12                                # time for EEVEE to settle in the Rendered viewport
last = PLAN.pop()
PLAN += [setup] + W + [lambda: toggle("ASSETS")] + W + [open_presets] + W + [lambda: shot(f"neb_{TAG}_tab")]
PLAN += [lambda: drag_start("Crimson Nebula")] + [lambda k=k: drag_move(k) for k in range(1, 7)]
PLAN += [lambda: shot(f"neb_{TAG}_drag_mid"), drag_end, lambda: None, report, frame, page] + W
PLAN += [lambda: shot(f"neb_{TAG}_page_solid_sel")]
PLAN += click_steps("wispy") + W + [lambda: shot(f"neb_{TAG}_clicked_wispy")]
PLAN += click_steps("dust") + [lambda: type_text("1")] + W + [check_top, lambda: shot(f"neb_{TAG}_page_typed")]
PLAN += [lambda: scroll_page(14)] + W + [lambda: shot(f"neb_{TAG}_page_ramps")]
PLAN += [lambda: scroll_page(60)] + W + [lambda: shot(f"neb_{TAG}_page_end")]
PLAN += click_steps("count") + [lambda: type_text("300")] + W
PLAN += click_steps("res1") + W + [lambda: shot(f"neb_{TAG}_quality_eevee")]
PLAN += click_steps("cycles") + W + [check_end, check_page_rows, lambda: shot(f"neb_{TAG}_quality_cycles")]
PLAN += click_steps("fold") + W + [lambda: shot(f"neb_{TAG}_quality_folded"), lambda: quality_tab("EEVEE")]
PLAN += [lambda: sel(False)] + W + [lambda: shot(f"neb_{TAG}_solid_unsel")]
PLAN += [lambda: shading("RENDERED")] + L + [lambda: shot(f"neb_{TAG}_rendered_unsel")]
PLAN += [lambda: sel(True), page] + L + [lambda: shot(f"neb_{TAG}_rendered_sel")]
PLAN += [change] + L + [lambda: shot(f"neb_{TAG}_rendered_changed")]
PLAN += [lambda: shading("SOLID")] + W + [lambda: shot(f"neb_{TAG}_solid_changed"), done]
PLAN += [last]
