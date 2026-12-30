# SPDX-License-Identifier: GPL-3.0-or-later
bl_info = {
    "name": "Workflow Snap Shortcuts",
    "author": "Custom Blender Add-on",
    "version": (2, 0, 0),
    "blender": (4, 2, 0),
    "location": "3D Viewport: P / Shift+S",
    "description": "P opens Blender's native snapping settings; Shift+S toggles snapping",
    "category": "3D View",
}

import bpy


class VIEW3D_OT_workflow_snap_toggle(bpy.types.Operator):
    bl_idname = "view3d.workflow_snap_toggle"
    bl_label = "Toggle Snapping"
    bl_description = "Enable/disable snapping without changing snap targets"
    bl_options = {'REGISTER'}

    def execute(self, context):
        settings = context.scene.tool_settings
        settings.use_snap = not settings.use_snap
        return {'FINISHED'}


class VIEW3D_OT_workflow_native_snap_popup(bpy.types.Operator):
    bl_idname = "view3d.workflow_native_snap_popup"
    bl_label = "Blender Snapping Settings"
    bl_description = "Open Blender's built-in snapping settings popup"

    def invoke(self, context, event):
        if context.area is None or context.area.type != 'VIEW_3D':
            return {'CANCELLED'}
        # This is Blender's own snapping popover panel, also used by
        # the arrow next to the magnet in the 3D View header.
        try:
            return bpy.ops.wm.call_panel('INVOKE_DEFAULT', name="VIEW3D_PT_snapping")
        except (RuntimeError, TypeError) as exc:
            self.report({'ERROR'}, f"Could not open native Snap panel: {exc}")
            return {'CANCELLED'}


CLASSES = (VIEW3D_OT_workflow_snap_toggle, VIEW3D_OT_workflow_native_snap_popup)
addon_keymaps = []


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    kc = bpy.context.window_manager.keyconfigs.addon
    if kc:
        km = kc.keymaps.new(name='3D View', space_type='VIEW_3D')
        addon_keymaps.append((km, km.keymap_items.new(
            VIEW3D_OT_workflow_native_snap_popup.bl_idname, 'P', 'PRESS')))
        addon_keymaps.append((km, km.keymap_items.new(
            VIEW3D_OT_workflow_snap_toggle.bl_idname, 'S', 'PRESS', shift=True)))


def unregister():
    for km, kmi in addon_keymaps:
        km.keymap_items.remove(kmi)
    addon_keymaps.clear()
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)


if __name__ == '__main__':
    register()
