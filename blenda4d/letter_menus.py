# SPDX-License-Identifier: GPL-3.0-or-later
"""The Modeling menu (M): it opens at the pointer; a letter picks from it.

It works like the Display menu (N): click an item or press its letter. A name starts with its letter, which is what
makes Blender's menus answer to that key. Tools and commands the tools column has too come from there
(modeltools.py), so both show the same name and icon and dim for the same reason. With a whole polygon object
selected, picking a tool goes to its polygons with that tool, as in the tools column."""
import bpy

from . import menus, modeltools, topbar

# (letter, the tool or command in modeltools.py), or (letter, operator, name, icon, its properties);
# None: a line between
MODELING = (("A", "builtin.extrude_to_cursor"),
            ("E", "builtin.poly_build"),
            ("D", "mesh.edge_face_add"),
            ("B", "mesh.bridge_edge_loops"),
            None,
            ("S", "builtin.bevel"),
            ("T", "builtin.extrude_region"),
            ("Y", "builtin.extrude_along_normals"),
            ("W", "builtin.inset_faces"),
            None,
            ("K", "builtin.knife"),
            ("J", "builtin.bisect"),
            ("L", "builtin.loop_cut"),
            ("F", "mesh.subdivide", "Cut Edges", "MOD_SUBSURF", {}),
            ("M", "CONNECT", "Connect", "PARTICLE_PATH", {}),
            None,
            ("O", "SLIDE"),
            ("Z", "builtin.shrink_fatten"),
            ("C", "builtin.smooth"),
            ("G", "mesh.vertices_smooth", "Relax", "MOD_SMOOTH", {"factor": 0.5, "repeat": 2}),
            ("R", "transform.edge_crease", "Subdivision Weight", "MOD_SUBSURF", {}),
            ("I", "blenda4d.tb_soft", "Soft Selection", "PROP_ON", {}),
            None,
            ("Q", "mesh.merge:CENTER"),
            ("N", "mesh.dissolve_mode", "Dissolve", "X", {}),
            ("V", "mesh.edge_rotate", "Rotate Edge", "FILE_REFRESH", {}),
            ("H", "mesh.symmetrize", "Symmetrize", "MOD_MIRROR", {}))


def _selected(context):
    """How many points, edges and polygons are selected."""
    n = [0, 0, 0]
    for me in modeltools._meshes(context):
        for i, count in enumerate((me.total_vert_sel, me.total_edge_sel, me.total_face_sel)):
            n[i] += count
    return n


def operator_of(context, it):
    """The operator an item runs, where that depends on what is being worked on."""
    if it[1] == "CONNECT":                                  # edges are joined at their middles, points directly
        in_edges = context.mode == "EDIT_MESH" and context.tool_settings.mesh_select_mode[1]
        return "mesh.subdivide" if in_edges else "mesh.vert_connect_path"
    return it[1]


def usable(context, it):
    """Can this item do something with what is selected now?"""
    if len(it) == 2:
        return not modeltools.why_not(context, entry(context, it))
    op = operator_of(context, it)
    if op == "blenda4d.tb_soft":
        return True
    if context.mode != "EDIT_MESH":                         # a whole object: nothing on it is selected
        return False
    points, edges, _polygons = _selected(context)
    in_points = context.tool_settings.mesh_select_mode[0]
    if op == "mesh.vert_connect_path":
        return in_points and points > 1
    if op in {"mesh.edge_rotate", "mesh.subdivide", "transform.edge_crease"}:
        return edges > 0
    return points > 0


def entry(context, it):
    """The item's entry in the tools column. Slide moves points in Points, edges otherwise."""
    points = context.mode == "EDIT_MESH" and context.tool_settings.mesh_select_mode[0]
    which = it[1]
    if which == "SLIDE":
        which = "builtin.vertex_slide" if points else "builtin.edge_slide"
    return next(e for e in modeltools.all_entries() if e[1] == which)


class LetterMenu:
    ITEMS = ()

    @classmethod
    def poll(cls, context):
        return context.mode in {"OBJECT", "EDIT_MESH"}

    def draw(self, context):
        layout = self.layout
        for it in self.ITEMS:
            if it is None:
                layout.separator()
                continue
            row = layout.row()
            row.enabled = usable(context, it)
            if len(it) == 2:
                _kind, which, icon, name, _blender = entry(context, it)
                op, props = "blenda4d.model_tool", {"which": which}
                icon = icon if icon.startswith("ops.") else icon.upper()
            else:
                _key, _op, name, icon, props = it
                op = operator_of(context, it)
                if op == "blenda4d.tb_soft" and getattr(context.tool_settings, topbar._soft_attr(context)):
                    icon = "CHECKMARK"
            menus.draw_items(row, [(f"{it[0]}   {name}", op, props, icon)])      # icons as in the Mesh menu


class BLENDA4D_MT_modeling(LetterMenu, bpy.types.Menu):
    bl_idname = "BLENDA4D_MT_modeling"
    bl_label = "Modeling"
    ITEMS = MODELING


MENUS = {"M": BLENDA4D_MT_modeling}


def register():
    for cls in MENUS.values():
        bpy.utils.register_class(cls)


def unregister():
    for cls in MENUS.values():
        bpy.utils.unregister_class(cls)
