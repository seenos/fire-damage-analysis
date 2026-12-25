"""Regression tests for deployment-specific, per-outcome case retrieval."""
from project_paths import RESULTS
from collections import Counter
import json
import unittest

from analysis.cases import CaseIndex, Example, ROOT, as_example, canonical

A = ("장소대:산업시설", "장소중:공장시설", "구조(기둥벽):철골조", "건물규모:저층(1~2)")
B = ("장소대:산업시설", "장소중:공장시설", "구조(기둥벽):목조", "건물규모:저층(1~2)")
C = ("장소대:주거", "장소중:공동주택", "구조(기둥벽):벽돌조", "건물규모:고층(6+)")
CUT = 35492


class CaseRetrievalTest(unittest.TestCase):
    def test_threshold_not_legacy_and_target_labels(self):
        below = as_example(A, CUT-1, 1, CUT, "기계적 요인")
        at = as_example(A, CUT, 0, CUT, "전기적 요인")
        self.assertFalse(below.large)
        self.assertTrue(below.casualty)
        self.assertTrue(at.large)
        self.assertFalse(at.casualty)
        corpus = Counter({below: 2, at: 1})
        idx = CaseIndex(corpus, CUT)
        self.assertEqual(idx.query(A, "prop")["cases"][0]["cause"], "전기적 요인")
        self.assertEqual(idx.query(A, "cas")["cases"][0]["cause"], "기계적 요인")
        self.assertEqual(idx.query(A, "cas")["cases"][0]["count"], 2)

    def test_feature_space(self):
        mixed = A + ("출동도착:7분미만", "시간대:심야(00-06)", "BONF#1", "습도:습함(60+)")
        self.assertEqual(canonical(mixed), canonical(A))
        self.assertIsNone(canonical(A[:-1]))
        self.assertIsNone(canonical(A + ("건물규모:고층(6+)",)))
        self.assertIsNone(canonical(A[:-1] + ("건물규모:미상",)))

    def test_jaccard_ties_and_fallback(self):
        rows = [as_example(A, CUT, 0, CUT, cause) for cause in ("z", "b", "a")]
        rows += [as_example(B, CUT, 1, CUT, "c")]
        corpus = Counter(rows)
        idx = CaseIndex(corpus, CUT)
        r = idx.query(A, "prop")
        self.assertFalse(r["fallback"])
        self.assertEqual([c["cause"] for c in r["cases"]], ["a","b","z"])
        self.assertTrue(all(c["similarity"] == 1 for c in r["cases"]))
        r = idx.query(B, "prop")
        self.assertFalse(r["fallback"])
        self.assertEqual(r["cases"][0]["similarity"], 1)
        self.assertEqual(len(r["cases"]),1)
        self.assertEqual(r["cases"], idx.rank(canonical(B), "prop", idx.patterns, 3))
        # Reversing insertion order cannot change the ranking or band lookup.
        other = CaseIndex(Counter(reversed(rows)), CUT)
        self.assertEqual(other.query(B, "prop"), r)

    def test_no_unrelated_or_ineligible_cases(self):
        idx = CaseIndex(Counter({as_example(A, CUT, 0, CUT, "cause"):1}), CUT)
        self.assertEqual(idx.query(A, "cas")["cases"], [])
        self.assertEqual(idx.query(C, "prop")["cases"], [])
        self.assertIn("reason", idx.query(A[:-1],"prop"))
        with self.assertRaises(ValueError):
            idx.query(A,"other")

    def test_saved_matches(self):
        cut = json.loads((RESULTS/"results.json").read_text(encoding="utf8"))["cut"]
        self.assertEqual(cut, CUT)
        profiles = json.loads((RESULTS/"profiles.json").read_text(encoding="utf8"))
        matches = json.loads((RESULTS/"matches.json").read_text(encoding="utf8"))
        expected = {target+"|"+"|".join(p["items"]) for p in profiles for target in ("prop","cas")}
        self.assertEqual(set(matches), expected)
        for key,row in matches.items():
            target,*query = key.split("|")
            q = set(query)
            self.assertEqual(row["cut"], cut)
            self.assertTrue(0 <= row["candidate_patterns"] <= row["indexed_patterns"])
            self.assertLessEqual(len(row["cases"]), 3)
            self.assertEqual(len(row["cases"]),len({c["cause"] for c in row["cases"]}))
            self.assertEqual(row["cases"],sorted(row["cases"],key=lambda c:(-c["count"],c["cause"])))
            for c in row["cases"]:
                self.assertEqual(c["target"],target)
                self.assertEqual(set(c), {"similarity","cause","count","denominator","share","pattern_count","target"})
                self.assertGreater(c["similarity"],0)
                self.assertEqual(c["similarity"],row["cases"][0]["similarity"])
                self.assertEqual(c["denominator"],row["cases"][0]["denominator"])
                self.assertAlmostEqual(c["share"],c["count"]/c["denominator"])
            self.assertLessEqual(sum(c["count"] for c in row["cases"]),row["cases"][0]["denominator"])

    def test_tied_profiles_and_outcome_subgroups_aggregate(self):
        q=canonical(B)
        d=tuple(i if not i.startswith("장소중:") else "장소중:창고시설" for i in B)
        corpus=Counter({
            as_example(A,CUT,0,CUT,"x"):3,
            as_example(A,CUT,1,CUT,"x"):4,
            as_example(d,CUT,0,CUT,"x"):20,
            as_example(d,CUT,1,CUT,"y"):30,
            as_example(C,CUT,1,CUT,"z"):999,
        })
        idx=CaseIndex(corpus,CUT)
        result=idx.query(q,"prop")
        self.assertTrue(result["fallback"])
        self.assertEqual([(r["cause"],r["count"],r["denominator"]) for r in result["cases"]],[("y",30,57),("x",27,57)])
        self.assertTrue(all(r["similarity"]==.6 and r["pattern_count"]==2 for r in result["cases"]))

    def test_highrise_apartment_raw_reference(self):
        matches=json.loads((RESULTS/"matches.json").read_text(encoding="utf8"))
        key="prop|건물규모:고층(6+)|구조(기둥벽):철근콘크리트조|장소대:주거|장소중:공동주택"
        rows=matches[key]["cases"]
        self.assertEqual([(r["cause"],r["count"],r["denominator"]) for r in rows],
                         [("전기적 요인",170,489),("원인 미상",149,489),("부주의",90,489)])



if __name__ == "__main__":
    unittest.main()
