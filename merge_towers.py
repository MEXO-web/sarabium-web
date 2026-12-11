"""Merge the thirteen towers of the kit into one glb, as a set.

Why this file exists: the towers arrive as thirteen separate glTF files, each with its own
copy of the granite base texture and its own origin. Merging them by hand each time is how
you end up with thirteen copies of a 200 kB texture and towers that sit 1.6 m off the point
you placed them on.

What it does, per tower:
  - reads POSITION, NORMAL, TEXCOORD_0 and the index buffer for every primitive
  - measures the base footprint centre (everything below 1.5 m) and moves the tower so that
    centre is at the local origin. The file origins are NOT uniform: twelve sit at z +1.63,
    L at +2.07, M at +2.02, so a single hardcoded correction is wrong for two of thirteen
  - dedupes textures by the sha256 of the image bytes, so the shared granite base is stored
    once instead of thirteen times
  - dedupes materials by name, texture hash and the PBR factors, so identical materials
    across files become one material
  - lays the towers out along +x at a fixed spacing, tallest first, purely so the kit can be
    inspected; this is not a city layout

Run: python3 merge_towers.py /path/to/towers_dir -> /downloads/sarabium_web/sarabium_towers.glb
"""
import hashlib, json, os, struct, sys
import numpy as np

SRC = sys.argv[1] if len(sys.argv) > 1 else '/tmp/twk'
OUT = sys.argv[2] if len(sys.argv) > 2 else '/downloads/sarabium_web/sarabium_towers.glb'
SPACING = 60.0
BASE_BAND = 1.5


def read_glb(path):
    b = open(path, 'rb').read()
    total = struct.unpack('<III', b[:12])[2]
    off, chunks = 12, []
    while off < total:
        cl, ct = struct.unpack('<II', b[off:off + 8])
        chunks.append((ct, b[off + 8:off + 8 + cl]))
        off += 8 + cl
    return json.loads(chunks[0][1].decode('utf-8')), chunks[1][1]


def accessor(g, BIN, i):
    a = g['accessors'][i]
    bv = g['bufferViews'][a['bufferView']]
    nc = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}[a['type']]
    dt = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}[a['componentType']]
    start = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    isz = np.dtype(dt).itemsize * nc
    stride = bv.get('byteStride') or isz
    if stride == isz:
        return np.frombuffer(BIN, dtype=dt, count=a['count'] * nc, offset=start).reshape(a['count'], nc)
    out = np.empty((a['count'], nc), dtype=dt)
    for k in range(a['count']):
        out[k] = np.frombuffer(BIN, dtype=dt, count=nc, offset=start + k * stride)
    return out


def image_bytes(g, BIN, tex_index):
    """The PNG bytes behind a texture, so identical images can be stored once."""
    src = g['textures'][tex_index].get('source')
    if src is None:
        return None
    bv = g['bufferViews'][g['images'][src]['bufferView']]
    o = bv.get('byteOffset', 0)
    return BIN[o:o + bv['byteLength']]


images = {}          # sha -> (bytes, mime)
materials = {}       # key -> index
mat_list = []
towers = []
total_tris = 0

for fn in sorted(os.listdir(SRC)):
    if not fn.endswith('.glb'):
        continue
    g, BIN = read_glb(os.path.join(SRC, fn))
    mesh = g['meshes'][0]
    # base footprint centre from all position data
    P_all = np.vstack([np.asarray(accessor(g, BIN, pr['attributes']['POSITION']), np.float64)
                       for pr in mesh['primitives']])
    low = P_all[P_all[:, 1] < BASE_BAND]
    if len(low) < 4:
        low = P_all
    cx = float((low[:, 0].min() + low[:, 0].max()) / 2.0)
    cz = float((low[:, 2].min() + low[:, 2].max()) / 2.0)
    top = float(P_all[:, 1].max())
    parts = []
    for pr in mesh['primitives']:
        P = np.asarray(accessor(g, BIN, pr['attributes']['POSITION']), np.float32)
        N = np.asarray(accessor(g, BIN, pr['attributes']['NORMAL']), np.float32)
        UV = np.asarray(accessor(g, BIN, pr['attributes']['TEXCOORD_0']), np.float32)
        I = np.asarray(accessor(g, BIN, pr['indices']), np.uint32).reshape(-1)
        src_mat = g['materials'][pr['material']]
        pbr = src_mat.get('pbrMetallicRoughness', {})
        tex = pbr.get('baseColorTexture', {}).get('index')
        img = image_bytes(g, BIN, tex) if tex is not None else None
        isha = None
        if img is not None:
            isha = hashlib.sha256(img).hexdigest()
            if isha not in images:
                images[isha] = (img, g['images'][g['textures'][tex]['source']].get('mimeType', 'image/png'))
        key = (src_mat.get('name'), isha,
               tuple(pbr.get('baseColorFactor') or [1, 1, 1, 1]),
               pbr.get('metallicFactor'), pbr.get('roughnessFactor'),
               src_mat.get('alphaMode'), bool(src_mat.get('doubleSided', False)))
        if key not in materials:
            materials[key] = len(mat_list)
            mat_list.append(key)
        parts.append((materials[key], P, N, UV, I))
        total_tris += len(I) // 3
    towers.append({'file': fn, 'name': os.path.splitext(fn)[0], 'parts': parts,
                   'cx': cx, 'cz': cz, 'top': top,
                   'footprint': (float(low[:, 0].max() - low[:, 0].min()),
                                 float(low[:, 2].max() - low[:, 2].min()))})

towers.sort(key=lambda t: -t['top'])
print('towers merged: %d, triangles %d, materials %d, textures %d'
      % (len(towers), total_tris, len(mat_list), len(images)), flush=True)
for i, t in enumerate(towers):
    print('  %-22s %6.2f x %6.2f m  top %6.2f m  origin correction z %+.2f  placed at x %+7.1f'
          % (t['name'], t['footprint'][0], t['footprint'][1], t['top'], -t['cz'], i * SPACING), flush=True)

# ---- build the merged glTF ---------------------------------------------------------
bin_parts, bin_len = [], 0
buffer_views, accessors, meshes, nodes = [], [], [], []


def add_view(arr_bytes, target=None):
    global bin_len
    while bin_len % 4:
        bin_parts.append(b'\0'); bin_len += 1
    bv = {'buffer': 0, 'byteOffset': bin_len, 'byteLength': len(arr_bytes)}
    if target:
        bv['target'] = target
    buffer_views.append(bv)
    bin_parts.append(arr_bytes); bin_len += len(arr_bytes)
    return len(buffer_views) - 1


def add_acc(arr, ctype, atype, mins=None, maxs=None, target=None):
    bv = add_view(arr.tobytes(), target)
    a = {'bufferView': bv, 'componentType': ctype, 'count': len(arr), 'type': atype}
    if mins is not None:
        a['min'] = mins; a['max'] = maxs
    accessors.append(a)
    return len(accessors) - 1


img_index = {}
for sha, (data, mime) in images.items():
    bv = add_view(data)
    img_index[sha] = len(img_index)

gl_images = [{'bufferView': v, 'mimeType': images[s][1], 'name': 'tex_%d' % i}
             for i, (s, v) in enumerate(zip(images.keys(), img_index.values()))]
# bufferView indices for images, in the same order
img_sha_order = list(images.keys())
gl_images = []
for i, sha in enumerate(img_sha_order):
    bv = add_view(images[sha][0])
    gl_images.append({'bufferView': bv, 'mimeType': images[sha][1], 'name': 'tex_%02d' % i})

gl_textures = [{'sampler': 0, 'source': i} for i in range(len(gl_images))]
gl_materials = []
for key in mat_list:
    name, isha, bcf, mf, rf, alpha, dbl = key
    m = {'name': name or 'mat', 'pbrMetallicRoughness': {'baseColorFactor': list(bcf),
                                                         'metallicFactor': mf if mf is not None else 1.0,
                                                         'roughnessFactor': rf if rf is not None else 1.0}}
    if isha is not None:
        m['pbrMetallicRoughness']['baseColorTexture'] = {'index': img_sha_order.index(isha)}
    if alpha:
        m['alphaMode'] = alpha
    if dbl:
        m['doubleSided'] = True
    gl_materials.append(m)

for i, t in enumerate(towers):
    prims = []
    ox = i * SPACING
    for mi, P, N, UV, I in t['parts']:
        P2 = P.copy()
        P2[:, 0] = P2[:, 0] - t['cx'] + ox
        P2[:, 2] = P2[:, 2] - t['cz']
        mn = [float(v) for v in P2.min(axis=0)]
        mx = [float(v) for v in P2.max(axis=0)]
        aP = add_acc(np.asarray(P2, np.float32), 5126, 'VEC3', mn, mx, 34962)
        aN = add_acc(np.asarray(N, np.float32), 5126, 'VEC3', None, None, 34962)
        aU = add_acc(np.asarray(UV, np.float32), 5126, 'VEC2', None, None, 34962)
        aI = add_acc(np.asarray(I, np.uint32), 5125, 'SCALAR', None, None, 34963)
        prims.append({'attributes': {'POSITION': aP, 'NORMAL': aN, 'TEXCOORD_0': aU},
                      'indices': aI, 'material': mi, 'mode': 4})
    meshes.append({'name': t['name'], 'primitives': prims})
    nodes.append({'name': t['name'], 'mesh': len(meshes) - 1,
                  'extras': {'source_file': t['file'], 'top_m': round(t['top'], 2),
                             'footprint_m': [round(v, 2) for v in t['footprint']],
                             'origin_correction_m': [round(-t['cx'], 3), round(-t['cz'], 3)]}})

while bin_len % 4:
    bin_parts.append(b'\0'); bin_len += 1
blob = b''.join(bin_parts)

gltf = {
    'asset': {'version': '2.0', 'generator': 'sarabium merge_towers.py'},
    'scene': 0,
    'scenes': [{'name': 'sarabium_towers', 'nodes': list(range(len(nodes)))}],
    'nodes': nodes, 'meshes': meshes, 'materials': gl_materials,
    'images': gl_images, 'textures': gl_textures,
    'samplers': [{'magFilter': 9729, 'minFilter': 9987, 'wrapS': 10497, 'wrapT': 10497}],
    'accessors': accessors, 'bufferViews': buffer_views,
    'buffers': [{'byteLength': len(blob)}],
}
js = json.dumps(gltf, separators=(',', ':')).encode('utf-8')
js += b' ' * ((4 - len(js) % 4) % 4)
total = 12 + 8 + len(js) + 8 + len(blob)
with open(OUT, 'wb') as fh:
    fh.write(struct.pack('<III', 0x46546C67, 2, total))
    fh.write(struct.pack('<II', len(js), 0x4E4F534A)); fh.write(js)
    fh.write(struct.pack('<II', len(blob), 0x004E4942)); fh.write(blob)
print('wrote %s %d bytes, triangles %d, materials %d, textures %d'
      % (OUT, total, total_tris, len(gl_materials), len(gl_images)), flush=True)
