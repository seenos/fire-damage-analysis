"""Retrospective GIS input-scope sensitivity; no refitting on restricted cohort.
Run from repo root: python -m analysis.evaluate_gis_scope [--data PATH].
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import numpy as np
from scipy.sparse import csr_matrix
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import MultiLabelBinarizer
from analysis import analyze
from analysis.train import take, evaluate
from project_paths import RESULTS
from web.live_map import attrs, USE_NAMES, WALL_NAMES, WALL_CODES

def numeric_categories():
    # The real parser accepts exact five-digit special cases and two-digit
    # code prefixes. Enumerating both finite domains avoids hardcoding labels.
    uses={attrs({'usability':f'{i:02d}'})[0] for i in range(100)}
    uses.update(attrs({'usability':f'{i:05d}'})[0] for i in range(100000))
    walls={attrs({'strct_cd':code})[1] for code in WALL_CODES}
    return sorted(uses-{''}),sorted(walls-{''})

def code_compatible(bag,uses,walls):
    fields=dict(i.split(':',1) for i in bag)
    return fields.get('장소중') in uses and fields.get('구조(기둥벽)') in walls

def metric(y,s):
    k=len(y)*.1
    return {'auc':float(roc_auc_score(y,s)), 'precision_at_10pct':float(take(s,k)@y/k)}

def calculate(rows,cut):
    train=[r for r in rows if r[0]<=2023]
    test=[r for r in rows if r[0]>2023]
    bags=[r[1] for r in train]
    n=Counter(bags)
    supported={b for b,v in n.items() if len(b)==4 and v>=30}
    broad=np.array([r[1] in supported for r in test])
    use,wall=numeric_categories()
    narrow=broad & np.array([code_compatible(r[1],use,wall) for r in test])
    excluded=[dict(r[1][i].split(':',1) for i in range(len(r[1]))) for r,m in zip(test,broad & ~narrow) if m]
    unsupported_use=sum(x['장소중'] not in use for x in excluded)
    unsupported_wall=sum(x['구조(기둥벽)'] not in wall for x in excluded)
    out={'definition':'Training-supported four-feature NFDS fire profiles (>=30 train records); subset with numeric GIS parser-compatible use and wall categories only. Category proxy, no GIS identity join. Explicit text mappings still exist.',
         'train_n':len(train),'test_n':len(test),'cutoff_thousand_krw':cut,
         'numeric_use_categories':use,'numeric_wall_categories':wall,
         'explicit_name_use_categories': sorted(set(USE_NAMES.values())),
         'explicit_name_wall_categories': sorted(set(WALL_NAMES.values())),
         'counts':{'broad':int(broad.sum()),'numeric_code_proxy':int(narrow.sum()),'excluded':len(excluded),
           'unsupported_numeric_use':unsupported_use,'unsupported_numeric_wall':unsupported_wall,
           'both':unsupported_use+unsupported_wall-len(excluded),
           'excluded_by_use':dict(Counter(x['장소중'] for x in excluded if x['장소중'] not in use)),
           'excluded_by_wall':dict(Counter(x['구조(기둥벽)'] for x in excluded if x['구조(기둥벽)'] not in wall))},'targets':{}}
    ml=MultiLabelBinarizer();X=ml.fit_transform(bags).astype(np.int32)
    Z=ml.transform(r[1] for r in test).astype(np.int32)
    index={x:i for i,x in enumerate(ml.classes_)}
    pairs=analyze.discover(bags)
    a,b=np.array([(index[u],index[v]) for u,v in pairs]).T
    Xp=np.c_[X,X[:,a]*X[:,b]]; Zp=np.c_[Z,Z[:,a]*Z[:,b]]
    for target in ('prop','cas'):
        labels=lambda rs:np.array([int(p>=cut if target=='prop' else c>0) for _,_,p,c in rs])
        y,h=labels(train),labels(test)
        scores={}
        for name,x,z in [('single',X,Z),('pairs',Xp,Zp)]:
            m=LogisticRegression(C=1.,max_iter=500,tol=1e-6).fit(csr_matrix(x),y)
            scores[name]=m.predict_proba(csr_matrix(z))[:,1]
        out['targets'][target]={}
        for name,mask in [('broad',broad),('numeric_code_proxy',narrow)]:
            paired=evaluate(h[mask],{model:s[mask] for model,s in scores.items()})
            out['targets'][target][name]={'delta_auc_pairs_minus_single_95ci':paired['delta_auc'],'delta_precision_at_10pct_pairs_minus_single_bootstrap_95ci':paired['delta_top10_ci'],'n':int(mask.sum()),'positive':int(h[mask].sum()),'base_rate':float(h[mask].mean()),
                **{model:metric(h[mask],s[mask]) for model,s in scores.items()}}
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data',type=Path,default=analyze.DATA)
    p.add_argument('--output',type=Path,default=RESULTS/'gis-scope-evaluation.json')
    args=p.parse_args()
    analyze.DATA=args.data
    rows,cut=analyze.load() # raw source SHA256 checked in load()
    out=calculate(rows,cut)
    args.output.write_text(json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8',newline='\n')
    print(json.dumps(out,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
