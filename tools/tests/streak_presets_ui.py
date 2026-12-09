# UI run of the Light Streak presets (streak_presets.py): the Asset Browser opened on Presets > Light Streaks, the Comet
# dragged from its tile into the viewport (a real drag), its Streak page in the Attribute Manager, a page field edited
# by a real click and typing, and the viewport in Solid and Rendered with the streak selected and not, in the
# Classic and then the Modern interface style.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> C4DKIT_NO_SESSION=1 Blender --factory-startup \
#       --enable-event-simulate --window-geometry 100 60 1700 1000 --python tools/tests/streak_presets_ui.py
# B4D_FIELD="x,y" (window pixels, from the bottom) is where the Travel field is, read off st_page_classic.png.
import math
import os
import runpy

import bpy

os.environ["B4D_STEPS"] = "wait"
HERE = os.path.dirname(os.path.abspath(__file__))
ns = runpy.run_path(os.path.join(HERE, "..", "try_ui.py"))
PLAN, shot, toggle, ev, OUT = ns["PLAN"], ns["shot"], ns["toggle"], ns["ev"], ns["OUT"]
done = PLAN.pop()
N = lambda k=3: [lambda: None] * k                      # noqa: E731
FAIL = []
st = {}


def check(cond, what):
    print(("B4D ST ok   " if cond else "B4D ST FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


def W():
    return bpy.context.window_manager.windows[0]


def setup():
    from blenda4d import kinds, streak_presets
    if "streak_presets" not in kinds.FEATURES:            # until it is listed with the features
        streak_presets.register()
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, 100
    sc.frame_set(60)
    for o in list(bpy.data.objects):                      # an empty stage: the streak shows best on black
        if o.type != "CAMERA":
            bpy.data.objects.remove(o)
    w = bpy.data.worlds.get("World") or bpy.data.worlds.new("World")
    sc.world = w
    w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value = (0.0, 0.0, 0.0, 1.0)


def ab_area():
    from blenda4d import roles
    return roles.areas(W().screen, "ASSETS")[0]


def ab_region():
    return next(r for r in ab_area().regions if r.type == "WINDOW")


def open_streaks():
    from blenda4d import assets, streak_presets
    assets._st.update(folder=streak_presets.FOLDER, home=False)
    ab_area().tag_redraw()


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
    keys = [k.split("|")[-1] for k in (g["keys"] if g else [])]
    print("B4D ST TILES", keys, flush=True)
    st["tile"] = next((i for i, k in enumerate(keys) if k in ("streak_comet", "Comet")), 0)
    check(bool(keys), "the Light Streaks folder shows its presets")


def drag_start():
    st["n"] = len(bpy.data.objects)
    x, y = tile_xy(st["tile"])
    st["xy"] = (x, y)
    ev("MOUSEMOVE", "NOTHING", x, y)
    ev("LEFTMOUSE", "PRESS", x, y)


def drag_move(k):
    x, y = st["xy"]
    vp = next(a for a in W().screen.areas if a.type == "VIEW_3D")
    tx, ty = vp.x + vp.width // 2, vp.y + vp.height // 2
    ev("MOUSEMOVE", "NOTHING", x + (tx - x) * k // 6, y + (ty - y) * k // 6)
    st["to"] = (tx, ty)


def drag_end():
    ev("LEFTMOUSE", "RELEASE", *st["to"])


def dropped():
    from blenda4d import streak_presets
    obs = [o for o in bpy.data.objects if o.get("b4d_type") == streak_presets.KIND]
    check(bool(obs), f"the drag brought a Light Streak in ({[o.name for o in obs]})")
    if obs:
        st["ob"] = obs[0].name
        ab = bpy.context.view_layer.objects.active
        check(ab == obs[0], "the dropped streak is the selected object")


def page():
    bpy.context.window_manager.b4d_am_tab = "STREAK"
    for a in W().screen.areas:
        a.tag_redraw()


def frame_view():
    from mathutils import Euler
    ob = bpy.data.objects.get(st.get("ob", ""))
    at = ob.matrix_world.translation if ob else (0, 0, 0)
    for a in W().screen.areas:
        if a.type == "VIEW_3D":
            r3 = a.spaces.active.region_3d
            r3.view_perspective = "PERSP"
            r3.view_location = at + __import__("mathutils").Vector((0, 0, 1.3))
            r3.view_distance = 11.0
            r3.view_rotation = Euler((math.radians(55), 0.0, math.radians(0))).to_quaternion()


def shading(kind):
    for a in W().screen.areas:
        if a.type == "VIEW_3D":
            a.spaces.active.shading.type = kind
            a.tag_redraw()


def sel(on):
    ob = bpy.data.objects.get(st.get("ob", ""))
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    if ob and on:
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
    elif ob:
        bpy.context.view_layer.objects.active = None


def snap(name):
    with bpy.context.temp_override(window=W()):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
    shot(name)


def edit_field():
    """A real edit: click the Travel field, type a new value, Return."""
    f = os.environ.get("B4D_FIELD")
    if not f:
        return
    x, y = (int(v) for v in f.split(","))
    st["field_was"] = __import__("blenda4d.streak_presets").streak_presets.get_input(bpy.data.objects[st["ob"]], "Travel")
    bpy.data.objects[st["ob"]].animation_data_clear()   # (else the keyframes put Travel back)
    ev("MOUSEMOVE", "NOTHING", x, y)
    ev("LEFTMOUSE", "PRESS", x, y)                     # a click without a drag opens the field for typing
    ev("LEFTMOUSE", "RELEASE", x, y)


def type_value():
    if not os.environ.get("B4D_FIELD"):
        return
    w = W()
    w.event_simulate("A", "PRESS", ctrl=True)
    w.event_simulate("A", "RELEASE", ctrl=True)
    for ch in "0.75":
        t = {"0": "ZERO", ".": "PERIOD", "7": "SEVEN", "5": "FIVE"}[ch]
        w.event_simulate(t, "PRESS", unicode=ch)
        w.event_simulate(t, "RELEASE")
    w.event_simulate("RET", "PRESS")
    w.event_simulate("RET", "RELEASE")


def field_check():
    if not os.environ.get("B4D_FIELD"):
        return
    from blenda4d import streak_presets
    v = streak_presets.get_input(bpy.data.objects[st["ob"]], "Travel")
    check(abs(v - 0.75) < 1e-4, f"typing into the Travel field set it ({st.get('field_was')} -> {v})")


def style(name):
    __import__("blenda4d.style").style.choose(name)


def finish():
    print("B4D ST RESULT", "all passed" if not FAIL else f"{len(FAIL)} failed: {FAIL}", flush=True)


steps = [setup, *N(3), lambda: toggle("ASSETS"), *N(6), open_streaks, *N(6), tiles, lambda: snap("st_browser"),
         drag_start, *[lambda k=k: drag_move(k) for k in range(1, 7)], *N(2), drag_end, *N(6), dropped, page,
         frame_view, *N(6)]
for sty in ("CLASSIC", "MODERN"):
    s = sty.lower()
    steps += [lambda sty=sty: style(sty), *N(8), page, lambda: sel(True), lambda: shading("SOLID"), *N(4),
              lambda s=s: snap(f"st_page_{s}"), lambda: shading("RENDERED"), *N(16),
              lambda s=s: snap(f"st_rendered_sel_{s}"), lambda: sel(False), *N(10),
              lambda s=s: snap(f"st_rendered_unsel_{s}"), lambda: shading("SOLID"), *N(4),
              lambda s=s: snap(f"st_solid_unsel_{s}"), lambda: sel(True), page, *N(4)]
steps += [edit_field, *N(3), type_value, *N(4), field_check, lambda: shading("RENDERED"), *N(16),
          lambda: snap("st_field_edited"), finish]
PLAN += steps + [done, lambda: bpy.ops.wm.quit_blender()]
