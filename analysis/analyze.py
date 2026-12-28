"""Retrospective validation of pair enrichment against both constituent groups."""
from pathlib import Path
import sys, json, hashlib, math
from collections import Counter
from scipy.stats import fisher_exact
from project_paths import ROOT, RESULTS
sys.path.insert(0,str(ROOT/'baseline'))
from scripts.mine_pcy_rules import (iter_nfds_rows, parse_dt, build_pre_fire_basket,
                                     is_valid_composite_rule, pcy, to_float)
from scripts.mine_pcy_bonferroni_rules import p95_threshold

DATA=ROOT/'baseline/data/소방청_화재현황_2020_2025.csv.gz'
HASH='f17bc5dd9e1930ccd3c5507360ea3803770030a5ae27702b766b7250d11ffa56'
def load():
    if hashlib.sha256(DATA.read_bytes()).hexdigest()!=HASH:
        raise ValueError('원본 데이터 해시 불일치')
    train_amounts=[]
    rows=[]
    for r in iter_nfds_rows(DATA):
        year=parse_dt(r['RCPT_DT'].strip()).year
        prop=to_float(r['PRPT_DAM_AMT'])
        cas=to_float(r['HNL_DAM_CNT'])
        if prop is None or cas is None: raise ValueError('피해값 결측')
        if year<=2023: train_amounts.append(prop)
        if r['FIRE_TYPE_NM'].strip()!='건축,구조물':continue
        items=tuple(sorted(i for i in build_pre_fire_basket(r)
                       if i.startswith(('장소대:','장소중:','구조(기둥벽):','건물규모:'))))
        rows.append((year,items,prop,cas))
    return rows,p95_threshold(train_amounts)

def discover(bags):
    names=sorted(set().union(*map(set,bags)))
    index={v:i for i,v in enumerate(names)}
    counts,_=pcy([tuple(sorted(index[i] for i in bag)) for bag in bags],math.ceil(len(bags)*.005))
    return sorted((names[a],names[b]) for key in counts if len(key)==2
                  for a,b in [key] if is_valid_composite_rule((names[a],names[b])))

def test_pair(groups):
    n,h=groups[0]
    if any(not size for size,_ in groups): return 1.
    return max(float(fisher_exact([[h,n-h],[k,m-k]],alternative='greater').pvalue)
               for m,k in groups[1:])

def compare(counts,a,b):
    # Only encoded, map-supported categories are included in controls.
    # Missing AND known-but-unsupported categories are excluded, never treated as absence.
    fa,fb=a.split(':')[0],b.split(':')[0]
    total=[[0,0] for _ in range(3)]
    for (bag,y),n in counts.items():
        fields={x.split(':')[0] for x in bag}
        if not {fa,fb}<=fields: continue
        if a not in bag and b not in bag:continue
        group=0 if a in bag and b in bag else (1 if a in bag else 2)
        total[group][0]+=n
        total[group][1]+=n*int(y)
    rates=[h/n if n else None for n,h in total]
    gap=None if None in rates else rates[0]-max(rates[1:])
    return dict(groups=total,gap=gap,p=test_pair(total))

def main():
    rows,cut=load()
    train=[bag for year,bag,*_ in rows if year<=2023]
    if (len(train),len(rows),cut)!=(99473,148338,35492):raise ValueError('표본 불일치')
    pairs=discover(train)
    limit=.05/(2*len(pairs))
    out=dict(train=len(train),test=len(rows)-len(train),cut=cut,pairs=len(pairs),alpha=limit,targets={})
    for t in ['prop','cas']:
        counts={k:Counter() for k in ['train','test','2024','2025']}
        for year,bag,p,c in rows:
            key=(bag,p>=cut if t=='prop' else c>0)
            counts['train' if year<=2023 else 'test'][key]+=1
            if year>2023: counts[str(year)][key]+=1
        rules=[]
        for a,b in pairs:
            perf={k:compare(count,a,b) for k,count in counts.items()}
            selected=perf['train']['p']<limit
            replicated=selected and perf['test']['p']<limit
            stable=replicated and all((perf[k]['gap'] or 0)>0 for k in ['2024','2025'])
            rules.append(dict(a=a,b=b,selected=selected,replicated=replicated,stable=stable,**perf))
        rules.sort(key=lambda r:(not r['selected'],r['train']['p'],r['a'],r['b']))
        out['targets'][t]=rules
        print(t,len(pairs),[sum(r[k] for r in rules) for k in ['selected','replicated','stable']])
        print([(r['a'],r['b'],r['test']['groups']) for r in rules if r['stable']][:4])
    (RESULTS/'results.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),newline='\n',encoding='utf8')

if __name__=='__main__': main()
