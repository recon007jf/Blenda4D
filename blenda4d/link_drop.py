# SPDX-License-Identifier: GPL-3.0-or-later
# Drag an object from the Object Manager into an object field of the Attribute Manager (a Spline Emitter's Spline, a
# Cloner's object, a Follow Spline's path...): the field takes it, as in C4D. Any field that holds one object works,
# ours and Blender's own, because the field is found by Blender's own hover lookup, not by a list of our settings.
# While the drag is over the Attribute Manager the Object Manager's drag lets the pointer moves through, so the field
# under the pointer is lit and known when the mouse is let go.
import bpy


def _over_attributes(context, event):
    from . import roles
    return next((a for a in context.window.screen.areas if roles.role(a) == "ATTRIBUTES"
                 and a.x <= event.mouse_x < a.x + a.width and a.y <= event.mouse_y < a.y + a.height), None)


def over(context, event):
    """True while a drag from the Object Manager is over the Attribute Manager (the pointer shows it can drop)."""
    return _over_attributes(context, event) is not None


def drop(context, objs, event):
    """Objects let go over the Attribute Manager: the first goes into the object field under the pointer. Taken
    (True) anywhere over the Attribute Manager, so a drop there never moves the object in the hierarchy."""
    area = _over_attributes(context, event)
    if area is None:
        return False
    path = _hovered_path(context.window, area) if objs else None
    if path and assign(path, objs[0]):                   # the drag's own undo step covers it
        for a in context.window.screen.areas:
            a.tag_redraw()
    return True


def _hovered_path(window, area):
    """Blender's full data path of the setting under the pointer in that area, or None (the clipboard is kept)."""
    region = next((r for r in area.regions if r.type == "WINDOW"), None)
    if region is None:
        return None
    wm = bpy.context.window_manager
    with bpy.context.temp_override(window=window, screen=window.screen, area=area, region=region):
        if not bpy.ops.ui.copy_data_path_button.poll():
            return None
        keep = wm.clipboard
        try:
            bpy.ops.ui.copy_data_path_button(full_path=True)
            return wm.clipboard
        finally:
            wm.clipboard = keep


def _owner(path):
    """(owner, key, is_item) for a full data path: owner.key, or owner[key] for a node group's input on a modifier."""
    path = path.strip()
    if not path.startswith("bpy.data."):
        return None
    if path.endswith("]"):
        head, _sep, key = path[:-1].rpartition("[")
        if not head or not key.startswith('"'):
            return None
        return eval(head, {"bpy": bpy}), key.strip('"'), True                     # noqa: S307 (Blender's own path)
    head, _sep, key = path.rpartition(".")
    return eval(head, {"bpy": bpy}), key, False                                  # noqa: S307


def assign(path, ob):
    """Put ob in the object field at path. True when the field took it (a field's own rule may refuse it)."""
    try:
        got = _owner(path)
    except Exception:
        return False
    if got is None:
        return False
    owner, key, item = got
    if item:                                                                     # a Geometry Nodes object input
        if not isinstance(owner, bpy.types.Modifier) or owner.type != "NODES" or owner.node_group is None:
            return False
        sock = next((s for s in owner.node_group.interface.items_tree
                     if getattr(s, "identifier", None) == key and getattr(s, "in_out", "") == "INPUT"), None)
        if sock is None or sock.socket_type != "NodeSocketObject":
            return False
        owner[key] = ob
        owner.id_data.update_tag()
        return owner[key] == ob
    p = owner.bl_rna.properties.get(key)
    if p is None or p.type != "POINTER" or p.is_readonly or p.fixed_type.identifier not in ("Object", "ID"):
        return False
    rule = getattr(getattr(type(owner), key, None), "keywords", {}).get("poll")  # an add-on setting's own rule
    if rule is not None and not rule(owner, ob):
        return False
    try:
        setattr(owner, key, ob)
    except (TypeError, AttributeError, ValueError):
        return False
    return getattr(owner, key) == ob


def register():
    from . import managers
    if drop not in managers.OM_DROP:
        managers.OM_DROP.append(drop)                    # after the pages that take a whole drop (field tags, layers)
    if over not in managers.OM_OVER:
        managers.OM_OVER.append(over)


def unregister():
    from . import managers
    for lst, fn in ((managers.OM_DROP, drop), (managers.OM_OVER, over)):
        if fn in lst:
            lst.remove(fn)
