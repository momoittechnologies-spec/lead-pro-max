import json, unittest
from datetime import datetime, timezone
from unittest.mock import patch
from office import connect, seed
import research, worker

class Research(unittest.TestCase):
    def setUp(self):
        self.db=connect(':memory:'); self.addCleanup(self.db.close)
        seed(self.db); research.ensure_profile(self.db,'demo')
        self.manager={'workspace':'demo','role':'CEO','id':'ceo'}
        self.hr={'workspace':'demo','role':'HR','id':'hr'}
        # Policy tests need valid actors for activity FK without hashing unrelated logins.
        with self.db:
            for u in (self.manager,self.hr):
                self.db.execute('INSERT INTO member(workspace,id,username,name,role,salt,password_hash) VALUES(?,?,?,?,?,?,?)',
                    ('demo',u['id'],u['id'],u['id'],u['role'],'unused','unused'))
            self.db.execute("INSERT INTO workspace VALUES('other','Other')")
        research.ensure_profile(self.db,'other')
    def campaign(self,source='DEMO'):
        return research.create_campaign(self.db,self.manager,'Test','HEALTHCARE',source,2)
    def discover(self,now=1):
        cid=self.campaign()
        c=research.claim_campaign(self.db,'demo','DEMO',now)
        self.assertEqual(c['id'],cid)
        self.assertTrue(research.finish_campaign(self.db,'demo',c['token'],research.discover(c),now+1))
        return cid
    def test_profile_permissions_and_snapshot(self):
        with self.assertRaises(PermissionError): research.save_profile(self.db,self.hr,'x','a','b')
        self.campaign()
        research.save_profile(self.db,self.manager,'MOMO','New service','New market')
        c=research.claim_campaign(self.db,'demo','DEMO',1)
        self.assertIn('Custom software',json.loads(c['profile'])['services'])
        self.assertNotIn('New service',json.loads(c['profile'])['services'])
        self.assertIsNone(research.campaign_view(self.db,self.hr))
        with self.assertRaises(PermissionError): research.create_campaign(self.db,self.hr,'x','HEALTHCARE','DEMO',1)
    def test_mode_scope_and_pending_limit(self):
        self.campaign('WIKIDATA')
        self.assertIsNone(research.claim_campaign(self.db,'other','WIKIDATA',1))
        self.assertIsNone(research.claim_campaign(self.db,'demo','DEMO',1))
        with self.assertRaises(ValueError): self.campaign('WIKIDATA')
        self.assertIsNotNone(research.claim_campaign(self.db,'demo','WIKIDATA',1))
    def test_interrupted_campaign_and_stale_completion(self):
        self.campaign(); old=research.claim_campaign(self.db,'demo','DEMO',1)
        self.assertIsNone(research.claim_campaign(self.db,'demo','DEMO',300))
        new=research.claim_campaign(self.db,'demo','DEMO',301)
        records=research.discover(new)
        self.assertFalse(research.finish_campaign(self.db,'demo',old['token'],records,302))
        self.assertTrue(research.finish_campaign(self.db,'demo',new['token'],records,302))
        self.assertFalse(research.finish_campaign(self.db,'demo',new['token'],records,303))
        self.assertEqual(self.db.execute('SELECT count(*) FROM research_input').fetchone()[0],2)
    def test_discovery_duplicate_preserves_block(self):
        self.discover()
        self.db.execute("UPDATE lead SET permission='BLOCKED' WHERE id='demo:clinic-a'")
        self.db.commit()
        self.discover(3)
        self.assertEqual(self.db.execute("SELECT permission FROM lead WHERE id='demo:clinic-a'").fetchone()[0],'BLOCKED')
        self.assertEqual(self.db.execute('SELECT count(*) FROM research_input').fetchone()[0],2)
    def test_simulated_e2e(self):
        self.campaign()
        self.assertIn('2 matches',worker.step(self.db,'demo','demo',lambda:1))
        self.assertIn('HUMAN_REVIEW_REQUIRED',worker.step(self.db,'demo','demo',lambda:2))
        self.assertIn('HUMAN_REVIEW_REQUIRED',worker.step(self.db,'demo','demo',lambda:3))
        self.assertEqual(worker.step(self.db,'demo','demo',lambda:4),'idle')
        rows=self.db.execute("SELECT l.permission,l.stage,j.result FROM lead l JOIN job j ON l.workspace=j.workspace AND l.id=j.lead WHERE l.id LIKE 'demo:%'").fetchall()
        self.assertEqual(len(rows),2)
        for l in rows:
            r=json.loads(l['result'])
            self.assertEqual((l['permission'],l['stage'],r['sales_readiness'],r['model']),('UNKNOWN','RESEARCH','UNKNOWN','SIMULATED'))
        self.assertEqual(research.campaign_view(self.db,self.manager)['campaigns'][0]['analysed'],2)
    def test_qwen_adapter_mock_and_invalid_output(self):
        self.discover()
        j=research.claim_research(self.db,'demo','DEMO',3)
        payload={'service':'ERP and CRM','evidence_quote':j['evidence'],'research_question':'What existing software is documented?'}
        with patch('research.request_json',return_value={'done':True,'done_reason':'stop','response':json.dumps(payload)}) as call:
            r=research.analyse(j,'local-ai')
            body=json.loads(call.call_args.kwargs['data'])
            self.assertEqual((body['model'],body['stream'],body['think']),('qwen3:4b',False,False))
            self.assertEqual(r['sales_readiness'],'UNKNOWN')
        payload['evidence_quote']='fabricated quote'
        with self.assertRaises(ValueError): research.validate_model(payload,j,json.loads(j['profile']),'local-ai')
        payload['evidence_quote']=j['evidence']; payload['service']='Invented service'
        with self.assertRaises(ValueError): research.validate_model(payload,j,json.loads(j['profile']),'local-ai')
    def test_failure_requires_manual_retry(self):
        self.discover()
        with patch('research.analyse',side_effect=ValueError('bad output')):
            self.assertEqual(worker.step(self.db,'demo','demo',lambda:3),'research: ERROR')
        failed=self.db.execute("SELECT lead FROM job WHERE result LIKE '%ERROR%'").fetchone()[0]
        with self.assertRaises(PermissionError): research.retry_research(self.db,self.hr,failed)
        research.retry_research(self.db,self.manager,failed)
        self.assertEqual(self.db.execute('SELECT state FROM job WHERE lead=?',(failed,)).fetchone()[0],'QUEUED')
    def test_block_during_inference_and_stale_token(self):
        self.discover(); j=research.claim_research(self.db,'demo','DEMO',3)
        r=research.analyse(j,'demo')
        new=research.claim_research(self.db,'demo','DEMO',303)
        self.assertEqual(j['lead'],new['lead'])
        self.assertFalse(research.finish_research(self.db,j,r,304))
        with self.db: self.db.execute("UPDATE lead SET permission='BLOCKED' WHERE id=?",(j['lead'],))
        self.assertTrue(research.finish_research(self.db,new,r,304))
        saved=json.loads(self.db.execute('SELECT result FROM job WHERE lead=?',(j['lead'],)).fetchone()[0])
        self.assertEqual(saved['status'],'BLOCKED')
    def test_reports_scoped(self):
        self.discover()
        self.assertEqual(research.reports(self.db,self.hr,[]),{})
        self.assertEqual(list(research.reports(self.db,self.manager,[{'id':'demo:clinic-a'}])),['demo:clinic-a'])
        self.assertEqual(research.reports(self.db,{'workspace':'other'},[{'id':'demo:clinic-a'}]),{})
    def test_wikidata_parser_and_query(self):
        rows=[{'org':{'value':'http://www.wikidata.org/entity/Q123'},'orgLabel':{'value':'Example Hospital'}},
              {'org':{'value':'https://evil.invalid/entity/Q99'},'orgLabel':{'value':'Fake'}},
              {'org':{'value':'http://www.wikidata.org/entity/Q123'},'orgLabel':{'value':'Example Hospital'}}]
        result=research.parse_discovery({'results':{'bindings':rows}},'HEALTHCARE',10)
        self.assertEqual(len(result),1); self.assertEqual(result[0]['url'],'https://www.wikidata.org/wiki/Q123')
        self.assertIn('wd:Q16917',research.make_query('HEALTHCARE',20))
        with self.assertRaises(ValueError): research.make_query('HEALTHCARE',21)
        with self.assertRaises(ValueError): research.request_json('https://evil.invalid/')
    def test_office_hours(self):
        # v21.0.0: 24/7 continuous operation (no 9–5 IST restriction).
        self.assertTrue(worker.office_open(datetime(2026,12,20,3,29,tzinfo=timezone.utc)))
        self.assertTrue(worker.office_open(datetime(2026,12,20,3,30,tzinfo=timezone.utc)))
        self.assertTrue(worker.office_open(datetime(2026,12,20,11,30,tzinfo=timezone.utc)))
    def test_interruption_retry_limit(self):
        self.campaign()
        for now in (1,301,601): self.assertIsNotNone(research.claim_campaign(self.db,'demo','DEMO',now))
        self.assertIsNone(research.claim_campaign(self.db,'demo','DEMO',901))
        self.assertEqual(self.db.execute('SELECT state FROM campaign').fetchone()[0],'ERROR')
        self.discover(902)
        for now in (905,1205,1505): self.assertIsNotNone(research.claim_research(self.db,'demo','DEMO',now))
        # First job exhausted; the second can run.
        research.claim_research(self.db,'demo','DEMO',1805)
        self.assertEqual(self.db.execute("SELECT state FROM job WHERE lead='demo:clinic-a'").fetchone()[0],'DONE')

    def test_fair_scheduler_prevents_starvation(self):
        import emaildesk
        with self.db:
            self.db.execute("INSERT INTO member(workspace,id,username,name,role,salt,password_hash) VALUES('demo','ex1','ex1','Exec','EXECUTIVE','unused','unused')")
            self.db.execute("INSERT INTO assignment VALUES('demo','0','ex1','2099-01-01','test')")
        ec=emaildesk.campaign_create(self.db,self.manager,'Fair','ERP and CRM','INTRO')
        for lid in ('0',):
            emaildesk.create_draft(self.db,self.manager,ec,lid,'QWEN',1)
        self.discover(2)
        seen=[]
        with patch('emaildesk.generate',return_value=('Subject','Hello Lakeview Clinic. We are MOMO IT TECHNOLOGIES. ERP and CRM.')), \
             patch('research.analyse',return_value={'status':'HUMAN_REVIEW_REQUIRED','mode':'local-ai','model':research.MODEL,'evidence_quote':'x','service_hypothesis':'NONE','research_question':'q','requirement_evidence':'NO_CONFIRMED_REQUIREMENT','sales_readiness':'UNKNOWN'}):
            worker._last_kind.clear()
            seen.append(worker.step(self.db,'demo','local-ai',now=lambda:5,fair=True))
            seen.append(worker.step(self.db,'demo','local-ai',now=lambda:6,fair=True))
        self.assertTrue(any(x.startswith('email draft:') for x in seen))
        self.assertTrue(any(x.startswith('research:') for x in seen))

    def test_phase10d_fixtures_query_think_leak_and_feedback(self):
        # 20 fictional fixtures per pilot sector support limit_count=20.
        self.assertEqual(len(research.FIXTURES['HEALTHCARE']),20)
        q=research.make_query('HEALTHCARE',15,region='Telangana',offset=20,include_subclasses=True)
        self.assertIn('wd:Q6770832',q)
        self.assertIn('wdt:P31/wdt:P279*',q)
        self.assertIn('OFFSET 20',q)
        self.assertIn('schema:description',q)
        with self.assertRaises(ValueError):
            research.make_query('HEALTHCARE',5,region='Invalid')
        # Parser preserves description and district/area label.
        parsed=research.parse_discovery({'results':{'bindings':[
            {'org':{'value':'http://www.wikidata.org/entity/Q555'},'orgLabel':{'value':'Metro Hospital'},
             'desc':{'value':'Private tertiary hospital'},'locLabel':{'value':'Vijayawada'}}
        ]}},'HEALTHCARE',5,'Andhra Pradesh')
        self.assertIn('Private tertiary hospital',parsed[0]['evidence'])
        self.assertIn('Vijayawada',parsed[0]['evidence'])
        # Non-loopback Ollama config rejected.
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'worker.json'
            p.write_text(json.dumps({'url':'https://evil.example/api/generate'}),encoding='utf-8')
            with self.assertRaises(ValueError):
                research.ollama_config(p)
        # THINK_LEAK rejected safely.
        self.discover(2)
        j=research.claim_research(self.db,'demo','DEMO',3)
        with patch('research.request_json',return_value={'done':True,'done_reason':'stop','response':'<think>x</think>{}'}):
            with self.assertRaises(ValueError) as ctx:
                research.analyse(j,'local-ai')
        self.assertEqual(worker.error_code(ctx.exception),'THINK_LEAK')
        # Manual lead + AI feedback ledger + immutability.
        lid,warns=research.manual_lead(self.db,self.manager,'New Clinic',True,'Fictional dossier','Fictional manual note')
        self.assertTrue(lid.startswith('demo:manual-'))
        self.assertEqual(warns,[])
        fid=research.ai_feedback(self.db,self.manager,'RESEARCH',lid,'USEFUL','Accurate question')
        import sqlite3
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute('DELETE FROM ai_feedback WHERE id=?',(fid,))

    def test_phase17_overpass_migration_csv_and_ssrf_guard(self):
        import io, sqlite3
        from unittest.mock import MagicMock
        # 1. Overpass query/parser extracts org metadata and DROPS phone/email tags.
        ql=research.make_overpass_query('HEALTHCARE',5,'Telangana')
        self.assertIn('ISO3166-2"="IN-TS"',ql)
        self.assertIn('"amenity"="hospital"',ql)
        with self.assertRaises(ValueError): research.make_overpass_query('HEALTHCARE',5,'Mars')
        parsed=research.parse_overpass({'elements':[
            {'type':'way','id':12345,'tags':{
                'name':'Riverfront Hospital','addr:city':'Vijayawada','website':'https://example.org',
                'phone':'+91 9876543210','email':'private@example.org','contact:email':'secret@example.org'
            }},
        ]},'HEALTHCARE',5,'Andhra Pradesh')
        self.assertEqual(parsed[0]['id'],'osm:way/12345')
        self.assertIn('Vijayawada',parsed[0]['evidence'])
        self.assertNotIn('9876543210',parsed[0]['evidence'])
        self.assertNotIn('private@example.org',parsed[0]['evidence'])
        self.assertNotIn('secret@example.org',parsed[0]['evidence'])
        # Overpass campaign requires live mode tuple & preserves existing DB on migration.
        cid=research.create_campaign(self.db,self.manager,'OSM AP','HEALTHCARE','OVERPASS',5,'Andhra Pradesh')
        self.assertIsNone(research.claim_campaign(self.db,'demo','DEMO',1))
        claimed=research.claim_campaign(self.db,'demo',('WIKIDATA','OVERPASS'),1)
        self.assertEqual(claimed['id'],cid)
        self.assertTrue(research.finish_campaign(self.db,'demo',claimed['token'],parsed,2))
        self.assertEqual(self.db.execute("SELECT source FROM lead WHERE id='osm:way/12345'").fetchone()[0],'OpenStreetMap')
        # 2. Legacy Phase 9/16 schema migration preserves existing rows + foreign keys.
        import office
        legacy=sqlite3.connect(':memory:'); legacy.row_factory=sqlite3.Row
        self.addCleanup(legacy.close)
        legacy.execute('PRAGMA foreign_keys=ON')
        schema_old=(office.ROOT/'schema.sql').read_text(encoding='utf-8').replace("'DEMO','WIKIDATA','OVERPASS'","'DEMO','WIKIDATA'")
        legacy.executescript(schema_old)
        office.seed(legacy)
        legacy.execute("INSERT INTO campaign(workspace,id,title,sector,region,source,limit_count,profile,created) VALUES('demo','c1','Old','HEALTHCARE','Andhra Pradesh','WIKIDATA',5,'{}',1)")
        legacy.execute("INSERT INTO bridge_import VALUES('demo','r1','c1','HEALTHCARE',5,1)")
        legacy.commit()
        office.ensure_columns(legacy)
        office.migrate_overpass_source(legacy)
        self.assertEqual(legacy.execute('SELECT count(*) FROM campaign').fetchone()[0],1)
        self.assertEqual(legacy.execute('SELECT count(*) FROM bridge_import').fetchone()[0],1)
        self.assertIsNone(legacy.execute('PRAGMA foreign_key_check').fetchone())
        legacy.execute("INSERT INTO campaign(workspace,id,title,sector,region,source,limit_count,profile,created) VALUES('demo','c2','OSM','HEALTHCARE','Andhra Pradesh','OVERPASS',5,'{}',2)")
        # 3. Provenance-tagged CSV importer with fuzzy dedupe & sticky DNC check.
        with self.db:
            self.db.execute("UPDATE lead SET permission='BLOCKED' WHERE id='0'") # Lakeview Clinic
        csv_data='name,note,email\nLakeview Clinics,Similar to blocked,ignore@x.com\nRiverfront Hospital,Already imported,ignore@y.com\nGolden Star Clinic,New synthetic,ignore@z.com\n'
        prev=research.import_csv(self.db,self.manager,csv_data,True,'Fictional conference',dry_run=True)
        self.assertEqual((prev['will_add'],len(prev['duplicates']),len(prev['dnc_warnings'])),(1,1,1))
        done=research.import_csv(self.db,self.manager,csv_data,True,'Fictional conference',dry_run=False)
        self.assertEqual(done['added'],1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM lead WHERE name='Golden Star Clinic'").fetchone()[0],1)
        # 4. SSRF guard blocks loopback/private IPs; extractor respects robots.txt and redacts contacts.
        for bad in ('http://127.0.0.1:8765/','http://169.254.169.254/latest/meta-data/','ftp://example.org/','http://10.0.0.1/'):
            with self.assertRaises(ValueError):
                research.fetch_public_text(bad,check_robots=False)
        class FakeResp:
            def __init__(self,data,ctype): self._d=data; self.headers={'Content-Type':ctype}
            def read(self,n=-1): return self._d[:n] if n>=0 else self._d
            def __enter__(self): return self
            def __exit__(self,*a): return False
        class FakeOpener:
            def __init__(self,robots,html): self.robots=robots; self.html=html
            def open(self,req,timeout=10):
                if req.full_url.endswith('/robots.txt'):
                    return FakeResp(self.robots.encode(),'text/plain')
                return FakeResp(self.html.encode(),'text/html; charset=utf-8')
        with patch('research.socket.getaddrinfo',return_value=[(2,1,6,'',('93.184.216.34',443))]):
            with self.assertRaises(ValueError):
                research.fetch_public_text('https://example.org/private',opener=FakeOpener('User-agent: *\nDisallow: /private','<html><body>hi</body></html>'))
            res=research.fetch_public_text('https://example.org/about',opener=FakeOpener('User-agent: *\nAllow: /','<html><body><script>evil()</script><p>We serve hospitals. Call +91 9876543210 or email team@example.org.</p></body></html>'))
            self.assertIn('We serve hospitals.',res['excerpt'])
            self.assertNotIn('evil()',res['excerpt'])
            self.assertNotIn('9876543210',res['excerpt'])
            self.assertNotIn('team@example.org',res['excerpt'])

    def test_phase18_overpass_city_bboxes_and_migration(self):
        # Curated city bounding-box query replaces slow full-state admin_level=4 scan.
        ql=research.make_overpass_query('HEALTHCARE',5,'Andhra Pradesh','Vijayawada')
        self.assertIn('(16.45,80.56,16.58,80.72)',ql)
        self.assertNotIn('ISO3166-2',ql)
        with self.assertRaises(ValueError):
            research.make_overpass_query('HEALTHCARE',5,'Andhra Pradesh','Hyderabad')
        with self.assertRaises(ValueError):
            research.make_overpass_query('HEALTHCARE',5,'Andhra Pradesh','FakeCity')
        # Parser falls back to queried city when addr:city tag is absent.
        parsed=research.parse_overpass({'elements':[
            {'type':'node','id':999,'tags':{'name':'Krishna Care Hospital'}}
        ]},'HEALTHCARE',5,'Andhra Pradesh',city='Vijayawada')
        self.assertIn('Area: Vijayawada.',parsed[0]['evidence'])
        # Campaign stores city for OVERPASS and clears city for DEMO.
        cid=research.create_campaign(self.db,self.manager,'OSM VJA','HEALTHCARE','OVERPASS',5,'Andhra Pradesh',city='Vijayawada')
        cv=research.campaign_view(self.db,self.manager)
        self.assertEqual(cv['campaigns'][0]['city'],'Vijayawada')
        self.assertIn('Vijayawada',cv['cities']['Andhra Pradesh'])
        with self.assertRaises(ValueError):
            research.create_campaign(self.db,self.manager,'Bad City','HEALTHCARE','OVERPASS',5,'Telangana',city='Vijayawada')
        self.assertIsNotNone(research.claim_campaign(self.db,'demo',('WIKIDATA','OVERPASS'),1))
        # Ensure legacy Phase 17 campaign table (without city column) migrates idempotently.
        import office, sqlite3
        old=sqlite3.connect(':memory:'); old.row_factory=sqlite3.Row
        self.addCleanup(old.close)
        old.execute('PRAGMA foreign_keys=ON')
        schema_17=(office.ROOT/'schema.sql').read_text(encoding='utf-8').replace(" city TEXT NOT NULL DEFAULT '',\n",'')
        old.executescript(schema_17)
        office.seed(old)
        old.execute("INSERT INTO campaign(workspace,id,title,sector,region,source,limit_count,profile,created) VALUES('demo','c17','Old17','HEALTHCARE','Andhra Pradesh','OVERPASS',5,'{}',1)")
        old.commit()
        office.ensure_columns(old)
        self.assertEqual(old.execute("SELECT city FROM campaign WHERE id='c17'").fetchone()[0],'')

    def test_phase19_campaign_retry_and_gateway_error(self):
        from urllib.error import HTTPError
        import io
        err502=HTTPError('https://overpass-api.de/api/interpreter',502,'Bad Gateway',{},io.BytesIO(b''))
        self.assertEqual(worker.error_code(err502),'UPSTREAM_GATEWAY')
        self.assertIn('city/hub bounding box',worker.error_message(err502))
        cid=research.create_campaign(self.db,self.manager,'Retry OSM','HEALTHCARE','OVERPASS',3,'Andhra Pradesh',city='Vijayawada')
        claimed=research.claim_campaign(self.db,'demo',('WIKIDATA','OVERPASS'),1)
        self.assertTrue(research.finish_campaign(self.db,'demo',claimed['token'],[],2,worker.error_message(err502)))
        with self.assertRaises(PermissionError):
            research.retry_campaign(self.db,self.hr,cid)
        research.retry_campaign(self.db,self.manager,cid)
        row=self.db.execute('SELECT state,attempts,message FROM campaign WHERE id=?',(cid,)).fetchone()
        self.assertEqual((row['state'],row['attempts'],row['message']),('QUEUED',0,''))
        # Cannot retry a non-ERROR campaign.
        with self.assertRaises(ValueError):
            research.retry_campaign(self.db,self.manager,cid)

    def test_phase20_sectors_regions_and_duplicate_candidates(self):
        # 5 curated sectors, 20 fictional fixtures each, verified Wikidata QIDs & OSM tags.
        self.assertEqual(set(research.SECTORS),{'HEALTHCARE','EDUCATION','HOSPITALITY','PHARMACY','BANKING'})
        self.assertEqual(research.SECTORS['PHARMACY'],('Pharmacies','Q13107184'))
        self.assertEqual(research.SECTORS['BANKING'],('Banks','Q22687'))
        for sec in ('PHARMACY','BANKING'):
            self.assertEqual(len(research.FIXTURES[sec]),20)
        self.assertIn('wd:Q13107184',research.make_query('PHARMACY',5,region='Kerala'))
        self.assertIn('wd:Q1186',research.make_query('PHARMACY',5,region='Kerala'))
        self.assertIn('wd:Q22687',research.make_query('BANKING',5,region='Gujarat'))
        self.assertIn('wd:Q1061',research.make_query('BANKING',5,region='Gujarat'))
        # 7 states, 22 curated city bounding boxes.
        self.assertEqual(len(research.REGIONS),7)
        self.assertEqual(sum(len(v) for v in research.OSM_CITIES.values()),22)
        ql_kl=research.make_overpass_query('PHARMACY',5,'Kerala','Kochi')
        self.assertIn('"amenity"="pharmacy"',ql_kl)
        self.assertIn('(9.85,76.2,10.05,76.38)',ql_kl)
        ql_gj=research.make_overpass_query('BANKING',5,'Gujarat','Ahmedabad')
        self.assertIn('"amenity"="bank"',ql_gj)
        self.assertIn('(22.92,72.47,23.14,72.69)',ql_gj)
        # Read-only duplicate_candidates: manager guard, DNC conflict priority, cross-source detection.
        exec_user={'workspace':'demo','role':'EXECUTIVE','id':'ex1'}
        with self.assertRaises(PermissionError):
            research.duplicate_candidates(self.db,self.hr)
        with self.assertRaises(PermissionError):
            research.duplicate_candidates(self.db,exec_user)
        with self.db:
            # High-similarity non-DNC same-source pair
            self.db.execute("INSERT INTO lead(workspace,id,name,source) VALUES('demo','d1','Apex Pharma Care','Wikidata')")
            self.db.execute("INSERT INTO lead(workspace,id,name,source) VALUES('demo','d2','Apex Pharma Care','Wikidata')")
            # Lower-similarity DNC conflict cross-source pair (must still sort FIRST)
            self.db.execute("INSERT INTO lead(workspace,id,name,source,permission) VALUES('demo','d3','Sunrise Medical Center','Wikidata','BLOCKED')")
            self.db.execute("INSERT INTO lead(workspace,id,name,source) VALUES('demo','d4','Sunrise Medical Centre','OpenStreetMap')")
            # Other workspace noise must not leak
            self.db.execute("INSERT INTO lead(workspace,id,name,source) VALUES('other','o1','Sunrise Medical Center','Wikidata')")
        before_count=self.db.execute("SELECT count(*) FROM lead WHERE workspace='demo'").fetchone()[0]
        pairs=research.duplicate_candidates(self.db,self.manager)
        after_count=self.db.execute("SELECT count(*) FROM lead WHERE workspace='demo'").fetchone()[0]
        self.assertEqual(before_count,after_count)
        self.assertEqual(len(pairs),2)
        self.assertTrue(pairs[0]['dnc_conflict'])
        self.assertTrue(pairs[0]['cross_source'])
        self.assertEqual({pairs[0]['a_id'],pairs[0]['b_id']},{'d3','d4'})
        self.assertFalse(pairs[1]['dnc_conflict'])
        self.assertFalse(pairs[1]['cross_source'])
        self.assertEqual(pairs[1]['ratio'],1.0)
        self.assertEqual({pairs[1]['a_id'],pairs[1]['b_id']},{'d1','d2'})

    def test_phase21_legal_suffix_dnc_smart_discover_and_campaign_delete(self):
        import identity, qualification, emaildesk
        # 1. Legal-suffix stripping closes the DNC bypass.
        self.assertEqual(identity.normalize_org_name('Orchid Retail'),'orchidretail')
        self.assertEqual(identity.normalize_org_name('Orchid Retails Pvt Ltd'),'orchidretails')
        with self.db:
            self.db.execute("UPDATE lead SET permission='BLOCKED' WHERE id='1'") # Orchid Retail
            self.db.execute("INSERT INTO lead(workspace,id,name,source) VALUES('demo','csv:orchid','Orchid Retails Pvt Ltd','CSV import')")
        qv=qualification.view(self.db,self.manager,identity.board(self.db,self.manager))
        self.assertTrue(qv['items']['csv:orchid']['dnc_name_match'])
        prev=research.import_csv(self.db,self.manager,'name,note\nOrchid Retails Private Limited,Test\n',True,'Fictional',dry_run=True)
        self.assertEqual(len(prev['dnc_warnings']),1)
        # 2. Natural-language smart discovery parser (aliases, count clamping, sources).
        p1=research.parse_natural_query('Find 12 hospitals in vizag')
        self.assertEqual((p1['sector'],p1['region'],p1['city'],p1['source'],p1['limit_count']),('HEALTHCARE','Andhra Pradesh','Visakhapatnam','OVERPASS',12))
        p2=research.parse_natural_query('Get 50 banks in Bangalore')
        self.assertEqual((p2['sector'],p2['city'],p2['limit_count']),('BANKING','Bengaluru',20))
        p3=research.parse_natural_query('5 sample hotels')
        self.assertEqual((p3['sector'],p3['source'],p3['limit_count']),('HOSPITALITY','DEMO',5))
        with self.assertRaises(ValueError):
            research.parse_natural_query('find me something cool')
        # 3. Campaign delete removes empty QUEUED/ERROR campaigns and rejects campaigns with leads.
        cid=research.create_campaign(self.db,self.manager,'Temp Empty','HEALTHCARE','DEMO',2)
        with self.assertRaises(PermissionError):
            research.delete_campaign(self.db,self.hr,cid)
        research.delete_campaign(self.db,self.manager,cid)
        self.assertIsNone(self.db.execute('SELECT 1 FROM campaign WHERE id=?',(cid,)).fetchone())
        # 4. Pinpointed email draft validation errors.
        with self.assertRaises(ValueError) as ctx:
            emaildesk.validate_text('Hello','Visit https://example.org for details')
        self.assertIn('https://example.org',str(ctx.exception))

    def test_phase22_osm_tags_universal_csv_and_website_audit(self):
        import io
        from unittest.mock import patch
        # 1. Richer OSM org tags kept; phone/email strictly dropped.
        payload={'elements':[{
            'type':'node','id':12345,
            'tags':{
                'name':'City Care Hospital','addr:city':'Vijayawada','addr:street':'MG Road',
                'operator':'City Care Trust','healthcare:speciality':'cardiology','beds':'120',
                'opening_hours':'24/7','website':'https://citycare.example.org',
                'phone':'+91 9876543210','email':'admin@citycare.example.org',
            }
        }]}
        items=research.parse_overpass(payload,'HEALTHCARE',5,'Andhra Pradesh','Vijayawada')
        self.assertEqual(len(items),1)
        ev=items[0]['evidence']
        for expected in ('MG Road','City Care Trust','cardiology','Beds: 120','24/7','https://citycare.example.org'):
            self.assertIn(expected,ev)
        self.assertNotIn('9876543210',ev)
        self.assertNotIn('admin@citycare',ev)

        # 2. Universal CSV column mapper accepts title/website/category/city/rating and ignores private columns.
        csv_text=(
            'title,website,category,city,rating,email,phone,linkedin\n'
            'Apex Diagnostics,apexdiag.example.org,Diagnostics,Kochi,4.6,test@apex.example,9876543210,https://linkedin.com/in/x\n'
        )
        prev=research.import_csv(self.db,self.manager,csv_text,False,'https://directory.example.org',dry_run=True)
        self.assertEqual(prev['will_add'],1)
        self.assertEqual(prev['preview'][0]['name'],'Apex Diagnostics')
        self.assertEqual(prev['preview'][0]['source_ref'],'https://apexdiag.example.org')
        self.assertIn('Category: Diagnostics',prev['preview'][0]['note'])
        self.assertIn('City: Kochi',prev['preview'][0]['note'])
        self.assertIn('Rating: 4.6',prev['preview'][0]['note'])
        self.assertEqual(set(prev['ignored_columns']),{'email','phone','linkedin'})

        # 3. Digital gap website audit detects missing viewport/booking, old copyright, contact page & redacts PII.
        class _FakeResp(io.BytesIO):
            def __init__(self, body, ctype='text/html; charset=utf-8'):
                super().__init__(body)
                self.headers={'Content-Type':ctype}
            def __enter__(self): return self
            def __exit__(self,*a): return False
        class _FakeOpener:
            def open(self, req, timeout=10):
                if req.full_url.endswith('/robots.txt'):
                    return _FakeResp(b'User-agent: *\nAllow: /\n','text/plain')
                html=(
                    '<html><head><title>Sample Clinic</title></head>'
                    '<body>Welcome to Sample Clinic. Contact hello@sample.org or 9876543210. '
                    '<a href="/contact-us">Contact</a> Copyright 2021 Sample Clinic</body></html>'
                ).encode('utf-8')
                return _FakeResp(html)
        with patch.object(research,'_check_public_host',return_value=research.urlsplit('http://sampleclinic.example.org/')):
            aud=research.audit_website('http://sampleclinic.example.org/',check_robots=True,opener=_FakeOpener())
        self.assertFalse(aud['https'])
        self.assertFalse(aud['mobile_viewport'])
        self.assertFalse(aud['has_booking_or_portal'])
        self.assertTrue(aud['has_contact_page'])
        self.assertEqual(aud['contact_url'],'http://sampleclinic.example.org/contact-us')
        self.assertEqual(aud['copyright_year'],2021)
        self.assertIn('[redacted-email]',aud['excerpt'])
        self.assertIn('[redacted-phone]',aud['excerpt'])
        self.assertTrue(any('HTTPS' in g for g in aud['gaps']))
        self.assertTrue(any('viewport' in g for g in aud['gaps']))
        self.assertTrue(any('2021' in g for g in aud['gaps']))

    def test_phase231_osm_live_furniture_search_and_import(self):
        parsed=research.parse_osm_live_query('furniture shops in Vijayawada')
        self.assertEqual((parsed['category'],parsed['tag_key'],parsed['tag_val'],parsed['region'],parsed['city']),('Furniture shops','shop','furniture','Andhra Pradesh','Vijayawada'))
        p2=research.parse_osm_live_query('salons in vizag')
        self.assertEqual((p2['category'],p2['city']),('Salons','Visakhapatnam'))
        # Typo matches Kadapa cleanly; missing/unknown city never silently defaults to Visakhapatnam.
        self.assertEqual(research.parse_osm_live_query('hospitals in kadappa')['city'],'Kadapa')
        with self.assertRaises(ValueError):
            research.parse_osm_live_query('hospitals')
        with self.assertRaises(ValueError):
            research.parse_osm_live_query('hospitals in unknowncity')
        fake_payload={'elements':[
            {'type':'node','id':554,'tags':{'name':'Basic Walkin Clinic'}},
            {'type':'node','id':555,'tags':{'name':'Royal Furniture House','addr:street':'Eluru Road','opening_hours':'24/7','website':'https://royalfurn.example.org','phone':'9876543210'}},
            {'type':'node','id':556,'tags':{'name':'Orchid Retails Pvt Ltd'}},
        ]}
        with self.db:
            self.db.execute("UPDATE lead SET permission='BLOCKED' WHERE id='1'")  # Orchid Retail
        res=research.search_osm_live(self.db,self.manager,'furniture shops in Vijayawada',5,opener_fn=lambda ql:fake_payload)
        self.assertEqual(len(res['results']),3)
        # Higher IT-readiness listing sorts FIRST, DNC sorts LAST.
        self.assertEqual(res['results'][0]['name'],'Royal Furniture House')
        self.assertIn('Website listed',res['results'][0]['fit_signals'])
        self.assertEqual(res['results'][0]['website'],'https://royalfurn.example.org')
        self.assertEqual(res['results'][-1]['dnc_match'],'Orchid Retail')
        imp=research.import_osm_selected(self.db,self.manager,res['results'])
        self.assertEqual(imp['added'],2)
        self.assertEqual(imp['skipped_dnc'],['Orchid Retails Pvt Ltd'])
        row=self.db.execute("SELECT name,source FROM lead WHERE id='osm:node/555'").fetchone()
        self.assertEqual((row['name'],row['source']),('Royal Furniture House','OpenStreetMap'))
        # Imported instant-search lead now has a dossier snapshot and queued AI research job.
        self.assertIsNotNone(self.db.execute("SELECT 1 FROM research_input WHERE lead_id='osm:node/555'").fetchone())
        self.assertEqual(self.db.execute("SELECT state FROM job WHERE lead='osm:node/555' AND kind='research'").fetchone()[0],'QUEUED')

    def test_phase24_nominatim_any_city_and_overpass_fallback(self):
        research._NOMINATIM_CACHE.clear()
        geo_calls=[]
        def fake_geo(q):
            geo_calls.append(q)
            return [{'boundingbox':['14.70','14.80','78.50','78.60'],'name':'Proddatur','address':{'town':'Proddatur','state':'Andhra Pradesh'}}]
        def fail_overpass(ql):
            raise TimeoutError('502')
        def fake_poi(q):
            return [{'osm_type':'node','osm_id':901,'name':'Proddatur Furniture Mart','address':{'road':'Main Bazaar','town':'Proddatur'},'extratags':{'website':'https://pfm.example.org'}}]
        res=research.search_osm_live(self.db,self.manager,'furniture shops in Proddatur',5,opener_fn=fail_overpass,geocode_fn=fake_geo,poi_fn=fake_poi)
        self.assertEqual(res['parsed']['city'],'Proddatur')
        self.assertEqual(res['parsed']['region'],'Andhra Pradesh')
        self.assertEqual(res['parsed']['fallback'],'Nominatim')
        self.assertEqual(len(res['results']),1)
        self.assertEqual(res['results'][0]['name'],'Proddatur Furniture Mart')
        self.assertEqual(res['results'][0]['website'],'https://pfm.example.org')
        # Second call hits cache (zero extra Nominatim geocode calls).
        research.search_osm_live(self.db,self.manager,'furniture shops in Proddatur',5,opener_fn=fail_overpass,geocode_fn=fake_geo,poi_fn=fake_poi)
        self.assertEqual(len(geo_calls),1)
