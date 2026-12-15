import unittest,tempfile
from fastapi.testclient import TestClient
import app
class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        app.DB=self.temp.name+'/test.db'
        app.KEY='test'
        app.init()
        self.c=TestClient(app.app)
        self.p=self.c.post('/simulate',json={}).json()
    def commit(self,key='test'):
        return self.c.post('/approve?token='+self.p['token'],json={},headers={'X-Approval-Key':key})
    def test_auth(self):
        self.assertEqual(self.commit('bad').status_code,403)
        app.KEY=''
        self.assertEqual(self.commit('').status_code,403)
    def test_atomic(self):
        r=self.commit().json()
        self.assertEqual(len(r['history']),1)
        self.assertEqual(r['before'],self.p['after'])
        for sku in {x['sku'] for x in r['items']}:
            total=lambda p:sum(x['stock'] for x in p['items'] if x['sku']==sku)
            self.assertEqual(total(r),total(self.p))
        self.assertEqual(self.commit().status_code,409)
    def test_invalid(self):
        self.assertEqual(self.c.post('/simulate',json={'days':31}).status_code,422)
    def test_question(self):
        q=self.c.post('/ask',json={'scenario':{},'question':'Orion 8 days 20%'}).json()
        self.assertEqual(q['scenario'],dict(supplier='Orion',days=8,surge=20))
    def test_cost(self):
        self.assertGreater(self.p['net'],0)
        self.assertEqual(self.p['net'],self.p['before']-self.p['after']-self.p['freight'])
