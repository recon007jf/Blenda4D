# SPDX-License-Identifier: GPL-3.0-or-later
"""The Render Viewer: this session's renders, to look at, play and compare.

It opens in the viewport's place, under the tabs, or in a window of its own. The picture is Blender's Image Editor, so
a render shows while it is made; around it are Blenda's own parts (viewer_ui.py): menus and buttons above, Navigator,
History and the rest at the right, the frames below. Every render made from Blenda is kept in History: the frames are
the files Blender wrote or, when nothing is to be saved, files kept for this session only."""
import os
import re
import shutil
import tempfile
import threading
import time
from collections import OrderedDict

import bpy
import numpy as np

from . import build, roles
from . import viewer_fx as FX

TOP, SIDE, BOTTOM = "PV_TOP", "PV_SIDE", "PV_BOTTOM"
PARTS = (TOP, SIDE, BOTTOM)
PICTURE = ("IMAGE_EDITOR", "VIEW_3D", "INFO")   # what the picture's area can be (INFO: while a GPU engine renders)
WINDOW = (1200, 800)
TOP_PX, SIDE_PX, BOTTOM_PX = 60, 250, 92
RATES = (1, 5, 10, 12, 15, 18, 24, 25, 30, 48, 50, 60, 100)
FILTER = {"on": False, "sat": 0.0, "bright": 0.0, "contrast": 0.0, "exposure": 0.0, "gamma": 1.0, "black": 0.0,
          "white": 1.0, "r": True, "g": True, "b": True, "invert": False}
PREFIX = ".viewer "           # the names of the images made here: hidden, and never left in a saved file
EXTRA = []                    # more rows under the buttons, from other modules: (height in px, draw(layout, context))


class Frame:
    def __init__(self, number):
        self.number, self.path, self.seconds, self.state, self.thumb, self.tex = number, "", 0.0, "rendering", None, None
        self.saved, self.size, self.added, self.saved_path = False, (0, 0), time.strftime("%B %d, %Y, %I:%M %p"), ""


class Seq:
    def __init__(self, name, folder, fps):
        self.name, self.folder, self.fps, self.frames, self.open = name, folder, fps, [], True
        self.settings, self.kept = None, True              # kept: its files are the user's own, never deleted here
        self.graded = False                                # a graded copy: its effects are in its files already
        self.rendered = False                              # made by a render here, not opened from a file (delete_files)

    @property
    def still(self):
        return len(self.frames) == 1


class State:
    def __init__(self):
        self.seqs, self.seq, self.index = [], None, 0
        self.play, self.repeat, self.rate, self.link = 0, "CYCLE", 0, False
        self.lo, self.hi = 0, 0
        self.tab_top, self.tab_side = "Navigator", "History"
        self.scroll, self.hits, self.rendering, self.side_on = 0, {}, False, True
        self.filter = dict(FILTER)
        self.fx, self.fx_scroll, self.fx_note, self.fx_job = FX.fresh(), 0, "", None
        self.pixels, self.pixels_key, self.hist_mode = None, None, "RGB"
        self.queue, self.keep_display, self.restore_path = [], None, None
        self.resume, self.goal, self.span, self.layers, self.transform = None, 0, None, False, "EMBEDDED"
        self.ab, self.diff, self.a, self.b, self.line, self.vertical, self.show_line, self.show_text = False, False, None, None, 0.5, True, True, True
        self.ab_px, self.four, self.pan, self.auto = {}, False, 0.0, True
        self.rows_room = self.rows_total = 1
        self.live = True          # while rendering: the picture follows the frame being made (off once you look back)


S = State()
_cache_root = [None]


# --- where it is ------------------------------------------------------------------------------------------------------
def window():
    """The window that shows the viewer, or None."""
    wm = bpy.context.window_manager
    for w in wm.windows if wm else ():
        if any(roles.role(a) == TOP for a in w.screen.areas):
            return w
    return None


def top_px():
    return TOP_PX + sum(e[0] for e in EXTRA)


def _top(screen):
    return next((a for a in screen.areas if roles.role(a) == TOP), None)


def editor(win=None):
    """The picture's area: the one right under the viewer's top rows."""
    win = win or window()
    top = _top(win.screen) if win is not None else None
    if top is None:
        return None
    gap = 6 + round(4 * build._scale())
    under = [a for a in win.screen.areas if a.type in PICTURE and abs(a.y + a.height - top.y) <= gap
             and top.x - 4 <= a.x < top.x + top.width]
    return min(under, key=lambda a: a.x) if under else None


def docked(win=None):
    """Is it in the viewport's place (not in a window of its own)?"""
    win = win or window()
    return win is not None and _top(win.screen) is not None and bool(roles.areas(win.screen, "OBJECTS"))


def parts(screen):
    return [a for a in screen.areas if roles.role(a) in PARTS]


def is_part(context):
    """Is the pointer over the viewer?"""
    a = context.area
    if a is None or context.window is None:
        return False
    return roles.role(a) in PARTS or (a.type in PICTURE and _top(context.screen) is not None and a == editor(context.window))


def redraw():
    w = window()
    for a in w.screen.areas if w is not None else ():
        a.tag_redraw()


# --- into the viewport's place, and out again -------------------------------------------------------------------------
def _split_parts(win, area, tabs):
    """The picture's area is split into the viewer's parts."""
    for name, direction, size, side in ([("VIEW_TABS", "HORIZONTAL", build.px(build.VIEW_TABS_PX) + build.EDGE, "TOP")] if tabs else []) + [
            (TOP, "HORIZONTAL", build.px(top_px()) + build.EDGE, "TOP"), (BOTTOM, "HORIZONTAL", build.px(BOTTOM_PX) + build.EDGE, "BOTTOM"),
            (SIDE, "VERTICAL", build.px(SIDE_PX) + build.EDGE, "RIGHT")]:
        room = area.height if direction == "HORIZONTAL" else area.width
        if name == SIDE and room < 1.6 * size:             # a small place keeps it for the picture
            continue
        before = {a.as_pointer() for a in win.screen.areas}
        piece = yield from build.split(win, area, direction, min(size, round(room * 0.45)), side)
        pair = [a for a in win.screen.areas if a.as_pointer() not in before] + [area]
        area = next(a for a in pair if a != piece)
        yield from build.make_role(win, piece, name)
    _dress(area)


def dock_steps(win):
    """The viewer takes the viewport's place. The area keeps its 3D view, which comes back as it was (leave_steps)."""
    from . import quadview, render_settings
    screen = win.screen
    if _top(screen) is not None:
        return
    render_settings.show_view(screen)
    S.four = len(quadview.views(screen)) > 1
    if S.four:
        yield from quadview.expand_steps(win, build._persp(screen))
    view = build.biggest_view(screen)
    view.type = "IMAGE_EDITOR"
    view.ui_type = "IMAGE_EDITOR"
    yield from _split_parts(win, view, True)
    _after_dock(win)


def _after_dock(win):
    if S.seq is not None:
        show(S.seq, S.index)
    for a in win.screen.areas:
        a.tag_redraw()


def leave_steps(win):
    """Back to the viewport. Does nothing when the viewer is not in this window."""
    from . import quadview
    screen = win.screen
    if _top(screen) is None or not roles.areas(screen, "OBJECTS"):
        return
    S.play = 0
    for role in (SIDE, BOTTOM, TOP, "VIEW_TABS"):
        pic = _pic(win)
        for a in roles.areas(screen, role):
            if pic is not None:
                yield from quadview._join(win, a, pic)
                pic = _pic(win)
    pic = _pic(win)
    if pic is not None:
        pic.type = "VIEW_3D"
    for a in screen.areas:
        if a.type == "VIEW_3D":
            build.dress_view(a)
    _forget_images()
    if S.four:
        S.four = False
        yield from quadview.split_steps(win)
    for a in screen.areas:
        a.tag_redraw()


_kept = {}


def _pic(win):
    """The picture's area, also while its parts are being joined back into it."""
    a = editor(win)
    if a is not None:
        _kept["ptr"] = a.as_pointer()
        return a
    return next((a for a in win.screen.areas if a.as_pointer() == _kept.get("ptr")), None)


def _dress(area):
    if area is not None and OWN["on"] and area.type in {"IMAGE_EDITOR", "INFO"}:
        return _own_take(area)
    if area is None or area.type != "IMAGE_EDITOR":
        return
    sp = area.spaces.active
    for attr in ("show_region_header", "show_region_tool_header", "show_region_ui", "show_region_toolbar", "show_region_asset_shelf",
                 "show_annotation", "show_gizmo"):
        try:
            setattr(sp, attr, False)
        except (AttributeError, TypeError):
            pass
    sp.display_channels = "COLOR"
    try:
        sp.overlay.show_overlays = False
    except (AttributeError, TypeError):
        pass
    if S.rendering:
        sp.image = bpy.data.images.get("Render Result")


def open_docked(context):
    """In the viewport's place when this window has Blenda's layout, else in a window of its own."""
    win = window()
    if win is not None:
        return True
    main = next((w for w in context.window_manager.windows if roles.areas(w.screen, "OBJECTS")), None)
    if main is None:
        return open_window(context)
    from . import render_queue
    render_queue.undock_view(main.screen)                # the Render Queue was in the viewport's place, as a tab
    if not build.busy():
        build.run_steps(dock_steps(main))
    return True


def open_window(context):
    """A window of its own."""
    if window() is not None:
        return True
    wm = context.window_manager
    before = {w.as_pointer() for w in wm.windows}
    bpy.ops.screen.drivers_editor_show("INVOKE_DEFAULT")       # Blender's way to open a small floating window
    win = next((w for w in wm.windows if w.as_pointer() not in before), None)
    if win is None:
        return False
    win.screen.areas[0].type = "IMAGE_EDITOR"

    def steps():
        for _ in range(60):                                # until Blender has laid the new window out
            area = win.screen.areas[0]
            region = build._region(area, "WINDOW")
            if region is not None and region.height > 200:
                break
            yield
        yield
        yield from _split_parts(win, win.screen.areas[0], False)
        _after_dock(win)
    build.run_steps(steps())
    return True


def close_window():
    win = window()
    if win is not None and not docked(win):
        with bpy.context.temp_override(window=win):
            bpy.ops.wm.window_close()


# --- the picture --------------------------------------------------------------------------------------------------------
def current():
    if S.seq is None or not S.seq.frames:
        return None
    return S.seq.frames[min(S.index, len(S.seq.frames) - 1)]


def _space():
    a = editor()
    return a.spaces.active if a is not None and a.type == "IMAGE_EDITOR" else None


def zoom_percent():
    sp = _space()
    return int(round(sp.zoom[0] * 100 / (bpy.context.preferences.system.pixel_size or 1))) if sp is not None else 100


def view(fn, **kw):
    """Run one of Blender's image commands on the picture."""
    win, area = window(), editor()
    if area is None or area.type != "IMAGE_EDITOR":
        return
    region = next(r for r in area.regions if r.type == "WINDOW")
    with bpy.context.temp_override(window=win, area=area, region=region):
        try:
            fn(**kw)
        except RuntimeError:
            pass


def set_zoom(percent):
    S.auto = False
    view(bpy.ops.image.view_zoom_ratio, ratio=percent / 100.0 * (bpy.context.preferences.system.pixel_size or 1))
    redraw()


def fit():
    S.auto = True
    view(bpy.ops.image.view_all, fit_view=True)


ROOM = 1.5e9                  # bytes of pictures kept ready to show
_ready = {}                   # file -> the image that has it, the one shown last at the end


def _image_of(frame):
    """The image of a frame's file. Each frame is an image of its own; the ones not shown for long are let go."""
    path = frame.path
    img = bpy.data.images.get(_ready.pop(path, ""))
    if img is None:
        if not os.path.exists(path):
            return bpy.data.images.get("Render Result")
        img = bpy.data.images.load(path, check_existing=False)
        img.name = f"{PREFIX}{len(_ready)} {os.path.basename(path)}"
    _ready[path] = img.name
    size = max(1, frame.size[0] * frame.size[1] * 4)
    while len(_ready) > 2 and len(_ready) * size > ROOM:
        old = bpy.data.images.get(_ready.pop(next(iter(_ready))))
        if old is not None:
            bpy.data.images.remove(old)
    img.use_view_as_render = S.transform == "SCENE"
    return img


def _drop(paths):
    """Let go of these files' images."""
    for p in paths:
        img = bpy.data.images.get(_ready.pop(p, ""))
        if img is not None:
            bpy.data.images.remove(img)


def show(seq, index):
    """Put a frame in the picture. Blender's Image Editor keeps the frames it has read, so a sequence plays."""
    S.seq, S.index, S.layers = seq, max(0, min(index, len(seq.frames) - 1)), False
    sp, frame = _space(), current()
    if OWN["on"] and frame is not None:                 # the viewer paints the picture itself
        S.live = frame.state == "rendering" or not frame.path
        _own_want()
        return redraw()
    if sp is None or frame is None:
        return redraw()
    if compare_ready():
        compare()
        return redraw()
    if S.rendering:                                    # looking back at a finished frame stops following the render
        S.live = frame.state == "rendering" or not frame.path
    if not frame.path or (frame.state == "rendering" and S.rendering):
        sp.image = bpy.data.images.get("Render Result")
    elif S.fx["on"] and not S.play and not seq.graded and FX.changed(S.fx) and _fx_preview(frame):
        pass
    elif S.filter["on"]:
        px = pixels()
        if px is not None:
            to_screen(filtered(px, S.filter), frame.size)
    else:
        img = _image_of(frame)
        if img is not None and img.source == "MOVIE":
            iu = sp.image_user
            # the Image Editor works a movie's frame out from the scene's own: the start is what picks it
            iu.frame_duration, iu.use_auto_refresh, iu.frame_offset = len(seq.frames), False, 0
            iu.frame_start = bpy.context.scene.frame_current - S.index
            sp.image = None                                # only a new image makes it read the frame again
        sp.image = img
    if S.auto:
        bpy.app.timers.register(_fit_soon, first_interval=0.02)
    if S.link and not S.rendering:
        bpy.context.scene.frame_set(frame.number)
    redraw()


def _fit_soon():
    if S.auto:
        view(bpy.ops.image.view_all, fit_view=True)
    return None


def show_layers():
    """The latest render itself, whose layers and passes can be picked."""
    sp, img = _space(), bpy.data.images.get("Render Result")
    if sp is None or img is None:
        return False
    S.layers = True
    sp.image = img
    redraw()
    return True


def load_pixels(path):
    img = bpy.data.images.load(path, check_existing=False)
    try:
        w, h = img.size
        px = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        return px.reshape(-1, 4), (w, h)
    finally:
        bpy.data.images.remove(img)


def pixels():
    frame = current()
    if frame is None or not frame.path or not os.path.exists(frame.path) or S.rendering or frame.path.lower().endswith(MOVIES):
        return None
    if S.pixels_key != frame.path:
        S.pixels, _size = load_pixels(frame.path)
        S.pixels_key = frame.path
    return S.pixels


MOVIES = (".mp4", ".mov", ".avi", ".mkv", ".webm", ".ogv", ".mpg", ".mpeg", ".m4v")


def filtered(px, f):
    """Exposure, brightness and contrast, the black and white points, saturation, gamma, the channels, invert."""
    rgb = px[:, :3] * 2.0 ** f["exposure"] + f["bright"] / 100.0
    rgb = (rgb - 0.5) * (1.0 + f["contrast"] / 100.0) + 0.5
    rgb = (rgb - f["black"]) / max(f["white"] - f["black"], 1e-5)
    lum = (rgb @ np.array((.2126, .7152, .0722), dtype=np.float32))[:, None]
    rgb = np.maximum(lum + (rgb - lum) * (1.0 + f["sat"] / 100.0), 0.0) ** (1.0 / max(f["gamma"], 0.01))
    for i, key in enumerate("rgb"):
        if not f[key]:
            rgb[:, i] = 0.0
    if f["invert"]:
        rgb = 1.0 - rgb
    return np.concatenate((rgb, px[:, 3:]), axis=1)


def to_screen(px, size):
    name = PREFIX + "picture"
    img = bpy.data.images.get(name)
    if img is None or tuple(img.size) != tuple(size):
        if img is not None:
            bpy.data.images.remove(img)
        img = bpy.data.images.new(name, size[0], size[1], alpha=True)
    img.pixels.foreach_set(px.astype(np.float32).ravel())
    img.update()
    sp = _space()
    if sp is not None:
        sp.image = None
        sp.image = img


def refresh():
    if S.seq is not None and current() is not None:
        show(S.seq, S.index)


# --- the Color tab: the look put on finished frames (viewer_fx.py) ------------------------------------------------------------
_fx = {"key": None, "want": None, "path": ""}


def _fx_key(frame):
    return frame.path, frame.number, tuple(sorted(S.fx.items()))


def _fx_preview(frame):
    """The picture with the look on it. Making it takes a moment, so it is made from a timer: while a slider moves the
    last one stays up, and only the newest settings are made."""
    if not frame.path or not os.path.exists(frame.path):
        return False
    key = _fx_key(frame)
    if _fx["key"] == key:
        _fx_put(False)
        return True
    if (_fx["key"] is None or _fx["key"][0] != frame.path) and not FX.is_movie(frame.path):
        sp = _space()                                    # another file: the original until its look is ready
        if sp is not None:
            sp.image = _image_of(frame)
    _fx["want"] = (frame, key)
    if not bpy.app.timers.is_registered(_fx_tick):
        bpy.app.timers.register(_fx_tick, first_interval=0.06)
    return True


def _fx_tick():
    want, _fx["want"] = _fx["want"], None
    if want is None or S.rendering or not S.fx["on"]:
        return None
    frame, key = want
    if current() is not frame:
        return None
    path = FX.preview_path(frame.path)
    try:                                                 # a movie's frame: its place in the movie
        FX.grade(dict(S.fx), [frame.path], [path], [frame.number], [S.seq.frames.index(frame) + 1])
    except Exception as e:                               # the original stays up; the reason goes to the tab
        S.fx_note = f"Could not show the color correction: {e}"
        print("Blenda 4D: Effects preview", e)
        redraw()
        return None
    _fx["key"], _fx["path"] = key, path
    _fx_put(True)
    return 0.01 if _fx["want"] is not None else None


def _fx_put(fresh):
    path = _fx["path"]
    if S.filter["on"]:                                   # the Filter is looked through, on top of the look
        px, size = load_pixels(path)
        to_screen(filtered(px, S.filter), size)
        return redraw()
    name = PREFIX + "look"
    img = bpy.data.images.get(name)
    if img is not None and (fresh or bpy.path.abspath(img.filepath) != path):
        bpy.data.images.remove(img)
        img = None
    if img is None:
        img = bpy.data.images.load(path, check_existing=False)
        img.name = name
    img.use_view_as_render = S.transform == "SCENE"
    sp = _space()
    if sp is not None:
        sp.image = None
        sp.image = img
    redraw()


def fx_changed():
    """A setting moved: the picture follows, and the file keeps the look."""
    S.fx_note = ""
    if FX.changed(S.fx):
        FX.build(S.fx)
    refresh()


def fx_reset():
    S.fx.clear()
    S.fx.update(FX.fresh())
    ng = bpy.data.node_groups.get(FX.GROUP)
    if ng is not None:
        bpy.data.node_groups.remove(ng)
    S.fx_note = ""
    refresh()


def fx_can_save():
    q = S.seq
    return (q is not None and not S.rendering and S.fx_job is None and FX.changed(S.fx) and not q.graded
            and any(f.state == "done" and f.path and os.path.exists(f.path) for f in q.frames))


def fx_save():
    """Every frame of the picked render through the look, then into History as a render of its own. A still or a
    sequence goes into a new folder beside it; a movie becomes '<name> graded.mp4' beside it, with its sound. The
    originals are not touched. A few frames at a time, so Blender keeps answering."""
    if not fx_can_save():
        return
    q = S.seq
    frames = [f for f in q.frames if f.state == "done" and f.path and os.path.exists(f.path)]
    movie = FX.is_movie(frames[0].path)
    if movie:                                            # its frames are graded into a folder of our own first
        folder = tempfile.mkdtemp(prefix="blenda_look_")
        todo = [(f, i + 1, os.path.join(folder, f"frame_{i + 1:06d}.png")) for i, f in enumerate(q.frames) if f in frames]
    else:
        folder = FX.graded_folder(q.folder or os.path.dirname(frames[0].path), q.name)
        try:
            os.makedirs(folder)
        except OSError as e:
            S.fx_note = f"Could not make the folder: {e}"
            return redraw()
        todo = [(f, None, FX.graded_name(f.path, folder)) for f in frames]
    out = Seq(f"{q.name} graded", os.path.dirname(frames[0].path) if movie else folder, q.fps)
    out.graded, out.kept = True, True
    S.fx_job = {"todo": todo, "done": 0, "seq": out, "fx": dict(S.fx), "folder": folder,
                "movie": frames[0].path if movie else None, "made": []}
    S.fx_note = f"Grading 0 of {len(frames)}"
    bpy.app.timers.register(_fx_save_tick, first_interval=0.01)
    redraw()


def fx_cancel():
    if S.fx_job is not None:
        S.fx_job["cancel"] = True


def _fx_save_tick():
    job = S.fx_job
    if job is None:
        return None
    if job.get("cancel") or not job["todo"]:
        return _fx_save_end(job)
    chunk, job["todo"] = job["todo"][:6 if job["movie"] else 1], job["todo"][6 if job["movie"] else 1:]
    try:                                                 # a movie is read once for a few of its frames
        FX.grade(job["fx"], [f.path for f, _p, _d in chunk], [d for _f, _p, d in chunk], [f.number for f, _p, _d in chunk],
                 [p for _f, p, _d in chunk] if job["movie"] else None)
    except Exception as e:
        S.fx_note = f"Stopped at frame {chunk[0][0].number}: {e}"
        job["todo"].clear()
        return _fx_save_end(job, failed=True)
    for f, _p, dst in chunk:
        g = Frame(f.number)
        g.path, g.state, g.saved, g.size, g.seconds = dst, "done", True, f.size, f.seconds
        job["seq"].frames.append(g)
        job["made"].append(dst)
    job["done"] += len(chunk)
    total = job["done"] + len(job["todo"])
    S.fx_note = f"Grading {job['done']} of {total}" + (" (then the movie is made)" if job["movie"] else "")
    redraw()
    return 0.001


def _movie_rate(path, fallback):
    """A movie's own frame rate (a movie clip knows it; an image does not)."""
    try:
        clip = bpy.data.movieclips.load(path, check_existing=False)
    except RuntimeError:
        return fallback
    try:
        return clip.fps or fallback
    finally:
        bpy.data.movieclips.remove(clip)


def _fx_save_end(job, failed=False):
    S.fx_job = None
    seq = job["seq"]
    if job["movie"]:                                     # the graded frames become one movie, with the sound
        whole = not failed and not job.get("cancel") and seq.frames
        if whole:
            S.fx_note = "Making the movie..."
            redraw()
            try:
                size = bpy.data.images.load(job["made"][0], check_existing=False)
                w_h = tuple(size.size)
                bpy.data.images.remove(size)
                out = FX.encode(job["made"], _movie_rate(job["movie"], seq.fps), w_h, job["movie"], FX.graded_movie(job["movie"]))
                for f in seq.frames:
                    f.path = out
                job["folder"] = out
            except Exception as e:
                S.fx_note, whole = f"Could not make the movie: {e}", False
        for path in job["made"]:                         # the frames were only on the way to the movie
            try:
                os.remove(path)
            except OSError:
                pass
        try:
            os.rmdir(job["folder"] if not whole else os.path.dirname(job["made"][0]))
        except OSError:
            pass
        if not whole:
            seq.frames.clear()
            failed = failed or bool(S.fx_note.startswith("Could not"))
    if seq.frames:
        S.seqs.append(seq)
        if not failed:
            S.fx_note = (f"Saved the graded movie as {job['folder']}" if job["movie"] else
                         f"Saved {len(seq.frames)} graded frame{'s' if len(seq.frames) > 1 else ''} to {job['folder']}")
        S.lo, S.hi = seq.frames[0].number, seq.frames[-1].number
        show(seq, 0)
        bpy.app.timers.register(_thumbs, first_interval=0.1)
    elif not failed:
        S.fx_note = "Stopped: nothing was saved"
    redraw()
    return None


def _forget_images():
    """The images made here go, so none is left in a saved file."""
    sp = _space()
    if sp is not None and sp.image is not None and sp.image.name.startswith(PREFIX):
        sp.image = None
    for img in [i for i in bpy.data.images if i.name.startswith(PREFIX)]:
        bpy.data.images.remove(img)
    _ready.clear()


# --- comparing two frames -------------------------------------------------------------------------------------------------
def _size_of(ref):
    return ref[0].frames[ref[1]].size


def compare_ready():
    return bool(S.ab and S.a and S.b and not S.rendering and _size_of(S.a) == _size_of(S.b))


def _ref_pixels(ref):
    path = ref[0].frames[ref[1]].path
    if path not in S.ab_px:
        if len(S.ab_px) >= 2:
            S.ab_px.clear()
        S.ab_px[path] = load_pixels(path)
    return S.ab_px[path]


def compare():
    """One picture made of both: A up to the line and B past it, or how much they differ."""
    if not compare_ready():
        return
    one, size = _ref_pixels(S.a)
    two = _ref_pixels(S.b)[0]
    w, h = size
    if S.diff:
        out = np.abs(one - two)
        out[:, 3] = 1.0
    else:
        pick = np.tile(np.arange(w) < int(S.line * w), h) if S.vertical else np.repeat(np.arange(h) >= int(S.line * h), w)
        out = np.where(pick[:, None], one, two)
    to_screen(out, size)


def mark(which):
    setattr(S, which, (S.seq, S.index) if current() is not None and current().path else None)
    S.ab_px.clear()
    if S.ab:
        compare()


def toggle_ab():
    S.ab = not S.ab
    if S.ab and S.a is None:
        mark("a")
    if not S.ab:
        S.diff = False
    refresh()


def swap_ab():
    S.a, S.b = S.b, S.a
    S.ab_px.clear()
    compare()


# --- playing ------------------------------------------------------------------------------------------------------------------
def fps():
    return S.rate or (S.seq.fps if S.seq else 24)


def first_last():
    if S.seq is None or not S.seq.frames:
        return 0, 0
    return S.seq.frames[0].number, S.seq.frames[-1].number


def _last_done():
    """Index of the last finished frame of the sequence (while rendering, the ones after it are not made yet)."""
    for i in range(len(S.seq.frames) - 1, -1, -1):
        if S.seq.frames[i].state == "done" and S.seq.frames[i].path:
            return i
    return -1


def _playback():
    if not S.play or S.seq is None or len(S.seq.frames) < 2 or window() is None:
        S.play = 0
        redraw()
        return None
    first = S.seq.frames[0].number
    i, low, high = S.index + S.play, S.lo - first, S.hi - first
    if S.rendering:                                     # play what is made, up to the newest finished frame
        high = min(high, _last_done())
    if i > high or i < low:
        if S.repeat == "SIMPLE":
            S.play = 0
            redraw()
            return None
        if S.repeat == "PINGPONG":
            S.play = -S.play
            i = S.index + S.play
        else:
            i = low if S.play > 0 else high
    show(S.seq, i)
    return 1.0 / max(fps(), 1)


def play(direction):
    was, S.play = S.play, 0 if S.play == direction else direction
    if S.play and not was and not bpy.app.timers.is_registered(_playback):
        bpy.app.timers.register(_playback, first_interval=0.0)
    redraw()


def go(index):
    S.play = 0
    if S.seq is not None:
        show(S.seq, index)


def set_range(end, value):
    a, b = first_last()
    value = int(min(max(value, a), b))
    if end == 0:
        S.lo = min(value, S.hi)
    else:
        S.hi = max(value, S.lo)


@bpy.app.handlers.persistent
def _scene_frame(_scene, *_a):
    """The scene went to another frame: a movie keeps showing its own."""
    if not S.rendering and not S.link and S.seq is not None and not S.seq.still and not S.play and not S.layers \
            and S.seq.frames and S.seq.frames[0].path.lower().endswith(MOVIES) and not bpy.app.is_job_running("RENDER") and window() is not None:
        show(S.seq, S.index)


# --- renders into History ----------------------------------------------------------------------------------------------------
def cache():
    if _cache_root[0] is None:
        _cache_root[0] = tempfile.mkdtemp(prefix="blenda_viewer_")
    return _cache_root[0]


def begin(scene, first, last, keep, seq=None):
    """Right before a render starts. keep: Blender writes to the scene's own output path; else to this session's files."""
    S.play = 0
    if seq is None:
        name = bpy.path.display_name_from_filepath(bpy.data.filepath) or scene.name
        folder = os.path.join(cache(), f"{len(S.seqs):04d}_{int(time.time())}")
        os.makedirs(folder, exist_ok=True)
        seq = Seq(name, folder, int(round(scene.render.fps / max(scene.render.fps_base, 1e-6))))
        seq.kept, seq.rendered = keep, True
        try:
            from . import render_settings
            seq.settings = render_settings.capture(scene)
        except (AttributeError, RuntimeError):
            pass
        S.seqs.append(seq)
        S.lo = first
    S.seq, S.index, S.rendering, S.layers, S.ab = seq, max(0, len(seq.frames) - 1), True, False, False
    S.live = True
    S.hi, S.goal, S.resume = last, last, None
    S.restore_path = None
    if not keep:
        S.restore_path = scene.render.filepath
        scene.render.filepath = os.path.join(seq.folder, "f")
    prefs = bpy.context.preferences.view
    S.keep_display = prefs.render_display_type
    prefs.render_display_type = "NONE"                     # the render shows here, not in a window of Blender's
    for h, fn in (("render_pre", _on_pre), ("render_write", _on_write), ("render_complete", _on_end), ("render_cancel", _on_cancel)):
        hs = getattr(bpy.app.handlers, h)
        if fn not in hs:
            hs.append(fn)
    OWN["on"] = _own_fits(scene)
    open_docked(bpy.context)
    if OWN["on"]:
        _own_begin()
    sp = _space()
    if sp is not None:
        sp.image = bpy.data.images.get("Render Result")
    if not bpy.app.timers.is_registered(_drain):
        bpy.app.timers.register(_drain, first_interval=0.1, persistent=True)


def failed():
    """The render did not start."""
    S.queue.append(("end", 0, time.time(), None))


# the next three run on the render's own thread: no Blender data is touched there
@bpy.app.handlers.persistent
def _on_pre(scene, *_a):
    if S.rendering:
        S.queue.append(("pre", scene.frame_current, time.time(), None))


@bpy.app.handlers.persistent
def _on_write(scene, *_a):
    if S.rendering:
        r = scene.render
        S.queue.append(("post", scene.frame_current, time.time(),
                        (r.frame_path(frame=scene.frame_current), bpy.path.abspath(r.filepath) + r.file_extension, bpy.path.abspath(r.filepath))))


@bpy.app.handlers.persistent
def _on_end(*_a):
    if S.rendering:
        S.queue.append(("end", 0, time.time(), None))


@bpy.app.handlers.persistent
def _on_cancel(*_a):
    if S.rendering:
        S.queue.append(("end", 0, time.time(), "cancel"))


def _keep_result(seq):
    """A render that wrote no file (Blender's F12, Shift+R, Ctrl+R, Render Selection, a script) is kept from Blender's
    Render Result in this session's files, so every picture rendered goes into History (Joseph, Dec 5)."""
    last = seq.frames[-1] if seq.frames else None
    if last is not None and last.state == "done" and last.path:
        return
    img = bpy.data.images.get("Render Result")
    if img is None:
        return
    scene = bpy.context.scene
    r = scene.render
    if last is None:                                       # the render began before the viewer was following it
        last = Frame(scene.frame_current)
        last.size = (r.resolution_x * r.resolution_percentage // 100, r.resolution_y * r.resolution_percentage // 100)
        seq.frames.append(last)
    ims, fmt = r.image_settings, r.image_settings.file_format
    if r.is_movie_format:                                  # one picture: a movie format has no still to write
        ims.file_format = "PNG"
    path = os.path.join(seq.folder, "f%04d%s" % (last.number, r.file_extension))
    try:
        img.save_render(path, scene=scene)
    except RuntimeError as e:
        print("Blenda 4D: Render Viewer could not keep the render", e)
    finally:
        ims.file_format = fmt
    if os.path.isfile(path):
        last.path, last.state, last.saved = path, "done", False
        last.seconds = time.time() - last.seconds if last.seconds else 0.0
        S.goal = last.number                               # a still: nothing more to render later
        if len(seq.frames) == 1:
            seq.kept = False                               # a file of this session's, not the user's own


def _drain():
    while S.queue:
        kind, number, now, paths = S.queue.pop(0)
        seq = S.seq if S.rendering else None
        if seq is None or seq not in S.seqs:
            continue
        if kind == "pre":
            if seq.frames and seq.frames[-1].state == "rendering" and seq.frames[-1].number == number:
                continue
            frame = Frame(number)
            frame.seconds = now
            r = bpy.context.scene.render
            frame.size = (r.resolution_x * r.resolution_percentage // 100, r.resolution_y * r.resolution_percentage // 100)
            seq.frames.append(frame)
            if S.live:
                S.index = len(seq.frames) - 1
        elif kind == "post" and seq.frames:
            f = seq.frames[-1]
            f.path = next((p for p in paths if os.path.isfile(p)), "")
            f.state, f.seconds, f.saved = "done", now - f.seconds, seq.kept
            if OWN["on"]:
                _own_want()
        elif kind == "end":
            if paths != "cancel":
                _keep_result(seq)
            _ended(seq)
            return None
    if S.rendering and S.live:
        sp = _space()
        if sp is not None and (sp.image is None or sp.image.type != "RENDER_RESULT"):
            sp.image = bpy.data.images.get("Render Result")
            bpy.app.timers.register(_fit_soon, first_interval=0.05)
        redraw()
    return 0.1


def _ended(seq):
    S.rendering = False
    _own_end()
    scene = bpy.context.scene
    if S.span:
        scene.frame_start, scene.frame_end = S.span
        S.span = None
    if S.restore_path is not None:
        scene.render.filepath, S.restore_path = S.restore_path, None
    if S.keep_display:
        bpy.context.preferences.view.render_display_type, S.keep_display = S.keep_display, None
    movie = next((f.path for f in seq.frames if f.path.lower().endswith(MOVIES)), None)
    for f in seq.frames:
        f.path = movie or f.path
    seq.frames[:] = [f for f in seq.frames if f.state == "done" and f.path]
    if not seq.frames:
        S.seqs.remove(seq)
        S.seq, S.index = (S.seqs[-1], 0) if S.seqs else (None, 0)
        redraw()
        return
    S.lo, S.hi = seq.frames[0].number, seq.frames[-1].number
    S.resume = (seq, seq.frames[-1].number + 1, S.goal) if not movie and seq.frames[-1].number < S.goal else None
    _drop([f.path for f in seq.frames])
    S.pixels_key = None
    show(seq, len(seq.frames) - 1)
    bpy.app.timers.register(_thumbs, first_interval=0.1)


def _thumbs():
    """The small pictures, after the render: reading images while one runs can crash Blender."""
    if S.rendering or bpy.app.is_job_running("RENDER"):
        return None
    f = next((f for q in S.seqs for f in q.frames if f.thumb is None and f.path and not f.path.lower().endswith(MOVIES)
              and os.path.exists(f.path)), None)
    if f is None:
        return None
    try:
        px, f.size = load_pixels(f.path)
    except RuntimeError:
        f.thumb = np.zeros((1, 1, 4), dtype=np.float32)
        return 0.01
    w, h = f.size
    step = max(1, w // 128)
    grid = px.reshape(h, w, 4)[::step, ::step].copy()
    grid[..., 3] = 1.0
    f.thumb = grid.astype(np.float32)
    redraw()
    return 0.01


def resume():
    """Go on with a render that was stopped: the frames that were never made, into the same folder."""
    if S.resume is None or S.rendering:
        return
    seq, first, last = S.resume
    scene = bpy.context.scene
    S.span = (scene.frame_start, scene.frame_end)
    begin(scene, first, last, seq.kept, seq)
    scene.frame_start, scene.frame_end = first, last
    main = next((w for w in bpy.context.window_manager.windows if roles.areas(w.screen, "OBJECTS")), bpy.context.window)
    from . import render_tokens
    render_tokens.expand_for_render(scene)                   # resolve the $tokens before the render starts
    try:
        with bpy.context.temp_override(window=main):
            bpy.ops.render.render("INVOKE_DEFAULT", animation=True)
    except RuntimeError:
        failed()
        render_tokens.restore_after_render(scene)            # the render never started; put the tokens back


def add_file(path):
    """An image, or the numbered sequence it belongs to, or a movie, into History."""
    folder, name = os.path.split(path)
    found = [(0, path)]
    m = re.match(r"(.*?)(\d+)(\.\w+)$", name)
    if m and not path.lower().endswith(MOVIES):
        head, digits, ext = m.groups()
        hits = (re.fullmatch(re.escape(head) + r"(\d{%d})" % len(digits) + re.escape(ext), f) for f in os.listdir(folder))
        numbered = sorted((int(h.group(1)), os.path.join(folder, h.group(0))) for h in hits if h)
        if len(numbered) > 1:
            found = numbered
    rate = bpy.context.scene.render.fps
    seq = Seq(os.path.splitext(name)[0], folder, rate)
    if path.lower().endswith(MOVIES):
        img = bpy.data.images.load(path, check_existing=False)
        found = [(i + 1, path) for i in range(max(1, img.frame_duration))]
        size = tuple(img.size)
        bpy.data.images.remove(img)
    else:
        size = load_pixels(found[0][1])[1]
    for number, file in found:
        f = Frame(number)
        f.path, f.state, f.saved, f.size = file, "done", True, size
        seq.frames.append(f)
    S.seqs.append(seq)
    S.lo, S.hi = seq.frames[0].number, seq.frames[-1].number
    show(seq, 0)
    bpy.app.timers.register(_thumbs, first_interval=0.1)


def remove_frame(seq, index):
    """Take one frame out of History. A file kept for the session only goes with it; a file you saved stays."""
    if len(seq.frames) < 2 or seq.frames[0].path.lower().endswith(MOVIES):
        return remove([seq])
    f = seq.frames.pop(index)
    _drop([f.path])
    if not seq.kept and _cache_root[0] and f.path.startswith(_cache_root[0]):
        try:
            os.remove(f.path)
        except OSError:
            pass
    S.a, S.b, S.ab = None, None, False                     # A and B name frames by their place
    S.ab_px.clear()
    S.lo, S.hi = seq.frames[0].number, seq.frames[-1].number
    show(seq, min(index, len(seq.frames) - 1))


def delete_files(seq):
    """Delete a render's files from disk and take it out of History: only a render made here, never pictures that
    were opened from a file. Rows of other renders that showed the same files go too (renders written to the same
    folder share them). Gives the number of files deleted."""
    if not seq.rendered:
        return 0
    paths = {f.path for f in seq.frames}
    _drop(paths)
    gone = 0
    for path in paths:
        try:
            os.remove(path)
            gone += 1
        except OSError:
            pass
    for q in S.seqs:
        q.frames[:] = [f for f in q.frames if f.path not in paths]
    S.a, S.b, S.ab = None, None, False
    S.ab_px.clear()
    remove([q for q in S.seqs if not q.frames])
    return gone


def remove(seqs):
    """Take renders out of History. Files kept for the session go with them; files you saved stay."""
    for q in list(seqs):
        _drop([f.path for f in q.frames])
        if not q.kept and _cache_root[0] and q.folder.startswith(_cache_root[0]):
            shutil.rmtree(q.folder, ignore_errors=True)
        if q in S.seqs:
            S.seqs.remove(q)
        for k in ("a", "b"):
            if getattr(S, k) and getattr(S, k)[0] is q:
                setattr(S, k, None)
    if S.seq not in S.seqs:
        S.seq, S.index = (S.seqs[-1], 0) if S.seqs else (None, 0)
    sp = _space()
    if S.seq is not None:
        show(S.seq, S.index)
    elif sp is not None:
        sp.image = None
    redraw()


# --- while a GPU engine renders -----------------------------------------------------------------------------------------------
# A render made on the graphics card keeps Blender's drawing of pictures and viewports waiting until each frame is
# done: with an Image Editor on screen the whole window stands still for most of the render, and frames cannot play.
# So for these engines the picture's area is an Info editor that the viewer paints itself (viewer_ui._draw_own): the
# finished frames are read from their files on another thread and shown as textures. When the render ends the Image
# Editor is back, with all it can do.
GPU_ENGINES = ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT", "BLENDER_WORKBENCH")
OWN_ROOM = 3.0e8              # bytes of textures kept ready to play; the frames past that are read again
OWN = {"on": False, "want": None, "shown": None, "jobs": [], "ready": {}, "tex": OrderedDict(), "bad": set(), "thread": None}


def _own_fits(scene):
    r = scene.render
    if bpy.app.background or r.engine not in GPU_ENGINES or r.is_movie_format:
        return False
    try:
        import OpenImageIO  # noqa: F401                    # comes with Blender; reads a file without touching Blender's data
    except ImportError:
        return False
    return True


def _own_begin():
    OWN.update(want=None, shown=None, jobs=[])
    for key in ("ready", "tex", "bad"):
        OWN[key].clear()
    if OWN["thread"] is None or not OWN["thread"].is_alive():
        OWN["thread"] = threading.Thread(target=_own_read, daemon=True)
        OWN["thread"].start()
    _dress(editor())
    if not bpy.app.timers.is_registered(_own_tick):
        bpy.app.timers.register(_own_tick, first_interval=0.05)


def _own_take(area):
    """The picture's area becomes the one the viewer paints."""
    area.type = "INFO"
    area.spaces.active.show_region_header = False


def _own_end():
    """The Image Editor is back in the picture's area, however the render ended (also in a file saved meanwhile)."""
    OWN.update(on=False, want=None, shown=None, jobs=[])
    for key in ("ready", "tex"):
        OWN[key].clear()
    area = editor()
    if area is not None and area.type == "INFO":
        area.type = "IMAGE_EDITOR"
        _dress(area)


def _own_want():
    """Which finished frame the picture shows (the one picked, or the newest while it follows the render). The reader
    takes that one first, then the frames that play next."""
    seq, f = S.seq, current()
    if S.live or f is None or f.state != "done" or not f.path:
        i = _last_done()
        f = seq.frames[i] if i >= 0 else None
    if f is None:
        return
    jobs = [f.path]
    if S.play and not S.live:
        ahead = seq.frames[S.index + 1:S.index + 9] if S.play > 0 else seq.frames[max(S.index - 8, 0):S.index][::-1]
        jobs += [x.path for x in ahead if x.state == "done" and x.path]
    for path in [p for p in list(OWN["ready"]) if p not in jobs]:
        OWN["ready"].pop(path, None)
    OWN["want"], OWN["jobs"] = f.path, jobs


def _own_tick():
    """The frame asked for has been read: the picture is drawn again."""
    if not OWN["on"]:
        return None
    area = editor() if OWN["want"] in OWN["ready"] else None
    if area is not None:
        area.tag_redraw()
    return 0.03


def _read_file(oiio, path):
    """A file's pixels as they show on screen: rows from the bottom, four channels, 0 to 1."""
    inp = oiio.ImageInput.open(path)
    if inp is None:
        raise OSError(path)
    try:
        spec = inp.spec()
        n = min(spec.nchannels, 4)
        whole = str(spec.format) in ("uint8", "uint16")        # saved the way it shows; a float file is scene light
        px = inp.read_image(0, 0, 0, n, "uint8" if whole else "float")
    finally:
        inp.close()
    px = np.asarray(px, dtype=np.float32).reshape(spec.height, spec.width, n)
    if whole:
        px /= 255.0
    else:
        px[..., :3] = np.clip(px[..., :3], 0.0, 1.0) ** (1.0 / 2.2)
    if n < 4:
        out = np.ones((spec.height, spec.width, 4), dtype=np.float32)
        out[..., :3] = px[..., :3] if n == 3 else px[..., :1]
        px = out
    return np.ascontiguousarray(px[::-1])


def _own_read():
    """On a thread of its own: files are read, nothing of Blender's is touched."""
    import OpenImageIO as oiio
    while OWN["on"]:
        path = next((p for p in list(OWN["jobs"]) if p not in OWN["tex"] and p not in OWN["ready"] and p not in OWN["bad"]), None)
        if path is None or (len(OWN["ready"]) >= 4 and path != OWN["want"]):
            time.sleep(0.02)
            continue
        try:
            OWN["ready"][path] = _read_file(oiio, path)
        except Exception:                                  # a file this cannot read: the frame shows when the render ends
            OWN["bad"].add(path)


# --- files ---------------------------------------------------------------------------------------------------------------------
@bpy.app.handlers.persistent
def _before_save(*_a):
    _forget_images()


@bpy.app.handlers.persistent
def _after_save(*_a):
    if window() is not None and not S.rendering:
        refresh()


@bpy.app.handlers.persistent
def _loaded(*_a):
    """Another file: History stays, its images are read again when they are shown."""
    S.play, S.four, S.pixels_key, S.ab = 0, False, None, False
    _ready.clear()
    S.fx.clear()
    S.fx.update(FX.load_settings())                    # the look kept in this file, or none
    _fx["key"] = None
    bpy.app.timers.register(_own_end, first_interval=0.1)      # a file saved while the viewer painted the picture


_outside = []


@bpy.app.handlers.persistent
def _on_init(scene, *_a):
    """A render Blenda did not start (Blender's own F12 or Ctrl+F12, a script, another add-on): the Render Viewer
    follows it too. This may run on the render's thread, so the viewer is set up from a timer on the main one."""
    if not S.rendering and not _outside:
        _outside.append((scene.name, scene.frame_current, scene.frame_start, scene.frame_end))
        bpy.app.timers.register(_adopt, first_interval=0.0)


def _adopt():
    if not _outside:
        return None
    name, now, first, last = _outside.pop()
    _outside.clear()
    scene = bpy.data.scenes.get(name)
    if scene is None or S.rendering:
        return None
    try:
        begin(scene, now, last, keep=True)            # Blender writes where the scene says: nothing is moved
    except Exception as e:
        print("Blenda 4D: Render Viewer could not follow the render", e)
        return None
    if not bpy.app.is_job_running("RENDER"):          # a script's render that held Blender until done: it has ended
        S.queue.append(("end", 0, time.time(), None))
    return None


_kept_display = [None]


def own_render_display(on):
    """In Blenda mode every render shows in the Render Viewer only: Blender's own render window is switched off (its
    preference set to Keep User Interface) so it never opens, even for F12 or a script's render. Closing that window
    once it is open is no answer: closing it cancels the render. Back in Blender mode the preference returns."""
    v = bpy.context.preferences.view
    if on:
        from . import prefs_memory
        kept = prefs_memory.original(v, "render_display_type", v.render_display_type, "NONE")
        if kept != "NONE":
            _kept_display[0] = kept
        v.render_display_type = "NONE"
    else:
        if v.render_display_type == "NONE":
            v.render_display_type = _kept_display[0] or "WINDOW"
        _kept_display[0] = None


HANDLERS = (("render_init", _on_init), ("save_pre", _before_save), ("save_post", _after_save), ("load_post", _loaded), ("frame_change_post", _scene_frame))


def register():
    for name, fn in HANDLERS:
        h = getattr(bpy.app.handlers, name)
        if fn not in h:
            h.append(fn)
    from . import viewer_ui
    viewer_ui.register()


def unregister():
    from . import viewer_ui
    viewer_ui.unregister()
    for name, fn in HANDLERS + (("render_pre", _on_pre), ("render_write", _on_write), ("render_complete", _on_end), ("render_cancel", _on_cancel)):
        h = getattr(bpy.app.handlers, name)
        if fn in h:
            h.remove(fn)
    _own_end()
    for t in (_playback, _drain, _thumbs, _own_tick, _fx_tick, _fx_save_tick):
        if bpy.app.timers.is_registered(t):
            bpy.app.timers.unregister(t)
    if S.keep_display:
        bpy.context.preferences.view.render_display_type = S.keep_display
    win = window()
    if win is not None:
        if docked(win):                                    # Blenda is being turned off: its layout goes with it
            _forget_images()
        else:
            close_window()
    S.__init__()
    if _cache_root[0]:
        shutil.rmtree(_cache_root[0], ignore_errors=True)
        _cache_root[0] = None
