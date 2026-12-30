# SPDX-License-Identifier: GPL-3.0-or-later
bl_info = {
    "name": "Workflow Cut Shortcuts",
    "author": "Custom Blender Add-on",
    "version": (1, 0, 0),
    "blender": (4, 2, 0),
    "location": "3D Viewport > Edit Mode",
    "description": "sequential K J, K K, and K L mesh cutting shortcuts",
    "category": "Mesh",
}

import bpy


class MESH_OT_workflow_cut_prefix(bpy.types.Operator):
    """Press K, then J (Bisect), K (Knife), or L (Loop Cut)."""

    bl_idname = "mesh.workflow_cut_prefix"
    bl_label = "Workflow Cut Shortcuts"
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        if context.mode != 'EDIT_MESH':
            return {'CANCELLED'}
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.value != 'PRESS':
            return {'RUNNING_MODAL'}

        if event.type in {'ESC', 'RIGHTMOUSE'}:
            return {'CANCELLED'}

        operations = {
            'J': bpy.ops.mesh.bisect,
            'K': bpy.ops.mesh.knife_tool,
            'L': bpy.ops.mesh.loopcut_slide,
        }
        operation = operations.get(event.type)
        if operation is None:
            return {'CANCELLED'}

        # Invoke the tool interactively, instead of performing an immediate cut.
        try:
            return operation('INVOKE_DEFAULT')
        except RuntimeError as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}


classes = (MESH_OT_workflow_cut_prefix,)
addon_keymaps = []


def register():
    for cls in classes:
        bpy.utils.register_class(cls)

    kc = bpy.context.window_manager.keyconfigs.addon
    if kc:
        km = kc.keymaps.new(name='Mesh', space_type='EMPTY')
        kmi = km.keymap_items.new('mesh.workflow_cut_prefix', 'K', 'PRESS')
        addon_keymaps.append((km, kmi))


def unregister():
    for km, kmi in addon_keymaps:
        km.keymap_items.remove(kmi)
    addon_keymaps.clear()
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)


if __name__ == '__main__':
    register()
