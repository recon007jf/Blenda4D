# SPDX-License-Identifier: GPL-3.0-or-later
"""Token stream and chunk tree of the binary scene format (see FORMAT_NOTES.md, sections 1-3)."""

import struct

# Fixed payload sizes by tag; reals depend on the file's precision (see FORMAT_NOTES L2).
_FIXED = {0x0b: 1, 0x0c: 1, 0x0d: 2, 0x0f: 4, 0x10: 4, 0x11: 8, 0x12: 8, 0x14: 8, 0x15: 1, 0x18: 24}
_REAL_NARROW = {0x13: 4, 0x16: 8, 0x17: 12, 0x19: 48}
_REAL_WIDE = {0x13: 8, 0x16: 16, 0x17: 24, 0x19: 96}

T_CHUNK, T_END = 0x01, 0x02
T_INT, T_REAL, T_TIME, T_VEC, T_MAT = 0x0f, 0x13, 0x16, 0x17, 0x19
T_RAW, T_STR, T_FNAME = 0x80, 0x82, 0x83

SIGNATURES = (b'XC4DC4D6', b'QC4DC4D6', b'6C4DC4D6')


class FormatError(Exception):
    pass


class Chunk:
    """A chunk: id, version and its items (child Chunks or (tag, payload bytes) pairs)."""
    __slots__ = ('cid', 'ver', 'items')

    def __init__(self, cid, ver):
        self.cid = cid
        self.ver = ver
        self.items = []

    def chunks(self, cid=None):
        return [c for c in self.items if isinstance(c, Chunk) and (cid is None or c.cid == cid)]

    def child(self, cid):
        for c in self.items:
            if isinstance(c, Chunk) and c.cid == cid:
                return c
        return None

    def values(self):
        return [v for v in self.items if not isinstance(v, Chunk)]


class Stream:
    """Parsed file: precision flag, writer version and the root chunk."""

    def __init__(self, data):
        sig = bytes(data[:8])
        if sig not in SIGNATURES:
            raise FormatError('not a recognised .c4d scene file')
        self.wide = sig[:1] == b'Q'
        if self.wide:
            self.writer_version = struct.unpack_from('>I', data, 8)[0]
            start = 13
        else:
            self.writer_version = None
            start = 8
        self.root = self._parse(data, start)

    def _parse(self, b, pos):
        sizes = dict(_FIXED)
        sizes.update(_REAL_WIDE if self.wide else _REAL_NARROW)
        root = Chunk(-1, 0)
        stack = [root]
        n = len(b)
        unpack_from = struct.unpack_from
        while pos < n:
            t = b[pos]
            pos += 1
            if t == T_CHUNK:
                cid, ver = unpack_from('>iI', b, pos)
                pos += 8
                c = Chunk(cid, ver)
                stack[-1].items.append(c)
                stack.append(c)
            elif t == T_END:
                if len(stack) == 1:
                    raise FormatError('unbalanced chunk end at %d' % (pos - 1))
                stack.pop()
            elif t in sizes:
                k = sizes[t]
                stack[-1].items.append((t, b[pos:pos + k]))
                pos += k
            elif 0x80 <= t <= 0x8f:
                k = unpack_from('>I', b, pos)[0]
                pos += 4
                stack[-1].items.append((t, b[pos:pos + k]))
                pos += k
            else:
                raise FormatError('unknown tag 0x%02x at offset %d' % (t, pos - 1))
            if pos > n:
                raise FormatError('truncated file')
        if len(stack) != 1:
            raise FormatError('file ends inside a chunk')
        return root

    # -- value decoding ---------------------------------------------------------------------------
    def value(self, item):
        t, v = item
        w = self.wide
        if t == T_INT:
            return struct.unpack('>i', v)[0]
        if t in (0x0b, 0x0c, 0x15):
            return v[0]
        if t == 0x0d:
            return struct.unpack('>h', v)[0]
        if t == 0x10:
            return struct.unpack('>I', v)[0]
        if t == 0x12:
            return struct.unpack('>q', v)[0]
        if t in (0x11, 0x14):
            return struct.unpack('>d', v)[0]
        if t == T_REAL:
            return struct.unpack('>d' if w else '>f', v)[0]
        if t == T_TIME:
            return struct.unpack('>2d' if w else '>2f', v)
        if t == T_VEC:
            return struct.unpack('>3d' if w else '>3f', v)
        if t == 0x18:
            return struct.unpack('>3d', v)
        if t == T_MAT:
            return struct.unpack('>12d' if w else '>12f', v)
        if t in (T_STR, T_FNAME):
            return v.decode('utf-16-be', 'replace')
        return v

    def container(self, chunk):
        """Decode a 132 parameter container into {id: value}; nested containers become dicts,
        custom-typed values stay as Chunk objects."""
        out = {}
        items = chunk.items
        i = 1  # skip the leading -1
        n = len(items)
        while i + 1 < n:
            a, b = items[i], items[i + 1]
            if isinstance(a, Chunk) or isinstance(b, Chunk) or a[0] != T_INT or b[0] != T_INT:
                break
            pid = struct.unpack('>i', a[1])[0]
            typ = struct.unpack('>i', b[1])[0]
            if typ == 0:
                out[pid] = None
                i += 2
                continue
            if i + 2 >= n:
                break
            x = items[i + 2]
            if isinstance(x, Chunk):
                out[pid] = self.container(x) if x.cid == 132 else x
            else:
                out[pid] = self.value(x)
            i += 3
        return out


def read_file(path):
    with open(path, 'rb') as f:
        data = f.read()
    return Stream(data)
