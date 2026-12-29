"""Build the evidence dashboard from tracked aggregate results. No network."""
from html import escape
import json
from project_paths import ROOT, RESULTS

def read(name):
    return json.loads((RESULTS / name).read_text(encoding='utf8'))

def e(value):
    return escape(str(value), quote=True)

def pct(value, places=1):
    return f'{100*value:.{places}f}%'

def table(head, rows):
    return '<div class="table-wrap"><table><thead><tr>'+''.join('<th scope="col">'+e(h)+'</th>' for h in head)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+e(c)+'</td>' for c in r)+'</tr>' for r in rows)+'</tbody></table></div>'

def panel(key, number, name, status, cls, question, criteria, summary, details, source):
    return f'''<section id="{key}" class="panel"><header><span class="num">{number}</span><div><h2>{e(name)}</h2><p>{e(question)}</p></div><span class="pill {cls}">{e(status)}</span></header><div class="criteria"><b>판정 기준</b> {e(criteria)}</div><p class="result">{e(summary)}</p><div class="evidence">{details}</div><div class="source"><b>검증 근거</b> {e(source)}</div></section>'''

STYLE = '''
:root{color-scheme:light;--ink:#182f35;--muted:#576d73;--line:#d9e4df;--green:#086557;--amber:#91571a}
*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;background:#f0f5f2;color:var(--ink);font:16px/1.65 system-ui,-apple-system,"Malgun Gothic",sans-serif;word-break:keep-all;overflow-wrap:anywhere}main{max-width:1140px;padding:40px 24px 70px;margin:auto}
.top{display:flex;justify-content:space-between;align-items:center;font-size:13px;color:var(--muted);font-weight:650;letter-spacing:.03em}.brand{color:var(--green)}h1{font-size:clamp(28px,5vw,46px);line-height:1.15;letter-spacing:-.04em;margin:18px 0 10px}.intro{max-width:820px;color:var(--muted);margin:0 0 24px}
.scope{background:#e2eee9;border:1px solid #cbded4;border-radius:15px;padding:15px 18px;margin:22px 0}.scope strong{color:var(--green)}
.jump{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:20px 0 30px}.jump a{display:block;border:1px solid var(--line);background:white;color:var(--ink);text-decoration:none;border-radius:12px;padding:13px;font-weight:700;font-size:14px}.jump a:hover,.jump a:focus-visible{border-color:var(--green);outline:2px solid #a9cdc1}.jump a small{display:block;font-weight:500;font-size:12px;color:var(--muted)}
.panel{background:#fff;border:1px solid var(--line);border-radius:18px;padding:22px 24px;margin:16px 0;scroll-margin-top:16px;box-shadow:0 5px 20px #213d2b08}.panel header{display:flex;gap:13px;align-items:flex-start}.num{flex:none;padding:7px 10px;color:#fff;background:#245c50;border-radius:9px;font-size:12px;font-weight:750}.panel h2{margin:0;font-size:22px;line-height:1.25;letter-spacing:-.02em}.panel header p{color:var(--muted);margin:4px 0 0;font-size:14px}.pill{white-space:nowrap;border-radius:999px;padding:5px 10px;font-size:12px;font-weight:700;margin-left:auto}.ok{background:#e3f2e7;color:#195e41}.warn{background:#fff1de;color:var(--amber)}.pending{background:#edf0ee;color:#50655b}.criteria{border-left:3px solid #a6c5b8;margin:18px 0 12px;padding:7px 10px;color:var(--muted);font-size:14px}.criteria b{color:var(--ink);margin-right:5px}.result{font-size:19px;font-weight:750;line-height:1.45;margin:10px 0 15px}.evidence{font-size:14px}.evidence p{margin:10px 0}.source{margin-top:18px;padding-top:12px;border-top:1px solid var(--line);color:var(--muted);font-size:12px}.source b{color:var(--ink)}.table-wrap{overflow-x:auto;margin:12px 0}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;min-width:310px}th,td{padding:9px 10px;border-bottom:1px solid #e0e8e4;text-align:left}th{background:#eff5f1;color:#355c53;font-size:12px}td{font-size:13px}footer{margin-top:36px;color:var(--muted);font-size:13px}
@media(max-width:650px){main{padding:24px 12px 48px}.jump{grid-template-columns:repeat(2,minmax(0,1fr))}.panel{padding:15px}.panel header{flex-wrap:wrap;gap:8px}.panel header div{flex:1;min-width:180px}.pill{margin-left:0}.panel h2{font-size:19px}.result{font-size:17px}th,td{padding:7px}}
'''

def build():
    main=read('results.json')
    selection=read('selection-evaluation.json')
    benchmark=read('deployment-benchmark.json')
    agent=read('agent-results.json')
    parts=[]
    stable=[]
    for tag, label in [('prop','재산피해'),('cas','인명피해')]:
        rules=main['targets'][tag]
        stable.append([label,len(rules),sum(x['selected'] for x in rules),sum(x['replicated'] for x in rules),sum(x['stable'] for x in rules)])
    parts.append(panel('patterns','01','복합 조건의 재현성','부분 확인','warn','두 특성이 함께 있을 때 한 특성만 있을 때보다 피해 비율이 높은가?',
        '학습 지지도 0.5% 이상, 두 단측 Fisher의 큰 p값이 72쌍·2목표 Bonferroni 기준 미만이고 평가 기간도 통과.',
        f"재산피해 {stable[0][3]}쌍 재현 · 인명피해 {stable[1][3]}쌍 재현",
        table(['목표','후보','학습 통과','평가 재현','양 연도 방향 유지'],stable)+'<p>철골조×산업시설의 2024–2025년 대형 재산피해 비율은 27.19%, 철골조 단독 15.81%, 산업시설 단독 16.63%다. 관찰된 화재의 비율이며 인과가 아니다. 지역·연면적·연도 등을 층화한 비교에서 저층×공장시설의 공장시설 단독 대비 차이는 사라졌다.</p>',
        'results/results.json · docs/experiments.md · patterns.html'))
    # Use the fixed model-selection comparison on the same eligible sample.
    # Supplemental evaluation: restrict NFDS records to prospective numeric GIS code labels.
    gis=read('gis-scope-evaluation.json')
    gn=gis['counts']['numeric_code_proxy']
    gb=gis['counts']['broad']
    g_rows=[]
    for key,label in [('broad','기본 모형 입력 충족'),('numeric_code_proxy','숫자 GIS 코드 대응 범주')]:
        prop=gis['targets']['prop'][key]
        cas=gis['targets']['cas'][key]
        g_rows.append([label,f"{prop['n']:,}",f"{prop['single']['auc']:.4f} → {prop['pairs']['auc']:.4f}",
                       f"{cas['single']['auc']:.4f}",pct(prop['single']['precision_at_10pct'],2)+' → '+pct(prop['pairs']['precision_at_10pct'],2)])
    gis_html=('<h3>GIS 숫자 코드 대응 범위 제한 평가</h3>'
        + table(['평가 화재 범위','건수','재산피해 AUC (주효과→복합)','인명피해 AUC (주효과)','재산 상위 10%'],g_rows)
        +f'<p>기본 모형 입력 {gb:,}건 중 숫자 코드 대응 범주의 {gn:,}건을 재평가했습니다. 음식점·샌드위치패널조 {gb-gn:,}건은 이 제한 범위에서 제외했으나 직접 입력·명칭 매핑은 별개입니다. 실제 GIS 건물 ID에 연결된 표본이 아니며 기존 모형과 표시 점수는 바꾸지 않았습니다. 상위 10%의 뚜렷한 선별 개선은 확인되지 않았습니다.</p>')
    m=selection['retrospective_2024_2025']['overall']
    modelrows=[[name,f"{metric['auc']:.4f}",pct(metric['top10'],2)] for name,metric in m.items() if name in ('single','pairs','cart','profile30')]
    yearly=read('supplement.json')['years']
    def interval(metric):
        if metric['auc'] is None:return '표본 부족'
        lo,hi=metric['ci95']
        return f"{metric['auc']:.4f} ({lo:.4f}–{hi:.4f})"
    tests=[[year,f"{scores['prop']['n']:,}",interval(scores['prop']),interval(scores['cas'])]
           for year,scores in yearly.items()]
    supplement=('<h3>확장 모형의 연도별 검증</h3>'
        +table(['평가 연도','화재 건수','재산피해 AUC (95% 구간)','인명피해 AUC (95% 구간)'],tests)
        +'<p>확장 조건에 해당하는 전국 화재를 연도별로 평가했습니다. 피해 유무별로 2,000회 재표집한 구간입니다. 위 모형과 표본이 달라 AUC를 직접 비교할 수 없습니다.</p>')
    reference=read('rank-reference-sensitivity.json')['main']
    reference_rows=[]
    for target,label in [('prop','재산피해'),('cas','인명피해')]:
        for key,name in [('all_four_encoded','네 속성 분류 가능'),('four_encoded_supported_30','산정 가능한 30건 이상 조합')]:
            d=reference['target'][target]['differences'][key]
            reference_rows.append([label,name,f"{reference['reference_n'][key]:,}",f"{d['max_abs_unrounded_points']:.1f}",d['changed_color_bin_count']])
    reference_html=('<h3>백분위 비교 기준 민감도</h3>'
        +'<p>표시 백분위는 미분류 33,070건을 포함한 전체 학습 화재 99,473건의 모형 점수 분포 기준입니다. 기준을 바꾸면 백분위와 색상 구간도 달라집니다.</p>'
        +table(['목표','대체 기준','학습 화재 건수','최대 차이(백분위점, 반올림 전)','색상 구간 변경(57개 중)'],reference_rows)
        +'<p>모형 자체와 현재 점수 정의를 바꾸지 않은 민감도 확인입니다. 실제 건물 전체의 순위나 발생 확률이 아니며, 색상은 통계적 위험 등급이 아닙니다.</p>')
    parts.append(panel('ranking','02','실제 선별 지표','우위 미입증','warn','복합 조건을 쓰면 상위 점검 대상 선택이 더 나아지는가?',
        '기본 모형 입력을 충족하는 같은 평가 화재 집단에서 단일 조건 모형의 AUC와 Precision@10%를 비교.',
        f"복합 모형 AUC {m['pairs']['auc']:.4f} · 상위 10% {pct(m['pairs']['top10'],2)}",
        table(['모형','AUC','Precision@10%'],modelrows)+'<p>위 표의 범위는 기본 모형 입력을 충족한 과거 화재 32,372건이며 실제 GIS 건물과 연결된 표본이 아닙니다. 상위 10% 선별에서 더 좋은 방법이라는 확실한 근거는 없다. 순위 비교와 피해 사례 선별을 구분하며, 비화재 건물에 대한 성능은 알 수 없다.</p>'+gis_html+supplement+reference_html,
        'results/selection-evaluation.json · results/gis-scope-evaluation.json · results/supplement.json · results/rank-reference-sensitivity.json · docs/service.md'))
    mine=benchmark['mining_actual_2020_23']
    parts.append(panel('cost','03','알고리즘의 실제 비용','trade-off 확인','ok','PCY와 LSH가 동일한 결과를 유지하며 실제 계산량을 줄이는가?',
        '동일 입력·출력 기준으로 비교량, 실행시간, 자료구조 비용을 비교.',
        f"PCY 후보 {mine['apriori_candidate_pairs']} → {mine['pcy_candidate_pairs']} · 직접 집계가 더 빠름",
        table(['집계 방법','중앙값(ms)'],[[k, f"{v['median_ms']:.2f}"] for k,v in mine['methods'].items()])+
        '<p>발화 요인을 최고 유사도 층에서 빈도순 집계한다. 실제 배포 질의는 모두 정확 프로필이 있었고, 학습 기간 제한 색인에서는 후보만 112/114 일치, 전수 보완 후 114/114 일치했다. 최종 일치는 보완 설계의 결과이며 정확 프로필 조회가 더 빠르다.</p>',
        'results/deployment-benchmark.json · docs/deployment-benchmark.md'))
    parts.extend(extra_panels(agent))
    nav=[('patterns','복합 조건','재현성'),('ranking','모델','상위 선별'),('cost','알고리즘','속도와 정확성'),('null','무작위 대조','우연성'),('years','시간 안정성','연도 비교'),('solar','Solar Agent','실제 성능')]
    html='<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>화재 피해 분석 · 연구 검증</title><style>'+STYLE+'</style></head><body><main><div class="top"><span class="brand">FIRE LAB · 오석일조</span><span>연구 검증 / 오프라인</span></div><h1>무엇을 검증했을까?</h1><p class="intro">연구 질문과 기준, 실제 결과를 하나의 화면에서 비교합니다. 유리한 결과뿐 아니라 기준을 충족하지 못했거나 확인하지 못한 결과도 함께 남깁니다.</p><div class="scope"><strong>분석 범위</strong>　소방청 건축·구조물 화재 148,338건(2020–2025년). 이미 발생한 사건의 피해를 다룹니다. 화재 발생 확률, 인과관계, 예방 효과를 검증한 것이 아닙니다.</div><nav class="jump" aria-label="검증별 바로가기">'+''.join(f'<a href="#{key}">{e(title)}<small>{e(sub)}</small></a>' for key,title,sub in nav)+'</nav>'+''.join(parts)+'<footer>저장된 집계 결과를 바탕으로 생성한 검증 페이지입니다. 재현: python -m web.build_verification · 원천 자료와 시행 조건은 저장소의 docs/에서 확인하세요.</footer></main></body></html>'
    (ROOT/'verification.html').write_text(html,newline='\n',encoding='utf8')

def extra_panels(agent):
    null=read('permutation-evaluation.json')
    combined=null['combined']
    null_rows=[]
    for key,label in [('selected','학습 통과'),('replicated','평가 재현'),('stable','두 연도 방향 유지')]:
        v=combined[key]
        null_rows.append([label,v['observed'],f"{v['mean']:.3f}",v['maximum'],f"{v['monte_carlo_tail']:.4f}"])
    null_panel=panel('null','04','무작위 대조군','조건부 차이 관찰','ok','피해와 건물 특성 관계가 우연이라면 같은 규칙이 얼마나 남을까?',
        f"{null['repetitions']:,}회 연도×지역 안 피해 표지 섞기. 후보 쌍과 검정 기준 유지, 실제와 전체 통과 수 비교.",
        f"실제 재현 {combined['replicated']['observed']}쌍 · 같은 수 이상 무작위 {combined['replicated']['replicates_at_least_observed']}/{null['repetitions']:,}회",
        table(['단계','실제','대조군 평균','대조군 최대','MC 꼬리확률'],null_rows)+'<p>피해 라벨을 섞은 조건부 무관계 실험이다. 학습 단계에서는 무작위 실험 '+str(combined['selected']['replicates_any'])+'/'+f"{null['repetitions']:,}"+'회에 하나 이상 규칙이 나온 점도 함께 고려해야 한다. Monte Carlo 꼬리확률은 보정 추정치이며 0이 아니다. 단일 특성 효과까지 제거하므로 조합 고유 효과·상호작용의 검정이 아니다. 교란·원인·개별 건물 화재 확률을 검증한 것은 아니다. 사후 검증이며 새로운 외부 검증 자료가 아니다.</p>',
        'results/permutation-evaluation.json · docs/permutation.md')
    yrs=read('stability-evaluation.json')
    year_rows=[]
    for fold in yrs['folds']:
        p,c=fold['targets']['prop'],fold['targets']['cas']
        year_rows.append([f"{min(fold['train_years'])}–{max(fold['train_years'])}",fold['test_year'],f"{fold['candidate_count']}쌍",f"{p['replicated']} / {p['selected']}",f"{c['replicated']} / {c['selected']}"])
    histories=yrs['history']['prop']
    all_years=[r for r in histories if r['replicated_folds']==len(yrs['folds'])]
    names=[[r['a'].split(':',1)[-1]+' × '+r['b'].split(':',1)[-1],r['selected_folds'],r['replicated_folds']] for r in sorted(histories,key=lambda x:-x['replicated_folds'])]
    year_panel=panel('years','05','연도별 규칙 안정성','회고적 검증','warn','이전 연도로 탐색한 복합 조건이 다음 해에도 성립하는가?',
        '각 시점의 과거 자료로 기준·후보·피해 임계값을 산정하고 다음 연도에 같은 검정 기준을 적용.',
        f'네 차례의 다음 연도 검증 모두 통과한 재산피해 조합: {len(all_years)}개',
        table(['학습','평가','후보','재산피해 재현/선정','인명피해 재현/선정'],year_rows)+table(['재산피해 조합','선정된 연도 수','재현된 연도 수'],names)+'<p>연도별 표본과 학습 기준이 다르므로 통과 건수의 단순 증감이 성능의 개선을 뜻하지 않는다. 이미 관찰한 데이터에 대한 확장 실험이며 전향 검증은 아니다.</p>',
        'results/stability-evaluation.json · docs/temporal-stability.md')
    peer=read('solar-peer-benchmark.json')
    if not peer.get('dataset_match') or not peer.get('rule'):
        raise ValueError('Check the frozen dataset and rerun web.benchmark_solar_peer before building the dashboard.')
    rule=peer['rule']['summary']
    current_peer=read('solar-peer-cause-v2-current.json')
    if not current_peer.get('dataset_match') or not current_peer.get('rule'):raise ValueError('Current offline replay missing')
    current=current_peer['rule']['summary']
    solar=peer['solar']
    summary=solar.get('summary')
    live=summary if (solar['status']=='completed' and summary and summary.get('model_success_count') and not summary.get('fallback_count')) else None
    unavailable='이 파일은 실제 API 평가 미실행' if solar['status']=='not_run' else '실제 API 평가 미완료 · 성능 비교 보류'
    sol_rows=[['규칙 기반',f"{rule['passed']}/{rule['n']}",rule['scope_violations'],rule['unsupported_response'],rule['api_attempts']],['실제 Solar',f"{live['passed']}/{live['n']}" if live else unavailable,live['scope_violations'] if live else '—',live['unsupported_response'] if live else '—',summary['api_attempts'] if summary else '—']]
    sol_rows.append(['현재 v2 로컬 재실행',f"{current['passed']}/{current['n']}",current['scope_violations'],current['unsupported_response'],current['api_attempts']])
    status='이전 계약 실측 기록 · 현재 로컬 대조' if live else '이전 기록 · 현재 로컬 대조'
    statement=f"이전 계약 규칙 기반 {rule['passed']}/{rule['n']} · "+(f"Solar {live['passed']}/{live['n']}" if live else unavailable)
    solar_panel=panel('solar','06','Solar Agent',status,'pending' if not live else 'ok','규칙 기반보다 실제 Solar가 더 근거에 맞는 답변을 제공하는가?',
        '동일한 고정 질문과 정답표에서 근거 일치, 오류·보류, 응답시간·실제 사용량을 비교.',
        statement,
        table(['방식','정답표 통과','범위 오류','검토 필요','API 시도'],sol_rows)+f'<p>현재 고정 로컬·모의 회귀는 {agent["passed"]}/{agent["n"]}이며, 목표·안전 및 질문 의미·개별 이력·관측 비율 경계 181개와 12월 28일 추가 사망·부상 범위 14개를 별도 검사했다. 조건 누락 방지 31행과 12월 29일 지원 질문 전체 검사 46행과 도구 선택 회귀 47행과 일반/대형 재산피해 구분 16행 및 정상 표현·발화 분류 39행과 순위 전제·지하층 안내 49행을 더해 총 경계 테스트 423행이었으며 일반/대형 재산피해 및 층수 84행을 추가하여 당시 507행(고유 문장 397개, 문장·목표·속성 조합 499개)이었다. 명시적 피해 유형 점검 및 불리언 층수 회귀 20행을 추가해 당시 527행(고유 문장 407개, 문장·목표·속성 조합 513개)이었다. 명시적 피해 유형과 점검 문장·소수 층수·용도/구조 별칭 36행을 추가하고 기존 명시적 피해 유형 1행의 기대 결과를 보완하여 당시 563행(고유 문장 425개, 문장·목표·속성 조합 549개)이었다. 문장 마침표와 소수 층수 구분 및 공식 명칭 40행을 추가해 당시 603행(고유 문장 445개, 문장·목표·속성 조합 589개)이었다. 12월 30일 대형 인명피해 범위 및 정상 피해 목표 회귀 20행을 추가해 당시 623행(고유 문장 456개, 문장·목표·속성 조합 608개)을 검사했다. 대형 피해 표현과 정상 응답 회귀 11행을 추가해 현재 634행(고유 문장 463개, 문장·목표·속성 조합 619개)을 검사했다. 표의 이전 기록은 보존하고 현재 v2 정답표 20문항의 로컬 재실행 17/20을 별도 표시한다. P14·P15·P19는 도구·필수 문구·응답 종류는 일치했으나 이전 문장 해시와 달라 미통과로 기록했다. 범위 위반은 0건이며 최신 Solar 실제 호출은 수행하지 않았다. 2026-12-25 별도 실측에서는 호출 대상 11건 중 8건에서 Solar 응답을 채택하고 3건은 로컬 규칙으로 대체했다. 전체 서비스는 19/20으로 로컬과 같았다.</p>',
        'results/solar-peer-benchmark.json · results/solar-peer-cause-v2-current.json · docs/solar-peer-benchmark.md')
    return [null_panel,year_panel,solar_panel]

if __name__=='__main__':
    build()
