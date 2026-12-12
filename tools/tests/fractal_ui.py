# SPDX-License-Identifier: GPL-3.0-or-later
# UI run of the Fractal extra (fractal_presets.py): the Asset Browser opened on Presets > Fractals, the first fractal
# dragged into the viewport, its Attribute Manager page in Solid and Rendered (EEVEE, then Cycles), its controls
# changed, its Type switched, the camera flown inside it, and the page again in the Modern style.
#   BLENDER_USER_CONFIG=<scratch> C4DKIT_NO_SESSION=1 B4D_OUT=<scratch> Blender --factory-startup \
#       --enable-event-simulate --window-geometry 100 60 1700 1000 --python tools/tests/fractal_ui.py
import math
import os
import runpy

import bpy

os.environ["B4D_STEPS"] = ""
HERE = os.path.dirname(os.path.abspath(__file__))
ns = runpy.run_path(os.path.join(HERE, "..", "try_ui.py"))
PLAN, shot, toggle, ev = ns["PLAN"], ns["shot"], ns["toggle"], ns["ev"]
done = PLAN.pop()
W = lambda: bpy.context.window_manager.windows[0]          # noqa: E731
N = lambda k=2: [lambda: None] * k                      # noqa: E731
FAIL = []
state = {}


def check(cond, what):
    print(("B4D ok   " if cond else "B4D FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


def ab_area():
    from blenda4d import roles
    return roles.areas(W().screen, "ASSETS")[0]


def ab_region():
    return next(r for r in ab_area().regions if r.type == "WINDOW")


def view3d():
    return next(a for a in W().screen.areas if a.type == "VIEW_3D")


def redraw():
    for a in W().screen.areas:
        a.tag_redraw()


def setup():
    """An empty stage: only the camera, a dark world; the 3D cursor at the middle."""
    for o in list(bpy.data.objects):
        if o.type != "CAMERA":
            bpy.data.objects.remove(o)
    sc = bpy.context.scene
    sc.cursor.location = (0.0, 0.0, 0.0)
    w = sc.world or bpy.data.worlds.new("World")
    sc.world = w
    w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value = (0.05, 0.06, 0.09, 1.0)
    # a sun lamp lights it, as in any scene: the fractal's shadows follow it
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    sun.data.energy = 4.0
    sun.rotation_euler = (math.radians(55), 0.0, math.radians(-35))
    sc.collection.objects.link(sun)
    state["sun"] = sun.name
    sc.eevee.taa_samples = 4
    sc.cycles.samples = 8
    sc.cycles.preview_samples = 4
    sc.cycles.transparent_max_bounces = 16
    redraw()


def open_presets():
    from blenda4d import assets
    toggle("ASSETS")
    bpy.context.window_manager.b4d_ab_tab = "PRESETS"
    assets._st.update(folder="Presets/Fractals", home=False)
    redraw()


def tile_xy(i):
    from blenda4d import assets
    g = assets._st["geom"]
    r = ab_region()
    u = assets._unit()
    left = r.width * assets.SPLIT
    colw = (r.width - left) / g["cols"]
    row, col = divmod(i, g["cols"])
    vx = left + colw * (col + 0.5)
    vy = -((assets.TOP_UNITS + assets.HEAD_UNITS) * u + row * (g["scale"] + 1 + assets.GAP_UNITS) * u + g["scale"] * u / 2)
    x, y = r.view2d.view_to_region(vx, vy, clip=False)
    return r.x + int(x), r.y + int(y)


def tiles():
    from blenda4d import assets
    g = assets._st["geom"]
    names = [k.split("|")[-1] for k in g["keys"]] if g else []
    print("B4D tiles", names, flush=True)
    check(len(names) == 6, f"six fractals in Presets > Fractals ({len(names)})")


def drag_start():
    from blenda4d import assets
    state["n"] = len(bpy.data.objects)
    state["key"] = assets._st["geom"]["keys"][0]
    state["xy"] = tile_xy(0)
    ev("MOUSEMOVE", "NOTHING", *state["xy"])
    ev("LEFTMOUSE", "PRESS", *state["xy"])


def drag_move(k):
    x, y = state["xy"]
    vp = view3d()
    tx, ty = vp.x + vp.width // 2, vp.y + vp.height // 2
    ev("MOUSEMOVE", "NOTHING", x + (tx - x) * k // 6, y + (ty - y) * k // 6)
    state["to"] = (tx, ty)


def drag_end():
    ev("LEFTMOUSE", "RELEASE", *state["to"])


def dropped():
    from blenda4d import fractal_presets as fp, kinds
    ob = bpy.context.view_layer.objects.active
    check(len(bpy.data.objects) == state["n"] + 1, f"one object came in ({len(bpy.data.objects) - state['n']})")
    check(ob is not None and kinds.kind_of(ob) == fp.KIND, f"the active object is a Fractal ({ob and ob.name})")
    if ob is not None:
        state["ob"] = ob.name
        ob.location = (0.0, 0.0, 0.0)
        ob.b4d_fractal_size = 4.0
    bpy.context.window_manager.b4d_am_tab = "FRACTAL"
    toggle("ASSETS")
    frame()


def frame(inside=False):
    from mathutils import Euler, Vector
    r3 = view3d().spaces.active.region_3d
    r3.view_perspective = "PERSP"
    sp = view3d().spaces.active
    sp.clip_start = 0.001
    if inside:
        r3.view_location = Vector((0.0, -0.9, 0.15))
        r3.view_distance = 0.05
        r3.view_rotation = Euler((math.radians(88), 0.0, math.radians(4))).to_quaternion()
        sp.lens = 20
    else:
        r3.view_location = Vector((0.0, 0.0, 0.0))
        r3.view_distance = 10.0
        r3.view_rotation = Euler((math.radians(62), 0.0, math.radians(38))).to_quaternion()
        sp.lens = 50
    redraw()


def shading(kind, engine=None):
    if engine:
        bpy.context.scene.render.engine = engine
    view3d().spaces.active.shading.type = kind
    redraw()


def select(on):
    ob = bpy.data.objects[state["ob"]]
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    ob.select_set(on)
    bpy.context.view_layer.objects.active = ob if on else None
    redraw()


# Where the page's rows sit in the 1700 x 1000 window of this harness (read off fr_classic_eevee_selected.png;
# window y counts from the bottom): the Type menu and the Scale field.
TYPE_XY = (1583, 1000 - 631)
SCALE_XY = (1583, 1000 - 697)


def key(t, uni=""):
    W().event_simulate(t, "PRESS", unicode=uni) if uni else W().event_simulate(t, "PRESS")
    W().event_simulate(t, "RELEASE")


def click_scale():
    """A click on the Scale field opens it for typing."""
    ev("MOUSEMOVE", "NOTHING", *SCALE_XY)
    ev("LEFTMOUSE", "PRESS", *SCALE_XY)
    ev("LEFTMOUSE", "RELEASE", *SCALE_XY)


def type_scale():
    # (the field opens with all its text selected: typing replaces it)
    for t, u in (("MINUS", "-"), ("TWO", "2"), ("PERIOD", "."), ("FIVE", "5")):
        key(t, u)
    key("RET")


def typed():
    from blenda4d import fractal_presets as fp
    v = fp.node(bpy.data.objects[state["ob"]]).inputs["Scale"].default_value
    check(abs(v + 2.5) < 1e-4, f"Scale typed into its field reached the material ({v:.3f})")


def wheel_type():
    """Ctrl + wheel over the Type menu steps to the next type, as in any Blender menu."""
    ev("MOUSEMOVE", "NOTHING", *TYPE_XY)
    W().event_simulate("WHEELDOWNMOUSE", "PRESS", x=TYPE_XY[0], y=TYPE_XY[1], ctrl=True)


def wheeled():
    from blenda4d import fractal_presets as fp
    t = fp.type_of(bpy.data.objects[state["ob"]])
    check(t == "MANDELBULB", f"Ctrl + wheel on Type made it a Mandelbulb ({t})")
    bpy.data.objects[state["ob"]].b4d_fractal_type = "MANDELBOX"
    vp = view3d()
    ev("MOUSEMOVE", "NOTHING", vp.x + 40, vp.y + 40)       # off the menu: no tooltip in the later pictures
    redraw()


def controls():
    """The page's colour and glow fields hold the material's own values: set them as their fields do."""
    from blenda4d import fractal_presets as fp
    nd = fp.node(bpy.data.objects[state["ob"]])
    state["own"] = {n: tuple(nd.inputs[n].default_value) if n.startswith("Color") else nd.inputs[n].default_value
                    for n in ("Glow", "Color A")}
    nd.inputs["Glow"].default_value = 3.0
    nd.inputs["Color A"].default_value = (0.2, 0.9, 0.4, 1.0)
    redraw()


def turn_sun():
    """The sun lamp moves; Match the Scene's Sun (run as the page's button runs it) points the shadows its way."""
    from blenda4d import fractal_presets as fp
    sun = bpy.data.objects[state["sun"]]
    sun.rotation_euler = (math.radians(40), 0.0, math.radians(60))
    bpy.context.view_layer.update()
    ob = bpy.data.objects[state["ob"]]
    bpy.context.view_layer.objects.active = ob
    with bpy.context.temp_override(window=W(), area=view3d(), active_object=ob, object=ob):
        r = bpy.ops.b4d.fractal_match_sun()
    z = sun.matrix_world.to_3x3().col[2].normalized()
    want = math.degrees(math.atan2(z.y, z.x))
    got = fp.node(ob).inputs["Light Angle"].default_value
    check(r == {"FINISHED"} and abs(got - want) < 0.01, f"Match the Scene's Sun turned the shadows ({got:.1f} for {want:.1f})")
    redraw()


# The cut shapes' group sits below the window's bottom: fold Shape and Colors (a click on their headers) to bring
# it up, open it, click its Sphere button and then Keep Inside, as a user would (image y counts from the top).
COLORS_HEAD = (1415, 830)
SHAPE_HEAD = (1415, 674)
CUT_HEAD = (1415, 835)                              # last of nine group headers (Glow ... Animation came later)
SPHERE_BTN = (1430, 857)
KEEP_BTN = (1600, 905)


def click(xy):
    x, y = xy[0], 1000 - xy[1]
    ev("MOUSEMOVE", "NOTHING", x, y)
    ev("LEFTMOUSE", "PRESS", x, y)
    ev("LEFTMOUSE", "RELEASE", x, y)


def cut_added():
    from blenda4d import fractal_presets as fp
    ob = bpy.data.objects[state["ob"]]
    slots = fp.cut_slots(ob)
    cut = slots[0][2] if slots else None
    check(len(slots) == 1 and slots[0][1] == "SPHERE" and cut is not None and cut.parent == ob,
          f"the Sphere button cut a sphere into the fractal ({slots})")
    if cut is not None:
        state["cut"] = cut.name
        cut.location = (0.55, -0.55, 0.45)            # moved where it shows, as a user drags it
        cut.scale = (0.75,) * 3
        bpy.context.view_layer.objects.active = ob
        bpy.context.view_layer.update()
        got = tuple(fp.node(ob).inputs["Cut 1 Location"].default_value)
        check(max(abs(a - b) for a, b in zip(got, cut.location)) < 1e-4, f"moving the shape moved the cut ({got})")
    park()
    redraw()


def park():
    """The mouse rests in the middle of the viewport, away from any button (no tooltip in the pictures)."""
    v = view3d()
    ev("MOUSEMOVE", "NOTHING", v.x + v.width // 2, v.y + v.height // 5)


def cut_kept():
    from blenda4d import fractal_presets as fp
    m = fp.node(bpy.data.objects[state["ob"]]).inputs["Cut 1 Mode"].default_value
    check(m == 1, f"Keep Inside keeps only the inside ({m})")
    park()
    redraw()


def cut_after_switch():
    from blenda4d import fractal_presets as fp
    ob = bpy.data.objects[state["ob"]]
    slots = fp.cut_slots(ob)
    check(len(slots) == 1 and slots[0][2] is not None and slots[0][2].name == state.get("cut"),
          "the cut and its shape kept across the Type switch")


def cut_done():
    """Remove the cut (the page's X), and unfold Colors and Shape again for the later pictures."""
    from blenda4d import fractal_presets as fp
    ob = bpy.data.objects[state["ob"]]
    fp.remove_cut(ob, 1)
    check(not fp.cut_slots(ob) and state.get("cut") not in bpy.data.objects, "Remove took the cut and its shape")
    bpy.context.view_layer.objects.active = ob
    redraw()


def switch_type():
    from blenda4d import fractal_presets as fp
    ob = bpy.data.objects[state["ob"]]
    ob.b4d_fractal_type = "SPONGE"
    check(fp.type_of(ob) == "SPONGE" and "Offset" in fp.node(ob).inputs, "Type switched to Sponge Cube")
    check(abs(fp.node(ob).inputs["Glow"].default_value - 3.0) < 1e-6, "Glow kept across the switch")
    check(abs(fp.node(ob).inputs["Scale"].default_value - 3.0) < 1e-6, "the Sponge's own Scale, not the box's")
    redraw()


def back_to_box():
    """Back to the box in the preset's own colours, so the later pictures show the fractal as it comes."""
    from blenda4d import fractal_presets as fp
    ob = bpy.data.objects[state["ob"]]
    ob.b4d_fractal_type = "MANDELBOX"
    nd = fp.node(ob)
    for n, v in {**state.get("own", {}), **fp.PRESETS["fractal_cathedral"]["values"]}.items():
        if n in nd.inputs:
            nd.inputs[n].default_value = v
    redraw()


def style(v):
    from blenda4d import style as st
    st.choose(v)
    redraw()


def finish():
    print("B4D RESULT", "all passed" if not FAIL else f"{len(FAIL)} failed: {FAIL}", flush=True)


PLAN += [setup, *N(3), open_presets, *N(6), lambda: shot("fr_ab_presets"), tiles,
         drag_start] + [lambda k=k: drag_move(k) for k in range(1, 7)] + [lambda: shot("fr_drag_mid"), drag_end, *N(3),
         dropped, *N(4), lambda: shading("SOLID"), *N(3), lambda: shot("fr_classic_solid_selected"),
         lambda: select(False), *N(2), lambda: shot("fr_classic_solid_unselected"), lambda: select(True),
         lambda: shading("RENDERED", "BLENDER_EEVEE"), *N(8), lambda: shot("fr_classic_eevee_selected"),
         lambda: select(False), *N(4), lambda: shot("fr_classic_eevee_unselected"), lambda: select(True),
         click_scale, *N(2), lambda: shot("fr_typing_scale"), type_scale, *N(3), typed,
         wheel_type, *N(4), wheeled, *N(4), lambda: shot("fr_wheel_type"),
         controls, *N(8), lambda: shot("fr_classic_eevee_controls"), turn_sun, *N(8), lambda: shot("fr_classic_eevee_sun_turned"),
         lambda: click(COLORS_HEAD), *N(3), lambda: click(SHAPE_HEAD), *N(3), lambda: click(CUT_HEAD), *N(3),
         lambda: shot("fr_cut_group_open"), lambda: click(SPHERE_BTN), *N(3), cut_added, *N(8),
         lambda: shot("fr_classic_eevee_cut_away"), lambda: click(KEEP_BTN), *N(3), cut_kept, *N(8),
         lambda: shot("fr_classic_eevee_cut_keep"), lambda: style("MODERN"), *N(6),
         lambda: shot("fr_modern_eevee_cut_keep"), lambda: style("CLASSIC"), *N(4),
         switch_type, cut_after_switch, *N(8), lambda: shot("fr_classic_eevee_sponge"), cut_done, *N(3),
         lambda: click((COLORS_HEAD[0], 715)), *N(3), lambda: click(SHAPE_HEAD), *N(3), back_to_box, *N(6),
         lambda: frame(True), *N(8), lambda: shot("fr_classic_eevee_inside"), lambda: frame(False),
         lambda: shading("RENDERED", "CYCLES"), *N(25), lambda: shot("fr_classic_cycles"),
         lambda: frame(True), *N(25), lambda: shot("fr_classic_cycles_inside"), lambda: frame(False),
         lambda: shading("SOLID"), lambda: style("MODERN"), *N(6), lambda: shot("fr_modern_solid_selected"),
         lambda: shading("RENDERED", "BLENDER_EEVEE"), *N(8), lambda: shot("fr_modern_eevee_selected"),
         lambda: style("CLASSIC"), finish, done, lambda: bpy.ops.wm.quit_blender()]
