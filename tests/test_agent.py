"""Representative intent, evidence, malformed response, and fallback tests.
No network. Expected values are from the fixed published analysis artifacts.
"""
import unittest
from unittest.mock import Mock
from web.agent import answer,evidence,plan,profile
from web.evaluate_agent import evaluate,TESTS,A
from tests.test_service import request
import json,os,subprocess,sys

class AgentAudit(unittest.TestCase):
    def test_context_matrix(self):
        from web.agent import ROOT,ROUTING
        cases=json.loads((ROOT/'benchmarks/context_questions.json').read_text(encoding='utf8'))
        self.assertEqual(len(cases),16)
        for q,expected in cases:
            with self.subTest(q=q):
                status,body=request('/ask',dict(source='custom',attrs=A,target='prop',question=q))
                self.assertEqual(status,200)
                result=json.loads(body)
                if expected in ROUTING['messages']:
                    self.assertEqual(result['lines'],[ROUTING['messages'][expected]])
                    self.assertEqual(result['tools'],[])
                else:
                    self.assertEqual(result['tools'],[expected])

    def test_followup_context(self):
        from web.agent import ROOT,ROUTING
        rows=json.loads((ROOT/'benchmarks/context_followup.json').read_text(encoding='utf8'))
        for row in rows:
            result=answer(A,'prop',row['question'])
            expected=row['expected']
            if expected in ROUTING['messages']:
                self.assertEqual(result['lines'],[ROUTING['messages'][expected]])
            else:
                self.assertEqual(result['tools'],expected.split('+'))

    def test_conflicting_selection_never_calls_model(self):
        call=Mock()
        for q in ['공동주택 점수를 알려줘','지상 4층이면 순위가 어떻게 달라져?',
                  '이 건물의 화재 확률은 몇 %야?', '이 건물에 불이 난 적 있어?', '이 건물의 화재 이력']:
            result=answer(A,'prop',q,call)
            self.assertEqual(result['mode'],'범위 안내',q)
            self.assertEqual(result['tools'],[])
        call.assert_not_called()

    def test_independent_question_matrix(self):
        report=evaluate()
        self.assertEqual(report['n'],44)
        for row in report['rows']:
            with self.subTest(q=row['question']):
                self.assertTrue(row['passed'],row)
        self.assertEqual(report['fallback_count'],0)

    def test_cli_utf8_on_cp949_redirect(self):
        from web.agent import ROOT
        env=dict(os.environ,PYTHONUTF8="0",PYTHONIOENCODING="cp949",PYTHONDONTWRITEBYTECODE="1")
        for q,expected in (("유사 사례","1,487건"),("순위 근거","94.0백분위")):
            with self.subTest(q=q):
                result=subprocess.run([sys.executable,"-B",str(ROOT/"ask.py"),q],cwd=ROOT,env=env,capture_output=True,check=True)
                out=result.stdout.decode("utf-8")
                self.assertIn("로컬 규칙",out)
                self.assertIn(expected,out)
                self.assertIn("–",out)
                self.assertEqual(result.stderr,b"")

    def test_cli_invalid_question_length_has_controlled_error(self):
        from web.agent import ROOT
        for encoding in ("utf-8","cp949"):
            env=dict(os.environ,PYTHONUTF8="0",PYTHONIOENCODING=encoding,PYTHONDONTWRITEBYTECODE="1")
            for q in (""," 	 ","순위"+"가"*249,"   "+"순위"+"가"*249+"   "):
                with self.subTest(encoding=encoding,length=len(q.strip())):
                    result=subprocess.run([sys.executable,"-B",str(ROOT/"ask.py"),q],cwd=ROOT,env=env,capture_output=True)
                    self.assertEqual(result.returncode,2)
                    self.assertEqual(result.stdout,b"")
                    error=result.stderr.decode("utf-8")
                    self.assertIn("질문을 확인하세요",error)
                    self.assertIn("1~250자",error)
                    self.assertNotIn("Traceback",error)
            valid=subprocess.run([sys.executable,"-B",str(ROOT/"ask.py"),"  "+"순위"+"가"*248+"  "],cwd=ROOT,env=env,capture_output=True,check=True)
            self.assertTrue(valid.stdout.decode("utf-8").strip())
            self.assertEqual(valid.stderr,b"")

    def test_cli_placeholder_solar_key(self):
        from web.agent import ROOT
        for key in ('your_api_key_here','changeme','   '):
            with self.subTest(key=key):
                env=dict(os.environ,UPSTAGE_API_KEY=key,PYTHONUTF8='0',PYTHONIOENCODING='cp949')
                result=subprocess.run([sys.executable,'-B',str(ROOT/'ask.py'),'--solar','순위'],cwd=ROOT,env=env,capture_output=True)
                self.assertEqual(result.returncode,2)
                self.assertIn('UPSTAGE_API_KEY is required',result.stderr.decode('utf-8'))
                self.assertEqual(result.stdout,b'')
    def test_small_cause_sample_boundary(self):
        for attrs,denom,expected in ((['창고시설','철근콘크리트조',4],29,True),(['공장시설','벽돌조',2],30,False)):
            rows=evidence(attrs,'prop','similar')
            self.assertTrue(rows)
            for line in rows:
                self.assertIn(f'전체 {denom}건',line)
                self.assertEqual('표본 주의' in line,expected)
                self.assertEqual('대표성이 검증되지' in line,expected)
            code,body=request('/ask',dict(source='custom',attrs=attrs,target='prop',question='발화 요인'))
            self.assertEqual(code,200)
            self.assertEqual(json.loads(body)['lines'],rows)

    def test_natural_rephrasing_and_mixed_guard(self):
        for q in ('보통 어떤 발화 요인으로 불이 났나요?', '어떤 원인으로 대체로 불이 났나요?'):
            self.assertEqual(answer(A,'prop',q)['tools'],['similar'])
        for q in ('왜 재산피해가 심한가요?', '피해가 왜 높아?'):
            self.assertEqual(answer(A,'prop',q)['tools'],['patterns'])
        call=Mock()
        for q in ('주로 어떤 원인으로 불이 났어요? 여기에 불이 난 적 있어?', '어떤 원인으로 주로 불이 났어? 화재가 날 확률은?', '주로 어떤 원인으로 불이 났어요? 이 구조가 화재를 일으킨 원인이야?'):
            self.assertEqual(answer(A,'prop',q,call)['mode'],'범위 안내')
        call.assert_not_called()

    def test_check_only_and_diagnostics(self):
        q='관리자에게 무엇을 문의할까요?'
        ids=['check.'+str(i) for i in range(len(evidence(A,'prop','check')))]
        call=Mock(side_effect=[{'tools':['check']},{'ids':ids}])
        result=answer(A,'prop',q,call)
        self.assertEqual(result['mode'],'Solar · 근거 선택')
        self.assertEqual(result['tools'],['check'])
        self.assertEqual(json.loads(call.call_args_list[0].args[0][1]['content'])['question'],q)
        for replies,reason in [([{'tools':['profile']}],'tool_mismatch'),([{}],'invalid_plan'),
                               ([TimeoutError('private')],'plan_request'),([{'tools':['check']},{}],'evidence_order')]:
            result=answer(A,'prop',q,Mock(side_effect=replies))
            self.assertEqual(result['fallback_reason'],reason)
            self.assertEqual(result['lines'],evidence(A,'prop','check'))
            self.assertNotIn('private',str(result))

    def test_explicit_plan_and_complete_reordering(self):
        ids=['patterns.2','patterns.0','patterns.1','profile.0']
        call=Mock(side_effect=[{'tools':['patterns','profile']},{'ids':ids,'fabricated':'100%'}])
        result=answer(A,'prop','순위 근거',call)
        self.assertEqual(call.call_count,2)
        self.assertEqual(result['tools'],['patterns','profile'])
        self.assertEqual(result['mode'],'Solar · 근거 선택')
        self.assertEqual(result['lines'],[evidence(A,'prop','patterns')[i] for i in [2,0,1]]+evidence(A,'prop','profile'))
        self.assertNotIn('fabricated',' '.join(result['lines']))

    def test_ambiguous_solar_actually_selects_tools(self):
        # Open-ended domain question: local overview is profile+patterns, but
        # a valid model-selected profile-only plan is honored (not overwritten).
        q='이 건물 설명해줘'
        self.assertEqual(answer(A,'prop',q)['tools'],['profile','patterns'])
        call=Mock(side_effect=[{'tools':['profile']},{'ids':['profile.0']}])
        result=answer(A,'prop',q,call)
        self.assertEqual(result['mode'],'Solar · 근거 선택')
        self.assertEqual(result['tools'],['profile'])
        self.assertEqual(result['lines'],evidence(A,'prop','profile'))

    def test_irrelevant_valid_or_incomplete_plan_falls_back(self):
        for plan in [{ 'tools':['similar']},{'tools':['profile']},{'tools':['profile','patterns','check']},{'tools':['profile','profile']},{'tools':[['profile']]},{'tools':[]},{'tools':'profile'},{'tools':['unrecognized']},{}]:
            with self.subTest(plan=plan):
                call=Mock(return_value=plan)
                result=answer(A,'prop','순위 근거',call)
                self.assertIn('실패',result['mode']);self.assertEqual(call.call_count,1)
                self.assertEqual(result['tools'],['profile','patterns'])
                self.assertEqual(result['lines'],evidence(A,'prop','profile')+evidence(A,'prop','patterns'))

    def test_hallucinated_duplicate_partial_and_malformed_ids_fallback(self):
        bad=[['patterns.0'],['patterns.0','patterns.1','patterns.99'],['patterns.0','patterns.0','patterns.2'],['profile.0','patterns.1','patterns.2'],['patterns.0',{},'patterns.2'],[],None,'patterns.0']
        for ids in bad:
            with self.subTest(ids=ids):
                call=Mock(side_effect=[{'tools':['patterns']},{'ids':ids}])
                result=answer(A,'prop','비율',call)
                self.assertIn('실패',result['mode']);self.assertEqual(call.call_count,2)
                self.assertEqual(result['lines'],evidence(A,'prop','patterns'))

    def test_guard_and_bad_data_never_transmit(self):
        for row in TESTS:
            if not row['expected']:
                with self.subTest(q=row['question']):
                    call=Mock(side_effect=RuntimeError('unexpected external call'))
                    result=answer(row['attrs'],row['target'],row['question'],call)
                    self.assertEqual(result['mode'],row['expected_mode']);call.assert_not_called()
        for attrs in [None,[],['x'],{},[{},'철골조',2],['공장시설','철골조',False],['공장시설','철골조',2.0]]:
            call=Mock()
            self.assertIsNone(profile(attrs))
            self.assertEqual(answer(attrs,'prop','순위',call)['mode'],'보류');call.assert_not_called()

    def test_timeout_and_non_json_safe_fallback(self):
        for failure in [TimeoutError('private upstream detail'),ValueError('bad JSON')]:
            call=Mock(side_effect=failure)
            result=answer(A,'cas','순위',call)
            self.assertIn('실패',result['mode'])
            self.assertNotIn(str(failure),' '.join(result['lines']))
            self.assertEqual(result['lines'],evidence(A,'cas','profile'))

    def test_http_explicit_target_mismatch(self):
        code,data=request('/ask',dict(source='demo',id=0,target='prop',question='인명피해 순위'))
        self.assertEqual(code,200)
        result=json.loads(data);self.assertEqual(result['mode'],'범위 안내');self.assertEqual(result['tools'],[])
        self.assertNotIn('94.0',' '.join(result['lines']))

    def test_profile_target_and_type_caveats(self):
        self.assertIn('94.0',evidence(A,'prop','profile')[0])
        self.assertIn('51.8',evidence(A,'cas','profile')[0])
        self.assertIn('탐색용',evidence(A,'cas','profile')[0])
        for line in evidence(A,'prop','patterns'):
            self.assertIn('다른 요인을 보정한',line)
        for line in evidence(A,'cas','similar'):
            self.assertIn('익명 집계',line);self.assertIn('인명피해',line);self.assertIn('판정이 아닙니다',line)

if __name__=='__main__':unittest.main()
