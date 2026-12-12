# Coast, Stage 1 acceptance list

Set by Main on 12 Dec from the phone-aspect preview at 24 m and from the live page at eye level.
Stage 1 is done when all five are measured, not when the geometry exists. Order is the order he
gave: sea location first, then these.

## 1. Near-field beach placement

Diagnosis (arithmetic, not bad luck): clusters sit on a 26 m lattice along the shore with 12
percent of steps skipped, so gaps reach 26 or 52 m, and the cluster centre is 8 to 36 m out from
the beachwalk (`work/fullmap.py` line 829), so the first 8 m of sand is never occupied. Stand
anywhere and the nearest furniture can be 26 m away.

Fix: clusters every 8 to 15 m along the shore, band starting 2 to 3 m from the wall, gaps never
longer than about 15 m, cluster size varying so the rhythm is uneven without opening a hole.
Near-field small stuff: bins, one lifeguard chair per stretch, towels, sandals, parasol bases,
cool boxes. Cheap, instanced, named `street_props_coast`.

## 2. The sand has no surface at distance

At 24 m the beach is one flat tan colour. The eye-level frame showed a faint ripple near the
camera, so the likely cause is the ripple octaves being distance-faded (the sand shader fades the
two finest octaves by 45 m by design) with nothing underneath to carry the surface. Check that
before changing anything.

What it needs: a second, larger-scale layer that survives distance. Wet and dry banding along the
shoreline, soft dune lines parallel to the water, patchiness in tone, and something sparse and
irregular on top: footprints, litter, marks where furniture stood. The test is whether the eye has
anything to judge scale by; without it the umbrellas look like they float.

## 3. The umbrellas float

At 2.4x the poles are one pixel wide and several canopies have no visible pole reaching the sand.
Two fixes, both needed: thicker poles, and the parasol base. Also verify the pole terminates at
the sand and not short of it; at least one in the frame stops well above its shadow.

## 4. The water aliases at a grazing angle

Standing at the waterline looking down the shore, the sea becomes bright white speckle. Worst of
the four, because that is the view Ahmed will take when he opens the coast to look at the sea.
Fix by fading the high-frequency normal and foam detail with distance and with view angle, so it
stops beating sub-pixel instead of being allowed to shimmer.

## 5. A hard straight seam runs the length of the shore

A visible step in tone where one band of sand meets the next, hard edge, dead straight for
hundreds of metres. It reads as a slab edge. Dead straight means a constant-x boundary: either the
sand mesh edge meeting the beachwalk, or the wet/dry line. Find it with the raster (probe the two
surfaces either side of the line and report both heights and both colours) and blend it.

## Not work

From 24 m the building tops sit at one height and the palms read as a hedge. Both are artefacts of
a viewing angle the player never uses; do not change the skyline for a preview.
