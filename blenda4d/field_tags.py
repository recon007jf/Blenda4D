# SPDX-License-Identifier: GPL-3.0-or-later
"""Tags that fields can drive: Vertex Map, Vertex Color, Point / Edge / Polygon Selection and Normal (Other
Tags, with Transfer: Off or Fields), MoClone Weightmap and MoClone Selection (MoClone Tags, with Use Fields) and Field
Driver (Animation Tags, always fields).

Each tag is an entry in the object's b4d_ftags list with its own Fields list, read as a layer stack like an effector's
(moclone_field_layers.py: blend modes, Remap, Curve, Step and Time). On a mesh, one Geometry Nodes modifier at
the top of the stack ("Blenda Field Tags") writes what the tags give, so the modifiers after it and the materials can
use it:
  Vertex Map         a vertex group named after the tag (its weight per point), for cloth pinning, deformers, masks
  Vertex Color       a colour attribute named after the tag (the tag's colour times the field, the field as alpha)
  Point / Edge / Polygon Selection  a true/false attribute named after the tag, true where the field reaches Threshold
  Normal             custom normals bent away from the first field's centre as strongly as the field
On a Cloner, MoClone Weightmap sets each clone's weight (effectors work that much on it) and MoClone Selection marks the
clones the effectors and the clone bodies use. Field Driver sets one setting of its object from the fields' strength at
the object, between Minimum and Maximum."""
import bpy

from . import icon_map as _icon_map, style as _style

from . import gen_caps as gc
from . import kinds
from .primitives import _math

MOD = "Blenda Field Tags"
# key: (menu, name, icon, what it is in Blender, Transfer-style (True) or Use Fields (False), what it needs)
SPECS = {
    "VERTEX_MAP": ("Other", "Vertex Map", "GROUP_VERTEX", "Vertex group", True, "MESH"),
    "VERTEX_COLOR": ("Other", "Vertex Color", "GROUP_VCOL", "Color attribute", True, "MESH"),
    "POINT_SEL": ("Other", "Point Selection", "VERTEXSEL", "Point attribute (true/false)", True, "MESH"),
    "EDGE_SEL": ("Other", "Edge Selection", "EDGESEL", "Edge attribute (true/false)", True, "MESH"),
    "POLY_SEL": ("Other", "Polygon Selection", "FACESEL", "Face attribute (true/false)", True, "MESH"),
    "NORMAL": ("Other", "Normal", "NORMALS_VERTEX_FACE", "Custom normals", True, "MESH"),
    "MG_WEIGHT": ("MoClone", "MoClone Weightmap", "MOD_VERTEX_WEIGHT", "Clone weights", False, "CLONER"),
    "MG_SEL": ("MoClone", "MoClone Selection", "RESTRICT_SELECT_OFF", "Clone selection", False, "CLONER"),
    "FIELD_DRIVER": ("Animation", "Field Driver", "DRIVER", "Sets one setting from the fields", False, "ANY"),
}
MESH_KEYS = ("VERTEX_MAP", "VERTEX_COLOR", "POINT_SEL", "EDGE_SEL", "POLY_SEL", "NORMAL")
DOMAIN = {"POINT_SEL": "POINT", "EDGE_SEL": "EDGE", "POLY_SEL": "FACE"}
# Point / Edge / Polygon Selection: an object can carry several of each (C4D). Each one shows in the Object Manager under
# its own key, "KIND|uid", made as the tags appear (keys()); the plain key is only the Tags menu's entry that adds one.
MULTI = tuple(DOMAIN)
MULTI_GROUP = "Selection"      # not one of om_menu.MENUS: an instance's key is never offered in a Tags menu
TRANSFER = [("OFF", "Off", "The tag keeps the values you set or paint"), ("FIELDS", "Fields", "The fields in the Fields list set the values")]
TARGETS = [("location.x", "Position X", ""), ("location.y", "Position Z", ""), ("location.z", "Position Y", ""),
           ("rotation_euler.x", "Rotation X", ""), ("rotation_euler.y", "Rotation Z", ""), ("rotation_euler.z", "Rotation Y", ""),
           ("scale.x", "Scale X", ""), ("scale.y", "Scale Z", ""), ("scale.z", "Scale Y", ""), ("UNIFORM", "Scale (all)", ""),
           ("CUSTOM", "Other Setting...", "Any setting of this object, by its Blender path (for example data.energy)")]


def kind_of(key):
    """POLY_SEL|12345 -> POLY_SEL (one of several selection tags); a plain key stays as it is."""
    return key.partition("|")[0]


def key_of(t):
    """The Object Manager's key for this tag: its own for a selection tag, else its kind."""
    return f"{t.kind}|{t.uid}" if t.kind in MULTI else t.kind


def entries(ob, key=None):
    return [(i, t) for i, t in enumerate(getattr(ob, "b4d_ftags", [])) if key is None or t.kind == key]


def entry(ob, key):
    kind, _sep, uid = key.partition("|")
    if uid:
        return next(((i, t) for i, t in entries(ob, kind) if str(t.uid) == uid), (None, None))
    e = entries(ob, key)
    return e[0] if e else (None, None)


def _new_uid(ob):
    import random
    taken = {t.uid for t in getattr(ob, "b4d_ftags", ())}
    while True:
        u = random.randint(1, 2 ** 30)
        if u not in taken:
            return u


def _unique_name(ob, base):
    """Polygon Selection, Polygon Selection.1, ... (Blenda names copies this way), never one the mesh already has."""
    used = {t.name for t in getattr(ob, "b4d_ftags", ())} | set(getattr(getattr(ob, "data", None), "attributes", {}).keys())
    if base not in used:
        return base
    n = 1
    while f"{base}.{n}" in used:
        n += 1
    return f"{base}.{n}"


def keys(ob=None):
    """Make sure every selection tag (of this object, or of every object) has its Object Manager key."""
    from . import om_menu, tag_pages
    for o in ([ob] if ob is not None else bpy.data.objects):
        for _i, t in entries(o):
            if t.kind not in MULTI:
                continue
            if not t.uid:
                t.uid = _new_uid(o)
            k = key_of(t)
            if k not in om_menu.HOOKS:
                sp = SPECS[t.kind]
                om_menu.TAGS[k] = (MULTI_GROUP, sp[1], sp[2], sp[3])
                om_menu.HOOKS[k] = (has, add, remove)
                tag_pages.EXTRA_PAGES[k] = (lambda k: lambda col, o: page(col, o, k))(k)


def new_selection(ob, kind, name=None):
    """A new Point / Edge / Polygon Selection tag on the object: (tag, its key)."""
    t = ob.b4d_ftags.add()
    t.kind = kind
    t.uid = _new_uid(ob)
    t.name = _unique_name(ob, name or SPECS[kind][1])
    t["_was"] = t.name
    keys(ob)
    return t, key_of(t)


def using(t):
    return t.use_fields if not SPECS[t.kind][4] else t.transfer == "FIELDS"


def _fits(ob, key):
    need = SPECS[key][5]
    if need == "ANY":
        return True
    if need == "CLONER":
        return ob.get("b4d_type") == "cloner"
    return ob.type == "MESH" and ob.get("b4d_type") is None          # a plain polygon object, not a generator


def has(ob, key):
    if key in MULTI:                                    # the menu's entry; each tag shows under its own key
        return False
    return entry(ob, key)[1] is not None


def add(context, ob, key):
    key = kind_of(key)
    if key in MULTI:
        if not _fits(ob, key):
            return False
        new_selection(ob, key)
        _touch(ob)
        return True
    if not _fits(ob, key) or has(ob, key):
        return False
    t = ob.b4d_ftags.add()
    t.kind = key
    t.name = SPECS[key][1]
    t["_was"] = t.name
    if key in ("VERTEX_MAP", "VERTEX_COLOR"):            # the group or colour attribute it paints into, ready at once
        from . import tag_paint
        tag_paint.target(ob, key, t)
    if key == "FIELD_DRIVER":
        t.use_fields = True
    _touch(ob)
    return True


def remove(context, ob, key):
    i, t = entry(ob, key)
    if t is None:
        return
    if key == "VERTEX_MAP" and t.name in ob.vertex_groups:
        ob.vertex_groups.remove(ob.vertex_groups[t.name])
    if key == "VERTEX_COLOR" and ob.type == "MESH" and ob.data.color_attributes.get(t.name) is not None:
        ob.data.color_attributes.remove(ob.data.color_attributes[t.name])
    if t.kind in MULTI and ob.type == "MESH":           # the selection it kept goes with it
        _drop_attr(ob, t.name, DOMAIN[t.kind])
    if context.mode in ("PAINT_WEIGHT", "PAINT_VERTEX") and context.view_layer.objects.active == ob:
        from . import tag_paint
        tag_paint._mode_set(context, "OBJECT")            # nothing left to paint into
    ob.b4d_ftags.remove(i)
    _touch(ob)


# --- the nodes -------------------------------------------------------------------------------------------------------

def value(nodes, links, ob, i, t):
    """The tag's Fields list at each element, never below none."""
    from . import moclone_field_layers as layers
    v = layers.stack_of(nodes, links, ob, f"b4d_ftags[{i}].fields", t.fields)
    if v is None:
        n = nodes.new("ShaderNodeValue"); n.outputs[0].default_value = 0.0
        return n.outputs[0]
    return _math(nodes, "MAXIMUM", v, 0.0, links)


def _store(nodes, links, geo, name, typ, domain, val):
    st = nodes.new("GeometryNodeStoreNamedAttribute"); st.data_type = typ; st.domain = domain
    links.new(geo, st.inputs["Geometry"]); st.inputs["Name"].default_value = name
    links.new(val, st.inputs["Value"])
    return st.outputs["Geometry"]


def _mesh_tag(nodes, links, geo, ob, i, t):
    from . import moclone_fx as fx
    v = value(nodes, links, ob, i, t)
    k = t.kind
    if k == "VERTEX_MAP":
        return _store(nodes, links, geo, t.name, "FLOAT", "POINT", v)
    if k == "VERTEX_COLOR":
        c = nodes.new("FunctionNodeCombineColor")
        for ch, idx in (("Red", 0), ("Green", 1), ("Blue", 2)):
            links.new(_math(nodes, "MULTIPLY", fx._driven(nodes, ob, f"b4d_ftags[{i}].color[{idx}]"), v, links), c.inputs[ch])
        links.new(v, c.inputs["Alpha"])
        return _store(nodes, links, geo, t.name, "FLOAT_COLOR", "POINT", c.outputs[0])
    if k in DOMAIN:
        sel = _math(nodes, "GREATER_THAN", v, _math(nodes, "SUBTRACT", fx._driven(nodes, ob, f"b4d_ftags[{i}].threshold", "var*0.01"), 1e-6, links), links)
        return _store(nodes, links, geo, t.name, "BOOLEAN", DOMAIN[k], sel)
    if k == "NORMAL":
        first = next((f.obj for f in t.fields if f.obj is not None), None)
        info = nodes.new("GeometryNodeObjectInfo"); info.transform_space = "RELATIVE"
        if first is not None:
            info.inputs["Object"].default_value = first
        away = gc.vmath(nodes, links, "NORMALIZE", gc.vmath(nodes, links, "SUBTRACT", gc.position(nodes), info.outputs["Location"]))
        normal = nodes.new("GeometryNodeInputNormal").outputs[0]
        mix = fx._mix(nodes, links, "VECTOR", _math(nodes, "MINIMUM", v, 1.0, links), normal, away)
        sn = nodes.new("GeometryNodeSetMeshNormal"); sn.mode = "FREE"; sn.domain = "POINT"
        links.new(geo, sn.inputs["Mesh"]); links.new(gc.vmath(nodes, links, "NORMALIZE", mix), sn.inputs["Custom Normal"])
        return sn.outputs[0]
    return geo


def _stacked(t):
    """Layers, or a blend other than Max. A plain list keeps the signature it had before the stack (files made then are
    not rebuilt until they need to be)."""
    from . import moclone_field_layers as layers
    if all(f.b4d_blend == "MAX" and not layers.is_layer(f) for f in t.fields):
        return ""
    return ":stack:" + ",".join(layers.sig_of(j, f) for j, f in enumerate(t.fields) if layers.is_layer(f))


def signature(ob):
    return [f"{t.kind}:{t.name}:{using(t)}:" + ",".join(f.obj.name for f in t.fields if f.obj is not None) + _stacked(t)
            for _i, t in entries(ob)]


def settings(t):
    """Every value in the tag's Fields list, as text (the clone bodies start again when one changes)."""
    from . import moclone_field_layers as layers
    out = []
    for f in t.fields:
        out.append([f.on, round(f.opacity, 3)] + [str(getattr(f, p)) for p in layers._props() if p != "b4d_curve"])
        if f.b4d_curve is not None and layers.CURVE_NODE in f.b4d_curve.nodes:
            out.append([tuple(round(c, 4) for c in p.location) for p in f.b4d_curve.nodes[layers.CURVE_NODE].mapping.curves[0].points])
    return str(out)


def _build(ob):
    """The mesh's field-tag modifier, first in the stack; none when no mesh tag uses fields."""
    want = [(i, t) for i, t in entries(ob) if t.kind in MESH_KEYS and using(t)]
    mod = ob.modifiers.get(MOD)
    if not want:
        if mod is not None:
            ob.modifiers.remove(mod)
        ob["b4d_ftag_sig"] = signature(ob)
        return
    name = f"Blenda Field Tags [{ob.name}]"
    old = bpy.data.node_groups.get(name)
    if old is not None:
        from .node_arrange import park
        park(old)                                     # freed after this update, never inside it (node_arrange.park)
    tree = bpy.data.node_groups.new(name, "GeometryNodeTree")
    tree.is_modifier = True
    tree.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    tree.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nodes, links = tree.nodes, tree.links
    gin, gout = nodes.new("NodeGroupInput"), nodes.new("NodeGroupOutput")
    geo = gin.outputs[0]
    for i, t in want:
        geo = _mesh_tag(nodes, links, geo, ob, i, t)
    links.new(geo, gout.inputs[0])
    if mod is None:
        mod = ob.modifiers.new(MOD, "NODES")
    mod.node_group = tree
    idx = list(ob.modifiers).index(mod)
    if idx != 0:
        ob.modifiers.move(idx, 0)                       # first: the modifiers after it see the tags' values
    ob["b4d_ftag_sig"] = signature(ob)


def _touch(ob):
    ob.pop("b4d_ftag_sig", None)
    if ob.get("b4d_type") == "cloner":                  # the Cloner's nodes read its MoClone tags
        ob["b4d_fx_sig"] = []
        from . import generators
        generators.sync_all()
    _sync(bpy.context.scene)


# --- MoClone tags inside a Cloner's nodes (called by moclone_fx.effect_fn) --------------------------------------------

def clone_tags(nodes, links, gen, geo):
    """MoClone Weightmap sets b4d_weight, MoClone Selection sets b4d_sel (1 in, 0 out), from their fields."""
    from . import moclone_fx as fx
    i, w = entry(gen, "MG_WEIGHT")
    if w is not None and using(w):
        geo = fx._store(nodes, links, geo, "b4d_weight", "FLOAT", value(nodes, links, gen, i, w))
    i, s = entry(gen, "MG_SEL")
    if s is not None:
        if using(s):
            th = fx._driven(nodes, gen, f"b4d_ftags[{i}].threshold", "var*0.01")
            sel = _math(nodes, "GREATER_THAN", value(nodes, links, gen, i, s), _math(nodes, "SUBTRACT", th, 1e-6, links), links)
        else:
            sel = nodes.new("ShaderNodeValue"); sel.outputs[0].default_value = 1.0; sel = sel.outputs[0]
        geo = fx._store(nodes, links, geo, "b4d_sel", "FLOAT", sel)
    return geo


def clone_tag_signature(gen):
    return signature(gen)


# --- Field Driver --------------------------------------------------------------------------------------------------

def _drive(ob, t, scene):
    from . import moclone_dyn as dyn
    from . import moclone_field_layers as layers
    p = ob.matrix_world.translation
    v = layers.value_at(t.fields, lambda f: dyn.field_value(f, f.matrix_world, p), scene.frame_current_final)
    out = t.minimum + (t.maximum - t.minimum) * min(max(v, 0.0), 1.0)
    path = t.custom_path if t.target == "CUSTOM" else t.target
    try:
        if path == "UNIFORM":
            if tuple(ob.scale) != (out, out, out):
                ob.scale = (out, out, out)
            return
        owner_path, _dot, attr = path.rpartition(".")
        owner = ob.path_resolve(owner_path) if owner_path else ob
        if attr in ("x", "y", "z") and hasattr(owner, "__len__"):
            k = "xyz".index(attr)
            if abs(owner[k] - out) > 1e-7:
                owner[k] = out
        elif abs(getattr(owner, attr) - out) > 1e-7:
            setattr(owner, attr, out)
    except (ValueError, AttributeError, TypeError):
        pass


_busy = [False]


@bpy.app.handlers.persistent
def _sync(scene, depsgraph=None):
    if not hasattr(scene, "objects"):                  # load_post passes the file's path, not a scene
        scene = bpy.context.scene
    if _busy[0] or scene is None:
        return
    _busy[0] = True
    try:
        for ob in scene.objects:
            tags = getattr(ob, "b4d_ftags", None)
            if not tags:
                if ob.get("b4d_ftag_sig") is not None and ob.modifiers.get(MOD) is not None:
                    _build(ob)
                continue
            if ob.type == "MESH" and ob.get("b4d_type") is None and ob.get("b4d_ftag_sig") != signature(ob):
                _build(ob)
            for _i, t in entries(ob, "FIELD_DRIVER"):
                _drive(ob, t, scene)
    finally:
        _busy[0] = False


_pending = [False]


@bpy.app.handlers.persistent
def _on_update(scene, depsgraph=None):
    """Blender's update handlers must not add objects or evaluate the scene (Blender 5.2 crashes): the work is done
    from a timer, right after the update."""
    if _pending[0] or _busy[0]:
        return
    _pending[0] = True

    def run():
        _pending[0] = False
        try:
            _sync(bpy.context.scene)
        except Exception as ex:
            print("Blenda 4D:", __name__, ex)
        return None
    bpy.app.timers.register(run, first_interval=0.0)


# --- pages -----------------------------------------------------------------------------------------------------------

def page(col, ob, key):
    i, t = entry(ob, key)
    if t is None:
        return
    okey, key = key, t.kind                              # okey: this tag's own key (one of several selection tags)
    c = col.column()
    if key not in ("FIELD_DRIVER",):
        if key not in ("MG_WEIGHT", "MG_SEL"):
            c.prop(t, "name", text="Name")
        if SPECS[key][4]:
            c.prop(t, "transfer", text="Transfer")
        else:
            c.prop(t, "use_fields", text="Use Fields")
    if key == "VERTEX_COLOR" and using(t):             # the colour the fields give; painting has its own
        c.prop(t, "color", text="Color")
    if key in DOMAIN and not using(t):          # what Store Selection kept: back onto the mesh (C4D)
        r = c.row(align=True)
        for label, on in (("Select Elements", True), ("Deselect Elements", False)):
            o = r.operator("blenda4d.ftag_select", text=label)
            o.name, o.key, o.on = ob.name, okey, on
    if key in DOMAIN or key == "MG_SEL":
        c.prop(t, "threshold", text="Threshold")
    if key == "FIELD_DRIVER":
        c.prop(t, "target", text="Drive")
        if t.target == "CUSTOM":
            c.prop(t, "custom_path", text="Setting")
        c.prop(t, "minimum", text="Minimum"); c.prop(t, "maximum", text="Maximum")
    if key in ("VERTEX_MAP", "VERTEX_COLOR") and not using(t):
        from . import tag_paint
        c.separator()
        tag_paint.draw(c, ob, key)
    if using(t):
        c.separator()
        c.label(text="Fields")
        _field_list(c, ob, i, t)


def _field_list(col, ob, i, t, path=""):
    """t: what holds the list, the tag with number i or what is at path on the object. The stack, read from the bottom up: Blend, the field or layer, Opacity, up, down and remove on every row."""
    from . import icons
    from . import moclone_field_layers as layers
    from . import moclone_fx as fx

    def button(where, op, j, **kw):
        o = where.operator(op, **kw)
        o.name, o.tag, o.path, o.index = ob.name, i, path, j
        return o
    box = col.column(align=True)
    box.use_property_split = False
    if not len(t.fields):
        box.label(text="Drag fields here from the Object Manager", icon="INFO")
    for j, it in enumerate(t.fields):
        line = box.row(align=True)
        split = line.split(factor=0.55, align=True)
        left, row = split.row(align=True), split.row(align=True)
        left.alignment = "LEFT"
        left.prop(it, "b4d_blend", text="", icon_only=True)
        if layers.is_layer(it):
            label, icon, _tip = layers.LAYERS[it.b4d_kind]
            left.prop(it, "on", text="")
            button(left, "blenda4d.ftag_layer_show", j, text=label, icon=icon, emboss=False, depress=t.field_index == j)
            row.prop(it, "opacity", text="")
        elif it.obj is None:
            left.label(text="(gone)", icon="ERROR")
        else:
            left.prop(it, "on", text="")
            op = left.operator("blenda4d.fx_select", text=it.obj.name, emboss=False, **_style.pic_kw(_icon_map.KIND.get(it.obj.get("b4d_type")), **icons.kw(fx.ICONS.get(it.obj.get("b4d_type"), "DOT"), "fields")))
            op.name = it.obj.name
            row.prop(it, "opacity", text="")
        for step, icon, ok in ((-1, "TRIA_UP", j > 0), (1, "TRIA_DOWN", j < len(t.fields) - 1)):
            r = row.row(align=True)
            r.enabled = ok
            button(r, "blenda4d.ftag_field_move", j, text="", icon=icon, emboss=False).step = step
        button(row, "blenda4d.ftag_field_remove", j, text="", icon="X", emboss=False)
    col.menu("BLENDA4D_MT_field_add", text="Add Field", icon="ADD")
    o = col.operator_menu_enum("blenda4d.ftag_layer_add", "kind", text="Add Layer", icon="ADD")
    o.name, o.tag, o.path = ob.name, i, path
    if 0 <= t.field_index < len(t.fields) and layers.is_layer(t.fields[t.field_index]):
        layers.settings(col, t.fields[t.field_index])


class _InList:
    """An operator on a Fields list: a tag's (tag: its number on the object), or the one at path on the object."""
    bl_options = {"REGISTER", "UNDO"}
    name: bpy.props.StringProperty(options={"SKIP_SAVE"})
    tag: bpy.props.IntProperty(options={"SKIP_SAVE"})
    path: bpy.props.StringProperty(options={"SKIP_SAVE"})
    index: bpy.props.IntProperty(options={"SKIP_SAVE"})

    def find(self):
        """(object, what holds the list: its fields and field_index)"""
        ob = bpy.data.objects.get(self.name)
        if ob is not None and self.path:
            t = getattr(ob, self.path, None)
            return (ob, t) if t is not None else (None, None)
        return (ob, ob.b4d_ftags[self.tag]) if ob is not None and 0 <= self.tag < len(ob.b4d_ftags) else (None, None)

    def changed(self, context, ob):
        if self.path:
            from . import moclone_fx_ui
            moclone_fx_ui._restructure(None, context)
        else:
            _touch(ob)


class BLENDA4D_OT_ftag_field_remove(_InList, bpy.types.Operator):
    """Take this entry out of the list (a field stays in the scene)"""
    bl_idname = "blenda4d.ftag_field_remove"
    bl_label = "Remove Field"

    def execute(self, context):
        ob, t = self.find()
        if t is None:
            return {"CANCELLED"}
        if 0 <= self.index < len(t.fields):
            t.fields.remove(self.index)
            if self.index < t.field_index or t.field_index >= len(t.fields):      # the layer shown stays shown
                t.field_index = max(t.field_index - 1, 0)
        self.changed(context, ob)
        return {"FINISHED"}


def _layer_items(self, context):
    from . import moclone_field_layers as layers
    return _ITEMS or _ITEMS.extend((k, v[0], v[2], v[1], n) for n, (k, v) in enumerate(layers.LAYERS.items())) or _ITEMS


_ITEMS = []


class BLENDA4D_OT_ftag_layer_add(_InList, bpy.types.Operator):
    """Put a layer on top of the Fields list: it changes the value of everything below it"""
    bl_idname = "blenda4d.ftag_layer_add"
    bl_label = "Add Layer"
    kind: bpy.props.EnumProperty(name="Layer", items=_layer_items, options={"SKIP_SAVE"})

    def execute(self, context):
        from . import moclone_field_layers as layers
        ob, t = self.find()
        if t is None:
            return {"CANCELLED"}
        layers.new_layer(t.fields, self.kind)
        t.field_index = 0
        self.changed(context, ob)
        return {"FINISHED"}


class BLENDA4D_OT_ftag_layer_show(_InList, bpy.types.Operator):
    """Show this layer's settings under the list"""
    bl_idname = "blenda4d.ftag_layer_show"
    bl_label = "Show Layer"
    bl_options = {"INTERNAL"}

    def execute(self, context):
        _ob, t = self.find()
        if t is None:
            return {"CANCELLED"}
        t.field_index = self.index
        return {"FINISHED"}


class BLENDA4D_OT_ftag_field_move(_InList, bpy.types.Operator):
    """Move this entry up or down: each one works on what is below it"""
    bl_idname = "blenda4d.ftag_field_move"
    bl_label = "Move Field"
    step: bpy.props.IntProperty(default=1, options={"SKIP_SAVE"})

    def execute(self, context):
        ob, t = self.find()
        to = self.index + self.step
        if t is None or not (0 <= self.index < len(t.fields) and 0 <= to < len(t.fields)):
            return {"CANCELLED"}
        t.fields.move(self.index, to)
        if t.field_index in (self.index, to):                 # the layer shown stays shown
            t.field_index = to if t.field_index == self.index else self.index
        self.changed(context, ob)
        return {"FINISHED"}


def drop(context, objs, event):
    """Fields let go over a field tag's page join that tag's Fields list."""
    from . import roles
    from . import moclone_fx as fx
    s = getattr(context.window_manager, "b4d_am_subject", "")
    if not s.startswith("OTAG:"):
        return False
    name, _sep, key = s[5:].rpartition(":")
    if kind_of(key) not in SPECS:
        return False
    over = next((a for a in context.window.screen.areas if roles.role(a) == "ATTRIBUTES"
                 and a.x <= event.mouse_x < a.x + a.width and a.y <= event.mouse_y < a.y + a.height), None)
    ob = bpy.data.objects.get(name)
    if over is None or ob is None:
        return False
    _i, t = entry(ob, key)
    if t is None:
        return False
    took = False
    for o in objs:
        if fx.is_field(o) and all(f.obj != o for f in t.fields):
            it = t.fields.add(); it.obj = o; took = True
    if took:
        if SPECS[t.kind][4]:
            t.transfer = "FIELDS"
        else:
            t.use_fields = True
        _touch(ob)
        over.tag_redraw()
    return took


# --- Store Selection (Edit Mode) and a selection tag's Select / Deselect Elements -------------------------------------
SEL_OF_MODE = (("POLY_SEL", 2), ("EDGE_SEL", 1), ("POINT_SEL", 0))    # the mode shown: polygons, edges or points


def _bm_seq(bm, domain):
    return {"POINT": bm.verts, "EDGE": bm.edges, "FACE": bm.faces}[domain]


def _me_seq(me, domain):
    return {"POINT": me.vertices, "EDGE": me.edges, "FACE": me.polygons}[domain]


def _drop_attr(ob, name, domain):
    me = ob.data
    if ob.mode == "EDIT":
        import bmesh
        bm = bmesh.from_edit_mesh(me)
        lay = _bm_seq(bm, domain).layers.bool.get(name)
        if lay is not None:
            _bm_seq(bm, domain).layers.bool.remove(lay)
            bmesh.update_edit_mesh(me)
        return
    a = me.attributes.get(name)
    if a is not None and a.domain == domain and a.data_type == "BOOLEAN":
        me.attributes.remove(a)


def store(ob, t):
    """The object's selected points, edges or polygons (Edit Mode) kept in the tag: a true/false attribute named after
    it, the one a Polygon Selection field (a material tag, MoExtrude, an emitter) reads. Returns how many it kept."""
    import bmesh
    domain = DOMAIN[t.kind]
    me = ob.data
    bm = bmesh.from_edit_mesh(me)
    seq = _bm_seq(bm, domain)
    clash = me.attributes.get(t.name)
    if clash is not None and (clash.domain != domain or clash.data_type != "BOOLEAN"):
        for s in (bm.verts, bm.edges, bm.faces):        # the name is taken by something else: that goes
            for layers in (s.layers.float, s.layers.int, s.layers.bool, s.layers.float_vector, s.layers.float_color,
                           s.layers.color, s.layers.string):
                lay = layers.get(t.name)
                if lay is not None:
                    layers.remove(lay)
        seq = _bm_seq(bm, domain)
    lay = seq.layers.bool.get(t.name) or seq.layers.bool.new(t.name)
    n = 0
    for e in seq:
        e[lay] = e.select
        n += e.select
    bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)
    t.transfer = "OFF"                                   # it keeps what was stored
    return n


class BLENDA4D_OT_store_selection(bpy.types.Operator):
    """Keep the selected points, edges or polygons in a selection tag on the object (Point, Edge or Polygon Selection,
    after the mode). With one of the object's selection tags of that kind shown in the Attribute Manager, it goes into
    that tag; otherwise into a new one"""
    bl_idname = "blenda4d.store_selection"
    bl_label = "Store Selection"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.mode == "EDIT_MESH"

    def execute(self, context):
        mode = context.tool_settings.mesh_select_mode
        kind = next(k for k, i in SEL_OF_MODE if mode[i] or i == 0)
        shown = getattr(context.window_manager, "b4d_am_subject", "")
        name, _sep, skey = shown[5:].rpartition(":") if shown.startswith("OTAG:") else ("", "", "")
        stored, last = 0, None
        for ob in context.objects_in_mode_unique_data or [context.edit_object]:
            if ob is None or ob.type != "MESH" or ob.get("b4d_type") is not None:
                continue
            _i, t = entry(ob, skey) if name == ob.name and kind_of(skey) == kind else (None, None)
            if t is None:
                t, _k = new_selection(ob, kind)
            n = store(ob, t)
            stored += 1
            last = (ob, t)
            _touch(ob)
        if last is None:
            self.report({"INFO"}, "Nothing to store: edit a polygon object first")
            return {"CANCELLED"}
        from . import managers
        managers.tags_changed()
        ob, t = last
        context.window_manager.b4d_am_subject = f"OTAG:{ob.name}:{key_of(t)}"   # its page shows, as after a click
        for a in context.screen.areas if context.screen else ():
            a.tag_redraw()
        self.report({"INFO"}, f"Stored in {t.name}" + (f" on {stored} objects" if stored > 1 else ""))
        return {"FINISHED"}


class BLENDA4D_OT_ftag_select(bpy.types.Operator):
    """Select (or deselect) the points, edges or polygons this tag keeps"""
    bl_idname = "blenda4d.ftag_select"
    bl_label = "Select Elements"
    bl_options = {"REGISTER", "UNDO"}
    name: bpy.props.StringProperty()
    key: bpy.props.StringProperty()
    on: bpy.props.BoolProperty(default=True)

    @classmethod
    def description(cls, context, props):
        return "Select the points, edges or polygons this tag keeps" if props.on else "Deselect the points, edges or polygons this tag keeps"

    def execute(self, context):
        ob = bpy.data.objects.get(self.name)
        _i, t = entry(ob, self.key) if ob is not None else (None, None)
        if t is None or ob.type != "MESH":
            return {"CANCELLED"}
        domain = DOMAIN[t.kind]
        if ob.mode == "EDIT":
            import bmesh
            bm = bmesh.from_edit_mesh(ob.data)
            seq = _bm_seq(bm, domain)
            lay = seq.layers.bool.get(t.name)
            if lay is None:
                self.report({"INFO"}, f"{t.name} keeps nothing yet: select in Edit Mode, then Store Selection")
                return {"CANCELLED"}
            for e in seq:
                if e[lay]:
                    e.select_set(self.on)
            bm.select_flush_mode()
            bmesh.update_edit_mesh(ob.data, loop_triangles=False, destructive=False)
        else:
            a = ob.data.attributes.get(t.name)
            if a is None or a.domain != domain:
                self.report({"INFO"}, f"{t.name} keeps nothing yet: select in Edit Mode, then Store Selection")
                return {"CANCELLED"}
            for e, d in zip(_me_seq(ob.data, domain), a.data):
                if d.value:
                    e.select = self.on
            ob.data.update()
        for ar in context.screen.areas if context.screen else ():
            ar.tag_redraw()
        return {"FINISHED"}


@bpy.app.handlers.persistent
def _load_keys(_file=None):
    """A file just opened (or an undo step): its selection tags get their Object Manager keys."""
    try:
        keys()
    except Exception as ex:
        print("Blenda 4D:", __name__, ex)


# --- registration ----------------------------------------------------------------------------------------------------

def _changed(self, context):
    ob = self.id_data
    if isinstance(ob, bpy.types.Object):
        _touch(ob)


def _renamed(self, context):
    """A Vertex Map's group and a Vertex Color's attribute keep the tag's name, so what was painted stays with it."""
    ob, old = self.id_data, self.get("_was")
    if isinstance(ob, bpy.types.Object) and ob.type == "MESH" and old and old != self.name:
        if self.kind == "VERTEX_MAP" and old in ob.vertex_groups and self.name not in ob.vertex_groups:
            ob.vertex_groups[old].name = self.name
        elif self.kind == "VERTEX_COLOR":
            at = ob.data.color_attributes.get(old)
            if at is not None and ob.data.attributes.get(self.name) is None:
                at.name = self.name
        elif self.kind in MULTI:
            at = ob.data.attributes.get(old)
            if at is not None and ob.data.attributes.get(self.name) is None and ob.mode != "EDIT":
                at.name = self.name
    self["_was"] = self.name
    _changed(self, context)


def _live(self, context):
    ob = self.id_data
    if isinstance(ob, bpy.types.Object):
        ob.update_tag()
        _sync(context.scene)


class B4DTagField(bpy.types.PropertyGroup):
    obj: bpy.props.PointerProperty(type=bpy.types.Object, update=_changed)
    on: bpy.props.BoolProperty(name="On", default=True, update=_live)
    opacity: bpy.props.FloatProperty(name="Opacity", default=100.0, min=0.0, max=100.0, subtype="PERCENTAGE", update=_live)


class B4DFieldTag(bpy.types.PropertyGroup):
    kind: bpy.props.StringProperty()
    uid: bpy.props.IntProperty()                 # a selection tag's own key (several on one object)
    name: bpy.props.StringProperty(name="Name", default="Tag", update=_renamed, description="The name materials and other tools find it by")
    transfer: bpy.props.EnumProperty(name="Transfer", items=TRANSFER, default="OFF", update=_changed)
    use_fields: bpy.props.BoolProperty(name="Use Fields", default=False, update=_changed, description="The fields in the list set the values")
    fields: bpy.props.CollectionProperty(type=B4DTagField)
    field_index: bpy.props.IntProperty(default=0)          # the layer whose settings are shown
    color: bpy.props.FloatVectorProperty(name="Color", size=3, subtype="COLOR", min=0.0, max=1.0, default=(1.0, 1.0, 1.0), update=_live)
    threshold: bpy.props.FloatProperty(name="Threshold", default=50.0, min=0.0, max=100.0, subtype="PERCENTAGE", update=_live,
                                       description="In the selection where the fields reach at least this")
    target: bpy.props.EnumProperty(name="Drive", items=TARGETS, default="location.z", update=_live, description="The setting the fields drive")
    custom_path: bpy.props.StringProperty(name="Setting", default="", update=_live)
    minimum: bpy.props.FloatProperty(name="Minimum", default=0.0, update=_live, description="The setting where the fields give nothing")
    maximum: bpy.props.FloatProperty(name="Maximum", default=1.0, update=_live, description="The setting where the fields give full strength")


_stack_props = []
classes = (B4DTagField, B4DFieldTag, BLENDA4D_OT_ftag_field_remove, BLENDA4D_OT_ftag_layer_add, BLENDA4D_OT_ftag_layer_show,
           BLENDA4D_OT_ftag_field_move, BLENDA4D_OT_store_selection, BLENDA4D_OT_ftag_select)


def register():
    from . import managers, moclone_field_layers, om_menu, tag_pages, tag_paint
    for c in classes:
        bpy.utils.register_class(c)
    for name, prop in moclone_field_layers._props(_live).items():      # blend and layer settings, as on an effector's list
        setattr(B4DTagField, name, prop)
        _stack_props.append(name)
    tag_paint.register()
    bpy.types.Object.b4d_ftags = bpy.props.CollectionProperty(type=B4DFieldTag)
    for key, sp in SPECS.items():
        om_menu.TAGS[key] = sp[:4]
        om_menu.HOOKS[key] = (has, add, remove)
        tag_pages.EXTRA_PAGES[key] = (lambda key: lambda col, ob: page(col, ob, key))(key)
    if drop not in managers.OM_DROP:
        managers.OM_DROP.insert(0, drop)
    if _on_update not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_update)
    for h in (bpy.app.handlers.frame_change_post, bpy.app.handlers.load_post):
        if _sync not in h:
            h.append(_sync)
    for h in (bpy.app.handlers.load_post, bpy.app.handlers.undo_post, bpy.app.handlers.redo_post):
        if _load_keys not in h:
            h.append(_load_keys)
    bpy.app.timers.register(_load_keys, first_interval=0.0)   # the add-on turned on with a file already open


def unregister():
    from . import managers, om_menu, tag_pages
    for h in (bpy.app.handlers.load_post, bpy.app.handlers.undo_post, bpy.app.handlers.redo_post):
        if _load_keys in h:
            h.remove(_load_keys)
    for h in (bpy.app.handlers.depsgraph_update_post, bpy.app.handlers.frame_change_post, bpy.app.handlers.load_post):
        for fn in (_sync, _on_update):
            if fn in h:
                h.remove(fn)
    if drop in managers.OM_DROP:
        managers.OM_DROP.remove(drop)
    for key in [k for k in om_menu.TAGS if kind_of(k) in MULTI and "|" in k] + list(SPECS):
        om_menu.TAGS.pop(key, None)
        om_menu.HOOKS.pop(key, None)
        tag_pages.EXTRA_PAGES.pop(key, None)
    if hasattr(bpy.types.Object, "b4d_ftags"):
        del bpy.types.Object.b4d_ftags
    from . import tag_paint
    tag_paint.unregister()
    for name in _stack_props:
        if hasattr(B4DTagField, name):
            delattr(B4DTagField, name)
    _stack_props.clear()
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
