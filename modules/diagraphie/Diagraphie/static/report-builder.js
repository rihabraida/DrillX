import {attachReportImages} from '/intake.js';
const $=selector=>document.querySelector(selector);
let context,loadedId,loadedRevision=-1,request=0;
let overrides=new Set();
const sections=[
 ['Survey header',[['project','Project'],['borehole','Borehole / well'],['company','Organization'],['analysis_date','Report date','date'],['analyst','Prepared by'],['log_type','Log type']]],
 ['Interpretation and conclusions',[['interpretation','Interpretation','textarea'],['conclusions','Conclusions / recommended follow-up','textarea']]],
];
const inputs=()=>[...document.querySelectorAll('[data-report-field]')];
function fields(){return Object.fromEntries(inputs().filter(input=>overrides.has(input.name)).map(input=>[input.name,input.value.trim()]));}
function images(){
 const dataset=context.getDataset();
 $('#report-images').innerHTML=(dataset?.plot_images||[]).map(image=>`<figure><img src="/api/datasets/${dataset.id}/images/${image.id}" alt="${context.esc(image.filename)}"><figcaption>${context.esc(image.filename)}</figcaption></figure>`).join('');
 $('#report-image-count').textContent=`${dataset?.plot_images?.length||0} source image(s)`;
}
async function refreshDefaults(){
 const dataset=context.getDataset(),token=++request;
 const result=await context.api(`/api/datasets/${dataset.id}/report-defaults`);
 if(token!==request||context.getDataset()?.id!==dataset.id)return;
 for(const input of inputs())if(!overrides.has(input.name))input.value=result.fields[input.name]||'';
 $('#report-save-status').textContent='Ready to download. Automatic fields follow the analyzed data; editing is optional.';
}
export function renderReportBuilder(){
 const dataset=context.getDataset();if(!dataset)return;
 const revision=dataset.report?.revision||0;
 if(loadedId!==dataset.id||loadedRevision!==revision){
  const saved=dataset.report?.fields||{};
  overrides=new Set(inputs().map(input=>input.name).filter(name=>Object.hasOwn(saved,name)));
  for(const input of inputs())input.value=saved[input.name]||'';
  loadedId=dataset.id;loadedRevision=revision;
 }
 $('#report-borehole').textContent=`${dataset.metadata.hole_id} / ${dataset.metadata.run_id} · ${dataset.processed.length} readings · revision ${dataset.history.length}`;
 images();refreshDefaults().catch(error=>$('#report-save-status').textContent=error.message);
}
async function save(){
 const dataset=context.getDataset();
 dataset.report=await context.api(`/api/datasets/${dataset.id}/report`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({expected_revision:dataset.report?.revision||0,expected_processing_revision:dataset.history.length,fields:fields()})});
 loadedRevision=dataset.report.revision;$('#report-save-status').textContent='Report preferences saved. Automatic text stays linked to the analyzed results.';
 return dataset;
}
async function prepare(){await context.refreshPredictions();await refreshDefaults();return save();}
export async function previewReport(print=false){
 const popup=window.open('about:blank','_blank');
 if(!popup){context.toast('Allow a new tab to preview the survey report.',true);return;}
 popup.document.title='Preparing DrillX survey report';popup.document.body.textContent='Preparing the survey report…';
 const result=await context.busy('Building the report from the final analyzed results…',async()=>{
  const dataset=await prepare();
  const response=await fetch(`/api/datasets/${dataset.id}/report`);
  if(!response.ok){const error=await response.json();throw Error(error.error||'Report generation failed.');}
  popup.location.href=`/api/datasets/${dataset.id}/report${print?'?print=1':''}`;
  return true;
 });
 if(!result)popup.close();
}
export function initializeReportBuilder(options){
 context=options;
 $('#global-report-builder').innerHTML=`<div class="panel-heading"><div><span class="eyebrow">GLOBAL SURVEY REPORT</span><h2 id="global-report-heading">Your report is ready from the analyzed results</h2><p id="report-borehole" class="units-help"></p></div><div class="report-primary-actions"><a class="button secondary" href="/api/example-report.pdf" download>Example PDF</a><button type="button" class="button primary" id="report-download">Download report HTML</button><button type="button" class="button secondary" id="report-preview">Preview / PDF</button></div></div><p class="report-builder-intro">The survey header, interpretation and conclusions are filled automatically. The report includes the final log tracks, prediction plots and source images. You can download it immediately or edit the optional text below.</p><form id="report-details-form">${sections.map(([title,items],index)=>`<details class="report-form-section" ${index===0?'open':''}><summary>${title}</summary><div class="report-form-grid">${items.map(([name,label,type='text'])=>`<label class="${type==='textarea'?'report-wide':''}">${label}${type==='textarea'?`<textarea data-report-field name="${name}" rows="4" maxlength="${name==='interpretation'?6000:4000}"></textarea>`:`<input data-report-field name="${name}" type="${type}" maxlength="150">`}</label>`).join('')}</div></details>`).join('')}<div class="report-actions"><button type="submit" class="text-button">Save optional edits</button><button type="button" class="text-button" id="report-use-defaults">Use automatic results</button><span id="report-save-status" role="status"></span></div></form><details class="report-source-images"><summary>Source plot images <span id="report-image-count"></span></summary><button type="button" class="button secondary" id="report-add-images">Add source images</button><input id="report-images-input" type="file" accept="image/png,image/jpeg,image/webp" multiple hidden><div id="report-images" class="report-image-gallery"></div></details>`;
 $('#report-details-form').oninput=event=>{if(event.target.matches('[data-report-field]'))overrides.add(event.target.name);};
 $('#report-details-form').onsubmit=event=>{event.preventDefault();context.busy('Saving optional report edits…',save);};
 $('#report-use-defaults').onclick=()=>{overrides.clear();refreshDefaults().catch(error=>context.toast(error.message,true));};
 $('#report-preview').onclick=()=>previewReport();
 $('#report-download').onclick=()=>context.busy('Preparing the final survey report…',async()=>{
  const dataset=await prepare();
  const response=await fetch(`/api/datasets/${dataset.id}/export/report`);
  if(!response.ok){const error=await response.json();throw Error(error.error||'Report generation failed.');}
  context.saveBlob(await response.blob(),dataset.metadata.hole_id.replace(/[^a-z0-9_-]/gi,'_')+'_survey_report.html');
 });
 $('#report-add-images').onclick=()=>$('#report-images-input').click();
 $('#report-images-input').onchange=event=>{const files=[...event.target.files];event.target.value='';context.busy('Attaching source plot images…',async()=>{await attachReportImages(files);images();});};
}
