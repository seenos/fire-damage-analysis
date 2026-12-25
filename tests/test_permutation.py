"""Numerical and contract tests for the conditional negative-control."""
from collections import Counter
import json
import unittest
import numpy as np
from analysis.analyze import test_pair
from analysis.evaluate_permutation import pvalues, decisions, permute, setup, hits, summarize, SEED, REPETITIONS
from project_paths import RESULTS


class PermutationTests(unittest.TestCase):
    def test_fisher_parity(self):
        rng = np.random.default_rng(42)
        n = rng.integers(0, 50, size=(4, 10, 3))
        h = np.array([rng.integers(0, k+1) for k in n.flat]).reshape(n.shape)
        p = pvalues(n,h)
        for i in np.ndindex(n.shape[:-1]):
            self.assertAlmostEqual(p[i],test_pair(list(zip(n[i],h[i]))),places=12)

    def test_joint_labels_preserved_by_block(self):
        labels=np.array([0,0,1,3,2,3,1,1,2,2])
        blocks=[np.arange(0,4),np.arange(4,9),np.array([9])]
        rng=np.random.default_rng(SEED)
        for _ in range(10):
            shuffled=permute(labels,blocks,rng)
            for b in blocks:
                self.assertEqual(Counter(labels[b]),Counter(shuffled[b]))

    def test_stage_requires_both_years(self):
        n=np.full((4,1,3),100)
        h=np.array([[[90,10,10]],[[80,20,20]],[[75,20,20]],[[10,20,20]]])
        _, flags=decisions(n,h,.05/144)
        self.assertEqual(flags[:,0].tolist(),[True,True,False])
        h[3,0,0]=75
        self.assertEqual(decisions(n,h,.05/144)[1][:,0].tolist(),[True,True,True])
        self.assertEqual(summarize(np.zeros(1000),4)["monte_carlo_tail"],1/1001)

    def test_saved_result_contract(self):
        out=json.loads((RESULTS/"permutation-evaluation.json").read_text(encoding="utf8"))
        self.assertEqual(out["seed"],SEED)
        self.assertEqual(out["repetitions"],REPETITIONS)
        self.assertTrue(out["actual_group_pvalue_flag_parity"])
        self.assertEqual(out["candidate_pairs"],72)
        for target, expected in (("prop",[4,4,4]),("cas",[1,0,0])):
            stages=out["targets"][target]
            self.assertEqual([stages[k]["observed"] for k in ("selected","replicated","stable")],expected)
        for group in (out["combined"],*out["targets"].values()):
            for stage in group.values():
                self.assertEqual(sum(stage["histogram"].values()),REPETITIONS)
                self.assertEqual(sum(v for k,v in stage["histogram"].items() if int(k)>0),stage["replicates_any"])
                self.assertGreaterEqual(stage["monte_carlo_tail"],1/(REPETITIONS+1))

if __name__=="__main__":
    unittest.main()
