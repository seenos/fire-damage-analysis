"""Small independent contract checks for the decision-aligned evaluation."""
import unittest
import numpy as np
from analysis.evaluate_selection import rate, cluster_bootstrap

class TestSelection(unittest.TestCase):
    def test_tie_fractional_quota(self):
        y=np.array([1,0,1,0]);s=np.array([4.,3.,3.,1.])
        self.assertAlmostEqual(rate(y,s,2),.75)
        self.assertAlmostEqual(rate(y,s,1.5),1.25/1.5)
    def test_same_tied_scores_are_order_invariant(self):
        y=np.array([0,1,0,1]);s=np.array([2.,2.,1.,1.]);perm=np.array([1,0,3,2])
        self.assertAlmostEqual(rate(y,s,1.6),rate(y[perm],s[perm],1.6))
    def test_paired_clusters_same_predictions(self):
        y=np.array([1,0,1,0,0,1]);s=np.array([3.,2.,2.,1.,1.,3.])
        result=cluster_bootstrap(y,{'pairs':s,'same':s.copy()},np.array(['a','a','b','b','c','c']))
        self.assertEqual(result['clusters'],3)
        self.assertEqual(result['delta_vs_pairs_ci']['same'],[0.,0.])
if __name__=='__main__':unittest.main()
