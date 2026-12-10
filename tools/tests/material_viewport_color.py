# Solid view shows a material in its Viewport Display colour, which Blender keeps apart from the shader. Blenda keeps the
# two the same when the shader plainly has one colour (matman.keep_viewport_color): on a change and on opening a file.
#   Blender -b --factory-startup --python tools/tests/material_viewport_color.py
# Prints "ok"/"FAIL" per check and "B4D MATCOLOR PASS" or "B4D MATCOLOR FAIL".
import os
import sys
import tempfile

import bpy

ROOT = os.environ.get("B4D_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from blenda4d import matman  # noqa: E402

fails = []


def check(ok, msg):
    (fails.append(msg) if not ok else None)
    print("ok  " if ok else "FAIL", msg, flush=True)


def near(a, b):
    return all(abs(x - y) < 1e-3 for x, y in zip(a, b))


PURPLE, BLUE = (0.6, 0.1, 0.8), (0.1, 0.2, 0.9)
m = bpy.data.materials.new("Blue")
m.use_nodes = True
bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
bsdf.inputs["Base Color"].default_value = (*PURPLE, 1.0)
m.use_fake_user = True
m.diffuse_color = (*BLUE, 1.0)                       # out of step, as in a file made before the fix
path = os.path.join(tempfile.mkdtemp(), "matcolor.blend")
bpy.ops.wm.save_as_mainfile(filepath=path)

bpy.app.handlers.load_post.append(matman._viewport_colors)
bpy.app.handlers.depsgraph_update_post.append(matman._viewport_colors)
bpy.ops.wm.open_mainfile(filepath=path)
m = bpy.data.materials["Blue"]
check(near(m.diffuse_color, PURPLE), f"opening the file: viewport colour follows the shader ({tuple(m.diffuse_color)[:3]})")

me = bpy.data.meshes.new("Ball")
ob = bpy.data.objects.new("Ball", me)
bpy.context.scene.collection.objects.link(ob)
me.materials.append(m)                               # a material in use, as the Sphere's is
bpy.context.view_layer.update()
bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
bsdf.inputs["Base Color"].default_value = (0.9, 0.5, 0.1, 1.0)
bpy.context.view_layer.update()
check(near(m.diffuse_color, (0.9, 0.5, 0.1)), f"changing the Base Color: viewport colour follows ({tuple(m.diffuse_color)[:3]})")

m.diffuse_color = (0.2, 0.2, 0.2, 0.25)
matman.keep_viewport_color(m)
check(abs(m.diffuse_color[3] - 0.25) < 1e-4, "the viewport alpha is kept")

tex = m.node_tree.nodes.new("ShaderNodeTexChecker")
m.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
m.diffuse_color = (0.3, 0.3, 0.3, 1.0)
matman.keep_viewport_color(m)
check(near(m.diffuse_color, (0.3, 0.3, 0.3)), "a textured Base Color leaves the viewport colour alone")

v = bpy.data.materials.new("Gas")
v.use_nodes = True
nt = v.node_tree
out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
for lk in list(out.inputs["Surface"].links):
    nt.links.remove(lk)
v.diffuse_color = (0.5, 0.2, 0.4, 0.15)
matman.keep_viewport_color(v)
check(near(v.diffuse_color, (0.5, 0.2, 0.4)), "a material with no surface shader keeps its own viewport colour")

print("B4D MATCOLOR", "FAIL " + "; ".join(fails) if fails else "PASS", flush=True)
