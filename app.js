'use strict';
const $=id=>document.getElementById(id);
const el=(tag,txt,cls)=>{const n=document.createElement(tag);if(txt!==undefined)n.textContent=txt;if(cls)n.className=cls;return n};
let state=null,view='overview',submitAction=null;
const roles={CEO:'CEO',HR:'Human resources',HEAD:'Marketing head',SUPERVISOR:'Supervisor',EXECUTIVE:'Marketing executive',SALES:'Sales closer'};
const managers=['CEO','HEAD','SUPERVISOR'];
async function api(path,body){
 const opt=body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-CSRF':state?.user.csrf||''},body:JSON.stringify(body)};
 const r=await fetch('/api/'+path,opt);const data=await r.json();if(!r.ok){const e=new Error(data.error||'Request failed');e.status=r.status;throw e}return data;
}
function signIn(){state=null;$('office').hidden=true;$('login').hidden=false;$('login-form').reset()}
async function refresh(){try{state=await api('office');$('office').hidden=false;$('login').hidden=true;render()}catch(e){if(e.status===401)signIn();else $('notice').textContent=e.message}}
$('login-form').addEventListener('submit',async e=>{e.preventDefault();$('login-error').textContent='';try{await api('login',Object.fromEntries(new FormData(e.target)));e.target.reset();await refresh()}catch(err){$('login-error').textContent=err.message}});
$('logout').onclick=async()=>{try{await api('logout',{});signIn()}catch(e){$('notice').textContent=e.message}};
function setView(v){view=v;for(const id of ['overview','research','board','team','activity'])$(id).hidden=id!==v;const titles={overview:'Overview',research:'AI Research Department',board:'Lead intelligence',team:'Workforce',activity:'Activity log'};$('title').textContent=titles[v];document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('active',b.dataset.view===v))}
document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>setView(b.dataset.view));
function render(){const {user,leads,team,activity}=state;const hr=user.role==='HR';const canTeam=managers.includes(user.role)||hr;for(const b of document.querySelectorAll('nav button'))b.hidden=(hr&&['board','activity'].includes(b.dataset.view))||(!canTeam&&b.dataset.view==='team')||(!state.research&&b.dataset.view==='research');
 if(hr&&['board','activity'].includes(view)||!canTeam&&view==='team'||!state.research&&view==='research')view='overview';
 $('who').textContent=user.name+' · '+roles[user.role];$('welcome').textContent='Welcome, '+user.name.split(' · ')[0];
 const metrics=hr?[['Team members',team.length],['Active members',team.filter(x=>x.active).length]]:[['Organisations',leads.length],['Research queued',leads.filter(x=>state.reports?.[x.id]?.state==='QUEUED').length],['Assigned',leads.filter(x=>x.member_id).length],['In review',leads.filter(x=>x.stage==='REVIEW').length]];
 $('metrics').replaceChildren(...metrics.map(([name,n])=>{const c=el('div',undefined,'metric');c.append(el('small',name),el('strong',n));return c}));
 events($('recent'),activity.slice(0,6));events($('history'),activity);renderBoard();renderTeam();renderResearch();setView(view);
}
function events(root,items){root.replaceChildren();if(!items.length)root.append(el('p','No activity recorded yet.','empty'));for(const a of items){const d=el('div',undefined,'event');d.append(el('strong',a.event.replaceAll('_',' ')),el('p',a.detail),el('small',a.actor+' · '+new Date(a.created*1000).toLocaleString()));root.append(d)}}
$('search').oninput=renderBoard;
function renderBoard(){if(!state)return;const {user,leads}=state;$('columns').replaceChildren();const term=$('search').value.toLowerCase();for(const [stage,label] of [['RESEARCH','Research'],['REVIEW','Human review'],['HANDOVER','Handover']]){const items=leads.filter(l=>l.stage===stage&&l.name.toLowerCase().includes(term));const col=el('div',undefined,'column');const head=el('h3',label);head.append(el('span',items.length,'count'));col.append(head);if(!items.length)col.append(el('p','No organisations here.','empty'));for(const l of items){const c=el('article',undefined,'card');c.append(el('span',l.permission==='BLOCKED'?'Do not contact':'Research only','tag warn'),el('h3',l.name),el('p','Source: '+l.source+' · '+(state.reports?.[l.id]?.state||'No evidence queued')),el('p',l.assigned_to?'Assigned to '+l.assigned_to+' · Due '+l.due:'Unassigned'));if(l.reason)c.append(el('p',l.reason));if(state.reports?.[l.id]){const b=el('button','View research dossier');b.className='dossier-button';b.onclick=()=>dossier(l);c.append(b)}if(l.permission!=='BLOCKED'&&managers.includes(user.role)){const b=el('button','Assign executive');b.onclick=()=>assignment(l);c.append(b)}if(l.permission!=='BLOCKED'&&(managers.includes(user.role)||user.role==='EXECUTIVE')){const b=el('button','Add research note');b.onclick=()=>review(l);c.append(b)}col.append(c)}$('columns').append(col)}}
function renderTeam(){const {user,team}=state;$('members').replaceChildren();$('add-member').hidden=!['CEO','HR'].includes(user.role);for(const m of team){const c=el('article',undefined,'person');c.append(el('div',m.name.slice(0,2).toUpperCase(),'avatar'),el('h3',m.name),el('p',roles[m.role]+' · '+m.username),el('span',m.active?'Active':'Inactive','tag'));if(['CEO','HR'].includes(user.role)&&m.role!=='CEO'){const b=el('button',m.active?'Deactivate':'Reactivate');b.onclick=()=>openForm(b.textContent+' '+m.name,[],async()=>api('member-active',{member:m.id,active:!m.active}));c.append(b)}$('members').append(c)}}
function field(name,label,type='text',options){const l=el('label',label);let input;if(options){input=el('select');for(const [value,text] of options){const o=el('option',text);o.value=value;input.append(o)}}else if(type==='textarea')input=el('textarea');else{input=el('input');input.type=type}input.name=name;input.required=true;if(name==='password'){input.minLength=12;input.maxLength=128;input.autocomplete='new-password'}if(name==='due'){const d=new Date();input.min=[d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-')}l.append(input);return l}
function openForm(title,fields,action){$('save-action').hidden=false;$('modal-title').textContent=title;$('fields').replaceChildren(...fields);$('form-error').textContent='';submitAction=action;$('modal').showModal()}
$('close-modal').onclick=()=>$('modal').close();
$('action-form').onsubmit=async e=>{e.preventDefault();if(!submitAction)return;$('save-action').disabled=true;try{await submitAction(Object.fromEntries(new FormData(e.target)));$('modal').close();$('notice').textContent='Saved successfully.';await refresh()}catch(err){$('form-error').textContent=err.message}finally{$('save-action').disabled=false}};
$('add-member').onclick=()=>openForm('Add team member',[field('name','Full name'),field('username','Username'),field('role','Role','select',Object.entries(roles).filter(([r])=>r!=='CEO'&&(state.user.role==='CEO'||r!=='HR'))),field('password','Initial password','password')],data=>api('members',data));
function assignment(l){const options=state.team.filter(x=>x.role==='EXECUTIVE'&&x.active).map(x=>[x.id,x.name]);if(!options.length){$('notice').textContent='Add an active marketing executive before assigning leads.';return}openForm('Assign '+l.name,[field('member','Marketing executive','select',options),field('due','Due date','date'),field('reason','Assignment reason','textarea')],d=>api('assign',{...d,lead:l.id}))}
function review(l){openForm('Research · '+l.name,[field('stage','Stage','select',[['RESEARCH','Research'],['REVIEW','Human review']]),field('note','Evidence or research note','textarea')],d=>api('review',{...d,lead:l.id}))}
function renderResearch(){
 const r=state.research;
 if(!r){$('worker-sidebar').textContent='Research management restricted';return}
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
refresh();
