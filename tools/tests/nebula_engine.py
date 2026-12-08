# Headless check of the nebula presets: each one built, its settings read back, rendered small in EEVEE and Cycles
# (times per frame printed), and saved so it can be opened in plain Blender with the add-on off.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> C4DKIT_NO_SESSION=1 Blender -b --factory-startup \
#       --python tools/tests/nebula_engine.py
# Environment: B4D_RES (render width, default 320), B4D_ONLY (comma list of preset ids), B4D_ENGINES (EEVEE,CYCLES),
# B4D_CYCLES_SAMPLES (default 128), B4D_WORLD (the world's grey, default 0), B4D_HDRI (an .exr for the world), B4D_TILE (EEVEE volume resolution to render at; default: what a build sets).
import os
import sys
import time

import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
OUT = os.environ.get("B4D_OUT", "/tmp")
RES = int(os.environ.get("B4D_RES", "320"))
ONLY = [s for s in os.environ.get("B4D_ONLY", "").split(",") if s]
ENGINES = [s for s in os.environ.get("B4D_ENGINES", "EEVEE,CYCLES").split(",") if s]
FAIL = []


def check(cond, what):
    print("B4D " + ("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


from blenda4d import nebula_presets as neb  # noqa: E402


def stage():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    sc = bpy.context.scene
    cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    sc.collection.objects.link(cam)
    cx, cy, cz = (float(v) for v in os.environ.get("B4D_CAM", "0,-16,3").split(","))
    cam.location = (cx, cy, cz)
    cam.rotation_euler = (Vector(tuple(float(v) for v in os.environ.get("B4D_AIM", "0,0,0").split(","))) - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = float(os.environ.get("B4D_LENS", "24"))
    sc.eevee.use_volumetric_shadows = os.environ.get("B4D_VSHADOW", "0") == "1"   # this test scene's choice
    sc.eevee.volumetric_tile_size = os.environ.get("B4D_TILE", "8")         # Blender's default; a build sharpens it
    sc.camera = cam
    w = sc.world or bpy.data.worlds.new("World")
    sc.world = w
    w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    g = float(os.environ.get("B4D_WORLD", "0"))                     # the world's grey (Blender's own default is 0.05)
    bg.inputs["Color"].default_value = (g, g, g, 1.0)
    if os.environ.get("B4D_HDRI"):                                  # an HDRI world (a path to an .exr)
        env = w.node_tree.nodes.new("ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(os.environ["B4D_HDRI"])
        w.node_tree.links.new(env.outputs["Color"], bg.inputs["Color"])
    sc.render.resolution_x = RES
    sc.render.resolution_y = RES * 9 // 16
    sc.render.resolution_percentage = 100
    sc.view_settings.view_transform = "AgX"
    want = os.environ.get("B4D_LOOK", "AgX - Punchy")
    sc.view_settings.look = want if want in [i.identifier for i in
        type(sc.view_settings).bl_rna.properties["look"].enum_items_static] else "None"
    return sc


def render(sc, engine, path):
    try:
        sc.render.engine = "BLENDER_EEVEE" if engine == "EEVEE" else "CYCLES"
    except TypeError as ex:
        print("B4D engine", ex)
    if engine == "CYCLES":
        sc.cycles.samples = int(os.environ.get("B4D_CYCLES_SAMPLES", "128"))
        sc.cycles.use_denoising = True
        try:
            sc.cycles.device = "GPU"
            prefs = bpy.context.preferences.addons["cycles"].preferences
            prefs.compute_device_type = "METAL"
            prefs.get_devices()
            for d in prefs.devices:
                d.use = True
        except Exception as ex:
            print("B4D gpu", ex)
    sc.render.filepath = path
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    return time.time() - t0


sc = stage()
# a new nebula moves EEVEE's volumes to 1:2 when they are coarser, and never makes them coarser
for before, after in (("8", "2"), ("4", "2"), ("2", "2"), ("1", "1")):
    sc.eevee.volumetric_tile_size = before
    neb._sharpen(sc)
    check(sc.eevee.volumetric_tile_size == after, f"volume resolution 1:{before} becomes 1:{after}")
for v, want in ((1, "CYCLES"), (0, "BLENDER_EEVEE")):              # the page's EEVEE / Cycles switch
    neb._engine_set(sc, v)
    check(sc.render.engine == want and neb._engine_get(sc) == v, f"the engine switch sets {sc.render.engine}")
for ob in [o for o in bpy.data.objects if o.type != "CAMERA"]:
    bpy.data.objects.remove(ob)
for pid in (ONLY or list(neb.PRESETS)):
    for ob in list(bpy.data.objects):
        if ob.type != "CAMERA":
            bpy.data.objects.remove(ob)
    root = neb.build(bpy.context, pid, location=(0, 0, 0))
    check(root.get("b4d_type") == neb.KIND, f"{pid}: built a nebula")
    if os.environ.get("B4D_TILE"):                                  # a sweep asked for this resolution: keep it
        sc.eevee.volumetric_tile_size = os.environ["B4D_TILE"]
    check(len(neb.parts(root, "light")) == 3, f"{pid}: three lights inside")
    check(len(neb.parts(root, "stars")) == 1, f"{pid}: a stars object")
    st = neb.parts(root, "stars")[0]
    dg = bpy.context.evaluated_depsgraph_get()
    n_inst = sum(1 for i in dg.object_instances if i.is_instance and i.parent and i.parent.original == st)
    check(n_inst == neb.PRESETS[pid]["stars"]["count"], f"{pid}: {n_inst} star instances")
    check(not any(o.animation_data and o.animation_data.drivers for o in bpy.data.objects), f"{pid}: no drivers")
    # B4D_VARIANTS="tag:key=val,key=val|tag2:..." renders the same nebula with settings changed (for tuning the look);
    # "lightx" scales every light's power, "ramp=a/b" sets the Falloff ramp's two stops
    base = {lo: lo.data.energy for lo in neb.parts(root, "light")}
    props = {k: (tuple(root[k]) if hasattr(root[k], "__len__") else root[k]) for k in root.keys() if k.startswith(neb.P)}
    ramp0 = tuple(e.position for e in root.active_material.node_tree.nodes[neb.FALLOFF].color_ramp.elements)
    for var in (os.environ.get("B4D_VARIANTS") or ":").split("|"):
        tag, _, sets = var.partition(":")
        for lo, e in base.items():
            lo.data.energy = e
        for k, v in props.items():                                  # each variant starts from the preset
            root[k] = v
        cr = root.active_material.node_tree.nodes[neb.FALLOFF].color_ramp
        cr.elements[0].position, cr.elements[1].position = ramp0
        for kv in filter(None, sets.split(",")):
            k, v = kv.split("=")
            if k == "ramp":                                          # the Falloff ramp's two stops: a/b
                cr = root.active_material.node_tree.nodes[neb.FALLOFF].color_ramp
                cr.elements[0].position, cr.elements[1].position = (float(c) for c in v.split("/"))
            elif k == "lightx":
                for lo, e in base.items():
                    lo.data.energy = e * float(v)
            elif "/" in v:                                           # a colour: r/g/b
                root[neb.P + k] = tuple(float(c) for c in v.split("/"))
            else:
                root[neb.P + k] = type(root[neb.P + k])(float(v))
        root.update_tag()
        for engine in ENGINES:
            t = render(sc, engine, os.path.join(OUT, f"{pid}{'_' + tag if tag else ''}_{engine.lower()}.png"))
            print(f"B4D TIME {pid} {tag} {engine} {t:.2f}s", flush=True)
check(not bpy.app.handlers.frame_change_pre and not bpy.app.handlers.frame_change_post, "no frame handlers")
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "nebula_saved.blend"))
print("B4D " + ("FAILED: " + "; ".join(FAIL) if FAIL else "NEBULA ENGINE PASSED"), flush=True)
