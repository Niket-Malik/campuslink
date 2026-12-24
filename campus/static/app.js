/*
Purpose: powers the interactive dashboard behavior for the campus portal.
This file adds dialogs, filters, charts, and live status polling so the student and admin pages stay up to date without a page reload.
It is responsible for UI interactivity and polling the portal APIs for live connection data.
*/

'use strict';
document.querySelectorAll('[data-dialog]').forEach(b=>b.addEventListener('click',()=>document.getElementById(b.dataset.dialog).showModal()));
document.querySelectorAll('[data-close]').forEach(b=>b.addEventListener('click',()=>b.closest('dialog').close()));
document.querySelectorAll('[data-confirm]').forEach(f=>f.addEventListener('submit',e=>{if(!confirm(f.dataset.confirm))e.preventDefault();}));
document.querySelectorAll('[data-filter]').forEach(input => {
 const rows = document.getElementById(input.dataset.filter).querySelectorAll('tbody tr');
 const filterRows = () => {
  const query = input.value.toLowerCase();
  rows.forEach(row => { row.hidden = !row.textContent.toLowerCase().includes(query); });
 };
 input.addEventListener('input', filterRows);
 filterRows();
});
document.querySelector('.menu-button')?.addEventListener('click',e=>{const open=document.body.classList.toggle('nav-open');e.currentTarget.setAttribute('aria-expanded',String(open));});
document.querySelector('.password-toggle')?.addEventListener('click',e=>{const input=document.getElementById('password');input.type=input.type==='password'?'text':'password';e.currentTarget.setAttribute('aria-label',input.type==='text'?'Hide password':'Show password');});
const duration=document.querySelector('[data-duration]');
if(duration)setInterval(()=>{duration.textContent=Math.max(0,Math.floor((Date.now()/1000-Number(duration.dataset.duration))/60))+' min';},30000);
async function charts(){
 if(!document.getElementById('usage-chart'))return;
 const status=document.querySelector('.chart-status');
 try{
  const response=await fetch('/api/analytics');if(!response.ok)throw Error('Request failed');const d=await response.json();
  if(!window.Chart)throw Error('Local chart library is unavailable');
  const options={responsive:true,maintainAspectRatio:false,plugins:{legend:{position:'bottom',labels:{usePointStyle:true,boxWidth:7}}},scales:{x:{grid:{display:false}},y:{beginAtZero:true,title:{display:true,text:'MB (decimal)'},grid:{color:'#eef1f6'}}}};
  const draw=(id,labels,sets,unit)=>{const canvas=document.getElementById(id);if(!canvas)return;const opts=structuredClone(options);opts.scales.y.title.text=unit;new Chart(canvas,{type:'bar',data:{labels,datasets:sets},options:opts});};
  draw('usage-chart',d.daily.map(x=>x.day),[{label:'Download',data:d.daily.map(x=>x.download/1e6),backgroundColor:'#5265e9',borderRadius:4},{label:'Upload',data:d.daily.map(x=>x.upload/1e6),backgroundColor:'#39c2cf',borderRadius:4}],'MB (decimal)');
  draw('student-chart',d.students.map(x=>x.username),[{label:'Accounted traffic',data:d.students.map(x=>x.bytes/1e6),backgroundColor:'#5265e9',borderRadius:4}],'MB (decimal)');
  draw('plan-chart',d.plans.map(x=>x.name),[{label:'Assigned students',data:d.plans.map(x=>x.count),backgroundColor:'#39c2cf',borderRadius:4}],'Students');
  const days=[...new Set([...d.sessions,...d.exhaustion].map(x=>x.day))].sort();
  draw('session-chart',days,[{label:'Session starts',data:days.map(day=>d.sessions.find(x=>x.day===day)?.count||0),backgroundColor:'#5265e9'},{label:'Quota events',data:days.map(day=>d.exhaustion.find(x=>x.day===day)?.count||0),backgroundColor:'#f3af4b'}],'Events');
  status.textContent=d.daily.length?'Recorded traffic only · refresh the page for the latest samples.':'No forwarded traffic has been recorded yet. Charts will populate after live client transfers.';
 }catch(error){status.textContent='Analytics unavailable. Sign in again or check the local chart assets.';}
}
charts();

window.addEventListener('DOMContentLoaded',()=>{
 const panel=document.querySelector('[data-live]');if(!panel)return;
 const byId=id=>document.getElementById(id);
 const fmt=n=>n==null?'Unavailable':n.toFixed(2)+' Mbps';
 const bytes=n=>n>=1e9?(n/1e9).toFixed(2)+' GB':(n/1e6).toFixed(2)+' MB';
 const create=(id,unit,names,colors)=>{
  if(!window.Chart)return null;
  return new Chart(byId(id),{
   type:'line',
   data:{labels:[],datasets:names.map((label,i)=>({label,data:[],borderColor:colors[i],backgroundColor:colors[i]+'12',fill:true,tension:.25,pointRadius:0,borderWidth:2,spanGaps:false}))},
   options:{responsive:true,maintainAspectRatio:false,animation:{duration:250},plugins:{legend:{position:'bottom'}},scales:{y:{beginAtZero:true,title:{display:true,text:unit}},x:{ticks:{maxTicksLimit:6},grid:{display:false}}}}
  });
 };
 const speed=create('live-throughput','Measured Mbps',['Download','Upload'],['#5265e9','#39c2cf']);
 const usage=create('live-consumption','Cumulative MB',['Recorded data'],['#5265e9']);
 const append=(chart,at,values)=>{if(!chart)return;chart.data.labels.push(new Date(at*1000).toLocaleTimeString());chart.data.datasets.forEach((s,i)=>s.data.push(values[i]));if(chart.data.labels.length>120){chart.data.labels.shift();chart.data.datasets.forEach(s=>s.data.shift());}chart.update();};
 let stopped=false;
 async function poll(){
  if(stopped)return;
  try{
   const response=await fetch('/api/live',{cache:'no-store'});if(response.status===401){stopped=true;throw Error('Session expired. Reload to sign in.');}if(!response.ok)throw Error('Live measurements unavailable');
   const d=await response.json();const client=d.clients[0];
   byId('live-status').textContent=d.available?'Accounting online':'Gateway unavailable';
   byId('live-status').className='badge '+(d.available?'green':'amber');
   if(panel.dataset.live==='student'&&client){
    byId('live-down').textContent=fmt(client.download_mbps);byId('live-up').textContent=fmt(client.upload_mbps);
    byId('live-used').textContent=bytes(client.consumed);byId('live-left').textContent=bytes(client.remaining);byId('live-progress').value=client.percent;
    byId('live-percent').textContent=client.percent.toFixed(1)+'% used · '+client.status.replaceAll('_',' ')+' · '+client.period+' UTC reset';
    byId('live-status').textContent=client.status.replaceAll('_',' ');
    const warning=byId('live-warning');warning.hidden=!(client.percent>=80||client.status!=='authorized');
    warning.textContent=client.status==='quota_exhausted'?'Data quota reached. Internet access has been blocked automatically.':client.throttled?'Quota reached. Your actual connection is throttled to '+client.throttle_download/1000+' Mbps down / '+client.throttle_upload/1000+' Mbps up.':client.status!=='authorized'?'Connection state: '+client.status.replaceAll('_',' ')+'.':client.percent.toFixed(1)+'% of your data quota has been consumed.';
    append(speed,d.at,[client.download_mbps,client.upload_mbps]);append(usage,d.at,[d.available?client.consumed/1e6:null]);
   }else if(panel.dataset.live==='admin'){
    const target=byId('live-clients');target.replaceChildren();
    if(!d.clients.length){const p=document.createElement('p');p.className='muted';p.textContent='No active student connections.';target.append(p);}
    else {const table=document.createElement('table');const head=table.createTHead().insertRow();['Student','Client','Down / up (measured)','Consumed / remaining','Quota','Status'].forEach(t=>{const th=document.createElement('th');th.textContent=t;head.append(th);});const body=table.createTBody();d.clients.forEach(c=>{const row=body.insertRow();[c.name+' · '+c.username,c.ip,fmt(c.download_mbps)+' / '+fmt(c.upload_mbps),bytes(c.consumed)+' / '+bytes(c.remaining),c.percent.toFixed(1)+'%',c.status.replaceAll('_',' ')].forEach(v=>row.insertCell().textContent=v);});target.append(table);}
    const active=d.clients.filter(c=>c.state==='active');
    const valid=d.available&&active.every(c=>c.download_mbps!=null&&c.upload_mbps!=null);
    append(speed,d.at,valid?[active.reduce((a,c)=>a+c.download_mbps,0),active.reduce((a,c)=>a+c.upload_mbps,0)]:[null,null]);append(usage,d.at,[d.available?d.total/1e6:null]);
   }
  }catch(error){
   const status=byId('live-status');status.textContent=error.message;status.className='badge amber';
   if(stopped){
    const signIn=document.createElement('a');signIn.href='/'+panel.dataset.live+'/login';signIn.textContent='Sign in';
    status.append(' ',signIn);
   }
   if(byId('live-down')){byId('live-down').textContent='Unavailable';byId('live-up').textContent='Unavailable';}
   if(byId('live-clients'))byId('live-clients').textContent='Current client data is unavailable.';
   append(speed,Date.now()/1000,[null,null]);append(usage,Date.now()/1000,[null]);
  }
  if(!stopped)setTimeout(poll,1000);
 }
 poll();
});
