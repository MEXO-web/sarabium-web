# Pipeline traps and how to build the web glb

## The export reads the plain base, not the detailed model

`build_web_tris.py` reads `tris_fx_base.pkl`. That file is the **plain frame model** written by
`build_fx3d.py` when it is run with `FX_OUT=tris_fx_base.pkl`. The detailed cross-zone buildings
(balconies, shutters, shopfronts, roofline clutter) are built by `detail_cross.py`, which appends
them to `tris_fx.pkl`. The exporter opens `tris_fx.pkl` only to take the sign boards (`TEX`).

Measured at commit f365aa8:

| pickle | layer 2 (walls) | layer 7 (detail) |
|---|---|---|
| tris_fx_base.pkl (exported) | 119,194 | 48,090 |
| tris_fx.pkl (base + detail)  | 155,378 | 793,634 |

So the glb has never contained the detailed buildings. Any facade work done in `build_blk.py`
is invisible in the shipped build until the exporter is changed.

Switching `build_web_tris.py` to read `tris_fx.pkl` does not work yet: the process runs about
60 s and is killed mid-`pickle.dump`, leaving a truncated `tris_web.pkl` (EOFError on load).
That is a memory ceiling. The fix is a chunked export: build and dump one zone (or one layer)
at a time and let `export_web.py` add each as its own mesh.

## Correct build order

    CROSS_EXCL=0 FX_OUT=tris_fx_base.pkl python3 build_fx3d.py   # plain model for the exporter
    CROSS_EXCL=0 python3 build_fx3d.py                            # same, into tris_fx.pkl
    python3 detail_cross.py                                       # appends detail into tris_fx.pkl
    python3 atlas.py                                              # packs signs from tris_fx.pkl
    python3 build_web_tris.py                                     # reads tris_fx_base.pkl
    python3 export_web.py

If a change is made in `build_fx3d.py` and only the default run is done, the exporter keeps the
old geometry silently. Always regenerate `tris_fx_base.pkl` after touching `build_fx3d.py`.

## Judging frames

`render_fx2.py` is a painter's-algorithm renderer. It paints big roof triangles over the walls in
front of them and invents floating slabs, pale lines and roof planes that do not exist in the glb.
Use `zbuf.py` instead: a real depth buffer, textured facades sampled from the atlas.

    EYE=959.2,967.6,1.7 TGT=992.0,990.4,1.7 RW=1280 RH=720 FOV=66 python3 zbuf.py

It reads `tris_web.pkl` and writes `zb.jpg`. Do not judge geometry from `render_fx2.py` output.

## Measured ceiling

The box has 2.0 GB of RAM, about 1.7 GB available. The full build (base + detail) needs more and
is killed mid-dump, which is why tris_web.pkl comes back truncated.

## Size projection, before any chunking work

The shipped glb is 14.77 MB for 340,674 triangles, about 43 bytes per triangle. Adding the
unexported detail (745,544 triangles) puts the build at roughly 1.09 million triangles and about
47 MB, against a 19 MB ceiling. Chunking solves the memory problem, not the size problem.

So the detail cannot ship as it stands. The choice to put to Ahmed:

- detail only inside 85 m of the reference street (the lod 2 band), medium detail to 210 m,
  nothing beyond; or
- keep the whole 420 m radius but decimate the detail triangles hard; or
- raise the ceiling and accept a longer download.

Do not pick one silently.

## Chunked export, the shape to build

1. build_web_detail.py: read tris_fx.pkl, take only the triangles beyond the base (the tail of
   each layer after the base count), group them by a 150 m grid cell, and for each cell run the
   wall_split/texture pass in its own process, dumping tris_web_z<NN>.pkl. One process per cell
   keeps each under the memory ceiling.
2. export_web.py: load tris_web.pkl as now, then each zone pickle, and add one mesh per zone.
3. A failed cell costs one cell, not the run.

## Props on the ground (added 2026-12-11)

Every prop that sits on the road gets tested against the carriageway, the same way the
buildings do, but with one allowance: a vehicle may park on the asphalt, it may not touch
the driving lane.

- `kerb_spots.py` scans the main road and prints (s,t) kerbside parking spots that are clear
  of the lane, so parked cars are placed from a tested list, not by eye.
- `prop_road_check.py` re-tests the rings in `props_fx.json`: `lane` = each OSM way buffered
  to (half width - 2.5 m parking strip, floor 1.6 m); `asphalt` = full half width. Rule:
  0 props on `lane`; vehicles on `asphalt` is correct, anything else on `asphalt` is a defect.
- `verify_intersect.py` re-runs the building-footprint intersection on the exported set.
- `build_fx3d.py` writes `props_fx.json` (ring + height + kind per prop); `export_web.py`
  appends those rings to the collider list after the 2,112 building colliders, so prop
  colliders are entries N.. on, ids `p%04d` in the footprints file, `kind: prop_vehicle`.
- `car_centres.json` is regenerated from `props_fx.json`; only `render_fx2.py` reads it.

## Layer 7 is atlas-textured facades only (2026-12-11)

Layer 7 is the layer `build_web_tris.py` cuts into 4 m x 3 m atlas tiles. Anything put in
layer 7 is drawn with a facade tile, not with its own colour. Street props therefore live in
layer 6 (`street_props`), which the exporter writes as a vertex-coloured node: road markings,
parked vehicles, barrier posts, poles, palms, low walls, gate, kiosk, tuk-tuk, people.
Until this was fixed every one of them rendered as a small brick building with a shutter
strip for wheels.
