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
The nodes are in volumes_nodes.py. Every setting is an input on the Shaper's or the Skin's modifier (a child's in a panel
named after it), so plain Blender shows and changes them too; the properties here only read and write those inputs.
sync() builds the nodes again only when the objects or their order change."""
import bpy

from . import icon_map as _icon_map, kinds, style as _style
from . import volumes_nodes as vn

SHAPER, SKIN, FILTER, FOLDER = vn.SHAPER, vn.SKIN, vn.FILTER, vn.FOLDER
KINDS = (SHAPER, SKIN, FILTER, FOLDER)
MOD = "Blenda Volume"
LABELS = {SHAPER: "Volume Shaper", SKIN: "Volume Skin", FILTER: "Volume Filter", FOLDER: "Volume Folder"}
ICONS = {SHAPER: "VOLUME_DATA", SKIN: "MOD_REMESH", FILTER: "MOD_SMOOTH", FOLDER: "FILE_FOLDER"}
TIPS = {SHAPER: "Melts the objects under it into one volume: each one adds to, cuts from or intersects what is above "
                "it, with rounded or chamfered blends (selected objects go under it)",
        SKIN: "Turns the Volume Shaper under it into polygons that render (selected objects go under a new Volume Shaper in it)",
        FILTER: "Smooths, grows or shrinks everything above it in its Volume Shaper (made under the selected Volume Shaper)",
        FOLDER: "Joins the objects in it to each other first, then joins the result to the volume above it by its own "
                "Mode; a filter in it acts on its objects only"}


def kind(ob):
    k = ob.get("b4d_type") if ob is not None else None
    return k if k in KINDS else None


def enabled(ob):
    return bool(ob.get("_b4d_enabled", True))


def tree_of(parent):
    """[(object, input kind, tree in it for a folder else None)] under a Shaper or a folder, top to bottom (an On
    switch is an input of its own: the object stays)."""
    from .generators import kids_of
    out = []
    for o in kids_of(parent):
        if not enabled(o):
            continue
        k = vn.input_kind(o)
        if k is not None:
            out.append((o, k, tree_of(o) if k == "folder" else None))
    return out


def layers_of(shaper):
    """[(object, input kind)] under the Shaper and in its folders, depth first."""
    return vn._flat(tree_of(shaper))


def _picked_get(self):
    sh = shaper_above(self)
    return sh is not None and sh.b4d_vs_pick == self.name


def _picked_set(self, value):
    sh = shaper_above(self)
    if sh is not None and value:
        sh.b4d_vs_pick = self.name


def shaper_above(ob):
    """The Volume Shaper an object is in, through any folders; None outside one."""
    p = ob.parent if ob is not None else None
    while p is not None and kind(p) == FOLDER:
        p = p.parent
    return p if kind(p) == SHAPER else None


def skin_of(shaper):
    p = shaper.parent
    return p if kind(p) == SKIN and enabled(p) else None


def shaper_of(skin):
    from .generators import kids_of
    return next((o for o in kids_of(skin) if kind(o) == SHAPER and enabled(o)), None)


# --- settings: read and written on the modifiers' inputs ------------------------------------------------------------

# property: (where, input name, cm per unit). where: "own" (the object's own modifier) or "shaper" (its Shaper's modifier,
# in the panel named after it). Distances are metres on the modifier and cm here; enums are the menus' labels.
SOCKETS = {
    "b4d_vs_type": ("own", "Volume Type", None), "b4d_vs_voxel": ("own", "Voxel Size", 100.0),
    "b4d_vs_falloff": ("own", "Falloff", 100.0),
    "b4d_vc_on": ("shaper", "On", None), "b4d_vc_mode": ("shaper", "Mode", None), "b4d_vc_shape": ("shaper", "Blend", None),
    "b4d_vc_radius": ("shaper", "Blend Radius", 100.0), "b4d_vc_point_radius": ("shaper", "Radius", 100.0),
    "b4d_vc_use_psize": ("shaper", "Use Particle Size", None), "b4d_vc_psize_scale": ("shaper", "Size", None),
    "b4d_vf_on": ("shaper", "On", None), "b4d_vf_type": ("shaper", "Filter", None),
    "b4d_vf_operator": ("shaper", "Operator", None), "b4d_vf_width": ("shaper", "Voxel Distance", None),
    "b4d_vf_iterations": ("shaper", "Iterations", None), "b4d_vf_reshape": ("shaper", "Mode", None),
    "b4d_vf_offset": ("shaper", "Offset", 100.0), "b4d_vf_strength": ("shaper", "Strength", None),
    "b4d_vm_threshold": ("own", "Voxel Range Threshold", None), "b4d_vm_absolute": ("own", "Use Absolute Value", None),
    "b4d_vm_surface": ("own", "Surface Distance", 100.0), "b4d_vm_adaptive": ("own", "Adaptive", None),
    "b4d_vm_sharp": ("own", "Sharp Edges", None), "b4d_vm_sharpness": ("own", "Edge Detection", None),
    "b4d_vm_polys": ("own", "Polygons", None), "b4d_vm_materials": ("own", "Materials", None)}


def _slot(ob, prop):
    """(holder of the value, its scale) of a setting on a modifier input, or (None, scale)."""
    where, name, scale = SOCKETS[prop]
    if prop == "b4d_vm_surface":
        sh = shaper_of(ob)
        if sh is not None and sh.b4d_vs_type == "FOG":
            name, scale = "Surface Density", None
    holder = ob if where == "own" else shaper_above(ob)
    mod = holder.modifiers.get(MOD) if holder is not None else None
    tree = mod.node_group if mod is not None else None
    if tree is None:
        return None, scale
    panel = None
    if where == "shaper":
        panel = next((k[len(vn.PANEL_KEY):] for k in tree.keys() if k.startswith(vn.PANEL_KEY) and tree[k] == ob), None)
        if panel is None:
            return None, scale
    for it in tree.interface.items_tree:
        if it.item_type == "SOCKET" and it.in_out == "INPUT" and it.name == name:
            if (it.parent.name or None) == panel:
                return getattr(mod.properties.inputs, it.identifier, None), scale
    return None, scale


def _proxy(prop, default, items=None):
    def get(self):
        slot, scale = _slot(self, prop)
        if slot is None:
            return default
        v = slot.value
        if items:
            names = [i[1] for i in items]
            return names.index(v) if v in names else 0
        return v * scale if scale else v

    def set(self, value):
        slot, scale = _slot(self, prop)
        if slot is None:
            return
        slot.value = items[value][1] if items else (value / scale if scale else value)
        slot.id_data.update_tag()                           # (a value set from Python does not tag its object)
    return dict(get=get, set=set)


def _enum(prop, name, items, desc=""):
    return bpy.props.EnumProperty(name=name, items=[(i[0], i[1], i[2], i[3], n) if len(i) > 3 else (i[0], i[1], i[2], n)
                                                    for n, i in enumerate(items)], description=desc,
                                  **_proxy(prop, 0, items))


PROPS = tuple(SOCKETS) + ("b4d_vs_pick", "b4d_vs_show_inputs", "b4d_vc_color", "b4d_vc_picked")


def _props():
    O, P = bpy.types.Object, bpy.props
    # Shaper
    O.b4d_vs_type = _enum("b4d_vs_type", "Volume Type", [
        ("SDF", "SDF", "Each voxel holds how far it is from the surface (Signed Distance Field): for solid shapes, "
                       "joined, cut and blended"),
        ("FOG", "Fog", "Each voxel holds a density from 0 outside to 1 inside: for smoke, clouds and glows")])
    O.b4d_vs_voxel = P.FloatProperty(name="Voxel Size", min=0.05, soft_min=0.5, soft_max=50.0, **_proxy("b4d_vs_voxel", 5.0),
                                     description="The size of each voxel in cm: smaller is finer and slower. Past 400 "
                                                 "voxels along the longest side the voxels grow, so nothing can hang")
    O.b4d_vs_falloff = P.FloatProperty(name="Falloff", min=0.0, soft_max=200.0, **_proxy("b4d_vs_falloff", 10.0),
                                       description="Fog: how far in from the surface (cm) the density rises from 0 to 1")
    O.b4d_vs_show_inputs = P.BoolProperty(
        name="Show Input Objects", default=False, update=lambda self, context: sync(context.scene),
        description="Draw the objects the volume is made of as wires. Off: they are hidden, and one shows as a wire "
                    "only while it is selected")
    O.b4d_vs_pick = P.StringProperty(name="Picked", description="The object whose volume settings show below the list")
    # each object under a Shaper
    O.b4d_vc_on = P.BoolProperty(name="On", description="This object takes part in its Volume Shaper", **_proxy("b4d_vc_on", True))
    O.b4d_vc_mode = _enum("b4d_vc_mode", "Mode", [
        ("ADD", "Add", "Joins the object to the volume above it (Union)", "SELECT_EXTEND"),
        ("SUBTRACT", "Subtract", "Cuts the object out of the volume above it", "SELECT_SUBTRACT"),
        ("INTERSECT", "Intersect", "Keeps only where the object and the volume above it overlap", "SELECT_INTERSECT")])
    O.b4d_vc_shape = _enum("b4d_vc_shape", "Blend", [
        ("ROUND", "Round", "Where the object meets the volume above, it is rounded over the Blend Radius"),
        ("CHAMFER", "Chamfer", "Where the object meets the volume above, it is cut at 45 degrees over the Blend Radius")])
    O.b4d_vc_color = P.FloatVectorProperty(name="Color", subtype="COLOR", size=3, get=lambda self: vn.color_of(self),
                                           description="The object's colour in the Skin: its material's Base Color, or its "
                                                       "Display Color without a material")
    O.b4d_vc_picked = P.BoolProperty(name="Picked", get=_picked_get, set=_picked_set,
                                     description="Show this object's volume settings below the list")
    O.b4d_vc_radius = P.FloatProperty(name="Blend Radius", min=0.0, soft_max=200.0, precision=1, **_proxy("b4d_vc_radius", 0.0),
                                      description="How far (cm) the blend reaches where this object meets the volume above it: 0 is a hard edge")
    O.b4d_vc_point_radius = P.FloatProperty(name="Radius", min=0.0, soft_max=200.0, **_proxy("b4d_vc_point_radius", 10.0),
                                            description="Splines and particles: the radius (cm) of the tube or the ball each one becomes")
    O.b4d_vc_use_psize = P.BoolProperty(name="Use Particle Size", **_proxy("b4d_vc_use_psize", False),
                                        description="Particles: each ball takes its particle's own radius instead of Radius")
    O.b4d_vc_psize_scale = P.FloatProperty(name="Size", min=0.0, soft_max=1000.0, subtype="PERCENTAGE",
                                           **_proxy("b4d_vc_psize_scale", 100.0),
                                           description="Particles: the balls' size against each particle's own radius")
    # Volume Filter
    O.b4d_vf_on = P.BoolProperty(name="On", description="The filter acts", **_proxy("b4d_vf_on", True))
    O.b4d_vf_type = _enum("b4d_vf_type", "Filter", [
        ("SMOOTH", "Smooth", "Softens the volume above: rounds edges and melts small details"),
        ("RESHAPE", "Reshape", "Grows or shrinks the volume above, or closes gaps and opens thin joins")])
    O.b4d_vf_operator = _enum("b4d_vf_operator", "Operator", [
        ("MEAN", "Mean", "Each voxel takes the average of its neighbours (Mean in Blender)"),
        ("MEDIAN", "Median", "Each voxel takes the middle value of its neighbours: keeps edges better (Median in Blender)")])
    O.b4d_vf_width = P.IntProperty(name="Voxel Distance", min=1, soft_max=8, **_proxy("b4d_vf_width", 1),
                                   description="How many voxels away the neighbours reach: farther is softer and slower")
    O.b4d_vf_iterations = P.IntProperty(name="Iterations", min=1, soft_max=20, **_proxy("b4d_vf_iterations", 1),
                                        description="How many times the smoothing runs")
    O.b4d_vf_reshape = _enum("b4d_vf_reshape", "Mode", [
        ("DILATE", "Dilate", "Grows the surface outwards by Offset"),
        ("ERODE", "Erode", "Shrinks the surface inwards by Offset"),
        ("CLOSE", "Close", "Grows then shrinks by Offset: fills gaps and dents narrower than twice Offset"),
        ("OPEN", "Open", "Shrinks then grows by Offset: removes joins and bumps thinner than twice Offset")])
    O.b4d_vf_offset = P.FloatProperty(name="Offset", min=0.0, soft_max=100.0, description="How far (cm)", **_proxy("b4d_vf_offset", 5.0))
    O.b4d_vf_strength = P.FloatProperty(name="Strength", min=0.0, max=100.0, subtype="PERCENTAGE",
                                        description="How much of the filter's change is used", **_proxy("b4d_vf_strength", 100.0))
    # Skin
    O.b4d_vm_threshold = P.FloatProperty(name="Voxel Range Threshold", min=0.0, max=100.0, subtype="PERCENTAGE",
                                         **_proxy("b4d_vm_threshold", 50.0),
                                         description="Where the surface is made: SDF 0 % is the innermost voxels, 50 % the "
                                                     "surface, 100 % the outermost; Fog: the density the surface sits at")
    O.b4d_vm_absolute = P.BoolProperty(name="Use Absolute Value", **_proxy("b4d_vm_absolute", False),
                                       description="Place the surface at Surface Threshold instead of the percentage")
    O.b4d_vm_surface = P.FloatProperty(name="Surface Threshold", soft_min=-50.0, soft_max=50.0, **_proxy("b4d_vm_surface", 0.0),
                                       description="SDF: the distance (cm) from the surface where polygons are made, "
                                                   "negative inside. Fog: the density in percent")
    O.b4d_vm_adaptive = P.FloatProperty(name="Adaptive", min=0.0, max=100.0, subtype="PERCENTAGE", **_proxy("b4d_vm_adaptive", 0.0),
                                        description="Fewer polygons where the surface is flat: 0 keeps every one")
    O.b4d_vm_sharp = P.BoolProperty(name="Sharp Edges", **_proxy("b4d_vm_sharp", False),
                                    description="Keeps corners and edges crisp, which the plain mesher rounds off by up to a "
                                                "voxel. Slower: about 60 ms for a 2 m shape at 2 cm voxels")
    O.b4d_vm_polys = _enum("b4d_vm_polys", "Polygons", [
        ("QUADS", "Quads", "Four-sided polygons: clean rows that are easy to edit, subdivide and select in loops"),
        ("TRIS", "Triangles", "Every polygon split into triangles (Triangulate): for exports, games and other apps that want them")],
        "Which polygons the surface is made of")
    O.b4d_vm_materials = _enum("b4d_vm_materials", "Materials", [
        ("BLEND", "Blend Colors", "One material for the whole surface, its colour blended softly from each object's over "
                                  "the Blend Radius. The Skin's own material if it has one: give its Base Color the Color attribute"),
        ("EACH", "Each Object's", "Each object keeps its own material where it wins; the colours still blend in the Color "
                                  "attribute")],
        "How the objects' colours and materials reach the surface")
    O.b4d_vm_sharpness = P.FloatProperty(name="Edge Detection", min=0.0, max=100.0, subtype="PERCENTAGE",
                                         **_proxy("b4d_vm_sharpness", 95.0),
                                         description="Sharp Edges: higher finds weaker edges, lower smooths noise")


# --- keeping the nodes in step --------------------------------------------------------------------------------------

def _signature(ob):
    """What the nodes are built from: which objects, in which order, and what kind. Settings are modifier inputs."""
    if kind(ob) == SHAPER:
        sk = skin_of(ob)
        sig = [f"skin:{sk.name if sk else ''}:{bool(sk and sk.b4d_vm_sharp)}", f"join:{vn.JOIN_VERSION}",
               "materials:" + ",".join(m.name if m else "" for m in vn.materials(tree_of(ob), None))]
        for o, ik in layers_of(ob):
            extra = f"{o.get('b4d_type')}:{vn.axis_of(o)}" if ik == "formula" else ""
            if ik == "filter":                              # its fields: each gets inputs of its own
                extra = ",".join(f"{f.get('b4d_type')}={f.name}" for _r, f in vn.fields_in(o))
            sig.append(f"{ik}:{o.name}:{o.parent.name}:{extra}")
        return sig
    sh = shaper_of(ob)
    mats = vn.materials(tree_of(sh), ob) if sh is not None else []
    own = ob.active_material
    return [f"shaper:{sh.name if sh else ''}", "materials:" + ",".join(m.name if m else "" for m in mats),
            f"own:{own.name if own else ''}"]


def _values(mod):
    """{(object of the panel or None, input name): value} of a modifier's inputs, to carry over a rebuild."""
    tree = mod.node_group if mod is not None else None
    if tree is None:
        return {}
    owners = {k[len(vn.PANEL_KEY):]: tree[k] for k in tree.keys() if k.startswith(vn.PANEL_KEY)}
    out = {}
    for it in tree.interface.items_tree:
        if it.item_type == "SOCKET" and it.in_out == "INPUT" and it.socket_type != "NodeSocketGeometry":
            slot = getattr(mod.properties.inputs, it.identifier, None)
            if slot is not None:
                v = slot.value
                if not isinstance(v, (str, bool, int, float)):      # a colour: a copy, not a view of the old input
                    v = tuple(v)
                out[(owners.get(it.parent.name) if it.parent.name else None, it.name)] = v
    return out


def _default(tree, it):
    """An input's own default; a menu's is its first choice (the menu's items live on the Menu Switch it feeds)."""
    if it.socket_type != "NodeSocketMenu":
        return it.default_value
    for link in tree.links:
        if link.from_node.bl_idname == "NodeGroupInput" and link.from_socket.identifier == it.identifier:
            items = getattr(link.to_node, "enum_items", None)
            if items:
                return items[0].name
    return None


def _restore(mod, values):
    """Values from before a rebuild back on their inputs; a new input (a new child's) gets its default, which Blender
    does not set on a modifier whose node group gains it."""
    tree = mod.node_group
    owners = {k[len(vn.PANEL_KEY):]: tree[k] for k in tree.keys() if k.startswith(vn.PANEL_KEY)}
    for it in tree.interface.items_tree:
        if it.item_type != "SOCKET" or it.in_out != "INPUT" or it.socket_type == "NodeSocketGeometry":
            continue
        slot = getattr(mod.properties.inputs, it.identifier, None)
        if slot is None:
            continue
        key = (owners.get(it.parent.name) if it.parent.name else None, it.name)
        for v in ((values[key], _default(tree, it)) if key in values else (_default(tree, it),)):
            try:
                slot.value = v
                break
            except (TypeError, AttributeError, ValueError):
                pass


def _legacy(tree):
    """A tree from before the settings were modifier inputs (b1c2f9d): Geometry and Phong inputs only."""
    return tree is not None and not any(
        it.item_type == "SOCKET" and it.in_out == "INPUT" and it.name in ("Voxel Size", "Polygons")
        for it in tree.interface.items_tree)


def _migrate(ob):
    """Settings saved before b1c2f9d sit in the objects' own stored properties (menus as their place in the list):
    put them on the new inputs, once."""
    objs = [ob] + ([o for o, _k in layers_of(ob)] if kind(ob) == SHAPER else [])
    for o in objs:
        stored = o.bl_system_properties_get()
        if not stored:
            continue
        for prop in SOCKETS:
            if prop in stored and (prop[:6] in ("b4d_vs", "b4d_vm") if o is ob else prop[:6] in ("b4d_vc", "b4d_vf")):
                rna = bpy.types.Object.bl_rna.properties[prop]
                v = stored[prop]
                try:
                    setattr(o, prop, rna.enum_items[int(v)].identifier if rna.type == "ENUM" else v)
                except (TypeError, ValueError, IndexError, AttributeError):
                    pass


def rebuild(ob):
    mod = ob.modifiers.get(MOD)
    if mod is None:
        mod = ob.modifiers.new(MOD, "NODES")
    old = mod.node_group if mod.node_group is not None and mod.node_group.get("b4d_owner") == ob.name else None
    legacy = _legacy(old)
    values = _values(mod) if old is not None else {}
    if kind(ob) == SHAPER:
        mod.node_group = vn.build_shaper(ob, tree_of(ob), skin_of(ob))
    else:
        sh = shaper_of(ob)
        mod.node_group = vn.build_skin(ob, sh, tree_of(sh) if sh is not None else ())
    _restore(mod, values)
    if legacy:
        _migrate(ob)
    ob["b4d_vol_sig"] = _signature(ob)
    ob.update_tag()


def _consume(ob, display, hide=False):
    """An input (or a Shaper in a Skin): out of renders, a wire or bounds when shown. Camera visibility off as well:
    the Rendered viewport ignores Display As and drew a shown input solid, and the Shaper's grids as a haze (Dec 5).
    Shown because it was just clicked while hidden: selected now, which Blender refused while it was hidden."""
    if "b4d_vol_consumed" not in ob:
        ob["b4d_vol_consumed"] = {"display": ob.display_type, "render": int(ob.hide_render), "hidden": int(ob.hide_get()),
                                  "camera": int(ob.visible_camera)}
    if ob.display_type != display:
        ob.display_type = display
    if not ob.hide_render:
        ob.hide_render = True
    if ob.visible_camera:
        ob.visible_camera = False
    if ob.hide_get() != hide:
        ob.hide_set(hide)
        vl = getattr(bpy.context, "view_layer", None)
        if not hide and vl is not None and vl.objects.active == ob and not ob.select_get():
            try:
                ob.select_set(True)
            except RuntimeError:
                pass


def _release(ob):
    was = ob.get("b4d_vol_consumed")
    if was is None:
        return
    try:
        display, render = str(was.get("display", "TEXTURED")), bool(was.get("render", 0))
    except (TypeError, AttributeError):
        display, render = "TEXTURED", False
    hidden = bool(was.get("hidden", 0)) if hasattr(was, "get") else False
    camera = bool(was.get("camera", 1)) if hasattr(was, "get") else True
    del ob["b4d_vol_consumed"]
    if ob.hide_get() != hidden:
        ob.hide_set(hidden)
    try:
        ob.display_type = display
    except TypeError:
        ob.display_type = "TEXTURED"
    ob.hide_render = render
    ob.visible_camera = camera


_busy = [False]


def _sync_fields(sh):
    """A filter's fields keep their settings on the field objects: copy them to the Shaper's inputs when they change
    (the inputs drive the result, with or without Blenda)."""
    mod = sh.modifiers.get(MOD)
    tree = mod.node_group if mod is not None else None
    if tree is None:
        return
    want = {}
    for o, ik in layers_of(sh):
        if ik not in ("filter", "folder"):              # an object: its colour (material base colour or Display Color)
            want[o.name, "Color"] = vn.color_of(o) + (1.0,)
            continue
        if ik != "filter":
            continue
        for row, f in vn.fields_in(o):
            for path in vn.FIELD_SHOWN.get(f.get("b4d_type"), ()):
                want[o.name, f"{f.name}: {vn.FIELD_INPUTS[path][0]}"] = vn.field_input_value(f, path)
            for label, attr in vn.FIELD_ENTRY.items():
                want[o.name, f"{f.name}: {label}"] = getattr(row, attr)
    if not want:
        return
    changed = False
    for it in tree.interface.items_tree:
        if it.item_type != "SOCKET" or it.in_out != "INPUT" or not it.parent.name:
            continue
        v = want.get((it.parent.name, it.name))
        slot = getattr(mod.properties.inputs, it.identifier, None) if v is not None else None
        if slot is None:
            continue
        if isinstance(v, tuple):
            same = all(abs(a - c) < 1e-6 for a, c in zip(slot.value, v))
        else:
            same = (abs(slot.value - v) <= 1e-6) if isinstance(v, float) else (slot.value == v)
        if not same:
            slot.value = v
            changed = True
    if changed:
        sh.update_tag()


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
            if k == SHAPER:
                _sync_fields(ob)
            if k == SHAPER and enabled(ob):
                show = ob.b4d_vs_show_inputs
                vl = getattr(bpy.context, "view_layer", None)
                act = vl.objects.active if vl else None     # a hidden object can't stay selected, but it can be active
                for o, ik in layers_of(ob):
                    if ik not in ("filter", "folder"):  # what it is made of: out of renders, a wire when shown or selected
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
        try:
            geo = shaper.evaluated_get(dg).evaluated_geometry()
        except TypeError:                                   # just rebuilt in this update: the next update brings it
            continue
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
    if k in (FILTER, FOLDER):
        ob = bpy.data.objects.new(LABELS[k], None)
        ob.empty_display_type = "PLAIN_AXES"
        ob.empty_display_size = 0.0001                      # a filter or a folder has no place: it draws nothing
    else:
        ob = bpy.data.objects.new(LABELS[k], bpy.data.meshes.new(LABELS[k]))
    ob["b4d_type"] = k
    context.collection.objects.link(ob)
    tidy_name(ob)
    return ob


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

DOES = {"ADD": "Adds", "SUBTRACT": "Cuts", "INTERSECT": "Overlap"}   # the list's plain words for Mode
_NEXT = {"ADD": "SUBTRACT", "SUBTRACT": "INTERSECT", "INTERSECT": "ADD"}


def _mode_icon(mode):
    """icon_value of the Mode's coloured picture (gold Adds, red Cuts, blue Overlap), or 0."""
    from . import icons
    p = icons._load().get("vol_mode_" + mode.lower())
    return p.icon_id if p is not None else 0


class BLENDA4D_OT_vol_mode_next(bpy.types.Operator):
    """Mode: Adds (joins the object), Cuts (Subtract) or Overlap (Intersect: keeps only the overlap). Click for the next one"""
    bl_idname = "blenda4d.vol_mode_next"
    bl_label = "Mode"
    bl_options = {"UNDO", "INTERNAL"}
    name: bpy.props.StringProperty()
    mode: bpy.props.StringProperty()        # the Mode to set; empty: the next one

    @classmethod
    def description(cls, context, properties):
        return MODE_TIPS.get(properties.mode, "Set the Mode")

    def execute(self, context):
        o = bpy.data.objects.get(self.name)
        if o is None:
            return {"CANCELLED"}
        o.b4d_vc_mode = self.mode if self.mode in DOES else _NEXT.get(o.b4d_vc_mode, "ADD")
        return {"FINISHED"}


MODE_TIPS = {"ADD": "Adds: joins the object to the shape (Mode Add)",
             "SUBTRACT": "Cuts: carves the object out of the shape (Mode Subtract)",
             "INTERSECT": "Overlap: keeps only where the object and the shape overlap (Mode Intersect)"}


_MENU_FOR = [""]       # the object the Mode menu is open for: kept here, since a menu redraws without the row's context


class BLENDA4D_OT_vol_mode_menu(bpy.types.Operator):
    """What this object does to the shape: click to pick Adds, Cuts or Overlap"""
    bl_idname = "blenda4d.vol_mode_menu"
    bl_label = "Does"
    bl_options = {"INTERNAL"}
    name: bpy.props.StringProperty()

    @classmethod
    def description(cls, context, properties):
        o = bpy.data.objects.get(properties.name)
        return MODE_TIPS.get(o.b4d_vc_mode if o else "", "") + ". Click to pick Adds, Cuts or Overlap"

    def invoke(self, context, event):
        _MENU_FOR[0] = self.name
        bpy.ops.wm.call_menu(name="BLENDA4D_MT_vol_mode")
        return {"FINISHED"}

    def execute(self, context):
        return self.invoke(context, None)


class BLENDA4D_MT_vol_mode(bpy.types.Menu):
    """Mode: what the object does to the shape"""
    bl_idname = "BLENDA4D_MT_vol_mode"
    bl_label = "Does"

    def draw(self, context):
        o = bpy.data.objects.get(_MENU_FOR[0])
        if o is None:
            return
        for m in ("ADD", "SUBTRACT", "INTERSECT"):
            iv = _mode_icon(m)
            op = self.layout.operator("blenda4d.vol_mode_next", text=DOES[m],
                                      **({"icon_value": iv} if iv else {"icon": "DOT"}))
            op.name, op.mode = o.name, m


class BLENDA4D_OT_vol_pick(bpy.types.Operator):
    """Show this object's volume settings below the list"""
    bl_idname = "blenda4d.vol_pick"

    @classmethod
    def description(cls, context, properties):
        return f"{properties.name}: show its volume settings below the list"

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
        ob.name = "Smooth" if self.type == "SMOOTH" else "Reshape"
        picked = bpy.data.objects.get(shaper.b4d_vs_pick)       # a picked folder gets it: it acts on the folder only
        into = picked if kind(picked) == FOLDER and shaper_above(picked) == shaper else shaper
        managers.place([ob], into, scene=context.scene)
        shaper.b4d_vs_pick = ob.name
        sync(context.scene)
        ob.b4d_vf_type = self.type                          # its settings are on the Shaper's modifier now
        return {"FINISHED"}


class BLENDA4D_OT_vol_folder(bpy.types.Operator):
    """Add a folder at the bottom of this Volume Shaper, with the picked object in it: the objects in a folder are
    joined to each other first, then the folder joins the volume above it by its own Mode"""
    bl_idname = "blenda4d.vol_folder"
    bl_label = "Add Folder"
    bl_options = {"REGISTER", "UNDO"}
    owner: bpy.props.StringProperty()

    def execute(self, context):
        shaper = bpy.data.objects.get(self.owner)
        if shaper is None:
            return {"CANCELLED"}
        from . import managers
        picked = bpy.data.objects.get(shaper.b4d_vs_pick)
        ob = _new(context, FOLDER)
        ob.name = "Folder"
        if picked is not None and shaper_above(picked) == shaper:
            managers.place([ob], picked.parent, before=picked, scene=context.scene)
            mw = picked.matrix_world.copy()
            managers.place([picked], ob, scene=context.scene)
            picked.matrix_world = mw
        else:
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


NAME_U = 4.2        # the Objects list: the name column, in UI units (fixed, so a wide panel widens only the slider)
PILL_W = 2.0        # the Does column, in UI units: one icon (and the header word), no wider
SHORT = 6           # names longer than this show abbreviated in the list (Cylinder -> Cylndr); 6 fits the name column; the tooltip has the full name


def short_name(name):
    """A long name cut down for the list: vowels after the first letter dropped, at most SHORT letters."""
    if len(name) <= SHORT:
        return name
    s = name[0] + "".join(ch for ch in name[1:] if ch.lower() not in "aeiou ")
    return s[:SHORT]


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

    if kids:                                    # the columns, named once above the rows, small and muted
        hd = lst.row(align=True)
        hd.active = False
        for _i in range(2):                     # the eye and colour dot cells, the same width as in the rows
            cell = hd.row(align=True)
            cell.ui_units_x = 1.0
            cell.label(text="")
        hs = hd.row(align=True)
        hn = hs.row(align=True)
        hn.ui_units_x = NAME_U
        hn.alignment = "LEFT"
        hn.label(text="   Object")                # sits over the names, which start inside their buttons
        hr = hs.row(align=True)
        hp = hr.row(align=True)
        hp.ui_units_x = PILL_W
        hp.alignment = "LEFT"                   # sized like the pills below it
        hp.label(text="Does")
        if not fog:
            hr.label(text="Melts in by")

    from . import style
    plain = style.chosen() == "MODERN"

    def rows(parent, depth):
        for o in kids_of(parent):
            ik = vn.input_kind(o)
            lst.separator(type="LINE")                  # plain rows with thin lines between
            r = lst.row(align=True)
            if kind(o) == FILTER:
                eye = r.row(align=True)
                eye.ui_units_x = 1.0
                eye.prop(o, "b4d_vf_on", text="", emboss=False, icon="HIDE_OFF" if o.b4d_vf_on else "HIDE_ON")
                dot = r.row(align=True)
                dot.ui_units_x = 1.0
                dot.label(text="", icon=ICONS[FILTER])  # in the colour dot's place: the columns line up
                sp = r
                nm = sp.row(align=True)
                nm.ui_units_x = NAME_U
                nm = nm.row(align=True)                 # inside the fixed column: name and indent flush left
                nm.alignment = "LEFT"
                for _d in range(depth):
                    nm.label(text="", icon="BLANK1")
                nm.prop(o, "b4d_vc_picked", text=short_name(o.name), toggle=True, emboss=plain or ob.b4d_vs_pick == o.name)
                sp.label(text="Smooth" if o.b4d_vf_type == "SMOOTH" else o.bl_rna.properties["b4d_vf_reshape"].enum_items[o.b4d_vf_reshape].name)
                continue
            eye = r.row(align=True)
            eye.ui_units_x = 1.0
            eye.prop(o, "b4d_vc_on", text="", emboss=False, icon="HIDE_OFF" if o.b4d_vc_on else "HIDE_ON")
            dot = r.row(align=True)
            dot.ui_units_x = 1.0
            if ik == "folder":
                dot.label(text="", icon=ICONS[FOLDER])
            else:                                       # its colour, as the Skin shows it
                dot.prop(o, "b4d_vc_color", text="")
            sp = r
            nm = sp.row(align=True)
            nm.ui_units_x = NAME_U
            nm = nm.row(align=True)                 # inside the fixed column: name and indent flush left
            nm.alignment = "LEFT"                       # names read from the left edge, like the Object Manager
            for _d in range(depth):                     # inside a folder: the name indented under it, the columns stay
                nm.label(text="", icon="BLANK1")
            # the name in full-brightness text (grey means off), a pill only on the picked one; a click picks it.
            # Modern's toggles have no fill until pressed, so they draw as plain bright names; Classic's toggles are
            # boxed, so there only the picked name is embossed
            nm.prop(o, "b4d_vc_picked", text=short_name(o.name), toggle=True, emboss=plain or ob.b4d_vs_pick == o.name)
            rest = sp.row(align=True)
            mode = o.b4d_vc_mode
            pill = rest.row(align=True)                 # the current Mode only, in its own colour; a click moves on
            pill.ui_units_x = PILL_W                    # narrow and fixed: the slider gets the rest
            pill.alignment = "LEFT"
            iv = _mode_icon(mode)                       # the row's own Mode only, as its icon; the word is in the tooltip
            pill.operator("blenda4d.vol_mode_menu", text="", emboss=False,  # a click opens the three to pick from
                          **({"icon_value": iv} if iv else {"icon": "DOT"})).name = o.name
            if not fog:
                rr = rest.row(align=True)
                rr.prop(o, "b4d_vc_radius", text="", slider=True)
                rr.label(text="cm")
            if ik == "folder":
                rows(o, depth + 1)

    rows(ob, 0)
    row = col.row(align=True)
    for t, label in (("SMOOTH", "Smooth"), ("RESHAPE", "Reshape")):
        op = row.operator("blenda4d.vol_filter", text=f"Add {label} Filter", icon="ADD")
        op.owner, op.type = ob.name, t
    col.operator("blenda4d.vol_folder", text="Add Folder", icon="NEWFOLDER").owner = ob.name
    picked = bpy.data.objects.get(ob.b4d_vs_pick)
    if picked is None or shaper_above(picked) != ob:
        return
    col.separator()
    col.label(text=picked.name)
    c = col.column()
    if kind(picked) == FILTER:
        page_filter(c, picked)
        return
    ik = vn.input_kind(picked)
    if ik == "folder":
        c.prop(picked, "b4d_vc_mode")
        if not fog:
            c.prop(picked, "b4d_vc_shape")
            c.prop(picked, "b4d_vc_radius")
        c.label(text="Its objects join each other first; a filter in it acts on them only", icon="INFO")
        return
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
    if shaper_above(ob) is None:
        col.label(text="Put the filter under a Volume Shaper: it acts on what is above it", icon="INFO")


def page_filter_fields(col, ob):
    """The filter's Fields list: where it works (the strongest field wins). Drag fields here from the Object Manager."""
    from . import icons, moclone_fx as fx
    box = col.column(align=True)
    box.use_property_split = False
    lst = ob.b4d_field_list
    if not len(lst):
        box.label(text="Drag fields here from the Object Manager: the filter then works only where they reach", icon="INFO")
    for i, it in enumerate(lst):
        line = box.row(align=True)
        split = line.split(factor=0.62, align=True)
        left, row = split.row(align=True), split.row(align=True)
        left.alignment = "LEFT"
        if it.obj is None:
            left.label(text="(gone)", icon="ERROR")
        else:
            left.prop(it, "on", text="")
            k = it.obj.get("b4d_type")
            op = left.operator("blenda4d.fx_select", text=it.obj.name, emboss=False,
                               **_style.pic_kw(_icon_map.KIND.get(k), **icons.kw(fx.ICONS.get(k, "DOT"), "fields")))
            op.name = it.obj.name
            row.prop(it, "opacity", text="")
        for icon, step in (("TRIA_UP", -1), ("TRIA_DOWN", 1)):
            m = row.operator("blenda4d.fx_move", text="", icon=icon, emboss=False)
            m.owner, m.which, m.index, m.step = ob.name, "field", i, step
        r = row.operator("blenda4d.fx_remove", text="", icon="X", emboss=False)
        r.owner, r.which, r.index = ob.name, "field", i
    col.separator()
    col.menu("BLENDA4D_MT_vol_field_add", text="Add Field", icon="ADD")


class BLENDA4D_OT_vol_field(bpy.types.Operator):
    """Make a field that limits where this filter works"""
    bl_idname = "blenda4d.vol_field"
    bl_label = "Add Field"
    bl_options = {"REGISTER", "UNDO"}
    owner: bpy.props.StringProperty()
    kind: bpy.props.StringProperty()

    def execute(self, context):
        from . import moclone_fx_ui
        flt = bpy.data.objects.get(self.owner)
        if flt is None or kind(flt) != FILTER:
            return {"CANCELLED"}
        f = moclone_fx_ui.create(context, self.kind)
        moclone_fx_ui.add_field(flt, f)
        sync(context.scene)
        return {"FINISHED"}


class BLENDA4D_MT_vol_field_add(bpy.types.Menu):
    bl_label = "Add Field"
    bl_idname = "BLENDA4D_MT_vol_field_add"

    def draw(self, context):
        from . import moclone_fx as fx
        ob = context.view_layer.objects.active
        for k, (label, _tip) in fx.FIELDS.items():
            op = self.layout.operator("blenda4d.vol_field", text=label, icon=fx.ICONS[k])
            op.owner, op.kind = (ob.name if ob else ""), k


def _om_drop(context, objs, event):
    """Fields let go over a Volume Filter's Fields page join its list."""
    from . import moclone_fx as fx, moclone_fx_ui, roles
    ob = context.view_layer.objects.active
    if kind(ob) != FILTER or getattr(context.window_manager, "b4d_am_tab", "") != "FIELDS":
        return False
    over = next((a for a in context.window.screen.areas if roles.role(a) == "ATTRIBUTES"
                 and a.x <= event.mouse_x < a.x + a.width and a.y <= event.mouse_y < a.y + a.height), None)
    fields = [o for o in objs if fx.is_field(o)]
    if over is None or not fields:
        return False
    for f in fields:
        moclone_fx_ui.add_field(ob, f)
    sync(context.scene)
    over.tag_redraw()
    return True


def page_folder(col, ob):
    c = col.column()
    sh = shaper_above(ob)
    if sh is None:
        col.label(text="Put the folder under a Volume Shaper", icon="INFO")
        return
    c.prop(ob, "b4d_vc_on")
    c.prop(ob, "b4d_vc_mode")
    if sh.b4d_vs_type != "FOG":
        c.prop(ob, "b4d_vc_shape")
        c.prop(ob, "b4d_vc_radius")
    col.label(text="Its objects join each other first; a filter in it acts on them only", icon="INFO")


def page_skin(col, ob):
    c = col.column()
    sh = shaper_of(ob)
    if sh is None:
        col.label(text="Put a Volume Shaper under the Volume Skin", icon="INFO")
    c.prop(ob, "b4d_vm_polys")
    c.prop(ob, "b4d_vm_materials")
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
    for c in (BLENDA4D_OT_vol_mode_next, BLENDA4D_OT_vol_mode_menu, BLENDA4D_MT_vol_mode, BLENDA4D_OT_vol_pick, BLENDA4D_OT_vol_filter, BLENDA4D_OT_vol_folder, BLENDA4D_OT_vol_field,
              BLENDA4D_MT_vol_field_add):
        bpy.utils.register_class(c)
    from . import managers
    if _om_drop not in managers.OM_DROP:
        managers.OM_DROP.insert(0, _om_drop)
    _props()
    from . import bars, menus
    if "volume" in bars.GROUPS:
        bars.GROUPS["volume"][:] = []
    if "Volume" in menus.MAIN:
        menus.MAIN["Volume"][:] = []                         # the placeholders before this module existed
    pages = {SHAPER: ([("OBJECT", "Object")], {"OBJECT": page_shaper}),
             SKIN: ([("OBJECT", "Object")], {"OBJECT": page_skin}),
             FILTER: ([("FILTER", "Filter"), ("FIELDS", "Fields")], {"FILTER": page_filter, "FIELDS": page_filter_fields}),
             FOLDER: ([("FOLDER", "Folder")], {"FOLDER": page_folder})}
    for k in KINDS:
        tabs, pg = pages[k]
        kinds.add(k, LABELS[k], ICONS[k], create=(lambda k: lambda context: create(context, k))(k) if k != FOLDER else None,
                  tabs=tabs, pages=pg, titles={t: (n if t == "FIELDS" else LABELS[k]) for t, n in tabs}, describe=TIPS[k],
                  own_tabs_only=(k in (FILTER, FOLDER)))
        if k == FOLDER:                                     # made from the Shaper's page, not from the menus
            continue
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
    from . import managers
    if _om_drop in managers.OM_DROP:
        managers.OM_DROP.remove(_om_drop)
    for c in (BLENDA4D_MT_vol_field_add, BLENDA4D_OT_vol_field, BLENDA4D_OT_vol_folder, BLENDA4D_OT_vol_filter,
              BLENDA4D_OT_vol_pick, BLENDA4D_OT_vol_mode_next, BLENDA4D_OT_vol_mode_menu, BLENDA4D_MT_vol_mode):
        if getattr(c, "is_registered", False):
            bpy.utils.unregister_class(c)
