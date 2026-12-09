# Headless test of Export to After Effects (ae_export_engine.py): a small animated scene (a moving camera whose lens
# changes, four lights, two tagged objects and a child) is rendered with its passes, exported, and the script is checked:
#   - the composition's size, pixel shape, frame rate and length are the scene's;
#   - one footage item for each pass in the multi-pass image, every frame on disk, pixel for pixel what the
#     multi-pass image holds; each Cryptomatte in one file with its name, key and name list;
#   - the camera: every frame's position, orientation and zoom put a point of the scene on the same pixel as
#     Blender's own camera does (TOLERANCE_PX), and the orientation is the one Blender's own After Effects
#     exporter writes;
#   - a null (or solid) for each tagged object, at the object's place on every frame; the lights;
#   - the light passes, put together as the script stacks them, give the finished picture back;
#   - the script itself: valid JavaScript, and run against a model of After Effects' scripting objects
#     (fixtures/ae_mock.js, needs Node) it builds the layers above without an error.
# Not covered here: After Effects itself. The model is written from its scripting guide.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender -b --factory-startup --python tools/tests/ae_export_engine.py
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile

import bpy
import numpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Euler, Matrix, Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from blenda4d import ae_export_engine as E  # noqa: E402

E.register_props()
OUT = os.environ.get("B4D_OUT") or tempfile.mkdtemp(prefix="b4d_ae_")
os.makedirs(OUT, exist_ok=True)
WORK = tempfile.mkdtemp(prefix="ae_engine_", dir=OUT)      # a fresh folder each run: nothing is ever deleted
TOLERANCE_PX = 0.02            # how far a point may land from Blender's own pixel, in pixels of the composition
FAIL = []
C = bpy.context
W, H, FIRST, LAST, FPS = 320, 180, 3, 10, 24
FRAMES = list(range(FIRST, LAST + 1))


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


# --- the scene ---------------------------------------------------------------------------------------------------
def key(ob, path, frame, value, data=False):
    owner = ob.data if data else ob
    setattr(owner, path, value)
    owner.keyframe_insert(path, frame=frame)


def build():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    sc = C.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples, sc.cycles.device, sc.cycles.use_denoising = 8, "CPU", False
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = W, H, 100
    sc.render.fps, sc.render.fps_base = FPS, 1.0
    sc.frame_start, sc.frame_end = FIRST, LAST
    sc.render.film_transparent = False
    vl = sc.view_layers[0]
    for a in ("use_pass_z", "use_pass_normal", "use_pass_diffuse_direct", "use_pass_diffuse_indirect",
              "use_pass_diffuse_color", "use_pass_glossy_direct", "use_pass_glossy_indirect", "use_pass_glossy_color",
              "use_pass_transmission_direct", "use_pass_transmission_indirect", "use_pass_transmission_color",
              "use_pass_emit", "use_pass_environment", "use_pass_cryptomatte_object", "use_pass_cryptomatte_material"):
        setattr(vl, a, True)
    for a in ("use_pass_volume_direct", "use_pass_volume_indirect"):
        setattr(vl.cycles, a, True)

    bpy.ops.mesh.primitive_plane_add(size=30)
    C.object.name = "Floor"
    bpy.ops.mesh.primitive_cube_add(size=1.5, location=(-1.5, 0.5, 1.0))
    cube = C.object
    cube.name = "Hero Cube"
    mat = bpy.data.materials.new("Red")
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (0.8, 0.1, 0.1, 1)
    bsdf.inputs["Roughness"].default_value = 0.25
    cube.data.materials.append(mat)
    key(cube, "location", FIRST, (-1.5, 0.5, 1.0))
    key(cube, "location", LAST, (0.5, -1.0, 2.2))
    key(cube, "rotation_euler", FIRST, (0.0, 0.0, 0.0))
    key(cube, "rotation_euler", LAST, (0.7, -0.4, 1.9))
    key(cube, "scale", FIRST, (1.0, 1.0, 1.0))
    key(cube, "scale", LAST, (1.5, 0.8, 1.2))
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.3, location=(0.0, 0.0, 1.4))
    kid = C.object
    kid.name = "Satellite"
    kid.parent = cube
    bpy.ops.mesh.primitive_plane_add(size=2, location=(2.5, 1.0, 1.2), rotation=(1.1, 0.2, -0.6))
    card = C.object
    card.name = "Screen"
    bpy.ops.mesh.primitive_ico_sphere_add(radius=0.5, location=(0, 3, 0.5))
    C.object.name = "Untagged"

    for name, kind, loc, rot in (("Key", "SPOT", (4, -4, 6), (0.8, 0.1, 0.7)), ("Fill", "POINT", (-4, -2, 3), (0, 0, 0)),
                                 ("Sun", "SUN", (0, 0, 8), (0.5, 0.3, 0.2)), ("Soft Box", "AREA", (1, -5, 2), (1.3, 0, 0.2))):
        light = bpy.data.lights.new(name, kind)
        ob = bpy.data.objects.new(name, light)
        sc.collection.objects.link(ob)
        ob.location, ob.rotation_euler = loc, rot
        light.energy = {"SPOT": 3000.0, "POINT": 600.0, "SUN": 2.0, "AREA": 400.0}[kind]
    spot = bpy.data.objects["Key"]
    spot.data.spot_size, spot.data.spot_blend = math.radians(50.0), 0.3
    spot.data.color = (1.0, 0.9, 0.7)
    key(spot, "energy", FIRST, 3000.0, data=True)
    key(spot, "energy", LAST, 1500.0, data=True)
    key(spot, "location", FIRST, (4, -4, 6))
    key(spot, "location", LAST, (3, -5, 7))

    cam_data = bpy.data.cameras.new("Shot Cam")
    cam = bpy.data.objects.new("Shot Cam", cam_data)
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam_data.sensor_width, cam_data.sensor_fit = 36.0, "AUTO"
    key(cam, "location", FIRST, (7.0, -8.0, 4.0))
    key(cam, "location", LAST, (4.0, -9.5, 6.5))
    key(cam, "rotation_euler", FIRST, (1.20, 0.05, 0.70))
    key(cam, "rotation_euler", LAST, (1.05, -0.12, 0.42))
    key(cam, "lens", FIRST, 35.0, data=True)
    key(cam, "lens", LAST, 60.0, data=True)

    cube.b4d_extcomp.on, cube.b4d_extcomp.children = True, True
    t = card.b4d_extcomp
    t.on, t.layer, t.size_x, t.size_y, t.color = True, "SOLID", 2.0, 1.25, (0.1, 0.6, 1.0)
    return sc, cam, cube, kid, card


def render(sc):
    """As the Render Queue does: each frame's picture as a PNG, and every pass in one multi-pass EXR beside it."""
    sc.render.filepath = os.path.join(WORK, "render", "shot_")
    sc.render.image_settings.file_format = "PNG"
    base = os.path.join(WORK, "render", "shot_mp_")
    os.makedirs(os.path.dirname(base), exist_ok=True)
    fmt = sc.render.image_settings
    for f in FRAMES:
        sc.frame_set(f)
        bpy.ops.render.render()
        im = bpy.data.images["Render Result"]
        im.save_render(sc.render.frame_path(frame=f), scene=sc)
        keep = (getattr(fmt, "media_type", None), fmt.file_format)
        if keep[0] is not None:
            fmt.media_type = "MULTI_LAYER_IMAGE"
        else:
            fmt.file_format = "OPEN_EXR_MULTILAYER"
        im.save_render(f"{base}{f:04d}.exr", scene=sc)
        if keep[0] is not None:
            fmt.media_type = keep[0]
        fmt.file_format = keep[1]
    return base


# --- After Effects' side of the sums, written out here on its own ---------------------------------------------------
def rx(a):
    c, s = math.cos(a), math.sin(a)
    return numpy.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def ry(a):
    c, s = math.cos(a), math.sin(a)
    return numpy.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def rz(a):
    c, s = math.cos(a), math.sin(a)
    return numpy.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def ae_rotation(orientation):
    """A layer's Orientation as a rotation: about Z first, then Y, then X, in After Effects' axes (y down, z away)."""
    x, y, z = (math.radians(a) for a in orientation)
    return rx(x) @ ry(y) @ rz(z)


def ae_project(point, cam_pos, cam_orient, zoom):
    """Where After Effects' camera puts a point of the composition's space, in pixels from the top left."""
    q = ae_rotation(cam_orient).T @ (numpy.array(point) - numpy.array(cam_pos))
    return W / 2 + zoom * q[0] / q[2], H / 2 + zoom * q[1] / q[2]


def at(track, i):
    return track["k"][i] if "k" in track else track["v"]


def reference_orientation(matrix):
    """The angles Blender's own "Export: Adobe After Effects (.jsx)" writes (io_export_after_effects,
    convert_transform_matrix, by Bartek Skorupa and Les Fees Speciales)."""
    e = matrix.to_euler("ZYX")
    return math.degrees(e.x) - 90.0, -math.degrees(e.y), -math.degrees(e.z)


# --- run -----------------------------------------------------------------------------------------------------------
sc, cam, cube, kid, card = build()
check(numpy.allclose(numpy.array(Euler((0.3, -0.5, 0.9), "ZYX").to_matrix()), rx(0.3) @ ry(-0.5) @ rz(0.9), atol=1e-6),
      "mathutils' 'ZYX' order is a turn about Z, then Y, then X (what the export relies on)")
base = render(sc)
jsx = os.path.join(WORK, "shot.jsx")
report = E.export(sc, jsx, FRAMES, multipass=base)
D = E.read_data(jsx)
check(os.path.exists(jsx) and D["made_by"] == "Blenda 4D", "the script is written and its numbers can be read back")

# 1. the composition
comp = D["comp"]
check((comp["width"], comp["height"], comp["par"]) == (W, H, 1.0), f"composition size {comp['width']} x {comp['height']}, square pixels")
check(comp["fps"] == FPS and comp["frames"] == len(FRAMES), f"frame rate {comp['fps']}, {comp['frames']} frames")
check(abs(comp["duration"] - len(FRAMES) / FPS) < 1e-6, f"length {comp['duration']} s = {len(FRAMES)} frames")
check(abs(comp["start"] - FIRST / FPS) < 1e-6 and len(D["times"]) == len(FRAMES) and abs(D["times"][-1] - (LAST - FIRST) / FPS) < 1e-6,
      "the first frame is the scene's first frame, one time for each frame")

# 2. footage: one item for each pass
source_parts, source_attrs = E.read_parts(f"{base}{FIRST:04d}.exr")
plain = [p["pass"] for p in source_parts if p["pass"] != "Combined" and not p["pass"].startswith("Crypto")]
kinds = sorted({p["pass"][:-2] for p in source_parts if p["pass"].startswith("Crypto")})
names = [f["name"] for f in D["footage"]]
check(names[0] == "Beauty" and D["footage"][0]["visible"] and D["footage"][0]["abs"].endswith(f"shot_{FIRST:04d}.png"),
      "the finished picture is the first footage item, shown")
check([f["name"] for f in D["footage"] if f["kind"] == "pass"] == plain, f"one footage item for each of the {len(plain)} passes: {plain}")
check(len([f for f in D["footage"] if f["kind"] == "crypto"]) == len(kinds) == 2, f"one footage item for each Cryptomatte: {kinds}")
check(all(not f["visible"] for f in D["footage"][1:]), "every pass is switched off until wanted")
check(all(f["found"] == f["expected"] == len(FRAMES) and f["sequence"] for f in D["footage"]), "every frame of every item is on disk")
check(all(os.path.exists(os.path.join(os.path.dirname(jsx), f["rel"])) for f in D["footage"]),
      "each item is named from where the script is saved, so the folder can be moved")
worst = 0.0
for f in D["footage"]:
    if f["kind"] != "pass":
        continue
    src = next(p for p in source_parts if p["pass"] == f["name"])
    got, _a = E.read_parts(f["abs"])
    check(len(got) == 1 and got[0]["pixels"].shape[2] == len(src["channels"]) and got[0]["half"] == src["half"],
          f"{f['name']}: one picture, {len(src['channels'])} channel(s) {got[0]['channels']}, {'16' if src['half'] else '32'} bit as rendered")
    names_got, pick = E._as_picture(src)
    worst = max(worst, float(numpy.abs(got[0]["pixels"] - src["pixels"][:, :, pick]).max()))
check(worst == 0.0, f"every pass holds exactly the multi-pass image's values (largest difference {worst})")

# 3. Cryptomatte
check(E.crypto_key("ViewLayer.CryptoObject")[:7] in {k.split("/")[1] for k in source_attrs if k.startswith("cryptomatte/")},
      "the Cryptomatte key is worked out as Blender works it out")
for f in D["footage"]:
    if f["kind"] != "crypto":
        continue
    kind = {"Cryptomatte Object": "CryptoObject", "Cryptomatte Material": "CryptoMaterial"}[f["name"]]
    import OpenImageIO as oiio
    inp = oiio.ImageInput.open(f["abs"])
    spec = inp.spec()
    chans = list(spec.channelnames)
    pixels = inp.read_image(0, 0, 0, spec.nchannels, "float")
    more = inp.seek_subimage(1, 0)
    inp.close()
    k = E.crypto_key(kind)[:7]
    ranks = sorted(p["pass"] for p in source_parts if p["pass"].startswith(kind))
    check(not more and chans[:4] == ["R", "G", "B", "A"] and chans[4:] == [f"{r}.{c}" for r in ranks for c in "RGBA"],
          f"{f['name']}: one part: the picture, then {len(ranks)} ranks ({chans[4]} ...)")
    check(spec.getattribute(f"cryptomatte/{k}/name") == kind and spec.getattribute(f"cryptomatte/{k}/hash") == "MurmurHash3_32"
          and spec.getattribute(f"cryptomatte/{k}/conversion") == "uint32_to_float32",
          f"{f['name']}: named {kind} under its own key {k}")
    manifest = json.loads(spec.getattribute(f"cryptomatte/{k}/manifest") or "{}")
    want = "Hero Cube" if kind == "CryptoObject" else "Red"
    check(want in manifest, f"{f['name']}: its name list has {want}")
    same = True
    for n, r in enumerate(ranks):
        src = next(p for p in source_parts if p["pass"] == r)
        order = sorted(range(4), key=lambda i: "rgba".index(src["channels"][i].lower()))
        a = pixels[:, :, 4 + 4 * n:8 + 4 * n].astype(numpy.float32)
        b = src["pixels"][:, :, order].astype(numpy.float32)
        same = same and a.tobytes() == b.tobytes()
    check(same, f"{f['name']}: the ids are bit for bit the render's")

# 4. the camera
cam_d = D["camera"]
check(cam_d is not None and cam_d["name"] == "Shot Cam" and all(len(cam_d[k]["k"]) == len(FRAMES) for k in ("position", "orientation", "zoom")),
      "the camera has a position, orientation and zoom key on every frame")
probes = {"origin": Vector((0, 0, 0)), "near": Vector((1.0, -2.0, 0.5)), "far": Vector((-3.0, 6.0, 2.0)), "high": Vector((0.5, 1.0, 4.0))}
worst_px, worst_zoom, worst_pos, worst_ref = 0.0, 0.0, 0.0, 0.0
for i, f in enumerate(FRAMES):
    sc.frame_set(f)
    dg = C.evaluated_depsgraph_get()
    ev = cam.evaluated_get(dg)
    P, O, Z = at(cam_d["position"], i), at(cam_d["orientation"], i), at(cam_d["zoom"], i)
    loc = ev.matrix_world.to_translation()
    worst_pos = max(worst_pos, abs(P[0] - (loc.x * 100 + W / 2)), abs(P[1] - (-loc.z * 100 + H / 2)), abs(P[2] - loc.y * 100))
    worst_zoom = max(worst_zoom, abs(Z - ev.data.lens * W / ev.data.sensor_width))
    worst_ref = max(worst_ref, float(numpy.abs(ae_rotation(O) - ae_rotation(reference_orientation(ev.matrix_world))).max()))
    points = dict(probes)
    for ob in (cube, kid, card):
        points[ob.name] = ob.evaluated_get(dg).matrix_world.to_translation()
    for name, p in points.items():
        u = world_to_camera_view(sc, cam, p)
        bx, by = u.x * W, (1.0 - u.y) * H
        ax, ay = ae_project((p.x * 100 + W / 2, -p.z * 100 + H / 2, p.y * 100), P, O, Z)
        worst_px = max(worst_px, math.hypot(ax - bx, ay - by))
check(worst_pos < 1e-3, f"camera position: the scene's, at 100 pixels to a unit (largest difference {worst_pos:.5f} px)")
check(worst_zoom < 1e-3, f"camera zoom = lens x width / sensor width on every frame, 35 to 60 mm (largest difference {worst_zoom:.5f} px)")
check(worst_ref < 1e-5, f"camera orientation: the same rotation Blender's own After Effects exporter writes (largest difference {worst_ref:.2e})")
check(worst_px < TOLERANCE_PX, f"7 points over {len(FRAMES)} frames land where Blender's camera puts them: worst {worst_px:.4f} px (tolerance {TOLERANCE_PX})")

# 5. nulls and solids
nulls = {n["name"]: n for n in D["nulls"]}
check(sorted(nulls) == ["Hero Cube", "Satellite", "Screen"], f"a layer for each tagged object and the tagged cube's child, none for the rest: {sorted(nulls)}")
check(nulls["Hero Cube"]["kind"] == "null" and nulls["Satellite"]["kind"] == "null" and nulls["Screen"]["kind"] == "solid", "Null, Null (child), Solid")
check((nulls["Screen"]["width"], nulls["Screen"]["height"]) == (200, 125) and nulls["Screen"]["color"] == [0.1, 0.6, 1.0],
      "the solid has the tag's size (2 x 1.25 units = 200 x 125 px) and colour")
check("v" in nulls["Screen"]["position"] and "k" in nulls["Hero Cube"]["position"], "an object that stands still gets one value, a moving one a key on every frame")
worst_null, worst_lock, worst_scale = 0.0, 0.0, 0.0
for i, f in enumerate(FRAMES):
    sc.frame_set(f)
    dg = C.evaluated_depsgraph_get()
    for ob in (cube, kid, card):
        n = nulls[ob.name]
        mw = ob.evaluated_get(dg).matrix_world
        loc = mw.to_translation()
        got = at(n["position"], i)
        worst_null = max(worst_null, abs(got[0] - (loc.x * 100 + W / 2)), abs(got[1] - (-loc.z * 100 + H / 2)), abs(got[2] - loc.y * 100))
        worst_scale = max(worst_scale, max(abs(a - abs(b) * 100) for a, b in zip(at(n["scale"], i), mw.to_scale())))
        # a point fixed on the layer (its own x, y, z; y down and z away on an After Effects layer) against the same
        # point fixed on the object: the layer turns and grows with the object
        R, S = ae_rotation(at(n["orientation"], i)), numpy.array(at(n["scale"], i)) / 100.0
        for local in ((0.5, 0.0, 0.0), (0.0, 0.5, 0.0), (0.0, 0.0, 0.5)):
            w = mw @ Vector(local)
            want = numpy.array((w.x * 100 + W / 2, -w.z * 100 + H / 2, w.y * 100))
            on_layer = numpy.array((local[0], -local[1], -local[2])) * 100.0
            worst_lock = max(worst_lock, float(numpy.abs(numpy.array(got) + R @ (S * on_layer) - want).max()))
check(worst_null < 1e-3, f"each null sits on its object on every frame (largest difference {worst_null:.5f} px)")
check(worst_scale < 1e-2, f"each null has its object's scale (largest difference {worst_scale:.4f} %)")
check(worst_lock < 0.05, f"a point half a unit along each of the object's axes stays on the layer as it turns and grows (worst {worst_lock:.4f} px)")

# 6. lights
lights = {n["name"]: n for n in D["lights"]}
check({k: v["type"] for k, v in lights.items()} == {"Key": "SPOT", "Fill": "POINT", "Sun": "PARALLEL", "Soft Box": "SPOT"},
      "spot, point, parallel (sun), and the area light as a spot")
check(abs(at(lights["Key"]["cone"], 0) - 50.0) < 1e-3 and abs(at(lights["Key"]["feather"], 0) - 30.0) < 1e-2, "the spot's cone 50 degrees, feather 30 %")
check(at(lights["Soft Box"]["cone"], 0) == 180.0 and "orientation" not in lights["Fill"], "the area light's cone is the widest; a point light has no orientation")
check(at(lights["Key"]["intensity"], 0) == 100.0 and abs(at(lights["Key"]["intensity"], len(FRAMES) - 1) - 50.0) < 1e-2,
      "a light that dims to half goes from 100 % to 50 %")
check("k" in lights["Key"]["position"] and [round(c, 3) for c in at(lights["Key"]["color"], 0)] == [1.0, 0.9, 0.7], "the moving light moves; its colour is the scene's")
check(any("area" in n for n in D["notes"]) and report["problems"] == [], "a note says area lights became spots; nothing is reported as a problem")

# 7. the passes put back together
rb = D["rebuild"]
check(rb is not None and [g["name"] for g in rb["groups"]] == ["Diffuse", "Glossy", "Transmission"] and "Emission" in rb["adds"] and "Environment" in rb["adds"],
      "the script stacks the light passes: (direct + indirect) x colour for diffuse, glossy, transmission; plus the rest")
if rb:
    px = {p["pass"]: p["pixels"] for p in source_parts}
    total = numpy.zeros_like(px["Diffuse Direct"])
    for g in rb["groups"]:
        light = px[g["direct"]] + (px[g["indirect"]] if g["indirect"] else 0.0)
        total = total + light * px[g["color"]]
    for a in rb["adds"]:
        total = total + px[a]
    want = px["Combined"][:, :, :3]
    err = numpy.abs(total - want)
    rel = float((err / (numpy.abs(want) + 0.05)).max())
    check(rel < 0.02, f"stacked that way the passes give the finished picture back (largest difference {rel * 100:.2f} % of a pixel's value)")

# 8. the export again: nothing is written twice
stamp = {f["abs"]: os.path.getmtime(f["abs"]) for f in D["footage"] if f["kind"] != "beauty"}
E.export(sc, jsx, FRAMES, multipass=base)
check(all(os.path.getmtime(p) == t for p, t in stamp.items()), "exporting again keeps the passes already written")

# 9. options: without footage, without the camera
bare = os.path.join(WORK, "bare.jsx")
E.export(sc, bare, FRAMES, multipass=base, footage=False, camera=False, lights=False)
B = E.read_data(bare)
check(B["footage"] == [] and B["camera"] is None and B["lights"] == [] and len(B["nulls"]) == 3, "footage, camera and lights can each be left out")

# 10. a sensor fitted to the height, tall pictures and non-square pixels
c2 = bpy.data.cameras.new("Zoom Check")
for fit, w, h, par, want in (("AUTO", 1920, 1080, 1.0, 50 * 1920 / 36), ("AUTO", 1080, 1920, 1.0, 50 * 1920 / 36),
                             ("VERTICAL", 1920, 1080, 1.0, 50 * 1080 / 24), ("HORIZONTAL", 1080, 1920, 1.0, 50 * 1080 / 36),
                             ("AUTO", 720, 480, 2.0, 50 * 720 * 2 / 36), ("VERTICAL", 720, 480, 2.0, 50 * 480 / 24)):
    c2.lens, c2.sensor_width, c2.sensor_height, c2.sensor_fit = 50.0, 36.0, 24.0, fit
    got = E.zoom(c2, {"width": w, "height": h, "par": par})
    # Blender's own angle of view along the picture's width gives the same zoom: half the width over tan(half angle)
    sc.render.resolution_x, sc.render.resolution_y, sc.render.pixel_aspect_x = w, h, par
    frame = c2.view_frame(scene=sc)
    half_w = max(abs(v.x) for v in frame)
    depth = abs(frame[0].z)
    by_blender = (w * par / 2) * depth / half_w
    check(abs(got - want) < 1e-6 and abs(got - by_blender) < 1e-3 * want,
          f"zoom, sensor fit {fit}, {w} x {h}, pixel shape {par}: {got:.2f} px (Blender's angle of view gives {by_blender:.2f})")
sc.render.resolution_x, sc.render.resolution_y, sc.render.pixel_aspect_x = W, H, 1.0

# 11. the script as JavaScript
node = shutil.which("node")
if node is None:
    print("skip  Node is not installed: the script was not run against the After Effects model", flush=True)
else:
    with open(jsx, encoding="utf-8") as fh:
        text = fh.read()
    body = os.path.join(WORK, "syntax_check.js")
    with open(body, "w", encoding="utf-8") as fh:
        fh.write(text)
    ok = subprocess.run([node, "--check", body], capture_output=True, text=True)
    check(ok.returncode == 0, "the script is valid JavaScript " + ok.stderr.strip()[:200])
    for word in ("let ", "const ", "=>", "`"):
        check(word not in text.split(E.DATA_MARK[1])[1], f"no newer JavaScript ({word.strip()}) that After Effects' older script engine lacks")
    result_path = os.path.join(WORK, "mock.json")
    run = subprocess.run([node, os.path.join(ROOT, "tools", "tests", "fixtures", "ae_mock.js"), jsx, result_path], capture_output=True, text=True)
    M = json.load(open(result_path))
    check(run.returncode == 0 and M["error"] is None, "run against the After Effects model: no error " + str(M["error"] or "")[:300])
    main = next(c for c in M["comps"] if c["name"] == "shot")
    check((main["width"], main["height"], main["frameRate"]) == (W, H, FPS) and abs(main["duration"] - len(FRAMES) / FPS) < 1e-6 and main["opened"],
          "model: the composition is made with the scene's size, rate and length, and opened")
    check(main["displayStartFrame"] == FIRST and main["displayStartTime"] == 0,
          f"model: the first frame is set by its number ({FIRST}), not as a time (After Effects rounds a time down)")
    stack = [L["name"] for L in main["layers"]]
    check(stack[0] == "Shot Cam" and stack[-1] == "Beauty", f"model: the camera on top, the finished picture at the bottom ({len(stack)} layers)")
    check(len(M["footage"]) == len(D["footage"]) and all(f["sequence"] and f["fps"] == FPS for f in M["footage"]),
          f"model: {len(M['footage'])} image sequences brought in at {FPS} frames a second")
    by = {L["name"]: L for L in main["layers"]}
    check(by["Beauty"]["enabled"] and not by["Depth"]["enabled"] and not by["Rebuilt from Passes"]["enabled"], "model: only the finished picture is shown")
    check(by["Cryptomatte Object"]["effects"] == ["Cryptomatte"], "model: the Cryptomatte layer gets the Cryptomatte effect")
    check(by["Shot Cam"]["zoom"]["keys"] == len(FRAMES) and by["Shot Cam"]["position"]["keys"] == len(FRAMES) and by["Shot Cam"]["autoOrient"] == "NO_AUTO_ORIENT",
          "model: the camera gets its keys and does not aim at a point of interest")
    check(by["Hero Cube"]["kind"] == "null" and by["Hero Cube"]["threeD"] and by["Screen"]["kind"] == "solid" and by["Screen"]["threeD"]
          and by["Screen"]["solid"]["width"] == 200, "model: 3D null and 3D solid")
    check([by[n]["lightType"] for n in ("Key", "Fill", "Sun", "Soft Box")] == ["SPOT", "POINT", "PARALLEL", "SPOT"], "model: the lights' kinds")
    groups = [c for c in M["comps"] if " - " in c["name"]]
    diffuse = next(c for c in groups if c["name"].endswith("Diffuse"))
    check([(L["name"], L["blendingMode"]) for L in diffuse["layers"]] == [("Diffuse Color", "MULTIPLY"), ("Diffuse Indirect", "ADD"), ("Diffuse Direct", "NORMAL")],
          "model: diffuse is direct, indirect added, colour multiplied")
    whole = next(c for c in M["comps"] if c["name"].endswith("Rebuilt from Passes"))
    check([L["blendingMode"] for L in whole["layers"]][:-1] == ["ADD"] * (len(whole["layers"]) - 1) and whole["layers"][-1]["blendingMode"] == "NORMAL",
          f"model: the {len(whole['layers'])} parts are added together")
    check(M["bitsPerChannel"] == 32 and len(M["alerts"]) == 1 and "shot" in M["alerts"][0], "model: the project goes to 32 bits for the passes; one message at the end")
    check(M["linearBlending"] is True and "1.0 gamma" in M["alerts"][0],
          "model: in a project the script starts, colors are blended as light so the rebuild adds up, and the message says so")
    print("note  the message After Effects would show:\n      " + M["alerts"][0].replace("\n", "\n      "), flush=True)
    busy_path = os.path.join(WORK, "mock_busy.json")
    subprocess.run([node, os.path.join(ROOT, "tools", "tests", "fixtures", "ae_mock.js"), jsx, busy_path], capture_output=True, text=True,
                   env=dict(os.environ, B4D_MOCK_BUSY="1"))
    B = json.load(open(busy_path))
    check(B["error"] is None and B["linearBlending"] is False and "Blend Colors Using 1.0 Gamma" in B["alerts"][0],
          "model: in a project already in use that setting is left alone; the message names it instead")
    # the folder moved somewhere else: the script still finds its images
    moved = WORK + "_moved"
    shutil.copytree(WORK, moved)
    doc = E.read_data(os.path.join(moved, "shot.jsx"))
    for f in doc["footage"]:
        f["abs"] = "/nowhere/" + os.path.basename(f["abs"])
    with open(os.path.join(moved, "shot.jsx"), "w", encoding="utf-8") as fh:
        fh.write(E.script(doc))
    run = subprocess.run([node, os.path.join(ROOT, "tools", "tests", "fixtures", "ae_mock.js"), os.path.join(moved, "shot.jsx"), result_path], capture_output=True, text=True)
    M2 = json.load(open(result_path))
    check(M2["error"] is None and len(M2["footage"]) == len(D["footage"]) and all(f["file"].startswith(os.path.realpath(moved)) or f["file"].startswith(moved) for f in M2["footage"]),
          "model: with the folder moved, every image is still found beside the script")

print("RESULT", "FAIL" if FAIL else "PASS", FAIL)
sys.exit(1 if FAIL else 0)
