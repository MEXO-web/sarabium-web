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

## A frame is ready when the console is clean (12 December, 04:05)

The rule at the top says a file is ready when the loader that will consume it has opened it.
The same test applies one level up: a frame is ready when the console is clean, not when the
picture looks right. These four are all the same failure, a build that runs and a picture that
reads as plausible while the thing underneath is broken.

1. **A shader that fails to compile draws nothing, and what shows through it looks like a
   scene.** The water fragment shader called a noise helper that was defined only in the sand
   material, failed to link, and the sea was replaced by the sand bed for two commits. The
   symptom was sand to the horizon where water should be, plus a bright streak where the sky
   glow leaked through. Test: read the page console for `THREE.WebGLProgram: Shader Error`
   before believing any frame. Any helper two shaders use must be defined in each of them.

2. **A normal perturbation is a slope, not an amplitude.** 0.03 m of ripple at a 0.62 m
   wavelength is about a 40 percent slope, which is a furrow: forty metres of beach read as a
   ploughed field. Sand belongs at 0.001 to 0.005 of slope.

3. **Unfiltered high-frequency surface detail aliases into stripes at grazing angles.** At a
   beach camera's height the surface is seen at a few degrees, and value noise at 5 cm and
   15 cm plus ripple normals at 0.38 m all alias into wide parallel bands that read as
   corrugation. Fade every octave by distance and view angle, and drop what the view cannot
   resolve.

4. **`flatShading: false` renders the sand black** because the exported geometry carries no
   shared vertex normals; give the surface an analytic normal instead. The other way,
   `flatShading: true` on a beach built as 10 m rows, gives every row its own facet, which at
   a grazing angle is a venetian blind.

## Known defect: the ground plane's clipped edge against the sky (12 December, 04:10)

Seen from a camera high enough to see the city's edge: a hard horizontal seam between the sky
and the far ground, with a flat grey band between them. At far plane 1800 the band is thin and
reads as haze; at far plane 400 it is a slab, because the ground plane ends in a straight cut
with sky beyond it.

Condition: the game camera is 2.4 m up in a street and never sees it, so it is not blocking.
It will be the first thing anyone notices the first time an aerial is shot out of the live
build. Fix it in the ground plane's extent or by fading the ground into the fog colour before
its edge, not by moving the camera.

## A material used by geometry but never given a colour (12 December, 04:50)

Street_132 shipped crates, sand bags and tyres that rendered as plain grey boxes. Five
materials - `pr_crate`, `pr_metal`, `pr_rust`, `pr_sand`, `pr_tyre` - all carried the same
placeholder: baseColorFactor [0.6, 0.6, 0.6, 1], no baseColorTexture, roughness 0.8,
metalness 0. They were used by the block but defined properly only in a separate props file,
so the block got the placeholder. Street_134 gives each one its own colour and roughness.

The test is a file test, on the GLB: list every material with no baseColorTexture whose
baseColorFactor is the same flat neutral grey as another material. On Street_132 that is five
materials sharing 0.60 grey; on Street_134 it is zero.

Do not run this test on the rendered frame. look.js multiplies material colours - road gain,
pavement gain, wall gains, kerb - so by the time the scene is built a placeholder is no longer
any particular grey. A frame-level check for 0.8 grey returns zero on a bad build: I ran it on
132 and on 134 and both came back clean while 132 was full of grey boxes.

## Cameras land inside buildings

A position picked from coordinates alone is inside a block roughly half the time, and the
frame comes back as a wall. Look at every frame before sending it, and report a wall as a wall.

## The water env default is 0.45 (2026-12-12)

Three frames from one coast camera at roughness 0.15, differing only in `?waterenv`:
0.45, 0.9 and 1.1. At 1.1 the water mirrors the pale sky hard enough to erase its own
albedo and the far half reads as haze. At 0.9 it is still washed. At 0.45 the albedo
survives and the sea reads as a colour. **0.45 is the number.** The map side records the
same value in `docs/SURFACE_CLASSIFICATION.md`. The coast loader as shipped still
defaults to 1.1 and is overridden with `?waterenv=0.45`; the default flips to 0.45 in the
next build that carries the strip.

## The palette default is `a` (2026-12-12)

The renderer has no sky preset, no post pass and no saturation control. "The palette" is the
sky gradient plus the sun and hemisphere colours, the exposure, and the sky canvas that
doubles as the environment map. Two variants were cut from one base: **A**, GTA V's daylight
coast, and **B**, half the change. A is the picture and is the default in build
`87e0f7604d3b` with no query string. `?palette=off` and `?palette=b` still select the old
look and the half version.

It changes no geometry and no coast strip. Before it became a default it was checked against
the town at the chase camera and against a narrow side street (x 352, z -1132 to -1150, eye
2.2 m) off and on: the street does not read as a canyon, the sky above it goes from a washed
181,199,214 to a blue 138,173,225, the road cools from 190,190,187 to 176,179,182, and the
facades barely move. A bluer sky also deepens the sea for free, because the sky is the
environment map.

## A floor exported clockwise from above is invisible (2026-12-12)

The first coast strip shipped its floors wound clockwise seen from above, with no NORMAL
attribute. The loader adds up-normals for lighting, so the light looked right, but the
materials were FrontSide, so every floor in the strip was a back face and got culled. The
camera saw straight through the beach, the road and the promenade at the map's under-plane
behind them. That plane was earth-coloured in one map and sea-coloured in the next, so the
"sand changed colour" when the map changed and not when the sand did, and the sea appeared
to stop at 314 m, which was the edge of the plane rather than the edge of the water.

How it was found, in this order: hide the water mesh and get an identical frame; set the
strip's materials double-sided in the page and watch the beach appear; then read the GLB
and see the winding. When a surface looks wrong, find what covers it before arguing about
its colour.

The file is now correct rather than forgiven: it ships normals and every floor winds up,
verified per layer on the shipped bytes, and the double-siding came back out. A loader
that forgives a file that no longer needs forgiving is a cost paid in every build forever.
