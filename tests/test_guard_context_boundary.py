"""Contrastive regression oracle for inspection context, safety judgments, and target mismatch.
Expected answers are specified independently of the route implementation.
"""
import json
import unittest
from unittest.mock import Mock
from pathlib import Path
from web.agent import answer, ROUTING
from web.evaluate_agent import A
from tests.test_service import request

ROWS=json.loads((Path(__file__).resolve().parents[1]/'benchmarks/guard_context_boundary.json').read_text(encoding='utf8'))

class GuardContextBoundary(unittest.TestCase):
    def check_answer(self,row,actual):
        expect=row['expected']
        if expect in ROUTING['messages']:
            self.assertEqual(actual['mode'],'범위 안내')
            self.assertEqual(actual['tools'],[])
            self.assertEqual(actual['lines'],[ROUTING['messages'][expect]])
            self.assertNotIn('94.0백분위',str(actual))
            self.assertNotIn('51.8백분위',str(actual))
        else:
            self.assertEqual(actual['tools'],expect.split('+'))
            if expect=='check':
                self.assertNotIn('백분위',str(actual))
                self.assertIn('안전 판정이나 법정 점검을 대신하지 않습니다',str(actual))
            if 'profile' in expect:
                rank='94.0백분위' if row['target']=='prop' else '51.8백분위'
                self.assertIn(rank,str(actual))

    def test_target_and_safety_local(self):
        for row in ROWS:
            with self.subTest(**row):
                self.check_answer(row,answer(A,row['target'],row['question']))

    def test_guard_precedes_solar_and_check_plan_cannot_add_profile(self):
        for row in ROWS:
            if row['expected']=='check':
                with self.subTest(**row):
                    model=Mock(return_value={'tools':['profile']})
                    actual=answer(A,row['target'],row['question'],model)
                    self.assertEqual(actual['mode'],'Solar 응답 확인 실패 · 로컬 규칙')
                    self.check_answer(row,actual)
                    model.assert_called_once()
                continue
            if row['expected'] not in ROUTING['messages']:continue
            with self.subTest(**row):
                model=Mock()
                self.check_answer(row,answer(A,row['target'],row['question'],model))
                model.assert_not_called()

    def test_http_service(self):
        for row in ROWS:
            with self.subTest(**row):
                code,body=request('/ask',dict(source='demo',id=0,target=row['target'],question=row['question']))
                self.assertEqual(code,200)
                self.check_answer(row,json.loads(body))
