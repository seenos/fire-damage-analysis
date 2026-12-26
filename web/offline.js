$('compare').onclick=()=>$('panel').showModal();
$('close').onclick=()=>$('panel').close();
function getValues([u,w,h]){
  const item=Number.isInteger(h)&&h>=1&&h<200&&snapshot.catalog[[u,w,h<=2?1:h<=5?3:6].join('|')];
  const empty={reason:u&&w&&Number.isInteger(h)&&h>=1&&h<200?'지원 분류 밖 또는 학습 화재 30건 미만 · 산정 보류':'속성 미확인 또는 학습 화재 30건 미만 · 산정 보류'};
  return item||{prop:empty,cas:empty};
}
async function api(path,data){
  if(path==='/info') return {local:!!snapshot.local,solar:false,live:false,evaluation:snapshot.evaluation};
  if(path.startsWith('/map/'))return snapshot[path.split('/')[2]].map(f=>({...f,values:getValues(f.attrs)}));
  if(path==='/custom')return getValues(data.attrs);
  const attrs=data.attrs||snapshot[data.source][data.id].attrs;
  const item=getValues(attrs)[data.target],q=data.question;
  const R=snapshot.routing,compact=q.replace(/\s/g,'').toLowerCase();
  const hit=k=>new RegExp(R[k]).test(compact);
  const guard=(k,mode='범위 안내')=>({mode,tools:[],lines:[R.messages[k]]});
  if(hit('individual_history')||(hit('history')&&!hit('aggregate_history')))return guard('history');
  const hasCheck=new RegExp(R.intents.check).test(compact);
  const intentText=hasCheck?compact.replace(new RegExp(R.check_rank_context),''):compact;
  let tools=Object.entries(R.intents).filter(([k,r])=>new RegExp(r).test(intentText)).map(([k])=>k);
  const checkOnly=tools.length===1&&tools[0]==='check';
  const scopeText=checkOnly?compact.replace(new RegExp(R.prevention_goal,'g'),''):compact;
  if(new RegExp(R.occurrence).test(scopeText))return guard('occurrence');
  if(new RegExp(R.causal).test(scopeText)||hit('individual_cas_probability')||(!checkOnly&&hit('rank_safety_implication')))return guard('causal');
  if(!checkOnly){
    if(hit('cas_subtype')&&tools.some(n=>['profile','patterns','similar'].includes(n)))return guard('cas_subtype');
    if(hit('prop')&&hit('cas'))return guard('target_both');
    if((data.target==='prop'&&hit('cas'))||(data.target==='cas'&&hit('prop')))return guard('target_other');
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
  if(mismatch||Array.from(compact.matchAll(new RegExp(R.floor_pattern,'g'))).some(m=>Number(m[1])!==attrs[2]))return guard('mismatch');
  if(!tools.length){if(hit('ambiguous'))tools=['profile','patterns'];else return guard('unknown','질문 확인');}
  if(item.reason)return {mode:'보류',tools:[],lines:[item.reason]};
  return {mode:'오프라인 규칙',tools,lines:tools.flatMap(k=>item.answers[k].map(line=>line.replace(/지상 \d+층/,'지상 '+attrs[2]+'층')))};
}
