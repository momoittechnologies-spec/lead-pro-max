"""Offline infrastructure tests: no real cloud or model requests."""
from contextlib import closing
from datetime import datetime
from pathlib import Path
import json
import sqlite3
import tempfile
import unittest
from urllib.error import HTTPError
import backup
import bridge
import commandcentre
import research
import worker
import workstation as w
from office import connect, seed
from processlock import worker_lock

class Infrastructure(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name);self.path=self.root/'demo.sqlite'
        self.db=connect(self.path);self.addCleanup(self.db.close);seed(self.db);research.ensure_profile(self.db,'demo')
        with self.db:
            self.db.execute("INSERT INTO member(workspace,id,username,name,role,salt,password_hash) VALUES('demo','ceo','ceo','Sensitive CEO','CEO','salt','hash')")
            self.db.execute("INSERT INTO lead(workspace,id,name,source) VALUES('demo','org','PRIVATE PROSPECT','Wikidata')")
            self.db.execute("INSERT INTO workspace VALUES('other','Other')")
        self.now=int(datetime(2026,12,20,10,tzinfo=w.IST).timestamp())
        self.job=dict(id='1'*32,sector='HEALTHCARE',limit_count=2,expires=self.now+300,token='a'*64)
        self.cfg=dict(origin='https://leadpromax-office.test-account.workers.dev',key='b'*64,mode='demo',share_organisation=False)
    def test_idempotent_atomic_import_and_dedup(self):
        self.assertEqual(bridge.import_request(self.db,'demo',self.job,self.now),'IMPORTED')
        self.assertEqual(bridge.import_request(self.db,'demo',self.job|{'token':'c'*64},self.now),'IMPORTED')
        self.assertEqual(self.db.execute('SELECT count(*) FROM campaign').fetchone()[0],1)
        self.assertEqual(self.db.execute('SELECT count(*) FROM bridge_import').fetchone()[0],1)
        self.assertEqual(self.db.execute('SELECT source FROM campaign').fetchone()[0],'DEMO')
        with self.assertRaises(ValueError):
            bridge.import_request(self.db,'demo',self.job|{'limit_count':3},self.now)
        self.assertEqual(bridge.import_request(self.db,'demo',self.job|{'id':'2'*32},self.now),'DEFER')
        self.assertEqual(self.db.execute('SELECT count(*) FROM bridge_import').fetchone()[0],1)
        for _ in range(3):
            worker.step(self.db,'demo','demo',now=lambda:self.now)
        self.assertEqual(bridge.import_request(self.db,'demo',self.job|{'id':'2'*32},self.now),'IMPORTED')
    def test_invalid_cloud_contract_and_outside_hours(self):
        for changes in ({'source':'WIKIDATA'},{'sector':'UNKNOWN'},{'limit_count':True},{'token':'not-secret'},{'expires':self.now},{'id':'a'*65}):
            with self.assertRaises((ValueError,TypeError)):
                bridge.import_request(self.db,'demo',self.job|changes,self.now)
        after=int(datetime(2026,12,20,18,tzinfo=w.IST).timestamp())
        self.assertEqual(bridge.import_request(self.db,'demo',self.job|{'expires':after+300},after),'IMPORTED')
        self.assertEqual(self.db.execute('SELECT count(*) FROM bridge_import').fetchone()[0],1)
    def test_lost_ack_replays_same_request_and_local_ai_work_survives(self):
        calls=[]
        def lost_ack(cfg,action,data):
            calls.append(action)
            if action=='claim':return {'job':self.job}
            raise TimeoutError('simulated ACK loss')
        with self.assertRaises(TimeoutError):
            bridge.pull(self.db,'demo',self.cfg,lost_ack,clock=lambda:self.now)
        self.assertEqual(self.db.execute('SELECT count(*) FROM bridge_import').fetchone()[0],1)
        def retry(cfg,action,data):
            if action=='claim':return {'job':self.job|{'token':'c'*64}}
            self.assertEqual(data['outcome'],'IMPORTED')
            return {'ok':True}
        self.assertTrue(bridge.pull(self.db,'demo',self.cfg,retry,clock=lambda:self.now))
        self.assertEqual(self.db.execute('SELECT count(*) FROM campaign').fetchone()[0],1)
        self.assertFalse(bridge.pull(self.db,'demo',self.cfg|{'mode':'live'},lambda *a:self.fail('live claimed demo'),clock=lambda:self.now))
    def test_aggregate_only_snapshot_and_mode(self):
        report=bridge.build_snapshot(self.db,'demo',self.cfg,'READY',self.now)
        self.assertEqual(report['synthetic']['leads'],3)
        self.assertIsNone(report['organisation'])
        self.assertEqual(report['active_members'],1)
        report=bridge.build_snapshot(self.db,'demo',self.cfg|{'share_organisation':True},'READY',self.now)
        self.assertEqual(report['organisation']['leads'],1)
        serial=json.dumps(report)
        for forbidden in ('PRIVATE PROSPECT','Sensitive CEO',self.cfg['key'],'password_hash','salt','services','username'):
            self.assertNotIn(forbidden,serial)
        def transport(cfg,action,payload):
            self.assertEqual(action,'snapshot');self.assertIsNone(payload['organisation']);return {'ok':True}
        self.assertTrue(bridge.sync(self.db,'demo',self.cfg,'READY',transport))
        runtime=bridge.runtime(self.db,'demo')
        self.assertIsNotNone(runtime['last_sync'])
        def fail(*_):raise HTTPError('https://fake',401,'unauthorized',{},None)
        self.assertFalse(bridge.sync(self.db,'demo',self.cfg,'READY',fail))
        self.assertEqual(bridge.runtime(self.db,'demo')['error'],'AUTH')
        self.assertEqual(bridge.runtime(self.db,'demo')['last_sync'],runtime['last_sync'])
        d=commandcentre.view(self.db,bridge.local_ceo(self.db,'demo'))
        self.assertEqual(d['infrastructure']['bridge']['state'],'OFFLINE')
    def test_config_scope_and_file_lock(self):
        cfg_path=self.root/'cfg.json';cfg_path.write_text(json.dumps(self.cfg))
        self.assertEqual(bridge.config_read(cfg_path),self.cfg)
        for origin in ('http://leadpromax-office.test-account.workers.dev','https://localhost','https://leadpromax-office.test-account.workers.dev/abc','https://leadpromax-office.test-account.workers.dev@evil.com'):
            cfg_path.write_text(json.dumps(self.cfg|{'origin':origin}))
            with self.assertRaises(ValueError):bridge.config_read(cfg_path)
        cfg_path.write_text(json.dumps(self.cfg|{'origin':'https://office.momoittechnologies.com'}))
        self.assertEqual(bridge.config_read(cfg_path)['origin'],'https://office.momoittechnologies.com')
        lock=self.root/'worker.lock'
        with worker_lock(lock):
            with self.assertRaises(RuntimeError):
                with worker_lock(lock):pass
        with worker_lock(lock):pass
    def test_verified_backup_restore_and_retention(self):
        with self.db:
            self.db.execute("INSERT INTO session(token_hash,workspace,member_id,csrf,expires,last_seen) VALUES('testsession','demo','ceo','csrf',9999999999,0)")
        bridge.import_request(self.db,'demo',self.job,self.now)
        directory=self.root/'backups'
        first=backup.create(self.path,directory,keep=1)
        second=backup.create(self.path,directory,keep=1)
        self.assertFalse(first.exists());self.assertTrue(second.exists())
        vinfo=backup.verify_file(second)
        self.assertTrue(vinfo['ok']);self.assertGreaterEqual(vinfo['leads'],3)
        # Original data remains accessible, and restore creates a separate verified file.
        staged=self.root/'restored.sqlite'
        backup.stage_restore(second,staged)
        with closing(sqlite3.connect(staged)) as r:
            self.assertEqual(r.execute('SELECT count(*) FROM session').fetchone()[0],0)
            self.assertEqual(r.execute('SELECT count(*) FROM bridge_import').fetchone()[0],1)
            self.assertEqual(r.execute('PRAGMA integrity_check').fetchone()[0],'ok')
        self.assertEqual(self.db.execute('SELECT count(*) FROM session').fetchone()[0],1)
        with self.assertRaises(FileExistsError):backup.stage_restore(second,staged)
        with self.assertRaises(FileExistsError):backup.stage_restore(second,self.path)
        corrupt=self.root/'bad.sqlite';corrupt.write_bytes(b'not sqlite')
        with self.assertRaises((sqlite3.DatabaseError,ValueError)):
            backup.stage_restore(corrupt,self.root/'invalid.sqlite')
        self.assertFalse((self.root/'invalid.sqlite').exists())

    def test_cross_language_snapshot_contract_with_cloud_worker(self):
        import shutil, subprocess
        if not shutil.which('node'):
            self.skipTest('Node.js not available')
        report=bridge.build_snapshot(self.db,'demo',self.cfg|{'share_organisation':True},'READY',self.now)
        payload=json.dumps(report,separators=(',',':'))
        self.assertLessEqual(len(payload.encode('utf-8')),8192)
        root=Path(__file__).resolve().parent
        # Validate actual Python-emitted snapshot JSON against Worker JS validateSnapshot().
        proc=subprocess.run(
            ['node','--input-type=module','-e',
             "import {validateSnapshot} from './cloud/worker.mjs'; const d=JSON.parse(process.argv[1]); if(!validateSnapshot(d, d.observed)) process.exit(2);",
             payload],
            cwd=str(root),capture_output=True,text=True,timeout=15)
        self.assertEqual(proc.returncode,0,proc.stderr)

    def test_redirect_if_windowless_and_rotation(self):
        import sys, office
        old_out,old_err=sys.stdout,sys.stderr
        # Normal console streams are left untouched.
        self.assertIsNone(office.redirect_if_windowless('test.log',log_dir=self.root/'logs'))
        try:
            sys.stdout=None; sys.stderr=None
            log_dir=self.root/'logs'
            log_dir.mkdir(exist_ok=True)
            (log_dir/'portal.log').write_text('x'*50,encoding='utf-8')
            p=office.redirect_if_windowless('portal.log',max_bytes=10,log_dir=log_dir)
            self.assertEqual(p,log_dir/'portal.log')
            self.assertTrue((log_dir/'portal.log.prev').is_file())
            print('hello windowless',flush=True)
            stream=sys.stdout
        finally:
            sys.stdout,sys.stderr=old_out,old_err
        stream.close()
        self.assertIn('hello windowless',(log_dir/'portal.log').read_text(encoding='utf-8'))

    def test_concurrent_connect_migrations_are_race_free(self):
        import contextlib, sqlite3, threading, office
        legacy_path = self.root / 'legacy_race.sqlite'
        schema_16 = (
            (office.ROOT / 'schema.sql').read_text(encoding='utf-8')
            .replace("'DEMO','WIKIDATA','OVERPASS'", "'DEMO','WIKIDATA'")
            .replace(" city TEXT NOT NULL DEFAULT '',\n", '')
        )
        with contextlib.closing(sqlite3.connect(legacy_path)) as con:
            con.executescript(schema_16)
            con.execute("INSERT INTO workspace VALUES('demo','MOMO')")
            con.execute("INSERT INTO campaign(workspace,id,title,sector,region,source,limit_count,profile,created) VALUES('demo','c1','Legacy','HEALTHCARE','Andhra Pradesh','WIKIDATA',5,'{}',1)")
            con.commit()
        barrier = threading.Barrier(4)
        errors = []
        def worker_open():
            try:
                barrier.wait(timeout=5)
                db = office.connect(legacy_path)
                try:
                    self.assertEqual(db.execute('SELECT count(*) FROM campaign').fetchone()[0], 1)
                finally:
                    db.close()
            except BaseException as exc:
                errors.append(exc)
        threads = [threading.Thread(target=worker_open) for _ in range(4)]
        for t in threads: t.start()
        for t in threads: t.join(timeout=15)
        self.assertEqual(errors, [], f'Concurrent migration errors: {errors}')
        with contextlib.closing(sqlite3.connect(legacy_path)) as con:
            self.assertEqual(con.execute("SELECT city FROM campaign WHERE id='c1'").fetchone()[0], '')
            self.assertIsNone(con.execute('PRAGMA foreign_key_check').fetchone())

    def test_public_origin_tunnel_allowlist(self):
        import json, office
        cfg = self.root / 'portal.json'
        cfg.write_text(json.dumps({'public_origin': 'https://sales.momoittechnologies.com'}), encoding='utf-8')
        pub = office.load_public_origin(cfg)
        self.assertEqual(pub, 'https://sales.momoittechnologies.com')
        hosts, origins = office.allowed_hosts_and_origins(pub)
        self.assertIn('sales.momoittechnologies.com', hosts)
        self.assertIn('https://sales.momoittechnologies.com', origins)
        self.assertNotIn('evil.example', hosts)
        # Rejects http://, paths, ports, and wildcards.
        for bad in ('http://sales.momoittechnologies.com', 'https://sales.momoittechnologies.com/app', 'https://sales.momoittechnologies.com:8443', 'https://*.momoittechnologies.com'):
            cfg.write_text(json.dumps({'public_origin': bad}), encoding='utf-8')
            self.assertEqual(office.load_public_origin(cfg), '')

    def test_worker_redirects_windowless_and_cloud_ui_syntax(self):
        import ast, shutil, subprocess
        root = Path(__file__).resolve().parent
        source = (root / 'worker.py').read_text(encoding='utf-8')
        tree = ast.parse(source, filename='worker.py')
        imports_redirect = any(
            isinstance(node, ast.ImportFrom) and node.module == 'office'
            and any(alias.name == 'redirect_if_windowless' for alias in node.names)
            for node in ast.walk(tree)
        )
        self.assertTrue(imports_redirect, 'worker.py must import redirect_if_windowless from office')
        calls_worker_log = any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name) and node.func.id == 'redirect_if_windowless'
            and node.args and isinstance(node.args[0], ast.Constant) and node.args[0].value == 'worker.log'
            for node in ast.walk(tree)
        )
        self.assertTrue(calls_worker_log, "worker.py must call redirect_if_windowless('worker.log')")
        self.assertTrue((root / 'cloud' / 'ui.mjs').is_file())
        if not shutil.which('node'):
            self.skipTest('Node.js not available')
        proc = subprocess.run(
            ['node', '--check', 'cloud/ui.mjs'],
            cwd=str(root), capture_output=True, text=True, timeout=15
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_clean_demo_data_purges_synthetic_and_restores_triggers(self):
        import importlib.util, sqlite3, identity, research
        spec = importlib.util.spec_from_file_location('clean_demo_data', Path(__file__).resolve().parent / 'Clean-DemoData.py')
        cleaner = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cleaner)

        # Populate synthetic lead + evidence + review + activity + DEMO campaign + demo heartbeat
        with self.db:
            self.db.execute("INSERT INTO lead(workspace,id,name,source) VALUES('demo','osm:node-1','Real Hospital','OpenStreetMap')")
            self.db.execute("INSERT INTO job(workspace,lead,kind) VALUES('demo','osm:node-1','research')")
            self.db.execute("INSERT INTO campaign(workspace,id,title,sector,region,source,limit_count,profile,created) VALUES('demo','dc1','Demo Camp','HEALTHCARE','Andhra Pradesh','DEMO',5,'{}',1)")
            self.db.execute("INSERT INTO research_input(workspace,lead_id,campaign_id,source_url,evidence,collected,profile,source) VALUES('demo','0','dc1','synthetic://0','Fake',1,'{}','DEMO')")
            self.db.execute("INSERT INTO lead_evidence(workspace,id,lead_id,signal,origin,source_ref,excerpt,actor,created) VALUES('demo','ev1','0','FIT','SYNTHETIC','synthetic://0','Fake fit','ceo',1)")
            self.db.execute("INSERT INTO activity(workspace,lead_id,actor,event,detail,created) VALUES('demo','0','ceo','ASSIGNED','Demo note',1)")
            self.db.execute("INSERT INTO activity(workspace,lead_id,actor,event,detail,created) VALUES('demo',NULL,'ceo','LOGIN_SUCCESS','Real login',2)")
            self.db.execute("INSERT INTO worker_heartbeat VALUES('demo','demo','IDLE',10)")
        self.db.close()

        res = cleaner.purge_demo_data(self.path)
        self.assertTrue(Path(res['backup']).is_file())
        self.assertEqual(res['triggers_restored'], 7)
        self.assertEqual(res['integrity'], 'ok')
        self.assertEqual(len(res['after']['synthetic_leads']), 0)
        self.assertEqual(len(res['after']['demo_campaigns']), 0)
        self.assertEqual(res['after']['preserved_real_leads'], 2)
        self.assertEqual(res['after']['preserved_members'], 1)

        # Reopen and assert immutability trigger is live again and real records survived.
        chk = sqlite3.connect(self.path)
        try:
            self.assertEqual(sorted(r[0] for r in chk.execute('SELECT name FROM lead').fetchall()), ['PRIVATE PROSPECT', 'Real Hospital'])
            self.assertEqual(chk.execute("SELECT count(*) FROM activity WHERE lead_id IS NULL").fetchone()[0], 1)
            self.assertEqual(chk.execute("SELECT count(*) FROM activity WHERE lead_id='0'").fetchone()[0], 0)
            self.assertEqual(chk.execute("SELECT count(*) FROM worker_heartbeat").fetchone()[0], 0)
            with self.assertRaises(sqlite3.IntegrityError):
                chk.execute("DELETE FROM activity WHERE event='LOGIN_SUCCESS'")
        finally:
            chk.close()

if __name__=='__main__':unittest.main()
