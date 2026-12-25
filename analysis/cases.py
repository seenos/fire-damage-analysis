"""Build a deployment-specific MinHash/LSH index and export anonymous examples.

Only the exact four feature groups used by analyze.py/train.py are indexed.
The target affects *eligibility*, never the feature vector or similarity.
Rows with unknown features are excluded, not silently imputed. The examples
are retrospective (2020–2025), not a model evaluation or a prediction.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import random

# Reuse the training-data path, checksum and categorization; keep the original
# baseline LSH implementation untouched for its historical benchmark.
from analysis.analyze import DATA, HASH, iter_nfds_rows, build_pre_fire_basket, to_float
from scripts.mine_pcy_rules import MATCHABLE_ITEMS

from project_paths import ROOT, RESULTS
FIELDS = frozenset(("장소대", "장소중", "구조(기둥벽)", "건물규모"))
NUM_BANDS = 10
ROWS_PER_BAND = 4
NUM_HASHES = NUM_BANDS * ROWS_PER_BAND
PRIME = 2**61 - 1
TARGETS = ("prop", "cas")


def canonical(items):
    """A full, valid deployable bag: exactly one known item from each field."""
    kept = tuple(sorted(item for item in items if item.split(":", 1)[0] in FIELDS))
    if (len(kept) != len(FIELDS) or
            {item.split(":", 1)[0] for item in kept} != FIELDS or
            any(item not in MATCHABLE_ITEMS for item in kept)):
        return None
    return kept


@dataclass(frozen=True, order=True)
class Example:
    items: tuple
    cause: str
    large: bool
    casualty: bool

    def eligible(self, target):
        return self.large if target == "prop" else self.casualty


def as_example(items, prop, cas, cut, cause):
    """Use the same outcome definitions as the deployed analysis."""
    bag = canonical(items)
    if bag is None or prop is None or cas is None:
        return None
    if not math.isfinite(prop) or not math.isfinite(cas) or prop < 0 or cas < 0:
        raise ValueError("Invalid damage outcome")
    cause = (cause or "").strip()
    if cause in ("", "미상", "해당없음", "미상(발화원인)"):
        cause = "원인 미상"
    return Example(bag, cause, prop >= cut, cas > 0)


def load_examples(cut, path=DATA):
    if hashlib.sha256(path.read_bytes()).hexdigest() != HASH:
        raise ValueError("원본 데이터 해시 불일치")
    corpus = Counter()
    for row in iter_nfds_rows(path):
        if row["FIRE_TYPE_NM"].strip() != "건축,구조물":
            continue
        prop, cas = to_float(row["PRPT_DAM_AMT"]), to_float(row["HNL_DAM_CNT"])
        if prop is None or cas is None:
            raise ValueError("피해값 결측")
        ex = as_example(build_pre_fire_basket(row), prop, cas, cut, row.get("IGTN_DMNT_LCLSF_NM"))
        if ex is not None:
            corpus[ex] += 1
    return corpus


class CaseIndex:
    """Fixed-seed MinHash and 10×4 LSH, with exact Jaccard reranking.

    Exact matches include all eligible records in the one identical pattern.
    Otherwise exhaustive fallback covers every tied maximal-similarity pattern.
    Causes aggregate across outcome subgroups; denominator includes all causes.
    """

    def __init__(self, corpus, cut):
        if not math.isfinite(cut) or cut < 0:
            raise ValueError("Invalid property damage threshold")
        self.cut = cut
        self.corpus = dict(corpus)
        self.by_pattern = defaultdict(list)
        for ex in sorted(corpus):
            if canonical(ex.items) != ex.items or corpus[ex] <= 0:
                raise ValueError("Invalid corpus")
            self.by_pattern[ex.items].append(ex)
        self.patterns = sorted(self.by_pattern)
        vocab = sorted({token for bag in self.patterns for token in bag})
        self.token_ids = {item: i+1 for i, item in enumerate(vocab)}
        rng = random.Random(42)
        self.coeffs = [(rng.randrange(1, PRIME), rng.randrange(PRIME)) for _ in range(NUM_HASHES)]
        self.buckets = [defaultdict(list) for _ in range(NUM_BANDS)]
        for pattern in self.patterns:
            sig = self.signature(pattern)
            for band in range(NUM_BANDS):
                self.buckets[band][self.band(sig, band)].append(pattern)

    def signature(self, pattern):
        ids = [self.token_ids[item] for item in pattern]
        return tuple(min((a*i+b) % PRIME for i in ids) for a,b in self.coeffs)

    @staticmethod
    def band(sig, i):
        return sig[i*ROWS_PER_BAND:(i+1)*ROWS_PER_BAND]

    def candidates(self, query):
        # A query containing unknown vocabulary is outside the training index.
        if query is None or any(item not in self.token_ids for item in query):
            return set()
        sig = self.signature(query)
        return {pattern for i, bucket in enumerate(self.buckets)
                for pattern in bucket.get(self.band(sig, i), ())}

    def rank(self, query, target, patterns, k):
        if target not in TARGETS or type(k) is not int or k < 1:
            raise ValueError("Invalid target or k")
        q = set(query)
        counts = Counter()
        best = 0.
        patterns_at_best = 0
        for p in sorted(patterns):
            common = q.intersection(p)
            if not common:
                continue
            sim = len(common)/len(q.union(p))
            eligible = [ex for ex in self.by_pattern[p] if ex.eligible(target)]
            if not eligible or sim < best:
                continue
            if sim > best:
                counts.clear()
                patterns_at_best = 0
                best = sim
            patterns_at_best += 1
            for ex in eligible:
                counts[ex.cause] += self.corpus[ex]
        total = sum(counts.values())
        return [dict(similarity=round(best, 6), cause=cause, count=count,
                     denominator=total, share=count/total, pattern_count=patterns_at_best,
                     target=target)
                for cause,count in sorted(counts.items(),key=lambda x:(-x[1],x[0]))[:k]]

    def query(self, items, target, k=3):
        if target not in TARGETS or type(k) is not int or k < 1:
            raise ValueError("Invalid target or k")
        query = canonical(items)
        if query is None:
            return dict(cases=[], fallback=False, cut=self.cut, candidate_patterns=0,
                        indexed_patterns=len(self.patterns), reason="속성 미확인")
        cand = self.candidates(query)
        found = self.rank(query, target, cand, k)
        fallback = not found or found[0]["similarity"] != 1.0
        if fallback:
            found = self.rank(query, target, self.patterns, k)
        return dict(cases=found, fallback=fallback, cut=self.cut,
                    candidate_patterns=len(cand), indexed_patterns=len(self.patterns))


def main():
    cut = json.loads((RESULTS/"results.json").read_text(encoding="utf8"))["cut"]
    corpus = load_examples(cut)
    index = CaseIndex(corpus, cut)
    profiles = json.loads((RESULTS/"profiles.json").read_text(encoding="utf8"))
    out = {}
    for row in profiles:
        items = row["items"]
        for target in TARGETS:
            result = index.query(items, target)
            out["|".join([target]+items)] = result
    print("Complete corpus rows:", sum(corpus.values()), "anonymous combinations:", len(corpus),
          "patterns:", len(index.patterns))
    for target in TARGETS:
        rows = [r for key,r in out.items() if key.startswith(target+"|")]
        print(target, "profiles:", len(rows), "cases:", sum(len(r["cases"]) for r in rows),
              "empty:", sum(not r["cases"] for r in rows), "exact fallback:", sum(r["fallback"] for r in rows))
    (RESULTS/"matches.json").write_text(json.dumps(out, ensure_ascii=False), newline='\n',encoding="utf8")


if __name__ == "__main__":
    main()
