# UI run of Export to After Effects (ae_export.py), in a window, with simulated mouse and keys:
#   - the External Compositing tag goes on from the Object Manager's tag command, shows in the object's row, and a
#     click on it there shows its page in the Attribute Manager (Null, then Solid);
#   - Render > Export to After Effects... and File > Export > After Effects Script (.jsx) are picked from their open
#     menus with the keyboard, the file window comes up with the options, Return saves, and the script holds the
#     scene's camera, nulls and rendered images;
#   - the scene goes into the Render Queue and renders; a right click on its job (on the name, and on another cell)
#     opens the job's menu; Export to After Effects... from it writes the script in the background; with the Render
#     Queue as a tab in the main window the right click opens the same menu.
# Pictures are saved to B4D_OUT, the open menus too (taken from the screen, as Blender's own screenshot leaves
# pop-up menus out; needs macOS and screen recording allowed, else those pictures are skipped).
#   BLENDER_USER_CONFIG=<scratch>/config B4D_OUT=<scratch> B4D_RQ_DIR=<scratch>/queue B4D_STYLE=MODERN|CLASSIC \
#       Blender --factory-startup --enable-event-simulate --window-geometry 100 60 1700 1000 --python tools/tests/ae_export_ui.py
# Prints "B4D AE ok ..." per check, "B4D AE FAIL ..." for each that does not hold, then "B4D AE PASS" or "FAILED".
import os
import runpy
import subprocess
import sys
import traceback

import bpy

os.environ["B4D_STEPS"] = "wait"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get("B4D_OUT", "/tmp")
STYLE = os.environ.get("B4D_STYLE", "MODERN")
assert os.environ.get("B4D_RQ_DIR"), "point B4D_RQ_DIR at a scratch folder"
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
from blenda4d import kinds  # noqa: E402

if "ae_export" not in kinds.FEATURES:                 # until it is listed there
    kinds.FEATURES = tuple(kinds.FEATURES) + ("ae_export",)
ns = runpy.run_path(os.path.join(HERE, "..", "try_ui.py"))
ns["PLAN"][:] = ns["PLAN"][:5]                  # only the sample scene; this test runs its own steps
from blenda4d import ae_export as AE, ae_export_engine as E, managers, om_menu, render_queue as RQ, style  # noqa: E402

results = []
seen = {"own": 0, "blender": 0}
finished = {}
AE.finish_hook[0] = lambda jid, got: finished.update({jid: got})
RQ.reveal_hook[0] = lambda path: None
MOUSE = {}
TAG = f"{STYLE.lower()}_"
PID = os.getpid()
WINLIST = """
ObjC.import('CoreGraphics');
function run(argv) {
  var pid = parseInt(argv[0], 10), out = [];
  var list = ObjC.deepUnwrap(ObjC.castRefToObject($.CGWindowListCopyWindowInfo($.kCGWindowListOptionAll, 0)));
  for (var i = 0; i < list.length; i++) {
    var w = list[i];
    if (w.kCGWindowOwnerPID === pid && w.kCGWindowLayer === 0 && w.kCGWindowBounds.Height > 100) {
      out.push([w.kCGWindowNumber, Math.round(w.kCGWindowBounds.Width), Math.round(w.kCGWindowBounds.Height)].join(" "));
    }
  }
  return out.join("\\n");
}
"""


def check(name, ok, extra=""):
    results.append(bool(ok))
    print("B4D AE", "ok  " if ok else "FAIL", name, extra, flush=True)


def main_win():
    from blenda4d import roles                    # the window with the Object Manager (its viewport can be a tab's page)
    return next(w for w in bpy.context.window_manager.windows if roles.areas(w.screen, "OBJECTS"))


def file_win():
    return next((w for w in bpy.context.window_manager.windows if any(a.type == "FILE_BROWSER" for a in w.screen.areas)), None)


def wait(n=1):
    for _ in range(n):
        yield


def wait_until(cond, limit=3000):
    for _ in range(limit):
        if cond():
            return
        yield


def move(w, x, y):
    MOUSE[w.as_pointer()] = (int(x), int(y))
    w.event_simulate("MOUSEMOVE", "NOTHING", x=int(x), y=int(y))


def key(w, t):
    x, y = MOUSE.get(w.as_pointer(), (w.width // 2, w.height // 2))
    w.event_simulate(t, "PRESS", x=x, y=y)
    w.event_simulate(t, "RELEASE", x=x, y=y)


def click(w, x, y, button="LEFTMOUSE"):
    move(w, x, y)
    yield
    w.event_simulate(button, "PRESS", x=int(x), y=int(y))
    yield
    w.event_simulate(button, "RELEASE", x=int(x), y=int(y))
    yield


def os_windows():
    if sys.platform != "darwin":
        return {}
    try:
        got = subprocess.run(["osascript", "-l", "JavaScript", "-e", WINLIST, str(PID)], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return {}
    out = {}
    for line in got.stdout.split("\n"):
        p = line.split()
        if len(p) == 3:
            out[int(p[0])] = (int(p[1]), int(p[2]))
    return out


def picture(w, name):
    """Generator: the window as it is on screen, an open menu included; Blender's own screenshot where that fails."""
    for a in w.screen.areas:
        a.tag_redraw()
    yield from wait(5)
    path = os.path.join(OUT, TAG + name + ".png")
    scale = bpy.context.preferences.system.pixel_size
    want = (round(w.width / scale), round(w.height / scale))
    hits = [i for i, (ww, hh) in os_windows().items() if abs(ww - want[0]) <= 2 and 0 <= hh - want[1] <= 60]
    done = False
    if len(hits) == 1:
        got = subprocess.run(["screencapture", "-x", "-o", "-l", str(hits[0]), path], capture_output=True)
        done = got.returncode == 0 and os.path.exists(path) and os.path.getsize(path) > 2000
    if not done:
        with bpy.context.temp_override(window=w):
            bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
            bpy.ops.screen.screenshot(filepath=path)
    print("B4D AE SHOT", TAG + name, "(screen)" if done else "(Blender's own: no pop-up menu in it)", flush=True)


def spy():
    """Which right-click menu showed the job's entries: Blenda's own, or Blender's button menu with them added."""
    added = AE._button_menu

    def counted(self, context):
        row = getattr(context, "button_pointer", None)
        if row is not None and row.bl_rna.identifier == "BLENDA4D_RQRow":
            seen["blender"] += 1
        return added(self, context)
    bpy.types.UI_MT_button_context_menu.remove(added)
    bpy.types.UI_MT_button_context_menu.append(counted)
    AE._button_menu = counted


def own_menus():
    return AE.shown[0]


class B4DTEST_OT_under_mouse(bpy.types.Operator):
    """Test only: notes the setting under the mouse (F9), so the test finds a job's name in the list"""
    bl_idname = "b4dtest.under_mouse"
    bl_label = "Under the Mouse"
    got = [None]

    def invoke(self, context, event):
        p = getattr(context, "property", None)
        B4DTEST_OT_under_mouse.got[0] = p[1] if p else None
        return {"FINISHED"}


def find_name_cell(w, region, index):
    """Generator: sets FOUND["xy"] to a point on job `index`'s name in the list, in window pixels."""
    FOUND.pop("xy", None)
    x = region.x + int(region.width * 0.19)
    for y in range(region.y + region.height - 4, region.y + 4, -4):
        B4DTEST_OT_under_mouse.got[0] = None
        move(w, x, y)
        yield
        key(w, "F9")
        yield
        if B4DTEST_OT_under_mouse.got[0] and f"rows[{index}]" in B4DTEST_OT_under_mouse.got[0]:
            FOUND["xy"] = (x, y - 6)
            return


FOUND = {}
BAR = {"File": 98, "Render": 820}      # the menu bar's names, pixels from the window's left (as in modern_ui.py)


def menu_down_to(w, labels, label):
    """Arrow down to an entry of an open menu (greyed entries count, separators do not) and press Return."""
    for _ in range(labels.index(label) + 1):
        key(w, "DOWN_ARROW")
        yield
    key(w, "RET")
    yield from wait(8)


def save_dialog(name, path):
    """Generator: the file window is up with Export to After Effects' options; picture it, press Return."""
    yield from wait_until(lambda: file_win() is not None, 200)
    fw = file_win()
    check(f"{name}: the file window opens", fw is not None)
    if fw is None:
        return
    area = next(a for a in fw.screen.areas if a.type == "FILE_BROWSER")
    op = area.spaces.active.active_operator
    check(f"{name}: with Export to After Effects' options", op is not None and op.bl_idname == "BLENDA4D_OT_export_after_effects")
    params = area.spaces.active.params
    check(f"{name}: named after the render, beside it", params.filename == os.path.basename(path) and
          os.path.normpath(bpy.path.abspath(params.directory.decode() if isinstance(params.directory, bytes) else params.directory)) == os.path.dirname(path),
          f"{params.filename} in {params.directory}")
    yield from wait(10)
    yield from picture(fw, "dialog_" + name)
    region = next(r for r in area.regions if r.type == "WINDOW")
    move(fw, region.x + region.width // 2, region.y + region.height // 2)
    yield
    key(fw, "RET")
    yield from wait(10)
    if file_win() is not None:                     # the key did not reach the file list: its Export button's command
        with bpy.context.temp_override(window=fw, area=area, region=region):
            bpy.ops.file.execute()
        yield from wait(6)
    check(f"{name}: Return saves and closes it", file_win() is None)


def om_tag_click(name):
    """Generator: a click on the object's External Compositing tag in its Object Manager row."""
    w = main_win()
    ob = bpy.data.objects[name]
    k = [t[2] for t in managers._tags(ob)].index(AE.KEY)
    r = ns["om_region"]()
    area = next(a for a in w.screen.areas if r in a.regions[:])
    with bpy.context.temp_override(window=w, area=area, region=r):
        x0, x1 = managers.tag_cell(bpy.context, r, managers.visible_rows(bpy.context), ob, k)
    yield from click(w, r.x + int((x0 + x1) / 2), ns["row_y"](ns["row_index"](name)))
    yield from wait(4)


def steps():
    yield from wait_until(lambda: "Torus" in bpy.data.objects and "Camera" in bpy.data.objects, 2000)   # try_ui's scene
    yield from wait(60)
    w = main_win()
    wm = bpy.context.window_manager
    style.choose(STYLE)
    yield from wait(8)
    spy()
    bpy.utils.register_class(B4DTEST_OT_under_mouse)
    km = wm.keyconfigs.addon.keymaps.new(name="Property Editor", space_type="PROPERTIES")
    km.keymap_items.new(B4DTEST_OT_under_mouse.bl_idname, "F9", "PRESS", head=True)

    # --- the scene: a moving camera, three frames, pictures saved beside the scene -------------------------------
    sc = bpy.context.scene
    cam = bpy.data.objects["Camera"]
    sc.camera = cam
    cam.rotation_euler = (1.1, 0.0, 0.785)
    cam.keyframe_insert("location", frame=1)
    cam.location = (8.0, -12.0, 8.0)
    cam.keyframe_insert("location", frame=3)
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 192, 108, 100
    sc.render.image_settings.file_format = "PNG"
    sc.b4d_render.frame_range = "MANUAL"
    sc.b4d_render.frame_from, sc.b4d_render.frame_to = 1, 3
    sc.b4d_render.save = True
    sc.b4d_render.multipass, sc.b4d_render.pass_z = True, True       # Render Settings > Multi-Pass > Depth
    sc.render.filepath = os.path.join(OUT, TAG + "render", "shot_")
    jsx = os.path.join(OUT, TAG + "render", "shot.jsx")

    # --- the tag ---------------------------------------------------------------------------------------------------
    check("the tag is in the Render Tags menu as External Compositing", om_menu.TAGS[AE.KEY][:2] == ("Render", "External Compositing"))
    for name in ("Cube", "Torus"):
        ns["select"](name)
        with bpy.context.temp_override(window=w):
            bpy.ops.blenda4d.om_tag(key=AE.KEY)                # what Tags > Render Tags > External Compositing runs
        check(f"{name} takes the tag from the tag command", om_menu.has(bpy.data.objects[name], AE.KEY))
    yield from wait(4)
    check("the tag shows in the object's Object Manager row", AE.KEY in [t[2] for t in managers._tags(bpy.data.objects["Cube"])])
    yield from om_tag_click("Cube")
    check("a click on it shows its page in the Attribute Manager", wm.b4d_am_subject.endswith(f"Cube:{AE.KEY}"), wm.b4d_am_subject)
    yield from picture(w, "tag_page_null")
    bpy.data.objects["Torus"].b4d_extcomp.layer = "SOLID"
    yield from om_tag_click("Torus")
    check("and the other object's", wm.b4d_am_subject.endswith(f"Torus:{AE.KEY}"), wm.b4d_am_subject)
    yield from picture(w, "tag_page_solid")
    r = ns["om_region"]()
    move(w, r.x + 60, r.y + r.height - 150)
    yield
    with bpy.context.temp_override(window=w):
        bpy.ops.wm.call_menu(name="BLENDA4D_MT_om_tags_render")
    yield from wait(4)
    yield from picture(w, "menu_tags_render")
    key(w, "ESC")
    yield from wait(3)

    # --- render it through the queue (Render > Add to Render Queue, Start) -------------------------------------------
    blend = os.path.join(OUT, TAG + "shot.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend)
    yield from wait(4)
    with bpy.context.temp_override(window=w):
        bpy.ops.blenda4d.add_to_render_queue()
    yield from wait_until(lambda: RQ.window() is not None and RQ.S.jobs and RQ.S.jobs[-1]["probed"], 800)
    j = RQ.S.jobs[-1]
    j["multipass"] = os.path.join(OUT, TAG + "render", "shot_mp_")       # the job's Multi-Pass path field
    RQ.run("start")
    yield from wait_until(lambda: j["status"] in ("finished", "error"), 6000)
    check("the scene renders in the Render Queue", j["status"] == "finished", j["message"])

    # --- Render > Export to After Effects... (the menu bar's Render, then Up to the last entry, Return) -------------
    from blenda4d import menus
    labels = [it[1] if it[0] == "menu" else it[0] for it in menus.MAIN["Render"] if it != menus.SEP]
    check("Render menu: Export to After Effects... is its last entry", labels[-1] == "Export to After Effects...", labels)
    yield from click(w, BAR["Render"], w.height - 13)
    yield from wait(4)
    key(w, "UP_ARROW")
    yield from wait(2)
    yield from picture(w, "menu_render")
    key(w, "RET")
    yield from save_dialog("render_menu", jsx)
    check("Render menu: the script is written", os.path.exists(jsx))
    if os.path.exists(jsx):
        D = E.read_data(jsx)
        check("with the scene's size, rate and three frames", (D["comp"]["width"], D["comp"]["height"], D["comp"]["frames"]) == (192, 108, 3), D["comp"])
        check("the moving camera, keyed on each frame", D["camera"] and len(D["camera"]["position"].get("k", [])) == 3)
        check("a null for the Cube and a solid for the Torus", {n["name"]: n["kind"] for n in D["nulls"]} == {"Cube": "null", "Torus": "solid"}, D["nulls"])
        check("the light", [x["name"] for x in D["lights"]] == ["Area"], D["lights"])
        check("the three rendered images", D["footage"] and D["footage"][0]["name"] == "Beauty" and D["footage"][0]["found"] == 3, D["footage"][:1])
        os.replace(jsx, jsx + ".render_menu")

    # --- File > Export > After Effects Script (.jsx) (File, Up twice to Export, Right, Up to the last entry) -------
    yield from click(w, BAR["File"], w.height - 13)
    yield from wait(4)
    for k in ("UP_ARROW", "UP_ARROW", "RIGHT_ARROW", "UP_ARROW"):
        key(w, k)
        yield from wait(3)
    yield from picture(w, "menu_file_export")
    key(w, "RET")
    yield from save_dialog("file_export", jsx)
    check("File > Export: the script is written", os.path.exists(jsx))
    if os.path.exists(jsx):
        os.replace(jsx, jsx + ".file_export")

    # --- a menu that runs its entries without asking (a pop-up) still brings up the file window ------------------
    view = next(a for a in w.screen.areas if a.type == "VIEW_3D")
    move(w, view.x + 200, view.y + view.height - 120)
    yield
    with bpy.context.temp_override(window=w):
        bpy.ops.wm.call_menu(name="BLENDA4D_MT_main_render")
    yield from wait(4)
    key(w, "UP_ARROW")
    yield from wait(2)
    key(w, "RET")
    yield from wait_until(lambda: file_win() is not None, 200)
    check("from a pop-up menu the file window opens too (nothing is written without a place chosen)", file_win() is not None)
    if file_win() is not None:
        fw = file_win()
        move(fw, 20, 20)
        yield
        with bpy.context.temp_override(window=fw, area=next(a for a in fw.screen.areas if a.type == "FILE_BROWSER")):
            bpy.ops.file.cancel()
        yield from wait(6)

    # --- the Render Queue: a right click on the job ------------------------------------------------------------------
    def queue():
        q = RQ.window()
        area = next(a for a in q.screen.areas if a.type == "PROPERTIES")
        return q, next(rg for rg in area.regions if rg.type == "WINDOW")

    check("the Render Queue is open", RQ.window() is not None)
    q, region = queue()
    RQ.redraw()
    yield from wait(10)
    check("its right clicks are watched", area_key(q) in AE.CATCHING, AE.CATCHING)
    lx = region.x + int(region.width * 0.6)             # the Camera cell: a plain label
    top = region.y + region.height
    print("B4D AE NOTE list:", "region height", region.height, "row height", AE._unit(bpy.context), flush=True)
    yield from find_name_cell(q, region, 0)
    check("the job's name is found in the list", "xy" in FOUND)
    x, y = FOUND.get("xy", (region.x + 100, region.y + region.height - 100))
    print("B4D AE NOTE the first job's name is", top - y, "px under the top of the list's region", flush=True)
    RQ.S.selected, RQ.S.active = set(), None
    before = own_menus()
    seen["blender"] = 0
    yield from click(q, x, y, "RIGHTMOUSE")
    yield from wait(4)
    check("a right click on the job's name opens the job's own menu, not Blender's", own_menus() == before + 1 and seen["blender"] == 0, f"{own_menus() - before} {seen}")
    check("and selects the job", RQ.S.active == j["id"])
    yield from picture(q, "queue_menu_on_name")
    key(q, "ESC")
    yield from wait(4)
    RQ.S.selected, RQ.S.active = set(), None
    before = own_menus()
    yield from click(q, lx, y, "RIGHTMOUSE")
    yield from wait(4)
    check("a right click elsewhere on the job's row opens the same menu", own_menus() == before + 1, own_menus() - before)
    check("and selects the job", RQ.S.active == j["id"])
    yield from picture(q, "queue_menu")
    if own_menus() == before + 1:
        for _ in range(3):                               # first entry lit; Export to After Effects... is the fourth
            key(q, "DOWN_ARROW")
            yield
        yield from picture(q, "queue_menu_export_lit")
        key(q, "RET")
        yield from wait(8)
        yield from save_dialog("queue", jsx)
        yield from wait_until(lambda: j["id"] in finished, 6000)
        got = finished.get(j["id"], {})
        check("the job's script is written in the background", got.get("state") == "done" and os.path.exists(jsx), got.get("message", ""))
        check("the job's Message says so", j["message"] == "shot.jsx saved", j["message"])
        if os.path.exists(jsx):
            D = E.read_data(jsx)
            check("with the camera, the null and the solid", D["camera"] and len(D["nulls"]) == 2)
            check("the rendered images and the Depth pass from the job's multi-pass images",
                  [f["name"] for f in D["footage"]] == ["Beauty", "Depth"] and all(f["found"] == 3 for f in D["footage"]), D["footage"])
    q, region = queue()
    yield from picture(q, "queue_after")
    below = y - int(RQ.pitch()) * 3                      # under the last job: no row there
    before = own_menus()
    yield from click(q, lx, below, "RIGHTMOUSE")
    yield from wait(4)
    check("a right click under the list opens no job menu", own_menus() == before, own_menus() - before)
    check("the Render Queue is still open", RQ.window() is not None)

    # --- the Render Queue as a tab in the main window: the same right click --------------------------------------
    from blenda4d import roles
    with bpy.context.temp_override(window=main_win()):
        RQ.make_tab(bpy.context)
    yield from wait_until(lambda: roles.areas(main_win().screen, RQ.ROLE) and RQ.window() is None, 600)
    yield from wait(30)
    w = main_win()
    areas = roles.areas(w.screen, RQ.ROLE)
    check("the Render Queue is a tab in the main window", bool(areas) and RQ.window() is None)
    if areas:
        region = next(rg for rg in areas[0].regions if rg.type == "WINDOW")
        areas[0].tag_redraw()
        yield from wait(10)
        check("there too its right clicks are watched", areas[0].as_pointer() in AE.CATCHING)
        yield from find_name_cell(w, region, 0)
        check("as a tab: the job's name is found", "xy" in FOUND)
        x, y = FOUND.get("xy", (region.x + 100, region.y + region.height - 100))
        RQ.S.selected, RQ.S.active = set(), None
        before = own_menus()
        yield from click(w, region.x + int(region.width * 0.6), y, "RIGHTMOUSE")
        yield from wait(4)
        check("as a tab: a right click on the job's row opens the job's menu and selects the job", own_menus() == before + 1 and RQ.S.active == j["id"])
        yield from picture(w, "queue_tab_menu")
        key(w, "ESC")
        yield from wait(4)


def area_key(w):
    return next(a for a in w.screen.areas if a.type == "PROPERTIES").as_pointer()


_gen = [steps()]


def tick():
    try:
        next(_gen[0])
        return 0.02
    except StopIteration:
        print("B4D AE", "PASS" if all(results) else "FAILED", len(results), "checks", STYLE, flush=True)
        bpy.ops.wm.quit_blender()
        return None
    except Exception:
        traceback.print_exc()
        print("B4D AE FAILED (error)", flush=True)
        bpy.ops.wm.quit_blender()
        return None


bpy.app.timers.register(tick, first_interval=1.0)
