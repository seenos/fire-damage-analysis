"""Explicit live smoke check. Runs only when requested; prints no API key or raw records.
Up to three search calls, four page requests, one building-ledger lookup, one cadastral parcel lookup if needed (each may retry once on transient failure),
up to four secondary road-address page requests if needed, one weather request, and optionally four short Solar chat requests.
"""
import argparse,json
from collections import Counter
from web.config import load_env,configured
load_env()
from web import agent,live_map

def coverage_groups(rows):
    counts=Counter()
    for row in rows:
        attrs=row['attrs']
        missing='+'.join(name for name,value in zip(('use','wall','floor'),attrs) if not value)
        counts[missing or ('scored' if agent.profile(attrs) else 'no_profile')]+=1
    return dict(counts)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--query',default='조치원역',help='공공 장소 검색어 (개인 주소 금지)')
    p.add_argument('--solar',action='store_true',help='실제 Upstage 요청 최대 4회, 사용량 발생 가능')
    args=p.parse_args();out={};fail=False
    if configured('VWORLD_API_KEY'):
        try:
            found=live_map.search(args.query); out['vworld_search']={'ok':bool(found),'count':len(found)}
            if not found:raise live_map.UpstreamError('공공 장소 검색 결과 없음')
            item=found[0];rows=live_map.layer(item['lon'],item['lat']);known=sum(bool(agent.profile(r['attrs'])) for r in rows)
            out['vworld_map']={'ok':bool(rows),'rows':len(rows),'scored':known,'coverage_groups':coverage_groups(rows),'with_parcel':sum(bool(r['pnu']) for r in rows)}
            fail|=not bool(rows)
            try:
                w=live_map.weather(item['lon'],item['lat']);out['weather']={'ok':True,'source':'Open-Meteo','time':w['observed_at'],'wind_ms':w['wind_ms'],'humidity':w['humidity'],'temperature_c':w['temperature_c']}
            except live_map.UpstreamError as exc:out['weather']={'ok':False,'reason':str(exc)};fail=True
            if configured('DATA_GO_KR_API_KEY') or configured('BLDG_HUB_API_KEY'):
                candidates=[r for r in rows if r['pnu'] or r.get('interior_point')]
                candidates.sort(key=lambda r:(not bool(r['pnu'] and r['hub_pk'] and r['unique_pk']),not bool(r['pnu'])))
                if candidates:
                    answer=live_map.hub_for_feature(candidates[0])
                    exact=bool(answer.get('exact_id'))
                    out['building_hub']={'api_request_ok':answer['api_request_ok'],'ok':exact,'exact_id':exact,'record_count':answer['record_count'],'note':answer['note']};fail|=not exact
                else:out['building_hub']={'ok':False,'reason':'조회 구역에서 필지 식별자 또는 건물 내부 좌표를 찾지 못함'};fail=True
            else:out['building_hub']={'ok':False,'reason':'키 미설정'};fail=True
        except (live_map.UpstreamError,ValueError,KeyError,TypeError) as exc:
            out['map_or_hub_error']={'ok':False,'reason':str(exc) if isinstance(exc,live_map.UpstreamError) else '응답 형식/좌표 확인 필요'};fail=True
    else:out['vworld_search']={'ok':False,'reason':'키 미설정'};fail=True
    if args.solar:
        if not configured('UPSTAGE_API_KEY'):out['solar']={'ok':False,'reason':'키 미설정'};fail=True
        else:
            checks={}
            for t in ['prop','cas']:
                # Public synthetic attributes, no address or user information sent.
                a=['공장시설','철골조',2];r=agent.answer(a,t,'이 건물의 '+agent.LABEL[t]+' 순위는?',agent.solar)
                expected=agent.evidence(a,t,'profile');ok=r['mode'].startswith('Solar ·') and 'profile' in r['tools'] and all(x in r['lines'] for x in expected)
                checks[t]={'ok':ok,'mode':r['mode'],'tools':r['tools']};fail|=not ok
            out['solar']=checks
    else:out['solar']={'ok':None,'reason':'--solar로 명시적으로 실행해야 함'}
    print(json.dumps(out,ensure_ascii=False,indent=2));return int(fail)

if __name__=='__main__':raise SystemExit(main())
