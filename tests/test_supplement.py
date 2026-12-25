import unittest
from collections import Counter
from web import agent,live_map
from tests.test_service import request
import json

class Supplement(unittest.TestCase):
    def test_frozen_map_replay(self):
        data=agent.read('jochiwon-codes.json')
        totals=Counter()
        for u,w,h,n in data['groups']:
            a=live_map.attrs(dict(usability=u,strct_cd=w,grnd_flr=h))
            for t in ('prop','cas'):
                x=agent.lookup(a,t)
                totals[t,'held' if 'reason' in x else 'extra' if x.get('supplement') else 'original']+=n
        for t in ('prop','cas'):
            self.assertEqual([totals[t,k] for k in ('original','extra','held')],[146,47,745])
        self.assertEqual(sum(totals.values()),2*data['total'])

    def test_keep_ambiguous_classes_unmapped(self):
        for use in ['03000','04000','14000','08000','20000']:
            self.assertEqual(live_map.attrs({'usability':use})[0],'')
        for wall in ['32','19','33']:
            self.assertEqual(live_map.attrs({'strct_cd':wall})[1],'')

    def test_separate_profiles(self):
        self.assertEqual(len(agent.SUPPLEMENT),24)
        for a,p in agent.SUPPLEMENT.items():
            self.assertGreaterEqual(p['n'],30)
            for t in ('prop','cas'):
                x=agent.lookup(a,t)
                self.assertTrue(x['supplement'])
                self.assertTrue(0<=x['rank']<=100)
                self.assertTrue(0<=x['hits']<=x['n'])
                self.assertFalse(x['rules'] or x['similar'])
                self.assertIn('확장 모형',agent.evidence(a,t,'profile')[0])

    def test_http_new_class_and_overlap(self):
        a=['공동주택','철골철근콘크리트조',8]
        code,body=request('/ask',dict(source='custom',attrs=a,question='철골철근콘크리트조 순위',target='prop'))
        self.assertEqual(code,200)
        self.assertIn('확장 모형',json.loads(body)['lines'][0])
        self.assertEqual(agent.answer(a,'prop','철근콘크리트조 순위')['tools'],[])
        self.assertIn('reason',agent.lookup(['숙박시설','벽돌조',4],'prop'))
