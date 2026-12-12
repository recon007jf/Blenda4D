# SPDX-License-Identifier: GPL-3.0-or-later
"""More tags for the Object Manager's right-click menu, each one Blender's own feature shown as a tag:

  Render     Display (how the object is drawn in the viewport), Compositing (what sees the object in a render,
             holdout, object buffer), Motion Blur (per-object blur in Cycles)
  Material   UVW (the object's UV maps)
  Modeling   SDS Weighting (subdivision creases), Stop (generators and deformers above leave the object alone),
             Boolean (a Boolean modifier on the object)
  Animation  Vibrate (noise on the object's position, scale and rotation, on its delta channels so its own keys stay)
             Align to Path (the object turns to face where its animation takes it next)
  Camera     Motion Camera (a hand-held shake)
  Other      Annotation (a note drawn by the object in the viewport), To Do (a checklist)
  Programming  User Data (settings of your own on the object)
  Rigging    Delta Mush (Corrective Smooth), Point Cache (records the object's motion to a file and plays it back),
             Pose Morph (shape keys: poses edited one by one, then mixed and animated with a slider each)
  MoClone    MoClone Cache (bakes a Cloner's result so it plays back without working it out again)

A tag's settings live on the object (b4d_xtag, or Blender's own settings), so a file keeps them with the add-on off,
except Annotation, To Do and User Data's page, which only Blenda draws."""
import math
import os
import struct

import bpy
from mathutils import Vector

from . import coords, om_menu, tag_pages

# key: (menu, name, icon, what it is in Blender)
SPECS = {
    "DISPLAY": ("Render", "Display", "HIDE_OFF", "Object display settings"),
    "COMPOSITING": ("Render", "Compositing", "NODE_COMPOSITING", "Ray visibility, holdout and pass index"),
    "MOTION_BLUR": ("Render", "Motion Blur", "ONIONSKIN_ON", "Cycles per-object motion blur"),
    "UVW": ("Material", "UVW", "UV", "UV maps"),
    "SDS_WEIGHT": ("Modeling", "SDS Weighting", "SHARPCURVE", "Edge and vertex creases"),
    "STOP": ("Modeling", "Stop", "CANCEL", "Generators and deformers above skip the object"),
    "BOOLEAN": ("Modeling", "Boolean", "MOD_BOOLEAN", "Boolean modifier"),
    "VIBRATE": ("Animation", "Vibrate", "MOD_NOISE", "Noise modifiers on the delta transform"),
    "ALIGN_PATH": ("Animation", "Align to Path", "CURVE_PATH", "Damped Track aimed a few frames ahead"),
    "MOTION_CAMERA": ("Camera", "Motion Camera", "VIEW_CAMERA", "Noise modifiers on the camera's delta transform"),
    "ANNOTATION": ("Other", "Annotation", "FILE_TEXT", "A note drawn in the viewport"),
    "TODO": ("Other", "To Do", "CHECKBOX_HLT", "A checklist kept with the object"),
    "USER_DATA": ("Programming", "User Data", "PROPERTIES", "Custom properties"),
    "DELTA_MUSH": ("Rigging", "Delta Mush", "MOD_SMOOTH", "Corrective Smooth modifier"),
    "POINT_CACHE": ("Rigging", "Point Cache", "FILE_CACHE", "Mesh Cache modifier reading a recorded file"),
    "POSE_MORPH": ("Rigging", "Pose Morph", "SHAPEKEY_DATA", "Shape keys"),
    "MG_CACHE": ("MoClone", "MoClone Cache", "DISK_DRIVE", "Geometry Nodes bake"),
}
DELTA_MUSH, POINT_CACHE, MG_CACHE, BOOLEAN = "Delta Mush", "Point Cache", "MoClone Cache", "Boolean Tag"


def x(ob):
    return ob.b4d_xtag


def _plain_mesh(ob):
    return ob.type == "MESH" and ob.get("b4d_type") is None


def _redraw():
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            a.tag_redraw()


# === Render ==========================================================================================================
SHADING = [("GOURAUD", "Gouraud Shading", "Smooth shading with lights and textures"),
           ("GOURAUD_LINES", "Gouraud Shading (Lines)", "Smooth shading with the polygons' edges on top"),
           ("QUICK", "Quick Shading", "Flat shading without textures"),
           ("QUICK_LINES", "Quick Shading (Lines)", "Flat shading with the polygons' edges on top"),
           ("LINES", "Lines", "The polygons' edges only")]
STYLE = [("WIREFRAME", "Wireframe", "All the polygons' edges"), ("BOX", "Box", "The object's bounding box only")]


def _display(ob):
    t = x(ob)
    kind, wire = "TEXTURED", False
    if t.display_on and t.disp_use_shading:
        kind = {"GOURAUD": "TEXTURED", "GOURAUD_LINES": "TEXTURED", "QUICK": "SOLID", "QUICK_LINES": "SOLID", "LINES": "WIRE"}[t.disp_shading]
        wire = t.disp_shading.endswith("_LINES")
    if t.display_on and t.disp_use_style and t.disp_style == "BOX":
        kind = "BOUNDS"
    if ob.type in NATIVE_DRAWN:
        if ob.display_type != kind:
            ob.display_type = kind
        if ob.show_wire != wire:
            ob.show_wire = wire


NATIVE_DRAWN = {"MESH", "CURVE", "SURFACE", "META", "FONT", "CURVES", "POINTCLOUD", "VOLUME", "GREASEPENCIL"}
_adopt_due = set()


BLENDA_DRAWN = ("b4d_type", "b4d_internal", "b4d_consumed", "b4d_vol_consumed")


def _display_native(ob):
    """Drawn its own way in plain Blender; not Blenda's own wireframes (deformers, a generator's children, helpers)."""
    return (ob.type in NATIVE_DRAWN and (ob.display_type != "TEXTURED" or ob.show_wire)
            and not any(ob.get(k) for k in BLENDA_DRAWN))


def _adopt_display(ob):
    """A drawing style set in plain Blender becomes the Display tag's settings (written past the update functions,
    so Blender's own settings stay exactly as they are)."""
    t = x(ob)
    if t.display_on or not _display_native(ob):
        return
    kind, wire = ob.display_type, ob.show_wire
    shading = {"WIRE": "LINES", "SOLID": "QUICK_LINES" if wire else "QUICK"}.get(kind, "GOURAUD_LINES" if wire else "")
    order = [i[0] for i in SHADING]
    t["display_on"] = True
    t["disp_use_shading"] = bool(shading)
    if shading:
        t["disp_shading"] = order.index(shading)
    if kind == "BOUNDS":
        t["disp_use_style"] = True
        t["disp_style"] = 1                                # Box


def _adopt_later(ob):
    if not _adopt_due:
        bpy.app.timers.register(_adopt_now, first_interval=0.0)
    _adopt_due.add(ob.name)


def _adopt_now():
    for n in list(_adopt_due):
        ob = bpy.data.objects.get(n)
        if ob is not None:
            _adopt_display(ob)
            t = x(ob)                          # found, the tag stays, even once its settings are back to the defaults
            for key, flag in (("COMPOSITING", "comp_on"), ("MOTION_BLUR", "blur_on"), ("USER_DATA", "ud_on")):
                if NATIVE[key](ob) and not t.get(flag):
                    t[flag] = True
    _adopt_due.clear()
    _redraw()


def _page_display(col, ob):
    t = x(ob)
    r = col.row(heading="Shading Mode", align=True)
    r.prop(t, "disp_use_shading", text="")
    s = r.row(align=True); s.active = t.disp_use_shading
    s.prop(t, "disp_shading", text="")
    r = col.row(heading="Style", align=True)
    r.prop(t, "disp_use_style", text="")
    s = r.row(align=True); s.active = t.disp_use_style
    s.prop(t, "disp_style", text="")


RAYS = ("visible_diffuse", "visible_glossy", "visible_transmission", "visible_volume_scatter")


def _rays_set(self, on):
    ob = self.id_data
    for a in RAYS:
        setattr(ob, a, on)


def _rays_get(self):
    ob = self.id_data
    return any(getattr(ob, a) for a in RAYS)


def _buffer_get(self):
    return self.id_data.pass_index > 0


def _buffer_set(self, on):
    ob = self.id_data
    ob.pass_index = self.get("comp_buffer_id", 1) if on else 0
    if on:
        for vl in bpy.context.scene.view_layers:
            vl.use_pass_object_index = True              # the Object Index pass the compositor reads


def _buffer_id_get(self):
    return self.id_data.pass_index or self.get("comp_buffer_id", 1)


def _buffer_id_set(self, v):
    self["comp_buffer_id"] = v
    if self.id_data.pass_index > 0:
        self.id_data.pass_index = v


def _comp_native(ob):
    return (not all(getattr(ob, a) for a in ("visible_shadow", "visible_camera") + RAYS)
            or ob.is_shadow_catcher or ob.is_holdout or ob.pass_index > 0)


def _blur_native(ob):
    c = getattr(ob, "cycles", None)
    return c is not None and (not c.use_motion_blur or not c.use_deform_motion or c.motion_steps != 1)


def _page_compositing(col, ob):
    t = x(ob)
    col.prop(ob, "visible_shadow", text="Cast Shadows")
    col.prop(ob, "visible_camera", text="Seen by Camera")
    col.prop(t, "comp_rays", text="Seen by Rays")
    sub = col.column(); sub.active = t.comp_rays
    sub.prop(ob, "visible_diffuse", text="Seen by GI")
    sub.prop(ob, "visible_transmission", text="Seen by Refraction")
    sub.prop(ob, "visible_glossy", text="Seen by Reflection")
    col.prop(ob, "is_shadow_catcher", text="Compositing Background")
    col.prop(ob, "is_holdout", text="Holdout")
    col.separator()
    r = col.row(heading="Object Buffer", align=True)
    r.prop(t, "comp_buffer", text="")
    s = r.row(align=True); s.active = t.comp_buffer
    s.prop(t, "comp_buffer_id", text="ID")


def _reset_compositing(ob):
    for a in ("visible_shadow", "visible_camera") + RAYS:
        setattr(ob, a, True)
    ob.is_shadow_catcher = ob.is_holdout = False
    ob.pass_index = 0


def _page_motion_blur(col, ob):
    c = getattr(ob, "cycles", None)
    if c is None:
        col.label(text="Per-object blur needs Cycles", icon="INFO")
        return
    col.prop(c, "use_motion_blur", text="Motion Blur")
    sub = col.column(); sub.active = c.use_motion_blur
    sub.prop(c, "use_deform_motion", text="Deformation Blur")
    sub.prop(c, "motion_steps", text="Steps")
    sc = bpy.context.scene
    if sc.render.engine != "CYCLES":
        col.label(text="Only the Cycles renderer blurs objects one by one", icon="INFO")
    if not sc.render.use_motion_blur:
        col.operator("blenda4d.xtag_blur_on", icon="RENDER_ANIMATION")


class BLENDA4D_OT_xtag_blur_on(bpy.types.Operator):
    bl_idname = "blenda4d.xtag_blur_on"
    bl_label = "Turn On Motion Blur for Rendering"
    bl_description = "Motion blur is off in the Render Settings, so nothing is blurred: turn it on"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        context.scene.render.use_motion_blur = True
        return {"FINISHED"}


# === Material: UVW ==================================================================================================
def _page_uvw(col, ob):
    me = ob.data
    box = col.column(align=True)
    box.use_property_split = False
    for i, uv in enumerate(me.uv_layers):
        r = box.row(align=True)
        r.prop(uv, "active_render", text="", icon="RESTRICT_RENDER_OFF" if uv.active_render else "RESTRICT_RENDER_ON", emboss=False)
        r.prop(uv, "name", text="")
        o = r.operator("blenda4d.xtag_uv", text="", icon="X", emboss=False)
        o.index, o.what = i, "REMOVE"
    col.operator("blenda4d.xtag_uv", text="Add UVW", icon="ADD").what = "ADD"


class BLENDA4D_OT_xtag_uv(bpy.types.Operator):
    bl_idname = "blenda4d.xtag_uv"
    bl_label = "UVW"
    bl_options = {"REGISTER", "UNDO"}
    what: bpy.props.StringProperty(options={"SKIP_SAVE"})
    index: bpy.props.IntProperty(options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, props):
        return "Take this UV map off the object" if props.what == "REMOVE" else "Add another UV map, a copy of the active one"

    def execute(self, context):
        ob = context.view_layer.objects.active
        if ob is None or ob.type != "MESH":
            return {"CANCELLED"}
        uvs = ob.data.uv_layers
        if self.what == "REMOVE" and 0 <= self.index < len(uvs):
            uvs.remove(uvs[self.index])
        elif self.what == "ADD":
            uvs.new(name="UVW")
        _redraw()
        return {"FINISHED"}


# === Modeling ========================================================================================================
CREASES = (("crease_edge", "EDGE"), ("crease_vert", "POINT"))


def _page_sds(col, ob):
    t = x(ob)
    col.prop(t, "sds_weight", text="Weight", slider=True)
    r = col.row(align=True)
    r.operator("blenda4d.xtag_crease", text="Selected Edges").what = "EDGE"
    r.operator("blenda4d.xtag_crease", text="Selected Points").what = "POINT"
    col.operator("blenda4d.xtag_crease", text="Clear All").what = "CLEAR"
    col.label(text="A Subdivision Surface above keeps weighted edges sharper", icon="INFO")


class BLENDA4D_OT_xtag_crease(bpy.types.Operator):
    bl_idname = "blenda4d.xtag_crease"
    bl_label = "SDS Weight"
    bl_options = {"REGISTER", "UNDO"}
    what: bpy.props.StringProperty(options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, props):
        return {"EDGE": "Give the selected edges the Weight (Edge Crease in Blender)",
                "POINT": "Give the selected points the Weight (Vertex Crease in Blender)",
                "CLEAR": "Set every weight back to 0"}.get(props.what, "")

    def execute(self, context):
        ob = context.view_layer.objects.active
        if ob is None or ob.type != "MESH":
            return {"CANCELLED"}
        edit = ob.mode == "EDIT"
        if edit:
            ob.update_from_editmode()
            bpy.ops.object.mode_set(mode="OBJECT")
        me = ob.data
        w = x(ob).sds_weight / 100.0
        for name, dom in CREASES:
            if self.what == "CLEAR":
                a = me.attributes.get(name)
                if a is not None:
                    a.data.foreach_set("value", [0.0] * len(a.data))
                continue
            if dom != self.what:
                continue
            a = me.attributes.get(name) or me.attributes.new(name, "FLOAT", dom)
            elems = me.edges if dom == "EDGE" else me.vertices
            for i, e in enumerate(elems):
                if e.select:
                    a.data[i].value = w
        me.update()
        if edit:
            bpy.ops.object.mode_set(mode="EDIT")
        return {"FINISHED"}


def _stop_get(name):
    return lambda self: bool(self.id_data.get(name, 0))


def _stop_set(name):
    def f(self, on):
        ob = self.id_data
        ob[name] = int(on)
        _resync()
    return f


def _resync():
    from . import deformers, generators
    sc = bpy.context.scene
    try:
        generators.sync(sc)
        deformers.sync(sc)
    except Exception as ex:
        print("Blenda 4D: stop tag", ex)
    _redraw()


def stopped(ob, what):
    """Does a Stop tag keep generators ("GEN") or deformers ("DEF") off this object? (generators.py, deformers.py)"""
    return bool(ob.get("b4d_stop_gen" if what == "GEN" else "b4d_stop_def", 0))


def _page_stop(col, ob):
    t = x(ob)
    col.prop(t, "stop_def", text="Deformers")
    col.prop(t, "stop_gen", text="Generators")


BOOL_MODES = [("DIFFERENCE", "A subtract B", "Cut the other object out of this one"), ("UNION", "A union B", "Join the two"),
              ("INTERSECT", "A intersect B", "Keep only where they overlap")]


MOD_TYPES = {"DELTA_MUSH": "CORRECTIVE_SMOOTH", "POINT_CACHE": "MESH_CACHE", "BOOLEAN": "BOOLEAN", "MG_CACHE": None}


def base(key):
    """A tag's kind: "BOOLEAN" for "BOOLEAN" and for "BOOLEAN|Boolean.001", the tag of a further Boolean modifier."""
    return key.partition("|")[0]


def mod(ob, key):
    """The tag's modifier. The kind's own key stands for the one the tag made, or else the first of its kind made in
    plain Blender; "<kind>|<modifier name>" stands for each further one, so every modifier of the kind is a tag."""
    b, _sep, name = key.partition("|")
    if name:
        m = ob.modifiers.get(name)
        return m if m is not None and m.type == MOD_TYPES.get(b) and m != mod(ob, b) else None
    m = ob.modifiers.get(MODS[b])
    if m is None and MOD_TYPES[b] is not None:
        m = next((m for m in ob.modifiers if m.type == MOD_TYPES[b]), None)
    return m


def further(ob):
    """(modifier, key) for each Boolean, Corrective Smooth and Mesh Cache modifier after the first of its kind."""
    out = []
    for b, typ in MOD_TYPES.items():
        if typ is not None:
            first = mod(ob, b)
            out += [(m, f"{b}|{m.name}") for m in ob.modifiers if m.type == typ and m != first]
    return out


def tag_mods(ob):
    """Every modifier one of these tags shows, one tag each (nothing_hidden.py leaves these out)."""
    out = {m for m, _k in further(ob)}
    for b in MODS:
        m = mod(ob, b)
        if m is not None:
            out.add(m)
    return out


def _shown_mod(t, b):
    """The modifier of kind b whose page the Attribute Manager shows for this object; else the first of the kind."""
    ob = t.id_data
    s = getattr(bpy.context.window_manager, "b4d_am_subject", "")
    pre = f"OTAG:{ob.name}:"
    if s.startswith(pre) and base(s[len(pre):]) == b:
        m = mod(ob, s[len(pre):])
        if m is not None:
            return m
    return mod(ob, b)


def _page_boolean(col, ob, key="BOOLEAN"):
    m = mod(ob, key)
    if m is None:
        return
    col.prop(m, "operation", text="Mode")
    col.prop(m, "object", text="Object B")
    col.prop(x(ob), "bool_hide", text="Hide Object B")
    col.prop(x(ob), "bool_quality", text="High Quality")
    if m.object is None:
        col.label(text="Drag an object from the Object Manager onto this page", icon="INFO")


def _hide_b(m, on):
    if m is not None and m.object is not None:
        m.object.display_type = "WIRE" if on else "TEXTURED"
        m.object.hide_render = on


def _hide_get(self):
    """Read off Object B itself, so a Boolean made in plain Blender shows what it really does."""
    m = _shown_mod(self, "BOOLEAN")
    if m is not None and m.object is not None:
        return m.object.display_type == "WIRE" and m.object.hide_render
    return bool(self.get("bool_hide", True))


def _hide_set(self, on):
    self["bool_hide"] = on
    _hide_b(_shown_mod(self, "BOOLEAN"), on)


def _quality_get(self):
    m = _shown_mod(self, "BOOLEAN")
    return m.solver == "EXACT" if m is not None else bool(self.get("bool_quality", True))


def _quality_set(self, on):
    self["bool_quality"] = on
    m = _shown_mod(self, "BOOLEAN")
    if m is not None:
        m.solver = "EXACT" if on else "FLOAT"


# === Animation and camera: noise on the delta channels ===============================================================
NOISE_CHANNELS = (("delta_location", "pos"), ("delta_rotation_euler", "rot"), ("delta_scale", "scl"))


def _channelbag(ob, make):
    from bpy_extras import anim_utils
    ad = ob.animation_data
    if (ad is None or ad.action is None or ad.action_slot is None) and not make:
        return None
    if ad is None:
        ad = ob.animation_data_create()
    if ad.action is None:
        ad.action = bpy.data.actions.new(f"{ob.name}Action")
    if ad.action_slot is None:
        slot = ad.action.slots.new(ob.id_type, ob.name)
        ad.action_slot = slot
    return anim_utils.action_ensure_channelbag_for_slot(ad.action, ad.action_slot) if make else \
        anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)


def _noise(ob, tag, chans):
    """chans: {data path: (amplitudes x3 or None, frequency Hz)}. One noise modifier named after the tag on each
    delta channel; channels left out lose this tag's modifier, and their curve goes when nothing else is on it."""
    cb = _channelbag(ob, any(v and v[0] for v in chans.values()))
    if cb is None:
        return
    fps = bpy.context.scene.render.fps / max(bpy.context.scene.render.fps_base, 1e-6)
    seed = x(ob).seed
    for path, _short in NOISE_CHANNELS:
        want = chans.get(path)
        for i in range(3):
            fc = cb.fcurves.find(path, index=i)
            amp = want[0][i] if want and want[0] else 0.0
            if fc is None and not amp:
                continue
            if fc is None:
                fc = cb.fcurves.new(path, index=i)
                rest = 1.0 if path == "delta_scale" else 0.0
                fc.keyframe_points.insert(bpy.context.scene.frame_start, rest)
            m = next((m for m in fc.modifiers if m.type == "NOISE" and m.name == tag), None)
            if not amp:
                if m is not None:
                    fc.modifiers.remove(m)
                if not len(fc.modifiers) and len(fc.keyframe_points) <= 1:   # only the rest key it was given
                    cb.fcurves.remove(fc)
                    setattr(getattr(ob, path), "xyz"[i], 1.0 if path == "delta_scale" else 0.0)
                continue
            if m is None:
                m = fc.modifiers.new("NOISE")
                m.name = tag
            m.strength = abs(amp) * 2.0                  # Blender's noise swings half its strength either way
            m.scale = fps / max(want[1], 0.01)
            m.phase = seed * 0.731 + i * 17.3 + {"delta_location": 0, "delta_rotation_euler": 53.1, "delta_scale": 97.7}[path]
            m.depth = 1


def _vibrate(ob):
    t = x(ob)
    if not t.vib_on:
        _noise(ob, "Vibrate", {})
        return
    rot = tuple(t.vib_rot_amp)
    _noise(ob, "Vibrate", {
        "delta_location": (tuple(t.vib_pos_amp) if t.vib_pos else None, t.vib_pos_freq),
        "delta_scale": (((t.vib_scl_amp[0],) * 3 if t.vib_scl_uniform else tuple(t.vib_scl_amp)) if t.vib_scl else None, t.vib_scl_freq),
        "delta_rotation_euler": (tuple(rot) if t.vib_rot else None, t.vib_rot_freq)})


def _page_vibrate(col, ob):
    t = x(ob)
    col.prop(t, "vib_pos", text="Enable Position")
    s = col.column(); s.active = t.vib_pos
    s.prop(t, "vib_pos_amp_y", text="Amplitude")
    s.prop(t, "vib_pos_freq", text="Frequency")
    col.separator()
    col.prop(t, "vib_scl", text="Enable Scale")
    s = col.column(); s.active = t.vib_scl
    s.prop(t, "vib_scl_uniform", text="Uniform Amplitude")
    if t.vib_scl_uniform:
        s.prop(t, "vib_scl_amp_y", index=0, text="Amplitude")
    else:
        s.prop(t, "vib_scl_amp_y", text="Amplitude")
    s.prop(t, "vib_scl_freq", text="Frequency")
    col.separator()
    col.prop(t, "vib_rot", text="Enable Rotation")
    s = col.column(); s.active = t.vib_rot
    s.prop(t, "vib_rot_amp_y", text="Amplitude")
    s.prop(t, "vib_rot_freq", text="Frequency")
    col.separator()
    col.prop(t, "seed", text="Seed")


def _motion_camera(ob):
    t = x(ob)
    if not t.mcam_on:
        _noise(ob, "Motion Camera", {})
        return
    k = t.mcam_strength / 100.0
    _noise(ob, "Motion Camera", {
        "delta_location": (tuple(a * k for a in t.mcam_pos_amp), t.mcam_freq),
        "delta_rotation_euler": (tuple(a * k for a in t.mcam_rot_amp), t.mcam_freq)})


def _page_motion_camera(col, ob):
    t = x(ob)
    col.label(text="Camera Shake")
    col.prop(t, "mcam_strength", text="Strength", slider=True)
    col.prop(t, "mcam_freq", text="Frequency")
    col.prop(t, "mcam_pos_amp_y", text="Position")
    col.prop(t, "mcam_rot_amp_y", text="Rotation")
    col.prop(t, "seed", text="Seed")


# --- Align to Path: a hidden helper plays the object's own motion a few frames early; the object faces it ------------
AHEAD = "b4d align ahead"


def _align(ob):
    t = x(ob)
    helper = t.path_helper
    con = ob.constraints.get(AHEAD)
    if not t.path_on:
        if con is not None:
            ob.constraints.remove(con)
        if helper is not None:
            bpy.data.objects.remove(helper)
        return
    if helper is None:
        helper = bpy.data.objects.new(f"{ob.name} Look Ahead", None)
        helper["b4d_internal"] = True                    # never listed in the Object Manager
        helper.hide_viewport = helper.hide_render = helper.hide_select = True
        for c in ob.users_collection:
            c.objects.link(helper)
        t.path_helper = helper
    helper.parent = ob.parent
    helper.matrix_parent_inverse = ob.matrix_parent_inverse.copy()
    ad = ob.animation_data
    act = ad.action if ad is not None else None
    had = helper.animation_data or helper.animation_data_create()
    if act is not None:
        tr = had.nla_tracks[0] if len(had.nla_tracks) else had.nla_tracks.new()
        st = tr.strips[0] if len(tr.strips) else None
        if st is None or st.action != act:
            if st is not None:
                tr.strips.remove(st)
            st = tr.strips.new("Ahead", int(act.frame_range[0]), act)
            st.extrapolation = "HOLD"
        try:
            st.action_slot = ad.action_slot
        except (AttributeError, TypeError):
            pass
        n = act.frame_range[1] - act.frame_range[0]
        st.frame_start_ui = act.frame_range[0] - t.path_ahead
        st.frame_end_ui = st.frame_start_ui + n
    if con is None:
        con = ob.constraints.new("DAMPED_TRACK")
        con.name = AHEAD
    con.target = helper
    con.track_axis = t.path_axis
    helper.update_tag()


def _page_align(col, ob):
    t = x(ob)
    col.prop(t, "path_ahead", text="Look Ahead")
    col.prop(t, "path_axis", text="Axis")
    ad = ob.animation_data
    if ad is None or ad.action is None:
        col.label(text="Animate the object's position: it turns along the way", icon="INFO")


# === Notes ===========================================================================================================
def _page_annotation(col, ob):
    t = x(ob)
    col.prop(t, "note_text", text="Text")
    col.prop(t, "note_color", text="Color")
    col.prop(t, "note_show", text="Show")


_draw = [None]


def _draw_notes():
    import blf
    import gpu
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    from gpu_extras.batch import batch_for_shader
    ctx = bpy.context
    region, rv = ctx.region, ctx.region_data
    if region is None or rv is None or ctx.view_layer is None:
        return
    from . import switch
    if not switch.is_on():
        return
    font = 0
    scale = ctx.preferences.system.ui_scale
    size = 12 * scale
    sh = gpu.shader.from_builtin("UNIFORM_COLOR")
    for ob in ctx.view_layer.objects:
        t = getattr(ob, "b4d_xtag", None)
        if t is None or not t.note_on or not t.note_text or not ob.visible_get():
            continue
        if t.note_show == "SELECTED" and not ob.select_get():
            continue
        p = location_3d_to_region_2d(region, rv, ob.matrix_world.translation)
        if p is None:
            continue
        blf.size(font, size)
        w, h = blf.dimensions(font, t.note_text)
        pad = 4 * scale
        x0, y0 = p.x + 12 * scale, p.y + 12 * scale
        box = ((x0 - pad, y0 - pad), (x0 + w + pad, y0 - pad), (x0 + w + pad, y0 + h + pad), (x0 - pad, y0 + h + pad))
        gpu.state.blend_set("ALPHA")
        sh.uniform_float("color", (*t.note_color, 0.9))
        batch_for_shader(sh, "TRI_FAN", {"pos": box}).draw(sh)
        sh.uniform_float("color", (*t.note_color, 0.9))
        batch_for_shader(sh, "LINES", {"pos": ((p.x, p.y), (x0 - pad, y0 - pad))}).draw(sh)
        gpu.state.blend_set("NONE")
        light = sum(t.note_color) / 3 > 0.55                  # dark letters on a light note, light on a dark one
        blf.color(font, *((0.05, 0.05, 0.05, 1.0) if light else (0.97, 0.97, 0.97, 1.0)))
        blf.position(font, x0, y0, 0)
        blf.draw(font, t.note_text)


def _page_todo(col, ob):
    t = x(ob)
    done = sum(1 for i in t.todo if i.done)
    col.label(text=f"{done} of {len(t.todo)} done" if len(t.todo) else "Nothing to do yet")
    box = col.column(align=True)
    box.use_property_split = False
    for i, it in enumerate(t.todo):
        r = box.row(align=True)
        r.prop(it, "done", text="")
        r.prop(it, "text", text="")
        o = r.operator("blenda4d.xtag_todo", text="", icon="X", emboss=False)
        o.index, o.add = i, False
    col.operator("blenda4d.xtag_todo", text="Add Item", icon="ADD").add = True


class BLENDA4D_OT_xtag_todo(bpy.types.Operator):
    bl_idname = "blenda4d.xtag_todo"
    bl_label = "To Do Item"
    bl_options = {"REGISTER", "UNDO"}
    add: bpy.props.BoolProperty(options={"SKIP_SAVE"})
    index: bpy.props.IntProperty(options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, props):
        return "Add a line to the list" if props.add else "Take this line off the list"

    def execute(self, context):
        ob = context.view_layer.objects.active
        if ob is None:
            return {"CANCELLED"}
        todo = x(ob).todo
        if self.add:
            todo.add().text = "Something to do"
        elif 0 <= self.index < len(todo):
            todo.remove(self.index)
        _redraw()
        return {"FINISHED"}


# --- User Data: custom properties of the user's own -------------------------------------------------------------------
UD_TYPES = [("FLOAT", "Float", "A number with decimals"), ("INT", "Integer", "A whole number"), ("BOOL", "Boolean", "On or off"),
            ("STRING", "String", "Text"), ("COLOR", "Color", "A colour"), ("VECTOR", "Vector", "Three numbers")]


def user_keys(ob):
    """The object's own custom properties: the ones added here first, in order, then any made in plain Blender."""
    def plain(k):
        return not k.startswith(("b4d", "_")) and type(ob[k]).__name__ not in {"IDPropertyGroup", "dict"}
    names = [n for n in x(ob).ud_names.split("\n") if n and n in ob.keys()]
    return names + [k for k in ob.keys() if k not in names and plain(k)]


def _page_user_data(col, ob):
    keys = user_keys(ob)
    if not keys:
        col.label(text="No user data yet")
    for k in keys:
        r = col.row(align=True)
        r.prop(ob, f'["{k}"]', text=k)
        o = r.operator("blenda4d.xtag_user_data", text="", icon="X", emboss=False)
        o.name, o.kind = k, "REMOVE"
    col.operator_menu_enum("blenda4d.xtag_user_data", "kind", text="Add User Data", icon="ADD")


class BLENDA4D_OT_xtag_user_data(bpy.types.Operator):
    bl_idname = "blenda4d.xtag_user_data"
    bl_label = "User Data"
    bl_description = "Add a setting of your own to the object, to animate or drive other settings with"
    bl_options = {"REGISTER", "UNDO"}
    kind: bpy.props.EnumProperty(items=UD_TYPES + [("REMOVE", "Remove", "Take this setting off the object")], options={"SKIP_SAVE"})
    name: bpy.props.StringProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        ob = context.view_layer.objects.active
        if ob is None:
            return {"CANCELLED"}
        t = x(ob)
        names = [n for n in t.ud_names.split("\n") if n]
        if self.kind == "REMOVE":
            if self.name in ob.keys():
                del ob[self.name]
            names = [n for n in names if n != self.name]
        else:
            base = {k: n for k, n, _d in UD_TYPES}[self.kind]
            name, i = base, 1
            while name in ob.keys():
                i += 1
                name = f"{base} {i}"
            ob[name] = {"FLOAT": 0.0, "INT": 0, "BOOL": False, "STRING": "", "COLOR": [1.0, 1.0, 1.0], "VECTOR": [0.0, 0.0, 0.0]}[self.kind]
            ui = ob.id_properties_ui(name)
            if self.kind == "COLOR":
                ui.update(subtype="COLOR", min=0.0, max=1.0)
            elif self.kind == "VECTOR":
                ui.update(subtype="XYZ")
            elif self.kind == "FLOAT":
                ui.update(soft_min=0.0, soft_max=1.0)
            names.append(name)
        t.ud_names = "\n".join(names)
        _redraw()
        return {"FINISHED"}


# === Rigging and caches ==============================================================================================
def _page_delta_mush(col, ob, key="DELTA_MUSH"):
    m = mod(ob, key)
    if m is None:
        return
    col.prop(m, "iterations", text="Iterations")
    col.prop(m, "factor", text="Strength", slider=True)
    col.prop(m, "scale", text="Scale")
    col.prop_search(m, "vertex_group", ob, "vertex_groups", text="Vertex Map")
    r = col.row()
    r.operator("blenda4d.xtag_mush_bind", text="Unbind" if m.is_bind else "Bind", icon="UNLINKED" if m.is_bind else "LINKED").key = key


class BLENDA4D_OT_xtag_mush_bind(bpy.types.Operator):
    bl_idname = "blenda4d.xtag_mush_bind"
    bl_label = "Bind"
    bl_description = ("Remember the shape now as the rest shape, so the smoothing keeps only what the deformers add; "
                      "unbound, the object's own shape is the rest")
    bl_options = {"REGISTER", "UNDO"}
    key: bpy.props.StringProperty(default="DELTA_MUSH", options={"SKIP_SAVE", "HIDDEN"})

    def execute(self, context):
        ob = context.view_layer.objects.active
        m = mod(ob, self.key) if ob and base(self.key) == "DELTA_MUSH" else None
        if m is None:
            return {"CANCELLED"}
        m.rest_source = "BIND"
        with context.temp_override(object=ob, active_object=ob):
            bpy.ops.object.correctivesmooth_bind(modifier=m.name)
        if not m.is_bind:
            m.rest_source = "ORCO"
        return {"FINISHED"}


# --- Pose Morph: the object's shape keys. The first is the base pose; each other pose is mixed in by its strength. -----
BASE_POSE = "Base Pose"


def poses(ob):
    k = ob.data.shape_keys if ob.type == "MESH" else None
    return list(k.key_blocks) if k is not None else []


def _pose_mode_get(self):
    return 0 if self.id_data.show_only_shape_key else 1        # Blender's own "show this shape key only" is the mode


def _pose_mode_set(self, v):
    _pose_mode(self.id_data, v == 0)


def _pose_mode(ob, edit=None):
    """Edit shows the picked pose at full strength, so changing the points changes that pose; Animate shows the mix."""
    if not poses(ob):
        return
    if edit is None:
        edit = ob.show_only_shape_key
    ob.show_only_shape_key = edit
    ob.use_shape_key_edit_mode = edit
    if not edit:
        ob.active_shape_key_index = 0          # in Animate, editing the points changes the base, as with no tag


class _object_mode:
    """Shape keys are added and removed outside Edit mode; the points' edit mode comes back afterwards."""
    def __init__(self, context, ob):
        self.context, self.ob, self.was = context, ob, ob.mode

    def __enter__(self):
        if self.was == "EDIT":
            from . import tag_paint
            tag_paint._mode_set(self.context, "OBJECT")

    def __exit__(self, *a):
        if self.was == "EDIT" and self.ob.mode != "EDIT":
            from . import tag_paint
            tag_paint._mode_set(self.context, "EDIT")


def _page_pose_morph(col, ob):
    ps = poses(ob)
    if not ps:
        return
    t = x(ob)
    col.row().prop(t, "pm_mode", expand=True)
    col.separator()
    if t.pm_mode == "EDIT":
        for i, kb in enumerate(ps):
            r = col.row(align=True)
            on = i == ob.active_shape_key_index
            o = r.operator("blenda4d.xtag_pose", text="", icon="RADIOBUT_ON" if on else "RADIOBUT_OFF", emboss=False)
            o.action, o.index = "PICK", i
            r.prop(kb, "name", text="")
            if i:
                o = r.operator("blenda4d.xtag_pose", text="", icon="X", emboss=False)
                o.action, o.index = "REMOVE", i
            else:
                r.label(text="", icon="BLANK1")
        col.operator("blenda4d.xtag_pose", text="Add Pose", icon="ADD").action = "ADD"
        col.label(text="Pick a pose, then change its points", icon="INFO")
    else:
        if len(ps) < 2:
            col.label(text="No poses yet: add them in Edit mode")
        for kb in ps[1:]:
            col.prop(kb, "value", text=kb.name, slider=True)


class BLENDA4D_OT_xtag_pose(bpy.types.Operator):
    bl_idname = "blenda4d.xtag_pose"
    bl_label = "Pose"
    bl_options = {"REGISTER", "UNDO"}
    action: bpy.props.EnumProperty(items=[("PICK", "Pick", ""), ("ADD", "Add", ""), ("REMOVE", "Remove", "")], options={"SKIP_SAVE"})
    index: bpy.props.IntProperty(options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, props):
        return {"PICK": "Show this pose and edit it: changing the points now changes this pose",
                "ADD": "Add a pose, the same as the base pose until you change its points",
                "REMOVE": "Take this pose off the object"}[props.action]

    def execute(self, context):
        ob = context.view_layer.objects.active
        ps = poses(ob) if ob is not None else []
        if not ps:
            return {"CANCELLED"}
        if self.action == "PICK":
            ob.active_shape_key_index = min(self.index, len(ps) - 1)
        elif self.action == "ADD":
            with _object_mode(context, ob):
                names = {kb.name for kb in ps}
                n = 0
                while f"Pose {n}" in names:
                    n += 1
                ob.shape_key_add(name=f"Pose {n}", from_mix=False).value = 0.0      # mixed in only when you raise it
                ob.active_shape_key_index = len(ob.data.shape_keys.key_blocks) - 1
        elif self.action == "REMOVE" and 0 < self.index < len(ps):
            with _object_mode(context, ob):
                ob.shape_key_remove(ps[self.index])
                ob.active_shape_key_index = min(ob.active_shape_key_index, len(ob.data.shape_keys.key_blocks) - 1)
        _pose_mode(ob)
        _redraw()
        return {"FINISHED"}


def cache_path(ob, extra=""):
    """The recording beside the saved scene; a further Point Cache tag's carries its modifier's name too."""
    return f"//cache/{bpy.path.clean_name(ob.name + (' ' + extra if extra else ''))}.pc2"


def write_pc2(path, frames):
    """frames: [[(x, y, z), ...], ...], all the same length."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    n = len(frames[0]) if frames else 0
    with open(path, "wb") as f:
        f.write(struct.pack("<12siiffi", b"POINTCACHE2\0", 1, n, float(bpy.context.scene.frame_start), 1.0, len(frames)))
        for pts in frames:
            f.write(struct.pack(f"<{3 * n}f", *[c for p in pts for c in p]))


def _page_point_cache(col, ob, key="POINT_CACHE"):
    m = mod(ob, key)
    if m is None:
        return
    col.operator("blenda4d.xtag_point_cache", text="Calculate", icon="REC").key = key
    col.prop(x(ob), "pc_play", text="Play")
    col.prop(m, "frame_start", text="Offset")
    col.prop(m, "frame_scale", text="Speed")
    col.prop(m, "factor", text="Strength", slider=True)
    path = bpy.path.abspath(m.filepath)
    col.label(text="Recorded" if os.path.exists(path) else "Nothing recorded yet: click Calculate" if bpy.data.filepath else
              "Save the scene first: the recording goes beside it", icon="INFO")


class BLENDA4D_OT_xtag_point_cache(bpy.types.Operator):
    bl_idname = "blenda4d.xtag_point_cache"
    bl_label = "Calculate"
    bl_description = ("Record where every point of the object is on each frame of the scene, so it plays back from the "
                      "file without working anything out (a .pc2 file in a cache folder beside the saved scene)")
    bl_options = {"REGISTER", "UNDO"}
    key: bpy.props.StringProperty(default="POINT_CACHE", options={"SKIP_SAVE", "HIDDEN"})

    @classmethod
    def poll(cls, context):
        ob = context.view_layer.objects.active
        return ob is not None and mod(ob, "POINT_CACHE") is not None and bool(bpy.data.filepath)

    @classmethod
    def description(cls, context, props):
        return cls.bl_description if bpy.data.filepath else "Save the scene first: the recording goes beside it"

    def execute(self, context):
        ob = context.view_layer.objects.active
        m = mod(ob, self.key) if base(self.key) == "POINT_CACHE" else None
        if m is None:
            return {"CANCELLED"}
        sc = context.scene
        keep = sc.frame_current
        m.show_viewport = False                          # record what the object does without its own playback
        frames = []
        try:
            for f in range(sc.frame_start, sc.frame_end + 1):
                sc.frame_set(f)
                me = ob.evaluated_get(context.evaluated_depsgraph_get()).data
                frames.append([tuple(v.co) for v in me.vertices])
        finally:
            sc.frame_set(keep)
        m.filepath = cache_path(ob, m.name if "|" in self.key else "")
        write_pc2(bpy.path.abspath(m.filepath), frames)
        m.cache_format = "PC2"
        m.show_viewport = m.show_render = True
        ob.update_tag()
        self.report({"INFO"}, f"{len(frames)} frames recorded")
        return {"FINISHED"}


def _cache_tree():
    t = bpy.data.node_groups.get("Blenda MoClone Cache")
    if t is None:
        t = bpy.data.node_groups.new("Blenda MoClone Cache", "GeometryNodeTree")
        t.is_modifier = True
        t.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        t.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        i, o, b = t.nodes.new("NodeGroupInput"), t.nodes.new("NodeGroupOutput"), t.nodes.new("GeometryNodeBake")
        i.location, b.location, o.location = (-300, 0), (0, 0), (300, 0)
        if not len(b.bake_items):                        # made from Python it has none; linking to its blank socket adds none
            b.bake_items.new("GEOMETRY", "Geometry")
        t.links.new(i.outputs[0], b.inputs[0])
        t.links.new(b.outputs[0], o.inputs[0])
    return t


def _page_mg_cache(col, ob):
    m = ob.modifiers.get(MG_CACHE)
    if m is None:
        return
    r = col.row(align=True)
    r.operator("blenda4d.xtag_mg_cache", text="Bake", icon="REC").clear = False
    r.operator("blenda4d.xtag_mg_cache", text="Clear Cache", icon="TRASH").clear = True
    col.prop(x(ob), "mg_play", text="Play")
    col.label(text=(f"Baked, frames {ob['b4d_mg_baked'][0]} to {ob['b4d_mg_baked'][1]}" if ob.get("b4d_mg_baked") else "Not baked yet"), icon="INFO")


class BLENDA4D_OT_xtag_mg_cache(bpy.types.Operator):
    bl_idname = "blenda4d.xtag_mg_cache"
    bl_label = "MoClone Cache"
    bl_options = {"REGISTER", "UNDO"}
    clear: bpy.props.BoolProperty(options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, props):
        return ("Forget the baked frames: the Cloner works its result out live again" if props.clear else
                "Work out the Cloner's result on every frame of the scene once and keep it in the file, so it plays back quickly")

    def execute(self, context):
        ob = context.view_layer.objects.active
        m = ob.modifiers.get(MG_CACHE) if ob else None
        if m is None or not len(m.bakes):
            return {"CANCELLED"}
        b = m.bakes[0]
        kw = dict(session_uid=ob.session_uid, modifier_name=m.name, bake_id=b.bake_id)
        with context.temp_override(object=ob, active_object=ob):
            if self.clear:
                bpy.ops.object.geometry_node_bake_delete_single(**kw)
                ob.pop("b4d_mg_baked", None)
            else:
                m.bake_target = "PACKED"
                b.bake_mode = "ANIMATION"
                b.use_custom_simulation_frame_range = True
                b.frame_start, b.frame_end = context.scene.frame_start, context.scene.frame_end
                bpy.ops.object.geometry_node_bake_single(**kw)
                ob["b4d_mg_baked"] = [b.frame_start, b.frame_end]
        _redraw()
        return {"FINISHED"}


# === has / add / remove ==============================================================================================
FLAG = {"DISPLAY": "display_on", "COMPOSITING": "comp_on", "MOTION_BLUR": "blur_on", "STOP": "stop_on", "VIBRATE": "vib_on",
        "MOTION_CAMERA": "mcam_on", "ALIGN_PATH": "path_on", "ANNOTATION": "note_on", "TODO": "todo_on", "USER_DATA": "ud_on"}
MODS = {"DELTA_MUSH": DELTA_MUSH, "POINT_CACHE": POINT_CACHE, "MG_CACHE": MG_CACHE, "BOOLEAN": BOOLEAN}


def fits(ob, key):
    if key in {"UVW", "SDS_WEIGHT"}:
        return _plain_mesh(ob)
    if key in {"DELTA_MUSH", "POINT_CACHE", "BOOLEAN"}:
        return ob.type == "MESH"
    if key == "POSE_MORPH":
        return _plain_mesh(ob)
    if key == "MOTION_BLUR":
        return ob.type not in {"CAMERA", "LIGHT", "EMPTY", "SPEAKER", "LIGHT_PROBE"}
    if key in {"COMPOSITING", "DISPLAY"}:
        return ob.type not in {"CAMERA", "EMPTY", "SPEAKER", "LIGHT_PROBE", "ARMATURE"}
    if key == "MOTION_CAMERA":
        return ob.type == "CAMERA"
    if key == "MG_CACHE":
        return ob.get("b4d_type") == "cloner"
    return True


NATIVE = {"DISPLAY": _display_native,
          "COMPOSITING": lambda ob: ob.type in NATIVE_DRAWN and _comp_native(ob),
          "MOTION_BLUR": lambda ob: fits(ob, "MOTION_BLUR") and _blur_native(ob),
          "USER_DATA": lambda ob: bool(user_keys(ob))}


def has(ob, key):
    if key in NATIVE and not getattr(x(ob), FLAG[key]) and NATIVE[key](ob):
        _adopt_later(ob)
        return True
    if key in FLAG:
        return bool(getattr(x(ob), FLAG[key]))
    if key == "UVW":
        return _plain_mesh(ob) and len(ob.data.uv_layers) > 0
    if key == "SDS_WEIGHT":
        return ob.type == "MESH" and any(ob.data.attributes.get(n) is not None for n, _d in CREASES)
    if base(key) in MODS:
        return mod(ob, key) is not None
    if key == "POSE_MORPH":
        return bool(poses(ob))
    return False


def add(context, ob, key):
    if "|" in key or not fits(ob, key) or has(ob, key):     # a further modifier's tag comes from the modifier, not a menu
        return False
    t = x(ob)
    if key in FLAG:
        setattr(t, FLAG[key], True)
    if key == "STOP":
        ob["b4d_stop_def"] = ob["b4d_stop_gen"] = 1     # a new Stop tag stops both
        _resync()
    elif key == "UVW":
        ob.data.uv_layers.new(name="UVW")
    elif key == "SDS_WEIGHT":
        ob.data.attributes.new("crease_edge", "FLOAT", "EDGE")
    elif key == "BOOLEAN":
        m = ob.modifiers.new(BOOLEAN, "BOOLEAN")
        m.operation = "DIFFERENCE"
        m.solver = "EXACT" if t.get("bool_quality", True) else "FLOAT"
    elif key == "DELTA_MUSH":
        m = ob.modifiers.new(DELTA_MUSH, "CORRECTIVE_SMOOTH")
        m.iterations = 10
        m.rest_source = "ORCO"
    elif key == "POINT_CACHE":
        m = ob.modifiers.new(POINT_CACHE, "MESH_CACHE")
        m.cache_format = "PC2"
        m.filepath = cache_path(ob)
        m.frame_start = 0.0
    elif key == "MG_CACHE":
        m = ob.modifiers.new(MG_CACHE, "NODES")
        m.node_group = _cache_tree()
    elif key == "VIBRATE":
        _vibrate(ob)
    elif key == "MOTION_CAMERA":
        _motion_camera(ob)
    elif key == "ALIGN_PATH":
        _align(ob)
    elif key == "DISPLAY":
        _display(ob)
    elif key == "TODO" and not len(t.todo):
        t.todo.add().text = "Something to do"
    elif key == "POSE_MORPH":
        with _object_mode(context, ob):
            ob.shape_key_add(name=BASE_POSE, from_mix=False)
            ob.shape_key_add(name="Pose 0", from_mix=False).value = 0.0
        ob.active_shape_key_index = 1
        _pose_mode(ob, True)
    return True


def remove(context, ob, key):
    t = x(ob)
    if key in FLAG:
        setattr(t, FLAG[key], False)
    if key == "DISPLAY":
        _display(ob)
    elif key == "COMPOSITING":
        _reset_compositing(ob)
        t.comp_buffer = False
    elif key == "MOTION_BLUR" and getattr(ob, "cycles", None) is not None:
        ob.cycles.use_motion_blur = ob.cycles.use_deform_motion = True
        ob.cycles.motion_steps = 1
    elif key == "STOP":
        ob.pop("b4d_stop_def", None)
        ob.pop("b4d_stop_gen", None)
        _resync()
    elif key == "UVW":
        for uv in list(ob.data.uv_layers):
            ob.data.uv_layers.remove(uv)
    elif key == "SDS_WEIGHT":
        for n, _d in CREASES:
            a = ob.data.attributes.get(n)
            if a is not None:
                ob.data.attributes.remove(a)
    elif base(key) in MODS:
        m = mod(ob, key)
        if base(key) == "BOOLEAN" and m is not None and m.object is not None and m.object.display_type == "WIRE" and m.object.hide_render:
            _hide_b(m, False)                            # Object B hidden by Hide Object B shows again
        if m is not None:
            ob.modifiers.remove(m)
        if key == "MG_CACHE":
            ob.pop("b4d_mg_baked", None)
    elif key == "VIBRATE":
        _vibrate(ob)
    elif key == "MOTION_CAMERA":
        _motion_camera(ob)
    elif key == "ALIGN_PATH":
        _align(ob)
    elif key == "TODO":
        t.todo.clear()
    elif key == "USER_DATA":
        for k in user_keys(ob):
            del ob[k]
        t.ud_names = ""
    elif key == "POSE_MORPH" and poses(ob):
        with _object_mode(context, ob):
            ob.shape_key_clear()
        ob.show_only_shape_key = False
    _redraw()


PAGES = {"DISPLAY": _page_display, "COMPOSITING": _page_compositing, "MOTION_BLUR": _page_motion_blur, "UVW": _page_uvw,
         "SDS_WEIGHT": _page_sds, "STOP": _page_stop, "BOOLEAN": _page_boolean, "VIBRATE": _page_vibrate,
         "ALIGN_PATH": _page_align, "MOTION_CAMERA": _page_motion_camera, "ANNOTATION": _page_annotation, "TODO": _page_todo,
         "USER_DATA": _page_user_data, "DELTA_MUSH": _page_delta_mush, "POINT_CACHE": _page_point_cache, "MG_CACHE": _page_mg_cache,
         "POSE_MORPH": _page_pose_morph}


def drop(context, objs, event):
    """An object let go over a Boolean tag's page becomes its Object B."""
    from . import roles
    s = context.window_manager.b4d_am_subject
    if not s.startswith("OTAG:"):
        return False
    name, _sep, key = s[5:].rpartition(":")
    if base(key) != "BOOLEAN":
        return False
    over = next((a for a in context.window.screen.areas if roles.role(a) == "ATTRIBUTES"
                 and a.x <= event.mouse_x < a.x + a.width and a.y <= event.mouse_y < a.y + a.height), None)
    ob = bpy.data.objects.get(name)
    m = mod(ob, key) if ob is not None else None
    if over is None or m is None:
        return False
    for o in objs:
        if o != ob and o.type == "MESH":
            m.object = o
            _hide_b(m, bool(x(ob).get("bool_hide", True)))
            over.tag_redraw()
            return True
    return False


# --- a tag for each further modifier of a kind: keys made and dropped as the modifiers come and go ---------------------
FURTHER = "Further"                  # not one of om_menu.MENUS: these tags come from the object's modifiers, never a menu
_further = set()


def _page_of(key):
    return lambda col, ob: PAGES[base(key)](col, ob, key)


@bpy.app.handlers.persistent
def sync_further(scene=None, _depsgraph=None):
    """Registers a tag key for each further Boolean, Corrective Smooth and Mesh Cache modifier in the scene."""
    scene = scene if isinstance(scene, bpy.types.Scene) else bpy.context.scene
    if scene is None:
        return
    used = set()
    for ob in scene.objects:
        if ob.type != "MESH" or len(ob.modifiers) < 2:
            continue
        for _m, key in further(ob):
            used.add(key)
            if key not in _further:
                sp = SPECS[base(key)]
                om_menu.TAGS[key] = (FURTHER,) + tuple(sp[1:])
                om_menu.HOOKS[key] = (has, add, remove)
                tag_pages.EXTRA_PAGES[key] = _page_of(key)
                _further.add(key)
    shown = getattr(bpy.context.window_manager, "b4d_am_subject", "")
    for key in list(_further - used):
        if not shown.endswith(":" + key):             # the page on show keeps its key until it moves on
            _drop_further(key)


def _drop_further(key):
    om_menu.TAGS.pop(key, None)
    om_menu.HOOKS.pop(key, None)
    tag_pages.EXTRA_PAGES.pop(key, None)
    _further.discard(key)


# === properties ======================================================================================================
def _upd(fn):
    def f(self, context):
        ob = self.id_data
        if isinstance(ob, bpy.types.Object):
            fn(ob)
    return f


def _play_get(name):
    def f(self):
        m = _shown_mod(self, {v: k for k, v in MODS.items()}[name])
        return m is not None and m.show_viewport
    return f


def _play_set(name):
    def f(self, on):
        m = _shown_mod(self, {v: k for k, v in MODS.items()}[name])
        if m is not None:
            m.show_viewport = m.show_render = on
    return f


class B4DTodoItem(bpy.types.PropertyGroup):
    text: bpy.props.StringProperty(name="Item", default="")
    done: bpy.props.BoolProperty(name="Done", default=False, description="Done")


P = bpy.props
_vib, _mcam, _disp, _path = _upd(_vibrate), _upd(_motion_camera), _upd(_display), _upd(_align)


def _shown(name):
    """A Y-up row over a Blender-axis amplitude: the file keeps Blender's axes, the page shows Blenda's (coords.swap)."""
    return (lambda self: coords.swap(getattr(self, name)),
            lambda self, v: setattr(self, name, coords.swap(v)))


AXES = ("TRACK_X", "TRACK_Y", "TRACK_Z", "TRACK_NEGATIVE_X", "TRACK_NEGATIVE_Y", "TRACK_NEGATIVE_Z")


def _path_axis_get(self):
    """The Align to Path axis is the Damped Track's own axis, so a change made in plain Blender shows here too."""
    con = self.id_data.constraints.get(AHEAD)
    if con is not None:
        return AXES.index(con.track_axis)
    return self.get("path_axis", 1)                      # Blender's Y: Blenda's Z, the way an object faces


def _path_axis_set(self, v):
    self["path_axis"] = v
    con = self.id_data.constraints.get(AHEAD)
    if con is not None:
        con.track_axis = AXES[v]


class B4DXTag(bpy.types.PropertyGroup):
    display_on: P.BoolProperty()
    disp_use_shading: P.BoolProperty(name="Use Shading Mode", default=False, update=_disp, description="Draw the object its own way, not as the viewport draws the rest")
    disp_shading: P.EnumProperty(name="Shading Mode", items=SHADING, default="GOURAUD", update=_disp)
    disp_use_style: P.BoolProperty(name="Use Style", default=False, update=_disp, description="Draw the object in a style of its own")
    disp_style: P.EnumProperty(name="Style", items=STYLE, default="WIREFRAME", update=_disp)

    comp_on: P.BoolProperty()
    comp_rays: P.BoolProperty(name="Seen by Rays", get=_rays_get, set=_rays_set,
                              description="Other objects see it in their reflections, refractions and light bounces")
    comp_buffer: P.BoolProperty(name="Object Buffer", get=_buffer_get, set=_buffer_set,
                                description="Give the object a number of its own, for a mask of it in compositing (Object Index pass in Blender)")
    comp_buffer_id: P.IntProperty(name="ID", min=1, max=32767, get=_buffer_id_get, set=_buffer_id_set)

    blur_on: P.BoolProperty()
    stop_on: P.BoolProperty()
    stop_def: P.BoolProperty(name="Deformers", get=_stop_get("b4d_stop_def"), set=_stop_set("b4d_stop_def"),
                             description="Deformers above leave this object, and what is under it, alone")
    stop_gen: P.BoolProperty(name="Generators", get=_stop_get("b4d_stop_gen"), set=_stop_set("b4d_stop_gen"),
                             description="Generators above (Subdivision Surface and the like) leave this object, and what is under it, alone")
    sds_weight: P.FloatProperty(name="Weight", default=100.0, min=0.0, max=100.0, subtype="PERCENTAGE",
                                description="How sharp the weighted edges and points stay under a Subdivision Surface")
    bool_hide: P.BoolProperty(name="Hide Object B", get=_hide_get, set=_hide_set,
                              description="Show the cutting object as a wire and leave it out of the render")
    bool_quality: P.BoolProperty(name="High Quality", get=_quality_get, set=_quality_set,
                                 description="Exact cuts, slower (Exact solver in Blender; off: Fast)")

    vib_on: P.BoolProperty()
    vib_pos: P.BoolProperty(name="Enable Position", default=False, update=_vib)
    vib_pos_amp: P.FloatVectorProperty(name="Amplitude", size=3, default=(0.1, 0.1, 0.1), min=0.0, subtype="TRANSLATION", unit="LENGTH", update=_vib)
    vib_pos_freq: P.FloatProperty(name="Frequency", default=1.0, min=0.01, soft_max=30.0, update=_vib, description="Swings per second")
    vib_scl: P.BoolProperty(name="Enable Scale", default=False, update=_vib)
    vib_scl_uniform: P.BoolProperty(name="Uniform Amplitude", default=False, update=_vib)
    vib_scl_amp: P.FloatVectorProperty(name="Amplitude", size=3, default=(0.1, 0.1, 0.1), min=0.0, update=_vib)
    vib_scl_freq: P.FloatProperty(name="Frequency", default=1.0, min=0.01, soft_max=30.0, update=_vib, description="Swings per second")
    vib_rot: P.BoolProperty(name="Enable Rotation", default=False, update=_vib)
    vib_rot_amp: P.FloatVectorProperty(name="Amplitude", size=3, default=(math.radians(10.0),) * 3, min=0.0, subtype="EULER", update=_vib)
    vib_pos_amp_y: P.FloatVectorProperty(name="Amplitude", size=3, min=0.0, subtype="XYZ", unit="LENGTH", get=_shown("vib_pos_amp")[0], set=_shown("vib_pos_amp")[1],
                                         description="How far the object shakes along each axis")
    vib_scl_amp_y: P.FloatVectorProperty(name="Amplitude", size=3, min=0.0, subtype="XYZ", get=_shown("vib_scl_amp")[0], set=_shown("vib_scl_amp")[1],
                                         description="How much the object's size shakes along each axis")
    vib_rot_amp_y: P.FloatVectorProperty(name="Amplitude", size=3, min=0.0, subtype="EULER", get=_shown("vib_rot_amp")[0], set=_shown("vib_rot_amp")[1],
                                         description="How far the object shakes around each axis")
    vib_rot_freq: P.FloatProperty(name="Frequency", default=1.0, min=0.01, soft_max=30.0, update=_vib, description="Swings per second")
    seed: P.IntProperty(name="Seed", default=12345, min=0, update=lambda s, c: (_vibrate(s.id_data), _motion_camera(s.id_data)) and None,
                        description="Another number gives another, equally random, motion")

    mcam_on: P.BoolProperty()
    mcam_strength: P.FloatProperty(name="Strength", default=100.0, min=0.0, soft_max=200.0, subtype="PERCENTAGE", update=_mcam)
    mcam_freq: P.FloatProperty(name="Frequency", default=1.5, min=0.01, soft_max=20.0, update=_mcam, description="How quickly the camera wanders, swings per second")
    mcam_pos_amp: P.FloatVectorProperty(name="Position Amplitude", size=3, default=(0.01, 0.01, 0.005), min=0.0, subtype="TRANSLATION", unit="LENGTH", update=_mcam)
    mcam_rot_amp: P.FloatVectorProperty(name="Rotation Amplitude", size=3, default=(math.radians(0.6), math.radians(0.3), math.radians(0.6)), min=0.0, subtype="EULER", update=_mcam)

    mcam_pos_amp_y: P.FloatVectorProperty(name="Position", size=3, min=0.0, subtype="XYZ", unit="LENGTH", get=_shown("mcam_pos_amp")[0], set=_shown("mcam_pos_amp")[1],
                                          description="How far the camera wanders along each axis")
    mcam_rot_amp_y: P.FloatVectorProperty(name="Rotation", size=3, min=0.0, subtype="EULER", get=_shown("mcam_rot_amp")[0], set=_shown("mcam_rot_amp")[1],
                                          description="How far the camera turns around each axis")

    path_on: P.BoolProperty()
    path_ahead: P.IntProperty(name="Look Ahead", default=1, min=1, soft_max=50, subtype="TIME", update=_path,
                              description="How many frames ahead along its motion the object looks")
    path_axis: P.EnumProperty(name="Axis", get=_path_axis_get, set=_path_axis_set, items=[   # Y-up labels (coords.swap)
        ("TRACK_X", "X", "", 0), ("TRACK_Z", "Y", "", 2), ("TRACK_Y", "Z", "", 1),
        ("TRACK_NEGATIVE_X", "-X", "", 3), ("TRACK_NEGATIVE_Z", "-Y", "", 5), ("TRACK_NEGATIVE_Y", "-Z", "", 4)],
                              description="Which of the object's axes points along the way it moves")
    path_helper: P.PointerProperty(type=bpy.types.Object)

    note_on: P.BoolProperty()
    note_text: P.StringProperty(name="Text", default="Note", update=lambda s, c: _redraw())
    note_color: P.FloatVectorProperty(name="Color", size=3, subtype="COLOR", min=0.0, max=1.0, default=(1.0, 0.85, 0.3), update=lambda s, c: _redraw())
    note_show: P.EnumProperty(name="Show", default="ALWAYS", update=lambda s, c: _redraw(), items=[
        ("ALWAYS", "Always", "The note is always shown in the viewport"), ("SELECTED", "When Selected", "Only while the object is selected")])

    pc_play: P.BoolProperty(name="Play", get=_play_get(POINT_CACHE), set=_play_set(POINT_CACHE),
                            description="Play the recording back; off, the object moves as it would without it")
    mg_play: P.BoolProperty(name="Play", get=_play_get(MG_CACHE), set=_play_set(MG_CACHE),
                            description="Play the baked frames back; off, the Cloner works its result out live")

    pm_mode: P.EnumProperty(name="Mode", get=_pose_mode_get, set=_pose_mode_set, items=[
        ("EDIT", "Edit", "Pick a pose and change its points"),
        ("ANIMATE", "Animate", "Mix the poses with a slider each, to key over time")])

    todo_on: P.BoolProperty()
    todo: P.CollectionProperty(type=B4DTodoItem)
    ud_on: P.BoolProperty()
    ud_names: P.StringProperty()


classes = (B4DTodoItem, B4DXTag, BLENDA4D_OT_xtag_blur_on, BLENDA4D_OT_xtag_uv, BLENDA4D_OT_xtag_crease, BLENDA4D_OT_xtag_todo,
           BLENDA4D_OT_xtag_user_data, BLENDA4D_OT_xtag_mush_bind, BLENDA4D_OT_xtag_point_cache, BLENDA4D_OT_xtag_mg_cache, BLENDA4D_OT_xtag_pose)


def register():
    from . import managers
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Object.b4d_xtag = bpy.props.PointerProperty(type=B4DXTag)
    for key, sp in SPECS.items():
        om_menu.TAGS[key] = sp
        om_menu.HOOKS[key] = (has, add, remove)
        tag_pages.EXTRA_PAGES[key] = PAGES[key]
    if drop not in managers.OM_DROP:
        managers.OM_DROP.insert(0, drop)
    for hs in (bpy.app.handlers.depsgraph_update_post, bpy.app.handlers.load_post):
        if sync_further not in hs:
            hs.append(sync_further)
    if _draw[0] is None and not bpy.app.background:
        _draw[0] = bpy.types.SpaceView3D.draw_handler_add(_draw_notes, (), "WINDOW", "POST_PIXEL")


def unregister():
    from . import managers
    if _draw[0] is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_draw[0], "WINDOW")
        _draw[0] = None
    if drop in managers.OM_DROP:
        managers.OM_DROP.remove(drop)
    for hs in (bpy.app.handlers.depsgraph_update_post, bpy.app.handlers.load_post):
        if sync_further in hs:
            hs.remove(sync_further)
    for key in list(_further):
        _drop_further(key)
    for key in SPECS:
        om_menu.TAGS.pop(key, None)
        om_menu.HOOKS.pop(key, None)
        tag_pages.EXTRA_PAGES.pop(key, None)
    if hasattr(bpy.types.Object, "b4d_xtag"):
        del bpy.types.Object.b4d_xtag
    for c in reversed(classes):
        bpy.utils.unregister_class(c)