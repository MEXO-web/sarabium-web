# Deploy rules for this repo

Read this before you cut a build. Two agents have produced builds for this repo in one night,
and one change was believed lost twice. Both guards below exist because of that.

## 1. One pointer owner

Only one agent moves the live pointer: the deploy agent for `MEXO-web/sarabium-web`. If you
produce a build, publish it **unpublished** and hand the build id to the deploy agent. Do not
edit `build.json` or `var LAST` in `index.html` yourself.

## 2. The base check

A build is a copy of the previous build directory, so a build cut from a stale tree silently
loses whatever landed after that tree. Nothing errors; the result looks like success. That is
worse than a crash.

`publish_noptr.sh` therefore refuses to publish unless `build.json` on `origin/main` still
equals the base the build was copied from. If it refuses, delete the new directory and re-cut
from the current pointer. Every build commit names its base id.

## 3. How a build is made

- `publish_noptr.sh <payload-dir> "<message>"` copies `b/<current build>` to `b/<new id>`,
  overlays only the files in the payload directory, commits and pushes, and leaves the
  pointer alone.
- The pointer move is a separate commit that edits `build.json` and `var LAST` in the root
  `index.html`, after `git pull --rebase`.
- There is no merge and no branch: whole files are copied, so a hunk cannot be dropped inside
  a file. The only loss mode is the stale base above.

## 4. Verify from served bytes

Never trust the repo for a live check. Fetch the file from
`https://mexo-web.github.io/sarabium-web/b/<id>/...` and hash it, and fetch
`https://mexo-web.github.io/sarabium-web/build.json` to see what the pointer serves.
`curl ... | md5sum` is enough; the build dirs serve before the pointer moves, so a build can
be verified before it is flipped.

## 5. Keep a rollback

Keep the live build and the one immediately before it, delete every other build directory,
and re-verify live after the prune.

## 6. Diagnostic hooks in main.js

`?ground=1` logs every ground sample: ray origin, direction, hit mesh, material, distance, hit height, target count and last good height. Silent unless the flag is present.

`window.__polyAt(x, z, r)` asks the polygon collider set whether a world point is inside a wall ring. It converts the point into the spawn frame and calls the same `nearestPolyBlock` the car's collision uses. **Read-only**: it never adds, removes or reorders anything, so a measurement taken through it cannot change the thing being measured. Used by the deploy probes for the block colliders.

## 7. The ubyte bufferView defect (2026-12-12)

The `_ubyte` GLB converter stamped `target: 34932` on every bufferView it rebuilt, including the ones holding image data. The Khronos validator reports these as BUFFER_VIEW_TARGET_OVERRIDE errors: 37 of them in Street_107 as first shipped. three.js tolerates it, so nothing failed and no frame looked wrong; the only thing that had ever opened our files was our own exporter.

Every `_ubyte` block GLB back to Street_42 carries it. It is fixed from the Street_107 build `c88650ed57b5` (GLB sha256 38cdda73...), which validates with 0 errors.

**Rollback targets and their status:** every build kept on disk before `c88650ed57b5` - `5c518bc1199b`, `21c360ca83f6`, `231d88a2a769`, `d5289809112f` - carries a defective block GLB. They load and render, so they are usable for a visual rollback, but do not ship one as a new build without regenerating its block through the fixed converter first.

The rule this leaves us with: a file is ready when the loader that will consume it has opened it, and when a validator has looked at it, not when the build ran and the picture looked right.
