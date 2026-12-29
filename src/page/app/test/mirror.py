"""Do the page's own sums agree with the referee's? (rules 25)  Random challenges, stations and times: which options there are,
how long they take on average and at the least, and whether an attempt may start.  python3 page/app/test/mirror.py [N]"""
import asyncio, json, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path[:0] = [HERE, os.path.join(ROOT, 'engine')]
import game as G
from lab import Lab
N = int(sys.argv[1]) if len(sys.argv) > 1 else 6000
D = G.Data(ROOT); D.live = json.load(open(os.path.join(ROOT, 'data', 'live.json')))['ch']; D._lvc = {}
g = G.Game.initial(D, G.Rand(b'y' * 32), 'm', 'medium', 'jn-rules-25')
rnd = random.Random(int(os.environ.get('SEED', 5)))
jobs, want = [], []
ids = sorted(D.chals)
by = {k: [c for c in ids if D.live.get(c, {}).get('k') == k] for k in ('trains', 'visit', 'spots', 'step')}
while len(jobs) < N:
    cid = rnd.choice(ids) if rnd.random() < .5 else rnd.choice(by[rnd.choice(list(by))])
    s = rnd.randrange(len(D.st)); t = rnd.randrange(5) * 1440 + rnd.randrange(480, 1199)
    op = G.options_at(D, cid, s)
    if not op and rnd.random() < .85:
        continue
    r = []
    for o in op:
        par = g.lv_par(cid, o[0])
        x = G.lv_total(D, par, cid, o, s, t) if par else None
        r.append([o[0], o[1], o[4], round(x[0], 3) if x else None, x[1] if x else None, g.chal_time_check(cid, o, s, t, g.day_bounds(t)[1]) is None])
    jobs.append([cid, s, t]); want.append(r)


async def main():
    async with Lab(int(os.environ.get('PORT', 8772)), 412, 860) as L:
        got = await L.pg.evaluate("""J=>{S.pub={live:true,teams:null};S.V=null;return J.map(([c,s,t])=>optionsAt(c,s).map(o=>{const p=lvPar(c,o[0]),x=p?lvTotal(c,o,s,t):null;
            return [o[0],o[1],o[4],x?Math.round(x[0]*1000)/1000:null,x?x[1]:null,!chalTimeCheck(c,o,s,t,bounds(t)[1])]}))}""", jobs)
        bad = 0
        for j, a, b in zip(jobs, want, got):
            ok = len(a) == len(b) and all(x[:3] == y[:3] and x[4:] == y[4:] and (x[3] is None) == (y[3] is None) and (x[3] is None or abs(x[3] - y[3]) <= max(.35, .012 * x[3])) for x, y in zip(a, b))
            if not ok:
                bad += 1
                if bad < 9:
                    print(j, D.sname(j[1]), D.live.get(j[0], {}).get('k'), '\n   ref ', a, '\n   page', b)
        print(len(jobs), 'compared,', sum(len(a) for a in want), 'options, different:', bad, 'script errors', L.errs[:2])

asyncio.run(main())
