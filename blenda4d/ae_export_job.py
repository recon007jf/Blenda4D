# SPDX-License-Identifier: GPL-3.0-or-later
"""Export to After Effects for one Render Queue job, run by a Blender of its own in the background
(ae_export.py starts it):

    Blender -b --factory-startup <scene.blend> --python ae_export_job.py -- <spec.json>

The job's scene is read as the queue rendered it: with the job's variation, render setting, camera and save path.
spec.json: {"file", "status", "path", "camera", "rset", "variation", "output", "multipass", "options": {...}}.
Progress and the result go to "status": {"state": "working" | "done" | "error", "progress", "message", "report"}."""
import importlib
import json
import os
import sys
import traceback

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = json.load(open(sys.argv[sys.argv.index("--") + 1]))
_status = {"state": "working", "progress": 0.0, "pid": os.getpid()}
_last = [0.0]


def status(**kw):
    _status.update(kw)
    tmp = SPEC["status"] + ".tmp"
    with open(tmp, "w") as f:
        json.dump(_status, f)
    os.replace(tmp, SPEC["status"])


def module(name, register=True):
    """One of Blenda's modules, so the scene's own Blenda settings can be read; None when it cannot be had."""
    try:
        if os.path.dirname(HERE) not in sys.path:
            sys.path.insert(0, os.path.dirname(HERE))
        mod = importlib.import_module(f"{os.path.basename(HERE)}.{name}")
        if register:
            mod.register()
        return mod
    except Exception as ex:
        print("Blenda 4D After Effects export:", name, "not available:", ex)
        return None


def view_camera(scene):
    """A scene without a camera was rendered through its largest saved 3D view: the same view as a camera."""
    best = None
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D" and (best is None or area.width * area.height > best[0]):
                best = (area.width * area.height, area.spaces.active)
    if best is None:
        return None
    space = best[1]
    cam = bpy.data.cameras.new("Perspective")
    ob = bpy.data.objects.new("Perspective", cam)
    scene.collection.objects.link(ob)
    ob.matrix_world = space.region_3d.view_matrix.inverted()
    cam.lens = space.lens
    return ob


def progress(t):
    if t - _last[0] >= 0.02 or t >= 1.0:
        _last[0] = t
        status(progress=round(t, 3))


def run():
    scene = bpy.context.scene
    engine = module("ae_export_engine", register=False)
    engine.register_props()
    var = module("variations")
    uid = SPEC.get("variation", -1)
    if var is not None and hasattr(scene, "b4d_variations") and uid is not None and uid >= 0 \
            and any(v.uid == uid for v in var.items(scene)):
        var.activate(scene, uid)
    rs = module("render_settings")
    fps = None
    if rs is not None:
        rs.ensure(scene)
        index = SPEC.get("rset", -1)
        if index is not None and 0 <= index < len(rs.sets(scene)) and index != scene.b4d_rs_loaded:
            rs.load(scene, index)
        first, last, step = rs.frame_span(scene)
        frames = list(range(first, last + 1, max(1, step)))
        if not scene.b4d_render.use_scene_fps:
            fps = float(scene.b4d_render.fps)
    else:
        frames = [scene.frame_current]
    name = SPEC.get("camera") or ""
    if name == "Perspective":
        scene.camera = view_camera(scene)
    elif name and name in scene.objects:
        scene.camera = scene.objects[name]
    if scene.camera is None:
        scene.camera = view_camera(scene)
    if SPEC.get("output"):
        scene.render.filepath = SPEC["output"]
    elif rs is None or not scene.b4d_render.save or not scene.render.filepath:
        stem = os.path.splitext(os.path.basename(SPEC["file"]))[0]
        scene.render.filepath = os.path.join(os.path.dirname(SPEC["file"]), stem + "_")
    scene.render.use_file_extension = True
    o = SPEC.get("options", {})
    report = engine.export(scene, SPEC["path"], frames, fps=fps, multipass=SPEC.get("multipass", ""),
                           camera=o.get("camera", True), lights=o.get("lights", True), nulls=o.get("nulls", True),
                           footage=o.get("footage", True), passes=o.get("passes", True),
                           scale=o.get("scale", engine.SCALE), progress=progress)
    status(state="done", progress=1.0, report={
        "path": report["path"], "notes": report["notes"], "problems": report["problems"], "nulls": len(report["nulls"]),
        "lights": len(report["lights"]), "camera": report["camera"] is not None,
        "footage": [{"name": f["name"], "found": f["found"], "expected": f["expected"]} for f in report["footage"]]})


try:
    run()
except Exception as ex:
    status(state="error", message=str(ex), trace=traceback.format_exc())
