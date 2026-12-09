# SPDX-License-Identifier: GPL-3.0-or-later
"""Open and import binary 3D scene files (read-only; this add-on never writes them).

The menu wording is in MENU_LABEL / OPEN_LABEL so it can be changed in one place.
"""

bl_info = {
    "name": "Scene File Reader",
    "author": "Blenda 4D",
    "version": (1, 0, 0),
    "blender": (4, 2, 0),
    "location": "File > Import > Scene File (.c4d), File > Open Scene File (.c4d)",
    "description": "Opens binary 3D scene files: hierarchy, meshes, primitives, cameras, lights, materials, keys",
    "category": "Import-Export",
}

MENU_LABEL = "Scene File (.c4d)"
OPEN_LABEL = "Open Scene File (.c4d)\u2026"
FILE_GLOB = "*.c4d"

try:
    import bpy
    from bpy.props import FloatProperty, StringProperty
    from bpy_extras.io_utils import ImportHelper
except ImportError:  # allows the pure-Python reader to be used and tested outside Blender
    bpy = None


if bpy is not None:
    import os

    def _run(op, context, new_scene):
        from . import build, scene as S
        try:
            sc = S.load(op.filepath)
        except Exception as e:  # unreadable or unsupported file
            op.report({'ERROR'}, 'Could not read %s: %s' % (os.path.basename(op.filepath), e))
            return {'CANCELLED'}
        name = os.path.splitext(os.path.basename(op.filepath))[0]
        scn = context.scene
        if new_scene:
            scn = bpy.data.scenes.new(name)
            if context.window is not None:
                context.window.scene = scn
        b = build.Builder(sc, op.filepath, scale=op.scale, set_timing=new_scene, target_scene=scn)
        rep = b.build()
        txt = bpy.data.texts.new('Import report - ' + name)
        txt.write('File: %s\n%s\n' % (op.filepath, rep.text()))
        left = sum(rep.skipped.values())
        op.report({'INFO'}, 'Opened %s: %d objects; %d items left out (see text "%s")'
                  % (name, len(b.collection.all_objects), left, txt.name))
        return {'FINISHED'}

    class SCENEFILE_OT_import(bpy.types.Operator, ImportHelper):
        bl_idname = "scenefile.import_scene"
        bl_label = "Import " + MENU_LABEL
        bl_description = "Import a .c4d scene file into the current scene (read-only)"
        bl_options = {'REGISTER', 'UNDO'}
        filename_ext = ".c4d"
        filter_glob: StringProperty(default=FILE_GLOB, options={'HIDDEN'})
        scale: FloatProperty(name="Scale", default=0.01, min=1e-6, soft_max=10.0,
                             description="File units to scene units")

        def execute(self, context):
            return _run(self, context, new_scene=False)

    class SCENEFILE_OT_open(bpy.types.Operator, ImportHelper):
        bl_idname = "scenefile.open_scene"
        bl_label = OPEN_LABEL.rstrip('.\u2026')
        bl_description = "Open a .c4d scene file in a new scene (read-only)"
        bl_options = {'REGISTER', 'UNDO'}
        filename_ext = ".c4d"
        filter_glob: StringProperty(default=FILE_GLOB, options={'HIDDEN'})
        scale: FloatProperty(name="Scale", default=0.01, min=1e-6, soft_max=10.0,
                             description="File units to scene units")

        def execute(self, context):
            return _run(self, context, new_scene=True)

    def _menu_import(self, context):
        self.layout.operator(SCENEFILE_OT_import.bl_idname, text=MENU_LABEL)

    def _menu_open(self, context):
        self.layout.operator(SCENEFILE_OT_open.bl_idname, text=OPEN_LABEL)

    _classes = (SCENEFILE_OT_import, SCENEFILE_OT_open)

    def register():
        for c in _classes:
            bpy.utils.register_class(c)
        bpy.types.TOPBAR_MT_file_import.append(_menu_import)
        bpy.types.TOPBAR_MT_file.append(_menu_open)

    def unregister():
        bpy.types.TOPBAR_MT_file.remove(_menu_open)
        bpy.types.TOPBAR_MT_file_import.remove(_menu_import)
        for c in reversed(_classes):
            bpy.utils.unregister_class(c)
