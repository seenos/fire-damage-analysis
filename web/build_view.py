from pathlib import Path
import json
from html import escape
from web.robustness_notes import note_for
from project_paths import ROOT, RESULTS
root=ROOT
d=json.loads((RESULTS/'results.json').read_text(encoding='utf8'))
html="""<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>오석일조 | 화재 피해 패턴</title>
<style>
body{max-width:950px;margin:auto;padding:5vw;background:#f5f6f3;color:#162f3d;font:16px/1.7 system-ui;word-break:keep-all}
h1{font-size:clamp(24px,4vw,42px);line-height:1.3}h2{margin-top:2.5em}small,footer{color:#455e6a}details{background:white;border:1px solid #d4dddd;border-radius:12px;padding:16px;margin:10px 0}
summary{cursor:pointer;font-weight:650}b{color:#006761}table{width:100%;font-size:14px;font-variant-numeric:tabular-nums;border-collapse:collapse;margin:12px 0}th,td{text-align:right;padding:8px 4px;border-bottom:1px solid #dde4e3}
th:first-child,td:first-child{text-align:left}td:nth-child(2){font-weight:bold;color:#006761}span{display:block;font-size:12px;color:#586c77;font-weight:400}footer{margin-top:50px;border-top:1px solid #abb;padding:16px 0}
</style><small>01팀 오석일조　/　소방청 화재 현황 2020–2025</small>
<h1>두 조건이 겹칠 때 피해가 더 컸을까?</h1>
<p>이미 발생한 건축·구조물 화재 148,338건을 분석했습니다. 아래 수치는 화재가 났을 때의 피해 비율입니다. 건물의 화재 발생 확률은 알 수 없습니다.</p>
<p>각 조합을 펼쳐 두 조건이 모두 있는 집단과 한 조건만 있는 두 집단을 비교해 보세요. 분모는 두 분류가 모두 지도 지원 범주에 속하는 과거 화재이며, 비율 아래는 피해 건수 / 화재 건수입니다. 산업시설은 공장·창고를 포함하므로 통과한 조합은 독립된 발견이 아닙니다.</p>"""
for t,title in [('prop','대형 재산피해 · 3,549만 2천 원 이상'),('cas','인명피해 · 사상자 1명 이상')]:
    rules=d['targets'][t]
    chosen=[r for r in rules if r['selected']]
    html+=f'<h2>{title}</h2><p>후보 {len(rules)}쌍 중 학습 기간에 {len(chosen)}쌍이 기준을 통과했습니다. 이 중 평가 기간에 <b>{sum(r["replicated"] for r in rules)}쌍</b>이 같은 기준을 다시 통과했습니다.</p>'
    for i,r in enumerate(chosen):
        status='양 연도 방향 유지' if r['stable'] else ('통합 기간 재현' if r['replicated'] else '평가 기준 미통과')
        html+='<details'+(' open' if i==0 else '')+'><summary>'+escape(r['a'])+' × '+escape(r['b'])+'　<b>'+status+'</b></summary>'
        html+='<table><tr><th>기간</th><th>두 조건</th><th>첫째만</th><th>둘째만</th></tr>'
        for k,label in [('train','2020–23'),('test','2024–25'),('2024','2024'),('2025','2025')]:
            html+='<tr><td>'+label+'</td>'+''.join(f'<td>{h/n:.2%}<span>{h:,} / {n:,}</span></td>' if n else '<td>—</td>' for n,h in r[k]['groups'])+'</tr>'
        html+=f'</table><small>두 비교 중 큰 p값　학습 {r["train"]["p"]:.3g} · 평가 {r["test"]["p"]:.3g}</small>'
        if t=='prop' and (note:=note_for(r['a'],r['b'])):html+='<p><small>'+escape(note)+'</small></p>'
        html+='</details>'
html+=f"""<footer>조건별 최소 지지도 0.5%를 조합에 적용했습니다. 각 기간에 두 단측 Fisher 검정 중 큰 p값이 {d['alpha']:.6g} 미만이어야 통과합니다. 양 연도 방향 유지는 통합 평가를 통과하고 두 해 각각에서 두 비교군보다 비율이 높았다는 뜻입니다. 각 연도별 유의성을 뜻하지 않습니다. 분류를 확인할 수 없거나 지도 지원 범주 밖인 사례는 해당 비교에서 제외했습니다. 이미 검토한 연도의 회고적 분석으로 인과관계나 상호작용을 입증하지 않습니다.</footer></html>"""
(root/'patterns.html').write_text(html,newline='\n',encoding='utf8')
