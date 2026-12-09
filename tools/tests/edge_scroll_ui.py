# UI run of edge scroll (Joseph, Dec 8): a material dragged from the bottom of a long Material Manager list and held
# at its top edge scrolls the list up, faster the further out, until the top; let go there, it lands first.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> \
#     Blender --factory-startup --enable-event-simulate --window-geometry 100 60 1700 1000 --python tools/tests/edge_scroll_ui.py
import os
import sys
import traceback

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import addon_utils  # noqa: E402

addon_utils.enable("blenda4d", default_set=True)
from blenda4d import matman, roles  # noqa: E402

OUT = os.environ.get("B4D_OUT", "/tmp")
FAIL = []


def win():
    return bpy.context.window_manager.windows[0]


def check(what, cond, info=""):
    print("EDGE", "ok  " if cond else "FAIL", what, info, flush=True)
    if not cond:
        FAIL.append(what)


def shot(name):
    with bpy.context.temp_override(window=win()):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
        bpy.ops.screen.screenshot(filepath=os.path.join(OUT, name + ".png"))


def wait(n):
    for _ in range(n):
        yield


def area(role):
    a = next(a for a in win().screen.areas if roles.role(a) == role)
    return a, next(r for r in a.regions if r.type == "WINDOW")


def view_top(r):
    return r.view2d.region_to_view(0, r.height)[1]


def run():
    yield from wait(20)
    for i in range(60):
        bpy.data.materials.new("Edge.%02d" % i)
    if not [x for x in win().screen.areas if roles.role(x) == "MATERIALS"]:
        with bpy.context.temp_override(window=win()):
            bpy.ops.blenda4d.toggle_column(name="MATERIALS")
    bpy.context.window_manager.b4d_mm_px = 64
    yield from wait(10)
    ma, mr = area("MATERIALS")
    start_top = view_top(mr)
    with bpy.context.temp_override(window=win(), area=ma, region=mr):
        for _ in range(200):
            bpy.ops.view2d.scroll_down(deltay=40)
    yield from wait(4)
    check("list scrolled to its bottom first", view_top(mr) < start_top - 200, (start_top, view_top(mr)))
    with bpy.context.temp_override(window=win(), area=ma, region=mr):
        shown = matman.materials(bpy.context)
        last = shown[-1]
        i = len(shown) - 1
        x0, y0, x1, y1 = matman.tile_rect(bpy.context, mr, i)
    print("last", last.name, (x0, y0, x1, y1), "region", mr.height)
    with bpy.context.temp_override(window=win(), area=ma, region=mr):
        matman.select_only(bpy.context, [last], last)
    yield from wait(3)
    x, y = mr.x + (x0 + x1) / 2, mr.y + (y0 + y1) / 2
    w = win()
    w.event_simulate("MOUSEMOVE", "NOTHING", x=int(x), y=int(y))
    yield
    w.event_simulate("LEFTMOUSE", "PRESS", x=int(x), y=int(y))
    yield
    for k in range(1, 12):                          # drag up the list
        w.event_simulate("MOUSEMOVE", "NOTHING", x=int(x), y=int(y + k * 12))
        yield
    edge_y = mr.y + mr.height - 6                   # held inside the top band
    w.event_simulate("MOUSEMOVE", "NOTHING", x=int(x), y=int(edge_y))
    t0 = view_top(mr)
    yield from wait(4)
    shot("edge_1_scrolling")
    for _ in range(60):                             # held there; the timer keeps it scrolling
        yield
    w.event_simulate("MOUSEMOVE", "NOTHING", x=int(x), y=int(mr.y + mr.height + 30))   # past the edge: faster
    for _ in range(40):
        yield
    check("held at the top edge, the list scrolled up", view_top(mr) > t0 + 100, (t0, view_top(mr)))
    check("it reached the top", abs(view_top(mr) - start_top) < 2, (start_top, view_top(mr)))
    with bpy.context.temp_override(window=win(), area=ma, region=mr):
        fx0, fy0, fx1, fy1 = matman.tile_rect(bpy.context, mr, 0)
    dx, dy = mr.x + fx0 + 2, mr.y + (fy0 + fy1) / 2
    w.event_simulate("MOUSEMOVE", "NOTHING", x=int(dx), y=int(dy))
    yield from wait(3)
    shot("edge_2_at_top")
    w.event_simulate("LEFTMOUSE", "RELEASE", x=int(dx), y=int(dy))
    yield from wait(4)
    with bpy.context.temp_override(window=win(), area=ma, region=mr):
        order = [m.name for m in matman.materials(bpy.context)]
    check("dropped at the top, it is first", order[0] == last.name, order[:3])
    shot("edge_3_dropped")


_gen = []


def tick():
    if not _gen:
        _gen.append(run())
    try:
        next(_gen[0])
    except StopIteration:
        print("EDGE SCROLL UI", "ALL OK" if not FAIL else "FAILED: %d %s" % (len(FAIL), FAIL), flush=True)
        bpy.ops.wm.quit_blender()
        return None
    except Exception:
        traceback.print_exc()
        print("EDGE SCROLL UI FAILED: exception", flush=True)
        bpy.ops.wm.quit_blender()
        return None
    return 0.05


bpy.app.timers.register(tick, first_interval=4)
