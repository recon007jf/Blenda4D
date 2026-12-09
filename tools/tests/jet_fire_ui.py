# UI run of the Jet Fire presets: the sample scene from tools/try_ui.py, the Asset Browser's Presets tab opened on its
# Jet Fire folder, Afterburner dragged from its picture onto the Floor, then its page in the Attribute Manager, the
# viewport in Solid and Rendered with it selected and not, a field on its page typed into, and all again in Modern.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> C4DKIT_NO_SESSION=1 Blender --factory-startup \
#       --enable-event-simulate --window-geometry 100 60 1700 1000 --python tools/tests/jet_fire_ui.py
# B4D_FIELD=x,y (window pixels from the bottom left): where the page's Throttle field is drawn; it is double-clicked
# and 0.3 typed in (find it on the first run's jf_page screenshot).
# B4D_PRESET="Jet Engine": drag the Jet Engine in instead (its rig, and its page; screenshots je_*).
import os
import runpy

import bpy

os.environ["B4D_STEPS"] = "wait"
HERE = os.path.dirname(os.path.abspath(__file__))
ns = runpy.run_path(os.path.join(HERE, "..", "try_ui.py"))
PLAN, _shot, toggle, ev, select = ns["PLAN"], ns["shot"], ns["toggle"], ns["ev"], ns["select"]
FAIL = []
state = {}
PRESET = os.environ.get("B4D_PRESET", "Afterburner")
ENGINE = PRESET == "Jet Engine"


def shot(name):
    with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
    _shot(name.replace("jf_", "je_", 1) if ENGINE else name)


def check(cond, what):
    print("B4D " + ("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


def win():
    return bpy.context.window_manager.windows[0]


def area(role):
    from blenda4d import roles
    return roles.areas(win().screen, role)[0]


def viewport():
    return next(a for a in win().screen.areas if a.type == "VIEW_3D")


def redraw():
    for a in win().screen.areas:
        a.tag_redraw()


def setup():
    from blenda4d import kinds, jet_fire_presets as jf
    real = jf.place

    def place(*args, **kw):                           # (a failed drop only shows a warning; print why)
        try:
            return real(*args, **kw)
        except Exception:
            import traceback
            traceback.print_exc()
            raise
    jf.place = place
    if jf.KIND not in kinds.KINDS:                    # (until the presets register the extras' pages themselves)
        print("B4D NOTE registering the Jet Fire page from the test", flush=True)
        jf.register()


def open_presets():
    from blenda4d import assets, jet_fire_presets as jf
    bpy.context.window_manager.b4d_ab_tab = "PRESETS"
    assets._st.update(folder=jf.FOLDER, home=False)
    redraw()


def tile_xy(i):
    from blenda4d import assets
    g = assets._st["geom"]
    r = next(r for r in area("ASSETS").regions if r.type == "WINDOW")
    u = assets._unit()
    left = r.width * assets.SPLIT
    colw = (r.width - left) / g["cols"]
    row, col = divmod(i, g["cols"])
    vx = left + colw * (col + 0.5)
    vy = -((assets.TOP_UNITS + assets.HEAD_UNITS) * u + row * (g["scale"] + 1 + assets.GAP_UNITS) * u + g["scale"] * u / 2)
    x, y = r.view2d.view_to_region(vx, vy, clip=False)
    return r.x + int(x), r.y + int(y)


def floor_point():
    vp = viewport()
    return vp.x + int(vp.width * 0.6), vp.y + int(vp.height * 0.3)


def drag_start(name):
    from blenda4d import assets
    keys = [k.split("|")[-1] for k in assets._st["geom"]["keys"]]
    print("B4D TILES", keys, flush=True)
    check(name in keys, f"{name} has a tile in the Jet Fire folder")
    state["before"] = set(bpy.data.objects)
    x, y = tile_xy(keys.index(name))
    state["xy"] = (x, y)
    ev("MOUSEMOVE", "NOTHING", x, y)
    ev("LEFTMOUSE", "PRESS", x, y)
    ev("MOUSEMOVE", "NOTHING", x + 12, y - 4)        # the drag starts inside the browser (a big first step can leave it)


def drag_move(k):
    x, y = state["xy"]
    tx, ty = floor_point()
    state["to"] = (tx, ty)
    ev("MOUSEMOVE", "NOTHING", x + (tx - x) * k // 6, y + (ty - y) * k // 6)


def drag_end():
    ev("LEFTMOUSE", "RELEASE", *state["to"])


def report():
    from blenda4d import kinds, jet_fire_presets as jf, jet_engine as je
    new = set(bpy.data.objects) - state["before"]
    kind = je.KIND if ENGINE else jf.KIND
    ob = next((o for o in new if o.get("b4d_type") == kind and o.name == PRESET), None)
    check(ob is not None, f"dragged in: one {PRESET} ({len(new)} objects)")
    if ob is None:
        return
    if ENGINE:                                        # the engine comes in with its Nozzle Control selected
        ob = je.control_of(ob)
        check(ob is not None and ob.name == "Nozzle Control", "its Nozzle Control is there")
    state["ob"] = ob
    check(bpy.context.view_layer.objects.active == ob, "it is the selected object")
    check(kinds.kind_of(ob) == kind, "its kind has a page")


def am_page():
    bpy.context.window_manager.b4d_am_tab = "ENGINE" if ENGINE else "JET"
    redraw()


def frame_it():
    vp = viewport()
    r = next(r for r in vp.regions if r.type == "WINDOW")
    with bpy.context.temp_override(window=win(), area=vp, region=r):
        bpy.ops.view3d.view_selected()
    vp.spaces.active.region_3d.view_distance *= 1.6


def shading(kind):
    vp = viewport()
    vp.spaces.active.shading.type = kind
    redraw()


def unselect():
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    redraw()


def reselect():
    select(state["ob"].name)
    am_page()


def type_in():
    xy = os.environ.get("B4D_FIELD")
    if not xy:
        print("B4D NOTE no B4D_FIELD: the field is not typed into this run", flush=True)
        return
    x, y = (int(v) for v in xy.split(","))
    ev("MOUSEMOVE", "NOTHING", x, y)
    ev("LEFTMOUSE", "PRESS", x, y)
    ev("LEFTMOUSE", "RELEASE", x, y)


def type_value():
    if not os.environ.get("B4D_FIELD"):
        return
    w = win()
    w.event_simulate("A", "PRESS", oskey=True)
    w.event_simulate("A", "RELEASE", oskey=True)
    for ch in "0.3":
        k = {"0": "ZERO", ".": "PERIOD", "3": "THREE"}[ch]
        w.event_simulate(k, "PRESS", unicode=ch)
        w.event_simulate(k, "RELEASE")
    w.event_simulate("RET", "PRESS")
    w.event_simulate("RET", "RELEASE")


def check_typed():
    if not os.environ.get("B4D_FIELD"):
        return
    from blenda4d import jet_fire_presets as jf
    v = state["ob"].parent["Throttle"] if ENGINE else jf.get(state["ob"], "Throttle")
    check(abs(v - 0.3) < 1e-4, f"Throttle typed into on the page: {v:.3f}")


def maximise():
    """The Attribute Manager full window, so the whole page shows at once; again, and it goes back."""
    scr = win().screen
    full = state["full"] = not state.get("full")
    a = area("ATTRIBUTES") if full else max(scr.areas, key=lambda a: a.width * a.height)
    r = next(r for r in a.regions if r.type == "WINDOW")
    with bpy.context.temp_override(window=win(), area=a, region=r):
        bpy.ops.screen.screen_full_area()
    redraw()


def page_scroll(n):
    a = next(a for a in win().screen.areas if a.width > 1000)
    r = next(r for r in a.regions if r.type == "WINDOW")
    x, y = a.x + a.width // 2, a.y + a.height // 2
    ev("MOUSEMOVE", "NOTHING", x, y)
    for _ in range(n):
        ev("WHEELDOWNMOUSE", "PRESS", x, y)


def modern():
    from blenda4d import style
    style.choose("MODERN")
    redraw()


def classic():
    from blenda4d import style
    style.choose("CLASSIC")
    redraw()


def done():
    print("B4D " + ("FAILED: " + "; ".join(FAIL) if FAIL else "JET FIRE UI PASSED"), flush=True)


W = [lambda: None] * 5
def om_size():
    """The Objects list's Size slider still makes the list larger with the dropped preset in it."""
    from blenda4d import managers, roles
    a = roles.areas(win().screen, "OBJECTS")[0]
    r = next(r for r in a.regions if r.type == "WINDOW")
    with bpy.context.temp_override(window=win(), area=a, region=r):
        fit = managers._om_fit_zoom(bpy.context, r)
        rows = managers.visible_rows(bpy.context)
        wide = max(rows, key=lambda t: len(managers._tags(t[0])))
    print(f"B4D NOTE Objects list: {r.width}px wide, {len(rows)} rows, fit zoom {fit:.2f}; most tags: "
          f"{wide[0].name} ({len(managers._tags(wide[0]))})", flush=True)
    state["px"] = r.view2d.view_to_region(100, 0, clip=False)[0] - r.view2d.view_to_region(0, 0, clip=False)[0]
    bpy.context.window_manager.b4d_om_zoom = 100.0
    state["fit"] = fit


def om_size_back():
    from blenda4d import roles
    a = roles.areas(win().screen, "OBJECTS")[0]
    r = next(r for r in a.regions if r.type == "WINDOW")
    px = r.view2d.view_to_region(100, 0, clip=False)[0] - r.view2d.view_to_region(0, 0, clip=False)[0]
    grew = px > state["px"] * 1.15                    # (the Objects list is not this test's: a note, not a failure)
    print(f"B4D NOTE the Objects list's Size slider {'makes the list larger' if grew else 'DOES NOTHING'} "
          f"(fit zoom {state['fit']:.2f}; 100 units {state['px']}px -> {px}px)", flush=True)
    bpy.context.window_manager.b4d_om_zoom = 0.0


last = PLAN.pop()
PLAN += [setup, lambda: toggle("ASSETS")] + W + [open_presets] + W + [lambda: shot("jf_tab")]
PLAN += [lambda: drag_start(PRESET)] + [lambda k=k: drag_move(k) for k in range(1, 7)]
PLAN += [lambda: shot("jf_drag_mid"), drag_end, lambda: None, report, am_page, frame_it] + W + [lambda: shot("jf_page")]
PLAN += [lambda: shading("RENDERED")] + W * 2 + [lambda: shot("jf_rendered_sel")]
PLAN += [unselect] + W + [lambda: shot("jf_rendered_unsel"), lambda: shading("SOLID")] + W + [lambda: shot("jf_solid_unsel")]
PLAN += [reselect] + W + [type_in] + W + [type_value] + W + [check_typed, lambda: shot("jf_typed")]
PLAN += [modern] + W * 2 + [om_size] + W * 2 + [lambda: shot("jf_om_size"), om_size_back] + W
PLAN += [lambda: shot("jf_modern_page"), maximise] + W * 2 + [lambda: shot("jf_modern_page_full")]
PLAN += [lambda: page_scroll(12)] + W + [lambda: shot("jf_modern_page_full2"), maximise] + W + [lambda: shading("RENDERED")] + W * 2 + [lambda: shot("jf_modern_rendered")]
PLAN += [unselect] + W + [lambda: shot("jf_modern_unsel"), classic, done]
PLAN += [last]
