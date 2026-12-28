# interactions in the real app: drafts, reload, map tools, back button, resizing, route planner by map taps
import asyncio, sys, time, json
from playwright.async_api import async_playwright
async def idle(g,t=180):
    t0=time.time()
    while time.time()-t0<t:
        st=await g.evaluate("({busy:APP.busy,ready:APP.ready,err:APP.err})")
        if st['err'] or (st['ready'] and not st['busy']): return st
        await asyncio.sleep(.1)
    return {'err':'timeout'}
ok=lambda n,c,x='':print(('PASS ' if c else 'FAIL ')+n,x)
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(); ctx=await b.new_context(viewport={'width':412,'height':860},device_scale_factor=2,is_mobile=True,has_touch=True)
        g=await ctx.new_page(); errs=[]; g.on('pageerror',lambda e:errs.append(str(e))); g.on('console',lambda m:errs.append('console '+m.text) if m.type=='error' else None)
        await g.goto('http://localhost:8772/'); await idle(g)
        await g.evaluate("navigator.serviceWorker.ready.then(()=>1)")
        await g.tap('#apNoRaceNew'); await g.wait_for_timeout(300); await idle(g); await g.wait_for_timeout(200)
        await g.tap('[data-join=hard]'); await g.wait_for_timeout(300); await idle(g); await g.wait_for_timeout(300)
        for i in range(3):   # three decisions played for me, so there is a race under way
            await g.wait_for_function("S.V&&myTurn()"); await g.evaluate("async()=>{const d=await wcall('bot_orders',{race:APP.race,key_b64:S.keyB64});await S.db.doc('race/orders').set(d)}"); await g.wait_for_timeout(100); await idle(g)
        while await g.evaluate("S.V.need")!='plan':
            await g.evaluate("async()=>{const d=await wcall('bot_orders',{race:APP.race,key_b64:S.keyB64});await S.db.doc('race/orders').set(d)}"); await g.wait_for_timeout(100); await idle(g)
        ok('page back at the top on a new decision',await g.evaluate("scrollY")<=60,await g.evaluate("scrollY"))
        # the clear state
        await g.tap('#tabbar [data-tab=wait]'); await g.wait_for_timeout(500); await g.locator('#addBody [data-w]').nth(1).tap(); await g.wait_for_timeout(300)
        ok('one step planned',await g.evaluate("S.plan.length")==1); ok('bar shows Send plan',await g.locator('#traySend').is_visible())
        key=await g.evaluate("[S.race,S.V.t,JSON.stringify(S.plan)]")
        await g.reload(); await idle(g); await g.wait_for_function("S.V&&S.proj"); await g.wait_for_timeout(300)
        ok('draft survives a reload',await g.evaluate("[S.race,S.V.t,JSON.stringify(S.plan)]")==key)
        # android back
        await g.tap('#appMenuBtn'); await g.wait_for_timeout(300); await g.go_back(); await g.wait_for_timeout(300)
        ok('Back closes the menu, not the app',await g.evaluate("$('appDrawer').hidden&&!!S.V"))
        await g.tap('#appMenuBtn'); await g.wait_for_timeout(200); await g.tap('#apSeason'); await idle(g); await g.wait_for_timeout(700)
        ok('Season records open over the menu',await g.evaluate("!$('appSeason').hidden&&$('appDrawer').hidden")); await g.go_back(); await g.wait_for_timeout(300)
        ok('Back closes the records',await g.evaluate("$('appSeason').hidden&&!!S.V"))
        await g.tap('#appMenuBtn'); await g.wait_for_timeout(200); await g.tap('#apClose'); await g.wait_for_timeout(300); ok('Close leaves no extra Back step',await g.evaluate("!OVH&&$('appDrawer').hidden"))
        # photo
        if await g.locator('#decPhoto').count():
            await g.evaluate("scrollTo(0,0)"); await g.tap('#decPhoto'); await g.wait_for_timeout(500); ok('photo opens',await g.locator('.lb-im img').is_visible()); await g.go_back(); await g.wait_for_timeout(300); ok('Back closes the photo',await g.evaluate("$('photoBox').hidden"))
        # map handle: drag taller, tap to switch
        h0=await g.evaluate("$('map').offsetHeight"); bx=await g.locator('#mapHandle').bounding_box(); x=bx['x']+bx['width']/2; y=bx['y']+bx['height']/2
        await g.mouse.move(x,y); await g.mouse.down(); await g.mouse.move(x,y+60,steps=4); await g.mouse.move(x,y+140,steps=4); await g.mouse.up(); await g.wait_for_timeout(200)
        h1=await g.evaluate("$('map').offsetHeight"); ok('dragging makes the map taller',abs(h1-h0-140)<8,(h0,h1)); vb=await g.evaluate("$('mapSvg').getAttribute('viewBox')")
        asp=await g.evaluate("VIEW.w/VIEW.h-$('mapSvg').clientWidth/$('mapSvg').clientHeight"); ok('map keeps its proportions',abs(asp)<0.01,asp)
        await g.locator('#mapHandle').tap(); await g.wait_for_timeout(200); h2=await g.evaluate("$('map').offsetHeight"); await g.locator('#mapHandle').tap(); await g.wait_for_timeout(200); h3=await g.evaluate("$('map').offsetHeight"); ok('tap switches short and tall',h2!=h3 and abs(max(h2,h3)-.64*860)<4 and abs(min(h2,h3)-.35*860)<4,(h2,h3))
        if h3>400: await g.locator('#mapHandle').tap(); await g.wait_for_timeout(200)
        # key
        await g.tap('#zKey'); ok('key opens',await g.locator('#mapKey').is_visible()); sy=await g.evaluate("scrollY"); await g.tap('#mapKeyX'); ok('key closes',not await g.locator('#mapKey').is_visible())
        # tapping the map from Travel: destination
        await g.evaluate("S.plan=[];renderPlan();centerOn(ME().at,260)"); 
        pt="""s=>{const r=$('mapSvg').getBoundingClientRect();return [r.left+(SX(s)-VIEW.x)/VIEW.w*r.width,r.top+(SY(s)-VIEW.y)/VIEW.h*r.height]}"""
        tgt=await g.evaluate("""()=>{const r=reachFrom(S.proj.end),here=S.proj.end.at;const c=[];for(let s=0;s<NS;s++)if(r.best[s]<Infinity&&s!==here){const x=(SX(s)-VIEW.x)/VIEW.w,y=(SY(s)-VIEW.y)/VIEW.h;if(x>.2&&x<.8&&y>.35&&y<.85&&Math.hypot(x-.5,y-.5)>.12)c.push(s)}return c[Math.floor(c.length/2)]}""")
        xy=await g.evaluate(pt,tgt); await g.touchscreen.tap(xy[0],xy[1]); await g.wait_for_timeout(1200)
        ok('tapping a station finds its trains',await g.evaluate("S.addTab==='travel'&&S.dest!=null&&!!S.routeRes"),await g.evaluate("[sn(S.dest),S.routeRes.list.length,(S.routeRes.msg||'').slice(0,80)]"))
        await g.screenshot(path='/tmp/ui/x1.png')
        # route planner by map taps
        await g.tap('#tabbar [data-tab=route]'); await g.wait_for_timeout(600); xy=await g.evaluate(pt,tgt); await g.touchscreen.tap(xy[0],xy[1]); await g.wait_for_timeout(300)
        ok('map tap sets To',await g.evaluate("S.rp.to!=null&&$('rpTo').value===sn(S.rp.to)"),await g.evaluate("$('rpTo').value"))
        await g.locator('#rpPickF').tap(); await g.wait_for_timeout(150); await g.touchscreen.tap(xy[0]+40,xy[1]-20); await g.wait_for_timeout(300); ok('then the start',await g.evaluate("S.rp.from!=null&&S.rp.pick===null"),await g.evaluate("[$('rpFrom').value,$('rpTo').value]"))
        await g.locator('#rpSwap').tap(); await g.wait_for_timeout(200); print('   swapped',await g.evaluate("[$('rpFrom').value,$('rpTo').value]")); await g.locator('#rpHere').tap(); await g.wait_for_timeout(200)
        await g.fill('#rpTo','Kumamoto'); await g.locator('#rpGo').tap(); await g.wait_for_function("S.rp&&!S.rp.busy&&(S.rp.out||S.rp.err)",timeout=60000); await g.wait_for_timeout(700); print('   route',await g.evaluate("[S.rp.err,S.rp.out&&S.rp.out.ms,$('rpOut').innerText.slice(0,300)]")); await g.screenshot(path='/tmp/ui/x2.png')
        # show on the map
        await g.tap('#tabbar [data-tab=chal]'); await g.wait_for_timeout(500); s=g.locator('[data-showc]')
        if not await s.count():
            for i in range(await g.locator('[data-selc]').count()):
                await g.locator('[data-selc]').nth(i).evaluate("x=>x.click()"); await g.wait_for_timeout(150)
                if await s.count(): break
        await s.first.scroll_into_view_if_needed(); await s.first.tap(); await g.wait_for_timeout(300); ok('challenge shown on the map',await g.evaluate("!!S.showC&&!$('mapNote').hidden&&document.querySelectorAll('.qdot').length>=0")); await g.screenshot(path='/tmp/ui/x3.png'); await g.locator('#mnX').tap(); ok('and hidden again',await g.evaluate("!S.showC&&$('mapNote').hidden"))
        # offline
        await ctx.set_offline(True); await g.reload(); await idle(g); await g.wait_for_function("S.V&&S.proj",timeout=60000); await g.wait_for_timeout(500); f=await g.evaluate("[...document.fonts].filter(f=>f.status==='loaded').map(f=>f.family+' '+f.weight)"); ok('opens offline with its fonts',len(f)>=5,f); await g.screenshot(path='/tmp/ui/x4.png')
        print('errors',[e for e in errs if 'ERR_INTERNET' not in e][:6]); await b.close()
asyncio.run(main())
