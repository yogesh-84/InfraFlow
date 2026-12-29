'use strict';
const $ = id => document.getElementById(id);
const el = (tag, text, cls) => { const e=document.createElement(tag); if(text!==undefined) e.textContent=text; if(cls) e.className=cls; return e; };
const ms = val => Number.isFinite(val) ? `${val.toFixed(1)} ms` : '—';
const stamp = val => new Date(val).toLocaleTimeString();
const stateClass = state => state==='operational' ? 'good' : state==='degraded' || state==='starting' || state==='stale' ? 'warn' : 'bad';
const stateNames = {operational:'Operational',degraded:'Degraded',unavailable:'Unavailable',starting:'Starting',stale:'Stale data'};
const policies = {'round-robin':'Round robin',weighted:'Weighted', 'least-connections':'Least connections'};
const description = {operational:'Proxy and all backends responding',degraded:'Proxy up; backend check failed',unavailable:'Proxy health check failed',starting:'Collecting first sample',stale:'No recent monitoring data'};
function setText(id,text,cls){const e=$(id);e.textContent=text;if(cls!==undefined)e.className=cls;}
function row(values){const tr=el('tr');for(const v of values){const td=el('td');if(v instanceof Node)td.append(v);else td.textContent=v;tr.append(td);}return tr;}
function render(data){
 const state=data.state;
 setText('state',stateNames[state]||state,stateClass(state));setText('state-desc',description[state]||'');
 setText('connection',state==='stale'?'Stale sample':'Monitor connected',`pill ${state==='stale'?'warn':'good'}`);
 if(!data.timestamp)return;
 setText('updated',`Last checked ${stamp(data.timestamp)} · every ${data.interval_seconds}s`);
 setText('healthy',`${data.healthy_count} / ${data.total_backends}`);
 setText('latency',data.proxy.healthy?ms(data.proxy.latency_ms):'—');
 setText('algorithm',policies[data.algorithm]||data.algorithm);
 $('proxy').className=`node ${data.proxy.healthy?'good':'bad'}`;
 setText('proxy-health',data.proxy.healthy?`Responding via ${data.proxy.response_backend}`:'Not responding');
 $('backend-nodes').replaceChildren(...data.backends.map(b=>{const node=el('div',undefined,`node ${b.healthy?'good':'bad'}`);node.append(el('strong',b.name),el('span',b.healthy?'Online':'Offline'));return node;}));
 $('backend-table').replaceChildren(...data.backends.map(b=>row([b.name,el('span',b.healthy?'Healthy':'Down',b.healthy?'good':'bad'),b.http_status??'—',ms(b.latency_ms)])));
 const r=data.metrics;
 const metric=(label,val)=>{const box=el('div');const title=el('div',undefined,'metric-label');title.append(el('span',label),el('strong',Number.isFinite(val)?`${val.toFixed(1)}%`:'—'));const bar=el('progress');bar.max=100;bar.value=Number.isFinite(val)?val:0;bar.setAttribute('aria-label',label);box.append(title,bar);return box;};
 const rate=v=>Number.isFinite(v)?`${(v/1024).toFixed(1)} KiB/s`:'—';
 const network=el('div',undefined,'network');network.append(el('span',`Receive ${rate(r.rx_bytes_per_sec)}`),el('span',`Transmit ${rate(r.tx_bytes_per_sec)}`));
 $('resources').replaceChildren(metric('CPU',r.cpu_pct),metric('Memory',r.memory_pct),metric('Root filesystem',r.disk_pct),network);
 setText('scope',r.scope);
 $('history').replaceChildren(...data.history.map(h=>{const cell=el('div',undefined,`sample ${h.proxy_ms===null?'bad':h.healthy_count===data.total_backends?'good':'warn'}`);cell.title=`${stamp(h.time)} · ${h.healthy_count}/${data.total_backends} healthy · ${ms(h.proxy_ms)}`;cell.setAttribute('aria-label',cell.title);return cell;}));
 $('events').replaceChildren(...data.events.map(e=>row([stamp(e.time),e.service,el('span',e.state,e.state==='UP'?'good':'bad'),e.detail])));
}
let pending=false;
async function refresh(){if(pending)return;pending=true;$('refresh').disabled=true;try{const res=await fetch('/api/status',{cache:'no-store',signal:AbortSignal.timeout(4000)});if(!res.ok)throw Error(`HTTP ${res.status}`);render(await res.json());}catch(error){setText('connection','Monitor disconnected','pill bad');setText('state','Disconnected','bad');setText('state-desc','Cannot reach monitoring API; previous measurements may be stale.');}finally{pending=false;$('refresh').disabled=false;}}
$('refresh').addEventListener('click',refresh);refresh();setInterval(refresh,3000);
