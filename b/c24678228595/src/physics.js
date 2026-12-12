// Vehicle model — a direct port of the Python sim (sim.py + profiles.py).
// Every number here comes from the active handling profile, so the playable build
// and the rendered clip run the same car. Fixed-step integration; the caller
// decides how many substeps to run per frame.
//
// Planar rigid body (3 DOF) + ride model: sprung mass heave/pitch/roll driven by
// four suspension forces, four unsprung masses on their own springs.
// Tyres: Pacejka-style magic formula, load sensitive, friction ellipse combined
// slip, slip ratio and slip angle with relaxation length.
// Driveline: torque curve, clutch ramp, 6-speed, auto shift. Brakes with rear
// handbrake that cuts rear cornering grip.
//
// Units: metres, kilograms, seconds, radians. Wheel order: FL FR RL RR.
// Body frame: x forward, y left, psi CCW positive.

import PROFILES from './profiles.js';

const G = 9.81;

export class Car {
  constructor(profileName = 'drift', opts = {}) {
    const P = PROFILES[profileName] || PROFILES.drift;
    this.P = P;
    this.profileName = profileName;

    // ---- fixed car numbers (not handling choices)
    this.FD = 4.333;
    this.GEARS = [3.615, 2.045, 1.370, 1.030, 0.837, 0.688];
    this.EFF = 0.92;
    this.IDLE = 950;
    this.SHIFT_UP = 6500;
    this.SHIFT_DOWN = 2200;
    this.TORQUE = [[800, 110], [1500, 140], [2500, 155], [3500, 163], [4500, 167],
                   [5200, 165], [6000, 152], [6300, 145], [6600, 128], [6900, 100]];
    this.KT = 230000; this.CT = 400;
    this.MU_F_UNSPRUNG = 36; this.MU_R_UNSPRUNG = 32;
    this.K_BUMP = 1400000; this.K_REB = 900000;
    this.CMP = 1.0; this.CRB = 1.0;
    this.TRAVEL_BUMP = 0.072; this.TRAVEL_REB = -0.082;
    this.BX = 11.0; this.CX = 1.60; this.EX = 0.90;
    this.BY = 10.5; this.CY = 1.45; this.EY = 0.95;
    this.FZ0 = 3200;
    this.TB_F = 2400; this.TB_R = 1300;
    this.DRAG_C = 0.38;
    this.IW = 0.95; this.IENG = 0.16;

    // ---- handling profile
    this.M = P.mass_kg;
    this.A = P.cg_to_front_axle_m;
    this.B = P.cg_to_rear_axle_m;
    this.WB = this.A + this.B;
    this.TF = P.track_front_m;
    this.TR = P.track_rear_m;
    this.HCG = P.cg_height_m;
    this.FRONT_WEIGHT = P.front_weight_bias;
    this.IZ = P.iz_kgm2; this.IY = P.iy_kgm2; this.IX = P.ix_kgm2;
    this.KF = P.spring_front_n_m; this.CF = P.damper_front_ns_m;
    this.KR = P.spring_rear_n_m; this.CR = P.damper_rear_ns_m;
    this.K_ARB_F = P.arb_front_n_m; this.K_ARB_R = P.arb_rear_n_m;
    this.MUF = P.mu_front; this.MUR = P.mu_rear;
    this.LOAD_SENS = P.load_sensitivity;
    this.RELAX = P.relaxation_m;
    this.RW = P.wheel_radius_m;
    this.CLUTCH_CAP = P.clutch_capacity_nm;
    this.TIP_DEG = P.rollover_deg;
    this.ROLL_LIMIT_DEG = P.suspension_roll_limit_deg;
    // reverse. Every ratio in GEARS is forward, so brake held at rest is the only way
    // back: without it a car that noses into a wall can never leave and the only way
    // out is a reset.
    this.REV_MAX = P.reverse_speed !== undefined ? P.reverse_speed : 4.2;      // m/s, ~15 km/h
    this.REV_DELAY = P.reverse_delay !== undefined ? P.reverse_delay : 0.33;   // s held at rest
    this.REV_TORQUE = P.reverse_torque !== undefined ? P.reverse_torque : 0.85; // fraction of clutch cap
    this.revT = 0;
    this.reversing = 0;
    this.HB_TORQUE = P.handbrake_torque_factor;
    this.HB_GRIP_CUT = P.handbrake_grip_cut;
    this.STEER_LOCK = (P.steer_lock_deg != null ? P.steer_lock_deg : P.steer_max_deg) * Math.PI / 180;
    this.STEER_RATE = (P.steer_rate_deg_s != null ? P.steer_rate_deg_s : 90) * Math.PI / 180;
    this.STEER_EXPO = P.steer_expo != null ? P.steer_expo : 0.0;

    this.MS = this.M - 2 * this.MU_F_UNSPRUNG - 2 * this.MU_R_UNSPRUNG;
    this.XS = [this.A, this.A, -this.B, -this.B];
    this.YS = [this.TF / 2, -this.TF / 2, this.TR / 2, -this.TR / 2];
    this.SUS_K = [this.KF, this.KF, this.KR, this.KR];
    this.SUS_C = [this.CF, this.CF, this.CR, this.CR];
    this.MU = [this.MU_F_UNSPRUNG, this.MU_F_UNSPRUNG, this.MU_R_UNSPRUNG, this.MU_R_UNSPRUNG];
    this.MSI = [this.MS * this.FRONT_WEIGHT / 2, this.MS * this.FRONT_WEIGHT / 2,
                this.MS * (1 - this.FRONT_WEIGHT) / 2, this.MS * (1 - this.FRONT_WEIGHT) / 2];
    this.FZ_STATIC = [0, 1, 2, 3].map(i => this.MSI[i] * G + this.MU[i] * G);
    this.D0 = [0, 1, 2, 3].map(i => this.MSI[i] * G / this.SUS_K[i]);

    this.reset();
    Object.assign(this, opts);
  }

  reset() {
    this.x = 0; this.y = 0; this.psi = 0;
    this.u = 0; this.v = 0; this.r = 0;
    this.omega = [0, 0, 0, 0];
    this.kap = [0, 0, 0, 0];
    this.alp = [0, 0, 0, 0];
    this.zs = 0; this.zsd = 0;
    this.th = 0; this.thd = 0;
    this.ph = 0; this.phd = 0;
    this.zu = this.D0.slice();
    this.zud = [0, 0, 0, 0];
    this.travel = [0, 0, 0, 0];
    this.fz = this.FZ_STATIC.slice();
    this.fx = [0, 0, 0, 0];
    this.fy = [0, 0, 0, 0];
    this.road = [0, 0, 0, 0];
    this.roadd = [0, 0, 0, 0];
    this.tipped = false;
    this.burnout = false;
    this.gear = 1;
    this.shift_t = 0; this.shift_lock = 0; this.shifting = 0;
    this.rpm = this.IDLE;
    this.ax = 0; this.ay = 0;
    this.t_drive = 0; this.clutch = 0;
    this.abs_on = 0;
    this.m_pitch = 0; this.m_roll = 0;
    this.steer = 0;                  // road wheel angle, radians
    this.steerTarget = 0;
    this.spin = [0, 0, 0, 0];        // visual wheel angle
    this.mflow = 0;
  }

  // Pacejka magic formula
  mf(slip, Bc, Cc, D, E) {
    const bs = Bc * slip;
    return D * Math.sin(Cc * Math.atan(bs - E * (bs - Math.atan(bs))));
  }

  torqueAt(rpm) {
    const T = this.TORQUE;
    if (rpm <= T[0][0]) return T[0][1];
    if (rpm >= T[T.length - 1][0]) return T[T.length - 1][1];
    for (let i = 0; i < T.length - 1; i++) {
      const [r0, t0] = T[i], [r1, t1] = T[i + 1];
      if (rpm >= r0 && rpm <= r1) return t0 + (rpm - r0) / (r1 - r0) * (t1 - t0);
    }
    return T[T.length - 1][1];
  }

  ride(dt) {
    const zb = [0, 1, 2, 3].map(i => this.zs + this.XS[i] * this.th + this.YS[i] * this.ph);
    const zbd = [0, 1, 2, 3].map(i => this.zsd + this.XS[i] * this.thd + this.YS[i] * this.phd);
    const d = [0, 1, 2, 3].map(i => this.zu[i] - zb[i]);
    const dd = [0, 1, 2, 3].map(i => this.zud[i] - zbd[i]);
    this.travel = d;
    const fs = [0, 0, 0, 0];
    for (let i = 0; i < 4; i++) {
      const ddv = dd[i] * (dd[i] > 0 ? this.CMP : this.CRB);
      let f = this.SUS_K[i] * d[i] + this.SUS_C[i] * ddv;
      if (d[i] > this.TRAVEL_BUMP) f += this.K_BUMP * (d[i] - this.TRAVEL_BUMP);
      else if (d[i] < this.TRAVEL_REB) f += this.K_REB * (d[i] - this.TRAVEL_REB);
      fs[i] = f;
    }
    const fa = [this.K_ARB_F * (d[0] - d[1]), -this.K_ARB_F * (d[0] - d[1]),
                this.K_ARB_R * (d[2] - d[3]), -this.K_ARB_R * (d[2] - d[3])];
    const ftot = [0, 1, 2, 3].map(i => fs[i] + fa[i]);

    const msAcc = ftot.reduce((a, b) => a + b, 0);
    let my = 0, mx = 0;
    for (let i = 0; i < 4; i++) { my += ftot[i] * this.XS[i]; mx += ftot[i] * this.YS[i]; }
    my += this.m_pitch;
    mx += this.m_roll;
    mx += this.MS * G * this.HCG * Math.sin(this.ph);

    for (let i = 0; i < 4; i++) {
      let ftz = -this.KT * (this.zu[i] - this.road[i]) - this.CT * (this.zud[i] - this.roadd[i]);
      let fz = this.FZ_STATIC[i] + ftz;
      if (fz < 0) { ftz = -this.FZ_STATIC[i]; fz = 0; }
      this.fz[i] = fz;
      this.zud[i] += (ftz - ftot[i]) / this.MU[i] * dt;
      this.zu[i] += this.zud[i] * dt;
    }

    this.zsd += msAcc / this.MS * dt;
    this.zs += this.zsd * dt;
    this.thd += my / this.IY * dt;
    this.th += this.thd * dt;
    this.phd += mx / this.IX * dt;
    this.ph += this.phd * dt;
    if (Math.abs(this.ph) > this.TIP_DEG * Math.PI / 180) this.tipped = true;
    const cap = 92 * Math.PI / 180;
    if (Math.abs(this.ph) > cap) {
      this.ph = Math.sign(this.ph) * cap;
      this.phd *= -0.15;
    }
  }

  // steerInput: -1..1 from the player (or the script), shaped and rate limited here
  setSteer(steerInput, dt) {
    // progressive map: small inputs stay gentle, full lock is still reachable
    const e = this.STEER_EXPO;
    const shaped = Math.sign(steerInput) * Math.pow(Math.abs(steerInput), 1 + e * 2);
    this.steerTarget = shaped * this.STEER_LOCK;
    const maxStep = this.STEER_RATE * dt;
    const diff = this.steerTarget - this.steer;
    this.steer += Math.max(-maxStep, Math.min(maxStep, diff));
    // a released wheel self-centres faster than the hands can turn it
    if (Math.abs(steerInput) < 0.02) this.steer *= Math.max(0, 1 - dt * 6.0);
  }

  // player input: shaped and rate limited steering
  step(throttle, brake, steerInput, dt, handbrake = 0, clutchCap = 1.0) {
    this.setSteer(steerInput, dt);
    return this.stepCore(throttle, brake, handbrake, clutchCap, dt);
  }

  // scripted input: the steer angle is used exactly as given, degrees, which is
  // how the Python demo drives the car. Used to prove the port against the sim.
  stepRaw(throttle, brake, steerDeg, dt, handbrake = 0, clutchCap = 1.0) {
    this.steer = steerDeg * Math.PI / 180;
    return this.stepCore(throttle, brake, handbrake, clutchCap, dt);
  }

  stepCore(throttle, brake, handbrake, clutchCap, dt) {
    throttle = Math.max(0, Math.min(1, throttle));
    brake = Math.max(0, Math.min(1, brake));
    handbrake = Math.max(0, Math.min(1, handbrake));
    const d = this.steer;

    // ---- burnout: both pedals down in first gear at rest. The rear brakes cannot
    // hold the engine, so the rear wheels spin against them while the front brakes
    // hold the car. The smoke follows the slip ratio, not the pedal.
    const burnout = throttle > 0.55 && brake > 0.45 && this.gear === 1 && Math.abs(this.u) < 5.0;
    this.burnout = burnout;

    // ---- drivetrain
    const ratio = this.GEARS[this.gear - 1];
    const rpmGear = ((this.omega[2] + this.omega[3]) * 0.5) * this.FD * ratio * 60 / (2 * Math.PI);
    if (this.gear === 1 && rpmGear < 2400) this.rpm = Math.max(this.IDLE, 1100 + 2500 * throttle);
    else this.rpm = Math.max(this.IDLE, rpmGear);

    let tEng;
    if (this.shift_t > 0) { this.shift_t -= dt; tEng = 0; }
    else tEng = this.torqueAt(this.rpm) * throttle - (14 + 0.0075 * this.rpm) * (1 - 0.85 * throttle);

    const cap = this.CLUTCH_CAP * clutchCap;

    // ---- reverse. Brake held with the car stopped drives the rear wheels backwards
    // through the same drivetrain as forward torque, so it makes real force at the
    // contact patch instead of nudging the body. Braking while moving is untouched:
    // this only engages once the car is slow, after a short hold, and throttle cancels
    // it immediately.
    const revWanted = brake > 0.05 && throttle < 0.05 && this.u < 0.05;
    this.revT = revWanted ? this.revT + dt : 0;
    this.reversing = (revWanted && (this.revT >= this.REV_DELAY || this.u < -0.05)) ? 1 : 0;
    if (this.reversing) {
      // governor, not a clamp: pull falls off over the last metre per second so the car
      // settles at the cap under its own torque. Clamping the body instead charged the
      // rear wheels with spin that dumped back into the car when the brake came off.
      const room = Math.max(0, this.REV_MAX - Math.abs(this.u));
      const f = Math.min(1, room / 1.0);
      tEng = -cap * this.REV_TORQUE * Math.max(0.35, brake) * f;
      this.clutch = 1;
      this.t_drive = tEng;
    } else if (this.gear === 1) {
      tEng = Math.max(-cap, Math.min(cap, tEng));
      this.clutch = Math.max(0, Math.min(1, tEng / this.CLUTCH_CAP));
      this.t_drive = tEng;
    } else { this.clutch = 1; this.t_drive = tEng; }

    // coasting backwards: with u < 0 in a forward gear the engine-braking term is
    // negative and drives the car away. Open the clutch and let it roll.
    if (!this.reversing && this.u < -0.05 && throttle < 0.05) { tEng = 0; this.t_drive = 0; this.clutch = 0; }

    this.ride(dt);

    // ---- tyre forces
    let fxSum = 0, fySum = 0, mz = 0, mp = 0, mr = 0, absAny = 0;
    const c = Math.cos(d), s = Math.sin(d);
    for (let i = 0; i < 4; i++) {
      const xi = this.XS[i], yi = this.YS[i];
      const vxI = this.u - this.r * yi;
      const vyI = this.v + this.r * xi;
      let vxW, vyW;
      if (i < 2) { vxW = vxI * c + vyI * s; vyW = -vxI * s + vyI * c; }
      else { vxW = vxI; vyW = vyI; }

      const vref = Math.max(Math.abs(vxW), 2.0);
      const kT = Math.max(-1.2, Math.min(3.0, (this.omega[i] * this.RW - vxW) / Math.max(Math.abs(vxW), 1.5)));
      const aT = Math.atan2(vyW, Math.max(Math.abs(vxW), 0.8));
      const rate = Math.min(1, vref / this.RELAX * dt);
      this.kap[i] += (kT - this.kap[i]) * rate;
      this.alp[i] += (aT - this.alp[i]) * rate;

      let mu = (i < 2 ? this.MUF : this.MUR) * (1 - this.LOAD_SENS * (this.fz[i] - this.FZ0));
      if (handbrake > 0 && i >= 2) mu *= (1 - this.HB_GRIP_CUT * handbrake);
      mu = Math.max(mu, 0.35);
      const dmax = mu * this.fz[i];
      let fx0 = this.mf(this.kap[i], this.BX, this.CX, dmax, this.EX);
      let fy0 = -this.mf(this.alp[i], this.BY, this.CY, dmax, this.EY);
      const n = dmax > 1e-3 ? Math.hypot(fx0 / dmax, fy0 / dmax) : 0;
      if (n > 1) { fx0 /= n; fy0 /= n; }
      this.fx[i] = fx0; this.fy[i] = fy0;

      let tb = 0;
      if (brake > 0.01 && !this.reversing) tb = (i < 2 ? this.TB_F : this.TB_R) * brake;
      if (burnout && i >= 2) tb *= 0.18;   // the engine overpowers the rear brakes
      if (handbrake > 0 && i >= 2) {
        tb = Math.max(tb, this.TB_R * this.HB_TORQUE * handbrake * (burnout ? 0.18 : 1));
        if (this.kap[i] < -0.10) {
          tb *= Math.max(0.15, Math.min(1, 1 - (-this.kap[i] - 0.10) / 0.10));
          absAny = 1;
        }
      }
      let tDrv = 0;
      if (i >= 2) tDrv = this.t_drive * ratio * this.FD * this.EFF / 2;
      const ieff = this.IW + (i >= 2 ? this.IENG * (ratio * this.FD) ** 2 / 2 : 0);

      let res = tDrv - fx0 * this.RW;
      if (tb > 0) res -= tb * (this.omega[i] > 0.05 ? 1 : (this.omega[i] < -0.05 ? -1 : 0));
      let nw = this.omega[i] + res / ieff * dt;
      if (tb > 0 && Math.abs(this.omega[i]) < 0.4 && Math.abs(tDrv) < tb) nw = 0;
      this.omega[i] = nw;

      let fxb, fyb;
      if (i < 2) { fxb = fx0 * c - fy0 * s; fyb = fx0 * s + fy0 * c; }
      else { fxb = fx0; fyb = fy0; }
      fxSum += fxb; fySum += fyb;
      mz += xi * fyb - yi * fxb;
      mp += fxb * this.HCG;
      mr += fyb * this.HCG;
    }

    this.abs_on = absAny;
    this.m_pitch = mp;
    this.m_roll = mr;
    fxSum -= this.DRAG_C * this.u * Math.abs(this.u);
    fySum -= this.DRAG_C * this.v * Math.abs(this.v) * 0.5;

    // ---- planar rigid body
    this.u += (fxSum / this.M + this.v * this.r) * dt;
    this.v += (fySum / this.M - this.u * this.r) * dt;
    this.r += (mz / this.IZ) * dt;
    this.ax = fxSum / this.M;
    this.ay = fySum / this.M;

    // the standstill deadband must not run while reverse is engaged: throttle is 0 and
    // the car is slow by definition, so it would zero every metre reverse earns.
    if (Math.abs(this.u) < 0.05 && Math.abs(this.v) < 0.05 && throttle < 0.02 && !this.reversing) {
      this.u = 0; this.v = 0; this.r = 0;
    }

    // the rear wheels may not spin faster than the road while reversing: the tyre model
    // is saturated in reverse, so extra spin is stored energy that comes back as body
    // speed the instant reverse disengages.
    if (this.reversing) {
      for (let i = 2; i < 4; i++) {
        const target = this.u / this.RW;
        if (this.omega[i] < target) this.omega[i] += (target - this.omega[i]) * Math.min(1, dt * 12);
      }
    }
    if (this.reversing && this.u < -this.REV_MAX) this.u = -this.REV_MAX;
    // reverse released: coast down like a car in gear, about 1 m/s^2, so letting go of
    // the brake ends the reverse instead of leaving it running at 15 km/h for ever.
    if (!this.reversing && this.u < 0 && throttle < 0.05 && brake < 0.05) this.u = Math.min(0, this.u + 1.0 * dt);
    this.x += (this.u * Math.cos(this.psi) - this.v * Math.sin(this.psi)) * dt;
    this.y += (this.u * Math.sin(this.psi) + this.v * Math.cos(this.psi)) * dt;
    this.psi += this.r * dt;

    if (this.shift_lock > 0) this.shift_lock -= dt;
    if (this.shift_t <= 0 && this.shift_lock <= 0 && !burnout) {   // no upshift while the tyres are spinning
      if (this.rpm > this.SHIFT_UP && this.gear < this.GEARS.length) { this.gear++; this.shift_t = 0.24; this.shift_lock = 1.1; }
      else if (this.rpm < this.SHIFT_DOWN && this.gear > 1) { this.gear--; this.shift_t = 0.24; this.shift_lock = 1.1; }
    }
    this.shifting = this.shift_t > 0 ? 1 : 0;
    this.mflow = (0.85 * 1.6e-3 * (this.rpm / 120) * 1.18 * (0.25 + 0.75 * throttle)
                  * (1 - 0.85 * this.shifting));

    for (let i = 0; i < 4; i++) this.spin[i] += this.omega[i] * dt;
    return this;
  }

  // per-wheel contact patch in the body frame, for the smoke emitters
  contactPatches() {
    return [0, 1, 2, 3].map(i => ({
      x: this.XS[i],
      y: this.YS[i],
      z: 0,
      slipRatio: this.kap[i],
      slipAngle: this.alp[i],
      load: this.fz[i],
      omega: this.omega[i],
    }));
  }

  state() {
    return {
      x: this.x, y: this.y, psi: this.psi,
      u: this.u, v: this.v, r: this.r,
      roll: this.ph, pitch: this.th, heave: this.zs,
      rollDeg: this.ph * 180 / Math.PI,
      ax: this.ax, ay: this.ay,
      speed: Math.hypot(this.u, this.v),
      beta: Math.atan2(this.v, Math.max(Math.abs(this.u), 0.5)) * 180 / Math.PI,
      spin: this.spin, steerAngle: this.steer,
      gear: this.gear, rpm: this.rpm, reversing: this.reversing ? 1 : 0,
      tipped: this.tipped, mflow: this.mflow, burnout: this.burnout,
    };
  }
}

export { G };
