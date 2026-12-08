# SPDX-License-Identifier: GPL-3.0-or-later
"""Render the Fractal presets' Asset Browser pictures (256 x 256, EEVEE) into blenda4d/presets/, or into a folder.
Run: Blender -b --factory-startup --python tools/tests/fractal_thumbs.py [-- <out dir>]"""
import math
import os
import sys

import bpy

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
from blenda4d import fractal_presets as fp  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else fp.PREVIEWS
fp.register()
# each picture's camera: (location, rotation in degrees, lens); the cube is 2 m, at the middle
VIEWS = {
    "fractal_cathedral": ((0.0, -0.47, 0.075), (88, 0, 4), 20),        # inside its halls
    "fractal_city": ((2.3, -2.6, 1.7), (63, 0, 41), 38),
    "fractal_bulb": ((2.0, -2.3, 1.2), (68, 0, 41), 60),
    "fractal_sponge": ((2.5, -2.9, 2.0), (61, 0, 41), 40),
    "fractal_pyramid": ((2.3, -2.6, 1.7), (63, 0, 41), 42),
    "fractal_julia": ((2.0, -2.3, 1.2), (68, 0, 41), 58),
}
sc = bpy.context.scene
for o in list(bpy.data.objects):
    if o.type != "CAMERA":
        bpy.data.objects.remove(o)
bpy.context.view_layer.update()
cam = sc.camera
cam.data.clip_start = 0.001
sc.world.node_tree.nodes["Background"].inputs[0].default_value = (0.006, 0.006, 0.012, 1)
# lit as a scene would light it: a low sun from the front left and a soft sky that only lights (not seen)
sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
sun.data.energy = 4.0
sun.data.angle = math.radians(3)
sun.rotation_euler = (math.radians(58), 0, math.radians(-40))
sc.collection.objects.link(sun)
wt = sc.world.node_tree
lp, mix, sky = wt.nodes.new("ShaderNodeLightPath"), wt.nodes.new("ShaderNodeMixShader"), wt.nodes.new("ShaderNodeBackground")
sky.inputs[0].default_value, sky.inputs[1].default_value = (0.35, 0.42, 0.6, 1), 1.0
bgn = wt.nodes["Background"]
out = next(n for n in wt.nodes if n.type == "OUTPUT_WORLD")
wt.links.new(lp.outputs["Is Camera Ray"], mix.inputs[0])
wt.links.new(sky.outputs[0], mix.inputs[1])
wt.links.new(bgn.outputs[0], mix.inputs[2])
wt.links.new(mix.outputs[0], out.inputs[0])
bpy.context.view_layer.update()
sc.render.engine = "BLENDER_EEVEE"
sc.eevee.taa_render_samples = 16
sc.render.resolution_x = sc.render.resolution_y = 256
sc.render.film_transparent = False
for pid, p in fp.PRESETS.items():
    ob = fp.place(bpy.context, fp.find(p["name"]), location=(0, 0, 0))
    loc, rot, lens = VIEWS[pid]
    cam.location = loc
    cam.rotation_euler = [math.radians(a) for a in rot]
    cam.data.lens = lens
    sc.render.filepath = os.path.join(OUT, pid + ".png")
    bpy.ops.render.render(write_still=True)
    ob.hide_render = True
    print("THUMB", sc.render.filepath)
