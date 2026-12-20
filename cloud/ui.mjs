export const HTML=`<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>LEAD PRO MAX · Office Connect</title><link rel="stylesheet" href="/ui.css"><script src="/ui.js" defer></script></head>
<body><main><header><div class="brand"><span class="mark" aria-hidden="true">LP</span><div><strong>LEAD PRO MAX</strong><small>MOMO IT TECHNOLOGIES</small></div></div><span class="badge">Office Connect</span></header>
<section id="login" class="login"><div class="intro"><span class="eyebrow">PRIVATE CEO ACCESS</span><h1>Your office.<br>Even when offline.</h1><p>Review the last synchronised snapshot and prepare the next research request.</p><div class="note">Local AI remains on the office PC. No lead records, contact details or email contents are stored here.</div></div>
<form id="login-form" class="panel"><h2>Sign in</h2><p>Enter the private Office Connect access key generated on your office computer.</p><label>Access key<input name="key" type="password" autocomplete="off" required minlength="64" maxlength="64" pattern="[a-f0-9]{64}"></label><button class="primary">Sign in</button><p id="login-status" role="alert"></p></form></section>
<section id="dashboard" hidden>
<div class="hero"><div><span class="eyebrow">EXECUTIVE REMOTE PORTAL</span><h1>Office Connect</h1><p id="last-sync" role="status">Waiting for a snapshot…</p></div><div class="controls"><button id="refresh">Refresh</button><button id="clear-snapshot">Clear cloud snapshot</button><button id="logout">Sign out</button></div></div>
<div id="office-state" class="state-grid"></div>
<div class="section-head"><div><h2>Last synchronised performance</h2><p id="source-note">Fictional and organisation figures are separate.</p></div><label>Source<select id="source"><option value="synthetic">Fictional simulation</option><option value="organisation">Organisation aggregates</option></select></label></div>
<div id="stats" class="metrics"></div>
<section class="panel"><div class="section-head"><div><h2>Queue research for the next office session</h2><p>Remote requests are fictional discovery only. The PC imports each request into the local research workflow during 09:00–17:00 IST.</p></div><span id="pending" class="badge"></span></div>
<form id="request-form" class="request-form"><label>Sector<select name="sector"><option value="HEALTHCARE">Hospitals</option><option value="EDUCATION">Universities</option><option value="HOSPITALITY">Hotels</option></select></label><label>Maximum records<input name="limit_count" type="number" min="1" max="20" value="5" required></label><button class="primary">Queue synthetic research</button></form><p id="request-status" role="alert"></p>
<div id="requests" class="requests"></div></section>
<p class="foot">This is the remote control plane, not the full employee portal. Imported means a campaign was saved locally, not that research finished. All outreach remains disabled.</p>
</section></main></body></html>`;

export const CSS=`:root{font:15px/1.5 system-ui,sans-serif;color:#18324b;background:#f4f7fb;--muted:#65788e;--border:#dce5ef;--teal:#087c77}*{box-sizing:border-box}[hidden]{display:none!important}body{margin:0}main{width:min(1180px,100%);padding:22px;margin:auto}header,.brand,.controls,.section-head{display:flex;align-items:center;gap:14px}header{justify-content:space-between;margin-bottom:24px}.brand strong{font-size:17px;letter-spacing:.3px}.brand small{display:block;color:var(--muted);font-size:10px;letter-spacing:1.3px;font-weight:700}.mark{display:grid;place-items:center;width:48px;height:48px;border-radius:13px;color:white;background:linear-gradient(125deg,#2447ee,#11bfae);font-size:21px;font-weight:800}.badge{padding:6px 12px;border-radius:20px;background:#dff6f2;color:#12675e;font-weight:650;font-size:12px}.login{display:grid;grid-template-columns:1.25fr 1fr;border-radius:24px;overflow:hidden;box-shadow:0 14px 45px #243d5c16;min-height:480px}.intro,.hero{background:linear-gradient(120deg,#142c54,#076870);color:white;padding:40px}.intro h1{font-size:clamp(2.6rem,6vw,4.2rem);line-height:1.1;margin:18px 0}.intro p,.hero p{color:#d6ebeb}.eyebrow{font-size:11px;font-weight:800;letter-spacing:1.8px;color:#82e3d4}.note{margin-top:32px;border-left:3px solid #53d5c4;padding:8px 14px;color:#d6ebeb}.panel,.card{background:white;border:1px solid var(--border);border-radius:16px;padding:22px}.login .panel{padding:40px;border-radius:0;align-content:center}h1,h2,h3,p{margin:0}h2{font-size:21px;letter-spacing:-.4px}p,small{color:var(--muted)}p{margin:8px 0}label{display:grid;gap:6px;font-weight:650;font-size:13px}input,select,button{font:inherit;border:1px solid var(--border);border-radius:9px;padding:11px;color:#18324b;background:white}input,select{width:100%}button{cursor:pointer;font-weight:650}button:hover{border-color:#0aa99c}button:disabled{opacity:.6;cursor:not-allowed}:focus-visible{outline:3px solid #79c9ff;outline-offset:2px}.primary{background:#114cec;color:#fff;border-color:#114cec}.login label{margin:24px 0 12px}.login button{width:100%}.hero{display:flex;justify-content:space-between;align-items:center;gap:20px;border-radius:20px;padding:28px;margin-bottom:18px}.hero h1{font-size:34px;margin:5px 0}.state-grid,.metrics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:14px 0 24px}.card{display:grid;gap:5px;min-width:0}.card strong{font-size:22px;overflow-wrap:anywhere}.card small{font-size:12px}.section-head{justify-content:space-between;margin:14px 0}.section-head label{min-width:190px}.request-form{display:grid;grid-template-columns:1fr 160px auto;gap:12px;align-items:end;margin:22px 0}.requests{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}.requests .card strong{font-size:16px}.requests .card button{margin-top:8px}.foot{font-size:12px;margin:22px 0}.warn{color:#a45a13}.empty{padding:18px;background:#fff;border:1px dashed var(--border);border-radius:12px;grid-column:1/-1}#login-status,#request-status{color:#845020;min-height:16px}
@media(max-width:880px){.state-grid,.metrics,.requests{grid-template-columns:repeat(2,minmax(0,1fr))}.request-form{grid-template-columns:1fr 1fr}.request-form button{grid-column:1/-1}.hero{align-items:flex-start;flex-direction:column}}
@media(max-width:620px){main{padding:13px}.login{grid-template-columns:1fr}.intro,.login .panel{padding:24px}.intro h1{font-size:38px}.section-head{align-items:flex-start;flex-direction:column}.state-grid,.metrics{gap:8px}.card{padding:13px}.requests{grid-template-columns:1fr}.request-form{grid-template-columns:1fr}.hero{padding:24px}.controls{flex-wrap:wrap}}`;

export const CLIENT=`'use strict';
const $=id=>document.getElementById(id),el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n};
let csrf='',current=null,epoch=0,requestId=null,requestSignature=null;
const stamp=t=>t===null||t===undefined?'Not recorded':new Intl.DateTimeFormat('en-IN',{timeZone:'Asia/Kolkata',dateStyle:'medium',timeStyle:'short'}).format(new Date(t*1000))+' IST';
const label=s=>String(s).replaceAll('_',' ').toLowerCase().replace(/^./,c=>c.toUpperCase());
const rupees=v=>new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR'}).format(v/100);
async function api(path,body){
 const opt=body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify(body)};
 const res=await fetch('/api/'+path,opt);const d=await res.json();
 if(!res.ok){const e=new Error(d.error||'Request failed');e.status=res.status;throw e}return d;
}
function loggedOut(){epoch++;csrf='';current=null;requestId=null;requestSignature=null;$('dashboard').hidden=true;$('login').hidden=false;$('login-form').reset();$('office-state').replaceChildren();$('stats').replaceChildren();$('requests').replaceChildren();$('request-status').textContent='';$('last-sync').textContent='';$('pending').textContent='';$('source-note').textContent='';$('source').value='synthetic'}
function card(title,value,note){const n=el('article',undefined,'card');n.append(el('small',title),el('strong',value));if(note)n.append(el('small',note));return n}
function showStats(){
 const data=current?.snapshot?.data,source=$('source').value,m=data?.[source];
 $('stats').replaceChildren();$('source-note').textContent=source==='synthetic'?'Fictional records only. Not actual company results.':'Optional organisation aggregates; no lead-level data.';
 if(!m){$('stats').append(el('p',source==='organisation'?'Organisation aggregate sharing has not been enabled on the PC.':'No snapshot has been published.','empty'));return}
 for(const [t,v,n] of [['Recorded leads',m.leads],['Human reviewed',m.reviewed],['Ready for handover',m.ready],['Do not contact',m.blocked],['Research queued',m.research_queued],['Research exceptions',m.research_errors],['Local Qwen reports',m.qwen_reports],['Simulated reports',m.simulated_reports],['Discovery queued',m.campaign_queued],['Assigned leads',m.assigned],['Open tasks',m.open_tasks],['Overdue tasks',m.overdue_tasks],['AI email drafts queued',m.draft_queued],['Approval queue',m.approval_queue,'May overlap'],['Pending handovers',m.pending_handovers],['Open deals',m.open_deals],['Won / lost deals',m.won+' / '+m.lost],['Approved quote value',rupees(m.forecast_minor),'Open valid quotations'],['Won contract value',rupees(m.won_minor),'All time; not received cash']])$('stats').append(card(t,v,n));
}
function render(d){
 current=d;csrf=d.csrf;$('login').hidden=true;$('dashboard').hidden=false;
 const x=d.snapshot?.data,age=d.snapshot?d.now-d.snapshot.received:null;
 const offline=age===null||age<0||age>360||!x||d.now-x.observed>360||x.bridge_state==='STOPPED';
 $('last-sync').textContent=d.snapshot?'Snapshot as of '+stamp(x.observed)+' · Received '+stamp(d.snapshot.received)+(offline?' · Offline or stale':' · Recent bridge contact'):'No office snapshot yet. Cloud queue is available.';
 $('office-state').replaceChildren(card('Office bridge',offline?'Offline / unreported':label(x.bridge_state),'Heartbeat is not GPU verification'),card('Local worker mode',x?x.bridge_mode:'Unknown',x?.worker?label(x.worker.state)+' · '+stamp(x.worker.updated):'No worker heartbeat'),card('Active staff',x?x.active_members:'—','Last published count'),card('Local backup',x?.backup_at?stamp(x.backup_at):'Not reported','Local copy; not cloud backup'));
 $('pending').textContent=d.pending+' / 5 pending';
 showStats();$('requests').replaceChildren();
 if(!d.requests.length)$('requests').append(el('p','No remote requests yet.','empty'));
 for(const r of d.requests){const p=card(label(r.state),label(r.sector),r.limit_count+' max · '+stamp(r.created)+' · Attempts '+r.attempts);
  if(r.state==='IMPORTED')p.append(el('small','Saved to local campaign queue.'));
  if(r.state==='RUNNING'&&r.expires<=d.now)p.append(el('small','Lease expired; recovery pending.'));
  if(r.state==='REVIEW_REQUIRED')p.append(el('small','An earlier import may already exist. Retry preserves the same request ID.'));
  if(r.state==='REVIEW_REQUIRED'||(r.state==='QUEUED'&&r.ever_claimed===0)){const b=el('button',r.state==='REVIEW_REQUIRED'?'Retry same request':'Cancel unclaimed request');b.onclick=async()=>{b.disabled=true;try{await api(r.state==='REVIEW_REQUIRED'?'retry':'cancel',{id:r.id});await refresh()}catch(e){$('request-status').textContent=e.message}finally{b.disabled=false}};p.append(b)}
  $('requests').append(p);
 }
}
async function refresh(){const ticket=++epoch;try{const d=await api('office');if(ticket===epoch)render(d)}catch(e){if(ticket!==epoch)return;if(e.status===401)loggedOut();else if(current){$('last-sync').textContent='Refresh failed; displayed snapshot may be stale.'}else{$('login-status').textContent=e.message}}}
$('login-form').onsubmit=async e=>{e.preventDefault();const b=e.target.querySelector('button');b.disabled=true;$('login-status').textContent='';try{const key=new FormData(e.target).get('key');await api('login',{key});e.target.reset();await refresh()}catch(err){$('login-status').textContent=err.message}finally{b.disabled=false}};
$('logout').onclick=async()=>{try{await api('logout',{});loggedOut()}catch(e){if(e.status===401)loggedOut();else $('request-status').textContent=e.message}};
$('clear-snapshot').onclick=async()=>{if(!confirm('Clear the cloud aggregate snapshot? A running office bridge may publish a new one.'))return;try{await api('clear-snapshot',{});await refresh()}catch(e){$('request-status').textContent=e.message}};
$('refresh').onclick=refresh;$('source').onchange=showStats;
$('request-form').onsubmit=async e=>{e.preventDefault();const b=e.target.querySelector('button');b.disabled=true;const f=new FormData(e.target);const sector=f.get('sector'),limit_count=Number(f.get('limit_count')),sig=sector+':'+limit_count;
 if(!requestId||requestSignature!==sig){requestId=crypto.randomUUID().replaceAll('-','');requestSignature=sig}
 try{await api('request',{id:requestId,sector,limit_count});requestId=null;requestSignature=null;$('request-status').textContent='Research request saved in the cloud queue.';await refresh()}catch(err){$('request-status').textContent=err.message+' — retry the same form if delivery was uncertain.'}finally{b.disabled=false}};
refresh();
`;
