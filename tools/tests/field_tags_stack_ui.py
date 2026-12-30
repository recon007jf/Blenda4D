# UI run of the layer stack in the field tags: the sample scene from tools/try_ui.py, a Vertex Map on a polygon sphere
# with a Linear field, a Remap layer and a Curve layer (made through the page's Add Layer), then a Field Driver on the Torus with
# a Time layer. Screenshots of both tags' pages.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --enable-event-simulate \
#       --window-geometry 100 60 1700 1000 --python tools/tests/field_tags_stack_ui.py
import os
import runpy

import bpy

os.environ["B4D_STEPS"] = "wait"
HERE = os.path.dirname(os.path.abspath(__file__))
ns = runpy.run_path(os.path.join(HERE, "..", "try_ui.py"))
PLAN, _shot, select = ns["PLAN"], ns["shot"], ns["select"]
done = PLAN.pop()


def shot(name):
    with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)   # else the shot shows the frame before
    _shot(name)


def page(ob, key):
    select(ob.name)
    bpy.context.window_manager.b4d_am_subject = f"OTAG:{ob.name}:{key}"


def build(name, key, kinds):
    def run():
        from blenda4d import field_tags as ft, moclone_fx_ui as ui
        ob = bpy.data.objects[name]
        ft.add(bpy.context, ob, key)
        page(ob, key)
        ui.create(bpy.context, "fd_linear")              # made from the tag's page: it joins the tag's list
        i, t = ft.entry(ob, key)
        for k in kinds:
            bpy.ops.blenda4d.ftag_layer_add(name=ob.name, tag=i, kind=k)
        page(ob, key)
        print("B4D LIST", key, [(f.b4d_kind, f.b4d_blend, f.obj.name if f.obj else None) for f in t.fields], flush=True)
    return run


def ball():
    """The sample Sphere is a generator; a Vertex Map goes on polygons."""
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.8, location=(-1.5, -1.5, 0.8))
    bpy.context.object.name = "Ball"


PLAN += [ball, build("Ball", "VERTEX_MAP", ("REMAP", "CURVE")), lambda: None, lambda: None, lambda: shot("ftag_vertex_map")]
PLAN += [build("Torus", "FIELD_DRIVER", ("TIME",)), lambda: None, lambda: None, lambda: shot("ftag_field_driver")]
PLAN += [done, lambda: bpy.ops.wm.quit_blender()]
