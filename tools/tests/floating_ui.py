# UI run of floating managers (floating.py): Undock takes the Material Manager out of the layout into a window of its
# own, Dock puts it back, Close and closing its window close it, the Asset Browser floats from a tab too, each layout
# keeps its own floating managers, and a switch of style dresses the window again (Classic: its strip under it).
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --enable-event-simulate --window-geometry 100 60 1700 1000 \
#       --python tools/tests/floating_ui.py
# Prints "B4D FLOAT ok ..." per check and "B4D FLOAT FAIL ..." for every check that does not hold.
import os, runpy, bpy
os.environ["B4D_STEPS"] = "wait"
ns = runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "try_ui.py"))
PLAN, OUT = ns["PLAN"], ns["OUT"]


def main():
    from blenda4d import floating
    return floating.main_window()


def fwin(name):
    from blenda4d import floating
    return floating.window_of(name)


def shot(n, window=None):
    window = window or main()
    if window is None:
        print("B4D FLOAT FAIL no window for", n, flush=True)
        return
    for a in window.screen.areas:
        a.tag_redraw()
    with bpy.context.temp_override(window=window):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
        bpy.ops.screen.screenshot(filepath=os.path.join(OUT, n + ".png"))
    print("B4D SHOT", n, flush=True)


def check(n, ok):
    print("B4D FLOAT", "ok" if ok else "FAIL", n, flush=True)


def style(x):
    from blenda4d import style as st
    st.choose(x)


def areas(window, role):
    from blenda4d import roles
    return roles.areas(window.screen, role) if window else []


def op(opname, window, role, **kw):
    a = areas(window, role)[0]
    region = next(r for r in a.regions if r.type == "WINDOW")
    ov = {} if window.screen.is_temporary else {"screen": window.screen}
    with bpy.context.temp_override(window=window, area=a, region=region, **ov):
        if not getattr(bpy.ops.blenda4d, opname).poll():
            check(opname + " can be used here", False)
            return
        getattr(bpy.ops.blenda4d, opname)(**kw)


def poll(name, window, role):
    a = areas(window, role)[0]
    region = next(r for r in a.regions if r.type == "WINDOW")
    ov = {} if window.screen.is_temporary else {"screen": window.screen}
    with bpy.context.temp_override(window=window, area=a, region=region, **ov):
        return getattr(bpy.ops.blenda4d, name).poll()


def show(name):
    with bpy.context.temp_override(window=main(), screen=main().screen):
        bpy.ops.blenda4d.toggle_column(name=name)


def floats():
    from blenda4d import floating
    return floating.floating(main().workspace)


def intact():
    from blenda4d import build
    return build.intact(main().screen)


def go(name):
    def f():
        from blenda4d import build
        build.run_steps(build.switch_steps(main(), name))
    return f


def close_window(name):
    w = fwin(name)
    with bpy.context.temp_override(window=w):
        bpy.ops.wm.window_close()


W = [lambda: None] * 5
PLAN += [lambda: style("MODERN")] + W + [lambda: show("MATERIALS")] + W * 2
PLAN += [lambda: check("Modern: the Material Manager is in the layout", bool(areas(main(), "MATERIALS"))),
         lambda: check("the Object Manager cannot be undocked", not poll("panel_undock", main(), "OBJECTS")),
         lambda: check("the Material Manager can be undocked", poll("panel_undock", main(), "MATERIALS"))]
# Undock
PLAN += [lambda: op("panel_undock", main(), "MATERIALS")] + W * 3
PLAN += [lambda: check("Undock: out of the layout", not areas(main(), "MATERIALS")),
         lambda: check("Undock: the layout is whole", intact()),
         lambda: check("Undock: a window of its own", fwin("MATERIALS") is not None),
         lambda: check("Undock: kept as floating", floats() == ["MATERIALS"]),
         lambda: check("Modern: no strip area in the window", not areas(fwin("MATERIALS"), "MM_BAR")),
         lambda: check("the floating window offers Dock", poll("panel_dock", fwin("MATERIALS"), "MATERIALS")),
         lambda: check("the floating window offers no Undock", not poll("panel_undock", fwin("MATERIALS"), "MATERIALS")),
         lambda: shot("float_main_modern"), lambda: shot("float_mm_modern", fwin("MATERIALS"))]
# the style switched: the window dressed again
PLAN += [lambda: style("CLASSIC")] + W * 4
PLAN += [lambda: check("Classic: still floating", fwin("MATERIALS") is not None and not areas(main(), "MATERIALS")),
         lambda: check("Classic: its strip under it", bool(areas(fwin("MATERIALS"), "MM_BAR"))),
         lambda: print("B4D FLOAT note Classic window:", [(__import__("blenda4d.roles").roles.role(a), a.type, a.x, a.y, a.width,
                       a.height, [(r.type, r.width, r.height) for r in a.regions if r.width > 1]) for a in fwin("MATERIALS").screen.areas], flush=True),
         lambda: shot("float_mm_classic", fwin("MATERIALS")), lambda: shot("float_main_classic")]
PLAN += [lambda: style("MODERN")] + W * 4
PLAN += [lambda: check("Modern again: no strip area", fwin("MATERIALS") is not None and not areas(fwin("MATERIALS"), "MM_BAR"))]
# each layout keeps its own
PLAN += [go("Modeling")] + W * 4                         # never arranged: it keeps what is shown
PLAN += [lambda: check("a layout not yet arranged: still floating", fwin("MATERIALS") is not None and floats() == ["MATERIALS"])]
PLAN += [lambda: op("panel_dock", fwin("MATERIALS"), "MATERIALS")] + W * 3
PLAN += [lambda: check("docked in Modeling", bool(areas(main(), "MATERIALS")) and fwin("MATERIALS") is None)]
PLAN += [go("Layout")] + W * 4
PLAN += [lambda: check("back to Layout: it floats again", fwin("MATERIALS") is not None and floats() == ["MATERIALS"]),
         lambda: check("back to Layout: not in the layout", not areas(main(), "MATERIALS"))]
PLAN += [go("Modeling")] + W * 4
PLAN += [lambda: check("Modeling again: its window closed", fwin("MATERIALS") is None),
         lambda: check("Modeling again: nothing floats", floats() == []),
         lambda: print("B4D FLOAT note Modeling again: Material Manager docked:", bool(areas(main(), "MATERIALS")), flush=True)]
PLAN += [go("Layout")] + W * 4
PLAN += [lambda: check("Layout again: floating", fwin("MATERIALS") is not None and not areas(main(), "MATERIALS"))]
# Dock
PLAN += [lambda: op("panel_dock", fwin("MATERIALS"), "MATERIALS")] + W * 3
PLAN += [lambda: check("Dock: in the layout again", bool(areas(main(), "MATERIALS"))),
         lambda: check("Dock: its window closed", fwin("MATERIALS") is None),
         lambda: check("Dock: no longer floating", floats() == []),
         lambda: check("Dock: the layout is whole", intact()), lambda: shot("float_docked")]
# closing its window closes it
PLAN += [lambda: op("panel_undock", main(), "MATERIALS")] + W * 3 + [lambda: close_window("MATERIALS")] + W * 2
PLAN += [lambda: check("its window closed: the manager is closed", floats() == [] and fwin("MATERIALS") is None
                       and not areas(main(), "MATERIALS"))]
# the command bar's button: pressed while it floats, closes it
PLAN += [lambda: show("MATERIALS")] + W * 2 + [lambda: op("panel_undock", main(), "MATERIALS")] + W * 3
PLAN += [lambda: show("MATERIALS")] + W * 2
PLAN += [lambda: check("its button closes a floating manager", fwin("MATERIALS") is None and floats() == []
                       and not areas(main(), "MATERIALS"))]
# Close from its menu
PLAN += [lambda: show("ASSETS")] + W * 2 + [lambda: op("panel_undock", main(), "ASSETS")] + W * 3
PLAN += [lambda: check("the Asset Browser floats", fwin("ASSETS") is not None and not areas(main(), "ASSETS")),
         lambda: print("B4D FLOAT note AB window:", [(__import__("blenda4d.roles").roles.role(a), a.type, a.spaces.active.context,
                       a.width, a.height, [(r.type, r.width, r.height, r.alignment) for r in a.regions if r.width > 1])
                       for a in fwin("ASSETS").screen.areas], flush=True)] + W * 2 + [
         lambda: shot("float_ab_modern", fwin("ASSETS"))]
PLAN += [lambda: op("panel_close", fwin("ASSETS"), "ASSETS", name="ASSETS")] + W * 2
PLAN += [lambda: check("Close: its window closed", fwin("ASSETS") is None and floats() == [] and not areas(main(), "ASSETS")),
         lambda: check("the layout is whole at the end", intact())]
PLAN += [lambda: open(os.path.join(OUT, "float_done.txt"), "w").write("ok")]
PLAN += [lambda: None, lambda: bpy.ops.wm.quit_blender()]
