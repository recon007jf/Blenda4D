# SPDX-License-Identifier: GPL-3.0-or-later
"""Export to After Effects: take a render into Adobe After Effects for compositing in 3D.

One command writes an After Effects script (.jsx). Run there with File > Scripts > Run Script File..., it makes a
composition that matches the render (size, frame rate, length), with the rendered images and each render pass as
layers, a 3D camera that moves as the scene's camera does, the scene's lights, and a null (or a solid) for every
object that carries an External Compositing tag, so layers added in After Effects sit in the shot.

Where it is:
  - File > Export > After Effects Script (.jsx) and Render > Export to After Effects...: the scene that is open,
    with its active render setting's frames and save path;
  - a right click on a job in the Render Queue > Export to After Effects...: that job as it rendered (its
    variation, render setting, camera and save paths), read by a Blender in the background (ae_export_job.py).
  - Tags > Render Tags > External Compositing in the Object Manager: marks an object for a null or a solid.

The numbers and the script are made by ae_export_engine.py (which says what is owed to Blender's own After Effects
exporter). A tag's settings live on the object (b4d_extcomp), so a file keeps them with the add-on off."""
import json
import os
import re
import subprocess
import time

import bpy
from bpy_extras.io_utils import ExportHelper

from . import ae_export_engine as engine
from . import menus, om_menu, roles, tag_pages

KEY = "EXT_COMP"
SPEC = ("Render", "External Compositing", "TRACKER", "a null or a solid in the After Effects script")
RUNNER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ae_export_job.py")
RUNS = {}                 # job id -> {"proc", "status", "path"}: scripts being written in the background
ANCHOR = {}               # where a job's name was last under the mouse: {"index", "y" (the region's view), "area"}
CATCHING = set()          # Render Queue areas (as_pointer) whose right clicks are being caught
_state = {"on": False, "draw": None}
_menu_item = menus.item("Export to After Effects...", "blenda4d.export_after_effects", "EXPORT")
finish_hook = [None]      # tests put a function here: called with (job id, the background Blender's last status)


# --- the tag ---------------------------------------------------------------------------------------------------
def has(ob, _key=KEY):
    return engine.tag(ob) is not None


def add(_context, ob, _key=KEY):
    if has(ob):
        return False
    ob.b4d_extcomp.on = True
    return True


def remove(_context, ob, _key=KEY):
    ob.b4d_extcomp.on = False
    return True


def _page(col, ob):
    t = ob.b4d_extcomp
    col.prop(t, "layer")
    if t.layer == "SOLID":
        col.prop(t, "size_x")
        col.prop(t, "size_y")
        col.prop(t, "color")
    col.prop(t, "children")
    col.separator()
    col.label(text="Export to After Effects makes a " + ("solid" if t.layer == "SOLID" else "null") + " here", icon="INFO")


# --- the scene that is open ----------------------------------------------------------------------------------------
def scene_frames(scene):
    """(frames, frames a second) the active render setting renders (Render Settings: Frame Range, Frame Rate)."""
    if hasattr(scene, "b4d_render"):
        from . import render_settings
        first, last, step = render_settings.frame_span(scene)
        fps = None if scene.b4d_render.use_scene_fps else float(scene.b4d_render.fps)
        return list(range(first, last + 1, max(1, step))), fps
    return list(range(scene.frame_start, scene.frame_end + 1, max(1, scene.frame_step))), None


def default_path(context, j=None):
    """Beside the rendered images, named after them: the script finds its images from where it is saved."""
    if j is not None:
        from . import render_queue as rq
        base = bpy.path.abspath(rq.effective_outputs().get(j["id"]) or rq.default_output(j))
    else:
        base = bpy.path.abspath(context.scene.render.filepath) if context.scene.render.filepath else ""
        if not base or base.endswith(("/", os.sep)):
            name = os.path.splitext(os.path.basename(bpy.data.filepath))[0] or context.scene.name
            base = os.path.join(base or os.path.dirname(bpy.data.filepath) or os.path.expanduser("~"), name)
    folder, stem = os.path.dirname(base), os.path.basename(base)
    stem = re.sub(r"[#_.\- ]+$", "", stem)                 # "shot_" and "shot_####" both give shot.jsx
    return os.path.join(folder, (stem or "scene") + ".jsx")


def summary(report):
    got = report["footage"]
    parts = []
    if got:
        passes = len(got) - 1
        parts.append("the rendered images" + (f" and {passes} pass{'es' if passes != 1 else ''}" if passes else ""))
    if report["camera"]:
        parts.append("the camera")
    if report["lights"]:
        n = report["lights"] if isinstance(report["lights"], int) else len(report["lights"])
        parts.append(f"{n} light{'s' if n != 1 else ''}")
    n = report["nulls"] if isinstance(report["nulls"], int) else len(report["nulls"])
    if n:
        parts.append(f"{n} null{'s' if n != 1 else ''}")
    return "After Effects script saved with " + (", ".join(parts) if parts else "the composition only")


# --- a Render Queue job, in the background ---------------------------------------------------------------------
def start_job(j, path, options):
    from . import render_queue as rq
    old = RUNS.pop(j["id"], None)
    if old is not None:
        rq._kill(old["proc"])
    os.makedirs(rq.folder(), exist_ok=True)
    status = os.path.join(rq.folder(), f"job_{j['id']}_ae.json")
    if os.path.exists(status):
        os.remove(status)
    out = rq.effective_outputs().get(j["id"], "")
    spec = {"file": j["file"], "status": status, "path": path, "camera": j["camera"], "rset": j["rset"],
            "variation": j["variation"], "multipass": j["multipass"], "options": options,
            "output": out if (j["output"] or out != rq.scene_output(j)) else ""}
    spec_path = os.path.join(rq.folder(), f"job_{j['id']}_ae_spec.json")
    with open(spec_path, "w") as f:
        json.dump(spec, f)
    kw = {"start_new_session": True} if os.name != "nt" else {"creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)}
    proc = subprocess.Popen([bpy.app.binary_path, "-b", "--factory-startup", j["file"], "--python", RUNNER, "--", spec_path],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
    RUNS[j["id"]] = {"proc": proc, "status": status, "path": path, "started": time.time()}
    j["message"] = "Writing " + os.path.basename(path) + "..."
    rq.redraw()
    if not bpy.app.timers.is_registered(_poll):
        bpy.app.timers.register(_poll, first_interval=0.3)


def _poll():
    from . import render_queue as rq
    for jid, run in list(RUNS.items()):
        j = rq.job(jid)
        got = rq._read(run["status"]) or {}
        ended = run["proc"].poll() is not None
        if got.get("state") == "done":
            problems = got["report"].get("problems") or []
            if j is not None:                        # short: the list's Message cell is narrow (the Basic tab shows it whole)
                j["message"] = os.path.basename(run["path"]) + " saved" + (". " + problems[0] if problems else "")
        elif got.get("state") == "error" or ended:
            if j is not None:
                j["message"] = "Script not written: " + (got.get("message") or "the scene could not be read")
        else:
            if j is not None and got.get("progress"):
                j["message"] = f"Writing {os.path.basename(run['path'])}... {int(got['progress'] * 100)}%"
            rq.redraw()
            continue
        RUNS.pop(jid, None)
        rq.save()
        rq.redraw()
        if finish_hook[0] is not None:
            finish_hook[0](jid, got)
    return 0.3 if RUNS else None


# --- the command ----------------------------------------------------------------------------------------------
class BLENDA4D_OT_export_after_effects(bpy.types.Operator, ExportHelper):
    bl_idname = "blenda4d.export_after_effects"
    bl_label = "Export to After Effects"
    bl_description = ("Write an After Effects script (.jsx) that rebuilds this render there: the images and passes, "
                      "the moving camera, the lights, and a null for each object with an External Compositing tag")
    filename_ext = ".jsx"
    filter_glob: bpy.props.StringProperty(default="*.jsx", options={"HIDDEN"})
    # not remembered from the last export: a menu that runs its entries without asking must never save over it unasked
    filepath: bpy.props.StringProperty(name="File Path", subtype="FILE_PATH", options={"SKIP_SAVE"})
    job: bpy.props.IntProperty(default=-1, options={"HIDDEN", "SKIP_SAVE"})
    use_footage: bpy.props.BoolProperty(name="Rendered Images", default=True,
                                        description="Bring the rendered images into the composition")
    use_passes: bpy.props.BoolProperty(
        name="Render Passes", default=True,
        description="Each pass of the multi-pass images as a layer of its own, switched off until wanted. Every pass "
                    "and each Cryptomatte is written to its own image sequence beside the script")
    use_camera: bpy.props.BoolProperty(name="Camera", default=True,
                                       description="A 3D camera that moves and zooms as the scene's camera does")
    use_lights: bpy.props.BoolProperty(name="Lights", default=True, description="The scene's lights, as After Effects lights")
    use_nulls: bpy.props.BoolProperty(
        name="Nulls", default=True,
        description="A 3D null (or solid) for each object with an External Compositing tag, following the object")
    scale: bpy.props.FloatProperty(
        name="Scale", default=engine.SCALE, min=0.01, soft_min=1.0, soft_max=1000.0,
        description="After Effects pixels to one scene unit. It sizes the whole scene, camera included, so the "
                    "picture stays the same")

    @classmethod
    def description(cls, context, props):
        if props.job >= 0:
            return ("Write an After Effects script (.jsx) that rebuilds this job's render there: the images and passes, "
                    "the moving camera, the lights, and a null for each object with an External Compositing tag")
        return cls.bl_description

    def _job(self):
        if self.job < 0:
            return None
        from . import render_queue as rq
        return rq.job(self.job)

    def invoke(self, context, event):
        j = self._job()
        if self.job >= 0 and j is None:
            return {"CANCELLED"}
        self.filepath = default_path(context, j)
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def draw(self, context):
        from . import style
        layout = style.wrap(self.layout)
        j = self._job()
        box = layout.column(align=True)
        if j is not None:
            box.label(text=os.path.basename(j["file"]), icon="FILE_BLEND")
            if j["frames"]:
                box.label(text=f"Frames {j['frames'][0]} to {j['frames'][-1]}")
        else:
            scene = context.scene
            frames, fps = scene_frames(scene)
            comp = engine.comp_of(scene, frames, fps)
            box.label(text=f"{comp['width']} x {comp['height']}, {comp['fps']:g} frames a second", icon="SCENE_DATA")
            box.label(text=f"Frames {frames[0]} to {frames[-1]}" if len(frames) > 1 else f"Frame {frames[0]}")
        col = layout.column(heading="Include")
        col.use_property_split = True
        col.use_property_decorate = False
        col.prop(self, "use_footage")
        sub = col.column()
        sub.active = self.use_footage
        sub.prop(self, "use_passes")
        col.prop(self, "use_camera")
        col.prop(self, "use_lights")
        col.prop(self, "use_nulls")
        if j is None and self.use_nulls:
            n = len(engine.tagged(context.scene))
            layout.label(text=f"{n} tagged object{'s' if n != 1 else ''}" if n else "No tagged objects yet", icon="INFO")
        col = layout.column()
        col.use_property_split = True
        col.use_property_decorate = False
        col.prop(self, "scale")

    def execute(self, context):
        options = {"camera": self.use_camera, "lights": self.use_lights, "nulls": self.use_nulls,
                   "footage": self.use_footage, "passes": self.use_passes, "scale": self.scale}
        if not os.path.basename(self.filepath).strip():
            if bpy.app.background:
                self.report({"ERROR"}, "Choose where to save the After Effects script")
            else:                                    # run from a menu that does not ask first: ask now
                bpy.ops.blenda4d.export_after_effects("INVOKE_DEFAULT", job=self.job)
            return {"CANCELLED"}
        path = bpy.path.ensure_ext(self.filepath, ".jsx")
        if self.job >= 0:
            j = self._job()
            if j is None:
                return {"CANCELLED"}
            start_job(j, path, options)
            self.report({"INFO"}, "Writing the After Effects script in the background: the job's Message says when it is saved")
            return {"FINISHED"}
        scene = context.scene
        frames, fps = scene_frames(scene)
        wm = context.window_manager
        wm.progress_begin(0, 100)
        try:
            report = engine.export(scene, path, frames, fps=fps, progress=lambda t: wm.progress_update(int(t * 100)), **options)
        except (OSError, RuntimeError) as ex:
            self.report({"ERROR"}, f"The After Effects script could not be written: {ex}")
            return {"CANCELLED"}
        finally:
            wm.progress_end()
        problems = report["problems"]
        self.report({"WARNING"} if problems else {"INFO"}, summary(report) + (". " + problems[0] if problems else ""))
        return {"FINISHED"}


def _file_export(self, _context):
    col = self.layout.column()
    col.operator_context = "INVOKE_DEFAULT"              # always through the file window, however the menu was opened
    col.operator(BLENDA4D_OT_export_after_effects.bl_idname, text="After Effects Script (.jsx)")


# --- the Render Queue: a right click on a job --------------------------------------------------------------------
# A job's row is made of Blender's own buttons and labels, and Blender gives a button its own right-click menu
# (Copy Data Path...) before any key of ours is asked. So while a Render Queue is on screen a quiet watcher sits in
# front of it: it takes the right clicks that land on a job, and lets everything else through.
def _unit(context):
    """One job row's height in the region's view (Blender's widget height at the interface scale)."""
    prefs = context.preferences.system
    return round(18 * prefs.ui_scale) + 2 * prefs.pixel_size


def _hovered_row(context):
    """The place in the list of the job whose name is under the mouse (Blender says which button that is), or None."""
    try:
        prop = context.property
    except AttributeError:
        return None
    m = re.search(r"b4d_rq\.rows\[(\d+)\]", prop[1]) if prop and prop[1] else None
    return int(m.group(1)) if m else None


def job_under_mouse(context, event):
    """The job whose row the mouse is over, or None. Over a job's name Blender itself says which row it is; over the
    row's other cells the row is counted from where a name was last under the mouse."""
    from . import render_queue as rq
    jobs = rq.S.jobs
    region = context.region
    y = region.view2d.region_to_view(event.mouse_x - region.x, event.mouse_y - region.y)[1]
    area = context.area.as_pointer()
    found = _hovered_row(context)
    if found is not None and found < len(jobs):
        ANCHOR.update(index=found, y=y, area=area)
    elif ANCHOR.get("area") == area:
        found = ANCHOR["index"] + round((ANCHOR["y"] - y) / _unit(context))
    else:
        found = None
    return jobs[found]["id"] if found is not None and 0 <= found < len(jobs) else None


def _job_entries(layout, _context=None):
    from . import render_queue as rq
    j = rq.active()
    rq.menu_entries(layout, (("Open in Render Viewer", "open_viewer", "IMAGE"),
                             (f"Show Image in {rq.FINDER}", "show_image", "FILE_IMAGE"),
                             ("Open Log", "open_log", "TEXT"), None))
    col = layout.column()
    col.enabled = bool(j and j["probed"] and j["status"] != "progress" and rq.first_image(j))
    col.operator_context = "INVOKE_DEFAULT"
    col.operator(BLENDA4D_OT_export_after_effects.bl_idname, text="Export to After Effects...", icon="EXPORT").job = j["id"] if j else -1
    layout.separator()
    rq.menu_entries(layout, (("Edit Scene", "edit", "FILE_BLEND"), ("Remove", "delete", "X")))


class BLENDA4D_OT_rq_right_click(bpy.types.Operator):
    """Opens a job's menu on a right click in the Render Queue; every other event goes on to Blender"""
    bl_idname = "blenda4d.rq_right_click"
    bl_label = "Render Queue Right Click"
    bl_options = {"INTERNAL"}

    def invoke(self, context, event):
        self.key = context.area.as_pointer()
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def modal(self, context, event):
        from . import render_queue as rq
        area, region = context.area, context.region
        if not _state["on"] or area is None or region is None or area.as_pointer() != self.key or roles.role(area) != rq.ROLE:
            CATCHING.discard(self.key)
            return {"CANCELLED", "PASS_THROUGH"}
        if not (region.x <= event.mouse_x < region.x + region.width and region.y <= event.mouse_y < region.y + region.height):
            return {"PASS_THROUGH"}
        if event.type in {"MOUSEMOVE", "LEFTMOUSE"}:                  # remember where a name is, to count rows from
            i = _hovered_row(context)
            if i is not None and i < len(rq.S.jobs):
                ANCHOR.update(index=i, area=self.key,
                              y=region.view2d.region_to_view(event.mouse_x - region.x, event.mouse_y - region.y)[1])
            return {"PASS_THROUGH"}
        if event.type == "RIGHTMOUSE" and event.value == "PRESS" and rq.S.jobs and not rq.D.get("dragging"):
            jid = job_under_mouse(context, event)
            if jid is None:
                return {"PASS_THROUGH"}
            if jid not in rq.S.selected:
                rq.pick(jid)
            else:
                rq.S.active = jid
            shown[0] += 1
            context.window_manager.popup_menu(lambda menu, ctx: _job_entries(menu.layout, ctx),
                                              title=os.path.basename(rq.job(jid)["file"]))
            return {"RUNNING_MODAL"}
        return {"PASS_THROUGH"}


shown = [0]               # how many times the job's menu has been opened (tests read it)


def _watch():
    """Drawn with every Properties editor: a Render Queue on screen gets its right-click watcher (once)."""
    context = bpy.context
    area = context.area
    from . import render_queue as rq
    if not _state["on"] or area is None or context.window is None or roles.role(area) != rq.ROLE:
        return
    key, wkey = area.as_pointer(), context.window.as_pointer()
    if key in CATCHING:
        return
    CATCHING.add(key)

    def start():
        wm = bpy.context.window_manager
        for w in wm.windows if wm else ():
            if w.as_pointer() != wkey:
                continue
            for a in w.screen.areas:
                if a.as_pointer() == key:
                    region = next((r for r in a.regions if r.type == "WINDOW"), None)
                    try:
                        with bpy.context.temp_override(window=w, area=a, region=region):
                            bpy.ops.blenda4d.rq_right_click("INVOKE_DEFAULT")
                        return None
                    except (RuntimeError, ReferenceError, TypeError) as ex:
                        print("Blenda 4D: render queue right click not followed:", ex)
        CATCHING.discard(key)
        return None
    bpy.app.timers.register(start, first_interval=0.0)


def _file_loaded(*_args):
    CATCHING.clear()                                 # a new file ends every watcher
    ANCHOR.clear()


def _button_menu(self, context):
    """Blender's own right-click menu on a job's name gets the job's entries too, should it ever open (the watcher
    above normally takes that click first)."""
    row = getattr(context, "button_pointer", None)
    if row is None or getattr(row, "bl_rna", None) is None or row.bl_rna.identifier != "BLENDA4D_RQRow":
        return
    from . import render_queue as rq
    if row.jid not in rq.S.selected:
        rq.pick(row.jid)
    self.layout.separator()
    _job_entries(self.layout, context)


classes = (BLENDA4D_OT_export_after_effects, BLENDA4D_OT_rq_right_click)


def register():
    engine.register_props()
    for c in classes:
        bpy.utils.register_class(c)
    om_menu.TAGS[KEY] = SPEC
    om_menu.HOOKS[KEY] = (has, add, remove)
    tag_pages.EXTRA_PAGES[KEY] = _page
    bpy.types.TOPBAR_MT_file_export.append(_file_export)
    bpy.types.UI_MT_button_context_menu.append(_button_menu)
    if _menu_item not in menus.MAIN["Render"]:
        menus.MAIN["Render"].append(_menu_item)
    _state["on"] = True
    if _state["draw"] is None and not bpy.app.background:
        _state["draw"] = bpy.types.SpaceProperties.draw_handler_add(_watch, (), "WINDOW", "POST_PIXEL")
    if _file_loaded not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_file_loaded)


def unregister():
    from . import render_queue as rq
    for run in RUNS.values():
        rq._kill(run["proc"])
    RUNS.clear()
    ANCHOR.clear()
    if bpy.app.timers.is_registered(_poll):
        bpy.app.timers.unregister(_poll)
    _state["on"] = False                             # each watcher ends at its next event
    if _state["draw"] is not None:
        bpy.types.SpaceProperties.draw_handler_remove(_state["draw"], "WINDOW")
        _state["draw"] = None
    if _file_loaded in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_file_loaded)
    CATCHING.clear()
    if _menu_item in menus.MAIN["Render"]:
        menus.MAIN["Render"].remove(_menu_item)
    bpy.types.UI_MT_button_context_menu.remove(_button_menu)
    bpy.types.TOPBAR_MT_file_export.remove(_file_export)
    om_menu.TAGS.pop(KEY, None)
    om_menu.HOOKS.pop(KEY, None)
    tag_pages.EXTRA_PAGES.pop(KEY, None)
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
    engine.unregister_props()
