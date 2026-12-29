"""Regression checks for the GIS-code scope sensitivity, without raw data."""
import json
import unittest
from project_paths import RESULTS
from analysis.evaluate_gis_scope import numeric_categories,code_compatible
from web.live_map import attrs

class GISScopeTest(unittest.TestCase):
    def test_real_parser_support(self):
        use,wall=numeric_categories()
        self.assertEqual(len(use),9)
        self.assertEqual(len(wall),6)
        self.assertNotIn('음식점',use)
        self.assertNotIn('샌드위치패널조',wall)
        self.assertEqual(attrs({'usability':'일반음식점','strct_cd':'샌드위치패널조','grnd_flr':'1'}),
                         ['음식점','샌드위치패널조',1])
        self.assertEqual(attrs({'usability':'14200','strct_cd':'31','grnd_flr':'2'}),
                         ['일반업무','철골조',2])
        self.assertTrue(code_compatible(('장소중:공장시설','구조(기둥벽):철골조'),use,wall))
        self.assertFalse(code_compatible(('장소중:음식점','구조(기둥벽):철골조'),use,wall))
        self.assertFalse(code_compatible(('장소중:공장시설','구조(기둥벽):샌드위치패널조'),use,wall))
    def test_stored_results_and_denominators(self):
        r=json.loads((RESULTS/'gis-scope-evaluation.json').read_text(encoding='utf8'))
        c=r['counts']
        self.assertEqual(r['train_n'],99473)
        self.assertEqual(r['test_n'],48865)
        self.assertEqual(r['cutoff_thousand_krw'],35492)
        self.assertEqual(c['broad'],32372)
        self.assertEqual(c['numeric_code_proxy'],26730)
        self.assertEqual(c['excluded'],5642)
        self.assertEqual(c['broad']-c['numeric_code_proxy'],c['excluded'])
        self.assertEqual(c['unsupported_numeric_use']+c['unsupported_numeric_wall']-c['both'],c['excluded'])
        saved=json.loads((RESULTS/'evaluation.json').read_text(encoding='utf8'))
        # Both analyses use the same training data and eligible population,
        # including the models not selected for the map.
        for target in ('prop','cas'):
            for model in ('single','pairs'):
                self.assertAlmostEqual(r['targets'][target]['broad'][model]['auc'],
                                       saved[target]['eligible'][model]['auc'],places=6)
        for target,model in [('prop','pairs'),('cas','single')]:
            broad=r['targets'][target]['broad']
            narrow=r['targets'][target]['numeric_code_proxy']
            self.assertEqual(broad['positive'],saved[target]['eligible']['positive'])
            self.assertAlmostEqual(broad[model]['precision_at_10pct'],saved[target]['eligible'][model]['10'],places=5)
            self.assertLess(narrow[model]['auc'],broad[model]['auc'])
        self.assertAlmostEqual(r['targets']['prop']['numeric_code_proxy']['pairs']['auc'],.7530494893,places=6)
        self.assertAlmostEqual(r['targets']['cas']['numeric_code_proxy']['single']['auc'],.5809982070,places=6)

if __name__=='__main__':unittest.main()
