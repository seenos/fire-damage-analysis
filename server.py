"""Loopback-only demo. Serve allowlisted assets, no filesystem browsing."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
import os, json, argparse, webbrowser, secrets, threading
from collections import OrderedDict
from web.config import load_env,configured
load_env()
from web import live_map
from web import agent
from web.agent import ROOT,read,lookup

def demo():
    features=[]
    kinds=[('공장시설','철골조',2),('창고시설','철골조',1),('단독주택','벽돌조',2),
           ('공동주택','철근콘크리트조',9),('공장시설','철근콘크리트조',3),
           ('음식점','목조',1),('창고시설','',2),('단독주택','철근콘크리트조',2)]
    for j in range(6):
        for i in range(8):
            k=(j*3+i+(i//4)*2)%len(kinds)
            x=-216+i*52+(16 if i>3 else 0)
            y=-181+j*60+(14 if j>2 else 0)
            w,h=[(39,43),(40,34),(25,23),(36,19),(42,39),(25,29),(38,40),(28,26)][k]
            ring=[[x,y],[x+w,y],[x+w,y+h],[x+w*.32,y+h],[x+w*.32,y+h*.7],[x,y+h*.7]]
            features.append(dict(attrs=list(kinds[k]),rings=[ring]))
    return features

def dataset(source):
    if source=='local':
        if not (ROOT/'local-map.json').exists(): raise ValueError('먼저 지도를 가져오세요.')
        return read('local-map.json')
    if source=='demo':return demo()
    raise ValueError()

LIVE_CACHE=OrderedDict()
LIVE_LOCK=threading.RLock()

def live_put(rows):
    token=secrets.token_urlsafe(18)
    with LIVE_LOCK:
        LIVE_CACHE[token]=rows
        while len(LIVE_CACHE)>8:LIVE_CACHE.popitem(last=False)
    return token

def live_row(token,i):
    if not isinstance(token,str) or type(i)!=int:raise ValueError()
    with LIVE_LOCK:
        rows=LIVE_CACHE.get(token)
        if rows is None or not 0<=i<len(rows):raise ValueError()
        return dict(rows[i])

def public_live(row):
    # Active enrichment only: historical HUB evidence does not establish the
    # current score's source after a conflict or inconclusive response.
    original=row.get("gis_attrs",row["attrs"])
    seen=row.get("hub_seen",('', '', 0))
    enriched=any(not a and b and b==c for a,b,c in zip(original,row["attrs"],seen))
    return dict(attrs=row["attrs"],rings=row["rings"],data_note=row["data_note"],hub_enriched=enriched,hub_candidate=row.get("hub_candidate"),hub_available=bool((row["pnu"] or row.get("interior_point")) and (configured("DATA_GO_KR_API_KEY") or configured("BLDG_HUB_API_KEY"))),values=details(row["attrs"]))

def details(attrs):
    return {t:lookup(attrs,t) for t in agent.LABEL}

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,data,kind='application/json',code=200):
        if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(code)
        for k,v in [('Content-Type',kind+'; charset=utf-8'),('Cache-Control','no-store'),
                    ('Content-Length',str(len(data))),('X-Content-Type-Options','nosniff'),
                    ('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")]:
            self.send_header(k,v)
        self.end_headers()
        self.wfile.write(data)
    def allowed(self):
        return self.headers.get('Host') in {f'{h}:{self.server.server_port}' for h in ['127.0.0.1','localhost']}
    def do_GET(self):
        if not self.allowed():return self.send({},code=403)
        path=urlsplit(self.path).path
        files={'/':('web/index.html','text/html'),'/app.js':('web/app.js','text/javascript'),
               '/style.css':('web/style.css','text/css'),'/patterns':('patterns.html','text/html'),'/verification':('verification.html','text/html')}
        if path in files:
            file,kind=files[path]
            return self.send((ROOT/file).read_bytes(),kind)
        if path=='/info':
            return self.send(dict(local=(ROOT/'local-map.json').is_file(),solar=configured('UPSTAGE_API_KEY'),
                                  evaluation=read('evaluation.json'),gisScope=read('gis-scope-evaluation.json'),live=configured('VWORLD_API_KEY'),hub=configured('DATA_GO_KR_API_KEY') or configured('BLDG_HUB_API_KEY')))
        if path in ['/map/demo','/map/local']:
            try:features=dataset(path.split('/')[-1])
            except ValueError:return self.send({},code=404)
            return self.send([dict(**f,values=details(f['attrs'])) for f in features])
        self.send({},code=404)
    def do_POST(self):
        if not self.allowed() or self.headers.get('Origin')!='http://'+self.headers.get('Host','') or self.headers.get_content_type()!='application/json':
            return self.send({},code=403)
        try:
            length=int(self.headers['Content-Length'])
            if not 0<length<=4096:raise ValueError()
            data=json.loads(self.rfile.read(length),parse_float=live_map.preserve_float_literal)
            if self.path in ['/live/search','/live/map','/live/weather']:
                if self.path=='/live/search':return self.send({'items':live_map.search(data['q'])})
                lon,lat=live_map.coord(data['lon'],data['lat'])
                if self.path=='/live/weather':return self.send(live_map.weather(lon,lat))
                rows=live_map.layer(lon,lat,data.get('kind','gis'));token=live_put(rows)
                return self.send(dict(token=token,rows=[public_live(r) for r in rows]))
            if self.path=='/custom':
                attrs=data['attrs']
                if not isinstance(attrs,list) or len(attrs)!=3 or not all(isinstance(x,str) for x in attrs[:2]):raise ValueError()
                return self.send(details(attrs))
            if self.path=='/live/hub':
                token=data['token'];i=data['id'];row=live_row(token,i)
                if not row['pnu'] and not row.get('interior_point'):return self.send({'error':'해당 건물의 필지 식별자 또는 내부 좌표가 없습니다.'},code=400)
                result=live_map.hub_for_feature(row)
                with LIVE_LOCK:
                    if token not in LIVE_CACHE:raise ValueError()
                    # Merge against current state under lock, not the pre-request snapshot.
                    result=live_map.preserve_hub_conflicts(LIVE_CACHE[token][i],result)
                    if 'hub_seen' in result:LIVE_CACHE[token][i]['hub_seen']=result['hub_seen']
                    LIVE_CACHE[token][i].update(attrs=result['attrs'],data_note=result['note'],hub_candidate=result.get('candidate_attrs'),hub_conflicts=result.get('hub_conflicts',[]))
                    updated=dict(LIVE_CACHE[token][i])
                return self.send(public_live(updated))
            if self.path!='/ask':return self.send({},code=404)
            if data['source']=='custom':
                attrs=data['attrs']
                if not isinstance(attrs,list) or len(attrs)!=3 or not all(isinstance(x,str) for x in attrs[:2]):raise ValueError()
            elif data['source']=='live':
                attrs=live_row(data['token'],data['id'])['attrs']
            else:
                rows=dataset(data['source'])
                i=data['id']
                if type(i)!=int or not 0<=i<len(rows):raise ValueError()
                attrs=rows[i]['attrs']
            self.send(agent.answer(attrs,data['target'],data['question'],agent.solar if data.get('solar') is True else None))
        except live_map.UpstreamError as exc:self.send({'error':str(exc)},code=502)
        except (TypeError,ValueError,KeyError,IndexError):self.send({'error':'입력값을 확인해 주세요.'},code=400)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int,default=8765)
    parser.add_argument('--open',action='store_true')
    args=parser.parse_args()
    with ThreadingHTTPServer(('127.0.0.1',args.port),Handler) as server:
        url=f'http://127.0.0.1:{server.server_port}'
        print(url,flush=True)
        if args.open:webbrowser.open(url)
        try:server.serve_forever()
        except KeyboardInterrupt:pass
