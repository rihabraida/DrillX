import assert from 'node:assert/strict';
import {
  analyse,
  defaults,
  capacity,
  demo,
  propose,
  validatePlan,
  describe,
} from '../static/sampling-core.mjs';
import { profile } from '../static/log-viewer.mjs';
const d = demo(),
  c = { ...defaults },
  a = analyse(d, c),
  plan = propose(a, c);
assert.equal(plan.length, 10);
assert.equal(plan.filter((p) => p.kind === 'control').length, 2);
assert.deepEqual(propose(a, c), plan);
assert.deepEqual(validatePlan(a, c, plan), plan);
assert.equal(capacity({ ...c, budget: 0.3, cost: 0.1 }), 3);
assert.equal(propose(a, { ...c, budget: 0 }).length, 0);
assert.throws(() => capacity({ ...c, cost: 0.001 }), /parameters/);
assert.throws(() => capacity({ ...c, confirm: true }), /reference/);
assert.throws(() => validatePlan(a, { ...c, count: 3 }, plan), /capacity/);
assert.throws(() => validatePlan(a, c, [plan[0], plan[0]]), /overlap/);
assert.throws(() => describe(a, c, 1, 1.1), /bounds/);
const gaps = demo();
gaps.processed.splice(20, 5);
assert.throws(() => describe(analyse(gaps, c), c, 0.8, 1.6), /missing/);
const cfg = { ...c, contacts: '3; 8; 12', resolution: 0.4 };
const b = analyse(d, cfg);
assert.equal(b.units.length, 4);
assert.equal(describe(b, cfg, 2.75, 3.25).kind, 'contact');
assert.ok(propose(b, cfg).every((x) => x.kind !== 'contact' && x.end - x.start >= 0.39999));
assert.throws(() => analyse(d, { ...c, contacts: '3;2' }), /contacts/);
const flagged = demo();
flagged.processed[5].qc_flags = ['QC'];
assert.throws(() => describe(analyse(flagged, { ...c, exclude: true }), c, 0.15, 0.45), /missing/);
assert.ok(analyse(d, { ...c, auto: true }).modes.length === 12);
const prediction = { rows: [{ sample: 0, estimated_P2O5_pct: 22 }] };
assert.equal(analyse(d, c, prediction).r[0].p, null);
assert.equal(analyse(d, { ...c, model: true }, prediction).r[0].p, 22);
const svg = profile(
  a,
  c,
  plan,
  { top: a.lo, bottom: a.hi, zoom: 4, raw: true, bands: true },
  (f, e) => e,
);
assert.ok(svg.includes('eU/eTh') && svg.includes('P₂O₅') && !/NaN|Infinity|undefined/.test(svg));
console.log('Sampling and viewer tests passed');
