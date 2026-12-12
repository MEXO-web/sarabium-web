# Two ways a surface loses its material, and what they cost

Written 12 December 2026. Both were found the hard way this morning. Neither is fixed in the
renderer yet; the second one affects every canal in the town as it stands today.

## 1. A water surface is a floor, and the water branch only runs for non-floors

`src/look.js` classifies each mesh once, by name:

    kind = CAR_MAT(material) ? 'car'
         : PROP_NODE(node)   ? 'prop'
         : FLAT_MAT(material) ? 'floor'
         : 'wall';

`FLAT_MAT` is `(ground|road|kerb|railway|water|pavement|sidewalk|asphalt|paint|backstop)`. A
material called anything with "water" in it therefore classifies as `floor`. The water recipe -
roughness 0.22 and an environment intensity - is applied to surfaces named water, but it runs
after the floor/wall split, so a water surface that is a floor never gets it.

What that means in the shipped town: every canal is drawn as grey paving. Not a near miss, not a
tuning problem: the water treatment is skipped entirely because the surface was correctly
identified as flat.

The fix belongs in the renderer and it is a reordering, not a new rule: test the water name
before the floor/wall split, so a water surface gets the water recipe and still receives shadows
and casts none, which is what a floor wants too. Until then, the only workaround available to a
geometry file is to name the water material something that does not match `FLAT_MAT`, which
turns it into a `wall` and gives it wall grain and the height darkening - a worse surface than
grey paving, so it is not worth doing.

This affects the coast strip as well: its water material is `water_coast_vertex_colour`, so its
sea is a floor and skips the same branch.

## 2. Lifting a surface above a co-planar plane does not beat it

The coast's sand and sea were invisible because the town map ships a backstop ring, one flat
plane at -0.05 covering everything outside the 0..2020 raster. The first fix was to raise the
sea from -0.094..-0.012 to 0.002..0.098, which is 5 to 15 cm above the ring. It did not work.

Five to fifteen centimetres is not a large distance at the ranges this scene is drawn at: at a
few hundred metres from the camera, a depth buffer with a far plane in the kilometres cannot
resolve it, and the ring wins in patches. Painting the water pure red and getting zero red
pixels was the measurement that settled it - not a single pixel of the sea reached the frame at
three camera heights.

The lesson is the one worth keeping: when a surface is hidden, find what is covering it rather
than lifting the surface. The fix is to remove the covering geometry where the surface lives -
here, the coast's footprint cut out of the ring as a third hole, with a plane at -2.0 under the
hole so a missing coast is a drop rather than a void.

## 3. Water: the reflection, not the albedo

Measured 12 December 2026 by the deploy agent on the same camera, three env values:

    env 0.45   the sea is a clean blue band
    env 0.90   lighter and greyer
    env 1.10   the far half of the water is the same value as the haze above it and erases itself

**The water env number is 0.45.** Not 1.1, which was the default and which erased the sea.

The lesson is that a water surface in this scene is mostly a mirror of the sky, so its albedo has
to be saturated enough to survive the reflection, and the reflection has to be turned down enough
for the albedo to be seen at all. Both halves were needed:

  albedo        WATER_C 0.075/0.150/0.160 -> 0.052/0.196/0.222
                measured mean vertex colour 0.090/0.180/0.192 -> 0.062/0.235/0.266
                luminance 0.152 -> 0.200

Do not push the albedo up again. A brighter base washes out again the moment the sky is bright,
which is why the reflection is the right place to have spent the change.

### The next lever, when the water fills the frame

The tone banding reads as horizontal stripes when the sea is most of the picture. The bands are
11 m near the shore and 250 m cells beyond 240 m, multiplying 0.88 to 1.12 around the base colour,
with a surf band at 1.55 for the first 7 m. The next change should be to that banding - fewer,
wider, lower-contrast bands with the surf term kept - rather than to the albedo.
