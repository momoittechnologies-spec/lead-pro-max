import sqlite3, unittest
from datetime import date
from office import connect,seed
import identity

class Identity(unittest.TestCase):
    def setUp(self):
        self.db=connect(':memory:'); self.addCleanup(self.db.close); seed(self.db)
        with self.db:
            self.db.execute("INSERT INTO workspace VALUES('other','Other')")
            for ws,user,role in [('demo','ceo','CEO'),('demo','hr1','HR'),('demo','hr2','HR'),('demo','exec1','EXECUTIVE'),('demo','exec2','EXECUTIVE'),('other','other','EXECUTIVE')]:
                identity.add_member(self.db,ws,user,user,role,'sample-password-123')
    def user(self,name):
        return self.db.execute('SELECT * FROM member WHERE username=?',(name,)).fetchone()
    def test_hr_cannot_deactivate_hr_and_audit_immutable(self):
        hr1=self.user('hr1'); hr2=self.user('hr2'); ceo=self.user('ceo')
        with self.assertRaises(PermissionError):
            identity.set_active(self.db,hr1,hr2['id'],False)
        with self.assertRaises(PermissionError):
            identity.set_active(self.db,hr1,hr1['id'],False)
        identity.set_active(self.db,ceo,hr2['id'],False)
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute('DELETE FROM activity')
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("UPDATE activity SET detail='tampered'")
    def test_password_change_reset_and_limiter(self):
        t1=identity.login(self.db,'exec1','sample-password-123')
        t2=identity.login(self.db,'exec1','sample-password-123')
        u=identity.authenticate(self.db,t1)
        identity.change_password(self.db,u,t1,'sample-password-123','new-password-4567')
        self.assertIsNotNone(identity.authenticate(self.db,t1))
        self.assertIsNone(identity.authenticate(self.db,t2))
        ceo=self.user('ceo')
        identity.reset_password(self.db,ceo,u['id'],'reset-password-7890')
        self.assertIsNone(identity.authenticate(self.db,t1))
        t3=identity.login(self.db,'exec1','reset-password-7890')
        self.assertEqual(identity.authenticate(self.db,t3)['must_change_password'],1)
        lim=identity.LoginLimiter()
        self.assertGreater(lim.fail('exec1',now=10),0)
        self.assertGreater(lim.wait_seconds('exec1',now=10.5),0)
        self.assertEqual(lim.wait_seconds('exec2',now=10.5),0)
        lim.succeed('exec1')
        self.assertEqual(lim.wait_seconds('exec1',now=10.5),0)
    def test_blocked_matches_advisory(self):
        with self.db:
            self.db.execute("UPDATE lead SET permission='BLOCKED' WHERE id='0'")
        self.assertEqual(identity.blocked_matches(self.db,'demo','lakeview-clinic'),['Lakeview Clinic'])
    def test_login_and_disable(self):
        self.assertIsNone(identity.login(self.db,'exec1','wrong'))
        token=identity.login(self.db,'exec1','sample-password-123')
        self.assertIsNotNone(identity.authenticate(self.db,token))
        identity.set_active(self.db,self.user('ceo'),self.user('exec1')['id'],False)
        self.assertIsNone(identity.authenticate(self.db,token))
    def test_visibility(self):
        self.assertEqual(identity.board(self.db,self.user('hr1')),[])
        self.assertEqual(identity.board(self.db,self.user('exec1')),[])
        self.assertEqual(len(identity.board(self.db,self.user('ceo'))),3)
        self.assertEqual(identity.board(self.db,self.user('other')),[])
    def test_assignment_scope(self):
        ceo=self.user('ceo'); who=self.user('exec1')
        identity.assign(self.db,ceo,'0',who['id'],date.today().isoformat(),'Research appointment workflow')
        self.assertEqual(len(identity.board(self.db,who)),1)
        self.assertEqual(identity.board(self.db,self.user('exec2')),[])
        with self.assertRaises(ValueError): identity.assign(self.db,ceo,'0',self.user('other')['id'],date.today().isoformat(),'Cross-tenant')
        with self.assertRaises(PermissionError): identity.assign(self.db,who,'1',who['id'],date.today().isoformat(),'Not manager')
        identity.review(self.db,who,'0','Evidence pending','REVIEW')
        self.assertEqual(identity.board(self.db,who)[0]['stage'],'REVIEW')
        with self.assertRaises(PermissionError): identity.review(self.db,who,'1','Not assigned','REVIEW')
        with self.assertRaises(ValueError): identity.review(self.db,who,'0','Not approved','HANDOVER')
    def test_block_and_requeue(self):
        ceo=self.user('ceo'); who=self.user('exec1')
        self.db.execute("UPDATE lead SET permission='BLOCKED' WHERE id='0'")
        with self.assertRaises(ValueError): identity.assign(self.db,ceo,'0',who['id'],date.today().isoformat(),'Blocked')
        identity.assign(self.db,ceo,'1',who['id'],date.today().isoformat(),'Allowed research')
        identity.set_active(self.db,ceo,who['id'],False)
        self.assertEqual(identity.board(self.db,who),[])
        self.assertEqual(self.db.execute('SELECT count(*) FROM assignment').fetchone()[0],0)
