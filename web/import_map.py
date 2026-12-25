"""Read local AL_D010 EPSG:5186 shapefiles. Export only local offsets and class labels."""
from pathlib import Path
import argparse,struct,json
from collections import Counter
from project_paths import ROOT
USES={'공장':'공장시설','창고시설':'창고시설','단독주택':'단독주택','공동주택':'공동주택','판매시설':'판매시설'}
WALLS={'철근콘크리트구조':'철근콘크리트조','일반철골구조':'철골조','일반목구조':'목조','벽돌구조':'벽돌조'}

def attributes(use,wall,height):
    floors=int(height) if str(height).isdigit() else 0
    return [USES.get(use,''),WALLS.get(wall,''),floors if 0<floors<200 else 0]

def read(stem):
    with stem.with_suffix('.dbf').open('rb') as f, stem.with_suffix('.shp').open('rb') as g:
        n,l,w=struct.unpack('<IHH',f.read(32)[4:12])
        fields=[f.read(32) for _ in range((l-33)//32)]
        if [d[:11].rstrip(b'\0') for d in fields]!=[f'A{i}'.encode() for i in range(29)]:
            raise ValueError('AL_D010 field mismatch')
        width=[d[16] for d in fields]
        offsets=[slice(1+sum(width[:i]),1+sum(width[:i+1])) for i in [9,11,26]]
        f.seek(l)
        g.seek(100)
        for i in range(n):
            size=struct.unpack('>ii',g.read(8))[1]*2
            blob=g.read(size)
            r=f.read(w)
            if r[0]==42 or len(blob)<44 or blob[:4]!=b'\x05\0\0\0':continue
            x,y,X,Y=struct.unpack_from('<4d',blob,4)
            yield ((x+X)/2,(y+Y)/2),attributes(*(r[s].strip(b' \0').decode('cp949','replace') for s in offsets)),blob

def main(path,center):
    if '5186' not in path.with_suffix('.prj').read_text():raise ValueError('EPSG:5186 required')
    if center is None:
        # Choose a 500 m grid cell by count of industrial buildings, not fire outcomes.
        c=Counter((int(x//500),int(y//500)) for (x,y),(u,w,h),b in read(path)
                  if u in ('공장시설','창고시설') and w and h)
        center=[i*500+250 for i in c.most_common(1)[0][0]]
    X,Y=center
    features=[]
    for (x,y),attrs,b in read(path):
        if abs(x-X)>250 or abs(y-Y)>250:continue
        parts,n=struct.unpack_from('<ii',b,36)
        ids=list(struct.unpack_from(f'<{parts}i',b,44))+[n]
        points=[[round(u-X,2),round(Y-v,2)] for u,v in struct.iter_unpack('<dd',b[44+4*parts:][:16*n])]
        features.append(dict(attrs=attrs,rings=[points[a:z] for a,z in zip(ids,ids[1:])]))
    if not features:raise ValueError('No buildings in selected bounds')
    print(center,len(features),sum(all(f['attrs']) for f in features))
    (ROOT/'local-map.json').write_text(json.dumps(features,ensure_ascii=False),newline='\n',encoding='utf8')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('file',type=Path)
    p.add_argument('--center',type=float,nargs=2)
    args=p.parse_args()
    main(args.file,args.center)
