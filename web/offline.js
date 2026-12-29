$('compare').onclick=()=>$('panel').showModal();
$('close').onclick=()=>$('panel').close();
function getValues([u,w,h]){
  const item=Number.isInteger(h)&&h>=1&&h<200&&snapshot.catalog[[u,w,h<=2?1:h<=5?3:6].join('|')];
  const empty={reason:u&&w&&Number.isInteger(h)&&h>=1&&h<200?'지원 분류 밖 또는 학습 화재 30건 미만 · 산정 보류':'속성 미확인 또는 학습 화재 30건 미만 · 산정 보류'};
  return item||{prop:empty,cas:empty};
}
async function api(path,data){
  if(path==='/info') return {local:!!snapshot.local,solar:false,live:false,evaluation:snapshot.evaluation,gisScope:snapshot.gisScope};
  if(path.startsWith('/map/'))return snapshot[path.split('/')[2]].map(f=>({...f,values:getValues(f.attrs)}));
  const validAttrs=a=>Array.isArray(a)&&a.length===3&&typeof a[0]==='string'&&typeof a[1]==='string';
  const invalid=()=>{throw Error('입력값을 확인해 주세요.')};
  if(path==='/custom'){if(!validAttrs(data?.attrs))invalid();return getValues(data.attrs);}
  if(path!=='/ask'||!data||!['prop','cas'].includes(data.target)||typeof data.question!=='string')invalid();
  // Match Python str.strip/split (including control separators, not BOM).
  const whitespace=/[\u0009-\u000d\u001c-\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]/g;
  const q=data.question,trimmed=q.replace(/^[\u0009-\u000d\u001c-\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+|[\u0009-\u000d\u001c-\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+$/g,'');
  if(!trimmed||[...trimmed].length>250)invalid();
  if(!['demo','local','custom'].includes(data.source))invalid();
  const attrs=data.source==='custom'?data.attrs:Number.isInteger(data.id)?snapshot[data.source]?.[data.id]?.attrs:null;
  if(!validAttrs(attrs))invalid();
  const item=getValues(attrs)[data.target];
  const R=snapshot.routing,compact=q.replace(whitespace,'').toLowerCase();
  const hit=k=>new RegExp(R[k]).test(compact);
  const guard=(k,mode='범위 안내')=>({mode,tools:[],lines:[R.messages[k]]});
  let causeText=compact;
  const causes=[];
  const aliases=Object.entries(R.cause_aliases).flatMap(([cause,terms])=>terms.map(alias=>[alias,cause])).sort((a,b)=>b[0].length-a[0].length||(a[0]<b[0]?-1:a[0]>b[0]?1:0));
  for(const [alias,cause] of aliases)if(causeText.includes(alias)){
    if(!causes.includes(cause))causes.push(cause);
    causeText=causeText.split(alias).join(' ');
  }
  const aggregateCount=hit('aggregate_count');
  if(hit('individual_stats'))return guard('individual_stats');
  if(hit('cas_severity'))return guard('cas_severity');
  if(aggregateCount&&(hit('unsupported_filter')||hit('basement_pattern')))return guard('unsupported_filter');
  const individualCount=hit('individual_count')&&!(aggregateCount&&hit('slice_count_query'));
  if(hit('individual_history')||individualCount||(hit('history_count')&&!aggregateCount)||(hit('history')&&!hit('aggregate_history')&&!aggregateCount))return guard('history');
  const hasCheck=new RegExp(R.intents.check).test(compact);
  const intentText=hasCheck?compact.replace(new RegExp(R.check_rank_context),''):compact;
  let tools=Object.entries(R.intents).filter(([k,r])=>new RegExp(r).test(intentText)).map(([k])=>k);
  const causeQuery=causes.length>0&&hit('cause_measure');
  if(causeQuery){
    if(!hit('explicit_patterns'))tools=tools.filter(n=>n!=='patterns');
    if(!tools.includes('similar'))tools.push('similar');
  }
  if(aggregateCount&&!causeQuery)tools=['similar'];
  if(hit('profile_rate')&&!causeQuery){
    if(!hit('explicit_patterns'))tools=tools.filter(n=>n!=='patterns');
    if(!tools.includes('profile'))tools.unshift('profile');
  }
  if(hit('conditional_severity')&&!tools.includes('profile'))tools.unshift('profile');
  function overviewTools(){
      const escape=s=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
      const attr='(?:'+R.attribute_aliases.flatMap(g=>Object.entries(g).flatMap(([k,v])=>[k,...v])).sort((a,b)=>b.length-a.length||(a<b?-1:a>b?1:0)).map(escape).join('|')+')';
      if(/^(?:정보가없는경우|층수가잘못된건물|등록되지않은용도|빈특성)/.test(compact)&&!item.reason)return null;
      const number=compact.match(new RegExp(R.rank_meaning_number));
      if(number&&item.rank!==Number(number[1]))return null;
      const body=compact.replace(/[?？.!！]+$/,'');
      const matched=R.overview_queries.find(([p])=>new RegExp('^(?:'+p.split('<ATTR>').join(attr).split('<END>').join(R.overview_end).split('<NUMBER>').join('[0-9]+(?:\\.[0-9]+)?')+')$').test(body));
      return matched?matched[1].slice():null;
  }
  const overview=!(aggregateCount||causeQuery||hit('profile_rate'))?overviewTools():null;
  if(overview!==null)tools=overview;
  const checkOnly=tools.length===1&&tools[0]==='check'&&!(hit('cas_specific')&&hit('cas_specific_measure'));
  let scopeText=checkOnly?compact.replace(new RegExp(R.prevention_goal,'g'),''):compact;
  if(hit('conditional_severity'))scopeText=scopeText.replace(new RegExp(R.conditional_severity,'g'),'');
  if(hit('conditional_probability'))return guard('conditional_probability');
  if(new RegExp(R.occurrence).test(scopeText))return guard('occurrence');
  if(new RegExp(R.causal).test(scopeText)||hit('individual_cas_probability')||(!checkOnly&&hit('rank_safety_implication')))return guard('causal');
  if(checkOnly){
    if(hit('check_target_prop')&&hit('check_target_cas'))return guard('target_both');
    if((data.target==='prop'&&hit('check_target_cas'))||(data.target==='cas'&&hit('check_target_prop')))return guard('target_other');
  }
  if(!checkOnly){
    if(hit('cause_subcategory')&&(hit('cause_measure')||tools.includes('similar')))return guard('cause_subcategory');
    if((hit('unsupported_filter')||hit('basement_pattern'))&&tools.some(n=>['profile','patterns','similar'].includes(n)))return guard('unsupported_filter');
    if(hit('cas_subtype')&&tools.some(n=>['profile','patterns','similar'].includes(n)))return guard('cas_subtype');
    if(hit('prop')&&hit('cas'))return guard('target_both');
    if((data.target==='prop'&&hit('cas'))||(data.target==='cas'&&hit('prop')))return guard('target_other');
    if(data.target==='cas'&&hit('cas_generic_severity'))return guard('cas_severity');
    if(data.target==='cas'&&hit('cas_specific')&&(hit('cas_specific_measure')||tools.some(n=>['profile','patterns','similar'].includes(n)))){
      const rest=compact.replace(new RegExp(R.cas_combined,'g'),'');
      if(!hit('cas_combined')||hit('cas_separate')||new RegExp(R.cas_specific).test(rest))return guard('cas_subtype');
    }
  }
  if(hit('counterfactual'))return guard('counterfactual');
  if(hit('unknown_domain'))return guard('unknown','질문 확인');
  const mismatch=R.attribute_aliases.some((groups,i)=>{
    let remaining=compact;
    for(const [label,aliases] of Object.entries(groups))for(const term of [label,...aliases]){
      if(!remaining.includes(term))continue;
      if(attrs[i]!==label)return true;
      remaining=remaining.split(term).join(' ');
    }
    return false;
  });
  const groundText=compact.replace(new RegExp(R.basement_pattern,'g'),'');
  if(hit('decimal_floor')||new RegExp(R.leading_decimal_floor).test(q)||mismatch||Array.from(groundText.matchAll(new RegExp(R.floor_pattern,'g'))).some(m=>Number(m[1])!==attrs[2]))return guard('mismatch');
  if(checkOnly&&hit('basement_pattern')&&new RegExp(R.floor_pattern).test(groundText.replace(new RegExp(R.explicit_ground_pattern,'g'),'')))return guard('basement_ambiguous');
  const quantitative=!checkOnly&&(tools.some(n=>['profile','patterns','similar'].includes(n))||overview!==null||hit('ambiguous')||((hit('cas')||hit('prop'))&&hit('cause_measure')));
  if(quantitative){
    if((hit('unsupported_filter')||hit('basement_pattern')))return guard('unsupported_filter');
    if(data.target==='prop'&&(hit('prop_any_damage')||(hit('prop_unqualified')&&(hit('profile_rate')||aggregateCount||tools.includes('similar')))))return guard('prop_any_damage');
    if(hit('slice_clause')&&!causeQuery&&!hit('profile_rate'))return guard('unsupported_filter');
    if(aggregateCount&&!causeQuery&&!hit('slice_count_query'))return guard('unsupported_format');
    if(causeQuery){
      const escaped=aliases.map(([a])=>a.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'));
      const pattern=R.slice_cause_query.split('<CAUSE>').join('(?:'+escaped.join('|')+')');
      if(!(new RegExp(pattern)).test(compact))return guard('unsupported_format');
    }
    if(hit('profile_rate')&&!causeQuery&&!hit('slice_rate_query'))return guard('unsupported_format');
    if(!aggregateCount&&!causeQuery&&!hit('profile_rate')){
      if(overview===null)return guard('unsupported_format');
    }

  }
  if(!tools.length){if(hit('ambiguous'))tools=['profile','patterns'];else return guard('unknown','질문 확인');}
  if(item.reason)return {mode:'보류',tools:[],lines:[item.reason]};
  const evidence=k=>{
    const lines=item.answers[k];
    if(k==='check'&&hit('basement_pattern'))return [R.messages.basement_check,...lines];
    const direction=k==='profile'&&compact.match(new RegExp(R.rank_why));
    if(direction){
      const rank=item.rank;
      let text='현재 상대 순위는 '+rank.toFixed(1)+'백분위입니다.';
      if(rank>=60||rank<40){
        text+=' 50백분위보다 '+(rank>50?'높습니다':'낮습니다')+'.';
        if((direction[1]==='높'&&rank<50)||(direction[1]==='낮'&&rank>50))text+=' 질문의 '+(direction[1]==='높'?'높다':'낮다')+'는 전제와 다릅니다.';
      }else text+=' 40 이상 60 미만의 중간 백분위 구간이므로 높거나 낮다고 단정할 수 없습니다.';
      return [text+' '+R.messages.rank_why_note,...lines];
    }
    if(k==='profile'&&hit('profile_rate')){
      const label=data.target==='prop'?'대형 재산피해':'인명피해';
      const scope=item.supplement?' 별도 확장 모형의 관측 통계입니다.':'';
      const observed=['같은 특성의 2020–2023년 학습 화재 '+item.n.toLocaleString('ko-KR')+'건 중 '+label+' '+item.hits.toLocaleString('ko-KR')+'건 ('+(100*item.hits/item.n).toFixed(2)+'%)입니다.'+scope+' 이미 발생한 전국 화재 기록의 관측 비율이며 이 건물의 실제 이력, 새 화재 발생 확률, 피해 확률 예측은 아닙니다.'];
      return /순위|점수|백분위|몇등/.test(compact)?[...lines,...observed]:observed;
    }
    if(k!=='similar'||!item.similar?.length)return lines;
    if(aggregateCount&&!causes.length){
      const r=item.similar[0],label=data.target==='prop'?'대형 재산피해':'인명피해';
      return ['2020–2025년 선택 피해 유형('+label+')의 최고 Jaccard '+r.similarity.toFixed(3)+' 유사 화재는 전체 '+r.denominator.toLocaleString('ko-KR')+'건입니다. 모든 과거 화재 건수나 이 건물의 실제 화재 이력이 아닙니다.'+(r.denominator<30?' 표본 주의: 전체 사례가 30건 미만으로 대표성이 검증되지 않았습니다.':'')];
    }
    if(!causeQuery)return lines;
    return causes.map(cause=>{
      const ix=item.similar.findIndex(r=>r.cause===cause);
      return ix<0?cause+': 선택 피해 유형의 최고 유사도 층 발화 요인 빈도 상위 3개에 표시되지 않습니다. 저장된 자료로 정확한 건수·비율은 확인할 수 없으며 0건이라는 뜻이 아닙니다.':lines[ix]+' 발화 요인 빈도 상위 3개 안의 값입니다.';
    });
  };
  return {mode:'오프라인 규칙',tools,lines:tools.flatMap(k=>evidence(k).map(line=>line.replace(/지상 \d+층/,'지상 '+attrs[2]+'층')))};
}
