"""UI test bench (28 Dec 2026): open a build of the app, put it in a recorded decision, take screenshots.

    python3 build/offline_app.py /tmp/b && cd /tmp/b && python3 -m http.server 8772 &
    from lab import Lab, ST
    async with Lab(8772, 412, 860, 'light', 2, True) as L: await L.state('2', 43); await L.shot('name')

states1/2.json.gz: every decision of two races played bot against bot (Hard + Shinkansen 60, 61 states; Hard, 76):
ST['2'][43] plan in an unlocked prefecture, 42 card draw, 39 and 47 morning vote, 21 curse to answer, 0 setup, -1 finished.
states3: rules 25 (attempts that unfold), five races, every live stop and a quarter of the rest. states4: rules 26 (hidden attempts), four races;
'bot' is what the bot was attempting (hidden.py). live.py: those attempts played back.
sweep.py: all states x all tools x five screens, looking for script errors and anything sticking out sideways.
play.py N: N decisions tapped through the phone UI with the real referee, then finish, replay, records, verify.
ux.py: drafts, Back button, map handle, map taps, route planner, offline. Screenshots go to $LAB_OUT (default /tmp/ui)."""
import asyncio, gzip, json, os, sys, time
from playwright.async_api import async_playwright
HERE=os.path.dirname(os.path.abspath(__file__)); OUT=os.environ.get('LAB_OUT','/tmp/ui'); os.makedirs(OUT,exist_ok=True)
ST={n:json.load(gzip.open(os.path.join(HERE,'states%s.json.gz'%n))) for n in ('1','2','3','4')}
def info(s):
    V=s['V'] or {}; P=s['pub']; me=(P.get('teams') or {}).get('jeff') or {}
    return s['k'],V.get('t'),len(((V.get('mine') or {}).get('hand')) or (V.get('teams',{}).get('jeff',{}).get('hand')) or [])
INJECT="""s=>{S.pub=s.pub;S.race=s.pub.race;S.key=s.k==='setup'?null:'lab';S.keyB64='bGFi';S.V=s.V;S.ordersDoc=null;S.sentBody=null;S.editSent=false;S.plan=[];S.vote=[];S.keep=[];S.disc=[];S.respond=null;S.choose=null;S.routeRes=null;S.dest=null;S.destTxt='';S.preview=null;S.rp=null;S.rpPrev=null;S.reachHtml='';S.lvSent=null;S.lvDone=s.V&&s.V.last&&s.V.need!=='live'&&s.V.last.end>=s.V.t-30?s.V.last:null;if(typeof lpStop==='function')lpStop();S.sentNote=null;S.decErr=null;S.showC=null;S.planSig=undefined;
 if(s.V)S.V.mine=s.V.mine||((s.V.teams||{}).jeff);if(s.results)S.results=s.results;APP.ready=true;APP.race=s.pub.race;APP.docs={public:s.pub};S.selC=null;S.selH=null;S.stripFor=null;S.replay=null;if(ME()){const m=ME();S.addTab=m.unlocked.includes(spref(m.at))?'travel':'chal'}renderAll();window.scrollTo(0,isWide()?0:47);if(typeof afterOpen==='function')afterOpen()}"""
class Lab:
    def __init__(s,port=8771,w=412,h=860,scheme='light',dpr=2,touch=True): s.a=(port,w,h,scheme,dpr,touch)
    async def __aenter__(s):
        port,w,h,scheme,dpr,touch=s.a; s.p=await async_playwright().start(); s.b=await s.p.chromium.launch()
        s.ctx=await s.b.new_context(viewport={'width':w,'height':h},color_scheme=scheme,device_scale_factor=dpr,is_mobile=touch,has_touch=touch,service_workers='block')
        s.pg=await s.ctx.new_page(); s.errs=[]; s.pg.on('pageerror',lambda e:s.errs.append(str(e))); s.pg.on('console',lambda m:s.errs.append('console '+m.text) if m.type=='error' and 'worker' not in m.text and 'ERR_FAILED' not in m.text else None)
        await s.pg.route('**/worker.js',lambda r:r.fulfill(body='self.onmessage=()=>{}',content_type='text/javascript'))
        await s.pg.goto('http://localhost:%d/'%port); await s.pg.wait_for_function('Object.keys(APP.photos).length>0||false',timeout=20000); await s.pg.wait_for_timeout(300); return s
    async def __aexit__(s,*a): await s.b.close(); await s.p.stop()
    async def state(s,f,i): await s.pg.evaluate(INJECT,ST[f][i]); await s.pg.wait_for_timeout(350)
    async def shot(s,name,full=False,clip=None): await s.pg.screenshot(path=os.path.join(OUT,name+'.png'),full_page=full,clip=clip)
