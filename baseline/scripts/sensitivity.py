"""Sensitivity to cohort definition. No time, weather, roof or dispatch variables."""
from evaluate_improvements import *
from scripts.mine_pcy_rules import iter_nfds_rows,col
from collections import Counter
from scipy.stats import rankdata
import hashlib

def delong(y,a,b):
    def influence(s):
        pos,neg=s[y==1],s[y==0]
        def mid(x,z):
            z=np.sort(z)
            return (z.searchsorted(x)+z.searchsorted(x,'right'))/(2*len(z))
        return mid(pos,neg),1-mid(neg,pos)
    diff=roc_auc_score(y,a)-roc_auc_score(y,b)
    se=math.sqrt(sum(np.var(u-w,ddof=1)/len(u) for u,w in zip(influence(a),influence(b))))
    return [diff,diff-1.96*se,diff+1.96*se]

def run():
    path=v.resolve_nfds_path()
    assert hashlib.sha256(path.read_bytes()).hexdigest()=='f17bc5dd9e1930ccd3c5507360ea3803770030a5ae27702b766b7250d11ffa56'
    allp,rows=v.load_building_records(path)
    types=Counter()
    miss=Counter()
    cohort=[]
    from scripts.mine_pcy_rules import build_pre_fire_basket
    for row in iter_nfds_rows(path):
        l,m=row['FCLT_PLC_LCLSF_NM'].strip(),row['FCLT_PLC_MCLSF_NM'].strip()
        if l in {'자동차,철도차량','임야',''} or m=='야외' or len(build_pre_fire_basket(row))<2: continue
        t=row['FIRE_TYPE_NM'].strip()
        types[t]+=1
        for key in ('PRPT_DAM_AMT','HNL_DAM_CNT','BLDG_STRCTR_NM','GRND_NOFL'):
            if not row[key].strip(): miss[key]+=1
        cohort.append(t=='건축,구조물')
    assert len(cohort)==len(rows)
    out=dict(types=types,missing=miss)
    cut=v.p95_threshold([p for t,p in allp if t<=2023])
    for strict in [False,True]:
        records=[r for r,ok in zip(rows,cohort) if ok or not strict]
        tr=[r for r in records if r['year']<=2023]
        te=[r for r in records if r['year']>2023]
        d=out[str(strict)]=dict(train=len(tr),test=len(te))
        def static(r):return {i for i in r['basket'] if i.startswith(('장소대:','장소중:','건물규모:','구조(기둥벽):'))}
        for name,func in [('static',static),('context',clean)]:
            ml=MultiLabelBinarizer()
            x=ml.fit_transform(map(func,tr)).astype(np.int32)
            z=ml.transform(map(func,te)).astype(np.int32)
            pairs=candidates(x,ml.classes_)
            a,b=np.array(pairs).T
            u,w=x[:,a]*x[:,b],z[:,a]*z[:,b]
            for target in ['prop','cas']:
                labels=lambda data:np.array([int(r['prop']>=cut if target=='prop' else r['cas']>0) for r in data])
                y,h=labels(tr),labels(te)
                pred=[]
                for xx,zz in [(x,z),(np.c_[x,u],np.c_[z,w])]:
                    model=LogisticRegression(C=1.,max_iter=500,tol=1e-6).fit(csr_matrix(xx),y)
                    pred.append(model.predict_proba(csr_matrix(zz))[:,1])
                d[name+target]=dict(single=v.summarize(pred[0].tolist(),h.tolist()),pairs=v.summarize(pred[1].tolist(),h.tolist()),delta=delong(h,*pred[::-1]))
                if strict and name=='static':
                    terms=[[i] for i in ml.classes_]+[[ml.classes_[i],ml.classes_[j]] for i,j in pairs]
                    logits=model.decision_function(csr_matrix(np.c_[x,u]))
                    data=dict(terms=terms,coef=model.coef_[0].tolist(),bias=model.intercept_[0],quantiles=np.percentile(logits,range(1,100)).tolist())
                    (ROOT/f'model_{target}.json').write_text(json.dumps(data,ensure_ascii=False),encoding='utf8')
        (ROOT/'sensitivity.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
if __name__=='__main__':run()
