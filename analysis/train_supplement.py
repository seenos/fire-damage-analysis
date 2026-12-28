"""Exploratory supplement for newly supported GIS classes. Main models stay frozen."""
from collections import Counter
import hashlib
import json
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import MultiLabelBinarizer
from analysis.analyze import DATA, HASH, iter_nfds_rows, parse_dt, p95_threshold, to_float
from project_paths import RESULTS

EXTRA_USES = {'숙박시설','노유자시설'}
EXTRA_WALLS = {'블록조','철골철근콘크리트조'}
USES = EXTRA_USES | {'단독주택','공동주택','판매시설','공장시설','창고시설','교육시설','음식점','일반업무'}
WALLS = EXTRA_WALLS | {'목조','철골조','벽돌조','샌드위치패널조','철근콘크리트조'}

def group(r):
    use = r['FCLT_PLC_MCLSF_NM'].strip()
    if use in ('학교','연구,학원') and r['FCLT_PLC_LCLSF_NM'].strip()=='교육시설':
        use='교육시설'
    wall=r['BLDG_STRCTR_NM'].strip()
    # 블럭/블록 is a spelling variant; do not collapse cement/facing brick or mixed construction.
    if wall=='블럭조':wall='블록조'
    h=to_float(r['GRND_NOFL'])
    band=0 if not h or not h.is_integer() or not 1<=h<200 else 1 if h<=2 else 3 if h<=5 else 6
    return (use if use in USES else '',wall if wall in WALLS else '',band)

def auc_report(truth,ranks,seed):
    """Stratified event bootstrap on fixed displayed scores, ties count half."""
    truth=np.asarray(truth,dtype=bool)
    result=dict(n=len(truth),positive=int(truth.sum()),auc=None,ci95=None)
    if not truth.any() or truth.all():return result
    _,idx=np.unique(ranks,return_inverse=True)
    rng=np.random.default_rng(seed)
    def draw(mask):
        counts=np.bincount(idx[mask],minlength=int(idx.max())+1)
        return rng.multinomial(int(counts.sum()),counts/counts.sum(),size=2000)
    pos,neg=draw(truth),draw(~truth)
    wins=(pos*(neg.cumsum(axis=1)-0.5*neg)).sum(axis=1)
    samples=wins/(int(truth.sum())*int((~truth).sum()))
    result.update(auc=round(float(roc_auc_score(truth,ranks)),5),
                  ci95=np.quantile(samples,[.025,.975]).round(5).tolist())
    return result

def main():
    if hashlib.sha256(DATA.read_bytes()).hexdigest()!=HASH:
        raise ValueError('Source checksum mismatch')
    rows=[]; amounts=[]
    for r in iter_nfds_rows(DATA):
        year=parse_dt(r['RCPT_DT'].strip()).year
        train=year<=2023
        amount=to_float(r['PRPT_DAM_AMT'])
        if train:amounts.append(amount)
        if r['FIRE_TYPE_NM'].strip()=='건축,구조물':
            rows.append((year,group(r),amount,to_float(r['HNL_DAM_CNT'])))
    cut=p95_threshold(amounts)
    train=[r for r in rows if r[0]<=2023]
    freq=Counter(r[1] for r in train)
    selected=sorted(k for k,n in freq.items() if n>=30 and all(k) and
                    (k[0] in EXTRA_USES or k[1] in EXTRA_WALLS))
    profiles={k:dict(attrs=list(k),n=freq[k],supplement=True) for k in selected}
    test=[r for r in rows if r[0]>2023 and r[1] in profiles]
    X=MultiLabelBinarizer().fit_transform([[f'{i}:{v}' for i,v in enumerate(k)] for _,k,_,_ in train])
    indices={k:i for i,(_,k,_,_) in enumerate(train)}
    report=dict(cut=cut,train_n=len(train),evaluation_n=len(test),evaluation={})
    for target in ('prop','cas'):
        def labels(data):
            return np.array([a>=cut if target=='prop' else b>0 for _,_,a,b in data])
        y=labels(train)
        logits=LogisticRegression(max_iter=500,tol=1e-6).fit(X,y).decision_function(X).round(9)
        hits=Counter(r[1] for r,hit in zip(train,y) if hit)
        for k,p in profiles.items():
            v=logits[indices[k]]
            rank=100*((logits<v).mean()+0.5*(logits==v).mean())
            p[target]=dict(rank=round(float(rank),1),hits=hits[k])
        truth=labels(test)
        ranks=[profiles[r[1]][target]['rank'] for r in test]
        report['evaluation'][target]=dict(positive=int(truth.sum()),auc=round(float(roc_auc_score(truth,ranks)),5) if len(set(truth))==2 else None)
        for year in (2024,2025):
            subset=[r for r in test if r[0]==year]
            actual=labels(subset)
            scores=[profiles[r[1]][target]['rank'] for r in subset]
            report.setdefault('years',{}).setdefault(str(year),{})[target]=auc_report(
                actual,scores,year*10+int(target=='cas'))
            totals=Counter(r[1] for r in subset)
            outcomes=Counter(r[1] for r,y0 in zip(subset,actual) if y0)
            for k,p in profiles.items():
                p[target].setdefault('years',{})[str(year)]=[totals[k],outcomes[k]]
    report['profiles']=list(profiles.values())
    (RESULTS/'supplement.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8',newline='\n')
    print(report['train_n'],len(profiles),len(test),report['evaluation'])

if __name__=='__main__':main()
