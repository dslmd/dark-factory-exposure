// motion.js: small, tested helpers for SVG animation. Copy this file into the job
// (cp harness/patterns/motion.js jobs/<slug>/src/parts/motion.js) and load it before every other
// part; harness/bin/df-bundle inlines it, so the deliverable stays one self-contained file.
// Never link harness/patterns/motion.js itself from a page.
// Everything is driven by ONE clock: every pose is a pure function of the loop phase.
// Test: node harness/patterns/motion.test.js

const SVGNS = 'http://www.w3.org/2000/svg';

// Run draw(phase, t) every frame. phase goes 0 -> 1 once per period P seconds, so anything
// built from whole turns of phase (an angle of 2*PI*k*phase with k an integer) loops seamlessly.
function loop(P, draw) {
  if (typeof window !== 'undefined') window.__loopPeriod = P;   // web-check reads it to check the loop point
  function frame(ms) {
    requestAnimationFrame(frame);          // schedule first: an error in one frame does not stop the loop
    const t = ms / 1000;
    draw((t % P) / P, t);
  }
  requestAnimationFrame(frame);
}

// Point at angle a (radians) on a circle. SVG y points down, so a growing angle turns clockwise
// on screen. a = 0 is to the right of the centre, a = PI/2 straight below it.
function onCircle(cx, cy, r, a) { return [cx + r * Math.cos(a), cy + r * Math.sin(a)]; }

// Rotate an element (or <g>) about the pivot (cx, cy) in its own user space.
function rotate(node, deg, cx, cy) { node.setAttribute('transform', `rotate(${deg} ${cx} ${cy})`); }

// Move an element by (dx, dy), optionally rotating it about its local origin.
function place(node, dx, dy, deg = 0) { node.setAttribute('transform', `translate(${dx} ${dy}) rotate(${deg})`); }

// Set a <line> from point p to point q.
function setLine(node, p, q) {
  node.setAttribute('x1', p[0]); node.setAttribute('y1', p[1]);
  node.setAttribute('x2', q[0]); node.setAttribute('y2', q[1]);
}

// Two-bone limb (thigh + shin, upper arm + forearm) rooted at `root`, reaching for `tip`.
// Returns [joint, end]: the knee/elbow and where the limb ends (= tip when it is in reach; when it
// is not, the limb straightens toward tip and a console error says so once). Segment lengths always
// stay L1 and L2. Size them before drawing: L1+L2 must be at least the largest root-to-tip distance
// over the loop (for a hand turning a crank: shoulder to the handle at its farthest point) and |L1-L2| at most the smallest.
// bend picks the side of the knee: for a hip above a foot, bend = -1 puts the knee toward +x
// (a figure facing right), bend = +1 toward -x.
function limb(root, tip, L1, L2, bend = -1) {
  const [hx, hy] = root;
  const dx = tip[0] - hx, dy = tip[1] - hy;
  const dist = Math.hypot(dx, dy) || 1e-6;
  if (dist > (L1 + L2) * 1.02 && !limb.reported) {   // reported once, as an error, so web-check fails on it
    limb.reported = true;
    console.error(`limb: target is ${dist.toFixed(0)} from the root but L1+L2 is ${L1 + L2}, so the hand or foot floats off it. ` +
      `Make L1+L2 at least the largest root-to-target distance over the whole loop (${Math.ceil(dist)} here), or move the root closer.`);
  }
  const ux = dx / dist, uy = dy / dist;
  const d = Math.min(Math.max(dist, Math.abs(L1 - L2) + 1e-6), L1 + L2 - 1e-6);
  const a = (L1 * L1 - L2 * L2 + d * d) / (2 * d);
  const h = Math.sqrt(Math.max(0, L1 * L1 - a * a));
  const joint = [hx + a * ux - bend * h * uy, hy + a * uy + bend * h * ux];
  const jx = d === dist ? tip[0] - joint[0] : hx + d * ux - joint[0];
  const jy = d === dist ? tip[1] - joint[1] : hy + d * uy - joint[1];
  const jl = Math.hypot(jx, jy) || 1e-6;
  const end = [joint[0] + (L2 * jx) / jl, joint[1] + (L2 * jy) / jl];
  return [joint, end];
}

// Something round that rolls along the ground without slipping turns by distance / R radians. For a
// seamless loop the distance travelled per period must be a whole number of turns AND a whole number of
// ground tiles: pick n turns per loop, distance per loop = n * 2 * PI * R, ground tile = that distance / k.
function rollDeg(distance, R) { return (distance / R) * 180 / Math.PI; }

// Scroll a repeating ground/background strip (drawn at least one tile wider than the view).
function scroll(node, distance, tile) { node.setAttribute('transform', `translate(${-(distance % tile)} 0)`); }

// Smooth up-down bob: k bobs per loop, amplitude A. One bob per push or per passing wave: a body moved
// by two limbs that take turns bobs twice per cycle; a sailboat bobs once per wave that passes under it.
function bob(phase, A, k = 2) { return A * Math.sin(2 * Math.PI * k * phase); }

// Create an SVG element: svgEl('circle', {cx: 10, cy: 10, r: 5, fill: '#333'}, parent)
function svgEl(tag, attrs = {}, parent = null) {
  const node = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (parent) parent.appendChild(node);
  return node;
}

if (typeof module !== 'undefined') module.exports = { loop, onCircle, rotate, place, setLine, limb, rollDeg, scroll, bob, svgEl };
