// DrillX screening protocol. Inputs use metres, mass % K and ppm equivalent U / Th.
const DX = (() => {
  const version = 'DX-2026.12-v1',
    finite = Number.isFinite,
    ok = (x) => finite(x) && x >= 0;
  const med = (v) => {
    const a = v.filter(finite).sort((a, b) => a - b),
      i = a.length >> 1;
    return !a.length ? null : a.length % 2 ? a[i] : (a[i - 1] + a[i]) / 2;
  };
  function stats(v) {
    const a = v.filter(ok),
      m = med(a),
      mad = med(a.map((x) => Math.abs(x - m)));
    return { m, mad, n: a.length, s: a.length >= 10 && mad > 0 ? 1.4826 * mad : null };
  }
  const cut = (b, k) => (b.s === null ? null : b.m + k * b.s);
  function ratio(a, b, sa, sb, floor, c) {
    if (!ok(a) || !ok(b) || b <= floor) return [null, null, 'masqué'];
    const raw = a / b;
    if (!finite(raw)) return [null, null, 'hors plage'];
    if (!c.confirm) return [raw, null, 'indicatif'];
    if (!ok(sa) || !ok(sb) || !sa || !sb) return [null, null, 'erreur absente'];
    if (a < c.snr * sa || b < c.snr * sb) return [null, null, 'signal faible'];
    const u = Math.hypot(sa / b, (raw * sb) / b);
    return finite(u) ? [raw, u, 'approx.'] : [null, null, 'hors plage'];
  }
  function screen(rows, c, units = []) {
    const r = rows.map((row) => ({ ...row })).sort((a, b) => a.d - b.d),
      step = med(
        r
          .slice(1)
          .map((a, i) => a.d - r[i].d)
          .filter((x) => x > 0),
      ),
      gap = (step || 0) * c.gap;
    const base = stats(r.map((x) => x.u)),
      bins = units.map(() => []);
    let block = 0;
    r.forEach((x, i) => {
      if (i && x.d - r[i - 1].d > gap) block++;
      x.block = block;
      x.unit = units.findLastIndex((g) => x.d >= g.top_m && x.d <= g.bottom_m);
      if (x.unit >= 0) bins[x.unit].push(x.u);
      x.rat = [
        ratio(x.u, x.t, x.eu, x.et, c.t, c),
        ratio(x.t, x.k, x.et, x.ek, c.k, c),
        ratio(x.u, x.k, x.eu, x.ek, c.k, c),
      ];
    });
    const backgrounds = bins.map(stats);
    let left = 0,
      right = 0;
    const local = r.map((x, i) => {
      while (left < i && (x.d - r[left].d > c.radius || r[left].block !== x.block)) left++;
      while (right < r.length && r[right].block === x.block && r[right].d <= x.d + c.radius) right++;
      return cut(stats(r.slice(left, right).map((y) => y.u)), 3);
    });
    function mode(name, limits, seg = false) {
      const flags = [],
        groups = [];
      let last = -2;
      r.forEach((x, i) => {
        const flag = ok(x.u) && finite(limits[i]) ? Number(x.u > limits[i]) : null;
        flags.push(flag);
        if (!flag) return;
        if (i !== last + 1 || x.block !== r[last].block || (seg && x.unit !== r[last].unit))
          groups.push([]);
        groups.at(-1).push(i);
        last = i;
      });
      const zones = groups.map((ids) => {
        const start = r[ids[0]].d,
          end = r[ids.at(-1)].d,
          peak = ids.reduce((a, b) => (r[a].u >= r[b].u ? a : b));
        return {
          start,
          end,
          n: ids.length,
          peak: r[peak].d,
          max: r[peak].u,
          ids,
          keep: end - start + 1e-9 >= c.span,
        };
      });
      const retained = flags.map((x) => (x === null ? null : 0));
      for (const z of zones) if (z.keep) for (const i of z.ids) retained[i] = 1;
      return {
        name,
        limits,
        flags,
        zones,
        retained,
        n: flags.filter(finite).length,
        hits: flags.filter(Boolean).length,
      };
    }
    const fixed = (name, k) =>
      mode(
        name,
        r.map(() => cut(base, k)),
      );
    const modes = [
      fixed('Exploration ×2', 2),
      fixed('Sensibilité ×2,5', 2.5),
      fixed('Conservateur ×3', 3),
      fixed('Z modifié > 3,5', 3.5),
      mode('Hampel local ×3', local),
      mode(
        'Par unité ×2',
        r.map((x) => (x.unit < 0 ? null : cut(backgrounds[x.unit], 2))),
        true,
      ),
      fixed('Personnalisé ×' + c.z, c.z),
    ];
    const sorted = r
      .map((x) => x.u)
      .filter(ok)
      .sort((a, b) => a - b);
    const q = (p) => {
      const i = (sorted.length - 1) * p,
        j = Math.floor(i);
      return sorted[j] + (i - j) * ((sorted[j + 1] ?? sorted[j]) - sorted[j]);
    };
    const iqr = q(0.75) - q(0.25);
    for (const k of [2, 3])
      modes.push(
        mode(
          'MAD brute ×' + k,
          r.map(() => (base.s === null ? null : base.m + k * base.mad)),
        ),
      );
    modes.push(
      mode(
        'Tukey',
        r.map(() => (sorted.length >= 10 && iqr > 0 ? q(0.75) + 1.5 * iqr : null)),
      ),
    );
    return { r, step, gap, base, backgrounds, modes };
  }
  function metrics(pairs, c) {
    let tp = 0,
      fn = 0,
      fp = 0,
      tn = 0,
      over = 0,
      union = 0;
    for (const { pred, grade, length } of pairs) {
      const pos = grade >= c.grade;
      if (pred) pos ? tp++ : fp++;
      else pos ? fn++ : tn++;
      if (pred || pos) union += length;
      if (pred && pos) over += length;
    }
    const div = (x, y) => (y ? x / y : null);
    return [
      tp,
      fp,
      fn,
      tn,
      div(tp, tp + fp),
      div(tp, tp + fn),
      div(fp, fp + tn),
      div(2 * tp, 2 * tp + fn + fp),
      div(over, union),
      c.cost == null ? null : (tp + fp) * c.cost,
    ];
  }
  function labels(result, pairs) {
    const byId = new Map(result.r.map((x, i) => [x.id, i]));
    return pairs.flatMap((p) => {
      const ids = p.gamma_samples.map((id) => byId.get(id));
      if (!ids.length || ids.some((i) => i === undefined)) return [];
      const predictions = result.modes
        .slice(0, 6)
        .map((m) =>
          ids.some((i) => m.retained[i] == null) ? null : ids.some((i) => m.retained[i] === 1),
        );
      return [{ grade: p.P2O5_pct, length: p.to_m - p.from_m, from: p.from_m, to: p.to_m, predictions }];
    });
  }
  // Only labels in the training groups select a candidate. Whole unlabelled logs define fixed transforms.
  function folds(groups, c, buffer = 0) {
    return groups.map((test, i) => {
      const train = groups
        .filter((g, j) => j !== i)
        .flat()
        .filter((x) => !buffer || test.every((y) => x.to + buffer <= y.from || y.to + buffer <= x.from));
      if (
        !test.length ||
        !train.some((x) => x.grade >= c.grade) ||
        !train.some((x) => x.grade < c.grade)
      )
        return null;
      const scores = [0, 1, 2, 3].map(
        (k) =>
          metrics(
            train.map((x) => ({ ...x, pred: x.predictions[k] })),
            c,
          )[7],
      );
      const best = scores.indexOf(Math.max(...scores));
      return { best, n: train.length, test: test.map((x) => ({ ...x, pred: x.predictions[best] })) };
    });
  }
  return { version, screen, metrics, labels, folds, ratio, stats };
})();

function studyX(files, c) {
  const holes = new Set(),
    groups = [],
    names = [];
  let excluded = 0;
  for (const doc of files) {
    const { hole, readings, assays } = doc;
    const h = String(hole || '')
      .trim()
      .toUpperCase();
    if (
      !h ||
      holes.has(h) ||
      /^(S10|S5|F1)([_. -]|$)/.test(h) ||
      doc.independent !== true ||
      doc.origin !== 'laboratory'
    )
      throw Error(
        'Identifiant unique et indépendant requis. S10, S5 et F1 sont exclus. Vérifier origin et independent.',
      );
    holes.add(h);
    if (!Array.isArray(readings) || !Array.isArray(assays) || !assays.length || readings.length < 10)
      throw Error('Profil ou analyses incomplets.');
    const rows = readings.map((x, id) => {
      if (
        !Number.isFinite(x.depth_m) ||
        !(x.eU_ppm === null || (Number.isFinite(x.eU_ppm) && x.eU_ppm >= 0))
      )
        throw Error('Profil invalide.');
      return { id, d: x.depth_m, u: x.eU_ppm };
    });
    const res = DX.screen(rows, c),
      { r, gap, step } = res;
    if (!step || r.some((x, i) => i && x.d === r[i - 1].d)) throw Error('Profondeurs répétées.');
    let last = -Infinity;
    const pairs = [];
    for (const p of assays.slice().sort((a, b) => a.from_m - b.from_m)) {
      const { from_m: a, to_m: b, P2O5_pct: v } = p;
      if (![a, b, v].every(Number.isFinite) || a >= b || a < last || v < 0 || v > 100)
        throw Error('Dosages invalides ou chevauchement.');
      last = b;
      const subset = r.filter((x) => x.d >= a && x.d < b);
      if (
        !subset.length ||
        subset[0].d - a > gap ||
        b - subset.at(-1).d > gap ||
        a < r[0].d - step / 2 - 1e-8 ||
        b > r.at(-1).d + step / 2 + 1e-8 ||
        subset.some((x) => x.block !== subset[0].block || x.u === null)
      ) {
        excluded++;
        continue;
      }
      pairs.push({ ...p, gamma_samples: subset.map((x) => x.id) });
    }
    const labels = DX.labels(res, pairs);
    if (!labels.length || labels.some((x) => x.predictions.slice(0, 4).some((y) => y === null)))
      throw Error('Fond inutilisable ou aucun intervalle apparié.');
    if (files.length > 1) {
      groups.push(labels);
      names.push(h);
    } else {
      const blocks = new Map();
      for (const x of labels) {
        const k = Math.floor(x.from / c.width);
        if (x.to > (k + 1) * c.width + 1e-8) {
          excluded++;
          continue;
        }
        if (!blocks.has(k)) blocks.set(k, []);
        blocks.get(k).push(x);
      }
      for (const [k, block] of blocks) {
        groups.push(block);
        names.push(h + ' • ' + (k * c.width).toFixed(2) + ' m');
      }
    }
  }
  if (groups.length < 2) throw Error('Il faut au moins deux groupes exploitables.');
  const result = DX.folds(groups, c, files.length === 1 ? c.buffer : 0);
  if (result.some((x) => !x))
    throw Error(
      'Chaque ensemble d’apprentissage doit contenir des analyses positives et négatives après exclusion de la marge.',
    );
  const all = result.flatMap((g) => g.test);
  if (!all.some((x) => x.grade >= c.grade) || !all.some((x) => x.grade < c.grade))
    throw Error('Ajouter des témoins et des intervalles positifs.');
  return { names, result, excluded, all };
}

export { DX, studyX };
