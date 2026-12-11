"""Export the finished Sarabium block to glTF 2.0 (.glb) plus a sidecar JSON.

Coordinates: the model frame is metres, x east, y north, z up, origin at the SW corner of the
2 km frame (S 30.46689, W 32.31057). glTF is Y-up right-handed, so the file writes
(X, Y, Z) = (x, z, -y). That transform has determinant +1, so winding and normals carry over.
"""
import json, math, os, pickle, struct, time
import numpy as np
from PIL import Image

import os as _os
D = _os.environ.get('SARABIUM_DIR') or (_os.path.dirname(_os.path.abspath(__file__)) + '/')
OUT = _os.environ.get('SARABIUM_OUT') or (_os.path.dirname(D.rstrip('/')) + '/sarabium_export/')
os.makedirs(OUT, exist_ok=True)
f = json.load(open(D + 'frame_fx.json'))
MX = 111320 * math.cos(math.radians((f['N'] + f['S']) / 2)); MY = 110574
Wm = (f['E'] - f['W']) * MX; Hm = (f['N'] - f['S']) * MY

LAY = pickle.load(open(D + 'tris_fx.pkl', 'rb'))
TEX = LAY.get('TEX', [])

names = {-1: 'water', 0: 'ground', 1: 'kerb_and_shoulder', 2: 'road_surface', 3: 'railway',
         4: 'crossing_furniture', 7: 'buildings'}

bin_parts = []          # raw bytes, in order
buffer_views = []
accessors = []
meshes = []
nodes = []
materials = [{
    "name": "flat_vertex_colour",
    "doubleSided": True,
    "pbrMetallicRoughness": {"baseColorFactor": [1.0, 1.0, 1.0, 1.0],
                             "metallicFactor": 0.0, "roughnessFactor": 0.92}
}]
images = []
textures = []
samplers = [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}]


def add_view(data, target=None):
    off = sum(len(p) for p in bin_parts)
    pad = (4 - (len(data) % 4)) % 4
    if pad: data = data + b'\x00' * pad
    bin_parts.append(data)
    v = {"buffer": 0, "byteOffset": off, "byteLength": len(data) - pad}
    if target: v["target"] = target
    buffer_views.append(v)
    return len(buffer_views) - 1


def add_acc(view, ctype, count, atype, mn=None, mx_=None, norm=False):
    a = {"bufferView": view, "componentType": ctype, "count": count, "type": atype}
    if mn is not None: a["min"] = mn; a["max"] = mx_
    if norm: a["normalized"] = True
    accessors.append(a)
    return len(accessors) - 1


def tri_arrays(tris):
    n = len(tris)
    P = np.empty((n * 3, 3), np.float32)
    N = np.empty((n * 3, 3), np.float32)
    C = np.empty((n * 3, 4), np.uint8)
    for i, (p0, p1, p2, c) in enumerate(tris):
        a = np.array(p0, np.float64); b = np.array(p1, np.float64); d = np.array(p2, np.float64)
        nn = np.cross(b - a, d - a); ln = np.linalg.norm(nn)
        nn = nn / ln if ln > 1e-12 else np.array([0.0, 0.0, 1.0])
        for k, p in enumerate((a, b, d)):
            P[i * 3 + k] = (p[0], p[2], -p[1])
            N[i * 3 + k] = (nn[0], nn[2], -nn[1])
        C[i * 3:i * 3 + 3] = (min(255, int(c[0] * 255)), min(255, int(c[1] * 255)), min(255, int(c[2] * 255)), 255)
    return P, N, C


def mesh_from_tris(tris, name, material=0, uvs=None):
    P, N, C = tri_arrays(tris)
    idx = np.arange(len(P), dtype=np.uint32)
    vp = add_view(P.tobytes(), 34962)
    ap = add_acc(vp, 5126, len(P), "VEC3", [float(P[:, 0].min()), float(P[:, 1].min()), float(P[:, 2].min())],
                 [float(P[:, 0].max()), float(P[:, 1].max()), float(P[:, 2].max())])
    vn = add_view(N.tobytes(), 34962)
    an = add_acc(vn, 5126, len(N), "VEC3")
    vc = add_view(C.tobytes(), 34962)
    ac = add_acc(vc, 5121, len(C), "VEC4", norm=True)
    vi = add_view(idx.tobytes(), 34963)
    ai = add_acc(vi, 5125, len(idx), "SCALAR")
    prim = {"attributes": {"POSITION": ap, "NORMAL": an, "COLOR_0": ac}, "indices": ai, "material": material}
    if uvs is not None:
        UV = np.asarray(uvs, np.float32)
        vu = add_view(UV.tobytes(), 34962)
        au = add_acc(vu, 5126, len(UV), "VEC2")
        prim["attributes"]["TEXCOORD_0"] = au
    meshes.append({"name": name, "primitives": [prim]})
    nodes.append({"name": name, "mesh": len(meshes) - 1})
    return len(meshes) - 1


report = {}
for lay in sorted([k for k in LAY if k != 'TEX']):
    tris = LAY[lay]
    if not tris: continue
    mesh_from_tris(tris, names.get(lay, 'layer%d' % lay))
    report[names.get(lay, 'layer%d' % lay)] = len(tris)
print('layers written', report, flush=True)

# ---- sign boards: one mesh per image, textured material ----
by_img = {}
for q in TEX:
    p0, p1, p2, p3, path = q[:5]
    a1 = np.array(p1) - np.array(p0); a3 = np.array(p3) - np.array(p0)
    ar = 0.5 * float(np.linalg.norm(np.cross(a1, a3)))
    if ar < 0.01: continue
    by_img.setdefault(path, []).append((p0, p1, p2, p3))
print('sign images', len(by_img), 'quads', sum(len(v) for v in by_img.values()), flush=True)

sign_records = []
for path, quads in sorted(by_img.items()):
    tris = []; uvs = []
    for (p0, p1, p2, p3) in quads:
        tris.append((p0, p1, p2, (1, 1, 1))); uvs += [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0)]
        tris.append((p0, p2, p3, (1, 1, 1))); uvs += [(0.0, 1.0), (1.0, 0.0), (0.0, 0.0)]
        cx = sum(p[0] for p in (p0, p1, p2, p3)) / 4; cy = sum(p[1] for p in (p0, p1, p2, p3)) / 4
        sign_records.append({"image": os.path.basename(path), "centre": [round(cx, 2), round(cy, 2), round(p0[2], 2)],
                             "width_m": round(math.hypot(p1[0] - p0[0], p1[1] - p0[1]), 2),
                             "height_m": round(abs(p2[2] - p0[2]), 2)})
    png = open(path, 'rb').read()
    vi = add_view(png)
    images.append({"bufferView": vi, "mimeType": "image/png", "name": os.path.basename(path)})
    textures.append({"sampler": 0, "source": len(images) - 1})
    materials.append({"name": 'sign_' + os.path.basename(path).replace('.png', ''), "doubleSided": True,
                      "pbrMetallicRoughness": {"baseColorFactor": [1.0, 1.0, 1.0, 1.0], "metallicFactor": 0.0,
                                               "roughnessFactor": 0.85,
                                               "baseColorTexture": {"index": len(textures) - 1}}})
    mesh_from_tris(tris, 'sign_' + os.path.basename(path).replace('.png', ''), len(materials) - 1, uvs=uvs)

# ---- assemble GLB ----
gltf = {
    "asset": {"version": "2.0", "generator": "sarabium chain - export_glb.py"},
    "scene": 0,
    "scenes": [{"name": "sarabium_block", "nodes": list(range(len(nodes)))}],
    "nodes": nodes, "meshes": meshes, "materials": materials, "accessors": accessors,
    "bufferViews": buffer_views, "buffers": [{"byteLength": 0}],
}
if images:
    gltf["images"] = images; gltf["textures"] = textures; gltf["samplers"] = samplers
js = json.dumps(gltf, separators=(',', ':')).encode('utf-8')
js += b' ' * ((4 - len(js) % 4) % 4)
binblob = b''.join(bin_parts)
gltf["buffers"][0]["byteLength"] = len(binblob)
js = json.dumps(gltf, separators=(',', ':')).encode('utf-8')
js += b' ' * ((4 - len(js) % 4) % 4)
total = 12 + 8 + len(js) + 8 + len(binblob)
glb = OUT + 'sarabium_block.glb'
with open(glb, 'wb') as fh:
    fh.write(struct.pack('<III', 0x46546C67, 2, total))
    fh.write(struct.pack('<II', len(js), 0x4E4F534A)); fh.write(js)
    fh.write(struct.pack('<II', len(binblob), 0x004E4942)); fh.write(binblob)
print('wrote', glb, round(total / 1e6, 1), 'MB', flush=True)

# ---- sidecar ----
polys = json.load(open(D + 'polys_x_m.json')); hs = np.load(D + 'h_fx.npy')
buildings = []
for i, ap in enumerate(polys):
    xs = [p[0] for p in ap]; ys = [p[1] for p in ap]
    ar = 0.0
    for k in range(len(ap)):
        j = (k + 1) % len(ap)
        ar += ap[k][0] * ap[j][1] - ap[j][0] * ap[k][1]
    ar = abs(ar) / 2.0
    if ar < 12 or ar > 1500: continue
    cx = sum(xs) / len(xs); cy = sum(ys) / len(ys)
    buildings.append({"id": "b%04d" % i, "footprint": [[round(x, 2), round(y, 2)] for x, y in ap],
                      "centre": [round(cx, 2), round(cy, 2)], "height_m": round(float(hs[i]), 2),
                      "area_m2": round(ar, 1)})
side = {
    "meta": {
        "name": "sarabium_block",
        "generated": time.strftime('%Y-%m-%dT%H:%M:%S'),
        "units": "metres", "up": "+Y (glTF)",
        "origin": {"lat": f['S'], "lon": f['W'],
                   "note": "SW corner of the 2 km frame at ground level; frame x east, y north, z up"},
        "axis_convention": {
            "model_frame": "x east, y north, z up, metres, origin at the frame SW corner",
            "gltf_file": "X = frame x (east), Y = frame z (up), Z = -frame y (south)",
            "unity_world": "X = frame x (east), Y = frame z (up), Z = frame y (north); i.e. Unity (X,Y,Z) = (fx, fz, fy)",
            "winding": "transform determinant +1, so triangle winding and normals are unchanged"},
        "frame": {"S": f['S'], "N": f['N'], "W": f['W'], "E": f['E'],
                  "width_m": round(Wm, 1), "height_m": round(Hm, 1)},
        "counts": {"triangles": int(sum(report.values())), "layers": report,
                   "sign_boards": sum(len(v) for v in by_img.values()), "sign_images": len(by_img),
                   "buildings": len(buildings)},
        "materials": "one flat PBR material driven by COLOR_0 vertex colour; signs carry their PNG as baseColorTexture",
    },
    "landmarks": {
        "level_crossing": {"frame_m": [959.4, 966.0], "note": "centre of the road/rail crossing used by the renderer"},
        "camera_v7": {"frame_m": [959.2, 967.6], "eye_m": 1.70, "bearing_deg": 55.2, "hfov_deg": 66,
                      "lat": 30.475691, "lon": 32.320594},
    },
    "collision": {
        "buildings": [{"id": b["id"], "polygon": b["footprint"], "height_m": b["height_m"]} for b in buildings],
        "ground": {"type": "plane", "z": 0.0, "extent_m": [round(Wm, 1), round(Hm, 1)]},
        "note": "buildings are vertical prisms on the ground plane; the road, kerbs and railway are in the mesh and can be walked on the plane",
    },
    "buildings": buildings,
    "signs": sign_records,
}
json.dump(side, open(OUT + 'sarabium_block_meta.json', 'w'), indent=1)
print('wrote sidecar', len(buildings), 'buildings,', len(sign_records), 'signs', flush=True)
