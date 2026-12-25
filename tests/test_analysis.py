from project_paths import RESULTS
import unittest,json
from collections import Counter
from analysis.analyze import ROOT,compare,test_pair,discover

class TestStudy(unittest.TestCase):
    def test_missing_is_not_absence(self):
        a,b='건물규모:저층','장소대:주거'
        c=Counter({((a,b),True):3,((a,),False):10,((a,'장소대:산업시설'),False):5,
                   (('건물규모:고층',b),True):4})
        self.assertEqual(compare(c,a,b)['groups'],[[3,3],[5,0],[4,4]])
    def test_both_controls_required(self):
        self.assertGreater(test_pair([[100,50],[100,0],[100,50]]),.05)
        self.assertEqual(test_pair([[100,50],[100,0],[0,0]]),1.)
    def test_results(self):
        d=json.loads((RESULTS/'results.json').read_text(encoding='utf8'))
        self.assertEqual((d['train'],d['test'],d['pairs']),(99473,48865,72))
        for t,expected in [('prop',[4,4,4]),('cas',[1,0,0])]:
            rules=d['targets'][t]
            self.assertEqual(len(rules),72)
            self.assertEqual([sum(r[k] for r in rules) for k in ['selected','replicated','stable']],expected)
            for r in rules:
                for i in range(3):
                    for j in range(2):
                        self.assertEqual(r['test']['groups'][i][j],sum(r[y]['groups'][i][j] for y in ['2024','2025']))
    def test_view(self):
        page=(ROOT/'patterns.html').read_text(encoding='utf8')
        self.assertEqual(page.count('<details'),5)
        self.assertIn('1,097 / 4,035',page)
