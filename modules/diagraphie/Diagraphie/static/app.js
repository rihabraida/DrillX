import {initializePhosphate, openPhosphate, phosphateDatasetChanged, predictionsCurrent, selectedPhosphate} from '/phosphate.js';
import {targetTracksSVG, predictionsReady, predictionThreshold, currentPredictionView, renderPredictionSelection} from '/target-tracks.js';
import {initializeIntake, queuePlotImages, isPlotImage, attachPendingPlots} from '/intake.js';
import {initializeReportBuilder, renderReportBuilder, previewReport} from '/report-builder.js';
const embedded = new URLSearchParams(location.search).get('embedded') === '1';
document.documentElement.classList.toggle('embedded', embedded);
const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];
const curves = [
  {key:'GR_API', name:'Gamma ray', short:'GR', unit:'API', color:'#9b874c'},
  {key:'K_pct', name:'Potassium', short:'K', unit:'%', color:'#578bad'},
  {key:'U_ppm', name:'Uranium', short:'U', unit:'ppm', color:'#5a9269'},
  {key:'Th_ppm', name:'Thorium', short:'Th', unit:'ppm', color:'#c37c64'},
];
const steps=['upload','correct','export'];
const state = {data:null, selected:0, tab:'tracks', step:'upload', dirty:false, page:0, sorted:[], actions:[], editingActionIndex:null, preview:null, previewLoading:false, previewSequence:0, previewError:''};
let correctionPreviewTimer;
const icons = {
  chevron:'<path d="m9 5 7 7-7 7"/>',
  target:'<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/><path d="M12 1v3m0 16v3M1 12h3m16 0h3"/>',
  drill:'<path d="M6 3h12M8 3v6l4 4 4-4V3M12 13v8m-3-3 3 3 3-3"/>',
  menu:'<path d="M4 6h16M4 12h16M4 18h16"/>',
  upload:'<path d="M12 16V3m-5 5 5-5 5 5M4 15v5a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-5"/>',
  layers:'<path d="m12 3 10 5-10 5L2 8Zm-9 9 9 5 9-5M3 16l9 5 9-5"/>',
  plus:'<path d="M12 5v14M5 12h14"/>',
  arrow:'<path d="M4 12h16m-6-6 6 6-6 6"/>',
  file:'<path d="M14 2H5v20h14V7Zm0 0v6h5M8 12h8m-8 4h8"/>',
  sliders:'<path d="M4 7h6m4 0h6M4 17h10m4 0h2M10 3v8m8 2v8"/>',
  download:'<path d="M12 3v13m-5-5 5 5 5-5M4 16v5h16v-5"/>',
  shield:'<path d="m12 2 8 3v6c0 6-8 11-8 11S4 17 4 11V5Zm-4 9 3 3 5-6"/>',
  help:'<circle cx="12" cy="12" r="9"/><path d="M9 9a3 3 0 0 1 6 0c0 2-3 2-3 4m0 3v1"/>',
  check:'<path d="m5 12 4 4L19 6"/>',
  edit:'<path d="m16 3 5 5-12 12-6 1 1-6Zm-3 3 5 5M3 21h18"/>',
  info:'<circle cx="12" cy="12" r="9"/><path d="M12 11v6m0-10v1"/>',
  chart:'<path d="M3 3v18h18M6 15l4-7 4 9 7-12"/>',
  table:'<rect x="3" y="4" width="18" height="16" rx="1"/><path d="M3 9h18M3 14h18M9 4v16M15 4v16"/>',
};
function renderIcons(root=document) {
  root.querySelectorAll('[data-icon]').forEach(el => {
    el.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[el.dataset.icon] || icons.file}</svg>`;
  });
}
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = (value, places=2) => value == null ? '—' : Number(value).toLocaleString('en-US',{minimumFractionDigits:places,maximumFractionDigits:places});
const present = value => typeof value === 'number' && Number.isFinite(value);
let toastTimer;
function toast(message, error=false) {
  $('#toast').textContent=message;
  $('#toast').className=error?'error':'';
  $('#toast').hidden=false;
  clearTimeout(toastTimer);
  toastTimer=setTimeout(()=>$('#toast').hidden=true,error?9000:4500);
}
async function api(url, options={}) {
  const response=await fetch(url, options);
  const data=await response.json();
  if(!response.ok) throw new Error(data.error || 'The request failed. Please try again.');
  return data;
}
async function busy(message, action) {
  $('#busy-text').textContent=message;
  $('#busy').hidden=false;
  document.body.setAttribute('aria-busy','true');
  try { return await action(); }
  catch(error) { toast(error.message,true); return null; }
  finally { $('#busy').hidden=true; document.body.removeAttribute('aria-busy'); }
}
function setSidebar(open) {
  open=!embedded&&open&&window.matchMedia('(max-width: 760px)').matches;
  document.body.classList.toggle('sidebar-open',open);
  $('#menu-toggle').setAttribute('aria-expanded',String(open));
  $('#sidebar-backdrop').hidden=!open;
  $('.shell').inert=open;
  if(open){
    $('#workflow-sidebar').setAttribute('role','dialog');
    $('#workflow-sidebar').setAttribute('aria-modal','true');
    $('#sidebar-close').focus();
  }else{
    $('#workflow-sidebar').removeAttribute('role');
    $('#workflow-sidebar').removeAttribute('aria-modal');
  }
}
function expandModule(module, expanded) {
  const button=$(`[data-module-toggle="${module}"]`);
  const panel=document.getElementById(button.getAttribute('aria-controls'));
  button.setAttribute('aria-expanded',String(expanded));
  panel.hidden=!expanded;
  button.closest('.module-group').classList.toggle('expanded',expanded);
}
function switchStep(step, scroll=true) {
  if(step!=='upload' && !state.data) return;
  state.step=step;
  expandModule('gamma',true);
  $('#upload-view').hidden=step!=='upload';
  $('#workspace-view').hidden=step!=='correct';
  $('#export-view').hidden=step!=='export';
  const order=steps;
  $$('.step').forEach(el=>{
    el.classList.toggle('active',el.dataset.step===step);
    el.classList.toggle('done',Boolean(state.data)&&order.includes(step)&&order.includes(el.dataset.step)&&order.indexOf(el.dataset.step)<order.indexOf(step));
    el.disabled=!el.dataset.step||(el.dataset.step!=='upload' && !state.data);
    if(el.dataset.step===step) el.setAttribute('aria-current','step'); else el.removeAttribute('aria-current');
  });
  if(step==='export') renderResult();
  renderMode();
  const wasOpen=document.body.classList.contains('sidebar-open');
  setSidebar(false);
  if(wasOpen)$('#page-title').focus({preventScroll:true});
  if(scroll) window.scrollTo({top:0,behavior:'smooth'});
}
function renderMode() {
  $$('[data-step-only]').forEach(el=>el.hidden=el.dataset.stepOnly!==state.step);
  $('#workspace-view').dataset.mode=state.step;
  $('#page-title').textContent={upload:'Upload',correct:'Correct & visualize',export:'Generate'}[state.step];
  $('#stage-indicator').textContent=`Step ${steps.indexOf(state.step)+1} of 3`;
  $('#step-description').textContent={upload:'Import TFD, CSV or Excel measurements, or digitize a plot image.',correct:'Check and correct the log, then see its lithology, P₂O₅ and interval predictions in the Prédictions tab.',export:'Download corrected measurements, predictions, plots and the global survey report.'}[state.step];
  $('#new-file').hidden=state.step==='upload';
  if(!state.data)return;
  renderViewerHeading();
  $('#edit-action-label').textContent='Edit measurement';
  renderTable();renderDirty();renderCharts();renderSelected();
}
function acceptDataset(data, initial=false) {
  const selectedSample=state.data?.raw[state.selected]?.sample;
  state.data=data;
  phosphateDatasetChanged();
  clearTimeout(correctionPreviewTimer);
  state.actions=[];state.preview=null;state.previewLoading=false;state.editingActionIndex=null;state.previewSequence++;state.previewError='';
  state.dirty=false;
  state.sorted=data.processed.map((_,i)=>i).sort((a,b)=>data.processed[a].depth_m-data.processed[b].depth_m);
  state.selected=initial ? state.sorted[0] : Math.max(0,data.raw.findIndex(r=>r.sample===selectedSample));
  state.page=0;
  try {localStorage.setItem('drillx-dataset',data.id);} catch {}
  $('#hole-id').value=data.metadata.hole_id;
  $('#run-id').value=data.metadata.run_id;
  $('#correction-depth-value').value=data.options.depth_shift;
  $('#correction-window').value=data.options.smooth_m||.25;
  $('#correction-chi2').value=data.options.chi2_limit;
  $('#correction-speed').value=data.options.speed_limit;
  $('#add-correction').textContent='Add to preview';
  $('#cancel-correction-edit').hidden=true;
  const originalDepths=data.raw.map(row=>row.depth_m);
  $('#correction-top').value=Math.min(...originalDepths);
  $('#correction-bottom').value=Math.max(...originalDepths);
  $('#dataset-name').textContent=data.metadata.filename;
  $('#dataset-subtitle').textContent=`${data.metadata.hole_id} / ${data.metadata.run_id}`;
  $('#revision-label').textContent=`Revision ${data.history.length}`;
  $('#depth-slider').max=data.raw.length-1;
  renderStats(); renderSelected(true); renderCharts(); renderTable(); renderDirty(); renderMode();
  $$('.step[data-step]').forEach(el=>el.disabled=false);
  if(initial) switchStep('correct');
  if(state.tab==='predictions') openPhosphate();
}
function renderStats() {
  const data=state.data, depths=data.processed.map(r=>r.depth_m);
  const flagged=data.processed.filter(r=>r.qc_flags.length).length;
  const available=data.spectra.filter(Boolean);
  $('#stats').innerHTML=`<div class="metric-card"><span>Measurements</span><strong>${data.raw.length.toLocaleString()}</strong><small>Acquisition records</small></div><div class="metric-card"><span>Depth range</span><strong>${fmt(Math.min(...depths))}–${fmt(Math.max(...depths))}<em>m</em></strong><small>Current applied depths</small></div><div class="metric-card ${flagged?'needs-review':''}"><span>Quality flags</span><strong>${flagged}</strong><small>Measurements to review</small></div><div class="metric-card"><span>Raw spectra</span><strong>${available.length}<em>/ ${data.raw.length}</em></strong><small>${available.length?`${available[0].length} channels per spectrum`:'Attach a matching spectrum CSV'}</small></div>`;
}
function measurementStatistics(source) {
  const rows=state.data[source];
  return curves.map(curve=>{
    const values=rows.map(row=>row[curve.key]).filter(present);
    let min=null,max=null,average=null;
    if(values.length){
      min=Math.min(...values);max=Math.max(...values);
      // Scale before averaging to avoid overflow for large finite CSV values.
      const scale=Math.max(Math.abs(min),Math.abs(max));
      const normalizedMean=scale?values.reduce((sum,value)=>sum+value/scale,0)/values.length:0;
      average=Math.max(-1,Math.min(1,normalizedMean))*scale;
    }
    return {...curve,min,max,average,valid:values.length,missing:rows.length-values.length,total:rows.length};
  });
}
function showWorkspaceInfo() {
  const d=state.data;
  const entries=[['Workspace','Local'],['Current task','Spectral gamma'],['Acquisition',d?d.metadata.filename:'No file selected'],['Hole / run',d?`${d.metadata.hole_id} / ${d.metadata.run_id}`:'—'],['Format',d?d.metadata.format:'TFD, CSV, Excel or digitized plot'],['Measurements',d?d.raw.length.toLocaleString():'—'],['Applied revision',d?d.history.length:'—'],['Pending corrections',state.dirty?'Yes':'None']];
  $('#workspace-info-grid').innerHTML=entries.map(([label,value])=>`<dt>${esc(label)}</dt><dd>${esc(value)}</dd>`).join('');
  const notes=d?d.metadata.warnings:['Import TFD, CSV or Excel depth/K/U/Th measurements, or digitize a PNG/JPEG/WebP plot using calibrated axes.','Measurement files: up to 50 MB. Plot images: up to 10 MB each.','Lithology and P₂O₅ are model estimates, not laboratory measurements.'];
  $('#workspace-source-notes').innerHTML=notes.map(note=>`<li>${esc(note)}</li>`).join('');
  $('#workspace-info-dialog').showModal();
}
function renderSelected(seedBuilder=false) {
  const row=state.data.processed[state.selected];
  $('#selected-id').textContent=`#${row.sample}`;
  $('#selected-depth').textContent=fmt(row.depth_m);
  $('#depth-slider').value=state.sorted.indexOf(state.selected);
  $('#selected-curves').innerHTML=curves.map(c=>`<div class="selected-curve"><span><i class="curve-dot" style="background:${c.color}"></i>${esc(c.name)}</span><strong>${fmt(row[c.key])}<small>${c.unit}</small></strong></div>`).join('');
  renderSelectedPhosphate();
  $('#selected-qc').textContent=row.qc_flags.length?row.qc_flags.join(' · '):'No flags';
  $('#selected-qc').className='qc-status'+(row.qc_flags.length?' warning':'');
  $('#sample-detail').textContent=`Live time: ${fmt(row.live_s,3)} s · Counts: ${fmt(row.counts,0)} · Chi²: ${fmt(row.chi2)}${row.manual?' · Manually corrected':''}`;
  const raw=state.data.raw[state.selected];
  $('#selected-comparison').innerHTML=curves.map(c=>`<div><span>${c.short}</span><span>${fmt(raw[c.key])} → <strong>${fmt(row[c.key])}</strong> ${c.unit}</span></div>`).join('');
  if(state.preview&&state.step==='correct'){
    const draft=state.preview.processed[state.selected];
    $('#selected-comparison').innerHTML=curves.map(c=>`<div><span>${c.short}</span><span>${fmt(raw[c.key])} → ${fmt(row[c.key])} → <strong class="preview-value">${fmt(draft[c.key])}</strong></span></div>`).join('');
  }
  $('#comparison-panel h3').textContent=state.preview&&state.step==='correct'?'Original → applied → preview':'Original → applied result';
  updateCorrectionControls(seedBuilder&&state.editingActionIndex===null);
}
function renderSelectedPhosphate() {
  const widget=$('#selected-phosphate');
  const info=$('#selected-prediction-info');
  const row=state.data?.processed[state.selected];
  const view=currentPredictionView(),visible=Boolean(row&&state.tab==='predictions');
  widget.hidden=!visible||view!=='p2o5';
  info.hidden=!visible||view==='p2o5';
  if(!visible)return;
  const result=selectedPhosphate(row.sample);
  const value=result?.estimated_P2O5_pct;
  const reasons={estimated:'Model estimate from uranium',extrapolation:'Extrapolated estimate · outside the learned U range',quality_excluded:'Excluded by quality checks',outside_training_range:'Outside the learned uranium range',outside_physical_range:'Estimate outside the physical range (0–100%)',invalid_uranium:'Uranium reading missing or invalid'};
  if(view!=='p2o5'){
    info.dataset.view=view;
    $('#selected-prediction-title').textContent=view==='lithology'?'Predicted lithology':'Interval at selected depth';
    if(view==='lithology'){
      const rockReasons={missing_K_U_Th:'K/U/Th reading missing',outside_training_range:'Outside the learned K/U/Th range',ambiguous:'Ambiguous prediction',quality_excluded:'Excluded by quality checks',model_unavailable:'Lithology model unavailable'};
      $('#selected-prediction-value').textContent=result?.predicted_lithology||'Unclassified';
      $('#selected-prediction-status').textContent=result?.predicted_lithology?'Model estimate from K / U / Th':rockReasons[result?.lithology_status]||'No current prediction for this reading';
    }else{
      const threshold=predictionThreshold(),valid=$('#target-tracks-threshold').checkValidity();
      $('#selected-prediction-value').textContent=!valid?'Invalid threshold':!present(value)?'Not estimated':value>=threshold?'Threshold reached':'Below threshold';
      $('#selected-prediction-status').textContent=!valid?'Enter a P₂O₅ threshold between 0 and 100%.':present(value)?`P₂O₅ estimate ${fmt(value)}% · threshold ${fmt(threshold)}%`:reasons[result?.status]||'No current prediction for this reading';
    }
    return;
  }
  $('#selected-phosphate-value').textContent=present(value)?fmt(value):'—';
  $('#selected-phosphate-status').textContent=reasons[result?.status]||'No current prediction for this reading';
  widget.classList.toggle('extrapolated',result?.status==='extrapolation');
}
function select(index) {
  if(index<0 || index>=state.data.raw.length) return;
  state.selected=index;
  renderSelected(true); renderCharts();renderDirty();
  $$('#table-body tr').forEach(el=>el.classList.toggle('selected',Number(el.dataset.index)===index));
}
function nice(value) {
  if(value<=0)return 1;
  const p=10**Math.floor(Math.log10(value)),v=value/p;
  return (v<=1?1:v<=2?2:v<=2.5?2.5:v<=5?5:10)*p;
}
function depthBounds(source,includePreview=true) {
  const depths=(source?state.data[source]:[...state.data.raw,...state.data.processed,...(includePreview?activeCorrectionPreview()||[]:[])]).map(r=>r.depth_m);
  const min=Math.min(...depths),max=Math.max(...depths),step=nice((max-min || 1)/6);
  return {min:Math.floor(min/step)*step,max:Math.ceil((max===min?max+1:max)/step)*step,step};
}
const chartLayout={width:1000,height:710,left:62,top:68,bottom:675};
function svgTracks(forExport=false) {
  const {width:W,left:L,top:T,bottom:B}=chartLayout;
  const showStatistics=$('#show-track-statistics').checked;
  const H=chartLayout.height+(showStatistics?85:0);
  const tw=(W-L-18)/4;
  const bounds=depthBounds(undefined,!forExport),y=d=>T+(d-bounds.min)/(bounds.max-bounds.min)*(B-T);
  let depthDecimals=0;
  while(depthDecimals<8&&Math.abs(bounds.step*10**depthDecimals-Math.round(bounds.step*10**depthDecimals))>1e-8)depthDecimals++;
  const selected=state.data.processed[state.selected];
  const raw=state.data.raw.slice().sort((a,b)=>a.depth_m-b.depth_m);
  const processed=state.sorted.map(i=>state.data.processed[i]);
  const preview=forExport?[]:(activeCorrectionPreview()||[]).slice().sort((a,b)=>a.depth_m-b.depth_m);
  const summaries=showStatistics?measurementStatistics('processed'):[];
  const scope=forExport?'export':'log';
  let content=`<rect width="${W}" height="${H}" fill="white"/><text x="10" y="45" fill="#8c9a82" font-size="11">Depth</text><text x="10" y="60" fill="#a1ad98" font-size="10">m ↓</text>`;
  for(let d=bounds.min;d<=bounds.max+bounds.step/10;d+=bounds.step){
    content+=`<line x1="${L}" y1="${y(d)}" x2="${W-18}" y2="${y(d)}" stroke="#e9eee4"/><text x="${L-12}" y="${y(d)+4}" text-anchor="end" font-size="11" fill="#8b9980">${fmt(d,depthDecimals)}</text>`;
  }
  curves.forEach((curve,j)=>{
    const left=L+j*tw+10,right=L+(j+1)*tw-10;
    let values=[...raw,...processed,...preview].map(r=>r[curve.key]).filter(present);
    if($('#show-errors').checked && j>0){
      for(const r of raw) if(present(r[curve.key])&&present(r[curve.key+'_err']))values.push(r[curve.key]+r[curve.key+'_err'],r[curve.key]-r[curve.key+'_err']);
    }
    const low=Math.min(0,...values),high=nice(Math.max(1,...values)*1.06),min=low<0?-nice(-low):0;
    const x=v=>left+(v-min)/(high-min)*(right-left);
    const path=rows=>{let started=false;return rows.map(r=>{if(!present(r[curve.key])){started=false;return '';}const p=`${x(r[curve.key]).toFixed(2)} ${y(r.depth_m).toFixed(2)}`;const c=started?'L':'M';started=true;return c+p;}).join(' ');};
    const clip=`${scope}-clip-${j}`;
    content+=`<defs><clipPath id="${clip}"><rect x="${left}" y="${T}" width="${right-left}" height="${B-T}"/></clipPath></defs><rect x="${left}" y="6" width="${right-left}" height="50" rx="3" fill="${curve.color}0c"/><circle cx="${left+13}" cy="20" r="3" fill="${curve.color}"/><text x="${left+23}" y="24" font-size="12" font-weight="600" fill="${curve.color}">${curve.name}</text><text x="${left+13}" y="43" font-size="10" fill="#8d9c81">${min}</text><text x="${right-10}" y="43" text-anchor="end" font-size="10" fill="#8d9c81">${high} ${curve.unit}</text>`;
    for(let k=0;k<=4;k++)content+=`<line x1="${left+(right-left)*k/4}" y1="${T}" x2="${left+(right-left)*k/4}" y2="${B}" stroke="#f0f3eb"/>`;
    if(showStatistics){
      const summary=summaries[j];
      for(const [stat,label] of [['min','Min'],['max','Max'],['average','Average']]){
        const value=summary[stat];if(!present(value))continue;
        const dash=stat==='average'?'8 4':'2 5';
        content+=`<line data-stat-guide="${stat}" data-curve="${curve.key}" data-value="${value}" x1="${x(value)}" y1="${T}" x2="${x(value)}" y2="${B}" stroke="${curve.color}" stroke-width="${stat==='average'?1.6:1.1}" stroke-dasharray="${dash}" opacity="${stat==='average'?.8:.5}"><title>${label}: ${fmt(value)} ${curve.unit} · applied full-log readings</title></line>`;
      }
      content+=`<line x1="${left}" y1="${B+14}" x2="${right}" y2="${B+14}" stroke="#e7ede0"/>`;
      [['min','Min'],['max','Max'],['average','Average']].forEach(([stat,label],index)=>{
        const yy=B+31+index*17;
        content+=`<text x="${left+3}" y="${yy}" fill="#8e9f80" font-size="10">${label}</text><text data-stat-label="${stat}" data-curve="${curve.key}" x="${right-3}" y="${yy}" text-anchor="end" fill="${stat==='average'?curve.color:'#627c55'}" font-size="11" font-weight="${stat==='average'?'600':'400'}">${fmt(summary[stat])}</text>`;
      });
    }
    if($('#show-errors').checked && j>0){
      const groups=[];let group=[];
      for(const r of raw){if(present(r[curve.key])&&present(r[curve.key+'_err']))group.push(r);else{if(group.length)groups.push(group);group=[];}}if(group.length)groups.push(group);
      for(const g of groups){const pts=[...g.map(r=>`${x(r[curve.key]+r[curve.key+'_err'])},${y(r.depth_m)}`),...g.slice().reverse().map(r=>`${x(r[curve.key]-r[curve.key+'_err'])},${y(r.depth_m)}`)].join(' ');content+=`<polygon points="${pts}" fill="${curve.color}" opacity=".10" clip-path="url(#${clip})"/>`;}
    }
    content+=`<path d="${path(raw)}" fill="none" stroke="#a7b2a0" stroke-width="1.2" stroke-dasharray="3 3" clip-path="url(#${clip})"/>`;
    content+=`<path data-measurement-curve="${curve.key}" d="${path(processed)}" fill="none" stroke="${curve.color}" stroke-width="1.8" stroke-linejoin="round" clip-path="url(#${clip})"/>`;
    if(preview.length)content+=`<path data-preview-curve="${curve.key}" d="${path(preview)}" fill="none" stroke="#9169b0" stroke-width="2" stroke-dasharray="7 4" clip-path="url(#${clip})"/>`;
    if(!values.length)content+=`<text x="${(left+right)/2}" y="${(T+B)/2}" text-anchor="middle" font-size="12" fill="#a0ab96">No data</text>`;
    if(!forExport && present(selected[curve.key]))content+=`<circle cx="${x(selected[curve.key])}" cy="${y(selected.depth_m)}" r="4" fill="${curve.color}" stroke="white" stroke-width="1.5"/>`;
  });
  if(!forExport)content+=`<line x1="${L}" y1="${y(selected.depth_m)}" x2="${W-18}" y2="${y(selected.depth_m)}" stroke="#447859" stroke-dasharray="5 4" opacity=".6"/><rect x="3" y="${y(selected.depth_m)-10}" width="48" height="20" rx="3" fill="#2b6c55"/><text x="27" y="${y(selected.depth_m)+4}" text-anchor="middle" font-size="10" fill="white">${fmt(selected.depth_m)}</text>`;
  if(showStatistics)content+=`<text x="${L}" y="${H-11}" font-size="10" fill="#91a082">Full-log applied statistics · dotted: min/max · dashed: average</text>`;
  const label='GR, K, U and Th depth tracks with optional full-log statistics';
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" font-family="Arial, sans-serif" role="img" aria-label="${label}">${content}</svg>`;
}
function renderCharts() {
  $('#preview-legend').hidden=!activeCorrectionPreview();
  $('#track-chart').innerHTML=svgTracks();
  if(state.tab==='spectrum')renderSpectrum();
  if(state.tab==='predictions')renderPredictionSelection();
}
function nearestDepth(depth, source='processed') {
  let best=0,distance=Infinity;
  state.data[source].forEach((row,i)=>{const delta=Math.abs(row.depth_m-depth);if(delta<distance){distance=delta;best=i;}});
  return best;
}
function activeCorrectionPreview() {return state.step==='correct'&&state.tab==='tracks'&&state.preview?state.preview.processed:null;}
function selectChartDepth(event, container, source) {
  const svg=container.querySelector('svg');
  const box=svg.getBoundingClientRect(),height=svg.viewBox.baseVal.height;
  const {top,bottom}=chartLayout;
  const y=(event.clientY-box.top)/box.height*height;
  if(y<top||y>bottom)return;
  const bounds=depthBounds(source);
  const depth=bounds.min+(y-top)/(bottom-top)*(bounds.max-bounds.min);
  if(!source&&activeCorrectionPreview()){
    let nearest=0,distance=Infinity;
    state.preview.processed.forEach((row,index)=>{const delta=Math.abs(row.depth_m-depth);if(delta<distance){distance=delta;nearest=index;}});
    select(nearest);
  }else select(nearestDepth(depth,source||'processed'));
}
function heatColor(value) {
  const stops=[[22,44,57],[50,120,123],[128,178,154],[216,215,133],[244,223,176]];
  const t=Math.min(3.99999,Math.max(0,value)*4),i=Math.floor(t),f=t-i;
  return stops[i].map((c,k)=>Math.round(c+(stops[i+1][k]-c)*f));
}
function drawHeatmap(canvas,kind,selection=true) {
  const spectra=state.data[kind],available=spectra.filter(Boolean),ctx=canvas.getContext('2d');
  const W=canvas.width,H=canvas.height;
  ctx.fillStyle='#162c39';ctx.fillRect(0,0,W,H);
  if(!available.length){ctx.fillStyle='#c2d2c4';ctx.font='16px Arial';ctx.textAlign='center';ctx.fillText('Attach a matching spectrum CSV to view this panel.',W/2,H/2);return;}
  const bins=available[0].length,bounds=depthBounds();
  let max=1;for(const row of available)for(const value of row)max=Math.max(max,value);
  const logMax=Math.log1p(max),y=d=>(d-bounds.min)/(bounds.max-bounds.min)*H;
  state.sorted.forEach((index,p)=>{
    const row=spectra[index];if(!row)return;
    const d=state.data.processed[index].depth_m;
    const prev=p?state.data.processed[state.sorted[p-1]].depth_m:d-(state.sorted.length>1?state.data.processed[state.sorted[1]].depth_m-d:.05);
    const next=p<state.sorted.length-1?state.data.processed[state.sorted[p+1]].depth_m:d+(d-prev || .05);
    const top=y((prev+d)/2),bottom=y((d+next)/2);
    row.forEach((v,j)=>{const c=heatColor(Math.log1p(v)/logMax);ctx.fillStyle=`rgb(${c.join(',')})`;ctx.fillRect(j/bins*W,top,Math.ceil(W/bins),Math.max(1,bottom-top));});
  });
  if(selection){const selected=state.data.processed[state.selected];ctx.strokeStyle='#fff';ctx.lineWidth=1.5;ctx.setLineDash([6,4]);ctx.beginPath();ctx.moveTo(0,y(selected.depth_m));ctx.lineTo(W,y(selected.depth_m));ctx.stroke();ctx.setLineDash([]);}
}
function renderSpectrum() {
  const kind=$('#spectrum-kind').value,row=state.data[kind][state.selected],available=state.data[kind].filter(Boolean);
  $('#spectrum-caption').textContent=`${available.length} / ${state.data.raw.length} available spectra`;
  const meta=state.data.metadata;
  $('#energy-label').textContent=kind==='stabilized' && present(meta.energy_step_keV)?`Bin index → · file declares ${meta.energy_step_keV} keV/bin (unverified)`:'Channel / bin index →';
  drawHeatmap($('#heatmap'),kind);
  $('#single-spectrum-title').textContent=`Spectrum at ${fmt(state.data.processed[state.selected].depth_m)} m · sample #${state.data.raw[state.selected].sample}`;
  if(!row){$('#single-spectrum').innerHTML='<p class="chart-note">No spectrum was recorded for this measurement.</p>';return;}
  const max=nice(Math.max(1,...row)),W=900,H=180,L=48,R=880,T=14,B=146;
  let chart=`<rect width="900" height="180" fill="white"/>`;
  for(let i=0;i<=2;i++){const y=B-(B-T)*i/2;chart+=`<line x1="${L}" y1="${y}" x2="${R}" y2="${y}" stroke="#edf1e8"/><text x="${L-10}" y="${y+4}" text-anchor="end" fill="#94a088" font-size="10">${fmt(max*i/2,0)}</text>`;}
  const points=row.map((v,i)=>`${L+i/(row.length-1||1)*(R-L)},${B-v/max*(B-T)}`).join(' ');
  chart+=`<polygon points="${L},${B} ${points} ${R},${B}" fill="#e2efe1"/><polyline points="${points}" fill="none" stroke="#648e63" stroke-width="1.3"/><text x="${L}" y="170" font-size="10" fill="#93a087">0</text><text x="${R}" y="170" text-anchor="end" font-size="10" fill="#93a087">${row.length-1}</text><text x="${(L+R)/2}" y="170" text-anchor="middle" font-size="10" fill="#93a087">${kind==='spectra'?'Channel counts':'cps per bin'} · channel / bin index</text>`;
  $('#single-spectrum').innerHTML=`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" font-family="Arial, sans-serif" role="img" aria-label="Selected measurement spectrum">${chart}</svg>`;
}
function renderTable() {
  const rows=state.sorted.filter(i=>!$('#flagged-only').checked || state.data.processed[i].qc_flags.length);
  const pages=Math.max(1,Math.ceil(rows.length/25));state.page=Math.min(state.page,pages-1);
  $('#table-count').textContent=`${rows.length} measurements`;
  $('#table-body').innerHTML=rows.slice(state.page*25,(state.page+1)*25).map(i=>{
    const r=state.data.processed[i];
    return `<tr data-index="${i}" class="${i===state.selected?'selected':''}" tabindex="0" aria-label="Inspect sample ${r.sample}, depth ${fmt(r.depth_m)} metres"><td>#${r.sample}</td><td>${fmt(r.depth_m)}</td>${curves.map(c=>`<td>${fmt(r[c.key])}</td>`).join('')}<td><span class="badge ${r.qc_flags.length?'amber':r.manual?'green':'neutral'}" title="${esc(r.qc_flags.join('; '))}">${r.qc_flags.length?`${r.qc_flags.length} flag${r.qc_flags.length>1?'s':''}`:r.manual?'Edited':'Clear'}</span></td><td><button class="text-button row-edit">Edit</button></td></tr>`;
  }).join('') || '<tr><td colspan="8">No measurements match this filter.</td></tr>';
  $('#page-label').textContent=`Page ${state.page+1} of ${pages}`;
  $('#previous-page').disabled=state.page===0;$('#next-page').disabled=state.page>=pages-1;
}
const correctionNames={replace:'Enter a value',offset:'Add an offset',scale:'Multiply readings',smooth:'Smooth the log',despike:'Remove isolated spikes',depth:'Shift depths',qc:'Quality thresholds',remove_manual:'Remove value override'};
function builderRow() {
  const action=state.actions[state.editingActionIndex];
  return action?.scope==='sample'?state.data.raw.find(row=>row.sample===action.sample):state.data.raw[state.selected];
}
function neighborSuggestions() {
  const row=builderRow(),field=$('#correction-field').value;
  const neighbors=state.data.raw.filter(r=>r.sample!==row.sample&&present(r[field])&&r[field]>=0);
  const nearest=neighbors.slice().sort((a,b)=>Math.abs(a.depth_m-row.depth_m)-Math.abs(b.depth_m-row.depth_m)).slice(0,6).map(r=>r[field]).sort((a,b)=>a-b);
  const mid=Math.floor(nearest.length/2),median=nearest.length?(nearest.length%2?nearest[mid]:(nearest[mid-1]+nearest[mid])/2):null;
  const below=neighbors.filter(r=>r.depth_m<row.depth_m).sort((a,b)=>b.depth_m-a.depth_m)[0];
  const above=neighbors.filter(r=>r.depth_m>row.depth_m).sort((a,b)=>a.depth_m-b.depth_m)[0];
  const interpolation=below&&above?below[field]+(above[field]-below[field])*(row.depth_m-below.depth_m)/(above.depth_m-below.depth_m):null;
  return {median,interpolation};
}
function updateCorrectionControls(seedValue=false) {
  if(!state.data)return;
  const kind=$('#correction-kind').value,scope=$('#correction-scope').value,field=$('#correction-field').value;
  const numeric=['replace','offset','scale'].includes(kind),row=builderRow(),curve=curves.find(c=>c.key===field);
  const groups={'correction-values-controls':numeric,'correction-smooth-controls':kind==='smooth','correction-despike-controls':kind==='despike','correction-depth-controls':kind==='depth','correction-qc-controls':kind==='qc'};
  for(const [id,visible] of Object.entries(groups)){
    const group=document.getElementById(id);group.hidden=!visible;
    group.querySelectorAll('input,select,button').forEach(input=>input.disabled=!visible);
  }
  $('#correction-interval').hidden=!numeric||scope!=='interval';
  $$('#correction-interval input').forEach(input=>input.disabled=!numeric||scope!=='interval');
  $('#correction-target').textContent=scope==='sample'?`Sample #${row.sample} · original depth ${fmt(row.depth_m,3)} m`:scope==='all'?`${state.data.raw.length} readings in the full log`:'Uses original depths, including both interval limits.';
  $('#correction-value-label').textContent={replace:'New value',offset:'Offset (+ or −)',scale:'Multiplier'}[kind]||'Value';
  $('#correction-value-unit').textContent=kind==='scale'?'×':curve.unit;
  $('#correction-reason').required=numeric;
  $('#correction-reason-label').textContent=numeric?'Reason':'Note (optional)';
  $('#correction-description').textContent={replace:'Enter your own value, or choose a neighbor estimate for one reading. Entered values stay exact when filters run.',offset:'Add or subtract a value before filtering. Missing readings stay missing.',scale:'Multiply input values before filtering. Missing readings stay missing.',smooth:'Choose a preset or enter a window in metres. Applies to all curves across the full log; 0 turns smoothing off.',despike:'Replace isolated spikes using nearby readings across all curves. Entered replacement values stay exact.',depth:'Choose or enter the total shift from original depths. This replaces the previous shift.',qc:'Set the limits used to flag readings for review. Values remain included in the log.'}[kind];
  if(seedValue&&numeric){
    const edits=state.preview?.edits||state.data.edits,existing=edits.find(e=>e.sample===row.sample&&e.field===field);
    const current=(state.preview?.processed||state.data.processed).find(reading=>reading.sample===row.sample);
    $('#correction-value').value=kind==='offset'?0:kind==='scale'?1:existing?.value??current[field]??'';
  }
  const suggestions=neighborSuggestions(),showSuggestions=numeric&&kind==='replace'&&scope==='sample';
  $('#correction-suggestions').hidden=!showSuggestions;
  for(const [id,key,label] of [['use-neighbor-median','median','Nearby median'],['use-neighbor-interpolation','interpolation','Interpolate']]){
    const button=document.getElementById(id),value=suggestions[key];
    button.disabled=!showSuggestions||!present(value)||Math.abs(value)>1e9;
    button.textContent=label+(present(value)?` · ${fmt(value,3)}`:' · unavailable');
    button.dataset.value=present(value)?value:'';
  }
  const edits=state.preview?.edits||state.data.edits;
  $('#remove-manual-override').hidden=!numeric||scope!=='sample'||!edits.some(e=>e.sample===row.sample&&e.field===field);
  $('#correction-bottom').setCustomValidity(scope==='interval'&&Number($('#correction-top').value)>Number($('#correction-bottom').value)?'The end depth must be greater than or equal to the start depth.':'');
}
function seedCorrectionMethod() {
  const options=state.preview?.options||state.data.options,kind=$('#correction-kind').value;
  if(kind==='smooth'){$('#correction-window').value=options.smooth_m||.25;syncCorrectionPreset('correction-smoothing-preset','correction-window');}
  if(kind==='depth'){$('#correction-depth-value').value=options.depth_shift;syncCorrectionPreset('correction-depth-preset','correction-depth-value');}
  if(kind==='despike')$('#correction-despike').checked=options.despike;
  if(kind==='qc'){$('#correction-chi2').value=options.chi2_limit;$('#correction-speed').value=options.speed_limit;}
  updateCorrectionControls(true);
}
function syncCorrectionPreset(selectId,inputId) {
  const preset=document.getElementById(selectId),value=document.getElementById(inputId).value;
  preset.value=[...preset.options].some(option=>option.value!=='custom'&&Number(option.value)===Number(value))?String(Number(value)):'custom';
}
function actionFromBuilder() {
  const kind=$('#correction-kind').value,action={kind,reason:$('#correction-reason').value.trim()};
  if(['replace','offset','scale'].includes(kind)){
    Object.assign(action,{field:$('#correction-field').value,scope:$('#correction-scope').value,value:Number($('#correction-value').value)});
    if(action.scope==='sample')action.sample=builderRow().sample;
    if(action.scope==='interval')Object.assign(action,{top_m:Number($('#correction-top').value),bottom_m:Number($('#correction-bottom').value)});
  }
  if(kind==='smooth')action.window_m=Number($('#correction-window').value);
  if(kind==='despike')action.enabled=$('#correction-despike').checked;
  if(kind==='depth')action.value=Number($('#correction-depth-value').value);
  if(kind==='qc')Object.assign(action,{chi2_limit:Number($('#correction-chi2').value),speed_limit:Number($('#correction-speed').value)});
  return action;
}
function cancelCorrectionEdit() {
  state.editingActionIndex=null;$('#add-correction').textContent='Add to preview';$('#cancel-correction-edit').hidden=true;
  $('#correction-reason').value='';updateCorrectionControls(true);
}
function queueCorrection(action) {
  if(state.editingActionIndex!==null)state.actions[state.editingActionIndex]=action;
  else if(state.actions.length<100)state.actions.push(action);
  else {toast('Apply or clear the current draft before adding more corrections.',true);return;}
  cancelCorrectionEdit();scheduleCorrectionPreview();
}
function editQueuedCorrection(index) {
  const action=state.actions[index];
  if(action.kind==='remove_manual'){toast('Remove this item to keep the existing override.');return;}
  if(action.scope==='sample')select(state.data.raw.findIndex(row=>row.sample===action.sample));
  state.editingActionIndex=index;
  $('#correction-kind').value=action.kind;
  if(action.field)$('#correction-field').value=action.field;
  if(action.scope)$('#correction-scope').value=action.scope;
  if(action.scope==='interval'){$('#correction-top').value=action.top_m;$('#correction-bottom').value=action.bottom_m;}
  if(['replace','offset','scale'].includes(action.kind))$('#correction-value').value=action.value;
  if(action.kind==='smooth'){$('#correction-window').value=action.window_m;syncCorrectionPreset('correction-smoothing-preset','correction-window');}
  if(action.kind==='depth'){$('#correction-depth-value').value=action.value;syncCorrectionPreset('correction-depth-preset','correction-depth-value');}
  if(action.kind==='despike')$('#correction-despike').checked=action.enabled;
  if(action.kind==='qc'){$('#correction-chi2').value=action.chi2_limit;$('#correction-speed').value=action.speed_limit;}
  $('#correction-reason').value=action.reason||'';
  $('#add-correction').textContent='Update preview';$('#cancel-correction-edit').hidden=false;
  updateCorrectionControls();$('#correction-kind').focus();
}
function renderCorrectionQueue() {
  $('#correction-count').textContent=state.actions.length;
  $('#clear-correction-draft').hidden=!state.actions.length;
  $('#correction-queue').innerHTML=state.actions.map((action,index)=>{
    const summary=state.preview?.summaries[index];
    const scope=action.scope==='sample'?`sample #${action.sample}`:action.scope==='interval'?`${fmt(action.top_m)}–${fmt(action.bottom_m)} m`:'full log';
    const detail=summary?.detail||`${action.field?`${action.field} · `:''}${scope}`;
    return `<div class="queued-correction"><div><strong>${index+1}. ${esc(correctionNames[action.kind])}</strong><span>${esc(detail)}</span>${summary?.affected!==undefined?`<small>${summary.affected} reading${summary.affected===1?'':'s'}${summary.skipped?` · ${summary.skipped} missing skipped`:''}</small>`:''}${action.reason?`<small>${esc(action.reason)}</small>`:''}</div><div class="queue-actions">${action.kind!=='remove_manual'?`<button type="button" data-edit-action="${index}" aria-label="Edit correction ${index+1}">Edit</button>`:''}<button type="button" data-remove-action="${index}" aria-label="Remove correction ${index+1}">Remove</button></div></div>`;
  }).join('')||'<p class="empty-draft">Your pending corrections will appear here.</p>';
}
function markDirty() {renderDirty();}
function renderDirty() {
  if(!state.data)return;
  state.dirty=state.actions.length>0||$('#hole-id').value!==state.data.metadata.hole_id||$('#run-id').value!==state.data.metadata.run_id;
  $('#save-status').textContent=state.dirty?'Pending corrections':`Revision ${state.data.history.length} · saved`;
  $('#save-status').className='badge '+(state.dirty?'amber':'green');
  $('#apply-button').disabled=!state.dirty||state.previewLoading||(state.actions.length>0&&!state.preview);
  const options=state.data.options;
  $('#applied-settings').innerHTML=`<dl><dt>Depth shift</dt><dd>${fmt(options.depth_shift,3)} m</dd><dt>Smoothing</dt><dd>${options.smooth_m?`${fmt(options.smooth_m)} m`:'Off'}</dd><dt>Spike removal</dt><dd>${options.despike?'On':'Off'}</dd><dt>Quality limits</dt><dd>Chi² ${fmt(options.chi2_limit)} · speed ${fmt(options.speed_limit)}</dd></dl>`;
  const edits=state.data.edits.filter(edit=>edit.sample===state.data.raw[state.selected].sample);
  $('#edit-summary').hidden=!edits.length;
  $('#edit-summary').textContent=`${edits.length} saved overrides on this sample`;
  $('#manual-edit-list').innerHTML=edits.map(edit=>`<button type="button" class="manual-edit" data-sample="${edit.sample}" data-field="${esc(edit.field)}"><strong>${esc(edit.field)} → ${fmt(edit.value,3)}</strong><span>${esc(edit.reason)}</span></button>`).join('');
  renderCorrectionQueue();
  const preview=state.preview;
  $('#correction-preview-status').classList.toggle('preview-error',Boolean(state.previewError));
  $('#correction-preview-status').textContent=state.previewLoading?'Calculating preview…':state.previewError|| (preview?`${preview.changed_samples} readings · ${preview.changed_cells} values changed · ${preview.flagged_samples} flagged after correction. Preview only; apply to save.`:'Add a correction to preview its effect.');
  $('#correction-changes').hidden=!preview?.changes.length;
  if(preview){
    $('#correction-changes-label').textContent=`View changed values${preview.changed_cells>100?' (first 100)':''}`;
    $('#correction-changes-body').innerHTML=preview.changes.map(change=>`<tr><td>#${change.sample} · ${esc(change.field)}<small>${fmt(change.depth_m,3)} m</small></td><td>${fmt(change.before,4)}</td><td>${fmt(change.after,4)}</td></tr>`).join('');
  }
}
function scheduleCorrectionPreview() {
  clearTimeout(correctionPreviewTimer);state.previewSequence++;state.preview=null;state.previewError='';state.previewLoading=state.actions.length>0;
  renderDirty();renderCharts();renderSelected();
  if(state.actions.length)correctionPreviewTimer=setTimeout(()=>refreshCorrectionPreview(),180);
}
async function refreshCorrectionPreview() {
  clearTimeout(correctionPreviewTimer);
  if(!state.actions.length)return true;
  const sequence=++state.previewSequence,id=state.data.id;
  state.previewLoading=true;state.previewError='';renderDirty();
  try{
    const preview=await api(`/api/datasets/${id}/preview`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({actions:state.actions,expected_revision:state.data.history.length})});
    if(sequence!==state.previewSequence||state.data.id!==id)return false;
    state.preview=preview;state.previewLoading=false;renderDirty();renderCharts();renderSelected();return true;
  }catch(error){
    if(sequence!==state.previewSequence||state.data.id!==id)return false;
    state.preview=null;state.previewLoading=false;state.previewError=error.message;renderDirty();renderCharts();return false;
  }
}
async function applyCorrections(reset=false) {
  if(!reset&&!$('#processing-form').checkValidity()){
    switchStep('correct');$('.applied-settings').open=true;$('#processing-form').reportValidity();return false;
  }
  if(!reset&&state.actions.length&&!state.preview&&!await refreshCorrectionPreview())return false;
  const body={expected_revision:state.data.history.length,metadata:{hole_id:$('#hole-id').value,run_id:$('#run-id').value}};
  if(reset)body.reset=true;else body.actions=state.actions;
  const result=await busy(reset?'Restoring original readings…':'Applying corrections…',()=>api(`/api/datasets/${state.data.id}/process`,{
    method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)
  }));
  if(!result)return false;
  acceptDataset(result);toast(reset?'Original readings restored.':'Corrections applied.');return true;
}
function openEdit(field) {
  if(state.step!=='correct')switchStep('correct');
  cancelCorrectionEdit();$('#correction-kind').value='replace';$('#correction-scope').value='sample';
  if(typeof field==='string')$('#correction-field').value=field;
  updateCorrectionControls(true);$('#correction-value').focus();
  $('#correction-builder').scrollIntoView({behavior:'smooth',block:'nearest'});
}
function switchTab(tab) {
  state.tab=tab;
  $$('[data-tab]').forEach(el=>{el.classList.toggle('selected',el.dataset.tab===tab);el.setAttribute('aria-selected',String(el.dataset.tab===tab));});
  ['tracks','spectrum','table','predictions'].forEach(t=>$(`#${t}-panel`).hidden=t!==tab);
  $('#show-errors').closest('label').hidden=tab!=='tracks';
  renderViewerHeading();
  if(tab==='spectrum')renderSpectrum();
  if(tab==='table')renderTable();
  if(tab==='predictions')openPhosphate();
  renderSelectedPhosphate();
  if(state.data)renderCharts();
}
function renderViewerHeading() {
  $('#viewer-title').textContent=state.tab==='tracks'?(state.step==='correct'?'Original & applied log':'Log tracks'):state.tab==='spectrum'?'Spectra':state.tab==='predictions'?'Prédictions':'Measurements';
  $('.viewer-legend').hidden=state.tab!=='tracks';
}
async function uploadFiles(files,attachmentsOnly=false) {
  if(!files.length)return;
  if(files.some(file=>file.size>50*1024*1024)){toast('Choose files smaller than 50 MB.',true);return;}
  await busy('Reading your files and extracting measurements…',async()=>{
    const images=files.filter(isPlotImage);
    if(images.length)queuePlotImages(images);
    files=files.filter(file=>!isPlotImage(file));
    if(!files.length){toast('Plot image ready: choose Digitize K / U / Th to extract measurements.');return;}
    let measurement=null;const spectra=[];
    // Inspect CSV headers so several supplied files can be selected together.
    for(const file of files){
      const header=await file.slice(0,16384).text();
      const isSpectrum=/\.csv$/i.test(file.name)&&/^(?:[^\r\n]*[,;\t])(?:ch_0|bin_0)(?:[,;\t])/.test(header);
      if(isSpectrum || attachmentsOnly)spectra.push(file);
      else {if(measurement)throw new Error('Choose one measurement file per acquisition. Spectrum CSVs can be included.');measurement=file;}
    }
    if(!measurement && (!state.data || !attachmentsOnly))throw new Error('Upload a measurement CSV or TFD first. Then attach matching spectrum CSVs.');
    let dataset=measurement?await api(`/api/upload?filename=${encodeURIComponent(measurement.name)}`,{method:'POST',body:measurement}):state.data;
    if(measurement)acceptDataset(dataset,true);
    if(measurement)await attachPendingPlots(dataset);
    for(const file of spectra){
      dataset=await api(`/api/datasets/${dataset.id}/spectra?filename=${encodeURIComponent(file.name)}`,{method:'POST',body:file});
      acceptDataset(dataset,false);
    }
    if(attachmentsOnly)switchTab('spectrum');else switchStep('correct');
    toast(measurement?'File ready.':'Spectra attached.');
  });
  $('#file-input').value='';$('#spectrum-input').value='';
}
async function download(kind,query='') {
  await busy('Preparing your download…',async()=>{
    const response=await fetch(`/api/datasets/${state.data.id}/export/${kind}${query}`);
    if(!response.ok){const error=await response.json();throw new Error(error.error || 'Download failed.');}
    const blob=await response.blob();
    const filename=response.headers.get('Content-Disposition')?.match(/filename="([^"]+)"/)?.[1] || `drillx.${kind}`;
    saveBlob(blob,filename);toast('Your download is ready.');
  });
}
function saveBlob(blob,filename) {
  const url=URL.createObjectURL(blob),link=document.createElement('a');
  link.href=url;link.download=filename;document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),10000);
}
function summaryPairs() {
  const d=state.data;
  return [['Hole / run',`${d.metadata.hole_id} / ${d.metadata.run_id}`],['Measurements',d.raw.length],['Depth shift',`${fmt(d.options.depth_shift)} m`],
    ['Smoothing',d.options.smooth_m?`${fmt(d.options.smooth_m)} m`:'None'],['Despike',d.options.despike?'Hampel · 7 samples':'Off'],
    ['Manual corrections',d.edits.length],['Saved revision',d.history.length],['Flagged samples',d.processed.filter(r=>r.qc_flags.length).length]];
}
function renderResult() {
  renderReportBuilder();
  $('#result-subtitle').textContent=`${state.data.metadata.hole_id} / ${state.data.metadata.run_id} · ${state.data.processed.length} measurements · revision ${state.data.history.length}`;
  $('#result-summary').innerHTML=summaryPairs().map(([k,v])=>`<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join('');
  $('[data-export="spectra"]').disabled=!state.data.spectra.some(Boolean);
  const app=state.data.predictions?.application;
  const current=predictionsCurrent()??Boolean(app&&app.processing_revision===state.data.history.length);
  $('[data-export="predictions"]').disabled=!current;
  $('[data-export="svg"]').disabled=!current||!predictionsReady();
  $('#prediction-export-note').hidden=current&&predictionsReady();
  $('#prediction-export-note').textContent=!app?'Predictions are unavailable: no trained model was applied to this log.':!current?'Corrections changed the log: open the Prédictions tab to recalculate the predictions before downloading them.':'Open the Prédictions tab once to prepare the prediction plot.';
}
function predictionSvgExport() {
  const svg=targetTracksSVG();if(!svg)return toast('Open the Prédictions tab to prepare the prediction plot.',true);
  saveBlob(new Blob([svg],{type:'image/svg+xml;charset=utf-8'}),`${state.data.metadata.hole_id.replace(/[^a-z0-9_-]/gi,'_')}_predictions_${currentPredictionView()}.svg`);
}
function exportHeatmap() {
  const canvas=document.createElement('canvas');canvas.width=1400;canvas.height=420;
  const kind=state.data.spectra.some(Boolean)?'spectra':'stabilized';drawHeatmap(canvas,kind,false);
  return {canvas,kind};
}
async function pngExport() {
  await busy('Rendering your log and spectrum…',async()=>{
    const svg=svgTracks(true),url=URL.createObjectURL(new Blob([svg],{type:'image/svg+xml'}));
    try{
      const image=new Image();await new Promise((resolve,reject)=>{image.onload=resolve;image.onerror=()=>reject(new Error('The chart image could not be rendered.'));image.src=url;});
      const canvas=document.createElement('canvas');canvas.width=1800;canvas.height=2160;
      const ctx=canvas.getContext('2d');ctx.fillStyle='white';ctx.fillRect(0,0,1800,2160);
      ctx.fillStyle='#203b3c';ctx.font='38px Arial';ctx.fillText(`DrillX · ${state.data.metadata.hole_id} / ${state.data.metadata.run_id}`,70,70);
      ctx.fillStyle='#7c8f74';ctx.font='20px Arial';ctx.fillText(`${state.data.raw.length} measurements · Revision ${state.data.history.length} · Depth in metres`,70,111);
      ctx.drawImage(image,30,145,1740,1373);
      const heat=exportHeatmap();ctx.fillStyle='#203b3c';ctx.font='26px Arial';ctx.fillText(heat.kind==='spectra'?'Original spectrum · raw channels':'Original stabilized spectrum · bins',70,1590);
      ctx.drawImage(heat.canvas,120,1630,1600,330);
      ctx.fillStyle='#7c8f74';ctx.font='18px Arial';ctx.fillText('Depth increases downward · channel / bin index → · log intensity',120,2000);
      ctx.fillText('GR and TFD interpretation require validation against acquisition software.',70,2055);
      ctx.fillText('Spectra unchanged.',70,2090);
      const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));
      if(!blob)throw new Error('Image generation failed.');
      saveBlob(blob,`${state.data.metadata.hole_id.replace(/[^a-z0-9_-]/gi,'_')}_log.png`);
    }finally{URL.revokeObjectURL(url);}
  });
}
renderIcons();
initializePhosphate({getDataset:()=>state.data,getSelectedSample:()=>state.data?.processed[state.selected]?.sample,onDepthSelected:depth=>select(nearestDepth(depth)),onReadingStep:direction=>{const position=state.sorted.indexOf(state.selected);select(state.sorted[Math.max(0,Math.min(state.sorted.length-1,position+direction))]);},api,busy,toast,esc,fmt,onPredictionChange:renderSelectedPhosphate,openAcquisition:()=>$('#file-input').click()});
initializeIntake({getDataset:()=>state.data,api,busy,toast,esc,acceptDataset});
initializeReportBuilder({getDataset:()=>state.data,api,busy,toast,esc,saveBlob,refreshPredictions:()=>openPhosphate()});
$$('[data-module-toggle]').forEach(button=>button.addEventListener('click',()=>expandModule(button.dataset.moduleToggle,button.getAttribute('aria-expanded')!=='true')));
$('#workspace-info-button').addEventListener('click',showWorkspaceInfo);
$$('[data-step]').forEach(el=>el.addEventListener('click',async()=>{
  if(el.dataset.step==='export' && state.dirty && !await applyCorrections())return;
  switchStep(el.dataset.step);
}));
$$('[data-tab]').forEach(el=>el.addEventListener('click',()=>switchTab(el.dataset.tab)));
$('#menu-toggle').addEventListener('click',()=>setSidebar(true));
function closeSidebar(){setSidebar(false);$('#menu-toggle').focus();}
$('#sidebar-close').addEventListener('click',closeSidebar);
$('#sidebar-backdrop').addEventListener('click',closeSidebar);
window.matchMedia('(max-width: 760px)').addEventListener('change',()=>setSidebar(false));
document.addEventListener('keydown',event=>{
  if(!document.body.classList.contains('sidebar-open'))return;
  if(event.key==='Escape'){event.preventDefault();closeSidebar();return;}
  if(event.key==='Tab'){
    const controls=$$('#workflow-sidebar a, #workflow-sidebar button:not(:disabled)').filter(el=>el.getClientRects().length);
    const first=controls[0],last=controls.at(-1);
    if(event.shiftKey&&document.activeElement===first){event.preventDefault();last.focus();}
    else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first.focus();}
  }
});
$('#new-file').addEventListener('click',()=>switchStep('upload'));
$('#browse-button').addEventListener('click',()=>$('#file-input').click());
$('#file-input').addEventListener('change',e=>uploadFiles([...e.target.files]));
$('#attach-button').addEventListener('click',()=>{
  if(state.dirty){toast('Apply pending corrections before attaching spectra.',true);return;}
  $('#spectrum-input').click();
});
$('#spectrum-input').addEventListener('change',e=>uploadFiles([...e.target.files],true));
$('#load-sample').addEventListener('click',()=>busy('Extracting the S5 acquisition and spectra…',async()=>{
  acceptDataset(await api('/api/sample',{method:'POST'}),true);toast('Sample loaded.');
}));
for(const event of ['dragenter','dragover'])$('#dropzone').addEventListener(event,e=>{e.preventDefault();$('#dropzone').classList.add('dragging');});
for(const event of ['dragleave','drop'])$('#dropzone').addEventListener(event,e=>{e.preventDefault();$('#dropzone').classList.remove('dragging');});
$('#dropzone').addEventListener('drop',e=>uploadFiles([...e.dataTransfer.files]));
$$('.close-dialog').forEach(el=>el.addEventListener('click',()=>el.closest('dialog').close()));
$('#depth-slider').addEventListener('input',e=>select(state.sorted[Number(e.target.value)]));
$('#track-chart').addEventListener('click',event=>selectChartDepth(event,$('#track-chart')));
$('#heatmap').addEventListener('click',e=>{const box=e.target.getBoundingClientRect(),bounds=depthBounds();select(nearestDepth(bounds.min+(e.clientY-box.top)/box.height*(bounds.max-bounds.min)));});
$('#spectrum-kind').addEventListener('change',renderSpectrum);
$('#show-errors').addEventListener('change',renderCharts);
$('#show-track-statistics').addEventListener('change',renderCharts);
$('#flagged-only').addEventListener('change',()=>{state.page=0;renderTable();});
$('#previous-page').addEventListener('click',()=>{state.page--;renderTable();});
$('#next-page').addEventListener('click',()=>{state.page++;renderTable();});
function tableSelect(e){const row=e.target.closest('tr[data-index]');if(row){select(Number(row.dataset.index));if(e.target.closest('.row-edit'))openEdit();}}
$('#table-body').addEventListener('click',tableSelect);
$('#table-body').addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();tableSelect(e);}});
$('#processing-form').addEventListener('input',markDirty);
$('#processing-form').addEventListener('change',markDirty);
$('#processing-form').addEventListener('submit',async e=>{e.preventDefault();await applyCorrections();});
$('#reset-button').addEventListener('click',()=>applyCorrections(true));
$('#edit-sample').addEventListener('click',()=>openEdit());
$('#correction-builder').addEventListener('submit',event=>{
  event.preventDefault();updateCorrectionControls();
  if(!event.currentTarget.reportValidity())return;
  queueCorrection(actionFromBuilder());
});
$('#correction-kind').addEventListener('change',seedCorrectionMethod);
$('#correction-field').addEventListener('change',()=>updateCorrectionControls(true));
$('#correction-scope').addEventListener('change',()=>updateCorrectionControls());
for(const id of ['correction-top','correction-bottom'])document.getElementById(id).addEventListener('input',()=>updateCorrectionControls());
for(const [presetId,inputId] of [['correction-smoothing-preset','correction-window'],['correction-depth-preset','correction-depth-value']]){
  document.getElementById(presetId).addEventListener('change',event=>{if(event.target.value!=='custom')document.getElementById(inputId).value=event.target.value;else document.getElementById(inputId).focus();});
  document.getElementById(inputId).addEventListener('input',()=>syncCorrectionPreset(presetId,inputId));
}
for(const id of ['use-neighbor-median','use-neighbor-interpolation'])document.getElementById(id).addEventListener('click',event=>{
  $('#correction-value').value=event.currentTarget.dataset.value;
  if(!$('#correction-reason').value.trim())$('#correction-reason').value=id==='use-neighbor-median'?'Estimate from the six nearest valid original readings.':'Interpolated between the nearest original readings above and below.';
  $('#correction-value').focus();
});
$('#cancel-correction-edit').addEventListener('click',cancelCorrectionEdit);
$('#clear-correction-draft').addEventListener('click',()=>{state.actions=[];cancelCorrectionEdit();scheduleCorrectionPreview();});
$('#correction-queue').addEventListener('click',event=>{
  const edit=event.target.closest('[data-edit-action]'),remove=event.target.closest('[data-remove-action]');
  if(edit)editQueuedCorrection(Number(edit.dataset.editAction));
  if(remove){state.actions.splice(Number(remove.dataset.removeAction),1);cancelCorrectionEdit();scheduleCorrectionPreview();}
});
$('#remove-manual-override').addEventListener('click',()=>{
  const action={kind:'remove_manual',scope:'sample',sample:builderRow().sample,field:$('#correction-field').value,reason:'Removed value override'};
  cancelCorrectionEdit();queueCorrection(action);
});
$('#manual-edit-list').addEventListener('click',e=>{const item=e.target.closest('[data-sample]');if(!item)return;select(state.data.raw.findIndex(r=>r.sample===Number(item.dataset.sample)));openEdit(item.dataset.field);});
$('#download-bundle').addEventListener('click',()=>download('zip'));
$$('[data-export]').forEach(el=>el.addEventListener('click',()=>{
  const kind=el.dataset.export;
  if(kind==='png')return pngExport();
  if(kind==='svg')return predictionSvgExport();
  if(kind==='predictions')return download('predictions',predictionsReady()?'?'+new URLSearchParams({threshold:String(predictionThreshold())}):'');
  if(kind==='pdf')return previewReport(true);
  download(kind);
}));
$('#xyz-form').addEventListener('submit',e=>{e.preventDefault();const q=new URLSearchParams({x:$('#collar-x').value,y:$('#collar-y').value,z:$('#collar-z').value});download('xyz','?'+q);});
window.addEventListener('beforeunload',e=>{if(state.dirty){e.preventDefault();e.returnValue='';}});
async function restore() {
  let id;try{id=localStorage.getItem('drillx-dataset');}catch{}
  if(!id)return;
  const data=await busy('Opening your saved workspace…',()=>api(`/api/datasets/${id}`));
  if(data){acceptDataset(data,true);toast('Workspace restored.');}
  else{try{localStorage.removeItem('drillx-dataset');}catch{}}
}
switchStep('upload',false);
restore();
