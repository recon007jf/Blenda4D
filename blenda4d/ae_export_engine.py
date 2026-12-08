# SPDX-License-Identifier: GPL-3.0-or-later
"""Export to After Effects, the working part: reads a scene and writes one After Effects script (.jsx).

Run in After Effects (File > Scripts > Run Script File...) the script makes a composition that matches the render:
the same size, pixel shape, frame rate and length; the rendered images at the bottom; each render pass above them as
a layer of its own, switched off until wanted; a 3D camera that moves as the scene's camera does; the scene's lights;
and a 3D null (or a solid) for every object that carries an External Compositing tag, so layers put in After Effects
sit in the shot. The script stands alone: After Effects needs nothing from Blender or Blenda to run it.

This module uses only Blender itself (no other part of Blenda), so a Blender started in the background can run it
(ae_export_job.py). ae_export.py is the part people see: the menu entries, the dialog and the tag.

How a scene becomes After Effects numbers follows Blender's own extension "Export: Adobe After Effects (.jsx)"
(io_export_after_effects, GPL-2.0-or-later, (c) 2011-2018 Bartek Skorupa, 2020-2024 Les Fees Speciales): which axis
goes where, 100 pixels to a scene unit, the camera's lens as After Effects' zoom, and one key per frame. Where this
file differs from it:
  - the rotation is taken from the object's rotation matrix turned into After Effects' axes (the same angles as the
    extension's "minus 90 degrees on X" rule, without going through Euler angles twice);
  - a camera whose sensor fits the picture's height uses the height alone for its zoom: non-square pixels make the
    picture wider, not taller;
  - layer settings are reached by After Effects' internal names, so the script also runs in an After Effects that
    is not in English.

Passes: a multi-pass image as Blender saves it holds every pass in one file. split_passes() writes each pass to an
image sequence of its own, and each kind of Cryptomatte to one file with its name, key and name list as the
Cryptomatte standard lays them out, because After Effects reads one picture per file reliably and its Cryptomatte
effect looks for exactly that layout."""
import json
import math
import os
import re

import bpy
from mathutils import Matrix

SCALE = 100.0                 # After Effects pixels to one scene unit
VERSION = 1
SKIP_PASSES = ("Noisy ", "Denoising ")          # a denoiser's working images: no use in a composite
DATA_MARK = ("/*B4D-DATA-BEGIN*/", "/*B4D-DATA-END*/")

# After Effects looks along +Z with +Y down; Blender's cameras and lights look along -Z with +Y up
TO_AE = Matrix(((1, 0, 0), (0, 0, -1), (0, 1, 0)))          # world: x stays, AE's y is -z, AE's z is y
LOCAL = Matrix(((1, 0, 0), (0, -1, 0), (0, 0, -1)))         # the layer's own axes: y and z turned over
LIGHT_TYPES = {"POINT": "POINT", "SUN": "PARALLEL", "SPOT": "SPOT", "AREA": "SPOT"}


# --- the tag's settings (registered by ae_export.py, or by the background job) ------------------------------------
class BLENDA4D_ExternalCompositing(bpy.types.PropertyGroup):
    on: bpy.props.BoolProperty()
    layer: bpy.props.EnumProperty(
        name="Layer", default="NULL", options=set(),
        items=[("NULL", "Null", "A 3D null at the object's place: parent or copy layers to it"),
               ("SOLID", "Solid", "A flat coloured 3D layer at the object's place, lying in the object's own X and "
                                  "Y: swap it for footage in After Effects")])
    size_x: bpy.props.FloatProperty(name="Width", default=2.0, min=0.001, soft_max=100.0, subtype="DISTANCE",
                                    options=set(), description="The solid's width, in scene units")
    size_y: bpy.props.FloatProperty(name="Height", default=2.0, min=0.001, soft_max=100.0, subtype="DISTANCE",
                                    options=set(), description="The solid's height, in scene units")
    color: bpy.props.FloatVectorProperty(name="Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                         default=(1.0, 0.45, 0.1), options=set(),
                                         description="The solid's colour in After Effects")
    children: bpy.props.BoolProperty(name="Children", default=False, options=set(),
                                     description="Every object under this one gets a null in After Effects too")


def register_props():
    if not hasattr(bpy.types.Object, "b4d_extcomp"):
        bpy.utils.register_class(BLENDA4D_ExternalCompositing)
        bpy.types.Object.b4d_extcomp = bpy.props.PointerProperty(type=BLENDA4D_ExternalCompositing)


def unregister_props():
    if hasattr(bpy.types.Object, "b4d_extcomp"):
        del bpy.types.Object.b4d_extcomp
        bpy.utils.unregister_class(BLENDA4D_ExternalCompositing)


def tag(ob):
    t = getattr(ob, "b4d_extcomp", None)
    return t if t is not None and t.on else None


def tagged(scene):
    """[(object, its tag or None for a child that comes along)], in the scene's order, each object once."""
    out, seen = [], set()
    for ob in scene.objects:
        t = tag(ob)
        if t is None:
            continue
        if ob.name not in seen:
            seen.add(ob.name)
            out.append((ob, t))
        if t.children:
            for kid in ob.children_recursive:
                if kid.name not in seen and tag(kid) is None and kid.name in scene.objects:
                    seen.add(kid.name)
                    out.append((kid, None))
    return out


# --- the composition ---------------------------------------------------------------------------------------------
def comp_of(scene, frames, fps=None, name=""):
    rd = scene.render
    w = max(1, rd.resolution_x * rd.resolution_percentage // 100)
    h = max(1, rd.resolution_y * rd.resolution_percentage // 100)
    fps = fps or rd.fps / rd.fps_base
    step = frames[1] - frames[0] if len(frames) > 1 else 1
    return {"name": name or scene.name, "width": w, "height": h,
            "par": round(rd.pixel_aspect_x / rd.pixel_aspect_y, 6), "fps": round(fps, 6),
            "first": frames[0], "last": frames[-1], "step": step, "frames": len(frames),
            "duration": round((frames[-1] - frames[0] + step) / fps, 6), "start": round(frames[0] / fps, 6)}


# --- a scene's numbers as After Effects' -----------------------------------------------------------------------
def position(loc, comp, scale=SCALE):
    """A point of the scene in the composition: its middle is the scene's origin, y runs down, z away."""
    return (loc.x * scale / comp["par"] + comp["width"] / 2.0, -loc.z * scale + comp["height"] / 2.0, loc.y * scale)


def orientation(rot):
    """A rotation matrix of the scene as After Effects' Orientation, in degrees. After Effects turns a layer about
    Z first, then Y, then X; mathutils calls that order 'ZYX'."""
    e = (TO_AE @ rot @ LOCAL).to_euler("ZYX")
    return tuple(math.degrees(a) % 360.0 for a in e)


def transform(matrix, comp, scale=SCALE):
    loc, rot, scl = matrix.decompose()
    return position(loc, comp, scale), orientation(rot.to_matrix()), tuple(abs(s) * 100.0 for s in scl)


def zoom(cam, comp):
    """After Effects' Zoom: how far, in pixels, the camera stands from a picture that exactly fills its view.
    lens / sensor = zoom / picture, measured along the side the sensor is fitted to."""
    wide = comp["width"] * comp["par"] >= comp["height"]
    if cam.sensor_fit == "VERTICAL":
        return cam.lens * comp["height"] / cam.sensor_height
    if cam.sensor_fit == "AUTO" and not wide:
        return cam.lens * comp["height"] / cam.sensor_width
    return cam.lens * comp["width"] * comp["par"] / cam.sensor_width


# --- reading the scene, frame by frame -----------------------------------------------------------------------------
def _track(values, digits):
    """Static when it never changes ({"v": value}), else one key for every frame ({"k": [values]})."""
    rounded = [[round(c, digits) for c in v] if isinstance(v, (tuple, list)) else round(v, digits) for v in values]
    if all(r == rounded[0] for r in rounded):
        return {"v": rounded[0]}
    return {"k": rounded}


def _unique(name, used):
    base = name or "Layer"
    n, i = base, 2
    while n in used:
        n, i = f"{base} {i}", i + 1
    used.add(n)
    return n


def sample(scene, frames, comp, camera=True, lights=True, nulls=True, scale=SCALE, progress=None):
    """The camera, the lights and the tagged objects at every frame, as After Effects' numbers."""
    notes, problems = [], []
    targets = tagged(scene) if nulls else []
    lamps = [ob for ob in scene.objects if ob.type == "LIGHT" and not ob.hide_render] if lights else []
    cam_rows = {"position": [], "orientation": [], "zoom": []}
    cam_names, cam_flags = [], set()
    null_rows = [{"position": [], "orientation": [], "scale": []} for _ in targets]
    lamp_rows = [{"position": [], "orientation": [], "energy": [], "color": [], "cone": [], "feather": []} for _ in lamps]
    keep = scene.frame_current
    try:
        for i, f in enumerate(frames):
            scene.frame_set(f)
            dg = bpy.context.evaluated_depsgraph_get()
            if camera and scene.camera is not None:
                ob = scene.camera.evaluated_get(dg)
                p, o, _s = transform(ob.matrix_world, comp, scale)
                cam_rows["position"].append(p)
                cam_rows["orientation"].append(o)
                cam_rows["zoom"].append(zoom(ob.data, comp))
                if scene.camera.name not in cam_names:
                    cam_names.append(scene.camera.name)
                if ob.data.type != "PERSP":
                    cam_flags.add("ortho")
                if abs(ob.data.shift_x) > 1e-6 or abs(ob.data.shift_y) > 1e-6:
                    cam_flags.add("shift")
            for rows, (ob, _t) in zip(null_rows, targets):
                p, o, s = transform(ob.evaluated_get(dg).matrix_world, comp, scale)
                rows["position"].append(p)
                rows["orientation"].append(o)
                rows["scale"].append(s)
            for rows, ob in zip(lamp_rows, lamps):
                ev = ob.evaluated_get(dg)
                p, o, _s = transform(ev.matrix_world, comp, scale)
                rows["position"].append(p)
                rows["orientation"].append(o)
                rows["energy"].append(ev.data.energy)
                rows["color"].append(tuple(ev.data.color))
                spot = ev.data.type == "SPOT"
                rows["cone"].append(math.degrees(ev.data.spot_size) if spot else 180.0)
                rows["feather"].append(ev.data.spot_blend * 100.0 if spot else 100.0)
            if progress:
                progress((i + 1) / len(frames))
    finally:
        scene.frame_set(keep)

    out = {"camera": None, "lights": [], "nulls": [], "notes": notes, "problems": problems}
    used = set()
    if camera and scene.camera is None:
        problems.append("The scene has no camera: the composition has none either.")
    elif camera and len(cam_rows["position"]) == len(frames):
        out["camera"] = {"name": _unique(cam_names[0] if len(cam_names) == 1 else "Camera", used),
                         "position": _track(cam_rows["position"], 3),
                         "orientation": _track(cam_rows["orientation"], 4), "zoom": _track(cam_rows["zoom"], 3)}
        if len(cam_names) > 1:
            notes.append("The scene cuts between cameras (" + ", ".join(cam_names) + "): After Effects gets one "
                         "camera that follows the cuts.")
        if "ortho" in cam_flags:
            problems.append("The camera is not a perspective camera. After Effects has only perspective cameras, "
                            "so layers there will not line up.")
        if "shift" in cam_flags:
            problems.append("The camera's lens shift is not carried over: After Effects cameras have none, so "
                            "layers there will sit off by the shift.")
    for rows, ob in zip(lamp_rows, lamps):
        top = max(rows["energy"]) or 1.0
        kind = LIGHT_TYPES.get(ob.data.type, "POINT")
        lamp = {"name": _unique(ob.name, used), "type": kind, "position": _track(rows["position"], 3),
                "intensity": _track([100.0 * e / top for e in rows["energy"]], 2), "color": _track(rows["color"], 4)}
        if kind != "POINT":
            lamp["orientation"] = _track(rows["orientation"], 4)
        if kind == "SPOT":
            lamp["cone"], lamp["feather"] = _track(rows["cone"], 3), _track(rows["feather"], 2)
        out["lights"].append(lamp)
    if any(ob.data.type == "AREA" for ob in lamps):
        notes.append("After Effects has no area lights: each one is a spot light with the widest cone, at the "
                     "same place and pointing the same way.")
    for rows, (ob, t) in zip(null_rows, targets):
        solid = t is not None and t.layer == "SOLID"
        item = {"name": _unique(ob.name, used), "kind": "solid" if solid else "null",
                "position": _track(rows["position"], 3), "orientation": _track(rows["orientation"], 4),
                "scale": _track(rows["scale"], 3)}
        if solid:
            item["width"] = max(1, round(t.size_x * scale))
            item["height"] = max(1, round(t.size_y * scale))
            item["color"] = [round(c, 4) for c in t.color]
        out["nulls"].append(item)
    return out


# --- the rendered images -----------------------------------------------------------------------------------------
MOVIES = {"FFMPEG", "AVI_JPEG", "AVI_RAW"}


def is_movie(scene):
    fmt = scene.render.image_settings
    return getattr(fmt, "media_type", "") == "VIDEO" or fmt.file_format in MOVIES


def beauty_files(scene, frames):
    """{frame: path} of the images the scene's own output path gives, or {first frame: the movie file}."""
    if is_movie(scene):
        keep = scene.frame_start, scene.frame_end
        try:
            scene.frame_start, scene.frame_end = frames[0], frames[-1]
            return {frames[0]: bpy.path.abspath(scene.render.frame_path(frame=frames[0]))}
        finally:
            scene.frame_start, scene.frame_end = keep
    return {f: bpy.path.abspath(scene.render.frame_path(frame=f)) for f in frames}


def multipass_files(base, frames):
    """{frame: path} of the Render Queue's multi-pass images (its Multi-Pass path, then the frame, then .exr)."""
    if not base:
        return {}
    base = bpy.path.abspath(base)
    return {f: f"{base}{f:04d}.exr" for f in frames}


def _oiio():
    try:
        import OpenImageIO
        return OpenImageIO
    except ImportError:
        return None


def _mm3(data, seed=0):
    """MurmurHash3, 32 bit: the Cryptomatte standard names each matte by the first 7 hex digits of its name's hash."""
    m = 0xFFFFFFFF
    h, n = seed, len(data)
    for i in range(0, n - n % 4, 4):
        k = int.from_bytes(data[i:i + 4], "little") * 0xCC9E2D51 & m
        k = ((k << 15) | (k >> 17)) & m
        h ^= k * 0x1B873593 & m
        h = ((h << 13) | (h >> 19)) & m
        h = (h * 5 + 0xE6546B64) & m
    k = 0
    tail = data[n - n % 4:]
    for i, b in enumerate(tail):
        k |= b << (8 * i)
    if tail:
        k = k * 0xCC9E2D51 & m
        k = ((k << 15) | (k >> 17)) & m
        h ^= k * 0x1B873593 & m
    h ^= n
    h ^= h >> 16
    h = h * 0x85EBCA6B & m
    h ^= h >> 13
    h = h * 0xC2B2AE35 & m
    return h ^ (h >> 16)


def crypto_key(name):
    return "%08x" % _mm3(name.encode("utf-8"))


def read_parts(path):
    """What a multi-pass EXR holds: ([{"layer", "pass", "channels": [suffix], "half", "pixels": H x W x C floats,
    "space"}], {attribute: value}). Blender writes one part for each pass, named "View Layer.Pass"; a file from
    elsewhere that keeps every pass in one part is taken apart by its channel names."""
    oiio = _oiio()
    inp = oiio.ImageInput.open(path)
    if inp is None:
        raise OSError(oiio.geterror() or f"{path} could not be read")
    parts, attrs = [], {}
    sub = 0
    try:
        while True:
            spec = inp.spec()
            names = list(spec.channelnames)
            pixels = inp.read_image(sub, 0, 0, spec.nchannels, "float")
            for p in spec.extra_attribs:
                attrs.setdefault(p.name, p.value)
            groups = {}
            for i, n in enumerate(names):
                head, _dot, tail = n.rpartition(".")
                groups.setdefault(head, []).append((tail, i))
            for head, chans in groups.items():
                layer, _dot, pas = head.rpartition(".")
                if not head:                           # plain R, G, B, A with no pass name: the finished picture
                    layer, pas = "", "Combined"
                parts.append({"layer": layer, "pass": pas or head, "channels": [c for c, _i in chans],
                              "half": str(spec.format) == "half",
                              "space": spec.getattribute("oiio:ColorSpace") or "",
                              "width": spec.width, "height": spec.height,
                              "pixels": pixels[:, :, [i for _c, i in chans]]})
            sub += 1
            if not inp.seek_subimage(sub, 0):
                break
    finally:
        inp.close()
    return parts, attrs


ORDER = {"R": 0, "G": 1, "B": 2, "A": 3, "X": 0, "Y": 1, "Z": 2, "W": 3, "U": 0, "V": 1}


def _as_picture(part):
    """A pass's channels as a picture After Effects shows: one channel is grey (Y), more are R, G, B and A in the
    pass's own order (X, Y, Z of a normal become R, G, B)."""
    chans = [c.upper() for c in part["channels"]]
    if len(chans) == 1:
        return ["Y"], [0]
    if set(chans) == {"U", "V", "A"}:                  # a UV pass: U, V and the object's coverage
        return ["R", "G", "B"], [chans.index("U"), chans.index("V"), chans.index("A")]
    order = sorted(range(len(chans)), key=lambda i: ORDER.get(chans[i], 9))
    return ["R", "G", "B", "A"][:len(chans)], order


def _write_exr(path, names, pixels, half, attrs):
    oiio = _oiio()
    h, w, c = pixels.shape
    spec = oiio.ImageSpec(w, h, c, oiio.FLOAT)
    spec.channelnames = tuple(names)
    spec.channelformats = tuple(oiio.HALF if hf else oiio.FLOAT for hf in half)
    spec.attribute("compression", "zip")
    for k, v in attrs.items():
        spec.attribute(k, v)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp.exr"
    out = oiio.ImageOutput.create(tmp)
    if out is None or not out.open(tmp, spec):
        raise OSError(oiio.geterror() or f"{path} could not be written")
    import numpy
    ok = out.write_image(numpy.ascontiguousarray(pixels, dtype=numpy.float32))
    why = "" if ok else out.geterror()
    out.close()
    if not ok:
        raise OSError(f"{path} could not be written: {why}")
    os.replace(tmp, path)


def _file_name(text):
    return re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_") or "pass"


CRYPTO = re.compile(r"^(Crypto.*?)(\d\d)$")


def split_passes(sources, folder, stem, keep_combined=False, progress=None):
    """Write every pass of the multi-pass images in `sources` ({frame: path}) to an image sequence of its own under
    `folder`. Returns [{"name", "kind": "pass" | "crypto" | "beauty", "files": {frame: path}}] in the file's order.
    A frame whose passes are already written, and newer than the multi-pass image, is not written again."""
    import numpy
    found, order = {}, []
    todo = sorted(f for f, p in sources.items() if os.path.exists(p))
    for n, f in enumerate(todo):
        src = sources[f]
        parts, attrs = None, None
        layers = None
        index_path = os.path.join(folder, f".{stem}_{f:04d}.json")       # what this frame held, for the next export
        if os.path.exists(index_path) and os.path.getmtime(index_path) >= os.path.getmtime(src):
            try:
                with open(index_path) as fh:
                    cached = json.load(fh)
                if all(os.path.exists(os.path.join(folder, e["file"])) for e in cached):
                    for e in cached:
                        key = (e["name"], e["kind"])
                        if key not in found:
                            found[key] = {}
                            order.append(key)
                        found[key][f] = os.path.join(folder, e["file"])
                    if progress:
                        progress((n + 1) / len(todo))
                    continue
            except (OSError, ValueError, KeyError):
                pass
        parts, attrs = read_parts(src)
        layers = sorted({p["layer"] for p in parts})
        written = []

        def put(name, kind, names, pixels, half, extra):
            rel = os.path.join(_file_name(name), f"{stem}_{_file_name(name)}_{f:04d}.exr")
            _write_exr(os.path.join(folder, rel), names, pixels, half, extra)
            key = (name, kind)
            if key not in found:
                found[key] = {}
                order.append(key)
            found[key][f] = os.path.join(folder, rel)
            written.append({"name": name, "kind": kind, "file": rel})

        def label(part, pas=None):
            pas = pas or part["pass"]
            return f"{part['layer']} {pas}" if len(layers) > 1 and part["layer"] else pas

        combined = {p["layer"]: p for p in parts if p["pass"] == "Combined"}
        cryptos = {}
        for part in parts:
            if part["pass"].startswith(SKIP_PASSES):
                continue
            m = CRYPTO.match(part["pass"])
            if m:
                cryptos.setdefault((part["layer"], m.group(1)), []).append(part)
                continue
            if part["pass"] == "Combined" and not keep_combined:
                continue
            names, pick = _as_picture(part)
            space = {"oiio:ColorSpace": part["space"]} if part["space"] else {}
            put(label(part), "beauty" if part["pass"] == "Combined" else "pass", names, part["pixels"][:, :, pick],
                [part["half"]] * len(names), space)
        for (layer, kind), ranks in cryptos.items():
            # one file for each kind of Cryptomatte: the finished picture as R, G, B, A, then every rank's four
            # channels as "<kind>00.R" ..., and the kind's name, hash and name list under its own key
            ranks.sort(key=lambda p: p["pass"])
            old_name = f"{layer}.{kind}" if layer else kind
            old_key = next((k.split("/")[1] for k, v in attrs.items()
                            if k.startswith("cryptomatte/") and k.endswith("/name") and v == old_name), None)
            names, planes, half = [], [], []
            base = combined.get(layer)
            if base is not None:
                bn, pick = _as_picture(base)
                names += bn
                planes.append(base["pixels"][:, :, pick])
                half += [base["half"]] * len(bn)
            for part in ranks:
                chans = [c.upper() for c in part["channels"]]
                pick = sorted(range(len(chans)), key=lambda i: ORDER.get(chans[i], 9))
                names += [f"{part['pass']}.{'RGBA'[i]}" for i in range(len(pick))]
                planes.append(part["pixels"][:, :, pick])
                half += [False] * len(pick)                  # the ids are whole 32 bit numbers: never halved
            extra = {}
            key = crypto_key(kind)[:7]
            for field in ("hash", "conversion", "manifest", "manif_file"):
                v = attrs.get(f"cryptomatte/{old_key}/{field}") if old_key else None
                if v is not None:
                    extra[f"cryptomatte/{key}/{field}"] = v
            extra.setdefault(f"cryptomatte/{key}/hash", "MurmurHash3_32")
            extra.setdefault(f"cryptomatte/{key}/conversion", "uint32_to_float32")
            extra[f"cryptomatte/{key}/name"] = kind
            shown = {"CryptoObject": "Cryptomatte Object", "CryptoMaterial": "Cryptomatte Material",
                     "CryptoAsset": "Cryptomatte Asset"}.get(kind, kind)
            put(f"{layer} {shown}" if len(layers) > 1 and layer else shown, "crypto", names,
                numpy.concatenate(planes, axis=2), half, extra)
        os.makedirs(folder, exist_ok=True)
        with open(index_path, "w") as fh:
            json.dump(written, fh)
        if progress:
            progress((n + 1) / len(todo))
    return [{"name": name, "kind": kind, "files": found[(name, kind)]} for name, kind in order]


def has_passes(path):
    """Whether an image is a multi-pass EXR (more in it than the finished picture)."""
    oiio = _oiio()
    if oiio is None or not path.lower().endswith(".exr") or not os.path.exists(path):
        return False
    inp = oiio.ImageInput.open(path)
    if inp is None:
        return False
    try:
        if inp.seek_subimage(1, 0):
            return True
        inp.seek_subimage(0, 0)
        return any(n.count(".") >= 1 for n in inp.spec().channelnames)
    finally:
        inp.close()


# --- putting the passes back together ----------------------------------------------------------------------------
def rebuild_recipe(names):
    """How the light passes add up to the finished picture, when they are all there: for diffuse, glossy and
    transmission, (direct + indirect) x colour; then volume light, emission and the environment added on top.
    None when the passes that carry most of the picture (diffuse and glossy light and colour) are missing."""
    have = set(names)
    groups = []
    for label in ("Diffuse", "Glossy", "Transmission"):
        direct, indirect, color = f"{label} Direct", f"{label} Indirect", f"{label} Color"
        if direct in have and color in have:
            groups.append({"name": label, "direct": direct, "indirect": indirect if indirect in have else None,
                           "color": color})
    if {g["name"] for g in groups} < {"Diffuse", "Glossy"}:
        return None
    adds = [n for n in ("Volume Direct", "Volume Indirect", "Emission", "Environment") if n in have]
    return {"groups": groups, "adds": adds}


# --- footage as the script names it --------------------------------------------------------------------------------
def _footage(name, kind, files, frames, jsx_dir, fps, step, visible, movie=False):
    have = sorted(f for f, p in files.items() if os.path.exists(p))
    first = files[have[0]] if have else files[min(files)]
    try:
        rel = os.path.relpath(first, jsx_dir).replace(os.sep, "/")
    except ValueError:                                # another drive (Windows): only the full path
        rel = ""
    ext = os.path.splitext(first)[1].lower()
    return {"name": name, "kind": kind, "rel": rel, "abs": first.replace(os.sep, "/"),
            "sequence": not movie and len(files) > 1, "alphabetical": step > 1,
            "fps": round(fps / step, 6), "visible": visible,
            "alpha": "premultiplied" if ext == ".exr" else "straight",
            "found": len(have), "expected": len(files),
            "start": round((have[0] - frames[0]) / fps, 6) if have and not movie else 0.0}


# --- the script ------------------------------------------------------------------------------------------------
def export(scene, path, frames, fps=None, name="", multipass="", camera=True, lights=True, nulls=True,
           footage=True, passes=True, scale=SCALE, progress=None):
    """Write the After Effects script to `path`. Returns what went into it:
    {"path", "comp", "footage": [...], "camera", "lights", "nulls", "notes": [...], "problems": [...]}. The notes go
    into the script's closing message; the problems are the ones that mean the result is not what was asked for."""
    path = bpy.path.abspath(path)
    if not path.lower().endswith(".jsx"):
        path += ".jsx"
    jsx_dir = os.path.dirname(path)
    stem = os.path.splitext(os.path.basename(path))[0]
    frames = list(frames)
    comp = comp_of(scene, frames, fps, name or stem)
    fps = comp["fps"]

    def part(a, b):
        return (lambda t: progress(a + (b - a) * t)) if progress else None

    data = sample(scene, frames, comp, camera, lights, nulls, scale, part(0.0, 0.3))
    notes, problems = data["notes"], data["problems"]
    rd = scene.render
    if rd.use_border and rd.use_crop_to_border:
        problems.append("The render is cropped to a render region: the images are smaller than the composition.")
    items, rebuild = [], None
    if footage:
        movie = is_movie(scene)
        beauty = beauty_files(scene, frames)
        sources = {}
        if passes and not movie:
            sources = multipass_files(multipass, frames)
            if not any(os.path.exists(p) for p in sources.values()):
                first = next((p for p in beauty.values() if os.path.exists(p)), "")
                sources = beauty if has_passes(first) else {}
        split = []
        own_beauty = bool(sources) and sources is beauty         # the render itself is the multi-pass image
        if sources:
            if _oiio() is None:
                problems.append("This Blender cannot read EXR parts (no OpenImageIO): the passes were left out.")
            else:
                split = split_passes(sources, os.path.join(jsx_dir, stem + "_passes"), stem,
                                     keep_combined=own_beauty, progress=part(0.3, 1.0))
        if own_beauty and any(s["kind"] == "beauty" for s in split):
            for s in split:
                if s["kind"] == "beauty":
                    items.append(_footage("Beauty" if s["name"] == "Combined" else s["name"].replace("Combined", "Beauty"),
                                          "beauty", s["files"], frames, jsx_dir, fps, comp["step"], True))
        else:
            items.append(_footage("Beauty", "beauty", beauty, frames, jsx_dir, fps, comp["step"], True, movie))
        for s in split:
            if s["kind"] != "beauty":
                items.append(_footage(s["name"], s["kind"], s["files"], frames, jsx_dir, fps, comp["step"], False))
        got = items[0]
        if got["found"] == 0:
            problems.append("No rendered images were found at " + got["abs"] + ". Render first, then export again, "
                            "or point After Effects at the images when the script has run.")
        elif got["found"] < got["expected"]:
            problems.append(f"Only {got['found']} of {got['expected']} rendered images were found.")
        if passes and not movie and not any(s["kind"] != "beauty" for s in split):
            notes.append("The multi-pass images hold the finished picture only: tick the passes wanted on Render "
                         "Settings' Multi-Pass page and render again." if sources else
                         "No multi-pass images were found, so the composition holds the finished picture only.")
        recipe = rebuild_recipe([i["name"] for i in items if i["kind"] == "pass"])
        if recipe:
            rebuild = dict(recipe, name=comp["name"] + " Rebuilt from Passes")
    if progress:
        progress(1.0)
    doc = {"made_by": "Blenda 4D", "version": VERSION, "scale": scale, "comp": comp,
           "times": [round((f - frames[0]) / fps, 6) for f in frames], "footage": items, "rebuild": rebuild,
           "nulls": data["nulls"], "lights": data["lights"], "camera": data["camera"], "notes": problems + notes}
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(script(doc))
    return {"path": path, "comp": comp, "footage": items, "camera": data["camera"], "lights": data["lights"],
            "nulls": data["nulls"], "notes": problems + notes, "problems": problems, "rebuild": rebuild}


def read_data(path):
    """The numbers inside a script this module wrote (tests, and anything that wants to check a script)."""
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    a, b = text.index(DATA_MARK[0]) + len(DATA_MARK[0]), text.index(DATA_MARK[1])
    body = text[a:b].strip()
    return json.loads(body[body.index("{"):body.rindex("}") + 1])


def script(doc):
    comp = doc["comp"]
    head = ("// Made by Blenda 4D (Export to After Effects), for Adobe After Effects.\n"
            "// Run it with File > Scripts > Run Script File...  It makes the composition \"%s\":\n"
            "// %d x %d, %s frames a second, %d frames. It needs nothing from Blender or Blenda.\n"
            "// Keep it beside the rendered images: it looks for them from where it is saved.\n"
            "//\n"
            "// Scene units to pixels, the axes and the camera's zoom follow Blender's extension\n"
            "// \"Export: Adobe After Effects (.jsx)\" by Bartek Skorupa and Les Fees Speciales (GPL).\n"
            % (comp["name"].replace("\n", " "), comp["width"], comp["height"], ("%g" % comp["fps"]), comp["frames"]))
    data = json.dumps(doc, ensure_ascii=True, separators=(",", ":"))
    return head + "\n(function () {\n" + DATA_MARK[0] + "\nvar D = " + data + ";\n" + DATA_MARK[1] + "\n" + RUNTIME + "})();\n"


# The part of the script that does the work in After Effects. It is the same in every export; only D changes.
RUNTIME = r"""
var made = {footage: 0, missing: [], notes: []};
var HERE = (function () { try { return new File($.fileName).parent; } catch (e) { return null; } })();

function locate(f) {
    var tries = [];
    if (HERE && f.rel) { tries.push(new File(HERE.fsName + "/" + f.rel)); }
    if (f.abs) { tries.push(new File(f.abs)); }
    for (var i = 0; i < tries.length; i++) {
        if (tries[i].exists) { return tries[i]; }
    }
    return null;
}

function bring(f, folder) {
    var file = locate(f);
    if (!file) { made.missing.push(f.name); return null; }
    var io = new ImportOptions(file);
    io.sequence = f.sequence ? true : false;
    if (f.sequence && f.alphabetical) { io.forceAlphabetical = true; }
    var item = app.project.importFile(io);
    item.name = f.name;
    item.parentFolder = folder;
    var src = item.mainSource;
    if (f.sequence) { src.conformFrameRate = f.fps; }
    if (src.hasAlpha) {
        src.alphaMode = (f.alpha === "straight") ? AlphaMode.STRAIGHT : AlphaMode.PREMULTIPLIED;
        if (f.alpha !== "straight") { src.premulColor = [0, 0, 0]; }
    }
    made.footage += 1;
    return item;
}

function put(prop, track) {
    if (track.k) { prop.setValuesAtTimes(D.times, track.k); } else { prop.setValue(track.v); }
}

function place(layer, o) {
    var t = layer.property("ADBE Transform Group");
    put(t.property("ADBE Position"), o.position);
    if (o.orientation) { put(t.property("ADBE Orientation"), o.orientation); }
    if (o.scale) { put(t.property("ADBE Scale"), o.scale); }
}

function newComp(name, folder) {
    var c = app.project.items.addComp(name, D.comp.width, D.comp.height, D.comp.par, D.comp.duration, D.comp.fps);
    try {                                                // by frame number: a start given as a time can land one frame low
        if (c.displayStartFrame !== undefined) { c.displayStartFrame = D.comp.first; }
        else { c.displayStartTime = (D.comp.first + 0.01) / D.comp.fps; }
    } catch (e) {}
    if (folder) { c.parentFolder = folder; }
    return c;
}

function rebuilt(R, items, folder) {
    var whole = newComp(R.name, folder);
    var first = true, i, g, layer;
    for (i = 0; i < R.groups.length; i++) {
        g = R.groups[i];
        if (!items[g.direct] || !items[g.color]) { continue; }
        var c = newComp(R.name + " - " + g.name, folder);
        c.layers.add(items[g.direct]);
        if (g.indirect && items[g.indirect]) { c.layers.add(items[g.indirect]).blendingMode = BlendingMode.ADD; }
        c.layers.add(items[g.color]).blendingMode = BlendingMode.MULTIPLY;
        layer = whole.layers.add(c);
        if (!first) { layer.blendingMode = BlendingMode.ADD; }
        first = false;
    }
    for (i = 0; i < R.adds.length; i++) {
        if (!items[R.adds[i]]) { continue; }
        layer = whole.layers.add(items[R.adds[i]]);
        if (!first) { layer.blendingMode = BlendingMode.ADD; }
        first = false;
    }
    return whole;
}

function build() {
    var i, f, item, layer, o;
    var comp = newComp(D.comp.name, null);
    var folder = null, items = {}, floats = false;
    if (D.footage.length) { folder = app.project.items.addFolder(D.comp.name + " Footage"); }

    for (i = 0; i < D.footage.length; i++) {              // the finished picture first, so it lies at the bottom
        f = D.footage[i];
        item = bring(f, folder);
        if (!item) { continue; }
        items[f.name] = item;
        if (f.kind !== "beauty") { floats = true; }
        layer = comp.layers.add(item);
        layer.name = f.name;
        layer.startTime = f.start;
        layer.enabled = f.visible ? true : false;
        if (f.kind === "crypto") {
            try { layer.property("ADBE Effect Parade").addProperty("Cryptomatte"); } catch (e) {}
        }
    }
    if (floats && app.project.bitsPerChannel < 32) {
        app.project.bitsPerChannel = 32;                 // passes hold values past white and whole-number ids
        made.notes.push("The project is now 32 bits per channel, so the passes keep their full range.");
    }
    if (D.rebuild) {
        layer = comp.layers.add(rebuilt(D.rebuild, items, folder));
        layer.name = "Rebuilt from Passes";
        layer.enabled = false;
        // The passes add up to the finished picture only where colors are blended as light (1.0 gamma). That is a
        // setting of the whole project: switched on in a project this script started, only named in anyone else's.
        try {
            if (app.project.linearBlending === false) {
                if (EMPTY) {
                    app.project.linearBlending = true;
                    made.notes.push("The project now blends colors using 1.0 gamma, so \"Rebuilt from Passes\" adds up to the finished picture.");
                } else {
                    made.notes.push("For \"Rebuilt from Passes\" to add up to the finished picture, switch on Blend Colors Using 1.0 Gamma (File > Project Settings > Color).");
                }
            }
        } catch (e) {}
    }

    for (i = 0; i < D.nulls.length; i++) {
        o = D.nulls[i];
        if (o.kind === "solid") {
            layer = comp.layers.addSolid(o.color, o.name, o.width, o.height, 1.0, D.comp.duration);
        } else {
            layer = comp.layers.addNull(D.comp.duration);
        }
        layer.name = o.name;
        layer.threeDLayer = true;
        place(layer, o);
    }

    for (i = 0; i < D.lights.length; i++) {
        o = D.lights[i];
        layer = comp.layers.addLight(o.name, [D.comp.width / 2, D.comp.height / 2]);
        layer.autoOrient = AutoOrientType.NO_AUTO_ORIENT;
        layer.lightType = LightType.SPOT;                // a spot shows every setting; its real type is set last
        place(layer, o);
        var lo = layer.property("ADBE Light Options Group");
        put(lo.property("ADBE Light Intensity"), o.intensity);
        put(lo.property("ADBE Light Color"), o.color);
        if (o.cone) {
            put(lo.property("ADBE Light Cone Angle"), o.cone);
            put(lo.property("ADBE Light Cone Feather 2"), o.feather);
        }
        if (o.type === "POINT") { layer.lightType = LightType.POINT; }
        if (o.type === "PARALLEL") { layer.lightType = LightType.PARALLEL; }
    }

    if (D.camera) {
        o = D.camera;
        layer = comp.layers.addCamera(o.name, [D.comp.width / 2, D.comp.height / 2]);
        layer.autoOrient = AutoOrientType.NO_AUTO_ORIENT;
        place(layer, o);
        put(layer.property("ADBE Camera Options Group").property("ADBE Camera Zoom"), o.zoom);
    }
    comp.openInViewer();
    return comp;
}

function report() {
    var lines = ["Composition \"" + D.comp.name + "\": " + made.footage + " of " + D.footage.length + " image layers, " +
                 (D.camera ? "1 camera, " : "no camera, ") + D.lights.length + " lights, " + D.nulls.length + " nulls or solids."];
    var i;
    if (made.missing.length) {
        lines.push("Not found: " + made.missing.join(", ") + ". Keep the script beside the rendered images, or bring them in by hand.");
    }
    for (i = 0; i < made.notes.length; i++) { lines.push(made.notes[i]); }
    for (i = 0; i < D.notes.length; i++) { lines.push(D.notes[i]); }
    return lines.join("\n\n");
}

if (!app.project) { app.newProject(); }
var EMPTY = (app.project.numItems === 0);                 // nothing of the user's is in the project yet
app.beginUndoGroup("Scene from Blenda 4D");
var result = null, problem = null;
try { result = build(); } catch (e) { problem = e; }
app.endUndoGroup();
if (problem) {
    alert("The scene could not be built in After Effects.\n\n" + problem.toString() + (problem.line ? "\n(line " + problem.line + ")" : ""));
} else if (!D.quiet) {
    alert(report());
}
"""
