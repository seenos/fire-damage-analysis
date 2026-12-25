"""Optional live building layer. No nearest-neighbor attribute joins or fabricated weather.
VWorld endpoint formats follow the team's original API client; BuildingHUB title
records enrich scores only via unique, nonconflicting building identifiers; parcel-only results are reference candidates. API effects
are bounded to a chosen map or explicitly selected building, with no disk cache.
"""
import collections, hashlib, json, math, os, re, urllib.parse, urllib.request
from config import configured

VW='https://api.vworld.kr/req/'
HUB='https://apis.data.go.kr/1613000/BldRgstHubService/getBrTitleInfo'
WEATHER='https://api.open-meteo.com/v1/forecast'
USE_NAMES={'공장':'공장시설','공장시설':'공장시설','창고시설':'창고시설','단독주택':'단독주택','공동주택':'공동주택','판매시설':'판매시설','교육연구시설':'교육시설','교육시설':'교육시설','일반업무시설':'일반업무','일반업무':'일반업무','음식점':'음식점','일반음식점':'음식점'}
# Only narrower, direct classes; never infer a restaurant from a neighborhood facility.
USE_CODES={'01':'단독주택','02':'공동주택','07':'판매시설','17':'공장시설','18':'창고시설'}
WALL_NAMES={'철근콘크리트구조':'철근콘크리트조','철근콘크리트조':'철근콘크리트조','일반철골구조':'철골조','철골조':'철골조','일반철골조':'철골조','일반목구조':'목조','목조':'목조','벽돌구조':'벽돌조','벽돌조':'벽돌조','샌드위치패널조':'샌드위치패널조'}
WALL_CODES={'11':'벽돌조','21':'철근콘크리트조','31':'철골조','51':'목조'}
class UpstreamError(RuntimeError): pass

def fetch_json(url,params):
    # Never include URL, query or remote exception body in client-visible errors.
    req=urllib.request.Request(url+'?'+urllib.parse.urlencode(params),headers={'User-Agent':'FireDamageAnalysis/1.0','Accept':'application/json'})
    try:
        with urllib.request.urlopen(req,timeout=12) as r:
            raw=r.read(8_000_001)
            if len(raw)>8_000_000: raise ValueError()
            body=json.loads(raw)
        if not isinstance(body,dict):raise ValueError()
        return body
    except Exception:
        raise UpstreamError('외부 API 응답 실패 또는 시간 초과. 인증·네트워크 상태를 확인하세요.') from None

def vw_params():
    if not configured('VWORLD_API_KEY'):raise UpstreamError('VWORLD_API_KEY 미설정')
    return {'key':os.getenv('VWORLD_API_KEY'),'domain':os.getenv('VWORLD_DOMAIN') or 'http://localhost:8765','format':'json','crs':'EPSG:4326'}

def response(payload):
    r=payload.get('response',{})
    if not isinstance(r,dict) or r.get('status') not in ('OK','NOT_FOUND'):
        raise UpstreamError('VWorld API 요청이 거부되었습니다. 인증키, 도메인, 사용 권한을 확인하세요.')
    return r

def coord(lon,lat):
    lon,lat=float(lon),float(lat)
    if not math.isfinite(lon) or not math.isfinite(lat) or not (124<=lon<=132 and 32<=lat<=39):raise ValueError('국내 서비스 범위의 좌표를 입력하세요.')
    return lon,lat

def search(query):
    if not isinstance(query,str) or not 1<=len(query.strip())<=100:raise ValueError('검색어 길이를 확인하세요.')
    found=[];seen=set();errors=0
    for typ,cat in [('place',''),('address','road'),('address','parcel')]:
        try:
            p=vw_params()|dict(service='search',request='search',version='2.0',size='8',page='1',query=query.strip(),type=typ)
            if cat:p['category']=cat
            r=response(fetch_json(VW+'search',p))
        except UpstreamError:
            errors+=1;continue
        result=r.get('result') or {}
        if not isinstance(result,dict):errors+=1;continue
        for it in result.get('items',[]) or []:
            try:
                lon,lat=coord(it['point']['x'],it['point']['y'])
                address=it.get('address') or {};name=re.sub('<[^>]*>','',str(it.get('title') or address.get('road') or address.get('parcel') or '검색 결과'))[:160]
                k=(round(lon,5),round(lat,5),name)
                if k in seen:continue
                seen.add(k);found.append(dict(title=name,address=str(address.get('road') or address.get('parcel') or '')[:180],lon=lon,lat=lat))
            except (TypeError,ValueError,KeyError,AttributeError):continue
            if len(found)>=8:break
        if len(found)>=8:break
    if errors==3:raise UpstreamError('검색 API에 연결할 수 없습니다. 인증과 도메인을 확인하세요.')
    return found

def floors(x):
    try:
        n=float(x)
        return int(n) if math.isfinite(n) and n.is_integer() and 1<=n<=199 else 0
    except (TypeError,ValueError,OverflowError):return 0

def text(x):return str(x or '').strip()
def attrs(p,hub=False):
    use=text(p.get('mainPurpsCdNm') if hub else p.get('usability'))
    wall=text(p.get('strctCdNm') if hub else p.get('strct_cd'))
    return [USE_NAMES.get(use,USE_CODES.get(use[:2],'') if use.isdigit() else ''),WALL_NAMES.get(wall,WALL_CODES.get(wall,'') if wall.isdigit() else ''),floors(p.get('grndFlrCnt') if hub else p.get('grnd_flr'))]

def pnu(p):
    value=text(p.get('pnu'))
    return value if re.fullmatch(r'\d{10}[12]\d{8}',value) else ''

def polygons(geometry,lon,lat):
    gtype=geometry.get('type'); cs=geometry.get('coordinates',[])
    polys=[cs] if gtype=='Polygon' else cs if gtype=='MultiPolygon' else []
    out=[]; scale=111320*math.cos(math.radians(lat))
    for poly in polys:
        if not isinstance(poly,list):continue
        for ring in poly:
            if not isinstance(ring,list) or len(ring)<4 or len(ring)>20000:continue
            try:
                points=[]
                for pair in ring:
                    x,y=float(pair[0]),float(pair[1]); dx,dy=(x-lon)*scale,(lat-y)*110968
                    if not all(math.isfinite(v) for v in (dx,dy)) or abs(dx)>3000 or abs(dy)>3000:raise ValueError()
                    points.append([round(dx,2),round(dy,2)])
                if len(set(map(tuple,points)))>=3:out.append(points)
            except (TypeError,ValueError,IndexError,OverflowError):continue
    return out

def layer(lon,lat,kind='gis'):
    if kind not in ('gis','spbd'):raise ValueError('지원하지 않는 지도 레이어')
    lon,lat=coord(lon,lat); dx=250/(111320*math.cos(math.radians(lat)));dy=250/110968
    bbox=','.join(f'{v:.7f}' for v in (lon-dx,lat-dy,lon+dx,lat+dy))
    features=[];base=vw_params()|dict(service='data',request='GetFeature',data='LT_C_BLDGINFO' if kind=='gis' else 'LT_C_SPBD',geomFilter='BOX('+bbox+')',size='1000')
    for page in range(1,5):
        r=response(fetch_json(VW+'data',base|{'page':str(page)}))
        if r['status']=='NOT_FOUND':break
        try: total=int(r.get('page',{}).get('total',1)); batch=r['result']['featureCollection']['features']
        except (KeyError,TypeError,ValueError):raise UpstreamError('VWorld 건물 자료 형식 오류.') from None
        if total>4:raise UpstreamError('조회 영역에 건물이 너무 많습니다. 더 좁은 위치를 선택하세요.')
        if not isinstance(batch,list):raise UpstreamError('VWorld 건물 자료 형식 오류.')
        features.extend(batch)
        if page>=total:break
    out=[];seen={}
    for f in features:
        if not isinstance(f,dict):continue
        g=f.get('geometry') or {};p=f.get('properties') or {}
        if not isinstance(g,dict) or not isinstance(p,dict):continue
        rings=polygons(g,lon,lat)
        if not rings:continue
        # Geometry duplicates with conflicting attributes must not be silently scored.
        stable=hashlib.sha256(json.dumps(rings,ensure_ascii=False).encode()).hexdigest()[:24]
        if kind=='spbd':
            # Road-name building management number starts with a parcel code, not the
            # BuildingHUB management PK. It is useful only for reference lookup.
            sid=text(p.get('bd_mgt_sn'));parcel=pnu({'pnu':sid[:19]}) if re.fullmatch(r'\d{25}',sid) else ''
            base=['','',floors(p.get('gro_flo_co'))];pk=''
            note='도로명주소 건물 도형 · 표제부 필지 참고용, 점수 산정 보류'
        else:
            base=attrs(p);parcel=pnu(p);pk=text(p.get('mgmBldrgstPk') or p.get('mgm_bldrgst_pk'))
            note='VWorld GIS 속성 · 미확인 값은 산정 보류'
        if stable in seen:
            row=out[seen[stable]]
            if row['gis_attrs']!=base or row['pnu']!=parcel or row['hub_pk']!=pk:
                row.update(attrs=['','',0],gis_attrs=['','',0],pnu='',hub_pk='',data_note='중복 건물 도형의 속성이 충돌하여 산정 보류')
            continue
        seen[stable]=len(out)
        out.append(dict(attrs=base,gis_attrs=base[:],rings=rings,key=stable,pnu=parcel,hub_pk=pk,data_note=note))
    count=collections.Counter(f['pnu'] for f in out if f['pnu'])
    pk_count=collections.Counter(f['hub_pk'] for f in out if f['hub_pk'])
    for f in out:
        f['single_parcel_feature']=bool(f['pnu'] and count[f['pnu']]==1)
        f['unique_pk']=bool(f['hub_pk'] and pk_count[f['hub_pk']]==1)
    return out

def hub_records(parcel):
    if not re.fullmatch(r'\d{10}[12]\d{8}',parcel):return []
    key=os.getenv('DATA_GO_KR_API_KEY') if configured('DATA_GO_KR_API_KEY') else os.getenv('BLDG_HUB_API_KEY') if configured('BLDG_HUB_API_KEY') else ''
    if not key:raise UpstreamError('건축HUB API 키 미설정')
    params=dict(serviceKey=urllib.parse.unquote(key),sigunguCd=parcel[:5],bjdongCd=parcel[5:10],platGbCd='0' if parcel[10]=='1' else '1',bun=parcel[11:15],ji=parcel[15:19],numOfRows='100',pageNo='1',_type='json')
    r=fetch_json(HUB,params).get('response') or {}
    if not isinstance(r,dict) or not isinstance(r.get('header'),dict):raise UpstreamError('건축HUB 자료 형식 오류.')
    if str(r['header'].get('resultCode')) not in ('00','0'):raise UpstreamError('건축HUB 요청 거부. 키 및 활용 신청 상태를 확인하세요.')
    body=r.get('body') or {}
    if not isinstance(body,dict):raise UpstreamError('건축HUB 자료 형식 오류.')
    container=body.get('items') or {}; raw=container.get('item',[]) if isinstance(container,dict) else []
    if isinstance(raw,dict):raw=[raw]
    if not isinstance(raw,list):raise UpstreamError('건축HUB 자료 형식 오류.')
    try: total=int(body.get('totalCount',0))
    except (ValueError,TypeError):raise UpstreamError('건축HUB 자료 형식 오류.') from None
    if total>len(raw):raise UpstreamError('건축HUB 결과가 너무 많아 단일 건물 확인을 보류합니다.')
    # API may return more than requested; enforce exact parcel ourselves.
    expected=(parcel[:5],parcel[5:10],params['platGbCd'],parcel[11:15],parcel[15:19])
    return [r for r in raw if isinstance(r,dict) and (text(r.get('sigunguCd')),text(r.get('bjdongCd')),text(r.get('platGbCd')),text(r.get('bun')).zfill(4),text(r.get('ji')).zfill(4))==expected]

def reconcile(feature,records):
    # No proximity or largest-area fallback. A management PK is accepted only if
    # exact and unique in both layers; otherwise both sides must be unambiguous.
    original=feature.get('gis_attrs',feature['attrs']);pk=feature.get('hub_pk'); matches=[r for r in records if pk and text(r.get('mgmBldrgstPk'))==pk]
    if pk:
        matched=matches[0] if len(matches)==1 and feature.get('unique_pk',False) else None
    else:
        # The visible subset may omit another building on the same parcel; do not
        # promote even one parcel candidate into building-level score evidence.
        if len(records)==1 and feature.get('single_parcel_feature'):
            return dict(attrs=original,candidate_attrs=attrs(records[0],hub=True),note='동일 필지 표제부 후보 · 건물 ID 불일치/미확인, 점수에는 미반영')
        matched=None
    if matched is None:return dict(attrs=original,note=f'건축HUB 1:1 연결 미확인 · 동일 필지 표제부 {len(records)}건 · 기존 확인값만 사용')
    vals=attrs(matched,hub=True); old=original; result=[]; conflict=False
    for a,b in zip(old,vals):
        if a and b and a!=b:result.append('' if isinstance(a,str) else 0);conflict=True
        else:result.append(a or b)
    return dict(attrs=result,note='GIS와 건축HUB 값이 달라 해당 속성 산정 보류' if conflict else '건축HUB 표제부 연결 · 확인된 값만 사용')

def weather(lon,lat):
    lon,lat=coord(lon,lat)
    w=fetch_json(WEATHER,dict(latitude=lat,longitude=lon,current='temperature_2m,relative_humidity_2m,wind_speed_10m',wind_speed_unit='ms',timezone='Asia/Seoul')).get('current') or {}
    try:
        temp,hum,wind=map(float,(w['temperature_2m'],w['relative_humidity_2m'],w['wind_speed_10m']))
        if not all(map(math.isfinite,(temp,hum,wind))) or not 0<=hum<=100 or wind<0 or not w.get('time'):raise ValueError()
        return dict(temperature_c=temp,humidity=hum,wind_ms=wind,observed_at=str(w['time']),note='Open-Meteo · 참고용이며 피해 순위에 반영하지 않음')
    except (TypeError,ValueError,KeyError):raise UpstreamError('기상 자료가 누락되어 표시를 보류합니다.') from None
