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
