"""Authenticated HTTP integration test; no external calls or real accounts."""
import json, tempfile, threading, unittest
from http.server import HTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from office import Handler, connect, seed
import identity, research, worker

class ResearchHTTP(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.path=t.name+'/test.sqlite'
        db=connect(self.path);seed(db);research.ensure_profile(db,'demo')
        with db:
            identity.add_member(db,'demo','ceo','Test CEO','CEO','test-password-123')
            identity.add_member(db,'demo','hr1','Test HR','HR','test-password-123')
            identity.add_member(db,'demo','sales1','Test Sales','SALES','test-password-123')
        db.close()
        server=HTTPServer(('127.0.0.1',0),Handler);self.server=server
        def run():
            server.db=connect(self.path);server.serve_forever();server.db.close()
        thread=threading.Thread(target=run);thread.start()
        def close(): server.shutdown();thread.join();server.server_close()
        self.addCleanup(close)
    def req(self,path,data=None,cookie='',csrf=''):
        h={'Host':'127.0.0.1:8765','Cookie':cookie,'X-CSRF':csrf,'Origin':'http://127.0.0.1:8765','Content-Type':'application/json'}
        r=Request('http://127.0.0.1:'+str(self.server.server_port)+path,
                  data=None if data is None else json.dumps(data).encode(),headers=h)
        try:
            with urlopen(r,timeout=5) as x: return x.status,x.headers,x.read()
        except HTTPError as x: return x.code,x.headers,x.read()
    def login(self,user):
        status,headers,_=self.req('/api/login',{'username':user,'password':'test-password-123'})
        self.assertEqual(status,200)
        cookie=headers['Set-Cookie'].split(';')[0]
        status,_,data=self.req('/api/office',cookie=cookie)
        self.assertEqual(status,200)
        return cookie,json.loads(data)['user']['csrf'],json.loads(data)
    def test_portal_research_workflow(self):
        self.assertEqual(self.req('/api/office')[0],401)
        c,csrf,office=self.login('ceo')
        self.assertEqual(office['research']['profile']['company'],'MOMO IT TECHNOLOGIES')
        profile={'company':'MOMO','services':'Custom software\nERP','ideal_client':'Hospitals in Andhra Pradesh'}
        self.assertEqual(self.req('/api/profile',profile,c,csrf)[0],200)
        camp={'title':'Test campaign','sector':'HEALTHCARE','source':'WIKIDATA','limit_count':10,'approve_public_source':False}
        self.assertEqual(self.req('/api/campaign',camp,c,csrf)[0],403)
        camp['source']='DEMO'
        self.assertEqual(self.req('/api/campaign',camp,c)[0],403)
        self.assertEqual(self.req('/api/campaign',camp,c,csrf)[0],200)
        self.assertEqual(self.req('/api/campaign',camp,c,csrf)[0],400)
        db=connect(self.path)
        try:
            for _ in range(3): worker.step(db,'demo','demo')
        finally: db.close()
        status,_,data=self.req('/api/office',cookie=c);self.assertEqual(status,200)
        data=json.loads(data)
        self.assertEqual(data['research']['campaigns'][0]['analysed'],2)
        self.assertEqual(data['reports']['demo:clinic-a']['report']['sales_readiness'],'UNKNOWN')
        self.assertEqual(self.req('/api/logout',{},c,csrf)[0],200)
        self.assertEqual(self.req('/api/office',cookie=c)[0],401)
        h,hcsrf,hr=self.login('hr1')
        self.assertIsNone(hr['research']);self.assertEqual(hr['reports'],{})
        self.assertEqual(self.req('/api/campaign',camp,h,hcsrf)[0],403)

    def test_qualification_handover_http(self):
        c,csrf,_=self.login('ceo')
        # Find scoped sales member ID in the manager's response.
        _,_,raw=self.req('/api/office',cookie=c)
        sales_id=next(m['id'] for m in json.loads(raw)['team'] if m['username']=='sales1')
        refs={}
        for signal in ('FIT','NEED','ENGAGEMENT','PERMISSION'):
            payload={'lead':'0','signal':signal,'origin':'SYNTHETIC','source_ref':'Fictional case file','excerpt':'Synthetic evidence for '+signal,'attested':True}
            self.assertEqual(self.req('/api/evidence',payload,c,csrf)[0],200)
        _,_,raw=self.req('/api/office',cookie=c)
        for ev in json.loads(raw)['qualification']['items']['0']['evidence']:
            refs[ev['signal']]=ev['id']
        payload={'lead':'0','references':refs,'note':'Reviewed synthetic example'}
        self.assertEqual(self.req('/api/qualify',payload,c)[0],403)
        self.assertEqual(self.req('/api/qualify',payload,c,csrf)[0],200)
        _,_,raw=self.req('/api/office',cookie=c)
        self.assertEqual(json.loads(raw)['qualification']['items']['0']['status'],'READY_FOR_HANDOVER')
        self.assertEqual(self.req('/api/handover',{'lead':'0','sales_id':sales_id,'note':'Synthetic handover'},c,csrf)[0],200)
        s,sc,office=self.login('sales1')
        self.assertEqual([l['id'] for l in office['leads']],['0'])
        self.assertEqual(self.req('/api/handover-resolve',{'lead':'0','action':'ACCEPT','note':'Accepted internally'},s,sc)[0],200)
        self.assertEqual(self.req('/api/evidence',{'lead':'0','signal':'OPT_OUT','origin':'SYNTHETIC','source_ref':'Fictional reply','excerpt':'Do not contact','attested':True},s,sc)[0],200)
        _,_,raw=self.req('/api/office',cookie=s);self.assertEqual(json.loads(raw)['leads'],[])
        _,_,raw=self.req('/api/office',cookie=c);self.assertEqual(json.loads(raw)['qualification']['items']['0']['status'],'DO_NOT_CONTACT')
        self.assertEqual(self.req('/api/handover',{'lead':'0','sales_id':sales_id,'note':'Not allowed'},c,csrf)[0],400)
