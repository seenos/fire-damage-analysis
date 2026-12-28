"""Retrospective decision-aligned model comparison; no raw events exported.
Select by 2023 development precision@10% after fitting 2020–22, then refit
through 2023 and evaluate 2024–25. Those later years were already inspected
in prior project work: this is not a fresh independent holdout.
"""
from project_paths import RESULTS
from collections import Counter
import json
import numpy as np
from scipy.sparse import csr_matrix
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, average_precision_score
from sklearn.preprocessing import MultiLabelBinarizer
from sklearn.tree import DecisionTreeClassifier
from analysis.analyze import ROOT, DATA, load, discover, iter_nfds_rows, parse_dt, to_float, p95_threshold
from analysis.train import take

NAMES=('single','pairs','cart','profile30')
QUOTAS=(5,10,20)
MIN_PROFILE=30
BOOT=1000

def data():
    rows,cut=load()
    amounts=[];regions=[];i=0
    for r in iter_nfds_rows(DATA):
        year=parse_dt(r['RCPT_DT'].strip()).year; prop=to_float(r['PRPT_DAM_AMT'])
        if year<=2022:amounts.append(prop)
        if r['FIRE_TYPE_NM'].strip()!='건축,구조물':continue
        assert (year,prop,to_float(r['HNL_DAM_CNT']))==(rows[i][0],rows[i][2],rows[i][3])
        regions.append((r.get('CTPV_NM') or '').strip()+'|'+(r.get('SGG_NM') or '').strip());i+=1
    assert i==len(rows)
    return rows,np.array(regions),p95_threshold(amounts),cut

def predictions(train, test, cut):
    bags=[r[1] for r in train]; tb=[r[1] for r in test]
    n=Counter(bags)
    supported={b for b,v in n.items() if len(b)==4 and v>=MIN_PROFILE}
    mask=np.array([b in supported for b in tb])
    # All models use the same training and evaluation eligibility definition.
    testbags=[b for b,ok in zip(tb,mask) if ok]
    y=np.array([int(r[2]>=cut) for r in train]); h=np.array([int(r[2]>=cut) for r,ok in zip(test,mask) if ok])
    ml=MultiLabelBinarizer();X=ml.fit_transform(bags).astype(np.int32)
    Z=ml.transform(testbags).astype(np.int32)
    index={x:i for i,x in enumerate(ml.classes_)}
    pair=discover(bags)
    a,b=np.array([(index[u],index[v]) for u,v in pair]).T
    Xp=np.c_[X,X[:,a]*X[:,b]];Zp=np.c_[Z,Z[:,a]*Z[:,b]]
    pred={}
    for name,x,z in [('single',X,Z),('pairs',Xp,Zp)]:
        m=LogisticRegression(C=1,max_iter=500,tol=1e-6).fit(csr_matrix(x),y)
        pred[name]=m.predict_proba(csr_matrix(z))[:,1]
    pred['cart']=DecisionTreeClassifier(max_depth=4,min_samples_leaf=300,random_state=42).fit(X,y).predict_proba(Z)[:,1]
    # Fixed 30 prior pseudo-observations toward overall training fire severity.
    # No hyperparameter optimized using validation outcomes. Candidate, not a new default.
    hits=Counter(b for b,v in zip(bags,y) if v)
    pred['profile30']=np.array([(hits[b]+30*y.mean())/(n[b]+30) for b in testbags])
    return mask,h,pred,{'train':len(train),'test':len(test),'eligible':int(mask.sum()),'profiles':len(supported),'cutoff_thousand_krw':cut,'pcy_pairs':len(pair)}

def rate(y,s,k):
    if k<=0 or k>len(y):raise ValueError('invalid quota')
    return float(take(s,k)@y/k)

def metrics(y,pred):
    out={}
    for name,s in pred.items():
        z={'auc':float(roc_auc_score(y,s)),'average_precision':float(average_precision_score(y,s))}
        for q in QUOTAS:z['top'+str(q)]=rate(y,s,len(y)*q/100)
        z['top100']=rate(y,s,min(100,len(y)))
        k=len(y)*.1;t=np.sort(s)[-int(np.ceil(k))]
        z['top10_boundary']={'strictly_above':int(np.sum(s>t)),'tied_at_boundary':int(np.sum(s==t))}
        out[name]=z
    return out

def cluster_bootstrap(y,pred,regions,quota=.10):
    # Cluster resampling by recorded province+municipality. This is a sensitivity
    # check; geography is not a substitute for a unique building ID.
    rg,gi=np.unique(regions,return_inverse=True);gi=gi.ravel()
    rng=np.random.default_rng(42)
    weights=rng.multinomial(len(rg),np.full(len(rg),1/len(rg)),size=BOOT)
    counts=np.bincount(gi,minlength=len(rg))
    k=(weights@counts)*quota
    res={}
    for name,s in pred.items():
        _,ix=np.unique(s,return_inverse=True);ix=ix.ravel();m=int(ix.max())+1
        n=np.zeros((len(rg),m),dtype=np.int64);hits=np.zeros_like(n)
        np.add.at(n,(gi,ix),1);np.add.at(hits,(gi,ix),y)
        num=(weights@n)[:,::-1];h=(weights@hits)[:,::-1]
        frac=np.clip((k[:,None]-num.cumsum(axis=1)+num)/np.maximum(num,1),0,1)
        res[name]=np.sum(frac*h,axis=1)/k
    return {'clusters':len(rg),'replicates':BOOT,'delta_vs_pairs_ci':{name:np.quantile(v-res['pairs'],[.025,.975]).tolist() for name,v in res.items()}}

def stage(rows,regions,stop,cut):
    train=[r for r in rows if r[0]<=stop]
    test=[r for r in rows if r[0]>stop and (stop==2023 or r[0]==2023)]
    idx=np.array([r[0]>stop and (stop==2023 or r[0]==2023) for r in rows])
    mask,y,pred,info=predictions(train,test,cut)
    years=np.array([r[0] for r,ok in zip(test,mask) if ok])
    reg=regions[idx][mask]
    # Missing and rare profiles can have different damage outcomes; quantify
    # this without assigning them a score or exporting any raw records.
    coverage={}
    for name,select in [('eligible',mask),('missing_features',np.array([len(r[1])<4 for r in test])),('rare_complete',~mask & np.array([len(r[1])==4 for r in test]))]:
        sub=[r for r,ok in zip(test,select) if ok]
        coverage[name]={'n':len(sub),'property_hits':sum(r[2]>=cut for r in sub),'casualty_hits':sum(r[3]>0 for r in sub)}
    assert sum(v['n'] for v in coverage.values())==len(test)
    out={'info':info,'positive':int(y.sum()),'base_rate':float(y.mean()),'coverage':coverage,'overall':metrics(y,pred),
         'by_year':{},'bootstrap':cluster_bootstrap(y,pred,reg)}
    for year in sorted(set(years)):
        sel=years==year
        out['by_year'][str(year)]=metrics(y[sel],{k:v[sel] for k,v in pred.items()})
    # Reallocation within the same global 10% quota, not individual building effects.
    out['selection_change']={}
    incumbent=take(pred['pairs'],len(y)*.1)
    for name,s in pred.items():
        w=take(s,len(y)*.1);d=w-incumbent
        out['selection_change'][name]={'added_hits':float(np.maximum(d,0)@y),'lost_hits':float(np.maximum(-d,0)@y),'net_hits':float(d@y)}
    return out

def main():
    rows,regions,dev_cut,final_cut=data()
    dev=stage(rows,regions,2022,dev_cut)
    # Pre-declared principle: select the candidate by development precision@10%;
    # AUC then name only break a true tie. Do not select by the final outcomes.
    winner=max(NAMES,key=lambda n:(dev['overall'][n]['top10'],dev['overall'][n]['auc'],n))
    test=stage(rows,regions,2023,final_cut)
    result={'primary':'precision among top 10% eligible already-recorded fires (ties fractionally allocated)','dev_selected':winner,'development_2023':dev,'retrospective_2024_2025':test}
    (RESULTS/'selection-evaluation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+'\n',newline='\n',encoding='utf8')
    for n,x in [('2023',dev),('2024–25',test)]:
        print(n,x['info'],'selected development:',winner,'base',round(x['base_rate'],4))
        for k,v in x['overall'].items():print(k,*[round(v[m],6) for m in ('auc','average_precision','top5','top10','top20','top100')],x['bootstrap']['delta_vs_pairs_ci'][k],x['selection_change'][k]['net_hits'])
if __name__=='__main__':
    from project_paths import utf8_stdout
    utf8_stdout()
    main()
