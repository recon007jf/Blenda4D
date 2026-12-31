# UI check of the search box, driven by a timer in a real window: the box opens with
# the operator itself (INVOKE_DEFAULT), typing reaches it, an Add row runs and undo
# takes the added object back, a command row goes through invoke() rather than
# execute(), and frames are shot for the style under test. Pop-ups never appear in
# the shots; the box is drawn by the add-on's own handler, so it does.
#   BLENDER_USER_CONFIG=<scratch> B4D_STYLE=CLASSIC B4D_OUT=<folder> \
#     Blender --factory-startup --enable-event-simulate --window-geometry 100 60 1700 1000 --python tools/tests/search_ui.py
import os
import sys
import traceback

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
OUT = os.environ.get("B4D_OUT", os.getcwd())
import blenda4d  # noqa: E402
from blenda4d import search, style  # noqa: E402

STYLE = os.environ.get("B4D_STYLE", "CLASSIC").upper()
FAIL = []
STATE = {}


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        FAIL.append(what)


def win():
    return bpy.context.window_manager.windows[0]


def view_area():
    areas = [a for a in win().screen.areas if a.type == "VIEW_3D"]
    return max(areas, key=lambda a: a.width * a.height) if areas else None


def center():
    a = view_area()
    return (a.x + a.width // 2, a.y + a.height // 2) if a else (400, 300)


def shot(name):
    # AGENTS.md: a redraw first or the shot shows the frame before the last change
    bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
    path = os.path.join(OUT, "search_%s_%s.png" % (STYLE.lower(), name))
    with bpy.context.temp_override(window=win(), screen=win().screen):
        bpy.ops.screen.screenshot(filepath=path)
    print("shot", path, flush=True)


def key(t, **mods):
    x, y = center()
    w = win()
    w.event_simulate(t, "PRESS", x=x, y=y, **mods)
    w.event_simulate(t, "RELEASE", x=x, y=y, **mods)


def type_text(text):
    x, y = center()
    w = win()
    for ch in text:
        # unicode is only valid on PRESS; a RELEASE carrying it is rejected
        w.event_simulate("A", "PRESS", unicode=ch, x=x, y=y)


def open_box():
    w = win()
    a = view_area()
    region = next((r for r in a.regions if r.type == "WINDOW"), None)
    with bpy.context.temp_override(window=w, screen=w.screen, area=a, region=region):
        return bpy.ops.blenda4d.search("INVOKE_DEFAULT")


class BLENDA4D_OT_searchprobe(bpy.types.Operator):
    """Test-only command: proves the box invokes a command instead of executing it."""

    bl_idname = "blenda4d.searchprobe"
    bl_label = "Search Probe Row"
    called = ""

    def invoke(self, context, event):
        BLENDA4D_OT_searchprobe.called = "INVOKE"
        return {"FINISHED"}

    def execute(self, context):
        BLENDA4D_OT_searchprobe.called = "EXEC"
        return {"FINISHED"}


def s_ready():
    # Blenda mode (and with it the search operator) comes up from the add-on's own
    # start timer; wait for it rather than race it
    if STATE.get("ready", 0) >= 40:
        check(False, "the search operator registers with the add-on")
        return None
    STATE["ready"] = STATE.get("ready", 0) + 1
    if not search.BLENDA4D_OT_search.is_registered:
        return "again"
    check(True, "the search operator registers with the add-on")
    return None


def s_style():
    if STYLE == "MODERN":
        style.choose("MODERN")
    return None


def s_splash():
    # the startup splash covers the middle of the viewport; dismiss it best-effort
    if STATE.get("splash"):
        return None
    STATE["splash"] = True
    try:
        key("ESC")
    except Exception:
        pass
    return "again"


def s_open():
    STATE["before"] = len(bpy.context.scene.objects)
    ret = open_box()
    check(ret == {"RUNNING_MODAL"}, "the box opens on INVOKE_DEFAULT")
    check("uid" in search._LIVE, "invoke built the live state")
    return None


def s_shot_open():
    shot("open")
    return None


def s_type_cube():
    # queued key events are processed after this tick returns; wait for the box
    # to settle before reading results, or the selection points into a stale list
    if not STATE.get("typed_done"):
        STATE["typed_done"] = True
        type_text("cube")
    if search._LIVE.get("text") == "cube" or STATE.get("typed_tries", 0) >= 20:
        check(search._LIVE.get("text") == "cube", "typing reaches the box")
        rows = search._LIVE.get("results", [])
        hits = [i for i, r in enumerate(rows)
                if r[0] == search.ADD and "cube" in r[1].lower()]
        check(bool(hits), "the Add menu's cube row is in the results")
        STATE["add_idx"] = hits[0] if hits else -1
        return None
    STATE["typed_tries"] = STATE.get("typed_tries", 0) + 1
    return "again"


def s_shot_typed():
    shot("typed")
    return None


def s_run_add():
    # stand in for arrow navigation; the real Enter event runs the row
    search._LIVE["sel"] = STATE["add_idx"]
    key("RET")
    return None


def s_check_added():
    n = len(bpy.context.scene.objects)
    if n == STATE["before"] + 1 or STATE.get("added_tries", 0) >= 8:
        STATE["added_ok"] = n == STATE["before"] + 1
        check(STATE["added_ok"], "the Add row added an object (%d)" % n)
        check(not search._LIVE, "the box closed after the run")
        shot("after_run")
        return None
    STATE["added_tries"] = STATE.get("added_tries", 0) + 1
    return "again"


def _undo_ctx():
    w = win()
    a = view_area()
    region = next((r for r in a.regions if r.type == "WINDOW"), None)
    return bpy.context.temp_override(window=w, screen=w.screen, area=a, region=region)


def s_undo():
    # The run pushes an undo step before and after itself, so one Ctrl+Z takes
    # back just this run: the cube the box added, nothing else.
    with _undo_ctx():
        poll = bpy.ops.ed.undo.poll()
        undo_ok = True
        try:
            bpy.ops.ed.undo()
        except RuntimeError as ex:
            undo_ok = False
            print("UNDO RAISED:", ex)
    n = len(bpy.context.scene.objects)
    check(poll, "an undo step exists after the run, so Ctrl+Z reverts it")
    check(undo_ok, "undo() runs without error")
    check(n == STATE["before"], "one undo removes only the added cube (%d)" % n)
    return None


def s_redo():
    # Redo brings the added cube straight back, with no other change.
    with _undo_ctx():
        try:
            bpy.ops.ed.redo()
        except RuntimeError as ex:
            check(False, "redo() raised: %s" % ex)
            return None
    check(len(bpy.context.scene.objects) == STATE["before"] + 1,
          "redo restores the added cube (%d)" % len(bpy.context.scene.objects))
    return None


def s_probe():
    # the reviewer's fix end to end in a real window: a command row goes through invoke()
    if not STATE.get("probe_typed"):
        STATE["probe_typed"] = True
        BLENDA4D_OT_searchprobe.called = ""
        open_box()
        type_text("probe")
    if search._LIVE.get("text") == "probe" or STATE.get("probe_tries", 0) >= 20:
        check(search._LIVE.get("text") == "probe", "the probe query reaches the box")
        rows = search._LIVE.get("results", [])
        hits = [i for i, r in enumerate(rows)
                if r[0] == search.CMD and r[2] == "blenda4d.searchprobe"]
        check(bool(hits), "the probe command is listed")
        if hits:
            search._LIVE["sel"] = hits[0]
            key("RET")
        return None
    STATE["probe_tries"] = STATE.get("probe_tries", 0) + 1
    return "again"


def s_check_probe():
    if BLENDA4D_OT_searchprobe.called or STATE.get("probe_tries", 0) >= 8:
        check(BLENDA4D_OT_searchprobe.called == "INVOKE",
              "the box invoked the command (INVOKE_DEFAULT), not executed it")
        return None
    STATE["probe_tries"] = STATE.get("probe_tries", 0) + 1
    return "again"


def s_close():
    if search._LIVE:
        key("ESC")
    return None


def s_finish():
    blenda4d.unregister()
    bpy.utils.unregister_class(BLENDA4D_OT_searchprobe)
    print("SEARCH UI TEST", "FAILED: " + ", ".join(FAIL) if FAIL else "PASSED", flush=True)
    sys.stdout.flush()
    os._exit(0 if not FAIL else 1)


STEPS = [
    (s_ready, 0.5), (s_style, 0.25), (s_splash, 1.0), (s_open, 0.5),
    (s_shot_open, 0.5), (s_type_cube, 0.5), (s_shot_typed, 0.5),
    (s_run_add, 0.5), (s_check_added, 0.5), (s_undo, 0.5), (s_redo, 0.5),
    (s_probe, 0.5), (s_check_probe, 0.5), (s_close, 0.5), (s_finish, 0.25),
]
IDX = 0


def tick():
    global IDX
    if IDX >= len(STEPS):
        return None
    fn, wait = STEPS[IDX]
    try:
        ret = fn()
    except Exception:
        traceback.print_exc()
        FAIL.append(fn.__name__)
        ret = None
    if ret == "again":
        return wait              # the same step again after `wait` seconds
    IDX += 1
    return 0.25                  # on to the next step


bpy.utils.register_class(BLENDA4D_OT_searchprobe)
blenda4d.register()
os.makedirs(OUT, exist_ok=True)
bpy.context.scene.render.image_settings.file_format = "PNG"
bpy.app.timers.register(tick, first_interval=1.5)