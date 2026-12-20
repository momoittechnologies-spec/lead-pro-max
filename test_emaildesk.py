"""Phase 6 synthetic tests, including mocked local model and cancellation races."""
import json, unittest, sqlite3
from datetime import datetime
from unittest.mock import patch
from office import connect,seed
import emaildesk as e, identity, qualification as q, research, workstation as w, worker

class EmailDesk(unittest.TestCase):
    def setUp(self):
        self.db=connect(':memory:');self.addCleanup(self.db.close);seed(self.db);research.ensure_profile(self.db,'demo')
        self.now=int(datetime.now(w.IST).replace(hour=9,minute=0,second=0,microsecond=0).timestamp())
        self.users={}
        with self.db:
            self.db.execute("INSERT INTO workspace VALUES('other','Other')")
            for ws,role,name in [('demo','CEO','ceo'),('demo','HEAD','head'),('demo','EXECUTIVE','exec'),('demo','EXECUTIVE','exec2'),('demo','HR','hr'),('demo','SALES','sales'),('other','CEO','other')]:
                self.db.execute('INSERT INTO member(workspace,id,username,name,role,salt,password_hash) VALUES(?,?,?,?,?,?,?)',(ws,name,name,name,role,'unused','unused'))
                self.users[name]={'workspace':ws,'id':name,'role':role}
            self.db.execute("INSERT INTO lead(workspace,id,name,source) VALUES('demo','real','Example Organisation','Wikidata')")
        self.ceo=self.users['ceo'];self.ex=self.users['exec']
        for lead,owner in [('0','exec'),('1','exec2'),('real','exec')]: identity.assign(self.db,self.ceo,lead,owner,w.day(self.now),'Fictional assignment')
        self.c=e.campaign_create(self.db,self.ceo,'ERP pilot','ERP and CRM','INTRO')
    def draft(self,lead='0',mode='TEMPLATE',user=None):
        return e.create_draft(self.db,user or self.ex,self.c,lead,mode,self.now)
    def row(self,ident): return self.db.execute('SELECT * FROM email_draft WHERE id=?',(ident,)).fetchone()
    def permission(self,lead='0'):
        signal=q.add_evidence(self.db,self.ceo,lead,'PERMISSION','SYNTHETIC','Fictional reply','Fictional permission to discuss',True)
        q.review_lead(self.db,self.ceo,lead,{'PERMISSION':signal},'Reviewed fictional permission')
    def action(self,ident,action,user=None,attested=True,rev=None):
        e.transition(self.db,user or self.ceo,ident,self.row(ident)['revision'] if rev is None else rev,action,'Fictional review note',attested)
    def approved(self):
        d=self.draft();self.permission();self.action(d,'SUBMIT',self.ex);self.action(d,'APPROVE');return d
    def reply(self,d,cls,stop):
        e.record_reply(self.db,self.ex,d,cls,stop,w.local_stamp(self.now),'Fictional redacted reply',True,self.now+60)
    def test_template_and_scope(self):
        d=self.draft()
        self.assertIn('Lakeview Clinic',self.row(d)['body']);self.assertIn('ERP and CRM',self.row(d)['body'])
        self.assertNotIn('Lakeview Clinic',self.row(d)['subject'])
        other=self.draft('1',user=self.ceo)
        self.assertEqual([r['id'] for r in e.view(self.db,self.ex)['drafts']],[d])
        self.assertEqual({r['id'] for r in e.view(self.db,self.ceo)['drafts']},{d,other})
        self.assertFalse(e.view(self.db,self.ceo)['delivery_enabled'])
        for role in ('hr','sales'):
            self.assertIsNone(e.view(self.db,self.users[role]))
            with self.assertRaises(PermissionError): self.draft(user=self.users[role])
        with self.assertRaises(PermissionError): self.draft('1')
        with self.assertRaises(PermissionError): self.draft(user=self.users['other'])
        with self.assertRaises(PermissionError): e.campaign_create(self.db,self.ex,'Bad','ERP and CRM','INTRO')
    def test_campaign_profile_snapshot_and_duplicate(self):
        d=self.draft()
        with self.assertRaises(sqlite3.IntegrityError): self.draft()
        research.save_profile(self.db,self.ceo,'Different company','Other service','New scope')
        self.assertEqual(e.view(self.db,self.ex)['campaigns'][0]['company'],'MOMO IT TECHNOLOGIES')
        with self.assertRaises(ValueError): e.campaign_create(self.db,self.ceo,'Bad service','ERP and CRM','INTRO')
    def test_content_workflow_and_permission(self):
        d=self.draft()
        with self.assertRaises(PermissionError): self.action(d,'APPROVE')
        with self.assertRaises(PermissionError): self.action(d,'SUBMIT',self.ex,False)
        self.action(d,'SUBMIT',self.ex)
        with self.assertRaises(PermissionError): self.action(d,'APPROVE',self.ex)
        with self.assertRaises(PermissionError): self.action(d,'APPROVE')
        self.action(d,'RETURN');self.assertEqual(self.row(d)['state'],'RETURNED')
        with self.assertRaises(ValueError): e.edit(self.db,self.ex,d,0,'Subject','Body','Invalid revision')
        with self.assertRaises(ValueError): e.edit(self.db,self.ex,d,1,'Subject','https://example.org','No links')
        with self.assertRaises(ValueError): e.edit(self.db,self.ex,d,1,'Subject','Call +91 9876543210 today','No phones')
        with self.assertRaises(ValueError): e.edit(self.db,self.ex,d,1,'Subject','Hello <b>team</b>','No html')
        e.edit(self.db,self.ex,d,1,'Discussion','Hello Lakeview Clinic team. Could ERP and CRM keep cost < 50k and uptime > 99%? Regards, MOMO IT TECHNOLOGIES','Redacted math allowed')
        self.assertEqual(self.row(d)['revision'],2)
        with self.assertRaises(ValueError): self.action(d,'SUBMIT',self.ex,rev=1)
        self.permission();self.action(d,'SUBMIT',self.ex);self.action(d,'APPROVE')
        self.assertEqual(self.row(d)['state'],'APPROVED')
        events=e.view(self.db,self.ceo)['drafts'][0]['history']
        self.assertEqual(events[0]['event'],'APPROVED');self.assertEqual(events[0]['revision'],2)
        self.assertTrue(any(h['revision']==1 for h in events))
        with self.assertRaises(ValueError): e.edit(self.db,self.ex,d,2,'New','Body','Cannot edit approved')
    def test_schedule_is_internal_and_restriction_cancels(self):
        d=self.approved()
        tid=e.schedule(self.db,self.ex,d,1,w.local_stamp(self.now+3600),'Review response',self.now)
        task=self.db.execute('SELECT * FROM work_task WHERE id=?',(tid,)).fetchone()
        self.assertEqual(task['kind'],'FOLLOW_UP');self.assertEqual(task['assignee'],'exec')
        with self.assertRaises(ValueError): e.schedule(self.db,self.ex,d,1,w.local_stamp(self.now+7200),'Duplicate',self.now)
        self.reply(d,'INTERESTED','YES') # explicit stop overrides interest
        self.assertEqual(self.row(d)['state'],'CANCELLED')
        self.assertEqual(self.db.execute('SELECT state FROM work_task WHERE id=?',(tid,)).fetchone()[0],'CANCELLED')
        self.assertEqual(self.db.execute("SELECT permission FROM lead WHERE id='0'").fetchone()[0],'BLOCKED')
        self.assertEqual(e.view(self.db,self.ex)['drafts'],[])
        self.assertEqual(e.view(self.db,self.ceo)['drafts'][0]['replies'][0]['classification'],'OPT_OUT')
        with self.assertRaises(PermissionError): self.draft()
    def test_interest_does_not_promote_and_unclear_holds(self):
        d=self.draft();self.reply(d,'INTERESTED','NO')
        self.assertEqual(self.db.execute("SELECT permission FROM lead WHERE id='0'").fetchone()[0],'UNKNOWN')
        self.assertEqual(self.db.execute('SELECT count(*) FROM lead_evidence').fetchone()[0],0)
        self.reply(d,'QUESTION','UNCERTAIN')
        self.assertEqual(self.row(d)['state'],'CANCELLED')
        self.assertEqual({r['classification'] for r in e.view(self.db,self.ceo)['drafts'][0]['replies']},{'UNCERTAIN','INTERESTED'})
        # A later explicit opt-out can still be recorded on cancelled content.
        self.reply(d,'OPT_OUT','NO')
        self.assertEqual(self.db.execute("SELECT permission FROM lead WHERE id='0'").fetchone()[0],'BLOCKED')
    def test_policy_or_permission_change_cancels_plans(self):
        d=self.approved();tid=e.schedule(self.db,self.ex,d,1,w.local_stamp(self.now+3600),'Review',self.now)
        q.save_policy(self.db,self.ceo,q.DEFAULT_WEIGHTS,76)
        self.assertEqual(self.row(d)['state'],'CANCELLED')
        self.assertEqual(self.db.execute('SELECT state FROM work_task WHERE id=?',(tid,)).fetchone()[0],'CANCELLED')
        d2=self.draft(); self.action(d2,'SUBMIT',self.ex)
        with self.assertRaises(PermissionError): self.action(d2,'APPROVE')
        q.add_evidence(self.db,self.ceo,'0','FIT','SYNTHETIC','Sample','New evidence',True)
        self.assertEqual(self.row(d2)['state'],'CANCELLED')
    def test_reassignment_deactivation(self):
        d=self.draft();identity.assign(self.db,self.ceo,'0','exec2',w.day(self.now),'Reassigned')
        self.assertEqual(self.row(d)['state'],'CANCELLED');self.assertEqual(e.view(self.db,self.ex)['drafts'],[])
        self.assertEqual(e.view(self.db,self.users['exec2'])['drafts'],[])
        d=self.draft('0',user=self.users['exec2']);identity.set_active(self.db,self.users['hr'],'exec2',False)
        self.assertEqual(self.row(d)['state'],'CANCELLED')
    def test_local_model_mock_and_source_isolation(self):
        syn=self.draft(mode='QWEN');real=self.draft('real','QWEN')
        self.assertIsNone(e.claim(self.db,'demo','demo',self.now))
        job=e.claim(self.db,'demo','local-ai',self.now);self.assertEqual(job['id'],syn)
        txt={'subject':'Service discussion','body':'Hello Lakeview Clinic. We are MOMO IT TECHNOLOGIES. Is ERP and CRM relevant?'}
        with patch('research.request_json',return_value={'done':True,'done_reason':'stop','response':json.dumps(txt)}) as mock:
            answer=e.generate(job)
            self.assertEqual(answer,(txt['subject'],txt['body']))
            self.assertEqual(mock.call_args.args[0],research.OLLAMA)
        self.assertTrue(e.finish(self.db,job,self.now+1,answer));self.assertFalse(e.finish(self.db,job,self.now+2,answer))
        self.assertEqual(self.row(syn)['state'],'DRAFT')
        self.assertEqual(e.claim(self.db,'demo','live',self.now)['id'],real)
    def test_lease_recovery_and_revocation(self):
        d=self.draft(mode='QWEN');job=e.claim(self.db,'demo','local-ai',self.now)
        self.assertIsNone(e.claim(self.db,'demo','local-ai',self.now+1))
        j2=e.claim(self.db,'demo','local-ai',self.now+e.LEASE+1)
        txt=('Subject','Redacted body')
        self.assertFalse(e.finish(self.db,job,self.now+e.LEASE+2,txt))
        q.add_evidence(self.db,self.ex,'0','OPT_OUT','SYNTHETIC','Fictional reply','Stop marketing',True)
        self.assertFalse(e.finish(self.db,j2,self.now+e.LEASE+2,txt))
        self.assertEqual(self.row(d)['state'],'CANCELLED')
    def test_worker_failure_manual_retry(self):
        d=self.draft(mode='QWEN')
        with patch('emaildesk.generate',side_effect=ValueError('bad model')):
            self.assertTrue(worker.step(self.db,'demo','local-ai',lambda:self.now).startswith('email draft:'))
        self.assertEqual(self.row(d)['state'],'ERROR')
        with self.assertRaises(PermissionError): self.action(d,'RETRY',self.ex)
        self.action(d,'RETRY')
        self.assertEqual(self.row(d)['state'],'QUEUED')
        job=e.claim(self.db,'demo','local-ai',self.now)
        with patch('research.request_json',return_value={'done':True,'done_reason':'stop','response':'{"subject":"Test","body":"Invented"}'}):
            with self.assertRaises(ValueError): e.generate(job)
    def test_model_retry_limit(self):
        d=self.draft(mode='QWEN')
        for i in range(e.MAX_ATTEMPTS): self.assertIsNotNone(e.claim(self.db,'demo','local-ai',self.now+i*(e.LEASE+1)))
        self.assertIsNone(e.claim(self.db,'demo','local-ai',self.now+e.MAX_ATTEMPTS*(e.LEASE+1)))
        self.assertEqual(self.row(d)['state'],'ERROR')
    def test_handover_cancel(self):
        d=self.draft()
        refs={s:q.add_evidence(self.db,self.ceo,'0',s,'SYNTHETIC','Sample','Fictional '+s,True) for s in ('FIT','NEED','ENGAGEMENT','PERMISSION')}
        q.review_lead(self.db,self.ceo,'0',refs,'Sample review')
        q.handover(self.db,self.ceo,'0','sales','Internal handover')
        self.assertEqual(self.row(d)['state'],'CANCELLED')

    def test_stop_hint_holds_without_inventing_optout(self):
        d=self.draft()
        e.record_reply(self.db,self.ex,d,'QUESTION','NO',w.local_stamp(self.now),'Customer said please unsubscribe',True,self.now+60)
        self.assertEqual(self.row(d)['state'],'CANCELLED')
        self.assertEqual(self.db.execute("SELECT permission FROM lead WHERE id='0'").fetchone()[0],'UNKNOWN')
        self.assertEqual(e.view(self.db,self.ceo)['drafts'][0]['replies'][0]['classification'],'UNCERTAIN')
        self.assertTrue(e.possible_stop('దయచేసి సంప్రదించవద్దు'))
        self.assertTrue(e.possible_stop('Please call cheyyakandi'))
        self.assertTrue(e.possible_stop('Remove me from your list'))
        # Safe '&' vs 'and' grounding normalization.
        job={'company':'MOMO IT TECHNOLOGIES','service':'ERP and CRM','template':'INTRO','name':'Lakeview Clinic','context':'Hospitals'}
        with patch('research.request_json',return_value={'done':True,'done_reason':'stop','response':json.dumps({'subject':'ERP & CRM','body':'Hello Lakeview Clinic. We are MOMO IT TECHNOLOGIES offering ERP & CRM. Let us know if you wish to stop.'})}):
            sub,body=e.generate(job)
            self.assertIn('ERP & CRM',body)
