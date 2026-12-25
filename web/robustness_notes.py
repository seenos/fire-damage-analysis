"""Read-only rule-level interpretation of the exploratory overlap analysis."""
import json
from pathlib import Path
from project_paths import RESULTS
DATA=json.loads((RESULTS/'robustness-evaluation.json').read_text(encoding='utf8'))
INDEX={(p['a'],p['b']):p['adjusted']['extended'] for p in DATA['pairs']}

def note_for(a,b):
    record=INDEX.get((a,b))
    if not record:return ''
    data=[record['ab_vs_a_only'],record['ab_vs_b_only']]
    if any(d['contrast'] is None or not d['cluster_ci'] for d in data):return '추가 층화 비교: 공통 표본 부족 · 관측 비율만 설명합니다.'
    delta=[100*d['contrast'] for d in data]
    status=('두 비교의 탐색 구간이 모두 양수' if all(d['cluster_ci'][0]>0 for d in data)
            else '다른 조건을 맞추면 한쪽 비교의 차이가 불확실하거나 사라짐')
    return f'추가 층화 비교: 첫째만 대비 {delta[0]:+.2f}%p, 둘째만 대비 {delta[1]:+.2f}%p · {status}. 인과관계나 상호작용의 증거가 아닙니다.'
