# Phase 2 kit: one-page plan

Written before any modelling, for review. Everything here is a decision unless marked
open.

## 1. What his spec says against what we have already built

| His spec | What we built in phase 1 | Verdict |
| --- | --- | --- |
| Road widths 12-14 m | inner streets 13.0 and 14.0 (his own numbers, 01:15), coastal road 21.0 curb to curb (01:17) | **12-14 is superseded.** Build 13 and 14 inner, 21 coastal. Confirmed against his own words, not re-derived. |
| Sidewalks 3-4 m at 0.15 m | 4.0 beach side, 3.0 shop side, 2.5-3.0 inner, all at 0.15 | agrees |
| Boardwalk 5 m | 5.0 | agrees |
| Sand ramp meeting the water at 0.0 m | sand falls from kerb 0.15 to sea plane at -2.0 | **conflicts.** Either the sea plane moves to 0.0 and the 2.15 m fall disappears, or the ramp ends at 0.0 and the water sits at 0.0 with the beach 0.15 m above it. His line is a decision I cannot make for him; the whole beach section and the water plane depend on it. |
| Floors 3.5-4 m | 4.0 front, 3.5 back | agrees |
| Door openings 2.2 m | 2.2 x 1.0, now a 0.15 m recess | agrees |
| Snapping to multiples of 1 or 2 m | shopfronts 5-9 m, random, not snapped | **conflicts.** The generated city cannot be rebuilt from a 1 m kit without snapping the frontage; phase 2 supersedes the random widths. |
| Curves at fixed dimensions | roads are straight ribbons between raw OSM vertices, arbitrary angle and length | **conflicts.** A fixed-dimension curve cannot tile a 37.4 m segment meeting a 12.3 degree bend. Either the network is snapped to the grid with 90 degree junctions and fixed radii, or curves become per-instance parametric. Snapping is the only option that also fixes the junction gaps. |
| No gaps, no z-fighting, no overlap | the phase 1 build avoids z-fighting with 0.1 mm z-epsilons per strip and overlapping pavement quads | **conflicts.** Those epsilons are exactly what his review check forbids. The kit must butt exactly, never overlap. |
| Clean mobile polycount | 462,420 tris, one merged mesh, no instancing | **conflicts.** Mobile needs instancing and chunking; see the budget below. |

## 2. Format and the generator

Our generator is Python and emits triangles directly, then writes one merged GLB. There is
no Blender anywhere in this pipeline and no GLB reader.

So: **one GLB per piece is the right delivery format, and the manifest is what the
generator reads.** The generator gets a piece reader (GLB to triangles) plus an instancing
pass, because it currently bakes every triangle and cannot place a piece. The preview GLB
is for review only, as specified.

**Axis conversion, stated so no piece lands on its side:** the kit is Y-up, -Z behind the
facade, as specified. Our map pipeline is Z-up. The generator applies one fixed rotation
(+90 degrees about X) when it places a piece, and nothing else. Pieces are authored once,
in the kit convention, never re-authored per pipeline.

## 3. Grid, pivots, snapping

- Grid: 1 m. Every piece length is a whole number of metres. Vertices quantised to 1 mm.
- Road pieces: X = 0 at the starting seam, runs along +X, Y = 0 at the finished asphalt,
  Z = 0 at the carriageway centreline.
- Building pieces: X = 0 at the left seam, Y = 0 at the finished floor level of that
  storey, Z = 0 at the facade, mass extends to -Z.
- Stack: asphalt 0.000, kerb top and pavement 0.150, building floor sits at 0.150.
- Seams: a piece owns X in [0, L). The neighbour starts exactly at L. A junction piece
  owns its square outright; straights butt to its edges. No piece ever overlaps another.
- Curves: fixed radius per piece (10 m and 25 m), 90 degrees only, so a curve always
  returns to the grid. No arbitrary-angle pieces.

## 4. Tolerance, in millimetres

- Design gap at a seam: 0.000 mm. Pieces share the exact seam coordinate.
- Measured tolerance after 1 mm quantisation: **<= 1.0 mm**, checked by comparing seam
  vertices pairwise.
- Z-fighting rule: **no two triangles coplanar within 0.5 mm and overlapping in plan**.
  Checked over a +/-20 mm band either side of every seam by counting near-coplanar
  overlapping pairs; the pass condition is zero.
- Overlap rule: 0.0 mm of volume overlap between pieces. Shared faces are split, never
  doubled.

## 5. Piece list and triangle budget

Roads (about 1,250 tris for the whole road kit):

| piece | grid | tris |
| --- | --- | --- |
| road_straight_14 (4 m module) | 4 x 14 | 16 |
| road_straight_13 (4 m module) | 4 x 13 | 16 |
| road_straight_21_median (4 m module) | 4 x 21 | 24 |
| road_T_14 | 14 x 14 | 60 |
| road_X_14 | 14 x 14 | 80 |
| road_curve_14_r10 (90 deg) | 16 x 16 | 200 |
| road_curve_13_r10 (90 deg) | 16 x 16 | 200 |
| kerb_corner_outer / inner | 1 x 1 | 8 / 8 |
| kerb_ramp_2m | 2 x 1 | 12 |
| pavement_corner_3 / 4 | 3 x 3, 4 x 4 | 8 |
| boardwalk_straight (5 m, 4 m module) | 4 x 5 | 8 |
| boardwalk_end | 4 x 5 | 12 |

Buildings (about 900 tris for the whole building kit):

| piece | grid | tris |
| --- | --- | --- |
| wall_1m_floor4 | 1 x 4 | 20 |
| wall_2m_floor4 | 2 x 4 | 20 |
| wall_door_2m_floor4 (2.2 m opening) | 2 x 4 | 40 |
| wall_window_2m_floor4 | 2 x 4 | 40 |
| wall_balcony_4m_floor4 | 4 x 4 | 60 |
| wall_column_1m_floor4 | 1 x 4 | 16 |
| corner_outer / corner_inner | 1 x 4 | 24 |
| floor_slab_6x6 | 6 x 6 | 12 |
| roof_flat_6x6 / roof_parapet_6x6 | 6 x 6 | 20 / 40 |
| stair_flight_3m | 3 x 3 | 40 |
| ac_box_1m | 1 x 1 | 12 |
| shopfront_2m / shopfront_3m | 2-3 x 4 | 50 |
| ground_pier_1m | 1 x 4 | 16 |

Kit total: **about 2,150 tris across 27 pieces**, plus the preview GLB.

Runtime budget per chunk, because the kit total is not what a phone renders:
- 150,000 triangles visible per streamed chunk, 300 draw calls, instancing mandatory.
- A 200 m street, 14 m wide, walls both sides at 2 m modules, 4 storeys: road 800 tris,
  walls 800 panels, about 24,000 tris uninstanced but 30 unique panels instanced.

## 6. First deliverable

A 14 m street, 200 m long, a T at the end, built only from kit pieces: 50 road modules,
one T piece, kerbs, pavements and corner pieces at the T, walls both sides. Acceptance:
seam tolerance <= 1.0 mm, zero coplanar overlapping pairs in the seam bands, and a render
that shows no gap and no flicker.
