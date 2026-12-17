const $=selector=>document.querySelector(selector);
const palette=['#c9ac7a','#9db56c','#83b3c1','#d89b78','#ac8bc5','#83b59c','#d6b566','#93aed0'];
const grey='#e6e9e3';
const fields=[{key:'K_pct',label:'Potassium K (%)',color:'#578bad'},{key:'U_ppm',label:'Uranium U (ppm)',color:'#5a9269'},{key:'Th_ppm',label:'Thorium Th (ppm)',color:'#c37c64'}];
const views={lithology:'Lithologie prédite',p2o5:'P₂O₅ estimé (%)',intervals:'Intervalles potentiels'};
const pReasons={estimated:'Estimées',extrapolation:'Extrapolées',quality_excluded:'Exclues par le contrôle qualité',outside_training_range:'Hors plage U apprise',outside_physical_range:'Hors plage physique 0–100 %',invalid_uranium:'U manquant ou invalide'};
const rockReasons={missing_K_U_Th:'K/U/Th manquant',outside_training_range:'hors plage apprise',ambiguous:'ambiguë',quality_excluded:'exclue par le contrôle qualité',model_unavailable:'modèle indisponible'};
const format=value=>value==null?'—':Number(value).toLocaleString('fr-FR',{maximumFractionDigits:3});
let context,application,model,stamp,view='lithology';
const threshold=()=>Number($('#target-tracks-threshold').value);
const validThreshold=()=>$('#target-tracks-threshold').checkValidity();
const needsThreshold=()=>view!=='lithology';
const valid=()=>Boolean(application)&&(!needsThreshold()||validThreshold());
const classes=()=>model.lithology_model?.classes||[];
const classColor=name=>palette[Math.max(0,classes().indexOf(name))%palette.length];
const rows=()=>application.rows.slice().sort((a,b)=>a.depth_m-b.depth_m||a.sample-b.sample);
const rock=row=>row.lithology_status==='predicted'&&row.predicted_lithology?row.predicted_lithology:null;
const reached=row=>row.estimated_P2O5_pct==null?null:row.estimated_P2O5_pct>=threshold();

// Merge consecutive readings that share the same value into depth bands.
function bands(points,key){
 const result=[];
 for(const row of points){
  const value=key(row),previous=result.at(-1);
  if(previous&&previous.value===value&&row.from_m<=previous.bottom_m+1e-8){previous.bottom_m=Math.max(previous.bottom_m,row.to_m);previous.readings++;previous.peak=Math.max(previous.peak,row.estimated_P2O5_pct??0);}
  else result.push({value,top_m:row.from_m,bottom_m:row.to_m,readings:1,peak:row.estimated_P2O5_pct??0});
 }
 return result;
}

export function currentPredictionView(){return view;}
export function setPredictionView(next){
 if(!views[next])return;
 view=next;
 for(const button of document.querySelectorAll('[data-prediction]')){
  const selected=button.dataset.prediction===view;
  button.classList.toggle('selected',selected);button.setAttribute('aria-selected',String(selected));
 }
 render();
 renderPredictionSelection();
 context.onPredictionChange?.();
}

function selectionSVG(points,low,high){
 const row=points.find(point=>point.sample===context.getSelectedSample?.());
 if(!row)return '';
 const L=70,R=1160,T=115,B=805,tw=(R-L)/4;
 const y=T+(row.depth_m-low)/(high-low)*(B-T);
 let svg=`<g data-selected-prediction="${row.sample}" data-selected-depth="${row.depth_m}" pointer-events="none"><line x1="${L}" y1="${y}" x2="${R}" y2="${y}" stroke="#2b6c55" stroke-width="1.8" stroke-dasharray="6 4"/><rect x="4" y="${y-11}" width="58" height="22" rx="4" fill="#2b6c55"/><text x="33" y="${y+4}" text-anchor="middle" font-size="10" fill="white">${format(row.depth_m)}</text>`;
 const curves=view==='p2o5'?[...fields,{key:'estimated_P2O5_pct',color:'#9672aa'}]:fields;
 curves.forEach((field,index)=>{
  const value=row[field.key];if(typeof value!=='number'||!Number.isFinite(value)||value<0)return;
  const maximum=Math.max(1,...points.map(point=>point[field.key]).filter(v=>typeof v==='number'&&Number.isFinite(v)&&v>=0));
  const left=L+index*tw+9,right=L+(index+1)*tw-14,x=left+value/maximum*(right-left);
  svg+=`<circle data-selected-prediction-value="${field.key}" cx="${x}" cy="${y}" r="4.5" fill="${field.color}" stroke="white" stroke-width="1.6"/>`;
 });
 return svg+'</g>';
}

export function renderPredictionSelection(){
 const svg=$('#phosphate-depth-plot svg');if(!svg||!application)return;
 svg.querySelector('[data-selected-prediction]')?.remove();
 svg.insertAdjacentHTML('beforeend',selectionSVG(rows(),Number(svg.dataset.depthMin),Number(svg.dataset.depthMax)));
 const selected=context.getDataset().processed.find(point=>point.sample===context.getSelectedSample?.());
 for(const row of document.querySelectorAll('#prediction-table tr[data-depth-top]')){
  const inside=Boolean(selected&&selected.depth_m>=Number(row.dataset.depthTop)&&selected.depth_m<=Number(row.dataset.depthBottom));
  row.classList.toggle('selected',inside);row.setAttribute('aria-selected',String(inside));
 }
}

export function targetTracksSVG({includeSelection=false}={}){
 if(!valid())return '';
 const points=rows(),W=1200,H=900,L=70,R=1160,T=115,B=H-95,tw=(R-L)/4,esc=context.esc;
 let low=Math.min(...points.map(r=>r.depth_m)),high=Math.max(...points.map(r=>r.depth_m));if(low===high)high=low+1;
 const y=depth=>T+(depth-low)/(high-low)*(B-T);
 const origin=application.preview?'APERÇU · À CALCULER':application.origin==='synthetic'?'SIMULATION':'EXPLORATOIRE';
 const subtitle=application.preview?application.message:`${views[view]} · modèle ${model.source_log_ids.join(', ')}${needsThreshold()?` · seuil ≥ ${format(threshold())} %`:''}`;
 let svg=`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="K, U, Th et ${views[view]}" data-prediction-view="${view}" data-depth-min="${low}" data-depth-max="${high}" ${includeSelection?'tabindex="0"':''} style="font-family:Inter,Arial,sans-serif"><rect width="${W}" height="${H}" fill="white"/><text x="${L}" y="27" font-size="16" fill="#355c48">${origin} · levé ${esc(application.log_id)} · ${esc(context.getDataset().metadata.filename)}</text><text x="${L}" y="49" font-size="11" fill="#839477">${esc(subtitle)}</text>`;
 for(let i=0;i<=10;i++){
  const depth=low+(high-low)*i/10;
  svg+=`<line x1="${L}" y1="${y(depth)}" x2="${R}" y2="${y(depth)}" stroke="#e7ede2"/><text x="${L-10}" y="${y(depth)+4}" text-anchor="end" font-size="11" fill="#839477">${format(depth)}</text>`;
 }
 [...fields.map(f=>f.label),views[view]].forEach((name,i)=>{
  const left=L+i*tw+7;
  svg+=`<g data-target-track="${fields[i]?.key||view}"><rect x="${left}" y="66" width="${tw-17}" height="36" rx="3" fill="#edf3e7"/><text x="${left+9}" y="88" font-size="12" fill="${fields[i]?.color||'#55774e'}">${name}</text></g>`;
 });
 function curve(key,index,color){
  const left=L+index*tw+9,right=L+(index+1)*tw-14;
  const maximum=Math.max(1,...points.map(r=>r[key]).filter(v=>typeof v==='number'&&Number.isFinite(v)&&v>=0));
  const x=value=>left+value/maximum*(right-left);
  for(let i=0;i<=2;i++)svg+=`<line x1="${x(maximum*i/2)}" y1="${T}" x2="${x(maximum*i/2)}" y2="${B}" stroke="#eff2ea"/><text x="${x(maximum*i/2)}" y="110" font-size="9" text-anchor="${i===0?'start':i===2?'end':'middle'}" fill="#88997c">${format(maximum*i/2)}</text>`;
  let previous=null,started=false;
  const path=points.map(row=>{
   const value=row[key];if(typeof value!=='number'||!Number.isFinite(value)||value<0){previous=null;started=false;return '';}
   if(previous&&application.nominal_step_m&&row.depth_m-previous.depth_m>application.nominal_step_m*1.5+1e-9)started=false;
   const part=`${started?'L':'M'}${x(value).toFixed(2)},${y(row.depth_m).toFixed(2)}`;previous=row;started=true;return part;
  }).join(' ');
  svg+=`<path data-target-curve="${key}" d="${path}" fill="none" stroke="${color}" stroke-width="1.7"/>`;
  if(key==='estimated_P2O5_pct'){
   if(threshold()<=maximum)svg+=`<line x1="${x(threshold())}" y1="${T}" x2="${x(threshold())}" y2="${B}" stroke="#c69b49" stroke-dasharray="4 5"/>`;
   for(const row of points.filter(r=>r.status==='extrapolation'&&r.estimated_P2O5_pct!=null))svg+=`<circle data-target-extrapolation cx="${x(row[key])}" cy="${y(row.depth_m)}" r="2.4" fill="#cf8c39"><title>Extrapolation U · ${format(row.depth_m)} m</title></circle>`;
  }
 }
 fields.forEach((field,i)=>curve(field.key,i,field.color));
 const left=L+3*tw+7,width=tw-17;
 const footer=text=>`<text transform="translate(17 ${(T+B)/2}) rotate(-90)" text-anchor="middle" font-size="12" fill="#7a906c">Profondeur appliquée (m) ↓</text><text x="${L}" y="${H-50}" font-size="11" fill="#839477">${text}</text><text x="${L}" y="${H-28}" font-size="11" fill="#839477">Prédictions du modèle à vérifier par le géologue ; aucune mesure de laboratoire sur ce graphique.</text>${includeSelection?selectionSVG(points,low,high):''}</svg>`;
 if(application.preview){
  svg+=`<g data-target-placeholder="prediction"><rect x="${left}" y="${T}" width="${width}" height="${B-T}" fill="#f0f3ec"/><text x="${left+width/2}" y="${(T+B)/2}" text-anchor="middle" font-size="13" fill="#839477">À calculer</text></g>`;
  return svg+footer('K, U et Th : mesures du levé · la prédiction attend le calcul du modèle.');
 }
 if(view==='p2o5'){curve('estimated_P2O5_pct',3,'#9672aa');return svg+footer('Courbe : P₂O₅ estimé · pointillés : seuil · points orange : extrapolations · vide : non estimé');}
 svg+=`<rect x="${left}" y="${T}" width="${width}" height="${B-T}" fill="#fafbf8"/>`;
 if(view==='lithology'){
  for(const band of bands(points,rock)){
   const top=y(band.top_m),height=Math.max(1,y(band.bottom_m)-top),label=band.value||'Non classée';
   svg+=`<rect data-target-lithology="${esc(label)}" x="${left}" y="${top}" width="${width}" height="${height}" fill="${band.value?classColor(band.value):grey}"><title>${esc(label)} · ${format(band.top_m)}–${format(band.bottom_m)} m · ${band.readings} mesures</title></rect>`;
   if(band.value&&height>18)svg+=`<text x="${left+width/2}" y="${top+height/2+4}" text-anchor="middle" font-size="11" fill="#355742">${esc(band.value)}</text>`;
  }
  return svg+footer('Couleurs : lithologie prédite à partir de K, U et Th · gris : non classée');
 }
 for(const band of bands(points,reached)){
  if(band.value===false)continue;
  const height=Math.max(1,y(band.bottom_m)-y(band.top_m));
  svg+=`<rect data-target-zone="${band.value===true?'candidate':'unestimated'}" x="${left}" y="${y(band.top_m)}" width="${width}" height="${height}" fill="${band.value?'#e5c783':grey}"><title>${band.value?'Seuil atteint':'P₂O₅ non estimé'} · ${format(band.top_m)}–${format(band.bottom_m)} m</title></rect>`;
  if(band.value&&height>25)svg+=`<text x="${left+7}" y="${y((band.top_m+band.bottom_m)/2)+4}" font-size="10" fill="#886c35">${format(band.top_m)}–${format(band.bottom_m)} m</text>`;
 }
 return svg+footer('Or : P₂O₅ estimé au-dessus du seuil · gris : non estimé · blanc : sous le seuil');
}

function table(head,body,empty){
 $('#prediction-table thead').innerHTML=`<tr>${head.map(h=>`<th>${h}</th>`).join('')}</tr>`;
 $('#prediction-table tbody').innerHTML=body.join('')||`<tr><td colspan="${head.length}" class="lab-empty">${empty}</td></tr>`;
}

function render(){
 $('#threshold-field').hidden=!needsThreshold();
 const disabled=!application||Boolean(application.preview);
 for(const button of document.querySelectorAll('[data-prediction]'))button.disabled=disabled;
 $('#target-tracks-threshold').disabled=disabled;
 if(!application)return;
 if(application.preview){
  $('#phosphate-application-origin').textContent='À calculer';
  $('#phosphate-application-summary').textContent=application.message;
  $('#phosphate-depth-plot').innerHTML=targetTracksSVG({includeSelection:true});
  $('#target-tracks-legend').innerHTML='';
  $('#target-tracks-help').textContent='Les courbes K/U/Th sont visibles. La prédiction apparaîtra dans la colonne de droite après le calcul.';
  table(['Prédiction'],[],'Les prédictions apparaîtront après le calcul du modèle.');
  return;
 }
 $('#phosphate-application-origin').textContent=application.origin==='synthetic'?'SIMULATION':'EXPLORATOIRE';
 if(!valid()){
  $('#phosphate-depth-plot').innerHTML='';$('#target-tracks-legend').innerHTML='';$('#target-tracks-help').textContent='';
  $('#phosphate-application-summary').textContent='Choisissez un seuil P₂O₅ entre 0 et 100 %.';
  table(['Prédiction'],[],'Choisissez un seuil P₂O₅ valide.');
  return;
 }
 const points=rows();
 $('#phosphate-depth-plot').innerHTML=targetTracksSVG({includeSelection:true});
 if(view==='lithology'){
  const found=bands(points,rock).filter(b=>b.value);
  const counts=application.lithology_counts||{};
  const unclassified=Object.entries(counts).filter(([key])=>key!=='predicted').map(([key,count])=>`${count} ${rockReasons[key]||key}`);
  $('#phosphate-application-summary').textContent=`${application.log_id} · ${points.length} mesures · ${counts.predicted||0} classées · ${found.length} intervalle(s) lithologique(s).`;
  $('#target-tracks-legend').innerHTML=classes().map(name=>`<span><i style="background:${classColor(name)}"></i>${context.esc(name)}</span>`).join('')+`<span><i style="background:${grey}"></i>Non classée</span>`;
  $('#target-tracks-help').textContent=`Mesures non classées : ${unclassified.join(' · ')||'aucune'}. Une lithologie prédite n’est pas une description de carotte.`;
  table(['Lithologie','Début (m)','Fin (m)','Épaisseur (m)','Mesures'],
   found.map(b=>`<tr tabindex="0" data-depth-top="${b.top_m}" data-depth-bottom="${b.bottom_m}"><td><span class="target-class-count"><i style="background:${classColor(b.value)}"></i>${context.esc(b.value)}</span></td><td>${format(b.top_m)}</td><td>${format(b.bottom_m)}</td><td>${format(b.bottom_m-b.top_m)}</td><td>${b.readings}</td></tr>`),
   'Aucune lithologie prédite.');
  return;
 }
 if(view==='p2o5'){
  const counts=application.counts||{};
  $('#phosphate-application-summary').textContent=`${application.log_id} · ${points.length} mesures · ${counts.estimated||0} valeurs P₂O₅ estimées · ${counts.extrapolation||0} extrapolations.`;
  $('#target-tracks-legend').innerHTML='<span><i style="background:#9672aa"></i>P₂O₅ estimé</span><span><i style="background:#c69b49"></i>Seuil</span><span><i style="background:#cf8c39"></i>Extrapolation</span>';
  $('#target-tracks-help').textContent='Les valeurs non estimées restent vides sur la courbe : elles ne valent pas zéro.';
  table(['Statut','Mesures'],Object.entries(counts).filter(([,count])=>count).map(([key,count])=>`<tr><td>${pReasons[key]||context.esc(key)}</td><td>${count}</td></tr>`),'Aucune valeur P₂O₅.');
  return;
 }
 const intervals=bands(points,reached).filter(b=>b.value===true);
 $('#phosphate-application-summary').textContent=`${application.log_id} · ${intervals.length} intervalle(s) avec P₂O₅ estimé ≥ ${format(threshold())} %.`;
 $('#target-tracks-legend').innerHTML=`<span><i style="background:#e5c783"></i>Seuil atteint</span><span><i style="background:${grey}"></i>P₂O₅ non estimé</span>`;
 $('#target-tracks-help').textContent='Les intervalles sont des supports de mesures, pas des épaisseurs géologiques confirmées. Les zones blanches ne prouvent pas l’absence de phosphate.';
 table(['Intervalle','Début (m)','Fin (m)','Épaisseur apparente (m)','P₂O₅ estimé maximal (%)','Mesures'],
  intervals.map((b,i)=>`<tr tabindex="0" data-depth-top="${b.top_m}" data-depth-bottom="${b.bottom_m}"><td>${i+1}</td><td>${format(b.top_m)}</td><td>${format(b.bottom_m)}</td><td>${format(b.bottom_m-b.top_m)}</td><td>${format(b.peak)}</td><td>${b.readings}</td></tr>`),
  'Aucun intervalle estimé n’atteint le seuil choisi.');
}

export function renderTargetTracks(value,fittedModel,message='Application du modèle entraîné au levé…',savedThreshold=5){
 model=fittedModel||{source_log_ids:[]};
 const dataset=context.getDataset();
 if(value)application=value;
 else{
  const depths=[...new Set(dataset.processed.map(r=>r.depth_m))].sort((a,b)=>a-b);
  const steps=depths.slice(1).map((d,i)=>d-depths[i]).filter(d=>d>1e-9).sort((a,b)=>a-b),mid=Math.floor(steps.length/2);
  const step=steps.length?(steps.length%2?steps[mid]:(steps[mid-1]+steps[mid])/2):0;
  application={preview:true,message,at:`preview-${dataset.history.length}`,log_id:dataset.metadata.hole_id,options:{threshold_pct:savedThreshold},
               nominal_step_m:step,rows:dataset.processed,counts:{}};
 }
 const key=`${dataset.id}:${application.at}`;
 if(stamp!==key){stamp=key;$('#target-tracks-threshold').value=application.options.threshold_pct??5;}
 render();
 renderPredictionSelection();
}

// Forget the previous dataset's predictions so nothing can export them under a new name.
export function resetTargetTracks(){application=null;stamp=null;}

export function predictionsReady(){return Boolean(application&&!application.preview&&validThreshold());}
export function predictionThreshold(){return threshold();}

export function initializeTargetTracks(options){
 context=options;
 $('#phosphate-depth-plot').addEventListener('click',event=>{
  const svg=event.target.closest('svg');if(!svg)return;
  const transform=svg.getScreenCTM();if(!transform)return;
  const point=new DOMPoint(event.clientX,event.clientY).matrixTransform(transform.inverse());
  if(point.x<70||point.x>1160||point.y<115||point.y>805)return;
  const low=Number(svg.dataset.depthMin),high=Number(svg.dataset.depthMax);
  context.onDepthSelected?.(low+(point.y-115)/(805-115)*(high-low));
 });
 $('#phosphate-depth-plot').addEventListener('keydown',event=>{
  if(!['ArrowUp','ArrowDown'].includes(event.key)||!event.target.closest('svg'))return;
  event.preventDefault();context.onReadingStep?.(event.key==='ArrowDown'?1:-1);
 });
 function selectInterval(event){
  const row=event.target.closest('tr[data-depth-top]');if(!row)return;
  context.onDepthSelected?.((Number(row.dataset.depthTop)+Number(row.dataset.depthBottom))/2);
 }
 $('#prediction-table').addEventListener('click',selectInterval);
 $('#prediction-table').addEventListener('keydown',event=>{
  if(event.key==='Enter'||event.key===' '){event.preventDefault();selectInterval(event);}
 });
 $('#target-tracks-threshold').addEventListener('input',()=>{render();renderPredictionSelection();context.onPredictionChange?.();});
 for(const button of document.querySelectorAll('[data-prediction]'))button.addEventListener('click',()=>setPredictionView(button.dataset.prediction));
}
