# UI run of the Classic number sliders (sliders_classic.py): a Cloner's Copies, an Array modifier's Copies and a node group's inputs
# are picked in the Object Manager with real clicks and their Attribute Manager fields dragged with the mouse; the
# fill must move with the value.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> C4DKIT_NO_SESSION=1 Blender --factory-startup --enable-event-simulate \
#       --window-geometry 100 60 1700 1000 --python tools/tests/sliders_ui.py
# B4D_STYLE=MODERN|CLASSIC. B4D_DRAG_<ROW>=x,y,dx (window points from the top left; ROW is CLONER, ARRAY or PORTAL):
# where that row's field is and how far to drag it; without it only a screenshot is taken (to find the field).
# Prints "B4D SLIDERS ok|FAIL ..." per check.
import os
import runpy

import bpy

os.environ["B4D_STEPS"] = "wait"
HERE = os.path.dirname(os.path.abspath(__file__))
ns = runpy.run_path(os.path.join(HERE, "..", "try_ui.py"))
PLAN, _shot, row_y, row_index, om_region = ns["PLAN"], ns["shot"], ns["row_y"], ns["row_index"], ns["om_region"]
H = 1000
STYLE = os.environ.get("B4D_STYLE", "CLASSIC")


def win():
    return bpy.context.window_manager.windows[0]


def shot(name):
    with bpy.context.temp_override(window=win()):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
    _shot(f"{STYLE.lower()}_{name}")


def check(name, ok, extra=""):
    print("B4D SLIDERS", "ok" if ok else "FAIL", name, extra, flush=True)


def ev(t, v="PRESS", x=None, y=None):
    kw = {} if x is None else {"x": int(x), "y": int(H - y)}
    win().event_simulate(t, v, **kw)


def setup():
    from blenda4d import style
    style.choose(STYLE)
    bpy.ops.blenda4d.add_kind(kind="cloner")
    cl = bpy.context.object
    cl.name = "Cloner"
    sph = bpy.data.objects["Sphere"] if "Sphere" in bpy.data.objects else None
    if sph is not None:
        sph.parent = cl
    bpy.ops.mesh.primitive_cylinder_add(radius=0.2, depth=2, location=(0, -4, 1))
    p = bpy.context.object
    p.name = "Pillar"
    ar = p.modifiers.new("Array", "ARRAY")
    ar.count = 12
    ng = bpy.data.node_groups.new("Portal Rings", "GeometryNodeTree")
    it = ng.interface
    it.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    it.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    for name, typ, d, lo, hi in (("Points", "NodeSocketInt", 40000, None, None), ("Speed", "NodeSocketFloat", 1.0, 0.0, 4.0),
                                 ("Turbulence", "NodeSocketFloat", 0.22, 0.0, 2.0), ("Open", "NodeSocketFloat", 0.1, 0.0, 1.5),
                                 ("Sparks", "NodeSocketFloat", 0.012, 0.0, 0.5)):
        s = it.new_socket(name, in_out="INPUT", socket_type=typ)
        s.default_value = d
        if lo is not None:
            s.min_value, s.max_value = lo, hi
    gi, go = ng.nodes.new("NodeGroupInput"), ng.nodes.new("NodeGroupOutput")
    ng.links.new(gi.outputs[0], go.inputs[0])
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, location=(4, -4, 1))
    q = bpy.context.object
    q.name = "Ring"
    q.modifiers.new("Portal", "NODES").node_group = ng


def _row_of(kind, host=None):
    for o in bpy.data.objects:
        t = str(o.get("b4d_type", ""))
        if t == kind and (host is None or o.get("b4d_nh_host") == host):
            return o.name
    return None


ROWS = {"CLONER": lambda: "Cloner", "ARRAY": lambda: _row_of("nh_array"), "PORTAL": lambda: _row_of("nh_nodes")}
VALUE = {"CLONER": lambda: _cloner_copies(), "ARRAY": lambda: bpy.data.objects["Pillar"].modifiers["Array"].count,
         "PORTAL": lambda: _portal("Open")}


def _cloner_copies():
    from blenda4d import generators as g
    return g.gval(bpy.data.objects["Cloner"], "Count") if g.slot(bpy.data.objects["Cloner"], "Count") else g.gval(
        bpy.data.objects["Cloner"], "Copies")


def _portal(name):
    m = bpy.data.objects["Ring"].modifiers["Portal"]
    from blenda4d.primitives import input_slot
    o, a = input_slot(m, m.node_group.interface.items_tree[name].identifier)
    return getattr(o, a)


def click_row(key):
    st = {}

    def go():
        name = ROWS[key]()
        if name is None:
            check(f"{key} row exists", False)
            return
        r = om_region()
        st["x"], st["y"] = r.x + 70, row_y(row_index(name))
        win().event_simulate("MOUSEMOVE", "NOTHING", x=st["x"], y=st["y"])
    return [go, lambda: (win().event_simulate("LEFTMOUSE", "PRESS", x=st["x"], y=st["y"]),
                         win().event_simulate("LEFTMOUSE", "RELEASE", x=st["x"], y=st["y"])) if st else None,
            lambda: None, lambda: _tab(key), lambda: None, lambda: shot(f"{key.lower()}_page")]


def _tab(key):
    """B4D_TAB_<ROW>=x,y: a page tab to click first (the Cloner's Object tab)."""
    spec = os.environ.get(f"B4D_TAB_{key}")
    if spec:
        x, y = (float(v) for v in spec.split(","))
        ev("MOUSEMOVE", "NOTHING", x, y)
        ev("LEFTMOUSE", "PRESS", x, y)
        ev("LEFTMOUSE", "RELEASE", x, y)


def drag(key):
    spec = os.environ.get(f"B4D_DRAG_{key}")
    if not spec:
        return []
    x, y, dx = (float(v) for v in spec.split(","))
    st = {}

    def press():
        st["v0"] = VALUE[key]()
        ev("MOUSEMOVE", "NOTHING", x, y)
        ev("LEFTMOUSE", "PRESS", x, y)
    out = [lambda: ev("MOUSEMOVE", "NOTHING", x, y), lambda: None, lambda: shot(f"{key.lower()}_before"), press]
    for k in range(1, 9):
        out.append(lambda k=k: ev("MOUSEMOVE", "NOTHING", x + dx * k / 8, y))
        if k == 4:
            out.append(lambda: shot(f"{key.lower()}_mid"))
    out += [lambda: shot(f"{key.lower()}_end"), lambda: ev("LEFTMOUSE", "RELEASE", x + dx, y), lambda: None,
            lambda: check(f"{key} drag changes the value", VALUE[key]() != st["v0"], f"{st['v0']} -> {VALUE[key]()}"),
            lambda: shot(f"{key.lower()}_after")]
    return out


PLAN += [setup] + [lambda: None] * 6
for key in ("CLONER", "ARRAY", "PORTAL"):
    PLAN += click_row(key) + drag(key)
if os.environ.get("B4D_VIEWER"):                # B4D_VIEWER=x,y;x,y...: clicks to reach the Render Viewer's Color page
    for xy in os.environ["B4D_VIEWER"].split(";"):
        x, y = (float(v) for v in xy.split(","))
        PLAN += [lambda x=x, y=y: (ev("MOUSEMOVE", "NOTHING", x, y), ev("LEFTMOUSE", "PRESS", x, y),
                                   ev("LEFTMOUSE", "RELEASE", x, y)), lambda: None, lambda: None]
    PLAN += [lambda: shot("viewer")]
    PLAN += drag("VIEWER")
VALUE["VIEWER"] = lambda: __import__("blenda4d").viewer_ui.S.fx.get("exposure")
PLAN += [lambda: open(os.path.join(os.environ.get("B4D_OUT", "/tmp"), "sliders_done.txt"), "w").write("ok")]
if not os.environ.get("B4D_KEEP"):
    PLAN += [lambda: bpy.ops.wm.quit_blender()]
