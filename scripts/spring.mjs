// Springs for the web and for every tool that only knows curves.
//
//   node spring.mjs pop                     prints overshoot, duration and a CSS linear() curve
//   node spring.mjs 800 0.6                 stiffness and damping by hand
//   import { spring, css, run } from './spring.mjs'
//     el.animate([{ scale: 0.6 }, { scale: 1 }], css('pop'));                  Web Animations
//     const s = run(0, value => { el.style.scale = value }, 'pop'); s.to(1);    keeps its speed when the goal changes
//
// Respect prefers-reduced-motion: css() and run() then do not overshoot.

export const PRESETS = { // stiffness, damping
  snap: [1400, 0.9], move: [700, 0.9], calm: [300, 0.9], pop: [800, 0.6], bounce: [380, 0.5], fade: [1600, 1],
};
const reduced = () => typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
const pick = kind => { const [k, z] = Array.isArray(kind) ? kind : PRESETS[kind] ?? PRESETS.move; return [k, reduced() ? Math.max(z, 1) : z]; };

/** Exact step: distance x to the goal, speed v, after dt seconds. */
export function step(x, v, dt, k, z) {
  const w = Math.sqrt(k);
  if (z < 0.999) {
    const d = w * Math.sqrt(1 - z * z), e = Math.exp(-z * w * dt), c = Math.cos(d * dt), s = Math.sin(d * dt), b = (v + z * w * x) / d;
    return [e * (x * c + b * s), e * (d * (b * c - x * s) - z * w * (x * c + b * s))];
  }
  const e = Math.exp(-w * dt), b = v + w * x;
  return [e * (x + b * dt), e * (b - w * (x + b * dt))];
}

export function spring(kind = 'move') {
  const [k, z] = pick(kind), w = Math.sqrt(k);
  let duration = 0;
  for (let t = 0; t < 4; t += 1 / 240) if (Math.abs(step(-1, 0, t, k, z)[0]) > 0.002) duration = t;
  return { stiffness: k, damping: z, duration, overshoot: z < 1 ? Math.exp(-z * Math.PI / Math.sqrt(1 - z * z)) : 0, at: t => 1 + step(-1, 0, t, k, z)[0], frequency: w / (2 * Math.PI) };
}

/** Options for element.animate() or a CSS transition. */
export function css(kind = 'move', points = 32) {
  const s = spring(kind);
  const list = Array.from({ length: points + 1 }, (_, i) => +(i === points ? 1 : s.at(s.duration * i / points)).toFixed(4));
  return { duration: Math.round(s.duration * 1000), easing: `linear(${list.join(', ')})`, fill: 'both' };
}

export function run(value, set, kind = 'move') {
  let goal = value, x = 0, v = 0, last = 0, busy = false;
  const [k, z] = pick(kind);
  const tick = now => {
    [x, v] = step(x, v, Math.min((now - last) / 1000, 0.1), k, z); last = now;
    busy = Math.abs(x) > 1e-4 || Math.abs(v) > 1e-2;
    set(busy ? goal + x : goal);
    if (busy) requestAnimationFrame(tick); else x = v = 0;
  };
  return { to(next) { x += goal - next; goal = next; if (!busy) { busy = true; last = performance.now(); requestAnimationFrame(tick); } } };
}

if (typeof process !== 'undefined' && process.argv?.[1]?.endsWith('spring.mjs')) {
  const [a, b] = process.argv.slice(2);
  const all = a ? [[a, b ? [+a, +b] : a]] : Object.keys(PRESETS).map(name => [name, name]);
  for (const [name, kind] of all) {
    const s = spring(kind);
    console.log(`${name}: stiffness ${s.stiffness}, damping ${s.damping} -> ${Math.round(s.overshoot * 100)}% past the goal, still after ${s.duration.toFixed(2)} s`);
    if (a) console.log(`transition: scale ${Math.round(s.duration * 1000)}ms ${css(kind).easing};`);
  }
}
