import base64,json,re,unittest
from html.parser import HTMLParser
from project_paths import ROOT, RESULTS

class Page(HTMLParser):
    def __init__(self,html):
        super().__init__()
        self.ids=set();self.links=[];self.feed(html)
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if 'id' in a:self.ids.add(a['id'])
        if tag=='a' and 'href' in a:self.links.append(a['href'])

class EvidenceDashboard(unittest.TestCase):
    def test_links_and_sections(self):
        html=(ROOT/'verification.html').read_text(encoding='utf8')
        p=Page(html)
        self.assertEqual({'patterns','ranking','cost','null','years','solar'},p.ids)
        self.assertTrue(all(h[1:] in p.ids for h in p.links if h.startswith('#')))
        self.assertIn('화재 발생 확률',html)
        self.assertIn('우위 미입증',html)

    def test_new_results_not_invented(self):
        p=(ROOT/'verification.html').read_text(encoding='utf8')
        n=json.loads((RESULTS/'permutation-evaluation.json').read_text(encoding='utf8'))
        v=n['combined']['replicated']
        self.assertIn(f"실제 재현 {v['observed']}쌍 · 같은 수 이상 무작위 {v['replicates_at_least_observed']}/{n['repetitions']:,}회",p)
        y=json.loads((RESULTS/'stability-evaluation.json').read_text(encoding='utf8'))
        for f in y['folds']:
            self.assertIn(f"{f['targets']['prop']['replicated']} / {f['targets']['prop']['selected']}",p)
        a=json.loads((RESULTS/'solar-peer-benchmark.json').read_text(encoding='utf8'))
        self.assertIn(f"이전 계약 규칙 기반 {a['rule']['summary']['passed']}/{a['rule']['summary']['n']}",p)
        if not a['solar']['summary']:self.assertIn('실제 API 평가 미실행',p)

    def test_gis_code_scope_values(self):
        html=(ROOT/'verification.html').read_text(encoding='utf8')
        data=json.loads((RESULTS/'gis-scope-evaluation.json').read_text(encoding='utf8'))
        for key in ('broad','numeric_code_proxy'):
            prop=data['targets']['prop'][key]
            cas=data['targets']['cas'][key]
            self.assertIn(f"{prop['n']:,}",html)
            self.assertIn(f"{prop['single']['auc']:.4f} → {prop['pairs']['auc']:.4f}",html)
            self.assertIn(f"{cas['single']['auc']:.4f}",html)
            self.assertIn(f"{prop['single']['precision_at_10pct']:.2%} → {prop['pairs']['precision_at_10pct']:.2%}",html)
        self.assertIn('실제 GIS 건물 ID에 연결된 표본이 아니며',html)

    def test_offline_embed_is_exact(self):
        demo=(ROOT/'demo.html').read_text(encoding='utf8')
        m=re.search(r"\$\('verification-dialog'\)\.querySelector\('iframe'\)\.src='data:text/html;charset=utf-8;base64,([A-Za-z0-9+/=]+)'",demo)
        self.assertIsNotNone(m)
        self.assertEqual(base64.b64decode(m.group(1)),(ROOT/'verification.html').read_bytes())
        self.assertIn('href="/verification"',(ROOT/'web/index.html').read_text(encoding='utf8'))

if __name__=='__main__':unittest.main()
