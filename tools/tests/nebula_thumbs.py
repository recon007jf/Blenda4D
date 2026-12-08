# Renders the nebula presets' Asset Browser pictures (blenda4d/presets/<id>.png, 256 x 256) in Cycles.
#   BLENDER_USER_CONFIG=<scratch> C4DKIT_NO_SESSION=1 Blender -b --factory-startup --python tools/tests/nebula_thumbs.py
# B4D_OUT: write there instead of blenda4d/presets (to look first).
import math
import os
import sys

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from blenda4d import nebula_presets as neb  # noqa: E402

OUT = os.environ.get("B4D_OUT", neb.PREVIEWS)
sc = bpy.context.scene
for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob)
cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
sc.collection.objects.link(cam)
sc.camera = cam
cam.data.lens = 50
w = sc.world or bpy.data.worlds.new("World")
sc.world = w
w.use_nodes = True
next(n for n in w.node_tree.nodes if n.type == "BACKGROUND").inputs["Color"].default_value = (0, 0, 0, 1)
sc.render.engine = "CYCLES"
sc.cycles.samples = 256
sc.cycles.use_denoising = True
sc.view_settings.view_transform = "AgX"
try:
    sc.cycles.device = "GPU"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "METAL"
    prefs.get_devices()
    for dv in prefs.devices:
        dv.use = True
except Exception as ex:
    print("B4D gpu", ex)
sc.render.resolution_x = sc.render.resolution_y = 256
sc.render.film_transparent = False
for pid, p in neb.PRESETS.items():
    for ob in list(bpy.data.objects):
        if ob.type != "CAMERA":
            bpy.data.objects.remove(ob)
    neb.build(bpy.context, pid, location=(0, 0, 0))
    cam.location = (0.0, 0.0, 0.0)                          # the preset's own view: from the centre, looking along +Y
    cam.rotation_euler = (math.pi / 2, 0.0, 0.0)
    sc.render.filepath = os.path.join(OUT, pid + ".png")
    bpy.ops.render.render(write_still=True)
    print("B4D THUMB", sc.render.filepath, flush=True)
