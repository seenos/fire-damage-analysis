"""Opt-in browser regression; no external API/key use. Run with CHROMIUM_EXECUTABLE."""
import argparse, asyncio, json, os, subprocess, sys
from pathlib import Path
from playwright.async_api import async_playwright, expect

ROOT=Path(__file__).resolve().parents[1]
async def run(root, before=False):
    env={**os.environ, **{k:'' for k in ('VWORLD_API_KEY','DATA_GO_KR_API_KEY','BLDG_HUB_API_KEY','UPSTAGE_API_KEY')}}
    proc=subprocess.Popen([sys.executable,'server.py','--port','0'],cwd=root,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding="utf-8")
    try:
        url=proc.stdout.readline().strip()
        assert url.startswith('http://127.0.0.1:'),url
        async with async_playwright() as p:
            browser=await p.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE') or None,args=['--no-sandbox','--disable-setuid-sandbox','--disable-dev-shm-usage','--disable-gpu','--no-zygote'])
            for width,height in [(1280,800),(820,740),(390,844),(320,568)]:
                page=await browser.new_page(viewport={'width':width,'height':height})
                page.on('pageerror', lambda e: print('PAGE ERROR',e))
                await page.goto(url)
                await expect(page.locator('#map path')).to_have_count(48)
                await expect(page.locator('#offline-status')).to_be_visible()
                info=await (await page.request.get(url+'/info')).json()
                assert not info['live'] and not info['solar'] and not info['hub']
                demo=await (await page.request.get(url+'/map/demo')).json()
                # Actual no-key page: select and close in both desktop/mobile.
                await page.locator('#nav-analysis').click()
                if not before:
                    await expect(page.locator('#analysis-close')).to_be_visible()
                    await expect(page.locator('#search-card')).not_to_be_visible()
                    await page.locator('#analysis-close').click()
                    await expect(page.locator('#search-card')).to_be_visible()
                pending=[]
                delayed=asyncio.Event()
                fail=False
                items=1
                held=next(r for r in demo if r['values']['prop'].get('rank') is None)
                rows=[{**held,'hub_available':True,'data_note':'GIS 결측'}, {**demo[1],'hub_available':True,'data_note':'두번째 건물 자료'}]
                rows.append({**demo[2],'values':{t:{**demo[2]['values'][t],'supplement':True} for t in ['prop','cas']},'data_note':'확장 시험 자료'})
                updated={**demo[0],'hub_available':True,'data_note':'표제부 조회 완료'}
                async def fixture(route):
                    nonlocal fail, items
                    path=route.request.url.removeprefix(url)
                    if path=='/info':
                        await route.fulfill(json={**info,'live':True,'hub':True});return
                    if path=='/live/search':
                        await route.fulfill(json={'items':[{'title':f'장소 {i} '+('긴 주소 검색결과 '*4),'lon':127.3,'lat':36.6} for i in range(items)]});return
                    if path=='/live/map':
                        await route.fulfill(json={'token':'fixture-token','rows':rows});return
                    if path=='/live/weather':
                        await route.fulfill(json={'observed_at':'2026-12-25 11:00','temperature_c':2,'humidity':45,'wind_ms':2});return
                    if path=='/live/hub':
                        body=route.request.post_data_json
                        assert body['token']=='fixture-token'
                        pending.append(body['id'])
                        await delayed.wait()
                        if fail:await route.fulfill(status=502,json={'error':'fixture 조회 실패'})
                        else:await route.fulfill(json=updated)
                        return
                    if path=='/ask':
                        await route.fulfill(json={'mode':'로컬 규칙','tools':['profile'],'lines':['선택 건물 답변']});return
                    await route.continue_()
                await page.route(url+'/**',fixture)
                await page.reload()
                await expect(page.locator('#live-tools')).to_be_visible()
                for n in [1,10]:
                    items=n
                    await page.locator('#live-q').fill('조치원역')
                    await page.locator('#live-search button').click()
                    await expect(page.locator('#live-results button')).to_have_count(n)
                    for panel,close in [('analysis','analysis-close'),('validation','validation-close'),('custom','edit-close')]:
                        await page.locator('#nav-'+panel).click()
                        button=page.locator('#'+close)
                        if before:
                            hit=await button.evaluate("(el)=>{const b=el.getBoundingClientRect();return el.contains(document.elementFromPoint(b.x+b.width/2,b.y+b.height/2))}")
                            print('BEFORE',width,'results',n,panel,'close clickable:',hit)
                            await page.locator('#nav-'+panel).click()
                        else:
                            await expect(button).to_be_visible()
                            await expect(page.locator('#search-card')).not_to_be_visible()
                            await button.click()
                            await expect(page.locator('#live-results button')).to_have_count(n)
                await page.locator('#live-results button').first.click()
                await expect(page.locator('#map path')).to_have_count(3)
                # The first row is missing data and remains selectable.
                await page.locator('#map path').nth(0).focus()
                await page.keyboard.press('Enter')
                await expect(page.locator('#hub')).to_be_visible()
                await page.locator('#hub').click()
                await expect(page.locator('#data-note')).to_contain_text('확인 중')
                await expect(page.locator('#hub')).to_be_disabled()
                delayed.set()
                await expect(page.locator('#hub')).not_to_be_disabled()
                if before:
                    print('BEFORE',width,'HUB note after success:',await page.locator('#data-note').text_content())
                    await page.close(); continue
                await expect(page.locator('#data-note')).to_contain_text('표제부 조회 완료')
                # Both known and unknown colors are in the legend; extension is not sixth percentile band.
                for i,color in enumerate(['rgb(165, 217, 209)','rgb(114, 184, 172)','rgb(87, 158, 156)','rgb(181, 105, 36)','rgb(143, 51, 39)']):
                    await expect(page.locator('.band-'+str(i))).to_have_css('background-color',color)
                await expect(page.locator('.extension-swatch')).to_have_css('background-color','rgb(130, 102, 172)')
                await expect(page.locator('.unknown-swatch')).to_have_css('background-color','rgb(185, 193, 196)')
                # Failure and retry, no stale pending or false success.
                delayed.clear();fail=True
                await page.locator('#hub').click();await expect(page.locator('#hub')).to_be_disabled()
                delayed.set();await expect(page.locator('#hub')).not_to_be_disabled()
                await expect(page.locator('#data-note')).to_contain_text('fixture 조회 실패')
                # Selection race: A pending, select B, answer B, complete A.
                delayed.clear();fail=False
                await page.locator('#hub').click();await expect(page.locator('#hub')).to_be_disabled()
                await page.locator('#map path').nth(1).focus();await page.keyboard.press('Enter')
                await expect(page.locator('#data-note')).to_contain_text('두번째 건물 자료')
                await page.locator('#q').fill('순위 근거')
                await page.locator('#chat button').click()
                await expect(page.locator('#answer')).to_contain_text('선택 건물 답변')
                delayed.set()
                await page.wait_for_timeout(300)
                await expect(page.locator('#data-note')).to_contain_text('두번째 건물 자료')
                await expect(page.locator('#answer')).to_contain_text('선택 건물 답변')
                assert len(pending)==3
                await page.locator('#analysis-close').click()
                await expect(page.locator('.map-legend')).to_be_visible()
                legend=await page.locator('.map-legend').bounding_box()
                actions=await page.locator('.map-actions').bounding_box()
                assert actions['y']+actions['height']<=legend['y']+1,(width,legend,actions)
                await page.locator('#reset').click()
                await page.screenshot(path=str(ROOT/f'ui-{width}.png'))
                print('PASS',width,height,'offline, 1/10 live search results, close controls, legend, HUB success/failure/selection race')
                await page.close()
            await browser.close()
    finally:
        proc.terminate();proc.wait(timeout=10)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,default=ROOT);ap.add_argument('--before',action='store_true')
    args=ap.parse_args();asyncio.run(run(args.root,args.before))
