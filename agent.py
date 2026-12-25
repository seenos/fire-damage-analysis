"""Solar plans read-only queries; only verified, verbatim evidence is rendered."""
import os,json,urllib.request
from pathlib import Path
from config import load_env,configured
load_env()

ROOT=Path(__file__).resolve().parent
def read(file):return json.loads((ROOT/file).read_text(encoding='utf8'))
PROFILES=read('profiles.json')
RULES=read('results.json')['targets']
MATCHES=read('matches.json')
LABEL={'prop':'대형 재산피해','cas':'인명피해'}
TOOLS={'profile':'건물 속성과 피해 순위','patterns':'두 조건의 검증 통계와 비교군',
       'similar':'유사 화재 사례와 발화 요인','check':'현장 확인 질문'}
def profile(attrs):
    use,wall,h=attrs
    if not use or not wall or type(h)!=int or not 1<=h<200:return None
    band='저층(1~2)' if h<=2 else '중층(3~5)' if h<=5 else '고층(6+)'
    return next((p for p in PROFILES if {'건물규모:'+band,'장소중:'+use,'구조(기둥벽):'+wall}<=set(p['items'])),None)

def lookup(attrs,t):
    p=profile(attrs)
    if not p:return {'reason':'속성 미확인 또는 학습 화재 30건 미만 · 산정 보류'}
    rules=[dict(id=f'{t}-{i+1}',a=r['a'].split(':')[1],b=r['b'].split(':')[1],groups=r['test']['groups'])
           for i,r in enumerate(RULES[t]) if r['stable'] and {r['a'],r['b']}<=set(p['items'])]
    return dict(rank=p[t]['rank'],n=p['n'],hits=p[t]['hits'],rules=rules,
                similar=MATCHES['|'.join([t]+p['items'])]['cases'])

def evidence(attrs,t,tool):
    x=lookup(attrs,t)
    if 'reason' in x:return [x['reason']]
    if tool=='profile':
        return [f'{attrs[0]} · {attrs[1]} · 지상 {attrs[2]}층. {LABEL[t]} 점수는 학습 화재 분포의 {x["rank"]}백분위입니다. 같은 특성의 학습 화재 {x["n"]:,}건 중 피해 {x["hits"]:,}건입니다.']
    if tool=='patterns':
        return [f'{r["id"]} · {r["a"]} × {r["b"]} (2024~2025) '+', '.join(
                f'{label} {k:,}/{n:,}건 ({k/n:.1%})' for label,(n,k) in zip(['두 조건',r['a']+'만',r['b']+'만'],r['groups']))
                for r in x['rules']] or ['해당 목표에서 재검정과 두 해 방향 기준을 통과한 조합이 없습니다. 저위험을 의미하지 않습니다.']
    if tool=='similar':
        return [f'유사 사례 {i+1} · Jaccard {r["similarity"]:.3f} · 발화 요인 {r["cause"]} · 대형 재산피해 '+('있음' if r['large'] else '없음')+' · 인명피해 '+('있음' if r['casualty'] else '없음') for i,r in enumerate(x['similar'])] or ['선택한 피해 유형의 충분히 유사한 사례가 없습니다.']
    if tool=='check':
        return ['건축물대장의 구조·용도와 현장 사용 방식이 일치하나요?',
                '최근 '+attrs[0]+'의 '+('대피 동선 확인 기록' if t=='cas' else '설비 점검 기록')+'을 담당자와 확인했나요?',
                '유사 사례와 실제 현장 조건의 차이를 확인했나요?']
    raise ValueError('Unknown tool')

def is_occurrence_question(q):
    # Scope guard: common occurrence-probability questions, not a general semantic classifier.
    compact=''.join(q.split()).lower()
    return any(w in compact for w in ('발생확률','발생률','불이날','불날','화재가생길','화재가날','화재가발생할','발화확률','fireprobability','chanceoffire'))

def local(q):
    if is_occurrence_question(q):return []
    names=[name for name,words in [('profile',['순위','특성','점수','건물 정보']),('patterns',['패턴','근거','비율','통계','조합']),
          ('similar',['사례','유사','원인','발화']),('check',['체크','점검','확인할'])] if any(w in q for w in words)]
    return names or ['profile','patterns']

def solar(messages):
    key=os.environ.get('UPSTAGE_API_KEY')
    if not configured('UPSTAGE_API_KEY'):raise ValueError('No key')
    data=dict(model=os.getenv('SOLAR_MODEL','solar-mini-4-5'),temperature=0,messages=messages,max_tokens=512,response_format={'type':'json_object'})
    req=urllib.request.Request('https://api.upstage.ai/v1/chat/completions',data=json.dumps(data).encode(),
            headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=25) as response:
        return json.loads(json.load(response)['choices'][0]['message']['content'])

def plan(q,t,call):
    messages=[dict(role='system',content='질문에 필요한 도구를 선택한다. JSON {"tools":["profile"]} 형식만 반환한다. 사용 가능한 도구 '+json.dumps(TOOLS,ensure_ascii=False)),
              dict(role='user',content=LABEL[t]+' / '+q)]
    chosen=call(messages)['tools']
    if not isinstance(chosen,list) or not 1<=len(chosen)<=4 or any(x not in TOOLS for x in chosen):raise ValueError()
    return list(dict.fromkeys(chosen))

def answer(attrs,t,q,call=None):
    if t not in LABEL or not isinstance(q,str) or not 0<len(q.strip())<=250:raise ValueError('질문을 확인하세요.')
    if not profile(attrs):return dict(mode='보류',tools=[],lines=[lookup(attrs,t)['reason']])
    names=local(q)
    if not names:return dict(mode='범위 안내',tools=[],lines=['화재 발생 확률은 산출할 수 없습니다. 피해 유형을 선택해 발생한 화재 안에서 비교해 주세요.'])
    mode='로컬 규칙'
    if call:
        try:
            selected=plan(q,t,call)
            lines={f'{name}.{i}':text for name in selected for i,text in enumerate(evidence(attrs,t,name))}
            order=call([dict(role='system',content='질문에 답할 근거 ID를 중요한 순서대로 선택한다. 각 도구를 한 번 이상 포함한다. JSON {"ids":["profile.0"]} 형식만 출력한다.'),
                        dict(role='user',content=json.dumps(dict(question=q,evidence=lines),ensure_ascii=False))])['ids']
            if not isinstance(order,list) or len(order)>len(lines) or any(i not in lines for i in order) or {i.split('.')[0] for i in order}!=set(selected):
                raise ValueError()
            return dict(mode='Solar · 근거 선택',tools=selected,lines=[lines[i] for i in dict.fromkeys(order)])
        except Exception:
            mode='Solar 응답 확인 실패 · 로컬 규칙'
    return dict(mode=mode,tools=names,lines=[s for name in names for s in evidence(attrs,t,name)])
