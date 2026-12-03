# UI run of timeline_keys.py in a real window: the sample scene from tools/try_ui.py, keys on the cube's Position X
# (10, 30) and Y (20), the Animation layout. The test right-clicks down the Coord. page (in each column) until Blender's button menu
# hands the Keys section Position X (the page shows Y-up values, so this checks the swap back to Blender's axes), then
# runs that section's items with the settings the menu wrote into them: Next Key (frame 1 -> 10), Show Track
# (screenshot), Delete All Keys (X's track goes, Y's stays). Pop-up menus never show in a screenshot, and simulated
# arrow keys do not move through them, so the items are run, not clicked.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --window-geometry 100 60 1700 1000 \
#       --python tools/tests/timeline_keys_ui.py
import os
import runpy

import bpy

os.environ["B4D_STEPS"] = "wait"
HERE = os.path.dirname(os.path.abspath(__file__))
ns = runpy.run_path(os.path.join(HERE, "..", "try_ui.py"))
PLAN, _shot, select = ns["PLAN"], ns["shot"], ns["select"]


def shot(name):
    with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)   # else the shot shows the frame before
    _shot(name)
done = PLAN.pop()                                   # the "done" marker goes last again below
seen = []                                           # what the Keys section was handed by each right-click
seen_all = []
st = {"hit": None, "y": None}
fails = []


def check(ok, msg):
    (fails.append(msg), print("FAIL", msg, flush=True)) if not ok else print("ok  ", msg, flush=True)


def win():
    return bpy.context.window_manager.windows[0]


def ctx():
    return bpy.context.temp_override(window=win(), screen=win().screen)


def keys():
    from blenda4d import timeline_keys as K
    real = K.target

    def spy(context):
        found = real(context)
        seen.append(found and (found[0].name, found[1], found[2]))
        seen_all.append(seen[-1])
        if found and (found[0].name, found[1], found[2]) == ("Cube", "location", 0):
            st["found"] = found
        return found
    K.target = spy
    ob = bpy.data.objects["Cube"]
    for index, frames in ((0, (10, 30)), (1, (20,))):
        for f in frames:
            ob.keyframe_insert("location", index=index, frame=f)
    bpy.context.scene.frame_set(1)
    select("Cube")


def layout():
    with ctx():
        bpy.ops.blenda4d.layout_use(name="Animation")


def coord():
    select("Cube")
    bpy.context.window_manager.b4d_right_tab = "ATTRIBUTES"
    bpy.context.window_manager.b4d_am_subject = ""
    bpy.context.window_manager.b4d_am_tab = "COORD"


def am_region():
    from blenda4d import roles
    a = roles.areas(win().screen, "ATTRIBUTES")[0]
    return next(r for r in a.regions if r.type == "WINDOW")


_at = [0, 0]


def ev(t, v, x=None, y=None):
    """A simulated event; keys come where the mouse last was (Blender puts them at 0, 0 otherwise)."""
    if x is not None:
        _at[:] = [x, y]
    win().event_simulate(t, v, x=_at[0], y=_at[1])


COLUMNS = (0.62, 0.24)        # where a value sits: one column, or P on the left with R and S beside it


def probe(i, fx):
    """Right-click row i of the page (from the top), at fx of its width; the next step closes the menu."""
    def run():
        if st["hit"] is not None and ("Cube", "location", 2) in seen_all:
            return
        r = am_region()
        x, y = r.x + int(r.width * fx), r.y + r.height - 60 - i * 10
        seen.clear()
        ev("MOUSEMOVE", "NOTHING", x, y)
        ev("RIGHTMOUSE", "PRESS", x, y)
        ev("RIGHTMOUSE", "RELEASE", x, y)
        st["try"], st["open"] = (x, y), True
    return run


def close():
    if not st.get("open"):
        return
    st["open"] = False
    if st["hit"] is None and ("Cube", "location", 0) in seen:
        st["hit"] = st["try"]
        print("B4D FOUND Position X at", st["hit"], flush=True)
    ev("ESC", "PRESS")
    ev("ESC", "RELEASE")


def run(label):
    """Run the Keys section's item with this label, as the menu built it for the value that was right-clicked."""
    def go():
        from blenda4d import timeline_keys as K
        items = {lab: (idname, settings) for idname, lab, _icon, settings in K.menu_items(st["found"])}
        idname, settings = items[label]
        group, name = idname.split(".")
        with ctx():
            r = getattr(getattr(bpy.ops, group), name)("EXEC_DEFAULT", **settings)
        print("B4D RAN", label, settings, r, flush=True)
    return go


def x_frames():
    ob = bpy.data.objects["Cube"]
    from blenda4d import anim as A
    return [round(k.co.x) for fc in A.curves_of(ob) if fc.data_path == "location" and fc.array_index == 0
            for k in fc.keyframe_points]


def after_next():
    check(st["hit"] is not None, "right-clicking the Coord. page's P . X hands the Keys section Blender's Position X")
    check(("Cube", "location", 2) in seen_all, "and P . Y (Y up) hands it Blender's Position Z")
    check(bpy.context.scene.frame_current == 10, f"Next Key from the menu: frame 1 -> {bpy.context.scene.frame_current}")


def after_track():
    from blenda4d import timeline_edit as E
    wm = bpy.context.window_manager
    check(wm.b4d_am_subject == "TRACK:" and any(k.endswith("location:0") for k in E._picked),
          f"Show Track from the menu picks Position X and opens its page ({wm.b4d_am_subject}, {sorted(E._picked)})")


def after_delete():
    check(x_frames() == [], f"Delete All Keys from the menu leaves Position X with no keys ({x_frames()})")
    check(bpy.data.objects["Cube"].animation_data.action is not None, "Position Y's keys stay")
    print("TIMELINE KEYS UI RESULT", "PASS" if not fails else f"FAIL {len(fails)}: {fails}", flush=True)


PLAN += [keys, layout] + [lambda: None] * 8 + [coord, lambda: None, lambda: shot("tk_coord")]
for fx in COLUMNS:
    for i in range(40):
        PLAN += [probe(i, fx), close]
PLAN += [lambda: None]
PLAN += [lambda: None, run("Next Key"), lambda: None, after_next]
PLAN += [run("Show Track"), lambda: None, lambda: None, after_track, lambda: shot("tk_track")]
PLAN += [run("Delete All Keys"), lambda: None, after_delete, coord, lambda: None, lambda: shot("tk_deleted")]
PLAN += [done, lambda: bpy.ops.wm.quit_blender()]
