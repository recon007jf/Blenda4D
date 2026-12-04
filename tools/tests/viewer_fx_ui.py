# UI run of the Render Viewer's Color tab: a three-frame sequence is opened, color and effects are set through the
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
    """Three frames of a test card (gray steps, a grid, a bright spot that moves), saved as PNGs and opened."""
    import numpy as np
    os.makedirs(SRC, exist_ok=True)
    w, h = 960, 540
    y, x = np.mgrid[0:h, 0:w]
    for f in (1, 2, 3):
        a = np.zeros((h, w, 4), np.float32)
        a[..., :3] = (np.floor(x / (w / 8)) / 7.0)[..., None] * 0.8          # eight gray steps
        a[..., 0] *= 0.9
        a[(y % 60 < 2) | (x % 60 < 2), :3] = 1.0                            # a grid of hard white lines
        cx, cy = 300 + 150 * f, 300
        a[(x - cx) ** 2 + (y - cy) ** 2 < 40 ** 2, :3] = (1.0, 0.85, 0.6)  # the bright spot (blooms)
        a[..., 3] = 1.0
        img = bpy.data.images.new(".card", w, h, alpha=True)
        img.pixels.foreach_set(a.ravel())
        img.filepath_raw, img.file_format = os.path.join(SRC, f"shot_{f:04d}.png"), "PNG"
        img.save()
        bpy.data.images.remove(img)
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
PLAN += [make_frames] + W + [open_seq] + W + [lambda: setattr(S, "tab_side", "Color"), lambda: viewer.redraw()] + W
PLAN += [lambda: shot("fx_tab"), lambda: click(lambda a: a == ("fxflag", "on"), "Enable Color Correction"),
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
MOVIE = os.path.join(OUT, "movie", "clip.mp4")


def make_movie():
    """A 24-frame movie from the three frames, opened in the viewer."""
    os.makedirs(os.path.dirname(MOVIE), exist_ok=True)
    frames = [os.path.join(SRC, f"shot_{f:04d}.png") for f in (1, 2, 3) for _ in range(8)]
    tmp = os.path.join(OUT, "movie_src")
    os.makedirs(tmp, exist_ok=True)
    import shutil
    for i, f in enumerate(frames):
        shutil.copy(f, os.path.join(tmp, f"m_{i + 1:04d}.png"))
    viewer_fx.encode([os.path.join(tmp, f"m_{i + 1:04d}.png") for i in range(24)], 24.0, (960, 540), None, MOVIE)
    sums["movie"] = md5(MOVIE)
    viewer.add_file(MOVIE)
    check(len(S.seq.frames) == 24 and viewer_fx.is_movie(S.seq.frames[0].path), "the movie is in History")
    viewer.show(S.seq, 12)


def movie_saved():
    q = S.seq
    out = os.path.join(os.path.dirname(MOVIE), "clip graded.mp4")
    print("B4D FX movie:", S.fx_note, flush=True)
    check(os.path.exists(out) and q.graded and q.frames[0].path == out and len(q.frames) == 24, "the graded movie is beside it and in History")
    check(md5(MOVIE) == sums["movie"], "the original movie is untouched")
    img = bpy.data.images.load(out)
    check(img.source == "MOVIE" and img.frame_duration == 24 and tuple(img.size) == (960, 540), "it has every frame at full size")
    bpy.data.images.remove(img)
    check(not [d for d in os.listdir(os.path.dirname(MOVIE)) if d not in ("clip.mp4", "clip graded.mp4")], "nothing else is left beside it")


PLAN += [make_movie] + W * 2 + [lambda: (check(look_shown(), "a movie frame shows the look"), shot("fx_movie"))]
PLAN += [lambda: click(lambda a: a == ("cmd", "FX_SAVE"), "Save Graded Copy for the movie")] + W * 6 + [movie_saved, lambda: shot("fx_movie_saved")]
PLAN += [lambda: open(os.path.join(OUT, "done.txt"), "w").write("ok"), lambda: bpy.ops.wm.quit_blender()]
