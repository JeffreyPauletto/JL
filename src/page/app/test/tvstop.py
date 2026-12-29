"""Travel playback interrupted (29 Dec 2026): dragging the map, zooming, Skip ahead, a replay or another race opened mid-ride, the
phone turned, no motion wanted. Needs /tmp/lab/states_h1.json (tests/t_live_ref.py h1 medium).  python3 page/app/test/tvstop.py"""
import asyncio, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lab import Lab, OUT
from live import SET
P = int(os.environ.get('PORT', 8772))


async def main():
    sts = json.load(open('/tmp/lab/states_h1.json')); ok = True

    def say(n, c, x=''):
        nonlocal ok
        ok &= bool(c); print('PASS' if c else 'FAIL', n, x if not c else '')
    async def start(g, i=3):
        pv = dict(sts[i - 1]['V']); pv['at0'] = pv['mine']['where']['at']
        s = await g.evaluate(SET, [sts[i], pv, True]); await g.wait_for_timeout(900); return s
    async with Lab(P, 412, 860, 'light', 1, True) as L:
        g = L.pg
        await start(g); t = await g.evaluate('S.lp.x')
        await g.evaluate("()=>{const m=$('mapSvg'),r=m.getBoundingClientRect(),e=(t,x,y)=>m.dispatchEvent(new PointerEvent(t,{pointerId:7,clientX:r.left+x,clientY:r.top+y,bubbles:true}));e('pointerdown',200,150);e('pointermove',260,190);e('pointerup',260,190)}")
        v = await g.evaluate('[VIEW.x,VIEW.y,VIEW.w]'); await g.wait_for_timeout(500)
        say('dragging keeps your view and the ride goes on', await g.evaluate('S.lp.held&&S.lp.x') > t and v == await g.evaluate('[VIEW.x,VIEW.y,VIEW.w]'))
        await g.tap('#lvSkip'); await g.wait_for_timeout(300)
        say('skip ends it, the view you chose stays', await g.evaluate('!S.lp') and v == await g.evaluate('[VIEW.x,VIEW.y,VIEW.w]'))
        say('at the end you are where you are', await g.evaluate("$('gMove').innerHTML===''&&ME().at===S.V.mine.where.at&&document.querySelectorAll('#gDyn .mk').length===2"))
        await start(g); await g.evaluate("()=>{const D=S.V.mine.where.at;centerOn(D,120)}"); w0 = 120
        await start(g, 5) if False else None
        await g.evaluate('lpStop()'); await g.evaluate("centerOn(S.V.mine.where.at,90)")
        pv = dict(sts[2]['V']); await g.evaluate("([p])=>{lsSet('jljn-lv-'+S.race,JSON.stringify({t:p,k:'',n:0,o:0,dn:0}));centerOn(ME0().trail[0][1],90);lpStart();renderAll()}", [sts[2]['V']['t']])
        await g.wait_for_timeout(700); wm = await g.evaluate('VIEW.w'); await g.tap('#lvSkip'); await g.wait_for_function('!S.lp&&!viewRaf'); w1 = await g.evaluate('[VIEW.w,wellOn(SX(ME().at),SY(ME().at),SX(ME().at),SY(ME().at))]')
        say('zooms out for a long ride and back to your zoom', wm > 200 and abs(w1[0] - 90) < 1 and w1[1], [wm, w1])
        await start(g); await g.evaluate("()=>{S.results=[{race:'x1',start:480,end:900,result:{winner:'jeff'},news:[],teams:{jeff:{trail:[[480,0,null]],unlocks:[],attempts:[]},claude:{trail:[[480,0,null]],unlocks:[],attempts:[]}}}];startReplay('x1')}"); await g.wait_for_timeout(300)
        say('a replay takes over', await g.evaluate("!S.lp&&!!S.replay&&$('gMove').innerHTML===''")); await g.evaluate('stopReplay()')
        await start(g); await g.evaluate("()=>{S.pub=Object.assign({},S.pub,{race:'other'});onPub()}"); await g.wait_for_timeout(300)
        say('another race stops it', await g.evaluate("!S.lp&&$('gMove').innerHTML===''"))
        await start(g); await g.set_viewport_size({'width': 860, 'height': 412}); await g.wait_for_timeout(600); await L.shot('tv_land')
        say('phone turned', await g.evaluate("!!S.lp&&$('gMove').innerHTML.length>50&&document.documentElement.scrollWidth<=innerWidth"))
        await g.emulate_media(reduced_motion='reduce'); await start(g); say('no motion wanted: straight to the decision', await g.evaluate('!S.lp'))
        say('no script errors', not L.errs, L.errs[:3])
    async with Lab(P, 1360, 860, 'light', 1, False) as L:
        await start(L.pg); await L.pg.wait_for_timeout(1500); await L.shot('tv_wide'); say('wide', not L.errs, L.errs[:3])
    print('PASS' if ok else 'FAIL')
asyncio.run(main())
