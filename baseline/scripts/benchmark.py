from evaluate_improvements import *
from itertools import combinations
from collections import Counter
from time import perf_counter
import random

def run(allp,rows):
    train=[r for r in rows if r['year']<=2023]
    random.Random(42).shuffle(train)
    out=[]
    for static in [True,False]:
        bags=[sorted(i for i in clean(r) if not static or i.startswith(('장소','건물규모','구조(기둥벽)'))) for r in train]
        names=sorted(set().union(*map(set,bags)))
        ids={i:k for k,i in enumerate(names)}
        encoded=[tuple(ids[i] for i in bag) for bag in bags]
        for size in [10000,len(train)]:
            data=encoded[:size]
            start=perf_counter()
            exact=Counter(p for b in data for p in combinations(b,2))
            baseline=perf_counter()-start
            for support in [.005,.02]:
                minimum=math.ceil(size*support)
                target={p:n for p,n in exact.items() if n>=minimum}
                for buckets in [127,32771]:
                    freq,stats=pcy(data,minimum,buckets)
                    assert {p:n for p,n in freq.items() if len(p)==2}==target
                    out.append(dict(static=static,n=size,support=support,exhaustive_seconds=baseline,**stats))
    (ROOT/'pcy.json').write_text(json.dumps(out,indent=2))
    ml=MultiLabelBinarizer()
    x=ml.fit_transform(map(clean,train)).astype(np.int32)
    pairs=candidates(x,ml.classes_)
    a,b=np.array(pairs).T
    u=csr_matrix((x[:,a]*x[:,b]).T)
    n=np.asarray(u.sum(axis=1)).ravel()
    cut=v.p95_threshold([p for t,p in allp if t<=2023])
    y=np.array([[r['prop']>=cut,r['cas']>0] for r in train],dtype=np.int32)
    def count(labels):
        h=u@labels
        p=hypergeom.sf(h-1,len(y),y.sum(0),n[:,None])
        return [int((p<alpha).sum()) for alpha in (.05,.05/(2*len(n)))]
    rng=np.random.default_rng(42)
    d=dict(real=count(y),permuted=[count(rng.permutation(y)) for _ in range(100)])
    (ROOT/'null.json').write_text(json.dumps(d))
if __name__=='__main__':run(*v.load_building_records(v.resolve_nfds_path()))
