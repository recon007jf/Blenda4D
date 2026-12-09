# SPDX-License-Identifier: GPL-3.0-or-later
"""Node previews in Modern (style.py), as in Joseph's node mock-up (2 December 2026).

Every previewed node has a rounded card above its header, a little apart from it:
  2D nodes      (textures, colours, inputs: anything that gives a colour or a value) show their result flat, as a
                picture with rounded corners inside the card
  shader nodes  (anything that gives a shader, and the Material Output) show a 3D shader ball on a darker square in
                the middle of the card, the card as tall as a standard node is wide

Blender draws node previews with one shape for the whole editor: Modern sets it to flat, which gives the 2D pictures,
and this module draws the cards over them. A shader node's ball is Blender's own material preview render of a hidden
copy of the material with that node wired to the output (".b4d_ball..." copies, gone once their ball is rendered). The
node feeding the output and the Material Output share the material's own ball. Classic keeps Blender's 3D previews."""
import time

import bpy
import gpu
from gpu_extras.batch import batch_for_shader

from . import style

def can_preview(scene, node):
    """A preview for this node: it is one of Blender's own. An add-on renderer's shader node (RenderMan's PxrSurface)
    has nothing Blender can draw, and its preview would stay an empty square. Blender's own nodes keep theirs with
    any renderer (their balls are Blender's material preview renders)."""
    return node.bl_idname.startswith(("ShaderNode", "NodeGroup", "NodeReroute"))


TEMP = ".b4d_ball"
CARD = (0.192, 0.192, 0.192, 1.0)        # #313131, measured on the mock-up
INSET = (0.145, 0.145, 0.145, 1.0)       # #252525: the square behind a shader ball
PAD = 0.09                               # picture inset in the card, as a share of the node's width
GAP = 0.015                              # canvas between the card and the header
ROUND = 0.06                             # corner radius of the card, as a share of its width
BALL_PAD = 0.10                          # the ball's square inside the card, as a share of the card's height
BALL = 0.93                              # the rendered ball picture over its square (the ball fills ~82% of it)
STANDARD = 140.0                         # a standard node's width: shader cards are this tall at most
SETTLE = 0.35                            # seconds without changes before a ball is rendered again

_ver = {}                                # material name -> changes seen
_changed = {}                            # material name -> time of the last change
_balls = {}                              # (material, source node) -> (version, GPU texture or None)
_pending = {}                            # key -> (copy's name, version, started)
_want = {}                               # key -> (material, source node, last drawn)
_handles = []


def shape():
    """The shape Blenda gives node previews: flat in Modern (the cards are drawn over it), Blender's 3D in Classic."""
    return "FLAT" if style.is_modern() else "3D"


def restyle():
    """Blenda's node editors (the node tabs and the Node Editor window) to the current style's preview shape."""
    from . import nodetabs, nodewin
    for window in bpy.context.window_manager.windows:
        screen = window.screen
        for area in screen.areas:
            if area.type != "NODE_EDITOR" or not (screen.get(nodewin.KEY) or nodetabs.editor(screen) == area):
                continue
            ov = area.spaces.active.overlay
            if hasattr(ov, "preview_shape") and ov.preview_shape != shape():
                ov.preview_shape = shape()
            area.tag_redraw()


# --- which ball a node shows -------------------------------------------------------------------------------------------
def _is_ball(node):
    return node.type == "OUTPUT_MATERIAL" or any(o.type == "SHADER" and o.enabled for o in node.outputs)


def _output(tree):
    outs = [n for n in tree.nodes if n.type == "OUTPUT_MATERIAL"]
    return next((n for n in outs if n.is_active_output), outs[0] if outs else None)


def _source(tree, node):
    """The node to wire to the output for this node's ball; "" for the material as it is."""
    if node.type == "OUTPUT_MATERIAL":
        return ""
    out = _output(tree)
    links = out.inputs["Surface"].links if out is not None else ()
    if links and links[0].from_node == node:
        return ""
    return node.name


def _ball(mat, src):
    key = (mat.name, src)
    _want[key] = (mat.name, src, time.monotonic())
    if not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=0.05)
    hit = _balls.get(key)
    return hit[1] if hit is not None else None


def _start(key):
    name, src = key
    mat = bpy.data.materials.get(name)
    if mat is None or mat.node_tree is None:
        return
    copy = mat.copy()
    copy.name = TEMP
    tree = copy.node_tree
    if src:
        node, out = tree.nodes.get(src), _output(tree)
        if out is None:
            out = tree.nodes.new("ShaderNodeOutputMaterial")
        sock = next((o for o in node.outputs if o.type == "SHADER" and o.enabled), None) if node is not None else None
        if sock is not None:
            tree.links.new(sock, out.inputs["Surface"])
    import numpy as np
    p = copy.preview_ensure()
    w, h = p.image_size
    if w and h:                                          # the copy keeps the material's ball: cleared, to see the new one
        p.image_pixels_float.foreach_set(np.zeros(w * h * 4, np.float32))
    copy.asset_generate_preview()
    _pending[key] = (copy.name, _ver.get(name, 0), time.monotonic())


def _pixels(mat):
    import numpy as np
    p = mat.preview
    if p is None:
        return None
    w, h = p.image_size
    if not w or not h:
        return None
    a = np.empty(w * h * 4, np.float32)
    p.image_pixels_float.foreach_get(a)
    if not a[3::4].any():
        return None
    return w, h, a


def _texture(img):
    w, h, a = img
    return gpu.types.GPUTexture((w, h), format="RGBA32F", data=gpu.types.Buffer("FLOAT", w * h * 4, a.tolist()))


def _redraw():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "NODE_EDITOR":
                area.tag_redraw()


def _tick():
    now = time.monotonic()
    done = False
    for key, (name, ver, t0) in list(_pending.items()):
        copy = bpy.data.materials.get(name)
        img = _pixels(copy) if copy is not None else None
        if img is None and copy is not None and now - t0 < 15.0:
            continue
        _balls[key] = (ver, _texture(img) if img is not None else None)
        del _pending[key]
        if copy is not None:
            bpy.data.materials.remove(copy)
        done = True
    for key, (name, src, seen) in list(_want.items()):
        if now - seen > 5.0:                             # not drawn for a while: off screen
            del _want[key]
            continue
        hit = _balls.get(key)
        if key in _pending or (hit is not None and hit[0] == _ver.get(name, 0)):
            continue
        if now - _changed.get(name, 0.0) < SETTLE or len(_pending) >= 2:
            continue
        _start(key)
    if done:
        _redraw()
    return 0.2 if (_want or _pending) else None


@bpy.app.handlers.persistent
def _on_change(scene, depsgraph):
    for u in depsgraph.updates:
        idb = getattr(u.id, "original", None)
        if isinstance(idb, bpy.types.Material):
            name = idb.name
        elif isinstance(idb, bpy.types.ShaderNodeTree):
            name = next((m.name for m in bpy.data.materials if m.node_tree == idb), None)
        else:
            continue
        if name and not name.startswith(TEMP):
            _ver[name] = _ver.get(name, 0) + 1
            _changed[name] = time.monotonic()


@bpy.app.handlers.persistent
def _sweep(*_a):
    """Copies left from an earlier session (saved files keep none: they have no users)."""
    for m in [m for m in bpy.data.materials if m.name.startswith(TEMP)]:
        if not any(p[0] == m.name for p in _pending.values()):
            bpy.data.materials.remove(m)


# --- drawing -----------------------------------------------------------------------------------------------------------
def _outline(x0, y0, x1, y1, r, steps=6):
    import math
    r = max(0.0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
    pts = []
    for cx, cy, a0 in ((x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180), (x1 - r, y0 + r, 270)):
        for i in range(steps + 1):
            a = math.radians(a0 + i * 90.0 / steps)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def _fill(rect, r, color):
    sh = gpu.shader.from_builtin("UNIFORM_COLOR")
    batch = batch_for_shader(sh, "TRI_FAN", {"pos": _outline(*rect, r)})
    sh.uniform_float("color", color)
    batch.draw(sh)


def _ring(outer, r_out, inner, r_in, color):
    """The band between two rounded rectangles."""
    a, b = _outline(*outer, r_out), _outline(*inner, r_in)
    pts = []
    for p, q in zip(a + a[:1], b + b[:1]):
        pts += [p, q]
    sh = gpu.shader.from_builtin("UNIFORM_COLOR")
    batch = batch_for_shader(sh, "TRI_STRIP", {"pos": pts})
    sh.uniform_float("color", color)
    batch.draw(sh)


def _image(tex, x0, y0, x1, y1):
    sh = gpu.shader.from_builtin("IMAGE")
    batch = batch_for_shader(sh, "TRI_FAN", {"pos": ((x0, y0), (x1, y0), (x1, y1), (x0, y1)),
                                             "texCoord": ((0, 0), (1, 0), (1, 1), (0, 1))})
    sh.uniform_sampler("image", tex)
    batch.draw(sh)


def _draw():
    ctx = bpy.context
    if not style.is_modern():
        return
    from . import nodetabs, nodewin
    sp, reg = ctx.space_data, ctx.region
    if sp is None or reg is None or not sp.overlay.show_previews or not sp.overlay.show_overlays:
        return
    if getattr(sp.overlay, "preview_shape", "FLAT") != "FLAT" or sp.tree_type != "ShaderNodeTree":
        return
    exp = getattr(ctx.preferences, "experimental", None)
    if exp is not None and not getattr(exp, "use_shader_node_previews", True):
        return
    mat = nodewin.material_of(ctx.screen) or nodetabs.material_of(ctx.screen)
    tree = sp.edit_tree
    if mat is None or tree is None:
        return
    balls = tree == mat.node_tree and sp.shader_type == "OBJECT"
    th = ctx.preferences.themes[0].node_editor
    canvas = (*th.space.back[:3], 1.0)
    s = nodewin._ui()
    v2d = reg.view2d
    active = tree.nodes.active
    gpu.state.blend_set("ALPHA")
    for node in tree.nodes:
        if not getattr(node, "show_preview", False) or node.hide or node.type in {"FRAME", "REROUTE", "GROUP_INPUT",
                                                                                  "GROUP_OUTPUT"}:
            continue
        if not can_preview(ctx.scene, node):            # nothing to show: no empty card either
            continue
        x0, _y0, x1, y1 = nodewin._node_rect(node, s)
        ax, ay = v2d.view_to_region(x0, y1, clip=False)
        bx, _by = v2d.view_to_region(x1, y1, clip=False)
        w = bx - ax
        if w < 24 or ay > reg.height + w or ay + w * 1.2 < 0:
            continue
        base = ay + 2 * s                                # Blender's header reaches a pixel above the node's top
        gap = max(1.0, round(GAP * w))
        cover = (ax - 1, base, bx + 1, ay + w + 4 * s)   # all of Blender's flat preview and its frame
        ball = balls and _is_ball(node)
        tall = min(w, w * STANDARD / max(1.0, node.width)) if ball else w
        card = (ax, base + gap, bx, base + gap + tall)
        r = ROUND * w
        if ball:
            _fill(cover, 0, canvas)
        else:
            _ring(cover, 0, card, r, canvas)
        if node.select:
            edge = (*(th.node_active if node == active else th.node_selected)[:3], 1.0)
            k = max(1.0, 1.5 * s)
            _ring((card[0] - k, card[1] - k, card[2] + k, card[3] + k), r + k, card, r, edge)
        if ball:
            _fill(card, r, CARD)
            pad = BALL_PAD * tall
            q = tall - 2 * pad
            cx = (ax + bx) / 2
            sq = (cx - q / 2, card[1] + pad, cx + q / 2, card[1] + pad + q)
            _fill(sq, 0.07 * q, INSET)
            tex = _ball(mat, _source(tree, node))
            if tex is not None:
                cy = (sq[1] + sq[3]) / 2
                h = q * BALL / 2
                _image(tex, cx - h, cy - h, cx + h, cy + h)
                gpu.state.blend_set("ALPHA")
        else:
            pad = max(PAD * w, gap + 6 * s + 1)          # inside Blender's picture on every side
            hole = (card[0] + pad, card[1] + pad, card[2] - pad, card[3] - pad)
            _ring(card, r, hole, 0.6 * r, CARD)
    gpu.state.blend_set("NONE")


def register():
    _handles.append(bpy.types.SpaceNodeEditor.draw_handler_add(_draw, (), "WINDOW", "POST_PIXEL"))
    if _on_change not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_change)
    if _sweep not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_sweep)


def unregister():
    while _handles:
        bpy.types.SpaceNodeEditor.draw_handler_remove(_handles.pop(), "WINDOW")
    for lst, fn in ((bpy.app.handlers.depsgraph_update_post, _on_change), (bpy.app.handlers.load_post, _sweep)):
        if fn in lst:
            lst.remove(fn)
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)
    for name, _v, _t in list(_pending.values()):
        m = bpy.data.materials.get(name)
        if m is not None:
            bpy.data.materials.remove(m)
    _pending.clear()
    _want.clear()
    _balls.clear()
