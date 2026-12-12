# Night, measured off GTA V

Reference study for the night phase. Nothing here is built. This is the numbers side, the same
way the light study was done: pull real frames, measure them, then say what the rig has to
change.

Written 12 Dec 2026, before the morning report.

## 0. What was measured, and how

Six usable frames, all Rockstar's own screenshots of the shipped game (new-gen), downloaded at
1280x720 from igrandtheftauto.com. They are marketing captures, so exposure and photo-mode
settings are Rockstar's choice, not mine, and the JPEG/webp recompression has already eaten some
of the darkest values. Treat every number as "what a shipped GTA V frame measures", not as the
engine's internal values.

| id | frame | what it is | source |
| --- | --- | --- | --- |
| A | 4270 | Griffith Observatory, city below, deep night | igrandtheftauto.com/gta5/images/4270-gta5-observing-the-city-at-night |
| B | 4258 | helicopter over the Vinewood sign, stars, crescent moon | .../4258-gta5-flying-by-vinewood-at-night |
| C | 3573 | skydiving over downtown, night | .../3573-gta5-skydiving-over-downtown-los-santos-at-night |
| D | 3552 | street level at midnight, sodium lamps, neon | .../3552-gta5-midnight-street-chase |
| E | 3761 | dusk, thin crescent moon over the towers | .../3761-gta5-big-moon-is-big |
| F | 4249 | hazy daylight highway, for the day/night ratio | .../4249-gta5-evening-commute-in-los-santos |
| G | 3603 | sunset, for the transition | .../3603-gta5-just-another-wonderful-sunset-in-los-santos |

Method: PIL + numpy. Luminance is Rec.709 (0.2126 R + 0.7152 G + 0.0722 B) on the 8-bit sRGB
values as stored. Percentiles are over the whole frame. "Stops" below are computed in linear
light, value/255 raised to 2.2, because a 0.3 factor in 8-bit values is 0.07 of the light and
quoting the raw ratio understates a night by two stops.

Two frames were rejected: 3478 is an artwork render, not a game frame, and 4249 turned out to be
daylight rather than the dusk its title claims, so it is used only as the day reference.

## 1. How dark the night actually is

| frame | p2 | p50 | p98 | mean |
| --- | --- | --- | --- | --- |
| F day, hazy | 16.3 | 112.4 | 245.4 | 125.5 |
| G sunset | 16.3 | 125.9 | 210.0 | 114.1 |
| A observatory | 13.1 | 42.0 | 110.8 | 46.9 |
| B Vinewood | 15.1 | 28.9 | 100.3 | 35.5 |
| C skydive | 12.9 | 40.5 | 178.2 | 50.4 |
| D street midnight | 4.1 | 27.6 | 184.8 | 41.3 |

The median drops from 112 to 28-42, which is 3.1 to 4.5 stops down in linear light. The p2 barely
moves: 13 to 16 by day, 4 to 15 at night. That is the important half of the table. **GTA V's
night does not crush its shadows to black; it moves the middle of the histogram down and leaves
the floor where it was, because the sky and the city fill that floor back in.** The one frame
that does crush is the street shot at midnight (p2 = 4.1), and that frame is the one with the
least sky in it.

Consequence for us: a night built by dimming the sun would go black. The lift has to come from
the sky, the ambient and the artificial light, and the sun/moon term has to stay small.

## 2. The colour shift matters more than the brightness drop

Sky, sampled on a clean patch of each frame, day F against night A:

| channel | day F | night A | difference |
| --- | --- | --- | --- |
| red | 217.7 | 38.1 | 5.53 stops down |
| green | 193.8 | 60.2 | 3.71 stops down |
| blue | 164.1 | 92.8 | 1.81 stops down |

Night sky B is darker than night sky A (32, 38.5, 56), and its blue sits 3.4 stops under the day
blue, so the two night frames bracket the range.

The sky's own colour ratio:

| | R | G | B |
| --- | --- | --- | --- |
| day F | 1.327 | 1.181 | 1.000 |
| night A | 0.411 | 0.649 | 1.000 |

Night is not the day sky scaled down. It is the day sky with red pulled 5.5 stops and blue pulled
1.8, which is why it reads navy rather than grey. Any night we build by multiplying our current
sky colour by a factor will read as dusk that got dark, not as night.

## 3. The moon

Measured from the two frames where it is in shot:

| frame | crescent bounding box | outer diameter | peak RGB | peak as ratio |
| --- | --- | --- | --- | --- |
| B Vinewood | 25 x 59 px | 59 px | (169, 178, 204) | 0.83 : 0.87 : 1.00 |
| E dusk | 40 x 102 px | 102 px | (124, 141, 163) | 0.76 : 0.87 : 1.00 |

At a 50 degree vertical FOV, 59 px of a 720 px frame is 4.1 degrees across; 102 px is 7.1
degrees. The two disagree by 1.7x because the second shot is zoomed, so the honest statement is:
**the moon's angular diameter is about 4 degrees at a default camera**, which is eight times the
real moon's 0.52 degrees. Make it a parameter, do not hard-code a pixel size.

The disc is drawn with phases. Both frames show a thin crescent, not a full circle, so the moon
is a textured billboard with a phase, not a white dot with bloom. Its lit edge peaks at
(169, 178, 204), a slightly blue white, and it sits 2.5 stops above the sky around it in A's
terms. It is bright and legible but it is not blown out, which is the opposite of how a bloom
sprite behaves.

Moonlight as a light is a separate number from the moon as a disc. In a shipped-format weather
file:

- `light_dir_col` at hour 0 is (0.229, 0.445, 1.000) in one file and (0.30, 0.65, 1.00) in
  another. Both are strongly blue, roughly R : G : B = 0.3 : 0.5 : 1.
- `light_dir_mult` at hour 0 is 0.09 against 54 at noon in the same file. That is 0.17 percent of
  the noon sun, or 9.2 stops down.
- The same directional light serves as sun and moon; there is no separate moon light in the
  timecycle. `sky_moon_disc_size` (1.5 to 2.0) and `sky_moon_iten` (6 to 40 in the file I have)
  drive the disc, `sky_moon_influence_radius` is 25 in every sample.

So the game separates two things we would tend to conflate: **the moon looks near white and blue
white (0.83 : 0.87 : 1.00), while the light it casts is much bluer (0.3 : 0.5 : 1)**.

Shadows: vanilla moonlight does cast shadows in open country at night, and does not in the city.
That is reported by a modder working on exactly that (gtaforums topic 890879), and it fits the
numbers: the moonlight multiplier is 0.09 and the artificial light terms are much larger, so in
town the moon's shadow is drowned rather than absent by design.

## 4. The sky gradient

Vertical samples down the frame, away from the moon and the city, 8-bit RGB:

| frame | top of frame | 10 percent down | 20 percent | 25 percent |
| --- | --- | --- | --- | --- |
| A | (64, 98, 144) | (38, 62, 98) | (30, 50, 80) | (25, 38, 62) |
| C | (47, 72, 129) | (26, 42, 76) | (28, 41, 73) | (39, 46, 76) |
| B | (32, 38, 56) | (47, 53, 72) | (32, 38, 56) | (22, 28, 44) |

A and C agree and B does not, because B is under cloud. In the two clear frames the sky is
**brightest at the top of the frame and darker toward the horizon, by a factor of 1.8 to 2.0 in
luminance**, with the darkest band sitting just above the city where the pollution glow has not
yet lifted it. That is the opposite of the daylight gradient we have built, where the horizon is
the bright end.

The shader's own night values explain how the game gets away with it. At hour 0 in the weather
file, `sky_zenith_col` is (0.001, 0.001, 0.044), essentially black with a blue bias, at intensity
0.6, and `sky_hdr` is 0.2. The midnight zenith is 3.7 stops under the noon zenith in blue. The
visible blue night sky is that near-black value lifted by exposure and by the artificial light
terms, not a blue that was authored in the sky.

Fog at midnight in the same file is (0.002, 0.002, 0.003), black. **Night fog is black, and the
blue near the horizon is the sky and the city glow, not fog.** Our current fog is (0.82, 0.77,
0.68) at 500 to 1700 m, which at night would grey out exactly the part of the frame that should
be darkest.

Stars: counted as small connected components above luminance 42 in the top 45 percent of frame.

| frame | components | per megapixel | implied in a 1080p frame |
| --- | --- | --- | --- |
| B Vinewood, clear | 677 | 1,632 | about 3,400 |
| A observatory, city haze | 931 | 2,245 | about 4,600 |
| E dusk | 84 | 202 | about 420 |
| C skydive, hazy | 77 | 186 | about 390 |

Mean star size is 3.5 to 4 pixels at 720p, so they are points with a soft edge, not single
pixels. `sky_stars_iten` is 0 at the daytime samples and nonzero from the 19:00 sample onward,
which is the switch we would need.

## 5. City light, and what the road looks like under it

Street frame D, sampled regions:

| region | mean RGB | ratio to blue |
| --- | --- | --- |
| lamp cores (lum > 190) | (248.4, 238.6, 208.7) | 1.19 : 1.14 : 1.00 |
| road between lamps | (57.3, 46.4, 30.4) | 1.89 : 1.53 : 1.00 |
| kerb, lower left | (28.9, 20.7, 20.1) | 1.44 : 1.03 : 1.00 |
| darkest 20 percent, frame A | (12.0, 21.5, 34.1) | 0.35 : 0.63 : 1.00 |
| moonlit hillside, frame B | (26.5, 29.5, 33.9) | 0.78 : 0.87 : 1.00 |

Three things to take from that table.

1. The road at night is warm brown, not grey: 1.89 : 1.53 : 1.00. Sodium light on asphalt.
2. Shadows in the city are blue (0.35 : 0.63 : 1.00) even though the lamps are warm. The
   ambient is doing that, not the lamps.
3. Moonlit ground in open country is nearly neutral (0.78 : 0.87 : 1.00). **The blue is in the
   shadows and the sky; the ground under moonlight is close to grey.**

Split of city light at luminance above 120 in frame A: 30.6 percent of those pixels are warm
(R > B) at mean (159, 143, 135), 69.4 percent are cool at mean (132, 144, 156). The cool majority
is windows. The warm minority is street lighting. A downtown reads mixed; the street-level frame
reads almost entirely sodium. That is the same split an Egyptian street would have, with sodium
and shopfronts on the warm side and almost no cool white except shop interiors.

The timecycle's ambient terms at midnight, which is the mechanism behind the blue shadows:

| term | colour | ratio | intensity at hour 0 |
| --- | --- | --- | --- |
| `light_artificial_ext_down` | (1.85, 0.45, 0.18) | 1.00 : 0.24 : 0.10 | 0.17 |
| `light_artificial_ext_up` | (2.25, 1.55, 0.85) | 1.00 : 0.69 : 0.38 | 0.11 |
| `light_natural_amb_up` | (0.062, 0.075, 0.100) | 0.62 : 0.75 : 1.00 | 0.004 |
| `light_natural_amb_down` | (0.062, 0.038, 0.020) | 1.00 : 0.61 : 0.32 | 0.001 |

The night ambient floor is essentially all artificial: the natural sky ambient is 0.004 against
0.17 for the artificial down term, 40 times smaller. The down-facing artificial colour is a
strong sodium orange, the up-facing one is a warm white, and that pair is what makes an
Egyptian street read the way it does. Our hemisphere light has no such split: it has one sky
colour and one ground colour and it is on all the time.

Street lamps switch by a 24-bit hour mask on each light (`TimeFlags`). The shipped census is
70,523 lights: 44,411 (63 percent) carry 0x00FFFFFF and are on all the time, 13,667 carry
0x00E0007F, which is hours 0 to 6 and 21 to 23, so on at 21:00 and off at 07:00, and 7,993 carry
0x00F0007F, hours 0 to 6 and 20 to 23, on at 20:00. A player report puts the visible switch at
19:00 in GTA Online. The data says 20:00 to 21:00 depending on the light, and I would use that.

## 6. The transition

GTA V does not switch. A weather file holds 13 values per variable, one per time sample, and the
samples are timed by `common:/data/levels/gta5/time.xml` at hours **0, 5, 6, 7, 10, 12, 16, 17,
18, 19, 20, 21, 22**. Values are interpolated between the bracketing samples.

The samples are not evenly spaced, and that is the shape of the interpolation: three samples in
the dawn hour (5, 6, 7), six in the evening (16, 17, 18, 19, 20, 21, 22) and only one across the
whole middle of the day (10, 12). **The engine spends its keyframes where the light changes
fast.** Twilight is not a separate state, it is four samples of the same variables moving.

One conflict to record: a 2022 community write-up labels the same 13 columns as 0, 5, 6, 7, 8,
9, 13, 17, 18, 19, 20, 21, 22, which is the GTA IV layout. The time.xml read is better evidence
and I have used it, but the difference at samples 4 to 6 (10/12/16 against 8/9/13) is not
settled by anything I measured.

What moves first, from the file:

| variable | 16:00 | 18:00 | 19:00 | 20:00 | 21:00 | 22:00 | 00:00 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `fog_col` RGB | (0.06, 0.14, 0.31) | (0.59, 0.73, 0.84) | (1.77, 1.87, 1.41) | (2.04, 0.84, 0.42) | (2.02, 0.29, 0.07) | (0.02, 0.06, 0.06) | (0.002, 0.002, 0.003) |
| `postfx_exposure` | 0.20 | 0.00 | -0.14 | -0.14 | -0.60 | -0.20 | 3.00 |
| `sky_stars_iten` | 0.00 | 0.00 | 0.16 | 0.16 | 0.49 | 0.02 | 0.02 |
| `sky_moon_iten` | 0.00 | 0.00 | 0.00 | 16.7 | 6.0 | 40.4 | 20.9 |
| `sky_hdr` | 1.40 | 1.40 | 1.40 | 4.00 | 0.22 | 1.60 | 0.20 |
| `light_dir_mult` | 6.0 | 6.0 | 6.0 | 12.0 | 0.0 | 0.0 | 0.0 |

Read down the fog column: it is warm and bright through the evening and **turns between the
21:00 and 22:00 samples, from (2.02, 0.29, 0.07) to (0.02, 0.06, 0.06)**. That is a hard turn
inside one sample interval, not a fade. Stars appear at the 19:00 sample, are strongest at 21:00,
and the exposure dips through the evening and then jumps 3.6 units by midnight. The night look is
assembled in post and in the sky, and in this file the directional light is switched off
entirely at the 21:00, 22:00 and 00:00 samples. That last part is the mod's choice and is the
widest disagreement in the file: the 2022 example keeps it at 0.09 at midnight, which is the
value that lets the moon cast a shadow in open country.

These are values from one shipped-format file that has been modified by the NaturalVision mod,
so the absolute numbers are not vanilla. The shape is: fog turns late and fast, stars fade in
before the fog turns, exposure is a separate curve, and the directional light is keyed rather
than continuous.

## 7. What it would cost us

Our rig, as it stands in `engine/viewer.html`:

| constant | value | parameterised today |
| --- | --- | --- |
| sun azimuth / elevation | 258 deg / 13 deg | yes, `sun_az`, `sun_el` |
| sun colour | 0xffe6c0 | no |
| sun intensity | 3.15 | yes, `sun_i` |
| hemisphere | 0xc2cfda / 0x7d6c52, 1.45 | intensity yes, colours no |
| fog | (0.82, 0.77, 0.68), 500 to 1700 m | no |
| exposure | 1.2 | yes, `exposure` |
| sky | gradient (0.88, 0.82, 0.71) to (0.34, 0.50, 0.66), sun glow, haze band, one cloud layer | no, uniforms are literals |
| shadow | one 2048 map, 150 m span, aimed at the sun | follows the light |

Work, itemised, with an honest estimate:

| item | what it takes | days |
| --- | --- | --- |
| Key light by time | the sun object already moves by azimuth and elevation; add a colour and intensity table and let the same object be the moon | 0.25 |
| Sky for night | expose the three sky colours, add a star field (hash on the view direction, about 15 lines) and a moon disc with a phase (about 25 lines). The gradient and haze band work as they are | 1.0 |
| Fog, hemisphere, exposure by time | three values into the same time table; fog colour must go to near black at night or the whole frame greys | 0.25 |
| Street lights | emissive lamp heads plus additive ground pools at the existing lamp props. Real per-lamp lights would kill the web build at 120 lamps | 1.5 |
| Windows and shopfronts | the buildings carry atlas textures with no emissive channel and no night mask. Either a second night atlas or an emissive mask per material. This is the item that decides whether the town looks alive at night | 3.5 |
| Time of day control | a 13-sample table like GTA's, interpolation, a slider in the viewer, and the shadow map re-aimed at the moon | 1.5 |
| Colour grade and tonemap check | measure our own night frames against the tables above and adjust | 0.5 |

**Total: 7 to 9 working days for a night that would survive Ahmed's eye. A moonlit night with no
city light is 2 days**, because everything in the first four rows is either a uniform already or
a shader edit, and the expensive half is the emissive work on the buildings.

Two constraints I would keep:

1. The daylight path must stay bit-identical. Every value above becomes a table entry whose day
   row holds the current constant, so the frames already delivered cannot drift. This is the
   two-defaults rule applied to the rig itself.
2. The moon should be a parameter with a phase and a diameter, not a sprite. GTA V's moon is
   about 4 degrees across and shows phases; a full disc at that size reads as a cartoon, and a
   small disc reads as a star.

## 8. What I did not establish

- Vanilla values. No unmodified weather file was reachable in the open. The file values quoted
  above come from a shipped-format file modified by NaturalVision plus a 2022 community example,
  and they disagree with each other at midnight (0.09 against 0.00 for the directional
  multiplier). The measured pixels are vanilla; the file numbers are the mechanism, not gospel.
- The moon's elevation. That needs the camera pitch for each frame, which a screenshot does not
  carry. I have its angular size and colour, not its height in the sky.
- Whether GTA V's moon rises in the east. The shipped game is reported to have it rise in the
  west, which a mod explicitly fixes; I could not confirm that from data.
- Night in a desert or Egyptian setting. Every frame here is Los Santos or Blaine County, which
  is a coastal city with marine haze. A desert night has less sky glow and more stars, and the
  star counts above are a floor for us, not a target.
- Moon shadow softness. Measured shadows at night exist, but I have no frame where one is clean
  enough to measure penumbra.
