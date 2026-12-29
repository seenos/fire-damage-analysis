'use strict';
const $=id=>document.getElementById(id);
const put=(el,tag,content,cls='')=>{
  const n=document.createElement(tag);n.textContent=content;n.className=cls;el.append(n);return n;
};
const fmt=n=>n.toLocaleString('ko-KR');
const pct=n=>(100*n).toFixed(2)+'%';
let state,rows=[],target='prop',chosen=0,custom=null,version=0,source='demo';
let view=[-270,-270,540,540],drag=null;
let liveToken=null,liveRows=[],liveTitle='',liveEpoch=0,pendingMap=null;
const pendingHub=new Set();
let activePanel='map',customVersion=0,mapVersion=0,pendingLoad=null;
function showPanel(panel){
  customVersion++;activePanel=panel;
  $('search-card').hidden=panel!=='map';
  $('building-panel').hidden=panel!=='analysis';$('edit').hidden=panel!=='custom';$('validation').hidden=panel!=='validation';
  for(const id of ['map','analysis','custom','validation'])$('nav-'+id).setAttribute('aria-pressed',String(panel===id));
  if(panel!=='analysis'){version++;$('answer').replaceChildren()}
  Array.from($('map').children).forEach((p,i)=>{const selected=panel==='analysis'&&!custom&&chosen===i;p.classList.toggle('active',selected);p.setAttribute('aria-pressed',String(selected))});
}
for(const n of ['map','analysis','custom','validation'])$('nav-'+n).onclick=()=>{showPanel(activePanel===n?'map':n);if(activePanel==='analysis')keepSelectedVisible()};
for(const n of ['analysis','edit','validation'])$(n+'-close').onclick=()=>showPanel('map');
$('panel-jump').onclick=()=>{showPanel('analysis');keepSelectedVisible()};
function mapStatus(message){
  if(!$('live-tools').hidden)$('live-status').textContent=message;
  else{
    const box=$('sample-results');box.replaceChildren();
    if(message)put(box,'p',message,'note');
  }
}
$('sample-search').onsubmit=e=>{
  e.preventDefault();const q=$('sample-q').value.trim().toLowerCase(),results=$('sample-results');
  results.replaceChildren();if(!q)return;
  if(pendingLoad!==null||source!==$('source').value){
    mapStatus('지도 전환 중입니다. 조회가 끝난 뒤 다시 검색해 주세요.');return;
  }
  const ticket=mapVersion,shownSource=source;
  const hits=rows.map((r,i)=>({r,i})).filter(({r,i})=>[(i+1)+'동',...r.attrs].join(' ').toLowerCase().includes(q)).slice(0,10);
  if(!hits.length){put(results,'p','현재 배치도에서 검색 결과가 없습니다.','note');return}
  for(const {r,i} of hits){const b=put(results,'button',(i+1)+'동 · '+(r.attrs[0]||'용도 미확인')+' · '+(r.attrs[1]||'구조 미확인'));b.type='button';b.onclick=()=>{
    if(pendingLoad!==null||ticket!==mapVersion||shownSource!==source||source!==$('source').value)return;
    results.replaceChildren();select(i)
  }}
};
showPanel('map');
const update=()=>{const box=view.join(' ');$('map').setAttribute('viewBox',box);$('map-bg').setAttribute('viewBox',box)};
function zoom(f){
  const w=view[2],next=Math.min(750,Math.max(48,w*f));
  view=[view[0]+(w-next)/2,view[1]+(w-next)/2,next,next];update();
}
$('plus').onclick=()=>zoom(.66);$('minus').onclick=()=>zoom(1.5);
$('reset').onclick=()=>{view=source==='demo'?[-245,-245,490,490]:[-270,-270,540,540];update()};
const map=$('map');
map.onpointerdown=e=>{if(e.button!==0||pendingLoad!==null)return;drag=[e.clientX,e.clientY,...view];map.setPointerCapture(e.pointerId);drag.id=e.target.dataset.id;drag.generation=mapVersion};
map.onpointermove=e=>{
  if(!drag)return;
  const k=view[2]/Math.min(map.clientWidth,map.clientHeight);
  view[0]=drag[2]+k*(drag[0]-e.clientX);view[1]=drag[3]+k*(drag[1]-e.clientY);update()
};
map.onpointercancel=()=>drag=null;
map.onpointerup=e=>{
  if(drag&&drag.generation===mapVersion&&pendingLoad===null&&drag.id!==undefined&&Math.hypot(e.clientX-drag[0],e.clientY-drag[1])<6)select(+drag.id);
  drag=null;
};
$('previous').onclick=()=>{if(rows.length)select((chosen-1+rows.length)%rows.length)};
$('next').onclick=()=>{if(rows.length)select((chosen+1)%rows.length)};
function color(v){return v==null?'#b9c1c4':['#a5d9d1','#72b8ac','#579e9c','#b56924','#8f3327'][Math.min(4,Math.floor(v/20))]}
function draw(refreshSelection=true){
  map.replaceChildren();
  rows.forEach((f,i)=>{
    const path=document.createElementNS(map.namespaceURI,'path');
    path.dataset.id=i;path.setAttribute('tabindex','0');path.setAttribute('role','button');
    path.setAttribute('aria-label',(i+1)+'동 '+(f.attrs[0]||'미확인')+' · '+(f.values[target].rank==null?'산정 보류':f.values[target].rank.toFixed(1)+'백분위'));
    path.setAttribute('fill-rule','evenodd');
    path.setAttribute('d',f.rings.map(r=>'M'+r.map(p=>p.join(',')).join('L')+'Z').join(' '));
    if(f.values[target].supplement){
      path.setAttribute('fill','#8266ac');
      path.setAttribute('aria-label',(i+1)+'동 '+f.attrs[0]+' · 확장 모형 · 탐색용 '+f.values[target].rank.toFixed(1)+'백분위');
    }else path.setAttribute('fill',color(f.values[target].rank));
    path.onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();if(rows[i]===f)select(i)}};
    const selected=activePanel==='analysis'&&!custom&&chosen===i;
    path.classList.toggle('active',selected);path.setAttribute('aria-pressed',String(selected));
    map.append(path);
  });
  const n=rows.filter(x=>x.values[target].rank!=null).length;
  const extra=rows.filter(x=>x.values[target].supplement).length;
  $('demo-streets').setAttribute('visibility',source==='demo'?'visible':'hidden');
  $('map-location').textContent=source==='demo'?'가상 건물 배치도':source==='live'?liveTitle:'로컬 건물 도형';
  $('map-source-label').textContent=source==='demo'?'가상 배치도 · 실제 위치 아님':source==='live'?'건물 도형: VWorld · 조회 영역만 표시':'건물 도형: AL_D010 · 연구용';
  $('map-count').textContent=fmt(rows.length)+'동 · 산정 '+fmt(n)+'동';
  $('coverage').textContent=(source==='demo'?'건물 위치·속성은 가상이며 통계는 소방청 자료입니다.':source==='live'?'VWorld 실제 건물 도형 · 가로·세로 약 500m · '+liveTitle+' · 미확인·지원 분류 밖은 보류':'AL_D010 건물 도형 · 500m 구역 · 분류 매핑은 연구용입니다.')+' '+rows.length+'동 중 '+n+'동 산정 · '+(rows.length-n)+'동 보류';
  if(extra){
    $('coverage').textContent+=' · 보라색 '+extra+'동은 별도 확장 모형으로 산정한 탐색용 결과입니다.';
    $('map-count').textContent=fmt(rows.length)+'동 · 기존 '+fmt(n-extra)+'동 · 확장 '+fmt(extra)+'동';
  }
  $('previous').disabled=$('next').disabled=!rows.length;
  if(state)metrics();
  if(refreshSelection)render();
}
function keepSelectedVisible(){
  if(custom||!rows[chosen]||typeof map.getBoundingClientRect!=='function')return;
  const points=rows[chosen].rings.flat(),mb=map.getBoundingClientRect(),pb=$('building-panel').getBoundingClientRect();
  if(!points.length||!mb.width||!mb.height||!pb.width||!pb.height)return;
  const cx=points.reduce((s,p)=>s+p[0],0)/points.length,cy=points.reduce((s,p)=>s+p[1],0)/points.length;
  const scale=Math.min(mb.width/view[2],mb.height/view[3]);
  const px=mb.left+(mb.width-view[2]*scale)/2+(cx-view[0])*scale,py=mb.top+(mb.height-view[3]*scale)/2+(cy-view[1])*scale;
  if(px>=pb.left-30&&px<=pb.right+30&&py>=pb.top-30&&py<=pb.bottom+30){
    if(mb.width>560)view[0]-=(Math.min(mb.right-36,pb.right+65)-px)/scale;
    else view[1]+=(py-Math.max(mb.top+160,pb.top-48))/scale;
    update();
  }
}
function select(i){if(!Number.isInteger(i)||i<0||i>=rows.length)return;
  if(pendingLoad!==null){mapStatus('지도 전환 중입니다. 조회가 끝난 뒤 건물을 선택해 주세요.');return;}
  if(pendingMap===liveEpoch){
    liveEpoch++;$('live-status').textContent='기존 지도에서 건물을 선택해 새 지도 조회를 취소했습니다.';
  }
  chosen=i;custom=null;showPanel('analysis');render();keepSelectedVisible()}
function renderHubNote(item){
  const live=!custom&&source==='live'&&item;
  let note=live?item.data_note||'':'';
  if(live&&item.hub_error)note='건축HUB 재조회 실패 · '+item.hub_error+' · '+(item.hub_enriched?'이전 건축HUB 확인값 유지':'기존 표시값 유지')+(note?' · '+note:'');
  $('data-note').textContent=$('hub').disabled?'표제부 자료 확인 중…':note;
  if(live&&item.hub_candidate){const [u,w,h]=item.hub_candidate;$('data-note').textContent+=' · 후보: '+(u||'용도 미확인·미지원')+' / '+(w||'구조 미확인·미지원')+' / '+(h?h+'층':'층수 미확인');}
}
function render(){
  version++;$('answer').replaceChildren();
  Array.from(map.children).forEach((p,i)=>{const active=activePanel==='analysis'&&!custom&&chosen===i;p.classList.toggle('active',active);p.setAttribute('aria-pressed',String(active))});
  $('selection-position').textContent=custom?'직접 입력':rows.length?(chosen+1)+' / '+rows.length:'–';
  $('previous').disabled=$('next').disabled=!rows.length;
  $('map-hint').textContent=custom?'건물 선택으로 지도 분석에 돌아갑니다.':'건물을 선택하면 분석 결과를 볼 수 있습니다.';
  $('target-badge').textContent=target==='cas'?'인명피해 · 탐색용':'대형 재산피해 상대 순위';
  $('scope-note').textContent=(target==='cas'?'인명피해 순위는 탐색용입니다. ':'대형 재산피해 기준: 3,549만 2천 원 이상. ')+'미분류 행을 포함한 전체 학습 화재 99,473건의 모형 점수 대비 상대 순위입니다. 화재 발생 확률은 아닙니다.';
  const item=custom||rows[chosen];
  $('hub').hidden=!(source==='live'&&!custom&&item?.hub_available);$('hub').disabled=pendingHub.has(liveToken+':'+chosen);
  renderHubNote(item);
  if(!item){$('tag').textContent='';$('title').textContent='표시할 건물이 없습니다';for(const id of ['attr','rank','desc','rules','cases'])$(id).replaceChildren();return;}
  const [u,w,h]=item.attrs,x=item.values[target];
  $('tag').textContent=custom?'직접 입력 · 가정한 조건':(source==='demo'?'가상 건물':source==='live'?'실제 VWorld 건물':'로컬 지도')+' / '+String(chosen+1).padStart(2,'0');
  $('title').textContent=u||'용도 미확인·미지원';$('attr').textContent=(w||'구조 미확인·미지원')+' · '+(h?'지상 '+h+'층':'층수 미확인');
  $('rank').textContent=x.reason?'산정 보류':(target==='prop'?'대형 재산피해':'인명피해')+' '+x.rank.toFixed(1)+'백분위';
  $('desc').textContent=x.reason?holdReason(item.attrs)+' · 산정 보류':('같은 조건의 학습 화재 '+fmt(x.n)+'건 중 '+(target==='prop'?'대형 재산피해 ':'인명피해 ')+fmt(x.hits)+'건 · 2020–2023');
  const rules=$('rules');rules.replaceChildren();
  if(x.supplement){
    $('target-badge').textContent='확장 모형 · 탐색용';
    $('rank').textContent='확장 · '+$('rank').textContent;
    $('scope-note').textContent=(target==='prop'?'대형 재산피해 기준: 3,549만 2천 원 이상. ':'')+'별도 모형의 전체 학습 화재 99,473건(미분류 포함) 내 순위입니다. 기존 모형과 직접 비교할 수 없으며 화재 발생 확률이 아닙니다.';
    put(rules,'strong','같은 조건의 전국 화재 기록');
    put(rules,'p',x.validation,'note');
    put(rules,'p','이 건물의 실제 이력이 아닙니다. 확장 분류는 기존 조합 검정 대상에 포함되지 않았습니다.');
    $('cases').replaceChildren();
    put($('cases'),'p','확장 분류의 유사 사례는 별도로 검증하지 않아 제공하지 않습니다.');
    return;
  }
  if(!x.rules?.length) put(rules,'p',x.reason?'정보가 충분하지 않습니다.':'재검정과 연도별 방향 기준을 충족한 조합이 없습니다. 저위험을 뜻하지 않습니다.');
  for(const r of x.rules||[]){
    const card=put(rules,'div','','rule');put(card,'b',r.a+' × '+r.b);
    const max=Math.max(...r.groups.map(([n,h])=>h/n));
    r.groups.forEach(([n,h],j)=>{
      const row=put(card,'div','','bar');put(row,'span',['두 조건',r.a+'만',r.b+'만'][j]);
      put(row,'i','').style.width=(100*h/n/max)+'%';put(row,'span',pct(h/n));
      row.title=fmt(h)+' / '+fmt(n)+'건';
    });
    put(card,'p','2024–2025 · 지도 지원 분류 내 비교 · 두 조건 '+fmt(r.groups[0][1])+' / '+fmt(r.groups[0][0])+'건 · '+r.id,'note');
    if(r.sensitivity)put(card,'p',r.sensitivity,'note')
  }
  const cases=$('cases');cases.replaceChildren();
  put(cases,'div','2020–2025년 최고 유사도 화재의 발화 요인별 빈도 상위 3개 · 선택 피해 유형 내 구성비 · 개별 건물 이력이 아닙니다.','note');
  for(const r of x.similar||[])put(cases,'p','최고 Jaccard '+r.similarity.toFixed(3)+' · '+r.pattern_count+'개 동률 프로필 · '+r.cause+' '+fmt(r.count)+' / '+fmt(r.denominator)+'건 ('+(100*r.share).toFixed(1)+'%) · 2020–2025년 '+(r.target==='prop'?'대형 재산피해':'인명피해')+' 화재 집계'+(r.denominator<30?' · 표본 주의: 전체 사례가 30건 미만으로 대표성이 검증되지 않았습니다.':''));
  if(!x.reason&&!x.similar?.length)put(cases,'p','해당 피해 유형의 유사 사례가 없습니다.');
  if(x.reason)put(cases,'p','사례 조회를 보류합니다.');
}
function holdReason([use,wall,height]){
  const missing=[];
  if(!use)missing.push('용도');
  if(!wall)missing.push('구조');
  if(!Number.isInteger(height)||height<1||height>=200)missing.push('층수');
  return missing.length?missing.join('·')+' 미확인·미지원':'지원하는 학습 조합 없음';
}
function showCoverage(){
  const counts=new Map(),box=$('coverage-detail');
  box.replaceChildren();
  let held=0;
  for(const row of rows){
    if(row.values[target].rank!=null)continue;
    const reason=holdReason(row.attrs);
    counts.set(reason,(counts.get(reason)||0)+1);
    held++;
  }
  const extra=rows.filter(row=>row.values[target].supplement).length;
  if(extra)put(box,'p','위 성능 지표는 기존 모형에만 해당합니다. 보라색 '+extra+'동은 별도의 탐색용 확장 모형으로 산정했습니다.','note');
  put(box,'strong',fmt(rows.length)+'동 중 '+fmt(held)+'동 보류');
  for(const [reason,n] of [...counts].sort((a,b)=>b[1]-a[1])){
    put(box,'p',reason+' · '+fmt(n)+'동','note');
  }
  if(held)put(box,'p','건물당 한 번 집계합니다. 미확인에는 분류 불가와 속성 충돌이 포함됩니다. 보류는 저위험을 뜻하지 않습니다.','note');
}
function metrics(){
  showCoverage();
  const d=state.evaluation,e=d[target].eligible;
  $('metrics').replaceChildren();
  for(const [k,label] of [['single','단일 특성 회귀'],['pairs','복합 특성 회귀'],['cart','CART']]){
    const el=put($('metrics'),'div',label+(k===(target==='prop'?'pairs':'single')?' · 채택':''));
    put(el,'strong','AUC '+e[k].auc.toFixed(4));put(el,'span','상위 10% 중 피해 '+pct(e[k]['10']));
  }
  $('explain').textContent='위 수치는 평가 화재 '+fmt(d.total)+'건 중 기본 모형 입력을 충족한 '+fmt(d.available)+'건('+pct(d.available/d.total)+')의 결과입니다. 실제 GIS 건물과 연결된 표본은 아닙니다. 상위 10% 선별의 뚜렷한 개선은 확인되지 않았습니다.';
  const g=state.gisScope?.targets?.[target]?.numeric_code_proxy;
  if(g){
    const k=target==='prop'?'pairs':'single',b=put($('metrics'),'div','GIS 숫자 코드 대응 범주 · '+fmt(g.n)+'건');
    put(b,'strong','AUC '+g[k].auc.toFixed(4));put(b,'span','상위 10% 중 피해 '+pct(g[k].precision_at_10pct));
    $('explain').textContent+=' 마지막 수치는 숫자 코드 대응 범주로 제한한 대리 표본입니다. 명칭 입력은 별개이며 실제 건물 ID 일치를 검증하지 않았습니다.';
  }
}
async function api(path,data){
  const r=await fetch(path,data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{});
  let result;try{result=await r.json()}catch{throw Error('응답 형식 오류')}
  if(!r.ok)throw Error(result.error||'요청을 처리하지 못했습니다.');return result
}
async function load(initial=false){
  const ticket=++mapVersion,next=$('source').value,priorInput=custom;
  pendingLoad=ticket;$('sample-results').replaceChildren();
  try{
    const data=next==='live'?liveRows:await api('/map/'+next);
    if(ticket!==mapVersion||next!==$('source').value)return false;
    source=next;rows=data;chosen=Math.max(0,rows.findIndex(r=>r.values.prop.rank!=null));
    // Background loading must not clear a newer custom analysis or its answer.
    if(!initial&&custom===priorInput)custom=null;
    $('sample-results').replaceChildren();$('reset').click();draw(!custom);
    return true;
  }catch(err){
    // Map errors belong to the search/map status, never the selected analysis.
    if(ticket===mapVersion&&next===$('source').value){
      if(rows.length)$('source').value=source;
      mapStatus('지도 조회 실패 · '+(rows.length?'이전 지도 유지 · ':'')+err.message);
    }
    return false;
  }finally{if(pendingLoad===ticket)pendingLoad=null}
}
$('source').onchange=()=>{showPanel('map');$('sample-results').replaceChildren();$('live-results').replaceChildren();liveEpoch++;$('live-status').textContent='';$('weather').textContent='';load()};
for(const t of ['prop','cas'])$(t).onclick=()=>{
  customVersion++;target=t;for(const id of ['prop','cas'])$(id).setAttribute('aria-pressed',String(t===id));draw()
};
$('custom').oninput=()=>{customVersion++;$('custom-error').textContent=''};
$('custom').onsubmit=async e=>{
  e.preventDefault();
  const rawHeight=$('height').value.trim();
  // Check the original digits before Number() can round a fractional literal.
  const height=/^0*[1-9][0-9]{0,2}(?:\.0+)?$/.test(rawHeight)&&Number(rawHeight)<200?Number(rawHeight):0;
  const attrs=[$('use').value,$('wall').value,height];
  const ticket=++customVersion;
  $('custom-error').textContent='';
  liveEpoch++;
  $('live-status').textContent='';
  $('live-results').replaceChildren();
  try{
    const values=await api('/custom',{attrs});
    if(ticket!==customVersion)return;
    custom={attrs,values};showPanel('analysis');render();
  }catch(err){if(ticket===customVersion)$('custom-error').textContent=err.message}
};
$('chips').onclick=e=>{if(e.target.tagName==='BUTTON'){$('q').value=e.target.textContent;$('chat').requestSubmit()}};
$('q').oninput=()=>{version++;$('answer').replaceChildren()};
$('chat').onsubmit=async e=>{
  e.preventDefault();if(!custom&&!rows[chosen])return;
  const ticket=++version;
  $('answer').textContent='근거를 확인하고 있습니다…';
  try{
    const result=await api('/ask',{source:custom?'custom':source,id:chosen,attrs:custom?.attrs,token:source==='live'?liveToken:undefined,target,question:$('q').value,solar:$('solar').checked});
    if(ticket!==version)return;
    $('answer').textContent=result.mode+' · '+result.tools.join(' / ');
    result.lines.forEach(line=>put($('answer'),'p',line));
  }catch(err){if(ticket===version)$('answer').textContent=err.message}
};
api('/info').then(s=>{
  state=s;
  if(s.local){$('source').add(new Option('전북 건물 도형 · 로컬','local'));$('source').value='local'}
  $('live-tools').hidden=!s.live;$('offline-status').hidden=!!s.live;$('sample-tools').hidden=!!s.live;
  $('solar').disabled=!s.solar;$('status').textContent=s.solar?'· 선택 시 질문과 분석 근거를 Upstage로 전송합니다.':'· 키 미설정, 로컬 규칙으로 답합니다.';
  return load(true)
}).catch(e=>{$('offline-status').hidden=false;$('offline-status').textContent='지도 설정 조회 실패 · '+e.message});

// Real map requests are opt-in through search and selected result. Offline mode leaves these controls hidden.
$('live-search').onsubmit=async e=>{
  e.preventDefault();const ticket=++liveEpoch;const q=$('live-q').value.trim();$('live-results').replaceChildren();$('live-status').textContent='주소 검색 중…';
  try{const r=await api('/live/search',{q});if(ticket!==liveEpoch)return;
    for(const item of r.items){const b=put($('live-results'),'button',item.title+(item.address&&item.address!==item.title?' · '+item.address:''));b.type='button';b.onclick=()=>{if(ticket===liveEpoch)return loadReal(item)}}
    $('live-status').textContent=r.items.length?'결과를 선택하면 주변 건물 도형을 조회합니다.':'검색 결과 없음';
  }catch(err){if(ticket===liveEpoch)$('live-status').textContent=err.message}
};
async function loadReal(item){
  customVersion++;const ticket=++liveEpoch;const kind=$('live-layer').value||'gis';const params={lon:item.lon,lat:item.lat,kind};
  pendingMap=ticket;$('live-results').replaceChildren();$('live-status').textContent='건물 도형 조회 중…';$('weather').textContent='';
  try{const r=await api('/live/map',params);if(ticket!==liveEpoch)return;
    pendingMap=null;showPanel('map');liveToken=r.token;liveRows=r.rows; $('live-results').replaceChildren();liveTitle=item.title+(kind==='spbd'?' · 도로명주소 참고용':' · GIS 분석용');
    if(!Array.from($('source').options).some(o=>o.value==='live'))$('source').add(new Option('실제 VWorld 건물 도형','live'));
    $('source').value='live';if(!await load()||ticket!==liveEpoch)return;$('live-status').textContent=r.rows.length?'실제 건물 도형 조회 완료':'조회된 건물이 없습니다.';
    if(ticket!==liveEpoch)return;
    try{const w=await api('/live/weather',params);if(ticket===liveEpoch)$('weather').textContent=`기상 참고 · ${w.observed_at} KST · 기온 ${w.temperature_c}°C · 습도 ${w.humidity}% · 풍속 ${w.wind_ms}m/s (피해 순위에 반영하지 않음)`}
    catch{if(ticket===liveEpoch)$('weather').textContent='기상 자료 미확인 · 기본값으로 대체하지 않음'}
  }catch(err){if(ticket===liveEpoch)$('live-status').textContent='이전 지도 유지 · '+err.message}
  finally{if(pendingMap===ticket)pendingMap=null}
}
$('hub').onclick=async()=>{
  if(source!=='live'||custom||!rows[chosen]?.hub_available)return;
  const token=liveToken,i=chosen,key=token+':'+i;
  if(pendingHub.has(key))return;
  pendingHub.add(key);$('hub').disabled=true;$('data-note').textContent='표제부 자료 확인 중…';
  try{const updated=await api('/live/hub',{token,id:i});if(token!==liveToken)return;
    pendingHub.delete(key);
    liveRows[i]=updated;if(source==='live'){rows=liveRows;draw(!custom&&chosen===i)}
  }catch(err){
    pendingHub.delete(key);
    if(token===liveToken&&liveRows[i]){
      // Store the failure with that map/building, not only in the current
      // DOM. Switching target/panel must not turn a failed retry into success.
      liveRows[i]={...liveRows[i],hub_error:err.message};
      if(source==='live'&&chosen===i&&!custom){
        $('hub').disabled=false;renderHubNote(liveRows[i]);
      }
    }
  }finally{pendingHub.delete(key);if(token===liveToken&&source==='live'&&chosen===i&&!custom)$('hub').disabled=false}
};
