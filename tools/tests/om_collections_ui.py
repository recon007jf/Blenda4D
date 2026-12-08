# UI run of collections in the Object Manager (Joseph, Dec 8): collections Blenda 4D makes for itself never get a row;
# the person's own do, until View > Show Collections is switched off from the Object Manager's own menu.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> \
#     Blender --factory-startup --enable-event-simulate --window-geometry 100 60 1700 1000 --python tools/tests/om_collections_ui.py
import os
import sys
import traceback

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import addon_utils  # noqa: E402

addon_utils.enable("blenda4d", default_set=True)   # as an add-on, so its preferences exist
from blenda4d import managers as M, roles, settings, switch  # noqa: E402

OUT = os.environ.get("B4D_OUT", "/tmp")
steps, fails = [], []


def win():
    return bpy.context.window_manager.windows[0]


def om_area():
    return next(a for a in win().screen.areas if a.type == "PROPERTIES" and roles.role(a) == "OBJECTS")


def om_ctx():
    a = om_area()
    return dict(window=win(), area=a, region=next(x for x in a.regions if x.type == "WINDOW"))


def rows():
    with bpy.context.temp_override(**om_ctx()):
        return [(M.om_name(o), d) for o, d in M.visible_rows(bpy.context)]


def names():
    return [n for n, _d in rows()]


def check(label, fn):
    def go():
        ok, info = fn()
        if not ok:
            fails.append(label)
        print("OMCOLL", "ok  " if ok else "FAIL", label, info, flush=True)
    return go


def shot(name):
    def go():
        with bpy.context.temp_override(window=win()):
            bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
            bpy.ops.screen.screenshot(filepath=os.path.join(OUT, name + ".png"))
    return go


def setup():
    switch.set_mode(True)
    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)
    mine = bpy.data.collections.new("Props")                  # the person's own
    sc.collection.children.link(mine)
    own = bpy.data.collections.new("Engine Body")             # one Blenda makes for itself
    own["b4d_auto"] = True
    sc.collection.children.link(own)
    for n, c in (("Chair", mine), ("Table", mine), ("Casing", own), ("Lamp", sc.collection)):
        o = bpy.data.objects.new(n, bpy.data.meshes.new(n))
        c.objects.link(o)
    bpy.ops.ed.undo_push(message="setup")
    for a in win().screen.areas:
        a.tag_redraw()


def open_view_menu():
    with bpy.context.temp_override(**om_ctx()):
        bpy.ops.wm.call_menu(name="BLENDA4D_MT_om_view")


def key(n):
    def go():
        x, y = win().width // 2, win().height // 2
        if n == "MOUSEMOVE":
            win().event_simulate(n, "NOTHING", x=x, y=y)
            return
        win().event_simulate(n, "PRESS", x=x, y=y)
        win().event_simulate(n, "RELEASE", x=x, y=y)
    return go


def click_center():
    x, y = win().width // 2, win().height // 2
    win().event_simulate("LEFTMOUSE", "PRESS", x=x, y=y)
    win().event_simulate("LEFTMOUSE", "RELEASE", x=x, y=y)


def has_row(name, depth=None):
    return any(n == name and (depth is None or d == depth) for n, d in rows())


steps += [
    setup,
    lambda: None,
    shot("om_coll_1_on"),
    check("the person's collection has a row", lambda: (has_row("Props", 0), rows())),
    check("its objects sit under it", lambda: (has_row("Chair", 1) and has_row("Table", 1), rows())),
    check("Blenda's own collection has no row", lambda: (not has_row("Engine Body"), rows())),
    check("an object in Blenda's own collection is listed at the top", lambda: (has_row("Casing", 0), rows())),
    open_view_menu,
    shot("om_coll_2_menu"),
    key("UP_ARROW"),
    shot("om_coll_3_menu_pick"),
    key("RET"),
    lambda: None,
    check("the View menu switch turned Show Collections off", lambda: (not settings.get().om_collections, settings.get().om_collections)),
    check("no collection rows now", lambda: (not has_row("Props"), rows())),
    check("every object is listed at the top", lambda: (all(has_row(n, 0) for n in ("Chair", "Table", "Casing", "Lamp")), rows())),
    check("the collections themselves are untouched (Blender side)", lambda: ({"Props", "Engine Body"} <= set(bpy.data.collections.keys())
                                                                            and len(bpy.data.collections["Props"].objects) == 2, list(bpy.data.collections.keys()))),
    shot("om_coll_4_off"),
    key("MOUSEMOVE"),
    open_view_menu,                                       # Blender opens it with the last item used under the pointer
    shot("om_coll_4b_menu_again"),
    click_center,
    lambda: None,
    check("switching it back on brings the row back", lambda: (settings.get().om_collections and has_row("Props", 0) and has_row("Chair", 1),
                                                                (settings.get().om_collections, rows()))),
    check("and still none for Blenda's own", lambda: (not has_row("Engine Body"), rows())),
    shot("om_coll_5_on_again"),
]


def tick():
    if not steps:
        print("OM COLLECTIONS UI", "ALL OK" if not fails else "FAILED: %d %s" % (len(fails), fails), flush=True)
        bpy.ops.wm.quit_blender(); return None
    try:
        steps.pop(0)()
    except Exception:
        traceback.print_exc(); fails.append("exception"); steps[:] = []
    return 0.8


bpy.app.timers.register(tick, first_interval=4)
