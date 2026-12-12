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

- `work/full_blockout.glb`: 14,482,328 B (14.48 MB), 533,276 triangles
- 477,236 vertices, 72 primitives, 72 materials and 73 draw calls in the engine frame were last
  measured at 533,096 triangles; re-measure them on the next cut rather than carrying them forward
- valid against the glTF 2.0 loader in three.js r160
- 72.9 percent of the 19,866,764 B proven load ceiling (14,482,328 / 19,866,764 = 0.7290)
- the draw call count rose from 31 to 73 when the facade value range widened, because more
  distinct material colours mean more groups
- built in ~12 s by `work/fullmap.py`

## How to verify a build

    (python3 -m http.server 8123 --bind 127.0.0.1 &) ; sleep 1
    node engine/shoot.mjs "ex=-628&ey=-8&ez=1.62&tx=-700&ty=-14&tz=-0.55&fov=65" /downloads/check.png 1400 800

The page reports `LOADED prims=... sand=... water=...` and then
`READY calls=... tris=...`. If it prints `LOAD ERROR` the file is not publishable, whatever
the build printed. See `engine/README.md`.

## Shadows: a wrong call, corrected (12 December, 03:28)

I reported "no visible cast shadows at a low sun" from two frames where the buildings had the
sun behind them, so their shadows fell away from the camera. The shadows were rendering the
whole time. The city street frame shows a shadow across the road and the aerial shows dark
wedges east of the tall buildings. Lesson: before calling a renderer feature broken, point a
camera at a place where the feature must be visible.

The shadow box was still loose for a 3 km map: 520 m across at 2048 is 0.25 m per texel. It is
now 300 m across (`shadow_span`, default 150) at 0.15 m per texel, bias -0.00015, normalBias
0.04. Tighten it further if a close frame needs crisper contact shadows.

## Other things that bit us

- The generator's `_clear()`/`_ROADBUF` buffer every road by 9 m and place nothing; use
  `_road_edge_dist`.
- The unsigned shop-depth normal: a depth carried as a magnitude loses front from back.
  See NOTES_PIPELINE.md.
- `KERB` is a height (0.15 m), not a colour. The kerb colour is `KERB_COL`.

## The light is measured, not chosen (12 December, 03:20)

Sampled off the owner's reference image (`/downloads/image-353c7953.jpg`, 1344x756):

- brightest 2 percent: (240,217,178) - the sun is warm, not white
- darkest 5 percent: (37,32,23) - shadows are warm-dark, not neutral
- top of sky: (72,107,125) - a desaturated blue-grey, not a clean blue
- horizon band: (170,155,131) to (222,199,164) - warm haze

Engine values that match it: sun azimuth 258, elevation 13, sun colour `0xffe6c0`,
hemisphere sky `0xc2cfda` over ground `0x7d6c52`, sky zenith (0.34,0.50,0.66), sky horizon
(0.88,0.82,0.71), fog and water haze (0.82,0.77,0.68).

Consequence for cameras: a camera looking into a 13 degree sun blows out. Shoot with the sun
behind-right. The hero looking west does not work; the hero looking south along the frontage
does.

## Cameras land inside buildings

A position picked from coordinates alone is inside a block roughly half the time, and the
frame comes back as a wall. Look at every frame before sending it, and report a wall as a wall.
