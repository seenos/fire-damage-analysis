"""Explicit live smoke check. Runs only when requested; prints no API key or raw records.
Up to three search calls, four page requests, one building-ledger lookup, one cadastral parcel lookup if needed (each may retry once on transient failure),
one weather request, and optionally four short Solar chat requests.
A valid same-parcel register result is a successful API smoke check, not a verified
1:1 building join. Use --require-exact-hub only to require the latter.
"""
import argparse,json,math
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

def coverage_breakdown(rows):
    profiles=[agent.profile(row['attrs']) for row in rows]
    return dict(base_scored=sum(bool(p and not p.get('supplement')) for p in profiles),
                expanded_scored=sum(bool(p and p.get('supplement')) for p in profiles),
                withheld=sum(not p for p in profiles))

def exact_eligible(row):
    """A plausible exact key must be present on the GIS feature itself."""
    return bool(row.get('pnu') and row.get('hub_pk') and row.get('unique_pk'))

def hub_smoke(rows,lon,lat,require_exact=False):
    candidates=[r for r in rows if r.get('pnu') or r.get('interior_point')]
    # Prefer explicit identities over parcel-only retrieval, then the closest
    # eligible footprint to the search point. This does not establish that a
    # footprint is the named public facility, nor does proximity join records.
    def priority(row):
        point=row.get('interior_point')
        try:
            distance=math.hypot((point[0]-lon)*math.cos(math.radians(lat)),point[1]-lat)
            if not math.isfinite(distance):distance=float('inf')
        except (TypeError,ValueError,IndexError):distance=float('inf')
        return (not exact_eligible(row),not bool(row.get('pnu')),distance)
    candidates.sort(key=priority)
    result=dict(ok=False,api_request_ok=False,exact_id=False,record_count=0,
                status='parcel_unavailable',require_exact_id=bool(require_exact))
    if not candidates:
        return dict(result,reason='조회 구역에서 필지 식별자 또는 건물 내부 좌표를 찾지 못함')
    try:
        answer=live_map.hub_for_feature(candidates[0])
        api_ok=answer['api_request_ok'] is True
        count=answer['record_count']
        if type(count) is not int or count<0 or (not api_ok and count):raise ValueError()
        note=answer['note']
        if not isinstance(note,str):raise ValueError()
        exact=answer.get('exact_id') is True
        if exact and not (api_ok and count and exact_eligible(candidates[0])):raise ValueError()
    except live_map.UpstreamError as exc:
        return dict(result,status='upstream_error',reason=str(exc))
    except (ValueError,KeyError,TypeError):
        return dict(result,status='invalid_response',reason='건축HUB 응답 형식 확인 필요')
    # A positive same-parcel result demonstrates working data access even when
    # actual GIS has no exact PK. Do not promote it into a building identity.
    status='exact_building_match' if exact else 'parcel_reference' if api_ok and count else 'no_matching_records' if api_ok else 'parcel_unavailable'
    ok=bool(exact or (not require_exact and api_ok and count>0))
    return dict(result,ok=ok,api_request_ok=api_ok,exact_id=exact,record_count=count,
                status=status,note=note)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--query',default='조치원역',help='공공 장소 검색어 (개인 주소 금지)')
    p.add_argument('--solar',action='store_true',help='실제 Upstage 요청 최대 4회, 사용량 발생 가능')
    p.add_argument('--require-exact-hub',action='store_true',help='실제 GIS-건축HUB 고유 건물 ID의 1:1 일치까지 요구 (기본값은 필지 참고 API 확인)')
    args=p.parse_args();out={};fail=False
    if configured('VWORLD_API_KEY'):
        try:
            found=live_map.search(args.query); out['vworld_search']={'ok':bool(found),'count':len(found)}
            if not found:raise live_map.UpstreamError('공공 장소 검색 결과 없음')
            item=found[0];rows=live_map.layer(item['lon'],item['lat']);known=sum(bool(agent.profile(r['attrs'])) for r in rows)
            out['vworld_map']={'ok':bool(rows),'rows':len(rows),'scored':known,'coverage_groups':coverage_groups(rows),'with_parcel':sum(bool(r['pnu']) for r in rows),'with_exact_id_candidate':sum(exact_eligible(r) for r in rows),'score_breakdown':coverage_breakdown(rows)}
            fail|=not bool(rows)
            try:
                w=live_map.weather(item['lon'],item['lat']);out['weather']={'ok':True,'source':'Open-Meteo','time':w['observed_at'],'wind_ms':w['wind_ms'],'humidity':w['humidity'],'temperature_c':w['temperature_c']}
            except live_map.UpstreamError as exc:out['weather']={'ok':False,'reason':str(exc)};fail=True
            if configured('DATA_GO_KR_API_KEY') or configured('BLDG_HUB_API_KEY'):
                out['building_hub']=hub_smoke(rows,item['lon'],item['lat'],args.require_exact_hub)
                fail|=not out['building_hub']['ok']
            else:out['building_hub']={'ok':False,'api_request_ok':False,'exact_id':False,'record_count':0,'status':'key_missing','require_exact_id':args.require_exact_hub,'reason':'키 미설정'};fail=True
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
