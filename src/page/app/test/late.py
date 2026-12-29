"""An arrival just before 20:00 whose transfer ends after it (28 Dec 2026): the attempt added there must run the next morning,
not break the plan at once. Also: a plan that ends in the same minute does not stay drafted. Usage: late.py [port]"""
import asyncio, sys, time
from playwright.async_api import async_playwright
PORT=int(sys.argv[1]) if len(sys.argv)>1 else 8772
async def idle(g,t=60):
    t0=time.time()
    while time.time()-t0<t:
        st=await g.evaluate("({busy:APP.busy,ready:APP.ready,err:APP.err})")
        if st['err'] or (st['ready'] and not st['busy']): return st
        await asyncio.sleep(.1)
    return {'err':'timeout'}
INFO="[fmtS(S.V.t),fmtS(S.V.ready),S.V.need,S.V.reason,sn(ME().at),S.plan.map(stepText)]"
FIND="""()=>{for(let T=17*60;T<=19*60+30;T+=10){S.plan=[{op:'wait',until:dayOf(S.V.t)*DAY+T}];project();const E=S.proj.end;const res=raptor(E.at,Math.max(E.t,E.ready),routeOpts(E,false));
  for(let s=0;s<NS;s++){const a=res.best[s]%DAY;if(res.best[s]<Infinity&&s!==E.at&&dayOf(res.best[s])===dayOf(S.V.t)&&a>=19*60+50&&a<20*60&&a+ST[s][8]>20*60&&S.pub.board.some(c=>optionsAt(c,s).length&&!CH[c].needs_card&&CH[c].where.kind!=='ferry')){
    S.dest=s;S.useSk=false;findRoutes();const i=S.routeRes.list.findIndex(R=>R.legs[R.legs.length-1].arr===res.best[s]);if(i>=0){addRoute(i);return [sn(s),fmtS(res.best[s]),S.proj.errs]}}}}S.plan=[];renderPlan();return null}"""
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(); g=await (await b.new_context(viewport={'width':412,'height':860},is_mobile=True,has_touch=True,service_workers='block')).new_page(); errs=[]; g.on('pageerror',lambda e:errs.append(str(e)))
        await g.route('**/photos/**',lambda r:r.abort()); await g.goto('http://localhost:%d/'%PORT); await idle(g)
        await g.evaluate("newRace()"); await g.wait_for_timeout(400); await idle(g); await g.wait_for_timeout(200); await g.tap('[data-join=easy]'); await g.wait_for_timeout(300); await idle(g)
        f=await g.evaluate(FIND); print('ride',f); assert f
        await g.evaluate("sendPlanNow()"); await g.wait_for_timeout(300); await idle(g); await g.wait_for_function("S.V&&myTurn()&&!ordersSent()&&!S.lp"); print('there ',await g.evaluate(INFO))
        await g.evaluate("openTool('chal',true)"); await g.wait_for_timeout(500); await g.evaluate("document.querySelector('[data-addc]:enabled').click()"); await g.wait_for_timeout(200); print('drafted',await g.evaluate(INFO)); await g.screenshot(path='/tmp/ui/late.png')
        await g.evaluate("sendPlanNow()"); await g.wait_for_timeout(300); await idle(g); await g.wait_for_function("S.V&&myTurn()&&!ordersSent()&&!S.lp"); r=await g.evaluate(INFO); print('next  ',r); print('PASS' if r[2]=='vote' and r[0].startswith('D2') else 'FAIL','the night passes')
        await g.evaluate("""async()=>{S.vote=S.pub.board.filter(c=>!(S.V.plan||[]).some(s=>s.c===c)).slice(0,3);renderDecide();$('sendVote').click()}"""); await g.wait_for_timeout(300); await idle(g); await g.wait_for_function("S.V&&myTurn()&&!ordersSent()&&!S.lp"); print('then  ',await g.evaluate(INFO),await g.evaluate("(S.V.log||[]).slice(-3).map(e=>fmtS(e.t)+' '+e.msg)"))
        print('errors',errs); await b.close()
asyncio.run(main())
