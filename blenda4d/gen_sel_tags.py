"""A generator's own Polygon Selection tags (Discord, José De Oliveira, Dec 9 2026).

Switching a part on under a generator's Selections page (Shell, Start Cap, End Cap, Start Bevel, End Bevel) keeps that
part as a face selection named after it (generators_nodes._part_selections). Each one now also shows as a Polygon
Selection tag on the generator in the Object Manager, as documented for generators with selections: the tag is made by
the generator, so it cannot be added from the Tags menu or deleted on its own (switch the part off instead). Its page
names the selection, which is what a Polygon Selection field (MoExtrude, a material tag) takes."""
import bpy

KIND = "GSEL"
PARTS = ("Shell", "Start Cap", "End Cap", "Start Bevel", "End Bevel")
KEYS = {f"{KIND}|{p}": p for p in PARTS}
GROUP = "Generator"            # not one of om_menu.MENUS: these tags are never offered in the Tags menu


def _on(ob, part):
    from . import generators
    if ob is None or generators.gen_mod(ob) is None:
        return False
    return bool(generators.gval(ob, f"{part} Selection"))


def has(ob, key):
    return _on(ob, KEYS.get(key, ""))


def add(context, ob, key):
    return False                                          # made by the generator's Selections page only


def remove(context, ob, key):
    return False                                          # the generator keeps it while the part is switched on


def page(col, ob, key):
    part = KEYS[key]
    row = col.row()
    row.enabled = False
    row.label(text="Name")
    row.label(text=part)
    col.separator()
    col.label(text=f"Made by {ob.name}'s Selections page ({part} is switched on).")
    col.label(text=f'Type "{part}" into a Polygon Selection field to use it.')
    col.label(text="Switch the part off on the Selections page to remove the tag.")


def register():
    from . import om_menu, tag_pages
    for key, part in KEYS.items():
        om_menu.TAGS[key] = (GROUP, "Polygon Selection", "FACESEL", f"{part}: kept by the generator's Selections page")
        om_menu.HOOKS[key] = (has, add, remove)
        tag_pages.EXTRA_PAGES[key] = (lambda key: lambda col, ob: page(col, ob, key))(key)


def unregister():
    from . import om_menu, tag_pages
    for key in KEYS:
        om_menu.TAGS.pop(key, None)
        om_menu.HOOKS.pop(key, None)
        tag_pages.EXTRA_PAGES.pop(key, None)
