# SPDX-License-Identifier: GPL-3.0-or-later
"""Nothing hidden: what plain Blender put on an object shows in Blenda's Object Manager, and nothing in the file is
rewritten to show it.

Modifiers. Every modifier Blenda did not make itself gets a row, a stand-in (a small Empty marked b4d_type "nh_...")
whose Attribute Manager page edits the modifier's own settings. As bevel.py does for Bevel, the stand-ins are made
while Blenda mode is on and removed when it goes off and before a file is saved, so they never reach the file.
- A modifier that makes new geometry (Subdivision Surface, Symmetry, Array, Boole, Extrude, Lathe, Reduce Polygons,
  Remesh, Geometry Nodes, ...) shows as a row ABOVE its object, the object nested under it; several nest in stack
  order, the first in the stack nearest the object. The object is not really put under the row: only the Object
  Manager shows it there (managers.OM_TREE), so its parent in the file never changes.
- A modifier that bends what it gets (Bend, Displacer, Smooth, FFD, Skin, ...) shows as a row under the object, or
  under the generator row it comes after in the stack (it deforms that generator's result).
Working with a row works on the modifier: the check switches it on and off in the views and in renders, renaming
the row renames it, deleting the row removes it, dragging rows reorders the stack, and dragging the object out from
under its generator rows removes those modifiers.

Tags. Constraints Blenda did not make show as tags (Target for the tracking ones, Align to Spline for Follow Path,
Blender's own name for the rest); vertex groups as Vertex Map tags and colour attributes as Vertex Color tags. Each
tag's page edits the real thing, and Remove Tag removes it. Particle systems are modifiers, so they show as Emitter
(or Hair) rows with a page for the main emission settings."""
import bpy

from . import kinds

PREFIX = "nh_"                       # b4d_type of a stand-in row: nh_<modifier type> (nh_simple_deform_bend, ...)
HOST = "b4d_nh_host"                 # the row's object
UID = "b4d_nh_uid"                   # the modifier's persistent id on that object
NAME = "b4d_nh_name"                 # the row's name as last set (a different name: renamed in the Object Manager)
MNAME = "b4d_nh_mod"                 # the modifier's name as last seen
ON = "b4d_nh_on"                     # the check as last applied to the modifier
ORDER = 2e9                          # rows under an object come after its own children

# modifiers that make new geometry: a row above the object (C4D's generators)
GENERATE = {"ARRAY", "BOOLEAN", "BUILD", "DECIMATE", "EDGE_SPLIT", "NODES", "MASK", "MIRROR", "MESH_TO_VOLUME",
            "REMESH", "SCREW", "SKIN", "SOLIDIFY", "SUBSURF", "TRIANGULATE", "VOLUME_TO_MESH", "WELD", "WIREFRAME",
            "OCEAN", "EXPLODE", "PARTICLE_INSTANCE"}
# shown another way already: Bevel rows (bevel.py), the Cloth, Cloth Collider and Sculpt tags (om_menu.py), the Fluid
# Flow / Fluid Effector tags and the Fluid Domain object (fluids.py; Joseph Dec 4: the emitter is a tag on its object)
ELSEWHERE = {"BEVEL", "CLOTH", "COLLISION", "MULTIRES", "FLUID"}
NAMES = {"SUBSURF": "Subdivision Surface", "MIRROR": "Symmetry", "ARRAY": "Array", "BOOLEAN": "Boole",
         "SOLIDIFY": "Extrude", "SCREW": "Lathe", "DECIMATE": "Reduce Polygons", "REMESH": "Remesh",
         "DISPLACE": "Displacer", "SMOOTH": "Smooth", "CORRECTIVE_SMOOTH": "Smooth", "LAPLACIANSMOOTH": "Smooth",
         "SHRINKWRAP": "Shrink Wrap", "CAST": "Spherify", "LATTICE": "FFD", "ARMATURE": "Skin", "WAVE": "Wave",
         "PARTICLE_SYSTEM": "Emitter"}
BENDS = {"BEND": "Bend", "TWIST": "Twist", "TAPER": "Taper", "STRETCH": "Squash and Stretch"}

_known = {}                          # scene session_uid -> {(object session_uid, modifier id)} with a row at the last look
_tree = {}                           # row or object name -> (name of the row it shows under or "", name it sorts as or "")
_busy = [False]
_undoing = [False]


def is_row(ob):
    return ob is not None and str(ob.get("b4d_type", "")).startswith(PREFIX)


def _blender_name(mtype):
    try:
        return bpy.types.Modifier.bl_rna.properties["type"].enum_items[mtype].name
    except KeyError:
        return mtype.title()


def _blender_icon(mtype):
    try:
        return bpy.types.Modifier.bl_rna.properties["type"].enum_items[mtype].icon
    except KeyError:
        return "MODIFIER"


def kind_key(m):
    k = PREFIX + m.type.lower()
    if m.type == "SIMPLE_DEFORM":
        k += "_" + m.deform_method.lower()
    if m.type == "PARTICLE_SYSTEM" and m.particle_system.settings is not None and m.particle_system.settings.type == "HAIR":
        k += "_hair"
    return k


def _shown_as_tag(m):
    """Is this the modifier a tag of more_tags.py stands for (Boolean, Delta Mush, Point Cache: C4D has them as tags,
    Joseph, Dec 3)? Asked each time, so it holds whichever of the two modules registered first."""
    import sys
    mt = sys.modules.get(__package__ + ".more_tags")
    if mt is None:
        try:
            from . import more_tags as mt
        except ImportError:
            return False
    listed = getattr(mt, "tag_mods", None)          # every modifier its tags show, one tag each (Dec 4)
    if listed is not None:
        try:
            return m in listed(m.id_data)
        except (KeyError, AttributeError, TypeError):
            return m.type in set(getattr(mt, "MOD_TYPES", {}).values())     # can't tell: never twice
    finder = getattr(mt, "mod", None)
    types = getattr(mt, "MOD_TYPES", {})
    if finder is None or m.type not in set(types.values()):
        return False
    ob = m.id_data
    for key, t in types.items():
        if t == m.type:
            try:
                if finder(ob, key) == m:
                    return True
            except (KeyError, AttributeError, TypeError):
                return True                    # can't tell: a tag may show it, so no row (never twice)
    return False


def ours(m):
    """Is this a modifier Blenda made, or one shown some other way?"""
    if m.name.startswith(("Blenda", "B4D ", "b4d")) or m.type in ELSEWHERE:
        return True
    if m.type == "NODES" and m.node_group is not None:
        n = m.node_group.name
        if n.startswith("Blenda ") or "Smooth by Angle" in n:      # Blenda's engines; the Phong tag
            return True
    return _shown_as_tag(m)


def modifier(row):
    h = row.get(HOST) if row is not None else None
    if not isinstance(h, bpy.types.Object):
        return None
    uid = row.get(UID)
    return next((m for m in h.modifiers if m.persistent_uid == uid), None)


def host(row):
    h = row.get(HOST) if row is not None else None
    return h if isinstance(h, bpy.types.Object) else None


def generates(m):
    return m.type in GENERATE


# --- the Object Manager tree ---------------------------------------------------------------------------------------
def _om_tree(ob):
    t = _tree.get(ob.name)
    if t is None:
        return None
    return (bpy.data.objects.get(t[0]) if t[0] else None, bpy.data.objects.get(t[1]) if t[1] else None)


def _shown_parent(ob):
    from . import managers
    return managers.om_parent(ob)


def _real(parent):
    """A real object to put things under when they are dropped into a stand-in row: what that row shows under."""
    seen = 0
    while parent is not None and is_row(parent) and seen < 64:
        parent = _shown_parent(parent)
        seen += 1
    return parent


def _gens_over(ob):
    """The generator rows an object shows under, nearest first."""
    out = []
    p = _shown_parent(ob)
    while p is not None and is_row(p) and host(p) == ob:
        out.append(p)
        p = _shown_parent(p)
    return out


def _move(h, m, anchor=None, after=False, index=None):
    """Move modifier m in h's stack: next to anchor (before it, or after it), or to a stack index."""
    rest = [x for x in h.modifiers if x != m]
    if anchor is not None:
        i = rest.index(anchor) + (1 if after else 0)
    else:
        i = len(rest) if index is None else max(0, min(index, len(rest)))
    cur = list(h.modifiers).index(m)
    if cur != i:
        try:
            h.modifiers.move(cur, i)
        except (RuntimeError, TypeError, ValueError):
            pass
    from . import managers
    managers.apply_switch(h)                       # a switched-off object's empty-output step stays last


_SKIP_COPY = {"rna_type", "name", "type", "persistent_uid", "is_override_data", "show_expanded", "is_active",
              "execution_time"}


def _copy_to(m, ob):
    """A copy of modifier m on another object, settings and all; None when it cannot go there."""
    if m.type in {"PARTICLE_SYSTEM", "FLUID", "DYNAMIC_PAINT", "SOFT_BODY", "SURFACE", "OCEAN"}:
        return None
    try:
        n = ob.modifiers.new(m.name, m.type)
    except (RuntimeError, TypeError):
        return None
    if n is None:
        return None
    for p in m.bl_rna.properties:
        if p.is_readonly or p.identifier in _SKIP_COPY or p.type == "COLLECTION":
            continue
        try:
            setattr(n, p.identifier, getattr(m, p.identifier))
        except (AttributeError, TypeError, ValueError, RuntimeError):
            pass
    if m.type == "NODES":
        for k in m.keys():
            try:
                n[k] = m[k]
            except (TypeError, ValueError):
                pass
    return n


def _drop_row(r, parent, before, after):
    """A row let go in the Object Manager: within its object's rows the stack is reordered; INTO another object the
    modifier moves there."""
    h, m = host(r), modifier(r)
    if h is None or m is None:
        return
    ref = before if before is not None else after
    mode = "BEFORE" if before is not None else "AFTER" if after is not None else "INTO"
    t = ref if ref is not None else parent
    own = (lambda o: o is not None and is_row(o) and host(o) == h)
    if t is not h and not own(t):
        if mode == "INTO" and t is not None and not is_row(t) and hasattr(t, "modifiers") and t.type in {"MESH", "CURVE", "FONT", "SURFACE", "LATTICE"}:
            if _copy_to(m, t) is not None:
                h.modifiers.remove(m)
        return
    tm = modifier(t) if own(t) else None
    gens = [x for x in h.modifiers if x != m and not ours(x) and generates(x)]
    if generates(m):
        if t is h:
            _move(h, m, gens[0]) if gens else _move(h, m)
        elif mode == "INTO":
            _move(h, m, tm)                            # inside that row: before it in the stack
        else:
            _move(h, m, tm, after=True)                # beside it: around it
        return
    if t is h:
        if mode == "INTO":
            _move(h, m, gens[0]) if gens else None    # deforms the object itself, before any generator
        elif gens:
            _move(h, m, gens[0], after=True)          # beside the object, inside its first generator
        return
    if generates(tm):
        if mode == "INTO":
            _move(h, m, tm, after=True)                # deforms that generator's result
            return
        box = _shown_parent(t)                         # beside a generator row: at that row's level
        bm = modifier(box) if own(box) else None
        _move(h, m, bm, after=True) if bm is not None else _move(h, m)
        return
    _move(h, m, tm, after=mode != "BEFORE")


def _place(objs, parent, before, after):
    """managers.place hook: rows and the objects under generator rows are taken care of here; a real object is never
    put under a stand-in (the stand-in leaves the file at the next save)."""
    from . import managers
    objs = _place_colls(objs, parent, before, after)
    left = []
    for o in objs:
        if is_row(o):
            _drop_row(o, parent, before, after)
            continue
        gens = _gens_over(o)
        if gens:                                       # out from under its generators: they go
            for g in gens:
                m = modifier(g)
                if m is not None:
                    o.modifiers.remove(m)
        left.append(o)
    if left and parent is not None and is_row(parent):
        real = _real(parent)
        managers.place(left, real, before=before if before is not None and not is_row(before) else None,
                       after=after if after is not None and not is_row(after) else None)
        return []
    if left and (is_row(before) or is_row(after)):
        managers.place(left, parent)
        return []
    return left


# --- keeping rows and modifiers in step ------------------------------------------------------------------------------
def _new_row(scene, h, m):
    r = bpy.data.objects.new(m.name, None)
    r.empty_display_type = "PLAIN_AXES"
    r.empty_display_size = 0.0                         # nothing of its own to see: the modifier shows on the object
    scene.collection.objects.link(r)                  # the scene's own collection: never excluded with the object's
    r.parent = h
    r[HOST] = h
    r[UID] = m.persistent_uid
    r["b4d_type"] = kind_key(m)
    r[NAME] = r.name
    r[MNAME] = m.name
    return r


def _keep(r, h, m, i, generator):
    if r.parent != h:
        r.parent = h
        r.matrix_parent_inverse.identity()
    k = kind_key(m)
    if r.get("b4d_type") != k:
        r["b4d_type"] = k
    if r.name != r.get(NAME):                          # renamed in the Object Manager: so is the modifier
        m.name = r.name
        r[NAME], r[MNAME] = r.name, m.name
    elif m.name != r.get(MNAME):                       # renamed some other way (an undo)
        r.name = m.name
        r[NAME], r[MNAME] = r.name, m.name
    on = bool(r.get("_b4d_enabled", True))
    mod_on = bool(m.show_viewport or m.show_render)
    last = r.get(ON)
    if last is None:                                   # a new row: the modifier's own state
        on = mod_on
    elif bool(last) != on:                             # the check was clicked
        if m.show_viewport != on:
            m.show_viewport = on
        if m.show_render != on:
            m.show_render = on
    elif mod_on != on:
        on = mod_on
    if bool(r.get("_b4d_enabled", True)) != on:
        r["_b4d_enabled"] = on
    if r.get(ON) != on:
        r[ON] = on
    _show_dots(r, m)
    want = None if generator else ORDER + i
    if want is not None and r.get("b4d_om_order") != want:
        r["b4d_om_order"] = want


def sync(scene):
    if not hasattr(scene, "objects") or _undoing[0]:
        return
    stray = [o for o in bpy.data.objects if is_row(o) and o.users == 0]
    if stray:                                          # left in no scene (an undo brings one back unlinked): it goes,
        bpy.data.batch_remove(stray)                   # so its name is free for the row that stands in for it
    objs = list(scene.objects)
    rows = [o for o in objs if is_row(o) and not is_coll_row(o)]
    by_uid = {o.session_uid: o for o in objs}
    have, doomed = {}, []
    for r in rows:
        h, m = host(r), modifier(r)
        key = (h.session_uid, r.get(UID)) if h is not None else None
        if h is None or by_uid.get(h.session_uid) is not h or m is None or ours(m) or key in have:
            doomed.append(r)                           # its object or modifier is gone, or it is a copy of a row
            continue
        have[key] = r
    known = _known.setdefault(scene.session_uid, set())
    for key in known - set(have):                      # a row deleted since the last look: its modifier goes too
        h = by_uid.get(key[0])
        m = next((x for x in h.modifiers if x.persistent_uid == key[1]), None) if h is not None else None
        if m is not None and not ours(m):
            h.modifiers.remove(m)
    if doomed:
        bpy.data.batch_remove(doomed)
        objs = list(scene.objects)
    for o in [o for o in objs if o.parent is not None and is_row(o.parent) and not is_row(o)]:
        mw = o.matrix_world.copy()                     # never under a stand-in: it leaves the file at a save
        o.parent = host(o.parent)                      # (a collection row has no host: the object goes to the top)
        o.matrix_parent_inverse.identity()
        o.matrix_world = mw
    known.clear()
    tree = {}
    for h in objs:
        if is_row(h) or not getattr(h, "modifiers", None):
            continue
        box, gens = h, []
        for i, m in enumerate(h.modifiers):
            if ours(m):
                continue
            key = (h.session_uid, m.persistent_uid)
            r = have.get(key) or _new_row(scene, h, m)
            g = generates(m)
            _keep(r, h, m, i, g)
            known.add(key)
            if g:
                gens.append(r)
                box = r
            else:
                tree[r.name] = (box.name, "")
        if gens:
            tree[h.name] = (gens[0].name, "")
            for a, b in zip(gens, gens[1:]):
                tree[a.name] = (b.name, h.name)
            tree[gens[-1].name] = (h.parent.name if h.parent is not None else "", h.name)
    _sync_colls(scene, tree)
    _tree.clear()
    _tree.update(tree)
    _sync_tags(scene)


def remove_rows(scene=None):
    """The rows go (Blenda off, a file about to be saved); the modifiers stay."""
    for sc in ([scene] if scene is not None else bpy.data.scenes):
        if not hasattr(sc, "objects"):
            continue
        gone = [o for o in sc.objects if is_row(o)]
        for o in [o for o in sc.objects if o.parent is not None and is_row(o.parent) and not is_row(o)]:
            mw = o.matrix_world.copy()
            o.parent = host(o.parent)
            o.matrix_world = mw
        if gone:
            bpy.data.batch_remove(gone)
        _known.pop(sc.session_uid, None)
        _known_coll.pop(sc.session_uid, None)
    _tree.clear()


def _guarded(fn):
    def run(*args):
        if _busy[0]:
            return
        _busy[0] = True
        try:
            fn(*args)
        except Exception:
            import traceback
            traceback.print_exc()
        finally:
            _busy[0] = False
    return run


_in_save = [False]                   # between save_pre and save_post: no rows may come back before the file is written


@bpy.app.handlers.persistent
def _on_update(scene, depsgraph=None):
    if not _in_save[0]:
        _guarded(sync)(scene)


_saving = {}


def _row_key(o):
    h = host(o)
    return (h.name if h else "", o.get(UID))


@bpy.app.handlers.persistent
def _before_save(*_args):
    ctx = bpy.context
    act = ctx.view_layer.objects.active if ctx.view_layer is not None else None
    _saving.clear()
    _saving["active"] = _row_key(act) if is_row(act) else None
    _saving["selected"] = [_row_key(o) for o in ctx.scene.objects if is_row(o) and o.select_get()]
    _in_save[0] = True
    _guarded(remove_rows)()


@bpy.app.handlers.persistent
def _after_save(*_args):
    _in_save[0] = False
    scene = bpy.context.scene
    _guarded(sync)(scene)
    by = {_row_key(o): o for o in scene.objects if is_row(o)}
    for key in _saving.get("selected", []):
        if key in by:
            by[key].select_set(True)
    if _saving.get("active") in by:
        bpy.context.view_layer.objects.active = by[_saving["active"]]
    _saving.clear()


@bpy.app.handlers.persistent
def _before_load(*_args):
    _known.clear()
    _known_coll.clear()
    _tree.clear()


@bpy.app.handlers.persistent
def _after_load(*_args):
    _known.clear()
    _known_coll.clear()
    _guarded(drop_startup_collection)()
    for sc in bpy.data.scenes:
        _guarded(sync)(sc)


@bpy.app.handlers.persistent
def _before_undo(*_args):
    _undoing[0] = True                                # rows missing after an undo were not deleted by anyone


@bpy.app.handlers.persistent
def _after_undo(*_args):
    _undoing[0] = False
    _in_save[0] = False
    _known.clear()
    _known_coll.clear()
    _tree.clear()
    try:
        _guarded(sync)(bpy.context.scene)
    except AttributeError:
        pass


# --- the Attribute Manager pages -------------------------------------------------------------------------------------
def _p(col, data, prop, text=None, **kw):
    if data is None or not hasattr(data, prop):
        return
    t = {"text": text} if text is not None else {}
    ob = getattr(data, "id_data", None)
    if prop == "vertex_group" and isinstance(ob, bpy.types.Object) and ob.type == "MESH":
        col.prop_search(data, prop, ob, "vertex_groups", **t)            # pick one of the object's Vertex Maps
    elif kw.get("expand"):
        col.row().prop(data, prop, **t, **kw)                             # side by side, as Blender's own panels
    else:
        col.prop(data, prop, **t, **kw)


def _generic(col, data, skip=()):
    for p in data.bl_rna.properties:
        if (p.is_readonly or p.type == "COLLECTION" or p.identifier in _SKIP_PAGE or p.identifier in skip
                or p.identifier.startswith(("show_", "open_"))):
            continue
        if p.type == "POINTER" and not isinstance(getattr(data, p.identifier, None), (bpy.types.ID, type(None))):
            continue
        col.prop(data, p.identifier)


_SKIP_PAGE = {"rna_type", "name", "type", "persistent_uid", "is_override_data", "is_active", "use_pin_to_last",
              "use_apply_on_spline", "execution_time", "enabled", "mute", "active", "is_valid", "show_expanded",
              "is_override_data_editable", "error_location", "error_rotation"}


def _rows(col, m, items):
    for it in items:
        if it is None:
            col.separator()
        elif isinstance(it, str) and it.startswith("#"):
            col.label(text=it[1:])
        elif callable(it):
            it(col, m)
        elif isinstance(it, tuple):
            _p(col, m, it[0], it[1], **(it[2] if len(it) > 2 else {}))
        else:
            _p(col, m, it)


PAGES = {
    "SUBSURF": [("levels", "Editor Levels"), ("render_levels", "Render Levels"), ("quality", "Quality"), None,
                ("subdivision_type", "Type"), ("uv_smooth", "UV Smoothing"), ("boundary_smooth", "Boundary"),
                ("use_creases", "Use Creases"), ("use_custom_normals", "Use Custom Normals"),
                ("use_limit_surface", "Limit Surface")],
    "MIRROR": [("use_axis", "Mirror", {"toggle": True}), ("use_bisect_axis", "Cut", {"toggle": True}),
               ("use_bisect_flip_axis", "Flip Cut", {"toggle": True}), ("mirror_object", "Mirror Plane Object"), None,
               ("use_clip", "Clip at Plane"), ("use_mirror_merge", "Weld Points"), ("merge_threshold", "Tolerance"),
               None, ("use_mirror_u", "Flip U"), ("use_mirror_v", "Flip V")],
    "ARRAY": [("fit_type", "Mode"), ("count", "Copies"), ("fit_length", "Length"), ("curve", "Along Spline"), None,
              ("use_relative_offset", "Relative Offset"), ("relative_offset_displace", "Factor"),
              ("use_constant_offset", "Constant Offset"), ("constant_offset_displace", "Distance"),
              ("use_object_offset", "Object Offset"), ("offset_object", "Offset Object"), None,
              ("use_merge_vertices", "Weld Points"), ("merge_threshold", "Tolerance"),
              ("start_cap", "Start Cap"), ("end_cap", "End Cap")],
    "BOOLEAN": [("operation", "Mode", {"expand": True}), ("operand_type", "Cut With"), ("object", "Object"),
                ("collection", "Group"), None, ("solver", "Solver", {"expand": True}), ("use_self", "Self Intersection"),
                ("use_hole_tolerant", "Hole Tolerant"), ("double_threshold", "Overlap Tolerance")],
    "SOLIDIFY": [("thickness", "Offset"), ("offset", "Direction"), ("solidify_mode", "Mode"), None,
                 ("use_even_offset", "Even Thickness"), ("use_rim", "Fill Sides"), ("use_rim_only", "Sides Only"),
                 ("use_flip_normals", "Flip Normals"), ("nonmanifold_thickness_mode", "Open Edges")],
    "SCREW": [("angle", "Angle"), ("screw_offset", "Movement"), ("iterations", "Turns"), ("axis", "Axis",
              {"expand": True}), ("object", "Axis Object"), None, ("steps", "Subdivision Editor"),
              ("render_steps", "Subdivision Renderer"), ("use_merge_vertices", "Weld Points"),
              ("merge_threshold", "Tolerance"), ("use_smooth_shade", "Smooth Shading"), ("use_normal_flip", "Flip Normals")],
    "DECIMATE": [("decimate_type", "Mode", {"expand": True}), ("ratio", "Keep"), ("iterations", "Steps"),
                 ("angle_limit", "Angle"), ("use_symmetry", "Symmetric"), ("symmetry_axis", "Axis"),
                 ("use_collapse_triangulate", "Triangles")],
    "REMESH": [("mode", "Mode", {"expand": True}), ("voxel_size", "Voxel Size"), ("adaptivity", "Adaptivity"),
               ("octree_depth", "Detail"), ("scale", "Scale"), ("sharpness", "Sharpness"),
               ("use_remove_disconnected", "Remove Small Pieces"), ("threshold", "Piece Size"),
               ("use_smooth_shade", "Smooth Shading")],
    "SIMPLE_DEFORM": [("deform_method", "Mode", {"expand": True}), lambda col, m: _p(
                          col, m, "angle" if m.deform_method in {"BEND", "TWIST"} else "factor", "Strength"),
                      ("deform_axis", "Axis", {"expand": True}), ("origin", "Center Object"), None,
                      ("limits", "Limits", {"slider": True}), ("lock_x", "Lock X"), ("lock_y", "Lock Y"),
                      ("lock_z", "Lock Z"), ("vertex_group", "Vertex Map")],
    "DISPLACE": [("texture", "Shader"), ("strength", "Height"), ("mid_level", "Mid Level"), ("direction", "Direction"),
                 ("space", "Space"), ("texture_coords", "Mapping"), ("texture_coords_object", "Mapping Object"),
                 ("vertex_group", "Vertex Map")],
    "SMOOTH": [("factor", "Strength"), ("iterations", "Iterations"), ("use_x", "X", {"toggle": True}),
               ("use_y", "Y", {"toggle": True}), ("use_z", "Z", {"toggle": True}), ("vertex_group", "Vertex Map")],
    "CORRECTIVE_SMOOTH": [("factor", "Strength"), ("iterations", "Iterations"), ("scale", "Scale"),
                          ("smooth_type", "Type"), ("use_only_smooth", "Only Smooth"), ("use_pin_boundary", "Keep Border"),
                          ("rest_source", "Rest Shape"), ("vertex_group", "Vertex Map")],
    "LAPLACIANSMOOTH": [("lambda_factor", "Strength"), ("iterations", "Iterations"), ("lambda_border", "Border"),
                        ("use_x", "X", {"toggle": True}), ("use_y", "Y", {"toggle": True}), ("use_z", "Z", {"toggle": True}),
                        ("use_volume_preserve", "Keep Volume"), ("use_normalized", "Normalized"), ("vertex_group", "Vertex Map")],
    "SHRINKWRAP": [("wrap_method", "Mode"), ("wrap_mode", "Snap"), ("target", "Target Object"), ("offset", "Offset"),
                   ("subsurf_levels", "Subdivision"), ("project_limit", "Limit"), ("vertex_group", "Vertex Map")],
    "CAST": [("cast_type", "Shape"), ("factor", "Strength"), ("radius", "Radius"), ("size", "Size"),
             ("use_radius_as_size", "Radius as Size"), ("use_x", "X", {"toggle": True}), ("use_y", "Y", {"toggle": True}),
             ("use_z", "Z", {"toggle": True}), ("object", "Center Object"), ("use_transform", "Use Object Transform"),
             ("vertex_group", "Vertex Map")],
    "LATTICE": [("object", "Lattice Object"), ("strength", "Strength"), ("vertex_group", "Vertex Map")],
    "ARMATURE": [("object", "Joints Object"), ("use_deform_preserve_volume", "Keep Volume"),
                 ("use_vertex_groups", "Use Vertex Maps"), ("use_bone_envelopes", "Use Envelopes"),
                 ("use_multi_modifier", "Blend with the Previous"), ("vertex_group", "Vertex Map")],
    "WAVE": [("height", "Amplitude"), ("width", "Wavelength"), ("narrowness", "Narrowness"), ("speed", "Speed"),
             None, ("use_x", "X", {"toggle": True}), ("use_y", "Y", {"toggle": True}), ("use_cyclic", "Repeat"),
             ("use_normal", "Along Normals"), None, ("time_offset", "Start Frame"), ("lifetime", "Lifetime"),
             ("damping_time", "Damping"), ("start_position_x", "Start X"), ("start_position_y", "Start Y"),
             ("start_position_object", "Center Object"), ("falloff_radius", "Falloff Radius"), ("vertex_group", "Vertex Map")],
}


def _nodes_page(col, m):
    _p(col, m, "node_group", "Node Group")
    ng = m.node_group
    if ng is None:
        return
    from .primitives import input_slot
    shown = 0
    for it in ng.interface.items_tree:
        if it.item_type != "SOCKET" or it.in_out != "INPUT" or it.socket_type == "NodeSocketGeometry":
            continue
        try:
            owner, attr = input_slot(m, it.identifier)
            col.prop(owner, attr, text=it.name)
            shown += 1
        except (KeyError, TypeError, AttributeError):
            pass
    if not shown:
        col.label(text="This node group has no settings of its own")


def _particles_page(col, m):
    ps = m.particle_system
    st = ps.settings
    if st is None:
        return
    col.row().prop(st, "type", text="Kind", expand=True)
    if st.users > 1:
        col.label(text=f"These settings are shared by {st.users} particle systems", icon="INFO")
    if st.type == "HAIR":
        _rows(col, st, [("count", "Number"), ("hair_length", "Length"), ("hair_step", "Segments"), None,
                        ("emit_from", "Grow From"), ("render_type", "Show As"), ("instance_object", "Object"),
                        ("child_type", "Children"), ("rendered_child_count", "Children per Hair")])
    else:
        _rows(col, st, [("count", "Number"), ("frame_start", "Emission Start"), ("frame_end", "Emission Stop"),
                        ("lifetime", "Lifetime"), ("lifetime_random", "Lifetime Variation"), None,
                        ("emit_from", "Emit From"), ("distribution", "Distribution"), ("normal_factor", "Speed"),
                        ("factor_random", "Speed Variation"), ("physics_type", "Physics"), None,
                        ("render_type", "Show As"), ("instance_object", "Object"), ("particle_size", "Size"),
                        ("size_random", "Size Variation")])
    _p(col, ps, "seed", "Seed")


def page(col, ob):
    if is_coll_row(ob):
        _coll_page(col, ob)
        return
    m = modifier(ob)
    if m is None:
        col.label(text="Its modifier is gone", icon="INFO")
        return
    col.label(text=f"On {host(ob).name}", icon="OBJECT_DATA")
    if m.type == "NODES":
        _nodes_page(col, m)
    elif m.type == "PARTICLE_SYSTEM":
        _particles_page(col, m)
    elif m.type in PAGES:
        _rows(col, m, PAGES[m.type])
    else:
        _generic(col, m)


# --- constraints, vertex groups and colour attributes as tags -------------------------------------------------------
TAG_MENU = "Scene"                   # not one of om_menu.MENUS: these tags come from the scene, never from a Tags menu
CON_NAMES = {"TRACK_TO": "Target", "DAMPED_TRACK": "Target", "LOCKED_TRACK": "Target", "FOLLOW_PATH": "Align to Spline"}
_tag_keys = set()                    # keys this module put in om_menu.TAGS
_present = {}                        # object name -> the tag keys it carries (at the last look)


def _san(n):
    return n.replace(":", "∶")    # a tag key may not hold ':' (the Attribute Manager's subject uses it)


def _con_ours(ob, c):
    from . import om_menu
    if c.name.lower().startswith(("b4d", "blenda")):
        return True
    if any(om_menu._con(ob, k) == c for k in om_menu.CON):
        return True
    return ob.type == "LIGHT" and c.type == "TRACK_TO" and c.name == "Target"      # a light's own target (lights.py)


def _vg_ours(ob, vg):
    from . import field_tags
    return any(t.name == vg.name for _i, t in field_tags.entries(ob, "VERTEX_MAP")) if hasattr(ob, "b4d_ftags") else False


def _ca_ours(ob, ca):
    from . import field_tags
    return any(t.name == ca.name for _i, t in field_tags.entries(ob, "VERTEX_COLOR")) if hasattr(ob, "b4d_ftags") else False


def _tags_of(ob):
    """(key, label, icon, Blender's name for it) of every tag this module shows on the object."""
    out = []
    for c in getattr(ob, "constraints", ()):
        if _con_ours(ob, c):
            continue
        try:
            item = bpy.types.Constraint.bl_rna.properties["type"].enum_items[c.type]
            bname, icon = item.name, item.icon
        except KeyError:
            bname, icon = c.type.title(), "CONSTRAINT"
        out.append((f"NHC|{c.type}|{_san(c.name)}", CON_NAMES.get(c.type, bname), icon, f"{bname} constraint"))
    if driven(ob):
        out.append((DRIVERS, "Drivers", "DRIVER", "Blender drivers"))
    if ob.type == "MESH":
        for vg in ob.vertex_groups:
            if not _vg_ours(ob, vg):
                out.append((f"NHV|{_san(vg.name)}", "Vertex Map", "GROUP_VERTEX", "Vertex group"))
        for ca in ob.data.color_attributes:
            if not _ca_ours(ob, ca):
                out.append((f"NHA|{_san(ca.name)}", "Vertex Color", "GROUP_VCOL", "Color attribute"))
    return out


def _find(ob, key):
    if key == DRIVERS:
        return driven(ob) or None
    kind, _s, rest = key.partition("|")
    if kind == "NHC":
        ctype, _s, name = rest.partition("|")
        return next((c for c in getattr(ob, "constraints", ()) if c.type == ctype and _san(c.name) == name), None)
    if ob.type != "MESH":
        return None
    if kind == "NHV":
        return next((v for v in ob.vertex_groups if _san(v.name) == rest), None)
    if kind == "NHA":
        return next((a for a in ob.data.color_attributes if _san(a.name) == rest), None)
    return None


def _has(ob, key):
    return key in _present.get(ob.name, ())


def _add(context, ob, key):
    return False                                       # made in the scene, never from a menu


def _remove(context, ob, key):
    thing = _find(ob, key)
    if thing is None:
        return False
    kind = key.partition("|")[0]
    if key == DRIVERS:
        for holder, fc in thing:
            holder.animation_data.drivers.remove(fc)
    elif kind == "NHC":
        ob.constraints.remove(thing)
    elif kind == "NHV":
        ob.vertex_groups.remove(thing)
    elif kind == "NHA":
        ob.data.color_attributes.remove(thing)
    keys = _present.get(ob.name)
    if keys is not None:
        keys.discard(key)
    ob.update_tag()
    return True


def _tag_page(col, ob, key):
    thing = _find(ob, key)
    if thing is None:
        return
    if key == DRIVERS:
        _drivers_page(col, ob, thing)
        return
    kind = key.partition("|")[0]
    col.prop(thing, "name", text="Name")
    if kind == "NHC":
        _p(col, thing, "enabled", "Enabled")
        _p(col, thing, "influence", "Strength")
        col.separator()
        _generic(col, thing, skip={"influence", "owner_space", "target_space", "space_object", "space_subtarget"})
        col.separator()
        _p(col, thing, "owner_space", "Own Space")
        _p(col, thing, "target_space", "Target Space")
    elif kind == "NHV":
        col.prop(thing, "lock_weight", text="Locked")
        n = sum(1 for v in ob.data.vertices for g in v.groups if g.group == thing.index) if len(ob.data.vertices) < 50000 else None
        if n is not None:
            col.label(text=f"{n} of {len(ob.data.vertices)} points have a weight")
        op = col.operator("blenda4d.nh_paint", text="Paint Weights", icon="BRUSH_DATA")
        op.name, op.key = ob.name, key
    elif kind == "NHA":
        col.label(text=f"Stored per {thing.domain.lower().replace('corner', 'polygon corner')}, "
                       f"{'8-bit' if thing.data_type == 'BYTE_COLOR' else 'float'} colour")
        me = ob.data
        row = col.row(align=True)
        act = me.color_attributes.active_color_name == thing.name
        ren = me.color_attributes.default_color_name == thing.name if hasattr(me.color_attributes, "default_color_name") else False
        op = row.operator("blenda4d.nh_color_role", text="Shown", depress=act)
        op.name, op.key, op.role = ob.name, key, "ACTIVE"
        op = row.operator("blenda4d.nh_color_role", text="Rendered", depress=ren)
        op.name, op.key, op.role = ob.name, key, "RENDER"
        op = col.operator("blenda4d.nh_paint", text="Paint Colors", icon="BRUSH_DATA")
        op.name, op.key = ob.name, key


# --- drivers: one Drivers tag on an object whose settings (or its data's, or its shape keys') are driven ---------------
DRIVERS = "NHD"


def _driver_holders(ob):
    out = [ob]
    data = getattr(ob, "data", None)
    if isinstance(data, bpy.types.ID):
        out.append(data)
        keys = getattr(data, "shape_keys", None)
        if keys is not None:
            out.append(keys)
    return out


def driven(ob):
    """(holder, F-Curve) of every driver on the object, its data and its shape keys."""
    out = []
    for h in _driver_holders(ob):
        ad = getattr(h, "animation_data", None)
        if ad is not None:
            out.extend((h, fc) for fc in ad.drivers)
    return out


AXES = {3: "XYZ", 4: "XYZW"}


def driven_label(holder, fc):
    """What the driver sets, in words: 'Location Z', 'Smile' (a shape key), 'Bevel Depth'."""
    path = fc.data_path
    owner_path, _dot, ident = path.rpartition(".")
    try:
        owner = holder.path_resolve(owner_path) if owner_path else holder
    except ValueError:
        owner = None
    if isinstance(owner, bpy.types.ShapeKey) and ident == "value":
        return owner.name
    if ident.startswith("[") or owner is None:
        return path
    p = owner.bl_rna.properties.get(ident)
    name = p.name if p is not None else ident.replace("_", " ").title()
    if p is not None and getattr(p, "is_array", False) and p.array_length > 1:
        axes = AXES.get(p.array_length, "") if p.subtype in {"TRANSLATION", "XYZ", "EULER", "XYZ_LENGTH", "DIRECTION",
                                                                "QUATERNION", "AXISANGLE", "VELOCITY", "ACCELERATION"} \
            else ("RGBA" if p.subtype in {"COLOR", "COLOR_GAMMA"} else "")
        name += " " + (axes[fc.array_index] if fc.array_index < len(axes) else str(fc.array_index))
    if isinstance(owner, bpy.types.Modifier):
        name = f"{owner.name}: {name}"
    elif isinstance(owner, bpy.types.Constraint):
        name = f"{owner.name}: {name}"
    return name


def _drivers_page(col, ob, items):
    col.label(text=f"{len(items)} driven setting{'s' if len(items) != 1 else ''}")
    for n, (holder, fc) in enumerate(items):
        d = fc.driver
        box = col.box()
        head = box.row(align=True)
        head.prop(fc, "mute", text="", invert_checkbox=True)          # on: the driver works
        head.label(text=driven_label(holder, fc), icon="ERROR" if not d.is_valid else "NONE")
        op = head.operator("blenda4d.nh_driver_remove", text="", icon="X", emboss=False)
        op.name, op.index = ob.name, n
        b = box.column()
        b.use_property_split = True
        b.prop(d, "type", text="Type")
        if d.type == "SCRIPTED":
            b.prop(d, "expression", text="Expression")
        for v in d.variables:
            vb = b.column(align=True)
            vb.prop(v, "name", text="Variable")
            vb.prop(v, "type", text="Reads")
            for i, t in enumerate(v.targets):
                if v.type == "SINGLE_PROP":
                    vb.prop(t, "id_type", text="Kind")
                    vb.prop(t, "id", text="Object" if t.id_type == "OBJECT" else "From")
                    vb.prop(t, "data_path", text="Setting")
                elif v.type in {"TRANSFORMS", "LOC_DIFF", "ROTATION_DIFF"}:
                    vb.prop(t, "id", text="Object" if len(v.targets) == 1 else f"Object {i + 1}")
                    if t.id is not None and t.id.type == "ARMATURE":
                        vb.prop_search(t, "bone_target", t.id.data, "bones", text="Bone")
                    if v.type == "TRANSFORMS":
                        vb.prop(t, "transform_type", text="Value")
                        if t.transform_type.startswith("ROT"):
                            vb.prop(t, "rotation_mode", text="Rotation")
                    if v.type != "ROTATION_DIFF":
                        vb.prop(t, "transform_space", text="Space")
                else:
                    for p in t.bl_rna.properties:
                        if not p.is_readonly and p.identifier != "rna_type":
                            vb.prop(t, p.identifier)
        b.prop(d, "use_self", text="Can Read Itself")
    col.separator()
    col.label(text="Made with Blender's Add Driver: right-click any setting")


class BLENDA4D_OT_nh_driver_remove(bpy.types.Operator):
    bl_idname = "blenda4d.nh_driver_remove"
    bl_label = "Remove Driver"
    bl_description = "Remove this driver: the setting keeps the value it has now"
    bl_options = {"REGISTER", "UNDO"}
    name: bpy.props.StringProperty(options={"SKIP_SAVE"})
    index: bpy.props.IntProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        ob = bpy.data.objects.get(self.name)
        items = driven(ob) if ob is not None else []
        if not 0 <= self.index < len(items):
            return {"CANCELLED"}
        holder, fc = items[self.index]
        holder.animation_data.drivers.remove(fc)
        ob.update_tag()
        for a in context.screen.areas if context.screen else ():
            a.tag_redraw()
        return {"FINISHED"}


def _sync_tags(scene):
    from . import om_menu, tag_pages
    present, used = {}, set()
    for ob in scene.objects:
        if is_row(ob):
            continue
        keys = set()
        for key, label, icon, desc in _tags_of(ob):
            keys.add(key)
            if key not in _tag_keys or om_menu.TAGS.get(key, (None, None))[1] != label:
                om_menu.TAGS[key] = (TAG_MENU, label, icon, desc)
                om_menu.HOOKS[key] = (_has, _add, _remove)
                tag_pages.EXTRA_PAGES[key] = (lambda key: lambda col, o: _tag_page(col, o, key))(key)
                _tag_keys.add(key)
        if keys:
            present[ob.name] = keys
            used |= keys
    _follow_rename(present)
    _present.clear()
    _present.update(present)
    shown = bpy.context.window_manager.b4d_am_subject if hasattr(bpy.context.window_manager, "b4d_am_subject") else ""
    for key in list(_tag_keys - used):                 # nobody carries it any more
        if shown.endswith(":" + key):
            continue
        _drop_key(key)


def _follow_rename(present):
    """The tag whose page is shown was renamed (on that page, its key holds the name): the page follows it to its new
    key, as long as it is the one tag of that kind on the object that is new since the last look."""
    wm = bpy.context.window_manager
    shown = getattr(wm, "b4d_am_subject", "")
    if not shown.startswith("OTAG:"):
        return
    name, _sep, key = shown[5:].rpartition(":")
    if not key.startswith(("NHC|", "NHV|", "NHA|")):
        return
    now, before = present.get(name, set()), _present.get(name, set())
    if key in now or key not in before:
        return
    parts = key.split("|", 2)
    kind = "|".join(parts[:2]) + "|" if parts[0] == "NHC" else parts[0] + "|"     # NHC|TYPE|, NHV|, NHA|
    new = [k for k in now - before if k.startswith(kind)]
    if len(new) == 1:
        wm.b4d_am_subject = f"OTAG:{name}:{new[0]}"


def _drop_key(key):
    from . import om_menu, tag_pages
    om_menu.TAGS.pop(key, None)
    om_menu.HOOKS.pop(key, None)
    tag_pages.EXTRA_PAGES.pop(key, None)
    _tag_keys.discard(key)


class BLENDA4D_OT_nh_paint(bpy.types.Operator):
    bl_idname = "blenda4d.nh_paint"
    bl_label = "Paint"
    bl_description = "Paint this map on the object (Weight Paint or Vertex Paint mode in Blender)"
    bl_options = {"REGISTER", "UNDO"}
    name: bpy.props.StringProperty(options={"SKIP_SAVE"})
    key: bpy.props.StringProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        ob = bpy.data.objects.get(self.name)
        thing = _find(ob, self.key) if ob is not None else None
        if thing is None:
            return {"CANCELLED"}
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        for o in context.view_layer.objects.selected:
            o.select_set(False)
        ob.select_set(True)
        context.view_layer.objects.active = ob
        if self.key.startswith("NHV|"):
            ob.vertex_groups.active_index = thing.index
            bpy.ops.object.mode_set(mode="WEIGHT_PAINT")
        else:
            ob.data.color_attributes.active_color = thing
            bpy.ops.object.mode_set(mode="VERTEX_PAINT")
        return {"FINISHED"}


class BLENDA4D_OT_nh_color_role(bpy.types.Operator):
    bl_idname = "blenda4d.nh_color_role"
    bl_label = "Color Role"
    bl_description = "Shown: the colours the views show and you paint. Rendered: the colours a material's colour attribute reads by default"
    bl_options = {"REGISTER", "UNDO"}
    name: bpy.props.StringProperty(options={"SKIP_SAVE"})
    key: bpy.props.StringProperty(options={"SKIP_SAVE"})
    role: bpy.props.StringProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        ob = bpy.data.objects.get(self.name)
        thing = _find(ob, self.key) if ob is not None else None
        if thing is None:
            return {"CANCELLED"}
        cas = ob.data.color_attributes
        if self.role == "ACTIVE":
            cas.active_color = thing
        else:
            cas.render_color_index = list(cas).index(thing)
        ob.data.update()
        return {"FINISHED"}


# --- registration (with Blenda mode: the rows exist only while it is on) -------------------------------------------
_HANDLERS = ((bpy.app.handlers.depsgraph_update_post, _on_update), (bpy.app.handlers.save_pre, _before_save),
             (bpy.app.handlers.save_post, _after_save), (bpy.app.handlers.save_post_fail, _after_save),
             (bpy.app.handlers.load_pre, _before_load),
             (bpy.app.handlers.load_post, _after_load), (bpy.app.handlers.undo_pre, _before_undo),
             (bpy.app.handlers.redo_pre, _before_undo), (bpy.app.handlers.undo_post, _after_undo),
             (bpy.app.handlers.redo_post, _after_undo))
classes = (BLENDA4D_OT_nh_paint, BLENDA4D_OT_nh_color_role, BLENDA4D_OT_nh_driver_remove)


# the Blenda kind whose Modern picture a row borrows (icon_map.py, where it is part of the build); the rest show
# Blender's own modifier icon
PICTURE_AS = {"subsurf": "subdivision", "mirror": "symmetry", "array": "array", "boolean": "boolean",
              "solidify": "extrude", "screw": "lathe", "decimate": "reduce", "remesh": "remesh",
              "simple_deform_bend": "bend", "simple_deform_twist": "twist", "simple_deform_taper": "taper",
              "displace": "displace", "smooth": "smooth", "corrective_smooth": "smooth", "laplaciansmooth": "smooth",
              "shrinkwrap": "shrinkwrap", "lattice": "lattice", "wave": "wave", "particle_system": "pt_emitter"}


def _pictures(add=True):
    try:
        from . import icon_map
    except ImportError:
        return
    for key, _l, _i, _t in _kinds():
        if add:
            icon_map.KIND[key] = icon_map.KIND.get(PICTURE_AS.get(key[len(PREFIX):], ""))
        else:
            icon_map.KIND.pop(key, None)
    if add:
        icon_map.KIND[COLL_KIND] = None                # no Modern picture for a collection: Blender's own icon
    else:
        icon_map.KIND.pop(COLL_KIND, None)


def _kinds():
    """Every row kind: one per modifier type (Simple Deform: one per mode; particles: Emitter and Hair)."""
    out = []
    for e in bpy.types.Modifier.bl_rna.properties["type"].enum_items:
        t = e.identifier
        if t in ELSEWHERE:
            continue
        if t == "SIMPLE_DEFORM":
            out += [(PREFIX + "simple_deform_" + mth.lower(), lab, e.icon, t) for mth, lab in BENDS.items()]
            continue
        if t == "PARTICLE_SYSTEM":
            out.append((PREFIX + "particle_system_hair", "Hair", "STRANDS", t))
        out.append((PREFIX + t.lower(), NAMES.get(t, e.name), e.icon, t))
    return out


# --- plain-Blender collections: a row each, its objects under it ----------------------------------------------------
COLL_KIND = PREFIX + "collection"
COLL = "b4d_nh_coll"                  # the collection a collection row stands for
COLL_FIRST = -1e6                     # collection rows come before the objects beside them, as in Blender's Outliner
_known_coll = {}                      # scene session_uid -> {collection session_uid} with a row at the last look


def is_coll_row(ob):
    return ob is not None and ob.get("b4d_type") == COLL_KIND


def coll_of(row):
    c = row.get(COLL) if row is not None else None
    return c if isinstance(c, bpy.types.Collection) else None


AUTO_COLL = "b4d_auto"                # on every collection Blenda 4D makes for itself: never a row (Joseph, Dec 8)


def _coll_ours(c):
    return bool(c.get(AUTO_COLL)) or c.name.startswith(("Blenda", "B4D", "b4d"))


def _colls_on():
    """The Object Manager's View > Show Collections switch (settings.py)."""
    try:
        from . import settings
        return settings.get().om_collections
    except (KeyError, AttributeError):
        return True


def drop_startup_collection():
    """A new, untouched file has no collection, and its cube is Blenda's own Cube: Blender's starting scene puts its objects in one called "Collection",
    and Blenda moves them to the scene itself and removes it (Joseph, Dec 8: no collections unless they come from a
    saved file or the user made them). Only for a file never saved and not yet changed, so nothing of the user's is
    ever touched; a saved file keeps every collection it has."""
    if bpy.data.filepath or bpy.data.is_dirty:
        return
    for sc in bpy.data.scenes:
        for c in list(sc.collection.children):
            if c.name != "Collection" or c.children or c.keys() or c.library or c.users > 1:
                continue
            for ob in list(c.objects):
                if ob.name not in sc.collection.objects:
                    sc.collection.objects.link(ob)
            bpy.data.collections.remove(c)
    _procedural_startup_cube()


def _procedural_startup_cube():
    """Blender's starting cube becomes Blenda's own Cube (a live generator with Size and Segments rows): same name,
    place, material and selection (Joseph, Dec 8). With New Scene: Camera Only on, the cube and the light are removed
    instead. Only Blender's untouched 2 m cube and its light, never anything the user made."""
    from . import primitives
    try:
        from . import settings
        camera_only = settings.get().new_camera_only
    except (KeyError, AttributeError):
        camera_only = False
    for sc in bpy.data.scenes:
        if camera_only:                                # New Scene: Camera Only (settings.py): Blender's light goes too
            lamp = sc.objects.get("Light")
            if lamp is not None and lamp.type == "LIGHT" and not lamp.get("b4d_type") and not lamp.children:
                data = lamp.data
                bpy.data.objects.remove(lamp)
                if data.users == 0:
                    bpy.data.lights.remove(data)
        old = sc.objects.get("Cube")
        if (old is None or old.type != "MESH" or old.get("b4d_type") or old.modifiers or old.parent
                or old.children or len(old.data.vertices) != 8 or tuple(round(d, 3) for d in old.dimensions) != (2, 2, 2)):
            continue
        layer = bpy.context.view_layer if bpy.context.scene == sc else sc.view_layers[0]
        selected, active = old.select_get(view_layer=layer), layer.objects.active == old
        mat = old.data.materials[0] if len(old.data.materials) else None
        place = old.matrix_world.copy()
        homes = list(old.users_collection)
        mesh = old.data
        bpy.data.objects.remove(old)
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)
        if camera_only:
            continue
        ob = primitives.add_primitive(bpy.context, "cube", name="Cube", collection=homes[0] if homes else sc.collection)
        for c in homes[1:]:
            c.objects.link(ob)
        ob.matrix_world = place
        if mat is not None:
            primitives.set_material(ob, mat)
        ob.select_set(selected, view_layer=layer)
        if active:
            layer.objects.active = ob


def shown_colls(scene):
    """(collection, the collection it is in or None for the scene's own) for every collection under the scene that is
    the user's, in Outliner order; Blenda's own collections and everything in them are left out. None at all while
    View > Show Collections is off: the objects are then listed as if no collection held them."""
    out = []
    if not _colls_on():
        return out

    def walk(parent, depth):
        for c in parent.children:
            if _coll_ours(c) or depth > 64:
                continue
            out.append((c, parent if parent != scene.collection else None))
            walk(c, depth + 1)
    walk(scene.collection, 0)
    return out


def layer_coll(view_layer, c):
    def find(lc):
        if lc.collection == c:
            return lc
        for k in lc.children:
            f = find(k)
            if f is not None:
                return f
        return None
    return find(view_layer.layer_collection) if view_layer is not None else None


def _view_layer(scene):
    vl = bpy.context.view_layer
    return vl if vl is not None and bpy.context.scene == scene else (scene.view_layers[0] if scene.view_layers else None)


def _new_coll_row(scene, c, i):
    r = bpy.data.objects.new(c.name, None)
    r.empty_display_type = "PLAIN_AXES"
    r.empty_display_size = 0.0
    scene.collection.objects.link(r)                  # the scene's own collection: never excluded with the collection
    r[COLL] = c
    r["b4d_type"] = COLL_KIND
    r["b4d_om_order"] = COLL_FIRST + i
    return r


def _coll_dots(r, c):
    from . import managers
    for attr in DOT_PROP:
        want = 2 if getattr(c, attr) else 0
        if r.get(managers._VIS_KEY[attr]) != want:
            r[managers._VIS_KEY[attr]] = want


def _keep_coll(r, c, vl):
    """The check is the collection's place in the view layer (Exclude in Blender), the dots its Hide in Viewport and
    Disable in Renders; a check clicked in the Object Manager is carried to Blender, a change made in Blender shows."""
    lc = layer_coll(vl, c)
    inc = lc is not None and not lc.exclude
    on = bool(r.get("_b4d_enabled", True))
    last = r.get(ON)
    if last is None:
        on = inc
    elif bool(last) != on and lc is not None:          # the check was clicked
        lc.exclude = not on
    elif inc != on:
        on = inc
    if bool(r.get("_b4d_enabled", True)) != on:
        r["_b4d_enabled"] = on
    if r.get(ON) != on:
        r[ON] = on
    _coll_dots(r, c)


def _dissolve(scene, c):
    """A collection row deleted in the Object Manager: the collection goes, what was in it moves to the collection it
    was in (Blender's Delete of a collection), so no object is lost."""
    parents = [p for p in [scene.collection, *bpy.data.collections] if c.name in p.children and p != c]
    up = parents[0] if parents else scene.collection
    for o in list(c.objects):
        if o.name not in up.objects:
            up.objects.link(o)
    for k in list(c.children):
        if k.name not in up.children:
            up.children.link(k)
    bpy.data.collections.remove(c)


def _sync_colls(scene, tree):
    objs = list(scene.objects)
    shown = shown_colls(scene)
    by_c = {c.session_uid: (c, p) for c, p in shown}
    have, doomed = {}, []
    for r in (o for o in objs if is_coll_row(o)):
        c = coll_of(r)
        if c is None or c.session_uid not in by_c or c.session_uid in have:
            doomed.append(r)
            continue
        have[c.session_uid] = r
    known = _known_coll.setdefault(scene.session_uid, set())
    gone = [by_c[u][0] for u in known - set(have) if u in by_c]
    for c in gone:                                     # its row was deleted since the last look: the collection goes
        _dissolve(scene, c)
    if gone:
        shown = shown_colls(scene)
        by_c = {c.session_uid: (c, p) for c, p in shown}
        doomed += [r for u, r in list(have.items()) if u not in by_c]
        have = {u: r for u, r in have.items() if u in by_c}
    if doomed:
        bpy.data.batch_remove(doomed)
    known.clear()
    vl = _view_layer(scene)
    row_of = {}
    for i, (c, p) in enumerate(shown):
        r = have.get(c.session_uid) or _new_coll_row(scene, c, i)
        _keep_coll(r, c, vl)
        row_of[c.session_uid] = r
        known.add(c.session_uid)
    for c, p in shown:
        tree[row_of[c.session_uid].name] = (row_of[p.session_uid].name if p is not None else "", "")
    if not row_of:
        return
    home = {}
    for c, _p in reversed(shown):                      # an object in several: the first one the Outliner lists
        for o in c.objects:
            home[o.name] = row_of[c.session_uid].name
    if scene.collection.objects:                       # one also in the scene's own collection stays at the top
        for o in scene.collection.objects:
            home.pop(o.name, None)
    for name, (p, k) in list(tree.items()):            # an object's generator rows go where the object would
        if p == "" and k and k in home and not is_coll_row(bpy.data.objects.get(name)):
            tree[name] = (home[k], k)
    for o in scene.objects:
        if o.parent is None and not is_row(o) and o.name in home and o.name not in tree:
            tree[o.name] = (home[o.name], "")


def _coll_target(parent, before, after):
    """Where a drop lands in collection terms: (True, collection or None for the scene's own) when it lands at a
    collection's level, (False, None) when it goes under a real object (its collection does not change)."""
    from . import managers
    ref = before if before is not None else after
    p = managers.om_parent(ref) if ref is not None else parent
    seen = 0
    while p is not None and is_row(p) and not is_coll_row(p) and seen < 64:      # a modifier row: its object's level
        p = managers.om_parent(p)
        seen += 1
    if p is None:
        return True, None
    if is_coll_row(p):
        return True, coll_of(p)
    return False, None


def _move_to_coll(o, c, scene):
    target = c if c is not None else scene.collection
    if o.name not in target.objects:
        target.objects.link(o)
    for k in [scene.collection] + [x for x, _p in shown_colls(scene)]:
        if k != target and o.name in k.objects:
            k.objects.unlink(o)


def _under(c, k):
    """Is collection k inside collection c (or c itself)?"""
    return k == c or any(_under(x, k) for x in c.children)


def _order(items, parent, before, after):
    """Number the shown siblings so the dropped items sit where they were let go."""
    from . import managers
    ref = before if before is not None else after
    p = managers.om_parent(ref) if ref is not None else parent
    sib = sorted([o for o in bpy.context.scene.objects if managers.om_parent(o) == p and o not in items], key=managers.om_key)
    i = sib.index(ref) + (1 if after is not None and before is None else 0) if ref in sib else len(sib)
    order = sib[:i] + list(items) + sib[i:]
    for n, o in enumerate(order):
        t = managers.om_tree(o)
        who = t[1] if t is not None and t[1] is not None else o      # a generator row sorts as its object
        who["b4d_om_order"] = (COLL_FIRST + n) if is_coll_row(who) else float(n)


def _place_colls(objs, parent, before, after):
    """Collection rows let go: the collection moves into the one they were dropped in (or to the top). Objects let go
    at a collection's level move into that collection; dropped under a real object, they keep theirs."""
    scene = bpy.context.scene
    lands, c = _coll_target(parent, before, after)
    if not lands:
        rows = [o for o in objs if is_coll_row(o)]
        return [o for o in objs if o not in rows]      # a collection never goes under an object
    moved, left = [], []
    for o in objs:
        if is_coll_row(o):
            k = coll_of(o)
            if k is None or (c is not None and _under(k, c)):
                continue
            target = c if c is not None else scene.collection
            if k.name not in target.children:
                target.children.link(k)
            for x in [scene.collection] + [x for x, _p in shown_colls(scene)]:
                if x != target and k.name in x.children:
                    x.children.unlink(k)
            moved.append(o)
        elif is_row(o):
            left.append(o)
        else:
            home_before = [x for x in o.users_collection]
            if c is None and not any(x != scene.collection and not _coll_ours(x) for x in home_before) and o.parent is None:
                left.append(o)                         # already at the top: an ordinary reorder
                continue
            if o.parent is not None:
                mw = o.matrix_world.copy()
                o.parent = None
                o.matrix_world = mw
            _move_to_coll(o, c, scene)
            moved.append(o)
    if moved:
        sync(scene)                                    # the tree follows the new collections before the order is set
        _order(moved, parent, before, after)
    return left


def _coll_page(col, r):
    c = coll_of(r)
    if c is None:
        col.label(text="Its collection is gone", icon="INFO")
        return
    vl = _view_layer(bpy.context.scene)
    lc = layer_coll(vl, c)
    col.prop(c, "name", text="Name")
    n = len(c.all_objects)
    col.label(text=f"{n} object{'s' if n != 1 else ''} in it", icon="OUTLINER_COLLECTION")
    col.separator()
    if lc is not None:
        col.prop(lc, "exclude", text="Left Out of This View Layer")
    col.prop(c, "hide_viewport", text="Hidden in Viewport")
    col.prop(c, "hide_render", text="Hidden in Renders")
    col.prop(c, "hide_select", text="Not Selectable")
    if lc is not None:
        col.prop(lc, "holdout", text="Holdout")
        col.prop(lc, "indirect_only", text="Indirect Only")
    col.separator()
    col.prop(c, "color_tag", text="Colour")
    col.prop(c, "instance_offset", text="Instance Offset")


# --- the row in the Object Manager: its name is the modifier's, its dots are the modifier's -----------------------------
def _om_name(ob):
    """A row shows its modifier's own name: Blender gives the stand-in a '.001' when an object has that name."""
    if not is_row(ob):
        return None
    if is_coll_row(ob):
        c = coll_of(ob)
        return c.name if c is not None else None
    m = modifier(ob)
    return m.name if m is not None else None


def _om_rename(ob, new):
    if not is_row(ob):
        return False
    if is_coll_row(ob):
        c = coll_of(ob)
        if c is None:
            return False
        c.name = new
        ob.name = c.name
        return True
    m = modifier(ob)
    if m is None:
        return False
    m.name = new
    ob.name = m.name
    ob[NAME], ob[MNAME] = ob.name, m.name
    return True


DOT_PROP = {"hide_viewport": "show_viewport", "hide_render": "show_render"}


def _om_dot(ob, attr, state):
    """A row's dots are its modifier's Show in Viewport and Show in Renders: grey while on, red while off. A click steps
    grey to the next state (off) and red to grey (on); a dot painted from another row takes that row's next state."""
    if not is_row(ob) or attr not in DOT_PROP:
        return False
    if is_coll_row(ob):                                # a collection's own Hide in Viewport / Disable in Renders
        c = coll_of(ob)
        if c is not None:
            hide = state != 0
            if getattr(c, attr) != hide:
                setattr(c, attr, hide)
            _coll_dots(ob, c)
        return True
    m = modifier(ob)
    if m is not None:
        on = state == 0
        if getattr(m, DOT_PROP[attr]) != on:
            setattr(m, DOT_PROP[attr], on)
        _show_dots(ob, m)
    return True


def _show_dots(r, m):
    from . import managers
    for attr, prop in DOT_PROP.items():
        want = 0 if getattr(m, prop) else 2
        if r.get(managers._VIS_KEY[attr]) != want:
            r[managers._VIS_KEY[attr]] = want


def _OM_HOOKS(managers):
    return [(lst, fn) for lst, fn in ((getattr(managers, "OM_NAME", None), _om_name),
                                       (getattr(managers, "OM_RENAME", None), _om_rename),
                                       (getattr(managers, "OM_DOT", None), _om_dot)) if lst is not None]


def register():
    from . import icons, managers
    from .view_menu import icon as _icon
    for c in classes:
        bpy.utils.register_class(c)
    for key, label, icon, mtype in _kinds():
        icon = _icon(icon) if _icon(icon) != "NONE" else "MODIFIER"
        bname = _blender_name(mtype)
        kinds.add(key, label, icon, tabs=[("OBJECT", label)], pages={"OBJECT": page}, own_tabs_only=True,
                  describe=f"{label} ({bname} modifier in Blender)" if label != bname else f"Blender's {bname} modifier")
        icons.KIND_GROUP[key] = "generators" if mtype in GENERATE else "deformers"
    _pictures()
    kinds.add(COLL_KIND, "Collection", "OUTLINER_COLLECTION", tabs=[("OBJECT", "Collection")], pages={"OBJECT": page},
              own_tabs_only=True, describe="A collection in Blender: the objects under it are in it")
    if _om_tree not in managers.OM_TREE:
        managers.OM_TREE.append(_om_tree)
    if _place not in managers.OM_PLACE:
        managers.OM_PLACE.append(_place)
    for lst, fn in _OM_HOOKS(managers):
        if fn not in lst:
            lst.append(fn)
    for h, fn in _HANDLERS:
        if fn not in h:
            h.append(fn)
    try:
        _guarded(drop_startup_collection)()
        for sc in bpy.data.scenes:
            _guarded(sync)(sc)
    except AttributeError:                             # registered before a file is open: load_post does it
        pass


def unregister():
    from . import icons, managers
    for h, fn in _HANDLERS:
        if fn in h:
            h.remove(fn)
    for lst, fn in ((managers.OM_TREE, _om_tree), (managers.OM_PLACE, _place), *_OM_HOOKS(managers)):
        if fn in lst:
            lst.remove(fn)
    try:
        _guarded(remove_rows)()
    except Exception:
        pass
    for key in list(_tag_keys):
        _drop_key(key)
    _present.clear()
    _pictures(add=False)
    kinds.KINDS.pop(COLL_KIND, None)
    for key, _l, _i, _t in _kinds():
        kinds.KINDS.pop(key, None)
        icons.KIND_GROUP.pop(key, None)
    for c in reversed(classes):
        try:
            bpy.utils.unregister_class(c)
        except RuntimeError:
            pass
