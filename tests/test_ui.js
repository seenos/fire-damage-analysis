// DOM-contract regression with mocked nodes/fetch; not an actual browser screenshot test.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const path=require('node:path');const root=path.resolve(__dirname,'..');
const page=fs.readFileSync(path.join(root,'demo.html'),'utf8').replace(/\r\n/g,'\n');const embedded=page.match(/<script>([\s\S]*?)<\/script>/)[1];
const snapshot=JSON.parse(embedded.slice('const snapshot='.length,embedded.indexOf(';\n')));
assert(page.includes('aria-pressed="true">대형 재산피해</button>'));
class El{
 constructor(){this.children=[];this.options=[];this.style={};this.dataset={};this.classList={toggle(){}};this.value='';this.textContent='';this.namespaceURI='http://www.w3.org/2000/svg';this.hidden=false;this.checked=false;}
 append(...els){this.children.push(...els)} replaceChildren(...els){this.children=els;this.textContent=''} setAttribute(k,v){this[k]=v} add(o){this.options.push(o)} querySelector(){return new El()} click(){this.onclick?.({target:this})}
}
function setup(script,fetch){
 const elements={};const $=id=>elements[id]??=new El();$('source').value='demo';$('source').options=[{value:'demo'}];$('use').value='공장시설';$('wall').value='철골조';$('height').value='2';
 const context=vm.createContext({document:{getElementById:$,createElement:()=>new El(),createElementNS:()=>new El()},Option:class{constructor(text,value){this.text=text;this.value=value}},fetch,console});
 new vm.Script(script).runInContext(context);return {$,context};
}
const wait=()=>new Promise(r=>setImmediate(r));const event={preventDefault(){}};
(async()=>{
 const a=setup(embedded,()=>{throw Error('offline network call')});await wait();await wait();
 assert.equal(a.$('metrics').children.length,4);
 assert(a.$('metrics').children[3].textContent.includes('26,730건'));
 assert.equal(a.$('metrics').children[3].children[0].textContent,'AUC 0.7530');
 assert(a.$('explain').textContent.includes('실제 건물 ID 일치를 검증하지 않았습니다'));
 // The legend uses the exact same five discrete score bands as the paths.
 const css=fs.readFileSync(path.join(root,'web','style.css'),'utf8');
 const palette=['#a5d9d1','#72b8ac','#579e9c','#b56924','#8f3327'];
 const lum=hex=>hex.slice(1).match(/../g).map(x=>parseInt(x,16)/255).map(x=>x<=.04045?x/12.92:((x+.055)/1.055)**2.4).reduce((s,x,i)=>s+x*[.2126,.7152,.0722][i],0);
 for(let i=0;i<palette.length;i++){
   assert.equal(vm.runInContext('color('+i*20+')',a.context),palette[i]);
   assert.equal(vm.runInContext('color('+(i*20+19.99)+')',a.context),palette[i]);
   assert(css.includes(palette[i]+' '+i*20+'% '+(i+1)*20+'%'));
   if(i)assert(lum(palette[i])<lum(palette[i-1]),'rank band luminance must decrease');
 }
 assert.equal(vm.runInContext('color(100)',a.context),palette[4]);
 assert.equal(vm.runInContext('color(null)',a.context),'#b9c1c4');
 const formHover=css.match(/form button:hover:not\(:disabled\)\{background:(#[0-9a-f]{6});color:#fff;/i);
 assert(formHover,'primary form hover needs explicit contrasting foreground/background');
 assert(1.05/(lum(formHover[1])+.05)>=4.5,'white hover label contrast');
 assert.equal(a.$('map').children.length,48);assert(a.$('building-panel').hidden);assert(!a.$('sample-tools').hidden);assert.equal(a.$('demo-streets').visibility,'visible');assert(a.$('map-count').textContent.startsWith('48동 · 산정 '));a.$('next').click();assert(!a.$('building-panel').hidden);assert.equal(a.$('selection-position').textContent,'2 / 48');a.$('previous').click();assert.equal(a.$('selection-position').textContent,'1 / 48');assert.equal(a.$('rank').textContent,'대형 재산피해 94.0백분위');assert.equal(a.$('target-badge').textContent,'대형 재산피해 상대 순위');assert(a.$('scope-note').textContent.includes('3,549만 2천 원 이상'));a.$('analysis-close').click();assert(a.$('building-panel').hidden);a.$('sample-q').value='공장시설';a.$('sample-search').onsubmit(event);assert(a.$('sample-results').children.length>0);a.$('sample-results').children[0].click();assert(!a.$('building-panel').hidden);a.$('cas').click();assert.equal(a.$('rank').textContent,'인명피해 51.8백분위');assert(!a.$('scope-note').textContent.includes('3,549만 2천 원'));
 a.$('q').value='순위 근거';await a.$('chat').onsubmit(event);assert(a.$('answer').children.some(x=>x.textContent.includes('51.8백분위')));
 for(const [question,expected] of [['신고 이력과 점수','개별 건물'],['안전 인증을 받을 수 있나요','안전 여부'],['타버릴 확률','산출할 수 없습니다']]){
   a.$('q').value=question;await a.$('chat').onsubmit(event);
   assert(a.$('answer').children.some(x=>x.textContent.includes(expected)));
 }
 a.$('wall').value='';await a.$('custom').onsubmit(event);assert.equal(a.$('rank').textContent,'산정 보류');assert(a.$('live-tools').hidden);assert(!a.$('offline-status').hidden);assert(a.$('scope-note').textContent.includes('탐색용'));
 // Raw custom-input precision must be checked before numeric conversion.
 a.$('prop').click();a.$('use').value='공장시설';a.$('wall').value='철골조';
 for(const raw of ['2.0000000000000001','1.99999999999999999','2.1']){
   a.$('height').value=raw;await a.$('custom').onsubmit(event);
   assert.equal(a.$('rank').textContent,'산정 보류',raw);
 }
 for(const raw of ['2','2.0','02']){
   a.$('height').value=raw;await a.$('custom').onsubmit(event);
   assert.equal(a.$('rank').textContent,'대형 재산피해 94.0백분위',raw);
 }
 // Run the same fixed question matrix through the embedded offline dispatcher.
 const matrix=JSON.parse(fs.readFileSync(path.join(root,'results','agent-results.json'),'utf8'));
 for(const row of matrix.rows){
  // Direct Agent evaluation permits missing attributes, but the HTTP
  // transport and offline request API reject malformed custom arrays.
  if(!Array.isArray(row.attrs)||row.attrs.length!==3){
    await assert.rejects(vm.runInContext('api("/ask",'+JSON.stringify({source:'custom',attrs:row.attrs,target:row.target,question:row.question})+')',a.context),/입력값/);
    continue;
  }
  const out=await vm.runInContext('api("/ask",'+JSON.stringify({source:'custom',attrs:row.attrs,target:row.target,question:row.question})+')',a.context);
  assert.equal(JSON.stringify([...out.tools].sort()),JSON.stringify([...row.expected].sort()),row.question);
  assert.equal(out.mode,row.expected_mode==='로컬 규칙'?'오프라인 규칙':row.expected_mode,row.question);
 }
 // The same new wording oracle must pass via the bundled offline dispatcher.
 const guardRows=['guard_rephrasing.json','guard_context_boundary.json'].flatMap(name=>JSON.parse(fs.readFileSync(path.join(root,'benchmarks',name),'utf8')));
 for(const row of guardRows){
  const out=await vm.runInContext('api("/ask",'+JSON.stringify({source:'custom',attrs:['공장시설','철골조',2],target:row.target,question:row.question})+')',a.context);
  if(row.expected in snapshot.routing.messages){
    assert.equal(out.mode,'범위 안내',row.question);
    assert.equal(out.tools.length,0,row.question);
    assert.equal(out.lines[0],snapshot.routing.messages[row.expected],row.question);
    assert(!out.lines.join('').includes('94.0백분위')&&!out.lines.join('').includes('51.8백분위'),row.question);
  }else{
    assert.equal(out.tools.join('+'),row.expected,row.question);
    if(row.expected==='check')assert(!out.lines.join('').includes('백분위')&&out.lines.join('').includes('안전 판정이나 법정 점검을 대신하지 않습니다'),row.question);
    if(row.expected.includes('profile'))assert(out.lines.join('').includes(row.target==='prop'?'94.0백분위':'51.8백분위'),row.question);
  }
 }
 // Exercise actual UI render and offline chat for the 29/30 denominator boundary.
 async function checkCauseWarning(ui,attrs,denom,expected){
   ui.$('prop').click();
   ui.$('use').value=attrs[0];ui.$('wall').value=attrs[1];ui.$('height').value=String(attrs[2]);
   await ui.$('custom').onsubmit(event);
   const lines=ui.$('cases').children.slice(1).map(x=>x.textContent);
   assert(lines.length>0);
   for(const line of lines){assert(line.includes('/ '+denom+'건'));assert.equal(line.includes('표본 주의'),expected);assert.equal(line.includes('대표성이 검증되지'),expected);}
 }
 await checkCauseWarning(a,['창고시설','철근콘크리트조',4],29,true);
 a.$('q').value='주로 어떤 원인으로 불이 났어요?';await a.$('chat').onsubmit(event);
 assert(a.$('answer').children.some(x=>x.textContent.includes('표본 주의')&&x.textContent.includes('48.3%')));
 await checkCauseWarning(a,['공장시설','벽돌조',2],30,false);
 a.$('q').value='어떤 원인으로 주로 불이 났어?';await a.$('chat').onsubmit(event);
 assert(a.$('answer').children.some(x=>x.textContent.includes('43.3%')));
 assert(!a.$('answer').children.some(x=>x.textContent.includes('표본 주의')));
 a.$('q').value='주로 어떤 원인으로 불이 났어요? 이 건물 신고 날짜는?';await a.$('chat').onsubmit(event);
 assert(a.$('answer').children.some(x=>x.textContent.includes('개별 건물')));
 // Offline API must reject the same malformed questions/attributes as HTTP.
 const askOffline=data=>vm.runInContext('api("/ask",'+JSON.stringify(data)+')',a.context);
 for(const q of ['', '  \t  ', '\u001c', '가'.repeat(251), '😀'.repeat(251), null, 12]){
   await assert.rejects(askOffline({source:'custom',attrs:['공장시설','철골조',2],target:'prop',question:q}),/입력값/);
 }
 for(const source of [undefined,null,'catalog','routing','__proto__','invalid','live'])await assert.rejects(askOffline({source,attrs:['공장시설','철골조',2],target:'prop',question:'순위'}),/입력값/);
 for(const target of ['invalid',null])await assert.rejects(askOffline({source:'custom',attrs:['공장시설','철골조',2],target,question:'순위'}),/입력값/);
 for(const attrs of [null,[],[{},'철골조',2]])await assert.rejects(askOffline({source:'custom',attrs,target:'prop',question:'순위'}),/입력값/);
 assert.equal((await askOffline({source:'custom',attrs:['공장시설','철골조',true],target:'prop',question:'1층 건물 순위'})).mode,'범위 안내');
 assert.equal((await askOffline({source:'custom',attrs:['공장시설','철골조',2],target:'prop',question:'\u001c순위\u001f'})).tools.join('+'),'profile');
 const added=await vm.runInContext('api("/custom",{attrs:["숙박시설","철근콘크리트조",4]})',a.context);
 assert(added.prop.supplement&&added.prop.n>=30);
 const extraAnswer=await vm.runInContext('api("/ask",{source:"custom",attrs:["공동주택","철골철근콘크리트조",8],target:"prop",question:"철골철근콘크리트조 점수"})',a.context);
 assert(extraAnswer.lines[0].includes('확장 모형')&&extraAnswer.lines[0].includes('지상 8층'));
 const small=snapshot.catalog['숙박시설|벽돌조|1'].prop;
 assert(small.validation.includes('30건 미만')&&small.answers.profile[0].includes(small.validation));
 const contexts=JSON.parse(fs.readFileSync(path.join(root,'benchmarks','context_questions.json'),'utf8'));
 const followup=JSON.parse(fs.readFileSync(path.join(root,'benchmarks','context_followup.json'),'utf8'));
 for(const [question,expected] of [...contexts,...followup.map(x=>[x.question,x.expected])]){
   const result=await vm.runInContext('api("/ask",'+JSON.stringify({source:'custom',attrs:['공장시설','철골조',2],target:'prop',question})+')',a.context);
   if(expected in snapshot.routing.messages){
     assert.equal(result.mode,'범위 안내',question);
     assert.equal(result.lines[0],snapshot.routing.messages[expected],question);
   }else assert.equal(result.tools.join('+'),expected,question);
 }
 const values=attrs=>snapshot.catalog[[attrs[0],attrs[1],attrs[2]<=2?1:attrs[2]<=5?3:6].join('|')]||{prop:{reason:'산정 보류'},cas:{reason:'산정 보류'}};
 let hubFail=false;const called=[];const get=(path,opts)=>{called.push([path,opts?.method]);let body=opts?.body?JSON.parse(opts.body):{};let out;
  if(path==='/info')out={live:true,solar:true,local:false,evaluation:snapshot.evaluation,gisScope:snapshot.gisScope};
  else if(path==='/map/demo')out=snapshot.demo.map(x=>({...x,values:values(x.attrs)}));
  else if(path==='/custom')out=values(body.attrs);
  else if(path==='/live/search')out={items:[{title:'공개 장소',lon:127,lat:36.6}]};
  else if(path==='/live/map')out={token:'fixture',rows:[{...snapshot.demo[0],attrs:['','',0],values:values(['','',0]),hub_available:true,data_note:'GIS 결측'}]};
  else if(path==='/live/weather')out={observed_at:'2026-12-25T11:00',temperature_c:-3.2,humidity:25,wind_ms:10.4};
  else if(path==='/live/hub'){assert.equal(body.token,'fixture');if(hubFail)return Promise.resolve({ok:false,json:async()=>({error:'표제부 조회 실패'})});out={...snapshot.demo[0],values:values(snapshot.demo[0].attrs),hub_available:true,hub_enriched:true,data_note:'정확한 ID 연결'};}
  else if(path==='/ask'){assert.equal(body.source,'live');assert.equal(body.token,'fixture');assert.equal(body.target,'cas');out={mode:'로컬 규칙',tools:['profile'],lines:['인명피해 51.8백분위']};}
  else throw Error(path);return Promise.resolve({ok:true,json:async()=>out});
 };
 // A late initial map must not overwrite a newer custom selection or its answer.
 let releaseMap;
 const slow=setup(fs.readFileSync(path.join(root,'web','app.js'),'utf8'),(p,o)=>{
   if(p==='/map/demo')return new Promise(resolve=>{releaseMap=()=>resolve(get(p,o))});
   if(p==='/ask'){
     const body=JSON.parse(o.body);
     assert.equal(body.source,'custom');
     assert.deepEqual(body.attrs,['공동주택','철근콘크리트조',9]);
     return Promise.resolve({ok:true,json:async()=>({mode:'로컬 규칙',tools:['profile'],lines:['공동주택 근거']})});
   }
   return get(p,o);
 });
 await wait();
 slow.$('use').value='공동주택';slow.$('wall').value='철근콘크리트조';slow.$('height').value='9';
 await slow.$('custom').onsubmit(event);
 slow.$('q').value='순위';await slow.$('chat').onsubmit(event);
 releaseMap();await wait();await wait();
 assert.equal(slow.$('map').children.length,48);
 assert.equal(slow.$('title').textContent,'공동주택');
 assert(slow.$('rank').textContent.includes('26.8'));
 assert.equal(slow.$('answer').children[0].textContent,'공동주택 근거');
 assert(!slow.$('next').disabled);
 slow.$('next').click();assert.equal(slow.$('title').textContent,'창고시설');
 // A source switch must invalidate saved sample-search buttons and reject
 // a new search while the selected source is not the rendered source.
 const mapRows=snapshot.demo.map(x=>({...x,values:values(x.attrs)}));
 const offInfo={live:false,solar:false,local:true,evaluation:snapshot.evaluation,gisScope:snapshot.gisScope};
 const ok=out=>Promise.resolve({ok:true,json:async()=>out});
 let switchRelease;
 const switching=setup(fs.readFileSync(path.join(root,'web','app.js'),'utf8'),(p,o)=>{
   if(p==='/info')return ok(offInfo);
   if(p==='/map/local')return ok(mapRows.slice(0,2).reverse());
   if(p==='/map/demo')return new Promise(resolve=>{switchRelease=()=>resolve(ok(mapRows))});
   return get(p,o);
 });
 await wait();await wait();
 assert.equal(switching.$('map').children.length,2);
 switching.$('sample-q').value='창고시설';switching.$('sample-search').onsubmit(event);
 const staleButton=switching.$('sample-results').children[0];assert(staleButton.textContent.startsWith('1동'));
 switching.$('source').value='demo';switching.$('source').onchange();
 switching.$('sample-search').onsubmit(event);
 assert(switching.$('sample-results').children[0].textContent.includes('지도 전환 중'));
 assert.equal(switching.$('sample-results').children.filter(x=>x.onclick).length,0);
 staleButton.onclick();assert(switching.$('building-panel').hidden);
 switchRelease();await wait();await wait();
 assert.equal(switching.$('map').children.length,48);assert.equal(switching.$('sample-results').children.length,0);
 staleButton.onclick();assert(switching.$('building-panel').hidden);
 switching.$('sample-search').onsubmit(event);assert(switching.$('sample-results').children[0].textContent.startsWith('2동'));
 switching.$('sample-results').children[0].onclick();
 assert.equal(switching.$('title').textContent,'창고시설');
 assert.equal(switching.$('selection-position').textContent,'2 / 48');
 // A failed initial map request must not overwrite a newer manual analysis or
 // its already returned answer. Map failure appears in the separate status.
 let rejectInitial;
 const initialFailure=setup(fs.readFileSync(path.join(root,'web','app.js'),'utf8'),(p,o)=>{
   if(p==='/info')return ok({...offInfo,local:false});
   if(p==='/map/demo')return new Promise(resolve=>{rejectInitial=()=>resolve({ok:false,json:async()=>({error:'지도 조회 실패 fixture'})})});
   if(p==='/ask')return ok({mode:'로컬 규칙',tools:['profile'],lines:['공동주택 근거']});
   return get(p,o);
 });
 await wait();
 initialFailure.$('use').value='공동주택';initialFailure.$('wall').value='철근콘크리트조';initialFailure.$('height').value='9';
 await initialFailure.$('custom').onsubmit(event);
 initialFailure.$('q').value='순위';await initialFailure.$('chat').onsubmit(event);
 rejectInitial();await wait();await wait();
 assert.equal(initialFailure.$('title').textContent,'공동주택');
 assert(initialFailure.$('rank').textContent.includes('26.8'));
 assert.equal(initialFailure.$('answer').children[0].textContent,'공동주택 근거');
 assert(initialFailure.$('sample-results').children[0].textContent.includes('지도 조회 실패 fixture'));
 // Failure from an older load must not restore its old source/status.
 let failOld;
 const generation=setup(fs.readFileSync(path.join(root,'web','app.js'),'utf8'),(p,o)=>{
   if(p==='/info')return ok(offInfo);
   if(p==='/map/local')return ok(mapRows.slice(0,2).reverse());
   if(p==='/map/demo')return new Promise(resolve=>{failOld=()=>resolve({ok:false,json:async()=>({error:'오래된 실패'})})});
   return get(p,o);
 });
 await wait();await wait();
 generation.$('source').value='demo';generation.$('source').onchange();
 generation.$('source').value='local';generation.$('source').onchange();await wait();await wait();
 failOld();await wait();await wait();
 assert.equal(generation.$('source').value,'local');
 assert.equal(generation.$('map').children.length,2);
 assert.equal(generation.$('sample-results').children.length,0);
 for(const [target,damage,n] of [['cas','인명피해','337'],['prop','대형 재산피해','1,487']]){
   for(const q of ['이 건물과 '+damage+'가 있는 유사 화재는 몇 건인가요?','이 건물과 유사한 '+damage+'가 있는 화재는 몇 건인가요?']){
     const args={source:'demo',id:0,target,question:q};
     const result=await vm.runInContext('api("/ask",'+JSON.stringify(args)+')',a.context);
     assert.equal(result.tools.join(','),'similar');
     assert(result.lines[0].includes('전체 '+n+'건'));
   }
 }
 const releases=[];
 const delayed=setup(fs.readFileSync(path.join(root,'web','app.js'),'utf8'),(p,o)=>{
   if(p!=='/custom')return get(p,o);
   const attrs=JSON.parse(o.body).attrs;
   return new Promise(resolve=>releases.push(()=>resolve({ok:true,json:async()=>values(attrs)})));
 });
 await wait();await wait();
 const submit=()=>delayed.$('custom').onsubmit(event);
 const pending=submit();delayed.$('next').click();releases.shift()();await pending;
 assert.equal(delayed.$('title').textContent,'창고시설');
 assert.equal(delayed.$('selection-position').textContent,'2 / 48');
 const first=submit();delayed.$('height').value='4';const second=submit();
 releases.pop()();await second;releases.pop()();await first;
 assert(delayed.$('attr').textContent.includes('4층'));
 // The visible custom form receives errors rather than the hidden analysis panel.
 assert(page.includes('id="custom-error"'));
 const badCustom=setup(fs.readFileSync(path.join(root,'web','app.js'),'utf8'),(p,o)=>p==='/custom'?Promise.resolve({ok:false,json:async()=>({error:'테스트 입력 오류'})}):get(p,o));
 await wait();await wait();badCustom.$('nav-custom').click();await badCustom.$('custom').onsubmit(event);
 assert.equal(badCustom.$('edit').hidden,false);assert.equal(badCustom.$('building-panel').hidden,true);
 assert.equal(badCustom.$('custom-error').textContent,'테스트 입력 오류');
 badCustom.$('custom').oninput();assert.equal(badCustom.$('custom-error').textContent,'');
 const b=setup(fs.readFileSync(path.join(root,'web','app.js'),'utf8'),get);await wait();await wait();assert(!b.$('live-tools').hidden);assert(b.$('sample-tools').hidden);assert(b.$('building-panel').hidden);
 b.$('live-q').value='공개 장소';await b.$('live-search').onsubmit(event);assert.equal(b.$('live-results').children.length,1);await b.$('live-results').children[0].onclick();assert.equal(b.$('rank').textContent,'산정 보류');assert.equal(b.$('demo-streets').visibility,'hidden');assert.equal(b.$('selection-position').textContent,'1 / 1');assert.equal(b.$('live-results').children.length,0);assert(b.$('weather').textContent.includes('10.4m/s'));assert(b.$('weather').textContent.includes('피해 순위에 반영하지 않음'));
 assert(b.$('coverage-detail').children[1].textContent.includes('용도·구조·층수 미확인·미지원 · 1동'));
 assert(b.$('coverage').textContent.includes('가로·세로 약 500m'));
 await Promise.all([b.$('hub').onclick(),b.$('hub').onclick()]);
 assert.equal(called.filter(x=>x[0]==='/live/hub').length,1);
 assert.equal(b.$('hub').disabled,false);assert.equal(b.$('data-note').textContent,'정확한 ID 연결');assert.equal(b.$('coverage-detail').children[0].textContent,'1동 중 0동 보류');
 assert.equal(b.$('rank').textContent,'대형 재산피해 94.0백분위');assert(b.$('scope-note').textContent.includes('3,549만 2천 원 이상'));b.$('cas').click();assert.equal(b.$('metrics').children[3].children[0].textContent,'AUC 0.5810');b.$('q').value='순위';await b.$('chat').onsubmit(event);assert(b.$('answer').children.some(x=>x.textContent.includes('51.8')));assert(called.filter(x=>x[0].startsWith('/live/')).every(x=>x[1]==='POST'));
 hubFail=true;await b.$('hub').onclick();
 assert(b.$('data-note').textContent.includes('이전 건축HUB 확인값 유지'));
 assert(b.$('data-note').textContent.includes('재조회 실패'));
 assert(!b.$('hub').disabled);
 b.$('prop').click();assert(b.$('rank').textContent.includes('94.0'));assert(b.$('data-note').textContent.includes('재조회 실패'));
 b.$('cas').click();assert(b.$('data-note').textContent.includes('이전 건축HUB 확인값 유지'));
 b.$('nav-map').click();b.$('nav-analysis').click();assert(b.$('data-note').textContent.includes('재조회 실패'));
 hubFail=false;await b.$('hub').onclick();assert.equal(b.$('data-note').textContent,'정확한 ID 연결');
 await checkCauseWarning(b,['창고시설','철근콘크리트조',4],29,true);
 await checkCauseWarning(b,['공장시설','벽돌조',2],30,false);
 console.log('PASS: offline and live-map DOM contract, weather display, selected-mode evidence, no offline fetch.');
})().catch(e=>{console.error(e);process.exitCode=1});
