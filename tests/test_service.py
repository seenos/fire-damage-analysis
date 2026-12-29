import io,json,unittest
from types import SimpleNamespace
from server import Handler,details,demo
from web.agent import answer,profile,read,ROOT,PROFILES,lookup
from web.import_map import attributes

A=['공장시설','철골조',2]

def request(path,data=None,origin='http://localhost:8765'):
    payload=json.dumps(data).encode() if data else b''
    method='POST' if data else 'GET'
    header=f'{method} {path} HTTP/1.0\r\nHost: localhost:8765\r\nOrigin: {origin}\r\nContent-Type: application/json\r\nContent-Length: {len(payload)}\r\n\r\n'
    out=io.BytesIO()
    req=SimpleNamespace(makefile=lambda *args:io.BytesIO(header.encode()+payload),sendall=out.write)
    Handler(req,('127.0.0.1',10000),SimpleNamespace(server_port=8765))
    head,body=out.getvalue().split(b'\r\n\r\n',1)
    return int(head.split()[1]),body

class Service(unittest.TestCase):
    def test_known(self):
        x=lookup(A,'prop')
        self.assertEqual(x['rank'],94)
        self.assertEqual(x['rules'][0]['groups'][0],[4035,1097])
        self.assertFalse(lookup(A,'cas')['rules'])
    def test_missing(self):
        for a in [['공장시설','',2],['','벽돌조',1],['공장시설','철골조',0],['창고시설','목조',8]]:
            self.assertIsNone(profile(a))
            self.assertEqual(answer(a,'prop','근거')['mode'],'보류')
    def test_mapper(self):
        self.assertEqual(attributes('공장','일반철골구조','2'),A)
        self.assertEqual(attributes('제1종근린생활시설','기타','0'),['','',0])
        from web import live_map
        for use,wall,height,want in [
            ('교육연구시설','샌드위치패널조','2.0',['교육시설','샌드위치패널조',2]),
            ('10000','12','02',['교육시설','블록조',2]),
            ('17000','31','2.0',A),
            ('일반업무시설','철골조','3.0',['일반업무','철골조',3]),
            ('14000','32','200',['','',0]),
            ('제1종근린생활시설','경량철골구조','1.5',['','',0]),
            ('공장','일반철골구조','0',['공장시설','철골조',0]),
            ('공장','일반철골구조','2.0000000000000001',['공장시설','철골조',0]),
        ]:
            with self.subTest(use=use,wall=wall,height=height):
                self.assertEqual(attributes(use,wall,height),want)
                self.assertEqual(attributes(use,wall,height),live_map.attrs(dict(usability=use,strct_cd=wall,grnd_flr=height)))
        # Real importer entry point with tiny synthetic EPSG:5186 DBF/SHP files.
        import struct,tempfile
        from pathlib import Path
        from contextlib import redirect_stdout
        from unittest.mock import patch
        from web import import_map
        def rect(x,y,w=10,h=10):return [[x,y],[x+w,y],[x+w,y+h],[x,y+h],[x,y]]
        def polygon(rings):
            points=[p for r in rings for p in r];xs,ys=zip(*points)
            offsets=[];n=0
            for r in rings:offsets.append(n);n+=len(r)
            return struct.pack('<i4dii',5,min(xs),min(ys),max(xs),max(ys),len(rings),n)+struct.pack('<'+'i'*len(offsets),*offsets)+b''.join(struct.pack('<dd',*p) for p in points)
        x,y=200000,500000
        same=rect(x,y);rot=same[2:-1]+same[:2]+[same[2]]
        valid=rect(x+20,y);hole=rect(x+50,y,20,20);inside=rect(x+53,y+3,5,5)
        multi=[hole,inside,rect(x+80,y)];bow=rect(x+100,y);bow=[bow[0],bow[2],bow[1],bow[3],bow[0]]
        records=[(polygon([same]),2),(polygon([rot]),3),(polygon([valid]),'2.0'),(polygon([valid]),2),(polygon(multi),2),(polygon([bow]),2)]
        # Check both orders of input conflicts and valid duplicates.
        with tempfile.TemporaryDirectory() as d:
            stem=Path(d)/'fixture';stem.with_suffix('.prj').write_text('EPSG:5186',encoding='ascii')
            width=20;header_size=33+32*29;record_size=1+29*width
            fields=[]
            for i in range(29):
                field=bytearray(32);name=f'A{i}'.encode();field[:len(name)]=name;field[16]=width;fields.append(bytes(field))
            for order in (records,records[::-1]):
                with stem.with_suffix('.dbf').open('wb') as f:
                    f.write(b'\0'*4+struct.pack('<IHH',len(order),header_size,record_size)+b'\0'*20+b''.join(fields)+b'\r')
                    for blob,floor in order:
                        vals=['']*29;vals[9]='공장';vals[11]='일반철골구조';vals[26]=str(floor)
                        f.write(b' '+b''.join(v.encode('cp949').ljust(width,b' ') for v in vals))
                with stem.with_suffix('.shp').open('wb') as f:
                    f.write(b'\0'*100)
                    for i,(blob,_) in enumerate(order):f.write(struct.pack('>ii',i+1,len(blob)//2)+blob)
                with patch.object(import_map,'ROOT',Path(d)),redirect_stdout(io.StringIO()):import_map.main(stem,[x,y])
                rows=json.loads((Path(d)/'local-map.json').read_text(encoding='utf8'))
                self.assertEqual(len(rows),3)
                self.assertEqual(sum(r['attrs']==A for r in rows),2)
                self.assertEqual(sum(r['attrs']==['','',0] for r in rows),1)
                self.assertEqual(sorted(len(r['rings']) for r in rows),[1,1,3])
                self.assertTrue(all('reason' in lookup(r['attrs'],'prop') for r in rows if not all(r['attrs'])))
            # A physically truncated DBF row must fail before any output write,
            # even if the surviving bytes look like a different valid floor.
            dbf=stem.with_suffix('.dbf');original=dbf.read_bytes()
            out=Path(d)/'local-map.json';before=out.read_bytes()
            # Last record: place 20 in the floor field and end after the first digit.
            last=bytearray(original);floor_offset=header_size+(len(records)-1)*record_size+1+26*width
            last[floor_offset:floor_offset+width]=b'20'.ljust(width,b' ')
            dbf.write_bytes(last[:floor_offset+1])
            with patch.object(import_map,'ROOT',Path(d)),self.assertRaisesRegex(ValueError,'Truncated DBF record'):
                import_map.main(stem,[x,y])
            self.assertEqual(out.read_bytes(),before)
            dbf.write_bytes(original)
            # A structurally corrupt internal polygon record must stop the
            # entire import, in either order and with either center mode.
            shp=stem.with_suffix('.shp');original_shp=shp.read_bytes()
            good=polygon([same]);bad_count=bytearray(good);struct.pack_into('<i',bad_count,40,6)
            bad_offset=bytearray(good);struct.pack_into('<i',bad_offset,44,1)
            bad_parts=bytearray(good);struct.pack_into('<i',bad_parts,36,2)
            for malformed in (bytes(bad_count),bytes(bad_offset),bytes(bad_parts),good[:36]):
                for index in (0,1,len(records)-1):
                    corrupted=[blob for blob,_ in records];corrupted[index]=malformed
                    with shp.open('wb') as f:
                        f.write(b'\0'*100)
                        for i,blob in enumerate(corrupted):f.write(struct.pack('>ii',i+1,len(blob)//2)+blob)
                    for center in ([x,y],None):
                        with self.subTest(layout=len(malformed),index=index,center=center),patch.object(import_map,'ROOT',Path(d)),self.assertRaisesRegex(ValueError,'SHP polygon record layout mismatch'):
                            import_map.main(stem,center)
                        self.assertEqual(out.read_bytes(),before)
            shp.write_bytes(original_shp)
            for bad in ('EPSG:15186','EPSG:51860','unrelated 5186'):
                stem.with_suffix('.prj').write_text(bad,encoding='ascii')
                with patch.object(import_map,'ROOT',Path(d)),self.assertRaisesRegex(ValueError,'EPSG:5186 required'):
                    import_map.main(stem,[x,y])
                self.assertEqual(out.read_bytes(),before)
            stem.with_suffix('.prj').write_text('PROJCS["Korea",AUTHORITY["EPSG","5186"]]',encoding='ascii')
            with patch.object(import_map,'ROOT',Path(d)),redirect_stdout(io.StringIO()):
                import_map.main(stem,[x,y])
            # A center exactly on a boundary belongs exclusively to the next cell.
            boundary=polygon([rect(x+245,y-5)])
            with stem.with_suffix('.dbf').open('wb') as f:
                f.write(b'\0'*4+struct.pack('<IHH',2,header_size,record_size)+b'\0'*20+b''.join(fields)+b'\r')
                vals=['']*29;vals[9]='공장';vals[11]='일반철골구조';vals[26]='2'
                rec=b' '+b''.join(v.encode('cp949').ljust(width,b' ') for v in vals)
                f.write(rec*2)
            with stem.with_suffix('.shp').open('wb') as f:
                f.write(b'\0'*100)
                for i,blob in enumerate((polygon([rect(x,y)]),boundary)):
                    f.write(struct.pack('>ii',i+1,len(blob)//2)+blob)
            with patch.object(import_map,'ROOT',Path(d)),redirect_stdout(io.StringIO()):
                import_map.main(stem,[x,y])
                self.assertEqual(len(json.loads(out.read_text(encoding='utf8'))),1)
                import_map.main(stem,[x+500,y])
                self.assertEqual(len(json.loads(out.read_text(encoding='utf8'))),1)
    def test_profile_coverage(self):
        self.assertEqual(len(PROFILES),57)
        for r in PROFILES:
            self.assertGreaterEqual(r['n'],30)
            for t in ['prop','cas']:
                self.assertTrue(0<=r[t]['rank']<=100)
                self.assertLessEqual(r[t]['hits'],r['n'])
    def test_examples(self):
        cases=read('matches.json')
        self.assertEqual(len(cases),114)
        for v in cases.values():
            self.assertTrue(v['cases'])
            for c in v['cases']:
                self.assertTrue(0<=c['similarity']<=1)
                self.assertFalse({'date','address','region'}&set(c))
    def test_unsupported(self):
        self.assertEqual(answer(A,'prop','화재 발생 확률')['tools'],[])
    def test_route(self):
        for q,tools in [('근거',['patterns']),('유사 사례',['similar']),('점검 질문',['check']),('순위',['profile']),('순위 근거',['profile','patterns']),('발화 요인',['similar'])]:
            self.assertEqual(answer(A,'prop',q)['tools'],tools)
    def test_solar_mock(self):
        replies=iter([{'tools':['patterns']},{'ids':['patterns.0','patterns.1','patterns.2'],'extra':'99.9%'}])
        response=answer(A,'prop','비율',lambda _:next(replies))
        self.assertIn('Solar ·',response['mode'])
        self.assertIn('1,097/4,035',response['lines'][0])
        self.assertNotIn('99.9%',response['lines'][0])
    def test_bad_reference(self):
        for response in [[{'tools':['invalid']}],[{'tools':['profile']},{'ids':['profile.81']}],[{}]]:
            replies=iter(response)
            self.assertIn('실패',answer(A,'prop','순위',lambda _:next(replies))['mode'])
    def test_http(self):
        for path in ['/','/app.js','/style.css','/info','/patterns','/map/demo']:
            self.assertEqual(request(path)[0],200)
        self.assertEqual(len(json.loads(request('/map/demo')[1])),48)
        for path in ['/.env','/agent.py','/baseline/data/private.csv','/results/results.json','/web/agent.py','/web/app.js','/requirements.txt']:
            self.assertEqual(request(path)[0],404)
    def test_post(self):
        payload=dict(source='demo',id=0,target='prop',question='순위')
        self.assertEqual(request('/ask',payload,'http://example.org')[0],403)
        self.assertIn('94.0',json.loads(request('/ask',payload)[1])['lines'][0])
        self.assertEqual(request('/custom',dict(attrs=A))[0],200)
        self.assertEqual(request('/ask',dict(payload,id=-1))[0],400)
        for q in ('','  	  ','가'*251,'😀'*251,None,12):
            code,body=request('/ask',dict(payload,question=q))
            self.assertEqual(code,400)
            self.assertIn('입력값',json.loads(body)['error'])
        self.assertEqual(request('/ask',dict(payload,target='invalid'))[0],400)
        for source in (None,'catalog','routing','__proto__','invalid'):
            self.assertEqual(request('/ask',dict(payload,source=source))[0],400)
        self.assertEqual(request('/ask',{k:v for k,v in payload.items() if k!='source'})[0],400)
        invalid_floor=dict(source='custom',attrs=['공장시설','철골조',True],target='prop',question='1층 건물 순위')
        self.assertEqual(json.loads(request('/ask',invalid_floor)[1])['mode'],'범위 안내')
        # Run actual loopback HTTP to ensure extreme JSON integers return a
        # controlled response rather than a disconnected request thread.
        import http.client,threading
        from http.server import ThreadingHTTPServer
        from unittest.mock import patch
        from web import live_map
        with patch.object(live_map,'fetch_json') as upstream,ThreadingHTTPServer(('127.0.0.1',0),Handler) as httpd:
            t=threading.Thread(target=httpd.serve_forever,daemon=True);t.start()
            port=httpd.server_port
            try:
                for endpoint in ('/live/map','/live/weather'):
                    for x,y in ((10**400,36.6),(127,10**400),(-10**400,36.6)):
                        conn=http.client.HTTPConnection('127.0.0.1',port,timeout=5)
                        try:
                            conn.request('POST',endpoint,json.dumps({'lon':x,'lat':y}),{'Content-Type':'application/json','Origin':f'http://127.0.0.1:{port}'})
                            r=conn.getresponse();self.assertEqual(r.status,400)
                            self.assertIn('error',json.loads(r.read()))
                        finally:conn.close()
                # Raw HTTP numeric literals must not round into a supported floor.
                for literal in ('2.0000000000000001','1.99999999999999999','2.000000000000001'):
                    body='{"attrs":["공장시설","철골조",'+literal+']}'
                    conn=http.client.HTTPConnection('127.0.0.1',port,timeout=5)
                    try:
                        conn.request('POST','/custom',body.encode(),{'Content-Type':'application/json','Origin':f'http://127.0.0.1:{port}'})
                        r=conn.getresponse();self.assertEqual(r.status,200)
                        self.assertIn('reason',json.loads(r.read())['prop'])
                    finally:conn.close()
                upstream.assert_not_called()
            finally:httpd.shutdown();t.join()
    def test_results(self):
        d=read('evaluation.json')
        self.assertEqual((d['available'],d['total']),(32372,48865))
        self.assertEqual(round(d['prop']['full']['pairs']['auc'],4),.7495)
        self.assertEqual(round(d['cas']['full']['single']['auc'],4),.6141)
    def test_offline(self):
        page=(ROOT/'demo.html').read_text(encoding='utf8')
        self.assertNotIn('fetch(',page)
        self.assertNotIn('UPSTAGE_API_KEY',page)
        self.assertNotIn('"local":',page)
        self.assertIn('const snapshot=',page)
