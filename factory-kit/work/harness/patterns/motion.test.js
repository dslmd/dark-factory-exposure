// node harness/patterns/motion.test.js : checks the geometry helpers in motion.js
'use strict';
const assert = require('node:assert');
const { onCircle, limb, rollDeg, bob } = require('./motion.js');
const near = (a, b, eps = 1e-6) => Math.abs(a - b) < eps;
const len = (p, q) => Math.hypot(q[0] - p[0], q[1] - p[1]);

// onCircle: a = PI/2 is straight below the centre (SVG y down)
const b = onCircle(0, 0, 10, Math.PI / 2);
assert(near(b[0], 0) && near(b[1], 10), 'onCircle below');

// limb in reach: both segment lengths kept, end exactly at tip, knee to +x for bend -1
for (const tip of [[0, 10], [3, 9], [-4, 8], [5, 2]]) {
  const [j, e] = limb([0, 0], tip, 6, 6, -1);
  assert(near(len([0, 0], j), 6, 1e-6), `thigh length ${tip}`);
  assert(near(len(j, e), 6, 1e-6), `shin length ${tip}`);
  assert(near(e[0], tip[0], 1e-6) && near(e[1], tip[1], 1e-6), `reaches ${tip}`);
}
assert(limb([0, 0], [0, 10], 6, 6, -1)[0][0] > 0, 'bend -1 puts the knee toward +x');
assert(limb([0, 0], [0, 10], 6, 6, +1)[0][0] < 0, 'bend +1 puts the knee toward -x');

// limb out of reach: straight toward the tip, lengths kept, never NaN
const [j2, e2] = limb([0, 0], [0, 30], 6, 6, -1);
assert(near(len([0, 0], j2), 6, 1e-3) && near(len(j2, e2), 6, 1e-3), 'lengths kept when out of reach');
assert(e2[1] > 11.9 && Math.abs(e2[0]) < 1e-2, 'straightens toward the tip');
const [j3] = limb([0, 0], [0, 0], 6, 6, -1);
assert(Number.isFinite(j3[0]) && Number.isFinite(j3[1]), 'no NaN at zero distance');

// rolling: one full turn after travelling one circumference
assert(near(rollDeg(2 * Math.PI * 7, 7), 360), 'rollDeg');
// bob loops
assert(near(bob(0, 3), bob(1, 3)), 'bob loops');
console.log('motion.js: all checks pass');
