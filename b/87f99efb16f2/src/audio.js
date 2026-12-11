// Sarabium audio plumbing. Nothing plays until the first touch: iOS will not start an
// AudioContext without a gesture, so the context is created inside the unlock handler.
// The files are Abdelrahman's pack (audio/*.ogg, Opus 48 kHz mono). Nothing here
// synthesises a sound: this file only routes, layers and crossfades his recordings.
//
// Buses: engine, tyres, impacts, ambience, ui. Every sound hangs off one of them, so a
// single gain per bus balances the mix and the master gain sits above all five.

const ENGINE_PROFILE = 'inline4';   // the 190E is a four

const ONE_SHOTS = [
  'blow_off', 'crackle_1', 'crackle_2', 'crackle_3', 'crackle_4',
];

const LOOPS = [
  'engine_inline4_idle', 'engine_inline4_low', 'engine_inline4_high',
  'tyre_squeal', 'brake_squeal', 'handbrake_scrub', 'road_noise', 'turbo_spool',
];

const BUS_GAIN = { engine: 0.85, tyres: 0.75, impacts: 0.9, ambience: 0.4, ui: 0.5 };

const clamp01 = v => (v < 0 ? 0 : v > 1 ? 1 : v);

export function createAudio(opts = {}) {
  const base = opts.base || './audio/';
  const idleRpm = opts.idleRpm || 900;
  const redlineRpm = opts.redlineRpm || 6500;

  let ctx = null, master = null, buses = null;
  let unlocked = false, loaded = false, loadPromise = null;
  const buffers = {};
  const loops = {};          // name -> { src, gain }
  let engine = null;         // { idle, low, high }
  let lastThrottle = 0, lastRpmNorm = 0, lastBackfire = 0;

  function ensure() {
    if (ctx) return ctx;
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return null;
    ctx = new AC();
    master = ctx.createGain();
    master.gain.value = 0.9;
    master.connect(ctx.destination);
    buses = {};
    for (const name of Object.keys(BUS_GAIN)) {
      const g = ctx.createGain();
      g.gain.value = BUS_GAIN[name];
      g.connect(master);
      buses[name] = g;
    }
    return ctx;
  }

  async function fetchBuffer(name) {
    const url = base + name + '.ogg';
    const r = await fetch(url);
    if (!r.ok) throw new Error('audio ' + url + ' ' + r.status);
    const ab = await r.arrayBuffer();
    return await ctx.decodeAudioData(ab);
  }

  async function load() {
    if (loadPromise) return loadPromise;
    ensure();
    if (!ctx) return null;
    const names = LOOPS.concat(ONE_SHOTS);
    loadPromise = Promise.all(names.map(async n => {
      try { buffers[n] = await fetchBuffer(n); } catch (e) { /* one missing file must not mute the rest */ }
    })).then(() => { loaded = true; return buffers; });
    return loadPromise;
  }

  function startLoop(name, bus, rate = 1, gain = 0) {
    if (!buffers[name] || !ctx) return null;
    const src = ctx.createBufferSource();
    src.buffer = buffers[name];
    src.loop = true;
    src.playbackRate.value = rate;
    const g = ctx.createGain();
    g.gain.value = gain;
    src.connect(g);
    g.connect(buses[bus]);
    src.start(0, Math.random() * Math.min(0.4, buffers[name].duration));
    const entry = { src, gain: g };
    loops[name] = entry;
    return entry;
  }

  function playOneShot(name, bus, gain = 1, rate = 1) {
    if (!unlocked || !buffers[name] || !ctx) return;
    const src = ctx.createBufferSource();
    src.buffer = buffers[name];
    src.playbackRate.value = rate;
    const g = ctx.createGain();
    g.gain.value = gain;
    src.connect(g);
    g.connect(buses[bus]);
    src.start(0);
  }

  function setGain(entry, value, tc = 0.06) {
    if (!entry) return;
    entry.gain.gain.setTargetAtTime(value, ctx.currentTime, tc);
  }

  // called from the first touch/pointerdown/keydown, once
  async function unlock() {
    if (unlocked) return;
    ensure();
    if (!ctx) return;
    // Do not await resume(): in some engines the promise stays pending until the gesture
    // that started us is a real user activation, and awaiting it here would block the
    // buffer load behind it. Load first, resume in the background; the context starts
    // producing sound as soon as the browser lets it.
    if (ctx.state === 'suspended') { try { ctx.resume().catch(() => {}); } catch (e) {} }
    unlocked = true;
    await load();
    engine = {
      idle: startLoop('engine_' + ENGINE_PROFILE + '_idle', 'engine', 1, 0),
      low: startLoop('engine_' + ENGINE_PROFILE + '_low', 'engine', 1, 0),
      high: startLoop('engine_' + ENGINE_PROFILE + '_high', 'engine', 1, 0),
    };
    startLoop('tyre_squeal', 'tyres', 1, 0);
    startLoop('brake_squeal', 'tyres', 1, 0);
    startLoop('handbrake_scrub', 'tyres', 1, 0);
    startLoop('road_noise', 'ambience', 1, 0);
    startLoop('turbo_spool', 'engine', 1, 0);
  }

  // s is carSim.state(); input is the same {throttle, brake, handbrake, steer} the sim reads
  function update(s, input) {
    if (!unlocked || !ctx || !s) return;
    const speed = s.speed || 0;                       // m/s
    const kmh = speed * 3.6;
    const rpm = s.rpm || idleRpm;
    const n = clamp01((rpm - idleRpm) / Math.max(1, redlineRpm - idleRpm));
    const throttle = input ? input.throttle : 0;
    const brake = input ? input.brake : 0;
    const hb = input ? input.handbrake : 0;

    // --- engine: three loops crossfaded by rpm. Idle owns everything below a quarter of
    // the range, high takes over from about 55%, low fills the middle.
    if (engine) {
      const wIdle = clamp01((0.30 - n) / 0.30);
      const wHigh = clamp01((n - 0.55) / 0.45);
      const wLow = clamp01(1 - wIdle - wHigh);
      const loud = 0.35 + 0.65 * Math.max(throttle, 0.15);
      setGain(engine.idle, 0.55 * wIdle * loud, 0.05);
      setGain(engine.low, 0.75 * wLow * loud, 0.05);
      setGain(engine.high, 0.85 * wHigh * loud, 0.05);
      if (engine.idle) engine.idle.src.playbackRate.setTargetAtTime(0.94 + 0.16 * n, ctx.currentTime, 0.08);
      if (engine.low) engine.low.src.playbackRate.setTargetAtTime(0.9 + 0.3 * n, ctx.currentTime, 0.08);
      if (engine.high) engine.high.src.playbackRate.setTargetAtTime(0.92 + 0.28 * n, ctx.currentTime, 0.08);
      // hard-cut backfire on lift-off above 2.5k rpm: the engine ducks for 120 ms and a
      // crackle fires over the top, so it does not read as one flat sample dropping.
      const now = ctx.currentTime;
      if (lastThrottle > 0.5 && throttle < 0.1 && rpm > 2500 && now - lastBackfire > 0.25) {
        lastBackfire = now;
        const pick = 'crackle_' + (1 + Math.floor(Math.random() * 4));
        playOneShot(pick, 'impacts', 0.5, 0.95 + Math.random() * 0.15);
        if (buffers['blow_off'] && Math.random() < 0.35) playOneShot('blow_off', 'impacts', 0.35);
        if (engine.idle) engine.idle.gain.gain.setTargetAtTime(0, now, 0.02);
      }
      if (loops['turbo_spool']) {
        const spool = clamp01((n - 0.45) / 0.55) * clamp01(throttle);
        setGain(loops['turbo_spool'], 0.3 * spool, 0.1);
      }
    }

    // --- tyres: squeal rises with rear slip; brake squeal under braking at low speed;
    // handbrake scrub while the handbrake is on and the car is moving.
    const slipDeg = Math.abs(s.beta || 0);
    if (loops['tyre_squeal']) {
      const w = clamp01((slipDeg - 4) / 18) * clamp01(kmh / 20);
      setGain(loops['tyre_squeal'], 0.7 * w, 0.08);
      loops['tyre_squeal'].src.playbackRate.setTargetAtTime(0.9 + 0.5 * clamp01(slipDeg / 25), ctx.currentTime, 0.1);
    }
    if (loops['brake_squeal']) {
      const w = brake > 0.4 && kmh > 3 && kmh < 35 ? clamp01((35 - kmh) / 32) : 0;
      setGain(loops['brake_squeal'], 0.4 * w, 0.1);
    }
    if (loops['handbrake_scrub']) {
      const w = hb > 0.5 && kmh > 4 ? clamp01(kmh / 30) : 0;
      setGain(loops['handbrake_scrub'], 0.55 * w, 0.08);
    }

    // --- ambience: road noise with speed
    if (loops['road_noise']) {
      // Sidechain: the ambience bus ducks under the engine. 5 dB is a factor of 0.56, and
      // the 0.25 s time constant keeps it from pumping at idle. Engine, tyres and impacts
      // keep their own gains; only the road bed moves.
      const engineLevel = clamp01(0.35 + 0.65 * Math.max(throttle, 0.15));
      const duck = 1 - 0.44 * engineLevel;
      setGain(loops['road_noise'], 0.35 * clamp01(kmh / 70) * duck, 0.25);
    }

    lastThrottle = throttle;
    lastRpmNorm = n;
  }

  // Hooks for the effects work. The pack has no impact or UI click file yet, and we are not
  // synthesising our own audio, so these route to whatever is plugged in and do nothing
  // until then. Wire the call sites now; drop the files in later and set onImpact/onUI.
  let onImpact = null, onUI = null;
  function impact(strength) { if (unlocked && onImpact) onImpact(clamp01(strength)); }
  function ui() { if (unlocked && onUI) onUI(); }
  function setHandlers(h = {}) { onImpact = h.impact || null; onUI = h.ui || null; }

  function setMuted(m) { if (master) master.gain.setTargetAtTime(m ? 0 : 1, ctx.currentTime, 0.05); }

  return { unlock, update, impact, ui, setHandlers, setMuted, load, get ready() { return unlocked && loaded; } };
}

// Credits text for the in-game panel. CC BY 3.0 requires these names and the licence link.
export const CREDITS_HTML = `
<div class="credits">
  <h3>Credits</h3>
  <p>Engine recordings: ELLOSEE, backpain4, Lancia Thema Semiz, chickinsaw — via Wikimedia Commons,
  licensed <a href="https://creativecommons.org/licenses/by/3.0/" target="_blank" rel="noopener">CC BY 3.0</a>.
  Modified: trimmed to a steady region, loop crossfade, mono.</p>
  <p>All other sound effects and visual effects: Abdelrahman, Sarabium project.</p>
</div>`;
