"""Place the thirteen towers on their plots and bake them to world coordinates.

The merged kit is an asset at the origin; this puts each tower where the approved plot file
says, with the base-centre correction measured from each file, so the map, the block and the
towers all live in one world frame. Output is a glb whose geometry is already in world space,
so the app can add it as one node without a transform.

Run: python3 place_towers.py /tmp/twk /downloads/sarabium_web/tower_plots_final.json
"""
import hashlib, json, math, os, struct, sys
import numpy as np

SRC = sys.argv[1] if len(sys.argv) > 1 else '/tmp/twk'
PLOTS = sys.argv[2] if len(sys.argv) > 2 else '/downloads/sarabium_web/tower_plots_final.json'
OUT = '/downloads/sarabium_web/sarabium_towers_placed.glb'
TH = math.radians(27.390)
CT, ST = math.cos(TH), math.sin(TH)
BASE_BAND = 1.5


def read_glb(path):
    b = open(path, 'rb').read()
    total = struct.unpack('<III', b[:12])[2]
    off, chunks = 12, []
    while off < total:
        cl, ct = struct.unpack('<II', b[off:off + 8])
        chunks.append((ct, b[off + 8:off + 8 + cl])); off += 8 + cl
    return json.loads(chunks[0][1].decode('utf-8')), chunks[1][1]


def accessor(g, BIN, i):
    a = g['accessors'][i]; bv = g['bufferViews'][a['bufferView']]
    nc = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}[a['type']]
    dt = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}[a['componentType']]
    start = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    isz = np.dtype(dt).itemsize * nc
    stride = bv.get('byteStride') or isz
    if stride == isz:
        return np.frombuffer(BIN, dtype=dt, count=a['count'] * nc, offset=start).reshape(a['count'], nc)
    out = np.empty((a['count'], nc), dt)
    for k in range(a['count']):
        out[k] = np.frombuffer(BIN, dtype=dt, count=nc, offset=start + k * stride)
    return out


plots = json.load(open(PLOTS))['plots']
images, mat_list, mat_index = {}, [], {}
bin_parts, bin_len, buffer_views, accessors, meshes, nodes = [], 0, [], [], [], []


def add_view(b):
    global bin_len
    while bin_len % 4:
        bin_parts.append(b'\0'); bin_len += 1
    buffer_views.append({'buffer': 0, 'byteOffset': bin_len, 'byteLength': len(b)})
    bin_parts.append(b); bin_len += len(b)
    return len(buffer_views) - 1


def add_acc(arr, ctype, atype, mn=None, mx=None, target=None):
    bv = add_view(arr.tobytes())
    if target:
        buffer_views[bv]['target'] = target
    a = {'bufferView': bv, 'componentType': ctype, 'count': len(arr), 'type': atype}
    if mn is not None:
        a['min'] = mn; a['max'] = mx
    accessors.append(a)
    return len(accessors) - 1


report = []
for plot in plots:
    name = plot['tower']
    path = os.path.join(SRC, 'SarabiumTower_%s.glb' % name)
    g, BIN = read_glb(path)
    mesh = g['meshes'][0]
    Pall = np.vstack([np.asarray(accessor(g, BIN, pr['attributes']['POSITION']), np.float64)
                      for pr in mesh['primitives']])
    low = Pall[Pall[:, 1] < BASE_BAND]
    cx = float((low[:, 0].min() + low[:, 0].max()) / 2.0)
    cz = float((low[:, 2].min() + low[:, 2].max()) / 2.0)
    prims = []
    for pr in mesh['primitives']:
        P = np.asarray(accessor(g, BIN, pr['attributes']['POSITION']), np.float64)
        N = np.asarray(accessor(g, BIN, pr['attributes']['NORMAL']), np.float64)
        UV = np.asarray(accessor(g, BIN, pr['attributes']['TEXCOORD_0']), np.float64)
        I = np.asarray(accessor(g, BIN, pr['indices']), np.uint32).reshape(-1)
        src = g['materials'][pr['material']]
        pbr = src.get('pbrMetallicRoughness', {})
        tex = pbr.get('baseColorTexture', {}).get('index')
        isha = None
        if tex is not None:
            s = g['textures'][tex]['source']
            bv = g['bufferViews'][g['images'][s]['bufferView']]
            o = bv.get('byteOffset', 0)
            data = BIN[o:o + bv['byteLength']]
            isha = hashlib.sha256(data).hexdigest()
            if isha not in images:
                images[isha] = (data, g['images'][s].get('mimeType', 'image/png'))
        key = (src.get('name'), isha, tuple(pbr.get('baseColorFactor') or [1, 1, 1, 1]),
               pbr.get('metallicFactor'), pbr.get('roughnessFactor'),
               src.get('alphaMode'), bool(src.get('doubleSided', False)))
        if key not in mat_index:
            mat_index[key] = len(mat_list); mat_list.append(key)
        # local (x, y, z) -> world: glTF z negated onto the map's y, rotated, translated
        lx = P[:, 0] - cx; lz = P[:, 2] - cz
        wx = plot['x'] + lx * CT - (-lz) * ST
        wy = plot['y'] + lx * ST + (-lz) * CT
        Pw = np.column_stack([wx, wy, P[:, 1]]).astype(np.float32)
        # normals: rotate the same way
        nx = N[:, 0]; nz = N[:, 2]
        Nw = np.column_stack([nx * CT + nz * ST, nx * ST - nz * CT, N[:, 1]]).astype(np.float32)
        aP = add_acc(Pw, 5126, 'VEC3', [float(v) for v in Pw.min(axis=0)], [float(v) for v in Pw.max(axis=0)], 34962)
        aN = add_acc(Nw, 5126, 'VEC3', None, None, 34962)
        aU = add_acc(UV.astype(np.float32), 5126, 'VEC2', None, None, 34962)
        aI = add_acc(I, 5125, 'SCALAR', None, None, 34963)
        prims.append({'attributes': {'POSITION': aP, 'NORMAL': aN, 'TEXCOORD_0': aU},
                      'indices': aI, 'material': mat_index[key], 'mode': 4})
    meshes.append({'name': name, 'primitives': prims})
    nodes.append({'name': name, 'mesh': len(meshes) - 1,
                  'extras': {'height_m': plot['height_m'], 'plot': [plot['x'], plot['y']],
                             'from_L_m': plot.get('from_L_m')}})
    report.append((name, plot['height_m'], plot['x'], plot['y'], float(Pall[:, 1].max())))

img_sha = list(images.keys())
gl_images = []
for i, sha in enumerate(img_sha):
    gl_images.append({'bufferView': add_view(images[sha][0]), 'mimeType': images[sha][1], 'name': 'tex_%02d' % i})
gl_textures = [{'sampler': 0, 'source': i} for i in range(len(gl_images))]
gl_materials = []
for key in mat_list:
    nm, isha, bcf, mf, rf, alpha, dbl = key
    m = {'name': nm or 'mat', 'pbrMetallicRoughness': {
        'baseColorFactor': list(bcf),
        'metallicFactor': 1.0 if mf is None else mf,
        'roughnessFactor': 1.0 if rf is None else rf}}
    if isha is not None:
        m['pbrMetallicRoughness']['baseColorTexture'] = {'index': img_sha.index(isha)}
    if alpha:
        m['alphaMode'] = alpha
    if dbl:
        m['doubleSided'] = True
    gl_materials.append(m)

while bin_len % 4:
    bin_parts.append(b'\0'); bin_len += 1
blob = b''.join(bin_parts)
gltf = {'asset': {'version': '2.0', 'generator': 'sarabium place_towers.py'},
        'scene': 0, 'scenes': [{'name': 'sarabium_towers_placed', 'nodes': list(range(len(nodes)))}],
        'nodes': nodes, 'meshes': meshes, 'materials': gl_materials, 'images': gl_images,
        'textures': gl_textures,
        'samplers': [{'magFilter': 9729, 'minFilter': 9987, 'wrapS': 10497, 'wrapT': 10497}],
        'accessors': accessors, 'bufferViews': buffer_views, 'buffers': [{'byteLength': len(blob)}]}
js = json.dumps(gltf, separators=(',', ':')).encode('utf-8')
js += b' ' * ((4 - len(js) % 4) % 4)
total = 12 + 8 + len(js) + 8 + len(blob)
with open(OUT, 'wb') as fh:
    fh.write(struct.pack('<III', 0x46546C67, 2, total))
    fh.write(struct.pack('<II', len(js), 0x4E4F534A)); fh.write(js)
    fh.write(struct.pack('<II', len(blob), 0x004E4942)); fh.write(blob)
print('placed %d towers -> %s (%d bytes, %d materials, %d textures)' % (len(report), OUT, total, len(gl_materials), len(gl_images)))
for r in sorted(report, key=lambda r: -r[1]):
    print('  %-2s top %6.2f m at (%.2f, %.2f)' % (r[0], r[1], r[2], r[3]))
