"""Compare k=2 miners on identical pre-encoded baskets, separate peak measurement."""
from project_paths import RESULTS
import gc, json, math, random, statistics, time, tracemalloc
from collections import Counter
from itertools import combinations
from analysis.analyze import ROOT,load,pcy

def exact(rows,m):
    c=Counter(pair for row in rows for pair in combinations(row,2))
    return {p:n for p,n in c.items() if n>=m}

def apriori(rows,m):
    counts=Counter(item for row in rows for item in row)
    keep=sorted(i for i,n in counts.items() if n>=m)
    pairs=set(combinations(keep,2))
    cnt=Counter(p for row in rows for p in combinations(row,2) if p in pairs)
    return {p:n for p,n in cnt.items() if n>=m}

def hashed(rows,m):
    counts,_=pcy(rows,m)
    return {p:n for p,n in counts.items() if len(p)==2}

def main():
    bags=[r[1] for r in load()[0] if r[0]<=2023]
    random.Random(42).shuffle(bags)
    vocab=sorted(set().union(*map(set,bags)))
    out=[]
    for width in (1,4,16):
        # Synthetic cardinality stress only, not additional observations.
        rng=random.Random(42)
        rows=[tuple(vocab.index(x)*width+rng.randrange(width) for x in b) for b in bags[:10000]]
        for support in (.005,.02):
            m=math.ceil(len(rows)*support)
            ref=exact(rows,m)
            result=dict(width=width,items=len(set(i for r in rows for i in r)),n=len(rows),support=support,pairs=len(ref))
            for method in (exact,apriori,hashed):
                times=[]
                for _ in range(5):
                    start=time.perf_counter()
                    counts=method(rows,m)
                    times.append(time.perf_counter()-start)
                    assert counts==ref
                gc.collect()
                tracemalloc.start()
                assert method(rows,m)==ref
                peak=tracemalloc.get_traced_memory()[1]
                tracemalloc.stop()
                result[method.__name__]=dict(ms=round(statistics.median(times)*1000,2),peak_kib=round(peak/1024,1))
            out.append(result)
    (RESULTS/'cost.json').write_text(json.dumps(out,indent=2),newline='\n',encoding='utf8')
if __name__=='__main__':main()
