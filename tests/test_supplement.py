import unittest
from collections import Counter
from web import agent,live_map
from tests.test_service import request
import json

class Supplement(unittest.TestCase):
    def test_annual_counts_and_intervals(self):
        report=agent.read('supplement.json')
        for target in ('prop','cas'):
            for year,metrics in report['years'].items():
                data=[p[target]['years'][year] for p in report['profiles']]
                self.assertEqual(sum(n for n,h in data),metrics[target]['n'])
                self.assertEqual(sum(h for n,h in data),metrics[target]['positive'])
                self.assertTrue(all(0<=h<=n for n,h in data))
                lo,hi=metrics[target]['ci95']
                self.assertTrue(0<=lo<=metrics[target]['auc']<=hi<=1)
            self.assertEqual(sum(d[target]['n'] for d in report['years'].values()),report['evaluation_n'])
            self.assertEqual(sum(d[target]['positive'] for d in report['years'].values()),report['evaluation'][target]['positive'])

    def test_small_group_caution(self):
        attrs=['숙박시설','벽돌조',2]
        for target in ('prop','cas'):
            note=agent.lookup(attrs,target)['validation']
            self.assertIn('2024년 화재 5건',note)
            self.assertIn('2025년 화재 8건',note)
            self.assertIn('30건 미만',note)
            self.assertIn('안전을 의미하지 않습니다',note)
            self.assertIn(note,agent.evidence(attrs,target,'profile')[0])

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

    def test_confirmed_use_and_spelling_mappings(self):
        from analysis.train_supplement import group
        for code,want in [('14200','일반업무'),('10000','교육시설'),('10004','교육시설')]:
            self.assertEqual(live_map.attrs({'usability':code})[0],want)
        for wall in ('블럭조','블록조'):
            self.assertEqual(live_map.attrs({'strct_cd':wall})[1],'블록조')
            self.assertEqual(group({'FCLT_PLC_MCLSF_NM':'단독주택','FCLT_PLC_LCLSF_NM':'주거','BLDG_STRCTR_NM':wall,'GRND_NOFL':'1'}),('단독주택','블록조',1))
        for raw in ('시멘트벽돌조','시멘트블럭조','치장벽돌조'):
            self.assertEqual(live_map.attrs({'strct_cd':raw})[1],'')
            self.assertEqual(group({'FCLT_PLC_MCLSF_NM':'단독주택','FCLT_PLC_LCLSF_NM':'주거','BLDG_STRCTR_NM':raw,'GRND_NOFL':'1'})[1],'')
    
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
