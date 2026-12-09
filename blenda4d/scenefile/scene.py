# SPDX-License-Identifier: GPL-3.0-or-later
"""Decode a parsed stream into a plain scene description (no Blender dependency).

Every rule here comes from FORMAT_NOTES.md; section references are given as Lnn.
"""

import math
import struct
from collections import Counter

from .stream import Chunk, read_file, T_INT, T_STR, T_RAW, T_VEC, T_MAT, T_REAL, T_TIME

# Chunk ids (our names)
C_DOC = 110059
C_BASE = 110050
C_LISTHEAD = 110069
C_TYPE = 110064
C_LIST = 110100
C_TAGS = 110108
C_XFORM = 110052
C_TRACKS = 110417
C_CURVES = 110418
C_KEYS = 110419
C_KEY = 110416
C_TARGET = 110414
C_SHADERS = 110131
C_MATERIALS = 110308
C_OBJECTS = 110107
C_TIMING = 110015
C_PARAMS = 132

# Kinds (type ids)
K_POLYGON = 5100
K_NULL = 5140
K_FLOOR = 5104
K_SUBDIV = 1007455
# Built-in kinds stored without a type record; labels for the report only.
BUILTIN_NAMES = {5101: 'spline', 5100: 'polygon', 5140: 'null'}
K_CAMERA = 5103
K_LIGHT = 5102
K_CUBE, K_SPHERE, K_PLATONIC, K_CONE, K_TORUS, K_DISC, K_TUBE, K_PLANE, K_CYLINDER = (
    5159, 5160, 5161, 5162, 5163, 5164, 5165, 5168, 5170)
PRIMITIVES = {K_CUBE: 'cube', K_SPHERE: 'sphere', K_PLATONIC: 'platonic', K_CONE: 'cone', K_TORUS: 'torus',
              K_DISC: 'disc', K_TUBE: 'tube', K_PLANE: 'plane', K_CYLINDER: 'cylinder'}
K_TRACK = 5350
T_POINTS, T_POLYS, T_UVS, T_PHONG, T_TEXTURE, T_POLYSEL = 5600, 5604, 5671, 5612, 5616, 5673
K_MATERIAL = 5703
K_BITMAP = 5833

TARGET_POS, TARGET_ROT, TARGET_SCALE = 903, 904, 905

LIGHT_KINDS = {0: 'POINT', 1: 'SPOT', 3: 'SUN', 8: 'AREA'}


class Node:
    """One object, tag, material or shader node (FORMAT_NOTES L5)."""

    def __init__(self, stream, chunk):
        self.chunk = chunk
        self.cid = chunk.cid
        self.kind = chunk.cid
        self.type_name = ''
        self.name = ''
        self.key = None
        self._params = None
        self._stream = stream
        tchunk = chunk.child(C_TYPE)
        if tchunk is not None:
            vals = tchunk.values()
            if vals and vals[0][0] == T_INT:
                self.kind = stream.value(vals[0])
            for v in vals:
                if v[0] == T_STR:
                    self.type_name = stream.value(v)
                    break
        base = chunk.child(C_BASE)
        self.base = base
        if base is not None:
            seen_params = False
            for it in base.items:
                if isinstance(it, Chunk):
                    if it.cid == C_PARAMS:
                        seen_params = True
                    continue
                t, v = it
                if t == T_RAW and v[:6] == b'agoal1' and self.key is None:
                    k = bytes(v[6:14])
                    self.key = k if k != b'\0' * 8 else None
                elif t == T_STR and seen_params and not self.name:
                    self.name = stream.value(it)

    @property
    def params(self):
        if self._params is None:
            pc = self.base.child(C_PARAMS) if self.base is not None else None
            self._params = self._stream.container(pc) if pc is not None else {}
        return self._params

    def list_nodes(self, holder_cid=None):
        """Nodes in the node's own 110100 list, or in holder_cid -> 110100."""
        holder = self.chunk if holder_cid is None else self.chunk.child(holder_cid)
        if holder is None:
            return []
        lst = holder.child(C_LIST)
        return list_nodes(self._stream, lst) if lst is not None else []


def list_nodes(stream, lst):
    out = []
    for c in lst.items:
        if isinstance(c, Chunk) and c.cid != C_LISTHEAD and c.child(C_BASE) is not None:
            out.append(Node(stream, c))
    return out


def link_key(v):
    if isinstance(v, (bytes, bytearray)) and v[:6] == b'alias2':
        k = bytes(v[6:14])
        return None if k == b'\0' * 8 else k
    return None


# -- math (left-handed, Y-up file space) -------------------------------------------------------------
def rotation_hpb(h, p, b):
    """3x3 rotation (columns = images of x, y, z axes) for FORMAT_NOTES L6: Ry(H)·Rx(P)·Rz(B)."""
    ch, sh, cp, sp, cb, sb = math.cos(h), math.sin(h), math.cos(p), math.sin(p), math.cos(b), math.sin(b)

    def ry(v):
        x, y, z = v
        return (ch * x - sh * z, y, sh * x + ch * z)

    def rx(v):
        x, y, z = v
        return (x, cp * y + sp * z, -sp * y + cp * z)

    def rz(v):
        x, y, z = v
        return (cb * x + sb * y, -sb * x + cb * y, z)
    return [ry(rx(rz(e))) for e in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]


class Transform:
    """Position, scale, rotation (H, P, B) and the optional frozen matrix (FORMAT_NOTES L6, L18)."""

    def __init__(self):
        self.pos = (0.0, 0.0, 0.0)
        self.scale = (1.0, 1.0, 1.0)
        self.rot = (0.0, 0.0, 0.0)
        self.frozen = None            # 12 reals (offset, v1, v2, v3) when not identity
        self.stored_rotation = None   # matrix stored by narrow files, used only as a self-check

    @property
    def has_frozen(self):
        return self.frozen is not None


_IDENT = (0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1)


def read_transform(stream, chunk):
    tr = Transform()
    if chunk is None:
        return tr
    vals = chunk.values()
    vecs = [stream.value(v) for v in vals if v[0] == T_VEC]
    mats = [stream.value(v) for v in vals if v[0] == T_MAT]
    if len(vecs) >= 3:
        tr.pos, tr.scale, tr.rot = vecs[0], vecs[1], vecs[2]
    frozen = mats[0] if stream.wide and mats else mats[2] if len(mats) >= 3 else None
    if frozen is not None and any(abs(a - b) > 1e-7 for a, b in zip(frozen, _IDENT)):
        tr.frozen = frozen
    if not stream.wide and mats:
        tr.stored_rotation = mats[0]
    return tr


# -- geometry --------------------------------------------------------------------------------------
def _array(payload):
    """`8c` typed array: element-type byte + items (FORMAT_NOTES L7)."""
    kind = payload[0]
    body = payload[1:]
    if kind == 6:
        return struct.unpack('>%dd' % (len(body) // 8), body)
    if kind == 3:
        return body  # 4-byte items; caller decides int or float
    if kind == 2:
        return struct.unpack('>%dh' % (len(body) // 2), body)
    return None


def _inner(tag):
    return tag.chunk.child(tag.cid)


def read_points(stream, tag):
    inner = _inner(tag)
    if inner is None:
        return []
    arrays = [v for v in inner.values() if v[0] >= 0x80]
    if not arrays:
        return []
    if stream.wide:
        comps = []
        for t, v in arrays[:3]:
            a = _array(v)
            if isinstance(a, (bytes, bytearray)):
                a = struct.unpack('>%df' % (len(a) // 4), a)
            comps.append(a)
        if len(comps) < 3:
            return []
        return list(zip(*comps))
    t, v = arrays[0]
    n = len(v) // 12
    f = struct.unpack('>%df' % (n * 3), v[:n * 12])
    return [f[i:i + 3] for i in range(0, n * 3, 3)]


def read_polygons(stream, tag):
    inner = _inner(tag)
    if inner is None:
        return []
    arrays = [v for v in inner.values() if v[0] >= 0x80]
    if not arrays:
        return []
    if stream.wide:
        comps = []
        for t, v in arrays[:4]:
            a = _array(v)
            if isinstance(a, (bytes, bytearray)):
                a = struct.unpack('>%di' % (len(a) // 4), a)
            comps.append(a)
        if len(comps) < 4:
            return []
        return list(zip(*comps))
    t, v = arrays[0]
    flag = struct.unpack_from('>I', v, 0)[0]
    body = v[4:]
    if flag == 1:
        n = len(body) // 2
        idx = struct.unpack('>%dH' % n, body[:n * 2])
    else:
        n = len(body) // 4
        idx = struct.unpack('>%di' % n, body[:n * 4])
    return [idx[i:i + 4] for i in range(0, len(idx) - 3, 4)]


def read_uvs(stream, tag):
    """Per polygon four (u, v) pairs."""
    inner = _inner(tag)
    if inner is None:
        return []
    arrays = [v for v in inner.values() if v[0] >= 0x80]
    if stream.wide:
        if not arrays:
            return []
        a = _array(arrays[0][1])
        if isinstance(a, (bytes, bytearray)):
            f = struct.unpack('>%df' % (len(a) // 4), a)
        else:
            f = a
        return [f[i:i + 8] for i in range(0, len(f) - 7, 8)]
    arr = [v for t, v in arrays if t == 0x85]
    if not arr:
        return []
    v = arr[0]
    n = len(v) // 4
    f = struct.unpack('>%df' % n, v[:n * 4])
    out = []
    for i in range(0, n - 11, 12):
        out.append((f[i], f[i + 1], f[i + 3], f[i + 4], f[i + 6], f[i + 7], f[i + 9], f[i + 10]))
    return out


def read_selection(stream, tag):
    """Polygon selection tag: 110011 holds `count, (first, last)*count` ranges (inclusive)."""
    sel = tag.chunk.child(110011)
    if sel is None:
        return set()
    ints = [stream.value(v) for v in sel.values() if v[0] == T_INT]
    out = set()
    if not ints:
        return out
    n = ints[0]
    for i in range(n):
        if 2 + 2 * i < len(ints):
            a, b = ints[1 + 2 * i], ints[2 + 2 * i]
            if 0 <= a <= b and b - a < 50_000_000:
                out.update(range(a, b + 1))
    return out


# -- scene model -----------------------------------------------------------------------------------
class Key:
    __slots__ = ('time', 'value', 'lt', 'lv', 'rt', 'rv', 'interp')


class Track:
    def __init__(self):
        self.name = ''
        self.target = ()
        self.keys = []


class SceneObject:
    def __init__(self, node):
        self.node = node
        self.name = node.name or node.type_name or 'Object'
        self.kind = node.kind
        self.type_name = node.type_name
        self.transform = None
        self.children = []
        self.tags = []
        self.tracks = []
        self.mesh = None          # (points, polygons, uvs) for polygon objects
        self.material_keys = []   # [(material key, selection name)]
        self.phong = None         # angle in radians or None
        self.selections = {}      # name -> set of polygon indices


class Material:
    def __init__(self, node):
        self.name = node.name or 'Material'
        self.key = node.key
        self.color = (0.8, 0.8, 0.8)
        self.image = None
        self.extra_channels = []
        self.placeholder_kind = None  # type name when the material kind is not read (named placeholder)


class Scene:
    def __init__(self):
        self.objects = []
        self.materials = {}
        self.fps = None
        self.start = None
        self.end = None
        self.wide = False
        self.writer_version = None
        self.stats = Counter()
        self.skipped = Counter()


def _time_seconds(t):
    num, den = t
    return num / den if den else 0.0


def read_tracks(stream, node):
    tracks = []
    for tn in node.list_nodes(C_TRACKS):
        if tn.cid != K_TRACK and tn.kind != K_TRACK:
            continue
        tr = Track()
        tr.name = tn.name
        tgt = tn.chunk.child(C_TARGET)
        if tgt is not None:
            d = tgt.child(1)
            if d is not None:
                ints = [stream.value(v) for v in d.values() if v[0] == T_INT]
                if ints:
                    depth = ints[0]
                    tr.target = tuple(ints[1 + 3 * i] for i in range(depth) if 1 + 3 * i < len(ints))
        curves = tn.chunk.child(C_CURVES)
        if curves is not None:
            for cv in curves.chunks():
                keys_holder = cv.child(C_KEYS)
                if keys_holder is None:
                    continue
                lst = keys_holder.child(C_LIST)
                if lst is None:
                    continue
                for kc in lst.chunks():
                    kd = kc.child(C_KEY)
                    if kd is None:
                        continue
                    vals = kd.values()
                    times = [stream.value(v) for v in vals if v[0] == T_TIME]
                    reals = [stream.value(v) for v in vals if v[0] == T_REAL]
                    ints = [stream.value(v) for v in vals if v[0] == T_INT]
                    if len(times) < 3 or len(reals) < 3:
                        continue
                    k = Key()
                    k.time = _time_seconds(times[0])
                    k.lt, k.rt = _time_seconds(times[1]), _time_seconds(times[2])
                    k.value, k.lv, k.rv = reals[0], reals[1], reals[2]
                    k.interp = ints[0] if ints else 0
                    tr.keys.append(k)
                if tr.keys:
                    break
        tracks.append(tr)
    return tracks


def _material(stream, node, shaders_by_key):
    m = Material(node)
    p = node.params
    col = p.get(2100)
    bri = p.get(2101)
    if isinstance(col, tuple) and len(col) == 3:
        f = bri if isinstance(bri, float) else 1.0
        m.color = tuple(max(0.0, c * f) for c in col)
    k = link_key(p.get(8000))
    if k is not None:
        sh = shaders_by_key.get(k)
        if sh is not None and sh.kind == K_BITMAP:
            fn = sh.params.get(1000)
            if isinstance(fn, str) and fn:
                m.image = fn
        elif sh is not None:
            m.extra_channels.append(('color shader', sh.type_name or str(sh.kind)))
    for pid in range(8001, 8013):
        if link_key(p.get(pid)) is not None:
            m.extra_channels.append(('channel', pid))
    return m


def _collect_shaders(node, out):
    for sh in node.list_nodes(C_SHADERS):
        if sh.key is not None:
            out[sh.key] = sh
        _collect_shaders_nested(sh, out)


def _collect_shaders_nested(sh, out):
    for sub in sh.list_nodes():
        if sub.key is not None:
            out[sub.key] = sub
        _collect_shaders_nested(sub, out)


def _object(stream, node, scene):
    ob = SceneObject(node)
    ob.transform = read_transform(stream, node.chunk.child(C_XFORM))
    scene.stats['objects'] += 1
    pts = polys = uvs = None
    for tag in node.list_nodes(C_TAGS):
        k = tag.kind
        if k == T_POINTS:
            pts = read_points(stream, tag)
        elif k == T_POLYS:
            polys = read_polygons(stream, tag)
        elif k == T_UVS:
            uvs = read_uvs(stream, tag)
        elif k == T_PHONG:
            p = tag.params
            ob.phong = p.get(1002) if p.get(1001, 1) else math.pi
        elif k == T_TEXTURE:
            p = tag.params
            mk = link_key(p.get(1010))
            if mk is not None:
                sel = p.get(1006)
                ob.material_keys.append((mk, sel if isinstance(sel, str) else ''))
                proj = p.get(1004)
                if proj not in (None, 6):
                    scene.skipped['texture projection %s (mesh UVs used instead)' % proj] += 1
                place = [p.get(1000, 0.0), p.get(1001, 0.0), p.get(1002, 1.0), p.get(1003, 1.0)]
                if any(isinstance(x, float) and abs(x - d) > 1e-6 for x, d in zip(place, (0, 0, 1, 1))):
                    scene.skipped['texture offset/tiling on tag (not applied)'] += 1
        elif k == T_POLYSEL:
            ob.selections[tag.name] = read_selection(stream, tag)
        else:
            ob.tags.append(tag.type_name or str(k))
    if ob.kind == K_POLYGON:
        if pts and polys:
            n = len(pts)
            polys = [p for p in polys if all(0 <= i < n for i in p)]
            ob.mesh = (pts, polys, uvs if uvs and len(uvs) == len(polys) else None)
    ob.tracks = read_tracks(stream, node)
    for child in node.list_nodes():
        ob.children.append(_object(stream, child, scene))
    return ob


def load(path):
    """Read a scene file into a Scene."""
    st = read_file(path)
    sc = Scene()
    sc.wide = st.wide
    sc.writer_version = st.writer_version
    doc = st.root.child(C_DOC)
    if doc is None:
        raise ValueError('no document chunk')
    timing = doc.child(C_TIMING)
    if timing is not None:
        vals = timing.values()
        ints = [st.value(v) for v in vals if v[0] == T_INT]
        times = [st.value(v) for v in vals if v[0] == T_TIME]
        if len(ints) >= 2 and 0 < ints[1] < 1000:
            sc.fps = ints[1]
        if len(times) >= 2:
            sc.start, sc.end = _time_seconds(times[0]), _time_seconds(times[1])
    mats = doc.child(C_MATERIALS)
    if mats is not None and mats.child(C_LIST) is not None:
        for mn in list_nodes(st, mats.child(C_LIST)):
            if mn.kind == K_MATERIAL:
                shaders = {}
                _collect_shaders(mn, shaders)
                m = _material(st, mn, shaders)
                if m.key is not None:
                    sc.materials[m.key] = m
                sc.stats['materials'] += 1
            else:
                m = Material(mn)
                m.placeholder_kind = mn.type_name or str(mn.kind)
                if m.key is not None:
                    sc.materials[m.key] = m
    objs = doc.child(C_OBJECTS)
    if objs is not None and objs.child(C_LIST) is not None:
        for on in list_nodes(st, objs.child(C_LIST)):
            sc.objects.append(_object(st, on, sc))
    return sc


def walk(objects):
    for ob in objects:
        yield ob
        yield from walk(ob.children)
