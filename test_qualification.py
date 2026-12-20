import unittest
from datetime import date
from office import connect,seed
import identity,qualification as q

class Qualification(unittest.TestCase):
    def setUp(self):
        self.db=connect(':memory:'); self.addCleanup(self.db.close);seed(self.db)
        self.users={}
        with self.db:
            self.db.execute("INSERT INTO workspace VALUES('other','Other')")
            for ws,role,name in [('demo','CEO','ceo'),('demo','HEAD','head'),('demo','HR','hr'),('demo','EXECUTIVE','exec'),('demo','SALES','sales'),('demo','SALES','sales2'),('other','CEO','other')]:
                self.db.execute('INSERT INTO member(workspace,id,username,name,role,salt,password_hash) VALUES(?,?,?,?,?,?,?)',(ws,name,name,name,role,'unused','unused'))
                self.users[name]={'workspace':ws,'id':name,'role':role}
            self.db.execute("INSERT INTO lead(workspace,id,name,source) VALUES('demo','real','Organisation test fixture','Wikidata')")
        self.ceo=self.users['ceo']
    def evidence(self,signal,lead='0',origin='SYNTHETIC',user=None,source='Fictional source',excerpt='Fictional test evidence'):
        return q.add_evidence(self.db,user or self.ceo,lead,signal,origin,source,excerpt,True)
    def status(self,lead='0'):
        return q.view(self.db,self.ceo,identity.board(self.db,self.ceo))['items'][lead]['status']
    def qualify(self,signals,lead='0'):
        refs={sig:self.evidence(sig,lead) for sig in signals}
        score=q.review_lead(self.db,self.ceo,lead,refs,'Synthetic review')
        return refs,score
    def ready(self,lead='0'):
        refs,score=self.qualify(['FIT','NEED','ENGAGEMENT','PERMISSION'],lead)
        self.assertEqual(score,75);self.assertEqual(self.status(lead),'READY_FOR_HANDOVER')
        return refs
    def test_observed_gap_is_not_requirement(self):
        _,score=self.qualify(['FIT','OBSERVED_GAP'])
        self.assertEqual(score,20);self.assertEqual(self.status(),'OBSERVED_GAP')
        with self.assertRaises(ValueError): q.handover(self.db,self.ceo,'0','sales','Not ready')
    def test_score_does_not_override_permission_or_engagement(self):
        _,score=self.qualify(['FIT','NEED','AUTHORITY','BUDGET','TIMELINE'])
        self.assertEqual(score,75);self.assertEqual(self.status(),'CONFIRMED_REQUIREMENT')
        with self.assertRaises(ValueError): q.handover(self.db,self.ceo,'0','sales','Not ready')
    def test_public_website_cannot_confirm_intent(self):
        self.evidence('OBSERVED_GAP','real','PUBLIC_WEBSITE',source='https://example.org/about',excerpt='Redacted site observation')
        with self.assertRaises(ValueError): self.evidence('NEED','real','PUBLIC_WEBSITE',source='https://example.org/about')
        with self.assertRaises(ValueError): self.evidence('PERMISSION','real','RESEARCH_NOTE')
        with self.assertRaises(ValueError): self.evidence('FIT','real','SYNTHETIC')
        with self.assertRaises(ValueError): self.evidence('FIT','0','PUBLIC_WEBSITE',source='https://example.org')
        with self.assertRaises(ValueError): q.add_evidence(self.db,self.ceo,'real','FIT','PUBLIC_WEBSITE','https://example.org','No declaration',False)
    def test_evidence_scope_and_role(self):
        eid=self.evidence('FIT','1')
        with self.assertRaises(ValueError): q.review_lead(self.db,self.ceo,'0',{'FIT':eid},'Wrong lead')
        with self.assertRaises(ValueError): q.review_lead(self.db,self.ceo,'1',{'NEED':eid},'Wrong signal')
        with self.assertRaises(PermissionError): self.evidence('FIT',user=self.users['hr'])
        with self.assertRaises(PermissionError): self.evidence('FIT',user=self.users['other'])
        with self.assertRaises(PermissionError): self.evidence('FIT',user=self.users['exec'])
        identity.assign(self.db,self.ceo,'0','exec',date.today().isoformat(),'Research')
        self.evidence('FIT',user=self.users['exec'])
        with self.assertRaises(PermissionError): q.review_lead(self.db,self.users['exec'],'0',{},'Not manager')
    def test_handover_accept_return_and_visibility(self):
        refs=self.ready()
        q.handover(self.db,self.ceo,'0','sales','Synthetic sales discussion')
        self.assertEqual(self.status(),'HANDOVER_PENDING')
        self.assertEqual([l['id'] for l in identity.board(self.db,self.users['sales'])],['0'])
        self.assertEqual(identity.board(self.db,self.users['sales2']),[])
        with self.assertRaises(PermissionError): q.resolve_handover(self.db,self.users['sales2'],'0','ACCEPT','Wrong closer')
        with self.assertRaises(ValueError): identity.assign(self.db,self.ceo,'0','exec',date.today().isoformat(),'Not allowed')
        with self.assertRaises(PermissionError): identity.review(self.db,self.ceo,'0','Not allowed','RESEARCH')
        with self.assertRaises(ValueError): q.handover(self.db,self.ceo,'0','sales2','Duplicate')
        q.resolve_handover(self.db,self.users['sales'],'0','ACCEPT','Prepare internal quote')
        self.assertEqual(self.status(),'HANDOVER_ACCEPTED')
        q.resolve_handover(self.db,self.users['sales'],'0','RETURN','Clarify requirements')
        self.assertEqual(identity.board(self.db,self.users['sales']),[])
        self.assertEqual(self.status(),'REVIEW_REQUIRED')
        q.review_lead(self.db,self.ceo,'0',refs,'Reviewed after return');self.assertEqual(self.status(),'READY_FOR_HANDOVER')
    def test_opt_out_cancels_handover_and_is_sticky(self):
        refs=self.ready();q.handover(self.db,self.ceo,'0','sales','Synthetic handover')
        self.evidence('OPT_OUT',user=self.users['sales'],excerpt='Fictional prospect asks to stop all marketing')
        self.assertEqual(self.status(),'DO_NOT_CONTACT')
        self.assertEqual(identity.board(self.db,self.users['sales']),[])
        self.assertEqual(self.db.execute('SELECT status FROM sales_handover').fetchone()[0],'CANCELLED')
        with self.assertRaises(ValueError): q.review_lead(self.db,self.ceo,'0',refs,'Cannot override')
        with self.assertRaises(ValueError): identity.assign(self.db,self.ceo,'0','exec',date.today().isoformat(),'Cannot override')
        with self.assertRaises(ValueError): q.handover(self.db,self.ceo,'0','sales','Cannot override')
    def test_policy_change_and_new_evidence_invalidate_readiness(self):
        refs=self.ready()
        q.save_policy(self.db,self.ceo,q.DEFAULT_WEIGHTS.copy(),76)
        self.assertEqual(self.status(),'REVIEW_REQUIRED')
        q.review_lead(self.db,self.ceo,'0',refs,'Below threshold')
        self.assertEqual(self.status(),'CONFIRMED_REQUIREMENT')
        q.save_policy(self.db,self.ceo,q.DEFAULT_WEIGHTS.copy(),75)
        q.review_lead(self.db,self.ceo,'0',refs,'Reviewed')
        self.assertEqual(self.status(),'READY_FOR_HANDOVER')
        self.evidence('TIMELINE')
        self.assertEqual(self.status(),'REVIEW_REQUIRED')
        with self.assertRaises(ValueError): q.save_policy(self.db,self.ceo,{'FIT':100},75)
        with self.assertRaises(PermissionError): q.save_policy(self.db,self.users['exec'],q.DEFAULT_WEIGHTS,75)
    def test_deactivate_sales_closer_returns_handover(self):
        self.ready();q.handover(self.db,self.ceo,'0','sales','Synthetic handover')
        identity.set_active(self.db,self.users['hr'],'sales',False)
        self.assertEqual(self.status(),'REVIEW_REQUIRED')
        self.assertEqual(identity.board(self.db,self.users['sales']),[])
        self.assertEqual(self.db.execute('SELECT status FROM sales_handover').fetchone()[0],'RETURNED')
    def test_qualification_view_respects_scope(self):
        self.ready();self.evidence('FIT','1')
        identity.assign(self.db,self.ceo,'1','exec',date.today().isoformat(),'Sample')
        data=q.view(self.db,self.users['exec'],identity.board(self.db,self.users['exec']))
        self.assertEqual(set(data['items']),{'1'})
        self.assertEqual(q.view(self.db,self.users['hr'],[])['items'],{})
        self.assertIsNone(q.view(self.db,self.users['hr'],[])['policy'])
