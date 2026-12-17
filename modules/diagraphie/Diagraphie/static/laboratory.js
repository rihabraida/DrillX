const $=selector=>document.querySelector(selector);
let context;
const lab={id:null,data:null,processingRevision:null,page:0,editing:null,importFile:null,importPreview:null,request:0,formDirty:false,settingsDirty:false};
const labels={matched:'Matched',different_borehole:'Different log ID',outside_tolerance:'Outside point tolerance',outside_range:'Outside logged depths',partial_range:'Partly outside logged depths',no_readings:'No gamma reading in interval',no_valid_uranium:'No usable U reading',depth_gap:'Gap in gamma depths'};
const entryFields={sample_id:'lab-sample-id',hole_id:'lab-log-id',kind:'lab-kind',from_m:'lab-from',to_m:'lab-to',P2O5_pct:'lab-p2o5',origin:'lab-origin',lab_name:'lab-name',method:'lab-method',reference:'lab-reference',analysis_date:'lab-date',lithology:'lab-lithology',notes:'lab-notes'};
const depthLabel=record=>record.kind==='point'?context.fmt(record.from_m,3):`${context.fmt(record.from_m,3)}–${context.fmt(record.to_m,3)}`;
const endpoint=()=>`/api/datasets/${context.getDataset().id}/laboratory`;
const originBadge=origin=>`<span class="badge ${origin==='synthetic'?'amber':'green'}">${origin==='synthetic'?'Synthetic':'Laboratory'}</span>`;
function download(kind){const a=document.createElement('a');a.href=`/api/datasets/${context.getDataset().id}/export/${kind}`;a.download='';a.click();}
function updateEntryControls(){
 const point=$('#lab-kind').value==='point';$('#lab-from-label').textContent=point?'Depth (m)':'From depth (m)';$('#lab-to-label').hidden=point;$('#lab-to').disabled=point;
 $('#lab-to').setCustomValidity(!point&&$('#lab-from').value!==''&&$('#lab-to').value!==''&&Number($('#lab-to').value)<=Number($('#lab-from').value)?'The interval end must be greater than its start.':'');
 $('#lab-entry-state').textContent=lab.formDirty?'Unsaved changes':lab.editing?'Editing sample':'Not saved';
}
function clearEntry(){
 $('#lab-entry-form').reset();lab.editing=null;lab.formDirty=false;
 $('#lab-log-id').value=context.getDataset()?.metadata.hole_id||'';
 $('#lab-save').textContent='Save sample';$('#lab-entry-title').textContent='Enter a sample';$('#lab-cancel-edit').textContent='Clear form';updateEntryControls();
}
function resetImport(){lab.importPreview=null;lab.importFile=null;$('#lab-import-preview').hidden=true;}
function accept(data,settingsSaved=false){
 lab.data=data;lab.processingRevision=context.getDataset().history.length;
 context.onLaboratoryChange?.();
 const values=[['Samples',data.summary.total,'Saved sample results'],['Laboratory pairs',data.summary.laboratory_pairs,'Measured P₂O₅ + corresponding U'],['Synthetic pairs',data.summary.synthetic_pairs,'For testing the workflow'],['Needs review',data.summary.unmatched,'No complete depth match']];
 $('#lab-stats').innerHTML=values.map(([title,value,detail])=>`<div class="metric-card"><span>${title}</span><strong>${value}</strong><small>${detail}</small></div>`).join('');
 if(!lab.settingsDirty||settingsSaved){
  $('#lab-depth-reference').value=data.settings.depth_reference;$('#lab-tolerance').value=data.settings.point_tolerance_m;$('#lab-exclude-flagged').checked=data.settings.exclude_flagged;lab.settingsDirty=false;
 }
 const dataset=context.getDataset();
 $('#lab-context').textContent=`${dataset.metadata.filename} · log ${data.hole_id} · ${dataset.raw.length} gamma readings · ${context.fmt(data.depth_range_m[0],3)}–${context.fmt(data.depth_range_m[1],3)} m (${data.settings.depth_reference} depths)`;
 $('#lab-revision').textContent=`Lab revision ${data.revision} · gamma revision ${data.processing_revision}`;
 $('#lab-content').hidden=false;$('#lab-load-status').textContent='';renderTable();
}
function renderTable(){
 if(!lab.data)return;
 const query=$('#lab-search').value.trim().toLowerCase(),filter=$('#lab-filter').value;
 const pairs=new Map(lab.data.pairs.map(pair=>[pair.record_id,pair]));
 const rows=lab.data.records.filter(record=>{
  const pair=pairs.get(record.id);
  return (!query||`${record.sample_id} ${record.hole_id}`.toLowerCase().includes(query))&&(filter==='all'||filter==='matched'&&pair.status==='matched'||filter==='unmatched'&&pair.status!=='matched'||filter===record.origin);
 });
 const pages=Math.max(1,Math.ceil(rows.length/25));lab.page=Math.min(lab.page,pages-1);
 $('#lab-table-count').textContent=`${rows.length} samples`;
 $('#lab-table-body').innerHTML=rows.slice(lab.page*25,(lab.page+1)*25).map(record=>{
  const pair=pairs.get(record.id),valid=pair.status==='matched';
  const detail=[record.lab_name,record.method,record.reference,record.source_file].filter(Boolean).join(' · ');
  return `<tr><td title="${context.esc(detail)}"><strong>${context.esc(record.sample_id)}</strong><small>${context.esc(record.hole_id)}</small></td><td>${depthLabel(record)}<small>${record.kind==='point'?'Point':'Interval'}</small></td><td>${context.fmt(record.P2O5_pct,3)}</td><td>${context.fmt(pair.U_ppm,3)}${!valid&&pair.U_ppm!==null?'<small>Partial match</small>':''}</td><td title="${pair.flagged_count} flagged readings; ${pair.valid_count} usable">${pair.valid_count} / ${pair.reading_count}</td><td>${originBadge(record.origin)}</td><td><span class="badge ${valid?'green':'amber'}">${labels[pair.status]||context.esc(pair.status)}</span>${pair.distance_m!==null?`<small>Distance ${context.fmt(pair.distance_m,4)} m</small>`:''}</td><td><div class="lab-row-actions"><button type="button" class="text-button" data-lab-edit="${record.id}">Edit</button><button type="button" class="text-button" data-lab-delete="${record.id}">Remove</button></div></td></tr>`;
 }).join('')||'<tr><td colspan="8" class="lab-empty">No samples yet. Enter a laboratory result or preview an Excel/CSV import above.</td></tr>';
 $('#lab-page-label').textContent=`Page ${lab.page+1} of ${pages}`;$('#lab-previous').disabled=lab.page===0;$('#lab-next').disabled=lab.page>=pages-1;
}
async function change(body){
 if(!lab.data)return null;
 return context.busy('Saving laboratory data…',()=>context.api(endpoint(),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...body,expected_revision:lab.data.revision})}));
}
async function saveEntry(event){
 event.preventDefault();updateEntryControls();if(!event.currentTarget.reportValidity())return;
 const record=Object.fromEntries(Object.entries(entryFields).map(([key,id])=>[key,document.getElementById(id).value]));
 if(lab.editing)record.id=lab.editing;
 const data=await change({operation:'upsert',record});
 if(data){accept(data);clearEntry();context.toast('Sample saved and depth matching updated.');}
}
function editEntry(id){
 const record=lab.data.records.find(row=>row.id===id);if(!record)return;
 for(const [key,elementId] of Object.entries(entryFields))document.getElementById(elementId).value=record[key]??'';
 lab.editing=id;lab.formDirty=false;$('#lab-entry-title').textContent=`Edit ${record.sample_id}`;$('#lab-save').textContent='Save changes';$('#lab-cancel-edit').textContent='Cancel edit';updateEntryControls();$('#lab-sample-id').focus();$('#lab-entry-form').scrollIntoView({behavior:'smooth',block:'nearest'});
}
async function removeEntry(id){
 const data=await change({operation:'delete',record_id:id});
 if(data){accept(data);if(lab.editing===id)clearEntry();context.toast('Sample removed. The change is retained in laboratory history.');}
}
function importQuery(commit){
 const query=new URLSearchParams({filename:lab.importFile.name,origin:$('#lab-import-origin').value,use_current_log:String($('#lab-use-current-log').checked),commit:String(commit)});
 if(commit)query.set('expected_revision',lab.data.revision);
 return query;
}
async function previewImport(event){
 event.preventDefault();if(!event.currentTarget.reportValidity())return;
 const file=$('#lab-import-file').files[0];if(!file)return;
 if(file.size>10*1024*1024){context.toast('Choose a laboratory file smaller than 10 MB.',true);return;}
 resetImport();lab.importFile=file;
 const data=await context.busy('Checking laboratory file and depth matches…',async()=>context.api(endpoint()+'/import?'+importQuery(false),{method:'POST',body:await file.arrayBuffer()}));
 if(!data){resetImport();return;}
 lab.importPreview=data;
 const synthetic=data.records.filter(row=>row.origin==='synthetic').length;
 $('#lab-import-summary').textContent=`${data.records.length} samples · ${data.summary.matched} depth matches · ${data.summary.unmatched} need review · ${synthetic} synthetic. File: ${data.source.source_file} (${data.source.source_sheet}).`;
 $('#lab-import-rows').innerHTML=data.records.slice(0,10).map(record=>`<tr><td>${context.esc(record.sample_id)}<small>${context.esc(record.hole_id)}</small></td><td>${depthLabel(record)}</td><td>${context.fmt(record.P2O5_pct,3)}</td><td>${originBadge(record.origin)}</td></tr>`).join('');
 $('#lab-confirm-import').textContent=`Import ${data.records.length} samples`;
 $('#lab-import-preview').hidden=false;
}
async function confirmImport(){
 if(!lab.importPreview||!lab.importFile)return;
 const file=lab.importFile;
 const data=await context.busy('Importing laboratory samples…',async()=>context.api(endpoint()+'/import?'+importQuery(true),{method:'POST',body:await file.arrayBuffer()}));
 if(data){accept(data);resetImport();$('#lab-import-form').reset();context.toast('Samples imported. Review the depth matching statuses below.');}
}
export async function openLaboratory(force=false){
 const dataset=context.getDataset();if(!dataset)return;
 const isNew=lab.id!==dataset.id;
 if(isNew){lab.id=dataset.id;lab.data=null;lab.page=0;lab.settingsDirty=false;clearEntry();resetImport();$('#lab-import-form').reset();$('#lab-search').value='';$('#lab-filter').value='all';}
 $('#lab-context').textContent=`${dataset.metadata.filename} · log ${dataset.metadata.hole_id} · ${dataset.raw.length} gamma readings`;
 if(!force&&lab.data&&lab.processingRevision===dataset.history.length)return;
 const request=++lab.request,id=dataset.id;
 $('#lab-load-status').textContent='Loading saved laboratory results…';
 if(!lab.data)$('#lab-content').hidden=true;
 try{
  const data=await context.api(`/api/datasets/${id}/laboratory`);
  if(request!==lab.request||context.getDataset()?.id!==id)return;
  accept(data);
 }catch(error){if(request===lab.request)$('#lab-load-status').textContent=error.message;}
}
export function laboratoryDatasetChanged(){lab.processingRevision=null;}
export function initializeLaboratory(options){
 context=options;
 $('#lab-entry-form').addEventListener('submit',saveEntry);
 $('#lab-entry-form').addEventListener('input',()=>{lab.formDirty=true;updateEntryControls();});
 $('#lab-entry-form').addEventListener('change',()=>{lab.formDirty=true;updateEntryControls();});
 $('#lab-cancel-edit').addEventListener('click',clearEntry);
 $('#lab-table-body').addEventListener('click',event=>{
  const edit=event.target.closest('[data-lab-edit]'),remove=event.target.closest('[data-lab-delete]');if(edit)editEntry(edit.dataset.labEdit);if(remove)removeEntry(remove.dataset.labDelete);
 });
 $('#lab-import-form').addEventListener('submit',previewImport);
 for(const selector of ['#lab-import-file','#lab-import-origin','#lab-use-current-log'])$(selector).addEventListener('change',resetImport);
 $('#lab-confirm-import').addEventListener('click',confirmImport);$('#lab-discard-import').addEventListener('click',resetImport);
 $('#lab-download-template').addEventListener('click',()=>download('labtemplate'));
 $('#lab-export-assays').addEventListener('click',()=>download('assays'));$('#lab-export-pairs').addEventListener('click',()=>download('pairs'));
 $('#lab-refresh').addEventListener('click',()=>openLaboratory(true));
 $('#lab-settings-form').addEventListener('input',()=>lab.settingsDirty=true);
 $('#lab-settings-form').addEventListener('change',()=>lab.settingsDirty=true);
 $('#lab-settings-form').addEventListener('submit',async event=>{
  event.preventDefault();if(!event.currentTarget.reportValidity())return;
  const data=await change({operation:'settings',settings:{depth_reference:$('#lab-depth-reference').value,point_tolerance_m:Number($('#lab-tolerance').value),exclude_flagged:$('#lab-exclude-flagged').checked}});
  if(data){accept(data,true);context.toast('Depth matching updated.');}
 });
 for(const selector of ['#lab-search','#lab-filter'])$(selector).addEventListener('input',()=>{lab.page=0;renderTable();});
 $('#lab-previous').addEventListener('click',()=>{lab.page--;renderTable();});$('#lab-next').addEventListener('click',()=>{lab.page++;renderTable();});
 window.addEventListener('beforeunload',event=>{if(lab.formDirty||lab.settingsDirty||lab.importPreview){event.preventDefault();event.returnValue='';}});
}
