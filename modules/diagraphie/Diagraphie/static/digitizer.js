const $=selector=>document.querySelector(selector);
const keys=['K_pct','U_ppm','Th_ppm'];
const labels={K_pct:'Potassium K (%)',U_ppm:'Uranium U (ppm)',Th_ppm:'Thorium Th (ppm)'};
const colors={K_pct:'#578bad',U_ppm:'#5a9269',Th_ppm:'#c37c64'};
let context,file,image,canvas,depth,tracks,active,action,pixels;
const blankTrack=()=>({left_px:null,right_px:null,left_value:null,right_value:null,points:[]});
const finite=value=>typeof value==='number'&&Number.isFinite(value);
const message=text=>$('#digitizer-status').textContent=text;

function draw(){
 const ctx=canvas.getContext('2d');ctx.clearRect(0,0,canvas.width,canvas.height);ctx.drawImage(image,0,0,canvas.width,canvas.height);
 ctx.lineWidth=Math.max(1,canvas.width/700);ctx.font=`${Math.max(12,canvas.width/75)}px Arial`;
 ctx.setLineDash([8,5]);ctx.strokeStyle='#cc6c38';
 for(const [key,label] of [['top_px','Top'],['bottom_px','Bottom']])if(finite(depth[key])){ctx.beginPath();ctx.moveTo(0,depth[key]);ctx.lineTo(canvas.width,depth[key]);ctx.stroke();ctx.fillStyle='#a34d24';ctx.fillText(label,8,Math.max(16,depth[key]-8));}
 const track=tracks[active];ctx.strokeStyle=colors[active];
 for(const key of ['left_px','right_px'])if(finite(track[key])){ctx.beginPath();ctx.moveTo(track[key],0);ctx.lineTo(track[key],canvas.height);ctx.stroke();}
 ctx.setLineDash([]);
 for(const key of keys){
  const points=[...tracks[key].points].sort((a,b)=>a[1]-b[1]);ctx.strokeStyle=colors[key];ctx.fillStyle=colors[key];ctx.lineWidth=canvas.width/450;
  ctx.beginPath();points.forEach(([x,y],index)=>index?ctx.lineTo(x,y):ctx.moveTo(x,y));ctx.stroke();
  for(const [x,y] of points){ctx.beginPath();ctx.arc(x,y,Math.max(2,canvas.width/300),0,Math.PI*2);ctx.fill();}
 }
 $('#digitizer-point-count').textContent=keys.map(key=>`${key.split('_')[0]}: ${tracks[key].points.length} points`).join(' · ');
 preview();
}

function readControls(){
 depth.top_m=$('#digitizer-depth-top').value===''?null:Number($('#digitizer-depth-top').value);
 depth.bottom_m=$('#digitizer-depth-bottom').value===''?null:Number($('#digitizer-depth-bottom').value);
 tracks[active].left_value=$('#digitizer-value-left').value===''?null:Number($('#digitizer-value-left').value);
 tracks[active].right_value=$('#digitizer-value-right').value===''?null:Number($('#digitizer-value-right').value);
}
function selectTrack(key){
 readControls();active=key;
 $('#digitizer-value-left').value=tracks[key].left_value??'';$('#digitizer-value-right').value=tracks[key].right_value??'';
 $('#digitizer-curve-label').textContent=labels[key];action='point';draw();message('Calibrate this track, then click trace points or use assisted tracing.');
}
function calibrated(track){
 return ['top_px','bottom_px','top_m','bottom_m'].every(key=>finite(depth[key]))&&depth.bottom_px>depth.top_px&&depth.bottom_m>depth.top_m&&
  ['left_px','right_px','left_value','right_value'].every(key=>finite(track[key]))&&track.right_px>track.left_px&&track.right_value>track.left_value;
}
function extracted(){
 readControls();
 const series={};
 for(const key of keys){
  const track=tracks[key];if(!calibrated(track)||track.points.length<2)throw Error('Calibrate depth and all three value axes; trace at least two points on each curve.');
  const unique=new Map();
  for(const [x,y] of track.points)unique.set(y,{depth:depth.top_m+(y-depth.top_px)/(depth.bottom_px-depth.top_px)*(depth.bottom_m-depth.top_m),value:track.left_value+(x-track.left_px)/(track.right_px-track.left_px)*(track.right_value-track.left_value)});
  series[key]=[...unique.values()].sort((a,b)=>a.depth-b.depth);
  if(series[key].length<2)throw Error('Each curve needs trace points at different depths.');
 }
 const from=Math.max(...keys.map(key=>series[key][0].depth)),to=Math.min(...keys.map(key=>series[key].at(-1).depth));
 const step=Number($('#digitizer-step').value);
 if(!finite(step)||step<=0||to<=from||Math.ceil((to-from)/step)>19999)throw Error('Choose a positive sampling step and overlapping trace depths (maximum 20,000 readings).');
 const interpolate=(points,value)=>{
  const end=points.findIndex(point=>point.depth>=value-1e-9);if(end<=0)return points[0].value;
  const a=points[end-1],b=points[end];return a.value+(b.value-a.value)*(value-a.depth)/(b.depth-a.depth);
 };
 const rows=[];
 for(let i=0;from+i*step<=to+1e-9;i++){
  const d=Math.min(to,from+i*step);rows.push({depth_m:d,...Object.fromEntries(keys.map(key=>[key,interpolate(series[key],d)]))});
 }
 if(rows.length<2)throw Error('Reduce the sampling step to extract at least two readings.');
 return rows;
}
function preview(){
 try{
  const rows=extracted();$('#digitizer-review').innerHTML=`<p><strong>${rows.length} extracted readings</strong> · ${rows[0].depth_m.toFixed(2)}–${rows.at(-1).depth_m.toFixed(2)} m</p><div class="digitizer-table"><table><thead><tr><th>Depth (m)</th><th>K (%)</th><th>U (ppm)</th><th>Th (ppm)</th></tr></thead><tbody>${rows.slice(0,8).map(row=>`<tr>${['depth_m',...keys].map(key=>`<td>${row[key].toFixed(3)}</td>`).join('')}</tr>`).join('')}</tbody></table></div><small>Preview: first ${Math.min(rows.length,8)} rows. Values are interpolated between traced points, without extrapolating outside their common depth range.</small>`;
  $('#digitizer-use').disabled=!$('#digitizer-confirm').checked;
 }catch(error){$('#digitizer-review').textContent=error.message;$('#digitizer-use').disabled=true;}
}

function autoTrace(seedX,seedY){
 const track=tracks[active];
 if(!calibrated(track))throw Error('Calibrate depth and the selected track axes before assisted tracing.');
 const pixel=(x,y)=>{const i=(Math.round(y)*canvas.width+Math.round(x))*4;return pixels.data.slice(i,i+3);};
 let seed=pixel(seedX,seedY),best=seed.reduce((a,b)=>a+b,0);
 for(let dy=-2;dy<=2;dy++)for(let dx=-2;dx<=2;dx++){
  if(seedX+dx<0||seedX+dx>=canvas.width||seedY+dy<0||seedY+dy>=canvas.height)continue;
  const candidate=pixel(seedX+dx,seedY+dy),sum=candidate.reduce((a,b)=>a+b,0);if(sum<best){best=sum;seed=candidate;}
 }
 if(best>700)throw Error('Click directly on a visible curve line.');
 const left=Math.ceil(track.left_px+2),right=Math.floor(track.right_px-2),top=Math.ceil(depth.top_px+1),bottom=Math.floor(depth.bottom_px-1);
 const stride=Math.max(1,Math.floor((bottom-top)/700)),points=[];
 for(const direction of [-1,1]){
  let previous=seedX;
  for(let y=Math.round(seedY);y>=top&&y<=bottom;y+=direction*stride){
   let chosen=null,cost=Infinity;
   for(let x=left;x<=right;x++){
    const rgb=pixel(x,y),distance=Math.hypot(rgb[0]-seed[0],rgb[1]-seed[1],rgb[2]-seed[2])/442;
    if(distance>.42||rgb.reduce((a,b)=>a+b,0)>720)continue;
    const score=distance*3+Math.abs(x-previous)/Math.max(1,right-left)*.8;
    if(score<cost){cost=score;chosen=x;}
   }
   if(chosen!==null){points.push([chosen,y]);previous=chosen;}
  }
 }
 track.points=[...new Map(points.map(point=>[point[1],point])).values()].sort((a,b)=>a[1]-b[1]);
 message(`Assisted ${active.split('_')[0]} trace: ${track.points.length} points. Inspect it carefully: grid lines or labels can attract the trace. Clear it and pick points manually where needed.`);
}

export async function openDigitizer(selectedFile,options){
 context=options;file=selectedFile;active='K_pct';action='point';tracks=Object.fromEntries(keys.map(key=>[key,blankTrack()]));depth={top_px:null,bottom_px:null,top_m:0,bottom_m:null};
 const url=URL.createObjectURL(file);image=new Image();image.src=url;
 try{await image.decode();}catch{URL.revokeObjectURL(url);throw Error('This plot image could not be read.');}
 URL.revokeObjectURL(url);
 const dialog=$('#image-digitizer-dialog');
 dialog.innerHTML=`<div class="digitizer-heading"><div><span class="eyebrow">IMAGE → MEASUREMENTS</span><h2 id="digitizer-heading">Digitize K / U / Th</h2><p>${options.esc(file.name)}</p></div><button type="button" class="icon-button" id="digitizer-close" aria-label="Close digitizer">×</button></div><p class="digitizer-help">Use axis values in metres, K %, U ppm and Th ppm. If the original plot uses feet or other concentration units, enter converted calibration values. Trace a single curve in each track.</p><div class="digitizer-layout"><div class="digitizer-controls"><fieldset><legend>1 · Depth axis</legend><div class="field-row"><label>Top depth (m)<input id="digitizer-depth-top" type="number" step="any" value="0"></label><label>Bottom depth (m)<input id="digitizer-depth-bottom" type="number" step="any"></label></div><div class="digitizer-buttons"><button type="button" data-pick="top_px">Pick top on image</button><button type="button" data-pick="bottom_px">Pick bottom</button></div></fieldset><fieldset><legend>2 · Calibrate and trace each curve</legend><label>Track<select id="digitizer-curve">${keys.map(key=>`<option value="${key}">${labels[key]}</option>`).join('')}</select></label><strong id="digitizer-curve-label">${labels[active]}</strong><div class="field-row"><label>Left axis value<input id="digitizer-value-left" type="number" step="any"></label><label>Right axis value<input id="digitizer-value-right" type="number" step="any"></label></div><div class="digitizer-buttons"><button type="button" data-pick="left_px">Pick left edge</button><button type="button" data-pick="right_px">Pick right edge</button><button type="button" data-pick="point">Pick trace points</button><button type="button" data-pick="auto">Assisted trace</button><button type="button" id="digitizer-undo">Undo point</button><button type="button" id="digitizer-clear">Clear track</button></div><p id="digitizer-point-count"></p></fieldset><fieldset><legend>3 · Review extracted readings</legend><label>Sampling step (m)<input id="digitizer-step" type="number" min="0.0001" step="any" value="0.1"></label><div id="digitizer-review"></div><label class="digitizer-check"><input id="digitizer-confirm" type="checkbox">I reviewed the axes, units, traces and extracted readings.</label><button type="button" class="button primary full" id="digitizer-use" disabled>Use extracted measurements</button></fieldset></div><div class="digitizer-image-pane"><p id="digitizer-status" role="status">Set the depth values, then pick the top and bottom positions on the image.</p><div class="digitizer-canvas-scroll"><canvas id="digitizer-canvas" aria-label="Plot image with calibrated axes and digitized traces"></canvas></div></div></div>`;
 canvas=$('#digitizer-canvas');const scale=Math.min(1,2200/image.naturalWidth,3000/image.naturalHeight);canvas.width=Math.round(image.naturalWidth*scale);canvas.height=Math.round(image.naturalHeight*scale);
 depth.image_width=canvas.width;depth.image_height=canvas.height;
 canvas.getContext('2d').drawImage(image,0,0,canvas.width,canvas.height);pixels=canvas.getContext('2d').getImageData(0,0,canvas.width,canvas.height);
 $('#digitizer-close').onclick=()=>dialog.close();
 $('#digitizer-curve').onchange=event=>selectTrack(event.target.value);
 for(const button of dialog.querySelectorAll('[data-pick]'))button.onclick=()=>{readControls();action=button.dataset.pick;message(action==='auto'?'Click directly on the selected curve to start an assisted trace.':action==='point'?'Click points along the selected curve.':'Click the '+action.replace('_px','')+' calibration position on the image.');};
 canvas.onclick=event=>{
  try{
   readControls();const rect=canvas.getBoundingClientRect(),x=(event.clientX-rect.left)*canvas.width/rect.width,y=(event.clientY-rect.top)*canvas.height/rect.height;
   $('#digitizer-confirm').checked=false;
   if(action==='top_px'||action==='bottom_px')depth[action]=y;
   else if(action==='left_px'||action==='right_px')tracks[active][action]=x;
   else{
    if(!calibrated(tracks[active]))throw Error('Calibrate depth and this value axis first.');
    if(x<tracks[active].left_px||x>tracks[active].right_px||y<depth.top_px||y>depth.bottom_px)throw Error('Pick a point inside the calibrated track.');
    if(action==='auto')autoTrace(x,y);else tracks[active].points.push([x,y]);
   }
   draw();
  }catch(error){message(error.message);}
 };
 for(const input of dialog.querySelectorAll('input'))input.oninput=()=>{if(input.id!=='digitizer-confirm')$('#digitizer-confirm').checked=false;readControls();preview();};
 $('#digitizer-undo').onclick=()=>{$('#digitizer-confirm').checked=false;tracks[active].points.pop();draw();};$('#digitizer-clear').onclick=()=>{$('#digitizer-confirm').checked=false;tracks[active].points=[];draw();};
 $('#digitizer-use').onclick=async()=>{
  try{
   if(!$('#digitizer-confirm').checked)return;
   const rows=extracted(),csv=['depth_m,K_pct,U_ppm,Th_ppm',...rows.map(row=>['depth_m',...keys].map(key=>Number(row[key].toFixed(8))).join(','))].join('\n');
   $('#digitizer-use').disabled=true;
   await context.onDigitized({file,csv,calibration:{depth,tracks}});dialog.close();
  }catch(error){message(error.message);$('#digitizer-use').disabled=false;}
 };
 dialog.showModal();draw();
}
