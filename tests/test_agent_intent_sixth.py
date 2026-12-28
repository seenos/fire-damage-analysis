"""Independent route, evidence and actual offline dispatcher parity regressions."""
import json, shutil, subprocess, unittest
from unittest.mock import Mock
from project_paths import ROOT
from web.agent import answer,ROUTING
from tests.test_service import request

CASES=json.loads((ROOT/'benchmarks/intent_sixth.json').read_text(encoding='utf8'))
A=['공장시설','철골조',2]

class IntentSixth(unittest.TestCase):
    def test_expected_evidence_and_http_parity(self):
        for c in CASES:
            with self.subTest(q=c['q'],target=c['t']):
                result=answer(A,c['t'],c['q'])
                self.assertEqual(result['tools'],c['tools'])
                if 'guard' in c:
                    self.assertEqual(result['lines'],[ROUTING['messages'][c['guard']]])
                    self.assertEqual(result['mode'],'범위 안내')
                    call=Mock()
                    self.assertEqual(answer(A,c['t'],c['q'],call),result)
                    call.assert_not_called()
                else:
                    self.assertEqual(result['mode'],'로컬 규칙')
                    for phrase in c['need']:self.assertIn(phrase,'\n'.join(result['lines']))
                    for phrase in c.get('absent',[]):self.assertNotIn(phrase,'\n'.join(result['lines']))
                code,body=request('/ask',dict(source='custom',attrs=A,target=c['t'],question=c['q']))
                self.assertEqual(code,200)
                self.assertEqual(json.loads(body),result)

    def test_named_cause_mock_solar_keeps_scoped_evidence(self):
        call=Mock(side_effect=[{'tools':['similar']},{'ids':['similar.0']}])
        result=answer(A,'prop','부주의 비율이 얼마나 돼?',call)
        self.assertTrue(result['mode'].startswith('Solar ·'))
        self.assertEqual(result['lines'],answer(A,'prop','부주의 비율이 얼마나 돼?')['lines'])

    @unittest.skipUnless(shutil.which('node'),'Node.js optional')
    def test_actual_offline_dispatcher(self):
        rows=[answer(A,c['t'],c['q']) for c in CASES]
        out=subprocess.check_output(['node',str(ROOT/'tests/test_agent_intent_sixth.js')],cwd=ROOT,text=True,encoding="utf-8")
        actual=json.loads(out)
        for expected,got in zip(rows,actual):
            if expected['mode']=='로컬 규칙':expected['mode']='오프라인 규칙'
            self.assertEqual(expected,got)
        self.assertEqual(len(rows),len(actual))
