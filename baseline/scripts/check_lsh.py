"""Pattern retrieval only, excluding self; deterministic ties by pattern ID."""
from similar_fire_lsh import SimilarFireLSHIndex,ROOT_DIR
import random,json,time,statistics,heapq,pickle
from collections import defaultdict
clock=time.perf_counter
ix=SimilarFireLSHIndex()
P=ix.pattern_sets
S=ix.pattern_sigs
Q=random.Random(42).sample(range(len(P)),100)
def rank(q,ids):
    a=P[q]
    return heapq.nsmallest(5,((-len(a&P[j])/len(a|P[j]),j) for j in ids if j!=q))
gold={}
times=[]
for q in Q:
    start=clock()
    gold[q]=rank(q,range(len(P)))
    times.append(clock()-start)
out=dict(n=len(P),fires=len(ix.records),initial_seconds=ix.build_elapsed_sec,exact_ms=1000*statistics.median(times))
for r in [2,4,5,8]:
    start=clock()
    buckets=defaultdict(list)
    for i,s in enumerate(S):
        for j in range(0,40,r):
            buckets[j,s[j:j+r]].append(i)
    build=clock()-start
    rows=[]
    for q in Q:
        start=clock()
        ids=set()
        for j in range(0,40,r):
            ids.update(buckets[j,S[q][j:j+r]])
        ids.discard(q)
        fallback=not ids
        if fallback: ids=set(range(len(P)))-{q}
        pred=rank(q,ids)
        elapsed=clock()-start
        rows.append([q,len(ids),fallback,len(set(pred)&set(gold[q]))/5,
                     sum(d<=gold[q][-1][0] for d,i in pred)/5,elapsed*1000])
    mean=lambda i:statistics.mean(row[i] for row in rows)
    out[r]=dict(bands=40//r,build_seconds=build,serialized_bytes=len(pickle.dumps(buckets)),reduction=1-mean(1)/(len(P)-1),
                fallbacks=sum(row[2] for row in rows),recall=mean(3),tie_aware=mean(4),median_ms=statistics.median(row[5] for row in rows),rows=rows)
(ROOT_DIR/'lsh_eval.json').write_text(json.dumps(out,indent=2))
