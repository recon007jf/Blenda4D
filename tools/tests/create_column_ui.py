# UI run of the create column as a panel of its own (keepsize.py), Modern: with the Material Manager open beside the
# viewport, the create column is its own panel between the Material Manager and the managers. Dragging either of its
# edges moves the column with that edge; the column keeps its width. Real drags of the panel edges.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --enable-event-simulate --no-window-focus \
#       --window-geometry 100 60 1700 1000 --python tools/tests/create_column_ui.py
# Prints "B4D CC ok ..." per check and "B4D CC FAIL ..." for every check that does not hold.
import os, runpy, bpy
os.environ["B4D_STEPS"] = "wait"
ns = runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "try_ui.py"))
PLAN, OUT, STEP = ns["PLAN"], ns["OUT"], ns["_i"]
_keep = {}
W = [lambda: None] * 4


def until(cond, most=20):
    left = [most]

    def go():
        try:
            ok = cond()
        except Exception:
            ok = False
        if not ok and left[0] > 0:
            left[0] -= 1
            STEP[0] -= 1
        else:
            left[0] = most
    return go


def w():
    return bpy.context.window_manager.windows[0]


def check(n, ok):
    print("B4D CC", "ok" if ok else "FAIL", n, flush=True)


def area(role):
    from blenda4d import roles
    return next(iter(roles.areas(w().screen, role)), None)


def want():
    from blenda4d import build
    return build.px(build.create_px())                 # Modern's is as narrow as the tools column (GH #82)


def right_width():
    a = area("CREATE")
    return a is not None and abs(a.width - want()) <= 4


def shot(n):
    for a in w().screen.areas:
        a.tag_redraw()
    with bpy.context.temp_override(window=w()):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
        bpy.ops.screen.screenshot(filepath=os.path.join(OUT, n + ".png"))


def note():
    a = area("CREATE")
    _keep.update(x=a.x, width=a.width, objects=area("OBJECTS").x)
    print("B4D CC note: create column x %d width %d (wants %d), Object Manager x %d" % (a.x, a.width, want(), area("OBJECTS").x), flush=True)


def drag(edge, by):
    """Steps: press on the create column's edge, move by `by` pixels in a few steps, let go."""
    def at():
        a = area("CREATE")
        return (a.x - 1 if edge == "LEFT" else a.x + a.width), a.y + a.height // 2

    def press():
        x, y = _keep["at"] = at()
        w().event_simulate("MOUSEMOVE", "NOTHING", x=x, y=y)
        w().event_simulate("LEFTMOUSE", "PRESS", x=x, y=y)

    def move(k):
        def go():
            x, y = _keep["at"]
            w().event_simulate("MOUSEMOVE", "NOTHING", x=x + by * k // 3, y=y)
        return go

    def let_go():
        x, y = _keep["at"]
        w().event_simulate("LEFTMOUSE", "RELEASE", x=x + by, y=y)
    return [press, move(1), move(2), move(3), let_go]


def toggle_materials():
    from blenda4d import build
    build.toggle(w(), "MATERIALS", True)


PLAN += [lambda: __import__("blenda4d.style").style.choose("MODERN")] + W
PLAN += [toggle_materials, until(lambda: area("CREATE") is not None and not __import__("blenda4d.build").build.busy())] + W
PLAN += [lambda: check("the Material Manager open: the create column is a panel of its own", area("CREATE") is not None),
         note, lambda: check("it has its width (%d)" % area("CREATE").width, right_width()), lambda: shot("cc_start")]
# the width holds while nothing is dragged (no edge moved by itself)
PLAN += W * 3 + [lambda: check("it stays put while nothing is dragged", area("CREATE").x == _keep["x"] and right_width())]
# its left edge dragged 80 pixels left: the column moves left with it, keeps its width, the managers grow
PLAN += drag("LEFT", -80) + [until(lambda: right_width() and area("CREATE").x != _keep["x"])] + W
PLAN += [lambda: check("left edge dragged: it keeps its width (%d)" % area("CREATE").width, right_width()),
         lambda: check("left edge dragged: it moved with the edge (x %d, was %d)" % (area("CREATE").x, _keep["x"]),
                       abs(area("CREATE").x - (_keep["x"] - 80)) <= 10),
         lambda: check("left edge dragged: the managers took the difference", area("OBJECTS").x < _keep["objects"] - 60),
         lambda: shot("cc_left"), note]
# its right edge dragged 60 pixels right: the column moves right with it, the Material Manager grows
PLAN += drag("RIGHT", 60) + [until(lambda: right_width() and area("CREATE").x != _keep["x"])] + W
PLAN += [lambda: check("right edge dragged: it keeps its width (%d)" % area("CREATE").width, right_width()),
         lambda: check("right edge dragged: it moved with the edge (x %d, was %d)" % (area("CREATE").x, _keep["x"]),
                       abs(area("CREATE").x - (_keep["x"] + 60)) <= 10),
         lambda: shot("cc_right"), note]
PLAN += W * 3 + [lambda: check("and stays put after", right_width() and area("CREATE").x == _keep["x"])]
PLAN += [lambda: open(os.path.join(OUT, "cc_done.txt"), "w").write("ok"), lambda: None, lambda: bpy.ops.wm.quit_blender()]
