# SPDX-License-Identifier: GPL-3.0-or-later
"""Multi Shader: a Cloner gives its clones different materials from a list.

The Cloner's Multi Shader tab holds the switch, the list of materials and how they are dealt out:
  Iterate  clone 1 the first material, clone 2 the second, ... and round again
  Random   a random material for each clone (Seed: another deal)
  Along    the clones in order, split into one even block per material, first to last
A material cannot change its whole shader per clone, so the Cloner makes one copy of each child per material (the
material set on it) and each clone shows the copy for its child and its material: real materials, every shader and
texture of theirs. The list and the switch rebuild the Cloner's nodes; Mode and Seed reach the clones live."""
import bpy

from . import gen_caps as gc, kinds, moclone_fx as fx, moclone_fx_ui as ui, moclone_nodes as mn
from .primitives import _math

TAB = ("MULTISHADER", "Multi Shader")
MODES = [("ITERATE", "Iterate", "Each clone the next material in the list, round and round", 0),
         ("RANDOM", "Random", "A random material for each clone", 1),
         ("ALONG", "Along", "The clones in order, in one even block per material, first to last", 2)]


class B4DShaderEntry(bpy.types.PropertyGroup):
    material: bpy.props.PointerProperty(name="Material", type=bpy.types.Material, update=ui._restructure,
                                        description="A material the clones can wear")


def materials(gen):
    """The listed materials, empty slots left out; [] while the Multi Shader is off."""
    if gen is None or not getattr(gen, "b4d_ms_on", False):
        return []
    return [e.material for e in gen.b4d_ms_list if e.material is not None]


def ready(gen):
    """Before the clones' picks are read: the Cloner's nodes are up to date, and keep the picks."""
    from . import generators
    mod = generators.gen_mod(gen)
    if mod is not None and mod.node_group is not None and not mn.stores_pick(mod.node_group):
        gen["b4d_fx_sig"] = fx.STALE
    generators.sync_all()


def picked(gen, ref, n):
    """What a clone's pick (moclone_nodes.PICK) means: (its child's number, of n; the material it wears or None). With a
    Multi Shader the Cloner holds one copy of each child per material (shapes_step), else just the children."""
    mats = materials(gen)
    child, k = divmod(max(ref, 0), len(mats)) if mats else (max(ref, 0), 0)
    return min(child, n - 1), mats[k] if mats else None


def wear(me, mat):
    """The whole mesh in one material, as the Cloner's Set Material gives it."""
    me.materials.clear()
    me.materials.append(mat)
    me.polygons.foreach_set("material_index", [0] * len(me.polygons))


def state(gen):
    """The settings that decide which clone wears what, as text (clone physics makes its bodies again on a change)."""
    mats = materials(gen)
    return [f"ms:{[m.name for m in mats]}:{gen.b4d_ms_mode}:{gen.b4d_ms_seed}"] if mats else []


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
    k = gc.index_switch(nodes, links, "FLOAT", fx._driven(nodes, gen, "b4d_ms_mode"), [it, rnd, along])
    return out, _math(nodes, "ADD", _math(nodes, "MULTIPLY", pick, m, links), k, links)


def signature(gen):
    """Only while it has materials: Cloners without a Multi Shader keep their signature (and are not rebuilt)."""
    mats = materials(gen) if gen.get("b4d_type") == "cloner" else []
    return ["ms:" + ",".join(m.name for m in mats)] if mats else []


# --- the tab ----------------------------------------------------------------------------------------------------------------
def page(col, gen):
    col.prop(gen, "b4d_ms_on")
    body = col.column()
    body.active = gen.b4d_ms_on
    body.prop(gen, "b4d_ms_mode")
    if gen.b4d_ms_mode == "RANDOM":
        body.prop(gen, "b4d_ms_seed")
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
def register():
    bpy.utils.register_class(B4DShaderEntry)
    bpy.utils.register_class(BLENDA4D_OT_ms_edit)
    O, P = bpy.types.Object, bpy.props
    O.b4d_ms_on = P.BoolProperty(name="Multi Shader", default=False, update=ui._restructure,
                                 description="Give the clones different materials from the list below")
    O.b4d_ms_list = P.CollectionProperty(type=B4DShaderEntry)
    O.b4d_ms_mode = P.EnumProperty(name="Mode", items=MODES, default="ITERATE", update=ui._live,
                                   description="How the materials are dealt out to the clones")
    O.b4d_ms_seed = P.IntProperty(name="Seed", default=0, min=0, update=ui._live, description="Another seed gives another deal")
    k = kinds.KINDS.get("cloner")
    if k is not None:
        if TAB not in k["tabs"]:
            k["tabs"].append(TAB)
        k["pages"][TAB[0]] = page
        k["titles"][TAB[0]] = TAB[1]
    for lst, fn in ((mn.SHAPE_STEPS, shapes_step), (fx.GEN_SIG, signature)):
        if fn not in lst:
            lst.append(fn)


def unregister():
    for lst, fn in ((mn.SHAPE_STEPS, shapes_step), (fx.GEN_SIG, signature)):
        if fn in lst:
            lst.remove(fn)
    k = kinds.KINDS.get("cloner")
    if k is not None:
        if TAB in k["tabs"]:
            k["tabs"].remove(TAB)
        k["pages"].pop(TAB[0], None)
        k["titles"].pop(TAB[0], None)
    for name in ("b4d_ms_on", "b4d_ms_list", "b4d_ms_mode", "b4d_ms_seed"):
        if hasattr(bpy.types.Object, name):
            delattr(bpy.types.Object, name)
    bpy.utils.unregister_class(BLENDA4D_OT_ms_edit)
    bpy.utils.unregister_class(B4DShaderEntry)
