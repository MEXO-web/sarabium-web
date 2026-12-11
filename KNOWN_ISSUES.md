# Car known issues

Numbers here were measured on the live build unless a line says otherwise.

## Car paint: metalness 1, roughness 1 from the GLB (material fixed 2026-12-11)

- car.glb ships the `body` material with metalness 1 and roughness 1: fully metallic and
  fully rough. There is no diffuse response, so the paint is pure environment reflection
  and every facet of the body reads. `body` is now metalness 0.25, roughness 0.45 in
  src/main.js. `glass` is still 1 / 1 and untouched.
- The look pass does not flat-shade the car. Every car material has flatShading false;
  `tagCar` in look.js only sets castShadow, receiveShadow and envMapIntensity. The map's
  flat shading is keyed off map layer names and cannot reach the car.

## Body panels are folded, not smooth (open, geometry)

- The body's normals arrive per face: on the first body triangle the vertex normal equals
  the geometric face normal (dot 1.0000), and 88 percent of the positions that appear more
  than once carry different normals (135,978 of 154,523 over seven meshes). The shut lines
  and the glass edges are hard in the asset.
- Recomputed normals with the panels welded and a 40 degree crease angle remove the
  faceting but do NOT remove the wavy crease across the front door: it is a fold in the
  surface, not a shading artefact. Front door outer skin, edges between adjacent outward
  faces: median bend 8.8 deg, 90th percentile 25.1, 99th 43.2, 516 edges over 15 deg and
  179 over 25 deg. Boot lid, same measure: 90th percentile 14.9, 160 over 15, 21 over 25.
  (The door count includes the window frame and handle area, so treat it as an upper
  bound.) The fix is to repair that panel's mesh, not the normals.

## Tyre 1.1 cm outside the wing at full lock (accepted, 2026-12-11)

- Car lock is 14.0 deg (`profiles.json`, "drift" profile, `steer_max_deg`).
- With the steering pivot on the tyre's own centre, the front tyre's outer face reaches
  0.881 m at the car's full 14.0 deg lock against a body half width of 0.869 m: 1.2 cm
  proud. (Measured on live build b42ba200577a: outer tyre 0.881 at both locks, inner
  0.860-0.861, tyre fore-aft centre 1.368-1.379 across the whole lock range.)
- Sweep, outer face at 0.869 m threshold: 7.6 deg 0.847, 10.7 deg 0.864, 11.9 deg 0.870,
  13.8 deg 0.880. It would stay inside at about 11.5 deg.
- Accepted because 11.5 deg is 2.5 deg less lock on a car that only has 14, which is a
  defect a player feels, while 1.2 cm is 1.4 percent of the body half width and is not
  visible in a front or side frame.
- The real fix is opening the wheel arch in the car mesh. That is asset work and is on
  the asset list.

## Wheel well disc orientation (fixed 2026-12-11, live b42ba200577a had it wrong)

- The disc was rotated 90 degrees about Y, which turned it to face forward instead of
  sideways, so from the side it read as a tall black shard through the front wheel at
  full lock. A CircleGeometry already faces the car's lateral axis; the rotation is gone.
  Do not re-add a rotation to that disc.

## Wheel steering pivot (fixed 2026-12-11)

- Was placed at `(cx, cy, 0)` in the car's frame, i.e. on the car's centreline, so each
  front tyre hung 0.74 m out from the axis it turned about and swung 0.26 m fore and aft
  at lock. This is what read as the wheel leaving its arch.
- Now placed on the tyre's own centre, from the tyre's own geometry, with the tyre meshes
  shifted to stay where they were drawn. Fore-aft swing measured after the fix: 1.0 cm,
  which is the tyre's rounded shoulder.

## Chase camera, one swept crossing at a hard turn apex

- With the clamp on the used position and the twelve-sample swept segment, the camera sat
  inside a footprint on 0 of 38 frames of a 40 km/h corner, against 7 of 38 before.
- One frame in 38 (frame 33, the apex) still has the swept line crossing a wall: a grazing
  corner clip. The fix is to clamp against the target when a segment's ends sit on
  opposite sides of the same footprint. Deferred.

## Collision depends on colliders_polys.json loading

- Rectangles (`colliders.json`) are the fallback and are regenerated as footprint bounding
  boxes. If both files fail, there is no collision at all and nothing says so.
