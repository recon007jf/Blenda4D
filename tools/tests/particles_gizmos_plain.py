# Plain-Blender check for particles_gizmos.py: opens the file particles_gizmos_ui.py saved, WITHOUT Blenda, and takes
# a screenshot: each particle object shows Blender's own nearest empty shape (Display As), so its direction still shows.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<folder> Blender --factory-startup --window-geometry 100 60 1700 1000 \
#       --enable-event-simulate <folder>/gizmos.blend --python tools/tests/particles_gizmos_plain.py
import math
import os

import bpy

OUT = os.environ.get("B4D_OUT", "/tmp")
_i = [0]


def look():
    from mathutils import Euler, Vector
    w = bpy.context.window_manager.windows[0]
    a = next(a for a in w.screen.areas if a.type == "VIEW_3D")
    r3 = a.spaces.active.region_3d
    r3.view_perspective = "PERSP"
    r3.view_rotation = Euler((math.radians(58), 0, 0)).to_quaternion()
    r3.view_location = Vector((0, 0, 0))
    r3.view_distance = 15.5
    print("B4D PLAIN", [(o.name, o.empty_display_type, round(o.empty_display_size, 3)) for o in bpy.data.objects
                        if o.type == "EMPTY"], flush=True)


def esc():
    w = bpy.context.window_manager.windows[0]
    try:
        w.event_simulate("ESC", "PRESS")
        w.event_simulate("ESC", "RELEASE")
    except RuntimeError:
        pass


def shot(name="gizmos_plain_blender"):
    w = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=w):
        bpy.ops.screen.screenshot(filepath=os.path.join(OUT, name + ".png"))


def top():
    from mathutils import Quaternion
    w = bpy.context.window_manager.windows[0]
    a = next(a for a in w.screen.areas if a.type == "VIEW_3D")
    a.spaces.active.region_3d.view_rotation = Quaternion()          # looking down -Z, +Y up the screen


PLAN = [lambda: None, esc, lambda: None, look, lambda: None, lambda: None, shot, top, lambda: None, lambda: shot("gizmos_plain_blender_top"),
        lambda: bpy.ops.wm.quit_blender()]


def tick():
    try:
        PLAN[_i[0]]()
    except Exception:
        import traceback
        traceback.print_exc()
    _i[0] += 1
    return 0.8 if _i[0] < len(PLAN) else None


bpy.app.timers.register(tick, first_interval=1.5)
