# SPDX-License-Identifier: GPL-3.0-or-later
"""The Render Viewer's Color tab: color correction on finished renders, a still or a whole sequence, and a few lens
effects on top.

Everything is Blender's own compositor. The settings build a compositor node group, "Blenda Look", kept in the file,
so plain Blender opens and edits it like any other. Frames are put through it by a small scene that only composites:
nothing is rendered again, and the originals are never changed. A graded copy goes into a folder beside them."""

import json
import math
import os
import re
import tempfile

import bpy

GROUP = "Blenda Look"
SCENE = ".Blenda Look"
PINCUSHION_ZOOM = 0.9           # how far a pincushion is zoomed so its pulled-in edges leave no gap           # made for each pass and removed after it

# the color rows: label, key, lowest, highest, default, unit
COLOR = (("Exposure", "exposure", -3.0, 3.0, 0.0, ""), ("Brightness", "bright", -100.0, 100.0, 0.0, "%"),
         ("Contrast", "contrast", -100.0, 100.0, 0.0, "%"), ("Saturation", "sat", 0.0, 200.0, 100.0, "%"),
         ("Hue", "hue", -180.0, 180.0, 0.0, "°"), ("Temperature", "temp", -100.0, 100.0, 0.0, "%"),
         ("Tint", "tint", -100.0, 100.0, 0.0, "%"), ("Shadows", "lift", -100.0, 100.0, 0.0, "%"),
         ("Midtones", "gamma", -100.0, 100.0, 0.0, "%"), ("Highlights", "gain", -100.0, 100.0, 0.0, "%"))

# the effects: label, key, tooltip, and its rows (label, key, lowest, highest, default, unit), shown once it is on
EFFECTS = (
    ("Bloom", "bloom", "A soft spread of light around the bright parts",
     (("Amount", "bloom_amount", 0.0, 300.0, 100.0, "%"), ("Size", "bloom_size", 0.0, 100.0, 50.0, "%"),
      ("Threshold", "bloom_threshold", 0.0, 2.0, 0.8, ""))),
    ("Glow", "glow", "A wide haze of light around the bright parts",
     (("Amount", "glow_amount", 0.0, 300.0, 100.0, "%"), ("Size", "glow_size", 0.0, 100.0, 50.0, "%"),
      ("Threshold", "glow_threshold", 0.0, 2.0, 0.8, ""))),
    ("Streaks", "streaks", "Star streaks from the brightest points",
     (("Amount", "streaks_amount", 0.0, 300.0, 100.0, "%"), ("Streaks", "streaks_count", 2.0, 16.0, 4.0, "#"),
      ("Angle", "streaks_angle", 0.0, 180.0, 0.0, "°"), ("Threshold", "streaks_threshold", 0.0, 2.0, 0.8, ""))),
    ("Chromatic Aberration", "ca", "Color fringes toward the edges, like a real lens",
     (("Amount", "ca_amount", 0.0, 100.0, 30.0, "%"),)),
    ("Lens Distortion", "lens", "Barrel (more than 0) or pincushion (less than 0) bending of the picture",
     (("Amount", "lens_amount", -100.0, 100.0, 20.0, "%"),)),
    ("Vignette", "vignette", "Darker corners",
     (("Amount", "vignette_amount", 0.0, 100.0, 40.0, "%"), ("Softness", "vignette_soft", 0.0, 100.0, 50.0, "%"))),
    ("Film Grain", "grain", "Fine noise that changes every frame",
     (("Amount", "grain_amount", 0.0, 100.0, 20.0, "%"),)),
    ("Sharpen", "sharpen", "Crisper edges",
     (("Amount", "sharpen_amount", 0.0, 100.0, 30.0, "%"),)),
)

DEFAULTS = {"on": False}
DEFAULTS.update({key: d for _l, key, _a, _b, d, _u in COLOR})
for _l, key, _t, rows in EFFECTS:
    DEFAULTS[key] = False
    DEFAULTS.update({k: d for _l2, k, _a, _b, d, _u in rows})

RENDER_HANDLERS = ("render_init", "render_pre", "render_post", "render_write", "render_complete", "render_cancel", "render_stats")


def fresh():
    return dict(DEFAULTS)


def changed(fx):
    """Does this look do anything?"""
    return any(fx[k] != DEFAULTS[k] for _l, k, *_r in COLOR) or any(fx[k] for _l, k, _t, _r in EFFECTS)


# --- the node group ---------------------------------------------------------------------------------------------------
def _new(ng, kind, x, **inputs):
    n = ng.nodes.new(kind)
    n.location = (x, 0)
    for name, value in inputs.items():
        n.inputs[name.replace("_", " ")].default_value = value
    return n


class _Chain:
    """The nodes one after another: each takes the picture from the one before."""
    def __init__(self, ng, last):
        self.ng, self.last, self.x = ng, last, 0

    def add(self, kind, socket=0, **inputs):
        n = _new(self.ng, kind, self.x, **inputs)
        self.ng.links.new(self.last, n.inputs[socket])
        self.last = next(o for o in n.outputs if o.enabled and o.type == "RGBA") if kind == "ShaderNodeMix" else n.outputs[0]
        self.x += 200
        return n

    def side(self, kind, dy=-300, **attrs):
        n = self.ng.nodes.new(kind)
        n.location = (self.x, dy)
        for k, v in attrs.items():
            setattr(n, k, v)
        return n


def _mix(c, blend, factor, b_socket):
    """Lay b over the picture: a Mix node in color mode."""
    n = c.ng.nodes.new("ShaderNodeMix")
    n.data_type, n.blend_type = "RGBA", blend
    n.location = (c.x, 0)
    n.inputs[0].default_value = factor
    c.ng.links.new(c.last, n.inputs[6])
    c.ng.links.new(b_socket, n.inputs[7])
    c.last = n.outputs[2]
    c.x += 200
    return n


def build(fx, frame=None):
    """The look as a compositor node group, made afresh from the settings: Image in, Image out. The grain follows the
    scene's frame; a pass over finished frames gives each its own number instead (frame)."""
    ng = bpy.data.node_groups.get(GROUP)
    if ng is None or ng.bl_idname != "CompositorNodeTree":
        ng = bpy.data.node_groups.new(GROUP, "CompositorNodeTree")
    ng.use_fake_user = True                     # kept in the file, so the look comes back and plain Blender can use it
    ng.nodes.clear()
    if not ng.interface.items_tree:
        ng.interface.new_socket("Image", in_out="INPUT", socket_type="NodeSocketColor")
        ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    ng["blenda_fx"] = json.dumps(fx)
    gin = ng.nodes.new("NodeGroupInput")
    gin.location = (-200, 0)
    c = _Chain(ng, gin.outputs[0])
    if fx["exposure"]:
        c.add("CompositorNodeExposure", Exposure=fx["exposure"])
    if fx["temp"] or fx["tint"]:
        n = c.add("CompositorNodeColorBalance", Type="White Point")
        n.inputs["Input Temperature"].default_value = 6500.0 * 1.5 ** (fx["temp"] / 100.0)
        n.inputs["Input Tint"].default_value = 10.0 + 0.3 * fx["tint"]
        n.inputs["Output Temperature"].default_value, n.inputs["Output Tint"].default_value = 6500.0, 10.0
    if fx["lift"] or fx["gamma"] or fx["gain"]:
        n = c.add("CompositorNodeColorBalance", Type="Lift/Gamma/Gain")
        n.inputs["Base Lift"].default_value = fx["lift"] / 400.0
        n.inputs["Base Gamma"].default_value = 2.0 ** (fx["gamma"] / 100.0)
        n.inputs["Base Gain"].default_value = 2.0 ** (fx["gain"] / 100.0)
    if fx["contrast"]:                  # turned around middle gray, as a colorist does: the blacks and whites spread
        k = 2.0 ** (fx["contrast"] / 100.0)
        n = c.add("CompositorNodeColorBalance", Type="Offset/Power/Slope (ASC-CDL)")
        n.inputs["Base Slope"].default_value = 0.18 ** ((1.0 - k) / k)
        n.inputs["Base Power"].default_value = k
    if fx["bright"]:                    # the middle lifted or lowered, black and white stay where they are
        n = c.add("CompositorNodeColorBalance", Type="Offset/Power/Slope (ASC-CDL)")
        n.inputs["Base Power"].default_value = 2.0 ** (-fx["bright"] / 100.0)
    if fx["sat"] != 100.0 or fx["hue"]:
        c.add("CompositorNodeHueSat", Hue=0.5 + fx["hue"] / 360.0, Saturation=fx["sat"] / 100.0)
    for key, kind in (("glow", "Fog Glow"), ("bloom", "Bloom"), ("streaks", "Streaks")):
        if fx[key]:
            n = c.add("CompositorNodeGlare", Type=kind, Quality="High", Threshold=fx[key + "_threshold"],
                      Strength=fx[key + "_amount"] / 100.0)
            if key == "streaks":
                n.inputs["Streaks"].default_value = int(round(fx["streaks_count"]))
                n.inputs["Streaks Angle"].default_value = math.radians(fx["streaks_angle"])
            else:
                n.inputs["Size"].default_value = fx[key + "_size"] / 100.0
    if fx["lens"] or fx["ca"]:
        c.add("CompositorNodeLensdist", Distortion=(fx["lens_amount"] * 0.003 if fx["lens"] else 0.0),
              Dispersion=(fx["ca_amount"] * 0.001 if fx["ca"] else 0.0), Fit=True)
        if fx["lens"] and fx["lens_amount"] < 0:   # Fit fills only for barrel: pincushion pulls the edges in, so zoom
            k = 1.0 - fx["lens_amount"] * 0.003 * PINCUSHION_ZOOM
            c.add("CompositorNodeScale", Type="Relative", X=k, Y=k)
    if fx["vignette"]:                  # the distance from the middle, eased toward the corners, darkens the picture
        coords = c.side("CompositorNodeImageCoordinates")
        ng.links.new(c.last, coords.inputs[0])
        length = c.side("ShaderNodeVectorMath", -450, operation="LENGTH")
        ng.links.new(coords.outputs["Normalized"], length.inputs[0])
        ramp = c.side("ShaderNodeMapRange", -600, interpolation_type="SMOOTHSTEP")
        soft = fx["vignette_soft"] / 100.0
        ramp.inputs["From Min"].default_value = 1.2 - 0.9 * soft
        ramp.inputs["From Max"].default_value = 1.45
        ramp.inputs["To Min"].default_value = 1.0
        ramp.inputs["To Max"].default_value = 1.0 - fx["vignette_amount"] / 100.0
        ng.links.new(length.outputs["Value"], ramp.inputs["Value"])
        _mix(c, "MULTIPLY", 1.0, ramp.outputs[0])
    if fx["sharpen"]:
        c.add("CompositorNodeFilter", Type="Diamond Sharpen", Factor=fx["sharpen_amount"] / 100.0)
    if fx["grain"]:                     # white noise on every pixel, new each frame, laid over the picture
        coords = c.side("CompositorNodeImageCoordinates")
        ng.links.new(c.last, coords.inputs[0])
        noise = c.side("ShaderNodeTexWhiteNoise", -600, noise_dimensions="4D")
        ng.links.new(coords.outputs["Pixel"], noise.inputs["Vector"])
        if frame is None:
            ng.links.new(c.side("CompositorNodeSceneTime", -450).outputs["Frame"], noise.inputs["W"])
        else:
            noise.inputs["W"].default_value = float(frame)
        _mix(c, "OVERLAY", fx["grain_amount"] / 250.0, noise.outputs["Value"])
    out = ng.nodes.new("NodeGroupOutput")
    out.location = (c.x + 200, 0)
    ng.links.new(c.last, out.inputs[0])
    return ng


def load_settings():
    """The look kept in the file, if there is one."""
    ng = bpy.data.node_groups.get(GROUP)
    try:
        saved = json.loads(ng["blenda_fx"]) if ng is not None and "blenda_fx" in ng else None
    except (ValueError, TypeError):
        saved = None
    fx = fresh()
    if isinstance(saved, dict):
        fx.update({k: v for k, v in saved.items() if k in fx})
    return fx


# --- putting frames through it ----------------------------------------------------------------------------------------
def _scene(display_referred, scene):
    post = bpy.data.scenes.get(SCENE) or bpy.data.scenes.new(SCENE)
    post.render.resolution_percentage = 100
    post.render.use_compositing, post.render.use_sequencer = True, False
    vs = post.view_settings
    if display_referred:                              # a PNG or JPEG already has its look: it goes out as it came in
        post.display_settings.display_device = scene.display_settings.display_device
        vs.view_transform, vs.look, vs.exposure, vs.gamma = "Standard", "None", 0.0, 1.0
    else:                                             # an EXR keeps its light values: the transform is only for showing
        post.display_settings.display_device = scene.display_settings.display_device
        vs.view_transform, vs.look = scene.view_settings.view_transform, scene.view_settings.look
    return post


def _wrapper(ng, img):
    """The post scene's own tree: the frame's image into the look, the look out."""
    top = bpy.data.node_groups.get(".Blenda Look Pass")
    if top is None:
        top = bpy.data.node_groups.new(".Blenda Look Pass", "CompositorNodeTree")
        top.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    top.nodes.clear()
    src = top.nodes.new("CompositorNodeImage")
    src.image = img
    grp = top.nodes.new("CompositorNodeGroup")
    grp.node_tree = ng
    out = top.nodes.new("NodeGroupOutput")
    top.links.new(src.outputs["Image"], grp.inputs[0])
    top.links.new(grp.outputs[0], out.inputs[0])
    return top


def _format(post, path, deep):
    ext = os.path.splitext(path)[1].lower()
    r = post.render.image_settings
    if ext == ".exr":
        r.file_format, r.color_depth, r.exr_codec = "OPEN_EXR", "32", "ZIP"
    elif ext in (".jpg", ".jpeg"):
        r.file_format, r.quality = "JPEG", 95
    elif ext in (".tif", ".tiff"):
        r.file_format, r.color_depth = "TIFF", "16" if deep else "8"
    else:
        r.file_format, r.color_mode, r.color_depth = "PNG", "RGBA", "16" if deep else "8"
    return {"OPEN_EXR": ".exr", "JPEG": ".jpg", "TIFF": ".tif"}.get(r.file_format, ".png")


MOVIES = (".mp4", ".mov", ".avi", ".mkv", ".webm", ".ogv", ".mpg", ".mpeg", ".m4v")


def is_movie(path):
    return path.lower().endswith(MOVIES)


class _Held:
    """Render handlers (the viewer's own, the sky's, the render settings') held back while a pass runs, so it is never
    mistaken for a real render."""
    def __enter__(self):
        self.held = {name: list(getattr(bpy.app.handlers, name)) for name in RENDER_HANDLERS}
        for name in RENDER_HANDLERS:
            getattr(bpy.app.handlers, name).clear()

    def __exit__(self, *_a):
        for name, fns in self.held.items():
            h = getattr(bpy.app.handlers, name)
            h.clear()
            h.extend(fns)


def grade(fx, sources, outputs, numbers, positions=None):
    """Put each source frame through the look and write it where outputs says. A movie's frame is picked by its
    position in the movie (positions, from 1); a source used again is read once."""
    scene = bpy.context.scene
    display_referred = not sources[0].lower().endswith(".exr")
    ng = build(fx)
    post = _scene(display_referred, scene)
    images, made = {}, []
    try:
        with _Held():
            for i, (src, dst, number) in enumerate(zip(sources, outputs, numbers)):
                img = images.get(src)
                if img is None:
                    img = images[src] = bpy.data.images.load(src, check_existing=False)
                    img.name = ".viewer look source"
                movie = img.source == "MOVIE"
                if fx["grain"]:
                    ng = build(fx, number)
                top = _wrapper(ng, img)
                post.frame_current = now = scene.frame_current
                if movie:                                # the movie starts at the frame the scene is on, offset to
                    node = next(n for n in top.nodes if n.bl_idname == "CompositorNodeImage")   # the one wanted
                    node.frame_duration, node.frame_start = max(1, img.frame_duration), now
                    node.frame_offset, node.use_auto_refresh = (positions[i] if positions else number) - 1, True
                post.compositing_node_group = top
                post.render.resolution_x, post.render.resolution_y = img.size
                _format(post, dst, img.is_float)         # a 16-bit PNG or TIFF stays 16-bit
                post.render.filepath = dst
                post.render.use_file_extension = False
                bpy.ops.render.render(write_still=True, scene=post.name)
                made.append(dst)
    finally:
        for img in images.values():
            bpy.data.images.remove(img)
        top = bpy.data.node_groups.get(".Blenda Look Pass")
        if top is not None:
            bpy.data.node_groups.remove(top)
        bpy.data.scenes.remove(post)
        if fx["grain"]:
            build(fx)                                    # the file keeps the look that follows the frame
    return made


def encode(frames, fps, size, sound, out):
    """Graded frames back into a movie (H.264 MP4), with the original movie's sound when it has one."""
    enc = bpy.data.scenes.new(".Blenda Look Movie")
    try:
        r = enc.render
        r.resolution_x, r.resolution_y, r.resolution_percentage = size[0], size[1], 100
        whole = round(fps)
        r.fps, r.fps_base = (whole, 1.0) if abs(fps - whole) < 1e-3 else (round(fps * 1.001), 1.001)
        r.use_compositing, r.use_sequencer = False, True
        enc.view_settings.view_transform, enc.view_settings.look = "Standard", "None"
        enc.frame_start, enc.frame_end = 1, len(frames)
        se = enc.sequence_editor_create()
        strip = se.strips.new_image("graded", frames[0], 1, 1)
        for f in frames[1:]:
            strip.elements.append(os.path.basename(f))
        audio = False
        if sound:
            try:
                se.strips.new_sound("sound", sound, 2, 1)
                audio = True
            except (RuntimeError, TypeError):           # a movie without sound
                pass
        im = r.image_settings
        im.media_type = "VIDEO"
        ff = r.ffmpeg
        ff.format, ff.codec, ff.constant_rate_factor, ff.ffmpeg_preset = "MPEG4", "H264", "HIGH", "GOOD"
        ff.audio_codec = "AAC" if audio else "NONE"
        if audio:
            ff.audio_bitrate = 256
        r.filepath, r.use_file_extension = out, False
        with _Held():
            bpy.ops.render.render(animation=True, scene=enc.name)
    finally:
        bpy.data.scenes.remove(enc)
    return out


def graded_movie(src):
    """'<name> graded.mp4' beside the movie, never a file that is there already."""
    folder, name = os.path.split(src)
    base = os.path.join(folder, f"{os.path.splitext(name)[0]} graded")
    path, n = base + ".mp4", 2
    while os.path.exists(path):
        path, n = f"{base} {n}.mp4", n + 1
    return path


def preview_path(src):
    ext = ".exr" if src.lower().endswith(".exr") else ".png"            # a movie's frame is shown as a PNG
    return os.path.join(tempfile.gettempdir(), f"blenda_look_preview{ext}")


def graded_folder(folder, name):
    """A new folder beside the originals, never one that is there already."""
    base = os.path.join(folder, f"{name} graded")
    path, n = base, 2
    while os.path.exists(path):
        path, n = f"{base} {n}", n + 1
    return path


def graded_name(src, folder):
    stem, ext = os.path.splitext(os.path.basename(src))
    if ext.lower() not in (".exr", ".png", ".jpg", ".jpeg", ".tif", ".tiff"):
        ext = ".png"
    return os.path.join(folder, f"{stem}{ext}")


def frame_number(path, fallback):
    m = re.search(r"(\d+)\.\w+$", os.path.basename(path))
    return int(m.group(1)) if m else fallback
