const $=selector=>document.querySelector(selector);
let context;
const state={id:null,data:null,boundaries:[],dirty:false,settingsDirty:false,reviewDirty:false,request:0,reload:true,drag:null};
const fields=[{key:'K_pct',label:'Potassium K',unit:'%',color:'#578bad'},{key:'U_ppm',label:'Uranium U',unit:'ppm',color:'#5a9269'},{key:'Th_ppm',label:'Thorium Th',unit:'ppm',color:'#c37c64'}];
const colors=['#eee0c5','#dce8cc','#cedfe0','#ecd0c0','#dfd5e9','#d6e2bd','#d3e4ef','#f1dfb6'];
const layout={width:1100,height:740,left:66,top:105,bottom:680,right:1010};
const statuses={not_generated:'À générer',proposed:'Proposition automatique',adjusted:'Ajustée',reviewed:'Revue par le géologue'};
const endpoint=()=>`/api/datasets/${context.getDataset().id}/units`;
const stale=()=>Boolean(state.data?.stale||state.data?.generated_at&&state.data.source_revision!==context.getDataset().history.length);
const wrongLogVersion=()=>state.data&&state.data.processing_revision!==context.getDataset().history.length;
const editable=()=>Boolean(state.data?.generated_at&&!stale()&&!wrongLogVersion());
const activeStatus=()=>state.dirty?'Ajustements non enregistrés':state.settingsDirty?'Paramètres non appliqués':stale()?'À recalculer':statuses[state.data?.status]||'À générer';
function extent(){const depths=context.getDataset().processed.map(row=>row.depth_m);let min=Math.min(...depths),max=Math.max(...depths);if(min===max)max=min+1;return {min,max};}
const short=value=>Math.abs(value)>=100000?Number(value).toExponential(1):context.fmt(value,Math.abs(value)>10?0:2);
function chart(){
 const {width:W,height:H,left:L,top:T,bottom:B,right:R}=layout,{min,max}=extent();
 const y=depth=>T+(depth-min)/(max-min)*(B-T),tw=(R-L)/4;
 const rows=context.getDataset().processed.slice().sort((a,b)=>a.depth_m-b.depth_m);
 const usable=editable(),units=usable?draftUnits():[];
 const esc=context.esc;
 let svg=`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="Profils K U Th et limites géologiques proposées" style="font-family:Inter,Arial,sans-serif"><rect width="${W}" height="${H}" fill="#fff"/><text x="${L}" y="24" font-size="14" fill="#355b48">${esc(context.getDataset().metadata.filename)} · ${esc(activeStatus())}</text><text x="${L}" y="45" font-size="10" fill="#88967e">Profondeurs appliquées · limites radiométriques à vérifier · aucun nom de roche déduit</text>`;
 const decimals=max-min<1?3:max-min<10?2:1;
 for(let i=0;i<=8;i++){
  const d=min+(max-min)*i/8;svg+=`<line x1="${L}" y1="${y(d)}" x2="${R}" y2="${y(d)}" stroke="#e8ede4"/><text x="${L-10}" y="${y(d)+4}" text-anchor="end" font-size="11" fill="#839276">${context.fmt(d,decimals)}</text>`;
 }
 svg+=`<text transform="translate(14 ${(T+B)/2}) rotate(-90)" text-anchor="middle" font-size="11" fill="#79906b">Profondeur (m) ↓</text>`;
 fields.forEach((field,index)=>{
  const left=L+index*tw+8,right=L+(index+1)*tw-13;
  const values=rows.map(row=>row[field.key]).filter(value=>typeof value==='number'&&Number.isFinite(value)&&value>=0);
  const high=Math.max(0,...values)||1,x=value=>left+(value/high)*(right-left);
  svg+=`<rect x="${left}" y="57" width="${right-left}" height="40" rx="3" fill="${field.color}13"/><text x="${left+10}" y="74" font-size="13" fill="${field.color}" font-weight="600">${field.label} (${field.unit})</text>`;
  for(let j=0;j<=2;j++)svg+=`<line x1="${left+(right-left)*j/2}" y1="${T}" x2="${left+(right-left)*j/2}" y2="${B}" stroke="#eef1ea"/><text x="${left+(right-left)*j/2}" y="92" font-size="10" text-anchor="${j===0?'start':j===2?'end':'middle'}" fill="#89977e">${short(high*j/2)}</text>`;
  let started=false,previous=null;
  const step=state.data?.summary.nominal_step_m;
  const path=rows.map(row=>{
   const value=row[field.key];
   if(value===null||!Number.isFinite(value)||value<0){started=false;return '';}
   if(previous!==null&&step&&row.depth_m-previous>step*1.5+1e-9)started=false;
   const result=`${started?'L':'M'}${x(value).toFixed(2)},${y(row.depth_m).toFixed(2)}`;started=true;previous=row.depth_m;return result;
  }).join(' ');
  svg+=`<path data-units-curve="${field.key}" d="${path}" fill="none" stroke="${field.color}" stroke-width="1.7" stroke-linejoin="round"/>`;
 });
 const ul=L+3*tw+8,ur=R-13;
 svg+=`<rect x="${ul}" y="57" width="${ur-ul}" height="40" rx="3" fill="#eff3e8"/><text x="${ul+10}" y="80" font-size="13" fill="#5c7650" font-weight="600">Unités proposées</text><rect x="${ul}" y="${T}" width="${ur-ul}" height="${B-T}" fill="#f3f4f0"/>`;
 for(const unit of units){
  const height=y(unit.bottom_m)-y(unit.top_m);
  svg+=`<rect data-proposed-unit="${unit.number}" x="${ul}" y="${y(unit.top_m)}" width="${ur-ul}" height="${height}" fill="${colors[(unit.number-1)%colors.length]}"/>`;
  if(height>16)svg+=`<text x="${(ul+ur)/2}" y="${y((unit.top_m+unit.bottom_m)/2)+4}" text-anchor="middle" font-size="${height>35?13:10}" fill="#46604b">Unité ${unit.number}</text>`;
 }
 if(!usable)svg+=`<text x="${(ul+ur)/2}" y="${(T+B)/2}" text-anchor="middle" font-size="11" fill="#929d88">${stale()?'À recalculer':'Générer une proposition'}</text>`;
 if(usable)for(const boundary of state.boundaries){
  const yy=y(boundary.depth_m),id=esc(boundary.id);
  svg+=`<g data-unit-boundary="${id}"><line x1="${L}" y1="${yy}" x2="${R}" y2="${yy}" stroke="#53745c" stroke-width="1.3" stroke-dasharray="6 4"/><line x1="${L}" y1="${yy}" x2="${R+8}" y2="${yy}" stroke="transparent" stroke-width="14"/><circle cx="${R}" cy="${yy}" r="6" fill="#fff" stroke="#53745c" stroke-width="2"/><text x="${R+14}" y="${yy+4}" font-size="11" fill="#53745c">${context.fmt(boundary.depth_m,3)} m</text></g>`;
 }
 svg+=`<text x="${L}" y="720" font-size="10" fill="#89967d">${state.data?.generated_at?`${units.length} zones · ${state.boundaries.length} limites · révision gamma ${state.data.source_revision}`:'Les courbes sont affichées avant toute interprétation.'}</text></svg>`;
 return svg;
}
function draftUnits(){
 if(!state.data?.generated_at)return [];
 const result=[],rows=context.getDataset().processed;
 for(const [block,coverage] of state.data.coverage.entries()){
  const cuts=[coverage.top_m,...state.boundaries.filter(b=>b.block===block).map(b=>b.depth_m).sort((a,b)=>a-b),coverage.bottom_m];
  for(let i=0;i<cuts.length-1;i++){
   const top=cuts[i],bottom=cuts[i+1];
   const samples=rows.filter(row=>row.depth_m>=top&&(row.depth_m<bottom||i===cuts.length-2&&row.depth_m<=bottom)&&fields.every(f=>Number.isFinite(row[f.key])&&row[f.key]>=0)&&(!state.data.settings.exclude_flagged||!row.qc_flags.length));
   const means={};for(const field of fields){const scale=Math.max(0,...samples.map(row=>row[field.key]));means[field.key]=samples.length?(scale?samples.reduce((total,row)=>total+row[field.key]/scale,0)/samples.length*scale:0):null;}
   result.push({number:result.length+1,top_m:top,bottom_m:bottom,thickness_m:bottom-top,reading_count:samples.length,means});
  }
 }
 return result;
}
function renderSummary(){
 const units=editable()?draftUnits():[];
 $('#units-summary-body').innerHTML=units.map(unit=>`<tr><td><i class="units-color" style="background:${colors[(unit.number-1)%colors.length]}"></i>Unité ${unit.number}</td><td>${context.fmt(unit.top_m,3)}</td><td>${context.fmt(unit.bottom_m,3)}</td><td>${context.fmt(unit.thickness_m,3)}</td>${fields.map(f=>`<td>${context.fmt(unit.means[f.key],3)}</td>`).join('')}<td>${unit.reading_count}</td></tr>`).join('')||'<tr><td colspan="8" class="lab-empty">Générez une proposition à partir du levé actuel.</td></tr>';
}
function renderButtons(){
 $('#units-status').textContent=activeStatus();$('#units-status').className='badge '+(state.data?.status==='reviewed'&&!stale()&&!state.dirty&&!state.settingsDirty?'green':'neutral');
 $('#units-detect').disabled=!state.data||wrongLogVersion();
 $('#units-detect').textContent=state.data?.generated_at?'Recalculer la proposition':'Générer une proposition';
 $('#units-save-draft').disabled=!editable()||!state.dirty||state.settingsDirty;
 $('#units-mark-reviewed').disabled=!editable()||state.settingsDirty;
 $('#units-add-button').disabled=!editable();$('#units-add-depth').disabled=!editable();
 $('#units-export-csv').disabled=!editable()||state.dirty||state.settingsDirty;
 $('#units-export-plot').disabled=!editable();
}
function renderBoundaries(){
 $('#units-boundary-count').textContent=state.boundaries.length;
 $('#units-boundary-list').innerHTML=state.boundaries.map(boundary=>`<div class="unit-boundary-row"><label>Profondeur (m)<input type="number" step="any" data-boundary-depth="${context.esc(boundary.id)}" value="${Number(boundary.depth_m.toFixed(3))}" ${!editable()?'disabled':''} required></label><button class="text-button" data-remove-boundary="${context.esc(boundary.id)}" type="button" ${!editable()?'disabled':''}>Retirer</button><small>${boundary.source==='automatic'?`Automatique · ${boundary.support_fields.map(key=>key.split('_')[0]).join(', ')}`:'Ajout / ajustement manuel'}</small></div>`).join('')||`<p class="units-help">${state.data?.generated_at?'Aucun changement conjoint détecté avec ces paramètres. Vous pouvez ajouter une limite à vérifier.':'Générez une proposition pour commencer.'}</p>`;
}
function render(){
 $('#units-chart').innerHTML=chart();renderSummary();renderBoundaries();renderButtons();
 const data=state.data;
 $('#units-revision').textContent=data?.generated_at?`Révision ${data.revision} · gamma ${data.source_revision}`:'Aucune interprétation enregistrée';
 const note=wrongLogVersion()?'Le levé a changé dans une autre session. Rechargez la page avant de continuer.':stale()?'Les mesures gamma ont changé. Recalculez la proposition avant de modifier ou de revoir les limites.':data?.generated_at?`${data.summary.usable_readings} mesures utilisables · ${data.summary.excluded_readings} exclues · ${data.coverage.length} intervalle${data.coverage.length>1?'s continus':' continu'}. ${data.summary.flagged_readings&&!data.settings.exclude_flagged?'Les mesures signalées sont incluses. ':''}${data.coverage.length>1?'Les espaces gris correspondent aux interruptions de données. ':''}${data.summary.boundary_limit_reached?'Maximum de 200 limites atteint. ':''}`:'';
 $('#units-coverage-note').textContent=note;$('#units-coverage-note').hidden=!note;
 const review=data?.review;
 $('#units-review-details').textContent=review&&!stale()&&!state.dirty?`Revue enregistrée par ${review.reviewer} · ${new Date(review.at).toLocaleString('fr-FR')}${review.note?` · ${review.note}`:''}`:'';
}
function markDirty(){state.dirty=true;renderButtons();$('#units-review-details').textContent='Les ajustements nécessitent une nouvelle revue.';}
function moveBoundary(id,depth){
 const boundary=state.boundaries.find(b=>b.id===id);if(!boundary||!editable()||!Number.isFinite(depth))return false;
 const block=state.data.coverage.findIndex(block=>depth>block.top_m+1e-6&&depth<block.bottom_m-1e-6);
 if(block<0||state.boundaries.some(b=>b.id!==id&&Math.abs(b.depth_m-depth)<1e-5))return false;
 boundary.depth_m=depth;boundary.block=block;boundary.source='manual';boundary.support_fields=[];boundary.contrast=null;
 state.boundaries.sort((a,b)=>a.depth_m-b.depth_m);markDirty();$('#units-chart').innerHTML=chart();renderSummary();return true;
}
async function send(operation,extra={}){
 if(!state.data)return null;
 state.request++;
 return context.busy(operation==='detect'?'Analyse des variations K, U et Th…':'Enregistrement des limites…',()=>context.api(endpoint(),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({operation,expected_revision:state.data.revision,expected_processing_revision:state.data.processing_revision,...extra})}));
}
function accept(data,resetSettings=true){
 state.data=data;state.boundaries=structuredClone(data.boundaries);state.dirty=false;state.settingsDirty=false;state.reload=false;
 if(resetSettings){
  $('#units-window').value=data.settings.window_m;$('#units-min-thickness').value=data.settings.min_thickness_m;$('#units-threshold').value=data.settings.contrast_threshold;
  $('#units-sensitivity').value=['0.55','0.35','0.2'].includes(String(data.settings.contrast_threshold))?String(data.settings.contrast_threshold):'custom';
  $('#units-threshold-label').hidden=$('#units-sensitivity').value!=='custom';$('#units-threshold').disabled=$('#units-sensitivity').value!=='custom';
  $('#units-exclude-flagged').checked=data.settings.exclude_flagged;
 }
 if(data.review){$('#units-reviewer').value=data.review.reviewer;$('#units-review-note').value=data.review.note;state.reviewDirty=false;}
 render();
}
export async function openUnits(force=false){
 const dataset=context.getDataset();if(!dataset)return;
 if(state.id!==dataset.id){state.id=dataset.id;state.data=null;state.boundaries=[];state.dirty=false;state.settingsDirty=false;state.reviewDirty=false;state.reload=true;$('#units-reviewer').value='';$('#units-review-note').value='';}
 $('#units-context').textContent=`${dataset.metadata.filename} · ${dataset.raw.length} mesures · levé ${dataset.metadata.hole_id}`;
 if(!force&&!state.reload&&state.data){render();return;}
 render();
 const request=++state.request,id=dataset.id;$('#units-load-status').textContent='Chargement de l’interprétation…';
 try{const data=await context.api(`/api/datasets/${id}/units`);if(request!==state.request||context.getDataset().id!==id)return;accept(data);$('#units-load-status').textContent='';}
 catch(error){if(request===state.request)$('#units-load-status').textContent=error.message;}
}
export function unitsDatasetChanged(){state.reload=true;}
export function initializeUnits(options){
 context=options;
 $('#units-settings-form').addEventListener('submit',async event=>{
  event.preventDefault();if(!event.currentTarget.reportValidity())return;
  const settings={window_m:Number($('#units-window').value),min_thickness_m:Number($('#units-min-thickness').value),contrast_threshold:Number($('#units-threshold').value),exclude_flagged:$('#units-exclude-flagged').checked};
  const data=await send('detect',{settings});if(data){$('#units-review-note').value='';state.reviewDirty=false;accept(data);context.toast(`${data.boundaries.length} limites proposées. Une revue géologique reste nécessaire.`);}
 });
 $('#units-settings-form').addEventListener('input',()=>{state.settingsDirty=true;renderButtons();});
 $('#units-sensitivity').addEventListener('change',event=>{
  const custom=event.target.value==='custom';$('#units-threshold-label').hidden=!custom;$('#units-threshold').disabled=!custom;
  if(!custom)$('#units-threshold').value=event.target.value;state.settingsDirty=true;renderButtons();
 });
 $('#units-boundary-list').addEventListener('input',event=>{
  const input=event.target.closest('[data-boundary-depth]');if(!input)return;
  const valid=input.value!==''&&moveBoundary(input.dataset.boundaryDepth,Number(input.value));input.setCustomValidity(valid?'':'Placez une limite distincte à l’intérieur d’un intervalle couvert par les trois courbes.');
 });
 $('#units-boundary-list').addEventListener('change',event=>{if(event.target.matches('[data-boundary-depth]')&&event.target.checkValidity())renderBoundaries();});
 $('#units-boundary-list').addEventListener('click',event=>{
  const remove=event.target.closest('[data-remove-boundary]');if(!remove||!editable())return;
  state.boundaries=state.boundaries.filter(b=>b.id!==remove.dataset.removeBoundary);markDirty();render();
 });
 $('#units-add-form').addEventListener('submit',event=>{
  event.preventDefault();if(!event.currentTarget.reportValidity()||!editable())return;
  if(state.boundaries.length>=200){context.toast('Maximum de 200 limites atteint.',true);return;}
  const depth=Number($('#units-add-depth').value),block=state.data.coverage.findIndex(b=>depth>b.top_m+1e-6&&depth<b.bottom_m-1e-6);
  if(block<0||state.boundaries.some(b=>Math.abs(b.depth_m-depth)<1e-5)){context.toast('Choisissez une profondeur distincte dans un intervalle couvert, hors des interruptions de données.',true);return;}
  state.boundaries.push({id:crypto.randomUUID(),depth_m:depth,block,source:'manual',support_fields:[],contrast:null});state.boundaries.sort((a,b)=>a.depth_m-b.depth_m);markDirty();render();$('#units-add-depth').value='';
 });
 $('#units-save-draft').addEventListener('click',async()=>{
  if(!$('#units-boundary-list').querySelector(':invalid')){const data=await send('save',{boundaries:state.boundaries});if(data){accept(data);context.toast('Ajustements enregistrés ; revue à effectuer.');}}
 });
 $('#units-review-form').addEventListener('submit',async event=>{
  event.preventDefault();if(!event.currentTarget.reportValidity())return;
  if($('#units-boundary-list').querySelector(':invalid')){context.toast('Corrigez les profondeurs saisies avant la revue.',true);return;}
  const data=await send('review',{boundaries:state.boundaries,reviewer:$('#units-reviewer').value,note:$('#units-review-note').value});if(data){accept(data);context.toast('Revue enregistrée avec le nom du géologue et la révision des mesures.');}
 });
 $('#units-review-form').addEventListener('input',()=>{state.reviewDirty=true;});
 const container=$('#units-chart');
 container.addEventListener('pointerdown',event=>{
  const handle=event.target.closest('[data-unit-boundary]');if(!handle||!editable())return;
  event.preventDefault();state.drag=handle.dataset.unitBoundary;container.setPointerCapture(event.pointerId);
 });
 container.addEventListener('pointermove',event=>{
  if(!state.drag)return;
  const svg=container.querySelector('svg'),rect=svg.getBoundingClientRect(),{top,bottom,height}=layout,{min,max}=extent();
  const depth=min+((event.clientY-rect.top)/rect.height*height-top)/(bottom-top)*(max-min);
  if(moveBoundary(state.drag,Number(depth.toFixed(4)))){const input=$(`[data-boundary-depth="${CSS.escape(state.drag)}"]`);if(input)input.value=Number(depth.toFixed(4));}
 });
 function stopDrag(){if(state.drag){state.drag=null;renderBoundaries();}}
 container.addEventListener('pointerup',stopDrag);container.addEventListener('pointercancel',stopDrag);
 $('#units-refresh').addEventListener('click',()=>openUnits(true));
 $('#units-export-csv').addEventListener('click',()=>{const a=document.createElement('a');a.href=`/api/datasets/${context.getDataset().id}/export/units`;a.download='';a.click();});
 $('#units-export-plot').addEventListener('click',()=>{
  const blob=new Blob([chart()],{type:'image/svg+xml;charset=utf-8'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=`${context.getDataset().metadata.hole_id.replace(/[^a-z0-9_-]/gi,'_')}_geological_units.svg`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 });
 window.addEventListener('beforeunload',event=>{if(state.dirty||state.settingsDirty||state.reviewDirty){event.preventDefault();event.returnValue='';}});
}
