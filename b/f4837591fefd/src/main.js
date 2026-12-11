// Playable drift demo — three.js runtime.
// Physics: fixed 1 kHz step, ported from the Python sim (src/physics.js).
// Numbers come from the handling profile in src/profiles.js.

import * as THREE from '../vendor/three.module.js';
import { Car } from './physics.js';
import { Smoke } from './smoke.js';
import { GLTFLoader } from '../vendor/GLTFLoader.js';

// ---- asset loading. The GLBs ship gzipped beside the plain file: Pages will not
// compress a .glb for us, and 26.6 MB uncompressed is most of the load. Fetch the
// .gz, inflate it with DecompressionStream, and fall back to the plain file when the
// .gz is missing or the browser cannot inflate it.
async function loadGLB(url, onLoad, onError) {
  const grab = async (u) => {
    const r = await fetch(u, { cache: 'force-cache' });
    if (!r.ok) throw new Error(u + ' ' + r.status);
    return r;
  };
  let buf = null;
  try {
    if (typeof DecompressionStream === 'function') {
      const r = await grab(url + '.gz');
      buf = await new Response(r.body.pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
    }
  } catch (e) { buf = null; }
  if (!buf) buf = await (await grab(url)).arrayBuffer();
  new GLTFLoader().parse(buf, '', onLoad, onError || (e => console.error('glb parse', url, e)));
}

const Q = new URLSearchParams(location.search);

const canvas = document.getElementById('view');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.setClearColor(0xf2f2f0, 1);
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.0;

const scene = new THREE.Scene();
scene.fog = new THREE.Fog(0xf2f2f0, 70, 190);
const camera = new THREE.PerspectiveCamera(55, 1, 0.1, 400);

// ---- spawn frame: physics runs in its own local frame; this places that frame
// at the map's spawn point on the map's heading. bearing 55.2 deg from north (-Z).
const SPAWN = { x: 959.2, z: -967.6, bearing: 55.2 };
const SPAWN_YAW = (90 - SPAWN.bearing) * Math.PI / 180;   // local +x -> that bearing
const spawnFrame = new THREE.Group();
spawnFrame.position.set(SPAWN.x, 0, SPAWN.z);
spawnFrame.rotation.y = SPAWN_YAW;
scene.add(spawnFrame);

// ---- the real street (sarabium_web.glb, 7.8 MB, flat shaded, vertex colours)
// Collision is built from the buildings layer, but the grid rasterises each
// triangle's bounding box, so a long building can mark road cells as blocked and
// pin the car. It is OFF until that is validated against the street geometry; the
// grid is still built because the minimap draws from it.
const COLLISION_ON = false;
const COLL = { cell: 2.0, minX: -64, minZ: -2052, nx: 0, nz: 0, grid: null };

function buildGrid(mesh, cell) {
  const g = mesh.geometry;
  const pos = g.attributes.position;
  const idx = g.index;
  const nx = Math.ceil((2058.42 - COLL.minX) / cell);
  const nz = Math.ceil((60.38 - COLL.minZ) / cell);
  const grid = new Uint8Array(nx * nz);
  const tri = idx ? idx.count / 3 : pos.count / 3;
  const at = k => (idx ? idx.getX(k) : k);
  for (let t = 0; t < tri; t++) {
    let x0 = 1e9, x1 = -1e9, z0 = 1e9, z1 = -1e9;
    for (let v = 0; v < 3; v++) {
      const k = at(t * 3 + v);
      const x = pos.getX(k), z = pos.getZ(k);
      if (x < x0) x0 = x; if (x > x1) x1 = x;
      if (z < z0) z0 = z; if (z > z1) z1 = z;
    }
    const i0 = Math.max(0, Math.floor((x0 - COLL.minX) / cell));
    const i1 = Math.min(nx - 1, Math.floor((x1 - COLL.minX) / cell));
    const j0 = Math.max(0, Math.floor((z0 - COLL.minZ) / cell));
    const j1 = Math.min(nz - 1, Math.floor((z1 - COLL.minZ) / cell));
    for (let a = i0; a <= i1; a++) for (let b = j0; b <= j1; b++) grid[a * nz + b] = 1;
  }
  let blocked = 0;
  for (let k = 0; k < grid.length; k++) blocked += grid[k];
  return { grid, nx, nz, cell, blocked };
}

function blockedAt(wx, wz) {
  if (!COLL.grid) return false;
  const a = Math.floor((wx - COLL.minX) / COLL.cell);
  const b = Math.floor((wz - COLL.minZ) / COLL.cell);
  if (a < 0 || b < 0 || a >= COLL.nx || b >= COLL.nz) return false;
  return COLL.grid[a * COLL.nz + b] === 1;
}

const mapInfo = { ready: false };
let ROADGRID = null;
const WITH_MAP = Q.get('map') !== '0';
if (!WITH_MAP) {
  const plain = new THREE.Mesh(new THREE.PlaneGeometry(4000, 4000), new THREE.MeshStandardMaterial({ color: 0xd8d9d5, roughness: 1 }));
  plain.rotation.x = -Math.PI / 2;
  scene.add(plain);
  mapInfo.ready = true;
  window.__map = mapInfo;
}
if (WITH_MAP) loadGLB('./map.glb', gltf => {
  const root = gltf.scene;
  let tris = 0, meshes = 0, collided = 0;
  const names = [];
  root.traverse(o => {
    if (!o.isMesh) return;
    meshes++;
    const g = o.geometry;
    tris += (g.index ? g.index.count : g.attributes.position.count) / 3;
    const mats = Array.isArray(o.material) ? o.material : [o.material];
    for (const m of mats) {
      if (!m) continue;
      m.flatShading = true;
      m.envMapIntensity = 0.35;
      m.needsUpdate = true;
    }
    names.push(o.name);
    if (o.name.toLowerCase().includes('building')) {
      const b = buildGrid(o, COLL.cell);
      COLL.grid = b.grid; COLL.nx = b.nx; COLL.nz = b.nz; collided = b.blocked;
    }
    if (o.name.toLowerCase().includes('road')) ROADGRID = buildGrid(o, 4.0);
  });
  scene.add(root);
  mapInfo.ready = true;
  mapInfo.meshes = meshes;
  mapInfo.tris = Math.round(tris);
  mapInfo.collisionCells = collided;
  mapInfo.nodeNames = names;
  window.__map = mapInfo;
  bakeMinimap();
  try { drawMinimap(SPAWN.x, SPAWN.z, SPAWN_YAW); } catch (e) { console.error('minimap', e); }
  warpNow();
}, undefined, err => {
  console.error('map.glb failed to load', err);
  mapInfo.error = String(err);
  window.__map = mapInfo;
});

// ---- minimap: baked once from the road and building layers, cropped around the car
const MINI = { px: 0.5, canvas: null, halfM: 95 };
const miniCv = document.getElementById('minimap');
const miniCtx = miniCv.getContext('2d');

function bakeMinimap() {
  const W = Math.ceil((2058.42 - COLL.minX) * MINI.px);
  const H = Math.ceil((60.38 - COLL.minZ) * MINI.px);
  const cv = document.createElement('canvas');
  cv.width = W; cv.height = H;
  const g = cv.getContext('2d');
  g.fillStyle = '#f1f2ef'; g.fillRect(0, 0, W, H);
  const paint = (gr, colour) => {
    if (!gr) return;
    g.fillStyle = colour;
    const s = MINI.px * gr.cell;
    for (let a = 0; a < gr.nx; a++) {
      for (let b = 0; b < gr.nz; b++) {
        if (gr.grid[a * gr.nz + b]) g.fillRect((COLL.minX + a * gr.cell - COLL.minX) * MINI.px, (COLL.minZ + b * gr.cell - COLL.minZ) * MINI.px, s + 0.6, s + 0.6);
      }
    }
  };
  paint(ROADGRID, '#c3c6cb');
  paint(COLL, '#8d9199');
  MINI.canvas = cv;
}

function drawMinimap(wx, wz, heading) {
  if (!MINI.canvas) return;
  const s = MINI.px, half = MINI.halfM * s;
  const cx = (wx - COLL.minX) * s, cz = (wz - COLL.minZ) * s;
  miniCtx.save();
  miniCtx.clearRect(0, 0, 208, 208);
  miniCtx.beginPath(); miniCtx.arc(104, 104, 103, 0, Math.PI * 2); miniCtx.clip();
  miniCtx.fillStyle = '#f1f2ef'; miniCtx.fillRect(0, 0, 208, 208);
  miniCtx.drawImage(MINI.canvas, cx - half, cz - half, half * 2, half * 2, 0, 0, 208, 208);
  miniCtx.translate(104, 104);
  miniCtx.rotate(heading);
  miniCtx.beginPath();
  miniCtx.moveTo(0, -9); miniCtx.lineTo(6.5, 7); miniCtx.lineTo(0, 3.5); miniCtx.lineTo(-6.5, 7);
  miniCtx.closePath();
  miniCtx.fillStyle = '#c2202a';
  miniCtx.fill();
  miniCtx.restore();
}

// a quiet backdrop under everything, in case the camera leaves the map
const backdrop = new THREE.Mesh(new THREE.PlaneGeometry(6000, 6000),
  new THREE.MeshBasicMaterial({ color: 0xe4e5e3 }));
backdrop.rotation.x = -Math.PI / 2;
backdrop.position.y = -2.5;
scene.add(backdrop);

// ---- car: the real mesh, loaded from car.glb (the same GLB the render clips use)
const car = new THREE.Group();
spawnFrame.add(car);

// Environment map: a small generated gradient, PMREM-filtered. No HDR download and
// no CDN. Without this the GLB's metallic paint and glass render black, because a
// metal surface with no surroundings has nothing to reflect.
function makeEnv(renderer) {
  const c = document.createElement('canvas');
  c.width = 256; c.height = 128;
  const g = c.getContext('2d');
  const sky = g.createLinearGradient(0, 0, 0, 128);
  sky.addColorStop(0.00, '#ffffff');
  sky.addColorStop(0.40, '#f0f4f8');
  sky.addColorStop(0.52, '#ccd1d8');
  sky.addColorStop(0.72, '#9ba1a9');
  sky.addColorStop(1.00, '#71767d');
  g.fillStyle = sky; g.fillRect(0, 0, 256, 128);
  const t = new THREE.CanvasTexture(c);
  t.mapping = THREE.EquirectangularReflectionMapping;
  t.colorSpace = THREE.SRGBColorSpace;
  const pm = new THREE.PMREMGenerator(renderer);
  const env = pm.fromEquirectangular(t).texture;
  pm.dispose(); t.dispose();
  return env;
}
scene.environment = makeEnv(renderer);
scene.environmentIntensity = 1.0;

const hemi = new THREE.HemisphereLight(0xffffff, 0xd9dbe0, 1.15);
scene.add(hemi);
const sun = new THREE.DirectionalLight(0xffffff, 2.4);
sun.position.set(-7, 12, 6);
scene.add(sun);

// Model conventions, read off the GLB: front of the car is -z, +x is its right side,
// wheel bottoms sit at y=0, wheelbase 1.331 m, body centre at (-0.811, 0, -1.6405).
// Physics car: wheelbase 2.57 m, faces +x, origin on the ground between the axles.
const SHELL_S = 2.57 / 1.331;
const MODEL_CENTER = new THREE.Vector3(-0.811, 0, -1.6405);
const SHELL_YAW = -Math.PI / 2;
const WHEEL_NAMES = ['wheel_FL', 'wheel_FR', 'wheel_RL', 'wheel_RR'];
const shell = new THREE.Group();
shell.rotation.y = SHELL_YAW;
shell.scale.setScalar(SHELL_S);
car.add(shell);
const wheelPivots = [];

function placeholderShell() {
  const bodyMat = new THREE.MeshStandardMaterial({ color: 0xb51f24, roughness: 0.42, metalness: 0.12 });
  const body = new THREE.Mesh(new THREE.BoxGeometry(4.32, 0.80, 1.66), bodyMat);
  body.position.y = 0.60;
  car.add(body);
  const cabin = new THREE.Mesh(new THREE.BoxGeometry(2.0, 0.52, 1.46),
    new THREE.MeshStandardMaterial({ color: 0x2b2e34, roughness: 0.3, metalness: 0.2 }));
  cabin.position.set(-0.25, 1.18, 0);
  car.add(cabin);
  const wheelGeo = new THREE.CylinderGeometry(0.31, 0.31, 0.23, 18);
  wheelGeo.rotateX(Math.PI / 2);
  const wheelMat = new THREE.MeshStandardMaterial({ color: 0x15161a, roughness: 0.9 });
  const POS = [[1.28, 0.775], [1.28, -0.775], [-1.29, 0.775], [-1.29, -0.775]];
  POS.forEach(([lx, ly], idx) => {
    const w = new THREE.Mesh(wheelGeo, wheelMat);
    w.position.set(lx, 0.31, ly);
    car.add(w);
    wheelPivots.push({ idx, pivot: w, box: true });
  });
}

loadGLB('./car.glb', gltf => {
  const model = gltf.scene;
  model.position.copy(MODEL_CENTER).negate();
  shell.add(model);
  car.updateMatrixWorld(true);
  shell.updateMatrixWorld(true);
  model.traverse(o => {
    if (!o.isMesh) return;
    o.frustumCulled = false;
    if (o.material) { o.material.envMapIntensity = 0.85; o.material.needsUpdate = true; }
  });
  // Wheels stay exactly where the model puts them. Each wheel node's origin is
  // already its own centre, so rotating the node spins the wheel in place; the old
  // re-pivot moved and rescaled them and pushed the tyres outside the arches.
  WHEEL_NAMES.forEach((nm, idx) => {
    const g = model.getObjectByName(nm);
    if (!g) return;
    g.rotation.order = 'YXZ';
    wheelPivots.push({
      idx, node: g,
      x0: g.rotation.x, y0: g.rotation.y, z0: g.rotation.z,
    });
  });
  window.__carReady = true;
  warpNow();
}, undefined, err => {
  console.error('car.glb failed, falling back to the placeholder body', err);
  placeholderShell();
  window.__carReady = 'placeholder';
  warpNow();
});


const smoke = new Smoke(spawnFrame);   // particles live in the same frame as the car

// ---- input: left thumb steers on a round pad, right thumb works the pedals
const input = { throttle: 0, brake: 0, steer: 0, handbrake: 0 };
const keys = new Set();
addEventListener('keydown', e => { keys.add(e.key.toLowerCase()); if (e.key === ' ') e.preventDefault(); });
addEventListener('keyup', e => keys.delete(e.key.toLowerCase()));

function press(id, onDown, onUp) {
  const el = document.getElementById(id);
  const down = e => { e.preventDefault(); el.classList.add('on'); try { el.setPointerCapture(e.pointerId); } catch (_) {} onDown(); };
  const up = e => { e.preventDefault(); el.classList.remove('on'); onUp(); };
  el.addEventListener('pointerdown', down);
  el.addEventListener('pointerup', up);
  el.addEventListener('pointercancel', up);
  el.addEventListener('pointerleave', up);
}
let gasDown = false, brakeDown = false, hbDown = false;
press('gas', () => gasDown = true, () => gasDown = false);
press('brake', () => brakeDown = true, () => brakeDown = false);
press('hb', () => hbDown = true, () => hbDown = false);

// Steering. One rule: thumb left means wheels left. In this physics a positive
// steer input turns the car left, so left is +1 here and the pad's x delta is
// negated on the way in.
// The pad captures its own touch, and the whole left half of the screen works as a
// fallback (drag relative to where the thumb landed), so the pad never fights
// another handler.
const pad = document.getElementById('steerpad');
const knob = document.getElementById('knob');
let steerTarget = 0, steerPointer = null, steerX0 = 0, steerMode = 'pad';
const PAD_LOCK_PX = 0.40;   // fraction of the pad width that means full lock

function lockFromPad(e) {
  const r = pad.getBoundingClientRect();
  const dx = (e.clientX - (r.left + r.width / 2)) / (r.width * PAD_LOCK_PX);
  return Math.max(-1, Math.min(1, dx));
}

function setSteer(lock) {          // lock: +1 = thumb right
  steerTarget = -lock;             // physics sign: + is left
  knob.style.transform = `translateX(${Math.round(lock * 26)}px)`;
}

function steerBegin(e) {
  if (steerPointer !== null) return;
  const r = pad.getBoundingClientRect();
  const inPad = e.clientX >= r.left - 30 && e.clientX <= r.right + 30 &&
                e.clientY >= r.top - 30 && e.clientY <= r.bottom + 30;
  const leftHalf = e.clientX < innerWidth * 0.5 && e.clientY > innerHeight * 0.22;
  if (!inPad && !leftHalf) return;
  steerPointer = e.pointerId;
  steerX0 = e.clientX;
  steerMode = inPad ? 'pad' : 'drag';
  if (inPad) setSteer(lockFromPad(e));
  else setSteer(0);
  e.preventDefault();
}

function steerMove(e) {
  if (e.pointerId !== steerPointer) return;
  if (steerMode === 'pad') setSteer(lockFromPad(e));
  else setSteer(Math.max(-1, Math.min(1, (e.clientX - steerX0) / 110)));
  e.preventDefault();
}

function steerEnd(e) {
  if (e.pointerId !== steerPointer) return;
  steerPointer = null;
  setSteer(0);
}

// pointer events, plus a touch fallback for older WebKit
pad.addEventListener('pointerdown', steerBegin, { passive: false });
addEventListener('pointerdown', steerBegin, { passive: false });
addEventListener('pointermove', steerMove, { passive: false });
addEventListener('pointerup', steerEnd);
addEventListener('pointercancel', steerEnd);
window.__steer = () => ({ target: steerTarget, applied: input.steer, pointer: steerPointer, mode: steerMode });

// pause button, top right
let paused = false;
let miniTick = 0;
const pauseEl = document.getElementById('pause');
pauseEl.addEventListener('pointerdown', e => {
  e.preventDefault();
  paused = !paused;
  pauseEl.classList.toggle('on', paused);
});
document.addEventListener('visibilitychange', () => { if (document.hidden) { paused = true; pauseEl.classList.add('on'); } });

// ---- demo mode: ?auto=1 drives the car from a script so a headless browser can
// screenshot the same run the clip is rendered from.
const AUTO = Q.get('auto') === '1' || Q.get('burnout') === '1';
const BURNOUT_DEMO = Q.get('burnout') === '1';
const PAUSE = Q.get('pause') === '1';
const OFFLINE = Q.get('offline') === '1';   // frame-by-frame capture: no rAF loop   // freeze the sim once WARP seconds of driving are done
let autoT = 0;
function autoInput(t, beta) {
  if (BURNOUT_DEMO) return { throttle: 1, brake: 1, steer: 0, handbrake: 0 };
  // launch, then a corner, then the handbrake, then countersteer
  if (t < 3.0) return { throttle: 1, brake: 0, steer: 0, handbrake: 0 };
  if (t < 4.6) return { throttle: 1, brake: 0, steer: Math.min(0.65, (t - 3.0) * 0.4), handbrake: 0 };
  if (t < 5.8) return { throttle: 0.35, brake: 0, steer: 0.65, handbrake: 1 };
  const counter = Math.max(-1, Math.min(1, 0.55 * beta / 25));
  return { throttle: 0.55, brake: 0, steer: counter, handbrake: 0 };
}

// ---- simulation
const carSim = new Car('drift');
const STEP = 1 / 1000;
const MAX_SUBSTEPS = 600;   // never lose sim time when a frame is slow: 0.6 s of sim per frame
let acc = 0;
let last = performance.now();
let fpsT = 0, fpsN = 0, fpsShown = 0;

const spdEl = document.getElementById('spd');
const subEl = document.getElementById('sub');
const fpsEl = document.getElementById('fps');

function resize() {
  renderer.setSize(innerWidth, innerHeight, false);
  camera.aspect = innerWidth / innerHeight;
  camera.updateProjectionMatrix();
}
addEventListener('resize', resize);
resize();

const camPos = new THREE.Vector3(0, 2.2, 7);

// ---- camera modes: chase (default) and a free orbit he can drag to inspect the car
let camMode = 'chase';
const orbit = { yaw: 3.75, pitch: 0.32, dist: 9.0 };
const camEl = document.getElementById('cam');
camEl.addEventListener('pointerdown', e => {
  e.preventDefault();
  camMode = camMode === 'chase' ? 'orbit' : 'chase';
  camEl.classList.toggle('on', camMode === 'orbit');
  if (camMode === 'orbit') {
    // start the orbit where the chase camera is looking from, so the switch is not a jump
    orbit.yaw = 3.75; orbit.pitch = 0.32; orbit.dist = 9.0;
  }
});
let orbPointer = null, orbX = 0, orbY = 0;
canvas.addEventListener('pointerdown', e => {
  if (camMode !== 'orbit') return;
  orbPointer = e.pointerId; orbX = e.clientX; orbY = e.clientY;
  try { canvas.setPointerCapture(e.pointerId); } catch (_) {}
});
canvas.addEventListener('pointermove', e => {
  if (e.pointerId !== orbPointer) return;
  orbit.yaw -= (e.clientX - orbX) * 0.008;
  orbit.pitch = Math.max(-0.15, Math.min(1.15, orbit.pitch + (e.clientY - orbY) * 0.006));
  orbX = e.clientX; orbY = e.clientY;
});
const endOrbit = e => { if (e.pointerId === orbPointer) orbPointer = null; };
canvas.addEventListener('pointerup', endOrbit);
canvas.addEventListener('pointercancel', endOrbit);
canvas.addEventListener('wheel', e => {
  if (camMode !== 'orbit') return;
  orbit.dist = Math.max(4, Math.min(22, orbit.dist + Math.sign(e.deltaY) * 0.8));
}, { passive: true });
const camLook = new THREE.Vector3();

let prevX = 0, prevY = 0;

function tick(dt) {
  if (paused) return;
  if (AUTO && (!window.__carReady || !mapInfo.ready)) return;            // do not burn the scripted run while the mesh loads
  if (AUTO && PAUSE && autoT >= WARP_AT) return;
  acc += dt;
  let n = 0;
  while (acc >= STEP && n < MAX_SUBSTEPS) {
    if (AUTO) {
      const a = autoInput(autoT, carSim.state().beta);
      carSim.step(a.throttle, a.brake, a.steer, STEP, a.handbrake);
      autoT += STEP;
    } else {
      carSim.step(input.throttle, input.brake, input.steer, STEP, input.handbrake);
    }
    acc -= STEP;
    n++;
  }
  if (n === MAX_SUBSTEPS) acc = 0;
  smoke.update(carSim, dt, AUTO ? (autoT < 5.8 ? 1 : 0.55) : input.throttle);

  // collision from the map's own buildings layer: a 2 m occupancy grid built from
  // the mesh triangles. Hitting a blocked cell puts the car back and bleeds speed.
  if (COLL.grid && COLLISION_ON) {
    const wp = spawnFrame.localToWorld(new THREE.Vector3(carSim.x, 0, -carSim.y));
    const wasBlocked = blockedAt(spawnFrame.localToWorld(new THREE.Vector3(prevX, 0, -prevY)).x,
                                 spawnFrame.localToWorld(new THREE.Vector3(prevX, 0, -prevY)).z);
    // only refuse to ENTER a blocked cell. If the car is already inside one (a bad
    // spawn or a conservative grid cell), let it drive out instead of pinning it.
    if (blockedAt(wp.x, wp.z) && !wasBlocked) {
      carSim.x = prevX; carSim.y = prevY;
      carSim.u *= 0.25; carSim.v *= 0.25; carSim.r *= 0.5;
    } else { prevX = carSim.x; prevY = carSim.y; }
  }
}

function warpNow() {
  if (!(WARP > 0)) return;
  const chunk = 1 / 60;
  for (let i = 0; i < Math.round(WARP / chunk); i++) tick(chunk);
}

function frame(now) {
  const dt = Math.min(0.25, (now - last) / 1000);
  last = now;

  // keyboard fallback for desktop testing
  input.throttle = (gasDown || keys.has('w') || keys.has('arrowup')) ? 1 : 0;
  input.brake = (brakeDown || keys.has('s') || keys.has('arrowdown')) ? 1 : 0;
  input.handbrake = (hbDown || keys.has(' ')) ? 1 : 0;
  if (keys.has('a') || keys.has('arrowleft')) steerTarget = 1;      // left is +1
  if (keys.has('d') || keys.has('arrowright')) steerTarget = -1;
  input.steer += (steerTarget - input.steer) * Math.min(1, dt * 14);

  tick(dt);

  const s = carSim.state();

  // car -> world: physics y maps to three -z, psi is CCW in the physics plane
  car.position.set(s.x, s.heave, -s.y);
  car.rotation.set(0, s.psi, 0);
  // body attitude rides on the sprung mass
  car.rotation.z = s.roll;
  car.rotation.x = -s.pitch;
  // The model's wheel nodes are left alone. Spinning them rotated geometry that is
  // not centred on the node origin and dragged body panels with it, which is what
  // Ahmed saw. The physics still steers and spins the wheels; only the visual
  // rotation is off until the wheel geometry is isolated properly.
  for (const w of wheelPivots) {
    if (w.box) { w.pivot.rotation.set(-s.spin[w.idx], 0, 0); if (w.idx < 2) w.pivot.rotation.y = s.steerAngle; }
  }

  // chase camera: low, behind, and it looks where the car is going
  if (camMode === 'orbit') {
    const c = new THREE.Vector3(); car.getWorldPosition(c);
    // plain orbit: his thumb decides the angle. No automatic pull-in, because that
    // moved the camera in ways he did not ask for while he was inspecting.
    // if that angle would put the camera inside a building, pull it straight in
    // along the same line, so the view only gets closer, never jumps to a new angle
    let d = orbit.dist;
    const pitch = orbit.pitch;
    for (let k = 0; k < 8; k++) {
      const px = c.x + Math.cos(pitch) * Math.sin(orbit.yaw) * d;
      const pz = c.z + Math.cos(pitch) * Math.cos(orbit.yaw) * d;
      if (!blockedAt(px, pz)) break;
      d = Math.max(4.0, d * 0.85);
      if (d === 4.0) break;
    }
    camera.position.set(
      c.x + Math.cos(pitch) * Math.sin(orbit.yaw) * d,
      c.y + 0.75 + Math.sin(pitch) * d,
      c.z + Math.cos(pitch) * Math.cos(orbit.yaw) * d);
    camera.lookAt(c.x, c.y + 0.65, c.z);
    camPos.copy(camera.position);
  } else {
    const back = 7.8, high = 2.55;
    const cx = s.x - Math.cos(s.psi) * back;
    const cy = s.y - Math.sin(s.psi) * back;
    const want = spawnFrame.localToWorld(new THREE.Vector3(cx, high, -cy));
    camPos.lerp(want, Math.min(1, dt * 5.5));
    camera.position.copy(camPos);
    camLook.copy(spawnFrame.localToWorld(new THREE.Vector3(
      s.x + Math.cos(s.psi) * 2.6, 0.70, -(s.y + Math.sin(s.psi) * 2.6))));
    camera.lookAt(camLook);
  }

  renderer.render(scene, camera);

  fpsT += dt; fpsN++;
  if (fpsT > 0.4) {
    fpsShown = Math.round(fpsN / fpsT);
    fpsEl.textContent = fpsShown + ' fps';
    fpsT = 0; fpsN = 0;
  }
  if ((miniTick = (miniTick + 1) % 30) === 0) {          // the minimap does not need 60 Hz
    const fwd = new THREE.Vector3(1, 0, 0).applyQuaternion(car.getWorldQuaternion(new THREE.Quaternion()));
    drawMinimap(car.position.x, car.position.z, Math.atan2(fwd.x, -fwd.z));
  }
  spdEl.innerHTML = Math.round(s.speed * 3.6) + '<span>km/h</span>';
  subEl.textContent = `roll ${s.rollDeg.toFixed(1)}\u00b0 \u00b7 slip ${s.beta.toFixed(0)}\u00b0 \u00b7 ${(s.ay / 9.81).toFixed(2)} g`;

  requestAnimationFrame(frame);
}

// ?warp=6 fast-forwards six seconds of driving before the first frame, so a
// headless browser can screenshot a moment that takes six seconds to reach
const WARP = parseFloat(Q.get('warp') || '0');
const WARP_AT = WARP;
warpNow();

document.getElementById('msg').textContent = '';

// frame-by-frame capture hook: advance one fixed frame, render, return.
window.__stepFrame = (dtms = 50) => {
  const dt = Math.min(0.25, dtms / 1000);
  input.throttle = (gasDown || keys.has('w') || keys.has('arrowup')) ? 1 : 0;
  input.brake = (brakeDown || keys.has('s') || keys.has('arrowdown')) ? 1 : 0;
  input.handbrake = (hbDown || keys.has(' ')) ? 1 : 0;
  if (keys.has('a') || keys.has('arrowleft')) steerTarget = 1;      // left is +1
  if (keys.has('d') || keys.has('arrowright')) steerTarget = -1;
  input.steer += (steerTarget - input.steer) * Math.min(1, dt * 14);
  tick(dt);
  const s = carSim.state();
  car.position.set(s.x, s.heave, -s.y);
  car.rotation.set(0, s.psi, 0);
  car.rotation.z = s.roll;
  car.rotation.x = -s.pitch;
  // The model's wheel nodes are left alone. Spinning them rotated geometry that is
  // not centred on the node origin and dragged body panels with it, which is what
  // Ahmed saw. The physics still steers and spins the wheels; only the visual
  // rotation is off until the wheel geometry is isolated properly.
  for (const w of wheelPivots) {
    if (w.box) { w.pivot.rotation.set(-s.spin[w.idx], 0, 0); if (w.idx < 2) w.pivot.rotation.y = s.steerAngle; }
  }
  const back = 7.8, high = 2.55;
  const cx = s.x - Math.cos(s.psi) * back, cy = s.y - Math.sin(s.psi) * back;
  camPos.lerp(spawnFrame.localToWorld(new THREE.Vector3(cx, high, -cy)), Math.min(1, dt * 5.5));
  camera.position.copy(camPos);
  camLook.copy(spawnFrame.localToWorld(new THREE.Vector3(s.x + Math.cos(s.psi) * 2.6, 0.70, -(s.y + Math.sin(s.psi) * 2.6))));
  camera.lookAt(camLook);
  renderer.render(scene, camera);
  drawMinimap(car.position.x, car.position.z, 0);
  spdEl.innerHTML = Math.round(s.speed * 3.6) + '<span>km/h</span>';
  subEl.textContent = `roll ${s.rollDeg.toFixed(1)}\u00b0 \u00b7 slip ${s.beta.toFixed(0)}\u00b0 \u00b7 ${(s.ay / 9.81).toFixed(2)} g`;
  return { speed: +s.speed.toFixed(2), burnout: !!s.burnout };
};

if (!OFFLINE) requestAnimationFrame(frame);

// exposed for the frame-rate probe
window.__drift = { carSim, smoke, get fps() { return fpsShown; } };
window.__input = input;
window.__car = car;
window.__Box3 = THREE.Box3; window.__Vec3 = THREE.Vector3; window.__THREE = THREE;
window.__wheels = () => wheelPivots.map(w => {
  const b = new THREE.Box3().setFromObject(w.node);
  const s = b.getSize(new THREE.Vector3());
  return { name: w.node.name, size: [+s.x.toFixed(2), +s.y.toFixed(2), +s.z.toFixed(2)], children: w.node.children.map(c => c.name) };
});
window.__cam = () => ({ mode: camMode, orbit });
window.__wheelInfo = () => wheelPivots.map(w => w.box ? { name: "placeholder" } : { name: w.node.name, x0: +w.x0.toFixed(3), y0: +w.y0.toFixed(3), z0: +w.z0.toFixed(3), curX: +w.node.rotation.x.toFixed(3), spin: +carSim.spin[w.idx].toFixed(3) });
