"""Live smoke CLI contract through realistic, synthetic upstream payloads.

VWorld previously returned footprints without PNU/management PK. BuildingHUB
returned 6 or 1 exact-parcel records, not a proven 1:1 building join. No actual
connection or credential is used in this regression.
"""
import io
import json
import os
import runpy
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from web import live_map

LON,LAT=127.295,36.601
PNU='3611010100100010000'
PK='SYNTHETIC-PK'
GEO={'type':'Polygon','coordinates':[[[LON-.00001,LAT-.00001],[LON+.00001,LAT-.00001],[LON+.00001,LAT+.00001],[LON-.00001,LAT+.00001],[LON-.00001,LAT-.00001]]]}
DUMMY_KEYS={'VWORLD_API_KEY':'fixture-vworld','DATA_GO_KR_API_KEY':'fixture-hub','VWORLD_DOMAIN':'http://localhost:8765'}

def feature_response(features):
    return {'response':{'status':'OK','page':{'total':'1'},'result':{'featureCollection':{'features':features}}}}

def record(pk=PK):
    return {'sigunguCd':PNU[:5],'bjdongCd':PNU[5:10],'platGbCd':'0','bun':PNU[11:15],'ji':PNU[15:19],
            'mgmBldrgstPk':pk,'mainPurpsCdNm':'공동주택','strctCdNm':'철근콘크리트구조','grndFlrCnt':25}

def cli_fixture(count=6,exact=False,error=False):
    calls=[]
    def fetch(url,params):
        calls.append((url,params.get('data')))
        if url==live_map.VW+'search':
            return {'response':{'status':'OK','result':{'items':[{'title':'공공 장소','address':{'road':'가상 도로'},'point':{'x':LON,'y':LAT}}]}}}
        if url==live_map.VW+'data':
            if params.get('data')=='LT_C_BLDGINFO':
                p={'usability':'02000','strct_cd':'21','grnd_flr':'25'}
                if exact:p.update(pnu=PNU,mgmBldrgstPk=PK)
                return feature_response([{'geometry':GEO,'properties':p}])
            if params.get('data')=='LP_PA_CBND_BUBUN':
                return feature_response([{'geometry':GEO,'properties':{'pnu':PNU}}])
        if url==live_map.WEATHER:
            return {'current':{'temperature_2m':4,'relative_humidity_2m':60,'wind_speed_10m':7.01,'time':'2026-12-25T12:00'}}
        if url==live_map.HUB:
            if error:raise live_map.UpstreamError('건축HUB 표제부 조회 실패 · HTTP 403')
            self_records=[record(PK if i==0 else 'SYNTHETIC-'+str(i)) for i in range(count)]
            return {'response':{'header':{'resultCode':'00'},'body':{'totalCount':count,'items':{'item':self_records} if count else ''}}}
        raise AssertionError('Unexpected fixture endpoint')
    return fetch,calls

def run_cli(count=6,exact=False,strict=False,error=False):
    fetch,calls=cli_fixture(count,exact,error)
    output=io.StringIO()
    args=['verify_live.py','--query','공공 장소']+(['--require-exact-hub'] if strict else [])
    with patch.dict(os.environ,DUMMY_KEYS,clear=True),patch('sys.argv',args),patch.object(live_map,'fetch_json',side_effect=fetch),redirect_stdout(output):
        try:runpy.run_module('verify_live',run_name='__main__')
        except SystemExit as exc:code=exc.code
    raw=output.getvalue()
    for sentinel in [*DUMMY_KEYS.values(),PNU,PK,'가상 도로','mgmBldrgstPk']:
        assert sentinel not in raw,sentinel
    return code,json.loads(raw),calls

class LiveVerificationSmoke(unittest.TestCase):
    def test_realistic_missing_pk_positive_parcel_reference(self):
        for n in (1,6):
            code,out,calls=run_cli(n)
            self.assertEqual(code,0)
            self.assertEqual(out['vworld_map']['with_exact_id_candidate'],0)
            self.assertEqual(out['vworld_map']['score_breakdown'],{'base_scored':1,'expanded_scored':0,'withheld':0})
            hub=out['building_hub']
            self.assertTrue(hub['api_request_ok']);self.assertTrue(hub['ok']);self.assertFalse(hub['exact_id'])
            self.assertEqual(hub['record_count'],n);self.assertEqual(hub['status'],'parcel_reference')
            self.assertEqual(calls.count((live_map.HUB,None)),1)
            self.assertEqual(calls.count((live_map.VW+'data','LP_PA_CBND_BUBUN')),1)

    def test_strict_exact_requirement_opt_in(self):
        code,out,_=run_cli(1,strict=True)
        self.assertEqual(code,1)
        hub=out['building_hub'];self.assertFalse(hub['ok']);self.assertTrue(hub['api_request_ok'])
        self.assertFalse(hub['exact_id']);self.assertEqual(hub['status'],'parcel_reference')
        self.assertTrue(hub['require_exact_id'])

    def test_explicit_exact_identity_success(self):
        code,out,calls=run_cli(1,exact=True,strict=True)
        self.assertEqual(code,0)
        hub=out['building_hub'];self.assertTrue(hub['ok']);self.assertTrue(hub['exact_id'])
        self.assertEqual(hub['status'],'exact_building_match')
        self.assertEqual(calls.count((live_map.VW+'data','LP_PA_CBND_BUBUN')),0)

    def test_valid_api_no_records_is_not_retrieval_success(self):
        code,out,_=run_cli(0)
        self.assertEqual(code,1)
        hub=out['building_hub'];self.assertTrue(hub['api_request_ok'])
        self.assertFalse(hub['ok']);self.assertEqual(hub['status'],'no_matching_records');self.assertEqual(hub['record_count'],0)

    def test_upstream_failure_does_not_mask_other_successes(self):
        code,out,_=run_cli(error=True)
        self.assertEqual(code,1);self.assertTrue(out['vworld_map']['ok']);self.assertTrue(out['weather']['ok'])
        self.assertEqual(out['building_hub']['status'],'upstream_error')
        self.assertFalse(out['building_hub']['api_request_ok']);self.assertFalse(out['building_hub']['exact_id'])

    def test_no_candidate_and_bad_answer(self):
        from verify_live import hub_smoke
        self.assertEqual(hub_smoke([{'attrs':['','',0]}],LON,LAT)['status'],'parcel_unavailable')
        with patch.object(live_map,'hub_for_feature',return_value={'api_request_ok':True,'record_count':1,'exact_id':True,'note':'fixture'}):
            out=hub_smoke([{'interior_point':(LON,LAT)}],LON,LAT)
        self.assertEqual(out['status'],'invalid_response');self.assertFalse(out['ok']);self.assertFalse(out['exact_id'])

if __name__=='__main__':unittest.main()
