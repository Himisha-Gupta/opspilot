import unittest
from historical import replay

class History(unittest.TestCase):
    def setUp(self):
        self.d={f'2018-0{i}':[('A','x',100,10,str(i),False)] for i in range(1,5)}
        self.d['2018-03'].append(('B','x',80,15,'q',False))
        self.d['2018-04']=[('A','x',123,5,'a',True),('A','y',200,12,'a',True),('C','y',25,5,'b',False)]
    def scores(self):
        return replay(self.d,{}, {},'2018-04')
    def test_prior_only(self):
        rows=self.scores()
        self.assertEqual([r['seller'] for r in rows],['A','B'])
        self.assertEqual(rows[0]['matched'],1)
        self.assertEqual(rows[0]['matched_value'],1.23)
        self.assertEqual(rows[1]['items'],0)
    def test_order_dedup(self):
        r=self.scores()[0]
        self.assertEqual((r['orders'],r['late'],r['value'],r['freight']),(1,1,3.23,.17))
    def test_forecast(self):
        a,b=self.scores()
        self.assertEqual(a['mean_error'],1)
        self.assertAlmostEqual(b['mean_error'],1/3)
        self.assertEqual(b['last_error'],1)
