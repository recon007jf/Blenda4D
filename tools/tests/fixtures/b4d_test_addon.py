# SPDX-License-Identifier: GPL-3.0-or-later
# A stand-in for an outside add-on, for tools/tests/addons_ui_ui.py: two items in Blender's Add menu, one of which
# needs a 3D viewport to run (as many real add-ons do), and a tab of its own in the viewport sidebar.
import bpy

bl_info = {"name": "B4D Test Addon", "blender": (5, 2, 0), "category": "Object"}


def _empty(context, name):
    ob = bpy.data.objects.new(name, None)
    context.collection.objects.link(ob)
    return ob


class OBJECT_OT_b4d_test_thing(bpy.types.Operator):
    bl_idname = "object.b4d_test_thing"
    bl_label = "Test Thing"

    def execute(self, context):
        _empty(context, "TestThing")
        return {"FINISHED"}


class OBJECT_OT_b4d_view_thing(bpy.types.Operator):
    bl_idname = "object.b4d_view_thing"
    bl_label = "View Thing"

    @classmethod
    def poll(cls, context):
        return context.area is not None and context.area.type == "VIEW_3D"

    def execute(self, context):
        _empty(context, "ViewThing")
        return {"FINISHED"}


class MYADDON_PT_sidebar(bpy.types.Panel):              # the add-on's own tab in the viewport sidebar
    bl_space_type, bl_region_type, bl_category, bl_label = "VIEW_3D", "UI", "Test Addon", "Test Addon"

    def draw(self, context):
        self.layout.operator(OBJECT_OT_b4d_test_thing.bl_idname)


def _menu(self, context):
    self.layout.operator(OBJECT_OT_b4d_test_thing.bl_idname)
    self.layout.operator(OBJECT_OT_b4d_view_thing.bl_idname)


def register():
    bpy.utils.register_class(OBJECT_OT_b4d_test_thing)
    bpy.utils.register_class(OBJECT_OT_b4d_view_thing)
    bpy.utils.register_class(MYADDON_PT_sidebar)
    bpy.types.VIEW3D_MT_add.append(_menu)


def unregister():
    bpy.types.VIEW3D_MT_add.remove(_menu)
    bpy.utils.unregister_class(MYADDON_PT_sidebar)
    bpy.utils.unregister_class(OBJECT_OT_b4d_view_thing)
    bpy.utils.unregister_class(OBJECT_OT_b4d_test_thing)
