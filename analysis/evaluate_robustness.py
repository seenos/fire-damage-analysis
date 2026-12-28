"""Descriptive sensitivity checks for already-selected property pairs.
Uses pinned source data without writing event-level records. No causal or
confirmatory interaction estimates; overlap weights target shared strata only.
"""
from project_paths import RESULTS
import json, hashlib
from collections import Counter
import numpy as np
from analysis.analyze import ROOT,DATA,HASH,iter_nfds_rows,parse_dt,to_float,build_pre_fire_basket,p95_threshold

MIN=5
BOOT=1000

def parse():
    if hashlib.sha256(DATA.read_bytes()).hexdigest()!=HASH:raise ValueError('source checksum mismatch')
    area_train=[];amount_train=[];rows=[]
    for r in iter_nfds_rows(DATA):
        year=parse_dt(r['RCPT_DT'].strip()).year
        p=to_float(r['PRPT_DAM_AMT'])
        if p is None:raise ValueError('missing damage')
        if year<=2023:amount_train.append(p)
        if r['FIRE_TYPE_NM'].strip()!='건축,구조물':continue
        gfa=to_float(r.get('BLDG_GFA'))
        if gfa is not None and np.isfinite(gfa) and gfa>0:
            if year<=2023:area_train.append(gfa)
        else:gfa=None
        if year<=2023:continue
        bag=tuple(sorted(i for i in build_pre_fire_basket(r)
                         if i.startswith(('장소대:','장소중:','구조(기둥벽):','건물규모:'))))
        prov=(r.get('CTPV_NM') or '').strip()
        reg=prov+'|'+(r.get('SGG_NM') or '').strip()
        rows.append((year,bag,p,gfa,prov,reg))
    bins=np.quantile(area_train,[.25,.5,.75])
    amounts=sorted(amount_train)
    thresholds={str(q):float(amounts[int(len(amounts)*q/100)]) for q in (90,99)}
    thresholds['95']=float(p95_threshold(amount_train))
    return rows,bins,thresholds

def group(bag,a,b):
    fa,fb=a.split(':')[0],b.split(':')[0]
    fields={x.split(':')[0] for x in bag}
    if not {fa,fb}<=fields:return None
    return (0 if b in bag else 1) if a in bag else (2 if b in bag else 3)

def means(n,h,minimum=MIN):
    # n and h shape (..., strata, groups); weight each stratum by the
    # smallest group size, so all groups share one weighted stratum distribution.
    w=np.min(n,axis=-1)
    w=np.where(w>=minimum,w,0)
    total=w.sum(axis=-1)
    with np.errstate(divide='ignore',invalid='ignore'):
        rates=h/np.maximum(n,1)
        m=(w[...,None]*rates).sum(axis=-2)/total[...,None]
    return m,total,w

def strata_compare(rows,cols,bins,a,b,mode,groups,cut):
    # Two-stage specification: year/province/area, then an additional
    # non-constituent building characteristic (floor or structure).
    keep=set(groups);gindex={v:i for i,v in enumerate(groups)}
    unadj=np.array([[sum(g==k for g in cols),sum(g==k and r[2]>=cut for r,g in zip(rows,cols))] for k in groups])
    collected=[]
    for r,g in zip(rows,cols):
        if g not in keep:continue
        year,bag,p,area,prov,reg=r
        if area is None or not prov:continue
        stratum=(year,prov,int(np.searchsorted(bins,area,side='right')))
        if mode=='extended':
            extra='구조(기둥벽):' if a.startswith('건물규모:') or b.startswith('건물규모:') else '건물규모:'
            value=next((x for x in bag if x.startswith(extra)),None)
            if not value:continue
            stratum+=(value,)
        collected.append((stratum,reg,gindex[g],int(p>=cut)))
    ss={v:i for i,v in enumerate(sorted({r[0] for r in collected}))}
    rr={v:i for i,v in enumerate(sorted({r[1] for r in collected}))}
    N=np.zeros((len(rr),len(ss),len(groups)),dtype=np.int32);H=np.zeros_like(N)
    for st,rg,g,y in collected:N[rr[rg],ss[st],g]+=1;H[rr[rg],ss[st],g]+=y
    n=N.sum(axis=0);h=H.sum(axis=0)
    m,total,w=means(n,h)
    out={'raw_counts':unadj.tolist(),'complete_counts':n.sum(axis=0).tolist(),'overlap_counts':n[w>0].sum(axis=0).tolist(),
         'overlap_strata':int(np.sum(w>0)),'all_strata':len(ss),'matched_weight_per_group':int(total),'geographic_clusters':len(rr)}
    if total==0:return {**out,'weighted_rates':None,'contrast':None,'cluster_ci':None}
    # Pair: AB minus constituent-only. Four groups: additive contrast AB-A-B+neither.
    coeff=np.array([1,-1] if len(groups)==2 else [1,-1,-1,1])
    out['weighted_rates']=m.tolist();out['contrast']=float(m@coeff)
    # Recompute overlap weights in each region-cluster bootstrap replicate.
    rng=np.random.default_rng(42);weights=rng.multinomial(len(rr),np.full(len(rr),1/len(rr)),size=BOOT)
    bn=(weights@N.reshape(len(rr),-1)).reshape(BOOT,len(ss),len(groups))
    bh=(weights@H.reshape(len(rr),-1)).reshape(BOOT,len(ss),len(groups))
    bm,tot,_=means(bn,bh);valid=tot>0
    out['cluster_ci']=np.quantile(bm[valid]@coeff,[.025,.975]).tolist() if valid.any() else None
    out['bootstrap_valid']=int(valid.sum())
    return out

def main():
    rows,bins,thresholds=parse()
    results=json.loads((RESULTS/'results.json').read_text(encoding='utf8'))
    pairs=[r for r in results['targets']['prop'] if r['stable']]
    cut=thresholds['95'];assert cut==results['cut'] and len(rows)==results['test']
    output={'scope':'2024–25 retrospective stable pairs; not causal, no new discoveries','area_train_quartiles':bins.tolist(),'thresholds_thousand_krw':thresholds,
            'min_per_group_per_stratum':MIN,'cluster_bootstrap_replicates':BOOT,
            'area_missing_or_nonpositive':sum(r[3] is None for r in rows),'n':len(rows),'pairs':[]}
    for r in pairs:
        a,b=r['a'],r['b'];cols=[group(x[1],a,b) for x in rows]
        raw={}
        for q,t in sorted(thresholds.items()):
            groups=[[sum(g==k for g in cols),sum(g==k and x[2]>=t for x,g in zip(rows,cols))] for k in range(4)]
            rates=[h/n if n else None for n,h in groups]
            raw[q]={'groups':groups,'rates':rates,'ab_minus_a_only':rates[0]-rates[1],'ab_minus_b_only':rates[0]-rates[2],
                    'additive_contrast':rates[0]-rates[1]-rates[2]+rates[3]}
        assert raw['95']['groups'][:3]==r['test']['groups']
        stages={}
        for m in ('basic','extended'):
            stages[m]={}
            for label,g in [('ab_vs_a_only',(0,1)),('ab_vs_b_only',(0,2)),('four_group_additive',(0,1,2,3))]:
                stages[m][label]=strata_compare(rows,cols,bins,a,b,m,g,cut)
        output['pairs'].append({'a':a,'b':b,'threshold_sensitivity':raw,'adjusted':stages})
        print(a,b,'raw95',raw['95']['ab_minus_a_only'],raw['95']['ab_minus_b_only'],'extended',
              [(k,round(v['contrast'],4) if v['contrast'] is not None else None,v['overlap_counts'],v['cluster_ci']) for k,v in stages['extended'].items()],flush=True)
    (RESULTS/'robustness-evaluation.json').write_text(json.dumps(output,ensure_ascii=False,indent=2,allow_nan=False)+'\n',newline='\n',encoding='utf8')
if __name__=='__main__':
    import sys
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf8')
    main()
