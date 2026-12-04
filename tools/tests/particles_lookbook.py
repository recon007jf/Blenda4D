# Looks on a Particle Group's Render page (particles_lookbook.py): picking a look sets the render settings and gives the
# group a material of its own, named after the look; a look's material changed by hand is kept (Reset Look builds it
# fresh); Custom with a material of their own renders with it; Cinematic Finish sets motion blur, a bloom compositor
# and the camera's focus, and takes them back. Renders one EEVEE frame of each look to B4D_OUT.
#   B4D_OUT=<scratch> Blender -b --factory-startup --python tools/tests/particles_lookbook.py
import math
import os
import sys

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from blenda4d import bars, kinds, managers, menus, particles as P, particles_lookbook as LB  # noqa: E402

menus.register(); bars.register(); managers.register(); bpy.utils.register_class(kinds.BLENDA4D_OT_add_kind); P.register()
OUT = os.environ.get("B4D_OUT", "/tmp")
fails = []


def check(ok, what):
    print("B4D LB", "ok" if ok else "FAIL", what, flush=True)
    if not ok:
        fails.append(what)


sc = bpy.context.scene
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
sc.frame_start = 0
bpy.ops.blenda4d.add_kind(kind=P.EMITTER)
em = bpy.context.view_layer.objects.active
g = em.b4d_pe_group
em.b4d_pe_shape, em.b4d_pe_rate, em.b4d_pe_per, em.b4d_pe_life, em.b4d_pe_speed = "SPHERE", 600.0, "SECOND", 30.0, 300.0
cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.location, cam.rotation_euler = (0, -4.0, 0.6), (math.radians(85), 0, 0)
w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0, 0, 0, 1)
sc.render.engine = "BLENDER_EEVEE"
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 640, 360, 50

check(set(LB.IDS) == set(LB.ORDER) == set(LB.LOOKS) and len(set(LB.IDS.values())) == len(LB.IDS),
      "every look has its own fixed saved-file number")
for key in LB.ORDER:
    g.b4d_pg_look = key
    lk = LB.LOOKS[key]
    mat = bpy.data.materials.get(LB.material_name(g))
    check(g.b4d_pg_render == lk["set"]["b4d_pg_render"], f"{key}: the render type is the look's")
    check(mat is not None and mat.name == f"{lk['name']} [{g.name}]", f"{key}: the group has a material named after the look")
    check(mat is not None and any(n.bl_idname == "ShaderNodeValToRGB" for n in mat.node_tree.nodes),
          f"{key}: the material colours particles over their life")
    for f in range(0, 31):
        sc.frame_set(f)
    sc.render.filepath = os.path.join(OUT, f"lookbook_{key}.png")
    bpy.ops.render.render(write_still=True)

# a look's material changed by hand is kept, and Reset Look builds it fresh
mat = bpy.data.materials[LB.material_name(g)]
ramp = next(n for n in mat.node_tree.nodes if n.bl_idname == "ShaderNodeValToRGB")
ramp.color_ramp.elements[0].color = (0.0, 0.0, 1.0, 1.0)
check(LB.edited(mat), "a hand edit is seen")
g.b4d_pg_glow = 5.0                                                   # a setting change rebuilds the group's nodes
P.rebuild(g, sc)
mat = bpy.data.materials[LB.material_name(g)]
ramp = next(n for n in mat.node_tree.nodes if n.bl_idname == "ShaderNodeValToRGB")
check(tuple(ramp.color_ramp.elements[0].color)[:3] == (0.0, 0.0, 1.0), "the hand edit survives a rebuild")
LB.reset(g)
mat = bpy.data.materials[LB.material_name(g)]
ramp = next(n for n in mat.node_tree.nodes if n.bl_idname == "ShaderNodeValToRGB")
check(tuple(ramp.color_ramp.elements[0].color)[:3] != (0.0, 0.0, 1.0) and not LB.edited(mat), "Reset Look builds it fresh")

# Custom with a material of their own renders with it; their material is never rebuilt
mine = bpy.data.materials.new("Mine"); mine.use_nodes = True
n_before = len(mine.node_tree.nodes)
g.b4d_pg_look = "CUSTOM"
g.b4d_pg_material = mine
check(LB.material_for(g) == mine and len(mine.node_tree.nodes) == n_before, "Custom renders with their own material, untouched")
g.b4d_pg_material = None
check(LB.material_for(g) is None, "Custom with no material: the usual Render material")

# Cinematic Finish
g.b4d_pg_cine = True
check(sc.render.use_motion_blur, "Cinematic Finish: motion blur on")
check(sc.compositing_node_group is not None and sc.compositing_node_group.name == LB.FINISH, "Cinematic Finish: bloom compositor")
check(cam.data.dof.use_dof and cam.data.dof.focus_object == em, "Cinematic Finish: the camera focuses on the emitter")
g.b4d_pg_cine = False
check(not sc.render.use_motion_blur and sc.compositing_node_group is None and not cam.data.dof.use_dof,
      "Cinematic Finish off takes it all back")

# Make the Portal: a ring, an emitter flinging sparks along it, gravity under the group and a glowing window, under one null
g.b4d_pg_look = "PORTAL"
sc.cursor.location = (0, 0, 1.2)
top = LB.make_portal(bpy.context, g)
kids = {o.name: o for o in top.children}
check(set(kids) == {"Portal Ring", "Portal Sparks", "Portal Window"}, "Make the Portal: ring, emitter and window under one null")
check(kids["Portal Sparks"].b4d_pe_spline == kids["Portal Ring"] and kids["Portal Sparks"].b4d_pe_group == g,
      "the portal's emitter flings this group's sparks off the ring")
check(any(k == "pt_gravity" for k, _o in P.stages_of(g, sc)), "gravity pulls the portal's sparks down")
win = kids["Portal Window"].data.materials[0]
check(win.node_tree.animation_data is not None and any("b4d_pg_window" in v.targets[0].data_path
      for d in win.node_tree.animation_data.drivers for v in d.driver.variables), "Window Glow drives the window's light")

print("LOOKBOOK", "FAILED " + str(fails) if fails else "PASSED", flush=True)
