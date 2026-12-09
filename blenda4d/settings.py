# SPDX-License-Identifier: GPL-3.0-or-later
"""Add-on preferences: whether Blenda 4D's layout is on when Blender starts, whether it brings its key map, and its
interface style (Classic or Modern, style.py)."""
import bpy


class BLENDA4D_Prefs(bpy.types.AddonPreferences):
    bl_idname = __package__

    mode: bpy.props.BoolProperty(name="Start in Blenda 4D", default=True,
                                 description="Show Blenda 4D's layout when Blender starts")
    keys: bpy.props.BoolProperty(name="Use the Blenda 4D Key Map", default=True,
                                 description="Blenda 4D's layout switches to its own key map. Off: your key map stays",
                                 update=lambda self, context: _keys_changed(self))
    mm_filter: bpy.props.EnumProperty(
        name="Material Manager", default="HIGHLIGHT",
        description="What the Material Manager does with the materials of the selected objects",
        items=[("HIGHLIGHT", "Highlight Materials of Selected Objects",
                "Every material stays in the Material Manager; the ones the selected objects use are framed in white"),
               ("ONLY", "Show Only Materials of Selected Objects",
                "With objects selected, the Material Manager shows only their materials; with nothing selected, all of them")],
        update=lambda self, context: _mm_redraw())
    mm_delete_ask: bpy.props.BoolProperty(
        name="Ask Before Deleting Materials", default=True,
        description="Deleting materials in the Material Manager asks first. Off: they are deleted at once (Undo "
                    "brings them back)")
    om_collections: bpy.props.BoolProperty(
        name="Show Collections", default=True,
        description="Show your collections in the Object Manager, each as a row with its objects under it. Off: only "
                    "objects are listed, and collections are seen in Blender's Outliner. Collections Blenda 4D makes "
                    "for itself are never listed",
        update=lambda self, context: _om_collections_changed())
    new_camera_only: bpy.props.BoolProperty(
        name="New Scene: Camera Only", default=False,
        description="Every new scene starts with only a camera: no cube and no light. Off: a new scene starts with "
                    "a Cube, a light and a camera, as in Blender")
    style: bpy.props.EnumProperty(
        name="Interface Style", default="MODERN",
        description="How Blenda 4D looks. Only colours, roundness and pictures change: every button stays where it is",
        items=[("CLASSIC", "Classic", "Blenda 4D's look: square fields, checkboxes, tinted Blender icons"),
               ("MODERN", "Modern", "A rounder, flatter look with a steel-blue accent and switches (the default)")],
        update=lambda self, context: _style_changed())

    def draw(self, context):
        self.layout.prop(self, "mode")
        self.layout.prop(self, "keys")
        self.layout.prop(self, "mm_filter")
        self.layout.prop(self, "mm_delete_ask")
        self.layout.prop(self, "om_collections")
        self.layout.prop(self, "new_camera_only")
        self.layout.row().prop(self, "style", expand=True)
        from . import updates
        updates.draw_prefs(self.layout)


def _keys_changed(prefs):
    from . import keymap, switch
    if not prefs.keys:
        keymap._restore_keys()
    elif switch.is_on():
        keymap._use_blenda_keys()


def _mm_redraw():
    try:
        from . import matman
        matman._tag_redraw()
    except Exception:
        pass


def _om_collections_changed():
    from . import nothing_hidden
    for sc in bpy.data.scenes:
        try:
            nothing_hidden.sync(sc)
        except Exception as e:
            print("Blenda 4D: could not refresh the Object Manager", e)
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            a.tag_redraw()


def _style_changed():
    from . import style
    style.apply()


def get():
    return bpy.context.preferences.addons[__package__].preferences


def register():
    bpy.utils.register_class(BLENDA4D_Prefs)


def unregister():
    bpy.utils.unregister_class(BLENDA4D_Prefs)
