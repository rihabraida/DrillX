"""A printable survey header, final interpretation, predictions and log plates."""
import base64
import hashlib
from collections import Counter
from datetime import date, datetime, timezone
from html import escape
import math
import statistics

from . import phosphate, prediction
from .parser import CURVES, DataError

FIELDS = {
    'project': 150, 'borehole': 150, 'company': 150, 'log_date': 10, 'log_type': 150,
    'engineer': 150, 'instrument': 150, 'calibration_date': 10, 'calibration_reference': 200,
    'depth_reference': 150, 'water_depth_m': 30, 'casing_diameter_mm': 30,
    'collar_elevation_m': 30, 'coordinate_reference': 150, 'analyst': 150, 'analysis_date': 10,
    'general_notes': 4000, 'environmental_notes': 4000, 'interpretation': 6000, 'conclusions': 4000,
    'threshold_pct': 30,
}
PALETTE = ['#c9ac7a', '#9db56c', '#83b3c1', '#d89b78', '#ac8bc5', '#83b59c', '#d6b566', '#93aed0']
PRINT_SCRIPT = """document.addEventListener('DOMContentLoaded',()=>{document.getElementById('report-print-button').addEventListener('click',()=>window.print());if(new URLSearchParams(location.search).get('print')==='1')Promise.all([...document.images].map(image=>image.decode().catch(()=>{}))).then(()=>window.print());});"""
PRINT_SCRIPT_HASH = base64.b64encode(hashlib.sha256(PRINT_SCRIPT.encode()).digest()).decode()


def settings(dataset):
    return dataset.get('report', {'revision': 0, 'fields': {}})


def interval_threshold(dataset):
    value = prediction.state(dataset).get('application') or {}
    return value.get('options', {}).get('threshold_pct', 5)


def default_fields(dataset, model, result=None):
    result = result or summary(dataset, model, interval_threshold(dataset))
    metadata = dataset['metadata']
    notes = (f"Analysis of {metadata['filename']}: {result['readings']} readings from {fmt(result['top_m'])} to "
             f"{fmt(result['bottom_m'])} m. The report uses applied processing revision {result['processing_revision']}. "
             'Original readings and source plot images are preserved.')
    ranges = '; '.join(f"{label} {fmt(result['curves'][key]['min'])}–{fmt(result['curves'][key]['max'])} {unit}"
                       for key, label, unit in [('K_pct', 'K', '%'), ('U_ppm', 'U', 'ppm'), ('Th_ppm', 'Th', 'ppm')]
                       if result['curves'][key]['count'])
    interpretation = f'The applied measurements show {ranges}. ' if ranges else ''
    if result['peak']:
        peak = result['peak']
        interpretation += (f"The reference model predicts P₂O₅ for {result['estimated_count']} readings, with a maximum of "
                           f"{fmt(peak['estimated_P2O5_pct'])}% at {fmt(peak['depth_m'])} m. ")
    else:
        interpretation += 'No current P₂O₅ prediction is available; check the input measurements and prediction status. '
    if result['lithology_counts']:
        rock, count = max(result['lithology_counts'].items(), key=lambda item: item[1])
        interpretation += f'The most frequent predicted lithology is {rock} ({count} readings). '
    interpretation += 'This is an automatic interpretation of measurements and model outputs, pending geological review.'
    conclusions = 'Review the measured curves and quality flags, then compare predicted lithology and phosphate content with geological observations and laboratory assays.'
    if result['peak']:
        conclusions += f" Prioritize the interval around {fmt(result['peak']['depth_m'])} m for review, where the model predicts the highest P₂O₅."
    if (result.get('model') or {}).get('origin') == 'synthetic':
        conclusions += ' The reference model was trained on simulated data and needs site-specific validation.'
    today = datetime.now(timezone.utc).date().isoformat()
    return {'project': 'DrillX exploration project', 'borehole': metadata['hole_id'], 'company': 'DrillX',
            'analysis_date': today, 'analyst': 'DrillX automatic analysis', 'log_type': 'Spectral gamma ray',
            'general_notes': notes, 'interpretation': interpretation, 'conclusions': conclusions}


def update(dataset, request):
    if not isinstance(request, dict):
        raise DataError('Report settings must be an object.')
    for key, actual in [('expected_revision', settings(dataset)['revision']), ('expected_processing_revision', len(dataset['history']))]:
        value = request.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or value != actual:
            raise DataError('The report or acquisition changed. Reload before saving.')
    fields = request.get('fields')
    if not isinstance(fields, dict) or set(fields) - FIELDS.keys():
        raise DataError('Unknown report header fields.')
    clean = {}
    for key, value in fields.items():
        if not isinstance(value, str) or len(value.strip()) > FIELDS[key]:
            raise DataError(f'Invalid report field: {key}.')
        clean[key] = value.strip()
        if clean[key] and key.endswith('_date'):
            try:
                date.fromisoformat(clean[key])
            except ValueError as error:
                raise DataError('Report dates must use YYYY-MM-DD.') from error
        if clean[key] and key in ('water_depth_m', 'casing_diameter_mm', 'collar_elevation_m', 'threshold_pct'):
            try:
                numeric = float(clean[key])
            except ValueError as error:
                raise DataError(f'{key} must be numeric.') from error
            if not math.isfinite(numeric) or (key != 'collar_elevation_m' and numeric < 0):
                raise DataError(f'Invalid {key}.')
            if key == 'threshold_pct' and numeric > 100:
                raise DataError('Choose a report P₂O₅ threshold between 0 and 100%.')
    dataset['report'] = {'revision': settings(dataset)['revision'] + 1, 'fields': clean,
                         'updated_at': datetime.now(timezone.utc).isoformat()}
    return dataset['report']


def fmt(value, places=2):
    return '—' if value is None else f'{value:,.{places}f}'


def summary(dataset, model, threshold=5):
    if not isinstance(threshold, (int, float)) or isinstance(threshold, bool) or not math.isfinite(threshold) or not 0 <= threshold <= 100:
        raise DataError('Choose a report P₂O₅ threshold between 0 and 100%.')
    state = prediction.view(dataset, model)
    application = state['application'] if not state['stale'] else None
    rows = dataset['processed']
    depths = [row['depth_m'] for row in rows]
    curves = {}
    for key in CURVES:
        values = [row[key] for row in rows if row.get(key) is not None and math.isfinite(row[key])]
        curves[key] = {'count': len(values), 'min': min(values) if values else None,
                       'max': max(values) if values else None, 'mean': statistics.fmean(values) if values else None}
    estimates = [row for row in application['rows'] if row['estimated_P2O5_pct'] is not None] if application else []
    peak = max(estimates, key=lambda row: row['estimated_P2O5_pct']) if estimates else None
    return {'readings': len(rows), 'top_m': min(depths), 'bottom_m': max(depths), 'curves': curves,
            'flagged': sum(bool(row['qc_flags']) for row in rows), 'processing_revision': len(dataset['history']),
            'flag_counts': dict(Counter(flag for row in rows for flag in row['qc_flags'])),
            'prediction_stale': state['stale'], 'application': application, 'model': state['model'] if application else model,
            'estimated_count': len(estimates), 'estimated_mean': statistics.fmean(row['estimated_P2O5_pct'] for row in estimates) if estimates else None,
            'peak': peak, 'threshold_pct': threshold,
            'intervals': phosphate.candidate_intervals(application, threshold) if application else [],
            'lithology_counts': dict(Counter(row['predicted_lithology'] for row in application['rows'] if row.get('predicted_lithology'))) if application else {}}


def tracks_svg(dataset, result):
    width, height, left, top, bottom = 1120, 950, 65, 110, 875
    track_width = (width - left - 20) / 6
    low, high = result['top_m'], result['bottom_m']
    if high == low:
        high = low + 1
    y = lambda value: top + (value - low) / (high - low) * (bottom - top)
    numeric = sorted(dataset['processed'], key=lambda row: (row['depth_m'], row['sample']))
    predicted = sorted(result['application']['rows'], key=lambda row: (row['depth_m'], row['sample'])) if result['application'] else []
    output = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-label="Final depth-aligned gamma and prediction tracks">',
              '<rect width="1120" height="950" fill="white"/>', '<g font-family="Arial,sans-serif" fill="#263f36">']
    labels = [('GR_API', 'Gamma ray', 'API', '#9b874c'), ('K_pct', 'Potassium', '%', '#578bad'),
              ('U_ppm', 'Uranium', 'ppm', '#5a9269'), ('Th_ppm', 'Thorium', 'ppm', '#c37c64'),
              ('estimated_P2O5_pct', 'Predicted P₂O₅', '%', '#9672aa'), ('lithology', 'Predicted lithology', '', '#536d5e')]
    for tick in range(11):
        depth = low + (high - low) * tick / 10
        output.append(f'<text x="{left - 8}" y="{y(depth)+4:.2f}" text-anchor="end" font-size="12">{fmt(depth)}</text>')
    output.append(f'<text transform="translate(17 {(top+bottom)/2}) rotate(-90)" text-anchor="middle" font-size="14">Depth (m)</text>')
    model = result['model'] or {}
    classes = sorted(model.get('lithology_model', {}).get('classes', []))
    colors = {name: PALETTE[index % len(PALETTE)] for index, name in enumerate(classes)}
    for index, (key, title, unit, color) in enumerate(labels):
        x0, span = left + index * track_width, track_width - 8
        output.append(f'<text x="{x0+span/2:.2f}" y="53" text-anchor="middle" font-size="13" font-weight="bold">{title}</text><text x="{x0+span/2:.2f}" y="72" text-anchor="middle" font-size="11">{unit}</text>')
        output.append(f'<rect x="{x0:.2f}" y="{top}" width="{span:.2f}" height="{bottom-top}" fill="#fbfcfa" stroke="#809289"/>')
        for tick in range(11):
            output.append(f'<path d="M{x0:.2f},{y(low+(high-low)*tick/10):.2f}h{span:.2f}" stroke="#dce4de" stroke-dasharray="2 3"/>')
        if key == 'lithology':
            for row in predicted:
                label = row.get('predicted_lithology')
                output.append(f'<rect x="{x0+1:.2f}" y="{y(row["from_m"]):.2f}" width="{span-2:.2f}" height="{max(.5,y(row["to_m"])-y(row["from_m"])):.2f}" fill="{colors.get(label,"#e6e9e3")}"><title>{escape(label or "Unclassified")}</title></rect>')
            continue
        points = predicted if index == 4 else numeric
        values = [row[key] for row in points if row.get(key) is not None]
        if not values:
            output.append(f'<text x="{x0+span/2:.2f}" y="{(top+bottom)/2}" text-anchor="middle" font-size="11">No values</text>')
            continue
        minimum, maximum = min(0, min(values)), max(values)
        if minimum == maximum:
            maximum = minimum + 1
        x = lambda value: x0 + (value - minimum) / (maximum - minimum) * span
        output.append(f'<text x="{x0:.2f}" y="98" font-size="10">{fmt(minimum)}</text><text x="{x0+span:.2f}" y="98" text-anchor="end" font-size="10">{fmt(maximum)}</text>')
        for tick in (1, 2, 3):
            output.append(f'<path d="M{x0+span*tick/4:.2f},{top}v{bottom-top}" stroke="#dce4de" stroke-dasharray="2 3"/>')
        depth_steps = [b['depth_m']-a['depth_m'] for a, b in zip(points, points[1:]) if b['depth_m'] > a['depth_m']]
        gap = statistics.median(depth_steps) * 1.5 if depth_steps else math.inf
        parts, previous = [], None
        for row in points:
            value = row.get(key)
            if value is None:
                previous = None
                continue
            command = 'L' if previous is not None and row['depth_m']-previous <= gap+1e-9 else 'M'
            parts.append(f'{command}{x(value):.2f},{y(row["depth_m"]):.2f}')
            previous = row['depth_m']
        output.append(f'<path d="{" ".join(parts)}" fill="none" stroke="{color}" stroke-width="1.7"/>')
        if len(values) == 1:
            row = next(row for row in points if row.get(key) is not None)
            output.append(f'<circle cx="{x(row[key]):.2f}" cy="{y(row["depth_m"]):.2f}" r="3" fill="{color}"/>')
    output.append('</g></svg>')
    legend = ''.join(f'<span class="legend-item"><i style="background:{color}"></i>{escape(name)}</span>' for name, color in colors.items())
    return ''.join(output), legend


STYLE = '''
*{box-sizing:border-box}body{margin:0;background:#e9edeb;color:#18382c;font:12px/1.6 Arial,sans-serif}.report-toolbar{position:sticky;top:0;z-index:2;background:#183d2e;color:white;padding:12px 24px;display:flex;justify-content:space-between;align-items:center;gap:16px}.report-toolbar button{background:white;color:#183d2e;border:0;border-radius:5px;padding:10px 16px;font-weight:bold;cursor:pointer}.report-page{background:white;max-width:900px;min-height:1120px;margin:24px auto;padding:54px 56px;break-after:page;position:relative}.report-title{text-align:center;border-bottom:2px solid #285d46;padding-bottom:20px;margin-bottom:26px}.report-title h1{font-size:23px;margin:0 0 4px}.report-title p{margin:0;color:#61776a}.report-title h2{font-size:17px;margin:20px 0 0}.report-meta{display:grid;grid-template-columns:1fr 1fr;gap:10px 24px;margin-bottom:24px}.report-meta p{margin:0}h3{font-size:14px;border-bottom:1px solid #d4dfd7;padding-bottom:6px;margin:26px 0 12px}table{width:100%;border-collapse:collapse;font-size:11px}th,td{padding:9px 10px;border:1px solid #d4dfd7;text-align:left;vertical-align:top;overflow-wrap:anywhere}th{background:#f1f6f2;font-weight:bold}.header-table th{width:24%}p{overflow-wrap:anywhere}.narrative{white-space:pre-wrap}.muted{color:#61776a}.notice{padding:12px 14px;background:#f5f1fa;border-left:3px solid #9672aa;font-size:11px}.report-footer{margin-top:30px;border-top:1px solid #d4dfd7;padding-top:10px;font-size:10px;color:#61776a}.report-plot svg{display:block;width:100%;height:auto}.legend{display:flex;gap:10px;flex-wrap:wrap;font-size:10px}.legend-item{display:inline-flex;align-items:center;gap:4px}.legend-item i{width:9px;height:9px;display:inline-block}.reference-image{width:100%;max-height:820px;object-fit:contain}.results-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}.result-box{padding:12px;border:1px solid #d4dfd7}.result-box strong{display:block;font-size:20px}.report-page:last-child{break-after:auto}@media(max-width:700px){.report-page{margin:12px;padding:28px 20px;min-height:0}.report-meta{grid-template-columns:1fr}.results-grid{grid-template-columns:1fr}.report-toolbar{font-size:11px}}@media print{@page{size:A4;margin:12mm}.report-toolbar{display:none}body{background:white;font-size:10px}.report-page{margin:0;padding:8mm 3mm;max-width:none;min-height:0}.report-title h1{font-size:18px}.report-plot svg{max-height:220mm}th,td{padding:6px 8px}tr,figure,.result-box{break-inside:avoid}.reference-image{max-height:220mm}.report-footer{font-size:8px}}
'''


def result_plots(result):
    application = result['application']
    estimates = [row for row in application['rows'] if row.get('estimated_P2O5_pct') is not None] if application else []
    plots = []
    if estimates:
        width, height, left, top, right, bottom = 720, 290, 62, 30, 695, 238
        xmax = max(1, max(row['U_ppm'] for row in estimates))
        ymax = max(1, max(row['estimated_P2O5_pct'] for row in estimates))
        x = lambda value: left+value/xmax*(right-left)
        y = lambda value: bottom-value/ymax*(bottom-top)
        svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-label="Uranium and predicted phosphate values">', '<rect width="720" height="290" fill="white"/>']
        for index in range(5):
            px, py = x(xmax*index/4), y(ymax*index/4)
            svg.append(f'<path d="M{px},{top}V{bottom}M{left},{py}H{right}" stroke="#e2e9e3"/><text x="{px}" y="{bottom+18}" text-anchor="middle" font-size="10" fill="#61776a">{fmt(xmax*index/4,1)}</text><text x="{left-8}" y="{py+4}" text-anchor="end" font-size="10" fill="#61776a">{fmt(ymax*index/4,1)}</text>')
        stride = max(1, math.ceil(len(estimates)/600))
        for row in estimates[::stride]:
            svg.append(f'<circle cx="{x(row["U_ppm"]):.2f}" cy="{y(row["estimated_P2O5_pct"]):.2f}" r="2.3" fill="#9672aa" opacity=".65"/>')
        svg.append(f'<text x="{(left+right)/2}" y="280" text-anchor="middle" font-size="12" fill="#284e3a">Uranium (ppm)</text><text transform="translate(16 {(top+bottom)/2}) rotate(-90)" text-anchor="middle" font-size="12" fill="#284e3a">Predicted P₂O₅ (%)</text></svg>')
        plots.append('<h3>Uranium–P₂O₅ relationship</h3>'+''.join(svg)+'<p class="muted">Applied uranium readings against their model predictions. The relationship follows the fitted calibration; these are not independent laboratory assays.</p>')
    counts = dict(result['lithology_counts'])
    if application:
        unclassified = len(application['rows'])-sum(counts.values())
        if unclassified:
            counts['Unclassified'] = unclassified
    if counts:
        height = max(170, len(counts)*33+48)
        maximum = max(counts.values())
        svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 {height}" role="img" aria-label="Predicted lithology distribution"><rect width="720" height="{height}" fill="white"/>']
        for index, (name, count) in enumerate(sorted(counts.items())):
            y = 24+index*33
            svg.append(f'<text x="170" y="{y+15}" text-anchor="end" font-size="12" fill="#284e3a">{escape(name)}</text><rect x="184" y="{y}" width="{count/maximum*465:.2f}" height="22" rx="2" fill="{PALETTE[index%len(PALETTE)] if name != "Unclassified" else "#dce3dc"}"/><text x="{194+count/maximum*465:.2f}" y="{y+15}" font-size="12" fill="#284e3a">{count}</text>')
        svg.append('</svg>')
        plots.append('<h3>Predicted lithology distribution</h3>'+''.join(svg)+'<p class="muted">Reading counts by predicted class; counts do not represent geological thickness or reserves.</p>')
    return '<div class="report-summary-plots">'+''.join(plots)+'</div>' if plots else ''


def render(dataset, model, threshold=None, image_loader=None, strict=True):
    if threshold is None:
        threshold = interval_threshold(dataset)
    result = summary(dataset, model, threshold)
    if strict and result['prediction_stale']:
        raise DataError('Open Prédictions to refresh predictions before generating the final report.')
    fields = {**default_fields(dataset, model, result), **settings(dataset)['fields']}
    text = lambda key, default='Not provided': escape(fields.get(key) or default)
    meta = dataset['metadata']
    hole = escape(fields.get('borehole') or meta['hole_id'])
    title = f'<div class="report-title"><h1>Spectral Gamma Ray Borehole Survey</h1><p>{text("company", "DrillX · Diagraphie")}</p>'
    footer = f'<footer class="report-footer">DrillX · Borehole {hole} · Processing revision {len(dataset["history"])} · Source: {escape(meta["filename"])}<br>Generated {datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")}</footer>'
    def page(label, content):
        return '<section class="report-page">'+title+f'<h2>{label}</h2></div><div class="report-meta"><p><b>Project:</b> {text("project")}</p><p><b>Borehole:</b> {hole}</p><p><b>Log type:</b> {text("log_type", "Spectral gamma ray")}</p><p><b>Report date:</b> {text("analysis_date")}</p></div>'+content+footer+'</section>'
    def table(headers, rows):
        return '<table><thead><tr>'+''.join('<th>'+escape(str(h))+'</th>' for h in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+str(value)+'</td>' for value in row)+'</tr>' for row in rows)+'</tbody></table>'
    def note(key):
        return '<p class="narrative">'+text(key)+'</p>'
    header = '<h3>Survey overview</h3>'+table(['Field', 'Value'], [
        ['Source file / worksheet', escape(meta['filename']) + (' / '+escape(meta['worksheet']) if meta.get('worksheet') else '')],
        ['Depth range (m)', f'{fmt(result["top_m"])} – {fmt(result["bottom_m"])}'],
        ['Readings', result['readings']], ['Acquisition run', escape(meta['run_id'])],
        ['Prepared by', text('analyst')], ['Processing revision', result['processing_revision']],
        ['Source type', 'Image-digitized readings' if dataset.get('digitization') else escape(meta['format'])],
    ])+'<h3>Analysis summary</h3>'+note('general_notes')
    if dataset.get('digitization'):
        header += '<p class="notice">Numerical readings were digitized from a plot image using operator-calibrated axes. Values between trace points are interpolated; image resolution and trace selection affect accuracy. The source image and calibration are preserved.</p>'
    peak = result['peak']
    results = '<div class="results-grid">'+''.join(f'<div class="result-box"><span>{label}</span><strong>{value}</strong></div>' for label, value in [
        ['Valid P₂O₅ predictions', f'{result["estimated_count"]} / {result["readings"]}'],
        ['Peak predicted P₂O₅', fmt(peak['estimated_P2O5_pct'])+' %' if peak else '—'],
        ['Intervals above threshold', str(len(result['intervals']))],
    ])+'</div><h3>Final measured-curve statistics</h3>'+table(['Curve', 'Unit', 'Minimum', 'Mean', 'Maximum', 'Available readings'], [
        [label, unit, fmt(result['curves'][key]['min']), fmt(result['curves'][key]['mean']), fmt(result['curves'][key]['max']), result['curves'][key]['count']]
        for key, label, unit in [('GR_API','Gamma ray','API'),('K_pct','Potassium','%'),('U_ppm','Uranium','ppm'),('Th_ppm','Thorium','ppm')]
    ])
    results += f'<h3>Automatic results summary</h3><p>The applied log contains {result["readings"]} readings from {fmt(result["top_m"])} to {fmt(result["bottom_m"])} m; {result["flagged"]} readings carry quality flags. {len(dataset["edits"])} value adjustment(s) are saved. Original readings and attached source images are preserved.</p>'
    if result['flag_counts'].get('Missing GR_API'):
        results += f'<p>Total gamma is not available for {result["flag_counts"]["Missing GR_API"]} reading(s). It is an optional curve for K/U/Th imports and does not by itself exclude lithology or P₂O₅ predictions.</p>'
    if peak:
        results += f'<p>The highest predicted P₂O₅ is {fmt(peak["estimated_P2O5_pct"])}% at {fmt(peak["depth_m"])} m. The mean across available predictions is {fmt(result["estimated_mean"])}%; this is a reading mean, not a depth-weighted ore grade. {len(result["intervals"])} candidate interval(s) meet the selected threshold of {fmt(threshold)}%.</p>'
    else:
        results += '<p>No current P₂O₅ predictions are available. Missing or excluded predictions are not zero values.</p>'
    if result['lithology_counts']:
        results += table(['Predicted lithology', 'Classified readings'], [(escape(key), value) for key, value in sorted(result['lithology_counts'].items())])
    if peak:
        slope = result['model']['slope']
        relationship = 'remain constant' if abs(slope) < 1e-12 else 'increase' if slope > 0 else 'decrease'
        results += f'<h3>Model-based interpretation</h3><p>Within this calibration, predicted phosphate content tends to {relationship} with uranium. The listed above-threshold intervals identify where the model suggests potentially phosphatic material for geological review. Predicted lithology provides K/U/Th context; neither output confirms geological contacts or laboratory grade.</p>'
    results += '<h3>Interpretation</h3>'+note('interpretation')+'<h3>Conclusions / recommended follow-up</h3>'+note('conclusions')
    if result['model']:
        trained = result['model']
        results += '<p class="notice">Lithology and P₂O₅ are model predictions, not laboratory assays or approved geological descriptions. '+('The predictor was trained on simulated F1 data; its evaluation does not establish field accuracy. ' if trained.get('origin') == 'synthetic' else '')+f'Model: {escape(trained["id"])}. Calibration: predicted P₂O₅ (%) = {trained["slope"]:.4f} × U (ppm) + {trained["intercept"]:.4f}. This equation is specific to the reference calibration.</p>'
    svg, legend = tracks_svg(dataset, result)
    plates = '<div class="report-plot">'+svg+'</div><p class="muted">Applied readings; depth increases downward. Missing predictions leave gaps. Gray lithology bands are unclassified. The GR interpretation and source units retain the acquisition limitations.</p><div class="legend">'+legend+'</div>'
    pages = [page('Log Header', header), page('Final Results, Analysis & Interpretation', results), page('Final Log Tracks & Predictions', plates)]
    charts = result_plots(result)
    if charts:
        pages.append(page('Analysis & Prediction Plots', charts))
    if result['intervals']:
        rows = []
        for index, interval in enumerate(result['intervals'][:50], 1):
            rows.append([index, fmt(interval['top_m']), fmt(interval['bottom_m']), fmt(interval['apparent_thickness_m']), fmt(interval['peak_P2O5_pct']), interval['readings']])
        pages.append(page('Potentially Phosphatic Intervals', f'<p>Threshold: predicted P₂O₅ ≥ {fmt(threshold)}%. These are measurement supports, not confirmed geological layer thicknesses.</p>'+table(['Interval','Top (m)','Bottom (m)','Apparent thickness (m)','Peak P₂O₅ (%)','Readings'], rows)+('<p>First 50 intervals shown; the full per-reading threshold flags are available in the predictions CSV.</p>' if len(result['intervals']) > 50 else '')))
    if image_loader:
        for image in dataset.get('plot_images', []):
            payload = image_loader(image)
            source = 'data:'+image['content_type']+';base64,'+base64.b64encode(payload).decode()
            label = 'Source Plot — Digitization Reference' if dataset.get('digitization', {}).get('image_id') == image['id'] else 'Attached Plot'
            pages.append(page(label, '<figure><img class="reference-image" src="'+source+'" alt="'+escape(image['filename'], quote=True)+'"><figcaption>'+escape(image['filename'])+'</figcaption></figure>'))
    print_style = '@media print{body{font-size:9.5px;line-height:1.35}.report-page{padding:4mm 2mm}.report-title{padding-bottom:10px;margin-bottom:12px}.report-title h1{font-size:17px}.report-title h2{font-size:13px;margin:12px 0 0}.report-meta{gap:5px 18px;margin-bottom:12px}h3{font-size:12px;margin:12px 0 6px;padding-bottom:4px;break-after:avoid}th,td{font-size:9px;padding:4px 6px}.result-box{padding:8px}.result-box strong{font-size:17px}.notice{padding:8px 10px;font-size:9px}.report-footer{margin-top:12px;padding-top:6px;break-before:avoid;break-inside:avoid}.reference-image{max-height:175mm}.report-plot svg{max-height:185mm}}'
    return '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>DrillX Survey Report — '+hole+'</title><style>'+STYLE+print_style+'</style><script>'+PRINT_SCRIPT+'</script></head><body><div class="report-toolbar"><span>DrillX · Global survey report</span><button id="report-print-button">Print / Save as PDF</button></div>'+''.join(pages)+'</body></html>'
