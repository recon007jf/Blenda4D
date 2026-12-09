# SPDX-License-Identifier: GPL-3.0-or-later
"""Material pictures with RenderMan as the renderer.

RenderMan's add-on makes no material previews in Blender (its own preview renderer is switched off and marked as
unfinished), so the Material Manager, the material page and the asset pictures would stay empty. As for Octane, each
material gets a shaded ball drawn from its own values: the RenderMan surface's colour, roughness and metalness, or
the Principled BSDF's when it has no RenderMan surface."""
import bpy

RMAN = "PRMAN_RENDER"


def _val(node, *names):
    for n in names:
        v = getattr(node, n, None)
        if v is None:
            sock = node.inputs.get(n)
            v = getattr(sock, "default_value", None) if sock is not None else None
        if v is not None:
            return v
    return None


def _rgb(v, fallback=(0.7, 0.7, 0.7)):
    try:
        return tuple(float(c) for c in v[:3]) if len(v) >= 3 else fallback
    except TypeError:
        return fallback


def _surface(mat):
    nodes = mat.node_tree.nodes
    out = next((n for n in nodes if n.bl_idname == "RendermanOutputNode"), None)
    if out is not None and out.inputs and out.inputs[0].is_linked:
        return out.inputs[0].links[0].from_node
    out = next((n for n in nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None)
    if out is not None and out.inputs[0].is_linked:
        return out.inputs[0].links[0].from_node
    return None


def ball(mat):
    scene = bpy.context.scene
    if scene is None or scene.render.engine != RMAN or not mat.use_nodes or mat.node_tree is None:
        return None
    node = _surface(mat)
    base, rough, metal = (0.7, 0.7, 0.7), 0.3, 0.0
    if node is not None:
        kind = node.bl_idname
        if kind.startswith("PxrSurface") or kind.startswith("PxrLayerSurface"):
            gain = _val(node, "diffuseGain")
            gain = float(gain) if isinstance(gain, (int, float)) else 1.0
            diff = tuple(c * gain for c in _rgb(_val(node, "diffuseColor")))
            face = _rgb(_val(node, "specularFaceColor"), (0.0, 0.0, 0.0))
            r = _val(node, "specularRoughness")
            rough = float(r) if isinstance(r, (int, float)) else 0.2
            if max(diff) < 0.05 and max(face) > 0.2:           # no diffuse, coloured reflection: a metal
                base, metal = face, 1.0
            else:
                base = diff
        elif kind.startswith("PxrDisney") or kind.startswith("PxrUnified"):
            base = _rgb(_val(node, "baseColor"))
            r, m = _val(node, "roughness"), _val(node, "metallic")
            rough = float(r) if isinstance(r, (int, float)) else 0.3
            metal = float(m) if isinstance(m, (int, float)) else 0.0
        elif kind.startswith("Pxr"):
            base = _rgb(_val(node, "diffuseColor", "emitColor", "baseColor", "refractionColor", "transmissionColor"))
        else:                                                  # Blender's own shader (Principled BSDF and the like)
            base = _rgb(_val(node, "Base Color", "Color"))
            r, m = _val(node, "Roughness"), _val(node, "Metallic")
            rough = float(r) if isinstance(r, (int, float)) else 0.5
            metal = float(m) if isinstance(m, (int, float)) else 0.0
    from . import octane_live
    return octane_live.paint(base, rough, metal)


def register():
    from . import matman
    if ball not in matman.BALLS:
        matman.BALLS.append(ball)


def unregister():
    from . import matman
    if ball in matman.BALLS:
        matman.BALLS.remove(ball)


_off = set()                                       # node editors whose previews this turned off (area pointers)


def sync_editors():
    """With RenderMan rendering, Blender draws no node previews: every node's preview would be an empty square, so
    the shader Node Editors hide them, and show them again once another renderer is chosen."""
    wm = bpy.context.window_manager
    if wm is None:
        return
    for w in wm.windows:
        rman = w.scene.render.engine == RMAN
        for a in w.screen.areas:
            if a.type != "NODE_EDITOR":
                continue
            sp = a.spaces.active
            if getattr(sp, "tree_type", "") != "ShaderNodeTree":
                continue
            key = a.as_pointer()
            if rman and sp.overlay.show_previews:
                sp.overlay.show_previews = False
                _off.add(key)
            elif not rman and key in _off:
                sp.overlay.show_previews = True
                _off.discard(key)
