"""Offline retrospective comparison. Run in a private copy of final/."""
import sys, json, math, csv, warnings
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts import validate_scores as v
from scripts.mine_pcy_rules import pcy,is_valid_composite_rule
import numpy as np
from scipy.stats import hypergeom
from scipy.sparse import hstack,csr_matrix
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import MultiLabelBinarizer
from sklearn.tree import DecisionTreeClassifier

def order(s):
    idx=np.argsort(-s)
    ends=np.r_[np.flatnonzero(np.diff(s[idx]))+1,len(s)]
    return idx,ends

def precision(rank,y,w,q):
    idx,ends=rank
    n=np.cumsum(w[idx])[ends-1]
    h=np.cumsum((w*y)[idx])[ends-1]
    k=q*n[-1]
    j=n.searchsorted(k)
    prev=n[j-1] if j else 0
    hits=h[j-1] if j else 0
    return (hits+(h[j]-hits)*(k-prev)/(n[j]-prev))/k

def report(scores,y,seed):
    ranks={k:order(s) for k,s in scores.items()}
    rng=np.random.default_rng(seed)
    ans={k:dict(auc=roc_auc_score(y,s)) for k,s in scores.items()}
    keys=['lr','lr_pairs','single','joint','old','tree','lr_arrival']
    boots={k:[] for k in keys}
    for i in range(401):
        w=np.ones(len(y)) if not i else np.bincount(rng.integers(len(y),size=len(y)),minlength=len(y))
        for k in keys if i else ranks:
            a=[precision(ranks[k],y,w,q) for q in (.05,.1,.2)]
            if i: boots[k].append(a)
            else: ans[k]['precision']=a
    ci=lambda x: np.quantile(x,[.025,.975],axis=0).T.tolist()
    for k in keys: ans[k]['ci']=ci(boots[k])
    for a,b in [('lr_pairs','lr'),('joint','single'),('lr','old'),('lr_arrival','lr')]:
        ans[a]['delta_vs_'+b]=ci(np.array(boots[a])-boots[b])
    return ans

def candidates(x,names):
    enc=[tuple(map(int,np.flatnonzero(row))) for row in x]
    freq,stats=pcy(enc,max(15,math.ceil(.005*len(x))))
    pairs=sorted(p for p in freq if len(p)==2 and is_valid_composite_rule(tuple(names[i] for i in p)))
    for a,b in pairs:
        assert freq[a,b]==int((x[:,a]*x[:,b]).sum())
    return pairs

def clean(r):
    return {x for x in r['basket'] if not x.startswith('출동도착:')}

def compare(allp,records,end,years):
    tr=[r for r in records if r['year'] and 2020<=r['year']<=end]
    te=[r for r in records if r['year'] in years]
    cut=v.p95_threshold([p for t,p in allp if t and 2020<=t<=end])
    rules,info=v.derive_bonferroni_rules(tr,cut,verbose=False)
    old=np.array([v.pcy_points(r['basket'],rules,'max_lift',23.) for r in te])
    peak=np.array([max([1.]+[z['max_lift'] for z in rules if set(z['items'])<=r['basket']]) for r in te])
    ml=MultiLabelBinarizer()
    X=ml.fit_transform(map(clean,tr)).astype(np.int32)
    Z=ml.transform(map(clean,te)).astype(np.int32)
    pairs=candidates(X,ml.classes_)
    a,b=np.array(pairs).T
    U=X[:,a]*X[:,b]
    V=Z[:,a]*Z[:,b]
    result=dict(train=len(tr),test=len(te),threshold=cut,M=len(pairs),old_rules=len(rules),
                old_arrival=sum(any(i.startswith('출동도착:') for i in r['items']) for r in rules))
    def arrive(rows):
        return np.array([int('출동도착:7분이상' in r['basket']) for r in rows])[:,None]
    def lr(x,z):
        model=LogisticRegression(C=1.,solver='lbfgs',max_iter=500,tol=1e-6)
        return model.fit(csr_matrix(x),y).predict_proba(csr_matrix(z))[:,1]
    for t in ['prop','cas']:
        def label(rows):
            return np.array([r[t]>=cut if t=='prop' else r[t]>0 for r in rows],dtype=int)
        y,h=label(tr),label(te)
        n=U.sum(0)
        hits=y@U
        lift=hits/n/y.mean()
        p=hypergeom.sf(hits-1,len(y),y.sum(),n)
        single=(y@X)/X.sum(0)/y.mean()
        strong=np.maximum(single[a],single[b])
        observed=V.sum(0)
        future=(h@V)/np.maximum(1,observed)/h.mean()
        ss=(h@Z)/np.maximum(1,Z.sum(0))/h.mean()
        scores=dict(old=old,old_no_bonus=np.minimum(60,np.rint(23*np.log2(peak))),
            old_raw=peak,single=(Z*np.where(X.sum(0)>=15,single,0)).max(1),
            lr=lr(X,Z),lr_arrival=lr(np.c_[X,arrive(tr)],np.c_[Z,arrive(te)]),
            lr_pairs=lr(hstack([csr_matrix(X),csr_matrix(U)]),hstack([csr_matrix(Z),csr_matrix(V)])),
            tree=DecisionTreeClassifier(max_depth=4 if t=='prop' else 6,min_samples_leaf=300,random_state=42).fit(X,y).predict_proba(Z)[:,1])
        masks={'raw':lift>1,'nominal':p<.05,'separate':p<.05/len(p),'joint':p<.025/len(p)}
        retention={}
        for k,mask in masks.items():
            scores[k]=np.maximum(1.,(V*(lift*mask)).max(1))
            retention[k]=[int(mask.sum()),int((mask&(observed>0)).sum()),int((mask&(future>1)).sum()),
                          int((mask&(lift>strong)).sum()),int((mask&(lift>strong)&(future>np.maximum(ss[a],ss[b]))).sum())]
        scores['lr_joint']=lr(hstack([csr_matrix(X),csr_matrix(U[:,masks['joint']])]),hstack([csr_matrix(Z),csr_matrix(V[:,masks['joint']])]))
        bad=[r for r in rules if r['p_'+t]>=info['bonferroni_alpha']]
        result[t]=dict(base=h.mean(),positive=int(h.sum()),old_other_only=len(bad),
                      old_other_lift_above_one=sum(r['lift_'+t]>1 for r in bad),
                      retention=retention,metrics=report(scores,h,end))
        with open(ROOT/f'rules_{end}_{years[-1]}_{t}.csv','w',encoding='utf-8-sig',newline='') as file:
            wr=csv.writer(file)
            wr.writerow('A B n hits lift max_single p joint future_n future_lift future_max_single'.split())
            for j,(u,w) in enumerate(pairs):
                wr.writerow([ml.classes_[u],ml.classes_[w],n[j],hits[j],lift[j],strong[j],p[j],masks['joint'][j],observed[j],future[j] if observed[j] else '',max(ss[u],ss[w])])
    return result

def main(allp,rows):
    assert (len(allp),len(rows))==(230071,150893)
    for end,years in [(2023,[2024,2025]),(2022,[2023]),(2023,[2024]),(2024,[2025])]:
        print(end,years,flush=True)
        out=compare(allp,rows,end,years)
        (ROOT/f'eval_{end}_{years[-1]}.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')

if __name__=='__main__':
    main(*v.load_building_records(v.resolve_nfds_path()))
