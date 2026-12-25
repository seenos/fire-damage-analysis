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
