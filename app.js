'use strict';
const $=id=>document.getElementById(id);
const el=(tag,txt,cls)=>{const n=document.createElement(tag);if(txt!==undefined)n.textContent=txt;if(cls)n.className=cls;return n};
let state=null,view='overview',submitAction=null,workDate=null;
const roles={CEO:'CEO',HR:'Human resources',HEAD:'Marketing head',SUPERVISOR:'Supervisor',EXECUTIVE:'Marketing executive',SALES:'Sales closer'};
const managers=['CEO','HEAD','SUPERVISOR'];
async function api(path,body){
 const opt=body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-CSRF':state?.user.csrf||''},body:JSON.stringify(body)};
 const r=await fetch('/api/'+path,opt);const data=await r.json();if(!r.ok){const e=new Error(data.error||'Request failed');e.status=r.status;throw e}return data;
}
function signIn(){
 state=null;submitAction=null;view='overview';workDate=null;
 if($('modal').open)$('modal').close();
 for(const id of ['metrics','recent','history','columns','members','services','campaigns','qual-summary','rubric-weights','qual-cards','fields','work-metrics','work-calendar','work-assignments','work-tasks','work-team','work-interactions'])$(id).replaceChildren();
 for(const id of ['who','welcome','notice','company-name','ideal-client','worker-detail','worker-sidebar','rubric-version','rubric-threshold','modal-title','form-error','work-date-filter'])$(id).textContent='';
 $('search').value='';$('qual-filter').value='ALL';$('work-filter').value='ALL';$('office').hidden=true;$('login').hidden=false;$('login-form').reset()
}
async function refresh(){try{state=await api('office');$('office').hidden=false;$('login').hidden=true;render()}catch(e){if(e.status===401)signIn();else $('notice').textContent=e.message}}
$('login-form').addEventListener('submit',async e=>{e.preventDefault();$('login-error').textContent='';try{await api('login',Object.fromEntries(new FormData(e.target)));e.target.reset();await refresh()}catch(err){$('login-error').textContent=err.message}});
$('logout').onclick=async()=>{try{await api('logout',{});signIn()}catch(e){$('notice').textContent=e.message}};
function setView(v){view=v;for(const id of ['overview','research','board','qualification','workstation','team','activity'])$(id).hidden=id!==v;const titles={overview:'Overview',research:'AI Research Department',board:'Lead intelligence',qualification:'Qualification centre',workstation:'Daily workstation',team:'Workforce',activity:'Activity log'};$('title').textContent=titles[v];document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('active',b.dataset.view===v))}
document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>setView(b.dataset.view));
function render(){const {user,leads,team,activity}=state;const hr=user.role==='HR';const canTeam=managers.includes(user.role)||hr;for(const b of document.querySelectorAll('nav button'))b.hidden=(hr&&['board','activity','qualification'].includes(b.dataset.view))||(!canTeam&&b.dataset.view==='team')||(!state.research&&b.dataset.view==='research')||(!state.workstation&&b.dataset.view==='workstation');
 if(hr&&['board','activity','qualification'].includes(view)||!canTeam&&view==='team'||!state.research&&view==='research'||!state.workstation&&view==='workstation')view='overview';
 $('who').textContent=user.name+' · '+roles[user.role];$('welcome').textContent='Welcome, '+user.name.split(' · ')[0];
 const metrics=hr?[['Team members',team.length],['Active members',team.filter(x=>x.active).length]]:[['Organisations',leads.length],['Research queued',leads.filter(x=>x.permission!=='BLOCKED'&&state.reports?.[x.id]?.state==='QUEUED').length],['Assigned',leads.filter(x=>x.member_id).length],['Ready for handover',leads.filter(x=>state.qualification?.items[x.id]?.status==='READY_FOR_HANDOVER').length],['Sales handovers',leads.filter(x=>x.stage==='HANDOVER').length]];
 $('metrics').replaceChildren(...metrics.map(([name,n])=>{const c=el('div',undefined,'metric');c.append(el('small',name),el('strong',n));return c}));
 events($('recent'),activity.slice(0,6));events($('history'),activity);renderBoard();renderTeam();renderResearch();renderQualification();renderWorkstation();setView(view);
}
function events(root,items){root.replaceChildren();if(!items.length)root.append(el('p','No activity recorded yet.','empty'));for(const a of items){const d=el('div',undefined,'event');d.append(el('strong',a.event.replaceAll('_',' ')),el('p',a.detail),el('small',a.actor+' · '+new Date(a.created*1000).toLocaleString()));root.append(d)}}
$('search').oninput=renderBoard;
function renderBoard(){if(!state)return;const {user,leads}=state;$('columns').replaceChildren();const term=$('search').value.toLowerCase();for(const [stage,label] of [['RESEARCH','Research'],['REVIEW','Human review'],['HANDOVER','Handover']]){const items=leads.filter(l=>l.stage===stage&&l.name.toLowerCase().includes(term));const col=el('div',undefined,'column');const head=el('h3',label);head.append(el('span',items.length,'count'));col.append(head);if(!items.length)col.append(el('p','No organisations here.','empty'));for(const l of items){const c=el('article',undefined,'card');c.append(el('span',qualLabel(state.qualification.items[l.id]?.status),qualClass(state.qualification.items[l.id]?.status)),el('h3',l.name),el('p','Source: '+l.source+' · '+(state.reports?.[l.id]?.state||'No evidence queued')),el('p',state.qualification.items[l.id]?.handover?'Sales: '+state.qualification.items[l.id].handover.sales_name:l.assigned_to?'Assigned to '+l.assigned_to+' · Due '+l.due:'Unassigned'));if(l.reason)c.append(el('p',l.reason));if(state.reports?.[l.id]){const b=el('button','View research dossier');b.className='dossier-button';b.onclick=()=>dossier(l);c.append(b)}if(l.permission!=='BLOCKED'&&l.stage!=='HANDOVER'&&managers.includes(user.role)){const b=el('button','Assign executive');b.onclick=()=>assignment(l);c.append(b)}if(l.permission!=='BLOCKED'&&l.stage!=='HANDOVER'&&(managers.includes(user.role)||user.role==='EXECUTIVE')){const b=el('button','Add research note');b.onclick=()=>review(l);c.append(b)}const q=el('button','Qualification dossier');q.onclick=()=>qualificationDossier(l);c.append(q);col.append(c)}$('columns').append(col)}}
function renderTeam(){const {user,team}=state;$('members').replaceChildren();$('add-member').hidden=!['CEO','HR'].includes(user.role);for(const m of team){const c=el('article',undefined,'person');c.append(el('div',m.name.slice(0,2).toUpperCase(),'avatar'),el('h3',m.name),el('p',roles[m.role]+' · '+m.username),el('span',m.active?'Active':'Inactive','tag'));if(['CEO','HR'].includes(user.role)&&m.role!=='CEO'){const b=el('button',m.active?'Deactivate':'Reactivate');b.onclick=()=>openForm(b.textContent+' '+m.name,[],async()=>api('member-active',{member:m.id,active:!m.active}));c.append(b)}$('members').append(c)}}
function field(name,label,type='text',options){const l=el('label',label);let input;if(options){input=el('select');for(const [value,text] of options){const o=el('option',text);o.value=value;input.append(o)}}else if(type==='textarea')input=el('textarea');else{input=el('input');input.type=type}input.name=name;input.required=true;if(name==='password'){input.minLength=12;input.maxLength=128;input.autocomplete='new-password'}if(name==='due'&&type==='date'){input.min=state?.workstation?.today||new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date())}l.append(input);return l}
function openForm(title,fields,action){$('save-action').hidden=false;$('modal-title').textContent=title;$('fields').replaceChildren(...fields);$('form-error').textContent='';submitAction=action;if(!$('modal').open)$('modal').showModal()}
$('close-modal').onclick=()=>$('modal').close();
$('action-form').onsubmit=async e=>{e.preventDefault();if(!submitAction)return;$('save-action').disabled=true;try{await submitAction(Object.fromEntries(new FormData(e.target)));$('modal').close();$('notice').textContent='Saved successfully.';await refresh()}catch(err){$('form-error').textContent=err.message}finally{$('save-action').disabled=false}};
$('add-member').onclick=()=>openForm('Add team member',[field('name','Full name'),field('username','Username'),field('role','Role','select',Object.entries(roles).filter(([r])=>r!=='CEO'&&(state.user.role==='CEO'||r!=='HR'))),field('password','Initial password','password')],data=>api('members',data));
function assignment(l){const options=state.team.filter(x=>x.role==='EXECUTIVE'&&x.active).map(x=>[x.id,x.name]);if(!options.length){$('notice').textContent='Add an active marketing executive before assigning leads.';return}openForm('Assign '+l.name,[field('member','Marketing executive','select',options),field('due','Due date','date'),field('reason','Assignment reason','textarea')],d=>api('assign',{...d,lead:l.id}))}
function review(l){openForm('Research · '+l.name,[field('stage','Stage','select',[['RESEARCH','Research'],['REVIEW','Human review']]),field('note','Evidence or research note','textarea')],d=>api('review',{...d,lead:l.id}))}
function renderResearch(){
 const r=state.research;
 if(!r){for(const id of ['company-name','ideal-client','worker-detail','worker-status'])$(id).textContent='';$('services').replaceChildren();$('campaigns').replaceChildren();$('worker-sidebar').textContent='Research management restricted';return}
 const p=r.profile;$('company-name').textContent=p?.company||'Set up your company profile';
 $('services').replaceChildren(...(p?.services||[]).map(s=>el('span',s,'tag')));
 $('ideal-client').textContent=p?.ideal_client||'Define your target customers.';
 $('edit-profile').hidden=!['CEO','HEAD'].includes(state.user.role);
 $('new-campaign').disabled=!p;
 const w=r.worker, recent=w&&Math.floor(Date.now()/1000)-w.updated<330&&w.state!=='STOPPED';
 $('worker-status').textContent=recent?w.state.replaceAll('_',' '):'Offline';
 $('worker-status').className=recent&&w.state!=='PAUSED_OUTSIDE_HOURS'?'tag':'tag warn';
 $('worker-detail').textContent=w?w.mode+' · Last heartbeat '+new Date(w.updated*1000).toLocaleString():'Start the worker on the office PC.';
 $('worker-sidebar').textContent=recent?'Worker '+w.state.toLowerCase().replaceAll('_',' '):'Worker offline';
 $('campaigns').replaceChildren();
 if(!r.campaigns.length)$('campaigns').append(el('p','No campaigns yet. Create a synthetic campaign to try the workflow.','empty'));
 for(const c of r.campaigns){
  const box=el('article',undefined,'panel campaign-card');const head=el('div',undefined,'section-head');
  head.append(el('span',c.source==='DEMO'?'Synthetic':'Wikidata pilot','tag'),el('span',c.state,c.state==='ERROR'?'tag warn':'tag'));
  const stats=el('div',undefined,'campaign-stats');for(const [value,name] of [[c.found,'Discovered'],[c.added,'New leads'],[c.analysed,'Jobs finished']]){const item=el('div');item.append(el('strong',value),el('small',name));stats.append(item)}
  box.append(head,el('h3',c.title),el('p',(r.sectors.find(x=>x.id===c.sector)?.name||c.sector)+' · '+c.region+' · '+c.limit_count+' max'),stats,el('p',c.message||'Waiting for the matching worker mode.'),el('small',new Date(c.created*1000).toLocaleString()));
  $('campaigns').append(box)
 }
}
$('refresh-research').onclick=refresh;
$('edit-profile').onclick=()=>{
 const p=state.research.profile,fields=[field('company','Company name'),field('services','Services (one per line)','textarea'),field('ideal_client','Ideal customer profile','textarea')];
 fields[0].querySelector('input').value=p?.company||'';fields[1].querySelector('textarea').value=p?.services.join('\n')||'';fields[2].querySelector('textarea').value=p?.ideal_client||'';
 openForm('Company intelligence',fields,d=>api('profile',d));
};
$('new-campaign').onclick=()=>{
 const limit=field('limit_count','Maximum results (1–20)','number');const n=limit.querySelector('input');n.min=1;n.max=20;n.value=10;
 const items=[field('title','Campaign name'),field('sector','Industry','select',state.research.sectors.map(s=>[s.id,s.name])),field('source','Discovery source','select',[['DEMO','Synthetic sandbox'],['WIKIDATA','Wikidata public organisation records']]),limit,field('approve_public_source','Allow public Wikidata discovery?','select',[['no','No — synthetic only'],['yes','Yes — allow organisation-level public discovery']])];
 openForm('New discovery campaign',items,d=>{if(d.source==='WIKIDATA'&&d.approve_public_source!=='yes')throw Error('Confirm public-source discovery or choose Synthetic.');return api('campaign',{...d,limit_count:Number(d.limit_count),approve_public_source:d.approve_public_source==='yes'})})
};
function dossier(l){
 submitAction=null;const d=state.reports[l.id],r=d.report, nodes=[];
 const block=(title,value)=>{const b=el('div',undefined,'dossier-block');b.append(el('h3',title),el('p',value));nodes.push(b)};
 block(d.source==='WIKIDATA'?'Structured source snapshot':'Synthetic source facts',d.evidence);block('Collected',new Date(d.collected*1000).toLocaleString());
 if(d.source_url&&/^https:\/\/www\.wikidata\.org\/wiki\/Q[1-9][0-9]*$/.test(d.source_url)){const link=el('a','Open Wikidata source');link.href=d.source_url;link.target='_blank';link.rel='noopener noreferrer';nodes.push(link)}
 if(d.source==='DEMO')block('Source type','Fictional data. Do not use for actual sales.');
 if(r?.status==='HUMAN_REVIEW_REQUIRED'){block('Analysis mode',r.model==='SIMULATED'?'Simulated analysis — not a model result':r.model);block('Exact snapshot excerpt',r.evidence_quote);block('Exploratory service hypothesis',r.service_hypothesis);block('Human research question',r.research_question);block('Buying intent','Unknown. No confirmed requirement.')}
 else block('Research state',r?.message||d.state);
 $('modal-title').textContent=l.name;$('fields').replaceChildren(...nodes);$('form-error').textContent='';$('save-action').hidden=true;
 if(r?.status==='ERROR'&&managers.includes(state.user.role)&&l.permission!=='BLOCKED'){
   const retry=el('button','Retry failed research');retry.type='button';retry.onclick=async()=>{try{await api('research-retry',{lead:l.id});$('modal').close();await refresh()}catch(err){$('form-error').textContent=err.message}}; $('fields').append(retry)
 }
 $('modal').showModal()
}
const qualNames={NOT_REVIEWED:'Not reviewed',RESEARCH_REQUIRED:'Research required',REVIEW_REQUIRED:'Review required',FIT_ONLY:'Fit only',OBSERVED_GAP:'Observed gap',CONFIRMED_REQUIREMENT:'Confirmed requirement',READY_FOR_HANDOVER:'Ready for handover',DO_NOT_CONTACT:'Do not contact',HANDOVER_PENDING:'Awaiting sales',HANDOVER_ACCEPTED:'Sales accepted'};
function qualLabel(s){return qualNames[s]||'Not reviewed'}
function qualClass(s){return s==='DO_NOT_CONTACT'?'tag blocked':s==='READY_FOR_HANDOVER'||s?.startsWith('HANDOVER')?'tag ready':'tag warn'}
function button(label,fn,cls){const b=el('button',label,cls);b.type='button';b.onclick=fn;return b}
function renderQualification(){
 const q=state.qualification;if(!q?.policy){for(const id of ['qual-summary','rubric-weights','qual-cards'])$(id).replaceChildren();$('rubric-version').textContent='';$('rubric-threshold').textContent='';return}
 const entries=state.leads.map(lead=>({lead,item:q.items[lead.id]})).filter(x=>x.item);
 const counts=[['Ready for handover','READY_FOR_HANDOVER'],['Confirmed requirement','CONFIRMED_REQUIREMENT'],['Do not contact','DO_NOT_CONTACT']];
 $('qual-summary').replaceChildren(...counts.map(([name,key])=>{const card=el('div',undefined,'metric');card.append(el('small',name),el('strong',entries.filter(x=>x.item.status===key).length));return card}));
 $('edit-rubric').hidden=!['CEO','HEAD'].includes(state.user.role);
 $('rubric-version').textContent='Version '+q.policy.version;
 $('rubric-threshold').textContent='Threshold '+q.policy.threshold+'/100';
 $('rubric-weights').replaceChildren(...Object.entries(q.criteria).map(([k,name])=>{const b=el('div',undefined,'rubric-weight');b.append(el('span',name),el('strong',q.policy.weights[k]+' pts'));return b}));
 renderQualCards()
}
function scoreView(item){
 const box=el('div',undefined,'score-view');
 if(!item.review){box.append(el('span','Not scored yet','empty'));return box}
 const title=el('div',undefined,'score-label');title.append(el('strong',item.review.score+'/100'),el('small','Reviewed score'));
 const progress=el('progress');progress.max=100;progress.value=item.review.score;
 box.append(title,progress);
 if(item.review.policy_version!==state.qualification.policy.version)box.append(el('small','Previous rubric — review again'));
 return box
}
function renderQualCards(){
 const q=state?.qualification;if(!q?.policy)return;
 const filter=$('qual-filter').value;const items=state.leads.map(lead=>({lead,item:q.items[lead.id]})).filter(x=>x.item&&(filter==='ALL'||x.item.status===filter||(filter==='HANDOVER'&&x.item.status.startsWith('HANDOVER'))||(filter==='REVIEW'&&['NOT_REVIEWED','RESEARCH_REQUIRED','REVIEW_REQUIRED','FIT_ONLY'].includes(x.item.status))));
 const rank=x=>x.item.status==='READY_FOR_HANDOVER'?0:x.item.status.startsWith('HANDOVER')?1:x.item.status==='DO_NOT_CONTACT'?3:2;
 items.sort((a,b)=>rank(a)-rank(b)||((b.item.review?.score||0)-(a.item.review?.score||0))||a.lead.name.localeCompare(b.lead.name));
 $('qual-cards').replaceChildren();
 for(const {lead:l,item:i} of items){
   const c=el('article',undefined,'panel qual-card');const tags=el('div',undefined,'service-tags');tags.append(el('span',qualLabel(i.status),qualClass(i.status)));if(i.synthetic)tags.append(el('span','Fictional','tag'));
   c.append(tags,el('h3',l.name),scoreView(i),el('p',i.evidence.length+' evidence records · '+(i.handover?'Sales: '+i.handover.sales_name:'Research / review')),button('Open qualification dossier',()=>qualificationDossier(l),'dossier-button'));$('qual-cards').append(c)
 }
 if(!items.length)$('qual-cards').append(el('p','No matching opportunities.','empty'));
}
$('qual-filter').onchange=renderQualCards;
$('edit-rubric').onclick=()=>{
 const q=state.qualification;
 const fields=Object.entries(q.criteria).map(([k,name])=>{const f=field(k,name+' points','number');const n=f.querySelector('input');n.min=0;n.max=100;n.step=1;n.value=q.policy.weights[k];return f});
 const threshold=field('threshold','Handover threshold (50–100)','number');const n=threshold.querySelector('input');n.min=50;n.max=100;n.step=1;n.value=q.policy.threshold;
 fields.push(threshold,el('p','Weights must total 100. Existing unhanded reviews need reapproval after a change.'));
 openForm('Configure qualification rubric',fields,d=>{const weights=Object.fromEntries(Object.keys(q.criteria).map(k=>[k,Number(d[k])]));if(Object.values(weights).reduce((a,b)=>a+b,0)!==100)throw Error('Weights must total 100.');return api('qualification-policy',{weights,threshold:Number(d.threshold)})})
};
function qualificationDossier(l){
 const q=state.qualification,i=q.items[l.id],nodes=[];if(!i)return;
 submitAction=null;
 nodes.push(el('span',qualLabel(i.status),qualClass(i.status)),scoreView(i));
 if(i.synthetic)nodes.push(el('p','Fictional lead · internal simulation only.','muted'));
 const gates=el('div',undefined,'gates');for(const [key,label] of [['fit','Service fit'],['need','Confirmed need'],['engagement','Requested next step'],['permission','Contact permission'],['score','Current score threshold']])gates.append(el('div',(i.gates[key]?'✓ ':'○ ')+label,i.gates[key]?'gate pass':'gate'));
 nodes.push(gates);
 if(i.review)nodes.push(el('p','Reviewer note: '+i.review.note));
 if(i.handover){nodes.push(el('h3','Internal sales handover'),el('p',i.handover.sales_name+' · '+i.handover.status),el('p',i.handover.note));if(i.handover.resolution)nodes.push(el('p',i.handover.resolution))}
 nodes.push(el('h3','Submitted evidence'));
 if(!i.evidence.length)nodes.push(el('p','No human-submitted evidence yet.','empty'));
 for(const e of i.evidence){const b=el('div',undefined,'evidence-item');b.append(el('strong',q.signals[e.signal]),el('small',e.origin.replaceAll('_',' ')+' · '+e.actor+' · '+new Date(e.created*1000).toLocaleString()),el('p',e.source_ref),el('p',e.excerpt));nodes.push(b)}
 const actions=el('div',undefined,'dossier-actions');const manager=managers.includes(state.user.role);
 if(l.permission!=='BLOCKED'){
   if(!i.handover&&(manager||state.user.role==='EXECUTIVE')){
     actions.append(button('Add evidence',()=>addEvidence(l,false)));
     if(manager)actions.append(button('Review and score',()=>qualify(l),'primary'));
   }
   if(i.status==='READY_FOR_HANDOVER'&&manager)actions.append(button('Approve handover',()=>handover(l),'primary'));
   if(i.handover){
      if(state.user.role==='SALES'&&i.handover.status==='PENDING')actions.append(button('Accept handover',()=>resolveHandover(l,'ACCEPT'),'primary'));
      if(manager||state.user.role==='SALES')actions.append(button('Return for review',()=>resolveHandover(l,'RETURN')));
   }
   actions.append(button('Record do-not-contact',()=>addEvidence(l,true),'danger'));
 }
 nodes.push(actions);
 $('modal-title').textContent=l.name;$('fields').replaceChildren(...nodes);$('form-error').textContent='';$('save-action').hidden=true;if(!$('modal').open)$('modal').showModal()
}
function addEvidence(l,block){
 const q=state.qualification,i=q.items[l.id],options=Object.entries(q.signals).filter(([k])=>block?k==='OPT_OUT':k!=='OPT_OUT');
 const origins=i.synthetic?[['SYNTHETIC','Fictional scenario']]:[['PUBLIC_WEBSITE','Public company website'],['PUBLIC_DIRECTORY','Public directory'],['PROSPECT_COMMUNICATION','Direct prospect communication'],['RESEARCH_NOTE','Researcher observation']];
 if(!i.synthetic&&block)origins.splice(0,origins.length,['PROSPECT_COMMUNICATION','Direct prospect communication'],['RESEARCH_NOTE','Reported restriction']);
 const fields=[el('p',block?'This will block contact, remove the assignment and cancel any active handover. There is no unblock action in this pilot.':'Record a redacted source excerpt or observation. Do not enter personal emails, phone numbers or private customer data. Direct buying signals require direct prospect communication.'),
 field('signal','Evidence type','select',options),field('origin','Source type','select',origins),field('source_ref','Source URL or redacted reference'),field('excerpt','Evidence excerpt or observation','textarea'),field('attested','Evidence declaration','select',[['no','Not yet checked'],['yes','I checked the source and used redacted facts']])];
 openForm(block?'Record do-not-contact':'Add evidence',fields,d=>{if(d.attested!=='yes')throw Error('Evidence declaration is required.');return api('evidence',{...d,lead:l.id,attested:true})})
}
function qualify(l){
 const q=state.qualification,i=q.items[l.id],refs=i.review?.references||{};
 const fields=[el('p','Select only evidence that you have personally reviewed. Unselected criteria receive zero points.')];
 for(const [key,name] of Object.entries(q.signals)){
  if(key==='OPT_OUT')continue;
  const opts=[['','Not established'],...i.evidence.filter(e=>e.signal===key).map(e=>[e.id,e.excerpt.slice(0,90)+' · '+e.source_ref.slice(0,40)])];
  const f=field(key,name+(q.criteria[key]?' · '+q.policy.weights[key]+' pts':''),'select',opts);const select=f.querySelector('select');select.required=false;select.value=refs[key]||'';fields.push(f)
 }
 fields.push(field('note','Qualification review note','textarea'));
 openForm('Review qualification · '+l.name,fields,d=>{const references={};for(const key of Object.keys(q.signals))if(key!=='OPT_OUT'&&d[key])references[key]=d[key];return api('qualify',{lead:l.id,references,note:d.note})})
}
function handover(l){
 const sales=state.team.filter(m=>m.role==='SALES'&&m.active).map(m=>[m.id,m.name]);
 if(!sales.length){$('notice').textContent='Create an active sales closer first.';$('modal').close();return}
 openForm('Approve internal handover',[el('p','This assigns the opportunity internally. It does not send an email, make a call or authorise automatic outreach.'),field('sales_id','Sales closer','select',sales),field('note','Handover brief','textarea')],d=>api('handover',{...d,lead:l.id}))
}
function resolveHandover(l,action){
 openForm(action==='ACCEPT'?'Accept sales handover':'Return for review',[field('note',action==='ACCEPT'?'Next internal action':'Reason for return','textarea')],d=>api('handover-resolve',{...d,lead:l.id,action}))
}
const workLabels={OPEN:'Open',RETURNED:'Returned',SUBMITTED:'Awaiting review',APPROVED:'Approved',CANCELLED:'Cancelled'};
const kindLabels={RESEARCH:'Research',INTERNAL_REVIEW:'Internal review',FOLLOW_UP:'Follow-up planning'};
const humanLabel=s=>s.replaceAll('_',' ').toLowerCase().replace(/^./,c=>c.toUpperCase());
const istStamp=t=>new Intl.DateTimeFormat('en-IN',{timeZone:'Asia/Kolkata',dateStyle:'medium',timeStyle:'short'}).format(new Date(t*1000))+' IST';
function workEmpty(root,items,message){if(!items.length)root.append(el('p',message,'empty'))}
function renderWorkstation(){
 const w=state.workstation,manager=managers.includes(state.user.role);
 for(const id of ['work-metrics','work-calendar','work-assignments','work-tasks','work-team','work-interactions'])$(id).replaceChildren();
 $('work-team-panel').hidden=!manager||!w;
 $('work-date-filter').textContent='';
 if(!w)return;
 const counts=[['Active assignments',w.assignments.length],['Actionable tasks',w.tasks.filter(t=>['OPEN','RETURNED'].includes(t.state)).length],['Overdue',w.tasks.filter(t=>t.overdue).length],['Awaiting review',w.tasks.filter(t=>t.state==='SUBMITTED').length]];
 for(const [name,n] of counts){const c=el('div',undefined,'metric');c.append(el('small',name),el('strong',n));$('work-metrics').append(c)}
 for(const d of w.calendar){
  const b=button('',()=>{workDate=d.date;renderWorkstation()});b.className='calendar-day'+(workDate===d.date?' selected':'');
  b.append(el('small',d.date===w.today?'Today':d.date.slice(5)),el('strong',d.tasks+' tasks'),el('small',d.assignments+' assignments'));b.setAttribute('aria-pressed',String(workDate===d.date));$('work-calendar').append(b)
 }
 for(const a of w.assignments){
  const c=el('article',undefined,'panel qual-card');c.append(el('span',a.source,'tag'),el('h3',a.name),el('p',a.assignee+' · Due '+a.due),el('p',a.reason),el('p',a.permission==='APPROVED'?'Reviewed contact permission · manual only':'Research only · contact permission not established','muted'));
  const actions=el('div',undefined,'dossier-actions');actions.append(button('+ Task',()=>newWorkTask(a),'primary'),button('Log interaction',()=>logInteraction(a)));c.append(actions);$('work-assignments').append(c)
 }
 workEmpty($('work-assignments'),w.assignments,manager?'Assign an executive from Lead intelligence to get started.':'No active assignments. Your supervisor can assign an organisation.');
 renderWorkTasks();
 for(const m of w.team_stats){
  const c=el('article',undefined,'panel');c.append(el('span',m.active?'Active':'Inactive','tag'),el('h3',m.name));
  const stats=el('div',undefined,'work-stat-grid');for(const [label,n] of [['Assigned',m.assigned],['Actionable',m.open],['Overdue',m.overdue],['Submitted',m.submitted],['Approved · 7d',m.approved_7d],['Interactions · 7d',m.interactions_7d]]){const d=el('div');d.append(el('strong',n),el('small',label));stats.append(d)}c.append(stats);$('work-team').append(c)
 }
 if(manager)workEmpty($('work-team'),w.team_stats,'No marketing executives yet.');
 for(const i of w.interactions){
  const c=el('article',undefined,'panel qual-card');c.append(el('span',humanLabel(i.outcome),i.outcome==='OPT_OUT'?'tag warn':'tag'),el('h3',i.lead_name),el('small',i.source+' · '+i.actor_name+' · '+istStamp(i.happened_at)),el('p',humanLabel(i.channel)+' / '+humanLabel(i.direction)),el('p',i.note));$('work-interactions').append(c)
 }
 workEmpty($('work-interactions'),w.interactions,'No interactions recorded yet.');
}
function renderWorkTasks(){
 const w=state?.workstation,root=$('work-tasks');root.replaceChildren();if(!w)return;
 const f=$('work-filter').value;
 $('work-date-filter').textContent=workDate?'Showing tasks due '+workDate+' (IST).':'';
 const tasks=w.tasks.filter(t=>(!workDate||t.due_day===workDate)&&(f==='ALL'||f==='OVERDUE'&&t.overdue||f==='ACTIONABLE'&&['OPEN','RETURNED'].includes(t.state)||t.state===f));
 const manager=managers.includes(state.user.role);
 for(const t of tasks){
  const c=el('article',undefined,'panel qual-card'),tags=el('div',undefined,'service-tags');tags.append(el('span',workLabels[t.state],t.state==='CANCELLED'?'tag warn':'tag'));if(t.overdue)tags.append(el('span','Overdue','tag warn'));
  c.append(tags,el('h3',t.title),el('p',t.lead_name+' · '+t.source),el('small',(kindLabels[t.kind]||t.kind)+' · '+t.assignee_name),el('p','Due '+t.due_local.replace('T',' ')+' IST'),el('p',t.details));
  const a=el('div',undefined,'dossier-actions'),actionable=['OPEN','RETURNED'].includes(t.state),current=w.assignments.some(x=>x.lead_id===t.lead_id&&x.member_id===t.assignee);
  a.append(button('History',()=>taskHistory(t)));
  if(current&&actionable){a.append(button('Reschedule',()=>rescheduleTask(t)));if(!manager)a.append(button('Submit for review',()=>taskAction(t,'SUBMIT'),'primary'))}
  if(current&&manager&&t.state==='SUBMITTED')a.append(button('Approve',()=>taskAction(t,'APPROVE'),'primary'),button('Return',()=>taskAction(t,'RETURN')));
  if(current&&manager&&(actionable||t.state==='SUBMITTED'))a.append(button('Cancel',()=>taskAction(t,'CANCEL'),'danger'));
  c.append(a);root.append(c)
 }
 workEmpty(root,tasks,'No tasks match this view.');
}
function newWorkTask(a){
 const kinds=Object.entries(kindLabels).filter(([k])=>k!=='FOLLOW_UP'||a.permission==='APPROVED');
 const d=field('due','Due date and time (IST)','datetime-local');d.querySelector('input').value=state.workstation.now_local;
 openForm('New task · '+a.name,[el('p','Internal planning only. Do not enter personal contact details or send messages from this portal.'),field('kind','Task type','select',kinds),field('title','Task title'),field('details','Instructions','textarea'),d],payload=>api('task-create',{...payload,lead:a.lead_id}))
}
function rescheduleTask(t){
 const d=field('due','New due time (IST)','datetime-local');d.querySelector('input').value=t.due_local;openForm('Reschedule '+t.title,[d,field('note','Reason','textarea')],payload=>api('task-reschedule',{...payload,task:t.id}))
}
function taskAction(t,action){
 const labels={SUBMIT:'Submit for review',APPROVE:'Approve completed task',RETURN:'Return for revision',CANCEL:'Cancel task'};
 openForm(labels[action],[el('p',t.title+' · '+t.lead_name),field('note',action==='SUBMIT'?'Redacted work result':'Review note','textarea')],payload=>api('task-transition',{...payload,task:t.id,action}))
}
function taskHistory(t){
 submitAction=null;$('modal-title').textContent=t.title+' · History';$('fields').replaceChildren();
 for(const e of t.history){const b=el('div',undefined,'event');b.append(el('strong',humanLabel(e.event)),el('p',e.note),el('small',e.actor+' · '+istStamp(e.created_at)+' · Due '+istStamp(e.due_at)));$('fields').append(b)}
 $('form-error').textContent='';$('save-action').hidden=true;if(!$('modal').open)$('modal').showModal()
}
function logInteraction(a){
 const d=field('happened','Date/time of completed interaction (IST)','datetime-local');d.querySelector('input').value=state.workstation.now_local;
 openForm('Record completed activity · '+a.name,[el('p','Log only what actually happened (fictional simulation for synthetic leads). Use redacted notes, no personal numbers, emails or patient data. This is not permission to contact. An opt-out immediately blocks the lead and cancels open work.'),field('channel','Channel','select',['RESEARCH','PHONE','EMAIL','MEETING','OTHER'].map(x=>[x,humanLabel(x)])),field('direction','Direction','select',['INTERNAL','INBOUND','OUTBOUND'].map(x=>[x,humanLabel(x)])),field('outcome','Result','select',['RESEARCH_UPDATE','CONNECTED','NO_RESPONSE','NEXT_STEP_REQUESTED','NOT_INTERESTED','OPT_OUT'].map(x=>[x,humanLabel(x)])),d,field('note','Redacted record','textarea'),field('attested','Declaration','select',[['no','Not confirmed'],['yes','I confirm this record is accurate and redacted']])],payload=>{if(payload.attested!=='yes')throw Error('Confirm the declaration.');return api('interaction',{...payload,lead:a.lead_id,attested:true})})
}
$('work-refresh').onclick=refresh;
$('work-filter').onchange=renderWorkTasks;
$('work-show-all').onclick=()=>{workDate=null;renderWorkstation()};

refresh();
