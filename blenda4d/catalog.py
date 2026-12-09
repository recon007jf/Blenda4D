# SPDX-License-Identifier: GPL-3.0-or-later
"""The buttons each palette can hold (palettes.py): its own, and more you can add with Add Buttons.

- Command bar: its buttons by id (bars.COMMAND_INFO), and further commands (EXTRA_COMMANDS) that run in the viewport.
- Tools column: Blenda's tools and more of Blender's (EXTRA_TOOLS).
- Create column: every group, and every single object as a button of its own ("group#n")."""
import bpy

EXTRA_COMMANDS = {            # id: (label, picture in the Modern set or None, Blender icon, operator, its settings)
    "frame_all": ("Frame All", None, "VIEW_ZOOM", "view3d.view_all", {}),
    "frame_selected": ("Frame Selected", None, "ZOOM_SELECTED", "view3d.view_selected", {}),
    "camera_view": ("Camera View", "camera", "CAMERA_DATA", "view3d.view_camera", {}),
    "xray": ("X-Ray", None, "XRAY", "view3d.toggle_xray", {}),
    "play": ("Play", None, "PLAY", "screen.animation_play", {}),
    "new_file": ("New", None, "FILE_NEW", "wm.read_homefile", {}),
    "open": ("Open", None, "FILE_FOLDER", "wm.open_mainfile", {}),
    "save": ("Save", None, "FILE_TICK", "wm.save_mainfile", {}),
    "search": ("Search Commands", "commands", "VIEWZOOM", "wm.search_menu", {}),
    "duplicate": ("Duplicate", None, "DUPLICATE", "object.duplicate_move", {}),
    "delete": ("Delete", None, "TRASH", "object.delete", {}),
}

EXTRA_TOOLS = {               # tool id: (label, Blender's tool icon)
    "builtin.transform": ("Transform", "ops.transform.transform"),
    "builtin.select_lasso": ("Lasso Selection", "ops.generic.select_lasso"),
    "builtin.select_circle": ("Live Selection", "ops.generic.select_circle"),
    "builtin.loop_cut": ("Loop Cut", "ops.mesh.loopcut_slide"),
    "builtin.poly_build": ("Polygon Pen", "ops.mesh.polybuild_hover"),
    "builtin.spin": ("Spin", "ops.mesh.spin"),
    "builtin.smooth": ("Smooth", "ops.mesh.vertices_smooth"),
    "builtin.shear": ("Shear", "ops.transform.shear"),
    "builtin.shrink_fatten": ("Shrink / Fatten", "ops.transform.shrink_fatten"),
    "builtin.push_pull": ("Push / Pull", "ops.transform.push_pull"),
    "builtin.to_sphere": ("To Sphere", "ops.transform.tosphere"),
    "builtin.rip_region": ("Rip", "ops.mesh.rip"),
}


def available(key):
    """Every button id the palette can hold, its own first."""
    from . import palettes
    own = [i for i in palettes._ordered_defaults.get(key, []) if i]
    if key == "COMMANDS":
        return own + [i for i in EXTRA_COMMANDS if i not in own]
    if key == "TOOLS":
        return own + [i for i in EXTRA_TOOLS if i not in own]
    if key == "CREATE":
        from . import bars
        singles = [f"{g}#{n}" for g, members in bars.GROUPS.items() if len(members) > 1 for n in range(len(members))]
        return own + singles
    return own


# --- one button: how it looks, how it is built -------------------------------------------------------------------------
def look(key, bid):
    """(picture path or None, label)."""
    from . import icon_map, style
    if key == "COMMANDS":
        from . import bars
        if bid in EXTRA_COMMANDS:
            label, pic, _i, _o, _p = EXTRA_COMMANDS[bid]
            return style.pic_path(pic), label
        label, pic, _icon = bars.COMMAND_INFO.get(bid, (bid, None, None))
        return style.pic_path(icon_map.COMMAND.get(pic, pic)) if pic else None, label
    if key.startswith("TOOLS"):
        it = tool_item(bid) if key == "TOOLS" else None
        label = it["label"] if it else bid.split(".", 1)[-1].replace("_", " ").title()
        icon = it["icon"] if it else None
        return (style.pic_path(icon_map.TOOL.get(icon)) if icon else None), label
    if key == "CREATE":
        it = create_item(bid)
        if it is None:
            return None, bid
        return it["path"], it["label"]
    return None, bid


def icon_kw(key, bid):
    """Layout keywords for the button in the Add Buttons list: its Modern picture, else Blender's icon."""
    from . import icon_map, style, bars
    if key == "COMMANDS":
        if bid in EXTRA_COMMANDS:
            _l, pic, icon, _o, _p = EXTRA_COMMANDS[bid]
            return style.pic_kw(pic, icon=icon)
        _l, pic, icon = bars.COMMAND_INFO.get(bid, (bid, None, "QUESTION"))
        return style.pic_kw(icon_map.COMMAND.get(pic, pic), icon=icon or "QUESTION")
    if key.startswith("TOOLS"):
        it = tool_item(bid)
        iv = bars.tool_icon(it["icon"]) if it and it.get("icon") else 0
        return style.pic_kw(icon_map.TOOL.get(it["icon"]) if it else None, **({"icon_value": iv} if iv else {"icon": "TOOL_SETTINGS"}))
    if key == "CREATE":
        g, n = split(bid)
        members = bars.GROUPS.get(g)
        if members:
            label, icon, _op, props = members[n if n is not None else 0]
            return bars._entry_kw(label, props, icon, g)
    return {"icon": "QUESTION"}


def tool_item(tid):
    """A tools column button for tool id `tid` (one of Blenda's, or one of EXTRA_TOOLS), or None."""
    from . import bars
    if tid in EXTRA_TOOLS:
        label, icon = EXTRA_TOOLS[tid]
        return {"tool": tid, "icon": icon, "label": label}
    if tid in bars.MODES_TOOLS and tid:
        return {"tool": tid, "icon": bars.TOOL_ICONS.get(tid, ""), "label": tid.split(".", 1)[-1].replace("_", " ").title()}
    return None


def split(bid):
    """("group", n) for a single object's button "group#n", ("group", None) for a whole group."""
    if "#" in bid:
        g, n = bid.split("#", 1)
        try:
            return g, int(n)
        except ValueError:
            return g, None
    return bid, None


def create_item(bid):
    """A create column button: a whole group, or one object of a group on its own ("group#n"), or None."""
    from . import bars, icon_map, style, strip
    g, n = split(bid)
    members = bars.GROUPS.get(g)
    if not members:
        return None
    if n is None:
        label, icon, op, props = members[min(bars._head.get(g, 0), len(members) - 1)]
        mine = members
    else:
        if n >= len(members):
            return None
        label, icon, op, props = members[n]
        mine = [members[n]]
    path = style.pic_path(icon_map.for_entry(label, props)) or strip._icon_path(g, icon, members)
    return {"group": bid, "label": label, "op": op, "members": mine, "path": path}


def command_draw(bid):
    """draw(row) for a command bar button you added: it runs in the biggest viewport."""
    if bid not in EXTRA_COMMANDS:
        return None
    label, pic, icon, _op, _props = EXTRA_COMMANDS[bid]

    def draw(row):
        from . import style
        o = row.operator("blenda4d.palette_run", text="", **style.pic_kw(pic, icon=icon))
        o.command = bid
    return draw


class BLENDA4D_OT_palette_run(bpy.types.Operator):
    bl_idname = "blenda4d.palette_run"
    bl_label = "Command"
    bl_options = {"INTERNAL"}
    command: bpy.props.StringProperty(options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, props):
        return EXTRA_COMMANDS.get(props.command, ("",))[0]

    def execute(self, context):
        got = EXTRA_COMMANDS.get(self.command)
        if got is None:
            return {"CANCELLED"}
        _label, _pic, _icon, op, props = got
        views = [a for a in context.window.screen.areas if a.type == "VIEW_3D"]
        kw = {"window": context.window, "screen": context.window.screen}
        if views:
            v = max(views, key=lambda a: a.width * a.height)
            kw.update(area=v, region=next((r for r in v.regions if r.type == "WINDOW"), None))
        mod, fn = op.split(".")
        try:
            with context.temp_override(**kw):
                getattr(getattr(bpy.ops, mod), fn)("INVOKE_DEFAULT", **props)
        except RuntimeError as e:
            self.report({"INFO"}, str(e).splitlines()[-1] if str(e) else _label)
            return {"CANCELLED"}
        return {"FINISHED"}


classes = (BLENDA4D_OT_palette_run,)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
