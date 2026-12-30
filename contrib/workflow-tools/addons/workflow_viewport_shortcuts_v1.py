# SPDX-License-Identifier: GPL-3.0-or-later
bl_info = {
    "name": "Workflow Viewport Shortcuts",
    "author": "Custom Blender Add-on",
    "version": (1, 0, 0),
    "blender": (4, 2, 0),
    "location": "3D Viewport: N then A / B / Q",
    "description": "viewport shortcuts for shading, wire overlay and gray material override",
    "category": "3D View",
}

import bpy

addon_keymaps = []
_previous_shading = {}


def viewport_space(context):
    area = context.area
    if area is None or area.type != 'VIEW_3D':
        return None
    return area.spaces.active


class VIEW3D_OT_workflow_shortcut_sequence(bpy.types.Operator):
    bl_idname = "view3d.workflow_shortcut_sequence"
    bl_label = "Workflow Viewport Shortcut (N + Key)"
    bl_description = "Press A, B, or Q after N; Esc cancels"
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        if viewport_space(context) is None:
            return {'CANCELLED'}
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.value != 'PRESS':
            return {'RUNNING_MODAL'}
        if event.type in {'ESC', 'RIGHTMOUSE'}:
            return {'CANCELLED'}
        space = viewport_space(context)
        if space is None:
            return {'CANCELLED'}
        shading = space.shading
        overlay = space.overlay
        if event.type == 'A':
            shading.type = 'SOLID'
            overlay.show_overlays = True
            overlay.show_wireframes = False
        elif event.type == 'B':
            shading.type = 'SOLID'
            overlay.show_overlays = True
            overlay.show_wireframes = True
            overlay.wireframe_threshold = 1.0
        elif event.type == 'Q':
            # Per viewport toggle: previous material appearance <-> uniform gray.
            key = space.as_pointer()
            if key in _previous_shading:
                old_type, old_color_type, old_single_color = _previous_shading.pop(key)
                shading.type = old_type
                shading.color_type = old_color_type
                shading.single_color = old_single_color
            else:
                _previous_shading[key] = (
                    shading.type,
                    shading.color_type,
                    tuple(shading.single_color),
                )
                shading.type = 'SOLID'
                shading.color_type = 'SINGLE'
                shading.single_color = (0.65, 0.65, 0.65)
        else:
            return {'CANCELLED'}
        context.area.tag_redraw()
        return {'FINISHED'}


classes = (VIEW3D_OT_workflow_shortcut_sequence,)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    kc = bpy.context.window_manager.keyconfigs.addon
    if kc:
        km = kc.keymaps.new(name='3D View', space_type='VIEW_3D')
        kmi = km.keymap_items.new('view3d.workflow_shortcut_sequence', 'N', 'PRESS')
        addon_keymaps.append((km, kmi))


def unregister():
    for km, kmi in addon_keymaps:
        km.keymap_items.remove(kmi)
    addon_keymaps.clear()
    _previous_shading.clear()
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)


if __name__ == '__main__':
    register()
