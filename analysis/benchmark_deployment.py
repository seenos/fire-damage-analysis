"""Fair same-input comparisons for actual mining and deployed retrieval.

Timing excludes raw CSV parsing and shared encoding/grouping, includes each
algorithm's necessary setup and result construction. Memory is Python allocation
peak (tracemalloc), measured separately with fresh outputs, not process RSS.
"""
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
import gc
import json
import math
import platform
import random
import statistics
import time
import tracemalloc

from analysis.analyze import load, is_valid_composite_rule, pcy, iter_nfds_rows, DATA, to_float, build_pre_fire_basket, parse_dt
from analysis.cases import CaseIndex, TARGETS, canonical, as_example, load_examples
from analysis.cost import exact, apriori, hashed

from project_paths import ROOT, RESULTS
REPEATS = 7


def measure(methods, repeats=REPEATS):
    """Interleave methods in a reproducibly shuffled order; warm up first."""
    names = list(methods)
    values = {name: [] for name in names}
    rng = random.Random(42)
    for fn in methods.values():
        fn()
    for _ in range(repeats):
        rng.shuffle(names)
        for name in names:
            gc.collect()
            start = time.perf_counter_ns()
            result = methods[name]()
            values[name].append((time.perf_counter_ns() - start) / 1e6)
            del result
    metrics = {}
    for name, fn in methods.items():
        gc.collect()
        tracemalloc.start()
        result = fn()
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        del result
        metrics[name] = dict(median_ms=round(statistics.median(values[name]), 4),
                             min_ms=round(min(values[name]), 4),
                             max_ms=round(max(values[name]), 4),
                             peak_python_kib=round(peak/1024, 2))
    return metrics


def mining(bags):
    names = sorted({token for bag in bags for token in bag})
    ids = {token: i for i, token in enumerate(names)}
    rows = [tuple(sorted(ids[token] for token in bag)) for bag in bags]
    m = math.ceil(len(rows)*.005)
    methods = {f.__name__: lambda f=f: f(rows, m) for f in (exact, apriori, hashed)}
    ref = methods["exact"]()
    assert all(fn() == ref for fn in methods.values())
    result, stats = pcy(rows, m)
    assert {p:n for p,n in result.items() if len(p)==2} == ref
    return dict(n=len(rows), items=len(names), support=.005, min_count=m,
                direct_observed_pairs=len({p for row in rows for p in combinations(row,2)}),
                apriori_candidate_pairs=stats["naive_c2_pairs"],
                pcy_candidate_pairs=stats["c2_candidates"],
                pcy_buckets=stats["n_buckets"],
                frequent_pairs=len(ref),
                valid_composite_pairs=sum(is_valid_composite_rule(tuple(names[i] for i in p)) for p in ref),
                methods=measure(methods))


class DirectIndex(CaseIndex):
    """Same anonymous groups, rank and target filters without hashing."""
    def __init__(self, corpus, cut):
        if not math.isfinite(cut) or cut < 0:
            raise ValueError("Invalid property damage threshold")
        self.cut = cut
        self.corpus = dict(corpus)
        self.by_pattern = defaultdict(list)
        for example in sorted(corpus):
            if canonical(example.items) != example.items or corpus[example] <= 0:
                raise ValueError("Invalid corpus")
            self.by_pattern[example.items].append(example)
        self.patterns = sorted(self.by_pattern)

    def query(self, items, target, k=3):
        return self.rank(canonical(items), target, self.patterns, k)


class ExactLookupIndex(DirectIndex):
    """Use exact profile lookup first; exhaustive fallback guarantees ties."""
    def query(self, items, target, k=3):
        q = canonical(items)
        exact = self.rank(q,target,[q],k) if q in self.by_pattern else []
        return exact if len(exact) == k else self.rank(q,target,self.patterns,k)


def retrieval(corpus, cut, queries):
    direct = DirectIndex(corpus, cut)
    index = CaseIndex(corpus, cut)
    lookup = ExactLookupIndex(corpus,cut)
    exact_rows = [direct.query(q,t) for q,t in queries]
    indexed_rows = [index.query(q,t) for q,t in queries]
    approx_rows = [index.rank(q,t,index.candidates(q),3) for q,t in queries]
    assert all(r["cases"] == v for r,v in zip(indexed_rows, exact_rows))
    assert [lookup.query(q,t) for q,t in queries] == exact_rows
    # Compare case entries with all tie-breaks, not just similarity values.
    stats = {}
    for target in TARGETS:
        chosen = [i for i,(_,t) in enumerate(queries) if t == target]
        stats[target] = dict(
            eligible_patterns=sum(any(e.eligible(target) for e in es) for es in index.by_pattern.values()),
            queries=len(chosen), exact_fallbacks=sum(indexed_rows[i]["fallback"] for i in chosen),
            mean_initial_candidates=round(statistics.mean(indexed_rows[i]["candidate_patterns"] for i in chosen),4),
            median_initial_candidates=statistics.median(indexed_rows[i]["candidate_patterns"] for i in chosen),
            mean_eligible_initial_candidates=round(statistics.mean(
                sum(any(e.eligible(target) for e in index.by_pattern[p])
                    for p in index.candidates(queries[i][0])) for i in chosen),4),
            candidate_only_exact_top3=sum(approx_rows[i]==exact_rows[i] for i in chosen),
            final_exact_top3=sum(indexed_rows[i]["cases"]==exact_rows[i] for i in chosen))
    if sum(corpus.values()) == 98903:
        saved = json.loads((RESULTS/"matches.json").read_text(encoding="utf8"))
        assert all(saved["|".join([t]+list(q))] == r for (q,t),r in zip(queries,indexed_rows))
    def direct_search(ix=direct):
        return [ix.query(q,t) for q,t in queries]
    def lsh_search(ix=index):
        return [ix.query(q,t)["cases"] for q,t in queries]
    def direct_end_to_end():
        return direct_search(DirectIndex(corpus,cut))
    def lsh_end_to_end():
        return lsh_search(CaseIndex(corpus,cut))
    return dict(corpus_rows=sum(corpus.values()), anonymous_groups=len(corpus),
                unique_patterns=len(index.patterns), target_stats=stats,
                build=measure({"direct":lambda:DirectIndex(corpus,cut),"lsh":lambda:CaseIndex(corpus,cut)}),
                batch_search=measure({"direct":direct_search,"lsh":lsh_search,
                                      "exact_lookup":lambda:direct_search(lookup)}),
                build_and_batch=measure({"direct":direct_end_to_end,"lsh":lsh_end_to_end,
                                        "exact_lookup":lambda:direct_search(ExactLookupIndex(corpus,cut))}))


def main():
    rows, cut = load()
    training = [bag for y,bag,*_ in rows if y <=2023]
    eligible = [bag for bag in training if canonical(bag) is not None]
    profiles = json.loads((RESULTS/"profiles.json").read_text(encoding="utf8"))
    queries = [(tuple(p["items"]),t) for p in profiles for t in TARGETS]
    assert len(queries)==114
    # Existing production corpus is retrospective 2020–25; training-only
    # sensitivity is separate and is not claimed to replace that corpus.
    corpus_all = load_examples(cut)
    corpus_train = Counter()
    for row in iter_nfds_rows(DATA):
        if row["FIRE_TYPE_NM"].strip() != "건축,구조물" or parse_dt(row["RCPT_DT"].strip()).year > 2023:
            continue
        e = as_example(build_pre_fire_basket(row), to_float(row["PRPT_DAM_AMT"]),
                       to_float(row["HNL_DAM_CNT"]),cut,row.get("IGTN_DMNT_LCLSF_NM"))
        if e is not None:
            corpus_train[e] += 1
    out = dict(environment=dict(python=platform.python_version(),platform=platform.system(),
                               machine=platform.machine(),repeats=REPEATS),
               cutoff_thousand_won=cut,queries=len(queries),
               mining_actual_2020_23=mining(training),
               mining_complete_2020_23=mining(eligible),
               retrieval_actual_2020_25=retrieval(corpus_all,cut,queries),
               retrieval_training_2020_23=retrieval(corpus_train,cut,queries))
    (RESULTS/"deployment-benchmark.json").write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n",newline='\n',encoding="utf8")
    print(json.dumps(out,ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()
