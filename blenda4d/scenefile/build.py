# SPDX-License-Identifier: GPL-3.0-or-later
"""Build Blender data from a scenefile.scene.Scene. Runs inside Blender only.

Axis rule (FORMAT_NOTES L6, L17): file space is left-handed, Y up. A file point (x, y, z) becomes Blender
(x, z, y). A file rotation (H, P, B) becomes Blender Euler 'YXZ' (P, B, H). Polygon corner order is reversed.
"""

import math
import os

import bmesh
import bpy
from mathutils import Matrix, Vector

from . import scene as S


def _swap(v, s=1.0):
    return (v[0] * s, v[2] * s, v[1] * s)


def file_matrix(m12, scale):
    """File 3x4 matrix (offset, v1, v2, v3) -> Blender 4x4, swapping Y and Z on both sides."""
    off = m12[0:3]
    cols = (m12[3:6], m12[6:9], m12[9:12])
    p = (0, 2, 1)
    rows = []
    for i in range(3):
        rows.append([cols[p[j]][p[i]] for j in range(3)] + [off[p[i]] * scale])
    rows.append([0.0, 0.0, 0.0, 1.0])
    return Matrix(rows)


# Camera and light data look down their local -Z in Blender, but down the file's local +Z (which becomes
# Blender local +Y): this rotation, applied on the object's local side, lines them up.
VIEW_FIX = Matrix.Rotation(math.radians(90.0), 4, 'X')


class Report:
    def __init__(self):
        self.created = {}
        self.skipped = {}
        self.notes = []

    def add(self, what, n=1):
        self.created[what] = self.created.get(what, 0) + n

    def skip(self, what, n=1):
        self.skipped[what] = self.skipped.get(what, 0) + n

    def text(self):
        lines = ['Created:']
        lines += ['  %s: %d' % kv for kv in sorted(self.created.items())]
        if self.skipped:
            lines.append('Left out:')
            lines += ['  %s: %d' % kv for kv in sorted(self.skipped.items(), key=lambda x: -x[1])]
        lines += self.notes
        return '\n'.join(lines)


class Builder:
    def __init__(self, sc, path, scale=0.01, collection=None, set_timing=True, target_scene=None):
        self.sc = sc
        self.path = path
        self.dir = os.path.dirname(os.path.abspath(path))
        self.s = scale
        self.report = Report()
        self.collection = collection
        self.materials = {}
        self.images = {}
        self.set_timing = set_timing
        self.scene = target_scene or bpy.context.scene
        scn_fps = self.scene.render.fps / self.scene.render.fps_base
        self.fps = (sc.fps or scn_fps) if set_timing else scn_fps

    # -- materials ------------------------------------------------------------------------------------
    def _find_image(self, name):
        if name in self.images:
            return self.images[name]
        found = None
        cand = name.replace('\\', '/')
        if os.path.isabs(cand) and os.path.isfile(cand):
            found = cand
        else:
            base = os.path.basename(cand)
            for d in (self.dir, os.path.join(self.dir, 'tex'), os.path.join(self.dir, 'Tex'),
                      os.path.join(self.dir, 'textures'), os.path.join(self.dir, 'Textures'),
                      os.path.dirname(self.dir), os.path.join(os.path.dirname(self.dir), 'tex')):
                p = os.path.join(d, cand) if not os.path.isabs(cand) else None
                for q in (p, os.path.join(d, base)):
                    if q and os.path.isfile(q):
                        found = q
                        break
                if found:
                    break
        img = None
        if found:
            try:
                img = bpy.data.images.load(found, check_existing=True)
            except RuntimeError:
                img = None
        if img is None:
            self.report.skip('image file not found')
        else:
            self.report.add('images loaded')
        self.images[name] = img
        return img

    def material(self, key):
        if key in self.materials:
            return self.materials[key]
        m = self.sc.materials.get(key)
        if m is None:
            self.materials[key] = None
            return None
        mat = bpy.data.materials.new(m.name)
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        col = tuple(min(c, 1.0) for c in m.color) + (1.0,)
        mat.diffuse_color = col
        if bsdf is not None:
            bsdf.inputs['Base Color'].default_value = col
            if m.image:
                img = self._find_image(m.image)
                tex = nt.nodes.new('ShaderNodeTexImage')
                tex.location = (-400, 300)
                if img is not None:
                    tex.image = img
                else:
                    tex.label = 'missing: ' + os.path.basename(m.image)
                nt.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
        for what, _ in m.extra_channels:
            self.report.skip('material channel/shader (' + what + ')')
        mat['source_image'] = m.image or ''
        if m.placeholder_kind:
            mat['source_material_kind'] = m.placeholder_kind
            self.report.skip('material kind "%s" (named placeholder, settings not read)' % m.placeholder_kind)
        else:
            self.report.add('materials')
        self.materials[key] = mat
        return mat

    # -- geometry -------------------------------------------------------------------------------------
    def polygon_mesh(self, ob):
        pts, polys, uvs = ob.mesh
        s = self.s
        me = bpy.data.meshes.new(ob.name)
        verts = [(p[0] * s, p[2] * s, p[1] * s) for p in pts]
        faces = []
        face_uv = []
        for i, (a, b, c, d) in enumerate(polys):
            if c == d:
                faces.append((c, b, a))
                if uvs:
                    u = uvs[i]
                    face_uv.append(((u[4], u[5]), (u[2], u[3]), (u[0], u[1])))
            else:
                faces.append((d, c, b, a))
                if uvs:
                    u = uvs[i]
                    face_uv.append(((u[6], u[7]), (u[4], u[5]), (u[2], u[3]), (u[0], u[1])))
        me.from_pydata(verts, [], faces)
        if uvs:
            layer = me.uv_layers.new(name='UVMap')
            data = layer.data
            li = 0
            for fu in face_uv:
                for (u, v) in fu:
                    data[li].uv = (u, 1.0 - v)
                    li += 1
        me.validate(clean_customdata=False)
        me.update()
        self.report.add('polygon meshes')
        return me

    def primitive_mesh(self, ob):
        p = ob.node.params
        s = self.s
        kind = ob.kind
        bm = bmesh.new()

        def g(pid, default):
            v = p.get(pid)
            return v if isinstance(v, (int, float)) else default

        axis_up = True
        if kind == S.K_CUBE:
            size = p.get(1100) if isinstance(p.get(1100), tuple) else (200.0, 200.0, 200.0)
            bmesh.ops.create_cube(bm, size=1.0)
            bmesh.ops.scale(bm, vec=Vector(_swap(size, s)), verts=bm.verts)
            axis_up = False
        elif kind == S.K_SPHERE:
            r = g(1110, 100.0)
            seg = max(3, int(g(1111, 24)))
            bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=max(2, seg // 2), radius=r * s)
            axis_up = False
        elif kind == S.K_PLATONIC:
            bmesh.ops.create_icosphere(bm, subdivisions=1, radius=g(1120, 100.0) * s)
            axis_up = False
        elif kind == S.K_CYLINDER:
            r, h = g(5000, 50.0), g(5005, 200.0)
            bmesh.ops.create_cone(bm, cap_ends=True, segments=max(3, int(g(5008, 36))), radius1=r * s,
                                  radius2=r * s, depth=h * s)
        elif kind == S.K_CONE:
            r1, r2, h = g(1130, 0.0), g(1131, 100.0), g(1132, 200.0)
            # cone: top radius r1, bottom radius r2; bmesh radius1 is the -Z end
            bmesh.ops.create_cone(bm, cap_ends=True, segments=max(3, int(g(1135, 36))), radius1=r2 * s,
                                  radius2=r1 * s, depth=h * s)
        elif kind == S.K_TUBE:
            ro, ri, h = g(1170, 100.0), g(1171, 50.0), g(1172, 100.0)
            seg = max(3, int(g(1176, 36)))
            _tube(bm, ro * s, ri * s, h * s, seg)
        elif kind == S.K_DISC:
            ri, ro = g(1160, 0.0), g(1161, 100.0)
            _tube(bm, ro * s, ri * s, 0.0, max(3, int(g(1163, 36))), flat=True)
        elif kind == S.K_TORUS:
            R, r = g(1150, 100.0), g(1151, 20.0)
            _torus(bm, R * s, r * s, max(3, int(g(1152, 36))), max(3, int(g(1153, 18))))
        elif kind == S.K_PLANE:
            w, d = g(1230, 400.0), g(1231, 400.0)
            bmesh.ops.create_grid(bm, x_segments=max(1, int(g(1232, 1))), y_segments=max(1, int(g(1233, 1))),
                                  size=0.5)
            bmesh.ops.scale(bm, vec=Vector((w * s, d * s, 1.0)), verts=bm.verts)
        else:
            bm.free()
            return None
        if axis_up:
            # Built along Blender +Z (= file +Y). Orientation enum 1300 (FORMAT_NOTES L11), file axes
            # 0 +X, 1 -X, 2 +Y, 3 -Y, 4 +Z, 5 -Z; file X/Y/Z are Blender X/Z/Y.
            rot = {0: Matrix.Rotation(math.pi / 2, 4, 'Y'), 1: Matrix.Rotation(-math.pi / 2, 4, 'Y'),
                   3: Matrix.Rotation(math.pi, 4, 'X'), 4: Matrix.Rotation(-math.pi / 2, 4, 'X'),
                   5: Matrix.Rotation(math.pi / 2, 4, 'X')}.get(p.get(1300, 2))
            if rot is not None:
                bmesh.ops.transform(bm, matrix=rot, verts=bm.verts)
        me = bpy.data.meshes.new(ob.name)
        bm.to_mesh(me)
        bm.free()
        self.report.add('primitives (%s)' % S.PRIMITIVES[kind])
        return me

    # -- objects --------------------------------------------------------------------------------------
    def build(self):
        sc = self.sc
        coll = self.collection
        if coll is None:
            coll = bpy.data.collections.new(os.path.splitext(os.path.basename(self.path))[0])
            coll["b4d_auto"] = True                 # Blenda's own: never listed in the Object Manager (nothing_hidden.AUTO_COLL)
            self.scene.collection.children.link(coll)
            self.collection = coll
        for ob in sc.objects:
            self._object(ob, None, Matrix())
        if sc.fps and self.set_timing:
            scn = self.scene
            scn.render.fps = int(sc.fps)
            scn.render.fps_base = 1.0
            if sc.end is not None and sc.end > (sc.start or 0):
                scn.frame_start = int(round((sc.start or 0) * sc.fps))
                scn.frame_end = int(round(sc.end * sc.fps))
        for k, v in sc.skipped.items():
            self.report.skip(k, v)
        return self.report

    def _object(self, ob, parent, parent_fix_inv):
        kind = ob.kind
        data = None
        is_view = False
        if kind == S.K_POLYGON and ob.mesh:
            data = self.polygon_mesh(ob)
        elif kind in S.PRIMITIVES:
            data = self.primitive_mesh(ob)
        elif kind == S.K_CAMERA:
            data = self._camera(ob)
            is_view = True
        elif kind == S.K_LIGHT:
            data = self._light(ob)
            is_view = True
        elif kind == S.K_FLOOR:
            data = self._floor(ob)
        elif kind == S.K_POLYGON:
            self.report.notes.append('  polygon object without points: ' + ob.name)
        elif kind == S.K_SUBDIV:
            self.report.add('subdivision generators (modifier on first mesh child)')
        elif kind != S.K_NULL:
            self.report.skip('object kind "%s" (kept as empty)' % (ob.type_name or S.BUILTIN_NAMES.get(kind, kind)))
        if data is None and kind == S.K_NULL:
            self.report.add('empties')

        tr = ob.transform
        rot_animated = any(t.target[:1] == (S.TARGET_ROT,) and t.keys for t in ob.tracks)
        holder = None
        if is_view and rot_animated:
            # Animated camera/light: transform and keys go on an empty, the camera/light sits under it.
            holder = bpy.data.objects.new(ob.name, None)
            self.collection.objects.link(holder)
            bo = bpy.data.objects.new(ob.name + ' (view)', data)
            self.collection.objects.link(bo)
            bo.parent = holder
            bo.matrix_basis = VIEW_FIX
            main = holder
            fix = Matrix()
        else:
            main = bpy.data.objects.new(ob.name, data)
            self.collection.objects.link(main)
            fix = VIEW_FIX if is_view else Matrix()

        main.rotation_mode = 'YXZ'
        loc = Vector(_swap(tr.pos, self.s))
        rot = (tr.rot[1], tr.rot[2], tr.rot[0])
        scl = Vector(_swap(tr.scale))
        basis = Matrix.LocRotScale(loc, _euler(rot), scl)
        frozen = None  # the stored 'frozen' matrix is not part of placement (FORMAT_NOTES L18)
        if is_view and holder is None:
            basis = basis @ fix
        if parent is not None:
            main.parent = parent
            pinv = parent_fix_inv.copy()
            if frozen is not None:
                pinv = pinv @ frozen
            main.matrix_parent_inverse = pinv
            main.matrix_basis = basis
        else:
            main.matrix_basis = (frozen @ basis) if frozen is not None else basis
            if frozen is not None and ob.tracks:
                self.report.notes.append('  frozen transform on animated top-level object (keys relative): '
                                         + ob.name)
        if ob.tracks:
            self._animate(main, ob)
        if data is not None and hasattr(data, 'polygons'):
            self._assign_materials(main, ob)
            if ob.phong is not None and len(data.polygons):
                data.shade_smooth()
                if ob.phong < math.pi - 1e-3:
                    data.set_sharp_from_angle(angle=float(ob.phong))
        main['source_kind'] = int(kind)
        if ob.type_name:
            main['source_type'] = ob.type_name
        if kind in S.PRIMITIVES:
            for pid, v in ob.node.params.items():
                if isinstance(v, (int, float)) and pid < 100000:
                    main['prim_%d' % pid] = v
        child_fix_inv = fix.inverted() if is_view and holder is None else Matrix()
        made = [self._object(ch, main, child_fix_inv) for ch in ob.children]
        if kind == S.K_SUBDIV:
            p = ob.node.params
            target = next((m for m in made if m.type == 'MESH'), None)
            if target is not None:
                mod = target.modifiers.new('Subdivision', 'SUBSURF')
                lv, rl = p.get(1000), p.get(1001)
                mod.levels = max(0, min(6, lv)) if isinstance(lv, int) else 2
                mod.render_levels = max(0, min(6, rl)) if isinstance(rl, int) else 3
        return main

    def _assign_materials(self, bo, ob):
        me = bo.data
        slots = []
        for key, sel in ob.material_keys:
            mat = self.material(key)
            if mat is None:
                self.report.skip('texture tag without material')
                continue
            if sel and sel not in ob.selections:
                self.report.skip('texture tag restricted to unknown selection')
                continue
            slots.append((mat, sel))
        if not slots:
            return
        # Later tags without a selection cover the whole object; selection tags paint their polygons.
        base = [m for m, sel in slots if not sel]
        idx = {}
        for m, sel in slots:
            if m.name not in idx:
                me.materials.append(m)
                idx[m.name] = len(me.materials) - 1
        if not me.polygons:
            return
        fill = idx[base[-1].name] if base else 0
        mi = [fill] * len(me.polygons)
        for m, sel in slots:
            if sel:
                for p in ob.selections.get(sel, ()):
                    if p < len(mi):
                        mi[p] = idx[m.name]
        me.polygons.foreach_set('material_index', mi)

    def _floor(self, ob):
        bm = bmesh.new()
        bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=0.5)
        bmesh.ops.scale(bm, vec=Vector((10000 * self.s, 10000 * self.s, 1.0)), verts=bm.verts)
        me = bpy.data.meshes.new(ob.name)
        bm.to_mesh(me)
        bm.free()
        self.report.add('floors (made a plane 10000 units wide)')
        return me

    def _camera(self, ob):
        p = ob.node.params
        cam = bpy.data.cameras.new(ob.name)
        f = p.get(500)
        sw = p.get(1006)
        if isinstance(f, float) and f > 0:
            cam.lens = f
        if isinstance(sw, float) and sw > 0:
            cam.sensor_width = sw
            cam.sensor_fit = 'HORIZONTAL'
        cam.clip_end = max(cam.clip_end, 10000 * self.s)
        self.report.add('cameras')
        return cam

    def _light(self, ob):
        rec = ob.node.chunk.child(S.C_TYPE)
        vals = rec.values() if rec is not None else []
        st = ob.node._stream

        def at(i, default):
            if i < len(vals):
                return st.value(vals[i])
            return default
        kind = at(122, 0)
        color = at(120, (1.0, 1.0, 1.0))
        bright = at(121, 1.0)
        ltype = S.LIGHT_KINDS.get(kind if isinstance(kind, int) else 0)
        if ltype is None:
            self.report.skip('light kind %s (made a point light)' % kind)
            ltype = 'POINT'
        li = bpy.data.lights.new(ob.name, ltype)
        if isinstance(color, tuple):
            li.color = tuple(max(0.0, min(1.0, c)) for c in color)
        b = bright if isinstance(bright, float) else 1.0
        li.energy = b * (3.0 if ltype == 'SUN' else 1000.0)
        if ltype == 'SPOT':
            a = at(131, 0.5236)
            if isinstance(a, float) and a > 0:
                li.spot_size = min(math.pi, 2.0 * a)
        self.report.add('lights (%s)' % ltype.lower())
        return li

    # -- animation ------------------------------------------------------------------------------------
    def _animate(self, bo, ob):
        fps = self.fps
        path_for = {S.TARGET_POS: 'location', S.TARGET_ROT: 'rotation_euler', S.TARGET_SCALE: 'scale'}
        # file component -> Blender index: position/scale X,Y,Z -> 0,2,1 ; rotation H,P,B -> 2,0,1
        comp_pos = {1000: 0, 1001: 2, 1002: 1}
        comp_rot = {1000: 2, 1001: 0, 1002: 1}
        for t in ob.tracks:
            if not t.keys:
                continue
            if len(t.target) != 2 or t.target[0] not in path_for:
                self.report.skip('animation track "%s"' % (t.name or t.target))
                continue
            what, comp = t.target
            idx = (comp_rot if what == S.TARGET_ROT else comp_pos).get(comp)
            if idx is None:
                self.report.skip('animation track "%s"' % t.name)
                continue
            mul = self.s if what == S.TARGET_POS else 1.0
            if bo.animation_data is None:
                bo.animation_data_create()
            if bo.animation_data.action is None:
                bo.animation_data.action = bpy.data.actions.new(bo.name + 'Action')
            fc = _fcurve(bo, path_for[what], idx)
            if fc is None:
                self.report.skip('animation track (no curve slot) "%s"' % t.name)
                continue
            fc.keyframe_points.add(len(t.keys))
            for kp, k in zip(fc.keyframe_points, t.keys):
                x = k.time * fps
                kp.co = (x, k.value * mul)
                kp.interpolation = 'LINEAR' if k.interp == 2 else 'BEZIER'  # FORMAT_NOTES L21
                kp.handle_left_type = kp.handle_right_type = 'FREE'
                kp.handle_left = (x + k.lt * fps, (k.value + k.lv) * mul)
                kp.handle_right = (x + k.rt * fps, (k.value + k.rv) * mul)
            fc.update()
            self.report.add('animation tracks')
            self.report.add('keyframes', len(t.keys))


def _fcurve(bo, path, idx):
    ad = bo.animation_data
    act = ad.action
    try:
        return act.fcurves.new(path, index=idx)
    except (AttributeError, RuntimeError):
        pass
    # Layered actions (Blender 4.4+): let the object insert a key to create the curve, then reuse it.
    try:
        bo.keyframe_insert(path, index=idx, frame=0)
        for fc in _all_fcurves(act):
            if fc.data_path == path and fc.array_index == idx:
                fc.keyframe_points.clear()
                return fc
    except RuntimeError:
        return None
    return None


def _all_fcurves(act):
    if hasattr(act, 'fcurves'):
        try:
            return list(act.fcurves)
        except Exception:
            pass
    out = []
    for layer in getattr(act, 'layers', []):
        for strip in layer.strips:
            for cb in getattr(strip, 'channelbags', []):
                out.extend(cb.fcurves)
    return out


def _euler(rot):
    from mathutils import Euler
    return Euler(rot, 'YXZ')


def _tube(bm, ro, ri, h, seg, flat=False):
    ring = []
    for z in ((0.0,) if flat else (-h / 2, h / 2)):
        outer = [bm.verts.new((ro * math.cos(2 * math.pi * i / seg), ro * math.sin(2 * math.pi * i / seg), z))
                 for i in range(seg)]
        inner = [bm.verts.new((ri * math.cos(2 * math.pi * i / seg), ri * math.sin(2 * math.pi * i / seg), z))
                 for i in range(seg)] if ri > 0 else None
        ring.append((outer, inner))
    for oi in range(len(ring)):
        outer, inner = ring[oi]
        top = oi == len(ring) - 1
        for i in range(seg):
            j = (i + 1) % seg
            if inner:
                f = (outer[i], outer[j], inner[j], inner[i])
            else:
                f = None
            if f:
                bm.faces.new(f if top else tuple(reversed(f)))
        if not inner:
            bm.faces.new(outer if top else list(reversed(outer)))
    if not flat:
        (o0, i0), (o1, i1) = ring
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((o0[i], o0[j], o1[j], o1[i]))
            if i0:
                bm.faces.new((i0[j], i0[i], i1[i], i1[j]))


def _torus(bm, R, r, seg, pseg):
    vs = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        row = []
        for j in range(pseg):
            b = 2 * math.pi * j / pseg
            d = R + r * math.cos(b)
            row.append(bm.verts.new((d * math.cos(a), d * math.sin(a), r * math.sin(b))))
        vs.append(row)
    for i in range(seg):
        for j in range(pseg):
            i2, j2 = (i + 1) % seg, (j + 1) % pseg
            bm.faces.new((vs[i][j], vs[i2][j], vs[i2][j2], vs[i][j2]))


def import_file(path, scale=0.01):
    sc = S.load(path)
    b = Builder(sc, path, scale)
    rep = b.build()
    return b, rep
