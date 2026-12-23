'use strict';
const {$,el,roles,managers,plusMinutesLocal,plusDaysIso,humanLabel,plural,isHexId,istStamp,rupees,syntheticSource}=window.LPMFormat;
let state=null,view='overview',submitAction=null,workDate=null,commandRequest=0,modalBackFn=null,noticeTimer=null,lastFocus=null,formDirty=false,forcePwLock=false;
const VALID_VIEWS=['command','overview','research','board','qualification','workstation','email','sales','team','activity'];
function roleHome(role){return role==='CEO'?'command':role==='HR'?'team':role==='SALES'?'sales':role==='EXECUTIVE'?'workstation':'board'}
function checkRow(name,label,checked=false){const l=el('label',undefined,'check-row');const i=document.createElement('input');i.type='checkbox';i.name=name;i.value='yes';i.checked=checked;l.append(i,el('span',label));return l}
function showNotice(msg,isError=false){const n=$('notice');n.textContent=msg||'';n.className=isError?'error':'';clearTimeout(noticeTimer);if(msg&&!isError)noticeTimer=setTimeout(()=>{if(n.textContent===msg)n.textContent=''},6000)}
async function api(path,body){
 const opt=body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-CSRF':state?.user.csrf||''},body:JSON.stringify(body)};
 const r=await fetch('/api/'+path,opt);const data=await r.json();if(!r.ok){const e=new Error(data.error||'Request failed');e.status=r.status;throw e}return data;
}
function signIn(){
 state=null;submitAction=null;view='overview';workDate=null;commandRequest++;formDirty=false;forcePwLock=false;
 if(location.hash)history.replaceState(null,'',location.pathname);
 $('command-content').replaceChildren();$('command-status').textContent='';$('command-source').value='ORG';$('command-days').value='30';
 if($('modal').open)$('modal').close();
 for(const id of ['metrics','overview-quick','recent','history','columns','members','services','campaigns','qual-summary','rubric-weights','qual-cards','fields','work-metrics','work-calendar','work-assignments','work-tasks','work-team','work-interactions','email-metrics','email-campaigns','email-drafts','email-reply-stats','sales-metrics','sales-incoming','sales-board','sales-meetings','sales-team'])$(id).replaceChildren();
 $('smart-preview').hidden=true;$('smart-preview').replaceChildren();$('smart-input').value='';
 for(const id of ['who','welcome','notice','company-name','ideal-client','worker-detail','worker-sidebar','rubric-version','rubric-threshold','modal-title','form-error','work-date-filter'])$(id).textContent='';
 $('search').value='';$('board-source-filter').value='ALL';$('review-dupes-btn').hidden=true;$('qual-search').value='';$('qual-source-filter').value='ALL';$('qual-filter').value='ALL';$('work-search').value='';$('work-filter').value='ALL';$('email-search').value='';$('email-state-filter').value='ALL';$('activity-search').value='';$('sales-source-filter').value='ALL';$('sales-stage-filter').value='ALL';$('password-banner').hidden=true;$('email-campaign-filter').replaceChildren(new Option('All campaigns','ALL'));$('office').hidden=true;$('login').hidden=false;$('login-form').reset()
}
async function refresh(){try{const first=!state;state=await api('office');if(first){const h=location.hash.replace(/^#\/?/,'');if(VALID_VIEWS.includes(h))view=h;else view=roleHome(state.user.role)}$('office').hidden=false;$('login').hidden=true;render()}catch(e){if(e.status===401)signIn();else $('notice').textContent=e.message}}
window.addEventListener('hashchange',()=>{if(!state)return;const h=location.hash.replace(/^#\/?/,'');if(VALID_VIEWS.includes(h)&&h!==view)setView(h)});
$('login-form').addEventListener('submit',async e=>{e.preventDefault();$('login-error').textContent='';try{await api('login',Object.fromEntries(new FormData(e.target)));e.target.reset();await refresh()}catch(err){$('login-error').textContent=err.message}});
$('logout').onclick=async()=>{try{await api('logout',{});signIn()}catch(e){$('notice').textContent=e.message}};
function setView(v){if(v==='command'&&state?.user.role!=='CEO')v='overview';view=v;if(location.hash!=='#/'+v)history.replaceState(null,'','#/'+v);for(const id of ['command','overview','research','board','qualification','workstation','email','sales','team','activity'])$(id).hidden=id!==v;const titles={command:'CEO Command Centre',overview:'Overview',research:'AI Research Department',board:'Lead intelligence',qualification:'Qualification centre',workstation:'Daily workstation',email:'Email intelligence',sales:'Sales closing',team:'Workforce',activity:'Activity log'};$('title').textContent=titles[v];document.querySelectorAll('nav button').forEach(b=>{const active=b.dataset.view===v;b.classList.toggle('active',active);if(active)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')});window.scrollTo(0,0);if(v==='command')loadCommand();else commandRequest++}
document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>setView(b.dataset.view));
function render(){const {user,leads,team,activity}=state;const hr=user.role==='HR';const canTeam=managers.includes(user.role)||hr;for(const b of document.querySelectorAll('nav button'))b.hidden=(b.dataset.view==='command'&&user.role!=='CEO')||(hr&&['board','activity','qualification'].includes(b.dataset.view))||(!canTeam&&b.dataset.view==='team')||(!state.research&&b.dataset.view==='research')||(!state.workstation&&b.dataset.view==='workstation')||(!state.email&&b.dataset.view==='email')||(!state.sales&&b.dataset.view==='sales');
 if(view==='command'&&user.role!=='CEO'||hr&&['board','activity','qualification'].includes(view)||!canTeam&&view==='team'||!state.research&&view==='research'||!state.workstation&&view==='workstation'||!state.email&&view==='email'||!state.sales&&view==='sales')view='overview';
 $('who').textContent=user.name.toUpperCase().endsWith(' · '+user.role)?user.name:user.name+' · '+roles[user.role];$('welcome').textContent='Welcome, '+user.name.split(' · ')[0];
 $('password-banner').hidden=!user.must_change_password;
 const realCount=leads.filter(l=>!syntheticSource(l.source)).length,sampleCount=leads.length-realCount;
 const metrics=hr?[['Team members',team.length],['Active members',team.filter(x=>x.active).length]]:[['Real organisations',realCount],['Sample leads',sampleCount],['Assigned',leads.filter(x=>x.member_id).length],['Ready for handover',leads.filter(x=>state.qualification?.items[x.id]?.status==='READY_FOR_HANDOVER').length]];
 $('metrics').replaceChildren(...metrics.map(([name,n])=>{const c=el('div',undefined,'metric');c.append(el('small',name),el('strong',n));return c}));
 const quickCards=[];
 if(managers.includes(user.role))quickCards.push(['✨ Find leads with AI','Type a plain-English request like "10 hospitals in Vijayawada".','research']);
 if(!hr)quickCards.push(['📋 Lead pipeline','Review, filter, import CSV, or check duplicate names.','board']);
 if(state.workstation)quickCards.push(['✅ Daily tasks','Manage assignments, due times, and updates.','workstation']);
 if(state.sales)quickCards.push(['📈 Sales closing','Track approved quotes and won deals.','sales']);
 if(hr||managers.includes(user.role))quickCards.push(['👥 Team & roles','Manage accounts, access, and security.','team']);
 $('overview-quick').replaceChildren(...quickCards.slice(0,4).map(([t,d,target])=>{const b=el('button',undefined,'quick-card');b.type='button';b.append(el('strong',t),el('small',d));b.onclick=()=>setView(target);return b}));
 events($('recent'),activity.slice(0,6));renderActivity();renderBoard();renderTeam();renderResearch();renderQualification();renderWorkstation();renderEmail();renderSales();setView(view);
 if(user.must_change_password&&!forcePwLock){forcePwLock=true;$('change-password').click()}
}
function renderActivity(){if(!state)return;const term=($('activity-search').value||'').trim().toLowerCase();const items=!term?state.activity:state.activity.filter(a=>a.event.toLowerCase().includes(term)||a.detail.toLowerCase().includes(term)||a.actor.toLowerCase().includes(term));events($('history'),items,term?'No matching activity records.':'No activity recorded yet.')}
$('activity-search').oninput=renderActivity;
function events(root,items,emptyMsg='No activity recorded yet.'){root.replaceChildren();if(!items.length)root.append(el('p',emptyMsg,'empty'));for(const a of items){const d=el('div',undefined,'event');d.append(el('strong',a.event.replaceAll('_',' ')),el('p',a.detail),el('small',a.actor+' · '+istStamp(a.created)));root.append(d)}}
$('search').oninput=renderBoard;$('board-source-filter').onchange=renderBoard;
function renderBoard(){if(!state)return;const {user,leads}=state;const isMgr=managers.includes(user.role);$('review-dupes-btn').hidden=!isMgr;$('board-find-btn').hidden=!isMgr;$('import-csv-btn').hidden=!isMgr;$('manual-lead-btn').hidden=!isMgr;$('columns').replaceChildren();const term=$('search').value.trim().toLowerCase(),src=$('board-source-filter').value,filtered=Boolean(term||src!=='ALL');for(const [stage,label] of [['RESEARCH','Research'],['REVIEW','Human review'],['HANDOVER','Handover']]){const items=leads.filter(l=>l.stage===stage&&l.name.toLowerCase().includes(term)&&(src==='ALL'||l.source.includes(src)));const col=el('div',undefined,'column');const head=el('h3',label);head.append(el('span',items.length,'count'));col.append(head);if(!items.length){let msg='No organisations here.';if(stage==='RESEARCH'&&!leads.length)msg=isMgr?'No saved leads yet. Click "Find new leads" above to search free OpenStreetMap (24 business types) or Google Places.':'No leads assigned to you yet. Ask your Head or CEO to find and assign organisations to your queue.';else if(filtered)msg='No saved leads match this filter.';col.append(el('p',msg,'empty'))}for(const l of items){const qitem=state.qualification.items[l.id];const c=el('article',undefined,'card');const tags=el('div',undefined,'service-tags');tags.append(el('span',qualLabel(qitem?.status),qualClass(qitem?.status)));if(qitem?.dnc_name_match)tags.append(el('span','Possible DNC match','tag blocked'));c.append(tags,el('h3',l.name),el('p',l.source+' · '+(state.reports?.[l.id]?.state||'Ready')),el('p',qitem?.handover?'Sales: '+qitem.handover.sales_name:l.assigned_to?'Assigned: '+l.assigned_to+' · '+l.due:'Unassigned'));if(l.reason)c.append(el('p',l.reason));const acts=el('div',undefined,'card-actions');const hasDossier=Boolean(state.reports?.[l.id])||!syntheticSource(l.source);if(hasDossier)acts.append(button('Dossier',()=>dossier(l),'dossier-button'));if(l.permission!=='BLOCKED'&&l.stage!=='HANDOVER'&&isMgr)acts.append(button('Assign',()=>assignment(l)));if(l.permission!=='BLOCKED'&&l.stage!=='HANDOVER'&&(isMgr||user.role==='EXECUTIVE'))acts.append(button('Add note',()=>review(l)));acts.append(button('Qualify',()=>qualificationDossier(l),hasDossier?'':'span-2'));c.append(acts);col.append(c)}$('columns').append(col)}}
function renderTeam(){const {user,team}=state;$('members').replaceChildren();$('add-member').hidden=!['CEO','HR'].includes(user.role);$('workspace-policy-btn').hidden=user.role!=='CEO';for(const m of team){const c=el('article',undefined,'person');c.append(el('div',m.name.slice(0,2).toUpperCase(),'avatar'),el('h3',m.name),el('p',roles[m.role]+' · '+m.username),el('span',(m.active?'Active':'Inactive')+(m.active_sessions?' · '+m.active_sessions+' session(s)':''),'tag'));if(m.must_change_password)c.append(el('small','Password change required','muted'));if(['CEO','HR'].includes(user.role)&&m.role!=='CEO'&&!(user.role==='HR'&&m.role==='HR')){const b=el('button',m.active?'Deactivate':'Reactivate');b.onclick=()=>{const impact=m.active?['Impact: revokes '+m.active_sessions+' active session(s), removes '+state.leads.filter(l=>l.member_id===m.id).length+' active lead assignment(s), cancels incomplete tasks/drafts, and returns unclosed sales handovers.']:['Restores login access. Assignments must be reassigned manually.'];openForm(b.textContent+' '+m.name,[el('p',impact[0])],async()=>api('member-active',{member:m.id,active:!m.active}))};c.append(b)}if(user.role==='CEO'&&m.role!=='CEO'){const reset=button('Reset password',()=>openForm('Reset password · '+m.name,[el('p','All active sessions for this member will be revoked and they will be flagged to change password.'),field('new_password','Temporary password (12–128 chars)','password')],d=>api('reset-password',{member:m.id,new_password:d.new_password})));const revoke=button('Revoke sessions',()=>openForm('Revoke sessions · '+m.name,[el('p','Immediately signs out '+m.name+' from all browsers.')],()=>api('session-revoke',{member:m.id})));c.append(reset,revoke)}$('members').append(c)}}
$('workspace-policy-btn').onclick=()=>{const wp=state.workspace_policy||{require_two_person:false,idle_timeout:7200};const two=field('require_two_person','Two-person approval on ORG records','select',[['no','Off — single operator allowed'],['yes','On — preparer cannot self-approve']]);two.querySelector('select').value=wp.require_two_person?'yes':'no';const idle=field('idle_timeout','Idle session timeout (seconds, 300–28800)','number');const n=idle.querySelector('input');n.min=300;n.max=28800;n.value=wp.idle_timeout;openForm('Workspace security policy',[two,idle],d=>api('workspace-policy',{require_two_person:d.require_two_person==='yes',idle_timeout:Number(d.idle_timeout)}))};
$('change-password').onclick=()=>{const items=[el('p',state?.user.must_change_password?'Your administrator assigned a temporary password. Please set your own password (12–128 characters) to continue.':'Other browser sessions for your account will be revoked when you save a new password.'),field('current_password','Current password','password'),field('new_password','New password (12–128 chars)','password')];if(!forcePwLock)items.push(button('Sign out other devices now',async()=>{try{await api('session-revoke',{});showNotice('Other browser sessions signed out.');$('modal').close();await refresh()}catch(e){$('form-error').textContent=e.message}}));else items.push(button('Sign out instead',async()=>{try{await api('logout',{});signIn()}catch(e){$('form-error').textContent=e.message}}));openForm('Change your password',items,d=>api('change-password',d))};
$('banner-change-pw').onclick=()=>$('change-password').click();
$('manual-lead-btn').onclick=()=>openForm('Add organisation record',[el('p','Enter an organisation name and public provenance URL (or fictional marker). Do not enter personal emails or phone numbers.'),field('name','Organisation name'),field('synthetic','Data source','select',[['yes','Fictional simulation'],['no','Organisation record']]),field('source_ref','Source URL or fictional reference'),field('evidence','Observed public facts (redacted)','textarea')],d=>api('manual-lead',{name:d.name,synthetic:d.synthetic==='yes',source_ref:d.source_ref,evidence:d.evidence}));
function showCsvPreview(r,draft){
 const nodes=[el('p','Dry-run complete — no records have been written yet.')];
 const summary=el('div',undefined,'csv-preview-summary');
 for(const [lbl,n,cls] of [['Ready to import',r.will_add,'ready'],['Fuzzy duplicates',r.duplicates.length,'warn'],['DNC blocked',r.dnc_warnings.length,'blocked'],['Errors',r.errors.length,r.errors.length?'blocked':'']]){
  const chip=el('span',lbl+': '+n,'tag'+(cls?' '+cls:''));summary.append(chip)
 }
 if(r.ignored_columns?.length)summary.append(el('span','Private cols ignored: '+r.ignored_columns.join(', '),'tag warn'));
 nodes.push(summary);
 const group=(title,items,fmt)=>{if(!items.length)return;const g=el('div',undefined,'csv-preview-group');g.append(el('h3',title));const ul=el('ul',undefined,'csv-preview-list');for(const it of items)ul.append(el('li',fmt(it)));g.append(ul);nodes.push(g)};
 group('Ready to import (preview)',r.preview||[],x=>x.name+(x.note?' — '+x.note:''));
 group('Skipped fuzzy duplicates',r.duplicates||[],x=>'Row '+x.row+': '+x.name+' (matches '+x.match+')');
 group('Blocked — matches Do-Not-Contact',r.dnc_warnings||[],x=>'Row '+x.row+': '+x.name+' (DNC: '+x.match+')');
 group('Row errors',r.errors||[],x=>x);
 const actions=el('div',undefined,'dossier-actions');
 actions.append(button('Edit CSV',()=>openCsvImport(draft)));
 if(r.will_add>0)actions.append(button('Confirm & import '+r.will_add+' row'+(r.will_add===1?'':'s'),async()=>{
  try{
   const done=await api('import-csv',{synthetic:draft.synthetic==='yes',source_ref:draft.source_ref,csv_text:draft.csv_text,dry_run:false});
   $('modal').close();
   showNotice('Imported '+done.added+' organisation(s) ('+done.duplicates.length+' skipped duplicate, '+done.dnc_warnings.length+' DNC blocked).',done.errors.length>0||done.dnc_warnings.length>0);
   await refresh();
  }catch(err){$('form-error').textContent=err.message}
 },'primary'));
 nodes.push(actions);
 submitAction=null;modalBackFn=()=>openCsvImport(draft);$('modal-back').hidden=false;$('save-action').hidden=true;
 $('modal-title').textContent='CSV import preview';$('fields').replaceChildren(...nodes);$('form-error').textContent='';
 if(!$('modal').open)$('modal').showModal();
}
function openCsvImport(draft={}){
 const syn=field('synthetic','Data source','select',[['yes','Fictional simulation'],['no','Organisation record (public directory/event)']]);
 if(draft.synthetic)syn.querySelector('select').value=draft.synthetic;
 const ref=field('source_ref','Batch provenance URL or fictional reference');
 if(draft.source_ref)ref.querySelector('input').value=draft.source_ref;
 const csv=field('csv_text','CSV rows (accepts name / title / company; optional website, category, city, address, rating, note)','textarea');
 csv.querySelector('textarea').placeholder='title,website,category,city,rating\nSunrise Hospital,https://sunrise.example,Hospital,Vijayawada,4.4';
 if(draft.csv_text)csv.querySelector('textarea').value=draft.csv_text;
 const mode=field('action','Step','select',[['preview','Preview first (dry run — no writes)'],['import','Import clean non-duplicate rows']]);
 if(draft.action)mode.querySelector('select').value=draft.action;
 openForm('Import organisations CSV',[el('p','Maximum 100 rows. Automatically checks fuzzy duplicates and blocks matches against Do-Not-Contact records. Personal contact columns are ignored.'),syn,ref,csv,mode],async d=>{
  const isDry=d.action!=='import';
  const r=await api('import-csv',{synthetic:d.synthetic==='yes',source_ref:d.source_ref,csv_text:d.csv_text,dry_run:isDry});
  if(isDry){showCsvPreview(r,d);return {__keepModal:true}}
  showNotice('Imported '+r.added+' organisation(s) ('+r.duplicates.length+' skipped duplicate, '+r.dnc_warnings.length+' DNC blocked).',r.errors.length>0||r.dnc_warnings.length>0);
  return r;
 });
}
$('import-csv-btn').onclick=()=>openCsvImport();
async function openDuplicates(){
 if(!managers.includes(state?.user.role))return;
 try{
  const res=await api('duplicates'),pairs=res.pairs||[],nodes=[];
  if(!$('modal').open)lastFocus=document.activeElement;
  if(!pairs.length){
   nodes.push(el('p','No near-duplicate organisation names detected in this workspace.','empty'));
  }else{
   const conflicts=pairs.filter(p=>p.dnc_conflict).length;
   const summary=el('div',undefined,'csv-preview-summary');
   summary.append(el('span',pairs.length+' candidate pair'+(pairs.length===1?'':'s'),'tag'));
   if(conflicts)summary.append(el('span',conflicts+' DNC conflict'+(conflicts===1?'':'s'),'tag blocked'));
   nodes.push(el('p','Read-only review queue. No records are merged or deleted automatically. DNC conflicts appear first.'),summary);
   const list=el('div',undefined,'dupe-list');
   for(const p of pairs){
    const card=el('div',undefined,'dupe-pair'+(p.dnc_conflict?' conflict':''));
    const tags=el('div',undefined,'service-tags');
    if(p.dnc_conflict)tags.append(el('span','DNC conflict','tag blocked'));
    if(p.cross_source)tags.append(el('span','Cross-source','tag cross-source'));
    tags.append(el('span',Math.round(p.ratio*100)+'% similar','tag warn'));
    const sides=el('div',undefined,'dupe-sides');
    const mkSide=(name,source,perm)=>{const s=el('div',undefined,'dupe-side');s.append(el('strong',name),el('small',source));if(perm==='BLOCKED')s.append(el('span','Do not contact','tag blocked'));return s};
    sides.append(mkSide(p.a_name,p.a_source,p.a_permission),mkSide(p.b_name,p.b_source,p.b_permission));
    const actions=el('div',undefined,'dossier-actions');
    const openLead=id=>{const lead=state.leads.find(x=>x.id===id);if(lead)qualificationDossier(lead,openDuplicates)};
    actions.append(button('Dossier: '+p.a_name,()=>openLead(p.a_id)),button('Dossier: '+p.b_name,()=>openLead(p.b_id)));
    card.append(tags,sides,actions);list.append(card);
   }
   nodes.push(list);
  }
  submitAction=null;modalBackFn=null;$('modal-back').hidden=true;$('save-action').hidden=true;
  $('modal-title').textContent='Duplicate-name review queue';$('fields').replaceChildren(...nodes);$('form-error').textContent='';
  if(!$('modal').open)$('modal').showModal();
 }catch(err){if(err.status===401)signIn();else showNotice(err.message,true)}
}
$('review-dupes-btn').onclick=openDuplicates;
function field(name,label,type='text',options){const l=el('label',label);let input;if(options){input=el('select');for(const [value,text] of options){const o=el('option',text);o.value=value;input.append(o)}}else if(type==='textarea')input=el('textarea');else{input=el('input');input.type=type}input.name=name;input.required=true;if(name==='password'){input.minLength=12;input.maxLength=128;input.autocomplete='new-password'}if(name==='due'&&type==='date'){input.min=state?.workstation?.today||new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date())}l.append(input);return l}
function openForm(title,fields,action,backFn=null){if(!$('modal').open)lastFocus=document.activeElement;modalBackFn=backFn;formDirty=false;$('modal-back').hidden=!backFn;$('save-action').hidden=false;$('modal-title').textContent=title;$('fields').replaceChildren(...fields);$('form-error').textContent='';submitAction=action;if(!$('modal').open)$('modal').showModal()}
$('action-form').addEventListener('input',()=>{if(submitAction)formDirty=true});
$('modal-back').onclick=()=>{if(formDirty&&!confirm('Discard unsaved changes?'))return;formDirty=false;if(modalBackFn){const fn=modalBackFn;modalBackFn=null;$('modal-back').hidden=true;fn()}};
$('close-modal').onclick=()=>{if(state?.user.must_change_password&&forcePwLock){$('form-error').textContent='Please set a new password before continuing.';return}if(formDirty&&!confirm('Discard unsaved changes?'))return;formDirty=false;modalBackFn=null;$('modal-back').hidden=true;$('modal').close()};
$('modal').addEventListener('cancel',e=>{if(state?.user.must_change_password&&forcePwLock){e.preventDefault();$('form-error').textContent='Please set a new password before continuing.';return}if(formDirty&&!confirm('Discard unsaved changes?'))e.preventDefault()});
$('modal').addEventListener('close',()=>{formDirty=false;if(lastFocus?.focus)try{lastFocus.focus()}catch{}lastFocus=null});
document.addEventListener('keydown',e=>{if(e.key==='/'&&!$('modal').open&&!['INPUT','TEXTAREA','SELECT'].includes(document.activeElement?.tagName||'')){const map={board:'search',qualification:'qual-search',email:'email-search',workstation:'work-search',activity:'activity-search'};const target=map[view]&&$(map[view]);if(target){e.preventDefault();target.focus()}}});
$('action-form').onsubmit=async e=>{e.preventDefault();if(!submitAction)return;$('save-action').disabled=true;const before=$('notice').textContent;try{const out=await submitAction(Object.fromEntries(new FormData(e.target)));formDirty=false;if(out?.__keepModal)return;if(state?.user.must_change_password&&$('modal-title').textContent==='Change your password')forcePwLock=false;$('modal').close();if($('notice').textContent===before)showNotice('Saved successfully.');await refresh()}catch(err){$('form-error').textContent=err.message}finally{$('save-action').disabled=false}};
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
 const w=r.worker, now=state.as_of??Math.floor(Date.now()/1000), age=w?now-w.updated:null;
 const status=!w?'NO_HEARTBEAT':age<0?'CLOCK_SKEW':w.state==='STOPPED'?'STOPPED':age>180?'STALE':'RECENT_HEARTBEAT';
 const label=status==='RECENT_HEARTBEAT'?w.state.replaceAll('_',' '):status==='CLOCK_SKEW'?'Clock skew':status==='STALE'?'Idle / waiting (>3m)':'Offline';
 $('worker-status').textContent=label;
 $('worker-status').className=status==='RECENT_HEARTBEAT'?'tag ready':'tag warn';
 $('worker-detail').textContent=w?w.mode+' · 24/7 mode · Last heartbeat '+istStamp(w.updated):'Start the worker anytime (runs 24/7).';
 $('worker-sidebar').textContent=status==='RECENT_HEARTBEAT'?'Worker '+w.state.toLowerCase().replaceAll('_',' '):'Worker '+label.toLowerCase();
 $('campaigns').replaceChildren();
 const pp=$('places-panel'),ps=state.places;
 if(pp&&ps&&managers.includes(state.user.role)){
  pp.hidden=false;
  const st=$('places-status');
  st.textContent=ps.configured?('Configured · '+ps.masked_key+' · '+ps.used_today+'/'+ps.daily_cap+' today'):'Not configured · ₹0 default';
  st.className=ps.configured?'tag ready':'tag';
  $('places-config-btn').hidden=state.user.role!=='CEO';
  $('places-search-btn').disabled=!ps.configured;
 }else if(pp){pp.hidden=true}
 if(!r.campaigns.length)$('campaigns').append(el('p','No campaigns yet. Type a plain-English request above to discover your first batch!','empty'));
 for(const c of r.campaigns){
  const box=el('article',undefined,'panel campaign-card');const head=el('div',undefined,'section-head');
  head.append(el('span',c.source==='DEMO'?'Sample':c.source==='OVERPASS'?'OpenStreetMap':'Wikidata','tag'),el('span',c.state,c.state==='ERROR'?'tag warn':c.state==='DONE'?'tag ready':'tag'));
  const stats=el('div',undefined,'campaign-stats');for(const [value,name] of [[c.found,'Discovered'],[c.added,'New leads'],[c.analysed,'Jobs done']]){const item=el('div');item.append(el('strong',value),el('small',name));stats.append(item)}
  box.append(head,el('h3',c.title),el('p',(r.sectors.find(x=>x.id===c.sector)?.name||c.sector)+' · '+c.region+(c.city?' ('+c.city+')':'')+' · max '+c.limit_count),stats,el('p',c.message||'Queued for 24/7 AI worker.'),el('small',istStamp(c.created)));
  if((c.state==='ERROR'||c.state==='QUEUED')&&managers.includes(state.user.role)){
   const acts=el('div',undefined,'dossier-actions');
   if(c.state==='ERROR')acts.append(button('Retry campaign',async()=>{try{await api('campaign-retry',{campaign:c.id});showNotice('Campaign re-queued for the 24/7 worker.');await refresh()}catch(err){showNotice(err.message,true)}},'primary'));
   if(c.added===0)acts.append(button('Delete',async()=>{if(!confirm('Delete campaign "'+c.title+'"?'))return;try{await api('campaign-delete',{campaign:c.id});showNotice('Campaign deleted.');await refresh()}catch(err){showNotice(err.message,true)}},'card-danger'));
   box.append(acts);
  }
  $('campaigns').append(box)
 }
}
async function runSmartPreview(queryText){
 const box=$('smart-preview');box.hidden=false;box.replaceChildren(el('p','Understanding your request…'));
 try{
  const res=await api('smart-discover',{query:queryText,confirm:false});
  const p=res.parsed;
  const tags=el('div',undefined,'smart-preview-tags');
  tags.append(el('span',p.sector_label,'tag ready'),el('span',p.city?p.city+', '+p.region:p.region,'tag'),el('span','Up to '+plural(p.limit_count,'lead'),'tag'),el('span',p.source==='DEMO'?'Sample demo':p.source==='OVERPASS'?'OpenStreetMap (fast bbox)':'Wikidata','tag cross-source'));
  const acts=el('div',undefined,'smart-preview-actions');
  const wMode=state?.research?.worker?.mode;
  const mismatch=p.source!=='DEMO'&&wMode&&wMode!=='live';
  if(p.source==='OVERPASS'){
   acts.append(button('Instant search now',()=>openOsmLiveSearch(queryText),'primary'));
  }
  acts.append(button(p.source==='OVERPASS'?'Queue for worker':'Start finding leads',async()=>{
   try{
    await api('smart-discover',{query:queryText,confirm:true,approve_public_source:true});
    box.hidden=true;$('smart-input').value='';
    showNotice('Campaign queued: '+p.title+'. Your 24/7 AI worker will process it shortly!');
    await refresh();
   }catch(err){showNotice(err.message,true)}
  },p.source==='OVERPASS'?'':'primary'),button('Clear',()=>{box.hidden=true;box.replaceChildren()}));
  const items=[el('strong','Ready to launch — review & click once:'),tags];
  if(mismatch){
   items.push(el('p','Note: AI Worker is in "'+wMode+'" mode, so queued public campaigns wait until you switch it to "live" mode. Use "Instant search now" to get results right away.','tag warn'));
  }
  items.push(acts);
  box.replaceChildren(...items);
 }catch(err){box.replaceChildren(el('p',err.message,'error'))}
}
$('smart-form').addEventListener('submit',e=>{e.preventDefault();runSmartPreview($('smart-input').value.trim())});
document.querySelectorAll('.chip-btn').forEach(b=>b.onclick=()=>{$('smart-input').value=b.dataset.q;runSmartPreview(b.dataset.q)});
$('refresh-research').onclick=refresh;
$('places-config-btn').onclick=()=>{
 const ps=state.places||{daily_cap:50};
 const keyField=field('api_key','Google Places API (New) key (stored privately in .data/places.json)','password');
 keyField.querySelector('input').placeholder=ps.configured?'Enter new key to replace '+ps.masked_key:'AIza...';
 const capField=field('daily_cap','Daily search cap (1–500)','number');
 const cn=capField.querySelector('input');cn.min=1;cn.max=500;cn.step=1;cn.value=ps.daily_cap||50;
 const items=[el('p',ps.source==='env'?'Note: LPM_GOOGLE_PLACES_KEY environment variable is currently active and overrides the saved file key.':'Your key is never sent back to the browser or saved in SQLite backups. Enable "Places API (New)" in Google Cloud Console.'),keyField,capField];
 if(ps.configured&&ps.source==='file'){
  items.push(button('Remove saved key',async()=>{if(!confirm('Remove the saved Google Places API key?'))return;try{await api('places-config',{action:'clear'});$('modal').close();showNotice('Google Places API key removed.');await refresh()}catch(err){$('form-error').textContent=err.message}},'card-danger'));
 }
 openForm('Configure Google Places API (BYOK)',items,d=>api('places-config',{api_key:d.api_key,daily_cap:Number(d.daily_cap)}));
};
function openPlacesSearch(){
 const qf=field('query','Search query','text');qf.querySelector('input').placeholder='e.g. multi-specialty hospitals in Vijayawada';
 const nf=field('max_results','Max results (1–20)','number');const nn=nf.querySelector('input');nn.min=1;nn.max=20;nn.step=1;nn.value=10;
 openForm('Search official Google Places API',[el('p','Preview live organisation listings before importing. Fuzzy duplicates and Do-Not-Contact matches are flagged automatically.'),qf,nf],async d=>{
  const res=await api('places-search',{query:d.query,max_results:Number(d.max_results)});
  const list=res.results||[];
  const nodes=[el('p',plural(list.length,'listing')+' found · Usage today: '+res.used_today+'/'+res.daily_cap)];
  if(!list.length){
   nodes.push(el('p','No matching places returned.','empty'));
  }else{
   const wrap=el('div',undefined,'places-list');
   const picks=[];
   for(const item of list){
    const row=el('div',undefined,'places-item'+(item.dnc_match?' blocked':''));
    const cb=document.createElement('input');cb.type='checkbox';
    cb.disabled=Boolean(item.dnc_match||item.duplicate_of);
    cb.checked=!cb.disabled;
    const body=el('div',undefined,'places-item-body');
    const title=el('strong',item.name);
    const metaParts=[];
    if(item.category)metaParts.push(item.category);
    if(item.rating!==null)metaParts.push('★ '+item.rating+(item.review_count!==null?' ('+item.review_count+')':''));
    const tags=el('div',undefined,'service-tags');
    if(item.dnc_match)tags.append(el('span','DNC match: '+item.dnc_match,'tag blocked'));
    else if(item.duplicate_of)tags.append(el('span','Duplicate of: '+item.duplicate_of,'tag warn'));
    for(const sig of (item.fit_signals||[]))tags.append(el('span',sig,sig==='Website listed'?'tag ready':'tag'));
    body.append(title,el('small',metaParts.join(' · ')||item.address||''));
    if(item.address&&metaParts.length)body.append(el('small',item.address));
    const links=el('div',undefined,'dossier-actions');
    if(item.website){const wa=el('a','Website ↗','dossier-link-btn');wa.href=item.website;wa.target='_blank';wa.rel='noopener noreferrer';links.append(wa)}
    if(item.maps_uri){const ma=el('a','Google Maps ↗','dossier-link-btn');ma.href=item.maps_uri;ma.target='_blank';ma.rel='noopener noreferrer';links.append(ma)}
    if(tags.children.length)body.append(tags);
    if(links.children.length)body.append(links);
    row.append(cb,body);wrap.append(row);
    picks.push({cb,item});
   }
   nodes.push(wrap);
   const acts=el('div',undefined,'dossier-actions');
   acts.append(button('Import selected',async()=>{
    const chosen=picks.filter(x=>x.cb.checked).map(x=>x.item);
    if(!chosen.length){$('form-error').textContent='Select at least one place to import.';return}
    try{
     const done=await api('places-import',{items:chosen});
     $('modal').close();
     showNotice('Imported '+plural(done.added,'organisation')+' from Google Places'+(done.skipped_dup.length?' ('+done.skipped_dup.length+' dup skipped)':'')+(done.skipped_dnc.length?' ('+done.skipped_dnc.length+' DNC blocked)':'')+'.',done.skipped_dnc.length>0);
     await refresh();
    }catch(err){$('form-error').textContent=err.message}
   },'primary'),button('New search',openPlacesSearch));
   nodes.push(acts);
  }
  submitAction=null;modalBackFn=openPlacesSearch;$('modal-back').hidden=false;$('save-action').hidden=true;
  $('modal-title').textContent='Google Places results';$('fields').replaceChildren(...nodes);$('form-error').textContent='';
  return {__keepModal:true};
 });
}
function openOsmLiveSearch(prefill=''){
 const qf=field('query','Business type & city','text');
 qf.querySelector('input').value=prefill||'';
 qf.querySelector('input').placeholder='e.g. furniture shops in Vijayawada, salons in Kochi, gyms in Hyderabad';
 const nf=field('max_results','Max results (1–20)','number');const nn=nf.querySelector('input');nn.min=1;nn.max=20;nn.step=1;nn.value=10;
 const topItems=[el('p','Free live search via OpenStreetMap (ODbL) — supports 24 business types including furniture shops, hospitals, dentists, pharmacies, banks, hotels, restaurants, salons, gyms, supermarkets, electronics, jewellers, clothes, hardware, car showrooms & real estate.'),qf,nf];
 if(state?.places?.configured){
  topItems.push(button('Switch to Google Places (BYOK)',openPlacesSearch));
 }
 openForm('Find new leads (Free · OpenStreetMap)',topItems,async d=>{
  const res=await api('osm-search',{query:d.query,max_results:Number(d.max_results)});
  const list=res.results||[],p=res.parsed||{};
  const nodes=[
   el('p',plural(list.length,'organisation')+' found for '+p.category+' in '+p.city+', '+p.region),
   el('small','Sorted by public IT-readiness signals (website listed, 24/7, beds). Not AI-qualified yet — check items you want to research with Qwen.','muted'),
  ];
  if(!list.length){
   nodes.push(el('p','No named OpenStreetMap listings found for that query in '+p.city+'. Try another city or configure Google Places (BYOK) in AI Research.','empty'));
  }else{
   const wrap=el('div',undefined,'places-list');
   const picks=[];
   for(const item of list){
    const row=el('div',undefined,'places-item'+(item.dnc_match?' blocked':''));
    const cb=document.createElement('input');cb.type='checkbox';
    cb.disabled=Boolean(item.dnc_match||item.duplicate_of);
    cb.checked=!cb.disabled;
    const body=el('div',undefined,'places-item-body');
    const meta=[item.category,item.address,item.hours].filter(Boolean).join(' · ');
    body.append(el('strong',item.name),el('small',meta));
    const tags=el('div',undefined,'service-tags');
    if(item.dnc_match)tags.append(el('span','DNC match: '+item.dnc_match,'tag blocked'));
    else if(item.duplicate_of)tags.append(el('span','Duplicate of: '+item.duplicate_of,'tag warn'));
    for(const sig of (item.fit_signals||[]))tags.append(el('span',sig,sig==='Website listed'?'tag ready':'tag'));
    const links=el('div',undefined,'dossier-actions');
    if(item.website){const wa=el('a','Website ↗','dossier-link-btn');wa.href=item.website;wa.target='_blank';wa.rel='noopener noreferrer';links.append(wa)}
    if(item.osm_url){const ma=el('a','OpenStreetMap ↗','dossier-link-btn');ma.href=item.osm_url;ma.target='_blank';ma.rel='noopener noreferrer';links.append(ma)}
    if(tags.children.length)body.append(tags);
    if(links.children.length)body.append(links);
    row.append(cb,body);wrap.append(row);picks.push({cb,item});
   }
   nodes.push(wrap);
   const acts=el('div',undefined,'dossier-actions');
   acts.append(button('Import selected',async()=>{
    const chosen=picks.filter(x=>x.cb.checked).map(x=>x.item);
    if(!chosen.length){$('form-error').textContent='Select at least one organisation to import.';return}
    try{
     const done=await api('osm-import',{items:chosen});
     $('modal').close();
     showNotice('Imported '+plural(done.added,'organisation')+' from OpenStreetMap'+(done.skipped_dup.length?' ('+done.skipped_dup.length+' dup skipped)':'')+(done.skipped_dnc.length?' ('+done.skipped_dnc.length+' DNC blocked)':'')+'.',done.skipped_dnc.length>0);
     await refresh();
    }catch(err){$('form-error').textContent=err.message}
   },'primary'),button('New search',()=>openOsmLiveSearch(d.query)));
   nodes.push(acts);
  }
  submitAction=null;modalBackFn=()=>openOsmLiveSearch(d.query);$('modal-back').hidden=false;$('save-action').hidden=true;
  $('modal-title').textContent='OpenStreetMap results';$('fields').replaceChildren(...nodes);$('form-error').textContent='';
  return {__keepModal:true};
 });
}
$('osm-live-btn').onclick=()=>openOsmLiveSearch($('smart-input').value.trim());
$('board-find-btn').onclick=()=>openOsmLiveSearch($('search').value.trim());
$('places-search-btn').onclick=openPlacesSearch;
$('edit-profile').onclick=()=>{
 const p=state.research.profile,fields=[field('company','Company name'),field('services','Services (one per line)','textarea'),field('ideal_client','Ideal customer profile','textarea')];
 fields[0].querySelector('input').value=p?.company||'';fields[1].querySelector('textarea').value=p?.services.join('\n')||'';fields[2].querySelector('textarea').value=p?.ideal_client||'';
 openForm('Company intelligence',fields,d=>api('profile',d));
};
$('new-campaign').onclick=()=>{
 const limit=field('limit_count','Maximum results (1–20)','number');const n=limit.querySelector('input');n.min=1;n.max=20;n.value=10;
 const regionField=field('region','Region','select',(state.research.regions||['Andhra Pradesh']).map(r=>[r,r]));
 const cityField=field('city','City / hub (optional — faster Overpass)','select',[['','Entire state (slower on public Overpass)']]);
 cityField.querySelector('select').required=false;
 const srcField=field('source','Discovery source','select',[['DEMO','Synthetic sandbox'],['OVERPASS','OpenStreetMap Overpass (India public directory)'],['WIKIDATA','Wikidata public organisation records']]);
 const offset=field('query_offset','Wikidata page offset (0–500)','number');const off=offset.querySelector('input');off.min=0;off.max=500;off.value=0;
 const subField=field('include_subclasses','Wikidata subclass match','select',[['no','Exact class match (faster)'],['yes','Include subclasses (wider coverage)']]);
 const approveField=field('approve_public_source','Allow public organisation discovery?','select',[['no','No — synthetic only'],['yes','Yes — allow organisation-level public discovery']]);
 const syncCities=()=>{
  const reg=regionField.querySelector('select').value;
  const sel=cityField.querySelector('select');
  sel.replaceChildren(new Option('Entire state (slower on public Overpass)',''));
  for(const c of (state.research.cities?.[reg]||[]))sel.append(new Option(c+' (fast bounding box)',c));
 };
 const syncSource=()=>{
  const src=srcField.querySelector('select').value;
  cityField.hidden=src!=='OVERPASS';
  offset.hidden=src!=='WIKIDATA';
  subField.hidden=src!=='WIKIDATA';
  approveField.hidden=src==='DEMO';
 };
 regionField.querySelector('select').onchange=syncCities;
 srcField.querySelector('select').onchange=syncSource;
 syncCities();syncSource();
 const items=[field('title','Campaign name'),field('sector','Industry','select',state.research.sectors.map(s=>[s.id,s.name])),regionField,srcField,cityField,limit,offset,subField,approveField];
 openForm('New discovery campaign',items,d=>{if((d.source==='WIKIDATA'||d.source==='OVERPASS')&&d.approve_public_source!=='yes')throw Error('Confirm public-source discovery or choose Synthetic.');return api('campaign',{...d,city:d.source==='OVERPASS'?(d.city||''):'',limit_count:Number(d.limit_count),query_offset:Number(d.query_offset||0),include_subclasses:d.include_subclasses==='yes',approve_public_source:d.approve_public_source==='yes'})})
};
function extractListedWebsite(text){
 const m=String(text||'').match(/Listed website \(not checked\):\s*(https?:\/\/[^\s]+?)\.?(?:\s|$)/i);
 return m?m[1].replace(/\.$/,''):'';
}
function openWebsiteAudit(l,prefill='',backFn=null){
 const urlField=field('url','Official public website URL','url');
 urlField.querySelector('input').value=prefill||'';
 urlField.querySelector('input').placeholder='https://examplehospital.in';
 openForm('Website digital gap audit · '+l.name,[el('p','Checks HTTPS, mobile viewport, SEO description, booking/portal cues, contact page, and outdated copyright year. Respects robots.txt and redacts contact info.'),urlField],async d=>{
  const res=await api('audit-website',{url:d.url.trim()});
  const nodes=[];
  if(res.title)nodes.push(el('p','Page title: '+res.title,'muted'));
  const gWrap=el('div',undefined,'service-tags');
  for(const g of (res.gaps||[]))gWrap.append(el('span',g,'tag warn'));
  for(const s of (res.strengths||[]))gWrap.append(el('span','✓ '+s,'tag ready'));
  nodes.push(el('h3','Digital gap & pitch signals'),gWrap);
  if(res.contact_url){const cl=el('a','Open public contact page ↗','dossier-link-btn');cl.href=res.contact_url;cl.target='_blank';cl.rel='noopener noreferrer';nodes.push(cl)}
  if(res.excerpt)nodes.push(el('h3','Redacted page excerpt'),el('p',res.excerpt));
  const acts=el('div',undefined,'dossier-actions');
  acts.append(button('Audit another URL',()=>openWebsiteAudit(l,res.url,backFn)));
  nodes.push(acts);
  submitAction=null;modalBackFn=backFn;$('modal-back').hidden=!backFn;$('save-action').hidden=true;
  $('modal-title').textContent='Website audit · '+l.name;$('fields').replaceChildren(...nodes);$('form-error').textContent='';
  return {__keepModal:true};
 },backFn);
}
function dossier(l){
 submitAction=null;modalBackFn=null;$('modal-back').hidden=true;const d=state.reports?.[l.id],r=d?.report, nodes=[];
 const block=(title,value)=>{const b=el('div',undefined,'dossier-block');b.append(el('h3',title),el('p',value));nodes.push(b)};
 const srcType=d?.source||(l.id?.startsWith('osm:')?'OVERPASS':l.id?.startsWith('wd:')?'WIKIDATA':l.source==='Google Places'?'GPLACES':'MANUAL');
 const fallbackUrl=l.id?.startsWith('osm:')?'https://www.openstreetmap.org/'+l.id.slice(4):l.id?.startsWith('wd:')?'https://www.wikidata.org/wiki/'+l.id.slice(3):'';
 if(d){
  block(srcType==='WIKIDATA'?'Structured source snapshot':srcType==='OVERPASS'?'OpenStreetMap source snapshot':'Synthetic source facts',d.evidence);
  block('Collected',istStamp(d.collected));
 }else{
  block('Source record',l.source+' · Imported directly for fast research and qualification.');
 }
 const links=el('div',undefined,'dossier-actions');
 const addLink=(label,href)=>{const a=el('a',label,'dossier-link-btn');a.href=href;a.target='_blank';a.rel='noopener noreferrer';links.append(a)};
 const srcUrl=d?.source_url||fallbackUrl;
 if(srcUrl&&/^https:\/\/www\.(?:wikidata\.org\/wiki\/Q[1-9][0-9]*|openstreetmap\.org\/(?:node|way|relation)\/[1-9][0-9]*)$/.test(srcUrl)){addLink(srcType==='OVERPASS'?'OpenStreetMap ↗':'Wikidata ↗',srcUrl)}
 const listedUrl=extractListedWebsite(d?.evidence||'');
 if(listedUrl&&/^https?:\/\//i.test(listedUrl))addLink('Official website ↗',listedUrl);
 if(srcType!=='DEMO'){
  addLink('Search web ↗','https://www.google.com/search?q='+encodeURIComponent(l.name+' official website'));
  addLink('Public leadership ↗','https://www.google.com/search?q='+encodeURIComponent(l.name+' leadership OR director'));
 }
 if(links.children.length)nodes.push(links);
 if(srcType==='DEMO')block('Source type','Fictional data. Do not use for actual sales.');
 if(r?.status==='HUMAN_REVIEW_REQUIRED'){block('Analysis mode',r.model==='SIMULATED'?'Simulated analysis — not a model result':r.model+(r.duration_ms?` · ${(r.duration_ms/1000).toFixed(1)}s`:''));block('Exact snapshot excerpt',r.evidence_quote);block('Exploratory service hypothesis',r.service_hypothesis);block('Human research question',r.research_question);block('Buying intent','Unknown. No confirmed requirement.');if(r.low_info_quote)nodes.push(el('p','Source snapshot is minimal — validate manually during review.','tag warn'));if(managers.includes(state.user.role)||state.user.role==='EXECUTIVE'){const fb=el('div',undefined,'dossier-actions');fb.append(el('small','Rate AI output:'));for(const [val,lbl] of [['USEFUL','Useful'],['NEEDS_EDIT','Needs edit'],['INACCURATE','Inaccurate']])fb.append(button(lbl,async()=>{try{await api('ai-feedback',{target_kind:'RESEARCH',target_id:l.id,rating:val});$('notice').textContent='AI feedback saved locally.'}catch(err){$('form-error').textContent=err.message}}));nodes.push(fb)}}
 else if(d)block('Research state',(r?.error_code?r.error_code+': ':'')+(r?.message||d.state));
 else block('AI research','Use the links above or click "Audit website gaps" below to inspect their official public website right now.');
 if(srcType!=='DEMO'&&(managers.includes(state.user.role)||state.user.role==='EXECUTIVE')){
  const auditRow=el('div',undefined,'dossier-actions');
  auditRow.append(button('Audit website gaps',()=>openWebsiteAudit(l,listedUrl,()=>dossier(l)),'primary'));
  nodes.push(auditRow);
 }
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
 const filter=$('qual-filter').value,src=$('qual-source-filter').value,term=($('qual-search').value||'').trim().toLowerCase();
 const items=state.leads.map(lead=>({lead,item:q.items[lead.id]})).filter(x=>x.item&&(src==='ALL'||(src==='SYNTHETIC'&&x.item.synthetic)||(src==='ORG'&&!x.item.synthetic))&&(!term||x.lead.name.toLowerCase().includes(term)||x.lead.source.toLowerCase().includes(term))&&(filter==='ALL'||x.item.status===filter||(filter==='HANDOVER'&&x.item.status.startsWith('HANDOVER'))||(filter==='REVIEW'&&['NOT_REVIEWED','RESEARCH_REQUIRED','REVIEW_REQUIRED','FIT_ONLY'].includes(x.item.status))));
 const rank=x=>x.item.status==='READY_FOR_HANDOVER'?0:x.item.status.startsWith('HANDOVER')?1:x.item.status==='DO_NOT_CONTACT'?3:2;
 items.sort((a,b)=>rank(a)-rank(b)||((b.item.review?.score||0)-(a.item.review?.score||0))||a.lead.name.localeCompare(b.lead.name));
 $('qual-cards').replaceChildren();
 for(const {lead:l,item:i} of items){
   const c=el('article',undefined,'panel qual-card');const tags=el('div',undefined,'service-tags');tags.append(el('span',qualLabel(i.status),qualClass(i.status)));if(i.synthetic)tags.append(el('span','Fictional','tag'));
   c.append(tags,el('h3',l.name),scoreView(i),el('p',plural(i.evidence.length,'evidence record')+' · '+(i.handover?'Sales: '+i.handover.sales_name:'Research / review')),button('Open qualification dossier',()=>qualificationDossier(l),'dossier-button'));$('qual-cards').append(c)
 }
 if(!items.length)$('qual-cards').append(el('p','No matching opportunities.','empty'));
}
$('qual-filter').onchange=renderQualCards;$('qual-source-filter').onchange=renderQualCards;$('qual-search').oninput=renderQualCards;
$('edit-rubric').onclick=()=>{
 const q=state.qualification;
 const fields=Object.entries(q.criteria).map(([k,name])=>{const f=field(k,name+' points','number');const n=f.querySelector('input');n.min=0;n.max=100;n.step=1;n.value=q.policy.weights[k];return f});
 const threshold=field('threshold','Handover threshold (50–100)','number');const n=threshold.querySelector('input');n.min=50;n.max=100;n.step=1;n.value=q.policy.threshold;
 fields.push(threshold,el('p','Weights must total 100. Existing unhanded reviews need reapproval after a change.'));
 openForm('Configure qualification rubric',fields,d=>{const weights=Object.fromEntries(Object.keys(q.criteria).map(k=>[k,Number(d[k])]));if(Object.values(weights).reduce((a,b)=>a+b,0)!==100)throw Error('Weights must total 100.');return api('qualification-policy',{weights,threshold:Number(d.threshold)})})
};
function qualificationDossier(l,backFn=null){
 const q=state.qualification,i=q.items[l.id],nodes=[];if(!i)return;
 if(!$('modal').open)lastFocus=document.activeElement;
 submitAction=null;modalBackFn=backFn;$('modal-back').hidden=!backFn;
 nodes.push(el('span',qualLabel(i.status),qualClass(i.status)),scoreView(i));
 if(i.synthetic)nodes.push(el('p','Fictional lead · internal simulation only.','muted'));
 if(i.dnc_name_match)nodes.push(el('span','Advisory: name matches a Do-Not-Contact record — verify before outreach','tag warn'));
 const gates=el('div',undefined,'gates');for(const [key,label] of [['fit','Service fit'],['need','Confirmed need'],['engagement','Requested next step'],['permission','Contact permission'],['score','Current score threshold']])gates.append(el('div',(i.gates[key]?'✓ ':'○ ')+label,i.gates[key]?'gate pass':'gate'));
 nodes.push(gates);
 if(i.review)nodes.push(el('p','Reviewer note: '+i.review.note));
 if(i.handover){nodes.push(el('h3','Internal sales handover'),el('p',i.handover.sales_name+' · '+i.handover.status),el('p',i.handover.note));if(i.handover.resolution)nodes.push(el('p',i.handover.resolution))}
 nodes.push(el('h3','Submitted evidence'));
 if(!i.evidence.length)nodes.push(el('p','No human-submitted evidence yet.','empty'));
 for(const e of i.evidence){const b=el('div',undefined,'evidence-item');b.append(el('strong',q.signals[e.signal]),el('small',e.origin.replaceAll('_',' ')+' · '+e.actor+' · '+istStamp(e.created)),el('p',e.source_ref),el('p',e.excerpt));nodes.push(b)}
 const actions=el('div',undefined,'dossier-actions');const manager=managers.includes(state.user.role);
 if(l.permission!=='BLOCKED'){
   if(!i.handover&&(manager||state.user.role==='EXECUTIVE')){
     actions.append(button('Add evidence',()=>addEvidence(l,false,()=>qualificationDossier(l,backFn))));
     if(manager)actions.append(button('Review and score',()=>qualify(l,()=>qualificationDossier(l,backFn)),'primary'));
   }
   if(i.status==='READY_FOR_HANDOVER'&&manager)actions.append(button('Approve handover',()=>handover(l,()=>qualificationDossier(l,backFn)),'primary'));
   if(i.handover){
      const closedDeal=state.sales?.deals.some(d=>d.id===i.handover.id&&['WON','LOST'].includes(d.stage));
      if(state.user.role==='SALES'&&i.handover.status==='PENDING')actions.append(button('Accept handover',()=>resolveHandover(l,'ACCEPT',()=>qualificationDossier(l,backFn)),'primary'));
      if((manager||state.user.role==='SALES')&&!closedDeal)actions.append(button('Return for review',()=>resolveHandover(l,'RETURN',()=>qualificationDossier(l,backFn))));
      if(closedDeal&&['CEO','HEAD'].includes(state.user.role))actions.append(button('Start new opportunity cycle',()=>openForm('New opportunity cycle · '+l.name,[el('p','Keeps the prior Won/Lost deal immutable in history and opens a fresh qualification cycle requiring updated evidence and explicit permission.'),field('reason','Renewal or repeat-opportunity reason','textarea')],d=>api('opportunity-reopen',{lead:l.id,reason:d.reason}),()=>qualificationDossier(l,backFn)),'primary'));
   }
   actions.append(button('Record do-not-contact',()=>addEvidence(l,true,()=>qualificationDossier(l,backFn)),'danger'));
 }
 nodes.push(actions);
 $('modal-title').textContent=l.name;$('fields').replaceChildren(...nodes);$('form-error').textContent='';$('save-action').hidden=true;if(!$('modal').open)$('modal').showModal()
}
function addEvidence(l,block,backFn=null){
 const q=state.qualification,i=q.items[l.id],options=Object.entries(q.signals).filter(([k])=>block?k==='OPT_OUT':k!=='OPT_OUT');
 const directSet=new Set(q.direct_signals||['NEED','ENGAGEMENT','AUTHORITY','BUDGET','TIMELINE','PERMISSION']);
 const allOrigins=i.synthetic?[['SYNTHETIC','Sample scenario']]:(block?[['PROSPECT_COMMUNICATION','Direct prospect communication'],['RESEARCH_NOTE','Reported restriction']]:[['PUBLIC_WEBSITE','Public company website'],['PUBLIC_DIRECTORY','Public directory'],['PROSPECT_COMMUNICATION','Direct prospect communication'],['RESEARCH_NOTE','Researcher observation']]);
 const sigField=field('signal','Evidence type','select',options);
 const orgField=field('origin','Source type','select',allOrigins);
 const srcField=field('source_ref','Source URL or redacted reference'),excField=field('excerpt','Evidence excerpt or observation','textarea');
 const fetchBtn=(!i.synthetic&&!block)?button('Fetch public page summary (robots.txt + redacted)',async()=>{const u=srcField.querySelector('input').value.trim();if(!u){$('form-error').textContent='Enter a public website URL first.';return}$('form-error').textContent='';try{const res=await api('fetch-page-summary',{url:u});excField.querySelector('textarea').value=res.excerpt;showNotice('Fetched redacted public snippet — review carefully before checking attestation.')}catch(err){$('form-error').textContent=err.message}}):null;
 const syncOrigins=()=>{
  const sig=sigField.querySelector('select').value;
  const valid=i.synthetic?allOrigins:(block?allOrigins:(directSet.has(sig)?allOrigins.filter(([k])=>k==='PROSPECT_COMMUNICATION'):allOrigins));
  const sel=orgField.querySelector('select'),prev=sel.value;
  sel.replaceChildren(...valid.map(([v,t])=>new Option(t,v)));
  if(valid.some(([v])=>v===prev))sel.value=prev;
  if(fetchBtn)fetchBtn.hidden=directSet.has(sig);
 };
 sigField.querySelector('select').onchange=syncOrigins;syncOrigins();
 const fields=[];
 if(l.permission==='APPROVED'&&!block)fields.push(el('p','Warning: adding new evidence resets current contact permission until a manager re-reviews the dossier.','tag warn'));
 fields.push(el('p',block?'This permanently blocks contact, removes the assignment and cancels any active handover.':'Record a redacted source excerpt. Direct buying signals automatically limit source type to direct prospect communication.'));
 fields.push(sigField,orgField,srcField);
 if(fetchBtn)fields.push(fetchBtn);
 fields.push(excField,checkRow('attested','I checked this source and removed personal contact data.'));
 openForm(block?'Record do-not-contact':'Add evidence',fields,d=>{if(d.attested!=='yes')throw Error('Please check the confirmation box first.');return api('evidence',{...d,lead:l.id,attested:true})},backFn)
}
function qualify(l,backFn=null){
 const q=state.qualification,i=q.items[l.id],refs=i.review?.references||{};
 const fields=[el('p','Select only evidence that you have personally reviewed. Unselected criteria receive zero points.')];
 for(const [key,name] of Object.entries(q.signals)){
  if(key==='OPT_OUT')continue;
  const opts=[['','Not established'],...i.evidence.filter(e=>e.signal===key).map(e=>[e.id,e.excerpt.slice(0,90)+' · '+e.source_ref.slice(0,40)])];
  const f=field(key,name+(q.criteria[key]?' · '+q.policy.weights[key]+' pts':''),'select',opts);const select=f.querySelector('select');select.required=false;select.value=refs[key]||'';fields.push(f)
 }
 fields.push(field('note','Qualification review note','textarea'));
 openForm('Review qualification · '+l.name,fields,d=>{const references={};for(const key of Object.keys(q.signals))if(key!=='OPT_OUT'&&d[key])references[key]=d[key];return api('qualify',{lead:l.id,references,note:d.note})},backFn)
}
function handover(l,backFn=null){
 const sales=state.team.filter(m=>m.role==='SALES'&&m.active).map(m=>[m.id,m.name]);
 if(!sales.length){$('notice').textContent='Create an active sales closer first.';$('modal').close();return}
 openForm('Approve internal handover',[el('p','This assigns the opportunity internally. It does not send an email, make a call or authorise automatic outreach.'),field('sales_id','Sales closer','select',sales),field('note','Handover brief','textarea')],d=>api('handover',{...d,lead:l.id}),backFn)
}
function resolveHandover(l,action,backFn=null){
 openForm(action==='ACCEPT'?'Accept sales handover':'Return for review',[field('note',action==='ACCEPT'?'Next internal action':'Reason for return','textarea')],d=>api('handover-resolve',{...d,lead:l.id,action}),backFn)
}
const workLabels={OPEN:'Open',RETURNED:'Returned',SUBMITTED:'Awaiting review',APPROVED:'Approved',CANCELLED:'Cancelled'};
const kindLabels={RESEARCH:'Research',INTERNAL_REVIEW:'Internal review',FOLLOW_UP:'Follow-up planning'};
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
  b.append(el('small',d.date===w.today?'Today':d.date.slice(5)),el('strong',plural(d.tasks,'task')),el('small',plural(d.assignments,'assignment')));b.setAttribute('aria-pressed',String(workDate===d.date));$('work-calendar').append(b)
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
 const f=$('work-filter').value,term=($('work-search').value||'').trim().toLowerCase();
 $('work-date-filter').textContent=workDate?'Showing tasks due '+workDate+' (IST).':'';
 const tasks=w.tasks.filter(t=>(!workDate||t.due_day===workDate)&&(!term||t.title.toLowerCase().includes(term)||t.lead_name.toLowerCase().includes(term)||t.details.toLowerCase().includes(term))&&(f==='ALL'||f==='OVERDUE'&&t.overdue||f==='ACTIONABLE'&&['OPEN','RETURNED'].includes(t.state)||t.state===f));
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
 const d=field('due','Due date and time (IST)','datetime-local');d.querySelector('input').value=plusMinutesLocal(state.as_of||Math.floor(Date.now()/1000),15);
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
$('work-filter').onchange=renderWorkTasks;$('work-search').oninput=renderWorkTasks;
$('work-show-all').onclick=()=>{workDate=null;renderWorkstation()};

const emailStates={QUEUED:'Queued for local AI',RUNNING:'Generating',DRAFT:'Draft',SUBMITTED:'Awaiting approval',RETURNED:'Returned for revision',APPROVED:'Content approved',ERROR:'Generation error',CANCELLED:'Cancelled'};
function renderEmail(){
 const e=state.email,manager=managers.includes(state.user.role);
 for(const id of ['email-metrics','email-campaigns','email-drafts','email-reply-stats'])$(id).replaceChildren();
 const old=$('email-campaign-filter').value;
 $('email-campaign-filter').replaceChildren(new Option('All campaigns','ALL'));
 $('email-new-campaign').hidden=!manager;
 if(!e)return;
 for(const c of e.campaigns)$('email-campaign-filter').append(new Option(c.title,c.id));
 $('email-campaign-filter').value=e.campaigns.some(c=>c.id===old)?old:'ALL';
 $('email-new-campaign').disabled=!e.services.length;
 $('email-new-draft').disabled=!e.campaigns.length||!state.workstation?.assignments.length;
 const ds=e.drafts;
 for(const [label,count] of [['Draft records',ds.length],['AI queued / running',ds.filter(d=>['QUEUED','RUNNING'].includes(d.state)).length],['Awaiting approval',ds.filter(d=>d.state==='SUBMITTED').length],['Content approved',ds.filter(d=>d.state==='APPROVED'&&d.permission_current).length],['Recorded replies',ds.reduce((a,d)=>a+d.replies.length,0)]]){
  const m=el('div',undefined,'metric');m.append(el('small',label),el('strong',count));$('email-metrics').append(m)
 }
 for(const c of e.campaigns){
  const box=el('article',undefined,'panel campaign-card');box.append(el('span',e.templates[c.template],'tag'),el('h3',c.title),el('p',c.service+' · '+c.company));
  const stats=el('div',undefined,'work-stat-grid');for(const [label,n] of [['Drafts',c.draft_count],['AI pending',c.queued],['In review',c.review],['Approved',c.approved],['Replies',c.replies]]){const d=el('div');d.append(el('strong',n),el('small',label));stats.append(d)}box.append(stats,button('View drafts',()=>{$('email-campaign-filter').value=c.id;renderEmailDrafts()}));$('email-campaigns').append(box)
 }
 workEmpty($('email-campaigns'),e.campaigns,manager?'Create a campaign using one of your service profiles.':'No email campaigns have been created by your manager.');
 for(const [key,label] of Object.entries(e.reply_labels)){const item=el('div');item.append(el('strong',ds.reduce((n,d)=>n+d.replies.filter(r=>r.classification===key).length,0)),el('small',label));$('email-reply-stats').append(item)}
 renderEmailDrafts()
}
function renderEmailDrafts(){
 const e=state?.email,root=$('email-drafts');root.replaceChildren();if(!e)return;
 const campaign=$('email-campaign-filter').value,filter=$('email-state-filter').value,term=($('email-search').value||'').trim().toLowerCase();
 const ds=e.drafts.filter(d=>(campaign==='ALL'||d.campaign_id===campaign)&&(filter==='ALL'||d.state===filter)&&(!term||d.lead_name.toLowerCase().includes(term)||d.subject.toLowerCase().includes(term)||d.campaign_title.toLowerCase().includes(term)));
 for(const d of ds){
  const box=el('article',undefined,'panel qual-card email-card');const tags=el('div',undefined,'service-tags');
  tags.append(el('span',emailStates[d.state],d.state==='APPROVED'&&d.permission_current?'tag ready':['CANCELLED','ERROR'].includes(d.state)?'tag warn':'tag'),el('span',d.mode==='QWEN'?'Local Qwen':'Template','tag'));
  box.append(tags,el('h3',d.lead_name),el('small',d.source+' · '+d.assignee_name),el('p',d.campaign_title+' · '+d.service),el('strong',d.subject||'Draft not prepared'),el('p',d.body?d.body.slice(0,160)+(d.body.length>160?'…':''):d.last_note,'email-preview'),el('small',d.permission_current?'Reviewed permission recorded':'Contact permission not currently approved'),el('small',plural(d.replies.length,'recorded reply','recorded replies')+(d.followup_task?' · Follow-up task '+humanLabel(d.followup_state):'')),button('Open draft',()=>emailDetail(d),'dossier-button'));root.append(box)
 }
 workEmpty(root,ds,'No drafts match this view.')
}
function emailDetail(d){
 const e=state.email,manager=managers.includes(state.user.role),current=state.workstation.assignments.some(a=>a.lead_id===d.lead_id&&a.member_id===d.assignee);
 submitAction=null;const nodes=[el('span',emailStates[d.state],'tag'),el('p',d.mode==='QWEN'?'Model-assisted text is unverified. Review every claim.':'Reusable template · editable text.'),el('p',d.source+' · '+d.campaign_title+' · '+d.service),el('p','Internal content only; no message is sent.')];
 const preview=el('div',undefined,'email-letter');preview.append(el('h3',d.subject||'No subject'),el('p',d.body||d.last_note));nodes.push(preview,el('p','Revision '+d.revision+' · '+d.last_note),el('p',d.permission_current?'Current reviewed permission exists. This does not authorize automated sending.':'Approval and follow-up planning require current reviewed permission evidence.'));
 const actions=el('div',undefined,'dossier-actions');
 if(current&&d.state!=='CANCELLED'){
  if(['DRAFT','RETURNED','ERROR'].includes(d.state))actions.append(button('Edit content',()=>emailEdit(d)));
  if(['DRAFT','RETURNED'].includes(d.state))actions.append(button('Submit for review',()=>emailTransition(d,'SUBMIT'),'primary'));
  if(manager&&d.state==='SUBMITTED'){
    if(d.permission_current)actions.append(button('Approve content',()=>emailTransition(d,'APPROVE'),'primary'));
    actions.append(button('Return for revision',()=>emailTransition(d,'RETURN')))
  }
  if(manager&&d.state==='ERROR'&&d.mode==='QWEN')actions.append(button('Retry local Qwen',()=>emailTransition(d,'RETRY')));
  if(d.state==='APPROVED'&&d.permission_current&&!d.followup_task)actions.append(button('Plan follow-up task',()=>emailSchedule(d),'primary'));
  if(manager)actions.append(button('Cancel draft',()=>emailTransition(d,'CANCEL'),'danger'));
 }
 if(current)actions.append(button('Record response',()=>emailReply(d)));
 nodes.push(actions);
 if(d.followup_task)nodes.push(el('p','Follow-up in Daily workstation: '+humanLabel(d.followup_state)));
 if(d.mode==='QWEN'&&d.state!=='CANCELLED'){const fb=el('div',undefined,'dossier-actions');fb.append(el('small','Rate AI draft:'));for(const [val,lbl] of [['USEFUL','Useful'],['NEEDS_EDIT','Needs edit'],['INACCURATE','Inaccurate']])fb.append(button(lbl,async()=>{try{await api('ai-feedback',{target_kind:'EMAIL_DRAFT',target_id:d.id,rating:val});$('notice').textContent='AI feedback saved locally.'}catch(err){$('form-error').textContent=err.message}}));nodes.push(fb)}
 nodes.push(el('h3','Response records'));
 if(!d.replies.length)nodes.push(el('p','No recorded responses.','empty'));
 for(const r of d.replies){const a=el('div',undefined,'event');a.append(el('strong',e.reply_labels[r.classification]),el('small',r.actor_name+' · '+istStamp(r.happened_at)),el('p',r.note));nodes.push(a)}
 nodes.push(el('h3','Revision & approval history'));
 for(const h of d.history){const item=el('details',undefined,'email-history');item.append(el('summary',humanLabel(h.event)+' · Revision '+h.revision+' · '+h.actor_name),el('small',istStamp(h.created)),el('p',h.note));if(h.subject){item.append(el('strong',h.subject),el('p',h.body,'email-preview'))}nodes.push(item)}
 $('modal-title').textContent=d.lead_name+' · Email draft';$('fields').replaceChildren(...nodes);$('form-error').textContent='';$('save-action').hidden=true;if(!$('modal').open)$('modal').showModal()
}
function emailEdit(d){
 const sub=field('subject','Subject'),body=field('body','Plain-text body','textarea');sub.querySelector('input').value=d.subject;sub.querySelector('input').maxLength=160;const ta=body.querySelector('textarea');ta.value=d.body;ta.maxLength=1800;body.className='email-editor';
 const hint=el('small','','word-hint');const countWords=()=>{const n=ta.value.trim()?ta.value.trim().split(/\s+/).length:0;hint.textContent=n+' word(s) · Target under 100 words';hint.className=n>100?'word-hint warn':'word-hint'};ta.oninput=countWords;countWords();body.append(hint);
 openForm('Edit email draft',[el('p','Verify the company and service. No personal contacts, links, phone numbers, HTML, invented requirements or promises.'),sub,body,field('note','Reason for revision','textarea')],p=>api('email-edit',{...p,draft:d.id,revision:d.revision}),()=>emailDetail(d))
}
function emailTransition(d,action){
 const labels={SUBMIT:'Submit draft',APPROVE:'Approve content only',RETURN:'Return for revision',CANCEL:'Cancel email preparation',RETRY:'Retry local generation'};
 const fields=[el('p',action==='APPROVE'?'Content approval only. No email will be sent. Check every statement and the current reviewed permission.':action==='CANCEL'?'Cancels this plan and its unfinished linked follow-up task.':'Internal workflow; no email delivery.'),field('note','Review note','textarea')];
 if(['SUBMIT','APPROVE'].includes(action))fields.push(field('attested','Content check','select',[['no','Not checked'],['yes','I checked the facts and redacted wording']]));
 openForm(labels[action],fields,p=>api('email-transition',{draft:d.id,revision:d.revision,action,note:p.note,attested:p.attested==='yes'}))
}
function emailSchedule(d){
 const due=field('due','Due date and time (IST)','datetime-local');due.querySelector('input').value=plusMinutesLocal(state.as_of||Math.floor(Date.now()/1000),15);
 openForm('Plan internal follow-up',[el('p','Creates a review task in Daily workstation, not a scheduled delivery.'),due,field('note','Review instructions','textarea')],p=>api('email-schedule',{...p,draft:d.id,revision:d.revision}),()=>emailDetail(d))
}
function emailReply(d){
 const when=field('happened','Time of completed response (IST)','datetime-local');when.querySelector('input').value=state.workstation.now_local;
 openForm('Record redacted response',[el('p','Only record a response that actually occurred, or a fictional reply for synthetic records. A reply does not confirm a purchase or authorize contact. If a stop request is unclear, hold for review. Possible stop wording also causes a review hold, even if No is selected.'),field('classification','Human classification','select',Object.entries(state.email.reply_labels)),field('stop','Does the reply ask to stop contact?','select',[['UNCERTAIN','Unclear — hold for review'],['YES','Yes — block contact'],['NO','No — checked manually']]),when,field('note','Redacted response summary','textarea'),field('attested','Declaration','select',[['no','Not confirmed'],['yes','I reviewed the response and removed personal information']])],p=>api('email-reply',{...p,draft:d.id,attested:p.attested==='yes'}))
}
$('email-new-campaign').onclick=()=>openForm('New service campaign',[field('title','Campaign name'),field('service','Company service','select',state.email.services.map(s=>[s,s])),field('template','Reusable template','select',Object.entries(state.email.templates)),el('p','One service and template per campaign. The company and service are snapshotted; existing drafts are not overwritten.')],p=>api('email-campaign',p));
$('email-new-draft').onclick=()=>{
 const assignments=state.workstation.assignments,drafts=state.email.drafts,available=state.email.campaigns;
 if(!assignments.length||!available.length)return;
 const c=field('campaign','Service campaign','select',available.map(x=>[x.id,x.title]));
 const chosen=$('email-campaign-filter').value;if(available.some(x=>x.id===chosen))c.querySelector('select').value=chosen;
 const leads=field('lead','Assigned organisation','select',[]);
 const update=()=>{const cid=c.querySelector('select').value;const select=leads.querySelector('select');select.replaceChildren();for(const a of assignments.filter(a=>!drafts.some(d=>d.campaign_id===cid&&d.lead_id===a.lead_id&&d.state!=='CANCELLED')))select.append(new Option(a.name+' · '+a.source,a.lead_id));if(!select.options.length)select.append(new Option('No available organisations',''))};
 c.querySelector('select').onchange=update;update();
 openForm('Prepare internal email draft',[c,leads,field('mode','Draft preparation','select',[['TEMPLATE','Reusable template — immediate'],['QWEN','Local Qwen — queued for office worker']]),el('p','No contact addresses needed. For local AI, run the matching synthetic or live office worker mode. No delivery service exists.')],p=>api('email-draft',p))
}
$('email-refresh').onclick=refresh;$('email-campaign-filter').onchange=renderEmailDrafts;$('email-state-filter').onchange=renderEmailDrafts;$('email-search').oninput=renderEmailDrafts;

const dealLabels={DISCOVERY:'Discovery',PROPOSAL:'Proposal',NEGOTIATION:'Negotiation',WON:'Won',LOST:'Lost',CANCELLED:'Cancelled'};
const quoteLabels={DRAFT:'Draft',SUBMITTED:'Awaiting approval',APPROVED:'Approved',RETURNED:'Returned',SUPERSEDED:'Superseded',CANCELLED:'Cancelled',ACCEPTED:'Acceptance recorded'};
function salesSourceMatch(source){const f=$('sales-source-filter').value;return f==='ALL'||(f==='SYNTHETIC'&&syntheticSource(source))||(f==='ORG'&&!syntheticSource(source))}
function salesSummaryCard(summary,label){
 const box=el('article',undefined,'panel sales-summary');box.append(el('h3',label));
 const metrics=el('div',undefined,'sales-value-pair');
 for(const [name,value] of [['Open approved quote value',rupees(summary.forecast_minor)],['Recorded won contract value',rupees(summary.won_minor)]]){
   const a=el('div');a.append(el('small',name),el('strong',value));metrics.append(a)
 }
 const counts=el('div',undefined,'work-stat-grid');for(const [name,n] of [['Open deals',summary.open],['Won',summary.won],['Lost',summary.lost],['Closing review',summary.pending_close],['Cancelled',summary.cancelled]]){
   const a=el('div');a.append(el('strong',n),el('small',name));counts.append(a)
 }
 box.append(metrics,counts);
 if(summary.lost){const reasons=el('div',undefined,'sales-loss');reasons.append(el('small','Recorded loss reasons'));for(const [k,n] of Object.entries(summary.loss_reasons)){if(n)reasons.append(el('span',state.sales.loss_reasons[k]+' · '+n,'tag'))}box.append(reasons)}
 return box
}
function renderSales(){
 const s=state.sales,manager=managers.includes(state.user.role);
 for(const id of ['sales-metrics','sales-incoming','sales-board','sales-meetings','sales-team'])$(id).replaceChildren();
 $('sales-team-panel').hidden=!manager||!s;if(!s)return;
 $('sales-metrics').append(salesSummaryCard(s.synthetic,'Fictional simulation'),salesSummaryCard(s.organisations,'Organisation records'));
 for(const h of s.incoming.filter(x=>salesSourceMatch(x.source))){
  const c=el('article',undefined,'panel qual-card');c.append(el('span',h.source,'tag'),el('h3',h.lead_name),el('p','Assigned to '+h.sales_name),el('p',h.note));
  const a=el('div',undefined,'dossier-actions');if(state.user.role==='SALES')a.append(button('Accept handover',()=>salesAccept(h,'ACCEPT'),'primary'));a.append(button('Return for review',()=>salesAccept(h,'RETURN')));c.append(a);$('sales-incoming').append(c)
 }
 workEmpty($('sales-incoming'),s.incoming.filter(x=>salesSourceMatch(x.source)),'No pending handovers in this view.');
 renderSalesBoard();
 if(manager)for(const m of s.team){
  const c=el('article',undefined,'panel qual-card');c.append(el('span',m.active?'Active':'Inactive','tag'),el('h3',m.name));
  for(const [label,stats] of [['Fictional',m.synthetic],['Organisations',m.organisations]]){
    c.append(el('small',label),el('p',stats.open+' open · '+stats.won+' won · '+stats.lost+' lost · '+stats.pending_close+' closing review'),el('p','Open approved quote value: '+rupees(stats.forecast_minor)),el('p','Recorded won value: '+rupees(stats.won_minor)))
  }$('sales-team').append(c)
 }
 if(manager)workEmpty($('sales-team'),s.team,'No sales closers yet.')
}
function renderSalesBoard(){
 const s=state?.sales,root=$('sales-board'),meetings=$('sales-meetings');root.replaceChildren();meetings.replaceChildren();if(!s)return;
 const filter=$('sales-stage-filter').value;const deals=s.deals.filter(d=>salesSourceMatch(d.source)&&(filter==='ALL'||d.stage===filter));
 for(const [stage,label] of Object.entries(dealLabels)){
  if(filter!=='ALL'&&filter!==stage)continue;
  const ds=deals.filter(d=>d.stage===stage);const col=el('section',undefined,'column sales-column');const heading=el('h3',label);heading.append(el('span',ds.length,'count'));col.append(heading);
  for(const d of ds){
   const c=el('article',undefined,'card');c.append(el('span',d.source,'tag'),el('h3',d.lead_name),el('small',d.sales_name));
   if(d.pending_close)c.append(el('span','Closing review pending','tag warn'));
   if(d.permission==='BLOCKED')c.append(el('span','Do not contact','tag blocked'));
   const p=d.current_proposal;
   if(d.stage==='WON')c.append(el('strong',rupees(d.closed_amount_minor)));
   else if(p)c.append(el('strong',rupees(p.amount_minor)),el('small','Quote v'+p.version+' · '+quoteLabels[p.state]));
   else c.append(el('p','No active quote'));
   c.append(el('small',plural(d.requirements.filter(r=>r.active).length,'active item')),button('Open deal',()=>salesDetail(d),'dossier-button'));col.append(c)
  }
  workEmpty(col,ds,'No deals.');root.append(col)
 }
 const due=deals.flatMap(d=>d.meetings.filter(m=>m.state==='PLANNED').map(m=>({d,m}))).sort((a,b)=>a.m.due_at-b.m.due_at);
 for(const {d,m} of due){const c=el('article',undefined,'panel qual-card');c.append(el('span',m.overdue?'Overdue':'Planned',m.overdue?'tag warn':'tag'),el('h3',s.meeting_kinds[m.kind]),el('p',d.lead_name+' · '+d.sales_name),el('p',m.due_local.replace('T',' ')+' IST · '+m.duration+' min'),el('p',m.agenda),button('Open deal',()=>salesDetail(d)));meetings.append(c)}
 workEmpty(meetings,due,'No planned meetings in this view.')
}
function salesAccept(h,action){
 openForm(action==='ACCEPT'?'Accept qualified handover':'Return qualified handover',[el('p',h.lead_name+' · '+h.source),field('note',action==='ACCEPT'?'First internal discovery action':'Reason for return','textarea')],p=>api('handover-resolve',{...p,lead:h.lead_id,action}))
}
function salesAttestation(label='I checked the source and used redacted facts'){
 return checkRow('attested',label)
}
function salesDetail(d){
 const s=state.sales,manager=managers.includes(state.user.role),owner=state.user.role==='SALES',pending=d.pending_close,active=d.actionable&&!pending,p=d.current_proposal;
 submitAction=null;modalBackFn=null;$('modal-back').hidden=true;const nodes=[el('p','LEAD PRO MAX · MOMO IT TECHNOLOGIES — INTERNAL DEAL SUMMARY (NOT AN INVOICE OR CONTRACT)','print-banner'),el('span',dealLabels[d.stage],d.stage==='WON'?'tag ready':d.stage==='CANCELLED'?'tag warn':'tag'),el('p',d.source+' · '+d.sales_name),el('p','Handover: '+d.handover_note),el('p','No customer-facing documents or meetings are sent or booked by this workspace.')];
 if(d.requirements.some(r=>r.active&&r.kind==='QUESTION'))nodes.push(el('span','Open questions remain active — clarify scope before final quote','tag warn'));
 if(d.permission==='BLOCKED')nodes.push(el('span','Do not contact','tag blocked'));
 if(d.stage==='WON')nodes.push(el('h3','Recorded contract value: '+rupees(d.closed_amount_minor)),el('p','Not an invoice or receipt.'));
 if(d.close_note)nodes.push(el('p',d.close_note));
 const actions=el('div',undefined,'dossier-actions');
 if(active){
   actions.append(button('+ Requirement',()=>salesReq(d),'primary'),button('+ Meeting plan',()=>salesMeeting(d)));
   if(d.requirements.some(r=>r.active&&r.kind==='CONFIRMED')&&(!p||p.state!=='SUBMITTED'))actions.append(button(p?'New proposal revision':'Prepare proposal',()=>salesProposal(d)));
   if(p?.state==='APPROVED'&&p.valid_until>=s.today)actions.append(button('Record negotiation',()=>salesNegotiation(d)));
   if(owner){
     if(d.stage==='NEGOTIATION'&&p?.state==='APPROVED'&&p.valid_until>=s.today)actions.append(button('Request won closure',()=>salesClose(d,'WON'),'primary'));
     actions.append(button('Request lost closure',()=>salesClose(d,'LOST')));
   }
 }
 if(d.actionable)actions.append(button('Record do-not-contact',()=>{const l=state.leads.find(l=>l.id===d.lead_id);if(l)addEvidence(l,true,()=>salesDetail(d))},'danger'));
 actions.append(button('Print internal summary',()=>window.print()));
 nodes.push(actions);
 if(pending){
  const c=el('div',undefined,'sales-record');c.append(el('span','Manager review required','tag warn'),el('h3','Close as '+pending.outcome),el('p',pending.note),el('p',pending.reason+' · '+pending.source_ref),el('small',pending.actor_name));
  if(pending.outcome==='WON')c.append(el('strong',rupees(pending.amount_minor)));
  if(manager&&d.actionable){
    const a=el('div',undefined,'dossier-actions');if(pending.outcome==='LOST'||(p?.state==='APPROVED'&&p.valid_until>=s.today))a.append(button('Approve closure',()=>salesReviewClose(d,pending,'APPROVE'),'primary'));a.append(button('Return request',()=>salesReviewClose(d,pending,'RETURN')));c.append(a)
  }
  nodes.push(c)
 }
 nodes.push(el('h3','Customer requirements'));
 if(!d.requirements.length)nodes.push(el('p','No closing-stage requirement records yet.','empty'));
 for(const r of d.requirements){const c=el('div',undefined,'sales-record');c.append(el('span',r.active?(r.kind==='CONFIRMED'?'Confirmed':'Open question'):'Archived','tag'),el('p',r.detail),el('small',r.source_ref+' · '+r.actor_name+' · '+istStamp(r.created)));if(active&&r.active)c.append(button('Archive / correct',()=>salesArchive(d,r)));nodes.push(c)}
 nodes.push(el('h3','Meetings and demonstrations'));
 if(!d.meetings.length)nodes.push(el('p','No meeting plans.','empty'));
 for(const m of d.meetings){const c=el('div',undefined,'sales-record');c.append(el('span',m.overdue?'Overdue':humanLabel(m.state),'tag'),el('strong',s.meeting_kinds[m.kind]),el('small',m.due_local.replace('T',' ')+' IST · '+m.duration+' min'),el('p',m.agenda));if(m.resolution)c.append(el('p',m.resolution));if(active&&m.state==='PLANNED'){const a=el('div',undefined,'dossier-actions');a.append(button('Reschedule',()=>salesMeetingChange(d,m,'RESCHEDULE')),button('Record completed',()=>salesMeetingChange(d,m,'COMPLETE')),button('Cancel',()=>salesMeetingChange(d,m,'CANCEL')));c.append(a)}nodes.push(c)}
 nodes.push(el('h3','Proposal and quotation revisions'));
 if(!d.proposals.length)nodes.push(el('p','No proposals. Document a confirmed requirement first.','empty'));
 for(const v of d.proposals){
  const c=el('div',undefined,'sales-record');c.append(el('span',quoteLabels[v.state],'tag'),el('h3','v'+v.version+' · '+v.title),el('strong',rupees(v.amount_minor)),el('small','Valid through '+v.valid_until+' IST · '+v.actor_name),el('p',v.scope),el('p','Terms: '+v.terms));if(v.review_note)c.append(el('p','Review: '+v.review_note));
  if(active&&p?.id===v.id){const a=el('div',undefined,'dossier-actions');if(owner&&v.state==='DRAFT'&&v.valid_until>=s.today)a.append(button('Submit quote',()=>salesQuoteAction(d,v,'SUBMIT'),'primary'));if(manager&&v.state==='SUBMITTED'){if(v.valid_until>=s.today)a.append(button('Approve quote',()=>salesQuoteAction(d,v,'APPROVE'),'primary'));a.append(button('Return quote',()=>salesQuoteAction(d,v,'RETURN')))}c.append(a)}nodes.push(c)
 }
 nodes.push(el('h3','Closure history'));
 if(!d.close_requests.length)nodes.push(el('p','No closure requests.','empty'));
 for(const r of d.close_requests){const c=el('div',undefined,'sales-record');c.append(el('strong',r.outcome+' · '+humanLabel(r.state)),el('p',r.note),el('small',r.source_ref+' · '+r.actor_name+' · '+istStamp(r.created)),el('p',r.review_note));nodes.push(c)}
 nodes.push(el('h3','Deal timeline'));
 for(const ev of d.events){const c=el('div',undefined,'event');c.append(el('strong',humanLabel(ev.event)),el('p',ev.note),el('small',ev.actor_name+' · '+istStamp(ev.created)));if(ev.source_ref&&!isHexId(ev.source_ref))c.append(el('small',ev.source_ref));nodes.push(c)}
 $('modal-title').textContent=d.lead_name+' · Deal workspace';$('fields').replaceChildren(...nodes);$('form-error').textContent='';$('save-action').hidden=true;if(!$('modal').open)$('modal').showModal()
}
function salesReq(d){
 openForm('Document requirement',[el('p','Use a verified, redacted prospect requirement or an open question. Adding or archiving requirements supersedes any existing proposal revision.'),field('kind','Record type','select',[['CONFIRMED','Confirmed by prospect'],['QUESTION','Open question / needs clarification']]),field('detail','Requirement or question','textarea'),field('source','Redacted source reference'),salesAttestation()],p=>api('sales-requirement',{...p,deal:d.id,attested:p.attested==='yes'}))
}
function salesArchive(d,r){
 openForm('Archive requirement',[el('p','Archived records remain in history. Current quotation revisions will need fresh review.'),field('note','Reason for correction','textarea')],p=>api('sales-requirement-archive',{...p,deal:d.id,requirement:r.id}))
}
function salesMeeting(d){
 const due=field('due','Planned start (IST)','datetime-local');due.querySelector('input').value=plusMinutesLocal(state.as_of||Math.floor(Date.now()/1000),30);const duration=field('duration','Length in minutes','number');const n=duration.querySelector('input');n.min=10;n.max=180;n.step=1;n.value=30;
 openForm('Create internal meeting plan',[el('p','This is a staff planning record, not an invitation or external calendar booking.'),field('kind','Meeting type','select',Object.entries(state.sales.meeting_kinds)),due,duration,field('agenda','Redacted agenda','textarea')],p=>api('sales-meeting-create',{...p,deal:d.id,duration:Number(p.duration)}))
}
function salesMeetingChange(d,m,action){
 const fields=[field('note',action==='COMPLETE'?'Attested meeting outcome':'Reason','textarea')];
 if(action==='RESCHEDULE'){const f=field('due','New start (IST)','datetime-local');f.querySelector('input').value=m.due_local;fields.unshift(f)}
 if(action==='COMPLETE')fields.push(salesAttestation('I confirm this meeting occurred (fictional if simulated)'));
 openForm(humanLabel(action)+' meeting plan',fields,p=>api('sales-meeting-change',{...p,deal:d.id,meeting:m.id,action,attested:p.attested==='yes'}))
}
function salesProposal(d){
 const p=d.current_proposal;const title=field('title','Proposal title'),scope=field('scope','Documented scope','textarea'),terms=field('terms','Commercial terms and exclusions','textarea'),amount=field('amount','Proposed total (INR)'),valid=field('valid_until','Valid through (IST)','date');
 valid.querySelector('input').min=state.sales.today;valid.querySelector('input').value=plusDaysIso(state.as_of||Math.floor(Date.now()/1000),30);
 if(p){title.querySelector('input').value=p.title;scope.querySelector('textarea').value=p.scope;terms.querySelector('textarea').value=p.terms;amount.querySelector('input').value=(p.amount_minor/100).toFixed(2);valid.querySelector('input').value=p.valid_until>=state.sales.today?p.valid_until:state.sales.today}
 openForm(p?'Prepare proposal revision':'Prepare internal proposal',[el('p','Enter the exact proposed amount in INR, without commas. No tax, invoice, payment or external document is generated. New versions supersede the previous quote.'),title,scope,terms,amount,valid],x=>api('sales-proposal',{...x,deal:d.id,expected:p?.id||''}))
}
function salesQuoteAction(d,v,action){
 const fields=[el('p','Proposal v'+v.version+' · '+rupees(v.amount_minor)+' · Valid through '+v.valid_until),field('note','Review note','textarea')];
 if(['SUBMIT','APPROVE'].includes(action))fields.push(salesAttestation('I checked the documented scope, amount and terms'));
 openForm(humanLabel(action)+' quotation',fields,p=>api('sales-proposal-transition',{...p,deal:d.id,proposal:v.id,action,attested:p.attested==='yes'}))
}
function salesNegotiation(d){
 openForm('Record negotiation',[el('p','Record an actual documented discussion (fictional for simulation). Any scope or amount change requires a new proposal revision.'),field('source','Redacted source reference'),field('note','Negotiation outcome / next step','textarea'),salesAttestation()],p=>api('sales-negotiation',{...p,deal:d.id,proposal:d.current_proposal.id,attested:p.attested==='yes'}))
}
function salesClose(d,outcome){
 const fields=[el('p',outcome==='WON'?'Only request won closure after documented written acceptance of the exact approved quote. This is not proof of payment.':'Document why the opportunity did not proceed.'),field('reason','Outcome reason','select',outcome==='WON'?[['ACCEPTED_AGREEMENT','Written acceptance / agreement']]:Object.entries(state.sales.loss_reasons)),field('source','Redacted agreement or decision reference'),field('note','Closing evidence summary','textarea'),salesAttestation('I checked the documented outcome; this is not an AI inference')];
 openForm('Request '+outcome.toLowerCase()+' closure',fields,p=>api('sales-close-request',{...p,deal:d.id,outcome,proposal:d.current_proposal?.id||'',attested:p.attested==='yes'}))
}
function salesReviewClose(d,r,action){
 const fields=[el('p',r.outcome+' · '+r.source_ref+' · '+r.note),field('note','Manager review note','textarea')];
 if(action==='APPROVE')fields.push(salesAttestation('I independently checked the recorded outcome and value'));
 openForm(action==='APPROVE'?'Approve final closure':'Return closure request',fields,p=>api('sales-close-review',{...p,deal:d.id,request:r.id,action,attested:p.attested==='yes'}))
}
$('sales-refresh').onclick=refresh;$('sales-source-filter').onchange=renderSales;$('sales-stage-filter').onchange=renderSalesBoard;


// CEO analytics are fetched separately and never delivered to other roles.
async function loadCommand(){
 if(state?.user.role!=='CEO'||view!=='command')return;
 const serial=++commandRequest,csrf=state.user.csrf,source=$('command-source').value,days=$('command-days').value;
 const current=()=>serial===commandRequest&&view==='command'&&state?.user.role==='CEO'&&state.user.csrf===csrf;
 $('command-content').replaceChildren();$('command-status').textContent='Loading executive snapshot…';
 try{
  const d=await api('command-centre?source='+encodeURIComponent(source)+'&days='+encodeURIComponent(days));
  if(!current())return;
  $('command-status').textContent=(source==='SYNTHETIC'?'FICTIONAL SIMULATION — not company performance':'Organisation records — excludes fictional leads')+' · Updated '+istStamp(d.as_of);
  renderCommand(d);
 }catch(e){if(current()){if(e.status===401)signIn();else $('command-status').textContent='Unable to load snapshot: '+e.message}}
}
function commandPanel(title,subtitle){
 const p=el('article',undefined,'panel command-panel');p.append(el('h2',title));if(subtitle)p.append(el('p',subtitle,'command-muted'));return p;
}
function commandStats(items){
 const grid=el('div',undefined,'command-stats');for(const [label,value,detail] of items){const c=el('div',undefined,'command-stat');c.append(el('small',label),el('strong',value));if(detail)c.append(el('small',detail));grid.append(c)}return grid;
}
function commandLink(d,target,filter){
 if(target==='sales'){$('sales-source-filter').value=d.source;$('sales-stage-filter').value='ALL';renderSales()}
 if(target==='qualification'){$('qual-filter').value=filter||'ALL';renderQualCards()}
 if(target==='workstation'){workDate=null;$('work-filter').value=filter||'ALL';renderWorkstation()}
 if(target==='email'){$('email-state-filter').value=filter||'ALL';$('email-campaign-filter').value='ALL';renderEmail()}
 setView(target);
}
function commandBars(data,maximum){
 const list=el('div',undefined,'command-bars');
 for(const [label,n] of data){const row=el('div',undefined,'command-bar');const title=el('div',undefined,'command-bar-label');title.append(el('span',label),el('strong',n));const bar=el('progress');bar.max=Math.max(1,maximum);bar.value=n;bar.setAttribute('aria-label',label+': '+n);row.append(title,bar);list.append(row)}return list;
}
function renderCommand(d){
 const root=$('command-content'),p=d.period,s=d.sales,r=d.research,c=d.campaigns,w=d.work,e=d.email,q=d.qualification,h=d.worker;
 const summary=el('div',undefined,'command-highlights'),prev=d.previous_period||{};
 const deltaChip=(cur,old,fmt=v=>String(v))=>{if(old===undefined||old===null)return null;const diff=cur-old;const cls=diff>0?'delta-chip up':diff<0?'delta-chip down':'delta-chip';return el('span',(diff>0?'+':'')+fmt(diff)+' vs prior '+d.days+'d',cls)};
 for(const [label,value,note,chip] of [['Open quotation value',rupees(s.forecast_minor),s.valid_quotes+' valid approved quotes · current',null],['Won contract value',rupees(p.won_minor),'Selected period · not payment received',deltaChip(p.won_minor,prev.won_minor,rupees)],['Win rate',p.win_rate===null?'—':Math.round(p.win_rate*100)+'%',p.won+' won / '+p.lost+' lost deals · period',deltaChip(p.won,prev.won,v=>v+' won')],['Actionable sales deals',s.open,s.pending+' pending handovers · current',deltaChip(p.accepted,prev.accepted,v=>v+' accepted')]]){
  const card=el('article',undefined,'panel command-kpi');card.append(el('small',label),el('strong',value),el('p',note));if(chip)card.append(chip);summary.append(card);
 }
 root.append(summary);
 const grid=el('div',undefined,'command-split');
 const funnel=commandPanel('Lead-to-sales funnel','All-time distinct lead records that reached each milestone. Includes undated seed records only in simulation.');
 const milestones=[['Recorded leads',d.funnel.discovered],['Human reviewed',d.funnel.reviewed],['Handover approved',d.funnel.handed_over],['Sales accepted',d.funnel.accepted],['Won',d.funnel.won]];
 funnel.append(commandBars(milestones,d.funnel.discovered));
 funnel.append(el('p',d.funnel.discovered?Math.round(100*d.funnel.won/d.funnel.discovered)+'% of recorded leads have a won deal. Historical milestones are not current stages.':'No lead records in this source yet.','command-muted'));
 const trend=commandPanel('Activity over time',d.from+' – '+d.to+' IST · first milestones or recorded deal closures');
 const selector=el('select');selector.setAttribute('aria-label','Activity series');for(const [k,v] of [['discovered','Discovered'],['reviewed','First human review'],['accepted','First sales acceptance'],['won','Won deals'],['lost','Lost deals']])selector.append(new Option(v,k));
 const chart=el('div');const show=()=>{const k=selector.value,max=Math.max(1,...d.trend.map(t=>t[k]));chart.replaceChildren(window.LPMCharts.trendSvg(d.trend,k,max),el('small',d.trend.reduce((a,b)=>a+b[k],0)+' total in selected period','command-muted'));};selector.onchange=show;trend.append(selector,chart);show();
 grid.append(funnel,trend);root.append(grid);
 const action=commandPanel('Management action queue','Current record-based exceptions and approvals. Counts may overlap.');
 const alerts=el('div',undefined,'command-alerts');
 if(!d.alerts.length)alerts.append(el('p','No flagged queues in this snapshot.','empty'));
 for(const a of d.alerts){const row=el('div',undefined,'command-alert');const info=el('div');info.append(el('strong',a.title),el('p',a.detail,'command-muted'));row.append(el('span',a.count,'command-alert-count'),info,button('Review →',()=>commandLink(d,a.department,a.filter)));alerts.append(row)}
 action.append(alerts,el('small','Review links open department filters; non-sales views may include both sources.'));root.append(action);
 const departments=el('div',undefined,'command-departments');
 function dept(title,target,items,sub){const t=commandPanel(title,sub);t.append(commandStats(items),button('Open department →',()=>commandLink(d,target)));departments.append(t)}
 dept('AI research','research',[['Discovery queued',c.QUEUED||0],['Analysis queued',r.queued||0],['Analysis running',r.running||0],['Qwen reports',r.qwen||0],['Simulated reports',r.simulated||0],['No research input',r.without_input||0]],'Current queue and stored analysis results. Seed-only jobs are not actionable.');
 dept('Qualification','qualification',[['Ready for handover',q.READY_FOR_HANDOVER||0],['Confirmed requirement',q.CONFIRMED_REQUIREMENT||0],['Observed gap',q.OBSERVED_GAP||0],['Not reviewed',q.NOT_REVIEWED||0],['Review required',q.REVIEW_REQUIRED||0],['Do not contact',q.DO_NOT_CONTACT||0]],'Current evidence status; no inferred buying intent.');
 dept('Marketing operations','workstation',[['Assigned leads',w.assigned],['Open tasks',w.open_tasks],['Overdue tasks',w.overdue_tasks],['Task approvals due',w.submitted],['Approved tasks',p.tasks_approved,'Period'],['Recorded interactions',p.interactions,'Period']], 'Human activity and supervision.');
 dept('Email intelligence','email',[['AI generated drafts',p.qwen_drafted,'Period'],['Queued',e.QUEUED||0],['Drafts',e.DRAFT||0],['Awaiting approval',e.SUBMITTED||0],['Content approved',e.APPROVED||0],['Delivery','Disabled']], 'Draft preparation only; no messages sent.');
 const pipeline=commandPanel('Sales closing','Current deal records, including historical closures.');pipeline.append(commandBars(['DISCOVERY','PROPOSAL','NEGOTIATION','WON','LOST','CANCELLED'].map(k=>[humanLabel(k),s.stages[k]||0]),Math.max(1,...Object.values(s.stages))),commandStats([['Won contract value',rupees(s.won_minor),'All-time · not cash'],['Pending close',s.pending_close]]),button('Open sales →',()=>commandLink(d,'sales')));departments.append(pipeline);
 const worker=commandPanel('AI worker telemetry','Workspace-wide local worker status · runs 24/7 whenever started.');
 worker.append(el('span',humanLabel(h.status),'tag '+(h.status==='RECENT_HEARTBEAT'?'ready':'warn')),commandStats([['Mode',h.mode||'Unknown'],['Last state',h.state?humanLabel(h.state):'Unknown'],['Schedule','24/7 Always On'],['Source match',h.source_compatible?'Yes':'No'],['Qwen mode match',h.qwen_compatible?'Yes':'No']]),el('p',h.updated===null?'No heartbeat recorded.': 'Last heartbeat: '+istStamp(h.updated)),el('small','Heartbeat older than 180 seconds means the worker is idle or stopped. Start worker.py anytime for continuous 24/7 processing.'),button('Open AI Research →',()=>commandLink(d,'research')));departments.append(worker);
 const infrastructure=commandPanel('Office Connect & backups','Workspace-wide · remote relay and local recovery');
 const infra=d.infrastructure,b=infra?.bridge,bridgeStale=b&&b.state!=='STOPPED'&&(d.as_of-b.updated>360||d.as_of<b.updated);
 const aiq=d.ai_quality||{};
 infrastructure.append(commandStats([['Bridge state',b?(bridgeStale?'Offline / stale':humanLabel(b.state)):'Not connected'],['Remote requests imported',infra?.imported_requests||0],['Backup verification',b?humanLabel(b.backup_status):'Not run'],['AI useful / edit / flag',(aiq.USEFUL||0)+' / '+(aiq.NEEDS_EDIT||0)+' / '+(aiq.INACCURATE||0)]]),b?.backup_status==='ERROR'?el('span','Daily backup failed — run Start-Backup.cmd or worker --diagnose','tag warn'):el('span',''),el('p',b?.last_sync?'Last successful cloud publish: '+istStamp(b.last_sync):'No cloud publish recorded.'),el('p',b?.last_backup?'Last daily verified local backup: '+istStamp(b.last_backup):'No daily bridge backup recorded.'),el('small',b?.error?'Latest bridge issue: '+humanLabel(b.error):'Cloud portal receives aggregate snapshots only. Check the last sync time before relying on remote figures.'));
 departments.append(infrastructure);root.append(departments);
 const workforce=commandPanel('Human workforce','Active and inactive employees; headcount is workspace-wide, workload is for the selected source.');
 workforce.append(commandStats([['Active members',d.headcount.active],['Total members',d.headcount.total],...Object.entries(d.headcount.active_roles).map(([k,n])=>[roles[k],n])]),button('Manage workforce →',()=>commandLink(d,'team')));
 for(const [role,title] of [['EXECUTIVE','Marketing executives'],['SALES','Sales closers']]){
  workforce.append(el('h3',title));const cards=el('div',undefined,'command-people');const people=d.team.filter(m=>m.role===role);
  if(!people.length)cards.append(el('p','No members in this role yet.','empty'));
  for(const m of people){const card=el('article',undefined,'command-person');const head=el('div',undefined,'section-head');head.append(el('h3',m.name),el('span',m.active?'Active':'Inactive','tag'));card.append(head,commandStats(role==='EXECUTIVE'?[['Assigned',m.assigned],['Open tasks',m.open_tasks],['Overdue',m.overdue_tasks],['Review due',m.submitted_tasks],['Approved tasks',m.tasks_approved,'Period'],['Interactions',m.interactions,'Period']]:[['Pending handovers',m.pending_handover],['Open deals',m.open_deals],['Approved quote value',rupees(m.forecast_minor)],['Won / lost',m.won+' / '+m.lost,'Period'],['Won contract value',rupees(m.won_minor),'Period']]));cards.append(card)}workforce.append(cards);
 }
 root.append(workforce);
}
$('command-source').onchange=loadCommand;$('command-days').onchange=loadCommand;$('command-refresh').onclick=refresh;
$('command-export').onclick=()=>{window.location='/api/export/pipeline.csv'};
$('command-backup').onclick=async()=>{const b=$('command-backup');b.disabled=true;try{const r=await api('backup',{});showNotice('Verified backup created: '+r.file);await refresh()}catch(e){showNotice(e.message,true)}finally{b.disabled=false}};
refresh();
