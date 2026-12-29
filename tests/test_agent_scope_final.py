"""Latest selected-building scope regression: exact evidence and HTTP/offline parity."""
import json, shutil, subprocess, unittest
from unittest.mock import Mock, patch
from project_paths import ROOT
from web.agent import answer, ROUTING
from server import live_put
from tests.test_service import request

CASES=[c for name in ('agent_scope_final.json','agent_subtype_review28.json','agent_filter_review28.json','agent_contract_review29.json','agent_routing_review29b.json','agent_property_scope_review29.json','agent_phrasing_review29.json','agent_premise_review29.json') for c in json.loads((ROOT/'benchmarks'/name).read_text(encoding='utf8'))]
A=['공동주택','철근콘크리트조',25]

class FinalAgentScope(unittest.TestCase):
    def test_independent_oracle_and_live_selection_http(self):
        # The damage qualifier may precede or follow the similarity cue.
        for target,damage,count in [('cas','인명피해','337건'),('prop','대형 재산피해','1,487건')]:
            for cue in ('비슷한','유사한','닮은','같은 조건의','같은 특성의','동일한 조건의','동일한 특성의'):
                for subject in ('이 건물과','해당 건물과','선택한 건물과'):
                    for phrase in (f'{damage}가 있는 {cue}',f'{cue} {damage}가 있는'):
                        for ending in ('는 몇 건인가요?', '의 건수를 알려줘'):
                            q=f'{subject} {phrase} 화재{ending}'
                            with self.subTest(q=q,target=target):
                                code,body=request('/ask',dict(source='demo',id=0,target=target,question=q))
                                self.assertEqual(code,200)
                                result=json.loads(body)
                                self.assertEqual(result['tools'],['similar'])
                                self.assertIn('전체 '+count,result['lines'][0])
        for c in CASES:
            with self.subTest(q=c['q'],target=c['t']):
                attrs=c.get('attrs',A)
                result=answer(attrs,c['t'],c['q'])
                if 'guard' in c:
                    self.assertEqual(result,{'mode':'범위 안내','tools':[],'lines':[ROUTING['messages'][c['guard']]]})
                    call=Mock()
                    self.assertEqual(answer(attrs,c['t'],c['q'],call),result)
                    call.assert_not_called()
                else:
                    self.assertEqual(result['mode'],'로컬 규칙')
                    self.assertEqual(result['tools'],c['tools'])
                    text='\n'.join(result['lines'])
                    for phrase in c['need']:self.assertIn(phrase,text)
                    for phrase in c.get('absent',[]):self.assertNotIn(phrase,text)
                # Actual selected live building route, no upstream call.
                token=live_put([{'attrs':attrs}])
                code,body=request('/ask',dict(source='live',token=token,id=0,target=c['t'],question=c['q']))
                self.assertEqual(code,200)
                self.assertEqual(json.loads(body),result)

    def test_local_rate_remains_grounded_under_mock_solar(self):
        q='같은 조건에서 대형 재산피해 비율은?'
        call=Mock(side_effect=[{'tools':['profile']},{'ids':['profile.0']}])
        got=answer(A,'prop',q,call)
        self.assertEqual(got['mode'],'Solar · 근거 선택')
        self.assertEqual(got['lines'],answer(A,'prop',q)['lines'])
        invalid=answer(A,'prop',q,Mock(return_value={'tools':['patterns']}))
        self.assertEqual(invalid['fallback_reason'],'tool_mismatch')
        self.assertEqual(invalid['lines'],got['lines'])

        attrs=['공장시설','철골조',2]
        q='비슷한 사례 보여줄래?'
        expected=answer(attrs,'prop',q)
        reversed_order=Mock(side_effect=[{'tools':['similar']},{'ids':['similar.2','similar.0','similar.1']}])
        ranked=answer(attrs,'prop',q,reversed_order)
        self.assertEqual(ranked['mode'],'Solar · 근거 선택')
        self.assertEqual(ranked['lines'],expected['lines'])

        # A supported similarity overview may not be redirected to a different
        # analysis by Solar, regardless of synonymous wording.
        attrs=['공장시설','철골조',2]
        for term in ('비슷한','닮은','같은 조건의','같은 특성의','동일한 특성의'):
            q=f'이 건물과 {term} 화재를 보여줘'
            with self.subTest(q=q):
                expected=answer(attrs,'prop',q)
                self.assertEqual(expected['tools'],['similar'])
                self.assertEqual(len(expected['lines']),3)
                valid=Mock(side_effect=[{'tools':['similar']},{'ids':['similar.0','similar.1','similar.2']}])
                self.assertEqual(answer(attrs,'prop',q,valid)['lines'],expected['lines'])
                wrong=Mock(return_value={'tools':['profile','patterns']})
                fallback=answer(attrs,'prop',q,wrong)
                self.assertEqual(fallback['fallback_reason'],'tool_mismatch')
                self.assertEqual(fallback['lines'],expected['lines'])

    def test_rank_premise_and_basement_context_precede_solar_evidence(self):
        rows=json.loads((ROOT/'benchmarks/agent_premise_review29.json').read_text(encoding='utf8'))
        for row in rows:
            if 'guard' in row:continue
            with self.subTest(q=row['q'],t=row['t'],attrs=row['attrs']):
                q,t,attrs=row['q'],row['t'],row['attrs']
                expected=answer(attrs,t,q)
                if row['tools']==['check']:
                    if '지하' in q or 'B1' in q or 'b1' in q:self.assertEqual(expected['lines'][0],ROUTING['messages']['basement_check'])
                    else:self.assertNotIn(ROUTING['messages']['basement_check'],expected['lines'])
                else:
                    self.assertIn('현재 상대 순위는',expected['lines'][0])
                    self.assertIn(ROUTING['messages']['rank_why_note'],expected['lines'][0])
                    if any('전제와 다릅니다' in text for text in row['need']):
                        self.assertIn('전제와 다릅니다',expected['lines'][0])
                def reversed_order(messages):
                    payload=json.loads(messages[-1]['content'])
                    if 'evidence' in payload:return {'ids':list(reversed(payload['evidence']))}
                    return {'tools':list(reversed(row['tools']))}
                got=answer(attrs,t,q,reversed_order)
                self.assertEqual(got['mode'],'Solar · 근거 선택')
                if row['tools']!=['check'] or expected['lines'][0]==ROUTING['messages']['basement_check']:
                    self.assertEqual(got['lines'][0],expected['lines'][0])
                self.assertCountEqual(got['lines'],expected['lines'])
                fallback=answer(attrs,t,q,Mock(side_effect=TimeoutError('mock')))
                self.assertEqual(fallback['lines'],expected['lines'])

    def test_rate_with_missing_profile_holds(self):
        result=answer(['공동주택','',25],'prop','같은 조건에서 대형 재산피해 비율은?')
        self.assertEqual(result['mode'],'보류')
        self.assertEqual(result['tools'],[])

    @unittest.skipUnless(shutil.which('node'),'Node.js optional')
    def test_actual_offline_dispatcher(self):
        rows=[answer(c.get('attrs',A),c['t'],c['q']) for c in CASES]
        actual=json.loads(subprocess.check_output(['node',str(ROOT/'tests/test_agent_scope_final.js')],cwd=ROOT,text=True,encoding="utf-8"))
        self.assertEqual(len(actual),len(rows))
        for c,expected,got in zip(CASES,rows,actual):
            with self.subTest(q=c['q']):
                if expected['mode']=='로컬 규칙':expected['mode']='오프라인 규칙'
                self.assertEqual(expected,got)
