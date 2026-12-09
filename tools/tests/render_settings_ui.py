# UI run of Render Settings in Blenda's layout: it opens in the viewport's place, New and Duplicate add settings, every
# page shows (the renderer's page on Cycles and EEVEE), screenshots of each; then Blenda off takes it away.
#   B4D_OUT=<scratch> BLENDER_USER_CONFIG=<scratch>/config Blender --factory-startup --enable-event-simulate --window-geometry 100 60 1700 1000 \
#       --python tools/tests/render_settings_ui.py
import os
import sys

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
OUT = os.environ.get("B4D_OUT", "/tmp")
import blenda4d  # noqa: E402

blenda4d.register()


def log(*a):
    print("B4D", *a, flush=True)


def shot(name, win=None):
    wm = bpy.context.window_manager
    w = win or wm.windows[0]
    if w.screen.is_temporary:                  # a floating window: Blender only allows the window itself as context
        with bpy.context.temp_override(window=w):
            bpy.ops.screen.screenshot(filepath=os.path.join(OUT, name + ".png"))
    else:
        with bpy.context.temp_override(window=w, screen=w.screen, area=w.screen.areas[0]):
            bpy.ops.screen.screenshot(filepath=os.path.join(OUT, name + ".png"))
    log("SHOT", name)


def open_from_tab():
    w = bpy.context.window_manager.windows[0]
    area = max((a for a in w.screen.areas if a.type == "VIEW_3D"), key=lambda a: a.width * a.height)
    reg = next(r for r in area.regions if r.type == "WINDOW")
    with bpy.context.temp_override(window=w, screen=w.screen, area=area, region=reg):
        log("OPEN", bpy.ops.blenda4d.render_settings())


def rs_area():
    from blenda4d import render_settings, roles
    w = bpy.context.window_manager.windows[0]
    return next(iter(roles.areas(w.screen, render_settings.ROLE)), None)


def check(ok, what):
    print("B4D RS", "ok" if ok else "FAIL", what, flush=True)
    if not ok:
        FAILS.append(what)


def off():
    blenda4d.switch.set_mode(False)


def after_off():
    log("AFTER OFF windows", len(bpy.context.window_manager.windows))
    check(rs_area() is None, "off: the Render Settings page is gone with Blenda's layout")


def page(key):
    from blenda4d import render_settings
    wm = bpy.context.window_manager
    render_settings.ensure_pages(wm)
    wm.b4d_rs_page = [p.key for p in wm.b4d_rs_pages].index(key)


def page_check(key):
    def go():
        from blenda4d import render_settings
        check(render_settings.current_page(bpy.context) == key,
              "page %s shown (%s)" % (key, render_settings.page_title(bpy.context.scene, key)))
    return go


def engine(e):
    bpy.context.scene.render.engine = e


def add_two():
    bpy.ops.blenda4d.rs_add()
    bpy.ops.blenda4d.rs_duplicate()
    bpy.context.scene.b4d_rsets[2].name = "Final 4K"


def setup_values():
    sc = bpy.context.scene
    add_two()
    sc.b4d_render.frame_range = "CURRENT"
    sc.b4d_render.annotations = "Client review cut, 720p"
    sc.b4d_render.v_preset = "HD720"


def redraw_main():
    for a in bpy.context.window_manager.windows[0].screen.areas:
        a.tag_redraw()


def opened():
    a = rs_area()
    check(a is not None, "Render Settings opens in the viewport's place (Blenda's layout)")
    sc = bpy.context.scene
    check([r.name for r in sc.b4d_rsets][-1] == "Final 4K" and len(sc.b4d_rsets) == 3, "New and Duplicate made two more settings")


def visit(name, key, *before):
    return list(before) + [lambda: page(key), redraw_main] + [lambda: None] * 3 + [page_check(key), lambda: shot(name)]


def finish():
    print("B4D RS", "ALL OK" if not FAILS else "FAILED %d %s" % (len(FAILS), FAILS), flush=True)
    open(os.path.join(OUT, "done.txt"), "w").write("ok")
    bpy.ops.wm.quit_blender()


FAILS = []
W = [lambda: None] * 3
PLAN = ([lambda: None] * 30 + [setup_values, open_from_tab] + [lambda: None] * 10 + [opened, redraw_main] + W +
        [lambda: shot("rs_page")] +
        visit("page_output", "OUTPUT", lambda: setattr(bpy.context.scene.b4d_render, "show_region", True)) +
        visit("page_save", "SAVE") + visit("page_multipass", "MULTIPASS") + visit("page_aa", "AA") +
        visit("page_options", "OPTIONS") + visit("page_override", "OVERRIDE") +
        visit("page_cycles", "ENGINE", lambda: engine("CYCLES")) +
        visit("page_eevee", "ENGINE", lambda: engine("BLENDER_EEVEE")) +
        [off] + [lambda: None] * 10 + [after_off, finish])
_i = [0]


def tick():
    if _i[0] >= len(PLAN):
        return None
    try:
        PLAN[_i[0]]()
    except Exception:
        import traceback
        traceback.print_exc()
    _i[0] += 1
    return 0.2


bpy.app.timers.register(tick, first_interval=1.0)
