"""Office-hours processor for queued discovery and research.

No credentials, cloud inference, automatic outreach, or arbitrary URLs.
"""
import argparse, time, json, sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from office import connect, ROOT
import research
import emaildesk
from processlock import worker_lock

IST=timezone(timedelta(hours=5,minutes=30))
def office_open(now=None):
    now=now or datetime.now(IST)
    if now.tzinfo is None: raise ValueError('Timezone required')
    local=now.astimezone(IST)
    return 9<=local.hour<17

def error_message(exc):
    # Do not save raw web responses, prompts or credentials.
    if isinstance(exc, HTTPError): return f'Endpoint returned HTTP {exc.code}. Review before retrying.'
    if isinstance(exc, (URLError,TimeoutError)): return 'Endpoint unavailable or timed out. Review before retrying.'
    return 'Response failed validation or processing. Review before retrying.'

_QUEUE_ORDER = ('email', 'research', 'campaign')
_last_kind = {}

def step(db,workspace,mode,now=None,fair=True):
    source='WIKIDATA' if mode=='live' else 'DEMO'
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
            result={'status':'ERROR','message':error_message(exc),'sales_readiness':'UNKNOWN'}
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
    args=parser.parse_args()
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
