// Reconstruct session incidents from persisted measurements, not only the latest reading.
function collectIncidents(rows) {
  const incidents=[], active=new Map(), rank={info:0,warning:1,critical:2};
  for(const p of rows) {
    const scope=JSON.stringify([p.machine_id,p.borehole_id]);
    const current=new Set();
    for(const a of p.alerts||[]) {
      const key=JSON.stringify([scope,a.code]); current.add(key);
      let incident=active.get(key);
      if(!incident) {
        incident={...a,scope,borehole:p.borehole_id,first:p.depth_from,last:p.depth_to,state:'Active'};
        incidents.push(incident);active.set(key,incident);
      }
      if((rank[a.severity]??0)>(rank[incident.severity]??0)) incident.severity=a.severity;
      incident.last=p.depth_to;incident.state='Active';
    }
    for(const [key,a] of active) {
      if(a.scope===scope&&!current.has(key)) {
        if((p.quality_flags||[]).length) a.state='Evidence unavailable';
        else {a.state='Recovered';active.delete(key);}
      }
    }
    for(const e of p.geological_events||[]) incidents.push({...e,borehole:p.borehole_id,first:e.boundary_depth,last:e.confirmation_depth,severity:'info',state:'Target reached'});
  }
  return incidents.sort((a,b)=>(rank[b.severity]??0)-(rank[a.severity]??0));
}
function renderIncidents(rows) {
  const incidents=collectIncidents(rows),critical=incidents.filter(a=>a.severity==='critical');
  $('critical-retained').hidden=!critical.length;
  $('critical-retained').textContent=critical.length?`${critical.length} critical incident(s) recorded this session — review required, even if readings recover.`:'';
  $('alerts').replaceChildren(...(incidents.length?incidents.map(a=>{
    const n=el('li',`${a.severity.toUpperCase()} • ${a.borehole} • ${fmt(a.first)}–${fmt(a.last)} m • ${a.state} • ${a.message}`);
    n.className='incident '+a.severity;return n;
  }):[el('li','None')]));
  const recommendations=new Map();
  for(const p of rows) for(const a of p.recommendations||[]) recommendations.set(a.strategy+'|'+a.message,a.message);
  list('maintenance',[...recommendations.values()]);
  $('endpoint').textContent=rows.flatMap(x=>x.geological_events||[]).at(-1)?.message||'';
}

const $=id=>document.getElementById(id);let activeSession=null;let defs=[],history=[],last=0,lastSeen=0,connection='Connecting',runState='starting';const fmt=x=>typeof x==='number'?Number(x.toFixed(2)).toString():'—';function el(tag,text){const n=document.createElement(tag);n.textContent=text;return n}function list(id,items){$(id).replaceChildren(...(items.length?items:['None']).map(x=>el('li',x)))}function chart(id,rows,get){const c=$(id),g=c.getContext('2d'),w=c.width,h=c.height;g.clearRect(0,0,w,h);let v=rows.map(get),valid=v.filter(Number.isFinite);if(!valid.length)return;let lo=Math.min(...valid),hi=Math.max(...valid);if(lo===hi){lo-=1;hi+=1}g.strokeStyle='#d7e3da';g.fillStyle='#52655c';g.font='12px system-ui';for(let i=0;i<5;i++){let y=15+i*(h-40)/4;g.beginPath();g.moveTo(55,y);g.lineTo(w-10,y);g.stroke();g.fillText(fmt(hi-i*(hi-lo)/4),2,y+4)}g.strokeStyle='#247b50';g.lineWidth=2;g.beginPath();let started=false;v.forEach((x,i)=>{if(!Number.isFinite(x)){started=false;return}let px=55+i*(w-70)/Math.max(1,v.length-1),py=15+(hi-x)/(hi-lo)*(h-40);started?g.lineTo(px,py):g.moveTo(px,py);started=true});g.stroke();g.fillText(fmt(rows[0].depth_from)+' m',55,h-5);g.fillText(fmt(rows.at(-1).depth_to)+' m',w-65,h-5)}function render(){let all=history.filter(x=>x.session_id===activeSession);let p=all.at(-1);renderIncidents(all);if(!p){$("machine").textContent="Waiting";$("geostatus").textContent="Waiting";$("endpoint").textContent="";$("metrics").replaceChildren();$("rows").replaceChildren();$("location").textContent="Waiting for measurements";return}let rows=all.filter(x=>x.borehole_id===p.borehole_id);$("machine").textContent=p.machine_status;$("geostatus").textContent=p.geological_status;extraKeys.forEach(k=>chart("chart_"+k,rows,x=>x.parameters[k]));profile(rows);$('location').textContent=p.borehole_id+' • '+p.depth_from+'–'+p.depth_to+' m';$('metrics').replaceChildren(...defs.map(d=>{let n=el('div','');n.className='metric';n.append(el('small',d.label),el('strong',fmt(p.parameters[d.id])),el('small',d.unit));return n}));let l=p.results.lithology||{},a=p.results.anomaly||{};$('geo').textContent=(l.status||'unavailable')+' • '+(l.candidates||[]).join(' / ');$('anomaly').textContent=a.status==='available'?(a.anomalous?'Unusual behavior':'No anomaly flagged')+' • score '+fmt(a.score)+' • '+(a.abnormal_parameters||[]).join(', '):'Unavailable';chart('trend',rows,x=>x.parameters[$('sensor').value]);chart('hardness',rows,x=>x.results.hardness?.ucs_mpa);$('rows').replaceChildren(...rows.slice(-30).reverse().map(x=>{let tr=el('tr','');[x.depth_from+'–'+x.depth_to,fmt(x.results.hardness?.ucs_mpa),(x.results.lithology?.candidates||[]).join(' / '),x.results.lithology?.status||'—'].forEach(v=>tr.append(el('td',v)));return tr}))}function ingest(p){if(history.some(x=>x.seq===p.seq))return;last=Math.max(last,p.seq);lastSeen=Date.now();history.push(p);history.sort((a,b)=>a.seq-b.seq);render()}async function recover(){let cursor=0;while(true){let r=await fetch('/api/history?limit=1000&after='+cursor);if(!r.ok)return;let batch=await r.json();batch.forEach(ingest);if(batch.length<1000)return;cursor=batch.at(-1).seq}}function connect(){let ws=new WebSocket((location.protocol==='https:'?'wss:':'ws:')+'//'+location.host+'/ws');ws.onopen=()=>{connection='Connected';recover()};ws.onmessage=e=>{let m=JSON.parse(e.data);if(m.type==='measurement'){if(m.data.seq>last+1)recover();else ingest(m.data)}else {runState=m.data.status;activeSession=m.data.session_id;render()}};ws.onclose=()=>{connection='Disconnected';setTimeout(connect,1500)};ws.onerror=()=>ws.close()}$('sensor').onchange=render;async function start(){await setup();defs=await(await fetch('/api/parameters')).json();$('sensor').replaceChildren(...defs.map(d=>{let o=el('option',d.label);o.value=d.id;return o}));await recover();connect();setInterval(async()=>{try{let s=await(await fetch('/api/status')).json();runState=s.status;activeSession=s.session_id;render();let events=await(await fetch('/api/alerts'+(activeSession?'?session_id='+activeSession:''))).json();list('events',events.slice().reverse().map(e=>e.borehole_id+' • '+e.depth+' m • '+e.code+' • '+(e.state||e.message)))}catch{}$('state').textContent=connection+' / '+runState+(runState==='running'&&lastSeen&&Date.now()-lastSeen>5000?' / stale':'')},1000)}const extraKeys=['penetration_rate','torque','injection_pressure','vibration','fluid_return'];
function profile(rows){let c=$('profile'),g=c.getContext('2d');g.clearRect(0,0,c.width,c.height);let max=Math.max(...rows.map(r=>r.depth_to),.5),colors={'Calcaire':'#aab4c3','Phosphate meuble':'#e8b94f','Marne':'#55a9ce','Silex':'#e87575','Argile':'#9a806b','Calcaire marneux':'#8e9cb0','Phosphate induré (calcaire phosphaté)':'#c58c40'};g.font='13px system-ui';for(let r of rows){let l=r.results.lithology||{},name=l.status==='available'?l.candidates[0]:l.status==='ambiguous'?'Ambiguous':'Unknown',y=r.depth_from/max*480,h=(r.depth_to-r.depth_from)/max*480;g.fillStyle=colors[name]||'#657383';g.fillRect(70,y,120,h);if(h>12){g.fillStyle='#263b30';g.fillText(name,200,y+12)}}for(let i=0;i<=5;i++){g.fillStyle='#263b30';g.fillText(fmt(max*i/5)+' m',5,Math.min(490,10+i*96))}}
async function command(path,body){try{let r=await fetch('/api/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{})});let v=await r.json();if(!r.ok)throw Error(JSON.stringify(v.detail));$('command').textContent='Command accepted';if('session_id'in v){activeSession=v.session_id;render()}}catch(e){$('command').textContent=e.message}}
async function setup(){let holes=await(await fetch('/api/boreholes')).json();$('hole').replaceChildren(...holes.map(h=>{let o=el('option',h.id);o.value=h.id;return o}));$('summary').replaceChildren(...holes.map(h=>el('p',h.id+' • '+h.depth+' m • '+h.measurements+' source intervals')));for(let k of extraKeys){let n=el('section','');n.className='panel';let c=el('canvas','');c.id='chart_'+k;c.width=600;c.height=240;n.append(el('h2',k),c);$('extra').append(n)}$('start').onclick=()=>command('replay/start',{borehole_id:$('hole').value,delay:Number($('speed').value)});for(let k of ['pause','resume','reset'])$(k).onclick=()=>command('replay/'+k);$('inject').onclick=()=>command('simulation/fault',{scenario:$('fault').value,duration:Number($('duration').value)})}
start().catch(e=>$('state').textContent=e.message);