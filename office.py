"""Local development only. No cloud or outreach credentials required."""
import csv, io, json, os, re, sqlite3, sys, threading, time, uuid, getpass, hmac
from contextlib import contextmanager
from http.cookies import SimpleCookie
import backup
import identity
import research
import qualification
import workstation
import emaildesk
import salesdesk
import commandcentre
import places
from urllib.parse import urlsplit, parse_qs
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def redirect_if_windowless(log_name, max_bytes=5_000_000, log_dir=None):
    """Redirect stdout/stderr to .data/logs/<log_name> when launched via pythonw.exe."""
    if sys.stdout is not None and sys.stderr is not None:
        return None
    target_dir = Path(log_dir) if log_dir is not None else ROOT / '.data' / 'logs'
    target_dir.mkdir(parents=True, exist_ok=True)
    log_path = target_dir / log_name
    if log_path.is_file() and log_path.stat().st_size >= max_bytes:
        prev = target_dir / (log_name + '.prev')
        log_path.replace(prev)
    stream = log_path.open('a', encoding='utf-8', buffering=1, errors='replace')
    if sys.stdout is None:
        sys.stdout = stream
    if sys.stderr is None:
        sys.stderr = stream
    return log_path

def _reject_json_constant(token):
    raise ValueError(f'Invalid JSON constant: {token}')

def ensure_columns(db):
    migrations=[
        ('member','must_change_password','INTEGER NOT NULL DEFAULT 0 CHECK(must_change_password IN (0,1))'),
        ('session','last_seen','INTEGER'),
        ('lead','created_at','INTEGER'),
        ('campaign','query_offset','INTEGER NOT NULL DEFAULT 0 CHECK(query_offset BETWEEN 0 AND 500)'),
        ('campaign','include_subclasses','INTEGER NOT NULL DEFAULT 0 CHECK(include_subclasses IN (0,1))'),
        ('campaign','city',"TEXT NOT NULL DEFAULT ''"),
        ('sales_handover','superseded_by_cycle','INTEGER NOT NULL DEFAULT 0 CHECK(superseded_by_cycle IN (0,1))'),
    ]
    started_tx = False
    if not db.in_transaction:
        db.execute('BEGIN IMMEDIATE')
        started_tx = True
    try:
        for table,col,definition in migrations:
            cols={r[1] for r in db.execute(f'PRAGMA table_info({table})')}
            if col not in cols:
                db.execute(f'ALTER TABLE {table} ADD COLUMN {col} {definition}')
                if (table,col)==('sales_handover','superseded_by_cycle'):
                    db.execute('DROP INDEX IF EXISTS one_active_handover')
                    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS one_active_handover ON sales_handover(workspace,lead_id) WHERE status IN ('PENDING','ACCEPTED') AND superseded_by_cycle=0")
        if started_tx:
            db.commit()
    except BaseException:
        if started_tx and db.in_transaction:
            db.rollback()
        raise

def migrate_overpass_source(db):
    """Idempotently widen CHECK(source IN ('DEMO','WIKIDATA')) to include 'OVERPASS'."""
    row = db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='campaign'").fetchone()
    if not row or "'OVERPASS'" in (row[0] or ''):
        return
    # Rebuild campaign & research_input preserving every existing row and FK.
    db.execute('PRAGMA foreign_keys=OFF')
    db.execute('BEGIN IMMEDIATE')
    try:
        # Re-check under write lock so concurrent startups cannot both rebuild campaign.
        row = db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='campaign'").fetchone()
        if not row or "'OVERPASS'" in (row[0] or ''):
            db.rollback()
            return
        cols_c = [r[1] for r in db.execute('PRAGMA table_info(campaign)')]
        c_list = ','.join(cols_c)
        db.execute('''CREATE TABLE campaign_new (
         workspace TEXT NOT NULL REFERENCES workspace(id), id TEXT NOT NULL,
         title TEXT NOT NULL, sector TEXT NOT NULL, region TEXT NOT NULL,
         city TEXT NOT NULL DEFAULT '',
         source TEXT NOT NULL CHECK(source IN ('DEMO','WIKIDATA','OVERPASS')),
         limit_count INTEGER NOT NULL CHECK(limit_count BETWEEN 1 AND 20),
         profile TEXT NOT NULL, created INTEGER NOT NULL,
         state TEXT NOT NULL DEFAULT 'QUEUED' CHECK(state IN ('QUEUED','RUNNING','DONE','ERROR')),
         token TEXT, expires INTEGER, attempts INTEGER NOT NULL DEFAULT 0,
         found INTEGER NOT NULL DEFAULT 0, added INTEGER NOT NULL DEFAULT 0, message TEXT NOT NULL DEFAULT '',
         query_offset INTEGER NOT NULL DEFAULT 0 CHECK(query_offset BETWEEN 0 AND 500),
         include_subclasses INTEGER NOT NULL DEFAULT 0 CHECK(include_subclasses IN (0,1)),
         PRIMARY KEY(workspace,id),
         CHECK((state='RUNNING')=(token IS NOT NULL AND expires IS NOT NULL))
        )''')
        db.execute(f'INSERT INTO campaign_new({c_list}) SELECT {c_list} FROM campaign')
        db.execute('DROP TABLE campaign')
        db.execute('ALTER TABLE campaign_new RENAME TO campaign')
        db.execute('CREATE INDEX IF NOT EXISTS campaign_queue_idx ON campaign(workspace,source,state)')

        db.execute('''CREATE TABLE research_input_new (
         workspace TEXT NOT NULL, lead_id TEXT NOT NULL, campaign_id TEXT NOT NULL,
         source_url TEXT NOT NULL, evidence TEXT NOT NULL, collected INTEGER NOT NULL,
         profile TEXT NOT NULL, source TEXT NOT NULL CHECK(source IN ('DEMO','WIKIDATA','OVERPASS')),
         attempts INTEGER NOT NULL DEFAULT 0,
         PRIMARY KEY(workspace,lead_id),
         FOREIGN KEY(workspace,lead_id) REFERENCES lead(workspace,id),
         FOREIGN KEY(workspace,campaign_id) REFERENCES campaign(workspace,id)
        )''')
        db.execute('INSERT INTO research_input_new SELECT workspace,lead_id,campaign_id,source_url,evidence,collected,profile,source,attempts FROM research_input')
        db.execute('DROP TABLE research_input')
        db.execute('ALTER TABLE research_input_new RENAME TO research_input')
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.execute('PRAGMA foreign_keys=ON')

def connect(path):
    db = sqlite3.connect(path, timeout=10.0)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=10000")
        schema_sql = (ROOT / "schema.sql").read_text(encoding='utf-8')
        for attempt in range(20):
            try:
                if str(path) != ':memory:':
                    db.execute("PRAGMA journal_mode=WAL")
                    db.execute("PRAGMA synchronous=FULL")
                db.executescript(schema_sql)
                ensure_columns(db)
                migrate_overpass_source(db)
                break
            except sqlite3.OperationalError as exc:
                if db.in_transaction:
                    db.rollback()
                msg = str(exc).lower()
                if ('locked' in msg or 'busy' in msg) and attempt < 19:
                    time.sleep(0.05 * (attempt + 1))
                    continue
                raise
        return db
    except BaseException:
        db.close()
        raise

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

def _csv_cell(value):
    s='' if value is None else str(value)
    if s and s[0] in ('=','+','-','@','\t','\r'):
        return "'"+s
    return s

def _export_pipeline_csv(db,user):
    leads=identity.board(db,user)
    qual=qualification.view(db,user,leads)['items']
    sales=salesdesk.view(db,user)
    deals_by_lead={}
    if sales:
        for d in sales['deals']:
            deals_by_lead[d['lead_id']]=d
    buf=io.StringIO(newline='')
    writer=csv.writer(buf)
    writer.writerow(['lead_id','name','source','stage','permission','qualification_status','score','deal_stage','forecast_inr','won_inr'])
    for l in leads:
        qitem=qual.get(l['id'],{})
        deal=deals_by_lead.get(l['id'])
        writer.writerow([_csv_cell(v) for v in (
            l['id'],l['name'],l['source'],l['stage'],l['permission'],
            qitem.get('status',''),qitem.get('review',{}).get('score','') if qitem.get('review') else '',
            deal['stage'] if deal else '',
            f"{deal['forecast_minor']/100:.2f}" if deal else '',
            f"{deal['closed_amount_minor']/100:.2f}" if deal and deal['stage']=='WON' else '',
        )])
    return buf.getvalue().encode('utf-8')

_ORIGIN_RE = re.compile(r'https://[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)*\.[a-z]{2,}\Z')

def load_public_origin(config_path=None):
    """Optional HTTPS tunnel origin from LPM_PUBLIC_ORIGIN env or .data/portal.json."""
    raw = os.environ.get('LPM_PUBLIC_ORIGIN', '').strip().rstrip('/')
    if not raw:
        p = Path(config_path) if config_path is not None else ROOT / '.data' / 'portal.json'
        if p.is_file():
            try:
                cfg = json.loads(p.read_text(encoding='utf-8'))
                if isinstance(cfg, dict):
                    raw = str(cfg.get('public_origin', '')).strip().rstrip('/')
            except (OSError, ValueError):
                return ''
    if not raw:
        return ''
    return raw if _ORIGIN_RE.fullmatch(raw) else ''

def allowed_hosts_and_origins(public_origin=''):
    hosts = {'127.0.0.1:8765', 'localhost:8765'}
    origins = {'http://127.0.0.1:8765', 'http://localhost:8765'}
    if public_origin and _ORIGIN_RE.fullmatch(public_origin):
        hosts.add(urlsplit(public_origin).netloc)
        origins.add(public_origin)
    return hosts, origins

class Handler(BaseHTTPRequestHandler):
    timeout = 15

    @contextmanager
    def open_db(self):
        path = getattr(self.server, 'db_path', None)
        if path is not None:
            conn = connect(path)
            try:
                yield conn
            finally:
                conn.close()
        else:
            lock = getattr(self.server, 'db_lock', None)
            if lock is None:
                yield self.server.db
            else:
                with lock:
                    yield self.server.db

    def limiter(self):
        lim = getattr(self.server, 'login_limiter', None)
        if lim is None:
            lim = identity.LoginLimiter()
            self.server.login_limiter = lim
        return lim

    def _public_origin(self):
        return getattr(self.server, 'public_origin', '') or ''

    def _is_remote_https(self):
        pub = self._public_origin()
        return bool(pub) and self.headers.get('Host') == urlsplit(pub).netloc

    def guard(self, mutation=False):
        hosts, origins = allowed_hosts_and_origins(self._public_origin())
        if self.headers.get('Host') not in hosts: return False
        if mutation and self.headers.get('Origin') not in origins: return False
        return True

    def token(self):
        try:
            c=SimpleCookie(self.headers.get('Cookie',''))
            return c['lpm'].value if 'lpm' in c else ''
        except Exception: return ''

    def respond(self, status, obj, mime='application/json', cookie=None, extra_headers=None):
        body=json.dumps(obj).encode() if mime=='application/json' else obj
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Permissions-Policy','camera=(), microphone=(), geolocation=()')
        self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self'; script-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if extra_headers:
            for k,v in extra_headers.items(): self.send_header(k,v)
        if cookie: self.send_header('Set-Cookie',cookie)
        self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        if not self.guard(): return self.respond(403,{'error':'Forbidden'})
        try: path=urlsplit(self.path)
        except ValueError: return self.respond(400,{'error':'Invalid request path'})
        req_path=path.path
        files={
            '/':('index.html','text/html; charset=utf-8'),
            '/logo.png':('logo.png','image/png'),
            '/favicon.svg':('favicon.svg','image/svg+xml'),
            '/favicon-32.png':('favicon-32.png','image/png'),
            '/apple-touch-icon.png':('apple-touch-icon.png','image/png'),
            '/app.js':('app.js','text/javascript; charset=utf-8'),
            '/ui/format.js':('ui/format.js','text/javascript; charset=utf-8'),
            '/ui/charts.js':('ui/charts.js','text/javascript; charset=utf-8'),
            '/style.css':('style.css','text/css; charset=utf-8'),
        }
        if req_path in files:
            name,mime=files[req_path]; payload=(ROOT/name).read_bytes()
            if name in ('logo.png','favicon.svg','favicon-32.png','apple-touch-icon.png','style.css','app.js','ui/format.js','ui/charts.js'):
                import hashlib
                cc='public, max-age=86400' if name in ('favicon.svg','favicon-32.png','apple-touch-icon.png') else 'no-cache'
                etag='"'+hashlib.sha256(payload).hexdigest()[:16]+'"'
                if self.headers.get('If-None-Match')==etag:
                    self.send_response(304); self.send_header('ETag',etag); self.send_header('Cache-Control',cc); self.end_headers(); return
                return self.respond(200,payload,mime,extra_headers={'ETag':etag,'Cache-Control':cc})
            return self.respond(200,payload,mime)
        if req_path=='/favicon.ico':
            svg=(ROOT/'favicon.svg').read_bytes()
            return self.respond(200,svg,'image/svg+xml',extra_headers={'Cache-Control':'public, max-age=86400'})
        if self.path=='/api/health':
            return self.respond(200,{'ok':True,'version':'23.1','outreach_enabled':False,'schedule':'24/7'})
        valid_sections={'/api/section/'+s for s in ('bootstrap','leads','research','qualification','workstation','email','sales','activity','team')}
        if self.path!='/api/office' and path.path not in ('/api/command-centre','/api/export/pipeline.csv','/api/duplicates') and path.path not in valid_sections: return self.respond(404,{'error':'Not found'})
        with self.open_db() as db:
            user=identity.authenticate(db,self.token())
            if not user: return self.respond(401,{'error':'Sign in required'})
            if path.path=='/api/duplicates':
                if user['role'] not in identity.MANAGERS: return self.respond(403,{'error':'Forbidden'})
                pairs=research.duplicate_candidates(db,user)
                return self.respond(200,{'pairs':pairs,'count':len(pairs)})
            if path.path=='/api/export/pipeline.csv':
                if user['role'] not in {'CEO','HEAD'} or path.query: return self.respond(403 if user['role'] not in {'CEO','HEAD'} else 400,{'error':'Forbidden' if user['role'] not in {'CEO','HEAD'} else 'Invalid export request'})
                csv_bytes=_export_pipeline_csv(db,user)
                with db: identity.audit(db,user,'EXPORT_PIPELINE_CSV','Exported redacted pipeline summary CSV')
                return self.respond(200,csv_bytes,'text/csv; charset=utf-8',extra_headers={'Content-Disposition':'attachment; filename="lpm-pipeline-redacted.csv"'})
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
            now_ts=int(time.time())
            if path.path.startswith('/api/section/'):
                sec=path.path.rsplit('/',1)[-1]
                try:
                    params=parse_qs(path.query,keep_blank_values=True,strict_parsing=True,max_num_fields=3)
                    if set(params)-{'limit','offset','q'} or any(len(v)!=1 for v in params.values()):
                        raise ValueError()
                    limit=min(200,max(1,int(params.get('limit',['50'])[0])))
                    offset=max(0,int(params.get('offset',['0'])[0]))
                    qtext=params.get('q',[''])[0].strip().casefold()[:80]
                except ValueError:
                    return self.respond(400,{'error':'Invalid pagination filters'})
                leads=identity.board(db,user)
                if qtext:
                    leads=[l for l in leads if qtext in l['name'].casefold() or qtext in l['source'].casefold()]
                wp=identity.workspace_policy(db,user['workspace']) if user['role'] in {'CEO','HEAD'} else None
                if sec=='bootstrap':
                    return self.respond(200,{'as_of':now_ts,'user':dict(user),'workspace_policy':wp,'lead_count':len(leads)})
                if sec=='leads':
                    page=leads[offset:offset+limit]
                    return self.respond(200,{'as_of':now_ts,'total':len(leads),'offset':offset,'limit':limit,'leads':page,'reports':research.reports(db,user,page)})
                if sec=='research':
                    return self.respond(200,{'as_of':now_ts,'research':research.campaign_view(db,user)})
                if sec=='qualification':
                    page=leads[offset:offset+limit]
                    return self.respond(200,{'as_of':now_ts,'total':len(leads),'offset':offset,'limit':limit,'qualification':qualification.view(db,user,page)})
                if sec=='workstation':
                    return self.respond(200,{'as_of':now_ts,'workstation':workstation.view(db,user)})
                if sec=='email':
                    return self.respond(200,{'as_of':now_ts,'email':emaildesk.view(db,user)})
                if sec=='sales':
                    return self.respond(200,{'as_of':now_ts,'sales':salesdesk.view(db,user)})
                if sec=='team':
                    return self.respond(200,{'as_of':now_ts,'team':identity.team(db,user),'workspace_policy':wp})
                # activity
                if user['role']=='HR':
                    acts=[]; total=0
                elif user['role']=='CEO':
                    total=db.execute('SELECT count(*) FROM activity WHERE workspace=?',(user['workspace'],)).fetchone()[0]
                    acts=[dict(r) for r in db.execute('''SELECT a.lead_id,a.event,a.detail,a.created,m.name actor FROM activity a
                        JOIN member m ON m.workspace=a.workspace AND m.id=a.actor WHERE a.workspace=? ORDER BY a.id DESC LIMIT ? OFFSET ?''',(user['workspace'],limit,offset))]
                else:
                    ids=sorted(r['id'] for r in leads)
                    if not ids: acts=[]; total=0
                    else:
                        placeholders=','.join('?'*len(ids))
                        sf='' if user['role'] in identity.MANAGERS else " AND a.event NOT LIKE 'SALES_%'"
                        total=db.execute(f'SELECT count(*) FROM activity a WHERE a.workspace=? AND a.lead_id IN ({placeholders}){sf}',[user['workspace'],*ids]).fetchone()[0]
                        acts=[dict(r) for r in db.execute(f'''SELECT a.lead_id,a.event,a.detail,a.created,m.name actor FROM activity a
                            JOIN member m ON m.workspace=a.workspace AND m.id=a.actor WHERE a.workspace=? AND a.lead_id IN ({placeholders}){sf}
                            ORDER BY a.id DESC LIMIT ? OFFSET ?''',[user['workspace'],*ids,limit,offset])]
                return self.respond(200,{'as_of':now_ts,'total':total,'offset':offset,'limit':limit,'activity':acts})
            leads=identity.board(db,user)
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
            wp=identity.workspace_policy(db,user['workspace']) if user['role'] in {'CEO','HEAD'} else None
            pstatus=places.public_status(getattr(self.server,'places_cfg_path',None)) if user['role'] in identity.MANAGERS else None
            payload={'as_of':now_ts,'user':dict(user),'workspace_policy':wp,'places':pstatus,'leads':leads,'team':identity.team(db,user),'activity':activity,'research':research.campaign_view(db,user),'reports':research.reports(db,user,leads),'qualification':qualification.view(db,user,leads),'workstation':workstation.view(db,user),'email':emaildesk.view(db,user),'sales':salesdesk.view(db,user)}
        return self.respond(200,payload)

    def do_POST(self):
        if not self.guard(True): return self.respond(403,{'error':'Forbidden'})
        try:
            n=int(self.headers.get('Content-Length','0'))
            max_len=65536 if self.path=='/api/import-csv' else 10000
            if not 0<n<=max_len or self.headers.get_content_type()!='application/json': raise ValueError('Invalid request.')
            data=json.loads(self.rfile.read(n),parse_constant=_reject_json_constant)
            if not isinstance(data,dict): raise ValueError('Invalid request.')
            with self.open_db() as db:
                if self.path=='/api/login':
                    lim=self.limiter()
                    username=data.get('username','')
                    if lim.wait_seconds(username)>0: return self.respond(429,{'error':'Too many attempts. Wait before retrying.'})
                    token=identity.login(db,username,data.get('password'))
                    if not token:
                        lim.fail(username)
                        return self.respond(401,{'error':'Invalid credentials.'})
                    lim.succeed(username)
                    sec='; Secure' if self._is_remote_https() else ''
                    return self.respond(200,{'ok':True},cookie='lpm='+token+'; HttpOnly; SameSite=Strict; Path=/; Max-Age=28800'+sec)
                user=identity.authenticate(db,self.token())
                if not user: return self.respond(401,{'error':'Sign in required'})
                if not hmac.compare_digest(self.headers.get('X-CSRF',''),user['csrf']): raise PermissionError()
                if self.path=='/api/logout':
                    with db:
                        db.execute('DELETE FROM session WHERE token_hash=?',(identity.digest(self.token()),))
                        identity.audit(db,user,'LOGOUT',user['name']+' signed out')
                    sec='; Secure' if self._is_remote_https() else ''
                    return self.respond(200,{'ok':True},cookie='lpm=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0'+sec)
                if self.path=='/api/change-password':
                    identity.change_password(db,user,self.token(),data['current_password'],data['new_password'])
                elif self.path=='/api/reset-password':
                    identity.reset_password(db,user,data['member'],data['new_password'])
                elif self.path=='/api/session-revoke':
                    identity.revoke_sessions(db,user,self.token(),data.get('member'))
                elif self.path=='/api/workspace-policy':
                    identity.save_workspace_policy(db,user,data['require_two_person'],data.get('idle_timeout',identity.DEFAULT_IDLE_TIMEOUT))
                elif self.path=='/api/members':
                    if user['role'] not in {'CEO','HR'} or data.get('role')=='CEO' or (user['role']=='HR' and data.get('role')=='HR'): raise PermissionError()
                    with db:
                        ident=identity.add_member(db,user['workspace'],data['username'],data['name'],data['role'],data['password'],must_change=True)
                        identity.audit(db,user,'MEMBER_CREATED',f"{data['name'].strip()} ({data['role']})")
                elif self.path=='/api/member-active':
                    if type(data.get('active')) is not bool: raise ValueError('Invalid activity state.')
                    identity.set_active(db,user,data['member'],data['active'])
                elif self.path=='/api/profile':
                    research.save_profile(db,user,data['company'],data['services'],data['ideal_client'])
                elif self.path=='/api/campaign':
                    if data.get('source') in research.PUBLIC_SOURCES and data.get('approve_public_source') is not True: raise PermissionError()
                    research.create_campaign(db,user,data['title'],data['sector'],data['source'],data['limit_count'],
                        region=data.get('region',research.REGION),
                        query_offset=data.get('query_offset',0),
                        include_subclasses=bool(data.get('include_subclasses',False)),
                        city=data.get('city',''))
                elif self.path=='/api/import-csv':
                    res=research.import_csv(db,user,data['csv_text'],data['synthetic'],data['source_ref'],bool(data.get('dry_run',True)))
                    return self.respond(200,res)
                elif self.path=='/api/fetch-page-summary':
                    if user['role'] not in identity.MANAGERS|{'EXECUTIVE'}: raise PermissionError()
                    res=research.fetch_public_text(data['url'])
                    return self.respond(200,res)
                elif self.path=='/api/audit-website':
                    if user['role'] not in identity.MANAGERS|{'EXECUTIVE'}: raise PermissionError()
                    res=research.audit_website(data['url'])
                    return self.respond(200,res)
                elif self.path=='/api/places-config':
                    if user['role']!='CEO': raise PermissionError()
                    cfg_p=getattr(self.server,'places_cfg_path',None)
                    if data.get('action')=='clear':
                        st=places.clear_config(cfg_p)
                        with db: identity.audit(db,user,'PLACES_KEY_REMOVED','Removed BYOK Google Places API key')
                        return self.respond(200,{'ok':True,'places':st})
                    st=places.save_config(data.get('api_key',''),int(data.get('daily_cap',places.DEFAULT_DAILY_CAP)),cfg_p)
                    with db: identity.audit(db,user,'PLACES_KEY_SAVED',f"Saved BYOK Google Places key ({st['masked_key']}, cap {st['daily_cap']}/day)")
                    return self.respond(200,{'ok':True,'places':st})
                elif self.path=='/api/places-search':
                    cfg_p=getattr(self.server,'places_cfg_path',None)
                    res=places.search_places(db,user,data.get('query',''),int(data.get('max_results',10)),cfg_path=cfg_p)
                    return self.respond(200,res)
                elif self.path=='/api/places-import':
                    res=places.import_selected(db,user,data.get('items',[]))
                    return self.respond(200,res)
                elif self.path=='/api/osm-search':
                    res=research.search_osm_live(db,user,data.get('query',''),int(data.get('max_results',10)))
                    return self.respond(200,res)
                elif self.path=='/api/osm-import':
                    res=research.import_osm_selected(db,user,data.get('items',[]))
                    return self.respond(200,res)
                elif self.path=='/api/research-retry':
                    research.retry_research(db,user,data['lead'])
                elif self.path=='/api/campaign-retry':
                    research.retry_campaign(db,user,data['campaign'])
                elif self.path=='/api/campaign-delete':
                    research.delete_campaign(db,user,data['campaign'])
                elif self.path=='/api/smart-discover':
                    if user['role'] not in identity.MANAGERS: raise PermissionError()
                    parsed=research.parse_natural_query(data.get('query',''))
                    if data.get('confirm') is True:
                        if parsed['source'] in research.PUBLIC_SOURCES and data.get('approve_public_source') is not True:
                            raise PermissionError('Confirm public-source discovery to start this campaign.')
                        cid=research.create_campaign(db,user,parsed['title'],parsed['sector'],parsed['source'],parsed['limit_count'],
                            region=parsed['region'],city=parsed['city'])
                        return self.respond(200,{'ok':True,'campaign_id':cid,'parsed':parsed})
                    return self.respond(200,{'ok':True,'parsed':parsed})
                elif self.path=='/api/manual-lead':
                    research.manual_lead(db,user,data['name'],data['synthetic'],data['source_ref'],data['evidence'])
                elif self.path=='/api/ai-feedback':
                    research.ai_feedback(db,user,data['target_kind'],data['target_id'],data['rating'],data.get('note',''))
                elif self.path=='/api/backup':
                    if user['role']!='CEO': raise PermissionError()
                    db_file=getattr(self.server,'db_path',None)
                    if db_file is None or not Path(db_file).is_file():
                        raise ValueError('Backup unavailable for in-memory database.')
                    bdir=getattr(self.server,'backup_dir',Path(db_file).parent/'backups')
                    try:
                        created=backup.create(Path(db_file),Path(bdir),keep=7)
                    except Exception as exc:
                        with db:
                            now_b=int(time.time())
                            db.execute("INSERT INTO bridge_runtime(workspace,state,updated,backup_status,error) VALUES(?,'STOPPED',?,'ERROR','') ON CONFLICT(workspace) DO UPDATE SET updated=excluded.updated,backup_status='ERROR'",(user['workspace'],now_b))
                            identity.audit(db,user,'BACKUP_FAILED',f'Manual backup failed ({type(exc).__name__})')
                        raise ValueError('Backup failed. Check disk space and directory permissions.') from exc
                    with db:
                        now_b=int(time.time())
                        db.execute("INSERT INTO bridge_runtime(workspace,state,updated,last_backup,backup_status,error) VALUES(?,'STOPPED',?,?,'OK','') ON CONFLICT(workspace) DO UPDATE SET updated=excluded.updated,last_backup=excluded.last_backup,backup_status='OK'",(user['workspace'],now_b,now_b))
                        identity.audit(db,user,'BACKUP_CREATED',created.name)
                    return self.respond(200,{'ok':True,'file':created.name})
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
                elif self.path=='/api/opportunity-reopen':
                    qualification.reopen_for_opportunity(db,user,data['lead'],data['reason'])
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
        except PermissionError as exc:
            msg=str(exc).strip()
            return self.respond(403,{'error':msg if (msg and len(msg)<=160 and '\n' not in msg) else 'Action not permitted.'})
        except sqlite3.IntegrityError: return self.respond(409,{'error':'Record conflicts with existing data.'})
        except ValueError as exc:
            msg=str(exc).strip()
            safe=msg if (msg and len(msg)<=160 and '\n' not in msg and 'SQL' not in msg.upper() and 'JSON' not in msg.upper() and 'Expecting' not in msg and 'invalid literal' not in msg) else 'Invalid input. Check all fields and try again.'
            return self.respond(400,{'error':safe})
        except (TypeError,KeyError,AttributeError): return self.respond(400,{'error':'Invalid input. Check all fields and try again.'})

if __name__ == '__main__':
    data_dir = ROOT/'.data'
    data_dir.mkdir(exist_ok=True)
    redirect_if_windowless('portal.log')
    if not identity.restrict_private_path(data_dir, is_dir=True):
        print('Warning: restrict permissions on .data manually for your Windows account.',flush=True)
    db_path = data_dir/'demo.sqlite'
    db=connect(db_path)
    try:
        with db:
            db.execute("INSERT OR IGNORE INTO workspace VALUES ('demo','MOMO IT TECHNOLOGIES')")
        if '--seed-demo' in sys.argv[1:] or os.environ.get('LPM_SEED_DEMO')=='1':
            seed(db)
        research.ensure_profile(db,'demo')
        if not db.execute("SELECT 1 FROM member WHERE workspace='demo' AND role='CEO'").fetchone():
            if sys.stdin is None:
                raise SystemExit('Run Start.cmd once in a terminal to create the initial CEO password before using background mode.')
            print('Create the local sandbox CEO account. Username: ceo')
            while True:
                p=getpass.getpass('CEO password (12–128 characters): ')
                if p!=getpass.getpass('Confirm password: '): print('Passwords differ.'); continue
                try:
                    with db: identity.add_member(db,'demo','ceo','Mohan · CEO','CEO',p)
                    break
                except ValueError as e: print(e)
    finally:
        db.close()
    with ThreadingHTTPServer(('127.0.0.1',8765),Handler) as server:
        server.daemon_threads=True
        server.db_path=db_path
        server.public_origin=load_public_origin()
        server.login_limiter=identity.LoginLimiter()
        if server.public_origin:
            print(f'Remote HTTPS tunnel origin allowed: {server.public_origin}',flush=True)
        print('Open http://127.0.0.1:8765  |  Ctrl+C to stop',flush=True)
        server.serve_forever()
