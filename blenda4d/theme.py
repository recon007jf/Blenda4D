# SPDX-License-Identifier: GPL-3.0-or-later
"""Blenda 4D's colours on Blender's theme while Blenda mode is on; every value changed is snapshotted and put back
when the switch goes to Blender. Panels #2b2b2b, viewport #363636, status #1c1c1c, fields #1c1c1c, selection
#4b4b6d / #aba8c7, text #d0d0d0, selected names #e8923a."""
import bpy

from . import prefs_memory

PANEL = (0.169, 0.169, 0.169, 1.0)      # 2b2b2b
PANEL_DARK = (0.11, 0.11, 0.11, 1.0)    # 1c1c1c
MENU_BACK = (0.102, 0.102, 0.102, 1.0)  # 1a1a1a
MENU_HOVER = (0.302, 0.302, 0.302, 1.0) # 4d4d4d
VIEW = (0.212, 0.212, 0.212)            # 363636
FIELD = (0.235, 0.235, 0.235, 1.0)
FIELD_HI = (0.30, 0.30, 0.30, 1.0)
SEL = (0.294, 0.294, 0.427, 1.0)        # 4b4b6d
PRESSED = (0.345, 0.353, 0.580, 1.0)    # 585a94: a pressed (on) button's fill, clearly apart from FIELD
SEL_TEXT = (0.95, 0.95, 0.95)
TEXT = (0.82, 0.82, 0.82)
TEXT_DIM = (0.60, 0.60, 0.60)
OUTLINE = (0.13, 0.13, 0.13, 1.0)
ACCENT = (0.67, 0.66, 0.78, 1.0)        # aba8c7

OM_BACK = (0.1686, 0.1686, 0.1686)   # 2b2b2b: manager background
OM_SEL = (0.91, 0.57, 0.23)        # e8923a
OM_ACTIVE = (0.96, 0.78, 0.30)     # f5c74d
_snap = []


def _set(owner, attr, value):
    try:
        old = getattr(owner, attr)
    except AttributeError:
        return
    if not isinstance(old, str):                          # an enum stays a word, not a tuple of its letters
        try:
            old = tuple(old)
        except TypeError:
            pass
    old = prefs_memory.original(owner, attr, old, value)  # the person's own value, even after a restart
    _snap.append((owner, attr, old))
    try:
        setattr(owner, attr, value)
    except (TypeError, ValueError):
        _snap.pop()


def _wears_blenda(ui):
    """The theme already holds Blenda's colours (saved into the preferences by Blender's auto-save in an older
    version), with nothing kept on disk to go back to."""
    try:
        return (prefs_memory.original_unknown(ui.wcol_menu_back, "inner")
                and all(abs(a - b) < 1e-3 for a, b in zip(ui.wcol_menu_back.inner, MENU_BACK))
                and all(abs(a - b) < 1e-3 for a, b in zip(ui.wcol_numslider.item, (0.329, 0.353, 0.60, 1.0))))
    except (AttributeError, TypeError):
        return False


def apply():
    th = bpy.context.preferences.themes[0]
    ui = th.user_interface
    if _wears_blenda(ui):                                 # Blender's own theme is the original then
        try:
            bpy.ops.preferences.reset_default_theme()
        except RuntimeError as e:
            print("Blenda 4D: theme reset", e)
        prefs_memory.begin()                              # the theme's structs may be new after the reset
        th = bpy.context.preferences.themes[0]
        ui = th.user_interface
    # the tools column lives in the viewport's toolbar strip: solid beside the view, not floating over it
    _set(bpy.context.preferences.system, "use_region_overlap", False)
    for name in ("wcol_regular", "wcol_tool", "wcol_toolbar_item", "wcol_text", "wcol_num", "wcol_numslider",
                 "wcol_option", "wcol_toggle", "wcol_box", "wcol_menu", "wcol_pulldown", "wcol_menu_back",
                 "wcol_menu_item", "wcol_tab", "wcol_list_item", "wcol_scroll", "wcol_progress", "wcol_tooltip",
                 "wcol_radio", "wcol_pie_menu"):
        w = getattr(ui, name, None)
        if w is None:
            continue
        _set(w, "inner", FIELD)
        _set(w, "inner_sel", SEL)
        _set(w, "outline", OUTLINE)
        _set(w, "text", TEXT)
        _set(w, "text_sel", SEL_TEXT)
        _set(w, "item", ACCENT)
        _set(w, "show_shaded", False)
        _set(w, "roundness", 0.15)
    for name in ("wcol_tool", "wcol_toggle", "wcol_regular"):     # buttons that stay pressed while on: a stronger
        w = getattr(ui, name)                                    # fill, seen at a glance; no light outline
        _set(w, "inner_sel", PRESSED)
        _set(w, "outline_sel", OUTLINE)
    _set(th.view_3d, "camera", (0.89, 0.843, 0.796))
    # Object Manager names: selected = orange, active = bright
    _set(ui.wcol_list_item, "outline", (0, 0, 0, 0))          # trees are plain rows, no boxes
    _set(ui.wcol_list_item, "inner", (0, 0, 0, 0))
    _set(ui.wcol_option, "outline", (0.45, 0.45, 0.45))       # an unchecked box must be seen on the panel
    _set(ui.wcol_regular, "text_sel", OM_SEL)
    _set(ui.wcol_regular, "text", (0.651, 0.651, 0.651))      # manager menus are a6a6a6
    _set(ui.wcol_radio, "text_sel", OM_ACTIVE)
    _set(ui.wcol_radio, "inner_sel", (0, 0, 0, 0))
    _set(ui.wcol_menu_back, "inner", MENU_BACK)
    _set(ui.wcol_menu_back, "outline", (0.212, 0.212, 0.212, 1.0))
    # menus: flat rows on the menu background, a grey band on the hovered row
    _set(ui.wcol_menu_item, "inner", (0, 0, 0, 0))
    _set(ui.wcol_menu_item, "outline", (0, 0, 0, 0))
    _set(ui.wcol_menu_item, "inner_sel", MENU_HOVER)
    _set(ui.wcol_tooltip, "inner", PANEL)
    _set(ui.wcol_pulldown, "inner", (0, 0, 0, 0))
    _set(ui.wcol_tab, "inner", PANEL)
    _set(ui.wcol_tab, "inner_sel", (0.24, 0.24, 0.24, 1.0))
    # Attribute Manager value fields: #1c1c1c boxes with centred #cccccc text; sliders keep the blue fill
    for name in ("wcol_num", "wcol_text"):
        w = getattr(ui, name)
        _set(w, "inner", (0.11, 0.11, 0.11, 1.0))
        _set(w, "text", (0.80, 0.80, 0.80, 1.0))
        _set(w, "roundness", 0.1)
    _set(ui.wcol_numslider, "inner", (0.11, 0.11, 0.11, 1.0))
    _set(ui.wcol_numslider, "item", (0.329, 0.353, 0.60, 1.0))
    _set(ui.wcol_numslider, "inner_sel", (0.16, 0.16, 0.16, 1.0))   # while dragged: dark, so the blue fill stays seen
    _set(ui, "widget_emboss", (0, 0, 0, 0))
    # keyed, animated or driven values keep their own field colour: the key diamond beside the name shows the state
    # (keyrows.py), as in the reference app; Blender tints the field yellow or green instead
    _set(ui.wcol_state, "blend", 0.0)
    _set(ui, "editor_border", (0.09, 0.09, 0.09))
    _set(ui, "editor_outline", (0.09, 0.09, 0.09))
    _set(ui, "editor_outline_active", (0.09, 0.09, 0.09))
    for sp_name in ("view_3d", "properties", "dopesheet_editor", "outliner", "image_editor", "node_editor",
                    "text_editor", "spreadsheet", "preferences", "info", "file_browser"):
        sp = getattr(th, sp_name, None)
        if sp is None:
            continue
        s = sp.space
        _set(s, "header", PANEL)
        _set(s, "header_text", TEXT)
        _set(s, "header_text_hi", SEL_TEXT)
        _set(s, "text", TEXT)
        _set(s, "text_hi", SEL_TEXT)
        _set(s, "title", TEXT)
        _set(s, "back", PANEL)
        _set(s, "button", PANEL)
        _set(s, "button_text", TEXT)
        _set(s, "button_title", TEXT)
        _set(s, "navigation_bar", PANEL)
        _set(s, "execution_buts", PANEL)
        _set(s, "tab_active", (0.24, 0.24, 0.24))
        _set(s, "tab_inactive", PANEL[:3])
        _set(s, "tab_back", PANEL)
        _set(s, "tab_outline", (0.09, 0.09, 0.09))
        sp2 = getattr(sp, "space_list", None)
    v3 = th.view_3d
    _set(v3.space.gradients, "high_gradient", VIEW)
    _set(v3.space.gradients, "background_type", "SINGLE_COLOR")
    _set(v3, "grid", (0.30, 0.30, 0.30, 0.5))
    _set(v3, "wire", (0.0, 0.0, 0.0))
    # selection outline #af5710
    _set(v3, "object_selected", (0.686, 0.341, 0.063))
    _set(v3, "object_active", (0.686, 0.341, 0.063))
    _set(v3, "empty", (0.6, 0.6, 0.6))
    _set(th.topbar.space, "header", PANEL)
    _set(th.topbar.space, "back", PANEL)
    _set(th.statusbar.space, "header", PANEL_DARK)
    _set(th.statusbar.space, "header_text", TEXT_DIM)
    _set(th.properties.space, "back", OM_BACK)      # managers: 2b2b2b
    _set(th.properties, "match", ACCENT[:3])
    _set(th.properties, "active_modifier", ACCENT)
    _set(th.dopesheet_editor.space, "back", PANEL)
    _set(th.dopesheet_editor, "time_scrub_background", PANEL_DARK)
    _set(th.dopesheet_editor, "frame_current", ACCENT[:3])
    _set(th.dopesheet_editor, "grid", (0.22, 0.22, 0.22))
    _set(th.dopesheet_editor, "preview_range", (0.3, 0.3, 0.3, 0.3))
    _set(th.dopesheet_editor, "view_sliders", PANEL)
    clear = (0.0, 0.0, 0.0, 0.0)
    for sp_name in ("view_3d", "properties", "dopesheet_editor", "outliner", "image_editor", "node_editor",
                    "text_editor", "spreadsheet", "preferences", "info", "file_browser", "topbar", "statusbar"):
        sp = getattr(th, sp_name, None)
        pc = getattr(getattr(sp, "space", None), "panelcolors", None)
        if pc is not None:
            _set(pc, "header", clear)
            _set(pc, "back", clear)
            _set(pc, "sub_back", clear)
    _set(ui, "panel_roundness", 0.0)
    _set(ui, "icon_alpha", 1.0)
    # icons: full colour so the colour hierarchy shows (tinted copies in icons.py, tool accents); Blender's own icon
    # categories are set to the plain icon grey, so only the hierarchy's colours stand out
    _set(ui, "icon_saturation", 1.0)
    for cat in ("icon_object", "icon_object_data", "icon_modifier", "icon_shading", "icon_folder", "icon_scene",
                "icon_collection"):
        _set(ui, cat, TEXT + (1.0,))
    _set(ui, "widget_text_cursor", ACCENT[:3])
    _set(ui, "menu_shadow_fac", 0.0)
    # Blenda shows Y up: Blender's Z is shown as Y, so it is green, and Blender's Y is shown as Z, so it is blue.
    # Gizmos, the floor's axis lines and the view axis all take these
    _set(ui, "axis_y", (0.157, 0.565, 1.0))
    _set(ui, "axis_z", (0.545, 0.863, 0.0))
    from . import style
    if style.chosen() == "MODERN":
        _modern(th, ui)


# --- Modern (style.py): laid over Classic's values, measured from the community mock-ups (MODERN_UI.md) -------------
M_BACK = (0.145, 0.145, 0.145, 1.0)     # 252525: every panel, no lines between areas
M_VIEW = (0.255, 0.255, 0.255)          # 414141: the viewport
M_VIEW_HEAD = (0.184, 0.184, 0.184, 1.0)  # 2f2f2f
M_FIELD = (0.118, 0.118, 0.118, 1.0)    # 1e1e1e: value fields and tab strips, fully rounded
M_PILL = (0.286, 0.336, 0.394, 1.0)     # 495665: steel blue, a pressed tool or toggle
M_PUSH = (0.239, 0.239, 0.251, 1.0)     # 3d3d40: a plain push button's fill (dialogs, Attribute Manager buttons)
M_ACCENT = (0.659, 0.753, 0.861, 1.0)   # a8c0dc: steel blue, for what is on: a ticked box, a switch, the text cursor
M_FILL = (0.302, 0.420, 0.580, 1.0)     # 4d6b94: the accent, deeper: a slider's fill under light text
M_CHOSEN = OM_ACTIVE + (1.0,)           # f5c74d: Classic's orange, for what is chosen: the shown tab, the picked choice
M_RAISED = (0.235, 0.235, 0.247, 1.0)   # 3c3c3f: the chosen choice's pill, a little lighter than its strip
M_TEXT = (0.86, 0.86, 0.86, 1.0)        # dcdcdc
M_CLEAR = (0.0, 0.0, 0.0, 0.0)


def _fit(owner, attr, value):
    """_set, with a colour cut to the length the theme keeps (some colours have no alpha)."""
    try:
        n = len(getattr(owner, attr))
    except (AttributeError, TypeError):
        n = None
    if n is not None and isinstance(value, tuple) and len(value) != n:
        value = (value + (1.0,))[:n]
    _set(owner, attr, value)


def _modern(th, ui):
    for name in ("wcol_regular", "wcol_tool", "wcol_toolbar_item", "wcol_text", "wcol_num", "wcol_numslider",
                 "wcol_option", "wcol_toggle", "wcol_box", "wcol_menu", "wcol_pulldown", "wcol_tab", "wcol_radio",
                 "wcol_progress", "wcol_scroll", "wcol_list_item", "wcol_menu_item", "wcol_pie_menu"):
        w = getattr(ui, name, None)
        if w is None:
            continue
        _fit(w, "roundness", 1.0)                       # pills
        _fit(w, "outline", M_CLEAR)                     # no outlines: shapes are told apart by their fill
        _fit(w, "outline_sel", M_CLEAR)
    for name in ("wcol_text", "wcol_num", "wcol_numslider"):        # value fields: dark pills, centred light text
        w = getattr(ui, name)
        _fit(w, "inner", M_FIELD)
        _fit(w, "inner_sel", (0.16, 0.16, 0.16, 1.0))
        _fit(w, "text", M_TEXT)
    _fit(ui.wcol_numslider, "item", M_FILL)             # a slider's fill: the steel-blue accent, deep enough for light text
    _fit(ui.wcol_radio, "inner", M_FIELD)               # page tabs and choice rows: one dark strip, a pill for the chosen
    _fit(ui.wcol_radio, "inner_sel", M_RAISED)         # the chosen one: a raised grey pill, its name in orange
    _fit(ui.wcol_radio, "text", (0.78, 0.78, 0.78))
    _fit(ui.wcol_radio, "text_sel", M_CHOSEN[:3])
    _fit(ui.wcol_list_item, "inner_sel", M_RAISED)     # a list's selected row: quiet grey, its name in orange
    _fit(ui.wcol_list_item, "text_sel", M_CHOSEN[:3])
    for name in ("wcol_toolbar_item", "wcol_toggle"):  # bars: plain icons, a pill on the pressed one
        w = getattr(ui, name)
        _fit(w, "inner", M_CLEAR)
        _fit(w, "inner_sel", M_PILL)
    _fit(ui.wcol_tool, "inner", M_PUSH)                 # push buttons (a dialog's Don't Save and Cancel, Fit Box to
    _fit(ui.wcol_tool, "inner_sel", M_PILL)             # Object) share this colour: a grey button, never bare words
    _fit(ui.wcol_regular, "inner", M_PUSH)              # push buttons: plain grey pills (colour is kept for state)
    _fit(ui.wcol_regular, "inner_sel", M_PILL)
    _fit(ui.wcol_menu, "inner", M_PUSH)                 # dropdowns: plain grey, as push buttons
    _fit(ui.wcol_menu, "text", M_TEXT)
    _fit(ui.wcol_option, "inner", M_FIELD)              # any checkbox left: round, lavender when on
    _fit(ui.wcol_option, "inner_sel", M_PILL)
    _fit(ui.wcol_option, "item", M_ACCENT)
    _fit(ui.wcol_tab, "inner", M_CLEAR)                 # workspace tabs: plain names, the current one in orange
    _fit(ui.wcol_tab, "inner_sel", M_CLEAR)
    _fit(ui.wcol_tab, "text_sel", M_CHOSEN[:3])
    _fit(ui.wcol_menu_back, "inner", M_FIELD)           # menus and pop-ups: rounded, a pill on the hovered row
    _fit(ui.wcol_menu_back, "outline", (0.20, 0.20, 0.20, 1.0))
    _fit(ui.wcol_menu_back, "roundness", 0.35)
    _fit(ui.wcol_menu_item, "inner_sel", M_PILL)
    _fit(ui.wcol_box, "inner", (0.165, 0.165, 0.165, 1.0))   # boxes (lists, hints): a soft card, rounded
    _fit(ui.wcol_box, "roundness", 0.3)
    sq = ui.wcol_pie_menu                               # square tiles: Blenda draws no pie menus, so their style is the
    _fit(sq, "roundness", 0.0)                          # Asset Browser's picture tiles (a picture keeps straight corners)
    _fit(sq, "inner", M_PUSH)
    _fit(sq, "inner_sel", M_PILL)
    _fit(sq, "text", M_TEXT)
    _fit(sq, "text_sel", (1.0, 1.0, 1.0))
    _fit(ui.wcol_tooltip, "inner", M_FIELD)
    _fit(ui.wcol_tooltip, "roundness", 0.35)
    _fit(ui, "widget_text_cursor", M_ACCENT[:3])
    _fit(ui, "menu_shadow_fac", 0.35)
    for v in ("editor_border", "editor_outline", "editor_outline_active"):
        _fit(ui, v, M_BACK[:3])
    for sp_name in ("view_3d", "properties", "dopesheet_editor", "outliner", "image_editor", "node_editor",
                    "text_editor", "spreadsheet", "preferences", "info", "file_browser", "topbar", "statusbar"):
        sp = getattr(th, sp_name, None)
        if sp is None:
            continue
        s = sp.space
        _fit(s, "header", M_BACK)
        _fit(s, "back", M_BACK)
        _fit(s, "button", M_BACK)
        _fit(s, "navigation_bar", M_BACK)
        _fit(s, "execution_buts", M_BACK)
        if hasattr(s, "tab_back"):
            _fit(s, "tab_back", M_BACK)
            _fit(s, "tab_inactive", M_BACK[:3])
            _fit(s, "tab_active", M_PILL[:3])
            _fit(s, "tab_outline", M_BACK[:3])
    _fit(th.view_3d.space, "header", M_VIEW_HEAD)
    _fit(th.view_3d.space.gradients, "high_gradient", M_VIEW)
    _fit(th.statusbar.space, "header", M_BACK)
    _fit(th.dopesheet_editor.space, "back", (0.137, 0.137, 0.137))
    _fit(th.dopesheet_editor, "time_scrub_background", (0.137, 0.137, 0.137, 1.0))
    _fit(th.dopesheet_editor, "frame_current", (0.22, 0.533, 0.839))   # #3888d6, the mock-up's playhead blue
    _fit(th.dopesheet_editor, "view_sliders", M_BACK)
    _node_editor(th.node_editor)
    _fit(th.properties, "match", M_ACCENT[:3])
    _fit(th.properties, "active_modifier", M_ACCENT)
    _fit(ui, "panel_roundness", 0.4)


def _hex(h):
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


# Node Editor, from Joseph's node mock-up (2 December 2026): a near-black canvas with no grid to speak of, nodes the panel
# grey with no outline, and quieter header colours. The mock-up shows input, output, texture, shader and Mix nodes; the
# other kinds take the same strength (about 60% bright, half saturated) in their own Blender hue.
M_NODE_HEADS = {"input_node": "a8595f", "output_node": "a8595f", "texture_node": "a36938", "shader_node": "40854c",
                "color_node": "616161", "converter_node": "467a8c", "vector_node": "5a5a99", "geometry_node": "3f8c78",
                "attribute_node": "4a5a8c", "group_node": "6b8c46", "script_node": "468080", "filter_node": "7a5a99",
                "matte_node": "8c5a5a", "distor_node": "4a8085", "pattern_node": "8c7a46"}
M_NODE_CANVAS = _hex("151515")


def _node_editor(ne):
    _fit(ne.space, "back", M_NODE_CANVAS)
    _fit(ne, "grid", _hex("1b1b1b"))                    # the grid barely there, as in the mock-up
    _fit(ne, "node_backdrop", M_BACK)
    _fit(ne, "node_outline", M_CLEAR)
    _fit(ne, "wire", M_NODE_CANVAS + (1.0,))            # a wire's edge and an unselected node's edge melt into the canvas
    for attr, h in M_NODE_HEADS.items():
        if hasattr(ne, attr):
            _fit(ne, attr, _hex(h))


def restore():
    while _snap:
        owner, attr, old = _snap.pop()
        try:
            setattr(owner, attr, old)
        except (TypeError, ValueError, ReferenceError):
            pass


# type colours: an object's viewport frame is drawn in its type's colour; selected frames are lifted toward white.
TYPE_GENERATOR = (0.55, 0.91, 0.38, 1.0)
TYPE_DEFORMER = (0.67, 0.56, 0.99, 1.0)
TYPE_FIELD = (0.97, 0.60, 0.80, 1.0)


def lifted(color, amount=0.45):
    """The selected state of a type colour: the same hue, lighter."""
    return tuple(c + (1.0 - c) * amount for c in color[:3]) + (color[3] if len(color) > 3 else 1.0,)


def dimmed(color, amount=0.72):
    return tuple(c * amount for c in color[:3]) + (color[3] if len(color) > 3 else 1.0,)
