"""Tries and misses in the log (app 1.13): the page's count against the referee's own number for every attempt of recorded races,
then a long run of misses made up for the screens.      python3 page/app/test/tries.py h1 h2 h3 h4        PORT=8772 OUT=/tmp/ui"""
import asyncio, copy, json, os, random, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lab import Lab
from live import SET
OUT = os.environ.get('OUT', '/tmp/ui'); ok = True
def check(w, c, x=''):
    global ok; ok &= bool(c); print('PASS' if c else 'FAIL', w, x if not c else '')
def miss(ev, k):                       # as Game.lv_luck counts them
    m = sum(1 for e in ev if e[1] in ('x', 'shut') or e[1] == 'tr' and not e[4])
    if k in ('step', 'streak'):
        st = [e[2] for e in ev if e[1] in ('at', 's')]; m += sum(1 for x, y in zip(st, st[1:]) if y < x)
    return m
async def main(races):
    async with Lab(int(os.environ.get('PORT', 8772)), 412, 860, 'light', 1, True) as L:
        g = L.pg; seen, bad, last = {}, [], None
        for r in races:
            for i, s in enumerate(json.load(open('/tmp/lab/states_%s.json' % r))):
                A = (s.get('V') or {}).get('last')
                if s.get('V') and s['pub'].get('phase') == 'running': last = s
                if not A or (r, A['c'], A['t0']) in seen: continue
                c = await g.evaluate("A=>lvTally(A,A.end)", A); seen[(r, A['c'], A['t0'])] = (A['k'], A['n'], c)
                if A['k'] in ('visit', 'once'): bad += [] if c is None else [(r, A['c'])]
                elif c['n'] != A['n'] or (A['k'] != 'step' and c['x'] != miss(A['ev'], A['k'])): bad.append((r, A['c'], A['k'], A['n'], c, miss(A['ev'], A['k'])))
        kinds = {}
        for k, n, c in seen.values(): kinds[k] = kinds.get(k, 0) + 1
        check('%d attempts, page and referee count alike' % len(seen), not bad, bad[:5]); print('   ', kinds)
        # Land a Kendama Trick, 45 tries, never three in a row
        def kendama(n, end):
            R = random.Random(5); s = copy.deepcopy(last); V = s['V']; st = 0; t0 = 9360; ev = [[t0, 'go', 15], [t0 + 15, 'at', 0]]; x = 0
            for k in range(n):
                t = t0 + 18 + 3 * k
                if st < 2 and R.random() < .4257: st += 1; ev.append([t, 's', st])
                elif st: st = 0; x += 1; ev.append([t, 's', 0])
                else: x += 1; ev.append([t, 'x', 0])
            t = ev[-1][0]; A = {'c': 'g_kendama', 'at': V['teams']['jeff']['at'] if 'teams' in V else s['pub']['teams']['jeff']['at'], 'lb': 'here', 'site': -1, 't0': t0, 'n': n, 'k': 'streak', 'ev': ev, 'm': 1, 'acc': 15}
            nm = 'Land a Kendama Trick'
            if end == 'ask':
                V.update({'need': 'live', 't': t, 'live': dict(A, st=st, bk=15, auto=False), 'last': None, 'opts': {'why': ['time'], 'bk': 15, 'go': {'end': t + 30, 'p': .3, 'left': 55}, 'mv': [], 'alts': []}})
            else:
                e = t + 15; ev.append([t, end]) if end in ('lost', 'gone') else None
                A.update({'end': e, 'ok': False}); A.update({end: True} if end else {})
                msg = {'quit': 'You gave up "%s" (%d tries).' % (nm, n), 'lost': '"%s" was completed first by Claude bot; your attempt stops.' % nm, 'gone': '"%s" left the board; your attempt stops.' % nm, '': '"%s" failed (%d tries).' % (nm, n)}[end]
                V.update({'need': 'plan', 't': e, 'last': A, 'live': None, 'log': [x for x in V['log'] if x['t'] < t0] + [{'t': e, 'k': 'fail', 'msg': msg}]})
                N = {'cid': 'g_kendama', 'kind': 'chal_fail', 'pl': 'jeff', 'n': 9999, 't': e, 'text': 'Jeff %s "%s" at Akita.' % ({'quit': 'gave up', '': 'failed'}.get(end, 'lost'), nm)}
                if V.get('news'): V['news'] = [x for x in V['news'] if x['t'] < t0] + [N]
                else: s['pub']['news'] = [x for x in s['pub']['news'] if x['t'] < t0] + [N]
            return s, x
        for end in ('ask', '', 'quit', 'lost', 'gone'):
            s, x = kendama(45, end); await g.evaluate("()=>{for(const k of Object.keys(localStorage))if(k.startsWith('jljn-tr-')||k.startsWith('jljn-seen-')||k.startsWith('jljn-lv-'))localStorage.removeItem(k)}")
            await g.evaluate(SET, [s, None, False]); await g.wait_for_timeout(150); want = '45 tries, %d missed' % x
            T = await g.evaluate("(()=>{if(S.V.last)S.lvDone=S.V.last.quit?null:S.V.last;S.sideTab='news';renderAll();return [$('decide').innerText,$('sidePanel').innerText]})()")
            if end == 'ask': check('while it runs', '45, %d missed' % x in T[0], T[0][:600])
            else: check('over (%s): on the screen that follows' % (end or 'no time left'), want in T[0], T[0][:500]); check('   and in the news', want in T[1], T[1][:300])
            await g.screenshot(path='%s/t_%s.png' % (OUT, end or 'done'))
        # the next attempt has ended since: the line of the one before keeps its misses
        s2 = copy.deepcopy(s); s2['V']['last'] = None; await g.evaluate(SET, [s2, None, False]); T = await g.evaluate("(()=>{S.sideTab='news';renderAll();return $('sidePanel').innerText})()"); check('later on: still there', want in T, T[:300])
        check('no script errors', not L.errs, L.errs[:2]); print('PASS' if ok else 'FAIL')
asyncio.run(main(sys.argv[1:]))
