# Headless test of moclone_multishader.py: a Cloner deals materials from a list out to its clones. A Linear Cloner of
# six clones over two children (a cube and an ico sphere, taking turns) and three materials (Red, Green, Blue). Each
# clone's child and material are read from the evaluated instances. Every setting must change the result: the switch,
# each mode, the seed, the list order, adding and removing, an empty slot; the children keep taking turns; a Cloner
# without the Multi Shader keeps its nodes; switching Blenda mode off takes the tab away and keeps the clones.
#   Blender -b --factory-startup --python tools/tests/moclone_multishader_engine.py
import os
import sys
import traceback

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import blenda4d  # noqa: E402,F401
from blenda4d import generators as G, kinds, moclone_fx as fx, switch  # noqa: E402

switch._register_mode()
from blenda4d import moclone_multishader as M, moclone_nodes as mn  # noqa: E402

fails = []
SHAPE = {8: "cube", 12: "ico"}
S = {}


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


def clones():
    """[(child, material)] along the row."""
    update()
    dg = bpy.context.evaluated_depsgraph_get()
    out = []
    for inst in dg.object_instances:
        if inst.is_instance and inst.parent is not None and inst.parent.original == S["gen"] and inst.object.type == "MESH":
            me = inst.object.data
            used = me.materials[me.polygons[0].material_index] if len(me.materials) and len(me.polygons) else None
            mat = used.name if used else None                # the faces' material (Set Material adds a slot)
            out.append((round(inst.matrix_world.translation.x, 3), SHAPE.get(len(me.vertices), "?"), mat))
    return [(s, m) for _x, s, m in sorted(out)]


def mats():
    return [m for _s, m in clones()]


def setv(gen, name, value):
    owner, attr = G.slot(gen, name)
    setattr(owner, attr, value)
    gen.update_tag()


def edit(what, index=0):
    return bpy.ops.blenda4d.ms_edit(owner=S["gen"].name, what=what, index=index)


def scene():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    for m in list(bpy.data.materials):
        bpy.data.materials.remove(m)
    kids = []
    for name, add in (("A Cube", lambda: bpy.ops.mesh.primitive_cube_add(size=0.2)),
                      ("B Ico", lambda: bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.1))):
        add()
        bpy.context.object.name = name
        kids.append(bpy.context.object)
    for o in bpy.context.scene.objects:
        o.select_set(o in kids)
    bpy.context.view_layer.objects.active = kids[0]
    gen = kinds.KINDS["cloner"]["create"](bpy.context)
    setv(gen, "Mode", "Linear")
    setv(gen, "Count", 6)
    setv(gen, "Position", (100.0, 0.0, 0.0))
    S["gen"] = gen
    S["mats"] = [bpy.data.materials.new(n) for n in ("Red", "Green", "Blue")]
    return gen


def test_registered():
    k = kinds.KINDS["cloner"]
    check(M.TAB in k["tabs"] and k["pages"].get("MULTISHADER") is M.page, "the Cloner has a Multi Shader tab")
    check(M.shapes_step in mn.SHAPE_STEPS and M.signature in fx.GEN_SIG, "the hooks are in place")


def test_modes():
    gen = scene()
    base = clones()
    check([s for s, _m in base] == ["cube", "ico"] * 3 and len({m for _s, m in base}) == 1,
          f"without the Multi Shader: children take turns, one material: {base}")
    sig = fx.signature(gen)
    for _ in range(3):
        edit("ADD")
    check(gen.b4d_ms_on and {e.material.name for e in gen.b4d_ms_list} == {"Red", "Green", "Blue"},
          "Add Material fills each slot with another of the file's materials and switches it on")
    for e, m in zip(gen.b4d_ms_list, S["mats"]):
        e.material = m                                    # Red, Green, Blue in this order
    check(fx.signature(gen) != sig, "the list changes the Cloner's nodes")
    got = clones()
    check([s for s, _m in got] == ["cube", "ico"] * 3, f"the children still take turns: {got}")
    check([m for _s, m in got] == ["Red", "Green", "Blue"] * 2, f"Iterate: Red, Green, Blue, round again: {got}")
    gen.b4d_ms_mode = "ALONG"
    got = mats()
    check(got == ["Red", "Red", "Green", "Green", "Blue", "Blue"], f"Along: one block per material: {got}")
    gen.b4d_ms_mode = "RANDOM"
    r0 = mats()
    check(set(r0) <= {"Red", "Green", "Blue"} and len(r0) == 6, f"Random: from the list: {r0}")
    deals = {tuple(r0)}
    for seed in range(1, 6):
        gen.b4d_ms_seed = seed
        deals.add(tuple(mats()))
    check(len(deals) > 1, f"Random: another seed, another deal ({len(deals)} deals over 6 seeds)")
    gen.b4d_ms_mode, gen.b4d_ms_seed = "ITERATE", 0
    edit("UP", 1)
    got = mats()
    check(got == ["Green", "Red", "Blue"] * 2, f"Green moved up: it comes first: {got}")
    edit("REMOVE", 1)
    got = mats()
    check(got == ["Green", "Blue"] * 3, f"Red taken out: Green and Blue: {got}")
    check("Red" in bpy.data.materials, "a removed material stays in the file")
    edit("ADD")
    gen.b4d_ms_list[2].material = None
    got = mats()
    check(got == ["Green", "Blue"] * 3, f"an empty slot is left out: {got}")
    gen.b4d_ms_on = False
    got = clones()
    check(got == base, f"switched off: the clones as before: {got}")


def test_with_sort():
    """Modify Clone's Sort counts the children, not the material copies the Multi Shader makes of them."""
    gen = scene()
    for _ in range(3):
        edit("ADD")
    setv(gen, "Clones", "Sort")
    for o in bpy.context.scene.objects:
        o.select_set(o == gen)
    bpy.context.view_layer.objects.active = gen
    from blenda4d import moclone_fx_ui as ui
    e = ui.create(bpy.context, "fx_plain")
    e.b4d_fx_pos_on, e.b4d_fx_modclone_on, e.b4d_fx_modclone = False, True, 100.0
    got = clones()
    check([s for s, _m in got] == ["ico"] * 6 and len({m for _s, m in got}) == 3,
          f"Sort at 100% with three materials: every clone the last child, materials still dealt: {got}")
    e.b4d_fx_modclone = 0.0
    got = clones()
    check([s for s, _m in got] == ["cube"] * 6, f"Sort at 0%: every clone the first child: {got}")


def test_signature_unchanged():
    gen = scene()
    sig = fx.signature(gen)
    edit("ADD")
    gen.b4d_ms_on = False
    check(fx.signature(gen) == sig, "a Cloner with the Multi Shader off keeps its signature (no rebuild)")


def test_switch():
    gen = scene()
    for _ in range(3):
        edit("ADD")
    gen.b4d_ms_mode = "ALONG"
    kept = clones()
    switch._unregister_mode()
    check(M.TAB not in kinds.KINDS.get("cloner", {"tabs": []})["tabs"], "Blenda mode off: no Multi Shader tab")
    check(not mn.SHAPE_STEPS and not fx.GEN_SIG and not hasattr(bpy.types.Object, "b4d_ms_on"), "Blenda mode off: hooks and settings gone")
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    n = sum(1 for i in dg.object_instances if i.is_instance and i.parent is not None and i.parent.original == gen)
    check(n == 6, f"Blenda mode off: the Cloner still makes its clones ({n})")
    switch._register_mode()
    check(kinds.KINDS["cloner"]["tabs"].count(M.TAB) == 1, "on again: the tab once")
    check(gen.b4d_ms_mode == "ALONG" and len(gen.b4d_ms_list) == 3, "on again: the settings are kept")
    check(clones() == kept, "on again: the same clones")


for t in (test_registered, test_modes, test_with_sort, test_signature_unchanged, test_switch):
    try:
        t()
    except Exception:
        traceback.print_exc()
        fails.append("exception in " + t.__name__)
print("MULTI SHADER RESULT", "PASS" if not fails else f"FAIL {len(fails)}: {fails}", flush=True)
