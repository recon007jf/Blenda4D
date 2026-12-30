# SPDX-License-Identifier: GPL-3.0-or-later

bl_info = {
    "name": "Workflow Quad View",
    "author": "Custom Blender Add-on",
    "version": (7, 0, 0),
    "blender": (4, 2, 0),
    "location": "3D Viewport",
    "description": "Quad View switching with Middle Mouse",
    "category": "3D View",
}

import bpy


class VIEW3D_OT_workflow_QuadView(bpy.types.Operator):
    bl_idname = "view3d.workflow_quad_view"
    bl_label = "Workflow Quad View"
    bl_description = "Toggle Quad View using the viewport under the mouse"

    def invoke(self, context, event):
        area = context.area

        if area is None or area.type != 'VIEW_3D':
            return {'CANCELLED'}

        space = area.spaces.active

        # Single View -> Quad View
        if not space.region_quadviews:
            bpy.ops.screen.region_quadview()
            return {'FINISHED'}

        # Find the viewport under the mouse cursor
        selected_region = None

        for region in area.regions:
            if region.type != 'WINDOW':
                continue

            if (
                region.x <= event.mouse_x < region.x + region.width
                and region.y <= event.mouse_y < region.y + region.height
            ):
                selected_region = region
                break

        if selected_region is None:
            return {'CANCELLED'}

        rv3d = selected_region.data

        if rv3d is None:
            return {'CANCELLED'}

        # Save selected viewport state
        view_rotation = rv3d.view_rotation.copy()
        view_location = rv3d.view_location.copy()
        view_distance = rv3d.view_distance
        view_perspective = rv3d.view_perspective
        view_camera_zoom = rv3d.view_camera_zoom
        view_camera_offset = tuple(rv3d.view_camera_offset)

        # Exit Quad View
        bpy.ops.screen.region_quadview()

        # Restore selected viewport
        main_rv3d = space.region_3d

        main_rv3d.view_rotation = view_rotation
        main_rv3d.view_location = view_location
        main_rv3d.view_distance = view_distance
        main_rv3d.view_camera_zoom = view_camera_zoom
        main_rv3d.view_camera_offset = view_camera_offset

        # Restore projection mode
        if view_perspective == 'PERSP':
            main_rv3d.view_perspective = 'PERSP'
        elif view_perspective == 'CAMERA':
            main_rv3d.view_perspective = 'CAMERA'
        else:
            main_rv3d.view_perspective = 'ORTHO'

        area.tag_redraw()

        return {'FINISHED'}


addon_keymaps = []


def register():
    bpy.utils.register_class(VIEW3D_OT_workflow_QuadView)

    wm = bpy.context.window_manager
    kc = wm.keyconfigs.addon

    if kc:
        km = kc.keymaps.new(
            name='3D View',
            space_type='VIEW_3D'
        )

        kmi = km.keymap_items.new(
            VIEW3D_OT_workflow_QuadView.bl_idname,
            type='MIDDLEMOUSE',
            value='PRESS'
        )

        addon_keymaps.append((km, kmi))


def unregister():
    for km, kmi in addon_keymaps:
        km.keymap_items.remove(kmi)

    addon_keymaps.clear()

    bpy.utils.unregister_class(VIEW3D_OT_workflow_QuadView)


if __name__ == "__main__":
    register()
