# The backstop ring and the beach's fall

Written 12 December 2026, for a decision by Ahmed. Not a change to the map; nothing here has
been built.

## What the ring is

`build_fx3d.py` ends with layer 9, the backstop ground plane. It is one flat surface at height
-0.05, spanning x -3000 to 5000 and y -3000 to 5000, with the 0..2020 raster cut out of it, so
what remains is a border ring around the modelled town. The canal's water polygons are cut out
of the ring as well before it is triangulated, so the ring never covers the canal, whose surface
is at -0.10.

It exists for one reason: the modelled ground is a real surface only inside the raster, and a
player who leaves the street must never see void under the horizon. The ring is the bare earth
and farmland the village sits in. It is also the thing that keeps the sky from showing through
the ground at the edge of the map.

Measured today: 725 triangles, 672 vertices, exported as `backstop_plane`.

## Why it flattens the beach

The whole coast strip is outside the raster: it starts at map y -1.4 and runs to -314.4. So the
ring lies over the entire coast at height -0.05, and anything the coast puts below -0.05 is
hidden behind it. This is not a z-fighting artefact; the ring is genuinely in front.

That has already cost us once. The sea was at -0.094..-0.012 and could not be found from any
camera height, because the ring covered it. The sea has since been lifted to 0.002..0.098, which
clears the ring by 5 to 15 cm.

The remaining cost is the beach's shape. With a hard floor at -0.05 the sand can only fall from
the boardwalk at 0.12 to the waterline at 0.0, which is 12 cm over 40 m: a table, not a beach. A
real beach falls one to two metres over that distance. The umbrellas' feet all sit within 9 cm
of each other in height, and that is the tell that says flat plane rather than shore.

## The three ways to get a fall

### A. Cut the ring back so it starts beyond the strip

Change the inner box of the difference from `box(0, 0, 2020, 2020)` to `box(-40, -320, 2060,
2020)`, so the ring begins south of the strip's sea edge at -314.4 instead of at the raster edge.

Measured with the same triangulation code the builder uses (canal cut included): the ring goes
from **725 triangles to 69, a change of -656**. The map gets smaller, not larger. Against the
current headroom of 329,812 B under the 19,866,764 B ceiling this spends nothing; it frees
roughly 40 to 50 KB.

What it costs is protection. Today the void edge is at the raster boundary y -1.4. After the cut
it moves 313 m further out to the strip's sea edge. Between them sits the strip: footway, coast
road, esplanade, boardwalk, sand, and 240 m of sea surface out to -314.4. A player who walks off
the street and keeps going south crosses all of that on solid triangles and ends up walking on
the sea surface, because nothing in the game lets them swim and the sea is a mesh, not a volume.
Past -314.4 there is nothing but the ring again. So the cut does not open a hole a player can
reach; it moves the edge of the world 313 m out and leaves a stretch of walkable water in front
of it, which is a gameplay oddity rather than a visual defect.

### B. Raise the promenade instead, and leave the map alone

Keep the ring, and put the fall between the coast road and the sand rather than under the sand:
the esplanade and boardwalk become a raised promenade at about 1.2 m, reached from the coast
road by steps, with a retaining wall along its north edge. The sand then falls from 1.2 m at the
boardwalk to 0.0 at the waterline, a 3 per cent gradient, entirely above -0.05. Nothing below
the ring's height, no map rebuild, no change to the shipped map file at all.

The cost is in the strip: a retaining wall or a run of steps along 2 km at z 14.9, a boardwalk
that is a deck rather than a band of pavement, and the furniture bands shifting up by 1.2 m.
It also changes what the coast is: a promenade you look down from, rather than a beach you walk
straight onto from the road.

### C. Colour only, no geometry

Push the wet and dry banding and a darker band at the waterline harder, so the shore reads as a
slope from a distance. Costs no triangles and no map change. It cannot change a silhouette or
the fact that every umbrella base sits at the same height, so it is the weakest of the three,
and whether it is enough is a judgement only a frame can settle.

## Recommendation

B first. It gives a real 1.2 m fall, it needs no map rebuild and no decision about the edge of
the world, and a raised promenade with steps down to the sand is what this coast wants to look
like anyway. A only becomes worth spending if we want more than about 1.3 m of fall, or if the
sea needs to go further out than 314 m, and when it is spent it should be spent once, with the
strip's final footprint known, not while the strip is still moving.

## Decision, 12 December 2026: B

Chosen by Ahmed, and for a reason beyond the costs above. His standing rule for this project is
that the look comes from the GTA V reference rather than from anyone's taste, and the reference he
approved for this coast is Vespucci. Vespucci's ocean front walk is a raised promenade with a sea
wall, a railing and steps down to the sand; it is not a beach you walk onto straight from the
road. So B is not a workaround for the ring, it is what the reference already shows, and the ring
is what forced us to notice the coast had been built flat.

A was rejected for now because it moves the edge of the world and leaves a player able to walk out
onto a sea that is a mesh rather than a volume, which is a worse defect than a flat beach and
harder to explain. C was rejected as not enough on its own.

Sequencing: nothing of B starts before the 11:00 report, because the frames in hand are of the
strip as it stands, and a half-built promenade at eleven would be neither a good picture nor a
finished one.

Shape to build, when it starts: esplanade and boardwalk as a deck at 1.2 m, a retaining wall along
its north edge, steps down to the sand, boardwalk as a deck rather than a band of pavement, the
umbrella, towel, bin and lifeguard bands up with it, and the sand's swells kept, falling from the
new level to the waterline.

## A diagnostic worth keeping

Every umbrella foot within 9 cm of every other is the tell that says flat plane. It is a better
test than any gradient measurement, because it measures the thing a photograph shows: if the
furniture all stands at one height, the ground under it is a table.

## The shape B will be built to, decided 12 December 2026

Locked by Ahmed. Build it as one change, after the 11:00 report, not before.

Heights. Coast road 0.05, esplanade 0.15 as the road's frontage and unchanged, boardwalk band
(the 5 m from z 29.4 to 34.4) a deck at 1.20, sea wall 0.90 m on its south side down to the sand
at 0.30, sand falls 0.30 to 0.00 at the waterline over 40 m, a 0.75 per cent beach. Only the
boardwalk becomes the deck: one wall in the picture instead of two, and the raised walk is the
thing you stand on to look at the sea, which is what the Vespucci reference shows. The alternative,
raising the esplanade as well, makes the road's whole frontage a climb and doubles every piece of
the join.

Steps. Six risers of 0.150, going 0.30, run 1.80 m, a 1.5 m landing at the top and at the bottom.
A flight that starts straight off the deck is where a lip appears.

Where the flights go. Twenty: one at each of the ten mouths, and ten intermediate so no gap
exceeds 150 m. Widest gap 122.5 m. Ends: 84 m from the west edge to the first, 91 m from the last
to the east edge.

  mouth   78.3   mouth  195.5   mouth  209.0   fill  323.5   fill  438.0
  mouth  552.4   mouth  616.6   mouth  658.8   fill  759.2   fill  859.6
  mouth  960.0   fill 1082.6   fill 1205.1   fill 1327.6   fill 1450.2
  mouth 1572.7   mouth 1628.2   fill 1731.0   fill 1833.8   mouth 1936.5

The long stretch between 960 and 1572 takes four fills at 122.5 m rather than five at 102, because
122.5 already sits under the limit and five would crowd a stretch where the reference is thinner.

Probes before it is sent: walking lines at 5 cm on every flight - top landing, treads, bottom
landing - and the bottom landing against the sand, which is the join not yet tested.
