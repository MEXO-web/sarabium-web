import io
# 1. street props, road markings and vehicles get their own layer so they keep vertex colours
p = '/downloads/sarabium/build_fx3d.py'
s = open(p).read()
anchor = "# centre line on the big road, dashed"
assert s.count(anchor) == 1
s = s.replace(anchor, "setL(6)   # street props keep their own vertex colour: layer 7 is atlas-textured facades\n" + anchor)
old = """# ---- street life: poles and wires, palms, walls, shopfronts, kiosk, parked cars, people ----
setL(7)"""
new = """# ---- street life: poles and wires, palms, walls, shopfronts, kiosk, parked cars, people ----
setL(6)"""
assert s.count(old) == 1
s = s.replace(old, new)
open(p, 'w').write(s)

# 2. exporter: name the new node, and stop the sidecar describing the file wrongly
p = '/downloads/sarabium/export_web.py'
s = open(p).read()
old = "names = {-1: 'water', 0: 'ground', 1: 'kerb_and_shoulder', 2: 'road_surface', 3: 'railway',\n         4: 'crossing_furniture', 5: 'water', 7: 'buildings'}"
new = "names = {-1: 'water', 0: 'ground', 1: 'kerb_and_shoulder', 2: 'road_surface', 3: 'railway',\n         4: 'crossing_furniture', 5: 'water', 6: 'street_props', 7: 'buildings'}"
assert s.count(old) == 1
s = s.replace(old, new)
oldn = """        "notes": ["no textures, no UVs, no normals",
                  "set flatShading: true on the materials, or computeVertexNormals() if smooth is wanted",
                  "buildings are plain prisms here; the detailed facades are in the big export",
                  "sign boards are flat quads in the sign's dominant colour"],"""
newn = """        "notes": ["no vertex normals are written: renderers derive flat per-face normals from the triangle winding",
                  "one atlas page (sarabium_atlas.jpg, 759 KB) carries the building facades, the crossing deck and the sign boards",
                  "building walls are cut to one 4 m x 3 m atlas tile per cell; roofs use a flat concrete colour",
                  "street_props (parked vehicles, kiosk, tuk-tuk, poles, palms, people, road markings) keep per-vertex colour and are not textured",
                  "ground, road surface and street props carry COLOR_0; the textured nodes carry TEXCOORD_0 instead",
                  "collision rings are the building and prop footprints, in the separate collider and footprints files"],"""
assert s.count(oldn) == 1
s = s.replace(oldn, newn)
open(p, 'w').write(s)
print('patched build_fx3d.py and export_web.py')
