# SPDX-License-Identifier: GPL-3.0-or-later
"""MoClone Cache: a Cloner keeps its clones, frame by frame, so playing and scrubbing read them instead of working
the effectors out again.

The Cloner's Cache tab: the Cache switch puts Blender's own Bake node between the effectors and the clones; Bake fills
it for the scene's frames (or a Start and End of its own) and Clear empties it; after the last baked frame the clones
stay as they were on it. What is kept is every clone's place,
turn, size, colour and visibility; which child each clone shows and its material are worked out from those, as live.
While nothing is baked the clones are live. The cache is packed into the .blend file (no folder on disk). A change
that rebuilds the Cloner's nodes (effectors added or taken away, other children) leaves the cache behind, since it
would no longer match: bake again."""
import bpy

from . import generators as G, kinds, moclone_fx as fx, moclone_fx_ui as ui, moclone_nodes as mn

TAB = ("CACHE", "Cache")
NODE = "Blenda Cache"
DONE = "b4d_cache_done"          # [bake id, first frame, last frame] of the bake that filled the cache


def _on(gen):
    return gen is not None and gen.get("b4d_type") == "cloner" and getattr(gen, "b4d_cache_on", False)


# --- nodes ------------------------------------------------------------------------------------------------------------------
def points_step(nodes, links, o, geo):
    gen = bpy.data.objects.get(nodes.id_data.get("b4d_owner", ""))
    if not _on(gen):
        return geo
    bake = nodes.new("GeometryNodeBake")
    bake.name = bake.label = NODE
    if not len(bake.bake_items):                   # made from Python it has no items, only the empty socket
        bake.bake_items.new("GEOMETRY", "Geometry")
    links.new(geo, bake.inputs["Geometry"])
    return bake.outputs["Geometry"]


def signature(gen):
    """Only while it is on: Cloners without a cache keep their signature (and are not rebuilt)."""
    return ["cache"] if _on(gen) else []


def bake_of(gen):
    """The Cloner's bake entry (Blender's), or None while the Cache is off or the nodes are not built yet."""
    mod = G.gen_mod(gen) if gen is not None else None
    if mod is None or mod.node_group is None:
        return None, None
    return mod, next((b for b in mod.bakes if b.node is not None and b.node.name == NODE), None)


def frames(gen, scene):
    return (scene.frame_start, scene.frame_end) if gen.b4d_cache_scene else (gen.b4d_cache_start, max(gen.b4d_cache_start, gen.b4d_cache_end))


def cached(gen):
    """(first, last) frame held in the cache, or None."""
    _mod, bk = bake_of(gen)
    done = gen.get(DONE)
    if bk is None or not done or int(done[0]) != bk.bake_id:
        return None
    return int(done[1]), int(done[2])


# --- operators -------------------------------------------------------------------------------------------------------------
class BLENDA4D_OT_cache_bake(bpy.types.Operator):
    bl_idname = "blenda4d.clone_cache_bake"
    bl_label = "Bake"
    bl_description = "Keep the clones of every frame in the range (Bake node in Blender): playing reads them back"
    bl_options = {"REGISTER", "UNDO"}
    owner: bpy.props.StringProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        gen = bpy.data.objects.get(self.owner)
        if not _on(gen):
            return {"CANCELLED"}
        G.sync_all()                                       # the Bake node is in place before baking
        context.view_layer.update()
        mod, bk = bake_of(gen)
        if bk is None:
            self.report({"WARNING"}, "The Cloner's nodes are not ready: try again")
            return {"CANCELLED"}
        a, b = frames(gen, context.scene)
        bk.bake_mode, bk.bake_target = "ANIMATION", "PACKED"
        bk.use_custom_simulation_frame_range = True
        bk.frame_start, bk.frame_end = a, b
        now = context.scene.frame_current
        r = bpy.ops.object.geometry_node_bake_single(session_uid=gen.session_uid, modifier_name=mod.name, bake_id=bk.bake_id)
        context.scene.frame_set(now)
        if "FINISHED" not in r:
            return {"CANCELLED"}
        gen[DONE] = [bk.bake_id, a, b]
        return {"FINISHED"}


class BLENDA4D_OT_cache_clear(bpy.types.Operator):
    bl_idname = "blenda4d.clone_cache_clear"
    bl_label = "Clear"
    bl_description = "Empty the cache: the clones are worked out live again"
    bl_options = {"REGISTER", "UNDO"}
    owner: bpy.props.StringProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        gen = bpy.data.objects.get(self.owner)
        mod, bk = bake_of(gen)
        if bk is not None:
            bpy.ops.object.geometry_node_bake_delete_single(session_uid=gen.session_uid, modifier_name=mod.name, bake_id=bk.bake_id)
        if gen is not None:
            gen.pop(DONE, None)
            gen.update_tag()
        return {"FINISHED"}


# --- the tab ----------------------------------------------------------------------------------------------------------------
def page(col, gen):
    col.prop(gen, "b4d_cache_on")
    body = col.column()
    body.active = gen.b4d_cache_on
    body.prop(gen, "b4d_cache_scene")
    sub = body.column(align=True)
    sub.active = not gen.b4d_cache_scene
    sub.prop(gen, "b4d_cache_start")
    sub.prop(gen, "b4d_cache_end")
    body.separator()
    have = cached(gen)
    body.label(text=f"Cached: frames {have[0]} to {have[1]}" if have else "Not cached: the clones are live",
               icon="CHECKMARK" if have else "INFO")
    body.label(text="Kept inside the .blend file, which grows", icon="FILE_BLEND")
    row = body.row(align=True)
    row.enabled = gen.b4d_cache_on
    row.operator(BLENDA4D_OT_cache_bake.bl_idname, icon="REC").owner = gen.name
    row.operator(BLENDA4D_OT_cache_clear.bl_idname, icon="TRASH").owner = gen.name
    if have:
        body.label(text="After the last frame the clones hold still", icon="BLANK1")
        body.label(text="Adding or taking away effectors or children clears it", icon="BLANK1")


# --- registration -----------------------------------------------------------------------------------------------------------
classes = (BLENDA4D_OT_cache_bake, BLENDA4D_OT_cache_clear)
HOOKS = ((mn.POINT_STEPS, points_step), (fx.GEN_SIG, signature))
PROPS = ("b4d_cache_on", "b4d_cache_scene", "b4d_cache_start", "b4d_cache_end")


def register():
    for c in classes:
        bpy.utils.register_class(c)
    O, P = bpy.types.Object, bpy.props
    O.b4d_cache_on = P.BoolProperty(name="Cache", default=False, update=ui._restructure,
                                    description="Give the Cloner a cache for its clones (the clones stay live until baked)")
    O.b4d_cache_scene = P.BoolProperty(name="Scene Range", default=True, description="Bake the scene's frames")
    O.b4d_cache_start = P.IntProperty(name="Start", default=1, description="The first frame to bake")
    O.b4d_cache_end = P.IntProperty(name="End", default=250, description="The last frame to bake")
    k = kinds.KINDS.get("cloner")
    if k is not None:
        if TAB not in k["tabs"]:
            k["tabs"].append(TAB)
        k["pages"][TAB[0]] = page
        k["titles"][TAB[0]] = TAB[1]
    for lst, fn in HOOKS:
        if fn not in lst:
            lst.append(fn)


def unregister():
    for lst, fn in HOOKS:
        if fn in lst:
            lst.remove(fn)
    k = kinds.KINDS.get("cloner")
    if k is not None:
        if TAB in k["tabs"]:
            k["tabs"].remove(TAB)
        k["pages"].pop(TAB[0], None)
        k["titles"].pop(TAB[0], None)
    for name in PROPS:
        if hasattr(bpy.types.Object, name):
            delattr(bpy.types.Object, name)
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
