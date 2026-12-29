# the finish screen with chosen contents: python finish.py; the race is a staged one, only APP.finOf and the result are set by hand
import asyncio, os, json
from playwright.async_api import async_playwright
PORT=int(os.environ.get('PORT',8772)); OUT=os.environ.get('OUT','/tmp/ui')
A=lambda i,n,t,g,r,x,b:dict(id=i,name=n,tier=t,group=g,rule=r,text=x,before=b)
P=lambda r,pl,v:dict(race=r,who='Jeff' if pl=='jeff' else 'Bot',pl=pl,value=v)
R=lambda t,a,pls,v,d,new,prev:dict(title=t,about=a,kind='most',pls=pls,value=v,detail=d,new=new,prev=prev)
MIX=dict(first=False,ach=[
 A('x1','A Made-up Gold','gold','Speed','Do something quick, for the test of a rule that runs over more than one line of a phone.','day 6 20:15',[]),
 A('x2','A Made-up Silver','silver','Cards','Win with a hand of six.','six cards at Sapporo',[]),
 A('x3','Winner','bronze','Racing','Win a race.','by 2 h 10 min',['j3','j6','j9']),
 A('x4','Regular','bronze','Racing','Finish a race.','Day 7 17:17',['j%d'%i for i in range(1,24)])],
 rec=[R('Most stations passed through','Different stations where a train the team was on stopped.',['jeff'],'460','',True,[P('j20','claude','392')]),
 R('Slowest finish','The latest arrival in Wakkanai.',['claude'],'Day 10 17:17','',True,[P('j2','jeff','Day 10 16:06'),P('j2','claude','Day 10 16:06')]),
 R('Quickest completion','The shortest time from starting a challenge to being back at the station with it done.',['jeff','claude'],'5 min','“Eat One of Your Cards” at Ashiya',False,[P('j%d'%i,'claude','5 min') for i in range(1,20)]),
 R('Most tries in one attempt','The longest single attempt, by tries.',['claude'],'113 tries','',False,[P('j24','jeff','113 tries')])])
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch()
        for w,h,dark in ((412,860,0),(412,860,1),(344,760,0),(1280,860,0)):
            ctx=await b.new_context(viewport={'width':w,'height':h},is_mobile=w<800,has_touch=True,service_workers='block',color_scheme='dark' if dark else 'light')
            g=await ctx.new_page(); errs=[]; g.on('pageerror',lambda e:errs.append(str(e))); await g.route('**/photos/**',lambda r:r.abort())
            await g.goto('http://localhost:%d/'%PORT); await g.wait_for_function("APP.ready&&!APP.busy",timeout=120000)
            await g.tap('#apNoRaceNew'); await g.wait_for_timeout(400); await g.tap('[data-join=easy]'); await g.wait_for_function("S.pub&&S.V&&!APP.busy",timeout=120000)
            for name,F in (('mix',MIX),('none',dict(first=False,ach=[],rec=[])),('first',dict(first=True,ach=MIX['ach'][:1],rec=[]))):
                await g.evaluate("""F=>{S.finOpen.clear();S.pub.phase='finished';S.pub.result={t:9000,winner:'jeff'};S.pub.done={jeff:9000,claude:9130};APP.finOf[S.pub.race]=F;S.results=[{race:S.pub.race}];S.lp=null;renderDecideInner()}""",F)
                n=await g.locator('[data-fin]').count(); assert n==len(F['ach'])+len(F['rec']),n
                async def shot(k):
                    # the panel alone, whole
                    await g.evaluate("""()=>{const c=document.getElementById('decide').cloneNode(true);c.id='shot';c.style.cssText='position:fixed;left:0;top:0;width:'+document.getElementById('decide').offsetWidth+'px;max-height:none;overflow:visible;z-index:9999;background:var(--panel)';document.body.append(c)}""")
                    box=await g.evaluate("document.getElementById('shot').getBoundingClientRect().toJSON()"); await g.set_viewport_size({'width':w,'height':max(h,int(box['height'])+2)})
                    await g.locator('#shot').screenshot(path=f'{OUT}/f_{name}_{k}_{w}{"d" if dark else ""}.png'); await g.evaluate("document.getElementById('shot').remove()"); await g.set_viewport_size({'width':w,'height':h})
                await shot('shut')
                for k in range(n):
                    l=g.locator('#decide [data-fin]').nth(k); await l.scroll_into_view_if_needed(); await l.tap()
                assert await g.evaluate("[...document.querySelectorAll('#decide .fa-d')].every(d=>!d.hidden)")
                over=await g.evaluate("[...document.querySelectorAll('#decide .fa-r *,#decide .fa-d *')].filter(e=>e.scrollWidth>e.clientWidth+1&&getComputedStyle(e).display!='inline').map(e=>e.innerText.slice(0,40))")
                if n: await shot('open')
                # keyboard: the first line shuts with Enter and keeps the focus
                if n:
                    await g.locator('#decide [data-fin]').first.focus(); await g.keyboard.press('Enter'); assert await g.evaluate("document.activeElement.getAttribute('aria-expanded')")=='false'
                print(w,'dark' if dark else 'light',name,'lines',n,'overflow',over,'page wide',await g.evaluate("document.documentElement.scrollWidth>innerWidth"),'errors',errs)
            await ctx.close()
asyncio.run(main())
