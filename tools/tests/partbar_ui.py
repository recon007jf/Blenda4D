# UI run of the Particles tab (layouts.py) and its named tool bar (partbar.py): the bar shows in that tab only, a
# click on a row makes that particle object, the layout stays whole, Classic shows the names alone.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --enable-event-simulate --window-geometry 100 60 1700 1000 \
#       --python tools/tests/partbar_ui.py
# Prints "B4D PB ok ..." per check and "B4D PB FAIL ..." for every check that does not hold.
import os, runpy, bpy
os.environ["B4D_STEPS"] = "wait"
ns = runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "try_ui.py"))
PLAN, _shot = ns["PLAN"], ns["shot"]
def shot(n):
    for a in bpy.context.window_manager.windows[0].screen.areas: a.tag_redraw()
    with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
    _shot(n)
_k = {}
def w(): return bpy.context.window_manager.windows[0]
def style(x):
    from blenda4d import style as st; st.choose(x)
def tab(name):
    def go():
        from blenda4d import build
        build.run_steps(build.switch_steps(w(), name))
    return go
def check(n, ok): print("B4D PB", "ok" if ok else "FAIL", n, flush=True)
def row_xy(label):
    from blenda4d import partbar
    host, boxes = partbar._layout(w())
    b = next(b for b in boxes if b[4]["label"] == label)
    r = host[1]
    return int(r.x + (b[0] + b[2]) / 2), int(r.y + (b[1] + b[3]) / 2)
def hover():
    x, y = row_xy("Turbulence"); w().event_simulate("MOUSEMOVE", "NOTHING", x=x, y=y)
def click():
    _k["n"] = len(bpy.data.objects)
    x, y = row_xy("Basic Emitter")
    w().event_simulate("MOUSEMOVE", "NOTHING", x=x, y=y)
    w().event_simulate("LEFTMOUSE", "PRESS", x=x, y=y); w().event_simulate("LEFTMOUSE", "RELEASE", x=x, y=y)
def made():
    from blenda4d import particles
    ob = bpy.context.view_layer.objects.active
    check("a click makes a Basic Emitter", ob is not None and particles.kind(ob) == "pt_emitter")
def away():
    v = max((a for a in w().screen.areas if a.type == "VIEW_3D"), key=lambda a: a.width * a.height)
    w().event_simulate("MOUSEMOVE", "NOTHING", x=v.x + v.width // 2, y=v.y + v.height // 2)
def intact():
    from blenda4d import build; return build.intact(w().screen)
W = [lambda: None] * 6
PLAN += [lambda: style("MODERN")] + W + [tab("Particles")] + W * 2 + [
    lambda: check("the bar shows in the Particles tab", __import__("blenda4d.partbar").partbar._layout(w())[0] is not None),
    lambda: check("layout whole", intact()), hover] + W * 2 + [lambda: shot("pb_modern"), click] + W + [made, away] + W
PLAN += [tab("Layout")] + W * 2 + [lambda: check("not in the Layout tab", __import__("blenda4d.partbar").partbar._layout(w())[0] is None), lambda: check("layout whole again", intact())]
PLAN += [lambda: style("CLASSIC")] + W * 2 + [tab("Particles")] + W * 2 + [lambda: check("Classic: the bar shows", __import__("blenda4d.partbar").partbar._layout(w())[0] is not None), lambda: check("Classic: whole", intact()), lambda: shot("pb_classic"), tab("Layout")] + W * 2 + [lambda: bpy.ops.wm.quit_blender()]
