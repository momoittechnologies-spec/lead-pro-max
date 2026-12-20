import unittest
from datetime import date
from office import connect,seed
import identity

class Identity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db=connect(':memory:');seed(cls.db)
        cls.db.execute("INSERT INTO workspace VALUES('other','Other')")
        for ws,user,role in [('demo','ceo','CEO'),('demo','hr1','HR'),('demo','exec1','EXECUTIVE'),('demo','exec2','EXECUTIVE'),('other','other','EXECUTIVE')]:
            with cls.db: identity.add_member(cls.db,ws,user,user,role,'sample-password-123')
    @classmethod
    def tearDownClass(cls): cls.db.close()
    def setUp(self):
        with self.db:
            self.db.execute('DELETE FROM assignment')
            self.db.execute('DELETE FROM activity')
            self.db.execute('UPDATE member SET active=1')
            self.db.execute("UPDATE lead SET stage='RESEARCH', permission='UNKNOWN'")
    def user(self,name):
        return self.db.execute('SELECT * FROM member WHERE username=?',(name,)).fetchone()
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
