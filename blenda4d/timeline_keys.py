# SPDX-License-Identifier: GPL-3.0-or-later
"""Keys from any setting: a right-click on an animated value (a row of the Attribute Manager, a page, a node socket)
shows a Keys section in Blender's own button menu.

  Previous Key / Next Key   move the current frame to that value's key before or after it.
  Show Track                pick the value's track in the Timeline list and open its Track page.
  Delete Key(s)             the value's key on this frame, its keys in the preview range, or all of them.

Each one acts on the part of the value that was clicked; with Alt, or when the menu was opened on a whole vector, on
every part of it (X, Y and Z of Position). The menu writes which value into each item, so an item does the same from
a script; without one it takes the value under the mouse.
The section is drawn only while Blenda mode is on and only for a value that has keys; switching off takes it away."""
import bpy

from . import anim as A

SPANS = (("FRAME", "This Frame", "The key on the current frame"),
         ("PREVIEW", "Preview Range", "The keys inside the preview range the ruler shows"),
         ("ALL", "All", "Every key of the value"))
# The Coord. page shows its own Y-up values (coords.py); their keys are on Blender's own, with Y and Z swapped.
SHOWN = {"b4d_pos": "location", "b4d_rot": "rotation_euler", "b4d_scale": "scale", "b4d_size": "scale"}
SWAP = (0, 2, 1)
# Where data-blocks live in bpy.data, and the ones that hold a node tree of their own (a material's nodes).
DATA = ("objects", "materials", "meshes", "curves", "lights", "cameras", "worlds", "node_groups", "shape_keys",
        "textures", "scenes", "grease_pencils", "lattices", "metaballs", "speakers", "volumes", "pointclouds", "hair_curves")
TREES = ("materials", "worlds", "lights", "scenes", "textures", "linestyles")


# --- which value ------------------------------------------------------------------------------------------------------------
def target(context):
    """(data-block, data path, index) of the value under the mouse, index -1 for a whole vector; None without one."""
    found = getattr(context, "property", None)
    if not found or len(found) != 3:
        return None
    owner, prop, index = found
    block = getattr(owner, "id_data", None)
    if block is None or not prop:
        return None
    from . import sliders_classic
    real = sliders_classic.real_of(block, prop)          # a number drawn with a slider: the setting it shows
    if real is not None:
        owner, prop, index = real
        block = getattr(owner, "id_data", None)
        if block is None:
            return None
    if prop in SHOWN and isinstance(owner, bpy.types.Object):
        return owner, SHOWN[prop], SWAP[index] if 0 <= index < 3 else -1
    try:
        path = owner.path_from_id(prop)
    except (ValueError, TypeError, AttributeError):
        return None
    return block, path, index


def _lib(block):
    lib = getattr(block, "library", None)
    return lib.filepath if lib is not None else ""


def _find(coll, name, lib):
    """The data-block with this name from this library ("" for the file's own): a linked item may share a local name."""
    return next((b for b in getattr(bpy.data, coll, ()) if b.name == name and _lib(b) == lib), None)


def ref(block):
    """A data-block as text: "materials|Orange|node_tree|" for a material's own nodes, "objects|Cube||" for an object;
    the last part is the library's path for a linked one."""
    if getattr(block, "is_embedded_data", False):
        for coll in TREES:
            for owner in getattr(bpy.data, coll, ()):
                if getattr(owner, "node_tree", None) == block:
                    return f"{coll}|{owner.name}|node_tree|{_lib(owner)}"
        return ""
    for coll in DATA:
        if _find(coll, block.name, _lib(block)) == block:
            return f"{coll}|{block.name}||{_lib(block)}"
    return ""


def resolve(text):
    coll, _bar, rest = text.partition("|")
    parts = rest.rsplit("|", 2)
    if len(parts) != 3 or (coll not in DATA and coll not in TREES):
        return None
    name, sub, lib = parts
    block = _find(coll, name, lib)
    return getattr(block, sub, None) if block is not None and sub else block


def curves_for(block, path, index, whole=False):
    """The value's tracks: its own part, or every part with whole (or when the menu was opened on the vector itself)."""
    if block is None:
        return []
    out = [fc for fc in A.curves_of(block) if fc.data_path == path]
    if not whole and index is not None and index >= 0:
        out = [fc for fc in out if fc.array_index == index]
    return sorted(out, key=lambda fc: fc.array_index)


def _frames(curves):
    return sorted({kp.co.x for fc in curves for kp in fc.keyframe_points})


def next_frame(curves, now, forward):
    """The frame of the nearest key after (forward) or before now; None at the end."""
    frames = [f for f in _frames(curves) if (f > now + 1e-4 if forward else f < now - 1e-4)]
    if not frames:
        return None
    return min(frames) if forward else max(frames)


def delete(scene, curves, span):
    """Remove the value's keys in the span; how many went. A track left with no key goes too, as Blender does."""
    if span == "FRAME":
        a = b = scene.frame_current
    elif span == "PREVIEW":
        a, b = A.view_range(scene)
    else:
        a, b = float("-inf"), float("inf")
    n = 0
    A.new_token()
    for fc in curves:
        for kp in reversed(list(fc.keyframe_points)):
            if a - 0.5 <= kp.co.x <= b + 0.5:
                fc.keyframe_points.remove(kp, fast=True)
                n += 1
        fc.update()
    for fc in curves:
        if not len(fc.keyframe_points):
            _drop(fc)
    return n


def _drop(fc):
    for bag in _bags(fc.id_data):
        if fc in list(bag.fcurves):
            bag.fcurves.remove(fc)
            return


def _bags(action):
    """Where an action keeps its tracks: its slots' channel bags, or the action itself."""
    out = []
    for layer in getattr(action, "layers", ()):
        for strip in layer.strips:
            out.extend(getattr(strip, "channelbags", ()))
    if hasattr(action, "fcurves"):
        out.append(action)
    return out


# --- the menu -------------------------------------------------------------------------------------------------------------
class _OnValue:
    whole: bpy.props.BoolProperty(name="Whole Vector", description="Every part of the value (X, Y and Z), not only the "
                                  "one that was clicked", default=False, options={"SKIP_SAVE"})
    block: bpy.props.StringProperty(name="Data-Block", description="Whose value, written by the menu",
                                    options={"SKIP_SAVE", "HIDDEN"})
    path: bpy.props.StringProperty(name="Path", description="Which value, written by the menu", options={"SKIP_SAVE", "HIDDEN"})
    index: bpy.props.IntProperty(name="Part", description="Which part of the value, -1 for all of it", default=-1,
                                 options={"SKIP_SAVE", "HIDDEN"})

    def curves(self, context):
        found = (resolve(self.block), self.path, self.index) if self.path else target(context)
        return curves_for(*found, whole=self.whole) if found else []

    def invoke(self, context, event):
        if event.alt:
            self.whole = True
        return self.execute(context)


class BLENDA4D_OT_key_go(_OnValue, bpy.types.Operator):
    bl_idname = "blenda4d.key_go"
    bl_label = "Go to Key"
    bl_options = {"REGISTER"}
    forward: bpy.props.BoolProperty(name="Forward", default=True, options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, props):
        side = "next key after" if props.forward else "previous key before"
        part = "any part of this value" if props.whole else "this value"
        return f"Go to the {side} the current frame on {part}. Alt: on X, Y and Z together (Jump to Keyframe in Blender)"

    def execute(self, context):
        f = next_frame(self.curves(context), context.scene.frame_current, self.forward)
        if f is None:
            self.report({"INFO"}, "No key " + ("after" if self.forward else "before") + " this frame")
            return {"CANCELLED"}
        context.scene.frame_set(round(f))
        A.redraw()
        return {"FINISHED"}


class BLENDA4D_OT_key_delete(_OnValue, bpy.types.Operator):
    bl_idname = "blenda4d.key_delete"
    bl_label = "Delete Keys"
    bl_options = {"REGISTER", "UNDO"}
    span: bpy.props.EnumProperty(name="Which Keys", items=SPANS, default="FRAME", options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, props):
        which = {s[0]: s[2] for s in SPANS}.get(props.span, "")
        part = "every part of this value" if props.whole else "this value"
        return f"Delete keys of {part}: {which.lower()}. Alt: on X, Y and Z together (Delete Keyframes in Blender)"

    def execute(self, context):
        curves = self.curves(context)
        n = delete(context.scene, curves, self.span) if curves else 0
        if not n:
            self.report({"INFO"}, "No keys there")
            return {"CANCELLED"}
        A.update(context, [fc for fc in curves if fc.id_data is not None and len(fc.keyframe_points)])
        return {"FINISHED"}


class BLENDA4D_OT_key_track(_OnValue, bpy.types.Operator):
    bl_idname = "blenda4d.key_track"
    bl_label = "Show Track"
    bl_description = "Pick this value's track in the Timeline list and open its Track page. Alt: X, Y and Z together"
    bl_options = {"REGISTER"}

    def execute(self, context):
        from . import timeline_edit as E, timeline_pages as P
        curves = self.curves(context)
        if not curves:
            return {"CANCELLED"}
        fc = curves[0]
        ob = next((o for o in E.shown_objects(context) if any(c.as_pointer() == fc.as_pointer() for c in A.all_of(o))), None)
        E._picked.clear()
        if ob is not None:
            E._folded.discard(f"o:{ob.name}")
            for c in curves:
                E._picked.add(f"t:{ob.name}:{E.track_key(c)}")
        P.show("TRACK", fc)
        A.redraw()
        return {"FINISHED"}


def menu_items(found):
    """[(operator, label, icon, settings)] of the Keys section for a value; [] when it has no keys."""
    if not found or found[0] is None or not curves_for(*found, whole=True):
        return []
    block, path, index = found
    on = {"block": ref(block), "path": path, "index": index,
          "whole": index < 0 or not curves_for(block, path, index)}   # a vector, or a part with no keys of its own
    out = [(BLENDA4D_OT_key_go.bl_idname, "Previous Key", "PREV_KEYFRAME", dict(on, forward=False)),
           (BLENDA4D_OT_key_go.bl_idname, "Next Key", "NEXT_KEYFRAME", dict(on, forward=True)),
           (BLENDA4D_OT_key_track.bl_idname, "Show Track", "GRAPH", dict(on))]
    for span, label in (("FRAME", "Delete Key on This Frame"), ("PREVIEW", "Delete Keys in Preview Range"),
                        ("ALL", "Delete All Keys")):
        out.append((BLENDA4D_OT_key_delete.bl_idname, label, "X" if span == "FRAME" else "NONE", dict(on, span=span)))
    return out


def _section(menu, context):
    from . import keyrows
    if keyrows.on_row(context):
        return                                           # a key row's name or diamond: its Animation menu has these
    items = menu_items(target(context))
    if not items:
        return
    lay = menu.layout
    lay.separator()
    lay.label(text="Keys", icon="KEYFRAME")
    for idname, label, icon, settings in items:
        op = lay.operator(idname, text=label, icon=icon)
        for k, v in settings.items():
            setattr(op, k, v)


classes = (BLENDA4D_OT_key_go, BLENDA4D_OT_key_delete, BLENDA4D_OT_key_track)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.UI_MT_button_context_menu.append(_section)


def unregister():
    bpy.types.UI_MT_button_context_menu.remove(_section)
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
