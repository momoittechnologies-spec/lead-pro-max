"""Phase 9: outbound-only Office Connect bridge. No remote commands or lead uploads."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import time
import uuid
from datetime import datetime
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError, URLError
import backup
import commandcentre
import identity
import research
import worker
import workstation as w
from office import connect, ROOT, redirect_if_windowless
from processlock import worker_lock

CONFIG=ROOT/'.data'/'bridge.json'
DB=ROOT/'.data'/'demo.sqlite'
ORIGIN=re.compile(r'https://[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)*\.[a-z]{2,}\Z')
HEX=re.compile(r'[a-f0-9]{64}\Z')
ID=re.compile(r'[a-f0-9]{32}\Z')
SYNC_EVERY=120
CLAIM_EVERY=45
BACKUP_RETRY=900
OPENER=build_opener(ProxyHandler({}),research.NoRedirect())

def valid(value,pattern):
    return isinstance(value,str) and pattern.fullmatch(value) is not None

def config_read(path=CONFIG):
    with Path(path).open(encoding='utf-8') as f:
        cfg=json.load(f)
    if not isinstance(cfg,dict) or set(cfg)!={'origin','key','mode','share_organisation'} or not valid(cfg['origin'],ORIGIN) or not valid(cfg['key'],HEX) or cfg['mode'] not in ('demo','local-ai','live') or type(cfg['share_organisation']) is not bool:
        raise ValueError('Invalid local bridge configuration')
    return cfg

def configure():
    if CONFIG.exists():
        raise FileExistsError('Configuration already exists. Preserve your key; edit mode/sharing locally or move config privately before intentional rotation.')
    origin=input('Office Connect origin (https://leadpromax-office.<account>.workers.dev): ').strip().rstrip('/')
    if not valid(origin,ORIGIN):
        raise ValueError('Use the dedicated HTTPS workers.dev origin')
    mode=input('Worker mode [demo/local-ai/live] (default demo): ').strip() or 'demo'
    if mode not in ('demo','local-ai','live'):
        raise ValueError('Invalid mode')
    share=input('Share actual organisation aggregate counts and quotation values? [type YES to enable; default NO]: ').strip()=='YES'
    key=secrets.token_hex(32);ceo=secrets.token_hex(32)
    CONFIG.parent.mkdir(exist_ok=True)
    # Creation is exclusive, with private permissions on POSIX and NTFS icacls on Windows.
    with os.fdopen(os.open(CONFIG,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w',encoding='utf-8') as f:
        json.dump(dict(origin=origin,key=key,mode=mode,share_organisation=share),f,indent=2)
    if not identity.restrict_private_path(CONFIG,is_dir=False):
        print('Warning: restrict permissions on .data/bridge.json manually for your Windows account.',flush=True)
    print('\nKeep this CEO access key in your private password manager. It is shown only here:',ceo)
    print('\nCloudflare secret values (SHA-256 fingerprints, NOT access keys):')
    print('CEO_KEY_SHA256:',hashlib.sha256(ceo.encode()).hexdigest())
    print('BRIDGE_KEY_SHA256:',hashlib.sha256(key.encode()).hexdigest())
    print('The bridge key is stored only in .data/bridge.json. Do not upload that file or share either raw key.')

def post(cfg,action,payload):
    if action not in ('snapshot','claim','finish') or not valid(cfg['origin'],ORIGIN) or not valid(cfg['key'],HEX):
        raise ValueError('Invalid bridge endpoint or key')
    data=json.dumps(payload,separators=(',',':')).encode()
    if len(data)>8192:
        raise ValueError('Bridge payload too large')
    req=Request(cfg['origin']+'/api/bridge/'+action,data=data,method='POST',headers={'Content-Type':'application/json','Accept':'application/json','User-Agent':'LeadProMaxOffice/1.0','Authorization':'Bearer '+cfg['key']})
    with OPENER.open(req,timeout=12) as r:
        if 'application/json' not in r.headers.get('Content-Type','').lower():
            raise ValueError('Invalid bridge response')
        raw=r.read(8193)
        if len(raw)>8192:
            raise ValueError('Oversized bridge response')
        result=json.loads(raw)
        if not isinstance(result,dict):
            raise ValueError('Invalid bridge response')
        return result

def local_ceo(db,workspace):
    row=db.execute("SELECT id,role,workspace FROM member WHERE workspace=? AND role='CEO' AND active=1 ORDER BY id LIMIT 1",(workspace,)).fetchone()
    if not row:
        raise ValueError('Create the local CEO before connecting')
    return dict(row)

def import_request(db,workspace,job,now=None):
    """Atomically save one synthetic campaign and receipt. Return only after commit."""
    now=int(time.time()) if now is None else now
    if not isinstance(job,dict) or set(job)!={'id','sector','limit_count','expires','token'} or not valid(job['id'],ID) or not valid(job['token'],HEX) or job['sector'] not in research.SECTORS or type(job['limit_count']) is not int or not 1<=job['limit_count']<=20 or type(job['expires']) is not int or not now<job['expires']<=now+360:
        raise ValueError('Invalid cloud request')
    if not worker.office_open(datetime.fromtimestamp(now,w.IST)):
        return 'DEFER'
    db.execute('BEGIN IMMEDIATE')
    try:
        receipt=db.execute('SELECT sector,limit_count FROM bridge_import WHERE workspace=? AND request_id=?',(workspace,job['id'])).fetchone()
        if receipt:
            if (receipt['sector'],receipt['limit_count'])!=(job['sector'],job['limit_count']):
                raise ValueError('Cloud request ID conflict')
            db.commit()
            return 'IMPORTED'
        # Preserve existing one-pending-DEMO campaign rule; no live discovery or free-form inputs.
        if db.execute("SELECT 1 FROM campaign WHERE workspace=? AND source='DEMO' AND state IN ('QUEUED','RUNNING')",(workspace,)).fetchone():
            db.commit()
            return 'DEFER'
        user=local_ceo(db,workspace)
        profile=research.get_profile(db,workspace)
        if not profile:
            db.commit()
            return 'DEFER'
        cid=uuid.uuid4().hex
        title='Remote synthetic research · '+research.SECTORS[job['sector']][0]
        db.execute('INSERT INTO campaign(workspace,id,title,sector,region,source,limit_count,profile,created) VALUES(?,?,?,?,?,?,?,?,?)',(workspace,cid,title,job['sector'],research.REGION,'DEMO',job['limit_count'],json.dumps(profile),now))
        db.execute('INSERT INTO bridge_import VALUES(?,?,?,?,?,?)',(workspace,job['id'],cid,job['sector'],job['limit_count'],now))
        # Audit actor denotes configured CEO account; event explicitly records bridge origin.
        identity.audit(db,user,'REMOTE_CAMPAIGN_IMPORTED','Office Connect access-key request '+job['id']+' imported as synthetic discovery')
        db.commit()
        return 'IMPORTED'
    except BaseException:
        db.rollback()
        raise

def runtime(db,workspace):
    row=db.execute('SELECT * FROM bridge_runtime WHERE workspace=?',(workspace,)).fetchone()
    return dict(row) if row else dict(state='STOPPED',updated=None,last_sync=None,last_backup=None,backup_status='NOT_RUN',error='')

def mark(db,workspace,**values):
    previous=runtime(db,workspace)|values
    with db:
        db.execute('INSERT INTO bridge_runtime(workspace,state,updated,last_sync,last_backup,backup_status,error) VALUES(?,?,?,?,?,?,?) ON CONFLICT(workspace) DO UPDATE SET state=excluded.state,updated=excluded.updated,last_sync=excluded.last_sync,last_backup=excluded.last_backup,backup_status=excluded.backup_status,error=excluded.error',(workspace,previous['state'],int(time.time()),previous['last_sync'],previous['last_backup'],previous['backup_status'],previous['error']))

def aggregate(d):
    f=d['funnel'];q=d['qualification'];r=d['research'];c=d['campaigns'];wq=d['work'];e=d['email'];s=d['sales']
    # Strict whitelist. No employee names, source URLs, lead IDs, text, credentials or emails.
    return dict(leads=f['discovered'],reviewed=f['reviewed'],ready=q.get('READY_FOR_HANDOVER',0),blocked=q.get('DO_NOT_CONTACT',0),
      research_queued=r.get('queued',0)+r.get('expired',0),research_errors=r.get('error',0)+r.get('exhausted',0)+r.get('unverified',0)+c.get('ERROR',0),
      qwen_reports=r.get('qwen',0),simulated_reports=r.get('simulated',0),campaign_queued=c.get('QUEUED',0)+c.get('EXPIRED',0),assigned=wq['assigned'],
      open_tasks=wq['open_tasks'],overdue_tasks=wq['overdue_tasks'],draft_queued=e.get('QUEUED',0),
      approval_queue=wq['submitted']+e.get('SUBMITTED',0)+s['pending_close']+s['quote_reviews'],pending_handovers=s['pending'],
      open_deals=s['open'],won=s['won'],lost=s['lost'],forecast_minor=s['forecast_minor'],won_minor=s['won_minor'])

def build_snapshot(db,workspace,cfg,state,now=None):
    now=int(time.time()) if now is None else now
    db.execute('BEGIN')
    try:
        user=local_ceo(db,workspace)
        demo=commandcentre.view(db,user,'SYNTHETIC',30,now)
        org=commandcentre.view(db,user,'ORG',30,now) if cfg['share_organisation'] else None
        hb=db.execute('SELECT mode,state,updated FROM worker_heartbeat WHERE workspace=?',(workspace,)).fetchone()
        rt=runtime(db,workspace)
        imports=db.execute('SELECT count(*) FROM bridge_import WHERE workspace=?',(workspace,)).fetchone()[0]
        return dict(observed=now,bridge_mode=cfg['mode'],bridge_state=state,worker=dict(hb) if hb else None,
          synthetic=aggregate(demo),organisation=aggregate(org) if org is not None else None,
          active_members=demo['headcount']['active'],backup_at=rt['last_backup'],
          backup_status=rt['backup_status'],bridge_error=rt['error'],imported_requests=imports)
    finally:
        db.rollback()

def error_category(exc):
    if isinstance(exc,HTTPError):
        if exc.code in (401,403):return 'AUTH'
        if exc.code==409:return 'CONFLICT'
        if exc.code==400:return 'INVALID'
    if isinstance(exc,(ValueError,KeyError,TypeError)):return 'INVALID'
    return 'UNAVAILABLE'

def sync(db,workspace,cfg,state,transport=post):
    try:
        if transport(cfg,'snapshot',build_snapshot(db,workspace,cfg,state))!={'ok':True}:
            raise ValueError('Snapshot not acknowledged')
        mark(db,workspace,state=state,last_sync=int(time.time()),error='')
        return True
    except Exception as exc:
        mark(db,workspace,state='OFFLINE',error=error_category(exc))
        return False

def pull(db,workspace,cfg,transport=post,clock=time.time):
    if cfg['mode']=='live' or not worker.office_open(datetime.fromtimestamp(clock(),w.IST)):
        return False
    response=transport(cfg,'claim',{'mode':cfg['mode']})
    if set(response)!={'job'}:
        raise ValueError('Unexpected claim response')
    job=response['job']
    if job is None:
        return False
    outcome=import_request(db,workspace,job,int(clock()))
    # An interrupted ACK does not cause a new local campaign: retry with the same cloud ID.
    if transport(cfg,'finish',{'id':job['id'],'token':job['token'],'outcome':outcome})!={'ok':True}:
        raise ValueError('Import ACK failed')
    return outcome=='IMPORTED'

def backup_if_due(db,workspace,source,now):
    r=runtime(db,workspace)
    if r['last_backup'] is not None and w.day(r['last_backup'])==w.day(now):
        return
    try:
        backup.create(source)
        mark(db,workspace,last_backup=int(time.time()),backup_status='OK')
        print('Daily local backup verified.',flush=True)
    except Exception as exc:
        mark(db,workspace,backup_status='ERROR')
        reason=f'{type(exc).__name__}'
        if isinstance(exc,OSError) and exc.errno is not None:
            reason+=f' (errno {exc.errno})'
        print(f'Local backup failed ({reason}). Check disk space, permissions and backup directory.',flush=True)

def run(cfg,once=False):
    if not DB.is_file():
        raise ValueError('Start the local office portal first')
    with worker_lock(ROOT/'.data'/'worker.lock'):
        db=connect(DB)
        try:
            local_ceo(db,'demo')
            print('LEAD PRO MAX Office Connect | '+cfg['mode']+' | office hours 09:00–17:00 IST',flush=True)
            next_sync=next_claim=next_backup=0.0
            while True:
                tick=time.monotonic()
                opened=worker.office_open()
                if opened and tick>=next_backup:
                    research.heartbeat(db,'demo',cfg['mode'],'CHECKING',int(time.time()))
                    backup_if_due(db,'demo',DB,int(time.time()))
                    research.heartbeat(db,'demo',cfg['mode'],'IDLE',int(time.time()))
                    next_backup=tick+BACKUP_RETRY
                if tick>=next_sync:
                    if not opened:
                        research.heartbeat(db,'demo',cfg['mode'],'PAUSED_OUTSIDE_HOURS',int(time.time()))
                    if not sync(db,'demo',cfg,'READY' if opened else 'PAUSED'):
                        print('Cloud relay unavailable; local work remains independent.',flush=True)
                    next_sync=tick+SYNC_EVERY
                if opened and tick>=next_claim:
                    try:
                        if pull(db,'demo',cfg):
                            print('Remote request saved as a local synthetic campaign.',flush=True)
                    except Exception as exc:
                        mark(db,'demo',state='OFFLINE',error=error_category(exc))
                        print('Remote import not acknowledged; lease recovery will retry.',flush=True)
                    next_claim=tick+CLAIM_EVERY
                did_work=False
                if worker.office_open():
                    # Recheck after network or backup delay. Never start local job outside hours.
                    outcome=worker.step(db,'demo',cfg['mode'])
                    did_work=(outcome!='idle')
                    print(outcome,flush=True)
                if once:
                    break
                time.sleep((1 if did_work else 15) if worker.office_open() else 60)
        except KeyboardInterrupt:
            print('Office bridge stopping.',flush=True)
        finally:
            research.heartbeat(db,'demo',cfg['mode'],'STOPPED',int(time.time()))
            sync(db,'demo',cfg,'STOPPED')
            # Even on a failed final sync, local status records stop; cloud detects staleness.
            mark(db,'demo',state='STOPPED')
            db.close()

def main():
    redirect_if_windowless('bridge.log')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['configure','run'])
    p.add_argument('--once',action='store_true',help='Run one cycle and stop; office-hour rule still applies')
    a=p.parse_args()
    if a.action=='configure':
        configure()
    else:
        run(config_read(),a.once)

if __name__=='__main__':main()
