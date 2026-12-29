"""Read local AL_D010 EPSG:5186 shapefiles. Export only local offsets and class labels."""
from pathlib import Path
import argparse,struct,json,math,re
from collections import Counter
from project_paths import ROOT
from web.live_map import attrs as normalize_attrs,valid_geometry,geometry_key

def attributes(use,wall,height):
    # Keep the same direct, conservative classification as the live GIS path.
    # AL_D010 supplies names (and may supply known exact code values).
    return normalize_attrs({'usability':use,'strct_cd':wall,'grnd_flr':height})

def read(stem):
    with stem.with_suffix('.dbf').open('rb') as f, stem.with_suffix('.shp').open('rb') as g:
        def exact(stream,count,label):
            data=stream.read(count)
            if len(data)!=count:raise ValueError(f'Truncated {label}')
            return data
        n,l,w=struct.unpack('<IHH',exact(f,32,'DBF header')[4:12])
        if l!=33+32*29:raise ValueError('AL_D010 header mismatch')
        fields=[exact(f,32,'DBF field') for _ in range(29)]
        if [d[:11].rstrip(b'\0') for d in fields]!=[f'A{i}'.encode() for i in range(29)]:
            raise ValueError('AL_D010 field mismatch')
        width=[d[16] for d in fields]
        if not all(width) or w!=1+sum(width) or exact(f,1,'DBF terminator')!=b'\r':
            raise ValueError('AL_D010 record layout mismatch')
        offsets=[slice(1+sum(width[:i]),1+sum(width[:i+1])) for i in [9,11,26]]
        exact(g,100,'SHP header')
        for i in range(n):
            record,words=struct.unpack('>ii',exact(g,8,'SHP record header'))
            if record!=i+1 or not 2<=words<=2000000:raise ValueError('Invalid SHP record')
            blob=exact(g,words*2,'SHP record')
            r=exact(f,w,'DBF record')
            if r[:1] not in (b' ',b'*'):raise ValueError('Invalid DBF record marker')
            # Structural corruption invalidates the whole import, even if a
            # second record would otherwise provide a plausible score.
            if blob[:4]==b'\x05\0\0\0':polygon_layout(blob)
            if r[0]==42 or blob[:4]!=b'\x05\0\0\0':continue
            x,y,X,Y=struct.unpack_from('<4d',blob,4)
            yield ((x+X)/2,(y+Y)/2),attributes(*(r[s].strip(b' \0').decode('cp949','replace') for s in offsets)),blob
        if g.read(1):raise ValueError('SHP/DBF record count mismatch')
        if f.read(1) not in (b'',b'\x1a'):raise ValueError('Unexpected DBF data')

def projected_coord(x,y):
    if not (math.isfinite(x) and math.isfinite(y)):raise ValueError('Non-finite projected coordinates')
    return float(x),float(y)


def polygon_layout(blob):
    if len(blob)<44:raise ValueError('SHP polygon record layout mismatch')
    parts,n=struct.unpack_from('<ii',blob,36)
    if not 1<=parts<=n//4 or n<4 or len(blob)!=44+4*parts+16*n:
        raise ValueError('SHP polygon record layout mismatch')
    ids=list(struct.unpack_from(f'<{parts}i',blob,44))+[n]
    if ids[0]!=0 or any(z-a<4 for a,z in zip(ids,ids[1:])):
        raise ValueError('SHP polygon record layout mismatch')
    return parts,n,ids


def shape_geometry(blob):
    """Decode Polygon record, grouping shells and holes by containment depth.
    Validate in the original projected-metre coordinates before rounding.
    """
    try:
        parts,n,ids=polygon_layout(blob)
        if n>20000:return None
        points=[list(projected_coord(u,v)) for u,v in struct.iter_unpack('<dd',blob[44+4*parts:])]
        rings=[points[a:z] for a,z in zip(ids,ids[1:])]
        for ring in rings:
            if ring[0]!=ring[-1]:return None
        def area(r):
            x,y=r[0]
            return abs(math.fsum((a[0]-x)*(b[1]-y)-(a[1]-y)*(b[0]-x) for a,b in zip(r,r[1:])))
        areas=[area(r) for r in rings]
        if any(not math.isfinite(v) or v==0 for v in areas):return None
        # SHP part order/winding alone cannot identify shells: pick smallest
        # enclosing ring, then classify by parity. Final topology validation
        # rejects crossing rings, touch points and overlapping components.
        budget=500000
        def contains(r,p):
            nonlocal budget
            inside=False;x,y=p
            for a,b in zip(r,r[1:]):
                budget-=1
                if budget<0:raise ValueError('containment work limit')
                if (a[1]>y)!=(b[1]>y) and x<a[0]+(y-a[1])*(b[0]-a[0])/(b[1]-a[1]):inside=not inside
            return inside
        parents={};depth={}
        for i in sorted(range(parts),key=lambda i:-areas[i]):
            matches=[j for j in parents if areas[j]>areas[i] and contains(rings[j],rings[i][0])]
            parent=min(matches,key=lambda j:areas[j]) if matches else None
            parents[i]=parent;depth[i]=depth[parent]+1 if parent is not None else 0
        polys={i:[rings[i]] for i in parents if depth[i]%2==0}
        for i in parents:
            if depth[i]%2:polys[parents[i]].append(rings[i])
        geometry={'type':'MultiPolygon','coordinates':list(polys.values())}
        return geometry if valid_geometry(geometry,coordinate=projected_coord) else None
    except (struct.error,TypeError,ValueError,IndexError,OverflowError):return None


def validated(path):
    for _,attrs,b in read(path):
        geometry=shape_geometry(b)
        if geometry is None:continue
        points=[p for poly in geometry['coordinates'] for ring in poly for p in ring]
        x=(min(p[0] for p in points)+max(p[0] for p in points))/2
        y=(min(p[1] for p in points)+max(p[1] for p in points))/2
        yield (x,y),attrs,geometry,geometry_key(geometry)


def main(path,center):
    projection=path.with_suffix('.prj').read_text(encoding='utf-8-sig').strip()
    # Accept an exact EPSG identifier or projected WKT with the matching outer authority.
    if not (re.fullmatch(r'EPSG\s*:\s*5186',projection,re.I) or (
            re.match(r'^(?:PROJCS|PROJCRS|PROJECTEDCRS)\s*\[',projection,re.I)
            and re.search(r',\s*(?:AUTHORITY|ID)\s*\[\s*"EPSG"\s*,\s*(?:"5186"|5186)\s*\]\s*\]$',projection,re.I))):
        raise ValueError('EPSG:5186 required')
    if center is None:
        # Choose a 500 m grid cell by count of distinct, consistent industrial
        # buildings, not fire outcomes. Conflicting duplicate cannot add a vote.
        choices={}
        for (x,y),attrs,g,key in validated(path):
            cell=(int(x//500),int(y//500))
            old=choices.get(key)
            if old is None:choices[key]=(cell,attrs)
            elif old!=(cell,attrs):choices[key]=(cell,['','',0])
        c=Counter(cell for cell,(u,w,h) in choices.values() if u in ('공장시설','창고시설') and w and h)
        if not c:raise ValueError('No valid industrial buildings for automatic center')
        center=[i*500+250 for i in c.most_common(1)[0][0]]
    X,Y=projected_coord(*center)
    features={}
    for (x,y),attrs,g,key in validated(path):
        if not (X-250<=x<X+250 and Y-250<=y<Y+250):continue
        if key in features:
            if features[key]['attrs']!=attrs:features[key]['attrs']=['','',0]
            continue
        # Reject shapes whose display rounding destroys a ring.
        projected={'type':'MultiPolygon','coordinates':[[[[round(u-X,2),round(Y-v,2)] for u,v in ring] for ring in poly] for poly in g['coordinates']]}
        if not valid_geometry(projected,coordinate=projected_coord):continue
        features[key]=dict(attrs=attrs,rings=[ring for poly in projected['coordinates'] for ring in poly])
    if not features:raise ValueError('No buildings in selected bounds')
    rows=list(features.values())
    print(center,len(rows),sum(all(f['attrs']) for f in rows))
    (ROOT/'local-map.json').write_text(json.dumps(rows,ensure_ascii=False),newline='\n',encoding='utf8')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('file',type=Path)
    p.add_argument('--center',type=float,nargs=2)
    args=p.parse_args()
    main(args.file,args.center)
