# Sarabium level crossing, 3D map - handoff archive (facade pass)

Everything here rebuilds the current model from scratch. Nothing in the chain is half-written.

## Entry point (exact commands, in this order, from /downloads/sarabium/)

    python3 water_cells.py                     # only if frame_fx_z19.jpg is present; water_cells.json is already shipped
    CROSS_EXCL=420 python3 build_fx3d.py       # ground, roads, rail, crossing furniture, canal, street life -> tris_fx.pkl
    python3 detail_cross.py                    # detailed facades for buildings within 420 m -> merged into tris_fx.pkl
    python3 render_fx2.py v7_cross t1_block    # frames -> h_v7_cross.jpg, h_t1_block.jpg

Build 6 s, detail 9 s, one frame 25-30 s. tris_fx.pkl is 77 MB and is NOT shipped; it rebuilds from the
two middle commands.

CROSS_EXCL in build_fx3d.py and R in detail_cross.py must match (both 420 now), or buildings are either
doubled or missing.

## What changed in this pass (facades only)

No change to the camera, the physics, the car, the road surface, the canal, the street grid or the
footprint set. The facade generator `bldg()` and the palette `wallfam()`/`wallc()` in build_blk.py were
rewritten; detail_cross.py now passes a per-building level of detail (lod 2 under 85 m from the v7 camera,
1 under 210 m, 0 beyond).

- Palette: five families (bare brick, faded ochre, dirty cream, cement grey, salmon) with a per-building
  tone shift, a painted plinth (dark grey / blue / green / red-brown), and a parapet tone that is often
  not the wall tone. Brick buildings get course banding; plastered ones get patches where the render has
  fallen off and exposed brick.
- Dirt: every wall is split into bands with a gradient that darkens toward the bottom of each storey, a
  hard dirt line under each slab, an overall darkening toward the ground, vertical stains, and a dark
  streak below every window.
- Openings are now cut out of the wall geometry instead of being quads laid over it. That removed the
  half-triangle artefacts the painter's-algorithm renderer produced when a window quad and a wall quad
  had nearly equal depth sums.
- Windows: glass at the wall plane, light frame bars proud of it, sill 0.13 m out, lintel above, a
  transom on half of them, a third of them with wooden shutters, a few with metal grilles.
- Balconies: concrete slab with a dark underside, then one of three parapets - black bar railing, brick
  infill with a cap, or glazed - continuous along the facade or per window. Laundry and potted plants on
  some.
- Ground floors: painted plinth band, blue/green/brown ribbed roller shutter, open shop with a lit
  interior, goods shelves, counter and two bulbs, or a door with a step and a frame. Striped awning with
  a valance, plus a sign board above it.
- Roof: parapet with a different tone, water tanks, dishes, rebar spikes, laundry lines.

Triangles: 224,570 before facade detail, 951,772 after (553 detailed buildings within 420 m).

## Shop signage (new in this pass)

- `signs.py` renders painted shop boards with real Arabic shaping: Pillow with libraqm is present in this
  image, so `direction='rtl', language='ar'` gives correct joining and right-to-left order. Fourteen
  trades with Egyptian names (كشري أبو أحمد, ورشة حدادة, مقهى النور, بقالة الخير, فرن العيش, صيدلية الشفاء,
  حلاق الأسطى رجب, محل الموبايلات ...), eight painted background colours, three text tones, fitted to the
  board, with scuffs and a dirty bottom edge. Output PNGs are cached in `signs/`.
- The renderer had no texture path. `render_fx2.py` now carries a `TEX` list in the pickle: quads given as
  four corners plus an image path, rasterised with perspective-correct UV interpolation (1/z weights),
  fogged and shaded like everything else. If a quad is mirrored on screen the U coordinates are flipped,
  which is what keeps the Arabic reading the right way round on faces that run the other way.
- `bldg()` puts a textured board over the flat backing board on every street-facing shop bay, and adds
  crates, a drinks fridge and a stool outside the shop.

## Frames

- v7_cross   eye level at 30.475691 N, 32.320594 E, bearing 55.2 deg true, 66 deg hfov, eye 1.70 m
- t1_block   straight down, north up, 620 m over the crossing, ~580 m across
- t0_full    2 km top view for comparison with the satellite sheet (cmp_2km.jpg is satellite left, model right)
- v9_crossair, v10_road, v11_canal

## Data files

- frame_fx.json      the 2 km frame: S 30.46689, N 30.48497, W 32.31057, E 32.33141
- frame_fx_z19.jpg   the satellite sheet (7772x7825, 0.2573 m/px, 20 MB) is still NOT in this archive.
                     Without it build_fx3d.py falls back to the heights already measured from it
                     (h_fx.npy / h_src.json) and prints a line saying so. Re-fetch the tile for that bbox
                     at z19 to re-measure.
- tile_small.jpg     re-fetched here: an Esri World Imagery mosaic at z17 for the frame bbox, cropped and
                     resampled to 1000x1000. build_fx3d.py samples it for roof and wall colours of the
                     buildings outside the 420 m detail zone. The original was a downsample of the z19
                     sheet; this one is coarser (about 2 m/px).
- canal_centerline.json  regenerated from canal_osm.json in the old-frame pixel space, because
                     retrace_canal.py needs frame_fx_z19.jpg. Only render_fx2.py's canal views read it.
- polys_x_m.json     1,873 building footprints in frame metres (traced from the sheet)
- h_fx.npy           building heights in metres (1,257 measured from shadows, 616 filled)
- water_cells.json   4 m water cells, solidity-filtered (2,408 cells)
- roofs_auto.json    365 imagery-extracted roofs
- ground_cols.json   20 m ground colours sampled from the sheet
- canal_osm.json     canal centrelines in frame metres
- osm_2km.osm        roads and railway for the frame
- build_blk.py       the building generator: palette, wall/opening/balcony/roof code

## Model state at handoff

- Asphalt is black tarmac: dark base, polished wheel tracks, repair patches, dust fringe, kerb line.
- Canal water only where the satellite shows water; the main canal surface comes from the OSM centreline
  plus the 28 m survey width.
- Street life: power poles with sagging wires, palms, low walls, a kiosk, parked cars, a tuk-tuk, people.
- 553 buildings within 420 m carry the full facade; the rest are extruded roofs coloured from the sheet.

## Known weaknesses

- The renderer has no shadow map and no textures. All grime is geometry and per-face colour, so facades
  read cleaner and flatter than the concept image.
- The sky gradient, the fog colour and the sun direction are in render_fx2.py and were left alone. The
  concept's warm hazy sky and low sun are the largest remaining colour difference in the frame.
- The street is much wider in the model than in the concept image (that is the traced layout, not the
  facades). The concept's narrow canyon is what makes it feel enclosed.
- The painter's algorithm still sorts by the sum of the three vertex depths. Long thin quads spanning a
  whole facade can flicker against the wall behind them, so wall and parapet geometry is tiled into
  pieces of about 2 m; keep any new detail geometry small for the same reason.
- Ground is still 20 m colour cells; buildings outside 420 m have no facade.
- Wheel tracks can still read slightly pale at grazing angles.

## Target

Facade pass target is the concept image sarabium_street_gta (sent by the user). What is still short of it: painted trade lettering on blank walls and hand-painted prices/phone numbers
are not in yet; the awnings are striped down the fall but have no scalloped edge; the shop interiors are
one lit back panel and shelves rather than a full fit-out; there are no people or vehicles in the near
field; and nothing casts a cast shadow on the wall.

## Export to Unity (added 2026-12-11)

`export_glb.py` runs as the last step of `run_all.sh` and writes, next to the repo:

- `sarabium_export/sarabium_block.glb` - glTF 2.0 binary, 95.5 MB, 969,634 triangles,
  91 meshes (one per layer plus per-sign meshes), 85 materials, 84 embedded PNG sign images.
- `sarabium_export/sarabium_block_meta.json` - sidecar: coordinate convention and origin,
  landmarks (level crossing, reference camera), 1,843 building footprint polygons with heights
  for collider generation, and 699 sign records.

Units are metres, 1:1. glTF is Y-up right-handed; frame coordinates (fx, fz) become Unity
(X, Y, Z) = (fx, height, fz), origin at the south-west corner of the frame
(30.46689 N, 32.31057 E) at ground level. See `UNITY_HANDOFF.md` for the full spec.

The export is deterministic: a fresh clone produces a byte-identical .glb (md5
7b9731e67247ba602cb5a3b5a44fd84c); only the `meta.generated` timestamp in the sidecar changes.

## Input files that are not in the original handoff archive

Four files the chain needs were missing from the archive. Three are now committed, one rebuilds:

1. `frame_fx_z19.jpg` (satellite sheet under the whole frame) - never shipped. Replaced by
   `frame_sheet_z18.jpg`, an Esri z18 mosaic of the frame bbox (3886x3912, 0.515 m/px).
   `water_cells.py` and `build_fx3d.py` autodetect whichever sheet is present. The z18 sheet's
   colours do not match the thresholds in `water_cells.py` (they find 0 cells), so both scripts
   keep the committed `water_cells.json` (2,408 cells) when a run finds fewer than 200.
   Building heights are reused from the committed `h_fx.npy`; set `REHEIGHT=1` to re-measure.
2. `tile_small.jpg` (ground texture) - re-fetched as a z17 mosaic, 1000x1000, committed.
3. `canal_centerline.json` - regenerated from the committed `canal_osm.json`.
4. `tris_fx.pkl` (81 MB build output) - gitignored by design; `build_fx3d.py` writes it in 6 s.

Verified by cloning into an empty directory and running `sh run_all.sh` from committed files
only: the frame it renders is pixel-identical (mean abs diff 0.0) to the delivered frame, and
the export it writes is byte-identical to the delivered .glb.

## Web-light export for the browser build (2026-12-11)

`export_web.py` writes `sarabium_web/sarabium_web.glb` plus `sarabium_web/sarabium_web.json`,
the low-fidelity file the three.js build loads. It is a separate artefact: the big export
(`sarabium_export/`) is untouched.

- Geometry: the plain build (`build_fx3d.py` without the detail pass), saved as
  `tris_fx_base.pkl` and rebuilt automatically if missing. 224,570 triangles.
- Texture: one 2048x2048 JPEG page built by `atlas.py` - 16 procedural facade tiles on the
  left half, 32 of the Arabic sign artworks on the right half. One material, one texture.
- UVs on the buildings: U runs along the wall at a 4 m period, V climbs at 3 m per floor, so
  the shopfront band of the tile lands at street level. Roofs take a flat patch of the page.
  Each building picks the facade tile nearest its palette colour. Signs map to their own tiles.
- Layers stay separate nodes with the same names: water, ground, kerb_and_shoulder,
  road_surface, railway, crossing_furniture, buildings, signs. The terrain layers keep flat
  colours (one material per colour) so draw calls stay low.
- Size: 10.15 MB with the atlas embedded.

### Verification tooling, and its limit

`preview_web.py` decodes the GLB and draws it with a painter's algorithm. It is NOT a reliable
look at the file: the ground layer has a handful of very large triangles, one of which covers
the whole frame, so the preview shows slivers instead of buildings. Use it for structural
checks (accessors, index ranges, per-layer counts) and not for judging the look. The geometry
itself has been checked against the source pickle: per-layer triangle counts equal, bounding
boxes identical, centroid sums agreeing to 0.002 m per triangle.

A trustworthy frame of the atlas mapping still has to be produced. The cheapest route is the
Python renderer: `render_fx2.py` already has a texture path for sign quads; extend it to take
per-triangle UVs so the base geometry renders with the atlas the same way the GLB maps it.
