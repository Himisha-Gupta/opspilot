from unittest import TestCase
from unittest.mock import patch
import os,tempfile,httpx
from fastapi.testclient import TestClient
import app

class Copilot(TestCase):
    def setUp(self):
        import gemini
        gemini.until=0
        gemini.cache.clear()
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        app.DB=d.name+'/demo.db'
        app.KEY='manager-secret'
        app.init()
        self.client=TestClient(app.app)
        env=patch.dict(os.environ,ENABLE_GEMINI='1',GEMINI_API_KEY='dummy-test-key')
        env.start()
        self.addCleanup(env.stop)
        mock=patch('gemini.httpx.post')
        self.post=mock.start()
        self.addCleanup(mock.stop)
    def ask(self,question,**extra):
        return self.client.post('/ask',json=dict(question=question,scenario={},**extra)).json()
    def test_compare(self):
        self.post.return_value=httpx.Response(200,json={'steps':[{'type':'model_output','content':[{'type':'text','text':'Test explanation'}]}]})
        p=self.ask('Compare Atlas and Orion')
        self.assertEqual(p['answer'],'Test explanation')
        self.assertEqual([a['scenario']['supplier'] for a in p['comparison']],['Atlas','Orion'])
        body=str(self.post.call_args.kwargs['json'])
        for value in ['manager-secret','dummy-test-key',p['token'],'history']:
            self.assertNotIn(value,body)
        self.assertFalse(p['history'])
    def test_quota(self):
        self.post.return_value=httpx.Response(429)
        p=self.ask('Compare saved scenarios',saved=[dict(days=7),dict(days=13)])
        self.assertIn('quota',p['mode'])
        self.assertIn('13d',p['answer'])
    def test_off(self):
        os.environ['GEMINI_API_KEY']=''
        self.assertIn('off',self.ask('Orion 8 days 20%')['mode'])
        self.post.assert_not_called()
    def test_timeout(self):
        self.post.side_effect=httpx.ReadTimeout('test')
        self.assertIn('unavailable',self.ask('Summarize')['mode'])
    def test_cache_and_invalidation(self):
        self.post.return_value=httpx.Response(200,json={'output_text':'OK'})
        self.ask('Summary')
        self.assertIn('cached',self.ask('Summary')['mode'])
        self.ask('Summary',saved=[dict(days=4)])
        self.assertEqual(self.post.call_count,2)
    def test_pause(self):
        self.post.return_value=httpx.Response(429,headers={'retry-after':'11129'})
        self.ask('summary')
        self.assertIn('paused',self.ask('compare both')['mode'])
        self.post.assert_called_once()
    def test_offline(self):
        os.environ['ENABLE_GEMINI']='0'
        self.assertIn('residual',self.ask('Compare Atlas and Orion')['answer'])
        self.assertIn('exposure',self.ask('Orion 20 days')['answer'])
        self.post.assert_not_called()
    def test_busy(self):
        import gemini
        with gemini.gate:
            self.assertIn('already running',self.ask('summary')['mode'])
        self.post.assert_not_called()
    def test_november_reference(self):
        # Historical scalar from the local 2017 Olist import.
        os.environ['ENABLE_GEMINI']='0'
        from contextlib import closing
        with closing(app.connect()) as db, db:
            db.execute('update inventory set daily=round(daily*2.052223746872225)')
        result=self.ask('Compare Atlas and Orion')
        self.assertEqual([x['after'] for x in result['comparison']],[135541,180989])
        self.assertIn('$45,448',result['answer'])
        self.post.assert_not_called()
