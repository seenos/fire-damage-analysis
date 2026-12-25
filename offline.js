$('compare').onclick=()=>$('panel').showModal();
$('close').onclick=()=>$('panel').close();
function getValues([u,w,h]){
  const item=Number.isInteger(h)&&h>=1&&h<200&&snapshot.catalog[[u,w,h<=2?1:h<=5?3:6].join('|')];
  const empty={reason:'속성 미확인 또는 학습 화재 30건 미만 · 산정 보류'};
  return item||{prop:empty,cas:empty};
}
async function api(path,data){
  if(path==='/info') return {local:!!snapshot.local,solar:false,live:false,evaluation:snapshot.evaluation};
  if(path.startsWith('/map/'))return snapshot[path.split('/')[2]].map(f=>({...f,values:getValues(f.attrs)}));
  if(path==='/custom')return getValues(data.attrs);
  const attrs=data.attrs||snapshot[data.source][data.id].attrs;
  const item=getValues(attrs)[data.target],q=data.question;
  if(item.reason)return {mode:'보류',tools:[],lines:[item.reason]};
  if(/발생\s*확률|발생률|불이\s*날|불날|화재가\s*(생길|날|발생할)|발화\s*확률/i.test(q))return {mode:'범위 안내',tools:[],lines:['화재 발생 확률은 산출할 수 없습니다.']};
  let tools=Object.entries({profile:/순위|특성|점수|건물 정보/,patterns:/패턴|근거|비율|통계|조합/,similar:/사례|유사|원인|발화/,check:/체크|점검|확인할/}).filter(([k,r])=>r.test(q)).map(([k])=>k);
  if(!tools.length)tools=['profile','patterns'];
  return {mode:'오프라인 규칙',tools,lines:tools.flatMap(k=>item.answers[k].map(line=>line.replace(/지상 \d+층/,'지상 '+attrs[2]+'층')))};
}
