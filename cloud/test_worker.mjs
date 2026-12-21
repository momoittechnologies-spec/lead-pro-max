// D1-compatible SQL facade over actual SQLite; no Cloudflare account or network.
import test from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import relay,{officeHours,validateSnapshot} from './worker.mjs';
import {CLIENT} from './ui.mjs';
import vm from 'node:vm';
const digest=v=>createHash('sha256').update(v).digest('hex');
const origin='https://leadpromax-office.test-account.workers.dev';
const CEO='a'.repeat(64),BRIDGE='b'.repeat(64),ID='1'.repeat(32);
const today=Date.parse('2026-12-20T05:00:00Z');
function fixture(t){
 const db=new DatabaseSync(':memory:');db.exec(readFileSync(new URL('./migrations/0001_office_relay.sql',import.meta.url),'utf8'));
 // D1 prepared statements use the same SQLite SQL/parameters.
 const D1={prepare(sql){
  function prepared(values=[]){return {bind(...v){return prepared(v)},async first(){return db.prepare(sql).get(...values)||null},async run(){return db.prepare(sql).run(...values)},async all(){return {results:db.prepare(sql).all(...values)}}}}
  return prepared();
 }};
 const env={DB:D1,PUBLIC_ORIGIN:origin,CEO_KEY_SHA256:digest(CEO),BRIDGE_KEY_SHA256:digest(BRIDGE)};
 const old=Date.now;let clock=today;Date.now=()=>clock;t.after(()=>{Date.now=old;db.close()});
 const call=async(path,{method='GET',data,headers={},otherEnv=env,host=origin}={})=>{
  const req=new Request(host+path,{method,headers:{...(data!==undefined?{'Content-Type':'application/json','Origin':origin}:{}),...headers},...(data!==undefined?{body:JSON.stringify(data)}:{})});
  const res=await relay.fetch(req,otherEnv);
  return {status:res.status,headers:res.headers,data:res.headers.get('content-type').includes('json')?await res.json():await res.text()};
 };
 const login=async()=>{const r=await call('/api/login',{method:'POST',data:{key:CEO}});assert.equal(r.status,200);return {Cookie:r.headers.get('set-cookie').split(';')[0],'X-CSRF-Token':r.data.csrf}};
 const machine=(path,data)=>call('/api/bridge/'+path,{method:'POST',data,headers:{Authorization:'Bearer '+BRIDGE}});
 const browser=(path,data,h)=>call('/api/'+path,{method:'POST',data,headers:h});
 return {db,env,call,login,machine,browser,advance:seconds=>clock+=seconds*1000,now:()=>Math.floor(clock/1000)};
}
const request={id:ID,sector:'HEALTHCARE',limit_count:5};
const keys=['leads','reviewed','ready','blocked','research_queued','research_errors','qwen_reports','simulated_reports','campaign_queued','assigned','open_tasks','overdue_tasks','draft_queued','approval_queue','pending_handovers','open_deals','won','lost','forecast_minor','won_minor'];
const metrics=Object.fromEntries(keys.map(k=>[k,0]));
function snapshot(now){return {observed:now,bridge_mode:'demo',bridge_state:'READY',worker:{mode:'demo',state:'IDLE',updated:now},synthetic:{...metrics,leads:3},organisation:null,active_members:2,backup_at:null}}
test('locked by default; exact origin, distinct secrets, session and CSRF boundaries',async t=>{
 const f=fixture(t);
 assert.equal((await f.call('/',{otherEnv:{}})).status,503);
 assert.equal((await f.call('/',{otherEnv:{...f.env,BRIDGE_KEY_SHA256:f.env.CEO_KEY_SHA256}})).status,503);
 assert.equal((await f.call('/',{host:'https://wrong.example'})).status,404);
 assert.equal((await f.call('/')).status,200);
 const tracked=await f.call('/?utm_source=chatgpt.com');
 assert.equal(tracked.status,200);
 assert.equal(tracked.data,(await f.call('/')).data);
 assert.equal((await f.call('/api/office?utm_source=chatgpt.com')).status,404);
 assert.equal((await f.call('/api/login?utm_source=chatgpt.com',{method:'POST',data:{key:CEO}})).status,404);
 assert.equal((await f.call('/ui.js?x=1')).status,404);
 assert.equal((await f.call('/api/office')).status,401);
 assert.equal((await f.call('/api/login',{method:'POST',data:{key:BRIDGE}})).status,401);
 assert.equal((await f.machine('claim',{mode:'demo'})).status,200);
 assert.equal((await f.call('/api/bridge/claim',{method:'POST',data:{mode:'demo'},headers:{Authorization:'Bearer '+CEO}})).status,401);
 const h=await f.login();
 assert.match(h.Cookie,/^__Host-lpm_session=[a-f0-9]{64}$/);
 assert.equal((await f.call('/api/office',{headers:h})).status,200);
 assert.equal((await f.browser('request',request,{'Cookie':h.Cookie})).status,403);
 assert.equal((await f.browser('request',request,{...h,Origin:'https://evil.example'})).status,403);
 const h2=await f.login();
 assert.equal((await f.call('/api/office',{headers:h})).status,401);
 assert.equal((await f.call('/api/office',{headers:h2,otherEnv:{...f.env,CEO_KEY_SHA256:digest('c'.repeat(64))}})).status,401);
 assert.equal((await f.browser('logout',{},h2)).status,200);
 assert.equal((await f.call('/api/office',{headers:h2})).status,401);
});
test('queue idempotency, bounded inputs, office-hours claim, lease and stale-token isolation',async t=>{
 const f=fixture(t);const h=await f.login();
 for(const bad of [{...request,sector:'ANY'},{...request,limit_count:21},{...request,source:'WIKIDATA'},{...request,id:[ID]}])assert.equal((await f.browser('request',bad,h)).status,400);
 assert.equal((await f.browser('request',request,h)).status,201);
 assert.equal((await f.browser('request',request,h)).status,200);
 assert.equal((await f.browser('request',{...request,limit_count:6},h)).status,409);
 assert.equal((await f.machine('claim',{mode:'live'})).data.job,null);
 const first=(await f.machine('claim',{mode:'demo'})).data.job;
 assert.equal(first.id,ID);
 assert.equal((await f.machine('claim',{mode:'demo'})).data.job,null);
 assert.equal((await f.browser('cancel',{id:ID},h)).status,409);
 assert.equal((await f.machine('finish',{id:ID,token:'0'.repeat(64),outcome:'IMPORTED'})).status,409);
 f.advance(301);
 const second=(await f.machine('claim',{mode:'local-ai'})).data.job;
 assert.equal(second.id,first.id);assert.notEqual(second.token,first.token);
 assert.equal((await f.machine('finish',{id:ID,token:first.token,outcome:'IMPORTED'})).status,409);
 assert.equal((await f.machine('finish',{id:ID,token:second.token,outcome:'IMPORTED'})).status,200);
 assert.equal((await f.machine('finish',{id:ID,token:second.token,outcome:'IMPORTED'})).status,409);
 assert.equal((await f.call('/api/office',{headers:h})).data.requests[0].state,'IMPORTED');
 f.advance(8*3600);
 assert.equal((await f.machine('claim',{mode:'demo'})).data.job,null);
 assert.equal(officeHours(Date.parse('2026-12-20T11:30:00Z')/1000),false);
 assert.equal(officeHours(Date.parse('2026-12-20T03:30:00Z')/1000),true);
});
test('expired retry exhaustion, same ID review recovery and cancellation only before first claim',async t=>{
 const f=fixture(t);const h=await f.login();
 await f.browser('request',request,h);
 for(let i=0;i<3;i++){assert.ok((await f.machine('claim',{mode:'demo'})).data.job);f.advance(301)}
 assert.equal((await f.machine('claim',{mode:'demo'})).data.job,null);
 assert.equal((await f.call('/api/office',{headers:h})).data.requests[0].state,'REVIEW_REQUIRED');
 assert.equal((await f.browser('retry',{id:ID},h)).status,200);
 assert.equal((await f.browser('cancel',{id:ID},h)).status,409);
 const job=(await f.machine('claim',{mode:'demo'})).data.job;
 assert.equal((await f.machine('finish',{id:ID,token:job.token,outcome:'DEFER'})).status,200);
 assert.equal((await f.browser('cancel',{id:ID},h)).status,409);
 assert.equal((await f.machine('claim',{mode:'demo'})).data.job.id,ID);
 const id2='2'.repeat(32);await f.browser('request',{...request,id:id2},h);
 assert.equal((await f.browser('cancel',{id:id2},h)).status,200);
});
test('snapshot whitelist, optional organisation aggregate, timestamp order and no secret leakage',async t=>{
 const f=fixture(t);const h=await f.login();const s=snapshot(f.now());
 assert.equal(validateSnapshot(s,f.now()),true);
 assert.equal(validateSnapshot({...s,backup_status:'ERROR',bridge_error:'AUTH',imported_requests:4},f.now()),true);
 assert.equal(validateSnapshot({...s,backup_status:'BAD'},f.now()),false);
 for(const invalid of [{...s,lead_names:['test']},{...s,synthetic:{...s.synthetic,body:'private'}},{...s,organisation:{...metrics,won:-1}},{...s,observed:f.now()-601},{...s,worker:{...s.worker,state:'CUSTOM'}}]){
  assert.equal((await f.machine('snapshot',invalid)).status,400);
 }
 assert.equal((await f.machine('snapshot',s)).status,200);
 f.advance(2);const newer={...snapshot(f.now()),organisation:{...metrics,leads:10}};
 assert.equal((await f.machine('snapshot',newer)).status,200);
 await f.machine('snapshot',s);
 const report=(await f.call('/api/office',{headers:h})).data;
 assert.equal(report.snapshot.data.organisation.leads,10);
 assert.equal(report.snapshot.received,f.now());
 assert.equal(JSON.stringify(report).includes(BRIDGE),false);
 assert.equal(JSON.stringify(report).includes(CEO),false);
 assert.equal((await f.browser('clear-snapshot',{},h)).status,200);
 assert.equal((await f.call('/api/office',{headers:h})).data.snapshot,null);
 assert.doesNotThrow(()=>new vm.Script(CLIENT));
});
test('five pending requests maximum and session expiry',async t=>{
 const f=fixture(t);const h=await f.login();
 for(let i=0;i<5;i++)assert.equal((await f.browser('request',{...request,id:String(i).repeat(32)},h)).status,201);
 assert.equal((await f.browser('request',{...request,id:'9'.repeat(32)},h)).status,409);
 // Safe compaction removes only CANCELLED rows older than 30 days.
 assert.equal((await f.browser('cancel',{id:'0'.repeat(32)},h)).status,200);
 assert.equal((await f.browser('archive-requests',{},h)).data.pruned,0);
 f.advance(31*86400);
 assert.equal((await f.call('/api/office',{headers:h})).status,401);
 const hFresh=await f.login();
 assert.equal((await f.browser('archive-requests',{},hFresh)).data.pruned,1);
});
