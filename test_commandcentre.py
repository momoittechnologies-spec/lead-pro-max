"""CEO analytics: synthetic fixtures only; no network or inference."""
import json
import unittest
from datetime import datetime, timedelta
from office import connect, seed
import commandcentre as c
import qualification as q
import salesdesk as s
import workstation as w
import research
import worker
import identity

class CommandCentre(unittest.TestCase):
    def setUp(self):
        self.db=connect(':memory:');self.addCleanup(self.db.close);seed(self.db)
        self.now=int(datetime.now(w.IST).timestamp())
        self.users={}
        with self.db:
            self.db.execute("INSERT INTO workspace VALUES('other','Other')")
            for ws,role,name in [('demo','CEO','ceo'),('demo','HEAD','head'),('demo','SUPERVISOR','sup'),('demo','HR','hr'),('demo','EXECUTIVE','exec'),('demo','SALES','sales'),('other','CEO','other')]:
                self.db.execute('INSERT INTO member(workspace,id,username,name,role,salt,password_hash) VALUES(?,?,?,?,?,?,?)',(ws,name,name,name,role,'private_salt','private_hash'))
                self.users[name]={'workspace':ws,'id':name,'role':role}
            self.db.execute("INSERT INTO lead(workspace,id,name,source) VALUES('demo','real','Fixture organisation','Wikidata')")
            self.db.execute("INSERT INTO lead(workspace,id,name,source) VALUES('other','real','Other sensitive name','Wikidata')")
        self.ceo=self.users['ceo']
    def view(self,source='SYNTHETIC',days=30,now=None,user=None):
        return c.view(self.db,user or self.ceo,source,days,self.now if now is None else now)
    def prepare(self,lead,accept=True):
        origin='SYNTHETIC' if lead!='real' else 'PROSPECT_COMMUNICATION'
        refs={k:q.add_evidence(self.db,self.ceo,lead,k,origin,'PRIVATE_REFERENCE','PRIVATE_EVIDENCE',True) for k in ('FIT','NEED','ENGAGEMENT','PERMISSION')}
        q.review_lead(self.db,self.ceo,lead,refs,'PRIVATE_NOTE')
        q.review_lead(self.db,self.ceo,lead,refs,'Second review')
        d=q.handover(self.db,self.ceo,lead,'sales','PRIVATE_HANDOVER')
        if accept:q.resolve_handover(self.db,self.users['sales'],lead,'ACCEPT','Sample acceptance')
        return d
    def quote(self,deal):
        sales=self.users['sales']
        s.add_requirement(self.db,sales,deal,'CONFIRMED','Example scope','Private scope reference',True,self.now)
        p=s.proposal_create(self.db,sales,deal,'','Sample quote','Private scope','Private terms','12345.67',w.day(self.now+86400),self.now)
        s.proposal_transition(self.db,sales,deal,p,'SUBMIT','Checked',True,self.now)
        s.proposal_transition(self.db,self.ceo,deal,p,'APPROVE','Reviewed',True,self.now)
        return p
    def test_auth_scope_empty_sources_and_read_only(self):
        for role in ('head','sup','hr','exec','sales'):
            with self.assertRaises(PermissionError):self.view(user=self.users[role])
        for source,days in [('ALL',30),('ORG',31),('ORG',True)]:
            with self.assertRaises(ValueError):self.view(source,days)
        before=list(self.db.iterdump())
        demo=self.view();org=self.view('ORG');other=self.view('ORG',user=self.users['other'])
        self.assertEqual(demo['funnel']['discovered'],3)
        self.assertEqual(demo['research'],{'without_input':3})
        self.assertEqual(demo['period']['discovered'],0)
        self.assertEqual(org['funnel']['discovered'],1)
        self.assertEqual(org['headcount']['total'],6)
        self.assertEqual(other['headcount']['total'],1)
        self.assertEqual(other['team'],[])
        self.assertEqual(org['sales']['forecast_minor'],0)
        self.assertIsNone(org['period']['win_rate'])
        self.assertFalse(org['outreach_enabled'])
        self.assertEqual(before,list(self.db.iterdump()))
        self.assertFalse(self.db.in_transaction)
    def test_exact_forecast_distinct_milestones_and_source_separation(self):
        d=self.prepare('0');p=self.quote(d)
        original=self.prepare('real');self.quote(original)
        self.prepare('1',False)
        now=max(self.now,int(datetime.now(w.IST).timestamp()))
        demo=self.view(now=now);org=self.view('ORG',now=now)
        self.assertEqual(demo['funnel'],dict(discovered=3,reviewed=2,handed_over=2,accepted=1,won=0))
        self.assertEqual(demo['period']['reviewed'],2)
        self.assertEqual(sum(b['reviewed'] for b in demo['trend']),2)
        self.assertEqual(demo['sales']['forecast_minor'],1234567)
        self.assertEqual(org['sales']['forecast_minor'],1234567)
        self.assertEqual(demo['sales']['pending'],1)
        self.assertEqual(next(t for t in demo['team'] if t['role']=='SALES')['forecast_minor'],1234567)
        self.assertEqual(s.view(self.db,self.ceo,now)['synthetic']['forecast_minor'],demo['sales']['forecast_minor'])
        future=self.view(now=self.now+3*86400)
        self.assertEqual(future['sales']['forecast_minor'],0)
        self.assertEqual(future['sales']['expired_quotes'],1)
        for secret in ('PRIVATE_REFERENCE','PRIVATE_EVIDENCE','PRIVATE_NOTE','PRIVATE_HANDOVER','private_salt','private_hash','Private scope','Other sensitive name'):
            self.assertNotIn(secret,json.dumps(demo))
    def test_pending_loss_and_won_values(self):
        d=self.prepare('0');p=self.quote(d)
        sales=self.users['sales']
        req=s.request_close(self.db,sales,d,'LOST','','NO_DECISION','Sample','Sample',True,self.now)
        self.assertEqual(self.view()['sales']['forecast_minor'],0)
        self.assertEqual(self.view()['sales']['pending_close'],1)
        s.review_close(self.db,self.ceo,d,req,'APPROVE','Checked',True,self.now)
        d2=self.prepare('1');p2=self.quote(d2)
        s.negotiation(self.db,sales,d2,p2,'Discussion','Sample',True,self.now)
        req=s.request_close(self.db,sales,d2,'WON',p2,'ACCEPTED_AGREEMENT','Sample signed agreement','Sample',True,self.now)
        s.review_close(self.db,self.ceo,d2,req,'APPROVE','Checked',True,self.now)
        result=self.view(now=max(self.now,int(datetime.now(w.IST).timestamp())))
        self.assertEqual(result['period']['won_minor'],1234567)
        self.assertEqual(result['period']['win_rate'],0.5)
        self.assertEqual(result['funnel']['won'],1)
        self.assertEqual(result['sales']['forecast_minor'],0)
        self.assertEqual(self.view('ORG')['period']['won_minor'],0)
    def test_worker_modes_leases_and_research(self):
        research.ensure_profile(self.db,'demo')
        research.create_campaign(self.db,self.ceo,'Campaign','HEALTHCARE','DEMO',2)
        worker.step(self.db,'demo','demo',now=lambda:self.now)
        r=self.view()
        self.assertEqual(r['research']['queued'],2)
        self.assertEqual(r['worker']['status'],'RECENT_HEARTBEAT')
        self.assertTrue(r['worker']['source_compatible'])
        self.assertFalse(r['worker']['qwen_compatible'])
        self.assertFalse(self.view('ORG')['worker']['source_compatible'])
        job=research.claim_research(self.db,'demo','DEMO',self.now)
        self.assertEqual(self.view(now=self.now+301)['research']['expired'],1)
        self.assertEqual(self.view(now=self.now+301)['worker']['status'],'STALE')
        research.finish_research(self.db,job,research.analyse(job,'demo'),self.now)
        self.assertEqual(self.view()['research']['simulated'],1)
        self.assertEqual(self.view()['period']['discovered'],2)
        research.heartbeat(self.db,'demo','live','IDLE',self.now)
        self.assertEqual(self.view('ORG')['worker']['status'],'RECENT_HEARTBEAT')
        self.assertTrue(self.view('ORG')['worker']['office_hours'])
        self.assertTrue(self.view('ORG')['worker']['qwen_compatible'])
    def test_period_boundaries_and_workload(self):
        date=datetime.now(w.IST).date()
        first=date-timedelta(days=6)
        lo=int(datetime.combine(first,datetime.min.time(),w.IST).timestamp())
        identity.assign(self.db,self.ceo,'0','exec',date.isoformat(),'Test assignment')
        t=w.create_task(self.db,self.users['exec'],'0','RESEARCH','Sample task','Private research details',w.local_stamp(self.now+3600),self.now)
        with self.db:
            self.db.execute("UPDATE work_task SET due_at=? WHERE id=?",(self.now-1,t))
            for j,ts in enumerate((lo-1,lo,self.now,self.now+1)):
                self.db.execute("INSERT INTO interaction VALUES ('demo',?,'0','exec','RESEARCH','INTERNAL','RESEARCH_UPDATE',?,?,'PRIVATE_INTERACTION')",(str(j),ts,ts))
        r=self.view(days=7)
        self.assertEqual(r['period']['interactions'],2)
        self.assertEqual(r['work']['overdue_tasks'],1)
        self.assertEqual(len(r['trend']),7)
        self.assertTrue(any(a['title']=='Overdue tasks' for a in r['alerts']))
        self.assertEqual(next(m for m in r['team'] if m['id']=='exec')['interactions'],2)
        self.assertNotIn('PRIVATE_INTERACTION',json.dumps(r))
        w.transition(self.db,self.users['exec'],t,'SUBMIT','Done',self.now)
        self.assertEqual(self.view()['work']['submitted'],1)
        w.transition(self.db,self.ceo,t,'APPROVE','Checked',self.now)
        self.assertEqual(self.view()['period']['tasks_approved'],1)
        self.assertEqual(self.view()['work']['overdue_tasks'],0)
