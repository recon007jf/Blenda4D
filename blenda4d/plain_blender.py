# SPDX-License-Identifier: GPL-3.0-or-later
# A Blenda scene plays the same in plain Blender, without the add-on.
# Blenda's settings reach Blender's nodes, materials and objects through drivers whose targets are the add-on's own
# properties (b4d_pe_rate, ...). Without the add-on those properties do not exist, so the drivers fail and read 0:
# no particles are made, radii and material values are 0, and animated helpers stay put (measured in Blender 5.3).
# Blender's own answer is a driver target's fallback value: it is used when the target cannot be read. Before every
# save, each target is given its current value as its fallback, so the file plays as it was saved wherever it opens.
import bpy


def _ids():
    """Every datablock that can carry drivers, and every node tree inside one."""
    for name in dir(bpy.data):
        coll = getattr(bpy.data, name, None)
        if not isinstance(coll, bpy.types.bpy_prop_collection) or name in ("window_managers", "screens", "workspaces"):
            continue
        for idb in coll:
            if not isinstance(idb, bpy.types.ID) or idb.library is not None:
                continue
            yield idb
            tree = getattr(idb, "node_tree", None)
            if isinstance(tree, bpy.types.NodeTree):
                yield tree


def _number(target):
    """The target's value now, as the number a driver reads (a menu choice reads as its number), or None."""
    try:
        val = target.id.path_resolve(target.data_path)
    except (ValueError, TypeError, AttributeError):
        return None
    if isinstance(val, bool):
        return float(val)
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):                            # an enum: its item's number
        base, dot, prop = target.data_path.rpartition(".")
        try:
            owner = target.id.path_resolve(base) if dot else target.id
            return float(owner.bl_rna.properties[prop].enum_items[val].value)
        except (ValueError, KeyError, AttributeError, TypeError):
            return None
    return None


def keep(*_a):
    """Each driver target gets its current value as its fallback. Returns how many were set."""
    n = 0
    for idb in _ids():
        ad = getattr(idb, "animation_data", None)
        if ad is None:
            continue
        for fc in ad.drivers:
            for var in fc.driver.variables:
                if var.type != "SINGLE_PROP":
                    continue
                for t in var.targets:
                    if t.id is None or not t.data_path:
                        continue
                    v = _number(t)
                    if v is None:
                        continue
                    if not t.use_fallback_value or t.fallback_value != v:
                        t.use_fallback_value = True
                        t.fallback_value = v
                    n += 1
    return n


def up_to_date():
    """Generators and Volume Shapers are node trees Blenda rebuilds when what is under them changes (on the next
    update). A file saved before that update (from a script, say) would keep the old tree, and plain Blender cannot
    rebuild it: each is brought up to date first, as the next update would."""
    from . import generators, volumes
    for scene in bpy.data.scenes:
        generators.sync(scene)
        volumes.sync(scene)


@bpy.app.handlers.persistent
def _before_save(*_a):
    up_to_date()
    keep()


def register():
    if _before_save not in bpy.app.handlers.save_pre:
        bpy.app.handlers.save_pre.append(_before_save)


def unregister():
    if _before_save in bpy.app.handlers.save_pre:
        bpy.app.handlers.save_pre.remove(_before_save)
