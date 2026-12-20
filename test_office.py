import unittest
from office import connect,seed,claim,complete

class Queue(unittest.TestCase):
    def setUp(self):
        self.db=connect(':memory:')
        self.addCleanup(self.db.close)
        seed(self.db)
    def test_seed(self):
        seed(self.db)
        self.assertEqual(self.db.execute("SELECT count(*) FROM job").fetchone()[0],3)
    def test_scope(self):
        self.assertIsNone(claim(self.db,'other',0))
        token=claim(self.db,'demo',0)['token']
        self.assertFalse(complete(self.db,'other',token,'no',1))
    def test_retry(self):
        old=claim(self.db,'demo',0)
        self.assertNotEqual(claim(self.db,'demo',1)['lead'],old['lead'])
        self.assertFalse(complete(self.db,'demo',old['token'],'late',300))
        new=claim(self.db,'demo',300)
        self.assertEqual(old['lead'],new['lead'])
        self.assertFalse(complete(self.db,'demo',old['token'],'late',301))
        self.assertTrue(complete(self.db,'demo',new['token'],'ok',301))
        self.assertFalse(complete(self.db,'demo',new['token'],'again',302))
