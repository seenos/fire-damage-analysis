import json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from web import agent,live_map
import server
from web.config import load_env,configured
from tests.test_service import request

A=['공장시설','철골조',2]
PNU='3611010100100010000'
R={'sigunguCd':'36110','bjdongCd':'10100','platGbCd':'0','bun':'0001','ji':'0000','mgmBldrgstPk':'pk1','mainPurpsCdNm':'공장','strctCdNm':'일반철골구조','grndFlrCnt':2}

def shape(x=127.0):
    return {'type':'Polygon','coordinates':[[[x,36.6],[x+.00003,36.6],[x+.00003,36.60003],[x,36.60003],[x,36.6]]]}

def geom(x=127.0,pk='pk1',pnu=PNU,attrs=True):
    p={'pnu':pnu,'mgmBldrgstPk':pk}
    if attrs:p.update(usability='17000',strct_cd='31',grnd_flr=2)
    return {'geometry':shape(x),'properties':p}

def vw_payload(features,status='OK'):
    return {'response':{'status':status,'page':{'total':1},'result':{'featureCollection':{'features':features}}}}

class Integration(unittest.TestCase):
    def test_geographic_numeric_precision_and_floor_precision_are_separate(self):
        import io,itertools,copy
        # Test actual upstream JSON parsing, not pre-rounded Python values.
        for literal,floor in itertools.product(('127.0','127.00000000000001','127.000000000000001','127.000000000000000'),(2,3)):
            first=geom();second=geom()
            second['properties']['grnd_flr']=floor
            for point in second['geometry']['coordinates'][0]:
                if point[0]==127.0:point[0]='RAW_COORD'
            for order in ((first,second),(second,first),(second,)):
                raw=json.dumps(vw_payload(list(order))).replace('"RAW_COORD"',literal).encode()
                with self.subTest(literal=literal,floor=floor,rows=len(order)),patch.object(live_map,'vw_params',return_value={}),patch('urllib.request.urlopen',return_value=io.BytesIO(raw)):
                    rows=live_map.layer(127,36.6)
                self.assertEqual(len(rows),1)
                expected=['','',0] if len(order)==2 and floor!=2 else ['공장시설','철골조',floor]
                self.assertEqual(rows[0]['attrs'],expected)
                if not all(expected):self.assertIn('reason',agent.lookup(rows[0]['attrs'],'prop'))
        # Numeric JSON strings are not coordinates; near-integral floors
        # must not become a valid integer in the same parsed feature.
        f=geom();f['properties']['grnd_flr']='RAW_FLOOR'
        raw=json.dumps(vw_payload([f])).replace('"RAW_FLOOR"','2.0000000000000001').encode()
        with patch.object(live_map,'vw_params',return_value={}),patch('urllib.request.urlopen',return_value=io.BytesIO(raw)):
            rows=live_map.layer(127,36.6)
        self.assertEqual(rows[0]['attrs'],['공장시설','철골조',0])
        f=geom();f['geometry']['coordinates'][0][0][0]='127.000000000000001'
        with patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value=vw_payload([f])):
            self.assertRaises(live_map.UpstreamError,live_map.layer,127,36.6)

    def test_diagonal_midpoints_before_geographic_rounding(self):
        import copy,itertools
        from decimal import Decimal as D
        # Decimal arithmetic constructs exact midpoints, not arbitrary nearby
        # vertices. Vary the position across a 12-decimal rounding interval.
        # Test both conflict and repeated identical records through layer().
        for i in range(1,101):
            a=[D('127')+D(i)*D('0.0000000000001'), D('36.6')]
            b=[a[0]+D('.0000310000002'),a[1]+D('.0000190000004')]
            c=[b[0],a[1]]
            m=[(x+y)/2 for x,y in zip(a,b)]
            def polygon(vertices):
                return {'type':'Polygon','coordinates':[[list(map(float,p)) for p in vertices]]}
            g=geom();g['geometry']=polygon([a,b,c,a])
            h=copy.deepcopy(g);h['geometry']=polygon([a,m,b,c,a])
            self.assertTrue(live_map.valid_geometry(g['geometry']))
            self.assertTrue(live_map.valid_geometry(h['geometry']))
            # Preserve a real nearby corner outside the existing precision
            # policy, even if the projected display rounds it away.
            bent=[m[0],m[1]+D('.000000001')]
            distinct=polygon([a,bent,b,c,a])
            self.assertNotEqual(live_map.geometry_key(g['geometry'],12),live_map.geometry_key(distinct,12))
            for floor,reverse in itertools.product((2,3),(False,True)):
                h['properties']['grnd_flr']=floor
                rotated=copy.deepcopy(h)
                if reverse:
                    rotated['geometry']['coordinates'][0].reverse()
                for order in ((g,rotated),(rotated,g)):
                    with self.subTest(i=i,floor=floor,reverse=reverse),patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value=vw_payload(list(order))):
                        rows=live_map.layer(127,36.6)
                    self.assertEqual(len(rows),1)
                    self.assertEqual(rows[0]['attrs'],A if floor==2 else ['', '', 0])
                    if floor==3:self.assertIn('reason',agent.lookup(rows[0]['attrs'],'prop'))

    def test_exact_raw_json_midpoints_at_sub_float_precision(self):
        import io,itertools
        from decimal import Decimal as D
        # Actual JSON numeric literals, not Python floats pre-converted by the
        # test fixture. Four precision levels, 100 offsets each.
        for places,i in itertools.product(range(12,16),range(1,101)):
            delta=D(i).scaleb(-places)
            a=(D('127'),D('36.6'))
            b=(a[0]+D('.00010')+delta,a[1]+D('.00009')+2*delta)
            c=(b[0],a[1]);mid=tuple((x+y)/2 for x,y in zip(a,b))
            def polygon(vertices):
                return {'type':'Polygon','coordinates':[[[str(x),str(y)] for x,y in vertices]]}
            first=geom();first['geometry']=polygon([a,b,c,a])
            second=geom();second['geometry']=polygon([a,mid,b,c,a])
            for floor,reverse in itertools.product((2,3),(False,True)):
                second['properties']['grnd_flr']=floor
                pair=[first,second] if not reverse else [second,first]
                payload=json.dumps(vw_payload(pair))
                for point in (a,b,c,mid):
                    for value in point:payload=payload.replace('"'+str(value)+'"',str(value))
                with self.subTest(places=places,i=i,floor=floor,reverse=reverse),patch.object(live_map,'vw_params',return_value={}),patch('urllib.request.urlopen',return_value=io.BytesIO(payload.encode())):
                    rows=live_map.layer(127,36.6)
                self.assertEqual(len(rows),1)
                self.assertEqual(rows[0]['attrs'],A if floor==2 else ['', '', 0])
                if floor==3:self.assertIn('reason',agent.lookup(rows[0]['attrs'],'prop'))

    def test_source_conflicts_precede_display_projection(self):
        import copy,itertools
        shell=[[126.9999999,36.59999996],[127.0000999,36.60009996],[127.0000999,36.59999996],[126.9999999,36.59999996]]
        hole=[[127.00004994,36.60004996],[127.00006994,36.60006996],[127.00006994,36.60004996],[127.00004994,36.60004996]]
        first=geom();first['geometry']={'type':'Polygon','coordinates':[shell,hole]}
        second=copy.deepcopy(first);second['geometry']['coordinates'][0].insert(1,[127.0000499,36.60004996])
        self.assertTrue(live_map.valid_geometry(first['geometry']))
        self.assertTrue(live_map.valid_geometry(second['geometry']))
        self.assertTrue(live_map.polygons(first['geometry'],127,36.6))
        self.assertFalse(live_map.polygons(second['geometry'],127,36.6))
        shown=0
        for dx,dy,floor,reverse in itertools.product(range(-2,3),range(-2,3),(2,3),(False,True)):
            second['properties']['grnd_flr']=floor
            order=[second,first] if reverse else [first,second]
            with self.subTest(dx=dx,dy=dy,floor=floor,reverse=reverse),patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value=vw_payload(order)):
                rows=live_map.layer(127+dx*1e-8,36.6+dy*1e-8)
            self.assertLessEqual(len(rows),1)
            if rows:
                shown+=1
                self.assertEqual(rows[0]['attrs'],A if floor==2 else ['', '', 0])
        self.assertGreater(shown,0)
        # Isolate the ordering guarantee: even when projection rejects just
        # one source row, both still participate in original identity checks.
        second['properties']['grnd_flr']=3
        for reverse in (False,True):
            ordered=[second,first] if reverse else [first,second]
            display=live_map.polygons(first['geometry'],127,36.6)
            with patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value=vw_payload(ordered)),patch.object(live_map,'polygons',side_effect=[[],display] if reverse else [display,[]]):
                rows=live_map.layer(127,36.6)
                self.assertEqual(len(rows),1);self.assertEqual(rows[0]['attrs'],['','',0])
                self.assertFalse(rows[0]['unique_pk'])

    def test_live_hub_active_provenance_on_failed_retry(self):
        for original in (True,False):
            with patch.dict(os.environ,{'VWORLD_API_KEY':'dummy','DATA_GO_KR_API_KEY':'dummy'},clear=True),patch.object(live_map,'fetch_json',return_value=vw_payload([geom(attrs=original)])):
                code,body=request('/live/map',{'lon':127,'lat':36.6});self.assertEqual(code,200)
                token=json.loads(body)['token'];self.assertFalse(json.loads(body)['rows'][0]['hub_enriched'])
                with patch.object(live_map,'hub_records',return_value=[R]):
                    code,body=request('/live/hub',{'token':token,'id':0})
                self.assertEqual(code,200);self.assertEqual(json.loads(body)['hub_enriched'],not original)
                prior=server.live_row(token,0)
                with patch.object(live_map,'hub_records',side_effect=live_map.UpstreamError('fixture failure')):
                    code,body=request('/live/hub',{'token':token,'id':0})
                self.assertEqual(code,502)
                self.assertEqual(server.live_row(token,0),prior)
                self.assertEqual(server.public_live(prior)['hub_enriched'],not original)

    def test_nested_incomplete_vworld_geometry_cannot_authorize_hub(self):
        import copy
        good=geom(attrs=False)
        # Include incomplete nested arrays at all supported GeoJSON depths,
        # including missing coordinate pairs, nulls and invalid numeric types.
        cases=[('Polygon',v) for v in ([],[[]],[None],[[[]]],[[None]*4],[[[127]]*4],[[[127,True]]*4])]
        cases += [('MultiPolygon',v) for v in ([],[[]],[None],[[[]]],[[None]],[[[[]]]],[[[None]*4]])]
        for typ,coords in cases:
            bad={'geometry':{'type':typ,'coordinates':coords},'properties':{}}
            for order in ([good,bad],[bad,good]):
                with self.subTest(typ=typ,coords=coords),patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value=vw_payload(order)),patch.object(live_map,'hub_records') as hub:
                    self.assertEqual(request('/live/map',{'lon':127,'lat':36.6})[0],502)
                    hub.assert_not_called()
        # A valid multipolygon remains usable.
        f=geom();f['geometry']={'type':'MultiPolygon','coordinates':[shape()['coordinates'],shape(127.00012)['coordinates']]}
        with patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value=vw_payload([f])):
            rows=live_map.layer(127,36.6)
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['attrs'],A)

    def test_nonempty_unsupported_not_missing(self):
        for bad in ('0_2','2.0000000000000001','2e0','２','2.01','1_0'):
            with self.subTest(floor=bad):self.assertEqual(live_map.floors(bad),0)
        for good in (' 02 ','2.00',2,2.0):
            self.assertEqual(live_map.floors(good),2)
        f=geom()
        f['properties'].update(usability='14000',strct_cd='32')
        with patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value=vw_payload([f])):
            rows=live_map.layer(127.0,36.6)
        self.assertEqual(rows[0]['attrs'],['','',2])
        for bad in (True,False,0,200,1.5,'true'):
            self.assertEqual(live_map.floors(bad),0)
        self.assertEqual(live_map.floors('2'),2)
        # Use raw JSON, not a Python float that has already lost the digits.
        for literal in ('2.0000000000000001','1.99999999999999999','2.000000000000001'):
            value=json.loads(literal,parse_float=live_map.preserve_float_literal)
            self.assertEqual(live_map.floors(value),0)
        for literal in ('2','2.0','2.00'):
            self.assertEqual(live_map.floors(json.loads(literal,parse_float=live_map.preserve_float_literal)),2)
        # Verify decoding at the upstream HTTP entry point, not only the helper.
        import io
        for literal,expected in [('2.0000000000000001',0),('1.99999999999999999',0),('2.0',2)]:
            raw=io.BytesIO(('{"grnd_flr":'+literal+'}').encode())
            with patch('urllib.request.urlopen',return_value=raw):
                decoded=live_map.fetch_json(live_map.VW+'data',{})
                self.assertEqual(live_map.floors(decoded['grnd_flr']),expected)
        for code in ('17','170','170000','17999','17001','17000extra','１７０００',170000):
            with self.subTest(code=code):
                self.assertEqual(live_map.attrs({'usability':code,'strct_cd':'31','grnd_flr':2}),['','철골조',2])
        for code,expected in [('01000','단독주택'),('02000','공동주택'),('07000','판매시설'),('17000','공장시설'),('18000','창고시설'),('10004','교육시설'),('14200','일반업무')]:
            self.assertEqual(live_map.attrs({'usability':code,'strct_cd':'31','grnd_flr':2})[0],expected)
        self.assertIn('값 있음(지원 분류와 대응 불가)',rows[0]['data_note'])
        self.assertIn('reason',agent.lookup(rows[0]['attrs'],'prop'))
        # Explicit lightweight steel is not missing information. Either
        # direction of conflict with general steel must hold the score.
        for gis,hubs in [('32','일반철골구조'),('경량철골구조','일반철골구조'),('31','경량철골구조')]:
            f=geom();f['properties']['strct_cd']=gis
            with self.subTest(gis=gis,hub=hubs),patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value=vw_payload([f])):
                row=live_map.layer(127,36.6)[0]
                result=live_map.reconcile(row,[dict(R,strctCdNm=hubs)])
                self.assertEqual(result['attrs'],['공장시설','',2])
                self.assertIn(1,result['hub_conflicts'])
                self.assertIn('reason',agent.lookup(result['attrs'],'prop'))
                self.assertEqual(live_map.reconcile(dict(row,hub_conflicts=result['hub_conflicts']),[R])['attrs'][1],'')
        # Truly absent structures can still be enriched by an exact unique ID.
        row=geom();row['properties']['strct_cd']=''
        with patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value=vw_payload([row])):
            self.assertEqual(live_map.reconcile(live_map.layer(127,36.6)[0],[R])['attrs'],A)
        # Code-only evidence, internally inconsistent HUB fields and invalid
        # floor values are explicit values, not missing data.
        for update,expected,index in [
            ({'strctCdNm':'','strctCd':'32'},['공장시설','',2],1),
            ({'strctCdNm':None,'strctCd':32},['공장시설','',2],1),
            ({'strctCdNm':'일반철골구조','strctCd':'32'},['공장시설','',2],1),
            ({'strctCdNm':'경량철골구조','strctCd':'31'},['공장시설','',2],1),
            *[({'grndFlrCnt':v},['공장시설','철골조',0],2) for v in (200,1.5,'1.5',True,False,0,'NaN','-1')],
            ({'mainPurpsCdNm':'','mainPurpsCd':'03000'},['','철골조',2],0),
        ]:
            with self.subTest(hub=update),patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value=vw_payload([geom()])):
                row=live_map.layer(127,36.6)[0]
                result=live_map.reconcile(row,[dict(R,**update)])
                self.assertEqual(result['attrs'],expected)
                self.assertIn(index,result['hub_conflicts'])
                self.assertIn('reason',agent.lookup(result['attrs'],'prop'))
                self.assertIn('reason',agent.lookup(live_map.reconcile(dict(row,hub_conflicts=result['hub_conflicts']),[R])['attrs'],'prop'))
        for update in ({'strctCdNm':'','strctCd':'31'},{'strctCdNm':'일반철골구조','strctCd':'31'},{'grndFlrCnt':None},{'grndFlrCnt':'  '}):
            with self.subTest(hub=update),patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value=vw_payload([geom()])):
                self.assertEqual(live_map.reconcile(live_map.layer(127,36.6)[0],[dict(R,**update)])['attrs'],A)
        for value,want in [(None,A),('',A),(200,['공장시설','철골조',0]),(True,['공장시설','철골조',0])]:
            f=geom();f['properties']['grnd_flr']=value
            with self.subTest(gis=value),patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value=vw_payload([f])):
                self.assertEqual(live_map.reconcile(live_map.layer(127,36.6)[0],[R])['attrs'],want)


    def test_env_precedence_and_no_execution(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'UPSTAGE_API_KEY':'existing'},clear=True):
            p=Path(d)/'.env';p.write_text('UPSTAGE_API_KEY=override\nVWORLD_API_KEY="dummy"\nUNRELATED=bad\nDATA_GO_KR_API_KEY=\n',encoding='utf8')
            load_env(p)
            self.assertEqual(os.getenv('UPSTAGE_API_KEY'),'existing');self.assertEqual(os.getenv('VWORLD_API_KEY'),'dummy');self.assertNotIn('UNRELATED',os.environ);self.assertFalse(configured('DATA_GO_KR_API_KEY'))
            dct=json.loads(request('/info')[1]);self.assertTrue(dct['solar']);self.assertTrue(dct['live']);self.assertNotIn('existing',str(dct))
    def test_solar_json(self):
        class Fake:
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def read(self):return b'{"choices":[{"message":{"content":"{\\"tools\\":[\\"profile\\"]}"}}]}'
        with patch.dict(os.environ,{'UPSTAGE_API_KEY':'dummy'},clear=True),patch('urllib.request.urlopen',return_value=Fake()) as mock:
            self.assertEqual(agent.solar([{'role':'user','content':'test'}]),{'tools':['profile']})
            req=mock.call_args.args[0];self.assertEqual(json.loads(req.data)['response_format'],{'type':'json_object'})
    def test_trimmed_request_keys(self):
        with patch.dict(os.environ,{'UPSTAGE_API_KEY':' dummy-solar \n','VWORLD_API_KEY':' dummy-vw \n'},clear=True):
            self.assertEqual(live_map.vw_params()['key'],'dummy-vw')
            for val,want in [('   ','http://localhost:8765'),(' https://example.test \n','https://example.test')]:
                with patch.dict(os.environ,{'VWORLD_DOMAIN':val}):
                    self.assertEqual(live_map.vw_params()['domain'],want)
            with patch('urllib.request.urlopen',side_effect=TimeoutError('mock')) as fetch:
                with self.assertRaises(TimeoutError):agent.solar([])
                self.assertEqual(fetch.call_args.args[0].headers['Authorization'],'Bearer dummy-solar')
                for val,want in [('  ','solar-mini-4-5'),(' custom-model \n','custom-model')]:
                    with patch.dict(os.environ,{'SOLAR_MODEL':val}):
                        with self.assertRaises(TimeoutError):agent.solar([])
                        self.assertEqual(json.loads(fetch.call_args.args[0].data)['model'],want)
        for key in ('DATA_GO_KR_API_KEY','BLDG_HUB_API_KEY'):
            with patch.dict(os.environ,{key:' dummy%2Bkey \n'},clear=True),patch('web.live_map.fetch_json',return_value={'response':{'header':{'resultCode':'00'},'body':{'totalCount':0,'items':{}}}}) as fetch:
                self.assertEqual(live_map.hub_records(PNU),[])
                self.assertEqual(fetch.call_args.args[1]['serviceKey'],'dummy+key')
    def test_hub_verified_subclasses(self):
        for code,name,label in [('01001','단독주택','단독주택'),('02001','아파트','공동주택'),('07100','소매시장','판매시설'),('17100','공장','공장시설'),('18001','창고','창고시설'),('01002','다중주택','단독주택'),('01003','다가구주택','단독주택'),('02002','연립주택','공동주택'),('02003','다세대주택','공동주택'),('04001','일반음식점','음식점')]:
            with self.subTest(code=code):
                want=[label,'철골조',2]
                base=dict(attrs=want,gis_attrs=want,pnu=PNU,hub_pk='pk1',unique_pk=True)
                for nm in (name,label,''):
                    r=dict(R,mainPurpsCdNm=nm,mainPurpsCd=code)
                    self.assertEqual(live_map.reconcile(base,[r])['attrs'],want)
                    self.assertEqual(live_map.reconcile(dict(base,attrs=['','',0],gis_attrs=['','',0]),[r])['attrs'],want)
                self.assertEqual(live_map.reconcile(base,[dict(R,mainPurpsCdNm=('단독주택' if label!='단독주택' else '공동주택'),mainPurpsCd=code)])['attrs'][0],'')
                # No impact on the numeric GIS evaluation scope.
                self.assertEqual(live_map.attrs(dict(usability=code,strct_cd='31',grnd_flr=2))[0],'')
                self.assertEqual(live_map.reconcile(base,[dict(R,mainPurpsCdNm=label,mainPurpsCd=code[:2]+'999')])['attrs'][0],'')
    def test_hub_retry_note_requires_active_enrichment(self):
        base=dict(attrs=['공장시설','',2],gis_attrs=['공장시설','',2],pnu=PNU,hub_pk='pk1',unique_pk=True,rings=[],data_note='GIS 결측')
        token=server.live_put([base])
        for records,want,retained in [([R],A,False),([],A,True),([dict(R,mgmBldrgstPk='other')],base['gis_attrs'],False),([],base['gis_attrs'],False),([R],A,False),([],A,True),([R,R],base['gis_attrs'],False),([],base['gis_attrs'],False)]:
            with self.subTest(records=len(records),retained=retained),patch('web.live_map.hub_records',return_value=records):
                status,body=request('/live/hub',dict(token=token,id=0))
                self.assertEqual(status,200);r=json.loads(body)
                self.assertEqual(r['attrs'],want)
                self.assertEqual('이전 1:1 확인값 유지' in r['data_note'],retained)
                if want==base['gis_attrs']:self.assertIn('GIS 확인값만 사용',r['data_note'])
                self.assertEqual('reason' in r['values']['prop'],want==base['gis_attrs'])
        # Empty response prepared before a conflicting/other-ID result arrives:
        # merge against actual current state, do not revive stale enrichment.
        exact=live_map.reconcile(base,[R]);active=dict(base,attrs=exact['attrs'],hub_seen=exact['hub_seen'])
        stale=live_map.reconcile(active,[]);self.assertEqual(stale['attrs'],A)
        dropped=dict(active,attrs=base['gis_attrs'])
        after=live_map.preserve_hub_conflicts(dropped,stale)
        self.assertEqual(after['attrs'],base['gis_attrs']);self.assertNotIn('이전 1:1 확인값 유지',after['note'])
        # Real structure classes differ; never equate code 32 with sandwich
        # panel or code 22 with reinforced concrete. Zero remains unmodelled.
        for name,code,wall in [('샌드위치패널조','32','샌드위치패널조'),('철근콘크리트구조','22','철근콘크리트조')]:
            attrs=['공장시설',wall,2];row=dict(base,attrs=attrs,gis_attrs=attrs)
            r=live_map.reconcile(row,[dict(R,strctCdNm=name,strctCd=code)])
            self.assertEqual(r['attrs'][1],'');self.assertIn(1,r['hub_conflicts'])
    def test_scope(self):
        self.assertEqual(agent.answer(A,'prop','이 건물에서 화재가 생길 가능성이 몇 퍼센트야?')['mode'],'범위 안내')
    def test_layer_dedup_and_missing(self):
        g=geom();g2=geom(127.00012,pk='pk1',attrs=False)
        with patch.dict(os.environ,{'VWORLD_API_KEY':'dummy'},clear=True),patch('web.live_map.fetch_json',return_value=vw_payload([g,g,g2])):
            rows=live_map.layer(127,36.6)
        self.assertEqual(len(rows),2);self.assertEqual(rows[0]['attrs'],A);self.assertEqual(rows[1]['attrs'],['','',0]);self.assertFalse(rows[0]['single_parcel_feature']);self.assertFalse(rows[0]['unique_pk'])
        for row in rows:
            self.assertEqual(live_map.reconcile(row,[R])['attrs'],row['attrs'])
        def page_payload(features,page,total=2,status='OK',records=None):
            payload=vw_payload(features,status);payload['response']['page']={'total':total,'current':page}
            if records is not None:payload['response']['record']={'total':records}
            return payload
        missing=page_payload([g2],2)
        del missing['response']['page']['current']
        for second in (missing,page_payload([g],2),page_payload([None],2),page_payload([{}],2)):
            with self.subTest(page=second),patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',side_effect=[page_payload([g],1),second]):
                self.assertRaises(live_map.UpstreamError,live_map.layer,127,36.6)
        for second in [page_payload([],2,status='NOT_FOUND'),page_payload([],2),page_payload([g2],2,total=1),page_payload([g2],1)]:
            with self.subTest(second=second['response']['status']),patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',side_effect=[page_payload([g],1),second]) as fetch:
                self.assertRaisesRegex(live_map.UpstreamError,'불완전',live_map.layer,127,36.6)
                self.assertEqual(fetch.call_count,2)
            with patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',side_effect=[page_payload([g],1),second]):
                self.assertEqual(request('/live/map',{'lon':127,'lat':36.6})[0],502)
        with patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',side_effect=[page_payload([g],1,records=3),page_payload([g2],2,records=3)]):
            self.assertRaisesRegex(live_map.UpstreamError,'전체 자료 수',live_map.layer,127,36.6)
        with patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',side_effect=[page_payload([g],1,records=2),page_payload([g2],2,records=2)]):
            rows=live_map.layer(127,36.6)
            self.assertEqual(len(rows),2);self.assertFalse(rows[0]['unique_pk']);self.assertFalse(rows[1]['unique_pk'])
            self.assertIsNone(agent.profile(live_map.reconcile(rows[1],[R])['attrs']))
        with patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value={'response':{'status':'NOT_FOUND'}}):
            self.assertEqual(live_map.layer(127,36.6),[])
        # Exclude wholly displaced shapes but preserve boundary-crossing
        # footprints instead of requiring an arbitrary center/vertex inside.
        import math
        dx=250/(111320*math.cos(math.radians(36.6)))
        far=geom(127.02,pk='other')
        crossing=geom(127+dx-.00001,pk='edge')
        outside=geom(127+dx+.00001,pk='outside')
        with patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value=vw_payload([g,far,crossing,outside])):
            rows=live_map.layer(127,36.6)
            self.assertEqual([r['hub_pk'] for r in rows],['pk1','edge'])
        import copy
        rotated=copy.deepcopy(g);ring=rotated['geometry']['coordinates'][0][:-1]
        ring=ring[2:]+ring[:2];rotated['geometry']['coordinates']=[ring+[ring[0]]]
        reversed_g=copy.deepcopy(g);reversed_g['geometry']['coordinates'][0].reverse()
        close=geom(127.000000001,pk='other')
        with patch.dict(os.environ,{'VWORLD_API_KEY':'dummy'},clear=True),patch('web.live_map.fetch_json',return_value=vw_payload([g,rotated,reversed_g,close])):
            normalized=live_map.layer(127,36.6)
        self.assertEqual(len(normalized),2)
        self.assertEqual(normalized[0]['attrs'],A)
        # A redundant vertex on the same straight segment is not a new building.
        densified=copy.deepcopy(g)
        ring=densified['geometry']['coordinates'][0]
        a,b=ring[0],ring[1]
        ring.insert(1,[(a[0]+b[0])/2,a[1]])
        densified['properties']['grnd_flr']=3
        with patch.dict(os.environ,{'VWORLD_API_KEY':'dummy'},clear=True),patch('web.live_map.fetch_json',return_value=vw_payload([g,densified])):
            result=live_map.layer(127,36.6)
        self.assertEqual(len(result),1);self.assertEqual(result[0]['attrs'],['','',0])
        # Consecutive repeats are the same surface, regardless of which row
        # reports the conflicting floor count or where a repeat is inserted.
        import itertools
        for first_floors,second_floors in ((2,3),(3,2),(2,2)):
            normal=copy.deepcopy(g);normal['properties']['grnd_flr']=first_floors
            repeated=copy.deepcopy(g);repeated['properties']['grnd_flr']=second_floors
            ring=repeated['geometry']['coordinates'][0];ring.insert(2,ring[2][:]);ring.append(ring[-1][:])
            self.assertTrue(live_map.valid_geometry(repeated['geometry']))
            self.assertEqual(live_map.geometry_key(normal['geometry']),live_map.geometry_key(repeated['geometry']))
            for order in itertools.permutations((normal,repeated)):
                with self.subTest(floors=(first_floors,second_floors)),patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value=vw_payload(list(order))):
                    rows=live_map.layer(127,36.6);self.assertEqual(len(rows),1)
                    want=A if first_floors==second_floors else ['', '', 0]
                    self.assertEqual(rows[0]['attrs'],want)
                    if want!=A:self.assertIsNone(agent.profile(rows[0]['attrs']))
        # Exact diagonal collinearity normalized, but tiny genuine corner retained.
        outer=[[127.0,36.0],[127.02,36.02],[127.02,36.0],[127.0,36.0]]
        tri={'type':'Polygon','coordinates':[outer]}
        same={'type':'Polygon','coordinates':[[outer[0],[127.01,36.01],*outer[1:]]]}
        bent={'type':'Polygon','coordinates':[[outer[0],[127.01,36.010000001],*outer[1:]]]}
        self.assertEqual(live_map.geometry_key(tri),live_map.geometry_key(same))
        self.assertNotEqual(live_map.geometry_key(tri),live_map.geometry_key(bent))
        self.assertEqual(live_map.geometry_key(tri),live_map.geometry_key({'type':'Polygon','coordinates':[list(reversed(same['coordinates'][0]))]}))
        different=copy.deepcopy(rotated);different['properties']['grnd_flr']=3
        with patch.dict(os.environ,{'VWORLD_API_KEY':'dummy'},clear=True),patch('web.live_map.fetch_json',return_value=vw_payload([g,different])):
            self.assertEqual(live_map.layer(127,36.6)[0]['attrs'],['','',0])
        # Same projected screen footprint is not sufficient; preserve holes
        # and multipolygon grouping when canonicalizing.
        g_with_hole=copy.deepcopy(g['geometry']);g_with_hole['coordinates'].append([[127.000005,36.600005],[127.000015,36.600005],[127.000015,36.600015],[127.000005,36.600015],[127.000005,36.600005]])
        self.assertNotEqual(live_map.geometry_key(g_with_hole),live_map.geometry_key(g['geometry']))
        mp={'type':'MultiPolygon','coordinates':[g['geometry']['coordinates'],g2['geometry']['coordinates']]}
        self.assertEqual(live_map.geometry_key(mp),live_map.geometry_key(dict(mp,coordinates=list(reversed(mp['coordinates'])))))
    def test_rounded_topology(self):
        # Nonzero source area, but projection rounded to centimetres collapses.
        g=geom()
        g['geometry']={'type':'Polygon','coordinates':[[[127.0,36.6],[127.0001,36.6000000001],[127.0002,36.6],[127.0,36.6]]]}
        self.assertTrue(live_map.valid_geometry(g['geometry']))
        self.assertEqual(live_map.polygons(g['geometry'],127,36.6),[])
        valid=geom(127.00012,attrs=False)
        with patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value=vw_payload([g,valid])):
            rows=live_map.layer(127,36.6)
            self.assertEqual(len(rows),1)
            self.assertFalse(rows[0]['unique_pk'])
            self.assertFalse(rows[0]['single_parcel_feature'])
            self.assertIn('reason',agent.lookup(live_map.reconcile(rows[0],[R])['attrs'],'prop'))
        # A hole that collapses at display precision cannot become a filled
        # polygon, and ordinary valid holes and disjoint components survive.
        shell=shape()['coordinates'][0]
        tiny=[[127.00001,36.60001],[127.00002,36.6000100001],[127.000024,36.60001],[127.00001,36.60001]]
        with_hole={'type':'Polygon','coordinates':[shell,tiny]}
        self.assertTrue(live_map.valid_geometry(with_hole))
        self.assertEqual(live_map.polygons(with_hole,127,36.6),[])
        self.assertTrue(live_map.polygons(shape(),127,36.6))
        multi={'type':'MultiPolygon','coordinates':[shape()['coordinates'],shape(127.00012)['coordinates']]}
        self.assertEqual(len(live_map.polygons(multi,127,36.6)),2)
    def test_exact_hub_and_conflict(self):
        for key in (0,'0','000','미확인','미상',True,False,'-','null','N/A','NaN','undefined','Infinity'):
            with self.subTest(key=key),patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value=vw_payload([geom(pk=key,attrs=False)])):
                row=live_map.layer(127,36.6)[0]
                self.assertFalse(row['unique_pk'])
                self.assertIsNone(agent.profile(live_map.reconcile(row,[dict(R,mgmBldrgstPk=key)])['attrs']))
        ambiguous=geom(pk='pk2',attrs=False)
        ambiguous['properties']['mgm_bldrgst_pk']='pk1'
        with patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value=vw_payload([ambiguous,geom(127.00012,attrs=False)])):
            rows=live_map.layer(127,36.6)
            self.assertFalse(any(r['unique_pk'] for r in rows))
        with patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value=vw_payload([geom(attrs=False)])):
            row=live_map.layer(127,36.6)[0]
        self.assertEqual(live_map.reconcile(row,[dict(R,mgm_bldrgst_pk='pk1')])['attrs'],A)
        for records in ([dict(R,mgm_bldrgst_pk='pk2')],[R,dict(R,mgmBldrgstPk='pk2',mgm_bldrgst_pk='pk1')]):
            self.assertIsNone(agent.profile(live_map.reconcile(row,records)['attrs']))
        base={'attrs':['','',0],'pnu':PNU,'hub_pk':'pk1','unique_pk':True,'single_parcel_feature':True}
        self.assertEqual(live_map.reconcile(base,[R])['attrs'],A)
        self.assertEqual(live_map.reconcile(base,[R,R])['attrs'],base['attrs'])
        result=live_map.reconcile(dict(base,attrs=['공동주택','철골조',2]),[R]);self.assertEqual(result['attrs'],['','철골조',2]);self.assertIn('보류',result['note'])
        result=live_map.reconcile(dict(base,hub_pk=''),[R]);self.assertEqual(result['attrs'],base['attrs']);self.assertEqual(result['candidate_attrs'],A)
    def test_overlap_conflicts_and_repeated_hub(self):
        g=geom();g2=geom();g2['properties']['grnd_flr']=7
        with patch.dict(os.environ,{'VWORLD_API_KEY':'dummy'},clear=True),patch('web.live_map.fetch_json',return_value=vw_payload([g,g2])):
            rows=live_map.layer(127,36.6)
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['attrs'],['','',0]);self.assertFalse(rows[0]['hub_pk'])
        # A conflicting duplicate must never erase an identity collision with B,
        # even when input order changes or the duplicate reports another ID.
        import itertools,copy
        b=geom(127.00012,pk='pk1',attrs=False)
        for conflict_pk in ('pk1','other',''):
            duplicate=copy.deepcopy(g2);duplicate['properties']['mgmBldrgstPk']=conflict_pk
            for order in itertools.permutations([g,duplicate,b]):
                with self.subTest(conflict_pk=conflict_pk),patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value=vw_payload(list(order))):
                    rows=live_map.layer(127,36.6)
                    row=next(r for r in rows if r['hub_pk']=='pk1')
                    self.assertFalse(row['unique_pk'])
                    self.assertFalse(row['single_parcel_feature'])
                    self.assertIn('reason',agent.lookup(live_map.reconcile(row,[R])['attrs'],'prop'))

        # Keep raw management-key evidence distinct, even when both rows
        # normalize to an empty join identifier. Equivalent valid aliases work.
        for keypairs,want in [((('pk1','pk2'),('pk3','pk4')),['','',0]),((('pk1','pk2'),('','')),['','',0]),((('pk1','pk2'),('pk3','pk3')),['','',0]),((('pk1','pk1'),('pk3','pk3')),['','',0]),((('pk1',''),('','pk1')),A),((('pk1','pk1'),('pk1','')),A),((('',''),('','')),A)]:
            items=[]
            for x,y in keypairs:
                f=geom(pk=x);f['properties']['mgm_bldrgst_pk']=y;items.append(f)
            for order in itertools.permutations(items):
                with self.subTest(keys=keypairs),patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value=vw_payload(list(order))):
                    rows=live_map.layer(127,36.6)
                    self.assertEqual(len(rows),1);self.assertEqual(rows[0]['attrs'],want)
        # An internally inconsistent management ID is already ambiguous in a
        # single row. Repeating the exact row must not change the score or ID.
        f=geom();f['properties']['mgm_bldrgst_pk']='pk2'
        for count in (1,2,3):
            with self.subTest(count=count),patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value=vw_payload([f]*count)):
                rows=live_map.layer(127,36.6);self.assertEqual(len(rows),1)
                self.assertEqual(rows[0]['attrs'],['','',0])
                self.assertFalse(rows[0]['unique_pk']);self.assertIsNone(rows[0]['interior_point'])
                self.assertFalse(rows[0]['pnu']);self.assertEqual(rows[0]['hub_pk'],'')
                self.assertIn('reason',agent.lookup(rows[0]['attrs'],'prop'))
        normal=geom();normal['properties']['mgm_bldrgst_pk']='pk1'
        for count in (1,2,3):
            with patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value=vw_payload([normal]*count)):
                rows=live_map.layer(127,36.6);self.assertEqual(len(rows),1);self.assertEqual(rows[0]['attrs'],A)
                self.assertTrue(rows[0]['unique_pk'])
        # A malformed geometry row cannot prove uniqueness for another row.
        for bad_geometry in (None,42,[],False,{}, {'type':'Polygon','coordinates':[]}, {'type':'MultiPolygon','coordinates':[]}, {'type':'Polygon','coordinates':None}):
            bad=dict(geom(127.00012,attrs=False),geometry=bad_geometry)
            with patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value=vw_payload([geom(attrs=False),bad])):
                self.assertEqual(request('/live/map',{'lon':127,'lat':36.6})[0],502)

        base={'attrs':['공동주택','철골조',2],'pnu':PNU,'gis_attrs':['공동주택','철골조',2],'hub_pk':'pk1','unique_pk':True}
        first=live_map.reconcile(base,[R]);self.assertEqual(first['attrs'],['','철골조',2]);self.assertEqual(live_map.reconcile(dict(base,attrs=first['attrs']),[R])['attrs'],first['attrs'])
        # The HTTP cache must remember a conflict across inconclusive retries.
        f=geom();f['properties']['grnd_flr']=3
        with patch.dict(os.environ,{'VWORLD_API_KEY':'dummy','DATA_GO_KR_API_KEY':'dummy'},clear=True),patch('web.live_map.fetch_json',return_value=vw_payload([f])):
            code,body=request('/live/map',{'lon':127,'lat':36.6})
            self.assertEqual(code,200);token=json.loads(body)['token']
            for records in ([R],[],[dict(R,grndFlrCnt=None)],[dict(R,grndFlrCnt=3)],[R,R]):
                with patch('web.live_map.hub_records',return_value=records):
                    code,body=request('/live/hub',{'token':token,'id':0})
                    self.assertEqual(code,200);row=json.loads(body)
                    self.assertEqual(row['attrs'],['공장시설','철골조',0])
                    self.assertIn('reason',row['values']['prop'])
                    self.assertIn('충돌',row['data_note'])
            current=server.live_row(token,0)
            self.assertEqual(current['hub_conflicts'],[2])
            # Simulate a stale, non-conflicting response arriving after conflict.
            stale={'attrs':A,'note':'old response'}
            self.assertEqual(live_map.preserve_hub_conflicts(current,stale)['attrs'],['공장시설','철골조',0])
        # Unknown categories with an explicit invalid value are not missing.
        for invalid in ([],{},False):
            f=geom();f['properties']['strct_cd']=invalid
            with patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value=vw_payload([f])):
                row=live_map.layer(127,36.6)[0]
                self.assertIn(1,row['gis_unsupported'])
                self.assertIsNone(agent.profile(live_map.reconcile(row,[R])['attrs']))
            f=geom()
            with patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value=vw_payload([f])):
                row=live_map.layer(127,36.6)[0]
                self.assertIsNone(agent.profile(live_map.reconcile(row,[dict(R,strctCdNm='',strctCd=invalid)])['attrs']))
        # Supported -> unsupported -> supported and the inverse must hold,
        # while a genuine missing value is not a new conflict.
        for middle in (dict(R,strctCdNm='',strctCd='32'),dict(R,strctCdNm='경량철골구조'),dict(R,strctCdNm='',strctCd=[])):
            for sequence in ([R,middle,R],[middle,R,R]):
                with patch.dict(os.environ,{'VWORLD_API_KEY':'dummy','DATA_GO_KR_API_KEY':'dummy'},clear=True),patch('web.live_map.fetch_json',return_value=vw_payload([geom(attrs=False)])):
                    code,body=request('/live/map',{'lon':127,'lat':36.6});self.assertEqual(code,200);token=json.loads(body)['token']
                    for step,record in enumerate(sequence):
                        with patch('web.live_map.hub_records',return_value=[record]):
                            code,body=request('/live/hub',{'token':token,'id':0});self.assertEqual(code,200)
                            if step or record is middle:self.assertIn('reason',json.loads(body)['values']['prop'])
                    self.assertIn(1,server.live_row(token,0)['hub_conflicts'])

        # Even without initial GIS attributes, a contradictory title record or
        # differing exact-ID results must remain on hold for this map.
        with patch.dict(os.environ,{'VWORLD_API_KEY':'dummy','DATA_GO_KR_API_KEY':'dummy'},clear=True):
            for sequence,index in [([[dict(R,strctCd='32')],[R]],1),([[R],[],[dict(R,grndFlrCnt=3)],[R]],2)]:
                with patch('web.live_map.fetch_json',return_value=vw_payload([geom(attrs=False)])):
                    code,body=request('/live/map',{'lon':127,'lat':36.6})
                    self.assertEqual(code,200);token=json.loads(body)['token']
                for step,records in enumerate(sequence):
                    with patch('web.live_map.hub_records',return_value=records):
                        code,body=request('/live/hub',{'token':token,'id':0})
                    self.assertEqual(code,200)
                    row=json.loads(body)
                    if index==2 and step in (0,1):
                        self.assertEqual(row['attrs'],A)
                        if step==1:self.assertIn('이전 1:1 확인값 유지(이번 조회 미확인)',row['data_note'])
                    else:self.assertIn('reason',row['values']['prop'])
                self.assertIn(index,server.live_row(token,0)['hub_conflicts'])
        # No prior exact match: empty replies cannot create evidence. A stale
        # empty reply finishing after an exact one must preserve confirmed data.
        base=dict(attrs=['','',0],gis_attrs=['','',0],pnu=PNU,hub_pk='pk1',unique_pk=True)
        empty=live_map.reconcile(base,[])
        self.assertEqual(empty['attrs'],['','',0])
        exact=live_map.reconcile(base,[R])
        current=dict(base,attrs=exact['attrs'],hub_seen=exact['hub_seen'])
        self.assertEqual(live_map.preserve_hub_conflicts(current,empty)['attrs'],A)
        for records in ([R,R],[dict(R,bun='0002')],[dict(R,mgmBldrgstPk='other')],[dict(R,bun='0002',mgmBldrgstPk='other')]):
            # Actual identity ambiguity or a different same-parcel record is
            # not an empty response and must not inherit HUB evidence.
            self.assertEqual(live_map.reconcile(current,records)['attrs'],base['attrs'])
        blocked=live_map.reconcile(current,[dict(R,grndFlrCnt=3)])
        self.assertEqual(blocked['attrs'],['공장시설','철골조',0])
        self.assertEqual(live_map.preserve_hub_conflicts(dict(current,attrs=blocked['attrs'],hub_conflicts=blocked['hub_conflicts']),empty)['attrs'],blocked['attrs'])
    def test_hub_api_parcel_filter(self):
        base={'attrs':['','',0],'pnu':PNU,'hub_pk':'pk1','unique_pk':True}
        for other,want in [(dict(R,bun='9999'),base['attrs']),(dict(R,ji=None),base['attrs']),(dict(R),base['attrs']),(dict(R,bun='9999',mgmBldrgstPk='other'),A)]:
            with self.subTest(other=other),patch.dict(os.environ,{'DATA_GO_KR_API_KEY':'dummy%2Bkey'},clear=True),patch('web.live_map.fetch_json',return_value={'response':{'header':{'resultCode':'00'},'body':{'totalCount':2,'items':{'item':[R,other]}}}}) as mock:
                self.assertEqual(live_map.hub_records(PNU),[R,other]);self.assertEqual(mock.call_args.args[1]['serviceKey'],'dummy+key')
                result=live_map.hub_for_feature(base)
                self.assertEqual(result['attrs'],want);self.assertEqual(result.get('exact_id',False),want==A)
                self.assertEqual(result['record_count'],2 if other==R else 1)
                # A complete existing GIS-only score is not a successful HUB match.
                existing=dict(base,attrs=A)
                self.assertEqual(live_map.hub_for_feature(existing)['attrs'],A)
        # Exercise HTTP entry point, with actual hub_records rather than a
        # monkeypatched, prefiltered record list.
        with patch.dict(os.environ,{'VWORLD_API_KEY':'dummy','DATA_GO_KR_API_KEY':'dummy'},clear=True):
            with patch('web.live_map.fetch_json',return_value=vw_payload([geom(attrs=False)])):
                code,body=request('/live/map',{'lon':127,'lat':36.6});self.assertEqual(code,200);token=json.loads(body)['token']
            payload={'response':{'header':{'resultCode':'00'},'body':{'totalCount':2,'items':{'item':[R,dict(R,bun='9999')]}}}}
            with patch('web.live_map.fetch_json',return_value=payload):
                code,body=request('/live/hub',{'token':token,'id':0})
                self.assertEqual(code,200);self.assertIn('reason',json.loads(body)['values']['prop'])
    def test_hub_missing_and_wrong_parcel(self):
        row={'attrs':['','',0],'pnu':PNU,'hub_pk':'pk1','unique_pk':True}
        for bad in [dict(R,ji=None),dict(R,ji=''),dict(R,bun='9999')]:
            self.assertEqual(live_map.reconcile(row,[bad])['attrs'],row['attrs'])
            self.assertNotEqual(live_map.record_parcel(bad),PNU)
        self.assertEqual(live_map.record_parcel(dict(R,ji=0,platGbCd=0,bun=1)),PNU)
    def test_current_parcel_candidate_not_prefix_or_exact(self):
        row={'attrs':['','',2],'pnu':'','hub_pk':'pk1','unique_pk':True,'interior_point':(127.000015,36.600015)}
        feature={'geometry':shape(),'properties':{'pnu':PNU}}
        with patch.dict(os.environ,{'VWORLD_API_KEY':'dummy'},clear=True),patch('web.live_map.fetch_json',return_value=vw_payload([feature])) as mock,patch('web.live_map.hub_records',return_value=[R]):
            result=live_map.hub_for_feature(row)
        self.assertEqual(mock.call_args.args[1]['data'],'LP_PA_CBND_BUBUN')
        self.assertEqual(result['attrs'],row['attrs']);self.assertEqual(result['candidate_attrs'],A);self.assertFalse(result.get('exact_id'))
        with patch.dict(os.environ,{'VWORLD_API_KEY':'dummy'},clear=True),patch('web.live_map.fetch_json',return_value=vw_payload([feature,feature])):
            self.assertEqual(live_map.candidate_parcel(row)[0],'')
        self.assertFalse(live_map.point_in_polygon(shape(),(127.0,36.6)))
        a,b,c,d,_=shape()['coordinates'][0]
        bow={'type':'Polygon','coordinates':[[a,c,b,d,a]]}
        # A point strictly in one lobe of this self-crossing polygon can
        # satisfy the ray-cast alone, even though the polygon is invalid.
        point=(127.000027,36.600015)
        self.assertTrue(live_map.point_in_polygon(bow,point))
        self.assertFalse(live_map.valid_geometry(bow))
        malformed={'geometry':bow,'properties':{'pnu':PNU}}
        with patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value=vw_payload([malformed])):
            self.assertEqual(live_map.candidate_parcel(dict(row,interior_point=point))[0],'')
    def test_interior_point_excludes_hole(self):
        g=shape()
        g['coordinates'].append([[127.00001,36.60001],[127.00002,36.60001],[127.00002,36.60002],[127.00001,36.60002],[127.00001,36.60001]])
        point=live_map.interior_point(g)
        self.assertTrue(live_map.point_in_polygon(g,point));self.assertFalse(live_map.point_in_polygon(g,(127.000015,36.600015)))
        self.assertTrue(live_map.valid_geometry(g))
        # Invalid source geometries must be excluded before any score or HUB join.
        import copy
        a,b,c,d,_=shape()['coordinates'][0]
        invalid=[
            [a,[127.00001,36.6],b,a], # zero area
            [a,b,c,d], # open
            [a,c,b,d,a], # bow tie
            [a,b,c,[127.000015,36.59999],d,a], # nonzero-area crossing
            [a,b,c,b,d,a], # nonconsecutive repeated point/backtrack
        ]
        for ring in invalid:
            malformed=geom();malformed['geometry']['coordinates']=[ring]
            with self.subTest(ring=ring),patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value=vw_payload([malformed])):
                self.assertFalse(live_map.valid_geometry(malformed['geometry']))
                self.assertEqual(live_map.layer(127,36.6),[])
        outside=shape();outside['coordinates'].append(shape(127.00012)['coordinates'][0])
        overlap={'type':'MultiPolygon','coordinates':[shape()['coordinates'],shape(127.000015)['coordinates']]}
        separated={'type':'MultiPolygon','coordinates':[shape()['coordinates'],shape(127.00012)['coordinates']]}
        self.assertFalse(live_map.valid_geometry(outside))
        self.assertFalse(live_map.valid_geometry(overlap))
        self.assertTrue(live_map.valid_geometry(separated))
        # An invalid footprint claiming another building's ID prevents HUB enrichment.
        bad=geom();bad['geometry']['coordinates']=[invalid[0]];good=geom(127.00012,attrs=False)
        with patch.object(live_map,'vw_params',return_value={}),patch.object(live_map,'fetch_json',return_value=vw_payload([bad,good])):
            row=live_map.layer(127,36.6)[0]
            self.assertFalse(row['unique_pk']);self.assertIn('reason',agent.lookup(live_map.reconcile(row,[R])['attrs'],'prop'))

    def test_weather_and_failure(self):
        with patch('web.live_map.fetch_json',return_value={'current':{'temperature_2m':-3.2,'relative_humidity_2m':25,'wind_speed_10m':10.4,'time':'2026-12-25T11:00'}}):
            w=live_map.weather(127,36.6);self.assertEqual(w['wind_ms'],10.4);self.assertEqual(w['temperature_c'],-3.2)
        with patch('web.live_map.fetch_json',return_value={'current':{'relative_humidity_2m':25}}):
            with self.assertRaises(live_map.UpstreamError):live_map.weather(127,36.6)
    def test_separate_road_address_layer(self):
        g={'geometry':shape(),'properties':{'bd_mgt_sn':PNU+'000001','gro_flo_co':2}}
        with patch.dict(os.environ,{'VWORLD_API_KEY':'dummy'},clear=True),patch('web.live_map.fetch_json',return_value=vw_payload([g])) as mock:
            rows=live_map.layer(127,36.6,'spbd')
        self.assertEqual(mock.call_args.args[1]['data'],'LT_C_SPBD');self.assertEqual(rows[0]['pnu'],'');self.assertEqual(rows[0]['attrs'],['','',2]);self.assertFalse(rows[0]['hub_pk'])
        result=live_map.reconcile(rows[0],[R],reference_parcel=PNU);self.assertEqual(result['attrs'],['','',2]);self.assertEqual(result['candidate_attrs'],A);self.assertIsNone(agent.profile(result['attrs']))
    def test_actual_routes_with_mock_upstream(self):
        with patch.dict(os.environ,{'VWORLD_API_KEY':'dummy','DATA_GO_KR_API_KEY':'dummy'},clear=True):
            with patch('web.live_map.fetch_json',return_value=vw_payload([geom(attrs=False)])):
                code,body=request('/live/map',{'lon':127,'lat':36.6});self.assertEqual(code,200);res=json.loads(body);self.assertIn('reason',res['rows'][0]['values']['prop']);token=res['token']
            with patch('web.live_map.hub_records',return_value=[R]):
                code,body=request('/live/hub',{'token':token,'id':0});self.assertEqual(code,200);self.assertEqual(json.loads(body)['values']['prop']['rank'],94)
            code,body=request('/ask',{'source':'live','token':token,'id':0,'target':'cas','question':'순위'});self.assertEqual(code,200);self.assertIn('51.8',json.loads(body)['lines'][0]);self.assertNotIn('94.0',json.loads(body)['lines'][0])
            self.assertEqual(request('/live/map',{'lon':127,'lat':36.6},'http://evil.invalid')[0],403)
            self.assertEqual(request('/live/map')[0],404)
    def test_search_near_duplicate_not_distant_or_different_place(self):
        def place(x,name='역'):
            return {'title':name,'address':{'parcel':'원리 141-1'},'point':{'x':x,'y':36.6}}
        data={'response':{'status':'OK','result':{'items':[
            place(127.3),place(127.3001,' 역 '),place(127.31),place(127.3001,'공원')]}}}
        with patch.dict(os.environ,{'VWORLD_API_KEY':'test'}),patch.object(live_map,'fetch_json',return_value=data):
            results=live_map.search('역')
        self.assertEqual([(r['title'],r['lon']) for r in results],[('역',127.3),('역',127.31),('공원',127.3001)])

    def test_hub_transient_retry(self):
        import io
        with patch('time.sleep'),patch('urllib.request.urlopen',side_effect=[TimeoutError(),io.BytesIO(b'{}')]) as call:
            self.assertEqual(live_map.fetch_json(live_map.HUB,{}),{})
            self.assertEqual(call.call_count,2)

    def test_no_retry_on_quota_or_auth_and_no_secrets(self):
        from urllib.error import HTTPError
        for code in (401,403,429):
            with patch('urllib.request.urlopen',side_effect=HTTPError('hidden',code,'hidden',{},None)) as call:
                with self.assertRaises(live_map.UpstreamError) as err:
                    live_map.fetch_json(live_map.HUB,{'serviceKey':'hidden'})
            self.assertIn('건축HUB',str(err.exception))
            self.assertIn(str(code),str(err.exception))
            self.assertNotIn('hidden',str(err.exception))
            self.assertEqual(call.call_count,1)

    def test_cadastral_failure_does_not_call_hub(self):
        row={'attrs':A,'interior_point':(127,36.6)}
        with patch.dict(os.environ,{'VWORLD_API_KEY':'test'}),patch('time.sleep'),patch('urllib.request.urlopen',side_effect=TimeoutError()) as call,patch.object(live_map,'hub_records') as hub:
            with self.assertRaisesRegex(live_map.UpstreamError,'연속지적도.*시간 초과'):
                live_map.hub_for_feature(row)
            self.assertEqual(call.call_count,2)
            hub.assert_not_called()
            self.assertEqual(row['attrs'],A)

    def test_coverage_groups_count_each_building_once(self):
        from verify_live import coverage_groups
        rows=[dict(attrs=a) for a in (A,['','',0],['','벽돌조',2],['창고시설','목조',8])]
        self.assertEqual(coverage_groups(rows),{'scored':1,'use+wall+floor':1,'use':1,'no_profile':1})

    def test_search_no_key(self):
        with patch.dict(os.environ,{},clear=True):self.assertEqual(request('/live/search',{'q':'조치원역'})[0],502)
    def test_search_records_and_bounds(self):
        result={'response':{'status':'OK','result':{'items':[{'title':'<b>조치원역</b>','point':{'x':127.3,'y':36.6},'address':{'road':'테스트'}},{'title':'bad','point':{'x':'NaN','y':36.6}}]}}}
        with patch.dict(os.environ,{'VWORLD_API_KEY':'dummy'},clear=True),patch('web.live_map.fetch_json',return_value=result):
            items=live_map.search('조치원역');self.assertEqual(len(items),1);self.assertEqual(items[0]['title'],'조치원역')
            self.assertEqual(request('/live/map',{'lon':'NaN','lat':36.6})[0],400)

if __name__=='__main__':unittest.main()
