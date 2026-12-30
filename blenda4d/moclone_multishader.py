# SPDX-License-Identifier: GPL-3.0-or-later
"""Multi Shader: a Cloner gives its clones different materials from a list.

The Cloner's Multi Shader tab holds the switch, the list of materials and how they are dealt out:
  Iterate  clone 1 the first material, clone 2 the second, ... and round again
  Random   a random material for each clone (Seed: another deal)
  Along    the clones in order, split into one even block per material, first to last
  Fields   the Fields list on the tab gives each clone a value where it stands after the effectors: none the first
           material, full the last, in equal steps (blends and layers as in an effector's list, moclone_field_layers.py)
  Modify Clone  the same from the value the effectors' Modify Clone gives each clone, the one Sort picks children by
A material cannot change its whole shader per clone, so the Cloner makes one copy of each child per material (the
material set on it) and each clone shows the copy for its child and its material: real materials, every shader and
texture of theirs. The lists and the switch rebuild the Cloner's nodes, and so does going to one of the last two modes or back;
everything else reaches the clones live. The fields here are the Multi Shader's own: the Cloner's other Fields list
starts its clone physics."""
import bpy

from . import gen_caps as gc, kinds, moclone_field_layers as layers, moclone_fx as fx, moclone_fx_ui as ui
from . import moclone_modify, moclone_nodes as mn
from .primitives import _math

TAB = ("MULTISHADER", "Multi Shader")
MODES = [("ITERATE", "Iterate", "Each clone the next material in the list, round and round", 0),
         ("RANDOM", "Random", "A random material for each clone", 1),
         ("ALONG", "Along", "The clones in order, in one even block per material, first to last", 2),
         ("FIELDS", "Fields", "From the first material to the last, as strongly as the fields below reach the clone", 3),
         ("MODIFY", "Modify Clone", "From the first material to the last, by the effectors' Modify Clone", 4)]
BY_VALUE = ("FIELDS", "MODIFY")
STACK = "b4d_ms_stack"
_added = []


class B4DShaderEntry(bpy.types.PropertyGroup):
    material: bpy.props.PointerProperty(name="Material", type=bpy.types.Material, update=ui._restructure,
                                        description="A material the clones can wear")


class B4DShaderField(bpy.types.PropertyGroup):
    """An entry in the Multi Shader's Fields list (the blend and layer settings are added in register)."""
    obj: bpy.props.PointerProperty(type=bpy.types.Object, update=ui._restructure, poll=lambda self, o: fx.is_field(o))
    on: bpy.props.BoolProperty(name="On", default=True, update=ui._live, description="Use this entry")
    opacity: bpy.props.FloatProperty(name="Opacity", default=100.0, min=0.0, max=100.0, subtype="PERCENTAGE", update=ui._live,
                                     description="How much this entry counts")


class B4DShaderStack(bpy.types.PropertyGroup):
    fields: bpy.props.CollectionProperty(type=B4DShaderField)
    field_index: bpy.props.IntProperty(default=0)          # the layer whose settings are shown


def materials(gen):
    """The listed materials, empty slots left out; [] while the Multi Shader is off."""
    if gen is None or not getattr(gen, "b4d_ms_on", False):
        return []
    return [e.material for e in gen.b4d_ms_list if e.material is not None]


# --- nodes ------------------------------------------------------------------------------------------------------------------
def shapes_step(nodes, links, o, shapes, pick):
    """Each child once per material; the clone's child and its material pick the copy (child x count + material)."""
    gen = bpy.data.objects.get(nodes.id_data.get("b4d_owner", ""))
    mats = materials(gen)
    if not mats:
        return shapes, pick
    m = len(mats)
    out = []
    for shape in shapes:
        for mat in mats:
            sm = nodes.new("GeometryNodeSetMaterial")
            links.new(shape, sm.inputs["Geometry"])
            sm.inputs["Material"].default_value = mat
            out.append(sm.outputs["Geometry"])
    i = fx._attr(nodes, "b4d_index", "INT")
    it = _math(nodes, "FLOORED_MODULO", i, m, links)
    rnd = fx._rand(nodes, links, 0.0, m - 1e-3, i, fx._driven(nodes, gen, "b4d_ms_seed"))
    rnd = _math(nodes, "FLOOR", rnd, None, links)
    along = _math(nodes, "MINIMUM", _math(nodes, "FLOOR", _math(nodes, "MULTIPLY", fx._attr(nodes, "b4d_u", "FLOAT"), m, links), None, links), m - 1, links)
    deals = [it, rnd, along]
    if gen.b4d_ms_mode in BY_VALUE:
        def step(v):                                     # m equal steps over 0..1, the last material from the last step to 1
            v = fx._clamp(nodes, links, v)
            return _math(nodes, "MINIMUM", _math(nodes, "FLOOR", _math(nodes, "MULTIPLY", v, m, links), None, links), m - 1, links)
        v = layers.stack_of(nodes, links, gen, STACK + ".fields", gen.b4d_ms_stack.fields)
        deals += [0.0 if v is None else step(v), step(fx._attr(nodes, moclone_modify.ATTR, "FLOAT"))]
    k = gc.index_switch(nodes, links, "FLOAT", fx._driven(nodes, gen, "b4d_ms_mode"), deals)
    return out, _math(nodes, "ADD", _math(nodes, "MULTIPLY", pick, m, links), k, links)


def signature(gen):
    """Only while it has materials: Cloners without a Multi Shader keep their signature (and are not rebuilt)."""
    mats = materials(gen) if gen.get("b4d_type") == "cloner" else []
    if not mats:
        return []
    out = ["ms:" + ",".join(m.name for m in mats)]
    if gen.b4d_ms_mode in BY_VALUE:                          # the other modes keep the signature (and nodes) they had
        out.append("by value:" + ",".join(layers.sig_of(j, f) if layers.is_layer(f) else f.obj.name if f.obj else ""
                                          for j, f in enumerate(gen.b4d_ms_stack.fields)))
    return out


def _mode(self, context):
    """Live, but for the two modes by value: their nodes are there only while one of them is on."""
    ui._live(self, context)
    from . import generators
    generators.sync_all()


# --- the tab ----------------------------------------------------------------------------------------------------------------
def page(col, gen):
    col.prop(gen, "b4d_ms_on")
    body = col.column()
    body.active = gen.b4d_ms_on
    body.prop(gen, "b4d_ms_mode")
    if gen.b4d_ms_mode == "RANDOM":
        body.prop(gen, "b4d_ms_seed")
    elif gen.b4d_ms_mode == "MODIFY" and not _modifies(gen):
        body.label(text="Turn on Modify Clone in an effector", icon="INFO")
    body.separator()
    box = body.column(align=True)
    box.use_property_split = False
    if not len(gen.b4d_ms_list):
        box.label(text="Add the materials the clones wear", icon="INFO")
    for i, e in enumerate(gen.b4d_ms_list):
        r = box.row(align=True)
        num = r.row(align=True)
        num.ui_units_x = 1.2
        num.label(text=f"{i + 1}")
        r.prop(e, "material", text="")
        for icon, step in (("TRIA_UP", -1), ("TRIA_DOWN", 1)):
            op = r.operator(BLENDA4D_OT_ms_edit.bl_idname, text="", icon=icon, emboss=False)
            op.owner, op.index, op.what = gen.name, i, "UP" if step < 0 else "DOWN"
        op = r.operator(BLENDA4D_OT_ms_edit.bl_idname, text="", icon="REMOVE", emboss=False)   # the field has its own X
        op.owner, op.index, op.what = gen.name, i, "REMOVE"
    body.separator()
    op = body.operator(BLENDA4D_OT_ms_edit.bl_idname, text="Add Material", icon="ADD")
    op.owner, op.what = gen.name, "ADD"
    if gen.b4d_ms_mode == "FIELDS":
        from . import field_tags
        body.separator()
        body.label(text="Fields")
        field_tags._field_list(body, gen, 0, gen.b4d_ms_stack, STACK)


def _modifies(gen):
    """Whether an effector of the Cloner (or of a Group in its list) moves the clones' Modify Clone value."""
    seen, todo = set(), [gen]
    while todo:
        o = todo.pop()
        for _i, e in fx.effectors_of(o):
            if e.obj.b4d_fx_modclone_on:
                return True
            if e.obj.name not in seen:
                seen.add(e.obj.name)
                todo.append(e.obj)
    return False


def _shown(context, gen):
    """Whether gen's Multi Shader tab is up with its Fields list."""
    wm = context.window_manager
    return (gen is not None and gen.get("b4d_type") == "cloner" and gen.b4d_ms_mode == "FIELDS"
            and getattr(wm, "b4d_am_tab", "") == TAB[0] and not getattr(wm, "b4d_am_subject", ""))


def _take(gen, field):
    if any(f.obj == field for f in gen.b4d_ms_stack.fields):
        return False
    gen.b4d_ms_stack.fields.add().obj = field
    return True


def new_field(context, field, sel):
    """A field made from the tab's Add Field joins its list."""
    for gen in sel:
        if _shown(context, gen):
            _take(gen, field)


def drop(context, objs, event):
    """Fields let go over the tab join its list."""
    from . import roles
    gen = context.view_layer.objects.active
    if not _shown(context, gen):
        return False
    over = next((a for a in context.window.screen.areas if roles.role(a) == "ATTRIBUTES"
                 and a.x <= event.mouse_x < a.x + a.width and a.y <= event.mouse_y < a.y + a.height), None)
    if over is None:
        return False
    took = [o for o in objs if fx.is_field(o) and _take(gen, o)]
    if took:
        over.tag_redraw()
    return bool(took)


class BLENDA4D_OT_ms_edit(bpy.types.Operator):
    bl_idname = "blenda4d.ms_edit"
    bl_label = "Edit Multi Shader List"
    bl_options = {"REGISTER", "UNDO", "INTERNAL"}
    owner: bpy.props.StringProperty(options={"SKIP_SAVE"})
    index: bpy.props.IntProperty(options={"SKIP_SAVE"})
    what: bpy.props.EnumProperty(items=[("ADD", "Add", ""), ("REMOVE", "Remove", ""), ("UP", "Up", ""), ("DOWN", "Down", "")],
                                 options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, props):
        return {"ADD": "Add a slot, filled with the next material in the file that is not in the list yet",
                "REMOVE": "Take this material out of the list (the material stays in the file)",
                "UP": "Move up: an earlier material in Iterate and Along", "DOWN": "Move down: a later material in Iterate and Along"}[props.what]

    def execute(self, context):
        gen = bpy.data.objects.get(self.owner)
        if gen is None:
            return {"CANCELLED"}
        lst = gen.b4d_ms_list
        if self.what == "ADD":
            e = lst.add()
            used = {x.material for x in lst}
            e.material = next((m for m in bpy.data.materials if m not in used and not m.is_grease_pencil
                               and m.name != mn.CLONE_COLOR), None)
            gen.b4d_ms_on = True
        elif self.what == "REMOVE" and 0 <= self.index < len(lst):
            lst.remove(self.index)
        elif self.what in {"UP", "DOWN"}:
            to = self.index + (-1 if self.what == "UP" else 1)
            if 0 <= self.index < len(lst) and 0 <= to < len(lst):
                lst.move(self.index, to)
        ui._restructure(None, context)
        return {"FINISHED"}


# --- registration -----------------------------------------------------------------------------------------------------------
classes = (B4DShaderEntry, B4DShaderField, B4DShaderStack, BLENDA4D_OT_ms_edit)
HOOKS = ((mn.SHAPE_STEPS, shapes_step), (fx.GEN_SIG, signature), (ui.FIELD_HOMES, new_field))


def register():
    from . import managers
    for c in classes:
        bpy.utils.register_class(c)
    for name, prop in layers._props().items():
        setattr(B4DShaderField, name, prop)
        _added.append(name)
    O, P = bpy.types.Object, bpy.props
    O.b4d_ms_on = P.BoolProperty(name="Multi Shader", default=False, update=ui._restructure,
                                 description="Give the clones different materials from the list below")
    O.b4d_ms_list = P.CollectionProperty(type=B4DShaderEntry)
    O.b4d_ms_mode = P.EnumProperty(name="Mode", items=MODES, default="ITERATE", update=_mode,
                                   description="How the materials are dealt out to the clones")
    O.b4d_ms_seed = P.IntProperty(name="Seed", default=0, min=0, update=ui._live, description="Another seed gives another deal")
    O.b4d_ms_stack = P.PointerProperty(type=B4DShaderStack)
    k = kinds.KINDS.get("cloner")
    if k is not None:
        if TAB not in k["tabs"]:
            k["tabs"].append(TAB)
        k["pages"][TAB[0]] = page
        k["titles"][TAB[0]] = TAB[1]
    for lst, fn in HOOKS:
        if fn not in lst:
            lst.append(fn)
    if drop not in managers.OM_DROP:
        managers.OM_DROP.insert(0, drop)


def unregister():
    from . import managers
    if drop in managers.OM_DROP:
        managers.OM_DROP.remove(drop)
    for lst, fn in HOOKS:
        if fn in lst:
            lst.remove(fn)
    k = kinds.KINDS.get("cloner")
    if k is not None:
        if TAB in k["tabs"]:
            k["tabs"].remove(TAB)
        k["pages"].pop(TAB[0], None)
        k["titles"].pop(TAB[0], None)
    for name in ("b4d_ms_on", "b4d_ms_list", "b4d_ms_mode", "b4d_ms_seed", "b4d_ms_stack"):
        if hasattr(bpy.types.Object, name):
            delattr(bpy.types.Object, name)
    for name in _added:
        if hasattr(B4DShaderField, name):
            delattr(B4DShaderField, name)
    _added.clear()
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
