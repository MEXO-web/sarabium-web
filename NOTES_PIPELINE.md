# Pipeline traps in this repo

## The purest one: a frame composed wrong, then a cause invented for it

The signal mast was reported as "not visible in the frame" and immediately explained as
"occluded by a tree I placed". The mast was clear the whole time. It was simply not where I
looked, and the occlusion was a story invented to fit a frame I had composed badly.

Then a rule was added to keep trees 6 m off the masts, a rebuild was done, and the new frame
came out BYTE-IDENTICAL to the old one. That identity is what proved the rule had removed
nothing, and therefore that the occlusion had never existed.

Nothing was measured wrong. A frame was composed wrong and a cause was invented to explain
it. The tell is a claim that a change produced a result that was not separately measured.
Before saying "X is still not visible", say where you looked and what you expected to see
there, and check the two agree. Before saying "Y fixed it", diff the before and after.


Two failures cost most of a session on Dec 11 2026. Both have the same shape: a change
appears to do nothing because something downstream overwrote it or never read it. Neither
raised an error. Both produced pixel-identical frames that looked like proof the change was
wrong when the change had never been applied.

## 1. The road geometry is read from a cache that only one flag writes

`build_web_tris.py` line 14 loads `tris_fx_base.pkl`. That file is written only when
`build_fx3d.py` runs with `FX_OUT=tris_fx_base.pkl`. A plain `python3 build_fx3d.py` writes
`tris_fx.pkl` and leaves `tris_fx_base.pkl` untouched, so the renderer and the exporter
keep using whatever road, kerb and shoulder geometry was in the base from an earlier run.

Symptom: you change a road width, rebuild, re-render, and the frame is byte-identical.
Three separate experiments (asphalt tone, a width constant, a corridor clamp) were judged
wrong because of this.

The order that actually works, and it matters:

    FX_OUT=tris_fx_base.pkl CROSS_EXCL=0 python3 build_fx3d.py
    CROSS_EXCL=0 python3 build_fx3d.py
    python3 detail_cross.py
    python3 atlas.py
    python3 filter_detail.py
    python3 build_web_tris.py
    python3 export_web.py

Skipping the first line does not fail. It silently ships the previous road geometry, and
skipping `detail_cross.py` silently drops the detailed crossing buildings (layer 7 fell from
135,456 triangles to 76,654, and the total facade triangles from 217,138 to 154,796).

## 2. A later override silently undid the clamp

`build_fx3d.py` has two width overrides that touch the same `w`:

- the corridor clamp (`CORRIDOR=9`), which narrows every way inside the block street
  corridor, and
- the main-street override near the spawn point, which sets `w` to `WMAIN`.

The main-street override ran second and reset the clamped width, so the clamp was applied
and then thrown away in the same pass. The guard is now `and _cor<=0.0` on the main-street
override: when a corridor clamp is in force it wins.

When adding a width, tone or offset override to a way, check whether another override
already assigns the same variable later in the same block. Grep for the variable name in
the enclosing 40 lines before believing a change took effect.

## The general rule behind all three

Every cost you measure must be measured on the geometry that actually ships, not on the
input you started from. 229,182 triangles was a true number about the wrong object: the raw
OSM ways run for kilometres outside the 2 km frame, and the prism was densified before it was
clipped, so the count described track that is not in the map. "Clip before you densify" is
only the specific form of it. The same shape covers a stale pickle, a cache written by one
flag, and an override that runs after the change it overwrites: in each case the number, the
frame or the hash was true about something other than the thing being shipped.

So before believing any measurement, name the object it was taken on and check that object is
the one in the export. Triangle counts per layer, pickle hashes and a rendered frame are
three different objects; agreement between two of them proves nothing about the third.

## How to tell a change was applied

Do not trust the frame alone. Compare the triangle counts per layer and, when the change is
geometric, compare the pickle:

    md5sum trisA.pkl trisB.pkl
    python3 -c "import pickle;A=pickle.load(open('trisA.pkl','rb'));B=pickle.load(open('trisB.pkl','rb'));print([ (k, A[k]==B[k]) for k in A])"

An identical frame plus differing pickles means the render read a stale file. An identical
frame plus identical pickles means the build never saw the change.

# Dec 11 2026 - handoff after the facades, lighting and clutter pass

Written by the agent that spent the day on this map. Read this before touching anything.

## 1. Rebuild from source, in this order, from /downloads/sarabium/

    FX_OUT=tris_fx_base.pkl CROSS_EXCL=0 python3 build_fx3d.py   # -> tris_fx_base.pkl (road/kerb/shoulder base)
    CROSS_EXCL=0 python3 build_fx3d.py                           # -> tris_fx.pkl
    python3 detail_cross.py                                      # detailed facades merged into tris_fx.pkl
    python3 atlas.py                                             # -> atlas/ (sign + facade atlas)
    python3 filter_detail.py
    python3 build_web_tris.py                                    # -> tris_web.pkl
    python3 export_web.py                                        # -> /downloads/sarabium_web/sarabium_web.glb

About 100 s for the chain. The first line is load-bearing: `build_web_tris.py` reads
`tris_fx_base.pkl` and only the `FX_OUT=` flag writes it. Skip it and you silently ship the
previous run's road geometry. Skipping `detail_cross.py` drops the detailed crossing
buildings (layer 7 falls from 135,456 to 76,654 triangles).

Inputs, all in /downloads/sarabium/: frame_fx.json, polys_x_m.json, h_fx.npy, h_src.json,
water_cells.json, canal_osm.json, ground_cols.json, roofs_auto.json, buildings_fx.json,
atlas/sarabium_atlas.json and its jpg, frame_fx_z19.jpg (water cells only).

Intermediates: tris_fx_base.pkl (43 MB), tris_fx.pkl (93 MB), tris_web.pkl (71 MB). None of
them are committed. The tree will show them modified after any rebuild, which is normal.

Outputs in /downloads/sarabium_web/: sarabium_web.glb, sarabium_web.json (bounds, spawn,
sidecar), sarabium_web_colliders.json, sarabium_web_footprints.json, parked_vehicles.json.

The build that ships as of this handoff: sarabium_web_shoulder.glb, 19,581,108 bytes,
506,996 triangles, sha256 055016f4edbeb1a636b9c70b62a6fc835445249f0c6bc610d4f54ef4e040be2a.
Largest map ever proven to load is 19,866,764 bytes. Treat 19.9 MB as the ceiling.

## 2. Renderer settings, and where they live

All in `zbuf.py`, as module constants and env overrides:

- Fog: FOG_NEAR=130, FOG_FAR=380, colour #c2c9d2, and the clear colour is the same #c2c9d2.
  Camera far plane 400.
- Sun: direction (0.524, -0.748, 0.407) in this frame, which is azimuth 145 deg clockwise
  from north at 24 deg elevation. Colour #fff0dc, intensity 5.4. Shadow map 2048,
  half-width 42 m.
- Hemisphere: sky #bcd4ee, ground #666666, intensity 0.10. environmentIntensity 0.12.
- Tone mapping: ACESFilmic, exposure 1.0, implemented as `aces()` in zbuf.py.
- Sky: a gradient by view-ray elevation from #c2c9d2 at the horizon to (0.545,0.678,0.784)
  at the zenith. It used to be a white glow pinned to the middle of the screen, which put a
  pale blob in every frame regardless of where the camera pointed.

These were calibrated against the live engine build on 11 Dec 2026. Do not rediscover them.
A frame produced without them is not comparable to an engine frame and must not be used to
judge the map's colour.

Render invocation:

    EYE=x,y,z TGT=x,y,z FOV=66 RW=1280 RH=720 python3 zbuf.py     # -> zb.jpg
    ... TOPDOWN=1 ...                                             # straight down, north up

Known cameras: spawn EYE=959.2,967.6,1.70 TGT=992.0,990.4,1.70. Junction EYE=1055.5,1035.7,1.50
TGT=1078.0,1052.0,1.30. Crossing EYE=1000,1000,1.70 TGT=1003.6,1013.3,1.90.

## 3. Instruments

- `survey_stack.py` - the one that matters. 0.5 m grid over the map, reports overlap by how
  far a surface sits INTO the lower one rather than a bare total, and refuses to print a
  total without that split. It is what retired the 23,100 m2 pavement figure as a grid
  artefact. Invocation: `python3 survey_stack.py`.
- `zbuf.py PROBE="x,y;x,y"` - pixel probe. Renders normally, then for each pixel reports the
  winning triangle's layer, its vertex colour, the distance, the world point and the
  triangle's z range. This is the reliable way to answer "what surface is at this pixel".
  It uses the renderer's own id buffer, so it agrees with the frame by construction.
- `probe_px.py` - earlier standalone ray-cast version of the same idea. Its `asphalt_under`
  helper is WRONG (point-in-triangle test inverted). Use the PROBE path in zbuf.py instead.
- `over_test.py` - area test that would put square metres on overlap in a local box. IT IS
  BROKEN: it does not exclude degenerate triangles (two identical vertices), and this mesh
  contains many, so they test as covering every point and the whole box reports as pavement.
  Fix that first if you need the number.
- Triangle count by colour, to prove a recolour landed and the old value is gone:

      python3 - <<'PY'
      import pickle, numpy as np
      T=pickle.load(open('tris_web.pkl','rb')); n=0
      for k,v in T.items():
          if k=='TXT': continue
          for e in v:
              c=np.array(e[3],float) if not isinstance(e[3],str) else None
              if c is not None and c.size>=3 and np.all(np.abs(c-np.array((0.439,0.399,0.332)))<0.004): n+=1
      print(n)
      PY

- Distance from a point to a carriageway edge, in build_fx3d.py as `_road_edge_dist`. Use
  it, not `_clear()`. `_clear()` and `_ROADBUF` test against every way buffered by 9 m,
  which rejects anything within 9 m of a road - that rejected all 120 lamps on the first
  run and made a prop-placement rule that looked reasonable and placed nothing.
- Layer map: 0 ground, 1 pavement/shoulder/kerb, 2 asphalt, 3 buildings, 4 crossing
  furniture, 5 water, 6 street props and clutter (vertex colour), 7 atlas facades,
  9 backstop ground ring.

## 4. Open items, with the numbers so they are not rediscovered

- 646 m2 of pavement more than 1 m into a road. The only overlap figure that survives
  measurement.
- 290 m2 of ballast crown over road, and 670 m2 of pavement under the crown.
- Junction overlap test for the dirt shoulder (0.025 m) and the footway joint band
  (0.029 m) against other ways' tarmac. Both sit below the asphalt top at 0.050 m, so they
  cannot make a step or lie over the carriageway; the test is still worth running because
  expect is not measured.
- Paint run parity across segment joins. The kerb paint alternates red and white in ~6 m
  runs per way with a per-way phase, so runs break at joins.
- Boom side-on frame. Never shot.
- The area test in `over_test.py`, needing degenerate triangles excluded.

## 5. The four ways the preview renderer lied, and how each was caught

1. Silent triangle drop. Any triangle over 400,000 screen pixels was skipped with no output.
   A whole footway was one long quad per OSM segment, so the pavement vanished from frames
   while the kerb paint stayed, and three judgements were made off frames that had lost the
   pavement. Caught by noticing the pavement was missing from a frame that should have shown
   it. It now splits the longest edge and draws both halves, and prints a count.
2. Perspective-incorrect depth. z was interpolated linearly in screen space, which is wrong
   for large triangles: a 60 m footway quad lost the depth test to the road under it. Now it
   interpolates 1/z. Caught by a pavement disappearing while present in the file.
3. Fog at 900 m, one value per triangle. The engine closes at 130/380 per pixel, so the far
   ground never faded and the plain ended at a hard line against the sky. That hard line was
   the renderer, not the map. Caught by comparing against an engine frame.
4. A white glow pinned to the middle of the frame. Every frame had a pale blob regardless of
   camera direction, and it was read as haze for hours. Caught when the engine's own numbers
   made it impossible. Now the sky is a function of the ray's elevation.

Two placement failures with the same shape, both found only by looking at a frame and
counting: a lamp pass that placed 0 of 120 because of the 9 m road buffer, and a clutter pass
that built 503 objects 8.5 m behind the buildings where no player would ever see one. Both
would have shipped as a silent nothing.

## 6. Rules that came out of this pass

- Measure the file that ships. A triangle count, a colour or a hash taken from a pickle, a
  source constant or a stale cache is a true number about the wrong object.
- Any coordinate or offset not derived from the thing it relates to will eventually be
  wrong, and the ones that hurt are the ones nobody measures because they look fine.
- Geometry cannot substitute for detail that lives in a texture. Flat vertex colour where
  artwork belongs reads as a missing asset.
- A frame without its settings is a frame nobody can judge. Every frame handed over carries
  fog, sun, tone mapping, exposure, fov and resolution in the same message.
- When describing a frame, quote a count from the image. A description that disagrees with
  the picture is worse than no description.

# Dec 12 2026 - wires, ground grain, the footway on top of the block, and the 3 km numbers

Written by the agent that took over after the facades pass. Same rule as above: read this
before touching anything, and measure the file that ships.

## The tree was proven before anything was changed

`9634ff7` is the baseline. From that tree, the documented rebuild order reproduces
055016f4 byte for byte: 19,581,108 bytes, 506,996 triangles, sha256 055016f4. That includes
the colours, because tile_small.jpg sets every roof and wall outside the detail zone. If a
rebuild from this tree does not produce that hash, the tree is not the tree.

Two inputs were missing from the first archive and both are now committed: osm_2km.osm (the
2 km extract, 873,208 bytes) and tile_small.jpg (1000x1000 north-up imagery of the frame,
518,665 bytes, used only to tint buildings outside the 85 m detail zone). overpass-api.de has
permanently banned this IP; api.openstreetmap.org/api/0.6/map?bbox=... works and returned the
2 km extract and the 3 km extract in about a second each.

## What is actually in the shipping map, measured, not remembered

- Detail is an 85 m bubble. filter_detail.py keeps only detail within CORE_R = 85 m of
  (961.7, -973.1) and drops the rest: "detail kept within 85 m: 58,802, dropped: 642,630".
  Measured density: 3.777 tris/m2 inside 85 m, 0.435 at 85-200, 0.181 at 200-420, 0.104 at
  420-800, 0.029 beyond. The spawn is 5.9 m from the centre of the bubble, so the player sees
  85 m of detail and 295 m of flat fronts before the fog closes.
- The massing pass is atlas-textured already. export_web.py splits every wall into 4 m x 3 m
  cells (wall_split.split_wall_panel), picks one of 16 facade tiles by nearest mean colour to
  the satellite pixel, gives the ground storey a shopfront tile. It is not flat colour; what
  stops at 85 m is geometry only (sills, awnings, recesses, shutters).
- The level crossing is not flush. Measured on 055016f4: rails (railway primitive 2) are
  2,082 triangles at exactly y = 0.300 for the whole track, the asphalt at the crossing is
  0.050-0.100 median 0.060, so the lip is 240-250 mm. The flush deck exists but is only 98
  triangles at y = 0.050 (railway primitive 3), a strip along the track x 992-1372,
  z -1008..-445, which does not include the road crossing.
- The map's kerb and footway sit at z = 0.145 and block.glb's street_road sits at y = 0.05.
  The map's footway is therefore 9.5 cm ABOVE the block's road, and export_web.py deliberately
  does not cut layer 1 inside the block rectangle ("a strip poking under the block is
  invisible"). That assumption is false at these heights: the strip pokes through. The
  offending triangle is kerb_and_shoulder index 47650, vertices (261.2,1017.7,0.145),
  (358.8,1069.2,0.145), (262.3,1015.8,0.145), one 97 m triangle, colour (0.708,0.693,0.653).
  Fix, not yet applied: cut layer 1 inside the block rectangle, or clip it, rather than
  raising the block's road (raising it puts a step at the block edge).

## Overhead wires

106 lamps are placed; 46 spans between consecutive same-side lamps carry 138 conductors
(three per span, 7.02/6.89/6.76 m, sag 0.011 x span capped 1.1 m, six segments each, a
vertical ribbon 0.11 m deep). +1,656 triangles, +48,592 bytes. A 0.06 m ribbon rendered as a
dashed line past 150 m because it is sub-pixel there; 0.11 m holds. Every span starts and ends
on a pole that already passed the placement test, so nothing ends in mid-air.

## Ground grain, and why it is in the shader and not in the atlas

The map's asphalt and footway are flat vertex colour with no texture, which is most of why
the far map reads as sand. The fix that costs nothing: world-space value noise applied per
pixel, keyed to the fragment's world position instead of UVs. Three octaves (1.60 m patching,
0.25 m and 0.055 m aggregate), the two finest fading out by 45 m because a 5 cm aggregate is
sub-pixel past about 40 m and crawls when unfaded. No texture, no UVs, no triangles, applies
to all 43 km at once.
Measured on the spawn camera: high-frequency energy (image minus a 2 px blur) on plain asphalt
0.0000 -> 0.0042, mean 0.316 -> 0.321. In zbuf.py it is `GRAIN=0` to turn off. The GLSL for
the engine is the same three octaves in an onBeforeCompile on the map materials; it needs a
`vWPos` varying because MeshStandardMaterial does not carry world position.
UVs were the alternative and they do not fit: TEXCOORD_0 on the kerb layer alone is 104,607
vertices x 8 bytes = 837 KB against 237 KB of headroom.

## Pavement albedo

Footway was (0.700,0.685,0.645), kerb face (0.560,0.545,0.510), kerb paint white
(0.86,0.84,0.78). The paint times the engine's ambient plus sun is about 1.4, so it clipped to
white and the pavement read as an untextured blown plane. Now 0.550 / 0.440 / 0.660, red
0.52. Triangle count unchanged (508,652); the build is 19,629,704 bytes, sha256 229deda8.
Caveat: zbuf.py never clipped at 0.86 either (peak 0.773 in that frame), so the preview cannot
prove the engine's blowout. The proof has to be an engine frame.

## The numbers for a 3 x 3 km map, and why authored geometry cannot do it

The block is authored at 131,788 triangles over 140.32 m of street: 939.2 tris/m. The map's
procedural road is 122,587 + 62,462 triangles over 43.4 km: 4.3 tris/m. That is a factor of 218.

3 x 3 km centred on the block (405.60, 1089.50): osm_3km.osm, 975,862 bytes, 4,195 nodes,
582 ways, fetched in 1.3 s from the OSM API. 73,822 m of street in 474 parts, 6 named; 21.2 km
of it (29%) outside the existing 2 km frame. At 939.2 tris/m that is 69.3 M triangles and
2,676 MB. A 20 MB budget covers 552 m of authored street, 0.75% of the box.

The way out is instancing, not authoring. 147,644 m of frontage on both sides at a 4 m panel:
36,911 instances. Unique kit 48 pieces x 600 tris = 28,800 tris (1.1 MB) plus instance data
36,911 x 64 B (2.4 MB): 3.5 MB for every building in the box, against 2,676 MB unshared. What
the GPU draws is set by the fog, not the total: about 1% of the panels are inside 380 m.

## The module, measured against the real footprints

1,834 footprints, 8,518 edges over 2 m, 73,980 m of frontage. Edge lengths: median 7.48 m, p10
3.45, p90 14.79. Against a fixed module:
  4.0 m: only 16% of frontages land within 0.30 m of a whole number of modules, mean leftover
         0.96 m, 98% need a filler, 16,636 m of filler in total.
  3.0 m: 20% land clean.  6.0 m: 9%.  1.0 m: mean leftover 0.25 m, max 0.50 m, 2,135 m total.
So author the kit on a 1 m sub-grid (3/4/5/6 m panels plus a 1 m end piece). The 1 m end piece
is also the pier between shopfronts that the owner keeps asking for: the column and the snap
joint are the same object.

## Instruments, corrected

- zbuf.py's PROBE only reports the flat vertex-colour layers. It returns "nothing" on every
  atlas-textured building pixel, because layer 7 is not in the buffer it indexes. A probe that
  silently reports sky on a building is worse than no probe. Probe block.glb geometry, or
  extend the buffer, before trusting a "nothing".
- zbuf.py now takes GRAIN=0 and a per-pixel tone-map path; both are additive and the previous
  behaviour is the default.

## Dec 12 2026 - phase 1 sample: one junction with a beachfront

Ahmed's numbers, built as parameters at the top of `work/sample.py` (env-overridable):
ROAD_MAIN 21.0 (coastal, four lanes, measured off his reference), ROAD_CROSS 14.0,
PAVE_MAIN 4.0 (beach side), PAVE_SHOP 3.0, PAVE_CROSS 3.0, kerb 0.15, FLOOR 4.0 x
STOREYS_FRONT 4 = 16.0, FLOOR_BACK 3.5 x STOREYS_BACK 8 = 28.0, DOOR_H 2.2, DOOR_W 1.0,
BOARDWALK 5.0, SAND_RUN 45.0 falling 2.15 to the waterline (2.74 deg, 1:20.9), SEA_Z
-2.00 with a 45%-opacity blue plane, MAN 1.80 with four placements.

Renderer: `work/grey_render.py` (same camera/sun/fog/ACES as zbuf.py, plus a per-triangle
sun shadow map in the sun's own frame at 0.30 m and an alpha pass for the water). The
shadow map needs the flat surfaces cut into 2-3 m cells or the shadow edge sawtooths.

Frames: `s1_overview.jpg` (1600x900), `s1_eye.jpg`, `s1_beach.jpg` (1280x720).

Reference measurements, estimates not data: coastal asphalt 20-22 m (two dashed lines each
side of the double yellow = 3 marked lanes per direction, outer one kerbside parking;
3.5 m travel + 2.5 m parking = 19 m + gutters). Beach-side pavement 6-7 m (walkway 3-4 +
planted strip 2.5-3 + seat wall), shop side 3-4 m. NO median in the carriageway - the
planted strip is on the beach side of the pavement. Beachfront 4-6 storeys, towers 400-600 m
back behind a viaduct. Palms in pairs ~3 m apart, pairs 12-15 m apart. Sun 20-25 deg,
over the sea, road lit.

Open with Ahmed: the game's own light (azimuth 145, elevation 24, from look.js) puts the
boulevard in the blocks' shadow, so the sample's asphalt reads dark. The reference has the
sun over the sea. Swinging the sun to azimuth 265 / elevation 22 makes it look like the
picture but stops matching the engine.

Still true from the map work: the 3 km OSM extract has no coastline tag, no water polygons
and no building footprints (10 canal/drain ways only, 15.1 km of the Sweet Water Canal in
the box). A coast is a design decision; canal widths are invented.

## Dec 12 2026 - phase 1 second pass: massing, two inner streets, the median, beach objects

Coastal road 21.0 curb to curb, allocated 2.5 parking + 3.5 + 3.5 + 2.0 median + 3.5 + 3.5
+ 2.5 parking; the build asserts the sum. Median is a raised 2.0 m strip at kerb height,
same grey, broken across each junction mouth, no planting.
Two inner streets, both T-ing into the coast road so the walkway never breaks: 14.0 at y=+40,
13.0 at y=-40, 3.0 m pavements.
Massing: 49 shopfronts 5-9 m wide, 3/4/5 storeys at 4.0 m floor, setback 0-1.1 m, 45% with a
stepped roof mass 1.2-3.6 m; back row 3.5 m floors 4-6 storeys set back 24-30 m; four towers
9-12 storeys set back 45-62 m.
Beach objects as massing only: lifeguard towers on four stilts (deck 2.5, cabin 5.15, roof
5.35 above sand), kiosks 3.0 x 2.5 x 2.8 + 0.25 overhang, umbrellas as flat 2.4 m discs,
3.5 m apart in a row, rows 6 m apart.
Door openings: a panel at dx+0.12 is INSIDE the wall and invisible. They are now 2 cm proud
of the facade. That is why the first eye-level frame showed no door.
Sample lighting only: sun azimuth 265, elevation 22 (over the sea). The game's own light is
azimuth 145, elevation 24 and under it the blocks shadow the boulevard. Not a decision.
Open with Ahmed: (a) whether storey heights get a 0.1 m floor reveal so they can be read at
all, which crosses his no-detail rule; (b) the beach as its own phase between set dressing
and water/sky/lighting.

Frames: s2_overview.jpg, s2_eye.jpg, s2_beach.jpg.

## Phase list (agreed order)

1. Full-scale blockout: 3 x 3 km, grey masses, no materials. CLOSED (accepted 02:01).
2. Kit: road/sidewalk/kerb pieces as separate GLBs, piece reader, instancing, 200 m
   14 m street with a T junction. (KIT_PLAN.md)
3. Set dressing: shopfronts, doors as 0.15 m recesses, parasol cones, floor reveal band.
4. Beach + coast frontage: sand slope +0.35 at the kerb to 0.00 at the waterline over
   25 m, bed continuing below the waterline, boardwalk 5 m.
5. Sky, sun, shadows, lighting, palette, clear water. (reordered ahead of 2 by the owner)
6. Streamed chunks: 150,000 tris / 300 draw calls per chunk, instancing mandatory.

## Bug: unsigned shop-depth normal (found 01:5x, phase 1)

Symptom: shops were generated but the street wall read as a hollow shell - filler
masses appeared inside blocks and the shop depth came out as a magnitude with no
direction, so every shop was placed on whichever side of the frontage happened to
be positive. It looked like a placement bug and was not: the depth value was never
signed, so the generator could not tell front from back.
Cause: the depth normal was stored as a length (unsigned), and the sign was
reconstructed later from a position test that is ambiguous when a block has two
frontages.
Fix: carry the sign with the depth (signed normal) and never re-derive it downstream.
Why it will recur: any parameter that means "how far, in which direction" must keep
its direction through the whole pipeline; a magnitude plus a later guess is the bug.

## Renderer lessons (lighting pass)

- `NOWATER=1` does NOT remove water: it routes the water triangles to the generic
  path, so they are still drawn (blended at 0.45 alpha). A diagnostic flag that
  changes the path instead of removing the geometry lies about what you are looking
  at. Remove the geometry from the build, or skip the draw, before concluding.
- The rasteriser's screen-bbox guard silently drops any triangle whose projected
  bounding box exceeds the threshold. Near ground/water triangles are exactly the
  ones that exceed it, so a missing near surface is a guard hit, not missing geometry.
  Check the drawn-triangle count against the build count before diagnosing a hole.
- Tile grids must divide their range exactly. A grid that overshoots its end plane
  puts two surfaces at the same z, which reads as a sawtooth at grazing angles.

## Shader faults that cost a frame (recorded so they do not recur)

- **The water shader silently failed to compile and the sea was drawn as sand.** The breaking-crest
  line called `vn()`, a noise helper defined only inside the sand material's shader. A ShaderMaterial
  whose fragment program fails to link draws nothing at all, and the sand bed underneath it is what
  you see, so the frame looks like a beach with no sea rather than like a broken shader. Symptom:
  sand to the horizon plus a bright specular streak (the sky glow) where the water should be. Always
  read the page console for `THREE.WebGLProgram: Shader Error` before believing a frame; `shoot.mjs`
  prints it as `PAGE:`. Any helper used in two shaders must be defined in each.
- **A normal perturbation is a slope, not an amplitude.** 0.03 m of ripple height at a 0.62 m
  wavelength is a ~40 percent slope, which is a furrow: it turned forty metres of beach into a
  ploughed field. Sand ripples belong at 0.001-0.005 of slope.
- **Unfiltered high-frequency surface detail aliases into stripes at grazing angles.** At a beach
  camera's height the surface is seen at a few degrees; value noise at 5 cm and 15 cm, and ripple
  normals at 0.38 m, all alias into wide parallel bands that read as corrugation. Fade every octave
  by distance and by view angle, and drop anything the view cannot resolve.
- **`flatShading: false` renders the sand black** because the exported geometry carries no shared
  vertex normals. Give the surface an analytic normal (the authored section slope) instead.

## Two defaults for one quantity (12 Dec, from Main)

The engine's waterline default was `-625` and the generator's `COAST_X` was `-650`. The sand
shader therefore put the wet/dry line 25 m inland of the water that actually ships, and nobody
found out until a beach frame looked odd. That is the third fault of this shape tonight, with
the mass 0.02 m in front of the wall and the frame members sharing a plane: **two files each
owning a default for the same quantity**. One of them is wrong by construction, and the error
is silent because both files are self-consistent.

Rule: a quantity that two files need is owned by one file. The other reads it, or imports it,
or asserts it on load. If it must be duplicated, the duplicate carries the value and the name
of the file it copies, and the engine prints both on load so a mismatch is visible in the
console line rather than in a frame. Check the console line before believing a frame.

## Night, if it is ever built (12 Dec, from the reference study)

Three rules, taken from the measured frames in `docs/REFERENCE_NIGHT.md`. They are standing:
any night work starts from these.

1. **Night is not a darkening pass.** In shipped GTA V frames the median luminance drops from
   112 to 28-42 (3.1 to 4.5 stops in linear light) while the 2nd percentile barely moves, 13 to
   16 by day against 4 to 15 at night. A uniform dim applied to the day frame moves the floor
   and the middle together, which is the failure mode: it produces a dark daytime frame, not a
   night. The floor is held up by sky, ambient and city light, and the sun/moon term has to stay
   small while those rise.
2. **The chroma shift is the work, not the exposure.** Night sky against day sky: red 5.53 stops
   down, green 3.71, blue 1.81. The night sky ratio is 0.41 : 0.65 : 1.00 against the day's
   1.33 : 1.18 : 1.00. A grey-blue desaturate cannot reach that ratio; the red channel has to go.
3. **Emissive windows and shopfronts decide whether the town looks alive.** Of the 7 to 9 working
   days estimated for a full night, 3.5 are the night atlas or emissive mask on the buildings,
   and nothing else in the list changes the read of a frame as much. Street lamps and their
   ground pools are 1.5 days by comparison.

The moon, when it is built: about 4 degrees across at a default camera (measured 59 px of a
720 px frame, and 102 px in a zoomed one), drawn with phases, disc peak (169, 178, 204), and a
light colour near 0.3 : 0.5 : 1 at roughly 0.2 percent of noon intensity. The disc is near white
and the light it casts is blue; they are two different numbers in the shipped game.

## Naming a new layer for the shipping renderer (12 Dec, from look.js)

The renderer classifies every mesh and material by NAME, and anything unrecognised is lit by a
rule guessed from the geometry (a wall gets wall grain and a ground band). So a layer's name is
not cosmetic: it decides the material recipe. The two rules, quoted from `/tmp/sarabium-web/src/look.js`:

    const MAP_LAYER = /^(ground|road_surface|kerb|railway|water|buildings|signs|crossing|street_props|prop)/;
    const FLAT_MAT  = /(ground|road|kerb|railway|water|pavement|sidewalk|asphalt|paint|backstop)/;

- The prop rule is anchored at the start (`PROP_NODE = /^(street_props|prop)/`), so the prefix has
  to BE the prefix, not contain it.
- A layer called `beach` or `sand` matches neither regex and is lit as a wall. Sand ships as
  `ground_sand`; umbrellas, loungers and people ship as `street_props_coast`.
- `pavement`, `sidewalk`, `asphalt` and `paint` are on the flat list, so an esplanade layer named
  `pavement_esplanade` is treated as a floor, which is right.
- Custom GLSL has a hook: look.js already calls `onBeforeCompile` for wall and prop materials, so
  the coast's sett paving and sand grain can attach the same way they do in engine/viewer.html.

Anything the coast ships as a separate file must follow these names from the first export, or it
renders in the wrong recipe and the frame lies about the file.

## The working directory is not the thing that ships

Seventh form of the same defect, 12 Dec: a file that exists in the working directory and not in
the shipped bundle. viewer.html fetches ../work/frontage.json inside the same Promise.all as the
shopfront GLB, so a zip that carried full_blockout.glb but not frontage.json would have 404ed,
rejected the Promise.all, and loaded the preview with no shopfront row at all while
window.__ASSETPENDING__ stayed true. Nothing in the frame would have said so.

The family, all one defect: a material defined in another file (the water shader that failed to
compile because a helper lived only in the sand material); a default held in two places (the
waterline at -625 and -650); a span drawn at a fixed 40 m regardless of the next pole; a pickle
written only under a flag; a texture whose UVs are dropped in one exporter and not the other.
Before shipping, list every path the shipped page fetches and check each one is in the bundle.
The list is in the page, not in your head: grep the fetch and import calls out of the entry
point and its loaders.
