import assert from 'node:assert/strict';
import { DX, studyX } from '../static/screening-core.mjs';
const c = {
  k: 0.1,
  t: 0.5,
  snr: 2,
  confirm: false,
  radius: 0.5,
  gap: 1.5,
  span: 0,
  z: 3,
  grade: 10,
  width: 2,
  buffer: 0.2,
  cost: 10,
};
const rows = Array.from({ length: 60 }, (_, i) => ({
  id: i,
  d: i * 0.05,
  u: i === 20 || i === 21 ? 80 : 5 + (i % 6),
  k: 2,
  t: 4,
  eu: 1,
  ek: 0.1,
  et: 0.5,
}));
const a = DX.screen(rows, c);
assert.deepEqual(a.modes[0].zones[0].ids, [20, 21]);
assert.equal(a.modes[5].n, 0);
assert.equal(DX.screen(rows, c, [{ top_m: 0, bottom_m: 3 }]).modes[5].hits, 2);
assert.equal(DX.screen(rows, { ...c, span: 0.1 }).modes[0].zones[0].keep, false);
assert.equal(
  DX.screen(
    rows.map((x) => ({ ...x, d: x.d + (x.id > 20 ? 1 : 0) })),
    c,
  ).modes[0].zones.length,
  2,
);
assert.equal(a.r[20].rat[0][0], 20);
assert.equal(a.r[20].rat[1][0], 2);
assert.equal(a.r[20].rat[2][0], 40);
assert.equal(DX.ratio(null, 2, 1, 1, 0, c)[0], null);
assert.equal(DX.ratio(3, 0.5, 1, 1, 0.5, c)[0], null);
assert.equal(DX.ratio(0, 2, 1, 1, 0, c)[0], 0);
assert.equal(
  DX.screen(
    rows.map((x) => ({ ...x, u: 1 })),
    c,
  ).modes[0].n,
  0,
);
assert.equal(DX.stats(Array(20).fill(1)).s, null);
assert.equal(DX.ratio(1, 0, 1, 1, 0, c)[0], null);
assert.equal(DX.ratio(1, 2, 1, 1, 0, { ...c, confirm: true })[0], null);
assert(Math.abs(DX.ratio(80, 4, 2, 0.2, 0, { ...c, confirm: true })[1] - 1.11803398875) < 1e-6);
const doc = {
  hole: 'A',
  independent: true,
  origin: 'laboratory',
  readings: Array.from({ length: 100 }, (_, i) => ({
    depth_m: i / 10 + 0.05,
    eU_ppm: i % 10 === 5 ? 30 : 2 + (i % 4),
  })),
  assays: Array.from({ length: 100 }, (_, i) => ({
    from_m: i / 10,
    to_m: (i + 1) / 10,
    P2O5_pct: i % 10 === 5 ? 20 : 1,
  })),
};
assert.equal(studyX([doc, { ...doc, hole: 'B' }], c).all.length, 200);
assert.equal(studyX([doc], c).result.length, 5);
assert.throws(() => studyX([{ ...doc, hole: 'S10' }], c));
assert.throws(() => studyX([{ ...doc, assays: [...doc.assays, doc.assays[0]] }], c));
assert.deepEqual(
  DX.metrics(
    [
      { grade: 2, pred: false, length: 1 },
      { grade: 13, pred: true, length: 1 },
    ],
    c,
  ),
  [1, 0, 0, 1, 1, 1, 0, 1, 1, 10],
);
console.log('Tests passed');
