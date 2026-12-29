"""Are the odds the page shows before each try the ones the referee used for it? And do the choices at a stop agree with the
referee's own numbers?  python3 page/app/test/odds.py race [race ...]   (races from tests/t_live_ref.py)"""
import asyncio, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lab import Lab
JS = """S=>{const out={n:0,bad:[],go:0,gobad:[],lines:[]};for(const s of S){window.S.pub=s.pub;window.S.V=null;for(const A of [s.V.live,s.V.last]){if(!A||!A.ev)continue;const par=lvPar(A.c,A.site!=null?A.site:-1);if(!par)continue;
  if(A.k==='prac'||A.k==='spots')A.ev.forEach((e,i)=>{if(e[1]!=='x'&&e[1]!=='o')return;const p=lvNextP(A,A.ev.slice(0,i),par);out.n++;if(p==null||Math.abs(p-e[2])>.0006)out.bad.push([A.c,i,e,p,A.m,A.x0])});
  for(let i=0;i<A.ev.length;i++){const t=lvSay(A,A.ev[i][0]);if(!t||/undefined|null|NaN/.test(t))out.lines.push([A.c,A.ev[i],t])}}
  if(s.V.need==='live'&&s.V.opts.go&&(s.V.live.k==='prac'||s.V.live.k==='spots')){const p=lvNextP(s.V.live,s.V.live.ev,lvPar(s.V.live.c,s.V.live.site));out.go++;if(Math.abs(p-s.V.opts.go.p)>.0006)out.gobad.push([s.V.live.c,p,s.V.opts.go.p])}}
  return out}"""


async def main():
    async with Lab(int(os.environ.get('PORT', 8772)), 412, 860) as L:
        for r in sys.argv[1:]:
            await L.pg.evaluate("window.S=S"); x = await L.pg.evaluate(JS, json.load(open('/tmp/lab/states_%s.json' % r)))
            print(r, x['n'], 'tries, odds different:', len(x['bad']), x['bad'][:3], '| stops', x['go'], 'different', x['gobad'][:3], '| empty lines', x['lines'][:4], L.errs[:2])

asyncio.run(main())
