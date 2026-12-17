import {initializeTargetTracks,renderTargetTracks,resetTargetTracks} from '/target-tracks.js';
const $=selector=>document.querySelector(selector);
let context;
const state={id:null,data:null,reload:true,request:0,loading:false,optionsDirty:false};
const endpoint=id=>`/api/datasets/${id}/prediction`;
const current=()=>Boolean(state.data?.application&&!state.data.stale&&state.data.processing_revision===context.getDataset().history.length);
const format=value=>value==null?'—':Number(value).toLocaleString('fr-FR',{maximumFractionDigits:3});

function render(){
 const dataset=context.getDataset();if(!dataset)return;
 const data=state.data,model=data?.trained_model,application=current()?data.application:null;
 const test=model?.test_metrics,rock=model?.lithology_model?.test_metrics;
 $('#prediction-model-info').textContent=model?`Modèle ${model.id.slice(0,8)} (${model.source_log_ids.join(', ')}) · K/U/Th → lithologie${rock?.accuracy!=null?' ('+format(rock.accuracy*100)+' % au test)':''} ; U → P₂O₅ (MAE ${format(test.mae)} points, R² ${format(test.r2)}).${model.origin==='synthetic'?' Modèle entraîné sur des données simulées.':''}`:'Modèle indisponible : préparez le modèle entraîné sur le serveur pour afficher les prédictions.';
 const guidance=state.loading?'Calcul des prédictions avec le modèle déjà entraîné…':!model?'Le modèle de référence est indisponible.':data?.stale?'Les mesures ont changé : les prédictions doivent être actualisées.':'Le nouveau levé utilise directement le modèle entraîné, sans réimporter le classeur.';
 renderTargetTracks(application,model,guidance,data?.application?.options.threshold_pct??5);
 $('#prediction-run').disabled=state.loading||!model||!data;
 $('#prediction-run').textContent=state.loading?'Calcul en cours…':'Recalculer les prédictions';
 $('#prediction-options-note').textContent=state.optionsDirty?'Options modifiées : recalculez pour les appliquer aux prédictions.':'';
 $('#prediction-exclude').disabled=state.loading;$('#prediction-extrapolate').disabled=state.loading;
 context.onPredictionChange?.();
}

function accept(data){
 state.data=data;state.reload=false;state.optionsDirty=false;
 $('#prediction-exclude').checked=data.application?.options.exclude_flagged??true;
 $('#prediction-extrapolate').checked=data.application?.options.allow_extrapolation??false;
 render();
}

async function predict(){
 if(!state.data?.trained_model||state.loading)return;
 if(!$('#target-tracks-threshold').reportValidity())return;
 const id=state.id,request=++state.request,model=state.data.trained_model;
 const body={expected_revision:state.data.revision,expected_processing_revision:state.data.processing_revision,model_id:model.id,
             threshold_pct:Number($('#target-tracks-threshold').value),exclude_flagged:$('#prediction-exclude').checked,
             allow_extrapolation:$('#prediction-extrapolate').checked};
 state.loading=true;render();
 try{
  const data=await context.busy('Prédiction de la lithologie et du P₂O₅ sur le nouveau levé…',()=>context.api(endpoint(id),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}));
  if(data&&request===state.request&&context.getDataset().id===id)accept(data);
 }finally{if(request===state.request){state.loading=false;render();}}
}

export async function openPhosphate(force=false){
 const dataset=context.getDataset();if(!dataset)return;
 if(state.id!==dataset.id){state.id=dataset.id;state.data=null;state.reload=true;state.optionsDirty=false;state.loading=false;$('#prediction-options').reset();}
 // Fetch on each opening so applied corrections refresh the predictions.
 const request=++state.request,id=dataset.id;
 render();$('#phosphate-load-status').textContent='Ouverture des prédictions et du modèle entraîné…';
 try{
  const data=await context.api(endpoint(id));
  if(request!==state.request||context.getDataset().id!==id)return;
  accept(data);$('#phosphate-load-status').textContent='';
  if(data.model_available&&(!data.application||data.stale))await predict();
 }catch(error){if(request===state.request)$('#phosphate-load-status').textContent=error.message;}
}

// Freshness as the Prédictions tab last saw it; null when it has not loaded this dataset.
export function predictionsCurrent(){return state.data&&!state.reload&&state.id===context.getDataset()?.id?current():null;}

export function selectedPhosphate(sample){
 if(state.reload||state.loading||state.id!==context.getDataset()?.id||!current())return null;
 return state.data.application.rows.find(row=>row.sample===sample)||null;
}

export function phosphateDatasetChanged(){state.reload=true;state.request++;state.loading=false;resetTargetTracks();context.onPredictionChange?.();}

export function initializePhosphate(options){
 context=options;
 initializeTargetTracks(options);
 $('#prediction-options').addEventListener('submit',event=>{event.preventDefault();predict();});
 for(const id of ['#prediction-exclude','#prediction-extrapolate'])$(id).addEventListener('change',()=>{state.optionsDirty=true;render();});

}
