"""Local development only. No cloud or outreach credentials required."""
import json, sqlite3, time, uuid, getpass, hmac
from http.cookies import SimpleCookie
import identity
import research
import qualification
import workstation
import emaildesk
import salesdesk
import commandcentre
from urllib.parse import urlsplit, parse_qs
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA busy_timeout=5000")
    db.executescript((ROOT / "schema.sql").read_text(encoding='utf-8'))
    return db

def seed(db):
    with db:
        db.execute("INSERT OR IGNORE INTO workspace VALUES ('demo','MOMO sandbox')")
        for i, name in enumerate(['Lakeview Clinic','Orchid Retail','Maple Logistics']):
            db.execute("INSERT OR IGNORE INTO lead(workspace,id,name,source) VALUES ('demo',?,?,'Synthetic')",(str(i),name))
            db.execute("INSERT OR IGNORE INTO job(workspace,lead,kind) VALUES ('demo',?,'research')",(str(i),))

def claim(db, workspace, now):
    with db:
        return db.execute("""UPDATE job SET token=?,expires=?,state='RUNNING'
            WHERE rowid=(SELECT rowid FROM job WHERE workspace=? AND
            (state='QUEUED' OR (state='RUNNING' AND expires<=?)) ORDER BY rowid LIMIT 1)
            RETURNING *""",(uuid.uuid4().hex,now+300,workspace,now)).fetchone()

def complete(db, workspace, token, result, now):
    with db:
        return db.execute("""UPDATE job SET state='DONE',token=NULL,expires=NULL,result=?
          WHERE workspace=? AND state='RUNNING' AND token=? AND expires>?""",
          (result,workspace,token,now)).rowcount == 1

class Handler(BaseHTTPRequestHandler):
    def guard(self, mutation=False):
        if self.headers.get('Host') not in ('127.0.0.1:8765','localhost:8765'): return False
        if mutation and self.headers.get('Origin') not in ('http://127.0.0.1:8765','http://localhost:8765'): return False
        return True

    def token(self):
        try:
            c=SimpleCookie(self.headers.get('Cookie',''))
            return c['lpm'].value if 'lpm' in c else ''
        except Exception: return ''

    def respond(self, status, obj, mime='application/json', cookie=None):
        body=json.dumps(obj).encode() if mime=='application/json' else obj
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self'; script-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if cookie: self.send_header('Set-Cookie',cookie)
        self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        if not self.guard(): return self.respond(403,{'error':'Forbidden'})
        files={'/':('index.html','text/html; charset=utf-8'),'/logo.png':('logo.png','image/png'),'/app.js':('app.js','text/javascript; charset=utf-8'),'/style.css':('style.css','text/css; charset=utf-8')}
        if self.path in files:
            name,mime=files[self.path]; return self.respond(200,(ROOT/name).read_bytes(),mime)
        try: path=urlsplit(self.path)
        except ValueError: return self.respond(400,{'error':'Invalid request path'})
        if self.path!='/api/office' and path.path!='/api/command-centre': return self.respond(404,{'error':'Not found'})
        db=self.server.db; user=identity.authenticate(db,self.token())
        if not user: return self.respond(401,{'error':'Sign in required'})
        if path.path=='/api/command-centre':
            if user['role']!='CEO': return self.respond(403,{'error':'Forbidden'})
            try:
                params=parse_qs(path.query,keep_blank_values=True,strict_parsing=True,max_num_fields=2)
                if set(params)-{'source','days'} or any(len(v)!=1 for v in params.values()):
                    raise ValueError()
                days=params.get('days',['30'])[0]
                if days not in ('7','30','90'): raise ValueError()
                report=commandcentre.view(db,user,params.get('source',['ORG'])[0],int(days))
            except ValueError:
                return self.respond(400,{'error':'Invalid reporting filters'})
            return self.respond(200,report)
        leads=identity.board(db,user)
        now_ts=int(time.time())
        if user['role']=='HR':
            activity=[]
        elif user['role']=='CEO':
            activity=[dict(r) for r in db.execute('''SELECT a.lead_id,a.event,a.detail,a.created,m.name actor FROM activity a
               JOIN member m ON m.workspace=a.workspace AND m.id=a.actor
               WHERE a.workspace=? ORDER BY a.id DESC LIMIT 100''',(user['workspace'],))]
        else:
            ids=sorted(r['id'] for r in leads)
            if not ids:
                activity=[]
            else:
                placeholders=','.join('?'*len(ids))
                sales_filter='' if user['role'] in identity.MANAGERS else " AND a.event NOT LIKE 'SALES_%'"
                activity=[dict(r) for r in db.execute(f'''SELECT a.lead_id,a.event,a.detail,a.created,m.name actor FROM activity a
                   JOIN member m ON m.workspace=a.workspace AND m.id=a.actor
                   WHERE a.workspace=? AND a.lead_id IN ({placeholders}){sales_filter}
                   ORDER BY a.id DESC LIMIT 100''',[user['workspace'],*ids])]
        return self.respond(200,{'as_of':now_ts,'user':dict(user),'leads':leads,'team':identity.team(db,user),'activity':activity,'research':research.campaign_view(db,user),'reports':research.reports(db,user,leads),'qualification':qualification.view(db,user,leads),'workstation':workstation.view(db,user),'email':emaildesk.view(db,user),'sales':salesdesk.view(db,user)})

    def do_POST(self):
        if not self.guard(True): return self.respond(403,{'error':'Forbidden'})
        db=self.server.db
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=10000 or self.headers.get_content_type()!='application/json': raise ValueError('Invalid request.')
            data=json.loads(self.rfile.read(n))
            if not isinstance(data,dict): raise ValueError('Invalid request.')
            if self.path=='/api/login':
                # Simple local process-wide throttling. Production needs persistent limits.
                if time.monotonic()<getattr(self.server,'retry_at',0): return self.respond(429,{'error':'Wait before retrying.'})
                token=identity.login(db,data.get('username'),data.get('password'))
                if not token:
                    self.server.retry_at=time.monotonic()+2
                    return self.respond(401,{'error':'Invalid credentials.'})
                return self.respond(200,{'ok':True},cookie='lpm='+token+'; HttpOnly; SameSite=Strict; Path=/; Max-Age=28800')
            user=identity.authenticate(db,self.token())
            if not user: return self.respond(401,{'error':'Sign in required'})
            if not hmac.compare_digest(self.headers.get('X-CSRF',''),user['csrf']): raise PermissionError()
            if self.path=='/api/logout':
                with db: db.execute('DELETE FROM session WHERE token_hash=?',(identity.digest(self.token()),))
                return self.respond(200,{'ok':True},cookie='lpm=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0')
            if self.path=='/api/members':
                if user['role'] not in {'CEO','HR'} or data.get('role')=='CEO' or (user['role']=='HR' and data.get('role')=='HR'): raise PermissionError()
                with db:
                    ident=identity.add_member(db,user['workspace'],data['username'],data['name'],data['role'],data['password'])
                    identity.audit(db,user,'MEMBER_CREATED',ident)
            elif self.path=='/api/member-active':
                if type(data.get('active')) is not bool: raise ValueError('Invalid activity state.')
                identity.set_active(db,user,data['member'],data['active'])
            elif self.path=='/api/profile':
                research.save_profile(db,user,data['company'],data['services'],data['ideal_client'])
            elif self.path=='/api/campaign':
                if data.get('source')=='WIKIDATA' and data.get('approve_public_source') is not True: raise PermissionError()
                research.create_campaign(db,user,data['title'],data['sector'],data['source'],data['limit_count'])
            elif self.path=='/api/research-retry':
                research.retry_research(db,user,data['lead'])
            elif self.path=='/api/qualification-policy':
                qualification.save_policy(db,user,data['weights'],data['threshold'])
            elif self.path=='/api/evidence':
                qualification.add_evidence(db,user,data['lead'],data['signal'],data['origin'],data['source_ref'],data['excerpt'],data['attested'])
            elif self.path=='/api/qualify':
                qualification.review_lead(db,user,data['lead'],data['references'],data['note'])
            elif self.path=='/api/handover':
                qualification.handover(db,user,data['lead'],data['sales_id'],data['note'])
            elif self.path=='/api/handover-resolve':
                qualification.resolve_handover(db,user,data['lead'],data['action'],data['note'])
            elif self.path=='/api/task-create':
                workstation.create_task(db,user,data['lead'],data['kind'],data['title'],data['details'],data['due'])
            elif self.path=='/api/task-reschedule':
                workstation.reschedule(db,user,data['task'],data['due'],data['note'])
            elif self.path=='/api/task-transition':
                workstation.transition(db,user,data['task'],data['action'],data['note'])
            elif self.path=='/api/interaction':
                workstation.record_interaction(db,user,data['lead'],data['channel'],data['direction'],data['outcome'],data['happened'],data['note'],data['attested'])
            elif self.path=='/api/email-campaign':
                emaildesk.campaign_create(db,user,data['title'],data['service'],data['template'])
            elif self.path=='/api/email-draft':
                emaildesk.create_draft(db,user,data['campaign'],data['lead'],data['mode'])
            elif self.path=='/api/email-edit':
                emaildesk.edit(db,user,data['draft'],data['revision'],data['subject'],data['body'],data['note'])
            elif self.path=='/api/email-transition':
                emaildesk.transition(db,user,data['draft'],data['revision'],data['action'],data['note'],data.get('attested',False))
            elif self.path=='/api/email-schedule':
                emaildesk.schedule(db,user,data['draft'],data['revision'],data['due'],data['note'])
            elif self.path=='/api/email-reply':
                emaildesk.record_reply(db,user,data['draft'],data['classification'],data['stop'],data['happened'],data['note'],data['attested'])
            elif self.path=='/api/sales-requirement':
                salesdesk.add_requirement(db,user,data['deal'],data['kind'],data['detail'],data['source'],data['attested'])
            elif self.path=='/api/sales-requirement-archive':
                salesdesk.archive_requirement(db,user,data['deal'],data['requirement'],data['note'])
            elif self.path=='/api/sales-meeting-create':
                salesdesk.meeting_create(db,user,data['deal'],data['kind'],data['due'],data['duration'],data['agenda'])
            elif self.path=='/api/sales-meeting-change':
                salesdesk.meeting_change(db,user,data['deal'],data['meeting'],data['action'],data['note'],data.get('due'),data.get('attested',False))
            elif self.path=='/api/sales-proposal':
                salesdesk.proposal_create(db,user,data['deal'],data['expected'],data['title'],data['scope'],data['terms'],data['amount'],data['valid_until'])
            elif self.path=='/api/sales-proposal-transition':
                salesdesk.proposal_transition(db,user,data['deal'],data['proposal'],data['action'],data['note'],data.get('attested',False))
            elif self.path=='/api/sales-negotiation':
                salesdesk.negotiation(db,user,data['deal'],data['proposal'],data['note'],data['source'],data['attested'])
            elif self.path=='/api/sales-close-request':
                salesdesk.request_close(db,user,data['deal'],data['outcome'],data['proposal'],data['reason'],data['source'],data['note'],data['attested'])
            elif self.path=='/api/sales-close-review':
                salesdesk.review_close(db,user,data['deal'],data['request'],data['action'],data['note'],data.get('attested',False))
            elif self.path=='/api/assign':
                identity.assign(db,user,data['lead'],data['member'],data['due'],data['reason'])
            elif self.path=='/api/review':
                identity.review(db,user,data['lead'],data['note'],data['stage'])
            else: return self.respond(404,{'error':'Not found'})
            return self.respond(200,{'ok':True})
        except PermissionError: return self.respond(403,{'error':'Action not permitted.'})
        except sqlite3.IntegrityError: return self.respond(409,{'error':'Record conflicts with existing data.'})
        except ValueError as exc:
            msg=str(exc).strip()
            safe=msg if (msg and len(msg)<=160 and '\n' not in msg and 'SQL' not in msg.upper() and 'JSON' not in msg.upper() and 'Expecting' not in msg and 'invalid literal' not in msg) else 'Invalid input. Check all fields and try again.'
            return self.respond(400,{'error':safe})
        except (TypeError,KeyError,AttributeError): return self.respond(400,{'error':'Invalid input. Check all fields and try again.'})

if __name__ == '__main__':
    (ROOT/'.data').mkdir(exist_ok=True)
    db=connect(ROOT/'.data'/'demo.sqlite')
    seed(db)
    research.ensure_profile(db,'demo')
    if not db.execute("SELECT 1 FROM member WHERE workspace='demo' AND role='CEO'").fetchone():
        print('Create the local sandbox CEO account. Username: ceo')
        while True:
            p=getpass.getpass('CEO password (12–128 characters): ')
            if p!=getpass.getpass('Confirm password: '): print('Passwords differ.'); continue
            try:
                with db: identity.add_member(db,'demo','ceo','Mohan · CEO','CEO',p)
                break
            except ValueError as e: print(e)
    with HTTPServer(('127.0.0.1',8765),Handler) as server:
        server.db=db
        print('Open http://127.0.0.1:8765  |  Ctrl+C to stop',flush=True)
        try: server.serve_forever()
        finally: db.close()
