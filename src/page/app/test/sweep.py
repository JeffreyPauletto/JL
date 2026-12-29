import asyncio, sys, json, collections
from lab import Lab, ST, INJECT
STEP=int(sys.argv[1]) if len(sys.argv)>1 else 1   # every STEPth state
FILES=sys.argv[2].split(',') if len(sys.argv)>2 else ('1','2','3','4')
CHK="""()=>{const W=innerWidth,out=[];if(document.documentElement.scrollWidth>W+0.5)out.push('page wider: '+document.documentElement.scrollWidth);
 for(const e of document.querySelectorAll('.top *, .desk *, .tray *, .tabbar *')){if(e.closest('.strip')||e.closest('.tabs')||e.closest('.tscroll')||e.closest('.sr')||e.closest('svg')||e.closest('.via')||e.classList.contains('sr'))continue;const r=e.getBoundingClientRect();if(!r.width||!r.height)continue;if(r.right>W+1||r.left<-1){out.push(e.tagName+'.'+e.className+' '+Math.round(r.left)+'-'+Math.round(r.right)+' '+(e.textContent||'').slice(0,40));break}}
 // text cut off inside buttons and the board
 for(const e of document.querySelectorAll('.btn,.tabbar button,.bclock span,.jc-foot span,.jc-kind')){if(e.scrollWidth>e.clientWidth+1&&e.clientWidth>0&&getComputedStyle(e).display!=='inline')out.push('cut '+e.className+': '+e.textContent.slice(0,40)+' '+e.scrollWidth+'>'+e.clientWidth)}
 return out}"""
async def run(w,h,touch,sch):
    seen=collections.Counter(); n=0
    async with Lab(8772,w,h,sch,1,touch) as L:
        g=L.pg
        for f in FILES:
            for i,s in list(enumerate(ST[f]))[::STEP]:
                await g.evaluate(INJECT,s); n+=1
                for r in await g.evaluate(CHK): seen[(f,i,'start',r)]+=1
                if await g.evaluate("planOn()"):
                    for t in ('travel','chal','cards','wait','route'):
                        await g.evaluate("t=>openTool(t,false)",t)
                        if t=='travel' and i%4==0: await g.evaluate("reachToday()")
                        for r in await g.evaluate(CHK): seen[(f,i,t,r)]+=1
                elif await g.evaluate("S.V&&S.V.need==='live'"):
                    for k in range(3):
                        b=g.locator('[data-lv]'); m=await b.count()
                        if k<m: await g.evaluate("k=>{const c=lvChoices(S.V.live,S.V.opts)[k];if(c.sure||c.more){S.lvArm=c.id;S.lvMore=true;renderDecideInner()}}",m-1-k)
                        for r in await g.evaluate(CHK): seen[(f,i,'live%d'%k,r)]+=1
                    await g.evaluate("S.lvMore=false;S.lvArm=null")
                if L.errs: print('ERR',w,f,i,L.errs[:3]); L.errs.clear()
    out=collections.Counter(); ex={}
    for (f,i,t,r),c in seen.items(): out[(t,r[:60])]+=1; ex.setdefault((t,r[:60]),(f,i))
    print(w,h,sch,n,'states;',len(out),'kinds of finding')
    for k,c in out.most_common(14): print('   ',c,k,ex[k])
async def main():
    await asyncio.gather(run(412,860,True,'light'),run(360,640,True,'dark'),run(860,412,True,'light'),run(1440,900,False,'light'),run(1024,768,False,'dark'))
asyncio.run(main())
