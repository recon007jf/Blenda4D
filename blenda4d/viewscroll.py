# SPDX-License-Identifier: GPL-3.0-or-later
"""The wheel moves the view up and down, with Shift left and right (the keys are in the key map preset). One command for
each way: the key map is loaded before the add-on's commands are there, and would lose a property."""
import bpy


class _Step:
    bl_options = {"INTERNAL"}

    @classmethod
    def poll(cls, context):
        return context.area is not None and context.area.type == "VIEW_3D"

    def invoke(self, context, event):
        for _step in range(max(1, round(context.preferences.system.ui_scale))):       # Blender's step is in pixels
            bpy.ops.view3d.view_pan("INVOKE_DEFAULT", type=self.way)
        return {"FINISHED"}


class BLENDA4D_OT_scroll_up(_Step, bpy.types.Operator):
    bl_idname = "blenda4d.scroll_up"
    bl_label = "Scroll View Up"
    bl_description = "Move the view up one step"
    way = "PANUP"


class BLENDA4D_OT_scroll_down(_Step, bpy.types.Operator):
    bl_idname = "blenda4d.scroll_down"
    bl_label = "Scroll View Down"
    bl_description = "Move the view down one step"
    way = "PANDOWN"


class BLENDA4D_OT_scroll_left(_Step, bpy.types.Operator):
    bl_idname = "blenda4d.scroll_left"
    bl_label = "Scroll View Left"
    bl_description = "Move the view left one step"
    way = "PANLEFT"


class BLENDA4D_OT_scroll_right(_Step, bpy.types.Operator):
    bl_idname = "blenda4d.scroll_right"
    bl_label = "Scroll View Right"
    bl_description = "Move the view right one step"
    way = "PANRIGHT"


classes = (BLENDA4D_OT_scroll_up, BLENDA4D_OT_scroll_down, BLENDA4D_OT_scroll_left, BLENDA4D_OT_scroll_right)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
