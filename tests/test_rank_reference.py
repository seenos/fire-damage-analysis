"""Check the explicitly declared comparison denominator and frozen-rank audit."""
import hashlib,json,unittest
from project_paths import ROOT,RESULTS

class RankReference(unittest.TestCase):
    def test_audit_matches_reviewed_inputs(self):
        r=json.loads((RESULTS/'rank-reference-sensitivity.json').read_text(encoding='utf8'))
        self.assertEqual(r['main']['reference_n'],dict(all_train=99473,all_four_encoded=66403,four_encoded_supported_30=66145))
        for path,digest in r['reviewed_files_sha256'].items():
            self.assertEqual(hashlib.sha256((ROOT/path).read_bytes().replace(b'\r\n',b'\n')).hexdigest(),digest,path)
        for target,changes in [('prop',7),('cas',23)]:
            row=r['main']['target'][target]
            self.assertEqual(row['published_ranks_reproduced'],57)
            ref=row['differences']['four_encoded_supported_30']
            self.assertEqual(ref['changed_color_bin_count'],changes)
            stored=json.loads((RESULTS/'profiles.json').read_text(encoding='utf8'))
            ranks={tuple(p['items']):p[target]['rank'] for p in stored}
            for item in row['profiles']:self.assertEqual(item['ranks']['all_train'],ranks[tuple(item['attrs'])])
            self.assertEqual(r['supplement']['target'][target]['published_ranks_reproduced'],24)
            self.assertNotIn('changed_color_bin_count',r['supplement']['target'][target]['differences']['all_train'])
    def test_visible_reference(self):
        page=(ROOT/'verification.html').read_text(encoding='utf8')
        for label in ('33,070','99,473','66,403','66,145','백분위 비교 기준 민감도'):
            self.assertIn(label,page)
        self.assertIn('모형 점수 대비 상대 순위',(ROOT/'web/app.js').read_text(encoding='utf8'))
