# SPDX-License-Identifier: GPL-3.0-or-later
"""Layer States Manager: named snapshots of the scene's layer switches.

A state remembers the ten switches of every layer (Solo, View, Render, Manager, Lock, Animation, Generators,
Deformers, Expressions, Linked) as they are when the state is made; recalling a state puts them back, so a whole
layer configuration is one click instead of flipping switches by hand. A state can be updated in place (the
checkbox beside it picks which state Update writes to), leaving the other states alone. States live on the scene:
they are saved with the file and keep the order they were put in, the way layers.py keeps the layers themselves.

The page is a fixed tab of the Attribute Manager beside the Layer Manager (tabs.py draws it, draw() below).
The layer utilities (active layer, mute, reset to defaults, solo steps) live here too and are reached from the
Layer Manager's menus (layers_ui.py).
"""
import json

import bpy

from . import layers as L


def _picked(states):
    """The index of the picked state, or -1 when none is."""
    for i, st in enumerate(states):
        if st.picked:
            return i
    return -1


def _unique(scene, base):
    """A free name: base, then base.1, base.2, ... (the way layers.unique names layers)."""
    names = {st.name for st in scene.b4d_layer_states}
    name = base
    i = 1
    while name in names:
        name = f"{base}.{i}"
        i += 1
    return name


def _snapshot(scene):
    """The layer switches as JSON: a layer's uid -> its name and its ten switches."""
    out = {}
    for lay in L.items(scene):
        out[str(lay.uid)] = {"name": lay.name, **{k: bool(getattr(lay, k)) for k in L.KEYS}}
    return json.dumps({"layers": out})


def _recall(scene, text):
    """Put the switches a state remembers back on the layers. A layer renamed since the state was made, or one
    the state has never seen, is left alone; returns how many layers were put back."""
    try:
        data = json.loads(text).get("layers", {})
    except ValueError:
        return 0
    hit = 0
    for uid, entry in data.items():
        try:
            lay = L.find(scene, int(uid))
        except ValueError:
            continue
        if lay is None or lay.name != entry.get("name"):
            continue
        for key in L.KEYS:
            if key in entry:
                setattr(lay, key, bool(entry[key]))
        hit += 1
    L.redraw()
    return hit


class BLENDA4D_PG_layer_state(bpy.types.PropertyGroup):
    name: bpy.props.StringProperty(name="Name", description="The state's name")
    picked: bpy.props.BoolProperty(name="Picked", description="The state Update writes to", options={"HIDDEN"})
    switches: bpy.props.StringProperty(name="Switches", description="The layer switches this state remembers",
                                       options={"HIDDEN"})


class BLENDA4D_OT_layer_state_new(bpy.types.Operator):
    """Save the current layer switches as a new state"""
    bl_idname = "blenda4d.layer_state_new"
    bl_label = "New Layer State"
    bl_description = "Save the scene's layer switches as a new state; recalling the state puts them back"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        states = context.scene.b4d_layer_states
        st = states.add()
        st.name = _unique(context.scene, "Layer State")
        st.switches = _snapshot(context.scene)
        last = len(states) - 1
        for i, other in enumerate(states):
            other.picked = i == last
        L.redraw()
        return {"FINISHED"}


class BLENDA4D_OT_layer_state_delete(bpy.types.Operator):
    """Delete the picked state"""
    bl_idname = "blenda4d.layer_state_delete"
    bl_label = "Delete Layer State"
    bl_description = "Delete the picked layer state"
    bl_options = {"REGISTER", "UNDO"}

    index: bpy.props.IntProperty(default=-1)

    def execute(self, context):
        states = context.scene.b4d_layer_states
        i = self.index if self.index >= 0 else _picked(states)
        if not 0 <= i < len(states):
            self.report({"WARNING"}, "Pick a layer state first, with the checkbox beside it")
            return {"CANCELLED"}
        states.remove(i)
        L.redraw()
        return {"FINISHED"}


class BLENDA4D_OT_layer_state_duplicate(bpy.types.Operator):
    """Copy the picked state, right below it"""
    bl_idname = "blenda4d.layer_state_duplicate"
    bl_label = "Duplicate Layer State"
    bl_description = "Copy the picked layer state, right below it"
    bl_options = {"REGISTER", "UNDO"}

    index: bpy.props.IntProperty(default=-1)

    def execute(self, context):
        states = context.scene.b4d_layer_states
        i = self.index if self.index >= 0 else _picked(states)
        if not 0 <= i < len(states):
            self.report({"WARNING"}, "Pick a layer state first, with the checkbox beside it")
            return {"CANCELLED"}
        src = states[i]
        st = states.add()
        st.name = _unique(context.scene, src.name)
        st.switches = src.switches
        states.move(len(states) - 1, i + 1)
        for j, other in enumerate(states):
            other.picked = j == i + 1
        L.redraw()
        return {"FINISHED"}


class BLENDA4D_OT_layer_state_move(bpy.types.Operator):
    """Move a state up or down in the list"""
    bl_idname = "blenda4d.layer_state_move"
    bl_label = "Move Layer State"
    bl_description = "Move the layer state up or down in the list; the order is kept with the file"
    bl_options = {"REGISTER", "UNDO"}

    index: bpy.props.IntProperty(default=-1)
    up: bpy.props.BoolProperty(default=True)

    def execute(self, context):
        states = context.scene.b4d_layer_states
        i = self.index if self.index >= 0 else _picked(states)
        j = i - 1 if self.up else i + 1
        if not 0 <= i < len(states) or not 0 <= j < len(states):
            return {"CANCELLED"}
        states.move(i, j)
        L.redraw()
        return {"FINISHED"}


class BLENDA4D_OT_layer_state_pick(bpy.types.Operator):
    """Choose the state Update writes to"""
    bl_idname = "blenda4d.layer_state_pick"
    bl_label = "Pick Layer State"
    bl_description = "Choose this state: Update writes the current layer switches into it, the other states stay as they are"
    bl_options = {"INTERNAL"}

    index: bpy.props.IntProperty(default=-1)

    def execute(self, context):
        states = context.scene.b4d_layer_states
        i = self.index if self.index >= 0 else _picked(states)
        if not 0 <= i < len(states):
            return {"CANCELLED"}
        want = not states[i].picked
        for j, other in enumerate(states):
            other.picked = want and j == i
        L.redraw()
        return {"FINISHED"}


class BLENDA4D_OT_layer_state_apply(bpy.types.Operator):
    """Recall a state"""
    bl_idname = "blenda4d.layer_state_apply"
    bl_label = "Recall Layer State"
    bl_description = "Put the layers back as they were when this state was saved"
    bl_options = {"REGISTER", "UNDO"}

    index: bpy.props.IntProperty(default=-1)

    def execute(self, context):
        states = context.scene.b4d_layer_states
        i = self.index if self.index >= 0 else _picked(states)
        if not 0 <= i < len(states):
            return {"CANCELLED"}
        if _recall(context.scene, states[i].switches) == 0:
            self.report({"INFO"}, "None of the layers this state remembers are in the scene")
        return {"FINISHED"}


class BLENDA4D_OT_layer_state_update(bpy.types.Operator):
    """Write the current switches into the picked state"""
    bl_idname = "blenda4d.layer_state_update"
    bl_label = "Update Layer State"
    bl_description = "Save the current layer switches into the picked state; the other states stay as they are"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        states = context.scene.b4d_layer_states
        i = _picked(states)
        if i < 0:
            self.report({"WARNING"}, "Pick a layer state first, with the checkbox beside it")
            return {"CANCELLED"}
        states[i].switches = _snapshot(context.scene)
        L.redraw()
        return {"FINISHED"}


class BLENDA4D_OT_layer_state_manager(bpy.types.Operator):
    """Show the Layer States Manager"""
    bl_idname = "blenda4d.layer_state_manager"
    bl_label = "Layer States Manager"
    bl_description = "Show the Layer States Manager, in the tab beside the Attribute Manager"
    bl_options = {"INTERNAL"}

    def execute(self, context):
        context.window_manager.b4d_right_tab = "LAYER_STATES"
        L.redraw()
        return {"FINISHED"}


# --- the layer utilities ---------------------------------------------------------------------

class BLENDA4D_OT_layer_active_toggle(bpy.types.Operator):
    """Keep new objects on the selected layer"""
    bl_idname = "blenda4d.layer_active_toggle"
    bl_label = "Active Layer"
    bl_description = "Keep objects made from now on on the layer selected in the Layer Manager, until it is turned off again"
    bl_options = {"INTERNAL"}

    def execute(self, context):
        scene = context.scene
        scene.b4d_active_layer = not scene.b4d_active_layer
        _known[scene.as_pointer()] = {ob.as_pointer() for ob in scene.objects}
        self.report({"INFO"}, "Active Layer on: objects made from now on go to the selected layer"
                    if scene.b4d_active_layer else "Active Layer off")
        return {"FINISHED"}


class BLENDA4D_OT_layer_mute(bpy.types.Operator):
    """Turn the selected layers off"""
    bl_idname = "blenda4d.layer_mute"
    bl_label = "Mute Layer"
    bl_description = "Turn the selected layers off: their objects stop showing in the viewport, in renders and in the managers, and stop animating"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        sel = L.selected(context.scene)
        if not sel:
            self.report({"WARNING"}, "Select a layer in the Layer Manager first")
            return {"CANCELLED"}
        for lay in sel:
            for key in L.KEYS:
                setattr(lay, key, False)
        L.redraw()
        return {"FINISHED"}


class BLENDA4D_OT_layer_reset(bpy.types.Operator):
    """Put the selected layers' switches back to their defaults"""
    bl_idname = "blenda4d.layer_reset"
    bl_label = "Reset Layer to Defaults"
    bl_description = "Put the selected layers' switches back to their defaults"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        sel = L.selected(context.scene)
        if not sel:
            self.report({"WARNING"}, "Select a layer in the Layer Manager first")
            return {"CANCELLED"}
        for lay in sel:
            for key in L.KEYS:
                setattr(lay, key, L.DEFAULTS.get(key, True))
        L.redraw()
        return {"FINISHED"}


def _active_layers(context):
    """The layers of the selected objects, or of the active object when nothing is selected."""
    obs = list(context.selected_objects)
    if not obs and context.view_layer is not None:
        act = context.view_layer.objects.active
        if act is not None:
            obs = [act]
    uids = []
    for ob in obs:
        uid = getattr(ob, "b4d_layer", 0)
        if uid and uid not in uids:
            uids.append(uid)
    return [lay for lay in (L.find(context.scene, uid) for uid in uids) if lay is not None]


class BLENDA4D_OT_layer_select_active(bpy.types.Operator):
    """Select the layers of the active object"""
    bl_idname = "blenda4d.layer_select_active"
    bl_label = "Select Layers of Active Object"
    bl_description = "Select, in the Layer Manager, the layers the active object (or the selected objects) are on"
    bl_options = {"REGISTER"}

    def execute(self, context):
        lays = _active_layers(context)
        if not lays:
            self.report({"WARNING"}, "The active object is on no layer")
            return {"CANCELLED"}
        uids = {lay.uid for lay in lays}
        for lay in L.items(context.scene):
            lay.select = lay.uid in uids
        L.redraw()
        return {"FINISHED"}


class BLENDA4D_OT_layer_solo_active(bpy.types.Operator):
    """Show only the layers of the active object"""
    bl_idname = "blenda4d.layer_solo_active"
    bl_label = "Solo Layers of Active Object"
    bl_description = "Show only the layers the active object (or the selected objects) are on"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        lays = _active_layers(context)
        if not lays:
            self.report({"WARNING"}, "The active object is on no layer")
            return {"CANCELLED"}
        uids = {lay.uid for lay in lays}
        for lay in L.items(context.scene):
            lay.solo = lay.uid in uids
        L.redraw()
        return {"FINISHED"}


class BLENDA4D_OT_layer_solo_step(bpy.types.Operator):
    """Move the solo to the next or previous layer"""
    bl_idname = "blenda4d.layer_solo_step"
    bl_label = "Step the Solo"
    bl_description = "Solo the next (or previous) layer in the list, and take the solo off the others"
    bl_options = {"REGISTER", "UNDO"}

    next: bpy.props.BoolProperty(default=True)

    def execute(self, context):
        order = [lay for lay, _depth in L.tree(context.scene, folded=False)]
        if not order:
            self.report({"WARNING"}, "The scene has no layers")
            return {"CANCELLED"}
        soloed = [i for i, lay in enumerate(order) if lay.solo]
        if self.next:
            j = (soloed[0] + 1) % len(order) if soloed else 0
        else:
            j = (soloed[0] - 1) % len(order) if soloed else len(order) - 1
        for i, lay in enumerate(order):
            lay.solo = i == j
        L.redraw()
        return {"FINISHED"}


# The Active Layer: the objects it has already seen, per scene. An object is put on the layer only when it first
# appears, so a later move of its layer switch is never overwritten.
_known = {}
_busy = [False]


def _on_update(scene, _depsgraph):
    if _busy[0] or not getattr(scene, "b4d_active_layer", False):
        return
    if not hasattr(bpy.types.Object, "b4d_layer"):
        return
    known = _known.setdefault(scene.as_pointer(), set())
    live = {ob.as_pointer() for ob in scene.objects}
    fresh = live - known
    known.clear()
    known.update(live)
    if not fresh:
        return
    sel = L.selected(scene)
    if not sel:
        return
    uid = sel[0].uid
    _busy[0] = True
    try:
        for ob in scene.objects:
            if ob.as_pointer() in fresh and not ob.b4d_layer:
                ob.b4d_layer = uid
    finally:
        _busy[0] = False


def _on_load(_=None):
    _known.clear()
    for scene in bpy.data.scenes:
        if getattr(scene, "b4d_active_layer", False):
            _known[scene.as_pointer()] = {ob.as_pointer() for ob in scene.objects}


def draw(layout, context):
    """The Layer States Manager page; tabs.py draws it under the Attribute Manager's tab row."""
    states = context.scene.b4d_layer_states
    picked = _picked(states)

    layout.label(text="Layer States Manager")

    row = layout.row(align=True)
    row.operator("blenda4d.layer_state_new", text="", icon="ADD")
    tools = row.row(align=True)
    tools.enabled = picked >= 0
    tools.operator("blenda4d.layer_state_duplicate", text="", icon="COPY_ID").index = picked
    tools.operator("blenda4d.layer_state_delete", text="", icon="TRASH").index = picked
    tools.operator("blenda4d.layer_state_update", text="", icon="CHECKMARK")

    if not len(states):
        layout.label(text="No layer states yet", icon="INFO")
        layout.label(text="Press + to save the current layer switches as the first state")
        return

    for i, st in enumerate(states):
        row = layout.row(align=True)
        pick = row.operator("blenda4d.layer_state_pick", text="",
                            icon="CHECKBOX_HLT" if st.picked else "CHECKBOX_DEHLT")
        pick.index = i
        row.prop(st, "name", text="")
        call = row.operator("blenda4d.layer_state_apply", text="", icon="FILE_REFRESH")
        call.index = i
        up = row.row(align=True)
        up.enabled = i > 0
        up_op = up.operator("blenda4d.layer_state_move", text="", icon="TRIA_UP")
        up_op.index = i
        up_op.up = True
        dn = row.row(align=True)
        dn.enabled = i < len(states) - 1
        dn_op = dn.operator("blenda4d.layer_state_move", text="", icon="TRIA_DOWN")
        dn_op.index = i
        dn_op.up = False


classes = (
    BLENDA4D_PG_layer_state,
    BLENDA4D_OT_layer_state_new, BLENDA4D_OT_layer_state_delete, BLENDA4D_OT_layer_state_duplicate,
    BLENDA4D_OT_layer_state_move, BLENDA4D_OT_layer_state_pick, BLENDA4D_OT_layer_state_apply,
    BLENDA4D_OT_layer_state_update, BLENDA4D_OT_layer_state_manager, BLENDA4D_OT_layer_active_toggle,
    BLENDA4D_OT_layer_mute, BLENDA4D_OT_layer_reset, BLENDA4D_OT_layer_select_active,
    BLENDA4D_OT_layer_solo_active, BLENDA4D_OT_layer_solo_step)

HANDLERS = ((bpy.app.handlers.depsgraph_update_post, _on_update),
            (bpy.app.handlers.load_post, _on_load))


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Scene.b4d_layer_states = bpy.props.CollectionProperty(
        type=BLENDA4D_PG_layer_state)
    bpy.types.Scene.b4d_active_layer = bpy.props.BoolProperty(
        name="Active Layer",
        description="Put objects made from now on on the layer selected in the Layer Manager",
        default=False)
    for lst, fn in HANDLERS:
        if fn not in lst:
            lst.append(fn)
    _on_load()


def unregister():
    for lst, fn in HANDLERS:
        if fn in lst:
            lst.remove(fn)
    _known.clear()
    for t, name in ((bpy.types.Scene, "b4d_layer_states"), (bpy.types.Scene, "b4d_active_layer")):
        if hasattr(t, name):
            delattr(t, name)
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
    # the states stay on the scene, as with every Blenda setting: files keep them with the add-on off