"""Contract checks for the benchmark, independent of timing and raw CSV."""
from project_paths import RESULTS
from collections import Counter
import json
import unittest

from analysis.benchmark_deployment import DirectIndex, ExactLookupIndex, ROOT
from analysis.cases import CaseIndex, as_example
from tests.test_lsh_service import A, B, C, CUT


class DeploymentBenchmarkTest(unittest.TestCase):
    def test_lookup_exact_and_fallback(self):
        corpus = Counter(as_example(A, CUT, 1, CUT, c) for c in ("a", "b", "c"))
        corpus.update({as_example(B, 0, 1, CUT, "a"): 1})
        direct = DirectIndex(corpus, CUT)
        lookup = ExactLookupIndex(corpus, CUT)
        lsh = CaseIndex(corpus, CUT)
        for query in (A, B, C):
            for target in ("prop", "cas"):
                for k in (1, 3, 5):
                    self.assertEqual(lookup.query(query,target,k),direct.query(query,target,k))
                    self.assertEqual(lsh.query(query,target,k)["cases"],direct.query(query,target,k))

    def test_saved_benchmark_contract(self):
        b = json.loads((RESULTS/"deployment-benchmark.json").read_text(encoding="utf8"))
        self.assertEqual(b["cutoff_thousand_won"],35492)
        self.assertEqual(b["queries"],114)
        self.assertEqual(b["mining_actual_2020_23"]["n"],99473)
        self.assertEqual(b["mining_actual_2020_23"]["valid_composite_pairs"],72)
        actual = b["retrieval_actual_2020_25"]
        self.assertEqual(actual["unique_patterns"],103)
        self.assertEqual(actual["corpus_rows"],98903)
        for result in (actual,b["retrieval_training_2020_23"]):
            for target in ("prop","cas"):
                row = result["target_stats"][target]
                self.assertEqual(row["queries"],57)
                self.assertEqual(row["final_exact_top3"],57)
                self.assertLessEqual(row["candidate_only_exact_top3"],57)
                self.assertLessEqual(row["mean_eligible_initial_candidates"],row["mean_initial_candidates"])
        self.assertEqual(sum(row["exact_fallbacks"] for row in actual["target_stats"].values()),0)


if __name__ == "__main__":
    unittest.main()
