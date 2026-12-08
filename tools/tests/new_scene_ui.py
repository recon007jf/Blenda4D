# UI run of a new scene (Joseph, Dec 8): Blender's starting "Collection" is gone, its cube is Blenda's own Cube, and
# with New Scene: Camera Only on, File > New gives only a camera. A saved file keeps its collection and plain cube.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> \
#     Blender --factory-startup --window-geometry 100 60 1700 1000 --python tools/tests/new_scene_ui.py
import os
import sys
import traceback

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import addon_utils  # noqa: E402

addon_utils.enable("blenda4d", default_set=True)
from blenda4d import settings  # noqa: E402

OUT = os.environ.get("B4D_OUT", "/tmp")
SAVED = os.path.join(OUT, "saved_with_collection.blend")
fails, steps = [], []


def win():
    return bpy.context.window_manager.windows[0]


def check(label, ok):
    print(("OK   " if ok else "FAIL ") + label)
    if not ok:
        fails.append(label)


def shot(name):
    w = win()
    a = max(w.screen.areas, key=lambda a: a.width * a.height)
    with bpy.context.temp_override(window=w, area=a):
        bpy.ops.screen.screenshot(filepath=os.path.join(OUT, name + ".png"))


def state():
    sc = bpy.context.scene
    return ([c.name for c in sc.collection.children],
            sorted((o.name, o.type, o.get("b4d_type")) for o in sc.objects if not o.name.startswith("nh_")))


def s1():
    colls, obs = state()
    print("A", colls, obs)
    check("start: no collection", colls == [])
    check("start: Cube is Blenda's cube", ("Cube", "MESH", "cube") in obs)
    check("start: Light and Camera kept", any(o[0] == "Light" for o in obs) and any(o[0] == "Camera" for o in obs))
    cube = bpy.data.objects.get("Cube")
    check("start: cube keeps Material", cube is not None and len(cube.data.materials) and cube.data.materials[0]
          and cube.data.materials[0].name == "Material")
    check("start: cube active", bpy.context.view_layer.objects.active == cube)
    check("start: cube is 2 m", cube is not None and tuple(round(d, 3) for d in cube.dimensions) == (2, 2, 2))
    shot("new_scene_1_default")
    w = win()
    with bpy.context.temp_override(window=w):
        bpy.ops.screen.screenshot(filepath=os.path.join(OUT, "new_scene_1_window.png"))


def s2():
    settings.get().new_camera_only = True
    with bpy.context.temp_override(window=win()):
        bpy.ops.wm.read_homefile()


def s3():
    colls, obs = state()
    print("B", colls, obs)
    check("camera only: no collection", colls == [])
    check("camera only: only the camera", [o[0] for o in obs] == ["Camera"])
    shot("new_scene_2_camera_only")


def s4():
    settings.get().new_camera_only = False
    sc = bpy.context.scene
    c = bpy.data.collections.new("Collection")
    sc.collection.children.link(c)
    me = bpy.data.meshes.new("Box")
    import bmesh
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=2.0); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new("Cube", me)
    c.objects.link(ob)
    bpy.ops.wm.save_as_mainfile(filepath=SAVED)
    with bpy.context.temp_override(window=win()):
        bpy.ops.wm.open_mainfile(filepath=SAVED)


def s5():
    colls, obs = state()
    print("C", colls, obs)
    check("saved file: keeps its Collection", colls == ["Collection"])
    check("saved file: plain cube stays plain", ("Cube", "MESH", None) in obs)
    shot("new_scene_3_saved_file")


SEQ = [s1, s2, s3, s4, s5]


def tick():
    try:
        if SEQ:
            SEQ.pop(0)()
            return 4.0
    except Exception:
        traceback.print_exc()
        fails.append("exception")
    print("RESULT", "PASS" if not fails else f"FAIL {fails}")
    bpy.ops.wm.quit_blender()
    return None


bpy.app.timers.register(tick, first_interval=8, persistent=True)
