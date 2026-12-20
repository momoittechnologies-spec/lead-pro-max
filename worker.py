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

def step(db,workspace,mode,now=None):
    source='WIKIDATA' if mode=='live' else 'DEMO'
    clock=now or (lambda:int(time.time()))
    research.heartbeat(db,workspace,mode,'CHECKING',clock())
    draft=emaildesk.claim(db,workspace,mode,clock())
    if draft:
        research.heartbeat(db,workspace,mode,'EMAIL_DRAFTING',clock())
        try: candidate=emaildesk.generate(draft);error=None
        except Exception as exc: candidate=None;error=error_message(exc)
        done=emaildesk.finish(db,draft,clock(),candidate,error)
        research.heartbeat(db,workspace,mode,'IDLE',clock())
        return ('email draft: '+(error or 'Human review required')) if done else 'email draft lease expired or cancelled'
    job=research.claim_research(db,workspace,source,clock())
    if job:
        research.heartbeat(db,workspace,mode,'ANALYSING',clock())
        try: result=research.analyse(job,mode)
        except Exception as exc:
            result={'status':'ERROR','message':error_message(exc),'sales_readiness':'UNKNOWN'}
        done=research.finish_research(db,job,result,clock())
        research.heartbeat(db,workspace,mode,'IDLE',clock())
        return ('research: '+result['status']) if done else 'research lease expired'
    campaign=research.claim_campaign(db,workspace,source,clock())
    if campaign:
        research.heartbeat(db,workspace,mode,'DISCOVERING',clock())
        try: records=research.discover(campaign);error=None
        except Exception as exc: records=[];error=error_message(exc)
        done=research.finish_campaign(db,workspace,campaign['token'],records,clock(),error)
        research.heartbeat(db,workspace,mode,'IDLE',clock())
        return ('discovery: '+(error or f'{len(records)} matches')) if done else 'campaign lease expired'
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
                if office_open() or args.after_hours_demo:
                    print(step(db,'demo',args.mode),flush=True)
                else:
                    research.heartbeat(db,'demo',args.mode,'PAUSED_OUTSIDE_HOURS',int(time.time()))
                    print('Paused until office hours',flush=True)
                if args.once: break
                time.sleep(15)
        except KeyboardInterrupt:
            print('Worker stopped; unfinished leases recover after expiry.',flush=True)
        finally:
            research.heartbeat(db,'demo',args.mode,'STOPPED',int(time.time()))
            db.close()

if __name__=='__main__': main()
