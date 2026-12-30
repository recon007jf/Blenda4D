# Headless check of the Modeling menu (M): letters, names, what dims, and that every command changes the mesh.
#   BLENDER_USER_CONFIG=<scratch> BLENDER_USER_SCRIPTS=<scratch> Blender -b --factory-startup --python tools/tests/letter_menus_engine.py
import os
import sys

import bmesh
import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import blenda4d  # noqa: E402
from blenda4d import letter_menus, modeltools, switch  # noqa: E402

FAIL = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        FAIL.append(what)


blenda4d.register()
switch.set_mode(True)
items = {it[0]: it for it in letter_menus.MODELING if it}
check(len(items) == sum(1 for it in letter_menus.MODELING if it), f"every letter is used once ({len(items)})")
check(set("SKTWLBE") <= set(items), "the letters M had before are all there")
for key, cls in letter_menus.MENUS.items():
    letters = [it[0] for it in cls.ITEMS if it]
    check(len(letters) == len(set(letters)), f"{cls.bl_label}: every letter is used once ({''.join(letters)})")
    for name in ("Mesh", "Object Mode"):
        km = bpy.context.window_manager.keyconfigs.active.keymaps[name]
        kmi = next((k for k in km.keymap_items if k.type == key and k.active and not (k.shift or k.ctrl or k.alt or k.oskey)), None)
        check(kmi is not None and kmi.idname == "wm.call_menu" and kmi.properties.name == cls.bl_idname, f"{name}: {key} opens {cls.bl_label}")


def can():
    return {key for key, it in items.items() if letter_menus.usable(bpy.context, it)}


TOOLS = {key for key, it in items.items() if len(it) == 2 and letter_menus.entry(bpy.context, it)[0] == "tool"}
bpy.ops.object.select_all(action="DESELECT")
bpy.context.view_layer.objects.active = None
check(can() == {"I"}, f"nothing selected: only Soft Selection ({sorted(can())})")
bpy.ops.mesh.primitive_cube_add(size=2)
check(letter_menus.BLENDA4D_MT_modeling.poll(bpy.context), "the menu opens with whole objects")
check(can() == TOOLS | {"I"}, f"a whole polygon object: the tools, not the commands ({sorted(can())})")
bpy.ops.blenda4d.add_primitive(kind="cube")
check(can() == {"I"}, f"an object that is not editable yet: only Soft Selection ({sorted(can())})")


def grid(mode, pick):
    """A 4 x 4 grid in Edit Mode with the elements pick(bm) returns selected."""
    if bpy.context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=4, y_subdivisions=4, size=2)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_mode(type=mode)
    bpy.ops.mesh.select_all(action="DESELECT")
    ob = bpy.context.edit_object
    bm = bmesh.from_edit_mesh(ob.data)
    for seq in (bm.verts, bm.edges, bm.faces):
        seq.ensure_lookup_table()
    for v in bm.verts:                                      # not flat, so smoothing and mirroring have something to do
        v.co.z = 0.3 * ((v.index * 7) % 5) / 5
    for el in pick(bm):
        el.select = True
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data)
    return ob


def shape(ob):
    bm = bmesh.from_edit_mesh(ob.data)
    return (len(bm.verts), len(bm.edges), len(bm.faces),
            tuple(sorted(tuple(round(c, 4) for c in v.co) for v in bm.verts)),
            tuple(sorted(tuple(sorted(tuple(round(c, 4) for c in v.co) for v in e.verts)) for e in bm.edges)))


def run(it):
    """Run an item as the menu does."""
    if len(it) == 2:
        return modeltools.use(bpy.context, letter_menus.entry(bpy.context, it))
    mod, name = letter_menus.operator_of(bpy.context, it).split(".")
    return getattr(getattr(bpy.ops, mod), name)(**it[4]) == {"FINISHED"}


def inner(bm):
    return [f for f in bm.faces if not any(e.is_boundary for e in f.edges)]


def no_faces_inside(bm):
    bmesh.ops.delete(bm, geom=inner(bm)[:1], context="FACES")
    return [e for e in bm.edges if e.is_boundary and all(not v.is_boundary or abs(v.co.x) < .9 and abs(v.co.y) < .9 for v in e.verts)]


def two_edges(bm):
    keep = [f for f in bm.faces if f.calc_center_median().x < -.6 or f.calc_center_median().x > .6]
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f not in keep], context="FACES")
    return [e for e in bm.edges if e.is_boundary and all(abs(abs(v.co.x) - .5) < .01 for v in e.verts)]


def across(bm):
    f = inner(bm)[0]
    return [f.verts[0], f.verts[2]]


def across_edges(bm):
    f = inner(bm)[0]
    return [f.edges[0], f.edges[2]]


COMMANDS = {"D": ("EDGE", no_faces_inside), "B": ("EDGE", two_edges), "M": ("VERT", across),
            "F": ("EDGE", across_edges), "G": ("FACE", inner), "Q": ("FACE", lambda bm: inner(bm)[:1]), "N": ("FACE", inner),
            "V": ("EDGE", lambda bm: [e for e in inner(bm)[0].edges if not e.is_boundary][:1]), "H": ("FACE", lambda bm: bm.faces)}
for key, (mode, pick) in COMMANDS.items():
    ob = grid(mode, pick)
    was = shape(ob)
    check(letter_menus.usable(bpy.context, items[key]), f"{key} can be picked with a fitting selection")
    check(run(items[key]) and shape(ob) != was, f"{key} changes the mesh")

ts = bpy.context.tool_settings
was = ts.use_proportional_edit
check(run(items["I"]) and ts.use_proportional_edit != was, "I switches Soft Selection")
run(items["I"])

grid("VERT", lambda bm: ())
for key in "DBMGQNVHFR":
    check(not letter_menus.usable(bpy.context, items[key]), f"{key} is dimmed with nothing selected")
for key, it in items.items():
    if len(it) == 2 and letter_menus.entry(bpy.context, it)[0] == "tool":
        check(letter_menus.usable(bpy.context, it), f"{key} is a tool: always there")
check(letter_menus.entry(bpy.context, items["O"])[1] == "builtin.vertex_slide", "O slides points in Points")
ob = grid("EDGE", across_edges)
was = shape(ob)
check(letter_menus.usable(bpy.context, items["M"]) and run(items["M"]) and shape(ob)[2] == was[2] + 1,
      "M joins two edges at their middles, which splits the polygon between them")
check(letter_menus.entry(bpy.context, items["O"])[1] == "builtin.edge_slide", "O slides edges in Edges")

for it in letter_menus.MODELING:
    if it and len(it) == 5 and it[1] != "CONNECT":
        mod, name = it[1].split(".")
        try:
            props = getattr(getattr(bpy.ops, mod), name).get_rna_type().properties
            check(all(k in props for k in it[4]), f"{it[1]} is there")
        except KeyError:
            check(False, f"{it[1]} is there")

switch.set_mode(False)
check(not any(hasattr(bpy.types, c.bl_idname) for c in letter_menus.MENUS.values()), "the menus go with the Blender switch")
print("B4D LETTER MENUS", "FAIL" if FAIL else "ok", len(FAIL), "failed", flush=True)
