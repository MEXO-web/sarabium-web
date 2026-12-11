// Playable drift demo — three.js runtime.
// Physics: fixed 1 kHz step, ported from the Python sim (src/physics.js).
// Numbers come from the handling profile in src/profiles.js.

import * as THREE from '../vendor/three.module.js';
import { Car } from './physics.js';
import { Smoke } from './smoke.js';
import { GLTFLoader } from '../vendor/GLTFLoader.js';
import { applyLook } from './look.js';
import { createAudio } from './audio.js';

// ---- asset loading. The two GLBs are shipped gzipped beside the plain file:
// GitHub Pages will not compress a .glb for us, and 26.6 MB uncompressed is the
// whole load problem. Fetch the .gz, inflate it with DecompressionStream, and
// fall back to the plain file if the browser or the file is not there.
async function fetchMaybeGz(url) {
  try {
    if (typeof DecompressionStream === 'function') {
      const r = await fetch(url + '.gz', { cache: 'force-cache' });
      if (r.ok) return await new Response(r.body.pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
    }
  } catch (e) { /* no .gz or no DecompressionStream: take the plain file */ }
  const r = await fetch(url, { cache: 'force-cache' });
  if (!r.ok) throw new Error(url + ' ' + r.status);
  return r.arrayBuffer();
}
async function loadGLB(url, onLoad, onError) {
  const buf = await fetchMaybeGz(url);
  new GLTFLoader().parse(buf, '', onLoad, onError || (e => console.error('glb parse', url, e)));
}


const Q = new URLSearchParams(location.search);

const canvas = document.getElementById('view');

// ---- audio. Silent until the first gesture: iOS will not start an AudioContext without
// one, so the context is created inside the handler, not at load. Buses and the engine
// crossfade live in ./audio.js; the files are Abdelrahman's pack under ./audio/.
const audio = createAudio({ base: './audio/' });
for (const evName of ['pointerdown', 'touchstart', 'keydown']) {
  window.addEventListener(evName, () => { audio.unlock(); }, { once: true, passive: true });
}
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.setClearColor(0xf2f2f0, 1);
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.0;

const scene = new THREE.Scene();
scene.fog = new THREE.Fog(0xf2f2f0, 70, 190);
const camera = new THREE.PerspectiveCamera(60, 1, 0.1, 400);

// ---- spawn frame: physics runs in its own local frame; this places that frame
// at the map's spawn point on the map's heading. bearing 55.2 deg from north (-Z).
// Back on the map's own spawn point now that the colliders are the export's
// footprints: the nearest footprint edge is 3.34 m away, so every body circle
// clears it by 2.39 m and a reset no longer shoves the car.
// Spawn moved 24 m up the street (map side's measurement, verified here against the
// live footprint set: clearance to the nearest building goes 3.69 m -> 6.09 m, which
// lets the orbit camera hold its full 9 m instead of pulling in to 5.25 m).
const SPAWN = { x: 977.2, z: -983.5, bearing: 55.2 };
const SPAWN_YAW = (90 - SPAWN.bearing) * Math.PI / 180;   // local +x -> that bearing
const spawnFrame = new THREE.Group();
spawnFrame.position.set(SPAWN.x, 0, SPAWN.z);
spawnFrame.rotation.y = SPAWN_YAW;
scene.add(spawnFrame);

// ---- building colliders. The city is one merged mesh with no per-building nodes,
// so the footprints were pulled out of it offline from the roof faces
// (tools/roofcolliders.py): one rotated rectangle per building, shrunk until no
// rectangle covers a road triangle. They are converted into the physics local frame
// once at load, so the per-frame test is a 2-D box check with no matrix work.
const COLL = { rects: [], cell: 40, hash: new Map(), ready: false, count: 0,
               minX: -64, minZ: -2052, cellGrid: 2.0, nx: 0, nz: 0, grid: null };
const COLLISION_ON = Q.get('coll') !== '0';
const BODY_PTS = [[1.30, 0], [0, 0], [-1.30, 0]];   // front, middle, rear circles
const BODY_RAD = 0.95;

function collLocalise() {
  // world -> physics local, the exact inverse of
  //   wx = SX + x*cos - y*sin ,  wz = SZ - x*sin - y*cos
  const c = Math.cos(SPAWN_YAW), s = Math.sin(SPAWN_YAW);
  const out = [];
  for (const r of COLL.rects) {
    const ca = Math.cos(r.a), sa = Math.sin(r.a);
    const pts = [];
    for (const [sx, sz] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
      const wx = r.x + sx * r.hw * ca - sz * r.hd * sa;
      const wz = r.z + sx * r.hw * sa + sz * r.hd * ca;
      const dx = wx - SPAWN.x, dz = wz - SPAWN.z;
      pts.push([dx * c - dz * s, -dx * s - dz * c]);
    }
    let ux = pts[1][0] - pts[0][0], uy = pts[1][1] - pts[0][1];
    let vx = pts[3][0] - pts[0][0], vy = pts[3][1] - pts[0][1];
    const hu = Math.hypot(ux, uy) / 2, hv = Math.hypot(vx, vy) / 2;
    if (hu < 0.6 || hv < 0.6) continue;
    ux /= 2 * hu; uy /= 2 * hu; vx /= 2 * hv; vy /= 2 * hv;
    out.push({ cx: (pts[0][0] + pts[2][0]) / 2, cy: (pts[0][1] + pts[2][1]) / 2,
               ux, uy, hu, vx, vy, hv, h: r.h, reach: Math.hypot(hu, hv) });
  }
  COLL.rects = out;
  COLL.hash.clear();
  for (const L of out) {
    const i0 = Math.floor((L.cx - L.reach) / COLL.cell), i1 = Math.floor((L.cx + L.reach) / COLL.cell);
    const j0 = Math.floor((L.cy - L.reach) / COLL.cell), j1 = Math.floor((L.cy + L.reach) / COLL.cell);
    for (let i = i0; i <= i1; i++) for (let j = j0; j <= j1; j++) {
      const k = i * 100000 + j;
      let a = COLL.hash.get(k); if (!a) COLL.hash.set(k, a = []);
      a.push(L);
    }
  }
  COLL.ready = true; COLL.count = out.length;
}

const _hit = { found: false, nx: 0, ny: 0, pen: 0 };
function nearestBlock(px, py, rad) {
  _hit.found = false;
  const a = COLL.hash.get(Math.floor(px / COLL.cell) * 100000 + Math.floor(py / COLL.cell));
  if (!a) return _hit;
  let best = 0;
  for (const L of a) {
    const dx = px - L.cx, dy = py - L.cy;
    const A = dx * L.ux + dy * L.uy, B = dx * L.vx + dy * L.vy;
    const inside = Math.abs(A) <= L.hu && Math.abs(B) <= L.hv;
    const qa = Math.max(-L.hu, Math.min(L.hu, A)), qb = Math.max(-L.hv, Math.min(L.hv, B));
    const ex = dx - (qa * L.ux + qb * L.vx), ey = dy - (qa * L.uy + qb * L.vy);
    const d2 = ex * ex + ey * ey;
    let pen, nx, ny;
    if (inside) {
      const pa = L.hu - Math.abs(A) + rad, pb = L.hv - Math.abs(B) + rad;
      if (pa < pb) { pen = pa; const s = A >= 0 ? 1 : -1; nx = L.ux * s; ny = L.uy * s; }
      else { pen = pb; const s = B >= 0 ? 1 : -1; nx = L.vx * s; ny = L.vy * s; }
    } else {
      if (d2 > rad * rad) continue;
      const d = Math.sqrt(d2) || 1e-6;
      pen = rad - d; nx = ex / d; ny = ey / d;
    }
    if (pen > best) { best = pen; _hit.found = true; _hit.pen = pen; _hit.nx = nx; _hit.ny = ny; }
  }
  return _hit;
}

// ---- polygon colliders. Same idea as the rectangles, but the obstacle is the
// building's own footprint polygon from the export. Enabled by colliders_polys.json;
// when that file is absent the rectangles above are used instead. One data swap,
// same code path, same response.
const POLY = { list: [], hash: new Map(), cell: 40, ready: false, count: 0 };

function polyLocalise(polys) {
  const c = Math.cos(SPAWN_YAW), s = Math.sin(SPAWN_YAW);
  const out = [];
  for (const p of polys) {
    const ring = [];
    for (let i = 0; i < p.poly.length; i += 2) {
      const wx = p.poly[i], wz = p.poly[i + 1];
      const dx = wx - SPAWN.x, dz = wz - SPAWN.z;
      ring.push([dx * c - dz * s, -dx * s - dz * c]);
    }
    if (ring.length < 3) continue;
    let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9;
    for (const [x, y] of ring) { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }
    out.push({ ring, x0, x1, y0, y1, h: p.h || 0 });
  }
  POLY.list = out; POLY.hash.clear();
  for (const L of out) {
    const i0 = Math.floor(L.x0 / POLY.cell), i1 = Math.floor(L.x1 / POLY.cell);
    const j0 = Math.floor(L.y0 / POLY.cell), j1 = Math.floor(L.y1 / POLY.cell);
    for (let i = i0; i <= i1; i++) for (let j = j0; j <= j1; j++) {
      const k = i * 100000 + j;
      let a = POLY.hash.get(k); if (!a) POLY.hash.set(k, a = []);
      a.push(L);
    }
  }
  POLY.ready = true; POLY.count = out.length;
}

const _phit = { found: false, nx: 0, ny: 0, pen: 0 };
function nearestPolyBlock(px, py, rad) {
  _phit.found = false;
  const a = POLY.hash.get(Math.floor(px / POLY.cell) * 100000 + Math.floor(py / POLY.cell));
  if (!a) return _phit;
  let best = 0;
  for (const L of a) {
    if (px < L.x0 - rad || px > L.x1 + rad || py < L.y0 - rad || py > L.y1 + rad) continue;
    const r = L.ring, n = r.length;
    let inside = false;
    for (let i = 0, j = n - 1; i < n; j = i++) {
      if ((r[i][1] > py) !== (r[j][1] > py) &&
          px < (r[j][0] - r[i][0]) * (py - r[i][1]) / (r[j][1] - r[i][1]) + r[i][0]) inside = !inside;
    }
    let bd = 1e18, bx = 0, by = 0;
    for (let i = 0, j = n - 1; i < n; j = i++) {
      const ax = r[j][0], ay = r[j][1], bx2 = r[i][0], by2 = r[i][1];
      const ex = bx2 - ax, ey = by2 - ay;
      const t = Math.max(0, Math.min(1, ((px - ax) * ex + (py - ay) * ey) / (ex * ex + ey * ey || 1e-9)));
      const qx = ax + ex * t, qy = ay + ey * t;
      const d2 = (px - qx) * (px - qx) + (py - qy) * (py - qy);
      if (d2 < bd) { bd = d2; bx = qx; by = qy; }
    }
    let pen, nx, ny;
    if (inside) {
      // push OUT: the nearest boundary point is the way out, so the normal runs
      // from the point towards that boundary point, not away from it.
      const d = Math.sqrt(bd) || 1e-6;
      pen = rad + d; nx = (bx - px) / d; ny = (by - py) / d;
    } else {
      if (bd > rad * rad) continue;
      const d = Math.sqrt(bd) || 1e-6;
      pen = rad - d; nx = (px - bx) / d; ny = (py - by) / d;
    }
    if (pen > best) { best = pen; _phit.found = true; _phit.pen = pen; _phit.nx = nx; _phit.ny = ny; }
  }
  return _phit;
}

// ---- reset: put the car back on the spawn frame, standing still, and snap the
// camera instead of letting it fly across the map.
let camSnap = false;
let msgT = 0;
function flash(t) {
  const el = document.getElementById('msg');
  if (!el) return;
  el.textContent = t; el.style.opacity = '1'; msgT = performance.now();
}
function resetCar() {
  carSim.reset();
  prevX = 0; prevY = 0;
  camSnap = true;
  // drop every held input as well: a touch that never got its touchend (the pedal a
  // thumb was on when the reset was tapped) would otherwise keep the brake or the
  // handbrake down, and the car would sit at the spawn unable to move.
  keys.clear();
  gasDown = false; brakeDown = false; hbDown = false;
  steerTarget = 0; steerPointer = null;
  input.throttle = 0; input.brake = 0; input.steer = 0; input.handbrake = false;
  // and put the view behind the car in every camera mode. In orbit the camera keeps
  // whatever angle the thumb left it at, so after a reset the car came back while the
  // view stayed where the wall was - which reads as "it stopped but did not return".
  const s0 = carSim.state();
  // straight behind the car. The orbit camera works in world coordinates while psi is
  // in the physics frame, so the spawn frame's yaw belongs in here: without it the view
  // lands 34.8 degrees off the car's tail, which is what it was doing.
  orbit.yaw = SPAWN_YAW + s0.psi - Math.PI / 2;
  orbit.pitch = 0.32; orbit.dist = 9.0;
  flash('reset');
}

// ---- the real street (sarabium_web.glb, 7.8 MB, flat shaded, vertex colours)
// The old 2 m occupancy grid is gone: it rasterised every building triangle's
// bounding box, so a long building marked road cells blocked and pinned the car.
// The colliders above are the replacement. buildGrid is kept only for the road
// layer, which the minimap draws.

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
  fetchMaybeGz('./colliders.json').then(buf => {
    const text = new TextDecoder().decode(new Uint8Array(buf));
    COLL.rects = JSON.parse(text);
    collLocalise();
    mapInfo.colliders = COLL.count;
    bakeMinimap();
  }).catch(e => { console.error('colliders.json failed', e); mapInfo.colliders = -1; });
  fetchMaybeGz('./colliders_polys.json').then(buf => {
    const polys = JSON.parse(new TextDecoder().decode(new Uint8Array(buf)));
    polyLocalise(polys);
    mapInfo.polygons = POLY.count;
    MINI.polys = polys;          // world space, for the minimap's building layer
    bakeMinimap();
  }).catch(() => { mapInfo.polygons = 0; });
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
  if (MINI.polys) {
    g.fillStyle = '#8d9199';
    for (const p of MINI.polys) {
      g.beginPath();
      for (let i = 0; i < p.poly.length; i += 2) {
        const X = (p.poly[i] - COLL.minX) * MINI.px, Z = (p.poly[i + 1] - COLL.minZ) * MINI.px;
        i ? g.lineTo(X, Z) : g.moveTo(X, Z);
      }
      g.closePath(); g.fill();
    }
  } else if (COLL.rects.length) {
    g.fillStyle = '#8d9199';
    for (const r of COLL.rects) {
      const ca = Math.cos(r.a), sa = Math.sin(r.a);
      g.beginPath();
      [[-1, -1], [1, -1], [1, 1], [-1, 1]].forEach(([sx, sz], i) => {
        const wx = r.x + sx * r.hw * ca - sz * r.hd * sa;
        const wz = r.z + sx * r.hw * sa + sz * r.hd * ca;
        const X = (wx - COLL.minX) * MINI.px, Z = (wz - COLL.minZ) * MINI.px;
        i ? g.lineTo(X, Z) : g.moveTo(X, Z);
      });
      g.closePath(); g.fill();
    }
  }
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

// look pass: sky, sun rig, shadow map, materials. Additive and self-contained.
applyLook({ renderer, scene, camera });

// Model conventions, read off the GLB: front of the car is -z, +x is its right side,
// wheel bottoms sit at y=0, wheelbase 1.331 m, body centre at (-0.811, 0, -1.6405).
// Physics car: wheelbase 2.57 m, faces +x, origin on the ground between the axles.
// The model's own wheelbase measures 1.1466 units (front tyre centre at 0.6106, rear at
// -0.5360), not the 1.331 this used to assume, so the car came out 2.214 m between the
// axles against a 2.57 m physics wheelbase. The map and the roads are built at real
// scale, so the car is scaled to the real wheelbase and the physics is left alone.
// Mercedes 190E replacement (mercedes_190e.glb): this model is already in real
// metres, so no wheelbase normalisation is applied. Its own box is 1.939 x 1.334 x
// 4.42 m, which matches the real car, so scaling it by the old factor would have made
// it 9.9 m long.
const SHELL_S = 1.0;
// tyre width multiplier. 1.0 is the model's own 0.219 m; the arch needs the outer
// shoulder inside 0.869 m at full lock, which is 4.7 cm less than the model gives.
const TYRE_NARROW = 0.75;
const WHEEL_MEASURED_AT = 1.931;   // the scale the wheel circles below were measured at
// The 190E's origin is at mid-height and at the front bumper: y runs -0.667..+0.667 and
// z runs 0..-4.42. Negating this centres the length and lifts the tyres to y = 0 so the
// car stands on the road instead of sinking 0.667 m into it.
const MODEL_CENTER = new THREE.Vector3(0, -0.667, -2.21);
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
  // ---- the paint. car.glb ships the body material with a white base colour, metalness 1
  // and roughness 1, and its base colour texture is a grey parts atlas (its mean colour
  // is #8b8482, measured in the page). So the car has no paint colour anywhere: at
  // metalness 1 the whole surface was pure environment reflection, which is where the
  // warm "maroon" came from, and the moment it got a diffuse response the grey underneath
  // showed as silver-white. The colour now comes from an explicit multiplier on that grey
  // texture, so the panel shading and detail survive and the car reads burgundy.
  // The material named "body" is shared by the nine panel meshes AND the four wheel
  // meshes, so the colour goes on a clone that only the panels get; the wheels keep the
  // material they shipped with, and do not turn red with the body.
  const PAINT_PANELS = /^(body_shell|bonnet|boot_lid|bumper_front|bumper_rear|door_FL|door_FR|door_RL|door_RR)/;
  let paint = null;
  model.traverse(o => {
    if (!o.isMesh) return;
    const m = o.material;
    if (!m || m.name !== 'body' || !PAINT_PANELS.test(o.name || '')) return;
    if (!paint) {
      paint = m.clone();
      paint.color.setStyle('#ff3b3b');
      paint.metalness = 0.0;
      paint.roughness = 0.5;
      // No base colour map on the paint. The atlas is a grey parts sheet: on the panels it
      // is what halved the paint and let the sky through (with the map on, the boot lid
      // tops out at red-minus-blue +14 no matter how bright the colour; with it off the
      // same colour reaches +42). Paint that is not metallic is metalness 0 with the
      // colour in the diffuse, and that needs the colour to be the albedo.
      paint.map = null;
      // The metallicRoughness texture is the same grey parts atlas as the colour map, and
      // it was still bound: roughness was 0.5 x the atlas green channel, so it swung from
      // mirror to matte across a panel and the smooth patches caught the sky as grey
      // blotches (measured on the roof: the worst blotch pixel #624242 with green and blue
      // equal, i.e. white mixed in, against #4f191a on the same pixel with these unbound).
      // Metalness 0 makes the metal map inert; both go so nothing in the atlas can touch
      // the paint again.
      paint.roughnessMap = null;
      paint.metalnessMap = null;
      paint.needsUpdate = true;
    }
    o.material = paint;
  });
  // ---- the sky must not paint the car. envMapIntensity is what lets the environment
  // reflection sit on top of the paint: at 1.15 the panels read silver with a red tint in
  // the light patches rather than red. The look pass sets 1.15 on every car material when
  // it tags the car, which happens after this callback, so the body's value is pinned here
  // and re-asserted once per frame if anything else changes it. Body only: the wheels and
  // the glass keep whatever the look pass gives them.
  if (paint) {
    const PINNED_ENV = 0.3;
    const holdPaintEnv = () => {
      if (paint.envMapIntensity !== PINNED_ENV) paint.envMapIntensity = PINNED_ENV;
      requestAnimationFrame(holdPaintEnv);
    };
    paint.envMapIntensity = PINNED_ENV;
    requestAnimationFrame(holdPaintEnv);
  }
  // ---- the 190E ships one split mesh group (Felge002_n) and its body material is already
  // red, so the panel-name match above finds nothing and there is no clone. Pin the
  // environment on the shipped body material anyway: the look pass tags every car material
  // with env 1.15, and at 1.15 the red went silver on car.glb exactly like this.
  if (!paint) {
    let bodyMat = null;
    model.traverse(o => {
      if (!o.isMesh) return;
      const arr = Array.isArray(o.material) ? o.material : [o.material];
      for (const m of arr) if (m && m.name === 'body') bodyMat = m;
    });
    if (bodyMat) {
      const PIN = 0.3;
      const hold = () => { if (bodyMat.envMapIntensity !== PIN) bodyMat.envMapIntensity = PIN; requestAnimationFrame(hold); };
      bodyMat.envMapIntensity = PIN;
      requestAnimationFrame(hold);
    }
  }
  // ---- the 190E ships Glass as alphaMode BLEND; three keeps depthWrite on for a
  // transparent material by default, and with it on the panes read as a solid grey cap over
  // the cabin. Turn depthWrite off so you see the seats through the windscreen.
  model.traverse(o => {
    if (!o.isMesh) return;
    const arr = Array.isArray(o.material) ? o.material : [o.material];
    for (const m of arr) {
      if (!m || m.name !== 'Glass') continue;
      m.transparent = true;
      m.depthWrite = false;
      m.needsUpdate = true;
    }
  });
  // ---- roof panel: a dark glass blank that fills the sunroof-shaped recess pressed into
  // the roof of car.glb. Its own object, a child of the car root, and it touches no vertex
  // of the body: a thin plate that follows the roof skin 1 to 9 mm above it, so nothing
  // pokes up (its highest point is 3.8 mm above the roof's own crown at 1464.9 mm) and the
  // step to the skin at its edge is the 4.6 mm clearance. The Y values are car-local metres
  // measured off the shipped mesh with a downward raycast on a 9x9 grid, smoothed twice, so
  // the plate is smooth and covers the crease. Delete this block and the roof is as shipped.
  const ROOF_PANEL = {
    x0: -0.62, x1: 0.02, z0: -0.34, z1: 0.34, n: 8,
    y: [
      1.428487, 1.433357, 1.437424, 1.441107, 1.442410, 1.435303, 1.424948, 1.418568, 1.417057,
      1.437149, 1.440791, 1.444351, 1.447908, 1.448309, 1.440545, 1.433136, 1.431090, 1.431041,
      1.444094, 1.447592, 1.451154, 1.454702, 1.454371, 1.448050, 1.445367, 1.445068, 1.444765,
      1.451347, 1.454526, 1.457959, 1.461396, 1.461523, 1.458724, 1.457462, 1.456185, 1.454435,
      1.457803, 1.461217, 1.463952, 1.466679, 1.467539, 1.466396, 1.464496, 1.462380, 1.459548,
      1.460485, 1.463536, 1.465815, 1.467783, 1.468632, 1.468315, 1.466695, 1.464361, 1.461034,
      1.458645, 1.461596, 1.464083, 1.466043, 1.466699, 1.466496, 1.464687, 1.461920, 1.458384,
      1.454859, 1.458070, 1.460613, 1.462349, 1.463026, 1.462624, 1.460716, 1.457944, 1.454042,
      1.448617, 1.452044, 1.454445, 1.455849, 1.456821, 1.456424, 1.454689, 1.452152, 1.448116,
    ],
  };
  if (false) {   // disabled for the 190E: the plate's heights were measured off car.glb's
                 // roof (1.418-1.469 m) and the 190E's roof is at 1.334 m, so it would
                 // float above the car. Delete this guard and re-measure to bring it back.
    const n = ROOF_PANEL.n, m = n + 1;
    const verts = [], idx = [];
    for (let i = 0; i < m; i++) {
      for (let j = 0; j < m; j++) {
        verts.push(
          ROOF_PANEL.x0 + (ROOF_PANEL.x1 - ROOF_PANEL.x0) * i / n,
          ROOF_PANEL.y[i * m + j],
          ROOF_PANEL.z0 + (ROOF_PANEL.z1 - ROOF_PANEL.z0) * j / n);
      }
    }
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < n; j++) {
        const a = i * m + j, b = a + m, c = a + 1, dd = b + 1;
        idx.push(a, c, b, c, dd, b);      // wound so the plate faces up
      }
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.Float32BufferAttribute(verts, 3));
    geo.setIndex(idx);
    geo.computeVertexNormals();
    const roofGlass = new THREE.MeshStandardMaterial({
      color: 0x0d1116, metalness: 0.0, roughness: 0.18, envMapIntensity: 0.35,
    });
    roofGlass.name = 'roof_glass';
    const panel = new THREE.Mesh(geo, roofGlass);
    panel.name = 'roof_panel';
    panel.frustumCulled = false;
    car.add(panel);
    // the look pass tags every car material with env 1.15; keep the blank dark
    const holdRoofEnv = () => {
      if (roofGlass.envMapIntensity !== 0.35) roofGlass.envMapIntensity = 0.35;
      requestAnimationFrame(holdRoofEnv);
    };
    requestAnimationFrame(holdRoofEnv);
  }
  // Wheels stay exactly where the model puts them. Each wheel node's origin is
  // already its own centre, so rotating the node spins the wheel in place; the old
  // re-pivot moved and rescaled them and pushed the tyres outside the arches.
  // Each wheel node's origin is not the centre of its own geometry, so rotating the
  // node swings the tyre through the body. Fix the geometry instead: an inner pivot
  // is placed at the bounding-box centre of the wheel's own meshes, in the node's
  // local space, and those meshes are moved under it by minus that centre. Rotating
  // the inner pivot then spins the wheel about its own axis and touches nothing else.
  // Spin the wheel node itself. The geometry re-centre (an inner pivot at the wheel's
  // bounding-box centre) displaced the wheels out of the arches even with the child
  // matrices updated, so it is not in this build: the nodes already sit on their own
  // axles and rotating the node keeps the geometry exactly where it was at load.
  // The wheel nodes' origins are NOT their geometry centres (the meshes are quantised
  // and offset inside the node), so rotating a node swings the tyre through the body.
  // Put a group at each wheel's own world bounding-box centre, hand the node to it with
  // attach() so nothing moves on screen, and spin the group.
  // ---- wheels. Each wheel node holds the tyre AND the body panel over it (the node
  // measures 1.081 m long and 0.791 m tall while its tyre is 0.53 m round), so the
  // geometry is split by triangle centroid: a triangle whose three vertices sit inside
  // the wheel's own circle is the tyre and spins; everything else in the node is body
  // and stays put. The circle centres below were fitted to the rim ring of each wheel
  // (10,879 points on the front ring, 7,680 on the rear) in the car's frame.
  const WHEEL_CIRCLES = {
    wheel_FL: [1.188, 0.263], wheel_FR: [1.188, 0.263],
    wheel_RL: [-1.037, 0.289], wheel_RR: [-1.033, 0.292],
  };
  const K = SHELL_S / WHEEL_MEASURED_AT;
  const WHEEL_R = 0.30 * K;
  WHEEL_NAMES.forEach((nm, idx) => {
    const node = model.getObjectByName(nm);
    if (!node) return;
    node.updateMatrixWorld(true);
    const [cx0, cy0] = WHEEL_CIRCLES[nm];
    const cx = cx0 * K, cy = cy0 * K;
    // the tyres sit 2.1-2.5 cm inside the widest point of the body (+/-0.749 m), so the
    // arch allows 2 cm of outward shift and no more: past that they poke through the
    // bodywork. The rear tyres float 1.9 cm above the ground and come down to it.
    const outZ = (nm === 'wheel_FL' || nm === 'wheel_RL') ? -1 : 1;
    // 2 cm outboard was the arch limit with the full-width tyre. Narrowing the tyre
    // pulls its outer face 2.7 cm inboard on its own, and the last 0.8 cm of overhang at
    // full lock comes from moving the wheel 1.5 cm inboard rather than going thinner.
    const OUT_SHIFT = -0.010;
    const dropY = (nm === 'wheel_RL' || nm === 'wheel_RR') ? 0.019 * K : 0;
    const centreWorld = car.localToWorld(new THREE.Vector3(cx, cy, 0));
    const pivot = new THREE.Group();
    node.parent.add(pivot);
    pivot.position.copy(node.parent.worldToLocal(centreWorld.clone()));
    pivot.updateMatrixWorld(true);
    const toCar = car.matrixWorld.clone().invert();
    const meshes = [];
    node.traverse(o => { if (o.isMesh) meshes.push(o); });
    const spinMeshes = [];
    let tyreCar = null;
    for (const mesh of meshes) {
      const g = mesh.geometry;
      const src = g.index;
      if (!src) continue;
      const pos = g.attributes.position;
      const m = new THREE.Matrix4().multiplyMatrices(toCar, mesh.matrixWorld);
      const v = new THREE.Vector3();
      const spinIdx = [], restIdx = [];
      for (let t = 0; t < src.count; t += 3) {
        let inside = true;
        for (let k = 0; k < 3; k++) {
          v.fromBufferAttribute(pos, src.getX(t + k)).applyMatrix4(m);
          if (Math.hypot(v.x - cx, v.y - cy) > WHEEL_R) { inside = false; break; }
        }
        const dst = inside ? spinIdx : restIdx;
        dst.push(src.getX(t), src.getX(t + 1), src.getX(t + 2));
      }
      if (!spinIdx.length) continue;
      const tg = new THREE.BufferGeometry();
      for (const key of Object.keys(g.attributes)) tg.setAttribute(key, g.attributes[key]);
      tg.setIndex(spinIdx);
      tg.computeBoundingSphere();
      const tm = new THREE.Mesh(tg, mesh.material);
      tm.name = nm + '_tyre';
      tm.position.copy(mesh.position); tm.quaternion.copy(mesh.quaternion); tm.scale.copy(mesh.scale);
      tm.frustumCulled = false;
      mesh.parent.add(tm);
      spinMeshes.push(tm);
      g.setIndex(restIdx);
      // ---- narrow the tyre across the car's lateral axis, about its own centre.
      // The tyre is 0.219 m wide and its outer face sits flush with the body at 0.867 m,
      // so at full lock the outer shoulder swings 4.7 cm through the front wing. Width
      // is the only lever that keeps the steering angle and the tyre diameter honest.
      // The position buffer is shared with the body rest mesh, so this writes into a
      // copy; body vertices that the split shares are left where they were drawn.
      {
        const pa = new THREE.BufferAttribute(new Float32Array(pos.array), pos.itemSize, pos.normalized);
        tg.setAttribute('position', pa);
        const used = new Set(spinIdx);
        let cz = 0, cxSum = 0, cySum = 0;
        for (const i of used) { v.fromBufferAttribute(pos, i).applyMatrix4(m); cz += v.z; cxSum += v.x; cySum += v.y; }
        cz /= used.size;
        tyreCar = new THREE.Vector3(cxSum / used.size, cySum / used.size, cz);
        const back = m.clone().invert();
        for (const i of used) {
          v.fromBufferAttribute(pos, i).applyMatrix4(m);
          v.z = cz + (v.z - cz) * TYRE_NARROW;
          v.applyMatrix4(back);
          pa.setXYZ(i, v.x, v.y, v.z);
        }
        pa.needsUpdate = true;
      }
      g.computeBoundingSphere();
    }
    for (const tm of spinMeshes) pivot.attach(tm);
    // ---- put the pivot on the tyre's own centre. It was placed at (cx, cy, 0) - the
    // car's centreline - so the tyre hung 0.74 m out from the axis it turned about, and
    // at full lock it swung 0.26 m fore and aft, out through the arch opening. The
    // comment said "steer about the tyre's own centre"; this makes that true.

    // attach() keeps each tyre exactly where it was drawn, so the shift is applied to
    // the pivot afterwards: the offset is in the car's frame, converted into the
    // model's, and the tyres ride with the pivot.
    if (tyreCar) {
      const centreWorld = car.localToWorld(tyreCar.clone());
      const want = node.parent.worldToLocal(centreWorld);
      const delta = want.clone().sub(pivot.position);
      pivot.position.copy(want);
      for (const tm of spinMeshes) tm.position.sub(delta);
      pivot.updateMatrixWorld(true);
    }
    const zero = node.parent.worldToLocal(car.localToWorld(new THREE.Vector3(0, 0, 0)).clone());
    const moved = node.parent.worldToLocal(car.localToWorld(new THREE.Vector3(0, -dropY, outZ * OUT_SHIFT)).clone());
    pivot.position.add(moved.sub(zero));
    pivot.updateMatrixWorld(true);
    wheelPivots.push({ idx, pivot, spin: true });
    // ---- the wheel well. With the tyre narrowed the arch reads as an empty hole from
    // the side, and at lock the wheel looks like it floats in front of it, which on a
    // phone looks like a missing panel. A dark open tube inside the arch gives the wheel
    // a surface to sit in. A flat disc at the tyre's inner face, not a tube: a tube's
    // lower edge showed as a dark band under the nose from the front, while a disc is
    // edge-on from there and only reads from the side, which is the view he drives in.
    // Unlit on purpose: a wheel well is the darkest thing on a car, and a lit surface
    // there reads as a pale plate behind the tyre instead of as depth.
    const wc = (tyreCar ? tyreCar.clone() : car.worldToLocal(node.parent.localToWorld(pivot.position.clone())));
    const well = new THREE.Mesh(
      new THREE.CircleGeometry(WHEEL_R * 1.06, 20),
      new THREE.MeshBasicMaterial({ color: 0x07080a, side: THREE.DoubleSide }));
    // A CircleGeometry already lies in the XY plane facing +Z, which in the car's frame
    // is exactly the lateral direction the wheel sits in. Rotating it by 90 degrees about
    // Y turned it to face forward instead, so from the side it read as a thin vertical
    // black shard through the wheel. No rotation.
    well.position.set(wc.x, wc.y, wc.z - outZ * 0.16);
    well.name = nm + '_well';
    well.frustumCulled = false;
    car.add(well);
  });
  // ---- the 190E's wheels are welded into the body. car.glb is one node, one mesh and 23
  // material primitives, with no wheel nodes at all, so WHEEL_NAMES above finds nothing
  // and the car slides on locked wheels. Split them out by position instead: the tyre
  // rubber locates the four axle centres, and every triangle whose centroid lies inside
  // one of the four tyre cylinders moves into a pivot group placed at that centre.
  // Material cannot be used to find them, because every wheel material (rubber,
  // Glanzwheel, Metal-Black, Logo1, Cromium, Messing, rot, Weis) is shared by all four
  // corners. Nothing on the body moves: each source mesh keeps its own vertices and its
  // own material, the split only rewrites its index buffer, and each pivot's children are
  // offset by minus the axle centre so the geometry is drawn exactly where it was.
  if (!wheelPivots.length) {
    const RUBBER = /^Car rubber (wheel|Glanzwheel)/;
    // the only materials any part of a wheel uses on this model; a body triangle inside a
    // tyre cylinder (the arch lip) must stay with the body, so the split is limited to these
    const WHEEL_MAT = /^(Metal-Black\.001|Logo1\.001|Logo\.rim center\.001|Cromium\.001|Messing\.001|Car rubber wheel\.001|Car rubber Glanzwheel\.002|rot|Weis)$/;
    const modelInv = new THREE.Matrix4().copy(model.matrixWorld).invert();
    const meshes = [];
    model.traverse(o => { if (o.isMesh && o.geometry) meshes.push(o); });
    const v = new THREE.Vector3();
    const pts = [];
    for (const mesh of meshes) {
      const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
      if (!mats.some(mm => mm && RUBBER.test(mm.name || ''))) continue;
      const pos = mesh.geometry.attributes.position;
      if (!pos) continue;
      const rel = new THREE.Matrix4().multiplyMatrices(modelInv, mesh.matrixWorld);
      for (let i = 0; i < pos.count; i++) { v.fromBufferAttribute(pos, i).applyMatrix4(rel); pts.push(v.x, v.y, v.z); }
    }
    if (pts.length) {
      let mx0 = Infinity, mx1 = -Infinity, mz0 = Infinity, mz1 = -Infinity;
      for (let i = 0; i < pts.length; i += 3) {
        mx0 = Math.min(mx0, pts[i]); mx1 = Math.max(mx1, pts[i]);
        mz0 = Math.min(mz0, pts[i + 2]); mz1 = Math.max(mz1, pts[i + 2]);
      }
      const mcx = (mx0 + mx1) / 2, mcz = (mz0 + mz1) / 2;
      // Index order matches WHEEL_NAMES: the front pair first, because both update loops
      // steer whichever pivots carry idx < 2. The model's front is -z, +x is its right.
      const CORNERS = ['wheel_FL', 'wheel_FR', 'wheel_RL', 'wheel_RR'];
      const axles = CORNERS.map((nm, k) => ({
        idx: k, name: nm, minX: Infinity, maxX: -Infinity, minY: Infinity,
        maxY: -Infinity, minZ: Infinity, maxZ: -Infinity,
      }));
      for (let i = 0; i < pts.length; i += 3) {
        const k = (pts[i + 2] < mcz ? 0 : 2) + (pts[i] > mcx ? 1 : 0);
        const A = axles[k];
        A.minX = Math.min(A.minX, pts[i]); A.maxX = Math.max(A.maxX, pts[i]);
        A.minY = Math.min(A.minY, pts[i + 1]); A.maxY = Math.max(A.maxY, pts[i + 1]);
        A.minZ = Math.min(A.minZ, pts[i + 2]); A.maxZ = Math.max(A.maxZ, pts[i + 2]);
      }
      for (const A of axles) {
        A.cx = (A.minX + A.maxX) / 2; A.cy = (A.minY + A.maxY) / 2; A.cz = (A.minZ + A.maxZ) / 2;
        A.r = (A.maxY - A.minY) / 2; A.hw = (A.maxX - A.minX) / 2;
      }
      const groups = axles.map(A => {
        const g = new THREE.Group();
        g.name = A.name + '_pivot';
        g.position.set(A.cx, A.cy, A.cz);
        g.rotation.order = 'YXZ';                 // steer about Y, then spin about the axle
        model.add(g);
        return g;
      });
      const split = axles.map(() => ({}));
      const tri = [0, 0, 0, 0];
      for (const mesh of meshes) {
        const g = mesh.geometry;
        if (!g.index || !g.attributes.position) continue;
        const pos = g.attributes.position;
        const rel = new THREE.Matrix4().multiplyMatrices(modelInv, mesh.matrixWorld);
        const idx = g.index;
        const buckets = [[], [], [], []];
        const rest = [];
        const pa = new THREE.Vector3(), pb = new THREE.Vector3(), pc = new THREE.Vector3();
        for (let t = 0; t < idx.count; t += 3) {
          const i0 = idx.getX(t), i1 = idx.getX(t + 1), i2 = idx.getX(t + 2);
          pa.fromBufferAttribute(pos, i0).applyMatrix4(rel);
          pb.fromBufferAttribute(pos, i1).applyMatrix4(rel);
          pc.fromBufferAttribute(pos, i2).applyMatrix4(rel);
          const sx = (pa.x + pb.x + pc.x) / 3, sy = (pa.y + pb.y + pc.y) / 3, sz = (pa.z + pb.z + pc.z) / 3;
          let hit = -1;
          for (let k = 0; k < 4; k++) {
            const A = axles[k];
            if (Math.abs(sx - A.cx) <= A.hw * 1.08 && Math.hypot(sy - A.cy, sz - A.cz) <= A.r * 0.98) { hit = k; break; }
          }
          if (hit < 0) rest.push(i0, i1, i2); else buckets[hit].push(i0, i1, i2);
        }
        if (!buckets.some(b => b.length)) continue;
        const mname = (Array.isArray(mesh.material) ? mesh.material[0] : mesh.material);
        const mname2 = (mname && mname.name) || '?';
        if (!WHEEL_MAT.test(mname2)) continue;
        buckets.forEach((b, k) => {
          if (!b.length) return;
          const ng = new THREE.BufferGeometry();
          for (const key of Object.keys(g.attributes)) ng.setAttribute(key, g.attributes[key]);
          ng.setIndex(b);
          ng.computeBoundingSphere();
          const nm = new THREE.Mesh(ng, mesh.material);
          nm.name = axles[k].name + '_part';
          nm.frustumCulled = false;
          // drawn where it was drawn: the group sits at the axle centre, the child undoes it
          nm.matrixAutoUpdate = false;
          nm.matrix.copy(new THREE.Matrix4().makeTranslation(-axles[k].cx, -axles[k].cy, -axles[k].cz).multiply(rel));
          nm.matrixWorldNeedsUpdate = true;
          groups[k].add(nm);
          split[k][mname2] = (split[k][mname2] || 0) + b.length / 3;
          tri[k] += b.length / 3;
        });
        g.setIndex(rest);
        g.computeBoundingSphere();
      }
      axles.forEach((A, k) => {
        // the physics spins the wheel at wheel_radius_m; scale so the tread speed matches
        // the road rather than the profile's nominal radius
        const rate = (carSim.RW || 0.31) / A.r;
        wheelPivots.push({
          idx: k, pivot: groups[k], spin: true, rate, node: groups[k],
          x0: A.cx, y0: A.cy, z0: A.cz, r: A.r,
          centre: new THREE.Vector3(A.cx, A.cy, A.cz),
        });
      });
      window.__wheelSplit = {
        axles: axles.map(A => ({ name: A.name, c: [+A.cx.toFixed(4), +A.cy.toFixed(4), +A.cz.toFixed(4)],
          r: +A.r.toFixed(4), halfWidth: +A.hw.toFixed(4) })),
        tris: tri, byMaterial: split,
      };
    }
  }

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
addEventListener('keydown', e => {
  keys.add(e.key.toLowerCase());
  if (e.key === ' ') e.preventDefault();
  if (e.key.toLowerCase() === 'r') resetCar();
});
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
const camPrev = new THREE.Vector3();
// chaseBoom shortens the target, but the camera eases towards that target over several
// frames and the point it actually sits at was never tested: at a corner the target can
// be clear while the eased position is still inside a wall. Test the position actually
// used, and the line it travelled to get there, and stop at the last clear sample.
function clampCamSegment(prev, want) {
  const N = 12, p = new THREE.Vector3();
  let okT = 1;
  for (let k = 1; k <= N; k++) {
    p.lerpVectors(prev, camPos, k / N);
    const lp = spawnFrame.worldToLocal(p.clone());
    if (camBlockedAt(lp.x, -lp.z, p.y)) { okT = (k - 1) / N; break; }
  }
  if (okT >= 1) return;
  // If the very first sample is already inside, the previous position is in a wall and
  // easing back to it would park the camera there for good. The boom-clamped target is
  // clear by construction, so go there instead: one visible move, then normal easing.
  if (okT === 0) camPos.copy(want);
  else camPos.lerpVectors(prev, camPos, okT);
}

// ---- camera modes: chase (default) and a free orbit he can drag to inspect the car
let camMode = 'chase';
const orbit = { yaw: 3.75, pitch: 0.32, dist: 9.0 };
const resetEl = document.getElementById('reset');
resetEl.addEventListener('click', e => { e.preventDefault(); resetCar(); });
resetEl.addEventListener('touchstart', e => { e.preventDefault(); resetCar(); }, { passive: false });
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


// ---- camera clearance. The chase camera must not sit inside a building or under
// the ground: walk the boom from the car outwards and stop at the first sample that
// is inside a footprint tall enough to block the view.
function camBlockedAt(lx, ly, h) {
  const a = POLY.hash.get(Math.floor(lx / POLY.cell) * 100000 + Math.floor(ly / POLY.cell));
  if (!a) return false;
  for (const L of a) {
    if (L.h <= h + 0.25) continue;                 // the roof is below the camera
    if (lx < L.x0 || lx > L.x1 || ly < L.y0 || ly > L.y1) continue;
    const r = L.ring, n = r.length;
    let inside = false;
    for (let i = 0, j = n - 1; i < n; j = i++) {
      if ((r[i][1] > ly) !== (r[j][1] > ly) &&
          lx < (r[j][0] - r[i][0]) * (ly - r[i][1]) / (r[j][1] - r[i][1]) + r[i][0]) inside = !inside;
    }
    if (inside) return true;
  }
  return false;
}
const CAM_MIN_Y = 0.55;

function chaseBoom(s, back, high) {
  // samples along the boom in the physics frame; returns the shortened distance
  let d = back;
  for (let k = 1; k <= 10; k++) {
    const t = k / 10;
    const lx = s.x - Math.cos(s.psi) * back * t;
    const ly = s.y - Math.sin(s.psi) * back * t;
    const y = high * t + 1.2 * (1 - t);
    if (camBlockedAt(lx, ly, y)) { d = back * (k - 1) / 10; break; }
  }
  return Math.max(1.6, d);
}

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

  // collision: push the car out of any building rectangle it has reached, along the
  // shortest way out, then remove the velocity going into the wall and keep what
  // slides along it. No snap-back, so a car that starts inside a footprint can still
  // drive out of it.
  if ((COLL.ready || POLY.ready) && COLLISION_ON) {
    const c = Math.cos(carSim.psi), s = Math.sin(carSim.psi);
    for (let k = 0; k < BODY_PTS.length; k++) {
      const off = BODY_PTS[k][0];
      const px = carSim.x + c * off, py = carSim.y + s * off;
      const hit = POLY.ready ? nearestPolyBlock(px, py, BODY_RAD) : nearestBlock(px, py, BODY_RAD);
      if (!hit.found) continue;
      carSim.x += hit.nx * hit.pen;
      carSim.y += hit.ny * hit.pen;
      const nu = hit.nx * c + hit.ny * s;      // wall normal, along the car
      const nv = -hit.nx * s + hit.ny * c;     // wall normal, across the car
      const vn = carSim.u * nu + carSim.v * nv;
      if (vn < 0) { carSim.u -= vn * nu * 1.2; carSim.v -= vn * nv * 1.2; }
      carSim.u *= 0.99; carSim.v *= 0.95; carSim.r *= 0.88;
      break;                                    // one contact per frame, re-check next
    }
    prevX = carSim.x; prevY = carSim.y;
  }
}

function warpNow() {
  if (!(WARP > 0)) return;
  const chunk = 1 / 60;
  for (let i = 0; i < Math.round(WARP / chunk); i++) tick(chunk);
}

function frame(now) {
  if (capHold) { requestAnimationFrame(frame); return; }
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
  // body attitude in the CAR frame (+X forward, +Y up, +Z right):
  // YXZ = yaw, then roll about the car's forward axis, then pitch about its right axis
  car.rotation.set(s.roll, s.psi, s.pitch, 'YXZ');
  for (const w of wheelPivots) {
    if (w.box) { w.pivot.rotation.set(-s.spin[w.idx], 0, 0); if (w.idx < 2) w.pivot.rotation.y = s.steerAngle; }
    else if (w.spin) {
      w.pivot.rotation.x = -s.spin[w.idx] * (w.rate || 1);                   // the tyre only, on its own axle
      if (w.idx < 2) w.pivot.rotation.y = s.steerAngle;       // front tyres turn with the wheel
    }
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
      const py = c.y + 0.75 + Math.sin(pitch) * d;
      // camBlockedAt, not blockedAt: blockedAt reads the old 2 m occupancy grid, which
      // since the collision rewrite only carries the road layer and no longer has the
      // buildings in it, so this pull-in never fired and a reset in orbit mode could put
      // the camera inside a wall. camBlockedAt is the one that knows about footprints
      // and roof heights - it is what the chase camera already uses. Its arguments are
      // map coordinates, and world z is -map y.
      // camBlockedAt wants physics-frame coordinates: the footprints are localised into
      // the spawn frame, where the car's own collision reads them. Convert this world
      // point into that frame instead of guessing the sign of the axis.
      const lp = spawnFrame.worldToLocal(new THREE.Vector3(px, py, pz));
      if (!camBlockedAt(lp.x, -lp.z, py)) break;
      d = Math.max(4.0, d * 0.85);
      if (d === 4.0) break;
    }
    camera.position.set(
      c.x + Math.cos(pitch) * Math.sin(orbit.yaw) * d,
      c.y + 0.75 + Math.sin(pitch) * d,
      c.z + Math.cos(pitch) * Math.cos(orbit.yaw) * d);
    camera.lookAt(c.x, c.y + 0.65, c.z);
    camPos.copy(camera.position);
    camSnap = false;   // the orbit angle is put back behind the car by resetCar()
  } else {
    const back0 = 8.3, high = 4.0;   // scaled with the car (16% bigger): 5.2 -> 6.03, 3.0 -> 3.48
    const back = chaseBoom(s, back0, high);
    const cx = s.x - Math.cos(s.psi) * back;
    const cy = s.y - Math.sin(s.psi) * back;
    const want = spawnFrame.localToWorld(new THREE.Vector3(cx, high, -cy));
    if (camSnap) { camPos.copy(want); camSnap = false; }
    else { const prev = camPrev.clone(); camPos.lerp(want, Math.min(1, dt * 5.5)); clampCamSegment(prev, want); }
    if (camPos.y < CAM_MIN_Y) camPos.y = CAM_MIN_Y;
    camPrev.copy(camPos);
    camera.position.copy(camPos);
    camLook.copy(spawnFrame.localToWorld(new THREE.Vector3(
      s.x + Math.cos(s.psi) * 2.7, 0.95, -(s.y + Math.sin(s.psi) * 2.0))));
    camera.lookAt(camLook);
  }

  renderer.render(scene, camera);

  fpsT += dt; fpsN++;
  if (fpsT > 0.4) {
    fpsShown = Math.round(fpsN / fpsT);
    fpsEl.textContent = fpsShown + ' fps';
    fpsT = 0; fpsN = 0;
  }
  audio.update(s, input);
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
  // body attitude in the CAR frame (+X forward, +Y up, +Z right):
  // YXZ = yaw, then roll about the car's forward axis, then pitch about its right axis
  car.rotation.set(s.roll, s.psi, s.pitch, 'YXZ');
  for (const w of wheelPivots) {
    if (w.box) { w.pivot.rotation.set(-s.spin[w.idx], 0, 0); if (w.idx < 2) w.pivot.rotation.y = s.steerAngle; }
    else if (w.spin) {
      w.pivot.rotation.x = -s.spin[w.idx] * (w.rate || 1);                   // the tyre only, on its own axle
      if (w.idx < 2) w.pivot.rotation.y = s.steerAngle;       // front tyres turn with the wheel
    }
  }
  const back = 8.3, high = 4.0;
  const cx = s.x - Math.cos(s.psi) * back, cy = s.y - Math.sin(s.psi) * back;
  const wantS = spawnFrame.localToWorld(new THREE.Vector3(cx, high, -cy));
  if (camSnap) { camPos.copy(wantS); camSnap = false; }
  else { const prev = camPrev.clone(); camPos.lerp(wantS, Math.min(1, dt * 5.5)); clampCamSegment(prev, wantS); }
  camPrev.copy(camPos);
  camera.position.copy(camPos);
  camLook.copy(spawnFrame.localToWorld(new THREE.Vector3(s.x + Math.cos(s.psi) * 2.7, 0.95, -(s.y + Math.sin(s.psi) * 2.0))));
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
window.__perf = () => ({ calls: renderer.info.render.calls, tris: renderer.info.render.triangles,
  geometries: renderer.info.memory.geometries, textures: renderer.info.memory.textures,
  programs: renderer.info.programs ? renderer.info.programs.length : -1,
  pixelRatio: renderer.getPixelRatio(), size: [renderer.domElement.width, renderer.domElement.height] });
window.__renderMs = (n = 20) => { const t0 = performance.now(); for (let i = 0; i < n; i++) renderer.render(scene, camera); return +((performance.now() - t0) / n).toFixed(2); };
window.__tickMs = (n = 200) => { const t0 = performance.now(); for (let i = 0; i < n; i++) tick(1/60); return +((performance.now() - t0) / n).toFixed(3); };
window.__input = input;
window.__car = car;
window.__Box3 = THREE.Box3; window.__Vec3 = THREE.Vector3; window.__THREE = THREE;
window.__wheels = () => wheelPivots.map(w => {
  const b = new THREE.Box3().setFromObject(w.node);
  const s = b.getSize(new THREE.Vector3());
  return { name: w.node.name, size: [+s.x.toFixed(2), +s.y.toFixed(2), +s.z.toFixed(2)], children: w.node.children.map(c => c.name) };
});
window.__cam = () => ({ mode: camMode, orbit, back: 5.2, high: 3.0, fov: camera.fov });
window.__camPos = () => camera.position.toArray().map(v => +v.toFixed(2));
window.__attitude = () => {
  const y = (nm) => { const o = car.getObjectByName(nm); if (!o) return null;
    return +new THREE.Box3().setFromObject(o).getCenter(new THREE.Vector3()).y.toFixed(4); };
  return { front: y('bumper_front'), rear: y('bumper_rear'),
    left: y('door_FL'), right: y('door_FR'),
    pitchDeg: +(carSim.th * 180 / Math.PI).toFixed(2), rollDeg: +(carSim.ph * 180 / Math.PI).toFixed(2),
    rotX: +car.rotation.x.toFixed(4), rotZ: +car.rotation.z.toFixed(4) };
};
window.__spinTest = (spin = 1.0) => {
  const body = car.getObjectByName('body_shell');
  const before = new THREE.Box3().setFromObject(body);
  const wheelBefore = wheelPivots.map(w => {
    const b = new THREE.Box3().setFromObject(w.node);
    return b.getCenter(new THREE.Vector3());
  });
  const keep = carSim.spin.slice();
  carSim.spin = [spin, spin, spin, spin];
  window.__stepFrame(16.7);
  const after = new THREE.Box3().setFromObject(body);
  const wheelAfter = wheelPivots.map(w => {
    const b = new THREE.Box3().setFromObject(w.node);
    return b.getCenter(new THREE.Vector3());
  });
  carSim.spin = keep;
  window.__stepFrame(16.7);
  return {
    bodyShift: +before.getCenter(new THREE.Vector3()).distanceTo(after.getCenter(new THREE.Vector3())).toFixed(4),
    bodySizeBefore: before.getSize(new THREE.Vector3()).toArray().map(v => +v.toFixed(3)),
    bodySizeAfter: after.getSize(new THREE.Vector3()).toArray().map(v => +v.toFixed(3)),
    wheelCentreShift: wheelBefore.map((c, i) => +c.distanceTo(wheelAfter[i]).toFixed(4)),
    pivots: wheelPivots.map(w => w.centre || null),
  };
};
window.__wheelBoxes = () => wheelPivots.map(w => {
  const b = new THREE.Box3().setFromObject(w.node);
  const c = b.getCenter(new THREE.Vector3());
  return { c: c.toArray().map(v => +v.toFixed(4)), s: b.getSize(new THREE.Vector3()).toArray().map(v => +v.toFixed(3)) };
});
window.__wheelInfo = () => wheelPivots.map(w => w.box ? { name: "placeholder" } : { name: w.node.name, x0: +w.x0.toFixed(3), y0: +w.y0.toFixed(3), z0: +w.z0.toFixed(3), curX: +w.node.rotation.x.toFixed(3), spin: +carSim.spin[w.idx].toFixed(3) });

// ---- capture hooks for capture_batch.sh -------------------------------------
// Armed once per clip: the live loop stops drawing, the HUD can be hidden and the camera
// can be placed on a fixed anchor or driven round the car. __capStep advances exactly one
// frame with scripted key input and hands back one JPEG. Nothing here runs in normal play.
let capHold = false;
const CAP_HUD_IDS = ['topleft', 'pause', 'cam', 'reset', 'fps', 'steerpad', 'pedals'];
window.__armCapture = () => {
  const c = window.__capCfg || {};
  capHold = true;
  const hide = (c.hud === 0);
  for (const id of CAP_HUD_IDS) {
    const el = document.getElementById(id);
    if (el) el.style.display = hide ? 'none' : '';
  }
  if (typeof resetCar === 'function') resetCar();
  camSnap = true;
  return { armed: true, camera: (c.camera && c.camera.mode) || 'chase', hud: !hide };
};
window.__capStep = () => {
  const c = window.__capCfg || {};
  const fps = c.fps || 15;
  const i = window.__capIndex || 0;
  const t = i / fps;
  let want = [];
  for (const step of (c.motion || [])) if (step.t <= t) want = step.keys || [];
  keys.clear();
  for (const k of want) keys.add(k);
  if (want.includes('a')) steerTarget = 1;
  else if (want.includes('d')) steerTarget = -1;
  else steerTarget = 0;
  __stepFrame(1000 / fps);
  const camCfg = c.camera || { mode: 'chase' };
  if (camCfg.mode === 'static') {
    const a = camCfg.anchor || [0, 1.6, 0];
    const l = camCfg.look_at || [a[0], 0.8, a[2]];
    camera.position.set(a[0], a[1], a[2]);
    camera.lookAt(new THREE.Vector3(l[0], l[1], l[2]));
    camera.updateMatrixWorld(true);
    renderer.render(scene, camera);
  } else if (camCfg.mode === 'orbit') {
    const span = (camCfg.orbit_span_deg || 360) * Math.PI / 180;
    const total = Math.max(1, (c.total || 1) - 1);
    const yaw = (camCfg.orbit_yaw_start_deg || 0) * Math.PI / 180 + span * (i / total);
    const d = camCfg.orbit_dist || 9, h = camCfg.orbit_height || 2.2;
    camera.position.set(car.position.x + Math.sin(yaw) * d, car.position.y + h, car.position.z + Math.cos(yaw) * d);
    camera.lookAt(car.position.x, car.position.y + 0.7, car.position.z);
    camera.updateMatrixWorld(true);
    renderer.render(scene, camera);
  }
  window.__capIndex = i + 1;
  return { i: i + 1, data: canvas.toDataURL('image/jpeg', 0.85) };
};
