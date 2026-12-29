"""Optional live building layer. No nearest-neighbor attribute joins or fabricated weather.
VWorld endpoint formats follow the team's original API client; BuildingHUB title
records enrich scores only via unique, nonconflicting building identifiers; parcel-only results are reference candidates. API effects
are bounded to a chosen map or explicitly selected building, with no disk cache.
"""
import time, urllib.error
import collections, hashlib, json, math, os, re, urllib.parse, urllib.request
from decimal import Decimal, InvalidOperation, localcontext
from web.config import configured,key_value

VW='https://api.vworld.kr/req/'
HUB='https://apis.data.go.kr/1613000/BldRgstHubService/getBrTitleInfo'
WEATHER='https://api.open-meteo.com/v1/forecast'
USE_NAMES={'숙박시설':'숙박시설','노유자시설':'노유자시설','공장':'공장시설','공장시설':'공장시설','창고시설':'창고시설','단독주택':'단독주택','공동주택':'공동주택','판매시설':'판매시설','교육연구시설':'교육시설','교육시설':'교육시설','일반업무시설':'일반업무','일반업무':'일반업무','음식점':'음식점','일반음식점':'음식점'}
# Only narrower, direct classes; never infer a restaurant from a neighborhood facility.
USE_CODES={'01000':'단독주택','02000':'공동주택','07000':'판매시설','17000':'공장시설','18000':'창고시설'}
WALL_NAMES={'블록구조':'블록조','블록조':'블록조','블럭조':'블록조','블럭구조':'블록조','철골철근콘크리트구조':'철골철근콘크리트조','철골철근콘크리트조':'철골철근콘크리트조','철근콘크리트구조':'철근콘크리트조','철근콘크리트조':'철근콘크리트조','일반철골구조':'철골조','철골조':'철골조','일반철골조':'철골조','일반목구조':'목조','목조':'목조','벽돌구조':'벽돌조','벽돌조':'벽돌조','샌드위치패널조':'샌드위치패널조'}
WALL_CODES={'12':'블록조','42':'철골철근콘크리트조','11':'벽돌조','21':'철근콘크리트조','31':'철골조','51':'목조'}
class UpstreamError(RuntimeError): pass

class RoundedNumericLiteral(str):
    """A JSON number whose fractional precision would be lost as a float."""

def preserve_float_literal(raw):
    # JSON numbers can round a non-integral literal to an integer (e.g. 2.0000000000000001).
    # Preserve the original token in that case so exact integer consumers cannot accept it.
    value=float(raw)
    if math.isfinite(value) and value.is_integer():
        try:
            if Decimal(raw)!=Decimal(int(value)):return RoundedNumericLiteral(raw)
        except InvalidOperation:return RoundedNumericLiteral(raw)
    return value

def fetch_json(url,params):
    # Never include URL, query or remote exception body in client-visible errors.
    req=urllib.request.Request(url+'?'+urllib.parse.urlencode(params),headers={'User-Agent':'FireDamageAnalysis/1.0','Accept':'application/json'})
    stage = ('건축HUB 표제부' if url == HUB else '연속지적도' if params.get('data') == 'LP_PA_CBND_BUBUN'
             else '기상' if url == WEATHER else 'VWorld')
    # One retry only for transient lookup failures. Never retry quota or key failures.
    attempts = 2 if stage in ('건축HUB 표제부', '연속지적도') else 1
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(req,timeout=12) as r:
                raw=r.read(8_000_001)
            if len(raw)>8_000_000:
                raise UpstreamError(stage+' 응답 크기 제한 초과')
            # Decode geographic coordinates exactly before simplifying them.
            # For every non-geometry field retain the existing JSON types and
            # floor-literal protection; do not change other API contracts.
            if url==VW+'data':
                body=_restore_vworld_numbers(json.loads(raw,parse_float=Decimal))
            else:
                body=json.loads(raw,parse_float=preserve_float_literal)
            if not isinstance(body,dict):raise ValueError()
            return body
        except urllib.error.HTTPError as exc:
            code=exc.code
            exc.close()
            reason='HTTP '+str(code)
            if code in (401,403):reason+=' · 인증 및 이용 권한 확인'
            if code==429:reason+=' · 호출 한도 확인'
            if code not in (502,503,504):break
        except (TimeoutError,urllib.error.URLError,ConnectionError) as exc:
            reason='시간 초과' if isinstance(getattr(exc,'reason',exc),TimeoutError) else '네트워크 연결 실패'
        except (ValueError,UnicodeError):
            reason='JSON 응답 형식 오류'
            break
        except UpstreamError:
            raise
        except Exception:
            reason='응답 읽기 실패'
            break
        if attempt+1<attempts:time.sleep(0.4)
    raise UpstreamError(stage+' 조회 실패 · '+reason) from None

def vw_params():
    if not configured('VWORLD_API_KEY'):raise UpstreamError('VWORLD_API_KEY 미설정')
    return {'key':key_value('VWORLD_API_KEY'),'domain':key_value('VWORLD_DOMAIN') or 'http://localhost:8765','format':'json','crs':'EPSG:4326'}

def response(payload):
    r=payload.get('response',{})
    if not isinstance(r,dict) or r.get('status') not in ('OK','NOT_FOUND'):
        raise UpstreamError('VWorld API 요청이 거부되었습니다. 인증키, 도메인, 사용 권한을 확인하세요.')
    return r

def coord(lon,lat):
    try:lon,lat=float(lon),float(lat)
    except OverflowError:raise ValueError('국내 서비스 범위의 좌표를 입력하세요.') from None
    if not math.isfinite(lon) or not math.isfinite(lat) or not (124<=lon<=132 and 32<=lat<=39):raise ValueError('국내 서비스 범위의 좌표를 입력하세요.')
    return lon,lat

def search(query):
    if not isinstance(query,str) or not 1<=len(query.strip())<=100:raise ValueError('검색어 길이를 확인하세요.')
    found=[];seen=set();labels={};errors=0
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
                name=' '.join(name.split())
                label=' '.join(str(address.get('road') or address.get('parcel') or '').split())[:180]
                key=(name.casefold(),label.casefold())
                # Keep distinct locations. A 50 m offset still fits the 500 m map.
                if label and any(math.hypot((lon-x)*111320*math.cos(math.radians(lat)),(lat-y)*110968)<=50
                                 for x,y in labels.get(key,[])):continue
                k=(round(lon,5),round(lat,5),name)
                if k in seen:continue
                labels.setdefault(key,[]).append((lon,lat))
                seen.add(k);found.append(dict(title=name,address=label,lon=lon,lat=lat))
            except (TypeError,ValueError,KeyError,AttributeError):continue
            if len(found)>=8:break
        if len(found)>=8:break
    if errors==3:raise UpstreamError('검색 API에 연결할 수 없습니다. 인증과 도메인을 확인하세요.')
    return found

def floors(x):
    if isinstance(x,str):
        # Check the original precision before converting. Allow "02" and "2.0".
        match=re.fullmatch(r'0*([1-9][0-9]{0,2})(?:\.0+)?',x.strip())
        if not match:return 0
        x=int(match[1])
    if type(x) not in (int,float) or not 1<=x<=199:return 0
    return int(x) if x==int(x) else 0

def text(x):return str(x or '').strip()

def _management_key(raw):
    if type(raw) is int:return str(raw) if raw>0 else ''
    if not isinstance(raw,str):return ''
    key=raw.strip()
    if key.casefold() in ('','미상','미확인','해당없음','없음','null','none','n/a','unknown','true','false','nan','undefined','inf','infinity'):return ''
    if not re.fullmatch(r'[A-Za-z0-9]+(?:[-_][A-Za-z0-9]+)*',key) or not key.strip('0-_'):return ''
    return key

def _management_keys(record):
    # Keep both spellings for collision detection. A conflicting record may
    # disqualify another footprint, but cannot identify a building by itself.
    return {_management_key(record[k]) for k in ('mgmBldrgstPk','mgm_bldrgst_pk')
            if record.get(k) is not None and str(record[k]).strip()}

def _use_class(raw):
    use=text(raw)
    narrower={'15000':'숙박시설','11000':'노유자시설','14200':'일반업무','10000':'교육시설','10004':'교육시설'}
    return narrower.get(use) or USE_NAMES.get(use,USE_CODES.get(use,''))

# Exact title-register labels and codes verified against public government
# documentation. Do not infer arbitrary 5-digit prefixes or broaden GIS scope.
_HUB_USE_CODES={'01001':'단독주택','01002':'단독주택','01003':'단독주택','02001':'공동주택','02002':'공동주택','02003':'공동주택','04001':'음식점','07100':'판매시설','17100':'공장시설','18001':'창고시설'}
_HUB_USE_NAMES={'다중주택':'단독주택','다가구주택':'단독주택','아파트':'공동주택','연립주택':'공동주택','다세대주택':'공동주택','소매시장':'판매시설','창고':'창고시설'}
def _hub_use_class(raw):
    use=text(raw)
    return _HUB_USE_CODES.get(use) or _HUB_USE_NAMES.get(use) or _use_class(raw)

def _wall_class(raw):
    wall=text(raw)
    return WALL_NAMES.get(wall,WALL_CODES.get(wall,'') if wall.isdigit() else '')

def _category_present(raw):
    return (raw is not None and type(raw) not in (str,int,float)) or text(raw) not in ('','0','미상','미확인','해당없음')

_HUB_FIELDS=(('mainPurpsCdNm','mainPurpsCd',_hub_use_class),('strctCdNm','strctCd',_wall_class))

def _hub_classes(p,name,code,normalize):
    # A code-only response is evidence, not a missing name. If both fields
    # are supplied, do not silently prefer a supported class over an explicit
    # incompatible or unsupported value (e.g. steel codes 31 and 32).
    return {normalize(p.get(k)) for k in (name,code) if _category_present(p.get(k))}

def attrs(p,hub=False):
    if hub:
        groups=[_hub_classes(p,*field) for field in _HUB_FIELDS]
        use,wall=(next(iter(group)) if len(group)==1 else '' for group in groups)
    else:
        use=_use_class(p.get('usability'));wall=_wall_class(p.get('strct_cd'))
    return [use,wall,floors(p.get('grndFlrCnt') if hub else p.get('grnd_flr'))]

def unsupported_attributes(p,normalized,hub=False):
    # Missing and explicitly invalid/unmodelled attributes are different.
    # An exact building ID never authorizes overwriting a conflicting source.
    keys=[field[:2] for field in _HUB_FIELDS] if hub else (('usability',),('strct_cd',))
    out=[i for i,group in enumerate(keys) if not normalized[i] and any(_category_present(p.get(k)) for k in group)]
    raw=p.get('grndFlrCnt') if hub else p.get('grnd_flr')
    if not normalized[2] and raw is not None and (not isinstance(raw,str) or raw.strip() not in ('','미상','미확인','해당없음')):
        out.append(2)
    return out


def pnu(p):
    value=text(p.get('pnu'))
    return value if re.fullmatch(r'\d{10}[12]\d{8}',value) else ''

def interior_point(geometry):
    """Return one strict interior point in a polygon, excluding holes.
    Horizontal scanlines between vertex heights avoid boundary-only hits.
    Bound the work; no result is preferable to a guessed location.
    """
    typ=geometry.get('type');cs=geometry.get('coordinates',[])
    polys=[cs] if typ=='Polygon' else cs if typ=='MultiPolygon' else []
    for poly in polys[:20] if isinstance(polys,list) else []:
        try:
            if not poly or sum(len(r) for r in poly)>20000:continue
            rings=[[(float(p[0]),float(p[1])) for p in r] for r in poly]
            if any(len(r)<4 or r[0]!=r[-1] or not all(math.isfinite(v) for q in r for v in q) for r in rings):continue
            ys=sorted({y for r in rings for _,y in r})
            mids=[(a+b)/2 for a,b in zip(ys,ys[1:])]
            center=(ys[0]+ys[-1])/2
            for y in sorted(mids,key=lambda y:abs(y-center))[:12]:
                xs=sorted(a[0]+(y-a[1])*(b[0]-a[0])/(b[1]-a[1])
                          for r in rings for a,b in zip(r,r[1:]) if (a[1]>y)!=(b[1]>y))
                if not xs or len(xs)%2:continue
                pairs=list(zip(xs[::2],xs[1::2]))
                lo,hi=max(pairs,key=lambda pair:pair[1]-pair[0])
                if hi-lo>1e-9:return coord((lo+hi)/2,y)
        except (TypeError,ValueError,IndexError,OverflowError):continue
    return None

def point_in_polygon(geometry,point):
    """Strict even-odd containment; reject points touching any boundary."""
    typ=geometry.get('type');cs=geometry.get('coordinates',[])
    polys=[cs] if typ=='Polygon' else cs if typ=='MultiPolygon' else []
    x,y=point
    for poly in polys if isinstance(polys,list) else []:
        inside=False
        try:
            for r in poly:
                ring=[(float(p[0]),float(p[1])) for p in r]
                if len(ring)<4 or ring[0]!=ring[-1] or not all(math.isfinite(v) for q in ring for v in q):return False
                for a,b in zip(ring,ring[1:]):
                    cross=(b[0]-a[0])*(y-a[1])-(b[1]-a[1])*(x-a[0])
                    if abs(cross)<=1e-14 and min(a[0],b[0])-1e-10<=x<=max(a[0],b[0])+1e-10 and min(a[1],b[1])-1e-10<=y<=max(a[1],b[1])+1e-10:return False
                    if (a[1]>y)!=(b[1]>y) and x<a[0]+(y-a[1])*(b[0]-a[0])/(b[1]-a[1]):inside=not inside
            if inside:return True
        except (TypeError,ValueError,IndexError,OverflowError):return False
    return False

def candidate_parcel(feature):
    """Current cadastral parcel at a point inside the selected footprint.
    This is reference-only: it does NOT establish the building's register PK.
    """
    explicit=pnu(feature)
    if explicit:return explicit,'GIS 필지 식별자'
    point=feature.get('interior_point')
    if not point:return '','건물 내부 좌표 미확인'
    lon,lat=coord(*point)
    d=0.00002
    bbox=','.join(f'{v:.9f}' for v in (lon-d,lat-d,lon+d,lat+d))
    params=vw_params()|dict(service='data',request='GetFeature',data='LP_PA_CBND_BUBUN',geomFilter='BOX('+bbox+')',size='100',page='1')
    try:batch=_vworld_features(params,1,100)
    except UpstreamError as exc:raise UpstreamError('연속지적도 조회 보류 · '+str(exc)) from None
    if not batch:return '','해당 내부 좌표의 지적도 필지 없음'
    # Reject missing PNU, boundary-only intersections and multiple containing features.
    containing=[]
    for f in batch:
        if not isinstance(f,dict):continue
        g=f.get('geometry') or {};prop=f.get('properties') or {}
        if isinstance(g,dict) and isinstance(prop,dict) and valid_geometry(g) and point_in_polygon(g,point):containing.append(pnu(prop))
    if len(containing)!=1 or not containing[0]:return '','지적도 필지 단일 확인 불가'
    return containing[0],'건물 내부 좌표의 연속지적도 필지 참고'

def valid_geometry(geometry,coordinate=coord):
    # Validate source coordinates before flattening/rounding for display.
    # A bounded sweep rejects malformed rings, self intersections, holes outside
    # their shell and overlapping parts. Very complex unverified shapes are
    # omitted, rather than scored. No dependency or geometry repair is needed.
    typ=geometry.get('type');cs=geometry.get('coordinates')
    if typ not in ('Polygon','MultiPolygon') or not isinstance(cs,list):return False
    polys=[cs] if typ=='Polygon' else cs
    budget=500000
    def tick():
        nonlocal budget
        budget-=1
        if budget<0:raise ValueError('geometry work limit')
    def orient(a,b,c):
        x=(b[0]-a[0])*(c[1]-a[1]);y=(b[1]-a[1])*(c[0]-a[0]);v=x-y
        if abs(v)>1e-12*(abs(x)+abs(y)):return 1 if v>0 else -1
        with localcontext() as ctx:
            ctx.prec=80
            ax,ay,bx,by,cx,cy=map(lambda n:Decimal(str(n)),(*a,*b,*c))
            v=(bx-ax)*(cy-ay)-(by-ay)*(cx-ax)
        return (v>0)-(v<0)
    def on(a,b,c):
        return min(a[0],b[0])<=c[0]<=max(a[0],b[0]) and min(a[1],b[1])<=c[1]<=max(a[1],b[1])
    def intersects(a,b,c,d):
        if max(a[1],b[1])<min(c[1],d[1]) or max(c[1],d[1])<min(a[1],b[1]):return False
        o1,o2,o3,o4=orient(a,b,c),orient(a,b,d),orient(c,d,a),orient(c,d,b)
        return (o1*o2<0 and o3*o4<0) or (o1==0 and on(a,b,c)) or (o2==0 and on(a,b,d)) or (o3==0 and on(c,d,a)) or (o4==0 and on(c,d,b))
    def contains(ring,p):
        inside=False
        for a,b in zip(ring,ring[1:]+ring[:1]):
            tick()
            if (a[1]>p[1])!=(b[1]>p[1]) and p[0]<a[0]+(p[1]-a[1])*(b[0]-a[0])/(b[1]-a[1]):inside=not inside
        return inside
    try:
        if not polys:return False
        parts=[];edges=[];npoints=0
        for pi,poly in enumerate(polys):
            if not isinstance(poly,list) or not poly:return False
            part=[]
            for ri,ring in enumerate(poly):
                if not isinstance(ring,list) or not 4<=len(ring)<=20000:return False
                npoints+=len(ring)
                if npoints>20000:return False
                pts=[]
                for v in ring:
                    if not isinstance(v,list) or len(v)<2 or any(type(c) not in (int,float) for c in v[:2]):return False
                    pts.append(coordinate(*v[:2]))
                if pts[0]!=pts[-1]:return False
                raw=pts[:-1]
                if len(set(raw))<3:return False
                # Consecutive repeats and harmless middle vertices do not change
                # the footprint. Remove them before topology/identity comparison.
                r=list(_remove_collinear_vertices(raw))
                if len(r)<3 or len(set(r))!=len(r):return False
                if any(orient(r[i-1],a,r[(i+1)%len(r)])==0 for i,a in enumerate(r)):return False
                a0=r[0]
                area=math.fsum((a[0]-a0[0])*(b[1]-a0[1])-(a[1]-a0[1])*(b[0]-a0[0]) for a,b in zip(r,r[1:]+r[:1]))
                if area==0:return False
                for i,(a,b) in enumerate(zip(r,r[1:]+r[:1])):
                    edges.append((min(a[0],b[0]),max(a[0],b[0]),pi,ri,i,len(r),a,b))
                part.append(r)
            parts.append(part)
        active=[]
        for edge in sorted(edges):
            lo,hi,pi,ri,i,n,a,b=edge
            keep=[]
            for prev in active:
                tick()
                _,end,pj,rj,j,_,c,d=prev
                if end<lo:continue
                keep.append(prev)
                if pi==pj and ri==rj and (abs(i-j)==1 or abs(i-j)==n-1):continue
                if intersects(a,b,c,d):return False
            keep.append(edge);active=keep
        for part in parts:
            outer,*holes=part
            for i,h in enumerate(holes):
                if not contains(outer,h[0]):return False
                for other in holes[:i]:
                    if contains(other,h[0]) or contains(h,other[0]):return False
        def inside_part(part,p):return contains(part[0],p) and not any(contains(h,p) for h in part[1:])
        for i,part in enumerate(parts):
            for other in parts[:i]:
                if inside_part(other,part[0][0]) or inside_part(part,other[0][0]):return False
        return True
    except (TypeError,ValueError,IndexError,OverflowError):return False


def polygons(geometry,lon,lat):
    gtype=geometry.get('type'); cs=geometry.get('coordinates',[])
    polys=[cs] if gtype=='Polygon' else cs if gtype=='MultiPolygon' else []
    projected=[]; scale=111320*math.cos(math.radians(lat))
    for poly in polys:
        if not isinstance(poly,list):return []
        rings=[]
        for ring in poly:
            if not isinstance(ring,list) or len(ring)<4 or len(ring)>20000:return []
            try:
                points=[]
                for pair in ring:
                    x,y=float(pair[0]),float(pair[1]); dx,dy=(x-lon)*scale,(lat-y)*110968
                    if not all(math.isfinite(v) for v in (dx,dy)) or abs(dx)>3000 or abs(dy)>3000:raise ValueError()
                    points.append([round(dx,2),round(dy,2)])
                if len(set(map(tuple,points)))<3:return []
                rings.append(points)
            except (TypeError,ValueError,IndexError,OverflowError):return []
        projected.append(rings)
    # A valid source shape may collapse or intersect after rounding to cm.
    if not valid_geometry({'type':'MultiPolygon','coordinates':projected},coordinate=lambda x,y:(x,y)):return []
    return [ring for poly in projected for ring in poly]

def _min_rotation(seq):
    # Linear-time lexicographically minimal cyclic rotation (Booth).
    n=len(seq); doubled=seq+seq; i,j,k=0,1,0
    while i<n and j<n and k<n:
        a,b=doubled[i+k],doubled[j+k]
        if a==b:k+=1;continue
        if a>b:i=i+k+1;i+=i==j
        else:j=j+k+1;j+=i==j
        k=0
    start=min(i,j)
    return doubled[start:start+n]

def _remove_collinear_vertices(points):
    # Exact decimal-coordinate collinearity, never a distance-tolerance
    # simplifier. A corner, overshoot or a distinct nearby footprint stays.
    def middle(a,b,c):
        if not (min(a[0],c[0])<=b[0]<=max(a[0],c[0]) and min(a[1],c[1])<=b[1]<=max(a[1],c[1])):return False
        if a==c:return False
        if a[0]==b[0]==c[0] or a[1]==b[1]==c[1]:return True
        with localcontext() as ctx:
            ctx.prec=80
            ax,ay,bx,by,cx,cy=map(lambda v:Decimal(str(v)),(*a,*b,*c))
            return (bx-ax)*(cy-ay)==(by-ay)*(cx-ax)
    stack=[]
    for p in points:
        if stack and p==stack[-1]:continue
        while len(stack)>=2 and middle(stack[-2],stack[-1],p):stack.pop()
        stack.append(p)
    q=collections.deque(stack)
    while len(q)>3:
        if q[0]==q[-1] or middle(q[-2],q[-1],q[0]):q.pop()
        elif middle(q[-1],q[0],q[1]):q.popleft()
        else:break
    return tuple(q)

def geometry_key(geometry,precision=None):
    # Use original coordinates, not rounded screen pixels. Preserve each
    # polygon's exterior/holes and normalize only representation ordering.
    # Live geographic keys optionally coalesce sub-micrometre numeric noise;
    # local projected-metre keys and geometry validation retain native precision.
    typ=geometry.get('type'); cs=geometry.get('coordinates',[])
    polys=[cs] if typ=='Polygon' else cs if typ=='MultiPolygon' else []
    def ring_key(r):
        pts=tuple((float(p[0]),float(p[1])) for p in r)
        if len(pts)<4 or len(pts)>20000 or pts[0]!=pts[-1] or not all(math.isfinite(v) for p in pts for v in p):raise ValueError()
        # Remove exact redundant vertices before rounding: independent
        # coordinate rounding can otherwise turn a diagonal midpoint into
        # a tiny artificial corner and split one building into two.
        pts=_remove_collinear_vertices(pts[:-1])
        if precision is not None:
            pts=tuple(tuple(round(v,precision) for v in p) for p in pts)
            pts=_remove_collinear_vertices(pts)
        if len(set(pts))<3:raise ValueError()
        return min(_min_rotation(pts),_min_rotation(pts[::-1]))
    try:
        parts=[]
        for poly in polys:
            if not poly:raise ValueError()
            outer,*holes=map(ring_key,poly)
            parts.append((outer,tuple(sorted(holes))))
        if not parts:raise ValueError()
        value=('canonical',tuple(sorted(parts)))
    except (ValueError,TypeError,IndexError,OverflowError):
        # Malformed geometries must not get merged merely by rounded pixels.
        value=('raw',geometry)
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True).encode()).hexdigest()[:24]

def _count(value):
    # Page/record counts are integral nonnegative numbers, not booleans,
    # decimals or missing metadata. VWorld and HUB use int or digit strings.
    if type(value) is int and value>=0:return value
    if isinstance(value,str) and re.fullmatch(r'[0-9]+',value):return int(value)
    raise ValueError('invalid count')

def _restore_vworld_numbers(value):
    if isinstance(value,Decimal):return preserve_float_literal(str(value))
    if isinstance(value,list):return [_restore_vworld_numbers(v) for v in value]
    if isinstance(value,dict):
        return {k:(_normalize_vworld_geometry(v) if k=='geometry' and isinstance(v,dict) and v.get('type') in ('Polygon','MultiPolygon')
                   else _restore_vworld_numbers(v)) for k,v in value.items()}
    return value

def _normalize_vworld_geometry(g):
    # Reject structurally incomplete responses before any row can establish
    # unique identity. Topologically invalid but well-shaped rings continue
    # through the existing identity-conflict handling in layer().
    if not isinstance(g,dict) or g.get('type') not in ('Polygon','MultiPolygon'):
        raise ValueError('geometry object')
    cs=g.get('coordinates')
    if not isinstance(cs,list) or not cs:raise ValueError('empty coordinates')
    polys=[cs] if g['type']=='Polygon' else cs
    result=[]
    for poly in polys:
        if not isinstance(poly,list) or not poly:raise ValueError('empty polygon')
        rings=[]
        for ring in poly:
            if not isinstance(ring,list) or len(ring)<4:raise ValueError('incomplete ring')
            points=[]
            for point in ring:
                if not isinstance(point,list) or len(point)<2:raise ValueError('incomplete position')
                # Only real JSON numbers (or the internal numeric marker)
                # are accepted. Exact decimal tokens remain exact through
                # the redundant-vertex check; floor values are unaffected.
                xy=[]
                for v in point[:2]:
                    if not isinstance(v,RoundedNumericLiteral) and type(v) not in (int,float,Decimal):
                        raise ValueError('invalid position')
                    d=Decimal(str(v))
                    if not d.is_finite() or not math.isfinite(float(d)):
                        raise ValueError('invalid position')
                    # Bound arithmetic for malformed/extreme precision input.
                    # 36 significant digits cover far more than geographic
                    # coordinate precision and the 80-digit determinant.
                    if len(d.as_tuple().digits)>36 or abs(d.as_tuple().exponent)>36:
                        raise ValueError('coordinate precision limit')
                    xy.append(d)
                points.append(tuple(xy))
            # Do not repair malformed topology. Only simplify a closed ring
            # of manageable size, leaving degenerate results for validation.
            if 4<=len(points)<=20000 and points[0]==points[-1]:
                reduced=_remove_collinear_vertices(points[:-1])
                if len(set(reduced))>=3:points=[*reduced,reduced[0]]
            rings.append([[float(x),float(y)] for x,y in points])
        result.append(rings)
    return dict({k:_restore_vworld_numbers(v) for k,v in g.items() if k!='coordinates'},coordinates=result[0] if g['type']=='Polygon' else result)

def _vworld_features(params,max_pages,size):
    features=[];expected_pages=None;expected_records=None
    seen_pages=set()
    for page in range(1,max_pages+1):
        r=response(fetch_json(VW+'data',params|{'page':str(page)}))
        if r['status']=='NOT_FOUND':
            if page==1:
                # First-page NOT_FOUND is a normal empty query, except when
                # its own metadata advertises records/pages still to retrieve.
                try:
                    if _count(r.get('page',{}).get('total',0))>1 or _count(r.get('record',{}).get('total',0))>0:raise ValueError()
                except (TypeError,ValueError,AttributeError):raise UpstreamError('VWorld 조회 자료 불완전.') from None
                return []
            raise UpstreamError('VWorld 조회 자료 불완전 · 다음 페이지 누락.')
        try:
            meta=r['page'];total=_count(meta['total']);batch=r['result']['featureCollection']['features']
            current=_count(meta.get('current',1 if total<=1 else None))
            record_meta=r.get('record',{})
            count=_count(record_meta['total']) if 'total' in record_meta else None
        except (KeyError,TypeError,ValueError,AttributeError):raise UpstreamError('VWorld 조회 자료 형식 오류.') from None
        if total>max_pages:raise UpstreamError('조회 영역에 자료가 너무 많습니다. 더 좁은 위치를 선택하세요.')
        if expected_pages is None:expected_pages=total;expected_records=count
        if total!=expected_pages or count!=expected_records or current!=page or not isinstance(batch,list) or len(batch)>size:
            raise UpstreamError('VWorld 조회 자료 불완전 또는 형식 오류.')
        if not batch and (page>1 or total>1 or count):
            raise UpstreamError('VWorld 조회 자료 불완전 · 빈 페이지.')
        if batch and (total<page or count==0):
            raise UpstreamError('VWorld 조회 자료 불완전 · 페이지 정보 불일치.')
        try:
            if any(not isinstance(f,dict) or not isinstance(f.get('properties'),dict) for f in batch):raise ValueError('feature')
            batch=[dict(f,geometry=_normalize_vworld_geometry(f.get('geometry'))) for f in batch]
        except (ValueError,TypeError,OverflowError):
            raise UpstreamError('VWorld 조회 자료 불완전 · 잘못된 도형 행.') from None
        if total>1:
            # Identical page contents cannot establish complete coverage.
            signature=tuple(sorted(hashlib.sha256(json.dumps(f,sort_keys=True).encode()).digest() for f in batch))
            if signature in seen_pages:raise UpstreamError('VWorld 조회 자료 불완전 · 반복된 페이지.')
            seen_pages.add(signature)
        features.extend(batch)
        if page>=total:
            if expected_records is not None and expected_records!=len(features):
                raise UpstreamError('VWorld 조회 자료 불완전 · 전체 자료 수 불일치.')
            return features
    raise UpstreamError('VWorld 조회 자료 불완전.')

def geometry_intersects_box(geometry,bounds):
    # The API's BOX predicate is intersection, not containment of a centroid.
    # Retain valid footprints crossing the boundary but never trust wholly
    # displaced features. If no edge crosses, a filled part can cover the box.
    xmin,ymin,xmax,ymax=bounds
    def inside(p):return xmin<=p[0]<=xmax and ymin<=p[1]<=ymax
    def segment(a,b):
        # Liang–Barsky line clipping, inclusive for a touching boundary.
        lo,hi=0.,1.
        dx,dy=b[0]-a[0],b[1]-a[1]
        for p,q in ((-dx,a[0]-xmin),(dx,xmax-a[0]),(-dy,a[1]-ymin),(dy,ymax-a[1])):
            if p==0:
                if q<0:return False
            elif p<0:lo=max(lo,q/p)
            else:hi=min(hi,q/p)
            if lo>hi:return False
        return True
    polys=[geometry['coordinates']] if geometry['type']=='Polygon' else geometry['coordinates']
    for poly in polys:
        for ring in poly:
            if any(inside(p) for p in ring) or any(segment(a,b) for a,b in zip(ring,ring[1:])):return True
    return point_in_polygon(geometry,((xmin+xmax)/2,(ymin+ymax)/2))

def layer(lon,lat,kind='gis'):
    if kind not in ('gis','spbd'):raise ValueError('지원하지 않는 지도 레이어')
    lon,lat=coord(lon,lat); dx=250/(111320*math.cos(math.radians(lat)));dy=250/110968
    bbox=','.join(f'{v:.7f}' for v in (lon-dx,lat-dy,lon+dx,lat+dy))
    bounds=tuple(map(float,bbox.split(',')))
    base=vw_params()|dict(service='data',request='GetFeature',data='LT_C_BLDGINFO' if kind=='gis' else 'LT_C_SPBD',geomFilter='BOX('+bbox+')',size='1000')
    features=_vworld_features(base,4,1000)
    out=[];seen={};pk_shapes=collections.defaultdict(set);parcel_shapes=collections.defaultdict(set)
    invalid_pks=set();invalid_parcels=set()
    for f in features:
        g=f['geometry'];p=f['properties']
        keys=_management_keys(p) if kind=='gis' else set()
        if len(keys)>1:invalid_pks.update(keys)
        raw_pk=next(iter(keys)) if len(keys)==1 else ''
        raw_parcel=pnu(p) if kind=='gis' else ''
        if not (isinstance(g,dict) and valid_geometry(g) and geometry_intersects_box(g,bounds)):
            if raw_pk:invalid_pks.add(raw_pk)
            if raw_parcel:invalid_parcels.add(raw_parcel)
            continue
        # Group valid source footprints even if a particular row cannot be
        # displayed after centimetre rounding. Display validity is not evidence
        # of identity or attribute consistency.
        stable=geometry_key(g,precision=12)
        rings=polygons(g,lon,lat)
        if raw_pk:pk_shapes[raw_pk].add(stable)
        if raw_parcel:parcel_shapes[raw_parcel].add(stable)
        unsupported=[]
        if kind=='spbd':
            # A road-name building management number is not a current PNU or
            # BuildingHUB PK; never derive either from its prefix.
            parcel=''
            base=['','',floors(p.get('gro_flo_co'))];pk=''
            note='도로명주소 건물 도형 · 표제부 필지 참고용, 점수 산정 보류'
        else:
            base=attrs(p);parcel=raw_parcel;pk=raw_pk
            note='VWorld GIS 속성 · 미확인·미지원 값은 산정 보류'
            unsupported=unsupported_attributes(p,base)
            if unsupported:note+=' · 원자료 '+ '·'.join(['용도','구조','층수'][i] for i in unsupported)+' 값 있음(지원 분류와 대응 불가)'
            # The record is ambiguous even when it occurs only once. Normalize
            # the conflict before deduplication, and never authorize HUB enrichment.
            if len(keys)>1:
                base=['','',0];parcel='';pk=''
                note='건물 관리번호 충돌 · 산정 보류'
        if stable in seen:
            row=out[seen[stable]]
            if not row['rings'] and rings:row['rings']=rings
            if row['gis_attrs']!=base or row['pnu']!=parcel or row['hub_pk']!=pk or row.get('gis_unsupported',[])!=unsupported or row['gis_keys']!=sorted(keys):
                row.update(attrs=['','',0],gis_attrs=['','',0],pnu='',hub_pk='',interior_point=None,data_note='중복 건물 도형의 속성이 충돌하여 산정 보류')
            continue
        seen[stable]=len(out)
        out.append(dict(attrs=base,gis_attrs=base[:],rings=rings,key=stable,pnu=parcel,hub_pk=pk,gis_keys=sorted(keys),gis_unsupported=unsupported,interior_point=None if len(keys)>1 else interior_point(g),data_note=note))
    # Only after all source rows have contributed to conflict and identity
    # checks may a non-displayable building be omitted.
    out=[f for f in out if f['rings']]
    for f in out:
        # Count original identities by distinct geometry before conflict cleanup.
        # A discarded / malformed row cannot make another row appear unique.
        f['single_parcel_feature']=bool(f['pnu'] and f['pnu'] not in invalid_parcels and len(parcel_shapes[f['pnu']])==1)
        f['unique_pk']=bool(f['hub_pk'] and f['hub_pk'] not in invalid_pks and len(pk_shapes[f['hub_pk']])==1)
    return out

def record_parcel(record):
    if not isinstance(record,dict):return ''
    s,b,g=(str(record.get(k)).strip() if record.get(k) is not None else '' for k in ('sigunguCd','bjdongCd','platGbCd'))
    # Accept integer zero, but never confuse missing/empty values with zero.
    bun,ji=(str(record.get(k)).strip() if record.get(k) is not None else '' for k in ('bun','ji'))
    if not re.fullmatch(r'\d{5}',s) or not re.fullmatch(r'\d{5}',b) or g not in ('0','1') or not all(re.fullmatch(r'\d{1,4}',v) for v in (bun,ji)):return ''
    return s+b+('1' if g=='0' else '2')+bun.zfill(4)+ji.zfill(4)

def hub_records(parcel):
    if not re.fullmatch(r'\d{10}[12]\d{8}',parcel):return []
    key=key_value('DATA_GO_KR_API_KEY') if configured('DATA_GO_KR_API_KEY') else key_value('BLDG_HUB_API_KEY') if configured('BLDG_HUB_API_KEY') else ''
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
    try: total=_count(body['totalCount'])
    except (KeyError,ValueError,TypeError):raise UpstreamError('건축HUB 자료 형식 오류.') from None
    if total!=len(raw):raise UpstreamError('건축HUB 결과가 너무 많아 단일 건물 확인을 보류합니다.')
    if any(not isinstance(r,dict) for r in raw):raise UpstreamError('건축HUB 자료 형식 오류.')
    # Keep every advertised row, including a different or malformed parcel,
    # so filtering cannot make a duplicate management PK appear unique.
    return raw

def preserve_hub_conflicts(feature,result):
    # Conflict is sticky for this loaded map. An empty/inconclusive retry
    # can retain already verified attributes, never restore a blocked score.
    blocked=set(feature.get('hub_conflicts',()))|set(result.get('hub_conflicts',()))
    if result.get('exact_id'):
        # Store only the normalized fields, for conflict checks within this map.
        # Missing values never recover a previous score.
        seen=list(feature.get('hub_seen',('', '', 0)))
        for i,value in enumerate(result['hub_values']):
            # Explicit unsupported records are observations too; unlike a
            # genuine missing field, they cannot erase a prior contradiction.
            if i in result.get('hub_unsupported',()):value='!unsupported!'
            if seen[i] and value and seen[i]!=value:blocked.add(i)
            if value and not seen[i]:seen[i]=value
        result=dict(result,hub_seen=seen)
    if result.get('retry_missing'):
        original=list(feature.get('gis_attrs',feature['attrs']))
        active=list(feature['attrs'])
        seen=feature.get('hub_seen',('', '', 0))
        # hub_seen is historical conflict evidence, not proof that HUB values
        # are still in use. Only an active, previously confirmed enrichment
        # of a missing GIS field may survive an empty response.
        retained=feature.get('unique_pk') and any(not a and b and b==c and i not in blocked for i,(a,b,c) in enumerate(zip(original,active,seen)))
        note=result['note'].split(' · 이전 1:1 확인값 유지(이번 조회 미확인)')[0].replace(' · GIS 확인값만 사용','')
        result=dict(result,attrs=active if retained else original,note=note+(' · 이전 1:1 확인값 유지(이번 조회 미확인)' if retained else ' · GIS 확인값만 사용'))
    if not blocked:return result
    result=dict(result,attrs=list(result['attrs']),hub_conflicts=sorted(blocked))
    for i in blocked:result['attrs'][i]=0 if i==2 else ''
    result['note']='건물 속성 충돌 기록 유지 · 해당 속성 산정 보류 (지도 재조회 필요)'
    return result

def reconcile(feature,records,reference_parcel='',source=''):
    # No proximity or largest-area fallback. A management PK is accepted only if
    # exact and unique in both layers; otherwise both sides must be unambiguous.
    original=feature.get('gis_attrs',feature['attrs']);pk=_management_key(feature.get('hub_pk')) if pnu(feature) and not reference_parcel else ''
    parcel=reference_parcel or pnu(feature)
    empty_response=not records
    matches=[r for r in records if isinstance(r,dict) and pk and pk in _management_keys(r)]
    records=[r for r in records if parcel and record_parcel(r)==parcel]
    if pk:
        matched=matches[0] if (len(matches)==1 and _management_keys(matches[0])=={pk}
                and record_parcel(matches[0])==parcel and feature.get('unique_pk',False)) else None
    else:
        # The visible subset may omit another building on the same parcel; do not
        # promote even one parcel candidate into building-level score evidence.
        if len(records)==1 and (feature.get('single_parcel_feature') or reference_parcel):
            return preserve_hub_conflicts(feature,dict(attrs=original,candidate_attrs=attrs(records[0],hub=True),note=(source+' · ' if source else '')+'동일 필지 표제부 후보 · 건물 ID 불일치/미확인, 점수에는 미반영'))
        matched=None
    if matched is None:
        note=(source+' · ' if source else '')+f'건축HUB 1:1 연결 미확인 · 동일 필지 표제부 {len(records)}건 · GIS 확인값만 사용'
        if not empty_response and feature.get('hub_seen'):note+=' · 다른/중복 식별자 응답의 이전 표제부 보강값은 미반영'
        return preserve_hub_conflicts(feature,dict(attrs=original,retry_missing=bool(pk and empty_response),note=note))
    vals=attrs(matched,hub=True); old=original; result=[]
    conflicts={i for i,field in enumerate(_HUB_FIELDS) if len(_hub_classes(matched,*field))>1}
    gis_unsupported=set(feature.get('gis_unsupported',()))
    hub_unsupported=set(unsupported_attributes(matched,vals,hub=True))
    for i,(a,b) in enumerate(zip(old,vals)):
        if (a and b and a!=b) or (i in gis_unsupported and b) or (i in hub_unsupported and a):
            conflicts.add(i)
        result.append(a or b)
    return preserve_hub_conflicts(feature,dict(attrs=result,exact_id=True,hub_values=vals,hub_unsupported=sorted(hub_unsupported),hub_conflicts=sorted(conflicts),note='건축HUB 표제부 연결 · 확인된 값만 사용'))

def weather(lon,lat):
    lon,lat=coord(lon,lat)
    w=fetch_json(WEATHER,dict(latitude=lat,longitude=lon,current='temperature_2m,relative_humidity_2m,wind_speed_10m',wind_speed_unit='ms',timezone='Asia/Seoul')).get('current') or {}
    try:
        temp,hum,wind=map(float,(w['temperature_2m'],w['relative_humidity_2m'],w['wind_speed_10m']))
        if not all(map(math.isfinite,(temp,hum,wind))) or not 0<=hum<=100 or wind<0 or not w.get('time'):raise ValueError()
        return dict(temperature_c=temp,humidity=hum,wind_ms=wind,observed_at=str(w['time']),note='Open-Meteo · 참고용이며 피해 순위에 반영하지 않음')
    except (TypeError,ValueError,KeyError):raise UpstreamError('기상 자료가 누락되어 표시를 보류합니다.') from None


def hub_for_feature(feature):
    parcel,source=candidate_parcel(feature)
    if not parcel:return preserve_hub_conflicts(feature,dict(attrs=feature.get('gis_attrs',feature['attrs']),note=source+' · 건축HUB 조회 보류',api_request_ok=False,record_count=0))
    records=hub_records(parcel)
    result=reconcile(feature,records,reference_parcel=parcel if not pnu(feature) else '',source=source)
    return dict(result,api_request_ok=True,record_count=sum(record_parcel(r)==parcel for r in records))
