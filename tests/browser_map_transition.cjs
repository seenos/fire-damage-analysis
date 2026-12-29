// Windows Chrome actual DOM and local fixtures via the built-in CDP WebSocket.
// No Playwright install, real API calls, existing profile, or remote browser.
const {spawn}=require('node:child_process'),fs=require('node:fs'),os=require('node:os'),path=require('node:path'),assert=require('node:assert/strict');
const chrome=process.env.CHROME_PATH||path.join(process.env.ProgramFiles,'Google','Chrome','Application','chrome.exe');
const profile=fs.mkdtempSync(path.join(os.tmpdir(),'fire-map-ui-'));
const url=process.argv[2],wait=ms=>new Promise(r=>setTimeout(r,ms));
let child,ws;
async function until(f,why){for(let i=0;i<100;i++){try{if(await f())return}catch(e){}await wait(80)}throw Error(why)}
(async()=>{
  child=spawn(chrome,['--headless=new','--no-first-run','--disable-extensions','--disable-gpu','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{windowsHide:true,stdio:'ignore'});
  await until(()=>fs.existsSync(path.join(profile,'DevToolsActivePort')),'Chrome CDP port');
  const port=fs.readFileSync(path.join(profile,'DevToolsActivePort'),'utf8').split(/\r?\n/)[0];
  const pages=await (await fetch('http://127.0.0.1:'+port+'/json/list')).json();
  const page=pages.find(x=>x.type==='page');assert(page);
  ws=new WebSocket(page.webSocketDebuggerUrl);await new Promise((r,j)=>{ws.addEventListener('open',r,{once:true});ws.addEventListener('error',j,{once:true})});
  let id=0;const pending=new Map();
  ws.addEventListener('message',e=>{const m=JSON.parse(e.data);if(!pending.has(m.id))return;const [r,j]=pending.get(m.id);pending.delete(m.id);m.error?j(m.error):r(m.result)});
  const cdp=(method,params={})=>new Promise((r,j)=>{const i=++id;pending.set(i,[r,j]);ws.send(JSON.stringify({id:i,method,params}))});
  const ev=async expression=>{const r=await cdp('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.text);return r.result.value};
  const fixture=async name=>(await (await fetch(url+'/fixture/'+name)).json());
  const open=async mode=>{await fixture(mode);await cdp('Page.navigate',{url:url+'/?'+mode+'='+Date.now()});await until(async()=>await ev("document.readyState==='complete'&&document.getElementById('custom')"),'page ready')};
  const click=selector=>ev('document.querySelector('+JSON.stringify(selector)+').click()');
  const set=(selector,value,change=false)=>ev('{let e=document.querySelector('+JSON.stringify(selector)+');e.value='+JSON.stringify(value)+';'+(change?"e.dispatchEvent(new Event('change',{bubbles:true}));":"")+'}');
  const text=selector=>ev('document.querySelector('+JSON.stringify(selector)+').textContent');
  const count=selector=>ev('document.querySelectorAll('+JSON.stringify(selector)+').length');
  const started=()=>until(async()=>(await fixture('started')).started,'map request pending');
  for(const width of [1280,390]){
    await cdp('Emulation.setDeviceMetricsOverride',{width,height:850,deviceScaleFactor:1,mobile:width<600});
    await open('switch');await until(async()=>await count('#map path')===2,'local map');
    await set('#sample-q','창고시설');await click('#sample-search button');
    assert((await text('#sample-results button')).startsWith('1동'));
    await ev("window.stale=document.querySelector('#sample-results button')");
    await set('#source','demo',true);await started();
    await set('#sample-q','창고시설');await click('#sample-search button');
    assert.equal(await count('#sample-results button'),0);assert((await text('#sample-results')).includes('지도 전환 중'));
    await ev('window.stale.click()');assert(await ev("document.getElementById('building-panel').hidden"));
    await fixture('release');await until(async()=>await count('#map path')===48,'demo map');
    assert.equal(await count('#sample-results button'),0);await ev('window.stale.click()');
    assert(await ev("document.getElementById('building-panel').hidden"));
    await click('#sample-search button');assert((await text('#sample-results button')).startsWith('2동'));
    await click('#sample-results button');assert.equal(await text('#title'),'창고시설');assert.equal(await text('#selection-position'),'2 / 48');
    console.log('PASS',width,'stale row blocked; current row identified as 2동 창고시설');
    const threshold='3,549만 2천 원 이상';
    const fits=selector=>ev("(()=>{const e=document.querySelector("+JSON.stringify(selector)+"), b=e.getBoundingClientRect(), r=document.createRange();r.selectNodeContents(e);const t=r.getBoundingClientRect();return e.clientWidth>0&&e.scrollWidth<=e.clientWidth+1&&b.left>=-1&&b.right<=innerWidth+1&&t.left>=b.left-1&&t.right<=b.right+1;})()");
    assert.equal(await text('#prop'),'대형 재산피해');
    assert.equal(await text('#target-badge'),'대형 재산피해 상대 순위');
    assert((await text('#rank')).startsWith('대형 재산피해 '));
    assert((await text('#scope-note')).includes(threshold));
    for(const selector of ['#prop','#cas','#target-badge','#rank','#scope-note'])assert(await fits(selector),selector+' overflows at '+width);
    await click('#cas');
    assert.equal(await text('#target-badge'),'인명피해 · 탐색용');
    assert((await text('#rank')).startsWith('인명피해 '));
    assert(!(await text('#scope-note')).includes(threshold));
    for(const selector of ['#prop','#cas','#target-badge','#rank','#scope-note'])assert(await fits(selector),selector+' casualty overflows at '+width);
    await click('#prop');
    await click('#nav-custom');await set('#use','숙박시설');await set('#wall','철근콘크리트조');await set('#height','4');
    await click('#custom button');await until(async()=>await text('#title')==='숙박시설','supplement profile');
    assert.equal(await text('#target-badge'),'확장 모형 · 탐색용');
    assert((await text('#rank')).startsWith('확장 · 대형 재산피해 '));
    assert((await text('#scope-note')).includes(threshold));
    for(const selector of ['#prop','#cas','#target-badge','#rank','#scope-note'])assert(await fits(selector),selector+' extended overflows at '+width);
    await click('#cas');
    assert((await text('#rank')).startsWith('확장 · 인명피해 '));
    assert(!(await text('#scope-note')).includes(threshold));
    assert(await ev('document.documentElement.scrollWidth<=innerWidth+1'));
    console.log('PASS',width,'property selector/rank/threshold, casualty distinction, extended scope, text fits');

    await open('failure');await started();
    await click('#nav-custom');await set('#use','공동주택');await set('#wall','철근콘크리트조');await set('#height','9');
    await click('#custom button');await until(async()=>await text('#title')==='공동주택','manual profile');
    await set('#q','순위');await click('#chat button');await until(async()=>await count('#answer p')>0,'manual answer');
    const before=await text('#answer');
    await fixture('release');await until(async()=>(await text('#sample-results')).includes('초기 지도 fixture 실패'),'separate error');
    assert.equal(await text('#title'),'공동주택');assert((await text('#rank')).includes('26.8백분위'));assert.equal(await text('#answer'),before);
    console.log('PASS',width,'initial map 502 leaves manual title, rank and answer intact');
  }
  await cdp('Browser.close').catch(()=>{});
})().catch(e=>{console.error(e);process.exitCode=1}).finally(async()=>{
  if(ws)ws.close();if(child&&child.exitCode===null){child.kill();await wait(500)}
  // Only remove the unique temporary profile we created, after checking its resolved parent.
  if(path.dirname(path.resolve(profile))===path.resolve(os.tmpdir())&&path.basename(profile).startsWith('fire-map-ui-')){
    try{fs.rmSync(profile,{recursive:true,force:true,maxRetries:3,retryDelay:200})}catch(e){console.warn('Temporary Chrome test profile cleanup deferred:',e.code)}
  }
});
