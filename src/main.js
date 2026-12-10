// Playable drift demo — three.js runtime.
// Physics: fixed 1 kHz step, ported from the Python sim (src/physics.js).
// Numbers come from the handling profile in src/profiles.js.

import * as THREE from '../vendor/three.module.js';
import { Car } from './physics.js';
import { Smoke } from './smoke.js';

const canvas = document.getElementById('view');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.setClearColor(0xf2f2f0, 1);

const scene = new THREE.Scene();
scene.fog = new THREE.Fog(0xf2f2f0, 70, 190);
const camera = new THREE.PerspectiveCamera(55, 1, 0.1, 400);

// ---- ground
const floor = new THREE.Mesh(
  new THREE.PlaneGeometry(600, 600),
  new THREE.MeshBasicMaterial({ color: 0xe9e9e6 })
);
floor.rotation.x = -Math.PI / 2;
floor.position.y = -0.003;
scene.add(floor);

const grid = new THREE.GridHelper(600, 300, 0xc2c5ca, 0xd7dade);
grid.material.transparent = true;
grid.material.opacity = 0.6;
grid.position.y = 0.001;
scene.add(grid);

// ---- car (placeholder shell; the GLB drops in here)
const car = new THREE.Group();
const bodyMat = new THREE.MeshStandardMaterial({ color: 0xb51f24, roughness: 0.42, metalness: 0.12 });
const body = new THREE.Mesh(new THREE.BoxGeometry(4.32, 0.80, 1.66), bodyMat);
body.position.y = 0.60;
car.add(body);
const nose = new THREE.Mesh(new THREE.BoxGeometry(1.1, 0.42, 1.52), bodyMat);
nose.position.set(1.75, 0.50, 0);
car.add(nose);
const cabin = new THREE.Mesh(new THREE.BoxGeometry(2.0, 0.52, 1.46),
  new THREE.MeshStandardMaterial({ color: 0x2b2e34, roughness: 0.3, metalness: 0.2 }));
cabin.position.set(-0.25, 1.18, 0);
car.add(cabin);

const wheelGeo = new THREE.CylinderGeometry(0.31, 0.31, 0.23, 18);
wheelGeo.rotateX(Math.PI / 2);
const wheelMat = new THREE.MeshStandardMaterial({ color: 0x15161a, roughness: 0.9 });
const wheels = [];
const WHEEL_POS = [[1.28, 0.775], [1.28, -0.775], [-1.29, 0.775], [-1.29, -0.775]];
for (const [lx, ly] of WHEEL_POS) {
  const w = new THREE.Mesh(wheelGeo, wheelMat);
  w.position.set(lx, 0.31, ly);
  car.add(w);
  wheels.push(w);
}
scene.add(car);

const hemi = new THREE.HemisphereLight(0xffffff, 0xd9dbe0, 2.2);
scene.add(hemi);
const sun = new THREE.DirectionalLight(0xffffff, 1.9);
sun.position.set(-7, 12, 6);
scene.add(sun);

const smoke = new Smoke(scene);

// ---- input
const input = { throttle: 0, brake: 0, steer: 0, handbrake: 0 };
const keys = new Set();
addEventListener('keydown', e => { keys.add(e.key.toLowerCase()); if (e.key === ' ') e.preventDefault(); });
addEventListener('keyup', e => keys.delete(e.key.toLowerCase()));

function holdButton(id, onDown, onUp) {
  const el = document.getElementById(id);
  const down = e => { e.preventDefault(); el.classList.add('on'); onDown(); };
  const up = e => { e.preventDefault(); el.classList.remove('on'); onUp(); };
  el.addEventListener('pointerdown', down);
  el.addEventListener('pointerup', up);
  el.addEventListener('pointercancel', up);
  el.addEventListener('pointerleave', up);
}
let gasDown = false, brakeDown = false, hbDown = false;
holdButton('gas', () => gasDown = true, () => gasDown = false);
holdButton('brake', () => brakeDown = true, () => brakeDown = false);
holdButton('hb', () => hbDown = true, () => hbDown = false);

// steering: drag horizontally anywhere on the canvas. The further from the touch
// point, the more lock, up to a short travel so it is quick to reach.
let steerId = null, steerX0 = 0, steerTarget = 0;
canvas.addEventListener('pointerdown', e => {
  if (steerId !== null) return;
  steerId = e.pointerId;
  steerX0 = e.clientX;
  steerTarget = 0;
});
canvas.addEventListener('pointermove', e => {
  if (e.pointerId !== steerId) return;
  const travel = Math.min(150, innerWidth * 0.20);
  steerTarget = Math.max(-1, Math.min(1, (e.clientX - steerX0) / travel));
});
const endSteer = e => {
  if (e.pointerId !== steerId) return;
  steerId = null; steerTarget = 0;
};
canvas.addEventListener('pointerup', endSteer);
canvas.addEventListener('pointercancel', endSteer);

// ---- demo mode: ?auto=1 drives the car from a script so a headless browser can
// screenshot the same run the clip is rendered from.
const AUTO = new URLSearchParams(location.search).get('auto') === '1';
let autoT = 0;
function autoInput(t, beta) {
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
const MAX_SUBSTEPS = 140;   // never lose sim time when a frame is slow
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
const camLook = new THREE.Vector3();

function tick(dt) {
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
}

function frame(now) {
  const dt = Math.min(0.08, (now - last) / 1000);
  last = now;

  // keyboard fallback for desktop testing
  input.throttle = (gasDown || keys.has('w') || keys.has('arrowup')) ? 1 : 0;
  input.brake = (brakeDown || keys.has('s') || keys.has('arrowdown')) ? 1 : 0;
  input.handbrake = (hbDown || keys.has(' ')) ? 1 : 0;
  if (keys.has('a') || keys.has('arrowleft')) steerTarget = -1;
  if (keys.has('d') || keys.has('arrowright')) steerTarget = 1;
  input.steer += (steerTarget - input.steer) * Math.min(1, dt * 14);

  tick(dt);

  const s = carSim.state();

  // car -> world: physics y maps to three -z, psi is CCW in the physics plane
  car.position.set(s.x, s.heave, -s.y);
  car.rotation.set(0, s.psi, 0);
  // body attitude rides on the sprung mass
  car.rotation.z = s.roll;
  car.rotation.x = -s.pitch;
  wheels.forEach((w, i) => {
    w.rotation.set(-s.spin[i], 0, 0);
    if (i < 2) w.rotation.y = s.steerAngle;
  });

  // chase camera: low, behind, and it looks where the car is going
  const back = 11.5, high = 3.9;
  const cx = s.x - Math.cos(s.psi) * back;
  const cy = s.y - Math.sin(s.psi) * back;
  const want = new THREE.Vector3(cx, high, -cy);
  camPos.lerp(want, Math.min(1, dt * 5.5));
  camera.position.copy(camPos);
  camLook.set(s.x + Math.cos(s.psi) * 4.0, 0.80, -(s.y + Math.sin(s.psi) * 4.0));
  camera.lookAt(camLook);

  renderer.render(scene, camera);

  fpsT += dt; fpsN++;
  if (fpsT > 0.4) {
    fpsShown = Math.round(fpsN / fpsT);
    fpsEl.textContent = fpsShown + ' fps';
    fpsT = 0; fpsN = 0;
  }
  spdEl.innerHTML = Math.round(s.speed * 3.6) + '<span>km/h</span>';
  subEl.textContent = `roll ${s.rollDeg.toFixed(1)}\u00b0 \u00b7 slip ${s.beta.toFixed(0)}\u00b0 \u00b7 ${(s.ay / 9.81).toFixed(2)} g`;

  requestAnimationFrame(frame);
}

// ?warp=6 fast-forwards six seconds of driving before the first frame, so a
// headless browser can screenshot a moment that takes six seconds to reach
const WARP = parseFloat(new URLSearchParams(location.search).get('warp') || '0');
if (WARP > 0) {
  const chunk = 1 / 60;
  for (let i = 0; i < Math.round(WARP / chunk); i++) tick(chunk);
}

document.getElementById('msg').textContent = '';
requestAnimationFrame(frame);

// exposed for the frame-rate probe
window.__drift = { carSim, smoke, get fps() { return fpsShown; } };
