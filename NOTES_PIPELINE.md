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
