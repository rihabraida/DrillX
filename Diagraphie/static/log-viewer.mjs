export const esc = (x) =>
  String(x ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;');
export const fmt = (v, n = 2) => (Number.isFinite(v) ? v.toFixed(n) : '—');
export const colors = {
  high: '#bc5126',
  moderate: '#ae7918',
  control: '#05746e',
  flank: '#9458a9',
  contact: '#bf222f',
  background: '#47729d',
  unknown: '#6e767d',
};
export function profile(a, c, plan, v, L) {
  const { top, bottom, zoom, raw, bands } = v,
    H = zoom * 660,
    W = 1160,
    pad = 54,
    h = H + pad + 20;
  const y = (d) => pad + ((d - top) * H) / (bottom - top),
    mode = a.modes[c.mode];
  const tracks = ['K %', 'eU ppm', 'eTh ppm', 'eU/eTh', 'eTh/K', 'eU/K', 'P₂O₅* %'];
  let g = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${h}" width="${W}" height="${h}" style="width:100%;height:auto;display:block;background:white" font-family="Segoe UI, Arial" fill="#173e44" font-size="13"><title>${L('Profil synchronisé', 'Synchronized log')}</title><defs><clipPath id="depthArea"><rect x="0" y="54" width="1160" height="${H}"/></clipPath></defs>`;
  const text = (x, y, t, size = 13, anchor = 'middle') =>
    `<text x="${x}" y="${y}" font-size="${size}" text-anchor="${anchor}">${esc(t)}</text>`;
  g +=
    text(32, 25, 'm') +
    text(108, 23, L('Unité', 'Unit')) +
    text(1007, 24, L('Alerte', 'Flag')) +
    text(1093, 24, L('Plan', 'Plan'));
  for (let i = 0; i < 7; i++)
    g += `<rect x="${154 + i * 117}" y="54" width="116" height="${H}" fill="${i % 2 ? '#f2f7f7' : '#fbfcfc'}"/>`;
  const tick =
    [0.01, 0.02, 0.05, 0.1, 0.2, 0.25, 0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000].find(
      (t) => (t * H) / (bottom - top) > 29,
    ) || Math.ceil((bottom - top) / 15);
  for (let d = Math.ceil(top / tick) * tick; d <= bottom; d += tick)
    g +=
      text(56, y(d) + 4, fmt(d, tick < 0.1 || tick === 0.25 ? 2 : 1), 12, 'end') +
      `<path d="M62 ${y(d)}H1157" stroke="#dce6e6"/>`;
  g += '<g clip-path="url(#depthArea)">';
  a.units.forEach((u, i) => {
    const Y = y(u.top_m),
      height = y(u.bottom_m) - Y;
    g += `<rect x="65" y="${Y}" width="84" height="${height}" fill="${['#cee2df', '#eddabb', '#cfdbea', '#e5d4db'][i % 4]}"><title>${esc(u.name)}</title></rect><path d="M65 ${Y}H1157" stroke="#879d9e" stroke-dasharray="4 4"/>`;
    if (height > 15) g += text(106, Y + height / 2 + 4, 'U' + (i + 1), 12);
  });
  plan.forEach((w, i) => {
    const Y = y(w.start),
      height = y(w.end) - Y;
    g += `<rect x="151" width="1003" y="${Y}" height="${height}" fill="${colors[w.kind]}" opacity=".08"/><rect x="1045" width="103" y="${Y}" height="${height}" fill="${colors[w.kind]}" rx="2"><title>${i + 1} · ${fmt(w.start, 3)}–${fmt(w.end, 3)} m</title></rect>`;
    if (height >= 13) g += `<g fill="white">${text(1096, Y + height / 2 + 4, 'P' + (i + 1), 11)}</g>`;
  });
  a.r.forEach((x, i) => {
    if (mode.flags[i])
      g += `<rect x="980" width="54" y="${y(x.d) - 1.5}" height="${Math.max(3, Math.min(8, (H * a.step) / (bottom - top)))}" fill="${mode.retained[i] ? '#c05025' : '#ebc398'}"/>`;
  });
  g += '</g>';
  tracks.forEach((name, j) => {
    const left = 160 + 117 * j,
      color = ['#26739a', '#006e5c', '#b26928', '#3c65a0', '#7b5797', '#a55654', '#5b7660'][j];
    const points = a.r.map((r, i) => ({
      d: r.d,
      v: j < 3 ? [r.k, r.u, r.t][j] : j === 6 ? r.p : r.rat[j - 3][0],
      err: j < 3 ? [r.ek, r.eu, r.et][j] : j === 6 ? null : r.rat[j - 3][1],
      o: r.raw[j],
      od: r.rawDepth,
      t: j === 1 ? mode.limits[i] : null,
    }));
    const max =
      points.reduce(
        (m, p) =>
          Math.max(
            m,
            p.v ?? 0,
            raw ? (p.o ?? 0) : 0,
            p.t ?? 0,
            bands && p.v != null ? p.v + (p.err || 0) : 0,
          ),
        0,
      ) || 1;
    const X = (n) => left + 104 * Math.max(0, Math.min(n / max, 1));
    g +=
      text(left + 52, 21, name) +
      text(left, 41, '0', 11, 'start') +
      text(left + 104, 41, fmt(max, 1), 11, 'end') +
      '<g clip-path="url(#depthArea)">';
    for (const key of ['o', 't', 'v']) {
      if ((key === 'o' && (!raw || j >= 3)) || (key === 't' && j !== 1)) continue;
      let path = '',
        dots = '',
        last = null;
      for (const p of points) {
        const d = key === 'o' ? p.od : p.d,
          n = p[key];
        if (!Number.isFinite(n) || !Number.isFinite(d) || n < 0) {
          last = null;
          continue;
        }
        const isolated = last == null || Math.abs(d - last) > a.gap;
        path += (isolated ? 'M' : 'L') + X(n).toFixed(2) + ' ' + y(d).toFixed(2);
        last = d;
        if (key === 'v' && bands && p.err > 0)
          g += `<path d="M${X(n - p.err)} ${y(d)}H${X(n + p.err)}" stroke="${color}" opacity=".16" stroke-width="${Math.max(2, Math.min(12, (H * a.step) / (bottom - top)))}"/>`;
        if (isolated) dots += `<circle cx="${X(n)}" cy="${y(d)}" r="1.6" fill="${color}"/>`;
      }
      g += `<path d="${path}" fill="none" stroke="${key === 'v' ? color : key === 'o' ? '#829398' : '#cb5624'}" stroke-width="${key === 'v' ? 1.7 : 1.1}" stroke-dasharray="${key === 'v' ? 'none' : '4 3'}"/>${dots}`;
    }
    g += '</g>';
  });
  return g + '</svg>';
}
