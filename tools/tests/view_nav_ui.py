# UI run of the viewport's Move, Zoom and Rotate icons (bars.BLENDA4D_OT_view_nav): press on each icon and drag; the view
# must pan, zoom or orbit, and the icon under the pointer or in use is lit. Then in four views: the Top view pans and zooms, and its Rotate icon does nothing (side views
# stay flat), while the Perspective view still orbits. B4D_STYLE=MODERN runs it in the Modern style (its header icons must sit in the same slots).
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --enable-event-simulate --window-geometry 100 60 1700 1000 \
#       --python tools/tests/view_nav_ui.py
# B4D_PART=DRAG, LIT, KEYS, SCROLL or AROUND runs one part. Prints "B4D NAV ok ..." per check and "B4D NAV FAIL ..." for every check that does not hold; "B4D NAV slots" gives the row and
# the window pixels of the three slots (nav_full.png is the window).
import os
import runpy

import bpy

os.environ["B4D_STEPS"] = "wait"
HERE = os.path.dirname(os.path.abspath(__file__))
ns = runpy.run_path(os.path.join(HERE, "..", "try_ui.py"))
PLAN, _shot, OUT = ns["PLAN"], ns["shot"], ns["OUT"]
STYLE = os.environ.get("B4D_STYLE", "CLASSIC")
_k = {}


def win():
    return bpy.context.window_manager.windows[0]


def check(name, ok):
    print("B4D NAV", "ok" if ok else "FAIL", STYLE, name, flush=True)


def view():
    from blenda4d import build, quadview
    if _k.get("corner"):                                  # one of the four views
        return next(a for a in quadview.views(win().screen) if quadview.corner_of(a, win().screen) == _k["corner"])
    return build.biggest_view(win().screen)


def row():
    """The viewport's icon row (the tool header; the header holds the tabs)."""
    a = view()
    return max((r for r in a.regions if r.type in {"TOOL_HEADER", "HEADER"} and r.height > 1),
               key=lambda r: (r.type == "TOOL_HEADER", r.width))


def slot(k):
    """The middle of an icon as it is drawn, read from a picture of the window: k counts from the right, 0 is the
    four-views button. Not worked out from the interface scale, which is what the operator does and could get wrong."""
    import numpy as np
    r, scale = row(), bpy.context.preferences.system.ui_scale
    path = os.path.join(OUT, "nav_icons.png")
    with bpy.context.temp_override(window=win()):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
        bpy.ops.screen.screenshot(filepath=path)
    img = bpy.data.images.load(path)
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    x0 = r.x + r.width - int(110 * scale)
    strip = px.reshape(h, w, 4)[r.y + int(4 * scale):r.y + r.height - int(4 * scale), x0:r.x + r.width - int(4 * scale), :3].mean(axis=2)
    lit = np.flatnonzero((np.abs(strip - np.median(strip)) > 0.15).any(axis=0))
    icons = np.split(lit, np.flatnonzero(np.diff(lit) > 3 * scale) + 1)      # columns with something in them, icon by icon
    return int(x0 + (icons[-1 - k][0] + icons[-1 - k][-1]) // 2), int(r.y + r.height // 2)


def state():
    r3d = view().spaces.active.region_3d
    return tuple(r3d.view_location), tuple(r3d.view_rotation), r3d.view_distance


def drag(k):
    def go():
        x, y = slot(k)
        w = win()
        _k["before"] = state()
        w.event_simulate("MOUSEMOVE", "NOTHING", x=x, y=y)
        w.event_simulate("LEFTMOUSE", "PRESS", x=x, y=y)
        for i in range(1, 9):
            w.event_simulate("MOUSEMOVE", "NOTHING", x=x + 10 * i, y=y - 6 * i)
        w.event_simulate("LEFTMOUSE", "RELEASE", x=x + 80, y=y - 48)
    return go


def changed(what):
    def go():
        b, a = _k["before"], state()
        moved = {"PAN": b[0] != a[0], "ORBIT": b[1] != a[1], "ZOOM": abs(b[2] - a[2]) > 1e-4}
        check(what + " drag changes the view that way", moved[what])
        others = [k for k, v in moved.items() if v and k != what and not (what == "ORBIT" and k == "PAN")]
        check(what + " drag changes nothing else", not others)
    return go


def stays():
    check("ORBIT drag leaves a side view as it is", _k["before"] == state())
    check(f"...without an error {_k['errors']}", not _k["errors"])


def watch():
    """Keep what the icons' operator raises: Blender only prints it."""
    from blenda4d import bars
    cls, _k["errors"] = bars.BLENDA4D_OT_view_nav, []
    invoke = cls.invoke

    def watched(self, context, event):
        try:
            return invoke(self, context, event)
        except Exception as ex:
            _k["errors"].append(str(ex).strip())
            raise
    cls.invoke = watched


def four():
    a = view()
    with bpy.context.temp_override(window=win(), screen=win().screen, area=a, region=next(r for r in a.regions if r.type == "WINDOW")):
        bpy.ops.blenda4d.quad_view()


def corner(name):
    return lambda: _k.update(corner=name)


def lit():
    from blenda4d import navicons
    return tuple(v[1] if v else None for v in (navicons._state["hover"], navicons._state["active"]))


def point(k, press=None, dx=0):
    """Move the pointer onto an icon (dx beside it), and press or let go there."""
    def go():
        x, y = _k["at"] if press == "RELEASE" else slot(k)
        _k["at"] = (x, y)
        win().event_simulate("MOUSEMOVE", "NOTHING", x=x + dx, y=y)
        if press:
            win().event_simulate("LEFTMOUSE", press, x=x + dx, y=y)
        if press == "PRESS":
            win().event_simulate("MOUSEMOVE", "NOTHING", x=x + 12, y=y - 8)
    return go


def off():
    a = view()
    win().event_simulate("MOUSEMOVE", "NOTHING", x=a.x + a.width // 2, y=a.y + a.height // 2)


def shows(what, want):
    return lambda: check(f"{what}: lit {lit()}", lit() == want)


def picture(name):
    with bpy.context.temp_override(window=win()):         # else it is the frame before the change
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
    _shot(name)


def plus(name):
    """Is the white plus drawn in the middle of the view? Read from the picture."""
    import numpy as np
    im = bpy.data.images.load(os.path.join(OUT, name + ".png"), check_existing=False)
    w, h = im.size
    px = np.empty(w * h * 4, dtype=np.float32)
    im.pixels.foreach_get(px)
    bpy.data.images.remove(im)
    px = px.reshape(h, w, 4)[:, :, :3].min(axis=2)
    r = next(r for r in view().regions if r.type == "WINDOW")
    x, y, d = r.x + r.width // 2, r.y + r.height // 2, round(6 * bpy.context.preferences.system.ui_scale)
    return all(px[b, a] > 0.97 for a, b in ((x, y), (x - d, y), (x + d, y), (x, y - d), (x, y + d))) and px[y + d, x + d] < 0.97


def pluses(what, name, want):
    return lambda: check(f"{what}: the plus {'shows' if want else 'is gone'}", plus(name) == want)


def key(k, value, dx=0, move=True):
    def go():
        a = view()
        x, y = a.x + a.width // 3, a.y + a.height // 3
        alt = {"alt": True} if k == "LEFTMOUSE" else {}
        if value == "PRESS":
            win().event_simulate("MOUSEMOVE", "NOTHING", x=x, y=y)
        win().event_simulate(k, value, x=x + dx, y=y, **alt)
        if value == "PRESS" and move:
            for i in (1, 2, 3):
                win().event_simulate("MOUSEMOVE", "NOTHING", x=x + 14 * i, y=y + 6 * i, **alt)
    return go


def drawn():
    from blenda4d import navicons
    check("Alt and a press, not moved yet: the view was drawn again with the plus", navicons._state["plus"] == view().as_pointer())


def keys():
    """The keys 1, 2 and 3 move the view too: the same plus, and no icon lit."""
    out = []
    for k, what in (("ONE", "PAN"), ("TWO", "ZOOM"), ("THREE", "ORBIT"), ("LEFTMOUSE", "ALT_DRAG"), ("LEFTMOUSE", "ALT_PRESS")):
        n = f"nav_key_{what}"
        out += [lambda: _k.update(before=state()), key(k, "PRESS", move=what != "ALT_PRESS")] + W[:2] + [
                *([drawn] if what == "ALT_PRESS" else []), lambda n=n: picture(n), pluses(f"key {what}", n, True),
                key(k, "RELEASE", 0 if what == "ALT_PRESS" else 42)] + W[:2] + [
                lambda n=n: picture(n + "_end"), pluses(f"key {what} let go", n + "_end", False)]
    return out


def place(rv):
    """The view's place along its own right and up."""
    from mathutils import Vector
    return tuple(rv.view_location.dot(rv.view_rotation @ Vector(v)) for v in ((1, 0, 0), (0, 1, 0)))


def scroll(kind, what, dx=0, dy=9, way=None, **mods):
    """Two fingers or the wheel: the view moves that way. Zooming shows the plus, which goes by itself; moving shows none."""
    from blenda4d import navicons

    def go():
        a = view()
        x, y = a.x + a.width // 3, a.y + a.height // 3
        win().event_simulate("MOUSEMOVE", "NOTHING", x=x, y=y)
        rv = a.spaces.active.region_3d
        _k["before"], _k["place"] = state(), place(rv)
        for i in range(1, 4):
            win().event_simulate(kind, "PRESS" if kind.startswith("WHEEL") else "NOTHING", x=x + dx * i, y=y + (0 if kind.startswith("WHEEL") else dy * i), **mods)
        _k["plus"] = False

        def look():                                       # drawn within the first moments after the scroll
            _k["plus"] = _k["plus"] or navicons._state["plus"] == view().as_pointer()
            return None if _k["plus"] else 0.05
        bpy.app.timers.register(look, first_interval=0.05)

    def one_way():
        rv = view().spaces.active.region_3d
        right, up = (b - a for a, b in zip(_k["place"], place(rv)))
        kept, other = {"UP": (up, right), "DOWN": (-up, right), "LEFT": (-right, up), "RIGHT": (right, up)}[way]
        check(f"{name}: only {way.lower()} {(round(right, 4), round(up, 4))}", kept > 1e-3 and abs(other) < 1e-4)

    name = "+".join([*mods, kind]) + f" by {dx}, {dy}"
    return [go] + W[:2] + [changed(what)] + ([one_way] if way else []) + [
        lambda: check(f"{name}: the plus {'showed' if what == 'ZOOM' else 'did not show'}", _k["plus"] == (what == "ZOOM"))] + W[:1] + [
        lambda: check(f"{name}: the plus is gone after it", navicons._state["plus"] is None)]


def around(mode):
    """Orbit Around Selection: the plus is on the selection's middle, and that point stays put while the view turns."""
    seen = {}

    def begin():
        bpy.context.preferences.inputs.use_rotate_around_active = True
        ob = bpy.data.objects["Cube"]
        if mode == "EDIT":                                # the Cube is made by its settings and has no points of its own
            import bmesh
            me, bm = bpy.data.meshes.new("Points"), bmesh.new()
            bmesh.ops.create_cube(bm, size=2.0)
            bm.to_mesh(me)
            bm.free()
            ob = bpy.data.objects.new("Points", me)
            ob.location = (-3.0, 2.0, 1.0)
            bpy.context.scene.collection.objects.link(ob)
        with bpy.context.temp_override(window=win(), area=view()):
            for o in bpy.context.view_layer.objects:
                o.select_set(o == ob and mode not in {"NONE", "LAST"})
            bpy.context.view_layer.objects.active = ob
        if mode == "NONE":                                # nothing turned about yet: the view's middle, here not the origin
            view().spaces.active.region_3d.view_location = (1.5, 1.0, 0.5)
        with bpy.context.temp_override(window=win(), area=view()):
            if mode == "EDIT":
                bpy.ops.object.mode_set(mode="EDIT")
                bm = bmesh.from_edit_mesh(ob.data)
                for v in bm.verts:
                    v.select_set(v.co.x > 0)
                bm.select_flush(True)                # the face too: in face mode it is what counts
                bmesh.update_edit_mesh(ob.data)

    def spot():
        from blenda4d import navicons
        a = view()
        r = next(r for r in a.regions if r.type == "WINDOW")
        with bpy.context.temp_override(window=win(), area=a, region=r):
            return tuple(navicons.centre(bpy.context, "VIEW3D_OT_rotate"))

    def turned():
        a, b = seen["at"], spot()
        r = next(r for r in view().regions if r.type == "WINDOW")
        check(f"around the selection, {mode}: the marked point stays put {[round(v, 1) for v in a + b]}",
              abs(a[0] - b[0]) < 2 and abs(a[1] - b[1]) < 2 and tuple(view().spaces.active.region_3d.view_rotation) != seen["rot"])
        off_middle = abs(b[0] - r.width / 2) + abs(b[1] - r.height / 2)
        check(f"around the selection, {mode}: the view's middle only when nothing was turned about yet", (off_middle < 2) == (mode == "NONE"))

    def end():
        bpy.context.preferences.inputs.use_rotate_around_active = False
        if mode == "EDIT":
            with bpy.context.temp_override(window=win(), area=view()):
                bpy.ops.object.mode_set(mode="OBJECT")

    n = f"nav_around_{mode}"
    return [begin] + W[:2] + [lambda: seen.update(at=spot(), rot=tuple(view().spaces.active.region_3d.view_rotation)), key("THREE", "PRESS")] + W[:2] + [
        lambda: picture(n), turned, key("THREE", "RELEASE", 14)] + W[:2] + [end]


def too_many():
    """With more selected than can be gone through within a frame there is no plus, and none at an older point after that."""
    from blenda4d import navicons
    ob, r = bpy.data.objects["Points"], next(r for r in view().regions if r.type == "WINDOW")
    limits = navicons.MOST_OBJECTS, navicons.MOST_POINTS

    def middle():
        navicons._state["pivot"] = None
        return navicons.centre(bpy.context, "VIEW3D_OT_rotate")

    bpy.context.preferences.inputs.use_rotate_around_active = True
    with bpy.context.temp_override(window=win(), area=view(), region=r):
        bpy.context.view_layer.objects.active = ob
        for mode in ("OBJECT", "EDIT"):
            bpy.ops.object.mode_set(mode=mode)
            everything = bpy.ops.object.select_all if mode == "OBJECT" else bpy.ops.mesh.select_all
            everything(action="SELECT")
            navicons.MOST_OBJECTS, navicons.MOST_POINTS = 0, 7       # the mesh has 8 points
            check(f"too many selected, {mode}: no plus", middle() is None)
            everything(action="DESELECT")
            check(f"too many selected, {mode}: none at an older point either", middle() is None)
            navicons.MOST_OBJECTS, navicons.MOST_POINTS = limits
            everything(action="SELECT")
            check(f"few enough selected, {mode}: the plus is back", middle() is not None)
            everything(action="DESELECT")
            check(f"nothing selected, {mode}: the plus is at the last point", middle() is not None)
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.preferences.inputs.use_rotate_around_active = False


def states(tag):
    """Which icon is lit under the pointer and in use."""
    out = []
    for k, what in ((3, "PAN"), (2, "ZOOM"), (1, "ORBIT")):
        out += [point(k)] + W[:2] + [shows(f"{tag}: the pointer on {what}", (what, None)), lambda what=what: picture(f"nav_{tag}_{what}_hover"),
                point(k, "PRESS")] + W[:2] + [lambda what=what: check(f"{tag}: {what} in use, lit {lit()}", lit()[1] == what),
                lambda what=what: picture(f"nav_{tag}_{what}_active"), pluses(f"{tag}: {what} in use", f"nav_{tag}_{what}_active", True),
                pluses(f"{tag}: the pointer on {what}", f"nav_{tag}_{what}_hover", False), point(k, "RELEASE")] + W[:2] + [
                lambda what=what: check(f"{tag}: {what} let go, lit {lit()}", lit()[1] is None)]
    return out + [point(0)] + W[:2] + [shows(f"{tag}: the pointer on the four-views button", ("VIEWS", None)), off] + W[:2] + [
        shows(f"{tag}: the pointer in the view", (None, None))]


def mark():
    """The header's right end, with a mark under each slot."""
    with bpy.context.temp_override(window=win()):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
    _shot("nav_full")
    r = row()
    print("B4D NAV slots", STYLE, r.type, r.x, r.y, r.width, r.height, win().height, [slot(k) for k in (3, 2, 1)], flush=True)


def style():
    from blenda4d import style as st
    st.choose(STYLE)


W = [lambda: None] * 8
PART = os.environ.get("B4D_PART", "")                     # DRAG, LIT, KEYS, SCROLL or AROUND runs one part
PLAN += [style] + W + [mark]
if PART in ("", "DRAG"):
    for k, what in ((3, "PAN"), (2, "ZOOM"), (1, "ORBIT")):
        PLAN += [drag(k)] + W[:4] + [changed(what)]
if PART in ("", "LIT"):
    PLAN += states("one")
if PART in ("", "KEYS"):
    PLAN += keys()
if PART in ("", "SCROLL"):
    PLAN += scroll("WHEELUPMOUSE", "PAN", way="UP") + scroll("WHEELDOWNMOUSE", "PAN", way="DOWN")
    PLAN += scroll("WHEELUPMOUSE", "PAN", way="LEFT", shift=True) + scroll("WHEELRIGHTMOUSE", "PAN", way="RIGHT", shift=True)
    PLAN += scroll("WHEELUPMOUSE", "ZOOM", ctrl=True)
    PLAN += scroll("TRACKPADPAN", "PAN", 6, 9) + scroll("TRACKPADZOOM", "ZOOM", 0, 9)
if PART in ("", "AROUND"):
    PLAN += around("NONE") + around("OBJECT") + around("LAST") + around("EDIT") + [too_many] + W[:2]
PLAN += [watch, four] + W + [corner("TOP"), lambda: check("the Top view is locked", view().spaces.active.region_3d.lock_rotation)]
if PART in ("", "DRAG"):
    for k, what in ((3, "PAN"), (2, "ZOOM")):
        PLAN += [drag(k)] + W[:4] + [changed(what)]
    PLAN += [drag(1)] + W[:4] + [stays, corner("PERSP"), drag(1)] + W[:4] + [changed("ORBIT")]
if PART in ("", "LIT"):
    PLAN += [corner("TOP"), point(1)] + W[:2] + [shows("a side view's Rotate", (None, None)), corner("PERSP")] + states("four")
PLAN += [lambda: open(os.path.join(OUT, "nav_done.txt"), "w").write("ok"), lambda: bpy.ops.wm.quit_blender()]
