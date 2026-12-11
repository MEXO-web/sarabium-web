# URL parameters the build reads

Everything here is read once from `location.search` at start. No code change is
needed to try any of it; a link is enough. Both `src/look.js` and `src/main.js`
parse their own copies.

## Shadows and light (look.js)

| param | values | effect |
|---|---|---|
| `shadowhalf` | metres, e.g. `150` | half-width of the shadow camera box. Default 42, so shadows exist in an 84 m patch around the car and nowhere else. |
| `shadowmap` | texels, e.g. `4096` | shadow map edge. Default 2048. Texel size = `2*shadowhalf/shadowmap`. |
| `sunel` | degrees | sun elevation. Default is the build's own low sun. |
| `sunaz` | degrees | sun azimuth, measured from -Z toward +X. |
| `nb` | metres | shadow normal bias. Default 0.05. |
| `sm` | `basic` | use BasicShadowMap instead of PCFSoftShadowMap. |

Suggested pairs, with texel size: `shadowhalf=100&shadowmap=2048` = 9.8 cm;
`shadowhalf=150&shadowmap=4096` = 7.3 cm; `shadowhalf=200&shadowmap=4096` = 9.8 cm.
8192 at 200 m gives 4.9 cm but costs 134 MB of depth texture, which is not a
phone budget.

## Look and materials (look.js)

| param | values | effect |
|---|---|---|
| `look` | `0` / `2` | `0` skips the whole look layer; `2` keeps it but disables shadows. |
| `env` / `envraw` | | environment map mode; `envraw=1` skips the generated environment. |
| `ao` | `0` / `1` / `probe` | ambient occlusion term in the wall shader; `probe` tints it red for inspection. |
| `grain` | `0` | turns off the wall grain shader. |
| `roadcool` | float, default 1.8 | road cooling term. |
| `blob` | `0` | removes the car's contact-shadow ellipse. |

## Simulation and capture (main.js)

| param | values | effect |
|---|---|---|
| `offline` | `1` | frame-by-frame capture mode: no requestAnimationFrame loop. Use this for any stepped capture. |
| `pause` | `1` | freezes the simulation. |
| `warp` | seconds | freezes the sim once that many seconds of driving have run. |
| `auto` | `1` | autopilot. |
| `burnout` | `1` | burnout demo (also implies autopilot). |
| `coll` | `0` | disables collision. |
| `map` | `0` | runs without the map. |

## Why this file exists

The shadow volume is the one setting that changes what a player sees most, and it
was invisible until someone read the source. Changing `shadowmap` at runtime
requires the shadow map texture to be genuinely reallocated: a stale or missing
map renders exactly like a build with shadows switched off, silently. Verify
`sun.shadow.map` exists and its width equals the requested `shadowmap` before
trusting any frame.
