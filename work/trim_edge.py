"""Trim the shipping map's roads and kerbs at the coast edge.

The map's south edge is z 1.4 and twelve streets run past it, to z 32.9..59.9, over where the
coast strip's footway, coast road, esplanade, boardwalk and sand go. Main approved trimming
road and kerb at z 4.4 (the north kerb line of the coast road) and keeping the 3 m footway.

This is a post-process on the exported GLB, not a change to build_fx3d.py, because the trim has
to be measured as a before/after count on the file that ships. Every mesh is copied unchanged
except road_surface and kerb_and_shoulder, whose triangles are clipped at the plane z = 4.4,
keeping z <= 4.4. Mixed triangles are cut, not dropped, so no street end is left ragged.

Usage: python3 work/trim_edge.py IN.glb OUT.glb [zmax]
"""
import json
import struct
import sys

import numpy as np

CT = {5121: ('B', 1), 5123: ('H', 2), 5125: ('I', 4), 5126: ('f', 4)}
NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}
CLIP_MESHES = ('road_surface', 'kerb_and_shoulder')


def read_glb(path):
    d = open(path, 'rb').read()
    magic, ver, total = struct.unpack('<III', d[:12])
    off, js, bb = 12, None, None
    while off < total:
        cl, ct = struct.unpack('<II', d[off:off + 8])
        ch = d[off + 8:off + 8 + cl]
        if ct == 0x4E4F534A:
            js = json.loads(ch)
        elif ct == 0x004E4942:
            bb = ch
        off += 8 + cl
    return js, bb


def acc(g, bb, i):
    a = g['accessors'][i]
    bv = g['bufferViews'][a['bufferView']]
    fmt, sz = CT[a['componentType']]
    n = NC[a['type']]
    st = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    stride = bv.get('byteStride') or sz * n
    dt = np.float32 if fmt == 'f' else np.int64
    out = np.empty((a['count'], n), dtype=dt)
    for k in range(a['count']):
        out[k] = struct.unpack_from('<' + fmt * n, bb, st + k * stride)
    return out


def clip_tris(P, C, idx, zmax):
    """Clip indexed triangles at z = zmax, keeping z <= zmax. Returns new arrays."""
    tri = idx.reshape(-1, 3)
    keep_p, keep_c, new_idx = [], [], []
    vmap = {}

    def vid(p, c):
        key = (round(float(p[0]), 4), round(float(p[1]), 4), round(float(p[2]), 4),
               round(float(c[0]), 4), round(float(c[1]), 4), round(float(c[2]), 4))
        if key in vmap:
            return vmap[key]
        vmap[key] = len(keep_p)
        keep_p.append(p)
        keep_c.append(c)
        return vmap[key]

    def lerp(a, b, za, zb):
        t = (zmax - za) / (zb - za)
        return a + (b - a) * t

    dropped = kept = cut = 0
    for t in tri:
        p = P[t]
        c = C[t]
        z = p[:, 2]
        inside = z <= zmax
        n = int(inside.sum())
        if n == 3:
            a, b, cc = vid(p[0], c[0]), vid(p[1], c[1]), vid(p[2], c[2])
            new_idx.extend((a, b, cc))
            kept += 1
        elif n == 0:
            dropped += 1
        else:
            cut += 1
            # rotate so the odd vertex is first, then cut the two edges that cross
            k = int(np.argmin(inside)) if n == 2 else int(np.argmax(inside))
            p = np.roll(p, -k, axis=0)
            c = np.roll(c, -k, axis=0)
            ins = p[:, 2] <= zmax
            if n == 1:
                # one inside vertex: a single triangle survives
                p1 = lerp(p[0], p[1], p[0, 2], p[1, 2])
                c1 = lerp(c[0], c[1], p[0, 2], p[1, 2])
                p2 = lerp(p[0], p[2], p[0, 2], p[2, 2])
                c2 = lerp(c[0], c[2], p[0, 2], p[2, 2])
                a = vid(p[0], c[0])
                b = vid(p1, c1)
                d = vid(p2, c2)
                new_idx.extend((a, b, d))
            else:
                # two inside: a quad survives, as two triangles
                p1 = lerp(p[0], p[2], p[0, 2], p[2, 2])
                c1 = lerp(c[0], c[2], p[0, 2], p[2, 2])
                p2 = lerp(p[0], p[1], p[0, 2], p[1, 2])
                c2 = lerp(c[0], c[1], p[0, 2], p[1, 2])
                a = vid(p[1], c[1])
                b = vid(p[2], c[2])
                d = vid(p1, c1)
                e = vid(p2, c2)
                new_idx.extend((a, b, d))
                new_idx.extend((a, d, e))
    return (np.array(keep_p, dtype=np.float32).reshape(-1, 3),
            np.array(keep_c, dtype=np.float32).reshape(-1, 3),
            np.array(new_idx, dtype=np.uint32), dropped, kept, cut)


def main(src, dst, zmax=4.4):
    g, bb = read_glb(src)
    blob = bytearray()
    views = []
    accs = []

    def push(arr, target):
        while len(blob) % 4:
            blob.append(0)
        off = len(blob)
        blob.extend(arr.tobytes())
        views.append({'buffer': 0, 'byteOffset': off, 'byteLength': arr.nbytes, 'target': target})
        return len(views) - 1

    # pass 1: copy every untouched accessor's bytes verbatim, remember the mapping
    old_to_new_view = {}
    for vi, bv in enumerate(g['bufferViews']):
        st = bv.get('byteOffset', 0)
        chunk = bb[st:st + bv['byteLength']]
        while len(blob) % 4:
            blob.append(0)
        off = len(blob)
        blob.extend(chunk)
        views.append({'buffer': 0, 'byteOffset': off, 'byteLength': len(chunk),
                      'target': bv.get('target', 34962)})
        old_to_new_view[vi] = len(views) - 1

    new_accs = []
    for a in g['accessors']:
        na = dict(a)
        na['bufferView'] = old_to_new_view[a['bufferView']]
        new_accs.append(na)

    report = {}
    for m in g['meshes']:
        if m.get('name') not in CLIP_MESHES:
            continue
        for p in m['primitives']:
            P = acc(g, bb, p['attributes']['POSITION'])
            has_col = 'COLOR_0' in p['attributes']
            C = acc(g, bb, p['attributes']['COLOR_0'])[:, :3] if has_col else \
                np.ones((len(P), 3), dtype=np.float32)
            idx = acc(g, bb, p['indices']).ravel().astype(np.int64)
            nP, nC, nI, dropped, kept, cut = clip_tris(P, C, idx, zmax)
            ai_pos = p['attributes']['POSITION']
            ai_col = p['attributes'].get('COLOR_0')
            ai_idx = p['indices']
            new_accs[ai_pos] = {'bufferView': push(nP, 34962), 'componentType': 5126,
                                'count': len(nP), 'type': 'VEC3',
                                'min': nP.min(axis=0).tolist(), 'max': nP.max(axis=0).tolist()}
            if has_col:
                new_accs[ai_col] = {'bufferView': push(nC, 34962), 'componentType': 5126,
                                    'count': len(nC), 'type': 'VEC3'}
            new_accs[ai_idx] = {'bufferView': push(nI, 34963), 'componentType': 5125,
                                'count': len(nI), 'type': 'SCALAR'}
            report[m['name']] = report.get(m['name'], 0) + 1
            print('  %-20s prim: %d tris in -> %d tris out (kept %d, cut %d, dropped %d)' % (
                m['name'], len(idx) // 3, len(nI) // 3, kept, cut, dropped))

    # compaction: the clipped primitives left their old accessors unreferenced, and copying
    # those bytes is what made the first attempt 6 MB BIGGER than the file it trimmed. Drop
    # every bufferView no accessor points at, then rewrite the offsets.
    used = sorted({a['bufferView'] for a in new_accs})
    remap = {oi: ni for ni, oi in enumerate(used)}
    blob2 = bytearray()
    views2 = []
    for oi in used:
        v = views[oi]
        chunk = bytes(blob[v['byteOffset']:v['byteOffset'] + v['byteLength']])
        while len(blob2) % 4:
            blob2.append(0)
        views2.append({'buffer': 0, 'byteOffset': len(blob2), 'byteLength': len(chunk),
                       'target': v.get('target', 34962)})
        blob2.extend(chunk)
    for a in new_accs:
        a['bufferView'] = remap[a['bufferView']]
    blob = blob2
    views = views2
    g['accessors'] = new_accs
    g['bufferViews'] = views
    g['buffers'] = [{'byteLength': len(blob)}]
    jsb = json.dumps(g, separators=(',', ':')).encode()
    while len(jsb) % 4:
        jsb += b' '
    out = struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(jsb) + 8 + len(blob))
    out += struct.pack('<II', len(jsb), 0x4E4F534A) + jsb
    out += struct.pack('<II', len(blob), 0x004E4942) + bytes(blob)
    open(dst, 'wb').write(out)
    print('wrote %s  %d bytes (was %d)' % (dst, len(out), len(open(src, 'rb').read())))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 4.4)
