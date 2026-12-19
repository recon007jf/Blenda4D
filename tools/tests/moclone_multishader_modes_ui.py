# UI run of the Multi Shader's Fields and Modify Clone modes: the sample scene from tools/try_ui.py, then a Linear Cloner
# of eight spheres and toruses with three coloured materials. Fields: a Linear field made with the tab's own Add Field,
# and a Remap layer. Modify Clone: first with no effector (the hint). Screenshots of the tab with the clones.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --window-geometry 100 60 1700 1000 \
#       --python tools/tests/moclone_multishader_modes_ui.py
import os
import runpy

import bpy

os.environ["B4D_STEPS"] = "wait"
HERE = os.path.dirname(os.path.abspath(__file__))
ns = runpy.run_path(os.path.join(HERE, "..", "try_ui.py"))
PLAN, _shot, select, color = ns["PLAN"], ns["shot"], ns["select"], ns["_color"]
done = PLAN.pop()
st = {}


def shot(name):
    with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)   # else the shot shows the frame before
    _shot(name)


def setv(gen, name, value):
    from blenda4d import generators as G
    owner, attr = G.slot(gen, name)
    setattr(owner, attr, value)
    gen.update_tag()


def build():
    from blenda4d import kinds
    kids = [bpy.data.objects["Sphere"], bpy.data.objects["Torus"]]
    for o in bpy.context.view_layer.objects:
        o.select_set(o in kids)
    bpy.context.view_layer.objects.active = kids[0]
    gen = kinds.KINDS["cloner"]["create"](bpy.context)
    setv(gen, "Mode", "Linear")
    setv(gen, "Count", 8)
    setv(gen, "Position", (150.0, 0.0, 0.0))
    mats = []
    for name, rgba in (("Coral", (0.95, 0.35, 0.3, 1)), ("Mint", (0.3, 0.85, 0.55, 1)), ("Gold", (0.95, 0.75, 0.2, 1))):
        m = bpy.data.materials.new(name)
        color(m, rgba)
        mats.append(m)
    for m in mats:
        bpy.ops.blenda4d.ms_edit(owner=gen.name, what="ADD")
        gen.b4d_ms_list[-1].material = m
    gen.b4d_ms_mode = "FIELDS"
    st["gen"] = gen


def tab():
    select(st["gen"].name)
    bpy.context.window_manager.b4d_am_subject = ""
    bpy.context.window_manager.b4d_am_tab = "MULTISHADER"
    print("B4D LIST", [e.material.name for e in st["gen"].b4d_ms_list], st["gen"].b4d_ms_mode, flush=True)


def add_field():
    """As a click on Add Field > Linear Field with the tab up."""
    bpy.ops.blenda4d.add_kind(kind="fd_linear")
    gen = st["gen"]
    print("B4D FIELD JOINED", [f.obj.name for f in gen.b4d_ms_stack.fields], "physics list", len(gen.b4d_field_list), flush=True)
    f = gen.b4d_ms_stack.fields[0].obj
    f.location, f.rotation_euler, f.b4d_fd_length = (5.25, 0.0, 0.0), (0.0, 0.0, -1.5708), 1050.0
    bpy.ops.blenda4d.ftag_layer_add(name=gen.name, path="b4d_ms_stack", kind="REMAP")
    gen.b4d_ms_stack.fields[0].b4d_invert = True


def modify():
    st["gen"].b4d_ms_mode = "MODIFY"


PLAN += [build] + [lambda: None] * 4 + [tab, lambda: None, add_field, lambda: None, tab, lambda: None, lambda: None, lambda: shot("ms_fields")]
PLAN += [modify, tab, lambda: None, lambda: None, lambda: shot("ms_modify")]
PLAN += [done, lambda: bpy.ops.wm.quit_blender()]
