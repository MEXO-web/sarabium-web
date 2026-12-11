# Sarabium block - Unity handoff

Owner of this side: the map/geometry task agent. Owner of the Unity side:
agent-01M9H002FM8PWPKM6GBD5X4B2V.

## Files

- `sarabium_export/sarabium_block.glb` - 95.5 MB, glTF 2.0 binary (GLB), 969,634 triangles,
  91 meshes, 85 materials, 84 embedded PNG images (the shop signs are textures, not text).
- `sarabium_export/sarabium_block_meta.json` - 1.3 MB sidecar for anything glTF cannot carry.

## Scale, axes, origin

- Units are metres, 1:1 real world. Do not scale on import.
- glTF is Y-up, right-handed, -Z forward. Export transform: (X, Y, Z) = (fx, h, -fy), where
  (fx, fy) are the frame coordinates the Python chain uses and fy grows south. So in Unity the
  block runs +X east and +Z north, with the frame's south-west corner at the world origin.
- Ground is Y = 0. Building bases sit on Y = 0. Nothing is rotated or mirrored.
- Lat/lon of the origin: 30.46689 N, 32.31057 E. The chain converts with 111320 m per degree of
  latitude and 111320 * cos(lat) per degree of longitude. Use the same pair to map a Unity
  position back to lat/lon.

## What the GLB contains

Layer meshes, all in the same world space:

| layer | triangles |
| --- | --- |
| buildings | 780,630 |
| ground | 91,952 |
| road_surface | 75,762 |
| kerb_and_shoulder | 13,064 |
| water | 4,670 |
| railway | 3,340 |
| crossing_furniture | 216 |

Buildings include facades, shopfronts, awnings and the sign boards. Signs are 699 quads, one
material per rendered sign image, mapped with correct Arabic shaping and right-to-left order.

Not included: road markings, physics, colliders, car, lighting. Those are the Unity side.

## What the sidecar contains

- `meta` - coordinate convention, units, origin, triangle counts, export timestamp.
- `landmarks` - the level crossing at frame (959.4, 966.0) and the reference eye-level camera
  (lat 30.475691, lon 32.320594, eye 1.70 m, bearing 55.2 deg, 66 deg hfov, 1280x720) for
  reproducing the reference render.
- `collision` - 2D footprint polygons for 1,843 buildings plus heights. Build colliders from
  these, not from the render mesh.
- `buildings` - per-object id, footprint, height, facade family.
- `signs` - 699 records with trade name, position and image reference.

## Known caveats

- One 95.5 MB file. If import or streaming is a problem, the export can be split by layer or by
  200 m tile with the same convention; ask and it will be regenerated that way.
- The source repo cannot ship the .glb through chat attachment limits; the transfer route has to
  be arranged.
