"""Bench for attempts that unfold (29 Dec 2026): shows recorded decisions of a rules-25 race (tests/t_live_ref.py writes them to
/tmp/lab/states_<race>.json) in the page: the stop itself, the playback and the end of an attempt.

    python3 page/app/test/live.py shots <race> [w h scheme]     every live stop and every finished attempt, as pictures
    python3 page/app/test/live.py play <race>                   plays all of them back, looking for script errors"""
import asyncio, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lab import Lab, OUT
SET = """([s,prev,play])=>{const key=S.race;S.pub=s.pub;S.race=s.pub.race;S.key='lab';S.keyB64='bGFi';S.V=s.V;S.ordersDoc=null;S.sentBody=null;S.editSent=false;S.plan=[];S.vote=[];S.keep=[];S.disc=[];S.respond=null;S.choose=null;S.routeRes=null;S.preview=null;S.rp=null;S.sentNote=null;S.decErr=null;S.showC=null;S.planSig=undefined;S.lvSent=null;S.sending=false;
 APP.ready=true;APP.race=s.pub.race;APP.docs={public:s.pub};S.selC=null;S.selH=null;S.stripFor=null;S.replay=null;
 if(prev){const A=prev.live||prev.last;lsSet('jljn-lv-'+S.race,JSON.stringify({t:prev.t,k:A?A.t0+'|'+A.c:'',n:A?A.ev.length:0,o:prev.oseq||0,dn:0}))}else lsSet('jljn-lv-'+S.race,JSON.stringify({t:0,k:'',n:0,o:-1,dn:0}));
 const m=ME0();if(m){S.addTab=m.unlocked.includes(spref(m.at))?'travel':'chal';centerOn(prev&&prev.at0!=null?prev.at0:m.at,500)}lpStart();if(!play)lpStop();renderAll();window.scrollTo(0,isWide()?0:47);return S.lp?S.lp.segs.map(x=>x.tv?'travel '+x.from+'-'+x.to:x.A.c+':'+x.n+'/'+x.A.ev.length):null}"""


async def main(a):
    sts = json.load(open('/tmp/lab/states_%s.json' % a[1]))
    w, h, scheme = (int(a[2]), int(a[3]), a[4]) if len(a) > 4 else (412, 860, 'light')
    async with Lab(int(os.environ.get('PORT', 8772)), w, h, scheme, 2 if w < 700 else 1, w < 700) as L:
        n = 0
        if a[0] == 'shots':
            await L.pg.add_style_tag(content='.mapcol,.top{position:static!important}')
        for i, s in enumerate(sts):
            V, prev = s['V'], sts[i - 1]['V'] if i else None
            if a[0] == 'shots':
                last = V.get('last') if prev and json.dumps(V.get('last')) != json.dumps(prev.get('last')) and not (V.get('last') or {}).get('quit') else None
                if V['need'] != 'live' and not last:
                    continue
                await L.pg.evaluate(SET, [s, prev, False])
                await L.pg.wait_for_timeout(250)
                A = V['live'] if V['need'] == 'live' else last
                nm = 'L/%s_%03d_%s_%s_%s' % (a[1], i, V['need'], A['k'], A['c'])
                await L.pg.locator('#decide').screenshot(path=os.path.join(OUT, nm + '.png'))
                n += 1
            else:
                r = await L.pg.evaluate(SET, [s, prev, True])
                if r:
                    n += 1
                    await L.pg.wait_for_function('!S.lp', timeout=30000)
                    x = await L.pg.evaluate("document.documentElement.scrollWidth-innerWidth")
                    if x > 0:
                        print('sideways', i, x)
                    if L.errs:
                        print(i, r, L.errs[:3]); L.errs.clear()
        print(n, 'shown; script errors:', L.errs[:5])

if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
