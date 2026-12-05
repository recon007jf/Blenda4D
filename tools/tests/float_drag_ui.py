# UI run of floating by dragging (grip.py), Modern. Joseph: "Grab it and drag it out into open space. Don't allow it to
# connect near another edge ... Let it float." A page's menu icon (≡) dragged into open space floats that page as a window
# of its own; dragged near the viewport's edge it docks there as before. Real drags of the menu icon.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --enable-event-simulate --no-window-focus \
#       --window-geometry 100 60 1700 1000 --python tools/tests/float_drag_ui.py
# Prints "B4D FD ok ..." per check and "B4D FD FAIL ..." for every check that does not hold; float_drag_done.txt at the end.
import os, runpy, bpy
os.environ["B4D_STEPS"] = "wait"
ns = runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "try_ui.py"))
PLAN, OUT, STEP = ns["PLAN"], ns["OUT"], ns["_i"]
W = [lambda: None] * 4
_k = {}


def until(cond, most=25):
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
    print("B4D FD", "ok" if ok else "FAIL", n, flush=True)


def area(role):
    from blenda4d import roles
    return next(iter(roles.areas(w().screen, role)), None)


def view():
    from blenda4d import dock
    return dock._view(w())


def floats(name):
    from blenda4d import floating
    return floating.window_of(name) is not None


def shot(n):
    for a in w().screen.areas:
        a.tag_redraw()
    with bpy.context.temp_override(window=w()):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
        bpy.ops.screen.screenshot(filepath=os.path.join(OUT, n + ".png"))


def shot_float(name, n):
    from blenda4d import floating
    fw = floating.window_of(name)
    if fw is None:
        return
    with bpy.context.temp_override(window=fw):            # a temporary screen: no screen override
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
        for _ in range(2):                                  # the first can be the frame before the window drew (blank)
            bpy.ops.screen.screenshot(filepath=os.path.join(OUT, n + ".png"))


def icon_xy(role):
    """The shown page's menu icon (≡) at the start of its menu row."""
    from blenda4d import grip, tabs
    a = area(role)
    r = next(r for r in a.regions if r.type == "WINDOW")
    rs = tabs.tab_rects(r)
    s = bpy.context.preferences.system.ui_scale
    return int(r.x + grip._drawn.get(r.as_pointer(), 0) + 10 * s), int(r.y + rs[0][2] - 12 * s)


def drag(role, to):
    """Steps: press on role's menu icon, move there in steps, let go."""
    def press():
        _k["from"] = icon_xy(role)
        x, y = _k["from"]
        w().event_simulate("MOUSEMOVE", "NOTHING", x=x, y=y)
        w().event_simulate("LEFTMOUSE", "PRESS", x=x, y=y)

    def move():
        x0, y0 = _k["from"]
        x1, y1 = _k["to"] = to()
        for i in range(1, 11):
            w().event_simulate("MOUSEMOVE", "NOTHING", x=x0 + (x1 - x0) * i // 10, y=y0 + (y1 - y0) * i // 10)

    def let_go():
        x, y = _k["to"]
        w().event_simulate("LEFTMOUSE", "RELEASE", x=x, y=y)
    return [press, move, lambda: None, let_go]


def R(win):
    """Pixels per screen unit of a window (2 on a Retina display)."""
    from blenda4d import floatmove
    return floatmove.ratio(win)


def fwin(name):
    from blenda4d import floating
    return floating.window_of(name)


def float_drag(name, to):
    """Steps: press on the floating window's own ≡, move so the pointer goes to screen point to() in steps (the window
    follows it, so each step is given where the pointer is in the window as it is then), let go."""
    def icon():
        from blenda4d import grip, tabs
        a = fwin(name).screen.areas[0]
        r = next(r for r in a.regions if r.type == "WINDOW")
        rs = tabs.tab_rects(r)
        s = bpy.context.preferences.system.ui_scale
        return int(r.x + grip._drawn.get(r.as_pointer(), 0) + 10 * s), int(r.y + rs[0][2] - 12 * s)

    def press():
        fw = fwin(name)
        x, y = icon()
        _k["fw"], _k["at"], _k["px"] = fw, (fw.x + x / R(fw), fw.y + y / R(fw)), (x, y)   # the pointer on the screen
        _k["org"] = (fw.x, fw.y)
        fw.event_simulate("MOUSEMOVE", "NOTHING", x=x, y=y)
        fw.event_simulate("LEFTMOUSE", "PRESS", x=x, y=y)

    def move():
        # as the OS gives it: each event is where the pointer is in the window as it was after the move before (the
        # window follows the pointer, so that is the press point plus this step's movement)
        fw = _k["fw"]
        sx0, sy0 = _k["at"]
        px, py = _k["px"]
        r = R(fw)
        sx1, sy1 = _k["dest"] = to()
        last = (sx0, sy0)
        for i in range(1, 11):
            sx, sy = sx0 + (sx1 - sx0) * i / 10, sy0 + (sy1 - sy0) * i / 10
            fw.event_simulate("MOUSEMOVE", "NOTHING", x=int(px + (sx - last[0]) * r), y=int(py + (sy - last[1]) * r))
            last = (sx, sy)
        _k["rel"] = (px, py)

    def let_go():
        from blenda4d import floatmove
        _k["band"] = floatmove._drag.get("hit")
        px, py = _k["rel"]
        _k["fw"].event_simulate("LEFTMOUSE", "RELEASE", x=int(px), y=int(py))
    return [press, move, lambda: None, let_go]


def on_screen(local):
    """A point in the main window as a point on the screen."""
    def go():
        x, y = local()
        return w().x + x / R(w()), w().y + y / R(w())
    return go


def right_edge():
    v = view()
    return v.x + v.width - 25, v.y + v.height // 2


def middle():
    v = view()
    return v.x + v.width // 2, v.y + v.height // 2


def bottom_edge():
    v = view()
    return v.x + v.width // 2, v.y + 20


def dock_back(name):
    def go():
        from blenda4d import floating
        floating.dock(name)
    return go


PLAN += [lambda: __import__("blenda4d.style").style.choose("MODERN")] + W
PLAN += [lambda: __import__("blenda4d.build").build.toggle(w(), "MATERIALS", True),
         until(lambda: area("MATERIALS") is not None and not __import__("blenda4d.build").build.busy())] + W
# the Material Manager's ≡ dragged into the middle of the viewport: it floats
PLAN += [lambda: _k.update(mm=(area("MATERIALS").width / R(w()), area("MATERIALS").height / R(w())))]
PLAN += drag("MATERIALS", middle) + [until(lambda: floats("MATERIALS"))] + W * 2 + [
    lambda: check("dropped: it opens where it was let go, about its docked size (%s)" % frame_ok(
        "MATERIALS", w().x + _k["to"][0] / R(w()), w().y + _k["to"][1] / R(w()), _k["mm"])[1],
        frame_ok("MATERIALS", w().x + _k["to"][0] / R(w()), w().y + _k["to"][1] / R(w()), _k["mm"])[0]),
    lambda: check("Material Manager: its ≡ dragged into open space floats it", floats("MATERIALS")),
    lambda: check("Material Manager: its column left the layout", area("MATERIALS") is None),
    lambda: shot("fd_mm_floating")] + W * 3 + [lambda: shot_float("MATERIALS", "fd_mm_window")]
# floating, its own ≡ moves its window (Joseph: "One ≡ handle does everything: float, move and re-dock")
def screen_of(x, y):
    from blenda4d import floatmove
    for sc in floatmove._screens():
        sx, sy, sw, sh = sc
        if sx <= x < sx + sw and sy <= y < sy + sh:
            return sc
    return None


def frame_ok(name, sx, sy, size=None):
    """The floating window's top-left is at screen point sx, sy (kept inside its display), on that display, and about
    the docked size."""
    fw = fwin(name)
    if fw is None:
        return False, "no window"
    top = fw.y + fw.height                                 # the content's top; the title bar is above it
    sc = screen_of(sx, sy)
    inside = sc is not None and sc[0] - 2 <= fw.x and fw.x + fw.width <= sc[0] + sc[2] + 2 and sc[1] - 2 <= fw.y
    if sc is not None:                                      # kept inside its display: pushed left or up if it would run off
        left = min(max(sx, sc[0]), sc[0] + sc[2] - fw.width)
        frame_top = max(min(sy, sc[1] + sc[3]), sc[1] + fw.height + (sy - top if 0 <= sy - top <= 60 else 32))
    else:
        left, frame_top = sx, sy
    near = abs(fw.x - left) <= 10 and 0 <= frame_top - top <= 60
    sized = size is None or (abs(fw.width - max(240, size[0])) <= 12 and abs(fw.height - max(160, size[1])) <= 12)
    return inside and near and sized, "window %d,%d %dx%d, drop %d,%d, expected left %d top %d, screen %s, size %s" % (
        fw.x, fw.y, fw.width, fw.height, sx, sy, left, frame_top, sc, size)


def other_screen_point():
    """The middle of a display the main window is not on, in the main window's pixels (None with one display)."""
    from blenda4d import floatmove
    m = w()
    for sc in floatmove._screens():
        sx, sy, sw, sh = sc
        if not (sx <= m.x + m.width // 2 < sx + sw and sy <= m.y + m.height // 2 < sy + sh):
            return int((sx + sw // 3 - m.x) * R(m)), int((sy + sh * 2 // 3 - m.y) * R(m))
    return None


def moved_by():
    sx0, sy0 = _k["at"]
    sx1, sy1 = _k["dest"]
    return sx1 - sx0, sy1 - sy0


def beside():
    """A spot 200 points right of where the floating ≡ was grabbed: the window moves sideways and stays on its display
    (the ≡ is at the window's top, so dragging it down to the viewport's middle would push a tall window off the
    screen's foot, where macOS nudges it back)."""
    sx, sy = _k["at"]
    return sx + 200, sy - 20


PLAN += float_drag("MATERIALS", beside) + W + [
    lambda: check("floating: its ≡ moved the window (x %d -> %d, y %d -> %d, pointer moved %s)" % (
        _k["org"][0], fwin("MATERIALS").x, _k["org"][1], fwin("MATERIALS").y, moved_by()),
        abs(fwin("MATERIALS").x - _k["org"][0] - moved_by()[0]) <= 6 and abs(fwin("MATERIALS").y - _k["org"][1] - moved_by()[1]) <= 6),
    lambda: check("floating: still floating after the move", floats("MATERIALS")),
    lambda: shot("fd_mm_moved")]
# and dropped on the viewport's right edge it docks there again
PLAN += float_drag("MATERIALS", on_screen(right_edge)) + [until(lambda: not floats("MATERIALS") and area("MATERIALS") is not None)] + W + [
    lambda: check("floating: while over the edge the band showed (%s)" % (_k.get("band"),), bool(_k.get("band"))),
    lambda: check("floating: its ≡ dropped on the right edge docks it again", area("MATERIALS") is not None and not floats("MATERIALS")),
    lambda: check("docked on the right of the viewport", area("MATERIALS") is not None and area("MATERIALS").x > view().x),
    lambda: shot("fd_mm_redocked")]
# dragged near the viewport's foot it docks there; it does not float
PLAN += drag("MATERIALS", bottom_edge) + [until(lambda: __import__("blenda4d.dock").dock.side(w(), "MATERIALS") == "BOTTOM")] + W + [
    lambda: check("near an edge: it docks there (bottom)", __import__("blenda4d.dock").dock.side(w(), "MATERIALS") == "BOTTOM"),
    lambda: check("near an edge: no floating window", not floats("MATERIALS")), lambda: shot("fd_mm_bottom")]
# dropped on the other display: it opens there, where it was let go (the film's take: it opened on another one)
PLAN += [lambda: _k.update(other=other_screen_point())]
PLAN += [lambda: None if _k["other"] else check("one display only: the other-display drop is not tried", True)]
PLAN += drag("MATERIALS", lambda: _k["other"] or middle()) + [until(lambda: floats("MATERIALS"))] + W * 2 + [
    lambda: check("other display: it opens there, where it was let go (%s)" % frame_ok(
        "MATERIALS", w().x + _k["to"][0] / R(w()), w().y + _k["to"][1] / R(w()))[1],
        frame_ok("MATERIALS", w().x + _k["to"][0] / R(w()), w().y + _k["to"][1] / R(w()))[0])]
PLAN += [dock_back("MATERIALS"), until(lambda: not floats("MATERIALS") and area("MATERIALS") is not None)] + W
# its menu's Undock: it opens where it was docked, at that size
PLAN += [lambda: _k.update(dk=(w().x + area("MATERIALS").x / R(w()), w().y + (area("MATERIALS").y + area("MATERIALS").height) / R(w()),
                                area("MATERIALS").width / R(w()), area("MATERIALS").height / R(w()))),
         lambda: __import__("blenda4d.floating").floating.undock(w(), "MATERIALS"), until(lambda: floats("MATERIALS"))] + W * 2 + [
    lambda: check("Undock: it opens where it was docked, at that size (%s)" % frame_ok("MATERIALS", _k["dk"][0], _k["dk"][1], _k["dk"][2:])[1],
                  frame_ok("MATERIALS", _k["dk"][0], _k["dk"][1], _k["dk"][2:])[0]),
    lambda: shot("fd_mm_undocked")]
PLAN += [dock_back("MATERIALS"), until(lambda: not floats("MATERIALS") and area("MATERIALS") is not None)] + W
# one tab: Variations, shown in the Attribute Manager, dragged by its ≡ into open space
PLAN += [lambda: __import__("blenda4d.tabs").tabs.pick(w(), "ATTRIBUTES", "VARIATIONS")] + W[:2]
PLAN += drag("ATTRIBUTES", middle) + [until(lambda: floats("VARIATIONS"))] + W + [
    lambda: check("Variations: its ≡ dragged into open space floats it", floats("VARIATIONS")),
    lambda: check("Variations: the Attribute Manager shows its own page", __import__("blenda4d.tabs").tabs.page(area("ATTRIBUTES")) == "ATTRIBUTES"),
    lambda: shot("fd_var_floating")] + W * 3 + [lambda: shot_float("VARIATIONS", "fd_var_window")]
PLAN += [dock_back("VARIATIONS"), until(lambda: not floats("VARIATIONS"))] + W + [
    lambda: check("Variations docked again: a tab of the Attribute Manager", not floats("VARIATIONS"))]
PLAN += [lambda: open(os.path.join(OUT, "float_drag_done.txt"), "w").write("ok"), lambda: None, lambda: bpy.ops.wm.quit_blender()]
