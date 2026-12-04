# Headless test of the tags in more_tags.py: each one goes on and off through the Object Manager's tag functions, and
# its rows change what Blender evaluates (display, ray visibility, creases, Stop, Boolean, noise, Align to Path,
# Delta Mush, Point Cache, MoClone Cache, Pose Morph).
#   BLENDER_USER_CONFIG=<scratch> Blender -b --factory-startup --python tools/tests/more_tags_engine.py
import math
import os
import sys
import tempfile

import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import blenda4d  # noqa: E402

blenda4d.register()
blenda4d.switch.set_mode(True)
from blenda4d import more_tags as mt, om_menu, tag_pages  # noqa: E402

FAIL = []
C = bpy.context


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


def mesh(name, loc=(0, 0, 0), size=1.0, cuts=0):
    bpy.ops.mesh.primitive_cube_add(size=size, location=loc)
    ob = C.active_object
    ob.name = name
    for k in [k for k in ob.keys() if k.startswith("b4d")]:
        del ob[k]
    if cuts:
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.subdivide(number_cuts=cuts)
        bpy.ops.object.mode_set(mode="OBJECT")
    return ob


def ev(ob):
    return ob.evaluated_get(C.evaluated_depsgraph_get())


def tag(ob, key, on=True):
    return om_menu.add(C, ob, key) if on else om_menu.remove(C, ob, key)


for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob)
a = mesh("A")
t = a.b4d_xtag

# every tag is in the menu, in a menu that exists
for k, sp in mt.SPECS.items():
    check(k in om_menu.TAGS and sp[0] in om_menu.MENUS, f"{sp[1]} listed in {sp[0]} tags")

# Display
check(tag(a, "DISPLAY") and om_menu.has(a, "DISPLAY") and a.display_type == "TEXTURED", "Display: fresh tag changes nothing")
t.disp_use_shading, t.disp_shading = True, "LINES"
check(a.display_type == "WIRE", "Display: Lines draws the edges only")
t.disp_shading = "GOURAUD_LINES"
check(a.display_type == "TEXTURED" and a.show_wire, "Display: Gouraud (Lines) shades with edges")
t.disp_use_style, t.disp_style = True, "BOX"
check(a.display_type == "BOUNDS", "Display: Box style")
tag(a, "DISPLAY", False)
check(not om_menu.has(a, "DISPLAY") and a.display_type == "TEXTURED" and not a.show_wire, "Display: removed, drawn as before")

# Compositing
tag(a, "COMPOSITING")
check(om_menu.has(a, "COMPOSITING") and t.comp_rays, "Compositing: on, seen by rays")
t.comp_rays = False
check(not a.visible_diffuse and not a.visible_glossy and not a.visible_transmission, "Compositing: Seen by Rays off hides it from GI, reflection, refraction")
a.visible_camera = False
t.comp_buffer, t.comp_buffer_id = True, 4
check(a.pass_index == 4 and C.scene.view_layers[0].use_pass_object_index, "Compositing: Object Buffer sets the index and the pass")
tag(a, "COMPOSITING", False)
check(a.visible_camera and a.visible_diffuse and a.pass_index == 0 and not om_menu.has(a, "COMPOSITING"), "Compositing: removed, visibility back")

# Motion Blur
tag(a, "MOTION_BLUR")
a.cycles.use_deform_motion = False
tag(a, "MOTION_BLUR", False)
check(a.cycles.use_deform_motion and not om_menu.has(a, "MOTION_BLUR"), "Motion Blur: on and off")

# UVW
check(om_menu.has(a, "UVW"), "UVW: an object with a UV map shows the tag")
tag(a, "UVW", False)
check(len(a.data.uv_layers) == 0 and not om_menu.has(a, "UVW"), "UVW: removed with its UV maps")
tag(a, "UVW")
check([u.name for u in a.data.uv_layers] == ["UVW"], "UVW: a new tag is a UV map named UVW")

# SDS Weighting under a subdivision
s = mesh("S", (5, 0, 0))
sub = s.modifiers.new("Sub", "SUBSURF"); sub.levels = 2
before = max(v.co.x for v in ev(s).data.vertices)
tag(s, "SDS_WEIGHT")
for e in s.data.edges:
    e.select = True
C.view_layer.objects.active = s
bpy.ops.blenda4d.xtag_crease(what="EDGE")
after = max(v.co.x for v in ev(s).data.vertices)
check(om_menu.has(s, "SDS_WEIGHT") and after > before + 0.05, f"SDS Weighting: weighted edges stay sharp ({before:.3f} -> {after:.3f})")
bpy.ops.blenda4d.xtag_crease(what="CLEAR")
check(abs(max(v.co.x for v in ev(s).data.vertices) - before) < 1e-4, "SDS Weighting: Clear All")
tag(s, "SDS_WEIGHT", False)
check(s.data.attributes.get("crease_edge") is None, "SDS Weighting: removed")

# Boolean
b = mesh("B", (5.5, 0.5, 0.5))
n0 = len(ev(s).data.vertices)
s.modifiers.remove(sub)
n0 = len(ev(s).data.vertices)
tag(s, "BOOLEAN")
s.modifiers[mt.BOOLEAN].object = b
s.b4d_xtag.bool_hide = True
check(len(ev(s).data.vertices) != n0 and b.display_type == "WIRE", "Boolean: B cut out of A, B shown as a wire")
tag(s, "BOOLEAN", False)
check(len(ev(s).data.vertices) == n0 and b.display_type == "TEXTURED", "Boolean: removed")

# Stop: a deformer and a generator above leave the tagged object alone
from blenda4d import kinds  # noqa: E402
st = mesh("StopMe", (0, 5, 0), cuts=3)
C.view_layer.objects.active = st
for o in C.view_layer.objects:
    o.select_set(o == st)
made = {}
for kind in ("bend", "subdivision"):
    try:
        bpy.ops.blenda4d.add_kind(kind=kind)
        made[kind] = C.active_object
    except Exception as ex:
        print("could not make", kind, ex)
mods = lambda: sorted(m.name for m in st.modifiers)  # noqa: E731
print("modifiers on StopMe:", mods(), "parents", st.parent and st.parent.name, {k: (v.name, v.parent and v.parent.name) for k, v in made.items()})
had = mods()
tag(st, "STOP")
check(om_menu.has(st, "STOP") and len(mods()) < len(had), f"Stop: generators and deformers leave it ({had} -> {mods()})")
st.b4d_xtag.stop_def = False
mid = mods()
tag(st, "STOP", False)
check(mods() == had and len(mid) > len(mods()) - len(had) + 0, f"Stop: removed, all back ({mods()})")

# Vibrate (delta channels; the object's own keys stay)
v = mesh("V", (0, -5, 0))
v.keyframe_insert("location", frame=1)
tag(v, "VIBRATE")
v.b4d_xtag.vib_pos = True
pts = []
for f in (1, 7, 13, 19):
    C.scene.frame_set(f)
    pts.append(v.matrix_world.translation.copy())
check(len({tuple(round(c, 4) for c in p) for p in pts}) == 4 and all((p - Vector((0, -5, 0))).length < 0.3 for p in pts),
      "Vibrate: position wanders, within the amplitude")
v.b4d_xtag.vib_rot = True
C.scene.frame_set(9)
check(v.matrix_world.to_euler().z != 0.0, "Vibrate: rotation too")
tag(v, "VIBRATE", False)
C.scene.frame_set(9)
check((v.matrix_world.translation - Vector((0, -5, 0))).length < 1e-5 and abs(v.matrix_world.to_euler().z) < 1e-6, "Vibrate: removed, still again")
check(v.animation_data.action is not None, "Vibrate: the object's own keys stay")

# Vibrate rows are Y-up like the Coord page: shown Y is Blender's Z, the vertical axis
import math
from blenda4d import coords
y = mesh("VY", (0, 5, 0))
tag(y, "VIBRATE")
t = y.b4d_xtag
t.vib_rot = True
t.vib_rot_amp_y = (0.0, math.radians(30.0), 0.0)
check(tuple(round(c, 5) for c in t.vib_rot_amp) == (0.0, 0.0, round(math.radians(30.0), 5)), "Vibrate: Y rotation amplitude is stored on Blender's Z")
eul = []
for f in (3, 9, 15, 21):
    C.scene.frame_set(f)
    eul.append(y.matrix_world.to_euler())
check(all(abs(e.x) < 1e-6 and abs(e.y) < 1e-6 for e in eul) and len({round(e.z, 4) for e in eul}) > 1,
      "Vibrate: Y rotation wobbles around the vertical axis only")
t.vib_rot = False
t.vib_pos = True
t.vib_pos_amp_y = (0.0, 0.5, 0.0)
pos = []
for f in (3, 9, 15, 21):
    C.scene.frame_set(f)
    pos.append(y.matrix_world.translation.copy())
check(all(abs(q.x) < 1e-6 and abs(q.y - 5) < 1e-6 for q in pos) and len({round(q.z, 4) for q in pos}) > 1,
      "Vibrate: Y position moves up and down only")
t.vib_scl_amp_y = (0.1, 0.2, 0.3)
check(tuple(round(c, 5) for c in t.vib_scl_amp) == (0.1, 0.3, 0.2) and tuple(round(c, 5) for c in t.vib_scl_amp_y) == (0.1, 0.2, 0.3),
      "Vibrate: scale rows swap both ways")
check(coords.swap(coords.swap((1, 2, 3))) == (1, 2, 3) and tuple(y.b4d_rot) == tuple(math.degrees(c) for c in coords.swap(y.rotation_euler)),
      "Vibrate: same swap as the Coord page")
t["vib_rot_amp"] = (0.0, 0.0, math.radians(45.0))      # as an older file stores it
check(round(math.degrees(t.vib_rot_amp_y[1]), 4) == 45.0, "Vibrate: older files show their values on the Y-up rows")
tag(y, "VIBRATE", False)

# Motion Camera
bpy.ops.object.camera_add(location=(0, -10, 2))
cam = C.active_object
check(not om_menu.add(C, a, "MOTION_CAMERA"), "Motion Camera: cameras only")
tag(cam, "MOTION_CAMERA")
rots = set()
for f in (1, 10, 20):
    C.scene.frame_set(f)
    rots.add(tuple(round(c, 5) for c in cam.matrix_world.to_euler()))
check(len(rots) == 3, "Motion Camera: the camera shakes")
cam.b4d_xtag.mcam_strength = 0
C.scene.frame_set(10)
check(abs(cam.matrix_world.to_euler().x) < 1e-6, "Motion Camera: Strength 0 holds it still")
cam.b4d_xtag.mcam_rot_amp_y = (0.01, 0.02, 0.03)
check(tuple(round(c, 5) for c in cam.b4d_xtag.mcam_rot_amp) == (0.01, 0.03, 0.02), "Motion Camera: rows are Y-up")
cam.b4d_xtag.mcam_pos_amp_y = (0.1, 0.2, 0.3)
check(tuple(round(c, 5) for c in cam.b4d_xtag.mcam_pos_amp) == (0.1, 0.3, 0.2), "Motion Camera: position rows are Y-up")
tag(cam, "MOTION_CAMERA", False)

# Align to Path
p = mesh("P", (0, 0, 0))
p.location = (0, 0, 0); p.keyframe_insert("location", frame=1)
p.location = (10, 0, 0); p.keyframe_insert("location", frame=21)
tag(p, "ALIGN_PATH")
C.scene.frame_set(10)
z = p.matrix_world.to_3x3().col[1].normalized()            # Blenda's Z is Blender's Y
check(p.b4d_xtag.path_axis == "TRACK_Y" and z.x > 0.95, f"Align to Path: Z faces the way it moves ({tuple(round(c, 2) for c in z)})")
items = {i.identifier: i.name for i in p.b4d_xtag.bl_rna.properties["path_axis"].enum_items}
check(items["TRACK_Y"] == "Z" and items["TRACK_Z"] == "Y" and items["TRACK_NEGATIVE_Z"] == "-Y", "Align to Path: axis names are Y-up")
p.b4d_xtag.path_axis = "TRACK_Z"
check(p.constraints[0].track_axis == "TRACK_Z", "Align to Path: picking Y sets Blender's Z")
p.constraints[0].track_axis = "TRACK_NEGATIVE_X"
check(p.b4d_xtag.path_axis == "TRACK_NEGATIVE_X", "Align to Path: shows an axis set in plain Blender")
p.b4d_xtag.path_axis = "TRACK_Y"
check(p.b4d_xtag.path_helper is not None and p.b4d_xtag.path_helper.get("b4d_internal"), "Align to Path: its helper is kept out of the Object Manager")
tag(p, "ALIGN_PATH", False)
check(p.b4d_xtag.path_helper is None and not p.constraints, "Align to Path: removed with its helper")

# Annotation, To Do, User Data
tag(a, "ANNOTATION"); a.b4d_xtag.note_text = "Fix the seam"
check(om_menu.has(a, "ANNOTATION"), "Annotation: on")
tag(a, "TODO")
C.view_layer.objects.active = a
bpy.ops.blenda4d.xtag_todo(add=True)
check(len(a.b4d_xtag.todo) == 2, "To Do: items")
tag(a, "USER_DATA")
bpy.ops.blenda4d.xtag_user_data(kind="FLOAT")
bpy.ops.blenda4d.xtag_user_data(kind="COLOR")
check(mt.user_keys(a) == ["Float", "Color"] and a["Float"] == 0.0, "User Data: settings added")
tag(a, "USER_DATA", False)
check("Float" not in a.keys() and "Color" not in a.keys(), "User Data: removed with its settings")
for k in ("ANNOTATION", "TODO"):
    tag(a, k, False)
check(not om_menu.has(a, "TODO") and not len(a.b4d_xtag.todo), "Annotation and To Do: removed")

# Delta Mush
d = mesh("D", (0, 10, 0), cuts=4)
tw = d.modifiers.new("Twist", "SIMPLE_DEFORM"); tw.angle = 1.0
n_twist = [tuple(v.co) for v in ev(d).data.vertices]
tag(d, "DELTA_MUSH")
check(om_menu.has(d, "DELTA_MUSH") and [tuple(v.co) for v in ev(d).data.vertices] != n_twist, "Delta Mush: smooths the twist")
tag(d, "DELTA_MUSH", False)

# Point Cache: record a keyed twist, drop the twist, the recording still plays it
tmp = tempfile.mkdtemp()
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(tmp, "pc.blend"))
d = bpy.data.objects["D"]
tw = d.modifiers["Twist"]
tw.angle = 0.0; tw.keyframe_insert("angle", frame=1)
tw.angle = 2.0; tw.keyframe_insert("angle", frame=C.scene.frame_end)
C.scene.frame_set(C.scene.frame_end)
want = [tuple(round(c, 3) for c in v.co) for v in ev(d).data.vertices]
tag(d, "POINT_CACHE")
C.view_layer.objects.active = d
bpy.ops.blenda4d.xtag_point_cache()
d.modifiers.remove(d.modifiers["Twist"])
C.scene.frame_set(C.scene.frame_end)
got = [tuple(round(c, 3) for c in v.co) for v in ev(d).data.vertices]
check(os.path.exists(bpy.path.abspath(d.modifiers[mt.POINT_CACHE].filepath)) and got == want, "Point Cache: plays back what was recorded")
tag(d, "POINT_CACHE", False)

# Pose Morph: a base pose and a pose to edit; Animate mixes them by strength
pm = mesh("PM", (0, 20, 0))
check(tag(pm, "POSE_MORPH") and [k.name for k in mt.poses(pm)] == ["Base Pose", "Pose 0"], "Pose Morph: base pose and Pose 0")
check(pm.b4d_xtag.pm_mode == "EDIT" and pm.show_only_shape_key and pm.active_shape_key_index == 1, "Pose Morph: Edit shows the picked pose")
base = [tuple(v.co) for v in pm.data.vertices]
for d_ in pm.data.shape_keys.key_blocks["Pose 0"].data:
    d_.co.z += 2.0
pm.b4d_xtag.pm_mode = "ANIMATE"
check(not pm.show_only_shape_key and pm.active_shape_key_index == 0, "Pose Morph: Animate shows the mix")
check(pm.data.shape_keys.key_blocks["Pose 0"].value == 0.0 and all(abs(v.co.z - b[2]) < 1e-6 for v, b in zip(ev(pm).data.vertices, base)), "Pose Morph: a new pose starts at no strength")
pm.data.shape_keys.key_blocks["Pose 0"].value = 0.5
z = [round(v.co.z - b[2], 3) for v, b in zip(ev(pm).data.vertices, base)]
check(all(abs(dz - 1.0) < 1e-3 for dz in z), f"Pose Morph: half strength moves the points half way ({z[0]})")
pm.b4d_xtag.pm_mode = "EDIT"
C.view_layer.objects.active = pm
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.blenda4d.xtag_pose(action="ADD")
check(pm.mode == "EDIT" and [k.name for k in mt.poses(pm)] == ["Base Pose", "Pose 0", "Pose 1"] and pm.active_shape_key_index == 2,
      "Pose Morph: Add Pose in edit mode, picked, still editing")
bpy.ops.blenda4d.xtag_pose(action="PICK", index=1)
check(pm.active_shape_key_index == 1, "Pose Morph: pick a pose")
bpy.ops.blenda4d.xtag_pose(action="REMOVE", index=2)
bpy.ops.blenda4d.xtag_pose(action="REMOVE", index=0)
check([k.name for k in mt.poses(pm)] == ["Base Pose", "Pose 0"] and pm.mode == "EDIT", "Pose Morph: remove a pose; the base stays")
tag(pm, "POSE_MORPH", False)
check(not om_menu.has(pm, "POSE_MORPH") and pm.data.shape_keys is None and pm.mode == "EDIT", "Pose Morph: removed")
bpy.ops.object.mode_set(mode="OBJECT")

# Made in plain Blender: Blender's own settings, modifiers, custom properties and shape keys show as the tags
nb = mesh("Plain", (0, 30, 0))
check([k for k in mt.SPECS if om_menu.has(nb, k)] == ["UVW"], "plain Blender: a fresh cube has only its UVW tag (its UV map)")
nb.display_type, nb.show_wire = "SOLID", True
check(om_menu.has(nb, "DISPLAY"), "plain Blender: a drawing style shows as the Display tag")
mt._adopt_now()
tn = nb.b4d_xtag
check(tn.display_on and tn.disp_use_shading and tn.disp_shading == "QUICK_LINES" and nb.display_type == "SOLID" and nb.show_wire,
      "plain Blender: the Display tag reads Quick Shading (Lines), and Blender's settings stay")
tn.disp_shading = "LINES"
check(nb.display_type == "WIRE" and not nb.show_wire, "plain Blender: the adopted Display tag still drives the object")
tag(nb, "DISPLAY", False)
check(nb.display_type == "TEXTURED" and not om_menu.has(nb, "DISPLAY"), "plain Blender: Display removed")
nb.display_type = "BOUNDS"; om_menu.has(nb, "DISPLAY"); mt._adopt_now()
check(tn.disp_use_style and tn.disp_style == "BOX" and nb.display_type == "BOUNDS", "plain Blender: bounds show as Style Box")
tag(nb, "DISPLAY", False)
nb.visible_camera = False
check(om_menu.has(nb, "COMPOSITING"), "plain Blender: ray visibility shows as the Compositing tag")
nb.visible_camera = True; nb.pass_index = 5
check(om_menu.has(nb, "COMPOSITING") and tn.comp_buffer and tn.comp_buffer_id == 5, "plain Blender: a pass index is the Object Buffer and its ID")
mt._adopt_now(); nb.pass_index = 0
check(om_menu.has(nb, "COMPOSITING"), "plain Blender: a found Compositing tag stays once its settings are back to the defaults")
tag(nb, "COMPOSITING", False)
check(nb.pass_index == 0 and not om_menu.has(nb, "COMPOSITING"), "plain Blender: Compositing removed")
if getattr(nb, "cycles", None) is not None:
    nb.cycles.motion_steps = 3
    check(om_menu.has(nb, "MOTION_BLUR"), "plain Blender: per-object blur settings show as the Motion Blur tag")
    tag(nb, "MOTION_BLUR", False)
    check(nb.cycles.motion_steps == 1 and not om_menu.has(nb, "MOTION_BLUR"), "plain Blender: Motion Blur removed")
nb["Speed"] = 2.0
check(om_menu.has(nb, "USER_DATA") and mt.user_keys(nb) == ["Speed"], "plain Blender: a custom property shows as User Data")
tag(nb, "USER_DATA", False)
check("Speed" not in nb.keys() and not om_menu.has(nb, "USER_DATA"), "plain Blender: User Data removed")
for key, kind in (("DELTA_MUSH", "CORRECTIVE_SMOOTH"), ("POINT_CACHE", "MESH_CACHE"), ("BOOLEAN", "BOOLEAN")):
    m = nb.modifiers.new("Made in Blender", kind)
    check(om_menu.has(nb, key) and mt.mod(nb, key) == m, f"plain Blender: a {kind} modifier shows as the {mt.SPECS[key][1]} tag")
    tag(nb, key, False)
    check(not len(nb.modifiers), f"plain Blender: {mt.SPECS[key][1]} removed")
nb.shape_key_add(name="Basis"); nb.shape_key_add(name="Smile")
check(om_menu.has(nb, "POSE_MORPH") and [k.name for k in mt.poses(nb)] == ["Basis", "Smile"], "plain Blender: shape keys show as the Pose Morph tag")
check(nb.b4d_xtag.pm_mode == "ANIMATE", "plain Blender: unpinned shape keys read as Animate")
nb.show_only_shape_key = True
check(nb.b4d_xtag.pm_mode == "EDIT", "plain Blender: a pinned shape key reads as Edit")

# Every Boolean, Corrective Smooth and Mesh Cache modifier is a tag of its own, not just the first of its kind
mo = mesh("Multi", (0, 12, 0))
b1, b2 = mesh("B1", (0.4, 12, 0.4)), mesh("B2", (-0.4, 12, -0.4))
mb1, mb2 = mo.modifiers.new("Cut 1", "BOOLEAN"), mo.modifiers.new("Cut 2", "BOOLEAN")
mb1.object, mb2.object = b1, b2
ms1, ms2 = mo.modifiers.new("Smooth 1", "CORRECTIVE_SMOOTH"), mo.modifiers.new("Smooth 2", "CORRECTIVE_SMOOTH")
mc1, mc2 = mo.modifiers.new("Cache 1", "MESH_CACHE"), mo.modifiers.new("Cache 2", "MESH_CACHE")
C.view_layer.update()
mt.sync_further(C.scene)
keys = [k for _i, k in om_menu.tags(mo)]
want = ["BOOLEAN", "BOOLEAN|Cut 2", "DELTA_MUSH", "DELTA_MUSH|Smooth 2", "POINT_CACHE", "POINT_CACHE|Cache 2"]
check(all(k in keys for k in want), f"Several: each modifier is a tag ({keys})")
check(mt.tag_mods(mo) == {mb1, mb2, ms1, ms2, mc1, mc2}, "Several: tag_mods lists all six")
check(mt.mod(mo, "BOOLEAN") == mb1 and mt.mod(mo, "BOOLEAN|Cut 2") == mb2 and mt.mod(mo, "BOOLEAN|Cut 1") is None,
      "Several: the first stays the kind's own tag, not twice")
check(om_menu.TAGS["BOOLEAN|Cut 2"][0] not in om_menu.MENUS and om_menu.TAGS["BOOLEAN|Cut 2"][1] == "Boolean",
      "Several: further tags are named for their kind and stay out of the Add menus")
check("BOOLEAN|Cut 2" in tag_pages.EXTRA_PAGES and om_menu.tag_icon("BOOLEAN|Cut 2") == om_menu.tag_icon("BOOLEAN"),
      "Several: each has a page and its kind's picture")
check(not om_menu.add(C, mo, "BOOLEAN|Cut 2"), "Several: a further tag can't be added from a menu")
wm = C.window_manager
t = mo.b4d_xtag
wm.b4d_am_subject = "OTAG:Multi:BOOLEAN|Cut 2"
t.bool_quality = False
check(mb2.solver == "FLOAT" and mb1.solver == "EXACT", "Several: High Quality on the second page sets the second modifier only")
t.bool_hide = True
check(b2.display_type == "WIRE" and b2.hide_render and b1.display_type != "WIRE", "Several: Hide Object B hides the second B only")
check(t.bool_hide and not t.bool_quality, "Several: the page reads its own modifier")
wm.b4d_am_subject = "OTAG:Multi:BOOLEAN"
check(not t.bool_hide and t.bool_quality, "Several: the first page reads the first modifier")
wm.b4d_am_subject = ""
om_menu.remove(C, mo, "BOOLEAN|Cut 2")
check(mo.modifiers.get("Cut 2") is None and mo.modifiers.get("Cut 1") is not None and b2.display_type == "TEXTURED" and not b2.hide_render,
      "Several: removing the second tag takes off only its modifier and shows its B again")
ms2.name = "Smooth Two"
mt.sync_further(C.scene)
check("DELTA_MUSH|Smooth Two" in om_menu.TAGS and "DELTA_MUSH|Smooth 2" not in om_menu.TAGS and "BOOLEAN|Cut 2" not in om_menu.TAGS,
      "Several: keys follow renames and go with their modifiers")
ot = mesh("Other", (0, 15, 0))
ot.modifiers.new("Smooth Two", "CORRECTIVE_SMOOTH")
check(om_menu.has(ot, "DELTA_MUSH") and not om_menu.has(ot, "DELTA_MUSH|Smooth Two"), "Several: a same-named first modifier elsewhere is not shown twice")
om_menu.remove(C, mo, "DELTA_MUSH")
mt.sync_further(C.scene)
check(mt.mod(mo, "DELTA_MUSH") == ms2 and "DELTA_MUSH|Smooth Two" not in om_menu.TAGS, "Several: when the first goes, the next becomes the kind's own tag")

# MoClone Cache on a Cloner
c = mesh("Clonee", (0, -15, 0))
for o in C.view_layer.objects:
    o.select_set(o == c)
C.view_layer.objects.active = c
try:
    bpy.ops.blenda4d.add_kind(kind="cloner")
    cl = C.active_object
except Exception as ex:
    cl = None
    print("cloner", ex)
check(cl is not None and cl.get("b4d_type") == "cloner", "a Cloner to cache")
if cl is not None:
    check(not om_menu.add(C, a, "MG_CACHE") and tag(cl, "MG_CACHE"), "MoClone Cache: Cloners only")
    C.view_layer.objects.active = cl
    C.scene.frame_end = 5
    C.scene.frame_set(3)
    bpy.ops.blenda4d.xtag_mg_cache(clear=False)
    m = cl.modifiers[mt.MG_CACHE]
    check(list(cl.get("b4d_mg_baked", [])) == [1, 5] and list(cl.modifiers).index(m) == len(cl.modifiers) - 1, "MoClone Cache: baked, last in the stack")
    def amount():
        g = ev(cl).evaluated_geometry()
        ip = g.instances_pointcloud()
        return (len(g.mesh.vertices) if g.mesh else 0) + (len(ip.points) if ip else 0)
    live = amount()
    others = [mm for mm in cl.modifiers if mm != m]
    for mm in others:
        mm.show_viewport = False                       # the Cloner's own work switched off: the cache still plays
    check(live > 0 and amount() == live, f"MoClone Cache: plays the clones from the bake ({live} -> {amount()})")
    for mm in others:
        mm.show_viewport = True
    bpy.ops.blenda4d.xtag_mg_cache(clear=True)
    check(cl.get("b4d_mg_baked") is None, "MoClone Cache: cleared")
    tag(cl, "MG_CACHE", False)
    check(cl.modifiers.get(mt.MG_CACHE) is None, "MoClone Cache: removed")

print("RESULT", "FAIL" if FAIL else "PASS", FAIL)
sys.exit(1 if FAIL else 0)