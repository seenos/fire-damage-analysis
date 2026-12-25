"""Conditional negative-control of the fixed retrospective PCY rule pipeline."""
from collections import Counter, defaultdict
import hashlib
import json
import numpy as np
from scipy.stats import hypergeom
from analysis.analyze import (DATA, HASH, discover, iter_nfds_rows, parse_dt,
                              to_float, build_pre_fire_basket, p95_threshold)
from project_paths import RESULTS

# Fixed before computation; not a preregistration of the original analysis.
REPETITIONS = 1000
SEED = 20261225
TARGETS = ("prop", "cas")
STAGES = ("selected", "replicated", "stable")


def parse():
    if hashlib.sha256(DATA.read_bytes()).hexdigest() != HASH:
        raise ValueError("source checksum mismatch")
    amounts, records = [], []
    for r in iter_nfds_rows(DATA):
        year = parse_dt(r["RCPT_DT"].strip()).year
        p, c = to_float(r["PRPT_DAM_AMT"]), to_float(r["HNL_DAM_CNT"])
        if p is None or c is None:
            raise ValueError("missing damage")
        if year <= 2023:
            amounts.append(p)
        if r["FIRE_TYPE_NM"].strip() != "건축,구조물":
            continue
        bag = tuple(sorted(i for i in build_pre_fire_basket(r)
                           if i.startswith(("장소대:", "장소중:", "구조(기둥벽):", "건물규모:"))))
        records.append((year, (r.get("CTPV_NM") or "").strip(), bag, p, c))
    return records, p95_threshold(amounts)


def group(bag, a, b):
    fields = {x.split(":")[0] for x in bag}
    if not {a.split(":")[0], b.split(":")[0]} <= fields:
        return -1
    return (0 if b in bag else 1) if a in bag else (2 if b in bag else -1)


def pvalues(n, h):
    """Broadcast exact one-sided Fisher p values using hypergeometric tails."""
    p = np.ones(n.shape[:-1], dtype=float)
    valid = np.all(n > 0, axis=-1)
    # For each pair, A+B must exceed both constituent-only groups.
    p[valid] = np.maximum(*(hypergeom.sf(h[...,0][valid]-1,
                                         (n[...,0]+n[...,i])[valid],
                                         (h[...,0]+h[...,i])[valid],
                                         n[...,0][valid])
                            for i in (1,2)))
    return p


def decisions(n, h, alpha):
    # n,h: period × pair × group ordered train, test, 2024, 2025
    p = pvalues(n,h)
    selected = p[0] < alpha
    replicated = selected & (p[1] < alpha)
    rates = h / np.maximum(n, 1)
    positive = np.all(n[2:] > 0, axis=-1) & (rates[2:,:,0] > np.max(rates[2:,:,1:],axis=-1))
    stable = replicated & np.all(positive,axis=0)
    return p, np.stack((selected, replicated, stable))


def setup(records, pairs, cut):
    # Group by year and basket; the permutation still occurs at record level
    # within year × province (including a separate missing-province stratum).
    keys = sorted({(r[0],r[2]) for r in records})
    key_id = {k:i for i,k in enumerate(keys)}
    dense = np.zeros((len(keys),len(pairs),3), dtype=np.int64)
    for i,(_,bag) in enumerate(keys):
        for j,(a,b) in enumerate(pairs):
            g = group(bag,a,b)
            if g >= 0:
                dense[i,j,g] = 1
    years = np.array([k[0] for k in keys])
    periods = np.stack((years<=2023, years>=2024,years==2024,years==2025))
    # Precompute group mapping per period, same membership as compare().
    design = (periods.T[:,:,None,None] * dense[:,None,:,:]).reshape(len(keys),-1)
    ids = np.array([key_id[(r[0],r[2])] for r in records])
    labels = np.array([int(r[3]>=cut) + 2*int(r[4]>0) for r in records],dtype=np.int8)
    strata = defaultdict(list)
    for i,r in enumerate(records):
        strata[(r[0],r[1])].append(i)
    blocks = [np.array(strata[k]) for k in sorted(strata)]
    shape = (4,len(pairs),3)
    n = (np.bincount(ids,minlength=len(keys)) @ design).reshape(shape)
    return ids, labels, blocks, design, n


def hits(ids, labels, design, shape):
    counts = np.bincount(ids*4+labels,minlength=design.shape[0]*4).reshape(-1,4)
    return np.stack(((counts[:,1]+counts[:,3])@design,
                     (counts[:,2]+counts[:,3])@design)).reshape((2,)+shape)


def permute(labels, blocks, rng):
    out = labels.copy()
    for b in blocks:
        out[b] = rng.permutation(labels[b])
    return out


def verify_actual(saved,pairs,n,h,alpha):
    actual = []
    for t,target in enumerate(TARGETS):
        p, flags = decisions(n,h[t],alpha)
        by_pair = {(r["a"],r["b"]):r for r in saved["targets"][target]}
        for j,pair in enumerate(pairs):
            row = by_pair[pair]
            for k,period in enumerate(("train","test","2024","2025")):
                assert np.array_equal(np.stack((n[k,j],h[t,k,j]),axis=-1),row[period]["groups"])
                assert np.isclose(p[k,j],row[period]["p"],rtol=1e-9,atol=1e-13)
            assert flags[:,j].tolist() == [row[s] for s in STAGES]
        actual.append(flags.sum(axis=1))
    return np.array(actual)


def summarize(counts, observed):
    return dict(observed=int(observed),mean=float(counts.mean()),maximum=int(counts.max()),
                replicates_any=int((counts>0).sum()),
                replicates_at_least_observed=int((counts>=observed).sum()),
                monte_carlo_tail=float((1+(counts>=observed).sum())/(1+len(counts))),
                histogram={str(int(k)):int(v) for k,v in sorted(Counter(counts).items())})


def main():
    records,cut = parse()
    pairs = discover([r[2] for r in records if r[0]<=2023])
    saved = json.loads((RESULTS/"results.json").read_text(encoding="utf8"))
    assert (len(records),cut,len(pairs))==(148338,35492,72)
    assert all(set(pairs)=={(r["a"],r["b"]) for r in saved["targets"][t]} for t in TARGETS)
    alpha=.05/(2*len(pairs))
    ids,labels,blocks,design,n=setup(records,pairs,cut)
    actual=verify_actual(saved,pairs,n,hits(ids,labels,design,n.shape),alpha)
    rng=np.random.default_rng(SEED)
    null=np.zeros((REPETITIONS,2,3),dtype=np.int64)
    for rep in range(REPETITIONS):
        shuffled=permute(labels,blocks,rng)
        h=hits(ids,shuffled,design,n.shape)
        for t in range(2):
            null[rep,t]=decisions(n,h[t],alpha)[1].sum(axis=1)
    out=dict(seed=SEED,repetitions=REPETITIONS,rows=len(records),cut_thousand_krw=cut,
             candidate_pairs=len(pairs),alpha=alpha,strata="year × province (CTPV_NM)",
             joint_labels=True,strata_count=len(blocks),smallest_stratum=min(map(len,blocks)),
             largest_stratum=max(map(len,blocks)),singleton_strata=sum(len(b)==1 for b in blocks),
             missing_province_rows=sum(not r[1] for r in records),
             actual_group_pvalue_flag_parity=True,targets={})
    for t,target in enumerate(TARGETS):
        out["targets"][target]={s:summarize(null[:,t,k],actual[t,k]) for k,s in enumerate(STAGES)}
    out["combined"]={s:summarize(null[:,:,k].sum(axis=1),actual[:,k].sum()) for k,s in enumerate(STAGES)}
    (RESULTS/"permutation-evaluation.json").write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n",newline='\n',encoding="utf8")
    print(json.dumps(out,ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()
