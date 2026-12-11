# Layout rebuild: what was measured, and what the next pass has to do

Written 2026-12-11 after the facade/tile pass, on Ahmed's feedback that the gaps between
buildings are too narrow and do not match the satellite.

## What the satellite says

Source: `frame_sheet_z18.jpg`, Esri World Imagery z18, 0.515 m/px, committed in the repo.
Esri has **no z19 imagery at this location** (tiles return "Map data not yet available"),
so 0.515 m/px is the finest available here.

At the crossing, the real fabric is denser than our model: buildings are smaller and more
numerous, with gaps of 1-3 m common, plus occasional open plots of 15-30 m. Our model has
bigger, fewer buildings with wider gaps. The complaint "gaps too narrow" reads the other
way round from the imagery; the main gave the side-by-side to Ahmed and the direction is
**go by the satellite**: smaller, more numerous, real 1-3 m gaps.

## What OSM can say: nothing here

- The bundled `osm_2km.osm` contains 2 building footprints in the whole 2 km square.
- A live query to the OSM map API for the block (bbox 32.3180,30.4730 to 32.3235,30.4795,
  271 KB) contains zero building footprints.
- The street through the crossing is طريق سرابيوم, tagged `secondary`, no `width`, no `lanes`.

So gaps, setbacks and street width cannot be sourced from OSM at this location. The
satellite is the only real source.

## Numbers for the current model (the "before")

Measured with the street line through the crossing (the way `detail_cross.py` picks:
nearest secondary/tertiary/primary/trunk), buildings within 70 m of it:

- 186 buildings within 70 m of that street
- median gap between neighbouring buildings along the frontage: **5.5 m**
  (10th-90th percentile 1.4-21 m)
- median distance from the road centreline to the nearest facade: **27.4 m**
- median footprint area: **61 m2**
- total footprints in `polys_x_m.json`: **1,873**

## Why the extractor cannot simply be re-run

`extract_roofs.py` masks out every polygon already in `polys_x_m.json` before it looks for
roofs, so it only ever **adds** what the committed set missed. Run against the z18 sheet it
returns 369 candidates against the 278 already in `roofs_auto.json`, i.e. +91 buildings.

Forcing a from-scratch run (empty `polys`) returns **0 polygons**: the segmentation takes
its colour reference from the committed set, so with no base there is nothing to compare
against. A from-scratch pass needs that reference bootstrapped.

The z19 sheet the committed set was built on (`frame_fx_z19.jpg`, 0.257 m/px) is not in the
handoff tarball and not on the box. Checked.

## Plan for the rebuild pass

1. Bootstrap the roof colour reference from the committed set (mean/quantiles of roof pixels
   inside `polys_x_m.json`), then run the extractor from scratch on the z18 sheet.
2. Split merged blobs (the script already has a split step for big blobs) and drop anything
   that overlaps a road, the rail line or water.
3. Rebuild heights for the new set. `h_fx.npy` only covers the committed 1,873; new polygons
   need a height rule (median of nearby committed buildings, clamped).
4. Re-run the chain: `build_fx3d.py` (both `CROSS_EXCL=420` and `CROSS_EXCL=0`), `detail_cross.py`,
   `atlas.py`, `build_web_tris.py`, `export_web.py`, `render_fx2.py v7_cross`.
5. Measure the same three numbers again and report count / median gap / setback before and
   after, next to the satellite figures.
6. Same-camera before and after frames.

## Road wear (do in the same pass)

The asphalt wear is barely visible because the road surface is built from ribbons whose
triangles are 30-100 m long, so per-face variation is smeared. Cutting the ribbons into
2-4 m pieces would make the wear read, at a real triangle cost: the road layer is 75,216
triangles today. **The .glb has to open on a phone; that constraint outranks road wear.**
Report the triangle count before and after, and keep the whole file well inside 20 MB.

## Current state of the chain

- `sarabium_web.glb`: 16.24 MB, one atlas page, one image, one texture.
- Buildings: walls cut to the 4 m x 3 m tile grid (`wall_split.py`), roofs in plain concrete
  as a second primitive on the buildings node.
- Signs: 61 distinct trade names across 699 boards (was 14), Arabic verified right to left.
- Road: asphalt 0.295 with wear jitter 0.085, wheel tracks 0.205, lane paint 0.80.

## Measured before numbers (run 2026-12-11 02:04)

Method: `polys_x_m.json` footprints, nearest-neighbour distance between distinct polygons
(shapely STRtree), and roof area clipped to the 206 m square centred on the crossing.

- footprints sheet-wide: **1,873**; within 70 m of the crossing street: **186**
- median nearest-neighbour gap: **1.3 m** (10th-90th percentile 0.0-5.7 m);
  **75%** of buildings are within 3 m of a neighbour
- median footprint: **61 m2** near the street, **82 m2** sheet-wide
- median setback from the road centreline to the nearest facade: **27.4 m**
- roofs inside the 206 m square at the crossing: **86 polygons, 9,127 m2 = 22% coverage**

What this changes: the gap complaint does not hold up as a footprint-spacing problem. The
committed set already sits in the satellite's 1-3 m band. Buffering footprints to tighten
gaps further (+0.75 m, +1.5 m) only pushes neighbours into each other and does not change
the read. The real difference against the satellite is **coverage and count inside the
built areas** - 22% roof coverage where the imagery shows a far denser fabric.

So the rebuild target is: find the roofs the extractor misses inside the built areas, keep
the gaps as they are, and raise coverage. Verify with coverage % before and after as well as
count.

## Satellite coverage in the same square (measured 02:06)

Same 206 m square, z18 sheet at 0.515 m/px (400x403 px), segmented into roof / road / field /
bare ground by colour and brightness, with the road corridor drawn from the OSM ways at real
widths:

- strict mask: **24%** roof
- loose mask, road excluded: **29%** of the square, 44% of non-road land
- ours: **22%**

So the coverage gap is small (22% against roughly a quarter). The difference that reads as a
block-out is **granularity**: the imagery's built area is many small structures (sheds,
boundary walls, lean-tos, extensions, yards) packed together, where we draw one clean prism
per plot with a smooth roof.

Revised rebuild target: add the small secondary structures the extractor rejects, split the
few merged footprints (6% are over 300 m2), keep the gaps, and report count, coverage, gap,
setback, triangle count and file size before and after.

Triangle budget: 358,610 triangles and 16.24 MB now. About a thousand small structures at
~100 triangles each is +100k triangles and roughly +3 MB, landing near 19 MB. That is the
last headroom for a phone, so savings have to come from the terrain or hidden walls in the
same pass.

## Constraints agreed with main (2026-12-11 02:07)

- **Size ceiling 19 MB, aim for 18.** Do the terrain and hidden-wall savings in the same pass,
  not as a follow-up.
- **Spend triangles on what is visible from the street at driving height**, not on roofs
  nobody sees from the road. A shed at the back of a plot is worth less than a wall or a
  lean-to facing the street.
- **Verify from the road at about 1.5 m before calling the pass done.** If the added
  structures only show up in the plan view, they are not worth the triangles and the budget
  should go elsewhere. Say so plainly rather than shipping the count.
- Report count, coverage, gap, setback, triangles and file size before and after.
