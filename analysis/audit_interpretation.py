"""Reproduce descriptive limitations without altering model or deployed results."""
from collections import Counter, defaultdict
import json
from analysis.analyze import DATA, load
from scripts.mine_pcy_rules import iter_nfds_rows,parse_dt,to_float

def main():
    rows,cut=load()
    years=defaultdict(Counter)
    groups=defaultdict(Counter)
    for year,bag,p,_ in rows:
        years[year]['n']+=1
        years[year]['large']+=int(p>=cut)
        fields={x.split(':',1)[0] for x in bag}
        if year>=2024 and {'구조(기둥벽)','장소대'}<=fields:
            label=('steel' if '구조(기둥벽):철골조' in bag else 'other_wall')+'+'+('industrial' if '장소대:산업시설' in bag else 'other_use')
            groups[label]['n']+=1
            groups[label]['large']+=int(p>=cut)
    def rates(counts):
        return {str(k):dict(v,rate=v['large']/v['n']) for k,v in sorted(counts.items())}
    g=rates(groups)
    rate=lambda key:g[key]['rate']
    ab=rate('steel+industrial')
    expected=rate('steel+other_use')+rate('other_wall+industrial')-rate('other_wall+other_use')
    # Wider descriptive universe: raw nonempty major incident use and wall
    # labels, irrespective of whether the map supports those categories.
    wide=defaultdict(Counter)
    restaurants=0
    for r in iter_nfds_rows(DATA):
        if r['FIRE_TYPE_NM'].strip()!='건축,구조물':continue
        restaurants+=int(r['FCLT_PLC_MCLSF_NM'].strip()=='음식점')
        if parse_dt(r['RCPT_DT'].strip()).year<2024:continue
        u,w=r['FCLT_PLC_LCLSF_NM'].strip(),r['BLDG_STRCTR_NM'].strip()
        if not u or not w:continue
        label=('steel' if w=='철골조' else 'other_wall')+'+'+('industrial' if u=='산업시설' else 'other_use')
        wide[label]['n']+=1
        wide[label]['large']+=int(to_float(r['PRPT_DAM_AMT'])>=cut)
    wg=rates(wide)
    wr=lambda key:wg[key]['rate']
    wide_expected=wr('steel+other_use')+wr('other_wall+industrial')-wr('other_wall+other_use')
    print(json.dumps(dict(n=len(rows),nominal_cut_thousand_krw=cut,annual=rates(years),supported_groups_2024_2025=g,
        additive_expected_rate=expected,additive_contrast_pp=(ab-expected)*100,
        raw_nonempty_groups_2024_2025=wg,raw_nonempty_additive_expected_rate=wide_expected,
        raw_nonempty_additive_contrast_pp=(wr('steel+industrial')-wide_expected)*100,
        raw_nonempty_n=sum(x['n'] for x in wg.values()),
        restaurant_incident_count=restaurants,restaurant_incident_share=restaurants/len(rows)),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
