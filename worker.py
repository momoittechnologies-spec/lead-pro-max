"""Office-hours processor for queued discovery and research.

No credentials, cloud inference, automatic outreach, or arbitrary URLs.
"""
import argparse, time, json, sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from office import connect, redirect_if_windowless, ROOT
import research
import emaildesk
from processlock import worker_lock

IST=timezone(timedelta(hours=5,minutes=30))
def office_open(now=None):
    now=now or datetime.now(IST)
    if now.tzinfo is None: raise ValueError('Timezone required')
    local=now.astimezone(IST)
    return 9<=local.hour<17

def error_code(exc):
    if isinstance(exc, HTTPError):
        if exc.code==429: return 'RATE_LIMITED'
        if exc.code in (502,503,504): return 'UPSTREAM_GATEWAY'
        return 'HTTP_ERROR'
    if isinstance(exc, TimeoutError): return 'TIMEOUT'
    if isinstance(exc, URLError): return 'UNAVAILABLE'
    msg=str(exc)
    if 'THINK_LEAK' in msg: return 'THINK_LEAK'
    if 'quote' in msg.lower() or 'service' in msg.lower(): return 'QUOTE_MISMATCH'
    if 'schema' in msg.lower(): return 'SCHEMA'
    return 'PROCESSING'

def error_message(exc):
    # Do not save raw web responses, prompts or credentials.
    if isinstance(exc, HTTPError):
        if exc.code==429: return 'Endpoint rate-limited (HTTP 429). Wait and retry later.'
        if exc.code in (502,503,504): return f'Endpoint gateway temporarily unavailable (HTTP {exc.code}). Retry shortly or narrow to a city/hub bounding box.'
        return f'Endpoint returned HTTP {exc.code}. Review before retrying.'
    if isinstance(exc, (URLError,TimeoutError)): return 'Endpoint unavailable or timed out. Retry shortly or narrow to a city/hub bounding box.'
    if 'THINK_LEAK' in str(exc): return 'Model leaked thinking tags (THINK_LEAK). Check Ollama version.'
    return 'Response failed validation or processing. Review before retrying.'

def diagnose(check_live=False, check_overpass=False):
    """Read-only environment preflight check for Windows/Python/SQLite/Ollama."""
    import sys, tempfile
    from urllib.request import Request, urlopen
    import backup
    checks=[]
    checks.append(('python>=3.11', sys.version_info>=(3,11), f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}'))
    db_path=ROOT/'.data'/'demo.sqlite'
    if db_path.is_file():
        try:
            with backup.readonly(db_path) as db:
                backup.verify(db)
            checks.append(('sqlite_integrity', True, 'ok'))
        except Exception as exc:
            checks.append(('sqlite_integrity', False, type(exc).__name__))
    else:
        checks.append(('sqlite_integrity', True, 'not initialized yet (run Start.cmd)'))
    try:
        import os
        fd,tmp_path=tempfile.mkstemp(prefix='.lpm-diag-',suffix='.tmp')
        os.close(fd)
        try:
            with open(tmp_path,'r+b') as rw:
                rw.write(b'ok'); rw.flush()
                os.fsync(rw.fileno())
        finally:
            Path(tmp_path).unlink(missing_ok=True)
        checks.append(('windows_fsync', True, 'ok'))
    except Exception as exc:
        checks.append(('windows_fsync', False, type(exc).__name__))
    try:
        cfg=research.ollama_config()
        checks.append(('ollama_config', True, f"{cfg['model']} keep_alive={cfg['keep_alive']} timeout={cfg['timeout']}s"))
        base=cfg['url'].rsplit('/api/generate',1)[0]
        with urlopen(Request(base+'/api/tags', headers={'Accept':'application/json'}), timeout=5) as r:
            tags=json.loads(r.read(200_000))
        names=[m.get('name','') for m in tags.get('models',[])]
        found=any(n==cfg['model'] or n.startswith(cfg['model']+'-') for n in names)
        checks.append(('ollama_model', found, 'installed' if found else f"missing ({cfg['model']} not in /api/tags)"))
    except Exception as exc:
        checks.append(('ollama_reachable', False, f'{type(exc).__name__} (start Ollama if using local-ai/live)'))
    if check_live:
        try:
            q=research.make_query('HEALTHCARE',1)
            from urllib.parse import urlencode
            research.request_json(research.WDQS+'?'+urlencode({'query':q,'format':'json'}),
                headers={'User-Agent':research.USER_AGENT,'Accept':'application/sparql-results+json'},timeout=15)
            checks.append(('wikidata_live', True, 'reachable'))
        except HTTPError as exc:
            detail=f'HTTP {exc.code} (rate-limited; retry later)' if exc.code==429 else f'HTTP {exc.code}'
            checks.append(('wikidata_live', False, detail))
        except Exception as exc:
            checks.append(('wikidata_live', False, type(exc).__name__))
    if check_overpass:
        try:
            ql=research.make_overpass_query('HEALTHCARE',1,'Andhra Pradesh','Vijayawada')
            from urllib.parse import urlencode
            research.request_json(research.OVERPASS,data=urlencode({'data':ql}).encode('utf-8'),
                headers={'User-Agent':research.USER_AGENT,'Content-Type':'application/x-www-form-urlencoded','Accept':'application/json'},timeout=15)
            checks.append(('overpass_live', True, 'reachable (Vijayawada bbox)'))
        except HTTPError as exc:
            detail=f'HTTP {exc.code} (rate-limited; retry later)' if exc.code==429 else (f'HTTP {exc.code} (transient upstream gateway outage)' if exc.code in (502,503,504) else f'HTTP {exc.code}')
            checks.append(('overpass_live', False, detail))
        except Exception as exc:
            checks.append(('overpass_live', False, type(exc).__name__))
    ok=True
    for name,passed,detail in checks:
        mark='OK' if passed else 'FAIL'
        if not passed: ok=False
        print(f'[{mark}] {name}: {detail}', flush=True)
    return 0 if ok else 1

def smoke_ai():
    """Read-only fictional smoke test against local loopback Ollama qwen3:4b (no DB writes)."""
    ok=True
    profile={'company':'MOMO IT TECHNOLOGIES','services':research.DEFAULT_SERVICES,
             'ideal_client':'Hospitals in Andhra Pradesh seeking workflow automation or ERP.'}
    job={'profile':json.dumps(profile),
         'evidence':'Fictional Cedar Example Hospital in Vijayawada. Public summary states reception currently handles outpatient appointment requests manually.'}
    print('=== Smoke test 1: research.analyse(local-ai) ===',flush=True)
    t0=time.monotonic()
    try:
        res=research.analyse(job,'local-ai')
        print(f"[OK] {time.monotonic()-t0:.2f}s | service={res['service_hypothesis']} | low_info={res['low_info_quote']} | quote={res['evidence_quote']!r}",flush=True)
    except Exception as exc:
        ok=False
        print(f"[FAIL] {time.monotonic()-t0:.2f}s | code={error_code(exc)} | {type(exc).__name__}: {exc}",flush=True)
    print('=== Smoke test 2: emaildesk.generate(local-ai) ===',flush=True)
    draft_job={'company':'MOMO IT TECHNOLOGIES','service':'ERP and CRM','template':'INTRO',
               'name':'Cedar Example Hospital','context':'Hospitals'}
    t1=time.monotonic()
    try:
        sub,body=emaildesk.generate(draft_job)
        words=len(body.split())
        print(f"[OK] {time.monotonic()-t1:.2f}s | words={words} | subject={sub!r}\n{body}",flush=True)
    except Exception as exc:
        ok=False
        print(f"[FAIL] {time.monotonic()-t1:.2f}s | code={error_code(exc)} | {type(exc).__name__}: {exc}",flush=True)
    return 0 if ok else 1

_QUEUE_ORDER = ('email', 'research', 'campaign')
_last_kind = {}

def step(db,workspace,mode,now=None,fair=True):
    source=('WIKIDATA','OVERPASS') if mode=='live' else 'DEMO'
    clock=now or (lambda:int(time.time()))
    research.heartbeat(db,workspace,mode,'CHECKING',clock())
    def run_email():
        draft=emaildesk.claim(db,workspace,mode,clock())
        if not draft: return None
        research.heartbeat(db,workspace,mode,'EMAIL_DRAFTING',clock())
        try: candidate=emaildesk.generate(draft);error=None
        except Exception as exc: candidate=None;error=error_message(exc)
        done=emaildesk.finish(db,draft,clock(),candidate,error)
        research.heartbeat(db,workspace,mode,'IDLE',clock())
        return ('email draft: '+(error or 'Human review required')) if done else 'email draft lease expired or cancelled'
    def run_research():
        job=research.claim_research(db,workspace,source,clock())
        if not job: return None
        research.heartbeat(db,workspace,mode,'ANALYSING',clock())
        try: result=research.analyse(job,mode)
        except Exception as exc:
            result={'status':'ERROR','error_code':error_code(exc),'message':error_message(exc),'sales_readiness':'UNKNOWN'}
        done=research.finish_research(db,job,result,clock())
        research.heartbeat(db,workspace,mode,'IDLE',clock())
        return ('research: '+result['status']) if done else 'research lease expired'
    def run_campaign():
        campaign=research.claim_campaign(db,workspace,source,clock())
        if not campaign: return None
        research.heartbeat(db,workspace,mode,'DISCOVERING',clock())
        try: records=research.discover(campaign);error=None
        except Exception as exc: records=[];error=error_message(exc)
        done=research.finish_campaign(db,workspace,campaign['token'],records,clock(),error)
        research.heartbeat(db,workspace,mode,'IDLE',clock())
        return ('discovery: '+(error or f'{len(records)} matches')) if done else 'campaign lease expired'
    handlers={'email':run_email,'research':run_research,'campaign':run_campaign}
    if fair and (workspace,mode) in _last_kind:
        prev=_QUEUE_ORDER.index(_last_kind[(workspace,mode)])
        order=_QUEUE_ORDER[prev+1:]+_QUEUE_ORDER[:prev+1]
    else:
        order=_QUEUE_ORDER
    for kind in order:
        outcome=handlers[kind]()
        if outcome is not None:
            _last_kind[(workspace,mode)]=kind
            return outcome
    research.heartbeat(db,workspace,mode,'IDLE',clock())
    return 'idle'

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode',choices=('demo','local-ai','live'),default='demo',
      help='demo: synthetic discovery+simulated analysis; local-ai: synthetic discovery+Qwen; live: Wikidata+Qwen')
    parser.add_argument('--once',action='store_true',help='Process at most one queued item')
    parser.add_argument('--after-hours-demo',action='store_true',help='Allow synthetic processing outside office hours')
    parser.add_argument('--diagnose',action='store_true',help='Run read-only environment & Ollama preflight checks')
    parser.add_argument('--check-live',action='store_true',help='With --diagnose, also verify Wikidata SPARQL connectivity')
    parser.add_argument('--check-overpass',action='store_true',help='With --diagnose, also verify OpenStreetMap Overpass connectivity (Vijayawada bbox)')
    parser.add_argument('--smoke-ai',action='store_true',help='Run read-only fictional smoke tests against local Ollama qwen3:4b')
    args=parser.parse_args()
    if args.diagnose:
        raise SystemExit(diagnose(check_live=args.check_live,check_overpass=args.check_overpass))
    if args.smoke_ai:
        raise SystemExit(smoke_ai())
    redirect_if_windowless('worker.log')
    if args.mode=='live' and args.after_hours_demo: parser.error('Live mode must follow office hours')
    path=ROOT/'.data'/'demo.sqlite'
    if not path.exists(): parser.error('Start the office portal first.')
    with worker_lock(ROOT/'.data'/'worker.lock'):
        db=connect(path)
        if not db.execute("SELECT 1 FROM workspace WHERE id='demo'").fetchone(): parser.error('Start the office portal first.')
        print(f'LEAD PRO MAX worker | {args.mode} | Office hours 09:00–17:00 IST',flush=True)
        try:
            while True:
                did_work=False
                if office_open() or args.after_hours_demo:
                    outcome=step(db,'demo',args.mode)
                    did_work=(outcome!='idle')
                    print(outcome,flush=True)
                else:
                    research.heartbeat(db,'demo',args.mode,'PAUSED_OUTSIDE_HOURS',int(time.time()))
                    print('Paused until office hours',flush=True)
                if args.once: break
                time.sleep(1 if did_work else 15)
        except KeyboardInterrupt:
            print('Worker stopped; unfinished leases recover after expiry.',flush=True)
        finally:
            research.heartbeat(db,'demo',args.mode,'STOPPED',int(time.time()))
            db.close()

if __name__=='__main__': main()
