# Read this before anything ships

## The rule

A file is not ready to publish because the build ran and the picture looked right.
It is ready when the loader that will consume it has opened it and reported its contents.
Every export gets loaded by the real loader before it is called ready.

## Why the rule exists: the invalid GLB (12 December, 02:5x-03:1x)

`work/full_blockout.glb` was structurally invalid and nobody knew, because the renderer
never reads the GLB. It reads the same in-memory geometry the exporter writes from. The
frame was correct and the file was broken.

The defect: the exporter wrote one primitive per colour group but built the material
array from the fixed palette, so primitive material indices ran 0-483 against a
10-material array. three.js refused the file with
`Cannot read properties of undefined (reading 'extensions')`.

Fixed by generating one material per group and quantising colours to 1/40 steps so the
tone jitter does not become one draw call per colour.

The earlier figure "10 materials = 10 draw calls" was wrong for the same reason: it was
read off the palette, not off the file. The file had 484 primitives.

## Current verified numbers (measured on the file, loaded by three.js)

- `work/full_blockout.glb`: 14,477,864 B (14.48 MB), 533,096 triangles, 477,236 vertices
- 72 primitives, 72 materials, valid against the glTF 2.0 loader in three.js r160
- 73 draw calls in the engine frame (72 model + sky + open sea plane); the count rose from 31
  when the facade value range widened, because more distinct material colours mean more groups
- 72.9 percent of the 19,866,764 B proven load ceiling
- built in ~12 s by `work/fullmap.py`

## How to verify a build

    (python3 -m http.server 8123 --bind 127.0.0.1 &) ; sleep 1
    node engine/shoot.mjs "ex=-628&ey=-8&ez=1.62&tx=-700&ty=-14&tz=-0.55&fov=65" /downloads/check.png 1400 800

The page reports `LOADED prims=... sand=... water=...` and then
`READY calls=... tris=...`. If it prints `LOAD ERROR` the file is not publishable, whatever
the build printed. See `engine/README.md`.

## Open defect: no visible cast shadows at a low sun (12 December, 03:26)

With the sun at azimuth 258, elevation 13, frames shot along the frontage show lit walls and
no cast shadows on the road or the sand. Either the shadow camera does not cover the frame,
or `sun.shadow.bias -0.0006` / `normalBias 0.25` is killing grazing shadows. Not yet
diagnosed. Until it is, do not claim the light is finished.

## Other things that bit us

- The generator's `_clear()`/`_ROADBUF` buffer every road by 9 m and place nothing; use
  `_road_edge_dist`.
- The unsigned shop-depth normal: a depth carried as a magnitude loses front from back.
  See NOTES_PIPELINE.md.
- `KERB` is a height (0.15 m), not a colour. The kerb colour is `KERB_COL`.
