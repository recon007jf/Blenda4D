# A volume made in Blenda, opened in plain Blender (no Blenda): every setting is on the modifier panel and changes the
# result live there, and no driver is left broken.
#   BLENDER_USER_CONFIG=<scratch> C4DKIT_NO_SESSION=1 B4D_OUT=<scratch> Blender -b --factory-startup --python tools/tests/volumes_plain.py
# It builds and saves the file with Blenda's volumes module, then runs itself in a second, plain Blender on that file.
import os
import subprocess
import sys

import bpy

HERE = os.path.abspath(__file__)
OUT = os.environ.get("B4D_OUT", "/tmp")
FILE = os.path.join(OUT, "volumes_plain.blend")


def make():
    root = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
    sys.path.insert(0, root)
    ns = {"__file__": os.path.join(root, "tools", "tests", "volumes_engine.py")}
    src = open(ns["__file__"]).read()
    exec(src.split("def mesh_of")[0] + "\n" + "def _mat" + src.split("def _mat")[1].split("def painted")[0], ns)
    ns["setup"]()
    from blenda4d import primitives
    cube = primitives.add_primitive(bpy.context, "cube")
    bpy.ops.mesh.primitive_monkey_add(location=(0.6, 0, 0.3))
    monkey = bpy.context.object
    for o in bpy.context.scene.objects:
        o.select_set(o in (cube, monkey))
    bpy.ops.blenda4d.add_kind(kind="volshaper")
    sh = bpy.context.view_layer.objects.active
    bpy.ops.blenda4d.vol_filter(owner=sh.name, type="SMOOTH")
    from blenda4d import moclone_fx_ui
    moclone_fx_ui.register()
    flt = bpy.data.objects[sh.b4d_vs_pick]
    bpy.ops.blenda4d.vol_field(owner=flt.name, kind="fd_sphere")     # the filter works only near the monkey
    fld = flt.b4d_field_list[0].obj
    fld.location, fld.b4d_fd_radius = (0.6, 0, 0.3), 50.0
    for o in bpy.context.scene.objects:
        o.select_set(o == sh)
    bpy.context.view_layer.objects.active = sh
    bpy.ops.blenda4d.add_kind(kind="volskin")
    sh.b4d_vs_voxel, monkey.b4d_vc_radius = 4.0, 10.0
    monkey.active_material = ns["_mat"]("T Blue", (0.0, 0.0, 1.0)) if "_mat" in ns else None
    ns["refresh"]()
    bpy.ops.wm.save_as_mainfile(filepath=FILE)
    r = subprocess.run([bpy.app.binary_path, "-b", "--factory-startup", FILE, "--python", HERE, "--", "--plain"],
                       capture_output=True, text=True, env=dict(os.environ, C4DKIT_NO_SESSION="1"))
    lines = [ln for ln in r.stdout.splitlines() if ln.startswith(("ok ", "FAIL", "ALL"))]
    print("\n".join(lines), flush=True)
    if not lines or not lines[-1].startswith("ALL PASSED"):
        print("FAILED (plain Blender)", r.stderr[-2000:], flush=True)


def plain():
    fails = []

    def check(cond, what):
        print(("ok   " if cond else "FAIL ") + what, flush=True)
        if not cond:
            fails.append(what)

    check(not hasattr(bpy.types.Object, "b4d_vs_voxel"), "Blenda is not loaded")
    skin = next(o for o in bpy.data.objects if o.get("b4d_type") == "volskin")
    sh = next(o for o in bpy.data.objects if o.get("b4d_type") == "volshaper")
    bad = [t.name for t in bpy.data.node_groups if t.animation_data
           for d in t.animation_data.drivers if not d.driver.is_valid]
    check(not bad, f"no broken drivers ({bad})")

    def inputs(ob):
        md = ob.modifiers["Blenda Volume"]
        return {(it.parent.name, it.name): getattr(md.properties.inputs, it.identifier)
                for it in md.node_group.interface.items_tree
                if it.item_type == "SOCKET" and it.in_out == "INPUT" and it.socket_type != "NodeSocketGeometry"}

    def faces():
        dg = bpy.context.evaluated_depsgraph_get()
        dg.update()
        e = skin.evaluated_get(dg)
        me = e.to_mesh()
        out = (len(me.polygons), max((len(p.vertices) for p in me.polygons), default=0))
        e.to_mesh_clear()
        return out

    si, ki = inputs(sh), inputs(skin)
    check(abs(si[("", "Voxel Size")].value - 0.04) < 1e-6 and abs(si[("Suzanne", "Blend Radius")].value - 0.1) < 1e-6
          and abs(si[("Smooth", "Spherical Field: Radius")].value - 0.5) < 1e-6,
          "settings made in Blenda are on the modifier, in metres, a child's (and a filter field's) in its own panel")
    def colors():
        dg = bpy.context.evaluated_depsgraph_get()
        dg.update()
        e = skin.evaluated_get(dg)
        me = e.to_mesh()
        a = me.attributes.get("Color")
        out = ([tuple(a.data[i].color[:3]) for i in range(len(me.vertices))] if a else [],
               sorted({m.name for m in me.materials if m}))
        e.to_mesh_clear()
        return out

    cols, mats = colors()
    check(cols and any(c[2] > 0.95 and c[0] < 0.05 for c in cols) and mats == ["Volume Color"],
          f"plain Blender: the Skin carries each object's colour, blended in one material ({mats})")
    ki[("", "Materials")].value = "Each Object's"
    skin.update_tag()
    _c, mats = colors()
    check("T Blue" in mats and "Volume Color" in mats, f"plain Blender: Materials Each Object's ({mats})")
    si[("Suzanne", "Color")].value = (1.0, 0.0, 0.0, 1.0)
    sh.update_tag()
    cols, _m = colors()
    check(not any(c[2] > 0.95 and c[0] < 0.05 for c in cols) and any(c[0] > 0.95 and c[1] < 0.05 for c in cols),
          "plain Blender: a child's Color input changes the Skin's colours live")
    for what, slot, val, ob in (("Voxel Size", si[("", "Voxel Size")], 0.02, sh),
                                ("a child's Mode", si[("Suzanne", "Mode")], "Subtract", sh),
                                ("a child's Blend Radius", si[("Suzanne", "Blend Radius")], 0.0, sh),
                                ("a filter's Iterations", si[("Smooth", "Iterations")], 4, sh),
                                ("a filter field's Radius", si[("Smooth", "Spherical Field: Radius")], 1.5, sh),
                                ("a filter field's Invert", si[("Smooth", "Spherical Field: Invert")], True, sh),
                                ("moving a filter's field", bpy.data.objects["Spherical Field"], (-0.6, 0, 0), sh),
                                ("a filter's On", si[("Smooth", "On")], False, sh),
                                ("Polygons", ki[("", "Polygons")], "Triangles", skin),
                                ("Adaptive", ki[("", "Adaptive")], 50.0, skin),
                                ("Volume Type", si[("", "Volume Type")], "Fog", sh),
                                ("Voxel Range Threshold", ki[("", "Voxel Range Threshold")], 20.0, skin)):
        before = faces()
        if isinstance(slot, bpy.types.Object):
            slot.location = val
        else:
            slot.value = val
        ob.update_tag()
        after = faces()
        check(before != after, f"plain Blender: {what} changes the result live ({before[0]} -> {after[0]} faces)")
    print("ALL PASSED" if not fails else "FAILED: " + "; ".join(fails), flush=True)


if "--plain" in sys.argv:
    plain()
else:
    make()
