# UI run of Modern's size strips (footers.py): the Object Manager, Material Manager and Asset Browser keep their size
# slider in their own bottom header. Dragging the slider sets the size, dragging the edge between the Object and Attribute
# Managers moves the strip with the Object Manager at the same height, and Classic gets its strips back as areas.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --enable-event-simulate --window-geometry 100 60 1700 1000 \
#       --python tools/tests/footers_ui.py
# Prints "B4D FOOT ok ..." per check and "B4D FOOT FAIL ..." for every check that does not hold.
import os
import runpy

import bpy

os.environ["B4D_STEPS"] = "wait"
HERE = os.path.dirname(os.path.abspath(__file__))
ns = runpy.run_path(os.path.join(HERE, "..", "try_ui.py"))
PLAN, _shot, select, toggle, OUT = ns["PLAN"], ns["shot"], ns["select"], ns["toggle"], ns["OUT"]
_k = {}


def win():
    return bpy.context.window_manager.windows[0]


def shot(name):
    with bpy.context.temp_override(window=win()):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
    _shot(name)


def check(name, ok):
    print("B4D FOOT", "ok" if ok else "FAIL", name, flush=True)


def area(role):
    from blenda4d import roles
    return next(iter(roles.areas(win().screen, role)), None)


def header(role):
    a = area(role)
    return None if a is None else next((r for r in a.regions if r.type == "HEADER"), None)


def intact():
    from blenda4d import build
    return build.intact(win().screen)


def style(which):
    from blenda4d import style as st
    st.choose(which)


def footed(main, bar):
    def go():
        a, h = area(main), header(main)
        check(f"Modern: no {bar} area", area(bar) is None)
        check(f"Modern: {main} shows its header", a is not None and a.spaces.active.show_region_header)
        check(f"Modern: {main}'s header is at its bottom", h is not None and h.height > 10 and abs(h.y - a.y) <= 2)
    return go


def slide(main, prop, at0, at1):
    """Press on the slider at share at0 of its track and drag to at1."""
    def go():
        from blenda4d import footers
        h = header(main)
        x0, x1, cy = footers._track(h)
        w = win()
        y = h.y + int(cy)
        xa, xb = h.x + int(x0 + (x1 - x0) * at0), h.x + int(x0 + (x1 - x0) * at1)
        _k["before"] = getattr(bpy.context.window_manager, prop)
        w.event_simulate("MOUSEMOVE", "NOTHING", x=xa, y=y)
        w.event_simulate("LEFTMOUSE", "PRESS", x=xa, y=y)
        for i in range(1, 7):
            w.event_simulate("MOUSEMOVE", "NOTHING", x=xa + (xb - xa) * i // 6, y=y)
        w.event_simulate("LEFTMOUSE", "RELEASE", x=xb, y=y)
    return go


def slid(main, prop, want_share):
    def go():
        wm = bpy.context.window_manager
        p = wm.bl_rna.properties[prop]
        share = (getattr(wm, prop) - p.hard_min) / (p.hard_max - p.hard_min)
        check(f"{main}: the slider sets {prop} ({share:.2f}, want {want_share:.2f})", abs(share - want_share) < 0.06)
    return go


def drag_edge(by):
    """Drag the edge between the Object and Attribute Managers by `by` pixels (up when positive)."""
    def go():
        o, a = area("OBJECTS"), area("ATTRIBUTES")
        _k["edge"] = (o.height, header("OBJECTS").height)
        x, y = o.x + o.width // 2, (o.y + a.y + a.height) // 2
        w = win()
        w.event_simulate("MOUSEMOVE", "NOTHING", x=x, y=y)
        w.event_simulate("LEFTMOUSE", "PRESS", x=x, y=y)
        for i in range(1, 9):
            w.event_simulate("MOUSEMOVE", "NOTHING", x=x, y=y + by * i // 8)
        w.event_simulate("LEFTMOUSE", "RELEASE", x=x, y=y + by)
    return go


def edge_moved(by):
    def go():
        o, h = area("OBJECTS"), header("OBJECTS")
        h0, strip0 = _k["edge"]
        check(f"edge dragged {by:+d}: the Object Manager changed height", abs((o.height - h0) + by) < 12)
        check(f"edge dragged {by:+d}: its size strip kept its height", h.height == strip0)
        check(f"edge dragged {by:+d}: the strip is still at its bottom", abs(h.y - o.y) <= 2)
    return go


W = [lambda: None] * 8
PLAN += [lambda: style("MODERN")] + W * 2 + [lambda: select("Cube")] + W
PLAN += [footed("OBJECTS", "OM_BAR"), lambda: check("Modern: the layout is whole", intact()), lambda: shot("foot_om")]
PLAN += [slide("OBJECTS", "b4d_om_zoom", 0.1, 0.75)] + W[:3] + [slid("OBJECTS", "b4d_om_zoom", 0.75)]
PLAN += [slide("OBJECTS", "b4d_om_zoom", 0.75, 0.0)] + W[:3] + [slid("OBJECTS", "b4d_om_zoom", 0.0)]
PLAN += [drag_edge(-150)] + W[:4] + [edge_moved(-150), lambda: shot("foot_edge_down")]
PLAN += [drag_edge(260)] + W[:4] + [edge_moved(260), lambda: shot("foot_edge_up")]
PLAN += [lambda: toggle("MATERIALS")] + W * 2 + [footed("MATERIALS", "MM_BAR"), lambda: check("Materials: whole", intact())]
PLAN += [slide("MATERIALS", "b4d_mm_px", 0.2, 0.6)] + W[:3] + [slid("MATERIALS", "b4d_mm_px", 0.6), lambda: shot("foot_mm")]
PLAN += [lambda: toggle("ASSETS")] + W * 4 + [footed("ASSETS", "AB_BAR"), lambda: check("Assets: whole", intact()),
                                              lambda: shot("foot_ab")]
PLAN += [lambda: style("CLASSIC")] + W * 3 + [
    lambda: check("Classic: the strips are areas again", all(area(b) is not None for b in ("OM_BAR", "MM_BAR", "AB_BAR"))),
    lambda: check("Classic: no manager header", not any(area(m).spaces.active.show_region_header for m in ("OBJECTS", "MATERIALS", "ASSETS"))),
    lambda: check("Classic: the layout is whole", intact()), lambda: shot("foot_classic")]
PLAN += [lambda: style("MODERN")] + W * 3 + [footed("OBJECTS", "OM_BAR"), footed("MATERIALS", "MM_BAR"), footed("ASSETS", "AB_BAR"),
                                             lambda: check("Modern again: whole", intact())]
PLAN += [lambda: open(os.path.join(OUT, "foot_done.txt"), "w").write("ok"), lambda: bpy.ops.wm.quit_blender()]
