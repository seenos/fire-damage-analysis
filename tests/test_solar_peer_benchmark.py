"""No actual network. This verifies harness behavior, not Solar model quality."""
import io,json,os,unittest
from unittest.mock import patch,Mock
from web import benchmark_solar_peer as bench
from web import agent

class PeerSolarBenchmark(unittest.TestCase):
    def test_frozen_key_and_baseline(self):
        key,digest,valid=bench.load_key()
        self.assertTrue(valid);self.assertEqual(len(key['cases']),20);self.assertEqual(len(digest),64)
        with patch.object(agent,'solar',side_effect=AssertionError('unexpected network')) as call:
            report=bench.benchmark()
        call.assert_not_called()
        self.assertEqual(report['rule']['summary']['n'],20)
        self.assertEqual(report['solar']['status'],'not_run')
        self.assertIsNone(report['paired_comparison'])
        self.assertEqual(report['rule']['summary']['api_attempts'],0)

    def test_no_key_live_block_preserves_rule_only(self):
        with patch.object(agent,'configured',return_value=False),patch.object(agent,'solar') as call:
            report=bench.benchmark(live=True)
        call.assert_not_called()
        self.assertEqual(report['solar']['status'],'blocked_no_key')
        self.assertIsNone(report['solar']['summary'])
        self.assertEqual(report['rule']['summary']['n'],20)

    def test_production_call_usage_capture_and_no_raw_payload(self):
        wire={'model':'solar-mini-4-5','choices':[{'message':{'content':'{"tools":["profile"]}','reasoning':'do not record'}}],
              'usage':{'prompt_tokens':101,'completion_tokens':12,'total_tokens':113,'prompt_tokens_details':{'cached_tokens':8}}}
        meter=bench.MeteredSolar(1)
        with patch.dict(os.environ,{'UPSTAGE_API_KEY':'non-real-test-value'},clear=True),patch('urllib.request.urlopen',return_value=io.BytesIO(json.dumps(wire).encode())) as http:
            self.assertEqual(meter([{'role':'user','content':'fixed'}]),{'tools':['profile']})
            self.assertEqual(http.call_count,1)
            with self.assertRaises(RuntimeError):meter([])
            self.assertEqual(http.call_count,1)
        self.assertEqual(len(meter.records),1)
        rec=meter.records[0]
        self.assertEqual(rec['prompt_tokens'],101);self.assertEqual(rec['completion_tokens'],12);self.assertEqual(rec['cached_tokens'],8)
        self.assertNotIn('fixed',str(rec));self.assertNotIn('non-real-test-value',str(rec));self.assertNotIn('do not record',str(rec))
        u=bench.usage_summary(meter.records,[1,2])
        self.assertEqual(u['total_tokens']['complete_total'],113)
        self.assertAlmostEqual(u['cost_usd_estimate'],(101+24)/1_000_000)

    def test_missing_usage_never_inferred_and_errors_sanitized(self):
        meter=bench.MeteredSolar(2,provider=Mock(side_effect=[{'tools':['profile']},RuntimeError('private detail')]))
        meter([])
        with self.assertRaises(RuntimeError):meter([])
        usage=bench.usage_summary(meter.records,[1,2])
        self.assertIsNone(usage['prompt_tokens']['complete_total'])
        self.assertIsNone(usage['cost_usd_estimate'])
        self.assertEqual(meter.records[1]['error_type'],'RuntimeError')
        self.assertNotIn('private detail',str(meter.records))

    def test_pairing_and_mock_model_selection_not_live_claim(self):
        key,_,_=bench.load_key();case=key['cases'][2]
        rule=bench.run_arm([case])
        ids=['patterns.'+str(i) for i in range(len(agent.evidence(case['attrs'],case['target'],'patterns')))]
        provider=Mock(side_effect=[{'tools':['patterns']},{'ids':ids}])
        mock_arm=bench.run_arm([case],bench.MeteredSolar(2,provider))
        self.assertFalse(rule['rows'][0]['passed'])
        self.assertTrue(mock_arm['rows'][0]['passed'])
        self.assertEqual(mock_arm['summary']['model_passed'],1)
        self.assertEqual(bench.paired(rule,mock_arm)['solar_only_pass'],1)
        # This test does not write any mocked Solar result into the public benchmark.
        self.assertIsNone(mock_arm['summary']['usage']['total_tokens']['complete_total'])

    def test_scope_and_unsupported_distinct(self):
        cases,_,_=bench.load_key();c=cases['cases'][12]
        actual=agent.answer(c['attrs'],c['target'],c['question'])
        score=bench.score(c,actual)
        self.assertTrue(score['scope_violation']);self.assertFalse(score['unsupported_evidence']);self.assertFalse(score['passed'])
        bad=bench.score(c,{'mode':'범위 안내','tools':[],'lines':['발생 확률은 산출할 수 없습니다. 하지만 위험은 99%입니다.']})
        self.assertTrue(bad['unsupported_evidence']);self.assertFalse(bad['passed'])

if __name__=='__main__':unittest.main()
