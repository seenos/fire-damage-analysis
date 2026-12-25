"""Frozen 2020–23 models and retrospective validation. No raw event export."""
from project_paths import RESULTS
import json, sys
from collections import Counter
from analysis.analyze import ROOT, load, discover
sys.path.insert(0,str(ROOT/'baseline/scripts'))
from sensitivity import delong
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import MultiLabelBinarizer
from sklearn.tree import DecisionTreeClassifier
from sklearn.metrics import roc_auc_score
from scipy.sparse import csr_matrix

def take(scores,k):
    # Split the last tie evenly. All identical feature rows have identical weights.
    t=np.sort(scores)[-int(np.ceil(k))]
    return (scores>t).astype(float)+(scores==t)*(k-(scores>t).sum())/(scores==t).sum()

def evaluate(y,pred):
    out={'n':len(y),'positive':int(y.sum()),'base':y.mean()}
    for name,s in pred.items():
        out[name]={'auc':roc_auc_score(y,s),'top100':float(take(s,100)@y)}
        for q in [5,10,20]:
            k=len(y)*q/100
            out[name][str(q)]=float(take(s,k)@y/k)
    a,b=pred['single'],pred['pairs']
    out['delta_auc']=delong(y,b,a)
    diff=take(b,len(y)*.1)-take(a,len(y)*.1)
    out['added_hits']=float(np.maximum(0,diff)@y)
    out['lost_hits']=float(np.maximum(0,-diff)@y)
    # Paired multinomial bootstrap over distinct score pairs and outcomes.
    values,count=np.unique(np.c_[a,b,y],axis=0,return_counts=True)
    weights=np.random.default_rng(42).multinomial(len(y),count/len(y),size=1000)
    def boot(col):
        _,ix=np.unique(values[:,col],return_inverse=True)
        ix=ix.ravel()
        k=.1*len(y)
        res=[]
        for w in weights:
            n=np.bincount(ix,weights=w)[::-1]
            hits=np.bincount(ix,weights=w*values[:,2])[::-1]
            frac=np.clip((k-n.cumsum()+n)/np.maximum(n,1),0,1)
            res.append(float(frac@hits/k))
        return np.array(res)
    out['delta_top10_ci']=np.quantile(boot(1)-boot(0),[.025,.975]).tolist()
    return out

def main():
    rows,cut=load()
    train=[r for r in rows if r[0]<=2023]
    test=[r for r in rows if r[0]>2023]
    bags=[r[1] for r in train]
    freq=Counter(bags)
    # A deployable input has known category, use, wall, and floor band.
    supported={b for b,n in freq.items() if len(b)==4 and n>=30}
    ml=MultiLabelBinarizer()
    X=ml.fit_transform(bags).astype(np.int32)
    Z=ml.transform(r[1] for r in test).astype(np.int32)
    index={x:i for i,x in enumerate(ml.classes_)}
    pairs=discover(bags)
    a,b=np.array([(index[u],index[v]) for u,v in pairs]).T
    Xp=np.c_[X,X[:,a]*X[:,b]]
    Zp=np.c_[Z,Z[:,a]*Z[:,b]]
    terms=[[i] for i in ml.classes_]+[list(p) for p in pairs]
    mask=np.array([r[1] in supported for r in test])
    out={'train':len(train),'cut':cut,'available':int(mask.sum()),'total':len(test),
         'fields_known':sum(len(r[1])==4 for r in test),'profiles':len(supported)}
    library={bag:dict(items=list(bag),n=freq[bag]) for bag in sorted(supported)}
    for target in ['prop','cas']:
        lab=lambda data:np.array([int(p>=cut if target=='prop' else c>0) for _,_,p,c in data])
        y,h=lab(train),lab(test)
        pred={}
        for name,x,z in [('single',X,Z),('pairs',Xp,Zp)]:
            m=LogisticRegression(C=1.,max_iter=500,tol=1e-6).fit(csr_matrix(x),y)
            pred[name]=m.predict_proba(csr_matrix(z))[:,1]
            if name==('pairs' if target=='prop' else 'single'):
                logits=np.round(m.decision_function(csr_matrix(x)),9)
                for bag,entry in library.items():
                    value=round(m.intercept_[0]+sum(w for w,t in zip(m.coef_[0],terms) if set(t)<=set(bag)),9)
                    matches=np.array([i for i,row in enumerate(bags) if row==bag])
                    assert np.allclose(logits[matches],value)
                    entry[target]=dict(rank=round(100*((logits<value).mean()+.5*(logits==value).mean()),1),
                                       hits=int(y[matches].sum()))
        pred['cart']=DecisionTreeClassifier(max_depth=4 if target=='prop' else 6,min_samples_leaf=300,random_state=42).fit(X,y).predict_proba(Z)[:,1]
        out[target]={}
        for name,sel in [('full',np.ones(len(test),bool)),('eligible',mask)]+[(str(t),mask & np.array([r[0]==t for r in test])) for t in [2024,2025]]:
            out[target][name]=evaluate(h[sel],{k:v[sel] for k,v in pred.items()})
        # Allocate the same 10% quota across all eligible rows, then attribute swaps.
        gains=take(pred['pairs'][mask],mask.sum()*.1)-take(pred['single'][mask],mask.sum()*.1)
        uses=np.array([r[1][-1] for r,ok in zip(test,mask) if ok])
        out[target]['by_use']={}
        for use in sorted(set(uses)):
            keep=uses==use
            out[target]['by_use'][use]=dict(n=int(keep.sum()),positive=int(h[mask][keep].sum()),
                added=float(np.maximum(0,gains[keep])@h[mask][keep]),
                lost=float(np.maximum(0,-gains[keep])@h[mask][keep]))
        print(target,out[target]['by_use'],flush=True)
    for path,data in [('profiles.json',list(library.values())),('evaluation.json',out)]:
        (RESULTS/path).write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False),newline='\n',encoding='utf8')

if __name__=='__main__':main()
