# UI run of the Render Viewer's Effects tab: a three-frame sequence is opened, color and effects are set through the
# tab's own rows (clicks and a slider drag), the picture shows them, and Save Graded Copy writes a new folder beside the
# originals and adds it to History. The originals must not change.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --enable-event-simulate \
#       --window-geometry 100 60 1700 1000 --python tools/tests/viewer_fx_ui.py
# Prints "B4D FX ..." lines and "B4D FX FAIL ..." for every check that does not hold.
import hashlib
import os
import runpy

import bpy

os.environ["B4D_STEPS"] = "wait"
HERE = os.path.dirname(os.path.abspath(__file__))
ns = runpy.run_path(os.path.join(HERE, "..", "try_ui.py"))
PLAN, shot, OUT = ns["PLAN"], ns["shot"], ns["OUT"]
from blenda4d import viewer, viewer_fx  # noqa: E402

S = viewer.S
SRC = os.path.join(OUT, "frames")
sums = {}


def check(cond, what):
    print("B4D FX", "ok" if cond else "FAIL", what, flush=True)


def win():
    return bpy.context.window_manager.windows[0]


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


def make_frames():
    """Three frames of the default scene with a bright ball, made with Workbench (quick), then opened in the viewer."""
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.render.resolution_x, sc.render.resolution_y, sc.eevee.taa_render_samples = 960, 540, 4
    bpy.ops.mesh.primitive_uv_sphere_add(location=(2, 0, 1), radius=0.4)
    m = bpy.data.materials.new("glow")
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Emission Color"].default_value, b.inputs["Emission Strength"].default_value = (1, .6, .2, 1), 20
    bpy.context.object.data.materials.append(m)
    sc.camera = next(o for o in sc.objects if o.type == "CAMERA")
    os.makedirs(SRC, exist_ok=True)
    held = {n: list(getattr(bpy.app.handlers, n)) for n in viewer_fx.RENDER_HANDLERS}
    for n in held:                                         # made as files on disk, not as renders the viewer follows
        getattr(bpy.app.handlers, n).clear()
    for f in (1, 2, 3):
        sc.frame_set(f)
        sc.render.filepath = os.path.join(SRC, f"shot_{f:04d}.png")
        bpy.ops.render.render(write_still=True)
    for n, fns in held.items():
        getattr(bpy.app.handlers, n).extend(fns)
    sums.update({p: md5(os.path.join(SRC, p)) for p in os.listdir(SRC)})
    with bpy.context.temp_override(window=win()):
        bpy.ops.blenda4d.render_viewer()


def open_seq():
    viewer.add_file(os.path.join(SRC, "shot_0001.png"))
    check(len(S.seq.frames) == 3, "the sequence is in History")


def side():
    return next(a for w in bpy.context.window_manager.windows for a in w.screen.areas
                if viewer.roles.role(a) == viewer.SIDE)


def region():
    return next(r for r in side().regions if r.type == "WINDOW")


def hit(match):
    for box, action, drag in S.hits.get(viewer.SIDE, []):
        if match(action):
            return box
    return None


def click(match, what):
    box = hit(match)
    check(box is not None, f"{what} is on the tab")
    if box is None:
        return
    r = region()
    x, y = r.x + (box[0] + box[2]) / 2, r.y + (box[1] + box[3]) / 2
    w = win()
    w.event_simulate("MOUSEMOVE", "NOTHING", x=int(x), y=int(y))
    w.event_simulate("LEFTMOUSE", "PRESS", x=int(x), y=int(y))
    w.event_simulate("LEFTMOUSE", "RELEASE", x=int(x), y=int(y))


def drag(key, t):
    """The slider of key from where it is to t (0 to 1 along it)."""
    box = hit(lambda a: a[0] == "fx" and a[1] == key)
    check(box is not None, f"the {key} slider is on the tab")
    if box is None:
        return
    r, w = region(), win()
    _k, _key, lo, hi, a, b = next(a for _b, a, _d in S.hits[viewer.SIDE] if a[0] == "fx" and a[1] == key)
    y = int(r.y + (box[1] + box[3]) / 2)
    x0 = int(r.x + a + (b - a) * (S.fx[key] - lo) / (hi - lo))
    w.event_simulate("MOUSEMOVE", "NOTHING", x=x0, y=y)
    w.event_simulate("LEFTMOUSE", "PRESS", x=x0, y=y)
    for i in range(1, 6):
        w.event_simulate("MOUSEMOVE", "NOTHING", x=int(x0 + (r.x + a + (b - a) * t - x0) * i / 5), y=y)
    w.event_simulate("LEFTMOUSE", "RELEASE", x=int(r.x + a + (b - a) * t), y=y)


def look_shown():
    sp = viewer._space()
    return sp is not None and sp.image is not None and sp.image.name == viewer.PREFIX + "look"


def scroll(n):
    r, w = region(), win()
    x, y = r.x + r.width // 2, r.y + r.height // 3
    w.event_simulate("MOUSEMOVE", "NOTHING", x=x, y=y)
    for _ in range(n):
        w.event_simulate("WHEELDOWNMOUSE" if n > 0 else "WHEELUPMOUSE", "PRESS", x=x, y=y)


def saved_check():
    q = S.seq
    print("B4D FX after save:", S.fx_note, q.name if q else None, flush=True)
    check(q is not None and q.graded and len(q.frames) == 3, "the graded copy is in History with every frame")
    folder = q.folder if q else ""
    check(os.path.isdir(folder) and os.path.dirname(folder) == SRC and folder != SRC, "it is in a new folder beside the originals")
    check(sorted(os.listdir(folder)) == ["shot_0001.png", "shot_0002.png", "shot_0003.png"], "named like the originals")
    check(all(md5(os.path.join(SRC, p)) == s for p, s in sums.items()) and len(os.listdir(SRC)) == 4,
          "the originals are untouched")
    check(not look_shown(), "a graded copy is shown as it is, not graded again")
    ng = bpy.data.node_groups.get(viewer_fx.GROUP)
    check(ng is not None and ng.use_fake_user and len(ng.nodes) > 5, "the look is a compositor node group kept in the file")
    check(len(bpy.data.scenes) == 1, "no extra scene is left behind")


W = [lambda: None] * 3
PLAN.pop()
PLAN += [make_frames] + W + [open_seq] + W + [lambda: setattr(S, "tab_side", "Effects"), lambda: viewer.redraw()] + W
PLAN += [lambda: shot("fx_tab"), lambda: click(lambda a: a == ("fxflag", "on"), "Enable Effects"),
         lambda: drag("temp", 0.8), lambda: drag("contrast", 0.65), lambda: drag("sat", 0.6)] + W
PLAN += [lambda: click(lambda a: a == ("fxflag", "vignette"), "Vignette"), lambda: click(lambda a: a == ("fxflag", "bloom"), "Bloom")] + W
PLAN += [lambda: (print("B4D FX settings", {k: v for k, v in S.fx.items() if v != viewer_fx.DEFAULTS[k]}, flush=True),
                  check(S.fx["on"] and S.fx["bloom"] and S.fx["vignette"] and S.fx["temp"] > 40, "the clicks and drags set the look"),
                  check(look_shown(), "the picture shows the look")),
         lambda: shot("fx_look")]
PLAN += [lambda: scroll(6)] + W + [lambda: (check(S.fx_scroll > 0, "the tab scrolls"), shot("fx_scrolled")),
         lambda: click(lambda a: a == ("cmd", "FX_SAVE"), "Save Graded Copy")] + W * 3
PLAN += [saved_check, lambda: shot("fx_saved"), lambda: viewer.show(S.seqs[0], 1)] + W + [
    lambda: (check(look_shown(), "back on the original, the look is shown again"), shot("fx_original"))]
PLAN += [lambda: open(os.path.join(OUT, "done.txt"), "w").write("ok"), lambda: bpy.ops.wm.quit_blender()]
