import {openDigitizer} from '/digitizer.js';
const $=selector=>document.querySelector(selector);
let context;
const pending=[];
export const isPlotImage=file=>/\.(png|jpe?g|webp)$/i.test(file.name);

function render(){
 $('#pending-plot-images').innerHTML=pending.map((item,index)=>`<article class="plot-image-item"><img src="${item.url}" alt="${context.esc(item.file.name)}"><div><strong>${context.esc(item.file.name)}</strong><small>${(item.file.size/1024/1024).toFixed(2)} MB</small></div><div class="plot-image-actions"><button type="button" class="button secondary" data-digitize="${index}">Digitize K / U / Th</button><button type="button" class="text-button" data-remove-plot="${index}">Remove</button></div></article>`).join('');
}
export function queuePlotImages(files){
 if(pending.length+files.length>8)throw Error('Choose at most eight plot images.');
 for(const file of files)if(!isPlotImage(file)||file.size>10*1024*1024)throw Error('Choose PNG, JPEG or WebP images smaller than 10 MB each.');
 for(const file of files)pending.push({file,url:URL.createObjectURL(file)});
 render();
}
async function attach(dataset,file){
 const image=await context.api(`/api/datasets/${dataset.id}/images?filename=${encodeURIComponent(file.name)}`,{method:'POST',body:file});
 dataset.plot_images=[...(dataset.plot_images||[]),image];return image;
}
export async function attachPendingPlots(dataset){
 while(pending.length){const item=pending[0];await attach(dataset,item.file);pending.shift();URL.revokeObjectURL(item.url);}
 render();return dataset;
}
export async function attachReportImages(files){
 const dataset=context.getDataset();if(!dataset)throw Error('Import measurements first.');
 if((dataset.plot_images?.length||0)+files.length>8)throw Error('Attach at most eight images per acquisition.');
 for(const file of files)await attach(dataset,file);
 return dataset;
}
export function initializeIntake(options){
 context=options;
 $('#choose-plot-images').onclick=()=>$('#plot-image-input').click();
 $('#plot-image-input').onchange=event=>{try{queuePlotImages([...event.target.files]);}catch(error){context.toast(error.message,true);}event.target.value='';};
 $('#pending-plot-images').onclick=async event=>{
  const remove=event.target.closest('[data-remove-plot]'),digitize=event.target.closest('[data-digitize]');
  if(remove){const [item]=pending.splice(Number(remove.dataset.removePlot),1);URL.revokeObjectURL(item.url);render();}
  if(digitize){
   try{await openDigitizer(pending[Number(digitize.dataset.digitize)].file,{esc:context.esc,onDigitized:async({file,csv,calibration})=>{
    const result=await context.busy('Creating an acquisition from the reviewed image traces…',async()=>{
     const filename=file.name.replace(/\.[^.]+$/,'')+'_digitized.csv';
     const dataset=await context.api('/api/upload?filename='+encodeURIComponent(filename),{method:'POST',body:new Blob([csv],{type:'text/csv'})});
     const source=await attach(dataset,file);
     for(const item of pending)if(item.file!==file)await attach(dataset,item.file);
     await context.api(`/api/datasets/${dataset.id}/digitization`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...calibration,image_id:source.id})});
     const saved=await context.api('/api/datasets/'+dataset.id);
     for(const item of pending)URL.revokeObjectURL(item.url);pending.length=0;render();context.acceptDataset(saved,true);return saved;
    });
    if(!result)throw Error('The digitized acquisition was not saved. Check the error message and retry.');
   }});}catch(error){context.toast(error.message,true);}
  }
 };
}
