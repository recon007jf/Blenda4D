# Headless test of a Multi Shader together with clone physics and Make Editable. A Linear Cloner of eight clones over a
# cube and an ico sphere (taking turns) with three materials: each clone's body, and each object Make Editable makes, must
# have the shape and the material its clone shows. Checked in Iterate, Random and Along, after the mode, the seed, the
# order and the list change, with the Multi Shader off, when some children are not used at all (Sort), with a Cloner's nodes
# from before the fix, and while the bodies fall.
#   Blender -b --factory-startup --python tools/tests/moclone_multishader_physics_engine.py
import os
import sys
import traceback

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import blenda4d  # noqa: E402,F401
from blenda4d import generators as G, kinds, switch  # noqa: E402

switch._register_mode()
from blenda4d import moclone, moclone_dyn as D, om_menu  # noqa: E402

fails = []
SHAPE = {8: "cube", 12: "ico"}
S = {}


def check(ok, msg):
    print("ok  " if ok else "FAIL", msg, flush=True)
    if not ok:
        fails.append(msg)


def look(me):
    """(shape, material on the faces; every face the same)"""
    used = {me.materials[p.material_index].name if len(me.materials) else None for p in me.polygons}
    return SHAPE.get(len(me.vertices), "?"), used.pop() if len(used) == 1 else tuple(sorted(map(str, used)))


def settle():
    for _ in range(2):
        G.sync_all()
        bpy.context.view_layer.update()


def clones(gen):
    """What the Cloner itself shows, along the row."""
    D._simulated(gen, False)
    settle()
    out = sorted((round(i.matrix_world.translation.x, 2), *look(i.object.data)) for i in bpy.context.evaluated_depsgraph_get().object_instances
                 if i.is_instance and i.parent is not None and i.parent.original == gen and i.object.type == "MESH")
    D._simulated(gen, D.on(gen))
    return out


def bodies(gen):
    settle()
    D._sync(bpy.context.scene)
    return sorted((round(b.matrix_world.translation.x, 2), *look(b.data)) for b in D.bodies(gen))


def scene():
    bpy.ops.wm.read_homefile(use_empty=True)
    kids = []
    for name, add in (("A Cube", lambda: bpy.ops.mesh.primitive_cube_add(size=0.2)),
                      ("B Ico", lambda: bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.1))):
        add()
        bpy.context.object.name = name
        bpy.context.object.data.materials.append(bpy.data.materials.new(name + " own"))
        kids.append(bpy.context.object)
    for o in bpy.context.scene.objects:
        o.select_set(o in kids)
    bpy.context.view_layer.objects.active = kids[0]
    gen = kinds.KINDS["cloner"]["create"](bpy.context)
    for k, v in (("Mode", "Linear"), ("Count", 8), ("Position", (100.0, 0.0, 0.0))):
        owner, attr = G.slot(gen, k)
        setattr(owner, attr, v)
    gen.location.z = 5.0
    gen.update_tag()
    return gen


def shader(gen):
    for n in ("Red", "Green", "Blue"):
        bpy.ops.blenda4d.ms_edit(owner=gen.name, what="ADD")
        gen.b4d_ms_list[-1].material = bpy.data.materials.new(n)


def same(gen, msg):
    a, b = clones(gen), bodies(gen)
    check(len(a) == 8 and a == b, f"{msg}: every body has its clone's shape and material" + ("" if a == b else f"\n  clones {a}\n  bodies {b}"))
    return b


def test_physics():
    gen = scene()
    om_menu.add(bpy.context, gen, "RIGID")
    check(D.on(gen) and len(D.bodies(gen)) == 8, "a Rigid Body tag: eight bodies")
    plain = same(gen, "no Multi Shader")
    check([s for _x, s, _m in plain] == ["cube", "ico"] * 4 and {m for _x, _s, m in plain} == {"A Cube own", "B Ico own"}, "they wear the children's own materials")
    sig = D._signature(gen)
    shader(gen)
    b = same(gen, "Iterate, switched on with the bodies there")
    check([s for _x, s, _m in b] == ["cube", "ico"] * 4 and [m for *_r, m in b] == (["Red", "Green", "Blue"] * 3)[:8], f"taking turns, three materials {b}")
    gen.b4d_ms_mode = "ALONG"
    c = same(gen, "Along")
    check(b != c, "the mode reaches the bodies")
    gen.b4d_ms_mode = "RANDOM"
    deals = set()
    for seed in range(4):
        gen.b4d_ms_seed = seed
        deals.add(tuple(same(gen, f"Random, seed {seed}")))
    check(len(deals) > 1, "the seed reaches the bodies")
    gen.b4d_ms_mode = "ITERATE"
    bpy.ops.blenda4d.ms_edit(owner=gen.name, what="UP", index=1)
    check(same(gen, "order changed")[0][2] == "Green", "the order reaches the bodies")
    bpy.ops.blenda4d.ms_edit(owner=gen.name, what="REMOVE", index=0)
    same(gen, "one taken out")
    gen.b4d_ms_list[1].material = None
    same(gen, "an empty slot")
    sc = bpy.context.scene
    for f in range(1, 16):
        sc.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get()
    z = [o.evaluated_get(dg).matrix_world.translation.z for o in D.bodies(gen)]
    check(max(z) < 4.9, f"and they fall {max(z):.2f}")
    sc.frame_set(1)
    gen.b4d_ms_on = False
    check(same(gen, "switched off again") == plain and D._signature(gen) == sig, "as before, with the signature older files hold")
    kept = len(bpy.data.meshes)
    for m in ("ALONG", "ITERATE") * 3:
        gen.b4d_ms_on, gen.b4d_ms_mode = True, m
        bodies(gen)
    gen.b4d_ms_on = False
    bodies(gen)
    check(len([m for m in bpy.data.meshes if m.users]) <= kept, "no shapes in use are left behind")


def test_sort():
    """Sort can leave children out, with or without a Multi Shader."""
    from blenda4d import moclone_fx_ui as ui
    for ms in (False, True):
        gen = scene()
        om_menu.add(bpy.context, gen, "RIGID")
        if ms:
            shader(gen)
        for o in bpy.context.scene.objects:
            o.select_set(o == gen)
        bpy.context.view_layer.objects.active = gen
        e = ui.create(bpy.context, "fx_plain")
        e.b4d_fx_pos, e.b4d_fx_modclone_on = (0.0, 0.0, 0.0), True
        owner, attr = G.slot(gen, "Clones")
        setattr(owner, attr, "Sort")
        gen.update_tag()
        got = same(gen, f"Sort, only the last child{', Multi Shader' if ms else ''}")
        check({s for _x, s, _m in got} == {"ico"}, "all ico spheres")


def test_old_nodes():
    """A Cloner built before its nodes kept the picks: they are built again when the bodies need them."""
    from blenda4d import moclone_nodes as mn
    gen = scene()
    shader(gen)
    tree = G.gen_mod(gen).node_group
    n = next(n for n in tree.nodes if n.bl_idname == "GeometryNodeStoreNamedAttribute" and n.inputs["Name"].default_value == mn.PICK)
    n.inputs["Name"].default_value = "old"
    check(not mn.stores_pick(tree), "nodes as from an older file")
    om_menu.add(bpy.context, gen, "RIGID")
    check(mn.stores_pick(G.gen_mod(gen).node_group), "built again for the bodies")
    same(gen, "an older file's Cloner")


def test_off():
    """Off again without physics, children with materials of their own."""
    gen = scene()
    was = clones(gen)
    shader(gen)
    on = clones(gen)
    gen.b4d_ms_on = False
    check(on != was and clones(gen) == was, "switching the Multi Shader off gives the children's own materials back")


def test_editable():
    for mode in (None, "ITERATE", "ALONG"):
        gen = scene()
        if mode:
            shader(gen)
            gen.b4d_ms_mode = mode
        want, name = clones(gen), gen.name
        check(moclone.make_editable(bpy.context, gen), "Make Editable ran")
        bpy.context.view_layer.update()
        got = sorted((round(o.matrix_world.translation.x, 2), *look(o.data)) for o in bpy.data.objects[name].children)
        check(got == want, f"Make Editable, {mode or 'no Multi Shader'}: the clones' shapes and materials" + ("" if got == want else f"\n  clones {want}\n  made   {got}"))


for t in (test_physics, test_sort, test_old_nodes, test_off, test_editable):
    try:
        t()
    except Exception:
        traceback.print_exc()
        fails.append(t.__name__)
        print("FAIL", t.__name__, flush=True)
print("MULTI SHADER PHYSICS RESULT", "PASS" if not fails else f"FAIL {len(fails)}", flush=True)
