// Node 20+ compatible smoke tests for Office Connect (no node:sqlite required).
import test from 'node:test';
import assert from 'node:assert/strict';
import relay, {officeHours, validateSnapshot} from './worker.mjs';

const keys=['leads','reviewed','ready','blocked','research_queued','research_errors','qwen_reports','simulated_reports','campaign_queued','assigned','open_tasks','overdue_tasks','draft_queued','approval_queue','pending_handovers','open_deals','won','lost','forecast_minor','won_minor'];
const metrics=Object.fromEntries(keys.map(k=>[k,0]));
const origin='https://office.momoittechnologies.com';
const fakeEnv={DB:{prepare(){throw new Error('should not query')}},PUBLIC_ORIGIN:origin,CEO_KEY_SHA256:'a'.repeat(64),BRIDGE_KEY_SHA256:'b'.repeat(64)};

test('worker.mjs fails closed, allows custom HTTPS origin, serves HTML with tracking params',async()=>{
 assert.equal((await relay.fetch(new Request(origin+'/'),{})).status,503);
 assert.equal((await relay.fetch(new Request('https://wrong.example/'),fakeEnv)).status,404);
 const home=await relay.fetch(new Request(origin+'/?utm_source=internal'),fakeEnv);
 assert.equal(home.status,200);
 assert.match(home.headers.get('content-security-policy'),/default-src 'none'/);
 assert.equal(home.headers.get('x-frame-options'),'DENY');
 const body=await home.text();
 assert.match(body,/MOMO IT TECHNOLOGIES/);
 assert.equal((await relay.fetch(new Request(origin+'/api/office?utm_source=x'),fakeEnv)).status,404);
});

test('worker.mjs validateSnapshot Phase 10 parity and officeHours IST boundaries',()=>{
 const now=Math.floor(Date.now()/1000);
 const base={observed:now,bridge_mode:'local-ai',bridge_state:'READY',worker:{mode:'local-ai',state:'IDLE',updated:now},synthetic:metrics,organisation:null,active_members:3,backup_at:now};
 assert.equal(validateSnapshot(base,now),true);
 assert.equal(validateSnapshot({...base,backup_status:'OK',bridge_error:'',imported_requests:12},now),true);
 assert.equal(validateSnapshot({...base,backup_status:'ERROR',bridge_error:'AUTH',imported_requests:12},now),true);
 assert.equal(validateSnapshot({...base,backup_status:'UNKNOWN'},now),false);
 assert.equal(validateSnapshot({...base,bridge_error:'OTHER'},now),false);
 assert.equal(validateSnapshot({...base,imported_requests:-1},now),false);
 assert.equal(validateSnapshot({...base,extra_pii:'nope'},now),false);
 assert.equal(officeHours(Date.parse('2026-12-20T03:29:00Z')/1000),false);
 assert.equal(officeHours(Date.parse('2026-12-20T03:30:00Z')/1000),true);
 assert.equal(officeHours(Date.parse('2026-12-20T11:30:00Z')/1000),false);
});
