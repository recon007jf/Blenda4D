# SPDX-License-Identifier: GPL-3.0-or-later
"""Render tokens: "$"-prefixed text variables in the render file path.

A token is a name that starts with "$" and stands for a piece of scene data - the project
file's name, the camera, the frame range, the date ... - replaced when a render starts.
Tokens work anywhere in the Save page's File field (Render Settings): type them into the
path or the name and they expand at render time. The part of the path before the last
slash becomes folders, and missing folders are created. After the render the field shows
the tokens again, so the same path renders again with fresh values.

The Tokens button beside the File field lists every token with what it stands for; picking
one adds it to the field. $layerstate stands for the picked state's name in the Layer
States Manager, so a render path can carry the layer state's name into the file name.

The frame, the date and the time are taken once, when the whole render starts; an
animation therefore gives every frame the same date and time. The $version number steps
up with every render that uses it; the count lives on the scene, so it survives saving.
"""
import os
import re
from datetime import datetime

import bpy


def _safe(value):
    """A token's text made fit for a file or folder name."""
    out = "".join("_" if c in '\\/:*?"<>|' else c for c in str(value))
    out = out.strip().rstrip(".")
    return out if out else "None"


def _t_project(scene, now):
    """The project file's name, without its extension."""
    name = os.path.basename(bpy.data.filepath)
    return os.path.splitext(name)[0] if name else "Untitled"


def _t_scene(scene, now):
    """The scene being rendered."""
    return scene.name


def _t_camera(scene, now):
    cam = scene.camera
    return cam.name if cam else "None"


def _t_setting(scene, now):
    """The render setting in use, by its name."""
    sets = getattr(scene, "b4d_rsets", None)
    i = getattr(scene, "b4d_rs_index", -1)
    if sets is not None and 0 <= i < len(sets):
        return sets[i].name
    return "None"


def _t_size(scene, now):
    rd = scene.render
    pct = rd.resolution_percentage / 100.0
    return "%dx%d" % (int(rd.resolution_x * pct), int(rd.resolution_y * pct))


def _t_frame(scene, now):
    return str(scene.frame_current)


def _t_frames(scene, now):
    return "%d-%d" % (scene.frame_start, scene.frame_end)


def _t_fps(scene, now):
    rd = scene.render
    fps = rd.fps / rd.fps_base if rd.fps_base else rd.fps
    return "%g" % fps


def _t_version(scene, now):
    """A number that steps up with every render that uses it, for versioned output.
    The count lives on the scene, so it survives saving and reopening the file."""
    n = int(scene.get("b4d_tok_version", 0)) + 1
    scene["b4d_tok_version"] = n
    return "%02d" % n


def _t_layerstate(scene, now):
    """The picked state's name in the Layer States Manager."""
    states = getattr(scene, "b4d_layer_states", None)
    if states:
        for st in states:
            if st.picked:
                return st.name
    return "None"


def _t_year(scene, now):
    return "%04d" % now.year


def _t_month(scene, now):
    return "%02d" % now.month


def _t_day(scene, now):
    return "%02d" % now.day


def _t_hour(scene, now):
    return "%02d" % now.hour


def _t_minute(scene, now):
    return "%02d" % now.minute


def _t_second(scene, now):
    return "%02d" % now.second


# (token, group, what it stands for, resolver)
TOKENS = (
    ("project", "Project", "the project file's name", _t_project),
    ("scene", "Project", "the scene being rendered", _t_scene),
    ("camera", "Project", "the render camera", _t_camera),
    ("setting", "Project", "the render setting in use", _t_setting),
    ("size", "Render", "the image's width and height", _t_size),
    ("frame", "Render", "the frame being rendered", _t_frame),
    ("frames", "Render", "the frame range, from and to", _t_frames),
    ("fps", "Render", "the frame rate", _t_fps),
    ("version", "Render", "a number that steps up with every render", _t_version),
    ("layerstate", "Layer States", "the picked state's name", _t_layerstate),
    ("year", "Date and time", "the year, four digits", _t_year),
    ("month", "Date and time", "the month, two digits", _t_month),
    ("day", "Date and time", "the day of the month, two digits", _t_day),
    ("hour", "Date and time", "the hour, two digits", _t_hour),
    ("minute", "Date and time", "the minute, two digits", _t_minute),
    ("second", "Date and time", "the second, two digits", _t_second),
)

_BY_NAME = {t: fn for t, _g, _what, fn in TOKENS}
# longest first, so a longer name is never cut short by a shorter one that starts with it
_ORDER = sorted(_BY_NAME, key=len, reverse=True)
_RE = re.compile(r"\$(" + "|".join(re.escape(n) for n in _ORDER) + r")")


def expand(text, scene):
    """The text with every known token replaced by what it stands for. A $name that is
    not a token stays as it is, so a typo shows instead of vanishing. A token used twice
    stands for the same thing twice, so one path never grows two different values."""
    now = datetime.now()
    made = {}

    def sub(match):
        name = match.group(1)
        if name not in made:
            made[name] = _safe(_BY_NAME[name](scene, now))
        return made[name]

    return _RE.sub(sub, text)


def _make_dirs(path):
    """The folders the path needs, created. A folder that cannot be made is left to the
    render's own error, so a read-only place never stops a render twice."""
    try:
        folder = os.path.dirname(bpy.path.abspath(path))
        if folder and not os.path.isdir(folder):
            os.makedirs(folder, exist_ok=True)
    except OSError:
        pass


# --- the render hooks ------------------------------------------------------------------------------------------
_saved = []   # (scene, the token text) of the render under way, so the field shows tokens again after


def expand_for_render(scene):
    """Resolve the tokens in the scene's file path and make the folders it needs. The render
    entry points call this themselves just before they render, so a still takes its expanded
    path; the render_init handler is the safety net for the other ways a render starts (an
    animation, or a script). It runs once for the whole render, so every frame of an animation
    lands in the same expanded path. The token text is kept, and restore_after_render() puts
    it back once the render is done."""
    path = scene.render.filepath
    if not path or "$" not in path or not _RE.search(path):
        return None
    _saved.append((scene, path))
    scene.render.filepath = expand(path, scene)
    _make_dirs(scene.render.filepath)
    return scene.render.filepath


def restore_after_render(scene):
    """Put the token text back in the scene's file path once the render is done."""
    for i in range(len(_saved) - 1, -1, -1):
        if _saved[i][0] == scene:
            scene.render.filepath = _saved[i][1]
            _saved.pop(i)
            break


@bpy.app.handlers.persistent
def _before(scene, *args):
    expand_for_render(scene)


@bpy.app.handlers.persistent
def _after(scene, *args):
    restore_after_render(scene)


# --- the UI ---------------------------------------------------------------------------------------------------
class BLENDA4D_OT_render_token_insert(bpy.types.Operator):
    """Add a render token to the render file path"""
    bl_idname = "blenda4d.render_token_insert"
    bl_label = "Insert Render Token"
    bl_options = {"REGISTER", "UNDO"}

    token: bpy.props.StringProperty(name="Token", default="")

    @classmethod
    def poll(cls, context):
        return context.scene is not None

    def execute(self, context):
        path = context.scene.render.filepath
        context.scene.render.filepath = path + "$" + self.token if path else "$" + self.token
        return {"FINISHED"}


class BLENDA4D_MT_render_tokens(bpy.types.Menu):
    bl_label = "Render Tokens"

    def draw(self, context):
        layout = self.layout
        last_group = None
        for token, group, what, _fn in TOKENS:
            if group != last_group:
                if last_group is not None:
                    layout.separator(type="LINE")
                layout.label(text=group)
                last_group = group
            item = layout.operator("blenda4d.render_token_insert",
                                   text="$%s - %s" % (token, what))
            item.token = token


classes = (BLENDA4D_OT_render_token_insert, BLENDA4D_MT_render_tokens)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    # render_init and render_complete fire once per render; render_pre and render_post fire per frame, and
    # putting the tokens back between frames would expand again for the next one: $version would step per
    # frame and the time tokens would change mid-render
    if _before not in bpy.app.handlers.render_init:
        bpy.app.handlers.render_init.append(_before)
    for handlers in (bpy.app.handlers.render_complete, bpy.app.handlers.render_cancel):
        if _after not in handlers:
            handlers.append(_after)


def unregister():
    if _before in bpy.app.handlers.render_init:
        bpy.app.handlers.render_init.remove(_before)
    for handlers in (bpy.app.handlers.render_complete, bpy.app.handlers.render_cancel):
        if _after in handlers:
            handlers.remove(_after)
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
