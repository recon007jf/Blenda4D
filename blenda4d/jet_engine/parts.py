# SPDX-License-Identifier: GPL-3.0-or-later
# The nozzle's parts, built on rig.py's armature. Each part is its own mesh object parented to its bone;
# the twelve copies of a part share one mesh.
import math
import bmesh
import bpy
from mathutils import Vector, Matrix
from . import rig as nr

TAU = math.tau
PITCH = TAU / (2 * nr.N)


# ---------- materials ----------
def _mat(name, base, metal, rough, streak=None, heat=None, soot=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Metallic"].default_value = metal
    tc = nt.nodes.new("ShaderNodeTexCoord")
    # long streaks along the engine: noise squashed along x
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.35, 3.0, 3.0)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 3.0
    nz.inputs["Detail"].default_value = 4.0
    nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
    col = nt.nodes.new("ShaderNodeMix")
    col.data_type = "RGBA"
    col.inputs[6].default_value = (*base, 1)
    col.inputs[7].default_value = (*(streak or base), 1)
    fac = nt.nodes.new("ShaderNodeMapRange")
    fac.inputs["From Min"].default_value, fac.inputs["From Max"].default_value = 0.40, 0.70
    nt.links.new(nz.outputs["Fac"], fac.inputs["Value"])
    nt.links.new(fac.outputs["Result"], col.inputs[0])
    out = col.outputs[2]
    if heat or soot:
        # along the engine: x = 0 at the hinge, 1 at the exit
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        nt.links.new(sep.outputs["X"], ramp.inputs["Fac"])
        els = ramp.color_ramp.elements
        stops = heat or soot
        els[0].position, els[0].color = stops[0][0], (*stops[0][1], 1)
        els[1].position, els[1].color = stops[-1][0], (*stops[-1][1], 1)
        for p, c in stops[1:-1]:
            e = els.new(p)
            e.color = (*c, 1)
        mul = nt.nodes.new("ShaderNodeMix")
        mul.data_type, mul.blend_type = "RGBA", "MULTIPLY"
        mul.inputs[0].default_value = 1.0
        nt.links.new(out, mul.inputs[6])
        nt.links.new(ramp.outputs["Color"], mul.inputs[7])
        out = mul.outputs[2]
    nt.links.new(out, bsdf.inputs["Base Color"])
    rr = nt.nodes.new("ShaderNodeMapRange")
    rr.inputs["To Min"].default_value, rr.inputs["To Max"].default_value = rough - 0.05, rough + 0.06
    nt.links.new(nz.outputs["Fac"], rr.inputs["Value"])
    nt.links.new(rr.outputs["Result"], bsdf.inputs["Roughness"])
    return m


def materials():
    return {
        # outer skirt: gunmetal, a faint straw-to-blue heat tint at the hot end
        "outer": _mat("Nozzle Outer", (0.13, 0.125, 0.12), 1.0, 0.30, streak=(0.10, 0.097, 0.095),
                      heat=[(0.0, (1, 1, 1)), (0.55, (1.0, 0.95, 0.85)), (0.85, (0.80, 0.78, 0.95)), (1.05, (0.55, 0.50, 0.55))]),
        # gas side: scorched near-black with pale heat patches
        "inner": _mat("Nozzle Inner", (0.025, 0.022, 0.02), 0.4, 0.72, streak=(0.09, 0.085, 0.08)),
        "seal": _mat("Nozzle Seal", (0.04, 0.037, 0.034), 0.4, 0.65, streak=(0.12, 0.11, 0.10)),
        "groove": _mat("Nozzle Groove", (0.03, 0.028, 0.026), 0.5, 0.75),
        "band": _mat("Nozzle Band", (0.16, 0.16, 0.17), 1.0, 0.22, streak=(0.13, 0.13, 0.14)),
        "casing": _mat("Engine Casing", (0.50, 0.50, 0.50), 1.0, 0.35, streak=(0.40, 0.40, 0.41)),
        "liner": _mat("Afterburner Liner", (0.035, 0.03, 0.028), 0.6, 0.7, streak=(0.12, 0.10, 0.09)),
        "chrome": _mat("Actuator Rod", (0.85, 0.85, 0.86), 1.0, 0.10),
        "steel": _mat("Actuator Body", (0.35, 0.36, 0.37), 1.0, 0.35, streak=(0.28, 0.28, 0.29)),
    }


# ---------- geometry helpers (all built at angle 0, radial = +Y) ----------
def P(x, r, a):
    return Vector((x, r * math.cos(a), r * math.sin(a)))


class Mesh:
    def __init__(self):
        self.bm = bmesh.new()

    def grid(self, rows, closed_u=False, closed_v=False, flip=False):
        """rows: list of lists of points; quads between neighbours."""
        vs = [[self.bm.verts.new(p) for p in row] for row in rows]
        nr_, nc = len(vs), len(vs[0])
        for i in range(nr_ - 1 + (1 if closed_u else 0)):
            for j in range(nc - 1 + (1 if closed_v else 0)):
                q = [vs[i][j], vs[i][(j + 1) % nc], vs[(i + 1) % nr_][(j + 1) % nc], vs[(i + 1) % nr_][j]]
                self.bm.faces.new(q[::-1] if flip else q)
        return vs

    def plate(self, x0, r0, x1, r1, a0, a1, thick, cols=8, rows=3, ends=None, ease=1.0):
        """A curved plate between angles a0..a1 running from (x0, r0) to (x1, r1), grown outward by thick.
        ends(a) -> fraction of the length that column reaches (for stepped trailing edges)."""
        angs = [a0 + (a1 - a0) * j / cols for j in range(cols + 1)]
        def surf(d):
            out = []
            for i in range(rows + 1):
                row = []
                for a in angs:
                    u = (ends(a) if ends else 1.0) * i / rows
                    row.append(P(x0 + (x1 - x0) * u, r0 + (r1 - r0) * u ** ease + d, a))
                out.append(row)
            return out
        inner, outer = surf(0.0), surf(thick)
        self.grid(inner, flip=True)
        self.grid(outer)
        # walls
        self.grid([inner[0], outer[0]])
        self.grid([outer[-1], inner[-1]])
        self.grid([[inner[i][0] for i in range(rows + 1)], [outer[i][0] for i in range(rows + 1)]], flip=True)
        self.grid([[inner[i][-1] for i in range(rows + 1)], [outer[i][-1] for i in range(rows + 1)]])

    def lathe(self, prof, segs=64, a0=0.0, a1=TAU):
        """prof: list of (x, r) around the axis."""
        full = abs(a1 - a0 - TAU) < 1e-6
        n = segs if full else segs + 1
        rows = [[P(x, r, a0 + (a1 - a0) * k / segs) for k in range(n)] for x, r in prof]
        self.grid(rows, closed_v=full)

    def tube(self, p0, p1, rad, sides=16, caps=True):
        axis = (p1 - p0).normalized()
        u = axis.orthogonal().normalized()
        v = axis.cross(u)
        ring = lambda p: [p + (u * math.cos(TAU * k / sides) + v * math.sin(TAU * k / sides)) * rad for k in range(sides)]
        vs = self.grid([ring(p0), ring(p1)], closed_v=True)
        if caps:
            self.bm.faces.new(vs[0][::-1])
            self.bm.faces.new(vs[1])

    def box(self, c, size, rot=None):
        m = Matrix.Translation(c) @ (rot.to_4x4() if rot else Matrix()) @ Matrix.Diagonal((*size, 1))
        bmesh.ops.create_cube(self.bm, size=1.0, matrix=m)

    def done(self, name, mat, smooth_deg=35):
        me = bpy.data.meshes.new(name)
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        self.bm.to_mesh(me)
        self.bm.free()
        me.materials.append(mat)
        for p in me.polygons:
            p.use_smooth = True
        me.set_sharp_from_angle(angle=math.radians(smooth_deg))
        return me


def put(context, rig, name, me, bone, angle=0.0, coll=None):
    ob = bpy.data.objects.new(name, me)
    (coll or context.collection).objects.link(ob)
    ob.parent, ob.parent_type, ob.parent_bone = rig, "BONE", bone
    context.view_layer.update()
    ob.matrix_world = rig.matrix_world @ Matrix.Rotation(angle, 4, "X")
    return ob


# ---------- parts ----------
def parts(context, rig):
    M = materials()
    coll = bpy.data.collections.new("Nozzle Parts")
    coll["b4d_auto"] = True                 # Blenda's own: never listed in the Object Manager (nothing_hidden.AUTO_COLL)
    context.collection.children.link(coll)
    TH, RT, XT, RE, XE = nr.R_HINGE, nr.R_THROAT, nr.X_THROAT, nr.R_EXIT, nr.X_EXIT

    # convergent flaps and seals (mostly hidden behind the band and outer skirt)
    m = Mesh(); h = PITCH * nr.FLAP_W
    m.plate(0.0, TH, XT, RT, -h, h, 0.018)
    conv = m.done("Convergent Flap", M["inner"])
    m = Mesh(); h = PITCH * nr.SEAL_W
    m.plate(0.0, TH * 0.96, XT, RT * 0.96, -h, h, 0.008)
    conv_s = m.done("Convergent Seal", M["seal"])

    # divergent flap: thick plate, two stiffening ribs outside
    m = Mesh(); h = PITCH * nr.FLAP_W
    m.plate(XT, RT, XE, RE, -h, h, 0.016, cols=10)
    for a in (-h * 0.55, h * 0.55):
        m.plate(XT + 0.02, RT + 0.016, XE - 0.02, RE + 0.016, a - 0.012, a + 0.012, 0.018, cols=1, rows=1)
    div = m.done("Divergent Flap", M["inner"])
    # divergent seal: thinner, a spine down the gas side
    m = Mesh(); h = PITCH * nr.SEAL_W
    m.plate(XT, RT * 0.96, XE, RE * 0.96, -h, h, 0.008, cols=10)
    m.plate(XT + 0.01, RT * 0.96 - 0.012, XE - 0.005, RE * 0.96 - 0.012, -0.03, 0.03, 0.012, cols=2, rows=1)
    div_s = m.done("Divergent Seal", M["seal"])

    # outer flap: the visible skirt, with a stepped notch in its trailing edge and a centre rib
    tipr = RE + nr.OUT_GAP[False]
    h = PITCH * 2 * 0.47
    m = Mesh()
    step = lambda a: 1.0 if a < h * 0.18 else 0.93
    m.plate(nr.X_OHINGE, nr.R_OHINGE, XE, tipr, -h, h, 0.014, cols=24, rows=10, ends=step, ease=1.8)
    m.plate(nr.X_OHINGE + 0.05, nr.R_OHINGE + 0.014, XE - 0.12, tipr + 0.014, -0.010, 0.010, 0.010, cols=1, rows=8, ease=1.8)
    outer = m.done("Outer Flap", M["outer"])
    m = Mesh(); h = PITCH * 2 * 0.50
    m.plate(nr.X_OHINGE, nr.R_OHINGE * 0.975, XE - 0.03, RE * 0.96 + nr.OUT_GAP[True], -h, h, 0.008, cols=16, rows=10, ease=1.8)
    outer_s = m.done("Outer Seal", M["groove"])

    for i in range(2 * nr.N):
        t = TAU * i / (2 * nr.N)
        s = i % 2
        put(context, rig, f"Convergent {i:02d}", conv_s if s else conv, f"Conv.{i:02d}", t, coll)
        put(context, rig, f"Divergent {i:02d}", div_s if s else div, f"Div.{i:02d}", t, coll)
        put(context, rig, f"Outer {i:02d}", outer_s if s else outer, f"Outer.{i:02d}", t, coll)

    # fixed: the band, the duct stub, the liner, the flame holder
    m = Mesh()
    m.lathe([(-0.25, 0.625), (-0.25, 0.700), (-0.22, 0.712), (0.00, 0.712), (0.03, 0.690), (0.03, 0.655), (-0.25, 0.625)])
    for x in (-0.21, -0.03):   # two raised hoops on the band
        m.lathe([(x, 0.712), (x, 0.722), (x + 0.025, 0.722), (x + 0.025, 0.712)])
    put(context, rig, "Band", m.done("Band", M["band"]), "Root", 0.0, coll)
    # (the duct and the rest of the engine body are body.py's)
    m = Mesh()
    prof = []
    for k in range(29):
        x = -1.45 + k * 0.05
        prof.append((x, 0.535 + (0.008 if k % 2 else 0.0)))
    prof += [(-0.04, 0.53), (0.0, TH - 0.01)]
    m.lathe(prof[::-1])
    put(context, rig, "Liner", m.done("Liner", M["liner"], smooth_deg=60), "Root", 0.0, coll)
    m = Mesh()
    for k in range(36):   # radial gutters
        a = TAU * k / 36
        rot = Matrix.Rotation(a, 3, "X")
        m.box(Vector((-1.05, 0, 0)) + rot @ Vector((0, 0.32, 0)), (0.05, 0.40, 0.018), rot)
    for r in (0.22, 0.42):   # ring gutters
        m.lathe([(-1.08, r - 0.02), (-1.03, r - 0.01), (-1.03, r + 0.01), (-1.08, r + 0.02)], segs=96)
    m.lathe([(-1.55, 0.16), (-1.10, 0.15), (-0.92, 0.08), (-0.86, 0.0)])   # the tail cone
    put(context, rig, "Flame Holder", m.done("Flame Holder", M["liner"]), "Root", 0.0, coll)

    # the sync ring and the actuators
    m = Mesh()
    m.lathe([(-0.03, 0.665), (-0.03, 0.735), (0.03, 0.735), (0.03, 0.665)], segs=96)
    for k in range(nr.N_ACT):
        a = TAU * (k + 0.5) / nr.N_ACT
        rot = Matrix.Rotation(a, 3, "X")
        m.box(rot @ Vector((0.0, nr.R_ACT, 0)), (0.07, 0.05, 0.07), rot)
    put(context, rig, "Sync Ring", m.done("Sync Ring", M["band"]), "SyncRing", 0.0, coll)
    pb = rig.data.bones
    c0, c1 = pb["Cyl.0"].head_local, pb["Cyl.0"].tail_local
    r0, r1 = pb["Rod.0"].head_local, pb["Rod.0"].tail_local
    t0 = TAU * 0.5 / nr.N_ACT
    back = Matrix.Rotation(-t0, 4, "X")
    c0, c1, r0, r1 = (back @ v for v in (c0, c1, r0, r1))
    m = Mesh()
    m.tube(c0, c1 + (c1 - c0) * 0.18, 0.034)
    m.tube(c0 - (c1 - c0).normalized() * 0.05, c0 + (c1 - c0).normalized() * 0.02, 0.045)   # clevis end
    m.box(c0 + Vector((0, -0.04, 0)), (0.05, 0.08, 0.04))                                  # bracket to the casing
    cyl = m.done("Actuator Cylinder", M["steel"])
    m = Mesh()
    m.tube(r0, r1 + (r1 - r0) * 0.75, 0.017)
    m.tube(r0 - (r1 - r0).normalized() * 0.03, r0 + (r1 - r0).normalized() * 0.03, 0.03)
    rod = m.done("Actuator Rod", M["chrome"])
    for k in range(nr.N_ACT):
        t = TAU * (k + 0.5) / nr.N_ACT
        o1 = put(context, rig, f"Actuator {k}", cyl, f"Cyl.{k}", 0.0, coll)
        o1.matrix_world = Matrix.Rotation(t, 4, "X") @ Matrix.Rotation(-t0, 4, "X") @ Matrix.Rotation(t0, 4, "X")
        o2 = put(context, rig, f"Actuator Rod {k}", rod, f"Rod.{k}", 0.0, coll)
        o2.matrix_world = Matrix.Rotation(t, 4, "X")
        o1.matrix_world = Matrix.Rotation(t, 4, "X")
    return coll
