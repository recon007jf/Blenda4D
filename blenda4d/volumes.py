# SPDX-License-Identifier: GPL-3.0-or-later
"""Volumes: the Volume Shaper, the Volume Skin and Volume Filters (Volume menu and create column).

How it works, as motion designers expect it:
- Put objects under a Volume Shaper and it melts them into one volume. Each object, top to bottom in the Object
  Manager, is joined to what is above it by its Mode: Add, Subtract or Intersect, with a Blend Radius that rounds (or
  chamfers) where they meet. Polygon objects, generators, Cloners, splines and Particle Groups all work.
- Voxel Size sets how fine the volume is. SDF keeps a surface; Fog keeps a density that renders as smoke.
- On its own an SDF Shaper shows its surface in the viewport only. Put it under a Volume Skin to get polygons that
  render: Adaptive thins them out, Voxel Range Threshold moves the surface in or out, Sharp Edges keeps corners crisp.
- A Volume Filter under the Shaper changes everything above it: Smooth, or Reshape (Dilate, Erode, Close, Open).
The nodes are in volumes_nodes.py; sync() builds them again only when the objects, their order or a mode changes."""
import bpy

from . import kinds
from . import volumes_nodes as vn

SHAPER, SKIN, FILTER = vn.SHAPER, vn.SKIN, vn.FILTER
KINDS = (SHAPER, SKIN, FILTER)
MOD = "Blenda Volume"
LABELS = {SHAPER: "Volume Shaper", SKIN: "Volume Skin", FILTER: "Volume Filter"}
ICONS = {SHAPER: "VOLUME_DATA", SKIN: "MOD_REMESH", FILTER: "MOD_SMOOTH"}
TIPS = {SHAPER: "Melts the objects under it into one volume: each one adds to, cuts from or intersects what is above "
                "it, with rounded or chamfered blends (selected objects go under it)",
        SKIN: "Turns the Volume Shaper under it into polygons that render (selected objects go under a new Volume Shaper in it)",
        FILTER: "Smooths, grows or shrinks everything above it in its Volume Shaper (made under the selected Volume Shaper)"}


def kind(ob):
    k = ob.get("b4d_type") if ob is not None else None
    return k if k in KINDS else None


def enabled(ob):
    return bool(ob.get("_b4d_enabled", True))


def layers_of(shaper):
    """[(object, input kind)] under the Shaper, top to bottom; switched-off ones left out."""
    from .generators import kids_of
    out = []
    for o in kids_of(shaper):
        if not enabled(o) or not o.b4d_vc_on and kind(o) != FILTER:
            continue
        if kind(o) == FILTER and not o.b4d_vf_on:
            continue
        k = vn.input_kind(o)
        if k is not None:
            out.append((o, k))
    return out


def skin_of(shaper):
    p = shaper.parent
    return p if kind(p) == SKIN and enabled(p) else None


def shaper_of(skin):
    from .generators import kids_of
    return next((o for o in kids_of(skin) if kind(o) == SHAPER and enabled(o)), None)


# --- settings ------------------------------------------------------------------------------------------------------

def _live(self, context):
    """A changed value reaches the nodes through its driver."""
    for o in context.scene.objects:
        if kind(o) in (SHAPER, SKIN):
            o.update_tag()


def _rebuild(self, context):
    sync(context.scene)


PROPS = ("b4d_vs_type", "b4d_vs_voxel", "b4d_vs_falloff", "b4d_vs_pick", "b4d_vs_show_inputs",
         "b4d_vc_on", "b4d_vc_mode", "b4d_vc_shape", "b4d_vc_radius", "b4d_vc_point_radius", "b4d_vc_use_psize", "b4d_vc_psize_scale",
         "b4d_vf_on", "b4d_vf_type", "b4d_vf_operator", "b4d_vf_width", "b4d_vf_iterations", "b4d_vf_reshape", "b4d_vf_offset",
         "b4d_vf_strength",
         "b4d_vm_threshold", "b4d_vm_absolute", "b4d_vm_surface", "b4d_vm_adaptive", "b4d_vm_sharp", "b4d_vm_sharpness", "b4d_vm_polys")


def _props():
    O, P = bpy.types.Object, bpy.props
    live, rb = dict(update=_live), dict(update=_rebuild)
    # Shaper
    O.b4d_vs_type = P.EnumProperty(name="Volume Type", items=[
        ("SDF", "SDF", "Each voxel holds how far it is from the surface (Signed Distance Field): for solid shapes, "
                       "joined, cut and blended"),
        ("FOG", "Fog", "Each voxel holds a density from 0 outside to 1 inside: for smoke, clouds and glows")], default="SDF",
        update=lambda self, context: _with_fog(self, context))
    O.b4d_vs_voxel = P.FloatProperty(name="Voxel Size", default=5.0, min=0.05, soft_min=0.5, soft_max=50.0, **live,
                                     description="The size of each voxel in cm: smaller is finer and slower. Past 400 "
                                                 "voxels along the longest side the voxels grow, so nothing can hang")
    O.b4d_vs_falloff = P.FloatProperty(name="Falloff", default=10.0, min=0.0, soft_max=200.0, **live,
                                       description="Fog: how far in from the surface (cm) the density rises from 0 to 1")
    O.b4d_vs_show_inputs = P.BoolProperty(
        name="Show Input Objects", default=False, update=lambda self, context: sync(context.scene),
        description="Draw the objects the volume is made of as wires. Off: they are hidden, and one shows as a wire "
                    "only while it is selected")
    O.b4d_vs_pick = P.StringProperty(name="Picked", description="The object whose volume settings show below the list")
    # each object under a Shaper
    O.b4d_vc_on = P.BoolProperty(name="On", default=True, description="This object takes part in its Volume Shaper", **rb)
    O.b4d_vc_mode = P.EnumProperty(name="Mode", items=[
        ("ADD", "Add", "Joins the object to the volume above it (Union)"),
        ("SUBTRACT", "Subtract", "Cuts the object out of the volume above it"),
        ("INTERSECT", "Intersect", "Keeps only where the object and the volume above it overlap")], default="ADD", **rb)
    O.b4d_vc_shape = P.EnumProperty(name="Blend", items=[
        ("ROUND", "Round", "Where the object meets the volume above, it is rounded over the Blend Radius"),
        ("CHAMFER", "Chamfer", "Where the object meets the volume above, it is cut at 45 degrees over the Blend Radius")],
        default="ROUND", **rb)
    O.b4d_vc_radius = P.FloatProperty(name="Blend Radius", default=0.0, min=0.0, soft_max=200.0, **live,
                                      description="How far (cm) the blend reaches where this object meets the volume above it: 0 is a hard edge")
    O.b4d_vc_point_radius = P.FloatProperty(name="Radius", default=10.0, min=0.0, soft_max=200.0, **live,
                                            description="Splines and particles: the radius (cm) of the tube or the ball each one becomes")
    O.b4d_vc_use_psize = P.BoolProperty(name="Use Particle Size", default=False, **rb,
                                        description="Particles: each ball takes its particle's own radius instead of Radius")
    O.b4d_vc_psize_scale = P.FloatProperty(name="Size", default=100.0, min=0.0, soft_max=1000.0, subtype="PERCENTAGE", **live,
                                           description="Particles: the balls' size against each particle's own radius")
    # Volume Filter
    O.b4d_vf_on = P.BoolProperty(name="On", default=True, **rb, description="The filter acts")
    O.b4d_vf_type = P.EnumProperty(name="Filter", items=[
        ("SMOOTH", "Smooth", "Softens the volume above: rounds edges and melts small details"),
        ("RESHAPE", "Reshape", "Grows or shrinks the volume above, or closes gaps and opens thin joins")], default="SMOOTH", **rb)
    O.b4d_vf_operator = P.EnumProperty(name="Operator", items=[
        ("MEAN", "Mean", "Each voxel takes the average of its neighbours (Mean in Blender)"),
        ("MEDIAN", "Median", "Each voxel takes the middle value of its neighbours: keeps edges better (Median in Blender)")],
        default="MEAN", **rb)
    O.b4d_vf_width = P.IntProperty(name="Voxel Distance", default=1, min=1, soft_max=8, **live,
                                   description="How many voxels away the neighbours reach: farther is softer and slower")
    O.b4d_vf_iterations = P.IntProperty(name="Iterations", default=1, min=1, soft_max=20, **live,
                                        description="How many times the smoothing runs")
    O.b4d_vf_reshape = P.EnumProperty(name="Mode", items=[
        ("DILATE", "Dilate", "Grows the surface outwards by Offset"),
        ("ERODE", "Erode", "Shrinks the surface inwards by Offset"),
        ("CLOSE", "Close", "Grows then shrinks by Offset: fills gaps and dents narrower than twice Offset"),
        ("OPEN", "Open", "Shrinks then grows by Offset: removes joins and bumps thinner than twice Offset")], default="DILATE", **rb)
    O.b4d_vf_offset = P.FloatProperty(name="Offset", default=5.0, min=0.0, soft_max=100.0, **live, description="How far (cm)")
    O.b4d_vf_strength = P.FloatProperty(name="Strength", default=100.0, min=0.0, max=100.0, subtype="PERCENTAGE", **live,
                                        description="How much of the filter's change is used")
    # Skin
    O.b4d_vm_threshold = P.FloatProperty(name="Voxel Range Threshold", default=50.0, min=0.0, max=100.0, subtype="PERCENTAGE", **live,
                                         description="Where the surface is made: SDF 0 % is the innermost voxels, 50 % the "
                                                     "surface, 100 % the outermost; Fog: the density the surface sits at")
    O.b4d_vm_absolute = P.BoolProperty(name="Use Absolute Value", default=False, **rb,
                                       description="Place the surface at Surface Threshold instead of the percentage")
    O.b4d_vm_surface = P.FloatProperty(name="Surface Threshold", default=0.0, soft_min=-50.0, soft_max=50.0, **live,
                                       description="SDF: the distance (cm) from the surface where polygons are made, "
                                                   "negative inside. Fog: the density in percent")
    O.b4d_vm_adaptive = P.FloatProperty(name="Adaptive", default=0.0, min=0.0, max=100.0, subtype="PERCENTAGE", **live,
                                        description="Fewer polygons where the surface is flat: 0 keeps every one")
    O.b4d_vm_sharp = P.BoolProperty(name="Sharp Edges", default=False, **rb,
                                    description="Keeps corners and edges crisp, which the plain mesher rounds off by up to a "
                                                "voxel. Slower: about 60 ms for a 2 m shape at 2 cm voxels")
    O.b4d_vm_polys = P.EnumProperty(name="Polygons", items=[
        ("QUADS", "Quads", "Four-sided polygons: clean rows that are easy to edit, subdivide and select in loops"),
        ("TRIS", "Triangles", "Every polygon split into triangles (Triangulate): for exports, games and other apps that want them")],
        default="QUADS", **rb, description="Which polygons the surface is made of")
    O.b4d_vm_sharpness = P.FloatProperty(name="Edge Detection", default=95.0, min=0.0, max=100.0, subtype="PERCENTAGE", **rb,
                                         description="Sharp Edges: higher finds weaker edges, lower smooths noise")


# --- keeping the nodes in step --------------------------------------------------------------------------------------

def _signature(ob):
    k = kind(ob)
    if k == SHAPER:
        sk = skin_of(ob)
        sig = [f"type:{ob.b4d_vs_type}", f"skin:{sk.name if sk else ''}:{bool(sk and sk.b4d_vm_sharp)}"]
        for o, ik in layers_of(ob):
            if ik == "filter":
                sig.append(f"filter:{o.name}:{o.b4d_vf_type}:{o.b4d_vf_operator}:{o.b4d_vf_reshape}")
            else:
                extra = f"{o.get('b4d_type')}:{vn.axis_of(o)}:{o.b4d_vc_use_psize}" if ik in ("formula", "points") else ""
                sig.append(f"{ik}:{o.name}:{o.b4d_vc_mode}:{o.b4d_vc_shape}:{extra}")
        return sig
    sh = shaper_of(ob)
    return [f"shaper:{sh.name if sh else ''}:{sh.b4d_vs_type if sh else ''}", f"abs:{ob.b4d_vm_absolute}", f"sharp:{ob.b4d_vm_sharp}", f"polys:{ob.b4d_vm_polys}"]


def rebuild(ob):
    mod = ob.modifiers.get(MOD)
    if mod is None:
        mod = ob.modifiers.new(MOD, "NODES")
    if kind(ob) == SHAPER:
        mod.node_group = vn.build_shaper(ob, layers_of(ob), skin_of(ob))
    else:
        mod.node_group = vn.build_skin(ob, shaper_of(ob))
    ob["b4d_vol_sig"] = _signature(ob)
    ob.update_tag()


def _consume(ob, display, hide=False):
    if "b4d_vol_consumed" not in ob:
        ob["b4d_vol_consumed"] = {"display": ob.display_type, "render": int(ob.hide_render), "hidden": int(ob.hide_get())}
    if ob.display_type != display:
        ob.display_type = display
    if not ob.hide_render:
        ob.hide_render = True
    if ob.hide_get() != hide:
        ob.hide_set(hide)


def _release(ob):
    was = ob.get("b4d_vol_consumed")
    if was is None:
        return
    try:
        display, render = str(was.get("display", "TEXTURED")), bool(was.get("render", 0))
    except (TypeError, AttributeError):
        display, render = "TEXTURED", False
    hidden = bool(was.get("hidden", 0)) if hasattr(was, "get") else False
    del ob["b4d_vol_consumed"]
    if ob.hide_get() != hidden:
        ob.hide_set(hidden)
    try:
        ob.display_type = display
    except TypeError:
        ob.display_type = "TEXTURED"
    ob.hide_render = render


_busy = [False]


def sync(scene):
    if _busy[0] or scene is None:
        return
    _busy[0] = True
    try:
        keep = {}
        for ob in scene.objects:
            k = kind(ob)
            if k not in (SHAPER, SKIN):
                continue
            mod = ob.modifiers.get(MOD)
            if (mod is None or mod.node_group is None or mod.node_group.get("b4d_owner") != ob.name
                    or list(ob.get("b4d_vol_sig", [])) != _signature(ob)):
                rebuild(ob)
            if k == SHAPER and enabled(ob):
                show = ob.b4d_vs_show_inputs
                vl = getattr(bpy.context, "view_layer", None)
                act = vl.objects.active if vl else None     # a hidden object can't stay selected, but it can be active
                for o, ik in layers_of(ob):
                    if ik != "filter":                  # what it is made of: out of renders, a wire when shown or selected
                        keep[o.name] = ("WIRE", not (show or o == act or o.select_get()))
                if skin_of(ob) is not None:
                    keep[ob.name] = ("BOUNDS", not (show or ob == act or ob.select_get()))   # in a Skin: the Skin shows it
        for ob in scene.objects:
            if ob.name in keep:
                _consume(ob, *keep[ob.name])
            elif "b4d_vol_consumed" in ob:
                _release(ob)
    finally:
        _busy[0] = False


# --- Sharp Edges: the Skin's mesh made here from the Shaper's band of voxels --------------------------------------

_last = {}


def sharpen(scene, depsgraph=None, force=False):
    from . import volumes_sharp as vs
    dg = depsgraph or bpy.context.evaluated_depsgraph_get()
    for skin in [o for o in scene.objects if kind(o) == SKIN and o.b4d_vm_sharp and enabled(o)]:
        shaper = shaper_of(skin)
        if shaper is None or shaper.b4d_vs_type != "SDF":
            continue
        geo = shaper.evaluated_get(dg).evaluated_geometry()
        band = vs.read_band(geo.pointcloud)
        if band is None:
            if len(skin.data.vertices):
                skin.data.clear_geometry()
            continue
        pos, d, g, ijk, h = band
        stamp = (len(d), float(d.sum()), float(pos.sum()), round(skin.b4d_vm_sharpness, 3))
        if not force and _last.get(skin.name) == stamp:
            continue
        _last[skin.name] = stamp
        verts, quads = vs.mesh_from_band(pos, d, g, ijk, h, sharpness=max(1e-4, (100.0 - skin.b4d_vm_sharpness) / 100.0))
        vs.write_mesh(skin.data, verts, quads)


@bpy.app.handlers.persistent
def _on_update(scene, depsgraph=None):
    sync(scene)
    if any(kind(o) == SKIN and o.b4d_vm_sharp for o in scene.objects):
        sharpen(scene, depsgraph)


@bpy.app.handlers.persistent
def _on_frame(scene, depsgraph=None):
    if any(kind(o) == SKIN and o.b4d_vm_sharp for o in scene.objects):
        sharpen(scene, depsgraph)


# --- creating ------------------------------------------------------------------------------------------------------

def _new(context, k):
    from .primitives import tidy_name
    if k == FILTER:
        ob = bpy.data.objects.new(LABELS[k], None)
        ob.empty_display_type = "PLAIN_AXES"
        ob.empty_display_size = 0.0001                      # a filter has no place: it draws nothing
    else:
        ob = bpy.data.objects.new(LABELS[k], bpy.data.meshes.new(LABELS[k]))
    ob["b4d_type"] = k
    context.collection.objects.link(ob)
    tidy_name(ob)
    return ob


def _fog_material(ob):
    """Fog renders as smoke: a volume material on the Shaper, made once."""
    name = "Volume Fog"
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        nt = mat.node_tree
        for n in list(nt.nodes):
            if n.type != "OUTPUT_MATERIAL":
                nt.nodes.remove(n)
        out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
        pv = nt.nodes.new("ShaderNodeVolumePrincipled")
        nt.links.new(pv.outputs[0], out.inputs["Volume"])
    if not ob.material_slots or ob.material_slots[0].material is None:
        ob.data.materials.clear()
        ob.data.materials.append(mat)


def _with_fog(self, context):
    if self.b4d_vs_type == "FOG" and self.type == "MESH":
        _fog_material(self)
    sync(context.scene)


def create(context, k):
    from . import generators as g
    from . import managers
    sel = g._selection(context)
    active = context.view_layer.objects.active
    if k == FILTER:
        ob = _new(context, k)
        target = active if active is not None and kind(active) == SHAPER and active.select_get() else None
        if target is None and active is not None and kind(active.parent) == SHAPER and active.select_get():
            target = active.parent
        if target is not None:
            managers.place([ob], target, scene=context.scene)
        sync(context.scene)
        return ob
    if k == SKIN:
        skin = _new(context, SKIN)
        shapers = [o for o in sel if kind(o) == SHAPER]
        if shapers:
            g.wrap(skin, shapers[:1])
        else:
            shaper = _new(context, SHAPER)
            if sel:
                g.wrap(shaper, sel)
            else:
                shaper.location = context.scene.cursor.location
            g.wrap(skin, [shaper])
        sync(context.scene)
        return skin
    ob = _new(context, SHAPER)
    if sel:
        g.wrap(ob, sel)
    else:
        ob.location = context.scene.cursor.location
    sync(context.scene)
    return ob


# --- Attribute Manager pages -------------------------------------------------------------------------------------

class BLENDA4D_OT_vol_pick(bpy.types.Operator):
    """Show this object's volume settings below the list"""
    bl_idname = "blenda4d.vol_pick"
    bl_label = "Pick"
    bl_options = {"INTERNAL"}
    owner: bpy.props.StringProperty()
    name: bpy.props.StringProperty()

    def execute(self, context):
        ob = bpy.data.objects.get(self.owner)
        if ob is not None:
            ob.b4d_vs_pick = self.name
        return {"FINISHED"}


class BLENDA4D_OT_vol_filter(bpy.types.Operator):
    """Add a Volume Filter at the bottom of this Volume Shaper: it acts on everything above it"""
    bl_idname = "blenda4d.vol_filter"
    bl_label = "Add Filter"
    bl_options = {"REGISTER", "UNDO"}
    owner: bpy.props.StringProperty()
    type: bpy.props.StringProperty(default="SMOOTH")

    def execute(self, context):
        shaper = bpy.data.objects.get(self.owner)
        if shaper is None:
            return {"CANCELLED"}
        from . import managers
        ob = _new(context, FILTER)
        ob.b4d_vf_type = self.type
        ob.name = "Smooth" if self.type == "SMOOTH" else "Reshape"
        managers.place([ob], shaper, scene=context.scene)
        shaper.b4d_vs_pick = ob.name
        sync(context.scene)
        return {"FINISHED"}


def _label_split(c, text):
    r = c.split(factor=0.4, align=True)
    lab = r.row()
    lab.alignment = "RIGHT"
    lab.label(text=text)
    return r


def page_shaper(col, ob):
    c = col.column()
    c.prop(ob, "b4d_vs_type")
    c.prop(ob, "b4d_vs_voxel")
    c.prop(ob, "b4d_vs_show_inputs")
    if ob.b4d_vs_type == "FOG":
        c.prop(ob, "b4d_vs_falloff")
    col.separator()
    from .generators import kids_of
    kids = kids_of(ob)
    col.label(text="Objects")
    if not kids:
        col.label(text="Put objects under the Volume Shaper", icon="INFO")
    fog = ob.b4d_vs_type == "FOG"
    lst = col.column(align=True)
    lst.use_property_split = False      # list rows use the full width, not the label column
    lst.use_property_decorate = False
    for o in kids:
        ik = vn.input_kind(o)
        r = lst.row(align=True)
        if kind(o) == FILTER:
            r.prop(o, "b4d_vf_on", text="")
            sp = r.split(factor=0.5, align=True)
            op = sp.operator("blenda4d.vol_pick", text=o.name, icon=ICONS[FILTER], emboss=ob.b4d_vs_pick == o.name)
            op.owner, op.name = ob.name, o.name
            sp.label(text="Smooth" if o.b4d_vf_type == "SMOOTH" else o.bl_rna.properties["b4d_vf_reshape"].enum_items[o.b4d_vf_reshape].name)
            continue
        r.prop(o, "b4d_vc_on", text="")
        sp = r.split(factor=0.45, align=True)    # the name gets half the row so it is readable
        op = sp.operator("blenda4d.vol_pick", text=o.name, icon="OBJECT_DATA" if ik else "ERROR", emboss=ob.b4d_vs_pick == o.name)
        op.owner, op.name = ob.name, o.name
        rest = sp.row(align=True)
        rest.prop(o, "b4d_vc_mode", text="")
        if not fog:
            rest.prop(o, "b4d_vc_radius", text="")
    row = col.row(align=True)
    for t, label in (("SMOOTH", "Smooth"), ("RESHAPE", "Reshape")):
        op = row.operator("blenda4d.vol_filter", text=f"Add {label} Filter", icon="ADD")
        op.owner, op.type = ob.name, t
    picked = bpy.data.objects.get(ob.b4d_vs_pick)
    if picked is None or picked.parent != ob:
        return
    col.separator()
    col.label(text=picked.name)
    c = col.column()
    if kind(picked) == FILTER:
        page_filter(c, picked)
        return
    ik = vn.input_kind(picked)
    c.prop(picked, "b4d_vc_mode")
    if not fog:
        c.prop(picked, "b4d_vc_shape")
        c.prop(picked, "b4d_vc_radius")
    if ik in ("spline", "points"):
        if ik == "points":
            c.prop(picked, "b4d_vc_use_psize")
        if ik == "points" and picked.b4d_vc_use_psize:
            c.prop(picked, "b4d_vc_psize_scale")
        else:
            c.prop(picked, "b4d_vc_point_radius")
    c.label(text={"formula": "Exact shape: its edges stay crisp", "mesh": "Turned into voxels from its polygons",
                  "spline": "A tube of Radius along the spline", "points": "A ball on every particle",
                  None: "This object can't be used in a volume"}[ik], icon="INFO")


def page_filter(col, ob):
    c = col.column()
    c.prop(ob, "b4d_vf_type")
    c.prop(ob, "b4d_vf_strength")
    if ob.b4d_vf_type == "SMOOTH":
        c.prop(ob, "b4d_vf_operator")
        c.prop(ob, "b4d_vf_width")
        c.prop(ob, "b4d_vf_iterations")
    else:
        c.prop(ob, "b4d_vf_reshape")
        c.prop(ob, "b4d_vf_offset")
    if kind(ob.parent) != SHAPER:
        col.label(text="Put the filter under a Volume Shaper: it acts on what is above it", icon="INFO")


def page_skin(col, ob):
    c = col.column()
    sh = shaper_of(ob)
    if sh is None:
        col.label(text="Put a Volume Shaper under the Volume Skin", icon="INFO")
    c.prop(ob, "b4d_vm_polys")
    c.prop(ob, "b4d_vm_absolute")
    if ob.b4d_vm_absolute:
        c.prop(ob, "b4d_vm_surface")
    else:
        c.prop(ob, "b4d_vm_threshold")
    sharp = ob.b4d_vm_sharp and (sh is None or sh.b4d_vs_type == "SDF")
    sub = c.column()
    sub.active = not sharp
    sub.prop(ob, "b4d_vm_adaptive")
    c.prop(ob, "b4d_vm_sharp")
    if ob.b4d_vm_sharp:
        c.prop(ob, "b4d_vm_sharpness")
        if sh is not None and sh.b4d_vs_type == "FOG":
            col.label(text="Sharp Edges works on SDF volumes only", icon="INFO")


# --- Make Editable (C) ---------------------------------------------------------------------------------------------

def make_editable(context, ob):
    """C on a Volume Skin: its surface becomes a plain polygon object in its place, and the Shaper with everything under
    it goes. C on a Volume Shaper that has no Skin: the same, meshed with a Skin's default settings. True when it did."""
    from . import collapse
    k = kind(ob)
    if k == SHAPER and skin_of(ob) is None:
        skin = _new(context, SKIN)                          # a Skin with default settings, only for this
        skin.parent, skin.matrix_parent_inverse = ob.parent, ob.matrix_parent_inverse.copy()
        mw = ob.matrix_world.copy()
        ob.parent = skin
        ob.matrix_parent_inverse.identity()
        skin.matrix_world = mw.copy()
        ob.matrix_world = mw
        name = ob.name
        sync(context.scene)
        context.view_layer.update()
        done = make_editable(context, skin)
        if done:
            skin.name = name
        return done
    if k != SKIN:
        return False
    sync(context.scene)
    dg = context.evaluated_depsgraph_get()
    dg.update()
    sharpen(context.scene, dg)
    dg = context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    if not len(me.polygons):
        bpy.data.meshes.remove(me)
        return False
    for key in [k_ for k_ in me.attributes.keys() if k_.startswith("b4d_")]:
        me.attributes.remove(me.attributes[key])
    tree = (ob.modifiers.get(MOD).node_group if ob.modifiers.get(MOD) else None)
    collapse._quiet()
    _busy[0] = True
    try:
        for c in list(ob.children):
            collapse._remove_tree(c)
        old = ob.data
        ob.data = me
        if ob.modifiers.get(MOD):
            ob.modifiers.remove(ob.modifiers[MOD])
        for key in ("b4d_type", "b4d_vol_sig", "b4d_vol_consumed", "b4d_vol_stamp"):
            if key in ob:
                del ob[key]
        if old is not None and old.users == 0:
            bpy.data.meshes.remove(old)
        if tree is not None and tree.users == 0:
            bpy.data.node_groups.remove(tree)
        _last.pop(ob.name, None)
    finally:
        _busy[0] = False
        collapse._loud()
    collapse._select(context, [ob])
    context.view_layer.objects.active = ob
    return True


def register():
    for c in (BLENDA4D_OT_vol_pick, BLENDA4D_OT_vol_filter):
        bpy.utils.register_class(c)
    _props()
    from . import bars, menus
    if "volume" in bars.GROUPS:
        bars.GROUPS["volume"][:] = []
    if "Volume" in menus.MAIN:
        menus.MAIN["Volume"][:] = []                         # the placeholders before this module existed
    pages = {SHAPER: ([("OBJECT", "Object")], {"OBJECT": page_shaper}),
             SKIN: ([("OBJECT", "Object")], {"OBJECT": page_skin}),
             FILTER: ([("FILTER", "Filter")], {"FILTER": page_filter})}
    for k in KINDS:
        tabs, pg = pages[k]
        kinds.add(k, LABELS[k], ICONS[k], create=(lambda k: lambda context: create(context, k))(k), tabs=tabs, pages=pg,
                  titles={t: LABELS[k] for t, _n in tabs}, describe=TIPS[k], own_tabs_only=(k == FILTER))
        kinds.menu_item("Volume", LABELS[k], k)
        kinds.create_button("volume", LABELS[k], k)
    if _on_update not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_update)
    if _on_frame not in bpy.app.handlers.frame_change_post:
        bpy.app.handlers.frame_change_post.append(_on_frame)


def unregister():
    if _on_update in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_on_update)
    if _on_frame in bpy.app.handlers.frame_change_post:
        bpy.app.handlers.frame_change_post.remove(_on_frame)
    for n in PROPS:
        if hasattr(bpy.types.Object, n):
            delattr(bpy.types.Object, n)
    for c in (BLENDA4D_OT_vol_filter, BLENDA4D_OT_vol_pick):
        if getattr(c, "is_registered", False):
            bpy.utils.unregister_class(c)
