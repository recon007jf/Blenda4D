# SPDX-License-Identifier: GPL-3.0-or-later
"""Hit Marks: particles leave marks where they hit a surface. Every hit adds to a vertex map on the surface
("b4d_hit_map", 0 to 1) round where it landed (Radius, softly falling off); the map builds up as hits keep coming
(a beam held on one spot) and fades by Fade each second (a spot cooling). The map darkens the surface towards Scorch
(through the surface's own materials) and pushes it in by Depth (a dent). The map stays on the surface for the user's
own materials and deformers too.

How the hits get there: a Particle Group with a Hit Marks acting on it hands out the points where its particles hit
(loose vertices with "b4d_mark", the same way a Spawn hands particles to another group); the surface's own Geometry
Nodes modifier ("Blenda Hit Marks") reads them from those groups each frame and keeps the map in a simulation."""
import bpy

MOD = "Blenda Hit Marks"
KIND = "pt_hitmarks"
TAG = "b4d_hm"                                          # our nodes in the surface's materials: names start with this


def marks(scene):
    return [o for o in scene.objects if o.get("b4d_type") == KIND]


def sources(h, scene):
    """The Particle Groups whose hits Hit Marks h takes (those it acts on: under one, that one; at the top, all)."""
    from . import particles
    return [g for g in particles.groups(scene) if any(o == h for _k, o in particles.stages_of(g, scene))]


def build(h, scene):
    """The surface's node tree: the map kept in a simulation, the dent, the map stored for the materials."""
    from .particles_nodes import B, _join
    name = f"Blenda Hit Marks [{h.name}]"
    tree = bpy.data.node_groups.get(name) or bpy.data.node_groups.new(name, "GeometryNodeTree")
    tree.nodes.clear()
    tree.interface.clear()
    tree.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    tree.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    tree["b4d_owner"] = h.name
    b = B(tree, scene)
    gi, go = b.new("NodeGroupInput"), b.new("NodeGroupOutput")
    mesh = gi.outputs[0]
    # this frame's hits, from every group it takes them from (in the surface's own space)
    hits = []
    for g in sources(h, scene):
        m2p = b.new("GeometryNodeMeshToPoints", mode="VERTICES")
        b.l.new(b.object_info(g).outputs["Geometry"], m2p.inputs["Mesh"])
        b.put(m2p.inputs["Selection"], b.math("GREATER_THAN", b.attr("b4d_mark", "FLOAT"), 0.5))
        hits.append(m2p.outputs[0])
    hit_pts = _join(b, hits) if hits else b.new("GeometryNodePoints").outputs[0]
    sim_in, sim_out = b.new("GeometryNodeSimulationInput"), b.new("GeometryNodeSimulationOutput")
    sim_in.pair_with_output(sim_out)
    b.l.new(mesh, sim_in.inputs["Geometry"])            # (the first frame: the bare surface, nothing on it)
    dt = sim_in.outputs["Delta Time"]
    pos = b.new("GeometryNodeInputPosition").outputs[0]
    near = b.new("GeometryNodeSampleNearest", domain="POINT")
    b.l.new(hit_pts, near.inputs["Geometry"]); b.put(near.inputs["Sample Position"], pos)
    at = b.new("GeometryNodeSampleIndex", data_type="FLOAT_VECTOR", domain="POINT")
    b.l.new(hit_pts, at.inputs["Geometry"]); b.put(at.inputs["Value"], pos); b.l.new(near.outputs["Index"], at.inputs["Index"])
    # how many hits landed by the same spot this frame (a beam lands dozens a frame on one spot): each hit's
    # nearest vertex, and how many hits share it
    hv = b.new("GeometryNodeSampleNearest", domain="POINT")
    b.l.new(sim_in.outputs["Geometry"], hv.inputs["Geometry"]); b.put(hv.inputs["Sample Position"], pos)
    acc = b.new("GeometryNodeAccumulateField", data_type="FLOAT", domain="POINT")
    acc.inputs["Value"].default_value = 1.0
    b.put(acc.inputs["Group ID"], hv.outputs["Index"])
    many = b.new("GeometryNodeSampleIndex", data_type="FLOAT", domain="POINT")
    b.l.new(hit_pts, many.inputs["Geometry"]); b.put(many.inputs["Value"], acc.outputs["Total"])
    b.l.new(near.outputs["Index"], many.inputs["Index"])
    count = b.new("GeometryNodeAttributeDomainSize", component="POINTCLOUD")
    b.l.new(hit_pts, count.inputs["Geometry"])
    any_hit = b.math("GREATER_THAN", count.outputs["Point Count"], 0.5)
    d = b.vmath("DISTANCE", pos, at.outputs[0])
    fall = b.math("MAXIMUM", b.math("SUBTRACT", 1.0, b.math("DIVIDE", d, b.driven(h, "b4d_hm_radius", "max(var * 0.01, 1e-4)"))), 0.0)
    fall = b.math("MULTIPLY", fall, fall)                 # soft at the rim
    add = b.math("MULTIPLY", b.math("MULTIPLY", b.math("MULTIPLY", fall, any_hit), many.outputs[0]),
                 b.driven(h, "b4d_hm_strength", "var / 100"))
    keep = b.math("POWER", b.driven(h, "b4d_hm_fade", "max(1 - var / 100, 0)"), dt)
    old = b.attr("b4d_hit_map", "FLOAT")
    new = b.math("MINIMUM", b.math("MULTIPLY_ADD", old, keep, add), 1.0)
    state = b.store(sim_in.outputs["Geometry"], "b4d_hit_map", "FLOAT", new)
    b.l.new(state, sim_out.inputs["Geometry"])
    # the map onto this frame's surface (by vertex: the same mesh), the dent along its normal
    si = b.new("GeometryNodeSampleIndex", data_type="FLOAT", domain="POINT")
    b.l.new(sim_out.outputs["Geometry"], si.inputs["Geometry"]); b.put(si.inputs["Value"], b.attr("b4d_hit_map", "FLOAT"))
    b.put(si.inputs["Index"], b.new("GeometryNodeInputIndex").outputs[0])
    out = b.store(mesh, "b4d_hit_map", "FLOAT", si.outputs[0])
    dent = b.new("GeometryNodeSetPosition")
    b.l.new(out, dent.inputs["Geometry"])
    b.put(dent.inputs["Offset"], b.vmath("SCALE", b.new("GeometryNodeInputNormal").outputs["Normal"],
                                         scale=b.math("MULTIPLY", si.outputs[0], b.driven(h, "b4d_hm_depth", "-var * 0.01"))))
    b.l.new(dent.outputs[0], go.inputs[0])
    from .node_arrange import arrange_later
    arrange_later(tree, "grid")                       # laid out when a Node Editor shows it, or before saving
    return tree


def _drive(sock, h, path, expr="var"):
    d = sock.driver_add("default_value").driver
    d.type = "SCRIPTED"
    v = d.variables.new(); v.name = "var"; v.type = "SINGLE_PROP"
    v.targets[0].id = h; v.targets[0].data_path = path
    d.expression = expr


def _materials_on(surface, h):
    """Each of the surface's materials darkens towards Scorch where the map is: a Mix before its Base Color."""
    if not surface.material_slots or all(s.material is None for s in surface.material_slots):
        m = bpy.data.materials.new(f"{surface.name} Surface")
        m.use_nodes = True
        surface.data.materials.append(m)
    for slot in surface.material_slots:
        m = slot.material
        if m is None or not m.use_nodes or m.node_tree is None:
            continue
        nt = m.node_tree
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None or nt.nodes.get(TAG + " Mix") is not None:
            continue
        base = bsdf.inputs["Base Color"]
        attr = nt.nodes.new("ShaderNodeAttribute"); attr.name = TAG + " Map"; attr.attribute_type = "GEOMETRY"
        attr.attribute_name = "b4d_hit_map"; attr.location = bsdf.location.x - 600, bsdf.location.y + 260
        amt = nt.nodes.new("ShaderNodeMath"); amt.name = TAG + " Amount"; amt.operation = "MULTIPLY"
        amt.location = bsdf.location.x - 400, bsdf.location.y + 260
        nt.links.new(attr.outputs["Fac"], amt.inputs[0])
        _drive(amt.inputs[1], h, "b4d_hm_darken", "var / 100")
        mix = nt.nodes.new("ShaderNodeMix"); mix.name = TAG + " Mix"; mix.data_type = "RGBA"
        mix.location = bsdf.location.x - 200, bsdf.location.y + 260
        nt.links.new(amt.outputs[0], mix.inputs["Factor"])
        a_in = mix.inputs[6]                                 # (A and B of the colour mix)
        b_in = mix.inputs[7]
        if base.links:
            nt.links.new(base.links[0].from_socket, a_in)
        else:
            a_in.default_value = base.default_value
        for i in range(3):
            fc = b_in.driver_add("default_value", i).driver
            fc.type = "SCRIPTED"
            v = fc.variables.new(); v.name = "var"; v.type = "SINGLE_PROP"
            v.targets[0].id = h; v.targets[0].data_path = f"b4d_hm_color[{i}]"
            fc.expression = "var"
        nt.links.new(mix.outputs[2], base)


def materials_off(surface):
    """Take our nodes back out of the surface's materials, Base Color as it was."""
    for slot in surface.material_slots:
        m = slot.material
        if m is None or m.node_tree is None:
            continue
        nt = m.node_tree
        mix = nt.nodes.get(TAG + " Mix")
        if mix is None:
            continue
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        a_in = mix.inputs[6]
        if bsdf is not None:
            base = bsdf.inputs["Base Color"]
            if a_in.links:
                nt.links.new(a_in.links[0].from_socket, base)
            else:
                for l in list(base.links):
                    nt.links.remove(l)
                base.default_value = a_in.default_value
        for n in [n for n in nt.nodes if n.name.startswith(TAG)]:
            nt.nodes.remove(n)


def _proxy_on(s):
    """The surface's unmarked stand-in: its own mesh without the marks, which particles hit and flow on. Internal,
    never drawn or rendered, following the surface."""
    p = s.get("b4d_hm_proxy")
    if isinstance(p, bpy.types.Object) and p.name in bpy.data.objects:
        return p
    p = bpy.data.objects.new(f"{s.name} (unmarked)", s.data)
    rbw = bpy.context.scene.rigidbody_world
    rb = rbw.collection if rbw is not None else None
    for c in s.users_collection:                       # (not the Rigid Body world's collection: it is no body)
        if c != rb:
            c.objects.link(p)
    if not p.users_collection:
        bpy.context.scene.collection.objects.link(p)
    p.matrix_world = s.matrix_world                  # (copied, not parented: a parent would tie it to the Rigid
    p["b4d_internal"] = True                          # Body world the surface is in, and that to the marks)
    p.hide_render = True
    p.hide_select = True
    try:
        p.hide_set(True)                               # (hidden in the view layer: still worked out, for the particles)
    except RuntimeError:
        pass
    s["b4d_hm_proxy"] = p
    return p


def _proxy_off(s):
    p = s.get("b4d_hm_proxy")
    if isinstance(p, bpy.types.Object) and p.name in bpy.data.objects:
        bpy.data.objects.remove(p)
    if "b4d_hm_proxy" in s:
        del s["b4d_hm_proxy"]


def follow(scene):
    """The unmarked stand-ins keep to their surfaces (each frame, and on every sync)."""
    for o in scene.objects:
        p = o.get("b4d_hm_proxy")
        if isinstance(p, bpy.types.Object) and p.name in bpy.data.objects and p.matrix_world != o.matrix_world:
            p.matrix_world = o.matrix_world


def _signature(h, scene):
    s = h.b4d_hm_object
    return [s.name if s else "", ",".join(g.name for g in sources(h, scene))]


def sync(scene):
    """Each Hit Marks' surface carries its modifier (rebuilt when what it reads changes); a surface no Hit Marks points
    at any more gets its modifier and material nodes taken off."""
    wanted = {}
    follow(scene)
    for h in marks(scene):
        s = h.b4d_hm_object
        if s is None or s.type != "MESH" or not h.get("_b4d_enabled", True) or h.hide_viewport:
            continue
        wanted[s.name] = h
        mod = s.modifiers.get(MOD)
        sig = _signature(h, scene)
        if mod is None or mod.node_group is None or mod.node_group.get("b4d_owner") != h.name or list(h.get("b4d_hm_sig", [])) != sig:
            if mod is None:
                _proxy_on(s)
                mod = s.modifiers.new(MOD, "NODES")
            mod.node_group = build(h, scene)
            h["b4d_hm_sig"] = sig
            _materials_on(s, h)
    for o in scene.objects:
        mod = o.modifiers.get(MOD) if o.type == "MESH" else None
        if mod is not None and o.name not in wanted:
            o.modifiers.remove(mod)
            materials_off(o)
            _proxy_off(o)
