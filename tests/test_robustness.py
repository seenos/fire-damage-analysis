import unittest
import numpy as np
from analysis.evaluate_robustness import means,group
from web.robustness_notes import note_for
class TestRobustness(unittest.TestCase):
    def test_overlap_weight_uses_shared_stratum_distribution(self):
        n=np.array([[10,5],[5,20],[10,2]])
        h=np.array([[4,1],[1,6],[10,2]])
        rates,total,w=means(n,h)
        np.testing.assert_allclose(rates,[.3,.25]);self.assertEqual(total,10)
        np.testing.assert_array_equal(w,[5,5,0])
    def test_missing_constituent_not_treated_as_absence(self):
        a,b='구조(기둥벽):철골조','장소대:산업시설'
        self.assertIsNone(group((a,),a,b))
        self.assertEqual(group((a,b),a,b),0)
        self.assertEqual(group((a,'장소대:주거'),a,b),1)
        self.assertEqual(group(('구조(기둥벽):벽돌조',b),a,b),2)
        self.assertEqual(group(('구조(기둥벽):벽돌조','장소대:주거'),a,b),3)
    def test_specific_sensitivity_note(self):
        msg=note_for('건물규모:저층(1~2)','장소중:공장시설')
        self.assertIn('-0.11%p',msg)
        self.assertIn('사라짐',msg)
    def test_note_reaches_map_and_agent(self):
        from web.agent import lookup,evidence
        attrs=['공장시설','철골조',2]
        self.assertTrue(any('-0.11%p' in r['sensitivity'] for r in lookup(attrs,'prop')['rules']))
        self.assertTrue(any('-0.11%p' in v and '인과관계' in v for v in evidence(attrs,'prop','patterns')))
if __name__=='__main__':unittest.main()
