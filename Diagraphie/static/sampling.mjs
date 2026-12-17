import { defaults, version, demo, analyse, capacity, propose, validatePlan } from './sampling-core.mjs';
import { DX, studyX } from './screening-core.mjs';
import { esc, fmt, colors, profile } from './log-viewer.mjs';
const $ = (id) => document.getElementById(id),
  L = (fr, en) => (english ? en : fr);
let english = false,
  data,
  pred,
  model,
  key,
  digest,
  a,
  plan,
  c = { ...defaults },
  tab = 0,
  v,
  index = 0,
  history = [],
  lab = null,
  pinned = false;
const names = () => ({
  high: L('Cible', 'Target'),
  moderate: L('Intermédiaire', 'Moderate'),
  flank: L('Bord de contact', 'Contact flank'),
  contact: L('Traversée à revoir', 'Review crossing'),
  control: L('Témoin', 'Control'),
  background: L('Fond', 'Background'),
  unknown: L('Indéterminé', 'Unknown'),
});
const method = (i) =>
  english
    ? ([
        'Exploration ×2',
        'Sensitivity ×2.5',
        'Conservative ×3',
        'Modified Z > 3.5',
        null,
        'By unit ×2',
        'Custom ×' + c.z,
        'Raw MAD ×2',
        'Raw MAD ×3',
      ][i] ?? a.modes[i].name)
    : a.modes[i].name;
const origin = () =>
  ({
    auto: L('Contacts K/eTh provisoires', 'Provisional K/eTh contacts'),
    predicted: L('Lithologie prédite', 'Predicted lithology'),
    external: L('Contacts saisis', 'Entered contacts'),
    none: L('Sans contacts', 'No contacts'),
  })[a.source];
const unit = (i) =>
  i < 0 ? '—' : 'U' + (i + 1) + (a.source === 'predicted' ? ' ' + esc(a.units[i].name) : '');
const chip = (k) => `<i style="background:${colors[k]}"></i>${names()[k]}`;
const btn = (id, label, cls = '') => `<button type="button" id="${id}" class="${cls}">${label}</button>`;
const check = (id, label, val) =>
  `<label><input type="checkbox" id="${id}" ${val ? 'checked' : ''}> ${label}</label>`;
const table = (heads, rows) =>
  `<div class="scroll"><table><thead><tr>${heads.map((h) => ' <th>' + h + '</th>').join('')}</tr></thead><tbody>${rows.map((row) => '<tr>' + row.map((x) => '<td>' + x + '</td>').join('') + '</tr>').join('')}</tbody></table></div>`;
const errors = () => ({
  capacity: L('Budget ou nombre dépassé', 'Over budget or count'),
  bounds: L('Vérifier limites et longueur minimale', 'Check bounds and minimum length'),
  missing: L('Lacune ou moins de deux mesures', 'Gap or fewer than two readings'),
  overlap: L('Chevauchement', 'Overlapping intervals'),
  parameters: L('Paramètres invalides', 'Invalid parameters'),
  reference: L('Référence requise', 'Reference required'),
  contacts: L('Contacts croissants dans le profil requis', 'Enter ordered contacts inside profile'),
  depth: L('Profondeurs insuffisantes ou dupliquées', 'Too few or duplicate depths'),
});
function fail(e) {
  $('error').textContent = errors()[e.message] || e.message;
  $('error').scrollIntoView({ block: 'nearest' });
}
const safe = (fn) => async (e) => {
  try {
    $('error').textContent = '';
    await fn(e);
  } catch (err) {
    fail(err);
  }
};
const on = (id, fn, event = 'onclick') => {
  if ($(id)) $(id)[event] = safe(fn);
};
const hash = async (x) =>
  Array.from(
    new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(JSON.stringify(x)))),
    (v) => v.toString(16).padStart(2, '0'),
  ).join('');
function recalc(next, windows) {
  const b = analyse(data, next, pred),
    p = windows ? validatePlan(b, next, windows) : propose(b, next);
  c = next;
  a = b;
  plan = p;
  lab = null;
}
const cost = () => fmt(plan.length * c.cost);
function warning() {
  const n = plan.filter((x) => x.kind === 'control').length;
  return `<div class="note">${data.demo ? L('Simulation uniquement.', 'Simulation only.') : L('Plan exploratoire. Aucune teneur S10 mesurée ici.', 'Exploratory plan. No measured S10 grades here.')} ${L('Vérifier récupération, résolution et contacts avant découpe.', 'Check recovery, resolution and contacts before cutting.')} ${!c.confirm ? L('Rapports indicatifs.', 'Indicative ratios.') : esc(c.reference)} ${n < c.controls ? L('Témoins insuffisants.', 'Control shortfall.') : ''} ${plan.some((x) => x.kind === 'contact' || x.kind === 'unknown') ? L('Revoir les traversées et intervalles indéterminés.', 'Review crossings and unknown intervals.') : ''} ${c.model ? L('Modèle non validé sur S10.', 'Model unvalidated on S10.') : ''} ${!plan.some((x) => x.kind === 'high') ? L('Aucune cible dans le plan.', 'No target in plan.') : ''} ${plan.some((x) => x.flagged) ? L('Contrôler les alertes QC.', 'Review QC flags.') : ''}</div>`;
}
function rows(edit = false) {
  const input = (i, k, x) =>
    edit
      ? `<input aria-label="${k} ${i + 1}" type="number" step="any" id="${k}${i}" value="${x}">`
      : fmt(x, 5);
  return table(
    [
      '#',
      L('Début', 'From') + ' m',
      L('Fin', 'To') + ' m',
      L('Rôle', 'Role'),
      L('Unité', 'Unit'),
      'eU Ø ppm',
      'Max ppm @ m',
      L('Alertes', 'Flags'),
      'Hampel',
      'QC',
      ...(edit ? [''] : []),
    ],
    plan.map((x, i) => [
      edit ? btn('go' + i, '↗ ' + (i + 1)) : i + 1,
      input(i, 'start', x.start),
      input(i, 'end', x.end),
      chip(x.kind),
      unit(x.unit),
      fmt(x.mean),
      fmt(x.peak) + ' @ ' + fmt(x.depth, 3),
      x.hits + '/' + x.n,
      x.local + '/3',
      x.flagged,
      ...(edit
        ? [
            btn('edit' + i, '✓ ' + L('Appliquer', 'Apply')) +
              btn('del' + i, '× ' + L('Retirer', 'Remove')),
          ]
        : []),
    ]),
  );
}
function settings() {
  const fields =
    tab === 1
      ? {
          budget: 'Budget (MAD)',
          cost: L('Prix', 'Cost') + ' / test',
          count: 'Max (1–100)',
          controls: L('Témoins', 'Controls'),
          thickness: L('Longueur min.', 'Min length') + ' m',
          resolution: L('Résolution', 'Resolution') + ' m',
        }
      : {
          k: 'K min %',
          t: 'eTh min ppm',
          snr: 'Signal / σ',
          radius: 'Hampel ± m',
          gap: L('Lacune × pas', 'Gap × step'),
          span: L('Étendue min.', 'Min span') + ' m',
          z: L('Personnalisé ×', 'Custom ×'),
          grade: 'P₂O₅ min %',
          width: L('Bloc', 'Block') + ' m',
          buffer: L('Marge', 'Buffer') + ' m',
        };
  return `<section><form id="params"><h2>${tab === 1 ? L('Contraintes de prélèvement', 'Sampling constraints') : L('Protocole de calcul', 'Analysis protocol')}</h2><p class="muted">${tab === 1 ? L('Prix illustratifs en dirhams. Résolution 0 = inconnue. Les témoins sont réservés en priorité.', 'Illustrative dirham costs. Resolution 0 = unknown. Controls have reserved slots.') : L('Seuils exploratoires. Saisir le seuil laboratoire avant validation.', 'Exploratory thresholds. Enter lab cutoff before validation.')}</p><div class="fields">${Object.entries(
    fields,
  )
    .map(
      ([k, l]) =>
        `<label>${l}<input name="${k}" type="number" min="0" step="any" ${k === 'grade' ? '' : 'required'} value="${c[k] ?? ''}"></label>`,
    )
    .join('')}
${tab === 2 ? `<label class="wide">${L('Contacts manuels', 'Manual contacts')} (m · 2.1;4.8)<input name="contacts" value="${esc(c.contacts)}"></label><label class="wide">${L('Référence de calibration', 'Calibration reference')}<input name="reference" value="${esc(c.reference)}"></label>` : ''}</div>
<div class="row">${tab === 2 ? check('confirm', L('Erreurs 1σ vérifiées', 'Verified 1σ errors'), c.confirm) + check('exclude', L('Exclure QC', 'Exclude flagged QC'), c.exclude) + check('model', L('Afficher le modèle prédictif (non validé)', 'Show predictive model (unvalidated)'), c.model) + check('auto', L('Contacts K/eTh si modèle absent', 'K/eTh contacts if no model'), c.auto) : ''}<button class="primary">${L('Recalculer le plan', 'Rebuild plan')}</button></div></form></section>`;
}
function comparison() {
  const ref = a.modes[0].retained;
  return table(
    [
      L('Méthode', 'Method'),
      'ppm',
      L('Alertes / valides', 'Flags / valid'),
      'Δ ×2',
      L('Intervalles retenus en m', 'Retained intervals in m'),
    ],
    a.modes.map((m, i) => [
      method(i),
      [4, 5, 10, 11].includes(i) ? 'var.' : fmt(m.limits[0]),
      m.retained.filter(Boolean).length + '/' + m.n,
      m.retained.filter((x, j) => x !== null && ref[j] !== null && x !== ref[j]).length,
      m.zones
        .filter((x) => x.keep)
        .map((x) => fmt(x.start, 3) + '–' + fmt(x.end, 3))
        .join(' · ') || '—',
    ]),
  );
}
function geology() {
  return (
    `<h3>${origin()}</h3>` +
    table(
      ['ID', 'm', 'n', 'eU median', 'MAD', '×2 ppm'],
      a.units.map((x, i) => {
        const b = a.backgrounds[i];
        return [
          unit(i),
          fmt(x.top_m, 3) + '–' + fmt(x.bottom_m, 3),
          b.n,
          fmt(b.m),
          fmt(b.mad),
          b.s ? fmt(b.m + 2 * b.s) : '—',
        ];
      }),
    )
  );
}
const refs = `<a href="https://www-pub.iaea.org/mtcd/publications/pdf/te_1363_web.pdf#page=99">IAEA 1363</a> · <a href="https://doi.org/10.1016/j.scitotenv.2004.11.023">Reimann et al.</a> · <a href="https://stat.ethz.ch/R-manual/R-devel/library/stats/html/mad.html">MAD</a> · <a href="https://itl.nist.gov/div898/handbook/eda/section3/eda35h.htm">NIST</a> · <a href="https://www.mathworks.com/help/signal/ref/hampel.html">Hampel</a> · <a href="https://doi.org/10.1111/ecog.02881">Roberts et al.</a>`;
function methods() {
  return `<p>eU > median + k × 1.4826 × MAD · n ≥ 10 · MAD > 0. ${L('Δ compte les changements sur lectures comparables. Les extrêmes sont des centres de mesure.', 'Δ counts changes among comparable readings. Endpoints are measurement centres.')}</p>${comparison()}<p>${L('Rapports disponibles', 'Available ratios')} · ${['eU/eTh', 'eTh/K', 'eU/K'].map((n, j) => n + ' ' + a.r.filter((x) => x.rat[j][0] != null).length + '/' + a.r.length).join(' · ')}</p>${stability()}${geology()}<p>${refs}</p>`;
}
function viewer() {
  return `<section><div class="bar"><h2>${origin()}</h2><div class="actions">${check('raw', L('Brut', 'Raw'), v.raw)} ${check('bands', L('Erreurs', 'Errors'), v.bands)} ${btn('minus', '−')} ${v.zoom}× ${btn('plus', '+')} ${btn('reset', L('Tout', 'Fit'))}</div></div>
<div class="row">${btn('lock', pinned ? L('Libérer', 'Unlock') : L('Fixer', 'Lock'))}<input type="range" aria-label="Depth" id="depth" min="0" max="${a.r.length - 1}"><span>${fmt(a.hi, 3)} m</span>${btn('add', L('+ Prélever ici', '+ Sample here'))}</div><div id="readout"></div><div id="chart"><div id="sticky"></div><div id="plot">${profile(a, c, plan, v, L)}<div id="cursor"></div></div></div>
<div class="legend">${Object.keys(colors)
    .map((k) => '<span>' + chip(k) + '</span>')
    .join(
      '',
    )}</div><small>${L('Clic pour fixer la profondeur. Gris = brut, orange = seuil. Barres = erreurs déclarées. * P₂O₅ prédit si disponible, jamais dosé.', 'Click to lock depth. Grey = raw, orange = cutoff. Bars = reported errors. * Model P₂O₅ if available, never assayed.')}</small></section>`;
}
function move(i, scroll = false) {
  index = i;
  const x = a.r[i],
    p = (54 + (660 * v.zoom * (x.d - a.lo)) / (a.hi - a.lo)) / (74 + 660 * v.zoom);
  $('depth').value = i;
  $('cursor').style.top = p * 100 + '%';
  $('readout').innerHTML =
    `<b>${fmt(x.d, 3)} m · ${unit(x.unit)}</b>${['K %', 'eU', 'eTh', 'eU/eTh', 'eTh/K', 'eU/K', 'P₂O₅* %', 'QC'].map((n, j) => '<span>' + n + ' ' + [...[x.k, x.u, x.t, ...x.rat.map((q) => q[0]), x.p].map((y) => fmt(y)), x.flags.length][j] + '</span>').join('')}`;
  if (scroll) $('chart').scrollTop = p * $('plot').offsetHeight - $('chart').clientHeight / 2;
}
function lock(b) {
  pinned = b;
  $('lock').textContent = b ? L('Libérer', 'Unlock') : L('Fixer', 'Lock');
}
function locate(e) {
  const box = $('plot').getBoundingClientRect(),
    d =
      a.lo +
      ((a.hi - a.lo) * (((e.clientY - box.top) / box.height) * (74 + 660 * v.zoom) - 54)) /
        (660 * v.zoom);
  move(a.r.reduce((j, x, i) => (Math.abs(x.d - d) < Math.abs(a.r[j].d - d) ? i : j), 0));
}
function study() {
  return `<section><h2>${L('Validation indépendante', 'Independent validation')}</h2><p>${L('Charger un tableau JSON de forages indépendants avec analyses réelles. Sélection par F1 sur apprentissage, test par forage ou bloc avec marge. S10, S5 et F1 exclus.', 'Load a JSON array of independent holes with real assays. Training F1 selects the rule. Test by hole or buffered block. S10, S5 and F1 excluded.')}</p><input id="lab" type="file" accept=".json" ${c.grade === null ? 'disabled' : ''}>${lab ? labTable() : ''}</section>`;
}
function labTable() {
  return (
    table(
      [
        'TP',
        'FP',
        'FN',
        'TN',
        L('Précision', 'Precision'),
        L('Rappel', 'Recall'),
        'FPR',
        'F1',
        'IoU',
        'MAD',
      ],
      [lab.scores.map((x) => fmt(x))],
    ) +
    `<p>${L('Exclus', 'Excluded')} · ${lab.excluded}</p>` +
    table(
      [L('Test', 'Test'), L('Règle', 'Rule'), 'n train', 'n test'],
      lab.folds.map((x) => [esc(x.name), method(x.best), x.n, x.test]),
    )
  );
}
function snapshot() {
  return {
    version,
    source: data.metadata.filename,
    sha256: data.source_sha256,
    revision: data.history.length,
    digest,
    model,
    settings: c,
    plan,
    lab,
    at: new Date().toISOString(),
  };
}
function archive() {
  return `<section><h2>${L('Dossier de terrain', 'Field pack')}</h2><p>${L('Le rapport autonome peut être imprimé en PDF. Les versions sont locales à ce navigateur et à cette acquisition.', 'Print the standalone report to PDF. Versions are local to this browser and acquisition.')}</p><div class="actions">${btn('report', L('Rapport HTML', 'HTML report'), 'primary')}${btn('svg', 'SVG')}${btn('csv', 'Plan CSV')}${btn('points', L('Mesures CSV', 'Readings CSV'))}${btn('json', 'Audit JSON')}${btn('save', L('Enregistrer une version', 'Save version'))}</div><p>SHA-256 · <code>${data.source_sha256 || digest}</code></p>${table(
    ['UTC', 'n', 'MAD', 'Δ + / −', L('Méthode', 'Method'), ''],
    history.map((h, i) => {
      const diff = (p, q) =>
        p.filter((x) => !q.some((y) => y.start === x.start && y.end === x.end)).length;
      return [
        esc(h.at),
        h.plan.length,
        fmt(h.plan.length * h.settings.cost),
        diff(plan, h.plan) + ' / ' + diff(h.plan, plan),
        esc(h.rule),
        btn('restore' + i, L('Restaurer', 'Restore')),
      ];
    }),
  )}</section>`;
}
const csv = (rows) =>
  '\uFEFF' +
  rows
    .map((row) =>
      row
        .map(
          (v) =>
            '"' +
            (typeof v === 'string' && /^[=+@\s-]/.test(v) ? "'" : '') +
            String(v ?? '').replaceAll('"', '""') +
            '"',
        )
        .join(','),
    )
    .join('\r\n');
function download(ext, s, type = 'text/plain') {
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([s], { type }));
  link.download = 'DrillX-' + (data.demo ? 'demo' : 'S10') + '-' + digest.slice(0, 8) + '-' + ext;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 30000);
}
const graph = () => profile(a, c, plan, { ...v, zoom: 1 }, L);
function exportsUI() {
  on('save', () => {
    const h = [{ ...snapshot(), rule: method(c.mode) }, ...history];
    localStorage.setItem(key, JSON.stringify(h));
    history = h;
    render();
  });
  history.forEach((h, i) =>
    on('restore' + i, () => {
      if (replace()) {
        recalc(h.settings, h.plan);
        lab = h.lab;
        render();
      }
    }),
  );
  on('json', () =>
    download(
      'audit.json',
      JSON.stringify(
        { ...snapshot(), history, processing: data.history, units: a.units, origin: a.source },
        null,
        2,
      ),
      'application/json',
    ),
  );
  on('svg', () => download('log.svg', graph(), 'image/svg+xml'));
  on('csv', () => {
    const cols = [
      'start',
      'end',
      'kind',
      'mean',
      'peak',
      'depth',
      'n',
      'hits',
      'local',
      'unit',
      'flagged',
    ];
    download(
      'plan.csv',
      csv([
        [
          'id',
          'from_m',
          'to_m',
          'role',
          'mean_eU_ppm',
          'peak_eU_ppm',
          'peak_m',
          'n',
          'hits',
          'Hampel_scales',
          'unit',
          'QC',
          'MAD',
          'P2O5_pct',
          'digest',
        ],
        ...plan.map((x, i) => [
          i + 1,
          ...cols.map((k) => (k === 'unit' ? (x.unit < 0 ? '' : 'U' + (x.unit + 1)) : x[k])),
          c.cost,
          '',
          digest,
        ]),
      ]),
      'text/csv',
    );
  });
  on('points', () =>
    download(
      'log.csv',
      csv([
        [
          'sample',
          'depth_m',
          'raw_depth_m',
          'raw_K',
          'raw_eU',
          'raw_eTh',
          'K',
          'eU',
          'eTh',
          'err_K',
          'err_eU',
          'err_eTh',
          'QC',
          'model_P2O5',
          'lithology',
          ...['eU_eTh', 'eTh_K', 'eU_K'].flatMap((n) => [n, n + '_error', n + '_status']),
          ...a.modes.flatMap((m) => [m.name + ' ppm', m.name + ' flag']),
        ],
        ...a.r.map((x, i) => [
          x.id,
          x.d,
          x.rawDepth,
          ...x.raw,
          x.k,
          x.u,
          x.t,
          x.ek,
          x.eu,
          x.et,
          x.flags.join('|'),
          x.p,
          x.rock,
          ...x.rat.flat(),
          ...a.modes.flatMap((m) => [m.limits[i], m.retained[i]]),
        ]),
      ]),
      'text/csv',
    ),
  );
  on('report', () =>
    download(
      'report.html',
      `<!doctype html><meta charset="utf-8"><title>DrillX</title><style>body{font:14px system-ui;color:#153b40;margin:3%}table{font-size:12px;border-collapse:collapse}td,th{padding:5px;border:1px solid #ddd}code{overflow-wrap:anywhere}svg{max-height:90vh}tr,svg{break-inside:avoid}@page{size:A4 landscape}</style><h1>DrillX · ${esc(data.metadata.filename)} · ${method(c.mode)} · ${cost()} MAD</h1>${warning()}${rows()}<p>${origin()} · * P₂O₅ ${L('modèle uniquement', 'model only')}</p>${graph()}${methods()}${lab ? labTable() : ''}<code>${esc(JSON.stringify({ ...snapshot(), plan: undefined }))}</code>`,
      'text/html',
    ),
  );
}
const replace = () =>
  confirm(L('Remplacer le plan courant et ses modifications ?', 'Replace current plan and edits?'));
function render() {
  document.documentElement.lang = english ? 'en' : 'fr';
  $('lang').textContent = english ? 'FR' : 'EN';
  const m = a.modes[c.mode],
    tabs = [
      L('Profil géologique', 'Geological log'),
      L('Échantillonnage', 'Sampling'),
      L('Méthodes & validation', 'Methods & validation'),
      L('Versions & exports', 'Versions & exports'),
    ];
  $('app').innerHTML =
    `<div class="bar"><div><div class="title">${version} · ${data.demo ? 'DEMO' : 'S10'} / R${data.history.length}</div><h1>${L('Ciblage des prélèvements P₂O₅', 'P₂O₅ sampling targets')}</h1></div><select aria-label="Method" id="mode">${a.modes.map((t, i) => `<option value="${i}" ${i === c.mode ? 'selected' : ''}>${method(i)} · ${t.retained.filter(Boolean).length}/${t.n}</option>`).join('')}</select></div>
<nav>${tabs.map((s, i) => btn('tab' + i, s, i === tab ? 'active' : '')).join('')}</nav><section class="summary">${[
      [L('Lectures', 'Readings'), a.r.length],
      [L('Médiane eU', 'Median eU'), fmt(a.base.m) + ' ppm'],
      [L('Alertes', 'Flags'), m.retained.filter(Boolean).length + ' / ' + m.n],
      [L('Prélèvements', 'Samples'), plan.length + ' / ' + capacity(c)],
      [L('Témoins', 'Controls'), plan.filter((x) => x.kind === 'control').length],
      ['MAD', cost() + ' / ' + c.budget],
    ]
      .map(([l, x]) => `<div><small>${l}</small><strong>${x}</strong></div>`)
      .join('')}</section>${warning()}
${tab === 1 || tab === 2 ? settings() : ''}${tab === 3 ? archive() : ''}
${tab < 2 ? viewer() : ''}
${tab !== 2 ? `<section><div class="bar"><h2>${L('Plan par profondeur', 'Plan by depth')}</h2>${btn('rebuild', L('Régénérer', 'Regenerate'))}</div><p>${L('↗ centre le profil. Chaque ligne se valide séparément. Hampel indique combien de fenêtres locales sur trois signalent le prélèvement.', '↗ centres the log. Apply edits one row at a time. Hampel counts local scales with a flag out of three.')}</p>${rows(true)}</section>` : `<section>${methods()}</section>${study()}`}`;
  tabs.forEach((_, i) =>
    on('tab' + i, () => {
      tab = i;
      render();
    }),
  );
  on('lang', () => {
    english = !english;
    render();
  });
  on(
    'mode',
    (e) => {
      const next = +e.target.value;
      e.target.value = c.mode;
      if (replace()) {
        recalc({ ...c, mode: next });
        render();
      }
    },
    'onchange',
  );
  on(
    'params',
    (e) => {
      e.preventDefault();
      const next = { ...c };
      for (const [k, val] of new FormData(e.target))
        next[k] = ['reference', 'contacts'].includes(k) ? val : val === '' ? null : Number(val);
      if (tab === 2) for (const k of ['auto', 'model', 'exclude', 'confirm']) next[k] = $(k).checked;
      capacity(next);
      if (replace()) {
        recalc(next);
        render();
      }
    },
    'onsubmit',
  );
  on(
    'lab',
    async (e) => {
      const file = e.target.files[0];
      if (!file) return;
      const cfg = c,
        docs = JSON.parse(await file.text()),
        id = await hash(docs);
      if (cfg !== c) return;
      const s = studyX(docs, c);
      lab = {
        id,
        excluded: s.excluded,
        scores: DX.metrics(s.all, c),
        folds: s.result.map((x, i) => ({ name: s.names[i], best: x.best, n: x.n, test: x.test.length })),
      };
      render();
    },
    'onchange',
  );
  if (tab === 2) return;
  if (tab === 3) exportsUI();
  const update = (w) => {
    plan = validatePlan(a, c, w);
    render();
  };
  on('rebuild', () => {
    if (replace()) {
      plan = propose(a, c);
      render();
    }
  });
  plan.forEach((x, i) => {
    on('go' + i, () => {
      tab = 0;
      index = a.r.findIndex((y) => y.d === x.depth);
      pinned = true;
      v.zoom = 4;
      render();
      $('chart').scrollIntoView({ block: 'center' });
    });
    on('del' + i, () => update(plan.filter((y) => y !== x)));
    on('edit' + i, () =>
      update(
        plan.map((y) =>
          x === y ? { start: $('start' + i).valueAsNumber, end: $('end' + i).valueAsNumber } : y,
        ),
      ),
    );
  });
  if (tab === 3) return;
  const chart = $('chart'),
    sticky = $('sticky'),
    svg = $('plot').querySelector('svg');
  const head = svg.cloneNode(false);
  head.setAttribute('viewBox', '0 0 1160 54');
  head.setAttribute('height', '54');
  for (const label of svg.querySelectorAll('text'))
    if (Number(label.getAttribute('y')) < 50 && label.parentNode === svg)
      head.append(label.cloneNode(true));
  sticky.append(head);
  chart.onscroll = () => {
    sticky.style.visibility = chart.scrollTop > 0 ? 'visible' : 'hidden';
  };
  move(index, true);
  chart.onscroll();
  on(
    'plot',
    (e) => {
      if (!pinned) locate(e);
    },
    'onpointermove',
  );
  on('plot', (e) => {
    locate(e);
    lock(!pinned);
  });
  on('lock', () => lock(!pinned));
  on(
    'depth',
    (e) => {
      lock(true);
      move(+e.target.value, true);
    },
    'oninput',
  );
  for (const [id, k] of [
    ['plus', 2],
    ['minus', 0.5],
    ['reset', 0],
  ])
    on(id, () => {
      v.zoom = Math.min(16, Math.max(1, v.zoom * k));
      render();
    });
  for (const k of ['bands', 'raw'])
    on(
      k,
      () => {
        v[k] = $(k).checked;
        render();
      },
      'onchange',
    );
  on('add', () => {
    const width = Math.max(c.resolution, c.thickness),
      start = +fmt(a.r[index].d - width / 2, 3);
    update([...plan, { start, end: start + width }]);
  });
}
async function init() {
  const q = new URLSearchParams(location.search),
    id = q.get('id');
  if (q.get('demo') === '1') data = demo();
  else {
    if (!/^[a-f0-9]{32}$/.test(id))
      throw Error('Ouvrir S10 depuis Diagraphie / Open S10 from Diagraphie');
    const url = '/api/datasets/' + id;
    data = await (await fetch(url)).json();
    if (
      !/^S10([_. -]|$)/i.test(data.metadata?.filename || '') ||
      (data.metadata.hole_id && !/^S10([_. -]|$)/i.test(data.metadata.hole_id))
    )
      throw Error('S10 uniquement / S10 only');
    const res = await (await fetch(url + '/prediction')).json();
    if (!res.stale && res.application?.processing_revision === data.history.length) {
      pred = res.application;
      model = res.model?.id;
    }
  }
  $('source').textContent = data.metadata.filename;
  digest = await hash([version, data.source_sha256, data.processed, data.history, model, pred?.rows]);
  key = 'drillx-plan-' + digest;
  history = JSON.parse(localStorage.getItem(key) || '[]');
  recalc(c);
  v = { top: a.lo, bottom: a.hi, zoom: 1, raw: true, bands: true };
  index = a.r.reduce((j, x, i) => (x.u > a.r[j].u ? i : j), 0);
  render();
}
init().catch((e) => {
  $('app').textContent = '';
  fail(e);
});

// Compare the same physical intervals before changing the protocol.
function stability() {
  const ids = [0, 1, 2, 4, 5, 9];
  return (
    `<h3>${L('Sensibilité du plan actuel', 'Current plan sensitivity')}</h3><p>${L('Nombre de lectures retenues par intervalle. Un tiret indique une couverture incomplète.', 'Retained readings per interval. A dash indicates incomplete coverage.')}</p>` +
    table(
      ['#', 'm', ...ids.map(method)],
      plan.map((x, i) => {
        const indices = a.r.flatMap((r, j) => (r.d >= x.start && r.d < x.end ? [j] : []));
        return [
          i + 1,
          fmt(x.start, 3) + '–' + fmt(x.end, 3),
          ...ids.map((k) => {
            const flags = indices.map((j) => a.modes[k].retained[j]);
            return flags.includes(null) ? '—' : flags.filter(Boolean).length + '/' + flags.length;
          }),
        ];
      }),
    )
  );
}
