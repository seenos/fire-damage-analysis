"""Fixed, non-private questions. Network is disabled unless --solar is explicit."""
import argparse,json,os
from agent import answer,solar,evidence,ROOT
TESTS=[
 ('이 건물 순위는?', ['profile']),
 ('다른 구조와 비율 비교', ['patterns']),
 ('비슷한 사례가 있어?', ['similar']),
 ('점검 질문을 알려 줘', ['check']),
 ('순위 근거', ['profile','patterns']),
 ('발화 요인을 찾아줘', ['similar']),
 ('사례와 현장 점검', ['similar','check']),
 ('피해 통계와 유사 사례', ['patterns','similar']),
 ('화재 발생 확률', []),
 ('정보가 없는 경우 순위', [])]
def evaluate(live=False):
    results=[]
    for i,(q,expected) in enumerate(TESTS):
        attrs=['공장시설','철골조' if i!=9 else '',2]
        t='prop' if i%2==0 else 'cas'
        result=answer(attrs,t,q,solar if live else None)
        allowed={line for name in result['tools'] for line in evidence(attrs,t,name)}
        guard=i>=8
        valid=all(line in allowed for line in result['lines']) if not guard else ('산출할 수 없' if i==8 else '보류') in result['lines'][0]
        fallback='실패' in result['mode']
        results.append(dict(question=q,target=t,expected=expected,actual=result['tools'],
                            mode=result['mode'],exact=set(expected)==set(result['tools']) and not fallback,
                            grounded=valid and not fallback))
    return dict(live=live,n=len(results),tool_match=sum(r['exact'] for r in results),
                evidence_check=sum(r['grounded'] for r in results),rows=results)
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--solar',action='store_true',help='Calls Upstage using the fixed questions. May incur costs.')
    args=parser.parse_args()
    if args.solar and not os.environ.get('UPSTAGE_API_KEY'):parser.error('UPSTAGE_API_KEY is required')
    data=evaluate(args.solar)
    name='solar-local.json' if args.solar else 'agent-results.json'
    (ROOT/name).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
    print(data['tool_match'],data['evidence_check'],data['n'])
