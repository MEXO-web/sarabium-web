// Smoke: two independent systems.
//
// TYRE smoke is born at the rear contact patches and lives in world space: each
// puff keeps the position where it was laid down, so the car drives away from it
// and leaves a trail. Nothing here is re-anchored to the car.
//
// EXHAUST smoke is a different thing: small dark puffs from the tailpipe that
// inherit the car's velocity and fade quickly. Kept separate so tuning one never
// moves the other.

import * as THREE from '../vendor/three.module.js';

function softTexture(inner = 0.0) {
  const s = 64;
  const c = document.createElement('canvas');
  c.width = c.height = s;
  const g = c.getContext('2d');
  const grd = g.createRadialGradient(s / 2, s / 2, s * inner, s / 2, s / 2, s / 2);
  grd.addColorStop(0, 'rgba(255,255,255,1)');
  grd.addColorStop(0.45, 'rgba(255,255,255,0.72)');
  grd.addColorStop(1, 'rgba(255,255,255,0)');
  g.fillStyle = grd;
  g.fillRect(0, 0, s, s);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

class PuffSystem {
  constructor({ count, color, texture, opacity = 1, blending = THREE.NormalBlending }) {
    this.count = count;
    this.pos = new Float32Array(count * 3);
    this.size = new Float32Array(count);
    this.alpha = new Float32Array(count);
    this.vel = new Float32Array(count * 3);
    this.age = new Float32Array(count);
    this.life = new Float32Array(count);
    this.grow = new Float32Array(count);
    this.next = 0;

    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(this.pos, 3));
    geo.setAttribute('aSize', new THREE.BufferAttribute(this.size, 1));
    geo.setAttribute('aAlpha', new THREE.BufferAttribute(this.alpha, 1));

    const mat = new THREE.ShaderMaterial({
      uniforms: { uMap: { value: texture }, uColor: { value: new THREE.Color(color) }, uOpacity: { value: opacity } },
      vertexShader: `
        attribute float aSize; attribute float aAlpha;
        varying float vAlpha;
        void main() {
          vAlpha = aAlpha;
          vec4 mv = modelViewMatrix * vec4(position, 1.0);
          gl_PointSize = min(aSize * (300.0 / -mv.z), 96.0);
          gl_Position = projectionMatrix * mv;
        }`,
      fragmentShader: `
        uniform sampler2D uMap; uniform vec3 uColor; uniform float uOpacity;
        varying float vAlpha;
        void main() {
          vec4 t = texture2D(uMap, gl_PointCoord);
          float a = t.a * vAlpha * uOpacity;
          if (a < 0.004) discard;
          gl_FragColor = vec4(uColor, a);
        }`,
      transparent: true,
      depthWrite: false,
      blending,
    });

    this.points = new THREE.Points(geo, mat);
    this.points.frustumCulled = false;
    this.geo = geo;
  }

  emit(x, y, z, vx, vy, vz, size, life, grow) {
    const i = this.next;
    this.next = (this.next + 1) % this.count;
    this.pos[i * 3] = x; this.pos[i * 3 + 1] = y; this.pos[i * 3 + 2] = z;
    this.vel[i * 3] = vx; this.vel[i * 3 + 1] = vy; this.vel[i * 3 + 2] = vz;
    this.size[i] = size;
    this.age[i] = 0;
    this.life[i] = life;
    this.grow[i] = grow;
    this.alpha[i] = 0.0;
  }

  update(dt) {
    const { pos, vel, age, life, alpha, size, grow, count } = this;
    for (let i = 0; i < count; i++) {
      if (age[i] >= life[i]) { alpha[i] = 0; continue; }
      age[i] += dt;
      const k = age[i] / life[i];
      if (k >= 1) { alpha[i] = 0; continue; }
      // world space: the puff is only pushed by its own velocity, never by the car
      pos[i * 3] += vel[i * 3] * dt;
      pos[i * 3 + 1] += vel[i * 3 + 1] * dt;
      pos[i * 3 + 2] += vel[i * 3 + 2] * dt;
      // drag slows it, buoyancy lifts it a little
      const drag = Math.exp(-1.9 * dt);
      vel[i * 3] *= drag; vel[i * 3 + 1] *= drag;
      vel[i * 3 + 2] = vel[i * 3 + 2] * drag + 0.55 * dt;
      size[i] += grow[i] * dt;
      // fade in fast, out slow
      alpha[i] = k < 0.08 ? (k / 0.08) * 0.93 : 0.93 * Math.pow(1 - (k - 0.08) / 0.92, 1.4);
    }
    this.geo.attributes.position.needsUpdate = true;
    this.geo.attributes.aSize.needsUpdate = true;
    this.geo.attributes.aAlpha.needsUpdate = true;
  }
}

export class Smoke {
  constructor(parent) {
    const tex = softTexture();
    // 1100 tyre puffs is enough for a continuous trail at 60 fps on a phone
    this.tyre = new PuffSystem({ count: 1200, color: 0xf4f4f6, texture: tex, opacity: 0.95 });
    this.exhaust = new PuffSystem({ count: 160, color: 0x2a2a2e, texture: tex, opacity: 0.55 });
    this.flame = new PuffSystem({ count: 240, color: 0xff7a12, texture: tex, opacity: 0.85, blending: THREE.AdditiveBlending });
    parent.add(this.tyre.points);
    parent.add(this.exhaust.points);
    parent.add(this.flame.points);

    // emission budgets, particles per second
    this.TYRE_RATE = 2200;      // per wheel at full slip
    this.SLIP0 = 0.045;         // slip ratio where smoke starts (superseded by VS0/VS1)
    this.SLIP1 = 0.24;          // slip ratio at full rate (superseded by VS0/VS1)
    // Slip SPEED, metres per second, is what heats a tyre: it is how fast the tread
    // slides over the road. The ratio in physics.js is a wheel-speed error divided by
    // ground speed (floor 1.5 m/s), so the same error reads as a much larger ratio as
    // the car slows. Gating on the ratio therefore fires in slow traffic and goes quiet
    // at speed, which is backwards. 0.75 m/s to start, 2.5 m/s for full rate: measured
    // on the live build, a 19 km/h cruise at 0.7 throttle peaks at 0.4 m/s, a handbrake
    // slide sits at 0.8 to 1.7 m/s, and a standstill burnout is 4.5 m/s.
    this.VS0 = 0.75;
    this.VS1 = 2.5;
    this.ANG0 = 3.0 * Math.PI / 180;
    this.ANG1 = 14.0 * Math.PI / 180;
    this.EXH_RATE = 90;

    // A tyre does not smoke the instant it slips. It has to spin and burn first.
    // The onset is a real delay off the slip, and the rate ramps in after it, so
    // the first puff lands about this long after the tyre starts sliding.
    this.ONSET_S = 0.65;        // seconds of sustained slip before any smoke
    this.ONSET_RAMP_S = 0.35;   // how long the rate takes to reach full after that
    this.RELEASE_S = 0.25;      // how fast the delay bleeds away once grip returns

    this._accT = [0, 0, 0, 0];
    this._onset = [0, 0, 0, 0];
    this._accE = 0;
    this.stats = { tyreRate: 0, lastSlip: [0, 0, 0, 0] };
  }

  // car: the Car instance, dt: frame time, throttle: 0..1
  update(car, dt, throttle) {
    const st = car.state();
    const cp = car.contactPatches();
    const moving = Math.hypot(st.u, st.v) > 2.0;
    const c = Math.cos(st.psi), s = Math.sin(st.psi);
    let totalRate = 0;

    // ---- tyre smoke: rear contact patches only (the driven wheels)
    for (let i = 2; i < 4; i++) {
      const k = Math.abs(cp[i].slipRatio);
      const a = Math.abs(cp[i].slipAngle);
      // ground speed at this patch, in the body frame, then slip speed = ratio x that
      const vx = st.u - st.r * cp[i].y;
      const vy = st.v + st.r * cp[i].x;
      const groundSpeed = Math.hypot(vx, vy);
      const slipSpeed = k * Math.max(groundSpeed, 1.5);   // 1.5 = the floor in physics.js
      const fk = Math.max(0, Math.min(1, (slipSpeed - this.VS0) / (this.VS1 - this.VS0)));
      const fa = Math.max(0, Math.min(1, (a - this.ANG0) / (this.ANG1 - this.ANG0)));
      const frac = Math.max(fk, fa);
      this.stats.lastSlip[i] = Math.max(k, a);

      // the delay: slip has to persist before the tyre starts smoking
      if (frac > 0) this._onset[i] += dt;
      else this._onset[i] = Math.max(0, this._onset[i] - dt * (this.ONSET_S / this.RELEASE_S));
      const since = this._onset[i] - this.ONSET_S;
      if (frac <= 0 || since <= 0) { this._accT[i] = 0; continue; }
      const ramp = Math.min(1, since / this.ONSET_RAMP_S);
      const rate = this.TYRE_RATE * frac * ramp * Math.min(1, cp[i].load / 2500);
      totalRate += rate;
      this._accT[i] += rate * dt;
      let n = Math.floor(this._accT[i]);
      this._accT[i] -= n;
      n = Math.min(n, 12);                    // never dump a burst in one frame
      for (let j = 0; j < n; j++) {
        // birth point: the contact patch, in world space
        const px = st.x + c * cp[i].x - s * cp[i].y;
        const py = st.y + s * cp[i].x + c * cp[i].y;
        const spread = 0.16;
        const jx = (Math.random() - 0.5) * spread;
        const jy = (Math.random() - 0.5) * spread;
        // the puff starts almost stationary in the world: the car leaves it behind
        // it billows out sideways and up around the tyre, not just behind it
        const ang = Math.random() * Math.PI * 2;
        const rad = 0.5 + Math.random() * 1.5;
        const vx = Math.cos(ang) * rad;
        const vy = Math.sin(ang) * rad;
        this.tyre.emit(px + jx, 0.06 + Math.random() * 0.12, -(py + jy),
          vx, 0.9 + Math.random() * 1.3, -vy,
          0.42 + Math.random() * 0.26, 1.5 + Math.random() * 1.2, 0.85 + 0.8 * frac);
      }
    }
    this.stats.tyreRate = totalRate;
    this.stats.onset = this._onset[2];

    // ---- exhaust: tailpipe, world space, inherits the car's speed so it trails
    // ---- flames: short hot licks from the tailpipe while the tyres are spinning.
    // Flicker is random per frame, never a steady glow.
    const lift = moving && throttle < 0.35 && (this._lastThrottle ?? 0) > 0.6;
    this._lastThrottle = throttle;
    // flame onset ramps in over the first seconds of movement, one pop at a time
    if (moving) this._moveT = (this._moveT || 0) + dt; else this._moveT = 0;
    const ramp = Math.min(1, (this._moveT || 0) / 4.0);
    const popChance = moving ? ramp * (lift ? 0.5 : 0.02) : 0;
    if (Math.random() < popChance) {
      const nfl = 1 + (Math.random() < 0.35 ? 1 : 0);
      for (let f = 0; f < nfl; f++) {
        const back = -2.1 - Math.random() * 0.25;
        const px = st.x + c * back - s * (Math.random() < 0.5 ? 0.4 : -0.4);
        const py = st.y + s * back + c * (Math.random() < 0.5 ? 0.4 : -0.4);
        const vx = (st.u * 0.9) + (Math.random() - 0.5) * 1.2;
        const vy = (st.v * 0.9) + (Math.random() - 0.5) * 1.2;
        this.flame.emit(px, 0.30 + Math.random() * 0.08, -py,
          vx * c - vy * s, 0.15 + Math.random() * 0.25, -(vx * s + vy * c),
          0.10 + Math.random() * 0.10, 0.10 + Math.random() * 0.14, -0.15);
      }
    }
    this.flame.update(dt);

    this._accE += (moving ? this.EXH_RATE * (0.15 + 0.85 * throttle) : 0) * dt;
    let ne = Math.floor(this._accE);
    this._accE -= ne;
    ne = Math.min(ne, 4);
    for (let j = 0; j < ne; j++) {
      const lx = -2.05, ly = (Math.random() < 0.5 ? -0.40 : 0.40);
      const px = st.x + c * lx - s * ly;
      const py = st.y + s * lx + c * ly;
      // inherits most of the car's velocity, so it hangs behind the car
      const vx = st.u * 0.82, vy = st.v * 0.82;
      this.exhaust.emit(px, 0.32, -py,
        vx * c - vy * s + (Math.random() - 0.5) * 0.3,
        0.25 + Math.random() * 0.3,
        -(vx * s + vy * c) + (Math.random() - 0.5) * 0.3,
        0.12 + Math.random() * 0.06, 0.45 + Math.random() * 0.35, 0.35);
    }

    this.tyre.update(dt);
    this.exhaust.update(dt);
  }

  reset() {
    this._onset = [0, 0, 0, 0];
    this._accT = [0, 0, 0, 0];
    this.tyre.age.fill(0); this.tyre.life.fill(0);
    this.exhaust.age.fill(0); this.exhaust.life.fill(0);
  }
}
