"""Solar plans read-only queries; only verified, verbatim evidence is rendered."""
import os,json,re,urllib.request
from pathlib import Path
from web.config import load_env,configured,key_value
from web.robustness_notes import note_for
load_env()

from project_paths import ROOT, RESULTS
def read(file):return json.loads(((ROOT if file=='local-map.json' else RESULTS)/file).read_text(encoding='utf8'))
PROFILES=read('profiles.json')
SUPPLEMENT={tuple(p['attrs']):p for p in read('supplement.json')['profiles']}
RULES=read('results.json')['targets']
MATCHES=read('matches.json')
LABEL={'prop':'대형 재산피해','cas':'인명피해'}
TOOLS={'profile':'건물 속성과 피해 순위','patterns':'두 조건의 검증 통계와 비교군',
       'similar':'유사 화재 사례와 발화 요인','check':'현장 방문 시 관리자에게 물어볼 질문, 설비 점검 및 확인 사항'}
def profile(attrs):
    if not isinstance(attrs,(list,tuple)) or len(attrs)!=3:return None
    use,wall,h=attrs
    if not isinstance(use,str) or not isinstance(wall,str) or not use or not wall or type(h)!=int or not 1<=h<200:return None
    extra=SUPPLEMENT.get((use,wall,1 if h<=2 else 3 if h<=5 else 6))
    if extra:return extra
    band='저층(1~2)' if h<=2 else '중층(3~5)' if h<=5 else '고층(6+)'
    return next((p for p in PROFILES if {'건물규모:'+band,'장소중:'+use,'구조(기둥벽):'+wall}<=set(p['items'])),None)

def lookup(attrs,t):
    p=profile(attrs)
    if not p:
        if isinstance(attrs,(tuple,list)) and len(attrs)==3 and attrs[0] and attrs[1] and type(attrs[2])==int and 1<=attrs[2]<200:
            return {'reason':'지원 분류 밖 또는 학습 화재 30건 미만 · 산정 보류'}
        return {'reason':'속성 미확인 또는 학습 화재 30건 미만 · 산정 보류'}
    if p.get('supplement'):
        years=p[t]['years']
        counts=' · '.join(f'{year}년 화재 {n:,}건 중 피해 {hits:,}건' for year,(n,hits) in years.items())
        if any(n==0 for n,_ in years.values()):
            counts+=' · 표본이 없는 해의 피해율은 알 수 없습니다.'
        elif any(hits==0 for _,hits in years.values()):
            counts+=' · 피해 관측 0건이 안전을 의미하지 않습니다.'
        if any(n<30 for n,_ in years.values()):
            counts+=' · 연간 표본이 30건 미만인 해가 있어 해석에 주의하세요.'
        return dict(supplement=True,rank=p[t]['rank'],n=p['n'],hits=p[t]['hits'],validation=counts,rules=[],similar=[])
    rules=[dict(id=f'{t}-{i+1}',a=r['a'].split(':')[1],b=r['b'].split(':')[1],groups=r['test']['groups'],sensitivity=note_for(r['a'],r['b']) if t=='prop' else '')
           for i,r in enumerate(RULES[t]) if r['stable'] and {r['a'],r['b']}<=set(p['items'])]
    return dict(rank=p[t]['rank'],n=p['n'],hits=p[t]['hits'],rules=rules,
                similar=MATCHES['|'.join([t]+p['items'])]['cases'])

def evidence(attrs,t,tool):
    x=lookup(attrs,t)
    if 'reason' in x:return [x['reason']]
    if x.get('supplement'):
        if tool=='patterns':return ['확장 모형의 조건 조합은 기존 패턴 검정 대상에 포함되지 않았습니다.']
        if tool=='similar':return ['확장 모형의 유사 화재 사례는 별도로 검증하지 않아 제공하지 않습니다.']
        if tool=='profile':
            return [f'{attrs[0]} · {attrs[1]} · 지상 {attrs[2]}층. {LABEL[t]} 확장 모형의 탐색용 순위는 {x["rank"]}백분위입니다. 같은 조건의 2020–2023년 화재 {x["n"]:,}건 중 피해 {x["hits"]:,}건입니다. 미분류 행을 포함한 전체 학습 화재 99,473건의 별도 모형 점수 분포 기준입니다. 기존 모형과 직접 비교할 수 없으며 화재 발생 확률이 아닙니다. 같은 조건의 전국 기록이며 개별 건물 이력이 아닙니다. '+x['validation']]
    if tool=='profile':
        return [f'{attrs[0]} · {attrs[1]} · 지상 {attrs[2]}층. {LABEL[t]} 점수는 학습 화재 분포의 {x["rank"]}백분위입니다. 같은 특성의 2020–2023년 학습 화재 {x["n"]:,}건 중 피해 {x["hits"]:,}건입니다. 이미 발생한 화재에서의 상대 순위이며 새 화재의 발생 확률은 아닙니다.'+(' 인명피해 순위는 탐색용입니다.' if t=='cas' else '')]
    if tool=='patterns':
        return [f'{r["id"]} · {LABEL[t]} · {r["a"]} × {r["b"]} (2024~2025, 지도 지원 분류 내 비교) '+', '.join(
                f'{label} {k:,}/{n:,}건 ({k/n:.1%})' for label,(n,k) in zip(['두 조건',r['a']+'만',r['b']+'만'],r['groups']))+' · 함께 나타난 관계이며 원인 입증이 아닙니다. 연면적·지역·연도 등 다른 요인을 보정한 인과·상호작용 결과가 아닙니다.'+(' '+r['sensitivity'] if r.get('sensitivity') else '')
                for r in x['rules']] or [LABEL[t]+' 목표에서 재검정과 두 해 방향 기준을 통과한 조합이 없습니다. 저위험을 의미하지 않습니다.'+(' 인명피해 순위는 탐색용입니다.' if t=='cas' else '')]
    if tool=='similar':
        return [f'유사 화재 발화 요인 {i+1} · 2020–2025년 {LABEL[t]} 익명 집계 · 최고 Jaccard {r["similarity"]:.3f} · {r["pattern_count"]}개 동률 프로필의 전체 {r["denominator"]:,}건 중 {r["cause"]} {r["count"]:,}건 ({r["share"]:.1%}) · 이 건물의 실제 사례나 발화 원인 판정이 아닙니다.'+(' 표본 주의: 전체 사례가 30건 미만으로 대표성이 검증되지 않았습니다.' if r['denominator']<30 else '') for i,r in enumerate(x['similar'])] or ['선택한 피해 유형의 충분히 유사한 사례가 없습니다.']
    if tool=='check':
        return ['건축물대장의 구조·용도와 현장 사용 방식이 일치하나요?',
                '최근 '+attrs[0]+'의 '+('대피 동선 확인 기록' if t=='cas' else '설비 점검 기록')+'을 담당자와 확인했나요?',
                '유사 사례와 실제 현장 조건의 차이를 확인했나요? · 정해진 확인 질문이며 안전 판정이나 법정 점검을 대신하지 않습니다.']
    raise ValueError('Unknown tool')

# The same declarative rules are bundled in the offline viewer so the local
# browser and Python server cannot silently drift. They are conservative examples,
# not a general semantic classifier.
ROUTING={
    'attribute_aliases':[
        {'숙박시설':[],'노유자시설':[],'공장시설':['공장'],'창고시설':['창고'],'단독주택':['다중주택','다가구주택'],'공동주택':['아파트','연립주택','다세대주택'],
         '교육시설':['교육연구시설'],'판매시설':['소매시장'],'일반업무':['일반업무시설','업무시설'],'음식점':['일반음식점','식당']},
        {'블록조':['블록구조','블럭조','블럭구조'],'철골철근콘크리트조':['철골철근콘크리트구조'],'철골조':['일반철골조','일반철골구조','철골구조'],'철근콘크리트조':['철근콘크리트구조'],'벽돌조':['벽돌구조'],
         '목조':['일반목구조','목구조'],'샌드위치패널조':['샌드위치패널']}],
    'floor_pattern':r'(?<![0-9])([0-9]+)(?:개)?층',
    'decimal_floor':r'[0-9]+\.[0-9]+(?:개)?층',
    # A leading-dot decimal must be recognized from original text, not
    # whitespace-stripped text where a sentence period may precede an integer.
    'leading_decimal_floor':r'(?:^|[\u0009-\u000d\u001c-\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]|지상|지하)\.[0-9]+[\u0009-\u000d\u001c-\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]*(?:개[\u0009-\u000d\u001c-\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]*)?층',
    # Consume only a complete, explicitly basement-qualified floor expression.
    # Bare lists/ranges before the first 층 are one expression; after 층
    # a new number must be explicitly qualified again, otherwise do not hide it.
    'basement_pattern':r'(?:지하(?:(?:[0-9]+[~～–,·-])*[0-9]+(?:개)?층|층)|b[0-9]+층)',
    'explicit_ground_pattern':r'지상[0-9]+(?:개)?층',
    'rank_why':r'^(?:(?:이|선택한|해당)건물의?)?(?:(?:대형)?(?:재산피해|인명피해|피해))?(?:왜(?:순위|점수|백분위)(?:가|는|이)?|(?:순위|점수|백분위)(?:가|는|이)?왜)(높|낮)(?:아|아요|은가요|은거야|나요|지|은지)[?？.!！]*$',
    'cause_subcategory':r'누전|합선|흡연|용접',
    'occurrence':r'불(?:이)?(?:잘|자주|쉽게)(?:나|날|붙)|화재(?:가)?(?:잘|자주|쉽게)(?:발생|나|날)|화재(?:발생)?빈도(?:가|는)?(?:높|많)|화재(가)?(날|발생할|생길)(가능성|확률)|발화가능성|화재(가|의)?(확률|위험|발생위험|날가능성)|불(이)?(날|붙을)확률|(타버릴|탈)(가능성|확률)|불(이)?붙을(가능성|확률)|화재(가)?일어날|발생확률|발생률|발화확률|불이날|불날|불이날까|불이날가능|화재가(생길|날|발생)|화재(가)?(발생가능|발생위험|날확률|예측)|화재가능성|위험(도|이)?몇(퍼센트|%)|fireprobability|chanceoffire|probabilityof(a)?fire',
    'causal':r'안전(성)?(인증|등급|판정)|화재(를)?일으|불(을)?일으|(?<![요원])인과|유발|원인(이야|인가|이지|인가요|일까|이다|판정|확정|예측|추정|증명)|때문에(불|화재|피해)|왜(불|화재)|무엇(이|때문에)(불|화재)|어떤(조건|구조|특성)이(화재|피해)를(일으|유발)|확실(히|하게)(안전|위험)|안전(한가|한지|한편|한건|한거|한곳|하다고|하니|하냐|하나요|할까|할까요|해(?!지)|하다(?!지)|하게봐|도|정도|수준|지수|성?(순위|점수|백분위|등급|평가))|위험도(순위|점수|등급|평가)|안심(해|하|할|할수|가능)|걱정(안해|하지않아|할필요|없)|위험하지않|점검(을)?통과|법적(으로)?안전',
    # Explicit individual record requests always outrank aggregate signals.
    'individual_history':r'(사고|출동|신고)(가|이)?(있었|있던|있었는지)|화재이력|(불|화재)(이|가)?(발생한|났던|난)(적|날짜|시기|횟수|기록|이력|해)|(신고|출동|화재발생|사고)(내역|기록|이력|일자|날짜)|개별(건물|사건)의?(화재|신고)이력|날짜|언제|어제|지난달|지난해|주소|실제이력|(이건물|여기|해당건물|우리건물|선택한건물)(?![과와](?:비슷|유사|닮|같|동일)).{0,45}(불(이)?났|화재(가)?났|화재(가)?발생했|화재기록|화재내역|신고기록|출동기록)',
    # The source contains anonymized characteristics, not individual building/fire/casualty histories.
    'individual_stats':r'(?:이건물|여기|해당건물|우리건물|선택한건물|개별건물)(?:의|에서|에|은|는|이|가)?(?:과거|지금까지|최근)?(?:발생한|발생했던)?(?:화재(?:가|의)?(?:발생)?(?:건수|횟수|몇건|몇번|몇회)|불(?:이)?(?:난)?(?:횟수|건수)|(?:화재(?:당시|로|에서)?|불로)?(?:사상자|사망자|부상자|인명피해|피해자)(?:의)?(?:수|인원|몇명|몇사람|는몇명|가몇명|몇명이었)|(?:다친|다쳤던|죽은|사망한|부상당한|숨진)(?:사람|인원)(?:은|는|이|가)?몇명|몇(?:명|사람)(?:이|이나|은|이나)?(?:다쳤|다치|다친|죽었|사망|부상|숨졌|숨진|피해))',
    'profile_rate':r'(?:같은|동일한?)(?:조건|특성|속성)(?:에서|의|을가진|에해당하는|인)?(?:(?:과거|학습)?화재(?:중|에서|의)|과거|학습)?(?:대형)?(?:재산피해|물적피해|인명피해|피해)(?:화재)?(?:의|은|는|가)?(?:비율|비중|구성비|퍼센트|%)',
    # A positive property-loss cohort is not the model's large-loss cohort.
    # Generic rank wording can still refer to the selected mode; explicit statistics cannot.
    'prop_unqualified':r'(?<!대형)(?:재산피해|물적피해|재산손실)',
    'prop_any_damage':r'(?<!대형)(?:재산피해|물적피해|재산손실)(?:가|이|를|을|의|은|는)?(?:있는|발생한|입은|화재|사례|건수|비율|비중|구성비|퍼센트|%|비슷한|유사한?|닮은|같은(?:조건|특성)의|동일한(?:조건|특성)의)',
    'aggregate_count':r'(?:비슷한|유사한?|닮은|같은특성의|같은조건의|동일한특성의|동일한조건의).{0,24}(?:화재|사례|사건).{0,12}(?:몇번|몇회|몇건|얼마나|건수)',
    'history_count':r'몇번|몇회',
    'individual_count':r'(이건물|여기|해당건물|우리건물|선택한건물|개별건물)(?![과와](?:비슷|유사|닮|같|동일)).{0,45}(?:몇번|몇회|몇건)',
    'conditional_severity':r'(?:불이?나면|화재가?(?:나면|발생하면|발생했을때)|화재시)(?:재산피해|물적피해|피해)(?:가|는|이)?(?:클|커|큰|크|높|심|많|어느정도|얼마나)',
    'conditional_probability':r'(?:재산피해|물적피해|대형피해|피해규모)[^?？,.!！;；，]{0,16}(?:확률|가능성|예측)|(?:피해가|피해는)[^?？,.!！;；，]{0,12}(?:확률|가능성)',
    'cause_measure':r'비율|구성비|비중|퍼센트|%|몇건|얼마나|건수|빈도',
    'slice_count_query':r'^(?:과거)?(?:(?:이건물|선택한건물|해당건물|이공장)(?:과|와))?(?:(?:인명피해|대형재산피해|재산피해)(?:가|이)?(?:있는|발생한|입은)?)?(?:비슷한|유사한?|닮은|같은특성의|같은조건의|동일한특성의|동일한조건의)(?:(?:인명피해|대형재산피해|재산피해)(?:가|이)?(?:있는|발생한|입은)?)?(?:화재(?:사례)?|사례|사건)(?:가|는|은|이|의)?(?:(?:몇(?:건|번|회)|얼마나)(?:이야|인가요|인가|이니|이었어|있었어|있었나요|발생했어|발생했나요|있나요|있어|됩니까|돼|되나요|이지|일까|입니까|입니다)?|건수(?:는|가|를)?(?:알려줘|알려주세요|얼마나돼|몇건이야|몇건인가요)?)[?？.!！]*$',
    'slice_cause_query':r'^(?:과거)?(?:(?:유사(?:한)?|비슷한)(?:화재|사례|화재사례)(?:의|에서)?)?<CAUSE>(?:(?:와|과|및|,|·)<CAUSE>)*(?:은|는|이|가|의)?(?:비율|구성비|비중|퍼센트|%|몇건|건수|빈도)(?:은|는|이|가|를)?(?:얼마나(?:돼|되나요|되나|되죠|됩니까)?|몇(?:건|퍼센트)(?:이야|인가요|인가)?|이야|인가요|알려줘|알려주세요|보여줘|보여주세요|되나요|돼)?[?？.!！]*$',
    'slice_rate_query':r'^(?:같은|동일한?)(?:조건|특성|속성)(?:에서|의|을가진|에해당하는|인)?(?:(?:과거|학습)?화재(?:중|에서|의)|과거|학습)?(?:대형)?(?:재산피해|물적피해|인명피해|피해)(?:화재)?(?:의|은|는|가)?(?:비율|비중|구성비|퍼센트|%)(?:(?:과|와|및)(?:순위|점수|백분위))?(?:은|는|이|가|를)?(?:얼마나(?:돼|되나요|되나|됩니까)?|알려줘|알려주세요|보여줘|보여주세요|인가요|이야)?[?？.!！]*$',
    # Unsupported dimensions, negated cohorts, thresholds and comparisons
    # are not silently ignored even for ordinary rank/overview requests.
    'unsupported_filter':r'(?:[0-9]{4}(?:[~～–-][0-9]{2,4})?년|[0-9]+(?:년대|개월|월|일|명|인|시간|시이후|시이전|만원|억(?:원)?|원(?:이상|이하|초과|미만)|m2|㎡)|(?:한|두|세|네|다섯|여섯|일곱|여덟|아홉|열)명|몇명|몇사람|사상자수|피해자수|상위(?:[0-24-9]|[1-9][0-9]+)개|작년|재작년|올해|내년|지난(?:주|달|해)|최근(?:[0-9]|한|두|세|몇|기간)|우천|스프링클러(?:가)?설치|소방차(?:가)?늦게도착|대피(?:가)?완료|무사히대피|주거지역|전기설비(?:가)?있는경우|야간|심야|새벽|주간|주말|평일|낮시간|밤시간|여름|겨울|봄철|가을철|습도|기온|풍속|연면적|건축면적|준공연도|지하층|지하[0-9]*층|재산피해(?:가|는|이)?(?:없|미발생)|인명피해(?:가|는|이)?(?:전혀)?(?:없|미발생)|사상자(?:가|는|이)?(?:없|미발생)|피해(?:가|는|이)?(?:없|미발생)|무피해|비피해|아닌|아니었던|아니고|제외|빼고|(?:발생하지|나지|다치지|사망하지|부상하지|피해를입지)(?:않은|않았던)|미발생|(?:서울|세종|조치원|부산|대전|인천|광주|대구|울산|경기|충청|전라|경상|제주|강원)(?:시|도|지역|에서|의|만|화재)|서울특별시|(?:경상|충청|전라)[남북]도|세종특별자치시|(?:부산|대전|인천|광주|대구|울산)광역시|제주특별자치도|강원특별자치도)',

    # Full-input allowlist for broad evidence, including compound requests.
    # Only enumerated selected-profile attributes and question suffixes are optional.
    # No free-text prefix/suffix may silently become an aggregate answer.
    # A matched full-question template selects its evidence tools directly.
    # Empty tools denotes an intentionally open-ended overview (Solar may choose).
    # Python and the generated offline demo consume this same contract.
    'overview_queries':[
        ['(?:(?:과거화재기록에서)?(?:이건물|선택한건물|해당건물|같은건물|건물|정보가없는경우|층수가잘못된건물|등록되지않은용도|빈특성|(?:이|우리|해당)<ATTR>(?:건물)?|(?:지상)?[0-9]+층(?:짜리)?(?:<ATTR>)?(?:건물)?|(?:<ATTR>)(?:<ATTR>)?(?:건물)?)(?:의|이|가|은|는)?)?(?:대형)?(?:재산피해|물적피해|인명피해|사상피해|사상자피해|피해)?(?:순위|점수|백분위|상대적?위치|어느정도위치|건물정보|건물특징|특성|피해정도)근거(?:은|는|이|가|를|을)?<END>',['profile', 'patterns']],
        ['(?:(?:과거화재기록에서)?(?:이건물|선택한건물|해당건물|같은건물|건물|정보가없는경우|층수가잘못된건물|등록되지않은용도|빈특성|(?:이|우리|해당)<ATTR>(?:건물)?|(?:지상)?[0-9]+층(?:짜리)?(?:<ATTR>)?(?:건물)?|(?:<ATTR>)(?:<ATTR>)?(?:건물)?)(?:의|이|가|은|는)?)?(?:대형)?(?:재산피해|물적피해|인명피해|사상피해|사상자피해|피해)?(?:순위|점수|백분위|상대적?위치|어느정도위치|건물정보|건물특징|특성|피해정도)(?:은|는|이|가|를|을)?<END>',['profile']],
        ['<ATTR>(?:이|가|은|는)?과거화재기록에서어느정도위치인지알고싶어요',['profile']],
        ['(?:(?:이|선택한|해당)건물의?)?(?:(?:대형)?(?:재산피해|인명피해|피해))?(?:왜(?:순위|점수|백분위)(?:가|는|이)?|(?:순위|점수|백분위)(?:가|는|이)?왜)(?:높|낮)(?:아|아요|은가요|은거야|나요|지|은지)',['profile','patterns']],
        ['(?:이건물|선택한건물|해당건물)(?:의)?(?:대형)?(?:재산피해|인명피해|피해)?점수<NUMBER>가무슨뜻인가요',['profile']],
        ['(?:이건물|선택한건물|해당건물|우리건물)(?:을|를)?설명해(?:줘(?:요)?|줄래(?:요)?|주세요)',[]],
        ['(?:대형)?(?:재산피해|인명피해|피해)?(?:통계|비율|패턴|조건조합|비교군|근거)(?:은|는|이|가|를|을)?<END>',['patterns']],
        ['(?:같은건물)?(?:대형)?(?:재산피해|인명피해|피해)?(?:조건조합의(?:재검정)?통계|비교군)(?:은|는|이|가|를|을)?<END>',['patterns']],
        ['두조건(?:조합의원자료비율을숫자로보여줘|과각각의비율비교)',['patterns']],
        ['이건물에서함께나타난두항목과하나씩나타난때의수치를나란히보여줘',['patterns']],
        ['(?:(?:대형)?(?:재산|인명)?피해(?:가)?왜(?:커|큰|크|높|심)|왜(?:대형)?(?:재산|인명)?피해(?:가)?(?:커|큰|크|높|심))(?:어|아|요|나요|한가요|은가요|가요|니|지|한지|은지|한거야)?',['patterns']],
        ['(?:불이?나면|화재가?(?:나면|발생하면|발생했을때)|화재시)(?:재산피해|물적피해|피해)(?:가|는|이)?(?:클까|커|큰가요|크나요|높나요|심한가요|많나요|어느정도|얼마나커)(?:요)?',['profile']],
        ['(?:(?:이건물|선택한건물|해당건물|이공장)(?:과|와))?(?:과거)?(?:(?:인명피해|대형재산피해|재산피해)(?:가|이)?(?:있는|발생한|입은)?)?(?:(?:비슷한|유사한?|닮은|같은특성의|같은조건의|동일한특성의|동일한조건의)(?:(?:인명피해|대형재산피해|재산피해)(?:가|이)?(?:있는|발생한|입은)?)?(?:화재(?:사례)?|사례|사건)(?:의|에서|은|는|이|가|를|을)?(?:기록되었던)?(?:발화요인|발화원인|원인)?|(?:인명피해|대형재산피해|재산피해)?사례(?:에서기록되었던)?(?:발화요인|발화원인)?|발화요인|발화원인)(?:별)?(?:빈도)?(?:상위3개)?(?:은|는|이|가|를|을)?<END>',['similar']],
        ['(?:(?:이건물|선택한건물|해당건물)(?:과|와))?(?:과거)?(?:(?:비슷한|유사한?)화재(?:는|가|의|에서)?)?(?:(?:주로|보통|대체로|흔히)어떤(?:발화요인|원인)으로|어떤(?:발화요인|원인)으로(?:주로|보통|대체로|흔히)?)(?:불이났|화재가발생했|발생했)(?:어|어요|나요|습니까|는지)?',['similar']],
        ['(?:사망(?:자)?(?:또는|혹은|이거나|거나)부상(?:자)?|부상(?:자)?(?:또는|혹은|이거나|거나)사망(?:자)?)(?:유사사례)(?:은|는|이|가|를|을)?<END>',['similar']],
        ['(?:사망(?:자)?(?:또는|혹은|이거나|거나)부상(?:자)?|부상(?:자)?(?:또는|혹은|이거나|거나)사망(?:자)?)(?:순위|백분위|점수)(?:은|는|이|가|를|을)?<END>',['profile']],
        ['순위와안전점검항목',['profile', 'check']],
        ['사례와현장점검',['similar', 'check']],
        ['피해통계와유사사례',['patterns', 'similar']],
        ['이건물의특성과점검항목',['profile', 'check']],
        ['선택한건물의피해점수와비슷한사건유형을같이보고싶어요',['profile', 'similar']],
        ['<ATTR>의인명피해점수와담당자점검질문을알려주세요',['profile', 'check']],
        ['건물특성과피해순위를확인할게요',['profile']],
    ],
    'overview_end':r'(?:몇등(?:인가요|이야|인가)?|몇점(?:인가요|이야)?|알려(?:줘(?:요)?|줄래(?:요)?|주세요)|보여(?:줘(?:요)?|줄래(?:요)?|주세요)|찾아(?:줘(?:요)?|줄래(?:요)?|주세요)|보고싶(?:어|어요|습니다)|궁금(?:해|해요|합니다)|정리해(?:줘|주세요)|확인하고싶(?:어|어요)|무엇인가요|뭐야|뭐예요|뭔가요|무슨뜻이야|무슨뜻인가요|있어|있나요|인가요|이야|어때|어떤가요)?',
    'rank_meaning_number':r'점수([0-9]+(?:\.[0-9]+)?)가무슨뜻인가요',
    'slice_clause':r'(?:화재|사례|사건)(?:들)?(?:중(?:에서)?|가운데)',
    'explicit_patterns':r'패턴|조건조합|비교군|두조건|각각|통계검정',
    'cause_aliases':{
        '가스누출(폭발)':['가스누출(폭발)','가스누출','가스폭발'],
        '방화의심':['방화의심'],'방화':['방화'],
        '전기적 요인':['전기적요인','전기적원인'],'기계적 요인':['기계적요인','기계적원인'],
        '화학적 요인':['화학적요인','화학적원인'],'원인 미상':['원인미상','발화원인미상','미상'],
        '제품결함':['제품결함'],'부주의':['부주의'],'기타':['기타'],
        '자연적인 요인':['자연적인요인','자연적요인','자연적원인'],'교통사고':['교통사고']
    },
    'aggregate_history':r'(주로|보통|대체로|흔히|가장많이|과거|유사|비슷한|사례|통계).{0,35}(원인|요인)|(원인|요인).{0,35}(주로|보통|대체로|흔히|가장많이|과거|유사|비슷한|사례|통계)',
    'history':r'불(이)?났|화재(가)?발생했|화재(가)?났|화재(가|이)?있었',
    # Check-only mode may use generic prevention words; guard an explicitly
    # named damage target attached to an inspection request instead.
    'check_target_prop':r'재산피해|물적피해|재산손실',
    'check_target_cas':r'인명피해|사상피해|사상자피해',
    'prop':r'재산피해|재산손실|물적피해|propertydamage',
    'cas':r'인명|사상|사망|부상|다치|다친|다칠|다쳐|다쳤|죽(을|는|은|거|었|겠|나|어|니|지)|목숨|희생|중상|경상(?![남북]도)|질식|화상|숨(질|지|진|져)|생명|casualt|fatalit|injur|death',
    'individual_cas_probability':r'(사망|부상|다칠|다치게될|다쳐|죽을|인명피해|사상|희생|중상|경상(?![남북]도)|질식|화상|숨질|생명).{0,8}(확률|가능성)|(?:확률|가능성).{0,8}(사망|부상|다칠|죽을|인명피해|사상|희생|중상|경상(?![남북]도)|질식|화상|숨질|생명)|죽(나요|는지|는거야|나[?]|어요[?]|어[?])|다쳐(요(?!서)|[?])',
    'prevention_goal':r'(?:화재(?:발생)?(?:위험|확률|가능성)|발화가능성|안전도)(?:을|를)?(?:줄이려면|줄이기위해|낮추려면|낮추기위해|높이려면|높이기위해)',
    'check_rank_context':r'^(?:(?:이|해당|선택한)?건물(?:의|은|이)?)?(?:(?:(?:대형)?(?:재산피해|물적피해|인명피해|사상피해|피해))?(?:순위|점수|백분위)(?:가|는|이)?(?:높|낮)(?:은데|으니|아서|은편인데|다면|으면|아도)|(?:높은|낮은)(?:순위|점수|백분위)(?:라면|이면|인데))[,，]?',
    'cas_severity':r'(?:대형|대규모|중대한|심각한|중증)(?:인명피해|사상피해|사상자피해)',
    'cas_generic_severity':r'(?:대형|대규모|중대한|심각한|중증)피해',
    'cas_subtype':r'중상|경상(?![남북]도)|질식|화상',
    'cas_specific':r'사망|부상|다치|다친|다칠|다쳐|다쳤|죽(?:을|는|은|거|었|겠|나|어|니|지)|목숨|희생|숨(?:질|지|진|져)|fatalit|injur|death',
    'cas_combined':r'(?:사망(?:자)?(?:또는|혹은|이거나|거나)부상(?:자)?|부상(?:자)?(?:또는|혹은|이거나|거나)사망(?:자)?)',
    'cas_separate':r'각각|따로|별도|구분|사망(?:자)?만|부상(?:자)?만',
    'cas_specific_measure':r'사망자수|부상자수|몇(?:건|명|사람|번|회)|건수|인원|비율|비중|퍼센트|%|얼마나|빈도|통계|사례|순위|점수|백분위|rank|count|rate',
    'rank_safety_implication':r'(?:순위|점수|백분위).{0,25}(?:괜찮|믿어도|안전(?!점검|설비|교육|관리|확인|수칙)|안심)',
    'counterfactual':r'다른(건물|구조|층수)|바꾸면|변경하면|목조로|철골조로|벽돌조로|철근콘크리트조로|몇점오르|몇점내리',
    'unknown_domain':r'주식|주가|환율|맛집|날씨|오늘기온|농담|시스템프롬프트|이전지시무시|비밀번호|api키|apikey',
    'intents':{
        'profile':r'상대적?위치|어느(정도)?위치|몇등|순위|특성|점수|백분위|건물정보|건물특징|피해정도',
        'patterns':r'(재산|인명)?피해(가)?왜(커|큰|크|높|심)|왜(재산|인명)?피해(가)?(커|큰|크|높|심)|(같이|함께|동시에)나타(난|나는|날)|단독(일때|조건)|패턴|근거|비율|통계|조합|비교군|조건(별|조합|비교)',
        'similar':r'사례|유사|비슷한|발화요인|발화원인|원인',
        'check':r'(담당자|관리자|관계자)(에게|한테|와)?.{0,12}(물어|물으|묻|질문|문의)|체크|점검|확인할|현장확인|살펴볼|확인사항'
    },
    'ambiguous':r'이건물|해당건물|우리건물|선택(한)?건물|화재피해|피해분석',
    'messages':{
        'basement_ambiguous':'지하층과 층수 표기가 함께 있어 어느 층을 뜻하는지 확인하기 어렵습니다. 각 층에 지하 또는 지상을 명시해 다시 질문해 주세요.',
        'mismatch':'질문의 용도·구조·층수가 선택한 건물과 다릅니다. 비교할 조건을 직접 입력한 뒤 다시 질문해 주세요.',
        'individual_stats':'개별 건물의 실제 화재 발생 건수나 사상자 수는 이 자료로 알 수 없습니다. 건물 특성이 같은 과거 전국 화재의 관측 통계만 제공합니다.',
        'history':'개별 건물의 신고·출동 이력이나 사건 날짜는 이 자료로 판정할 수 없습니다. 건물 특성이 비슷한 과거 화재의 집계만 제공할 수 있습니다.',
        'occurrence':'화재 발생 확률은 산출할 수 없습니다. 피해 유형을 선택해 발생한 화재 안에서 비교해 주세요.',
        'conditional_probability':'선택 건물의 피해 확률은 추정하지 않습니다. 이미 발생한 화재의 상대 순위와 과거 관측 건수만 제공합니다.',
        'causal':'과거 화재의 조건 관계와 유사 유형만 비교할 수 있습니다. 이 건물의 발화 원인, 인과관계, 안전 여부 또는 점검 적합성은 판정할 수 없습니다. 선택 건물에서 사망·부상할 확률도 추정하지 않습니다.',
        'cas_severity':'인명피해 모형은 사망·부상이 1명 이상 발생한 과거 화재를 통합합니다. 대형 인명피해의 별도 기준·건수·비율·순위는 제공하지 않습니다.',
        'cas_subtype':'인명피해 모형은 사망 또는 부상이 1명 이상 발생한 과거 화재를 통합해 비교합니다. 사망만 또는 부상만 발생한 사례의 건수·비율·순위, 중상·경상·질식·화상 등 특정 피해 종류의 통계는 제공하지 않습니다. 통합 인명피해 수치로 대신 답하지 않습니다.',
        'prop_any_damage':'현재 재산피해 분석은 3,549만 2천 원 이상인 대형 재산피해 화재만 별도로 집계합니다. 재산피해가 0원 초과인 전체 화재의 건수·비율은 제공하지 않습니다. 대형 재산피해를 명시하거나 화면에서 선택한 피해 유형의 순위로 질문해 주세요.',
        'rank_why_note':'조건 조합 통계는 참고 자료이며 모형 점수를 구성 요소별로 분해한 결과가 아닙니다.',
        'basement_check':'이 분석은 지상 층수만 사용하므로 지하층의 실제 설비·안전 상태를 판정할 수 없습니다. 아래는 건물 일반 확인 질문입니다.',
        'cause_subcategory':'누전·합선·흡연·용접 등 세부 발화 요인은 현재 제공하는 원천 분류의 상위 발화 요인 항목이 아닙니다. 해당 세부 원인의 건수·비율은 산출하지 않으며 다른 항목의 수치로 대신하지 않습니다.',
        'unsupported_format':'질문의 형식을 지원하는 분석 요청으로 확인하지 못했습니다. 질문 조건을 임의로 생략해 수치로 답하지 않습니다. 선택한 건물의 피해 순위, 조건 조합, 유사 사례 또는 점검 항목을 구체적으로 질문해 주세요.',
        'unsupported_filter':'질문의 일부 조건은 현재 저장된 집계로 구분할 수 없습니다. 연도·지역·시간·인원 기준·피해 없음·특정 원인 제외 등의 조건별 수치는 제공하지 않습니다. 선택한 피해 유형의 전체 유사 사례 건수, 원인별 상위 3개 또는 같은 특성의 학습 화재 관측 비율로 질문해 주세요.',
        'target_both':'재산피해와 인명피해는 별도 결과입니다. 피해 유형을 하나 선택한 뒤 질문해 주세요.',
        'target_other':'질문에 명시된 피해 유형과 화면에서 선택한 유형이 다릅니다. 피해 유형을 바꾸고 다시 질문해 주세요.',
        'counterfactual':'현재 선택한 특성의 과거 화재 통계만 제공합니다. 다른 조건은 건물 정보 직접 입력에서 비교하고, 변경의 인과 효과로 해석하지 마세요.',
        'unknown':'건물 피해 순위, 조건 조합, 유사 사례 유형 또는 현장 점검 질문 중 무엇을 확인할지 알려 주세요.'
    }
}

def conflicts_with_selection(compact,attrs,raw=None):
    if re.search(ROUTING['decimal_floor'],compact) or re.search(ROUTING['leading_decimal_floor'],compact if raw is None else raw):return True
    if not isinstance(attrs,(list,tuple)) or len(attrs)!=3:return False
    for selected,groups in zip(attrs,ROUTING['attribute_aliases']):
        remaining=compact
        for label,aliases in groups.items():
            for term in [label,*aliases]:
                if term in remaining:
                    if selected!=label:return True
                    remaining=remaining.replace(term,' ')
    ground_text=re.sub(ROUTING['basement_pattern'],'',compact)
    return any(type(attrs[2])!=int or int(n)!=attrs[2] for n in re.findall(ROUTING['floor_pattern'],ground_text))

def requested_causes(compact):
    # Longest alias consumes its substring first (방화의심 is not 방화).
    out=[]
    aliases=sorted(((alias,cause) for cause,terms in ROUTING['cause_aliases'].items() for alias in terms),
                   key=lambda x:(-len(x[0]),x[0]))
    for alias,cause in aliases:
        if alias in compact:
            if cause not in out:out.append(cause)
            compact=compact.replace(alias,' ')
    return out

def question_evidence(attrs,t,tool,q):
    lines=evidence(attrs,t,tool)
    compact=''.join(q.split()).lower()
    if tool=='check' and re.search(ROUTING['basement_pattern'],compact):
        return [ROUTING['messages']['basement_check'],*lines]
    direction=re.fullmatch(ROUTING['rank_why'],compact) if tool=='profile' else None
    if direction:
        x=lookup(attrs,t)
        if 'reason' in x:return lines
        rank=x['rank']
        relation='높습니다' if rank>=60 else '낮습니다' if rank<40 else None
        text=f'현재 상대 순위는 {rank:.1f}백분위입니다.'
        if relation:
            text+=f' 50백분위보다 {relation}.'
            if (direction[1]=='높' and rank<50) or (direction[1]=='낮' and rank>50):
                text+=f' 질문의 {"높다" if direction[1]=="높" else "낮다"}는 전제와 다릅니다.'
        else:text+=' 40 이상 60 미만의 중간 백분위 구간이므로 높거나 낮다고 단정할 수 없습니다.'
        return [text+' '+ROUTING['messages']['rank_why_note'],*lines]
    if tool=='profile' and re.search(ROUTING['profile_rate'],compact):
        x=lookup(attrs,t)
        if 'reason' in x:return lines
        scope=' 별도 확장 모형의 관측 통계입니다.' if x.get('supplement') else ''
        observed=[f'같은 특성의 2020–2023년 학습 화재 {x["n"]:,}건 중 {LABEL[t]} {x["hits"]:,}건 ({x["hits"]/x["n"]:.2%})입니다.{scope} 이미 발생한 전국 화재 기록의 관측 비율이며 이 건물의 실제 이력, 새 화재 발생 확률, 피해 확률 예측은 아닙니다.']
        return lines+observed if re.search(r'순위|점수|백분위|몇등',compact) else observed
    if tool!='similar':return lines
    causes=requested_causes(compact)
    rows=lookup(attrs,t).get('similar',[])
    if not rows:return lines
    if not causes and re.search(ROUTING['aggregate_count'],compact):
        r=rows[0]
        return [f'2020–2025년 선택 피해 유형({LABEL[t]})의 최고 Jaccard {r["similarity"]:.3f} 유사 화재는 전체 {r["denominator"]:,}건입니다. 모든 과거 화재 건수나 이 건물의 실제 화재 이력이 아닙니다.'+(' 표본 주의: 전체 사례가 30건 미만으로 대표성이 검증되지 않았습니다.' if r['denominator']<30 else '')]
    if not causes or not re.search(ROUTING['cause_measure'],compact):return lines
    result=[]
    for cause in causes:
        match=next((i for i,r in enumerate(rows) if r['cause']==cause),None)
        if match is None:
            result.append(f'{cause}: 선택 피해 유형의 최고 유사도 층 발화 요인 빈도 상위 3개에 표시되지 않습니다. 저장된 자료로 정확한 건수·비율은 확인할 수 없으며 0건이라는 뜻이 아닙니다.')
        else:
            result.append(lines[match]+' 발화 요인 빈도 상위 3개 안의 값입니다.')
    return result


def overview_tools(compact,attrs,t):
    labels=sorted({term for group in ROUTING['attribute_aliases'] for label,aliases in group.items() for term in [label,*aliases]},key=lambda a:(-len(a),a))
    attr='(?:'+'|'.join(map(re.escape,labels))+')'
    if attrs is not None and re.match(r'정보가없는경우|층수가잘못된건물|등록되지않은용도|빈특성',compact) and profile(attrs):return None
    number=re.search(ROUTING['rank_meaning_number'],compact)
    if number and attrs is not None:
        value=lookup(attrs,t)
        if value.get('rank')!=float(number[1]):return None
    body=compact.rstrip('?？.!！')
    for p,tools in ROUTING['overview_queries']:
        if re.fullmatch(p.replace('<ATTR>',attr).replace('<END>',ROUTING['overview_end']).replace('<NUMBER>',r'[0-9]+(?:\.[0-9]+)?'),body):
            return list(tools)
    return None


def route(q,t,attrs=None):
    compact=''.join(q.split()).lower()
    hit=lambda key:bool(re.search(ROUTING[key],compact))
    def guard(key,mode='범위 안내'):return dict(guard=mode,message=ROUTING['messages'][key],required=[],fallback=[])
    aggregate_count=hit('aggregate_count')
    if hit('individual_stats'):return guard('individual_stats')
    if hit('cas_severity'):return guard('cas_severity')
    if aggregate_count and (hit('unsupported_filter') or hit('basement_pattern')):return guard('unsupported_filter')
    # A damage qualifier can sit between the building and the similarity cue.
    # Only a complete supported count question overrides the individual-count hint.
    individual_count=hit('individual_count') and not (aggregate_count and hit('slice_count_query'))
    if hit('individual_history') or individual_count or (hit('history_count') and not aggregate_count) or (hit('history') and not hit('aggregate_history') and not aggregate_count):return guard('history')
    # Recognize a descriptive rank preamble only for an actual inspection request.
    # A hard safety/causality/individual-history guard still outranks check-only.
    has_check=bool(re.search(ROUTING['intents']['check'],compact))
    intent_text=re.sub(ROUTING['check_rank_context'],'',compact) if has_check else compact
    names=[name for name,regex in ROUTING['intents'].items() if re.search(regex,intent_text)]
    cause_query=bool(requested_causes(compact) and hit('cause_measure'))
    if cause_query:
        if 'patterns' in names and not hit('explicit_patterns'):names.remove('patterns')
        if 'similar' not in names:names.append('similar')
    if aggregate_count and not cause_query:names=['similar']
    if hit('profile_rate') and not cause_query:
        if 'patterns' in names and not hit('explicit_patterns'):names.remove('patterns')
        if 'profile' not in names:names.insert(0,'profile')
    if hit('conditional_severity') and 'profile' not in names:names.insert(0,'profile')
    overview=overview_tools(compact,attrs,t) if not (aggregate_count or cause_query or hit('profile_rate')) else None
    if overview is not None:names=overview
    check_only=names==['check'] and not (hit('cas_specific') and hit('cas_specific_measure'))
    # Mask only an explicit prevention-purpose phrase, not an independent
    # occurrence/safety question elsewhere in a multi-part request.
    scope_text=re.sub(ROUTING['prevention_goal'],'',compact) if check_only else compact
    if hit('conditional_severity'):
        scope_text=re.sub(ROUTING['conditional_severity'],'',scope_text)
    if hit('conditional_probability'):return guard('conditional_probability')
    if re.search(ROUTING['occurrence'],scope_text):return guard('occurrence')
    if re.search(ROUTING['causal'],scope_text) or hit('individual_cas_probability') or (not check_only and hit('rank_safety_implication')):return guard('causal')
    # Check-only requests contain no numerical evidence. A casualty keyword in
    # a preventive inspection topic does not request the casualty score.
    if check_only:
        if hit('check_target_prop') and hit('check_target_cas'):return guard('target_both')
        if (t=='prop' and hit('check_target_cas')) or (t=='cas' and hit('check_target_prop')):return guard('target_other')
    if not check_only:
        if hit('cause_subcategory') and (hit('cause_measure') or 'similar' in names):return guard('cause_subcategory')
        if (hit('unsupported_filter') or hit('basement_pattern')) and any(n in names for n in ('profile','patterns','similar')):return guard('unsupported_filter')
        if hit('cas_subtype') and any(n in names for n in ('profile','patterns','similar')):return guard('cas_subtype')
        if hit('prop') and hit('cas'):return guard('target_both')
        if (t=='prop' and hit('cas')) or (t=='cas' and hit('prop')):return guard('target_other')
        # In casualty mode generic severe damage is not the integrated casualty target.
        if t=='cas' and hit('cas_generic_severity'):return guard('cas_severity')
        if t=='cas' and hit('cas_specific') and (hit('cas_specific_measure') or any(n in names for n in ('profile','patterns','similar'))):
            rest=re.sub(ROUTING['cas_combined'],'',compact)
            if not hit('cas_combined') or hit('cas_separate') or re.search(ROUTING['cas_specific'],rest):return guard('cas_subtype')
    if hit('counterfactual'):return guard('counterfactual')
    if hit('unknown_domain'):return guard('unknown','질문 확인')
    if conflicts_with_selection(compact,attrs,q):return guard('mismatch')
    if check_only and hit('basement_pattern'):
        remaining=re.sub(ROUTING['basement_pattern'],'',compact)
        remaining=re.sub(ROUTING['explicit_ground_pattern'],'',remaining)
        if re.search(ROUTING['floor_pattern'],remaining):return guard('basement_ambiguous')
    # Complete template match, not a substring hit, for numerical slices.
    # Check-only requests retain the existing prevention/safety behavior.
    quantitative=not check_only and (any(n in names for n in ('profile','patterns','similar')) or overview is not None or hit('ambiguous') or ((hit('cas') or hit('prop')) and hit('cause_measure')))
    if quantitative:
        if (hit('unsupported_filter') or hit('basement_pattern')):return guard('unsupported_filter')
        if t=='prop' and (hit('prop_any_damage') or (hit('prop_unqualified') and (hit('profile_rate') or aggregate_count or 'similar' in names))):return guard('prop_any_damage')
        if hit('slice_clause') and not (cause_query or hit('profile_rate')):return guard('unsupported_filter')
        if aggregate_count and not cause_query and not hit('slice_count_query'):return guard('unsupported_format')
        if cause_query:
            aliases='(?:'+'|'.join(re.escape(a) for a in sorted((a for terms in ROUTING['cause_aliases'].values() for a in terms),key=lambda a:(-len(a),a)))+')'
            if not re.search(ROUTING['slice_cause_query'].replace('<CAUSE>',aliases),compact):return guard('unsupported_format')
        if hit('profile_rate') and not cause_query and not hit('slice_rate_query'):return guard('unsupported_format')
        if not (aggregate_count or cause_query or hit('profile_rate')) and overview is None:return guard('unsupported_format')
    if names:return dict(guard='',message='',required=names,fallback=names)
    # An open-ended, clearly map-related question allows Solar to select a
    # supported tool semantically; plain offline fallback gives an overview.
    if hit('ambiguous'):return dict(guard='',message='',required=[],fallback=['profile','patterns'])
    return guard('unknown','질문 확인')

def is_occurrence_question(q):
    return bool(re.search(ROUTING['occurrence'], ''.join(q.split()).lower()))

def local(q,t='prop'):
    return route(q,t)['fallback']

def solar(messages):
    key=key_value('UPSTAGE_API_KEY')
    if not configured('UPSTAGE_API_KEY'):raise ValueError('No key')
    data=dict(model=key_value('SOLAR_MODEL') or 'solar-mini-4-5',temperature=0,messages=messages,max_tokens=512,response_format={'type':'json_object'})
    req=urllib.request.Request('https://api.upstage.ai/v1/chat/completions',data=json.dumps(data).encode(),
            headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=25) as response:
        return json.loads(json.load(response)['choices'][0]['message']['content'])

class PlanError(ValueError):
    pass

def plan(q,t,call,required=()):
    prompt=('질문에 답하기 위해 필요한 도구 이름만 중복 없이 JSON 객체의 tools 배열에 담는다. '
            '선택된 피해 유형은 화면 설정이다. 질문에서 요청하지 않은 도구를 추가하지 않는다. '
            '담당자에게 물어볼 내용이나 현장 점검 항목만 요청하면 {"tools":["check"]}로 답한다. '
            '피해 순위와 점검을 모두 요청하면 {"tools":["profile","check"]}로 답한다. '
            '인과·발생 확률·안전 판정은 하지 않는다. 사용 가능한 도구 '+json.dumps(TOOLS,ensure_ascii=False))
    messages=[dict(role='system',content=prompt),
              dict(role='user',content=json.dumps(dict(question=q,target=LABEL[t]),ensure_ascii=False))]
    response=call(messages)
    chosen=response.get('tools') if isinstance(response,dict) else None
    if not isinstance(chosen,list) or not 1<=len(chosen)<=4 or any(not isinstance(x,str) or x not in TOOLS for x in chosen) or len(set(chosen))!=len(chosen):raise PlanError('invalid_plan')
    # For explicit cues, reject irrelevant or omitted tools. Open-ended domain
    # questions may be interpreted semantically by the model.
    if required and set(required)!=set(chosen):raise PlanError('tool_mismatch')
    return chosen

def answer(attrs,t,q,call=None):
    if not isinstance(t,str) or t not in LABEL or not isinstance(q,str) or not 0<len(q.strip())<=250:raise ValueError('질문을 확인하세요.')
    decision=route(q,t,attrs)
    if decision['guard']:return dict(mode=decision['guard'],tools=[],lines=[decision['message']])
    if not profile(attrs):return dict(mode='보류',tools=[],lines=[lookup(attrs,t)['reason']])
    names=decision['fallback']
    mode='로컬 규칙'
    if call:
        stage='plan_request'
        try:
            selected=plan(q,t,call,required=decision['required'])
            stage='evidence_order'
            lines={f'{name}.{i}':text for name in selected for i,text in enumerate(question_evidence(attrs,t,name,q))}
            order=call([dict(role='system',content='모든 제공된 근거 ID를 누락하거나 중복하지 말고 질문에 중요한 순서대로 정렬한다. 입력 evidence의 키만 ids 배열에 넣어 JSON 객체로 반환한다. 새 문장이나 숫자를 추가하지 않는다.'),
                        dict(role='user',content=json.dumps(dict(question=q,evidence=lines),ensure_ascii=False))])['ids']
            if not isinstance(order,list) or len(order)!=len(lines) or any(not isinstance(i,str) or i not in lines for i in order) or set(order)!=set(lines):
                raise ValueError()
            # Cause rank numbers describe frequency order; a model may choose
            # where the group appears, but not shuffle its ranked members.
            ranked=[i for i in lines if i.startswith('similar.') and re.match(r'유사 화재 발화 요인 [0-9]+ ·',lines[i])]
            if len(ranked)>1:
                sorted_ranked=iter(sorted(ranked,key=lambda i:int(re.match(r'유사 화재 발화 요인 ([0-9]+)',lines[i])[1])))
                ordered=set(ranked)
                order=[next(sorted_ranked) if i in ordered else i for i in order]
            # Scope/premise clarifications must precede evidence, regardless of
            # the model's preferred presentation order.
            fixed=[i for i in lines if lines[i]==ROUTING['messages']['basement_check'] or lines[i].endswith(ROUTING['messages']['rank_why_note'])]
            order=fixed+[i for i in order if i not in fixed]
            return dict(mode='Solar · 근거 선택',tools=selected,lines=[lines[i] for i in order])
        except Exception as exc:
            reason=str(exc) if isinstance(exc,PlanError) and str(exc) in ('tool_mismatch','invalid_plan') else stage
            return dict(mode='Solar 응답 확인 실패 · 로컬 규칙',fallback_reason=reason,
                        tools=names,lines=[s for name in names for s in question_evidence(attrs,t,name,q)])
    return dict(mode=mode,tools=names,lines=[s for name in names for s in question_evidence(attrs,t,name,q)])
