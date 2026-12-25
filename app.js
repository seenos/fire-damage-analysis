'use strict';
const $=id=>document.getElementById(id);
const put=(el,tag,content,cls='')=>{
  const n=document.createElement(tag);n.textContent=content;n.className=cls;el.append(n);return n;
};
const fmt=n=>n.toLocaleString('ko-KR');
const pct=n=>(100*n).toFixed(2)+'%';
let state,rows=[],target='prop',chosen=0,custom=null,version=0,source='demo';
let view=[-270,-270,540,540],drag=null;
const update=()=>$('map').setAttribute('viewBox',view.join(' '));
function zoom(f){
  const w=view[2],next=Math.min(750,Math.max(48,w*f));
  view=[view[0]+(w-next)/2,view[1]+(w-next)/2,next,next];update();
}
$('plus').onclick=()=>zoom(.66);$('minus').onclick=()=>zoom(1.5);
$('reset').onclick=()=>{view=source==='demo'?[-237,-202,474,474]:[-270,-270,540,540];update()};
const map=$('map');
map.onpointerdown=e=>{drag=[e.clientX,e.clientY,...view];map.setPointerCapture(e.pointerId);drag.id=e.target.dataset.id};
map.onpointermove=e=>{
  if(!drag)return;
  const k=view[2]/Math.min(map.clientWidth,map.clientHeight);
  view[0]=drag[2]+k*(drag[0]-e.clientX);view[1]=drag[3]+k*(drag[1]-e.clientY);update()
};
map.onpointercancel=()=>drag=null;
map.onpointerup=e=>{
  if(drag&&drag.id!==undefined&&Math.hypot(e.clientX-drag[0],e.clientY-drag[1])<6)select(+drag.id);
  drag=null;
};
function color(v){return v==null?'#b9c1c4':['#a5d9d1','#499e99','#1a6270','#eea04c','#bd472e'][Math.min(4,Math.floor(v/20))]}
function draw(){
  map.replaceChildren();
  rows.forEach((f,i)=>{
    const path=document.createElementNS(map.namespaceURI,'path');
    path.dataset.id=i;path.setAttribute('tabindex','0');path.setAttribute('role','button');
    path.setAttribute('aria-label',(i+1)+'동 '+(f.attrs[0]||'미확인'));
    path.setAttribute('fill-rule','evenodd');
    path.setAttribute('d',f.rings.map(r=>'M'+r.map(p=>p.join(',')).join('L')+'Z').join(' '));
    path.setAttribute('fill',color(f.values[target].rank));
    path.onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();select(i)}};
    map.append(path);
  });
  const n=rows.filter(x=>x.values[target].rank!=null).length;
  $('coverage').textContent=(source==='demo'?'건물 위치·속성은 가상이며 통계는 소방청 자료입니다.':'AL_D010 건물 도형 · 500m 구역 · 분류 매핑은 연구용입니다.')+' '+rows.length+'동 중 '+n+'동 산정 · '+(rows.length-n)+'동 보류';
  metrics();render();
}
function select(i){chosen=i;custom=null;render()}
function render(){
  version++;$('answer').replaceChildren();
  Array.from(map.children).forEach((p,i)=>p.classList.toggle('active',!custom&&chosen===i));
  const item=custom||rows[chosen];if(!item)return;
  const [u,w,h]=item.attrs,x=item.values[target];
  $('tag').textContent=custom?'직접 입력 · 가정한 조건':(source==='demo'?'가상 건물':'로컬 지도')+' / '+String(chosen+1).padStart(2,'0');
  $('title').textContent=u||'용도 미확인';$('attr').textContent=(w||'구조 미확인')+' · '+(h?'지상 '+h+'층':'층수 미확인');
  $('rank').textContent=x.reason?'산정 보류':(target==='prop'?'재산':'인명')+'피해 '+x.rank.toFixed(1)+'백분위';
  $('desc').textContent=x.reason||('같은 조건의 학습 화재 '+fmt(x.n)+'건 중 '+(target==='prop'?'대형 재산피해 ':'인명피해 ')+fmt(x.hits)+'건 · 2020–2023');
  const rules=$('rules');rules.replaceChildren();
  if(!x.rules?.length) put(rules,'p',x.reason?'정보가 충분하지 않습니다.':'재검정과 연도별 방향 기준을 충족한 조합이 없습니다. 저위험을 뜻하지 않습니다.');
  for(const r of x.rules||[]){
    const card=put(rules,'div','','rule');put(card,'b',r.a+' × '+r.b);
    const max=Math.max(...r.groups.map(([n,h])=>h/n));
    r.groups.forEach(([n,h],j)=>{
      const row=put(card,'div','','bar');put(row,'span',['두 조건',r.a+'만',r.b+'만'][j]);
      put(row,'i','').style.width=(100*h/n/max)+'%';put(row,'span',pct(h/n));
      row.title=fmt(h)+' / '+fmt(n)+'건';
    });
    put(card,'p','2024–2025 · 두 조건 '+fmt(r.groups[0][1])+' / '+fmt(r.groups[0][0])+'건 · '+r.id,'note')
  }
  const cases=$('cases');cases.replaceChildren();
  put(cases,'div','2020–2025년 유사 피해 사례 예시 · 같은 사례가 여러 조건에 나타날 수 있습니다.','note');
  for(const r of x.similar||[])put(cases,'p','Jaccard '+r.similarity.toFixed(3)+' · '+r.cause+' · 인명피해 '+(r.casualty?'있음':'없음')+' / '+r.common.map(i=>i.split(':')[1]).join(' · '));
  if(x.reason)put(cases,'p','사례 조회를 보류합니다.');
}
function metrics(){
  const d=state.evaluation,e=d[target].eligible;
  $('metrics').replaceChildren();
  for(const [k,label] of [['single','단일 특성 회귀'],['pairs','복합 특성 회귀'],['cart','CART']]){
    const el=put($('metrics'),'div',label+(k===(target==='prop'?'pairs':'single')?' · 채택':''));
    put(el,'strong','AUC '+e[k].auc.toFixed(4));put(el,'span','상위 10% 중 피해 '+pct(e[k]['10']));
  }
  $('explain').textContent='평가 화재 '+fmt(d.total)+'건 중 '+fmt(d.available)+'건('+pct(d.available/d.total)+')을 산정했습니다. 네 속성이 모두 분류되고 같은 조건의 학습 사례가 30건 이상일 때만 표시합니다. 상위 10% 선별 성능의 개선은 확인되지 않았습니다.';
}
async function api(path,data){
  const r=await fetch(path,data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{});
  if(!r.ok)throw Error('요청을 처리하지 못했습니다.');return r.json()
}
async function load(){
  const next=$('source').value; const data=await api('/map/'+next);
  if(next!==$('source').value)return;
  source=next;rows=data;chosen=Math.max(0,rows.findIndex(r=>r.values.prop.rank!=null));custom=null;$('reset').click();draw()
}
$('source').onchange=load;
for(const t of ['prop','cas'])$(t).onclick=()=>{
  target=t;for(const id of ['prop','cas'])$(id).setAttribute('aria-pressed',String(t===id));draw()
};
$('custom').onsubmit=async e=>{
  e.preventDefault();const attrs=[$('use').value,$('wall').value,+$('height').value];
  const values=await api('/custom',{attrs});custom={attrs,values};render();
};
$('chips').onclick=e=>{if(e.target.tagName==='BUTTON'){$('q').value=e.target.textContent;$('chat').requestSubmit()}};
$('chat').onsubmit=async e=>{
  e.preventDefault();const ticket=++version;
  $('answer').textContent='근거를 확인하고 있습니다…';
  try{
    const result=await api('/ask',{source:custom?'custom':source,id:chosen,attrs:custom?.attrs,target,question:$('q').value,solar:$('solar').checked});
    if(ticket!==version)return;
    $('answer').textContent=result.mode+' · '+result.tools.join(' / ');
    result.lines.forEach(line=>put($('answer'),'p',line));
  }catch(err){if(ticket===version)$('answer').textContent=err.message}
};
api('/info').then(s=>{
  state=s;
  if(s.local){$('source').add(new Option('전북 건물 도형 · 로컬','local'));$('source').value='local'}
  $('solar').disabled=!s.solar;$('status').textContent=s.solar?'· 선택 시 질문과 분석 근거를 Upstage로 전송합니다.':'· 키 미설정, 로컬 규칙으로 답합니다.';
  return load()
}).catch(e=>$('title').textContent=e.message);
