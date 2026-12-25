"""Export only aggregated attributes of retrieved examples, no dates or locations."""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'baseline'))
from scripts.similar_fire_lsh import SimilarFireLSHIndex

def main():
    index=SimilarFireLSHIndex()
    records=json.loads((ROOT/'profiles.json').read_text(encoding='utf8'))
    out={}
    for row in records:
        items=row['items']
        for target in ['prop','cas']:
            result=index.query(items,[],usage=items[-1].split(':')[1],prefer_casualty=target=='cas')
            found=[]
            for case in result['lsh_similar_cases']:
                found.append(dict(similarity=case['jaccard'],large=case['is_heavy_property'],
                                  casualty=case['has_casualty'],cause=case['cause'],
                                  common=[i for i in items if i in case['matched_items']]))
            out['|'.join([target]+items)]=dict(cases=found,fallback=result['lsh_stats']['used_fallback'])
    print(len(out),sum(bool(x['cases']) for x in out.values()))
    (ROOT/'matches.json').write_text(json.dumps(out,ensure_ascii=False),encoding='utf8')
if __name__=='__main__':main()
