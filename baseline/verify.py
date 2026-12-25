import unittest,json,bisect
from scripts.evaluate_improvements import *
from scipy.stats import fisher_exact
from scripts.mine_pcy_bonferroni_rules import fisher_one_sided_greater

def score(items,verified):
    if not verified or len(items)!=4 or any(sum(i.startswith(prefix) for i in items)!=1 for prefix in ('장소대:','장소중:','구조(기둥벽):','건물규모:')):
        return '정보 부족 · 산정 보류'
    model=json.loads((ROOT/'model_prop.json').read_text(encoding='utf8'))
    vocab={t[0] for t in model['terms'] if len(t)==1}
    if not items<=vocab:return '미지원 분류 · 산정 보류'
    value=model['bias']+sum(c for t,c in zip(model['terms'],model['coef']) if set(t)<=items)
    lo=bisect.bisect_left(model['quantiles'],value-1e-8)
    hi=bisect.bisect_right(model['quantiles'],value+1e-8)
    return f'학습 화재 대비 대형 재산피해 점수 약 {lo}~{hi+1}백분위 (동점 포함)'

example={'장소대:주거','장소중:단독주택','구조(기둥벽):목조','건물규모:저층(1~2)'}
class Tests(unittest.TestCase):
    def test_reference(self):
        read=lambda p:json.loads((ROOT/p).read_text(encoding='utf8'))
        self.assertEqual(read('reference.json'),read('data/validation_report.json'))
    def test_missing(self):
        self.assertIn('보류',score(set(),True))
        self.assertIn('보류',score(example,False))
        self.assertIn('백분위',score(example,True))
    def test_ties(self):
        self.assertAlmostEqual(precision(order(np.ones(4)),np.array([0,1,1,0]),np.ones(4),.1),.5)
    def test_fisher(self):
        self.assertAlmostEqual(fisher_one_sided_greater(7,10,20,100),fisher_exact([[7,3],[13,77]],alternative='greater').pvalue)
    def test_dispatch(self):
        self.assertEqual(clean(dict(basket=example|{'출동도착:7분이상'})),example)
    def test_outputs(self):
        for p in ('2022_2023','2023_2024','2023_2025','2024_2025'):
            d=json.loads((ROOT/f'eval_{p}.json').read_text())
            for t in ['prop','cas']:
                self.assertLessEqual(d[t]['retention']['joint'][0],d[t]['retention']['separate'][0])
                for m in d[t]['metrics'].values():self.assertTrue(0<=m['auc']<=1)
    def test_lsh(self):
        l=json.loads((ROOT/'lsh_eval.json').read_text())
        self.assertEqual(l['fires'],148338)
        self.assertEqual(len(l['4']['rows']),100)
        self.assertAlmostEqual(l['4']['recall'],.99)
if __name__=='__main__':
    print('가상 예시 · 화재가 발생한 사례 내 비교이며 발생확률이 아닙니다.')
    for ok in [True,False]: print(score(example,ok))
    unittest.main()
