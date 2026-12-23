"""Authenticated HTTP integration test; no external calls or real accounts."""
import json, tempfile, threading, unittest
from http.server import HTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from office import Handler, connect, seed
import identity, research, worker, workstation
import time

class ResearchHTTP(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.path=t.name+'/test.sqlite'
        db=connect(self.path);seed(db);research.ensure_profile(db,'demo')
        with db:
            identity.add_member(db,'demo','ceo','Test CEO','CEO','test-password-123')
            identity.add_member(db,'demo','hr1','Test HR','HR','test-password-123')
            identity.add_member(db,'demo','exec1','Test Executive','EXECUTIVE','test-password-123')
            identity.add_member(db,'demo','sales1','Test Sales','SALES','test-password-123')
        db.close()
        server=HTTPServer(('127.0.0.1',0),Handler);self.server=server
        def run():
            server.db=connect(self.path);server.serve_forever();server.db.close()
        thread=threading.Thread(target=run);thread.start()
        def close(): server.shutdown();thread.join();server.server_close()
        self.addCleanup(close)
    def req(self,path,data=None,cookie='',csrf=''):
        h={'Host':'127.0.0.1:8765','Cookie':cookie,'X-CSRF':csrf,'Origin':'http://127.0.0.1:8765','Content-Type':'application/json'}
        r=Request('http://127.0.0.1:'+str(self.server.server_port)+path,
                  data=None if data is None else json.dumps(data).encode(),headers=h)
        try:
            with urlopen(r,timeout=5) as x: return x.status,x.headers,x.read()
        except HTTPError as x: return x.code,x.headers,x.read()
    def login(self,user):
        status,headers,_=self.req('/api/login',{'username':user,'password':'test-password-123'})
        self.assertEqual(status,200)
        cookie=headers['Set-Cookie'].split(';')[0]
        status,_,data=self.req('/api/office',cookie=cookie)
        self.assertEqual(status,200)
        return cookie,json.loads(data)['user']['csrf'],json.loads(data)
    def test_command_centre_http_access_and_filters(self):
        # Minimal unauthenticated loopback liveness check leaks no workspace data.
        st,_,hraw=self.req('/api/health')
        self.assertEqual(st,200)
        hdata=json.loads(hraw)
        self.assertEqual((hdata['ok'],hdata['version'],hdata['outreach_enabled']),(True,'24.0',False))
        self.assertNotIn('workspace',hdata)
        for asset in ('/ui/format.js','/ui/charts.js'):
            ast,ahdrs,_=self.req(asset)
            self.assertEqual(ast,200)
            self.assertTrue(ahdrs['ETag'])
        endpoint='/api/command-centre'
        self.assertEqual(self.req(endpoint)[0],401)
        cookie,csrf,_=self.login('ceo')
        status,headers,raw=self.req(endpoint,cookie=cookie)
        self.assertEqual(status,200)
        self.assertEqual(headers['Cache-Control'],'no-store')
        self.assertEqual(json.loads(raw)['funnel']['discovered'],0)
        status,_,raw=self.req(endpoint+'?source=SYNTHETIC&days=7',cookie=cookie)
        self.assertEqual(status,200)
        self.assertEqual(json.loads(raw)['funnel']['discovered'],3)
        for suffix in ('?source=ALL','?days=14','?days=7&days=30','?unknown=1','?source=','?days'):
            self.assertEqual(self.req(endpoint+suffix,cookie=cookie)[0],400)
        self.assertEqual(self.req(endpoint,{},cookie,csrf)[0],404)
        for role in ('hr1','exec1','sales1'):
            cookie,_,_=self.login(role)
            self.assertEqual(self.req(endpoint,cookie=cookie)[0],403)

    def test_portal_research_workflow(self):
        self.assertEqual(self.req('/api/office')[0],401)
        c,csrf,office=self.login('ceo')
        self.assertEqual(office['research']['profile']['company'],'MOMO IT TECHNOLOGIES')
        profile={'company':'MOMO','services':'Custom software\nERP','ideal_client':'Hospitals in Andhra Pradesh'}
        self.assertEqual(self.req('/api/profile',profile,c,csrf)[0],200)
        camp={'title':'Test campaign','sector':'HEALTHCARE','source':'WIKIDATA','limit_count':10,'approve_public_source':False}
        self.assertEqual(self.req('/api/campaign',camp,c,csrf)[0],403)
        camp['source']='DEMO'
        self.assertEqual(self.req('/api/campaign',camp,c)[0],403)
        self.assertEqual(self.req('/api/campaign',camp,c,csrf)[0],200)
        self.assertEqual(self.req('/api/campaign',camp,c,csrf)[0],400)
        db=connect(self.path)
        try:
            for _ in range(3): worker.step(db,'demo','demo')
        finally: db.close()
        status,_,data=self.req('/api/office',cookie=c);self.assertEqual(status,200)
        data=json.loads(data)
        self.assertEqual(data['research']['campaigns'][0]['analysed'],2)
        self.assertEqual(data['reports']['demo:clinic-a']['report']['sales_readiness'],'UNKNOWN')
        self.assertEqual(self.req('/api/logout',{},c,csrf)[0],200)
        self.assertEqual(self.req('/api/office',cookie=c)[0],401)
        h,hcsrf,hr=self.login('hr1')
        self.assertIsNone(hr['research']);self.assertEqual(hr['reports'],{})
        self.assertEqual(self.req('/api/campaign',camp,h,hcsrf)[0],403)

    def test_qualification_handover_http(self):
        c,csrf,_=self.login('ceo')
        # Find scoped sales member ID in the manager's response.
        _,_,raw=self.req('/api/office',cookie=c)
        sales_id=next(m['id'] for m in json.loads(raw)['team'] if m['username']=='sales1')
        refs={}
        for signal in ('FIT','NEED','ENGAGEMENT','PERMISSION'):
            payload={'lead':'0','signal':signal,'origin':'SYNTHETIC','source_ref':'Fictional case file','excerpt':'Synthetic evidence for '+signal,'attested':True}
            self.assertEqual(self.req('/api/evidence',payload,c,csrf)[0],200)
        _,_,raw=self.req('/api/office',cookie=c)
        for ev in json.loads(raw)['qualification']['items']['0']['evidence']:
            refs[ev['signal']]=ev['id']
        payload={'lead':'0','references':refs,'note':'Reviewed synthetic example'}
        self.assertEqual(self.req('/api/qualify',payload,c)[0],403)
        self.assertEqual(self.req('/api/qualify',payload,c,csrf)[0],200)
        _,_,raw=self.req('/api/office',cookie=c)
        self.assertEqual(json.loads(raw)['qualification']['items']['0']['status'],'READY_FOR_HANDOVER')
        self.assertEqual(self.req('/api/handover',{'lead':'0','sales_id':sales_id,'note':'Synthetic handover'},c,csrf)[0],200)
        s,sc,office=self.login('sales1')
        self.assertEqual([l['id'] for l in office['leads']],['0'])
        self.assertEqual(self.req('/api/handover-resolve',{'lead':'0','action':'ACCEPT','note':'Accepted internally'},s,sc)[0],200)
        self.assertEqual(self.req('/api/evidence',{'lead':'0','signal':'OPT_OUT','origin':'SYNTHETIC','source_ref':'Fictional reply','excerpt':'Do not contact','attested':True},s,sc)[0],200)
        _,_,raw=self.req('/api/office',cookie=s);self.assertEqual(json.loads(raw)['leads'],[])
        _,_,raw=self.req('/api/office',cookie=c);self.assertEqual(json.loads(raw)['qualification']['items']['0']['status'],'DO_NOT_CONTACT')
        self.assertEqual(self.req('/api/handover',{'lead':'0','sales_id':sales_id,'note':'Not allowed'},c,csrf)[0],400)

    def test_workstation_http(self):
        c,csrf,office=self.login('ceo')
        exec_id=next(m['id'] for m in office['team'] if m['username']=='exec1')
        self.assertEqual(self.req('/api/assign',{'lead':'0','member':exec_id,'due':workstation.day(time.time()),'reason':'Fictional assignment'},c,csrf)[0],200)
        e,ec,office=self.login('exec1')
        self.assertEqual(len(office['workstation']['assignments']),1)
        task={'lead':'0','kind':'RESEARCH','title':'Research sample','details':'Check public evidence','due':workstation.local_stamp(time.time()+3600)}
        self.assertEqual(self.req('/api/task-create',task,e)[0],403)
        self.assertEqual(self.req('/api/task-create',task,e,ec)[0],200)
        _,_,raw=self.req('/api/office',cookie=e)
        tid=json.loads(raw)['workstation']['tasks'][0]['id']
        self.assertEqual(self.req('/api/task-transition',{'task':tid,'action':'APPROVE','note':'Invalid'},e,ec)[0],403)
        self.assertEqual(self.req('/api/task-transition',{'task':tid,'action':'SUBMIT','note':'Sample result'},e,ec)[0],200)
        self.assertEqual(self.req('/api/task-transition',{'task':tid,'action':'APPROVE','note':'Reviewed'},c,csrf)[0],200)
        self.assertEqual(self.req('/api/task-create',task,e,ec)[0],200)
        self.assertEqual(self.req('/api/interaction',{'lead':'0','channel':'EMAIL','direction':'INBOUND','outcome':'OPT_OUT','happened':workstation.local_stamp(time.time()),'note':'Fictional stop request','attested':True},e,ec)[0],200)
        _,_,raw=self.req('/api/office',cookie=c);data=json.loads(raw)
        self.assertEqual({t['state'] for t in data['workstation']['tasks']},{'CANCELLED','APPROVED'})
        self.assertEqual(data['qualification']['items']['0']['status'],'DO_NOT_CONTACT')
        _,_,raw=self.req('/api/office',cookie=e)
        self.assertEqual(json.loads(raw)['workstation']['tasks'],[])
        h,hc,office=self.login('hr1')
        self.assertIsNone(office['workstation'])
        self.assertEqual(self.req('/api/task-create',task,h,hc)[0],403)

    def test_email_department_http(self):
        c,csrf,office=self.login('ceo')
        exec_id=next(m['id'] for m in office['team'] if m['username']=='exec1')
        self.assertEqual(self.req('/api/assign',{'lead':'0','member':exec_id,'due':workstation.day(time.time()),'reason':'Fictional assignment'},c,csrf)[0],200)
        self.assertEqual(self.req('/api/email-campaign',{'title':'Email test','service':'ERP and CRM','template':'INTRO'},c,csrf)[0],200)
        e,ec,office=self.login('exec1')
        cid=office['email']['campaigns'][0]['id']
        payload={'campaign':cid,'lead':'0','mode':'TEMPLATE'}
        self.assertEqual(self.req('/api/email-draft',payload,e)[0],403)
        self.assertEqual(self.req('/api/email-draft',payload,e,ec)[0],200)
        _,_,raw=self.req('/api/office',cookie=e);d=json.loads(raw)['email']['drafts'][0]
        act={'draft':d['id'],'revision':d['revision'],'action':'SUBMIT','note':'Sample','attested':True}
        self.assertEqual(self.req('/api/email-transition',act,e,ec)[0],200)
        act['action']='APPROVE'
        self.assertEqual(self.req('/api/email-transition',act,e,ec)[0],403)
        self.assertEqual(self.req('/api/email-transition',act,c,csrf)[0],403)
        self.assertEqual(self.req('/api/evidence',{'lead':'0','signal':'PERMISSION','origin':'SYNTHETIC','source_ref':'Fictional reply','excerpt':'Synthetic permission','attested':True},c,csrf)[0],200)
        _,_,raw=self.req('/api/office',cookie=c);ev=json.loads(raw)['qualification']['items']['0']['evidence'][0]['id']
        self.assertEqual(self.req('/api/qualify',{'lead':'0','references':{'PERMISSION':ev},'note':'Fictional permission review'},c,csrf)[0],200)
        self.assertEqual(self.req('/api/email-transition',act,c,csrf)[0],200)
        self.assertEqual(self.req('/api/email-schedule',{'draft':d['id'],'revision':d['revision'],'due':workstation.local_stamp(time.time()+3600),'note':'Internal review'},e,ec)[0],200)
        self.assertEqual(self.req('/api/email-reply',{'draft':d['id'],'classification':'QUESTION','stop':'YES','happened':workstation.local_stamp(time.time()),'note':'Fictional opt-out','attested':True},e,ec)[0],200)
        _,_,raw=self.req('/api/office',cookie=e);self.assertEqual(json.loads(raw)['email']['drafts'],[])
        _,_,raw=self.req('/api/office',cookie=c);office=json.loads(raw)
        self.assertEqual(office['email']['drafts'][0]['state'],'CANCELLED')
        self.assertEqual(office['email']['drafts'][0]['replies'][0]['classification'],'OPT_OUT')
        self.assertEqual(office['workstation']['tasks'][0]['state'],'CANCELLED')
        self.assertFalse(office['email']['delivery_enabled'])
        h,hc,office=self.login('hr1')
        self.assertIsNone(office['email'])
        self.assertEqual(self.req('/api/email-draft',payload,h,hc)[0],403)
        self.assertEqual(self.req('/api/email-send',{'draft':d['id']},c,csrf)[0],404)

    def test_sales_closing_http(self):
        c,csrf,office=self.login('ceo')
        sales_id=next(m['id'] for m in office['team'] if m['username']=='sales1')
        for sig in ('FIT','NEED','ENGAGEMENT','PERMISSION'):
            self.assertEqual(self.req('/api/evidence',{'lead':'0','signal':sig,'origin':'SYNTHETIC','source_ref':'Fictional reference','excerpt':'Fictional '+sig,'attested':True},c,csrf)[0],200)
        _,_,raw=self.req('/api/office',cookie=c);evidence=json.loads(raw)['qualification']['items']['0']['evidence'];refs={e['signal']:e['id'] for e in evidence}
        self.assertEqual(self.req('/api/qualify',{'lead':'0','references':refs,'note':'Fictional review'},c,csrf)[0],200)
        self.assertEqual(self.req('/api/handover',{'lead':'0','sales_id':sales_id,'note':'Fictional handover'},c,csrf)[0],200)
        s,sc,office=self.login('sales1');self.assertEqual(len(office['sales']['incoming']),1);self.assertEqual(office['sales']['deals'],[])
        self.assertEqual(self.req('/api/handover-resolve',{'lead':'0','action':'ACCEPT','note':'Fictional discovery'},s,sc)[0],200)
        _,_,raw=self.req('/api/office',cookie=s);d=json.loads(raw)['sales']['deals'][0]['id']
        requirement={'deal':d,'kind':'CONFIRMED','detail':'Fictional need','source':'Sample source','attested':True}
        self.assertEqual(self.req('/api/sales-requirement',requirement,s)[0],403)
        self.assertEqual(self.req('/api/sales-requirement',requirement,s,sc)[0],200)
        p={'deal':d,'expected':'','title':'Sample project','scope':'Fictional scope','terms':'Fictional terms','amount':'10000.25','valid_until':workstation.day(time.time()+86400)}
        self.assertEqual(self.req('/api/sales-proposal',p,s,sc)[0],200)
        _,_,raw=self.req('/api/office',cookie=s);pid=json.loads(raw)['sales']['deals'][0]['current_proposal']['id']
        action={'deal':d,'proposal':pid,'action':'SUBMIT','note':'Checked','attested':True}
        self.assertEqual(self.req('/api/sales-proposal-transition',action,s,sc)[0],200)
        action['action']='APPROVE'
        self.assertEqual(self.req('/api/sales-proposal-transition',action,s,sc)[0],403)
        self.assertEqual(self.req('/api/sales-proposal-transition',action,c,csrf)[0],200)
        self.assertEqual(self.req('/api/sales-negotiation',{'deal':d,'proposal':pid,'note':'Fictional discussion','source':'Sample reference','attested':True},s,sc)[0],200)
        self.assertEqual(self.req('/api/sales-close-request',{'deal':d,'outcome':'WON','proposal':pid,'reason':'ACCEPTED_AGREEMENT','source':'Fictional signed agreement','note':'Fictional accepted','attested':True},s,sc)[0],200)
        _,_,raw=self.req('/api/office',cookie=c);rid=json.loads(raw)['sales']['deals'][0]['pending_close']['id']
        self.assertEqual(self.req('/api/sales-close-review',{'deal':d,'request':rid,'action':'APPROVE','note':'Evidence reviewed','attested':True},c,csrf)[0],200)
        _,_,raw=self.req('/api/office',cookie=c);result=json.loads(raw)['sales']
        self.assertEqual(result['deals'][0]['stage'],'WON');self.assertEqual(result['synthetic']['won_minor'],1000025);self.assertEqual(result['organisations']['won_minor'],0)
        h,hc,office=self.login('hr1');self.assertIsNone(office['sales'])
        self.assertEqual(self.req('/api/sales-requirement',requirement,h,hc)[0],403)

    def test_activity_visibility_past_100_and_safe_errors(self):
        c,csrf,office=self.login('ceo')
        exec_id=next(m['id'] for m in office['team'] if m['username']=='exec1')
        self.assertEqual(self.req('/api/assign',{'lead':'0','member':exec_id,'due':workstation.day(time.time()),'reason':'Old visible event'},c,csrf)[0],200)
        db=connect(self.path)
        try:
            with db:
                ceo_id=db.execute("SELECT id FROM member WHERE username='ceo'").fetchone()[0]
                for i in range(110):
                    db.execute("INSERT INTO activity(workspace,lead_id,actor,event,detail,created) VALUES('demo',NULL,?,'SYS_NOTE',?,?)",(ceo_id,f'Noise {i}',int(time.time())))
        finally: db.close()
        e,_,ex_office=self.login('exec1')
        self.assertTrue(any(a['lead_id']=='0' and a['event']=='ASSIGNED' for a in ex_office['activity']))
        self.assertIsInstance(ex_office['as_of'],int)
        # Domain ValueError messages should surface clearly without internal leaks.
        status,_,raw=self.req('/api/qualification-policy',{'weights':{'FIT':50,'NEED':0,'ENGAGEMENT':0,'AUTHORITY':0,'BUDGET':0,'TIMELINE':0},'threshold':75},c,csrf)
        self.assertEqual(status,400)
        self.assertIn('100',json.loads(raw)['error'])

    def test_security_headers_strict_json_and_sod(self):
        c,csrf,office=self.login('ceo')
        status,headers,_=self.req('/api/office',cookie=c)
        self.assertEqual(status,200)
        self.assertEqual(headers['Referrer-Policy'],'no-referrer')
        self.assertIn('camera=()',headers['Permissions-Policy'])
        # Strict JSON rejects NaN.
        r=Request('http://127.0.0.1:'+str(self.server.server_port)+'/api/workspace-policy',
                  data=b'{"require_two_person":true,"idle_timeout":NaN}',
                  headers={'Host':'127.0.0.1:8765','Cookie':c,'X-CSRF':csrf,'Origin':'http://127.0.0.1:8765','Content-Type':'application/json'})
        try:
            with urlopen(r,timeout=5) as x: bad_status=x.status
        except HTTPError as x: bad_status=x.code
        self.assertEqual(bad_status,400)
        # Enable two-person SoD and verify self-approval is blocked on ORG handover.
        self.assertEqual(self.req('/api/workspace-policy',{'require_two_person':True,'idle_timeout':7200},c,csrf)[0],200)
        sales_id=next(m['id'] for m in office['team'] if m['username']=='sales1')
        db=connect(self.path)
        try:
            with db: db.execute("INSERT INTO lead(workspace,id,name,source) VALUES('demo','org1','Example Org','Wikidata')")
        finally: db.close()
        for sig in ('FIT','NEED','ENGAGEMENT','PERMISSION'):
            self.assertEqual(self.req('/api/evidence',{'lead':'org1','signal':sig,'origin':'PROSPECT_COMMUNICATION','source_ref':'Fictional call','excerpt':'Fictional '+sig,'attested':True},c,csrf)[0],200)
        _,_,raw=self.req('/api/office',cookie=c)
        refs={e['signal']:e['id'] for e in json.loads(raw)['qualification']['items']['org1']['evidence']}
        self.assertEqual(self.req('/api/qualify',{'lead':'org1','references':refs,'note':'Reviewed'},c,csrf)[0],200)
        self.assertEqual(self.req('/api/handover',{'lead':'org1','sales_id':sales_id,'note':'Self handover'},c,csrf)[0],403)
        # Verify WAL mode is active on file-backed SQLite database.
        db=connect(self.path)
        try:
            self.assertEqual(db.execute('PRAGMA journal_mode').fetchone()[0].lower(),'wal')
            idxs={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='index'")}
            for name in ('activity_by_ws_id','campaign_queue_idx','handover_by_sales','email_event_by_draft'):
                self.assertIn(name,idxs)
        finally: db.close()
        # Modular section API supports bounded pagination and search.
        status,_,raw=self.req('/api/section/leads?limit=2&offset=0&q=lake',cookie=c)
        self.assertEqual(status,200)
        parsed=json.loads(raw)
        self.assertEqual(parsed['total'],1)
        self.assertEqual(len(parsed['leads']),1)
        self.assertEqual(self.req('/api/section/activity?limit=5&offset=0',cookie=c)[0],200)
        self.assertEqual(self.req('/api/section/leads?unknown=1',cookie=c)[0],400)

    def test_phase11_endpoints_backup_csv_accounts_and_ai(self):
        from pathlib import Path
        c,csrf,office=self.login('ceo')
        # Multi-region + offset + subclass campaign wiring.
        camp={'title':'Telangana offset test','sector':'HEALTHCARE','region':'Telangana','source':'DEMO','limit_count':2,'query_offset':20,'include_subclasses':True,'approve_public_source':False}
        self.assertEqual(self.req('/api/campaign',camp,c,csrf)[0],200)
        _,_,raw=self.req('/api/section/research',cookie=c)
        saved=json.loads(raw)['research']['campaigns'][0]
        self.assertEqual((saved['region'],saved['query_offset'],saved['include_subclasses']),('Telangana',20,1))
        # Manual lead with formula-like name + AI feedback.
        self.assertEqual(self.req('/api/manual-lead',{'name':'=CMD|Calc!A0','synthetic':True,'source_ref':'Fictional case','evidence':'Fictional test org'},c,csrf)[0],200)
        self.assertEqual(self.req('/api/ai-feedback',{'target_kind':'RESEARCH','target_id':'0','rating':'USEFUL','note':'Clear question'},c,csrf)[0],200)
        # Redacted CSV export neutralizes spreadsheet formula injection and restricts roles.
        status,headers,csv_raw=self.req('/api/export/pipeline.csv',cookie=c)
        self.assertEqual(status,200)
        self.assertIn('text/csv',headers['Content-Type'])
        csv_text=csv_raw.decode('utf-8')
        self.assertIn("'=CMD|Calc!A0",csv_text)
        self.assertNotIn('Fictional test org',csv_text)
        e,ec,_=self.login('exec1')
        self.assertEqual(self.req('/api/export/pipeline.csv',cookie=e)[0],403)
        self.assertEqual(self.req('/api/backup',{},e,ec)[0],403)
        # CEO-triggered verified local backup writes to configured backup_dir and hides absolute path.
        self.server.db_path=Path(self.path)
        self.server.backup_dir=Path(self.path).parent/'backups'
        status,_,braw=self.req('/api/backup',{},c,csrf)
        self.assertEqual(status,200)
        bres=json.loads(braw)
        self.assertTrue(bres['file'].endswith('.sqlite'))
        self.assertNotIn('\\',bres['file']); self.assertNotIn('/',bres['file'])
        self.assertTrue((self.server.backup_dir/bres['file']).is_file())
        # Password change & CEO reset/revoke HTTP flow.
        exec_id=next(m['id'] for m in office['team'] if m['username']=='exec1')
        self.assertEqual(self.req('/api/change-password',{'current_password':'test-password-123','new_password':'new-password-4567'},e,ec)[0],200)
        self.assertEqual(self.req('/api/reset-password',{'member':exec_id,'new_password':'reset-password-9999'},c,csrf)[0],200)
        self.assertEqual(self.req('/api/office',cookie=e)[0],401)
        e2,_,eo=self.login_with('exec1','reset-password-9999')
        self.assertEqual(eo['user']['must_change_password'],1)
        self.assertEqual(self.req('/api/session-revoke',{'member':exec_id},c,csrf)[0],200)
        self.assertEqual(self.req('/api/office',cookie=e2)[0],401)
        # Command Centre includes previous_period deltas and ai_quality counts.
        status,_,craw=self.req('/api/command-centre?source=SYNTHETIC&days=30',cookie=c)
        self.assertEqual(status,200)
        cdata=json.loads(craw)
        self.assertIn('previous_period',cdata)
        self.assertEqual(cdata['ai_quality'].get('USEFUL'),1)
        # Static asset ETag / 304 Not Modified check.
        st,hdrs,_=self.req('/style.css')
        self.assertEqual(st,200)
        etag=hdrs['ETag']
        self.assertTrue(etag)
        r=Request('http://127.0.0.1:'+str(self.server.server_port)+'/style.css',
                  headers={'Host':'127.0.0.1:8765','If-None-Match':etag})
        try:
            with urlopen(r,timeout=5) as x: st304=x.status
        except HTTPError as x: st304=x.code
        self.assertEqual(st304,304)
        # Phase 17: CSV import dry-run/commit, role guard, and SSRF loopback rejection.
        csv_body={'csv_text':'name,note,email\nPhase17 Clinic,Fictional row,drop@x.com\n','synthetic':True,'source_ref':'Fictional expo','dry_run':True}
        st,_,raw=self.req('/api/import-csv',csv_body,c,csrf)
        self.assertEqual((st,json.loads(raw)['will_add']),(200,1))
        csv_body['dry_run']=False
        st,_,raw=self.req('/api/import-csv',csv_body,c,csrf)
        self.assertEqual((st,json.loads(raw)['added']),(200,1))
        e3,ec3,_=self.login_with('exec1','reset-password-9999')
        self.assertEqual(self.req('/api/import-csv',csv_body,e3,ec3)[0],403)
        st,_,raw=self.req('/api/fetch-page-summary',{'url':'http://127.0.0.1:8765/'},c,csrf)
        self.assertEqual(st,400)
        self.assertIn('ports',json.loads(raw)['error'])
        st,_,raw=self.req('/api/fetch-page-summary',{'url':'http://127.0.0.1/'},c,csrf)
        self.assertEqual(st,400)
        self.assertIn('Non-public',json.loads(raw)['error'])
        st,_,raw=self.req('/api/audit-website',{'url':'http://127.0.0.1/'},c,csrf)
        self.assertEqual(st,400)
        self.assertIn('Non-public',json.loads(raw)['error'])
        # Phase 23.1: health version 23.1 (24/7), instant OSM live discovery, BYOK Google Places, favicon suite.
        st,hdrs,raw=self.req('/favicon.ico')
        self.assertEqual(st,200)
        self.assertIn('svg',hdrs['Content-Type'])
        self.assertIn(b'lpm-a',raw)
        for p,ctype in (('/favicon.svg?v=2','svg'),('/favicon-32.png?v=2','png'),('/apple-touch-icon.png?v=2','png')):
            st,hdrs,raw=self.req(p)
            self.assertEqual(st,200,p)
            self.assertIn(ctype,hdrs['Content-Type'],p)
            self.assertTrue(len(raw)>500,p)
        st,_,raw=self.req('/api/health')
        hd=json.loads(raw)
        self.assertEqual((st,hd['version'],hd['schedule']),(200,'24.0','24/7'))
        self.assertEqual(self.req('/api/osm-search',{'query':'furniture shops in Vijayawada'},e3,ec3)[0],403)
        self.assertIn('Vijayawada',office['research']['cities']['Andhra Pradesh'])
        st,_,raw=self.req('/api/campaign',{'title':'Bad City','sector':'HEALTHCARE','source':'OVERPASS','region':'Andhra Pradesh','city':'Hyderabad','limit_count':5,'approve_public_source':True},c,csrf)
        self.assertEqual(st,400)
        st,_,raw=self.req('/api/smart-discover',{'query':'Find 7 pharmacies in vizag','confirm':False},c,csrf)
        self.assertEqual(st,200)
        sp=json.loads(raw)['parsed']
        self.assertEqual((sp['sector'],sp['region'],sp['city'],sp['source'],sp['limit_count']),('PHARMACY','Andhra Pradesh','Visakhapatnam','OVERPASS',7))
        st,_,raw=self.req('/api/smart-discover',{'query':'Find 5 hotels in Kochi','confirm':True,'approve_public_source':True},c,csrf)
        self.assertEqual(st,200)
        del_cid=json.loads(raw)['campaign_id']
        self.assertEqual(self.req('/api/campaign-delete',{'campaign':del_cid},e3,ec3)[0],403)
        self.assertEqual(self.req('/api/campaign-delete',{'campaign':del_cid},c,csrf)[0],200)
        st,_,raw=self.req('/api/campaign',{'title':'OSM Vizag','sector':'HEALTHCARE','source':'OVERPASS','region':'Andhra Pradesh','city':'Visakhapatnam','limit_count':5,'approve_public_source':True},c,csrf)
        self.assertEqual(st,200)
        # Phase 19: campaign retry rejects non-ERROR campaign (400) and non-managers (403).
        cid=next(x['id'] for x in json.loads(self.req('/api/section/research',cookie=c)[2])['research']['campaigns'] if x['title']=='OSM Vizag')
        self.assertEqual(self.req('/api/campaign-retry',{'campaign':cid},c,csrf)[0],400)
        self.assertEqual(self.req('/api/campaign-retry',{'campaign':cid},e3,ec3)[0],403)
        # Mark errored and confirm manager retry succeeds.
        import contextlib, sqlite3
        with contextlib.closing(sqlite3.connect(self.path)) as con:
            con.execute("UPDATE campaign SET state='ERROR',attempts=3,message='HTTP 502' WHERE id=?",(cid,))
            con.commit()
        self.assertEqual(self.req('/api/campaign-retry',{'campaign':cid},c,csrf)[0],200)

    def test_phase20_duplicates_http(self):
        self.assertEqual(self.req('/api/duplicates')[0],401)
        for role in ('hr1','exec1','sales1'):
            ck,_,_=self.login(role)
            self.assertEqual(self.req('/api/duplicates',cookie=ck)[0],403)
        c,_,_=self.login('ceo')
        import contextlib, sqlite3
        with contextlib.closing(sqlite3.connect(self.path)) as con:
            con.execute("INSERT INTO lead(workspace,id,name,source,permission) VALUES('demo','dup-a','Coastal Bank Ltd','Wikidata','BLOCKED')")
            con.execute("INSERT INTO lead(workspace,id,name,source) VALUES('demo','dup-b','Coastal Bank Limited','OpenStreetMap')")
            con.commit()
        st,hdrs,raw=self.req('/api/duplicates',cookie=c)
        self.assertEqual(st,200)
        self.assertEqual(hdrs['Cache-Control'],'no-store')
        data=json.loads(raw)
        self.assertEqual(data['count'],1)
        p=data['pairs'][0]
        self.assertEqual({p['a_id'],p['b_id']},{'dup-a','dup-b'})
        self.assertTrue(p['dnc_conflict'])
        self.assertTrue(p['cross_source'])
        self.assertGreaterEqual(p['ratio'],0.86)

    def login_with(self,user,password):
        status,headers,_=self.req('/api/login',{'username':user,'password':password})
        self.assertEqual(status,200)
        cookie=headers['Set-Cookie'].split(';')[0]
        status,_,data=self.req('/api/office',cookie=cookie)
        self.assertEqual(status,200)
        return cookie,json.loads(data)['user']['csrf'],json.loads(data)
