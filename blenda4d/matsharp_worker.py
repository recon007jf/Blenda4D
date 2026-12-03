# SPDX-License-Identifier: GPL-3.0-or-later
"""A sharp material preview, rendered in a hidden Blender so the open scene is never touched (matsharp.py).

  Blender -b --factory-startup --python matsharp_worker.py -- <material.blend> <material name> <size> <out.png>

The material is read from the .blend the open Blender wrote it to, put on a ball and rendered with EEVEE on a clear
background at size x size pixels. This file uses only Blender's own Python API; it does not load the add-on."""
import math
import sys

import bpy


def main(blend, name, size, out):
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    with bpy.data.libraries.load(blend, link=False) as (src, dst):
        dst.materials = [name]
    mat = dst.materials[0]
    scene = bpy.context.scene
    for n in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            scene.render.engine = n
            break
        except TypeError:
            continue
    try:
        scene.eevee.taa_render_samples = 32
    except AttributeError:
        pass
    r = scene.render
    r.resolution_x = r.resolution_y = size
    r.resolution_percentage = 100
    r.film_transparent = True
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGBA"
    r.filepath = out
    world = bpy.data.worlds.new("preview light")
    try:
        world.use_nodes = True
    except AttributeError:
        pass
    bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs["Color"].default_value = (0.5, 0.5, 0.52, 1)
    bg.inputs["Strength"].default_value = 0.3     # tuned to look like Blender's own 128 px preview
    scene.world = world
    mesh = bpy.data.meshes.new("ball")
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=96, v_segments=48, radius=1.0, calc_uvs=True)
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = True
    mesh.materials.append(mat)
    ball = bpy.data.objects.new("ball", mesh)
    scene.collection.objects.link(ball)
    for nm, energy, rot in (("key", 3.0, (45, 0, -45)), ("fill", 0.4, (70, 0, 140))):
        sun = bpy.data.objects.new(nm, bpy.data.lights.new(nm, "SUN"))
        sun.data.energy = energy
        sun.rotation_euler = tuple(math.radians(a) for a in rot)
        scene.collection.objects.link(sun)
    cam = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 2.3
    cam.location = (0, -6, 0)
    cam.rotation_euler = (math.radians(90), 0, 0)
    scene.collection.objects.link(cam)
    scene.camera = cam
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    a = sys.argv[sys.argv.index("--") + 1:]
    main(a[0], a[1], int(a[2]), a[3])
