# UI run: every way of rendering a still ends up in the Render Viewer's History (Joseph, Dec 5: "there should be no
# image that I render that doesn't show up in my render history"). The file is never saved, as for an Untitled scene.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --window-geometry 100 60 1700 1000 \
#       --python tools/tests/viewer_history_ui.py
# Prints "B4D HISTORY ok|FAIL <how>" for each way of rendering.
import os
import runpy

import bpy

os.environ["B4D_STEPS"] = "wait"
HERE = os.path.dirname(os.path.abspath(__file__))
ns = runpy.run_path(os.path.join(HERE, "..", "try_ui.py"))
PLAN, shot, OUT = ns["PLAN"], ns["shot"], ns["OUT"]
from blenda4d import viewer  # noqa: E402

S = viewer.S
seen = {"n": 0}


def win():
    return bpy.context.window_manager.windows[0]


def view3d():
    for a in win().screen.areas:
        if a.type == "VIEW_3D":
            return a, next(r for r in a.regions if r.type == "WINDOW")
    return None, None


def setup():
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.camera = next((o for o in sc.objects if o.type == "CAMERA"), None)
    if sc.camera is None:
        cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
        sc.collection.objects.link(cam)
        cam.location, cam.rotation_euler = (12, -12, 8), (1.1, 0, 0.78)
        sc.camera = cam
    for o in sc.objects:                                   # the camera looks at the objects, so the pictures show them
        o.select_set(o.type == "MESH" and o.name != "Floor")
    with ctx():
        bpy.ops.view3d.camera_to_view_selected()
    sc.render.resolution_x, sc.render.resolution_y, sc.eevee.taa_render_samples = 640, 360, 4
    sc.render.filepath = "//render_"              # Blender's default kind of path: relative, in a file never saved
    sc.render.image_settings.file_format = "PNG"
    sc.frame_current = 1


def ctx():
    a, r = view3d()
    return bpy.context.temp_override(window=win(), area=a, region=r) if a else bpy.context.temp_override(window=win())


def go(how):
    def step():
        seen["n"] = len(S.seqs)
        seen["how"] = how
        with ctx():
            try:
                if how == "toolbar Render":
                    bpy.context.scene.b4d_render.save = False
                    r = bpy.ops.blenda4d.render("INVOKE_DEFAULT")
                elif how == "toolbar Render, Save on":
                    bpy.context.scene.b4d_render.save = True
                    r = bpy.ops.blenda4d.render("INVOKE_DEFAULT")
                elif how == "F12 / Shift+R":
                    r = bpy.ops.render.render("INVOKE_DEFAULT")
                elif how == "Ctrl+R (viewport)":
                    r = bpy.ops.render.render("INVOKE_DEFAULT", use_viewport=True)
                elif how == "View menu Render":
                    r = bpy.ops.blenda4d.render_still("INVOKE_DEFAULT")
                elif how == "Render Selection":
                    for o in bpy.context.scene.objects:
                        o.select_set(o.type == "MESH" and o.name != "Floor")
                    r = bpy.ops.blenda4d.tb_render_view("INVOKE_DEFAULT", how="SELECTION")
                elif how == "script render (no write)":
                    r = bpy.ops.render.render()
            except Exception as e:
                r = f"error {e}"
        print("B4D HISTORY start", how, r, flush=True)
    return step


def wait_end():
    if S.rendering or bpy.app.is_job_running("RENDER") or viewer._outside:
        PLAN.insert(ns["_i"][0] + 1, wait_end)


def check():
    how = seen["how"]
    added = len(S.seqs) - seen["n"]
    last = S.seqs[-1] if S.seqs else None
    ok_file = bool(last and last.frames and all(f.path and os.path.exists(f.path) for f in last.frames))
    shown = viewer.current() is not None and S.seq is last
    ok = added == 1 and ok_file and shown
    print("B4D HISTORY", "ok" if ok else "FAIL", how, f"(added {added}, file {ok_file}, shown {shown}, total {len(S.seqs)})", flush=True)


W = [lambda: None] * 3
PLAN.pop()
PLAN += [setup, lambda: viewer.open_docked(bpy.context)] + W
for how in ("toolbar Render", "toolbar Render, Save on", "F12 / Shift+R", "Ctrl+R (viewport)", "View menu Render",
            "Render Selection", "script render (no write)"):
    PLAN += [go(how)] + W + [wait_end] + W + [check]
def pick_f12():
    viewer.show(S.seqs[2], 0)                             # the F12 render


def grade():
    S.tab_side = "Color"
    S.fx.update(on=True, exposure=1.5, vignette=True)
    viewer.fx_changed()


def graded():
    path = viewer._fx["path"]
    ok = bool(path) and os.path.exists(path) and viewer._fx["key"] is not None
    print("B4D HISTORY", "ok" if ok else "FAIL", "the Color tab grades an F12 render", path, flush=True)


PLAN += [lambda: shot("history"), pick_f12] + W * 6 + [lambda: shot("f12_shown"), grade] + W * 5 + [graded, lambda: shot("f12_graded")]
PLAN += [lambda: open(os.path.join(OUT, "done.txt"), "w").write("ok")]
