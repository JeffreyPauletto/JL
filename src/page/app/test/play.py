import asyncio, os, random, sys, time, collections, json
from playwright.async_api import async_playwright
N=int(sys.argv[1]) if len(sys.argv)>1 else 45
PORT=int(os.environ.get('PORT',8772)); LEVEL=os.environ.get('LEVEL','medium'); RND=random.Random(int(os.environ.get('SEED',1)))
async def idle(g,t=180):
    t0=time.time()
    while time.time()-t0<t:
        st=await g.evaluate("({busy:APP.busy,ready:APP.ready,err:APP.err})")
        if st['err'] or (st['ready'] and not st['busy']): return st
        await asyncio.sleep(.1)
    return {'err':'timeout'}
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(); ctx=await b.new_context(viewport={'width':412,'height':860},device_scale_factor=1,is_mobile=True,has_touch=True,service_workers='block')
        g=await ctx.new_page(); errs=[]; g.on('pageerror',lambda e:errs.append(str(e))); g.on('console',lambda m:errs.append('console '+m.text) if m.type=='error' and 'ERR_FAILED' not in m.text else None)
        await g.route('**/photos/**',lambda r:r.abort())
        await g.goto('http://localhost:%d/'%PORT); print('ready',await idle(g)); 
        await g.tap('#apNoRaceNew'); await idle(g); await g.wait_for_timeout(300); await g.screenshot(path='/tmp/ui/p_setup.png')
        await g.tap('[data-join=%s]'%LEVEL); await g.wait_for_timeout(300); await idle(g)
        log=collections.Counter(); rej=[]; shown=[]; turns=[]; tab=lambda k:g.tap('#tabbar [data-tab=%s]'%k)
        async def tapv(sel,i=0):
            l=g.locator(sel).nth(i); await l.scroll_into_view_if_needed(timeout=4000); await l.tap(timeout=4000)
        async def send():
            # whichever Send is on the screen
            for s in ('#traySend','#sendPlan'):
                l=g.locator(s)
                if await l.count() and await l.is_visible() and await l.is_enabled(): await l.tap(timeout=4000); return True
            return False
        for n in range(N):
            if await g.evaluate("S.pub.phase")!='running': break
            await g.wait_for_function("S.V&&myTurn()&&!ordersSent()",timeout=60000)
            if await g.evaluate("!!S.lp"):
                log['playback']+=1; t0=time.time()
                if RND.random()<.3 and await g.locator('#lvSkip').count(): await g.locator('#lvSkip').tap(timeout=4000); log['skip']+=1
                await g.wait_for_function("!S.lp",timeout=60000); shown.append(time.time()-t0)
            need=await g.evaluate("S.V.need"); e=await g.evaluate("S.V.errors"); y=await g.evaluate("window.scrollY")
            if e: rej.append((n,e))
            log[need]+=1
            try:
                if need=='vote':
                    k=await g.evaluate("Math.min(C.VOTES,S.pub.board.length)")
                    for i in range(k): await g.locator('[data-vote]').nth(i).evaluate("x=>x.closest('label').scrollIntoView({block:'nearest',inline:'center'})"); await g.locator('label:has([data-vote])').nth(i).tap(timeout=4000)
                    t=g.locator('#trayDec'); 
                    if await t.count() and await t.is_visible(): await t.tap(); log['tray vote']+=1
                    else: await tapv('#sendVote')
                elif need=='pick':
                    c=await g.locator('[data-keep]').count(); k=await g.evaluate("Math.min(S.V.pick.n,S.V.pick.drawn.length)")
                    for i in range(min(c,k)): await g.locator('label:has([data-keep])').nth(i).tap(timeout=4000)
                    ov=await g.evaluate("ME().hand.length+S.keep.length-C.HAND_MAX")
                    for i in range(max(0,ov)): await g.locator('label:has([data-disc])').nth(i).evaluate("x=>x.scrollIntoView({block:'nearest',inline:'center'})"); await g.locator('label:has([data-disc])').nth(i).tap(timeout=4000); log['discard']+=1
                    await tapv('#sendPick')
                elif need=='live':
                    if log['live'] in (2,5,8): await g.screenshot(path='/tmp/ui/p_live%d.png'%log['live'])
                    ids=await g.evaluate("lvChoices(S.V.live,S.V.opts).map(c=>c.id)"); why=await g.evaluate("S.V.opts.why[0]"); log['why '+why]+=1
                    w=[{'go':6,'stop':1,'auto':.5,'more':1.5,'card':1.5}.get(x,2.5 if x[:2]=='mv' else 1.2) for x in ids]; i=RND.choices(range(len(ids)),w)[0]
                    if ids[i]=='more':
                        await tapv('[data-lv]',i); await g.wait_for_timeout(120); ids=await g.evaluate("lvChoices(S.V.live,S.V.opts).map(c=>c.id)"); log['more']+=1; i=RND.randrange(len(ids))
                    sure=await g.evaluate("i=>!!lvChoices(S.V.live,S.V.opts)[i].sure",i); log['lv '+ids[i][:3]]+=1
                    await tapv('[data-lv]',i)
                    if sure: await g.wait_for_timeout(120); await tapv('[data-lv]',i)
                elif need=='respond':
                    await tapv('label.item:has([data-resp=""])'); await tapv('#sendResp')
                else:
                    locked=await g.evaluate("!S.proj.end.U.has(spref(S.proj.end.at))"); done=False
                    if locked:
                        await tab('chal'); await g.wait_for_timeout(250)
                        ok=await g.evaluate("(()=>{const c=[...document.querySelectorAll('[data-selc]')].find(b=>b.querySelector('.st-ok'));return c?c.dataset.selc:null})()")
                        if ok:
                            await g.tap('[data-selc=%s]'%ok); await g.wait_for_timeout(350); await tapv('[data-addc]:enabled'); done=True; log['attempt']+=1
                        else:
                            f=g.locator('.cdet .do [data-dest]')
                            if await f.count():
                                await f.first.scroll_into_view_if_needed(); await f.first.tap(); await g.wait_for_timeout(500)
                                if await g.locator('[data-addr]').count():
                                    await tapv('[data-addr]'); await g.wait_for_timeout(300); log['ride in']+=1; done=True
                                    a=g.locator('[data-addc]:enabled')
                                    if await g.evaluate("S.addTab")=='chal' and await a.count(): await a.first.scroll_into_view_if_needed(); await a.first.tap(); log['ride+attempt']+=1
                    else:
                        await tab('travel'); await g.wait_for_timeout(200); await tapv('#reach'); await g.wait_for_timeout(400)
                        d=g.locator('#reachOut [data-dest]'); c=await d.count()
                        if c:
                            # the most northern of the reachable new prefectures
                            i=await g.evaluate("(()=>{let b=0,m=-1;[...document.querySelectorAll('#reachOut [data-dest]')].forEach((x,i)=>{const l=ST[+x.dataset.dest][2];if(l>m){m=l;b=i}});return b})()")
                            await d.nth(i).scroll_into_view_if_needed(); await d.nth(i).tap(); await g.wait_for_timeout(500)
                            if await g.locator('[data-addr]').count():
                                await tapv('[data-addr]'); await g.wait_for_timeout(300); done=True; log['ride out']+=1
                                a=g.locator('[data-addc]:enabled')
                                if await g.evaluate("S.addTab")=='chal' and await a.count(): await a.first.scroll_into_view_if_needed(); await a.first.tap(); log['ride+attempt']+=1
                    if not done:
                        await tab('wait'); await g.wait_for_timeout(200); await tapv('#addBody [data-w]'); log['night']+=1
                    await g.wait_for_timeout(250)
                    if n in (3,9): await g.screenshot(path='/tmp/ui/p_%d.png'%n)
                    if not await send(): 
                        await g.screenshot(path='/tmp/ui/p_stuck.png'); print('no send',n,await g.evaluate("[S.plan.length,S.proj&&S.proj.errs,SENDVIS]")); break
            except Exception as ex:
                await g.screenshot(path='/tmp/ui/p_fail.png'); print('FAIL',n,need,str(ex)[:300]); break
            t0=time.time(); await g.wait_for_timeout(100); r=await idle(g); turns.append(time.time()-t0)
            if r['err']: print('ERR',n,need,r); break
        print('played',dict(log),'rejected',rej[:4]); print('turns: mean %.1f s, longest %.1f s; playbacks: %d, mean %.1f s, longest %.1f s'%(sum(turns)/max(1,len(turns)),max(turns+[0]),len(shown),sum(shown)/max(1,len(shown)),max(shown+[0]))); print(await g.evaluate("[S.pub.phase,fmtT(S.pub.now),ME().unlocked.length,BOT().unlocked.length,ME().hand.length]")); print('js errors',errs[:6])
        await g.screenshot(path='/tmp/ui/p_mid.png')
        # the bot plays the rest for both sides
        await g.evaluate("()=>{window.FIN=[];setInterval(()=>{if(S.pub&&S.pub.phase==='finished'&&S.lp){const d=$('decide').innerText.split('\\n').filter(Boolean).slice(0,3).join(' / ');if(!FIN.length||FIN[FIN.length-1]!==d)FIN.push(d)}},60)}")
        t0=time.time(); k=0
        while await g.evaluate("S.pub.phase")=='running' and time.time()-t0<420:
            await g.wait_for_function("S.V&&myTurn()",timeout=60000); await g.evaluate("lpStop()")
            await g.evaluate("async()=>{const d=await wcall('bot_orders',{race:APP.race,key_b64:S.keyB64});await S.db.doc('race/orders').set(d)}"); await asyncio.sleep(.05); r=await idle(g); k+=1
            if r['err']: print('ERR rest',r); break
        await g.wait_for_function("!S.lp",timeout=60000); await idle(g); print('the last ride, as played:',await g.evaluate("FIN")); await g.wait_for_timeout(500)
        print('rest',k,await g.evaluate("[S.pub.phase,S.pub.result,APP.finOf[S.race]]"))
        await g.evaluate("window.scrollTo(0,0)"); await g.screenshot(path='/tmp/ui/p_fin.png')
        l=g.locator('#decide [data-replay]')
        if await l.count(): await l.tap(); await g.wait_for_timeout(2500); await g.screenshot(path='/tmp/ui/p_replay.png'); await g.tap('#rpExit')
        await g.tap('#finSeason'); await idle(g); await g.wait_for_timeout(1500); await g.screenshot(path='/tmp/ui/p_season.png'); await g.tap('#appSeasonClose')
        await g.tap('#finAch'); await idle(g); await g.wait_for_timeout(1500); await g.screenshot(path='/tmp/ui/p_ach.png'); await g.tap('#appSeasonClose')
        NF=await g.evaluate("document.querySelectorAll('[data-fin]').length"); L0=await g.evaluate("APP.finOf[S.race].ach.length+APP.finOf[S.race].rec.length")
        for k in range(NF): await g.locator('[data-fin]').nth(k).tap()
        await g.wait_for_timeout(150); await g.screenshot(path='/tmp/ui/p_fin_open.png',full_page=True); print('rows',NF,'of',L0,'all open',await g.evaluate("[...document.querySelectorAll('.fa-d')].every(d=>!d.hidden&&d.querySelectorAll('dd').length>=3)"))
        print(await g.evaluate("[...document.querySelectorAll('.fa li')].map(l=>l.innerText.replace(/\\n+/g,' | ')).join('\\n')"))
        for k in range(NF): await g.locator('[data-fin]').nth(k).tap()
        a0=await g.evaluate("$('decide').innerText"); await g.reload(); await g.wait_for_function("APP.ready&&S.pub&&S.pub.phase==='finished'&&APP.finOf[S.race]",timeout=90000); await g.wait_for_timeout(300)
        print('same finish screen when opened again',a0==await g.evaluate("$('decide').innerText")); print(a0[:900])
        v=await g.evaluate("wcall('verify',{race:APP.race})"); print('verify',str(v)[:200]); print('js errors',errs[:6]); await b.close()
asyncio.run(main())
