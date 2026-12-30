# SPDX-License-Identifier: GPL-3.0-or-later
bl_info = {
    "name": "Workflow Modeling Shortcuts",
    "author": "Custom Blender Add-on",
    "version": (1, 0, 0),
    "blender": (4, 2, 0),
    "location": "3D Viewport > Mesh Edit Mode",
    "description": "U then A/B/F/I/L/M/O/P/R/S/U/Y/Z shortcuts",
    "category": "Mesh",
}

import bpy


class MESH_OT_workflow_modeling_prefix(bpy.types.Operator):
    """Press U, then a modeling command letter."""

    bl_idname = "mesh.workflow_modeling_prefix"
    bl_label = "Workflow Modeling Shortcuts"
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        if context.mode != 'EDIT_MESH':
            return {'CANCELLED'}
        context.window_manager.modal_handler_add(self)
        context.area.header_text_set("Workflow U: A Normals | B Ring | F Fill | I Invert | L Loop | M Path | O Optimize | P Split | R Reverse | S Subdivide | U Untriangulate | Y Grow | Z Melt")
        return {'RUNNING_MODAL'}

    def _finish(self, context):
        if context.area:
            context.area.header_text_set(None)

    def modal(self, context, event):
        if event.value != 'PRESS':
            return {'RUNNING_MODAL'}

        if event.type in {'ESC', 'RIGHTMOUSE'}:
            self._finish(context)
            return {'CANCELLED'}

        # U + second letter.  Operations act on the current mesh selection.
        commands = {
            'A': (bpy.ops.mesh.normals_make_consistent, {'inside': False}),
            'B': (bpy.ops.mesh.loop_multi_select, {'ring': True}),
            'F': (bpy.ops.mesh.edge_face_add, {}),
            'I': (bpy.ops.mesh.select_all, {'action': 'INVERT'}),
            'L': (bpy.ops.mesh.loop_multi_select, {'ring': False}),
            'M': (bpy.ops.mesh.shortest_path_select, {}),
            'O': (bpy.ops.mesh.remove_doubles, {}),
            'P': (bpy.ops.mesh.split, {}),
            'R': (bpy.ops.mesh.flip_normals, {}),
            'S': (bpy.ops.mesh.subdivide, {}),
            'U': (bpy.ops.mesh.tris_convert_to_quads, {}),
            'Y': (bpy.ops.mesh.select_more, {}),
            'Z': (bpy.ops.mesh.dissolve_mode, {}),
        }
        self._finish(context)
        if event.type not in commands:
            return {'CANCELLED'}

        operation, kwargs = commands[event.type]
        try:
            # Path selection needs a target under the cursor; other operations
            # run immediately on the selected geometry.
            if event.type == 'M':
                operation('INVOKE_DEFAULT', **kwargs)
            else:
                operation('EXEC_DEFAULT', **kwargs)
        except (RuntimeError, TypeError, AttributeError) as exc:
            self.report({'WARNING'}, "Workflow U shortcut: " + str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


addon_keymaps = []


def register():
    bpy.utils.register_class(MESH_OT_workflow_modeling_prefix)
    kc = bpy.context.window_manager.keyconfigs.addon
    if kc:
        km = kc.keymaps.new(name='Mesh', space_type='EMPTY')
        kmi = km.keymap_items.new('mesh.workflow_modeling_prefix', 'U', 'PRESS')
        addon_keymaps.append((km, kmi))


def unregister():
    for km, kmi in addon_keymaps:
        km.keymap_items.remove(kmi)
    addon_keymaps.clear()
    bpy.utils.unregister_class(MESH_OT_workflow_modeling_prefix)


if __name__ == '__main__':
    register()
