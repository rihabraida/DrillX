import { DX } from './screening-core.mjs';
export const defaults = {
  auto: false,
  model: false,
  budget: 3000,
  cost: 300,
  count: 10,
  thickness: 0.25,
  controls: 2,
  gap: 1.5,
  k: 0.1,
  t: 0.5,
  z: 2,
  snr: 2,
  radius: 0.5,
  span: 0,
  confirm: false,
  grade: null,
  width: 5,
  buffer: 1,
  mode: 0,
  exclude: false,
  reference: '',
  contacts: '',
  resolution: 0,
};
export const version = 'S10-2.0';
const ok = (x) => Number.isFinite(x) && x >= 0;
export function capacity(c) {
  if (
    ![
      'budget',
      'cost',
      'thickness',
      'resolution',
      'count',
      'controls',
      'k',
      't',
      'gap',
      'z',
      'snr',
      'radius',
      'span',
      'width',
      'buffer',
    ].every((k) => ok(c[k])) ||
    c.gap < 1 ||
    c.cost < 0.01 ||
    [c.cost, c.budget].some((v) => Math.abs(v * 100 - Math.round(v * 100)) > 1e-6) ||
    !c.thickness ||
    !c.radius ||
    !c.snr ||
    !c.z ||
    !c.width ||
    !c.buffer ||
    !Number.isInteger(c.count) ||
    !Number.isInteger(c.controls) ||
    c.count < 1 ||
    c.count > 100 ||
    c.controls > c.count ||
    (c.grade !== null && (!ok(c.grade) || c.grade > 100))
  )
    throw Error('parameters');
  if (c.confirm && !c.reference.trim()) throw Error('reference');
  return Math.min(
    c.count,
    Math.floor(Math.round(c.budget * 100) / Math.max(1, Math.round(c.cost * 100))),
  );
}
export function demo() {
  const processed = Array.from({ length: 420 }, (_, i) => {
    const d = 0.025 + i * 0.05,
      u =
        18 +
        8 * Math.sin(d * 2) +
        3 * Math.sin(i * 8) +
        [3, 8, 8.8, 15.7, 17, 19].reduce(
          (sum, x, j) => sum + (55 + 9 * j) * Math.exp(-(((d - x) / 0.28) ** 2)),
          0,
        );
    return {
      depth_m: d,
      sample: i,
      K_pct: 1.4 + Math.cos(d * 1.4),
      U_ppm: u,
      Th_ppm: 6 + 4 * Math.sin(d),
      K_pct_err: 0.08,
      U_ppm_err: 3,
      Th_ppm_err: 0.6,
      qc_flags: [],
    };
  });
  return {
    metadata: { filename: 'DEMO • SYNTHETIC', hole_id: 'DEMO' },
    processed,
    raw: processed,
    history: [],
    demo: true,
  };
}
export function analyse(data, c, pred) {
  capacity(c);
  const orig = new Map(data.raw.map((x) => [x.sample, x])),
    preds = new Map(((c.model && pred?.rows) || []).map((x) => [x.sample, x]));
  const rows = data.processed
    .filter((x) => ok(x.depth_m))
    .map((x) => {
      const p = preds.get(x.sample),
        o = orig.get(x.sample),
        blocked = c.exclude && x.qc_flags?.length > 0;
      return {
        d: x.depth_m,
        id: x.sample,
        u: blocked ? null : x.U_ppm,
        k: blocked ? null : x.K_pct,
        t: blocked ? null : x.Th_ppm,
        eu: x.U_ppm_err,
        ek: x.K_pct_err,
        et: x.Th_ppm_err,
        raw: [o?.K_pct, o?.U_ppm, o?.Th_ppm],
        rawDepth: o?.depth_m,
        flags: x.qc_flags || [],
        rock: p?.lithology_status === 'predicted' ? p.predicted_lithology : null,
        p: p?.estimated_P2O5_pct ?? null,
        estimate: p?.status ?? null,
      };
    })
    .sort((a, b) => a.d - b.d);
  if (rows.length < 2 || rows.some((x, i) => i && x.d === rows[i - 1].d)) throw Error('depth');
  const lo = rows[0].d,
    hi = rows.at(-1).d;
  const cuts = c.contacts.trim()
    ? c.contacts
        .trim()
        .split(/[;\s]+/)
        .map((x) => Number(x.replace(',', '.')))
    : [];
  if (cuts.some((n, i) => !ok(n) || n <= lo || n >= hi || (i && cuts[i - 1] >= n)))
    throw Error('contacts');
  const automatic = !cuts.length && c.auto && !rows.some((x) => x.rock);
  if (automatic) {
    const step = DX.stats(rows.slice(1).map((x, i) => x.d - rows[i].d)).m;
    const n = Math.max(5, Math.round(0.5 / step)),
      scores = [];
    for (const key of ['k', 't']) {
      const scale = DX.stats(rows.map((x) => x[key])).s;
      if (!scale) continue;
      for (let i = n; i <= rows.length - n; i++) {
        const window = rows.slice(i - n, i + n);
        if (window.some((x, j) => j && x.d - window[j - 1].d > step * c.gap)) continue;
        const [l, r] = [window.slice(0, n), window.slice(n)].map((w) => DX.stats(w.map((x) => x[key])));
        if (l.n === n && r.n === n && Math.abs(l.m - r.m) >= scale)
          scores.push({ i, score: Math.abs(l.m - r.m) / scale });
      }
    }
    const chosen = [];
    for (const { i } of scores.sort((a, b) => b.score - a.score)) {
      if (i >= 10 && rows.length - i >= 10 && chosen.every((j) => Math.abs(i - j) >= Math.max(n, 10)))
        chosen.push(i);
    }
    cuts.push(...chosen.sort((a, b) => a - b).map((i) => (rows[i - 1].d + rows[i].d) / 2));
  }
  const units = [];
  if (cuts.length) {
    [lo, ...cuts].forEach((x, i) =>
      units.push({ top_m: x, bottom_m: cuts[i] ?? hi, name: 'U' + (i + 1) }),
    );
  } else {
    const ds = rows
        .slice(1)
        .map((x, i) => x.d - rows[i].d)
        .sort((a, b) => a - b),
      step = ds[Math.floor(ds.length / 2)];
    let last = null;
    for (let i = 0; i < rows.length; i++) {
      const x = rows[i],
        pr = rows[i - 1];
      if (!x.rock) {
        last = null;
        continue;
      }
      if (!last || last.name !== x.rock || x.d - pr.d > c.gap * step) {
        last = {
          name: x.rock,
          top_m: pr && x.d - pr.d <= c.gap * step ? (x.d + pr.d) / 2 : x.d,
          bottom_m: x.d,
        };
        units.push(last);
      }
      const next = rows[i + 1];
      last.bottom_m = next && next.d - x.d <= c.gap * step ? (x.d + next.d) / 2 : x.d;
    }
  }
  const a = DX.screen(rows, c, units);
  for (const radius of [c.radius / 2, c.radius * 2]) {
    const mode = DX.screen(rows, { ...c, radius }, []).modes[4];
    mode.name = 'Hampel ±' + radius.toFixed(2) + ' m';
    a.modes.push(mode);
  }
  a.modes[4].name = 'Hampel ±' + c.radius.toFixed(2) + ' m';
  return {
    ...a,
    lo,
    hi,
    units,
    cuts,
    source: cuts.length ? (automatic ? 'auto' : 'external') : units.length ? 'predicted' : 'none',
  };
}
export function describe(a, c, start, end) {
  const span = Math.max(c.thickness, c.resolution);
  if (!ok(start) || !ok(end) || start < a.lo - 1e-7 || end > a.hi + 1e-7 || end - start + 1e-7 < span)
    throw Error('bounds');
  const ids = [];
  let low = 0,
    high = a.r.length;
  while (low < high) {
    let i = (low + high) >> 1;
    if (a.r[i].d < start) low = i + 1;
    else high = i;
  }
  for (let i = low; i < a.r.length && a.r[i].d < end; i++) ids.push(i);
  const rows = ids.map((i) => a.r[i]),
    first = rows[0],
    last = rows.at(-1);
  if (
    rows.length < 2 ||
    first.block !== last.block ||
    first.d - start > a.gap ||
    end - last.d > a.gap ||
    rows.some((x) => !ok(x.u))
  )
    throw Error('missing');
  const peak = rows.reduce((v, x) => (x.u > v.u ? x : v)),
    mean = rows.reduce((v, x) => v + x.u, 0) / rows.length;
  const mode = a.modes[c.mode],
    hits = ids.filter((i) => mode.retained[i]).length;
  const local = [4, 10, 11].map((k) => ids.some((i) => a.modes[k].retained[i])).filter(Boolean).length;
  const cross =
    a.units.some((g) => [g.top_m, g.bottom_m].some((d) => d > start && d < end)) ||
    rows.some((x) => x.unit !== first.unit) ||
    a.cuts.some((d) => d > start && d < end);
  const eligible = ids.every((i) => mode.retained[i] !== null);
  const flank =
    !cross &&
    a.units.some((g) =>
      [g.top_m, g.bottom_m].some(
        (d) => d > a.lo && d < a.hi && Math.min(Math.abs(start - d), Math.abs(end - d)) <= a.step,
      ),
    );
  const kind = !eligible
    ? 'unknown'
    : cross
      ? 'contact'
      : hits
        ? 'high'
        : mean > a.base.m + (a.base.s || 0)
          ? 'moderate'
          : mean <= a.base.m
            ? 'control'
            : flank
              ? 'flank'
              : 'background';
  return {
    start,
    end,
    kind,
    mean,
    peak: peak.u,
    depth: peak.d,
    n: ids.length,
    hits,
    local,
    unit: cross ? -1 : first.unit,
    flagged: rows.filter((x) => x.flags.length).length,
  };
}
export function validatePlan(a, c, windows) {
  if (windows.length > capacity(c)) throw Error('capacity');
  const plan = windows.map((x) => describe(a, c, x.start, x.end)).sort((x, y) => x.start - y.start);
  if (plan.some((x, i) => i && x.start < plan[i - 1].end - 1e-8)) throw Error('overlap');
  return plan;
}
export function propose(a, c) {
  const limit = capacity(c),
    width = Math.max(c.thickness, c.resolution),
    pool = [],
    chosen = [];
  if (!limit || !a.modes[c.mode]?.n) return [];
  for (const x of a.r) {
    const start =
      Math.round(
        Math.max(
          Math.ceil(a.lo * 1000) / 1000,
          Math.min(x.d - width / 2, Math.floor((a.hi - width) * 1000) / 1000),
        ) * 1000,
      ) / 1000;
    try {
      const z = describe(a, c, start, +(start + width).toFixed(7));
      if (z.kind !== 'unknown') pool.push(z);
    } catch (err) {
      if (!['missing', 'bounds'].includes(err.message)) throw err;
    }
  }
  const fits = (z) => chosen.every((p) => p.end <= z.start + 1e-8 || z.end <= p.start + 1e-8);
  const take = (kind, spread = true) => {
    const possible = pool.filter((z) => z.kind === kind && fits(z));
    const priority = (z) => {
      const same = z.unit >= 0 && chosen.some((p) => p.unit === z.unit && p.kind !== 'control');
      const controls = chosen.filter((p) => p.kind === 'control');
      const distance =
        kind === 'control' && controls.length
          ? Math.min((a.hi - a.lo) / 3, ...controls.map((p) => Math.abs(p.start - z.start)))
          : 0;
      const near = chosen.some((p) => Math.abs(p.start - z.start) < width * 2);
      return [
        kind === 'control' && same ? 1 : 0,
        distance,
        spread && !near ? 1 : 0,
        ['background', 'moderate'].includes(kind) && !same ? 1 : 0,
        kind === 'high' ? z.hits / z.n : 0,
        kind === 'control' && !controls.length ? -z.mean : z.mean,
      ];
    };
    possible.sort((x, y) => {
      const p = priority(x),
        q = priority(y);
      for (let i = 0; i < p.length; i++) if (p[i] !== q[i]) return q[i] - p[i];
      return x.start - y.start;
    });
    if (possible.length && chosen.length < limit) {
      chosen.push(possible[0]);
      return true;
    }
    return false;
  };
  const reserved = Math.min(limit, c.controls);
  if (limit > reserved) take('high');
  for (let i = 0; i < reserved; i++) if (!take('control')) break;
  const cap = limit - Math.max(0, reserved - chosen.filter((z) => z.kind === 'control').length);
  for (const k of ['high', 'moderate', 'flank', 'high', 'background']) if (chosen.length < cap) take(k);
  while (chosen.length < cap) {
    const before = chosen.length;
    for (const k of ['moderate', 'background', 'high', 'flank']) if (chosen.length < cap) take(k);
    if (before === chosen.length) break;
  }
  return validatePlan(a, c, chosen);
}
