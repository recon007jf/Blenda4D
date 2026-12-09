# UI run of fixed manager tops (Joseph, Dec 8): scrolling a long list in the Material Manager, the Asset Browser or the
# Attribute Manager scrolls only the list; the title, menu bar and icon row stay at the top, in Classic and Modern,
# with a manager grouped as a tab, and the Object Manager as before.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> \
#     Blender --factory-startup --enable-event-simulate --window-geometry 100 60 1700 1000 --python tools/tests/fixed_heads_ui.py
import os
import sys
import traceback

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import addon_utils  # noqa: E402

addon_utils.enable("blenda4d", default_set=True)
from blenda4d import roles  # noqa: E402

OUT = os.environ.get("B4D_OUT", "/tmp")
FAIL = []


def win():
    return bpy.context.window_manager.windows[0]


def check(what, cond, info=""):
    print("HEADS", "ok  " if cond else "FAIL", what, info, flush=True)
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
    a = next((a for a in win().screen.areas if roles.role(a) == role), None)
    return a, (next(r for r in a.regions if r.type == "WINDOW") if a else None)


def view_top(r):
    return r.view2d.region_to_view(0, r.height)[1]


def wheel(role, n=30, up=False):
    """Real wheel events over the area's middle."""
    a, r = area(role)
    w = win()
    x, y = r.x + r.width // 2, r.y + r.height // 3
    w.event_simulate("MOUSEMOVE", "NOTHING", x=x, y=y)
    for _ in range(n):
        w.event_simulate("WHEELUPMOUSE" if up else "WHEELDOWNMOUSE", "PRESS", x=x, y=y)


def band(name, role, px):
    """The top px rows of the area's panel in screenshot `name`, as a list of pixel values."""
    import numpy as np
    a, r = area(role)
    img = bpy.data.images.load(os.path.join(OUT, name + ".png"), check_existing=False)
    w, h = img.size
    pix = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)
    bpy.data.images.remove(img)
    top = r.y + r.height
    return pix[top - px:top, r.x:r.x + r.width - 14, :3]           # not the scroll bar at the right edge


def same_top(a_shot, b_shot, role, px, what):
    import numpy as np
    a, b = band(a_shot, role, px), band(b_shot, role, px)
    diff = float(np.abs(a - b).max()) if a.shape == b.shape else 1.0
    check(what, diff < 0.02, "max pixel difference %.3f over the top %d px" % (diff, px))


def drag_am_top(by):
    """Drag the Attribute Manager's top edge down by `by` pixels (up when negative)."""
    am, _r = area("ATTRIBUTES")
    o, _r = area("OBJECTS")
    bar, _r = area("OM_BAR")
    upper = bar or o
    x, y = am.x + am.width // 2, (upper.y + am.y + am.height) // 2
    w = win()
    w.event_simulate("MOUSEMOVE", "NOTHING", x=x, y=y)
    w.event_simulate("LEFTMOUSE", "PRESS", x=x, y=y)
    for i in range(1, 9):
        w.event_simulate("MOUSEMOVE", "NOTHING", x=x, y=y - by * i // 8)
    w.event_simulate("LEFTMOUSE", "RELEASE", x=x, y=y - by)


def layout_report(tag):
    out = []
    for a in win().screen.areas:
        out.append("%s %s y=%d h=%d x=%d w=%d" % (roles.role(a), a.type, a.y, a.height, a.x, a.width))
    print("HEADS areas", tag, "\n   " + "\n   ".join(sorted(out)), flush=True)


def style(which):
    from blenda4d import style as st
    st.choose(which)


def make_library():
    """A scratch asset library of 60 materials (never the user's real one), so the Asset Browser has a long list."""
    lib = os.path.join(OUT, "lib")
    os.makedirs(lib, exist_ok=True)
    mats = set()
    for i in range(60):
        m = bpy.data.materials.new("Lib.%02d" % i)
        m.asset_mark()
        mats.add(m)
    bpy.data.libraries.write(os.path.join(lib, "mats.blend"), mats, fake_user=True)
    for m in mats:
        bpy.data.materials.remove(m)
    libs = bpy.context.preferences.filepaths.asset_libraries
    (libs.get("User Library") or libs.new(name="User Library")).path = lib


def run():
    make_library()
    yield from wait(20)
    for i in range(60):
        bpy.data.materials.new("Long.%02d" % i)
    ob = bpy.context.view_layer.objects.active or next(iter(bpy.context.scene.objects), None)
    if ob is not None:
        bpy.context.view_layer.objects.active = ob
        ob.select_set(True)
    if not area("MATERIALS")[0]:
        with bpy.context.temp_override(window=win()):
            bpy.ops.blenda4d.toggle_column(name="MATERIALS")
    bpy.context.window_manager.b4d_mm_px = 64
    yield from wait(12)
    for st in ("CLASSIC", "MODERN"):
        style(st)
        yield from wait(16)
        layout_report(st)
        shot("heads_%s_0_top" % st.lower())
        wheel("MATERIALS")
        wheel("ATTRIBUTES")
        yield from wait(6)
        _a, mr = area("MATERIALS")
        check(st + ": the material list scrolled", view_top(mr) < -100, view_top(mr))
        shot("heads_%s_1_scrolled" % st.lower())
        same_top("heads_%s_0_top" % st.lower(), "heads_%s_1_scrolled" % st.lower(), "MATERIALS", 70,
                 st + ": Material Manager title, menus and icons unchanged after scrolling")
        same_top("heads_%s_0_top" % st.lower(), "heads_%s_1_scrolled" % st.lower(), "OM_HEAD", 80,
                 st + ": Object Manager top unchanged")
        from blenda4d import matman, pin
        a, r = area("MATERIALS")
        with bpy.context.temp_override(window=win(), area=a, region=r):
            mats = matman.materials(bpy.context)
            cols, _cw = matman.grid_columns(bpy.context, 64)
            i = pin.first(r) * cols + 1                   # the first row drawn under the fixed top, second tile
            x0, y0, x1, y1 = matman.tile_rect(bpy.context, r, i)
        x, y = r.x + int((x0 + x1) / 2), r.y + int(y1 - 15)
        w = win()
        w.event_simulate("MOUSEMOVE", "NOTHING", x=x, y=y)
        w.event_simulate("LEFTMOUSE", "PRESS", x=x, y=y)
        w.event_simulate("LEFTMOUSE", "RELEASE", x=x, y=y)
        yield from wait(4)
        with bpy.context.temp_override(window=win(), area=a, region=r):
            got = matman.current(bpy.context)
        check(st + ": a click on a tile in the scrolled list picks that material", got == mats[i],
              (getattr(got, "name", None), mats[i].name))
        shot("heads_%s_2_clicked" % st.lower())
        wheel("MATERIALS", 200, up=True)
        wheel("ATTRIBUTES", 200, up=True)
        yield from wait(4)
    # the Attribute Manager: the Camera's longest page (six tabs: two rows of them), scrolled
    bpy.context.window_manager.b4d_am_subject = ""        # the picked material's page off: the object's page again
    cam = bpy.data.objects.get("Camera")
    for o in bpy.context.scene.objects:
        o.select_set(o == cam)
    bpy.context.view_layer.objects.active = cam
    for st in ("CLASSIC", "MODERN"):
        style(st)
        yield from wait(16)
        h0 = area("ATTRIBUTES")[0].height
        drag_am_top(h0 - 274)                             # about 274 pixels high: the longest pages scroll
        yield from wait(10)
        am, ar = area("ATTRIBUTES")
        print("HEADS AM height", h0, "->", am.height, flush=True)
        best = None
        for tab in ("OBJECT", "DETAILS", "PHYSICAL", "COMPOSITION", "COORD", "BASIC"):
            bpy.context.window_manager.b4d_am_tab = tab
            yield from wait(4)
            wheel("ATTRIBUTES", 40)
            yield from wait(4)
            got = -view_top(ar)
            wheel("ATTRIBUTES", 60, up=True)
            yield from wait(4)
            print("HEADS AM page", tab, "scrolls", got, flush=True)
            if best is None or got > best[1]:
                best = (tab, got)
        bpy.context.window_manager.b4d_am_tab = best[0]
        yield from wait(6)
        shot("heads_am_%s_0_top" % st.lower())
        wheel("ATTRIBUTES", 4)
        yield from wait(6)
        check(st + ": the Attribute Manager page scrolled (%s)" % best[0], view_top(ar) < -30, view_top(ar))
        shot("heads_am_%s_1_scrolled" % st.lower())
        same_top("heads_am_%s_0_top" % st.lower(), "heads_am_%s_1_scrolled" % st.lower(), "ATTRIBUTES", 118,
                 st + ": Attribute Manager title, menus, object and two rows of tabs unchanged after scrolling")
        wheel("ATTRIBUTES", 40)
        yield from wait(6)
        shot("heads_am_%s_2_bottom" % st.lower())
        same_top("heads_am_%s_0_top" % st.lower(), "heads_am_%s_2_bottom" % st.lower(), "ATTRIBUTES", 118,
                 st + ": Attribute Manager top unchanged scrolled to the end")
        wheel("ATTRIBUTES", 60, up=True)
        yield from wait(4)
    for o in bpy.context.scene.objects:
        o.select_set(o.name == "Cube")
    bpy.context.view_layer.objects.active = bpy.data.objects.get("Cube")
    bpy.context.window_manager.b4d_am_tab = "BASIC"
    # the Asset Browser on its Materials tab: 60 materials
    from blenda4d import assets
    with bpy.context.temp_override(window=win()):
        bpy.ops.blenda4d.toggle_column(name="ASSETS")
    yield from wait(20)
    bpy.context.window_manager.b4d_ab_tab = "MATERIALS"
    assets._st.update(home=False)
    for _ in range(100):                                  # the library is read in the background
        yield from wait(4)
        if len(assets.shown_assets(bpy.context)) >= 60:
            break
    check("the Asset Browser lists the library's materials", len(assets.shown_assets(bpy.context)) >= 60,
          len(assets.shown_assets(bpy.context)))
    for st in ("MODERN", "CLASSIC"):
        style(st)
        yield from wait(16)
        bpy.context.window_manager.b4d_ab_view = "GRID"
        yield from wait(4)
        shot("heads_ab_%s_0_top" % st.lower())
        wheel("ASSETS", 12)
        yield from wait(6)
        _a, ar = area("ASSETS")
        check(st + ": the asset list scrolled", view_top(ar) < -100, view_top(ar))
        shot("heads_ab_%s_1_scrolled" % st.lower())
        same_top("heads_ab_%s_0_top" % st.lower(), "heads_ab_%s_1_scrolled" % st.lower(), "ASSETS", 82,
                 st + ": Asset Browser menus, tabs and buttons unchanged after scrolling")
        bpy.context.window_manager.b4d_ab_view = "LIST"
        yield from wait(6)
        shot("heads_ab_%s_2_list" % st.lower())
        same_top("heads_ab_%s_0_top" % st.lower(), "heads_ab_%s_2_list" % st.lower(), "ASSETS", 82,
                 st + ": Asset Browser top unchanged in the list view, scrolled")
        wheel("ASSETS", 200, up=True)
        yield from wait(4)
    bpy.context.window_manager.b4d_ab_view = "GRID"
    # the Material Manager grouped as a tab of the Attribute Manager (Modern), scrolled there
    style("MODERN")
    yield from wait(16)
    from blenda4d import dock
    am, _r = area("ATTRIBUTES")
    dock.drop(win(), "MATERIALS", (am, "TAB"))
    yield from wait(30)
    check("the Material Manager is a tab of the Attribute Manager", area("MATERIALS")[0] is None)
    shot("heads_tab_0_top")
    wheel("ATTRIBUTES")
    yield from wait(6)
    _a, tr = area("ATTRIBUTES")
    check("tab: the material list scrolled", view_top(tr) < -100, view_top(tr))
    shot("heads_tab_1_scrolled")
    same_top("heads_tab_0_top", "heads_tab_1_scrolled", "ATTRIBUTES", 75,
             "tab: tab row, menus and icons unchanged after scrolling")
    same_top("heads_tab_0_top", "heads_tab_1_scrolled", "OM_HEAD", 80, "tab: Object Manager top unchanged")


_gen = []


def tick():
    if not _gen:
        _gen.append(run())
    try:
        next(_gen[0])
    except StopIteration:
        print("FIXED HEADS UI", "ALL OK" if not FAIL else "FAILED: %d %s" % (len(FAIL), FAIL), flush=True)
        bpy.ops.wm.quit_blender()
        return None
    except Exception:
        traceback.print_exc()
        print("FIXED HEADS UI FAILED: exception", flush=True)
        bpy.ops.wm.quit_blender()
        return None
    return 0.05


bpy.app.timers.register(tick, first_interval=4)
