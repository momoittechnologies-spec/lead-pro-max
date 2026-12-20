"""Synthetic workstation and lifecycle tests; no outbound channels."""
import unittest
from datetime import datetime, timedelta
from office import connect, seed
import identity, qualification as q, workstation as w

class Workstation(unittest.TestCase):
    def setUp(self):
        self.db=connect(':memory:');self.addCleanup(self.db.close);seed(self.db)
        self.users={}
        self.now=int(datetime.now(w.IST).replace(hour=9,minute=0,second=0,microsecond=0).timestamp())
        self.today=w.day(self.now);self.due=w.local_stamp(self.now+7200)
        with self.db:
            self.db.execute("INSERT INTO workspace VALUES('other','Other')")
            for ws,role,name in [('demo','CEO','ceo'),('demo','HEAD','head'),('demo','SUPERVISOR','sup'),('demo','EXECUTIVE','exec'),('demo','EXECUTIVE','exec2'),('demo','HR','hr'),('demo','SALES','sales'),('other','CEO','other')]:
                self.db.execute('INSERT INTO member(workspace,id,username,name,role,salt,password_hash) VALUES(?,?,?,?,?,?,?)',(ws,name,name,name,role,'unused','unused'))
                self.users[name]={'workspace':ws,'id':name,'role':role}
        self.ceo=self.users['ceo'];self.ex=self.users['exec']
        identity.assign(self.db,self.ceo,'0','exec',self.today,'Research assignment')
        identity.assign(self.db,self.ceo,'1','exec2',self.today,'Separate assignment')
    def task(self,who=None,lead='0',kind='RESEARCH'):
        return w.create_task(self.db,who or self.ex,lead,kind,'Check service fit','Review public facts',self.due,self.now)
    def transition(self,task,action,user=None):
        w.transition(self.db,user or self.ex,task,action,'Test review note',self.now+60)
    def status(self,task): return self.db.execute('SELECT state FROM work_task WHERE id=?',(task,)).fetchone()[0]
    def permission(self): return self.db.execute("SELECT permission FROM lead WHERE workspace='demo' AND id='0'").fetchone()[0]
    def log(self,outcome='RESEARCH_UPDATE',user=None,lead='0',attested=True,channel='RESEARCH',direction='INTERNAL',when=None):
        return w.record_interaction(self.db,user or self.ex,lead,channel,direction,outcome,when or w.local_stamp(self.now),'Redacted test record',attested,self.now+60)
    def approve_permission(self):
        ev=q.add_evidence(self.db,self.ceo,'0','PERMISSION','SYNTHETIC','Sample','Fictional permission',True)
        q.review_lead(self.db,self.ceo,'0',{'PERMISSION':ev},'Sample review')
    def test_scope(self):
        a=self.task();b=self.task(self.ceo,'1')
        self.assertEqual([t['id'] for t in w.view(self.db,self.ex,self.now)['tasks']],[a])
        self.assertEqual({t['id'] for t in w.view(self.db,self.ceo,self.now)['tasks']},{a,b})
        for role in ('hr','sales'):
            self.assertIsNone(w.view(self.db,self.users[role],self.now))
            with self.assertRaises(PermissionError): self.task(self.users[role])
        for role in ('exec2','other'):
            with self.assertRaises(PermissionError): self.transition(a,'SUBMIT',self.users[role])
        with self.assertRaises(PermissionError): self.task(self.ex,'2')
    def test_review_cycle_and_history(self):
        task=self.task()
        with self.assertRaises(PermissionError): self.transition(task,'APPROVE',self.ceo)
        self.transition(task,'SUBMIT');self.assertEqual(self.status(task),'SUBMITTED')
        with self.assertRaises(PermissionError): self.transition(task,'SUBMIT')
        with self.assertRaises(PermissionError): self.transition(task,'APPROVE')
        self.transition(task,'RETURN',self.users['sup']);self.transition(task,'SUBMIT');self.transition(task,'APPROVE',self.users['head'])
        self.assertEqual(self.status(task),'APPROVED')
        with self.assertRaises(PermissionError): self.transition(task,'CANCEL',self.ceo)
        data=w.view(self.db,self.ceo,self.now+100)
        self.assertEqual([e['event'] for e in data['tasks'][0]['history']],['APPROVED','SUBMITTED','RETURNED','SUBMITTED','CREATED'])
        self.assertEqual(next(m for m in data['team_stats'] if m['id']=='exec')['approved_7d'],1)
    def test_calendar_and_reschedule(self):
        task=self.task();data=w.view(self.db,self.ex,self.now)
        self.assertEqual(data['calendar'][0]['date'],self.today);self.assertEqual(data['calendar'][0]['tasks'],1)
        self.assertEqual(data['calendar'][0]['assignments'],1)
        self.assertFalse(data['tasks'][0]['overdue'])
        self.assertTrue(w.view(self.db,self.ex,self.now+7201)['tasks'][0]['overdue'])
        w.reschedule(self.db,self.ex,task,w.local_stamp(self.now+86400),'Replan',self.now)
        self.assertEqual(w.view(self.db,self.ex,self.now)['calendar'][1]['tasks'],1)
        self.assertEqual(w.view(self.db,self.ex,self.now)['tasks'][0]['history'][0]['event'],'RESCHEDULED')
        with self.assertRaises(ValueError): w.reschedule(self.db,self.ex,task,w.local_stamp(self.now-60),'Past',self.now)
        self.transition(task,'SUBMIT')
        with self.assertRaises(ValueError): w.reschedule(self.db,self.ex,task,self.due,'Already submitted',self.now)
    def test_followup_gate_and_revocation(self):
        with self.assertRaises(PermissionError): self.task(kind='FOLLOW_UP')
        research=self.task();self.approve_permission();follow=self.task(kind='FOLLOW_UP')
        q.add_evidence(self.db,self.ceo,'0','FIT','SYNTHETIC','Sample','New evidence',True)
        self.assertEqual(self.status(follow),'CANCELLED');self.assertEqual(self.status(research),'OPEN')
    def test_manual_log_only_and_optout(self):
        task=self.task();self.log()
        self.log('NEXT_STEP_REQUESTED',channel='EMAIL',direction='INBOUND')
        self.assertEqual(self.permission(),'UNKNOWN')
        self.assertEqual(self.db.execute('SELECT count(*) FROM lead_evidence').fetchone()[0],0)
        self.log('OPT_OUT',channel='PHONE',direction='INBOUND')
        self.assertEqual(self.permission(),'BLOCKED');self.assertEqual(self.status(task),'CANCELLED')
        self.assertEqual(self.db.execute('SELECT count(*) FROM lead_evidence WHERE signal=\'OPT_OUT\'').fetchone()[0],1)
        self.assertEqual(w.view(self.db,self.ex,self.now+60)['interactions'],[])
        self.assertEqual(len(w.view(self.db,self.ceo,self.now+60)['interactions']),3)
        with self.assertRaises(PermissionError): self.task()
    def test_interaction_input_and_scope(self):
        with self.assertRaises(ValueError): self.log(attested=False)
        with self.assertRaises(ValueError): self.log('OPT_OUT')
        with self.assertRaises(ValueError): self.log(when=w.local_stamp(self.now+3600))
        with self.assertRaises(PermissionError): self.log(user=self.users['exec2'])
        self.log()
        self.assertEqual(w.view(self.db,self.users['exec2'],self.now)['interactions'],[])
        self.assertEqual(next(m for m in w.view(self.db,self.ceo,self.now)['team_stats'] if m['id']=='exec')['interactions_7d'],1)
    def test_reassignment_deactivation_cancel_pending(self):
        task=self.task();self.transition(task,'SUBMIT')
        approved=self.task();self.transition(approved,'SUBMIT');self.transition(approved,'APPROVE',self.ceo)
        identity.assign(self.db,self.ceo,'0','exec2',self.today,'Reassign')
        self.assertEqual(self.status(task),'CANCELLED');self.assertEqual(self.status(approved),'APPROVED')
        self.assertEqual(w.view(self.db,self.ex,self.now)['tasks'],[])
        new=self.task(self.users['exec2'])
        identity.set_active(self.db,self.users['hr'],'exec2',False)
        self.assertEqual(self.status(new),'CANCELLED')
    def test_handover_cancels_work(self):
        task=self.task();self.transition(task,'SUBMIT')
        refs={s:q.add_evidence(self.db,self.ceo,'0',s,'SYNTHETIC','Sample','Fictional '+s,True) for s in ('FIT','NEED','ENGAGEMENT','PERMISSION')}
        q.review_lead(self.db,self.ceo,'0',refs,'Sample review')
        q.handover(self.db,self.ceo,'0','sales','Internal handover')
        self.assertEqual(self.status(task),'CANCELLED')
        self.assertEqual(w.view(self.db,self.ex,self.now)['tasks'],[])
    def test_direct_optout_uses_same_lifecycle(self):
        task=self.task()
        q.add_evidence(self.db,self.ex,'0','OPT_OUT','SYNTHETIC','Sample','Fictional optout',True)
        self.assertEqual(self.status(task),'CANCELLED')
