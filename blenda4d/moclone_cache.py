# SPDX-License-Identifier: GPL-3.0-or-later
"""MoClone Cache: a Cloner, Matrix, Fracture, Voronoi Fracture, MoInstance, MoSpline or MoText keeps what its
effectors made, frame by frame, so playing and scrubbing read it instead of working the effectors out again.

The generator's Cache tab: the Cache switch puts Blender's own Bake node right after the effectors (a MoText with
effectors on several levels gets one per level); Bake fills them for the scene's frames (or a Start and End of its own)
and Clear empties them; after the last baked frame the result stays as it was on it. What is kept is every clone's
(or piece's, or letter's) place, turn, size, colour and visibility; what is drawn from those is worked out as live.
While nothing is baked the generator is live. The cache is packed into the .blend file (no folder on disk). A change
that rebuilds the generator's nodes (effectors added or taken away, other children) leaves the cache behind, since it
would no longer match: bake again. A generator with no effectors has nothing to cache."""
import bpy

from . import generators as G, kinds, moclone_fx as fx, moclone_fx_ui as ui

TAB = ("CACHE", "Cache")
NODE = "Blenda Cache"
DONE = "b4d_cache_done"          # [first frame, last frame] of the bake that filled the cache
IDS = "b4d_cache_ids"            # the bake ids it filled
KINDS = ("cloner", "matrix", "fracture", "voronoi", "moinstance", "mospline", "motext")


def _on(gen):
    return gen is not None and gen.get("b4d_type") in KINDS and getattr(gen, "b4d_cache_on", False)


# --- nodes ------------------------------------------------------------------------------------------------------------------
def effected_step(nodes, links, gen, geo):
    """After the effectors: a Bake node, the first named NODE, any more NODE 2, NODE 3..."""
    if not _on(gen):
        return geo
    n = sum(1 for nd in nodes if nd.bl_idname == "GeometryNodeBake" and nd.name.startswith(NODE))
    bake = nodes.new("GeometryNodeBake")
    bake.name = bake.label = NODE if n == 0 else f"{NODE} {n + 1}"
    if not len(bake.bake_items):                   # made from Python it has no items, only the empty socket
        bake.bake_items.new("GEOMETRY", "Geometry")
    links.new(geo, bake.inputs["Geometry"])
    return bake.outputs["Geometry"]


def signature(gen):
    """Only while it is on: generators without a cache keep their signature (and are not rebuilt)."""
    return ["cache"] if _on(gen) else []


def bakes_of(gen):
    """The generator's modifier and its bake entries (Blender's), [] while the Cache is off or nothing runs effectors."""
    mod = G.gen_mod(gen) if gen is not None else None
    if mod is None or mod.node_group is None:
        return None, []
    return mod, [b for b in mod.bakes if b.node is not None and b.node.name.startswith(NODE)]


def frames(gen, scene):
    return (scene.frame_start, scene.frame_end) if gen.b4d_cache_scene else (gen.b4d_cache_start, max(gen.b4d_cache_start, gen.b4d_cache_end))


def cached(gen):
    """(first, last) frame held in the cache, or None."""
    _mod, bks = bakes_of(gen)
    done, ids = gen.get(DONE), gen.get(IDS)
    if done is not None and len(done) == 3 and ids is None:      # saved before more than one Bake node: [id, first, last]
        ids, done = [done[0]], done[1:]
    if not bks or not done or ids is None or sorted(int(i) for i in ids) != sorted(b.bake_id for b in bks):
        return None
    return int(done[0]), int(done[1])


# --- operators -------------------------------------------------------------------------------------------------------------
class BLENDA4D_OT_cache_bake(bpy.types.Operator):
    bl_idname = "blenda4d.clone_cache_bake"
    bl_label = "Bake"
    bl_description = "Keep what the effectors make on every frame in the range (Bake node in Blender): playing reads it back"
    bl_options = {"REGISTER", "UNDO"}
    owner: bpy.props.StringProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        gen = bpy.data.objects.get(self.owner)
        if not _on(gen):
            return {"CANCELLED"}
        G.sync_all()                                       # the Bake nodes are in place before baking
        context.view_layer.update()
        mod, bks = bakes_of(gen)
        if not bks:
            self.report({"WARNING"}, "Nothing to cache: add an effector")
            return {"CANCELLED"}
        a, b = frames(gen, context.scene)
        now = context.scene.frame_current
        for bk in bks:
            bk.bake_mode, bk.bake_target = "ANIMATION", "PACKED"
            bk.use_custom_simulation_frame_range = True
            bk.frame_start, bk.frame_end = a, b
            r = bpy.ops.object.geometry_node_bake_single(session_uid=gen.session_uid, modifier_name=mod.name, bake_id=bk.bake_id)
            if "FINISHED" not in r:
                context.scene.frame_set(now)
                return {"CANCELLED"}
        context.scene.frame_set(now)
        gen[DONE] = [a, b]
        gen[IDS] = [bk.bake_id for bk in bks]
        return {"FINISHED"}


class BLENDA4D_OT_cache_clear(bpy.types.Operator):
    bl_idname = "blenda4d.clone_cache_clear"
    bl_label = "Clear"
    bl_description = "Empty the cache: the effectors are worked out live again"
    bl_options = {"REGISTER", "UNDO"}
    owner: bpy.props.StringProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        gen = bpy.data.objects.get(self.owner)
        mod, bks = bakes_of(gen)
        for bk in bks:
            bpy.ops.object.geometry_node_bake_delete_single(session_uid=gen.session_uid, modifier_name=mod.name, bake_id=bk.bake_id)
        if gen is not None:
            gen.pop(DONE, None)
            gen.pop(IDS, None)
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
    empty = gen.b4d_cache_on and not bakes_of(gen)[1]
    if empty:
        body.label(text="Nothing to cache: add an effector", icon="INFO")
    else:
        body.label(text=f"Cached: frames {have[0]} to {have[1]}" if have else "Not cached: the result is live",
                   icon="CHECKMARK" if have else "INFO")
    body.label(text="Kept inside the .blend file, which grows", icon="FILE_BLEND")
    row = body.row(align=True)
    row.enabled = gen.b4d_cache_on and not empty
    row.operator(BLENDA4D_OT_cache_bake.bl_idname, icon="REC").owner = gen.name
    row.operator(BLENDA4D_OT_cache_clear.bl_idname, icon="TRASH").owner = gen.name
    if have:
        body.label(text="After the last frame the result holds still", icon="BLANK1")
        body.label(text="Adding or taking away effectors or children clears it", icon="BLANK1")


# --- registration -----------------------------------------------------------------------------------------------------------
classes = (BLENDA4D_OT_cache_bake, BLENDA4D_OT_cache_clear)
HOOKS = ((fx.EFFECTED, effected_step), (fx.GEN_SIG, signature))
PROPS = ("b4d_cache_on", "b4d_cache_scene", "b4d_cache_start", "b4d_cache_end")


def register():
    for c in classes:
        bpy.utils.register_class(c)
    O, P = bpy.types.Object, bpy.props
    O.b4d_cache_on = P.BoolProperty(name="Cache", default=False, update=ui._restructure,
                                    description="Give the generator a cache for what its effectors make (live until baked)")
    O.b4d_cache_scene = P.BoolProperty(name="Scene Range", default=True, description="Bake the scene's frames")
    O.b4d_cache_start = P.IntProperty(name="Start", default=1, description="The first frame to bake")
    O.b4d_cache_end = P.IntProperty(name="End", default=250, description="The last frame to bake")
    for kind in KINDS:
        k = kinds.KINDS.get(kind)
        if k is None:
            continue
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
    for kind in KINDS:
        k = kinds.KINDS.get(kind)
        if k is None:
            continue
        if TAB in k["tabs"]:
            k["tabs"].remove(TAB)
        k["pages"].pop(TAB[0], None)
        k["titles"].pop(TAB[0], None)
    for name in PROPS:
        if hasattr(bpy.types.Object, name):
            delattr(bpy.types.Object, name)
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
