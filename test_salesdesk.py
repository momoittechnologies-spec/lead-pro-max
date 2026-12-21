"""Synthetic sales closing tests; no contacts, invoices, payments or invitations."""
import sqlite3, unittest
from datetime import datetime, timedelta
from office import connect,seed,ROOT
import identity,qualification as q,salesdesk as s,workstation as w

class SalesDesk(unittest.TestCase):
    def setUp(self):
        self.db=connect(':memory:');self.addCleanup(self.db.close);seed(self.db)
        self.now=int(datetime.now(w.IST).replace(hour=9,minute=0,second=0,microsecond=0).timestamp())
        self.today=w.day(self.now);self.expiry=w.day(self.now+86400);self.users={}
        with self.db:
            self.db.execute("INSERT INTO workspace VALUES('other','Other')")
            for ws,role,name in [('demo','CEO','ceo'),('demo','HEAD','head'),('demo','SUPERVISOR','sup'),('demo','EXECUTIVE','exec'),('demo','SALES','sales'),('demo','SALES','sales2'),('demo','HR','hr'),('other','CEO','other')]:
                self.db.execute('INSERT INTO member(workspace,id,username,name,role,salt,password_hash) VALUES(?,?,?,?,?,?,?)',(ws,name,name,name,role,'unused','unused'))
                self.users[name]={'workspace':ws,'id':name,'role':role}
            self.db.execute("INSERT INTO lead(workspace,id,name,source) VALUES('demo','real','Example Organisation','Wikidata')")
        self.ceo=self.users['ceo'];self.sales=self.users['sales']
    def handover(self,lead='0',owner='sales',accept=True):
        origin='PROSPECT_COMMUNICATION' if lead=='real' else 'SYNTHETIC'
        refs={k:q.add_evidence(self.db,self.ceo,lead,k,origin,'Sample reference','Fictional '+k,True) for k in ('FIT','NEED','ENGAGEMENT','PERMISSION')}
        q.review_lead(self.db,self.ceo,lead,refs,'Sample review')
        d=q.handover(self.db,self.ceo,lead,owner,'Fictional handover')
        if accept:q.resolve_handover(self.db,self.users[owner],lead,'ACCEPT','Fictional acceptance')
        return d
    def row(self,d):return self.db.execute('SELECT * FROM sales_deal WHERE id=?',(d,)).fetchone()
    def req(self,d,user=None,kind='CONFIRMED'):
        return s.add_requirement(self.db,user or self.sales,d,kind,'Fictional billing system scope','Redacted sample reference',True,self.now)
    def quote(self,d,expected='',amount='12345.67',valid=None,user=None):
        return s.proposal_create(self.db,user or self.sales,d,expected,'Billing solution','Fictional scope','Fictional terms',amount,valid or self.expiry,self.now)
    def quote_state(self,p):return self.db.execute('SELECT state FROM sales_proposal WHERE id=?',(p,)).fetchone()[0]
    def approve_quote(self,d,p,now=None):
        s.proposal_transition(self.db,self.sales,d,p,'SUBMIT','Checked scope',True,now or self.now)
        s.proposal_transition(self.db,self.ceo,d,p,'APPROVE','Manager review',True,now or self.now)
    def negotiation(self,d,p):
        s.negotiation(self.db,self.sales,d,p,'Fictional commercial discussion','Sample discussion reference',True,self.now)
    def won_request(self,d,p):
        return s.request_close(self.db,self.sales,d,'WON',p,'ACCEPTED_AGREEMENT','Fictional signed acceptance','Test acceptance',True,self.now)
    def ready(self,lead='0'):
        d=self.handover(lead);self.req(d);p=self.quote(d);self.approve_quote(d,p);self.negotiation(d,p)
        return d,p
    def test_accepted_handover_only_and_scope(self):
        d=self.handover(accept=False)
        self.assertIsNone(self.row(d))
        self.assertEqual(s.view(self.db,self.sales,self.now)['incoming'][0]['id'],d)
        with self.assertRaises(PermissionError): self.req(d)
        q.resolve_handover(self.db,self.sales,'0','ACCEPT','Fictional acceptance')
        self.assertEqual(self.row(d)['stage'],'DISCOVERY')
        self.assertEqual(len(s.view(self.db,self.sales,self.now)['deals']),1)
        self.assertEqual(s.view(self.db,self.users['sales2'],self.now)['deals'],[])
        for role in ('sales2','exec','hr','other'):
            with self.assertRaises(PermissionError): self.req(d,self.users[role])
        for role in ('exec','hr'):
            self.assertIsNone(s.view(self.db,self.users[role],self.now))
        with self.assertRaises(PermissionError): q.resolve_handover(self.db,self.sales,'0','ACCEPT','Duplicate')
    def test_migration_existing_accepted_deal(self):
        self.db.execute('DROP TRIGGER sales_accepted_deal')
        d=self.handover();self.assertIsNone(self.row(d))
        self.db.executescript((ROOT/'schema.sql').read_text(encoding='utf-8'));self.assertEqual(self.row(d)['stage'],'DISCOVERY')
        self.db.executescript((ROOT/'schema.sql').read_text(encoding='utf-8'))
        self.assertEqual(self.db.execute('SELECT count(*) FROM sales_deal WHERE id=?',(d,)).fetchone()[0],1)
    def test_requirements_and_revision(self):
        d=self.handover()
        with self.assertRaises(ValueError): self.quote(d)
        question=self.req(d,kind='QUESTION')
        with self.assertRaises(ValueError): self.quote(d)
        req=self.req(d)
        p=self.quote(d);self.assertEqual(self.row(d)['stage'],'PROPOSAL');self.assertEqual(self.quote_state(p),'DRAFT')
        with self.assertRaises(ValueError): self.quote(d)
        self.approve_quote(d,p);self.negotiation(d,p)
        # Amount revisions supersede prior clearance; new approval required.
        revised=self.quote(d,p,'15000')
        self.assertEqual(self.quote_state(p),'SUPERSEDED');self.assertEqual(self.quote_state(revised),'DRAFT');self.assertEqual(self.row(d)['stage'],'PROPOSAL')
        with self.assertRaises(ValueError): self.negotiation(d,p)
        s.archive_requirement(self.db,self.sales,d,req,'Correct requirement',self.now)
        self.assertEqual(self.quote_state(revised),'SUPERSEDED');self.assertEqual(self.row(d)['stage'],'DISCOVERY')
        with self.assertRaises(ValueError): self.quote(d)
        records=s.view(self.db,self.sales,self.now)['deals'][0]['requirements']
        self.assertFalse(next(r for r in records if r['id']==req)['active'])
    def test_quote_gate_return_and_invalid_money(self):
        d=self.handover();self.req(d)
        for value in ('0','-2','1.234','1,200','1e5',12.3,'10000000001.00'):
            with self.assertRaises(ValueError): self.quote(d,amount=value)
        self.assertEqual(s.parse_amount(' 1234.50 '),123450)
        with self.assertRaises(ValueError):self.quote(d,valid=w.day(self.now-86400))
        p=self.quote(d)
        with self.assertRaises(PermissionError):s.proposal_transition(self.db,self.ceo,d,p,'APPROVE','Not submitted',True,self.now)
        with self.assertRaises(PermissionError):s.proposal_transition(self.db,self.sales,d,p,'SUBMIT','Unattested',False,self.now)
        s.proposal_transition(self.db,self.sales,d,p,'SUBMIT','Checked',True,self.now)
        with self.assertRaises(PermissionError):s.proposal_transition(self.db,self.sales,d,p,'APPROVE','Not reviewer',True,self.now)
        with self.assertRaises(ValueError):self.quote(d,p)
        s.proposal_transition(self.db,self.ceo,d,p,'RETURN','Revise scope',False,self.now)
        p2=self.quote(d,p)
        self.approve_quote(d,p2);self.assertEqual(self.quote_state(p2),'APPROVED')
        self.assertEqual(s.view(self.db,self.ceo,self.now)['synthetic']['forecast_minor'],1234567)
        self.assertEqual(s.view(self.db,self.ceo,self.now+3*86400)['synthetic']['forecast_minor'],0)
        with self.assertRaises(ValueError):s.negotiation(self.db,self.sales,d,p2,'Expired','Sample',True,self.now+3*86400)
    def test_meeting_plan_and_history(self):
        d=self.handover();due=w.local_stamp(self.now+3600)
        m=s.meeting_create(self.db,self.sales,d,'DEMO',due,30,'Fictional demo',self.now)
        with self.assertRaises(ValueError):s.meeting_change(self.db,self.sales,d,m,'COMPLETE','Cannot finish future',attested=True,now=self.now)
        with self.assertRaises(ValueError):s.meeting_change(self.db,self.sales,d,m,'RESCHEDULE','Same time',due,now=self.now)
        s.meeting_change(self.db,self.sales,d,m,'RESCHEDULE','Replan',w.local_stamp(self.now+7200),now=self.now)
        s.meeting_change(self.db,self.sales,d,m,'COMPLETE','Fictional completed demo',attested=True,now=self.now+7300)
        deal=s.view(self.db,self.sales,self.now+7300)['deals'][0]
        self.assertEqual(deal['meetings'][0]['state'],'COMPLETED')
        self.assertTrue(any(e['event']=='SALES_MEETING_RESCHEDULE' for e in deal['events']))
    def test_won_closure_manager_review_and_frozen_history(self):
        d,p=self.ready();m=s.meeting_create(self.db,self.sales,d,'DEMO',w.local_stamp(self.now+3600),30,'Internal plan',self.now)
        r=self.won_request(d,p)
        with self.assertRaises(ValueError):self.req(d)
        with self.assertRaises(ValueError):self.won_request(d,p)
        with self.assertRaises(PermissionError):s.review_close(self.db,self.sales,d,r,'APPROVE','Not reviewer',True,self.now)
        with self.assertRaises(PermissionError):s.review_close(self.db,self.ceo,d,r,'APPROVE','Not attested',False,self.now)
        s.review_close(self.db,self.ceo,d,r,'APPROVE','Evidence checked',True,self.now)
        self.assertEqual(self.row(d)['stage'],'WON');self.assertEqual(self.row(d)['closed_amount_minor'],1234567)
        self.assertEqual(self.quote_state(p),'ACCEPTED')
        self.assertEqual(self.db.execute('SELECT state FROM sales_meeting WHERE id=?',(m,)).fetchone()[0],'CANCELLED')
        self.assertEqual(s.view(self.db,self.ceo,self.now)['synthetic']['won_minor'],1234567)
        self.assertEqual(s.view(self.db,self.ceo,self.now)['organisations']['won_minor'],0)
        with self.assertRaises(PermissionError):self.req(d)
        with self.assertRaises(ValueError):q.resolve_handover(self.db,self.ceo,'0','RETURN','Do not reopen')
        # A later opt-out must suppress contact without erasing recorded commercial history.
        q.add_evidence(self.db,self.sales,'0','OPT_OUT','SYNTHETIC','Sample reply','Fictional optout',True)
        self.assertEqual(self.row(d)['stage'],'WON')
        self.assertEqual(s.view(self.db,self.sales,self.now)['deals'],[])
        self.assertEqual(s.view(self.db,self.ceo,self.now)['synthetic']['won_minor'],1234567)
    def test_lost_and_returned_close_requests(self):
        d=self.handover()
        with self.assertRaises(ValueError):self.won_request(d,'')
        r=s.request_close(self.db,self.sales,d,'LOST','','NO_DECISION','Sample reply','Fictional deferred decision',True,self.now)
        s.review_close(self.db,self.ceo,d,r,'RETURN','Clarify reason',now=self.now)
        self.assertEqual(self.row(d)['stage'],'DISCOVERY')
        r2=s.request_close(self.db,self.sales,d,'LOST','','NOT_INTERESTED','Sample reply','Fictional decline',True,self.now)
        s.review_close(self.db,self.users['head'],d,r2,'APPROVE','Reviewed response',True,self.now)
        self.assertEqual(self.row(d)['stage'],'LOST');self.assertEqual(self.row(d)['closed_amount_minor'],0)
        self.assertEqual(s.view(self.db,self.ceo,self.now)['synthetic']['lost'],1)
        identity.set_active(self.db,self.users['hr'],'sales',False)
        self.assertEqual(self.row(d)['stage'],'LOST')
        self.assertEqual(self.db.execute('SELECT status FROM sales_handover WHERE id=?',(d,)).fetchone()[0],'ACCEPTED')
    def test_optout_cancels_open_deal_quote_meeting_and_review(self):
        d,p=self.ready();m=s.meeting_create(self.db,self.sales,d,'DEMO',w.local_stamp(self.now+3600),30,'Internal plan',self.now);r=self.won_request(d,p)
        q.add_evidence(self.db,self.sales,'0','OPT_OUT','SYNTHETIC','Sample reply','Fictional optout',True)
        self.assertEqual(self.row(d)['stage'],'CANCELLED');self.assertEqual(self.quote_state(p),'CANCELLED')
        self.assertEqual(self.db.execute('SELECT state FROM sales_meeting WHERE id=?',(m,)).fetchone()[0],'CANCELLED')
        self.assertEqual(self.db.execute('SELECT state FROM sales_close_request WHERE id=?',(r,)).fetchone()[0],'CANCELLED')
        with self.assertRaises(PermissionError):s.review_close(self.db,self.ceo,d,r,'APPROVE','Should fail',True,self.now)
        self.assertEqual(s.view(self.db,self.ceo,self.now)['synthetic']['forecast_minor'],0)
    def test_return_and_deactivation_cancel_open(self):
        d,p=self.ready()
        q.resolve_handover(self.db,self.sales,'0','RETURN','Needs research')
        self.assertEqual(self.row(d)['stage'],'CANCELLED');self.assertEqual(self.quote_state(p),'CANCELLED')
        d2=self.handover('1');self.req(d2);p2=self.quote(d2)
        identity.set_active(self.db,self.users['hr'],'sales',False)
        self.assertEqual(self.row(d2)['stage'],'CANCELLED');self.assertEqual(self.quote_state(p2),'CANCELLED')
    def test_source_totals_and_staff_scope(self):
        d,p=self.ready('0');r,p2=self.ready('real')
        other=self.handover('1','sales2')
        self.assertEqual(s.view(self.db,self.ceo,self.now)['synthetic']['forecast_minor'],1234567)
        self.assertEqual(s.view(self.db,self.ceo,self.now)['organisations']['forecast_minor'],1234567)
        self.assertEqual({x['id'] for x in s.view(self.db,self.sales,self.now)['deals']},{d,r})
        with self.assertRaises(PermissionError):self.req(other)
        self.assertEqual(s.view(self.db,self.users['other'],self.now)['deals'],[])

    def test_overlapping_meeting_plans(self):
        d=self.handover();d2=self.handover('1')
        m=s.meeting_create(self.db,self.sales,d,'DEMO',w.local_stamp(self.now+3600),30,'First plan',self.now)
        with self.assertRaises(ValueError):s.meeting_create(self.db,self.sales,d2,'DEMO',w.local_stamp(self.now+4200),30,'Overlap',self.now)
        m2=s.meeting_create(self.db,self.sales,d2,'DEMO',w.local_stamp(self.now+5400),30,'Second plan',self.now)
        with self.assertRaises(ValueError):s.meeting_change(self.db,self.sales,d2,m2,'RESCHEDULE','Overlap',w.local_stamp(self.now+4200),now=self.now)
        s.meeting_change(self.db,self.sales,d,m,'CANCEL','Fictional cancellation',now=self.now)
        s.meeting_change(self.db,self.sales,d2,m2,'RESCHEDULE','Freed slot',w.local_stamp(self.now+4200),now=self.now)

    def test_repeat_opportunity_cycle_preserves_won_history_and_requires_fresh_review(self):
        d1,p1=self.ready('0')
        req=self.won_request(d1,p1)
        s.review_close(self.db,self.ceo,d1,req,'APPROVE','First deal won',True,self.now)
        # Default handover still refuses closed opportunity.
        with self.assertRaises(ValueError): q.handover(self.db,self.ceo,'0','sales','Duplicate blocked')
        # Non-manager cannot open a new opportunity cycle.
        with self.assertRaises(PermissionError): q.reopen_for_opportunity(self.db,self.sales,'0','Renewal')
        cid=q.reopen_for_opportunity(self.db,self.ceo,'0','Annual renewal inquiry')
        self.assertTrue(cid)
        # Prior WON deal remains immutable in sales_deal.
        self.assertEqual(self.row(d1)['stage'],'WON')
        self.assertEqual(self.row(d1)['closed_amount_minor'],1234567)
        # Handover requires fresh post-cycle evidence & qualification review.
        with self.assertRaises(ValueError): q.handover(self.db,self.ceo,'0','sales','Missing fresh review')
        refs={k:q.add_evidence(self.db,self.ceo,'0',k,'SYNTHETIC','Renewal ref','Fictional renewal '+k,True) for k in ('FIT','NEED','ENGAGEMENT','PERMISSION')}
        q.review_lead(self.db,self.ceo,'0',refs,'Renewal review')
        d2=q.handover(self.db,self.ceo,'0','sales','Renewal handover')
        self.assertNotEqual(d1,d2)
        q.resolve_handover(self.db,self.sales,'0','ACCEPT','Accepted renewal')
        self.assertEqual(self.row(d2)['stage'],'DISCOVERY')
        # Both deals visible to CEO; won total stays accurate (no double counting).
        summary=s.view(self.db,self.ceo,self.now)['synthetic']
        self.assertEqual(summary['won'],1)
        self.assertEqual(summary['open'],1)
        self.assertEqual(summary['won_minor'],1234567)
