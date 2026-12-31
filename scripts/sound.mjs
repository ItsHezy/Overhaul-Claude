// Sound manager for browser games (three.js, canvas, plain web). No library. Reads sounds.json from sound_kit.py and music_kit.py.
//
//   import { createSound } from './sound.mjs';
//   const sound = await createSound('sounds/', { settings: { coin: { voices: 4 }, hit: { range: 60, duck: 3 } } });
//   sound.play('ui_click');                       flat
//   sound.play('hit', { at: mesh.position });     in the world, any { x, y, z }
//   sound.combo('coin');                          every coin in a row one step higher
//   const fire = sound.loop('fire', { at });      fire.move(position), fire.pitch(1.2), fire.stop(0.5)
//   sound.music('music_cozy', 2);                 cross-fade in 2 seconds, null stops
//   sound.layers('cozy', { drums: 0 }, 2);        the separate tracks of a song, started on the same sample
//   sound.level('drums', 1, 1);                   drums in
//   sound.listen(camera);                         every frame, a three.js camera
//   sound.setVolume('music', 0.6);                0 to 1, for the settings menu
//
// Browsers allow sound only after the first tap or key. Everything before that is dropped, music starts by itself as soon as it may.

const STEPS = [0, 2, 4, 7, 9, 12, 14, 16];
const BUS = { ui: 'ui', hover: 'ui', coin: 'ui', reward: 'ui', sting: 'ui', riser: 'ui', music: 'music', track: 'music', bed: 'ambience', machine: 'world' };
const db = (v) => 10 ** (v / 20);
const COMING = Float32Array.from({ length: 32 }, (_, i) => Math.sin((i / 31) * Math.PI / 2)); // equal power: no hole in the middle of a cross-fade

export async function createSound(folder, { settings = {}, type = 'ogg', context = null } = {}) {
  const ac = context ?? new AudioContext({ latencyHint: 'interactive' });
  const book = (await (await fetch(folder + 'sounds.json')).json()).sounds;
  const limiter = new DynamicsCompressorNode(ac, { threshold: -3, knee: 0, ratio: 20, attack: 0.002, release: 0.1 });
  limiter.connect(ac.destination);
  const master = new GainNode(ac);
  master.connect(limiter);
  const buses = { master };
  for (const name of ['ui', 'world', 'ambience', 'voice', 'music']) (buses[name] = new GainNode(ac)).connect(master);
  const ducker = new GainNode(ac);
  ducker.connect(buses.music);

  const buffers = new Map();
  const file = (name) => {
    if (!buffers.has(name)) {
      buffers.set(name, fetch(`${folder}${name}.${type}`).then((r) => {
        if (!r.ok) throw new Error(`${name}.${type}: ${r.status}`);
        return r.arrayBuffer();
      }).then((b) => ac.decodeAudioData(b)));
    }
    return buffers.get(name);
  };
  // short sounds now, long ones when they are needed
  const ready = {};
  const missing = [];
  await Promise.all(Object.entries(book).filter(([, e]) => !e.loop).flatMap(([name, e]) => e.files.map(async (f, i) => {
    try { (ready[name] ??= [])[i] = await file(f); } catch (problem) { missing.push(String(problem.message)); }
  })));
  if (missing.length) console.warn('sounds missing:', missing.join(', '));

  const unlock = () => ac.resume();
  if (ac.state === 'suspended') for (const e of ['pointerup', 'keydown', 'touchend']) globalThis.addEventListener?.(e, unlock, { passive: true });
  globalThis.document?.addEventListener('visibilitychange', () => (document.hidden ? ac.suspend() : ac.resume()));

  const state = {};
  const ear = { x: 0, y: 0, z: 0 };
  const of = (name) => ({ voices: 4, cooldown: 0.035, pitch: ['ui', 'coin', 'reward', 'sting'].includes(book[name]?.job) ? 0 : 0.6, range: 80, near: 4, bus: BUS[book[name]?.job] ?? 'world', db: 0, ...settings[name] });
  const spot = (at, s) => new PannerNode(ac, { panningModel: 'equalpower', distanceModel: 'inverse', refDistance: s.near, rolloffFactor: 1, positionX: at.x, positionY: at.y, positionZ: at.z });

  const api = {
    context: ac,
    buses,
    names: Object.keys(book),
    play(name, { at = null, step = 0, db: more = 0 } = {}) {
      const list = ready[name];
      if (!list) { console.warn(`sound '${name}' does not exist`); return null; }
      if (ac.state !== 'running') return null;
      const s = of(name);
      const my = (state[name] ??= { last: -1, variation: -1, live: [] });
      const now = ac.currentTime;
      if (now - my.last < s.cooldown) return null;
      if (at && Math.hypot(at.x - ear.x, at.y - ear.y, at.z - ear.z) > s.range) return null;
      my.last = now;
      let v = Math.floor(Math.random() * list.length);
      if (list.length > 1 && v === my.variation) v = (v + 1) % list.length;
      my.variation = v;
      if (my.live.length >= s.voices) {
        const oldest = my.live.shift(); // fades in 15 ms, a hard stop would click
        oldest.volume.gain.setTargetAtTime(0, now, 0.004);
        oldest.source.stop(now + 0.02);
      }
      const semitones = step + (Math.random() * 2 - 1) * s.pitch;
      const source = new AudioBufferSourceNode(ac, { buffer: list[v], playbackRate: 2 ** (semitones / 12) });
      const volume = new GainNode(ac, { gain: db(s.db + more + (list.length > 1 ? Math.random() * 1.8 - 1.2 : 0)) });
      source.connect(volume);
      if (at) volume.connect(spot(at, s)).connect(buses[s.bus]);
      else volume.connect(buses[s.bus]);
      const voice = { source, volume };
      my.live.push(voice);
      source.onended = () => { const i = my.live.indexOf(voice); if (i >= 0) my.live.splice(i, 1); };
      source.start();
      if (s.duck) api.duck(s.duck, s.hold);
      return source;
    },
    combo(name, options = {}, patience = 1.2) {
      const c = (state['combo ' + name] ??= { at: -10, step: -1 });
      c.step = ac.currentTime - c.at > patience ? 0 : Math.min(c.step + 1, STEPS.length - 1);
      c.at = ac.currentTime;
      api.play(name, { ...options, step: STEPS[c.step] });
      return c.step + 1;
    },
    loop(name, { at = null, fade = 0.4, volume = 1 } = {}) {
      const s = of(name);
      const gain = new GainNode(ac, { gain: 0 });
      const panner = at ? spot(at, s) : null;
      (panner ? gain.connect(panner) : gain).connect(name.startsWith('music') || name.startsWith('track') ? ducker : buses[s.bus]);
      let source = null, gone = false, rate = 1;
      const begun = (async () => {
        const buffer = await file(book[name].files[0]);
        return (when = 0) => {
          if (gone) return;
          source = new AudioBufferSourceNode(ac, { buffer, loop: true, playbackRate: rate });
          source.connect(gain);
          source.start(when);
          gain.gain.setValueCurveAtTime(COMING.map((v) => v * volume * db(s.db)), Math.max(when, ac.currentTime), fade);
        };
      })();
      const handle = {
        begun,
        pitch(r) { rate = r; source?.playbackRate.setTargetAtTime(r, ac.currentTime, 0.05); },
        volume(v, seconds = 0.2) { gain.gain.cancelScheduledValues(ac.currentTime); gain.gain.setTargetAtTime(v * db(s.db), ac.currentTime, seconds / 3); },
        move(p) { if (panner) { panner.positionX.value = p.x; panner.positionY.value = p.y; panner.positionZ.value = p.z; } },
        stop(seconds = 0.4) {
          gone = true;
          const now = ac.currentTime, from = gain.gain.value;
          gain.gain.cancelScheduledValues(now);
          gain.gain.setValueCurveAtTime(COMING.map((_, i) => from * COMING[31 - i]), now, Math.max(seconds, 0.02));
          source?.stop(now + seconds + 0.05);
        },
      };
      begun.then((start) => { if (!handle.together) start(); }).catch((e) => console.warn(String(e)));
      return handle;
    },
    music(name, seconds = 2) {
      for (const h of Object.values(state.song ?? {})) h.stop(seconds);
      state.song = name ? { mix: api.loop(name, { fade: seconds }) } : {};
    },
    async layers(song, levels = {}, seconds = 2) {
      for (const h of Object.values(state.song ?? {})) h.stop(seconds);
      const tracks = Object.keys(book).filter((n) => n.startsWith(`track_${song}_`));
      const mine = (state.song = {});
      for (const t of tracks) {
        const part = t.slice(`track_${song}_`.length);
        mine[part] = api.loop(t, { fade: seconds, volume: levels[part] ?? 1 });
        mine[part].together = true;
      }
      const starts = await Promise.all(Object.values(mine).map((h) => h.begun));
      const when = ac.currentTime + 0.1;
      if (state.song === mine) for (const start of starts) start(when);
    },
    level(track, value, seconds = 1) { state.song?.[track]?.volume(value, seconds); },
    duck(decibels, hold = 0.15) {
      const now = ac.currentTime, g = ducker.gain;
      if (state.duck && now < state.duck.till && state.duck.db > decibels) return;
      state.duck = { db: decibels, till: now + hold };
      g.cancelScheduledValues(now);
      g.setTargetAtTime(db(-decibels), now, 0.02);
      g.setTargetAtTime(1, now + 0.05 + hold, 0.2);
    },
    listen(camera) {
      const m = camera.matrixWorld.elements, l = ac.listener;
      [ear.x, ear.y, ear.z] = [m[12], m[13], m[14]];
      if (l.positionX) {
        [l.positionX.value, l.positionY.value, l.positionZ.value] = [m[12], m[13], m[14]];
        [l.forwardX.value, l.forwardY.value, l.forwardZ.value] = [-m[8], -m[9], -m[10]];
        [l.upX.value, l.upY.value, l.upZ.value] = [m[4], m[5], m[6]];
      } else { // Firefox
        l.setPosition(m[12], m[13], m[14]);
        l.setOrientation(-m[8], -m[9], -m[10], m[4], m[5], m[6]);
      }
    },
    setVolume(bus, value) { buses[bus].gain.setTargetAtTime(value * value, ac.currentTime, 0.02); }, // squared: half the slider sounds like half
  };
  return api;
}
