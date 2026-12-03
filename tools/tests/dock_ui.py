# UI run of docking by the grip (dock.py), Modern: drag the Material Manager by its grip to the viewport's left edge and
# it docks there; the Asset Browser to the right edge; a click on the grip still opens its menu; Esc cancels a drag; the
# columns stay where they were docked when the window changes size and when Blenda lays the layout out again; and both
# go back home the same way.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --enable-event-simulate --window-geometry 100 60 1700 1000 \
#       --python tools/tests/dock_ui.py
# Prints "B4D DOCK ok ..." per check and "B4D DOCK FAIL ..." for every check that does not hold.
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
    print("B4D DOCK", "ok" if ok else "FAIL", name, flush=True)


def area(role):
    from blenda4d import roles
    return next(iter(roles.areas(win().screen, role)), None)


def view():
    from blenda4d import dock
    return dock._view(win())


def intact():
    from blenda4d import build
    return build.intact(win().screen)


def style(which):
    from blenda4d import style as st
    st.choose(which)


def grip_xy(role):
    from blenda4d import build, grip
    a = area(role)
    r = next(r for r in a.regions if r.type == "WINDOW")
    inset = grip._drawn.get(r.as_pointer(), 0)             # the Asset Browser's grip is right of the tools column
    return int(r.x + inset) + build.px(14), a.y + a.height - build.px(14)     # the grip: the top row's first button


def press_grip(role):
    def go():
        x, y = grip_xy(role)
        _k["at"] = (x, y)
        w = win()
        w.event_simulate("MOUSEMOVE", "NOTHING", x=x, y=y)
        w.event_simulate("LEFTMOUSE", "PRESS", x=x, y=y)
    return go


def drag_to(side):
    """Move the pressed pointer to just inside the viewport's left or right edge, in steps."""
    def go():
        v = view()
        x1 = v.x + 30 if side == "LEFT" else v.x + v.width - 30 if side == "RIGHT" else v.x + v.width // 2
        y1 = v.y + 30 if side == "BOTTOM" else v.y + v.height // 2
        x0, y0 = _k["at"]
        w = win()
        for i in range(1, 11):
            w.event_simulate("MOUSEMOVE", "NOTHING", x=x0 + (x1 - x0) * i // 10, y=y0 + (y1 - y0) * i // 10)
        _k["end"] = (x1, y1)
    return go


def release():
    x, y = _k["end"] if "end" in _k else _k["at"]
    win().event_simulate("LEFTMOUSE", "RELEASE", x=x, y=y)
    _k.pop("end", None)


def esc():
    w = win()
    w.event_simulate("ESC", "PRESS")
    w.event_simulate("ESC", "RELEASE")


def band(side):
    def go():
        from blenda4d import dock
        check(f"while dragging, the band shows on the viewport's {side.lower()} edge", dock._drag.get("side") == side)
    return go


def docked(role, side):
    def go():
        from blenda4d import dock
        a, v = area(role), view()
        if side == "BOTTOM":                               # under the viewport, over the Timeline
            t = area("TIMELINE")
            on = a is not None and v is not None and a.y + a.height <= v.y + 4 and (t is None or a.y >= t.y + t.height - 4)
        else:
            on = a is not None and v is not None and ((a.x + a.width <= v.x + 4) if side == "LEFT" else (a.x >= v.x + v.width - 4))
        check(f"{role} is docked {side.lower()} of the viewport", on)
        check(f"{role}: the side is kept on the workspace", dock.side(win(), role) == side)
        check(f"{role} {side.lower()}: the layout is whole", intact())
        check(f"{role} {side.lower()}: one {role} only", len(__import__("blenda4d").roles.areas(win().screen, role)) == 1)
    return go


def keeps_height(role):
    """A smaller window: the manager docked at the bottom keeps its height."""
    def go():
        from blenda4d import keepsize
        w = win()
        widths = keepsize._widths(w)
        c = keepsize.Corners(w)
        if not c.ok:
            check("corners readable", False)
            return
        before = c.size(area(role))[1]
        c.scale_to(-200, -250)
        keepsize._solve(w, c, widths)
        after = c.size(area(role))[1]
        check(f"{role}: a smaller window keeps its height ({before} -> {after})", abs(after - before) <= 2)
    return go


def side_by_side():
    ab, mm = area("ASSETS"), area("MATERIALS")
    check("both at the bottom: side by side, the Asset Browser on the left", ab is not None and mm is not None
          and abs(ab.y - mm.y) <= 4 and ab.x + ab.width <= mm.x + 4)


def keeps_width(role):
    """A smaller window: the docked column keeps its width (keepsize, its inner edge moved)."""
    def go():
        from blenda4d import keepsize
        w = win()
        widths = keepsize._widths(w)
        c = keepsize.Corners(w)
        if not c.ok:
            check("corners readable", False)
            return
        before = c.size(area(role))[0]
        c.scale_to(-300, -100)
        keepsize._solve(w, c, widths)
        after = c.size(area(role))[0]
        check(f"{role}: a smaller window keeps its width ({before} -> {after})", abs(after - before) <= 2)
    return go


def renew():
    from blenda4d import build
    build.run_steps(build.renew_steps(win()))


def menu_watch():
    from blenda4d import grip
    cls = grip.BLENDA4D_MT_grip
    if "draw0" not in _k:
        _k["draw0"] = cls.draw

        def draw(self, context):
            _k["menu"] = True
            return _k["draw0"](self, context)
        cls.draw = draw
    _k["menu"] = False


def tools_in_view():
    from blenda4d import toolcol
    cols = toolcol.columns(win())
    check("the tools column is in the viewport (the Asset Browser is on the right)",
          bool(cols) and all(a.type == "VIEW_3D" for a, *_r in cols))


W = [lambda: None] * 8
PLAN += [lambda: style("MODERN")] + W * 2 + [lambda: select("Cube")] + W
PLAN += [lambda: toggle("MATERIALS")] + W * 3 + [docked("MATERIALS", "RIGHT"), lambda: shot("dock_start")]
if os.environ.get("B4D_DOCK") != "bottom":
    # a click is still the menu
    PLAN += [menu_watch, press_grip("MATERIALS"), release] + W[:3] + [lambda: check("a click on the grip opens its menu", _k["menu"]), esc] + W[:2]
    # Esc while dragging: nothing moves
    PLAN += [press_grip("MATERIALS"), drag_to("LEFT")] + W[:2] + [band("LEFT"), esc] + W[:2] + [release] + W * 2
    PLAN += [lambda: check("Esc: the Material Manager stays on the right", area("MATERIALS").x > view().x)]
    # drag the Material Manager to the left
    PLAN += [press_grip("MATERIALS"), drag_to("LEFT")] + W[:2] + [band("LEFT"), lambda: shot("dock_band")]
    PLAN += [release] + W * 4 + [docked("MATERIALS", "LEFT"), lambda: shot("dock_mm_left"), keeps_width("MATERIALS")]
    # the Asset Browser to the right
    PLAN += [lambda: toggle("ASSETS")] + W * 4 + [docked("ASSETS", "LEFT")]
    PLAN += [press_grip("ASSETS"), drag_to("RIGHT")] + W[:2] + [band("RIGHT"), release] + W * 4
    PLAN += [docked("ASSETS", "RIGHT"), tools_in_view, lambda: shot("dock_ab_right"), keeps_width("ASSETS")]
    # laid out again (as on opening the file): both stay where they were docked
    PLAN += [renew] + W * 4 + [docked("MATERIALS", "LEFT"), docked("ASSETS", "RIGHT"), lambda: shot("dock_renewed")]
    # and home again
    PLAN += [press_grip("MATERIALS"), drag_to("RIGHT")] + W[:2] + [release] + W * 4 + [docked("MATERIALS", "RIGHT")]
    PLAN += [press_grip("ASSETS"), drag_to("LEFT")] + W[:2] + [release] + W * 4 + [docked("ASSETS", "LEFT")]
    PLAN += [lambda: check("home: nothing left on the workspace", not dict(win().workspace.get("b4d_side", {}))),
             lambda: check("home: the create column is its own area again", area("CREATE") is not None), lambda: shot("dock_home")]
    PLAN += [lambda: open(os.path.join(OUT, "dock_done.txt"), "w").write("ok"), lambda: bpy.ops.wm.quit_blender()]
else:                                                      # B4D_DOCK=bottom: docked at the bottom, above the Timeline
    PLAN += [press_grip("MATERIALS"), drag_to("BOTTOM")] + W[:2] + [band("BOTTOM"), lambda: shot("dock_bottom_band")]
    PLAN += [release] + W * 4 + [docked("MATERIALS", "BOTTOM"), lambda: shot("dock_mm_bottom"), keeps_height("MATERIALS")]
    PLAN += [lambda: toggle("ASSETS")] + W * 4 + [press_grip("ASSETS"), drag_to("BOTTOM")] + W[:2] + [release] + W * 4
    PLAN += [docked("ASSETS", "BOTTOM"), side_by_side, lambda: shot("dock_both_bottom")]
    PLAN += [renew] + W * 4 + [docked("MATERIALS", "BOTTOM"), docked("ASSETS", "BOTTOM"), side_by_side, lambda: shot("dock_bottom_renewed")]
    PLAN += [press_grip("MATERIALS"), drag_to("RIGHT")] + W[:2] + [release] + W * 4 + [docked("MATERIALS", "RIGHT")]
    PLAN += [press_grip("ASSETS"), drag_to("LEFT")] + W[:2] + [release] + W * 4 + [docked("ASSETS", "LEFT"), lambda: shot("dock_bottom_home")]
    PLAN += [lambda: open(os.path.join(OUT, "dock_done.txt"), "w").write("ok"), lambda: bpy.ops.wm.quit_blender()]
