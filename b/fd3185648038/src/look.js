// The look: sky, sun, shadows, haze, and the material response that goes with them.
//
// Why this file exists: the map is one merged mesh with no normals, no UVs and no
// lightmaps, lit by a single white directional light and a flat gray environment,
// under a flat #f2f2f0 sky with fog in the same color. Nothing cast a shadow, so
// every surface read as a cutout on a white studio wall. The fix that moves the
// image most is not more geometry: it is a real sun with real cast shadows, a sky
// worth looking at, and haze that matches it.
//
// Everything here is procedural. No texture download, no CDN, no extra bytes on
// the asset budget: a 1024x512 canvas gradient for the sky, which also becomes the
// environment map the car and the road reflect, plus one shadow map.
//
// It retunes the lights the scene already has instead of replacing them, so the
// only change in main.js is one import and one call. ?look=0 switches the whole
// rig off in the same build, for A/B screenshots and for a fallback if a phone
// cannot afford it. ?look=1 is the rig, ?look=2 is the rig without shadows.

import * as THREE from '../vendor/three.module.js';

const DEG = Math.PI / 180;

// Late afternoon, the light the reference is shot in: sun low in the south-west,
// so the facades facing the camera are lit warm and the shadows run away from us
// down the street instead of across it.
const SUN_AZ = 258;      // reference light, sampled off the owner's reference image
const SUN_EL = 13;       // degrees above the horizon. 24 put 79% of the street in building
                         // shadow at the spawn frame: the road measured V 0.27 mean and only
                         // its p90 (0.59) was in band. 40 gives a sunlit street, road p50 0.68
                         // at gain 1.6, and warmth R-B 33 without any grade.

// Shadow volume. A 20 m building at 19 deg throws a 58 m shadow, so the box has
// to be wider than the visible street or the shadows get cut off mid-road.
const SHADOW_HALF_DEFAULT = 150; // metres, half-width of the shadow camera (300 m box, map agent's set)
const SHADOW_MAP_DEFAULT = 2048; // texels across; 84 m / 2048 = 4 cm per texel
// Both are query parameters so the cost can be dialled down on a phone without a
// code change: ?shadowmap=1024&shadowhalf=40. They are read once, at start.

export function applyLook({ renderer, scene, camera }) {
  const Q = new URLSearchParams(location.search);

  // ---- palette. ?palette=a is the full step toward a strong daylight coast, ?palette=b is
  // half of it. Both are preview-only: no geometry and no strip bytes are touched, only the
  // sky gradient, the two light colours, the exposure, and the sky-as-environment that the
  // water reflects. A true saturation step after tone mapping would need a post pass, and
  // this build carries no EffectComposer, so nothing here fakes one.
  // palette=a is the default now: the coast frame and the town frame were both approved with it,
  // and a look that only exists behind a query string is a look nobody ships. ?palette=off turns
  // it back off, ?palette=b gives the half step, for measurement.
  const PAL = (Q.get('palette') || 'a').toLowerCase();
  const PAL_T = PAL === 'off' || PAL === '0' ? 0 : PAL === 'b' ? 0.5 : 1;
  const mix3 = (from, to, t) => [from[0] + (to[0] - from[0]) * t, from[1] + (to[1] - from[1]) * t, from[2] + (to[2] - from[2]) * t];
  const mixHex = (from, to, t) => {
    const a = parseInt(from.slice(1), 16), b = parseInt(to.slice(1), 16);
    const c = [0, 1, 2].map(i => Math.round((((a >> (16 - 8 * i)) & 255) + ((((b >> (16 - 8 * i)) & 255)) - ((a >> (16 - 8 * i)) & 255)) * t)));
    return '#' + c.map(v => v.toString(16).padStart(2, '0')).join('');
  };
  const MODE = Q.get('look');
  if (MODE === '0') return { on: false };

  const SHADOWS = MODE !== '2';
  // the sun angle and the normal bias are query parameters too, so a frame can be
  // tested at a different sun without editing the file: ?sunel=12&sunaz=145&nb=0
  const qEl = parseFloat(Q.get('sunel') || '');
  const qAz = parseFloat(Q.get('sunaz') || '');
  const qNb = parseFloat(Q.get('nb') || '');
  const EL = isNaN(qEl) ? SUN_EL : qEl;
  const AZ = isNaN(qAz) ? SUN_AZ : qAz;
  const NB = isNaN(qNb) ? 0.04 : qNb;
  const qMap = parseInt(Q.get('shadowmap') || '', 10);
  const qHalf = parseFloat(Q.get('shadowhalf') || '');
  const SHADOW_MAP = qMap > 0 ? qMap : SHADOW_MAP_DEFAULT;
  const SHADOW_HALF = qHalf > 0 ? qHalf : SHADOW_HALF_DEFAULT;

  // ---- sun direction. three is Y-up with north at -Z, so azimuth is measured
  // from -Z toward +X.
  const az = AZ * DEG, el = EL * DEG;
  const SUN_DIR = new THREE.Vector3(
    Math.sin(az) * Math.cos(el), Math.sin(el), -Math.cos(az) * Math.cos(el)).normalize();

  // ---- sky. One equirect canvas: a vertical gradient for the dome, a warm glow
  // where the sun sits, and a dull band below the horizon so the environment map
  // gives the car's paint and the road something believable to reflect.
  function makeSky() {
    // Reference sky, linear values from the map agent's final set: zenith (0.34,0.50,0.66),
    // horizon (0.88,0.82,0.71), sun glow (1.00,0.90,0.74). Gradient horizon->zenith with
    // exponent 0.65 over the first 0.55 of elevation, a haze band across the lowest 0.085 rad,
    // and two exponentials for the sun's glow: exp((cos-1)*9)*0.34 broad, exp((cos-1)*2600)*0.85 tight.
    const W = 1024, H = 512;
    const c = document.createElement('canvas');
    c.width = W; c.height = H;
    const g = c.getContext('2d');
    // ?palette moves the zenith from the reference's grey-blue toward a saturated daylight
    // blue, keeps the horizon warm rather than cream, and holds the blue lower by easing the
    // gradient exponent. The same canvas is the environment map, so the water and the car's
    // paint pick the change up through their reflections rather than through their albedo.
    const ZEN = mix3([0.34, 0.50, 0.66], [0.115, 0.330, 0.760], PAL_T);
    const HOR = mix3([0.88, 0.82, 0.71], [0.960, 0.870, 0.720], PAL_T);
    const GLOW = mix3([1.00, 0.90, 0.74], [1.00, 0.94, 0.80], PAL_T);
    const img = g.createImageData(W, H), d = img.data;
    const s2 = v => { v = v < 0 ? 0 : (v > 1 ? 1 : v); return Math.round(255 * (v <= 0.0031308 ? v * 12.92 : 1.055 * Math.pow(v, 1 / 2.4) - 0.055)); };
    const SD = SUN_DIR;
    for (let y = 0; y < H; y++) {
      // three's equirect sampling: v = asin(dir.y)/pi + 0.5, u = atan2(dir.z, dir.x)/2pi + 0.5
      const theta = (0.5 - (y + 0.5) / H) * Math.PI;
      const cy = Math.sin(theta), cr = Math.cos(theta);
      for (let x = 0; x < W; x++) {
        const phi = ((x + 0.5) / W - 0.5) * Math.PI * 2;
        const dx = cr * Math.cos(phi), dz = cr * Math.sin(phi);
        let col;
        if (theta >= 0) {
          const t = Math.pow(Math.min(theta / 0.55, 1), 0.65 - 0.20 * PAL_T);
          const h = Math.min(Math.max(theta / 0.085, 0), 1);
          const hz = h * h * (3 - 2 * h);
          col = [0, 0, 0];
          for (let k = 0; k < 3; k++) col[k] = HOR[k] + (ZEN[k] - HOR[k]) * t;
          for (let k = 0; k < 3; k++) col[k] = HOR[k] + (col[k] - HOR[k]) * hz;
        } else {
          col = [HOR[0] * 0.45, HOR[1] * 0.45, HOR[2] * 0.42];
        }
        const cos = dx * SD.x + cy * SD.y + dz * SD.z;
        const gl = Math.exp((cos - 1) * 9.0) * 0.34 + Math.exp((cos - 1) * 2600.0) * 0.85;
        const o = (y * W + x) * 4;
        d[o] = s2(col[0] + GLOW[0] * gl);
        d[o + 1] = s2(col[1] + GLOW[1] * gl);
        d[o + 2] = s2(col[2] + GLOW[2] * gl);
        d[o + 3] = 255;
      }
    }
    g.putImageData(img, 0, 0);
    const t = new THREE.CanvasTexture(c);
    t.mapping = THREE.EquirectangularReflectionMapping;
    t.colorSpace = THREE.SRGBColorSpace;
    t.minFilter = THREE.LinearFilter;
    t.magFilter = THREE.LinearFilter;
    t.generateMipmaps = false;
    return t;
  }

  const sky = makeSky();
  scene.background = sky;
  scene.backgroundIntensity = 1.0;

  // The same sky becomes the environment. This is what gives the car's paint a
  // warm side and a cool side, and what stops the asphalt being dead flat.
  const pm = new THREE.PMREMGenerator(renderer);
  pm.compileEquirectangularShader();
  const env = pm.fromEquirectangular(sky).texture;
  pm.dispose();
  scene.environment = env;
  scene.environmentIntensity = 0.12;

  // ---- the bounce is neutral by default. The visible sky stays blue, but the
  // environment map that lights and reflects off the surfaces is the same sky with
  // its hue stripped, and the hemisphere fill is a grey of matched luminance. Warmth
  // then comes only from the sun, which is what stops a dark car picking up a cast.
  // ?envraw=1 restores the blue environment, ?env=0 removes it entirely.
  const ENV_MODE = Q.get('env');
  let greyL = 0;
  if (ENV_MODE === '0') {
    scene.environment = null;
  } else if (Q.get('envraw') !== '1') {
    const img = sky.image;
    const cv = document.createElement('canvas');
    cv.width = img.width; cv.height = img.height;
    const cx = cv.getContext('2d');
    cx.drawImage(img, 0, 0);
    const imgd = cx.getImageData(0, 0, cv.width, cv.height);
    const d = imgd.data;
    let r = 0, g = 0, b = 0, n = 0;
    for (let i = 0; i < d.length; i += 4) {
      const L = 0.2126 * d[i] + 0.7152 * d[i + 1] + 0.0722 * d[i + 2];
      d[i] = d[i + 1] = d[i + 2] = L;
      r += L; g += L; b += L; n++;
    }
    cx.putImageData(imgd, 0, 0);
    r /= n; g /= n; b /= n;
    greyL = Math.round(r);
    const gt = new THREE.CanvasTexture(cv);
    gt.mapping = THREE.EquirectangularReflectionMapping;
    gt.colorSpace = THREE.SRGBColorSpace;
    const pm2 = new THREE.PMREMGenerator(renderer);
    pm2.compileEquirectangularShader();
    scene.environment = pm2.fromEquirectangular(gt).texture;
    pm2.dispose();
    window.__envgrey = { skyAvg: [Math.round(r), Math.round(g), Math.round(b)], grey: greyL };
  }

  // ---- haze. Fog matched to the horizon color, reaching far enough that the
  // street keeps its depth instead of washing out at 190 m. The camera's far plane
  // is 400, so the fog has to finish before that or the cut shows.
  const HORIZON = new THREE.Color().setRGB(0.82, 0.77, 0.68);   // linear, map agent's set
  scene.fog = new THREE.Fog(HORIZON, 500, 1700);
  renderer.setClearColor(HORIZON, 1);

  // ---- the rig. Retune the lights the scene already has: one warm key, one cool
  // sky fill. The fill comes mostly from the environment map now, so the
  // hemisphere light drops back and stops flattening everything.
  let sun = null, hemi = null;
  scene.traverse(o => {
    if (o.isDirectionalLight && !sun) sun = o;
    if (o.isHemisphereLight && !hemi) hemi = o;
  });

  if (hemi) {
    hemi.color.set(mixHex('#c2cfda', '#a9c9ee', PAL_T));
    hemi.groundColor.set(mixHex('#7d6c52', '#8a7452', PAL_T));
    hemi.intensity = 1.45 - 0.22 * PAL_T;
    // The hemisphere now does real work (1.45, not 0.10), so its colours stay: the grey
    // override that used to sit here only existed to stop a 0.10 fill from tinting.
  }
  if (sun) {
    sun.color.set(mixHex('#ffe6c0', '#fff1d4', PAL_T));
    sun.intensity = 3.15 + 0.45 * PAL_T;
    sun.castShadow = SHADOWS;
    if (SHADOWS) {
      const sc = sun.shadow;
      sc.mapSize.set(SHADOW_MAP, SHADOW_MAP);
      sc.camera.left = -SHADOW_HALF;
      sc.camera.right = SHADOW_HALF;
      sc.camera.top = SHADOW_HALF;
      sc.camera.bottom = -SHADOW_HALF;
      sc.camera.near = 1;
      sc.camera.far = 700;
      sc.camera.updateProjectionMatrix();
      // the map is flat-shaded with derivative normals, so normalBias does the
      // work that a polygon offset would on smooth geometry
      sc.bias = -0.00015;
      sc.normalBias = NB;
      sc.radius = 2;
      sc.blurSamples = 8;
      scene.add(sun.target);
    }
  }

  renderer.shadowMap.enabled = SHADOWS;
  renderer.shadowMap.type = Q.get('sm') === 'basic' ? THREE.BasicShadowMap : THREE.PCFSoftShadowMap;
  renderer.toneMappingExposure = 1.2 + 0.11 * PAL_T;

  // ---- materials. The map's own response: rough everywhere was half the reason
  // it read as paper. Asphalt gets a sheen so it catches the sky and the sun, the
  // ground stays matte, buildings pick up a little more of the sky.
  // Value noise for walls: a hash stipple reads as television static, so walls get
  // smooth interpolated noise stretched vertically (3.2 in xz, 0.75 in y), which reads
  // as render or plaster running down the face.
  const NOISE_GLSL = `
    float lookHash(vec3 p){ return fract(sin(dot(p, vec3(12.9898, 78.233, 45.164))) * 43758.5453); }
    float vnoise(vec3 p){
      vec3 i = floor(p), f = fract(p);
      f = f * f * (3.0 - 2.0 * f);
      float n000 = lookHash(i), n100 = lookHash(i + vec3(1.0,0.0,0.0));
      float n010 = lookHash(i + vec3(0.0,1.0,0.0)), n110 = lookHash(i + vec3(1.0,1.0,0.0));
      float n001 = lookHash(i + vec3(0.0,0.0,1.0)), n101 = lookHash(i + vec3(1.0,0.0,1.0));
      float n011 = lookHash(i + vec3(0.0,1.0,1.0)), n111 = lookHash(i + vec3(1.0,1.0,1.0));
      return mix(mix(mix(n000,n100,f.x), mix(n010,n110,f.x), f.y),
                 mix(mix(n001,n101,f.x), mix(n011,n111,f.x), f.y), f.z);
    }
  `;

  // World-space grain. The map has no UVs, so a texture cannot be sampled, but the
  // world position is free in the shader: two hash cells at different scales give
  // asphalt a grain that a flat sheet does not have. Amplitude is deliberately low.
  function grain(m, a, b) {
    if (Q.get('grain') === '0') return;
    m.onBeforeCompile = (sh) => {
      sh.vertexShader = 'varying vec3 vWP;\n' + sh.vertexShader.replace(
        '#include <begin_vertex>',
        '#include <begin_vertex>\n  vWP = (modelMatrix * vec4(position, 1.0)).xyz;');
      sh.fragmentShader = 'varying vec3 vWP;\n' + sh.fragmentShader.replace(
        '#include <color_fragment>',
        `#include <color_fragment>
         float n1 = fract(sin(dot(floor(vWP.xz * 8.0), vec2(12.9898, 78.233))) * 43758.5453);
         float n2 = fract(sin(dot(floor(vWP.xz * 1.5), vec2(39.3468, 11.135))) * 24634.6345);
         diffuseColor.rgb *= 1.0 + (n1 - 0.5) * ${a.toFixed(3)} + (n2 - 0.5) * ${b.toFixed(3)};`);
    };
  }

  // ---- ground recipe. The block's asphalt is a dark texture under a white material, so
  // its level is set by an albedo gain, not by a colour: ?roadgain and ?pavgain let the
  // number be found by measurement instead of by eye. Vertex colour is constant 0.768 on
  // the block's ground, so the gain has to carry everything the texture does not.
  function tuneGround(m, names) {
    const t = names.toLowerCase();
    const isRoad = /asph|road|street|tarmac/.test(t);
    const isPave = /pav|sidewalk|footway|kerb|curb|tile_s/.test(t);
    // Water is a floor and it reaches here, not the water branch in tuneMapMaterial, which
    // only ever sees non-floor meshes. Without this line the sea is drawn as rough ground:
    // it takes the ground recipe, 0.92 roughness and no reflection, and reads as grey paving
    // with a waterline drawn on it. ?waterrough / ?waterenv to measure rather than guess.
    const isWater = /water|sea|ocean|harbour|harbor/.test(t);
    const key = isRoad ? 'roadgain' : (isPave ? 'pavgain' : 'groundgain');
    const g = isWater ? 1 : parseFloat(Q.get(key) || (isRoad ? '1.15' : isPave ? '2.1' : '1'));
    const tint = Q.get(isRoad ? 'roadtint' : 'pavtint') || '';
    if (m.color) {
      if (tint) { const p = tint.split(',').map(Number); if (p.length === 3 && p.every(v => !isNaN(v))) m.color.setRGB(p[0], p[1], p[2]); }
      else if (!isNaN(g) && g !== 1) m.color.multiplyScalar(g);
    }
    if (isRoad) {
      // A grazing 13-degree sun turned 0.62 roughness into a mirror: the sun's specular
      // lobe landed in the player's view as a blown white sheet over the right lane.
      // Real asphalt is rough; the map agent's own asphalt measures p50 93.5 at 0.97.
      // ?roadrough / ?roadenv exist so a number can be measured, not guessed.
      const rr = parseFloat(Q.get('roadrough') || '0.97');
      m.roughness = isNaN(rr) ? 0.97 : rr;
      const re = parseFloat(Q.get('roadenv') || '0.85');
      m.envMapIntensity = isNaN(re) ? 0.85 : re;
      grain(m, 0.09, 0.05);
    }
    else if (isPave) { m.roughness = 0.86; m.envMapIntensity = 0.70; }
    else if (isWater) {
      const wr = parseFloat(Q.get('waterrough') || '0.15');
      m.roughness = isNaN(wr) ? 0.15 : wr;
      const we = parseFloat(Q.get('waterenv') || '1.1');
      m.envMapIntensity = isNaN(we) ? 1.1 : we;
      m.metalness = 0.0;
    }
    else { m.roughness = 0.92; m.envMapIntensity = 0.55; }
    m.userData = m.userData || {};
    m.userData.__ground = isRoad ? 'road' : (isPave ? 'pave' : (isWater ? 'water' : 'ground'));
  }

  // ---- wall level. The reference's walls sit between V 0.39 and 0.68, and that band holds
  // both the sunlit and the shaded faces of the same wall. Measured at sun 40 the terra
  // walls read lit p50 0.91 and the brick 0.22, so they are wrong in opposite directions.
  // These are albedo gains per material family, found by measurement. Each one scales all
  // three channels equally, so the warmth a material already carries is untouched: this is
  // a level change, not a desaturation and not a tint. ?wg_terra / ?wg_brick / ?wg_fall
  // override a single number for the next measurement.
  const WALL_GAIN = [[/terra/, 0.28], [/fall/, 0.37], [/brick/, 1.5]];
  function wallGain(m) {
    const nm = (m.name || '').toLowerCase();
    for (const pair of WALL_GAIN) {
      if (!pair[0].test(nm)) continue;
      const q = parseFloat(Q.get('wg_' + pair[0].source) || '');
      const g = isNaN(q) ? pair[1] : q;
      if (m.color && g !== 1) m.color.multiplyScalar(g);
      return g;
    }
    return 1;
  }

  // ---- shop interiors. Found from the frame, not from a name list: the surface that lives
  // inside a frontage's opening is the one that is 43% of the frame's pixels below V 0.12 and
  // sits in small patches ringed by frontage materials. Its level was never its albedo (0.06,
  // near black); the wall pass gave it envMapIntensity 1.5, so the whole of its brightness was
  // sky reflection, and that is what filled the openings in and erased the dark bottom of the
  // frame. Reading it as a room means taking the sky off it and giving it a small self-emission
  // so it reads as lit from within at midday. Measured at the spawn frame: p50 0.141 -> 0.075
  // (V 36 -> V 19) with the pavement and the walls unchanged to three decimals, because this
  // touches one material and nothing else. ?intenv / ?intemis move the two numbers.
  const INT_MAT = /^mr_reveal$/;
  function interiorMat(m) {
    if (!INT_MAT.test((m.name || '').toLowerCase())) return false;
    m.roughness = 0.94;
    const env = parseFloat(Q.get('intenv') || '0.7');
    m.envMapIntensity = isNaN(env) ? 0.7 : env;
    const em = parseFloat(Q.get('intemis') || '0.03');
    if (m.emissive && m.color) { m.emissive.copy(m.color); m.emissiveIntensity = isNaN(em) ? 0.03 : em; }
    return true;
  }

  function tuneMapMaterial(m, name, kind) {
    const n = name.toLowerCase();
    const mn = (m.name || '').toLowerCase();
    // Interiors are their own class: a room, not a wall.
    if (kind !== 'car' && interiorMat(m)) return;
    // Ground goes to its own recipe. A wall's recipe on a road is what turned the asphalt
    // black: the ground band multiplies a surface at y = 0 by about 0.19.
    if (kind === 'floor') { tuneGround(m, mn + ' ' + n); return; }
    if (n.includes('road')) {
      m.roughness = 0.62; m.envMapIntensity = 0.85;
      // asphalt is slightly blue-grey; under a warm sun a neutral albedo reads as
      // sand. Cool the albedo so the road lands neutral while the facades keep the
      // sun's warmth. ?roadcool=0 turns it off, ?roadcool=2 doubles it.
      grain(m, 0.09, 0.05);
      const cool = parseFloat(Q.get('roadcool') || '1.8');
      if (m.color && cool) {
        m.color.r *= 1 - 0.13 * cool;
        m.color.g *= 1 - 0.05 * cool;
        m.color.b *= 1 + 0.05 * cool;
      }
    }
    else if (n.includes('water')) { m.roughness = 0.15; m.envMapIntensity = 1.1; m.metalness = 0.0; m.color.setRGB(0.075, 0.190, 0.235); }
    else if (n.includes('kerb')) { m.roughness = 0.88; m.envMapIntensity = 0.55; }
    else if (n.includes('building') || n.includes('sign')) {
      if (kind === 'wall') wallGain(m);
      const we2 = parseFloat(Q.get('wallenv') || '');
      if (!isNaN(we2)) m.envMapIntensity = we2;
      m.roughness = 0.9; m.envMapIntensity = 0.6;
      // prototype: cheap stand-in for baked AO. Darkens the bottom 3 m of every wall
      // so a wall meets the pavement instead of floating on it. ?ao=1 to enable.
      if (Q.get('ao') === '1') {
        m.onBeforeCompile = (sh) => {
          sh.vertexShader = 'varying float vWY;\n' + sh.vertexShader.replace(
            '#include <begin_vertex>',
            '#include <begin_vertex>\n  vWY = (modelMatrix * vec4(position, 1.0)).y;');
          sh.fragmentShader = 'varying float vWY;\n' + sh.fragmentShader.replace(
            '#include <color_fragment>',
            '#include <color_fragment>\n  diffuseColor.rgb *= mix(0.12, 1.0, smoothstep(0.0, 8.0, vWY));');
        };
      }
    }
    else {
      m.roughness = 0.94;
      const we = parseFloat(Q.get(kind === 'prop' ? 'propenv' : 'wallenv') || '');
      m.envMapIntensity = isNaN(we) ? 1.5 : we;
      if (kind === 'wall') wallGain(m);
    }
    m.needsUpdate = true;
  }

  // Shadows: the city casts and receives, the ground and the road only receive,
  // the car does both. Keyed off the map's own layer names (map.json), so nothing
  // else in the scene can be caught by it.
  const MAP_LAYER = /^(ground|road_surface|kerb|railway|water|buildings|signs|crossing|street_props|prop|promenade|esplanade|beach|sand|coast|shore|sea)/;
  // the car's own materials, so the map pass can never swallow the car
  const CAR_MAT = /^(body|glass|tyre|tire|rim|chrome|light|interior|plate|paint)/;
  const UNNAMED = [];
  // The map is exported merged by material, so one mesh can span the whole 2 km city:
  // a mesh bounding box says nothing about the props inside it. The material name is
  // the only stable signal for what a surface is, and it is what the export groups by.
  // backstop: the next map build's ring plane, exported as backstop_plane_0 and sitting
  // at y = 0 far outside the city. It matches no MAP_LAYER name, so by the material rule
  // it landed as a wall, and a wall's ground band multiplies a surface at y = 0 by about
  // 0.19 with grain on top: a dark noisy band exactly where the ring meets the sky. It is
  // a horizontal surface, so it belongs on the flat list with the rest of the ground.
  const FLAT_MAT = /(ground|road|kerb|railway|water|pavement|sidewalk|asphalt|paint|backstop|promenade|esplanade|beach|sand|coast|shore|sea)/;
  // The prop set arrives as separate meshes (street_props_1..45) with materials named
  // street_props_0..44. Neither name is on the flat list, so before this every prop was
  // lit as a wall: wall grain and the ground band. A prop is neither a wall nor a floor.
  // It keeps the ground band and its cast shadow, and it loses the grain, which on a
  // flat-coloured prop reads as noise rather than as a surface. The node name is the
  // signal that holds across builds, so the decision is made on the node, not the material.
  const PROP_NODE = /^(street_props|prop)/;
  // Flat or standing, from the geometry: a wide, low bounding box is a floor, anything
  // with height is a wall. Ambiguous ones are logged by name, once, loudly.
  function classify(o) {
    const g = o.geometry;
    if (!g) return 'wall';
    if (!g.boundingBox) g.computeBoundingBox();
    if (!g.boundingBox) return 'wall';
    o.updateWorldMatrix(true, false);
    const bb = g.boundingBox.clone().applyMatrix4(o.matrixWorld);
    const h = bb.max.y - bb.min.y;
    const w = Math.max(bb.max.x - bb.min.x, bb.max.z - bb.min.z);
    // A wide flat box that sits at street level is ground, whatever it is called. The
    // low test matters as much as the flat one: an awning is wide and flat too, and it
    // is 3 m up, so it stays a wall.
    if (bb.min.y > 1.0) return 'wall';
    if (h >= 1.0) return 'wall';
    if (w >= 3.0) return 'floor';
    return 'ambiguous';
  }
  // The player's car is a subtree of the scene. Its meshes are found by walking up from
  // a known car part, so nothing of the map pass can land on the paintwork, whatever the
  // car's own material names turn out to be.
  function carNodes() {
    let seed = null;
    scene.traverse(o => { if (!seed && o.name === 'body_shell_1') seed = o; });
    const set = new Set();
    if (!seed) return set;
    let root = seed;
    while (root.parent && root.parent !== scene) root = root.parent;
    root.traverse(o => set.add(o));
    return set;
  }

  // The map's geometry ships with position and colour and no normal attribute. three.js
  // offsets the shadow lookup along the transformed normal, so a surface with no normals
  // never receives a shadow at all: the shadow map can be full and the surface stays lit.
  // That is why nothing in the city ever cast, while the car, whose GLB does ship normals,
  // shaded itself. ?normals=0 keeps the old behaviour, ?normals=flat gives only the flat
  // classes an up normal, ?normals=all (default) also computes per-face normals for the
  // buildings, signs and props, which is the version that lets the city cast.
  const NORMALS = (Q.get('normals') || 'all').toLowerCase();
  let normalsAdded = 0;
  function addNormals(o, kind) {
    const g = o.geometry;
    if (!g || !g.attributes || !g.attributes.position) return;
    if (g.attributes.normal) return;
    const flatClass = kind === 'floor';
    if (NORMALS === '0') return;
    if (!flatClass && NORMALS !== 'all') return;
    if (flatClass) {
      const n = g.attributes.position.count;
      const arr = new Float32Array(n * 3);
      for (let i = 0; i < n; i++) arr[i * 3 + 1] = 1;
      g.setAttribute('normal', new THREE.BufferAttribute(arr, 3));
    } else {
      g.computeVertexNormals();
    }
    normalsAdded++;
  }

  function tagRoot(root, CAR_NODES) {
    root.traverse(o => {
      if (!o.isMesh) return;
      const n = (o.name || '').toLowerCase();
      // What a mesh IS decides how it is lit and whether it casts; what it is CALLED
      // only decides which material recipe it gets. The name gate alone cost us an
      // evening: the map's blank boxes are unnamed, so they were skipped entirely.
      const m0 = (Array.isArray(o.material) ? o.material[0] : o.material) || {};
      const carMat = CAR_MAT.test((m0.name || '').toLowerCase()) || CAR_NODES.has(o);
      // Geometry decides what a surface IS; the name lists are only a tie-break. The name
      // lists are how the block's asphalt stayed a wall for three passes: the material is
      // called in_asph and the flat list has "asphalt".
      const geomKind = carMat ? 'car' : classify(o);
      const kind = carMat ? 'car'
        : (PROP_NODE.test(n) ? 'prop'
        : (geomKind === 'floor' ? 'floor'
        : (geomKind === 'wall' ? 'wall'
        : (FLAT_MAT.test((m0.name || '').toLowerCase()) ? 'floor' : 'wall'))));
      if (kind === 'car') return;
      if (!MAP_LAYER.test(n) && kind !== 'floor' && kind !== 'wall') return;
      if (!MAP_LAYER.test(n) && kind === 'ambiguous') return;
      if (!MAP_LAYER.test(n)) UNNAMED.push(o.name || '(unnamed)');
      const flat = kind === 'floor';
      o.castShadow = !flat;
      o.receiveShadow = true;
      addNormals(o, kind);
      const mats = Array.isArray(o.material) ? o.material : [o.material];
      for (const m of mats) if (m && m.isMeshStandardMaterial) tuneMapMaterial(m, n, kind);
      // Once the flat classes take a shadow, the shadowed road falls to about 58 levels and
      // reads as charcoal, because in shadow the only light left is the environment. Lifting
      // the environment on the flat classes only puts readable asphalt back without touching
      // the sunlit side's warmth: at 1.4 the deepest shadow sits near 84 against a sunlit 155,
      // so the shadow is still 70 levels deep and the lane markings read inside it.
      if (kind === 'floor') {
        const fe = parseFloat(Q.get('flatenv') || '1.4');
        if (!isNaN(fe)) for (const m of mats) if (m && m.envMapIntensity !== undefined && !(m.userData && m.userData.__ground)) m.envMapIntensity = fe;
      }
      // every standing surface gets the height darkening, not only the ones whose
      // name says buildings: the flat blocks that read as cardboard are unnamed
      // one shader edit per material: height darkening and wall grain together,
      // because a second onBeforeCompile on the same material would replace the first
      if (kind === 'wall' || kind === 'prop') for (const m of mats) {
        if (!m || !m.isMeshStandardMaterial) continue;
        const doAO = Q.get('ao') !== '0', doG = kind === 'wall' && Q.get('grain') !== '0';
        if (!doAO && !doG) continue;
        m.onBeforeCompile = (sh) => {
          sh.vertexShader = 'varying float vWY;\nvarying vec3 vWP;\n' + sh.vertexShader.replace(
            '#include <begin_vertex>',
            '#include <begin_vertex>\n  vWY = (modelMatrix * vec4(position, 1.0)).y;\n  vWP = (modelMatrix * vec4(position, 1.0)).xyz;');
          let f = '#include <color_fragment>\n';
          if (Q.get('ao') === 'probe') f += '  diffuseColor.rgb *= vec3(1.0, 0.15, 0.15);\n';
          else if (doAO) f += '  diffuseColor.rgb *= mix(0.45, 1.0, smoothstep(0.0, 2.6, vWY));\n';
          f += '  diffuseColor.rgb *= mix(0.42, 1.0, smoothstep(0.0, 1.0, vWY));\n';
          // window bands, walls only, from the map agent's set: a 3.6 m storey with a
          // 0.68 band across 30 to 76 percent of it, and nothing below 3.2 m.
          if (kind === 'wall') f += '  { float st = fract(vWY / 3.6); float bd = smoothstep(0.30, 0.34, st) - smoothstep(0.72, 0.76, st); diffuseColor.rgb *= 1.0 - 0.32 * bd * step(3.2, vWY); }\n';
          if (doG) f += '  { float wn = vnoise(vWP * vec3(3.2, 0.75, 3.2)) * 0.65 + vnoise(vWP * vec3(9.0, 2.1, 9.0)) * 0.35; diffuseColor.rgb *= 1.0 + (wn - 0.5) * 0.13; }\n';
          sh.fragmentShader = 'varying float vWY;\nvarying vec3 vWP;\n' + NOISE_GLSL + sh.fragmentShader.replace('#include <color_fragment>', f);
        };
        m.needsUpdate = true;
      }
    });
  }

  function tagMap() { tagRoot(scene, carNodes()); }

  // A map file that arrives after the first frame has to go through the same pass, or it
  // keeps its raw materials and reads as a different game. ?coast=0 in main.js skips the
  // second file; this is the piece that makes a late arrival look like it belongs.
  function retag(root) {
    const beforeNormals = normalsAdded, beforeUnnamed = UNNAMED.length;
    let meshes = 0;
    // Same two lines the main map pass applies before it classifies: flat shading, or a
    // late arrival reads smoother than the town beside it and looks like a different game,
    // and the env level the map's own materials get.
    root.traverse(o => {
      if (!o.isMesh) return;
      meshes++;
      const mats = Array.isArray(o.material) ? o.material : [o.material];
      for (const m of mats) {
        if (!m) continue;
        m.flatShading = true;
        if (m.envMapIntensity !== undefined) m.envMapIntensity = 0.35;
        m.needsUpdate = true;
      }
    });
    tagRoot(root, carNodes());
    reportTags();
    return { meshes, normalsAdded: normalsAdded - beforeNormals, unnamed: UNNAMED.length - beforeUnnamed };
  }

  function reportTags() {
    if (NORMALS !== '0') console.info('[look] normals supplied to ' + normalsAdded + ' map meshes (mode ' + NORMALS + ')');
    if (UNNAMED.length) console.warn('[look] map meshes with no layer name, lit as walls/floors from geometry: ' + UNNAMED.join(', '));
    else console.info('[look] every map mesh matched a layer name');
    if (window.__look) window.__look.tags = { unnamed: UNNAMED.slice() };
  }

  function tagCar(root) {
    root.traverse(o => {
      if (!o.isMesh) return;
      o.castShadow = true;
      o.receiveShadow = true;
      const mats = Array.isArray(o.material) ? o.material : [o.material];
      for (const m of mats) {
        if (!m || !m.isMeshStandardMaterial) continue;
        m.envMapIntensity = 1.0;
        m.needsUpdate = true;
      }
    });
  }

  // ---- per-frame: keep the shadow volume on the part of the street the camera is
  // looking at, snapped to whole texels so the shadow edges do not crawl as it
  // moves. The basis is the light's own, so the snap is exact.
  const _right = new THREE.Vector3().crossVectors(new THREE.Vector3(0, 1, 0), SUN_DIR).normalize();
  const _up = new THREE.Vector3().crossVectors(SUN_DIR, _right).normalize();
  const _centre = new THREE.Vector3();
  const _blobP = new THREE.Vector3();
  const _fwd = new THREE.Vector3();
  const TEXEL = (SHADOW_HALF * 2) / SHADOW_MAP;

  function updateBlob() {
    if (!blob || !window.__car) return;
    const p = window.__car.getWorldPosition(_blobP);
    blob.position.set(p.x, 0.05, p.z);
    blob.rotation.z = -window.__car.rotation.y;
  }

  function updateSun(cam) {
    if (!sun || !SHADOWS) return;
    cam.getWorldDirection(_fwd);
    _centre.copy(cam.position).addScaledVector(_fwd, 16);
    _centre.y = 0;
    const a = Math.round(_centre.dot(_right) / TEXEL) * TEXEL;
    const b = Math.round(_centre.dot(_up) / TEXEL) * TEXEL;
    const c = _centre.dot(SUN_DIR);
    _centre.copy(_right).multiplyScalar(a).addScaledVector(_up, b).addScaledVector(SUN_DIR, c);
    sun.target.position.copy(_centre);
    sun.target.updateMatrixWorld();
    sun.position.copy(_centre).addScaledVector(SUN_DIR, 160);
    sun.updateMatrixWorld();
  }

  // ---- contact shadow. A car is the one object a player stares at, and a car
  // with no shadow under it reads as pasted on. This is a soft ellipse on the road
  // that follows the car: one draw call, no shadow-map cost, and it survives on a
  // phone where the shadow map might get turned down.
  function makeBlob() {
    const c = document.createElement('canvas');
    c.width = c.height = 128;
    const g = c.getContext('2d');
    const gr = g.createRadialGradient(64, 64, 4, 64, 64, 62);
    gr.addColorStop(0.00, 'rgba(0,0,0,0.72)');
    gr.addColorStop(0.45, 'rgba(0,0,0,0.46)');
    gr.addColorStop(1.00, 'rgba(0,0,0,0.00)');
    g.fillStyle = gr; g.fillRect(0, 0, 128, 128);
    const t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace;
    const m = new THREE.Mesh(
      new THREE.PlaneGeometry(7.2, 3.4),
      new THREE.MeshBasicMaterial({ map: t, transparent: true, depthWrite: false,
        polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2, fog: true }));
    m.rotation.x = -Math.PI / 2;
    m.renderOrder = 1;
    m.name = 'car_contact_shadow';
    return m;
  }
  let blob = null;
  if (Q.get('blob') !== '0') {
    blob = makeBlob();
    const holder = window.__car && window.__car.parent ? window.__car.parent : scene;
    holder.add(blob);
  }

  // ---- install. One wrap around render keeps main.js untouched: tag the meshes
  // the first time they exist, then keep the shadow volume under the camera.
  const origRender = renderer.render.bind(renderer);
  let mapTagged = false, carTagged = false;

  renderer.render = function (sc, cam) {
    if (sc === scene) {
      if (!mapTagged && window.__map && window.__map.ready) { tagMap(); reportTags(); mapTagged = true; }
      if (!carTagged && window.__carReady) {
        if (window.__car) { tagCar(window.__car); carTagged = true; }
      }
      updateSun(cam);
      updateBlob();
    }
    origRender(sc, cam);
  };

  window.__roadTune = (r, e) => {
    const seen = new Set(), out = [];
    scene.traverse(o => {
      if (!o.isMesh) return;
      const mats = Array.isArray(o.material) ? o.material : [o.material];
      for (const m of mats) {
        if (!m || !m.isMeshStandardMaterial) continue;
        if (!(m.userData && m.userData.__ground === 'road')) continue;
        if (r !== undefined && r !== null && !isNaN(r)) m.roughness = r;
        if (e !== undefined && e !== null && !isNaN(e)) m.envMapIntensity = e;
        m.needsUpdate = true;
        if (seen.has(m.name)) continue;
        seen.add(m.name);
        out.push({ name: m.name, roughness: m.roughness, env: m.envMapIntensity });
      }
    });
    return out;
  };
  window.__look = { on: true, retag, renderer, scene, camera, shadows: SHADOWS, sunDir: SUN_DIR.toArray(), shadowHalf: SHADOW_HALF, shadowMap: SHADOW_MAP };
  return window.__look;
}
