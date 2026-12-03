# Headless test of moclone_modify.py: Modify Clone on an effector, read by the Cloner's Blend and Sort clone modes.
# A Linear Cloner of six clones over three children of different shapes (a cube, an ico sphere, a cone), so each
# clone's child shows in its vertex count and its size in its matrix. Every setting must change the result: Clones
# (Sort, Blend), Modify Clone on/off and its amount, the effector's strength and a field. Iterate and Random must not
# read the value, and switching Blenda mode off takes the menu entries and rows away but keeps the clones.
#   Blender -b --factory-startup --python tools/tests/moclone_modify_engine.py
import os
import sys
import traceback

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import blenda4d  # noqa: E402,F401
from blenda4d import generators as G, kinds, switch  # noqa: E402

switch._register_mode()
from blenda4d import moclone_fx as fx, moclone_fx_ui as ui, moclone_modify as M, moclone_nodes as mn  # noqa: E402

fails = []
SHAPE = {8: "cube", 12: "ico", 6: "cone"}


def check(ok, msg):
    if not ok:
        fails.append(msg)
        print("FAIL", msg, flush=True)
    else:
        print("ok  ", msg, flush=True)


def update():
    for _ in range(2):
        G.sync_all()
        bpy.context.view_layer.update()


def select(objs):
    for o in bpy.context.scene.objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]


def setv(gen, name, value):
    owner, attr = G.slot(gen, name)
    setattr(owner, attr, value)
    gen.update_tag()


def clones(gen):
    """[(child shape, size)] of each clone, along the line."""
    update()
    dg = bpy.context.evaluated_depsgraph_get()
    out = []
    for inst in dg.object_instances:
        if inst.is_instance and inst.parent is not None and inst.parent.original == gen and inst.object.type == "MESH":
            m = inst.matrix_world
            out.append((round(m.translation.length, 3), SHAPE.get(len(inst.object.data.vertices), "?"),
                        round(m.to_scale().x, 3)))
    return [(s, z) for _d, s, z in sorted(out)]


def shapes(gen):
    return [s for s, _z in clones(gen)]


def scene():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    kids = []
    for name, add in (("A Cube", lambda: bpy.ops.mesh.primitive_cube_add(size=0.2)),
                      ("B Ico", lambda: bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.1)),
                      ("C Cone", lambda: bpy.ops.mesh.primitive_cone_add(vertices=5, radius1=0.1, depth=0.2))):
        add()
        bpy.context.object.name = name
        kids.append(bpy.context.object)
    select(kids)
    gen = kinds.KINDS["cloner"]["create"](bpy.context)
    setv(gen, "Mode", "Linear")
    setv(gen, "Count", 6)
    select([gen])
    eff = ui.create(bpy.context, "fx_plain")
    eff.b4d_fx_pos_on = False                          # only Modify Clone: the clones stay where they are
    eff.b4d_fx_modclone_on = True
    eff.b4d_fx_modclone = 100.0
    return gen, eff


def test_registered():
    check(("Blend", 2) in mn.CLONES and ("Sort", 3) in mn.CLONES, "Blend and Sort are Clones entries")
    check(M.after_effector in fx.AFTER and M.before_clones in mn.CLONE_STEPS and M.rows in ui.PARAM_ROWS,
          "the hooks are in place")


def test_sort():
    gen, eff = scene()
    setv(gen, "Clones", "Sort")
    got = shapes(gen)
    check(len(got) == 6 and set(got) == {"cone"}, f"Sort, Modify Clone 100%: every clone is the last child: {got}")
    eff.b4d_fx_modclone = 50.0
    got = shapes(gen)
    check(set(got) == {"ico"}, f"Sort, 50%: the middle child: {got}")
    eff.b4d_fx_modclone = 20.0
    got = shapes(gen)
    check(set(got) == {"cube"}, f"Sort, 20%: the first child: {got}")
    eff.b4d_fx_modclone = -100.0
    got = shapes(gen)
    check(set(got) == {"cube"}, f"Sort, -100%: held at the first child: {got}")
    eff.b4d_fx_modclone = 100.0
    eff.b4d_fx_strength = 50.0
    got = shapes(gen)
    check(set(got) == {"ico"}, f"Sort, strength 50%: halfway, the middle child: {got}")
    eff.b4d_fx_strength = 100.0
    eff.b4d_fx_modclone_on = False
    got = shapes(gen)
    check(set(got) == {"cube"}, f"Modify Clone off: the first child: {got}")


def test_blend():
    gen, eff = scene()
    setv(gen, "Clones", "Blend")
    got = clones(gen)
    check({s for s, _z in got} == {"cone"} and all(abs(z - 1) < 1e-3 for _s, z in got), f"Blend 100%: last child, full size: {got}")
    eff.b4d_fx_modclone = 50.0
    got = clones(gen)
    check({s for s, _z in got} == {"ico"} and all(abs(z - 1) < 1e-3 for _s, z in got), f"Blend 50%: middle child, full size: {got}")
    eff.b4d_fx_modclone = 40.0                         # 0.8 of the way from the cube to the ico sphere
    got = clones(gen)
    check({s for s, _z in got} == {"ico"} and all(abs(z - 0.6) < 1e-3 for _s, z in got), f"Blend 40%: ico sphere growing in, 0.6: {got}")
    eff.b4d_fx_modclone = 10.0                         # 0.2 of the way: still the cube, shrinking
    got = clones(gen)
    check({s for s, _z in got} == {"cube"} and all(abs(z - 0.6) < 1e-3 for _s, z in got), f"Blend 10%: cube shrinking, 0.6: {got}")
    setv(gen, "Clones", "Sort")
    got = clones(gen)
    check({s for s, _z in got} == {"cube"} and all(abs(z - 1) < 1e-3 for _s, z in got), f"Sort at 10% keeps full size: {got}")


def test_field():
    gen, eff = scene()
    setv(gen, "Clones", "Sort")
    before = shapes(gen)
    select([eff])
    field = ui.create(bpy.context, "fd_linear")
    field.location = (0.0, 0.0, 1.25)                  # the middle of the line of clones (Blender's Z, 0 to 2.5 m)
    field.rotation_euler = (1.5708, 0.0, 0.0)          # the field ramps along Blenda's Z (Blender's Y): turn it onto the line
    update()
    got = shapes(gen)
    check(got != before and len(set(got)) > 1, f"a Linear field spreads the clones over the children: {before} -> {got}")
    setv(gen, "Clones", "Blend")
    blended = clones(gen)
    check(len({z for _s, z in blended}) > 1, f"Blend with the field: sizes vary along the line: {blended}")


def test_iterate_random():
    gen, eff = scene()
    setv(gen, "Clones", "Iterate")
    on = shapes(gen)
    check(on == ["cube", "ico", "cone"] * 2, f"Iterate takes turns: {on}")
    eff.b4d_fx_modclone_on = False
    check(shapes(gen) == on, "Iterate does not read Modify Clone")
    setv(gen, "Clones", "Random")
    off = shapes(gen)
    eff.b4d_fx_modclone_on = True
    check(shapes(gen) == off, "Random does not read Modify Clone")


def test_switch():
    gen, eff = scene()
    setv(gen, "Clones", "Sort")
    kept = shapes(gen)
    switch._unregister_mode()
    check(mn.CLONES == [("Iterate", 0), ("Random", 1)], f"Blenda mode off: the Clones menu is back to two: {mn.CLONES}")
    check(not mn.PICK_ATTRS and not mn.CLONE_STEPS and M.after_effector not in fx.AFTER and M.rows not in ui.PARAM_ROWS,
          "Blenda mode off: no hooks left")
    check(not hasattr(bpy.types.Object, "b4d_fx_modclone"), "Blenda mode off: the settings are gone from the interface")
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    n = sum(1 for i in dg.object_instances if i.is_instance and i.parent is not None and i.parent.original == gen)
    check(n == 6, f"Blenda mode off: the Cloner still makes its clones ({n})")
    switch._register_mode()
    check(mn.CLONES.count(("Sort", 3)) == 1 and mn.PICK_ATTRS == M.PICKS, "on again: each entry once")
    check(shapes(gen) == kept, "on again: the same clones")


for t in (test_registered, test_sort, test_blend, test_field, test_iterate_random, test_switch):
    try:
        t()
    except Exception:
        traceback.print_exc()
        fails.append("exception in " + t.__name__)
print("MOCLONE MODIFY RESULT", "PASS" if not fails else f"FAIL {len(fails)}: {fails}", flush=True)
