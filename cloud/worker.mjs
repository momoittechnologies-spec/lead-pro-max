// Separate, single-workspace control plane. No AI inference, emails or real lead data.
import {HTML,CSS,CLIENT} from './ui.mjs';

const SECTORS=new Set(['HEALTHCARE','EDUCATION','HOSPITALITY']);
const MAX_BODY=8192, MAX_PENDING=5, LEASE=300, MAX_ATTEMPTS=3;
const HEX=/^[a-f0-9]{64}$/, ID=/^[a-f0-9]{32}$/;
const MODES=new Set(['demo','local-ai','live']);
const STATES=new Set(['CHECKING','DISCOVERING','ANALYSING','EMAIL_DRAFTING','IDLE','PAUSED_OUTSIDE_HOURS','STOPPED']);
const BACKUP_STATES=new Set(['NOT_RUN','OK','ERROR']);
const BRIDGE_ERRORS=new Set(['','UNAVAILABLE','AUTH','INVALID','CONFLICT']);
const METRICS=['leads','reviewed','ready','blocked','research_queued','research_errors','qwen_reports','simulated_reports','campaign_queued','assigned','open_tasks','overdue_tasks','draft_queued','approval_queue','pending_handovers','open_deals','won','lost','forecast_minor','won_minor'];
const enc=new TextEncoder();
const hex=bytes=>Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,'0')).join('');
const random=()=>hex(crypto.getRandomValues(new Uint8Array(32)));
const digest=async value=>hex(await crypto.subtle.digest('SHA-256',enc.encode(value)));
const nowSeconds=()=>Math.floor(Date.now()/1000);
const eq=async(a,b)=>{if(typeof a!=='string'||typeof b!=='string')return false;const [ha,hb]=await Promise.all([crypto.subtle.digest('SHA-256',enc.encode(a)),crypto.subtle.digest('SHA-256',enc.encode(b))]);if(typeof crypto.subtle.timingSafeEqual==='function')return crypto.subtle.timingSafeEqual(ha,hb);const va=new Uint8Array(ha),vb=new Uint8Array(hb);let n=0;for(let i=0;i<va.length;i++)n|=va[i]^vb[i];return n===0;};
const validOrigin=s=>{if(typeof s!=='string')return false;try{const u=new URL(s);return u.protocol==='https:'&&u.origin===s&&!u.username&&!u.password&&!u.port&&/^[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?\.[a-z]{2,}$/.test(u.hostname)&&u.hostname!=='localhost';}catch{return false;}};
const configured=async env=>validOrigin(env.PUBLIC_ORIGIN)&&HEX.test(env.CEO_KEY_SHA256||'')&&HEX.test(env.BRIDGE_KEY_SHA256||'')&&!(await eq(env.CEO_KEY_SHA256,env.BRIDGE_KEY_SHA256))&&env.DB;
const officeHours=t=>{const h=new Date((t+19800)*1000).getUTCHours();return h>=9&&h<17;};
const exact=(obj,keys)=>obj!==null&&typeof obj==='object'&&!Array.isArray(obj)&&Object.keys(obj).length===keys.length&&keys.every(k=>Object.hasOwn(obj,k));
const match=(v,pattern)=>typeof v==='string'&&pattern.test(v);
const isInteger=(v,min=0,max=Number.MAX_SAFE_INTEGER)=>Number.isSafeInteger(v)&&v>=min&&v<=max;
const response=(body,status=200,type='application/json; charset=utf-8',extra={})=>new Response(type.startsWith('application/json')?JSON.stringify(body):body,{status,headers:{
 'Content-Type':type,'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY','Referrer-Policy':'no-referrer','Permissions-Policy':'camera=(), microphone=(), geolocation=()','Strict-Transport-Security':'max-age=31536000','Content-Security-Policy':"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",...extra
}});
const fail=(status,error)=>response({error},status);
class BadRequest extends Error{}
async function body(req){
 if(!(req.headers.get('content-type')||'').toLowerCase().startsWith('application/json'))throw new BadRequest();
 const length=req.headers.get('content-length');
 if(length&&(!/^\d+$/.test(length)||Number(length)>MAX_BODY))throw new BadRequest();
 if(!req.body)throw new BadRequest();
 const reader=req.body.getReader();const chunks=[];let size=0;
 while(true){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;if(size>MAX_BODY){await reader.cancel();throw new BadRequest();}chunks.push(value)}
 const bytes=new Uint8Array(size);let pos=0;for(const c of chunks){bytes.set(c,pos);pos+=c.byteLength}
 try{return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes))}catch{throw new BadRequest()}
}
const q=(env,sql,...args)=>args.length?env.DB.prepare(sql).bind(...args):env.DB.prepare(sql);
async function session(req,env,now){
 const token=(req.headers.get('cookie')||'').split(';').map(s=>s.trim()).find(s=>s.startsWith('__Host-lpm_session='))?.slice('__Host-lpm_session='.length);
 // Only a fixed-length unpredictable token is accepted.
 if(!HEX.test(token||''))return null;
 const row=await q(env,'SELECT token_hash,key_hash,csrf,expires FROM relay_session WHERE id=1').first();
 if(!row||row.expires<=now||!(await eq(row.key_hash,env.CEO_KEY_SHA256))||!(await eq(row.token_hash,await digest(token))))return null;
 return row;
}
const cookie=(token,maxAge)=>'__Host-lpm_session='+token+'; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age='+maxAge;
function validateSnapshot(o,now){
 const baseKeys=['observed','bridge_mode','bridge_state','worker','synthetic','organisation','active_members','backup_at'];
 const optKeys=['backup_status','bridge_error','imported_requests'];
 if(o===null||typeof o!=='object'||Array.isArray(o))return false;
 const keys=Object.keys(o);
 if(!baseKeys.every(k=>Object.hasOwn(o,k))||keys.some(k=>!baseKeys.includes(k)&&!optKeys.includes(k)))return false;
 if(!isInteger(o.observed,now-600,now+60)||!MODES.has(o.bridge_mode)||!new Set(['READY','PAUSED','STOPPED']).has(o.bridge_state)||!isInteger(o.active_members,0,1000000))return false;
 if(o.backup_at!==null&&!isInteger(o.backup_at,0,now+60))return false;
 if(Object.hasOwn(o,'backup_status')&&!BACKUP_STATES.has(o.backup_status))return false;
 if(Object.hasOwn(o,'bridge_error')&&!BRIDGE_ERRORS.has(o.bridge_error))return false;
 if(Object.hasOwn(o,'imported_requests')&&!isInteger(o.imported_requests,0,1000000))return false;
 if(o.worker!==null&&(!exact(o.worker,['mode','state','updated'])||!MODES.has(o.worker.mode)||!STATES.has(o.worker.state)||!isInteger(o.worker.updated,0,now+60)))return false;
 const metrics=m=>exact(m,METRICS)&&METRICS.every(k=>isInteger(m[k]));
 return metrics(o.synthetic)&&(o.organisation===null||metrics(o.organisation));
}
async function retire(env,now){
 await q(env,"UPDATE relay_request SET state='REVIEW_REQUIRED',lease_hash=NULL,expires=NULL,updated=? WHERE state='RUNNING' AND expires<=? AND attempts>=?",now,now,MAX_ATTEMPTS).run();
}
async function bridge(req,env,path,now){
 const value=req.headers.get('authorization')||'';
 if(!/^Bearer [a-f0-9]{64}$/.test(value)||!(await eq(await digest(value.slice(7)),env.BRIDGE_KEY_SHA256)))return fail(401,'Bridge authentication required');
 if(req.method!=='POST')return fail(405,'POST required');
 const data=await body(req);
 if(path==='/api/bridge/snapshot'){
  if(!validateSnapshot(data,now))throw new BadRequest();
  // Older delivery must not overwrite a newer snapshot. Store only validated aggregate fields.
  await q(env,'INSERT INTO relay_snapshot VALUES(1,?,?,?) ON CONFLICT(id) DO UPDATE SET received=excluded.received,observed=excluded.observed,payload=excluded.payload WHERE excluded.observed>=relay_snapshot.observed',now,data.observed,JSON.stringify(data)).run();
  return response({ok:true});
 }
 if(path==='/api/bridge/claim'){
  if(!exact(data,['mode'])||!MODES.has(data.mode))throw new BadRequest();
  if(data.mode==='live'||!officeHours(now))return response({job:null});
  await retire(env,now);
  const token=random();
  const job=await q(env,`UPDATE relay_request SET state='RUNNING',lease_hash=?,expires=?,attempts=attempts+1,ever_claimed=1,updated=?
    WHERE id=(SELECT id FROM relay_request WHERE attempts<? AND (state='QUEUED' OR (state='RUNNING' AND expires<=?)) ORDER BY created,id LIMIT 1)
    RETURNING id,sector,limit_count,expires`,await digest(token),now+LEASE,now,MAX_ATTEMPTS,now).first();
  return response({job:job?{...job,token}:null});
 }
 if(path==='/api/bridge/finish'){
  if(!exact(data,['id','token','outcome'])||!match(data.id,ID)||!match(data.token,HEX)||!['IMPORTED','DEFER'].includes(data.outcome))throw new BadRequest();
  const tokenHash=await digest(data.token);
  const imported=data.outcome==='IMPORTED';
  const changed=await q(env,`UPDATE relay_request SET state=?,lease_hash=NULL,expires=NULL,updated=?,attempts=attempts-?
   WHERE id=? AND state='RUNNING' AND lease_hash=? AND expires>?
   RETURNING id`,imported?'IMPORTED':'QUEUED',now,imported?0:1,data.id,tokenHash,now).first();
  return changed?response({ok:true}):fail(409,'Lease no longer active; retry through normal claim');
 }
 return fail(404,'Unknown bridge route');
}
async function handle(req,env){
 const url=new URL(req.url),path=url.pathname,now=nowSeconds();
 if(!(await configured(env)))return fail(503,'Office relay not configured');
 if(url.origin!==env.PUBLIC_ORIGIN)return fail(404,'Not found');
 // Shared links may receive tracking parameters. Ignore them only on the public HTML page.
 // All API and asset routes keep the original strict query-string rejection.
 if(url.search&&!(req.method==='GET'&&path==='/'))return fail(404,'Not found');
 if(path.startsWith('/api/bridge/'))return bridge(req,env,path,now);
 if(req.method==='GET'){
  if(path==='/')return response(HTML,200,'text/html; charset=utf-8');
  if(path==='/ui.css')return response(CSS,200,'text/css; charset=utf-8');
  if(path==='/ui.js')return response(CLIENT,200,'text/javascript; charset=utf-8');
 }
 if(req.method==='POST'&&req.headers.get('origin')!==env.PUBLIC_ORIGIN)return fail(403,'Origin not allowed');
 if(path==='/api/login'&&req.method==='POST'){
  const data=await body(req);
  if(!exact(data,['key'])||!match(data.key,HEX)||!(await eq(await digest(data.key),env.CEO_KEY_SHA256)))return fail(401,'Invalid access key');
  const token=random(),csrf=random();
  // One CEO session at a time. Signing in again or rotating the key revokes the previous session.
  await q(env,'INSERT INTO relay_session VALUES(1,?,?,?,?) ON CONFLICT(id) DO UPDATE SET token_hash=excluded.token_hash,key_hash=excluded.key_hash,csrf=excluded.csrf,expires=excluded.expires',await digest(token),env.CEO_KEY_SHA256,csrf,now+28800).run();
  return response({csrf},200,undefined,{'Set-Cookie':cookie(token,28800)});
 }
 const auth=await session(req,env,now);
 if(!auth)return fail(401,'Sign in required');
 if(path==='/api/office'&&req.method==='GET'){
  await retire(env,now);
  const snapshot=await q(env,'SELECT received,payload FROM relay_snapshot WHERE id=1').first();
  const requests=(await q(env,"SELECT id,sector,limit_count,created,updated,state,attempts,ever_claimed,expires FROM relay_request ORDER BY CASE WHEN state IN ('QUEUED','RUNNING','REVIEW_REQUIRED') THEN 0 ELSE 1 END,created DESC,id DESC LIMIT 50").all()).results;
  const pending=(await q(env,"SELECT count(*) AS n FROM relay_request WHERE state IN ('QUEUED','RUNNING','REVIEW_REQUIRED')").first()).n;
  const queue_total=(await q(env,'SELECT count(*) AS n FROM relay_request').first()).n;
  return response({csrf:auth.csrf,now,snapshot:snapshot?{received:snapshot.received,data:JSON.parse(snapshot.payload)}:null,requests,pending,queue_total});
 }
 if(req.method!=='POST')return fail(404,'Not found');
 if(!(await eq(req.headers.get('x-csrf-token')||'',auth.csrf)))return fail(403,'Invalid session request');
 const data=await body(req);
 if(path==='/api/logout'){
  if(!exact(data,[]))throw new BadRequest();
  await q(env,'DELETE FROM relay_session WHERE id=1 AND token_hash=?',auth.token_hash).run();
  return response({ok:true},200,undefined,{'Set-Cookie':cookie('',0)});
 }
 if(path==='/api/clear-snapshot'){
  if(!exact(data,[]))throw new BadRequest();
  await q(env,'DELETE FROM relay_snapshot WHERE id=1').run();
  return response({ok:true});
 }
 if(path==='/api/request'){
  if(!exact(data,['id','sector','limit_count'])||!match(data.id,ID)||!SECTORS.has(data.sector)||!isInteger(data.limit_count,1,20))throw new BadRequest();
  // One bounded queue, same client-generated ID on retry, no arbitrary commands/source.
  const prior=await q(env,'SELECT sector,limit_count FROM relay_request WHERE id=?',data.id).first();
  if(prior)return prior.sector===data.sector&&prior.limit_count===data.limit_count?response({ok:true}):fail(409,'Request ID conflict');
  const inserted=await q(env,`INSERT INTO relay_request(id,sector,limit_count,created,updated,state)
    SELECT ?,?,?,?,?,'QUEUED' WHERE (SELECT count(*) FROM relay_request WHERE state IN ('QUEUED','RUNNING','REVIEW_REQUIRED'))<? AND (SELECT count(*) FROM relay_request)<5000
    ON CONFLICT(id) DO NOTHING RETURNING id`,data.id,data.sector,data.limit_count,now,now,MAX_PENDING).first();
  if(inserted)return response({ok:true},201);
  const raced=await q(env,'SELECT sector,limit_count FROM relay_request WHERE id=?',data.id).first();
  return raced&&raced.sector===data.sector&&raced.limit_count===data.limit_count?response({ok:true}):fail(409,'Queue full or request conflict');
 }
 if(path==='/api/retry'||path==='/api/cancel'){
  if(!exact(data,['id'])||!match(data.id,ID))throw new BadRequest();
  // Only never-claimed jobs can be cancelled; ambiguous outcomes must retain the same ID.
  const sql=path==='/api/retry'?"UPDATE relay_request SET state='QUEUED',attempts=0,updated=? WHERE id=? AND state='REVIEW_REQUIRED' RETURNING id":"UPDATE relay_request SET state='CANCELLED',updated=? WHERE id=? AND state='QUEUED' AND ever_claimed=0 RETURNING id";
  return await q(env,sql,now,data.id).first()?response({ok:true}):fail(409,'Request is not eligible');
 }
 if(path==='/api/archive-requests'){
  if(!exact(data,[]))throw new BadRequest();
  // Safe compaction: remove only CANCELLED rows older than 30 days. Never delete IMPORTED deduplication IDs.
  const cutoff=now-30*86400;
  const res=await q(env,"DELETE FROM relay_request WHERE state='CANCELLED' AND ever_claimed=0 AND updated<?",cutoff).run();
  const pruned=res?.meta?.changes ?? res?.changes ?? 0;
  return response({ok:true,pruned});
 }
 return fail(404,'Not found');
}
export default {async fetch(req,env){try{return await handle(req,env)}catch(e){if(e instanceof BadRequest)return fail(400,'Invalid request');const u=new URL(req.url);console.error(JSON.stringify({event:'relay_error',method:req.method,path:u.pathname,error:e?.name||'Error'}));return fail(503,'Relay unavailable; retry later')}}};
export {officeHours,validateSnapshot};
